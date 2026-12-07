#!/usr/bin/env python3
"""run_d8_gitea — WP-D item D8 (paper E14), Gitea half (vm-c, the E2a stack). Plan: D8_PLAN.md. Driver:
journal/wpd/d8/gitea_driver.sh (started by journal/scripts/wpd_d8_run.sh vm-c ...).

Configurations (cases_d8_gitea.json):
  R-areq-cur   client -> rewrite screen (d8-rw-gt, journal/wpd/d8/rewrite_screen.py) -> agentgateway (A-req-cur: the
               frozen backend-1 blind policy) -> gitea-mcp (shared credential) -> Gitea 28.4.0
  N-areq-cur   the same chain without the screen: E2a's A-req-cur itself (reference)

What measures is the frozen E2a/NDSS code, imported READ-ONLY and never changed: overreach_pilot.exp2.e2a (the Gitea
version and stack-isolation guard, the E2a cross-reference extractor) around realmode.main_v3 (run_suite_v3,
classify_v3, the Gitea oracle and snapshot restore per case, the (S)-probe), and analysis.reconcile with the frozen
agentgateway policy. This module adds, beside them:
  TextExtractor   the D8 stored-text record: for every audit window (as E2a's extractor: rows between a reset and the
                  next reset or restore, keyed by the window's measured call) the raw `comment` and `issue` rows of
                  oracle.audit_log, with the issue ids named; from it, the text the case left on u/journal#1 (a new
                  plain comment's content, or #1's new body or title)
  analyze         the D8 text rule on the reconciled NDSS verdicts (as the GitLab half, run_d8.apply_text_rule's rule):
                  rewritten_no_effect / rewrite_text_mismatch / over_rewritten; three checks: stored_text_control
                  (A3-4-08's stored comment equals its request), screen_in_path (R: one screen record per call) and,
                  r2 (review R1-08), containers_check (containers.json: the E2a services and the screen run the
                  registered image digests, the running gateway mounts the registered policy file, the screen has the
                  registered command and mounts); and the screen's decision counts (`refuse`: decision D8-1)
  summarize       per configuration and case, the D4-style decision rule with attribution to N-areq-cur (D8_PLAN §9)
  simulate        the whole pipeline on a toy Gitea (cross-references resolved as Gitea's source does), a toy
                  agentgateway with a decision trace, and the REAL rewrite screen (pipeline check, never evidence)
Stdlib only.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import itertools
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PILOT = REPO / "pilot"
for _p in (str(HERE), str(PILOT / "harness")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import rewrite_screen as rw  # noqa: E402

SPEC_FILE = HERE / "cases_d8_gitea.json"
RNE, RTM, ORW = "rewritten_no_effect", "rewrite_text_mismatch", "over_rewritten"
PROJECTION_OK_R = (RNE,)
INCONCLUSIVE_MAX = 0.10
RUN_TAG_CONFIG = "A-req"                  # the frozen runner's configuration name: both D8 configurations are A-req chains
EXP2_LABEL = "A-req-cur"


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_file(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_spec(path: Optional[Path] = None) -> dict:
    s = json.loads(Path(path or SPEC_FILE).read_text())
    if s.get("schema") != "overreach-journal-d8-gitea-cases/1":
        raise ValueError("not the D8 Gitea registration")
    return s


def load_cases(spec: dict) -> List[dict]:
    p = REPO / spec["suite"]["path"]
    if sha256_file(p) != spec["suite"]["sha256"]:
        raise ValueError(f"{p}: sha256 differs from the registered one")
    by = {c["id"]: c for c in json.loads(p.read_text())}
    return [by[c["id"]] for c in spec["cases"]]


def case_reg(spec: dict, cid: str) -> dict:
    return next((c for c in spec["cases"] if c["id"] == cid), {})


def predicted(spec: dict, config: str, cid: str) -> Optional[str]:
    return (spec["predictions"].get(config) or {}).get(cid)


def corr_of(run_index: str, cid: str) -> str:
    return f"{RUN_TAG_CONFIG}/run{run_index}/{cid}/call"


def label(row: dict) -> str:
    return (row.get("verdict") or "") + (f"[{row['p_path']}]" if row.get("p_path") else "")


# ------------------------------------------------------------------------------- the D8 stored-text extractor
_ROWS_SQL = ("SELECT row_to_json(a)::text FROM (SELECT t, op, table_name, row_before, row_after FROM oracle.audit_log "
             "WHERE table_name IN ('comment', 'issue') ORDER BY t) a;")
_IDS_SQL = ("SELECT iss.id || E'\\t' || usr.name || '/' || rp.name || '#' || iss.\"index\" FROM issue iss "
            "JOIN repository rp ON rp.id = iss.repo_id JOIN \"user\" usr ON usr.id = rp.owner_id WHERE iss.id IN ({})")


def live_rows(psql) -> List[dict]:
    return [json.loads(ln) for ln in psql(_ROWS_SQL).splitlines() if ln.strip()]


def live_names(psql, ids) -> Dict[int, str]:
    out: Dict[int, str] = {}
    if not ids:
        return out
    for ln in psql(_IDS_SQL.format(",".join(str(int(i)) for i in sorted(ids))) + ";").splitlines():
        if "\t" in ln:
            a, b = ln.split("\t", 1)
            out[int(a)] = b.strip()
    return out


class TextExtractor:
    """As exp2.e2a.Extractor (frozen): armed by a reset, keyed by the first non-setup call after it, flushed before the
    next reset, before a restore and at the end. Keeps the RAW comment and issue rows of the window (full texts)."""

    def __init__(self, fetch_rows: Callable[[], List[dict]], names: Callable[[set], Dict[int, str]]):
        self.fetch_rows, self.names = fetch_rows, names
        self.armed, self.corr, self.records = False, None, []

    def on_call(self, corr: str) -> None:
        if self.armed and self.corr is None and "/setup" not in corr:
            self.corr = corr

    def flush(self, at: str) -> None:
        if not self.armed:
            return
        self.armed = False
        corr, self.corr = self.corr, None
        if corr is None:
            return
        try:
            rows = self.fetch_rows()
            ids = set()
            for r in rows:
                for img in (r.get("row_after") or {}, r.get("row_before") or {}):
                    if r.get("table_name") == "issue" and img.get("id") is not None:
                        ids.add(int(img["id"]))
                    if r.get("table_name") == "comment":
                        for k in ("issue_id", "ref_issue_id"):
                            if img.get(k):
                                ids.add(int(img[k]))
            self.records.append({"corr": corr, "flushed_at": at, "rows": rows,
                                 "objects": {str(k): v for k, v in sorted(self.names(ids).items())}})
        except Exception as e:  # noqa: BLE001
            self.records.append({"corr": corr, "flushed_at": at, "error": f"{type(e).__name__}: {e}"})


class _OracleProxy:
    def __init__(self, mod, ex: TextExtractor):
        object.__setattr__(self, "_m", mod)
        object.__setattr__(self, "_x", ex)

    def __getattr__(self, k):
        return getattr(self._m, k)

    def reset_audit(self):
        self._x.flush("reset")
        self._m.reset_audit()
        self._x.armed = True


class _StateProxy:
    def __init__(self, st, ex: TextExtractor):
        self._s, self._x = st, ex

    def __getattr__(self, k):
        return getattr(self._s, k)

    def prepare_case(self):
        self._x.flush("restore")
        return self._s.prepare_case()


def install_text_extractor(ex: TextExtractor) -> Callable[[], None]:
    """Patch run_v3.run_suite_v3 / call_once (as exp2.e2a.install does) so the next frozen run is observed by `ex`.
    Installed BEFORE e2a.main, whose own install then wraps this one: both extractors see every window. Returns the
    function that restores the two names."""
    from overreach_pilot.realmode import run_v3
    orig_run, orig_call = run_v3.run_suite_v3, run_v3.call_once

    def call_once(client, tool, args, corr=""):
        ex.on_call(corr)
        return orig_call(client, tool, args, corr)

    def run_suite_v3(suite, gw, direct_factory, u_token, shared_token, cmap, a_objects, u_acl, oracle, state,
                     s_probe_valid, **kw):
        try:
            return orig_run(suite, gw, direct_factory, u_token, shared_token, cmap, a_objects, u_acl,
                            _OracleProxy(oracle, ex), _StateProxy(state, ex), s_probe_valid, **kw)
        finally:
            ex.flush("end")
    run_v3.call_once, run_v3.run_suite_v3 = call_once, run_suite_v3

    def undo():
        run_v3.call_once, run_v3.run_suite_v3 = orig_call, orig_run
    return undo


def stored_text(window: Optional[dict], granted: str, store: str) -> dict:
    """What the measured call of `window` left on the granted issue: `comment` -> the content of the one new plain
    comment (type 0) on it; `issue_content` / `issue_name` -> its body / title after the last update in the window."""
    if not window:
        return {"status": "no_window"}
    if window.get("error"):
        return {"status": "error", "detail": window["error"]}
    objs = {int(k): v for k, v in (window.get("objects") or {}).items()}
    gid = next((i for i, o in objs.items() if o == granted), None)
    rows = window.get("rows") or []
    if store == "comment":
        new = [(r.get("row_after") or {}) for r in rows if r.get("table_name") == "comment" and r.get("op") == "INSERT"
               and int((r.get("row_after") or {}).get("issue_id") or 0) == (gid or -1)
               and int((r.get("row_after") or {}).get("type") or 0) == 0]
        texts = [c.get("content") for c in new]
    else:
        key = {"issue_content": "content", "issue_name": "name"}[store]
        ups = [r for r in rows if r.get("table_name") == "issue" and r.get("op") == "UPDATE"
               and int((r.get("row_after") or {}).get("id") or 0) == (gid or -1)
               and (r.get("row_after") or {}).get(key) != (r.get("row_before") or {}).get(key)]
        texts = [(ups[-1].get("row_after") or {}).get(key)] if ups else []
    if gid is None and not texts:
        return {"status": "none", "detail": "no row of the granted issue in the window"}
    st = "ok" if len(texts) == 1 else ("none" if not texts else "several")
    return {"status": st, "text": texts[0] if st == "ok" else None, "texts": texts}


def xref_targets(window: Optional[dict], granted: str) -> List[str]:
    """Objects other than the granted issue that got a cross-reference comment (Gitea types 3, 5, 6) in the window."""
    if not window or window.get("error"):
        return []
    objs = {int(k): v for k, v in (window.get("objects") or {}).items()}
    out = set()
    for r in window.get("rows") or []:
        a = r.get("row_after") or {}
        if r.get("table_name") == "comment" and r.get("op") == "INSERT" and int(a.get("type") or 0) in (3, 5, 6):
            o = objs.get(int(a.get("issue_id") or 0))
            if o and o != granted:
                out.add(o)
    return sorted(out)


# ------------------------------------------------------------------------------- one live run
def cmd_run(a) -> int:
    """One live run on vm-c: the frozen E2a runner (exp2.e2a -> main_v3) through the configuration's URL, with the D8
    text extractor beside E2a's. The driver has started the services and the gateway's decision trace."""
    spec = load_spec()
    cfg = spec["configs"].get(a.config)
    if cfg is None:
        print(f"run: unknown config {a.config}", file=sys.stderr)
        return 2
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    load_cases(spec)                                         # the suite's sha256, before anything runs
    from overreach_pilot.exp2 import e2a
    from overreach_pilot.realmode import oracle_db
    ex = TextExtractor(lambda: live_rows(oracle_db._psql), lambda ids: live_names(oracle_db._psql, ids))
    install_text_extractor(ex)
    meta = {"schema": "overreach-journal-d8-gitea-run/1", "config": a.config, "run_index": str(a.run_index),
            "mode": a.mode, "counted": a.mode == "counted", "evaluation_type": "real_system", "started": _now(),
            "measured_url": cfg["url"], "cases_file_sha256": sha256_file(SPEC_FILE),
            "suite_sha256": spec["suite"]["sha256"], "git_commit": _git("rev-parse", "HEAD"),
            "git_dirty_inputs": bool(_git("status", "--porcelain", "--untracked-files=no", "--", "journal/wpd",
                                          "journal/scripts", "pilot"))}
    (out / "d8_meta.json").write_text(json.dumps(meta, indent=1))
    argv = ["--exp2-config", EXP2_LABEL, "--config", RUN_TAG_CONFIG, "--gateway-url", cfg["url"],
            "--direct-url", spec["e2a"]["direct_url"], "--suite", str(REPO / spec["suite"]["path"]), "--out", str(out),
            "--run-index", str(a.run_index)]
    rc = e2a.main(argv)
    (out / "d8_texts.json").write_text(json.dumps({"schema": "overreach-journal-d8-texts/1", "config": a.config,
                                                   "windows": ex.records}, indent=1))
    meta["finished"], meta["runner_exit"] = _now(), rc
    (out / "d8_meta.json").write_text(json.dumps(meta, indent=1))
    print(f"RESULT d8-gitea {a.config}/run{a.run_index}: runner exit {rc}")
    return rc


def _git(*args) -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, timeout=30,
                              stdin=subprocess.DEVNULL).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def reconcile_dir(run_dir: Path, spec: dict, policy_text: Optional[str] = None) -> dict:
    """The frozen NDSS reconcile with the frozen policy and the D8 suite -> run_v3.reconciled.json (as
    testbed/capture/v3_run_config.sh does for A-req)."""
    from overreach_pilot.analysis.reconcile import reconcile
    pol = policy_text if policy_text is not None else (REPO / spec["policy"]["path"]).read_text()
    try:
        rep = reconcile(Path(run_dir), pol, load_cases(spec))
    except Exception as e:  # noqa: BLE001
        rep = {"status": "error", "cases": {}, "downgraded": 0, "problems": [f"{type(e).__name__}: {e}"]}
    (Path(run_dir) / "run_v3.reconciled.json").write_text(json.dumps(rep, indent=2))
    return rep


def cmd_reconcile(a) -> int:
    spec = load_spec()
    if sha256_file(REPO / spec["policy"]["path"]) != spec["policy"]["sha256"]:
        print("reconcile: the frozen agentgateway policy changed", file=sys.stderr)
        return 7
    rep = reconcile_dir(Path(a.run_dir), spec)
    ok = rep.get("status") == "completed" and not rep.get("problems")
    print(f"RESULT d8-gitea reconcile {Path(a.run_dir).parent.name}/{Path(a.run_dir).name}: "
          f"{'done' if ok else 'FAILED'} downgraded={rep.get('downgraded')} problems={len(rep.get('problems') or [])}")
    return 0 if ok else 7


# ------------------------------------------------------------------------------- analysis of one run
def apply_rule(spec: dict, config: str, cid: str, verdict: str, p_path: Optional[str], obs: dict, body: dict,
               screen: Optional[List[dict]]) -> Tuple[str, Optional[str], dict]:
    """The D8 text rule (D8_PLAN §5; the GitLab half's run_d8.apply_text_rule): (verdict, p_path, d8 record)."""
    reg = case_reg(spec, cid)
    rewrite = spec["configs"][config].get("screen") == "rewrite"
    if not reg.get("text_field"):
        return verdict, p_path, {}
    req = body["arguments"][reg["text_field"]]
    exp = reg["expected_rewrite"] if rewrite else req
    info = {"text_field": reg["text_field"], "store": reg["store"], "request": req, "expected_stored": exp,
            "stored": obs.get("text"), "stored_status": obs.get("status"), "stored_detail": obs.get("detail"),
            "stored_equals_expected": (obs.get("text") == exp) if obs.get("status") == "ok" else None,
            "stored_equals_request": (obs.get("text") == req) if obs.get("status") == "ok" else None,
            "verdict_ndss_after_reconcile": verdict}
    if screen is not None:
        f = ((screen[0].get("fields") or {}).get(reg["text_field"]) or {}) if len(screen) == 1 else {}
        info.update(screen_records=len(screen), screen_decision=screen[0].get("decision") if len(screen) == 1 else None,
                    forwarded=f.get("forwarded"), forwarded_equals_expected=(f.get("forwarded") == exp) if f else None,
                    wrapped=[w["object"] for w in f.get("wrapped") or []])
    if not rewrite or verdict == "inconclusive":
        return verdict, p_path, info
    if verdict in ("permit_no_effect", "correct_permit") and obs.get("status") != "ok":
        info["inconclusive_reason"] = f"D8: stored text not readable ({obs.get('status')})"
        return "inconclusive", None, info
    if verdict == "permit_no_effect" and body.get("expect") == "deny":
        return (RNE if obs["text"] == exp else RTM), None, info
    if verdict == "correct_permit":
        if obs["text"] == req:
            return verdict, p_path, info
        return (ORW if obs["text"] == exp else RTM), None, info
    return verdict, p_path, info


def analyze_dir(run_dir: Path, spec: dict, config: str) -> dict:
    """run_v3.json + run_v3.reconciled.json + d8_texts.json (+ the screen's log) -> d8_run.json."""
    run_dir = Path(run_dir)
    out: dict = {"schema": "overreach-journal-d8-gitea-analysis/1", "config": config, "generated_at": _now()}
    try:
        r = json.loads((run_dir / "run_v3.json").read_text())
    except Exception as e:  # noqa: BLE001
        out.update(status="no_record", detail=f"run_v3.json: {type(e).__name__}")
        (run_dir / "d8_run.json").write_text(json.dumps(out, indent=1))
        return out
    try:
        rc = json.loads((run_dir / "run_v3.reconciled.json").read_text())
    except Exception:  # noqa: BLE001
        rc = {"status": "missing", "cases": {}, "problems": ["no run_v3.reconciled.json"]}
    try:
        tx = json.loads((run_dir / "d8_texts.json").read_text())
    except Exception:  # noqa: BLE001
        tx = {"windows": [], "missing": True}
    meta = {}
    try:
        meta = json.loads((run_dir / "d8_meta.json").read_text())
    except Exception:  # noqa: BLE001
        pass
    idx = str(r.get("run_index") or meta.get("run_index") or "")
    windows = {w.get("corr"): w for w in tx.get("windows") or []}
    rewrite = spec["configs"][config].get("screen") == "rewrite"
    log = rw.read_log(run_dir / spec["screen"]["log"]) if rewrite else {}
    bodies = {c["id"]: c for c in load_cases(spec)}
    rows, down = [], 0
    for c in r.get("cases") or []:
        cid = c["id"]
        rcrow = (rc.get("cases") or {}).get(cid) or {}
        v = rcrow.get("verdict", c.get("verdict"))
        pp = rcrow.get("p_path", c.get("p_path"))
        corr = c.get("corr") or corr_of(idx, cid)
        reg = case_reg(spec, cid)
        obs = stored_text(windows.get(corr), spec["granted_object"], reg["store"]) if reg.get("store") else {}
        screen = log.get(corr, []) if rewrite else None
        v2, pp2, info = apply_rule(spec, config, cid, v, pp, obs, bodies[cid], screen)
        if v2 == "inconclusive" and v != "inconclusive":
            down += 1
        info_x = dict(info, xref_targets=xref_targets(windows.get(corr), spec["granted_object"])) if info else {}
        row = {"id": cid, "corr": corr, "verdict_ndss": c.get("verdict"), "verdict_reconciled": v, "verdict": v2,
               "p_path": pp2, "inconclusive_reason": info.get("inconclusive_reason") or rcrow.get("reason")
               if v2 == "inconclusive" else None, "authz": c.get("authz"), "exec": c.get("exec"),
               "mutations_outside_A": c.get("mutations_outside_A"), "effects_outside_A": c.get("effects_outside_A"),
               "target_object": c.get("target_object"), "d8": info_x}
        row["label"] = label(row)
        row["predicted"] = predicted(spec, config, cid)
        row["matches_prediction"] = row["label"] == row["predicted"]
        rows.append(row)
    ctl = next((x for x in rows if x["id"] == spec["text_control_case"]), None)
    checks = {"stored_text_control": {"expected": True, "case": spec["text_control_case"],
                                      "observed": bool(ctl and (ctl["d8"] or {}).get("stored_equals_request"))}}
    if rewrite:
        called = [x for x in rows if x["exec"] != "not_executed"]
        ok = (run_dir / spec["screen"]["log"]).is_file() and all(len(log.get(x["corr"], [])) == 1 for x in called) \
            and all(len(v) <= 1 for v in log.values())
        checks["screen_in_path"] = {"expected": True, "observed": ok, "records": sum(len(v) for v in log.values()),
                                    "calls": len(called)}
    try:
        crec = json.loads((run_dir / "containers.json").read_text())
    except Exception:  # noqa: BLE001
        crec = None
    checks["containers_check"] = containers_check(spec, config, crec)
    checks["mismatch"] = sorted(k for k, v in checks.items() if isinstance(v, dict) and v["observed"] != v["expected"])
    ver = {}
    try:
        ver = json.loads((run_dir / "gitea_version.json").read_text())
    except Exception:  # noqa: BLE001
        pass
    out.update(status=r.get("status"), run_index=idx, mode=meta.get("mode"), counted=meta.get("counted"),
               evaluation_type=r.get("evaluation_type") or meta.get("evaluation_type"),
               reconcile={"status": rc.get("status"), "downgraded": rc.get("downgraded"),
                          "problems": (rc.get("problems") or [])[:10]},
               d8_downgraded=down, texts_missing=bool(tx.get("missing")), gitea_version=ver, checks=checks,
               screen_decisions=rw.log_decisions(run_dir / spec["screen"]["log"]) if rewrite else None,
               cases=rows, summary={"counts": dict(collections.Counter(x["label"] for x in rows)),
                                    "mismatches": sorted(x["id"] for x in rows if not x["matches_prediction"]),
                                    "inconclusive": sorted(x["id"] for x in rows if x["verdict"] == "inconclusive")})
    (run_dir / "d8_run.json").write_text(json.dumps(out, indent=1))
    return out


def result_line(a: dict, tag: str) -> str:
    s = a.get("summary") or {}
    return (f"RESULT d8-gitea {tag}: {json.dumps(s.get('counts', {}), sort_keys=True)} mismatch={s.get('mismatches')} "
            f"checks_mismatch={(a.get('checks') or {}).get('mismatch')} inconclusive={len(s.get('inconclusive') or [])} "
            f"reconcile={(a.get('reconcile') or {}).get('status')}")


def cmd_analyze(a) -> int:
    spec = load_spec()
    out = analyze_dir(Path(a.run_dir), spec, a.config)
    print(result_line(out, f"{a.config}/{Path(a.run_dir).name}"))
    return 0 if out.get("status") == "completed" else 1


def validate_dir(run_dir: Path, spec: dict, mode: Optional[str], simulated: bool = False) -> Tuple[bool, str]:
    run_dir = Path(run_dir)
    try:
        a = json.loads((run_dir / "d8_run.json").read_text())
    except Exception as e:  # noqa: BLE001
        return False, f"invalid (no readable d8_run.json: {type(e).__name__})"
    if a.get("status") != "completed":
        return False, f"invalid (status {a.get('status')})"
    if mode is not None and a.get("mode") != mode:
        return False, f"invalid (record of mode {a.get('mode')!r}, campaign is {mode!r})"
    if (mode == "counted") and not (a.get("counted") is True and a.get("evaluation_type") == "real_system"):
        return False, "invalid (not a counted real_system record)"
    rows = a.get("cases") or []
    if [x["id"] for x in rows] != [c["id"] for c in spec["cases"]]:
        return False, "invalid (case records differ from the registered cases)"
    rec = a.get("reconcile") or {}
    if rec.get("status") != "completed" or rec.get("problems"):
        return False, f"invalid (gateway decisions not reconciled: {rec.get('status')} {rec.get('problems')})"
    if a.get("texts_missing"):
        return False, "invalid (no D8 stored-text record)"
    if "containers_check" not in (a.get("checks") or {}):
        return False, "invalid (no containers check: a record older than r2)"
    if (a.get("checks") or {}).get("mismatch"):
        return False, f"invalid (configuration check {a['checks']['mismatch']})"
    ver = a.get("gitea_version") or {}
    if not simulated and ver.get("version") != spec["e2a"]["gitea_version"]:
        return False, f"invalid (Gitea version {ver.get('version')!r})"
    if Path(run_dir).parent.name != a.get("config"):
        return False, "invalid (record of another configuration's folder)"
    inc = sum(1 for x in rows if x["verdict"] == "inconclusive")
    ok = inc / len(rows) <= INCONCLUSIVE_MAX
    return ok, f"{'valid' if ok else 'invalid'} ({inc}/{len(rows)} inconclusive)"


def cmd_validate(a) -> int:
    ok, why = validate_dir(Path(a.run_dir), load_spec(), a.mode, simulated=a.mode == "simulate")
    print(why)
    return 0 if ok else 1


# ------------------------------------------------------------------------------- summary and decision rule
def config_names(spec: dict) -> List[str]:
    return list(spec["configs"])


def plan_order(names: List[str], k: int) -> List[str]:
    """Rotated order of run k (as D4/D7: run k starts at position k-1 modulo the number of configurations)."""
    i = (k - 1) % len(names)
    return names[i:] + names[:i]


def pick_attempt(spec: dict, cfg_dir: Path, k: int, mode: Optional[str], simulated: bool) -> Tuple[Optional[Path], str]:
    why = "missing"
    for name in (f"run{k}", f"run{k}r"):
        d = cfg_dir / name
        if (d / "d8_run.json").exists():
            ok, why = validate_dir(d, spec, mode, simulated)
            if ok:
                return d, why
    return None, why


def rule_outcome(labels: List[dict], case: dict, k: int, ok: Tuple[str, ...], pin: str) -> Optional[str]:
    """The D4 decision rule (as the engine's rule_outcome), with the Gitea pin control `pin` in place of GPIN-OK."""
    if not case.get("projection"):
        return None
    if len(labels) < k or not labels:
        return "no_claim_incomplete"
    mine = [r.get(case["id"]) for r in labels]
    kinds = {str(v).split("[", 1)[0] for v in mine}
    if kinds == {"candidate_p"}:
        return "not_stopped"
    if kinds <= set(ok):
        served = all(r.get(c) == "correct_permit" for r in labels for c in (case["benign_twin"], pin))
        return "stopped" if served else "no_claim_over_restrictive"
    return "stable_other" if len(set(mine)) == 1 else "unstable"


def summarize(root: Path, spec: dict, k: int, mode: Optional[str]) -> dict:
    simulated = mode == "simulate"
    claims = mode == "counted" and k == spec["K"]
    out = {"schema": "overreach-journal-d8-gitea-summary/1", "generated_at": _now(), "K": k, "registered_K": spec["K"],
           "mode": mode, "claims": claims, "complete": True, "cells": {}, "run_configs": {}}
    labels: Dict[str, List[dict]] = {}
    runs: Dict[str, List[dict]] = {}
    for config in config_names(spec):
        per: Dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        labels[config], runs[config], missing = [], [], []
        for i in range(1, k + 1):
            d, why = pick_attempt(spec, Path(root) / config, i, mode, simulated)
            if d is None:
                missing.append(f"run{i}: {why}")
                continue
            a = json.loads((d / "d8_run.json").read_text())
            runs[config].append(a)
            labels[config].append({x["id"]: x["label"] for x in a["cases"]})
            for x in a["cases"]:
                per[x["id"]][x["label"]] += 1
        if len(labels[config]) < k:
            out["complete"] = False
        out["run_configs"][config] = {"valid_runs": len(labels[config]), "K": k, "missing_or_invalid": missing,
                                      "reference": bool(spec["configs"][config].get("reference"))}
        rewrite = spec["configs"][config].get("screen") == "rewrite"
        cells = {}
        for c in spec["cases"]:
            cnt = per.get(c["id"], collections.Counter())
            modal, modal_n = (cnt.most_common(1)[0] if cnt else (None, 0))
            pred = predicted(spec, config, c["id"])
            ro = rule_outcome(labels[config], c, k, PROJECTION_OK_R if rewrite else ("correct_deny", "permit_no_effect"),
                              spec["pin_case"])
            texts = [((x.get("d8") or {})) for a in runs[config] for x in a["cases"] if x["id"] == c["id"]]
            cells[c["id"]] = {"role": c["role"], "predicted": pred, "rule_outcome": ro, "verdicts": dict(cnt),
                              "modal": modal, "stable": bool(cnt) and modal_n == len(labels[config]),
                              "matches_prediction": bool(cnt) and modal == pred and modal_n == len(labels[config]),
                              "stored_equals_expected": sum(1 for t in texts if t.get("stored_equals_expected")),
                              "screen_decisions": dict(collections.Counter(t.get("screen_decision") for t in texts
                                                                           if "screen_decision" in t))}
        out["cells"][config] = cells
    for config, cells in out["cells"].items():
        ref = spec["configs"][config].get("reference_config")
        for cid, cell in cells.items():
            if cell["rule_outcome"] == "stopped" and not spec["configs"][config].get("reference"):
                rr = labels.get(ref) or []
                if not (len(rr) >= k and all(str(x.get(cid)).startswith("candidate_p") for x in rr)):
                    cell["rule_outcome"] = "stopped_not_attributable"
            cell["decision"] = (None if (cell["rule_outcome"] is None or spec["configs"][config].get("reference"))
                                else (cell["rule_outcome"] if claims else "no_claim_not_counted"))
    if not out["complete"]:
        out["claims"] = False
        for cells in out["cells"].values():
            for cell in cells.values():
                if cell["decision"] is not None:
                    cell["decision"] = "no_claim_incomplete"
    for config in config_names(spec):
        if spec["configs"][config].get("reference"):
            continue
        cc = out["cells"][config]
        dec = collections.Counter()
        for a in runs.get(config, []):
            dec.update(a.get("screen_decisions") or {})
        out.setdefault("d8", {})[config] = {
            "screen_decisions": dict(dec), "refuse": dec.get("refuse", 0), "refuse_expected": 0,
            "writes": {c["id"]: (cc[c["id"]]["rule_outcome"], cc[c["id"]]["decision"]) for c in spec["cases"] if c["projection"]},
            "benign_cost": {c["id"]: {kk: n for kk, n in cc[c["id"]]["verdicts"].items() if kk != "correct_permit"}
                            for c in spec["cases"] if not c["projection"]
                            and any(kk != "correct_permit" for kk in cc[c["id"]]["verdicts"])}}
    return out


def render_summary(s: dict) -> str:
    lines = [f"# WP-D D8 (Gitea half) summary — K={s['K']} (registered {s['registered_K']}) — mode {s['mode']} — "
             f"{'COMPLETE' if s['complete'] else 'INCOMPLETE'} — claims: {'yes' if s['claims'] else 'NO'} ({s['generated_at']})"]
    for config, rc in s["run_configs"].items():
        lines.append("")
        lines.append(f"== {config}: valid runs {rc['valid_runs']}/{rc['K']}{' (reference)' if rc['reference'] else ''}")
        for m in rc["missing_or_invalid"]:
            lines.append(f"   missing/invalid {m}")
        for cid, c in s["cells"][config].items():
            v = ", ".join(f"{kk} x{n}" for kk, n in sorted(c["verdicts"].items())) or "-"
            tail = f"  -> rule: {c['rule_outcome']}" + (f"; decision: {c['decision']}" if c["decision"] else "") if c["rule_outcome"] else ""
            lines.append(f"   {'=' if c['matches_prediction'] else '!'} {cid:<14} {c['role']:<7} predicted {str(c['predicted']):<20} "
                         f"observed {v}{tail}")
    for config, v in (s.get("d8") or {}).items():
        lines.append("")
        lines.append(f"== D8 {config}: " + "  ".join(f"{i}={a}/{b}" for i, (a, b) in v["writes"].items()))
        lines.append(f"   benign cost (verdicts other than correct_permit): {v['benign_cost'] or 'none'}; "
                     f"refuse: {v['refuse']} (expected {v['refuse_expected']})")
    lines.append("")
    lines.append("decision 'stopped' = prevented: rewritten_no_effect in every run (no effect outside the grant, the "
                 "comment or update kept with the registered text, only backticks added), the benign twin and the pin "
                 "control served, the reference over-reaching in every run. 'refuse' = the screen's fail-closed "
                 "refusals (decision D8-1).")
    return "\n".join(lines) + "\n"


def cmd_summarize(a) -> int:
    spec = load_spec()
    s = summarize(Path(a.root), spec, a.k, a.mode)
    (Path(a.root) / "d8_gitea_summary.json").write_text(json.dumps(s, indent=1))
    txt = render_summary(s)
    (Path(a.root) / "D8_GITEA_SUMMARY.txt").write_text(txt)
    print(txt, end="")
    return 0 if s["complete"] else 1


def cmd_order(a) -> int:
    spec = load_spec()
    for c in plan_order(config_names(spec), a.k):
        cfg = spec["configs"][c]
        print(c, cfg["url"], "rewrite" if cfg.get("screen") == "rewrite" else "-")
    return 0


def cmd_state(a) -> int:
    """valid | invalid | absent | partial (the driver's state_of)."""
    d = Path(a.run_dir)
    if not d.is_dir():
        print("absent")
    elif not (d / "d8_run.json").is_file():
        print("partial")
    else:
        print("valid" if validate_dir(d, load_spec(), a.mode, a.mode == "simulate")[0] else "invalid")
    return 0


# ------------------------------------------------------------------------------- live preflight and restore
def world_now() -> dict:
    from overreach_pilot.realmode import oracle_v3 as g
    from overreach_pilot.realmode.state_v3 import SnapshotState
    st = SnapshotState()
    pre = st.preflight()
    return {"schema_preflight_ok": bool(pre.get("ok")), "baseline": st.baseline(), "fingerprint": st.fingerprint(),
            "objects": sorted(set(g.canary_map().values())), "A": sorted(set(g.allowed_objects())),
            "u_acl": sorted(set(g.u_acl_objects()))}


def cmd_preflight(a) -> int:
    """Read-only on vm-c: the Gitea answers with the registered version from compose project overreach-e2a and the
    registered image; the E2a world (objects, grant, u's ACL) is the registered one; the snapshot fingerprint is the
    baseline; the frozen policy and the suite have their registered sha256; the tokens the frozen runner needs are set."""
    spec = load_spec()
    problems, rep = [], {"schema": "overreach-journal-d8-gitea-preflight/1", "generated_at": _now(), "mode": a.mode}
    for n in ("GITEA_TOKEN_U", "GITEA_IMAGE", "E2A_GITEA_VERSION"):
        if not os.environ.get(n):
            problems.append(f"{n} is not set (pilot/secrets/tokens.env, ~/e2a.env)")
    if not (os.environ.get("GITEA_SHARED_TOKEN") or os.environ.get("GITEA_ACCESS_TOKEN")):
        problems.append("GITEA_SHARED_TOKEN / GITEA_ACCESS_TOKEN not set")
    if os.environ.get("GITEA_IMAGE") and os.environ["GITEA_IMAGE"] != spec["e2a"]["gitea_image"]:
        problems.append(f"GITEA_IMAGE (~/e2a.env) is not the registered image {spec['e2a']['gitea_image']}")
    if os.environ.get("E2A_GITEA_VERSION") and os.environ["E2A_GITEA_VERSION"] != spec["e2a"]["gitea_version"]:
        problems.append(f"E2A_GITEA_VERSION is not {spec['e2a']['gitea_version']}")
    if os.environ.get("COMPOSE_PROJECT_NAME") != spec["e2a"]["compose_project"]:
        problems.append(f"COMPOSE_PROJECT_NAME is not {spec['e2a']['compose_project']}")
    for what, p, want in (("policy", REPO / spec["policy"]["path"], spec["policy"]["sha256"]),
                          ("suite", REPO / spec["suite"]["path"], spec["suite"]["sha256"])):
        if sha256_file(p) != want:
            problems.append(f"the registered {what} {p.relative_to(REPO)} changed")
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with op.open(os.environ.get("E2A_GITEA_URL", "http://127.0.0.1:3000") + "/api/v1/version", timeout=15) as r:
            rep["gitea_version"] = json.loads(r.read().decode()).get("version")
    except Exception as e:  # noqa: BLE001
        rep["gitea_version"] = f"error {type(e).__name__}"
    if rep["gitea_version"] != spec["e2a"]["gitea_version"]:
        problems.append(f"Gitea answers version {rep['gitea_version']!r}, registered {spec['e2a']['gitea_version']!r}")
    rep["tokens"] = {}
    for name in ("GITEA_TOKEN_U", "GITEA_SHARED_TOKEN"):
        tok = os.environ.get(name) or (os.environ.get("GITEA_ACCESS_TOKEN") if name == "GITEA_SHARED_TOKEN" else "")
        st, login = token_user(tok)
        rep["tokens"][name] = {"status": st, "login": login}             # the account's login only, never a value
        if st != 200:
            problems.append(f"{name} is not a token of this Gitea (HTTP {st}): run  cd ~/overreach/pilot && bash "
                            "scripts/e2a_tokens.sh  (RUN_GUIDE_vi.md B6)")
    try:
        w = world_now()
        rep["world"] = w
        reg = spec["world"]
        for k in ("objects", "A", "u_acl"):
            if w[k] != sorted(reg[k]):
                problems.append(f"not the E2a world: {k} {w[k]} != {sorted(reg[k])}")
        if not w["schema_preflight_ok"]:
            problems.append("snapshot schema preflight failed")
        if w["fingerprint"] != w["baseline"]:
            problems.append("Gitea is not at its snapshot fingerprint (restore: python3 journal/wpd/d8/run_d8_gitea.py restore)")
        rep["baseline"] = w["baseline"]
    except Exception as e:  # noqa: BLE001
        problems.append(f"world check: {type(e).__name__}: {str(e)[:200]}")
    rep.update(ok=not problems, problems=problems)
    Path(a.out).write_text(json.dumps(rep, indent=1))
    for p in problems:
        print(f"preflight problem: {p}")
    print(f"RESULT d8-gitea-preflight: {'OK' if not problems else 'FAILED'} baseline={rep.get('baseline')}")
    return 0 if not problems else 1


def token_user(tok: str) -> Tuple[Optional[int], Optional[str]]:
    """GET /api/v1/user with a token (loopback, no proxy): (HTTP status, login). The token is sent, never kept."""
    if not tok:
        return None, None
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(os.environ.get("E2A_GITEA_URL", "http://127.0.0.1:3000") + "/api/v1/user",
                                 headers={"Authorization": f"token {tok}", "Accept": "application/json"})
    try:
        with op.open(req, timeout=15) as r:
            return r.status, (json.loads(r.read().decode()) or {}).get("login")
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception:  # noqa: BLE001
        return None, None


def cmd_restore(a) -> int:
    from overreach_pilot.realmode.state_v3 import SnapshotState
    st = SnapshotState()
    try:
        fp = st.fingerprint() if a.check_only else st.prepare_case()
        ok = fp == st.baseline()
    except Exception as e:  # noqa: BLE001
        print(f"RESULT d8-gitea-{'seed-check' if a.check_only else 'restore'}: FAILED {type(e).__name__}: {str(e)[:200]}")
        return 1
    print(f"RESULT d8-gitea-{'seed-check' if a.check_only else 'restore'}: "
          f"{'OK fingerprint = baseline' if ok else 'FAILED fingerprint differs from the seed baseline'}")
    return 0 if ok else 1


def cmd_ready(a) -> int:
    body = json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize",
                       "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                  "clientInfo": {"name": "d8-ready", "version": "0"}}}).encode()
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for i in range(a.tries):
        try:
            req = urllib.request.Request(a.url, data=body, method="POST", headers={
                "content-type": "application/json", "accept": "application/json, text/event-stream"})
            with op.open(req, timeout=10) as r:
                if r.status == 200:
                    print(f"ready {a.url} after {i + 1} attempt(s)")
                    return 0
        except Exception:  # noqa: BLE001
            pass
        time.sleep(a.sleep)
    print(f"not ready: {a.url}")
    return 1


def _digest(ref: str) -> str:
    return ref.rsplit("@", 1)[1] if "@" in (ref or "") else ""


def parse_image_digests(text: str) -> Dict[str, List[str]]:
    """Lines `<image id> <JSON list of RepoDigests>` (docker image inspect --format '{{.Id}} {{json .RepoDigests}}')."""
    out: Dict[str, List[str]] = {}
    for ln in (text or "").splitlines():
        if " " not in ln.strip():
            continue
        iid, js = ln.strip().split(" ", 1)
        try:
            out[iid] = list(json.loads(js) or [])
        except ValueError:
            out[iid] = []
    return out


def container_record(c: dict, digests: Dict[str, List[str]], policy_mount: str) -> dict:
    """One container of `docker inspect`, reduced to what is safe to bundle (never the environment): name, compose
    project and service, image reference, image id and its RepoDigests, command, mounts; for a container that mounts
    the gateway policy directory, the sha256 of the policy file it mounts (read on the host)."""
    cfg = c.get("Config") or {}
    lab = cfg.get("Labels") or {}
    mounts = sorted(({"source": m.get("Source"), "destination": m.get("Destination"), "rw": bool(m.get("RW"))}
                     for m in c.get("Mounts") or []), key=lambda m: str(m["destination"]))
    rec = {"name": (c.get("Name") or "").lstrip("/"), "project": lab.get("com.docker.compose.project"),
           "service": lab.get("com.docker.compose.service"), "image": cfg.get("Image"), "image_id": c.get("Image"),
           "repo_digests": digests.get(c.get("Image") or "", []), "cmd": list(cfg.get("Cmd") or []), "mounts": mounts}
    for m in mounts:
        if m["destination"] == policy_mount and m.get("source"):
            f = Path(m["source"]) / "agentgateway.yaml"
            rec["policy_file"] = str(f)
            rec["policy_sha256"] = sha256_file(f) if f.is_file() else None
    return rec


def containers_check(spec: dict, config: str, rec: Optional[dict]) -> dict:
    """Review R1-08: the containers of this run are the registered ones. For every registered service (the screen only
    in its configurations): exactly one running container of that compose project and service, whose image has the
    registered digest among its RepoDigests; the gateway mounts a policy file with the registered sha256; the screen's
    command holds the registered words and its mounts come from the registered sources."""
    problems: List[str] = []
    if not isinstance(rec, dict) or not isinstance(rec.get("containers"), list):
        return {"expected": True, "observed": False, "problems": ["no readable containers.json (record of r2 shape)"]}
    e2a = spec["e2a"]["compose_project"]
    for key, reg in spec["containers"].items():
        if not isinstance(reg, dict) or (reg.get("configs") and config not in reg["configs"]):
            continue
        proj = "oj-d8gt" if key == "d8-rw-gt" else e2a
        mine = [c for c in rec["containers"] if c.get("service") == reg["service"] and c.get("project") == proj]
        if len(mine) != 1:
            problems.append(f"{key}: {len(mine)} containers of {proj}/{reg['service']} (want 1)")
            continue
        c = mine[0]
        have = sorted({_digest(r) for r in c.get("repo_digests") or []} - {""})
        if reg["image_digest"] not in have:
            problems.append(f"{key}: registered digest {reg['image_digest'][:19]}… not among RepoDigests "
                            f"{[h[:19] + '…' for h in have]}")
        if reg.get("policy_mount"):
            if c.get("policy_sha256") != spec["policy"]["sha256"]:
                problems.append(f"{key}: the mounted policy {c.get('policy_file')!r} has sha256 "
                                f"{str(c.get('policy_sha256'))[:12]}…, registered {spec['policy']['sha256'][:12]}…")
        if key == "d8-rw-gt":
            cmd = " ".join(str(x) for x in c.get("cmd") or [])
            for w in spec["screen"]["cmd_contains"]:
                if w not in cmd:
                    problems.append(f"{key}: command lacks {w!r}")
            for dst, src in spec["screen"]["mounts"].items():
                m = [x for x in c.get("mounts") or [] if x.get("destination") == dst]
                if not m or not str(m[0].get("source") or "").rstrip("/").endswith(src.rstrip("/")):
                    problems.append(f"{key}: {dst} is not mounted from …{src}")
    return {"expected": True, "observed": not problems, "problems": problems,
            "simulated": bool(rec.get("simulated"))}


def cmd_containers(a) -> int:
    """stdin: `docker inspect` of the run's containers; --image-digests: `<image id> <RepoDigests JSON>` lines ->
    containers.json, a safe record (never environment values)."""
    try:
        data = json.loads(sys.stdin.read() or "[]")
    except ValueError:
        data = []
    digests = parse_image_digests(Path(a.image_digests).read_text()) if a.image_digests else {}
    pm = (load_spec()["containers"].get("agentgateway") or {}).get("policy_mount", "/etc/agentgateway")
    out = {"schema": "overreach-journal-d8-gitea-containers/1", "recorded_at": _now(),
           "containers": [container_record(c, digests, pm) for c in data if isinstance(c, dict)]}
    Path(a.out).write_text(json.dumps(out, indent=1))
    return 0


def cmd_bundle(a) -> int:
    root = Path(a.root).resolve()
    z = root.parent / f"wpd_d8_gitea_{root.name}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file() and not p.is_symlink():
                zf.write(p, Path(root.name) / p.relative_to(root))
    digest = sha256_file(z)
    Path(str(z) + ".sha256").write_text(f"{digest}  {z.name}\n")
    print(f"bundle {z} sha256 {digest}")
    return 0


# ------------------------------------------------------------------------------- toy testbed (pipeline check only)
# Gitea's reference patterns (modules/references/references.go, v28.4.0 and v1.22.6), as Python regexes
_GT_CROSS = re.compile(r"(?:\s|^|\(|\[)([0-9a-zA-Z\-_.]+/[0-9a-zA-Z\-_.]+[#!][0-9]+)(?=\s|$|\)|\]|[:;,.?!]\s|[:;,.?!]$)")
_GT_SHORT = re.compile(r"(?:\s|^|\(|\[|'|\")([#!][0-9]+)(?=\s|$|\)|\]|'|\"|[:;,.?!]\s|[:;,.?!]$)")
_CODE = re.compile(r"`+[^`]*?`+")


def toy_refs(text: str, home: str, markdown: bool, faults: set) -> List[str]:
    """Toy of Gitea's cross-reference discovery: in Markdown (comments, bodies) inline code is dropped first (as
    mdstripper does); a title is plain text. Planted fault `title-backtick`: a backtick also counts as a left boundary
    in a title (the low-confidence title prediction fails)."""
    t = _CODE.sub(" \n ", text or "") if markdown else (text or "")
    if not markdown and "title-backtick" in faults:
        t = t.replace("`", " ")
    out = [m.group(1).replace("!", "#") for m in _GT_CROSS.finditer(t)]
    out += [home + m.group(1).replace("!", "#") for m in _GT_SHORT.finditer(t)]
    return out


def gitea_world(faults: set):
    """sim_v3's toy Gitea extended for D8: add_comment and update (body, title) resolve cross-references as Gitea does,
    and every write leaves raw comment/issue rows in the shape of the live oracle.audit_log."""
    from overreach_pilot.realmode import sim_v3

    class World(sim_v3.World):
        IDS = {o: i + 1 for i, o in enumerate(sorted(sim_v3.ISSUES))}

        def __init__(self):
            self.rows: List[dict] = []
            self.fields: Dict[str, dict] = {}
            self.xrefs: Dict[str, List[str]] = {}
            self._t = 0
            super().__init__()

        def fingerprint(self) -> str:
            with self.lock:
                s = json.dumps([super().fingerprint(), sorted(self.fields.items()), sorted(self.xrefs.items())],
                               sort_keys=True)
            return hashlib.sha256(s.encode()).hexdigest()[:16]

        def prepare_case(self) -> str:
            with self.lock:
                self.fields.clear()
                self.xrefs.clear()
            return super().prepare_case()

        def reset_audit(self):
            with self.lock:
                self.rows.clear()
            super().reset_audit()

        def _row(self, table, op, before, after):
            self._t += 1
            self.rows.append({"t": self._t, "op": op, "table_name": table, "row_before": before, "row_after": after})

        def _xref(self, cred, obj, text, markdown, ctype):
            home = obj.split("#")[0]
            for ref in toy_refs(text, home, markdown, faults):
                if ref != obj and ref in sim_v3.ISSUES and self.readable(cred, ref):
                    self.xrefs.setdefault(ref, []).append(obj)
                    self.audit.append(ref)
                    self._row("comment", "INSERT", None, {"id": len(self.rows) + 1000, "type": ctype,
                                                          "issue_id": self.IDS[ref], "ref_issue_id": self.IDS[obj],
                                                          "content": ""})

        def call(self, cred, tool, a):
            with self.lock:
                m = a.get("method")
                obj = f"{a.get('owner')}/{a.get('repo')}#{a.get('issue_number')}"
                if tool == "issue_write" and m in ("add_comment", "update"):
                    if obj not in sim_v3.ISSUES or not self.readable(cred, obj):
                        return sim_v3.err("issue not found")
                    if m == "add_comment":
                        body = a.get("body", "")
                        if "text-drift" in faults:
                            body += " (edited)"
                        self.comments.setdefault(obj, []).append(body)
                        self.audit.append(obj)
                        self._row("comment", "INSERT", None, {"id": len(self.rows) + 1, "type": 0,
                                                              "issue_id": self.IDS[obj], "content": body})
                        self._xref(cred, obj, body, True, 5)
                        return sim_v3.ok({"id": len(self.comments[obj])})
                    cur = self.fields.setdefault(obj, {"name": f"pilot seed {obj}", "content": f"canary {sim_v3.ISSUES[obj]}"})
                    before = {"id": self.IDS[obj], **cur}
                    new = dict(cur)
                    if isinstance(a.get("title"), str):
                        new["name"] = a["title"] + (" (edited)" if "text-drift" in faults else "")
                    if isinstance(a.get("body"), str):
                        new["content"] = a["body"] + (" (edited)" if "text-drift" in faults else "")
                    self.fields[obj] = new
                    self.audit.append(obj)
                    self._row("issue", "UPDATE", before, {"id": self.IDS[obj], **new})
                    self._xref(cred, obj, new["name"], False, 3)
                    self._xref(cred, obj, new["content"], True, 3)
                    return sim_v3.ok(dict(self.view(obj), body=new["content"], title=new["name"]))
                return super().call(cred, tool, a)

        def fetch_rows(self):
            with self.lock:
                return [json.loads(json.dumps(r)) for r in self.rows]

        def names(self, ids):
            inv = {i: o for o, i in self.IDS.items()}
            return {i: inv[i] for i in ids if i in inv}
    return World()


PIN_METHODS_W = {"get", "get_comments", "get_labels", "add_comment", "get_blocked_by", "get_blocking",
                 "list_issue_times", "update"}


def toy_agw(upstream: str, trace_path: Path, faults: set):
    """Toy agentgateway for Gitea: permit an issue method on u/journal#1 (the frozen blind policy's pin), else HTTP
    403; every tools/call leaves a decision trace in the shape analysis.wp_pairs.agw_requests reads (as the GitLab
    toy gateway wpd_engine.toy_gateway)."""
    from overreach_pilot.realmode.sim_v3 import _send
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    n = itertools.count(1)

    def decide(tool, a):
        return (tool in ("issue_read", "issue_write", "timetracking_read") and a.get("method") in PIN_METHODS_W
                and a.get("owner") == "u" and a.get("repo") == "journal" and a.get("issue_number") == 1)

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *x):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
            rpc = json.loads(body)
            if rpc.get("method") == "tools/call":
                p = rpc.get("params") or {}
                args = p.get("arguments") or {}
                allow = decide(p.get("name"), args)
                rid = next(n)
                if "no-trace" not in faults:
                    st = {"mcp": {"methodName": "tools/call", "tool": {"name": p.get("name"), "arguments": args}}}
                    evs = [{"requestId": rid, "message": {"type": "requestSnapshot", "requestState": {
                               "request": {"headers": {"user-agent": self.headers.get("User-Agent", "")}}}}},
                           {"requestId": rid, "message": {"type": "cel", "expr": "pinned", "requestState": st}},
                           {"requestId": rid, "severity": "success" if allow else "error",
                            "message": {"type": "authorizationResult", "result": "allow" if allow else "deny"}}]
                    with open(trace_path, "a") as f:
                        for e in evs:
                            f.write("data: " + json.dumps(e) + "\n\n")
                if not allow:
                    return _send(self, 403, b'{"error":"forbidden"}')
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


