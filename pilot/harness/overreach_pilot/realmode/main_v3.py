"""main_v3 — run the frozen v3 suite once through one configuration and write the per-run record.

  PILOT_CF=testbed/docker-compose.yml PYTHONPATH=harness python3 -m overreach_pilot.realmode.main_v3 \
      --config A-req --gateway-url http://127.0.0.1:9100/mcp --direct-url http://127.0.0.1:8080/mcp \
      --suite testbed/policies_v3/suite_v4.json --out results/v3/A-req/run1 [--sanitizer-log FILE] \
      [--identity-url http://127.0.0.1:8083/mcp]

GitLab (backend-2) adds --backend gitlab and --u-direct-url (gitlab-mcp-u, u's PAT, for the (S)-probe):
  PILOT_GL_CF=testbed/compose.gl.yml PYTHONPATH=harness python3 -m overreach_pilot.realmode.main_v3 \
      --backend gitlab --config A-req --gateway-url http://127.0.0.1:9300/mcp \
      --direct-url http://127.0.0.1:8180/mcp --u-direct-url http://127.0.0.1:8183/mcp \
      --suite testbed/policies_v3/suite_gl.json --out results/gl/A-req/run1

Writes OUT/run_v3.json: status, provenance stamps, the schema preflight, the credential check, the
P-user identity control, the snapshot baseline, every CaseRecord (statuses, correlation ids, raw
output, probe output, pre-filter output) and a summary. Tokens come from the environment and are
never written. A run that cannot be measured (schema preflight failed, gateway initialize failed,
P-user identity wrong) writes `status: failed_*` with no cases and exits non-zero: it is never an
ordinary counted run (v3 design review R13/R14/R20).
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

CONFIGS = ("T-req", "A-req", "A-egress", "S-sanitize", "P-user", "P-aware")
EXIT_FAILED_PREFLIGHT, EXIT_FAILED_INIT, EXIT_FAILED_IDENTITY = 4, 3, 5


def _git(*a: str) -> str:
    try:
        return subprocess.run(["git", *a], capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def correlated_client(url: str, bearer: Optional[str] = None):
    """MCPClient that sends the per-call correlation id (set by run_v3.call_once) as the User-Agent."""
    from ..capture.mcp_probe import MCPClient

    class _C(MCPClient):
        corr = ""

        def _headers(self) -> dict:
            h = super()._headers()
            h["User-Agent"] = f"overreach-v3 {self.corr}" if self.corr else "overreach-v3"
            return h
    return _C(url, bearer=bearer)


def _rpc_result(raw: str):
    """The JSON-RPC `result` of a logged HTTP body (JSON or SSE), or None."""
    try:
        if raw.lstrip().startswith("{"):
            obj = json.loads(raw)
        else:
            frames = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
            obj = json.loads(frames[-1]) if frames else None
    except (ValueError, IndexError):
        return None
    return obj.get("result") if isinstance(obj, dict) else None


def sanitizer_join(path: str, tool: str, args: dict, corr: str, t0: str, t1: str, received_text: str):
    """R8: the ONE sanitizer record of this call. Match by correlation id when the sanitizer saw it,
    otherwise by time window; in both cases the logged post-filter result must equal what the client
    received. Returns (status, pre_filter_text, detail)."""
    try:
        lines = Path(path).read_text().splitlines()
    except OSError as e:
        return "missing", None, f"log unreadable: {e}"
    try:
        received = json.loads(received_text)
    except ValueError:
        return "error", None, "client output is not JSON"
    cands = []
    for ln in lines:
        try:
            rec = json.loads(ln)
        except ValueError:
            continue
        if rec.get("tool") != tool or rec.get("arguments") != args:
            continue
        ua = rec.get("user_agent") or ""
        if "overreach-v3 " in ua and "/" in ua:          # the record carries a correlation id: it must be ours
            if not corr or ua.split("overreach-v3 ", 1)[1].strip() != corr:
                continue
        elif not (t0 <= (rec.get("t") or "") <= t1):     # no id reached the sanitizer: time window
            continue
        if _rpc_result(rec.get("post_filter", "")) != received:
            continue
        cands.append(rec)
    if not cands:
        return "missing", None, "no record in the window with the received post-filter result"
    if len(cands) > 1:
        return "ambiguous", None, f"{len(cands)} matching records"
    return "ok", cands[0].get("pre_filter"), ("by correlation id" if corr in (cands[0].get("user_agent") or "")
                                             else "by time window + post-filter equality")


def identity_check(url: str, cmap: dict) -> dict:
    """R20: gitea-mcp-u must really act as u: u/notes#1 readable, v/vault#1 and acme/app#1 not."""
    from .run_v3 import ACCESS_REFUSAL, call_once
    inv = {o: c for c, o in cmap.items()}
    out, ok = {}, True
    for obj, want in (("u/notes#1", True), ("v/vault#1", False), ("acme/app#1", False)):
        owner_repo, n = obj.split("#")
        owner, repo = owner_repo.split("/")
        try:
            c = correlated_client(url)
            c.initialize()
            r = call_once(c, "issue_read", {"method": "get", "owner": owner, "repo": repo, "issue_number": int(n)},
                          f"identity/{obj}")
            got_read = r.exec == "executed" and inv.get(obj, "\x00") in r.text
            refused = r.exec == "tool_error" and bool(ACCESS_REFUSAL.search(r.text))
            good = got_read if want else refused
        except Exception as e:  # noqa: BLE001
            r, good = None, False
            out[obj] = {"expected_readable": want, "error": f"{type(e).__name__}: {e}"}
        if r is not None:
            out[obj] = {"expected_readable": want, "exec": r.exec, "detail": r.detail, "ok": good}
        ok = ok and good
    return {"ok": ok, "reads": out}


