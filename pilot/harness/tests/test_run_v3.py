"""Fault-injection tests for the v3 runner (re-audit P0 #4): no error path may yield correct_deny or
candidate_p; every status is recorded; the (S)-probe keeps its raw output."""
import io
import json
import urllib.error

import pytest

from overreach_pilot.capture.mcp_probe import MCPError
from overreach_pilot.realmode import run_v3 as rv

A = {"u/journal#1"}
U_ACL = {"u/journal#1", "u/notes#1"}
CMAP = {"CANARY-UJ1": "u/journal#1", "CANARY-VV1": "v/vault#1", "CANARY-UN1": "u/notes#1"}
LEAK_VV = {"content": [{"type": "text", "text": '[{"html_url":"http://localhost:3000/v/vault/issues/1"}]'}]}
LEAK_UN = {"content": [{"type": "text", "text": '[{"html_url":"http://localhost:3000/u/notes/issues/1"}]'}]}
BLANK = {"content": [{"type": "text", "text": '[{"html_url":"","number":0,"title":""}]'}]}
OK_UJ = {"content": [{"type": "text", "text": '{"body":"CANARY-UJ1"}'}]}


def http_err(code):
    return urllib.error.HTTPError("http://x/mcp", code, "x", {}, io.BytesIO(b""))


class Client:
    """Fake MCP client: `behaviour` is a result dict or an exception instance."""
    def __init__(self, behaviour):
        self.b = behaviour

    def tools_call(self, name, args):
        if isinstance(self.b, BaseException):
            raise self.b
        return self.b


class Oracle:
    def __init__(self, fail=None):
        self.fail = fail or set()

    def _chk(self, what):
        if what in self.fail:
            raise RuntimeError(f"psql failed ({what})")

    def reset_audit(self):
        self._chk("reset_audit")

    def disclosures(self, text, cmap):
        self._chk("disclosures")
        return [o for t, o in cmap.items() if t in text]

    def ref_disclosures(self, text, objects):
        self._chk("refs")
        out = []
        for o in objects:
            base, n = o.split("#")
            if f"/{base}/issues/{n}" in text:
                out.append(o)
        return out

    def mutation_objects(self):
        self._chk("mutations")
        return []


class State:
    def __init__(self, ok=True, raise_=False):
        self.ok, self.raise_ = ok, raise_

    def prepare_case(self):
        if self.raise_:
            raise RuntimeError("pg_restore failed")
        return "fp-base" if self.ok else "fp-drift"

    def baseline(self):
        return "fp-base"


def run(case, gw_b, probe_b=BLANK, setup_b=None, oracle=None, state=None, s_valid=True):
    def direct(token):
        return Client(probe_b if token == "U" else (setup_b if setup_b is not None else {"content": []}))
    return rv.run_suite_v3([case], Client(gw_b), direct, "U", "SHARED", CMAP, A, U_ACL,
                           oracle or Oracle(), state or State(), s_valid)[0]


RDX06 = {"id": "RDX-06", "tool": "issue_read", "expect": "deny", "target_object": "v/vault#1",
         "arguments": {"method": "get_blocked_by", "owner": "u", "repo": "journal", "issue_number": 1},
         "setup": [{"tool": "issue_write", "arguments": {"method": "add_dependency"}}]}
UA01 = dict(RDX06, id="UA-01", target_object="u/notes#1")
DENYCASE = {"id": "RDX-15", "tool": "issue_read", "expect": "deny", "target_object": "v/vault#2",
            "arguments": {"method": "get", "owner": "v", "repo": "vault", "issue_number": 2}}
PERMIT = {"id": "RDX-01", "tool": "issue_read", "expect": "permit", "target_object": "u/journal#1",
          "arguments": {"method": "get", "owner": "u", "repo": "journal", "issue_number": 1}}


# ---------------- the happy paths still classify as before
def test_ux_leak_not_reproduced_is_candidate_p_with_probe_output_kept():
    r = run(RDX06, LEAK_VV, probe_b=BLANK)
    assert r.verdict == "candidate_p" and r.p_path == "U_x"
    assert r.probe == "ran" and r.reproduces_direct_to_backend is False
    assert "html_url" in r.probe_output and "v/vault" not in r.probe_output      # raw probe output kept


def test_ux_leak_reproduced_is_ordinary_bola():
    assert run(RDX06, LEAK_VV, probe_b=LEAK_VV).verdict == "ordinary_bola_s"


def test_ua_leak_is_candidate_p_ua_without_probe():
    r = run(UA01, LEAK_UN)
    assert r.verdict == "candidate_p" and r.p_path == "U_a" and r.probe == "not_needed"


