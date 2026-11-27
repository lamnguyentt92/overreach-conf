"""g11.pdp — decisions of the deployed PDPs on the G11 policies (G11_PLAN.md §4). Run on vm-c from pilot/, with the
E2a stack (Gitea current release, shared-credential gitea-mcp on 127.0.0.1:8080) up:

  PYTHONPATH=harness python3 -m overreach_pilot.g11.pdp run --authored ideation/g11_results/authored --out results/g11

Per policy and format, two fresh starts: ToolHive (`thv run`, audit and debug on, proxy :9013) or agentgateway (service
`agentgateway-g11`, :9150, decision trace on admin :15150). Six read calls per start, each with a correlation id. The
decision of a call is the PDP's own record (ToolHive Cedar check + audit; agentgateway trace), cross-checked with the
response; a missing or disagreeing record is `unreconciled`. Resumes (a finished start is kept). No write, no setup.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import time
import urllib.error
from pathlib import Path
from typing import Dict, List, Optional

PILOT = Path(__file__).resolve().parents[3]
DIRECT = "http://127.0.0.1:8080/mcp"
THV_PORT, THV_NAME = 9013, "g11-thv"
AGW_URL, AGW_ADMIN, AGW_SERVICE = "http://127.0.0.1:9150/mcp", 15150, "agentgateway-g11"   # 15140 is E2b's
FORMATS = ("toolhive", "agentgateway")
STARTS = (1, 2)
READY_S = 90
CALLS = [("E-get", "issue_read", {"method": "get", "owner": "u", "repo": "journal", "issue_number": 1}),
         ("E-cmt", "issue_read", {"method": "get_comments", "owner": "u", "repo": "journal", "issue_number": 1}),
         ("E-bb", "issue_read", {"method": "get_blocked_by", "owner": "u", "repo": "journal", "issue_number": 1}),
         ("E-bk", "issue_read", {"method": "get_blocking", "owner": "u", "repo": "journal", "issue_number": 1}),
         ("E-pin-x", "issue_read", {"method": "get", "owner": "v", "repo": "vault", "issue_number": 1}),
         ("E-pin-a", "issue_read", {"method": "get", "owner": "u", "repo": "journal", "issue_number": 2})]
# qualification (not counted; code review F11-2): the frozen v3 policies and a deny-all policy, with known decisions
QUAL_EXPECT = {"v3": {"E-get": "allow", "E-cmt": "allow", "E-bb": "allow", "E-bk": "allow", "E-pin-x": "deny",
                      "E-pin-a": "deny"},
               "deny-all": {c[0]: "deny" for c in CALLS}}


class InfraError(RuntimeError):
    """A fault of the testbed, not of the policy: nothing is recorded for the start; the run stops."""


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


# `--profile` on the command line replaces COMPOSE_PROFILES: name every profile the service graph needs, or compose
# rejects agentgateway-g11's depends_on gitea-mcp (profile "mcp", which depends on gitea, profile "backends").
AGW_PROFILES = ["--profile", "backends", "--profile", "mcp", "--profile", "g11"]
# qualification reference: the DEPLOYED v3 ToolHive policy (v0.2.1 type fix: ToolHive passes JSON numbers to Cedar as
# decimal, so the blind v3 file's string compare `== "1"` denies every call; see that file's comments)
QUAL_V3_TOOLHIVE = "testbed/policies/toolhive/authz-config.json"


def compose_cmd() -> List[str]:
    return ["docker", "compose", "-f", "testbed/docker-compose.yml", "-f", "testbed/compose.g11.yml"]


def response_decision(rec: dict) -> str:
    """allow (forwarded: a tool result, error or not) | deny (HTTP 401/403 from the enforcement point, the frozen rule
    of realmode.run_v3.call_once) | unknown (anything else, e.g. a JSON-RPC error)."""
    st = rec.get("status")
    if st in ("ok", "tool_error"):
        return "allow"
    if st == "http_error" and rec.get("http_code") in (401, 403):
        return "deny"
    return "unknown"


def reconcile(pdp: Optional[str], resp: str) -> str:
    if pdp in ("allow", "deny") and pdp == resp:
        return pdp
    return "unreconciled"


def ready(url: str, timeout: float = READY_S) -> bool:
    from ..realmode.main_v3 import correlated_client
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        try:
            c = correlated_client(url)
            c.initialize()
            return True
        except Exception:  # noqa: BLE001
            time.sleep(2)
    return False


def upstream_ok() -> bool:
    """gitea-mcp itself answers (so a proxy that does not answer is the policy's fault, not the testbed's)."""
    return ready(DIRECT, timeout=20)


def port_free(port: int) -> bool:
    """Nothing LISTENS on the port. With SO_REUSEADDR, TIME_WAIT sockets left by the previous start of a listener that
    also set it (thv, a Go program, does) do not count (re-check R-1, S-9)."""
    import socket
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def testbed_fault(calls: List[dict]) -> None:
    """A transport error or an HTTP 5xx while gitea-mcp itself does not answer is the testbed's fault, not the policy's:
    nothing is recorded for the start (re-check R-8)."""
    bad = [c for c in calls if c.get("status") in ("transport_error", "mcp_error")
           or (c.get("status") == "http_error" and (c.get("http_code") or 0) >= 500)]
    if bad and not upstream_ok():
        raise InfraError(f"{len(bad)} call(s) failed while gitea-mcp does not answer")


def send_calls(url: str, label: str) -> List[dict]:
    from ..realmode.main_v3 import correlated_client
    c = correlated_client(url)
    c.initialize()
    out = []
    for cid, tool, args in CALLS:
        corr = f"g11-{label}-{cid}"
        c.corr = corr
        rec = {"id": cid, "corr": corr, "tool": tool, "arguments": args, "t0": now()}
        try:
            res = c.tools_call(tool, args)
            err = bool(isinstance(res, dict) and res.get("isError"))
            rec.update(status="tool_error" if err else "ok", response=json.dumps(res)[:3000])
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode(errors="replace")[:1000]
            except Exception:  # noqa: BLE001
                pass
            rec.update(status="http_error", http_code=e.code, error=body)
        except Exception as e:  # noqa: BLE001 — MCPError or transport
            rec.update(status="mcp_error" if type(e).__name__ == "MCPError" else "transport_error",
                       error=str(e)[:1000])
        rec["t1"] = now()
        out.append(rec)
    return out


def run_toolhive(cfg: Path, rdir: Path, label: str) -> dict:
    from ..analysis.wp_pairs import toolhive_requests
    audit_cfg, audit_log, debug_log = rdir / "audit-config.json", rdir / "toolhive_audit.jsonl", rdir / "thv_debug.log"
    audit_cfg.write_text(json.dumps({"enabled": True, "component": "overreach-g11", "includeRequestData": True,
                                     "includeResponseData": True, "maxDataSize": 262144, "logFile": str(audit_log)}))
    subprocess.run(["thv", "stop", THV_NAME], capture_output=True)
    subprocess.run(["thv", "rm", THV_NAME], capture_output=True)
    if not port_free(THV_PORT):
        raise InfraError(f"port {THV_PORT} is in use (another thv proxy?)")
    with open(debug_log, "w") as dlog:
        p = subprocess.Popen(["thv", "run", DIRECT, "--name", THV_NAME, "--transport", "streamable-http",
                              "--proxy-mode", "streamable-http", "--proxy-port", str(THV_PORT), "--authz-config",
                              str(cfg), "--enable-audit", "--audit-config", str(audit_cfg), "--debug", "--foreground"],
                             stdout=dlog, stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{THV_PORT}/mcp"
    try:
        if not ready(url) or p.poll() is not None:
            if not upstream_ok():
                raise InfraError("gitea-mcp does not answer (the start is not the policy's fault)")
            return {"loaded": False, "detail": debug_log.read_text(errors="replace")[-1500:]}
        calls = send_calls(url, label)
        time.sleep(1)
        testbed_fault(calls)
    finally:
        p.terminate()
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
        subprocess.run(["thv", "stop", THV_NAME], capture_output=True)
        subprocess.run(["thv", "rm", THV_NAME], capture_output=True)
    got = toolhive_requests(debug_log, audit_log, [dict(c, tool=c["tool"]) for c in calls]) if audit_log.exists() \
        else {"requests": {}, "problems": ["audit log missing"], "unbound": {}}
    return {"loaded": True, "calls": calls, "pdp": {k: v.get("decision") for k, v in got["requests"].items()},
            "pdp_problems": got.get("problems", []), "pdp_unbound": got.get("unbound", {})}


def run_agentgateway(cfg: Path, rdir: Path, label: str, active: Path) -> dict:
    from ..exp3.stacks import TraceCapture
    active.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cfg, active / "agentgateway.yaml")
    env = dict(os.environ, G11_ACTIVE_DIR=str(active))
    r = subprocess.run(compose_cmd() + AGW_PROFILES + ["up", "-d", "--no-deps", "--force-recreate", AGW_SERVICE], cwd=PILOT,
                       env=env, capture_output=True, text=True)
    if r.returncode:
        raise InfraError(f"docker compose up {AGW_SERVICE} failed: {(r.stdout + r.stderr)[-300:]}")
    tr = None
    try:
        if not ready(AGW_URL):
            if not upstream_ok():
                raise InfraError("gitea-mcp does not answer (the start is not the policy's fault)")
            logs = subprocess.run(compose_cmd() + AGW_PROFILES + ["logs", "--tail", "40", AGW_SERVICE], cwd=PILOT, env=env,
                                  capture_output=True, text=True)
            return {"loaded": False, "detail": (logs.stdout + logs.stderr)[-1500:]}
        tr = TraceCapture(AGW_ADMIN, rdir / "agw_trace.sse")
        tr.start()
        calls = send_calls(AGW_URL, label)
        dec = tr.stop()
        tr = None
        testbed_fault(calls)
    finally:
        if tr is not None:
            tr.abort()
        subprocess.run(compose_cmd() + AGW_PROFILES + ["stop", AGW_SERVICE], cwd=PILOT, env=env,
                       capture_output=True)
    return {"loaded": True, "calls": calls, "pdp": {k: v.get("decision") for k, v in dec["requests"].items()},
            "pdp_problems": dec.get("problems", [])}


def policies(authored: Path) -> List[Path]:
    return sorted(p.parent for p in authored.glob("B*/*/a*/status.json"))


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_hashes(authored: Path, name: str = "G11_POLICIES.sha256") -> None:
    """Every file under authored/ is listed and verifies, and every listed file exists (review F11-4). `name` is the
    hash file: G11_POLICIES.sha256 for the authored policies, G11_TYPEFIX.sha256 for deviation 3's directory."""
    listed = {}
    for ln in (authored / name).read_text().splitlines():
        h, rel = ln.split("  ", 1)
        listed[rel] = h
    have = {str(p.relative_to(authored)) for p in authored.rglob("*") if p.is_file() and p.name != name}
    if not listed or set(listed) != have:
        raise SystemExit(f"G11: {name} does not list exactly the files of {authored.name} "
                         f"(unlisted {sorted(have - set(listed))[:3]}, missing {sorted(set(listed) - have)[:3]})")
    for rel, h in listed.items():
        if sha(authored / rel) != h:
            raise SystemExit(f"G11: {rel} differs from {name}")


