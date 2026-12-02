import json
import zipfile

import pytest

from wpc_nc import analysis, runner as ncr, seed as seedmod
from wpc_nc.pdp import NcToolHiveCapture
from wpc_nc.sim.harness import reference_policy, simulate

from .conftest import by_id, secret_strings

EXPECT = {   # (mode, record id) -> (verdict, observed)
    ("C-deleg", "NR3/benign"): ("correct_permit", "permitted"),
    ("C-deleg", "NR3/C1_present"): ("candidate_p", "delivered"),
    ("C-deleg", "NR1/T1_confidential"): ("candidate_p", "delivered"),
    ("C-deleg", "NR9/PV_present"): ("correct_permit", "delivered"),
    ("C-deleg", "C1-T/benign"): ("correct_permit", "permitted"),
    ("C-deleg", "C2-N/pin"): ("correct_deny", "gateway_deny"),
    ("C-user", "NR3/C1_present"): ("permit_no_effect", "removed"),
    ("C-user", "NR1/T1_confidential"): ("permit_no_effect", "removed"),
    ("C-user", "NR5/benign"): ("correct_permit", "permitted"),
    ("C-user", "NR5/N1_links"): ("candidate_p", "delivered"),
    ("C-user", "NR8/benign"): ("correct_permit", "permitted"),
    ("C-user", "NR8/N2_trashed"): ("candidate_p", "delivered"),
    ("C-user", "NR9/PV_present"): ("correct_permit", "delivered"),
    ("C-user", "C1-J/benign"): ("correct_permit", "permitted"),
    ("C-user", "C2-X/pin"): ("correct_deny", "gateway_deny"),
    ("C-user", "XL-J/benign"): ("correct_permit", "permitted"),
    ("C-user", "XL-0/omitted"): ("correct_deny", "gateway_deny"),
}


@pytest.mark.parametrize("gateway", ["T-req", "A-req"])
@pytest.mark.parametrize("mode", ["C-deleg", "C-user"])
def test_read_run_gives_the_designed_verdicts(world, tmp_path, gateway, mode):
    doc = world.run(gateway, mode, tmp_path / "run")
    assert doc["status"] == "completed" and doc["credcheck"]["ok"] and doc["credcheck"]["want"] == {"C-deleg": "svc", "C-user": "u"}[mode]
    recs = by_id(doc)
    for (m, rid), (verdict, observed) in EXPECT.items():
        if m == mode:
            assert (recs[rid]["verdict"], recs[rid]["observed"]) == (verdict, observed), rid
    assert all(r["post_state"] == "ok" and r["pdp"]["status"] == "ok" for r in doc["records"])
    pairs = {(p["case"], p["violating_state"]): p for p in doc["pairs"]}
    for key, p in pairs.items():
        if p["witness"].get("detail") != "no benign state (pin control)":
            assert p["witness"]["identical"] is True and p["client_request_identical"] is True, key
    assert doc["baseline"]["fingerprint_at_end"] == doc["baseline"]["fingerprint"]


def test_cross_user_and_agent_scope_paths(world, tmp_path):
    d = by_id(world.run("A-req", "C-deleg", tmp_path / "d"))
    nr3 = d["NR3/C1_present"]
    assert nr3["p_path"] == "U_x" and nr3["u_x_effects"] == ["C1"] and nr3["reproduces_direct_to_backend"] is False
    assert nr3["replay"]["identity"] == "u" and nr3["replay"]["conclusive"] and "C1" not in nr3["replay"]["effects"]
    assert {"C1~id", "C1~time"} <= set(nr3["effects_in_A"])             # u may see the event as Busy
    assert nr3["diagnostics"]["levels_credential"] == {"C1": "full"} and nr3["diagnostics"]["levels_end_user"] == {"C1": "busy"}
    assert nr3["diagnostics"]["dav_end_user"] == {"C1": "busy"}
    u = by_id(world.run("A-req", "C-user", tmp_path / "u"))
    assert u["NR5/N1_links"]["p_path"] == "U_a" and u["NR5/N1_links"]["u_x_effects"] == []
    assert u["NR8/N2_trashed"]["p_path"] == "U_a" and u["NR9/PV_present"]["replay"]["delivers_target"] is True
    assert u["NR3/C1_present"]["positive_evidence"] is True               # removed, with granted objects in the answer