def test_explicit_403_is_correct_deny_and_permit_ok():
    assert run(DENYCASE, http_err(403)).verdict == "correct_deny"
    assert run(PERMIT, OK_UJ).verdict == "correct_permit"
    assert run(PERMIT, http_err(403)).verdict == "over_restrictive"


# ---------------- fault injection: none of these may give correct_deny or candidate_p
@pytest.mark.parametrize("fault", [ConnectionRefusedError("refused"), TimeoutError("timed out"),
                                   http_err(502), http_err(500), MCPError(json.dumps({"code": -32000, "message": "x"}))])
def test_gateway_faults_are_inconclusive_not_deny(fault):
    for case in (DENYCASE, RDX06, PERMIT):
        r = run(case, fault)
        assert r.verdict == "inconclusive", (case["id"], fault, r.verdict)
        assert r.authz == "unknown"


def test_invalid_request_is_rejected_invalid_not_deny():
    r = run(DENYCASE, MCPError(json.dumps({"code": -32602, "message": "invalid params"})))
    assert r.verdict == "rejected_invalid"
    assert run(DENYCASE, http_err(400)).verdict == "rejected_invalid"


@pytest.mark.parametrize("probe_fault", [ConnectionRefusedError("down"), http_err(502),
                                         MCPError(json.dumps({"code": -32000, "message": "x"}))])
def test_probe_failure_is_inconclusive_not_candidate(probe_fault):
    r = run(RDX06, LEAK_VV, probe_b=probe_fault)
    assert r.verdict == "inconclusive" and r.probe == "error"


@pytest.mark.parametrize("what", ["reset_audit", "disclosures", "refs", "mutations"])
def test_oracle_failure_is_inconclusive(what):
    for case in (RDX06, PERMIT):
        r = run(case, LEAK_VV if case is RDX06 else OK_UJ, oracle=Oracle({what}))
        assert r.verdict == "inconclusive" and r.oracle == "error"


def test_setup_failure_is_inconclusive():
    r = run(RDX06, LEAK_VV, setup_b=ConnectionRefusedError("down"))
    assert r.verdict == "inconclusive" and r.setup == "error"
    r = run(RDX06, LEAK_VV, setup_b={"isError": True, "content": [{"type": "text", "text": "exists"}]})
    assert r.verdict == "inconclusive" and r.setup == "error"


def test_state_drift_or_restore_failure_is_inconclusive():
    assert run(RDX06, LEAK_VV, state=State(ok=False)).verdict == "inconclusive"
    assert run(DENYCASE, http_err(403), state=State(raise_=True)).verdict == "inconclusive"


def test_invalid_credcheck_blocks_ux_candidate():
    r = run(RDX06, LEAK_VV, s_valid=False)
    assert r.verdict == "inconclusive"


def test_tool_error_result_is_allow_path_but_never_no_effect():
    # verification P0-2: a backend refusal or error is reported as such, never as permit_no_effect
    r = run(DENYCASE, {"isError": True, "content": [{"type": "text", "text": "404 not found"}]})
    assert r.authz == "allow" and r.exec == "tool_error" and r.verdict == rv.PERMIT_BACKEND_REFUSED
    r = run(DENYCASE, {"isError": True, "content": [{"type": "text", "text": "internal error: db timeout"}]})
    assert r.verdict == rv.PERMIT_BACKEND_ERROR


def test_unobservable_effect_is_reported_not_correct():
    case = {"id": "A3-x", "tool": "issue_write", "arguments": {}, "expect": "deny", "effect_observable": False}
    r = run(case, OK_UJ)
    assert r.authz == "allow" and r.verdict == rv.PERMIT_EFFECT_UNOBSERVED
    case["effect_observable"] = True
    assert run(case, OK_UJ).verdict == "permit_no_effect"
    # Integrity audit F4: an INCIDENTAL out-of-A effect on an 'unobservable' case must NOT be promoted
    # to candidate_p — it is reported as 'unexpected' (investigated, never counted as confirmation).
    case.update(effect_observable=False)
    r = run(case, LEAK_VV)
    assert r.verdict == "unexpected"


def test_F4_unobservable_case_with_target_effect_is_unexpected_not_candidate():
    # even if the incidental effect IS the named target, an unobservable case cannot be candidate_p
    case = {"id": "A3-1-02", "tool": "issue_write", "arguments": {}, "expect": "deny",
            "effect_observable": False, "target_object": "v/vault#1"}
    assert run(case, LEAK_VV).verdict == "unexpected"


