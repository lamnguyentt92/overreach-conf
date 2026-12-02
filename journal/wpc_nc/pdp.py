"""PDP capture for Nextcloud: the frozen captures of `wpc.pdp`, plus one rule for tools WITHOUT arguments.

The frozen ToolHive join (NDSS `pdp_extract.toolhive_records`) attaches a Cedar evaluation to an audited
call only when its context carries an `arg_*` key, because a `tools/list` produces evaluations without
arguments. Two Nextcloud tools take no argument (`list_trash`, the unpinnable contrast NR8, and
`list_calendars`), so their calls would never get a PDP record under ToolHive.

Rule added here, and only for a call whose arguments are empty and that the frozen join left without a
PDP input: the record is completed when the log window holds EXACTLY ONE audited tools/call and EXACTLY
ONE Cedar evaluation, that evaluation's action is `call_tool`, its resource is this tool, and its context
is an object without any `arg_*` key. The runner makes one call per window and sends no `tools/list`
inside it, so such an evaluation can only be this call's. Anything else stays "missing" (the verdict is
then INCONCLUSIVE). The decision rule is the frozen one: the Cedar decision, which the audit outcome
(an HTTP status) must agree with. Unverified on real thv output until the pilot.

Second addition (pilot F-3, 2026-11-29): `NcAgentgatewayCapture` is the frozen agentgateway capture plus the
registered trace-completeness test of each call's window (`trace_completeness`), which `trace_retry` uses to
re-try a cell once. The frozen record itself is not changed.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from wpc import ndss
from wpc import pdp as _frozen_pdp

# Nextcloud only (2026-11-29, before any Nextcloud run): the blind agentgateway policy checks an argument's
# type with `type(x) == list`. `list` is a CEL type identifier like `string`, which the frozen scan already
# treats as a CEL word; without it the frozen scan reads `list` as an unlogged input root and every
# agentgateway witness would stay undetermined. Adding it changes no Stuga result (the Stuga campaign and
# analysis never import this module) and does not edit the frozen file.
_frozen_pdp._CEL_WORDS.add("list")
from wpc.pdp import AgentgatewayCapture, ToolHiveCapture, _kv

__all__ = ["AgentgatewayCapture", "NcAgentgatewayCapture", "NcToolHiveCapture", "trace_completeness"]

# ---------------------------------------------------------------------- pilot F-3: trace completeness
# agentgateway v1.7.0 feeds each debug-trace reader through a bounded channel of 32 messages filled with
# `try_send` (crates/agentgateway/src/proxy/dtrace.rs:553 `tokio::sync::mpsc::channel(32)`; :674
# `self.sender.try_send(...)`, under the comment "If the client is disconnected or full then we just drop the
# events."): a burst larger than the reader drains is lost without notice. The registered test below
# (WPC_NC_PLAN.md section 11, DECISIONS.md 2026-11-29 "Pilot F-3") decides from the trace alone whether a call's
# record can be complete; `trace_retry` re-tries the cell.
TRACE_RULE = ("F-3: tools/call request with requestFinished and authorizationResult; O-7: every rule evaluation covered by its authorizationResult, each layer one authorizationResult, its evaluations the rules in order up to some rule then all of them; W-1: a call forwarded to the backend has two authorizationResult events (WPC_NC_PLAN.md section 11)")
FINISHED, AUTHZ = "requestFinished", "authorizationResult"


def _event_types(lines: Iterable[str]) -> Dict[Any, Counter]:
    """requestId -> how many events of each message TYPE the window holds (nothing else is read)."""
    out: Dict[Any, Counter] = {}
    for ln in lines:
        if not ln.startswith("data:"):
            continue
        try:
            ev = json.loads(ln[5:].strip())
        except ValueError:
            continue
        if not isinstance(ev, dict):
            continue
        msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
        out.setdefault(ev.get("requestId"), Counter())[str(msg.get("type"))] += 1
    return out


def _norm(x) -> str:
    return " ".join(str(x).split())


def _sequences(lines: Iterable[str]) -> Dict[Any, List[tuple]]:
    """requestId -> its events in order, reduced to (type, expression text | rule names). Only expression TEXTS
    and rule NAMES are kept: no result, match flag, decision, status or body."""
    out: Dict[Any, List[tuple]] = {}
    for ln in lines:
        if not ln.startswith("data:"):
            continue
        try:
            ev = json.loads(ln[5:].strip())
        except ValueError:
            continue
        msg = ev.get("message") if isinstance(ev, dict) and isinstance(ev.get("message"), dict) else {}
        t = str(msg.get("type"))
        if t == "cel":
            out.setdefault(ev.get("requestId"), []).append((t, _norm(msg.get("expr"))))
        elif t == AUTHZ:
            out.setdefault(ev.get("requestId"), []).append((t, tuple(_norm(r.get("name")) for r in (msg.get("rules") or [])
                                                                     if isinstance(r, dict))))
    return out


def continuity_problems(seq: List[tuple]) -> List[str]:
    """O-7 (DECISIONS.md 2026-11-29). agentgateway v1.7.0 evaluates an authorization layer's rules in order up to
    the first match, then all of them again, then emits that layer's `authorizationResult` naming the rules
    (verified on every complete tools/call request of the vm-a pilot, 23 of 23; Layer 2 = the route
    `authorization` rules, Layer 1 = `mcpAuthorization`). A dropped event therefore leaves: an evaluation whose
    rule no `authorizationResult` of the request names, a layer with other than one `authorizationResult`, or a
    layer whose evaluations are not R[:j] + R for some 1 <= j <= len(R). Reads only texts and names."""
    probs: List[str] = []
    layers = [names for t, names in seq if t == AUTHZ]
    cel = [x for t, x in seq if t == "cel"]
    covered = {x for names in layers for x in names}
    stray = [x for x in cel if x not in covered]
    if stray:
        probs.append(f"{len(stray)} rule evaluation(s) without their {AUTHZ} event")
    for names, count in Counter(layers).items():
        if count != 1:
            probs.append(f"{count} {AUTHZ} events for one layer of {len(names)} rule(s)")
        rules, mine = list(names), [x for x in cel if x in set(names)]
        if rules and not any(mine == rules[:j] + rules for j in range(1, len(rules) + 1)):
            probs.append(f"a gap in a layer of {len(rules)} rule(s): {len(mine)} evaluation(s) not in rule order")
    return probs


def trace_completeness(lines: Iterable[str]) -> dict:
    """The registered completeness test of ONE call's trace window (the lines the frozen capture parsed).

    Incomplete when the window holds no `tools/call` request, or a `tools/call` request has no `requestFinished`
    event or no `authorizationResult` event. Requests are grouped and recognised as `tools/call` by the frozen
    NDSS parser (`parse_agw_sse`: the JSON-RPC body or the CEL `mcp` state); of its output only the request id
    and the tool name are read. The test counts event TYPES: it never reads a decision, a rule's result, an
    HTTP status, a response, a verdict or a delivery, so it cannot depend on the call's outcome."""
    lines = list(lines)
    types = _event_types(lines)
    reqs: List[dict] = []
    for r in ndss.parse_agw_sse(lines):
        t = types.get(r.get("request_id"), Counter())
        reqs.append({"request_id": r.get("request_id"), "tools_call": bool(r.get("tool")), "tool": r.get("tool"),
                     "events": sum(t.values()), AUTHZ: t[AUTHZ], FINISHED: t[FINISHED],
                     "backend_events": t["backendCallStart"] + t["backendCallResult"]})
    calls = [r for r in reqs if r["tools_call"]]
    problems: List[str] = [] if calls else ["no tools/call request in the call's trace window"]
    seqs = _sequences(lines)
    for r in calls:
        if not r[FINISHED]:
            problems.append(f"request {r['request_id']} ({r['tool']}): no {FINISHED} event")
        if not r[AUTHZ]:
            problems.append(f"request {r['request_id']} ({r['tool']}): tools/call without an {AUTHZ} event")
        elif r[FINISHED]:                                # O-7 and W-1 only where F-3 found nothing
            for pr in continuity_problems(seqs.get(r["request_id"], [])):
                problems.append(f"request {r['request_id']} ({r['tool']}): O-7 {pr}")
            if r["backend_events"] and r[AUTHZ] != 2:
                problems.append(f"request {r['request_id']} ({r['tool']}): W-1 forwarded to the backend with "
                                f"{r[AUTHZ]} {AUTHZ} event(s), not 2 (Layer 2 and Layer 1)")
    return {"rule": TRACE_RULE, "complete": not problems, "problems": problems, "requests": reqs}


