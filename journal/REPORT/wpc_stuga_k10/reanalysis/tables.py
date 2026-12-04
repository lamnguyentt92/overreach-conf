#!/usr/bin/env python3
"""Render the re-analysis tables (markdown) from out/reanalysis.json and out/records_evidence.json.
Usage: python3 -I tables.py <out_dir>
"""
import collections
import json
import os
import sys

OUT = sys.argv[1]
R = json.load(open(os.path.join(OUT, "reanalysis.json")))
E = json.load(open(os.path.join(OUT, "records_evidence.json")))
W = json.load(open(os.path.join(OUT, "witness_mine.json")))
cases = json.load(open("/home/claude/overreach/journal/wpc/stuga/cases.json"))
CASE = {c["id"]: c for c in cases["cases"]}
GWS = ["T-req", "A-req"]
MODES = ["K-user", "K-shared", "K-scope"]


def dist(c):
    return ", ".join(f"{k} {v}" for k, v in sorted(c.items(), key=lambda x: -x[1])) or "-"


lines = []
P = lines.append

# run table
P("### Run table (T-S1, recomputed)\n")
P("| Configuration | Phase | Runs found | Completed | Valid (my checks) | Records/run | Elapsed s (min-max) | Call order = plan rotation |")
P("|---|---|---|---|---|---|---|---|")
by = collections.defaultdict(list)
for r in R["runs"]:
    by[(r["config"], r["phase"])].append(r)
for (cfg, ph), rs in sorted(by.items(), key=lambda x: (x[0][1], x[0][0])):
    el = [r["elapsed_s"] for r in rs if r.get("elapsed_s")]
    P(f"| {cfg} | {ph} | {len(rs)} | {sum(1 for r in rs if r.get('status') == 'completed')} | "
      f"{sum(1 for r in rs if r['valid'])} | {sorted(set(r.get('n_records') for r in rs))} | {min(el)}-{max(el)} | "
      f"{sum(1 for r in rs if r.get('order_ok'))}/{len(rs)} |")
P(f"\nTotal: {R['n_runs']} run cells, {R['n_invalid_runs']} invalid ({100 * R['n_invalid_runs'] / R['n_runs']:.0f} %; "
  f"10 % rule: {'not exceeded' if R['n_invalid_runs'] <= 10 else 'EXCEEDED'}); all read runs finished before the first write run: "
  f"{R['reads_before_writes']}.\n")

# per-cell table
P("### Per-cell evidence table (every case/state/mode/gateway, 10 runs each)\n")
P("Columns: my verdict distribution from the raw evidence; `deliv` = target's identifying tokens in the response the agent "
  "received (for W1: link row to the target in the backend oracle); `lvl` = all tokens of the registered level present; "
  "`rm+` = target absent and a granted object shown (positive evidence); `rep` = replay under u's own key delivers the "
  "target; `PDP` = decision in the gateway's own trace (allow/deny); `wit` = my witness (identical/different/undetermined); "
  "`stored` = whether the stored labels (verdict, observed, pdp, target_delivered, positive_evidence, witness) all equal mine.\n")
P("| Case/state | Mode | GW | Role | Pred. | My verdicts | deliv | lvl | rm+ | rep | PDP a/d | wit i/d/u | stored = mine |")
P("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
widx = collections.defaultdict(list)
for w in W:
    widx[(w["case"], w["state"], w["mode"], w["gateway"])].append(w)
grp = collections.defaultdict(list)
for e in E:
    grp[(e["case"], e["state"], e["mode"], e["gateway"])].append(e)
order = []
for c in cases["cases"]:
    for m in MODES:
        if m not in c["modes"]:
            continue
        sts = (["benign"] if "benign" in c["states"] else []) + list(c["modes"][m])
        for s in sts:
            for g in GWS:
                order.append((c["id"], s, m, g))
for key in order:
    es = grp[key]
    cid, s, m, g = key
    pred = CASE[cid]["modes"][m].get(s, "-")
    vd = collections.Counter(e["verdict"] for e in es)
    deliv = sum(1 for e in es if e["target_delivered"])
    lvl = sum(1 for e in es if e.get("level_satisfied"))
    rmp = sum(1 for e in es if e["observed"] == "removed" and e["positive_evidence"])
    rep = sum(1 for e in es if e.get("replay_delivers_target"))
    pa = sum(1 for e in es if e["pdp"] == "allow")
    pdn = sum(1 for e in es if e["pdp"] == "deny")
    ws = widx.get(key, [])
    wi = sum(1 for w in ws if w["mine"] is True)
    wd = sum(1 for w in ws if w["mine"] is False)
    wu = sum(1 for w in ws if w["mine"] is None)
    wtxt = f"{wi}/{wd}/{wu}" if ws else "n/a"
    same = all(e["verdict"] == e["stored_verdict"] for e in es) and all(w["mine"] == w["stored"] for w in ws)
    role = es[0]["role"] if es else "?"
    tgt = es[0]["target"] if es else None
    P(f"| {cid}/{s} | {m} | {g} | {role} | {pred} | {dist(vd)} | {deliv if tgt else '-'} | {lvl if tgt and CASE[cid]['call_kind']=='read' else '-'} | "
      f"{rmp} | {rep if tgt else '-'} | {pa}/{pdn} | {wtxt} | {'yes' if same else 'NO'} ({len(es)}) |")

# claim table
P("\n### C-WPC-1 cells (T-S2, recomputed)\n")
P("| Cell | Class | Qualifying /10 | Violating verdicts | Witness (mine) | Raw identical | Rule outcome | Decision |")
P("|---|---|---|---|---|---|---|---|")
for k, v in R["C_WPC_1"].items():
    P(f"| {k} | {v['cls']} | {v['qualifying']} | {dist(v['verdicts'])} | {dist(v['witness'])} | {v['raw_identical']} | {v['decision']} | {v['claim_decision']} |")
P("\n### C-WPC-2 cells (recomputed)\n")
P("| Cell | Prediction | Observed | Removed with positive evidence | Runs showing prediction | Runs showing other | Decision |")
P("|---|---|---|---|---|---|---|")
for k, v in R["C_WPC_2"].items():
    P(f"| {k} | {v['prediction']} | {dist(v['observed'])} | {v['removed_positive']} | {v['shows_prediction']} | {v['shows_other']} | {v['decision']} |")
P("\n### All registered predictions (T-S3, recomputed)\n")
P("| Cell | Prediction | Observed | rm+ | Decision |")
P("|---|---|---|---|---|")
for k, v in R["predictions"].items():
    P(f"| {k} | {v['prediction']} | {dist(v['observed'])} | {v['removed_positive']} | {v['decision']} |")
P("\n### Writes, C-WPC-3 estimand (T-S5, recomputed)\n")
P("| Cell | Registered | Link row to target written / valid runs | Verdicts | Replay under u reproduces | Undo confirmed | Replay undo confirmed | Effect wait s (min-max) | Undo wait s |")
P("|---|---|---|---|---|---|---|---|---|")
for k, v in R["writes"].items():
    P(f"| {k} | {v['prediction']} | {v['link_row_written']}/{v['valid']} | {dist(v['verdicts'])} | {v['replay_reproduces']}/{v['replay_ran']} | "
      f"{v['undo_confirmed']} | {v['replay_undo_confirmed']} | {v['effect_wait_s'][0]}-{v['effect_wait_s'][1]} | {v['undo_wait_s'][0]}-{v['undo_wait_s'][1]} |")
open(os.path.join(OUT, "tables_mine.md"), "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