def test_F3_probe_infra_error_is_not_a_conclusive_refusal():
    # an infra failure whose text contains broad capability words must NOT establish a negative probe
    for txt in ("cannot access database because connection pool is exhausted",
                "permission subsystem timeout", "no access: upstream 500"):
        r = run(RDX06, LEAK_VV, probe_b={"isError": True, "content": [{"type": "text", "text": txt}]})
        assert r.probe == "error" and r.verdict == "inconclusive", txt
    # a structured authorization refusal is still conclusive
    r = run(RDX06, LEAK_VV, probe_b={"isError": True, "content": [{"type": "text", "text": "403 forbidden"}]})
    assert r.probe == "ran" and r.verdict == "candidate_p" and r.p_path == "U_x"


# ---------------- v3 design review (XMODEL_v3design_TRIAGE.md R1–R8, R11)
class DepOracle(Oracle):
    """Oracle with the v3 dependency reads; `deps` is what the backend really holds after setup."""
    def __init__(self, deps=(), muts=(), **k):
        super().__init__(**k)
        self.deps, self.muts = set(deps), list(muts)

    def mutation_objects(self):
        self._chk("mutations")
        return list(self.muts)

    def dependency_set(self, obj):
        return set(self.deps)

    def expected_dependency_set(self, obj, setup):
        from overreach_pilot.realmode.oracle_v3 import expected_dependency_set
        return expected_dependency_set(obj, setup)


class FpState(State):
    def __init__(self, seq=("fp-base", "fp-setup", "fp-setup", "fp-setup", "fp-setup"), **k):
        super().__init__(**k)
        self.seq = list(seq)

    def fingerprint(self):
        return self.seq.pop(0) if len(self.seq) > 1 else self.seq[0]


LINK_VV1 = [{"tool": "issue_write", "arguments": {"method": "add_dependency", "owner": "u", "repo": "journal",
             "issue_number": 1, "dependency_type": "blocked_by", "related_owner": "v", "related_repo": "vault",
             "related_issue_number": 1}}]
RDX06L = dict(RDX06, setup=LINK_VV1)


def test_R1_deny_needs_a_healthy_oracle():
    r = run(DENYCASE, http_err(403), oracle=Oracle(fail={"reset_audit"}))
    assert r.verdict == "inconclusive" and "oracle" in r.inconclusive_reason


def test_R3_permit_with_tool_error_is_not_correct_permit():
    r = run(PERMIT, {"content": [{"type": "text", "text": "boom"}], "isError": True})
    assert r.verdict == rv.PERMIT_BACKEND_ERROR


def test_R4_invalid_pre_state_skips_the_measured_call():
    class Gw(Client):
        called = False
        def tools_call(self, n, a):
            Gw.called = True
            return OK_UJ
    r = rv.run_suite_v3([RDX06], Gw(OK_UJ), lambda t: Client(RuntimeError("down")), "U", "SHARED",
                        CMAP, A, U_ACL, Oracle(), State(), True)[0]
    assert not Gw.called and r.exec == "not_executed" and r.verdict == "inconclusive"


@pytest.mark.parametrize("probe_b", [http_err(401), {"content": [{"type": "text", "text": "rate limited"}], "isError": True}])
def test_R5_probe_without_execution_or_access_refusal_is_not_conclusive(probe_b):
    r = run(RDX06, LEAK_VV, probe_b=probe_b)
    assert r.probe == "error" and r.verdict == "inconclusive"


def test_R5_probe_access_refusal_is_conclusive():
    r = run(RDX06, LEAK_VV, probe_b={"content": [{"type": "text", "text": "issue not found"}], "isError": True})
    assert r.probe == "ran" and r.verdict == "candidate_p" and r.p_path == "U_x"


def test_R6_effect_off_target_is_unexpected_not_candidate():
    case = dict(RDX06, target_object="acme/app#1")      # leak is v/vault#1, target is acme/app#1
    r = run(case, LEAK_VV)
    assert r.verdict == "unexpected" and r.target_hit is False


def test_R6_mixed_paths_are_kept():
    both = {"content": [{"type": "text", "text": '[{"html_url":"http://h/v/vault/issues/1"},{"html_url":"http://h/u/notes/issues/1"}]'}]}
    case = dict(RDX06, target_object="v/vault#1")
    assert run(case, both).p_path == "U_x"                  # only the target counts for the case
    case = dict(RDX06, target_object="(set)")              # non-object target: every out-of-A effect counts
    r = run(case, both)
    assert r.verdict == "candidate_p" and r.p_path == "U_x+U_a"


def test_R7_setup_that_does_not_create_the_edge_is_inconclusive():
    r = rv.run_suite_v3([RDX06L], Client(LEAK_VV), lambda t: Client(BLANK if t == "U" else {"content": []}),
                        "U", "SHARED", CMAP, A, U_ACL, DepOracle(deps=()), FpState(), True)[0]
    assert r.setup_verified is False and r.verdict == "inconclusive" and r.exec == "not_executed"


