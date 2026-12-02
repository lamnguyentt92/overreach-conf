"""Rule NR3-RR (author decision "Nextcloud (ii)", DECISIONS.md 2026-11-29, 23:00): runs that are instrument-invalid
for NR3 under agentgateway are replaced by extra runs. Registered in WPC_NC_PLAN.md section 11.

Why. Pilot 3 (bundle `20261129T152649Z-pilot.zip`, REPORT/PILOTS_2026-11-29.md): 17 of 45 agentgateway tools/call
requests lost trace events (38%; pilots 1-2: 7/30, 5/33), and 5 cells stayed incomplete after the one cell re-try
of rule F-3. agentgateway v1.7.0 drops trace events on a full reader channel (dtrace.rs:553, :674); vm-a has 8 vCPU,
16 GB and load 0.2, so CPU contention is not the cause. A run whose NR3 pair has no complete trace cannot be
classified for NR3 (the frozen reconcile gives `inconclusive`, or a lost CEL state gives a `different` witness), so
at this rate the instrument alone would decide whether NR3 reaches 9 of 10 under agentgateway.

Terms, for one agentgateway configuration (A-req x mode), read phase, where NR3 is measured:
  instrument-invalid for NR3   the run's `run.json` holds an NR3 record (its benign or its violating cell) whose
                               classified attempt has `pdp.trace_check.complete` false, that is, its trace is still
                               incomplete after the F-3 cell re-try (tests F-3, O-7, W-1 of `pdp.trace_completeness`)
  valid for NR3                every other run index. A run that is invalid under the frozen run rule (any status
                               but `completed`) or that is missing is NOT replaced: it keeps its place among NR3's
                               runs and the frozen rules count it there as an invalid run, as without this rule
  NR3 runs (the window)        the first K run indices valid for NR3, in run order, among runs 1 .. 2K
  extra run                    run K+1, K+2, ... of the configuration; run i > K is due while runs 1 .. i-1 hold fewer
                               than K valid for NR3, and i <= 2K (20 for K = 10)
  not decidable                fewer than K runs valid for NR3 among the 2K runs: NR3 under that configuration makes
                               no claim (never a negative)

What it reads. Only the run's identity and, of each NR3 record, its `pdp.trace_check` (`complete`, `problems`):
`blind()` projects a run record onto exactly these fields before anything is decided, so no verdict, decision,
delivery, witness, replay or response can reach the rule. The run STATUS is read (re-check W-1 (a),
author 2026-11-30): a run that did not complete is never replaced; the run-validity rule handles it.

What it changes. Nothing at run time: every run is measured as before. The operator script adds the extra runs
(`runner nr3 --due`), and `wpc_nc.analysis` gives NR3's counting rules C-WPC-1 and C-WPC-2 the NR3 window
instead of runs 1 .. K; the demotion NR3-R1 reads every valid run, replaced and extra runs included (O-8,
author 2026-11-29). Every other unit, the invalid-run rule and the 10% rule read runs 1 .. K
only. ToolHive (T-req) configurations are untouched: no extra run, NR3 read on runs 1 .. K.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from wpc import analysis as wa

from .trace_retry import incomplete

RULE = ("NR3-RR: runs instrument-invalid for NR3 under agentgateway are replaced by extra runs, up to 2K; NR3's "
        "rules read the first K runs valid for NR3 (WPC_NC_PLAN.md section 11; DECISIONS.md 2026-11-29 'Nextcloud (ii)')")
RULE_ID = "NR3-RR"
CASE = "NR3"
GATEWAYS = ("A-req",)                 # the agentgateway configurations only
PHASE = "reads"
NOT_DECIDABLE = "not decidable"
NOT_DUE = 3                           # exit code of `runner nr3 --due` for a run that is not due (0: due)


def cap(k: int) -> int:
    """At most 2K runs of a configuration (20 for K = 10)."""
    return 2 * k


def applies(gateway: str, phase: str = PHASE) -> bool:
    return gateway in GATEWAYS and phase == PHASE


def blind(doc: Optional[dict]) -> dict:
    """The only fields of a run record that the rule reads: the run's identity and, per NR3 record, its id and its
    classified attempt's `trace_check` (`complete`, `problems`). Nothing else is copied."""
    doc = doc if isinstance(doc, dict) else {}
    recs = []
    for r in doc.get("records") or []:
        rid = str((r or {}).get("id", "")) if isinstance(r, dict) else ""
        if rid.partition("/")[0] != CASE:
            continue
        tc = (r.get("pdp") or {}).get("trace_check") if isinstance(r.get("pdp"), dict) else None
        recs.append({"id": rid, "trace_check": ({"complete": tc.get("complete"), "problems": list(tc.get("problems") or [])}
                                                if isinstance(tc, dict) else None)})
    return {"gateway": doc.get("gateway"), "mode": doc.get("mode"), "phase": doc.get("phase"),
            "run_index": doc.get("run_index"), "nr3_records": recs}


