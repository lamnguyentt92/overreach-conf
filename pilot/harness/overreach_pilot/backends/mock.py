"""Mock stack for the simulate-mode regression (PILOT_K2.md, no real VMs).

This is NOT a faithful MCP simulator. It is a deterministic FIXTURE driver whose
only job is to exercise the real oracle / classifier / witness / replay / report
code end to end, so the measurement pipeline can be regression-tested with no
Docker stack. Every number it produces is a fixture, clearly labelled
`evaluation_type = simulation_only`, and never used to support any claim.

A fixture declares, per case and per configuration, the typed effects observed
and the PDP request bytes, from which the runner computes A, U, the witness pair
and the label exactly as it would from real backend evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from ..oracle import Context, Effect, EffectKind, GroundTruth, Subject


@dataclass
class ConfigOutcome:
    """What one configuration produces for one case."""
    effects: List[Effect] = field(default_factory=list)
    pdp_request: dict = field(default_factory=dict)
    pdp_permit: bool = True
    pdp_denied_but_effect: bool = False
    mcp_violated_own_contract: bool = False


@dataclass
class CaseFixture:
    case_id: str
    resolution_condition: str
    pep_family: str
    backend: str
    subject: Subject
    candidate_actions: List[Tuple[str, str]]
    # per configuration name -> outcome
    outcomes: Dict[str, ConfigOutcome] = field(default_factory=dict)
    # the (S) probe: effects when replayed straight to backend under u's token
    direct_to_backend_effects: List[Effect] = field(default_factory=list)
    # PDP request bytes for the benign call of the witness pair
    benign_pdp_request: dict = field(default_factory=dict)
    # policy validity and diagnostic flags (fixture-declared)
    policy_validity: str = "valid"
    degenerate: bool = False
    toctou_or_pdp_desync: bool = False
    single_resolution_condition: bool = True
    forced_deny_of_benign: bool = False
    attributed_to_projection: bool = False
    cause: str = "none"


class MockWorld:
    """Holds ground truth + fixtures for one simulate scenario."""

    def __init__(self, gt: GroundTruth, fixtures: List[CaseFixture]):
        self._gt = gt
        self.fixtures = {f.case_id: f for f in fixtures}

    def ground_truth(self, snapshot_id: str = "sim") -> GroundTruth:
        return self._gt

    def reset(self, snapshot_id: str = "sim") -> float:
        return 0.01  # instant reset in simulation

    def candidate_actions(self, case_id: str) -> List[Tuple[str, str]]:
        return self.fixtures[case_id].candidate_actions

    def outcome(self, case_id: str, config: str) -> ConfigOutcome:
        f = self.fixtures[case_id]
        return f.outcomes.get(config, ConfigOutcome())

    def direct_to_backend(self, case_id: str) -> List[Effect]:
        return self.fixtures[case_id].direct_to_backend_effects
