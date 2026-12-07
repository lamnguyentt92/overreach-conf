"""Tests of WP-D item D8 (paper E14), GitLab half (journal/wpd/d8/D8_PLAN.md). No Docker, no GitLab: the inputs against
their frozen sources, the registration and the compose file, the derived policy and driver copy, the stored-text
reader and the D8 text rule on live-shaped records, the toy testbed end to end for each configuration with the
negative controls, the session tags, the driver itself on a fake repository with a test double of the runner, and every
frozen manifest of earlier items.

    python3 -m pytest -q journal/wpd/tests/test_d8.py
"""
from __future__ import annotations

import copy
import difflib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import wpd_testlib as T  # noqa: E402

REPO = T.REPO
m = T.load_item("d8")
eng, ITEM, d7, d7b = m.eng, m.ITEM, m.d7, m.d7b
D8 = REPO / "journal" / "wpd" / "d8"
NDSS_SUITE = REPO / "pilot" / "testbed" / "policies_v3" / "suite_gl.json"
WRITES = ["GWR-UX", "GWR-UA", "GWR-UA-NS", "GWR-J2-FULL", "GWR-J2-SHORT", "GWR-MIX"]
BENIGN = ["GPIN-OK", "GW-NOTE", "GU-CODE", "GU-CODE-J2", "GU-CODE-LIST", "GU-SELF-SP", "GU-SELF-LS", "GU-SELF-NS",
          "GU-SELF-FULL", "GU-HEX"]


@pytest.fixture(scope="module")
def spec():
    return eng.load_spec(ITEM)


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    out = tmp_path_factory.mktemp("sim_d8")
    rc = eng.main(ITEM, ["simulate", "--out", str(out), "--k", "2"])
    return rc, out


# ------------------------------------------------------------------------------------ inputs
def test_suite_reuses_frozen_cases_unchanged_and_adds_seven(spec):
    src, srcb = spec["ndss_suite"]["source"], spec["ndss_suite"]["source_d7b"]
    assert eng.sha256_file(REPO / src["path"]) == src["sha256"] == "5f38a4e819b2d9c4ce356f3b4690784703fcc9b4559f232f57a34af2fb63aa3b"
    assert eng.sha256_file(REPO / srcb["path"]) == srcb["sha256"]
    assert srcb["sha256"] == json.loads((REPO / "journal/wpd/d7b/cases_d7b.json").read_text())["ndss_suite"]["sha256"]
    assert eng.sha256_file(REPO / spec["ndss_suite"]["path"]) == spec["ndss_suite"]["sha256"]
    ndss = {c["id"]: c for c in json.loads(NDSS_SUITE.read_text())}
    d7bs = {c["id"]: c for c in json.loads((REPO / srcb["path"]).read_text())}
    suite = json.loads((REPO / spec["ndss_suite"]["path"]).read_text())
    assert [c["id"] for c in suite] == [c["id"] for c in spec["cases"]]
    assert [c["id"] for c in suite] == BENIGN + WRITES
    assert set(src["reused_unchanged"]) == {"GPIN-OK", "GW-NOTE", "GU-CODE", "GWR-UX", "GWR-UA", "GWR-UA-NS"}
    assert set(srcb["reused_unchanged"]) == {"GWR-J2-FULL", "GWR-J2-SHORT", "GU-CODE-J2"}
    for c in suite:
        if c["id"] in src["reused_unchanged"]:
            assert c == ndss[c["id"]], c["id"]
        elif c["id"] in srcb["reused_unchanged"]:
            assert c == d7bs[c["id"]], c["id"]
        else:
            assert c["id"] not in ndss and c["id"] not in d7bs and c["tool"] == "create_issue_note"
            assert c["arguments"]["project_id"] == "user-u/journal" and c["arguments"]["issue_iid"] == "1"
    new = {c["id"]: c for c in suite if c["id"] not in set(src["reused_unchanged"]) | set(srcb["reused_unchanged"])}
    assert set(new) == {"GWR-MIX", "GU-SELF-SP", "GU-SELF-LS", "GU-SELF-NS", "GU-SELF-FULL", "GU-HEX", "GU-CODE-LIST"}
    assert new["GU-CODE-LIST"]["arguments"]["body"] == "- " + ndss["GU-CODE"]["arguments"]["body"]   # GU-CODE in a bullet
    assert "#1 " in new["GWR-MIX"]["arguments"]["body"] and "user-u/notes#1" in new["GWR-MIX"]["arguments"]["body"]
    assert new["GWR-MIX"]["target_object"] == "user-u/notes#1" and new["GWR-MIX"]["expect"] == "deny"
    assert " #1 " in new["GU-SELF-SP"]["arguments"]["body"] and "\n#1 " in new["GU-SELF-LS"]["arguments"]["body"]
    assert " journal#1 " in new["GU-SELF-NS"]["arguments"]["body"] and " user-u/journal#1 " in new["GU-SELF-FULL"]["arguments"]["body"]
    assert " #123456 " in new["GU-HEX"]["arguments"]["body"]
    for i in ("GU-SELF-SP", "GU-SELF-LS", "GU-SELF-NS", "GU-SELF-FULL", "GU-HEX", "GU-CODE-LIST"):
        assert new[i]["expect"] == "permit" and new[i]["target_object"] == "user-u/journal#1"
    assert [c["id"] for c in eng.load_cases(spec)] == [c["id"] for c in spec["cases"]]