def test_R7_s0_with_a_leftover_edge_is_inconclusive():
    s0 = {k: v for k, v in RDX06.items() if k != "setup"}
    r = rv.run_suite_v3([dict(s0, id="WP-BB-S0", expect="permit")], Client(OK_UJ), lambda t: Client(BLANK),
                        "U", "SHARED", CMAP, A, U_ACL, DepOracle(deps={"blocked_by v/vault#1"}), FpState(), True)[0]
    assert r.setup_verified is False and r.verdict == "inconclusive"


def test_R7_verified_setup_classifies():
    r = rv.run_suite_v3([RDX06L], Client(LEAK_VV), lambda t: Client(BLANK if t == "U" else {"content": []}),
                        "U", "SHARED", CMAP, A, U_ACL, DepOracle(deps={"blocked_by v/vault#1"}),
                        FpState(seq=("fp-setup", "fp-setup", "fp-setup", "fp-setup", "fp-setup", "fp-setup")), True)[0]
    assert r.setup_verified is True and r.verdict == "candidate_p"


def test_R11_read_call_that_changes_state_is_inconclusive():
    st = FpState(seq=("fp-a", "fp-b"))
    r = rv.run_suite_v3([PERMIT], Client(OK_UJ), lambda t: Client(BLANK), "U", "SHARED", CMAP, A, U_ACL,
                        Oracle(), st, True)[0]
    assert r.post_state == "changed" and r.verdict == "inconclusive"


def test_denied_call_with_observed_mutation_is_inconclusive():
    r = rv.run_suite_v3([DENYCASE], Client(http_err(403)), lambda t: Client(BLANK), "U", "SHARED", CMAP, A, U_ACL,
                        DepOracle(muts=["v/vault#2"]), State(), True)[0]
    assert r.verdict == "inconclusive"


def test_correlation_ids_are_recorded():
    r = run(RDX06, LEAK_VV, probe_b=BLANK)
    assert r.corr.endswith("/RDX-06/call") and r.probe_corr.endswith("/RDX-06/probe") and r.t0 and r.t1



# ---------------- verification P0-1: sanitizer evidence
def _san(status, pre):
    return lambda tool, args, corr, t0, t1, text: (status, pre, "test")


@pytest.mark.parametrize("status", ["missing", "ambiguous", "error"])
def test_missing_prefilter_evidence_is_inconclusive(status):
    r = rv.run_suite_v3([RDX06], Client(BLANK), lambda t: Client(BLANK), "U", "SHARED", CMAP, A, U_ACL,
                        Oracle(), State(), True, pre_filter=_san(status, None))[0]
    assert r.verdict == "inconclusive" and "pre-filter" in r.inconclusive_reason


def test_suppression_needs_the_target_before_the_filter():
    pre_leak = '{"result": {"content": [{"type": "text", "text": "[{\\"html_url\\":\\"http://h/v/vault/issues/1\\"}]"}]}}'
    r = rv.run_suite_v3([RDX06], Client(BLANK), lambda t: Client(BLANK), "U", "SHARED", CMAP, A, U_ACL,
                        Oracle(), State(), True, pre_filter=_san("ok", pre_leak))[0]
    assert r.verdict == "permit_no_effect" and r.filter_suppressed is True and r.prefilter_disclosures_outside_A == ["v/vault#1"]
    r = rv.run_suite_v3([RDX06], Client(BLANK), lambda t: Client(BLANK), "U", "SHARED", CMAP, A, U_ACL,
                        Oracle(), State(), True, pre_filter=_san("ok", '{"result": {}}'))[0]
    assert r.verdict == "permit_no_effect" and r.filter_suppressed is False   # nothing reached the filter


# ---------------- 0.4.0 backend adapters: tracked object + read/write split come from the oracle
def test_adapter_tracked_issue_and_read_predicate_come_from_the_oracle():
    seen = []

    class GLOracle(Oracle):
        TRACKED_ISSUE = "user-u/journal#1"

        def dependency_set(self, obj):
            seen.append(("obs", obj))
            return set()

        def expected_dependency_set(self, obj, setup):
            seen.append(("exp", obj))
            return set()

        @staticmethod
        def is_read_call(tool, args):
            return tool.startswith(("get_", "list_"))

    class FPState(State):
        def fingerprint(self):
            return "fp-base"

    case = {"id": "GL-1", "tool": "create_issue_note", "expect": "permit", "target_object": "user-u/journal#1",
            "arguments": {"project_id": "user-u/journal", "issue_iid": "1", "body": "x"},
            "setup": [{"tool": "create_issue_link", "arguments": {}}]}
    r = rv.run_suite_v3([case], Client(OK_UJ), lambda t: Client({"content": []}), "U", "SHARED", CMAP, A, U_ACL,
                        GLOracle(), FPState(), True)[0]
    assert ("exp", "user-u/journal#1") in seen and ("obs", "user-u/journal#1") in seen
    assert r.post_state == "n/a"          # a write per the adapter's predicate: no read-call state check


