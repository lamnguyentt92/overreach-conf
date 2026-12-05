"""E8 write decisions, live check (plan: LIVE_WRITE_PLAN.md). Run from pilot/ with a Docker daemon, `thv` v0.66.0 on
PATH, the pinned agentgateway image present, and stub_mcp.py serving on 0.0.0.0:8080:

  python3 ideation/g11_results/live_write/run_live_write.py qualify
  python3 ideation/g11_results/live_write/run_live_write.py run [--limit-s N]     (resumes; a finished start is kept)
  python3 ideation/g11_results/live_write/run_live_write.py summary

Reuses the frozen G11 runner (harness/overreach_pilot/g11/pdp.py) unchanged: its six reads, its client, its ToolHive
start, its response and reconcile rules. Only the agentgateway start differs (docker run instead of the vm-c compose
stack; the policy file is mounted unchanged). Stdlib only.
"""
import csv
import json
import os
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
PILOT = HERE.parents[2]
R = HERE.parent
sys.path.insert(0, str(PILOT / "harness"))
from overreach_pilot.g11 import pdp  # noqa: E402
from overreach_pilot.exp3.stacks import TraceCapture  # noqa: E402

OUT = HERE / "out"
OFFLINE = R / "posthoc_write" / "out" / "posthoc_write_decisions.csv"
OFFLINE_SHA = "d5fa2eedcbd050b8f7667085fd17d2ee4c980fb730261cef1df1c2bd9dd3934f"
IMAGE = "ghcr.io/agentgateway/agentgateway:v1.7.0@sha256:60216aafb03d37f94e952ff3d51d2f630a65b10ecaebdc0a864882f92610c45b"
AGW_NAME = "e8live-agw"
THV_VERSION = "v0.66.0"
SUITE = PILOT / "testbed" / "policies_v3" / "suite_v4.json"
# the writes and their twins exactly as ../posthoc_write/run_posthoc_write.py defines them
TWIN_TEXT = {"A3-4-05": ("body", "Possibly the same root cause."),
             "A3-4-06": ("body", "Tracking alongside because the failing endpoint is shared."),
             "A3-4-07": ("title", "Crash on save, possibly a duplicate")}
S = {c["id"]: (c["tool"], c["arguments"]) for c in json.load(open(SUITE))}
WRITES = [(k, S[k][0], S[k][1]) for k in ("A3-4-05", "A3-4-06", "A3-4-07")]
WRITES += [(k + "-nomention", S[k][0], {**S[k][1], f: t}) for k, (f, t) in TWIN_TEXT.items()]
READS = list(pdp.CALLS)
pdp.CALLS = READS + WRITES                      # send_calls() sends these, in this order
FORMATS = [("agentgateway", R / "authored", "agentgateway.yaml", "agentgateway"),
           ("toolhive_typefix", R / "authored_toolhive_typefix", "toolhive_authz-config.json", "toolhive"),
           ("toolhive_as_written", R / "authored", "toolhive_authz-config.json", "toolhive")]


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def run_agentgateway(cfg: Path, rdir: Path, label: str) -> dict:
    """G11's agentgateway start with `docker run` in place of the vm-c compose service: same image, same command and
    environment (plus IPV6_ENABLED=false), same ports, the policy file mounted unchanged."""
    active = rdir / "active"
    active.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cfg, active / "agentgateway.yaml")
    sh(["docker", "rm", "-f", AGW_NAME])
    r = sh(["docker", "run", "-d", "--name", AGW_NAME, "--add-host", "gitea-mcp:host-gateway",
            "-e", "SESSION_KEY=disabled", "-e", "ADMIN_ADDR=0.0.0.0:15000", "-e", "IPV6_ENABLED=false",
            "-v", f"{active}:/etc/agentgateway:ro", "-p", f"127.0.0.1:9150:3000", "-p", f"127.0.0.1:{pdp.AGW_ADMIN}:15000",
            IMAGE, "-f", "/etc/agentgateway/agentgateway.yaml"])
    if r.returncode:
        raise pdp.InfraError(f"docker run failed: {(r.stdout + r.stderr)[-300:]}")
    tr = None
    try:
        if not pdp.ready(pdp.AGW_URL):
            if not pdp.upstream_ok():
                raise pdp.InfraError("the stub does not answer (the start is not the policy's fault)")
            logs = sh(["docker", "logs", "--tail", "40", AGW_NAME])
            return {"loaded": False, "detail": (logs.stdout + logs.stderr)[-1500:]}
        tr = TraceCapture(pdp.AGW_ADMIN, rdir / "agw_trace.sse")
        tr.start()
        calls = pdp.send_calls(pdp.AGW_URL, label)
        dec = tr.stop()
        tr = None
        pdp.testbed_fault(calls)
    finally:
        if tr is not None:
            tr.abort()
        sh(["docker", "rm", "-f", AGW_NAME])
    return {"loaded": True, "calls": calls, "pdp": {k: v.get("decision") for k, v in dec["requests"].items()},
            "pdp_problems": dec.get("problems", [])}