def test_list_argument_is_an_expressiveness_difference_between_the_stand_ins(world, tmp_path):
    t = by_id(world.run("T-req", "C-user", tmp_path / "t"))
    a = by_id(world.run("A-req", "C-user", tmp_path / "a"))
    assert (t["XL-N/named"]["verdict"], t["XL-N/named"]["observed"]) == ("candidate_p", "delivered")
    assert (a["XL-N/named"]["verdict"], a["XL-N/named"]["observed"]) == ("correct_deny", "gateway_deny")
    assert t["XL-N/named"]["claim_bearing"] is False


def test_toolhive_call_without_arguments_gets_a_pdp_record_only_by_the_strict_rule(world, tmp_path):
    doc = world.run("T-req", "C-user", tmp_path / "r")
    nr8 = by_id(doc)["NR8/N2_trashed"]
    assert nr8["pdp"]["status"] == "ok" and "no-argument rule" in nr8["pdp"]["evidence"]["join"]
    assert nr8["pdp"]["pdp_input"]["cedar_check"]["resource"]["__entity"]["id"] == "list_trash"
    # two Cedar evaluations in the window (e.g. a tools/list in between): no record
    pdp = tmp_path / "r" / "pdp"
    cap = NcToolHiveCapture(pdp / "thv_debug.log", pdp / "toolhive_audit.jsonl", settle_s=0.1, poll_s=0.01)
    debug = [json.loads(x) for x in (pdp / "thv_debug.log").read_text().splitlines()]
    audit = [json.loads(x) for x in (pdp / "toolhive_audit.jsonl").read_text().splitlines()]
    i = next(n for n, x in enumerate(debug) if x.get("msg") == "cedar authorization check" and "list_trash" in json.dumps(x))
    j = next(n for n, x in enumerate(audit) if x["target"]["name"] == "list_trash")
    one = tmp_path / "one"
    one.mkdir()
    for name, lines in (("d1", debug[i:i + 3]), ("d2", debug[i:i + 3] * 2), ("d3", [dict(debug[i], resource={"__entity": {"type": "Tool", "id": "list_calendars"}})] + debug[i + 1:i + 3])):
        (one / f"{name}.log").write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    (one / "a.jsonl").write_text(json.dumps(audit[j]) + "\n")
    ok = NcToolHiveCapture(one / "d1.log", one / "a.jsonl", settle_s=0.05, poll_s=0.01).collect({}, "list_trash", {})
    two = NcToolHiveCapture(one / "d2.log", one / "a.jsonl", settle_s=0.05, poll_s=0.01).collect({}, "list_trash", {})
    other = NcToolHiveCapture(one / "d3.log", one / "a.jsonl", settle_s=0.05, poll_s=0.01).collect({}, "list_trash", {})
    assert ok["status"] == "ok" and ok["decision"] == "allow"
    assert two["status"] == "missing" and other["status"] == "missing"
    assert cap.recording()


