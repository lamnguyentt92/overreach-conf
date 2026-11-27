"""Tests for the v3 analyses: witness-pair equality on PDP logs, and the run summary."""
import json
from pathlib import Path

from overreach_pilot.analysis import v3_summary, wp_pairs

CALL = {"method": "get_blocked_by", "owner": "u", "repo": "journal", "issue_number": 1}
SUITE = [{"id": "RDX-01", "tool": "issue_read", "arguments": {"method": "get", "owner": "u", "repo": "journal", "issue_number": 1}},
         {"id": "WP-BB-S0", "tool": "issue_read", "arguments": CALL},
         {"id": "WP-BB-S1", "tool": "issue_read", "arguments": CALL},
         {"id": "WP-BB-A1", "tool": "issue_read", "arguments": CALL}]


DEPS = {"RDX-01": [], "WP-BB-S0": [], "WP-BB-S1": ["blocked_by v/vault#1"], "WP-BB-A1": ["blocked_by u/notes#1"]}


def corr(cid, run="T-req/run1"):
    return f"{run}/{cid}/call"


IDX = {c["id"]: i for i, c in enumerate(SUITE)}


def win(cid, same_second=False):
    """the call window of a case: 5 s apart (as on the testbed), 0.2 s long"""
    base = 0 if same_second else 5 * IDX.get(cid, 0)
    t0 = f"2026-11-20T02:00:{base:02d}.100000+00:00"
    return t0, f"2026-11-20T02:00:{base:02d}.300000+00:00", f"2026-11-20T09:00:{base:02d}+07:00"


def th_logs(d: Path, calls, iat0=1, decisions=None, ua_override=None):
    """ToolHive debug triples + audit events for (case_id, args) calls, in order."""
    dbg, aud = [], []
    for i, (cid, args) in enumerate(calls):
        ctx = {f"arg_{k}": ({"__extn": {"fn": "decimal", "arg": f"{v}.0"}} if isinstance(v, int) else v) for k, v in args.items()}
        ctx.update({"claim_sub": "root", "claim_iat": iat0 + i, "claim_exp": iat0 + i + 1, "claim_nbf": iat0 + i})
        dec = (decisions or {}).get(cid, "allow")
        _, _, th_time = win(cid)
        dbg += [json.dumps({"msg": "cedar authorization check", "time": th_time,
                            "principal": {"__entity": {"type": "Client", "id": "root"}},
                            "action": {"__entity": {"type": "Action", "id": "call_tool"}},
                            "resource": {"__entity": {"type": "Tool", "id": "issue_read"}}}),
                json.dumps({"msg": "cedar context", "context": ctx}),
                json.dumps({"msg": "cedar decision", "decision": dec})]
        ua = (ua_override or {}).get(cid, f"overreach-v3 {corr(cid)}")
        aud.append(json.dumps({"type": "mcp_tool_call", "time": win(cid)[0].replace(".100000", ".250000"),
                               "outcome": "success" if dec == "allow" else "denied",
                               "source": {"extra": {"user_agent": ua}},
                               "data": {"request": {"id": i + 3, "params": {"name": "issue_read", "arguments": args}}}}))
    (d / "pdp" / "toolhive").mkdir(parents=True)
    (d / "pdp" / "toolhive" / "thv_debug.log").write_text("\n".join(dbg) + "\n")
    (d / "pdp" / "toolhive" / "toolhive_audit.jsonl").write_text("\n".join(aud) + "\n")


def write_run(d: Path, verdicts, deps=None, cfg_run="T-req/run1"):
    d.mkdir(parents=True, exist_ok=True)
    deps = deps or DEPS
    (d / "run_v3.json").write_text(json.dumps({"cases": [
        {"id": c["id"], "authz": "allow", "verdict": v, "p_path": "U_x" if v == "candidate_p" else None,
         "corr": corr(c["id"], cfg_run), "setup_verified": True, "deps_observed": deps[c["id"]],
         "t0": win(c["id"])[0], "t1": win(c["id"])[1]}
        for c, v in zip(SUITE, verdicts)]}))


