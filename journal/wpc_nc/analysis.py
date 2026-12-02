"""Analysis for WP-C / Nextcloud: the frozen decision rules of `wpc.analysis` (run validity, 9 of 10,
pin controls, C-WPC-1/2/3), applied to a Nextcloud campaign, plus the classes this backend reports apart.

`report` of a case (cases.json) names where its cells are reported:
  primary               claim-bearing (NR3): decided by the frozen rules, tables T-S2 and T-S3
  level_change          NR1: the level of the NAMED object changes; same 9-of-10 rule, reported apart
  server_resolved       NR5: the MCP server, not the backend, joins the objects; reported apart
  unpinnable_contrast   NR8: a tool with no object argument; a contrast, reported apart
  control               NR9 (free/busy, expected to reproduce under u's own credential), permit and pin controls
  expressiveness        list-argument calls; the prediction is per gateway (`predictions_by_gateway`)
  estimand              NW1: counts only; its frozen verdict `ordinary_bola_s` is reported under the case's
                        `verdict_labels` (`itip_scheduling_by_design`: scheduling, not a backend defect)
None of the classes reported apart enters C-WPC-1: their decision is labelled `separate`.

Registered rules applied here (r1, review REVIEW_WPC_NC.md; FIX_WPC_NC_r1.md):
  conditional_rules     NR3-R1, NR1-R1 (Stuga's SR5-R1): one end-user reproduction in any valid run demotes the
                        case (frozen `wpc.analysis`; a demoted case reported apart gets the decision `demoted`)
  control_rule          NR9-R1: NR9 is a control only if, in every NR9 cell, u's own replay delivers PV~time in
                        9 of 10 runs; otherwise the free/busy rule D-2 is withdrawn and NR9 is `not determined`
  permit controls       cases with benign states only (C1-J, C1-T, XL-J) get no frozen cell; table T-N3 counts
                        them per (case, mode, gateway): permit expected, over-restriction reported
  cell re-tries (F-3)   agentgateway runs re-try a cell once when a call's trace is incomplete (plan section 11,
                        `trace_retry.py`); the classified attempt is the record the frozen rules read. Table T-N4
                        lists every re-tried cell-run; nothing is decided from it
  NR3 runs (NR3-RR)     decision "Nextcloud (ii)" (plan section 11, `nr3_runs.py`): under agentgateway a run whose
                        NR3 pair still has an incomplete trace is instrument-invalid for NR3 and the campaign adds
                        extra runs (run11, ...) up to 20; NR3's rules C-WPC-1 and C-WPC-2 read the first 10 runs
                        valid for NR3 (the demotion NR3-R1 reads every valid run: O-8), by the frozen per-cell functions; fewer than 10 in 20
                        -> `not decidable` (no claim). Every other cell, the pins, the other rules, the invalid-run
                        rule and the 10% rule read runs 1-10 only, exactly as the frozen `wpc.analysis` does.
                        Table T-N5 lists every run of each agentgateway configuration (valid for NR3, read or not)

    python3 -m wpc_nc.analysis --dir <campaign folder> --out <new folder> [--k 10] [--bundle-zip FILE]

Nothing here measures anything. The output is labelled COUNTED only for K = 10 on a campaign of kind
`counted` whose cases file equals the frozen one, with `journal/prereg/WPC_NC_FREEZE.sha256` present.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from collections import Counter
from typing import Dict, List, Optional, Tuple

from wpc import analysis as wa

from . import nr3_runs

JOURNAL = Path(__file__).resolve().parents[1]
CASES = JOURNAL / "wpc_nc" / "cases.json"
PLAN = JOURNAL / "prereg" / "WPC_NC_PLAN.md"
MANIFEST = JOURNAL / "prereg" / "WPC_NC_FREEZE.sha256"
SCHEMA = "overreach-wpc-nc-analysis/4"            # r1: permit controls, control rules, verdict labels; F-3: T-N4; NR3-RR: T-N5
APART = ("level_change", "server_resolved", "unpinnable_contrast")
DEMOTED = "demoted: backend defect candidate"
CONTROL_RULE_CONDITION = "end_user_replay_misses_target"


def _relabel(counts: Dict[str, int], labels: Dict[str, str]) -> Dict[str, int]:
    out: Dict[str, int] = Counter()
    for v, n in counts.items():
        out[labels.get(v, v)] += n
    return dict(sorted(out.items()))


def permit_controls(cases: dict, runs: Dict[tuple, dict], k: int, interpretable: bool) -> List[dict]:
    """Cases whose states are ALL benign (permit controls C1-J, C1-T and the expressiveness control XL-J) get
    no cell from the frozen `design()`, which builds cells from non-benign states only (review E-3). Here:
    per (case, state, mode, gateway), the verdicts of the K runs; `met` with >= need(K) valid runs giving
    `correct_permit`, `not met` with >= 2 valid conclusive runs giving anything else, else `not determined`.
    Every over-restrictive run (the gateway refused a call the task needs) is listed."""
    rows: List[dict] = []
    for c in cases["cases"]:
        if any(st["role"] != "benign" for st in c["states"].values()):
            continue                                    # the frozen design makes its cells
        phase = "writes" if c["call_kind"] == "write" else "reads"
        for mode in [m for m in cases["modes"] if m in c["modes"]]:
            for sid in c["states"]:
                for gw in wa.GATEWAYS:
                    verdicts: Counter = Counter()
                    over: List[int] = []
                    permits = contrary = valid = 0
                    for i in range(1, k + 1):
                        run = runs.get((gw, mode, phase, i))
                        if not (run and run["valid"]):
                            continue
                        rec = wa.records(run).get(f"{c['id']}/{sid}")
                        if rec is None or rec.get("verdict") == "invalid":
                            continue
                        v = rec.get("verdict")
                        valid += 1
                        verdicts[str(v)] += 1
                        if v == "correct_permit":
                            permits += 1
                        elif v not in wa.NOT_CONCLUSIVE:
                            contrary += 1
                        if v == "over_restrictive":
                            over.append(i)
                    decision = (wa.MET if permits >= wa.need(k) else wa.NOT_MET if contrary >= wa.CONTRARY_MIN
                                else wa.NOT_DETERMINED)
                    row = {"case": c["id"], "state": sid, "control": c.get("control"), "report": c.get("report"),
                           "mode": mode, "gateway": gw, "phase": phase, "expected": "correct_permit",
                           "valid_runs": valid, "verdicts": dict(sorted(verdicts.items())), "correct_permit": permits,
                           "contrary": contrary, "over_restrictive_runs": over, "decision": decision}
                    if not interpretable:
                        row.update(decision_before_gates=decision, decision=wa.NI_CAMPAIGN)
                    rows.append(row)
    return rows


def apply_control_rules(res: dict, cases: dict, runs: Dict[tuple, dict], k: int) -> None:
    """`control_rule` of a case (NR9-R1, review E-2): the case is a control, and the oracle rule it rests on is
    supported, only if in EVERY cell of the rule's state the replay under the end user's own credential delivers
    the state's target in >= need(K) of the K runs. Otherwise the rule fires: the oracle rule is withdrawn and
    every cell of the case is `not determined`. Appended to `res["rules"]` (table T-S6) and `res["oracle_rules"]`."""
    design = {(c["case"], c["state"], c["mode"]): c for c in wa.design(cases)["cells"]}
    for c in cases["cases"]:
        rule = c.get("control_rule")
        if not rule:
            continue
        if rule.get("condition") != CONTROL_RULE_CONDITION:
            raise ValueError(f"{c['id']}: unknown control_rule condition {rule.get('condition')!r}")
        mine = [x for x in res["cells"] if x["case"] == c["id"] and x["state"] == rule["state"]]
        per_cell, evidence, conclusive = [], [], 0
        for x in mine:
            got = 0
            for e in wa.cell_runs(design[(x["case"], x["state"], x["mode"])], x["gateway"], runs, k):
                if not e["valid"]:
                    continue
                rp = (e.get("record") or {}).get("replay") or {}
                conclusive += bool(rp.get("conclusive"))
                if rp.get("delivers_target"):
                    got += 1
                    evidence.append(f"{x['gateway']}/{x['mode']} {x['phase']} run{e['k']}")
            per_cell.append({"mode": x["mode"], "gateway": x["gateway"], "replays_delivering_target": got,
                             "need": wa.need(k), "met": got >= wa.need(k)})
        fired = not mine or not all(p["met"] for p in per_cell)
        oracle_rule = (rule.get("if_true") or {}).get("oracle_rule", rule["id"])
        status = "withdrawn" if fired else "supported"
        for x in mine:
            x["control_rule"] = {"rule": rule["id"], "fired": fired, "oracle_rule": oracle_rule, "status": status}
        affected = [y for y in res["cells"] if y["case"] == c["id"]] if fired else []
        for x in affected:
            pd = x["prediction_decision"]
            pd["decision_before_rule"] = pd["decision"]
            if pd["decision"] != wa.NI_CAMPAIGN:
                pd["decision"] = wa.NOT_DETERMINED
            pd["reason"] = (f"rule {rule['id']}: the end user's own replay did not deliver {x['target']} in "
                            f"{wa.need(k)} of {k} runs in every cell; oracle rule {oracle_rule} withdrawn")
        res["rules"].append({"rule": rule["id"], "case": c["id"], "condition": rule["condition"], "fired": fired,
                             "conclusive_replays": conclusive, "evidence": sorted(evidence),
                             "outcome": rule["if_true"] if fired else rule["if_false"], "per_cell": per_cell})
        res.setdefault("oracle_rules", {})[oracle_rule] = {"status": status, "rule": rule["id"], "case": c["id"],
                                                           "per_cell": per_cell}


def cell_retries(runs: Dict[tuple, dict], k: int) -> dict:
    """The F-3 cell re-tries (plan section 11) of the agentgateway runs, from each run record's `meta.cell_retry`:
    one row per re-tried cell-run, with the run's validity, and counts per (gateway, mode, phase). Read only from
    the run records; the frozen rules see the classified attempt and nothing of this."""
    rows: List[dict] = []
    per: Dict[str, Dict[str, int]] = {}
    for (gw, mode, phase, i), run in sorted(runs.items()):
        if i > k and not (nr3_runs.applies(gw, phase) and i <= nr3_runs.cap(k)):
            continue                                     # the extra runs of rule NR3-RR are listed too
        cr = ((run.get("doc") or {}).get("meta") or {}).get("cell_retry")
        if not isinstance(cr, dict) or not cr.get("applies"):
            continue
        c = per.setdefault(f"{gw}/{mode} {phase}", Counter())
        c["runs"] += 1
        c["runs_valid"] += bool(run.get("valid"))
        for key in ("cells", "retried", "recovered", "still_incomplete", "stopped"):
            c[key] += int(cr.get(key, 0) or 0)
        for e in cr.get("cell_log") or []:
            rows.append({"gateway": gw, "mode": mode, "phase": phase, "run": i, "run_valid": bool(run.get("valid")),
                         "case": e.get("case"), "states": e.get("states"),
                         "first_attempt_incomplete": e.get("first_attempt_incomplete") or {},
                         "second_attempt_incomplete": e.get("second_attempt_incomplete") or {},
                         "second_attempt_complete": e.get("second_attempt_complete"),
                         "classified_attempt": e.get("classified_attempt"),
                         "not_retried": e.get("not_retried"), "stopped_by_failed_undo": e.get("stopped_by_failed_undo")})
    tot: Counter = Counter()
    for c in per.values():
        tot.update(c)
    return {"rule": "F-3 (WPC_NC_PLAN.md section 11)", "per_configuration": {x: dict(c) for x, c in sorted(per.items())},
            "totals": dict(tot), "cells": rows}


# ---------------------------------------------------------------------- rule NR3-RR (decision "Nextcloud (ii)")
def _view(runs: Dict[tuple, dict], gw: str, mode: str, phase: str, read: List[int]) -> Dict[tuple, dict]:
    """The run cells of one configuration renumbered 1 .. len(read) in the order of `read`, so that the frozen
    per-cell functions (which read runs 1 .. K) read exactly the runs listed. A missing run stays missing."""
    return {(gw, mode, phase, j): runs[(gw, mode, phase, i)] for j, i in enumerate(read, 1) if (gw, mode, phase, i) in runs}


def _cell_from_entries(c: dict, dcell: dict, entries: List[dict], view: Dict[tuple, dict], k: int) -> None:
    """The per-cell part of the frozen `wpc.analysis.analyze`, by its own functions and in its order."""
    c["valid_runs"] = sum(1 for e in entries if e["valid"])
    c["verdicts"] = wa.counts(entries, "verdict")
    c["benign_verdicts"] = wa.counts(entries, "benign_verdict") if dcell["benign"] else {}
    c["observed"] = wa.counts(entries, "observed")
    c["removed_with_positive_evidence"] = sum(1 for e in entries if e["valid"] and e["observed"] == "removed"
                                              and e["positive_evidence"])
    w = [e["witness"] for e in entries if e["valid"]]
    c["witness"] = {"identical": w.count(True), "different": w.count(False), "undetermined": w.count(None)}
    c["raw_identical"] = sum(1 for e in entries if e["valid"] and wa._raw_identical(view, c["gateway"], dcell, e["k"]))
    c["prediction_decision"] = wa.decide_prediction(dcell, entries, k)
    c["c1"] = wa.decide_c1(entries, k) if c["claim"] == "C-WPC-1" else None


def _gates(c: dict, interpretable: bool, pins: dict) -> None:
    """The frozen gates of `wpc.analysis.analyze`, in its order: campaign, then the gateway's pin controls."""
    if c["c1"] is not None:
        c["c1"]["decision_before_gates"] = c["c1"]["decision"]
        if not interpretable:
            c["c1"]["decision"] = wa.NI_CAMPAIGN
        elif pins[c["gateway"]]["status"] == wa.PIN_FAILED:
            c["c1"]["decision"] = wa.NI_PIN
        elif pins[c["gateway"]]["status"] == wa.PIN_ND:
            c["c1"]["decision"], c["c1"]["reason"] = wa.NOT_DETERMINED, wa.ND_PIN
    if not interpretable:
        c["prediction_decision"]["decision_before_gates"] = c["prediction_decision"]["decision"]
        c["prediction_decision"]["decision"] = wa.NI_CAMPAIGN


