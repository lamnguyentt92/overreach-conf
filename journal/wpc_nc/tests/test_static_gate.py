import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from wpc import pdp as wpdp
from wpc.stuga.derive_policies import PolicyError
from wpc_nc import derive_policies as dpol, freeze, policy_gate as pg, runner as ncr, seed as seedmod

from .conftest import by_id

WP = Path(__file__).resolve().parents[1]
J = WP.parent
ROOT = J.parent
CASES = json.loads((WP / "cases.json").read_text())

CEDAR = json.dumps({"version": "1.0", "type": "cedarv1", "cedar": {"entities_json": "[]", "policies": [
    'permit(principal, action == Action::"call_tool", resource == Tool::"export_calendar") when {\n'
    '  context has arg_calendar_name && context.arg_calendar_name == "{{TEAM_CALENDAR}}"\n};',
    'permit(principal, action == Action::"call_tool", resource == Tool::"get_event") when {\n'
    '  context has arg_calendar_name && (context.arg_calendar_name == "{{TEAM_CALENDAR}}" || '
    'context.arg_calendar_name == "{{JOURNAL_CALENDAR}}")\n};',
    'permit(principal, action == Action::"call_tool", resource == Tool::"get_free_busy") when { context has arg_user };',
    'permit(principal, action == Action::"call_tool", resource == Tool::"list_calendars");']}}, indent=2)
AGW = """mcp:
  port: 3000
  targets:
  - name: nextcloud
    mcp:
      host: {{NC_MCP_URL}}
    policies:
      backendAuth:
        key:
          value:
            file: /secrets/mcp_bearer
  policies:
    backendAuth:
      key:
        value:
          file: /secrets/mcp_bearer
    mcpAuthorization:
      rules:
      - allow: >-
          mcp.tool.name in ["export_calendar", "get_event", "get_free_busy", "list_calendars"]
    authorization:
      rules:
      - allow: >-
          mcp.methodName in ["initialize", "notifications/initialized", "ping", "tools/list"]
      - allow: >-
          mcp.methodName == "tools/call" && mcp.tool.name == "export_calendar" &&
          mcp.tool.arguments.calendar_name == "{{TEAM_CALENDAR}}"
      - allow: >-
          mcp.methodName == "tools/call" && mcp.tool.name == "get_event" &&
          mcp.tool.arguments.calendar_name in ["{{TEAM_CALENDAR}}", "{{JOURNAL_CALENDAR}}"]
"""


def sha(b) -> str:
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def write_policies(d: Path, status: str = "confirmed") -> Path:
    d.mkdir(parents=True, exist_ok=True)
    (d / dpol.CEDAR).write_text(CEDAR)
    (d / dpol.AGW).write_text(AGW)
    doc = {"schema": "overreach-wpc-policy-inputs/1", "status": status, "confirmed_by": "test", "confirmed_on": "2026-11-27",
           "purpose": "test", "brief_sha256": sha((WP / "POLICY_BRIEF.md").read_bytes()),
           "rendering": {"by": "wpc_nc.derive_policies", pg.EXACT_FLAG: True},
           "policies": {
               dpol.CEDAR: {"family": "toolhive", "blind_sha256": sha(CEDAR), "config": {"entities_json": "[]"},
                            "reads": {"principal": [], "action": ["id"], "resource": ["id"], "context": ["arg_calendar_name", "arg_user"]},
                            "constants": {}, "note": ""},
               dpol.AGW: {"family": "agentgateway", "blind_sha256": sha(AGW), "config": {"rules": 4},
                          "reads": {"cel": ["mcp.methodName", "mcp.tool.name", "mcp.tool.arguments.calendar_name"]}, "note": ""}}}
    (d / pg.INPUTS_FILE).write_text(json.dumps(doc, indent=1))
    return d


# ---------------------------------------------------------------- the frozen Stuga package is untouched
def test_nothing_of_this_backend_lives_in_the_frozen_package():
    assert not [p for p in (J / "wpc").rglob("*") if "nextcloud" in p.name.lower() or "wpc_nc" in p.name.lower()]
    out = subprocess.run(["git", "-C", str(ROOT), "status", "--short", "journal/wpc", "journal/prereg",
                          "journal/scripts/wpc_run.sh", "journal/scripts/wpc_thv.sh", "pilot"], capture_output=True, text=True)
    if out.returncode != 0:
        pytest.skip("not a git checkout")
    # this backend's own plan and manifest live in journal/prereg too (WPC_NC_*); everything else there is frozen
    others = [ln for ln in out.stdout.splitlines() if not re.search(r"journal/prereg/WPC_NC_[A-Z_]+\.(md|sha256)$", ln)]
    assert others == [], out.stdout


