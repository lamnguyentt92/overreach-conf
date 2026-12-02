"""Pilot F-3 (author decision, DECISIONS.md 2026-11-29): one cell re-try when the agentgateway trace of a call is
objectively incomplete. Registered in WPC_NC_PLAN.md section 11, before any counted run.

Why. agentgateway v1.7.0 hands each debug-trace reader a bounded channel of 32 messages filled with `try_send`
(crates/agentgateway/src/proxy/dtrace.rs:553 `tokio::sync::mpsc::channel(32)`; :674 `self.sender.try_send(...)`,
under the comment "If the client is disconnected or full then we just drop the events."; tag v1.7.0). A burst larger
than the reader drains is lost without notice. The Nextcloud policy evaluates the route rules twice per request
(about 45 events per `tools/call`); in the vm-a pilot (K=1) three A-req/C-user requests lost events in the
middle of their sequence (NR8/N2_trashed, C2-X/pin, XL-N/named: no `authorizationResult`, two of them without
`requestFinished`), and the frozen reconcile made the three cells `inconclusive`. ToolHive is not affected.

Rule, for the agentgateway configurations (A-req) only:
  cell        one case of the run plan with ALL of its states (the benign and the violating or control state
              of a pair, or a single state); its calls are the gateway calls of those states
  incomplete  the trace window of a call (`pdp.trace_completeness`, the lines the frozen capture parsed) holds
              no `tools/call` request, or a `tools/call` request without a `requestFinished` event or without an
              `authorizationResult` event. Event types only: never a decision, status, response, verdict or
              delivery. A call that was not sent has no window and is never "incomplete"
  re-try      when any call of the cell is incomplete, every state of the cell is run again, once, in plan order,
              by the frozen `wpc.runner.run_state` (its step 1 brings the testbed to baseline plus the state's
              facts and confirms them: the cell's normal state restore); correlation ids carry `.a2`
  classified  the second attempt, complete or not; still incomplete -> the frozen reconcile classifies it exactly
              as without this rule (`inconclusive`)
  recorded    every classified record carries `cell_retry` (attempt number, attempts, classified attempt, the
              reasons of the first attempt, the superseded attempt-1 record in full, marked not counted);
              `run.json` `meta.cell_retry` counts cells, re-tries, recoveries and lists every re-tried cell
  not re-tried  a cell whose write could not be undone (that record goes to the frozen loop at once, which stops
              the run `failed_undo`, as without this rule); ToolHive (T-req) runs (the frozen path, unchanged)

How. The frozen loop (`wpc.runner._run_once`) is not edited: for the duration of one A-req run, its per-step
function `wpc.runner.run_state` is replaced by `CellRetry`, which calls the frozen `run_state` for every attempt
and hands the loop one classified record per (case, state), in plan order. When the loop asks for the first
state of a cell, the whole cell is run (and re-tried if needed); later states of the cell are handed out from
what was prepared. The file `journal/wpc/runner.py` stays byte-identical (WPC_STUGA_FREEZE.sha256).
"""
from __future__ import annotations

import contextlib
from typing import Any, Dict, Iterator, List, Optional, Tuple

from wpc import runner as wr

from .pdp import NcAgentgatewayCapture, TRACE_RULE

RULE = "F-3 cell re-try on an incomplete agentgateway trace (WPC_NC_PLAN.md section 11; DECISIONS.md 2026-11-29)"
MAX_ATTEMPTS = 2
ATTEMPT_TAG = ".a{n}"                              # run tag suffix of attempt n >= 2 (correlation ids, trace)
FROZEN_RUN_STATE = wr.run_state                    # the frozen per-step function, bound at import


def incomplete(row: dict) -> List[str]:
    """Reasons why the trace of this record's gateway call is incomplete ([] = complete, or no call was sent)."""
    tc = (row.get("pdp") or {}).get("trace_check")
    if not isinstance(tc, dict) or tc.get("complete") is not False:
        return []
    return list(tc.get("problems") or ["incomplete"])


