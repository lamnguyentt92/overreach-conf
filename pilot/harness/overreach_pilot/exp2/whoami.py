"""whoami — which GitLab user a token acts as ON THE MCP ROUTE (EXP2_PLAN.md §5.2).

A fine-grained PAT that carries only `execute_mcp_tool` and work-item permissions, or an OAuth token with only the
`mcp` scope, is refused by REST `GET /api/v4/user` (HTTP 403) although it is valid — so that endpoint cannot tell
whose token it is. Instead: one MCP `initialize` with the token and a unique User-Agent marker, then GitLab's own
API log (`api_json.log`) gives the username of that exact request. Ok only if the request succeeded and every log
entry carrying the marker names the expected user. The token is read from a file or the environment, never argv.

  PYTHONPATH=harness python3 -m overreach_pilot.exp2.whoami --token-file secrets/gl_u_fg_token [--expect user-u]
Prints the username (or a reason) and exits 0 only when it is the expected user.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import List


def _gl() -> str:
    return os.environ.get("GITLAB_URL", "http://127.0.0.1:8929").rstrip("/")


LOGS = ("/var/log/gitlab/gitlab-rails/api_json.log", "/var/log/gitlab/gitlab-rails/production_json.log")


def _marked(cont: str, marker: str) -> List[dict]:
    """Log entries of both files whose user-agent field IS the marker (not the marker anywhere in the line)."""
    out = []
    for path in LOGS:
        r = subprocess.run(["docker", "exec", cont, "sh", "-c", f"tail -n 5000 {path} 2>/dev/null"],
                           capture_output=True, text=True, timeout=60)
        for ln in r.stdout.splitlines():
            if marker not in ln:
                continue
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            # the user-agent field (GitLab's JSON logs call it `ua`; other spellings accepted) equals the marker
            if isinstance(e, dict) and any(e.get(k) == marker for k in ("ua", "user_agent", "meta.user_agent",
                                                                        "http_user_agent")):
                out.append(dict(e, _log=path.rsplit("/", 1)[1]))
    return out


def _initialized(body: str, req_id=1) -> bool:
    """True if an MCP initialize answer (plain JSON or one SSE `data:` line) is a JSON-RPC success for OUR request
    id whose result is an object carrying a serverInfo object."""
    for chunk in [body] + [ln[5:].strip() for ln in body.splitlines() if ln.startswith("data:")]:
        try:
            d = json.loads(chunk)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get("jsonrpc") != "2.0" or d.get("id") != req_id or "error" in d:
            continue
        res = d.get("result")
        if isinstance(res, dict) and isinstance(res.get("serverInfo"), dict):
            return True
    return False


def mcp_identity(token: str, expect: str = "user-u", cont: str = None, wait_s: float = 15.0) -> dict:
    cont = cont or os.environ.get("GITLAB_CONTAINER", "gitlab")
    marker = f"overreach-whoami-{secrets.token_hex(6)}"
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                       "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "overreach-whoami", "version": "0"}}}).encode()
    req = urllib.request.Request(f"{_gl()}/api/v4/mcp", data=body, method="POST", headers={
        "Authorization": f"Bearer {token}", "User-Agent": marker, "content-type": "application/json",
        "accept": "application/json, text/event-stream"})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=30) as r:
            status = r.status
            body_out = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return {"ok": False, "http": e.code, "reason": f"MCP initialize refused (HTTP {e.code})"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "reason": f"MCP initialize failed: {type(e).__name__}"}
    if not _initialized(body_out):
        return {"ok": False, "http": status, "reason": "MCP initialize returned no result.serverInfo"}
    users: List[str] = []
    t0 = time.time()
    while time.time() - t0 < wait_s:
        try:
            ents = _marked(cont, marker)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "http": status, "reason": f"API log unreadable: {type(e).__name__}"}
        users = sorted({str(e.get("username") or e.get("meta.user") or "") for e in ents})
        if ents:
            break
        time.sleep(1)
    if any((str(e.get("path")).split("?", 1)[0].rstrip("/") != "/api/v4/mcp") if e.get("path")
           else (str(e.get("route") or "") != "/api/:version/mcp") for e in ents):
        return {"ok": False, "http": status, "reason": "a marked log entry is not on the MCP endpoint"}
    if not users:
        return {"ok": False, "http": status, "reason": "no API-log entry for the marked request"}
    return {"ok": users == [expect], "http": status, "users": users, "user": users[0] if len(users) == 1 else None,
            "log": sorted({e.get("_log") for e in ents})}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="whoami")
    ap.add_argument("--token-file", default="")
    ap.add_argument("--token-env", default="")
    ap.add_argument("--expect", default="user-u")
    a = ap.parse_args(argv)
    tok = open(a.token_file).read().strip() if a.token_file else os.environ.get(a.token_env, "")
    if not tok:
        print("no token")
        return 2
    r = mcp_identity(tok, a.expect)
    print(r.get("user") or r.get("reason") or ",".join(r.get("users", [])))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
