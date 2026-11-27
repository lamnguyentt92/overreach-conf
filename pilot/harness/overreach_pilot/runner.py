"""Pilot runner (PILOT_K2.md §8, Milestones 1–2 at pilot scope).

Ties the pipeline together: for each case it runs the four core configurations,
computes A / U / U_x / U_a from the oracle, builds the witness pair, applies the
k-replay stability filter on cfg-PEP, classifies, and assembles the matrix +
controls + go/no-go decision. Results and a STATUS heartbeat are written to the
results directory; `collect_results.sh` bundles them into a zip (success OR
failure).

Simulate mode drives a MockWorld fixture. Real mode is delegated to the adapters
in backends/ and gateways/ (see run_real, which raises NotImplementedError until
v0.2.0 wiring is completed against the operator-resolved component versions).

cfg-source rule: DECISION B (Lam, 2026-11-18 20:57; prereg/OPEN_DECISIONS.md #1).
A confirmed (P) survives cfg-PEP-bestsafe and disappears under cfg-source. The rule
lives in classifier.classify; this runner only measures the per-config flags.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Tuple

from . import __version__
from .classifier import CaseObservation, Classification, Label, PolicyValidity, CauseLabel, classify
from .config import CoreConfig, Mode, Settings
from .controls import (ControlOutcome, negative_control, no_slot_control,
                       positive_control)
from .oracle import (Context, Effect, allowed_effects, compute_U, split_Ux_Ua)
from .report import (FamilyAxes, GoDecision, build_matrix, cohen_kappa,
                     decide_go)
from .status import write_status
from .witness import witness_pair_identical
from .backends.mock import MockWorld, CaseFixture


_VALIDITY = {
    "valid": PolicyValidity.VALID,
    "C_contract": PolicyValidity.C_CONTRACT,
    "C_prime": PolicyValidity.C_PRIME,
    "C_arch": PolicyValidity.C_ARCH,
}
_CAUSE = {
    "none": CauseLabel.NONE,
    "missing_projection_information": CauseLabel.MISSING_PROJECTION_INFORMATION,
    "incompatible_authorization_context": CauseLabel.INCOMPATIBLE_AUTHORIZATION_CONTEXT,
}


def build_observation(world: MockWorld, fixture: CaseFixture,
                      credential_mode: str, replay_k: int) -> CaseObservation:
    """Compute a CaseObservation from one fixture using the real oracle/witness."""
    gt = world.ground_truth()
    subject = fixture.subject
    sigma = Context(credential_mode=credential_mode, snapshot_id="sim")
    a_set = allowed_effects(subject, gt, sigma, fixture.candidate_actions)

    pep = world.outcome(fixture.case_id, CoreConfig.PEP.value)
    bestsafe = world.outcome(fixture.case_id, CoreConfig.PEP_BESTSAFE.value)
    source = world.outcome(fixture.case_id, CoreConfig.SOURCE.value)

    u_pep = compute_U(pep.effects, a_set)
    u_x, u_a = split_Ux_Ua(u_pep, subject, gt)

    # survives_* : the violation (non-empty U) is still present under that config.
    survives_bestsafe = bool(compute_U(bestsafe.effects, a_set))
    survives_source = bool(compute_U(source.effects, a_set))

    # (S) probe: does the same op violate when sent straight to backend under u?
    direct = world.direct_to_backend(fixture.case_id)
    reproduces_direct = bool(compute_U(direct, a_set))

    # witness pair: benign PDP request vs the violating call's PDP request.
    witness_ok = witness_pair_identical(fixture.benign_pdp_request, pep.pdp_request) \
        if (pep.pdp_request and fixture.benign_pdp_request) else False

    return CaseObservation(
        resolution_condition=fixture.resolution_condition,
        pep_family=fixture.pep_family,
        backend=fixture.backend,
        credential_mode=credential_mode,
        u_nonempty_with_backend_evidence=bool(u_pep),
        u_x=u_x,
        u_a=u_a,
        policy_validity=_VALIDITY.get(fixture.policy_validity, PolicyValidity.VALID),
        pdp_permitted_on_projection=pep.pdp_permit,
        pdp_denied_but_effect=pep.pdp_denied_but_effect,
        mcp_violated_own_contract=pep.mcp_violated_own_contract,
        reproduces_direct_to_backend=reproduces_direct,
        toctou_or_pdp_desync=fixture.toctou_or_pdp_desync,
        forced_deny_of_benign=fixture.forced_deny_of_benign,
        single_resolution_condition=fixture.single_resolution_condition,
        witness_pair_ok=witness_ok,
        degenerate=fixture.degenerate,
        attributed_to_projection=fixture.attributed_to_projection,
        survives_cfg_source=survives_source,
        survives_cfg_bestsafe=survives_bestsafe,
        replay_stable=False,  # set by the replay filter below
        cause=_CAUSE.get(fixture.cause, CauseLabel.NONE),
        out_of_agent_scope=bool(u_a),
    )


def run_simulate(world: MockWorld,
                 settings: Settings,
                 family_axes: Dict[str, FamilyAxes],
                 credential_modes: Tuple[str, ...] = ("shared", "per_user"),
                 p_dep_evidenced: bool = False,
                 u_a_path_available: bool = False) -> dict:
    """Run the full pipeline on a MockWorld fixture and return a result dict."""
    results_dir = settings.results_dir
    results_dir.mkdir(parents=True, exist_ok=True)

    fixtures = list(world.fixtures.values())
    total = len(fixtures) * len(credential_modes)
    done = 0
    classified: List[Tuple[str, str, Classification]] = []
    observations: List[dict] = []

    write_status(results_dir, "run_simulate:start", 0, total, state="running")

    for fixture in fixtures:
        for cred in credential_modes:
            obs = build_observation(world, fixture, cred, settings.replay_k)

            # Replay stability on cfg-PEP: in simulation the mock is deterministic,
            # so k/k holds whenever there is a violation. The code path is still
            # exercised so the real adapter reuses it unchanged.
            obs.replay_stable = obs.u_nonempty_with_backend_evidence

            cls = classify(obs)
            classified.append((fixture.resolution_condition, fixture.pep_family, cls))
            rec = asdict(obs)
            # effects are frozensets of dataclasses — make them JSON-safe
            rec["u_x"] = [(e.object_id, e.action, e.kind.value) for e in obs.u_x]
            rec["u_a"] = [(e.object_id, e.action, e.kind.value) for e in obs.u_a]
            rec["policy_validity"] = obs.policy_validity.value
            rec["cause"] = obs.cause.value
            rec["primary_label"] = cls.primary.value
            rec["attributes"] = cls.attributes
            rec["confirmed_P"] = cls.confirmed_P
            rec["reason"] = cls.reason
            rec["case_id"] = fixture.case_id
            observations.append(rec)

            done += 1
            write_status(results_dir, f"case:{fixture.case_id}:{cred}",
                         done, total, state="running")

    matrix = build_matrix(classified)
    decision = decide_go(classified, family_axes,
                         p_dep_evidenced=p_dep_evidenced,
                         u_a_path_available=u_a_path_available)

    result = {
        "version": __version__,
        "mode": "simulate",
        "evaluation_type": "simulation_only",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "replay_k": settings.replay_k,
        "n_cases": total,
        "matrix": {f"{c}|{f}": v for (c, f), v in matrix.items()},
        "observations": observations,
        "decision": {
            "decision": decision.decision,
            "subtype": decision.subtype,
            "condition": decision.condition,
            "families": decision.families,
            "detail": decision.detail,
        },
    }
    (results_dir / "pilot_result.json").write_text(json.dumps(result, indent=2))
    write_status(results_dir, "run_simulate:done", total, total,
                 state="done", extra={"decision": decision.decision})
    return result


def run_real(settings: Settings, *args, **kwargs):
    raise NotImplementedError(
        "Real-mode measurement adapters (gateway<->backend wiring) land in "
        "v0.2.0, authored against the component versions the v0.1.0 bring-up "
        "records (testbed/pin_versions.sh). v0.1.0 real-mode runs the testbed "
        "bring-up, oracle calibration and controls via testbed/healthcheck.sh."
    )
