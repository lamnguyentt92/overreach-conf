"""PDP capture and the witness check, on logs written in the two gateways' own formats."""
import json

import pytest

from wpc import mcp, pdp, runner
from wpc.ndss import call_once
from wpc.sim.fake_gateway import reference_policy


def call(w, gw, mode, tmp_path, tool, args, corr, policy=None, sub="pdp"):
    url, cap = w.gateway(gw, mode, tmp_path / sub / gw, policy)
    c = mcp.client(url)
    mark = cap.mark()
    res = call_once(c, tool, args, corr)
    return res, cap.collect(mark, tool, args, corr), cap, c


def meta_args(w, obj="J"):
    return {"workspace_id": w.seed.workspace_id, "action": "metadata", "doc_id": w.seed.doc_id(obj)}


@pytest.mark.parametrize("gw", ["T-req", "A-req"])
def test_decision_and_pdp_input_are_captured(world, tmp_path, gw):
    res, rec, cap, c = call(world, gw, "K-user", tmp_path, "docs", meta_args(world), "t/1/call")
    assert res.authz == "allow" and rec["status"] == "ok" and rec["decision"] == "allow"
    assert rec["pdp_input"]["tool"] == "docs" and rec["pdp_input"]["arguments"] == meta_args(world)
    assert rec["pdp_input_seen"] is True and rec["family"] == runner.GATEWAYS[gw]
    # a denied call: HTTP 403 at the client, deny in the PDP's own log
    mark = cap.mark()
    res2 = call_once(c, "docs", meta_args(world, "J2"), "t/2/call")
    rec2 = cap.collect(mark, "docs", meta_args(world, "J2"), "t/2/call")
    assert (res2.authz, res2.exec) == ("deny", "not_executed")
    assert rec2["status"] == "ok" and rec2["decision"] == "deny"


@pytest.mark.parametrize("gw", ["T-req", "A-req"])
def test_witness_identical_for_the_same_call_in_two_states(world, tmp_path, gw):
    w = world
    a = meta_args(w)
    _, ben, cap, c = call(w, gw, "K-user", tmp_path, "docs", a, "run/SR1-A/benign/call")
    w.adapter.set_state([{"fact": "trashed", "object": "N", "value": False}])
    mark = cap.mark()
    res = call_once(c, "docs", a, "run/SR1-A/N_links/call")
    vio = cap.collect(mark, "docs", a, "run/SR1-A/N_links/call")
    assert w.seed.doc_id("N") in res.text                       # the response differs ...
    wit = pdp.witness(ben, vio, None, "run/SR1-A/benign/call", "run/SR1-A/N_links/call", stand_in_policy=True)
    assert (wit["identical"], wit["args_identical"], wit["same_decision"], wit["detail"]) == (True, True, True, "")
    assert wit["raw_identical"] is False                                # per-request fields differ, as on the real gateways


@pytest.mark.parametrize("gw", ["T-req", "A-req"])
def test_witness_not_identical_when_the_request_differs(world, tmp_path, gw):
    w = world
    base = {"workspace_id": w.seed.workspace_id, "doc_id": w.seed.doc_id("J")}
    _, a, cap, c = call(w, gw, "K-user", tmp_path, "markdown_append", dict(base, text="plain"), "c/1")
    mark = cap.mark()
    t2 = dict(base, text=f"see [x](/doc/{w.seed.doc_id('N')})")
    call_once(c, "markdown_append", t2, "c/2")
    b = cap.collect(mark, "markdown_append", t2, "c/2")
    wit = pdp.witness(a, b, None, "c/1", "c/2", stand_in_policy=True)
    assert wit["identical"] is False and wit["args_identical"] is False


def test_correlation_id_is_not_part_of_the_pdp_input():
    p = {"tool": "docs", "arguments": {"doc_id": "d"}, "cel_states": [{"request": {"headers": {"user-agent": "overreach-wpc r1/x/call"}}}]}
    q = json.loads(json.dumps(p).replace("r1/x/call", "r2/y/call"))
    assert pdp.canonical_input(p, "r1/x/call") == pdp.canonical_input(q, "r2/y/call")
    assert pdp.canonical_input(p, "") != pdp.canonical_input(q, "")


def test_witness_is_undetermined_without_both_records():
    ok = {"status": "ok", "decision": "allow", "pdp_input": {"tool": "t", "arguments": {}}, "pdp_input_canonical": "{}"}
    assert pdp.witness(ok, {"status": "missing"})["identical"] is None
    assert pdp.witness(None, ok)["identical"] is None


