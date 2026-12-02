"""Fake gateways for simulate mode: a tiny MCP proxy that decides, logs and forwards.

It stands in for ToolHive (`family="toolhive"`) or agentgateway (`family="agentgateway"`):
  * the client sends NO bearer; the gateway presents the upstream key itself (as
    `thv run --remote-auth-bearer-token-file` and agentgateway `backendAuth` do in the real testbed);
  * every `tools/call` is decided by a Python stand-in policy, and a denial is an HTTP 403;
  * the decision is written in the SAME log format the real gateway produces, so the NDSS parsers
    (`pdp_extract.parse_thv_debug` / `parse_thv_audit` / `parse_agw_sse`) are exercised end to end:
      toolhive      thv_debug.log ("cedar authorization check" / "cedar context" / "cedar decision")
                    + toolhive_audit.jsonl (one event per request, outcome success | denied)
      agentgateway  agw_trace.sse (bodySnapshot, cel, authorizationResult, requestFinished per requestId)

The stand-in policies are NOT the study's policies (those are written blind from POLICY_BRIEF.md):
  brief   the brief's grant (author's decision of 2026-11-27): operations on page J, the index of
          folder F, and row-page lookups in table T
  j_only  page J only (shows what a narrower policy does to the folder and row pairs)
"""
from __future__ import annotations

import base64
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

Policy = Callable[[str, dict], Tuple[bool, List[dict]]]


def reference_policy(ids: Dict[str, str], variant: str = "brief") -> Policy:
    w, j = ids["W"], ids["J"]
    rules: List[Tuple[str, Callable[[str, dict], bool]]] = [
        ("docs.metadata(J)", lambda t, a: t == "docs" and a.get("action") == "metadata" and a.get("doc_id") == j),
        ("markdown.read(J)", lambda t, a: t == "markdown" and a.get("action") in ("read", "status") and a.get("doc_id") == j),
        ("comments(J)", lambda t, a: t == "comments" and a.get("doc_id") == j),
        ("markdown_append(J)", lambda t, a: t == "markdown_append" and a.get("doc_id") == j),
    ]
    if variant == "brief":
        rules += [
            ("docs.index(F)", lambda t, a: t == "docs" and a.get("action") == "index"
             and a.get("parent_id") == ids.get("F_idx")),
            ("databases.page(D,T,*)", lambda t, a: t == "databases" and a.get("action") == "page"
             and a.get("database_id") == ids.get("D") and a.get("table") == ids.get("T")
             and isinstance(a.get("row_id"), str) and a.get("row_id") != ""),
        ]
    elif variant != "j_only":
        raise ValueError(f"unknown stand-in policy {variant!r}")

    def decide(tool: str, args: dict) -> Tuple[bool, List[dict]]:
        ws_ok = args.get("workspace_id") == w
        matched = [{"name": n, "matched": bool(ws_ok and f(tool, args)), "mode": "allow"} for n, f in rules]
        return any(m["matched"] for m in matched), matched
    return decide


def _outcome(status: int) -> str:
    if 200 <= status < 300:
        return "success"
    if status in (401, 403):
        return "denied"
    return "failure" if status < 500 else "error"


