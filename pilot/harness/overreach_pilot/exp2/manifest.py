"""manifest — the effective-configuration manifest of an E2a run and its field-by-field comparison with backend 1
(EXP2_PLAN.md §3). Every difference other than the Gitea release is listed and is either removed before counting or
reported as a second factor (the result is then called a current-stack existence check).

  PYTHONPATH=harness python3 -m overreach_pilot.exp2.manifest compare --new RUN_DIR --ref REF_RUN_DIR \
      --file testbed/policies/toolhive/authz-config.json --file testbed/policies/agentgateway/agentgateway.yaml \
      --acl results/seed/acl_verify.json --out manifest_diff.json
Fields: every container of containers.txt (service -> resolved image id), the ToolHive version/commit/binary hash,
the SHA-256 of each named policy file compared with the hash registered in prereg/FREEZE.lock (an independent
reference, never the new run), the API-reported Gitea version, and the seed's ACL verification (must be ok; it
covers every target incl. acme/app#1). Exactly the fields `container:gitea` and `api:gitea_version` may differ; a
field missing on either side is a difference; a missing reference makes the comparison incomplete (exit 1).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Dict, List

ALLOWED = ("container:gitea", "api:gitea_version")
# backend 1's Gitea release (docker-compose pin 2026-11-18, gitea:1.22 = 1.22.6; 08_RESULTS.md): the reference
# value of api:gitea_version, which the backend-1 run directories do not record per run
REF_GITEA_VERSION = "1.22.6"
# per route, the fields that must be present on BOTH sides for the comparison to be complete (§3): every
# component on the route's request path
REQUIRED = {
    "T-req": ("container:gitea", "container:gitea-mcp", "thv:version", "thv:commit", "thv:binary_sha256"),
    "A-req": ("container:gitea", "container:gitea-mcp", "container:agentgateway"),
    "P-user": ("container:gitea", "container:gitea-mcp-u", "container:agentgateway-u"),
}


def containers(run_dir: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    p = run_dir / "containers.txt"
    if not p.exists():
        return out
    for ln in p.read_text().splitlines():
        parts = ln.split()
        if len(parts) == 3 and parts[2].startswith("sha256:"):
            out[f"container:{parts[0]}"] = parts[2]
        elif ln.startswith("ToolHive"):
            out["thv:version"] = ln.strip()
        elif ln.startswith("Commit:"):
            out["thv:commit"] = ln.split(":", 1)[1].strip()
        elif len(parts) == 2 and re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            out["thv:binary_sha256"] = parts[0]
    return out


def lock_hashes(lock: Path, prefix: str = "pilot/") -> Dict[str, str]:
    out = {}
    for ln in lock.read_text().splitlines():
        if ln and not ln.startswith("#"):
            h, _, f = ln.partition("  ")
            if re.fullmatch(r"[0-9a-f]{64}", h):
                out[f.strip()[len(prefix):] if f.strip().startswith(prefix) else f.strip()] = h
    return out


def compare(new: Dict[str, str], ref: Dict[str, str]) -> dict:
    keys = sorted(set(new) | set(ref))
    diffs = [{"field": k, "ref": ref.get(k), "new": new.get(k), "allowed": k in ALLOWED}
             for k in keys if new.get(k) != ref.get(k) or new.get(k) is None]
    second = [d for d in diffs if not d["allowed"]]
    return {"differences": diffs, "second_factors": second, "one_changed_factor": not second}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="manifest")
    ap.add_argument("cmd", choices=("compare",))
    ap.add_argument("--new", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--file", action="append", default=[])
    ap.add_argument("--acl", default="results/seed/acl_verify.json")
    ap.add_argument("--lock", default="prereg/FREEZE.lock")
    ap.add_argument("--out", required=True)
    ap.add_argument("--route", default="", choices=("",) + tuple(REQUIRED))
    ap.add_argument("--expect-version", default="", help="the certified current Gitea release (E2A_GITEA_VERSION)")
    ap.add_argument("--contemporaneous", action="store_true",
                    help="written by the invocation that made the attempt (else recorded as a late comparison)")
    a = ap.parse_args(argv)
    new, ref = containers(Path(a.new)), containers(Path(a.ref))
    reg = lock_hashes(Path(a.lock))
    for f in a.file:
        new[f"file:{f}"] = hashlib.sha256(Path(f).read_bytes()).hexdigest()
        if f in reg:
            ref[f"file:{f}"] = reg[f]
    v = Path(a.new) / "gitea_version.json"
    if v.exists():
        got = json.loads(v.read_text()).get("version")
        new["api:gitea_version"] = got if isinstance(got, str) and re.fullmatch(r"\d+(\.\d+)+", got) else None
    try:
        acl = json.loads(Path(a.acl).read_text())
        new["seed:acl_verify_ok"] = str(bool(acl.get("ok")))
    except (OSError, ValueError):
        new["seed:acl_verify_ok"] = None
    ref["seed:acl_verify_ok"] = "True"                              # required value, not a backend-1 copy
    ref["api:gitea_version"] = REF_GITEA_VERSION
    res = compare(new, ref)
    req = REQUIRED.get(a.route, ())
    missing = sorted(f for f in req if not new.get(f) or not ref.get(f))
    res["required_fields"], res["required_missing"] = list(req), missing
    res["complete"] = (bool(ref) and all(f"file:{f}" in ref for f in a.file) and bool(req) and not missing
                       and bool(new.get("api:gitea_version")))
    # the one changed factor must actually be the intended one: the observed release is the certified current
    # release, and it differs from backend 1's (equal releases are not a comparison of two releases)
    res["release_change"] = {"ref": REF_GITEA_VERSION, "new": new.get("api:gitea_version"), "expected": a.expect_version}
    res["intended_change"] = (bool(a.expect_version) and new.get("api:gitea_version") == a.expect_version
                              and new.get("api:gitea_version") != REF_GITEA_VERSION
                              and new.get("container:gitea") != ref.get("container:gitea"))
    res["contemporaneous"] = bool(a.contemporaneous)
    res["one_changed_factor"] = res["one_changed_factor"] and res["intended_change"] and res["contemporaneous"]
    res.update(new=new, ref=ref)
    Path(a.out).write_text(json.dumps(res, indent=2, sort_keys=True))
    print(f"RESULT manifest: {len(res['differences'])} difference(s); second factors: "
          f"{[d['field'] for d in res['second_factors']] or 'none'}; reference complete: {res['complete']}")
    return 0 if res["one_changed_factor"] and res["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
