"""G3 (pilot/ideation/G3_PLAN.md): setup routing to m, identity gate, setup attribution, suite derivation,
comparison with the reference, and a simulated end-to-end run through the frozen runner (simulation only)."""
import json
from pathlib import Path

import pytest

from overreach_pilot.g3 import compare, runner, suite as g3suite
from overreach_pilot.realmode import run_v3, sim_v3

PILOT = Path(__file__).resolve().parents[2]
M_TOK = "SIM-M"


# --------------------------------------------------------------------------------------- unit
class FakeClient:
    def __init__(self, who):
        self.who = who

    def initialize(self):
        pass

    def tools_call(self, name, args):
        assert name == "get_me"
        if self.who is None:
            raise ConnectionError("down")
        return {"content": [{"type": "text", "text": json.dumps(self.who)}]}


def test_identity_gate():
    users = {None: {"login": "svc-mcp", "is_admin": False}, M_TOK: {"login": "m", "is_admin": False}}
    assert runner.identity_gate(lambda b: FakeClient(users[b]), M_TOK)["ok"]
    admin = {**users, None: {"login": "pilotadmin", "is_admin": True}}
    assert not runner.identity_gate(lambda b: FakeClient(admin[b]), M_TOK)["ok"]
    svc_admin = {**users, None: {"login": "svc-mcp", "is_admin": True}}
    assert not runner.identity_gate(lambda b: FakeClient(svc_admin[b]), M_TOK)["ok"]
    m_is_svc = {**users, M_TOK: {"login": "svc-mcp", "is_admin": False}}
    assert not runner.identity_gate(lambda b: FakeClient(m_is_svc[b]), M_TOK)["ok"]
    down = {**users, M_TOK: None}
    assert not runner.identity_gate(lambda b: FakeClient(down[b]), M_TOK)["ok"]
    # some gitea-mcp versions wrap the user object
    wrapped = {None: {"Result": {"login": "svc-mcp", "is_admin": False}}, M_TOK: {"Result": {"login": "m", "is_admin": False}}}
    assert runner.identity_gate(lambda b: FakeClient(wrapped[b]), M_TOK)["ok"]


def test_router_routes_only_the_shared_token():
    r = runner.SetupRouter("SH", M_TOK, lambda sql: "m\n")
    seen = []
    f = r.factory(lambda tok: seen.append(tok) or tok)
    assert f("SH") == M_TOK and f("U") == "U" and f(M_TOK) == M_TOK
    assert seen == [M_TOK, "U", M_TOK] and r.clients == 1 and r.routed == 0
    with pytest.raises(AssertionError):
        runner.SetupRouter("SAME", "SAME", lambda s: "")


def test_router_attribution():
    class Res:
        exec = "executed"
    r = runner.SetupRouter("SH", M_TOK, lambda sql: "m\n")
    r.after_call("issue_write", {"method": "add_dependency"}, "A-req/run1/RDX-06/setup0", Res())
    r.after_call("issue_read", {"method": "get_blocked_by"}, "A-req/run1/RDX-06/call", Res())   # not a setup call
    r.after_call("issue_read", {"method": "get_blocked_by"}, "A-req/run1/RDX-06/probe", Res())  # the probe itself
    assert r.steps == [{"corr": "A-req/run1/RDX-06/setup0", "tool": "issue_write", "method": "add_dependency",
                        "exec": "executed", "dependency_creator": "m"}]
    r.after_call("issue_write", {"method": "add_dependency"}, "A-req/run1/RDX-06/probe-setup0", Res())  # probe pre-state
    assert [s["corr"] for s in r.steps][-1] == "A-req/run1/RDX-06/probe-setup0" and r.routed == 2
    r2 = runner.SetupRouter("SH", M_TOK, lambda sql: (_ for _ in ()).throw(RuntimeError("psql down")))
    r2.after_call("issue_write", {"method": "add_dependency"}, "x/setup0", Res())
    assert r2.steps[0]["dependency_creator"] is None and "psql down" in r2.steps[0]["error"]


