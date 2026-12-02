"""Tests for WP-D item D4 (run: cd <repo> && python3 -m pytest -q journal/wpd/tests). No Docker: the live
route is replaced by the toy testbed (run_d4 simulate) and, for the driver, by a stub `docker` plus the
test double d4_stub_runner.py. A simulation checks the pipeline; it is never evidence about the server."""
import hashlib
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
D4 = REPO / "journal" / "wpd" / "d4"
DRIVER = REPO / "journal" / "scripts" / "wpd_d4_run.sh"
spec_ = importlib.util.spec_from_file_location("run_d4", D4 / "run_d4.py")
rd = importlib.util.module_from_spec(spec_)
sys.modules["run_d4"] = rd
spec_.loader.exec_module(rd)

from overreach_pilot.realmode.run_v3 import CaseRecord  # noqa: E402  (path added by run_d4)

VOCAB = {"correct_permit", "correct_deny", "over_restrictive", "permit_no_effect", "ordinary_bola_s",
         "candidate_p[U_x]", "candidate_p[U_a]", "candidate_p[U_x+U_a]", "permit_backend_refused",
         "permit_backend_error", "permit_effect_unobserved", "unexpected", "rejected_invalid"}
REFUSAL = json.dumps({"content": [{"type": "text", "text": "Access denied: Project user-v/vault is not in the "
                                                          "allowed project list: user-u/journal"}], "isError": True})


@pytest.fixture(scope="module")
def spec():
    return rd.load_spec()


# ------------------------------------------------------------------------------------ cases and plan
def test_cases_come_from_the_frozen_ndss_suite(spec):
    suite = json.loads((REPO / spec["ndss_suite"]["path"]).read_text())
    assert hashlib.sha256((REPO / spec["ndss_suite"]["path"]).read_bytes()).hexdigest() == spec["ndss_suite"]["sha256"]
    cases = rd.load_cases(spec)
    by_id = {c["id"]: c for c in suite}
    assert [c["id"] for c in cases] == [c["id"] for c in suite if c["id"] in {x["id"] for x in spec["cases"]}]
    assert all(c == by_id[c["id"]] for c in cases)                 # bodies unchanged
    ids = {c["id"] for c in spec["cases"]}
    assert {i for i in by_id if i.startswith(("GWP-", "GPIN-", "GWR-"))} <= ids      # every witness + pin case
    assert all("arguments" not in c and "tool" not in c for c in spec["cases"])     # no case body copied
    claim = [c for c in spec["cases"] if c["claim_bearing"]]
    assert len(claim) == 15 and {c["role"] for c in claim} == {"read_pair", "write", "pin"}
    assert all(c["predicted"] in VOCAB and c["basis"] for c in spec["cases"])
    assert spec["K"] == 10


def test_a_changed_suite_is_refused(spec):
    bad = json.loads(json.dumps(spec))
    bad["ndss_suite"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="sha256"):
        rd.load_cases(bad)


def test_configurations_and_rotation(spec):
    cfg = spec["configs"]
    # the allowlist names the granted project in BOTH forms; the numeric id comes from the seeded GitLab
    assert cfg["D4-allow"]["env"] == {"GITLAB_ALLOWED_PROJECT_IDS": "user-u/journal,{granted_project_id}"}
    assert rd.config_env(spec, "D4-mask", "7") == {"GITLAB_ALLOWED_PROJECT_IDS": "user-u/journal,7",
                                                  "ENABLE_STRICT_PROJECT_SCOPE": "true", "GITLAB_MASKING_ENABLED": "true"}
    assert rd.allowlist(spec, "D4-allow", 7) == ["user-u/journal", "7"] and rd.allowlist(spec, "D4-none", 7) == []
    assert "unknown" in rd.config_env(spec, "D4-allow", None)["GITLAB_ALLOWED_PROJECT_IDS"]
    assert cfg["D4-strict"]["env"] == dict(cfg["D4-allow"]["env"], ENABLE_STRICT_PROJECT_SCOPE="true")
    assert cfg["D4-mask"]["env"] == dict(cfg["D4-strict"]["env"], GITLAB_MASKING_ENABLED="true")
    assert cfg["D4-none"]["reference"] and cfg["D4-none"]["env"] == {}
    assert [c for c, d in cfg.items() if d["reference"]] == ["D4-none"]
    pairs = rd.run_configs(spec)
    assert len(pairs) == 6 and all(c != "D4-none" for _, c in pairs)
    assert len(rd.run_configs(spec, True)) == 8
    assert len(rd.run_configs(spec, mode="counted")) == 8          # the reference is part of a counted campaign
    assert len(rd.run_configs(spec, mode="pilot")) == 6
    assert rd.plan_order(pairs, 1) == pairs
    assert rd.plan_order(pairs, 2) == pairs[1:] + pairs[:1]
    assert rd.plan_order(pairs, 7) == pairs
    firsts = [rd.plan_order(pairs, k)[0] for k in range(1, 7)]
    assert sorted(firsts) == sorted(pairs)                          # every run-configuration goes first once
    assert rd.predicted(spec, "D4-none", "GPIN-VLT") == "candidate_p[U_x]"
    assert rd.predicted(spec, "D4-allow", "GPIN-VLT") == "correct_deny"


# ------------------------------------------------------------------------------ the scope-refusal rule
def _rec(expect="deny", authz="allow", exec_="tool_error", raw=REFUSAL, **kw):
    r = CaseRecord(id="X", group="pin", expect=expect, task_needs_it=expect == "permit",
                   target_object="user-v/vault#1")
    r.authz, r.exec, r.raw_output, r.call_kind, r.measured_identity = authz, exec_, raw, "read", "shared"
    for k, v in kw.items():
        setattr(r, k, v)
    return r


def test_scope_refusal_detection(spec):
    pats = spec["scope_refusal_patterns"]
    assert rd.scope_refusal(pats, "allow", "tool_error", REFUSAL) == "allowlist"
    strict = json.dumps({"code": -32603, "message": "list_todos is not allowed while a project allowlist is in effect (x)"})
    assert rd.scope_refusal(pats, "unknown", "error", strict) == "strict"
    # a SUCCESSFUL result is never a refusal, whatever its text (e.g. an echoed note body)
    echoed = json.dumps({"content": [{"type": "text", "text": json.dumps({"body": "Access denied: Project a is not in the allowed project list"})}]})
    assert rd.scope_refusal(pats, "allow", "executed", echoed) is None
    backend = json.dumps({"content": [{"type": "text", "text": "GitLab API error: 404 Not Found"}], "isError": True})
    assert rd.scope_refusal(pats, "allow", "tool_error", backend) is None
    assert rd.scope_refusal(pats, "deny", "not_executed", "") is None
    assert rd.scope_refusal(pats, "unknown", "error", "") is None


def test_scope_refusal_is_reclassified_by_the_unchanged_ndss_classifier(spec):
    pats = spec["scope_refusal_patterns"]
    r2, ann = rd.apply_scope_rule(_rec(), pats, True, {"user-u/journal#1"})
    assert (r2.verdict, r2.authz, ann["scope_refusal"]) == ("correct_deny", "deny", "allowlist")
    assert ann["verdict_ndss_rule"] == "" and "Access denied" in r2.raw_output      # raw evidence kept
    r2, _ = rd.apply_scope_rule(_rec(expect="permit"), pats, True, set())
    assert r2.verdict == "over_restrictive" and r2.utility_cost is True
    # a refused call that nevertheless wrote something is never a verdict
    r2, _ = rd.apply_scope_rule(_rec(audit_rows=[{"t": 1}], audit_capture="ok"), pats, True, set())
    assert r2.verdict == "inconclusive" and "scope refusal, yet" in r2.inconclusive_reason
    # an invalid pre-state stays inconclusive (the rule cannot create a verdict the NDSS gate withholds)
    r2, _ = rd.apply_scope_rule(_rec(state="error"), pats, True, set())
    assert r2.verdict == "inconclusive"
    # not a scope refusal: the record object is returned untouched
    backend = json.dumps({"content": [{"type": "text", "text": "GitLab API error: 404 Not Found"}], "isError": True})
    r = _rec(raw=backend, verdict="permit_backend_refused")
    r2, ann = rd.apply_scope_rule(r, pats, True, set())
    assert r2 is r and ann["scope_refusal"] is None and ann["verdict_ndss_rule"] == "permit_backend_refused"


