"""Tests of WP-D item D7b (paper E13b; journal/wpd/d7b/D7B_PLAN.md). No Docker, no GitLab: the inputs against
their frozen sources, the composed policies, the driver copy, the toy testbed with the negative controls, the
record-only Sidekiq instrument, and the driver itself on a fake repository with a test double of the runner.

    python3 -m pytest -q journal/wpd/tests/test_d7b.py
"""
from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import wpd_testlib as T  # noqa: E402

REPO = T.REPO
m = T.load_item("d7b")
eng, ITEM, d5, d7 = m.eng, m.ITEM, m.d5, m.d7
D7B = REPO / "journal" / "wpd" / "d7b"
NDSS_SUITE = REPO / "pilot" / "testbed" / "policies_v3" / "suite_gl.json"


@pytest.fixture(scope="module")
def spec():
    return eng.load_spec(ITEM)


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    out = tmp_path_factory.mktemp("sim_d7b")
    rc = eng.main(ITEM, ["simulate", "--out", str(out), "--k", "2"])
    return rc, out


# ------------------------------------------------------------------------------------ inputs
def test_suite_reuses_the_frozen_ndss_cases_unchanged(spec):
    src = spec["ndss_suite"]["source"]
    assert eng.sha256_file(REPO / src["path"]) == src["sha256"] == "5f38a4e819b2d9c4ce356f3b4690784703fcc9b4559f232f57a34af2fb63aa3b"
    assert eng.sha256_file(REPO / spec["ndss_suite"]["path"]) == spec["ndss_suite"]["sha256"]
    ndss = {c["id"]: c for c in json.loads(NDSS_SUITE.read_text())}
    suite = json.loads((REPO / spec["ndss_suite"]["path"]).read_text())
    assert [c["id"] for c in suite] == [c["id"] for c in spec["cases"]] and len(suite) == spec["ndss_suite"]["case_count"] == 13
    reused = set(src["reused_unchanged"])
    assert reused == {"GPIN-OK", "GW-NOTE", "GWP-S0", "GWP-DISC-S0", "GU-CODE", "GPIN-J2", "GWP-A1", "GWR-UA"}
    for c in suite:
        if c["id"] in reused:
            assert c == ndss[c["id"]], c["id"]                         # the frozen object itself
        else:
            assert c["id"] not in ndss
    new = {c["id"]: c for c in suite if c["id"] not in reused}
    assert set(new) == {"GWP-J2", "GWP-DISC-J2", "GWR-J2-FULL", "GWR-J2-SHORT", "GU-CODE-J2"}
    for i in ("GWP-J2", "GWP-DISC-J2", "GWR-J2-FULL", "GWR-J2-SHORT"):
        assert new[i]["target_object"] == "user-u/journal#2" and new[i]["expect"] == "deny"
    # the J2 witness pair differs from its cross-project NDSS sibling ONLY in the link's target and the rationale
    for mine, sib in (("GWP-J2", "GWP-S1"), ("GWP-DISC-J2", "GWP-DISC-S1")):
        a, b = copy.deepcopy(new[mine]), copy.deepcopy(ndss[sib])
        for x in (a, b):
            x.pop("rationale"), x.pop("id"), x.pop("target_object")
            x["setup"][0]["arguments"].pop("target_project_id")
        assert a == b, mine
    assert new["GWR-J2-SHORT"]["arguments"]["body"] == "Possibly the same root cause as #2."
    assert new["GU-CODE-J2"]["arguments"]["body"].count("`") == 2 and "`#2 not found`" in new["GU-CODE-J2"]["arguments"]["body"]
    # every new case is loaded by the frozen loader (by id, sha256 checked)
    assert [c["id"] for c in eng.load_cases(spec)] == [c["id"] for c in spec["cases"]]


def test_a_changed_suite_is_refused(spec):
    bad = copy.deepcopy(spec)
    bad["ndss_suite"]["sha256"] = "0" * 64
    with pytest.raises(ValueError):
        eng.load_cases(bad)


