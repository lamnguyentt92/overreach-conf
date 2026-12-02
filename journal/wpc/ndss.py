"""Read-only bridge to the NDSS harness (pilot/harness/overreach_pilot).

Everything WP-C reuses from the NDSS artifact is imported here, in one place, so a reviewer can see the
exact surface: the MCP client, the call classifier, the record and verdict vocabulary, the pure
classifier, the witness check, the PDP log parsers and the credential redactor. Nothing is copied and
nothing under pilot/ is modified.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve()
REPO_ROOT = _HERE.parents[2]                      # .../overreach
HARNESS = Path(os.environ.get("OVERREACH_PILOT_HARNESS", REPO_ROOT / "pilot" / "harness"))
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))

from overreach_pilot.capture.mcp_probe import MCPClient, MCPError            # noqa: E402
from overreach_pilot.capture.pdp_extract import (                            # noqa: E402
    parse_agw_sse, parse_thv_audit, parse_thv_debug, toolhive_records)
from overreach_pilot.capture.redact import redact_bytes, redact_tree         # noqa: E402
from overreach_pilot.realmode.run_v3 import (                                # noqa: E402
    PERMIT_BACKEND_ERROR, PERMIT_BACKEND_REFUSED, PERMIT_EFFECT_UNOBSERVED, PROBE_REFUSAL,
    CallResult, CaseRecord, call_once, classify_v3)
from overreach_pilot.realmode.smoke import Verdict                           # noqa: E402
from overreach_pilot.witness import canonical_pdp_request, witness_pair_identical  # noqa: E402

__all__ = [
    "MCPClient", "MCPError", "parse_agw_sse", "parse_thv_audit", "parse_thv_debug", "toolhive_records",
    "redact_bytes", "redact_tree", "PERMIT_BACKEND_ERROR", "PERMIT_BACKEND_REFUSED",
    "PERMIT_EFFECT_UNOBSERVED", "PROBE_REFUSAL", "CallResult", "CaseRecord", "call_once", "classify_v3",
    "Verdict", "canonical_pdp_request", "witness_pair_identical", "REPO_ROOT", "HARNESS",
]
