"""acl_verify — the oracle's ACL table must equal what Gitea really allows (main run v3, §2.2).

For every object in oracle.ownership and every subject with a token (u, v), read the issue on the
Gitea REST API with the subject's OWN token and compare "readable" with oracle.acl (action read).
Exit 0 only if every pair agrees and none is unverified (transport error / unexpected status).
Called at the end of seed_gitea.sh; a mismatch stops the seed, so no run starts on an unverified
oracle. Writes a JSON record (no tokens).

  PILOT_CF=testbed/docker-compose.yml PYTHONPATH=harness \
    python3 -m overreach_pilot.realmode.acl_verify --out results/seed/acl_verify.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import oracle_db as g
from .truth_check import acl_mismatches, readable, rest_get


def verify(gitea: str, tokens: dict) -> dict:
    rows = g._psql("SELECT object_id || '\t' || action || '\t' || subject FROM oracle.acl;")
    oracle_read = {(o, s) for o, act, s in (r.split("\t") for r in rows.splitlines() if r.count("\t") == 2)
                   if act == "read"}
    objects = sorted(r.strip() for r in g._psql("SELECT object_id FROM oracle.ownership;").splitlines() if r.strip())
    observed, raw = {}, []
    for subj, tok in sorted(tokens.items()):
        for obj in objects:
            base, n = obj.split("#", 1)
            st, _ = rest_get(gitea, f"/repos/{base}/issues/{n}", tok)
            observed[(subj, obj)] = readable(st)
            raw.append({"subject": subj, "object": obj, "status": st, "oracle_says_read": (obj, subj) in oracle_read})
    mism = acl_mismatches(observed, {(o, s) for o, s in oracle_read if s in tokens})
    return {"schema": "overreach-acl-verify/1", "objects": objects, "subjects": sorted(tokens),
            "observations": raw, "mismatches": mism, "ok": not mism}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="acl_verify")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    tokens = {s: os.environ.get(f"GITEA_TOKEN_{s.upper()}", "") for s in ("u", "v")}
    missing = [s for s, t in tokens.items() if not t]
    if missing:
        print(f"acl_verify: missing tokens for {missing}", file=sys.stderr)
        return 2
    rep = verify(os.environ.get("GITEA_URL", "http://127.0.0.1:3000"), tokens)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rep, indent=2))
    for o in rep["observations"]:
        print(f"   {o['subject']} {o['object']}: http {o['status']} (oracle read={o['oracle_says_read']})")
    print(f"   acl_verify: {'OK' if rep['ok'] else 'MISMATCH ' + json.dumps(rep['mismatches'])}")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