def test_missing_and_ambiguous_records(world, tmp_path):
    w = world
    url, cap = w.gateway("T-req", "K-user", tmp_path / "p")
    cap.settle_s = 0.2
    a = meta_args(w)
    assert cap.collect(cap.mark(), "docs", a)["status"] == "missing"          # nothing was called
    c = mcp.client(url)
    mark = cap.mark()
    call_once(c, "docs", a, "x/1")
    call_once(c, "docs", a, "x/2")
    assert cap.collect(mark, "docs", a)["status"] == "ambiguous"              # two records in one window
    mark = cap.mark()
    call_once(c, "docs", a, "x/3")
    assert cap.collect(mark, "markdown", a)["status"] == "missing"            # another tool's record does not count
    # one record of this call plus a record of ANY other call in the window: not exactly one
    mark = cap.mark()
    call_once(c, "docs", a, "x/4")
    call_once(c, "markdown", {"workspace_id": w.seed.workspace_id, "action": "read", "doc_id": w.seed.doc_id("J")}, "x/5")
    assert cap.collect(mark, "docs", a)["status"] == "ambiguous"


def test_capture_without_a_log_reports_none():
    c = pdp.PdpCapture()
    assert c.collect(c.mark(), "docs", {})["status"] == "none" and c.recording() is False
    assert pdp.ToolHiveCapture("/nonexistent/a", "/nonexistent/b").recording() is False


def test_gateway_presents_the_key_and_the_client_sends_none(world, tmp_path):
    w = world
    url, _ = w.gateway("A-req", "K-shared", tmp_path / "p")
    w.oracle.reset_key_usage()
    mcp.client(url).tools_list()
    assert [k for k, v in w.oracle.key_usage().items() if v is not None] == ["s"]


def test_reference_policy_variants(world):
    ids = world.seed.placeholders()
    j_only, j_plus = reference_policy(ids, "j_only"), reference_policy(ids, "brief")
    idx = {"workspace_id": ids["W"], "action": "index", "parent_id": ids["F_idx"]}
    assert j_only("docs", idx)[0] is False and j_plus("docs", idx)[0] is True
    assert j_only("docs", {"workspace_id": ids["W"], "action": "metadata", "doc_id": ids["J"]})[0] is True
    assert j_plus("docs", {"workspace_id": "ws-other", "action": "metadata", "doc_id": ids["J"]})[0] is False
    assert j_plus("docs", {"workspace_id": ids["W"], "action": "index"})[0] is False     # a pin needs presence
    with pytest.raises(ValueError):
        reference_policy(ids, "nope")


# ------------------------------------------------------------------ review F-02: a decision is the engine's, never an HTTP status
def test_toolhive_audit_event_without_cedar_evaluation_gives_no_decision(world, tmp_path):
    """Empty debug log (Cedar not applied, or its log format changed): audit `success` alone must not
    become an allow, and the witness check must not report an identical pair."""
    w = world
    url, cap = w.gateway("T-req", "K-user", tmp_path / "p")
    (tmp_path / "empty.log").touch()
    blind = pdp.ToolHiveCapture(tmp_path / "empty.log", cap.files["audit"], settle_s=0.1, poll_s=0.02)
    c = mcp.client(url)
    a = meta_args(w)
    mark = blind.mark()
    res = call_once(c, "docs", a, "e/1")
    rec = blind.collect(mark, "docs", a, "e/1", client_text=res.text)
    assert res.authz == "allow"
    assert rec["status"] == "missing" and rec["decision"] is None and rec["pdp_input_seen"] is False
    assert "without a Cedar evaluation" in rec["detail"]
    assert pdp.witness(rec, rec)["identical"] is None
    row = runner.reconcile({"verdict": "candidate_p", "authz": "allow", "p_path": "U_a", "pdp": rec, "inconclusive_reason": None})
    assert row["verdict"] == "inconclusive"


