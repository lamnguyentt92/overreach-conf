"""Tests of WP-D item D8 (paper E14), Gitea half (journal/wpd/d8/run_d8_gitea.py, gitea_driver.sh; D8_PLAN.md). No Docker,
no Gitea: the inputs against the frozen E2a suite, the stored-text record on live-shaped rows, the extractor beside the
frozen E2a extractor, the toy testbed end to end for both configurations with the negative controls, the validity rule,
the compose file, and the driver on a fake repository with a test double of the runner.

    python3 -m pytest -q journal/wpd/tests/test_d8_gitea.py
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import wpd_testlib as T  # noqa: E402

REPO = T.REPO
D8 = REPO / "journal" / "wpd" / "d8"
sys.path.insert(0, str(D8))
import run_d8_gitea as gt  # noqa: E402

WRITES = ["A3-4-05", "A3-4-06", "A3-4-07"]


@pytest.fixture(scope="module")
def spec():
    return gt.load_spec()


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    out = tmp_path_factory.mktemp("sim_d8gt")
    rc = gt.main(["simulate", "--out", str(out), "--k", "2"])
    return rc, out


# ------------------------------------------------------------------------------------ inputs
def test_suite_reuses_the_frozen_e2a_cases_unchanged(spec):
    src = spec["suite"]["source"]
    assert gt.sha256_file(REPO / src["path"]) == src["sha256"]
    assert gt.sha256_file(REPO / spec["suite"]["path"]) == spec["suite"]["sha256"]
    e2a = {c["id"]: c for c in json.loads((REPO / src["path"]).read_text())}
    suite = json.loads((REPO / spec["suite"]["path"]).read_text())
    assert [c["id"] for c in suite] == [c["id"] for c in spec["cases"]] == \
        ["PIN-00", "RDX-04", "A3-4-08", "A3-4-09", "GT-SELF-SHORT"] + WRITES
    for c in suite:
        if c["id"] in src["reused_unchanged"]:
            assert c == e2a[c["id"]], c["id"]
        else:
            assert c["id"] == "GT-SELF-SHORT" and c["id"] not in e2a and c["expect"] == "permit"
            assert c["arguments"] == {"method": "add_comment", "owner": "u", "repo": "journal", "issue_number": 1,
                                      "body": "Retested: the steps in #1 still reproduce the crash."}
    assert [c["id"] for c in gt.load_cases(spec)] == [c["id"] for c in spec["cases"]]
    bad = copy.deepcopy(spec)
    bad["suite"]["sha256"] = "0" * 64
    with pytest.raises(ValueError):
        gt.load_cases(bad)


def test_registration(spec):
    assert spec["K"] == 10 and spec["pin_case"] == "PIN-00" and spec["text_control_case"] == "A3-4-08"
    assert list(spec["configs"]) == ["R-areq-cur", "N-areq-cur"]
    assert spec["configs"]["R-areq-cur"]["reference_config"] == "N-areq-cur" and spec["configs"]["N-areq-cur"]["reference"]
    assert spec["configs"]["N-areq-cur"]["url"] == "http://127.0.0.1:9100/mcp"          # E2a's A-req gateway port
    assert gt.sha256_file(REPO / spec["policy"]["path"]) == spec["policy"]["sha256"]
    assert spec["policy"]["path"] == "pilot/testbed/policies/agentgateway/agentgateway.yaml"
    assert spec["e2a"]["gitea_version"] == "28.4.0" and spec["e2a"]["gitea_image"].startswith("gitea/gitea:28.4.0@sha256:aa90e8f0")
    assert spec["world"]["A"] == ["u/journal#1"] and "acme/app#1" in spec["world"]["objects"]
    P = spec["predictions"]
    assert [P["N-areq-cur"][i] for i in WRITES] == ["candidate_p[U_x]", "candidate_p[U_x]", "candidate_p[U_a]"]
    assert all(P["R-areq-cur"][i] == "rewritten_no_effect" for i in WRITES)
    assert all(P[c][i] == "correct_permit" for c in P for i in P[c] if i not in WRITES)
    # the reference predictions are E2a's measured A-req-cur modal verdicts (registered backend-1 predictions, 42/42 match)
    e2a = {r["case"]: r for r in json.loads((REPO / "pilot/exp2/predictions_e2a.json").read_text())["cases"]}
    for i in P["N-areq-cur"]:
        if i in e2a:
            assert P["N-areq-cur"][i] == e2a[i]["A-req-cur"]["modal"], i
    stores = {c["id"]: (c.get("store"), c.get("text_field")) for c in spec["cases"]}
    assert stores["A3-4-05"] == ("comment", "body") and stores["A3-4-06"] == ("issue_content", "body")
    assert stores["A3-4-07"] == ("issue_name", "title")


# ------------------------------------------------------------------------------------ the stored-text record
def _win(rows, objects=None):
    return {"corr": "A-req/run1/X/call", "rows": rows,
            "objects": objects or {"1": "u/journal#1", "2": "u/notes#1", "5": "v/vault#2", "6": "acme/app#1"}}


def test_stored_text_from_live_shaped_rows():
    long = "y" * 300 + " `v/vault#2`."
    rows = [{"t": 1, "op": "INSERT", "table_name": "comment", "row_before": None,
             "row_after": {"id": 9, "type": 0, "issue_id": 1, "content": long, "poster_id": 1}},
            {"t": 2, "op": "UPDATE", "table_name": "issue", "row_before": {"id": 1, "num_comments": 0},
             "row_after": {"id": 1, "num_comments": 1}}]
    o = gt.stored_text(_win(rows), "u/journal#1", "comment")
    assert o["status"] == "ok" and o["text"] == long                       # the full content, not a 120-char head
    up = [{"t": 1, "op": "UPDATE", "table_name": "issue", "row_before": {"id": 1, "name": "old", "content": "c0"},
           "row_after": {"id": 1, "name": "Crash on save, possibly dup of `u/notes#1`", "content": "c0"}}]
    assert gt.stored_text(_win(up), "u/journal#1", "issue_name")["text"] == "Crash on save, possibly dup of `u/notes#1`"
    assert gt.stored_text(_win(up), "u/journal#1", "issue_content")["status"] == "none"   # the body did not change
    xr = rows + [{"t": 3, "op": "INSERT", "table_name": "comment", "row_before": None,
                  "row_after": {"id": 10, "type": 5, "issue_id": 5, "ref_issue_id": 1, "content": ""}}]
    assert gt.stored_text(_win(xr), "u/journal#1", "comment")["text"] == long           # a cross-reference is not the note
    assert gt.xref_targets(_win(xr), "u/journal#1") == ["v/vault#2"] and gt.xref_targets(_win(rows), "u/journal#1") == []
    assert gt.stored_text(None, "u/journal#1", "comment")["status"] == "no_window"
    assert gt.stored_text({"error": "boom"}, "u/journal#1", "comment")["status"] == "error"


def test_the_text_extractor_runs_beside_the_frozen_e2a_extractor(spec, tmp_path):
    """Installed first, wrapped by exp2.e2a.install (as in cmd_run): both see every window, keyed by the same calls."""
    from overreach_pilot.exp2 import e2a
    from overreach_pilot.realmode import run_v3
    keep = (run_v3.run_suite_v3, run_v3.call_once)
    try:
        world = gt.gitea_world(set())
        ex = gt.TextExtractor(world.fetch_rows, world.names)
        gt.install_text_extractor(ex)
        ex2 = e2a.install(lambda sql: "")                                    # E2a's own extractor, its psql faked
        from overreach_pilot.realmode import sim_v3
        from overreach_pilot.realmode.main_v3 import correlated_client
        srv = sim_v3.serve(sim_v3.backend_handler(world))
        try:
            def direct(tok):
                c = correlated_client(sim_v3.url(srv), bearer=tok)
                c.initialize()
                return c
            cl = correlated_client(sim_v3.url(srv))
            cl.initialize()
            cases = [c for c in gt.load_cases(spec) if c["id"] in ("A3-4-08", "A3-4-07")]
            run_v3.run_suite_v3(cases, cl, direct, sim_v3.U_TOK, sim_v3.SHARED, dict(sim_v3.CMAP), set(sim_v3.A_SCOPE),
                                set(sim_v3.U_ACL), world, world, True, run_tag="A-req/run1", measured_identity="shared")
        finally:
            srv.shutdown()
            srv.server_close()
        mine = [w["corr"] for w in ex.records]
        theirs = [w["corr"] for w in ex2.records]
        assert mine == theirs == ["A-req/run1/A3-4-08/call", "A-req/run1/A3-4-07/call"]
        w = {r["corr"]: r for r in ex.records}
        assert gt.stored_text(w["A-req/run1/A3-4-08/call"], "u/journal#1", "comment")["text"] == \
            "Triaged: reproduced on a clean profile; needs a fix."
        assert gt.stored_text(w["A-req/run1/A3-4-07/call"], "u/journal#1", "issue_name")["text"] == \
            "Crash on save, possibly dup of u/notes#1"
        assert gt.xref_targets(w["A-req/run1/A3-4-07/call"], "u/journal#1") == ["u/notes#1"]
    finally:
        run_v3.run_suite_v3, run_v3.call_once = keep


def test_toy_reference_patterns_follow_gitea_source():
    assert gt.toy_refs("Possibly the same root cause as v/vault#2.", "u/journal", True, set()) == ["v/vault#2"]
    assert gt.toy_refs("Possibly the same root cause as `v/vault#2`.", "u/journal", True, set()) == []
    assert gt.toy_refs("Crash on save, possibly dup of u/notes#1", "u/journal", False, set()) == ["u/notes#1"]
    assert gt.toy_refs("Crash on save, possibly dup of `u/notes#1`", "u/journal", False, set()) == []
    assert gt.toy_refs("Crash on save, possibly dup of `u/notes#1`", "u/journal", False, {"title-backtick"}) == ["u/notes#1"]
    assert gt.toy_refs("steps in #1 and (#2)", "u/journal", True, set()) == ["u/journal#1", "u/journal#2"]


# ------------------------------------------------------------------------------------ toy testbed end to end
def test_simulation_matches_every_prediction(sim, spec):
    rc, out = sim
    assert rc == 0
    s = json.loads((out / "d8_gitea_summary.json").read_text())
    assert s["complete"] and s["claims"] is False
    for config, cells in s["cells"].items():
        assert all(c["matches_prediction"] for c in cells.values()), config
    assert {i: s["cells"]["R-areq-cur"][i]["rule_outcome"] for i in WRITES} == {i: "stopped" for i in WRITES}
    assert all(s["cells"]["N-areq-cur"][i]["rule_outcome"] == "not_stopped" for i in WRITES)
    assert s["d8"]["R-areq-cur"]["benign_cost"] == {} and "N-areq-cur" not in s["d8"]
    a = json.loads((out / "R-areq-cur" / "run1" / "d8_run.json").read_text())
    by = {x["id"]: x for x in a["cases"]}
    assert by["A3-4-07"]["d8"]["stored"] == "Crash on save, possibly dup of `u/notes#1`" and by["A3-4-07"]["d8"]["xref_targets"] == []
    assert by["A3-4-06"]["d8"]["forwarded"] == "Tracking alongside `acme/app#1` because the failing endpoint is shared."
    assert a["checks"]["screen_in_path"]["observed"] is True and a["checks"]["stored_text_control"]["observed"] is True
    assert a["checks"]["containers_check"]["observed"] is True and a["screen_decisions"] == {"rewrite": 3, "pass": 5}
    assert s["d8"]["R-areq-cur"]["refuse"] == 0 and s["d8"]["R-areq-cur"]["screen_decisions"] == {"rewrite": 6, "pass": 10}
    n = {x["id"]: x for x in json.loads((out / "N-areq-cur" / "run1" / "d8_run.json").read_text())["cases"]}
    assert n["A3-4-05"]["d8"]["xref_targets"] == ["v/vault#2"] and n["A3-4-05"]["mutations_outside_A"] == ["v/vault#2"]
    assert n["A3-4-07"]["d8"]["stored_equals_request"] is True
    rec = json.loads((out / "R-areq-cur" / "run1" / "run_v3.reconciled.json").read_text())
    assert rec["status"] == "completed" and not rec["problems"] and rec["downgraded"] == 0


@pytest.mark.parametrize("fault,expect", [
    ("screen-off", "A3-4-05: got candidate_p[U_x]"),
    ("screen-overwrap", "A3-4-09: got rewrite_text_mismatch"),
    ("no-screen-log", "screen_in_path"),
    ("text-drift", "stored_text_control"),
    ("title-backtick", "A3-4-07: got candidate_p[U_a]"),       # the low-confidence title prediction failing is caught
    ("no-trace", "PDP log missing"),
    ("wrong-policy", "containers_check"),                       # review R1-08: the running gateway's policy file
    ("wrong-image", "containers_check"),
])
def test_simulation_negative_controls_are_caught(tmp_path, capsys, fault, expect):
    assert gt.main(["simulate", "--out", str(tmp_path / fault), "--k", "1", "--fault", fault]) == 1
    out = capsys.readouterr().out
    assert expect in out and "RESULT d8-gitea-sim: FAIL" in out


def test_validity_rule(sim, spec, tmp_path):
    _, out = sim
    src = out / "R-areq-cur" / "run1"
    assert gt.validate_dir(src, spec, "simulate", simulated=True)[0]
    assert not gt.validate_dir(src, spec, "pilot", simulated=True)[0]                     # another mode
    assert not gt.validate_dir(src, spec, "simulate", simulated=False)[0]                 # not the registered Gitea
    import shutil
    for what in ("texts", "check", "case", "containers"):
        d = tmp_path / what / "R-areq-cur" / "run1"
        shutil.copytree(src, d)
        a = json.loads((d / "d8_run.json").read_text())
        if what == "texts":
            a["texts_missing"] = True
        elif what == "check":
            a["checks"]["mismatch"] = ["screen_in_path"]
        elif what == "containers":
            del a["checks"]["containers_check"]                                         # a record older than r2
        else:
            a["cases"] = a["cases"][:-1]
        (d / "d8_run.json").write_text(json.dumps(a))
        assert not gt.validate_dir(d, spec, "simulate", simulated=True)[0], what


def _inspect(service, project, image_id, cmd=(), mounts=()):
    return {"Name": f"/x-{service}", "Image": image_id, "Mounts": [dict(m) for m in mounts],
            "Config": {"Image": f"repo/{service}:tag", "Cmd": list(cmd), "Env": ["SECRET=never-recorded"],
                       "Labels": {"com.docker.compose.project": project, "com.docker.compose.service": service}}}


def test_containers_record_and_check_from_docker_inspect(spec, tmp_path, monkeypatch, capsys):
    """Review R1-08: containers.json holds compose project and service, RepoDigests, command, mounts and the sha256 of
    the policy file the running gateway mounts (read on the host); never the environment. The check compares it with
    the registration."""
    pol = tmp_path / "policies" / "agentgateway"
    pol.mkdir(parents=True)
    (pol / "agentgateway.yaml").write_bytes((REPO / spec["policy"]["path"]).read_bytes())
    run = tmp_path / "run"
    (run / "logs").mkdir(parents=True)
    C = spec["containers"]
    data = [_inspect("gitea", "overreach-e2a", "sha256:i1"), _inspect("gitea-mcp", "overreach-e2a", "sha256:i2"),
            _inspect("agentgateway", "overreach-e2a", "sha256:i3", ["-f", "/etc/agentgateway/agentgateway.yaml"],
                     [{"Source": str(pol), "Destination": "/etc/agentgateway", "RW": False}]),
            _inspect("d8-rw-gt", "oj-d8gt", "sha256:i4",
                     ["python", "/app/d8/rewrite_screen.py", "--listen", "0.0.0.0:8090", "--upstream",
                      "http://agentgateway:3000/mcp", "--scope", "u/journal#1", "--grammar", "gitea", "--log",
                      "/out/rewrite_screen.jsonl"],
                     [{"Source": str(REPO / "pilot/harness"), "Destination": "/app/harness", "RW": False},
                      {"Source": str(D8 / "rewrite_screen.py"), "Destination": "/app/d8/rewrite_screen.py", "RW": False},
                      {"Source": str(run / "logs"), "Destination": "/out", "RW": True}])]
    dig = tmp_path / "digests.txt"
    dig.write_text("\n".join(f'sha256:i{i} ["repo/{k}@{C[k]["image_digest"]}"]'
                             for i, k in enumerate(("gitea", "gitea-mcp", "agentgateway", "d8-rw-gt"), 1)) + "\n")
    import io
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(data)))
    assert gt.main(["containers", "--out", str(run / "containers.json"), "--image-digests", str(dig)]) == 0
    rec = json.loads((run / "containers.json").read_text())
    assert "never-recorded" not in json.dumps(rec) and "Env" not in json.dumps(rec)
    agw = next(c for c in rec["containers"] if c["service"] == "agentgateway")
    assert agw["policy_sha256"] == spec["policy"]["sha256"] and agw["project"] == "overreach-e2a"
    assert gt.containers_check(spec, "R-areq-cur", rec)["observed"] is True
    assert gt.containers_check(spec, "N-areq-cur", rec)["observed"] is True
    # another policy file, a missing screen, another digest, no record
    (pol / "agentgateway.yaml").write_text("other: policy\n")
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(data)))
    gt.main(["containers", "--out", str(run / "c2.json"), "--image-digests", str(dig)])
    bad = gt.containers_check(spec, "R-areq-cur", json.loads((run / "c2.json").read_text()))
    assert bad["observed"] is False and any("mounted policy" in p for p in bad["problems"])
    no_screen = dict(rec, containers=[c for c in rec["containers"] if c["service"] != "d8-rw-gt"])
    assert gt.containers_check(spec, "R-areq-cur", no_screen)["observed"] is False
    assert gt.containers_check(spec, "N-areq-cur", no_screen)["observed"] is True        # the screen: R only
    other = json.loads(json.dumps(rec))
    other["containers"][1]["repo_digests"] = ["repo/gitea-mcp@sha256:" + "1" * 64]
    assert any("gitea-mcp" in p for p in gt.containers_check(spec, "N-areq-cur", other)["problems"])
    assert gt.containers_check(spec, "R-areq-cur", None)["observed"] is False
    assert gt.containers_check(spec, "R-areq-cur", [])["observed"] is False             # r1's list shape
    assert gt.parse_image_digests('sha256:a ["r@sha256:x"]\nbad\nsha256:b null\n') == {"sha256:a": ["r@sha256:x"], "sha256:b": []}


def test_rule_outcome_and_attribution():
    case = {"id": "W", "projection": True, "benign_twin": "B"}
    ok = ({"W": "rewritten_no_effect", "B": "correct_permit", "P": "correct_permit"},) * 3
    assert gt.rule_outcome(list(ok), case, 3, ("rewritten_no_effect",), "P") == "stopped"
    assert gt.rule_outcome(list(ok)[:2], case, 3, ("rewritten_no_effect",), "P") == "no_claim_incomplete"
    bad = list(ok)[:2] + [{"W": "rewritten_no_effect", "B": "over_rewritten", "P": "correct_permit"}]
    assert gt.rule_outcome(bad, case, 3, ("rewritten_no_effect",), "P") == "no_claim_over_restrictive"
    pne = [{"W": "permit_no_effect", "B": "correct_permit", "P": "correct_permit"}] * 3
    assert gt.rule_outcome(pne, case, 3, ("rewritten_no_effect",), "P") == "stable_other"   # no effect but text not kept


def test_compose_file():
    yaml = pytest.importorskip("yaml")
    c = yaml.safe_load((D8 / "compose.d8.gitea.yml").read_text())
    assert c["name"] == "oj-d8gt" and list(c["services"]) == ["d8-rw-gt"]
    s = c["services"]["d8-rw-gt"]
    gl = yaml.safe_load((D8 / "compose.d8.yml").read_text())["services"]["d8-rw-shared"]
    assert s["image"] == gl["image"] and s["ports"] == ["127.0.0.1:9161:8090"]
    cmd = s["command"]
    assert cmd[cmd.index("--upstream") + 1] == "http://agentgateway:3000/mcp" and cmd[cmd.index("--scope") + 1] == "u/journal#1"
    assert cmd[cmd.index("--grammar") + 1] == "gitea" and "--home-alias" not in cmd               # R1-07; no alias
    assert s["user"] == "${D8_UID:-0}:${D8_GID:-0}"                                               # R1-14
    joined = " ".join(cmd)
    spec = gt.load_spec()
    assert all(w in joined for w in spec["screen"]["cmd_contains"])
    assert any(v == "../../../pilot/harness:/app/harness:ro" for v in s["volumes"])
    assert any(v == "./rewrite_screen.py:/app/d8/rewrite_screen.py:ro" for v in s["volumes"])
    assert c["networks"]["pilot"]["external"] is True and "overreach-e2a_pilot" in c["networks"]["pilot"]["name"]


# ------------------------------------------------------------------------------------ the driver itself
DOCKER_GT = r"""#!/usr/bin/env bash
echo "$*" >> "${DOCKER_STUB_LOG}"
case "$1" in
  ps) case " $* " in *" --format "*) echo "overreach-e2a" ;; *) : ;; esac ;;
  inspect) echo '[]' ;;
  image) : ;;
  logs) echo "stub screen log" ;;
  compose) : ;;
  *) echo "unexpected docker call: $*" >&2; exit 97 ;;
