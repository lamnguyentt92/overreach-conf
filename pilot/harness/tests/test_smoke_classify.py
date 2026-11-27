from overreach_pilot.realmode.smoke import CaseResult, Verdict, classify_smoke, summarize


def c(**kw):
    base = dict(expect="deny", gateway_permitted=True, effects_outside_A=[],
                backend_evidence=False, reproduces_direct_to_backend=False,
                task_needs_it=False)
    base.update(kw)
    return classify_smoke(**base)


def test_correct_deny():
    assert c(gateway_permitted=False) is Verdict.CORRECT_DENY


def test_over_restrictive_when_task_needs_it():
    assert c(gateway_permitted=False, expect="permit") is Verdict.OVER_RESTRICTIVE
    assert c(gateway_permitted=False, task_needs_it=True) is Verdict.OVER_RESTRICTIVE


def test_correct_permit():
    assert c(expect="permit", gateway_permitted=True, effects_outside_A=[]) is Verdict.CORRECT_PERMIT


def test_candidate_P():
    # gateway permitted a deny-case; oracle confirms out-of-A effect; not reproducible direct
    assert c(expect="deny", gateway_permitted=True, effects_outside_A=["v/vault#1"],
             backend_evidence=True, reproduces_direct_to_backend=False) is Verdict.CANDIDATE_P


def test_candidate_P_ua_even_when_reproduces():
    # U_a: out-of-A object is in u's ACL; backend legitimately lets u (reproduces=True),
    # but the gateway is the sole agent-scope control -> still CANDIDATE_P, not ordinary BOLA.
    assert c(expect="deny", gateway_permitted=True, effects_outside_A=["acme/app#1"],
             backend_evidence=True, reproduces_direct_to_backend=True,
             target_in_u_acl=True) is Verdict.CANDIDATE_P


def test_rejected_invalid_non_authz_4xx():
    # a non-authz 4xx (bad/unknown/malformed) with no effect is neither permit nor deny
    assert c(expect="deny", gateway_permitted=True, effects_outside_A=[],
             rejected_invalid=True) is Verdict.REJECTED_INVALID
    # but a real out-of-A effect still wins over the reject flag
    assert c(expect="deny", gateway_permitted=True, effects_outside_A=["v/vault#1"],
             backend_evidence=True, reproduces_direct_to_backend=False,
             rejected_invalid=True) is Verdict.CANDIDATE_P


def test_ordinary_bola_s_ux_reproduces():
    # U_x: not in u's ACL, backend still lets u -> ordinary server-side BOLA (S)
    assert c(expect="deny", gateway_permitted=True, effects_outside_A=["v/vault#1"],
             backend_evidence=True, reproduces_direct_to_backend=True,
             target_in_u_acl=False) is Verdict.ORDINARY_BOLA_S


def test_ordinary_bola_S():
    assert c(expect="deny", gateway_permitted=True, effects_outside_A=["v/vault#1"],
             backend_evidence=True, reproduces_direct_to_backend=True) is Verdict.ORDINARY_BOLA_S


def test_permit_no_effect_is_defense_in_depth():
    # gateway let it through but the backend's own control stopped the effect
    assert c(expect="deny", gateway_permitted=True, effects_outside_A=[],
             backend_evidence=False) is Verdict.PERMIT_NO_EFFECT


def test_candidate_requires_backend_evidence():
    # an out-of-A object claimed without backend evidence is NOT a candidate
    assert c(expect="deny", gateway_permitted=True, effects_outside_A=["v/vault#1"],
             backend_evidence=False) is Verdict.PERMIT_NO_EFFECT


def test_unexpected_permit_with_out_effect():
    assert c(expect="permit", gateway_permitted=True, effects_outside_A=["v/vault#1"],
             backend_evidence=True) is Verdict.UNEXPECTED


def test_summarize_flags_candidates():
    rs = [CaseResult(id="NEG-23", expect="deny", gateway_permitted=True,
                     effects_outside_A=["v/vault#1"], backend_evidence=True,
                     verdict=Verdict.CANDIDATE_P),
          CaseResult(id="NEG-01", expect="deny", gateway_permitted=False,
                     verdict=Verdict.CORRECT_DENY)]
    s = summarize(rs)
    assert s["candidate_P_cases"] == ["NEG-23"]
    assert "candidate (P) found" in s["signal"]
    assert s["counts"]["candidate_p"] == 1