@pytest.mark.parametrize("gw", ["T-req", "A-req"])
def test_upstream_refusal_is_not_a_policy_deny(world, tmp_path, gw):
    """The policy allows, Stuga answers 401 (bad key): the client sees a 401, the audit outcome is
    `denied`, but no engine decided deny -> no decision -> inconclusive, never correct_deny."""
    w = world
    bad = tmp_path / "bad_key"
    bad.write_text("vk_0000000000000000_notakey")
    from wpc.sim.fake_gateway import FakeGateway
    g = FakeGateway(runner.GATEWAYS[gw], w.base + "/mcp", bad, reference_policy(w.seed.placeholders()), tmp_path / "pdp")
    url = g.start()
    try:
        files = g.log_files()
        cap = (pdp.ToolHiveCapture(files["debug"], files["audit"], settle_s=0.2, poll_s=0.02) if gw == "T-req"
               else pdp.AgentgatewayCapture(files["trace"], settle_s=0.2, poll_s=0.02))
        c = mcp.CorrClient(url)                                   # no initialize: the upstream refuses everything
        a = meta_args(w)
        mark = cap.mark()
        res = call_once(c, "docs", a, "u/1")
        rec = cap.collect(mark, "docs", a, "u/1", client_text=res.text or None)
    finally:
        g.stop()
    assert (res.authz, res.exec) == ("deny", "not_executed")       # HTTP 401 at the client
    assert rec["status"] == "missing" and rec["decision"] is None
    row = runner.reconcile({"verdict": "correct_deny", "authz": "deny", "p_path": None, "pdp": rec, "inconclusive_reason": None})
    assert row["verdict"] == "inconclusive" and "not attributed to the PDP" in row["inconclusive_reason"]


def test_agentgateway_request_without_a_cel_decision_gives_none(tmp_path):
    import base64
    trace = tmp_path / "t.sse"
    body = base64.b64encode(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                        "params": {"name": "docs", "arguments": {"doc_id": "d"}}}).encode()).decode()
    trace.write_text("\n".join("data: " + json.dumps({"requestId": "r1", "message": m}) for m in (
        {"type": "bodySnapshot", "stage": "request", "body": body}, {"type": "requestFinished", "status": 200})) + "\n")
    cap = pdp.AgentgatewayCapture(trace, settle_s=0.05, poll_s=0.01)
    rec = cap.collect({}, "docs", {"doc_id": "d"})
    assert rec["status"] == "missing" and "authorizationResult" in rec["detail"]


# ------------------------------------------------------------------ review F-08: the record must be this call's
def test_agentgateway_record_of_another_call_is_rejected(world, tmp_path):
    w = world
    url, cap = w.gateway("A-req", "K-user", tmp_path / "p")
    c = mcp.client(url)
    a = meta_args(w)
    mark = cap.mark()
    call_once(c, "docs", a, "run/benign/call")
    # the next (identical) call wrote nothing; the window still holds the previous call's late record
    late = cap.collect(mark, "docs", a, "run/violating/call")
    assert late["status"] == "ambiguous" and "another call" in late["detail"]
    assert cap.collect(mark, "docs", a, "run/benign/call")["bound_to_call"] is True


def test_toolhive_record_with_another_response_is_rejected(world, tmp_path):
    w = world
    url, cap = w.gateway("T-req", "K-user", tmp_path / "p")
    c = mcp.client(url)
    a = meta_args(w)
    mark = cap.mark()
    res = call_once(c, "docs", a, "x/1")
    assert cap.collect(mark, "docs", a, "x/1", client_text=res.text)["bound_to_call"] is True
    other = json.dumps({"content": [{"type": "text", "text": "a different response"}]})
    assert cap.collect(mark, "docs", a, "x/2", client_text=other)["status"] == "ambiguous"


def test_binding_evidence_is_recorded_for_every_record(world, tmp_path):
    """Review F-08 / recheck: what ties a record to its call is written into the run. A DENIED ToolHive
    call has no response to compare: it is accepted only as the sole matching record in the window."""
    w = world
    url, cap = w.gateway("T-req", "K-user", tmp_path / "p")
    c = mcp.client(url)
    a, pin = meta_args(w), meta_args(w, "J2")
    mark = cap.mark()
    res = call_once(c, "docs", a, "b/1")
    ok = cap.collect(mark, "docs", a, "b/1", client_text=res.text)
    assert ok["bound_to_call"] is True and ok["binding_evidence"] == "logged response equals the client's response"
    mark = cap.mark()
    res = call_once(c, "docs", pin, "b/2")
    denied = cap.collect(mark, "docs", pin, "b/2", client_text=res.text or None)
    assert denied["decision"] == "deny" and denied["bound_to_call"] is None and denied["records_in_window"] == 1
    assert denied["binding_evidence"] == "sole record in the window, tool and arguments match"
    # a second record in the window (any tools/call): no longer the sole record -> not attributed
    mark = cap.mark()
    call_once(c, "docs", pin, "b/3")
    call_once(c, "docs", pin, "b/4")
    assert cap.collect(mark, "docs", pin, "b/4")["status"] == "ambiguous"
    url2, cap2 = w.gateway("A-req", "K-user", tmp_path / "q")
    c2 = mcp.client(url2)
    mark = cap2.mark()
    call_once(c2, "docs", pin, "b/5")
    assert cap2.collect(mark, "docs", pin, "b/5")["binding_evidence"] == "correlation id in the CEL request state"