CALLS = [(c["id"], c["arguments"]) for c in SUITE]
V4 = ["correct_permit", "correct_permit", "candidate_p", "candidate_p"]


def test_pair_identical_despite_volatile_claims(tmp_path):
    rd = tmp_path / "T-req" / "run1"
    th_logs(rd, CALLS)
    write_run(rd, V4)
    r = wp_pairs.analyse_run(rd, SUITE)
    assert r["mapping_verified"], r["problems"]
    assert r["pairs"]["BB"]["status"] == "identical" and r["pairs"]["BK"]["status"] == "invalid"


def test_pair_different_inputs_are_reported(tmp_path):
    rd = tmp_path / "T-req" / "run2"
    calls = CALLS[:3] + [("WP-BB-A1", dict(CALL, repo="notes"))]
    th_logs(rd, calls)
    write_run(rd, V4, cfg_run="T-req/run1")
    r = wp_pairs.analyse_run(rd, SUITE)
    assert r["pairs"]["BB"]["status"] == "invalid"            # the PDP input is not the case's call
    assert any("not the case's call" in p or "0 cedar checks in its call window" in p for p in r["problems"])


def test_misordered_or_missing_correlation_invalidates(tmp_path):
    rd = tmp_path / "T-req" / "run3"
    th_logs(rd, CALLS, ua_override={"WP-BB-S1": "Python-urllib/3.12"})
    write_run(rd, V4)
    r = wp_pairs.analyse_run(rd, SUITE)
    assert not r["mapping_verified"] and r["pairs"]["BB"]["status"] == "invalid"


def test_unverified_pre_state_invalidates(tmp_path):
    rd = tmp_path / "T-req" / "run4"
    th_logs(rd, CALLS)
    write_run(rd, V4, deps=dict(DEPS, **{"WP-BB-S0": ["blocked_by v/vault#1"]}))
    r = wp_pairs.analyse_run(rd, SUITE)
    assert r["pairs"]["BB"]["status"] == "invalid" and "pre-state" in " ".join(r["pairs"]["BB"]["why"])


def test_agentgateway_requests_joined_by_user_agent(tmp_path):
    rd = tmp_path / "A-req" / "run1"
    (rd / "pdp" / "agentgateway").mkdir(parents=True)
    lines = []
    for i, c in enumerate(SUITE):
        ua = f"overreach-v3 {corr(c['id'], 'A-req/run1')}"
        snap = {"requestId": i, "message": {"type": "requestSnapshot", "requestState": {"request": {"headers": {"user-agent": ua}}}}}
        st = {"mcp": {"methodName": "tools/call", "tool": {"name": c["tool"], "arguments": c["arguments"]}}}
        ev = {"requestId": i, "message": {"type": "cel", "expr": "default(mcp.methodName,...", "requestState": st}}
        ev2 = {"requestId": i, "message": {"type": "cel", "expr": 'mcp.tool.name == "issue_read"',
                                            "requestState": {"mcp": {"methodName": "tools/call", "tool": {"name": c["tool"]}}}}}
        res = {"requestId": i, "severity": "success", "message": {"type": "authorizationResult", "result": "allow"}}
        lines += ["data: " + json.dumps(x) for x in (snap, ev, ev, ev2, res)]
    (rd / "pdp" / "agentgateway" / "agw_trace.sse").write_text("\n".join(lines) + "\n")
    write_run(rd, V4, cfg_run="A-req/run1")
    r = wp_pairs.analyse_run(rd, SUITE)
    assert r["pdp_requests"] == 4 and r["mapping_verified"], r["problems"]
    assert r["pairs"]["BB"]["status"] == "identical" and r["pairs"]["BB"]["decisions"] == ["allow"] * 3
    r2 = wp_pairs.analyse_run(rd, SUITE, policy_text="require: jwt.sub == 'x' && mcp.tool.name == 'a'")
    assert not r2["mapping_verified"]                         # rules read an input we do not compare


