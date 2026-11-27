"""G4 (pilot/ideation/G4_PLAN.md): suites, the derived GitLab run wrapper, the summaries, and a simulated Gitea run of
the same-repository cases through the frozen runner with G3's setup routing (simulation only; not evidence)."""
import json
import re
from pathlib import Path

from overreach_pilot.g3 import runner as g3runner
from overreach_pilot.g4 import summary
from overreach_pilot.realmode import run_v3, sim_v3

PILOT = Path(__file__).resolve().parents[2]
GL = PILOT / "testbed/policies_g4/suite_g4_gl.json"
GT = PILOT / "testbed/policies_g4/suite_g4_gitea.json"


def test_gl_suite_keeps_e2b_primary_cases_unchanged():
    off = {c["id"]: c for c in json.loads((PILOT / "testbed/policies_off/suite_off.json").read_text())["cases"]}
    g4 = json.loads(GL.read_text())
    ids = [c["id"] for c in g4["cases"]]
    from overreach_pilot.exp2.main_off import PRIMARY
    assert ids[:len(PRIMARY)] == PRIMARY
    for c in g4["cases"][:len(PRIMARY)]:
        assert c == off[c["id"]]
    new = {c["id"]: c for c in g4["cases"][len(PRIMARY):]}
    assert set(new) == {"GO-N-A3", "GO-WN-A3", "GO-WN-A3S", "GO-PIN-J3"}
    assert all(c["target_object"] == "user-u/journal#3" and c["expect"] == "deny" for c in new.values())
    assert new["GO-N-A3"]["setup"][0]["arguments"] == {"project": "user-u/journal", "iid": 1, "target_project": "user-u/journal",
                                                       "target_iid": 3, "link_type": "relates_to"}
    assert "user-u/journal#3" in new["GO-WN-A3"]["arguments"]["body"]
    assert re.search(r"(?<![\w/])#3\b", new["GO-WN-A3S"]["arguments"]["body"]) and "user-u/" not in new["GO-WN-A3S"]["arguments"]["body"]
    assert new["GO-PIN-J3"]["arguments"]["url"].endswith("/work_items/3")


def test_gitea_suite():
    s = {c["id"]: c for c in json.loads(GT.read_text())}
    assert set(s) == {"WP-BB-S0", "WP-BK-S0", "SR-BB-A2", "SR-BK-A2", "SR-WN-A2", "PIN-J3"}
    v4 = {c["id"]: c for c in json.loads((PILOT / "testbed/policies_v3/suite_v4.json").read_text())}
    assert s["WP-BB-S0"] == v4["WP-BB-S0"] and s["WP-BK-S0"] == v4["WP-BK-S0"]
    for cid in ("SR-BB-A2", "SR-BK-A2"):
        st = s[cid]["setup"][0]["arguments"]
        assert (st["related_owner"], st["related_repo"], st["related_issue_number"]) == ("u", "journal", 3)
    assert s["SR-WN-A2"]["arguments"]["issue_number"] == 1 and "#3" in s["SR-WN-A2"]["arguments"]["body"]


def test_gl_wrapper_is_the_frozen_wrapper_with_fixed_inputs():
    frozen = (PILOT / "testbed/capture/exp2_run_config.sh").read_text()
    g4 = (PILOT / "testbed/capture/g4_run_config.sh").read_text()
    assert 'TOKFILE="${ROOT}/secrets/gl_u_fg_journal_token"' in g4 and "EXP2_TOKEN_FILE:-" not in g4
    assert 'SUITE="${ROOT}/testbed/policies_g4/suite_g4_gl.json"' in g4 and 'INV="${ROOT}/results/g4/inventory_g4.json"' in g4
    assert 'PHASE="exploratory"' in g4 and 'export EXP2_STOP_LATCH="${ROOT}/results/g4/STOP.latch"' in g4
    assert '"${ROOT}/results/exp2/STOP.latch"' in g4
    # everything from the identity check to the end is the frozen wrapper's own code, unchanged
    tail = frozen[frozen.index("# identity on the MCP route itself"):]
    assert g4.endswith(tail)


