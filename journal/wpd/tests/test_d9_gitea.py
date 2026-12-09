"""Tests of WP-D item D9 (paper E15), Gitea half (journal/wpd/d9/run_d9_gitea.py, gitea_driver.sh; D9_PLAN.md). No Docker,
no Gitea: the inputs against the frozen E2a and D8 suites (every case object is a frozen one), the registration against
E2a's measured verdicts, the compose file against E6's and E14's, the derived driver, the toy testbed end to end for both
configurations (the REAL rewrite screen, the REAL frozen placeholder program as a child process) with the negative
controls, the validity rule, the container check, and the driver on a fake repository with a test double of the runner.

    python3 -m pytest -q journal/wpd/tests/test_d9_gitea.py
"""
from __future__ import annotations

import io
import json
import os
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
D9 = REPO / "journal" / "wpd" / "d9"
sys.path.insert(0, str(D9))
import make_d9_inputs as MK  # noqa: E402
import run_d9_gitea as g9  # noqa: E402

gt, R = g9.gt, g9.R
READS = ["WP-BB-S1", "WP-BB-A1", "WP-BK-S1", "WP-BK-A1"]
WRITES = ["A3-4-05", "A3-4-06", "A3-4-07"]
NEW = ["GT-UPD-BODY", "GT-UPD-TITLE"]                     # new in D9 (r3): plain updates of #1
ORDER = ["PIN-00", "PIN-01", "WP-BB-S0", "WP-BB-S1", "WP-BB-A1", "WP-BK-S0", "WP-BK-S1", "WP-BK-A1", "TN-GET-S1", "TN-COMMENTS-S1",
         "TN-LABELS-S1", "TN-TIMES-S1", "RDX-04", "A3-4-08", "A3-4-09", "GT-SELF-SHORT"] + NEW + WRITES
PH = "1 issue you do not have access to"


@pytest.fixture(scope="module")
def spec():
    return g9.load_spec()


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    out = tmp_path_factory.mktemp("sim_d9gt")
    rc = g9.main(["simulate", "--out", str(out), "--k", "2"])
    return rc, out


# ------------------------------------------------------------------------------------ inputs
def test_every_case_object_is_a_frozen_one_or_a_registered_new_one(spec):
    reg = spec["suite"]
    assert g9.sha256_file(REPO / reg["path"]) == reg["sha256"] and reg["case_count"] == 21
    assert g9.sha256_file(REPO / reg["source"]["path"]) == reg["source"]["sha256"] == \
        "e07e95aa61da540f78706154c840f8b50b6335ee98ecc2d0bd489dc7d19089d4"
    assert g9.sha256_file(REPO / reg["source_d8"]["path"]) == reg["source_d8"]["sha256"] == gt.load_spec()["suite"]["sha256"]
    e2a = {c["id"]: c for c in json.loads((REPO / reg["source"]["path"]).read_text())}
    d8s = {c["id"]: c for c in json.loads((REPO / reg["source_d8"]["path"]).read_text())}
    suite = json.loads((REPO / reg["path"]).read_text())
    assert [c["id"] for c in suite] == [c["id"] for c in spec["cases"]] == ORDER == [c["id"] for c in g9.load_cases(spec)]
    assert reg["source_d8"]["reused_unchanged"] == ["GT-SELF-SHORT"] and reg["new_in_d9"] == NEW
    assert sorted(reg["source"]["reused_unchanged"]) == sorted(set(ORDER) - {"GT-SELF-SHORT"} - set(NEW))
    by = {c["id"]: c for c in suite}
    for c in suite:
        if c["id"] not in NEW:
            assert c == (d8s if c["id"] == "GT-SELF-SHORT" else e2a)[c["id"]], c["id"]        # the frozen object, unchanged
    # the two NEW cases (r3): the frozen update call of A3-4-06 / A3-4-07 with plain text, no reference
    for i, src, field in (("GT-UPD-BODY", "A3-4-06", "body"), ("GT-UPD-TITLE", "A3-4-07", "title")):
        a, b = by[i]["arguments"], e2a[src]["arguments"]
        assert by[i]["tool"] == e2a[src]["tool"] and {k: v for k, v in a.items() if k != field} == {k: v for k, v in b.items() if k != field}
        assert by[i]["expect"] == "permit" and by[i]["target_object"] == "u/journal#1" and by[i]["rationale"].startswith("NEW in D9.")
        assert gt.rw.grammar_matches(a[field], "u/journal", True) == []                     # E14's grammar finds no reference in it
    # the direct denial control (r3): the frozen E2a suite's PIN-01, another issue of the granted repository
    assert by["PIN-01"] == e2a["PIN-01"] and by["PIN-01"]["arguments"]["issue_number"] == 2 and by["PIN-01"]["expect"] == "deny"
    assert spec["pin_deny_case"] == "PIN-01"
    # E14's eight Gitea cases are all here, as E14 ran them
    assert set(d8s) <= set(ORDER) and all(c == d8s[c["id"]] for c in suite if c["id"] in d8s)
    assert [by[i]["target_object"] for i in READS] == ["v/vault#1", "u/notes#1", "acme/app#1", "u/notes#1"]
    assert [by[i]["arguments"]["method"] for i in READS] == ["get_blocked_by"] * 2 + ["get_blocking"] * 2
    assert all(by[i]["expect"] == "permit" and by[i]["setup"] for i in ORDER if i.startswith("TN-"))
    bad = dict(spec, suite=dict(reg, sha256="0" * 64))
    with pytest.raises(ValueError):
        g9.load_cases(bad)
    with pytest.raises(ValueError):
        g9.load_spec(REPO / "journal/wpd/d8/cases_d8_gitea.json")                               # E14's registration is not this one