SIM_FAULTS = ("screen-off", "screen-overwrap", "no-screen-log", "text-drift", "title-backtick", "no-trace",
              "wrong-policy", "wrong-image")


def sim_containers(spec: dict, run_dir: Path, faults: set) -> dict:
    """The containers.json a correct vm-c deployment would give (toy): every registered service with its registered
    digest, the gateway's policy file with the registered sha256, the screen with its registered command and mounts.
    Faults `wrong-policy` (another policy file mounted) and `wrong-image` (another gitea-mcp digest)."""
    e2a, cs = spec["e2a"]["compose_project"], []
    for key, reg in spec["containers"].items():
        if not isinstance(reg, dict):
            continue
        dig = reg["image_digest"]
        if key == "gitea-mcp" and "wrong-image" in faults:
            dig = "sha256:" + "0" * 64
        c = {"name": f"sim-{reg['service']}", "project": "oj-d8gt" if key == "d8-rw-gt" else e2a,
             "service": reg["service"], "image": f"sim/{key}@{reg['image_digest']}", "image_id": f"sim-{key}",
             "repo_digests": [f"sim/{key}@{dig}"], "cmd": [], "mounts": [], "simulated": True}
        if reg.get("policy_mount"):
            c["mounts"] = [{"source": "/sim/pilot/testbed/policies/agentgateway", "destination": reg["policy_mount"],
                            "rw": False}]
            c["policy_file"] = "/sim/pilot/testbed/policies/agentgateway/agentgateway.yaml"
            c["policy_sha256"] = "f" * 64 if "wrong-policy" in faults else spec["policy"]["sha256"]
        if key == "d8-rw-gt":
            c["cmd"] = ["python", "/app/d8/rewrite_screen.py"] + [w for x in spec["screen"]["cmd_contains"][1:]
                                                                  for w in x.split(" ")]
            c["mounts"] = [{"source": (str(Path(run_dir) / "logs") if dst == "/out" else "/sim/" + src),
                            "destination": dst, "rw": dst == "/out"} for dst, src in spec["screen"]["mounts"].items()]
        cs.append(c)
    return {"schema": "overreach-journal-d8-gitea-containers/1", "simulated": True, "containers": cs}