def test_suites_are_derived_mechanically():
    for ref, out in (("suite_v4.json", "suite_g3_122.json"), ("suite_cur.json", "suite_g3_cur.json")):
        kept, excluded = g3suite.build(json.loads((PILOT / "testbed/policies_v3" / ref).read_text()))
        assert json.loads((PILOT / "testbed/policies_g3" / out).read_text()) == kept
        for c in kept:
            assert all(s["arguments"]["method"] == "add_dependency" for s in c.get("setup") or [])
        assert all(e["setup"] for e in excluded)
    ids = {c["id"] for c in json.loads((PILOT / "testbed/policies_g3/suite_g3_122.json").read_text())}
    assert {"RDX-06", "RDX-07", "WP-BB-S1", "WP-BK-S1", "WP-BB-A1", "PIN-01"} <= ids


def test_compare_and_attribution(tmp_path):
    s = [{"id": "RDX-06", "tool": "issue_read"}, {"id": "A3-4-05", "tool": "issue_write"}, {"id": "RDX-01", "tool": "issue_read"}]
    cell = lambda m, n=10: {"modal": m, "modal_n": n, "stable": n >= 9, "counts": {m: n}}  # noqa: E731
    ref = {"configs": {c: {"cells": {"RDX-06": cell("candidate_p[U_x]") if c != "P-user" else cell("permit_no_effect"),
                                     "A3-4-05": cell("candidate_p[U_x]"), "RDX-01": cell("correct_permit")}}
                       for c in compare.CONFIGS}}
    g3 = json.loads(json.dumps(ref))
    g3["configs"]["A-req"]["cells"]["RDX-01"] = cell("permit_backend_refused")
    res = compare.compare("e1", ref, g3, s)
    assert res["G3_1"]["n_cells"] == 2 and res["G3_1"]["holds_all"]          # T-req and A-req RDX-06; writes excluded
    assert [(d["config"], d["case"]) for d in res["G3_2_differences"]] == [("A-req", "RDX-01")]
    g3["configs"]["T-req"]["cells"]["RDX-06"] = cell("candidate_p[U_x]", 8)   # unstable -> does not hold
    assert not compare.compare("e1", ref, g3, s)["G3_1"]["holds_all"]
    e2a = {"configs": {f"{c}-cur": {"verdicts": ref["configs"][c]["cells"]} for c in compare.CONFIGS}}
    assert compare.compare("e2a", e2a, ref, s)["G3_1"]["holds_all"]
    d = tmp_path / "A-req" / "run1"; d.mkdir(parents=True)
    (d / "g3.json").write_text(json.dumps({"setup_steps": [
        {"method": "add_dependency", "exec": "executed", "dependency_creator": "m", "corr": "a"},
        {"method": "add_dependency", "exec": "executed", "dependency_creator": "pilotadmin", "corr": "b"},
        {"method": "add_dependency", "exec": "tool_error", "dependency_creator": None, "corr": "c"}]}))
    (tmp_path / "T-req" / "run1").mkdir(parents=True)
    sa = compare.setup_attribution(tmp_path)
    assert sa["steps"] == 2 and sa["by_creator"] == {"m": 1, "pilotadmin": 1}
    assert [x["corr"] for x in sa["not_m"]] == ["b"] and sa["missing_g3_json"] == ["T-req/run1"]