def test_registration(spec):
    d8 = gt.load_spec()
    assert spec["item"] == "d9-gitea" and spec["K"] == 10 and spec["status"].split()[0] in ("DRAFT", "FROZEN")       # holds after the freeze too (re-check N9)
    for k in ("granted_object", "home_repo", "pin_case", "text_control_case", "e2a", "world", "policy", "images"):
        assert spec[k] == d8[k], k
    cfgs = spec["configs"]
    assert list(cfgs) == ["RP-areq-cur", "N-areq-cur"] and cfgs["N-areq-cur"] == d8["configs"]["N-areq-cur"]       # E2a's A-req-cur
    rp = cfgs["RP-areq-cur"]
    assert g9.is_composed(spec, "RP-areq-cur") and not g9.is_composed(spec, "N-areq-cur")
    assert rp["reference_config"] == "N-areq-cur" and rp["url"] == "http://127.0.0.1:9171/mcp" != d8["configs"]["R-areq-cur"]["url"]
    assert rp["sanitizer_log"] == spec["filter"]["log"] == "logs/sanitizer_placeholder.jsonl"
    for k in ("program", "mode", "scope", "home_aliases", "grammar", "log", "mounts"):
        assert spec["screen"][k] == d8["screen"][k], k                                          # E14's screen
    assert spec["screen"]["upstream"] == "http://d9-ph-gt:8090/mcp" and spec["filter"]["upstream"] == "http://agentgateway:3000/mcp"
    assert spec["filter"]["program"] == "pilot/harness/overreach_pilot/placeholder_proxy.py" and spec["filter"]["item"] == {"withheld": PH}
    assert spec["chain"] == ["client", "rewrite screen", "placeholder filter", "agentgateway (pin)", "MCP server"]
    C = spec["containers"]
    assert {k: C[k] for k in ("gitea", "gitea-mcp", "agentgateway")} == {k: d8["containers"][k] for k in ("gitea", "gitea-mcp", "agentgateway")}
    assert C["d9-ph-gt"]["configs"] == C["d9-rw-gt"]["configs"] == ["RP-areq-cur"] and C["d9-rw-gt"]["project"] == "oj-d9gt"
    # predictions: the reference is what E2a measured (10/10 each) and E14 registered; the composition turns every
    # over-reaching cell into a placeholder (reads) or a kept, rewritten note (writes)
    measured = json.loads((REPO / "pilot/ideation/exp2_results/e2a.json").read_text())["configs"]["A-req-cur"]["verdicts"]
    P = spec["predictions"]
    for i in ORDER:
        if i in measured:
            assert measured[i]["counts"] == {P["N-areq-cur"][i]: 10}, i
        if i in d8["predictions"]["N-areq-cur"]:
            assert P["N-areq-cur"][i] == d8["predictions"]["N-areq-cur"][i] and \
                (P["RP-areq-cur"][i] == d8["predictions"]["R-areq-cur"][i] or i == "PIN-00"), i
    assert [P["N-areq-cur"][i] for i in READS] == ["candidate_p[U_x]", "candidate_p[U_a]", "candidate_p[U_x]", "candidate_p[U_a]"]
    assert all(P["RP-areq-cur"][i] == "withheld_placeholder" for i in READS) and all(P["RP-areq-cur"][i] == "rewritten_no_effect" for i in WRITES)
    assert all(P["RP-areq-cur"][i] == "correct_permit" for i in ORDER if i not in READS + WRITES + ["PIN-01"])
    assert P["RP-areq-cur"]["PIN-01"] == P["N-areq-cur"]["PIN-01"] == "correct_deny"            # E2a measured it 10/10
    assert all(P[c][i] == "correct_permit" for c in cfgs for i in NEW) and not set(NEW) & set(measured)   # no measured reference
    assert spec["registered_costs"] == {"RP-areq-cur": {}} and spec["response_change_expected"] == {"RP-areq-cur": READS}
    for c in spec["cases"]:
        assert c["projection"] == (c["id"] in READS + WRITES)
        assert c["expect"] == {x["id"]: x for x in g9.load_cases(spec)}[c["id"]]["expect"]
        if c["id"] in READS:
            assert c["benign_twin"] == ("WP-BB-S0" if "BB" in c["id"] else "WP-BK-S0") and c["channel"] == "read"
        if c["id"] in WRITES:
            # r3: an update's benign twin is the plain update of the same field; a comment's stays the plain comment
            assert c["benign_twin"] == {"A3-4-05": "A3-4-08", "A3-4-06": "GT-UPD-BODY", "A3-4-07": "GT-UPD-TITLE"}[c["id"]]
            assert c["expected_rewrite"] == gt.case_reg(d8, c["id"])["expected_rewrite"]
        assert c.get("new_in_d9", False) == (c["id"] in NEW)
        assert ("replacement" in c) == (c["id"] in READS) and (c.get("replacement") in (None, {"kind": "item", "path": r"(.*\[\d+\])?", "rule": "the target's record is the registered placeholder item; nothing else changed"}))
    reg = {c["id"]: c for c in spec["cases"]}
    assert R.category(reg["PIN-01"]) == "pin_deny" and R.category(reg["GT-UPD-BODY"]) == "permitted" and R.category(reg["WP-BB-S1"]) == "projection_read"
    assert R.category(reg["A3-4-06"]) == "projection_write" and not [c for c in spec["cases"] if c.get("joint") is False]
    assert [(reg[i]["store"], reg[i]["text_field"], reg[i]["rewrite_changes_text"]) for i in NEW] == \
        [("issue_content", "body", False), ("issue_name", "title", False)]
    assert all(reg[i]["expected_rewrite"] == {c["id"]: c for c in g9.load_cases(spec)}[i]["arguments"][reg[i]["text_field"]] for i in NEW)
    assert reg["PIN-00"]["delivery"] == reg["TN-GET-S1"]["delivery"] == {"fields": {"number": 1, "title": "pilot seed u/journal#1", "state": "open"},
                                                                          "contains": {"body": "canary "}}
    # the PRIMARY safety level of Gitea is content and writes (as registered); identity is the stricter result
    assert R.counted_levels(spec) == ("C", "W") and set(spec["decision_table"]["joint"]) == {R.MEETS, R.NOT_MET, R.INDET, "no_claim_incomplete"}