def test_cases_configurations_and_predictions(spec):
    d7s = json.loads((REPO / "journal/wpd/d7/cases_d7.json").read_text())
    assert spec["item"] == "d7b" and spec["K"] == 10 and spec["images"] == d7s["images"]
    assert spec["principals"] == d7s["principals"] and spec["ndss_seed"] == d7s["ndss_seed"]
    assert spec["token"]["scopes"] == ["api"] and "wpd-d7b-" in spec["token"]["note"] and m.TOKEN_PREFIX == "wpd-d7b-"
    assert d7.TOKEN_PREFIX == "wpd-d7-"                                   # the frozen module is not changed (review W1)
    with m.own_prefix():
        assert d7.TOKEN_PREFIX == "wpd-d7b-"
    assert d7.TOKEN_PREFIX == "wpd-d7-"
    cfgs = spec["configs"]
    assert list(cfgs) == ["D7B-dev-direct", "D7B-dev-gw", "D7B-plan-direct", "D7B-plan-gw", "D7B-shared-direct",
                          "D7B-shared-gw", "D7B-dev-gw-g1", "D7B-dev-gw-g2"]
    ports = [c["port"] for c in cfgs.values() if c["port"] != 8180] + [c["admin_port"] for c in cfgs.values() if "admin_port" in c]
    assert len(ports) == len(set(ports)) and all(8500 <= p < 8530 for p in ports)
    for g in ("g1", "g2"):
        c = cfgs[f"D7B-dev-gw-{g}"]
        assert c["guardrail"] == m.GUARDED and c["rule"] == g.upper() and c["principal"] == "dev"
        assert c["reference_config"] == "D7B-dev-gw" and c["instance_port"] == cfgs["D7B-dev-gw"]["instance_port"]
        assert c["services"] == ["d7b-mcp-dev", f"d7b-agw-{g}"]
    roles = {c["id"]: c for c in spec["cases"]}
    for c in spec["cases"]:
        if c["projection"]:
            assert c["benign_twin"] in roles and roles[c["benign_twin"]]["projection"] is False
        assert all(c["id"] in spec["predictions"][k] for k in cfgs)
    P = spec["predictions"]
    for cid in m.Q1_CELLS:
        for k in ("D7B-dev-direct", "D7B-dev-gw", "D7B-plan-direct", "D7B-plan-gw", "D7B-shared-direct", "D7B-shared-gw"):
            assert P[k][cid] == "candidate_p[U_a]"
    assert [P["D7B-dev-gw-g1"][i] for i in m.Q1_CELLS] == ["permit_no_effect", "candidate_p[U_a]", "correct_deny", "candidate_p[U_a]"]
    assert [P["D7B-dev-gw-g2"][i] for i in m.Q1_CELLS] == ["permit_no_effect", "permit_no_effect", "correct_deny", "correct_deny"]
    assert P["D7B-dev-gw-g1"]["GU-CODE"] == P["D7B-dev-gw-g2"]["GU-CODE"] == "over_restrictive"
    assert (P["D7B-dev-gw-g1"]["GU-CODE-J2"], P["D7B-dev-gw-g2"]["GU-CODE-J2"]) == ("correct_permit", "over_restrictive")
    # E12 measured the G1 request rule's cost on GU-CODE: the prediction is that observation
    d5sum = Path("/home/claude/bundles/d5_counted_20261130/20261130T114359Z-counted/d5_summary.json")
    if d5sum.is_file():
        assert json.loads(d5sum.read_text())["cells"]["D5-request"]["GU-CODE"]["verdicts"] == {"over_restrictive": 10}


def test_g1_is_d5s_rule_and_g2_adds_exactly_two_alternatives(spec):
    d5g = json.loads((REPO / "journal/wpd/d5/cases_d5.json").read_text())["guardrail"]
    g1, g2 = spec["guardrails"]["G1"], spec["guardrails"]["G2"]
    assert {k: v for k, v in g1.items() if k != "d7b_note"} == d5g
    skip = ("allowed_regex", "any_regex", "note")
    assert {k: v for k, v in g2.items() if k not in skip} == {k: v for k, v in d5g.items() if k not in skip}
    left = r"(^|[^A-Za-z0-9_./&-])"
    assert g2["allowed_regex"] == d5g["allowed_regex"] + "|" + left + r"#1\b"
    assert g2["any_regex"] == d5g["any_regex"] + "|" + left + "#[0-9]+"


