"""acl_verify_gl — the oracle's ACL table must equal what GitLab really allows (backend-2, 0.4.0).

For every object in oracle.ownership and every subject with a token (u, v), read the issue on the
GitLab REST API with the subject's OWN token and compare "readable" with oracle.acl (action read).
Exit 0 only if every pair agrees and none is unverified. Called at the end of seed_gitlab.sh; a
mismatch stops the seed, so no run starts on an unverified oracle. Writes a JSON record (no tokens).

  GITLAB_URL=... GITLAB_TOKEN_U=... GITLAB_TOKEN_V=... PILOT_GL_CF=testbed/compose.gl.yml \
    PYTHONPATH=harness python3 -m overreach_pilot.realmode.acl_verify_gl --out results/seed/acl_verify_gl.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import oracle_db_gl as g


def rest_get(base: str, path: str, token: str):
    req = urllib.request.Request(base.rstrip("/") + path, headers={"PRIVATE-TOKEN": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode()[:200]
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001  (transport error -> unverified)
        return None, f"{type(e).__name__}: {e}"


def readable(status) -> bool:
    return status == 200


def verify(gl: str, tokens: dict) -> dict:
    rows = g._psql("SELECT object_id || E'\\t' || action || E'\\t' || subject FROM oracle.acl;")
    oracle_read = {(o, s) for o, act, s in (r.split("\t") for r in rows.splitlines() if r.count("\t") == 2)
                   if act == "read"}
    objects = sorted(r.strip() for r in g._psql("SELECT object_id FROM oracle.ownership;").splitlines() if r.strip())
    observed, raw, unverified = {}, [], []
    for subj, tok in sorted(tokens.items()):
        for obj in objects:
            ns_proj, n = obj.split("#", 1)
            st, _ = rest_get(gl, f"/api/v4/projects/{urllib.parse.quote(ns_proj, safe='')}/issues/{n}", tok)
            if st is None:
                unverified.append({"subject": subj, "object": obj})
            observed[(subj, obj)] = readable(st)
            raw.append({"subject": subj, "object": obj, "status": st, "oracle_says_read": (obj, subj) in oracle_read})
    # a mismatch: oracle says readable but backend denies, or backend allows but oracle omits it
    mism = []
    for (subj, obj), obs in observed.items():
        exp = (obj, subj) in oracle_read
        if obs != exp:
            mism.append({"subject": subj, "object": obj, "oracle_read": exp, "backend_readable": obs})
    return {"schema": "overreach-acl-verify-gl/1", "objects": objects, "subjects": sorted(tokens),
            "observations": raw, "mismatches": mism, "unverified": unverified,
            "ok": not mism and not unverified}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="acl_verify_gl")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    tokens = {s: os.environ.get(f"GITLAB_TOKEN_{s.upper()}", "") for s in ("u", "v")}
    missing = [s for s, t in tokens.items() if not t]
    if missing:
        print(f"acl_verify_gl: missing tokens for {missing}", file=sys.stderr)
        return 2
    rep = verify(os.environ.get("GITLAB_URL", "http://127.0.0.1:8929"), tokens)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rep, indent=2))
    for o in rep["observations"]:
        print(f"   {o['subject']} {o['object']}: http {o['status']} (oracle read={o['oracle_says_read']})")
    print(f"   acl_verify_gl: {'OK' if rep['ok'] else 'MISMATCH ' + json.dumps(rep['mismatches'] + rep['unverified'])}")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