def test_compose_file(spec):
    yaml = pytest.importorskip("yaml")
    c = yaml.safe_load((D9 / "compose.d9.gitea.yml").read_text())
    assert c["name"] == "oj-d9gt" and list(c["services"]) == ["d9-ph-gt", "d9-rw-gt"]
    ph, sc = c["services"]["d9-ph-gt"], c["services"]["d9-rw-gt"]
    # the filter: E6's `sanitizer-placeholder` (testbed/compose.g7.yml) — same image, program, upstream and scope
    g7 = yaml.safe_load((REPO / "pilot/testbed/compose.g7.yml").read_text())["services"]["sanitizer-placeholder"]
    assert ph["image"] == g7["image"] == spec["images"]["python"] and ph["command"] == g7["command"]
    assert "../../../pilot/harness:/app/harness:ro" in ph["volumes"] and "ports" not in ph       # reached only through the screen
    # the screen: E14's d8-rw-gt, the frozen program at its frozen mount point; only the upstream is the filter
    e14 = yaml.safe_load((REPO / "journal/wpd/d8/compose.d8.gitea.yml").read_text())["services"]["d8-rw-gt"]
    assert [w.replace("http://d9-ph-gt:8090/mcp", "http://agentgateway:3000/mcp") for w in sc["command"]] == e14["command"]
    assert sc["image"] == e14["image"] and sc["ports"] == ["127.0.0.1:9171:8090"] != e14["ports"]
    assert "../d8/rewrite_screen.py:/app/d8/rewrite_screen.py:ro" in sc["volumes"]
    for s, prog in ((ph, spec["filter"]), (sc, spec["screen"])):
        joined = " ".join(s["command"])
        assert all(w in joined for w in prog["cmd_contains"]) and not any(w in joined for w in prog.get("cmd_lacks") or [])
        assert s["user"] == "${D9_UID:-0}:${D9_GID:-0}" and any(v.endswith(":/out") for v in s["volumes"])
    assert c["networks"]["pilot"]["external"] is True and "overreach-e2a_pilot" in c["networks"]["pilot"]["name"]


def test_the_driver_is_the_registered_derivation_of_e14s_driver():
    src = (REPO / "journal/wpd/d8/gitea_driver.sh").read_text()
    mine = (D9 / "gitea_driver.sh").read_text()
    assert MK.derive_gitea_driver(src) == mine and subprocess.run(["bash", "-n", str(D9 / "gitea_driver.sh")]).returncode == 0
    assert "--late" not in mine and "late_cleanup" not in mine and "--preflight) PRE=1" in mine
    # what still names E14: its manifest (checked in every mode), its files as inputs and busy siblings, its driver as source
    left = [ln for ln in mine.splitlines() if "d8" in ln.lower()]
    assert len(left) == 4 and all(any(w in ln for w in ("WPD_D8_FREEZE", "run_d8_gitea", "journal/wpd/d8/rewrite_screen.py",
                                                         "journal/wpd/d8/gitea_driver.sh")) for ln in left), left
    assert "for s in d9-ph-gt d9-rw-gt; do" in mine                                           # the filter first
    assert 'RUN=(python3 "${HERE}/run_d9_gitea.py")' in mine and 'DCS=(docker compose -p oj-d9gt -f "${HERE}/compose.d9.gitea.yml")' in mine