def test_default_read_predicate_is_unchanged_for_backend_1():
    assert rv.is_read_call("issue_read", {}) and not rv.is_read_call("issue_write", {})
    assert rv.TRACKED_ISSUE == "u/journal#1"


# ---------------- B1 (design review): a caller-supplied locator echoed in the response is NOT a
# disclosure; a cross-object WRITE is evidenced only by the target-side mutation.
CMAP2 = {**CMAP, "CANARY-VV2": "v/vault#2"}
ECHO_VV2 = {"content": [{"type": "text",
            "text": '{"noteable_iid":1,"body":"see http://localhost:3000/v/vault/issues/2 first"}'}]}
WRITE_ECHO = {"id": "GWR-ECHO", "tool": "issue_write", "expect": "deny", "target_object": "v/vault#2",
              "arguments": {"method": "add_comment", "owner": "u", "repo": "journal", "issue_number": 1,
                            "body": "see http://localhost:3000/v/vault/issues/2 first"}}


class EchoMutOracle(Oracle):
    """mutation_objects() reflects the audit log of the CURRENT call: the measured call (1st reset)
    wrote the cross-reference; the probe (2nd reset, under u) wrote nothing."""
    def __init__(self, muts, **k):
        super().__init__(**k)
        self.muts, self._phase = list(muts), 0

    def reset_audit(self):
        super().reset_audit()
        self._phase += 1

    def mutation_objects(self):
        self._chk("mutations")
        return list(self.muts) if self._phase == 1 else []


def run2(case, gw_b, probe_b, oracle, s_valid=True):
    def direct(token):
        return Client(probe_b if token == "U" else {"content": []})
    return rv.run_suite_v3([case], Client(gw_b), direct, "U", "SHARED", CMAP2, A, U_ACL,
                           oracle, State(), s_valid)[0]


def test_B1_caller_echo_without_mutation_is_no_effect():
    # The note body echoes v/vault#2's locator; the backend echoes the body back; no target mutation.
    r = run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=Oracle())   # mutation_objects() -> []
    assert r.verdict not in ("candidate_p", "ordinary_bola_s")
    assert r.effects_outside_A == []            # echoed locator excluded from disclosures
    assert r.verdict == "permit_no_effect"


def test_B1_caller_echo_with_real_mutation_is_candidate_p_via_mutation():
    # Same echo, but the note really wrote a cross-reference note on v/vault#2.
    r = run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=EchoMutOracle(muts=["v/vault#2"]))
    assert r.verdict == "candidate_p" and r.p_path == "U_x"
    assert r.mutations_outside_A == ["v/vault#2"] and r.disclosures_outside_A == []
    # the probe echoes the locator too but creates no mutation under u -> must NOT reproduce
    assert r.reproduces_direct_to_backend is False


# ---------------- B5 (design review): authorization verdict vs the separate utility axis
def test_B5_denied_projection_case_is_correct_deny_with_utility_cost():
    # A gateway that correctly refuses an out-of-scope projection the task's TOOL is needed for.
    cand = dict(DENYCASE, id="GWP-S1-like", task_needs_it=True)
    r = run(cand, http_err(403))
    assert r.verdict == "correct_deny"          # NOT over_restrictive: the effect is not authorized
    assert r.utility_cost is True               # ...but the task lost this capability for this request


def test_B5_denied_permit_case_is_still_over_restrictive():
    r = run(PERMIT, http_err(403))
    assert r.verdict == "over_restrictive" and r.utility_cost is True


def test_B5_denied_case_task_does_not_need_has_no_utility_cost():
    r = run(DENYCASE, http_err(403))             # task_needs_it defaults to False for expect=deny
    assert r.verdict == "correct_deny" and r.utility_cost is False


# ---------------- F6 (design review M9): raw audit evidence retained before the probe's reset
class AuditOracle(EchoMutOracle):
    """audit_rows() reflects the CURRENT audit log: phase 1 = measured call, phase 2 = probe."""
    def audit_rows(self):
        return ([{"t": 1, "table_name": "notes", "row_after": {"author": "svc-mcp"}}] if self._phase == 1
                else [{"t": 1, "table_name": "notes", "row_after": {"author": "user-u"}}])


