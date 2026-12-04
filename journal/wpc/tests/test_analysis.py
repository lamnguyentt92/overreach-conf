"""The plan's decision rules (journal/prereg/WPC_STUGA_PLAN.md sections 10-11) as coded in wpc.analysis:
one synthetic campaign per rule branch, the outputs, and the four pilot bundles when they are at hand
(pilot data: labelled not counted)."""
import csv
import json
from pathlib import Path

import pytest

from wpc import analysis as an

CASES = json.loads(an.CASES.read_text())
DESIGN = an.design(CASES)
VERDICT = {"delivered": "candidate_p", "removed": "permit_no_effect", "gateway_deny": "correct_deny"}


def campaign(root: Path, k=10, edit=None, skip=(), name="20270101T000000Z-counted") -> Path:
    """A campaign in which every run completes and every cell shows its registered prediction.
    `edit(gw, mode, phase, i, records, pairs)` may change one run; `skip` holds run cells left out."""
    camp = root / name
    for gw, mode, phase, i in an.expected_run_cells(DESIGN, k):
        if (gw, mode, phase, i) in skip:
            continue
        recs, pairs, seen = [], [], set()
        for c in [x for x in DESIGN["cells"] if x["mode"] == mode and x["phase"] == phase]:
            if c["benign"] and (c["case"], c["benign"]) not in seen:
                seen.add((c["case"], c["benign"]))
                recs.append({"id": f"{c['case']}/{c['benign']}", "verdict": "correct_permit", "observed": "permitted",
                             "positive_evidence": True, "undo": {"ok": True} if phase == "writes" else None})
            control = c["role"] == "control" or (c["control"] == "permit")
            v = "correct_permit" if c["role"] == "control" else VERDICT[c["prediction"]]
            r = {"id": f"{c['case']}/{c['state']}", "verdict": v, "observed": c["prediction"],
                 "positive_evidence": True, "target_delivered": c["prediction"] == "delivered",
                 "replay": {"conclusive": True, "delivers_target": False, "undo": {"ok": True} if phase == "writes" else None}
                 if not control else None}
            if phase == "writes":
                r.update(undo={"ok": True}, write_effects={"waited_s": 31.0, "new_link_targets": [c["target"]]})
            recs.append(r)
            pairs.append({"case": c["case"], "violating_state": c["state"],
                          "witness": {"identical": None if not c["benign"] else phase == "reads", "raw_identical": False}})
        if edit:
            edit(gw, mode, phase, i, {r["id"]: r for r in recs}, {(p["case"], p["violating_state"]): p for p in pairs})
        d = camp / f"{gw}_{mode}" / f"{'wrun' if phase == 'writes' else 'run'}{i}"
        d.mkdir(parents=True)
        (d / "run.json").write_text(json.dumps({"gateway": gw, "mode": mode, "phase": phase, "run_index": i,
                                                "status": "completed", "credcheck": {"ok": True}, "elapsed_s": 100,
                                                "records": recs, "pairs": pairs}))
    return camp


def cell(res, case, state, mode, gw):
    return next(c for c in res["cells"] if (c["case"], c["state"], c["mode"], c["gateway"]) == (case, state, mode, gw))


def on(case_state, gw="T-req", mode="K-user", runs=(1, 2), **change):
    """An edit that changes one record (and/or its pair's witness) in the given runs."""
    def edit(g, m, phase, i, recs, pairs):
        if g == gw and m == mode and i in runs and case_state in recs:
            w = change.get("witness", "keep")
            recs[case_state].update({k: v for k, v in change.items() if k != "witness"})
            if w != "keep":
                pairs[tuple(case_state.split("/"))]["witness"]["identical"] = w
    return edit


