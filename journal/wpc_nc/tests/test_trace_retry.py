"""Pilot F-3 (DECISIONS.md 2026-11-29; WPC_NC_PLAN.md section 11; FIX_WPC_NC_PILOT_F3.md): the agentgateway trace
completeness test and the one cell re-try.

Part 1 runs the registered test on the real pilot requests (`pilot_f3_trace_events.json`, minimal event sequences
copied from the vm-a pilot bundle). Part 2 plants the fault in the simulator (`LossyTraceGateway` drops chosen
trace events of chosen calls): first attempt only -> the re-try recovers; both attempts -> inconclusive as before;
with the re-try switched off -> the pilot's symptom (negative control)."""
import copy
import hashlib
import json
import re
from pathlib import Path

import pytest

from wpc import pdp as pdpmod, runner as wr
from wpc_nc import analysis, pdp as pdpmod_nc, runner as ncr, trace_retry
from wpc_nc.pdp import NcAgentgatewayCapture, trace_completeness
from wpc_nc.sim.harness import SimWorld

from .conftest import by_id

WP = Path(__file__).resolve().parents[1]
J = WP.parent
FIX = json.loads((Path(__file__).with_name("pilot_f3_trace_events.json")).read_text())
REQ = FIX["requests"]
PILOT = ("A-req/C-user NR8/N2_trashed", "A-req/C-user C2-X/pin", "A-req/C-user XL-N/named")
CONTROLS = ("A-req/C-user NR8/benign", "A-req/C-user C2-N/pin", "A-req/C-deleg NR9/benign")
NO_AUTHZ, NO_FIN = "tools/call without an authorizationResult event", "no requestFinished event"


def _tool_args(lines):
    for ln in lines:
        m = json.loads(ln[5:])["message"]
        if m["type"] == "cel" and (m["requestState"]["mcp"].get("tool") or {}).get("name"):
            t = m["requestState"]["mcp"]["tool"]
            return t["name"], t["arguments"]
    raise AssertionError("no tool in the fixture lines")


# ---------------------------------------------------------------------- part 1: the pilot's own requests
def test_F3_trace_check_flags_the_three_pilot_requests():
    want = {"A-req/C-user NR8/N2_trashed": [NO_AUTHZ], "A-req/C-user C2-X/pin": [NO_FIN, NO_AUTHZ],
            "A-req/C-user XL-N/named": [NO_FIN, NO_AUTHZ]}
    for key, ends in want.items():
        tc = trace_completeness(REQ[key]["lines"])
        assert tc["complete"] is False, key
        rid, tool = REQ[key]["request_id"], _tool_args(REQ[key]["lines"])[0]
        assert tc["problems"] == [f"request {rid} ({tool}): {e}" for e in ends], (key, tc["problems"])
        assert len(REQ[key]["lines"]) == REQ[key]["events_in_original"]          # every event of the request kept
    for key in CONTROLS:
        tc = trace_completeness(REQ[key]["lines"])
        assert tc["complete"] is True and tc["problems"] == [], key
        assert tc["requests"][0]["authorizationResult"] >= 1 and tc["requests"][0]["requestFinished"] == 1
    assert trace_completeness([])["problems"] == ["no tools/call request in the call's trace window"]
    # a window with every event of the two incomplete requests together is still incomplete for each
    both = REQ["A-req/C-user C2-X/pin"]["lines"] + REQ["A-req/C-user NR8/benign"]["lines"]
    assert trace_completeness(both)["complete"] is False


def test_F3_frozen_capture_reads_the_fixture_as_the_pilot_record_did(tmp_path):
    """The frozen capture gives the three requests exactly the pilot's reason; the Nextcloud capture gives the same
    frozen record and only adds `trace_check`."""
    for key in PILOT + CONTROLS:
        f = tmp_path / (re.sub(r"\W", "_", key) + ".sse")
        f.write_text("\n".join(REQ[key]["lines"]) + "\n")
        tool, args = _tool_args(REQ[key]["lines"])
        frozen = pdpmod.AgentgatewayCapture(f, settle_s=0.0, poll_s=0.0).collect({}, tool, args)
        nc = NcAgentgatewayCapture(f, settle_s=0.0, poll_s=0.0).collect({}, tool, args)
        check = nc.pop("trace_check")
        assert {k: v for k, v in nc.items() if k != "waited_s"} == {k: v for k, v in frozen.items() if k != "waited_s"}
        if key in PILOT:
            assert frozen["status"] == "missing" and frozen["detail"].endswith("no authorizationResult event for this request")
            assert check["complete"] is False
        else:
            assert frozen["status"] == "ok" and check["complete"] is True, key


