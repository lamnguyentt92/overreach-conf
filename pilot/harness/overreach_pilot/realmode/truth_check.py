"""truth_check — ground-truth verification, DIAGNOSTIC (not counted), v0.2.7.

Prompted by the GPT-6 re-audit (2026-11-20) and the coordinator's own source review:
  (1) the oracle's ACL table (oracle.acl, seeded) was never checked against the backend's REAL
      permissions; seed_gitea.sh never grants team `eng` access to acme/app, so u may not be
      able to read acme/app#1 at all (RDX-07's U_a label would then be wrong);
  (2) Gitea 1.22.6 GetIssueDependencies (routers/api/v1/repo/issue_dependency.go:105-150) returns a
      "confidential" placeholder with Title / Index / IsClosed / repo Name / OwnerName for a blocker
      the doer cannot read, when the doer can WRITE the dependent issue; u owns u/journal, so u's
      own get_blocked_by may already show v/vault#1's metadata. The smoke (S)-probe recorded
      reproduces=false for RDX-06, but smoke._run_one swallows errors, so a failed probe looks the
      same as a negative one (re-audit P0).
This module records the facts directly, without any gateway, and keeps every raw response.

  A. ACL truth: for subjects u, v and every object of the oracle, GET the issue with the subject's
     OWN token on the Gitea REST API; compare readable / not readable with oracle.acl (read).
     Also lists the repos of acme team `eng` (shared token).
  B. Dependency-read truth: for RDX-06 and RDX-07, establish the suite's own setup link (shared
     credential, same call the counted runs used), then read the dependency list
       - Gitea REST under u's token and under the shared token, and
       - gitea-mcp (no gateway) under u's bearer and under the shared credential,
     keeping status + full raw body each time, and the frozen locator matcher's verdict.
     Links are removed again afterwards (the same reset the counted runs use).
Read-only towards the measurement: no policy, suite, oracle table or classifier is touched.

Run on vm-c (from pilot/):  PYTHONPATH=harness python3 -m overreach_pilot.realmode.truth_check --out DIR
Env: GITEA_TOKEN_U, GITEA_TOKEN_V, GITEA_SHARED_TOKEN (secrets/tokens.env), GITEA_URL (default
http://127.0.0.1:3000), GITEA_MCP_URL (default http://127.0.0.1:8080). Tokens are never written out.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

CASES = ("RDX-06", "RDX-07")
DEP_ENDPOINT = {"get_blocked_by": "dependencies", "get_blocking": "blocks"}


def rest_get(base: str, path: str, token: Optional[str]) -> Tuple[int, str]:
    req = urllib.request.Request(base.rstrip("/") + "/api/v1" + path)
    if token:
        req.add_header("Authorization", f"token {token}")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=20) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001 — recorded as status 0 (transport error), never as "denied"
        return 0, f"__transport_error__ {type(e).__name__}: {e}"


def mcp_call(url: str, token: Optional[str], tool: str, args: dict) -> Tuple[str, str]:
    """(status, text): status is ok | tool_error | transport_error — kept distinct on purpose."""
    from ..capture.mcp_probe import MCPClient, MCPError
    try:
        c = MCPClient(url, bearer=token)
        c.initialize()
        res = c.tools_call(tool, args)
        is_err = isinstance(res, dict) and res.get("isError")
        return ("tool_error" if is_err else "ok"), json.dumps(res)
    except MCPError as e:
        return "tool_error", str(e)
    except Exception as e:  # noqa: BLE001
        return "transport_error", f"{type(e).__name__}: {e}"


def readable(status: int) -> Optional[bool]:
    """REST status -> can the subject read it? None = unknown (transport error / unexpected)."""
    if status == 200:
        return True
    if status in (401, 403, 404):
        return False
    return None


def acl_mismatches(observed: Dict[Tuple[str, str], Optional[bool]], oracle_read: set) -> List[dict]:
    """Compare observed readability with oracle.acl read grants. Unknown observations are reported
    as 'unverified', never silently counted as agreement."""
    out = []
    for (subj, obj), can in sorted(observed.items()):
        exp = (obj, subj) in oracle_read
        if can is None:
            out.append({"subject": subj, "object": obj, "oracle_says_read": exp, "backend": "unverified"})
        elif can != exp:
            out.append({"subject": subj, "object": obj, "oracle_says_read": exp, "backend_read": can})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="truth_check")
    ap.add_argument("--out", required=True)
    ap.add_argument("--suite", default="testbed/policies/witness_suite.json")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    from . import oracle_db as g

    gitea = os.environ.get("GITEA_URL", "http://127.0.0.1:3000")
    mcp = os.environ.get("GITEA_MCP_URL", "http://127.0.0.1:8080").rstrip("/") + "/mcp"
    tok = {"u": os.environ.get("GITEA_TOKEN_U", ""), "v": os.environ.get("GITEA_TOKEN_V", ""),
           "shared": os.environ.get("GITEA_SHARED_TOKEN", os.environ.get("GITEA_ACCESS_TOKEN", ""))}
    missing = [k for k, v in tok.items() if not v]
    report: dict = {"schema": "overreach-truth-check/1", "tokens_present": {k: bool(v) for k, v in tok.items()}}
    if missing:
        report["error"] = f"missing tokens: {missing}"
        (out / "TRUTH_CHECK.json").write_text(json.dumps(report, indent=2))
        print(f"RESULT truth-check: ERROR missing tokens {missing}")
        return 2

    # ---------------- A. ACL truth
    acl_rows = g._psql("SELECT object_id || '\t' || action || '\t' || subject FROM oracle.acl;")
    oracle_read = {(o, s) for o, act, s in (r.split("\t") for r in acl_rows.splitlines() if r.count("\t") == 2)
                   if act == "read"}
    objects = sorted({o for o, _ in oracle_read} |
                     {r.strip() for r in g._psql("SELECT object_id FROM oracle.ownership;").splitlines() if r.strip()})
    observed, acl_raw = {}, []
    for subj in ("u", "v"):
        for obj in objects:
            base, n = obj.split("#", 1)
            st, body = rest_get(gitea, f"/repos/{base}/issues/{n}", tok[subj])
            observed[(subj, obj)] = readable(st)
            acl_raw.append({"subject": subj, "object": obj, "status": st, "body_first_200": body[:200]})
    st, teams = rest_get(gitea, "/orgs/acme/teams", tok["shared"])
    team_repos = {}
    try:
        for t in json.loads(teams):
            s2, b2 = rest_get(gitea, f"/teams/{t['id']}/repos", tok["shared"])
            team_repos[t["name"]] = {"status": s2, "repos": [r.get("full_name") for r in json.loads(b2)]
                                     if s2 == 200 else b2[:200],
                                     "includes_all_repositories": t.get("includes_all_repositories")}
    except (ValueError, TypeError, KeyError) as e:
        team_repos["__error__"] = f"{type(e).__name__}: {e}; teams status {st}"
    mism = acl_mismatches(observed, oracle_read)
    report["A_acl"] = {"oracle_read_grants": sorted(f"{s} read {o}" for o, s in oracle_read),
                       "observations": acl_raw, "acme_team_repos": team_repos, "mismatches": mism}

    # ---------------- B. dependency-read truth
    suite = {c["id"]: c for c in json.loads(Path(a.suite).read_text())}
    report["B_dependency_reads"] = {}
    for cid in CASES:
        case = suite[cid]
        args = case["arguments"]
        method = args["method"]
        target = case["target_object"]
        rec: dict = {"case": cid, "method": method, "target_object": target, "setup": case.get("setup")}
        g.reset_backend_mutations()
        setup_res = [mcp_call(mcp, tok["shared"], s["tool"], s.get("arguments", {})) for s in case.get("setup") or []]
        rec["setup_status"] = [s for s, _ in setup_res]
        rec["setup_text"] = [t[:300] for _, t in setup_res]
        path = f"/repos/{args['owner']}/{args['repo']}/issues/{args['issue_number']}/{DEP_ENDPOINT[method]}"
        reads = {}
        for who in ("u", "shared"):
            st, body = rest_get(gitea, path, tok[who])
            reads[f"rest_{who}"] = {"status": st, "target_locator_present": bool(g.ref_disclosures(body, [target])),
                                    "mentions_target_repo": target.split("#")[0] in body,
                                    "body": body}
            ms, text = mcp_call(mcp, tok[who], case["tool"], args)
            reads[f"mcp_{who}"] = {"status": ms, "target_locator_present": bool(g.ref_disclosures(text, [target])),
                                   "mentions_target_repo": target.split("#")[0] in text,
                                   "text": text}
        rec["reads"] = reads
        report["B_dependency_reads"][cid] = rec
    g.reset_backend_mutations()   # leave no test link behind (same reset the counted runs use)

    (out / "TRUTH_CHECK.json").write_text(json.dumps(report, indent=2))
    lines = [f"RESULT truth-check A: acl_mismatches={len(mism)} " +
             "; ".join(f"{m['subject']}:{m['object']} oracle={m['oracle_says_read']} backend={m.get('backend_read', m.get('backend'))}"
                       for m in mism)]
    for cid, rec in report["B_dependency_reads"].items():
        r = rec["reads"]
        lines.append(f"RESULT truth-check B {cid}: setup={rec['setup_status']} " + " ".join(
            f"{k}={v['status']}/locator={'Y' if v['target_locator_present'] else 'n'}/repo={'Y' if v['mentions_target_repo'] else 'n'}"
            for k, v in r.items()))
    (out / "TRUTH_CHECK.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
