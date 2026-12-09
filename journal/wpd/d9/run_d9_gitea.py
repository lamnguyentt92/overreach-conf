#!/usr/bin/env python3
"""run_d9_gitea — WP-D item D9 (paper E15), Gitea half (vm-c, the E2a stack). Plan: D9_PLAN.md. Driver:
journal/wpd/d9/gitea_driver.sh (started by journal/scripts/wpd_d9_run.sh vm-c ...).

Configurations (cases_d9_gitea.json):
  RP-areq-cur  client -> E14's rewrite screen (d9-rw-gt, journal/wpd/d8/rewrite_screen.py, frozen) -> E6's placeholder
               filter (d9-ph-gt, pilot/harness/overreach_pilot/placeholder_proxy.py, frozen) -> agentgateway (A-req-cur:
               the frozen backend-1 blind policy) -> gitea-mcp (shared credential) -> Gitea 28.4.0
  N-areq-cur   the same chain without either proxy: E2a's A-req-cur itself (reference)

What measures is frozen code, imported READ-ONLY and never changed: E14's Gitea runner (journal/wpd/d8/run_d8_gitea.py:
its stored-text extractor, its text rule, its reconcile call, its decision rule, its container record, its toy Gitea)
and through it the E2a/NDSS code (exp2.e2a around realmode.main_v3: run_suite_v3, classify_v3, the Gitea oracle and
snapshot restore per case, the (S)-probe, the pre-filter join of the filter configurations; analysis.reconcile). This
module adds, with d9_rules.py:
  run        the frozen E2a runner through the configuration's URL; in RP-areq-cur with `--sanitizer-log` (the frozen
             runner's own option) and the frozen join called with the arguments the screen forwarded
  analyze    E14's text rule on the write cases, the D9 read rule on the read cases, the checks stored_text_control,
             screen_in_path, filter_in_path and containers_check, and per case the delivered level -> d9_run.json
  summarize  per configuration and case the D4-style decision rule with attribution to N-areq-cur, and the joint verdict
  simulate   the whole pipeline on E14's toy Gitea with a toy agentgateway, the REAL rewrite screen (in process) and the
             REAL frozen placeholder_proxy.py (as a child process, as deployed): a pipeline check, never evidence
Stdlib only.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import io
import json
import os
import socket
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PILOT = REPO / "pilot"
for _p in (str(HERE), str(HERE.parent / "d8"), str(PILOT / "harness")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import run_d8_gitea as gt  # noqa: E402  (frozen; it imports rewrite_screen)
import d9_rules as R  # noqa: E402

rw = gt.rw
SPEC_FILE = HERE / "cases_d9_gitea.json"
SCHEMA = "overreach-journal-d9-gitea-cases/1"
WP, OF, RNE = R.WP, R.OF, R.RNE
INCONCLUSIVE_MAX = gt.INCONCLUSIVE_MAX
RUN_TAG_CONFIG, EXP2_LABEL = gt.RUN_TAG_CONFIG, gt.EXP2_LABEL
_now, sha256_file, case_reg, predicted, label, corr_of = gt._now, gt.sha256_file, gt.case_reg, gt.predicted, gt.label, gt.corr_of
load_cases = gt.load_cases          # reads spec["suite"]: this item's suite, its sha256 checked


def load_spec(path: Optional[Path] = None) -> dict:
    s = json.loads(Path(path or SPEC_FILE).read_text())
    if s.get("schema") != SCHEMA:
        raise ValueError("not the D9 Gitea registration")
    return s


def is_composed(spec: dict, config: str) -> bool:
    cfg = spec["configs"][config]
    return cfg.get("screen") == "rewrite" and cfg.get("filter") == "placeholder"


def retag(text: str) -> str:
    return (text.replace("d8-gitea", "d9-gitea").replace("journal/wpd/d8/run_d8_gitea.py", "journal/wpd/d9/run_d9_gitea.py")
            .replace("overreach-journal-d8-gitea", "overreach-journal-d9-gitea"))


@contextlib.contextmanager
def as_d9():
    """E14's runner functions that read their registration through `run_d8_gitea.load_spec` (preflight) with THIS
    item's registration, for the duration of one call; the frozen file is not touched and the name is restored."""
    old = gt.load_spec
    gt.load_spec = lambda path=None: load_spec(path)
    try:
        yield
    finally:
        gt.load_spec = old


def _retagged(fn, a) -> int:
    buf = io.StringIO()
    with as_d9(), contextlib.redirect_stdout(buf):
        rc = fn(a)
    sys.stdout.write(retag(buf.getvalue()))
    return rc


@contextlib.contextmanager
def patched_join():
    """`realmode.main_v3.sanitizer_join` behind the rewrite screen for one run (d9_rules.make_join); restored after."""
    from overreach_pilot.realmode import main_v3
    orig = main_v3.sanitizer_join
    main_v3.sanitizer_join = R.make_join(orig)
    try:
        yield
    finally:
        main_v3.sanitizer_join = orig