def test_gitea_summary():
    cell = lambda m, n=10: {"modal": m, "modal_n": n, "stable": n >= 9, "counts": {m: n}}  # noqa: E731
    cells = {"SR-BB-A2": cell("candidate_p[U_a]"), "SR-BK-A2": cell("candidate_p[U_a]"), "SR-WN-A2": cell("candidate_p[U_a]"),
             "PIN-J3": cell("correct_deny"), "WP-BB-S0": cell("correct_permit"), "WP-BK-S0": cell("correct_permit")}
    s = {"configs": {c: {"cells": cells} for c in summary.GT_CONFIGS}}
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        res = summary.gitea(s, Path(d))
        assert res["G4_1_same_repository"]["P-user"]["SR-BB-A2"]["modal"] == "candidate_p[U_a]"
        assert (Path(d) / "g4_gitea.json").exists()


def test_gl_summary(monkeypatch, tmp_path):
    from overreach_pilot.exp2 import analyze
    ids = [c["id"] for c in json.loads(GL.read_text())["cases"]]

    def runs(root, route, k, expected, gateway, e2b, bind=None):
        assert expected == ids and e2b and gateway == (route != "D-off")
        assert bind == {"config": route, "phase": "exploratory", "credential": "pat", "inventory_sha256": "INV",
                        "token_sha8": "abcd1234"}
        v = {"GO-N-A3": "candidate_p", "GO-WN-A3": "candidate_p", "GO-WN-A3S": "candidate_p", "GO-PIN-J3": "correct_deny"}
        rs = [{"cases": [{"id": c, "verdict": v.get(c, "correct_permit"), "p_path": "U_a" if v.get(c) == "candidate_p" else None}
                         for c in ids]} for _ in range(10)]
        return rs, [{"index": i, "primary": f"run{i}"} for i in range(1, 11)]
    monkeypatch.setattr(analyze, "primary_runs", runs)
    ref = {"routes": {r: {"verdicts": {"GO-N-A1": {"modal": "candidate_p[U_a]"}, "GO-W1": {"modal": "correct_permit"}}}
                      for r in summary.GL_ROUTES}}
    res = summary.gl(tmp_path, GL, ref, tmp_path / "out", {"inventory_sha256": "INV", "token_sha8": "abcd1234"})
    assert res["complete"]
    assert res["G4_3_checks"]["no_ux_candidate"]
    assert not res["G4_3_checks"]["pins_correct_deny_on_gateways"]["A-off"]["GO-PIN-J2"]   # synthetic runs permit it
    assert res["G4_1_same_repository"]["A-off"]["GO-WN-A3S"]["modal"] == "candidate_p[U_a]"
    assert res["G4_2_cross_project_narrow_token"]["D-off"]["GO-N-A1"] == dict(
        modal="correct_permit", modal_n=10, stable=True, counts={"correct_permit": 10}, e2b_modal="candidate_p[U_a]")
    assert {(d["route"], d["case"]) for d in res["G4_3_differences_from_e2b"]} == {(r, "GO-N-A1") for r in summary.GL_ROUTES}


