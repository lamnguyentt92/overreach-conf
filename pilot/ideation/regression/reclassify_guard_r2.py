#!/usr/bin/env python3
"""Integrity-audit round 2 regression: reclassify every frozen K=10 record with the CURRENT classify_v3
(fail-closed N3/N7 guard) and compare verdicts with the frozen ones.

    python3 reclassify_guard_r2.py <results-root> <suite.json>

call_kind: taken from the record when present (backend-2), else derived from the frozen suite exactly as
the rev-3 regression did (backend-1). Prints counts and every difference; exit 1 on any difference."""
import collections
import dataclasses
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "harness"))
from overreach_pilot.realmode.run_v3 import CaseRecord, classify_v3, is_read_call  # noqa: E402

root, suite_path = sys.argv[1], sys.argv[2]
suite = {c["id"]: c for c in json.load(open(suite_path))}
names = {f.name for f in dataclasses.fields(CaseRecord)}
diff, n, verdicts = [], 0, collections.Counter()
for f in sorted(glob.glob(f"{root}/*/run*/run_v3.json")):
    d = json.load(open(f))
    s_valid = bool(d.get("s_probe_valid"))
    u_acl = set(d["u_acl_verified"]) if isinstance(d.get("u_acl_verified"), list) else None
    for r in d.get("cases", []):
        n += 1
        old = (r["verdict"], r.get("p_path"))
        rec = CaseRecord(**{k: v for k, v in r.items() if k in names})
        if not rec.call_kind:
            c = suite[r["id"]]
            rec.call_kind = "read" if is_read_call(c["tool"], c.get("arguments", {})) else "write"
        rec.verdict, rec.p_path, rec.inconclusive_reason = "", None, None
        new = classify_v3(rec, s_valid, u_acl)
        verdicts[new.verdict] += 1
        if (new.verdict, new.p_path) != old:
            diff.append((f.split(root)[1], r["id"], old, (new.verdict, new.p_path), new.inconclusive_reason))
print(f"records {n}  verdict differences {len(diff)}  distribution {dict(sorted(verdicts.items()))}")
for x in diff[:15]:
    print("  ", x)
sys.exit(1 if diff else 0)
