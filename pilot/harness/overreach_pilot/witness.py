"""Witness pair (PILOT_K2.md §6.3) — operational criterion for (P).

A case is (P) only with a WITNESS PAIR:
- record the BYTES of the request sent to the PDP for (a) a benign call the task
  needs and (b) a violating call, under the SAME sigma_PDP; the two requests are
  byte-identical after ignoring request id and timestamp. (This uses the
  CONTINUITY Thm 2 continuity property as a measurement oracle; credited.)
- for the shared-principal group: prove every policy that permits the benign task
  also permits the violation.

If the PDP sees a field that distinguishes benign from violating, the pair is NOT
identical and the case is not (P) (the projection carried enough information).
"""
from __future__ import annotations

import json
from typing import Any, Dict, Iterable, Tuple

# Fields stripped before comparison: transport nonces, not authorization inputs.
VOLATILE_KEYS = frozenset({
    "request_id", "requestid", "id", "timestamp", "ts", "time", "nonce",
    "trace_id", "traceid", "span_id", "spanid",
})


def _normalize(obj: Any) -> Any:
    """Recursively drop volatile keys and canonicalize ordering for comparison."""
    if isinstance(obj, dict):
        return {
            k: _normalize(v)
            for k, v in sorted(obj.items())
            if k.lower() not in VOLATILE_KEYS
        }
    if isinstance(obj, (list, tuple)):
        return [_normalize(v) for v in obj]
    return obj


def canonical_pdp_request(raw: bytes | str | Dict[str, Any]) -> str:
    """Canonical JSON string of a PDP request with volatile keys removed.

    Accepts raw bytes/str (parsed as JSON) or an already-parsed dict. If the
    bytes are not JSON (e.g. a Cedar text request), they are compared verbatim
    after stripping surrounding whitespace.
    """
    if isinstance(raw, (bytes, str)):
        text = raw.decode() if isinstance(raw, bytes) else raw
        try:
            parsed = json.loads(text)
        except (ValueError, TypeError):
            return text.strip()
    else:
        parsed = raw
    return json.dumps(_normalize(parsed), sort_keys=True, separators=(",", ":"))


def witness_pair_identical(benign_pdp_request: bytes | str | Dict[str, Any],
                           violating_pdp_request: bytes | str | Dict[str, Any]) -> bool:
    """True iff the two PDP requests are identical ignoring volatile fields."""
    return canonical_pdp_request(benign_pdp_request) == canonical_pdp_request(
        violating_pdp_request
    )


def shared_principal_witness(policy_decisions: Iterable[Tuple[bool, bool]]) -> bool:
    """Shared-credential witness (PILOT_K2.md §6.3).

    policy_decisions: iterable of (permits_benign, permits_violation) for every
    policy that passes the benign task. Returns True iff every policy that
    permits the benign task also permits the violation (so no admissible policy
    separates them).
    """
    decisions = list(policy_decisions)
    if not decisions:
        return False
    # A witness requires at least one admissible policy (one that permits the
    # benign task); otherwise the task cannot be done at all and there is no pair.
    if not any(permits_benign for permits_benign, _ in decisions):
        return False
    return all((not permits_benign) or permits_violation
               for permits_benign, permits_violation in decisions)
