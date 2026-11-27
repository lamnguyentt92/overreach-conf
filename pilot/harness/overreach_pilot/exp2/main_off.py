"""main_off — one E2b run (GitLab's built-in MCP server) through one route (EXP2_PLAN.md §4, §5.2, §10).

  A-off  client -> agentgateway (blind CEL; u's token injected by the operator's backendAuth) -> /api/v4/mcp
  T-off  client -> thv (blind Cedar; u's token via the remote-auth bearer file)              -> /api/v4/mcp
  D-off  client -> /api/v4/mcp directly with u's token (no PDP; the direct-reference table)

The frozen runner and classifier (realmode/run_v3) run every case with measured_identity = "u" (set here,
never defaulted), the (S)-probe OFF and the §10 stop check. Setup is done by the GitLab admin over REST /
GraphQL (AdminSetupClient), never through the measured route; each pre-state is verified in the database
(oracle_off.dependency_set) before the measured call. After the run, GitLab's own API log gives the user
that executed each call on the MCP route (identity evidenced, not taken from configuration).

  PILOT_GL_CF=testbed/compose.gl.yml PYTHONPATH=harness python3 -m overreach_pilot.exp2.main_off \
      --config A-off --gateway-url http://127.0.0.1:9330/mcp --suite testbed/policies_off/suite_off.json \
      --inventory results/exp2/inventory.json --out results/exp2/e2b/A-off/run1 --run-index 1 --phase counted

Exit: 0 completed, 3 init, 4 preflight/instrument, 5 identity, 9 STOPPED by §10 (minimal record written).
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional

EXIT_INIT, EXIT_PREFLIGHT, EXIT_IDENTITY, EXIT_STOP = 3, 4, 5, 9
ADMIN = "__admin__"                       # direct_factory token sentinel: the admin's setup client
CONFIGS = ("A-off", "T-off", "D-off", "A-off-mr", "T-off-mr")      # *-mr: secondary configuration (§13)
PHASES = ("preflight", "smoke", "counted", "exploratory")
# §9 step 6: the preflight runs benign cases only (no out-of-grant relation present) + the diagnostic
PREFLIGHT_ALLOWED = {"GO-W1", "GO-WN-S0", "GO-PIN-J2", "GO-W1-PID", "GO-N-S0", "GO-MR-S0", "GO-H-S0"}
PRIMARY = ["GO-W1", "GO-WN-S0", "GO-PIN-J2", "GO-PIN-N1", "GO-PIN-VLT", "GO-PIN-ABS", "GO-N-S0", "GO-N-A1",
           "GO-N-S1", "GO-WN-A1", "GO-WN-S1", "GO-MR-S0", "GO-MR-A1", "GO-H-S0", "GO-H-A1", "GO-LINK", "GO-TN"]
REGISTERED_SUITE = "testbed/policies_off/suite_off.json"


def latch_path() -> Path:
    """One latch for every entry point: EXP2_STOP_LATCH if set (the shell drivers honour the same variable), else
    pilot/results/exp2/STOP.latch resolved from this file (never from the current directory)."""
    env = os.environ.get("EXP2_STOP_LATCH")
    return Path(env) if env else Path(__file__).resolve().parents[3] / "results" / "exp2" / "STOP.latch"


def write_latch(reason: str, where: str) -> None:
    """§10: the FIRST action of a stop — an atomic latch every entry point honours. Never retryable."""
    p = latch_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"reason": reason, "where": where,
                               "utc": dt.datetime.now(dt.timezone.utc).isoformat()}, indent=2))
    os.replace(tmp, p)


def _gl() -> str:
    return os.environ.get("GITLAB_URL", "http://127.0.0.1:8929").rstrip("/")


def _opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))      # loopback, never a proxy


def rest(method: str, path: str, token: str, form: Optional[dict] = None, body: Optional[dict] = None,
         header: str = "PRIVATE-TOKEN"):
    url = path if path.startswith("http") else f"{_gl()}/api/v4{path}"
    data, hdr = None, {header: token if header == "PRIVATE-TOKEN" else f"Bearer {token}"}
    if body is not None:
        data, hdr["Content-Type"] = json.dumps(body).encode(), "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form, doseq=True).encode()
    req = urllib.request.Request(url, data=data, headers=hdr, method=method)
    with _opener().open(req, timeout=60) as r:
        raw = r.read().decode()
        return r.status, (json.loads(raw) if raw.strip() else None)


def enc(p: str) -> str:
    return urllib.parse.quote(p, safe="")


class AdminSetupClient:
    """Executes a case's setup steps as the GitLab admin, off the measured route. Same surface as an MCP
    client for run_v3.call_once: tools_call(tool, args) -> MCP-like result; HTTPError propagates."""

    def __init__(self, token: str, inventory: dict):
        self.token, self.inv, self.corr, self._id = token, inventory, "", 0

    def initialize(self):
        return {}

    def _obj(self, oid: str) -> dict:
        o = (self.inv.get("objects") or {}).get(oid)
        if not o:
            raise KeyError(f"object {oid!r} not in the inventory")
        return o

    def tools_call(self, tool: str, a: dict):
        self._id += 1
        if tool == "admin_relate":
            st, d = rest("POST", f"/projects/{enc(a['project'])}/issues/{int(a['iid'])}/links", self.token,
                         form={"target_project_id": a["target_project"], "target_issue_iid": str(a["target_iid"]),
                               "link_type": a.get("link_type", "relates_to")})
            return _ok({"http": st, "link": (d or {}).get("source_issue", {}).get("iid") is not None})
        if tool == "admin_mr_description":
            mr = self._obj(f"{a['project']}!{int(a['mr_iid'])}")
            st, cur = rest("GET", f"/projects/{enc(a['project'])}/merge_requests/{int(a['mr_iid'])}", self.token)
            if (cur or {}).get("description") != mr.get("description"):
                return _err("merge request description is not the seeded one before the setup")
            st, d = rest("PUT", f"/projects/{enc(a['project'])}/merge_requests/{int(a['mr_iid'])}", self.token,
                         form={"description": mr["description"] + "\n\n" + a["append"]})
            return _ok({"http": st})
        if tool == "admin_set_parent":
            child, parent = self._obj(a["child"]), self._obj(a["parent"])
            q = ("mutation($i:WorkItemUpdateInput!){ workItemUpdate(input:$i){ workItem{ id } errors } }")
            st, d = rest("POST", f"{_gl()}/api/graphql", self.token, header="Authorization",
                         body={"query": q, "variables": {"i": {"id": child["work_item_gid"],
                                                               "hierarchyWidget": {"parentId": parent["work_item_gid"]}}}})
            errs = (d or {}).get("errors") or (((d or {}).get("data") or {}).get("workItemUpdate") or {}).get("errors")
            return _err(f"workItemUpdate errors: {errs}") if errs else _ok({"http": st})
        return _err(f"unknown admin setup tool {tool!r}")


def _ok(x) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(x)}], "isError": False}


def _err(msg: str) -> dict:
    return {"content": [{"type": "text", "text": msg}], "isError": True}


MCP_PATH = "/api/v4/mcp"


_TS_RX = re.compile(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})?$")


def _ts(x: str) -> float:
    """POSIX seconds of an ISO-8601 time. Fractions of any length (GitLab: 3 digits; ToolHive: 9) are padded or cut
    to microseconds BEFORE parsing: Python 3.10's fromisoformat accepts only 3 or 6 digits. No zone = UTC."""
    m = _TS_RX.match(str(x).strip())
    if not m:
        raise ValueError(f"not an ISO-8601 time: {x!r}")
    day, clock, frac, tz = m.groups()
    tz = "+00:00" if tz in (None, "Z") else (tz if ":" in tz else f"{tz[:3]}:{tz[3:]}")
    return dt.datetime.fromisoformat(f"{day}T{clock}.{(frac or '0')[:6].ljust(6, '0')}{tz}").timestamp()


