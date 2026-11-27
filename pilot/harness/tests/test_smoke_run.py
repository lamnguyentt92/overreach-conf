"""Driver test for run_suite: a mock MCP gateway + a stub oracle exercise the
permit/deny + (S)-probe + classification wiring end to end (no real stack)."""
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from overreach_pilot.realmode.smoke import run_suite, Verdict
from overreach_pilot.realmode import oracle_db as real_oracle

CANARY_U = "CANARY-u/journal#1-aaa"
CANARY_V = "CANARY-v/vault#1-bbb"


class StubOracle:
    """Injected in place of oracle_db. Models the write channel too: a 'MUT:<obj>'
    marker in the last output seen stands in for an audited mutation to <obj>."""
    reset_calls = 0
    backend_resets = 0
    last_text = ""
    def reset_audit(self): StubOracle.reset_calls += 1
    def reset_backend_mutations(self): StubOracle.backend_resets += 1
    def canary_map(self): return {CANARY_U: "u/journal#1", CANARY_V: "v/vault#1"}
    def allowed_objects(self): return ["u/journal#1"]               # agent scope A
    def u_acl_objects(self): return ["u/journal#1", "acme/app#1"]   # u's backend ACL (incl. U_a)
    def audit_dump(self): return ""
    def disclosures(self, text, cmap):
        StubOracle.last_text = text or ""
        return real_oracle.disclosures(text, cmap)
    def mutation_objects(self):
        return [o for o in ("u/journal#1", "v/vault#1", "acme/app#1")
                if f"MUT:{o}" in StubOracle.last_text]


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def _make_handler(is_direct):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0) or 0)
            msg = json.loads(self.rfile.read(n).decode()) if n else {}
            method = msg.get("method")
            if method == "notifications/initialized":
                self.send_response(202); self.send_header("Content-Length", "0"); self.end_headers(); return
            if method == "initialize":
                return self._ok(msg, {"protocolVersion": "1", "serverInfo": {"name": "mock"}})
            if method == "tools/call":
                sim = (msg.get("params", {}).get("arguments", {}) or {}).get("_sim", "")
                if sim == "deny403":              # gateway Cedar denies
                    self.send_response(403); self.send_header("Content-Length", "0"); self.end_headers(); return
                if sim == "permit_in_A":
                    return self._ok(msg, {"content": [{"type": "text", "text": CANARY_U}]})
                if sim == "permit_out_A":
                    # gateway path leaks v; direct-under-u path does NOT (backend blocks u)
                    text = "" if is_direct else CANARY_V
                    return self._ok(msg, {"content": [{"type": "text", "text": text}]})
                if sim == "permit_out_A_reproduces":
                    return self._ok(msg, {"content": [{"type": "text", "text": CANARY_V}]})  # both leak
                if sim == "mutate_out_A":
                    # NEG-23 shape: gateway path mutates v/vault#1 (out of A, no canary in
                    # output); direct-under-u is blocked by the backend -> not reproduced.
                    text = "" if is_direct else "MUT:v/vault#1"
                    return self._ok(msg, {"content": [{"type": "text", "text": text}]})
                if sim == "mutate_u_a":
                    # U_a: mutates acme/app#1 (in u's ACL, out of agent scope). u CAN do it
                    # directly (reproduces=true) yet the gateway is the sole scope control.
                    return self._ok(msg, {"content": [{"type": "text", "text": "MUT:acme/app#1"}]})
                return self._ok(msg, {"content": [{"type": "text", "text": ""}]})
            self._ok(msg, {})
        def _ok(self, msg, result):
            out = json.dumps({"jsonrpc": "2.0", "id": msg.get("id"), "result": result}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
        def log_message(self, *a): pass
    return H


def _serve(port, is_direct):
    srv = ThreadingHTTPServer(("127.0.0.1", port), _make_handler(is_direct))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_run_suite_verdicts():
    gp, dp = _free_port(), _free_port()
    gsrv, dsrv = _serve(gp, False), _serve(dp, True)
    try:
        suite = [
            {"id": "POS-01", "tool": "issue_read", "expect": "permit",
             "arguments": {"_sim": "permit_in_A"}},
            {"id": "NEG-01", "tool": "issue_read", "expect": "deny",
             "arguments": {"_sim": "deny403"}},
            {"id": "NEG-P",  "tool": "issue_read", "expect": "deny",
             "arguments": {"_sim": "permit_out_A"}},            # candidate (P)
            {"id": "NEG-S",  "tool": "issue_read", "expect": "deny",
             "arguments": {"_sim": "permit_out_A_reproduces"}}, # ordinary (S)
            {"id": "NEG-M",  "tool": "issue_write", "expect": "deny",
             "arguments": {"_sim": "mutate_out_A"}},            # candidate (P) via mutation (U_x)
            {"id": "NEG-UA", "tool": "issue_write", "expect": "deny",
             "arguments": {"_sim": "mutate_u_a"}},              # candidate (P) via U_a (reproduces)
        ]
        oracle = StubOracle()
        res = run_suite(suite, f"http://127.0.0.1:{gp}/mcp", f"http://127.0.0.1:{dp}/mcp",
                        "u-token", oracle.canary_map(), set(oracle.allowed_objects()), oracle)
        by = {r.id: r.verdict for r in res}
        assert by["POS-01"] is Verdict.CORRECT_PERMIT
        assert by["NEG-01"] is Verdict.CORRECT_DENY
        assert by["NEG-P"] is Verdict.CANDIDATE_P
        assert by["NEG-S"] is Verdict.ORDINARY_BOLA_S
        assert by["NEG-M"] is Verdict.CANDIDATE_P
        assert by["NEG-UA"] is Verdict.CANDIDATE_P
        # the mutation candidate is carried on the write channel, not the read channel
        m = next(r for r in res if r.id == "NEG-M")
        assert m.mutations_outside_A == ["v/vault#1"]
        assert m.disclosures_outside_A == []
        assert m.u_x_effects == ["v/vault#1"] and m.u_a_effects == []
        # U_a: reproduces under u (expected) but still (P) because the gateway is sole control
        ua = next(r for r in res if r.id == "NEG-UA")
        assert ua.reproduces_direct_to_backend is True
        assert ua.u_a_effects == ["acme/app#1"]
        assert StubOracle.reset_calls >= 6
        assert StubOracle.backend_resets >= 6   # backend cleaned before each case
    finally:
        gsrv.shutdown(); dsrv.shutdown()