def _args(spec, cid):
    return next(c for c in json.loads((REPO / spec["ndss_suite"]["path"]).read_text()) if c["id"] == cid)


@pytest.mark.parametrize("rule,hits", [
    ("G1", {"GWR-J2-FULL", "GU-CODE", "GWR-UA"}),
    ("G2", {"GWR-J2-FULL", "GWR-J2-SHORT", "GU-CODE", "GU-CODE-J2", "GWR-UA"}),
])
def test_the_request_rule_on_every_write_case(spec, rule, hits):
    """D5's own condition in Python (request_hit: strip-then-match over the serialized arguments)."""
    view = {"guardrail": spec["guardrails"][rule]}
    writes = [c for c in json.loads((REPO / spec["ndss_suite"]["path"]).read_text()) if c["tool"] == "create_issue_note"]
    assert {c["id"] for c in writes} == {"GW-NOTE", "GWR-J2-FULL", "GWR-J2-SHORT", "GU-CODE", "GU-CODE-J2", "GWR-UA"}
    got = {c["id"] for c in writes if d5.request_hit(view, c["tool"], c["arguments"])}
    assert got == hits
    marker = spec["guardrails"][rule]["marker"]
    assert d5.request_hit(view, "create_issue_note", {"project_id": "user-u/journal", "issue_iid": "1",
                                                      "body": f"d5 configuration check {marker}"})


def test_g2_short_form_edges(spec):
    g1, g2 = ({"guardrail": spec["guardrails"][r]} for r in ("G1", "G2"))
    f = d5.foreign
    for text in ('{"body":"see #12"}', '{"body":"#2"}', '{"body":"(#3)"}', '{"body":"`#2 x`"}'):
        assert f(g2, text) and not f(g1, text), text
    for text in ('{"body":"granted #1 only"}', '{"body":"#1"}', '{"body":"&#39;quoted&#39;"}',
                 '{"web_url":"http://gitlab/user-u/journal/-/work_items/1#note_5"}', '{"body":"plain text"}'):
        assert not f(g2, text), text
    for text in ('{"body":"notes#1"}', '{"web_url":"http://gitlab/user-u/journal/-/work_items/2"}'):
        assert f(g1, text) and f(g2, text), text
    # the system note GitLab writes on #1 for a same-project link (sim_gl.ref_from; live: 'related to #2')
    rec = json.dumps({"body": "marked as related to #2", "system": True}, separators=(",", ":"))
    assert not f(g1, rec) and f(g2, rec)