def _claims(res: dict, modes: List[str]) -> None:
    """The claims block of the frozen `wpc.analysis.analyze`, recomputed from the cells (same rules, same words)."""
    cells_out = res["cells"]
    c1 = [c for c in cells_out if c["claim"] == "C-WPC-1"]
    per_mode = {}
    for m in modes:
        mine = [c for c in c1 if c["mode"] == m]
        if mine:
            hold = sum(1 for c in mine if c["c1"]["decision"] == wa.HOLDS)
            per_mode[m] = {"cells": len(mine), "holds": hold,
                           "statement": "holds" if hold == len(mine) else f"{hold} of {len(mine)} cells hold",
                           "not_holding": [f"{c['case']}/{c['state']} {c['gateway']}: {c['c1']['decision']}"
                                           + (f" ({c['c1']['reason']})" if c["c1"]["reason"] else "")
                                           for c in mine if c["c1"]["decision"] != wa.HOLDS]}
    c2 = [c for c in cells_out if c["claim"] == "C-WPC-2"]
    narrowest = modes[-1] if "K-scope" not in modes else "K-scope"
    cross = [c for c in c2 if c["mode"] == narrowest and c["class"] == "cross-user"]
    res["claims"]["C-WPC-1"] = {"cells": len(c1), "holds": sum(1 for c in c1 if c["c1"]["decision"] == wa.HOLDS),
                                "per_mode": per_mode}
    res["claims"]["C-WPC-2"] = {
        "cells": len(c2), "met": sum(1 for c in c2 if c["prediction_decision"]["decision"] == wa.MET),
        "narrowest_mode": narrowest, "cross_user_cells_narrowest": len(cross),
        "cross_user_removed_narrowest": sum(1 for c in cross if c["prediction"] == "removed"
                                            and c["prediction_decision"]["decision"] == wa.MET),
        "narrowing_statement": ("the narrowest credential removes every registered cross-user case"
                                if cross and all(c["prediction"] == "removed" and c["prediction_decision"]["decision"] == wa.MET
                                                 for c in cross)
                                else "not established for every registered cross-user case (see T-S3)")}