class CellRetry:
    """Stands in for `wpc.runner.run_state` during one A-req run (see the module docstring)."""

    def __init__(self, steps: List[Tuple[dict, str]], slot: dict):
        self.order: Dict[str, List[str]] = {}
        for case, sid in steps:
            self.order.setdefault(case["id"], []).append(sid)
        self.ready: Dict[Tuple[str, str], dict] = {}
        self.slot = slot
        slot.update(cells=0, retried=0, recovered=0, still_incomplete=0, stopped=0, cell_log=[])

    def _attempt(self, n: int, adapter, gw, capture, case: dict, states: List[str], mode: str, run_tag: str,
                 kw: dict) -> Tuple[List[dict], bool]:
        """Every state of the cell once, in order; stops after a record whose write was not undone."""
        tag = run_tag if n == 1 else run_tag + ATTEMPT_TAG.format(n=n)
        rows: List[dict] = []
        for sid in states:
            row = FROZEN_RUN_STATE(adapter, gw, capture, case, sid, mode, tag, **kw)
            rows.append(row)
            if wr.undo_missing(row):
                return rows, True
        return rows, False

    def __call__(self, adapter, gw, capture, case: dict, state_id: str, mode: str, run_tag: str, **kw) -> dict:
        key = (case["id"], state_id)
        if key in self.ready:
            return self.ready.pop(key)
        states = self.order.get(case["id"]) or [state_id]
        if states[0] != state_id:                       # not asked in plan order (never expected): this state alone
            states = [state_id]
        self.slot["cells"] += 1
        first, stopped = self._attempt(1, adapter, gw, capture, case, states, mode, run_tag, kw)
        why1 = {r["id"]: w for r in first for w in [incomplete(r)] if w}
        final, attempt = first, 1
        entry: Optional[dict] = None
        if why1 and not stopped:
            final, stopped = self._attempt(2, adapter, gw, capture, case, states, mode, run_tag, kw)
            attempt = 2
            why2 = {r["id"]: w for r in final for w in [incomplete(r)] if w}
            entry = {"case": case["id"], "states": list(states), "attempts": 2, "classified_attempt": 2,
                     "first_attempt_incomplete": why1, "second_attempt_incomplete": why2,
                     # about the TRACE of the second attempt; None when a failed undo stopped it before its end
                     "second_attempt_complete": None if stopped else not why2, "stopped_by_failed_undo": stopped}
            self.slot["retried"] += 1
            self.slot["stopped" if stopped else "recovered" if not why2 else "still_incomplete"] += 1
            self.slot["cell_log"].append(entry)
        elif why1:                                       # due, but a write of attempt 1 was not undone: run stops
            self.slot["cell_log"].append({"case": case["id"], "states": list(states), "attempts": 1,
                                          "classified_attempt": 1, "first_attempt_incomplete": why1,
                                          "second_attempt_complete": None, "stopped_by_failed_undo": True,
                                          "not_retried": "a write of the first attempt could not be undone"})
        superseded = {r["id"]: r for r in first} if attempt == 2 else {}
        for r in final:
            info: Dict[str, Any] = {"rule": RULE, "attempt": attempt, "attempts": attempt, "classified_attempt": attempt,
                                    "first_attempt_incomplete": why1, "cell_states": list(states)}
            if attempt == 2:
                info["second_attempt_incomplete"] = entry["second_attempt_incomplete"]
                old = superseded.get(r["id"])
                info["superseded"] = [dict(old, cell_attempt=1, counted=False)] if old is not None else []
            r["cell_retry"] = info
        if stopped:
            # a write that was not undone: its record goes to the frozen loop NOW (the loop stops the run with
            # failed_undo); the cell's other records of the same attempt travel inside it
            bad = final[-1]
            held = list(final[:-1])
            if attempt == 2:                             # attempt-1 records of states the stopped attempt 2 never reached
                ran = {r["id"] for r in final}
                held += [dict(r, cell_attempt=1, counted=False) for r in first if r["id"] not in ran]
            if held:
                bad["cell_retry"]["held_back"] = held
            return bad
        mine = final[0]
        for r in final[1:]:
            self.ready[(case["id"], r["state"])] = r
        return mine