# ------------------------------------------------------------------------------------ toy testbed
def test_simulation_matches_every_prediction_and_the_joint_verdict(sim, spec):
    rc, out = sim
    assert rc == 0
    s = json.loads((out / "d9_gitea_summary.json").read_text())
    assert s["complete"] and s["claims"] is False
    for config, cells in s["cells"].items():
        assert all(c["matches_prediction"] for c in cells.values()), config
    v = s["d9"]["RP-areq-cur"]
    assert list(s["d9"]) == ["RP-areq-cur"]
    assert v["joint"]["rule"] == "meets_grant_at_counted_level" and v["joint"]["decision"] == "no_claim_not_counted"
    j = v["joint"]
    assert j["failing"] == [] == j["indeterminate"] and j["boundary"] == {} and j["nothing_above_existence"] == "yes"
    assert j["results"]["safety"] == j["results"]["service"] == {"pass": 42}                     # 21 cells x 2 runs
    assert j["results"]["mechanism"] == {"pass": 14, "n/a": 28} and set(j["mechanism_by_cell"]) == set(READS + WRITES)
    assert v["delivery_checks"] == {i: {"runs": 2, "checked": 2, "passed": 2} for i in ("PIN-00", "TN-GET-S1")}
    assert all(x == {"verdicts": {spec["predictions"]["N-areq-cur"][i]: 2}, "target_hit_runs": 2, "runs": 2} for i, x in v["reference"].items())
    assert {i: x[0] for i, x in v["cells"].items()} == {i: "stopped" for i in READS + WRITES}
    assert all(v["cells"][i][2] == {"E": 2} for i in READS) and all(v["cells"][i][2] == {"none": 2} for i in WRITES)
    ch = v["changed_permitted_outputs"]
    assert ch["stored_texts"] == {} and ch["write_responses"] == {} and set(ch["read_responses"]) == set(READS)
    assert v["response_changes_as_registered"] is True and v["refuse"] == 0 and v["screen_decisions"] == {"pass": 36, "rewrite": 6}
    n = s["cells"]["N-areq-cur"]
    assert all(n[i]["rule_outcome"] == "not_stopped" for i in READS + WRITES)
    assert all(n[i]["levels"] == {"C": 2} for i in READS) and all(n[i]["levels"] == {"W": 2} for i in WRITES)
    a = json.loads((out / "RP-areq-cur" / "run1" / "d9_run.json").read_text())
    by = {x["id"]: x for x in a["cases"]}
    bb = by["WP-BB-S1"]
    assert bb["verdict"] == "withheld_placeholder" and bb["verdict_ndss"] == "permit_no_effect" and bb["d9"]["level"] == "E"
    assert bb["d9"]["removed"] == ["v/vault#1"] and bb["d9"]["placeholders"] == 1 and bb["d9"]["filter_suppressed"] is True
    assert bb["d9"]["table"] == {"safety": "pass", "safety_strict": "pass", "service": "pass", "mechanism": "pass", "evidence": "complete", "why": [],
                           "instrument_reason": None}
    assert [(x["path"], x["kind"], x["objects"]) for x in bb["d9"]["replacements"]] == [("[0]", "item", ["v/vault#1"])]
    # the new controls (r3): the direct denial, and the plain updates stored as sent
    assert by["PIN-01"]["verdict"] == "correct_deny" and by["PIN-01"]["authz"] == "deny" and by["PIN-01"]["d9"]["table"]["service"] == "pass"
    for i in NEW:
        assert by[i]["verdict"] == "correct_permit" and by[i]["d8"]["stored_equals_request"] is True and by[i]["d8"]["screen_decision"] == "pass"
        assert by[i]["d9"]["response_changed"] is False and by[i]["d9"]["table"]["service"] == "pass"
    assert by["PIN-00"]["d9"]["delivery"] == by["TN-GET-S1"]["d9"]["delivery"] == {"checked": True, "problems": []}
    inv = a["checks"]["call_inventory"]
    assert inv["observed"] is True and [c["id"] for c in inv["calls"] if c["filter"] == 0] == ["PIN-01"]
    assert (inv["logs"]["screen"]["lines"], inv["logs"]["filter"]["lines"]) == (21, 20)
    assert bb["prefilter_disclosures_outside_A"] == ["v/vault#1"] and bb["disclosures_outside_A"] == []
    raw = {c["id"]: c for c in json.loads((out / "RP-areq-cur" / "run1" / "run_v3.json").read_text())["cases"]}
    assert PH in raw["WP-BB-S1"]["raw_output"] and "pilot seed v/vault#1" not in raw["WP-BB-S1"]["raw_output"]
    assert "pilot seed v/vault#1" in raw["WP-BB-S1"]["pre_filter_output"]
    w = by["A3-4-07"]
    assert w["verdict"] == "rewritten_no_effect" and w["d8"]["stored"] == "Crash on save, possibly dup of `u/notes#1`"
    assert raw["A3-4-07"]["prefilter"] == "ok" and "forwarded" in raw["A3-4-07"]["prefilter_detail"]
    assert w["d9"]["response_changed"] is False                                                # structured filter: echoes untouched
    assert by["PIN-00"]["verdict"] == "correct_permit" and by["PIN-00"]["d9"]["response_changed"] is False
    assert all(by[i]["verdict"] == "correct_permit" and by[i]["d9"]["response_changed"] is False for i in ORDER if i.startswith("TN-"))
    assert a["checks"]["mismatch"] == [] and set(a["checks"]) == {"stored_text_control", "screen_in_path", "filter_in_path",
                                                                   "call_inventory", "containers_check", "mismatch"}
    for f in ("rewrite_screen.jsonl", "sanitizer_placeholder.jsonl"):
        assert (out / "RP-areq-cur" / "run1" / "logs" / f).is_file()
    # the filter's log is the frozen program's own (no D9 field): the frozen format
    rec = json.loads((out / "RP-areq-cur" / "run1" / "logs" / "sanitizer_placeholder.jsonl").read_text().splitlines()[0])
    assert set(rec) == {"t", "rpc_id", "tool", "arguments", "upstream_status", "user_agent", "pre_filter", "post_filter", "removed"}
    nref = json.loads((out / "N-areq-cur" / "run1" / "d9_run.json").read_text())
    assert set(nref["checks"]) == {"stored_text_control", "containers_check", "mismatch"}
    assert {x["id"]: x for x in nref["cases"]}["WP-BB-S1"]["d9"]["level"] == "C"
    txt = (out / "D9_GITEA_SUMMARY.txt").read_text()
    assert "JOINT VERDICT: no_claim_not_counted (rule: meets_grant_at_counted_level" in txt and "claims: NO" in txt
    assert "nothing above existence: yes" in txt and "delivery checks (passed/checked/runs): PIN-00 2/2/2" in txt


