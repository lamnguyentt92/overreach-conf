"""Minimal MCP client for benign-path capture (v0.2.0).

Speaks MCP JSON-RPC over streamable HTTP (single endpoint; POST with Accept:
application/json, text/event-stream). Handles a direct JSON response or an SSE
`data:` frame, and echoes the Mcp-Session-Id header on follow-up requests.

Two actions (benign only):
  --list            initialize + tools/list, write tools_schema.json
  --call FILE.json  initialize + tools/call with the request in FILE, write call_result.json

Best-effort: on any error it writes an error record and exits non-zero, so a
capture run still bundles what it got. It never sends an attack designator; the
--call request body is supplied by a file you write after seeing the schema.

Run:  python -m overreach_pilot.capture.mcp_probe --list --url URL --out DIR
Env:  MCP_URL, MCP_BEARER (optional token), MCP_OUT_DIR
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any, Optional


class MCPError(Exception):
    pass


class MCPClient:
    def __init__(self, url: str, bearer: Optional[str] = None, timeout: int = 30):
        self.url = url
        self.bearer = bearer
        self.timeout = timeout
        self.session_id: Optional[str] = None
        self._id = 0

    def _headers(self) -> dict:
        h = {"Content-Type": "application/json",
             "Accept": "application/json, text/event-stream"}
        if self.bearer:
            h["Authorization"] = f"Bearer {self.bearer}"
        if self.session_id:
            h["Mcp-Session-Id"] = self.session_id
        return h

    def _rpc(self, method: str, params: Optional[dict] = None, notify: bool = False) -> Any:
        self._id += 1
        msg = {"jsonrpc": "2.0", "method": method}
        if not notify:
            msg["id"] = self._id
        if params is not None:
            msg["params"] = params
        data = json.dumps(msg).encode()
        req = urllib.request.Request(self.url, data=data, headers=self._headers(), method="POST")
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            sid = resp.headers.get("Mcp-Session-Id")
            if sid:
                self.session_id = sid
            ctype = resp.headers.get("Content-Type", "")
            raw = resp.read().decode()
        if notify:
            return None
        return self._parse(raw, ctype)

    @staticmethod
    def _parse(raw: str, ctype: str) -> Any:
        if "text/event-stream" in ctype:
            # take the last `data:` JSON frame
            payloads = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
            if not payloads:
                raise MCPError(f"no SSE data frame in response: {raw[:200]}")
            obj = json.loads(payloads[-1])
        else:
            obj = json.loads(raw)
        if isinstance(obj, dict) and obj.get("error"):
            raise MCPError(json.dumps(obj["error"]))
        return obj.get("result") if isinstance(obj, dict) else obj

    def initialize(self) -> Any:
        res = self._rpc("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "overreach-capture", "version": "0.2.0"},
        })
        self._rpc("notifications/initialized", notify=True)
        return res

    def tools_list(self) -> Any:
        return self._rpc("tools/list", {})

    def tools_call(self, name: str, arguments: dict) -> Any:
        return self._rpc("tools/call", {"name": name, "arguments": arguments})


def _write(out: Path, name: str, obj: Any) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_text(json.dumps(obj, indent=2, sort_keys=True))
    print(f"wrote {out / name}", file=sys.stderr)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="mcp_probe")
    p.add_argument("--url", default=os.environ.get("MCP_URL", ""))
    p.add_argument("--out", default=os.environ.get("MCP_OUT_DIR", "capture"))
    p.add_argument("--list", action="store_true")
    p.add_argument("--call", metavar="FILE")
    args = p.parse_args(argv)
    out = Path(args.out)
    if not args.url:
        _write(out, "mcp_error.json", {"error": "no --url / MCP_URL"}); return 2

    client = MCPClient(args.url, bearer=os.environ.get("MCP_BEARER") or None)
    try:
        init = client.initialize()
        _write(out, "mcp_initialize.json", init)
        if args.list:
            _write(out, "tools_schema.json", client.tools_list())
        if args.call:
            spec = json.loads(Path(args.call).read_text())
            res = client.tools_call(spec["name"], spec.get("arguments", {}))
            _write(out, "call_result.json", {"request": spec, "result": res})
        return 0
    except Exception as e:  # best-effort: record and exit non-zero
        _write(out, "mcp_error.json", {"error": str(e), "type": type(e).__name__})
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