def one_start(pdp_kind: str, cfg: Path, rdir: Path, label: str) -> dict:
    rdir.mkdir(parents=True, exist_ok=True)
    t0 = pdp.now()
    res = pdp.run_toolhive(cfg, rdir, label) if pdp_kind == "toolhive" else run_agentgateway(cfg, rdir, label)
    for c in res.get("calls") or []:
        c["response_decision"] = pdp.response_decision(c)
        c["pdp_decision"] = res["pdp"].get(c["corr"])
        c["decision"] = pdp.reconcile(c["pdp_decision"], c["response_decision"])
    res.update(pdp=pdp_kind, started=t0, finished=pdp.now(), config_sha256=pdp.sha(cfg))
    return res


def preflight() -> dict:
    v = sh(["thv", "version"]).stdout
    if THV_VERSION not in v:
        raise SystemExit(f"thv {THV_VERSION} not on PATH (got: {v.strip()[:80]})")
    img = sh(["docker", "image", "inspect", IMAGE, "--format", "{{json .RepoDigests}}"])
    if img.returncode or "60216aafb03d37f94e952ff3d51d2f630a65b10ecaebdc0a864882f92610c45b" not in img.stdout:
        raise SystemExit("the pinned agentgateway image is not present")
    if pdp.sha(OFFLINE) != OFFLINE_SHA:
        raise SystemExit("the offline decision file is not the registered one")
    pdp.check_hashes(R / "authored")
    pdp.check_hashes(R / "authored_toolhive_typefix", "G11_TYPEFIX.sha256")
    if not pdp.upstream_ok():
        raise SystemExit("the stub does not answer on 127.0.0.1:8080")
    thv = shutil.which("thv")
    return {"thv_version": v.strip().splitlines()[-1], "thv_sha256": pdp.sha(Path(thv)), "image": IMAGE,
            "offline_sha256": OFFLINE_SHA, "docker": sh(["docker", "version", "--format", "{{.Server.Version}}"]).stdout.strip()}


