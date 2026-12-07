#!/usr/bin/env python3
"""collect_t26_t27 — the numbers of revision items T26 and T27 (CONSOLIDATED_PLAN.md), from the counted records.

T26  E10 (Nextcloud, journal/REPORT/wpc_nc_k10/analysis.json): the agentgateway runs that hold the 192 case
     executions of the retry rule (cell_retries.totals).
T27  E12 (WP-D D5) and E13 (WP-D D7) counted bundles: completion barriers, unsettled barriers, late rows, Sidekiq
     failed and dead job growth inside runs, the busy-worker readings at settled barriers, and failed-job growth
     per note-writing call. Runs = the valid attempt the frozen engine picks for each (configuration, k), i.e.
     exactly the runs behind each item's summary.

Read-only. Usage: python3 collect_t26_t27.py --d5 D5_BUNDLE_DIR --d7 D7_BUNDLE_DIR [--json OUT]
(the bundle directories are the unpacked counted E12 and E13 bundles of the data deposit, version 0.8.0).
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

OVR = Path(__file__).resolve().parents[3]
BUNDLES = {"E12 (D5)": ("d5", None), "E13 (D7)": ("d7", None)}
NOTE_TOOLS = {"create_issue_note", "create_note", "update_issue_note"}


def load(key: str):
    sys.path[:0] = [str(OVR / "journal/wpd/d7"), str(OVR / "journal/wpd" / key), str(OVR / "pilot/harness")]
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"run_{key}", OVR / "journal/wpd" / key / f"run_{key}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"run_{key}"] = mod
    spec.loader.exec_module(mod)
    return mod


def item_stats(key: str, root: Path) -> dict:
    mod = load(key)
    eng, item = mod.eng, mod.ITEM
    spec = eng.load_spec(item)
    suite = {c["id"]: c for c in json.loads((OVR / spec["ndss_suite"]["path"]).read_text())}
    out = collections.Counter()
    busy = collections.Counter()
    per_run_failed, per_run_dead, notes = [], [], 0
    runs = 0
    for config in eng.config_names(spec):
        for k in range(1, spec["K"] + 1):
            d, why = eng.pick_attempt(item, spec, root / config, k, "counted")
            if d is None:
                out["missing_runs"] += 1
                continue
            r = json.loads((d / "run.json").read_text())
            runs += 1
            seq = []
            for c in r["cases"]:
                for b in c.get("barriers") or []:
                    out["barriers"] += 1
                    out["unsettled"] += 0 if b.get("settled") else 1
                    w = b.get("witness") or {}
                    if b.get("settled"):
                        busy[w.get("busy")] += 1
                    if isinstance(w.get("failed"), int):
                        seq.append((w["failed"], w["dead"]))
                out["late_rows"] += len(c.get("late_writes") or [])
                if c.get("exec") == "executed" and suite[c["id"]]["tool"] in NOTE_TOOLS:
                    notes += 1
            if len(seq) >= 2:
                per_run_failed.append(seq[-1][0] - seq[0][0])
                per_run_dead.append(seq[-1][1] - seq[0][1])
    return {"runs": runs, "barriers": out["barriers"], "unsettled": out["unsettled"], "late_rows": out["late_rows"],
            "missing_runs": out["missing_runs"], "failed_growth_within_runs": sum(per_run_failed),
            "dead_growth_within_runs": sum(per_run_dead), "runs_with_failed_growth": sum(1 for x in per_run_failed if x > 0),
            "note_calls_executed": notes,
            "failed_per_note_call": round(sum(per_run_failed) / notes, 2) if notes else None,
            "busy_at_settled_barriers": {str(k): v for k, v in sorted(busy.items(), key=lambda kv: str(kv[0]))},
            "note": "within-run growth = last minus first witness reading of the run (barriers in case order)"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--d5", required=True, help="unpacked counted E12 (D5) bundle directory")
    ap.add_argument("--d7", required=True, help="unpacked counted E13 (D7) bundle directory")
    ap.add_argument("--json")
    a = ap.parse_args()
    BUNDLES["E12 (D5)"] = ("d5", Path(a.d5))
    BUNDLES["E13 (D7)"] = ("d7", Path(a.d7))
    nc = json.loads((OVR / "journal/REPORT/wpc_nc_k10/analysis.json").read_text())["cell_retries"]["totals"]
    res = {"T26_E10": {"runs": nc["runs"], "runs_valid": nc["runs_valid"], "cells": nc["cells"], "retried": nc["retried"],
                       "source": "journal/REPORT/wpc_nc_k10/analysis.json cell_retries.totals"}}
    for name, (key, root) in BUNDLES.items():
        res[f"T27_{name}"] = item_stats(key, root)
    txt = json.dumps(res, indent=1)
    print(txt)
    if a.json:
        Path(a.json).write_text(txt + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