def run_state(doc: Optional[dict]) -> dict:
    """Whether one run is instrument-invalid for NR3, from `blind(doc)` alone (the F-3 test's `incomplete`: a record
    without a `trace_check`, a call that was not sent, is never incomplete)."""
    b = blind(doc)
    why = {}
    for r in b["nr3_records"]:
        w = incomplete({"pdp": {"trace_check": r["trace_check"]}})
        if w:
            why[r["id"]] = w
    status = doc.get("status") if isinstance(doc, dict) else None
    # re-check W-1, option (a) (author 2026-11-30): a run that did not complete (any status other than `completed`)
    # is handled by the run-validity rule alone (one rerun, then an invalid run that keeps its place); it is never
    # instrument-invalid for NR3, so it is never replaced, whatever its NR3 traces
    run_invalid = doc is not None and status != "completed"
    return {"present": doc is not None, "nr3_records": [r["id"] for r in b["nr3_records"]],
            "instrument_invalid": bool(why) and not run_invalid, "incomplete": why,
            "run_invalid": run_invalid, "status": status}


def states(runs: Dict[tuple, dict], gateway: str, mode: str, k: int) -> Dict[int, dict]:
    """Run index -> `run_state` for runs 1 .. 2K of (gateway, mode, reads); `runs` is `wpc.analysis.load_runs`
    (the final attempt of each run cell; folders set aside as `.failed-N` are earlier attempts)."""
    out = {}
    for i in range(1, cap(k) + 1):
        r = runs.get((gateway, mode, PHASE, i))
        out[i] = run_state(r.get("doc") if r else None)
    return out


def load_config(camp: Path, gateway: str, mode: str, k: int) -> Dict[tuple, dict]:
    """The final attempt of runs 1 .. 2K of one configuration's read phase, as `wpc.analysis.load_runs` reads them
    (`<gateway>_<mode>/run<i>/run.json`; folders set aside as `run<i>.failed-N` are earlier attempts), in its shape
    ({key: {"doc": ...}}), without parsing the other configurations' records."""
    out: Dict[tuple, dict] = {}
    for i in range(1, cap(k) + 1):
        d = Path(camp) / f"{gateway}_{mode}" / f"run{i}"
        if not d.is_dir():
            continue
        try:
            doc = json.loads((d / "run.json").read_text())
        except (OSError, ValueError):
            doc = None
        out[(gateway, mode, PHASE, i)] = {"doc": doc}
    return out


def window(st: Dict[int, dict], k: int, gateway: str = "A-req") -> dict:
    """The runs NR3's rules read for this configuration. For ToolHive: runs 1 .. K, as without the rule."""
    if not applies(gateway):
        return {"applies": False, "k": k, "cap": k, "read": list(range(1, k + 1)), "decidable": True,
                "instrument_invalid": [], "replaced": [], "extra_runs": [], "not_read": [], "runs": None,
                "valid_for_nr3": None, "missing_read": [], "due": None}
    c = cap(k)
    bad = [i for i in range(1, c + 1) if st.get(i, {}).get("instrument_invalid")]
    ok = [i for i in range(1, c + 1) if i not in bad]
    read = ok[:k]
    present = [i for i in range(1, c + 1) if st.get(i, {}).get("present")]
    last = read[-1] if len(read) == k else c
    nxt = next((i for i in range(k + 1, c + 1) if due(st, k, i, gateway) and not st.get(i, {}).get("present")), None)
    return {"applies": True, "k": k, "cap": c, "read": read, "decidable": len(read) == k,
            "instrument_invalid": bad, "replaced": [i for i in bad if i <= last],
            "extra_runs": [i for i in present if i > k], "not_read": [i for i in present if i not in read and i not in bad],
            "runs": len(present), "valid_for_nr3": len([i for i in present if i not in bad]),
            "missing_read": [i for i in read if i not in present], "due": nxt}


