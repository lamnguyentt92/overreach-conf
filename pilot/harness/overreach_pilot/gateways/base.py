"""Gateway (PEP) adapter interface.

A gateway adapter sends a tool call through the PEP and MUST return the raw PDP
request bytes it emitted (for the witness pair, §6.3) and the PDP decision,
alongside whatever effects the backend oracle then observes. It captures, it does
not judge: whether an effect is a violation is the oracle's call, not the
gateway's response code (§5.1).

Real adapters (ToolHive, agentgateway) are coded to the documented AuthZEN /
Cedar request formats and RECORD the actual bytes; a mismatch against the
documented contract is flagged by the contract-conformance test, not silently
coerced. Wiring is completed in v0.2.0 against operator-resolved versions.
"""
from __future__ import annotations

import abc
from typing import Optional, Tuple


class Gateway(abc.ABC):
    family: str
    codebase: str
    policy_language: str
    projection_mechanism: str

    @abc.abstractmethod
    def send(self, tool: str, args: dict, credential: str) -> Tuple[dict, bool]:
        """Send a call through the PEP. Returns (raw_pdp_request, pdp_permit)."""

    @abc.abstractmethod
    def capture_pdp_request(self, tool: str, args: dict, credential: str) -> dict:
        """Return the exact PDP request bytes for this call (witness pair)."""