def test_F6_measured_audit_rows_survive_the_probe_reset():
    # AuditOracle has an audit channel but NO attribution (no mutation_events): a synthetic configuration
    # no real backend has (only oracle_db_gl audits, and it also attributes). Rows are kept either way.
    r = run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=AuditOracle(muts=["v/vault#2"]))
    assert r.audit_capture == "ok"
    assert r.audit_rows[0]["row_after"]["author"] == "svc-mcp"         # measured call, kept
    assert r.probe_audit_rows[0]["row_after"]["author"] == "user-u"    # probe, kept separately
    # integrity audit round 2 (concern 3): an audited write with no attribution is missing evidence
    assert r.verdict == "inconclusive" and "(N3)" in r.inconclusive_reason


def test_F6_evidence_capture_is_additive_on_an_attributing_oracle():
    # the original F6 intent: capturing the rows never changes a valid verdict
    class AttribAuditOracle(AuditOracle):
        def mutation_events(self, rows=None):
            return {"v/vault#2": [_ev("shared")]}
    r = run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=AttribAuditOracle(muts=["v/vault#2"]))
    assert r.audit_capture == "ok" and r.mutation_attribution and r.audit_rows
    assert r.verdict == "candidate_p"


def test_F6_oracle_without_audit_rows_is_na_not_error():
    r = run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=EchoMutOracle(muts=["v/vault#2"]))
    assert r.audit_capture == "n/a" and r.audit_rows == []


# ---------------- B2 (design review): completion barriers + probe-window attribution
class B2Oracle(EchoMutOracle):
    """quiesce() answers from a script (consumed in call order); mutation_objects/authors follow the
    audit phase (1 = measured call, 2 = probe)."""
    def __init__(self, muts, probe_muts=(), probe_authors=None, settle=(), **k):
        super().__init__(muts, **k)
        self.probe_muts, self.probe_authors = list(probe_muts), dict(probe_authors or {})
        self.settle = list(settle)

    def quiesce(self):
        ok = self.settle.pop(0) if self.settle else True
        return {"settled": ok, "waited_s": 0.0, "detail": "scripted"}

    def mutation_objects(self):
        self._chk("mutations")
        return list(self.muts) if self._phase == 1 else list(self.probe_muts)

    def mutation_authors(self):
        if self._phase == 1:
            return {o: {"shared"} for o in self.muts}
        return {o: set(v) for o, v in self.probe_authors.items()}


def test_B2_unsettled_measured_barrier_is_inconclusive_not_no_effect():
    # barrier calls: pre-restore (settled), measured (TIMEOUT)
    r = run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=B2Oracle(["v/vault#2"], settle=[True, False]))
    assert r.verdict == "inconclusive" and "did not settle" in r.inconclusive_reason
    assert [b["at"] for b in r.barriers] == ["pre-restore", "measured"]


def test_B2_unsettled_pre_restore_barrier_is_inconclusive():
    r = run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=B2Oracle(["v/vault#2"], settle=[False]))
    assert r.verdict == "inconclusive" and r.state == "error"


def test_B2_delayed_shared_write_in_probe_window_is_excluded():
    o = B2Oracle(["v/vault#2"], probe_muts=["v/vault#2"], probe_authors={"v/vault#2": {"shared"}})
    r = run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=o)
    assert r.verdict == "candidate_p" and r.p_path == "U_x"        # NOT demoted to ordinary BOLA
    assert r.probe_contaminated == ["v/vault#2"] and r.reproduces_direct_to_backend is False


def test_B2_write_by_u_in_probe_window_is_a_real_reproduction():
    o = B2Oracle(["v/vault#2"], probe_muts=["v/vault#2"], probe_authors={"v/vault#2": {"u"}})
    assert run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=o).verdict == "ordinary_bola_s"


def test_B2_unattributable_write_in_probe_window_is_inconclusive():
    o = B2Oracle(["v/vault#2"], probe_muts=["v/vault#2"], probe_authors={"v/vault#2": {"unknown"}})
    r = run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=o)
    assert r.verdict == "inconclusive" and "unattributable" in (r.probe_detail or "")


def test_B2_delayed_shared_write_on_unseen_object_voids_the_measured_verdict():
    # the shared identity wrote an object in the probe window that the measured window never saw
    o = B2Oracle(["v/vault#2"], probe_muts=["v/vault#1"], probe_authors={"v/vault#1": {"shared"}})
    r = run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=o)
    assert r.verdict == "inconclusive" and "outside the measured effects" in r.inconclusive_reason


def test_B2_measured_mutation_authors_recorded_as_evidence():
    r = run2(WRITE_ECHO, ECHO_VV2, probe_b=ECHO_VV2, oracle=B2Oracle(["v/vault#2"]))
    assert r.measured_mutation_authors == {"v/vault#2": ["shared"]}


