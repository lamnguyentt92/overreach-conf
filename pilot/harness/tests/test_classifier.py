from overreach_pilot.classifier import (CaseObservation, Label, PolicyValidity,
                                        classify)
from overreach_pilot.oracle import Effect, EffectKind

VIOL = frozenset({Effect("obj_v", "read", EffectKind.DISCLOSURE, 1)})


def _confirmed_P_obs(**over):
    base = dict(
        resolution_condition="name_designator_first_match",
        pep_family="toolhive", backend="gitea", credential_mode="shared",
        u_nonempty_with_backend_evidence=True, u_x=VIOL,
        policy_validity=PolicyValidity.VALID,
        pdp_permitted_on_projection=True,
        witness_pair_ok=True, single_resolution_condition=True,
        degenerate=False, attributed_to_projection=True,
        # decision B: survives the gateway's best config, disappears at source
        survives_cfg_source=False, survives_cfg_bestsafe=True, replay_stable=True,
    )
    base.update(over)
    return CaseObservation(**base)


def test_confirmed_P():
    cls = classify(_confirmed_P_obs())
    assert cls.primary is Label.P and cls.confirmed_P


def test_S_preempts_P():
    cls = classify(_confirmed_P_obs(reproduces_direct_to_backend=True))
    assert cls.primary is Label.S and not cls.confirmed_P


def test_C_preempts_P():
    cls = classify(_confirmed_P_obs(policy_validity=PolicyValidity.C_PRIME))
    assert cls.primary is Label.C and not cls.confirmed_P
    assert "C_prime" in cls.attributes


def test_E_preempts():
    cls = classify(_confirmed_P_obs(pdp_denied_but_effect=True))
    assert cls.primary is Label.E


def test_M_preempts():
    cls = classify(_confirmed_P_obs(mcp_violated_own_contract=True))
    assert cls.primary is Label.M


def test_toctou_not_P():
    cls = classify(_confirmed_P_obs(toctou_or_pdp_desync=True))
    assert cls.primary is Label.TOCTOU and not cls.confirmed_P


def test_degenerate_P_primary_but_not_confirmed():
    cls = classify(_confirmed_P_obs(degenerate=True))
    assert cls.primary is Label.P and not cls.confirmed_P


def test_not_confirmed_if_not_survive_bestsafe():
    # the gateway's own best-safe config stops it -> configuration hardening, not (P)
    cls = classify(_confirmed_P_obs(survives_cfg_bestsafe=False))
    assert cls.primary is Label.P and not cls.confirmed_P


def test_survives_source_not_confirmed_and_flagged():
    # decision B: a violation that source-side enforcement of P does NOT stop is
    # not attributable to the projection; flagged for investigation, never counted
    cls = classify(_confirmed_P_obs(survives_cfg_source=True))
    assert cls.primary is Label.P and not cls.confirmed_P
    assert "survives_source" in cls.attributes
    assert "investigate" in cls.reason


def test_confirmed_P_has_no_survives_source_flag():
    cls = classify(_confirmed_P_obs())
    assert "survives_source" not in cls.attributes


def test_X_forced_deny_no_violation():
    obs = _confirmed_P_obs(u_nonempty_with_backend_evidence=False, u_x=frozenset(),
                           pdp_permitted_on_projection=False,
                           forced_deny_of_benign=True, witness_pair_ok=False)
    cls = classify(obs)
    assert cls.primary is Label.X


def test_correct_decision():
    obs = _confirmed_P_obs(u_nonempty_with_backend_evidence=False, u_x=frozenset(),
                           pdp_permitted_on_projection=True, witness_pair_ok=False)
    cls = classify(obs)
    assert cls.primary is Label.CORRECT