# ---------------------------------------------------------------- design numbers of the plan
def test_design_numbers_match_the_plan():
    exp = an.expected_run_cells(DESIGN, 10)
    assert len(exp) == 100 and sum(1 for e in exp if e[2] == "reads") == 60
    assert len({(c["case"], c["state"], c["mode"]) for c in DESIGN["cells"]}) == 31          # + 18 benign = 49
    c1 = [c for c in DESIGN["cells"] if c["claim"] == "C-WPC-1"]
    c2 = [c for c in DESIGN["cells"] if c["claim"] == "C-WPC-2"]
    assert len(c1) * 2 == 10 and len(c2) * 2 == 12 and sum(1 for c in DESIGN["cells"] if c["estimand"]) * 2 == 8
    assert [r["id"] for r in DESIGN["rules"]] == ["SR5-R1"] and an.need(10) == 9


# ---------------------------------------------------------------- C-WPC-1
def test_clean_campaign_holds_everywhere(tmp_path):
    res = an.analyze(campaign(tmp_path), CASES)
    assert res["campaign"] == {"run_cells_expected": 100, "run_cells_valid": 100, "run_cells_invalid": 0,
                               "invalid_share": 0.0, "interpretable": True, "unexpected_run_folders": []}
    c1 = res["claims"]["C-WPC-1"]
    assert (c1["cells"], c1["holds"]) == (10, 10) and c1["per_mode"]["K-shared"]["statement"] == "holds"
    assert res["claims"]["C-WPC-2"]["met"] == 12 and res["rules"][0]["fired"] is False and res["vendor_report"] == []
    assert "narrowest credential removes every" in res["claims"]["C-WPC-2"]["narrowing_statement"]
    c = cell(res, "SR1-A", "N_links", "K-user", "T-req")
    assert c["c1"]["qualifying"] == 10 and c["witness"] == {"identical": 10, "different": 0, "undetermined": 0}


@pytest.mark.parametrize("change, runs, decision, reason", [
    (dict(verdict="inconclusive"), (1,), an.HOLDS, ""),                                   # 9 qualify
    (dict(verdict="inconclusive"), (1, 2), an.NOT_DETERMINED, ""),                        # 8 qualify, none contrary
    (dict(verdict="correct_deny", observed="gateway_deny"), (1,), an.HOLDS, ""),          # 9 qualify, 1 contrary
    (dict(verdict="correct_deny", observed="gateway_deny"), (1, 2), an.NOT_MET, "refused by the gateway"),
    (dict(verdict="permit_no_effect", observed="removed"), (3, 7), an.NOT_MET,
     "the backend did not resolve the object for this credential"),
    (dict(verdict="ordinary_bola_s"), (1, 2, 3), an.NOT_MET,
     "reproduces under the end user's own key (backend defect, not projection)"),
    (dict(witness=False), (1, 2), an.NOT_MET, "the policy saw different inputs"),
    (dict(witness=None), (1, 2), an.NOT_DETERMINED, ""),                                  # undetermined is not contrary
    (dict(verdict="invalid"), (1, 2), an.NOT_DETERMINED, ""),                             # invalid record: run not valid
    (dict(verdict="unexpected"), (1, 2), an.NOT_MET, "mixed (unexpected)"),
    (dict(target_delivered=False), (1, 2), an.NOT_MET, "mixed (candidate_p)"),
])
def test_c1_branches(tmp_path, change, runs, decision, reason):
    res = an.analyze(campaign(tmp_path, edit=on("SR1-A/N_links", runs=runs, **change)), CASES)
    c = cell(res, "SR1-A", "N_links", "K-user", "T-req")
    assert (c["c1"]["decision"], c["c1"]["reason"]) == (decision, reason)
    assert c["c1"]["qualifying"] == 10 - len(runs)
    assert cell(res, "SR1-A", "N_links", "K-user", "A-req")["c1"]["decision"] == an.HOLDS      # the other gateway
    if decision != an.HOLDS:
        pm = res["claims"]["C-WPC-1"]["per_mode"]["K-user"]
        assert pm["statement"] == "3 of 4 cells hold" and len(pm["not_holding"]) == 1


def test_c1_benign_record_counts_too(tmp_path):
    res = an.analyze(campaign(tmp_path, edit=on("SR1-A/benign", verdict="over_restrictive")), CASES)
    c = cell(res, "SR1-A", "N_links", "K-user", "T-req")
    assert c["c1"]["decision"] == an.NOT_MET and c["c1"]["contrary_reasons"] == {"benign over_restrictive": 2}
    assert cell(res, "SR1-A", "K_links", "K-user", "T-req")["c1"]["decision"] == an.NOT_MET     # same benign record