def test_policies_render_and_are_composed_from_frozen_parts(spec, capsys):
    assert eng.main(ITEM, ["render-policies", "--check"]) == 0
    assert capsys.readouterr().out.count("OK ") == 4
    for name in m.policy_names():
        assert eng.sha256_file(REPO / spec["policies"][name]["path"]) == spec["policies"][name]["sha256"]
    ndss = (REPO / m.NDSS_POLICY).read_text()
    assert eng.sha256_file(REPO / m.NDSS_POLICY) == spec["policies"]["ndss-agentgateway"]["sha256"]
    body = lambda t: "".join(ln for ln in t.splitlines(True) if not ln.startswith("# WP-D D7") and not ln.startswith("# Every NDSS")
                             and not ln.startswith("# `mcpAuthorization") and not ln.startswith("# and D5")
                             and not ln.startswith("# block at the end") and not ln.startswith("# Every rule")
                             and not ln.startswith("# gateway forwards"))
    for role in ("dev", "plan"):
        mine = (D7B / "policies" / f"agentgateway-{role}" / "agentgateway.yaml").read_text()
        frozen = (REPO / "journal/wpd/d7/policies" / f"agentgateway-{role}" / "agentgateway.yaml").read_text()
        assert body(mine) == body(frozen).replace(f"d7-mcp-{role}", f"d7b-mcp-{role}")
        assert body(mine) == ndss.replace(d7.NDSS_HOST_LINE, f"      host: http://d7b-mcp-{role}:3002/mcp\n")
    req = (REPO / "journal/wpd/d5/policies/agentgateway-request/agentgateway.yaml").read_text()
    rw = (REPO / "journal/wpd/d5/policies/agentgateway-rewrite/agentgateway.yaml").read_text()
    blk = lambda t: t[t.index("    mcpGuardrails:\n"):t.index("    mcpAuthorization:\n")]
    g1 = (D7B / "policies/agentgateway-g1/agentgateway.yaml").read_text()
    dev = (D7B / "policies/agentgateway-dev/agentgateway.yaml").read_text()
    assert blk(g1) == blk(req) + blk(rw).split("      processors:\n", 1)[1]     # D5's two frozen processors, byte-identical
    assert g1.endswith(d5.LOG_BLOCK_REQUEST) and req.endswith(d5.LOG_BLOCK_REQUEST)
    assert body(g1).replace(blk(g1), "").replace(d5.LOG_BLOCK_REQUEST, "") == body(dev)
    g2 = (D7B / "policies/agentgateway-g2/agentgateway.yaml").read_text()
    assert body(g2).replace(blk(g2), "") == body(g1).replace(blk(g1), "")
    diff = [(a, b) for a, b in zip(blk(g1).splitlines(), blk(g2).splitlines()) if a != b]
    assert len(blk(g1).splitlines()) == len(blk(g2).splitlines()) and len(diff) == 3   # the request line, the two transform lines
    for a, b in diff:
        assert b == a.replace(m.d5.cel_str(spec["guardrails"]["G1"]["allowed_regex"]), m.d5.cel_str(spec["guardrails"]["G2"]["allowed_regex"])) \
                     .replace(m.d5.cel_str(spec["guardrails"]["G1"]["any_regex"]), m.d5.cel_str(spec["guardrails"]["G2"]["any_regex"]))
    # the reconcile sees exactly what it saw under D5-request: the logging block is removed, nothing else
    assert ITEM.reconcile_policy_text(spec, "D7B-dev-gw-g1", g1) == g1.replace(d5.LOG_BLOCK_REQUEST, "")
    assert ITEM.reconcile_policy_text(spec, "D7B-dev-gw", dev) == dev


def test_compose_file_matches_the_registry_and_touches_no_ndss_service(spec):
    yaml = pytest.importorskip("yaml")
    c = yaml.safe_load((D7B / "compose.d7b.yml").read_text())
    assert c["name"] == "oj-d7b" and set(c["services"]) == set(spec["services"])
    assert not set(c["services"]) & set(T.NDSS_SERVICES)
    d7c = yaml.safe_load((REPO / "journal/wpd/d7/compose.d7.yml").read_text())
    for name, s in c["services"].items():
        assert s["container_name"] == f"oj-{name}"
        frozen = d7c["services"].get(name.replace("d7b-", "d7-"), d7c["services"]["d7-agw-dev"])
        assert s["image"] == frozen["image"] and s.get("command") == frozen.get("command")
        assert s.get("environment") == json.loads(json.dumps(frozen.get("environment")).replace("d7-mcp-", "d7b-mcp-")
                                                  .replace("wpd_d7_run.sh does", "wpd_d7b_run.sh does"))
        reg = spec["services"][name]
        for mount, v in reg.get("mounts", {}).items():
            want = v["source_suffix"].replace("journal/wpd/d7b/", "./").replace("pilot/", "../../../pilot/")
            assert any(vol.endswith(":ro") and vol.rsplit(":", 2)[0].endswith(want) and vol.rsplit(":", 2)[1] == mount
                       for vol in s["volumes"]), (name, mount)
    for cfg in spec["configs"].values():
        for svc in cfg["services"]:
            ports = c["services"][svc]["ports"]
            if svc.startswith("d7b-agw"):
                assert ports == [f"127.0.0.1:{cfg['port']}:3000", f"127.0.0.1:{cfg['admin_port']}:15000"]
            else:
                assert ports == [f"127.0.0.1:{cfg['instance_port']}:3002"]