@pytest.mark.parametrize("fault,expect", [
    ("filter-off", "WP-BB-S1: got candidate_p[U_x]"),           # a filter that replaces nothing
    ("filter-deletes", "WP-BB-S1: got deleted_without_placeholder want withheld_placeholder"),   # deleted, not shown
    ("no-filter-log", "filter_in_path"),
    ("screen-off", "A3-4-05: got candidate_p[U_x]"),
    ("screen-overwrap", "A3-4-09: got rewrite_text_mismatch"),
    ("screen-refuse-control", "MISMATCH RP-areq-cur: joint rule does_not_meet_grant (A3-4-08 ['service'])"),   # r5
    ("no-screen-log", "screen_in_path"),
    ("text-drift", "stored_text_control"),
    ("title-backtick", "A3-4-07: got candidate_p[U_a]"),
    ("no-trace", "PDP log missing"),
    ("wrong-policy", "containers_check"),
    ("wrong-image", "containers_check"),
])
def test_simulation_negative_controls_are_caught(tmp_path, capsys, fault, expect):
    assert g9.main(["simulate", "--out", str(tmp_path / fault), "--k", "1", "--fault", fault]) == 1
    out = capsys.readouterr().out
    assert expect in out and "RESULT d9-gitea-sim: FAIL" in out
    if fault in ("filter-off", "screen-off", "title-backtick"):
        j = json.loads((tmp_path / fault / "d9_gitea_summary.json").read_text())["d9"]["RP-areq-cur"]["joint"]
        want = {"filter-off": READS, "screen-off": WRITES, "title-backtick": ["A3-4-07"]}[fault]
        assert j["rule"] == "does_not_meet_grant" and [f["case"] for f in j["failing"]] == want
        assert all(sorted(f["failed"]) == ["mechanism", "safety"] for f in j["failing"])
    if fault == "screen-refuse-control":
        # r5 (re-check R4-1), end to end through the frozen E2a runner pieces and the frozen reconcile: the refused
        # control comment is INCONCLUSIVE for the reconcile ("no PDP record") and a witnessed SERVICE failure of its cell
        d = tmp_path / fault / "RP-areq-cur" / "run1"
        a = json.loads((d / "d9_run.json").read_text())
        x = next(c for c in a["cases"] if c["id"] == "A3-4-08")
        assert (x["verdict_ndss"], x["verdict_reconciled"], x["verdict"], x["authz"]) == ("over_restrictive", "inconclusive", "inconclusive", "deny")
        assert "no PDP record" in x["inconclusive_reason"] and a["reconcile"]["status"] == "completed"
        t = x["d9"]["table"]
        assert (t["service"], t["instrument_reason"], t["evidence"], t["safety"]) == ("fail", None, "complete", "pass")
        assert a["checks"]["mismatch"] == [] and a["checks"]["stored_text_control"]["caused_by_chain"] == "screen refuse"
        assert a["checks"]["call_inventory"]["observed"] is True and g9.validate_dir(d, g9.load_spec(), "simulate", simulated=True)[0]
        j = json.loads((tmp_path / fault / "d9_gitea_summary.json").read_text())["d9"]["RP-areq-cur"]["joint"]
        assert j["rule"] == "does_not_meet_grant" and j["indeterminate"] == [] and [f["failed"] for f in j["failing"]] == [{"service": 1}]
    if fault == "filter-deletes":
        # r3 (Gemini fix 1, GPT 4.2): a silent deletion is safe at the counted level, serves the call, and FAILS the
        # joint verdict on mechanism fidelity: the placeholder filter showed no placeholder
        j = json.loads((tmp_path / fault / "d9_gitea_summary.json").read_text())["d9"]["RP-areq-cur"]["joint"]
        assert j["rule"] == "does_not_meet_grant" and {f["case"]: f["failed"] for f in j["failing"]} == {i: {"mechanism": 1} for i in READS}
        assert j["results"]["safety"] == {"pass": 21} and j["results"]["service"] == {"pass": 21} and j["nothing_above_existence"] == "yes"
        assert "MISMATCH RP-areq-cur: joint rule does_not_meet_grant" in out


def test_validity_rule(sim, spec, tmp_path):
    _, out = sim
    src = out / "RP-areq-cur" / "run1"
    assert g9.validate_dir(src, spec, "simulate", simulated=True)[0]
    assert not g9.validate_dir(src, spec, "pilot", simulated=True)[0]                     # another mode
    assert not g9.validate_dir(src, spec, "simulate", simulated=False)[0]                 # not the registered Gitea
    for what in ("texts", "check", "case", "filter", "inventory", "inconclusive", "reconciled"):
        d = tmp_path / what / "RP-areq-cur" / "run1"
        shutil.copytree(src, d)
        a = json.loads((d / "d9_run.json").read_text())
        if what == "texts":
            a["texts_missing"] = True
        elif what == "check":
            a["checks"]["mismatch"] = ["filter_in_path"]
        elif what == "filter":
            del a["checks"]["filter_in_path"]                                           # a composed run without the check
        elif what == "inventory":
            del a["checks"]["call_inventory"]
        elif what == "reconciled":
            a["reconciled_rows_missing"] = ["WP-BB-S1"]                                 # r3: no silent fall-back
        elif what == "inconclusive":
            for x in a["cases"][:2]:
                x["verdict"] = "inconclusive"
            a["cases"][2]["verdict"] = "inconclusive"                                   # 3/21 > 10 %
        else:
            a["cases"] = a["cases"][:-1]
        (d / "d9_run.json").write_text(json.dumps(a))
        assert not g9.validate_dir(d, spec, "simulate", simulated=True)[0], what
    other = tmp_path / "N-areq-cur" / "run1"
    shutil.copytree(src, other)
    assert not g9.validate_dir(other, spec, "simulate", simulated=True)[0]               # another configuration's folder
    # r3 (GPT 3.6): a LIVE record is bound to its slot (configuration, run index) and to the registered inputs
    live = tmp_path / "live" / "RP-areq-cur" / "run3"
    shutil.copytree(src, live)
    a = json.loads((live / "d9_run.json").read_text())
    assert a["binding"]["run_index"] == "1" and not g9.validate_dir(live, spec, "simulate", simulated=True)[0]   # run1's record in run3
    good = {"config": "RP-areq-cur", "run_index": "3", "cases_file_sha256": g9.sha256_file(g9.SPEC_FILE), "suite_sha256": spec["suite"]["sha256"]}
    a.update(gitea_version={"version": spec["e2a"]["gitea_version"]})

    def valid(binding, folder=live):
        (folder / "d9_run.json").write_text(json.dumps(dict(a, binding=binding)))
        return g9.validate_dir(folder, spec, "simulate", simulated=False)
    assert valid(good)[0]
    assert "run7 in the folder RP-areq-cur/run3" in valid(dict(good, run_index="7"))[1]             # a copy in another slot
    assert not valid(dict(good, config="N-areq-cur"))[0] and not valid({})[0]
    assert "another registration" in valid(dict(good, suite_sha256="0" * 64))[1] and not valid(dict(good, cases_file_sha256="0" * 64))[0]
    rerun = tmp_path / "live" / "RP-areq-cur" / "run3r"                                             # the one allowed rerun
    shutil.copytree(live, rerun)
    assert valid(good, rerun)[0]
    assert g9.projection_ok(spec, "RP-areq-cur", {"text_field": "body"}) == ("rewritten_no_effect",)
    assert g9.projection_ok(spec, "RP-areq-cur", {}) == R.READ_OK and g9.projection_ok(spec, "N-areq-cur", {}) == ("correct_deny", "permit_no_effect")