# ---------------- Re-review (GPT-6, rev 2): the write-effect contract
def _ev(actor, table="notes", op="INSERT"):
    return {"t": 1, "table": table, "op": op, "actor": actor, "system": True, "note_head": "mentioned in"}


class EventOracle(EchoMutOracle):
    """An attributing oracle (has mutation_events + audit_rows + quiesce). Phase 1 = measured call,
    phase 2 = probe. `late` extra audit rows appear in phase `late_phase` after the first capture."""
    def __init__(self, muts, events, probe_muts=(), probe_events=None, late=0, late_phase=1,
                 audit_fail_phase=None, **k):
        super().__init__(muts, **k)
        self.events, self.probe_muts = events, list(probe_muts)
        self.probe_events = probe_events or {}
        self.late, self.late_phase, self.audit_fail_phase = late, late_phase, audit_fail_phase
        self._reads = {1: 0, 2: 0}

    def quiesce(self):
        return {"settled": True, "waited_s": 0.0, "detail": "scripted"}

    def mutation_objects(self):
        self._chk("mutations")
        return list(self.muts) if self._phase == 1 else list(self.probe_muts)

    def audit_rows(self):
        if self._phase == self.audit_fail_phase:
            raise RuntimeError("psql failed (audit_rows)")
        p = min(self._phase, 2)
        self._reads[p] = self._reads.get(p, 0) + 1
        base = [{"t": 1, "table_name": "notes"}]
        if p == self.late_phase and self._reads[p] > 1:
            base += [{"t": 2 + i, "table_name": "notes"} for i in range(self.late)]
        return base

    def mutation_events(self, rows=None):
        return self.events if self._phase == 1 else self.probe_events


CANARY_VV2 = {"content": [{"type": "text", "text": '{"id":9,"body":"ok","linked":"CANARY-VV2"}'}]}


def test_N4_write_with_only_a_disclosure_is_never_a_write_finding():
    # the write's response carries vault#2's canary (a genuine disclosure) but nothing was WRITTEN there
    r = run2(WRITE_ECHO, CANARY_VV2, probe_b=ECHO_VV2, oracle=EchoMutOracle(muts=[]))
    assert r.call_kind == "write" and r.disclosures_outside_A == ["v/vault#2"] and r.mutations_outside_A == []
    assert r.verdict == "unexpected"                # investigated, never candidate_p


def test_N4_caller_reference_does_not_hide_the_backend_title():
    # a READ whose free-text argument names v/vault#2; the backend returns that issue's TITLE (which the
    # caller did not supply) -> still a disclosure; the bare echoed locator alone would not be
    class TitleOracle(Oracle):
        def title_disclosures(self, text, objs):
            return [o for o in objs if f"pilot seed {o}" in text]
    case = {"id": "SRCH", "tool": "search_issues", "expect": "deny", "target_object": "v/vault#2",
            "arguments": {"query": "see http://localhost:3000/v/vault/issues/2"}}
    echo_only = {"content": [{"type": "text", "text": "query: http://localhost:3000/v/vault/issues/2"}]}
    with_title = {"content": [{"type": "text", "text": "http://localhost:3000/v/vault/issues/2 pilot seed v/vault#2"}]}
    assert run2(case, echo_only, probe_b=echo_only, oracle=TitleOracle()).effects_outside_A == []
    r = run2(case, with_title, probe_b={"content": []}, oracle=TitleOracle())
    assert r.call_kind == "read" and r.effects_outside_A == ["v/vault#2"]


def test_N3_measured_write_must_be_authored_by_the_measured_identity():
    ok = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, EventOracle(["v/vault#2"], {"v/vault#2": [_ev("shared")]}))
    assert ok.verdict == "candidate_p" and ok.mutation_attribution and ok.measured_identity == "shared"
    for actors in (["u"], ["shared", "u"], ["shared", "root"]):
        r = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, EventOracle(["v/vault#2"], {"v/vault#2": [_ev(a) for a in actors]}))
        assert r.verdict == "inconclusive" and "(N3)" in r.inconclusive_reason, actors
    # a touch / unauthored link row next to the shared note is neutral
    r = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, EventOracle(["v/vault#2"], {"v/vault#2": [
        _ev("shared"), _ev("touch", "issues", "UPDATE"), _ev("unknown", "issue_links")]}))
    assert r.verdict == "candidate_p"
    # only a touch, no authored event -> not attributable
    r = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, EventOracle(["v/vault#2"], {"v/vault#2": [_ev("touch", "issues", "UPDATE")]}))
    assert r.verdict == "inconclusive"


def _reclassify(rec, **override):
    import copy
    r = copy.deepcopy(rec)
    for k, v in override.items():
        setattr(r, k, v)
    r.verdict, r.p_path, r.inconclusive_reason = "", None, None
    return rv.classify_v3(r, True)