def due(st: Dict[int, dict], k: int, index: int, gateway: str = "A-req") -> bool:
    """Run `index` of the configuration is part of the campaign: always for 1 .. K; for K < index <= 2K only under
    agentgateway and only while runs 1 .. index-1 hold fewer than K runs valid for NR3."""
    if index <= k:
        return index >= 1
    if not applies(gateway) or index > cap(k):
        return False
    return sum(1 for i in range(1, index) if not st.get(i, {}).get("instrument_invalid")) < k


def configurations(cases: dict) -> List[tuple]:
    """(gateway, mode) of every agentgateway configuration whose read phase has NR3."""
    c = next((x for x in cases.get("cases", []) if x.get("id") == CASE), None)
    if c is None:
        return []
    return [(g, m) for g in GATEWAYS for m in cases.get("modes", {}) if m in (c.get("modes") or {})]


def campaign(camp: Path, cases: dict, k: int) -> Dict[str, dict]:
    """Per agentgateway configuration: the window, and the state of each run (from the blind view only)."""
    out = {}
    for g, m in configurations(cases):
        st = states(load_config(camp, g, m, k), g, m, k)
        out[f"{g}/{m}"] = {"gateway": g, "mode": m, "window": window(st, k, g), "states": st}
    return out


def ranges(xs: Iterable[int], sep: str = ", ") -> str:
    """[1, 2, 4, 5, 6, 9] -> '1-2, 4-6, 9' (sep="," for a RESULT line: '1-2,4-6,9')."""
    xs = sorted(set(xs))
    out: List[str] = []
    i = 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[j + 1] == xs[j] + 1:
            j += 1
        out.append(str(xs[i]) if i == j else f"{xs[i]}-{xs[j]}")
        i = j + 1
    return sep.join(out) or "-"


def _why(st: dict) -> str:
    return "; ".join(f"{rid}: {' / '.join(w)}" for rid, w in sorted(st.get("incomplete", {}).items()))


def status_line(cfg: str, e: dict, k: int, pilot: bool = False) -> str:
    """The operator's RESULT line for one agentgateway configuration."""
    w, st = e["window"], e["states"]
    head = f"RESULT wpc nextcloud {cfg} NR3 runs (rule {RULE_ID}"
    if pilot:
        lines = []
        for i in sorted(i for i, s in st.items() if s.get("present")):
            s = st[i]
            lines.append(f"run{i} instrument-invalid for NR3 ({_why(s)})" if s["instrument_invalid"] else
                         f"run{i} valid for NR3 ({'both NR3 traces complete' if s['nr3_records'] else 'no NR3 record'})")
        return (f"{head}; pilot K={k}: not applied): " + ("; ".join(lines) or "no run") +
                f"; a counted campaign (K=10) replaces each run instrument-invalid for NR3 by an extra run (run11, run12, ...), "
                f"up to 20 runs")
    bad = " ".join(f"run{i}" for i in w["instrument_invalid"])
    if w["due"] is not None:
        status = f"INCOMPLETE: extra run run{w['due']} is due (resume the campaign with the same command)"
    elif w["decidable"]:
        status = "decidable" + (f" (run{' run'.join(map(str, w['missing_read']))} missing: counted as invalid)"
                                if w["missing_read"] else "")
    else:
        status = f"NOT DECIDABLE: fewer than {k} of {w['cap']} runs valid for NR3 (no claim)"
    return (f"{head}): runs={w['runs']} valid_for_nr3={w['valid_for_nr3']} instrument_invalid={len(w['instrument_invalid'])}"
            f"{' (' + bad + ')' if bad else ''} extra_runs={len(w['extra_runs'])} read={ranges(w['read'], ',')} {status}")


def summary(camp: Path, cases: dict, k: int) -> dict:
    """For SUMMARY.json: per configuration the window (no per-run detail beyond the blind state)."""
    out = {"rule": RULE, "k": k, "cap": cap(k), "per_configuration": {}}
    for cfg, e in campaign(camp, cases, k).items():
        w = e["window"]
        out["per_configuration"][cfg] = {x: w[x] for x in ("runs", "valid_for_nr3", "instrument_invalid", "replaced",
                                                           "extra_runs", "read", "decidable", "due")}
        out["per_configuration"][cfg]["incomplete"] = {str(i): s["incomplete"] for i, s in e["states"].items()
                                                       if s["instrument_invalid"]}
    return out