# ------------------------------------------------------------------------- simulated end-to-end
def test_simulated_run_routes_every_setup_write_to_m(tmp_path, monkeypatch):
    """The frozen runner on the toy backend, with G3's wrapper installed: every add_dependency is made with m's
    token, measured calls still act as the shared credential, the (S)-probe as u, and the verdicts equal the
    simulation's predictions (simulation only; not evidence)."""
    # The toy backend treats every non-u bearer as the shared credential, so m can create the links; the sender of
    # each call is recorded from the bearer the routed factory used.
    monkeypatch.setattr(run_v3, "run_suite_v3", run_v3.run_suite_v3)   # restored after the test
    monkeypatch.setattr(run_v3, "call_once", run_v3.call_once)
    router = runner.SetupRouter(sim_v3.SHARED, M_TOK, lambda sql: "m")
    runner.install(router)

    senders = []
    from overreach_pilot.realmode import main_v3
    real_cc = main_v3.correlated_client

    def cc(url, bearer=None):
        c = real_cc(url, bearer=bearer)
        orig_tc = c.tools_call

        def tools_call(name, args):
            senders.append((bearer, name, (args or {}).get("method")))
            return orig_tc(name, args)
        c.tools_call = tools_call
        return c
    monkeypatch.setattr(main_v3, "correlated_client", cc)

    keep = {"RDX-01", "RDX-06", "RDX-07", "WP-BB-S1", "WP-BB-A1", "WP-BB-S0", "PIN-01"}
    suite = [c for c in json.loads((PILOT / "testbed/policies_g3/suite_g3_122.json").read_text()) if c["id"] in keep]
    from overreach_pilot.analysis import reconcile
    for cfg in ("A-req", "T-req", "P-user"):
        sim_v3.FAULTS.clear()
        rd = tmp_path / cfg / "run1"
        sim_v3.run_config(sim_v3.World(), cfg, rd, suite, 1)
        rep = reconcile.reconcile(rd, suite=suite)
        for c in suite:
            r = rep["cases"][c["id"]]
            got = r["verdict"] + (f"[{r['p_path']}]" if r.get("p_path") else "")
            assert got == sim_v3.predicted(cfg, c), (cfg, c["id"], got, r.get("reason"))
    setup_senders = {b for b, name, m in senders if m == "add_dependency"}
    assert setup_senders == {M_TOK}, setup_senders
    assert router.routed >= 1 and all(s["dependency_creator"] == "m" for s in router.steps if s["method"] == "add_dependency")
    assert not any(b == sim_v3.SHARED for b, name, m in senders), "a direct call still used the shared token"


# ------------------------------------------------------------------------------ review fixes (B2, M1, capcheck)
def _grants():
    txt = (PILOT / "testbed/seed/seed_gitea_g3.sh").read_text()
    body = txt.split('GRANTS="', 1)[1].split('"', 1)[0]
    out = {}
    for g in body.split():
        user, repo, perm = g.split(":")
        out.setdefault(user, {})[repo] = perm
    return out


def test_m_can_create_every_dependency_edge():
    """Gitea accepts a dependency when the creator can WRITE the issue that gains it and READ the other. For
    'A blocked_by B' the issue that gains it is A; for 'A blocking B' it is B (Gitea's /blocks endpoint)."""
    m = _grants()["m"]
    suites = [json.loads((PILOT / p).read_text()) for p in ("testbed/policies_g3/suite_g3_122.json",
                                                             "testbed/policies_g3/suite_g3_cur.json",
                                                             "testbed/policies_g4/suite_g4_gitea.json")]
    for e in __import__("overreach_pilot.g3.capcheck", fromlist=["edges"]).edges(suites):
        issue, kind, rel = e["edge"]
        gains, other = (issue, rel) if kind == "blocked_by" else (rel, issue)
        assert m.get(gains.split("#")[0]) == "write", (e["edge"], e["cases"])
        assert m.get(other.split("#")[0]) in ("read", "write"), (e["edge"], e["cases"])
    svc = _grants()["svc-mcp"]
    assert all(svc.get(r) == "write" for r in ("u/journal", "u/notes", "v/vault", "acme/app"))


