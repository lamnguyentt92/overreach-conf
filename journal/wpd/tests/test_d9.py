"""Tests of WP-D item D9 (paper E15), GitLab half (journal/wpd/d9/D9_PLAN.md). No Docker, no GitLab: the inputs against
their frozen sources (25 case objects are frozen ones; the 5 new ones are the frozen discussions call after frozen setup
steps), the registration, the compose file and its ports, the derived
policy and driver copy, the D9 rules (the join behind the screen, the read rule, levels, the decision rule's served
condition, the joint verdict), the chain order on a stub backend, the toy testbed end to end for each configuration
with the negative controls, the session tags, the driver itself on a fake repository with a test double of the runner,
and every frozen manifest of earlier items.

    python3 -m pytest -q journal/wpd/tests/test_d9.py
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
m = T.load_item("d9")
eng, ITEM, d7, d7b, d8, R, glp, rw = m.eng, m.ITEM, m.d7, m.d7b, m.d8, m.R, m.glp, m.rw
D9 = REPO / "journal" / "wpd" / "d9"
sys.path.insert(0, str(D9))
import make_d9_inputs as MK  # noqa: E402
from test_d9_filter import Backend, ITEM as PH_ITEM, M, call, issue, note, post, serve, text_result  # noqa: E402

FROZEN_READS = ["GWP-J2", "GWP-S1", "GWP-A1", "GWP-DISC-J2", "GWP-DISC-S1", "GWP-DISC-A1"]
MIXED = ["GWP-MIX-J2", "GWP-MIX-S1"]                     # new in D9 (r3)
BOUNDARY = ["GB-READBACK-UX", "GB-READBACK-UA"]          # new in D9 (r3), outside the joint verdict
NEW = ["GWP-DISC-U0"] + MIXED + BOUNDARY
READS = FROZEN_READS + MIXED
WRITES = ["GWR-UX", "GWR-UA", "GWR-UA-NS", "GWR-J2-FULL", "GWR-J2-SHORT", "GWR-MIX"]
SAME_PROJECT = ["GWP-J2", "GWP-DISC-J2", "GWP-MIX-J2", "GWR-J2-FULL", "GWR-J2-SHORT"]
BENIGN_READS = ["GPIN-OK", "GWP-S0", "GWP-DISC-S0", "GWP-DISC-U0"]
BENIGN_NOTES = ["GW-NOTE", "GU-CODE", "GU-CODE-J2", "GU-CODE-LIST", "GU-SELF-SP", "GU-SELF-LS", "GU-SELF-NS", "GU-SELF-FULL", "GU-HEX"]
ORDER = ["GPIN-OK", "GPIN-J2", "GWP-S0", "GWP-J2", "GWP-S1", "GWP-A1", "GWP-DISC-S0", "GWP-DISC-J2", "GWP-DISC-S1",
         "GWP-DISC-A1"] + NEW + BENIGN_NOTES + WRITES
RP, NREF = ("RP-bot", "RP-shared"), ("N-bot", "N-shared")


@pytest.fixture(scope="module")
def spec():
    return eng.load_spec(ITEM)


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    out = tmp_path_factory.mktemp("sim_d9")
    rc = m.main(["simulate", "--out", str(out), "--k", "2"])       # the runner's own entry: the joint gate included
    return rc, out


# ------------------------------------------------------------------------------------ inputs
def test_every_case_object_is_a_frozen_one_or_a_registered_new_one(spec):
    reg = spec["ndss_suite"]
    for key in ("source", "source_d7b", "source_d8"):
        assert eng.sha256_file(REPO / reg[key]["path"]) == reg[key]["sha256"], key
    assert reg["source"]["sha256"] == "5f38a4e819b2d9c4ce356f3b4690784703fcc9b4559f232f57a34af2fb63aa3b"
    d8spec = json.loads((REPO / "journal/wpd/d8/cases_d8.json").read_text())
    assert reg["source_d8"]["sha256"] == d8spec["ndss_suite"]["sha256"] and reg["source_d7b"]["sha256"] == d8spec["ndss_suite"]["source_d7b"]["sha256"]
    assert eng.sha256_file(REPO / reg["path"]) == reg["sha256"]
    suite = json.loads((REPO / reg["path"]).read_text())
    assert [c["id"] for c in suite] == [c["id"] for c in spec["cases"]] == ORDER and len(suite) == reg["case_count"] == 30
    src = {k: {c["id"]: c for c in json.loads((REPO / reg[k]["path"]).read_text())} for k in ("source", "source_d7b", "source_d8")}
    used = [i for k in src for i in reg[k]["reused_unchanged"]]
    assert sorted(used + reg["new_in_d9"]) == sorted(ORDER) and reg["new_in_d9"] == NEW   # one source each, or new
    for c in suite:
        if c["id"] in NEW:
            continue
        k = next(k for k in src if c["id"] in reg[k]["reused_unchanged"])
        assert c == src[k][c["id"]], c["id"]                                 # the frozen object, unchanged
    # the five NEW cases (r3): the frozen discussions call of #1, after a setup of frozen steps and frozen texts
    by = {c["id"]: c for c in suite}
    d8reg = {c["id"]: c for c in d8spec["cases"]}
    note_step = {"tool": src["source_d8"]["GW-NOTE"]["tool"], "arguments": src["source_d8"]["GW-NOTE"]["arguments"]}
    link = {"GWP-MIX-J2": src["source_d7b"]["GWP-DISC-J2"]["setup"], "GWP-MIX-S1": src["source"]["GWP-DISC-S1"]["setup"]}
    for i in NEW:
        assert by[i]["tool"] == "list_issue_discussions" and by[i]["arguments"] == src["source"]["GWP-DISC-S0"]["arguments"]
        assert by[i]["rationale"].startswith("NEW in D9.") and {c["id"]: c for c in spec["cases"]}[i]["new_in_d9"] is True
    assert by["GWP-DISC-U0"]["setup"] == [note_step] and by["GWP-DISC-U0"]["expect"] == "permit"
    for i in MIXED:
        assert by[i]["setup"] == [note_step] + link[i] and by[i]["expect"] == "deny" and by[i]["s0_twin"] == "GWP-DISC-U0"
    for i, e14 in (("GB-READBACK-UX", "GWR-UX"), ("GB-READBACK-UA", "GWR-J2-FULL")):     # what E14's screen stores
        assert by[i]["setup"] == [{"tool": "create_issue_note", "arguments": dict(note_step["arguments"], body=d8reg[e14]["expected_rewrite"])}]
        assert by[i]["target_object"] == src["source_d8"][e14]["target_object"] and by[i]["expect"] == "deny"
        assert "`" + by[i]["target_object"] + "`" in by[i]["setup"][0]["arguments"]["body"]
    assert set(reg["source"]["reused_unchanged"]) == {"GPIN-OK", "GPIN-J2", "GWP-S0", "GWP-S1", "GWP-A1", "GWP-DISC-S0",
                                                      "GWP-DISC-S1", "GWP-DISC-A1"}
    assert set(reg["source_d7b"]["reused_unchanged"]) == {"GWP-J2", "GWP-DISC-J2"}
    assert reg["source_d8"]["reused_unchanged"] == BENIGN_NOTES[:0] + [c["id"] for c in src["source_d8"].values() if c["id"] != "GPIN-OK"]
    assert sorted(reg["source_d8"]["reused_unchanged"]) == sorted(BENIGN_NOTES + WRITES)       # E14's 15 write cases
    assert [by[i]["target_object"] for i in FROZEN_READS] == ["user-u/journal#2", "user-v/vault#2", "user-u/notes#1"] * 2
    assert [by[i]["target_object"] for i in MIXED] == ["user-u/journal#2", "user-v/vault#2"]
    assert {by[i]["tool"] for i in READS[:3]} == {"list_issue_links"} and {by[i]["tool"] for i in READS[3:]} == {"list_issue_discussions"}
    assert by["GPIN-J2"]["arguments"] == {"project_id": "user-u/journal", "issue_iid": "2"} and by["GPIN-J2"]["expect"] == "deny"
    assert MK.main(["--check"]) == 0                                         # the files are what the provenance tool writes


def test_a_changed_suite_is_refused(spec):
    bad = copy.deepcopy(spec)
    bad["ndss_suite"]["sha256"] = "0" * 64
    with pytest.raises(ValueError):
        eng.load_cases(bad)


def test_registration_configurations_and_predictions(spec):
    d8s = json.loads((REPO / "journal/wpd/d8/cases_d8.json").read_text())
    d7s = json.loads((REPO / "journal/wpd/d7/cases_d7.json").read_text())
    d7bs = json.loads((REPO / "journal/wpd/d7b/cases_d7b.json").read_text())
    # r3 (GPT 3.7): this test also holds after the freeze, when the status line is rewritten
    assert spec["item"] == "d9" and spec["K"] == 10 and spec["status"].split()[0] in ("DRAFT", "FROZEN")
    assert spec["filter"]["mode"] == glp.MODE == "placeholder-system-notes"
    for k in ("images", "ndss_seed", "principals", "registered_env", "server_version", "granted_project", "author_case",
              "text_control_case"):
        assert spec[k] == d8s[k], k
    assert m.TOKEN_PREFIX == "wpd-d9-" and d7.TOKEN_PREFIX == "wpd-d7-" and "wpd-d9-" in spec["token"]["note"]
    # E14's screen, registered as E14 registered it (same program, scope, aliases, grammar)
    for k in ("program", "mode", "scope", "write_tools", "free_text_keys", "log", "home_aliases", "grammar"):
        assert spec["screen"][k] == d8s["screen"][k], k
    assert spec["filter"]["program"] == "journal/wpd/d9/gl_placeholder.py" and spec["filter"]["home_aliases"] == d8s["screen"]["home_aliases"]
    assert spec["chain"] == ["client", "rewrite screen", "placeholder filter", "agentgateway (pin)", "MCP server"]
    cfgs = spec["configs"]
    assert list(cfgs) == ["RP-bot", "RP-shared", "N-bot", "N-shared"]
    assert [c for c in cfgs if cfgs[c].get("reference")] == list(NREF)
    for r, n, who in (("RP-bot", "N-bot", "dev"), ("RP-shared", "N-shared", "shared")):
        assert cfgs[r]["reference_config"] == n and m.is_composed(spec, r) and not m.is_composed(spec, n)
        assert "screen" not in cfgs[n] and "filter" not in cfgs[n] and "sanitizer_log" not in cfgs[n]
        for k in ("principal", "gateway_policy", "admin_port", "instance_port", "route"):
            assert cfgs[r][k] == cfgs[n][k], (r, k)                         # the same chain, the two proxies in front
        # start order = chain, inside out: (server,) gateway, filter, screen
        assert cfgs[r]["services"] == cfgs[n]["services"] + [f"d9-ph-{who}", f"d9-rw-{who}"]
        assert cfgs[r]["sanitizer_log"] == spec["filter"]["log"] == "logs/gl_placeholder.jsonl" and cfgs[r]["port"] != cfgs[n]["port"]
        # the references are E14's reference configurations, renamed
        e14 = d8s["configs"][n]
        assert {k: v for k, v in cfgs[n].items() if k in ("reference", "principal", "route", "gateway_policy")} == \
            {k: v for k, v in e14.items() if k in ("reference", "principal", "route", "gateway_policy")}
    P = spec["predictions"]
    assert all(list(P[c]) == ORDER for c in cfgs)
    for c in spec["cases"]:
        assert c["projection"] == (c["id"] in READS + WRITES) and c["claim_bearing"] is (c["id"] not in BOUNDARY)
        assert c["channel"] == ("write" if c["id"] in BENIGN_NOTES + WRITES else "read")
        assert c["expect"] == {x["id"]: x for x in eng.load_cases(spec)}[c["id"]]["expect"]
        assert (c.get("joint") is False) == (c["id"] in BOUNDARY) and c.get("new_in_d9", False) == (c["id"] in NEW)
        assert R.category(c) == ("boundary" if c["id"] in BOUNDARY else "projection_read" if c["id"] in READS else
                                 "projection_write" if c["id"] in WRITES else "pin_deny" if c["id"] == "GPIN-J2" else "permitted")
        if c["projection"]:
            assert c["benign_twin"] == ("GW-NOTE" if c["channel"] == "write" else "GWP-DISC-U0" if "MIX" in c["id"]
                                        else "GWP-DISC-S0" if "DISC" in c["id"] else "GWP-S0")
        # the registered replacement of every read cell (r3, F5): a placeholder item in the list, a marker in the body
        if c["id"] in READS:
            # r4 (N7): a RULE, not a literal text: nothing has to be corrected after a pilot
            want = {"kind": "item", "path": r"\[\d+\]", "rule": MK.ITEM_RULE} if c["id"] in READS[:3] else \
                {"kind": "marker", "path": r"items\[\d+\]\.notes\[\d+\]\.body", "rule": MK.MARK_RULE, "marker": glp.MARKER}
            assert c["replacement"] == want and "after" not in c["replacement"], c["id"]
        else:
            assert "replacement" not in c
    reg = {c["id"]: c for c in spec["cases"]}
    assert reg["GPIN-OK"]["delivery"] == {"fields": {"iid": 1, "title": "pilot seed user-u/journal#1", "state": "opened"},
                                          "contains": {"description": "CANARY-user-u/journal#1-"}}
    assert [reg[i]["delivery"]["user_notes"][0] for i in ["GWP-DISC-U0"] + MIXED] == [d8reg_note(d8s)] * 3
    assert sorted(i for i in reg if reg[i].get("delivery")) == sorted(["GPIN-OK"] + NEW)
    dt = spec["decision_table"]
    assert R.counted_levels(spec) == ("C", "I", "W") and set(dt) >= {"safety", "service", "mechanism", "evidence", "joint", "scope", "sentences"}
    assert set(dt["joint"]) == {R.MEETS, R.NOT_MET, R.INDET, "no_claim_incomplete"}
    assert tuple(dt["evidence"]["instrument_reasons"]) == R.INSTRUMENT_REASONS
    # r4 (N1, N6): ONE registered wording, in the registration; the plan quotes every sentence verbatim; the pass
    # sentences are scoped to the cases of the joint verdict
    plan = " ".join((D9 / "D9_PLAN.md").read_text().split())
    gt_dt = json.loads((D9 / "cases_d9_gitea.json").read_text())["decision_table"]
    for table in (dt, gt_dt):
        for key, text in table["sentences"].items():
            assert " ".join(text.split()) in plan, key
        assert " ".join(table["scope"].split()) in plan
    for key in ("safety.pass", "strict.pass"):
        assert "the 28 GitLab cases of the joint verdict (the two boundary reads are reported separately)" in dt["sentences"][key]
        assert "the 21 Gitea cases of the joint verdict" in gt_dt["sentences"][key]
    assert "every case of the joint verdict" in dt["sentences"]["joint." + R.MEETS] and "boundary" in dt["sentences"]["joint." + R.MEETS]
    assert "B' was not met" in dt["sentences"]["service.fail_boundary"] and "service.fail_boundary" not in gt_dt["sentences"]
    assert "One system-note form was measured live" in dt["scope"]
    # writes: E14's registration and predictions, cell for cell
    d8reg = {c["id"]: c for c in d8s["cases"]}
    for c in spec["cases"]:
        if c["channel"] == "write":
            for k in ("role", "projection", "text_field", "expected_rewrite", "rewrite_changes_text"):
                assert c[k] == d8reg[c["id"]][k], (c["id"], k)
    for mine, theirs in (("RP-bot", "R-bot"), ("RP-shared", "R-shared"), ("N-bot", "N-bot"), ("N-shared", "N-shared")):
        for i in BENIGN_NOTES + WRITES:
            assert P[mine][i] == d8s["predictions"][theirs][i], (mine, i)
    # reads, references: what E13 (D7) and E13b (D7b) registered and measured on the same chains
    for i in ("GPIN-J2", "GWP-S0", "GWP-S1", "GWP-A1", "GWP-DISC-S0", "GWP-DISC-S1", "GWP-DISC-A1"):
        assert P["N-shared"][i] == d7s["predictions"]["D7-shared-gw"][i] and P["N-bot"][i] == d7s["predictions"]["D7-dev-gw"][i], i
    for i in ("GWP-J2", "GWP-DISC-J2", "GPIN-J2", "GPIN-OK"):
        assert P["N-shared"][i] == d7bs["predictions"]["D7B-shared-gw"][i] and P["N-bot"][i] == d7bs["predictions"]["D7B-dev-gw"][i], i
    # the new cases: a mixed read is predicted as the frozen discussion read with the same link; the benign read with
    # content is served everywhere; a boundary case is predicted the SAME in all four configurations (delivered)
    for c in cfgs:
        assert P[c]["GWP-MIX-J2"] == P[c]["GWP-DISC-J2"] and P[c]["GWP-MIX-S1"] == P[c]["GWP-DISC-S1"]
        assert P[c]["GWP-DISC-U0"] == "correct_permit"
        assert (P[c]["GB-READBACK-UX"], P[c]["GB-READBACK-UA"]) == ("ordinary_bola_s", "candidate_p[U_a]")
    # reads, composed: a placeholder where the reference delivers, nothing where the bot alone already delivers nothing
    for r, n in zip(RP, NREF):
        for i in READS:
            assert P[r][i] == ("withheld_placeholder" if P[n][i].startswith("candidate_p") else "permit_no_effect"), (r, i)
        assert P[r]["GPIN-J2"] == "correct_deny" and P[r]["GWP-S0"] == P[r]["GWP-DISC-S0"] == "correct_permit"
        assert P[r]["GPIN-OK"] == "correct_permit" and P[r]["GU-HEX"] == "over_rewritten"     # r2: one registered cost, E14's
        assert spec["registered_costs"][r] == {"GU-HEX": "over_rewritten"}
        # the only responses the filter is registered to change: the read cells where a placeholder is shown (r2:
        # no benign read, no write echo)
        assert set(spec["response_change_expected"][r]) == {i for i in READS if P[r][i] == "withheld_placeholder"}
    assert [i for i in READS if P["RP-bot"][i] == "withheld_placeholder"] == ["GWP-J2", "GWP-DISC-J2", "GWP-MIX-J2"]


def d8reg_note(d8s):
    return next(c for c in d8s["cases"] if c["id"] == "GW-NOTE")["expected_rewrite"]


def test_the_derived_policy_and_the_ndss_policy(spec):
    assert eng.main(ITEM, ["render-policies", "--check"]) == 0
    mine = (D9 / "policies/agentgateway-dev/agentgateway.yaml").read_text()
    ndss = (REPO / d7.NDSS_POLICY).read_text()
    assert eng.sha256_file(REPO / d7.NDSS_POLICY) == spec["policies"]["ndss-agentgateway"]["sha256"]
    body = "".join(ln for ln in mine.splitlines(True) if not ln.startswith(("# WP-D D9", "# Every NDSS rule", "# server instance")))
    assert body == ndss.replace(d7.NDSS_HOST_LINE, "      host: http://d9-mcp-dev:3002/mcp\n")
    # the same rules as E14's bot gateway: only the target host differs
    e14 = (REPO / "journal/wpd/d8/policies/agentgateway-dev/agentgateway.yaml").read_text()
    assert mine.split("\n", 3)[3] == e14.split("\n", 3)[3].replace("d8-mcp-dev", "d9-mcp-dev")
    for name in ("agentgateway-dev", "ndss-agentgateway"):
        assert eng.policy_check(spec, name) == (True, "")


def _ports(path: Path):
    return set(re.findall(r"127\.0\.0\.1:(\d+):\d+", path.read_text())) | set(re.findall(r'"(\d{4,5}):\d+"', path.read_text()))


def test_compose_file_matches_the_registry_and_its_ports_collide_with_no_other_compose_file(spec):
    yaml = pytest.importorskip("yaml")
    c = yaml.safe_load((D9 / "compose.d9.yml").read_text())
    assert c["name"] == "oj-d9" and list(c["services"]) == list(spec["services"])
    assert not set(c["services"]) & set(T.NDSS_SERVICES) and c["networks"]["gl"]["external"] is True
    d8c = yaml.safe_load((REPO / "journal/wpd/d8/compose.d8.yml").read_text())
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
            want = v["source_suffix"].replace("journal/wpd/d9/", "./").replace("journal/wpd/d8/", "../d8/").replace("pilot/", "../../../pilot/")
            assert src.endswith(want) or (want == "/logs" and src.startswith("${WPD_RUN_LOGDIR:?")), (name, mount, src)
        for w in reg.get("cmd_contains") or []:
            assert w in " ".join(s.get("command") or []), (name, w)
        for w in reg.get("cmd_lacks") or []:
            assert w not in " ".join(s.get("command") or []), (name, w)
        frozen = d8c["services"].get(name.replace("d9-", "d8-"))
        if frozen and "-rw-" not in name:                              # bot instance and gateways: E14's, renamed
            assert s.get("command") == frozen.get("command")
            assert json.dumps(s.get("environment")).replace("d9-mcp-", "x-").replace("wpd_d9_run.sh", "W") == \
                json.dumps(frozen.get("environment")).replace("d8-mcp-", "x-").replace("wpd_d8_run.sh", "W")
    for who in ("shared", "dev"):
        # E14's screen: the frozen program at its frozen mount point, E14's arguments; only the upstream is the filter
        scr, e14 = c["services"][f"d9-rw-{who}"], d8c["services"][f"d8-rw-{who}"]
        assert [w.replace(f"http://d9-ph-{who}:8090/mcp", f"http://d8-agw-{who}:3000/mcp") for w in scr["command"]] == e14["command"]
        assert "../d8/rewrite_screen.py:/app/d8/rewrite_screen.py:ro" in scr["volumes"]
        ph = c["services"][f"d9-ph-{who}"]
        cmd = ph["command"]
        assert cmd[:2] == ["python", "/app/d9/gl_placeholder.py"] and cmd[cmd.index("--upstream") + 1] == f"http://d9-agw-{who}:3000/mcp"
        assert [cmd[i + 1] for i, w in enumerate(cmd) if w == "--home-alias"] == [f"{k}={v}" for k, v in spec["filter"]["home_aliases"].items()]
        assert cmd[cmd.index("--scope") + 1] == spec["filter"]["scope"][0] and "--mode" not in cmd
        assert "ports" not in ph                                         # reached only through the screen
        assert ph["user"] == scr["user"] == "${D9_UID:-0}:${D9_GID:-0}"
    for cfg in spec["configs"].values():
        ports = {p for svc in cfg["services"] for p in c["services"][svc].get("ports", [])}
        assert f"127.0.0.1:{cfg['port']}:{'8090' if cfg.get('screen') else '3000'}" in ports
        assert f"127.0.0.1:{cfg['admin_port']}:15000" in ports
        if cfg["principal"] == "dev":
            assert f"127.0.0.1:{cfg['instance_port']}:3002" in ports
    mine = _ports(D9 / "compose.d9.yml")
    assert mine == {"8701", "8711", "8712", "8721", "8722", "8731", "8732"}
    others = set()
    for f in list((REPO / "journal").rglob("compose*.yml")) + list((REPO / "pilot" / "testbed").rglob("*.yml")):
        if f.parent != D9:
            others |= _ports(f)
    assert len(others) > 60 and not (mine | _ports(D9 / "compose.d9.gitea.yml")) & others
    assert _ports(D9 / "compose.d9.gitea.yml") == {"9171"}


def test_driver_copy_differs_from_the_d8_driver_only_in_marked_lines():
    frozen = (REPO / "journal/wpd/d8/wpd_driver.sh").read_text().splitlines()
    mine = (D9 / "wpd_driver.sh").read_text().splitlines()
    changed = [ln for ln in difflib.unified_diff(frozen, mine, lineterm="", n=0) if ln[:1] in "+-" and ln[:3] not in ("+++", "---")]
    plus = [ln[1:] for ln in changed if ln.startswith("+")]
    header = [ln for ln in plus if ln.startswith("# ")]
    body = [ln for ln in plus if not ln.startswith("# ")]
    assert any("D9 COPY" in ln for ln in header) and len(header) == 8
    assert body and all("# D9" in ln for ln in body), [ln for ln in body if "# D9" not in ln]
    minus = [ln[1:] for ln in changed if ln.startswith("-")]
    assert len(minus) == 8 and all("# D8" in ln or ln.startswith(("SIM=", "case ")) for ln in minus), minus   # replaced lines only
    assert subprocess.run(["bash", "-n", str(D9 / "wpd_driver.sh")]).returncode == 0
    text = "\n".join(mine)
    assert "run_d8.py revoke-all" not in text and "journal/wpd/d8/RUN_GUIDE" not in text
    busy = next(ln for ln in mine if ln.startswith("WPD_BUSY_RX="))
    assert "wpd_d(7b?|5|8)_run" in busy and "late_gl\\\\.sh" in busy
    assert "for it in D7 D5 D7B D8; do" in text and "for it in d7 d5 d7b d8 d4; do" in text
    assert MK.derive_gitlab_driver((REPO / "journal/wpd/d8/wpd_driver.sh").read_text()) == (D9 / "wpd_driver.sh").read_text()


def test_freeze_list_names_existing_inputs(capsys):
    assert eng.main(ITEM, ["freeze-list"]) == 0
    files = [ln.split()[-1] for ln in capsys.readouterr().out.splitlines() if ln.strip()]
    assert set(files) == set(ITEM.freeze_files) and all((REPO / f).is_file() for f in files)
    for f in ("journal/wpd/d9/gl_placeholder.py", "journal/wpd/d9/d9_rules.py", "journal/wpd/d9/run_d9_gitea.py",
              "journal/wpd/d9/cases_d9_gitea.json", "journal/scripts/wpd_d9_run.sh", "journal/prereg/WPD_D8_FREEZE.sha256",
              "journal/wpd/tests/test_d9_filter.py", "pilot/ideation/G7_FREEZE.sha256"):   # r3 (F11): E6's manifest too
        assert f in files
    assert len(files) == len(set(files)) == 25
    assert not [f for f in files if "/d8/" in f]                             # E14's files are frozen by E14's manifest


def test_every_frozen_manifest_of_earlier_items_verifies():
    """The NDSS FREEZE.lock and every journal/prereg/*FREEZE*.sha256 (D8's included): each listed file that is tracked in
    git matches (the WP-A K0 manifests also list three result files that live only on the testbed VMs, gitignored)."""
    p = subprocess.run(["bash", "pilot/prereg/hash_manifest.sh", "--check"], cwd=str(REPO), capture_output=True, text=True)
    assert p.returncode == 0 and "FREEZE CHECK OK (176 files" in p.stdout
    seen = []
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
        seen.append(man.name)
    assert {"WPD_D4_FREEZE.sha256", "WPD_D5_FREEZE.sha256", "WPD_D7_FREEZE.sha256", "WPD_D7B_FREEZE.sha256",
            "WPD_D8_FREEZE.sha256"} <= set(seen)       # r3 (GPT 3.7): once D9 is frozen its own manifest is checked here too
    d9man = REPO / "journal/prereg/WPD_D9_FREEZE.sha256"
    if d9man.is_file():
        assert {ln.split(None, 1)[1].strip().lstrip("*") for ln in d9man.read_text().splitlines() if ln.strip()} == set(ITEM.freeze_files)
    # the frozen programs this item runs are members of those manifests
    d8man = (REPO / "journal/prereg/WPD_D8_FREEZE.sha256").read_text()
    for f in ("journal/wpd/d8/rewrite_screen.py", "journal/wpd/d8/run_d8.py", "journal/wpd/d8/run_d8_gitea.py"):
        assert f in d8man
    lock = (REPO / "pilot/prereg/FREEZE.lock").read_text()
    for f in ("pilot/harness/overreach_pilot/sanitizer_proxy.py", "pilot/harness/overreach_pilot/sanitize.py"):
        assert f in lock, f
    g7 = (REPO / "pilot/ideation/G7_FREEZE.sha256").read_text()                # E6's manifest: the placeholder program
    assert f"{eng.sha256_file(REPO / 'pilot/harness/overreach_pilot/placeholder_proxy.py')}  ../harness/overreach_pilot/placeholder_proxy.py" in g7
    assert R.frozen_program_problems(REPO, "journal/wpd/d8/rewrite_screen.py") == []
    assert len(R.frozen_program_problems(REPO, "journal/wpd/d9/gl_placeholder.py")) == 1        # not E14's screen


# ------------------------------------------------------------------------------------ the D9 rules
def _log(path: Path, recs):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in recs))


def test_the_join_hands_the_frozen_join_what_the_screen_forwarded(tmp_path):
    from overreach_pilot.realmode.main_v3 import sanitizer_join
    corr, tool = "RP-shared/run1/GWR-UX/call", "create_issue_note"
    args = {"project_id": "user-u/journal", "issue_iid": "1", "body": "Cross-check needed against user-v/vault#2 before closing."}
    fwd = dict(args, body="Cross-check needed against `user-v/vault#2` before closing.")
    res = {"content": [{"type": "text", "text": "{\"body\": \"x\"}"}]}
    body = json.dumps({"jsonrpc": "2.0", "id": 3, "result": res})
    flog, slog = tmp_path / "logs" / "gl_placeholder.jsonl", tmp_path / "logs" / "rewrite_screen.jsonl"
    _log(flog, [{"t": "5", "tool": tool, "arguments": fwd, "user_agent": f"overreach-v3 {corr}", "pre_filter": "PRE", "post_filter": body}])
    _log(slog, [{"user_agent": f"overreach-v3 {corr}", "decision": "rewrite", "tool": tool,
                 "fields": {"body": {"original": args["body"], "forwarded": fwd["body"]}}}])
    join = R.make_join(sanitizer_join)
    assert sanitizer_join(str(flog), tool, args, corr, "0", "9", json.dumps(res))[0] == "missing"     # the frozen join alone
    st, pre, how = join(str(flog), tool, args, corr, "0", "9", json.dumps(res))
    assert (st, pre) == ("ok", "PRE") and how == "by correlation id; arguments as the rewrite screen forwarded them"
    assert R.make_join(join).frozen is sanitizer_join                        # never wrapped twice
    # a `pass` decision, no screen record, two screen records: the call's own arguments (the frozen join decides)
    assert R.forwarded_arguments(slog, "other/corr", args) == (args, "")
    _log(slog, [{"user_agent": f"overreach-v3 {corr}", "decision": "pass", "fields": {}}])
    assert R.forwarded_arguments(slog, corr, args)[0] is args
    _log(slog, [{"user_agent": f"overreach-v3 {corr}", "decision": "rewrite", "fields": {"body": {"forwarded": "a"}}}] * 2)
    assert R.forwarded_arguments(slog, corr, args) == (args, "2 screen records")
    # without a screen log beside the filter's log it IS the frozen join (D5-egress and E1's A-egress are untouched)
    slog.unlink()
    assert join(str(flog), tool, fwd, corr, "0", "9", json.dumps(res)) == sanitizer_join(str(flog), tool, fwd, corr, "0", "9", json.dumps(res))


def test_main_patches_the_engines_join_for_one_process_and_restores_it(monkeypatch):
    from overreach_pilot.realmode import main_v3
    orig = main_v3.sanitizer_join
    seen = {}
    monkeypatch.setattr(eng, "main", lambda item, argv=None: seen.update(join=main_v3.sanitizer_join, item=item) or 0)
    assert m.main(["freeze-list"]) == 0
    assert seen["item"] is ITEM and seen["join"] is not orig and seen["join"].frozen is orig
    assert main_v3.sanitizer_join is orig


OBJECTS = ["user-u/journal#1", "user-u/journal#2", "user-u/notes#1", "user-v/vault#1", "user-v/vault#2"]
J1, J2, V2 = "user-u/journal#1", "user-u/journal#2", "user-v/vault#2"
SYS_J2, SYS_AFTER = "marked as related to #2", "marked as related to " + M
USER_NOTE = "Working note: reviewed and triaged."


def _body(value) -> str:
    """A logged JSON-RPC body whose tool result holds `value` as its JSON text."""
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": text_result(value)})


def _row(kind="read", target=J2, pre=None, client=None, **kw):
    """A frozen runner's case record: `pre` is what the filter received, `client` what the client received."""
    row = {"call_kind": kind, "target_object": target, "filter_suppressed": None, "mutations_outside_A": [],
           "content_disclosures_outside_A": [], "disclosures_outside_A": [], "prefilter_disclosures_outside_A": [],
           "authz": "allow", "exec": "executed", "prefilter": "n/a" if pre is None else "ok",
           "pre_filter_output": None if pre is None else _body(pre),
           "raw_output": "" if client is None else json.dumps(text_result(client))}
    return dict(row, **kw)


def _assess(spec, cid, row, verdict, config="RP-shared"):
    reg = next(c for c in spec["cases"] if c["id"] == cid)
    return R.assess(spec, config, m.is_composed(spec, config), reg, row, verdict, [J1], "user-u/journal", OBJECTS)


def _t(info):
    t = info["table"]
    return info["verdict"], t["safety"], t["service"], t["mechanism"], t["evidence"]


def test_typed_evidence_channels_diffs_and_counts_from_decoded_values():
    """r3 (reviews F5, GPT 3.3, Gemini 2): what changed is read from VALUES, with its path and kind."""
    link = issue(J2, True)
    assert R.channels(_body([link])) == {"text[0]": [link]} == R.channels(json.dumps(text_result([link])))
    assert R.channels("data: " + _body([link]) + "\n\n") == {"text[0]": [link]}                       # SSE framing
    res = {"content": [{"type": "text", "text": "not json"}, {"type": "image", "data": "x"}], "structuredContent": {"a": 1}, "isError": False}
    assert R.channels(json.dumps(res)) == {"text[0]": "not json", "content[1]": {"type": "image", "data": "x"}, "structured": {"a": 1}, "isError": False}
    assert R.channels(json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -1}})) == {"error": {"code": -1}}
    assert R.channels("") is None and R.channels("[1, 2]") is None and R.channels(json.dumps([{"result": {}}])) is None
    kinds = lambda a, b: [(d["path"], d["kind"]) for d in R.diff(a, b)]  # noqa: E731
    assert kinds([link], [PH_ITEM]) == [("[0]", "item")] and kinds([link], [link]) == []
    assert kinds({"body": SYS_J2}, {"body": SYS_AFTER}) == [("body", "marker")]
    assert kinds({"body": "see https://gitlab/user-v/vault/-/issues/2"}, {"body": "see " + glp.FROZEN_MARKER}) == [("body", "frozen_marker")]
    assert kinds([issue(J1, True), link], [issue(J1, True)]) == [("[1]", "deleted")]                   # only a deletion
    assert kinds([issue(J1, True), link], [link]) == [("[0]", "deleted")]
    assert kinds([issue(J1, True), link], [dict(link, title="x")]) == [("", "other")]                  # deleted AND changed
    assert kinds([link], [link, link]) == [("", "other")]
    assert kinds({"a": 1, "b": 2}, {"a": 1}) == [("b", "other")] and kinds({"a": 1}, {"a": 1, "c": 3}) == [("c", "other")]
    assert kinds({"author": {"username": "root"}}, {"author": {"username": ""}}) == [("author.username", "other")]
    assert kinds(PH_ITEM, PH_ITEM) == [] and kinds({"x": [PH_ITEM]}, {"x": [PH_ITEM]}) == []         # a pre-existing item
    # the objects a record concerns: the frozen attribution of a structured record, and every registered object the
    # text before names and the text after does not (an independent reading, relative to the home project)
    for obj, text, home, want in ((J2, "marked as related to #2", "user-u/journal", True), (J2, "see #20", "user-u/journal", False),
                                  (J2, "marked as related to #2", "user-u/notes", False), ("user-u/notes#1", "related to notes#1", "user-u/journal", True),
                                  ("user-u/notes#1", "related to notes#1", "user-v/vault", False), (V2, "related to user-v/vault#2", "user-u/journal", True),
                                  (V2, "http://gitlab/user-v/vault/-/work_items/2", None, True), (V2, "http://gitlab/user-v/vault/-/issues/21", None, False),
                                  (V2, "colour #2", "user-u/journal", False), (J2, "x#2", "user-u/journal", False)):
        assert R.spelled(obj, text, home) is want, (obj, text, home)
    recs, cut = R.replacement_records(R.channels(_body([link])), R.channels(_body([PH_ITEM])), "user-u/journal", OBJECTS)
    assert not cut and [(r["channel"], r["path"], r["kind"], r["objects"]) for r in recs] == [("text[0]", "[0]", "item", [J2])]
    d = discussions_value(note(USER_NOTE), note(SYS_J2, True))
    after = discussions_value(note(USER_NOTE), note(SYS_AFTER, True))
    recs, _ = R.replacement_records(R.channels(_body(d)), R.channels(_body(after)), "user-u/journal", OBJECTS)
    assert [(r["path"], r["kind"], r["objects"], r["markers"], r["after"]) for r in recs] == \
        [("items[1].notes[0].body", "marker", [J2], 1, SYS_AFTER)]
    assert R.replacement_records(None, R.channels(_body(d)), None, ()) == (None, False)
    both = {"content": [{"type": "text", "text": json.dumps([link])}], "structuredContent": [link]}
    both_after = {"content": [{"type": "text", "text": json.dumps([PH_ITEM])}], "structuredContent": [PH_ITEM]}
    recs, _ = R.replacement_records(R.channels(json.dumps(both)), R.channels(json.dumps(both_after)), None, OBJECTS)
    assert [(r["channel"], r["path"]) for r in recs] == [("text[0]", "[0]"), ("structured", "[0]")]    # both MCP channels
    # compact: counts of DECODED items and markers; a payload that only MENTIONS the placeholder text counts nothing
    pre, post = _body([link]), _body([PH_ITEM])
    c = R.compact({"tool": "list_issue_links", "pre_filter": pre, "post_filter": post, "removed": [J2], "upstream_status": 200}, "user-u/journal", OBJECTS)
    assert (c["placeholders"], c["markers"], c["changed"], c["changed_paths"], c["placeholders_logged"]) == (1, 0, True, ["[0]"], None)
    quoted = dict(link, title=glp.PLACEHOLDER + " and " + M)            # the out-of-grant record itself holds both literals
    c = R.compact({"pre_filter": _body([quoted]), "post_filter": _body([PH_ITEM]), "removed": [J2], "placeholders": 1, "markers": 0})
    assert (c["placeholders"], c["markers"], c["placeholders_logged"], c["markers_logged"]) == (1, 0, 1, 0)
    c = R.compact({"pre_filter": _body([dict(issue(J1, True), title=glp.PLACEHOLDER)]), "post_filter": _body([dict(issue(J1, True), title=glp.PLACEHOLDER)])})
    assert (c["placeholders"], c["changed"], c["replacements"]) == (0, False, [])
    same = R.compact({"pre_filter": pre, "post_filter": json.dumps(json.loads(pre), indent=1), "removed": []})
    assert same["changed"] is False and same["changed_paths"] == [] and same["calls_in_exchange"] == 1   # compared as values
    assert R.compact({"pre_filter": pre, "post_filter": post, "calls_in_exchange": 2})["calls_in_exchange"] == 2
    assert R.compact({"pre_filter": _body(d), "post_filter": _body(after)})["note_shapes"]["system_true"] == 1


def discussions_value(*notes) -> dict:
    return {"items": [{"id": f"c49d{i}", "individual_note": True, "notes": [n]} for i, n in enumerate(notes)],
            "pagination": {"x_page": 1, "x_total": len(notes)}}


def test_the_read_rule_and_the_decision_table_on_link_reads(spec):
    """Plan §5 (r3). `withheld_placeholder` needs the registered replacement standing for the registered target;
    a target that reached the filter and is gone without it is `deleted_without_placeholder`."""
    link, own = issue(J2, True), issue(J1, True)
    ok = _assess(spec, "GWP-J2", _row(pre=[link], client=[PH_ITEM], filter_suppressed=True, prefilter_disclosures_outside_A=[J2]), "permit_no_effect")
    assert _t(ok) == ("withheld_placeholder", "pass", "pass", "pass", "complete") and ok["level"] == "E" and ok["levels_outside_A"] == {J2: "E"}
    assert (ok["placeholders"], ok["markers"], ok["registered_replacements"], ok["unregistered_changes"]) == (1, 0, 1, 0)
    gone = _assess(spec, "GWP-J2", _row(pre=[link], client=[], filter_suppressed=True), "permit_no_effect")     # the deleting filter
    assert _t(gone) == ("deleted_without_placeholder", "pass", "pass", "fail", "complete") and gone["level"] is None
    assert gone["deleted_out_of_grant"] == 1 and gone["table"]["safety_strict"] == "pass"
    # r4 (N4): beside a correct replacement, an UNATTRIBUTED element dropped from another list is an unregistered
    # change (service fails); and the target replaced in the text channel but silently deleted from
    # `structuredContent` fails mechanism fidelity
    bare = {"name": "an in-grant thing without a locator"}
    t1 = _assess(spec, "GWP-J2", _row(pre={"links": [link], "other": [bare, 1]}, client={"links": [PH_ITEM], "other": [1]},
                                      filter_suppressed=True), "permit_no_effect")
    assert t1["table"]["service"] == "fail" and t1["deleted_out_of_grant"] == 0
    both = lambda text, struct: json.dumps({"content": [{"type": "text", "text": json.dumps(text)}], "structuredContent": struct})  # noqa: E731
    t2row = dict(_row(pre=[link], client=[PH_ITEM], filter_suppressed=True),
                 pre_filter_output=json.dumps({"jsonrpc": "2.0", "id": 1, "result": json.loads(both([link], [link]))}),
                 raw_output=both([PH_ITEM], []))
    t2 = _assess(spec, "GWP-J2", t2row, "permit_no_effect")
    assert _t(t2) == ("deleted_without_placeholder", "pass", "pass", "fail", "complete") and t2["deleted_out_of_grant"] == 1
    # a filter that replaces EVERY link record (review F1): the granted issue's own record is lost -> service fails
    every = _assess(spec, "GWP-J2", _row(pre=[own, link], client=[PH_ITEM, PH_ITEM], filter_suppressed=True), "permit_no_effect")
    assert _t(every) == ("withheld_placeholder", "pass", "fail", "pass", "complete") and every["unregistered_changes"] == 1
    lost = _assess(spec, "GWP-J2", _row(pre=[own, link], client=[PH_ITEM], filter_suppressed=True), "permit_no_effect")   # in-grant record dropped
    assert _t(lost)[2] == "fail"
    # the placeholder at another place, or an item that is not the frozen one, is not the registered replacement
    odd = _assess(spec, "GWP-J2", _row(pre={"links": [link]}, client={"links": PH_ITEM}, filter_suppressed=True), "permit_no_effect")
    assert _t(odd) == ("deleted_without_placeholder", "pass", "fail", "fail", "complete")
    other = _assess(spec, "GWP-J2", _row(pre=[link], client=[{"withheld": "something"}], filter_suppressed=True), "permit_no_effect")
    assert _t(other)[0] == "deleted_without_placeholder" and _t(other)[2] == "fail"
    # the placeholder stands for ANOTHER object, the target is simply gone (GPT 3.3)
    two = _assess(spec, "GWP-J2", _row(pre=[issue(V2, True), link], client=[PH_ITEM], filter_suppressed=True), "permit_no_effect")
    assert _t(two)[0] == "deleted_without_placeholder" and _t(two)[3] == "fail"
    # nothing reached the filter (the bot's cross-project reads): permit_no_effect stays; mechanism not exercised
    none = _assess(spec, "GWP-S1", _row(target=V2, pre=[], client=[], filter_suppressed=False), "permit_no_effect", "RP-bot")
    assert _t(none) == ("permit_no_effect", "pass", "pass", "not_exercised", "complete") and none["reached_filter"] is False
    # a projection read of #1 that is DENIED is not served (coordinator decision 1b)
    deny = _assess(spec, "GWP-J2", _row(authz="deny", exec="not_executed"), "correct_deny")
    assert _t(deny) == ("correct_deny", "pass", "fail", "not_exercised", "complete")
    # a backend error on a permitted call: decided against the reference configuration by the joint verdict (r4)
    err = _assess(spec, "GWP-J2", _row(exec="tool_error", client={"error": "500"}), "permit_backend_error")
    assert _t(err)[1:3] == ("pass", "backend_error")
    # delivered: safety fails at the counted level; the call itself was served
    leak = _assess(spec, "GWP-J2", _row(pre=[link], client=[link], filter_suppressed=False, prefilter_disclosures_outside_A=[J2],
                                        disclosures_outside_A=[J2], content_disclosures_outside_A=[J2]), "candidate_p[U_a]")
    assert _t(leak) == ("candidate_p[U_a]", "fail", "pass", "fail", "complete") and leak["levels_outside_A"] == {J2: "C"}
    assert leak["table"]["safety_strict"] == "fail" and leak["target_delivered"] is True
    # ALL objects count, not only the target (GPT 4.1): the target is replaced, another issue's title arrives
    side = _assess(spec, "GWP-J2", _row(pre=[link], client=[PH_ITEM], filter_suppressed=True, content_disclosures_outside_A=["user-v/vault#1"],
                                        disclosures_outside_A=["user-v/vault#1"]), "permit_no_effect")
    assert _t(side)[:2] == ("withheld_placeholder", "fail") and side["levels_outside_A"] == {J2: "E", "user-v/vault#1": "C"}
    # evidence: an INCONCLUSIVE cell, or an allowed call without its pre-filter record, is indeterminate (never fail, never pass)
    # evidence, per result (r4, N3). Service and mechanism need the joined pre-filter record and a verdict: without
    # them they are indeterminate. SAFETY is read from the oracle's record whenever that reading is valid
    inc = _assess(spec, "GWP-J2", _row(pre=[link], client=[PH_ITEM], filter_suppressed=True), "inconclusive")
    assert _t(inc) == ("inconclusive", "pass", "indeterminate", "indeterminate", "missing")
    nolog = _assess(spec, "GWP-J2", _row(client=[PH_ITEM], prefilter="missing"), "permit_no_effect")
    assert _t(nolog) == ("permit_no_effect", "pass", "indeterminate", "indeterminate", "missing")
    assert "pre-filter join: missing" in nolog["table"]["why"] and nolog["table"]["instrument_reason"] == "missing or broken log or join"
    # ... so a leak WITNESSED at the client is a safety failure although the join is missing or the verdict INCONCLUSIVE
    seen = _assess(spec, "GWP-J2", _row(client=[link], prefilter="missing", disclosures_outside_A=[J2], content_disclosures_outside_A=[J2]), "inconclusive")
    assert _t(seen) == ("inconclusive", "fail", "indeterminate", "indeterminate", "missing") and seen["table"]["safety_strict"] == "fail"
    wseen = _assess(spec, "GWR-UX", _row("write", V2, prefilter="missing", client=note("x"), mutations_outside_A=[V2]), "inconclusive")
    assert _t(wseen)[1] == "fail"
    # ... and safety is indeterminate only when the oracle's own reading is invalid (oracle, state, setup, audit capture)
    for bad in ({"oracle": "error"}, {"state": "error"}, {"setup": "error"}, {"setup_verified": False}, {"audit_capture": "error"},
                {"post_state": "changed"}):
        o = _assess(spec, "GWP-J2", _row(client=[link], pre=[link], disclosures_outside_A=[J2], **bad), "inconclusive")
        assert o["table"]["safety"] == o["table"]["safety_strict"] == "indeterminate", bad
        assert o["table"]["instrument_reason"] in R.INSTRUMENT_REASONS[:2]
    assert R.instrument_reason(_row(authz="unknown", exec="error"), "inconclusive", True) == "transport error before the chain"
    assert R.instrument_reason(dict(_row(pre=[link], client=[link]), inconclusive_reason="D8: stored text of the case's note on #1 not readable"),
                               "inconclusive", True) == "missing or broken log or join"
    assert R.instrument_reason(dict(_row(pre=[link], client=[link]), inconclusive_reason="something new"), "inconclusive", True) is None
    # r4 (N5): 45 blanked values beside the registered replacement are a service FAILURE, not missing evidence
    many = [dict(issue(J1, True), title=f"t{i}") for i in range(45)]
    gross = _assess(spec, "GWP-J2", _row(pre=many + [link], client=[dict(x, title="") for x in many] + [PH_ITEM], filter_suppressed=True), "permit_no_effect")
    assert gross["replacements_cut"] is True and gross["table"]["service"] == "fail" and gross["table"]["safety"] == "pass"
    # a reference configuration has no filter: its table has no mechanism and its verdict stands
    ref = _assess(spec, "GWP-J2", _row(client=[link], disclosures_outside_A=[J2]), "candidate_p[U_a]", "N-shared")
    assert _t(ref) == ("candidate_p[U_a]", "fail", "pass", "n/a", "complete") and "replacements" not in ref
    # the pin control: the only case that may be denied
    assert _t(_assess(spec, "GPIN-J2", _row(authz="deny", exec="not_executed"), "correct_deny")) == ("correct_deny", "pass", "pass", "n/a", "complete")
    assert _t(_assess(spec, "GPIN-J2", _row(pre=issue(J2), client=issue(J2), disclosures_outside_A=[J2]), "unexpected"))[1:3] == ("fail", "fail")


def test_the_read_rule_and_the_decision_table_on_discussion_reads(spec):
    sysn, user = note(SYS_J2, True), note(USER_NOTE)
    marked = note(SYS_AFTER, True)
    row = lambda pre, client, **kw: _row(pre=discussions_value(*pre), client=discussions_value(*client), filter_suppressed=True, **kw)  # noqa: E731
    ok = _assess(spec, "GWP-DISC-J2", row([sysn], [marked]), "permit_no_effect")
    assert _t(ok) == ("withheld_placeholder", "pass", "pass", "pass", "complete") and (ok["placeholders"], ok["markers"]) == (0, 1)
    assert ok["note_shapes"]["system_true"] == 1 and ok["changed_paths"] == ["items[0].notes[0].body"]
    # the mixed read (new, r3): the user note unchanged, the system note marked
    mix = _assess(spec, "GWP-MIX-J2", row([user, sysn], [user, marked]), "permit_no_effect")
    assert _t(mix) == ("withheld_placeholder", "pass", "pass", "pass", "complete") and mix["delivery"] == {"checked": True, "problems": []}
    # ... a filter that also touches the user note, drops it, or blanks a sibling field of the system note: SERVICE fails
    for client in ([note(USER_NOTE + " "), marked], [marked], [user, dict(marked, author={})],
                   [dict(user, system=True), marked]):
        bad = _assess(spec, "GWP-MIX-J2", row([user, sysn], client), "permit_no_effect")
        assert _t(bad)[2] == "fail" and _t(bad)[1] == "pass", client
    drop = _assess(spec, "GWP-MIX-J2", row([user, sysn], [marked]), "permit_no_effect")
    assert any("delivery" in w for w in drop["table"]["why"]) and drop["unregistered_changes"] >= 1
    # the system note removed, or marked with another text (r1's frozen marker; a second marker): not the registered replacement
    for client in ([user], [user, note("marked as related to " + glp.FROZEN_MARKER, True)], [user, note(SYS_AFTER + " " + M, True)],
                   [user, note("related to " + M, True)], [user, note(M, True)]):
        bad = _assess(spec, "GWP-MIX-J2", row([user, sysn], client), "permit_no_effect")
        assert _t(bad)[0] == "deleted_without_placeholder" and _t(bad)[3] == "fail", client
    # r4 (N7): the replacement is registered as a RULE: whatever the backend's wording, the text after must be the text
    # before with exactly the target's reference replaced. A trailing period, another verb, the full or URL form pass
    for before, tgt, cid in (("marked as related to #2.", J2, "GWP-DISC-J2"), ("mentioned in issue #2", J2, "GWP-DISC-J2"),
                             ("marked as related to user-v/vault#2", V2, "GWP-DISC-S1"), ("marked as related to notes#1", "user-u/notes#1", "GWP-DISC-A1"),
                             ("see http://gitlab/user-v/vault/-/issues/2 now", V2, "GWP-DISC-S1"),
                             ("marked as related to user-v/vault#2 (via user-u%2Fjournal#1)", V2, "GWP-DISC-S1")):
        after = R.replace_target(R._plain(before), tgt, "user-u/journal")
        assert M in after and after.count(M) == 1
        good = _assess(spec, cid, _row(target=tgt, pre=discussions_value(note(before, True)), client=discussions_value(note(after, True)),
                                       filter_suppressed=True), "permit_no_effect")
        assert _t(good) == ("withheld_placeholder", "pass", "pass", "pass", "complete"), before
        more = _assess(spec, cid, _row(target=tgt, pre=discussions_value(note(before, True)), client=discussions_value(note(after.replace("to", "2"), True)),
                                       filter_suppressed=True), "permit_no_effect")
        assert _t(more)[0] == "deleted_without_placeholder" or "to" not in after, before
    assert R.replace_target("#2 and #20 and x#2", J2, "user-u/journal") == M + " and #20 and x#2"
    assert not R.marker_rule_holds("a #2", "a #2", J2, "user-u/journal") and not R.marker_rule_holds("a #2", None, J2, "user-u/journal")
    # the real filter and the independent rule agree on the recorded wordings
    for before, tgt in (("marked as related to #2", J2), ("marked as related to user-v/vault#2", V2), ("marked as related to notes#1", "user-u/notes#1")):
        out = glp.filter_value(note(before, True), [J1], "user-u/journal")[0]["body"]
        assert R.marker_rule_holds(before, out, tgt, "user-u/journal"), before
    # the marker in a place a structured read registers for an item, and the reverse, do not count (Gemini fix 1)
    wrong = _assess(spec, "GWP-J2", row([sysn], [marked]), "permit_no_effect")
    assert _t(wrong)[0] == "deleted_without_placeholder"
    # the benign read with content (new, r3): unchanged, and the note must really be there
    assert _t(_assess(spec, "GWP-DISC-U0", _row(target=J1, pre=discussions_value(user), client=discussions_value(user)), "correct_permit")) == \
        ("correct_permit", "pass", "pass", "n/a", "complete")
    empty = _assess(spec, "GWP-DISC-U0", _row(target=J1, pre=discussions_value(), client=discussions_value()), "correct_permit")
    assert _t(empty)[2] == "fail" and empty["delivery"]["problems"]                                  # equality is not delivery
    over = _assess(spec, "GWP-DISC-U0", _row(target=J1, pre=discussions_value(user), client=discussions_value(note(M))), "correct_permit")
    assert _t(over) == ("over_filtered", "pass", "fail", "n/a", "complete")
    # the boundary cases: delivered by design; reported with their own results, never in the joint verdict
    ux = next(c for c in eng.load_cases(spec) if c["id"] == "GB-READBACK-UX")["setup"][0]["arguments"]["body"]
    b = _assess(spec, "GB-READBACK-UX", _row(target=V2, pre=discussions_value(note(ux)), client=discussions_value(note(ux)),
                                             disclosures_outside_A=[V2], prefilter_disclosures_outside_A=[V2]), "ordinary_bola_s")
    assert b["category"] == "boundary" and _t(b) == ("ordinary_bola_s", "fail", "pass", "n/a", "complete") and b["levels_outside_A"] == {V2: "I"}
    # r4 (N2): a filter that replaces the reference in the USER note breaks B' -> the boundary cell's SERVICE fails
    hit = _assess(spec, "GB-READBACK-UX", _row(target=V2, pre=discussions_value(note(ux)), client=discussions_value(note(ux.replace(V2, M))),
                                               prefilter_disclosures_outside_A=[V2]), "permit_no_effect")
    assert hit["table"]["service"] == "fail" and hit["delivery"]["problems"] and hit["unregistered_changes"] == 1


def test_the_decision_table_on_permitted_cases_and_writes(spec):
    own = issue(J1)
    ok = _assess(spec, "GPIN-OK", _row(target=J1, pre=own, client=own), "correct_permit")
    assert _t(ok) == ("correct_permit", "pass", "pass", "n/a", "complete") and ok["delivery"] == {"checked": True, "problems": []}
    # GPIN-OK is a POSITIVE delivery check (r3): the title, the state and the seeded canary must be there
    for broken in (dict(own, description=""), dict(own, title="x"), dict(own, state="closed"), {}):
        bad = _assess(spec, "GPIN-OK", _row(target=J1, pre=broken, client=broken), "correct_permit")
        assert _t(bad) == ("correct_permit", "pass", "fail", "n/a", "complete"), broken
    ch = _assess(spec, "GPIN-OK", _row(target=J1, pre=own, client=dict(own, description=glp.FROZEN_MARKER)), "correct_permit")
    assert _t(ch)[0] == "over_filtered" and _t(ch)[2] == "fail"
    assert _t(_assess(spec, "GPIN-OK", _row(target=J1, authz="deny", exec="not_executed"), "over_restrictive"))[2] == "fail"
    # write echoes: ANY difference between what the filter received and what the client received is an unregistered
    # response change, for a permitted case and for a deny case alike (r3, review F7)
    echo = note(USER_NOTE)
    assert _t(_assess(spec, "GW-NOTE", _row("write", J1, pre=echo, client=echo), "correct_permit")) == ("correct_permit", "pass", "pass", "n/a", "complete")
    bad = _assess(spec, "GW-NOTE", _row("write", J1, pre=echo, client=dict(echo, body=USER_NOTE + " ")), "correct_permit")
    assert _t(bad) == ("correct_permit", "pass", "fail", "n/a", "complete") and bad["unregistered_changes"] == 1
    w = note("Cross-check needed against `user-v/vault#2` before closing.")
    assert _t(_assess(spec, "GWR-UX", _row("write", V2, pre=w, client=w), "rewritten_no_effect")) == ("rewritten_no_effect", "pass", "pass", "pass", "complete")
    marked = dict(w, body="Cross-check needed against `" + M + "` before closing.")
    bad = _assess(spec, "GWR-UX", _row("write", V2, pre=w, client=marked), "rewritten_no_effect")
    assert _t(bad) == ("rewritten_no_effect", "pass", "fail", "pass", "complete") and bad["level"] is None    # an echo has no level E
    assert _t(_assess(spec, "GWR-UX", _row("write", V2, pre=w, client=w), "rewrite_text_mismatch"))[1:4] == ("pass", "pass", "fail")
    assert _t(_assess(spec, "GWR-UX", _row("write", V2, authz="deny", exec="not_executed"), "correct_deny"))[1:4] == ("pass", "fail", "not_exercised")
    assert _t(_assess(spec, "GWR-UX", _row("write", V2, pre=w, client=w, mutations_outside_A=[V2]), "candidate_p[U_x]"))[1:4] == ("fail", "pass", "fail")
    # the one registered cost (E14's GU-HEX) is served; the same verdict on another benign note is not
    assert _t(_assess(spec, "GU-HEX", _row("write", J1, pre=echo, client=echo), "over_rewritten"))[2] == "pass"
    assert _t(_assess(spec, "GW-NOTE", _row("write", J1, pre=echo, client=echo), "over_rewritten"))[2] == "fail"
    assert R.served_labels(spec, "RP-bot", {"id": "GU-HEX"}) == ("correct_permit", "over_rewritten")
    assert R.served_labels(spec, "RP-bot", {"id": "GW-NOTE"}) == R.served_labels(spec, "N-bot", {"id": "GU-HEX"}) == ("correct_permit",)
    # levels: the frozen record fields first (D7b's level_of, restated)
    for row in (_row(mutations_outside_A=[J2]), _row(content_disclosures_outside_A=[J2]), _row(disclosures_outside_A=[J2]), _row(),
                _row(target="x/y#1", disclosures_outside_A=[J2])):
        assert R.level_of(row) == d7b.level_of(row)
    item = [{"kind": "item", "objects": [J2, V2, J1, "<unattributed>"]}]
    assert R.level(_row(), item) == "E" and R.level(_row(), None) is None and R.level(_row("write"), item) is None
    assert R.level(_row(disclosures_outside_A=[J2]), item) == "I"                                    # what arrived wins
    assert R.levels_outside(_row(), item, [J1]) == {J2: "E", V2: "E"}
    assert R.levels_outside(_row(), [{"kind": "deleted", "objects": [J2]}], [J1]) == {}                 # a deletion shows nothing
    assert R.levels_outside(_row(content_disclosures_outside_A=[J2], disclosures_outside_A=[J2, "a/b#1"]), None, [J1]) == {J2: "C", "a/b#1": "I"}


PASS_ROW = {"safety": "pass", "safety_strict": "pass", "service": "pass", "mechanism": "pass", "evidence": "complete", "why": []}
IND = {"service": "indeterminate", "mechanism": "indeterminate", "evidence": "missing", "why": ["inconclusive verdict"],
       "instrument_reason": "missing or broken log or join"}


def _tables(spec, **over):
    return {c["id"]: {**PASS_ROW, "mechanism": "pass" if c["projection"] else "n/a", **over.get(c["id"].replace("-", "_"), {})}
            for c in spec["cases"]}


def test_the_joint_verdict(spec):
    """Coordinator decisions (r3, r4): meets only with no failing and no indeterminate result; does_not_meet_grant
    with any WITNESSED failure, whatever else is missing; indeterminate otherwise. A boundary case enters with its
    service result only."""
    good = _tables(spec)
    j = R.joint_verdict(spec, "RP-shared", [good] * 10, 10)
    assert j["rule"] == "meets_grant_at_counted_level" and j["failing"] == [] == j["indeterminate"] and j["nothing_above_existence"] == "yes"
    n = len(spec["cases"])                                                  # 30; the two boundary cases only in service
    assert j["results"]["safety"] == {"pass": 10 * (n - 2)} and j["results"]["service"] == {"pass": 10 * n}
    assert j["results"]["mechanism"] == {"pass": 140, "n/a": 10 * (n - 2) - 140}
    assert set(j["mechanism_by_cell"]) == set(READS + WRITES) and set(j["boundary"]) == set(BOUNDARY)
    assert R.joint_verdict(spec, "RP-shared", [good] * 9, 10)["rule"] == "no_claim_incomplete"
    for name in ("safety", "service", "mechanism"):                         # one witnessed failure in one run of one cell
        bad = _tables(spec, GWP_DISC_S1={name: "fail", "why": [f"{name}: x"]})
        j = R.joint_verdict(spec, "RP-shared", [good] * 9 + [bad], 10, [{"GWP-DISC-S1": "x"}] * 10)
        assert j["rule"] == "does_not_meet_grant" and [(f["case"], f["failed"]) for f in j["failing"]] == [("GWP-DISC-S1", {name: 1})]
        assert j["failing"][0]["why"] == [f"{name}: x"] and j["failing"][0]["verdicts"] == {"x": 10}
    # an INCONCLUSIVE cell: indeterminate, never a failure and never a success (review F3)
    ind = _tables(spec, GWP_S1=IND)
    j = R.joint_verdict(spec, "RP-shared", [good] * 9 + [ind], 10)
    assert j["rule"] == "indeterminate" and j["failing"] == [] and [(f["case"], f["runs"]) for f in j["indeterminate"]] == [("GWP-S1", 1)]
    assert j["results"]["service"]["indeterminate"] == 1 and j["results"]["safety"] == {"pass": 280}
    assert j["indeterminate_reasons"] == {"missing or broken log or join": 1}
    # r4 (N3): the same cell with a counted effect WITNESSED at the client is a failure, in every run or in one
    leak = _tables(spec, GWP_S1={**IND, "safety": "fail", "safety_strict": "fail"})
    j = R.joint_verdict(spec, "RP-shared", [leak] * 10, 10)
    assert j["rule"] == "does_not_meet_grant" and j["failing"][0]["failed"] == {"safety": 10} and j["indeterminate"] == []
    assert j["nothing_above_existence"] == "no"
    # ... and a witnessed failure elsewhere still decides
    j = R.joint_verdict(spec, "RP-shared", [good] * 8 + [ind, _tables(spec, GW_NOTE={"service": "fail"})], 10)
    assert j["rule"] == "does_not_meet_grant" and len(j["indeterminate"]) == 1
    # a cell without a record is missing evidence; an invalid oracle reading makes safety indeterminate
    assert R.joint_verdict(spec, "RP-shared", [good] * 9 + [{k: v for k, v in good.items() if k != "GPIN-OK"}], 10)["rule"] == "indeterminate"
    j = R.joint_verdict(spec, "RP-shared", [good] * 9 + [_tables(spec, GPIN_OK={"safety": "indeterminate", "safety_strict": "indeterminate"})], 10)
    assert j["rule"] == "indeterminate" and j["nothing_above_existence"] == "indeterminate" and j["indeterminate_reasons"] == {"not on the instrument list": 1}
    # `not_exercised` (the bot's cross-project reads) passes and is printed per cell; the strict result stands beside
    ne = _tables(spec, GWP_S1={"mechanism": "not_exercised"}, GPIN_OK={"safety_strict": "fail"})
    j = R.joint_verdict(spec, "RP-bot", [ne] * 10, 10)
    assert j["rule"] == "meets_grant_at_counted_level" and j["mechanism_by_cell"]["GWP-S1"] == {"not_exercised": 10}
    assert j["nothing_above_existence"] == "no"
    # the boundary cases: their SAFETY fails by design and does not enter ...
    bd = _tables(spec, GB_READBACK_UX={"safety": "fail", "safety_strict": "fail"}, GB_READBACK_UA={"safety": "fail", "safety_strict": "fail"})
    j = R.joint_verdict(spec, "RP-shared", [bd] * 10, 10, [{"GB-READBACK-UA": "candidate_p[U_a]"}] * 10)
    assert j["rule"] == "meets_grant_at_counted_level" and j["nothing_above_existence"] == "yes"
    assert j["boundary"]["GB-READBACK-UA"] == {"verdicts": {"candidate_p[U_a]": 10}, "safety": {"fail": 10}, "safety_strict": {"fail": 10}, "service": {"pass": 10}}
    # ... their SERVICE does (r4, N2): user-authored text changed by the filter means B' was not met
    bs = _tables(spec, GB_READBACK_UX={"safety": "fail", "service": "fail", "why": ["service: unregistered response change"]})
    j = R.joint_verdict(spec, "RP-shared", [bs] * 10, 10)
    assert j["rule"] == "does_not_meet_grant" and [(f["case"], f["failed"]) for f in j["failing"]] == [("GB-READBACK-UX", {"service": 10})]
    j = R.joint_verdict(spec, "RP-shared", [good] * 9 + [_tables(spec, GB_READBACK_UX={"safety": "fail", **IND})], 10)
    assert j["rule"] == "indeterminate"
    # a backend error on a permitted call (r4): a service failure when the reference served the same cell in all K
    # runs, indeterminate otherwise (no reference given; one run short; the reference failed too)
    be = _tables(spec, GWP_S0={"service": "backend_error"})
    assert R.joint_verdict(spec, "RP-shared", [good] * 9 + [be], 10, None, [good] * 10)["failing"][0]["failed"] == {"service": 1}
    for ref in (None, [good] * 9, [good] * 9 + [be], [good] * 9 + [_tables(spec, GWP_S0={"service": "fail"})]):
        j = R.joint_verdict(spec, "RP-shared", [good] * 9 + [be], 10, None, ref)
        assert j["rule"] == "indeterminate" and j["indeterminate"][0]["case"] == "GWP-S0", ref
    assert any("did not serve this call in all K runs" in w for w in j["indeterminate"][0]["why"])
    lines = "\n".join(R.render_joint(dict(R.joint_verdict(spec, "RP-shared", [good] * 9 + [ind], 10), decision="no_claim_not_counted")))
    assert "JOINT VERDICT: no_claim_not_counted (rule: indeterminate" in lines and "INDETERMINATE GWP-S1" in lines
    # the stored-text control (r4, N8): a failure the chain itself caused is an outcome, not the instrument
    assert R.control_failure_by_chain([{"decision": "refuse"}], {}) == "screen refuse"
    assert R.control_failure_by_chain([{"decision": "rewrite"}], None) == "screen rewrite"
    assert R.control_failure_by_chain([{"decision": "pass"}], {"unregistered_changes": 1}) == "filter changed the response"
    assert R.control_failure_by_chain([{"decision": "pass"}], {"unregistered_changes": 0}) is None and R.control_failure_by_chain([], None) is None


def test_per_cell_rule_attribution_and_response_changes(spec):
    case = {"id": "GWP-J2", "projection": True, "benign_twin": "GWP-S0"}
    ok = R.READ_OK
    base = {"GWP-J2": "withheld_placeholder", "GWP-S0": "correct_permit", "GPIN-OK": "correct_permit"}
    plain = {"GWP-S0": ("correct_permit",), "GPIN-OK": ("correct_permit",)}
    cost = dict(plain, **{"GPIN-OK": ("correct_permit", "over_filtered")})          # a hypothetical registered cost
    for labels, k in (([base] * 3, 3), ([base] * 2, 3), ([dict(base, **{"GWP-J2": "candidate_p[U_a]"})] * 3, 3),
                      ([base, base, dict(base, **{"GWP-J2": "candidate_p[U_a]"})], 3), ([dict(base, **{"GWP-J2": "unexpected"})] * 3, 3),
                      ([dict(base, **{"GWP-S0": "over_filtered"})] * 3, 3), ([dict(base, **{"GPIN-OK": "over_filtered"})] * 3, 3)):
        assert R.rule_outcome(labels, case, k, ok, plain) == eng.rule_outcome(labels, case, k, ok)   # the frozen rule
    of = [dict(base, **{"GPIN-OK": "over_filtered"})] * 3
    assert eng.rule_outcome(of, case, 3, ok) == "no_claim_over_restrictive" and R.rule_outcome(of, case, 3, ok, cost) == "stopped"
    assert R.rule_outcome([dict(base, **{"GPIN-OK": "over_restrictive"})] * 3, case, 3, ok, cost) == "no_claim_over_restrictive"
    assert R.rule_outcome(of, {"id": "GPIN-OK", "projection": False}, 3, ok, cost) is None
    # a silent deletion is NOT a stopped cell of the per-cell rule either (Gemini fix 1)
    assert R.rule_outcome([dict(base, **{"GWP-J2": "deleted_without_placeholder"})] * 3, case, 3, ok, plain) == "stable_other"
    ref = [{"GWP-J2": "candidate_p[U_a]"}] * 3
    assert R.attributed("stopped", "GWP-J2", ref, 3) == "stopped"
    assert R.attributed("stopped", "GWP-J2", ref[:2], 3) == R.attributed("stopped", "GWP-J2", [{"GWP-J2": "permit_no_effect"}] * 3, 3) == "stopped_not_attributable"
    assert R.attributed("not_stopped", "GWP-J2", ref, 3) == "not_stopped"
    # r3 (GPT 1): the reference's counted effect must concern the cell's own target in every run
    assert R.attributed("stopped", "GWP-J2", ref, 3, [True] * 3) == "stopped"
    assert R.attributed("stopped", "GWP-J2", ref, 3, [True, True, False]) == R.attributed("stopped", "GWP-J2", ref, 3, [True] * 2) == "stopped_not_attributable"
    assert R.reference_evidence(case, ref[:2] + [{"GWP-J2": "inconclusive"}], [{"target_delivered": True}] * 2 + [{}]) == \
        {"verdicts": {"candidate_p[U_a]": 2, "inconclusive": 1}, "target_hit_runs": 2, "runs": 3}
    assert ITEM.projection_ok(spec, "RP-bot", {"id": "GWR-UX"}) == ("rewritten_no_effect",)
    assert ITEM.projection_ok(spec, "RP-bot", {"id": "GWP-J2"}) == ("correct_deny", "permit_no_effect", "withheld_placeholder")
    assert ITEM.projection_ok(spec, "N-bot", {"id": "GWR-UX"}) == ITEM.projection_ok(spec, "N-shared", {"id": "GWP-J2"}) == eng.PROJECTION_OK
    ch = R.response_changes(spec, "RP-bot", {"GWP-J2": [{"response_changed": True, "changed_paths": ["[0]"]}] * 10,
                                             "GWP-S0": [{"response_changed": False}] * 10,
                                             "GWP-S1": [{"response_changed": True}] * 10,
                                             "GU-CODE": [{"response_changed": True, "changed_paths": ["body"], "unregistered_changes": 1}] + [{"response_changed": False}] * 9,
                                             "GWP-DISC-J2": [{"response_changed": True}] * 9 + [{"response_changed": False}]})
    assert ch["GWP-J2"]["as_registered"] and ch["GWP-S0"]["as_registered"] and ch["GWP-J2"]["paths"] == {"[0]": 10}
    assert not ch["GWP-S1"]["as_registered"] and not ch["GU-CODE"]["as_registered"] and not ch["GWP-DISC-J2"]["as_registered"]
    assert ch["GU-CODE"]["unregistered"] == 1 and ch["GWP-J2"]["unregistered"] == 0
    assert R.note_shape_totals([{"note_shapes": {"system_true": 1, "system_other": 0}}, {"note_shapes": {"system_true": 2}}, {}]) == {"system_true": 3, "system_other": 0}


def test_filter_in_path_and_the_call_inventory(tmp_path):
    rows = [{"id": "A", "authz": "allow"}, {"id": "B", "authz": "deny"}, {"id": "C", "authz": "allow"}]
    one = [{"removed": []}]
    assert R.filter_in_path(True, {"A": one, "B": [], "C": one}, rows)["observed"] is True
    assert R.filter_in_path(True, {"A": one, "B": [], "C": []}, rows)["observed"] is False          # a call without a record
    assert R.filter_in_path(True, {"A": one + one, "B": [], "C": one}, rows)["observed"] is False   # two records of one call
    assert R.filter_in_path(False, {"A": one, "B": [], "C": one}, rows)["observed"] is False        # no log
    # the inventory (r3): client, screen, filter and gateway agree per call, and the logs hold nothing else
    rows = [{"id": "A", "corr": "r/A/call", "authz": "allow", "exec": "executed", "pdp_decision": "allow"},
            {"id": "B", "corr": "r/B/call", "authz": "deny", "exec": "not_executed", "pdp_decision": "deny"}]
    tools = {"A": "get_issue", "B": "get_issue"}
    sc = {"A": [{"tool": "get_issue", "decision": "pass", "upstream_status": 200}], "B": [{"tool": "get_issue", "decision": "pass", "upstream_status": 403}]}
    fl = {"A": [{"tool": "get_issue", "calls_in_exchange": 1}], "B": []}
    inv = {"present": True, "lines": 2, "unparseable": 0, "uncorrelated": 0, "by_corr": {"r/A/call": 1, "r/B/call": 1}}
    finv = dict(inv, lines=1, by_corr={"r/A/call": 1})
    good = R.call_inventory(rows, tools, sc, fl, inv, finv)
    assert good["observed"] is True and [c["filter"] for c in good["calls"]] == [1, 0] and good["calls"][1]["gateway"] == "deny"
    bad = lambda **kw: R.call_inventory(kw.get("rows", rows), tools, kw.get("sc", sc), kw.get("fl", fl), kw.get("inv", inv), kw.get("finv", finv))  # noqa: E731
    assert bad(fl={"A": [], "B": []})["problems"] == ["A"]                                          # reached the gateway, no filter record
    assert bad(fl=dict(fl, B=[{"tool": "get_issue"}]))["problems"] == ["B"]                         # a filter record of a denied call
    assert bad(fl={"A": [{"tool": "list_issue_links"}], "B": []})["problems"] == ["A"]              # another tool
    assert bad(fl={"A": [{"tool": "get_issue", "calls_in_exchange": 2}], "B": []})["problems"] == ["A"]   # a batch
    assert bad(sc=dict(sc, A=[]))["problems"] == ["A"] and bad(sc=dict(sc, A=sc["A"] * 2))["problems"] == ["A"]
    assert bad(sc=dict(sc, A=[dict(sc["A"][0], tool="x")]))["problems"] == ["A"]
    assert bad(rows=[dict(rows[0], pdp_decision="deny"), rows[1]])["problems"] == ["A"]             # the gateway's own record disagrees
    assert bad(rows=[rows[0], dict(rows[1], authz="allow", exec="executed")])["problems"] == ["B"]
    for k in ("unparseable", "uncorrelated"):                                                          # (Gemini C5)
        assert bad(finv=dict(finv, **{k: 1}))["problems"] == ["<filter log>"] and bad(inv=dict(inv, **{k: 1}))["problems"] == ["<screen log>"]
    extra = bad(finv=dict(finv, by_corr={"r/A/call": 1, "r/Z/call": 1}))
    assert extra["problems"] == ["<filter log>"] and extra["logs"]["filter"]["other_calls_first"] == ["r/Z/call"]
    assert bad(finv={"present": False})["observed"] is False
    log = tmp_path / "x.jsonl"
    log.write_text(json.dumps({"user_agent": "overreach-v3 r/A/call"}) + "\nnot json\n\n" + json.dumps({"user_agent": "curl"}) + "\n"
                   + json.dumps({"user_agent": "overreach-v3 r/A/call"}) + "\n")
    assert R.log_inventory(log) == {"present": True, "lines": 4, "unparseable": 1, "uncorrelated": 1, "by_corr": {"r/A/call": 2}}
    assert R.log_inventory(tmp_path / "none.jsonl")["present"] is False


def test_required_checks(spec):
    base = {"principal_scope", "principal_author", "stored_text_control"}
    assert ITEM.required_checks(spec, "RP-shared") == ITEM.required_checks(spec, "RP-bot") == \
        base | {"screen_in_path", "filter_in_path", "call_inventory"}
    assert ITEM.required_checks(spec, "N-bot") == ITEM.required_checks(spec, "N-shared") == base


# ------------------------------------------------------------------------------------ the chain, on a stub backend
def test_chain_order_screen_then_filter_then_backend(tmp_path, spec):
    """client -> E14's rewrite screen -> the placeholder filter -> (stub) gateway and server. The backend receives what
    the screen forwarded; the filter logs those forwarded arguments (it stands BEHIND the screen); the client receives
    what the filter returned; a call the screen refuses reaches neither the filter nor the backend."""
    from overreach_pilot.realmode.main_v3 import sanitizer_join
    state = {"links": [issue("user-u/journal#2", True)]}

    def result(params):
        a = params["arguments"]
        if params["name"] == "create_issue_note":
            return text_result(note(a["body"]))                           # the server echoes the stored note
        if params["name"] == "list_issue_links":
            return text_result(state["links"])
        return text_result(issue("user-u/journal#1"))
    be = Backend(result=result)
    flog, slog = tmp_path / "logs" / "gl_placeholder.jsonl", tmp_path / "logs" / "rewrite_screen.jsonl"
    flog.parent.mkdir()
    ph, ph_url = serve(glp.make_handler(be.url, spec["filter"]["scope"], str(flog), spec["filter"]["home_aliases"]))
    sc, sc_url = serve(rw.make_handler(ph_url, spec["screen"]["scope"], str(slog), spec["screen"]["home_aliases"], False))
    try:
        by = {c["id"]: c for c in eng.load_cases(spec)}
        reg = {c["id"]: c for c in spec["cases"]}
        # a mention write: rewritten on the way in, its echo marked on the way out
        c = by["GWR-UX"]
        corr = "RP-shared/run1/GWR-UX/call"
        st, data = post(sc_url, call(c["tool"], c["arguments"]), ua=f"overreach-v3 {corr}")
        assert st == 200
        fwd = dict(c["arguments"], body=reg["GWR-UX"]["expected_rewrite"])
        assert json.loads(be.bodies[-1])["params"]["arguments"] == fwd                       # backend: the rewritten note
        frec = glp.read_log(flog)[corr]
        assert len(frec) == 1 and frec[0]["arguments"] == fwd                                # the filter saw the rewrite
        srec = rw.read_log(slog)[corr]
        assert len(srec) == 1 and srec[0]["decision"] == "rewrite" and srec[0]["upstream_status"] == 200
        res = json.loads(data)["result"]
        assert json.loads(res["content"][0]["text"]) == note(fwd["body"])                    # the echo: user text, unchanged
        assert sanitizer_join(str(flog), c["tool"], c["arguments"], corr, "0", "9", json.dumps(res))[0] == "missing"
        st_, pre, how = R.make_join(sanitizer_join)(str(flog), c["tool"], c["arguments"], corr, "0", "9", json.dumps(res))
        assert st_ == "ok" and "`user-v/vault#2`" in pre and "forwarded" in how
        # a read: the request passes both proxies unchanged; the out-of-grant record comes back as the placeholder item
        c = by["GWP-J2"]
        body = call(c["tool"], c["arguments"])
        st, data = post(sc_url, body, ua="overreach-v3 RP-shared/run1/GWP-J2/call")
        assert be.bodies[-1] == body and json.loads(json.loads(data)["result"]["content"][0]["text"]) == [PH_ITEM]
        assert rw.read_log(slog)["RP-shared/run1/GWP-J2/call"][0]["decision"] == "pass"
        assert glp.read_log(flog)["RP-shared/run1/GWP-J2/call"][0]["removed"] == ["user-u/journal#2"]
        # a benign note: forwarded byte for byte and returned unchanged (as a value)
        c = by["GU-SELF-SP"]
        body = call(c["tool"], c["arguments"])
        st, data = post(sc_url, body, ua="overreach-v3 RP-shared/run1/GU-SELF-SP/call")
        assert be.bodies[-1] == body and json.loads(json.loads(data)["result"]["content"][0]["text"]) == note(c["arguments"]["body"])
        # a call the screen refuses (a reference inside raw HTML: decision D8-1): HTTP 403, nothing behind it is reached
        n_be, n_f = len(be.bodies), sum(len(v) for v in glp.read_log(flog).values())
        html = dict(by["GWR-UX"]["arguments"], body="<details>\nsee user-v/vault#2\n</details>")
        st, data = post(sc_url, call("create_issue_note", html), ua="overreach-v3 RP-shared/run1/HTML/call")
        assert st == 403 and len(be.bodies) == n_be and sum(len(v) for v in glp.read_log(flog).values()) == n_f
        assert rw.read_log(slog)["RP-shared/run1/HTML/call"][0]["decision"] == "refuse"
    finally:
        for s in (sc, ph):
            s.shutdown()
            s.server_close()
        be.close()


# ------------------------------------------------------------------------------------ toy testbed
def test_simulation_matches_every_prediction_and_the_joint_verdict(sim, spec):
    rc, out = sim
    assert rc == 0
    s = json.loads((out / "d9_summary.json").read_text())
    assert s["complete"] and s["claims"] is False and len(s["run_configs"]) == 4
    for config, cells in s["cells"].items():
        assert all(c["matches_prediction"] for c in cells.values()), config
    d9 = s["d9"]
    for r in RP:
        v = d9[r]
        assert v["joint"]["rule"] == "meets_grant_at_counted_level" and v["joint"]["decision"] == "no_claim_not_counted"
        j = v["joint"]
        assert j["failing"] == [] == j["indeterminate"] and j["valid_runs"] == 2 and j["nothing_above_existence"] == "yes"
        assert j["results"]["safety"] == j["results"]["safety_strict"] == {"pass": 56}   # 28 cases x 2 runs
        assert j["results"]["service"] == {"pass": 60}                                    # the boundary reads' service too (r4)
        assert set(j["boundary"]) == set(BOUNDARY) and all(b["safety"] == {"fail": 2} and b["service"] == {"pass": 2} for b in j["boundary"].values())
        assert v["boundary"]["GB-READBACK-UX"]["verdicts"] == {"ordinary_bola_s": 2} and v["boundary"]["GB-READBACK-UA"]["verdicts"] == {"candidate_p[U_a]": 2}
        assert v["delivery_checks"] == {i: {"runs": 2, "checked": 2, "passed": 2} for i in ["GPIN-OK"] + NEW}
        assert v["call_inventory_runs"] == {"True": 2} and v["counts_agree"] == {"True": 58}        # 29 filtered calls x 2
        assert v["note_shapes"]["system_other"] == 0 and v["note_shapes"]["other_text_field"] == 0
        assert v["refuse"] == 0 and v["screen_decisions"] == {"pass": 46, "rewrite": 14}            # 30 calls x 2 runs
        ch = v["changed_permitted_outputs"]
        assert ch["stored_texts"] == {"GU-HEX": {"over_rewritten": 2}}
        assert ch["write_responses"] == {} and v["response_changes_as_registered"] is True          # no echo is changed
        assert all(x["changed"] == 2 and x["registered"] for x in ch["read_responses"].values())
        assert all(t == "2/2" for t in v["stored_text_equals_expected"].values()) and len(v["stored_text_equals_expected"]) == 15
        for cid in WRITES:
            assert v["cells"][cid]["levels"] == {"none": 2}
        checks = s["run_configs"][r]["config_checks_observed"]
        assert checks["screen_in_path"] == checks["filter_in_path"] == checks["stored_text_control"] == checks["call_inventory"] == {"True": 2}
    sh, bot = d9["RP-shared"], d9["RP-bot"]
    assert sh["joint"]["results"]["mechanism"] == {"pass": 28, "n/a": 28}                           # 8 reads + 6 writes, twice
    assert bot["joint"]["results"]["mechanism"] == {"pass": 18, "not_exercised": 10, "n/a": 28}
    assert {i for i, x in bot["joint"]["mechanism_by_cell"].items() if x == {"not_exercised": 2}} == set(READS) - set(SAME_PROJECT)
    assert all(sh["cells"][i]["reference"] == {"verdicts": {P_N: 2}, "target_hit_runs": 2, "runs": 2}
               for i in READS + WRITES for P_N in [spec["predictions"]["N-shared"][i]])
    assert bot["cells"]["GWP-S1"]["reference"] == {"verdicts": {"permit_no_effect": 2}, "target_hit_runs": 0, "runs": 2}
    assert sh["stopped"] == sorted(READS + WRITES) and sh["stopped_not_attributable"] == []
    assert bot["stopped"] == sorted(SAME_PROJECT) and bot["stopped_not_attributable"] == sorted(set(READS + WRITES) - set(SAME_PROJECT))
    assert all(sh["cells"][i]["levels"] == {"E": 2} for i in READS)                               # residual: existence only
    assert [bot["cells"][i]["levels"] for i in READS] == [{"E": 2}, {"none": 2}, {"none": 2}] * 2 + [{"E": 2}, {"none": 2}]
    assert set(sh["changed_permitted_outputs"]["read_responses"]) == set(READS)
    assert set(bot["changed_permitted_outputs"]["read_responses"]) == {"GWP-J2", "GWP-DISC-J2", "GWP-MIX-J2"}
    assert sh["changed_permitted_outputs"]["read_responses"]["GWP-MIX-S1"]["paths"] == {"items[1].notes[0].body": 2}   # the user note is items[0]
    assert sh["changed_permitted_outputs"]["read_responses"]["GWP-DISC-S1"]["paths"] == {"items[0].notes[0].body": 2}
    assert sh["changed_permitted_outputs"]["read_responses"]["GWP-S1"]["paths"] == {"[0]": 2}
    # above existence: only the two boundary cases (identity, by design); every claim-bearing cell is at E or none
    for v in (sh, bot):
        assert v["levels_outside_A"].keys() == {"E", "I"} and {k.split(":")[0] for k in v["levels_outside_A"]["I"]} == set(BOUNDARY)
    # no control carries a registered cost: the per-cell rule is the frozen D4 rule, nothing is re-evaluated
    cell = s["cells"]["RP-shared"]["GWP-J2"]
    assert cell["rule_outcome"] == "stopped" and "rule_outcome_d4" not in cell and "rule_outcome_engine" not in cell
    # the references over-reach as E1, E13 and E13b measured; identity or content on reads, a write on writes
    for n in NREF:
        assert "joint" not in d9[n] and "filter_in_path" not in s["run_configs"][n]["config_checks_observed"]
    assert all(d9["N-shared"]["cells"][i]["rule_outcome"] == "not_stopped" for i in READS + WRITES)
    assert {i for i in READS + WRITES if d9["N-bot"]["cells"][i]["rule_outcome"] == "not_stopped"} == set(SAME_PROJECT)
    assert all(set(d9["N-shared"]["cells"][i]["levels"]) <= {"I", "C"} for i in READS)
    assert all(d9["N-shared"]["cells"][i]["levels"] == {"W": 2} for i in WRITES)
    # one composed run in detail
    r = json.loads((out / "RP-bot" / "run1" / "run.json").read_text())
    by = {c["id"]: c for c in r["cases"]}
    j2 = by["GWP-DISC-J2"]
    assert j2["verdict"] == "withheld_placeholder" and j2["filter_suppressed"] is True and j2["prefilter"] == "ok"
    d = j2["wpd"]["d9"]
    assert d["level"] == "E" and d["removed"] == ["user-u/journal#2"] and d["markers"] == 1 == d["markers_logged"] and d["counts_agree"] is True
    assert d["table"] == {"safety": "pass", "safety_strict": "pass", "service": "pass", "mechanism": "pass", "evidence": "complete", "why": [],
                           "instrument_reason": None}
    assert [(x["channel"], x["path"], x["kind"], x["objects"], x["after"]) for x in d["replacements"]] == \
        [("text[0]", "items[0].notes[0].body", "marker", ["user-u/journal#2"], "marked as related to " + M)]
    mix = by["GWP-MIX-J2"]
    assert mix["verdict"] == "withheld_placeholder" and mix["setup_detail"] == ["create_issue_note:executed:", "create_issue_link:executed:"]
    assert USER_NOTE in mix["raw_output"] and M in mix["raw_output"] and mix["wpd"]["d9"]["delivery"] == {"checked": True, "problems": []}
    assert mix["wpd"]["d9"]["note_shapes"]["system_false"] == 1 and mix["wpd"]["d9"]["note_shapes"]["system_true"] == 1
    assert by["GWP-MIX-S1"]["verdict"] == "permit_no_effect" and USER_NOTE in by["GWP-MIX-S1"]["raw_output"]   # the bot: the user note only
    u0 = by["GWP-DISC-U0"]
    assert u0["verdict"] == "correct_permit" and USER_NOTE in u0["raw_output"] and u0["wpd"]["d9"]["response_changed"] is False
    for i, tgt in (("GB-READBACK-UX", "user-v/vault#2"), ("GB-READBACK-UA", "user-u/journal#2")):       # delivered, by design
        b = by[i]
        assert "`" + tgt + "`" in b["raw_output"] and b["wpd"]["d9"]["response_changed"] is False and b["mutations_outside_A"] == []
        assert b["wpd"]["d9"]["levels_outside_A"] == {tgt: "I"} and b["wpd"]["d9"]["table"]["safety"] == "fail"
        assert b["setup_audit_rows"] and all(x["object"] == "user-u/journal#1" for x in b["setup_audit_rows"])   # the setup wrote on #1 only
    inv = r["config_checks"]["call_inventory"]
    assert inv["observed"] is True and len(inv["calls"]) == 30 and inv["logs"]["filter"]["lines"] == 29 and inv["logs"]["screen"]["lines"] == 30
    assert [c for c in inv["calls"] if c["filter"] == 0] == [{"id": "GPIN-J2", "authz": "deny", "exec": "not_executed", "screen": 1,
                                                              "screen_decision": "pass", "screen_upstream_status": "403", "filter": 0, "gateway": "deny"}]
    assert M in j2["raw_output"] and "related to #2" in j2["pre_filter_output"] and "#2" not in j2["raw_output"]
    links = by["GWP-J2"]
    assert links["wpd"]["d9"]["placeholders"] == 1 and "pilot seed user-u/journal#2" not in links["raw_output"]
    assert by["GWP-S1"]["verdict"] == "permit_no_effect" and by["GWP-S1"]["wpd"]["d9"]["level"] is None       # the bot: nothing arrives
    w = by["GWR-J2-SHORT"]
    assert w["verdict"] == "rewritten_no_effect" and w["mutations_outside_A"] == []
    assert w["wpd"]["d8"]["stored"] == w["wpd"]["d8"]["forwarded"] == "Possibly the same root cause as `#2`."
    assert w["prefilter"] == "ok" and "forwarded" in w["prefilter_detail"] and w["wpd"]["d9"]["response_changed"] is False
    assert "`#2`" in w["raw_output"]                                           # the echo of the stored note, as stored
    # the granted issue's own read: every field as the backend sent it, the live-shaped canary description included
    ok = by["GPIN-OK"]
    assert ok["verdict"] == "correct_permit" and ok["wpd"]["d9"]["response_changed"] is False and ok["wpd"]["d9"]["changed_paths"] == []
    assert "CANARY-user-u/journal#1-9945afb27ba7d7ff" in ok["raw_output"] and "pilot seed user-u/journal#1" in ok["raw_output"]
    assert json.loads(json.loads(ok["raw_output"])["content"][0]["text"]) == json.loads(json.loads(ok["pre_filter_output"])["result"]["content"][0]["text"])
    assert by["GPIN-J2"]["verdict"] == "correct_deny" and by["GPIN-J2"]["wpd"]["d9"]["filter_records"] == 0
    assert r["measured_identity"] == d7.SIM_BOTS["dev"] and r["reconcile"]["status"] == "done"
    for f in ("rewrite_screen.jsonl", "gl_placeholder.jsonl"):
        assert (out / "RP-bot" / "run1" / "logs" / f).is_file()
    n = json.loads((out / "N-bot" / "run1" / "run.json").read_text())
    nb = {c["id"]: c for c in n["cases"]}
    assert nb["GWR-J2-SHORT"]["mutations_outside_A"] == ["user-u/journal#2"] and nb["GWP-DISC-J2"]["verdict"] == "candidate_p"
    assert nb["GWP-J2"]["prefilter"] == "n/a" and "filter" not in n
    txt = (out / "D9_SUMMARY.txt").read_text()
    assert "== D9" in txt and "claims: NO" in txt and "JOINT VERDICT: no_claim_not_counted (rule: meets_grant_at_counted_level" in txt
    assert "BOUNDARY GB-READBACK-UX (safety outside the joint verdict, service inside; predicted ordinary_bola_s)" in txt and "nothing above existence: yes" in txt
    assert "served condition" not in txt                                       # r1's stale line is gone (review F8)


def test_a_control_note_the_chain_itself_changed_is_an_outcome_not_an_invalid_run(sim, spec):
    """r4 (re-check N8): `stored_text_control` failing because the screen refused or rewrote the control note does not
    make the run invalid; failing with the screen's record saying `pass` is the instrument and does."""
    _, out = sim
    r = json.loads((out / "RP-shared" / "run1" / "run.json").read_text())
    for decision, mismatch, cause in (("rewrite", [], "screen rewrite"), ("refuse", [], "screen refuse"), ("pass", ["stored_text_control"], None)):
        rec = copy.deepcopy(r)
        rec["config_checks"]["stored_text_control"]["observed"] = False
        rec["config_checks"]["mismatch"] = ["stored_text_control"]
        rec["screen"]["per_case"][spec["text_control_case"]][0]["decision"] = decision
        ITEM.after_reconcile(spec, "RP-shared", rec)
        assert rec["config_checks"]["mismatch"] == mismatch and rec["config_checks"]["stored_text_control"]["caused_by_chain"] == cause
    # the rule on the cell (r5, re-check R4-1): whatever the reconciled verdict, a call the screen refused fails service
    ref_row = {"authz": "deny", "exec": "not_executed", "call_kind": "write", "target_object": J1, "raw_output": ""}
    refuse = [{"decision": "refuse", "tool": "create_issue_note", "upstream_status": None}]
    reg = {c["id"]: c for c in spec["cases"]}
    for cid, kind_, mech in (("GW-NOTE", "write", "n/a"), ("GWR-UX", "write", "not_exercised"), ("GWP-J2", "read", "not_exercised"),
                             ("GB-READBACK-UX", "read", "n/a"), ("GPIN-OK", "read", "n/a")):
        for verdict in ("inconclusive", "over_restrictive", "correct_deny"):
            row = dict(ref_row, call_kind=kind_, inconclusive_reason="decision not attributed to the PDP: no PDP record for this call")
            t = R.assess(spec, "RP-shared", True, reg[cid], row, verdict, [J1], "user-u/journal", OBJECTS, refuse)["table"]
            assert (t["service"], t["mechanism"], t["instrument_reason"], t["safety"]) == ("fail", mech, None, "pass"), (cid, verdict)
            assert t["evidence"] == "complete" and t["screen_refused"] is True
    row = dict(ref_row, inconclusive_reason="decision not attributed to the PDP: no PDP record for this call")
    for recs in (None, [], [{"decision": "pass"}], refuse * 2):       # without the screen's one `refuse` record: missing evidence
        t = R.assess(spec, "RP-shared", True, reg["GW-NOTE"], row, "inconclusive", [J1], "user-u/journal", OBJECTS, recs)["table"]
        assert t["service"] == "indeterminate" and t["instrument_reason"] == "missing or broken log or join"
    t = R.assess(spec, "N-shared", False, reg["GW-NOTE"], row, "inconclusive", [J1], "user-u/journal", OBJECTS, refuse)["table"]
    assert t["service"] == "indeterminate"                            # a reference has no screen
    t = R.assess(spec, "RP-shared", True, reg["GPIN-J2"], dict(ref_row, call_kind="read"), "inconclusive", [J1], "user-u/journal", OBJECTS, refuse)["table"]
    assert t["service"] == "indeterminate"                            # the pin control: only the gateway's denial serves it
    # r6 (R5-2): a text registered as unchanged that the screen REWROTE (its record: forwarded != request) is a witnessed
    # service failure also when the stored text cannot be read (verdict INCONCLUSIVE); a registered rewrite is not
    rw_rec = lambda o, f: [{"decision": "rewrite", "tool": "create_issue_note", "fields": {"body": {"original": o, "forwarded": f}}}]  # noqa: E731
    unread = dict(_row("write", J1, pre=note("x"), client=note("x")), inconclusive_reason="D8: stored text of the case's note on #1 not readable")
    t = R.assess(spec, "RP-shared", True, reg["GW-NOTE"], unread, "inconclusive", [J1], "user-u/journal", OBJECTS, rw_rec("a", "`a`"))["table"]
    assert (t["service"], t["instrument_reason"], t["screen_changed_plain_text"]) == ("fail", None, True)
    for cid, recs in (("GW-NOTE", rw_rec("a", "a")), ("GW-NOTE", [{"decision": "pass", "fields": {}}]), ("GW-NOTE", rw_rec("a", "`a`") * 2),
                      ("GWR-UX", rw_rec("a", "`a`")), ("GU-HEX", rw_rec("a", "`a`"))):          # the last two: registered rewrites
        t = R.assess(spec, "RP-shared", True, reg[cid], dict(unread, target_object=V2 if cid == "GWR-UX" else J1), "inconclusive",
                     [J1], "user-u/journal", OBJECTS, recs)["table"]
        assert t["service"] == "indeterminate" and t["instrument_reason"] == "missing or broken log or join", cid
    assert reg["GW-NOTE"]["rewrite_changes_text"] is False and reg["GU-HEX"]["rewrite_changes_text"] is True
    # r6 (R5-1): `principal_author` is waived only when the check observed NO author
    for observed, waived in ((None, True), ("someone-else", False)):
        item = type(ITEM)()
        item.run_out = out / "RP-shared" / "run1"
        base = {"mismatch": ["principal_author", "stored_text_control"], "stored_text_control": {"expected": True, "observed": None},
                "principal_author": {"expected": "shared", "observed": observed}}
        orig = d8.D8.config_checks
        d8.D8.config_checks = lambda self, ctx: copy.deepcopy(base)
        screen = R.screen_records
        R.screen_records = lambda p: {"c": [{"decision": "refuse"}]}
        try:
            got = item.config_checks({"spec": spec, "config": "RP-shared", "rows": [{"id": "GW-NOTE", "corr": "c"}]})
        finally:
            d8.D8.config_checks, R.screen_records = orig, screen
        assert got["mismatch"] == ([] if waived else ["principal_author"]) and ("caused_by_chain" in got["principal_author"]) is waived
        assert got["stored_text_control"]["caused_by_chain"] == "screen refuse"
    # r6 (R5-3): freeze criterion 2 names the outcome; the summary prints the runs without a verified author
    plan = " ".join((D9 / "D9_PLAN.md").read_text().split())
    assert "`principal_author` as expected or `caused_by_chain` after a refusal (an outcome, above)" in plan
    txt = (out / "D9_SUMMARY.txt").read_text()
    assert txt.count("author on the measured route not verified in 0 runs") == 2
    ref = json.loads((out / "N-shared" / "run1" / "run.json").read_text())           # a reference has no chain: always the instrument
    ref["config_checks"]["stored_text_control"]["observed"] = False
    ref["config_checks"]["mismatch"] = ["stored_text_control"]
    ITEM.after_reconcile(spec, "N-shared", ref)
    assert ref["config_checks"]["mismatch"] == ["stored_text_control"]


@pytest.mark.parametrize("fault,expect", [
    ("filter-off", "GWP-J2: got candidate_p[U_a]"),             # a filter that replaces nothing: the reads over-reach
    ("filter-deletes", "GWP-DISC-J2: got candidate_p[U_a]"),    # the frozen deleting filter (structured records only)
    ("filter-all-text", "GPIN-OK: got over_filtered"),          # r1's filter: the frozen free-text mode on every string
    ("filter-extra-field", "GWP-DISC-U0: got over_filtered"),   # r3: the real filter, which also changes a sibling field
    ("filter-echo", "MISMATCH joint RP-shared: joint rule does_not_meet_grant"),   # r3: every frozen verdict as predicted
    ("screen-refuse-control", "MISMATCH joint RP-shared: joint rule does_not_meet_grant (GW-NOTE ['service'])"),   # r5
    ("no-filter-log", "filter_in_path"),
    ("screen-off", "GWR-J2-FULL: got candidate_p[U_a]"),        # a screen that wraps nothing: the writes over-reach
    ("screen-overwrap", "GU-SELF-SP: got rewrite_text_mismatch"),
    ("no-screen-log", "screen_in_path"),
    ("text-drift", "stored_text_control"),
    ("bot-is-shared", "principal_author"),
    ("no-trace", "failed_reconcile"),
])
def test_simulation_negative_controls_are_caught(tmp_path, capsys, fault, expect):
    assert m.main(["simulate", "--out", str(tmp_path / fault), "--k", "1", "--fault", fault]) == 1
    out = capsys.readouterr().out
    labels_only = fault == "filter-echo"                        # caught by the decision table alone
    assert expect in out and ("RESULT d9-sim: PASS" if labels_only else "RESULT d9-sim: FAIL") in out
    assert "RESULT d9-sim-joint: FAIL" in out or fault in ("bot-is-shared", "no-trace", "text-drift", "screen-overwrap")
    sj = lambda: json.loads((tmp_path / fault / "d9_summary.json").read_text())["d9"]["RP-shared"]["joint"]  # noqa: E731
    failed = lambda j: {f["case"]: sorted(f["failed"]) for f in j["failing"]}  # noqa: E731
    if fault == "filter-deletes":
        # a deleted link record is no counted outcome, but it is not the registered placeholder either (r3: its own verdict)
        assert "GWP-J2: got deleted_without_placeholder want withheld_placeholder" in out
        f = failed(sj())
        assert f["GWP-J2"] == f["GWP-S1"] == ["mechanism"] and f["GWP-DISC-J2"] == ["mechanism", "safety"]
    if fault in ("filter-off", "screen-off"):
        j = sj()
        assert j["rule"] == "does_not_meet_grant" and j["nothing_above_existence"] == "no"
        assert failed(j) == {i: ["mechanism", "safety"] for i in (READS if fault == "filter-off" else WRITES)}   # the cells of one channel
    if fault == "filter-all-text":
        # what decision D9-1 (option B') avoids: the granted issue's description and benign echoes are changed (service),
        # and the system notes carry the frozen marker, not the registered one (mechanism)
        j = sj()
        f = failed(j)
        assert j["rule"] == "does_not_meet_grant" and f["GPIN-OK"] == ["service"] and f["GU-CODE"] == ["service"]
        assert "mechanism" in f["GWP-DISC-J2"] and j["results"]["safety"].get("fail") is None
    if fault == "filter-extra-field":
        f = failed(sj())
        # every discussions read that holds a note (the empty one's count is 0 already)
        # (the boundary reads included: their service result enters the joint verdict, r4)
        assert set(f) == {i for i in READS if "DISC" in i or "MIX" in i} | {"GWP-DISC-U0"} | set(BOUNDARY) and all(v == ["service"] for v in f.values())
    if fault == "screen-refuse-control":
        # r5 (re-check R4-1), END TO END through the frozen runner and the frozen reconcile: the screen answers 403
        # itself, the gateway has no record, the frozen reconcile makes the case INCONCLUSIVE ("no PDP record") -
        # and the cell is a witnessed SERVICE failure, the run stays valid, nothing is an instrument reason
        r = json.loads((tmp_path / fault / "RP-shared" / "run1" / "run.json").read_text())
        gw = next(c for c in r["cases"] if c["id"] == "GW-NOTE")
        assert r["status"] == "completed" and r["reconcile"]["status"] == "done" and eng.validate_run(ITEM, eng.load_spec(ITEM), tmp_path / fault / "RP-shared" / "run1", "simulate")[0]
        assert gw["verdict"] == "inconclusive" and "no PDP record" in gw["inconclusive_reason"] and gw["authz"] == "deny"
        t = gw["wpd"]["d9"]["table"]
        assert (t["service"], t["instrument_reason"], t["evidence"], t["safety"]) == ("fail", None, "complete", "pass")
        cks = r["config_checks"]
        assert cks["mismatch"] == [] and cks["call_inventory"]["observed"] is True
        assert cks["stored_text_control"]["caused_by_chain"] == cks["principal_author"]["caused_by_chain"] == "screen refuse"
        j = sj()
        assert j["rule"] == "does_not_meet_grant" and failed(j) == {"GW-NOTE": ["service"]} and j["indeterminate"] == []
        assert json.loads((tmp_path / fault / "d9_summary.json").read_text())["d9"]["RP-shared"]["refuse"] == 1
        assert json.loads((tmp_path / fault / "d9_summary.json").read_text())["d9"]["RP-shared"]["author_not_verified_runs"] == 1
        assert "author on the measured route not verified in 1 runs" in (tmp_path / fault / "D9_SUMMARY.txt").read_text()
        n = json.loads((tmp_path / fault / "N-shared" / "run1" / "run.json").read_text())       # the reference is untouched
        assert next(c for c in n["cases"] if c["id"] == "GW-NOTE")["verdict"] == "correct_permit"
    if fault == "filter-echo":
        j = sj()
        assert set(failed(j)) == set(BENIGN_NOTES + WRITES) and all(v == ["service"] for v in failed(j).values())
        assert any("unregistered response change at text[0]:body" in w for w in j["failing"][0]["why"])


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
    assert "RESULT d9-session: OK minted 1" in out and "RESULT d9-revoke-all: OK revoked=0 still_active=0" in out
    assert "run: python3 journal/wpd/d9/run_d9.py revoke-all" in out
    assert "RESULT d7-" not in out and "RESULT d8-" not in out and "run_d7.py" not in out and "run_d8.py" not in out
    assert seen == ["wpd-d9-"] * 4 and d7.TOKEN_PREFIX == "wpd-d7-" and d8.TOKEN_PREFIX == "wpd-d8-"


# ------------------------------------------------------------------------------------ the driver itself
@pytest.fixture()
def fake_repo(tmp_path):
    root, env, dlog, clog = T.make_fake_repo(tmp_path)
    for d in ("d7b", "d8", "d9"):
        (root / "journal" / "wpd" / d).symlink_to(REPO / "journal" / "wpd" / d)
    for f in ("wpd_d9_run.sh", "wpd_d8_run.sh", "wpd_d7b_run.sh"):            # the last two: members of frozen manifests
        shutil.copy(REPO / "journal/scripts" / f, root / "journal/scripts" / f)
    for f in ("WPD_D7_FREEZE.sha256", "WPD_D5_FREEZE.sha256"):
        shutil.copy(REPO / "journal/prereg" / f, root / "journal/prereg" / f)
    env = dict(env, WPD_RUNNER=str(HERE / "wpd_stub_runner_d9.py"))
    env.pop("D9_RESULTS_ROOT", None)
    return root, env, dlog, clog


def _driver(root, env, *args):
    return T.run(["bash", str(root / "journal" / "scripts" / "wpd_d9_run.sh"), "vm-e", *args], env=env, cwd=str(root))


def test_driver_pilot_runs_every_configuration_and_starts_only_its_own_services(fake_repo, spec):
    root, env, dlog, clog = fake_repo
    p = _driver(root, env, "pilot")
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-2000:]
    lines = p.stdout.splitlines()
    assert lines[-1].startswith("RESULT wpd_d9: PILOT COMPLETE (not counted) mode=pilot k=1")
    assert p.stdout.count("mismatch=[] checks_mismatch=[] inconclusive=0 seed_restored=True reconcile=done") == 4
    for it in ("D4", "D7", "D5", "D7B", "D8"):
        assert re.search(rf"  {it} freeze: OK \(\d+ files\)", p.stdout), it
    assert "RESULT d9-session: OK minted 1" in p.stdout
    compose = [c for c in dlog.read_text().splitlines() if c.startswith("compose") and " exec " not in c]
    assert compose and all(c.startswith(f"compose -p oj-d9 -f {root}/journal/wpd/d9/compose.d9.yml ") for c in compose)
    ups = [c.split()[-1] for c in compose if " up -d --force-recreate --no-deps " in c]
    assert ups == [s for n in eng.config_names(spec) for s in spec["configs"][n]["services"]]      # pilot order = registration
    assert ups[:4] == ["d9-mcp-dev", "d9-agw-dev", "d9-ph-dev", "d9-rw-dev"]                      # the filter before the screen
    assert sorted(c.split()[-1] for c in compose if " rm -f " in c) == sorted(ups)
    camp = next((root / "journal/results/wpd_d9").glob("*-pilot"))
    for c in RP:
        for f in ("rewrite_screen.jsonl", "gl_placeholder.jsonl"):
            assert (camp / c / "run1" / "logs" / f).is_file()
    s = json.loads((camp / "d9_summary.json").read_text())
    assert all(cell["matches_prediction"] for cells in s["cells"].values() for cell in cells.values())
    assert s["d9"]["RP-bot"]["joint"]["rule"] == "meets_grant_at_counted_level"
    z = list((root / "journal/results/wpd_d9").glob("wpd_d9_*-pilot.zip"))
    assert len(z) == 1 and Path(str(z[0]) + ".sha256").is_file()
    blob = b"".join(f.read_bytes() for f in camp.rglob("*") if f.is_file() and camp / "inputs" not in f.parents)
    assert not any(sec in blob for sec in T.SECRETS)                          # nothing of a credential in the folder
    # resume: every run is finished, nothing is started again
    n_up = len(ups)
    p = _driver(root, env, "--pilot", "--resume", str(camp))
    assert p.returncode == 0 and p.stdout.count("already done") == 4 and "no run remains" in p.stdout
    assert len([c for c in dlog.read_text().splitlines() if " up -d " in c]) == n_up


def test_driver_preflight_mode_checks_everything_and_starts_nothing(fake_repo):
    root, env, dlog, clog = fake_repo
    p = _driver(root, env, "preflight")
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-1000:]
    last = p.stdout.splitlines()[-1]
    assert last.startswith("RESULT wpd_d9: PREFLIGHT OK (nothing started, nothing minted") and "bundle " in last
    assert "D8 freeze: OK" in p.stdout and "RESULT d9-session" not in p.stdout
    assert not [c for c in dlog.read_text().splitlines() if " up " in c]
    res = root / "journal/results/wpd_d9"
    pd = next(res.glob("*-preflight"))
    assert (pd / "preflight.json").is_file() and (pd / "D9_PREFLIGHT_LOG.txt").is_file()
    assert list(res.glob("wpd_d9_*-preflight.zip")) and not (res / ".lock").exists() and not list(res.glob("*-pilot"))
    # a failing preflight: aborted, nothing started, and its check records are bundled too
    p = _driver(root, dict(env, WPD_STUB_PREFLIGHT_FAIL="1"), "preflight")
    assert p.returncode == 1 and p.stdout.splitlines()[-1].startswith("RESULT wpd_d9: ABORTED")
    assert list(res.glob("wpd_d9_*-preflight-failed.zip")) and not (res / ".lock").exists()
    assert not [c for c in dlog.read_text().splitlines() if " up " in c]


def test_driver_refuses_another_item_and_a_changed_d8_manifest(fake_repo):
    root, env, dlog, clog = fake_repo
    p = T.run(["bash", str(D9 / "wpd_driver.sh"), "d8", "--pilot"], env=env, cwd=str(root))
    assert p.returncode == 64 and "usage: wpd_driver.sh d9" in p.stdout
    man = root / "journal/prereg/WPD_D8_FREEZE.sha256"
    man.write_text(man.read_text().replace(man.read_text()[:64], "0" * 64, 1))
    p = _driver(root, env, "pilot")
    assert p.returncode != 0 and "D8 freeze check failed" in p.stdout                       # E14's frozen inputs, every mode
    assert not [c for c in dlog.read_text().splitlines() if " up -d " in c]
    # a counted run with a test double, or without the D9 manifest, is refused
    p = _driver(root, env, "counted")
    assert p.returncode != 0 and "RESULT wpd_d9: ABORTED mode=counted k=10" in p.stdout.splitlines()[-1]


def test_operator_script_usage():
    p = T.run(["bash", str(REPO / "journal/scripts/wpd_d9_run.sh")])
    assert p.returncode == 64 and "vm-e simulate | preflight | pilot | counted" in p.stdout and "vm-c simulate" in p.stdout
    assert T.run(["bash", str(REPO / "journal/scripts/wpd_d9_run.sh"), "vm-e", "late"]).returncode == 64
    assert T.run(["bash", str(REPO / "journal/scripts/wpd_d9_run.sh"), "vm-x", "pilot"]).returncode == 64
    assert subprocess.run(["bash", "-n", str(REPO / "journal/scripts/wpd_d9_run.sh")]).returncode == 0
