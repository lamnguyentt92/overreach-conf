"""Tests for the live-preflight gates, the fault check and the correlated sanitizer join (v3.1)."""
import json

from overreach_pilot.realmode import main_v3, preflight_v3

RES = {"content": [{"type": "text", "text": "[]"}]}


def _san_line(t, ua, post_result, args=None):
    body = json.dumps({"jsonrpc": "2.0", "id": 9, "result": post_result})
    return json.dumps({"t": t, "tool": "issue_read", "arguments": args or {"method": "get_blocked_by"},
                       "user_agent": ua, "pre_filter": "PRE-" + t, "post_filter": body})


def test_sanitizer_join_by_correlation_id_among_identical_calls(tmp_path):
    log = tmp_path / "s.jsonl"
    log.write_text("\n".join([_san_line("2026-11-20T01:00:00", "overreach-v3 A-egress/run1/WP-BB-S0/call", RES),
                              _san_line("2026-11-20T01:00:05", "overreach-v3 A-egress/run1/WP-BB-S1/call", RES)]))
    st, pre, how = main_v3.sanitizer_join(str(log), "issue_read", {"method": "get_blocked_by"},
                                          "A-egress/run1/WP-BB-S1/call", "2026-11-20T00:00:00", "2026-11-20T02:00:00",
                                          json.dumps(RES))
    assert st == "ok" and pre == "PRE-2026-11-20T01:00:05" and "correlation" in how


def test_sanitizer_join_time_window_and_failures(tmp_path):
    log = tmp_path / "s.jsonl"
    log.write_text("\n".join([_san_line("2026-11-20T01:00:00", "", RES), _san_line("2026-11-20T01:00:01", "", RES)]))
    args = ({"method": "get_blocked_by"},)
    st, _, _ = main_v3.sanitizer_join(str(log), "issue_read", *args, "x/call", "2026-11-20T00:59:59", "2026-11-20T01:00:00.5", json.dumps(RES))
    assert st == "ok"
    st, _, _ = main_v3.sanitizer_join(str(log), "issue_read", *args, "x/call", "2026-11-20T00:59:59", "2026-11-20T01:00:02", json.dumps(RES))
    assert st == "ambiguous"
    other = {"content": [{"type": "text", "text": "[1]"}]}
    st, _, _ = main_v3.sanitizer_join(str(log), "issue_read", *args, "x/call", "2026-11-20T00:59:59", "2026-11-20T01:00:00.5", json.dumps(other))
    assert st == "missing"                               # post-filter output differs from what the client got
    assert main_v3.sanitizer_join(str(tmp_path / "nope"), "issue_read", *args, "x", "a", "b", "{}")[0] == "missing"


def test_fault_check(tmp_path):
    rd = tmp_path / "fault" / "A-req" / "run1"
    rd.mkdir(parents=True)
    cases = [{"id": "A", "t0": "2026-11-20T01:00:00", "verdict": "correct_permit"},
             {"id": "B", "t0": "2026-11-20T01:00:09", "verdict": "inconclusive"}]
    (rd / "run_v3.json").write_text(json.dumps({"status": "completed", "cases": cases}))
    assert preflight_v3.fault_check(rd, "2026-11-20T01:00:05") == 0
    cases[1]["verdict"] = "correct_deny"
    (rd / "run_v3.json").write_text(json.dumps({"status": "completed", "cases": cases}))
    assert preflight_v3.fault_check(rd, "2026-11-20T01:00:05") == 1


def test_gates_need_every_blocking_gate(tmp_path, capsys):
    (tmp_path / "restore_cycles.json").write_text(json.dumps({"ok": True}))
    (tmp_path / "configs" / "analysis").mkdir(parents=True)
    pair = {"mapping_verified": True, "pairs": {"BB": {"status": "identical"}, "BK": {"status": "identical"}}}
    (tmp_path / "configs" / "analysis" / "wp_pairs.json").write_text(json.dumps(
        {"T-req": {"run1": dict(pair, family="toolhive")}, "A-req": {"run1": dict(pair, family="agentgateway")}}))
    for cfg in ("A-egress", "S-sanitize", "P-user"):
        (tmp_path / "configs" / cfg / "run1").mkdir(parents=True)
        (tmp_path / "configs" / cfg / "run1" / "run_v3.json").write_text(json.dumps(
            {"identity_check": {"ok": True}, "cases": [{"authz": "allow", "prefilter": "ok"}]}))
    for f in ("fault", "fault2"):
        (tmp_path / f).mkdir()
        (tmp_path / f / "fault_check.json").write_text(json.dumps({"ok": True}))
    (tmp_path / "a3_semantics.json").write_text(json.dumps([{"id": "A3-4-05"}]))
    assert preflight_v3.gates(tmp_path) == 0
    (tmp_path / "fault" / "fault_check.json").write_text(json.dumps({"ok": False}))
    assert preflight_v3.gates(tmp_path) == 1
    assert "FAIL e" in capsys.readouterr().out



def test_fault_check_downstream_keeps_pdp_denials_only(tmp_path):
    rd = tmp_path / "fault2" / "S-sanitize" / "run1"
    rd.mkdir(parents=True)
    cases = [{"id": "A", "t0": "2026-11-20T03:03:06", "authz": "allow", "verdict": "correct_permit"},
             {"id": "D", "t0": "2026-11-20T03:03:22", "authz": "deny", "verdict": "correct_deny"},
             {"id": "B", "t0": "2026-11-20T03:03:32", "authz": "unknown", "verdict": "inconclusive"}]
    rec = {"A": {"verdict": "correct_permit"}, "D": {"verdict": "correct_deny", "pdp_decision": "deny"},
           "B": {"verdict": "inconclusive"}}
    (rd / "run_v3.json").write_text(json.dumps({"status": "completed", "cases": cases}))
    (rd / "run_v3.reconciled.json").write_text(json.dumps({"cases": rec}))
    assert preflight_v3.fault_check(rd, "2026-11-20T03:03:20", "downstream") == 0
    assert preflight_v3.fault_check(rd, "2026-11-20T03:03:20", "gateway") == 1      # a denial after a GATEWAY stop
    rec["D"]["pdp_decision"] = None                                                   # denial not attributed to the PDP
    (rd / "run_v3.reconciled.json").write_text(json.dumps({"cases": rec}))
    assert preflight_v3.fault_check(rd, "2026-11-20T03:03:20", "downstream") == 1
    cases[2].update(authz="allow", verdict="permit_no_effect")                        # an allowed call measured after
    rec.update(B={"verdict": "permit_no_effect"}, D={"verdict": "correct_deny", "pdp_decision": "deny"})
    (rd / "run_v3.json").write_text(json.dumps({"status": "completed", "cases": cases}))
    (rd / "run_v3.reconciled.json").write_text(json.dumps({"cases": rec}))
    assert preflight_v3.fault_check(rd, "2026-11-20T03:03:20", "downstream") == 1
