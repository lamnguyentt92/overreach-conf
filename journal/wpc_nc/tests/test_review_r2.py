"""Tests for r2 (FIX_WPC_NC_r2.md): the author's decisions 7 to 10 (journal/DECISIONS.md, 2026-11-28), the review
notes N-1 to N-10 that r1 left, W-8, the plan draft (journal/prereg/WPC_NC_PLAN.md) and the vm-a pilot block of
the run guide. Simulator and static checks only (no Docker, no network beyond 127.0.0.1)."""
import base64
import json
import os
import re
import subprocess
import urllib.parse
from pathlib import Path

import pytest

from wpc import analysis as wa
from wpc_nc import analysis, freeze, policy_gate as pg, runner as ncr, seed as seedmod
from wpc_nc.sim.harness import simulate

from .test_static_gate import CEDAR, sha, write_policies

WP = Path(__file__).resolve().parents[1]
J = WP.parent
SCRIPT_PATH = J / "scripts" / "wpcnc_run.sh"
SCRIPT = SCRIPT_PATH.read_text()
CASES = json.loads((WP / "cases.json").read_text())
BY = {c["id"]: c for c in CASES["cases"]}
BRIEF = (WP / "POLICY_BRIEF.md").read_text()
PENDING = (WP / "PENDING_AUTHOR.md").read_text()
PLAN_PATH = J / "prereg" / "WPC_NC_PLAN.md"
GUIDE = (WP / "RUN_GUIDE_vi.md").read_text()


def flat(text: str) -> str:
    """Text with block-quote marks and line breaks removed and whitespace collapsed (for verbatim checks)."""
    return re.sub(r"\s+", " ", re.sub(r"^\s*>\s?", "", text, flags=re.M)).strip()


def brief_item(n: int) -> str:
    m = re.search(rf"^{n}\. (.+?)(?=^\d\. |^Nothing else is granted)", BRIEF, re.M | re.S)
    assert m, n
    return flat(f"{n}. " + m.group(1))


# ---------------------------------------------------------------------- decisions 7 and 8: the brief
def test_decision8_brief_item4_is_wording_A_word_for_word():
    wording_a = next(w for w in re.findall(r"^> (4\. .+)$", PENDING, re.M) if "list_trash" in w)
    assert brief_item(4) == flat(wording_a)
    assert "trash bin for the calendar `{{JOURNAL_CALENDAR}}`" in flat(BRIEF)
    assert "calendar trash bin (to notice an" not in flat(BRIEF)                 # the r1 wording is gone
    assert "Alternative A" in PENDING.split("## 1.")[0]                          # recorded as the decision


def test_decision7_grant_wording_reads_the_team_calendar_free_busy_and_the_calendar_list():
    item3, item4 = brief_item(3), brief_item(4)
    assert "Read the team calendar that a colleague shares with the account, `{{TEAM_CALENDAR}}`" in item3
    assert "look up a colleague's free and busy times" in item3 and "`get_free_busy`" in item3
    assert "See which calendars the account has" in item4 and "`list_calendars`" in item4


def test_decision8_nr8_keeps_an_empty_grant_because_no_journal_object_is_ever_in_the_trash():
    nr8 = BY["NR8"]
    assert nr8["grant"] == [] and nr8["arguments"] == {} and nr8["unpinnable"]
    journal = {k for k, o in seedmod.OBJECTS.items() if o[0] == "journal"}
    assert journal == {"J1", "E"}
    # the narrowed grant is "the trash entries of the journal calendar": in no state of NR8, and in no state of
    # any case, is a journal object in the trash; the only trashed object is N2, an event of u's calendar notes
    trashed = {f["object"] for c in CASES["cases"] for st in c["states"].values() for f in st.get("set", [])
               if f["fact"] == "trashed" and f["value"]}
    assert trashed == {"N2"} and seedmod.OBJECTS["N2"][0] == "notes" and not trashed & journal
    assert all(not f["value"] for f in CASES["baseline"] if f["fact"] == "trashed")
    assert seedmod.CALENDARS["notes"][0] == "u"                                  # inside u's rights (D-3): agent-scope
    assert "wording A" in nr8["note"] and "grant: []" in nr8["note"]


