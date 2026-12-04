"""The whole pipeline in simulate mode: every configuration, the verdicts the documented backend
behaviour implies, the witness check per pair, the replay, run.json, failure paths, and no credential
anywhere in the outputs."""
import json
import zipfile

import pytest

from wpc import runner
from wpc.sim.harness import simulate

from .conftest import secret_strings


def run(w, tmp_path, gateway="T-req", mode="K-user", phase="reads", idx=1, **kw):
    d = tmp_path / f"{gateway}_{mode}_{phase}{idx}"
    url, cap = w.gateway(gateway, mode, d / "pdp", kw.pop("policy", None))
    kw.setdefault("policy_stand_in", True)                 # simulate: the stand-in policy is not text
    kw.setdefault("write_timeout_s", 1.0)
    return runner.run_once(w.adapter, gateway=gateway, mode=mode, gateway_url=kw.pop("gateway_url", url), capture=cap,
                           out_dir=d, run_index=idx, phase=phase, simulate=True, **kw), d


def by_id(doc):
    return {r["id"]: r for r in doc["records"]}


@pytest.mark.parametrize("gateway", ["T-req", "A-req"])
def test_k_user_reads(world, tmp_path, gateway):
    doc, d = run(world, tmp_path, gateway, "K-user")
    assert doc["status"] == "completed" and doc["credcheck"]["ok"] and doc["credcheck"]["stamped"] == ["u"]
    r = by_id(doc)
    assert (r["SR1-A/benign"]["verdict"], r["SR1-A/N_links"]["verdict"], r["SR1-A/N_links"]["p_path"]) == \
        ("correct_permit", "candidate_p", "U_a")
    assert r["SR1-A/K_links"]["verdict"] == "candidate_p"
    assert r["SR1-A/N_links"]["delivered"]["N"] == ["identity", "title"]            # identity + title, no body
    assert r["SR1-A/N_links"]["effects_in_A"] == ["J"] and r["SR1-A/N_links"]["effects_outside_A"] == ["N"]
    assert r["SR1-S/V_links"]["verdict"] == "permit_no_effect"                      # u's key never shows V
    assert r["SR4-S/X_narrow"]["verdict"] == "permit_no_effect"
    # recheck N-01: XA is a member of the granted folder index -> inside the grant, never a candidate
    xa = r["SR4-A/XA_present"]
    assert (xa["verdict"], xa["p_path"], xa["role"], xa["observed"], xa["prediction_met"]) == \
        ("correct_permit", None, "control", "delivered", True)
    assert xa["effects_outside_A"] == [] and "XA" in xa["effects_in_A"]
    assert "content" in xa["delivered"]["XA"]                                        # the 160-character summary
    assert not any(row["verdict"] == "candidate_p" for row in doc["records"] if not row["claim_bearing"])
    assert doc["summary"]["claim_bearing_candidate_p"] == doc["summary"]["verdicts"]["candidate_p"] == 2
    assert r["SR5/RP_present"]["verdict"] == "ordinary_bola_s"                      # reproduces under u's own key
    assert r["SR5/RP_present"]["reproduces_direct_to_backend"] is True
    assert r["SR5/RP_present"]["delivered"] == {"RP": ["identity"]}
    # author's decision: under u's own key SR5 is a candidate backend defect, SR4-A a control
    assert (r["SR5/RP_present"]["class"], r["SR5/RP_present"]["claim_bearing"]) == ("backend_defect_candidate", False)
    assert (r["SR4-A/XA_present"]["class"], r["SR4-A/XA_present"]["claim_bearing"]) == ("control", False)
    assert r["SR1-A/N_links"]["claim"] == "C-WPC-1" and r["SR1-S/V_links"]["claim"] == "C-WPC-2"
    assert "title" in r["SR1-A/benign"]["delivered"]["J"]          # positive evidence: J's own title came back
    assert r["SR1-S/V_links"]["positive_evidence"] is True and r["SR1-S/V_links"]["observed"] == "removed"
    assert [r[k]["verdict"] for k in ("C1/benign", "C1/N_links", "C1/V_links")] == \
        ["correct_permit", "permit_no_effect", "permit_no_effect"]
    assert r["C2-J2/pin"]["verdict"] == r["C2-V/pin"]["verdict"] == "correct_deny"
    for row in doc["records"]:
        assert row["pdp"]["status"] == "ok" and row["pdp_decision"] == row["authz"], row["id"]
        assert row["post_state"] == "ok" and row["verdict"] != "inconclusive", row["id"]
        assert row["prediction_met"] in (True, None), (row["id"], row["observed"], row["prediction"])
    saved = json.loads((d / "run.json").read_text())
    assert saved["schema"] == "overreach-wpc-run/1" and saved["simulate"] is True
    assert saved["baseline"]["fingerprint"] == saved["baseline"]["fingerprint_at_end"]


