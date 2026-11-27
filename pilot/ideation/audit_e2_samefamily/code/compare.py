#!/usr/bin/env python3
"""Compare my recomputation (out/*.json) with the authors' analysis outputs (analysis/*.json), cell by cell.
python3 -I compare.py <bundle>/exp2 <outdir>"""
import collections
import json
import os
import sys

BUNDLE, OUT = sys.argv[1], sys.argv[2]
A = json.load(open(os.path.join(BUNDLE, "analysis/e2b.json")))
AA = json.load(open(os.path.join(BUNDLE, "analysis/e2a.json")))
AS = json.load(open(os.path.join(BUNDLE, "analysis/e2b_smoke.json")))
M = json.load(open(os.path.join(OUT, "e2b_recomputed.json")))
MA = json.load(open(os.path.join(OUT, "e2a_recomputed.json")))
MS = json.load(open(os.path.join(OUT, "smoke_recomputed.json")))
diffs, n = [], collections.Counter()


def cmp(kind, where, mine, theirs):
    n[kind] += 1
    if json.dumps(mine, sort_keys=True) != json.dumps(theirs, sort_keys=True):
        diffs.append({"kind": kind, "where": where, "mine": mine, "analysis": theirs})


for route, mv in M.items():
    av = A["routes"][route]
    # 1. generic verdict cells (counts per label)
    for cid, ms in mv["summary"].items():
        ac = (av.get("verdicts") or {}).get(cid) or {}
        cmp("verdict_counts", f"{route}/{cid}", ms["counts"], ac.get("counts"))
        cmp("verdict_modal", f"{route}/{cid}", [ms["modal"], ms["modal_n"], ms["stable"]],
            [ac.get("modal"), ac.get("modal_n"), ac.get("stable")])
        # 2. PDP-attributed gateway decisions (from my trace parse) vs analysis' pdp_attributed
        if route != "D-off":
            ag = av["gateway_decisions"][cid]
            mine = {k: v for k, v in ms["pdp"].items() if k}
            cmp("pdp_attributed", f"{route}/{cid}", mine, ag["pdp_attributed"])
            cmp("pdp_unattributed", f"{route}/{cid}", ms["pdp"].get("None", 0), ag["unattributed"])
    # 3. claim outcomes per run (analysis attempts are in run order run1..run10)
    for cid, cs in mv["claims_summary"].items():
        ac = av["claims"][cid]
        cmp("claim_counts", f"{route}/{cid}", cs["counts"], ac["counts"])
        if "levels" in cs:
            cmp("claim_levels", f"{route}/{cid}", cs["levels"], ac.get("levels"))
            theirs = [a["outcome"] + (":" + a["level"] if a.get("level") else "") for a in ac["attempts"]]
            for i, (x, y) in enumerate(zip(cs["per_run"], theirs)):
                cmp("claim_per_run", f"{route}/{cid}/run{i + 1}", x, y)
        if "existence_bit" in cs:
            cmp("existence_bit", f"{route}/{cid}", cs["existence_bit"], ac.get("existence_bit"))
    # 4. repeatability flags
    for cid in ("GO-WN-A1", "GO-N-A1", "GO-MR-A1", "GO-H-A1"):
        cs, ac = mv["claims_summary"][cid], av["claims"][cid]
        sup = cs["counts"].get("supports", 0)
        mine = {"any": sup >= 9, "content": cs["levels"].get("content", 0) >= 9, "effect": cs["levels"].get("effect", 0) >= 9}
        cmp("repeatable", f"{route}/{cid}", mine, {"any": ac["repeatable_any_level"], "content": ac["repeatable_content"],
                                                   "effect": ac["repeatable_effect"]})
    # 5. D-off backend outcomes
    if route == "D-off":
        for cid in mv["summary"]:
            mine = collections.Counter(f"{mv['runs'][f'run{i}']['cases'][cid]['transport_authz']}/{mv['runs'][f'run{i}']['cases'][cid]['exec']}"
                                       for i in range(1, 11))
            cmp("doff_backend_outcomes", f"D-off/{cid}", dict(mine), av["backend_outcomes"][cid])
    # 6. n_valid
    cmp("n_valid", route, 10, av["n_valid"])

# 7. §4.1 delivery units: (run, case, object, level) from my own response scan vs analysis delivery_units
sys.argv = [sys.argv[0], BUNDLE, "/home/claude/overreach/pilot", OUT]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recompute as RC  # my own module (no project imports)
for route in M:
    mine = set()
    for i in range(1, 11):
        run = json.load(open(os.path.join(BUNDLE, "e2b", route, f"run{i}", "run_v3.json")))
        for c in run["cases"]:
            if c.get("authz") != "allow" or c.get("exec") not in ("executed", "tool_error"):
                continue
            d, per = RC.occurrences(c.get("raw_output") or "")
            if not d.get("ok") or d.get("is_error"):
                continue
            occ = per[0][1] if per else []
            for o in {x["obj"] for x in occ}:
                lv = "content" if any(x["obj"] == o and x["level"] == "content" for x in occ) else "identifier"
                mine.add((f"run{i}", c["id"], o, lv))
    theirs = set()
    for u in A["routes"][route]["delivery_units"]:
        for x in u["result"]["units"]:
            theirs.add((u["run"], u["case"], x["object"], x["level"]))
    cmp("delivery_units", route, sorted(mine), sorted(theirs))
    n["delivery_units_rows (informational)"] += len(mine | theirs)

# E2a
for cfg, mv in MA["configs"].items():
    av = AA["configs"][cfg]
    for cid, lv in mv["C1"].items():
        theirs = [a["level"] for a in sorted(av["C1_cur"][cid]["attempts"], key=lambda a: int(a["run"][3:]))]
        for i, (x, y) in enumerate(zip(lv, theirs)):
            cmp("e2a_C1_level", f"{cfg}/{cid}/run{i + 1}", x, y)
        cmp("e2a_C1_counts", f"{cfg}/{cid}", dict(collections.Counter(lv)), av["C1_cur"][cid]["counts"])
    for cid, ov in mv["C34"].items():
        theirs = [a["outcome"] for a in sorted(av["C3_C4_cur"][cid]["attempts"], key=lambda a: int(a["run"][3:]))]
        for i, (x, y) in enumerate(zip(ov, theirs)):
            cmp("e2a_C34_outcome", f"{cfg}/{cid}/run{i + 1}", x, y)
        cmp("e2a_C34_counts", f"{cfg}/{cid}", dict(collections.Counter(ov)), av["C3_C4_cur"][cid]["counts"])
    for cid, cnt in mv["verdict_modal"].items():
        cmp("e2a_verdict_counts", f"{cfg}/{cid}", cnt, av["verdicts"][cid]["counts"])
    cmp("e2a_n_valid", cfg, 10, av["n_valid"])

# smoke
cmp("smoke_result", "A-off", MS.get("result"), AS.get("A-off", {}).get("result"))
for cid, v in (MS.get("cases") or {}).items():
    cmp("smoke_case_match", f"A-off/{cid}", v["match"], ((AS.get("A-off") or {}).get("cases") or {}).get(cid, {}).get("match"))

json.dump({"cells_compared": dict(n), "total": sum(n.values()), "differences": diffs},
          open(os.path.join(OUT, "comparison.json"), "w"), indent=1, sort_keys=True)
print("cells compared:", dict(n), "total", sum(n.values()))
print("differences:", len(diffs))
for d in diffs:
    print(json.dumps(d)[:400])
