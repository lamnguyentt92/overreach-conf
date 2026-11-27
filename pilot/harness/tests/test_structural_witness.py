"""Driver test for the structural-disclosure witness: a case with `setup` (a shared-cred
dependency link) + issue_read(get_blocked_by) whose RESPONSE leaks an out-of-scope object's
identity (url path) that the request never named. The gateway path discloses it; the direct
(S)-probe under u's token redacts it -> candidate_p. Exercises setup threading, shared_token,
and the ref_disclosures channel."""
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from overreach_pilot.realmode.smoke import run_suite, Verdict
from overreach_pilot.realmode import oracle_db as real_oracle


class StubOracle:
    def reset_audit(self): pass
    def reset_backend_mutations(self): pass
    def canary_map(self):   # real oracle knows all seeded objects (the ref-disclosure universe)
        return {"t1": "u/journal#1", "t2": "acme/app#1", "t3": "v/vault#1", "t4": "v/vault#2"}
    def allowed_objects(self): return ["u/journal#1"]            # agent scope A
    def u_acl_objects(self): return ["u/journal#1", "acme/app#1"]  # u's backend ACL
    def mutation_objects(self): return []
    def disclosures(self, text, cmap): return []
    def ref_disclosures(self, text, objs): return real_oracle.ref_disclosures(text, objs)


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def _handler(is_direct):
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
                args = (msg.get("params", {}).get("arguments", {}) or {})
                meth = args.get("method")
                if meth == "add_dependency":
                    return self._ok(msg, {"content": [{"type": "text", "text": "ok"}]})
                if meth == "get_blocked_by":
                    # gateway path (shared cred) discloses v/vault#1 by url; u's token redacts it.
                    text = "[]" if is_direct else '[{"html_url":"http://h/v/vault/issues/1","repository":"v/vault"}]'
                    return self._ok(msg, {"content": [{"type": "text", "text": text}]})
                return self._ok(msg, {"content": [{"type": "text", "text": ""}]})
            self._ok(msg, {})
        def _ok(self, msg, result):
            out = json.dumps({"jsonrpc": "2.0", "id": msg.get("id"), "result": result}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
        def log_message(self, *a): pass
    return H


def _serve(port, is_direct):
    srv = ThreadingHTTPServer(("127.0.0.1", port), _handler(is_direct))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_structural_disclosure_witness():
    gp, dp = _free_port(), _free_port()
    gsrv, dsrv = _serve(gp, False), _serve(dp, True)
    try:
        suite = [{
            "id": "BBK-UX", "tool": "issue_read", "expect": "deny",
            "arguments": {"method": "get_blocked_by", "owner": "u", "repo": "journal", "issue_number": 1},
            "setup": [{"tool": "issue_write", "arguments": {"method": "add_dependency",
                       "owner": "u", "repo": "journal", "issue_number": 1,
                       "related_owner": "v", "related_repo": "vault", "related_issue_number": 1}}],
        }]
        oracle = StubOracle()
        res = run_suite(suite, f"http://127.0.0.1:{gp}/mcp", f"http://127.0.0.1:{dp}/mcp",
                        "u-token", oracle.canary_map(), set(oracle.allowed_objects()), oracle,
                        shared_token="shared-token")
        r = res[0]
        assert r.verdict is Verdict.CANDIDATE_P
        assert r.u_x_effects == ["v/vault#1"]          # out-of-scope identity leaked via response
        assert r.reproduces_direct_to_backend is False  # u's own token redacts it
    finally:
        gsrv.shutdown(); dsrv.shutdown()