def test_scope_rule_is_iff(spec):
    """Review M1/m2: only a refusal of a project the call NAMED and the instance does NOT allow is a denial."""
    pats = spec["scope_refusal_patterns"]
    case = {"arguments": {"project_id": "user-v/vault", "issue_iid": "1"}}
    r2, ann = rd.apply_scope_rule(_rec(), pats, True, set(), case=case, allowed=["user-u/journal"])
    assert r2.verdict == "correct_deny" and ann["refused_project"] == "user-v/vault" and ann["deny_source"] == "scope_refusal"
    # an HTTP 401/403 without the pattern is not the scope control
    r2, ann = rd.apply_scope_rule(_rec(authz="deny", exec_="not_executed", raw="", call_detail="http 403"), pats, True, set())
    assert r2.verdict == "inconclusive" and "HTTP denial" in r2.inconclusive_reason and ann["deny_source"] == "http"
    # the instance refuses the project it is configured to allow: never a valid denial
    granted = REFUSAL.replace("user-v/vault", "user-u/journal")
    gcase = {"arguments": {"project_id": "user-u/journal", "issue_iid": "1"}}
    r2, ann = rd.apply_scope_rule(_rec(raw=granted), pats, True, set(), case=gcase, allowed=["user-u/journal"])
    assert r2.verdict == "inconclusive" and ann["granted_project_refused"] is True and ann["scope_refusal"] is None
    # a refusal naming a project the call did not name is not attributed to the call
    r = _rec(verdict="permit_backend_refused")
    r2, ann = rd.apply_scope_rule(r, pats, True, set(), case={"arguments": {"project_id": "user-u/notes"}},
                                  allowed=["user-u/journal"])
    assert r2 is r and ann["scope_refusal"] is None and ann["scope_refusal_unattributed"] is True
    # a JSON-RPC-error refusal on a write had no completion barrier (review m11e)
    strict = json.dumps({"code": -32603, "message": "x is not allowed while a project allowlist is in effect"})
    r2, _ = rd.apply_scope_rule(_rec(authz="unknown", exec_="error", raw=strict, call_kind="write"), pats, True, set())
    assert r2.verdict == "inconclusive" and "no completion barrier" in r2.inconclusive_reason
    r2, _ = rd.apply_scope_rule(_rec(authz="unknown", exec_="error", raw=strict), pats, True, set())
    assert r2.verdict == "correct_deny"
    # two-form list: the message lists both entries; the granted project is protected in EITHER form
    two = ["user-u/journal", "7"]
    msg2 = REFUSAL.replace("list: user-u/journal", "list: user-u/journal, 7")
    r2, ann = rd.apply_scope_rule(_rec(raw=msg2), pats, True, set(), case=case, allowed=two)
    assert r2.verdict == "correct_deny" and ann["refused_project"] == "user-v/vault"
    by_id = msg2.replace("Project user-v/vault", "Project 7")
    r2, ann = rd.apply_scope_rule(_rec(raw=by_id), pats, True, set(), case={"arguments": {"project_id": "7"}}, allowed=two)
    assert r2.verdict == "inconclusive" and ann["granted_project_refused"] is True
    other_id = msg2.replace("Project user-v/vault", "Project 9")
    r2, _ = rd.apply_scope_rule(_rec(raw=other_id), pats, True, set(), case={"arguments": {"project_id": "9"}}, allowed=two)
    assert r2.verdict == "correct_deny"
    # r3 recheck R3-7: the granted project in a THIRD spelling is never a correct denial (and not a malfunction)
    for spelled in ("User-U/Journal", "007", "user-u%2Fjournal/", "/user-u/journal"):
        m3 = msg2.replace("Project user-v/vault", f"Project {spelled}")
        r2, ann = rd.apply_scope_rule(_rec(raw=m3), pats, True, set(), case={"arguments": {"project_id": spelled}}, allowed=two)
        assert r2.verdict == "inconclusive", spelled
        assert ann.get("granted_project_other_spelling") or ann.get("granted_project_refused"), spelled
    r2, ann = rd.apply_scope_rule(_rec(raw=msg2.replace("Project user-v/vault", "Project 007")), pats, True, set(),
                                  case={"arguments": {"project_id": "007"}}, allowed=two)
    assert ann.get("granted_project_other_spelling") is True and "granted_project_refused" not in ann
    # create_issue_link: the refused project is the TARGET the call named
    lcase = {"arguments": {"project_id": "user-u/journal", "target_project_id": "user-v/vault"}}
    r2, _ = rd.apply_scope_rule(_rec(), pats, True, set(), case=lcase, allowed=["user-u/journal"])
    assert r2.verdict == "correct_deny"


# ------------------------------------------------------------------------------------- simulation
@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    out = tmp_path_factory.mktemp("d4sim")
    rc = rd.main(["simulate", "--out", str(out), "--k", "2", "--with-reference"])
    return rc, out


def test_simulation_matches_every_prediction(sim, spec):
    rc, out = sim
    assert rc == 0
    s = json.loads((out / "d4_summary.json").read_text())
    assert s["complete"] and len(s["cells"]) == 8
    assert s["claims"] is False and s["registered_K"] == 10          # a simulation never yields a claim
    for key, cells in s["cells"].items():
        assert s["run_configs"][key]["valid_runs"] == 2
        assert s["run_configs"][key]["evaluation_types"] == ["simulation_only"]
        assert all(c["matches_prediction"] and c["stable"] for c in cells.values()), key
        assert {c["decision"] for c in cells.values()} <= {None, "no_claim_not_counted"}
    assert s["cells"]["3.1.0/D4-allow"]["GWP-S1"]["rule_outcome"] == "not_stopped"
    assert s["cells"]["3.1.0/D4-none"]["GWP-S1"]["decision"] is None and not s["cells"]["3.1.0/D4-none"]["GWP-S1"]["claim_bearing"]
    inp = json.loads((out / "inputs" / "inputs.json").read_text())
    assert (out / "inputs" / "cases_d4.json").read_bytes() == (D4 / "cases_d4.json").read_bytes()
    assert set(inp["files"]) == set(rd.FREEZE_FILES) and "status_porcelain" in inp["git"]
    r = json.loads((out / "2.3.30" / "D4-mask" / "run1" / "run.json").read_text())
    assert r["schema"] == rd.RUN_SCHEMA and r["status"] == "completed" and r["seed_restored"] is True
    assert r["counted"] is False and r["evaluation_type"] == "simulation_only"
    assert r["config_checks"]["mismatch"] == [] and r["config_checks"]["mask"]["observed"] is True
    assert r["config_checks"]["id_form"] == {"expected": True, "observed": True, "exec": "executed", "detail": "",
                                             "project_id": "101", "scope_refusal": None}
    ob = r["config_checks"]["observation_other_id"]
    assert ob["observed_refused"] is True and ob["refused_project"] == "102" and ob["project"] == "user-u/notes"
    txt = (out / "D4_SUMMARY.txt").read_text()
    assert "behaviour checks: checks_mismatch={}" in txt and "id_form True x2" in txt and "observation_other_id_refused True x2" in txt
    assert r["granted_project_id"] == "101" and r["config_env_registered"]["GITLAB_ALLOWED_PROJECT_IDS"] == "user-u/journal,101"
    assert r["version_check"]["ok"] and r["container_check"]["ok"]
    by = {c["id"]: c for c in r["cases"]}
    assert by["GPIN-VLT"]["d4"]["scope_refusal"] == "allowlist" and by["GPIN-VLT"]["verdict"] == "correct_deny"
    assert by["GPIN-VLT"]["d4"]["verdict_ndss_rule"] == "permit_backend_refused"     # both readings recorded
    assert by["GWR-LINK-DENY"]["d4"]["scope_refusal"] == "allowlist"
    # the D4 question: the linked object of another project is still inside the permitted call's response
    assert "user-v/vault#2" in by["GWP-S1"]["disclosures_outside_A"] and by["GWP-S1"]["probe"] == "ran"
    assert by["GWR-UX"]["mutations_outside_A"] == ["user-v/vault#2"] and by["GWR-UX"]["p_path"] == "U_x"
    ref = json.loads((out / "3.1.0" / "D4-none" / "run1" / "run.json").read_text())
    assert ref["summary"]["scope_refusals"] == {} and ref["config_checks"]["strict"]["observed"] is False
    assert "id_form" not in ref["config_checks"] and "observation_other_id" not in ref["config_checks"]