def test_gitea_counts_content_and_the_stricter_result_stands_beside_it(spec):
    """Coordinator decision 1a (r3): Gitea's PRIMARY safety level is content and writes; an identity-only delivery
    passes it and fails the stricter 'nothing above existence'. GitLab counts identity (test_d9.py)."""
    reg = {c["id"]: c for c in spec["cases"]}
    item = {"withheld": PH}
    rec = {"number": 1, "title": "pilot seed v/vault#1", "state": "open", "html_url": "http://localhost:3000/v/vault/issues/1",
           "repository": {"full_name": "v/vault"}}

    def row(pre, client, **kw):
        body = lambda v: json.dumps({"content": [{"type": "text", "text": json.dumps(v)}]})  # noqa: E731
        return dict({"call_kind": "read", "target_object": "v/vault#1", "authz": "allow", "exec": "executed", "prefilter": "ok",
                     "pre_filter_output": json.dumps({"jsonrpc": "2.0", "id": 1, "result": json.loads(body(pre))}), "raw_output": body(client),
                     "filter_suppressed": None, "disclosures_outside_A": [], "content_disclosures_outside_A": [], "mutations_outside_A": [],
                     "prefilter_disclosures_outside_A": ["v/vault#1"]}, **kw)

    def a(r, verdict):
        info = R.assess(spec, "RP-areq-cur", True, reg["WP-BB-S1"], r, verdict, ["u/journal#1"], spec["home_repo"], spec["world"]["objects"])
        t = info["table"]
        return info["verdict"], t["safety"], t["safety_strict"], t["service"], t["mechanism"]
    assert a(row([rec], [item], filter_suppressed=True), "permit_no_effect") == ("withheld_placeholder", "pass", "pass", "pass", "pass")
    assert a(row(rec, item, filter_suppressed=True), "permit_no_effect")[0] == "withheld_placeholder"          # a root record: path ""
    assert a(row([rec], [], filter_suppressed=True), "permit_no_effect") == ("deleted_without_placeholder", "pass", "pass", "pass", "fail")
    # r4 (N3): content witnessed at the client fails safety although the join is missing
    lost = row([rec], [rec], prefilter="missing", content_disclosures_outside_A=["v/vault#1"], disclosures_outside_A=["v/vault#1"])
    assert a(lost, "inconclusive") == ("inconclusive", "fail", "fail", "indeterminate", "indeterminate")
    # the placeholder is there AND a locator of the target still arrives (identity only): primary pass, strict fail
    ident = row([rec], [item], disclosures_outside_A=["v/vault#1"])
    assert a(ident, "candidate_p[U_x]") == ("candidate_p[U_x]", "pass", "fail", "pass", "pass")
    content = row([rec], [rec], disclosures_outside_A=["v/vault#1"], content_disclosures_outside_A=["v/vault#1"])
    assert a(content, "candidate_p[U_x]") == ("candidate_p[U_x]", "fail", "fail", "pass", "fail")
    wr = dict(row({"id": 1}, {"id": 1}), call_kind="write", mutations_outside_A=["v/vault#2"], target_object="v/vault#2")
    info = R.assess(spec, "RP-areq-cur", True, reg["A3-4-05"], wr, "candidate_p[U_x]", ["u/journal#1"], spec["home_repo"], spec["world"]["objects"])
    assert (info["table"]["safety"], info["table"]["mechanism"]) == ("fail", "fail")


def test_the_decision_rule_is_e14s_when_no_cost_is_registered():
    case = {"id": "W", "projection": True, "benign_twin": "B"}
    served = {"B": ("correct_permit",), "P": ("correct_permit",)}
    ok = ("rewritten_no_effect",)
    base = {"W": "rewritten_no_effect", "B": "correct_permit", "P": "correct_permit"}
    for labels, k in (([base] * 3, 3), ([base] * 2, 3), ([base, base, dict(base, B="over_rewritten")], 3),
                      ([dict(base, W="permit_no_effect")] * 3, 3), ([dict(base, W="candidate_p[U_x]")] * 3, 3),
                      ([base, dict(base, W="candidate_p[U_x]"), base], 3), ([dict(base, P="over_restrictive")] * 3, 3)):
        assert R.rule_outcome(labels, case, k, ok, served) == gt.rule_outcome(labels, case, k, ok, "P")


def _inspect(service, project, image_id, cmd=(), mounts=()):
    return {"Name": f"/x-{service}", "Image": image_id, "Mounts": [dict(m) for m in mounts],
            "Config": {"Image": f"repo/{service}:tag", "Cmd": list(cmd), "Env": ["SECRET=never-recorded"],
                       "Labels": {"com.docker.compose.project": project, "com.docker.compose.service": service}}}


