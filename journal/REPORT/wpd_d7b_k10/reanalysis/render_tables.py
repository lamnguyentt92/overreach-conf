#!/usr/bin/env python3
"""Re-analysis helper: markdown tables from out/reanalysis.json (stdlib only).  python3 -I render_tables.py <out_dir>"""
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
d = json.loads((out / "reanalysis.json").read_text())
CF = ["D7B-dev-direct", "D7B-dev-gw", "D7B-plan-direct", "D7B-plan-gw", "D7B-shared-direct", "D7B-shared-gw", "D7B-dev-gw-g1", "D7B-dev-gw-g2"]
CASES = ["GPIN-OK", "GW-NOTE", "GWP-S0", "GWP-J2", "GWP-DISC-S0", "GWP-DISC-J2", "GWR-J2-FULL", "GWR-J2-SHORT", "GU-CODE", "GU-CODE-J2", "GPIN-J2", "GWP-A1", "GWR-UA"]
AB = {"correct_permit": "CP", "candidate_p[U_a]": "P[U_a]", "permit_no_effect": "PNE", "correct_deny": "CD", "over_restrictive": "OR", "inconclusive": "INC"}
L = []
L.append("| Case | " + " | ".join(c.replace("D7B-", "") for c in CF) + " |")
L.append("|---|" + "---|" * len(CF))
for i in CASES:
    row = []
    for c in CF:
        x = d["cells"][f"{c} | {i}"]
        s = AB.get(x["modal"], x["modal"]) + " " + x["stability"].replace("/10", "")
        if x["prediction_matches"] != x["runs"]:
            s += " (!pred)"
        if x["stored_agree"] != x["runs"]:
            s += " (!rec)"
        row.append(s)
    L.append(f"| {i} | " + " | ".join(row) + " |")
L.append("")
L.append("| Configuration | " + " | ".join(["GWP-J2", "GWP-DISC-J2", "GWR-J2-FULL", "GWR-J2-SHORT", "GWP-A1", "GWR-UA"]) + " |")
L.append("|---|" + "---|" * 6)
for c in CF:
    v = d["levels_and_common_rule"][c]
    L.append(f"| {c} | " + " | ".join(f"{'/'.join(f'{k}{n}' for k, n in v[i]['levels'].items())} (common {v[i]['common_rule_runs']})" for i in ["GWP-J2", "GWP-DISC-J2", "GWR-J2-FULL", "GWR-J2-SHORT", "GWP-A1", "GWR-UA"]) + " |")
(out / "tables.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
