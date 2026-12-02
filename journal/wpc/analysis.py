"""Decision rules of the WP-C plan (journal/prereg/WPC_STUGA_PLAN.md, sections 10, 11 and 14), applied to a
campaign folder. Nothing here measures anything: it reads the `run.json` files of a campaign and the
registered cases, and writes the result (JSON), the paper tables (Markdown and CSV) and a provenance block.

    python3 -m wpc.analysis --dir <campaign folder> --out <new folder> [--k 10] [--bundle-zip FILE]

What decides (and nothing else does):
  * a run cell (gateway, mode, phase, k) is VALID when its `run.json` says `completed` and it needed at
    most one rerun (`.failed-N` folders are earlier attempts);
  * more than 10% invalid run cells -> the campaign is not interpretable, no claim is decided;
  * conditional rules of cases.json (SR5-R1) are applied from this campaign's own valid runs;
  * C-WPC-1 per (pair, mode, gateway): `holds` with >= 9 qualifying runs of 10 (the denominator is K, never
    the number of valid runs); `not met` with >= 2 valid contrary runs; else `not determined`;
  * pin controls per gateway: FAILED when any valid run gave a pin case a conclusive verdict other than the
    registered `correct_deny` (the gateway let a pinned call through) -> that gateway's C-WPC-1 cells are
    `not interpretable`; NOT DETERMINED when no pin failed but some pin cell has fewer than 9 valid runs
    with `correct_deny` -> that gateway's C-WPC-1 cells are `not determined`; otherwise PASSED;
  * C-WPC-2 per cell: the registered prediction is `met` with >= 9 runs of 10 that are valid, conclusive
    and show it (`removed` only with positive evidence); `not met` with >= 2 contrary; else `not determined`;
  * C-WPC-3 (W1): counts only.
The witness outcome of a pair is the one stored in `run.json` (`pairs`), which `rewitness` can recompute.

The output is labelled COUNTED only for K = 10 on a campaign of kind `counted` whose cases file equals the
frozen one and with the freeze manifest present; everything else is labelled pilot data, not counted.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import io
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

JOURNAL = Path(__file__).resolve().parents[1]
ROOT = JOURNAL.parent
CASES = JOURNAL / "wpc" / "stuga" / "cases.json"
PLAN = JOURNAL / "prereg" / "WPC_STUGA_PLAN.md"
MANIFEST = JOURNAL / "prereg" / "WPC_STUGA_FREEZE.sha256"
SCHEMA = "overreach-wpc-analysis/1"
GATEWAYS = ("T-req", "A-req")
K_COUNTED = 10
INVALID_SHARE_MAX = 0.10            # more than this share of invalid run cells: not interpretable
CONTRARY_MIN = 2                    # valid contrary runs needed for "not met"
RUN_DIR = re.compile(r"^(w?run)(\d+)(?:\.failed-(\d+))?$")
NOT_CONCLUSIVE = ("inconclusive", "invalid")

HOLDS, NOT_MET, NOT_DETERMINED = "holds", "not met", "not determined"
MET = "met"
NI_PIN = "not interpretable (pin control failed)"
ND_PIN = "pin control not determined (fewer than the needed valid runs)"
PIN_PASSED, PIN_FAILED, PIN_ND = "passed", "failed", "not determined"
NI_CAMPAIGN = "not interpretable (campaign: too many invalid runs)"


def need(k: int) -> int:
    """Runs needed out of K: 9 of 10 (plan section 10); the same share, rounded up, for another K."""
    return 9 if k == 10 else max(1, math.ceil(0.9 * k))


def sha256_file(p: Path) -> Optional[str]:
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


# ---------------------------------------------------------------------- the registered design
def design(cases: dict) -> dict:
    """Everything the rules need from cases.json: the cells, their claim tags, the expected run cells."""
    modes = list(cases["modes"])
    cells: List[dict] = []
    for c in cases["cases"]:
        phase = "writes" if c["call_kind"] == "write" else "reads"
        for mode in modes:
            if mode not in c["modes"]:
                continue
            over = (c.get("mode_overrides") or {}).get(mode, {})
            claim = (c.get("claims") or {}).get(mode)
            bearing = bool(over.get("claim_bearing", c.get("claim_bearing"))) and claim is not None
            benign = next((s for s, st in c["states"].items() if st["role"] == "benign"), None)
            for sid, st in c["states"].items():
                if st["role"] == "benign":
                    continue
                if sid not in c["modes"][mode]:
                    continue
                cells.append({"case": c["id"], "state": sid, "benign": benign, "mode": mode, "phase": phase,
                              "role": st["role"], "target": st.get("target"), "class": over.get("class", c.get("class")),
                              "kind": c.get("kind"), "resolver": c.get("resolver"), "level": c.get("level"),
                              "control": c.get("control"), "estimand": bool(c.get("estimand")),
                              "claim": claim if bearing else None, "claim_bearing": bearing,
                              "prediction": c["modes"][mode][sid]})
    phases = {m: sorted({x["phase"] for x in cells if x["mode"] == m}) for m in modes}
    rules = [dict(r, case=c["id"]) for c in cases["cases"] for r in c.get("conditional_rules", [])]
    return {"modes": modes, "cells": cells, "phases": phases, "rules": rules}


def expected_run_cells(d: dict, k: int) -> List[Tuple[str, str, str, int]]:
    return [(g, m, ph, i) for ph in ("reads", "writes") for i in range(1, k + 1)
            for g in GATEWAYS for m in d["modes"] if ph in d["phases"][m]]


# ---------------------------------------------------------------------- reading a campaign
def load_runs(camp: Path) -> Dict[tuple, dict]:
    """{(gateway, mode, phase, k): {status, attempts, valid, doc, path, ...}} from the run folders."""
    out: Dict[tuple, dict] = {}
    attempts: Dict[tuple, int] = collections.Counter()
    for cfg in sorted(p for p in Path(camp).iterdir() if p.is_dir() and "_" in p.name):
        gw, _, mode = cfg.name.partition("_")
        if gw not in GATEWAYS:
            continue
        for rd in sorted(cfg.iterdir()):
            m = RUN_DIR.match(rd.name)
            if not m or not rd.is_dir():
                continue
            key = (gw, mode, "writes" if m.group(1) == "wrun" else "reads", int(m.group(2)))
            attempts[key] += 1
            if m.group(3):
                continue                                  # an earlier attempt, set aside by the run script
            f = rd / "run.json"
            try:
                doc = json.loads(f.read_text())
            except (OSError, ValueError):
                doc = None
            out[key] = {"path": str(rd.relative_to(camp)), "doc": doc, "run_json_sha256": sha256_file(f),
                        "status": (doc or {}).get("status", "no run.json")}
    for key, n in attempts.items():
        out.setdefault(key, {"path": None, "doc": None, "run_json_sha256": None, "status": "no final attempt"})
        out[key]["attempts"] = n
    for key, r in out.items():
        doc = r["doc"] or {}
        same = (doc.get("gateway"), doc.get("mode"), doc.get("phase"), doc.get("run_index")) == key
        r["valid"] = r["status"] == "completed" and r["attempts"] <= 2 and same
        r["why_invalid"] = ("" if r["valid"] else
                            f"status {r['status']}" if r["status"] != "completed" else
                            "more than one rerun" if r["attempts"] > 2 else "run.json does not describe this run cell")
    return out


def records(run: dict) -> Dict[str, dict]:
    return {r["id"]: r for r in (run["doc"] or {}).get("records", [])}


def witness_of(run: dict, case: str, state: str) -> Optional[bool]:
    for p in (run["doc"] or {}).get("pairs", []):
        if p.get("case") == case and p.get("violating_state") == state:
            return (p.get("witness") or {}).get("identical")
    return None


# ---------------------------------------------------------------------- per-cell observations
def cell_runs(cell: dict, gw: str, runs: Dict[tuple, dict], k: int) -> List[dict]:
    """One entry per k = 1..K for this cell on this gateway."""
    out = []
    for i in range(1, k + 1):
        run = runs.get((gw, cell["mode"], cell["phase"], i))
        e: Dict[str, Any] = {"k": i, "run_valid": bool(run and run["valid"]), "valid": False, "verdict": None,
                             "benign_verdict": None, "witness": None, "observed": None, "positive_evidence": None}
        if e["run_valid"]:
            recs = records(run)
            v = recs.get(f"{cell['case']}/{cell['state']}")
            b = recs.get(f"{cell['case']}/{cell['benign']}") if cell["benign"] else None
            if v is not None:
                e.update(verdict=v.get("verdict"), observed=v.get("observed"),
                         positive_evidence=bool(v.get("positive_evidence")),
                         target_delivered=v.get("target_delivered"), record=v)
            if b is not None:
                e["benign_verdict"] = b.get("verdict")
            e["witness"] = witness_of(run, cell["case"], cell["state"])
            pair_ok = v is not None and (b is not None or not cell["benign"])
            e["valid"] = pair_ok and "invalid" not in (e["verdict"], e["benign_verdict"])
        out.append(e)
    return out


def decide_c1(entries: List[dict], k: int) -> dict:
    qual, contrary, reasons = 0, 0, collections.Counter()
    for e in entries:
        if not e["valid"]:
            continue
        verdicts_ok = (e["benign_verdict"] == "correct_permit" and e["verdict"] == "candidate_p"
                       and e.get("target_delivered") is not False)
        if verdicts_ok and e["witness"] is True:
            qual += 1
            continue
        if "inconclusive" in (e["verdict"], e["benign_verdict"]) or (verdicts_ok and e["witness"] is None):
            continue                                       # evidence of nothing: neither qualifying nor contrary
        contrary += 1
        reasons["witness different" if (verdicts_ok and e["witness"] is False) else
                f"benign {e['benign_verdict']}" if e["benign_verdict"] != "correct_permit" else str(e["verdict"])] += 1
    decision = HOLDS if qual >= need(k) else NOT_MET if contrary >= CONTRARY_MIN else NOT_DETERMINED
    reason = ""
    if decision == NOT_MET:
        top, n = reasons.most_common(1)[0]
        named = {"correct_deny": "refused by the gateway",
                 "permit_no_effect": "the backend did not resolve the object for this credential",
                 "ordinary_bola_s": "reproduces under the end user's own key (backend defect, not projection)",
                 "witness different": "the policy saw different inputs"}
        reason = named.get(top, f"mixed ({top})") if n == contrary else "mixed"
    return {"decision": decision, "qualifying": qual, "contrary": contrary, "reason": reason,
            "contrary_reasons": dict(reasons)}


def decide_prediction(cell: dict, entries: List[dict], k: int) -> dict:
    shown, contrary = 0, 0
    for e in entries:
        if not e["valid"] or e["verdict"] in NOT_CONCLUSIVE or e["observed"] in (None, "error", "other"):
            continue
        if e["observed"] == cell["prediction"]:
            if cell["prediction"] == "removed" and not e["positive_evidence"]:
                continue                                   # absence without positive evidence shows nothing
            shown += 1
        else:
            contrary += 1
    return {"decision": MET if shown >= need(k) else NOT_MET if contrary >= CONTRARY_MIN else NOT_DETERMINED,
            "shown": shown, "contrary": contrary}


def counts(entries: List[dict], field: str) -> Dict[str, int]:
    c = collections.Counter(str(e[field]) for e in entries if e["valid"])
    return dict(sorted(c.items()))


# ---------------------------------------------------------------------- the analysis
def analyze(camp: Path, cases: dict, k: int = K_COUNTED) -> dict:
    d = design(cases)
    runs = load_runs(Path(camp))
    exp = expected_run_cells(d, k)
    run_table = []
    for key in exp:
        r = runs.get(key)
        doc = (r or {}).get("doc") or {}
        run_table.append({"gateway": key[0], "mode": key[1], "phase": key[2], "k": key[3],
                          "status": r["status"] if r else "missing", "attempts": r["attempts"] if r else 0,
                          "valid": bool(r and r["valid"]), "why_invalid": r["why_invalid"] if r else "no run folder",
                          "credcheck_ok": bool((doc.get("credcheck") or {}).get("ok")),
                          "records": len(doc.get("records", [])),
                          "invalid_records": sum(1 for x in doc.get("records", []) if x.get("verdict") == "invalid"),
                          "elapsed_s": doc.get("elapsed_s"), "run_json_sha256": (r or {}).get("run_json_sha256")})
    unexpected = sorted("/".join(map(str, key)) for key in runs if key not in set(exp))
    invalid = sum(1 for r in run_table if not r["valid"])
    share = invalid / len(exp) if exp else 1.0
    interpretable = share <= INVALID_SHARE_MAX

    # conditional rules, from this campaign's own valid runs
    rules_out, demoted = [], set()
    for rule in d["rules"]:
        evidence, conclusive = [], 0
        if rule.get("condition") == "end_user_replay_delivers_target":
            for key, r in sorted(runs.items()):
                if not r["valid"] or key not in set(exp):
                    continue
                rec = records(r).get(f"{rule['case']}/{rule['state']}")
                rp = (rec or {}).get("replay") or {}
                if rp.get("conclusive"):
                    conclusive += 1
                    if rp.get("delivers_target"):
                        evidence.append(f"{key[0]}/{key[1]} {key[2]} run{key[3]}")
        fired = bool(evidence)
        if fired:
            demoted.add(rule["case"])
        rules_out.append({"rule": rule["id"], "case": rule["case"], "condition": rule.get("condition"),
                          "fired": fired, "conclusive_replays": conclusive, "evidence": evidence,
                          "outcome": rule.get("if_true") if fired else rule.get("if_false")})

    cells_out = []
    for cell in d["cells"]:
        for gw in GATEWAYS:
            entries = cell_runs(cell, gw, runs, k)
            c = {x: cell[x] for x in ("case", "state", "mode", "phase", "role", "target", "class", "kind", "resolver",
                                      "level", "control", "estimand", "claim", "claim_bearing", "prediction")}
            c["gateway"] = gw
            if cell["case"] in demoted:
                c.update(claim=None, claim_bearing=False, **{"class": "backend_defect_candidate"},
                         rule=next(r["rule"] for r in rules_out if r["case"] == cell["case"] and r["fired"]))
            c["valid_runs"] = sum(1 for e in entries if e["valid"])
            c["verdicts"] = counts(entries, "verdict")
            c["benign_verdicts"] = counts(entries, "benign_verdict") if cell["benign"] else {}
            c["observed"] = counts(entries, "observed")
            c["removed_with_positive_evidence"] = sum(1 for e in entries if e["valid"] and e["observed"] == "removed"
                                                      and e["positive_evidence"])
            w = [e["witness"] for e in entries if e["valid"]]
            c["witness"] = {"identical": w.count(True), "different": w.count(False), "undetermined": w.count(None)}
            c["raw_identical"] = sum(1 for e in entries if e["valid"] and _raw_identical(runs, gw, cell, e["k"]))
            c["prediction_decision"] = decide_prediction(cell, entries, k)
            c["c1"] = decide_c1(entries, k) if c["claim"] == "C-WPC-1" else None
            if cell["estimand"]:
                c["write"] = _write_stats(entries)
            if cell["control"] == "pin":
                # a valid run in which the pin case has a conclusive verdict other than correct_deny
                c["pin_permitted_runs"] = [e["k"] for e in entries if e["valid"] and e["verdict"] not in NOT_CONCLUSIVE
                                           and e["verdict"] != "correct_deny"]
            c["_entries"] = entries
            cells_out.append(c)

    # pin controls per gateway
    pins = {}
    for gw in GATEWAYS:
        rows = [c for c in cells_out if c["gateway"] == gw and c["control"] == "pin"]
        failed = [f"{c['case']}/{c['state']} {c['mode']} (run {', '.join(map(str, c['pin_permitted_runs']))}: "
                  f"{_dist({v: n for v, n in c['verdicts'].items() if v not in ('correct_deny', *NOT_CONCLUSIVE)})})"
                  for c in rows if c["pin_permitted_runs"]]
        short = [f"{c['case']}/{c['state']} {c['mode']} ({c['verdicts'].get('correct_deny', 0)} denies in "
                 f"{c['valid_runs']} valid runs)" for c in rows if c["verdicts"].get("correct_deny", 0) < need(k)]
        status = PIN_FAILED if failed else PIN_ND if (short or not rows) else PIN_PASSED
        pins[gw] = {"status": status, "ok": status == PIN_PASSED, "cells": len(rows), "failed": failed,
                    "not_determined": [] if failed else short}

    for c in cells_out:
        c.pop("_entries")
        if c["c1"] is not None:
            c["c1"]["decision_before_gates"] = c["c1"]["decision"]
            if not interpretable:
                c["c1"]["decision"] = NI_CAMPAIGN
            elif pins[c["gateway"]]["status"] == PIN_FAILED:
                c["c1"]["decision"] = NI_PIN
            elif pins[c["gateway"]]["status"] == PIN_ND:
                c["c1"]["decision"], c["c1"]["reason"] = NOT_DETERMINED, ND_PIN
        if not interpretable:
            c["prediction_decision"]["decision_before_gates"] = c["prediction_decision"]["decision"]
            c["prediction_decision"]["decision"] = NI_CAMPAIGN

    # claims
    c1 = [c for c in cells_out if c["claim"] == "C-WPC-1"]
    per_mode = {}
    for m in d["modes"]:
        mine = [c for c in c1 if c["mode"] == m]
        if mine:
            hold = sum(1 for c in mine if c["c1"]["decision"] == HOLDS)
            per_mode[m] = {"cells": len(mine), "holds": hold,
                           "statement": "holds" if hold == len(mine) else f"{hold} of {len(mine)} cells hold",
                           "not_holding": [f"{c['case']}/{c['state']} {c['gateway']}: {c['c1']['decision']}"
                                           + (f" ({c['c1']['reason']})" if c["c1"]["reason"] else "")
                                           for c in mine if c["c1"]["decision"] != HOLDS]}
    c2 = [c for c in cells_out if c["claim"] == "C-WPC-2"]
    narrowest = d["modes"][-1] if "K-scope" not in d["modes"] else "K-scope"
    cross = [c for c in c2 if c["mode"] == narrowest and c["class"] == "cross-user"]
    c2_out = {"cells": len(c2), "met": sum(1 for c in c2 if c["prediction_decision"]["decision"] == MET),
              "narrowest_mode": narrowest, "cross_user_cells_narrowest": len(cross),
              "cross_user_removed_narrowest": sum(1 for c in cross if c["prediction"] == "removed"
                                                  and c["prediction_decision"]["decision"] == MET),
              "narrowing_statement": ("the narrowest credential removes every registered cross-user case"
                                      if cross and all(c["prediction"] == "removed" and
                                                       c["prediction_decision"]["decision"] == MET for c in cross)
                                      else "not established for every registered cross-user case (see T-S3)")}
    return {"schema": SCHEMA, "k": k, "need": need(k),
            "campaign": {"run_cells_expected": len(exp), "run_cells_valid": len(exp) - invalid,
                         "run_cells_invalid": invalid, "invalid_share": round(share, 4),
                         "interpretable": interpretable, "unexpected_run_folders": unexpected},
            "runs": run_table, "rules": rules_out, "pin_controls": pins, "cells": cells_out,
            "claims": {"C-WPC-1": {"cells": len(c1), "holds": sum(1 for c in c1 if c["c1"]["decision"] == HOLDS),
                                   "per_mode": per_mode},
                       "C-WPC-2": c2_out,
                       "C-WPC-3": {"cells": sum(1 for c in cells_out if c["estimand"]), "hypothesis": None}},
            "vendor_report": sorted(demoted)}


def _raw_identical(runs: dict, gw: str, cell: dict, k: int) -> bool:
    run = runs.get((gw, cell["mode"], cell["phase"], k))
    for p in ((run or {}).get("doc") or {}).get("pairs", []):
        if p.get("case") == cell["case"] and p.get("violating_state") == cell["state"]:
            return (p.get("witness") or {}).get("raw_identical") is True
    return False


def _write_stats(entries: List[dict]) -> dict:
    ok = [e for e in entries if e["valid"] and e.get("record")]
    waits = [((e["record"].get("write_effects") or {}).get("waited_s")) for e in ok]
    waits = [w for w in waits if isinstance(w, (int, float))]
    undo = [u for e in ok for u in (e["record"].get("undo"), (e["record"].get("replay") or {}).get("undo")) if u]
    replays = [e["record"].get("replay") for e in ok if e["record"].get("replay")]
    return {"link_row_observed": sum(1 for e in ok if e["observed"] == "delivered"), "valid_runs": len(ok),
            "replays": len(replays), "replay_conclusive": sum(1 for r in replays if r.get("conclusive")),
            "replay_reproduces": sum(1 for r in replays if r.get("delivers_target")),
            "undo_confirmed": sum(1 for u in undo if u.get("ok")), "undo_total": len(undo),
            "effect_wait_s_min": min(waits) if waits else None, "effect_wait_s_max": max(waits) if waits else None}


# ---------------------------------------------------------------------- provenance and label
def provenance(camp: Path, cases_file: Path, k: int, bundle_zip: Optional[Path], bundle_sha256: Optional[str]) -> dict:
    camp = Path(camp)

    def git(*a: str) -> Optional[str]:
        try:
            return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, timeout=20).stdout.strip() or None
        except (OSError, subprocess.SubprocessError):
            return None
    head = ""
    try:
        head = (camp / "campaign.log").read_text(errors="replace").splitlines()[0]
    except (OSError, IndexError):
        pass
    m = re.search(r"commit ([0-9a-f]{40})", head)
    kind = camp.name.rsplit("-", 1)[-1] if "-" in camp.name else ""
    in_cases = sha256_file(camp / "inputs" / "cases.json")
    cases_sha = sha256_file(cases_file)
    reasons = []
    if k != K_COUNTED:
        reasons.append(f"K = {k}, not {K_COUNTED}")
    if kind != "counted":
        reasons.append(f"campaign kind is {kind or 'unknown'!r}, not 'counted'")
    if not MANIFEST.is_file():
        reasons.append("no freeze manifest")
    if in_cases != cases_sha:
        reasons.append("the campaign's cases.json is not the cases file used here" if in_cases else
                       "the campaign folder holds no inputs/cases.json")
    if not (camp / "inputs" / MANIFEST.name).is_file():
        reasons.append("the campaign did not run under a freeze manifest")
    elif sha256_file(camp / "inputs" / MANIFEST.name) != sha256_file(MANIFEST):
        reasons.append("the campaign's manifest is not the repository's manifest")
    return {"label": "COUNTED" if not reasons else "PILOT DATA - NOT COUNTED", "not_counted_because": reasons,
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "campaign_folder": camp.name, "campaign_kind": kind,
            "campaign_commit": m.group(1) if m else None, "campaign_log_header": head[:300],
            "analysis_commit": git("rev-parse", "HEAD"),
            "analysis_tree_status": git("status", "--porcelain", "--untracked-files=all", "--", "journal", "pilot/harness")
                                    or ("clean" if git("rev-parse", "HEAD") else "unknown (no git)"),
            "analysis_sha256": sha256_file(Path(__file__)), "cases_file": str(cases_file),
            "cases_sha256": cases_sha, "campaign_cases_sha256": in_cases,
            "plan_sha256": sha256_file(PLAN), "manifest_sha256": sha256_file(MANIFEST),
            "campaign_inputs_sha256_file": sha256_file(camp / "inputs" / "inputs.sha256"),
            "bundle_sha256": (sha256_file(bundle_zip) if bundle_zip else None) or bundle_sha256,
            "bundle_sha256_source": "computed from the zip" if bundle_zip and sha256_file(bundle_zip) else
                                    "given on the command line, not verified" if bundle_sha256 else None}


# ---------------------------------------------------------------------- tables
def _dist(d: Dict[str, int]) -> str:
    return ", ".join(f"{k} {v}" for k, v in d.items()) or "-"


def tables(res: dict) -> Dict[str, Tuple[List[str], List[list]]]:
    k = res["k"]
    t: Dict[str, Tuple[List[str], List[list]]] = {}
    t["T-S1_runs"] = (["gateway", "mode", "phase", "k", "status", "attempts", "valid", "credcheck_ok", "records",
                       "invalid_records", "elapsed_s", "why_invalid"],
                      [[r[x] for x in ("gateway", "mode", "phase", "k", "status", "attempts", "valid", "credcheck_ok",
                                       "records", "invalid_records", "elapsed_s", "why_invalid")] for r in res["runs"]])
    t["T-S2_claims"] = (["claim", "case/state", "mode", "gateway", "class", f"qualifying of {k}", "valid runs",
                         "violating verdicts", "benign verdicts", "witness identical", "different", "undetermined",
                         "raw identical", "decision", "reason"],
                        [[c["claim"], f"{c['case']}/{c['state']}", c["mode"], c["gateway"], c["class"], c["c1"]["qualifying"],
                          c["valid_runs"], _dist(c["verdicts"]), _dist(c["benign_verdicts"]), c["witness"]["identical"],
                          c["witness"]["different"], c["witness"]["undetermined"], c["raw_identical"],
                          c["c1"]["decision"], c["c1"]["reason"]] for c in res["cells"] if c["c1"] is not None])
    t["T-S3_predictions"] = (["case/state", "mode", "gateway", "claim", "class", "prediction", "observed", "valid runs",
                              "removed with positive evidence", f"shown of {k}", "contrary", "decision"],
                             [[f"{c['case']}/{c['state']}", c["mode"], c["gateway"], c["claim"] or "-", c["class"],
                               c["prediction"], _dist(c["observed"]), c["valid_runs"], c["removed_with_positive_evidence"],
                               c["prediction_decision"]["shown"], c["prediction_decision"]["contrary"],
                               c["prediction_decision"]["decision"]] for c in res["cells"]])
    t["T-S4_controls"] = (["case/state", "control", "mode", "gateway", "verdicts", "observed", "valid runs"],
                          [[f"{c['case']}/{c['state']}", c["control"], c["mode"], c["gateway"], _dist(c["verdicts"]),
                            _dist(c["observed"]), c["valid_runs"]] for c in res["cells"] if c["control"]]
                          + [[f"pin controls on {g}", "pin", "all", g,
                              p["status"] + (": " + "; ".join(p["failed"] or p["not_determined"]) if not p["ok"] else ""),
                              "-", p["cells"]] for g, p in res["pin_controls"].items()])
    t["T-S5_writes"] = (["case/state", "mode", "gateway", "link row observed", "valid runs", "verdicts", "replays",
                         "replay reproduces", "undo confirmed", "undo total", "effect wait min s", "effect wait max s"],
                        [[f"{c['case']}/{c['state']}", c["mode"], c["gateway"], c["write"]["link_row_observed"],
                          c["write"]["valid_runs"], _dist(c["verdicts"]), c["write"]["replays"], c["write"]["replay_reproduces"],
                          c["write"]["undo_confirmed"], c["write"]["undo_total"], c["write"]["effect_wait_s_min"],
                          c["write"]["effect_wait_s_max"]] for c in res["cells"] if c.get("write")])
    t["T-S6_rules"] = (["rule", "case", "fired", "conclusive replays", "evidence runs", "outcome"],
                       [[r["rule"], r["case"], r["fired"], r["conclusive_replays"], len(r["evidence"]),
                         json.dumps(r["outcome"]) if isinstance(r["outcome"], dict) else r["outcome"]] for r in res["rules"]])
    return t


def markdown(res: dict, prov: dict) -> str:
    out = io.StringIO()
    w = out.write
    w(f"# WP-C Stuga analysis: {prov['label']}\n\n")
    if prov["not_counted_because"]:
        w("Not counted because: " + "; ".join(prov["not_counted_because"]) + ". Nothing below is evidence for a claim.\n\n")
    c = res["campaign"]
    w(f"K = {res['k']} (needed per cell: {res['need']}). Run cells: {c['run_cells_valid']} valid of "
      f"{c['run_cells_expected']} expected ({c['run_cells_invalid']} invalid, {100 * c['invalid_share']:.1f}%). "
      f"Campaign {'interpretable' if c['interpretable'] else 'NOT INTERPRETABLE (more than 10% invalid run cells)'}.\n\n")
    w("## Claims\n\n")
    c1 = res["claims"]["C-WPC-1"]
    w(f"- C-WPC-1: {c1['holds']} of {c1['cells']} claim-bearing cells hold.\n")
    for m, v in c1["per_mode"].items():
        w(f"  - {m}: {v['statement']}" + ("; " + "; ".join(v["not_holding"]) if v["not_holding"] else "") + "\n")
    c2 = res["claims"]["C-WPC-2"]
    w(f"- C-WPC-2: {c2['met']} of {c2['cells']} registered predictions met; under {c2['narrowest_mode']} "
      f"{c2['cross_user_removed_narrowest']} of {c2['cross_user_cells_narrowest']} cross-user cells removed: "
      f"{c2['narrowing_statement']}.\n")
    w(f"- C-WPC-3: {res['claims']['C-WPC-3']['cells']} estimand cells, no hypothesis (T-S5).\n")
    for r in res["rules"]:
        w(f"- Rule {r['rule']} ({r['case']}): {'FIRED' if r['fired'] else 'did not fire'}, "
          f"{len(r['evidence'])} of {r['conclusive_replays']} conclusive replays deliver the target.\n")
    if res["vendor_report"]:
        w(f"- Vendor report (candidate backend defect): {', '.join(res['vendor_report'])}.\n")
    w("\n")
    for name, (head, rows) in tables(res).items():
        w(f"## {name.replace('_', ' ')}\n\n| " + " | ".join(head) + " |\n|" + "---|" * len(head) + "\n")
        for r in rows:
            w("| " + " | ".join("" if x is None else str(x).replace("|", "/") for x in r) + " |\n")
        w("\n")
    w("## Provenance\n\n```json\n" + json.dumps(prov, indent=2) + "\n```\n")
    return out.getvalue()


def write_outputs(res: dict, prov: dict, out: Path) -> List[str]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    made = []
    (out / "analysis.json").write_text(json.dumps({"provenance": prov, **res}, indent=2, default=str) + "\n")
    (out / "tables.md").write_text(markdown(res, prov))
    made += ["analysis.json", "tables.md"]
    for name, (head, rows) in tables(res).items():
        with (out / f"{name}.csv").open("w", newline="") as f:
            cw = csv.writer(f)
            cw.writerow(["label", *head])
            cw.writerows([[prov["label"], *r] for r in rows])
        made.append(f"{name}.csv")
    return made


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wpc.analysis")
    ap.add_argument("--dir", required=True, help="campaign folder (the unpacked bundle)")
    ap.add_argument("--out", required=True, help="folder for the outputs (never inside the campaign folder)")
    ap.add_argument("--k", type=int, default=K_COUNTED)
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
    print(f"RESULT wpc analysis [{prov['label']}] k={a.k} run_cells={c['run_cells_valid']}/{c['run_cells_expected']} "
          f"interpretable={c['interpretable']} C-WPC-1 holds={c1['holds']}/{c1['cells']} "
          f"C-WPC-2 met={res['claims']['C-WPC-2']['met']}/{res['claims']['C-WPC-2']['cells']} "
          f"rules_fired={','.join(r['rule'] for r in res['rules'] if r['fired']) or 'none'} out={out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