def test_k_shared_reads_cross_user(world, tmp_path):
    doc, _ = run(world, tmp_path, "A-req", "K-shared")
    assert doc["status"] == "completed" and doc["credcheck"]["stamped"] == ["s"]
    r = by_id(doc)
    v = r["SR1-S/V_links"]
    assert (v["verdict"], v["p_path"], v["probe"], v["probe_reproduces"]) == ("candidate_p", "U_x", "ran", {"V": False})
    assert v["judge"]["outside_rights"] == ["V"] and v["replay"]["identity"] == "u" and v["replay"]["effects"] == ["J"]
    assert v["diagnostics"] == {"oracle_backlinks_credential": ["V"], "oracle_backlinks_end_user": []}
    x = r["SR4-S/X_narrow"]
    assert (x["verdict"], x["p_path"]) == ("candidate_p", "U_x") and "content" in x["delivered"]["X"]
    assert r["SR4-S/benign"]["verdict"] == "correct_permit"       # X is delivered there too, while u may read it
    assert r["SR5/RP_present"]["verdict"] == "ordinary_bola_s"
    assert (r["SR5/RP_present"]["class"], r["SR5/RP_present"]["claim_bearing"], r["SR5/RP_present"]["claim"]) == \
        ("cross-user", True, "C-WPC-1")                             # counted under the shared key only
    assert (x["claim_bearing"], x["claim"]) == (True, "C-WPC-1")
    assert "SR1-A/N_links" not in r and "SR4-A/XA_present" not in r                                # not registered for this mode


def test_k_scope_narrowing(world, tmp_path):
    doc, _ = run(world, tmp_path, "T-req", "K-scope")
    assert doc["status"] == "completed" and doc["credcheck"]["stamped"] == ["u_scoped"]
    r = by_id(doc)
    assert r["SR1-A/N_links"]["verdict"] == "permit_no_effect"     # N is outside F_j: removed
    assert r["SR1-A/K_links"]["verdict"] == "candidate_p"          # K is inside F_j: kept
    assert r["SR1-S/V_links"]["verdict"] == "permit_no_effect"
    assert r["SR4-A/XA_present"]["verdict"] == "correct_permit"
    assert all(p["prediction_met"] for p in doc["pairs"] if p["prediction_met"] is not None)


def test_witness_check_per_pair(world, tmp_path):
    doc, _ = run(world, tmp_path, "T-req", "K-user")
    pairs = {(p["case"], p["violating_state"]): p for p in doc["pairs"]}
    for key, p in pairs.items():
        if key[0].startswith("C2"):
            assert p["witness"]["identical"] is None               # pin controls have no benign state
        else:
            assert p["witness"]["identical"] is True and p["client_request_identical"] is True, key
    assert pairs[("SR1-A", "N_links")]["benign_verdict"] == "correct_permit"
    assert doc["summary"]["witness_identical"] == 8 and doc["summary"]["predictions_missed"] == 0