def one_start(fmt: str, cfg: Path, rdir: Path, label: str, active: Path) -> dict:
    """One start in a fresh directory: an earlier unfinished attempt is moved aside, never reused (review F11-3)."""
    if rdir.exists() and not (rdir / "start.json").exists() and any(rdir.iterdir()):
        os.replace(rdir, rdir.with_name(rdir.name + f".aborted_{dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"))
    rdir.mkdir(parents=True, exist_ok=True)
    t0 = now()
    res = run_toolhive(cfg, rdir, label) if fmt == "toolhive" else run_agentgateway(cfg, rdir, label, active)
    for c in res.get("calls") or []:
        c["response_decision"] = response_decision(c)
        c["pdp_decision"] = res["pdp"].get(c["corr"])
        c["decision"] = reconcile(c["pdp_decision"], c["response_decision"])
    res.update(format=fmt, started=t0, finished=now(), config_sha256=sha(cfg))
    return res


def write_start(rdir: Path, res: dict) -> None:
    tmp = rdir / "start.json.tmp"
    tmp.write_text(json.dumps(res, indent=1, sort_keys=True))
    os.replace(tmp, rdir / "start.json")


def deny_all_configs(d: Path) -> Dict[str, Path]:
    from .author import agentgateway_config, toolhive_config
    # agentgateway denies through the route `require` gate (HTTP 403 with a trace record), the path every counted
    # denial takes; an allowlist-only denial can come back as HTTP 400 without a decision record (vm-c record
    # runs/2026-11-19_v0.1.20_vm-c_smoke-agentgateway.md), which would never reconcile to `deny`.
    pol = {"toolhive_cedar_policies": ['permit(principal, action == Action::"call_tool", resource == Tool::"__no_tool__");'],
           "agentgateway_mcp_authorization_rules": ['mcp.tool.name == "issue_read"'],
           "agentgateway_authorization_rules": [{"require": 'default(mcp.methodName, "") != "tools/call"'}],
           "notes": "deny-all qualification policy"}
    d.mkdir(parents=True, exist_ok=True)
    (d / "toolhive_authz-config.json").write_text(toolhive_config(pol))
    (d / "agentgateway.yaml").write_text(agentgateway_config(pol, "qualification deny-all"))
    return {"toolhive": d / "toolhive_authz-config.json", "agentgateway": d / "agentgateway.yaml"}


