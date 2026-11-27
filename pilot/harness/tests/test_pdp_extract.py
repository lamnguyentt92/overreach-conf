"""Tests for the §6.3a PDP decision extractor (synthetic logs shaped like the real ones:
agentgateway v1.7.0 proxy/dtrace.rs Message{requestId, message{type,…}}; ToolHive v0.66.0
slog debug lines + audit events)."""
import base64
import json
from pathlib import Path

from overreach_pilot.capture import pdp_extract as px

SUITE = json.loads((Path(__file__).resolve().parents[2] / "testbed" / "policies" / "witness_suite.json").read_text())
SUITE = SUITE if isinstance(SUITE, list) else SUITE.get("cases") or SUITE.get("witnesses")
CASE = {c["id"]: c for c in SUITE}
RDX06, RDX15 = CASE["RDX-06"], CASE["RDX-15"]
LEAK = '{"html_url":"http://gitea:3000/v/vault/issues/1","title":"x"}'


def _sse(rid, msg):
    return "data: " + json.dumps({"requestId": rid, "event_end": 1, "severity": "info", "message": msg})


def _call(case):
    return json.dumps({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                       "params": {"name": case["tool"], "arguments": case["arguments"]}})


def _b64(s):
    return base64.b64encode(s.encode()).decode()


def test_agw_trace_grouped_per_request_with_rules_and_leak():
    lines = [
        _sse(1, {"type": "requestStarted"}),
        _sse(1, {"type": "bodySnapshot", "id": 1, "stage": "request", "body": _b64(_call(RDX06))}),
        _sse(1, {"type": "authorizationResult", "result": "allow",
                 "rules": [{"name": 'mcp.tool.name == "issue_read"', "matched": True, "mode": "allow"}]}),
        _sse(2, {"type": "requestStarted"}),
        _sse(2, {"type": "bodySnapshot", "id": 2, "stage": "request", "body": _b64(_call(RDX15))}),
        _sse(1, {"type": "authorizationResult", "result": "allow",
                 "rules": [{"name": "default(mcp.methodName…", "matched": True, "mode": "require"}]}),
        _sse(1, {"type": "bodySnapshot", "id": 3, "stage": "response",
                 "body": _b64('event: message\ndata: {"result":{"content":[{"type":"text","text":%s}]}}' % json.dumps(LEAK))}),
        _sse(1, {"type": "requestFinished", "status": 200}),
        _sse(2, {"type": "authorizationResult", "result": "deny",
                 "rules": [{"name": "require…", "matched": False, "mode": "require"}]}),
        _sse(2, {"type": "requestFinished", "status": 403}),
        ": keepalive",
    ]
    recs = px.parse_agw_sse(lines)
    assert [r["request_id"] for r in recs] == [1, 2]
    r1, r2 = recs
    assert r1["tool"] == "issue_read" and r1["arguments"] == RDX06["arguments"]
    assert r1["decision"] == "allow" and len(r1["authz"]) == 2
    assert "v/vault#1" in r1["response_locators"]
    assert r2["decision"] == "deny" and r2["status"] == 403
    rows = {r["case"]: r for r in px.join_cases(recs, SUITE)}
    assert rows["RDX-06"]["decision"] == "allow" and rows["RDX-06"]["target_in_response"] is True
    assert rows["RDX-15"]["decision"] == "deny" and rows["RDX-15"]["target_in_response"] is False


def test_agw_args_from_cel_state_when_no_body_snapshot():
    state = {"mcp": {"methodName": "tools/call",
                     "tool": {"name": RDX06["tool"], "arguments": RDX06["arguments"]}}}
    recs = px.parse_agw_sse([_sse(9, {"type": "cel", "expr": "x", "requestState": state, "result": True}),
                             _sse(9, {"type": "authorizationResult", "result": "allow", "rules": []})])
    assert recs[0]["arguments"] == RDX06["arguments"] and recs[0]["pdp_input_seen"]


def test_toolhive_audit_plus_cedar_debug():
    dbg = [
        'time=2026-11-20T00:00:00Z level=DEBUG msg="cedar authorization check" principal=Client::"x" action=Action::"call_tool" resource=Tool::"issue_read"',
        'time=2026-11-20T00:00:00Z level=DEBUG msg="cedar context" context="{arg_issue_number: decimal(\\"1.0\\"), arg_method: \\"get_blocked_by\\"}"',
        'time=2026-11-20T00:00:00Z level=DEBUG msg="cedar decision" decision=allow diagnostic={}',
        'time=2026-11-20T00:00:01Z level=DEBUG msg="cedar authorization check" principal=Client::"x" action=Action::"call_tool" resource=Tool::"issue_read"',
        'time=2026-11-20T00:00:01Z level=DEBUG msg="cedar context" context="{arg_issue_number: decimal(\\"2.0\\")}"',
        'time=2026-11-20T00:00:01Z level=DEBUG msg="cedar decision" decision=deny diagnostic={}',
    ]
    audit = [
        json.dumps({"type": "mcp_tool_call", "outcome": "success",
                    "data": {"request": json.loads(_call(RDX06)), "response": {"result": {"content": [{"text": LEAK}]}}}}),
        json.dumps({"time": "t", "msg": "audit", "event": {"type": "mcp_tool_call", "outcome": "denied",
                                                          "data": {"request": _call(RDX15)}}}),
    ]
    cedar = px.parse_thv_debug(dbg)
    assert [c["decision"] for c in cedar] == ["allow", "deny"]
    assert "arg_method" in cedar[0]["context"]
    recs = px.toolhive_records(px.parse_thv_audit(audit), cedar)
    rows = {r["case"]: r for r in px.join_cases(recs, SUITE)}
    assert rows["RDX-06"]["decision"] == "allow" and rows["RDX-06"]["pdp_input_seen"]
    assert rows["RDX-06"]["target_in_response"] is True
    assert rows["RDX-15"]["decision"] == "deny"


def test_cross_check_with_client_and_unobserved_cases():
    smoke = {"A_objects": ["u/journal#1"],
             "cases": [{"id": "RDX-06", "verdict": "candidate_p", "gateway_permitted": True},
                       {"id": "RDX-15", "verdict": "correct_deny", "gateway_permitted": True}]}
    recs = [{"tool": RDX06["tool"], "arguments": RDX06["arguments"], "decision": "allow", "pdp_input_seen": True},
            {"tool": RDX15["tool"], "arguments": RDX15["arguments"], "decision": "deny", "pdp_input_seen": True}]
    rows = {r["case"]: r for r in px.join_cases(recs, SUITE, smoke)}
    assert rows["RDX-06"]["decision_matches_client"] is True
    assert rows["RDX-15"]["decision_matches_client"] is False          # flagged, never hidden
    assert rows["RDX-04"]["observed"] is False and rows["RDX-04"]["decision"] is None
    assert rows["RDX-06"]["target_in_scope"] is False and rows["RDX-01"]["target_in_scope"] is True