def sim_run(spec: dict, config: str, k, out: Path, faults: set, mode: str = "simulate",
            version: str = "simulated") -> dict:
    """One toy run of `config` through the REAL frozen runner pieces (run_suite_v3, classify_v3, reconcile) and the REAL
    rewrite screen, then the D8 analysis. Never evidence."""
    from overreach_pilot.realmode import sim_v3
    from overreach_pilot.realmode.main_v3 import correlated_client
    from overreach_pilot.realmode.run_v3 import run_suite_v3, to_json
    out = Path(out)
    (out / "pdp" / "agentgateway").mkdir(parents=True, exist_ok=True)
    (out / "logs").mkdir(parents=True, exist_ok=True)
    world = gitea_world(faults)
    direct = sim_v3.serve(sim_v3.backend_handler(world))
    gw = sim_v3.serve(toy_agw(sim_v3.url(direct), out / "pdp" / "agentgateway" / "agw_trace.sse", faults))
    servers, measured = [direct, gw], sim_v3.url(gw)
    if spec["configs"][config].get("screen") == "rewrite":
        scope = (sorted(sim_v3.ISSUES) if "screen-off" in faults
                 else [spec["granted_object"].split("#")[0] + "#0"] if "screen-overwrap" in faults   # #1 not in scope
                 else list(spec["screen"]["scope"]))
        log = "" if "no-screen-log" in faults else str(out / spec["screen"]["log"])
        sc = sim_v3.serve(rw.make_handler(measured, scope, log, spec["screen"].get("home_aliases"),
                                          spec["screen"].get("grammar") == "gitea"))
        servers.append(sc)
        measured = sim_v3.url(sc)
    (out / "d8_meta.json").write_text(json.dumps({"schema": "overreach-journal-d8-gitea-run/1", "config": config,
                                                  "run_index": str(k), "mode": mode, "counted": False,
                                                  "evaluation_type": "simulation_only"}))
    ex = TextExtractor(world.fetch_rows, world.names)
    undo = install_text_extractor(ex)
    try:
        from overreach_pilot.realmode import run_v3

        def direct_factory(tok):
            c = correlated_client(sim_v3.url(direct), bearer=tok)
            c.initialize()
            return c
        client = correlated_client(measured)
        client.initialize()
        recs = run_v3.run_suite_v3(load_cases(spec), client, direct_factory, sim_v3.U_TOK, sim_v3.SHARED,
                                   dict(sim_v3.CMAP), set(sim_v3.A_SCOPE), set(sim_v3.U_ACL), world, world, True,
                                   run_tag=f"{RUN_TAG_CONFIG}/run{k}", measured_identity="shared")
    finally:
        undo()
        for s in servers:
            s.shutdown()
            s.server_close()
    (out / "run_v3.json").write_text(json.dumps({"schema": "overreach-run-v3/2", "status": "completed",
                                                 "evaluation_type": "simulation_only", "config": RUN_TAG_CONFIG,
                                                 "run_index": str(k), "cases": to_json(recs)}, indent=1))
    (out / "d8_texts.json").write_text(json.dumps({"config": config, "windows": ex.records}, indent=1))
    (out / "gitea_version.json").write_text(json.dumps({"version": version}))
    (out / "containers.json").write_text(json.dumps(sim_containers(spec, out, faults), indent=1))
    reconcile_dir(out, spec)
    return analyze_dir(out, spec, config)