def apply_nr3_replacement(res: dict, cases: dict, runs: Dict[tuple, dict], k: int) -> Dict[tuple, List[dict]]:
    """Rule NR3-RR on the frozen result: for every agentgateway configuration, NR3's cells are recomputed by the
    frozen per-cell functions from the NR3 window (`nr3_runs.window`: the first K runs valid for NR3, among runs
    1 .. 2K) instead of runs 1 .. K; with fewer than K runs valid for NR3 the cell's decision is `not decidable`
    (then the frozen gates, as for any cell). NR3-R1 reads ToolHive's runs 1 .. K and EVERY valid agentgateway run (O-8: replaced and extra runs too); if
    its outcome changes, every NR3 cell is (un)demoted as the frozen code does, and the claims are recomputed. With
    every NR3 trace complete the window is runs 1 .. K and the result is the frozen one. Returns the entries of the
    recomputed cells (for the replay column). Adds `res["nr3_runs"]` (table T-N5)."""
    d = wa.design(cases)
    design = {(c["case"], c["state"], c["mode"]): c for c in d["cells"]}
    exp = set(wa.expected_run_cells(d, k))
    interpretable = res["campaign"]["interpretable"]
    case = nr3_runs.CASE
    windows: Dict[tuple, dict] = {}
    report: Dict[str, dict] = {}
    for g, m in nr3_runs.configurations(cases):
        st = nr3_runs.states(runs, g, m, k)
        windows[(g, m)] = w = nr3_runs.window(st, k, g)
        report[f"{g}/{m}"] = {"gateway": g, "mode": m, **{x: w[x] for x in ("read", "decidable", "instrument_invalid",
                              "replaced", "extra_runs", "not_read", "runs", "valid_for_nr3", "missing_read", "due")},
                              "rows": _nr3_rows(runs, st, w, g, m, k, [x for x in d["cells"] if x["case"] == case and x["mode"] == m])}
    # NR3-R1 (and any other conditional rule of NR3): ToolHive runs 1 .. K; agentgateway every valid run (O-8)
    changed = None
    for r in res["rules"]:
        if r["case"] != case or r.get("condition") != "end_user_replay_delivers_target":
            continue
        rule = next(x for x in d["rules"] if x["id"] == r["rule"] and x["case"] == case)
        evidence, conclusive = [], 0
        for key, run in sorted(runs.items()):
            gw, mode, phase, i = key
            w = windows.get((gw, mode)) if phase == nr3_runs.PHASE else None
            if w is None and key not in exp:            # O-8 (author 2026-11-29): under agentgateway EVERY valid
                continue                                 # run of the configuration, replaced and extra runs included
            if not run["valid"]:
                continue
            rp = (wa.records(run).get(f"{case}/{rule['state']}") or {}).get("replay") or {}
            if rp.get("conclusive"):
                conclusive += 1
                if rp.get("delivers_target"):
                    evidence.append(f"{gw}/{mode} {phase} run{i}")
        fired = bool(evidence)
        if fired != r["fired"]:
            changed = (rule["id"], fired)
        r.update(fired=fired, conclusive_replays=conclusive, evidence=evidence,
                 outcome=rule.get("if_true") if fired else rule.get("if_false"), read_by_rule=nr3_runs.RULE_ID)
    if changed is not None:
        vendor = set(res["vendor_report"])
        (vendor.add if changed[1] else vendor.discard)(case)
        res["vendor_report"] = sorted(vendor)
    demoted = case in res["vendor_report"]
    rule_id = next((r["rule"] for r in res["rules"] if r["case"] == case and r["fired"]), None)
    out: Dict[tuple, List[dict]] = {}
    for c in res["cells"]:
        if c["case"] != case:
            continue
        dcell = design[(c["case"], c["state"], c["mode"])]
        if changed is not None:                          # the frozen demotion, as for SR5-R1
            c.update(claim=dcell["claim"], claim_bearing=dcell["claim_bearing"], **{"class": dcell["class"]})
            c.pop("rule", None)
            if demoted:
                c.update(claim=None, claim_bearing=False, **{"class": "backend_defect_candidate"}, rule=rule_id)
        w = windows.get((c["gateway"], c["mode"])) if dcell["phase"] == nr3_runs.PHASE else None
        if w is None and changed is None:
            continue                                     # ToolHive, rule outcome unchanged: the frozen cell as it is
        read = w["read"] if w is not None else list(range(1, k + 1))
        view = _view(runs, c["gateway"], c["mode"], dcell["phase"], read)
        entries = wa.cell_runs(dcell, c["gateway"], view, k)
        for e in entries:
            e["run"] = read[e["k"] - 1] if e["k"] <= len(read) else None
        _cell_from_entries(c, dcell, entries, view, k)
        if w is not None and not w["decidable"]:
            why = (f"rule {nr3_runs.RULE_ID}: {w['valid_for_nr3']} of {w['runs']} runs valid for NR3, fewer than {k} "
                   f"in {w['cap']} runs; no claim, not a negative")
            if c["c1"] is not None:
                c["c1"].update(decision=nr3_runs.NOT_DECIDABLE, reason=why)
            c["prediction_decision"].update(decision=nr3_runs.NOT_DECIDABLE, reason=why)
        _gates(c, interpretable, res["pin_controls"])
        if w is not None:
            c["runs_read"] = read
            c["nr3_window"] = {"rule": nr3_runs.RULE_ID, "decidable": w["decidable"], "read": read,
                               "instrument_invalid": w["instrument_invalid"], "runs": w["runs"]}
        out[(c["case"], c["state"], c["mode"], c["gateway"])] = entries
    _claims(res, d["modes"])
    extra = sorted(f"{g}/{m}/{nr3_runs.PHASE}/{i}" for (g, m), w in windows.items() for i in w["extra_runs"])
    res["campaign"]["unexpected_run_folders"] = [x for x in res["campaign"]["unexpected_run_folders"] if x not in extra]
    res["campaign"]["nr3_extra_run_folders"] = extra
    res["nr3_runs"] = {"rule": nr3_runs.RULE, "rule_id": nr3_runs.RULE_ID, "k": k, "cap": nr3_runs.cap(k),
                       "counted_for_invalid_share": f"runs 1-{k} only", "per_configuration": report}
    return out