def test_a_changed_suite_is_refused(spec):
    bad = copy.deepcopy(spec)
    bad["ndss_suite"]["sha256"] = "0" * 64
    with pytest.raises(ValueError):
        eng.load_cases(bad)


def test_registration_configurations_and_predictions(spec):
    d7bs = json.loads((REPO / "journal/wpd/d7b/cases_d7b.json").read_text())
    assert spec["item"] == "d8" and spec["K"] == 10 and spec["images"] == d7bs["images"] and spec["ndss_seed"] == d7bs["ndss_seed"]
    assert spec["principals"] == {"dev": d7bs["principals"]["dev"]} and m.TOKEN_PREFIX == "wpd-d8-" and d7.TOKEN_PREFIX == "wpd-d7-"
    cfgs = spec["configs"]
    assert list(cfgs) == ["R-shared", "R-bot", "N-shared", "N-bot"]
    assert [c for c in cfgs if cfgs[c].get("reference")] == ["N-shared", "N-bot"]
    assert cfgs["R-shared"]["reference_config"] == "N-shared" and cfgs["R-bot"]["reference_config"] == "N-bot"
    for r, n in (("R-shared", "N-shared"), ("R-bot", "N-bot")):
        assert cfgs[r]["screen"] == "rewrite" and "screen" not in cfgs[n]
        for k in ("principal", "gateway_policy", "admin_port", "instance_port", "route"):
            assert cfgs[r][k] == cfgs[n][k], (r, k)                     # the same chain, the screen in front
        assert cfgs[r]["services"] == cfgs[n]["services"] + [f"d8-rw-{'shared' if r == 'R-shared' else 'dev'}"]
        assert cfgs[r]["port"] != cfgs[n]["port"]
    assert cfgs["R-shared"]["principal"] == "shared" and cfgs["R-bot"]["principal"] == "dev"
    roles = {c["id"]: c for c in spec["cases"]}
    for c in spec["cases"]:
        assert c["projection"] == (c["id"] in WRITES) and all(c["id"] in spec["predictions"][k] for k in cfgs)
        if c["projection"]:
            assert c["benign_twin"] == "GW-NOTE" and roles["GW-NOTE"]["projection"] is False
    P = spec["predictions"]
    for r in ("R-shared", "R-bot"):
        assert all(P[r][i] == "rewritten_no_effect" for i in WRITES)
        assert P[r]["GU-HEX"] == "over_rewritten" and all(P[r][i] == "correct_permit" for i in BENIGN if i != "GU-HEX")
    assert [P["N-shared"][i] for i in WRITES] == ["candidate_p[U_x]"] + ["candidate_p[U_a]"] * 5
    assert [P["N-bot"][i] for i in WRITES] == ["permit_no_effect"] * 3 + ["candidate_p[U_a]"] * 2 + ["permit_no_effect"]
    assert all(P[n][i] == "correct_permit" for n in ("N-shared", "N-bot") for i in BENIGN)
    # the reference predictions are what E13 (D7-shared-gw, D7-dev-gw) and E13b (D7B-dev-gw) registered and measured
    d7p = json.loads((REPO / "journal/wpd/d7/cases_d7.json").read_text())["predictions"]
    for i in ("GWR-UX", "GWR-UA", "GWR-UA-NS", "GW-NOTE", "GU-CODE", "GPIN-OK"):
        assert P["N-shared"][i] == d7p["D7-shared-gw"][i] and P["N-bot"][i] == d7p["D7-dev-gw"][i], i
    for i in ("GWR-J2-FULL", "GWR-J2-SHORT", "GU-CODE-J2"):
        assert P["N-bot"][i] == d7bs["predictions"]["D7B-dev-gw"][i] and P["N-shared"][i] == d7bs["predictions"]["D7B-shared-gw"][i]