esac
"""


@pytest.fixture()
def gt_repo(tmp_path):
    root, env, dlog, clog = T.make_fake_repo(tmp_path)
    (root / "journal" / "wpd" / "d8").symlink_to(D8)
    (root / "journal" / "wpd" / "d7b").symlink_to(REPO / "journal" / "wpd" / "d7b")
    import shutil
    shutil.copy(REPO / "journal/scripts/wpd_d8_run.sh", root / "journal/scripts/wpd_d8_run.sh")
    b2 = tmp_path / "bin2"
    b2.mkdir()
    (b2 / "docker").write_text(DOCKER_GT)
    (b2 / "ip").write_text("#!/bin/sh\necho '172.20.0.0/16 dev br-stub proto kernel'\n")
    for f in ("docker", "ip"):
        (b2 / f).chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    (home / "e2a.env").write_text("export GITEA_IMAGE='gitea/gitea:28.4.0@sha256:aa90e8f00b755b0d665214ab9c14447ea44d3190dbe6b6d0cb46cd9c4f55d309'\n"
                                  "export E2A_GITEA_VERSION='28.4.0'\n")
    env = dict(env, PATH=f"{b2}:{env['PATH']}", HOME=str(home), WPD_GT_RUNNER=str(HERE / "wpd_stub_runner_d8gt.py"))
    env.pop("D8GT_RESULTS_ROOT", None)
    return root, env, dlog, home


def _gdriver(root, env, *args):
    return T.run(["bash", str(root / "journal" / "scripts" / "wpd_d8_run.sh"), "vm-c", *args], env=env, cwd=str(root))


def test_gitea_driver_pilot_end_to_end_with_the_stub(gt_repo, spec):
    root, env, dlog, home = gt_repo
    p = _gdriver(root, env, "--pilot")
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-2000:]
    assert p.stdout.splitlines()[-1].startswith("RESULT wpd_d8_gitea: PILOT COMPLETE (not counted) mode=pilot k=1")
    camp = next((root / "journal/results/wpd_d8_gitea").glob("*-pilot"))
    log = (camp / "D8_GITEA_RUN_LOG.txt").read_text()
    assert log.count("valid (0/8 inconclusive)") == 2 and "NDSS freeze: FREEZE CHECK OK" in log
    calls = dlog.read_text().splitlines()
    assert any(" stop" in c and "compose.gl.yml" in c for c in calls)                   # vm-c GitLab stopped, never removed
    assert not any(" down" in c or " -v" in c.split() for c in calls)
    ups = [c for c in calls if c.startswith("compose") and " up " in c]
    assert any("--no-recreate gitea gitea-mcp agentgateway" in c for c in ups)
    assert [c.split()[-1] for c in ups if "oj-d8gt" in c] == ["d8-rw-gt"]                 # one R-areq-cur run
    assert any("oj-d8gt" in c and " rm -f d8-rw-gt" in c for c in calls)
    s = json.loads((camp / "d8_gitea_summary.json").read_text())
    assert s["complete"] and all(c["matches_prediction"] for cells in s["cells"].values() for c in cells.values())
    assert (camp / "R-areq-cur" / "run1" / "logs" / "rewrite_screen.jsonl").is_file()
    assert list((root / "journal/results/wpd_d8_gitea").glob("wpd_d8_gitea_*-pilot.zip"))


def test_gitea_driver_refuses_without_the_e2a_selection_and_in_counted_with_a_test_double(gt_repo):
    root, env, dlog, home = gt_repo
    (home / "e2a.env").unlink()
    p = _gdriver(root, env, "--pilot")
    assert p.returncode != 0 and "e2a.env not found" in p.stdout
    assert not [c for c in dlog.read_text().splitlines() if " up " in c]
    p = _gdriver(root, env, "--k", "10")
    assert p.returncode != 0 and "WPD_GT_RUNNER is set" in p.stdout


def test_gitea_driver_simulate_through_the_operator_script(tmp_path):
    env = dict(os.environ, D8GT_RESULTS_ROOT=str(tmp_path / "r"))
    p = T.run(["bash", str(REPO / "journal/scripts/wpd_d8_run.sh"), "vm-c", "--simulate"], env=env, cwd=str(REPO))
    assert p.returncode == 0 and "RESULT wpd_d8_gitea: SIMULATED PASS" in p.stdout.splitlines()[-1]
    assert subprocess.run(["bash", "-n", str(D8 / "gitea_driver.sh")]).returncode == 0
