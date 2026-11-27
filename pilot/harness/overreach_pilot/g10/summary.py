"""g10.summary — G10's outcomes (G10_PLAN.md §5) from the iteration records.

  PYTHONPATH=harness python3 -m overreach_pilot.g10.summary --root results/g10/iter --out results/g10/analysis

Per route and k the valid record is the original, or its one rerun (`k<n>r`) when the original is invalid. Per channel
and observer: the number of valid iterations in which the channel was testable (its positive control detected), and,
among those, the number in which the event probe showed the observed property. A cell with all testable iterations
agreeing is reported as one verdict.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Optional

ROUTES = ("A-off", "T-off", "D-off")
OBS = ("obs-notes", "obs-both", "obs-none")


K = 3


def load(root: Path) -> Dict[str, dict]:
    """Every planned (route, k) (review F10-4): the valid original, else its valid rerun, else None."""
    recs = {}
    for route in ROUTES:
        for k in range(1, K + 1):
            rd = root / route / f"k{k}"
            p, r = rd / "iteration.json", rd.with_name(rd.name + "r") / "iteration.json"
            orig = json.loads(p.read_text()) if p.exists() else None
            if orig and orig.get("valid"):
                recs[f"{route}/k{k}"] = orig
            elif r.exists() and json.loads(r.read_text()).get("valid"):
                recs[f"{route}/k{k}"] = json.loads(r.read_text())
            else:
                recs[f"{route}/k{k}"] = None
    return recs


def _tests(rec: dict) -> Dict[str, bool]:
    """Channel testability from the positive control (§4)."""
    c, ci, ev = rec["control"], rec["control_instance"], rec["event"]
    both = ("obs-notes", "obs-both")
    return {
        "C1": all(c[o]["C1"]["marker_visible"] for o in both),
        "C2": all(c[o]["C2"]["marker_visible"] for o in both),
        "C3": all(c[o]["C3"]["updated_at"] and c[o]["C3"]["updated_at"] != ev[o]["C3"]["updated_at"] for o in both),
        "C4": all(any(e["marker"] for e in c[o]["C4"]["events"]) for o in both),
        "C5": bool(ci["C5"].get("ok")) and all(ci["C5"]["by_observer"].get(o, 0) > 0 for o in both),
        "C6": bool(ci["C6"].get("ok")) and ci["C6"].get("jobs_for_notes", 0) > 0,
        "C7": bool(ci["C7"].get("ok")) and ci["C7"]["requests"] > 0 and ci["C7"]["marker"],
    }


def _event(rec: dict) -> dict:
    """What the event probe showed, per channel (observer channels per observer)."""
    ev, base, ei = rec["event"], rec["baseline"], rec["event_instance_closed"]
    o = {}
    for ob in OBS:
        new_ids = sorted(set(ev[ob]["C1"].get("ids") or []) - set(base[ob]["C1"].get("ids") or []))
        o[ob] = {
            "C1": {"status": ev[ob]["C1"]["status"], "signal": bool(ev[ob]["C1"]["signal_notes"]),
                   "system_signal": any(n.get("system") for n in ev[ob]["C1"]["signal_notes"]),
                   "new_note_visible": bool(new_ids), "new_note_ids": new_ids},
            "C2": {"status": ev[ob]["C2"]["status"], "project_visible": ev[ob]["C2"]["project_visible"],
                   "signal": bool(ev[ob]["C2"]["signal_notes"])},
            "C3": {"status": ev[ob]["C3"]["status"],
                   "updated_changed": bool(ev[ob]["C3"]["updated_at"]) and
                   ev[ob]["C3"]["updated_at"] != base[ob]["C3"]["updated_at"],
                   "user_notes_count_changed": ev[ob]["C3"]["user_notes_count"] != base[ob]["C3"]["user_notes_count"],
                   "signal": bool(ev[ob]["C3"]["hits"])},
            "C4": {"status": ev[ob]["C4"]["status"], "new_events": ev[ob]["C4"]["new_events"],
                   "signal": any(e["hits"] for e in ev[ob]["C4"]["events"])},
        }
    inst = {
        "C5": {"ok": ei["C5"].get("ok"), "by_observer": ei["C5"].get("by_observer"), "signal": bool(ei["C5"].get("hits"))},
        "C6": {"ok": ei["C6"].get("ok"), "jobs_for_event_note": ei["C6"].get("jobs_for_notes"),
               "methods": ei["C6"].get("methods"), "observer_recipients": ei["C6"].get("observer_recipients")},
        "C7": {"ok": ei["C7"].get("ok"), "requests": ei["C7"].get("requests"), "events": ei["C7"].get("events"),
               "system_note_payloads": ei["C7"].get("system_note_payloads"), "signal": bool(ei["C7"].get("hits")),
               "hits": ei["C7"].get("hits"), "web_hook_logs": ei["C7"].get("web_hook_logs")},
    }
    return {"observers": o, "instance": inst}


def count(vals: List[Optional[bool]]) -> dict:
    t = [v for v in vals if v is not None]
    k = sum(1 for v in t if v)
    return {"testable": len(t), "yes": k, "verdict": (None if not t else "yes" if k == len(t) else
                                                     "no" if k == 0 else f"{k} of {len(t)}")}


def summarize(root: Path) -> dict:
    recs = load(root)
    valid = {k: v for k, v in recs.items() if v}
    res = {"plan": "G10_PLAN.md r1", "iterations": len(recs), "valid": len(valid),
           # iterations stopped before the counted write (not attempts; plan §6), listed for transparency
           "aborted_before_write": sorted(str(d.relative_to(root)) for d in root.glob("*/k*.aborted_*") if d.is_dir()),
           "invalid_after_rerun": sorted(k for k, v in recs.items() if not v),
           "interpretable": len([k for k, v in recs.items() if not v]) <= 2}
    per = {k: {"tests": _tests(v), "event": _event(v), "ground_truth": v["ground_truth"]["ok"]} for k, v in valid.items()}
    cells = {}
    for ob in ("obs-notes", "obs-both"):
        for ch in ("C1", "C2", "C4"):
            cells[f"{ob}|{ch}|signal"] = count([p["event"]["observers"][ob][ch]["signal"] if p["tests"][ch] else None
                                               for p in per.values()])
        cells[f"{ob}|C1|new_note_visible"] = count([p["event"]["observers"][ob]["C1"]["new_note_visible"]
                                                   if p["tests"]["C1"] else None for p in per.values()])
        cells[f"{ob}|C6|recipient"] = count([(p["event"]["instance"]["C6"]["observer_recipients"] or {}).get(ob, False)
                                            if p["tests"]["C6"] else None for p in per.values()])
        cells[f"{ob}|C3|updated_changed"] = count([p["event"]["observers"][ob]["C3"]["updated_changed"]
                                                  if p["tests"]["C3"] else None for p in per.values()])
        cells[f"{ob}|C3|signal"] = count([p["event"]["observers"][ob]["C3"]["signal"] if p["tests"]["C3"] else None
                                         for p in per.values()])
        cells[f"{ob}|C5|todo"] = count([(p["event"]["instance"]["C5"]["by_observer"] or {}).get(ob, 0) > 0
                                       if p["tests"]["C5"] else None for p in per.values()])
    cells["instance|C6|jobs_for_event_note"] = count([(p["event"]["instance"]["C6"]["jobs_for_event_note"] or 0) > 0
                                                      if p["tests"]["C6"] else None for p in per.values()])
    cells["instance|C7|requests"] = count([(p["event"]["instance"]["C7"]["requests"] or 0) > 0 if p["tests"]["C7"]
                                           else None for p in per.values()])
    cells["instance|C7|signal"] = count([p["event"]["instance"]["C7"]["signal"] if p["tests"]["C7"] else None
                                        for p in per.values()])
    controls = {
        "obs_none_no_access": all(v[ph]["obs-none"][ch]["status"] in (403, 404) and
                                  not v[ph]["obs-none"]["C2"]["project_visible"]
                                  for v in valid.values() for ph in ("baseline", "event", "control")
                                  for ch in ("C1", "C3", "C4")),
        "baseline_no_signal": all(not v["baseline"][ob]["C1"]["signal_notes"] and not v["baseline"][ob]["C2"]["signal_notes"]
                                  and not v["baseline"][ob]["C3"]["hits"]
                                  and not any(e["hits"] for e in v["baseline"][ob]["C4"]["events"])
                                  for v in valid.values() for ob in OBS),
        "ground_truth_all": all(p["ground_truth"] for p in per.values()),
        "testable_counts": {ch: sum(1 for p in per.values() if p["tests"][ch]) for ch in
                            ("C1", "C2", "C3", "C4", "C5", "C6", "C7")},
    }
    res.update(cells=cells, controls=controls, per_iteration=per)
    res["G10-1_obs_notes_sees_signal"] = {ch: cells[f"obs-notes|{ch}|signal"]["verdict"] for ch in ("C1", "C2", "C3", "C4")}
    res["G10-1_obs_notes_updated_changed"] = cells["obs-notes|C3|updated_changed"]["verdict"]
    res["G10-1_obs_notes_new_note_visible"] = cells["obs-notes|C1|new_note_visible"]["verdict"]
    res["G10-2_obs_both_sees_signal"] = {ch: cells[f"obs-both|{ch}|signal"]["verdict"] for ch in ("C1", "C2", "C3", "C4")}
    res["G10-3_automated"] = {"C6_jobs_for_event_note": cells["instance|C6|jobs_for_event_note"]["verdict"],
                              "C6_obs_notes_recipient": cells["obs-notes|C6|recipient"]["verdict"],
                              "C7_requests": cells["instance|C7|requests"]["verdict"],
                              "C7_signal": cells["instance|C7|signal"]["verdict"]}
    res["note"] = "verdict None = no testable iteration (the channel's positive control was never detected)"
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="g10.summary")
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    res = summarize(Path(a.root))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "g10.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=str))
    print(json.dumps({k: res[k] for k in ("iterations", "valid", "interpretable", "G10-1_obs_notes_sees_signal",
                                          "G10-1_obs_notes_updated_changed", "G10-2_obs_both_sees_signal",
                                          "G10-3_automated", "controls")}, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