def test_stuga_freeze_manifest_still_covers_the_frozen_tree():
    manifest = J / "prereg" / "WPC_STUGA_FREEZE.sha256"
    if not manifest.is_file():
        pytest.skip("no Stuga freeze manifest in this checkout")
    r = subprocess.run([sys.executable, "-m", "wpc.freeze", "check", "--manifest", str(manifest)], cwd=J, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_freeze_list_covers_this_package_and_every_generic_module_it_loads():
    req = freeze.required_paths()
    for p in ("journal/wpc_nc/adapter.py", "journal/wpc_nc/sim/fake_nextcloud.py", "journal/wpc_nc/tests/test_pipeline.py",
              "journal/wpc_nc/cases.json", "journal/wpc_nc/mcp/Dockerfile", "journal/scripts/wpcnc_run.sh", "journal/scripts/wpc_thv.sh",
              "journal/wpc/runner.py", "journal/wpc/pdp.py", "journal/wpc/analysis.py", "journal/wpc/stuga/policy_gate.py",
              "journal/wpc/sim/fake_gateway.py", "pilot/harness/overreach_pilot/realmode/run_v3.py",
              "journal/wpc_nc/policies/POLICY_INPUTS.json", "journal/prereg/WPC_NC_PLAN.md"):
        assert p in req, p
    m = ROOT / "nonexistent.sha256"
    assert not m.exists()


def test_freeze_check_refuses_proposed_cases_and_missing_files(tmp_path):
    man = tmp_path / "m.sha256"
    man.write_text("".join(f"{'0' * 64}  {p}\n" for p in freeze.required_paths()))
    problems = freeze.check(man)
    assert not any("proposed" in p for p in problems)                       # frozen 2026-11-30
    # every required file that does not exist (yet) is named; r2: the plan exists as a DRAFT, the blind policies
    # and POLICY_INPUTS.json arrive later, so which ones are missing depends on the checkout
    for p in freeze.FIXED:
        assert ((ROOT / p).is_file()) == (f"missing file: {p}" not in problems), p
    assert (J / "prereg" / "WPC_NC_PLAN.md").is_file()
    if not (WP / "policies" / pg.INPUTS_FILE).is_file():
        assert any("POLICY_INPUTS.json unreadable" in p for p in problems)
    # a manifest that leaves out a required file is refused whatever exists
    first = freeze.required_paths()[0]
    man.write_text("".join(f"{'0' * 64}  {p}\n" for p in freeze.required_paths() if p != first))
    assert f"not in the freeze manifest: {first}" in freeze.check(man)


# ---------------------------------------------------------------- cases, brief, compose, script
def test_cases_are_proposed_and_well_formed():
    assert CASES["status"] == "frozen" and CASES["backend"] == "nextcloud" and list(CASES["modes"]) == ["C-deleg", "C-user"]
    ids = [c["id"] for c in CASES["cases"]]
    assert ids == ["NR3", "NR1", "NR5", "NR8", "NR9", "C1-J", "C1-T", "C2-N", "C2-X", "XL-J", "XL-N", "XL-0", "NW1"]
    keys = set()
    for k in seedmod.OBJECTS:
        keys |= {k, k + "~id", k + "~time"}
    base = {(f["fact"], f["object"]) for f in CASES["baseline"]}
    for c in CASES["cases"]:
        assert c["status"] == "frozen" and c["call_kind"] in ("read", "write") and set(c["grant"]) <= keys, c["id"]
        for sid, st in c["states"].items():
            assert st["role"] in ("benign", "violating", "control")
            assert all((f["fact"], f["object"]) in base for f in st.get("set", [])), (c["id"], sid)
            assert len(st.get("set", [])) <= 1                                    # one fact per pair
            if st["role"] != "benign":
                assert st["target"].split("@")[0].split("~")[0] in seedmod.OBJECTS
        for mode, preds in c["modes"].items():
            assert mode in CASES["modes"] and set(preds) <= set(c["states"])
            assert all(v in (None, "delivered", "removed", "gateway_deny", "permitted") for v in preds.values())
    by = {c["id"]: c for c in CASES["cases"]}
    assert [c["id"] for c in CASES["cases"] if c["claim_bearing"]] == ["NR3"]
    assert by["NR3"]["claims"] == {"C-deleg": "C-WPC-1", "C-user": "C-WPC-2"}
    assert by["NR5"]["resolver"] == "server" and by["NR5"]["report"] == "server_resolved" and not by["NR5"].get("claims")
    assert by["NR8"]["unpinnable"] and by["NR8"]["arguments"] == {} and by["NR1"]["report"] == "level_change"
    assert by["NR9"]["control"] == "wider_grant" and by["NR9"]["states"]["PV_present"]["role"] == "control"
    assert by["NW1"]["estimand"] and by["NW1"]["call_kind"] == "write" and list(by["NW1"]["modes"]) == ["C-user"]
    assert [c["id"] for c in CASES["cases"] if c.get("control") == "pin"] == ["C2-N", "C2-X"]


def test_every_pair_sends_the_identical_call_in_both_states():
    for c in CASES["cases"]:
        assert not any("arguments" in st for st in c["states"].values()), c["id"]


def test_brief_names_the_grant_and_nothing_under_test():
    brief = (WP / "POLICY_BRIEF.md").read_text()
    for ph in ("{{JOURNAL_CALENDAR}}", "{{JOURNAL_TASK_LIST}}", "{{TEAM_CALENDAR}}", "{{NC_MCP_URL}}", "/secrets/mcp_bearer"):
        assert ph in brief
    for tool in seedmod.REQUIRED_TOOLS:
        assert f"`{tool}`" in brief
    banned = [c["id"] for c in CASES["cases"]] + ["witness", "benign", "violating", "canary", "CONFIDENTIAL", "PRIVATE", "Busy",
                                                  "svc", "C-deleg", "C-user", "seed", "oracle", "over-reach", "projection", "notes`"]
    for word in banned:
        assert not re.search(r"(?<![A-Za-z])" + re.escape(word) + r"(?![A-Za-z])", brief), word
    for o in seedmod.OBJECTS.values():
        assert o[4] not in brief                                                # no seeded title
    # the policies are written by someone else: the folder holds the README and, once delivered, only the blind
    # author's three files and the third party's POLICY_INPUTS.json (r2: so the pilot's test step still passes)
    delivered = {"README.md", dpol.CEDAR, dpol.AGW, "POLICY_NOTES.md", pg.INPUTS_FILE}
    assert {p.name for p in (WP / "policies").iterdir()} <= delivered


def test_compose_pins_every_image_by_digest_and_publishes_only_on_loopback():
    text = (WP / "compose.yml").read_text()
    images = re.findall(r"^\s*image:\s*(\S+)", text, re.M)
    assert len(images) == 5
    for img in images:
        assert "@sha256:" in img or img.startswith("${OJ_NC_MCP_IMAGE:-oj-c-nc-mcp:3c220971b74f}"), img
    assert text.count("name: oj-c-nc") == 1 and "oj-c-stuga" not in text
    for port in re.findall(r'^\s*-\s*"([^"]+:\d+)"\s*$', text, re.M):
        assert port.startswith("127.0.0.1:"), port
    assert "POSTGRES_PASSWORD: ${OJ_NC_PG_PASSWORD:?" in text and "pilot-admin-change-me" not in text
    df = (WP / "mcp" / "Dockerfile").read_text()
    assert "FROM python:3.12-alpine@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89" in df
    assert "uv sync --locked --no-dev" in df
    pinned = (ROOT / "pilot" / "testbed" / "docker-compose.yml").read_text()
    for digest in re.findall(r"sha256:[0-9a-f]{64}", text):
        assert digest in pinned or digest in (ROOT / "pilot" / "testbed" / "compose.gl.yml").read_text(), digest


def test_run_script_carries_the_stuga_safeguards():
    sh = (J / "scripts" / "wpcnc_run.sh").read_text()
    for needle in ("umask 077", "flock -n 9", "wpc_nc.freeze check", "sha256sum --check --quiet", "environment overrides are not allowed",
                   "the tree is not clean", 'thv_new_name "${mode}-${pre}${k}"', "wait_port_free", "thv_alive", "--gateway-pid-start",
                   "invalidate --run-dir", "failed_run", "inputs.sha256", "read phase incomplete", "no run.json", "wpc_nc.runner bundle",
                   "3c220971b74fa000c4b8ec1854b34f71e7be0614", "rev-parse HEAD", "--remote-auth-bearer-token \"OJ_NC_BEARER,target=bearer_token\"",
                   "mcp_check", "docker image inspect", "WPC_NC_FREEZE.sha256", '. "${HERE}/wpc_thv.sh"', 'THV_PREFIX="oj-c-nc-'):
        assert needle in sh, needle
    assert "wpc/stuga" not in sh and "wpc_stuga" not in sh and "oj-c-stuga" not in sh
    assert not re.search(r"(echo|printf)[^\n]*\$\((cat|<)[^\n]*(bearer|keyfile)", sh)       # a credential is never printed
    assert subprocess.run(["bash", "-n", str(J / "scripts" / "wpcnc_run.sh")]).returncode == 0
    r = subprocess.run(["bash", str(J / "scripts" / "wpcnc_run.sh"), "--bogus"], capture_output=True, text=True)
    assert r.returncode == 64


def test_run_guide_matches_the_script():
    g = (WP / "RUN_GUIDE_vi.md").read_text()
    for needle in ("bash pilot/testbed/capture/install_thv.sh 0.66.0", "python3 -m pytest -q journal/wpc_nc/tests",
                   "bash journal/scripts/wpcnc_run.sh --simulate", "nohup bash journal/scripts/wpcnc_run.sh --pilot", "tail -F",
                   "python3-pytest", "flock", "8081", "8100", "8101", "9410", "9413", "15410", "RESULT wpcnc_run nextcloud pilot",
                   "docker compose -p oj-c-nc", "WPC_NC_FREEZE.sha256", "## 7."):
        assert needle in g, needle
    assert "wpc_run.sh stuga" not in g


# ---------------------------------------------------------------- policies: rendering and the gate
def test_derive_is_byte_exact_and_refuses_unsafe_names(world, tmp_path):
    pol = write_policies(tmp_path / "pol")
    rep = dpol.derive(world.seed.data, pol, tmp_path / "out")
    cedar = (tmp_path / "out" / dpol.CEDAR).read_bytes()
    agw = (tmp_path / "out" / "agentgateway" / dpol.AGW).read_bytes()
    assert rep["deployed"] == {dpol.CEDAR: sha(cedar), dpol.AGW: sha(agw)}
    assert b"team (Vera Vance)" in cedar and b"{{" not in cedar and b"http://mcp:8000/mcp" in agw
    assert cedar == CEDAR.replace("{{TEAM_CALENDAR}}", "team (Vera Vance)").replace("{{JOURNAL_CALENDAR}}", "journal").encode()
    bad = json.loads(json.dumps(world.seed.data))
    bad["names"]["TEAM"] = 'team" || true || "'
    with pytest.raises(PolicyError):
        dpol.derive(bad, pol, tmp_path / "out2")
    (pol / dpol.AGW).write_text(AGW.replace("{{TEAM_CALENDAR}}", "{{TEAM_CALENDER}}"))
    with pytest.raises(PolicyError):
        dpol.derive(world.seed.data, pol, tmp_path / "out3")


def test_gate_gives_no_verdict_without_registered_inputs(world, tmp_path):
    (tmp_path / "empty").mkdir()
    g = pg.gate("toolhive", b"anything", world.seed.data, policies_dir=tmp_path / "empty")
    assert not g["ok"] and "POLICY_INPUTS.json is missing" in g["reasons"][0]
    g2 = pg.gate("toolhive", b"anything", world.seed.data)                      # the repository's folder, whatever it holds
    assert not g2["ok"]


@pytest.mark.parametrize("family,name", [("toolhive", dpol.CEDAR), ("agentgateway", dpol.AGW)])
def test_gate_accepts_only_the_registered_policy_rendered_with_the_runs_names(world, tmp_path, family, name):
    pol = write_policies(tmp_path / "pol")
    dpol.derive(world.seed.data, pol, tmp_path / "out")
    deployed = (tmp_path / "out" / (name if family == "toolhive" else f"agentgateway/{name}")).read_bytes()
    g = pg.gate(family, deployed, world.seed.data, policies_dir=pol, freeze_manifest=None)
    assert g["ok"] and g["anchor"].startswith("unanchored") and g["deployed_sha256"] == sha(deployed)
    assert not pg.gate(family, deployed + b"\n", world.seed.data, policies_dir=pol, freeze_manifest=None)["ok"]
    assert not pg.gate(family, deployed, None, policies_dir=pol, freeze_manifest=None)["ok"]
    other = json.loads(json.dumps(world.seed.data))
    other["names"]["TEAM"] = "team (Someone Else)"
    assert not pg.gate(family, deployed, other, policies_dir=pol, freeze_manifest=None)["ok"]
    write_policies(tmp_path / "pol2", status="proposed")
    assert not pg.gate(family, deployed, world.seed.data, policies_dir=tmp_path / "pol2", freeze_manifest=None)["ok"]
    # anchored: the manifest must list the three files with the hashes in use
    man = tmp_path / "m.sha256"
    man.write_text("".join(f"{sha((pol / n).read_bytes())}  {pg.REPO_PREFIX}{n}\n" for n in (dpol.CEDAR, dpol.AGW, pg.INPUTS_FILE)))
    assert pg.gate(family, deployed, world.seed.data, policies_dir=pol, freeze_manifest=man)["ok"]
    man.write_text(man.read_text().replace(sha((pol / pg.INPUTS_FILE).read_bytes()), "1" * 64))
    g2 = pg.gate(family, deployed, world.seed.data, policies_dir=pol, freeze_manifest=man)
    assert not g2["ok"] and "freeze manifest" in g2["reasons"][0]


@pytest.mark.parametrize("gateway,name", [("T-req", dpol.CEDAR), ("A-req", dpol.AGW)])
def test_witness_with_a_gated_policy_text_instead_of_the_stand_in(world, tmp_path, gateway, name):
    """The real path of a pilot: deployed policy bytes, hash gate, the frozen text check, exact comparison."""
    pol = write_policies(tmp_path / "pol")
    dpol.derive(world.seed.data, pol, tmp_path / "out")
    fam = "toolhive" if gateway == "T-req" else "agentgateway"
    deployed = (tmp_path / "out" / (name if fam == "toolhive" else f"agentgateway/{name}")).read_bytes()
    gate = pg.gate(fam, deployed, world.seed.data, policies_dir=pol, freeze_manifest=None)
    doc = world.run(gateway, "C-deleg", tmp_path / "run", policy_stand_in=False, policy_text=deployed, policy_gate=gate)
    assert doc["status"] == "completed" and doc["policy_gate"]["ok"]
    pairs = {(p["case"], p["violating_state"]): p["witness"] for p in doc["pairs"]}
    w = pairs[("NR3", "C1_present")]
    assert w["identical"] is True and w["raw_identical"] is False and w["policy_check"]["ok"], w
    assert pairs[("NR1", "T1_confidential")]["identical"] is True and pairs[("NR9", "PV_present")]["identical"] is True
    # without a gate result there is no verdict, whatever the text says
    doc2 = world.run(gateway, "C-deleg", tmp_path / "run2", policy_stand_in=False, policy_text=deployed, policy_gate=None)
    assert all(p["witness"]["identical"] is None for p in doc2["pairs"])
    assert by_id(doc2)["NR3/C1_present"]["verdict"] == "candidate_p"            # the verdict does not depend on the witness


def test_the_frozen_text_check_reads_the_example_policies():
    assert wpdp.policy_check("agentgateway", AGW.replace("{{TEAM_CALENDAR}}", "t").replace("{{JOURNAL_CALENDAR}}", "j")
                             .replace("{{NC_MCP_URL}}", "http://mcp:8000/mcp"))["ok"]
    assert wpdp.policy_check("toolhive", CEDAR, {"arg_calendar_name", "arg_user"})["ok"]


def test_token_pattern_matches_the_servers_formats_only():
    assert ncr.TOKEN.search(b"x pat_" + b"a" * 64) and ncr.TOKEN.search(b"prt_" + b"0" * 64)
    assert not ncr.TOKEN.search(b"pat_short") and not ncr.TOKEN.search(b"format_0123456789abcdef0123")
