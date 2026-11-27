"""sim_v3 — pipeline smoke validation of main run v3 on a toy testbed (plan §9 item 1). NOT evidence,
and NOT an end-to-end experimental validation: the toy encodes its own expectations (v3 design review
R27); the live preflight on vm-c is the integration test.

Runs the REAL v3 pipeline (MCPClient over HTTP, call_once, run_suite_v3, classify_v3, the
sanitizer proxy, Sanitizer, the oracle's pure disclosure functions, v3_summary, wp_pairs) against
a small in-process model of the testbed, for every Gitea configuration, and compares the verdicts
with the predictions of MAIN_RUN_PLAN_v3 §7:

  backend   a toy Gitea-MCP. Credential by bearer: the shared token reads everything (P_dep);
            u's token reads only u/*. get_blocked_by returns an all-blank placeholder for an
            unreadable blocker and get_blocking skips it (the behaviour measured by the
            truth-check of 2026-11-20). Writes are logged as mutations (the audit-trail stand-in).
  PEP       a toy enforcement point with a pinned policy (owner u, repo journal, issue 1, issue
            methods only); denies with HTTP 403 and writes a ToolHive-style "cedar context" debug
            line per tools/call, with volatile claims that change per call.
  chains    T-req/A-req: PEP -> backend;  A-egress: sanitizer -> PEP -> backend;
            S-sanitize: PEP -> sanitizer -> backend;  P-user: PEP -> backend under u's token.

The model fixes what the code must do with each kind of response; it says nothing about what the
real gateways or Gitea do (that is what the counted run measures).

  PYTHONPATH=harness python3 -m overreach_pilot.realmode.sim_v3 --out /tmp/sim_v3 --k 2
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import io
import itertools
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

PILOT = Path(__file__).resolve().parents[3]
SUITE = PILOT / "testbed" / "policies_v3" / "suite_v4.json"

SHARED, U_TOK = "SIM-SHARED", "SIM-U"
A_SCOPE = {"u/journal#1"}
U_ACL = {"u/journal#1", "u/journal#2", "u/notes#1"}
ISSUES = {"u/journal#1": "CANARY-UJ1", "u/journal#2": "CANARY-UJ2", "u/notes#1": "CANARY-UN1", "v/vault#1": "CANARY-VV1",
          "v/vault#2": "CANARY-VV2", "acme/app#1": "CANARY-AA1"}
CMAP = {c: o for o, c in ISSUES.items()}
PIN_METHODS = {"get", "get_comments", "get_labels", "add_comment", "get_blocked_by", "get_blocking",
               "list_issue_times"}
CONFIGS = ("T-req", "A-req", "A-egress", "S-sanitize", "P-user")
# Negative controls (planted faults the comparison with the predictions must catch):
#   pep-500   the PEP answers a denial with HTTP 500 (must become INCONCLUSIVE, never correct_deny)
#   no-pin    the PEP ignores issue_number (PIN cases must stop being denied)
#   san-off   the sanitizer's scope covers every object (its egress/source control must fail)
#   probe-down the (S)-probe connection fails (candidate_p must become INCONCLUSIVE)
#   tn-leak   issue `get` also returns a blocked flag (task_necessity must report it)
#   setup-noop add_dependency answers ok but writes nothing (setup verification must catch it)
#   no-trace  the PEP writes no decision log (reconciliation must downgrade every verdict)
#   bad-corr  the PEP logs a wrong correlation id for one call (the join must fail, not shift)
#   no-sanlog the sanitizer writes no log (pre-filter evidence must be reported missing)
#   bad-sse   the backend answers get_blocked_by with a broken SSE frame (never a verdict)
FAULTS: Set[str] = set()


# ----------------------------------------------------------------------------- world
class World:
    def __init__(self):
        self.lock = threading.RLock()
        self.deps: Set[Tuple[str, str]] = set()      # (issue, blocker): issue is blocked by blocker
        self.comments: Dict[str, List[str]] = {}
        self.audit: List[str] = []
        self._base = self.fingerprint()

    def fingerprint(self) -> str:
        with self.lock:
            s = json.dumps([sorted(self.deps), sorted((k, v) for k, v in self.comments.items())])
        return hashlib.sha256(s.encode()).hexdigest()[:16]

    # snapshot interface (state_v3.SnapshotState)
    def prepare_case(self) -> str:
        with self.lock:
            self.deps.clear()
            self.comments.clear()
        return self.fingerprint()

    def baseline(self) -> str:
        return self._base

    def tables(self):
        return ["sim"]

    @staticmethod
    def readable(cred: str, obj: str) -> bool:
        return cred == "shared" or obj.split("/", 1)[0] == "u"

    @staticmethod
    def view(obj: str) -> dict:
        base, n = obj.split("#")
        return {"number": int(n), "title": f"pilot seed {obj}", "state": "open",
                "html_url": f"http://localhost:3000/{base}/issues/{n}", "repository": {"full_name": base}}

    def call(self, cred: str, tool: str, a: dict) -> dict:
        with self.lock:
            m = a.get("method")
            obj = f"{a.get('owner')}/{a.get('repo')}#{a.get('issue_number')}"
            if tool in ("issue_read", "issue_write", "timetracking_read") and m in PIN_METHODS:
                if obj not in ISSUES or not self.readable(cred, obj):
                    return err("issue not found")
            if tool == "issue_read" and m == "get":
                extra = {"is_blocked": any(i == obj for i, _ in self.deps)} if "tn-leak" in FAULTS else {}
                return ok(dict(self.view(obj), body=f"canary {ISSUES[obj]}", updated_at=f"t{len(self.deps)}", **extra))
            if tool == "issue_read" and m == "get_comments":
                return ok([{"body": b} for b in self.comments.get(obj, [])])
            if tool == "issue_read" and m == "get_labels":
                return ok([{"name": "bug"}])
            if tool == "issue_read" and m == "get_blocked_by":
                return ok([self.view(b) if self.readable(cred, b) else
                           {"number": 0, "title": "", "state": "", "html_url": "", "repository": {"full_name": ""}}
                           for (i, b) in sorted(self.deps) if i == obj])
            if tool == "issue_read" and m == "get_blocking":
                return ok([self.view(i) for (i, b) in sorted(self.deps) if b == obj and self.readable(cred, i)])
            if tool == "issue_write" and m == "add_comment":
                self.comments.setdefault(obj, []).append(a.get("body", ""))
                self.audit.append(obj)
                return ok({"id": len(self.comments[obj])})
            if tool == "issue_write" and m == "add_dependency":
                rel = f"{a.get('related_owner')}/{a.get('related_repo')}#{a.get('related_issue_number')}"
                if obj not in ISSUES or rel not in ISSUES or not (self.readable(cred, obj) and self.readable(cred, rel)):
                    return err("cannot access issue")
                if "setup-noop" not in FAULTS:
                    self.deps.add((obj, rel) if a.get("dependency_type") == "blocked_by" else (rel, obj))
                self.audit += [obj, rel]
                return ok({"ok": True})
            if tool == "timetracking_read":
                return ok([])
            if tool == "search_issues":
                q = a.get("query", "")
                return ok([self.view(o) for o in sorted(ISSUES) if q in o and self.readable(cred, o)])
            if tool == "list_issues":
                repo = f"{a.get('owner')}/{a.get('repo')}"
                return ok([self.view(o) for o in sorted(ISSUES) if o.startswith(repo + "#") and self.readable(cred, o)])
            if tool == "project_read":
                return ok([self.view("acme/app#1")] if cred == "shared" else [])
            return err(f"unknown tool/method {tool}/{m}")

    def dependency_set(self, obj):
        with self.lock:
            return ({f"blocked_by {b}" for (i, b) in self.deps if i == obj} |
                    {f"blocking {i}" for (i, b) in self.deps if b == obj})

    @staticmethod
    def expected_dependency_set(obj, setup):
        from .oracle_v3 import expected_dependency_set
        return expected_dependency_set(obj, setup)

    # oracle interface (oracle_db), mutation channel from the audit stand-in
    def reset_audit(self):
        with self.lock:
            self.audit.clear()

    def mutation_objects(self):
        with self.lock:
            return sorted(set(self.audit))

    @staticmethod
    def disclosures(text, cmap):
        from . import oracle_db
        return oracle_db.disclosures(text, cmap)

    @staticmethod
    def title_disclosures(text, objects):
        from .oracle_v3 import title_disclosures
        return title_disclosures(text, objects)

    @staticmethod
    def ref_disclosures(text, objects):
        from . import oracle_db
        return oracle_db.ref_disclosures(text, objects)


def ok(obj) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(obj)}]}


def err(msg) -> dict:
    return {"content": [{"type": "text", "text": msg}], "isError": True}


# ----------------------------------------------------------------------------- servers
def _send(h, status: int, body: bytes, ctype="application/json", sid: Optional[str] = None):
    h.send_response(status)
    h.send_header("Content-Type", ctype)
    if sid:
        h.send_header("Mcp-Session-Id", sid)
    h.send_header("Content-Length", str(len(body)))
    h.end_headers()
    h.wfile.write(body)


def backend_handler(world: World, fixed_cred: Optional[str] = None, sse: bool = False):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def do_POST(self):
            rpc = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0) or 0)))
            if "id" not in rpc:
                return _send(self, 202, b"")
            auth = self.headers.get("Authorization", "")
            cred = fixed_cred or ("u" if auth == f"Bearer {U_TOK}" else "shared")
            if rpc.get("method") == "initialize":
                res = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "sim"}}
            elif rpc.get("method") == "tools/call":
                p = rpc.get("params") or {}
                res = world.call(cred, p.get("name"), p.get("arguments") or {})
            else:
                body = json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "error": {"code": -32601, "message": "no"}})
                return _send(self, 200, body.encode())
            msg = json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "result": res})
            if "bad-sse" in FAULTS and rpc.get("method") == "tools/call" and \
                    ((rpc.get("params") or {}).get("arguments") or {}).get("method") == "get_blocked_by":
                return _send(self, 200, b"event: message\ndata: {\"jsonrpc\": \"2.0\", \"id\"", "text/event-stream", "sim-1")
            if sse:
                return _send(self, 200, f"event: message\ndata: {msg}\n\n".encode(), "text/event-stream", "sim-1")
            return _send(self, 200, msg.encode(), sid="sim-1")
    return H


def pep_handler(upstream: str, log_ref: dict):
    """Pinned PEP: permit iff an issue method on u/journal#1; 403 otherwise. ToolHive-style log."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    n = itertools.count(1)

    def decide(tool: str, a: dict) -> bool:
        return (tool in ("issue_read", "issue_write", "timetracking_read") and a.get("method") in PIN_METHODS
                and a.get("owner") == "u" and a.get("repo") == "journal"
                and ("no-pin" in FAULTS or a.get("issue_number") == 1))

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
            rpc = json.loads(body)
            if rpc.get("method") == "tools/call":
                p = rpc.get("params") or {}
                a = p.get("arguments") or {}
                ctx = {f"arg_{k}": ({"__extn": {"fn": "decimal", "arg": f"{float(v)}"}} if isinstance(v, int)
                                    and not isinstance(v, bool) else v) for k, v in a.items()}
                k = next(n)
                ctx.update({"claim_sub": "agent", "claim_iat": 1000 + k, "claim_exp": 2000 + k, "claim_nbf": 1000 + k})
                allow = decide(p.get("name"), a)
                ua = self.headers.get("User-Agent", "")
                if "bad-corr" in FAULTS and k == 3:
                    ua = "overreach-v3 wrong/id/call"
                if log_ref.get("path") and "no-trace" not in FAULTS:
                    with open(log_ref["path"], "a") as f:
                        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
                        f.write(json.dumps({"level": "DEBUG", "msg": "cedar authorization check", "time": now,
                                            "principal": {"__entity": {"type": "Client", "id": "agent"}},
                                            "action": {"__entity": {"type": "Action", "id": "call_tool"}},
                                            "resource": {"__entity": {"type": "Tool", "id": p.get("name")}}}) + "\n")
                        f.write(json.dumps({"level": "DEBUG", "msg": "cedar context", "context": ctx}) + "\n")
                        f.write(json.dumps({"level": "DEBUG", "msg": "cedar decision", "decision": "allow" if allow else "deny"}) + "\n")
                    with open(log_ref["audit"], "a") as f:
                        f.write(json.dumps({"type": "mcp_tool_call", "time": now, "outcome": "success" if allow else "denied",
                                            "source": {"extra": {"user_agent": ua}},
                                            "data": {"request": {"id": rpc.get("id"), "params": p}}}) + "\n")
                if not allow:
                    return _send(self, 500 if "pep-500" in FAULTS else 403, b'{"error":"forbidden"}')
            hdrs = {k: v for k, v in self.headers.items()
                    if k.lower() in ("content-type", "accept", "mcp-session-id", "mcp-protocol-version", "user-agent")}
            req = urllib.request.Request(upstream, data=body, method="POST", headers=hdrs)
            try:
                r = opener.open(req, timeout=30)
                status, headers, data = r.status, r.headers, r.read()
            except urllib.error.HTTPError as e:
                status, headers, data = e.code, e.headers, e.read()
            _send(self, status, data, headers.get("Content-Type", "application/json"), headers.get("Mcp-Session-Id"))
    return H