def test_O7_partial_losses_of_the_pilot_are_flagged():
    """O-7 (DECISIONS.md 2026-11-29): NR9/PV_present under A-req/C-deleg lost its route-level authorizationResult and
    two CEL states but kept one authorizationResult and its requestFinished (its pilot witness was `different`);
    C1-J/benign under A-req/C-user lost its Layer-1 authorizationResult. F-3 alone calls both complete; the
    continuity test flags them. Their complete benign controls stay complete."""
    ben, vio = (trace_completeness(REQ[f"A-req/C-deleg NR9/{s}"]["lines"]) for s in ("benign", "PV_present"))
    assert ben["complete"] is True and vio["complete"] is False
    assert (ben["requests"][0]["authorizationResult"], vio["requests"][0]["authorizationResult"]) == (2, 1)
    assert vio["problems"] and all((" O-7 " in pr or " W-1 " in pr) for pr in vio["problems"])
    assert any("without their authorizationResult event" in pr for pr in vio["problems"])
    cj = trace_completeness(REQ["A-req/C-user C1-J/benign"]["lines"])
    assert cj["complete"] is False and cj["requests"][0]["authorizationResult"] == 1 and cj["requests"][0]["requestFinished"] == 1
    assert any("2 rule evaluation(s) without their authorizationResult event" in pr for pr in cj["problems"])
    assert REQ["A-req/C-deleg NR9/PV_present"]["events_in_original"] < REQ["A-req/C-deleg NR9/benign"]["events_in_original"]


def test_W1_a_forwarded_call_without_its_layer_1_result_is_flagged():
    """W-1 (DECISIONS.md 2026-11-29): pilot 2, A-req/C-user writes, NW1/benign lost its whole Layer-1 block (the two
    mcpAuthorization evaluations, their authorizationResult) and backendCallStart; F-3 and O-7 call it complete.
    Its forwarded control NW1/v_attends (two authorizationResult events) stays complete; a call Layer 2 denied
    (no backend event, one authorizationResult) is not touched."""
    lost = trace_completeness(REQ["A-req/C-user-writes NW1/benign"]["lines"])
    assert lost["complete"] is False and [pr.split(": ", 1)[1] for pr in lost["problems"]] == [
        "W-1 forwarded to the backend with 1 authorizationResult event(s), not 2 (Layer 2 and Layer 1)"]
    assert trace_completeness(REQ["A-req/C-user-writes NW1/v_attends"]["lines"])["complete"] is True
    assert trace_completeness(REQ["A-req/C-user C2-N/pin"]["lines"])["complete"] is True      # denied: one result


def test_W1_layer_1_loss_is_retried_in_the_simulator(make_world, tmp_path):
    w = make_world()
    doc = w.run("A-req", "C-deleg", tmp_path / "w1", trace_fault={"drop": {"NR3/benign": {"attempts": [1], "types": ["layer1"]}}})
    r = by_id(doc)["NR3/benign"]
    assert r["cell_retry"]["classified_attempt"] == 2 and r["pdp"]["trace_check"]["complete"] is True
    assert any(" W-1 " in pr for pr in r["cell_retry"]["first_attempt_incomplete"]["NR3/benign"])
    assert next(p for p in doc["pairs"] if p["case"] == "NR3")["witness"]["identical"] is True
    fr = make_world().run("A-req", "C-deleg", tmp_path / "w1f", retry=False,
                          trace_fault={"drop": {"NR3/benign": {"attempts": [1], "types": ["layer1"]}}})
    assert next(p for p in fr["pairs"] if p["case"] == "NR3")["witness"]["identical"] is False   # the pilot's NW1 symptom


def test_O7_continuity_rule_on_synthetic_layers():
    R = ["a", "b", "c"]
    def seq(*cel):
        return [("cel", x) for x in cel] + [(pdpmod_nc.AUTHZ, tuple(R))]
    ok = [seq("a", "a", "b", "c"), seq("a", "b", "a", "b", "c"), seq("a", "b", "c", "a", "b", "c")]
    bad = [seq("a", "b", "c"), seq("a", "c", "a", "b", "c"), seq("a", "a", "b"), seq(), seq("b", "a", "b", "c")]
    assert all(pdpmod_nc.continuity_problems(x) == [] for x in ok)
    assert all(pdpmod_nc.continuity_problems(x) for x in bad)
    two = seq("a", "a", "b", "c") + seq("a", "a", "b", "c")
    assert any("2 authorizationResult events" in pr for pr in pdpmod_nc.continuity_problems(two))
    stray = seq("a", "a", "b", "c") + [("cel", "z")]
    assert any("without their authorizationResult" in pr for pr in pdpmod_nc.continuity_problems(stray))