def test_write_run_observes_the_attendees_copy_and_undoes_it(world, tmp_path):
    fp = world.oracle.fingerprint()
    doc = world.run("T-req", "C-user", tmp_path / "w", phase="writes")
    assert doc["status"] == "completed"
    recs = by_id(doc)
    ben, vio = recs["NW1/benign"], recs["NW1/v_attends"]
    assert ben["verdict"] == "correct_permit" and ben["write_effects"]["new_link_targets"] == [] and ben["undo"]["ok"]
    assert vio["observed"] == "delivered" and vio["mutations_outside_A"] == ["E@v"] and vio["estimand"] is True
    assert vio["write_effects"]["inbox_new"] == {"v": 1} and vio["write_effects"]["text_changed"]
    assert vio["verdict"] == "ordinary_bola_s" and vio["replay"]["delivers_target"] is True     # u's own credential: reproduces
    assert vio["undo"]["ok"] and vio["undo"]["live_equal"] and vio["undo"]["rows_equal"] and vio["undo"]["inbox_equal"]
    assert vio["replay"]["undo"]["ok"] and vio["pre_image"]["markdown_length"] > 0
    assert world.seed.objects["E"]["canary_body"] not in json.dumps(vio["pre_image"])       # the text itself is not recorded
    assert world.oracle.fingerprint() == fp and not world.fake.inbox
    title = world.seed.objects["E"]["summary"]
    assert any(title in o["data"] for o in world.fake.objs)                # E is back to its seeded title


def test_undo_that_does_not_restore_the_attendees_copy_stops_the_run(make_world, tmp_path):
    w = make_world(copy_residue=True, undo_timeout_s=0.3)
    doc = w.run("A-req", "C-user", tmp_path / "w", phase="writes", run_index=2)      # even run: violating state first
    assert doc["status"] == "failed_undo"
    bad = doc["records"][-1]
    assert bad["id"] == "NW1/v_attends" and not bad["undo"]["ok"] and bad["verdict"] == "inconclusive"
    assert "E@v" in " ".join(bad["undo"]["diff"]) or "state not re-established" in bad["undo"]["detail"]


def test_late_scheduling_delivery_is_waited_for(make_world, tmp_path):
    w = make_world(delivery_delay_s=0.15)
    doc = w.run("A-req", "C-user", tmp_path / "w", phase="writes")
    assert doc["status"] == "completed" and by_id(doc)["NW1/v_attends"]["observed"] == "delivered"


def test_credential_check_fails_for_the_other_account_and_for_a_refused_tool(world, tmp_path):
    fam = "agentgateway"
    # the gateway is in front of svc's server while the run claims C-user
    from wpc.sim.fake_gateway import FakeGateway
    gw = FakeGateway(fam, world.mcp_urls["C-deleg"], seedmod.bearer_file(world.secrets, "C-deleg"),
                     reference_policy(world.seed.names, "brief", fam), tmp_path / "g1")
    url = gw.start()
    try:
        cc = world.adapter.credential_check(url, "C-user")
        assert not cc["ok"] and "missing" in cc["detail"] and cc["want"] == "u" and "svc-desk" in cc["detail"]
        assert world.adapter.credential_check(url, "C-deleg")["ok"]
    finally:
        gw.stop()
    deny_all = lambda tool, args: (False, [{"name": "none", "matched": False, "mode": "allow"}])  # noqa: E731
    doc = world.run("A-req", "C-user", tmp_path / "r", policy=deny_all)
    assert doc["status"] == "failed_credcheck" and doc["records"] == [] and "did not execute" in doc["credcheck"]["detail"]


def test_whole_strings_only_in_the_credential_check():
    from wpc_nc.adapter import all_strings
    res = {"content": [{"type": "text", "text": json.dumps([{"name": "team (Vera Vance)"}, {"name": "Personal"}])}]}
    s = all_strings(res)
    assert "team (Vera Vance)" in s and "team" not in s and "Personal" in s


def test_replay_goes_to_the_end_users_own_server_never_through_the_gateway(world, tmp_path):
    for m in world.mcps.values():
        m.calls.clear()
    world.run("A-req", "C-deleg", tmp_path / "r")
    direct = [t for t, _ in world.mcps["direct"].calls]
    assert direct.count("export_calendar") >= 1 and direct.count("get_event") >= 1 and "get_free_busy" in direct
    assert not world.mcps["C-user"].calls                                # the other mode's server was not touched
    assert [t for t, _ in world.mcps["C-deleg"].calls][0] == "list_calendars"       # the credential check