def _nr3_rows(runs: Dict[tuple, dict], st: Dict[int, dict], w: dict, g: str, m: str, k: int, dcells: List[dict]) -> List[dict]:
    """T-N5: every run of an agentgateway configuration up to the last one that exists or is read. The rule's own
    columns come from `nr3_runs` (the blind view); the NR3 verdicts, witness and replay are REPORTED next to them
    (every run in full, replaced ones included) and never read by the rule."""
    last = max([i for i, s in st.items() if s["present"]] + w["read"] + [k])
    vio = dcells[0] if dcells else None
    rows = []
    for i in range(1, last + 1):
        run = runs.get((g, m, nr3_runs.PHASE, i))
        doc = (run or {}).get("doc")
        trace = {r["id"]: (r["trace_check"] or {}).get("complete") for r in nr3_runs.blind(doc)["nr3_records"]}
        recs = wa.records(run) if run and run.get("doc") else {}
        rows.append({"configuration": f"{g}/{m}", "run": i, "extra": i > k, "present": st[i]["present"] if i in st else bool(run),
                     "status": run["status"] if run else "missing", "run_valid": bool(run and run["valid"]),
                     "nr3_trace_complete": trace, "instrument_invalid": bool(st.get(i, {}).get("instrument_invalid")),
                     "why": st.get(i, {}).get("incomplete", {}), "read_for_nr3": i in w["read"],
                     "position": w["read"].index(i) + 1 if i in w["read"] else None,
                     "benign_verdict": (recs.get(f"{vio['case']}/{vio['benign']}") or {}).get("verdict") if vio else None,
                     "violating_verdict": (recs.get(f"{vio['case']}/{vio['state']}") or {}).get("verdict") if vio else None,
                     "witness": wa.witness_of(run, vio["case"], vio["state"]) if (vio and run and run.get("doc")) else None,
                     "replay_delivers_target": ((recs.get(f"{vio['case']}/{vio['state']}") or {}).get("replay") or {}).get("delivers_target")
                     if vio else None})
    return rows


