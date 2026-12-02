#!/usr/bin/env python3
"""Procedure checks from the raw run files: round rotation of configurations, case rotation and benign
position inside a run (plan section 11), phase order (reads, NR3-RR extras, then writes), and the setup
RESULT lines against the bundle's own files. python3 -I order_check.py <campaign dir> <out dir>"""
import glob
import json
import os
import re
import sys

camp, outdir = sys.argv[1], sys.argv[2]
cases = json.load(open(os.path.join(camp, "inputs", "cases.json")))
CFG = ["T-req_C-deleg", "T-req_C-user", "A-req_C-deleg", "A-req_C-user"]
runs = []
for cfg in CFG:
    for p in glob.glob(os.path.join(camp, cfg, "*", "run.json")):
        d = json.load(open(p))
        runs.append((d["started_at"], d["finished_at"], cfg, d["phase"], d["run_index"], d))
runs.sort()
problems = []
# phases: every read run 1-10 before the extras, extras before any write
last_read = max(r[1] for r in runs if r[3] == "reads" and r[4] <= 10)
first_extra = min((r[0] for r in runs if r[3] == "reads" and r[4] > 10), default=None)
last_extra = max((r[1] for r in runs if r[3] == "reads" and r[4] > 10), default=None)
first_write = min(r[0] for r in runs if r[3] == "writes")
if first_extra and first_extra < last_read:
    problems.append("an extra NR3-RR run started before the last read run 1-10 finished")
if first_write < (last_extra or last_read):
    problems.append("a write run started before the read phase (extras included) finished")
# round rotation
for ph, cfgs in (("reads", CFG), ("writes", [c for c in CFG if "C-user" in c])):
    for k in range(1, 11):
        rr = sorted((r for r in runs if r[3] == ph and r[4] == k), key=lambda r: r[0])
        got = [r[2] for r in rr]
        if ph == "reads":
            want = [CFG[(k - 1 + j) % 4] for j in range(4)]
        else:
            # writes skip C-deleg in the rotated list
            want = [c for c in [CFG[(k - 1 + j) % 4] for j in range(4)] if "C-user" in c]
        if got != want:
            problems.append("%s round %d order %s, expected %s" % (ph, k, got, want))
# rounds do not overlap (round k finishes before round k+1 starts)
for ph in ("reads", "writes"):
    for k in range(1, 10):
        a = max((r[1] for r in runs if r[3] == ph and r[4] == k), default=None)
        b = min((r[0] for r in runs if r[3] == ph and r[4] == k + 1), default=None)
        if a and b and b < a:
            problems.append("%s round %d+1 started before round %d finished" % (ph, k, k))
# case rotation inside a run and benign position
for st, fin, cfg, ph, k, d in runs:
    mode = d["mode"]
    plan = [c for c in cases["cases"] if mode in c["modes"] and (c["call_kind"] == "write") == (ph == "writes")]
    n = len(plan)
    rot = [plan[(k - 1 + j) % n]["id"] for j in range(n)]
    # first attempt of every call, by time: classified records plus superseded attempt-1 records
    calls = []
    for r in d["records"]:
        sup = (r.get("cell_retry") or {}).get("superseded") or []
        if sup:
            for s in sup:
                calls.append((s["t0"], s["case"], s["state"], 1))
            calls.append((r["t0"], r["case"], r["state"], 2))
        else:
            calls.append((r["t0"], r["case"], r["state"], 1))
    calls.sort()
    first = [c for c in calls if c[3] == 1]
    order = []
    for t, c, s, a in first:
        if c not in order:
            order.append(c)
    if order != rot:
        problems.append("%s %s run%d case order %s, expected %s" % (cfg, ph, k, order, rot))
    for c in plan:
        sts = [s for t, cc, s, a in first if cc == c["id"]]
        if len(c["states"]) == 2 and "benign" in c["states"]:
            want_first = (k % 2 == 1)
            if (sts[0] == "benign") != want_first:
                problems.append("%s %s run%d %s benign position %s (k=%d)" % (cfg, ph, k, c["id"], sts, k))
    # a re-tried cell's attempt 2 follows its attempt 1 directly (no other case in between)
    for i, (t, c, s, a) in enumerate(calls):
        if a == 2:
            prev = [x for x in calls[:i] if x[1] != c]
            mine1 = [x for x in calls[:i] if x[1] == c and x[3] == 1]
            later_other = [x for x in calls if x[0] > mine1[-1][0] and x[0] < t and x[1] != c]
            if later_other:
                problems.append("%s %s run%d %s attempt 2 not directly after attempt 1" % (cfg, ph, k, c))
# setup RESULT lines
inv = glob.glob(os.path.join(camp, "invocations", "*"))[0]
seed = json.load(open(os.path.join(camp, "inputs", "seed_state.json")))
sv = json.load(open(os.path.join(inv, "seed_verify.json")))
setup = {"users": len(seed["users"]), "objects": len(seed["objects"]), "team_name": seed["names"]["TEAM"],
         "seed_verify_keys": list(sv.keys())[:12]}
for k in ("problems", "states_tried", "ok"):
    if k in sv:
        setup["seed_verify_" + k] = sv[k] if not isinstance(sv[k], list) else len(sv[k])
smoke = {}
for g in ("T-req", "A-req"):
    p = os.path.join(inv, "smoke_%s.json" % g)
    if os.path.exists(p):
        smoke[g] = json.load(open(p))
out = {"problems": problems, "runs": len(runs), "setup": setup, "smoke": smoke,
       "first_write": first_write, "last_read_1_10_finished": last_read, "extras": [first_extra, last_extra]}
json.dump(out, open(os.path.join(outdir, "order_check.json"), "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str)[:4000])