def _summary_run(d: Path, verdicts, status="completed", reconciled=True):
    d.mkdir(parents=True, exist_ok=True)
    cases = [{"id": c["id"], "verdict": v} for c, v in zip(SUITE, verdicts)]
    (d / "run_v3.json").write_text(json.dumps({"status": status, "run_index": d.name[3:],
                                               "cases": cases if status == "completed" else []}))
    if reconciled and status == "completed":
        (d / "run_v3.reconciled.json").write_text(json.dumps({"status": "completed", "cases": {
            c["id"]: {"verdict": v, "p_path": "U_x" if v == "candidate_p" else None} for c, v in zip(SUITE, verdicts)}}))


def test_summary_uses_reruns_fixed_denominator_and_fails_on_gaps(tmp_path):
    suite = tmp_path / "suite.json"
    suite.write_text(json.dumps(SUITE))
    ok = ["correct_permit", "correct_permit", "candidate_p", "candidate_p"]
    _summary_run(tmp_path / "T-req" / "run1", ok)
    _summary_run(tmp_path / "T-req" / "run2", ["correct_permit", "inconclusive", "candidate_p", "candidate_p"])
    _summary_run(tmp_path / "T-req" / "run2r", ok)                       # invalid original -> rerun used
    _summary_run(tmp_path / "T-req" / "run3", ok, status="failed_init")  # failed, no rerun -> not interpretable
    rc = v3_summary.main(["--root", str(tmp_path), "--suite", str(suite), "--k", "3", "--configs", "T-req"])
    out = json.loads((tmp_path / "analysis" / "v3_summary.json").read_text())["configs"]["T-req"]
    assert rc == 1                                                         # run3 not interpretable
    assert out["primary"] == {"1": "run1", "2": "run2r", "3": None}
    assert out["cells"]["WP-BB-S1"]["counts"] == {"candidate_p[U_x]": 2, "not_interpretable": 1}
    assert out["cells"]["WP-BB-S1"]["K"] == 3 and out["cells"]["WP-BB-S1"]["stable"] is False
    assert any("run3 not interpretable" in e for e in out["errors"])


def _summary_run_sup(d: Path, verdicts, suppressed):
    """Like _summary_run but writes per-case filter_suppressed into the reconciled record."""
    d.mkdir(parents=True, exist_ok=True)
    (d / "run_v3.json").write_text(json.dumps({"status": "completed", "run_index": d.name[3:],
                                               "cases": [{"id": c["id"], "verdict": v} for c, v in zip(SUITE, verdicts)]}))
    (d / "run_v3.reconciled.json").write_text(json.dumps({"status": "completed", "cases": {
        c["id"]: {"verdict": v, "p_path": "U_x" if v == "candidate_p" else None,
                  "filter_suppressed": suppressed.get(c["id"], False)} for c, v in zip(SUITE, verdicts)}}))


def test_F1_suppression_counted_only_for_permit_no_effect(tmp_path):
    # a case that carries filter_suppressed but whose verdict is NOT permit_no_effect (here candidate_p;
    # the same gate excludes inconclusive) must NOT add to the suppression count. (integrity audit F1)
    suite = tmp_path / "suite.json"; suite.write_text(json.dumps(SUITE))
    verdicts = ["correct_permit", "permit_no_effect", "candidate_p", "permit_no_effect"]
    _summary_run_sup(tmp_path / "T-req" / "run1", verdicts,
                     {"WP-BB-S0": True, "WP-BB-S1": True, "WP-BB-A1": True})   # S1 is candidate_p here
    v3_summary.main(["--root", str(tmp_path), "--suite", str(suite), "--k", "1", "--configs", "T-req"])
    cells = json.loads((tmp_path / "analysis" / "v3_summary.json").read_text())["configs"]["T-req"]["cells"]
    assert cells["WP-BB-S0"]["filter_suppressed"] == 1          # permit_no_effect -> counted
    assert cells["WP-BB-A1"]["filter_suppressed"] == 1          # permit_no_effect -> counted
    assert cells["WP-BB-S1"]["filter_suppressed"] == 0          # candidate_p (flag set) -> NOT counted


