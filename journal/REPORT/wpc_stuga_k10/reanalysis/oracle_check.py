#!/usr/bin/env python3
"""Cross-check my token-based delivery reading against the backend oracle fields recorded in each record.
Usage: python3 -I oracle_check.py <data_dir> <out_dir>"""
import collections, glob, json, os, sys
DATA, OUT = sys.argv[1:3]
E = {(e["gateway"], e["mode"], e["phase"], e["k"], e["id"]): e for e in json.load(open(os.path.join(OUT, "records_evidence.json")))}
keys = collections.Counter()
res = collections.Counter()
bad = []
for f in sorted(glob.glob(os.path.join(DATA, "*_K-*", "*", "run.json"))):
    d = json.load(open(f))
    for r in d["records"]:
        diag = r.get("diagnostics") or {}
        for k in diag:
            keys[(r["case"], k)] += 1
        e = E[(d["gateway"], d["mode"], d["phase"], d["run_index"], r["id"])]
        t = e["target"]
        if "oracle_backlinks_credential" in diag and t and r["state"] != "benign":
            cred = t in diag["oracle_backlinks_credential"]
            eu = t in diag["oracle_backlinks_end_user"]
            ok1 = (cred == bool(e["target_delivered"])) if r["case"].startswith("SR1") else (not e["target_delivered"])
            ok2 = (eu == bool(e.get("replay_delivers_target"))) if r["case"].startswith("SR1") else True
            res[(r["case"], d["mode"], "oracle_cred_has_target=" + str(cred), "oracle_u_has_target=" + str(eu), "agree=" + str(ok1 and ok2))] += 1
            if not (ok1 and ok2):
                bad.append(f"{f} {r['id']}")
for k, v in sorted(keys.items()):
    print("diag key", k, v)
for k, v in sorted(res.items()):
    print(v, k)
print("disagreements", len(bad), bad[:10])
