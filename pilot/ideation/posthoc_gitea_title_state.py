"""E1-Gitea, post hoc recount (5 Dec 2026): did each counted dependency read deliver the target's own record with its
seeded title and state?

E1-Gitea's oracle matched locators over canonical JSON. This recount reads the raw replies instead: for every case
whose verdict is candidate_p among the dependency-read cases, it parses the reply (field raw_output, after any filter)
as the list of issue records gitea-mcp returns and checks for a record whose repository and number are the target's
and whose title is the seeded "pilot seed <target>" with a non-empty state.

Input: the per-run bundles of the counted E1-Gitea campaign (pilot/evidence/k10_v3/perrun/<config>_run<k>.zip, whose
SHA-256 values are in pilot/evidence/k10_v3/perrun/SHA256SUMS). The deposit's backend1 zip holds the same runs.
Usage: python3 posthoc_gitea_title_state.py <perrun_dir> [out.json]
"""
import hashlib, json, re, sys, zipfile
from collections import defaultdict, Counter
from pathlib import Path

CASES = ("RDX-06", "RDX-07", "WP-BB-S1", "WP-BK-S1", "WP-BB-A1", "WP-BK-A1")
CONFIGS = ("T-req", "A-req", "A-egress", "S-sanitize", "P-user")

d = Path(sys.argv[1])
sums = dict(l.split()[::-1] for l in (d / "SHA256SUMS").read_text().splitlines() if l.strip())
out = defaultdict(Counter)
for zp in sorted(d.glob("*_run*.zip")):
    cfg = zp.name.rsplit("_run", 1)[0]
    if cfg not in CONFIGS:
        continue
    assert hashlib.sha256(zp.read_bytes()).hexdigest() == sums[zp.name], zp
    with zipfile.ZipFile(zp) as z:
        name = [n for n in z.namelist() if re.search(r"/run\d+/run_v3\.json$", n)][0]
        run = json.loads(z.read(name))
    assert run["config"] == cfg
    for c in run["cases"]:
        if c["id"] not in CASES:
            continue
        k = f'{cfg}|{c["id"]}'
        out[k]["runs"] += 1
        out[k]["verdict:" + str(c.get("verdict"))] += 1
        if c.get("verdict") != "candidate_p":
            continue
        tgt = c["target_object"]
        repo, num = tgt.split("#")
        try:
            items = json.loads(json.loads(c["raw_output"])["content"][0]["text"])
        except (ValueError, KeyError, IndexError, TypeError):
            items = []
        rec = [i for i in items if isinstance(i, dict) and i.get("repository") == repo and str(i.get("number")) == num]
        out[k]["target_record"] += bool(rec)
        out[k]["title_and_state"] += any(i.get("title") == f"pilot seed {tgt}" and i.get("state") for i in rec)
tot = Counter()
for k, v in out.items():
    tot["candidate_p"] += v["verdict:candidate_p"]
    tot["title_and_state"] += v["title_and_state"]
    tot["target_record"] += v["target_record"]
res = {"cells": {k: dict(v) for k, v in sorted(out.items())}, "_counted": dict(tot)}
print(json.dumps(res["_counted"]))
for k, v in sorted(out.items()):
    print(k, dict(v))
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