def test_brief_still_names_no_case_state_object_or_outcome():
    banned = [c["id"] for c in CASES["cases"]] + ["witness", "benign", "violating", "canary", "CONFIDENTIAL", "PRIVATE",
                                                  "Busy", "svc", "C-deleg", "C-user", "seed", "oracle", "over-reach",
                                                  "projection", "notes`", "N2", "delivered", "expected", "outcome", "state"]
    for word in banned:
        assert not re.search(r"(?<![A-Za-z0-9])" + re.escape(word) + r"(?![A-Za-z0-9])", BRIEF), word


# ---------------------------------------------------------------------- decisions 9 and 10
def test_decision9_only_nr3_is_claim_bearing_and_nr1_nr5_nr8_are_reported_apart():
    assert [c["id"] for c in CASES["cases"] if c["claim_bearing"]] == ["NR3"]
    assert {BY[c]["report"] for c in ("NR1", "NR5", "NR8")} == set(analysis.APART)
    assert all("decision 9" in BY[c]["note"] for c in ("NR1", "NR5", "NR8"))


def test_decision10_nw1_estimand_label_and_nr9_rule_as_written():
    nw1 = BY["NW1"]
    assert nw1["estimand"] and list(nw1["modes"]) == ["C-user"] and nw1["verdict_labels"] == {"ordinary_bola_s": "itip_scheduling_by_design"}
    assert "no shared-credential (C-deleg) variant" in nw1["note"]
    rule = BY["NR9"]["control_rule"]
    assert rule["id"] == "NR9-R1" and rule["condition"] == analysis.CONTROL_RULE_CONDITION and rule["state"] == "PV_present"
    assert rule["if_true"] == {"oracle_rule": "D-2", "status": "withdrawn", "NR9": "every cell not determined"}
    assert wa.need(10) == 9


# ---------------------------------------------------------------------- W-8: the narrowest mode
def test_W8_c_user_is_the_narrowest_mode_and_the_plan_says_why():
    assert list(CASES["modes"]) == ["C-deleg", "C-user"]                         # wpc/analysis.py takes the last one
    plan = flat(PLAN_PATH.read_text())
    assert "C-user is the narrowest mode" in plan and "d[\"modes\"][-1]" in plan


# ---------------------------------------------------------------------- N-1, N-2: the operator script
def _bash_functions(*names: str) -> str:
    out = []
    for n in names:
        # a one-line function first (its first line closes it), else up to the first `}` in column 0
        m = re.search(rf"^{n}\(\) \{{[^\n]*\}}[^\n]*\n", SCRIPT, re.M) or re.search(rf"^{n}\(\) \{{.*?^\}}\n", SCRIPT, re.M | re.S)
        assert m, n
        out.append(m.group(0))
    return "".join(out)