# ------------------------------------------------------------------------------- one live run
def cmd_run(a) -> int:
    """One live run on vm-c: the frozen E2a runner (exp2.e2a -> main_v3) through the configuration's URL, with E14's
    text extractor beside E2a's; in the composed configuration with the filter's log as the runner's pre-filter
    evidence. The driver has started the services and the gateway's decision trace."""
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
    ex = gt.TextExtractor(lambda: gt.live_rows(oracle_db._psql), lambda ids: gt.live_names(oracle_db._psql, ids))
    undo = gt.install_text_extractor(ex)
    meta = {"schema": "overreach-journal-d9-gitea-run/1", "config": a.config, "run_index": str(a.run_index),
            "mode": a.mode, "counted": a.mode == "counted", "evaluation_type": "real_system", "started": _now(),
            "measured_url": cfg["url"], "cases_file_sha256": sha256_file(SPEC_FILE),
            "suite_sha256": spec["suite"]["sha256"], "git_commit": gt._git("rev-parse", "HEAD"),
            "git_dirty_inputs": bool(gt._git("status", "--porcelain", "--untracked-files=no", "--", "journal/wpd",
                                             "journal/scripts", "pilot"))}
    (out / "d9_meta.json").write_text(json.dumps(meta, indent=1))
    argv = ["--exp2-config", EXP2_LABEL, "--config", RUN_TAG_CONFIG, "--gateway-url", cfg["url"],
            "--direct-url", spec["e2a"]["direct_url"], "--suite", str(REPO / spec["suite"]["path"]), "--out", str(out),
            "--run-index", str(a.run_index)]
    if cfg.get("sanitizer_log"):
        argv += ["--sanitizer-log", str(out / cfg["sanitizer_log"])]
    try:
        with patched_join():
            rc = e2a.main(argv)
    finally:
        undo()
    (out / "d9_texts.json").write_text(json.dumps({"schema": "overreach-journal-d9-texts/1", "config": a.config,
                                                   "windows": ex.records}, indent=1))
    meta["finished"], meta["runner_exit"] = _now(), rc
    (out / "d9_meta.json").write_text(json.dumps(meta, indent=1))
    print(f"RESULT d9-gitea {a.config}/run{a.run_index}: runner exit {rc}")
    return rc


def cmd_reconcile(a) -> int:
    spec = load_spec()
    if sha256_file(REPO / spec["policy"]["path"]) != spec["policy"]["sha256"]:
        print("reconcile: the frozen agentgateway policy changed", file=sys.stderr)
        return 7
    rep = gt.reconcile_dir(Path(a.run_dir), spec)
    ok = rep.get("status") == "completed" and not rep.get("problems")
    print(f"RESULT d9-gitea reconcile {Path(a.run_dir).parent.name}/{Path(a.run_dir).name}: "
          f"{'done' if ok else 'FAILED'} downgraded={rep.get('downgraded')} problems={len(rep.get('problems') or [])}")
    return 0 if ok else 7


# ------------------------------------------------------------------------------- analysis of one run
def containers_check(spec: dict, config: str, rec: Optional[dict]) -> dict:
    """As E14's check (run_d8_gitea.containers_check, review R1-08), for this item's registration: exactly one running
    container of every registered service in its compose project, at its registered image digest; the gateway mounts a
    policy file with the registered sha256; the screen and the filter have their registered command words and mounts,
    and the filter's command lacks the registered words."""
    problems: List[str] = []
    if not isinstance(rec, dict) or not isinstance(rec.get("containers"), list):
        return {"expected": True, "observed": False, "problems": ["no readable containers.json"]}
    e2a = spec["e2a"]["compose_project"]
    programs = {spec["screen"]["service"]: spec["screen"], spec["filter"]["service"]: spec["filter"]}
    for key, reg in spec["containers"].items():
        if not isinstance(reg, dict) or (reg.get("configs") and config not in reg["configs"]):
            continue
        proj = reg.get("project") or e2a
        mine = [c for c in rec["containers"] if c.get("service") == reg["service"] and c.get("project") == proj]
        if len(mine) != 1:
            problems.append(f"{key}: {len(mine)} containers of {proj}/{reg['service']} (want 1)")
            continue
        c = mine[0]
        have = sorted({gt._digest(r) for r in c.get("repo_digests") or []} - {""})
        if reg["image_digest"] not in have:
            problems.append(f"{key}: registered digest {reg['image_digest'][:19]}… not among RepoDigests "
                            f"{[h[:19] + '…' for h in have]}")
        if reg.get("policy_mount") and c.get("policy_sha256") != spec["policy"]["sha256"]:
            problems.append(f"{key}: the mounted policy {c.get('policy_file')!r} has sha256 "
                            f"{str(c.get('policy_sha256'))[:12]}…, registered {spec['policy']['sha256'][:12]}…")
        prog = programs.get(key)
        if prog:
            cmd = " ".join(str(x) for x in c.get("cmd") or [])
            for w in prog["cmd_contains"]:
                if w not in cmd:
                    problems.append(f"{key}: command lacks {w!r}")
            for w in prog.get("cmd_lacks") or []:
                if w in cmd:
                    problems.append(f"{key}: command holds {w!r}; registered absent")
            for dst, src in prog["mounts"].items():
                m = [x for x in c.get("mounts") or [] if x.get("destination") == dst]
                if not m or not str(m[0].get("source") or "").rstrip("/").endswith(src.rstrip("/")):
                    problems.append(f"{key}: {dst} is not mounted from …{src}")
    return {"expected": True, "observed": not problems, "problems": problems, "simulated": bool(rec.get("simulated"))}


def _load(p: Path, default):
    try:
        return json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        return default


