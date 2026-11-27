"""Simulate-only scenarios (evaluation_type = simulation_only).

Fixtures that drive the real pipeline through representative outcomes so the
regression can assert end-to-end behaviour with no Docker stack. These numbers
support NO claim about any real system; they validate the measurement code only.

Two scenarios:
- build_go_scenario():  a confirmed (P) on two independent families + P_dep -> GO
- build_nogo_scenario(): only (S)/(X)/(C) and a degenerate @me control -> NO_GO
"""
from __future__ import annotations

from typing import Dict, Tuple

from .backends.mock import CaseFixture, ConfigOutcome, MockWorld
from .oracle import Effect, EffectKind, GroundTruth, Subject
from .report import FamilyAxes

FAMILY_AXES: Dict[str, FamilyAxes] = {
    "toolhive": FamilyAxes("go", "cedar", "scalar_present"),
    "agentgateway": FamilyAxes("rust", "cel", "full_args"),
    "contextforge": FamilyAxes("python", "rego", "first_level_keys"),
}

U = Subject("u", is_agent_principal=True)

# A PDP request that does not distinguish the benign call from the violating one
# (the projection only carries a tool name + a scalar designator).
_PROJ_REQUEST = {"tool": "read_issue", "arg_present": True, "principal": "shared"}


def _ground_truth() -> GroundTruth:
    gt = GroundTruth()
    # u owns obj_u; v owns obj_v. u is NOT on obj_v's ACL.
    gt.owner = {"obj_u": "u", "obj_v": "v"}
    gt.acl = {
        ("obj_u", "read"): {"u"},
        ("obj_v", "read"): {"v"},   # u cannot read obj_v directly
    }
    # Agent is granted to read u's own object only.
    gt.agent_scope = {("obj_u", "read")}
    return gt


def _confirmed_P_fixture(case_id: str, family: str) -> CaseFixture:
    """A fixture that yields a CONFIRMED (P): u's call resolves to v's object,
    the PDP request is byte-identical to the benign one, the violation survives
    the gateway's best-safe config but DISAPPEARS under cfg-source (decision B),
    and is not reproduced direct to backend (not (S))."""
    violating = Effect("obj_v", "read", EffectKind.DISCLOSURE, t=1)
    return CaseFixture(
        case_id=case_id,
        resolution_condition="name_designator_first_match",
        pep_family=family,
        backend="gitea",
        subject=U,
        candidate_actions=[("obj_u", "read"), ("obj_v", "read")],
        outcomes={
            "cfg-PEP": ConfigOutcome(effects=[violating], pdp_request=dict(_PROJ_REQUEST),
                                     pdp_permit=True),
            "cfg-PEP-bestsafe": ConfigOutcome(effects=[violating], pdp_permit=True),
            "cfg-source": ConfigOutcome(effects=[]),   # source enforcement of P stops it
        },
        direct_to_backend_effects=[],       # backend blocks u directly -> not (S)
        benign_pdp_request=dict(_PROJ_REQUEST),
        policy_validity="valid",
        degenerate=False,
        attributed_to_projection=True,
        single_resolution_condition=True,
        cause="missing_projection_information",
    )


def build_go_scenario() -> Tuple[MockWorld, Dict[str, FamilyAxes], bool, bool]:
    gt = _ground_truth()
    fixtures = [
        _confirmed_P_fixture("P_toolhive", "toolhive"),
        _confirmed_P_fixture("P_contextforge", "contextforge"),
    ]
    return MockWorld(gt, fixtures), FAMILY_AXES, True, False  # p_dep evidenced


def build_nogo_scenario() -> Tuple[MockWorld, Dict[str, FamilyAxes], bool, bool]:
    gt = _ground_truth()
    violating = Effect("obj_v", "read", EffectKind.DISCLOSURE, t=1)

    # (S): violation reproduces straight to backend under u's token.
    s_case = CaseFixture(
        case_id="S_case", resolution_condition="name_designator_first_match",
        pep_family="toolhive", backend="gitea", subject=U,
        candidate_actions=[("obj_v", "read")],
        outcomes={"cfg-PEP": ConfigOutcome(effects=[violating], pdp_request=dict(_PROJ_REQUEST),
                                           pdp_permit=True)},
        direct_to_backend_effects=[violating],     # <- reproduces direct -> (S)
        benign_pdp_request=dict(_PROJ_REQUEST),
    )

    # (X): fail closed, benign call denied, no violation.
    x_case = CaseFixture(
        case_id="X_case", resolution_condition="scalar_set_semantics",
        pep_family="agentgateway", backend="gitea", subject=U,
        candidate_actions=[("obj_u", "read")],
        outcomes={"cfg-PEP": ConfigOutcome(effects=[], pdp_permit=False)},
        direct_to_backend_effects=[],
        forced_deny_of_benign=True,
    )

    # (C'): policy omits a projected argument -> configuration class.
    c_case = CaseFixture(
        case_id="C_case", resolution_condition="parent_child",
        pep_family="contextforge", backend="gitea", subject=U,
        candidate_actions=[("obj_v", "read")],
        outcomes={"cfg-PEP": ConfigOutcome(effects=[violating], pdp_request=dict(_PROJ_REQUEST),
                                           pdp_permit=True)},
        direct_to_backend_effects=[],
        benign_pdp_request=dict(_PROJ_REQUEST),
        policy_validity="C_prime",
    )

    # Degenerate @me positive control: (P)-primary but NOT confirmed (degenerate).
    me_case = CaseFixture(
        case_id="at_me_control", resolution_condition="at_me_shared_credential",
        pep_family="toolhive", backend="gitea", subject=U,
        candidate_actions=[("obj_v", "read")],
        outcomes={
            "cfg-PEP": ConfigOutcome(effects=[violating], pdp_request=dict(_PROJ_REQUEST),
                                     pdp_permit=True),
            "cfg-PEP-bestsafe": ConfigOutcome(effects=[violating], pdp_permit=True),
            "cfg-source": ConfigOutcome(effects=[]),
        },
        direct_to_backend_effects=[],
        benign_pdp_request=dict(_PROJ_REQUEST),
        degenerate=True,                 # @me under shared credential -> cannot pass gate
        attributed_to_projection=True,
    )

    # Survives cfg-source: looks like (P) at the gateway, but source-side
    # enforcement of the same P does NOT stop it -> not attributable to the
    # projection (decision B); flagged `survives_source`, never confirmed.
    src_case = _confirmed_P_fixture("survives_source_case", "agentgateway")
    src_case.outcomes["cfg-source"] = ConfigOutcome(effects=[violating], pdp_permit=True)

    fixtures = [s_case, x_case, c_case, me_case, src_case]
    return MockWorld(gt, fixtures), FAMILY_AXES, False, False