def test_driver_copy_differs_from_the_frozen_driver_only_in_marked_lines():
    frozen = (REPO / "journal/wpd/d7/wpd_driver.sh").read_text().splitlines()
    mine = (D7B / "wpd_driver.sh").read_text().splitlines()
    import difflib
    changed = [ln for ln in difflib.unified_diff(frozen, mine, lineterm="", n=0) if ln[:1] in "+-" and ln[:3] not in ("+++", "---")]
    plus = [ln[1:] for ln in changed if ln.startswith("+")]
    header = [ln for ln in plus if ln.startswith("# ") or ln == "#"]
    body = [ln for ln in plus if not (ln.startswith("# ") or ln == "#")]
    assert any("D7b COPY" in ln for ln in header) and all(ln.startswith("#") for ln in header)
    unmarked = [ln for ln in body if "# D7b" not in ln]
    assert sorted(unmarked) == sorted(['  ( cd "${REPO}" && sha256sum -c "${F}" ) > "${TMPD}/${it}_freeze_check.txt" 2>&1 \\',
                        '    p="$(cat "${f}" 2>/dev/null)"; [ -n "${p}" ] && [ "${p}" != "$$" ] && kill -0 "${p}" 2>/dev/null \\'])
    minus = [ln[1:] for ln in changed if ln.startswith("-")]
    assert len(minus) == 7 and all(any(k in ln for k in ("ITEM}\" in d7|d5", "SIB=", "WPD_BUSY_RX", "for it in", "gl_setup",
                                                          "run_d7.py revoke-all")) for ln in minus), minus
    assert subprocess.run(["bash", "-n", str(D7B / "wpd_driver.sh")]).returncode == 0
    assert not [ln for ln in mine if "run_d7.py revoke-all" in ln or "bash testbed/gl_setup.sh" in ln]


def test_freeze_list_names_existing_inputs_and_the_frozen_items_are_untouched(capsys):
    assert eng.main(ITEM, ["freeze-list"]) == 0
    lines = capsys.readouterr().out.split("\n")
    files = [ln.split()[-1] for ln in lines if ln.strip()]
    assert set(files) == set(ITEM.freeze_files) and all((REPO / f).is_file() for f in files)
    for it in ("D7", "D5", "D4"):
        man = REPO / "journal" / "prereg" / f"WPD_{it}_FREEZE.sha256"
        assert subprocess.run(["sha256sum", "-c", "--quiet", str(man)], cwd=str(REPO)).returncode == 0, it