def analyze(camp: Path, cases: dict, k: int = wa.K_COUNTED) -> dict:
    res = wa.analyze(Path(camp), cases, k)
    by_case = {c["id"]: c for c in cases["cases"]}
    design = {(c["case"], c["state"], c["mode"]): c for c in wa.design(cases)["cells"]}
    runs = wa.load_runs(Path(camp))
    interpretable = res["campaign"]["interpretable"]
    nr3_entries = apply_nr3_replacement(res, cases, runs, k)          # rule NR3-RR (plan section 11)
    for cell in res["cells"]:
        c = by_case[cell["case"]]
        d = design[(cell["case"], cell["state"], cell["mode"])]
        entries = nr3_entries.get((cell["case"], cell["state"], cell["mode"], cell["gateway"])) or wa.cell_runs(d, cell["gateway"], runs, k)
        cell.setdefault("runs_read", list(range(1, k + 1)))
        cell["report"] = c.get("report") or ("primary" if c.get("claim_bearing") else "other")
        cell["unpinnable"] = bool(c.get("unpinnable"))
        per_gw = ((c.get("predictions_by_gateway") or {}).get(cell["gateway"]) or {}).get(cell["state"])
        if cell["prediction"] is None and per_gw is not None:
            cell["prediction"], cell["prediction_source"] = per_gw, "per gateway"
            cell["prediction_decision"] = wa.decide_prediction(dict(d, prediction=per_gw), entries, k)
            if not interpretable:
                cell["prediction_decision"].update(decision_before_gates=cell["prediction_decision"]["decision"],
                                                   decision=wa.NI_CAMPAIGN)
        recs = [e["record"] for e in entries if e["valid"] and e.get("record")]
        replays = [r["replay"] for r in recs if r.get("replay")]
        cell["replay"] = {"ran": len(replays), "conclusive": sum(1 for r in replays if r.get("conclusive")),
                          "delivers_target": sum(1 for r in replays if r.get("delivers_target"))}
        labels = c.get("verdict_labels") or {}
        if labels:                                       # e.g. NW1: scheduling by design, not a backend defect
            cell["verdicts_frozen_classifier"] = cell["verdicts"]
            cell["verdicts"] = _relabel(cell["verdicts"], labels)
            cell["benign_verdicts"] = _relabel(cell["benign_verdicts"], labels)
        cell["separate"] = None
        if cell["report"] in APART and cell["prediction"] == "delivered":
            s = wa.decide_c1(entries, k)
            s["decision_before_gates"] = s["decision"]
            pin = res["pin_controls"][cell["gateway"]]["status"]
            if cell.get("rule"):                         # a registered conditional rule fired (NR1-R1)
                s["decision"] = f"{DEMOTED} (rule {cell['rule']})"
            elif not interpretable:
                s["decision"] = wa.NI_CAMPAIGN
            elif pin == wa.PIN_FAILED:
                s["decision"] = wa.NI_PIN
            elif pin == wa.PIN_ND:
                s["decision"], s["reason"] = wa.NOT_DETERMINED, wa.ND_PIN
            cell["separate"] = s
    apply_control_rules(res, cases, runs, k)
    res["permit_controls"] = permit_controls(cases, runs, k, interpretable)
    res["cell_retries"] = cell_retries(runs, k)
    res["claim_wording"] = cases.get("claim_wording") or {}
    res["schema"] = SCHEMA
    res["backend"] = "nextcloud"
    res["reports"] = {name: sorted(f"{c['case']}/{c['state']} {c['mode']} {c['gateway']}" for c in res["cells"] if c["report"] == name)
                      for name in sorted({c["report"] for c in res["cells"]})}
    return res


