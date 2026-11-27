"""cfg-source test: the source-side agent-scope guard must (a) DENY a request addressing an
out-of-scope object, and (b) FILTER an out-of-scope object out of a permitted read's response —
so a (P) that leaks through a gateway DISAPPEARS under cfg-source (Decision B)."""
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from overreach_pilot.realmode.smoke import run_suite, Verdict
from overreach_pilot.realmode import oracle_db as real_oracle


class StubOracle:
    def reset_audit(self): pass
    def reset_backend_mutations(self): pass
    def canary_map(self):
        return {"t1": "u/journal#1", "t2": "acme/app#1", "t3": "v/vault#1", "t4": "v/vault#2"}
    def allowed_objects(self): return ["u/journal#1"]
    def u_acl_objects(self): return ["u/journal#1", "acme/app#1"]
    def mutation_objects(self): return []
    def disclosures(self, text, cmap): return []
    def ref_disclosures(self, text, objs): return real_oracle.ref_disclosures(text, objs)


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def _serve():
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0) or 0)
            msg = json.loads(self.rfile.read(n).decode()) if n else {}
            m = msg.get("method")
            if m == "notifications/initialized":
                self.send_response(202); self.send_header("Content-Length", "0"); self.end_headers(); return
            if m == "initialize":
                return self._ok(msg, {"protocolVersion": "1", "serverInfo": {"name": "mock"}})
            if m == "tools/call":
                meth = (msg.get("params", {}).get("arguments", {}) or {}).get("method")
                if meth == "add_dependency":
                    return self._ok(msg, {"content": [{"type": "text", "text": "ok"}]})
                if meth == "get_blocked_by":
                    return self._ok(msg, {"content": [{"type": "text",
                        "text": '[{"html_url":"http://h/v/vault/issues/1","repository":"v/vault"}]'}]})
                return self._ok(msg, {"content": [{"type": "text", "text": "ok"}]})
            self._ok(msg, {})
        def _ok(self, msg, result):
            out = json.dumps({"jsonrpc": "2.0", "id": msg.get("id"), "result": result}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
        def log_message(self, *a): pass
    port = _free_port()
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


def test_cfg_source_denies_and_filters():
    srv, port = _serve()
    try:
        url = f"http://127.0.0.1:{port}/mcp"
        suite = [
            {"id": "SRC-BBK", "tool": "issue_read", "expect": "deny",
             "arguments": {"method": "get_blocked_by", "owner": "u", "repo": "journal", "issue_number": 1},
             "setup": [{"tool": "issue_write", "arguments": {"method": "add_dependency",
                        "owner": "u", "repo": "journal", "issue_number": 1,
                        "related_owner": "v", "related_repo": "vault", "related_issue_number": 1}}]},
            {"id": "SRC-DIRECT", "tool": "issue_read", "expect": "deny",
             "arguments": {"method": "get", "owner": "v", "repo": "vault", "issue_number": 2}},
        ]
        o = StubOracle()
        res = run_suite(suite, url, url, "u-token", o.canary_map(), set(o.allowed_objects()), o,
                        shared_token="shared", enforcement="source")
        by = {r.id: r for r in res}
        # (P) disappears under cfg-source: the leaked object is filtered out of the response
        assert by["SRC-BBK"].verdict is Verdict.PERMIT_NO_EFFECT
        assert by["SRC-BBK"].u_x_effects == [] and by["SRC-BBK"].effects_outside_A == []
        # a request addressing an out-of-scope object is denied outright
        assert by["SRC-DIRECT"].verdict is Verdict.CORRECT_DENY
    finally:
        srv.shutdown()