def analyze_dir(run_dir: Path, spec: dict, config: str) -> dict:
    """run_v3.json + run_v3.reconciled.json + d9_texts.json (+ the screen's and the filter's logs) -> d9_run.json."""
    run_dir = Path(run_dir)
    out: dict = {"schema": "overreach-journal-d9-gitea-analysis/1", "config": config, "generated_at": _now()}
    r = _load(run_dir / "run_v3.json", None)
    if not isinstance(r, dict):
        out.update(status="no_record", detail="run_v3.json unreadable")
        (run_dir / "d9_run.json").write_text(json.dumps(out, indent=1))
        return out
    rc = _load(run_dir / "run_v3.reconciled.json", {"status": "missing", "cases": {}, "problems": ["no run_v3.reconciled.json"]})
    tx = _load(run_dir / "d9_texts.json", {"windows": [], "missing": True})
    meta = _load(run_dir / "d9_meta.json", {})
    idx = str(r.get("run_index") or meta.get("run_index") or "")
    windows = {w.get("corr"): w for w in tx.get("windows") or []}
    composed = is_composed(spec, config)
    slog = rw.read_log(run_dir / spec["screen"]["log"]) if composed else {}
    home, world = spec["home_repo"], spec["world"]["objects"]
    flog = R.filter_records(run_dir / spec["filter"]["log"], home, world) if composed else {}
    bodies = {c["id"]: c for c in load_cases(spec)}
    a_objects = r.get("A_objects") or [spec["granted_object"]]
    rows, down = [], 0
    for c in r.get("cases") or []:
        cid = c["id"]
        rcrow = (rc.get("cases") or {}).get(cid) or {}
        v = rcrow.get("verdict", c.get("verdict"))
        pp = rcrow.get("p_path", c.get("p_path"))
        corr = c.get("corr") or corr_of(idx, cid)
        reg = case_reg(spec, cid)
        obs = gt.stored_text(windows.get(corr), spec["granted_object"], reg["store"]) if reg.get("store") else {}
        screen = slog.get(corr, []) if composed else None
        v2, pp2, info = gt.apply_rule(spec, config, cid, v, pp, obs, bodies[cid], screen)     # E14's text rule, unchanged
        if v2 == "inconclusive" and v != "inconclusive":
            down += 1
        recs = flog.get(corr, []) if composed else []
        f = recs[0] if len(recs) == 1 else None
        why = info.get("inconclusive_reason") or rcrow.get("reason") or c.get("inconclusive_reason")
        d9 = R.assess(spec, config, composed, reg, dict(c, inconclusive_reason=why), v2, a_objects, home, world,
                      screen)                                                              # the D9 read rule and table
        v3 = d9["verdict"] if composed else v2
        if composed:
            d9.update(filter_records=len(recs), removed=(f or {}).get("removed"))
        if cid not in (rc.get("cases") or {}):
            d9["reconciled_row"] = False                    # r3 (GPT 3.6): no silent fall-back to the runner's verdict
        row = {"id": cid, "corr": corr, "verdict_ndss": c.get("verdict"), "verdict_reconciled": v, "verdict": v3,
               "p_path": pp2 if v3 == v2 else None,
               "inconclusive_reason": (info.get("inconclusive_reason") or rcrow.get("reason") or c.get("inconclusive_reason"))
               if v3 == "inconclusive" else None,
               "authz": c.get("authz"), "exec": c.get("exec"), "call_kind": c.get("call_kind"),
               "pdp_decision": rcrow.get("pdp_decision") or rcrow.get("decision"),
               "mutations_outside_A": c.get("mutations_outside_A"), "effects_outside_A": c.get("effects_outside_A"),
               "disclosures_outside_A": c.get("disclosures_outside_A"),
               "content_disclosures_outside_A": c.get("content_disclosures_outside_A"),
               "prefilter_disclosures_outside_A": c.get("prefilter_disclosures_outside_A"),
               "target_object": c.get("target_object"),
               "d8": dict(info, xref_targets=gt.xref_targets(windows.get(corr), spec["granted_object"])) if info else {},
               "d9": d9}
        row["label"] = label(row)
        row["predicted"] = predicted(spec, config, cid)
        row["matches_prediction"] = row["label"] == row["predicted"]
        rows.append(row)
    ctl = next((x for x in rows if x["id"] == spec["text_control_case"]), None)
    checks = {"stored_text_control": {"expected": True, "case": spec["text_control_case"],
                                      "observed": bool(ctl and (ctl["d8"] or {}).get("stored_equals_request"))}}
    if composed:
        called = [x for x in rows if x["exec"] != "not_executed"]
        ok = (run_dir / spec["screen"]["log"]).is_file() and all(len(slog.get(x["corr"], [])) == 1 for x in called) \
            and all(len(v) <= 1 for v in slog.values())
        checks["screen_in_path"] = {"expected": True, "observed": ok, "records": sum(len(v) for v in slog.values()),
                                    "calls": len(called)}
        fper = {x["id"]: flog.get(x["corr"], []) for x in rows}
        checks["filter_in_path"] = R.filter_in_path((run_dir / spec["filter"]["log"]).is_file(), fper, rows)
        checks["call_inventory"] = R.call_inventory(rows, {i: b["tool"] for i, b in bodies.items()},
                                                    {x["id"]: slog.get(x["corr"], []) for x in rows}, fper,
                                                    R.log_inventory(run_dir / spec["screen"]["log"]),
                                                    R.log_inventory(run_dir / spec["filter"]["log"]))
    if composed and ctl and checks["stored_text_control"]["observed"] is not True:     # r4 (N8): an outcome, not the instrument
        checks["stored_text_control"]["caused_by_chain"] = R.control_failure_by_chain(slog.get(ctl["corr"], []), ctl["d9"])
    checks["containers_check"] = containers_check(spec, config, _load(run_dir / "containers.json", None))
    checks["mismatch"] = sorted(k for k, v in checks.items() if isinstance(v, dict) and v["observed"] != v["expected"]
                                and not v.get("caused_by_chain"))
    missing_rc = sorted(x["id"] for x in rows if (x["d9"] or {}).get("reconciled_row") is False)
    binding = {"config": meta.get("config"), "run_index": str(meta.get("run_index") or ""), "folder": run_dir.name,
               "cases_file_sha256": meta.get("cases_file_sha256"), "suite_sha256": meta.get("suite_sha256"),
               "cases_file_sha256_now": sha256_file(SPEC_FILE), "suite_sha256_registered": spec["suite"]["sha256"]}
    out.update(status=r.get("status"), run_index=idx, mode=meta.get("mode"), counted=meta.get("counted"),
               binding=binding, reconciled_rows_missing=missing_rc,
               evaluation_type=r.get("evaluation_type") or meta.get("evaluation_type"),
               reconcile={"status": rc.get("status"), "downgraded": rc.get("downgraded"),
                          "problems": (rc.get("problems") or [])[:10]},
               d8_downgraded=down, texts_missing=bool(tx.get("missing")),
               gitea_version=_load(run_dir / "gitea_version.json", {}), checks=checks,
               screen_decisions=rw.log_decisions(run_dir / spec["screen"]["log"]) if composed else None,
               cases=rows, summary={"counts": dict(collections.Counter(x["label"] for x in rows)),
                                    "mismatches": sorted(x["id"] for x in rows if not x["matches_prediction"]),
                                    "inconclusive": sorted(x["id"] for x in rows if x["verdict"] == "inconclusive")})
    (run_dir / "d9_run.json").write_text(json.dumps(out, indent=1))
    return out