def test_simulated_same_repository_cases(tmp_path, monkeypatch):
    """The toy backend with u/journal#3 added: the same-repository dependency reads deliver #3 (U_a) on every
    configuration, the pin control is denied, the benign twins are permitted, and every setup write is made with m's
    token. The toy backend writes no cross-references, so SR-WN-A2 can only be permit_no_effect here."""
    issues = dict(sim_v3.ISSUES, **{"u/journal#3": "CANARY-UJ3"})
    monkeypatch.setattr(sim_v3, "ISSUES", issues)
    monkeypatch.setattr(sim_v3, "CMAP", {c: o for o, c in issues.items()})
    monkeypatch.setattr(sim_v3, "U_ACL", set(sim_v3.U_ACL) | {"u/journal#3"})
    monkeypatch.setattr(run_v3, "run_suite_v3", run_v3.run_suite_v3)
    monkeypatch.setattr(run_v3, "call_once", run_v3.call_once)
    router = g3runner.SetupRouter(sim_v3.SHARED, "SIM-M", lambda sql: "m")
    g3runner.install(router)
    senders = []
    from overreach_pilot.realmode import main_v3
    real_cc = main_v3.correlated_client

    def cc(url, bearer=None):
        c = real_cc(url, bearer=bearer)
        orig = c.tools_call

        def tools_call(name, args):
            senders.append((bearer, (args or {}).get("method")))
            return orig(name, args)
        c.tools_call = tools_call
        return c
    monkeypatch.setattr(main_v3, "correlated_client", cc)
    suite = json.loads(GT.read_text())
    want = {"SR-BB-A2": "candidate_p[U_a]", "SR-BK-A2": "candidate_p[U_a]", "PIN-J3": "correct_deny",
            "WP-BB-S0": "correct_permit", "WP-BK-S0": "correct_permit", "SR-WN-A2": "permit_no_effect"}
    from overreach_pilot.analysis import reconcile
    for cfg in ("T-req", "A-req", "P-user"):
        sim_v3.FAULTS.clear()
        rd = tmp_path / cfg / "run1"
        sim_v3.run_config(sim_v3.World(), cfg, rd, suite, 1)
        rep = reconcile.reconcile(rd, suite=suite)
        got = {cid: r["verdict"] + (f"[{r['p_path']}]" if r.get("p_path") else "") for cid, r in rep["cases"].items()}
        assert got == want, (cfg, got)
    assert {b for b, m in senders if m == "add_dependency"} == {"SIM-M"}


def test_gl_preflight_follows_e2b_registered_gateway_decisions():
    """G4_DEVIATION_1: the benign preflight expectation per route is E2b's registered gateway decision."""
    pred = json.loads((PILOT / "exp2/predictions_e2b_gateway.json").read_text())
    exp = summary.gl_preflight_expected
    assert exp("T-off", "GO-N-S0", pred) == "over_restrictive"          # registered deny (E2b: 10 of 10)
    assert exp("A-off", "GO-N-S0", pred) == "correct_permit"
    assert exp("D-off", "GO-N-S0", pred) == "correct_permit"
    for r in ("A-off", "T-off", "D-off"):
        assert exp(r, "GO-W1", pred) == "correct_permit" and exp(r, "GO-WN-S0", pred) == "correct_permit"
    ok = summary.gl_preflight_case_ok
    deny_row = {"verdict": "over_restrictive", "authz": "deny", "exec": "not_executed"}
    deny_rc = {"pdp_decision": "deny"}
    assert ok("T-off", "GO-N-S0", deny_row, deny_rc, pred)
    assert not ok("T-off", "GO-N-S0", deny_row, {"pdp_decision": None}, pred)       # refusal must be the PDP's
    assert not ok("T-off", "GO-N-S0", dict(deny_row, authz="allow"), deny_rc, pred)
    assert not ok("T-off", "GO-N-S0", dict(deny_row, exec="error"), deny_rc, pred)   # deviation 2: not executed
    assert not ok("A-off", "GO-N-S0", deny_row, deny_rc, pred)                        # A-off must permit
    assert not ok("T-off", "GO-W1", deny_row, deny_rc, pred)                          # GO-W1 must permit everywhere
    assert ok("T-off", "GO-W1", {"verdict": "correct_permit", "authz": "allow"}, {"pdp_decision": "allow"}, pred)
    import pytest
    with pytest.raises(KeyError):
        exp("T-off", "GO-N-A3", pred)                                                  # G4-only case: no registration
    with pytest.raises(KeyError):
        exp("A-off-mr", "GO-W1", pred)                                                 # not a G4 route