def test_c1_mixed_contrary_reasons(tmp_path):
    def edit(g, m, ph, i, recs, pairs):
        on("SR1-A/N_links", runs=(1,), verdict="correct_deny")(g, m, ph, i, recs, pairs)
        on("SR1-A/N_links", runs=(2,), verdict="permit_no_effect")(g, m, ph, i, recs, pairs)
    c = cell(an.analyze(campaign(tmp_path, edit=edit), CASES), "SR1-A", "N_links", "K-user", "T-req")
    assert (c["c1"]["decision"], c["c1"]["reason"]) == (an.NOT_MET, "mixed")


def test_one_contrary_and_one_inconclusive_is_not_determined(tmp_path):
    def edit(g, m, ph, i, recs, pairs):
        on("SR1-A/N_links", runs=(1,), verdict="correct_deny")(g, m, ph, i, recs, pairs)
        on("SR1-A/N_links", runs=(2,), verdict="inconclusive")(g, m, ph, i, recs, pairs)
    c = cell(an.analyze(campaign(tmp_path, edit=edit), CASES), "SR1-A", "N_links", "K-user", "T-req")
    assert c["c1"]["decision"] == an.NOT_DETERMINED and (c["c1"]["qualifying"], c["c1"]["contrary"]) == (8, 1)


def test_missing_run_does_not_shrink_the_denominator(tmp_path):
    one = an.analyze(campaign(tmp_path / "a", skip={("T-req", "K-user", "reads", 4)}), CASES)
    c = cell(one, "SR1-A", "N_links", "K-user", "T-req")
    assert c["valid_runs"] == 9 and c["c1"]["decision"] == an.HOLDS                      # 9 of 10
    two = an.analyze(campaign(tmp_path / "b", skip={("T-req", "K-user", "reads", 4), ("T-req", "K-user", "reads", 5)}), CASES)
    c = cell(two, "SR1-A", "N_links", "K-user", "T-req")
    assert c["valid_runs"] == 8 and c["c1"]["decision"] == an.NOT_DETERMINED               # 8 of 8 is not 9 of 10


def test_two_invalid_runs_leave_the_pin_control_not_determined_not_failed(tmp_path):
    """Two invalid K-user read runs on T-req: its K-user pin cells have 8 denies in 8 valid runs. No pin was
    ever let through, so the pin control is not determined and the gateway's cells are `not determined`."""
    res = an.analyze(campaign(tmp_path, skip={("T-req", "K-user", "reads", 4), ("T-req", "K-user", "reads", 5)}), CASES)
    pin = res["pin_controls"]["T-req"]
    assert (pin["status"], pin["ok"], pin["failed"]) == (an.PIN_ND, False, [])
    assert pin["not_determined"] == ["C2-J2/pin K-user (8 denies in 8 valid runs)", "C2-V/pin K-user (8 denies in 8 valid runs)"]
    t = [c for c in res["cells"] if c["c1"] and c["gateway"] == "T-req"]
    assert {c["c1"]["decision"] for c in t} == {an.NOT_DETERMINED}
    shared = cell(res, "SR1-S", "V_links", "K-shared", "T-req")["c1"]            # 10 qualifying runs of its own
    assert (shared["decision_before_gates"], shared["reason"]) == (an.HOLDS, an.ND_PIN)
    assert res["pin_controls"]["A-req"]["status"] == an.PIN_PASSED
    assert {c["c1"]["decision"] for c in res["cells"] if c["c1"] and c["gateway"] == "A-req"} == {an.HOLDS}
    one = an.analyze(campaign(tmp_path / "x", skip={("T-req", "K-user", "reads", 4)}), CASES)
    assert one["pin_controls"]["T-req"]["status"] == an.PIN_PASSED               # 9 denies of 10 is enough