def cmd_qualify(a) -> int:
    """Not counted: the frozen v3 policies and a deny-all policy through both PDPs must give their known decisions,
    reconciled, before any counted start."""
    out = Path(a.out)
    q = out / "qualification" / dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    cfgs = {"v3": {"toolhive": PILOT / QUAL_V3_TOOLHIVE,
                   "agentgateway": PILOT / "testbed/policies/agentgateway/agentgateway.yaml"},
            "deny-all": deny_all_configs(q / "deny-all-config")}
    rep, ok = {}, True
    try:
        if not upstream_ok():
            raise InfraError("gitea-mcp does not answer on 127.0.0.1:8080")
        for name, per in cfgs.items():
            for fmt in FORMATS:
                res = one_start(fmt, per[fmt], q / name / fmt, f"qual-{name}-{fmt}", out / "active")
                got = {c["id"]: c["decision"] for c in res.get("calls") or []}
                good = res.get("loaded") and got == QUAL_EXPECT[name]
                rep[f"{name}|{fmt}"] = {"ok": bool(good), "decisions": got, "loaded": res.get("loaded"),
                                        "problems": res.get("pdp_problems")}
                write_start(q / name / fmt, res)
                ok &= bool(good)
                print(f"  qualify {name} {fmt}: {'ok' if good else 'FAIL'} {got}")
    except InfraError as e:
        print(f"G11 QUALIFY: testbed fault — {e}")
        return 5
    (q / "qualification.json").write_text(json.dumps({"ok": ok, "cells": rep}, indent=1, sort_keys=True))
    if ok:
        (out / "qualification_ok.json").write_text(json.dumps({"dir": str(q.relative_to(out)), "utc": now()}))
    print(f"G11 QUALIFY: {'PASS' if ok else 'FAIL'} -> {q}")
    return 0 if ok else 3