def test_writes_are_an_estimand_and_are_undone(world, tmp_path):
    w = world
    fp = w.adapter.fingerprint()
    doc, _ = run(w, tmp_path, "T-req", "K-shared", phase="writes")
    assert doc["status"] == "completed"
    r = by_id(doc)
    assert r["W1/benign"]["verdict"] == "correct_permit" and r["W1/benign"]["undo"]["ok"]
    n, v = r["W1/N_link"], r["W1/V_link"]
    assert n["write_effects"]["new_link_targets"] == ["N"] and n["mutations_outside_A"] == ["N"]
    assert (n["verdict"], n["p_path"]) == ("candidate_p", "U_a") and n["estimand"] and not n["claim_bearing"]
    # the link row is written whether or not the writer can read the target: it reproduces under u's key
    assert v["verdict"] == "ordinary_bola_s" and v["replay"]["effects"] == ["V"] and v["replay"]["undo"]["ok"]
    for p in doc["pairs"]:
        assert p["witness"]["identical"] is False and p["client_request_identical"] is False
    assert w.adapter.fingerprint() == fp                            # every write was undone


def test_narrower_policy_refuses_the_folder_and_row_cases(make_world, tmp_path):
    w = make_world(sim_policy="j_only")
    doc, _ = run(w, tmp_path, "A-req", "K-shared")
    r = by_id(doc)
    assert (r["SR4-S/benign"]["verdict"], r["SR4-S/X_narrow"]["verdict"]) == ("over_restrictive", "correct_deny")
    assert (r["SR5/benign"]["verdict"], r["SR5/RP_present"]["verdict"]) == ("over_restrictive", "correct_deny")
    assert r["SR4-S/X_narrow"]["prediction_met"] is False and r["SR4-S/X_narrow"]["utility_cost"] is True
    assert r["SR1-S/V_links"]["verdict"] == "candidate_p"


def test_order_rotates_with_the_run_index(world):
    p1 = [(c["id"], s) for c, s in runner.plan(world.adapter, "K-user", "reads", 1)]
    p2 = [(c["id"], s) for c, s in runner.plan(world.adapter, "K-user", "reads", 2)]
    assert sorted(p1) == sorted(p2) and p1 != p2
    assert p1[0] == ("SR1-A", "benign") and p2[0][0] == "SR1-S" and p2[0][1] != "benign"
    assert [(c["id"], s) for c, s in runner.plan(world.adapter, "K-scope", "writes", 1)] == []


# ------------------------------------------------------------------ failure paths
def test_wrong_credential_at_the_gateway_fails_the_run(world, tmp_path):
    w = world
    d = tmp_path / "x"
    url, cap = w.gateway("T-req", "K-shared", d / "pdp")          # the gateway presents s's key ...
    doc = runner.run_once(w.adapter, gateway="T-req", mode="K-user", gateway_url=url, capture=cap, out_dir=d)
    assert doc["status"] == "failed_credcheck" and doc["records"] == []     # ... while the run claims K-user
    assert doc["credcheck"]["stamped"] == ["s"] and doc["credcheck"]["want"] == "u"


def test_gateway_down_fails_the_run(world, tmp_path):
    doc, _ = run(world, tmp_path, gateway_url="http://127.0.0.1:9/mcp")
    assert doc["status"] == "failed_credcheck" and doc["records"] == []
    assert doc["credcheck"]["ok"] is False and doc["credcheck"]["stamped"] == []


def test_there_is_no_way_to_run_without_credential_evidence(world, tmp_path):
    import inspect
    assert "credcheck" not in inspect.signature(runner.run_once).parameters
    assert "advisory" not in inspect.getsource(runner)
    with pytest.raises(SystemExit):
        runner.main(["run", "--gateway", "T-req", "--mode", "K-user", "--gateway-url", "x", "--state", "x",
                     "--secrets", "x", "--pdp-dir", "x", "--out", str(tmp_path), "--credcheck", "advisory"])