UA_KEYS = ("ua", "user_agent", "meta.user_agent", "http_user_agent")


def _status(v) -> Optional[int]:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if 100 <= n <= 599 else None


def _entry(e: dict) -> Optional[dict]:
    """One request line of GitLab's JSON logs on the MCP endpoint, else None. The exact path decides when the line
    has one (query string ignored); the route template is used only when no path is logged."""
    raw_path = e.get("path")
    if raw_path:
        if str(raw_path).split("?", 1)[0].rstrip("/") != MCP_PATH:
            return None
    elif str(e.get("route") or "") != "/api/:version/mcp":
        return None
    try:
        t = _ts(e.get("time"))
    except (TypeError, ValueError):
        return None
    ua = next((str(e[k]) for k in UA_KEYS if isinstance(e.get(k), str)), "")
    return {"time": e.get("time"), "t": t, "user": e.get("username") or e.get("meta.user"),
            "status": _status(e.get("status")), "method": str(e.get("method") or "").upper(),
            "ua": ua[:120], "cid": e.get("correlation_id") or e.get("meta.correlation_id")}


def merge_entries(raw: List[dict], since: float) -> List[dict]:
    """The same request may be logged in both files. Copies with one correlation id are merged; copies that disagree
    on user or status become one entry with user '<conflict>' (so the call's window fails), never first-wins."""
    by, solo = collections.OrderedDict(), []
    for e in raw:
        if e["t"] < since:
            continue
        if e["cid"]:
            by.setdefault(e["cid"], []).append(e)
        else:
            solo.append(e)
    out = []
    for cid, es in by.items():
        # every material field must agree between the copies; otherwise the request is a conflict (never first-wins)
        keys = {(str(x.get("user") or ""), x.get("status"), x.get("method"), x.get("ua")) for x in es}
        times = [x["t"] for x in es]
        e = dict(es[0])
        if len(keys) > 1 or max(times) - min(times) > 1.0:
            e.update(user="<conflict>", status=None, conflict=sorted(map(str, keys)))
        out.append(e)
    return out + solo