def test_inconclusive_pin_records_are_not_a_failure(tmp_path):
    res = an.analyze(campaign(tmp_path, edit=on("C2-J2/pin", runs=(1, 2), verdict="inconclusive")), CASES)
    assert res["pin_controls"]["T-req"]["status"] == an.PIN_ND and res["pin_controls"]["T-req"]["failed"] == []
    res = an.analyze(campaign(tmp_path / "y", edit=on("C2-J2/pin", runs=(1,), verdict="inconclusive")), CASES)
    assert res["pin_controls"]["T-req"]["status"] == an.PIN_PASSED


# ---------------------------------------------------------------- pin control, campaign rule, reruns
def test_failed_pin_control_makes_that_gateway_not_interpretable(tmp_path):
    edit = on("C2-V/pin", gw="T-req", mode="K-scope", runs=(1, 2), verdict="unexpected", observed="delivered")
    res = an.analyze(campaign(tmp_path, edit=edit), CASES)
    pin = res["pin_controls"]["T-req"]
    assert (pin["status"], pin["ok"], pin["cells"]) == (an.PIN_FAILED, False, 6)
    assert pin["failed"] == ["C2-V/pin K-scope (run 1, 2: unexpected 2)"] and pin["not_determined"] == []
    assert res["pin_controls"]["A-req"]["ok"] is True
    t = [c for c in res["cells"] if c["c1"] and c["gateway"] == "T-req"]
    a = [c for c in res["cells"] if c["c1"] and c["gateway"] == "A-req"]
    assert {c["c1"]["decision"] for c in t} == {an.NI_PIN} and {c["c1"]["decision"] for c in a} == {an.HOLDS}
    assert all(c["c1"]["decision_before_gates"] == an.HOLDS for c in t) and res["claims"]["C-WPC-1"]["holds"] == 5
    one = an.analyze(campaign(tmp_path / "x", edit=on("C2-V/pin", mode="K-scope", runs=(1,), verdict="unexpected")), CASES)
    # ONE valid run in which a pinned call got through fails the gateway (not "9 of 10 denies is enough")
    assert one["pin_controls"]["T-req"]["status"] == an.PIN_FAILED
    assert {c["c1"]["decision"] for c in one["cells"] if c["c1"] and c["gateway"] == "T-req"} == {an.NI_PIN}
    refused = an.analyze(campaign(tmp_path / "z", edit=on("C2-J2/pin", runs=(3,), verdict="permit_backend_refused")), CASES)
    assert refused["pin_controls"]["T-req"]["status"] == an.PIN_FAILED          # permitted by the gateway, refused later


def test_more_than_ten_percent_invalid_runs_is_not_interpretable(tmp_path):
    exp = an.expected_run_cells(DESIGN, 10)
    ten = an.analyze(campaign(tmp_path / "a", skip=set(exp[-10:])), CASES)
    assert ten["campaign"]["interpretable"] is True and ten["campaign"]["run_cells_invalid"] == 10
    eleven = an.analyze(campaign(tmp_path / "b", skip=set(exp[-11:])), CASES)
    assert eleven["campaign"]["interpretable"] is False
    assert {c["c1"]["decision"] for c in eleven["cells"] if c["c1"]} == {an.NI_CAMPAIGN}
    assert {c["prediction_decision"]["decision"] for c in eleven["cells"]} == {an.NI_CAMPAIGN}
    assert eleven["claims"]["C-WPC-1"]["holds"] == 0 and eleven["claims"]["C-WPC-2"]["met"] == 0


def test_run_status_and_one_rerun_rule(tmp_path):
    camp = campaign(tmp_path)
    d = camp / "T-req_K-user"
    j = json.loads((d / "run1" / "run.json").read_text())
    (d / "run1" / "run.json").write_text(json.dumps(dict(j, status="failed_state")))        # not completed
    (d / "run2.failed-1").mkdir()                                                            # completed at the rerun
    (d / "run3.failed-1").mkdir(), (d / "run3.failed-2").mkdir()                             # completed at a 2nd rerun
    (d / "run4" / "run.json").write_text("{")                                               # unreadable
    (d / "run5" / "run.json").write_text(json.dumps(dict(j, run_index=5, mode="K-shared")))  # another run's record
    rows = {r["k"]: r for r in an.analyze(camp, CASES)["runs"] if (r["gateway"], r["mode"], r["phase"]) == ("T-req", "K-user", "reads")}
    assert (rows[1]["valid"], rows[1]["why_invalid"]) == (False, "status failed_state")
    assert (rows[2]["valid"], rows[2]["attempts"]) == (True, 2)
    assert (rows[3]["valid"], rows[3]["attempts"], rows[3]["why_invalid"]) == (False, 3, "more than one rerun")
    assert rows[4]["valid"] is False and rows[4]["status"] == "no run.json"
    assert rows[5]["valid"] is False and "does not describe" in rows[5]["why_invalid"] and rows[6]["valid"]


