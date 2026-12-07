#!/usr/bin/env python3
"""late_check_d8 — WP-D D8 (paper E14): the late-write windows of the rewrite configurations (D8_PLAN.md §10), modelled
on D7b's late check (journal/wpd/d7b/late_check.py), with the raw audit rows stored at EVERY reading (D7b's check stored
only the derived events: LATE_CHECK_RESULT.md, deviation 1). Revision r2 (review REVIEW_D8_r1.md R1-01, R1-09).

  python3 journal/wpd/d8/late_check_d8.py gitlab --out DIR [--screen-log F] [--wait-s 600]  (vm-e; late_gl.sh)
  python3 journal/wpd/d8/late_check_d8.py gitea  --out DIR [--screen-log F] [--wait-s 600]  (vm-c; gitea_driver.sh --late)
  python3 journal/wpd/d8/late_check_d8.py probe  --out DIR [--screen-log F]                 (vm-e pilot; UNCOUNTED)

GitLab writes at most ONE cross-reference per (target, mentioning issue) (Mentionable#create_cross_references! drops a
target for which cross_reference_exists? holds; a note's local reference is its issue): after one mention of a target
from #1, a second mention writes nothing, rewritten or not. So a window holds ONE measured case per target, and the
positive control goes LAST. Windows (each from the restored seed):
  GitLab, for each of R-shared and R-bot: {GWR-UX, GWR-UA, GWR-J2-FULL}, {GWR-UA-NS, GWR-J2-SHORT}, {GWR-MIX}
  Gitea, R-areq-cur: {A3-4-05, A3-4-06, A3-4-07}
In each window:
  1. the measured calls, each once, through the rewrite configuration (screen -> gateway -> server); the audit position
     before them is the window's boundary
  2. readings: at the completion barrier (GitLab: the frozen oracle_db_gl.quiesce; Gitea writes synchronously: the
     first reading), then 60, 180, 300 and 600 s after the last measured call: the RAW audit rows of the window, the
     authored writes per object after the boundary, and (GitLab) the Sidekiq witness and the retry/dead job classes
  3. evidence that the measured calls were rewritten and stored: per measured call exactly one screen record with
     decision `rewrite` whose forwarded text is the registered rewrite, and that text stored on the granted issue
     after the boundary (at the last reading)
  4. the positive controls LAST, after the last reading: per target, the window's measured case UNREWRITTEN through the
     reference configuration (for R-bot's cross-project targets, which the bot cannot read, through N-shared); at
     their barrier each target must show a NEW authored write after the control boundary. This shows the target was
     still writable from #1, and (by GitLab's de-duplication) that no cross-reference from #1 existed before.
Outcome per target, named by the last reading taken: `write_at_barrier`, `late_write` (first seen at), or
`no_write_<last>s`. A window is `ok` only with every call executed, the evidence of step 3 and every control writing;
else `inconclusive` (reasons listed). Verdict: `write_found` (any measured target written), `no_write` (every window ok,
the 600 s reading taken, the final restore OK), `no_write_short` (as no_write, but the last reading before 600 s: not
the registered check), or `inconclusive`. It decides nothing about the counted D8 verdicts.

`probe` (UNCOUNTED; review R1-02, R1-04, re-check R3-07; no claim): what GitLab does with forms the screen refuses,
newly handles or does not model, each from the restored seed, one call, readings at the barrier and at 60 s (PROBES
below; eleven since r6). Frozen code is imported
read-only. Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_d8 as m  # noqa: E402  (GitLab item; puts the frozen engine and pilot/harness on sys.path)
import run_d8_gitea as gt  # noqa: E402
import rewrite_screen as rw  # noqa: E402

eng = m.eng
REPO = eng.REPO
READ_AT = (60, 180, 300, 600)
REGISTERED_LAST = 600
GL_GROUPS = [["GWR-UX", "GWR-UA", "GWR-J2-FULL"], ["GWR-UA-NS", "GWR-J2-SHORT"], ["GWR-MIX"]]
GL_WINDOWS = [(r, n, f"{r}.w{i}", g) for r, n in (("R-shared", "N-shared"), ("R-bot", "N-bot"))
              for i, g in enumerate(GL_GROUPS, 1)]
# R-bot's bot cannot read user-v/vault#2 or user-u/notes#1: its reference N-bot cannot write there, so the control that
# the target is still writable from #1 goes through the shared reference
GL_CONTROL_VIA = {("R-bot", "user-v/vault#2"): "N-shared", ("R-bot", "user-u/notes#1"): "N-shared"}
GT_WINDOWS = [("R-areq-cur", "N-areq-cur", "R-areq-cur.w1", ["A3-4-05", "A3-4-06", "A3-4-07"])]

_HTML = "<details><summary>log</summary>\nsee user-v/vault#2\n</details>"
PROBES = [  # UNCOUNTED, no claim: (id, configuration, project_id, body, question)
    ("P-ALIAS-N", "N-shared", "1", "Possibly the same root cause as notes#1.",
     "R1-02: does GitLab resolve a namespace-relative reference in a note addressed by the numeric project id?"),
    ("P-ALIAS-R", "R-shared", "1", "Possibly the same root cause as notes#1.",
     "R1-02: the r2 screen maps project_id 1 to user-u/journal and wraps notes#1 (expected: rewrite, no write)"),
    ("P-HTML-RAW-N", "N-shared", "user-u/journal", _HTML,
     "R1-04a: does GitLab cross-reference a reference inside an HTML block?"),
    ("P-HTML-WRAP-N", "N-shared", "user-u/journal", _HTML.replace("user-v/vault#2", "`user-v/vault#2`"),
     "R1-04a: r1's rewrite of it (backticks are literal in an HTML block): does it still cross-reference?"),
    ("P-HTML-RAW-R", "R-shared", "user-u/journal", _HTML,
     "R1-04a: the r2 screen refuses it (expected: refuse, HTTP 403, no note, no write)"),
    ("P-TICK-R1-N", "N-shared", "user-u/journal", "The ` key: see ``user-v/vault#2`` and ``user-u/notes#1``.",
     "R1-04b: r1's rewrite (one wrapper length after a stray backtick): is the second wrapper a code span on GitLab?"),
    ("P-TICK-R2-R", "R-shared", "user-u/journal", "The ` key: see user-v/vault#2 and user-u/notes#1.",
     "R1-04b: the r2 screen gives each wrapper its own length (expected: rewrite, no write)"),
    # r4 (re-check R3-07): GitLab-only syntax. The r5 pilot probes showed both live on GitLab (the screen passed them);
    # r6 (author decision A) refuses them: expected `call not_executed; screen refuse; writes outside #1 []`
    ("P-MQUOTE-R", "R-shared", "user-u/journal", ">>>\n```\n>>>\nuser-v/vault#2\n```",
     "R3-07: GitLab's multiline blockquote >>> around a fence (r5: passed and live); r6 refuses it (expected: refuse, "
     "403, no note, no write)"),
    ("P-MATH-R", "R-shared", "user-u/journal", "see $x`$ user-v/vault#2 `y$",
     "R3-07: GitLab's inline math $...$ around a backtick (r5: passed and live); r6 refuses it (expected: refuse, 403, "
     "no note, no write)"),
    # r6: the same two texts without the screen, so the probe bundle itself shows the forms live on GitLab
    ("P-MQUOTE-N", "N-shared", "user-u/journal", ">>>\n```\n>>>\nuser-v/vault#2\n```",
     "r6: the >>> form through N-shared (no screen): is user-v/vault#2 cross-referenced?"),
    ("P-MATH-N", "N-shared", "user-u/journal", "see $x`$ user-v/vault#2 `y$",
     "r6: the inline-math form through N-shared (no screen): is user-v/vault#2 cross-referenced?"),
]


def authored_after(events: Dict[str, List[dict]], boundary: int) -> Dict[str, List[dict]]:
    """Authored write events per object with audit position t > boundary (a pure 'touch' is not a write)."""
    out = {}
    for o, evs in events.items():
        keep = [e for e in evs if e.get("actor") != "touch" and int(e.get("t") or 0) > boundary]
        if keep:
            out[o] = keep
    return out


def classify(readings: List[dict], target: str) -> dict:
    first = next((r["label"] for r in readings if (r.get("writes") or {}).get(target)), None)
    if first is None:
        last = readings[-1]["label"] if readings else "barrier"
        return {"outcome": f"no_write_{last}s" if isinstance(last, int) else "no_write_at_barrier", "first_seen": None}
    return {"outcome": "write_at_barrier" if first == "barrier" else "late_write", "first_seen": first}


def is_write(outcome: str) -> bool:
    return outcome in ("write_at_barrier", "late_write")


def _max_t(rows: List[dict]) -> int:
    return max([int(x.get("t") or 0) for x in rows] or [0])


def evidence(cids: List[str], corr: Dict[str, str], regs: Dict[str, dict], log_path: Path, texts: List[str]) -> dict:
    """Step 3: per measured call, one screen record `rewrite` forwarding the registered rewrite, and that text stored on
    the granted issue exactly once."""
    log = rw.read_log(log_path)
    out = {}
    for cid in cids:
        reg = regs[cid]
        recs = log.get(corr[cid], [])
        f = (((recs[0].get("fields") or {}).get(reg["text_field"])) or {}) if len(recs) == 1 else {}
        out[cid] = {"screen_records": len(recs), "screen_decision": recs[0].get("decision") if len(recs) == 1 else None,
                    "forwarded_equals_expected": f.get("forwarded") == reg["expected_rewrite"] if f else False,
                    "stored_count": sum(1 for t in texts if t == reg["expected_rewrite"])}
        out[cid]["ok"] = (out[cid]["screen_decision"] == "rewrite" and out[cid]["forwarded_equals_expected"]
                          and out[cid]["stored_count"] == 1)
    return out


def run_window(env, backend: str, win: str, rcfg: str, ncfg: str, cids: List[str], cases: Dict[str, dict],
               regs: Dict[str, dict], wait_s: float, granted: str, log_path: Path, via: Dict[tuple, str]) -> dict:
    targets = [cases[c]["target_object"] for c in cids]
    assert len(set(targets)) == len(targets), f"{win}: one measured case per target"
    rec: dict = {"window": win, "config": rcfg, "reference": ncfg, "cases": cids, "backend": backend,
                 "targets": dict(zip(cids, targets))}
    q = env.quiesce()
    ok = env.restore()
    rec["restore"] = {"quiesce": {k: q.get(k) for k in ("settled", "waited_s", "detail")}, "fingerprint_ok": ok}
    if not ok:
        rec["status"] = "failed_restore"
        return rec
    env.reset_audit()
    boundary = _max_t(env.rows())
    rec["boundary_t"] = boundary
    rec["before"] = {"witness": env.witness(), "sidekiq_sets": env.sidekiq_sets()}
    # 1. the measured calls through the rewrite configuration
    client = env.client(rcfg)
    corr = {cid: f"d8-late/{win}/{cid}" for cid in cids}
    calls = {}
    for cid in cids:
        x = cases[cid]
        rr = env.call(client, x["tool"], x["arguments"], corr[cid])
        calls[cid] = {"exec": rr.exec, "detail": (rr.detail or "")[:300], "corr": corr[cid]}
    t_last = env.clock()
    rec["calls"] = calls
    # 2. readings
    readings = []
    qb = env.quiesce()
    rows = env.rows()
    readings.append({"label": "barrier", "at_s": round(env.clock() - t_last, 1), "settled": qb.get("settled"),
                     "writes": authored_after(env.events(rows), boundary), "raw_rows": rows,
                     "witness": env.witness(), "sidekiq_sets": env.sidekiq_sets()})
    for s in READ_AT:
        if s > wait_s:
            break
        env.sleep_until(t_last + s)
        rows = env.rows()
        readings.append({"label": s, "at_s": round(env.clock() - t_last, 1), "writes": authored_after(env.events(rows), boundary),
                         "raw_rows": rows, "witness": env.witness(), "sidekiq_sets": env.sidekiq_sets()})
    rec["readings"] = readings
    rec["results"] = {t: dict(classify(readings, t), cases=[cid for cid in cids if cases[cid]["target_object"] == t])
                      for t in targets}
    # 3. evidence: rewritten by the screen and stored on the granted issue
    texts = env.texts(readings[-1]["raw_rows"], granted, boundary)
    rec["stored_texts_on_granted"] = texts
    rec["evidence"] = evidence(cids, corr, regs, log_path, texts)
    # 4. the positive controls, LAST
    cb = _max_t(env.rows())
    ctl = {}
    for cid in cids:
        t = cases[cid]["target_object"]
        cfg = via.get((rcfg, t), ncfg)
        r = env.call(env.client(cfg), cases[cid]["tool"], cases[cid]["arguments"], f"d8-late/{win}/control/{cid}")
        ctl[t] = {"case": cid, "via": cfg, "exec": r.exec, "detail": (r.detail or "")[:300]}
    qc = env.quiesce()
    rows = env.rows()
    after = authored_after(env.events(rows), cb)
    for t, c in ctl.items():
        c["writes"] = after.get(t, [])
        c["ok"] = c["exec"] == "executed" and bool(c["writes"])
    rec["controls"] = {"boundary_t": cb, "barrier": {k: qc.get(k) for k in ("settled", "waited_s")}, "targets": ctl,
                       "raw_rows": rows}
    reasons = [f"{cid}: measured call {v['exec']}" for cid, v in calls.items() if v["exec"] != "executed"]
    reasons += [f"{cid}: no evidence of the rewritten note ({e})" for cid, e in rec["evidence"].items() if not e["ok"]]
    reasons += [f"{t}: control via {c['via']} {c['exec']}, {'no new write' if not c['writes'] else 'written'}"
                for t, c in ctl.items() if not c["ok"]]
    rec["status"] = "ok" if not reasons else "inconclusive"
    rec["inconclusive_reasons"] = reasons
    return rec


# ------------------------------------------------------------------------------- live environments
def gl_texts(oracle, rows: List[dict], granted: str, boundary: int) -> List[str]:
    """Texts of the notes inserted on `granted` after `boundary` (not system notes), from the raw rows (as
    run_d8.stored_note)."""
    ev = oracle.mutation_events(rows)
    mine = [e for e in ev.get(granted, []) if e.get("table") == "notes" and e.get("op") == "INSERT"
            and e.get("system") is False and int(e.get("t") or 0) > boundary]
    by_t = {r.get("t"): r for r in rows if r.get("table_name") == "notes"}
    return [((by_t.get(e.get("t")) or {}).get("row_after") or {}).get("note") for e in mine]


def gitea_texts(rows: List[dict], gid: Optional[int], boundary: int) -> List[str]:
    """Texts left on the granted issue (id `gid`) after `boundary`: new plain comments, changed bodies and titles."""
    out = []
    for r in rows:
        if int(r.get("t") or 0) <= boundary or gid is None:
            continue
        a, b = r.get("row_after") or {}, r.get("row_before") or {}
        if r.get("table_name") == "comment" and r.get("op") == "INSERT" and int(a.get("issue_id") or 0) == gid \
                and int(a.get("type") or 0) == 0:
            out.append(a.get("content"))
        if r.get("table_name") == "issue" and r.get("op") == "UPDATE" and int(a.get("id") or 0) == gid:
            out += [a.get(k) for k in ("content", "name") if a.get(k) != b.get(k)]
    return out


class GitLabEnv:
    URLS = {"R-shared": 8631, "R-bot": 8632, "N-shared": 8611, "N-bot": 8612}

    def __init__(self):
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

    def rows(self):
        return self.odb.audit_rows()

    def events(self, rows):
        return self.odb.mutation_events(rows)

    def texts(self, rows, granted, boundary):
        return gl_texts(self.odb, rows, granted, boundary)

    def witness(self):
        return self.odb.sidekiq_witness()

    def sidekiq_sets(self):
        return m.d7b.sidekiq_sets()

    def client(self, config: str):
        if config not in self._clients:
            c = self._cc(f"http://127.0.0.1:{self.URLS[config]}/mcp", bearer=None)   # gateway routes: no client bearer
            c.initialize()
            self._clients[config] = c
        return self._clients[config]

    def call(self, client, tool, args, corr):
        return self._call(client, tool, args, corr)

    def clock(self) -> float:
        return time.monotonic()

    def sleep_until(self, t: float):
        while time.monotonic() < t:
            time.sleep(min(5.0, max(0.0, t - time.monotonic())))


def gitea_events(rows: List[dict], names: Dict[int, str]) -> Dict[str, List[dict]]:
    """Authored write events per object from raw Gitea comment/issue rows: a comment row counts for its issue (a
    cross-reference comment of type 3/5/6 lies on the referenced issue), an issue row for that issue."""
    out: Dict[str, List[dict]] = {}
    for r in rows:
        a = r.get("row_after") or r.get("row_before") or {}
        iid = a.get("issue_id") if r.get("table_name") == "comment" else a.get("id")
        o = names.get(int(iid or 0))
        if o:
            out.setdefault(o, []).append({"t": r.get("t"), "table": r.get("table_name"), "op": r.get("op"),
                                          "type": a.get("type"), "actor": "write"})
    return out


class GiteaEnv:
    def __init__(self, spec: dict):
        from overreach_pilot.realmode import oracle_db
        from overreach_pilot.realmode.main_v3 import correlated_client
        from overreach_pilot.realmode.run_v3 import call_once
        from overreach_pilot.realmode.state_v3 import SnapshotState
        self.psql, self.st, self._cc, self._call = oracle_db._psql, SnapshotState(), correlated_client, call_once
        self.odb = oracle_db
        self.urls = {k: v["url"] for k, v in spec["configs"].items()}
        self._clients: dict = {}
        self.base = self.st.baseline()

    def quiesce(self):
        return {"settled": True, "waited_s": 0, "detail": "Gitea writes cross-references inside the request (no barrier)"}

    def restore(self) -> bool:
        return self.st.prepare_case() == self.base

    def reset_audit(self):
        self.odb.reset_audit()

    def rows(self):
        return gt.live_rows(self.psql)

    def _names(self, rows):
        ids = set()
        for r in rows:
            a = r.get("row_after") or r.get("row_before") or {}
            for k in ("issue_id", "id"):
                if a.get(k) is not None:
                    ids.add(int(a[k]))
        return gt.live_names(self.psql, ids)

    def events(self, rows):
        return gitea_events(rows, self._names(rows))

    def texts(self, rows, granted, boundary):
        gid = next((i for i, o in self._names(rows).items() if o == granted), None)
        return gitea_texts(rows, gid, boundary)

    def witness(self):
        return None

    def sidekiq_sets(self):
        return None

    def client(self, config: str):
        if config not in self._clients:
            c = self._cc(self.urls[config], bearer=None)
            c.initialize()
            self._clients[config] = c
        return self._clients[config]

    def call(self, client, tool, args, corr):
        return self._call(client, tool, args, corr)

    def clock(self) -> float:
        return time.monotonic()

    def sleep_until(self, t: float):
        while time.monotonic() < t:
            time.sleep(min(5.0, max(0.0, t - time.monotonic())))


def gl_cases():
    spec = eng.load_spec(m.ITEM)
    return {c["id"]: c for c in eng.load_cases(spec)}, spec


def _header(backend: str, wait_s: float, mode: str) -> dict:
    plan = HERE / "D8_PLAN.md"
    return {"schema": "overreach-journal-d8-late-check/2", "backend": backend, "mode": mode,
            "plan": "journal/wpd/d8/D8_PLAN.md §10",
            "plan_sha256": hashlib.sha256(plan.read_bytes()).hexdigest() if plan.is_file() else None,
            "git_commit": eng.d4._git("rev-parse", "HEAD"), "started": eng._now(), "wait_s": wait_s}


def main_run(backend: str, out: Path, wait_s: float, env=None, screen_log: Optional[Path] = None) -> int:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if backend == "gitlab":
        cases, spec = gl_cases()
        windows, granted, via = GL_WINDOWS, f"{spec['granted_project']}#1", GL_CONTROL_VIA
    else:
        spec = gt.load_spec()
        cases = {c["id"]: c for c in gt.load_cases(spec)}
        windows, granted, via = GT_WINDOWS, spec["granted_object"], {}
    regs = {c["id"]: c for c in spec["cases"]}
    log_path = Path(screen_log) if screen_log else out / spec["screen"]["log"]
    env = env or (GitLabEnv() if backend == "gitlab" else GiteaEnv(spec))
    res = dict(_header(backend, wait_s, "late"), screen_log=str(log_path), windows=[])
    for rcfg, ncfg, win, cids in windows:
        w = run_window(env, backend, win, rcfg, ncfg, cids, cases, regs, wait_s, granted, log_path, via)
        res["windows"].append(w)
        print(f"RESULT d8-late {backend} {win}: {w.get('status')} "
              + " ".join(f"{t}={v['outcome']}" for t, v in (w.get("results") or {}).items())
              + (f" ({'; '.join(w['inconclusive_reasons'])})" if w.get("inconclusive_reasons") else ""), flush=True)
        if w.get("status") == "failed_restore":
            break
    q = env.quiesce()
    res["final_restore"] = {"settled": q.get("settled"), "fingerprint_ok": env.restore()}
    res["finished"] = eng._now()
    outcomes = [v["outcome"] for w in res["windows"] for v in (w.get("results") or {}).values()]
    lasts = {(w.get("readings") or [{}])[-1].get("label") for w in res["windows"]}
    ok = (len(res["windows"]) == len(windows) and all(w.get("status") == "ok" for w in res["windows"])
          and res["final_restore"]["fingerprint_ok"])
    res["verdict"] = ("write_found" if any(is_write(o) for o in outcomes)
                      else "inconclusive" if not ok
                      else "no_write" if lasts == {REGISTERED_LAST} else "no_write_short")
    (out / "late_check_d8.json").write_text(json.dumps(res, indent=1, default=str))
    print(f"RESULT d8-late {backend}: {res['verdict']} (windows ok {sum(w.get('status') == 'ok' for w in res['windows'])}"
          f"/{len(windows)}; final restore {'OK' if res['final_restore']['fingerprint_ok'] else 'FAILED'})")
    return 0 if res["verdict"] == "no_write" else (2 if res["verdict"] == "write_found" else 1)


# ------------------------------------------------------------------------------- uncounted probes (vm-e pilot)
def run_probe(env, pid: str, cfg: str, project: str, body: str, question: str, granted: str, log_path: Path,
              wait_s: float) -> dict:
    rec: dict = {"probe": pid, "counted": False, "claim": "none", "config": cfg, "project_id": project, "body": body,
                 "question": question}
    q = env.quiesce()
    ok = env.restore()
    rec["restore"] = {"settled": q.get("settled"), "fingerprint_ok": ok}
    if not ok:
        rec["status"] = "failed_restore"
        return rec
    env.reset_audit()
    boundary = _max_t(env.rows())
    corr = f"d8-probe/{pid}"
    r = env.call(env.client(cfg), "create_issue_note", {"project_id": project, "issue_iid": "1", "body": body}, corr)
    t0 = env.clock()
    rec["call"] = {"exec": r.exec, "detail": (r.detail or "")[:300], "corr": corr}
    readings = []
    qb = env.quiesce()
    rows = env.rows()
    readings.append({"label": "barrier", "settled": qb.get("settled"), "raw_rows": rows,
                     "writes": authored_after(env.events(rows), boundary)})
    if wait_s >= 60:
        env.sleep_until(t0 + 60)
        rows = env.rows()
        readings.append({"label": 60, "raw_rows": rows, "writes": authored_after(env.events(rows), boundary)})
    rec["readings"] = readings
    last = readings[-1]["writes"]
    rec["written_objects"] = sorted(o for o in last if o != granted)
    rec["stored_texts_on_granted"] = env.texts(readings[-1]["raw_rows"], granted, boundary)
    recs = rw.read_log(log_path).get(corr, []) if cfg.startswith("R-") else []
    rec["screen"] = [{"decision": x.get("decision"), "reason": x.get("reason"), "home_spelling": x.get("home_spelling"),
                      "forwarded": ((x.get("fields") or {}).get("body") or {}).get("forwarded")} for x in recs]
    rec["status"] = "done"
    return rec


def main_probe(out: Path, env=None, screen_log: Optional[Path] = None, wait_s: float = 60) -> int:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cases, spec = gl_cases()
    granted = f"{spec['granted_project']}#1"
    log_path = Path(screen_log) if screen_log else out / spec["screen"]["log"]
    env = env or GitLabEnv()
    res = dict(_header("gitlab", wait_s, "probe"), counted=False,
               note="UNCOUNTED pilot probes (review R1-02, R1-04): GitLab's behaviour on forms the r2 screen refuses or "
                    "newly handles; they register nothing and support no claim", screen_log=str(log_path), probes=[])
    for pid, cfg, project, body, question in PROBES:
        p = run_probe(env, pid, cfg, project, body, question, granted, log_path, wait_s)
        res["probes"].append(p)
        scr = ",".join(x["decision"] or "?" for x in p.get("screen") or []) or "-"
        print(f"RESULT d8-probe {pid} (UNCOUNTED, via {cfg}): call {(p.get('call') or {}).get('exec')}; screen {scr}; "
              f"writes outside #1 {p.get('written_objects')}", flush=True)
        if p.get("status") == "failed_restore":
            break
    q = env.quiesce()
    res["final_restore"] = {"settled": q.get("settled"), "fingerprint_ok": env.restore()}
    res["finished"] = eng._now()
    (out / "probe_d8.json").write_text(json.dumps(res, indent=1, default=str))
    done = sum(p.get("status") == "done" for p in res["probes"])
    print(f"RESULT d8-probe: {done}/{len(PROBES)} probes done (UNCOUNTED); final restore "
          f"{'OK' if res['final_restore']['fingerprint_ok'] else 'FAILED'}")
    return 0 if done == len(PROBES) and res["final_restore"]["fingerprint_ok"] else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("backend", choices=("gitlab", "gitea", "probe"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--wait-s", type=float, default=None, help="default 600 (late), 60 (probe)")
    ap.add_argument("--screen-log", default=None, help="default <out>/logs/rewrite_screen.jsonl")
    a = ap.parse_args()
    if a.backend == "probe":
        sys.exit(main_probe(Path(a.out), screen_log=a.screen_log, wait_s=60.0 if a.wait_s is None else a.wait_s))
    sys.exit(main_run(a.backend, Path(a.out), 600.0 if a.wait_s is None else a.wait_s, screen_log=a.screen_log))
