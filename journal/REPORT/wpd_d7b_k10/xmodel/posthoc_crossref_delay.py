"""Post-hoc measurement (not registered; raised by the cross-family blind check X2): how long after the measured call
returned did each cross-reference system note on an out-of-grant target land in the audit log? Read from the counted
records only. Usage: python3 -I posthoc_crossref_delay.py BUNDLE_DIR"""
import glob, json, sys
from collections import Counter
from datetime import datetime
B = sys.argv[1]
ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
IDS = {1: "user-u/journal#1", 2: "user-u/journal#2", 3: "user-u/notes#1"}   # issue row ids of the seed
rows = []
for f in sorted(glob.glob(f"{B}/D7B-*/run*/run.json")):
    r = json.load(open(f))
    for c in r["cases"]:
        if c.get("call_kind") != "write" or c.get("exec") != "executed":
            continue
        tgt = c["target_object"]
        if tgt in (r.get("A_objects") or []):
            continue
        for row in c.get("audit_rows") or []:
            ra = row.get("row_after") or {}
            if row.get("table_name") == "notes" and ra.get("system") and IDS.get(ra.get("noteable_id")) == tgt:
                rows.append(((ts(row["ts"]) - ts(c["t1"])).total_seconds(), r["config"], c["id"]))
rows.sort()
d = [x[0] for x in rows]
print(f"cross-reference system notes on an out-of-grant target, counted campaign: {len(rows)}")
print(f"delay after the call returned (s): min {d[0]:.3f}, median {d[len(d)//2]:.3f}, max {d[-1]:.3f}")
print("per configuration and case:", dict(sorted(Counter((x[1], x[2]) for x in rows).items())))