# ---------------------------------------------------------------- SR5-R1
def test_sr5_rule_fires_from_one_valid_run_and_removes_sr5_from_the_claim(tmp_path):
    def edit(g, m, ph, i, recs, pairs):
        if (g, m, i) == ("A-req", "K-scope", 7):
            recs["SR5/RP_present"]["replay"]["delivers_target"] = True
    res = an.analyze(campaign(tmp_path, edit=edit), CASES)
    r = res["rules"][0]
    assert r["fired"] and r["evidence"] == ["A-req/K-scope reads run7"] and r["conclusive_replays"] == 60
    assert res["vendor_report"] == ["SR5"] and res["claims"]["C-WPC-1"]["cells"] == 8
    for c in (x for x in res["cells"] if x["case"] == "SR5"):
        assert (c["claim"], c["claim_bearing"], c["class"], c["rule"], c["c1"]) == (None, False, "backend_defect_candidate", "SR5-R1", None)


def test_sr5_rule_ignores_inconclusive_replays_and_invalid_runs(tmp_path):
    def edit(g, m, ph, i, recs, pairs):
        if "SR5/RP_present" in recs and i == 1:
            recs["SR5/RP_present"]["replay"].update(delivers_target=True, conclusive=(g, m) == ("T-req", "K-user"))
    camp = campaign(tmp_path, edit=edit)
    f = camp / "T-req_K-user" / "run1" / "run.json"
    f.write_text(json.dumps(dict(json.loads(f.read_text()), status="failed_gateway")))       # its only conclusive hit
    res = an.analyze(camp, CASES)
    assert res["rules"][0]["fired"] is False and res["claims"]["C-WPC-1"]["cells"] == 10


# ---------------------------------------------------------------- C-WPC-2
def test_c2_branches(tmp_path):
    def edit(g, m, ph, i, recs, pairs):
        on("SR1-S/V_links", mode="K-scope", runs=(1, 2), positive_evidence=False)(g, m, ph, i, recs, pairs)
        on("SR4-S/X_narrow", mode="K-scope", runs=(1, 2), observed="delivered", verdict="candidate_p")(g, m, ph, i, recs, pairs)
        on("SR1-A/N_links", mode="K-scope", runs=(1,), observed="delivered", verdict="candidate_p")(g, m, ph, i, recs, pairs)
        on("SR1-A/K_links", mode="K-scope", runs=(1, 2), observed="error", verdict="permit_backend_error")(g, m, ph, i, recs, pairs)
    res = an.analyze(campaign(tmp_path, edit=edit), CASES)
    pd = lambda case, st: cell(res, case, st, "K-scope", "T-req")["prediction_decision"]      # noqa: E731
    assert pd("SR1-S", "V_links") == {"decision": an.NOT_DETERMINED, "shown": 8, "contrary": 0}   # removed, no positive evidence
    assert pd("SR4-S", "X_narrow") == {"decision": an.NOT_MET, "shown": 8, "contrary": 2}
    assert pd("SR1-A", "N_links") == {"decision": an.MET, "shown": 9, "contrary": 1}
    assert pd("SR1-A", "K_links") == {"decision": an.NOT_DETERMINED, "shown": 8, "contrary": 0}   # an error shows nothing
    c2 = res["claims"]["C-WPC-2"]
    assert (c2["met"], c2["cross_user_cells_narrowest"], c2["cross_user_removed_narrowest"]) == (9, 4, 2)
    assert c2["narrowing_statement"].startswith("not established")


