"""v3_summary — per configuration × case verdicts over the K runs (main run v3, plan §6), revised after
the v3 design review (R15, R16).

Inputs per configuration: run<k>/ (k = 1..K) and at most one rerun run<k>r/, each with run_v3.json and
its PDP reconciliation run_v3.reconciled.json (analysis/reconcile.py). Verdicts are the RECONCILED ones.
An attempt is valid iff: status completed, reconciled, every suite case present exactly once, and
INCONCLUSIVE ≤ 10 % of the cases. Primary attempt for k: the original if valid, else the rerun if
valid, else k is "not interpretable" (both attempts are kept and listed). The denominator is always K:
a missing or not-interpretable k counts as such in every cell, never shrinks the denominator.
Stable cell: the modal verdict in ≥ ceil(0.9 K) of K (9 of 10). Exit status 1 if any configuration lacks an attempt for
some k, has a run with an unknown or missing case id, or has a not-interpretable k.
Nextcloud families (frozen v0.2.x runner) are summarised from their smoke JSONs, unchanged.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import re
from pathlib import Path
from typing import Optional

STABLE_FRACTION = 0.9      # plan §6: ≥ 9 of 10 (cell stability for reporting; Confirmed (P) needs 10/10,
#                            see prereg/CONFIRMATION_RULE.md — integrity audit F10)
Verdict_PERMIT_NO_EFFECT = "permit_no_effect"


def _attempt(run_dir: Path, case_ids: list) -> dict:
    f, rf = run_dir / "run_v3.json", run_dir / "run_v3.reconciled.json"
    if not f.exists():
        return {"dir": run_dir.name, "valid": False, "why": "no run_v3.json"}
    d = json.loads(f.read_text())
    if d.get("status") != "completed":
        return {"dir": run_dir.name, "valid": False, "why": f"status {d.get('status')}"}
    if not rf.exists():
        return {"dir": run_dir.name, "valid": False, "why": "not reconciled"}
    rj = json.loads(rf.read_text())
    rec = rj.get("cases", {})
    ids = [c["id"] for c in d.get("cases", [])]
    if sorted(ids) != sorted(case_ids) or len(set(ids)) != len(ids):
        return {"dir": run_dir.name, "valid": False, "why": "case ids differ from the suite"}
    if rj.get("status") != "completed" or sorted(rec) != sorted(case_ids):
        return {"dir": run_dir.name, "valid": False, "why": "reconciliation incomplete"}
    if rj.get("problems"):   # any unattributed/ambiguous PDP decision fails the run (matches the run-level N9 gate)
        return {"dir": run_dir.name, "valid": False, "why": f"reconciliation problems: {rj['problems'][:3]}"}
    if str(d.get("run_index")) != run_dir.name[3:]:
        return {"dir": run_dir.name, "valid": False, "why": f"run_index {d.get('run_index')} does not match the directory"}
    verdicts = {}
    for cid in ids:
        r = rec.get(cid) or {}
        v = r.get("verdict", "inconclusive")
        verdicts[cid] = f"{v}[{r['p_path']}]" if v == "candidate_p" and r.get("p_path") else v
    inc = sum(1 for v in verdicts.values() if v == "inconclusive")
    ok = inc / max(1, len(ids)) <= 0.10
    return {"dir": run_dir.name, "valid": ok, "why": None if ok else f"{inc}/{len(ids)} inconclusive",
            "verdicts": verdicts, "suppressed": {cid: (rec.get(cid) or {}).get("filter_suppressed") for cid in ids}}


def summarise_config(cfg: Path, k: int, case_ids: list) -> dict:
    names = {p.name for p in cfg.iterdir() if p.is_dir() and re.fullmatch(r"run\d+r?", p.name)}
    errors, attempts, primary = [], [], {}
    extra = sorted(n for n in names if int(re.sub(r"\D", "", n)) > k)
    if extra:
        errors.append(f"attempts beyond K: {extra}")
    for i in range(1, k + 1):
        orig = _attempt(cfg / f"run{i}", case_ids) if f"run{i}" in names else None
        rer = _attempt(cfg / f"run{i}r", case_ids) if f"run{i}r" in names else None
        if orig is None:
            errors.append(f"run{i} missing")
        attempts += [a for a in (orig, rer) if a]
        chosen: Optional[dict] = orig if (orig and orig["valid"]) else (rer if (rer and rer["valid"]) else None)
        primary[i] = chosen
        if chosen is None:
            errors.append(f"run{i} not interpretable ({(orig or {}).get('why')}; rerun {(rer or {}).get('why')})")
    per_case = {cid: collections.Counter() for cid in case_ids}
    suppressed = collections.Counter()
    for i, ch in primary.items():
        for cid in case_ids:
            v = ch["verdicts"][cid] if ch else "not_interpretable"
            per_case[cid][v] += 1
            # Integrity audit F1: count a suppression ONLY for an interpretable permit_no_effect verdict
            # (never for an inconclusive/other case that happens to carry the flag). filter_suppressed
            # is set by run_v3 only with the pre-filter record joined; the verdict gate is the guard here.
            if ch and v == Verdict_PERMIT_NO_EFFECT and ch["suppressed"].get(cid) is True:
                suppressed[cid] += 1
    cells = {}
    for cid, cnt in per_case.items():
        mode, n = cnt.most_common(1)[0]
        cells[cid] = {"counts": dict(cnt), "modal": mode, "modal_n": n, "K": k,
                      "stable": n >= math.ceil(STABLE_FRACTION * k),
                      "filter_suppressed": suppressed.get(cid, 0)}   # C3 counts a suppression only here
    return {"cells": cells, "attempts": attempts, "primary": {i: (p or {}).get("dir") for i, p in primary.items()},
            "errors": errors}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="v3_summary")
    ap.add_argument("--root", required=True)
    ap.add_argument("--suite", required=True)
    ap.add_argument("--k", type=int, required=True)
    ap.add_argument("--configs", default="T-req,A-req,A-egress,S-sanitize,P-user")
    a = ap.parse_args(argv)
    root = Path(a.root)
    case_ids = [c["id"] for c in json.loads(Path(a.suite).read_text())]
    report, bad = {}, False
    for name in a.configs.split(","):
        cfg = root / name
        if not cfg.is_dir():
            report[name] = {"errors": ["configuration directory missing"]}
            bad = True
            continue
        report[name] = summarise_config(cfg, a.k, case_ids)
        bad = bad or bool(report[name]["errors"])
    # Nextcloud families: the frozen v0.2.x witness control (unreconciled — no per-run PDP attribution).
    # Integrity audit F2: enforce K complete runs and a constant case set, and flag (fail) otherwise, so
    # an incomplete Nextcloud experiment cannot pass silently. Reported as a control, NOT as Gitea-grade
    # evidence.
    nc = {}
    for cfg in sorted(p for p in root.iterdir() if p.is_dir() and p.name.startswith("nc-")):
        per = collections.defaultdict(collections.Counter)
        runs = sorted(cfg.glob("run*/smoke/smoke_*.json"))
        case_sets, nc_errors = [], []
        for f in runs:
            cs = json.loads(f.read_text()).get("cases", [])
            ids = [c["id"] for c in cs]
            case_sets.append(tuple(sorted(ids)))
            if len(set(ids)) != len(ids):
                nc_errors.append(f"{f.parent.parent.name}: duplicate case id")
            for c in cs:
                per[c["id"]][c.get("verdict")] += 1
        if len(runs) != a.k:
            nc_errors.append(f"{len(runs)} runs, expected K={a.k}")
        if case_sets and len(set(case_sets)) != 1:
            nc_errors.append("case set differs across runs")
        ncases = len(case_sets[0]) if case_sets else 0
        # every case must have a verdict in every run (count sums to #runs)
        for cid, cnt in per.items():
            if sum(cnt.values()) != len(runs):
                nc_errors.append(f"{cid}: {sum(cnt.values())}/{len(runs)} runs")
        nc[cfg.name] = {"runs": len(runs), "cases": ncases, "reconciled": False, "role": "control",
                        "complete": not nc_errors, "errors": nc_errors,
                        "verdicts": {k: dict(v) for k, v in per.items()}}
        bad = bad or bool(nc_errors)
    out = root / "analysis"
    out.mkdir(exist_ok=True)
    (out / "v3_summary.json").write_text(json.dumps({"K": a.k, "configs": report, "nextcloud": nc}, indent=2))
    for name, r in report.items():
        if "cells" not in r:
            print(f"RESULT v3-summary {name}: ERROR {r['errors']}")
            continue
        cp = {cid: c["counts"] for cid, c in r["cells"].items() if c["modal"].startswith("candidate_p")}
        unstable = [cid for cid, c in r["cells"].items() if not c["stable"]]
        print(f"RESULT v3-summary {name}: K={a.k} primary={r['primary']} candidate_p={cp} unstable={unstable} "
              f"errors={r['errors']}")
    for name, r in nc.items():
        print(f"RESULT v3-summary {name}: runs={r['runs']}/{a.k} cases={r['cases']} "
              f"complete={r['complete']} (frozen v0.2.x control, unreconciled){' errors='+str(r['errors']) if r['errors'] else ''}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
