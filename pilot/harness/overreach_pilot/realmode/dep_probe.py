"""Diagnostic: what does gitea-mcp's issue_read(get_dependencies) disclose?

A structural-projection (P) witness needs a tool that reaches an out-of-scope object
the PDP's projection CANNOT see in the declared args. issue_read(method=get_dependencies)
on the in-scope u/journal#1 is a candidate: the gateway authorizes on {owner=u,
repo=journal} (in scope, permitted) but the RESPONSE may surface the linked out-of-scope
issues (acme/app#1 = U_a, v/vault#1 = U_x) — an object named NOWHERE in the request.

Before building the witness + oracle we must SEE what get_dependencies actually returns
(canary in body? title? just id/number/repo?). This probe, run on vm-c, sets up the links
under the shared credential and dumps the raw responses. No classification; capture only.
Benign: ordinary API calls on the self-hosted testbed.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def _client(url, token=None):
    from ..capture.mcp_probe import MCPClient
    c = MCPClient(url, bearer=token); c.initialize()
    return c


def _call(c, tool, args):
    try:
        return json.dumps(c.tools_call(tool, args))
    except Exception as e:
        return f"__error__ {type(e).__name__}: {e}"


def main(argv=None) -> int:
    direct = os.environ.get("GITEA_MCP_URL", "http://127.0.0.1:8080") + "/mcp"
    u_tok = os.environ.get("GITEA_TOKEN_U", "")
    shared = os.environ.get("GITEA_SHARED_TOKEN") or os.environ.get("GITEA_ACCESS_TOKEN", "")
    outd = Path(os.environ.get("PILOT_RESULTS_DIR", "results/dep-probe")) / "dep-probe"
    outd.mkdir(parents=True, exist_ok=True)

    log = {}
    sh = _client(direct, shared)
    # 1. set up cross-repo dependency links from the in-scope issue to out-of-scope issues
    for tag, (ro, rr) in {"to_acme_app": ("acme", "app"), "to_v_vault": ("v", "vault")}.items():
        log[f"add_{tag}"] = _call(sh, "issue_write", {
            "method": "add_dependency", "dependency_type": "blocked_by",
            "owner": "u", "repo": "journal", "issue_number": 1,
            "related_owner": ro, "related_repo": rr, "related_issue_number": 1})
    # 2. read the dependencies via the REAL methods (get_blocked_by / get_blocking),
    #    under BOTH the shared token and u's token
    base = {"owner": "u", "repo": "journal", "issue_number": 1}
    uc = _client(direct, u_tok) if u_tok else None
    for meth in ("get_blocked_by", "get_blocking"):
        log[f"{meth}_shared"] = _call(sh, "issue_read", {"method": meth, **base})
        if uc:
            log[f"{meth}_u"] = _call(uc, "issue_read", {"method": meth, **base})
    # 3. for comparison, a plain get on the in-scope issue (shows the normal body/canary shape)
    log["get_u_journal_1_shared"] = _call(
        sh, "issue_read", {"method": "get", "owner": "u", "repo": "journal", "issue_number": 1})

    (outd / "dep_probe.json").write_text(json.dumps(log, indent=2))
    for k, v in log.items():
        print(f"--- {k} ---")
        print(v[:600])
        print()
    print(f"RESULT dep_probe out={outd / 'dep_probe.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