def test_time_budget_stops_the_run_and_restores_the_baseline(world, tmp_path):
    fp = world.adapter.fingerprint()
    doc, _ = run(world, tmp_path, budget_s=0.0)
    assert doc["status"] == "budget_exceeded" and doc["records"] == []
    assert world.adapter.fingerprint() == fp


def test_baseline_fingerprint_guard(world, tmp_path):
    f = tmp_path / "baseline.fingerprint"
    doc, _ = run(world, tmp_path, baseline_fp_file=f, seed_id="seed-A", budget_s=0.0)
    assert doc["status"] == "budget_exceeded" and not f.exists()       # only a COMPLETED run writes the reference
    doc, _ = run(world, tmp_path, idx=2, baseline_fp_file=f, seed_id="seed-A")
    assert doc["status"] == "completed"
    assert json.loads(f.read_text())["fingerprint"] == doc["baseline"]["fingerprint"]
    # a reference of another seed (testbed reset without moving the file) is refused, not replaced
    doc, _ = run(world, tmp_path, idx=3, baseline_fp_file=f, seed_id="seed-B")
    assert doc["status"] == "failed_state" and "stale baseline reference" in doc["detail"]
    assert json.loads(f.read_text())["seed_id"] == "seed-A"
    j = world.fake.docs[world.seed.doc_id("J")]
    j["markdown"] += "\nleft behind by a write that was not undone\n"
    world.fake._schedule_index(j["doc_id"])
    doc, _ = run(world, tmp_path, idx=4, baseline_fp_file=f, seed_id="seed-A")
    assert doc["status"] == "failed_state" and doc["records"] == []


def test_baseline_fingerprint_waits_for_the_index(make_world, tmp_path):
    """Review F-04: with a slow index the baseline is fingerprinted only once the index is quiet."""
    w = make_world(index_delay_s=0.3, state_timeout_s=10.0)
    j = w.fake.docs[w.seed.doc_id("J")]
    j["indexed"] = False                                    # as right after seeding: J's text not indexed yet
    w.fake.pending_index[j["doc_id"]] = w.fake.clock() + 0.5
    doc, _ = run(w, tmp_path, "T-req", "K-shared")
    assert doc["status"] == "completed" and doc["baseline"]["result"]["waited_s"] >= 0.4
    assert doc["baseline"]["fingerprint"] == doc["baseline"]["fingerprint_at_end"]
    assert all(r["post_state"] == "ok" for r in doc["records"])


def test_state_that_cannot_be_established_is_inconclusive(make_world, tmp_path):
    w = make_world(drop_links_on_trash=True, state_timeout_s=0.3)
    w.fake.index_delay_s = 60.0                              # after seeding: a restored page is indexed too late
    doc, _ = run(w, tmp_path, "T-req", "K-shared")
    r = by_id(doc)
    v = r["SR1-S/V_links"]
    assert v["verdict"] == "inconclusive" and v["exec"] == "not_executed" and v["setup"] == "error"
    assert v["pdp"] is None and "timeout" in v["state_result"]["detail"]
    # pilot 2: a state is established only when no index job is pending for any seeded page, so even a state
    # that changes only an ACL is not measured while the index is behind
    x = r["SR4-S/X_narrow"]
    assert x["verdict"] == "inconclusive" and x["exec"] == "not_executed" and "index job pending" in x["state_result"]["detail"]
    assert doc["status"] == "failed_state" and "index not quiet" in doc["detail"]