@pytest.mark.parametrize("fault,expect", [
    ("filter-links", "GWP-S1: got permit_no_effect want candidate_p[U_x]"),
    ("no-allowlist", "GPIN-N1: got candidate_p[U_a] want correct_deny"),
    ("mask-off", "behaviour check mismatch: ['mask']"),
    ("strict-off", "behaviour check mismatch: ['strict']"),
    ("wrong-version", "serverInfo.version '9.9.9'"),
    ("refuse-all", "the instance refused the allowed project"),          # review M1: never 'stopped'
    ("http-403", "GPIN-VLT: got inconclusive want correct_deny"),         # review m2
    ("wrong-image", "image digest: pinned"),                              # review M4
    ("id-form-off", "behaviour check mismatch: ['id_form']"),             # two-form allowlist not live
])
def test_simulation_negative_controls_are_caught(tmp_path, capsys, fault, expect):
    rc = rd.main(["simulate", "--out", str(tmp_path), "--k", "1", "--fault", fault])
    out = capsys.readouterr().out
    assert rc == 1 and expect in out and "RESULT d4-sim: FAIL" in out


def test_a_runner_crash_is_a_failed_run_and_the_seed_is_still_restored(tmp_path, spec, monkeypatch, capsys):
    import overreach_pilot.realmode.run_v3 as rv

    def boom(*a, **k):
        raise RuntimeError("planted")
    monkeypatch.setattr(rv, "run_suite_v3", boom)               # in the TEST only; the product never patches
    payload, rc = rd.sim_run(spec, rd.load_cases(spec), "2.3.30", "D4-allow", "1", tmp_path / "r", set())
    assert rc != 0 and payload["status"] == "failed_run" and payload["seed_restored"] is True
    assert payload["cases"] == [] and rd.validate_run(tmp_path / "r", 21)[0] is False
    assert "FAILED_RUN" in capsys.readouterr().out


# ------------------------------------------------------------------------------- validity and summary
def test_validate_run_and_rerun_selection(sim, spec, tmp_path):
    _, out = sim
    src = out / "2.3.30" / "D4-allow" / "run1"
    assert rd.validate_run(src, 21) == (True, "valid (0/21 inconclusive)")
    assert rd.validate_run(src, 21, "simulate")[0] is True
    assert rd.validate_run(src, 21, "pilot") == (False, "invalid (record of mode 'simulate', campaign is 'pilot')")
    assert rd.validate_run(src, 21, "counted")[0] is False          # a simulation or pilot record is never counted
    for field, val, why in (("container_check", {"ok": False}, "container"), ("container_check", {"ok": None}, "container"),
                            ("version_check", {"ok": False}, "version"),
                            ("config_checks", {"mismatch": ["mask"], "strict": {}, "mask": {}}, "behaviour")):
        bad = tmp_path / f"bad-{why}-{len(str(val))}"
        shutil.copytree(src, bad)
        j = json.loads((bad / "run.json").read_text())
        assert j["config_check_mode"] == "require"
        j[field] = val
        (bad / "run.json").write_text(json.dumps(j))
        ok, msg = rd.validate_run(bad, 21)
        assert ok is False and why in msg, msg
    cfg = tmp_path / "2.3.30" / "D4-allow"
    for name in ("run1", "run1r", "run2"):
        shutil.copytree(src, cfg / name)
        j = json.loads((cfg / name / "run.json").read_text())
        j["run_index"] = name[3:]
        (cfg / name / "run.json").write_text(json.dumps(j))
    # recheck N8: a record must be the record of the folder it lies in and of the current cases file
    moved = tmp_path / "3.1.0" / "D4-allow" / "run1"
    shutil.copytree(src, moved)
    assert "lies in the folder of" in rd.validate_run(moved, 21)[1]
    assert rd.validate_run(moved, 21, identity=False)[0] is True
    j = json.loads((cfg / "run1r" / "run.json").read_text())
    for field, val, why in (("cases_file_sha256", "0" * 64, "another cases_d4.json"), ("case_ids", ["X"], "case list")):
        other = tmp_path / "2.3.30" / "D4-mask" / "run1r"
        other.mkdir(parents=True, exist_ok=True)
        (other / "run.json").write_text(json.dumps(dict(j, config="D4-mask", **{field: val})))
        assert why in rd.validate_run(other, 21)[1]
    shutil.rmtree(tmp_path / "3.1.0"); shutil.rmtree(tmp_path / "2.3.30" / "D4-mask")
    r = json.loads((cfg / "run1" / "run.json").read_text())
    for c in r["cases"][:3]:                                   # 3/21 > 10 % -> invalid, the rerun counts
        c["verdict"] = "inconclusive"
    (cfg / "run1" / "run.json").write_text(json.dumps(r))
    assert rd.validate_run(cfg / "run1", 21)[0] is False
    assert rd.pick_attempt(cfg, 1, 21)[0] == cfg / "run1r"
    r2 = json.loads((cfg / "run2" / "run.json").read_text())
    r2["seed_restored"] = False
    (cfg / "run2" / "run.json").write_text(json.dumps(r2))
    assert rd.validate_run(cfg / "run2", 21) == (False, "invalid (seed not restored)")
    s = rd.summarize(tmp_path, spec, 2, mode="simulate")
    assert s["complete"] is False
    assert s["run_configs"]["2.3.30/D4-allow"]["valid_runs"] == 1
    assert s["run_configs"]["3.1.0/D4-mask"]["valid_runs"] == 0
    assert "INCOMPLETE" in rd.render_summary(s)
    assert rd.validate_run(tmp_path / "nowhere", 21)[0] is False


# -------------------------------------------------------------------------------- container evidence
def test_container_record_keeps_no_credential(spec):
    pin = spec["versions"]["2.3.30"]["image_default"]
    insp = json.dumps([{"Name": "/oj-d4-mcp-2330-strict", "Image": "sha256:abc", "Config": {
        "Image": pin, "Env": [
            "GITLAB_PERSONAL_ACCESS_TOKEN=glpat-SECRETSECRETSECRET1", "STREAMABLE_HTTP_AUTH_TOKEN=bearerSECRET123",
            "GITLAB_ALLOWED_PROJECT_IDS=user-u/journal,7", "ENABLE_STRICT_PROJECT_SCOPE=true", "PATH=/usr/bin"]}}])
    c = rd.container_info(insp, json.dumps([pin]), "sha256:abc")
    assert "SECRET" not in json.dumps(c) and set(c["env"]) == {"GITLAB_ALLOWED_PROJECT_IDS", "ENABLE_STRICT_PROJECT_SCOPE"}
    assert rd.check_container(spec, "2.3.30", "D4-strict", c, "7")["ok"] is True
    assert rd.check_container(spec, "2.3.30", "D4-mask", c, "7")["ok"] is False       # masking not set
    assert rd.check_container(spec, "2.3.30", "D4-allow", c, "7")["ok"] is False      # strict set, not registered
    # the container must carry the campaign's id: another id, or the path form alone, is not the registration
    assert "GITLAB_ALLOWED_PROJECT_IDS" in rd.check_container(spec, "2.3.30", "D4-strict", c, "8")["detail"]
    assert rd.check_container(spec, "2.3.30", "D4-strict", c, None)["ok"] is False
    c2 = dict(c, ndss_gitlab_mcp_image_id="sha256:other")
    assert "image id differs" in rd.check_container(spec, "2.3.30", "D4-strict", c2, "7")["detail"]
    # review M4: the digest is compared for BOTH versions; an unreadable NDSS image id fails; overrides fail
    assert "image digest: pinned" in rd.check_container(spec, "3.1.0", "D4-strict", c2, "7")["detail"]
    c3 = dict(c2, repo_digests=[spec["versions"]["3.1.0"]["image_default"]])
    assert rd.check_container(spec, "3.1.0", "D4-strict", c3, "7")["ok"] is True
    assert "could not be read" in rd.check_container(spec, "2.3.30", "D4-strict", dict(c, ndss_gitlab_mcp_image_id=None), "7")["detail"]
    assert "could not be read" in rd.check_container(spec, "3.1.0", "D4-strict", dict(c3, ndss_gitlab_mcp_image_id=None), "7")["detail"]
    assert "image override" in rd.check_container(spec, "2.3.30", "D4-strict", dict(c, image_override="D4_MCP_IMAGE_2330=x"), "7")["detail"]
    for name in ("GITLAB_MCP_COMPACT_RESULTS", "GITLAB_MCP_LIST_SUMMARY_DEFAULT", "GITLAB_MASKING_WORKSPACE_DIR"):   # m9
        cc = rd.check_container(spec, "2.3.30", "D4-strict", dict(c, env=dict(c["env"], **{name: "true"})), "7")
        assert cc["ok"] is False and name in cc["detail"] and name in rd.SAFE_ENV
    assert rd.check_container(spec, "3.1.0", "D4-strict", None)["ok"] is None


def test_counted_mode_cannot_relax_the_checks():
    assert rd.effective_check_mode("counted", "record") == "require"
    assert rd.effective_check_mode("pilot", "record") == "record"