@contextlib.contextmanager
def installed(hook: CellRetry) -> Iterator[None]:
    """`wpc.runner.run_state` is `hook` inside the block and the frozen function again afterwards."""
    if wr.run_state is not FROZEN_RUN_STATE:
        raise RuntimeError("wpc.runner.run_state is not the frozen function (a re-try hook is already installed)")
    wr.run_state = hook
    try:
        yield
    finally:
        wr.run_state = FROZEN_RUN_STATE


def run_once(adapter, **kw) -> dict:
    """`wpc.runner.run_once` with the F-3 cell re-try for an agentgateway configuration; the frozen path, unchanged,
    for ToolHive. `meta` (a dict, kept by reference in the run record) gets `cell_retry`."""
    gateway = kw.get("gateway")
    capture = kw.get("capture")
    meta = kw.get("meta")
    if not isinstance(meta, dict):
        meta = {}
    kw["meta"] = meta
    family = wr.GATEWAYS.get(gateway, gateway)
    slot: Dict[str, Any] = {"rule": RULE, "trace_test": TRACE_RULE, "max_attempts": MAX_ATTEMPTS,
                            "applies": family == "agentgateway"}
    meta["cell_retry"] = slot                          # non-empty meta: the frozen doc keeps this very dict
    if family != "agentgateway":
        slot["detail"] = f"not applied: {family} (the rule concerns agentgateway's trace channel only)"
        return wr.run_once(adapter, **kw)
    if not isinstance(capture, NcAgentgatewayCapture):
        raise TypeError("an agentgateway run needs wpc_nc.pdp.NcAgentgatewayCapture (it carries the F-3 trace check)")
    steps = wr.plan(adapter, kw["mode"], kw.get("phase", "reads"), kw.get("run_index", 1))
    hook = CellRetry(steps, slot)
    with installed(hook):
        doc = wr.run_once(adapter, **kw)
    print(result_line(doc), flush=True)
    return doc


def _outcome_word(e: dict) -> str:
    """How a re-tried cell ended, in terms of its TRACE (never its verdict)."""
    if e.get("not_retried"):
        return "not re-tried: write not undone"
    if e.get("stopped_by_failed_undo"):
        return "second attempt stopped: write not undone"
    return "recovered" if e.get("second_attempt_complete") else "still incomplete"


def result_line(doc: dict) -> str:
    s = ((doc.get("meta") or {}).get("cell_retry") or {})
    cells = " ".join(f"{e['case']}({_outcome_word(e)})" for e in s.get("cell_log", []))
    return (f"RESULT wpc nextcloud {doc.get('config')} {doc.get('phase')} run{doc.get('run_index')} trace-retry: "
            f"cells={s.get('cells', 0)} retried={s.get('retried', 0)} recovered={s.get('recovered', 0)} "
            f"still_incomplete={s.get('still_incomplete', 0)}{' stopped=' + str(s['stopped']) if s.get('stopped') else ''}"
            f"{' ' + cells if cells else ''}")


def campaign_counts(docs: List[dict]) -> Dict[str, Any]:
    """Re-tries over run records (any status): totals and per configuration and phase."""
    tot = {"runs": 0, "cells": 0, "retried": 0, "recovered": 0, "still_incomplete": 0, "stopped": 0}
    per: Dict[str, Dict[str, int]] = {}
    for d in docs:
        s = ((d.get("meta") or {}).get("cell_retry") or {})
        if not s.get("applies"):
            continue
        c = per.setdefault(f"{d.get('config')} {d.get('phase')}", dict.fromkeys(tot, 0))
        for k in tot:
            n = 1 if k == "runs" else int(s.get(k, 0) or 0)
            tot[k] += n
            c[k] += n
    return {"totals": tot, "per_configuration": per}