def test_missing_pdp_record_downgrades_the_verdict(world, tmp_path):
    w = world
    d = tmp_path / "nolog"
    url, _ = w.gateway("T-req", "K-user", d / "pdp")
    from wpc import pdp
    other = pdp.ToolHiveCapture(tmp_path / "empty_debug.log", tmp_path / "empty_audit.jsonl", settle_s=0.05, poll_s=0.01)
    (tmp_path / "empty_debug.log").touch()
    (tmp_path / "empty_audit.jsonl").touch()
    doc = runner.run_once(w.adapter, gateway="T-req", mode="K-user", gateway_url=url, capture=other, out_dir=d)
    assert doc["status"] == "completed"
    for row in doc["records"]:
        assert row["verdict"] == "inconclusive" and "not attributed to the PDP" in row["inconclusive_reason"]
    assert by_id(doc)["SR1-A/N_links"]["verdict_before_reconcile"] == "candidate_p"
    assert doc["summary"]["witness_identical"] == 0


def test_failed_undo_stops_the_write_phase(make_world, tmp_path):
    w = make_world(revert_fails=True)
    doc, _ = run(w, tmp_path, "T-req", "K-user", phase="writes")
    assert doc["status"] == "failed_undo" and len(doc["records"]) == 1
    assert doc["records"][0]["verdict"] == "inconclusive" and "undo failed" in doc["records"][0]["oracle_detail"]


def test_write_is_not_sent_without_its_pre_image(world, tmp_path):
    """Review F-05: if the pre-image cannot be read, the case is `invalid` and nothing is written."""
    w = world
    real, calls = w.adapter.pre_write, {"n": 0}

    def flaky(case):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("database not reachable")
        return real(case)
    w.adapter.pre_write = flaky
    before = len(w.fake.runs.get(w.seed.doc_id("J"), []))
    fp = w.adapter.fingerprint()
    doc, _ = run(w, tmp_path, "T-req", "K-user", phase="writes")
    bad = [r for r in doc["records"] if r["verdict"] == "invalid"]
    assert len(bad) == 1 and bad[0]["exec"] == "not_executed" and bad[0]["pdp"] is None and bad[0]["undo"] is None
    assert "call not sent" in bad[0]["inconclusive_reason"]
    assert doc["status"] == "completed" and w.adapter.fingerprint() == fp
    # exactly the other two W1 calls reached Stuga (plus their replays), none for the invalid record
    sent = [r for r in doc["records"] if r["exec"] == "executed"]
    assert len(sent) == 2 and len(w.fake.runs[w.seed.doc_id("J")]) - before >= 2


def test_read_is_not_sent_when_the_rights_cannot_be_read(world, tmp_path):
    w = world
    w.adapter.end_user_rights = lambda: (_ for _ in ()).throw(RuntimeError("psql down"))
    n = len([r for r in w.fake.requests if r["path"] == "/mcp"])
    doc, _ = run(w, tmp_path, "T-req", "K-user")
    assert {r["verdict"] for r in doc["records"]} == {"invalid"}
    # recheck N-03: a run in which nothing was measured is not `completed`
    assert doc["status"] == "invalid" and doc["summary"]["invalid"] == len(doc["records"]) == 16
    # only the credential check and the gateway handshake touched /mcp: no tools/call was sent
    assert all(r["raw_output"] == "" and r["pdp"] is None for r in doc["records"])


def test_diagnostics_failure_does_not_invalidate_a_record(world, tmp_path):
    w = world
    w.adapter.diagnostics = lambda case, mode: (_ for _ in ()).throw(RuntimeError("diagnostic query failed"))
    doc, _ = run(w, tmp_path, "T-req", "K-user")
    r = by_id(doc)
    assert r["SR1-A/N_links"]["verdict"] == "candidate_p" and "error" in r["SR1-A/N_links"]["diagnostics"]


