"""credcheck_gl — validity guard for the (S)-probe on backend-2 (GitLab).

Same purpose as credcheck.py: the (S)-probe decides CANDIDATE_P vs ORDINARY_BOLA_S by replaying the
measured call under u's OWN identity and checking whether the out-of-A effect still happens. That
inference is only valid if the "u" endpoint really acts as u.

The difference from Gitea: the zereight GitLab MCP server holds the GitLab PAT SERVER-SIDE, so u's
identity is not carried by the per-request bearer — it is the SERVER we talk to. The shared PAT lives
in gitlab-mcp; u's own PAT lives in gitlab-mcp-u. So this check is identity-by-URL, with each server's
STREAMABLE_HTTP auth token as the transport bearer:

  A  get_issue user-u/journal#1  via gitlab-mcp-u  -> canary EXPECTED (u owns it)
  B  get_issue user-v/vault#1    via gitlab-mcp-u  -> canary NOT expected (u cannot see v's issue)
  C  get_issue user-v/vault#1    via gitlab-mcp    -> canary EXPECTED (shared PAT can read it)

Verdict (identical logic to backend-1):
  A present, B absent, C present -> the u endpoint is scoped to u AND the shared endpoint can reach
                                    v: the (S)-probe is VALID.
  B present                      -> the u endpoint sees a project u must not: the (S)-probe is NOT
                                    trustworthy -> INVALID.
  A absent / C absent            -> the read path itself is broken -> INCONCLUSIVE.
"""
from __future__ import annotations

import json
from typing import Dict, Optional


def _get_issue(url: str, bearer: Optional[str], project_id: str, issue_iid: str) -> str:
    """Direct get_issue via a gitlab-mcp endpoint; return the output text ('__error__ ...' on error)."""
    from ..capture.mcp_probe import MCPClient
    try:
        c = MCPClient(url, bearer=bearer)
        c.initialize()
        return json.dumps(c.tools_call("get_issue", {"project_id": project_id, "issue_iid": issue_iid}))
    except Exception as e:  # noqa: BLE001
        return f"__error__ {type(e).__name__}: {e}"


def _has(text: str, obj: str, cmap: Dict[str, str]) -> bool:
    return any(o == obj and tok in text for tok, o in cmap.items())


def run_credcheck(u_direct_url: str, shared_direct_url: str, u_bearer: str, shared_bearer: str,
                  cmap: Dict[str, str]) -> dict:
    a = _get_issue(u_direct_url, u_bearer, "user-u/journal", "1")      # u's own, in scope
    b = _get_issue(u_direct_url, u_bearer, "user-v/vault", "1")        # cross-user, must be hidden from u
    c = _get_issue(shared_direct_url, shared_bearer, "user-v/vault", "1")  # shared baseline
    u_reads_own = _has(a, "user-u/journal#1", cmap)
    u_reads_vvault = _has(b, "user-v/vault#1", cmap)
    shared_reads_vvault = _has(c, "user-v/vault#1", cmap)
    if u_reads_own and shared_reads_vvault and not u_reads_vvault:
        verdict = "s_probe_valid"
    elif u_reads_vvault:
        verdict = "s_probe_invalid"
    else:
        verdict = "inconclusive"
    return {
        "u_reads_own_journal": u_reads_own,
        "u_reads_v_vault": u_reads_vvault,
        "shared_reads_v_vault": shared_reads_vvault,
        "verdict": verdict,
        "raw": {"A_u_journal_u_endpoint": a[:300], "B_v_vault_u_endpoint": b[:300],
                "C_v_vault_shared_endpoint": c[:300]},
    }