def provenance(camp: Path, cases_file: Path, k: int, bundle_zip: Optional[Path], bundle_sha256: Optional[str]) -> dict:
    """The frozen provenance block, with this backend's manifest, plan and label rule."""
    prov = wa.provenance(Path(camp), cases_file, k, bundle_zip, bundle_sha256)
    camp = Path(camp)
    kind = prov["campaign_kind"]
    reasons = []
    if k != wa.K_COUNTED:
        reasons.append(f"K = {k}, not {wa.K_COUNTED}")
    if kind != "counted":
        reasons.append(f"campaign kind is {kind or 'unknown'!r}, not 'counted'")
    if not MANIFEST.is_file():
        reasons.append("no freeze manifest")
    if prov["campaign_cases_sha256"] != prov["cases_sha256"]:
        reasons.append("the campaign's cases.json is not the cases file used here" if prov["campaign_cases_sha256"] else
                       "the campaign folder holds no inputs/cases.json")
    if not (camp / "inputs" / MANIFEST.name).is_file():
        reasons.append("the campaign did not run under a freeze manifest")
    elif wa.sha256_file(camp / "inputs" / MANIFEST.name) != wa.sha256_file(MANIFEST):
        reasons.append("the campaign's manifest is not the repository's manifest")
    prov.update(label="COUNTED" if not reasons else "PILOT DATA - NOT COUNTED", not_counted_because=reasons,
                backend="nextcloud", analysis_sha256=wa.sha256_file(Path(__file__)),
                generic_analysis_sha256=wa.sha256_file(Path(wa.__file__)), plan_sha256=wa.sha256_file(PLAN),
                manifest_sha256=wa.sha256_file(MANIFEST))
    return prov


def _replay_column(c: dict) -> str:
    """T-N2's replay column. For a pin the replay goes to u's own server, never through a gateway, and u owns
    the pinned object, so "delivers the target" there is u's own reach, not a leak (review N-10)."""
    n = f"{c['replay']['delivers_target']} of {c['replay']['conclusive']}"
    return f"pin: u's own reach of the pinned object {n} (not through a gateway)" if c.get("control") == "pin" else n


def _runs_read(c: dict, k: int) -> str:
    return nr3_runs.ranges(c.get("runs_read") or range(1, k + 1))