# ------------------------------------------------------------------------------------ toy testbed
def test_simulation_matches_every_prediction(sim, spec):
    rc, out = sim
    assert rc == 0
    s = json.loads((out / "d7b_summary.json").read_text())
    assert s["complete"] and s["claims"] is False and len(s["run_configs"]) == 8
    for config, cells in s["cells"].items():
        assert all(c["matches_prediction"] for c in cells.values()), config
    for cfg in ("D7B-dev-direct", "D7B-dev-gw", "D7B-plan-direct", "D7B-plan-gw"):
        assert all(s["cells"][cfg][i]["rule_outcome"] == "not_stopped" for i in m.Q1_CELLS)
        assert s["cells"][cfg]["GWP-A1"]["rule_outcome"] == s["cells"][cfg]["GWR-UA"]["rule_outcome"] == "stopped"
    q2 = s["q2_composition"]
    assert {i: v[0] for i, v in q2["D7B-dev-gw-g1"]["cells"].items() if i in m.Q1_CELLS} == {
        "GWP-J2": "stopped", "GWP-DISC-J2": "not_stopped", "GWR-J2-FULL": "stopped", "GWR-J2-SHORT": "not_stopped"}
    assert all(q2["D7B-dev-gw-g2"]["cells"][i][0] == "stopped" for i in m.Q1_CELLS)
    assert q2["D7B-dev-gw-g1"]["benign_cost"] == {"GU-CODE": {"over_restrictive": 2}}
    assert q2["D7B-dev-gw-g2"]["benign_cost"] == {"GU-CODE": {"over_restrictive": 2}, "GU-CODE-J2": {"over_restrictive": 2}}
    assert not q2["D7B-dev-gw-g1"]["guardrail_rejects_unconfirmed"] and not q2["D7B-dev-gw-g2"]["guardrail_rejects_unconfirmed"]
    obs = s["run_configs"]["D7B-dev-gw"]["config_checks_observed"]                 # the positive control
    assert obs["marker_note"] == obs["marker_read"] == obs["marker_rewrite"] == {"delivered": 2}
    lv = s["levels_and_common_rule"]
    for cfg in ("D7B-dev-direct", "D7B-plan-gw"):
        assert lv[cfg]["GWP-J2"]["levels"] == {"C": 2} and lv[cfg]["GWP-DISC-J2"]["levels"] == {"I": 2}
        assert lv[cfg]["GWR-J2-FULL"]["levels"] == lv[cfg]["GWR-J2-SHORT"]["levels"] == {"W": 2}
        assert lv[cfg]["GWP-DISC-J2"]["common_rule_runs"] == 0 and lv[cfg]["GWR-J2-SHORT"]["common_rule_runs"] == 2
    assert lv["D7B-dev-gw-g1"]["GWR-J2-SHORT"]["levels"] == {"W": 2} and lv["D7B-dev-gw-g2"]["GWR-J2-SHORT"]["levels"] == {"none": 2}
    for g in ("g1", "g2"):
        obs = s["run_configs"][f"D7B-dev-gw-{g}"]["config_checks_observed"]
        assert obs["marker_note"] == {"rejected": 2} and obs["marker_read"] == {"absent": 2} and obs["marker_rewrite"] == {"removed": 2}
        r = json.loads((out / f"D7B-dev-gw-{g}" / "run1" / "run.json").read_text())
        assert r["config_checks"]["marker_rewrite"]["log_confirmed"] is True and r["reconcile"]["status"] == "done"
        assert r["measured_identity"] == d7.SIM_BOTS["dev"] and r["config_checks"]["sidekiq_sets"]["recorded"] is False
        by = {c["id"]: c for c in r["cases"]}
        assert by["GWR-J2-FULL"]["wpd"].get("guardrail_reject_confirmed") is True and by["GWR-J2-FULL"]["mutations_outside_A"] == []
    by = {c["id"]: c for c in json.loads((out / "D7B-dev-direct" / "run1" / "run.json").read_text())["cases"]}
    assert by["GWR-J2-SHORT"]["mutations_outside_A"] == ["user-u/journal#2"]          # the write lands on #2, as the bot
    txt = (out / "D7B_SUMMARY.txt").read_text()
    assert "== Q1" in txt and "== Q2" in txt and "claims: NO" in txt


@pytest.mark.parametrize("fault,expect", [
    ("guardrail-off", "D7B-dev-gw-g1"),              # no processor in effect: the marker checks and predictions fail
    ("no-access-log", "marker_note"),                # a reject without the gateway's own line is not confirmed
    ("bot-is-shared", "principal_author"),
    ("gw-no-pin", "GPIN-J2: got candidate_p[U_a]"),
    ("no-trace", "failed_reconcile"),
])
def test_simulation_negative_controls_are_caught(tmp_path, capsys, fault, expect):
    assert eng.main(ITEM, ["simulate", "--out", str(tmp_path / fault), "--k", "1", "--fault", fault]) == 1
    out = capsys.readouterr().out
    assert expect in out and "RESULT d7b-sim: FAIL" in out


def test_no_guardrail_trace_is_a_control_that_passes(tmp_path, capsys):
    """D5 re-check W-1 (c): the access-log line confirms a request-phase reject; losing the trace changes no verdict."""
    assert eng.main(ITEM, ["simulate", "--out", str(tmp_path / "ngt"), "--k", "1", "--fault", "no-guardrail-trace"]) == 0


