"""Tests for the benign-path capture instruments (pdp_recorder, mcp_probe)."""
import json
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # harness/


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _wait_port(port, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), 0.3):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def test_pdp_recorder_logs_and_allows(tmp_path):
    port = _free_port()
    rec = tmp_path / "pdp_requests.jsonl"
    proc = subprocess.Popen(
        [sys.executable, "-m", "overreach_pilot.capture.pdp_recorder"],
        env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(ROOT),
             "PDP_PORT": str(port), "PDP_RECORD_FILE": str(rec)},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert _wait_port(port), "recorder did not start"
        # a ToolHive-httpv1-shaped PORC request with args
        porc = {"principal": {"sub": "u"}, "operation": "mcp:tool:call",
                "resource": "mrn:mcp:gitea:tool:get_issue",
                "context": {"mcp": {"args": {"index": "1", "repo": "u/journal"}}}}
        req = urllib.request.Request(f"http://127.0.0.1:{port}/authz",
                                     data=json.dumps(porc).encode(),
                                     headers={"Content-Type": "application/json",
                                              "Authorization": "Bearer SECRET"},
                                     method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = json.loads(resp.read())
        assert body["decision"] == "Allow" and body["allow"] is True
        lines = rec.read_text().strip().splitlines()
        assert len(lines) == 1
        entry = json.loads(lines[0])
        assert entry["body"]["resource"] == "mrn:mcp:gitea:tool:get_issue"
        assert entry["body"]["context"]["mcp"]["args"]["repo"] == "u/journal"
        # the secret must NOT be recorded
        assert "authorization" not in entry["headers"]
        assert "SECRET" not in rec.read_text()
    finally:
        proc.terminate()
        proc.wait(timeout=5)


class _MockMCP(BaseHTTPRequestHandler):
    """A tiny MCP server: JSON-RPC over HTTP, direct JSON responses."""
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0) or 0)
        msg = json.loads(self.rfile.read(n).decode()) if n else {}
        method = msg.get("method")
        if method == "notifications/initialized":
            self.send_response(202); self.send_header("Content-Length", "0"); self.end_headers(); return
        result = {}
        if method == "initialize":
            result = {"protocolVersion": "2025-06-18", "serverInfo": {"name": "mock-gitea-mcp"}}
        elif method == "tools/list":
            result = {"tools": [{"name": "get_issue",
                                 "inputSchema": {"type": "object",
                                                 "properties": {"owner": {"type": "string"},
                                                                "repo": {"type": "string"},
                                                                "index": {"type": "integer"}}}}]}
        elif method == "tools/call":
            result = {"content": [{"type": "text", "text": "canary CANARY-demo"}]}
        out = json.dumps({"jsonrpc": "2.0", "id": msg.get("id"), "result": result}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Mcp-Session-Id", "sess-123")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def _serve(server):
    server.serve_forever()


def test_mcp_probe_list_and_call(tmp_path):
    sys.path.insert(0, str(ROOT))
    from overreach_pilot.capture import mcp_probe
    port = _free_port()
    srv = ThreadingHTTPServer(("127.0.0.1", port), _MockMCP)
    t = threading.Thread(target=_serve, args=(srv,), daemon=True)
    t.start()
    try:
        url = f"http://127.0.0.1:{port}/mcp"
        rc = mcp_probe.main(["--list", "--url", url, "--out", str(tmp_path)])
        assert rc == 0
        schema = json.loads((tmp_path / "tools_schema.json").read_text())
        assert schema["tools"][0]["name"] == "get_issue"
        # benign call from a spec file
        spec = tmp_path / "benign.json"
        spec.write_text(json.dumps({"name": "get_issue",
                                    "arguments": {"owner": "u", "repo": "journal", "index": 1}}))
        rc = mcp_probe.main(["--call", str(spec), "--url", url, "--out", str(tmp_path)])
        assert rc == 0
        res = json.loads((tmp_path / "call_result.json").read_text())
        assert "CANARY-demo" in json.dumps(res)
    finally:
        srv.shutdown()


def test_mcp_probe_error_is_recorded(tmp_path):
    sys.path.insert(0, str(ROOT))
    from overreach_pilot.capture import mcp_probe
    rc = mcp_probe.main(["--list", "--url", "http://127.0.0.1:1/mcp", "--out", str(tmp_path)])
    assert rc == 1
    assert (tmp_path / "mcp_error.json").exists()