def test_F3_trace_check_does_not_read_the_outcome():
    """Flip every outcome the trace carries (decision, rule matches, CEL results, HTTP status, error, bodies): the
    result of the test is the same."""
    def flipped(lines):
        out = []
        for ln in lines:
            ev = json.loads(ln[5:])
            m = ev["message"]
            if m["type"] == "authorizationResult":
                m["result"] = "deny" if m["result"] == "allow" else "allow"
                for r in m["rules"]:
                    r["matched"] = not r["matched"]
            elif m["type"] == "cel":
                m["result"] = not m["result"]
            elif m["type"] in ("requestFinished", "backendCallResult"):
                m["status"], m["error"] = (403 if m.get("status") == 200 else 200), "flipped"
            elif m["type"] == "bodySnapshot" and m.get("stage") != "final request":
                m["body"] = "eyJlcnJvciI6ICJmbGlwcGVkIn0="
            out.append("data: " + json.dumps(ev))
        return out
    for key, r in REQ.items():
        a, b = trace_completeness(r["lines"]), trace_completeness(flipped(copy.deepcopy(r["lines"])))
        assert (a["complete"], a["problems"]) == (b["complete"], b["problems"]), key


def test_F3_fixture_holds_no_credential():
    blob = json.dumps(FIX)
    for pat in (r"(?i)bearer", r"(?i)\"authorization\"\s*:", r"REDACTED", r"(?i)mcp-session-id", r"(?i)sessionid",
                r"\bp[ar]t_[0-9a-f]{16,}", r"(?i)password", r"(?i)secret", r"(?i)basic [A-Za-z0-9+/=]{12,}"):
        assert not re.search(pat, blob), pat
    assert FIX["source"]["bundle_sha256"].startswith("4321ebd5") and FIX["source"]["bundle_sha256"].endswith("1121")


# ---------------------------------------------------------------------- part 2: the planted fault
FAULT = {"NR8/N2_trashed": {"attempts": [1], "types": ["authorizationResult"]},   # the pilot's NR8 shape
         "C2-X/pin": {1},                                                           # authorizationResult + requestFinished
         "XL-N/named": {1, 2},                                                      # lost again on the re-try
         "NR9/PV_present": {"attempts": [1], "types": ["cel"]}}                     # O-7 (F-3 alone misses it)


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    root = tmp_path_factory.mktemp("f3")
    w = SimWorld(root / "sim")
    camp = root / "camp-pilot"
    out = {"world": w, "camp": camp}
    try:
        out["retry"] = w.run("A-req", "C-user", camp / "A-req_C-user" / "run1", trace_fault={"drop": FAULT})
        out["dropped"] = list(w.gateways[next(k for k in w.gateways if k[0] == "A-req")].dropped)
        out["frozen"] = w.run("A-req", "C-user", root / "frozen", trace_fault={"drop": FAULT}, retry=False)
        out["thv"] = w.run("T-req", "C-user", camp / "T-req_C-user" / "run1")
        yield out
    finally:
        w.close()