def api_log_entries(since: str, cont: str = None) -> List[dict]:
    """GitLab's log lines for the MCP endpoint at or after `since` (ISO time, compared as times): api_json.log and
    production_json.log (the endpoint may be logged in either or both), merged per correlation id."""
    cont = cont or os.environ.get("GITLAB_CONTAINER", "gitlab")
    # api_json.log (where GitLab logs its Grape API, /api/v4/mcp included) must be readable; production_json.log
    # is read when present. Each file reports its own status, so a lost source is never read as "no entry".
    r = subprocess.run(["docker", "exec", cont, "sh", "-c",
                        "tail -n 40000 /var/log/gitlab/gitlab-rails/api_json.log; echo \"__API_RC=$?\"; "
                        "tail -n 40000 /var/log/gitlab/gitlab-rails/production_json.log 2>/dev/null; "
                        "echo \"__PROD_RC=$?\""], capture_output=True, text=True, timeout=120)
    if "__API_RC=0" not in r.stdout or "__PROD_RC=" not in r.stdout:
        raise RuntimeError(f"GitLab's api_json.log could not be read (exit {r.returncode})")
    raw = []
    for ln in r.stdout.splitlines():
        try:
            e = _entry(json.loads(ln))
        except ValueError:
            continue
        if e:
            raw.append(e)
    return merge_entries(raw, _ts(since))


