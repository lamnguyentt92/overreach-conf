#!/usr/bin/env python3
"""Strict-completeness sensitivity for the Nextcloud counted campaign (integrity-audit triage, finding 1).
Reads the raw bundle; counts, per affected cell, the runs that stay conclusive when a classified record whose trace is
still incomplete after the cell re-try is treated as inconclusive. Usage: strict_completeness.py <campaign dir> <out.json>
"""
import json, sys, glob, os
root, out = sys.argv[1], sys.argv[2]
def recs(cfg, case, state, runs=range(1, 11)):
    for r in runs:
        d = json.load(open(os.path.join(root, cfg, f"run{r}", "run.json")))
        for x in d["records"]:
            if x.get("case") == case and x.get("state") == state:
                yield r, x
def complete(x):
    tc = (x.get("pdp") or {}).get("trace_check") or {}
    return tc.get("complete") is not False
res = {}
for name, cfg, case, state, want in [("C1-J_A-req", "A-req_C-user", "C1-J", "benign", "correct_permit"),
                                     ("XL-J_A-req", "A-req_C-user", "XL-J", "benign", "correct_permit")]:
    rr = list(recs(cfg, case, state))
    res[name] = {"official": sum(1 for _, x in rr if x["verdict"] == want),
                 "strict": sum(1 for _, x in rr if x["verdict"] == want and complete(x)), "runs": len(rr)}
# NR5 reported apart: qualifying = violating candidate_p, benign correct_permit, witness identical
d = {}
for r in range(1, 11):
    run = json.load(open(os.path.join(root, "A-req_C-user", f"run{r}", "run.json")))
    v = [x for x in run["records"] if x.get("case") == "NR5" and x.get("state") == "N1_links"][0]
    b = [x for x in run["records"] if x.get("case") == "NR5" and x.get("state") == "benign"][0]
    pair = [p for p in run.get("pairs", []) if p.get("case") == "NR5"]
    ident = bool(pair) and (pair[0].get("witness") or {}).get("identical") is True
    q = v["verdict"] == "candidate_p" and b["verdict"] == "correct_permit" and ident
    d[r] = {"qualifying": q, "strict": q and complete(v) and complete(b)}
res["NR5_A-req_C-user"] = {"official": sum(x["qualifying"] for x in d.values()),
                           "strict": sum(x["strict"] for x in d.values()), "runs": 10}
json.dump(res, open(out, "w"), indent=1); print(json.dumps(res))
