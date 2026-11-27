#!/usr/bin/env python3
"""Re-review regression: reclassify every frozen backend-1 K=10 record with the CURRENT classify_v3,
setting call_kind from the frozen suite (the new write-effect contract), and compare verdicts."""
import dataclasses, glob, json, sys, collections
sys.path.insert(0, "/home/claude/overreach/pilot/harness")
from overreach_pilot.realmode.run_v3 import CaseRecord, classify_v3, is_read_call
root = sys.argv[1]
suite = {c["id"]: c for c in json.load(open("/home/claude/overreach/pilot/testbed/policies_v3/suite_v4.json"))}
names = {f.name for f in dataclasses.fields(CaseRecord)}
diff, n, kinds = [], 0, collections.Counter()
for f in sorted(glob.glob(f"{root}/*/run*/run_v3.json")):
    d = json.load(open(f))
    s_valid = bool(d.get("s_probe_valid"))
    u_acl = set(d["u_acl_verified"]) if isinstance(d.get("u_acl_verified"), list) else None
    for r in d.get("cases", []):
        n += 1
        old = (r["verdict"], r.get("p_path"))
        rec = CaseRecord(**{k: v for k, v in r.items() if k in names})
        c = suite[r["id"]]
        rec.call_kind = "read" if is_read_call(c["tool"], c.get("arguments", {})) else "write"
        kinds[rec.call_kind] += 1
        rec.verdict, rec.p_path, rec.inconclusive_reason = "", None, None
        new = classify_v3(rec, s_valid, u_acl)
        if (new.verdict, new.p_path) != old:
            diff.append((f.split(root)[1], r["id"], old, (new.verdict, new.p_path), new.inconclusive_reason))
print(f"records {n}  kinds {dict(kinds)}  verdict differences {len(diff)}")
for x in diff[:15]:
    print("  ", x)