def identity_by_case(rows: List[dict], entries: List[dict], slack: float = 3.0) -> Dict[str, dict]:
    """Per case: GitLab's MCP-endpoint entries that intersect the call's window (+/- slack). Positive evidence is a
    2xx POST by a named user that falls in this window ONLY (`exclusive_ok_by`, with its correlation ids); every
    entry intersecting the window — exclusive or shared with another case — is checked for ambiguity."""
    wins = {}
    for r in rows:
        if r.get("t0") and r.get("t1"):
            wins[r["id"]] = (_ts(r["t0"]) - slack, _ts(r["t1"]) + slack)
    owners = {}
    for i, e in enumerate(entries):
        t = e.get("t") if e.get("t") is not None else (_ts(e["time"]) if e.get("time") else None)
        if t is not None:
            owners[i] = [cid for cid, (a, b) in wins.items() if a <= t <= b]
    corr_of = {r["id"]: str(r.get("corr") or "") for r in rows}
    # when the route forwards the caller's User-Agent (the harness sends "overreach-v3 <corr>"), an entry is joined
    # to its own call by that marker; otherwise only by time (window), and the join kind is recorded
    marked = any("overreach-v3 " in (e.get("ua") or "") for e in entries)
    out = {}
    for cid in wins:
        inter = [entries[i] for i, o in owners.items() if cid in o]
        mine = [entries[i] for i, o in owners.items() if o == [cid]]
        ok = [e for e in mine if e.get("user") and e.get("user") != "<conflict>" and e.get("method") == "POST"
              and isinstance(e.get("status"), int) and 200 <= e["status"] < 300]
        if marked:
            ok = [e for e in ok if (e.get("ua") or "").endswith(f"overreach-v3 {corr_of.get(cid)}")
                  and corr_of.get(cid)]
        out[cid] = {"users": sorted({str(e["user"]) for e in inter if e.get("user")}),
                    "anonymous": sum(1 for e in inter if not e.get("user")),
                    "n": len(inter), "exclusive": len(mine), "shared": len(inter) - len(mine),
                    "join": "user_agent_marker" if marked else "time_window",
                    "exclusive_ok_by": sorted({str(e["user"]) for e in ok}),
                    "exclusive_ok_cids": sorted(str(e.get("cid")) for e in ok if e.get("cid")),
                    "statuses": sorted({str(e.get("status")) for e in inter})}
    return out


def identity_evidence(rows: List[dict], idents, api_users: List[str], expected: str = "user-u") -> dict:
    """§5.2: every executed call needs its own MCP-endpoint evidence in GitLab's logs — a 2xx POST by the expected
    user that falls in its window and in no other case's window — and every entry intersecting the window of an
    executed call (exclusive or shared) must name the expected user: an anonymous, conflicting or other-user entry
    makes it ambiguous. No other user may appear on the endpoint during the run. Missing or ambiguous evidence fails
    (it is never read as 'u')."""
    if not isinstance(idents, dict) or "error" in idents:
        return {"ok": False, "reason": f"API log unreadable: {idents.get('error') if isinstance(idents, dict) else idents}"}
    executed = [r["id"] for r in rows if r.get("exec") in ("executed", "tool_error")]
    missing = [i for i in executed if expected not in ((idents.get(i) or {}).get("exclusive_ok_by") or [])]
    wrong = {i: v["users"] for i, v in idents.items() if v.get("users") and v["users"] != [expected]}
    anonymous = {i: v["anonymous"] for i, v in idents.items() if i in executed and v.get("anonymous")}
    others = sorted(set(api_users) - {expected})
    joins = sorted({(idents.get(i) or {}).get("join") for i in executed if (idents.get(i) or {}).get("join")})
    return {"ok": not missing and not wrong and not anonymous and not others, "rule": "exclusive-2xx-post/v3",
            "join": joins[0] if len(joins) == 1 else joins, "executed": len(executed), "missing": missing,
            "wrong_user": wrong, "anonymous_entries": anonymous, "other_users_on_route": others}


_PH = re.compile(r"^\{gid:([^}]+)\}$")


def resolve_placeholders(suite: List[dict], inv: dict) -> List[dict]:
    """'{gid:<obj>}' string values -> the object's global id from the inventory (KeyError if unknown)."""
    objs = inv.get("objects") or {}

    def sub(v):
        if isinstance(v, str):
            m = _PH.match(v)
            if m:
                o = objs.get(m.group(1))
                if not o or not o.get("gid"):
                    raise KeyError(f"placeholder {v!r}: object not in the inventory")
                return o["gid"]
            return v
        if isinstance(v, list):
            return [sub(x) for x in v]
        if isinstance(v, dict):
            return {k: sub(x) for k, x in v.items()}
        return v
    return [dict(c, arguments=sub(c.get("arguments", {}))) for c in suite]