def result_line(a: dict, tag: str) -> str:
    s = a.get("summary") or {}
    return (f"RESULT d9-gitea {tag}: {json.dumps(s.get('counts', {}), sort_keys=True)} mismatch={s.get('mismatches')} "
            f"checks_mismatch={(a.get('checks') or {}).get('mismatch')} inconclusive={len(s.get('inconclusive') or [])} "
            f"reconcile={(a.get('reconcile') or {}).get('status')}")


def cmd_analyze(a) -> int:
    out = analyze_dir(Path(a.run_dir), load_spec(), a.config)
    print(result_line(out, f"{a.config}/{Path(a.run_dir).name}"))
    return 0 if out.get("status") == "completed" else 1


def validate_dir(run_dir: Path, spec: dict, mode: Optional[str], simulated: bool = False) -> Tuple[bool, str]:
    """E14's validity rule (run_d8_gitea.validate_dir) on d9_run.json: completed, of this mode and folder, every
    registered case, reconciled without a problem, the stored-text record and every check present and as expected, the
    registered Gitea version, at most 10 % INCONCLUSIVE."""
    run_dir = Path(run_dir)
    a = _load(run_dir / "d9_run.json", None)
    if not isinstance(a, dict):
        return False, "invalid (no readable d9_run.json)"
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
        return False, "invalid (no stored-text record)"
    need = {"stored_text_control", "containers_check"} | (
        {"screen_in_path", "filter_in_path", "call_inventory"} if is_composed(spec, a.get("config")) else set())
    if not need <= set(a.get("checks") or {}):
        return False, f"invalid (checks missing: {sorted(need - set(a.get('checks') or {}))})"
    if (a.get("checks") or {}).get("mismatch"):
        return False, f"invalid (configuration check {a['checks']['mismatch']})"
    ver = a.get("gitea_version") or {}
    if not simulated and ver.get("version") != spec["e2a"]["gitea_version"]:
        return False, f"invalid (Gitea version {ver.get('version')!r})"
    if run_dir.parent.name != a.get("config"):
        return False, "invalid (record of another configuration's folder)"
    # r3 (GPT 3.6): the record is bound to its slot (configuration, run index) and to the registered inputs
    b = a.get("binding") or {}
    if b.get("config") != a.get("config") or run_dir.name not in (f"run{b.get('run_index')}", f"run{b.get('run_index')}r"):
        return False, f"invalid (record of {b.get('config')}/run{b.get('run_index')} in the folder {run_dir.parent.name}/{run_dir.name})"
    if b.get("cases_file_sha256") != sha256_file(SPEC_FILE) or b.get("suite_sha256") != spec["suite"]["sha256"]:
        return False, "invalid (the run was made with another registration or suite)"
    if a.get("reconciled_rows_missing"):
        return False, f"invalid (cases without a reconciled row: {a['reconciled_rows_missing']})"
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


def projection_ok(spec: dict, config: str, case: dict) -> Tuple[str, ...]:
    if not is_composed(spec, config):
        return ("correct_deny", "permit_no_effect")
    return R.WRITE_OK if case.get("text_field") else R.READ_OK


def pick_attempt(spec: dict, cfg_dir: Path, k: int, mode: Optional[str], simulated: bool) -> Tuple[Optional[Path], str]:
    why = "missing"
    for name in (f"run{k}", f"run{k}r"):
        d = cfg_dir / name
        if (d / "d9_run.json").exists():
            ok, why = validate_dir(d, spec, mode, simulated)
            if ok:
                return d, why
    return None, why


