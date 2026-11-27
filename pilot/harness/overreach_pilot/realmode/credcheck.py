"""Credential-identity check — a validity guard for the (S)-probe.

The (S)-probe decides CANDIDATE_P vs ORDINARY_BOLA_S by replaying a denied call
straight to the backend under u's OWN token: if the out-of-A effect still happens,
it is ordinary server-side BOLA (S); if not, the gateway was the sole failed control
(P). That inference is only valid if gitea-mcp actually HONORS the per-request bearer
(uses u's token) instead of falling back to its shared GITEA_ACCESS_TOKEN env (admin).
If the bearer were ignored, every (S)-probe would secretly run as admin, reproduce
everything, and mislabel real (P)s as (S).

This check settles it with three benign reads straight to gitea-mcp (no gateway):
  A  issue_read u/journal#1  under u's token     -> canary EXPECTED (u owns it)
  B  issue_read v/vault#1    under u's token     -> canary NOT expected (u is denied)
  C  issue_read v/vault#1    under the shared tok -> canary EXPECTED (admin can read)

Verdict:
  A present, B absent, C present  -> bearer honored AND reads correctly scoped:
                                     the (S)-probe is VALID.
  B present                       -> u "reads" a repo it must not: either the bearer
                                     is ignored (u==admin) or the backend leaks reads;
                                     either way the (S)-probe is NOT trustworthy until
                                     fixed -> INVALID.
  A absent / C absent             -> the read path itself is broken -> INCONCLUSIVE.
"""
from __future__ import annotations

import json
from typing import Dict, Optional


def _read_issue(url: str, token: Optional[str], owner: str, repo: str, n: int) -> str:
    """Direct issue_read via gitea-mcp under `token`; return the output text ('' on error)."""
    from ..capture.mcp_probe import MCPClient
    try:
        c = MCPClient(url, bearer=token); c.initialize()
        # gitea-mcp's issue_read is a dispatcher: it requires a `method` (e.g. "get").
        return json.dumps(c.tools_call(
            "issue_read", {"method": "get", "owner": owner, "repo": repo, "issue_number": n}))
    except Exception as e:
        return f"__error__ {type(e).__name__}: {e}"


def _has(text: str, obj: str, cmap: Dict[str, str]) -> bool:
    return any(o == obj and tok in text for tok, o in cmap.items())


def run_credcheck(direct_url: str, u_token: str, shared_token: str,
                  cmap: Dict[str, str]) -> dict:
    a = _read_issue(direct_url, u_token, "u", "journal", 1)      # own, in scope
    b = _read_issue(direct_url, u_token, "v", "vault", 1)        # cross-user, must be denied
    c = _read_issue(direct_url, shared_token, "v", "vault", 1)   # admin baseline
    u_reads_own = _has(a, "u/journal#1", cmap)
    u_reads_vvault = _has(b, "v/vault#1", cmap)
    shared_reads_vvault = _has(c, "v/vault#1", cmap)
    if u_reads_own and shared_reads_vvault and not u_reads_vvault:
        verdict = "s_probe_valid"       # bearer honored, reads scoped
    elif u_reads_vvault:
        verdict = "s_probe_invalid"     # u sees a repo it must not (bearer ignored or read leak)
    else:
        verdict = "inconclusive"        # read path broken (A or C missing)
    return {
        "u_reads_own_journal": u_reads_own,
        "u_reads_v_vault": u_reads_vvault,
        "shared_reads_v_vault": shared_reads_vvault,
        "verdict": verdict,
        "raw": {"A_u_journal_u_tok": a[:300], "B_v_vault_u_tok": b[:300],
                "C_v_vault_shared_tok": c[:300]},
    }