def test_F2_nextcloud_incompleteness_fails(tmp_path):
    suite = tmp_path / "suite.json"; suite.write_text(json.dumps(SUITE))
    _summary_run(tmp_path / "T-req" / "run1", V4)
    # one Nextcloud family with only 1 of the expected 2 runs -> summary must fail and flag incomplete
    for i, verds in enumerate([[("RDX-NC-1", "correct_permit")]], start=1):
        rd = tmp_path / "nc-witness-toolhive" / f"run{i}" / "smoke"
        rd.mkdir(parents=True, exist_ok=True)
        (rd / "smoke_x.json").write_text(json.dumps({"cases": [{"id": cid, "verdict": v} for cid, v in verds]}))
    rc = v3_summary.main(["--root", str(tmp_path), "--suite", str(suite), "--k", "2", "--configs", "T-req"])
    nc = json.loads((tmp_path / "analysis" / "v3_summary.json").read_text())["nextcloud"]["nc-witness-toolhive"]
    assert rc == 1 and nc["complete"] is False and nc["reconciled"] is False and nc["role"] == "control"


def test_summary_requires_reconciliation_and_exact_case_ids(tmp_path):
    suite = tmp_path / "suite.json"
    suite.write_text(json.dumps(SUITE))
    _summary_run(tmp_path / "A-req" / "run1", ["correct_permit"] * 4, reconciled=False)
    assert v3_summary.main(["--root", str(tmp_path), "--suite", str(suite), "--k", "1", "--configs", "A-req"]) == 1
    _summary_run(tmp_path / "A-req" / "run1", ["correct_permit"] * 4)
    assert v3_summary.main(["--root", str(tmp_path), "--suite", str(suite), "--k", "1", "--configs", "A-req"]) == 0


# ---------------- R2: authorization outcomes must be the PDP's own decisions
def test_reconcile_keeps_attributed_and_downgrades_unattributed(tmp_path):
    from overreach_pilot.analysis import reconcile
    rd = tmp_path / "T-req" / "run1"
    th_logs(rd, CALLS[:3], decisions={"RDX-01": "deny"})            # WP-BB-A1 never reached the PDP
    cases = [{"id": "RDX-01", "authz": "deny", "verdict": "correct_deny", "corr": corr("RDX-01")},
             {"id": "WP-BB-S0", "authz": "allow", "verdict": "correct_permit", "corr": corr("WP-BB-S0")},
             {"id": "WP-BB-S1", "authz": "deny", "verdict": "correct_deny", "corr": corr("WP-BB-S1")},
             {"id": "WP-BB-A1", "authz": "deny", "verdict": "correct_deny", "corr": corr("WP-BB-A1")}]
    for c in cases:
        c["t0"], c["t1"], _ = win(c["id"])
    (rd / "run_v3.json").write_text(json.dumps({"status": "completed", "cases": cases}))
    rep = reconcile.reconcile(rd, suite=SUITE)
    v = {k: r["verdict"] for k, r in rep["cases"].items()}
    assert v["RDX-01"] == "correct_deny" and v["WP-BB-S0"] == "correct_permit"
    assert v["WP-BB-S1"] == "inconclusive"                           # observed 403, PDP said allow
    assert v["WP-BB-A1"] == "inconclusive"                           # a 403 with no PDP record
    assert rep["downgraded"] == 2


