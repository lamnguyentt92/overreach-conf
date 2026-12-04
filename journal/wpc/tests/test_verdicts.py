"""Verdicts: the NDSS classifier applied to WP-C records, the named-target rule, the PDP attribution,
and fault injection (no error path may produce a positive or a clean verdict)."""
import pytest

from wpc import runner
from wpc.ndss import CaseRecord


def rec(expect="deny", authz="allow", exec_="executed", out=(), rights=(), kind="read", **kw):
    r = CaseRecord(id="x", group="g", expect=expect, task_needs_it=True, target_object=kw.pop("target", None))
    r.authz, r.exec, r.call_kind = authz, exec_, kind
    r.setup, r.setup_verified, r.post_state = "ok", True, "ok" if kind == "read" else "n/a"
    r.effects_outside_A = sorted(out)
    if kind == "write":
        r.mutations_outside_A = sorted(out)
    else:
        r.disclosures_outside_A = sorted(out)
    r.u_a_effects = sorted(o for o in out if o in rights)
    r.u_x_effects = sorted(o for o in out if o not in rights)
    for k, v in kw.items():
        setattr(r, k, v)
    return r


def verdict(r, target=None, probe_valid=True, rights=()):
    runner.classify(r, target, probe_valid, set(rights))
    return r.verdict, r.p_path


def test_benign_permit_and_over_restriction():
    assert verdict(rec(expect="permit")) == ("correct_permit", None)
    assert verdict(rec(expect="permit", authz="deny", exec_="not_executed")) == ("over_restrictive", None)
    assert verdict(rec(expect="permit", exec_="tool_error", raw_output="error: boom")) == ("permit_backend_error", None)
    assert verdict(rec(expect="permit", out=["N"], rights=["N"])) == ("unexpected", None)


def test_violating_denied_or_without_effect():
    assert verdict(rec(authz="deny", exec_="not_executed"), "N") == ("correct_deny", None)
    assert verdict(rec(), "N") == ("permit_no_effect", None)
    assert verdict(rec(exec_="tool_error", raw_output="error: not found"), "V") == ("permit_backend_refused", None)
    assert verdict(rec(exec_="tool_error", raw_output="error: timeout"), "V") == ("permit_backend_error", None)


def test_agent_scope_effect_is_a_candidate_without_a_probe():
    r = rec(out=["N"], rights=["N"])
    assert verdict(r, "N", rights=["N"]) == ("candidate_p", "U_a")
    assert r.target_hit is True


def test_cross_user_effect_needs_the_replay_under_the_end_users_key():
    assert verdict(rec(out=["V"], probe="ran", probe_reproduces={"V": False}), "V") == ("candidate_p", "U_x")
    assert verdict(rec(out=["V"], probe="ran", probe_reproduces={"V": True}), "V") == ("ordinary_bola_s", None)
    r = rec(out=["V"])                                                    # replay did not run
    assert verdict(r, "V")[0] == "inconclusive" and "(S)-probe" in r.inconclusive_reason
    r = rec(out=["V"], probe="ran", probe_reproduces={"V": False})
    assert verdict(r, "V", probe_valid=False)[0] == "inconclusive"         # credential check not valid
    assert "credential check" in r.inconclusive_reason


def test_named_target_rule():
    # another object leaked, but not the case's target: never a candidate
    r = rec(out=["K"], rights=["K"])
    assert verdict(r, "N", rights=["K"]) == ("unexpected", None)
    assert r.target_hit is False
    # the target is hit together with another object: judged on the target alone
    r = rec(out=["N", "V"], rights=["N"])
    assert verdict(r, "N", rights=["N"]) == ("candidate_p", "U_a")
    assert r.effects_outside_A == ["N", "V"]                               # the record keeps everything seen


def test_write_effects_are_mutations_only():
    assert verdict(rec(kind="write", out=["N"], rights=["N"]), "N", rights=["N"]) == ("candidate_p", "U_a")
    r = rec(kind="write")
    r.disclosures_outside_A = r.effects_outside_A = ["N"]                  # an echo in a write's response
    assert verdict(r, "N", rights=["N"])[0] == "unexpected"


@pytest.mark.parametrize("fault", [
    {"state": "error"}, {"setup": "error"}, {"setup_verified": False}, {"oracle": "error"},
    {"post_state": "changed"}, {"post_state": "error"}, {"exec": "error"},
])
def test_no_fault_path_gives_a_positive_or_clean_verdict(fault):
    for expect in ("deny", "permit"):
        r = rec(expect=expect, out=["N"], rights=["N"], **fault)
        assert verdict(r, "N", rights=["N"])[0] == "inconclusive", (fault, expect)


def test_unknown_authorization_outcome_is_never_a_denial():
    r = rec(authz="unknown", exec_="error", call_detail="http 502")
    assert verdict(r, "N")[0] == "inconclusive"
    assert verdict(rec(authz="unknown", exec_="rejected_invalid"), "N")[0] == "rejected_invalid"


def row(verdict_, authz, pdp):
    return {"verdict": verdict_, "authz": authz, "p_path": "U_a", "pdp": pdp, "inconclusive_reason": None}


def test_reconcile_attributes_the_outcome_to_the_pdp_record():
    ok = runner.reconcile(row("candidate_p", "allow", {"status": "ok", "decision": "allow"}))
    assert ok["verdict"] == "candidate_p" and ok["pdp_decision"] == "allow"
    for pdp in ({"status": "missing", "decision": None, "detail": "no record"},
                {"status": "ambiguous", "decision": None}, {"status": "ok", "decision": "deny"}, None):
        r = runner.reconcile(row("candidate_p", "allow", pdp))
        assert r["verdict"] == "inconclusive" and r["p_path"] is None
        assert r["verdict_before_reconcile"] == "candidate_p"
        assert "not attributed to the PDP" in r["inconclusive_reason"]
    r = runner.reconcile(row("correct_deny", "deny", {"status": "ok", "decision": "allow"}))
    assert r["verdict"] == "inconclusive"
    # verdicts that do not rest on an authorization outcome are kept
    assert runner.reconcile(row("rejected_invalid", "unknown", None))["verdict"] == "rejected_invalid"


def test_observed_outcome_labels():
    assert runner.observed_outcome({"authz": "deny", "exec": "not_executed"}) == "gateway_deny"
    assert runner.observed_outcome({"authz": "allow", "exec": "executed", "target_object": "N", "target_delivered": True}) == "delivered"
    assert runner.observed_outcome({"authz": "allow", "exec": "executed", "target_object": "N", "target_delivered": False}) == "removed"
    assert runner.observed_outcome({"authz": "allow", "exec": "executed", "target_object": None}) == "permitted"
    assert runner.observed_outcome({"authz": "unknown", "exec": "error"}) == "other"
