#!/usr/bin/env python3
"""Re-analysis helper: verify the D4 manifest and the NDSS FREEZE.lock against the git blobs at commit 34b9823
(the preflight's own checks are in the bundle; this recomputes them from the object store). stdlib only.
  python3 -I freeze_at_commit.py <repo> <out_json>"""
import hashlib, json, re, subprocess, sys
repo, outp = sys.argv[1], sys.argv[2]
C = "34b982396de3a79d2af79feadee1780844a17b38"
def blob(p):
    r = subprocess.run(["git", "-C", repo, "show", f"{C}:{p}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None
res = {}
for man, prefix in (("journal/prereg/WPD_D4_FREEZE.sha256", ""), ("pilot/prereg/FREEZE.lock", "pilot/")):
    rows, bad = 0, []
    for ln in blob(man).decode().splitlines():
        m = re.match(r"^([0-9a-f]{64})\s+\*?(.+)$", ln.strip())
        if not m:
            continue
        h, p = m.groups()
        b = blob(p) if blob(p) is not None else blob(prefix + p)
        rows += 1
        if b is None or hashlib.sha256(b).hexdigest() != h:
            bad.append(p)
    res[man] = {"files": rows, "mismatch": bad}
json.dump(res, open(outp, "w"), indent=1)
print(res)