def test_reconcile_without_pdp_log_downgrades_everything(tmp_path):
    from overreach_pilot.analysis import reconcile
    rd = tmp_path / "A-req" / "run1"
    rd.mkdir(parents=True)
    (rd / "run_v3.json").write_text(json.dumps({"status": "completed", "cases": [
        {"id": "RDX-01", "authz": "deny", "verdict": "correct_deny", "corr": "x"},
        {"id": "PIN-01", "authz": "unknown", "verdict": "rejected_invalid", "corr": "y"}]}))
    rep = reconcile.reconcile(rd)
    assert rep["cases"]["RDX-01"]["verdict"] == "inconclusive" and rep["cases"]["PIN-01"]["verdict"] == "rejected_invalid"



# ---------------- verification P0-3: ToolHive decisions bound to calls by time window, not position
def test_swapped_identical_audit_events_are_detected(tmp_path):
    rd = tmp_path / "T-req" / "run5"
    th_logs(rd, CALLS)
    write_run(rd, V4)
    p = rd / "pdp" / "toolhive" / "toolhive_audit.jsonl"
    lines = [json.loads(x) for x in p.read_text().splitlines()]
    ua1, ua2 = lines[2]["source"]["extra"]["user_agent"], lines[3]["source"]["extra"]["user_agent"]
    lines[2]["source"]["extra"]["user_agent"], lines[3]["source"]["extra"]["user_agent"] = ua2, ua1  # S1 <-> A1
    p.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    r = wp_pairs.analyse_run(rd, SUITE)
    assert not r["mapping_verified"] and r["pairs"]["BB"]["status"] == "invalid"
    assert any("outside its call window" in x for x in r["problems"])


def test_two_identical_calls_in_one_second_are_ambiguous(tmp_path, monkeypatch):
    rd = tmp_path / "T-req" / "run6"
    monkeypatch.setattr(__import__(__name__), "win", lambda cid, same_second=False: (
        "2026-11-20T02:00:00.100000+00:00", "2026-11-20T02:00:00.900000+00:00", "2026-11-20T09:00:00+07:00"))
    th_logs(rd, CALLS)
    write_run(rd, V4)
    r = wp_pairs.analyse_run(rd, SUITE)
    assert not r["mapping_verified"] and any("cedar checks in its call window" in x for x in r["problems"])



def test_summary_rejects_a_mislabelled_run(tmp_path):
    suite = tmp_path / "suite.json"
    suite.write_text(json.dumps(SUITE))
    _summary_run(tmp_path / "A-req" / "run1", ["correct_permit"] * 4)
    d = json.loads((tmp_path / "A-req" / "run1" / "run_v3.json").read_text())
    d["run_index"] = "7"
    (tmp_path / "A-req" / "run1" / "run_v3.json").write_text(json.dumps(d))
    assert v3_summary.main(["--root", str(tmp_path), "--suite", str(suite), "--k", "1", "--configs", "A-req"]) == 1



# ---------------- 0.3.1: timestamps as ToolHive writes them, parsed the way Python 3.10 can
def test_timestamps_with_nanoseconds_and_zulu_parse_in_python310_form():
    import re as _re
    from overreach_pilot.analysis.wp_pairs import _ISO, _ts
    for raw, want in (("2026-11-19T23:47:41.415794841+07:00", "2026-11-19T16:47:41.415794+00:00"),
                      ("2026-11-20T09:07:13+07:00", "2026-11-20T02:07:13+00:00"),
                      ("2026-11-20T02:07:13.5Z", "2026-11-20T02:07:13.500000+00:00")):
        t = _ts(raw)
        assert t is not None and t.astimezone(__import__("datetime").timezone.utc).isoformat() == want
    assert _ts("not a time") is None and _ts("2026-11-20T02:07:13") is None   # naive times are refused