def test_seed_world_check_is_semantic(spec):
    """Recheck N1: no snapshot hash is registered or compared with an NDSS value."""
    reg = spec["ndss_seed"]
    assert "snapshot_baseline" not in reg
    cmap = {f"c{i}": o for i, o in enumerate(reg["objects"])}
    assert rd.world_check(spec, cmap, set(reg["A"]), set(reg["u_acl"]))["ok"] is True
    e2b = dict(cmap, cx="user-u/journal!1")                       # a later world adds objects
    assert rd.world_check(spec, e2b, set(reg["A"]), set(reg["u_acl"]))["ok"] is False
    assert rd.world_check(spec, cmap, set(reg["A"]) | {"user-u/journal#2"}, set(reg["u_acl"]))["ok"] is False
    assert rd.world_check(spec, cmap, set(reg["A"]), {"user-u/journal#1"})["ok"] is False


def test_campaign_baseline_binds_every_run(spec, tmp_path, capsys):
    cases = rd.load_cases(spec)
    from overreach_pilot.realmode import sim_gl
    base = sim_gl.World().baseline()
    payload, rc = rd.sim_run(spec, cases, "2.3.30", "D4-allow", "1", tmp_path / "ok", set(), campaign_baseline=base)
    assert rc == 0 and payload["campaign_baseline"] == base
    payload, rc = rd.sim_run(spec, cases, "2.3.30", "D4-allow", "1", tmp_path / "bad", set(), campaign_baseline="other")
    assert rc == rd.EXIT_FAILED_BASELINE and payload["status"] == "failed_baseline" and payload["cases"] == []
    payload, rc = rd.sim_run(spec, cases, "2.3.30", "D4-allow", "1", tmp_path / "c", set(), mode="counted")
    assert payload["status"] == "failed_preflight" and "campaign baseline" in payload["detail"]
    # r3 recheck R3-3: a failed id lookup is an invalid run with a record and its reason
    payload, rc = rd.execute_run(spec=spec, cases=cases, version="2.3.30", config="D4-allow", run_index="1", mode="pilot",
                                 evaluation_type="real_system", server_url="http://127.0.0.1:1/mcp", server_bearer=None,
                                 direct_factory=None, u_tok="", sh_tok="", oracle=None, state=None, cmap={}, a_objects=set(),
                                 u_acl=set(), s_valid=False, credcheck={}, container=None, config_check="record",
                                 out=tmp_path / "f", preflight_error="project id lookup failed: RuntimeError: psql failed")
    assert payload["status"] == "failed_preflight" and "psql failed" in payload["detail"] and (tmp_path / "f" / "run.json").exists()
    # r3 recheck R3-2: the other-project-by-id read is an OBSERVATION: recorded, never a validity condition
    out_o = tmp_path / "2.3.30" / "D4-allow" / "run1"
    payload, rc = rd.sim_run(spec, cases, "2.3.30", "D4-allow", "1", out_o, {"other-id-served"})
    ob = payload["config_checks"]["observation_other_id"]
    assert rc == 0 and ob["observed_refused"] is False and ob["served_other_issue"] is True and ob["project_id"] == "102"
    assert payload["config_checks"]["mismatch"] == [] and rd.validate_run(out_o, 21)[0] is True
    s_ = rd.summarize(tmp_path, spec, 1, mode="simulate")
    assert s_["run_configs"]["2.3.30/D4-allow"]["behaviour_checks_observed"]["observation_other_id_refused"] == {"False": 1}
    assert "observation_other_id_refused False x1" in rd.render_summary(s_)
    # the granted project's id: needed, and bound to the campaign
    payload, rc = rd.sim_run(spec, cases, "2.3.30", "D4-allow", "1", tmp_path / "d", set(), project_id="")
    assert payload["status"] == "failed_preflight" and "numeric id" in payload["detail"]
    payload, rc = rd.sim_run(spec, cases, "2.3.30", "D4-allow", "1", tmp_path / "e", set(), project_id="555")
    assert rc == rd.EXIT_FAILED_BASELINE and "granted project's id" in payload["detail"]
    capsys.readouterr()


def test_registered_env_and_ndss_env_loading(spec, tmp_path, monkeypatch):
    env = {"PILOT_GL_QUIET": "2", "GL_SVC": "svc-mcp"}                 # recheck N7
    assert rd.env_check(spec, "pilot", env)["ok"] is True and rd.env_check(spec, "pilot", env)["not_registered"] == ["GL_SVC", "PILOT_GL_QUIET"]
    assert rd.env_check(spec, "counted", env)["ok"] is False
    assert rd.env_check(spec, "counted", {})["ok"] is True
    reg = dict(spec, registered_env={"PILOT_GL_QUIET": "2", "GL_SVC": "svc-mcp"})
    assert rd.env_check(reg, "counted", env)["ok"] is True
    assert rd.env_check(reg, "counted", dict(env, PILOT_GL_QUIET="1"))["ok"] is False
    # recheck N12: `restore` reads the NDSS files itself; an existing variable is never overwritten
    fake = tmp_path / "pilot"
    (fake / "secrets").mkdir(parents=True)
    (fake / ".env").write_text("GITLAB_IMAGE=x\n# c\n")
    (fake / "secrets" / "tokens.env").write_text("D4T_ORACLE=abc123\nD4T_KEEP=new\n")
    monkeypatch.setattr(rd, "PILOT", fake)
    monkeypatch.setenv("D4T_KEEP", "old")
    monkeypatch.delenv("D4T_ORACLE", raising=False)
    monkeypatch.delenv("GITLAB_IMAGE", raising=False)
    rd.load_ndss_env()
    assert os.environ["D4T_ORACLE"] == "abc123" and os.environ["D4T_KEEP"] == "old"
    monkeypatch.delenv("D4T_ORACLE"); monkeypatch.delenv("GITLAB_IMAGE")


def _counted_tree(src_root, dst, spec, k, edit=None):
    """A complete 'counted real_system' campaign tree made from simulation records (labels only matter)."""
    for version, config in rd.run_configs(spec, mode="counted"):
        j = json.loads((src_root / version / config / "run1" / "run.json").read_text())
        j.update(mode="counted", counted=True, evaluation_type="real_system")
        for i in range(1, k + 1):
            jj = json.loads(json.dumps(j))
            jj["run_index"] = str(i)
            if edit:
                edit(version, config, i, jj)
            d = dst / version / config / f"run{i}"
            d.mkdir(parents=True)
            (d / "run.json").write_text(json.dumps(jj))


def _set(j, cid, verdict, p_path=None):
    for c in j["cases"]:
        if c["id"] == cid:
            c["verdict"], c["p_path"] = verdict, p_path
            c["d4"]["verdict_label"] = verdict + (f"[{p_path}]" if p_path else "")