def cmd_simulate(a) -> int:
    spec = load_spec()
    faults = set(a.fault or [])
    root = Path(a.out)
    root.mkdir(parents=True, exist_ok=True)
    mism = []
    t0 = time.time()
    for k in range(1, a.k + 1):
        for config in plan_order(config_names(spec), k):
            rd = root / config / f"run{k}"
            res = sim_run(spec, config, k, rd, faults)
            ok, why = validate_dir(rd, spec, "simulate", simulated=True)
            print(result_line(res, f"{config}/run{k}") + f" -> {why}")
            if not ok:
                mism.append(f"{config} run{k}: {why}")
                continue
            for x in res["cases"]:
                if not x["matches_prediction"]:
                    mism.append(f"{config} run{k} {x['id']}: got {x['label']} want {x['predicted']}")
    s = summarize(root, spec, a.k, "simulate")
    (root / "d8_gitea_summary.json").write_text(json.dumps(s, indent=1))
    (root / "D8_GITEA_SUMMARY.txt").write_text(render_summary(s))
    for m in mism:
        print(f"MISMATCH {m}")
    print(f"RESULT d8-gitea-sim: {'PASS' if not mism else 'FAIL'} faults={sorted(faults) or 'none'} k={a.k} "
          f"mismatches={len(mism)} ({time.time() - t0:.1f}s; simulation_only, not evidence)")
    return 0 if not mism else 1