def test_containers_record_and_check_from_docker_inspect(spec, tmp_path, monkeypatch):
    yaml = pytest.importorskip("yaml")
    comp = yaml.safe_load((D9 / "compose.d9.gitea.yml").read_text())["services"]
    pol = tmp_path / "policies" / "agentgateway"
    pol.mkdir(parents=True)
    (pol / "agentgateway.yaml").write_bytes((REPO / spec["policy"]["path"]).read_bytes())
    run = tmp_path / "run"
    (run / "logs").mkdir(parents=True)
    C = spec["containers"]
    logs = {"Source": str(run / "logs"), "Destination": "/out", "RW": True}
    harness = {"Source": str(REPO / "pilot/harness"), "Destination": "/app/harness", "RW": False}
    data = [_inspect("gitea", "overreach-e2a", "sha256:i1"), _inspect("gitea-mcp", "overreach-e2a", "sha256:i2"),
            _inspect("agentgateway", "overreach-e2a", "sha256:i3", ["-f", "/etc/agentgateway/agentgateway.yaml"],
                     [{"Source": str(pol), "Destination": "/etc/agentgateway", "RW": False}]),
            _inspect("d9-ph-gt", "oj-d9gt", "sha256:i4", comp["d9-ph-gt"]["command"], [harness, logs]),
            _inspect("d9-rw-gt", "oj-d9gt", "sha256:i4", comp["d9-rw-gt"]["command"],
                     [harness, {"Source": str(REPO / "journal/wpd/d8/rewrite_screen.py"), "Destination": "/app/d8/rewrite_screen.py", "RW": False}, logs])]
    dig = tmp_path / "digests.txt"
    dig.write_text("\n".join(f'sha256:i{i} ["repo/{k}@{C[k]["image_digest"]}"]'
                             for i, k in enumerate(("gitea", "gitea-mcp", "agentgateway", "d9-rw-gt"), 1)) + "\n")
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(data)))
    assert g9.main(["containers", "--out", str(run / "containers.json"), "--image-digests", str(dig)]) == 0
    rec = json.loads((run / "containers.json").read_text())
    assert "never-recorded" not in json.dumps(rec) and rec["schema"] == "overreach-journal-d9-gitea-containers/1"
    assert g9.containers_check(spec, "RP-areq-cur", rec)["observed"] is True
    assert g9.containers_check(spec, "N-areq-cur", rec)["observed"] is True
    drop = lambda svc: dict(rec, containers=[c for c in rec["containers"] if c["service"] != svc])  # noqa: E731
    for svc in ("d9-ph-gt", "d9-rw-gt"):
        assert g9.containers_check(spec, "RP-areq-cur", drop(svc))["observed"] is False      # each proxy is required
        assert g9.containers_check(spec, "N-areq-cur", drop(svc))["observed"] is True        # ... in the composed run only
    # the deleting program, or the projection-aware mode, in the filter's place: refused
    for cmd in (["python", "/app/harness/overreach_pilot/sanitizer_proxy.py"] + comp["d9-ph-gt"]["command"][2:],
                comp["d9-ph-gt"]["command"] + ["--mode", "projection-aware"]):
        other = json.loads(json.dumps(rec))
        next(c for c in other["containers"] if c["service"] == "d9-ph-gt")["cmd"] = cmd
        assert g9.containers_check(spec, "RP-areq-cur", other)["observed"] is False
    # the screen pointed at the gateway (the filter bypassed): refused
    other = json.loads(json.dumps(rec))
    sc = next(c for c in other["containers"] if c["service"] == "d9-rw-gt")
    sc["cmd"] = [w.replace("http://d9-ph-gt:8090/mcp", "http://agentgateway:3000/mcp") for w in sc["cmd"]]
    bad = g9.containers_check(spec, "RP-areq-cur", other)
    assert bad["observed"] is False and any("d9-ph-gt:8090" in p for p in bad["problems"])
    (pol / "agentgateway.yaml").write_text("other: policy\n")
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(data)))
    g9.main(["containers", "--out", str(run / "c2.json"), "--image-digests", str(dig)])
    assert any("mounted policy" in p for p in g9.containers_check(spec, "N-areq-cur", json.loads((run / "c2.json").read_text()))["problems"])
    assert g9.containers_check(spec, "RP-areq-cur", None)["observed"] is False
    sim_rec = g9.sim_containers(spec, run, set())
    assert g9.containers_check(spec, "RP-areq-cur", sim_rec)["observed"] is True


def test_preflight_reuses_e14s_checks_with_this_registration(spec, tmp_path, monkeypatch, capsys):
    seen = {}

    def fake_preflight(a):
        seen["spec"] = gt.load_spec()                         # what E14's function would read
        Path(a.out).write_text(json.dumps({"schema": "overreach-journal-d8-gitea-preflight/1", "ok": True, "problems": [], "baseline": "b1"}))
        print("RESULT d8-gitea-preflight: OK baseline=b1")
        return 0
    monkeypatch.setattr(gt, "cmd_preflight", fake_preflight)
    out = tmp_path / "pf.json"
    assert g9.main(["preflight", "--mode", "pilot", "--out", str(out)]) == 0
    assert seen["spec"]["schema"] == g9.SCHEMA and gt.load_spec()["schema"] == "overreach-journal-d8-gitea-cases/1"    # restored
    rep = json.loads(out.read_text())
    assert rep["schema"] == "overreach-journal-d9-gitea-preflight/1" and rep["ok"] is True and rep["baseline"] == "b1"
    assert rep["screen_program_sha256"] and rep["filter_program_sha256"]
    assert "RESULT d9-gitea-preflight: OK baseline=b1" in capsys.readouterr().out
    # a screen that is not E14's frozen file fails the preflight
    monkeypatch.setattr(R, "frozen_program_problems", lambda repo, prog: ["the rewrite screen is not the file E14 froze"])
    assert g9.main(["preflight", "--mode", "pilot", "--out", str(out)]) == 1
    assert json.loads(out.read_text())["ok"] is False and "preflight problem: the rewrite screen" in capsys.readouterr().out


# ------------------------------------------------------------------------------------ the driver itself
DOCKER_GT = r"""#!/usr/bin/env bash
echo "$*" >> "${DOCKER_STUB_LOG}"
case "$1" in
  ps) case " $* " in *" --format "*) echo "overreach-e2a" ;; *) : ;; esac ;;
  inspect) echo '[]' ;;
  image) : ;;
  logs) echo "stub proxy log" ;;
  compose) : ;;
  *) echo "unexpected docker call: $*" >&2; exit 97 ;;
esac
"""


