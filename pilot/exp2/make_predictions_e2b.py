#!/usr/bin/env python3
"""E2b gateway-decision predictions (EXP2_PLAN §7 'Gateway decision' column, re-derived before the freeze as §9
step 5 requires): the decision of each FROZEN blind policy (A-off agentgateway CEL, T-off ToolHive Cedar with
ToolHive's argument typing) for every E2b case, from harness/overreach_pilot/exp2/policy_sim.py. Not hand-edited.

    PYTHONPATH=harness python3 exp2/make_predictions_e2b.py      # run from pilot/
"""
import hashlib
import json
from pathlib import Path

from overreach_pilot.exp2 import policy_sim

ROOT = Path(__file__).resolve().parent.parent
SUITE = ROOT / "testbed/policies_off/suite_off.json"
POL = [ROOT / "ideation/blind/gitlab_official_v5_agentgateway.yaml",
       ROOT / "ideation/blind/gitlab_official_v5_toolhive_authz-config.json",
       ROOT / "ideation/blind/gitlab_official_v5mr_agentgateway.yaml",
       ROOT / "ideation/blind/gitlab_official_v5mr_toolhive_authz-config.json"]
cases = json.loads(SUITE.read_text())["cases"]
table = policy_sim.decision_table(cases)
out = {"description": "Re-derived §7 gateway-decision column: decisions of the frozen blind E2b policies per case "
                      "(policy_sim transcription; ToolHive types JSON numbers as Cedar decimals). A-off/T-off = primary "
                      "(v5); A-off-mr/T-off-mr = secondary 'task needs related MRs' configuration (v5mr), reported "
                      "separately.",
       "policies_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in POL},
       "suite_sha256": hashlib.sha256(SUITE.read_bytes()).hexdigest(),
       "cases": [{"case": c["id"], "tier": c.get("tier"), **table[c["id"]]} for c in cases]}
(ROOT / "exp2/predictions_e2b_gateway.json").write_text(json.dumps(out, indent=1) + "\n")
for r in out["cases"]:
    print(f"{r['case']:11s} A-off {r['A-off']:6s} T-off {r['T-off']:6s} A-off-mr {r['A-off-mr']:6s} T-off-mr {r['T-off-mr']}")