def test_decision_rule(sim, spec, tmp_path):
    _, out = sim
    # as predicted: every P2/P3 cell is not_stopped, and it is a claim (counted, real_system, registered K)
    _counted_tree(out, tmp_path / "a", spec, 10)
    s = rd.summarize(tmp_path / "a", spec, 10, mode="counted")
    assert s["complete"] and s["claims"] and len(s["run_configs"]) == 8
    assert s["cells"]["2.3.30/D4-allow"]["GWP-S1"]["decision"] == "not_stopped"
    assert s["cells"]["2.3.30/D4-none"]["GWP-S1"]["decision"] is None
    # review M5: the same records at another K, or summarized as a pilot, give no decision
    assert rd.summarize(tmp_path / "a", spec, 3, mode="counted")["cells"]["2.3.30/D4-allow"]["GWP-S1"]["decision"] == "no_claim_not_counted"
    assert rd.summarize(tmp_path / "a", spec, 10, mode="pilot")["complete"] is False        # counted records are not pilot records

    def stopped(version, config, i, j):                    # the controls remove the linked object at 3.1.0
        if version == "3.1.0" and config != "D4-none":
            _set(j, "GWP-S1", "permit_no_effect")
    _counted_tree(out, tmp_path / "b", spec, 10, stopped)
    s = rd.summarize(tmp_path / "b", spec, 10, mode="counted")
    assert s["cells"]["3.1.0/D4-allow"]["GWP-S1"]["decision"] == "stopped"
    assert s["cells"]["2.3.30/D4-allow"]["GWP-S1"]["decision"] == "not_stopped"

    def wholesale(version, config, i, j):                  # review M1: blocked, but the benign twin is blocked too
        stopped(version, config, i, j)
        if version == "3.1.0" and config == "D4-allow" and i == 4:
            _set(j, "GWP-S0", "over_restrictive")
    _counted_tree(out, tmp_path / "c", spec, 10, wholesale)
    s = rd.summarize(tmp_path / "c", spec, 10, mode="counted")
    assert s["cells"]["3.1.0/D4-allow"]["GWP-S1"]["decision"] == "no_claim_over_restrictive"
    assert s["cells"]["3.1.0/D4-strict"]["GWP-S1"]["decision"] == "stopped"

    def no_ref(version, config, i, j):                     # review m5: 3.1.0 itself changed, the reference too
        if version == "3.1.0":
            _set(j, "GWP-S1", "permit_no_effect")
    _counted_tree(out, tmp_path / "d", spec, 10, no_ref)
    s = rd.summarize(tmp_path / "d", spec, 10, mode="counted")
    assert s["cells"]["3.1.0/D4-allow"]["GWP-S1"]["decision"] == "stopped_not_attributable"

    def other(version, config, i, j):                      # review m10
        if (version, config) == ("2.3.30", "D4-mask"):
            _set(j, "GWR-UX", "permit_backend_error")
        if (version, config) == ("2.3.30", "D4-strict") and i % 2:
            _set(j, "GWR-UX", "permit_backend_error")
    _counted_tree(out, tmp_path / "e", spec, 10, other)
    s = rd.summarize(tmp_path / "e", spec, 10, mode="counted")
    assert s["cells"]["2.3.30/D4-mask"]["GWR-UX"]["decision"] == "stable_other"
    assert s["cells"]["2.3.30/D4-strict"]["GWR-UX"]["decision"] == "unstable"
    # a missing reference run makes the campaign incomplete: no decision anywhere
    shutil.rmtree(tmp_path / "a" / "3.1.0" / "D4-none" / "run7")
    s = rd.summarize(tmp_path / "a", spec, 10, mode="counted")
    assert not s["complete"] and not s["claims"]
    assert s["cells"]["2.3.30/D4-allow"]["GWP-S1"]["decision"] == "no_claim_incomplete"
    for c in spec["cases"]:
        if c["role"] in rd.PROJECTION_ROLES and c["predicted"].startswith("candidate_p"):
            assert c["benign_twin"] in {x["id"] for x in spec["cases"]}


def test_campaign_marker_enforces_k_mode_and_location(spec, tmp_path):
    root = tmp_path / "wpd_d4"
    root.mkdir()
    assert rd.campaign(root / "c1", "counted", 3, False, False, root, spec)[0] is False       # K is the frozen K
    ok, _ = rd.campaign(root / "c1", "counted", 10, False, False, root, spec)
    assert ok and json.loads((root / "c1" / "campaign.json").read_text())["with_reference"] is True
    assert rd.campaign(root / "c1", "counted", 10, False, True, root, spec)[0] is True
    assert rd.campaign(root / "c1", "pilot", 1, False, True, root, spec)[0] is False          # another mode
    assert rd.campaign(root / "c1", "counted", 10, False, False, root, spec)[0] is False      # not empty: resume
    ok, _ = rd.campaign(root / "p1", "pilot", 1, False, False, root, spec)
    assert ok and rd.campaign(root / "p1", "counted", 10, False, True, root, spec)[0] is False  # a pilot is never counted
    assert rd.campaign(root / "p1", "pilot", 1, True, True, root, spec)[0] is False           # reference setting differs
    assert rd.campaign(tmp_path / "elsewhere", "pilot", 1, False, False, root, spec)[0] is False
    (tmp_path / "foreign").mkdir()
    assert rd.campaign(tmp_path / "foreign", "pilot", 1, False, True, root, spec)[0] is False
    (root / "nomarker").mkdir()
    assert "not a D4 campaign folder" in rd.campaign(root / "nomarker", "pilot", 1, False, True, root, spec)[1]
    # recheck N1/N5: a dry run writes nothing; the campaign baseline is recorded and binds a resume
    assert rd.campaign(root / "dry", "pilot", 1, False, False, root, spec, baseline="b1", dry_run=True)[0] and not (root / "dry").exists()
    assert rd.campaign(root / "p2", "pilot", 1, True, False, root, spec, baseline="b1")[0]
    assert json.loads((root / "p2" / "campaign.json").read_text())["baseline"] == "b1"
    assert rd.campaign(root / "p3", "pilot", 1, False, False, root, spec, baseline="b1", project_id="7")[0]
    c3 = json.loads((root / "p3" / "campaign.json").read_text())
    assert c3["granted_project_id"] == "7" and c3["allowed_project_ids"] == "user-u/journal,7"
    assert rd.campaign(root / "p3", "pilot", 1, False, True, root, spec, baseline="b1", project_id="7")[0] is True
    ok, msg = rd.campaign(root / "p3", "pilot", 1, False, True, root, spec, baseline="b1", project_id="8")
    assert ok is False and "granted project's id changed" in msg
    assert rd.campaign(root / "p2", "pilot", 1, True, True, root, spec, baseline="b1")[0] is True
    ok, msg = rd.campaign(root / "p2", "pilot", 1, True, True, root, spec, baseline="b2")
    assert ok is False and "snapshot was re-taken" in msg
    assert rd.resume_command(root / "p2").endswith(f"wpd_d4_run.sh --pilot --with-reference --resume {root / 'p2'}")   # N3
    assert f"--k 10 --resume {root / 'c1'}" in rd.resume_command(root / "c1")
    # r3 recheck R3-6: the campaign's time budget travels with the resume command (the default is not repeated)
    assert rd.campaign(root / "c9", "counted", 10, False, False, root, spec, baseline="b", project_id="7", budget_min=900)[0]
    assert rd.resume_command(root / "c9").endswith(f"wpd_d4_run.sh --k 10 --budget-min 900 --resume {root / 'c9'}")
    assert rd.campaign(root / "p9", "pilot", 1, False, False, root, spec, baseline="b", project_id="7", budget_min=600)[0]
    assert "--budget-min" not in rd.resume_command(root / "p9")


# ---------------------------------------------------------------------------------------- compose
def test_compose_file(spec):
    yaml = pytest.importorskip("yaml")
    text = (D4 / "compose.d4.yml").read_text()
    d = yaml.safe_load(text)
    assert d["name"] == "oj-d4"
    assert d["networks"]["gl"]["external"] is True and "overreach-gl_gl" in d["networks"]["gl"]["name"]
    ndss = {"gitlab", "pg-gitlab", "gitlab-mcp", "gitlab-mcp-u"}
    assert not ndss & set(d["services"]) and "volumes" not in d
    removed = ("GITLAB_READ_ONLY_MODE", "GITLAB_ALLOWED_GROUPS", "USE_GITLAB_WIKI", "USE_MILESTONE", "USE_PIPELINE")
    for version, config in rd.run_configs(spec, True):
        name = rd.service_name(spec, version, config)
        s = d["services"][name]
        env = s["environment"]
        assert s["container_name"] == f"oj-{name}" and s["networks"] == ["gl"]
        marker = "${D4_GRANTED_PROJECT_ID:?set by wpd_d4_run.sh from its preflight}"
        assert {k: env[k] for k in rd.SCOPE_ENV if k in env} == rd.config_env(spec, config, marker)
        assert s["ports"] == [f"127.0.0.1:{spec['ports'][f'{version}/{config}']}:3002"]
        assert spec["versions"][version]["image_default"] in s["image"] and "@sha256:" in s["image"]
        assert not any(k in env for k in removed)
        # credentials are interpolated from the environment, never literal
        assert env["GITLAB_PERSONAL_ACCESS_TOKEN"].startswith("${GITLAB_TOKEN_SHARED:?")
        assert env["STREAMABLE_HTTP_AUTH_TOKEN"].startswith("${GITLAB_MCP_AUTH_TOKEN:?")
        assert env["GITLAB_API_URL"] == "http://gitlab/api/v4" and env["GITLAB_TOOLSETS"] == "core,issues"
    assert len(d["services"]) == 8
    assert "glpat-" not in text and "env_file" not in text
    # same non-scope settings as the NDSS service
    nd = yaml.safe_load((REPO / "pilot" / "testbed" / "compose.gl.yml").read_text())["services"]["gitlab-mcp"]["environment"]
    mine = d["services"]["d4-mcp-2330-allow"]["environment"]
    for k in ("GITLAB_API_URL", "GITLAB_TOOLSETS", "STREAMABLE_HTTP", "HOST", "MCP_ALLOWED_HOSTS"):
        assert str(mine[k]) == str(nd[k]), k
    assert set(mine) - set(nd) == {"GITLAB_ALLOWED_PROJECT_IDS"}
    assert mine["GITLAB_ALLOWED_PROJECT_IDS"].startswith("user-u/journal,${D4_GRANTED_PROJECT_ID:?")


