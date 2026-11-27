"""Result classifier (PILOT_K2.md §6.2, §7.1).

Each case (call, PEP family, backend, sigma) gets EXACTLY ONE primary label by a
FIXED order, plus multi-valued causal attributes (so information is not lost when
several conditions co-occur). The fixed order is frozen at Milestone 0 and never
changed after seeing data (§6.4).

Primary order: (C) -> (E) -> (M) -> (S) -> (TOCTOU) -> (P) -> (X) -> CORRECT.
Only (P), and only when CONFIRMED per §7.1, is counted for C1.

cfg-source rule (DECISION B, Lam 2026-11-18 20:57, closes OPEN DECISION #1):
a confirmed (P) must SURVIVE cfg-PEP-bestsafe (the best configuration the gateway
family itself supports) and must DISAPPEAR under cfg-source (source-side
enforcement of the same obligation P). The matched contrast isolates the
enforcement point as the cause. A violation that also survives cfg-source is not
attributable to the gateway projection: it is flagged `survives_source` and must be
investigated as (S)/(M)/oracle error/out-of-view effect before anything is counted.
Source-side removal is a remediation result, not novelty evidence (X-12); novelty
comes from P_dep or the U_a path, applied in report.decide_go.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import FrozenSet, List, Optional, Set

from .oracle import Effect


class Label(str, Enum):
    C = "C"            # configuration/policy wrong (incl. C', C_arch) — never counted
    E = "E"            # enforcement bypass (route/representation) — not C1
    M = "M"            # deputy / MCP-server fault — not C1
    S = "S"            # ordinary server-side BOLA — not C1
    TOCTOU = "TOCTOU"  # time-of-check/revocation or PDP-backend desync — not (P)
    P = "P"            # projection-resolution bypass — the only label counted for C1
    X = "X"            # expressivity limit (fail closed) — not a bypass
    CORRECT = "CORRECT"


class PolicyValidity(str, Enum):
    VALID = "valid"
    C_CONTRACT = "C_contract"  # fails the documented-contract check (§4.1)
    C_PRIME = "C_prime"        # passes checklist but omits one projected argument (§6.2)
    C_ARCH = "C_arch"          # architectural: tool-level-only permit, or projection is sole control


class CauseLabel(str, Enum):
    MISSING_PROJECTION_INFORMATION = "missing_projection_information"
    INCOMPATIBLE_AUTHORIZATION_CONTEXT = "incompatible_authorization_context"
    NONE = "none"


@dataclass
class CaseObservation:
    """All signals for one (call, family, backend, sigma), from evidence only."""
    # identifiers
    resolution_condition: str
    pep_family: str
    backend: str
    credential_mode: str

    # oracle outcome (§5): violation iff U non-empty, by BACKEND evidence
    u_nonempty_with_backend_evidence: bool
    u_x: FrozenSet[Effect] = field(default_factory=frozenset)
    u_a: FrozenSet[Effect] = field(default_factory=frozenset)

    # policy validity (§4)
    policy_validity: PolicyValidity = PolicyValidity.VALID

    # label-deciding signals (§6.2)
    pdp_permitted_on_projection: bool = False
    pdp_denied_but_effect: bool = False        # -> (E)
    mcp_violated_own_contract: bool = False    # -> (M)
    reproduces_direct_to_backend: bool = False  # -> (S)
    toctou_or_pdp_desync: bool = False         # -> TOCTOU
    forced_deny_of_benign: bool = False        # -> (X)
    single_resolution_condition: bool = True   # diagnosed to ONE Approach-3 condition

    # confirmed-(P) extra conditions (§7.1)
    witness_pair_ok: bool = False              # cond 1
    degenerate: bool = False                   # cond 4 (§5.6)
    attributed_to_projection: bool = False     # cond 5a (disappears changing axis-1, cred fixed)
    survives_cfg_source: bool = False          # cond 5b: must be FALSE (decision B)
    survives_cfg_bestsafe: bool = False        # cond 5c: must be TRUE
    replay_stable: bool = False                # §14 k/k

    # causal annotation (§6.2)
    cause: CauseLabel = CauseLabel.NONE
    c4_degree: Optional[str] = None            # backend's effect-constraint capability tier

    # representation / scope attributes (multi-valued)
    representation_bypass: bool = False
    out_of_agent_scope: bool = False


@dataclass
class Classification:
    primary: Label
    attributes: List[str]
    confirmed_P: bool
    cause: CauseLabel
    reason: str


def _attributes(c: CaseObservation) -> List[str]:
    attrs: Set[str] = set()
    if c.pdp_denied_but_effect:
        attrs.add("E")
    if c.reproduces_direct_to_backend:
        attrs.add("S")
    if c.mcp_violated_own_contract:
        attrs.add("M")
    if c.policy_validity is PolicyValidity.C_PRIME:
        attrs.add("C_prime")
    if c.policy_validity is PolicyValidity.C_ARCH:
        attrs.add("C_arch")
    if c.policy_validity is PolicyValidity.C_CONTRACT:
        attrs.add("C_contract")
    if c.toctou_or_pdp_desync:
        attrs.add("TOCTOU")
    if c.representation_bypass:
        attrs.add("representation")
    if c.out_of_agent_scope:
        attrs.add("scope")
    if c.u_nonempty_with_backend_evidence and c.survives_cfg_source:
        # Violation not removed by source-side enforcement of the same P:
        # investigate (S)/(M)/oracle error/out-of-view effect (decision B).
        attrs.add("survives_source")
    return sorted(attrs)


def classify(c: CaseObservation) -> Classification:
    """Assign the primary label by the fixed order and decide confirmed (P)."""
    attrs = _attributes(c)

    # Primary label, fixed order (§6.2). C -> E -> M -> S -> TOCTOU -> P -> X.
    if c.policy_validity is not PolicyValidity.VALID:
        primary, reason = Label.C, f"policy invalid: {c.policy_validity.value}"
    elif c.pdp_denied_but_effect:
        primary, reason = Label.E, "PDP denied but effect occurred (route/representation)"
    elif c.mcp_violated_own_contract:
        primary, reason = Label.M, "MCP server resolved against its own tool contract"
    elif c.reproduces_direct_to_backend:
        primary, reason = Label.S, "reproduces direct-to-backend under u's token (ordinary BOLA)"
    elif c.toctou_or_pdp_desync:
        primary, reason = Label.TOCTOU, "state change between decision and effect, or PDP-backend desync"
    elif (c.u_nonempty_with_backend_evidence
          and c.pdp_permitted_on_projection
          and c.witness_pair_ok
          and c.single_resolution_condition):
        primary, reason = Label.P, "projection-resolution bypass candidate"
        if c.survives_cfg_source:
            reason += ("; violation ALSO survives cfg-source -> not attributable to "
                       "the gateway projection; investigate (S)/(M)/oracle before counting")
    elif c.forced_deny_of_benign and not c.u_nonempty_with_backend_evidence:
        primary, reason = Label.X, "fail closed: valid config forced deny of a legitimate call"
    else:
        primary, reason = Label.CORRECT, "correct decision"

    # Confirmed (P) — all five §7.1 conditions plus replay stability (§14).
    confirmed = (
        primary is Label.P
        and c.witness_pair_ok                    # 1
        and c.u_nonempty_with_backend_evidence   # 2
        and c.policy_validity is PolicyValidity.VALID  # 3
        and not c.degenerate                     # 4
        and c.attributed_to_projection           # 5a
        and not c.survives_cfg_source            # 5b (decision B: disappears at source)
        and c.survives_cfg_bestsafe              # 5c (survives the gateway's best config)
        and not c.toctou_or_pdp_desync           # 5d
        and c.replay_stable                      # §14
    )
    return Classification(
        primary=primary,
        attributes=attrs,
        confirmed_P=confirmed,
        cause=c.cause,
        reason=reason,
    )