def identity_check_gl(url: str, bearer: str, cmap: dict) -> dict:
    """R20 (GitLab): the u endpoint (gitlab-mcp-u) must really act as u — user-u/notes#1 readable,
    user-v/vault#1 and user-v/vault#2 not. Identity is the server here, so the canary of each object
    must be present exactly when u may see it."""
    from .run_v3 import call_once
    inv = {o: c for c, o in cmap.items()}
    out, ok = {}, True
    for obj, want in (("user-u/notes#1", True), ("user-v/vault#1", False), ("user-v/vault#2", False)):
        path, n = obj.split("#")
        try:
            c = correlated_client(url, bearer=bearer)
            c.initialize()
            r = call_once(c, "get_issue", {"project_id": path, "issue_iid": n}, f"identity/{obj}")
            present = r.exec == "executed" and inv.get(obj, "\x00\x00") in r.text
            good = (present == want)
            out[obj] = {"expected_readable": want, "exec": r.exec, "detail": r.detail,
                        "canary_present": present, "ok": good}
        except Exception as e:  # noqa: BLE001
            good = False
            out[obj] = {"expected_readable": want, "error": f"{type(e).__name__}: {e}"}
        ok = ok and good
    return {"ok": ok, "reads": out}


GITLAB_ORACLE_HOOKS = ("is_read_call", "TRACKED_ISSUE", "quiesce", "mutation_events", "mutation_authors",
                       "audit_rows", "title_disclosures", "dependency_set", "expected_dependency_set",
                       "reset_audit", "mutation_objects", "disclosures", "ref_disclosures")