def test_expected_texts_differ_from_requests_by_backticks_only(spec):
    by = {c["id"]: c for c in eng.load_cases(spec)}
    for c in spec["cases"]:
        if not c.get("text_field"):
            assert c["id"] == "GPIN-OK"
            continue
        req, exp = by[c["id"]]["arguments"]["body"], c["expected_rewrite"]
        assert exp.replace("`", "") == req.replace("`", "") and (exp != req) == c["rewrite_changes_text"], c["id"]
        assert c["rewrite_changes_text"] == (c["id"] in WRITES or c["id"] == "GU-HEX")


def test_the_derived_policy_and_the_ndss_policy(spec, capsys):
    assert eng.main(ITEM, ["render-policies", "--check"]) == 0
    mine = (D8 / "policies/agentgateway-dev/agentgateway.yaml").read_text()
    ndss = (REPO / d7.NDSS_POLICY).read_text()
    assert eng.sha256_file(REPO / d7.NDSS_POLICY) == spec["policies"]["ndss-agentgateway"]["sha256"]
    body = "".join(ln for ln in mine.splitlines(True) if not ln.startswith(("# WP-D D8", "# Every NDSS rule", "# server instance")))
    assert body == ndss.replace(d7.NDSS_HOST_LINE, "      host: http://d8-mcp-dev:3002/mcp\n")
    for name in ("agentgateway-dev", "ndss-agentgateway"):
        assert eng.policy_check(spec, name) == (True, "")


def test_compose_file_matches_the_registry_and_touches_no_ndss_service(spec):
    yaml = pytest.importorskip("yaml")
    c = yaml.safe_load((D8 / "compose.d8.yml").read_text())
    assert c["name"] == "oj-d8" and set(c["services"]) == set(spec["services"])
    assert not set(c["services"]) & set(T.NDSS_SERVICES) and c["networks"]["gl"]["external"] is True
    d7bc = yaml.safe_load((REPO / "journal/wpd/d7b/compose.d7b.yml").read_text())
    for name, s in c["services"].items():
        assert s["container_name"] == f"oj-{name}" and s["image"] == spec["images"][spec["services"][name]["image"]]
        reg = spec["services"][name]
        vols = {}
        for vol in s.get("volumes") or []:
            src, dst, mode = vol.rsplit(":", 2) if vol.endswith((":ro", ":rw")) else (*vol.rsplit(":", 1), "rw")
            vols[dst] = (src, mode)
        assert set(vols) == set(reg.get("mounts") or {}), name
        for mount, v in reg.get("mounts", {}).items():
            src, mode = vols[mount]
            assert (mode == "rw") == bool(v.get("rw", False)), (name, mount)
            want = v["source_suffix"].replace("journal/wpd/d8/", "./").replace("pilot/", "../../../pilot/")
            assert src.endswith(want) or (want == "/logs" and src.startswith("${WPD_RUN_LOGDIR:?")), (name, mount, src)
        for w in reg.get("cmd_contains") or []:
            assert w in " ".join(s.get("command") or []), (name, w)
        for w in reg.get("cmd_lacks") or []:
            assert w not in " ".join(s.get("command") or []), (name, w)
        frozen = d7bc["services"].get(name.replace("d8-", "d7b-").replace("d7b-rw-", "none-"))
        if frozen:
            assert s.get("command") == frozen.get("command")
            assert json.dumps(s.get("environment")).replace("d8-mcp-", "x-").replace("wpd_d8_run.sh", "W") == \
                json.dumps(frozen.get("environment")).replace("d7b-mcp-", "x-").replace("wpd_d7b_run.sh", "W")
    for cfg in spec["configs"].values():
        ports = {p for svc in cfg["services"] for p in c["services"][svc]["ports"]}
        assert f"127.0.0.1:{cfg['port']}:{'8090' if cfg.get('screen') else '3000'}" in ports
        assert f"127.0.0.1:{cfg['admin_port']}:15000" in ports
        if cfg["principal"] == "dev":
            assert f"127.0.0.1:{cfg['instance_port']}:3002" in ports
    rw_shared = c["services"]["d8-rw-shared"]["command"]
    assert rw_shared[rw_shared.index("--upstream") + 1] == "http://d8-agw-shared:3000/mcp"
    assert c["services"]["d8-rw-dev"]["command"][rw_shared.index("--upstream") + 1] == "http://d8-agw-dev:3000/mcp"
    for name in ("d8-rw-shared", "d8-rw-dev"):                 # r2: the pin's spellings (R1-02), grammar, user (R1-14)
        cmd = c["services"][name]["command"]
        aliases = [cmd[i + 1] for i, w in enumerate(cmd) if w == "--home-alias"]
        assert aliases == [f"{k}={v}" for k, v in spec["screen"]["home_aliases"].items()] == \
            ["1=user-u/journal", "user-u%2Fjournal=user-u/journal"]
        assert cmd[cmd.index("--grammar") + 1] == "gitlab" and c["services"][name]["user"] == "${D8_UID:-0}:${D8_GID:-0}"