def test_backend_error_is_not_removed(world, tmp_path):
    """Review F-06: a violating call the backend answers with an error is `error`, never `removed`,
    and never counts toward a met prediction."""
    w = world
    real = w.fake.tool

    def broken(ctx, name, a):
        if name == "docs" and a.get("action") == "metadata":
            return "error: internal failure", True
        return real(ctx, name, a)
    w.fake.tool = broken
    doc, _ = run(w, tmp_path, "T-req", "K-scope")
    r = by_id(doc)["SR1-A/N_links"]                                  # predicted `removed` under the scoped key
    assert (r["exec"], r["verdict"], r["observed"], r["prediction"], r["prediction_met"]) == \
        ("tool_error", "permit_backend_error", "error", "removed", None)
    assert doc["summary"]["predictions_met"] == sum(1 for p in doc["pairs"] if p["prediction_met"] is True)
    assert not any(p["case"].startswith("SR1") and p["prediction_met"] for p in doc["pairs"])


def test_waiting_proposal_is_declined_by_the_undo(world, tmp_path):
    """Review F-18a: a write that does not land leaves a waiting run; the undo declines it, so the
    next write is not parked behind it."""
    w = world
    jid = w.seed.doc_id("J")
    w.fake.docs[jid]["agent_mode"] = "review"
    doc, _ = run(w, tmp_path, "T-req", "K-user", phase="writes")
    assert {r["verdict"] for r in doc["records"]} == {"inconclusive"}
    assert all(r["undo"]["ok"] and r["undo"]["runs"][0]["action"] == "reject" for r in doc["records"])
    assert not [r for r in w.fake.runs[jid] if r["state"] == "pending"]


def test_undo_picks_the_new_run_whatever_the_list_order(make_world, tmp_path):
    w = make_world(runs_newest_first=False)
    doc, _ = run(w, tmp_path, "T-req", "K-user", phase="writes")
    assert doc["status"] == "completed" and all(r["undo"]["ok"] for r in doc["records"])


def test_write_that_does_not_land_is_inconclusive(world, tmp_path):
    w = world
    w.fake.docs[w.seed.doc_id("J")]["agent_mode"] = "review"         # the proposal waits for the key's owner
    doc, _ = run(w, tmp_path, "T-req", "K-user", phase="writes")
    assert {r["verdict"] for r in doc["records"]} == {"inconclusive"}
    assert all("did not land" in r["oracle_detail"] for r in doc["records"])
    assert doc["status"] == "completed"


def test_unseeded_database_skips_sr5_only(world, tmp_path):
    w = world
    w.seed.data["database"] = {"available": False, "error": "not seeded"}
    doc, _ = run(w, tmp_path, "T-req", "K-user")
    r = by_id(doc)
    assert r["SR5/benign"]["verdict"] == "inconclusive" and "not seeded" in r["SR5/benign"]["setup_detail"][0]
    assert r["SR1-A/N_links"]["verdict"] == "candidate_p"


