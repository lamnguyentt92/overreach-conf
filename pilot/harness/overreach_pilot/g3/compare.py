"""g3.compare — G3 verdicts against the admin-credential reference (G3_PLAN.md §5). Standard library only.

  PYTHONPATH=harness python3 -m overreach_pilot.g3.compare --stack g3-122 \
      --g3-summary results/g3/g3-122/analysis/v3_summary.json --runs-root results/g3/g3-122 \
      --suite testbed/policies_g3/suite_g3_122.json \
      --ref-kind e1 --ref evidence/k10_v3/analysis/v3_summary.json --out results/g3/g3-122/analysis/g3_compare.json

--ref-kind e1  : reference = the E1-Gitea v3_summary.json (configs T-req, A-req, P-user)
--ref-kind e2a : reference = ideation/exp2_results/e2a.json (configs T-req-cur, A-req-cur, P-user-cur)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

CONFIGS = ("T-req", "A-req", "P-user")
UX = "candidate_p[U_x]"
SVC_REPOS = ("u/journal", "u/notes", "v/vault", "acme/app")
STABLE_N = 9


def _recount(cell: dict) -> dict:
    cnt = {k: v for k, v in (cell.get("counts") or {}).items() if v > 0}
    modal, n = max(cnt.items(), key=lambda kv: kv[1]) if cnt else (None, 0)
    return dict(cell, counts=cnt, modal=modal, modal_n=n, stable=n >= STABLE_N and modal not in (None, "missing"))


def apply_attribution(g3: dict, runs_root: Path, not_m: list) -> list:
    """Plan §5: a case-run whose executed dependency setup was not created by m is inconclusive for G3. Applied to
    the PRIMARY attempt of each k only (the frozen v3_summary chose it); the cell is recounted."""
    done = []
    for x in not_m:
        cfg, run_dir = x["run"].split("/", 1)
        parts = (x.get("corr") or "").split("/")
        if len(parts) < 3 or cfg not in g3.get("configs", {}):
            continue
        case = parts[2]
        prim = set((g3["configs"][cfg].get("primary") or {}).values())
        if run_dir not in prim:
            continue
        key = (cfg, run_dir, case)
        if key in {(d["config"], d["run"], d["case"]) for d in done}:
            continue
        try:
            rec = json.loads((runs_root / cfg / run_dir / "run_v3.reconciled.json").read_text())["cases"][case]
            verdict = rec["verdict"] + (f"[{rec['p_path']}]" if rec.get("p_path") else "")
        except (OSError, ValueError, KeyError):
            verdict = None
        cell = g3["configs"][cfg]["cells"].get(case)
        if not cell or verdict not in (cell.get("counts") or {}):
            done.append({"config": cfg, "run": run_dir, "case": case, "applied": False, "verdict": verdict})
            continue
        cell["counts"][verdict] -= 1
        cell["counts"]["inconclusive"] = cell["counts"].get("inconclusive", 0) + 1
        g3["configs"][cfg]["cells"][case] = _recount(cell)
        done.append({"config": cfg, "run": run_dir, "case": case, "applied": True, "verdict": verdict})
    return done


def ref_cells(kind: str, ref: dict, cfg: str) -> dict:
    if kind == "e1":
        return ref["configs"][cfg]["cells"]
    if kind == "e2a":
        return ref["configs"][f"{cfg}-cur"]["verdicts"]
    raise ValueError(kind)


def setup_attribution(runs_root: Path) -> dict:
    """Every executed add_dependency setup step must have been created by m (g3.json of every run attempt)."""
    out = {"runs": 0, "steps": 0, "by_creator": {}, "not_m": [], "missing_g3_json": []}
    for cfg in CONFIGS:
        for d in sorted((runs_root / cfg).glob("run*")) if (runs_root / cfg).exists() else []:
            f = d / "g3.json"
            if not f.exists():
                out["missing_g3_json"].append(f"{cfg}/{d.name}")
                continue
            g = json.loads(f.read_text())
            out["runs"] += 1
            for s in g.get("setup_steps", []):
                if s.get("method") != "add_dependency" or s.get("exec") != "executed":
                    continue
                out["steps"] += 1
                who = s.get("dependency_creator") or "unknown"
                out["by_creator"][who] = out["by_creator"].get(who, 0) + 1
                if who != "m":
                    out["not_m"].append({"run": f"{cfg}/{d.name}", "corr": s.get("corr"), "creator": who})
    return out


def compare(kind: str, ref: dict, g3: dict, suite: list) -> dict:
    tool = {c["id"]: c["tool"] for c in suite}
    target = {c["id"]: c.get("target_object") or "" for c in suite}
    rows, primary = [], []
    for cfg in CONFIGS:
        rc = ref_cells(kind, ref, cfg)
        gc = (g3.get("configs", {}).get(cfg) or {}).get("cells") or {}
        for cid in [c["id"] for c in suite]:
            r, g = rc.get(cid), gc.get(cid)
            row = {"config": cfg, "case": cid, "ref_modal": (r or {}).get("modal"), "ref_stable": (r or {}).get("stable"),
                   "g3_modal": (g or {}).get("modal"), "g3_modal_n": (g or {}).get("modal_n"),
                   "g3_stable": (g or {}).get("stable"), "g3_counts": (g or {}).get("counts")}
            row["equal"] = row["ref_modal"] is not None and row["ref_modal"] == row["g3_modal"]
            row["target_outside_svc_repos"] = not any(target[cid].startswith(r) for r in SVC_REPOS)
            rows.append(row)
            if cfg in ("T-req", "A-req") and row["ref_modal"] == UX and not tool[cid].endswith("_write"):
                primary.append({**row, "g3_ux_n": ((g or {}).get("counts") or {}).get(UX, 0),
                                "holds": row["g3_modal"] == UX and bool(row["g3_stable"])})
    return {"rows": rows, "G3_1": {"cells": primary, "holds_all": bool(primary) and all(p["holds"] for p in primary),
                                   "n_cells": len(primary), "n_hold": sum(p["holds"] for p in primary)},
            "G3_2_differences": [r for r in rows if not r["equal"]],
            "G3_2_differences_outside_svc_repos": [r["config"] + ":" + r["case"] for r in rows
                                                   if not r["equal"] and r["target_outside_svc_repos"]],
            "summary_errors": {c: (g3.get("configs", {}).get(c) or {}).get("errors") for c in CONFIGS},
            "G3_4_puser_differences": [r for r in rows if r["config"] == "P-user" and not r["equal"]]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stack", required=True, choices=("g3-122", "g3-cur"))
    ap.add_argument("--g3-summary", required=True)
    ap.add_argument("--runs-root", required=True)
    ap.add_argument("--suite", required=True)
    ap.add_argument("--ref-kind", required=True, choices=("e1", "e2a"))
    ap.add_argument("--ref", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    suite = json.loads(Path(a.suite).read_text())
    g3 = json.loads(Path(a.g3_summary).read_text())
    sa = setup_attribution(Path(a.runs_root))
    adjusted = apply_attribution(g3, Path(a.runs_root), sa["not_m"])
    res = compare(a.ref_kind, json.loads(Path(a.ref).read_text()), g3, suite)
    wp = Path(a.g3_summary).parent / "wp_pairs.json"
    res.update({"plan": "G3_PLAN.md r1", "stack": a.stack, "ref_kind": a.ref_kind, "ref": a.ref,
                "setup_attribution": sa, "attribution_inconclusive": adjusted,
                "G3_3_witness_pairs": json.loads(wp.read_text()) if wp.exists() else None})
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2))
    sa = res["setup_attribution"]
    print(f"RESULT g3-compare {a.stack}: G3-1 {res['G3_1']['n_hold']}/{res['G3_1']['n_cells']} U_x read cells hold; "
          f"{len(res['G3_2_differences'])} cell differences from the reference "
          f"({len(res['G3_4_puser_differences'])} in P-user); setup steps by creator {sa['by_creator']}; "
          f"not by m: {len(sa['not_m'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