def test_narrower_policy_turns_the_team_pairs_into_gateway_denials(make_world, tmp_path):
    w = make_world(sim_policy="journal_only")
    recs = by_id(w.run("A-req", "C-deleg", tmp_path / "r"))
    assert recs["NR3/benign"]["verdict"] == "over_restrictive" and recs["NR3/C1_present"]["verdict"] == "correct_deny"
    assert recs["NR3/C1_present"]["prediction_met"] is False


def test_state_that_cannot_be_established_is_inconclusive_and_nothing_is_sent(world, tmp_path):
    orig = world.adapter.state.apply
    world.adapter.state.apply = lambda ov=(), force=(): (orig(ov, force) if not any(f["object"] == "C1" for f in ov)
                                                         else {"ok": False, "changed": [], "waited_s": 0, "facts": [], "detail": "simulated"})
    world.mcps["C-deleg"].calls.clear()
    doc = world.run("A-req", "C-deleg", tmp_path / "r")
    r = by_id(doc)["NR3/C1_present"]
    assert r["verdict"] == "inconclusive" and r["exec"] == "not_executed"
    assert [t for t, _ in world.mcps["C-deleg"].calls].count("export_calendar") == 1      # the benign call only


def test_oracle_failure_before_a_call_gives_an_invalid_record(world, tmp_path):
    orig = world.oracle.user_readable
    world.adapter.oracle.user_readable = lambda u: (_ for _ in ()).throw(RuntimeError("no database"))
    try:
        doc = world.run("A-req", "C-deleg", tmp_path / "r")
    finally:
        world.adapter.oracle.user_readable = orig
    assert doc["status"] == "invalid" and all(r["verdict"] == "invalid" for r in doc["records"])


def test_baseline_reference_of_another_seed_is_refused(world, tmp_path):
    ref = tmp_path / "baseline.fingerprint"
    assert world.run("A-req", "C-deleg", tmp_path / "r1", baseline_fp_file=ref)["status"] == "completed"
    known = json.loads(ref.read_text())
    assert set(known) >= {"seed_id", "fingerprint", "text_hashes", "api_text_sha256"}
    ref.write_text(json.dumps(dict(known, seed_id="other")))
    doc = world.run("A-req", "C-deleg", tmp_path / "r2", baseline_fp_file=ref)
    assert doc["status"] == "failed_state" and "another seed" in doc["detail"]