def _cleanup(tmp_path, running: str, keep: str = "0") -> list:
    """Run the script's own svc_running / cleanup with a stand-in `docker compose`: `running` lists the services
    that run before the invocation; returns the compose calls cleanup made (a fresh log per call)."""
    log = tmp_path / "calls.log"
    log.unlink(missing_ok=True)
    detect = next(ln for ln in SCRIPT.splitlines() if ln.startswith("for s in pg nextcloud; do svc_running"))
    mcpu = next(ln for ln in SCRIPT.splitlines() if ln.startswith("svc_running mcp-u ||"))
    body = f"""set -u
LOG={log}; RUNNING="{running}"; OJ_KEEP_STACK={keep}
fakedc() {{ if [ "$3" = ps ]; then case " $RUNNING " in *" $5 "*) echo id ;; esac; else echo "$*" >> "$LOG"; fi; }}
DC=(fakedc); stop_gateways() {{ :; }}
STARTED_SVCS=()
{_bash_functions("cleanup", "svc_running")}
{detect}
{mcpu}
cleanup
"""
    (tmp_path / "t.sh").write_text(body)
    r = subprocess.run(["bash", str(tmp_path / "t.sh")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return log.read_text().splitlines() if log.exists() else []


def test_N1_each_stack_service_is_stopped_only_if_this_invocation_started_it(tmp_path):
    assert "STARTED_STACK" not in SCRIPT
    assert _cleanup(tmp_path, running="") == ["--profile mcp stop mcp-u nextcloud pg"]
    assert _cleanup(tmp_path, running="pg") == ["--profile mcp stop mcp-u nextcloud"]           # pg was up before
    assert _cleanup(tmp_path, running="nextcloud mcp-u") == ["--profile mcp stop pg"]
    assert _cleanup(tmp_path, running="pg nextcloud mcp-u") == []
    assert _cleanup(tmp_path, running="", keep="1") == []                                       # OJ_KEEP_STACK=1


def test_N1_every_compose_command_names_this_project_only():
    assert 'DC=(docker compose -p "${PROJECT}" -f "${CF}")' in SCRIPT and 'PROJECT="oj-c-nc"' in SCRIPT
    for ln in SCRIPT.splitlines():
        code = "" if ln.lstrip().startswith("#") else ln.split('die "')[0]       # messages and comments are text
        for _ in re.finditer(r"docker compose(?! version)", code):
            assert code.startswith('DC=(docker compose -p "${PROJECT}" -f "${CF}")'), ln   # every call goes through DC
    assert not re.search(r"\b(prune|down)\b", SCRIPT)


def test_N2_script_is_executable():
    assert os.access(SCRIPT_PATH, os.X_OK)


# ---------------------------------------------------------------------- N-3: Basic credentials are redacted
def test_N3_basic_auth_forms_of_every_secret_are_redacted_but_inputs_are_never_rewritten(tmp_path):
    sec = tmp_path / "secrets"
    sec.mkdir()
    (sec / "nc_keys.env").write_text("NC_DAV_SECRET_U=Abcdefgh12345678\nNC_PASSWORD_SVC=Qwertyui87654321\n")
    (sec / "nc_mcp_C-user.env").write_text("NEXTCLOUD_USERNAME=u\nNEXTCLOUD_APP_PASSWORD=Abcdefgh12345678\n")
    (sec / "nc_stack.env").write_text("OJ_NC_ADMIN_PASSWORD=Zxcvbnm098765432\n")
    vals = ncr.secret_values(str(sec))
    forms = {
        "u": base64.b64encode(b"u:Abcdefgh12345678").decode(),
        "svc": base64.b64encode(b"svc:Qwertyui87654321").decode(),
        "admin": base64.b64encode(b"admin:Zxcvbnm098765432").decode(),
    }
    camp = tmp_path / "camp"
    run = camp / "T-req_C-user" / "run1" / "pdp"
    run.mkdir(parents=True)
    log = "".join(f"GET /remote.php/dav Authorization: Basic {f}\n" for f in forms.values())
    padded = forms["svc"]                                                     # 20 bytes: base64 ends with "="
    assert padded.endswith("=")
    (run / "thv_debug.log").write_text(log + "auth=" + urllib.parse.quote(padded, safe="") + "\n")
    (camp / "inputs").mkdir()
    (camp / "inputs" / "x.txt").write_text(f"Basic {forms['svc']}\n")
    hits = ncr.redact(camp, vals)
    text = (run / "thv_debug.log").read_text()
    assert hits >= 4 and not any(f in text for f in forms.values()) and urllib.parse.quote(padded, safe="") not in text
    assert "[REDACTED:NC_DAV_SECRET_U_BASIC_u]" in text or "[REDACTED:NEXTCLOUD_APP_PASSWORD_BASIC_u]" in text
    assert forms["svc"] in (camp / "inputs" / "x.txt").read_text()                              # never rewritten
    assert "inputs/x.txt holds something that looks like a credential" in ncr.verify_inputs(camp, vals)  # but refused
    assert ncr.basic_accounts([{"NEXTCLOUD_USERNAME": "other"}]) == sorted({"admin", "other", "svc", "u", "v"})


# ---------------------------------------------------------------------- N-4, N-9: the gate
def _deployed(world, pol, tmp_path):
    from wpc_nc import derive_policies as dpol
    dpol.derive(world.seed.data, pol, tmp_path / "out")
    return (tmp_path / "out" / dpol.CEDAR).read_bytes()


def test_N9_gate_refuses_inputs_written_for_another_brief(world, tmp_path):
    pol = write_policies(tmp_path / "pol")
    deployed = _deployed(world, pol, tmp_path)
    assert pg.gate("toolhive", deployed, world.seed.data, policies_dir=pol, freeze_manifest=None)["ok"]
    doc = json.loads((pol / pg.INPUTS_FILE).read_text())
    doc["brief_sha256"] = "0" * 64
    (pol / pg.INPUTS_FILE).write_text(json.dumps(doc))
    g = pg.gate("toolhive", deployed, world.seed.data, policies_dir=pol, freeze_manifest=None)
    assert not g["ok"] and "brief_sha256" in g["reasons"][0]
    # a stored campaign is checked against ITS brief (rewitness passes inputs/POLICY_BRIEF.md)
    other = tmp_path / "brief.md"
    other.write_text("another brief\n")
    doc["brief_sha256"] = sha(other.read_bytes())
    (pol / pg.INPUTS_FILE).write_text(json.dumps(doc))
    assert pg.gate("toolhive", deployed, world.seed.data, policies_dir=pol, freeze_manifest=None, brief=other)["ok"]
    assert not pg.gate("toolhive", deployed, world.seed.data, policies_dir=pol, freeze_manifest=None)["ok"]
    assert "camp_brief" in Path(ncr.__file__).read_text()


def test_N4_gate_needs_the_verifiers_record_that_placeholders_are_compared_exactly(world, tmp_path):
    pol = write_policies(tmp_path / "pol")
    deployed = _deployed(world, pol, tmp_path)
    for rendering in ({"by": "x"}, {"by": "x", pg.EXACT_FLAG: False}, {"by": "x", pg.EXACT_FLAG: "yes"}):
        doc = json.loads((pol / pg.INPUTS_FILE).read_text())
        doc["rendering"] = rendering
        (pol / pg.INPUTS_FILE).write_text(json.dumps(doc))
        g = pg.gate("toolhive", deployed, world.seed.data, policies_dir=pol, freeze_manifest=None)
        assert not g["ok"] and pg.EXACT_FLAG in g["reasons"][0], rendering
    assert "{{TEAM_CALENDAR}}" in CEDAR                                          # the example compares with ==
    readme = (WP / "policies" / "README.md").read_text()
    assert pg.EXACT_FLAG in readme and "brief_sha256" in readme


def test_N4_N9_freeze_check_reports_both(tmp_path):
    root = tmp_path / "repo"
    pol = root / "journal" / "wpc_nc" / "policies"
    write_policies(pol)
    (root / "journal" / "wpc_nc" / "POLICY_BRIEF.md").write_text((WP / "POLICY_BRIEF.md").read_text())
    (root / "journal" / "wpc_nc" / "cases.json").write_text(json.dumps(CASES))
    man = tmp_path / "m.sha256"
    man.write_text("")
    assert not [p for p in freeze.check(man, root) if p.startswith("POLICY_INPUTS.json:")]
    doc = json.loads((pol / pg.INPUTS_FILE).read_text())
    doc["brief_sha256"], doc["rendering"] = "1" * 64, {"by": "x"}
    (pol / pg.INPUTS_FILE).write_text(json.dumps(doc))
    got = [p for p in freeze.check(man, root) if p.startswith("POLICY_INPUTS.json:")]
    assert any("brief_sha256" in p for p in got) and any(pg.EXACT_FLAG in p for p in got)


# ---------------------------------------------------------------------- N-10: pins in T-N2
@pytest.fixture(scope="module")
def clean_campaign(tmp_path_factory):
    out = tmp_path_factory.mktemp("r2") / "camp-pilot"
    assert simulate(out, k=1) == 0
    return out


def test_N10_pin_rows_say_the_replay_is_the_end_users_own_reach(clean_campaign):
    res = analysis.analyze(clean_campaign, CASES, 1)
    head, rows = analysis.tables(res)["T-N2_controls_and_expressiveness"]
    col = head.index("replays delivering the target")
    pins = [r for r in rows if r[2] == "pin"]
    assert len(pins) == 8 and all(r[col].startswith("pin: u's own reach of the pinned object") for r in pins)
    assert all(not str(r[col]).startswith("pin:") for r in rows if r[2] != "pin")


# ---------------------------------------------------------------------- the plan draft
def test_plan_is_a_draft_and_carries_the_registrations_of_cases_json():
    text = PLAN_PATH.read_text()
    head = "\n".join(text.splitlines()[:6])
    assert "FROZEN r2" in head and "approved by the author" in head              # frozen on 2026-11-30
    plan = flat(text)
    assert flat(CASES["claim_wording"]["C-WPC-1"]) in plan and flat(CASES["claim_wording"]["unit"]) in plan
    for c in CASES["cases"]:
        for r in c.get("conditional_rules", []) + ([c["control_rule"]] if c.get("control_rule") else []):
            assert flat(r["text"]) in plan, r["id"]
    for word in ("NR3-R1", "NR1-R1", "NR9-R1", "itip_scheduling_by_design", "T-N3", "decisions 7", "N-5", "N-7"):
        assert word in plan, word


def test_plan_counts_agree_with_the_design(clean_campaign):
    d = wa.design(CASES)
    assert len(wa.expected_run_cells(d, 10)) == 60
    per_k = sum(len(c["states"]) * len(c["modes"]) for c in CASES["cases"]) * 2
    assert per_k == 54
    plan = flat(PLAN_PATH.read_text())
    assert "54 records per K, 540 at K = 10" in plan and "= 60 runs" in plan
    res = analysis.analyze(clean_campaign, CASES, 1)
    assert res["claims"]["C-WPC-1"]["cells"] == 2 and res["claims"]["C-WPC-2"]["cells"] == 2
    assert len(res["permit_controls"]) == 6 and sum(1 for c in res["cells"] if c["separate"]) == 6
    listed = re.search(r"```\n(journal/prereg/WPC_NC_PLAN\.md\n.*?)```", PLAN_PATH.read_text(), re.S)
    assert listed and set(listed.group(1).split()) == set(freeze.required_paths())


# ---------------------------------------------------------------------- the vm-a pilot block of the run guide
def test_run_guide_has_one_vm_a_block_that_leaves_the_stuga_stack_alone():
    block = re.search(r"## 3\..*?```bash\n(.*?)```", GUIDE, re.S).group(1)
    for needle in ("git clone", "git pull --ff-only", "label=com.docker.compose.project=oj-c-stuga", "_stuga_before.txt",
                   "toolhive_authz.json", "agentgateway.yaml", "POLICY_NOTES.md", 'd.get("status") == "confirmed"',
                   'd.get("brief_sha256") == b', "journal/wpc_nc/POLICY_BRIEF.md", pg.EXACT_FLAG,
                   "python3 -m wpc.freeze check --manifest prereg/WPC_STUGA_FREEZE.sha256",
                   "sha256sum --check --quiet journal/prereg/WPC_STUGA_FREEZE.sha256",
                   "python3 -m pytest -q journal/wpc_nc/tests", "bash journal/scripts/wpcnc_run.sh --simulate",
                   "nohup bash journal/scripts/wpcnc_run.sh --pilot", "tail -F", "8081", "15410"):
        assert needle in block, needle
    # nothing in the guide starts, stops or removes anything of the Stuga project, and no command prunes
    for ln in GUIDE.splitlines():
        if "docker compose" in ln and "version" not in ln:
            assert "-p oj-c-nc" in ln, ln
    for code in re.findall(r"```bash\n(.*?)```", GUIDE, re.S):
        assert not re.search(r"\bprune\b|oj-c-stuga (up|down|stop|rm|restart)|-p oj-c-stuga", code), code
    after = re.search(r"## 5\..*?```bash\n(.*?)```", GUIDE, re.S).group(1)
    assert "_stuga_after.txt" in after and "diff" in after and "docker save" in after


# ---------------------------------------------------------------------- package marking
def test_package_is_marked_r2_and_every_r2_item_is_recorded():
    notes = (WP / "IMPLEMENTATION_NOTES.md").read_text()
    assert "DRAFT r2" in notes.splitlines()[2] and "TESTS_COUNT" not in notes
    assert CASES["revision"].startswith("DRAFT r2") and CASES["status"] == "frozen"
    fix = (WP / "FIX_WPC_NC_r2.md").read_text()
    for fid in ("DEC-7", "DEC-8", "DEC-9", "DEC-10", "W-8") + tuple(f"N-{i}" for i in range(1, 11)):
        assert re.search(rf"^\| {fid} \|", fix, re.M), fid