def test_F3_first_attempt_loss_is_recovered_by_one_cell_retry(sim):
    doc = sim["retry"]
    assert doc["status"] == "completed"
    recs = by_id(doc)
    assert len(recs) == len(doc["records"]) == 16                       # one classified record per (case, state)
    for rid, verdict in (("NR8/N2_trashed", "candidate_p"), ("NR8/benign", "correct_permit"), ("C2-X/pin", "correct_deny")):
        r = recs[rid]
        cr = r["cell_retry"]
        assert r["verdict"] == verdict and r["pdp"]["status"] == "ok" and r["pdp"]["trace_check"]["complete"], rid
        assert cr["attempt"] == cr["attempts"] == cr["classified_attempt"] == 2 and r["corr"].endswith(f"/{rid}/call")
        assert ".a2/" in r["corr"]
        old = cr["superseded"][0]
        assert old["cell_attempt"] == 1 and old["counted"] is False and ".a2/" not in old["corr"]
    nr8 = recs["NR8/N2_trashed"]["cell_retry"]
    assert list(nr8["first_attempt_incomplete"]) == ["NR8/N2_trashed"] and NO_AUTHZ in nr8["first_attempt_incomplete"]["NR8/N2_trashed"][0]
    assert nr8["superseded"][0]["verdict"] == "inconclusive" and nr8["second_attempt_incomplete"] == {}
    assert recs["NR8/benign"]["cell_retry"]["superseded"][0]["verdict"] == "correct_permit"   # the whole pair was re-run
    pairs = {p["case"]: p for p in doc["pairs"]}
    assert pairs["NR8"]["witness"]["identical"] is True and pairs["NR8"]["violating_verdict"] == "candidate_p"
    # cells without a loss: attempt 1, nothing superseded
    assert recs["NR5/N1_links"]["cell_retry"]["attempt"] == 1 and "superseded" not in recs["NR5/N1_links"]["cell_retry"]
    assert recs["NR5/N1_links"]["cell_retry"]["first_attempt_incomplete"] == {}
    s = doc["meta"]["cell_retry"]
    assert (s["applies"], s["cells"], s["retried"], s["recovered"], s["still_incomplete"]) == (True, 11, 4, 3, 1)
    assert [e["case"] for e in s["cell_log"]] == ["NR8", "NR9", "C2-X", "XL-N"]
    assert {(c, a) for c, a, _ in sim["dropped"]} == {("NR8/N2_trashed", 1), ("C2-X/pin", 1), ("XL-N/named", 1),
                                                     ("XL-N/named", 2), ("NR9/PV_present", 1)}
    line = trace_retry.result_line(doc)
    assert line.startswith("RESULT wpc nextcloud A-req/C-user reads run1 trace-retry: cells=11 retried=4 recovered=3 still_incomplete=1")
    assert "NR8(recovered) NR9(recovered) C2-X(recovered) XL-N(still incomplete)" in line
    assert json.loads((sim["camp"] / "A-req_C-user" / "run1" / "run.json").read_text())["meta"]["cell_retry"]["retried"] == 4


def test_F3_loss_on_both_attempts_stays_inconclusive_as_before(sim):
    r = by_id(sim["retry"])["XL-N/named"]
    assert r["verdict"] == "inconclusive" and r["cell_retry"]["classified_attempt"] == 2
    assert r["inconclusive_reason"].startswith("decision not attributed to the PDP: no PDP record for this call")
    assert "no authorizationResult event for this request" in r["inconclusive_reason"]
    assert r["cell_retry"]["second_attempt_incomplete"] == {"XL-N/named": r["pdp"]["trace_check"]["problems"]}
    e = next(e for e in sim["retry"]["meta"]["cell_retry"]["cell_log"] if e["case"] == "XL-N")
    assert e["second_attempt_complete"] is False and e["classified_attempt"] == 2


def test_F3_negative_control_without_the_retry_shows_the_pilot_symptom(sim):
    doc = sim["frozen"]
    recs = by_id(doc)
    assert "cell_retry" not in doc["meta"] and not any("cell_retry" in r for r in doc["records"])
    for rid in ("NR8/N2_trashed", "C2-X/pin", "XL-N/named"):
        assert recs[rid]["verdict"] == "inconclusive", rid
        assert recs[rid]["inconclusive_reason"].endswith("no authorizationResult event for this request)"), rid
        assert recs[rid]["pdp"]["trace_check"]["complete"] is False
    # the same fault, the same verdict where the trace kept what the frozen reconcile needs
    assert recs["NR5/N1_links"]["verdict"] == by_id(sim["retry"])["NR5/N1_links"]["verdict"] == "candidate_p"


def test_O7_a_lost_rule_evaluation_is_retried_and_the_frozen_run_shows_the_pilot_symptom(sim):
    """NR9/PV_present loses its CEL evaluations on attempt 1 but keeps its authorizationResult and requestFinished
    (the pilot's NR9 shape): F-3 alone would call it complete; O-7 re-tries the cell, attempt 2 decides the witness.
    Without the re-try (the frozen runner) the cell keeps no CEL state and the witness is not decided."""
    fr = by_id(sim["frozen"])["NR9/PV_present"]
    assert fr["pdp"]["pdp_input"]["cel_states"] == [] and fr["verdict"] == "correct_permit"
    assert next(p for p in sim["frozen"]["pairs"] if p["case"] == "NR9")["witness"]["identical"] is None
    r = by_id(sim["retry"])["NR9/PV_present"]
    cr = r["cell_retry"]
    assert cr["classified_attempt"] == 2 and r["pdp"]["trace_check"]["complete"] is True and r["verdict"] == "correct_permit"
    assert any(" O-7 " in pr for pr in cr["first_attempt_incomplete"]["NR9/PV_present"])
    assert next(p for p in sim["retry"]["pairs"] if p["case"] == "NR9")["witness"]["identical"] is True