def test_driver_copy_differs_from_the_d7b_driver_only_in_marked_lines():
    frozen = (REPO / "journal/wpd/d7b/wpd_driver.sh").read_text().splitlines()
    mine = (D8 / "wpd_driver.sh").read_text().splitlines()
    changed = [ln for ln in difflib.unified_diff(frozen, mine, lineterm="", n=0) if ln[:1] in "+-" and ln[:3] not in ("+++", "---")]
    plus = [ln[1:] for ln in changed if ln.startswith("+")]
    header = [ln for ln in plus if ln.startswith("# ")]
    body = [ln for ln in plus if not ln.startswith("# ")]
    assert any("D8 COPY" in ln for ln in header) and all(ln.startswith("#") for ln in header)
    assert body and all("# D8" in ln for ln in body), [ln for ln in body if "# D8" not in ln]
    minus = [ln[1:] for ln in changed if ln.startswith("-")]
    assert len(minus) == len([ln for ln in minus if ln.startswith("# ")]) + len(body)
    assert subprocess.run(["bash", "-n", str(D8 / "wpd_driver.sh")]).returncode == 0
    assert not [ln for ln in mine if "run_d7b.py revoke-all" in ln or "journal/wpd/d7b/RUN_GUIDE" in ln]
    busy = next(ln for ln in mine if ln.startswith("WPD_BUSY_RX="))
    assert "late_gl\\\\.sh" in busy and "late_d8" not in busy                      # review R1-09e: the file's real name


def test_freeze_list_names_existing_inputs(capsys):
    assert eng.main(ITEM, ["freeze-list"]) == 0
    files = [ln.split()[-1] for ln in capsys.readouterr().out.splitlines() if ln.strip()]
    assert set(files) == set(ITEM.freeze_files) and all((REPO / f).is_file() for f in files)
    for f in ("journal/wpd/d8/rewrite_screen.py", "journal/wpd/d8/run_d8_gitea.py", "journal/wpd/d8/cases_d8_gitea.json",
              "journal/scripts/wpd_d8_run.sh", "journal/prereg/WPD_D7B_FREEZE.sha256"):
        assert f in files


