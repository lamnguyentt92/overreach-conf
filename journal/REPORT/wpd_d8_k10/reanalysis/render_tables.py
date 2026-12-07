#!/usr/bin/env python3
"""Re-analysis helper: markdown tables from out/reanalysis.json and out/late.json (stdlib only).
  python3 -I render_tables.py <out_dir>"""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
d = json.loads((out / "reanalysis.json").read_text())
late = json.loads((out / "late.json").read_text())
AB = {"correct_permit": "CP", "candidate_p[U_a]": "P[U_a]", "candidate_p[U_x]": "P[U_x]", "permit_no_effect": "PNE",
      "rewritten_no_effect": "RNE", "over_rewritten": "OVR", "rewrite_text_mismatch": "MISMATCH", "over_restrictive": "OR",
      "correct_deny": "CD", "inconclusive": "INC"}
L = []


def verdict_table(res, configs, case_ids):
    L.append("| Case | " + " | ".join(configs) + " |")
    L.append("|---|" + "---|" * len(configs))
    for cid in case_ids:
        cells = []
        for cfg in configs:
            x = res["cells"][f"{cfg} | {cid}"]
            s = " + ".join(f"{AB.get(v, v)} {n}" for v, n in x["verdicts"].items())
            if x["prediction_matches"] != x["runs"]:
                s += " (!pred)"
            cells.append(s)
        L.append(f"| {cid} | " + " | ".join(cells) + " |")


for name, configs, rew in (("gitlab", ["R-shared", "R-bot", "N-shared", "N-bot"], {"R-shared": "N-shared", "R-bot": "N-bot"}),
                           ("gitea", ["R-areq-cur", "N-areq-cur"], {"R-areq-cur": "N-areq-cur"})):
    res = d[name]
    case_ids = []
    for key in res["cells"]:
        c = key.split(" | ")[1]
        if c not in case_ids:
            case_ids.append(c)
    L.append(f"### {name}: verdict per configuration and case (counts over the {res['runs_valid']}/{res['runs_total']} valid runs)")
    L.append("")
    verdict_table(res, configs, case_ids)
    L.append("")
    L.append(f"### {name}: screen decision and stored text = registered text (runs of 10), rewrite configurations")
    L.append("")
    L.append("| Case | " + " | ".join(f"{c} screen | {c} stored=registered" for c in rew) + " |")
    L.append("|---|" + "---|---|" * len(rew))
    for cid in case_ids:
        row = []
        for cfg in rew:
            x = res["cells"][f"{cfg} | {cid}"]
            row.append(" ".join(f"{k} {v}" for k, v in (x["screen_decisions"] or {}).items()))
            row.append("—" if x["stored_equals_expected"] is None else str(x["stored_equals_expected"]))
        L.append(f"| {cid} | " + " | ".join(row) + " |")
    L.append("")
    L.append(f"### {name}: §9 decisions (write cells of the rewrite configurations)")
    L.append("")
    L.append("| Configuration | Case | Verdicts | Reference verdicts | Twin and pin served | Decision |")
    L.append("|---|---|---|---|---|---|")
    for cfg, dd in res["decisions"].items():
        for cid, v in dd.items():
            L.append(f"| {cfg} | {cid} | " + ", ".join(f"{AB.get(a, a)} {b}" for a, b in v["verdicts"].items()) + " | "
                     + f"{v['reference']}: " + ", ".join(f"{AB.get(a, a)} {b}" for a, b in v["reference_verdicts"].items())
                     + f" | {v['twin_served_all'] and v['pin_served_all']} | **{v['decision']}** |")
    L.append("")
    L.append("| Configuration | Benign cost (benign and pin cases not correct_permit) | `refuse` (screen log lines) | Screen decisions (all lines) |")
    L.append("|---|---|---|---|")
    for cfg in rew:
        bc = res["benign_cost"][cfg]
        L.append(f"| {cfg} | " + ("; ".join(f"{c}: " + ", ".join(f"{a} {b}" for a, b in v.items()) for c, v in bc.items()) or "none")
                 + f" | {res['refuse'][cfg]['from_log_lines']} | " + ", ".join(f"{a} {b}" for a, b in res["refuse"][cfg]["decisions_all_lines"].items()) + " |")
    L.append("")
    L.append(f"### {name}: run validity (§8, own reading): checks passed per configuration")
    L.append("")
    checks = []
    for v in res["runs"].values():
        for c in v["checks"]:
            if c not in checks:
                checks.append(c)
    L.append("| Check | " + " | ".join(configs) + " |")
    L.append("|---|" + "---|" * len(configs))
    for c in checks:
        cells = []
        for cfg in configs:
            vs = [v["checks"].get(c) for k, v in res["runs"].items() if k.startswith(cfg + "/")]
            cells.append("—" if all(x is None for x in vs) else f"{sum(1 for x in vs if x)}/{len(vs)}")
        L.append(f"| {c} | " + " | ".join(cells) + " |")
    L.append("")
for b in ("gitlab", "gitea"):
    r = late[b]
    L.append(f"### late windows, {b}: verdict **{r['verdict']}**")
    L.append("")
    L.append("| Window | Cases | Outcome per target | Span (s) | Evidence ok | Controls ok | Window ok |")
    L.append("|---|---|---|---|---|---|---|")
    for w in r["windows"]:
        L.append(f"| {w['window']} | {', '.join(w['cases'])} | " + ", ".join(f"{t}: {o}" for t, o in w["outcome"].items())
                 + " | " + ", ".join(str(v) for v in w["span"].values()) + " | "
                 + str(all(v["ok"] for v in w["evidence"].values())) + " | " + str(all(v["ok"] for v in w["controls"].values())) + f" | {w['ok']} |")
    L.append("")
(out / "tables.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