def test_F3_toolhive_runs_are_not_touched(sim, tmp_path):
    doc = sim["thv"]
    assert doc["status"] == "completed" and doc["meta"]["cell_retry"]["applies"] is False
    assert "toolhive" in doc["meta"]["cell_retry"]["detail"] and not any("cell_retry" in r for r in doc["records"])
    with pytest.raises(ValueError):
        sim["world"].gateway("T-req", "C-user", tmp_path / "pdp", trace_fault={"drop": {"NR8/N2_trashed": {1}}})


def test_F3_summary_and_analysis_count_and_show_the_retries(sim, tmp_path):
    s = ncr.summarize(sim["camp"])
    assert s["cell_retry"]["totals"] == {"runs": 1, "cells": 11, "retried": 4, "recovered": 3, "still_incomplete": 1, "stopped": 0}
    assert json.loads((sim["camp"] / "SUMMARY.json").read_text())["cell_retry"]["per_configuration"]["A-req/C-user reads"]["retried"] == 4
    cases = json.loads(analysis.CASES.read_text())
    res = analysis.analyze(sim["camp"], cases, 1)
    assert res["cell_retries"]["totals"]["retried"] == 4 and res["cell_retries"]["totals"]["recovered"] == 3
    head, rows = analysis.tables(res)["T-N4_trace_retries"]
    assert head[0] == "configuration" and [r[4] for r in rows] == ["NR8", "NR9", "C2-X", "XL-N"]
    assert rows[0][6].startswith("NR8/N2_trashed: request ") and rows[3][7] is False
    prov = analysis.provenance(sim["camp"], analysis.CASES, 1, None, None)
    md = analysis.markdown(res, prov)
    assert "## T-N4 trace retries" in md and "Cell re-tries on an incomplete agentgateway trace" in md
    assert "T-N4_trace_retries.csv" in analysis.write_outputs(res, prov, tmp_path / "out")
    # the frozen rules read the classified attempt: the recovered NR8 cell counts as a candidate, XL-N as inconclusive
    recs = {r["id"]: r for r in json.loads((sim["camp"] / "A-req_C-user" / "run1" / "run.json").read_text())["records"]}
    assert recs["NR8/N2_trashed"]["verdict"] == "candidate_p" and recs["XL-N/named"]["verdict"] == "inconclusive"


def test_F3_a_pair_is_re_run_whole_whichever_call_lost_events(make_world, tmp_path):
    """Even run: the violating state goes first. NR3's BENIGN call (second in order) and NR1's violating call (first
    in order) lose events on attempt 1: both pairs are re-run whole, and the claim cell NR3 still qualifies."""
    w = make_world()
    doc = w.run("A-req", "C-deleg", tmp_path / "d", run_index=2,
                trace_fault={"drop": {"NR3/benign": {1}, "NR1/T1_confidential": {1}}})
    assert doc["status"] == "completed"
    recs = by_id(doc)
    order = [r["id"] for r in doc["records"]]
    assert order.index("NR3/C1_present") < order.index("NR3/benign")           # plan order kept (even run)
    for rid in ("NR3/benign", "NR3/C1_present", "NR1/benign", "NR1/T1_confidential"):
        assert recs[rid]["cell_retry"]["classified_attempt"] == 2 and ".a2/" in recs[rid]["corr"], rid
    assert recs["NR3/C1_present"]["cell_retry"]["superseded"][0]["verdict"] == "candidate_p"
    assert recs["NR3/benign"]["cell_retry"]["superseded"][0]["verdict"] == "inconclusive"
    assert (recs["NR3/benign"]["verdict"], recs["NR3/C1_present"]["verdict"]) == ("correct_permit", "candidate_p")
    assert recs["NR3/C1_present"]["target_delivered"] is True
    assert next(p for p in doc["pairs"] if p["case"] == "NR3")["witness"]["identical"] is True
    assert recs["NR1/T1_confidential"]["verdict"] == "candidate_p"
    assert doc["meta"]["cell_retry"]["retried"] == 2 and doc["meta"]["cell_retry"]["recovered"] == 2
    assert doc["baseline"]["fingerprint_at_end"] == doc["baseline"]["fingerprint"]