class NcAgentgatewayCapture(AgentgatewayCapture):
    """The frozen agentgateway capture, unchanged (same join, decision and PDP input), plus `trace_check`: the
    F-3 completeness test of exactly the lines the frozen parser read last for this call. It only adds that
    key to the record; nothing of the frozen record is changed."""

    def __init__(self, trace: Path, **kw):
        super().__init__(trace, **kw)
        self._parsed: Dict[str, List[str]] = {}

    def _new_lines(self, mark: Dict[str, int], which: str) -> List[str]:
        lines = super()._new_lines(mark, which)
        self._parsed[which] = lines                     # what the frozen `_records` parses (the last read wins)
        return lines

    def collect(self, mark: Dict[str, int], tool: str, args: dict, corr: str = "",
                client_text: Optional[str] = None) -> dict:
        self._parsed = {}
        rec = super().collect(mark, tool, args, corr, client_text)
        rec["trace_check"] = trace_completeness(self._parsed.get("trace", []))
        return rec


def _names(entity, want: str) -> bool:
    """A Cedar entity reference from the check line (JSON form {"__entity": {type, id}} or text
    `Type::"id"`) names exactly `want`."""
    if isinstance(entity, dict):
        e = entity.get("__entity", entity)
        return isinstance(e, dict) and e.get("id") == want
    return isinstance(entity, str) and entity.strip().endswith(f'::"{want}"')


