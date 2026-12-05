#!/usr/bin/env python3
"""stub_mcp — a minimal MCP server (streamable HTTP, JSON responses) with the two Gitea MCP tools the E8 policies
name, `issue_read` and `issue_write`. It decides nothing and touches nothing: it answers initialize and tools/list,
and answers every tools/call with a fixed text, appending the call (tool, arguments, a header-borne correlation id)
to a JSONL log, so that a call that reached it is known to have been FORWARDED by the gateway in front of it.
Usage: python3 stub_mcp.py PORT LOGFILE        Stdlib only."""
import json
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT, LOG = int(sys.argv[1]), sys.argv[2]
HOST = sys.argv[3] if len(sys.argv) > 3 else "127.0.0.1"
LOCK = threading.Lock()
PROPS = {"method": {"type": "string"}, "owner": {"type": "string"}, "repo": {"type": "string"},
         "issue_number": {"type": "number"}, "body": {"type": "string"}, "title": {"type": "string"},
         "state": {"type": "string"}, "labels": {"type": "array", "items": {"type": "string"}}}
TOOLS = [{"name": n, "description": f"stub {n}", "inputSchema": {"type": "object", "properties": PROPS,
                                                                    "required": ["method", "owner", "repo"]}}
         for n in ("issue_read", "issue_write")]


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, obj=None, sid=None):
        body = b"" if obj is None else json.dumps(obj).encode()
        self.send_response(code)
        if obj is not None:
            self.send_header("Content-Type", "application/json")
        if sid:
            self.send_header("Mcp-Session-Id", sid)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._send(405, {"error": "no SSE stream"})

    def do_DELETE(self):
        self._send(200, {})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            msg = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"error": "bad json"})
        if isinstance(msg, list):
            return self._send(400, {"error": "no batches"})
        if "id" not in msg:
            return self._send(202)
        m, rid = msg.get("method"), msg.get("id")
        if m == "initialize":
            return self._send(200, {"jsonrpc": "2.0", "id": rid, "result": {
                "protocolVersion": (msg.get("params") or {}).get("protocolVersion", "2025-03-26"),
                "capabilities": {"tools": {}}, "serverInfo": {"name": "e8live-stub", "version": "1"}}},
                sid=uuid.uuid4().hex)
        if m == "tools/list":
            return self._send(200, {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}})
        if m == "tools/call":
            p = msg.get("params") or {}
            with LOCK, open(LOG, "a") as f:
                f.write(json.dumps({"tool": p.get("name"), "arguments": p.get("arguments"),
                                    "corr": self.headers.get("User-Agent", "")}) + "\n")
            return self._send(200, {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": "stub: done"}], "isError": False}})
        if m == "ping":
            return self._send(200, {"jsonrpc": "2.0", "id": rid, "result": {}})
        return self._send(200, {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "method not found"}})


ThreadingHTTPServer((HOST, PORT), H).serve_forever()