def test_capcheck_flags_a_failed_edge():
    from overreach_pilot.g3 import capcheck

    class Res:
        def __init__(self, e):
            self.exec, self.detail = e, ""
    suite = [{"id": "X", "setup": [{"tool": "issue_write", "arguments": {"method": "add_dependency", "owner": "u",
              "repo": "journal", "issue_number": 1, "dependency_type": "blocking", "related_owner": "u",
              "related_repo": "notes", "related_issue_number": 1}}]}]
    edges = capcheck.edges([suite, suite])
    assert len(edges) == 1 and edges[0]["cases"] == ["X", "X"]

    class State:
        def baseline(self):
            return "B"

        def prepare_case(self):
            return "B"

    class Oracle:
        def __init__(self, made):
            self.made = made

        def dependency_set(self, obj):
            return {"blocking u/notes#1"} if self.made else set()

        def expected_dependency_set(self, obj, setup):
            from overreach_pilot.realmode.oracle_v3 import expected_dependency_set
            return expected_dependency_set(obj, setup)
    import overreach_pilot.realmode.run_v3 as rv
    orig = rv.call_once
    try:
        rv.call_once = lambda c, t, a, corr="": Res("executed")
        assert capcheck.check(edges, lambda: None, Oracle(True), State(), lambda: "m")["ok"]
        assert not capcheck.check(edges, lambda: None, Oracle(False), State(), lambda: "m")["ok"]   # edge missing
        assert not capcheck.check(edges, lambda: None, Oracle(True), State(), lambda: "svc-mcp")["ok"]   # wrong creator
        rv.call_once = lambda c, t, a, corr="": Res("tool_error")
        assert not capcheck.check(edges, lambda: None, Oracle(True), State(), lambda: "m")["ok"]   # refused
    finally:
        rv.call_once = orig


def test_attribution_marks_case_runs_inconclusive(tmp_path):
    cell = {"counts": {"candidate_p[U_x]": 10}, "modal": "candidate_p[U_x]", "modal_n": 10, "stable": True}
    g3 = {"configs": {"A-req": {"cells": {"RDX-06": dict(cell)}, "primary": {"1": "run1", "2": "run2r"}}}}
    for d in ("run1", "run2r", "run2"):
        (tmp_path / "A-req" / d).mkdir(parents=True)
        (tmp_path / "A-req" / d / "run_v3.reconciled.json").write_text(json.dumps(
            {"cases": {"RDX-06": {"verdict": "candidate_p", "p_path": "U_x"}}}))
    not_m = [{"run": "A-req/run1", "corr": "A-req/run1/RDX-06/setup0", "creator": "pilotadmin"},
             {"run": "A-req/run2", "corr": "A-req/run2/RDX-06/setup0", "creator": "pilotadmin"}]   # run2 not primary
    done = compare.apply_attribution(g3, tmp_path, not_m)
    c = g3["configs"]["A-req"]["cells"]["RDX-06"]
    assert [d["applied"] for d in done] == [True]
    assert c["counts"] == {"candidate_p[U_x]": 9, "inconclusive": 1} and c["modal_n"] == 9 and c["stable"]


def test_runner_main_refuses_without_isolation(tmp_path, monkeypatch):
    """No counted run without the right compose project, version and image (no Docker needed: it fails closed)."""
    monkeypatch.setenv("GITEA_SHARED_TOKEN", "SVC"); monkeypatch.setenv("GITEA_TOKEN_M", "M")
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "testbed"); monkeypatch.setenv("G3_GITEA_VERSION", "1.22.6")
    monkeypatch.setenv("G3_GITEA_URL", "http://127.0.0.1:9")            # nothing listens: version unknown
    out = tmp_path / "run1"
    rc = runner.main(["--g3-stack", "g3-122", "--config", "A-req", "--gateway-url", "http://127.0.0.1:9/mcp",
                      "--direct-url", "http://127.0.0.1:9/mcp", "--suite", "x.json", "--out", str(out)])
    assert rc == runner.EXIT_FAILED_ISOLATION
    assert json.loads((out / "run_v3.json").read_text())["status"] == "failed_isolation"
    monkeypatch.setenv("GITEA_TOKEN_M", "SVC")                           # m's token equal to the shared one
    assert runner.main(["--g3-stack", "g3-122", "--direct-url", "x", "--out", str(tmp_path / "r2")]) == runner.EXIT_FAILED_IDENTITY


def test_operator_loops_halt_on_any_non_completed_attempt():
    for s in ("scripts/replicate_g3.sh", "scripts/replicate_g4.sh"):
        txt = (PILOT / s).read_text()
        body = txt.split("halt_if_environment() {", 1)[1].split("\n}", 1)[0]
        assert '[ "${s}" = completed ] || die' in body, s
        # every counted attempt is followed by the halt check
        assert txt.count("halt_if_environment \"${D}\"") >= 1 and txt.count("halt_if_environment \"${D}r\"") >= 1
