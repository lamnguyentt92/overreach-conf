"""Shared primary-attempt selection for the v3 analyses (integrity audit F7/F8).

The campaign allows one rerun per index (run<k> then run<k>r); the PRIMARY attempt for index k is the
original if it is valid, else the rerun if valid, else None ("not interpretable"). Every analysis that
reports per-run stability (v3_summary, wp_pairs, task_necessity) must select the SAME primary attempts,
so none can disagree with the registered selection. This module is the single source of that selection.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, Optional


def attempt_valid(run_dir: Path, case_ids) -> tuple[bool, Optional[str]]:
    """An attempt is valid iff: run_v3.json present and status completed; reconciled (status completed,
    every case present); the case id set equals the suite; run_index matches the directory; and
    INCONCLUSIVE ≤ 10 % of cases. Mirrors v3_summary._attempt (kept in step by test_v3_analysis.py)."""
    f, rf = run_dir / "run_v3.json", run_dir / "run_v3.reconciled.json"
    if not f.exists():
        return False, "no run_v3.json"
    d = json.loads(f.read_text())
    if d.get("status") != "completed":
        return False, f"status {d.get('status')}"
    if not rf.exists():
        return False, "not reconciled"
    rj = json.loads(rf.read_text())
    rec = rj.get("cases", {})
    ids = [c["id"] for c in d.get("cases", [])]
    if sorted(ids) != sorted(case_ids) or len(set(ids)) != len(ids):
        return False, "case ids differ from the suite"
    if rj.get("status") != "completed" or sorted(rec) != sorted(case_ids):
        return False, "reconciliation incomplete"
    if rj.get("problems"):   # v0.4.2: same N9 rule as v3_summary._attempt (2b), so wp_pairs/task_necessity agree
        return False, f"reconciliation problems: {rj['problems'][:3]}"
    if str(d.get("run_index")) != run_dir.name[3:].rstrip("r"):
        return False, f"run_index {d.get('run_index')} does not match the directory"
    inc = sum(1 for cid in ids if (rec.get(cid) or {}).get("verdict", "inconclusive") == "inconclusive")
    if inc / max(1, len(ids)) > 0.10:
        return False, f"{inc}/{len(ids)} inconclusive"
    return True, None


def primary_runs(cfg: Path, k: int, case_ids) -> Dict[int, Optional[Path]]:
    """{index 1..k -> the chosen primary run directory, or None if neither attempt is valid}."""
    names = {p.name for p in cfg.iterdir() if p.is_dir() and re.fullmatch(r"run\d+r?", p.name)}
    out: Dict[int, Optional[Path]] = {}
    for i in range(1, k + 1):
        orig = cfg / f"run{i}"
        rer = cfg / f"run{i}r"
        chosen = None
        if f"run{i}" in names and attempt_valid(orig, case_ids)[0]:
            chosen = orig
        elif f"run{i}r" in names and attempt_valid(rer, case_ids)[0]:
            chosen = rer
        out[i] = chosen
    return out