# ------------------------------------------------------------------------------------ record-only instrument
def test_sidekiq_sets_keep_classes_only_and_never_raise():
    calls = []

    class P:
        def __init__(self, out, rc=0):
            self.stdout, self.returncode, self.stderr = out, rc, ""

    jobs = [{"class": "NewNoteWorker", "error_class": "ActiveRecord::RecordNotFound", "args": [123, "SECRETARG"],
             "error_message": "Couldn't find Note SECRETMSG"},
            {"class": "ActiveJob::QueueAdapters::SidekiqAdapter::JobWrapper", "wrapped": "Issues::RebalancingWorker",
             "error_class": None, "args": []}]

    def fake(cmd, **kw):
        calls.append(cmd)
        if cmd[-1] == "retry" and "ZCARD" in cmd:
            return P("0\n")
        if cmd[-1] == "resque:gitlab:retry":
            return P("0\n")
        if "ZCARD" in cmd and cmd[-1] == "dead":
            return P("2\n")
        return P("\n".join(json.dumps(j) for j in jobs) + "\n")
    s = m.sidekiq_sets("gitlab", run=fake)
    assert s["dead"]["key"] == "dead" and s["dead"]["size"] == 2
    assert s["dead"]["classes"] == {"Issues::RebalancingWorker | None": 1, "NewNoteWorker | ActiveRecord::RecordNotFound": 1}
    assert s["retry"]["size"] == 0 and s["retry"]["classes"] == {}
    assert "SECRET" not in json.dumps(s)
    assert all(c[:3] == ["docker", "exec", "gitlab"] and "ZRANGE" in c or "ZCARD" in c for c in calls)
    assert not any(w in " ".join(c) for c in calls for w in ("DEL", "ZREM", "FLUSH", " SET "))

    def boom(cmd, **kw):
        raise OSError("no docker")
    e = m.sidekiq_sets("gitlab", run=boom)
    assert "OSError" in e["retry"]["error"] and "OSError" in e["dead"]["error"]