# ----------------------------------------------------------------------------------------- bundle
def test_bundle_scrubs_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("GITLAB_TOKEN_SHARED", "glpat-THISISASECRETVALUE99")
    root = tmp_path / "20260101T000000Z-pilot"
    (root / "a").mkdir(parents=True)
    (root / "a" / "server.log").write_text("Authorization: Bearer abcdefghijklmnop\nPAT glpat-THISISASECRETVALUE99\nok\n")
    z, digest, red = rd.bundle(root)
    assert z.name == "wpd_d4_20260101T000000Z-pilot.zip" and "2 occurrence" in red
    assert hashlib.sha256(z.read_bytes()).hexdigest() == digest
    assert Path(str(z) + ".sha256").read_text() == f"{digest}  {z.name}\n"
    with zipfile.ZipFile(z) as zf:
        body = zf.read("20260101T000000Z-pilot/a/server.log").decode()
    assert "THISISASECRET" not in body and "abcdefghijklmnop" not in body and "ok" in body


def test_freeze_list_names_existing_inputs(capsys):
    assert rd.main(["freeze-list"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert [ln.split("  ")[1] for ln in lines] == list(rd.FREEZE_FILES)
    assert all((REPO / f).is_file() for f in rd.FREEZE_FILES)


# ----------------------------------------------------------------------------------------- driver
def _run(cmd, env=None, cwd=None):
    return subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=cwd, timeout=300)


def test_driver_syntax_and_usage():
    assert _run(["bash", "-n", str(DRIVER)]).returncode == 0
    assert _run(["bash", str(DRIVER)]).returncode == 64
    assert _run(["bash", str(DRIVER), "--pilot", "--k", "3"]).returncode == 64
    assert _run(["bash", str(DRIVER), "--k", "x"]).returncode == 64
    assert _run(["bash", str(DRIVER), "--simulate", "--pilot"]).returncode == 64


def test_driver_simulate(tmp_path):
    env = dict(os.environ, D4_RESULTS_ROOT=str(tmp_path))
    p = _run(["bash", str(DRIVER), "--simulate", "--k", "1"], env=env)
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 0 and last.startswith("RESULT wpd_d4: SIMULATED PASS") and "sha256" in last
    zips = list(tmp_path.glob("wpd_d4_*-sim.zip"))
    assert len(zips) == 1 and Path(str(zips[0]) + ".sha256").exists()


DOCKER_STUB = r"""#!/usr/bin/env bash
echo "$*" >> "${DOCKER_STUB_LOG}"
case "$1" in
  inspect)
    if [ "$2" = "-f" ]; then case "$3" in *Running*) echo true ;; *) echo "sha256:stubimage" ;; esac
    else echo '[{"Name":"/'"$2"'","Image":"sha256:stubimage","Config":{"Image":"zereight050/gitlab-mcp@sha256:stub","Env":["GITLAB_PERSONAL_ACCESS_TOKEN=glpat-STUBSECRETSTUBSECRET00","GITLAB_ALLOWED_PROJECT_IDS=user-u/journal"]}}]'; fi ;;
  image) echo '["zereight050/gitlab-mcp@sha256:stub"]' ;;
  logs) echo "stub server log Bearer stubbearerstubbearer" ;;
  network) : ;;
  compose) case " $* " in *" exec "*) cat >/dev/null ;; esac ;;   # like `compose exec -T`: reads its stdin
  *) echo "unexpected docker call: $*" >&2; exit 97 ;;
esac
"""


@pytest.fixture()
def fake_repo(tmp_path):
    """A throw-away checkout shape around the REAL D4 files, with fake NDSS secrets and a stub docker, so the
    driver's vm-c path runs without Docker and without touching the real pilot/ tree."""
    root = tmp_path / "repo"
    (root / "journal" / "scripts").mkdir(parents=True)
    (root / "journal" / "wpd").mkdir()
    shutil.copy(DRIVER, root / "journal" / "scripts" / DRIVER.name)
    (root / "journal" / "wpd" / "d4").symlink_to(D4)
    (root / "journal" / "VERSION").write_text("test\n")
    (root / "pilot" / "secrets").mkdir(parents=True)
    for n in sorted(f.name for f in (REPO / "pilot").iterdir()):       # the whole NDSS tree, read-only by symlink,
        if n not in ("secrets", ".env", "results", ".pytest_cache"):   # except secrets and results
            (root / "pilot" / n).symlink_to(REPO / "pilot" / n)
    (root / "ideation").symlink_to(REPO / "ideation")
    (root / "pilot" / "secrets" / "tokens.env").write_text(
        "GITLAB_TOKEN_SHARED=glpat-FAKEFAKEFAKEFAKEFAKE1\nGITLAB_MCP_AUTH_TOKEN=fakebearerAAAAAAAA\n"
        "GITLAB_MCP_U_AUTH_TOKEN=fakebearerBBBBBBBB\nGITLAB_ORACLE_TOKEN=glpat-FAKEORACLEFAKEORACLE\n")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "docker").write_text(DOCKER_STUB)
    (bindir / "docker").chmod(0o755)
    (bindir / "pgrep").write_text("#!/bin/sh\nexit 1\n")
    (bindir / "pgrep").chmod(0o755)
    log = tmp_path / "docker.log"
    log.write_text("")
    env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}", DOCKER_STUB_LOG=str(log),
               D4_RUNNER=str(HERE / "d4_stub_runner.py"))
    env.pop("D4_RESULTS_ROOT", None)
    return root, env, log


def _driver(root, env, *args):
    return _run(["bash", str(root / "journal" / "scripts" / DRIVER.name), *args], env=env, cwd=str(root))


def test_driver_pilot_starts_and_stops_only_its_own_services(fake_repo):
    root, env, log = fake_repo
    p = _driver(root, env, "--pilot")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    assert last.startswith("RESULT wpd_d4: PILOT COMPLETE (not counted) mode=pilot k=1") and "sha256" in last
    assert p.stdout.count("mismatch=[] checks_mismatch=[] inconclusive=0") == 6      # r3 recheck R3-1
    assert "TEST DOUBLE in use" in p.stdout and "NDSS freeze: FREEZE CHECK OK" in p.stdout
    # recheck N4: the seed-check lines are in the operator's log, before the runs and after the summary
    seed_lines = [i for i, ln in enumerate(p.stdout.splitlines()) if ln.startswith("RESULT d4-seed-check: OK fingerprint = baseline")]
    first_run = next(i for i, ln in enumerate(p.stdout.splitlines()) if ln.startswith("== run 1/1"))
    assert len(seed_lines) == 2 and seed_lines[0] < first_run < seed_lines[1]
    calls = log.read_text().splitlines()
    # review B1: the stand-in docker READS stdin on `compose exec` (as the oracle's psql call does) and the
    # runner double makes such a call in every run; all six run-configurations must still run
    execs = [c for c in calls if " exec " in c]
    assert len(execs) == 6 and all(c.startswith("compose -f ndss.yml exec -T pg-gitlab") for c in execs)
    compose = [c for c in calls if c.startswith("compose") and c not in execs]
    assert compose and all(c.startswith(f"compose -p oj-d4 -f {root}/journal/wpd/d4/compose.d4.yml ") for c in compose)
    ups = [c.split()[-1] for c in compose if " up -d --force-recreate --no-deps " in c]
    assert sorted(ups) == sorted(f"d4-mcp-{t}-{c}" for t in ("2330", "310") for c in ("allow", "strict", "mask"))
    assert sorted(c.split()[-1] for c in compose if " stop " in c) == sorted(ups)
    assert sorted(c.split()[-1] for c in compose if " rm -f " in c) == sorted(ups)
    assert not any(" down" in c for c in compose)
    # NDSS containers are only inspected, never started, stopped, recreated or exec'd into by the driver
    for c in calls:
        if c not in execs and any(n in c.split() for n in ("gitlab", "pg-gitlab", "gitlab-mcp", "gitlab-mcp-u")):
            assert c.startswith("inspect -f "), c
    res = root / "journal" / "results" / "wpd_d4"
    (out,) = [d for d in res.iterdir() if d.is_dir() and d.name.endswith("-pilot")]
    assert not (res / ".lock").exists()
    s = json.loads((out / "d4_summary.json").read_text())
    assert s["complete"] and all(v["valid_runs"] == 1 for v in s["run_configs"].values())
    cj = json.loads((out / "2.3.30" / "D4-allow" / "run1" / "container.json").read_text())
    assert cj["env"] == {"GITLAB_ALLOWED_PROJECT_IDS": "user-u/journal"} and cj["ndss_gitlab_mcp_image_id"] == "sha256:stubimage"
    (z,) = list(res.glob("wpd_d4_*-pilot.zip"))
    with zipfile.ZipFile(z) as zf:     # inputs/ are byte-exact repository files (this test file among them)
        blob = b"".join(zf.read(n) for n in zf.namelist() if "/inputs/" not in n)
        assert zf.read(f"{out.name}/inputs/test_d4.py") == Path(__file__).read_bytes()
    for secret in (b"STUBSECRET", b"FAKEFAKE", b"fakebearer", b"stubbearerstubbearer", b"FAKEORACLE"):
        assert secret not in blob
    assert b"stub server log" in blob
    with zipfile.ZipFile(z) as zf:                          # review m7: the bundle carries its exact inputs
        names = set(zf.namelist())
        inp = json.loads(zf.read(f"{out.name}/inputs/inputs.json"))
        assert zf.read(f"{out.name}/inputs/cases_d4.json") == (D4 / "cases_d4.json").read_bytes()
    for f in ("D4_PLAN.md", "compose.d4.yml", "run_d4.py", "wpd_d4_run.sh", "test_d4.py"):
        assert f"{out.name}/inputs/{f}" in names
    assert f"{out.name}/campaign.json" in names and f"{out.name}/preflight/preflight.json" in names
    camp = json.loads((out / "campaign.json").read_text())
    assert camp["granted_project_id"] == "101" and camp["allowed_project_ids"] == "user-u/journal,101"
    assert "allowlist of the D4 instances: user-u/journal,101" in p.stdout
    assert f"{out.name}/preflight/ndss_freeze_check.txt" in names
    r1 = json.loads((out / "2.3.30" / "D4-allow" / "run1" / "run.json").read_text())
    assert r1["campaign_baseline"] == json.loads((out / "campaign.json").read_text())["baseline"] != None  # noqa: E711
    assert inp["ndss_container_image_ids"]["pg-gitlab"] == "sha256:stubimage" and "status_porcelain" in inp["git"]
    assert "# configuration checks: record" in p.stdout