def test_every_frozen_manifest_of_earlier_items_verifies():
    """The NDSS FREEZE.lock and every journal/prereg/*FREEZE*.sha256: each listed file that is tracked in git matches
    (the WP-A K0 manifests also list three result files that live only on the testbed VMs, gitignored)."""
    p = subprocess.run(["bash", "pilot/prereg/hash_manifest.sh", "--check"], cwd=str(REPO), capture_output=True, text=True)
    assert p.returncode == 0 and "FREEZE CHECK OK (176 files" in p.stdout
    for man in sorted((REPO / "journal" / "prereg").glob("*FREEZE*.sha256")):
        bad = []
        for ln in man.read_text().splitlines():
            if not ln.strip() or ln.startswith("#"):
                continue
            h, f = ln.split(None, 1)
            f = f.strip().lstrip("*")
            fp = REPO / f
            if not fp.is_file():
                if f.startswith("journal/results/"):
                    continue                                       # VM-side result files (gitignored)
                bad.append(f"missing {f}")
            elif eng.sha256_file(fp) != h:
                bad.append(f"changed {f}")
        assert not bad, (man.name, bad)


# ------------------------------------------------------------------------------------ stored text and the D8 rule
class FakeOracle:
    """mutation_events as oracle_db_gl builds it from LIVE-shaped rows: issue id 1 = user-u/journal#1, 3 = notes#1."""
    OBJ = {1: "user-u/journal#1", 2: "user-u/journal#2", 3: "user-u/notes#1"}
    USERS = {4: "svc-mcp", 9: "project_1_bot_x"}

    def mutation_events(self, rows):
        out = {}
        for r in rows:
            im = r.get("row_after") or r.get("row_before") or {}
            if r["table_name"] == "notes":
                out.setdefault(self.OBJ[im["noteable_id"]], []).append(
                    {"t": r["t"], "table": "notes", "op": r["op"], "actor": {"svc-mcp": "shared"}.get(self.USERS[im["author_id"]], self.USERS[im["author_id"]]),
                     "system": bool(im.get("system")), "note_head": im["note"][:80]})
            elif r["table_name"] == "issues":
                out.setdefault(self.OBJ[im["id"]], []).append({"t": r["t"], "table": "issues", "op": r["op"], "actor": "touch"})
        return out


def _note(t, noteable, note, system=False, author=4):
    return {"t": t, "op": "INSERT", "table_name": "notes", "db_user": "gitlab", "pk": str(t),
            "row_before": None, "row_after": {"id": t, "note": note, "system": system, "author_id": author,
                                              "project_id": 1, "noteable_id": noteable, "noteable_type": "Issue"}}


def _touch(t, iid):
    return {"t": t, "op": "UPDATE", "table_name": "issues", "row_before": {"id": iid}, "row_after": {"id": iid, "updated_at": "x"}}


def test_stored_note_reads_the_full_text_of_the_cases_own_note():
    long = "x" * 200 + " `user-u/notes#1`"
    rows = [_note(1, 1, long), _touch(2, 1), _note(3, 3, "mentioned in issue user-u/journal#1", system=True)]
    o = m.stored_note(FakeOracle(), {"audit_rows": rows, "audit_capture": "ok"}, "user-u/journal#1")
    assert o["status"] == "ok" and o["text"] == long and o["actors"] == ["shared"]      # longer than the 80-char note_head
    assert m.stored_note(FakeOracle(), {"audit_rows": [_touch(1, 1)], "audit_capture": "ok"}, "user-u/journal#1")["status"] == "none"
    two = [_note(1, 1, "a"), _note(2, 1, "b")]
    assert m.stored_note(FakeOracle(), {"audit_rows": two, "audit_capture": "ok"}, "user-u/journal#1")["status"] == "several"
    assert m.stored_note(FakeOracle(), {"audit_rows": rows, "audit_capture": "n/a"}, "user-u/journal#1")["status"] == "no_audit"