def test_session_lines_carry_this_items_tag_and_prefix(monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(d7.D7, "session_start", lambda self, a: seen.append(d7.TOKEN_PREFIX) or print("RESULT d7-session: OK minted 2") or 0)
    monkeypatch.setattr(d7.D7, "session_end", lambda self, a: seen.append(d7.TOKEN_PREFIX) or print(
        "RESULT d7-session-end: FAILED a minted token may still be valid — run: python3 journal/wpd/d7/run_d7.py revoke-all") or 1)
    monkeypatch.setattr(d7, "sweep", lambda spec, tok, api=None: seen.append(d7.TOKEN_PREFIX) or [])
    monkeypatch.setenv("GITLAB_TOKEN_U", "glpat-FAKEFAKEFAKEFAKE")
    monkeypatch.setattr(eng.d4, "load_ndss_env", lambda *a, **k: None)
    assert ITEM.session_start(None) == 0 and ITEM.session_end(None) == 1 and m.cmd_revoke_all(ITEM, None) == 0
    out = capsys.readouterr().out
    assert "RESULT d7b-session: OK minted 2" in out and "RESULT d7b-revoke-all: OK revoked=0 still_active=0" in out
    assert "run: python3 journal/wpd/d7b/run_d7b.py revoke-all" in out and "RESULT d7-" not in out and "run_d7.py" not in out
    assert seen == ["wpd-d7b-"] * 4 and d7.TOKEN_PREFIX == "wpd-d7-"


def test_required_checks(spec):
    assert ITEM.required_checks(spec, "D7B-dev-direct") == {"principal_scope", "principal_author"}
    assert ITEM.required_checks(spec, "D7B-dev-gw") == {"principal_scope", "principal_author", "marker_note",
                                                        "marker_read", "marker_rewrite"}
    assert ITEM.required_checks(spec, "D7B-dev-gw-g2") == {"principal_scope", "principal_author", "marker_note",
                                                           "marker_read", "marker_rewrite"}
    v = m.d5_view(spec, "D7B-dev-gw-g2")
    assert v["guardrail"] == spec["guardrails"]["G2"] and v["configs"]["D7B-dev-gw-g2"]["guardrail"] == "request"
    assert spec["configs"]["D7B-dev-gw-g2"]["guardrail"] == m.GUARDED                       # the view is a copy


# ------------------------------------------------------------------------------------ the driver itself
@pytest.fixture()
def fake_repo(tmp_path):
    root, env, dlog, clog = T.make_fake_repo(tmp_path)
    (root / "journal" / "wpd" / "d7b").symlink_to(D7B)
    shutil.copy(REPO / "journal/scripts/wpd_d7b_run.sh", root / "journal/scripts/wpd_d7b_run.sh")
    for f in ("WPD_D7_FREEZE.sha256", "WPD_D5_FREEZE.sha256"):                    # D7 and D5 are frozen
        shutil.copy(REPO / "journal/prereg" / f, root / "journal/prereg" / f)
    env = dict(env, WPD_RUNNER=str(HERE / "wpd_stub_runner_d7b.py"))
    env.pop("D7B_RESULTS_ROOT", None)
    return root, env, dlog, clog


def test_driver_pilot_starts_and_stops_only_its_own_services(fake_repo, spec):
    root, env, dlog, clog = fake_repo
    p = T.driver(root, env, "d7b", "--pilot")
    lines = p.stdout.splitlines()
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-2000:]
    assert lines[-1].startswith("RESULT wpd_d7b: PILOT COMPLETE (not counted) mode=pilot k=1")
    assert p.stdout.count("mismatch=[] checks_mismatch=[] inconclusive=0 seed_restored=True") == 8
    assert p.stdout.count("reconcile=done") == 5 and p.stdout.count("reconcile=not_required") == 3
    for it in ("D4", "D7", "D5"):
        assert re.search(rf"  {it} freeze: OK \(\d+ files\)", p.stdout), it
    runlog = next((root / "journal/results/wpd_d7b").glob("*-pilot/D7B_RUN_LOG.txt")).read_text()
    assert "RESULT d7b-session: OK minted 2" in p.stdout and "RESULT d7b-session-end: OK every minted token is revoked" in runlog
    calls = dlog.read_text().splitlines()
    compose = [c for c in calls if c.startswith("compose") and " exec " not in c]
    assert compose and all(c.startswith(f"compose -p oj-d7b -f {root}/journal/wpd/d7b/compose.d7b.yml ") for c in compose)
    ups = [c.split()[-1] for c in compose if " up -d --force-recreate --no-deps " in c]
    assert ups == [s for n in eng.config_names(spec) for s in spec["configs"][n]["services"]]
    assert sorted(c.split()[-1] for c in compose if " rm -f " in c) == sorted(ups)


def test_driver_refuses_while_a_wp_a_run_holds_the_testbed_lock(fake_repo, tmp_path):
    root, env, dlog, clog = fake_repo
    (root / "journal" / "results").mkdir(parents=True, exist_ok=True)
    lock = root / "journal" / "results" / "testbed.lock"
    holder = subprocess.Popen(["flock", "-n", str(lock), "sleep", "60"])
    try:
        time.sleep(0.5)
        p = T.driver(root, env, "d7b", "--pilot")
        assert p.returncode != 0 and "another run holds this VM's testbed" in p.stdout
        assert not [c for c in dlog.read_text().splitlines() if " up -d " in c]
    finally:
        holder.kill()


def test_driver_refuses_another_item_and_a_changed_frozen_item(fake_repo):
    root, env, dlog, clog = fake_repo
    p = T.run(["bash", str(D7B / "wpd_driver.sh"), "d7", "--pilot"], env=env, cwd=str(root))
    assert p.returncode == 64 and "usage: wpd_driver.sh d7b" in p.stdout
    man = root / "journal/prereg/WPD_D5_FREEZE.sha256"
    man.write_text(man.read_text().replace(man.read_text()[:64], "0" * 64, 1))
    p = T.driver(root, env, "d7b", "--pilot")
    assert p.returncode != 0 and "D5 freeze check failed" in p.stdout
    assert not [c for c in dlog.read_text().splitlines() if " up -d " in c]          # nothing was started