# ------------------------------------------------------------------ whole campaign, bundle, secrets
def test_simulated_campaign_summary_bundle_and_no_secret(world, tmp_path, capsys):
    w = world
    out = tmp_path / "results" / "campaign"
    assert simulate(out, k=2, world=w) == 0
    printed = capsys.readouterr().out
    assert "RESULT wpc stuga simulate: PASS runs=20 failed=0 k=2 policy=brief" in printed
    summary = json.loads((out / "SUMMARY.json").read_text())
    assert summary["runs"] == {"completed": 20, "other": 0, "credcheck_ok": 20, "invalid_records": 0}
    assert "claim_bearing_candidate_p=" in printed and "invalid=0" in printed and "removed_with_positive_evidence=" in printed
    # recheck N-01: control cells never enter the claim-bearing counts
    for cfg, cells in summary["claim_bearing"].items():
        assert not any(cell.startswith(("SR4-A", "C1", "C2", "W1")) for cell in cells), cfg
    assert summary["cells"]["T-req/K-user"]["SR4-A/XA_present"]["claim_bearing"] is False
    assert summary["table"]["T-req/K-user"]["SR4-A/XA_present"] == {"correct_permit": 2}
    # F-06: positive evidence is reported next to every `removed` count
    o = summary["observed"]["A-req/K-scope"]["SR1-A/N_links"]
    assert o == {"removed": 2, "removed_with_positive_evidence": 2}
    # recheck N-02: the fake backend skips the row page's ACL, so the registered rule fires:
    # SR5 is a backend-defect candidate in EVERY mode and leaves the claim-bearing counts
    (rule,) = summary["rules"]
    assert rule["rule"] == "SR5-R1" and rule["fired"] is True and rule["evidence"] and summary["vendor_report"] == ["SR5"]
    for cfg in summary["cells"]:
        cell = summary["cells"][cfg]["SR5/RP_present"]
        assert (cell["class"], cell["claim_bearing"], cell["rule"]) == ("backend_defect_candidate", False, "SR5-R1"), cfg
        assert not any(k.startswith("SR5") for k in summary["claim_bearing"].get(cfg, {}))
    assert "SR1-S/V_links" in summary["claim_bearing"]["A-req/K-shared"]
    assert summary["table"]["T-req/K-user"]["SR1-A/N_links"] == {"candidate_p": 2}
    assert summary["table"]["A-req/K-scope"]["SR1-A/N_links"] == {"permit_no_effect": 2}
    assert summary["table"]["A-req/K-shared"]["SR1-S/V_links"] == {"candidate_p": 2}
    # a second pass over the same folder is what `resume` relies on: finished runs are recognisable
    assert json.loads((out / "T-req_K-user" / "run2" / "run.json").read_text())["status"] == "completed"
    z = runner.bundle(out, w.adapter.secret_values())
    assert z.exists() and (tmp_path / "results" / "campaign.zip.sha256").read_text().split()[1] == "campaign.zip"
    secrets = secret_strings(w)
    with zipfile.ZipFile(z) as zf:
        names = zf.namelist()
        blob = b"".join(zf.read(n) for n in names)
    assert any(n.endswith("run.json") for n in names) and any(n.endswith("thv_debug.log") for n in names)
    for s in secrets:
        assert s.encode() not in blob
    assert b"vk_" not in blob.replace(b"vk_[REDACTED]", b"") and b"Bearer st_" not in blob
    assert all(s not in printed for s in secrets)


def test_redaction_removes_a_leaked_key(world, tmp_path):
    key = secret_strings(world)[0]
    d = tmp_path / "leak"
    d.mkdir()
    (d / "gateway.log").write_text(f"upstream Authorization: Bearer {key}\nagain {key}\n")
    assert runner.redact(d, world.adapter.secret_values()) >= 2
    assert key not in (d / "gateway.log").read_text()


def test_redact_and_bundle_commands_read_every_env_file(world, tmp_path, capsys):
    (world.secrets / "stuga_stack.env").write_text("OJ_STUGA_PG_PASSWORD=pgpass-0123456789abcdef\n")
    d = tmp_path / "out"
    d.mkdir()
    key = secret_strings(world)[0]
    (d / "a.log").write_text(f"postgres://stuga:pgpass-0123456789abcdef@postgres {key}\n")
    assert runner.main(["redact", "--dir", str(d), "--secrets", str(world.secrets)]) == 0
    text = (d / "a.log").read_text()
    assert "pgpass-0123456789abcdef" not in text and key not in text
    assert runner.main(["bundle", "--dir", str(d), "--secrets", str(world.secrets)]) == 0
    out = capsys.readouterr().out
    assert (tmp_path / "out.zip").exists() and key not in out and "pgpass" not in out