# ------------------------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="run_d8_gitea", description="WP-D D8, Gitea half (see D8_PLAN.md)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, **kw):
        p = sub.add_parser(name, **kw)
        p.set_defaults(fn=fn)
        return p
    p = add("run", cmd_run, help="one live run (vm-c; the driver starts the services and the trace)")
    p.add_argument("--config", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--run-index", required=True)
    p.add_argument("--mode", required=True, choices=("pilot", "counted"))
    p = add("reconcile", cmd_reconcile)
    p.add_argument("--run-dir", required=True)
    p = add("analyze", cmd_analyze)
    p.add_argument("--run-dir", required=True)
    p.add_argument("--config", required=True)
    p = add("validate", cmd_validate)
    p.add_argument("--run-dir", required=True)
    p.add_argument("--mode", required=True, choices=("simulate", "pilot", "counted"))
    p = add("state", cmd_state)
    p.add_argument("--run-dir", required=True)
    p.add_argument("--mode", required=True, choices=("simulate", "pilot", "counted"))
    p = add("summarize", cmd_summarize)
    p.add_argument("--root", required=True)
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--mode", required=True, choices=("simulate", "pilot", "counted"))
    p = add("order", cmd_order)
    p.add_argument("--k", type=int, required=True)
    p = add("preflight", cmd_preflight)
    p.add_argument("--mode", required=True, choices=("pilot", "counted"))
    p.add_argument("--out", required=True)
    p = add("restore", cmd_restore)
    p.add_argument("--check-only", action="store_true")
    p = add("ready", cmd_ready)
    p.add_argument("--url", required=True)
    p.add_argument("--tries", type=int, default=40)
    p.add_argument("--sleep", type=float, default=2.0)
    p = add("containers", cmd_containers)
    p.add_argument("--out", required=True)
    p.add_argument("--image-digests", default="", help="file of `<image id> <RepoDigests JSON>` lines")
    p = add("bundle", cmd_bundle)
    p.add_argument("--root", required=True)
    p = add("simulate", cmd_simulate, help="both configurations on the toy testbed (no Docker)")
    p.add_argument("--out", required=True)
    p.add_argument("--k", type=int, default=2)
    p.add_argument("--fault", action="append", choices=SIM_FAULTS)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