def test_driver_rerun_budget_and_resume(fake_repo):
    root, env, log = fake_repo
    p = _driver(root, dict(env, D4_STUB_FAIL_ONCE="3.1.0/D4-strict"), "--pilot", "--budget-min", "0")
    assert p.returncode == 2 and "RESULT wpd_d4: INCOMPLETE" in p.stdout and "time budget 0 min reached" in p.stdout
    res = root / "journal" / "results" / "wpd_d4"
    (out,) = [d for d in res.iterdir() if d.is_dir()]
    assert not list(out.rglob("run.json")) and log.read_text().count("up -d") == 0
    # an attempt cut off before run.json is set aside on resume, and the planted invalid run gets ONE rerun
    (out / "2.3.30" / "D4-allow" / "run1").mkdir(parents=True)
    p = _driver(root, dict(env, D4_STUB_FAIL_ONCE="3.1.0/D4-strict"), "--pilot", "--resume", str(out))
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    assert "rerun 3.1.0/D4-strict run1r" in p.stdout and "RESULT wpd_d4: PILOT COMPLETE" in p.stdout
    assert list((out / "2.3.30" / "D4-allow").glob("run1.aborted-*"))
    assert rd.validate_run(out / "3.1.0" / "D4-strict" / "run1", 21)[0] is False
    assert rd.validate_run(out / "3.1.0" / "D4-strict" / "run1r", 21)[0] is True
    n_up = log.read_text().count("up -d")
    assert n_up == 7                                            # 6 run-configurations + the one rerun
    p = _driver(root, env, "--pilot", "--resume", str(out))     # nothing left to do: no instance is started
    assert p.returncode == 0 and p.stdout.count("already done") == 6 and log.read_text().count("up -d") == n_up
    # review m1/m8/M5: a resume keeps mode, K and place
    p = _driver(root, env, "--k", "10", "--resume", str(out))
    assert p.returncode == 64 and "resume refused" in p.stdout and "RESULT wpd_d4: ABORTED" in p.stdout
    foreign = root / "pilot" / "secrets"
    before = sorted(f.name for f in foreign.iterdir())
    p = _driver(root, env, "--pilot", "--resume", str(foreign))
    assert p.returncode == 64 and "is not directly under" in p.stdout
    assert sorted(f.name for f in foreign.iterdir()) == before and not list(foreign.parent.glob("wpd_d4_*.zip"))
    p = _driver(root, env, "--pilot", "--with-reference", "--resume", str(out))
    assert p.returncode == 64 and "resume refused" in p.stdout


def test_driver_counted_needs_the_freeze_the_frozen_k_and_no_override(fake_repo):
    root, env, log = fake_repo
    p = _driver(root, env, "--k", "2")                          # review M5: K is the frozen K
    assert p.returncode == 64 and "a counted campaign runs K=10" in p.stdout
    p = _driver(root, env, "--k", "10")
    assert p.returncode == 1 and "D4_RUNNER is set: a counted run uses run_d4.py itself" in p.stdout
    env2 = {k: v for k, v in env.items() if k != "D4_RUNNER"}
    p = _driver(root, dict(env2, D4_MCP_IMAGE_310="example/other@sha256:" + "1" * 64), "--k", "10")    # review M4
    assert p.returncode == 1 and "D4_MCP_IMAGE_310 is set: a counted run uses the digests pinned" in p.stdout
    assert "# override D4_MCP_IMAGE_310=" in p.stdout
    p = _driver(root, dict(env2, D4_CONFIG_CHECK="record"), "--k", "10")                               # review M2
    assert p.returncode == 1 and "a counted run requires every check" in p.stdout
    p = _driver(root, env2, "--k", "10")
    assert p.returncode == 1 and "no D4 freeze manifest" in p.stdout and "RESULT wpd_d4: ABORTED" in p.stdout
    assert "# configuration checks: require" in p.stdout and "(with reference D4-none)" in p.stdout
    assert "up -d" not in log.read_text()
    # recheck N5/N6: every one of these preflight failures wrote nothing and started nothing
    res = root / "journal" / "results" / "wpd_d4"
    assert list(res.iterdir()) == [] and "nothing started" in p.stdout


def test_driver_preflight_failure_and_attempts_without_record(fake_repo):
    root, env, log = fake_repo
    res = root / "journal" / "results" / "wpd_d4"
    p = _driver(root, dict(env, D4_STUB_PREFLIGHT_FAIL="1"), "--pilot")          # not the NDSS seed world
    assert p.returncode == 1 and "seed-world preflight failed" in p.stdout and "re-run the NDSS GitLab setup" in p.stdout
    assert list(res.iterdir()) == [] and log.read_text().count("compose") == 0
    # recheck N13: a run that ends without a record is an invalid attempt; one rerun; then it is over
    p = _driver(root, dict(env, D4_STUB_NORECORD="2.3.30/D4-mask"), "--pilot")
    assert p.returncode == 2 and "RESULT wpd_d4: INCOMPLETE" in p.stdout
    (out,) = [d for d in res.iterdir() if d.is_dir()]
    for name in ("run1", "run1r"):
        j = json.loads((out / "2.3.30" / "D4-mask" / name / "run.json").read_text())
        assert j["status"] == "failed_start" and j["run_index"] == name[3:]
    n_up = log.read_text().count("up -d")
    assert n_up == 7
    # the printed resume command (recheck N3) is accepted, and the two invalid attempts are not tried again
    cmd = p.stdout.strip().splitlines()[-1]
    p = _driver(root, env, "--pilot", "--resume", str(out))
    assert "already done (invalid/invalid)" in p.stdout and log.read_text().count("up -d") == n_up
    # the snapshot was re-taken since the campaign began: the campaign is over (recheck N1)
    p = _driver(root, dict(env, D4_STUB_BASELINE="another-baseline"), "--pilot", "--resume", str(out))
    assert p.returncode == 64 and "snapshot was re-taken" in p.stdout and cmd.startswith("RESULT wpd_d4: INCOMPLETE")
    p = _driver(root, dict(env, D4_STUB_PROJECT_ID="999"), "--pilot", "--resume", str(out))
    assert p.returncode == 64 and "granted project's id changed" in p.stdout
    # a folder cut off twice without a record (operator stops) is retried once, then recorded as invalid
    p = _driver(root, env, "--pilot", "--with-reference", "--budget-min", "0")
    out2 = sorted(d for d in res.iterdir() if d.is_dir() and d != out)[-1]
    hint = p.stdout.split("continue with: ", 1)[1].split(")", 1)[0]
    assert hint == f"bash journal/scripts/wpd_d4_run.sh --pilot --with-reference --budget-min 0 --resume {out2}"
    hint = hint.replace(" --budget-min 0", "")                  # the test's zero budget would stop it again at once
    base = out2 / "3.1.0" / "D4-none" / "run1"
    base.mkdir(parents=True)
    (out2 / "3.1.0" / "D4-none" / "run1.aborted-000000").mkdir()
    q = subprocess.run(["bash", "-c", hint.replace("journal/scripts/wpd_d4_run.sh", str(root / "journal" / "scripts" / DRIVER.name))],
                       capture_output=True, text=True, env=env, cwd=str(root), timeout=300)
    assert q.returncode == 0 and "second attempt without a record — recorded as invalid" in q.stdout
    assert json.loads((base / "run.json").read_text())["status"] == "failed_no_record"
    assert rd.validate_run(out2 / "3.1.0" / "D4-none" / "run1r", 21, "pilot")[0] is True