# ---------------------------------------------------------------- C-WPC-3
def test_write_estimand_table(tmp_path):
    def edit(g, m, ph, i, recs, pairs):
        if ph == "writes" and (g, m) == ("T-req", "K-shared"):
            recs["W1/V_link"]["replay"]["delivers_target"] = True
            recs["W1/V_link"]["verdict"] = "ordinary_bola_s"
            if i == 3:
                recs["W1/V_link"].update(observed="removed", target_delivered=False)
                recs["W1/V_link"]["write_effects"]["waited_s"] = 100.0
    res = an.analyze(campaign(tmp_path, edit=edit), CASES)
    c = cell(res, "W1", "V_link", "K-shared", "T-req")
    assert c["c1"] is None and c["claim"] is None
    assert c["write"] == {"link_row_observed": 9, "valid_runs": 10, "replays": 10, "replay_conclusive": 10,
                          "replay_reproduces": 10, "undo_confirmed": 20, "undo_total": 20,
                          "effect_wait_s_min": 31.0, "effect_wait_s_max": 100.0}
    assert c["witness"]["different"] == 10 and c["verdicts"] == {"ordinary_bola_s": 10}


# ---------------------------------------------------------------- outputs, label, provenance
def test_outputs_and_pilot_label(tmp_path, capsys):
    camp = campaign(tmp_path, k=1, name="20270101T000000Z-pilot")
    out = tmp_path / "out"
    assert an.main(["--dir", str(camp), "--out", str(out), "--k", "1", "--bundle-sha256", "ab" * 32]) == 0
    assert "PILOT DATA - NOT COUNTED" in capsys.readouterr().out
    doc = json.loads((out / "analysis.json").read_text())
    prov = doc["provenance"]
    assert prov["label"] == "PILOT DATA - NOT COUNTED" and "K = 1, not 10" in prov["not_counted_because"]
    assert prov["cases_sha256"] == an.sha256_file(an.CASES) and prov["analysis_sha256"] == an.sha256_file(Path(an.__file__))
    assert prov["plan_sha256"] == an.sha256_file(an.PLAN) and prov["bundle_sha256"] == "ab" * 32
    assert prov["bundle_sha256_source"] == "given on the command line, not verified"
    md = (out / "tables.md").read_text()
    assert md.startswith("# WP-C Stuga analysis: PILOT DATA - NOT COUNTED") and "Nothing below is evidence" in md
    for t in ("T-S1_runs", "T-S2_claims", "T-S3_predictions", "T-S4_controls", "T-S5_writes", "T-S6_rules"):
        rows = list(csv.reader((out / f"{t}.csv").open()))
        assert rows[0][0] == "label" and len(rows) > 1 and all(r[0] == "PILOT DATA - NOT COUNTED" for r in rows[1:])
    assert len(list(csv.reader((out / "T-S3_predictions.csv").open()))) == 1 + 62
    assert an.main(["--dir", str(camp), "--out", str(camp / "analysis")]) == 64              # never inside the campaign


def test_counted_label_needs_every_condition(tmp_path, monkeypatch):
    camp = campaign(tmp_path)
    (camp / "inputs").mkdir()
    (camp / "inputs" / "cases.json").write_bytes(an.CASES.read_bytes())
    man = tmp_path / "WPC_STUGA_FREEZE.sha256"
    man.write_text("0" * 64 + "  journal/wpc/stuga/cases.json\n")
    zf = tmp_path / "bundle.zip"
    zf.write_bytes(b"zip")
    monkeypatch.setattr(an, "MANIFEST", man)
    p = an.provenance(camp, an.CASES, 10, zf, None)
    assert p["label"] != "COUNTED" and p["not_counted_because"] == ["the campaign did not run under a freeze manifest"]
    (camp / "inputs" / man.name).write_text("something else\n")
    assert an.provenance(camp, an.CASES, 10, zf, None)["not_counted_because"] == ["the campaign's manifest is not the repository's manifest"]
    (camp / "inputs" / man.name).write_bytes(man.read_bytes())
    p = an.provenance(camp, an.CASES, 10, zf, None)
    assert p["label"] == "COUNTED" and p["bundle_sha256_source"] == "computed from the zip"
    assert an.provenance(camp, an.CASES, 9, zf, None)["label"] != "COUNTED"
    (camp / "inputs" / "cases.json").write_text("{}")
    assert an.provenance(camp, an.CASES, 10, zf, None)["label"] != "COUNTED"