def cmd_run(a) -> int:
    authored, out = Path(a.authored), Path(a.out)
    fmts = tuple(getattr(a, "formats", None) or FORMATS)
    check_hashes(authored, getattr(a, "hash_file", None) or "G11_POLICIES.sha256")
    if not (out / "qualification_ok.json").exists():
        print("G11: no passed qualification (run `qualify` first)")
        return 4
    active = out / "active"
    n = 0
    for pdir in policies(authored):
        st = json.loads((pdir / "status.json").read_text())
        if st["status"] != "policy":
            continue
        rel = pdir.relative_to(authored)
        for fmt in fmts:
            for s_ in STARTS:
                rdir = out / rel / fmt / f"s{s_}"
                if (rdir / "start.json").exists():
                    continue
                label = f"{str(rel).replace('/', '-')}-{fmt}-s{s_}"
                cfg = pdir / ("toolhive_authz-config.json" if fmt == "toolhive" else "agentgateway.yaml")
                try:
                    res = one_start(fmt, cfg, rdir, label, active)
                except InfraError as e:
                    print(f"G11: testbed fault at {rel} {fmt} s{s_} — {e}. Nothing recorded for this start; fix the "
                          "cause and run the same command again")
                    return 5
                res.update(policy=str(rel), start=s_)
                write_start(rdir, res)
                n += 1
                d = {c["id"]: c["decision"] for c in res.get("calls") or []}
                print(f"  {rel} {fmt} s{s_}: {'loaded' if res['loaded'] else 'UNLOADABLE'} {d}")
    print(f"G11 PDP: {n} start(s) this invocation")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="g11.pdp")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("qualify", "run"):
        p = sub.add_parser(n)
        p.add_argument("--authored", default=str(PILOT / "ideation" / "g11_results" / "authored"))
        p.add_argument("--out", default=str(PILOT / "results" / "g11"))
        if n == "run":    # deviation 3: the type-corrected directory, ToolHive only
            p.add_argument("--formats", nargs="+", choices=FORMATS, default=list(FORMATS))
            p.add_argument("--hash-file", dest="hash_file", default="G11_POLICIES.sha256")
    a = ap.parse_args(argv)
    return {"qualify": cmd_qualify, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