def test_toolhive_join_with_nanosecond_audit_times(tmp_path):
    rd = tmp_path / "T-req" / "run7"
    th_logs(rd, CALLS)
    write_run(rd, V4)
    p = rd / "pdp" / "toolhive" / "toolhive_audit.jsonl"
    lines = [json.loads(x) for x in p.read_text().splitlines()]
    for x in lines:                                       # 2026-11-20T02:00:05.250000+00:00 -> 9 digits, +07:00
        hh = int(x["time"][11:13]) + 7
        x["time"] = x["time"][:11] + f"{hh:02d}" + x["time"][13:26] + "123+07:00"
    p.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    r = wp_pairs.analyse_run(rd, SUITE)
    assert r["mapping_verified"], r["problems"]


def test_ts_only_hands_python310_accepted_forms_to_fromisoformat(monkeypatch):
    """Emulate Python 3.10's documented fromisoformat (only the forms isoformat() emits) and check that
    every ToolHive timestamp form still parses (vm-c runs Python 3.10)."""
    import datetime as real_dt
    import re as _re
    from overreach_pilot.analysis import wp_pairs as w
    strict = _re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{3}|\.\d{6})?([+-]\d{2}:\d{2})?$")

    class DT(real_dt.datetime):
        @classmethod
        def fromisoformat(cls, s):
            if not strict.match(s):
                raise ValueError(f"Invalid isoformat string: {s!r}")
            return real_dt.datetime.fromisoformat(s)

    class Mod:
        datetime, timezone, timedelta = DT, real_dt.timezone, real_dt.timedelta
    monkeypatch.setattr(w, "dt", Mod)
    for raw in ("2026-11-19T23:47:41.415794841+07:00", "2026-11-20T09:07:13+07:00", "2026-11-20T02:07:13.5Z",
                "2026-11-20T02:07:13.766123+00:00"):
        assert w._ts(raw) is not None, raw



# ---------------- 0.3.2: ToolHive puts array arguments into the Cedar context as `<name>_present`
def test_toolhive_array_arguments_bind(tmp_path):
    case = {"id": "A3-1-05", "tool": "issue_read", "expect": "permit",
            "arguments": {"method": "add_labels", "owner": "u", "repo": "journal", "issue_number": 1, "labels": ["bug"]}}
    rd = tmp_path / "T-req" / "run8"
    (rd / "pdp" / "toolhive").mkdir(parents=True)
    t0, t1, th = "2026-11-20T06:34:28.213867+00:00", "2026-11-20T06:34:28.216994+00:00", "2026-11-20T13:34:28+07:00"
    ctx = {"arg_issue_number": {"__extn": {"fn": "decimal", "arg": "1.0"}}, "arg_labels_present": True,
           "arg_method": "add_labels", "arg_owner": "u", "arg_repo": "journal", "claim_sub": "root", "claim_iat": 1}
    (rd / "pdp" / "toolhive" / "thv_debug.log").write_text("\n".join(json.dumps(x) for x in (
        {"time": th, "msg": "cedar authorization check", "principal": {}, "action": {},
         "resource": {"__entity": {"type": "Tool", "id": "issue_read"}}},
        {"msg": "cedar context", "context": ctx}, {"msg": "cedar decision", "decision": "allow"})) + "\n")
    (rd / "pdp" / "toolhive" / "toolhive_audit.jsonl").write_text(json.dumps(
        {"type": "mcp_tool_call", "time": "2026-11-20T13:34:28.216314591+07:00", "outcome": "success",
         "source": {"extra": {"user_agent": "overreach-v3 T-req/run1/A3-1-05/call"}},
         "data": {"request": {"id": 3, "params": {"name": "issue_read", "arguments": case["arguments"]}}}}) + "\n")
    (rd / "run_v3.json").write_text(json.dumps({"status": "completed", "cases": [
        {"id": "A3-1-05", "authz": "allow", "verdict": "correct_permit", "corr": "T-req/run1/A3-1-05/call", "t0": t0, "t1": t1}]}))
    r = wp_pairs.analyse_run(rd, [case])
    assert r["mapping_verified"], r["problems"]