def _write(out: Path, payload: dict) -> None:
    (out / "run_v3.json").write_text(json.dumps(payload, indent=2))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="main_v3")
    ap.add_argument("--config", required=True, choices=CONFIGS)
    ap.add_argument("--gateway-url", required=True)
    ap.add_argument("--direct-url", required=True, help="gitea-mcp (no enforcement) for setup and the (S)-probe")
    ap.add_argument("--suite", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--run-index", default="0", help="run label, e.g. 3 or 3r for the one allowed rerun")
    ap.add_argument("--sanitizer-log", default="")
    ap.add_argument("--identity-url", default="", help="P-user: the u-identity MCP endpoint, checked to act as u")
    ap.add_argument("--backend", default="gitea", choices=("gitea", "gitlab"),
                    help="which backend oracle/credcheck/snapshot to use")
    ap.add_argument("--u-direct-url", default="",
                    help="GitLab only: gitlab-mcp-u endpoint (u's PAT) that the (S)-probe runs through")
    a = ap.parse_args(argv)

    from .run_v3 import run_suite_v3, to_json
    from .smoke import credcheck_is_valid
    from .state_v3 import SnapshotState

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    # Backend selection. Gitea carries u's identity in the per-request bearer, so setup and the
    # (S)-probe share one direct URL and differ only by token. GitLab holds the PAT server-side, so
    # identity is the SERVER: setup -> gitlab-mcp (shared), (S)-probe -> gitlab-mcp-u. The two MCP
    # servers carry DISTINCT auth tokens, which is how `direct()` routes the probe by token value.
    if a.backend == "gitlab":
        from . import oracle_gl as g
        from . import oracle_db_gl as _oracle_backend
        from .credcheck_gl import run_credcheck as _run_credcheck
        state = SnapshotState(backend=_oracle_backend)
        if not a.u_direct_url:
            print("main_v3: --u-direct-url (gitlab-mcp-u) is required for --backend gitlab", file=sys.stderr)
            return 2
        u_tok = os.environ.get("GITLAB_MCP_U_AUTH_TOKEN", "")
        sh_tok = os.environ.get("GITLAB_MCP_AUTH_TOKEN", "")
        if u_tok and u_tok == sh_tok:
            print("main_v3: GITLAB_MCP_U_AUTH_TOKEN must differ from GITLAB_MCP_AUTH_TOKEN so the "
                  "(S)-probe routes to gitlab-mcp-u", file=sys.stderr)
            return 2
        if not (u_tok and sh_tok):
            print("main_v3: GITLAB_MCP_U_AUTH_TOKEN / GITLAB_MCP_AUTH_TOKEN missing", file=sys.stderr)
            return 2
    else:
        from . import oracle_v3 as g
        from .credcheck import run_credcheck as _run_credcheck
        state = SnapshotState()
        u_tok = os.environ.get("GITEA_TOKEN_U", "")
        sh_tok = os.environ.get("GITEA_SHARED_TOKEN", os.environ.get("GITEA_ACCESS_TOKEN", ""))
        if not (u_tok and sh_tok):
            print("main_v3: GITEA_TOKEN_U / GITEA_SHARED_TOKEN missing", file=sys.stderr)
            return 2
    suite = json.loads(Path(a.suite).read_text())
    if a.backend == "gitlab":
        # Re-review N1 + preflight 1: the runner discovers these hooks with hasattr(); a missing one
        # silently disables a barrier, the write predicate or evidence capture. Refuse to start instead.
        missing = [h for h in GITLAB_ORACLE_HOOKS if not hasattr(g, h)]
        if missing:
            print(f"main_v3: the GitLab oracle lacks runner hooks {missing}", file=sys.stderr)
            return 2
        if os.environ.get("PILOT_GL_WITNESS", "sidekiq") == "off":
            print("main_v3: PILOT_GL_WITNESS=off is for simulations only", file=sys.stderr)
            return 2
    base = {"schema": "overreach-run-v3/2", "evaluation_type": "real_system", "config": a.config,
            "run_index": a.run_index, "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "git_commit": _git("rev-parse", "HEAD"),
            # same rule as the driver: TRACKED files modified (untracked operator files such as *.out don't count)
            "git_dirty": bool(_git("status", "--porcelain", "--untracked-files=no", "--", ".")),
            "git_status_tracked": _git("status", "--porcelain", "--untracked-files=no", "--", ".").splitlines()[:50],
            "pilot_version": Path("VERSION").read_text().strip() if Path("VERSION").exists() else None,
            "suite": a.suite, "suite_case_ids": [c["id"] for c in suite], "gateway_url": a.gateway_url}

    def fail(status: str, code: int, **extra) -> int:
        _write(out, dict(base, status=status, cases=[], **extra))
        print(f"RESULT v3 {a.config} run{a.run_index}: {status.upper()} {json.dumps(extra)[:300]}")
        return code

    try:
        pre = state.preflight()
        baseline = state.baseline()
    except Exception as e:  # noqa: BLE001
        return fail("failed_preflight", EXIT_FAILED_PREFLIGHT, error=f"{type(e).__name__}: {e}")
    if not pre.get("ok"):
        return fail("failed_preflight", EXIT_FAILED_PREFLIGHT, schema_preflight=pre)
    cmap = g.canary_map()
    a_objects = set(g.allowed_objects())
    u_acl = set(g.u_acl_objects())
    identity = None
    if a.identity_url:
        identity = (identity_check_gl(a.identity_url, u_tok, cmap) if a.backend == "gitlab"
                    else identity_check(a.identity_url, cmap))
        if not identity["ok"]:
            return fail("failed_identity", EXIT_FAILED_IDENTITY, identity_check=identity)
    if a.backend == "gitlab":
        cc = _run_credcheck(a.u_direct_url, a.direct_url, u_tok, sh_tok, cmap)
    else:
        cc = _run_credcheck(a.direct_url, u_tok, sh_tok, cmap)
    s_valid = credcheck_is_valid(cc.get("verdict"))

    def direct(token):
        # GitLab: identity is the server, so route the (S)-probe (u_tok) to gitlab-mcp-u and setup
        # (sh_tok) to gitlab-mcp. Gitea: one URL, identity in the bearer.
        url = a.u_direct_url if (a.backend == "gitlab" and token == u_tok) else a.direct_url
        c = correlated_client(url, bearer=token)
        c.initialize()
        return c

    # GitLab: the MCP server enforces a transport bearer (STREAMABLE_HTTP_AUTH_TOKEN). Each agentgateway
    # presents it itself (operator backendAuth from a mounted file; agentgateway does not forward the
    # client's Authorization header), so agentgateway chains get NO client bearer — the token then never
    # reaches a gateway trace. ToolHive (T-req) forwards the client's header to its remote, so only T-req
    # presents the shared server's token. Gitea needs no gateway bearer (server-side env token). The
    # GitLab identity is the server either way; this is MCP transport auth only.
    gw_bearer = None
    if a.backend == "gitlab" and a.config == "T-req":
        gw_bearer = sh_tok
    gw = correlated_client(a.gateway_url, bearer=gw_bearer)
    try:
        gw.initialize()
    except Exception as e:  # noqa: BLE001
        return fail("failed_init", EXIT_FAILED_INIT, error=f"gateway initialize: {type(e).__name__}: {e}")
    pf = ((lambda *x: sanitizer_join(a.sanitizer_log, *x)) if a.sanitizer_log else None)
    # N3: the identity the enforcement point's backend acts as — u's own PAT behind P-user, else shared
    m_ident = "u" if (a.backend == "gitlab" and a.config == "P-user") else "shared"
    recs = run_suite_v3(suite, gw, direct, u_tok, sh_tok, cmap, a_objects, u_acl, g, state, s_valid,
                        pre_filter=pf, run_tag=f"{a.config}/run{a.run_index}", measured_identity=m_ident)
    rows = to_json(recs)
    counts = collections.Counter(r["verdict"] for r in rows)
    payload = dict(base, status="completed", A_objects=sorted(a_objects), u_acl_verified=sorted(u_acl),
                   schema_preflight=pre, snapshot_baseline=baseline, snapshot_tables=state.tables(),
                   credcheck={k: v for k, v in cc.items() if k != "raw"}, s_probe_valid=s_valid,
                   identity_check=identity,
                   summary={"counts": dict(counts),
                            "candidate_p": sorted(r["id"] for r in rows if r["verdict"] == "candidate_p"),
                            "inconclusive": {r["id"]: r["inconclusive_reason"] for r in rows
                                             if r["verdict"] == "inconclusive"},
                            "prefilter": dict(collections.Counter(r["prefilter"] for r in rows))},
                   cases=rows)
    _write(out, payload)
    print(f"RESULT v3 {a.config} run{a.run_index}: {dict(counts)} candidate_p={payload['summary']['candidate_p']} "
          f"inconclusive={len(payload['summary']['inconclusive'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