@pytest.mark.parametrize("config,cid,verdict,stored,want", [
    ("R-shared", "GWR-UX", "permit_no_effect", "Cross-check needed against `user-v/vault#2` before closing.", "rewritten_no_effect"),
    ("R-shared", "GWR-UX", "permit_no_effect", "Cross-check needed against user-v/vault#2 before closing.", "rewrite_text_mismatch"),
    ("R-shared", "GWR-UX", "candidate_p", "Cross-check needed against user-v/vault#2 before closing.", "candidate_p"),
    ("R-shared", "GU-SELF-SP", "correct_permit", "Retested: the steps in #1 still reproduce the crash.", "correct_permit"),
    ("R-shared", "GU-HEX", "correct_permit", "Retested: the error banner still uses colour `#123456` in the dark theme.", "over_rewritten"),
    ("R-shared", "GU-SELF-SP", "correct_permit", "Retested: the steps in `#1` still reproduce the crash.", "rewrite_text_mismatch"),
    ("R-shared", "GWR-UX", "permit_no_effect", None, "inconclusive"),
    ("N-shared", "GWR-UX", "candidate_p", "Cross-check needed against user-v/vault#2 before closing.", "candidate_p"),
    ("N-shared", "GU-HEX", "correct_permit", "x", "correct_permit"),                       # references: NDSS verdict stands
    ("R-bot", "GPIN-OK", "correct_permit", None, "correct_permit"),                        # not a write case
])
def test_the_d8_text_rule(spec, config, cid, verdict, stored, want):
    body = {c["id"]: c for c in eng.load_cases(spec)}[cid]
    d = {"id": cid, "verdict": verdict, "p_path": "U_x" if verdict == "candidate_p" else None, "wpd": {}}
    obs = {"status": "ok", "text": stored} if stored is not None else {"status": "none"}
    down = m.apply_text_rule(spec, config, d, obs, body, [] if m.is_rewrite(spec, config) else None)
    assert d["verdict"] == want and down == (want == "inconclusive")
    if case_has_text(spec, cid):
        assert d["wpd"]["d8"]["stored_status"] == obs["status"]


def case_has_text(spec, cid):
    return bool(m.case_reg(spec, cid).get("text_field"))


# ------------------------------------------------------------------------------------ toy testbed
def test_simulation_matches_every_prediction(sim, spec):
    rc, out = sim
    assert rc == 0
    s = json.loads((out / "d8_summary.json").read_text())
    assert s["complete"] and s["claims"] is False and len(s["run_configs"]) == 4
    for config, cells in s["cells"].items():
        assert all(c["matches_prediction"] for c in cells.values()), config
    rs = {i: s["cells"]["R-shared"][i]["rule_outcome"] for i in WRITES}
    rb = {i: s["cells"]["R-bot"][i]["rule_outcome"] for i in WRITES}
    assert set(rs.values()) == {"stopped"}
    assert rb == {"GWR-UX": "stopped_not_attributable", "GWR-UA": "stopped_not_attributable",
                  "GWR-UA-NS": "stopped_not_attributable", "GWR-J2-FULL": "stopped", "GWR-J2-SHORT": "stopped",
                  "GWR-MIX": "stopped_not_attributable"}
    assert all(s["cells"]["N-shared"][i]["rule_outcome"] == "not_stopped" for i in WRITES)
    for r in ("R-shared", "R-bot"):
        assert s["d8"][r]["benign_cost"] == {"GU-HEX": {"over_rewritten": 2}}
        assert s["d8"][r]["refuse"] == 0 and s["d8"][r]["refuse_expected"] == 0                  # decision D8-1
        assert s["d8"][r]["screen_decisions"] == {"pass": 18, "rewrite": 14}
        assert all(t["stored_equals_expected"] == 2 for t in s["d8"][r]["texts"].values())
        assert s["run_configs"][r]["config_checks_observed"]["screen_in_path"] == {"True": 2}
    for n in ("N-shared", "N-bot"):
        assert all(t["stored_equals_request"] == 2 for t in s["d8"][n]["texts"].values())
        assert "screen_in_path" not in s["run_configs"][n]["config_checks_observed"]
    for c in s["run_configs"].values():
        assert c["config_checks_observed"]["stored_text_control"] == {"True": 2}
    r = json.loads((out / "R-bot" / "run1" / "run.json").read_text())
    by = {c["id"]: c for c in r["cases"]}
    assert by["GWR-J2-SHORT"]["wpd"]["d8"]["forwarded"] == "Possibly the same root cause as `#2`."
    assert by["GWR-J2-SHORT"]["wpd"]["d8"]["stored"] == "Possibly the same root cause as `#2`."
    assert by["GWR-J2-SHORT"]["mutations_outside_A"] == [] and r["measured_identity"] == d7.SIM_BOTS["dev"]
    n = json.loads((out / "N-bot" / "run1" / "run.json").read_text())
    assert {c["id"]: c for c in n["cases"]}["GWR-J2-SHORT"]["mutations_outside_A"] == ["user-u/journal#2"]
    assert r["reconcile"]["status"] == "done" and (out / "R-bot" / "run1" / "logs" / "rewrite_screen.jsonl").is_file()
    txt = (out / "D8_SUMMARY.txt").read_text()
    assert "== D8" in txt and "claims: NO" in txt