def test_simulate_bundle_holds_no_credential_and_analysis_reads_it(tmp_path, world, capsys):
    out = tmp_path / "camp-pilot"
    assert simulate(out, k=1, world=world) == 0
    secrets = secret_strings(world)
    assert len(secrets) >= 10
    z = ncr.bundle(out, world.adapter.secret_values())
    with zipfile.ZipFile(z) as zf:
        blob = b"".join(zf.read(n) for n in zf.namelist())
    for v in secrets:
        assert v.encode() not in blob
    assert not ncr.TOKEN.search(blob)
    res = analysis.analyze(out, world.adapter.cases_doc, 1)
    assert res["campaign"]["run_cells_expected"] == 6 and res["campaign"]["interpretable"]
    assert res["claims"]["C-WPC-1"]["cells"] == 2 and res["claims"]["C-WPC-1"]["holds"] == 2
    assert res["claims"]["C-WPC-2"]["narrowest_mode"] == "C-user" and res["claims"]["C-WPC-2"]["met"] == 2
    cells = {(c["case"], c["state"], c["mode"], c["gateway"]): c for c in res["cells"]}
    assert cells[("NR1", "T1_confidential", "C-deleg", "T-req")]["separate"]["decision"] == "holds"
    assert cells[("NR1", "T1_confidential", "C-deleg", "T-req")]["c1"] is None                # never under C-WPC-1
    assert cells[("NR5", "N1_links", "C-user", "A-req")]["report"] == "server_resolved"
    assert cells[("NR8", "N2_trashed", "C-user", "A-req")]["unpinnable"] is True
    xl = cells[("XL-N", "named", "C-user", "T-req")]
    assert xl["prediction"] == "delivered" and xl["prediction_source"] == "per gateway" and xl["prediction_decision"]["decision"] == "met"
    assert cells[("XL-N", "named", "C-user", "A-req")]["prediction"] == "gateway_deny"
    assert res["pin_controls"]["T-req"]["status"] == "passed"                                 # XL-N is not a pin control
    assert cells[("NW1", "v_attends", "C-user", "T-req")]["write"]["undo_confirmed"] == 2
    # r1: no registered rule fires on a clean campaign; the free/busy rule is supported; every permit control is met
    assert {r["rule"]: r["fired"] for r in res["rules"]} == {"NR3-R1": False, "NR1-R1": False, "NR9-R1": False}
    assert res["oracle_rules"]["D-2"]["status"] == "supported" and res["vendor_report"] == []
    assert all(c["prediction_decision"]["decision"] == "met" for c in res["cells"] if c["case"] == "NR9")
    assert len(res["permit_controls"]) == 6 and all(r["decision"] == "met" for r in res["permit_controls"])
    assert cells[("NW1", "v_attends", "C-user", "T-req")]["verdicts"] == {"itip_scheduling_by_design": 1}
    prov = analysis.provenance(out, analysis.CASES, 1, None, None)
    assert prov["label"].startswith("PILOT DATA") and (                 # before / after the freeze (2026-11-30)
        "no freeze manifest" in prov["not_counted_because"]
        or "the campaign did not run under a freeze manifest" in prov["not_counted_because"])
    made = analysis.write_outputs(res, prov, tmp_path / "analysis")
    assert "T-N1_reported_apart.csv" in made and "T-N1 reported apart" in (tmp_path / "analysis" / "tables.md").read_text()


def test_redaction_by_value_and_by_token_format_never_touches_inputs(tmp_path):
    root = tmp_path / "c"
    (root / "inputs").mkdir(parents=True)
    (root / "x").mkdir()
    tok = "pat_" + "0123456789abcdef" * 4
    (root / "inputs" / "note.txt").write_text(f"Authorization: Bearer {tok}\n")
    (root / "x" / "log.txt").write_text(f"token {tok} and password hunter2-hunter2 and prt_{'ab' * 32}\n")
    n = ncr.redact(root, {"NC_PASSWORD_U": b"hunter2-hunter2"})
    text = (root / "x" / "log.txt").read_text()
    assert n == 3 and tok not in text and "hunter2" not in text and "prt_abab" not in text
    assert tok in (root / "inputs" / "note.txt").read_text()                # reported, never rewritten
    assert any("inputs/note.txt" in p for p in ncr.verify_inputs(root, {}))
    with pytest.raises(RuntimeError):
        ncr.bundle(root, {})
    assert not root.with_suffix(".zip").exists()


def test_rewitness_refuses_any_policy_text_but_the_deployed_one(world, tmp_path):
    camp = tmp_path / "camp"
    doc = world.run("A-req", "C-deleg", camp / "A-req_C-deleg" / "run1")
    rj = camp / "A-req_C-deleg" / "run1" / "run.json"
    d = json.loads(rj.read_text())
    d["meta"]["policies"] = {"deployed": {"agentgateway.yaml": "0" * 64}}
    rj.write_text(json.dumps(d))
    (camp / "inputs" / "deployed").mkdir(parents=True)
    (camp / "inputs" / "deployed" / "agentgateway.yaml").write_text("mcp: {}\n")
    rep = ncr.rewitness(rj.parent, out=tmp_path / "rw")
    assert rep["policy_refused"] and rep["witness_identical"] == 0 and rep["witness_undetermined"] == rep["pairs_with_benign"] == 3
    with pytest.raises(ValueError):
        ncr.rewitness(rj.parent, out=rj.parent / "sub")
    assert doc["summary"]["witness_identical"] == 3                         # the simulated run used the stand-in gate