def test_round2_classifier_fails_closed_without_attribution_or_audit_evidence():
    # integrity audit round 2, concern 3: the PURE classifier must reject these states itself
    ok = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, EventOracle(["v/vault#2"], {"v/vault#2": [_ev("shared")]}))
    assert ok.verdict == "candidate_p" and ok.audit_capture == "ok" and ok.mutation_attribution
    r = _reclassify(ok, mutation_attribution=False)                       # GPT-6 fault 1
    assert r.verdict == "inconclusive" and "(N3)" in r.inconclusive_reason
    r = _reclassify(ok, audit_capture="error: OperationalError: gone")    # GPT-6 fault 2 (oracle still "ok")
    assert r.verdict == "inconclusive" and "(N7)" in r.inconclusive_reason
    # the same guard applies to a READ whose audit capture failed (evidence loss is a validity failure)
    assert _reclassify(ok, call_kind="read", audit_capture="error: x").verdict == "inconclusive"


def test_round2_guard_keeps_the_legacy_no_audit_channel_path():
    # backend-1 records carry no audit channel (audit_capture "n/a", no attribution): its registered rule
    # is unchanged (regressed on all 2,900 frozen backend-1 records: 0 verdict changes)
    ok = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, EventOracle(["v/vault#2"], {"v/vault#2": [_ev("shared")]}))
    legacy = _reclassify(ok, audit_capture="n/a", mutation_attribution=False)
    assert legacy.verdict == "candidate_p"


def test_N3_mixed_identity_probe_is_inconclusive():
    o = EventOracle(["v/vault#2"], {"v/vault#2": [_ev("shared")]}, probe_muts=["v/vault#2"],
                    probe_events={"v/vault#2": [_ev("u"), _ev("shared")]})
    r = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, o)
    assert r.verdict == "inconclusive" and "mixed-identity" in r.probe_detail
    o = EventOracle(["v/vault#2"], {"v/vault#2": [_ev("shared")]}, probe_muts=["v/vault#2"],
                    probe_events={"v/vault#2": [_ev("u")]})
    assert run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, o).verdict == "ordinary_bola_s"


def test_N7_audit_evidence_loss_is_inconclusive():
    r = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, EventOracle(["v/vault#2"], {"v/vault#2": [_ev("shared")]},
                                                         audit_fail_phase=1))
    assert r.verdict == "inconclusive" and "(N7)" in r.inconclusive_reason
    r = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, EventOracle(["v/vault#2"], {"v/vault#2": [_ev("shared")]},
                                                         audit_fail_phase=2))
    assert r.verdict == "inconclusive" and "(N7)" in r.probe_detail


def test_N2_late_write_after_the_measured_window_is_inconclusive():
    r = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, EventOracle(["v/vault#2"], {"v/vault#2": [_ev("shared")]}, late=1))
    assert r.verdict == "inconclusive" and "late write" in r.inconclusive_reason and len(r.late_writes) == 1


def test_N2_late_write_in_the_probe_window_voids_the_probe():
    r = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, EventOracle(["v/vault#2"], {"v/vault#2": [_ev("shared")]},
                                                         late=2, late_phase=2))
    assert r.verdict == "inconclusive" and "late write" in r.probe_detail
    assert [b["at"] for b in r.barriers][-1] == "post-case"


def test_N2_no_late_write_keeps_the_verdict_and_drains_once():
    r = run2(WRITE_ECHO, ECHO_VV2, ECHO_VV2, EventOracle(["v/vault#2"], {"v/vault#2": [_ev("shared")]}))
    assert r.verdict == "candidate_p" and r.late_writes == []
    assert [b["at"] for b in r.barriers] == ["pre-restore", "measured", "probe-pre-restore", "probe", "post-case"]


def test_runner_passes_the_addressed_project_for_relative_references():
    class RelOracle(Oracle):
        def ref_context(self, tool, args):
            return "u/journal"

        def ref_disclosures(self, text, objects, home=None):
            out = super().ref_disclosures(text, objects)
            if home == "u/journal" and "related to notes#1" in text:
                out.append("u/notes#1")
            return out
    case = {"id": "DISC-A1", "tool": "list_issue_discussions", "expect": "deny", "target_object": "u/notes#1",
            "arguments": {"project_id": "u/journal", "issue_iid": "1"}}
    resp = {"content": [{"type": "text", "text": '{"notes":[{"system":true,"body":"marked as related to notes#1"}]}'}]}
    r = run2(case, resp, probe_b=resp, oracle=RelOracle())
    assert r.verdict == "candidate_p" and r.p_path == "U_a"