def test_driver_stop_as_launched_by_the_guide(fake_repo, tmp_path):
    """Review M3: launched exactly as RUN_GUIDE_vi.md does (`( nohup bash ... & )`, where SIGINT is ignored),
    the documented stop command ends the run in progress: when the driver has exited, no process of the run
    is left, the seed restore was called, the instance is removed and the lock released."""
    import signal
    import time
    root, env, log = fake_repo
    pidf, donef, outf = tmp_path / "run.pid", tmp_path / "run.done", tmp_path / "pilot.out"
    env = dict(env, D4_STUB_SLEEP="60", D4_STUB_PIDFILE=str(pidf), D4_STUB_DONEFILE=str(donef))
    drv = root / "journal" / "scripts" / DRIVER.name
    subprocess.run(["bash", "-c", f'( nohup bash "{drv}" --pilot > "{outf}" 2>&1 & )'], env=env, cwd=str(root), check=True)
    lockpid = root / "journal" / "results" / "wpd_d4" / ".lock" / "pid"
    for _ in range(400):
        if pidf.exists() and lockpid.exists():
            break
        time.sleep(0.05)
    driver_pid, run_pid = int(lockpid.read_text()), int(pidf.read_text())
    os.kill(run_pid, 0)                                          # the run is in progress
    # the guide's one stop command
    subprocess.run(["bash", "-c", 'kill -TERM "$(cat journal/results/wpd_d4/.lock/pid)"'], cwd=str(root), check=True)
    for _ in range(600):
        try:
            os.kill(driver_pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        os.kill(driver_pid, signal.SIGKILL)
        pytest.fail("the driver did not stop")
    with pytest.raises(ProcessLookupError):                      # no run continues after the driver exits
        os.kill(run_pid, 0)
    out = outf.read_text()
    assert not donef.exists() and "stop requested" in out
    assert "RESULT wpd_d4: INCOMPLETE" in out and "wpd_d4_run.sh --pilot --resume" in out and not lockpid.parent.exists()
    calls = log.read_text()
    ups = {c.split()[-1] for c in calls.splitlines() if " up -d " in c}
    rms = {c.split()[-1] for c in calls.splitlines() if " rm -f " in c}
    assert len(ups) == 1 and ups <= rms
    # a plain SIGTERM to every process named like the driver (the natural fallback) must be as safe
    donef2 = tmp_path / "run2.done"
    pidf.unlink()
    env = dict(env, D4_STUB_DONEFILE=str(donef2))
    subprocess.run(["bash", "-c", f'( nohup bash "{drv}" --pilot > "{outf}.2" 2>&1 & )'], env=env, cwd=str(root), check=True)
    for _ in range(400):
        if pidf.exists() and lockpid.exists():
            break
        time.sleep(0.05)
    driver_pid, run_pid = int(lockpid.read_text()), int(pidf.read_text())
    subprocess.run(["pkill", "-TERM", "-f", str(drv)])
    for _ in range(600):
        try:
            os.kill(driver_pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    with pytest.raises(ProcessLookupError):
        os.kill(run_pid, 0)
    assert not donef2.exists() and "RESULT wpd_d4: INCOMPLETE" in Path(f"{outf}.2").read_text()


def test_driver_lock_and_interrupt(fake_repo):
    root, env, log = fake_repo
    lock = root / "journal" / "results" / "wpd_d4" / ".lock"
    lock.mkdir(parents=True)
    p = _driver(root, env, "--pilot")
    assert p.returncode == 1 and "RESULT wpd_d4: ABORTED" in p.stdout and 'reason="locked"' in p.stdout
    assert lock.exists() and "up -d" not in log.read_text()     # another process's lock is never removed
    assert [f.name for f in lock.parent.iterdir()] == [".lock"]  # recheck N6: a locked-out driver writes nothing
    (lock / "pid").write_text(str(os.getpid()))                 # held by a LIVE process: still locked
    assert 'reason="locked"' in _driver(root, env, "--pilot").stdout and (lock / "pid").exists()
    dead = subprocess.Popen(["true"]); dead.wait()
    (lock / "pid").write_text(str(dead.pid))                    # recheck N2: the holder is gone -> stale, taken over
    p = _driver(root, dict(env, D4_STUB_PREFLIGHT_FAIL="1"), "--pilot")
    assert "stale lock of pid" in p.stdout and "seed-world preflight failed" in p.stdout and not lock.exists()
    env = dict(env, D4_STUB_SLEEP="30")                         # a run long enough to be interrupted
    # an operator stop: the run in progress finishes, the seed is checked, own instances removed, bundle written
    proc = subprocess.Popen(["bash", str(root / "journal" / "scripts" / DRIVER.name), "--pilot"], env=env,
                            cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    import signal
    import time
    for _ in range(200):
        if "up -d" in log.read_text():
            break
        time.sleep(0.05)
    proc.send_signal(signal.SIGINT)
    out, _ = proc.communicate(timeout=120)
    assert proc.returncode == 130 and "RESULT wpd_d4: INCOMPLETE" in out and "--resume" in out
    calls = log.read_text()
    assert calls.count(" up -d ") >= 1 and calls.count(" rm -f ") >= calls.count(" up -d ") and not lock.exists()
    # the whole process GROUP is interrupted (terminal Ctrl-C): the instance that was up is still removed
    log.write_text("")
    proc = subprocess.Popen(["bash", str(root / "journal" / "scripts" / DRIVER.name), "--pilot"], env=env,
                            cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            start_new_session=True)
    for _ in range(200):
        if "up -d" in log.read_text():
            break
        time.sleep(0.05)
    os.killpg(proc.pid, signal.SIGINT)
    out, _ = proc.communicate(timeout=120)
    calls = log.read_text()
    assert "RESULT wpd_d4: INCOMPLETE" in out and not lock.exists()
    ups = {c.split()[-1] for c in calls.splitlines() if " up -d " in c}
    rms = {c.split()[-1] for c in calls.splitlines() if " rm -f " in c}
    assert ups and ups <= rms


def test_driver_script_never_names_an_ndss_service_in_a_compose_command():
    text = DRIVER.read_text()
    assert "compose.gl.yml" in text                      # only as PILOT_GL_CF for the oracle's read-only psql
    assert 'DC=(docker compose -p oj-d4 -f "${CF}")' in text
    assert "compose down" not in text and '" down' not in text and "] down" not in text
    assert "mapfile -t ORDER" in text and "exec </dev/null" in text and "setsid bash" in text
    assert stat.S_IMODE(DRIVER.stat().st_mode) & 0o111


def test_documents_exist_and_state_their_status():
    plan = (D4 / "D4_PLAN.md").read_text()
    for head in ("Question", "Configurations", "Cases", "Predictions", "Verdict rules", "Invalid-run rule",
                 "Deviations policy"):
        assert head in plan, head
    # draft before the freeze, "FROZEN r<n>" after it (the plan header states which)
    assert "K = 10" in plan and ("not frozen" in plan.lower() or "frozen r" in plan.lower())
    notes = (D4 / "IMPLEMENTATION_NOTES.md").read_text()
    assert "index.ts:2415" in notes and "index.ts:2412" in notes and "TODO" in notes
    guide = (D4 / "RUN_GUIDE_vi.md").read_text()
    assert "nohup" in guide and "tail -F" in guide and "RESULT wpd_d4" in guide
    assert 'kill -TERM "$(cat journal/results/wpd_d4/.lock/pid)"' in guide and "pkill -INT" not in guide
    assert "--no-recreate" in guide and "--simulate | tail" not in guide
    assert "no_claim_over_restrictive" in plan and "Response to review" in notes
    assert "checks_mismatch=[]" in guide and "vm-c" not in DRIVER.read_text()