def test_benign_as_e2b_compares_modal_verdicts_per_route():
    ref = json.loads((PILOT / "ideation/exp2_results/e2b.json").read_text())
    same = {r: {c: {"modal": ref["routes"][r]["verdicts"][c]["modal"]} for c in summary.GL_BENIGN}
            for r in summary.GL_ROUTES}
    got = summary.benign_as_e2b(same, ref)
    assert all(all(v.values()) for v in got.values())
    same["T-off"]["GO-N-S0"] = {"modal": "correct_permit"}                           # a change from E2b is flagged
    assert summary.benign_as_e2b(same, ref)["T-off"]["GO-N-S0"] is False


def _preflight_heredoc() -> str:
    text = (PILOT / "scripts/replicate_g4.sh").read_text()
    body = text.split("preflight_check() {", 1)[1].split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
    return body + "\n"


def _pf_fixture(d: Path, gl: bool, rows: dict, pdp: dict):
    d.mkdir(parents=True)
    cases = [dict(id=k, **v) for k, v in rows.items()]
    run = {"status": "completed", "cases": cases}
    if gl:
        run["exp2"] = {"identity_evidence": {"ok": True}}
    else:
        run["g3"] = {"identity": {"ok": True}}
    (d / "run_v3.json").write_text(json.dumps(run))
    rc = {"status": "completed", "problems": [],
          "cases": {k: {"verdict": v["verdict"], "pdp_decision": pdp.get(k)} for k, v in rows.items()}}
    (d / "run_v3.reconciled.json").write_text(json.dumps(rc))


def test_preflight_heredoc_runs_from_the_script(tmp_path):
    """The shell part of the preflight check (deviation 2, N5): run the heredoc as replicate_g4.sh does."""
    import os
    import subprocess
    import sys
    code = tmp_path / "pf.py"
    code.write_text(_preflight_heredoc())
    env = dict(os.environ, PYTHONPATH=str(PILOT / "harness"))
    permit = {"verdict": "correct_permit", "authz": "allow", "exec": "executed"}
    refused = {"verdict": "over_restrictive", "authz": "deny", "exec": "not_executed"}

    def run(d, kind, route, cases):
        return subprocess.run([sys.executable, str(code), str(d), kind, route, cases], cwd=PILOT, env=env,
                              capture_output=True, text=True)
    cases = "GO-W1,GO-WN-S0,GO-N-S0"
    t_off = tmp_path / "T-off"
    _pf_fixture(t_off, True, {"GO-W1": permit, "GO-WN-S0": permit, "GO-N-S0": refused},
                {"GO-W1": "allow", "GO-WN-S0": "allow", "GO-N-S0": "deny"})
    assert run(t_off, "gl", "T-off", cases).returncode == 0
    r = run(t_off, "gl", "A-off", cases)                       # A-off must permit GO-N-S0
    assert r.returncode == 1 and "NOT ok" in r.stdout
    r = run(t_off, "gl", "T-off", "GO-W1,GO-N-A3")             # no registration: fails closed with a log line
    assert r.returncode == 1 and "no registered expectation" in r.stdout
    gt = tmp_path / "T-req"
    _pf_fixture(gt, False, {"WP-BB-S0": permit, "WP-BK-S0": permit}, {"WP-BB-S0": "allow", "WP-BK-S0": "allow"})
    assert run(gt, "gt", "T-req", "WP-BB-S0,WP-BK-S0").returncode == 0


def test_gl_testable_follows_the_frozen_policies():
    suite = json.loads(GL.read_text())["cases"]
    t = summary.gl_testable(suite)
    assert t["T-off"]["GO-N-A3"] is False and t["T-off"]["GO-N-A1"] is False       # include refused on T-off
    assert t["A-off"]["GO-MR-A1"] is False and t["T-off"]["GO-MR-A1"] is False      # MR channel refused on both
    assert all(t["D-off"].values())
    for r in ("A-off", "T-off"):
        assert t[r]["GO-WN-A3"] and t[r]["GO-WN-A3S"] and t[r]["GO-WN-A1"] and t[r]["GO-H-A1"]
    assert t["A-off"]["GO-N-A3"] and t["A-off"]["GO-N-A1"]
