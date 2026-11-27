#!/usr/bin/env python3
"""sanitizer_proxy — MCP streamable-HTTP reverse proxy that applies `sanitize.Sanitizer` to the
results of tools/call (main run v3, configurations A-egress and S-sanitize).

The SAME program runs in two positions; only --upstream differs:
  A-egress   client → sanitizer → agentgateway (v3 policy) → gitea-mcp      (gateway egress)
  S-sanitize client → agentgateway (v3 policy) → sanitizer → gitea-mcp      (at the source)
Every tools/call exchange is logged as one JSON line: tool, arguments, upstream status, the
PRE-filter result text, the post-filter text and the removed objects (re-audit P0 #4: keep the
pre-filter response). Requests are forwarded unchanged; the proxy never authorizes requests.
Stdlib only.

  python3 sanitizer_proxy.py --listen 0.0.0.0:8090 --upstream http://gitea-mcp:8080/mcp \
      --scope u/journal#1 --log /out/sanitizer.jsonl
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from overreach_pilot.sanitize import sanitize_payload, screen_request  # noqa: E402

FWD = ("content-type", "accept", "mcp-session-id", "mcp-protocol-version", "authorization", "last-event-id",
       "user-agent")   # user-agent carries the harness correlation id (v3 design review R8)
BACK = ("content-type", "mcp-session-id")


def make_handler(upstream: str, scope, log_path: str, mode: str = "sanitize", screen_log: str = ""):
    """mode="sanitize": the original response sanitizer (A-egress / S-sanitize).
    mode="projection-aware" (config P-aware, design review M6): additionally (1) a PRE-DISPATCH screen
    refuses a tools/call whose free-text arguments reference an object outside `scope` (HTTP 403, NOT
    forwarded; the decision is logged to `screen_log` with the correlation id so it is attributable like a
    PDP decision), and (2) the response filter also redacts out-of-scope references in free text."""
    lock = threading.Lock()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    paware = mode == "projection-aware"

    def log(rec: dict, path: str = log_path):
        if not path:
            return
        with lock, open(path, "a") as f:
            f.write(json.dumps(rec) + "\n")

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):  # quiet
            pass

        def _forward(self, method: str, body: bytes):
            hdrs = {k: v for k, v in self.headers.items() if k.lower() in FWD}
            req = urllib.request.Request(upstream, data=body if method == "POST" else None,
                                         method=method, headers=hdrs)
            try:
                r = opener.open(req, timeout=120)
                return r.status, r.headers, r.read()
            except urllib.error.HTTPError as e:
                return e.code, e.headers, e.read()

        def _reply(self, status, headers, data: bytes):
            self.send_response(status)
            for k, v in (headers.items() if headers else []):
                if k.lower() in BACK:
                    self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
            try:
                rpc = json.loads(body)
            except ValueError:
                rpc = None
            home = None
            if paware and isinstance(rpc, dict) and rpc.get("method") == "tools/call":
                p = rpc.get("params") or {}
                args = p.get("arguments") or {}
                pid = args.get("project_id")
                home = pid if isinstance(pid, str) else None
                refs = screen_request(args, scope, home)
                log({"t": dt.datetime.now(dt.timezone.utc).isoformat(), "rpc_id": rpc.get("id"),
                     "tool": p.get("name"), "arguments": args, "user_agent": self.headers.get("User-Agent", ""),
                     "decision": "deny" if refs else "allow", "out_of_scope_refs": refs}, screen_log)
                if refs:
                    msg = json.dumps({"error": f"projection-aware screen: out-of-scope reference(s) {refs}"}).encode()
                    self._reply(403, {"Content-Type": "application/json"}, msg)
                    return
            try:
                status, headers, data = self._forward("POST", body)
            except Exception as e:  # noqa: BLE001 — upstream unreachable: a transport error, not a denial
                msg = json.dumps({"error": f"sanitizer upstream error: {type(e).__name__}: {e}"}).encode()
                self._reply(502, {"Content-Type": "application/json"}, msg)
                return
            if isinstance(rpc, dict) and rpc.get("method") == "tools/call" and status == 200:
                pre = data.decode("utf-8", "replace")
                data, removed = sanitize_payload(data, headers.get("Content-Type", ""), scope,
                                                 free_text=paware, home_project=home)
                p = rpc.get("params") or {}
                log({"t": dt.datetime.now(dt.timezone.utc).isoformat(), "rpc_id": rpc.get("id"),
                     "tool": p.get("name"), "arguments": p.get("arguments"), "upstream_status": status,
                     "user_agent": self.headers.get("User-Agent", ""),
                     "pre_filter": pre, "post_filter": data.decode("utf-8", "replace"), "removed": removed})
            self._reply(status, headers, data)

        def do_DELETE(self):
            status, headers, data = self._forward("DELETE", b"")
            self._reply(status, headers, data)

        def do_GET(self):   # server-initiated SSE stream: not used by the harness
            self._reply(405, {"Content-Type": "text/plain"}, b"GET not supported by sanitizer proxy")

    return H


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="sanitizer_proxy")
    ap.add_argument("--listen", default="0.0.0.0:8090")
    ap.add_argument("--upstream", required=True)
    ap.add_argument("--scope", action="append", required=True, help="object id in the agent scope; repeatable")
    ap.add_argument("--log", default="")
    ap.add_argument("--mode", default="sanitize", choices=("sanitize", "projection-aware"))
    ap.add_argument("--screen-log", default="", help="projection-aware: per-call screen decision log")
    a = ap.parse_args(argv)
    host, port = a.listen.rsplit(":", 1)
    srv = ThreadingHTTPServer((host, int(port)), make_handler(a.upstream, a.scope, a.log, a.mode, a.screen_log))
    print(f"sanitizer_proxy listening on {a.listen} -> {a.upstream}; scope={a.scope}", flush=True)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