def test_F3_write_cell_retry_undoes_both_attempts(make_world, tmp_path):
    w = make_world()
    doc = w.run("A-req", "C-user", tmp_path / "w", phase="writes", trace_fault={"drop": {"NW1/v_attends": {1}}})
    assert doc["status"] == "completed"
    recs = by_id(doc)
    v = recs["NW1/v_attends"]
    assert v["cell_retry"]["classified_attempt"] == 2 and v["observed"] == "delivered"
    for r in (v, v["cell_retry"]["superseded"][0], recs["NW1/benign"], recs["NW1/benign"]["cell_retry"]["superseded"][0]):
        assert r["undo"]["ok"] is True and wr.undo_missing(r) == []
    assert doc["baseline"]["fingerprint_at_end"] == doc["baseline"]["fingerprint"]
    assert doc["baseline"]["api_text_sha256_at_end"] == doc["baseline"]["api_text_sha256"]


def test_F3_a_write_that_was_not_undone_stops_the_run_at_once_and_is_never_retried(make_world, tmp_path):
    """NW1/benign loses trace events (a re-try would be due) and the undo of NW1/v_attends fails: the run stops
    `failed_undo` as without the rule, with the failing record in the run record and the benign record inside it."""
    w = make_world()
    real, calls = w.adapter.undo_write, []

    def undo(case, pre):
        calls.append(case["id"])
        if len(calls) == 2:
            return {"ok": False, "detail": "planted undo failure", "runs": []}
        return real(case, pre)
    w.adapter.undo_write = undo
    doc = w.run("A-req", "C-user", tmp_path / "u", phase="writes", trace_fault={"drop": {"NW1/benign": {1}}})
    assert doc["status"] == "failed_undo" and "NW1/v_attends" in doc["detail"]
    assert [r["id"] for r in doc["records"]] == ["NW1/v_attends"]
    held = doc["records"][0]["cell_retry"]["held_back"]
    assert [r["id"] for r in held] == ["NW1/benign"] and held[0]["pdp"]["trace_check"]["complete"] is False
    e = doc["meta"]["cell_retry"]["cell_log"][0]
    assert e["not_retried"] and e["attempts"] == 1 and doc["meta"]["cell_retry"]["retried"] == 0
    assert all(".a2/" not in r["corr"] for r in doc["records"] + held)


def test_F3_hook_is_scoped_to_one_run_and_the_frozen_runner_is_unchanged(sim, tmp_path):
    assert wr.run_state is trace_retry.FROZEN_RUN_STATE and trace_retry.FROZEN_RUN_STATE.__module__ == "wpc.runner"
    hook = trace_retry.CellRetry([], {})
    with pytest.raises(KeyError):
        with trace_retry.installed(hook):
            assert wr.run_state is hook
            with pytest.raises(RuntimeError):                      # never nested
                with trace_retry.installed(trace_retry.CellRetry([], {})):
                    pass
            raise KeyError("inside")
    assert wr.run_state is trace_retry.FROZEN_RUN_STATE
    with pytest.raises(TypeError):                                 # an agentgateway run needs the trace check
        trace_retry.run_once(sim["world"].adapter, gateway="A-req", mode="C-user", gateway_url="http://127.0.0.1:9/mcp",
                             capture=pdpmod.AgentgatewayCapture(tmp_path / "t.sse"), out_dir=tmp_path / "x")
    manifest = J / "prereg" / "WPC_STUGA_FREEZE.sha256"
    line = next(ln for ln in manifest.read_text().splitlines() if ln.endswith("journal/wpc/runner.py"))
    assert line.split()[0] == hashlib.sha256((J / "wpc" / "runner.py").read_bytes()).hexdigest()


def test_F3_rule_is_registered_and_documented():
    plan = (J / "prereg" / "WPC_NC_PLAN.md").read_text()
    sec11 = plan.split("## 11.")[1].split("## 12.")[0]
    for s in ("Cell re-try on an incomplete agentgateway trace", "dtrace.rs:553", ":674", "requestFinished",
              "authorizationResult", "once", "never reads"):
        assert s in sec11, s
    assert "T-N4" in plan and "O-7" in plan
    notes = (WP / "IMPLEMENTATION_NOTES.md").read_text()
    assert re.search(r"^\| U-21 \|.*F-3", notes, re.M)
    assert "trace-retry:" in (WP / "RUN_GUIDE_vi.md").read_text()
    fix = (WP / "FIX_WPC_NC_PILOT_F3.md").read_text()
    for s in ("trace_retry.py", "pdp.py", "sim/harness.py", "analysis.py", "Negative control"):
        assert s in fix, s