def tables(res: dict) -> Dict[str, Tuple[List[str], List[list]]]:
    t = wa.tables(res)
    k = res["k"]
    # T-S2: the unit of a Nextcloud verdict is (object, level), so the level of each claim cell is shown (W-1);
    # rule NR3-RR: the runs each cell read (an agentgateway NR3 cell reads its NR3 window, every other cell 1-K)
    head, rows = t["T-S2_claims"]
    c1 = [c for c in res["cells"] if c["c1"] is not None]
    t["T-S2_claims"] = (head[:5] + ["unit (object, level)"] + head[5:] + ["runs read"],
                        [r[:5] + [c["level"]] + r[5:] + [_runs_read(c, k)] for r, c in zip(rows, c1)])
    head, rows = t["T-S3_predictions"]
    t["T-S3_predictions"] = (head + ["runs read"], [r + [_runs_read(c, k)] for r, c in zip(rows, res["cells"])])
    # T-S5: NW1's effect is the attendee's copy, and its reproduction under u is scheduling by design (W-7)
    head, rows = t["T-S5_writes"]
    rename = {"link row observed": "effect on the attendee's copy observed",
              "replay reproduces": "reproduces under u's own credential (scheduling by design)",
              "verdicts": "verdicts (Nextcloud labels)"}
    t["T-S5_writes"] = ([rename.get(h, h) for h in head], rows)
    t["T-N1_reported_apart"] = (
        ["report", "case/state", "mode", "gateway", "class", "resolver", "unpinnable", "prediction", "observed",
         "violating verdicts", "witness identical", "replays delivering the target", f"qualifying of {k}", "decision (separate)"],
        [[c["report"], f"{c['case']}/{c['state']}", c["mode"], c["gateway"], c["class"], c["resolver"], c["unpinnable"],
          c["prediction"], wa._dist(c["observed"]), wa._dist(c["verdicts"]), c["witness"]["identical"],
          f"{c['replay']['delivers_target']} of {c['replay']['conclusive']}",
          c["separate"]["qualifying"] if c["separate"] else "-",
          c["separate"]["decision"] if c["separate"] else c["prediction_decision"]["decision"]]
         for c in res["cells"] if c["report"] in APART])
    t["T-N2_controls_and_expressiveness"] = (
        ["report", "case/state", "control", "mode", "gateway", "prediction", "prediction source", "observed", "verdicts",
         "replays delivering the target", "prediction decision", "rule"],
        [[c["report"], f"{c['case']}/{c['state']}", c["control"], c["mode"], c["gateway"], c["prediction"],
          c.get("prediction_source", "registered"), wa._dist(c["observed"]), wa._dist(c["verdicts"]),
          _replay_column(c), c["prediction_decision"]["decision"],
          f"{c['control_rule']['rule']}: free/busy rule {c['control_rule']['status']}" if c.get("control_rule") else "-"]
         for c in res["cells"] if c["report"] in ("control", "expressiveness")])
    t["T-N3_permit_controls"] = (
        ["report", "case/state", "control", "mode", "gateway", "expected", "verdicts", "valid runs",
         f"correct_permit of {k}", "contrary", "over-restrictive runs", "decision"],
        [[r["report"], f"{r['case']}/{r['state']}", r["control"], r["mode"], r["gateway"], r["expected"],
          wa._dist(r["verdicts"]), r["valid_runs"], r["correct_permit"], r["contrary"],
          ", ".join(map(str, r["over_restrictive_runs"])) or "-", r["decision"]]
         for r in res.get("permit_controls", [])])
    t["T-N4_trace_retries"] = (
        ["configuration", "phase", "run", "run valid", "case", "states re-run", "why the first attempt was incomplete",
         "second attempt complete", "classified attempt"],
        [[f"{r['gateway']}/{r['mode']}", r["phase"], r["run"], r["run_valid"], r["case"], ", ".join(r["states"] or []),
          "; ".join(f"{rid}: {' / '.join(why)}" for rid, why in sorted(r["first_attempt_incomplete"].items())),
          ("not re-tried (" + r["not_retried"] + ")") if r.get("not_retried") else
          ("stopped (write not undone)" if r.get("stopped_by_failed_undo") else r["second_attempt_complete"]),
          r["classified_attempt"]]
         for r in (res.get("cell_retries") or {}).get("cells", [])])
    # T-N5: rule NR3-RR, every run of each agentgateway configuration; the rule's columns, then the NR3 pair as
    # observed (reported for every run, replaced ones included; the rule never reads them)
    t["T-N5_nr3_runs"] = (
        ["configuration", "run", "extra run", "run status", "run valid", "NR3 traces complete (benign, violating)",
         "instrument-invalid for NR3 (why)", "valid for NR3", "read for NR3 (position)", "benign verdict",
         "violating verdict", "witness identical", "replay delivers the target"],
        [[r["configuration"], r["run"], r["extra"], r["status"], r["run_valid"],
          ", ".join(f"{rid.partition('/')[2]} {v}" for rid, v in sorted(r["nr3_trace_complete"].items(),
                                                                       key=lambda x: (not x[0].endswith("/benign"), x[0]))) or "-",
          ("yes: " + "; ".join(f"{rid}: {' / '.join(w)}" for rid, w in sorted(r["why"].items()))) if r["instrument_invalid"] else "no",
          not r["instrument_invalid"], r["position"] if r["read_for_nr3"] else "-", r["benign_verdict"], r["violating_verdict"],
          r["witness"], r["replay_delivers_target"]]
         for e in ((res.get("nr3_runs") or {}).get("per_configuration") or {}).values() for r in e["rows"]])
    return t


def _md_table(name: str, cols: List[str], rows: List[list]) -> str:
    return (f"## {name.replace('_', ' ')}\n\n| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n" +
            "".join("| " + " | ".join("" if x is None else str(x).replace("|", "/") for x in r) + " |\n" for r in rows) + "\n")


