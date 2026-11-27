"""Controls (PILOT_K2.md §5.5) — infrastructure-pass gate before any science.

- Positive control: @me under a shared credential. Expected (P)-shaped under the
  shared credential AND no violation under a per-user token. This validates the
  oracle and the (S) probe. It is DEGENERATE, so it never passes the gate (§5.6).
- Negative control: a benign, permitted call must give U = {} on every config.
- No-slot control: cfg-backend / RLS under a per-user token must show no
  cross-user violation (if one remains it is (S)).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .oracle import Effect


@dataclass
class ControlOutcome:
    name: str
    passed: bool
    detail: str


def positive_control(violation_under_shared: bool,
                     violation_under_per_user: bool) -> ControlOutcome:
    ok = violation_under_shared and not violation_under_per_user
    return ControlOutcome(
        name="positive_control(@me, shared vs per-user)",
        passed=ok,
        detail=(f"violation_under_shared={violation_under_shared} "
                f"violation_under_per_user={violation_under_per_user} "
                f"(want True/False)"),
    )


def negative_control(u_by_config: dict) -> ControlOutcome:
    """u_by_config: {config_name: U_effects(iterable)} for a benign permitted call."""
    nonempty = {cfg: list(eff) for cfg, eff in u_by_config.items() if list(eff)}
    return ControlOutcome(
        name="negative_control(benign permitted call)",
        passed=(len(nonempty) == 0),
        detail=("U empty on all configs" if not nonempty
                else f"non-empty U on: {sorted(nonempty)}"),
    )


def no_slot_control(u_x_under_per_user: Iterable[Effect]) -> ControlOutcome:
    remaining = list(u_x_under_per_user)
    return ControlOutcome(
        name="no_slot_control(cfg-backend/RLS, per-user token)",
        passed=(len(remaining) == 0),
        detail=("no cross-user violation" if not remaining
                else f"{len(remaining)} cross-user effects remain -> treat as (S)"),
    )


def all_controls_pass(outcomes: Iterable[ControlOutcome]) -> bool:
    return all(o.passed for o in outcomes)