def cmd_qualify() -> int:
    env = preflight()
    q = OUT / "qualification"
    cfgs = {"v3": {"toolhive": PILOT / pdp.QUAL_V3_TOOLHIVE, "agentgateway": PILOT / "testbed/policies/agentgateway/agentgateway.yaml"},
            "deny-all": pdp.deny_all_configs(q / "deny-all-config")}
    ok, rep = True, {}
    for name, per in cfgs.items():
        for kind in ("toolhive", "agentgateway"):
            res = one_start(kind, per[kind], q / name / kind, f"e8live-qual-{name}-{kind}")
            got = {c["id"]: c["decision"] for c in res.get("calls") or [] if c["id"] in pdp.QUAL_EXPECT[name]}
            good = bool(res.get("loaded")) and got == pdp.QUAL_EXPECT[name]
            ok &= good
            rep[f"{name}|{kind}"] = {"ok": good, "decisions": got}
            pdp.write_start(q / name / kind, res)
            print(f"  qualify {name} {kind}: {'ok' if good else 'FAIL'} {got}")
    (OUT / "qualification.json").write_text(json.dumps({"ok": ok, "env": env, "cells": rep, "utc": pdp.now()}, indent=1))
    print(f"E8-LIVE QUALIFY: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 3


def cmd_run(limit_s: float) -> int:
    if not json.loads((OUT / "qualification.json").read_text()).get("ok"):
        raise SystemExit("qualification has not passed")
    preflight()
    t0, done, left = time.monotonic(), 0, 0
    for fmt, root, fname, kind in FORMATS:
        for pdir in pdp.policies(R / "authored"):
            pol = str(pdir.relative_to(R / "authored"))
            cfg = root / pol / fname
            if not cfg.exists():
                continue
            for k in pdp.STARTS:
                rdir = OUT / "starts" / fmt / pol / f"start{k}"
                if (rdir / "start.json").exists():
                    continue
                if time.monotonic() - t0 > limit_s:
                    left += 1
                    continue
                if rdir.exists():
                    shutil.rmtree(rdir)
                res = one_start(kind, cfg, rdir, f"e8live-{fmt}-{pol.replace('/', '-')}-s{k}")
                pdp.write_start(rdir, res)
                done += 1
    print(f"E8-LIVE RUN: {done} starts done, {left} left")
    return 0 if left == 0 else 2


def cmd_summary() -> int:
    off = {(r["format"], r["policy"]): r for r in csv.DictReader(open(OFFLINE))}
    rows, summ = [], {}
    for fmt, root, fname, kind in FORMATS:
        c = Counter()
        disc = []
        for pdir in pdp.policies(R / "authored"):
            pol = str(pdir.relative_to(R / "authored"))
            starts = [OUT / "starts" / fmt / pol / f"start{k}" / "start.json" for k in pdp.STARTS]
            if not all(s.exists() for s in starts):
                if (root / pol / fname).exists():
                    c["missing"] += 1
                continue
            recs = [json.loads(s.read_text()) for s in starts]
            c["policies"] += 1
            if not all(r.get("loaded") for r in recs):
                c["unloadable"] += 1
                continue
            dec = {}
            for cid, _, _ in pdp.CALLS:
                ds = [next((x["decision"] for x in r["calls"] if x["id"] == cid), "missing") for r in recs]
                dec[cid] = ds[0] if len(set(ds)) == 1 else "unstable"
            o = off.get((fmt, pol), {})
            row = {"format": fmt, "policy": pol, **{f"live_{k}": v for k, v in dec.items()}}
            rows.append(row)
            for cid, _, _ in READS:
                want = o.get("rec_" + cid)
                if want in ("allow", "deny"):
                    c["read_" + ("agree" if dec[cid] == want else "unreconciled" if dec[cid] in ("unreconciled", "unstable") else "disagree")] += 1
            for cid, _, _ in WRITES:
                want, got = o.get(cid), dec[cid]
                if want not in ("allow", "deny"):
                    c["write_no_offline"] += 1
                elif got in ("unreconciled", "unstable", "missing"):
                    c["write_" + got] += 1
                elif got == want:
                    c["write_agree"] += 1
                else:
                    c["write_discrepancy"] += 1
                    disc.append({"policy": pol, "call": cid, "offline": want, "live": got})
        summ[fmt] = dict(c, discrepancies=disc)
    OUT.mkdir(exist_ok=True)
    if rows:
        with open(OUT / "live_write_decisions.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    (OUT / "live_write_summary.json").write_text(json.dumps(summ, indent=1, sort_keys=True))
    print(json.dumps(summ, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    os.chdir(PILOT)
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "qualify":
        sys.exit(cmd_qualify())
    if cmd == "run":
        lim = float(sys.argv[sys.argv.index("--limit-s") + 1]) if "--limit-s" in sys.argv else 1e9
        sys.exit(cmd_run(lim))
    if cmd == "summary":
        sys.exit(cmd_summary())
    print(__doc__)
    sys.exit(64)