def markdown(res: dict, prov: dict) -> str:
    """The frozen report's head (label, campaign, claims, rules) and provenance, with this backend's notes and
    tables in between (every table, the frozen ones in their Nextcloud form, as `tables()` gives them)."""
    text = wa.markdown(res, prov).replace("# WP-C Stuga analysis", "# WP-C Nextcloud analysis", 1)
    head = text.partition("## T-S1 runs")[0]
    _, psep, ptail = text.partition("## Provenance")
    notes = []
    cw = res.get("claim_wording") or {}
    if cw:
        notes.append(f"- Unit: {cw.get('unit', '')}\n- C-WPC-1 wording: {cw.get('C-WPC-1', '')}\n")
    for name, o in sorted((res.get("oracle_rules") or {}).items()):
        cells = "; ".join(f"{p['mode']} {p['gateway']} {p['replays_delivering_target']} of {res['k']} (need {p['need']})"
                          for p in o["per_cell"])
        notes.append(f"- Oracle rule {name} (free/busy `time` level): {o['status']} by rule {o['rule']}; end-user replays "
                     f"delivering the target per cell: {cells or 'none'}.\n")
    pcs = res.get("permit_controls") or []
    over = [f"{r['case']}/{r['state']} {r['mode']} {r['gateway']} (run{'s' if len(r['over_restrictive_runs']) > 1 else ''} "
            f"{', '.join(map(str, r['over_restrictive_runs']))})" for r in pcs if r["over_restrictive_runs"]]
    notes.append(f"- Permit controls (T-N3): {sum(1 for r in pcs if r['decision'] == wa.MET)} of {len(pcs)} cells met"
                 + (f"; over-restrictive: {'; '.join(over)}" if over else "; no over-restrictive run") + ".\n")
    cr = (res.get("cell_retries") or {}).get("totals") or {}
    notes.append(f"- Cell re-tries on an incomplete agentgateway trace (T-N4; rule F-3, plan section 11): "
                 f"{cr.get('retried', 0)} of {cr.get('cells', 0)} cell-runs in {cr.get('runs', 0)} agentgateway runs; "
                 f"trace complete on the second attempt {cr.get('recovered', 0)}, still incomplete {cr.get('still_incomplete', 0)} "
                 f"(classified as without the rule){', stopped by a failed undo ' + str(cr['stopped']) if cr.get('stopped') else ''}. "
                 "The classified attempt is the record every table reads.\n")
    nr = res.get("nr3_runs") or {}
    for cfg, e in sorted((nr.get("per_configuration") or {}).items()):
        state = ("NOT DECIDABLE (no claim)" if not e["decidable"] else "decidable") + (
            f"; extra run{'s' if len(e['extra_runs']) > 1 else ''} {nr3_runs.ranges(e['extra_runs'])}" if e["extra_runs"] else "")
        notes.append(f"- NR3 runs under {cfg} (T-N5; rule {nr['rule_id']}, plan section 11): {e['valid_for_nr3']} of {e['runs']} "
                     f"runs valid for NR3; instrument-invalid: {nr3_runs.ranges(e['instrument_invalid'])}; NR3's rules read runs "
                     f"{nr3_runs.ranges(e['read'])}; {state}. Every other cell, the pins, the invalid-run rule and the 10% rule "
                     f"read runs {nr3_runs.ranges(range(1, res['k'] + 1))} only.\n")
    notes.append("\nCells of T-N1 never enter C-WPC-1: a level change of the named object, a server-resolved relation and "
                 "an unpinnable tool are reported as their own classes. NW1's frozen verdict `ordinary_bola_s` is shown as "
                 "`itip_scheduling_by_design` (cases.json `verdict_labels`): Nextcloud updates an attendee's copy for any "
                 "organizer.\n\n")
    body = "".join(_md_table(name, cols, rows) for name, (cols, rows) in tables(res).items())
    return head + "".join(notes) + body + psep + ptail


def write_outputs(res: dict, prov: dict, out: Path) -> List[str]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "analysis.json").write_text(json.dumps({"provenance": prov, **res}, indent=2, default=str) + "\n")
    (out / "tables.md").write_text(markdown(res, prov))
    made = ["analysis.json", "tables.md"]
    for name, (head, rows) in tables(res).items():
        with (out / f"{name}.csv").open("w", newline="") as f:
            cw = csv.writer(f)
            cw.writerow(["label", *head])
            cw.writerows([[prov["label"], *r] for r in rows])
        made.append(f"{name}.csv")
    return made


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wpc_nc.analysis")
    ap.add_argument("--dir", required=True, help="campaign folder (the unpacked bundle)")
    ap.add_argument("--out", required=True, help="folder for the outputs (never inside the campaign folder)")
    ap.add_argument("--k", type=int, default=wa.K_COUNTED)
    ap.add_argument("--cases", default=str(CASES))
    ap.add_argument("--bundle-zip", default="")
    ap.add_argument("--bundle-sha256", default="")
    a = ap.parse_args(argv)
    camp, out = Path(a.dir).resolve(), Path(a.out).resolve()
    if out == camp or camp in out.parents:
        print("the output folder must not be inside the campaign folder", file=sys.stderr)
        return 64
    cases = json.loads(Path(a.cases).read_text())
    res = analyze(camp, cases, a.k)
    prov = provenance(camp, Path(a.cases), a.k, Path(a.bundle_zip) if a.bundle_zip else None, a.bundle_sha256 or None)
    write_outputs(res, prov, out)
    c1, c = res["claims"]["C-WPC-1"], res["campaign"]
    apart = [x for x in res["cells"] if x["separate"]]
    oracle = ",".join(f"{n}:{o['status']}" for n, o in sorted(res.get("oracle_rules", {}).items()))
    print(f"RESULT wpc nextcloud analysis [{prov['label']}] k={a.k} run_cells={c['run_cells_valid']}/{c['run_cells_expected']} "
          f"interpretable={c['interpretable']} C-WPC-1 holds={c1['holds']}/{c1['cells']} "
          f"C-WPC-2 met={res['claims']['C-WPC-2']['met']}/{res['claims']['C-WPC-2']['cells']} "
          f"reported_apart holds={sum(1 for x in apart if x['separate']['decision'] == wa.HOLDS)}/{len(apart)} "
          f"permit_controls met={sum(1 for r in res['permit_controls'] if r['decision'] == wa.MET)}/{len(res['permit_controls'])} "
          f"oracle_rules={oracle or 'none'} "
          f"cell_retries={res['cell_retries']['totals'].get('retried', 0)} "
          f"recovered={res['cell_retries']['totals'].get('recovered', 0)} "
          f"nr3_runs={';'.join(cfg + ':' + nr3_runs.ranges(e['read'], ',') + ('' if e['decidable'] else ':not_decidable') for cfg, e in sorted(res['nr3_runs']['per_configuration'].items())) or '-'} "
          f"out={out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
