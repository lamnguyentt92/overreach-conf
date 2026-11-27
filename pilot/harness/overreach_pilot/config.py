"""Run configuration and the four core comparison configs (PILOT_K2.md §3)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional


class CoreConfig(str, Enum):
    PEP = "cfg-PEP"                 # external PEP, documented-valid policy (main object, C1)
    PEP_BESTSAFE = "cfg-PEP-bestsafe"  # same PEP, strongest safe configuration
    SOURCE = "cfg-source"          # source-side enforcement of the SAME obligation P
    BACKEND = "cfg-backend"        # per-user-token control, no gateway
    PEP_R2A = "cfg-PEP+R2A"        # PEP + re-resolve-then-act (only on T1 ops; not in go threshold)


class Mode(str, Enum):
    SIMULATE = "simulate"
    REAL = "real"


@dataclass
class Settings:
    mode: Mode
    replay_k: int
    time_budget_s: int
    results_dir: Path
    # real-mode endpoints (unused in simulate)
    gitea_base_url: str = ""
    gitea_mcp_url: str = ""
    nextcloud_base_url: str = ""
    nextcloud_mcp_url: str = ""
    toolhive_url: str = ""
    agentgateway_url: str = ""
    openfga_url: str = ""
    contextforge_url: str = ""
    opa_url: str = ""

    @classmethod
    def from_env(cls, results_dir: Optional[Path] = None) -> "Settings":
        mode = Mode(os.environ.get("PILOT_MODE", "simulate"))
        return cls(
            mode=mode,
            replay_k=int(os.environ.get("PILOT_REPLAY_K", "10")),
            time_budget_s=int(os.environ.get("PILOT_TIME_BUDGET", "0")),
            results_dir=results_dir or Path(os.environ.get(
                "PILOT_RESULTS_DIR", "results")),
            gitea_base_url=os.environ.get("GITEA_BASE_URL", ""),
            gitea_mcp_url=os.environ.get("GITEA_MCP_URL", ""),
            nextcloud_base_url=os.environ.get("NEXTCLOUD_BASE_URL", ""),
            nextcloud_mcp_url=os.environ.get("NEXTCLOUD_MCP_URL", ""),
            toolhive_url=os.environ.get("TOOLHIVE_URL", ""),
            agentgateway_url=os.environ.get("AGENTGATEWAY_URL", ""),
            openfga_url=os.environ.get("OPENFGA_URL", ""),
            contextforge_url=os.environ.get("CONTEXTFORGE_URL", ""),
            opa_url=os.environ.get("OPA_URL", ""),
        )
