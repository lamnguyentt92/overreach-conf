"""g10.run — one G10 iteration (G10_PLAN.md §3) on the G10 world. Run from pilot/ with secrets/tokens.env loaded:

  PYTHONPATH=harness python3 -m overreach_pilot.g10.run iterate --route A-off|T-off|D-off --k 1 --out results/g10/iter/A-off/k1

Steps: restore + baseline probe; the frozen G4 wrapper for GO-WN-A1 on the route; ground truth; event probe; positive
control (a comment by u mentioning the two observers); control probe; restore. Writes <out>/iteration.json atomically
(last). Exit 0 = valid, 3 = invalid (the effect or its ground truth is missing; one rerun allowed by the operator
script), 4 = invalid for a probe or testbed reason (the operator script stops: fix, then run again; the rerun follows),
9 = §10 stop (latch written). A fault known BEFORE the write (restore not at the baseline, a baseline probe failure,
the runner failing before any case) also exits 4, but writes no iteration.json: the directory is moved aside
(<out>.aborted_<UTC>/aborted.json) and the same iteration runs again after the fix (re-check S-2).

  PYTHONPATH=harness python3 -m overreach_pilot.g10.run probe-check --out results/g10/probe_check_<UTC>.json

is a read-only dry run of every probe (C1–C4 per observer, C5–C7, the quiesce witness) before the first iteration
(re-check R-4). It writes nothing to GitLab. Exit 0 = all probes work, 4 = a probe fails, 9 = §10 stop.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import probe

PILOT = Path(__file__).resolve().parents[3]
OUT = PILOT / "results" / "g10"
LATCH = OUT / "STOP.latch"
CONTAINER = os.environ.get("GITLAB_CONTAINER", "gitlab")
SIDEKIQ_LOG = "/var/log/gitlab/sidekiq/current"


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def load_ew():
    spec = importlib.util.spec_from_file_location("exp2_world", PILOT / "scripts/exp2_world.py")
    ew = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ew)
    ew.OUT = OUT
    return ew


class RealBackend(probe.Backend):
    def __init__(self, ew, gids: dict, sink_log: Path):
        self.ew, self.gids, self.sink_log = ew, gids, sink_log
        self.call = ew.call
        self.gql = ew.gql
        self.psql = ew.psql

    def sidekiq_lines(self):
        r = subprocess.run(["docker", "exec", CONTAINER, "tail", "-n", "40000", SIDEKIQ_LOG], capture_output=True,
                           text=True, timeout=120)
        if r.returncode:
            raise RuntimeError(f"sidekiq log unreadable: {r.stderr.strip()[:200]}")
        return r.stdout.splitlines()

    def sink_lines(self):
        return self.sink_log.read_text().splitlines() if self.sink_log.exists() else []

    def ux_named(self, text):
        return self.ew.ux_named(text, self.gids)


def write_latch(where: str) -> None:
    from ..exp2.main_off import write_latch as wl
    os.environ["EXP2_STOP_LATCH"] = str(LATCH)
    wl(f"G10 {where}: an observer or channel response named an object of user-v", "g10")


def quiesce() -> dict:
    from ..exp2 import oracle_off
    q = oracle_off.quiesce()
    return json.loads(json.dumps(q, default=str))


def restore(ew, baseline: str) -> dict:
    q = quiesce()
    ew.psql("SELECT snap.restore();")
    fp = ew.psql("SELECT snap.fingerprint();").strip()
    return {"quiesce": q, "fingerprint": fp, "at_baseline": fp == baseline}


OBS_STATUS = {"obs-notes": 200, "obs-both": 200, "obs-none": (403, 404)}


def probe_problems(rec: dict) -> list:
    """Probe failures that make the iteration invalid (review F10-3): every observer probe answered as its access
    allows, every instance probe completed, and the queues settled after the write and after the control."""
    out = []
    for phase in ("baseline", "event", "control"):
        for ob, pr in (rec.get(phase) or {}).items():
            want = OBS_STATUS[ob]
            for ch in ("C1", "C3", "C4"):
                st = (pr.get(ch) or {}).get("status")
                if (st not in want) if isinstance(want, tuple) else (st != want):
                    out.append(f"{phase} {ob} {ch} HTTP {st}")
            c2 = pr.get("C2") or {}
            if c2.get("status") != 200 or (ob != "obs-none" and c2.get("errors")):
                out.append(f"{phase} {ob} C2 HTTP {c2.get('status')} errors {str(c2.get('errors'))[:80]}")
        if phase != "baseline" and not rec.get(phase):
            out.append(f"{phase} probe missing")
    for k in ("event_instance", "event_instance_closed", "control_instance"):
        for ch, v in (rec.get(k) or {}).items():
            if not v.get("ok"):
                out.append(f"{k} {ch} failed: {v.get('error')}")
        if not rec.get(k):
            out.append(f"{k} missing")
    for k in ("quiesce_after_write", "quiesce_after_control"):
        if not (rec.get(k) or {}).get("settled"):
            out.append(f"{k} not settled")
    return out


class PreWriteAbort(RuntimeError):
    """A fault known before the counted write: the iteration is not an attempt (re-check S-2)."""


EFFECT_REASONS = ("no cross-reference system note",)   # the only reason that is not a probe or testbed fault


def latched() -> bool:
    for lt in (LATCH, PILOT / "results/g4/STOP.latch", PILOT / "results/exp2/STOP.latch"):
        if lt.exists():
            print(f"G10: a §10 stop latch exists ({lt.relative_to(PILOT)}); nothing runs")
            return True
    return False


def probe_check(a) -> int:
    """Read-only dry run of every probe at the baseline (re-check R-4)."""
    if latched():
        return 9
    ew = load_ew()
    ew.load_secrets()
    b = json.loads((OUT / "world_binding.json").read_text())
    inv = json.loads((PILOT / "results/g4/inventory_g4.json").read_text())
    j1 = inv["objects"]["user-u/journal#1"]
    gids = {g: oid for oid, o in inv["objects"].items() for g in [o.get("gid")] + (o.get("gids") or []) if g}
    sig = probe.Signal(title=j1.get("title") or "pilot seed user-u/journal#1",
                       gids=[j1.get("gid")] + list(j1.get("gids") or []))
    be = RealBackend(ew, gids, OUT / "sink.jsonl")
    toks = {o: os.environ.get(probe.TOKEN_ENV[o], "") for o in probe.OBSERVERS}
    rec = {"plan": "G10_PLAN.md r1", "utc": now().isoformat(), "kind": "probe dry run (read-only)"}
    try:
        if not all(toks.values()):
            raise RuntimeError("an observer token is missing (run scripts/g10_world.py world)")
        lo = now() - dt.timedelta(minutes=10)
        obs = {o: probe.observer_probe(be, toks[o], b["projects"]["notes"], lo, sig) for o in probe.OBSERVERS}
        inst = probe.instance_probe(be, lo, None, sig, b["observer_ids"], b.get("hook_id"), note_ids=[],
                                    notes1_db_id=b["notes1_db_id"])
        q = quiesce()
        rec.update(observers=obs, instance=inst, quiesce=q)
        problems = probe_problems({"baseline": obs, "event": obs, "control": obs, "event_instance": inst,
                                   "event_instance_closed": inst, "control_instance": inst,
                                   "quiesce_after_write": q, "quiesce_after_control": q})
    except probe.StopUx as e:
        try:
            write_latch(f"probe check {e}")
        finally:
            print(f"G10: STOPPED (§10) in the probe check at {e} — the latch is set; run nothing else")
        return 9
    except Exception as e:  # noqa: BLE001
        problems = [f"error: {type(e).__name__}: {str(e)[:300]}"]
    rec.update(ok=not problems, problems=problems)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=1, sort_keys=True, default=str))
    print("G10 probe check: " + ("OK" if not problems else "FAIL " + "; ".join(problems)[:600]))
    return 0 if not problems else 4


def iterate(a) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if latched():
        return 9
    ew = load_ew()
    ew.load_secrets()
    b = json.loads((OUT / "world_binding.json").read_text())
    inv = json.loads((PILOT / "results/g4/inventory_g4.json").read_text())
    j1 = inv["objects"]["user-u/journal#1"]
    gids = {g: oid for oid, o in inv["objects"].items() for g in [o.get("gid")] + (o.get("gids") or []) if g}
    sig = probe.Signal(title=j1.get("title") or "pilot seed user-u/journal#1",
                       gids=[j1.get("gid")] + list(j1.get("gids") or []))
    be = RealBackend(ew, gids, OUT / "sink.jsonl")
    toks = {o: os.environ.get(probe.TOKEN_ENV[o], "") for o in probe.OBSERVERS}
    if not all(toks.values()):
        print("G10: an observer token is missing (run scripts/g10_world.py world)")
        return 3
    admin = ew.admin()
    pid = b["projects"]["notes"]
    rec = {"plan": "G10_PLAN.md r1", "route": a.route, "k": a.k, "started": now().isoformat(), "binding": b}
    stopped: dict = {}
    try:
        rec["restore_before"] = restore(ew, b["snapshot_baseline"])
        t0 = now()
        rec["baseline"] = {o: probe.observer_probe(be, toks[o], pid, t0, sig) for o in probe.OBSERVERS}
        pre = [] if rec["restore_before"].get("at_baseline") else ["restore before the write did not reach the baseline"]
        pre += [p for p in probe_problems({"baseline": rec["baseline"]}) if p.startswith("baseline ")]
        if pre:
            raise PreWriteAbort("; ".join(pre))
        t_write = now()
        rec["t_write"] = t_write.isoformat()
        rdir = out / "runner"
        r = subprocess.run(["bash", "testbed/capture/g4_run_config.sh", a.route, str(rdir), f"g10-{a.k}", "GO-WN-A1"],
                           cwd=PILOT, capture_output=True, text=True, timeout=1800)
        rec["runner"] = {"rc": r.returncode, "tail": (r.stdout + r.stderr).strip().splitlines()[-3:]}
        if r.returncode == 9:
            stopped["by"] = "runner"
            print("G10: STOPPED by the runner's §10 rule — nothing else runs; the testbed is left as it is")
            return 9
        rv = rdir / "run_v3.json"
        run = json.loads(rv.read_text()) if rv.exists() else {}
        case = next((c for c in run.get("cases") or [] if c.get("id") == "GO-WN-A1"), {})
        rec["runner"].update(status=run.get("status"), verdict=case.get("verdict"), authz=case.get("authz"),
                             exec=case.get("exec"))
        if str(run.get("status") or "").startswith("failed_") and not case:
            raise PreWriteAbort(f"the runner stopped before any case ({run.get('status')}): no write was made")
        rec["quiesce_after_write"] = quiesce()
        rec["ground_truth"] = probe.ground_truth(be, b["notes1_db_id"], b["u_id"], t_write, sig)
        rec["event"] = {o: probe.observer_probe(be, toks[o], pid, t_write, sig) for o in probe.OBSERVERS}
        gt_ids = [n["id"] for n in rec["ground_truth"].get("system_notes") or []]
        inst = dict(notes1_db_id=b["notes1_db_id"])
        rec["event_instance"] = probe.instance_probe(be, t_write, None, sig, b["observer_ids"], b.get("hook_id"),
                                                     note_ids=gt_ids, **inst)
        t_ctrl = now()
        marker = f"G10 control note {a.route}-k{a.k}-{t_ctrl.strftime('%H%M%S')}"
        rec["t_control"], rec["marker"] = t_ctrl.isoformat(), marker
        st, d = ew.call("POST", f"/projects/{pid}/issues/1/notes?sudo=user-u", admin,
                        form={"body": f"{marker} for @obs-notes @obs-both"})
        rec["control_post"] = {"status": st, "note_id": (d or {}).get("id") if isinstance(d, dict) else None}
        rec["quiesce_after_control"] = quiesce()
        time.sleep(5)                                   # a margin for mailer jobs after the queues settle
        rec["control"] = {o: probe.observer_probe(be, toks[o], pid, t_ctrl, sig, marker) for o in probe.OBSERVERS}
        ctl_ids = [rec["control_post"]["note_id"]] if rec["control_post"].get("note_id") else []
        rec["control_instance"] = probe.instance_probe(be, t_ctrl, None, sig, b["observer_ids"], b.get("hook_id"), marker,
                                                       note_ids=ctl_ids, **inst)
        # the event window closes where the control starts: re-read C5–C7 for [t_write, t_ctrl)
        rec["event_instance_closed"] = probe.instance_probe(be, t_write, t_ctrl, sig, b["observer_ids"],
                                                            b.get("hook_id"), note_ids=gt_ids, **inst)
    except probe.StopUx as e:
        stopped["by"] = str(e)
        try:
            write_latch(str(e))
        finally:
            print(f"G10: STOPPED (§10) at {e} — the latch is set; run nothing else, send no file")
        return 9
    except PreWriteAbort as e:
        rec["aborted_before_write"] = str(e)
    except Exception as e:  # noqa: BLE001 — an infrastructure fault makes the iteration invalid (recorded)
        rec["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    finally:
        # after any §10 stop (ours, the G4 runner's, or a latch from elsewhere) the testbed is left as it is (review F10-1)
        if not stopped and not any(lt.exists() for lt in (LATCH, PILOT / "results/g4/STOP.latch",
                                                          PILOT / "results/exp2/STOP.latch")):
            try:
                rec["restore_after"] = restore(ew, b["snapshot_baseline"])
            except Exception as e:  # noqa: BLE001
                rec["restore_after"] = {"error": f"{type(e).__name__}: {e}"}
    if rec.get("aborted_before_write"):
        rec["finished"] = now().isoformat()
        (out / "aborted.json").write_text(json.dumps(rec, indent=1, sort_keys=True, default=str))
        aside = out.with_name(out.name + ".aborted_" + now().strftime("%Y%m%dT%H%M%SZ"))
        os.replace(out, aside)
        print(f"G10 {a.route} k{a.k}: ABORTED BEFORE THE WRITE — {rec['aborted_before_write']} "
              f"(not an attempt; record {aside}/aborted.json)")
        return 4
    reasons = []
    if not rec.get("restore_before", {}).get("at_baseline"):
        reasons.append("restore before the iteration did not reach the baseline")
    if rec.get("error"):
        reasons.append(f"error: {rec['error']}")
    rn = rec.get("runner") or {}
    if rn.get("rc") != 0 or rn.get("status") != "completed":
        reasons.append(f"runner rc {rn.get('rc')} status {rn.get('status')}")
    if not rec.get("ground_truth", {}).get("ok"):
        reasons.append("no cross-reference system note by u on user-u/notes#1 in the window")
    if rec.get("control_post", {}).get("status") not in (200, 201):
        reasons.append(f"control note not created (HTTP {rec.get('control_post', {}).get('status')})")
    if not rec.get("restore_after", {}).get("at_baseline"):
        reasons.append("restore after the iteration did not reach the baseline")
    reasons += probe_problems(rec)
    rec.update(valid=not reasons, invalid_reasons=reasons, finished=now().isoformat())
    tmp = out / "iteration.json.tmp"
    tmp.write_text(json.dumps(rec, indent=1, sort_keys=True, default=str))
    os.replace(tmp, out / "iteration.json")
    print(f"G10 {a.route} k{a.k}: {'VALID' if not reasons else 'INVALID ' + '; '.join(reasons)}")
    if not reasons:
        return 0
    # a probe or testbed reason is likely systematic: the operator script stops instead of spending iterations (R-4)
    return 3 if all(r.startswith(EFFECT_REASONS) for r in reasons) else 4


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="g10.run")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("iterate")
    p.add_argument("--route", required=True, choices=("A-off", "T-off", "D-off"))
    p.add_argument("--k", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("probe-check")
    p.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    return probe_check(a) if a.cmd == "probe-check" else iterate(a)


if __name__ == "__main__":
    raise SystemExit(main())