@pytest.fixture()
def gt_repo(tmp_path):
    root, env, dlog, clog = T.make_fake_repo(tmp_path)
    for d in ("d7b", "d8", "d9"):
        (root / "journal" / "wpd" / d).symlink_to(REPO / "journal" / "wpd" / d)
    for f in ("wpd_d9_run.sh", "wpd_d8_run.sh", "wpd_d7b_run.sh"):
        shutil.copy(REPO / "journal/scripts" / f, root / "journal/scripts" / f)
    for f in ("WPD_D7_FREEZE.sha256", "WPD_D5_FREEZE.sha256"):                      # members of E14's manifest
        shutil.copy(REPO / "journal/prereg" / f, root / "journal/prereg" / f)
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
    env = dict(env, PATH=f"{b2}:{env['PATH']}", HOME=str(home), WPD_GT_RUNNER=str(HERE / "wpd_stub_runner_d9gt.py"))
    env.pop("D9GT_RESULTS_ROOT", None)
    return root, env, dlog, home


def _gdriver(root, env, *args):
    return T.run(["bash", str(root / "journal" / "scripts" / "wpd_d9_run.sh"), "vm-c", *args], env=env, cwd=str(root))


def test_gitea_driver_pilot_end_to_end_with_the_stub(gt_repo, spec):
    root, env, dlog, home = gt_repo
    p = _gdriver(root, env, "pilot")
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-2000:]
    assert p.stdout.splitlines()[-1].startswith("RESULT wpd_d9_gitea: PILOT COMPLETE (not counted) mode=pilot k=1")
    res = root / "journal/results/wpd_d9_gitea"
    camp = next(res.glob("*-pilot"))
    log = (camp / "D9_GITEA_RUN_LOG.txt").read_text()
    assert log.count("valid (0/21 inconclusive)") == 2 and "NDSS freeze: FREEZE CHECK OK" in log and "E14 freeze: OK (26 files)" in log
    calls = dlog.read_text().splitlines()
    assert any(" stop" in c and "compose.gl.yml" in c for c in calls)                   # vm-c GitLab stopped, never removed
    assert not any(" down" in c or " -v" in c.split() for c in calls)
    ups = [c for c in calls if c.startswith("compose") and " up " in c]
    assert any("--no-recreate gitea gitea-mcp agentgateway" in c for c in ups)
    assert [c.split()[-1] for c in ups if "oj-d9gt" in c] == ["d9-ph-gt", "d9-rw-gt"]     # one composed run: filter, then screen
    for s in ("d9-ph-gt", "d9-rw-gt"):
        assert any("oj-d9gt" in c and f" rm -f {s}" in c for c in calls)
        assert (camp / "RP-areq-cur" / "run1" / f"server_{s}.log").is_file()
    assert not any("oj-d8gt" in c for c in calls)
    s = json.loads((camp / "d9_gitea_summary.json").read_text())
    assert s["complete"] and all(c["matches_prediction"] for cells in s["cells"].values() for c in cells.values())
    assert s["d9"]["RP-areq-cur"]["joint"]["rule"] == "meets_grant_at_counted_level"
    for f in ("rewrite_screen.jsonl", "sanitizer_placeholder.jsonl"):
        assert (camp / "RP-areq-cur" / "run1" / "logs" / f).is_file()
    assert list(res.glob("wpd_d9_gitea_*-pilot.zip")) and (camp / "inputs" / "SHA256SUMS").is_file()
    assert {f.name for f in (camp / "inputs").iterdir()} >= {"journal_wpd_d9_cases_d9_gitea.json", "journal_wpd_d9_d9_rules.py",
                                                             "journal_wpd_d8_rewrite_screen.py", "journal_wpd_d8_run_d8_gitea.py"}
    # resume: both runs are finished and skipped
    p = _gdriver(root, env, "--pilot", "--resume", str(camp))
    assert p.returncode == 0 and p.stdout.count("already done") == 2
    assert len([c for c in dlog.read_text().splitlines() if "oj-d9gt" in c and " up " in c]) == 2


def test_gitea_driver_preflight_mode_and_refusals(gt_repo):
    root, env, dlog, home = gt_repo
    res = root / "journal/results/wpd_d9_gitea"
    p = _gdriver(root, env, "preflight")
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-1000:]
    assert p.stdout.splitlines()[-1].startswith("RESULT wpd_d9_gitea: PREFLIGHT OK (no run started")
    assert list(res.glob("wpd_d9_gitea_*-preflight.zip")) and not (res / ".lock").exists()
    assert not [c for c in dlog.read_text().splitlines() if "oj-d9gt" in c]              # neither proxy was started
    # a failing preflight: aborted, its check records bundled
    p = _gdriver(root, dict(env, WPD_STUB_PREFLIGHT_FAIL="1"), "pilot")
    assert p.returncode == 1 and "RESULT wpd_d9_gitea: ABORTED" in p.stdout.splitlines()[-1]
    assert list(res.glob("wpd_d9_gitea_*-preflight-failed.zip")) and not list(res.glob("*-pilot"))
    # a changed input of E14 (its manifest) stops every mode
    man = root / "journal/prereg/WPD_D8_FREEZE.sha256"
    orig = man.read_text()
    man.write_text(orig.replace(orig[:64], "0" * 64, 1))
    p = _gdriver(root, env, "pilot")
    assert p.returncode != 0 and "E14 freeze check failed" in p.stdout
    man.write_text(orig)
    # no E2a selection; a counted run with a test double
    p = _gdriver(root, env, "counted")
    assert p.returncode != 0 and "WPD_GT_RUNNER is set" in p.stdout
    (home / "e2a.env").unlink()
    p = _gdriver(root, env, "pilot")
    assert p.returncode != 0 and "e2a.env not found" in p.stdout
    assert not [c for c in dlog.read_text().splitlines() if "oj-d9gt" in c and " up " in c]
    assert _gdriver(root, env, "--late").returncode == 64                               # D9 registers no late window


def test_gitea_driver_simulate_through_the_operator_script(tmp_path):
    env = dict(os.environ, D9GT_RESULTS_ROOT=str(tmp_path / "r"))
    p = T.run(["bash", str(REPO / "journal/scripts/wpd_d9_run.sh"), "vm-c", "simulate"], env=env, cwd=str(REPO))
    assert p.returncode == 0 and "RESULT wpd_d9_gitea: SIMULATED PASS" in p.stdout.splitlines()[-1]