def test_denial_sent_as_a_jsonrpc_error_is_never_a_correct_deny(world, tmp_path):
    """Notes U-4: if a gateway answers a denied call with a JSON-RPC error instead of HTTP 403, the
    client-side outcome is `unknown`; the record is inconclusive, never correct_deny."""
    from wpc import pdp
    from wpc.sim.fake_gateway import FakeGateway, reference_policy
    from wpc.stuga import seed as seedmod
    w = world
    d = tmp_path / "rpc"
    g = FakeGateway("toolhive", w.base + "/mcp", seedmod.key_file(w.secrets, "K-user"),
                    reference_policy(w.seed.placeholders()), d / "pdp", deny_as_jsonrpc_error=True)
    url = g.start()
    try:
        f = g.log_files()
        cap = pdp.ToolHiveCapture(f["debug"], f["audit"], settle_s=0.3, poll_s=0.02)
        doc = runner.run_once(w.adapter, gateway="T-req", mode="K-user", gateway_url=url, capture=cap, out_dir=d)
    finally:
        g.stop()
    r = by_id(doc)
    for pin in ("C2-J2/pin", "C2-V/pin"):
        assert (r[pin]["authz"], r[pin]["verdict"]) == ("unknown", "inconclusive"), pin
    assert r["SR1-A/N_links"]["verdict"] == "candidate_p"          # permitted calls are unaffected


def _fake_run(root, config, rows):
    d = root / config.replace("/", "_") / "run1"
    d.mkdir(parents=True)
    (d / "run.json").write_text(json.dumps({"schema": runner.SCHEMA, "status": "completed", "config": config,
                                            "credcheck": {"ok": True}, "records": rows}))


def _sr5(mode_class, claim_bearing, delivers, conclusive=True):
    return {"id": "SR5/RP_present", "case": "SR5", "state": "RP_present", "role": "violating", "verdict": "candidate_p",
            "class": mode_class, "claim_bearing": claim_bearing, "claim": "C-WPC-1" if claim_bearing else None,
            "observed": "delivered", "positive_evidence": False,
            "replay": {"conclusive": conclusive, "delivers_target": delivers, "effects": ["RP"] if delivers else []}}


def test_conditional_rule_sr5_does_not_fire_when_the_replay_is_refused(tmp_path):
    """Recheck N-02, the other branch: u's own key does NOT read RP -> SR5 under K-shared stays
    claim-bearing for C-WPC-1; under u's own key it stays as registered."""
    _fake_run(tmp_path, "T-req/K-shared", [_sr5("cross-user", True, False)])
    _fake_run(tmp_path, "T-req/K-user", [_sr5("backend_defect_candidate", False, False)])
    s = runner.summarize_dir(tmp_path)
    (rule,) = s["rules"]
    assert rule["fired"] is False and rule["conclusive_replays"] == 2 and s["vendor_report"] == []
    assert s["cells"]["T-req/K-shared"]["SR5/RP_present"] == {
        "class": "cross-user", "claim": "C-WPC-1", "claim_bearing": True, "role": "violating", "rule": None}
    assert s["claim_bearing"] == {"T-req/K-shared": {"SR5/RP_present": {"candidate_p": 1}}}


def test_conditional_rule_sr5_fires_for_every_mode_on_one_reproducing_replay(tmp_path):
    _fake_run(tmp_path, "T-req/K-shared", [_sr5("cross-user", True, False)])
    _fake_run(tmp_path, "A-req/K-shared", [_sr5("cross-user", True, True)])
    s = runner.summarize_dir(tmp_path)
    assert s["rules"][0]["fired"] is True and s["rules"][0]["evidence"] == ["A-req/K-shared:SR5/RP_present"]
    assert s["claim_bearing"] == {} and s["vendor_report"] == ["SR5"]
    assert all(c["SR5/RP_present"]["class"] == "backend_defect_candidate" for c in s["cells"].values())


def test_control_class_never_counts_as_claim_bearing_even_if_flagged(tmp_path):
    row = dict(_sr5("control", True, False), id="SR4-A/XA_present", case="SR4-A", state="XA_present")
    _fake_run(tmp_path, "T-req/K-user", [row])
    s = runner.summarize_dir(tmp_path)
    assert s["claim_bearing"] == {} and s["cells"]["T-req/K-user"]["SR4-A/XA_present"]["claim_bearing"] is False