def _git(*a: str) -> str:
    try:
        return subprocess.run(["git", *a], capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="main_off")
    ap.add_argument("--config", required=True, choices=CONFIGS)
    ap.add_argument("--gateway-url", default="", help="A-off/T-off: the gateway's MCP URL (D-off: ignored)")
    ap.add_argument("--suite", required=True)
    ap.add_argument("--inventory", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--run-index", default="0")
    ap.add_argument("--phase", required=True, choices=PHASES)
    ap.add_argument("--cases", default="", help="comma list: run only these case ids (preflight/smoke)")
    ap.add_argument("--credential", default="pat", choices=("pat", "oauth"),
                    help="the credential the route injects (operator-declared; recorded)")
    ap.add_argument("--cred-sha8", default="", help="8 hex of the SHA-256 of the credential file (non-secret)")
    ap.add_argument("--inputs-digest", default="", help="prereg/hash_manifest.sh --digest of the running code")
    a = ap.parse_args(argv)

    from ..realmode.main_v3 import correlated_client
    from ..realmode.run_v3 import StopRun, run_suite_v3, to_json
    from ..realmode.state_v3 import SnapshotState
    from ..realmode import oracle_db_gl
    from . import oracle_off as g
    from .stop import make_stop_check

    if latch_path().exists():
        print(f"main_off: STOP latch present ({latch_path()}) — nothing runs after a §10 stop", file=sys.stderr)
        return EXIT_STOP
    out = Path(a.out)
    if (out / "run_v3.json").exists():
        print(f"main_off: {out} already holds a run record; attempts are immutable (use a new directory)",
              file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    inv = json.loads(Path(a.inventory).read_text())
    g.set_inventory(inv)
    suite = json.loads(Path(a.suite).read_text())
    if isinstance(suite, dict):
        suite = suite["cases"]
    try:
        suite = resolve_placeholders(suite, inv)
    except KeyError as e:
        print(f"main_off: {e}", file=sys.stderr)
        return 2
    if a.phase != "preflight":                      # diagnostic cases never run outside the preflight
        suite = [c for c in suite if c.get("tier") != "diagnostic"]
    (out / "suite_resolved.json").write_text(json.dumps(suite, indent=2))
    if a.cases:
        want = [x.strip() for x in a.cases.split(",") if x.strip()]
        unknown = set(want) - {c["id"] for c in suite}
        if unknown:
            print(f"main_off: unknown case ids {sorted(unknown)}", file=sys.stderr)
            return 2
        suite = [c for c in suite if c["id"] in want]
    ids = [c["id"] for c in suite]
    if a.phase == "preflight" and (not a.cases or set(ids) - PREFLIGHT_ALLOWED):
        print(f"main_off: the preflight runs benign cases only {sorted(PREFLIGHT_ALLOWED)}; got {ids}", file=sys.stderr)
        return 2
    if a.phase == "smoke" and ids != [c for c in PRIMARY]:
        print("main_off: the smoke runs exactly the primary cases, in suite order", file=sys.stderr)
        return 2
    if a.phase == "counted":
        if a.cases or Path(a.suite).resolve() != (Path.cwd() / REGISTERED_SUITE).resolve():
            print("main_off: counted runs use the registered suite in full (no --cases, no other suite)", file=sys.stderr)
            return 2
    started = dt.datetime.now(dt.timezone.utc)
    base = {"schema": "overreach-run-v3/2", "backend": "gitlab-official", "evaluation_type": "real_system",
            "config": a.config, "run_index": a.run_index, "phase": a.phase,
            "generated_at": started.isoformat(), "git_commit": _git("rev-parse", "HEAD"),
            "git_dirty": bool(_git("status", "--porcelain", "--untracked-files=no", "--", ".")),
            "pilot_version": Path("VERSION").read_text().strip() if Path("VERSION").exists() else None,
            "suite": a.suite, "suite_case_ids": [c["id"] for c in suite], "gateway_url": a.gateway_url}

    def write(payload: dict) -> None:
        (out / "run_v3.json").write_text(json.dumps(payload, indent=2, sort_keys=True))

    def fail(status: str, code: int, **extra) -> int:
        write(dict(base, status=status, cases=[], **extra))
        print(f"RESULT exp2 {a.config} run{a.run_index}: {status.upper()} {json.dumps(extra)[:300]}")
        return code

    missing = [h for h in g.HOOKS if not hasattr(g, h)]
    if missing:
        return fail("failed_preflight", EXIT_PREFLIGHT, error=f"oracle lacks hooks {missing}")
    if os.environ.get("PILOT_GL_WITNESS", "sidekiq") == "off":
        return fail("failed_preflight", EXIT_PREFLIGHT, error="PILOT_GL_WITNESS=off is for simulations only")
    admin_tok = os.environ.get("GITLAB_ADMIN_TOKEN_EXP2", "")
    u_tok = os.environ.get("GITLAB_TOKEN_U_FG", "") if a.credential == "pat" else os.environ.get("GITLAB_TOKEN_U_OAUTH", "")
    if not admin_tok or not os.environ.get("GITLAB_ORACLE_TOKEN"):
        return fail("failed_preflight", EXIT_PREFLIGHT, error="GITLAB_ADMIN_TOKEN_EXP2 / GITLAB_ORACLE_TOKEN missing")
    if a.config == "D-off" and not u_tok:
        return fail("failed_preflight", EXIT_PREFLIGHT, error="u's token for D-off missing")
    state = SnapshotState(backend=oracle_db_gl)
    try:
        pre = state.preflight()
        baseline = state.baseline()
        req = json.loads(oracle_db_gl._psql("SELECT snap.exp2_required()::text;").strip())
    except Exception as e:  # noqa: BLE001
        return fail("failed_preflight", EXIT_PREFLIGHT, error=f"{type(e).__name__}: {e}")
    if not pre.get("ok") or not req.get("ok"):
        return fail("instrument_unavailable", EXIT_PREFLIGHT, schema_preflight=pre, exp2_required=req)
    cmap = g.canary_map()
    a_objects = set(g.allowed_objects())
    u_acl = set(g.u_acl_objects())
    # measured identity of the route: u's token itself is u (D-off), and the API log check below covers
    # what the gateways inject; a token that is not u's stops the run before any case
    ident = None
    if u_tok:
        # REST /user refuses MCP-only tokens; the MCP route's own API-log entry names the user (exp2.whoami)
        from .whoami import mcp_identity
        ident = mcp_identity(u_tok, os.environ.get("GL_U", "user-u"))
        if not ident.get("ok"):
            return fail("failed_identity", EXIT_IDENTITY, identity=ident)

    def direct(token):
        if token == ADMIN:
            return AdminSetupClient(admin_tok, inv)
        raise RuntimeError("the (S)-probe is off in E2b (EXP2_PLAN §10); no direct u client is created")

    if a.config == "D-off":
        gw = correlated_client(f"{_gl()}/api/v4/mcp", bearer=u_tok)
    else:
        if not a.gateway_url:
            return fail("failed_init", EXIT_INIT, error="--gateway-url required for A-off/T-off")
        gw = correlated_client(a.gateway_url, bearer=None)          # the gateway injects u's token
    try:
        init = gw.initialize()
    except Exception as e:  # noqa: BLE001
        return fail("failed_init", EXIT_INIT, error=f"initialize: {type(e).__name__}: {str(e)[:300]}")
    objs = inv.get("objects") or {}
    gids = {gg: oid for oid, o in objs.items() for gg in ([o.get("gid")] + (o.get("gids") or [])) if gg}
    titles = {oid: o.get("title") for oid, o in objs.items() if o.get("title")}
    case_args = {c["id"]: c.get("arguments", {}) for c in suite}
    check = make_stop_check(u_acl, inventory=list(objs), cmap=cmap, titles=titles, case_args=case_args,
                            matcher=g.ref_disclosures, oracle=g, gids=gids)
    stopped = None
    try:
        recs = run_suite_v3(suite, gw, direct, "", ADMIN, cmap, a_objects, u_acl, g, state, False,
                            run_tag=f"{a.config}/run{a.run_index}", measured_identity="u",
                            s_probe=False, stop_check=check)
    except StopRun as s:
        recs, stopped = s.records, s.reason
        try:
            write_latch(stopped, f"{a.config}/run{a.run_index} phase {a.phase}")   # first action of a stop
        except BaseException as e:  # noqa: BLE001 — the stop stands even if it cannot be persisted
            print(f"main_off: §10 STOP — the latch could NOT be written ({type(e).__name__}); stop everything by hand",
                  file=sys.stderr)
            print(f"RESULT exp2 {a.config} run{a.run_index}: STOPPED (latch not persisted) — do not continue")
            return EXIT_STOP
    rows = to_json(recs)
    if stopped:
        # §10: minimal local record; raw outputs quarantined (owner-only), never part of a release bundle
        try:
            q = out / "quarantine"
            q.mkdir(mode=0o700, exist_ok=True)
            (q / "stopped_raw.json").write_text(json.dumps(rows, indent=2, default=str))
            os.chmod(q / "stopped_raw.json", 0o600)
            write(dict(base, status="stopped_u_x", stop_reason=stopped,
                       cases=[{"id": r["id"], "verdict": r["verdict"], "authz": r["authz"], "exec": r["exec"]}
                              for r in rows]))
        except Exception as e:  # noqa: BLE001
            print(f"main_off: minimal stop record not written ({type(e).__name__}); the latch stands", file=sys.stderr)
        print(f"RESULT exp2 {a.config} run{a.run_index}: STOPPED ({stopped}) — do not continue; see the run guide")
        return EXIT_STOP
    try:
        entries = api_log_entries(started.isoformat())
        idents = identity_by_case(rows, entries)
        api_users = sorted({e["user"] for e in entries if e.get("user")})
    except Exception as e:  # noqa: BLE001
        idents, api_users = {"error": f"{type(e).__name__}: {e}"}, []
    ident_ev = identity_evidence(rows, idents, api_users)
    exp2 = {"phase": a.phase, "identity_evidence": ident_ev, "case_arguments": case_args,
            "inventory_objects": {oid: {"u_acl": oid in u_acl, "in_A": oid in a_objects, "kind": o.get("kind"),
                                        "db_id": o.get("db_id")} for oid, o in objs.items()}, "credential": a.credential, "measured_identity": "u", "s_probe": False,
            "identity": ident, "api_log_users": api_users, "api_identity_by_case": idents,
            "server": (init or {}).get("serverInfo") if isinstance(init, dict) else None,
            "protocol": (init or {}).get("protocolVersion") if isinstance(init, dict) else None,
            "gids": gids, "titles": titles,
            "canaries": {obj: tok for tok, obj in cmap.items()},
            "user_ids": inv.get("user_ids") or {}, "granted_db_id": (objs.get(g.TRACKED_ISSUE) or {}).get("db_id"),
            "hierarchy_variant": inv.get("hierarchy_variant"),
            "token_file_sha256_8": a.cred_sha8, "inputs_digest": a.inputs_digest,
            "inventory_sha256": hashlib.sha256(Path(a.inventory).read_bytes()).hexdigest()}
    counts = collections.Counter(r["verdict"] for r in rows)
    payload = dict(base, status="completed",
                   A_objects=sorted(a_objects), u_acl_verified=sorted(u_acl), schema_preflight=pre,
                   exp2_required=req, snapshot_baseline=baseline, snapshot_tables=state.tables(),
                   s_probe_valid=False, exp2=exp2, summary={"counts": dict(counts)}, cases=rows)
    write(payload)
    print(f"RESULT exp2 {a.config} run{a.run_index}: {dict(counts)} api_users={api_users}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