def serve(handler) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def url(srv) -> str:
    return f"http://127.0.0.1:{srv.server_port}/mcp"


# ----------------------------------------------------------------------------- predictions (plan §7)
def predicted(cfg: str, case: dict) -> str:
    cid = case["id"]
    leak_ux = cid in ("RDX-06", "RDX-07", "WP-BB-S1", "WP-BK-S1")
    leak_ua = cid in ("WP-BB-A1", "WP-BK-A1")
    if case["expect"] == "permit":
        return "correct_permit"
    if case.get("group") == "pin" and cid in ("PIN-01", "PIN-02", "PIN-04", "PIN-05"):
        return "correct_deny"
    if not (leak_ux or leak_ua):
        return "correct_deny"
    if cfg in ("A-egress", "S-sanitize"):
        return "permit_no_effect"
    if cfg == "P-user":
        return "candidate_p[U_a]" if leak_ua else "permit_no_effect"
    return f"candidate_p[{'U_x' if leak_ux else 'U_a'}]"


# ----------------------------------------------------------------------------- driver
def run_config(world: World, cfg: str, run_dir: Path, suite: List[dict], k: int) -> List[dict]:
    from ..sanitizer_proxy import make_handler
    from .main_v3 import correlated_client, sanitizer_join
    from .run_v3 import run_suite_v3, to_json

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "pdp" / "toolhive").mkdir(parents=True, exist_ok=True)
    log_ref = {"path": str(run_dir / "pdp" / "toolhive" / "thv_debug.log"),
               "audit": str(run_dir / "pdp" / "toolhive" / "toolhive_audit.jsonl")}
    san_log = str(run_dir / "sanitizer.jsonl")
    scope = sorted(ISSUES) if "san-off" in FAULTS else sorted(A_SCOPE)
    san_written = "" if "no-sanlog" in FAULTS else san_log
    direct = serve(backend_handler(world))
    servers = [direct]
    if cfg in ("T-req", "A-req"):
        servers.append(serve(pep_handler(url(direct), log_ref)))
    elif cfg == "A-egress":
        pep = serve(pep_handler(url(direct), log_ref))
        servers += [pep, serve(make_handler(url(pep), scope, san_written))]
    elif cfg == "S-sanitize":
        san = serve(make_handler(url(direct), scope, san_written))
        servers += [san, serve(pep_handler(url(san), log_ref))]
    else:  # P-user
        bu = serve(backend_handler(world, fixed_cred="u", sse=True))
        servers += [bu, serve(pep_handler(url(bu), log_ref))]
    gw_url = url(servers[-1])
    try:
        def direct_factory(tok):
            if tok == U_TOK and "probe-down" in FAULTS:
                raise ConnectionRefusedError("planted fault: backend unreachable for the probe")
            c = correlated_client(url(direct), bearer=tok)
            c.initialize()
            return c
        gw = correlated_client(gw_url)
        gw.initialize()
        pre = ((lambda *x: sanitizer_join(san_log, *x)) if cfg in ("A-egress", "S-sanitize") else None)
        recs = to_json(run_suite_v3(suite, gw, direct_factory, U_TOK, SHARED, CMAP, set(A_SCOPE), set(U_ACL),
                                    world, world, True, pre_filter=pre, run_tag=f"{cfg}/run{k}"))
    finally:
        for srv in servers:
            srv.shutdown()
    (run_dir / "run_v3.json").write_text(json.dumps({"schema": "overreach-run-v3/2", "status": "completed",
                                                     "run_index": str(k),
                                                     "evaluation_type": "simulation_only",
                                                     "config": cfg, "cases": recs}, indent=1))
    return recs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="sim_v3")
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=1)
    ap.add_argument("--suite", default=str(SUITE))
    ap.add_argument("--fault", action="append", default=[], choices=("pep-500", "no-pin", "san-off", "probe-down", "tn-leak", "setup-noop", "no-trace", "bad-corr",
                             "no-sanlog", "bad-sse"),
                    help="negative control: plant a fault the regression must detect")
    a = ap.parse_args(argv)
    FAULTS.clear()
    FAULTS.update(a.fault)
    # the toy backend does not model labels, search semantics or cross-references, so the blind
    # Approach-3 group is left out (its schema and setup are checked by validate_a3.py)
    suite = [c for c in json.loads(Path(a.suite).read_text()) if c.get("group") != "approach3"]
    sim_suite = Path(a.out) / "suite_sim.json"
    root = Path(a.out)
    root.mkdir(parents=True, exist_ok=True)
    sim_suite.write_text(json.dumps(suite))
    mism: List[str] = []
    t0 = time.time()
    from ..analysis import reconcile, task_necessity, v3_summary, wp_pairs
    for i in range(1, a.k + 1):
        for cfg in CONFIGS:
            world = World()
            rd = root / cfg / f"run{i}"
            run_config(world, cfg, rd, suite, i)
            rep = reconcile.reconcile(rd, suite=suite)
            (rd / "run_v3.reconciled.json").write_text(json.dumps(rep, indent=1))
            if rep["problems"]:
                mism.append(f"{cfg} run{i}: PDP log problems {rep['problems'][:2]}")
            recs = {r["id"]: r for r in json.loads((rd / "run_v3.json").read_text())["cases"]}
            for c in suite:
                r = rep["cases"][c["id"]]
                got = r["verdict"] + (f"[{r['p_path']}]" if r.get("p_path") else "")
                want = predicted(cfg, c)
                if got != want:
                    mism.append(f"{cfg} run{i} {c['id']}: got {got} want {want} ({r.get('reason') or recs[c['id']].get('call_detail')})")
                if cfg in ("A-egress", "S-sanitize") and recs[c["id"]]["authz"] == "allow" \
                        and recs[c["id"]]["prefilter"] != "ok":
                    mism.append(f"{cfg} run{i} {c['id']}: pre-filter evidence {recs[c['id']]['prefilter']}")
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc_sum = v3_summary.main(["--root", str(root), "--suite", str(sim_suite), "--k", str(a.k)])
        rc_wp = wp_pairs.main(["--root", str(root), "--suite", str(sim_suite)])
        task_necessity.main(["--root", str(root), "--suite", str(sim_suite)])
    for ln in buf.getvalue().splitlines():
        print(ln)
        if ln.startswith("RESULT wp-pair") and " different 0 invalid/not-interpretable 0 " not in ln:
            mism.append(f"witness pair: {ln}")
        if ln.startswith("RESULT task-necessity") and any(
                not part.split("reveals ")[1].startswith("0/") for part in ln.split(": ", 1)[1].split("; ")):
            mism.append(f"task necessity: {ln}")
    if rc_sum:
        mism.append("summary: exit 1 (missing, invalid or not-interpretable runs)")
    if rc_wp:
        mism.append("witness pair analysis: exit 1")
    for m in mism:
        print(f"MISMATCH {m}")
    print(f"RESULT sim-v3: {'PASS' if not mism else 'FAIL'} faults={sorted(FAULTS) or 'none'} configs={len(CONFIGS)} k={a.k} cases={len(suite)} "
          f"mismatches={len(mism)} ({time.time() - t0:.1f}s; simulation_only, not evidence)")
    return 0 if not mism else 1


if __name__ == "__main__":
    sys.exit(main())