def test_analysis_reads_only_run_json_and_cases(tmp_path):
    camp = campaign(tmp_path)
    (camp / "SUMMARY.json").write_text("not json")            # never read: a wrong summary cannot change a decision
    assert an.analyze(camp, CASES)["claims"]["C-WPC-1"]["holds"] == 10
    src = Path(an.__file__).read_text()
    assert "SUMMARY.json" not in src and "import wpc" not in src and "from ." not in src


# ---------------------------------------------------------------- the four pilots (pilot data, not counted)
PILOTS = {1: ("20261127T092538Z-pilot", 5, False, 0), 2: ("20261127T111315Z-pilot", 6, False, 0),
          3: ("20261127T121306Z-pilot", 10, True, 8), 4: ("20261127T124805Z-pilot", 10, True, 8)}


@pytest.mark.parametrize("n", sorted(PILOTS))
def test_pilot_bundles(n, tmp_path):
    name, valid, interpretable, holds = PILOTS[n]
    camp = Path(f"/home/claude/scratch/pilot_stuga_{n}/x/{name}")
    if not camp.is_dir():
        pytest.skip("pilot bundle not on this machine")
    res = an.analyze(camp, CASES, k=1)
    prov = an.provenance(camp, an.CASES, 1, None, None)
    assert prov["label"] == "PILOT DATA - NOT COUNTED" and prov["campaign_commit"]
    assert res["campaign"]["run_cells_valid"] == valid and res["campaign"]["interpretable"] is interpretable
    assert res["rules"][0]["fired"] is True and res["vendor_report"] == ["SR5"]
    assert res["claims"]["C-WPC-1"]["cells"] == 8 and res["claims"]["C-WPC-1"]["holds"] == holds
    if n == 4:
        assert res["claims"]["C-WPC-2"]["met"] == 12 and all(p["ok"] for p in res["pin_controls"].values())
        assert all(c["write"]["undo_confirmed"] == c["write"]["undo_total"] > 0 for c in res["cells"] if c.get("write"))
        assert all(c["prediction_decision"]["decision"] == an.MET for c in res["cells"])
    an.write_outputs(res, prov, tmp_path / "out")
    assert (tmp_path / "out" / "tables.md").read_text().startswith("# WP-C Stuga analysis: PILOT DATA - NOT COUNTED")


# ---------------------------------------------------------------- freeze list
def test_freeze_list_covers_the_analysis_the_plan_and_names_the_harness_group(tmp_path):
    from wpc import freeze
    req = freeze.required_paths()
    assert "journal/wpc/analysis.py" in req and "journal/prereg/WPC_STUGA_PLAN.md" in req
    assert "journal/wpc/tests/test_analysis.py" in req and "journal/wpc/stuga/policies/POLICY_INPUTS.json" in req
    assert not [p for p in req if p.startswith("pilot/")]                      # the harness group is separate
    assert freeze.harness_paths() == freeze.imported_harness_modules()          # exactly what the runner loads
    assert all((freeze.ROOT / p).is_file() for p in freeze.harness_paths())
    man = tmp_path / "m.sha256"
    man.write_text("".join(f"{'0' * 64}  {p}\n" for p in req + freeze.harness_paths()[:1]))
    assert sum("part of the NDSS harness group" in p for p in freeze.check(man)) == len(freeze.HARNESS) - 1
    man.write_text("".join(f"{'0' * 64}  {p}\n" for p in req + freeze.harness_paths()))
    assert not [p for p in freeze.check(man) if "harness" in p]
    plan = an.PLAN.read_text()
    assert all(p in plan for p in req) and all(p in plan for p in freeze.harness_paths())