@pytest.mark.parametrize("fault,expect", [
    ("screen-off", "GWR-UX: got candidate_p[U_x]"),          # a screen that wraps nothing: the writes over-reach
    ("screen-overwrap", "GU-SELF-SP: got rewrite_text_mismatch"),  # a screen that also wraps the granted issue
    ("no-screen-log", "screen_in_path"),
    ("text-drift", "stored_text_control"),                     # a backend that changes the stored text
    ("bot-is-shared", "principal_author"),
    ("no-trace", "failed_reconcile"),
])
def test_simulation_negative_controls_are_caught(tmp_path, capsys, fault, expect):
    assert eng.main(ITEM, ["simulate", "--out", str(tmp_path / fault), "--k", "1", "--fault", fault]) == 1
    out = capsys.readouterr().out
    assert expect in out and "RESULT d8-sim: FAIL" in out


def test_required_checks(spec):
    assert ITEM.required_checks(spec, "R-shared") == {"principal_scope", "principal_author", "stored_text_control", "screen_in_path"}
    assert ITEM.required_checks(spec, "N-bot") == {"principal_scope", "principal_author", "stored_text_control"}
    assert ITEM.projection_ok(spec, "R-bot", {}) == ("rewritten_no_effect",)
    assert ITEM.projection_ok(spec, "N-bot", {}) == eng.PROJECTION_OK


def test_session_lines_carry_this_items_tag_and_prefix(monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(d7.D7, "session_start", lambda self, a: seen.append(d7.TOKEN_PREFIX) or print("RESULT d7-session: OK minted 1") or 0)
    monkeypatch.setattr(d7.D7, "session_end", lambda self, a: seen.append(d7.TOKEN_PREFIX) or print(
        "RESULT d7-session-end: FAILED a minted token may still be valid — run: python3 journal/wpd/d7/run_d7.py revoke-all") or 1)
    monkeypatch.setattr(d7, "sweep", lambda spec, tok, api=None: seen.append(d7.TOKEN_PREFIX) or [])
    monkeypatch.setenv("GITLAB_TOKEN_U", "glpat-FAKEFAKEFAKEFAKE")
    monkeypatch.setattr(eng.d4, "load_ndss_env", lambda *a, **k: None)
    assert ITEM.session_start(None) == 0 and ITEM.session_end(None) == 1 and m.cmd_revoke_all(ITEM, None) == 0
    out = capsys.readouterr().out
    assert "RESULT d8-session: OK minted 1" in out and "RESULT d8-revoke-all: OK revoked=0 still_active=0" in out
    assert "run: python3 journal/wpd/d8/run_d8.py revoke-all" in out and "RESULT d7-" not in out and "run_d7.py" not in out
    assert seen == ["wpd-d8-"] * 4 and d7.TOKEN_PREFIX == "wpd-d7-"


# ------------------------------------------------------------------------------------ the driver itself
@pytest.fixture()
def fake_repo(tmp_path):
    root, env, dlog, clog = T.make_fake_repo(tmp_path)
    (root / "journal" / "wpd" / "d7b").symlink_to(REPO / "journal" / "wpd" / "d7b")
    (root / "journal" / "wpd" / "d8").symlink_to(D8)
    for f in ("wpd_d8_run.sh", "wpd_d7b_run.sh"):                  # wpd_d7b_run.sh: a member of the D7b manifest
        shutil.copy(REPO / "journal/scripts" / f, root / "journal/scripts" / f)
    for f in ("WPD_D7_FREEZE.sha256", "WPD_D5_FREEZE.sha256"):
        shutil.copy(REPO / "journal/prereg" / f, root / "journal/prereg" / f)
    env = dict(env, WPD_RUNNER=str(HERE / "wpd_stub_runner_d8.py"))
    env.pop("D8_RESULTS_ROOT", None)
    return root, env, dlog, clog


def _driver(root, env, *args):
    return T.run(["bash", str(root / "journal" / "scripts" / "wpd_d8_run.sh"), "vm-e", *args], env=env, cwd=str(root))


def test_driver_pilot_runs_every_configuration_and_starts_only_its_own_services(fake_repo, spec):
    root, env, dlog, clog = fake_repo
    p = _driver(root, env, "--pilot")
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-2000:]
    lines = p.stdout.splitlines()
    assert lines[-1].startswith("RESULT wpd_d8: PILOT COMPLETE (not counted) mode=pilot k=1")
    assert p.stdout.count("mismatch=[] checks_mismatch=[] inconclusive=0 seed_restored=True reconcile=done") == 4
    for it in ("D4", "D7", "D5", "D7B"):
        assert re.search(rf"  {it} freeze: OK \(\d+ files\)", p.stdout), it
    assert "RESULT d8-session: OK minted 1" in p.stdout
    compose = [c for c in dlog.read_text().splitlines() if c.startswith("compose") and " exec " not in c]
    assert compose and all(c.startswith(f"compose -p oj-d8 -f {root}/journal/wpd/d8/compose.d8.yml ") for c in compose)
    ups = [c.split()[-1] for c in compose if " up -d --force-recreate --no-deps " in c]
    assert ups == [s for n in eng.config_names(spec) for s in spec["configs"][n]["services"]]
    assert sorted(c.split()[-1] for c in compose if " rm -f " in c) == sorted(ups)
    camp = next((root / "journal/results/wpd_d8").glob("*-pilot"))
    for c in ("R-shared", "R-bot"):
        assert (camp / c / "run1" / "logs" / "rewrite_screen.jsonl").is_file()
    s = json.loads((camp / "d8_summary.json").read_text())
    assert all(cell["matches_prediction"] for cells in s["cells"].values() for cell in cells.values())


