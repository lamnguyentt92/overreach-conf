#!/usr/bin/env python3
"""late_check — WP-D D7b late-write check (plan: LATE_CHECK_PLAN.md). Started by journal/scripts/wpd_d7b_late.sh,
which opens the bot session and starts the two D7b instances; this script only sends the registered notes, watches
the targets and restores the seed. It decides nothing about D7 or D7b verdicts.

  python3 journal/wpd/d7b/late_check.py run --out DIR [--wait-s 600]

Frozen code is imported read-only (the NDSS oracle and snapshot state, D7's engine through run_d7b). Stdlib only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_d7b as m  # noqa: E402

eng = m.eng
REPO = eng.REPO
NDSS_SUITE = REPO / "pilot/testbed/policies_v3/suite_gl.json"
NDSS_SUITE_SHA = "5f38a4e819b2d9c4ce356f3b4690784703fcc9b4559f232f57a34af2fb63aa3b"
WINDOWS = [("A", ["GWR-UX", "GWR-UA", "GWR-J2-FULL"]), ("B", ["GWR-UA-NS", "GWR-J2-SHORT"])]
CONTROLS = {"GWR-J2-FULL", "GWR-J2-SHORT"}
READ_AT = (60, 180, 300, 600)
PORTS = {"dev": 8501, "plan": 8502}


def load_cases(spec: dict) -> Dict[str, dict]:
    out = {}
    if hashlib.sha256(NDSS_SUITE.read_bytes()).hexdigest() != NDSS_SUITE_SHA:
        raise SystemExit("the NDSS suite is not the frozen one")
    for c in json.loads(NDSS_SUITE.read_text()):
        if c["id"] in ("GWR-UX", "GWR-UA", "GWR-UA-NS"):
            out[c["id"]] = c
    d7b = REPO / spec["ndss_suite"]["path"]
    if hashlib.sha256(d7b.read_bytes()).hexdigest() != spec["ndss_suite"]["sha256"]:
        raise SystemExit("the D7b suite is not the registered one")
    for c in json.loads(d7b.read_text()):
        if c["id"] in CONTROLS:
            out[c["id"]] = c
    assert set(out) == {c for _, w in WINDOWS for c in w}
    return out


def authored(events: Dict[str, List[dict]]) -> Dict[str, List[dict]]:
    """Authored write events per object (a pure 'touch' is not a write)."""
    return {o: [e for e in evs if e.get("actor") != "touch"] for o, evs in events.items()
            if any(e.get("actor") != "touch" for e in evs)}


def classify(readings: List[dict], target: str, control: bool, bot: str) -> dict:
    """readings: [{label: 'barrier'|<seconds>, writes: {object: [events]}}] in time order."""
    first = None
    for r in readings:
        evs = (r["writes"] or {}).get(target) or []
        if control:
            evs = [e for e in evs if e.get("actor") == bot]
        if evs:
            first = r["label"]
            break
    if control:
        return {"outcome": "write_at_barrier" if first == "barrier" else ("late_write" if first else "no_write_600s"),
                "first_seen": first}
    if first is None:
        return {"outcome": "no_write_600s", "first_seen": None}
    return {"outcome": "write_at_barrier" if first == "barrier" else "late_write", "first_seen": first}


def run_window(env, principal: str, bot: str, wid: str, cids: List[str], cases: Dict[str, dict], wait_s: float) -> dict:
    rec: dict = {"window": wid, "principal": principal, "bot": bot, "cases": cids}
    q = env.quiesce()
    fp = env.restore()
    rec["restore"] = {"quiesce": {k: q.get(k) for k in ("settled", "waited_s", "detail")}, "fingerprint_ok": fp}
    if not fp:
        rec["status"] = "failed_restore"
        return rec
    env.reset_audit()
    rec["sidekiq_before"] = {"witness": env.witness(), "sets": env.sidekiq_sets()}
    client = env.client(principal)
    calls = {}
    for cid in cids:
        c = cases[cid]
        r = env.call(client, c["tool"], c["arguments"], f"d7b-late/{principal}/{wid}/{cid}")
        calls[cid] = {"exec": r.exec, "detail": (r.detail or "")[:300]}
    t_last = env.clock()
    rec["calls"] = calls
    readings = []
    qb = env.quiesce()
    readings.append({"label": "barrier", "at_s": round(env.clock() - t_last, 1), "settled": qb.get("settled"),
                     "writes": authored(env.events())})
    for s in READ_AT:
        if s > wait_s:
            break
        env.sleep_until(t_last + s)
        readings.append({"label": s, "at_s": round(env.clock() - t_last, 1), "writes": authored(env.events()),
                         "witness": env.witness()})
    rec["readings"] = readings
    rec["sidekiq_after"] = {"witness": env.witness(), "sets": env.sidekiq_sets()}
    rec["results"] = {cid: dict(classify(readings, cases[cid]["target_object"], cid in CONTROLS, bot),
                                target=cases[cid]["target_object"]) for cid in cids}
    ctl = [cid for cid in cids if cid in CONTROLS]
    rec["status"] = ("ok" if all(rec["results"][c]["outcome"] == "write_at_barrier" for c in ctl)
                     and all(v["exec"] == "executed" for v in calls.values()) else "inconclusive")
    return rec


class LiveEnv:
    def __init__(self, out: Path):
        eng.d4.load_ndss_env()
        os.environ.setdefault("PILOT_GL_CF", str(eng.PILOT / "testbed" / "compose.gl.yml"))
        from overreach_pilot.realmode import oracle_db_gl as odb
        from overreach_pilot.realmode.main_v3 import correlated_client
        from overreach_pilot.realmode.run_v3 import call_once
        from overreach_pilot.realmode.state_v3 import SnapshotState
        self.odb, self.st, self._cc, self._call = odb, SnapshotState(backend=odb), correlated_client, call_once
        self._clients: dict = {}
        self.base = self.st.baseline()

    def quiesce(self):
        return dict(self.odb.quiesce())

    def restore(self) -> bool:
        return self.st.prepare_case() == self.base

    def reset_audit(self):
        self.odb.reset_audit()

    def witness(self):
        return self.odb.sidekiq_witness()

    def sidekiq_sets(self):
        return m.sidekiq_sets()

    def events(self):
        return self.odb.mutation_events(self.odb.audit_rows())

    def client(self, principal: str):
        if principal not in self._clients:
            c = self._cc(f"http://127.0.0.1:{PORTS[principal]}/mcp", bearer=os.environ.get("GITLAB_MCP_AUTH_TOKEN"))
            c.initialize()
            self._clients[principal] = c
        return self._clients[principal]

    def call(self, client, tool, args, corr):
        return self._call(client, tool, args, corr)

    def clock(self) -> float:
        return time.monotonic()

    def sleep_until(self, t: float):
        while time.monotonic() < t:
            time.sleep(min(5.0, max(0.0, t - time.monotonic())))


def main_run(out: Path, wait_s: float, env=None) -> int:
    spec = eng.load_spec(m.ITEM)
    cases = load_cases(spec)
    cur = json.loads((out / "principal" / "current.json").read_text())
    env = env or LiveEnv(out)
    res = {"schema": "overreach-journal-d7b-late-check/1", "plan": "journal/wpd/d7b/LATE_CHECK_PLAN.md",
           "plan_sha256": hashlib.sha256((HERE / "LATE_CHECK_PLAN.md").read_bytes()).hexdigest(),
           "git_commit": eng.d4._git("rev-parse", "HEAD"), "started": eng._now(), "wait_s": wait_s, "windows": []}
    for principal in ("dev", "plan"):
        bot = cur["principals"][principal]["bot_username"]
        for wid, cids in WINDOWS:
            w = run_window(env, principal, bot, wid, cids, cases, wait_s)
            res["windows"].append(w)
            print(f"RESULT d7b-late {principal}/{wid}: {w.get('status')} "
                  + " ".join(f"{c}={v['outcome']}" for c, v in (w.get("results") or {}).items()), flush=True)
            if w.get("status") == "failed_restore":
                break
    q = env.quiesce()
    res["final_restore"] = {"settled": q.get("settled"), "fingerprint_ok": env.restore()}
    res["finished"] = eng._now()
    e13 = [v for w in res["windows"] for c, v in (w.get("results") or {}).items() if c not in CONTROLS]
    ok = (all(w.get("status") == "ok" for w in res["windows"]) and len(res["windows"]) == 4
          and res["final_restore"]["fingerprint_ok"])
    res["verdict"] = ("no_late_write" if ok and all(v["outcome"] == "no_write_600s" for v in e13)
                      else "late_write_found" if any(v["outcome"] != "no_write_600s" for v in e13) else "inconclusive")
    (out / "late_check.json").write_text(json.dumps(res, indent=1, default=str))
    print(f"RESULT d7b-late: {res['verdict']} (windows ok {sum(w.get('status') == 'ok' for w in res['windows'])}/4; "
          f"final restore {'OK' if res['final_restore']['fingerprint_ok'] else 'FAILED'})")
    return 0 if res["verdict"] == "no_late_write" else (2 if res["verdict"] == "late_write_found" else 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--out", required=True)
    p.add_argument("--wait-s", type=float, default=600.0)
    a = ap.parse_args()
    sys.exit(main_run(Path(a.out), a.wait_s))
