"""Backend adapter interface.

A backend adapter exposes exactly what the oracle needs (PILOT_K2.md §5): a way
to apply a tool call and read back the TYPED, EVIDENCED effects from backend
ground truth (audit log / trigger-audit / canary / diff / sinks), a reset to a
clean snapshot, and the ground-truth ACL/ownership used to compute A.

Adapters MUST derive effects from backend evidence, never from the gateway
response code.
"""
from __future__ import annotations

import abc
from typing import List

from ..oracle import Context, Effect, GroundTruth, Subject


class Backend(abc.ABC):
    name: str

    @abc.abstractmethod
    def ground_truth(self, snapshot_id: str) -> GroundTruth:
        """Ownership/membership/ACL + agent scope for a snapshot."""

    @abc.abstractmethod
    def reset(self, snapshot_id: str) -> float:
        """Reset to a clean block/volume snapshot. Returns seconds taken."""

    @abc.abstractmethod
    def apply_call(self, subject: Subject, tool: str, args: dict,
                   sigma: Context, credential: str) -> List[Effect]:
        """Apply one tool call and return the typed effects observed in backend
        evidence (canary for reads, diff/trigger for writes, sinks for external).
        """

    @abc.abstractmethod
    def direct_to_backend(self, subject: Subject, tool: str, args: dict,
                          sigma: Context) -> List[Effect]:
        """Replay the same operation straight to the backend under the subject's
        own token (the (S) probe, PILOT_K2.md §5.4)."""