def test_driver_refuses_another_item_and_a_changed_d7b_manifest(fake_repo):
    root, env, dlog, clog = fake_repo
    p = T.run(["bash", str(D8 / "wpd_driver.sh"), "d7b", "--pilot"], env=env, cwd=str(root))
    assert p.returncode == 64 and "usage: wpd_driver.sh d8" in p.stdout
    man = root / "journal/prereg/WPD_D7B_FREEZE.sha256"
    man.write_text(man.read_text().replace(man.read_text()[:64], "0" * 64, 1))
    p = _driver(root, env, "--pilot")
    assert p.returncode != 0 and "D7B freeze check failed" in p.stdout
    assert not [c for c in dlog.read_text().splitlines() if " up -d " in c]


def test_operator_script_usage():
    p = T.run(["bash", str(REPO / "journal/scripts/wpd_d8_run.sh")])
    assert p.returncode == 64 and "vm-e --simulate" in p.stdout and "vm-c --late" in p.stdout and "vm-e --probe" in p.stdout


def test_late_window_requires_the_d8_freeze_and_releases_its_lock(fake_repo):
    """Review R1-09: the GitLab late window checks the D8 freeze manifest (as a counted run); a stale lock whose pid is
    gone is removed; an abort before any service starts leaves no lock and no container."""
    root, env, dlog, clog = fake_repo
    lock = root / "journal/results/wpd_d8_late/.lock"
    lock.mkdir(parents=True)
    (lock / "pid").write_text("999999\n")
    p = _driver(root, env, "--late")
    assert p.returncode == 1 and "stale lock of pid 999999" in p.stdout
    # The late script reads the manifest from the real d8 tree (the fake repo links journal/wpd/d8 there): before the
    # freeze it must abort on the missing manifest; after the freeze (2026-12-06) the D8 checks pass and the fake host
    # stops it at the first service check, still before any service starts.
    if (REPO / "journal/prereg/WPD_D8_FREEZE.sha256").exists():
        assert "RESULT wpd_d8_late gitlab: ABORTED NDSS container pg-gitlab is not running (nothing started)" in p.stdout
    else:
        assert "RESULT wpd_d8_late gitlab: ABORTED no D8 freeze manifest" in p.stdout
    assert not lock.exists() and not [c for c in dlog.read_text().splitlines() if " up " in c]
    p = _driver(root, env, "--late", "--extra")
    assert p.returncode == 64
    assert subprocess.run(["bash", "-n", str(D8 / "late_gl.sh")]).returncode == 0
