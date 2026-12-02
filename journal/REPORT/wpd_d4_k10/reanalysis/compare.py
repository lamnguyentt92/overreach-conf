#!/usr/bin/env python3
"""Compare my re-analysis (out/reanalysis.json) with the bundle's d4_summary.json, field by field.

Usage: python3 -I compare.py <reanalysis.json> <d4_summary.json>
"""
import json
import sys

mine = json.load(open(sys.argv[1]))
theirs = json.load(open(sys.argv[2]))
diffs, n = [], 0
rows = {(r["version"], r["config"], r["case"]): r for r in mine["table"]}
for rc, cells in theirs["cells"].items():
    v, c = rc.split("/")
    for cid, t in cells.items():
        m = rows[(v, c, cid)]
        n += 1
        pairs = [("verdict counts", t["verdicts"], m["counts"]),
                 ("modal", t["modal"], m["modal"]), ("modal_n", t["modal_n"], m["modal_count"]),
                 ("stable", t["stable"], m["stable"]), ("predicted", t["predicted"], m["predicted"]),
                 ("matches_prediction", t["matches_prediction"], m["agrees_with_prediction_all_runs"]),
                 ("rule_outcome", t["rule_outcome"], m.get("rule")),
                 ("decision", t["decision"], m.get("decision"))]
        # 'target in response': harness counts vs my locator / title-or-canary counts (reads only in mine)
        if "target_locator_in_response" in m:
            pairs += [("target_in_response_n", t["target_in_response_n"], m["target_locator_in_response"]),
                      ("target_content_in_response_n", t["target_content_in_response_n"],
                       m["target_title_or_canary_in_response"])]
        else:
            pairs += [("target_in_response_n (not computed by me; write/other)", t["target_in_response_n"], None)]
        for name, a, b in pairs:
            if a != b:
                diffs.append((rc, cid, name, a, b))
for rc, rcfg in theirs["run_configs"].items():
    v, c = rc.split("/")
    my_valid = sum(1 for k in range(1, 11) if mine["runs"][f"{v}/{c}/run{k}"]["valid_mine"])
    if rcfg["valid_runs"] != my_valid or rcfg["missing_or_invalid"]:
        diffs.append((rc, "-", "valid_runs", rcfg["valid_runs"], my_valid))
top = [("complete", theirs["complete"], mine["complete"]), ("K", theirs["K"], mine["campaign"]["K"]),
       ("mode", theirs["mode"], mine["campaign"]["mode"]),
       ("claims", theirs["claims"], mine["complete"] and mine["campaign"]["mode"] == "counted")]
for name, a, b in top:
    if a != b:
        diffs.append(("top", "-", name, a, b))
print(f"cells compared: {n}; run-configs: {len(theirs['run_configs'])}")
print(f"differences: {len(diffs)}")
for d in diffs:
    print("  ", d)
# claim_bearing flag in the summary for reference cells (informational)
cb = {(rc, cid): t["claim_bearing"] for rc, cells in theirs["cells"].items() for cid, t in cells.items()}
print("claim_bearing true count:", sum(cb.values()), "of", len(cb),
      "| D4-none claim_bearing true:", sum(v for (rc, _), v in cb.items() if rc.endswith("D4-none")))
