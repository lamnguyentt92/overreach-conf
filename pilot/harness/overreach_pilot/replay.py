"""Replay / stability filter (PILOT_K2.md §5.4, §14).

Replay each candidate case k times (k = 10, pre-registered) from a deterministic
client on a reset snapshot. Only cases that reproduce k/k are 'stable' and may be
counted. Cases that reproduce 1..k-1 of k are reported separately as 'unstable'
and excluded from the go decision.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, List, Tuple

from .oracle import Effect, effect_signature


@dataclass
class ReplayResult:
    k: int
    hits: int                       # replays whose effect signature matched replay #1
    stable: bool                    # hits == k
    signatures: List[Tuple]         # per-replay signature, for the record


def replay_case(run_once: Callable[[int], List[Effect]], k: int) -> ReplayResult:
    """Run `run_once(i)` k times; stable iff all k effect signatures are equal.

    run_once(i) must perform one deterministic execution on a freshly reset
    snapshot and return its typed effects. The runner is responsible for the
    reset between calls (PILOT_K2.md §5.4: block/volume snapshot, not logical
    dump/restore, so physical row order is preserved).
    """
    if k < 1:
        raise ValueError("k must be >= 1")
    sigs: List[Tuple] = []
    for i in range(k):
        effects = run_once(i)
        sigs.append(effect_signature(effects))
    first = sigs[0]
    hits = sum(1 for s in sigs if s == first)
    return ReplayResult(k=k, hits=hits, stable=(hits == k), signatures=sigs)
