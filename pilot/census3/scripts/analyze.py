#!/usr/bin/env python3
"""Census-3 analysis (frozen with the plan, before any server is coded). Standard library only.

    python3 -I analyze.py CODING.jsonl VALIDATION.jsonl RECALL.jsonl AUTO.jsonl POP_SUMMARY.json OUT.json

CODING.jsonl  one row per drawn unit, coder 1:
  {order, unit, category, multi_user: MULTI|NOT|UNKNOWN, codable: bool, axis1: PROJ-REL|PROJ-CONTAIN|
   PROJ-EXPAND|NONE|UNCLEAR, cred: SHARED|PER_USER|BOTH|UNKNOWN, ...evidence}
VALIDATION.jsonl  the validation units coded blind by coder 2 (same fields)
RECALL.jsonl  {unit, multi_user: MULTI|NOT|UNKNOWN} for the 100 seeded unflagged units
AUTO.jsonl    {unit, proj_auto: bool} from the frozen detector (may be empty: Tier 2 not run)
Estimands (plan §6): E1 PROJ proportion; E1 sensitivity (UNCLEAR as NONE / as PROJ); E2 PROJ∧SHARED-capable;
E3 per category; reliability (κ binary + 4-class, pre-adjudication) and coder bounds; E5 screen recall;
E4 detector precision/recall + Rogan–Gladen corrected prevalence over the AUTO population.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stats  # noqa: E402

PROJ = ("PROJ-REL", "PROJ-CONTAIN", "PROJ-EXPAND")


def load(p):
    p = Path(p)
    return [json.loads(l) for l in p.open() if l.strip()] if p.exists() else []


def eligible(r):
    return r.get("multi_user") == "MULTI" and r.get("codable") is True


def is_proj(r):
    return r.get("axis1") in PROJ


def ci(k, n):
    p, lo, hi = stats.wilson(k, n)
    return {"k": k, "n": n, "p": p, "lo": lo, "hi": hi}


def analyse(coding, validation, recall, auto, pop):
    el = [r for r in coding if eligible(r)]
    decided = [r for r in el if r.get("axis1") != "UNCLEAR"]
    unclear = len(el) - len(decided)
    k = sum(map(is_proj, decided))
    out = {"drawn": len(coding),
           "excluded": {"not_multi_user": sum(r.get("multi_user") == "NOT" for r in coding),
                        "multi_user_unknown": sum(r.get("multi_user") == "UNKNOWN" for r in coding),
                        "uncodable": sum(r.get("multi_user") == "MULTI" and r.get("codable") is not True for r in coding),
                        "unclear": unclear},
           "E1": ci(k, len(decided)),
           "E1_sensitivity": {"unclear_as_none": ci(k, len(el)), "unclear_as_proj": ci(k + unclear, len(el))},
           "E2_proj_and_shared_capable": ci(sum(is_proj(r) and r.get("cred") in ("SHARED", "BOTH") for r in decided),
                                            len(decided)),
           "E3_by_category": {}, "axis1_counts": {}}
    for r in decided:
        out["axis1_counts"][r["axis1"]] = out["axis1_counts"].get(r["axis1"], 0) + 1
    for cat in sorted({r.get("category") for r in decided}):
        rows = [r for r in decided if r.get("category") == cat]
        out["E3_by_category"][cat] = ci(sum(map(is_proj, rows)), len(rows))
    # reliability: units coded by both coders, both eligible and decided
    c1 = {r["unit"]: r for r in decided}
    pairs = [(c1[v["unit"]], v) for v in validation if v["unit"] in c1 and eligible(v) and v.get("axis1") != "UNCLEAR"]
    if pairs:
        a = [is_proj(x) for x, _ in pairs]; b = [is_proj(y) for _, y in pairs]
        out["reliability"] = {"n": len(pairs),
                              "kappa_binary": stats.cohen_kappa(a, b),
                              "kappa_4class": stats.cohen_kappa([x["axis1"] for x, _ in pairs], [y["axis1"] for _, y in pairs]),
                              "agreement": sum(x == y for x, y in zip(a, b)) / len(pairs),
                              "bounds_validation": stats.bounds(a, b)}
    # E5 screen recall: multi-user share among unflagged units -> estimated multi-user units the screen missed
    rc = [r for r in recall if r.get("multi_user") in ("MULTI", "NOT")]
    if rc:
        m = sum(r["multi_user"] == "MULTI" for r in rc)
        out["E5_unflagged_multi_user"] = {**ci(m, len(rc)),
                                          "estimated_missed_units": round(m / len(rc) * pop.get("unflagged", 0))}
    # E4 detector (Tier 2): validated on Tier-1 gold; corrected prevalence over the AUTO population
    au = {r["unit"]: bool(r["proj_auto"]) for r in auto}
    gold_pairs = [(is_proj(r), au[r["unit"]]) for r in decided if r["unit"] in au]
    if gold_pairs and auto:
        g = [x for x, _ in gold_pairs]; d = [y for _, y in gold_pairs]
        se, sp = stats.se_sp(g, d)
        tp = sum(x and y for x, y in gold_pairs); fp = sum((not x) and y for x, y in gold_pairs)
        p_obs = sum(au.values()) / len(au)
        out["E4_detector"] = {"validated_on": len(gold_pairs), "sensitivity": se, "specificity": sp,
                              "precision": tp / (tp + fp) if tp + fp else float("nan"),
                              "auto_population": len(au), "p_obs": p_obs,
                              "corrected": stats.rogan_gladen(p_obs, se, sp),
                              "corrected_ci": stats.bootstrap_rg(g, d, p_obs)}
    return out


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    res = analyse(load(a[0]), load(a[1]), load(a[2]), load(a[3]), json.loads(Path(a[4]).read_text()))
    Path(a[5]).write_text(json.dumps(res, indent=2))
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