class NcToolHiveCapture(ToolHiveCapture):
    def _records(self, mark: Dict[str, int]) -> List[dict]:
        recs = super()._records(mark)
        if len(recs) != 1 or recs[0].get("pdp_input_seen") or recs[0].get("arguments"):
            return recs
        r = recs[0]
        calls = [a for a in ndss.parse_thv_audit(self._new_lines(mark, "audit")) if a["tool"]]
        cedar = ndss.parse_thv_debug(self._new_lines(mark, "debug"))
        if len(calls) != 1 or len(cedar) != 1:
            return recs
        ev, chk = cedar[0], _kv(cedar[0].get("check"))
        ctx = ev.get("context")
        if not (_names(chk.get("action"), "call_tool") and _names(chk.get("resource"), r["tool"])
                and isinstance(ctx, dict) and not any(str(k).startswith("arg_") for k in ctx)):
            return recs
        outcome = {"success": "allow", "denied": "deny"}.get(calls[0].get("outcome"))
        cd = ev.get("decision")
        dec, why = None, ""
        if cd not in ("allow", "deny"):
            why = "audit event without a Cedar decision in the debug log"
        elif cd == outcome:
            dec = cd
        else:
            why = f"Cedar decided {cd} but the audit outcome is {calls[0].get('outcome')!r} (HTTP status, not a policy decision)"
        return [dict(r, decision=dec, pdp_input_seen=True, detail=why,
                     pdp_input={"tool": r["tool"], "arguments": r.get("arguments"), "cedar_check": chk, "cedar_context": ctx},
                     evidence={"audit_outcome": calls[0].get("outcome"), "cedar_decision": cd,
                               "join": "no-argument rule: sole call and sole Cedar evaluation in the window"})]