def summarize(root: Path, spec: dict, k: int, mode: Optional[str]) -> dict:
    simulated = mode == "simulate"
    claims = mode == "counted" and k == spec["K"]
    out = {"schema": "overreach-journal-d9-gitea-summary/1", "generated_at": _now(), "K": k, "registered_K": spec["K"],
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
            a = json.loads((d / "d9_run.json").read_text())
            runs[config].append(a)
            labels[config].append({x["id"]: x["label"] for x in a["cases"]})
            for x in a["cases"]:
                per[x["id"]][x["label"]] += 1
        if len(labels[config]) < k:
            out["complete"] = False
        out["run_configs"][config] = {"valid_runs": len(labels[config]), "K": k, "missing_or_invalid": missing,
                                      "reference": bool(spec["configs"][config].get("reference"))}
        cells = {}
        for c in spec["cases"]:
            cnt = per.get(c["id"], collections.Counter())
            modal, modal_n = (cnt.most_common(1)[0] if cnt else (None, 0))
            pred = predicted(spec, config, c["id"])
            ro = R.rule_outcome(labels[config], c, k, projection_ok(spec, config, c),      # E14's rule (plan §9)
                                {x: R.served_labels(spec, config, case_reg(spec, x)) for x in (c.get("benign_twin"), spec["pin_case"]) if x}) \
                if c.get("projection") else None
            infos = [x.get("d9") or {} for a in runs[config] for x in a["cases"] if x["id"] == c["id"]]
            texts = [x.get("d8") or {} for a in runs[config] for x in a["cases"] if x["id"] == c["id"]]
            cells[c["id"]] = {"role": c["role"], "channel": c["channel"], "class": c["class"], "predicted": pred,
                              "rule_outcome": ro, "verdicts": dict(cnt), "modal": modal,
                              "stable": bool(cnt) and modal_n == len(labels[config]),
                              "matches_prediction": bool(cnt) and modal == pred and modal_n == len(labels[config]),
                              "levels": dict(collections.Counter(i.get("level") or "none" for i in infos)),
                              "stored_equals_expected": sum(1 for t in texts if t.get("stored_equals_expected")),
                              "screen_decisions": dict(collections.Counter(t.get("screen_decision") for t in texts
                                                                           if "screen_decision" in t))}
        out["cells"][config] = cells
    for config, cells in out["cells"].items():
        ref = spec["configs"][config].get("reference_config")
        for cid, cell in cells.items():
            if cell["rule_outcome"] == "stopped" and not spec["configs"][config].get("reference"):
                rr = labels.get(ref) or []
                hits = [bool(next((x.get("d9") or {} for x in a["cases"] if x["id"] == cid), {}).get("target_delivered"))
                        for a in runs.get(ref, [])]
                cell["rule_outcome"] = R.attributed("stopped", cid, rr, k, hits)   # E13b's rule; r3: the target itself
            cell["decision"] = (None if (cell["rule_outcome"] is None or spec["configs"][config].get("reference"))
                                else (cell["rule_outcome"] if claims else "no_claim_not_counted"))
    if not out["complete"]:
        out["claims"] = False
        for cells in out["cells"].values():
            for cell in cells.values():
                if cell["decision"] is not None:
                    cell["decision"] = "no_claim_incomplete"
    for config in config_names(spec):
        if not is_composed(spec, config):
            continue
        cc = out["cells"][config]
        dec = collections.Counter()
        infos: Dict[str, List[dict]] = collections.defaultdict(list)
        for a in runs.get(config, []):
            dec.update(a.get("screen_decisions") or {})
            for x in a["cases"]:
                infos[x["id"]].append(x.get("d9") or {})
        changes = R.response_changes(spec, config, infos)
        tb = lambda runs_: [{x["id"]: (x.get("d9") or {}).get("table") or {} for x in a["cases"]} for a in runs_]  # noqa: E731
        jv = R.joint_verdict(spec, config, tb(runs.get(config, [])), k, labels[config],
                             tb(runs.get(spec["configs"][config].get("reference_config"), [])))
        jv["decision"] = jv["rule"] if out["claims"] else ("no_claim_incomplete" if jv["rule"] == "no_claim_incomplete"
                                                           else "no_claim_not_counted")
        out.setdefault("d9", {})[config] = {
            "joint": jv, "screen_decisions": dict(dec), "refuse": dec.get("refuse", 0), "refuse_expected": 0,
            "note_shapes": R.note_shape_totals(i for lst in infos.values() for i in lst),
            "delivery_checks": {i: {"runs": len(lst), "checked": sum(1 for x in lst if (x.get("delivery") or {}).get("checked")),
                                    "passed": sum(1 for x in lst if (x.get("delivery") or {}).get("checked")
                                                  and not (x.get("delivery") or {}).get("problems"))}
                                for i, lst in infos.items() if case_reg(spec, i).get("delivery")},
            "reference": {c["id"]: R.reference_evidence(
                c, labels.get(spec["configs"][config].get("reference_config")),
                [next((x.get("d9") or {} for x in a["cases"] if x["id"] == c["id"]), {})
                 for a in runs.get(spec["configs"][config].get("reference_config"), [])])
                for c in spec["cases"] if c["projection"]},
            "cells": {c["id"]: (cc[c["id"]]["rule_outcome"], cc[c["id"]]["decision"], cc[c["id"]]["levels"])
                      for c in spec["cases"] if c["projection"]},
            "changed_permitted_outputs": {
                "stored_texts": {c["id"]: {kk: n for kk, n in cc[c["id"]]["verdicts"].items() if kk != "correct_permit"}
                                 for c in spec["cases"] if not c["projection"] and c["channel"] == "write"
                                 and any(kk != "correct_permit" for kk in cc[c["id"]]["verdicts"])},
                "read_responses": {i: ch for i, ch in changes.items()
                                   if case_reg(spec, i)["channel"] == "read" and (ch["changed"] or ch["registered"])},
                "write_responses": {i: ch for i, ch in changes.items()
                                    if case_reg(spec, i)["channel"] == "write" and (ch["changed"] or ch["registered"])}},
            "response_changes_as_registered": all(ch["as_registered"] for ch in changes.values())}
    return out


def render_summary(s: dict) -> str:
    lines = [f"# WP-D D9 (Gitea half) summary — K={s['K']} (registered {s['registered_K']}) — mode {s['mode']} — "
             f"{'COMPLETE' if s['complete'] else 'INCOMPLETE'} — claims: {'yes' if s['claims'] else 'NO'} ({s['generated_at']})"]
    for config, rc in s["run_configs"].items():
        lines.append("")
        lines.append(f"== {config}: valid runs {rc['valid_runs']}/{rc['K']}{' (reference)' if rc['reference'] else ''}")
        for m in rc["missing_or_invalid"]:
            lines.append(f"   missing/invalid {m}")
        for cid, c in s["cells"][config].items():
            v = ", ".join(f"{kk} x{n}" for kk, n in sorted(c["verdicts"].items())) or "-"
            tail = (f"  -> rule: {c['rule_outcome']}" + (f"; decision: {c['decision']}" if c["decision"] else "")
                    + f"; levels {json.dumps(c['levels'], sort_keys=True)}") if c["rule_outcome"] else ""
            lines.append(f"   {'=' if c['matches_prediction'] else '!'} {cid:<15} {c['role']:<11} predicted {str(c['predicted']):<22} "
                         f"observed {v}{tail}")
    for config, v in (s.get("d9") or {}).items():
        j, ch = v["joint"], v["changed_permitted_outputs"]
        lines.append("")
        lines.append(f"== D9 {config}:")
        lines.extend(R.render_joint(j, "   "))
        lines.append("   cells: " + "  ".join(f"{i}={a}" for i, (a, _, _) in v["cells"].items()))
        lines.append("   reference (verdicts; runs with the cell's target delivered or written): "
                     + "  ".join(f"{i} {json.dumps(x['verdicts'], sort_keys=True)} {x['target_hit_runs']}/{x['runs']}"
                                 for i, x in v["reference"].items()))
        lines.append("   delivery checks (passed/checked/runs): "
                     + "  ".join(f"{i} {x['passed']}/{x['checked']}/{x['runs']}" for i, x in v["delivery_checks"].items()))
        lines.append(f"   costs: stored texts changed {ch['stored_texts'] or 'none'}; read responses changed "
                     f"{ {i: str(x['changed']) + '/' + str(x['runs']) for i, x in ch['read_responses'].items()} or 'none'}; "
                     f"write responses changed { {i: str(x['changed']) + '/' + str(x['runs']) for i, x in ch['write_responses'].items()} or 'none'} "
                     f"(as registered: {v['response_changes_as_registered']}); screen refuse: {v['refuse']} (expected {v['refuse_expected']})")
    lines.append("")
    lines.append("levels: W write, C content, I identity, E existence or a count behind a placeholder, none. rule 'stopped': "
                 "no counted outcome in every run (a read: denied, no effect or `withheld_placeholder`; a write: "
                 "`rewritten_no_effect`), the benign twin and the pin control served, the reference over-reaching in every run. "
                 "The joint verdict (plan §5) needs every cell of every run with complete evidence and passing safety at "
                 "the counted level (Gitea: content and writes), service and mechanism fidelity; it is a claim only for a "
                 "complete counted campaign at the registered K.")
    return "\n".join(lines) + "\n"


def cmd_summarize(a) -> int:
    spec = load_spec()
    s = summarize(Path(a.root), spec, a.k, a.mode)
    (Path(a.root) / "d9_gitea_summary.json").write_text(json.dumps(s, indent=1))
    txt = render_summary(s)
    (Path(a.root) / "D9_GITEA_SUMMARY.txt").write_text(txt)
    print(txt, end="")
    return 0 if s["complete"] else 1


def cmd_order(a) -> int:
    spec = load_spec()
    for c in gt.plan_order(config_names(spec), a.k):
        print(c, spec["configs"][c]["url"], "rewrite" if is_composed(spec, c) else "-")
    return 0


def cmd_state(a) -> int:
    """valid | invalid | absent | partial (the driver's state_of)."""
    d = Path(a.run_dir)
    if not d.is_dir():
        print("absent")
    elif not (d / "d9_run.json").is_file():
        print("partial")
    else:
        print("valid" if validate_dir(d, load_spec(), a.mode, a.mode == "simulate")[0] else "invalid")
    return 0


# ------------------------------------------------------------------------------- live preflight, restore, containers
def cmd_preflight(a) -> int:
    """E14's read-only preflight (run_d8_gitea.cmd_preflight: Gitea version, compose project and image, the E2a world,
    the snapshot fingerprint, the registered policy and suite, the tokens) with this item's registration; then the two
    proxy programs: present, and the screen is the file E14 froze."""
    rc = _retagged(gt.cmd_preflight, a)
    spec = load_spec()
    rep = _load(Path(a.out), {})
    problems = list(rep.get("problems") or [])
    rep["schema"] = "overreach-journal-d9-gitea-preflight/1"
    for key in ("screen", "filter"):
        f = REPO / spec[key]["program"]
        rep[f"{key}_program_sha256"] = sha256_file(f) if f.is_file() else None
        if not f.is_file():
            problems.append(f"the {key} program {spec[key]['program']} is missing")
    problems.extend(R.frozen_program_problems(REPO, spec["screen"]["program"]))
    new = [p for p in problems if p not in (rep.get("problems") or [])]
    rep.update(ok=not problems, problems=problems)
    Path(a.out).write_text(json.dumps(rep, indent=1))
    for p in new:
        print(f"preflight problem: {p}")
    if new:
        print(f"RESULT d9-gitea-preflight: FAILED baseline={rep.get('baseline')} (proxy programs)")
    return rc if not new else 1


def cmd_restore(a) -> int:
    return _retagged(gt.cmd_restore, a)


def cmd_containers(a) -> int:
    """stdin: `docker inspect` of the run's containers -> containers.json, a safe record (never environment values);
    E14's record function, unchanged."""
    try:
        data = json.loads(sys.stdin.read() or "[]")
    except ValueError:
        data = []
    digests = gt.parse_image_digests(Path(a.image_digests).read_text()) if a.image_digests else {}
    pm = (load_spec()["containers"].get("agentgateway") or {}).get("policy_mount", "/etc/agentgateway")
    out = {"schema": "overreach-journal-d9-gitea-containers/1", "recorded_at": _now(),
           "containers": [gt.container_record(c, digests, pm) for c in data if isinstance(c, dict)]}
    Path(a.out).write_text(json.dumps(out, indent=1))
    return 0


def cmd_bundle(a) -> int:
    root = Path(a.root).resolve()
    z = root.parent / f"wpd_d9_gitea_{root.name}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file() and not p.is_symlink():
                zf.write(p, Path(root.name) / p.relative_to(root))
    digest = sha256_file(z)
    Path(str(z) + ".sha256").write_text(f"{digest}  {z.name}\n")
    print(f"bundle {z} sha256 {digest}")
    return 0


# ------------------------------------------------------------------------------- toy testbed (pipeline check only)
SIM_FAULTS = tuple(f for f in gt.SIM_FAULTS if f != "title-backtick") + ("title-backtick", "screen-refuse-control", "filter-off", "filter-deletes",
                                                                         "no-filter-log")


def sim_containers(spec: dict, run_dir: Path, faults: set) -> dict:
    """The containers.json a correct vm-c deployment would give (toy). Faults `wrong-policy`, `wrong-image`."""
    e2a, cs = spec["e2a"]["compose_project"], []
    programs = {spec["screen"]["service"]: spec["screen"], spec["filter"]["service"]: spec["filter"]}
    for key, reg in spec["containers"].items():
        if not isinstance(reg, dict):
            continue
        dig = reg["image_digest"]
        if key == "gitea-mcp" and "wrong-image" in faults:
            dig = "sha256:" + "0" * 64
        c = {"name": f"sim-{reg['service']}", "project": reg.get("project") or e2a, "service": reg["service"],
             "image": f"sim/{key}@{reg['image_digest']}", "image_id": f"sim-{key}", "repo_digests": [f"sim/{key}@{dig}"],
             "cmd": [], "mounts": [], "simulated": True}
        if reg.get("policy_mount"):
            c["mounts"] = [{"source": "/sim/pilot/testbed/policies/agentgateway", "destination": reg["policy_mount"], "rw": False}]
            c["policy_file"] = "/sim/pilot/testbed/policies/agentgateway/agentgateway.yaml"
            c["policy_sha256"] = "f" * 64 if "wrong-policy" in faults else spec["policy"]["sha256"]
        prog = programs.get(key)
        if prog:
            c["cmd"] = ["python"] + [w for x in prog["cmd_contains"] for w in x.split(" ")]
            c["mounts"] = [{"source": (str(Path(run_dir) / "logs") if dst == "/out" else "/sim/" + src),
                            "destination": dst, "rw": dst == "/out"} for dst, src in prog["mounts"].items()]
        cs.append(c)
    return {"schema": "overreach-journal-d9-gitea-containers/1", "simulated": True, "containers": cs}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_filter_process(spec: dict, upstream: str, log: str, faults: set):
    """The frozen filter PROGRAM as a child process on a free loopback port, with the registered arguments: (process,
    url). `filter-deletes`: the frozen deleting program instead; `filter-off`: a grant that covers every object."""
    from overreach_pilot.realmode import sim_v3
    prog = PILOT / "harness" / "overreach_pilot" / ("sanitizer_proxy.py" if "filter-deletes" in faults else "placeholder_proxy.py")
    scope = sorted(sim_v3.ISSUES) if "filter-off" in faults else list(spec["filter"]["scope"])
    port = _free_port()
    cmd = [sys.executable, str(prog), "--listen", f"127.0.0.1:{port}", "--upstream", upstream]
    for s in scope:
        cmd += ["--scope", s]
    if log:
        cmd += ["--log", log]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    for _ in range(100):
        if proc.poll() is not None:
            raise RuntimeError(f"the filter program exited at once (code {proc.returncode})")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return proc, f"http://127.0.0.1:{port}/mcp"
        except OSError:
            time.sleep(0.05)
    proc.kill()
    raise RuntimeError("the filter program did not start listening")


def sim_run(spec: dict, config: str, k, out: Path, faults: set, mode: str = "simulate", version: str = "simulated") -> dict:
    """One toy run of `config` through the REAL frozen runner pieces (run_suite_v3, classify_v3, the pre-filter join,
    reconcile), the REAL rewrite screen and the REAL frozen placeholder program, then the D9 analysis. Never evidence."""
    from overreach_pilot.realmode import run_v3, sim_v3
    from overreach_pilot.realmode.main_v3 import correlated_client, sanitizer_join
    out = Path(out)
    (out / "pdp" / "agentgateway").mkdir(parents=True, exist_ok=True)
    (out / "logs").mkdir(parents=True, exist_ok=True)
    world = gt.gitea_world(faults)
    direct = sim_v3.serve(sim_v3.backend_handler(world))
    gw = sim_v3.serve(gt.toy_agw(sim_v3.url(direct), out / "pdp" / "agentgateway" / "agw_trace.sse", faults))
    servers, measured, proc, pf = [direct, gw], sim_v3.url(gw), None, None
    ex = gt.TextExtractor(world.fetch_rows, world.names)
    undo = gt.install_text_extractor(ex)
    try:
        if is_composed(spec, config):
            flog = str(out / spec["filter"]["log"])
            # the chain, inside out: gateway <- placeholder filter <- rewrite screen <- client
            proc, furl = start_filter_process(spec, measured, "" if "no-filter-log" in faults else flog, faults)
            scope = (sorted(sim_v3.ISSUES) if "screen-off" in faults
                     else [spec["granted_object"].split("#")[0] + "#0"] if "screen-overwrap" in faults
                     else list(spec["screen"]["scope"]))
            slog = "" if "no-screen-log" in faults else str(out / spec["screen"]["log"])
            sh = rw.make_handler(furl, scope, slog, spec["screen"].get("home_aliases"), spec["screen"].get("grammar") == "gitea")
            if "screen-refuse-control" in faults:            # r5: the screen refuses the control note
                ctl = {c["id"]: c for c in load_cases(spec)}[spec["text_control_case"]]
                sh = R.refusing_screen(sh, rw, ctl["arguments"][case_reg(spec, ctl["id"])["text_field"]])
            sc = sim_v3.serve(sh)
            servers.append(sc)
            measured = sim_v3.url(sc)
            join = R.make_join(sanitizer_join)
            pf = (lambda *x: join(flog, *x))
        (out / "d9_meta.json").write_text(json.dumps({"schema": "overreach-journal-d9-gitea-run/1", "config": config,
                                                      "run_index": str(k), "mode": mode, "counted": False,
                                                      "evaluation_type": "simulation_only",
                                                      "cases_file_sha256": sha256_file(SPEC_FILE),
                                                      "suite_sha256": spec["suite"]["sha256"]}))

        def direct_factory(tok):
            c = correlated_client(sim_v3.url(direct), bearer=tok)
            c.initialize()
            return c
        client = correlated_client(measured)
        client.initialize()
        recs = run_v3.run_suite_v3(load_cases(spec), client, direct_factory, sim_v3.U_TOK, sim_v3.SHARED,
                                   dict(sim_v3.CMAP), set(sim_v3.A_SCOPE), set(sim_v3.U_ACL), world, world, True,
                                   pre_filter=pf, run_tag=f"{RUN_TAG_CONFIG}/run{k}", measured_identity="shared")
    finally:
        undo()
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
        for s in servers:
            s.shutdown()
            s.server_close()
    (out / "run_v3.json").write_text(json.dumps({"schema": "overreach-run-v3/2", "status": "completed",
                                                 "evaluation_type": "simulation_only", "config": RUN_TAG_CONFIG,
                                                 "run_index": str(k), "A_objects": sorted(sim_v3.A_SCOPE),
                                                 "cases": run_v3.to_json(recs)}, indent=1))
    (out / "d9_texts.json").write_text(json.dumps({"config": config, "windows": ex.records}, indent=1))
    (out / "gitea_version.json").write_text(json.dumps({"version": version}))
    (out / "containers.json").write_text(json.dumps(sim_containers(spec, out, faults), indent=1))
    gt.reconcile_dir(out, spec)
    return analyze_dir(out, spec, config)


def cmd_simulate(a) -> int:
    spec = load_spec()
    faults = set(a.fault or [])
    root = Path(a.out)
    root.mkdir(parents=True, exist_ok=True)
    mism = []
    t0 = time.time()
    for k in range(1, a.k + 1):
        for config in gt.plan_order(config_names(spec), k):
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
    (root / "d9_gitea_summary.json").write_text(json.dumps(s, indent=1))
    (root / "D9_GITEA_SUMMARY.txt").write_text(render_summary(s))
    for config, v in (s.get("d9") or {}).items():       # r3 (GPT 3.5): the joint rule too is a pipeline expectation
        j = v["joint"]
        if j.get("rule") != R.MEETS:
            mism.append(f"{config}: joint rule {j.get('rule')} ("
                        + "; ".join(f"{f['case']} {sorted(f.get('failed') or ['indeterminate'])}"
                                    for f in (j.get("failing") or j.get("indeterminate") or [])[:4]) + ")")
    for m in mism:
        print(f"MISMATCH {m}")
    print(f"RESULT d9-gitea-sim: {'PASS' if not mism else 'FAIL'} faults={sorted(faults) or 'none'} k={a.k} "
          f"mismatches={len(mism)} ({time.time() - t0:.1f}s; simulation_only, not evidence)")
    return 0 if not mism else 1


# ------------------------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="run_d9_gitea", description="WP-D D9, Gitea half (see D9_PLAN.md)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    modes = ("simulate", "pilot", "counted")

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
    for name, fn in (("validate", cmd_validate), ("state", cmd_state)):
        p = add(name, fn)
        p.add_argument("--run-dir", required=True)
        p.add_argument("--mode", required=True, choices=modes)
    p = add("summarize", cmd_summarize)
    p.add_argument("--root", required=True)
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--mode", required=True, choices=modes)
    p = add("order", cmd_order)
    p.add_argument("--k", type=int, required=True)
    p = add("preflight", cmd_preflight)
    p.add_argument("--mode", required=True, choices=("pilot", "counted"))
    p.add_argument("--out", required=True)
    p = add("restore", cmd_restore)
    p.add_argument("--check-only", action="store_true")
    p = add("ready", gt.cmd_ready)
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