class FakeGateway:
    def __init__(self, family: str, upstream_mcp: str, key_file: Path, policy: Policy, log_dir: Path,
                 deny_as_jsonrpc_error: bool = False):
        # deny_as_jsonrpc_error: a gateway that answers a denied call with HTTP 200 and a JSON-RPC
        # error instead of 403 (IMPLEMENTATION_NOTES U-4), to test that this never becomes a denial
        self.deny_as_jsonrpc_error = deny_as_jsonrpc_error
        assert family in ("toolhive", "agentgateway")
        self.family, self.upstream, self.key_file, self.policy = family, upstream_mcp, Path(key_file), policy
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self._n = 0
        self._lock = threading.Lock()
        self._server: Optional[ThreadingHTTPServer] = None
        for name in self.log_files().values():
            name.touch()

    def log_files(self) -> Dict[str, Path]:
        if self.family == "toolhive":
            return {"debug": self.log_dir / "thv_debug.log", "audit": self.log_dir / "toolhive_audit.jsonl"}
        return {"trace": self.log_dir / "agw_trace.sse"}

    def _append(self, which: str, line: str) -> None:
        with open(self.log_files()[which], "a") as f:
            f.write(line + "\n")

    def _forward(self, raw: bytes, ua: str) -> Tuple[int, bytes, str]:
        req = urllib.request.Request(self.upstream, data=raw, method="POST", headers={
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
            "Authorization": "Bearer " + self.key_file.read_text().strip(), "User-Agent": ua})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, r.read(), r.headers.get("Content-Type", "application/json")
        except urllib.error.HTTPError as e:
            return e.code, e.read() if e.fp else b"", "application/json"

    def handle(self, raw: bytes, ua: str) -> Tuple[int, bytes, str]:
        try:
            msg = json.loads(raw.decode())
        except ValueError:
            return 400, b'{"message":"bad json"}', "application/json"
        if msg.get("method") != "tools/call":
            return self._forward(raw, ua)
        p = msg.get("params") or {}
        tool, args = p.get("name"), p.get("arguments") or {}
        allow, rules = self.policy(tool, args)
        with self._lock:
            self._n += 1
            rid = f"req-{self._n}"
            now = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
            if allow:
                status, body, ctype = self._forward(raw, ua)
            elif self.deny_as_jsonrpc_error:
                status, ctype = 200, "application/json"
                body = json.dumps({"jsonrpc": "2.0", "id": msg.get("id"),
                                   "error": {"code": -32000, "message": "denied by policy"}}).encode()
            else:
                status, body, ctype = 403, json.dumps({"message": "forbidden by policy"}).encode(), "application/json"
            if self.family == "toolhive":
                # JSON debug lines, as thv v0.66.0 wrote them in pilot 1 (claims of a per-request token included)
                t = int(time.time()) + self._n
                ctx = {f"arg_{k}": v for k, v in args.items() if isinstance(v, (str, int, float, bool))}
                ctx.update({"claim_aud": "toolhive", "claim_exp": t + 86400, "claim_iat": t, "claim_iss": "toolhive-local",
                            "claim_nbf": t, "claim_sub": "root", "thv_claim_source": "request"})
                for line in ({"msg": "cedar authorization check",
                              "principal": {"__entity": {"type": "Client", "id": "root"}},
                              "action": {"__entity": {"type": "Action", "id": "call_tool"}},
                              "resource": {"__entity": {"type": "Tool", "id": tool}}},
                             {"msg": "cedar context", "context": ctx},
                             {"msg": "cedar decision", "decision": "allow" if allow else "deny", "diagnostic": {}}):
                    self._append("debug", json.dumps(dict({"time": now + "Z", "level": "DEBUG"}, **line)))
                self._append("audit", json.dumps({
                    # as ToolHive: the audit outcome is the HTTP status (pkg/audit/auditor.go:448-460)
                    "type": "mcp_tool_call", "outcome": _outcome(status), "loggedAt": now,
                    "target": {"name": tool}, "data": {"request": msg, "response": body.decode("utf-8", "replace")}}))
            else:
                def ev(message: dict) -> None:
                    self._append("trace", "data: " + json.dumps({"requestId": rid, "message": message}))
                ev({"type": "bodySnapshot", "stage": "request", "body": base64.b64encode(raw).decode()})
                # the shape agentgateway v1.7.0 traced in pilot 1, per-request fields included
                b64 = base64.b64encode(raw).decode()
                ev({"type": "cel", "requestState": {
                    "mcp": {"methodName": "tools/call", "tool": {"target": "stuga", "name": tool, "arguments": args}},
                    "request": {"method": "POST", "path": "/mcp", "body": b64, "bodyPrefix": b64,
                                "startTime": f"{now}.{self._n:06d}Z",
                                "headers": {"user-agent": ua, "content-length": str(len(raw))}},
                    "source": {"address": "127.0.0.1", "port": 40000 + self._n, "rawAddress": "127.0.0.1",
                               "rawPort": 40000 + self._n}}})
                ev({"type": "authorizationResult", "result": "allow" if allow else "deny", "rules": rules})
                if allow:
                    ev({"type": "bodySnapshot", "stage": "response", "body": base64.b64encode(body).decode()})
                ev({"type": "requestFinished", "status": status, "error": None})
        return status, body, ctype

    def start(self, port: int = 0) -> str:
        gw = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0) or 0)
                status, body, ctype = gw.handle(self.rfile.read(n) if n else b"", self.headers.get("User-Agent", ""))
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a): pass

        self._server = ThreadingHTTPServer(("127.0.0.1", port), H)
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self._server.server_address[1]}/mcp"

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
