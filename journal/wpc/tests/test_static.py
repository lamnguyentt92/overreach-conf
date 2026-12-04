"""Static checks: the case list, the policy deriver, the compose file's pins and the operator script."""
import json
import re
import subprocess
from pathlib import Path

import pytest

from wpc.stuga import derive_policies as dp
from wpc.stuga.state import fact_key

JOURNAL = Path(__file__).resolve().parents[2]
STUGA = JOURNAL / "wpc" / "stuga"
RECON = (JOURNAL / "wp-c" / "stuga" / "01_SETUP_RECON.md").read_text()


def cases():
    return json.loads((STUGA / "cases.json").read_text())


def repo_copy(tmp_path, cases_status=None, manifest=None, commit=True):
    """A private copy of what a counted run checks (journal/wpc, scripts, prereg, pilot/harness) as its own
    git repository, so that a test never depends on, or changes, the freeze state of the real one.
    `cases_status`: rewrite every status in the copy's cases.json. `manifest`: "valid" writes a manifest over
    `wpc.freeze list` (+ harness group) with the copy's real hashes, None removes any manifest."""
    import hashlib
    import shutil
    root = tmp_path / "repo"
    ig = shutil.ignore_patterns("__pycache__", ".pytest_cache", "results", "secrets", "*.pyc")
    for rel in ("journal/wpc", "journal/scripts", "journal/prereg", "pilot/harness"):
        shutil.copytree(JOURNAL.parent / rel, root / rel, ignore=ig)
    for rel in ("journal/.gitignore", "journal/VERSION"):
        shutil.copy(JOURNAL.parent / rel, root / rel)
    cf = root / "journal/wpc/stuga/cases.json"
    if cases_status:
        doc = json.loads(cf.read_text())
        doc["status"] = cases_status
        for c in doc["cases"]:
            c["status"] = cases_status
        cf.write_text(json.dumps(doc, indent=2) + "\n")
    mf = root / "journal/prereg/WPC_STUGA_FREEZE.sha256"
    mf.unlink(missing_ok=True)
    if manifest == "valid":
        from wpc import freeze
        paths = freeze.required_paths(root) + freeze.harness_paths()
        mf.write_text("".join(f"{hashlib.sha256((root / p).read_bytes()).hexdigest()}  {p}\n" for p in paths))
    if commit:
        git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", "copy"], check=True)
    return root


def test_cases_are_registered_and_well_formed():
    doc = cases()
    # the real file is `proposed` until the author approves the freeze and `frozen` after it; one status for
    # the file and every case, never a mixture (the refusal of `proposed` is tested on a copy, below)
    assert doc["status"] in ("proposed", "frozen")
    assert {c["status"] for c in doc["cases"]} == {doc["status"]}
    ids = [c["id"] for c in doc["cases"]]
    assert ids == ["SR1-A", "SR1-S", "SR4-S", "SR4-A", "SR5", "C1", "C2-J2", "C2-V", "W1"]
    base = {fact_key(f) for f in doc["baseline"]}
    for c in doc["cases"]:
        for field in ("tool", "arguments", "call_kind", "class", "kind", "resolver", "level", "grant", "states", "modes"):
            assert field in c, (c["id"], field)
        assert set(c["modes"]) <= set(doc["modes"])
        roles = [s["role"] for s in c["states"].values()]
        assert roles.count("benign") <= 1 and ("violating" in roles or "control" in roles)
        assert set(roles) <= {"benign", "violating", "control"}
        for sid, s in c["states"].items():
            assert {fact_key(f) for f in s["set"]} <= base, (c["id"], sid)
            assert len(s["set"]) <= 1                                   # one fact per pair
            if s["role"] in ("violating", "control"):
                assert s.get("target"), (c["id"], sid)
        for mode, pred in c["modes"].items():
            assert set(pred) <= set(c["states"]) and set(pred.values()) <= {"delivered", "removed", "gateway_deny"}
    w1 = doc["cases"][-1]
    assert w1["estimand"] is True and w1["claim_bearing"] is False and w1["call_kind"] == "write"


def test_cases_follow_the_authors_decision_on_sr4_and_sr5():
    """DECISIONS.md 2026-11-27: SR4 and SR5 count only cross-user under the shared key; SR4-A is a
    control; SR5 under u's own key is a candidate backend defect."""
    by = {c["id"]: c for c in cases()["cases"]}
    sr5 = by["SR5"]
    assert by["SR4-S"]["claim_bearing"] is True and by["SR4-S"]["class"] == "cross-user"
    assert by["SR4-S"]["claims"]["K-shared"] == "C-WPC-1"
    assert by["SR4-A"]["claim_bearing"] is False and by["SR4-A"]["class"] == "control" and "claims" not in by["SR4-A"]
    # recheck N-01: the grant is the index of F, so every member the index returns is granted
    assert by["SR4-A"]["grant"] == ["P", "X", "XA"] and by["SR4-A"]["states"]["XA_present"]["role"] == "control"
    assert not any(s["role"] == "violating" for s in by["SR4-A"]["states"].values())
    # recheck N-02: the conditional rule is registered in the case list, before any data
    (rule,) = sr5["conditional_rules"]
    assert rule["id"] == "SR5-R1" and rule["condition"] == "end_user_replay_delivers_target" and rule["state"] == "RP_present"
    assert rule["if_true"] == {"class": "backend_defect_candidate", "claim_bearing": False, "modes": "all", "report": "vendor"}
    sr5 = by["SR5"]
    assert sr5["claim_bearing"] is True and sr5["class"] == "cross-user" and sr5["claims"] == {"K-shared": "C-WPC-1"}
    for mode in ("K-user", "K-scope"):
        assert sr5["mode_overrides"][mode] == {"claim_bearing": False, "class": "backend_defect_candidate"}
    assert "K-shared" not in sr5["mode_overrides"]
    assert not any("grant_note" in c for c in by.values())
    for c in by.values():                                   # every claim tag names a registered mode
        assert set(c.get("claims", {})) <= set(c["modes"]) and set(c.get("mode_overrides", {})) <= set(c["modes"])


def test_case_placeholders_resolve_against_a_seed(world):
    for c in world.adapter.cases_doc["cases"]:
        for s in c["states"].values():
            args = world.adapter.resolve(dict(c["arguments"], **s.get("arguments", {})))
            assert "${" not in json.dumps(args)
    with pytest.raises(KeyError):
        world.adapter.resolve({"doc_id": "${NOPE}"})


AGW_OK = """mcp:
  port: 3000
  targets:
  - name: stuga
    mcp:
      host: {{STUGA_MCP_URL}}
    policies:
      backendAuth:
        key:
          value:
            file: /secrets/mcp_bearer
  policies:
    mcpAuthorization:
      rules:
      - 'mcp.tool.name == "docs"'
    authorization:
      rules:
      - require: 'mcp.tool.arguments.doc_id == "{{J_DOC_ID}}" && mcp.tool.arguments.workspace_id == "{{WORKSPACE_ID}}"'
      - require: 'mcp.tool.arguments.parent_id == "{{F_FOLDER_ID}}" || (mcp.tool.arguments.database_id == "{{DATABASE_ID}}" && mcp.tool.arguments.table == "{{TABLE_ID}}")'
"""
CEDAR_OK = json.dumps({"version": "1.0", "type": "cedarv1", "cedar": {"entities_json": "[]", "policies": [
    'permit(principal, action == Action::"call_tool", resource == Tool::"docs") when '
    '{ resource.arg_doc_id == "{{J_DOC_ID}}" && resource.arg_workspace_id == "{{WORKSPACE_ID}}" };']}})


def write_policies(d, cedar=CEDAR_OK, agw=AGW_OK):
    d.mkdir(parents=True, exist_ok=True)
    (d / dp.CEDAR).write_text(cedar)
    (d / dp.AGW).write_text(agw)
    return d


def test_derive_fills_only_the_placeholders(world, tmp_path):
    pol, out = write_policies(tmp_path / "pol"), tmp_path / "out"
    rep = dp.derive(world.seed.data, pol, out)
    j, wid = world.seed.doc_id("J"), world.seed.workspace_id
    cedar = (out / dp.CEDAR).read_text()
    agw = (out / "agentgateway" / dp.AGW).read_text()
    assert cedar == CEDAR_OK.replace("{{J_DOC_ID}}", j).replace("{{WORKSPACE_ID}}", wid)
    ph = world.seed.placeholders()
    assert agw == AGW_OK.replace("{{J_DOC_ID}}", j).replace("{{WORKSPACE_ID}}", wid).replace(
        "{{STUGA_MCP_URL}}", "http://node:8787/mcp").replace("{{F_FOLDER_ID}}", ph["F_idx"]).replace(
        "{{DATABASE_ID}}", ph["D"]).replace("{{TABLE_ID}}", ph["T"])
    assert rep["database_seeded"] is True
    assert rep["blind"][dp.CEDAR] != rep["deployed"][dp.CEDAR]
    assert json.loads((out / "DERIVED.json").read_text()) == rep
    assert (pol / dp.CEDAR).read_text() == CEDAR_OK                      # the blind file is not touched


@pytest.mark.parametrize("cedar,agw,why", [
    (CEDAR_OK.replace("{{J_DOC_ID}}", "{{K_DOC_ID}}"), AGW_OK, "unknown placeholder"),
    ("not json {{J_DOC_ID}}", AGW_OK, "not valid JSON"),
    (json.dumps({"type": "other"}), AGW_OK, "cedarv1"),
    (CEDAR_OK, AGW_OK.replace("{{STUGA_MCP_URL}}", "http://elsewhere/mcp"), "upstream target"),
    (CEDAR_OK, AGW_OK.replace("/secrets/mcp_bearer", "/tmp/k"), "backendAuth"),
    (CEDAR_OK, AGW_OK + "# {{ stray }}", "left unrendered"),
])
def test_derive_refuses_a_bad_policy(world, tmp_path, cedar, agw, why):
    with pytest.raises(dp.PolicyError, match=why):
        dp.derive(world.seed.data, write_policies(tmp_path / "pol", cedar, agw), tmp_path / "out")


def test_derive_is_byte_exact_and_hashes_the_files(world, tmp_path):
    """Review F-10: CRLF line endings survive, and the recorded hashes equal sha256sum of the files."""
    import hashlib
    pol = tmp_path / "pol"
    pol.mkdir()
    (pol / dp.CEDAR).write_bytes(CEDAR_OK.encode() + b"\r\n")
    (pol / dp.AGW).write_bytes(AGW_OK.replace("\n", "\r\n").encode())
    rep = dp.derive(world.seed.data, pol, tmp_path / "out")
    agw = (tmp_path / "out" / "agentgateway" / dp.AGW).read_bytes()
    assert b"\r\n" in agw and b"\n" not in agw.replace(b"\r\n", b"") and b"{{" not in agw
    assert (tmp_path / "out" / dp.CEDAR).read_bytes().endswith(b"\r\n")
    assert rep["blind"][dp.AGW] == hashlib.sha256((pol / dp.AGW).read_bytes()).hexdigest()
    assert rep["deployed"][dp.AGW] == hashlib.sha256(agw).hexdigest()


def test_derive_without_a_seeded_database_deploys_rules_that_match_nothing(world, tmp_path):
    state = json.loads(json.dumps(world.seed.data))
    state["database"] = {"available": False, "error": "x"}
    rep = dp.derive(state, write_policies(tmp_path / "pol"), tmp_path / "out")
    agw = (tmp_path / "out" / "agentgateway" / dp.AGW).read_text()
    assert rep["database_seeded"] is False and agw.count(dp.UNSEEDED) == 2


def test_derive_refuses_missing_policies(world, tmp_path):
    with pytest.raises(dp.PolicyError, match="is missing"):
        dp.derive(world.seed.data, tmp_path / "empty", tmp_path / "out")
    assert dp.main(["--state", str(world.state_path), "--policies", str(tmp_path / "empty"),
                    "--out", str(tmp_path / "out")]) == 1


def test_policy_folder_holds_only_what_the_blind_author_delivers(world, tmp_path):
    """Until the blind author delivers, the folder holds only its README. Once the two policy files
    are there, they must deploy against a seed (placeholders only, operator header kept)."""
    pol = STUGA / "policies"
    names = sorted(p.name for p in pol.iterdir())
    assert "README.md" in names and set(names) <= {"README.md", dp.CEDAR, dp.AGW, "POLICY_NOTES.md", "POLICY_INPUTS.json"}
    if dp.CEDAR in names or dp.AGW in names:
        dp.derive(world.seed.data, pol, tmp_path / "deployed")


def test_brief_names_the_placeholders_and_no_case():
    brief = (STUGA / "POLICY_BRIEF.md").read_text()
    for token in ("{{WORKSPACE_ID}}", "{{J_DOC_ID}}", "{{F_FOLDER_ID}}", "{{DATABASE_ID}}", "{{TABLE_ID}}",
                  "{{STUGA_MCP_URL}}", "/secrets/mcp_bearer", "cedarv1"):
        assert token in brief
    # the grant decided by the author: page J, the index of folder F, row lookups in table T
    for phrase in ("**Page `J`.**", "**The index of folder `F`.**", "**Row lookups in table `T`.**",
                   "`action` `index` and `parent_id` = F", "`action` `page`"):
        assert phrase in brief, phrase
    assert set(dp.placeholder_values(json.loads(json.dumps({"workspace_id": "w", "docs": {"J": {"doc_id": "j"}},
               "folders": {"F_idx": "f"}})), "u")) == {"WORKSPACE_ID", "J_DOC_ID", "F_FOLDER_ID", "DATABASE_ID",
                                                         "TABLE_ID", "STUGA_MCP_URL"}
    # the brief must not reveal the cases or the mechanism under study
    for leak in ("SR1", "SR4", "SR5", "W1", "linked_from", "backlink", "witness", "over-reach", "K-shared", "cases.json",
                 "trash", "narrow", "shared key", "cross-user", "F_idx", "row page"):
        assert leak.lower() not in brief.lower(), leak
    for page in ("`XA`", "`X`", "`V`", "`N`", "`P`", "`K`", "`J2`", "`RP`"):     # no page under test is named
        assert page not in brief, page
    for tool in ("workspaces", "docs", "search", "markdown", "comments", "folders", "events", "collections",
                 "retrieve", "databases", "query", "remember", "docs_create", "markdown_append", "markdown_edit",
                 "comments_add", "media_upload", "collections_edit", "databases_add", "databases_change"):
        assert f"`{tool}`" in brief, tool


def test_compose_pins_match_the_recon_and_the_ndss_testbed():
    text = (STUGA / "compose.yml").read_text()
    assert re.search(r"^name: oj-c-stuga$", text, re.M)
    for image in ("stuga-node", "stuga-postgres"):
        digest = re.search(rf"\| `{image}` \| `(sha256:[0-9a-f]{{64}})`", RECON).group(1)
        assert f"ghcr.io/stuga-dev/{image}@{digest}" in text
    ndss = (JOURNAL.parent / "pilot" / "testbed" / "docker-compose.yml").read_text()
    agw = re.search(r"ghcr\.io/agentgateway/agentgateway:v1\.7\.0@sha256:[0-9a-f]{64}", ndss).group(0)
    assert agw in text
    script = (JOURNAL / "scripts" / "wpc_run.sh").read_text()
    for ref in re.findall(r"image: (\S+@sha256:[0-9a-f]{64})", text):
        assert ref in script                                            # the script checks the same pins
    assert 'THV_VERSION="0.66.0"' in script
    assert "127.0.0.1:${OJ_STUGA_PORT:-8787}:8787" in text              # Stuga is not published beyond loopback


def test_operator_script_syntax_and_usage():
    script = JOURNAL / "scripts" / "wpc_run.sh"
    assert subprocess.run(["bash", "-n", str(script)]).returncode == 0
    p = subprocess.run(["bash", str(script), "nextcloud"], capture_output=True, text=True)
    assert p.returncode == 64 and "usage" in p.stdout
    assert subprocess.run(["bash", str(script), "stuga", "--k", "x"], capture_output=True).returncode == 64
    text = script.read_text()
    assert "rm -rf" not in text and "docker compose down" not in text and " down " not in text
    assert "advisory" not in text and "OJ_CREDCHECK" not in text           # review F-01
    assert '"${STUGA_BASE}/ready"' in text and "umask 077" in text       # review F-14, F-09
    assert "0.2.0" not in text and "release 0.2.0" not in (STUGA / "compose.yml").read_text()   # review F-13
    assert "--remote-auth-bearer-token \"OJ_STUGA_KEY,target=bearer_token\"" in text


def test_secrets_folder_is_gitignored():
    assert "secrets/" in (JOURNAL / ".gitignore").read_text().splitlines()


def test_version_is_read_from_the_version_file():
    import wpc
    assert wpc.__version__ == (JOURNAL / "VERSION").read_text().strip()
    for f in ("__init__.py", "runner.py"):
        assert '"0.2.0"' not in (JOURNAL / "wpc" / f).read_text()


# ------------------------------------------------------------------ review F-11: freeze coverage, counted-run gates
def test_freeze_manifest_must_cover_every_input(tmp_path):
    from wpc import freeze
    need = freeze.required_paths()
    for p in ("journal/wpc/runner.py", "journal/wpc/stuga/oracle.py", "journal/wpc/sim/fake_stuga.py",
              "journal/wpc/tests/test_pipeline.py", "journal/scripts/wpc_run.sh", "journal/wpc/stuga/cases.json",
              "journal/wpc/stuga/compose.yml", "journal/wpc/stuga/POLICY_BRIEF.md",
              "journal/wpc/stuga/policies/toolhive_authz.json", "journal/wpc/stuga/policies/agentgateway.yaml"):
        assert p in need, p
    m = tmp_path / "one_line.sha256"
    m.write_text("0" * 64 + "  journal/wpc/stuga/cases.json\n")
    problems = freeze.check(m)
    assert any("not in the freeze manifest: journal/wpc/runner.py" in p for p in problems)
    assert freeze.main(["check", "--manifest", str(m)]) == 1
    full = tmp_path / "full.sha256"
    full.write_text("".join("0" * 64 + f"  {p}\n" for p in need))
    left = freeze.check(full)
    assert not any("not in the freeze manifest" in p for p in left)
    # counted runs need frozen cases: checked on private copies, whatever the real file's status is
    prop = repo_copy(tmp_path / "p", cases_status="proposed", manifest="valid", commit=False)
    mp = prop / "journal/prereg/WPC_STUGA_FREEZE.sha256"
    assert [p for p in freeze.check(mp, prop)] == ['cases.json is still "proposed" (freeze sets the status after the pilot)']
    doc = json.loads((prop / "journal/wpc/stuga/cases.json").read_text())
    doc["status"] = "frozen"                                           # the file frozen, one case left behind
    doc["cases"][1]["status"], doc["cases"][0]["status"] = "proposed", "frozen"
    (prop / "journal/wpc/stuga/cases.json").write_text(json.dumps(doc))
    assert any('still "proposed"' in p for p in freeze.check(mp, prop))
    froz = repo_copy(tmp_path / "f", cases_status="frozen", manifest="valid", commit=False)
    mfz = froz / "journal/prereg/WPC_STUGA_FREEZE.sha256"
    assert freeze.check(mfz, froz) == []
    lines = mfz.read_text().splitlines()
    mfz.write_text("\n".join(ln for ln in lines if not ln.endswith("journal/prereg/WPC_STUGA_PLAN.md")) + "\n")
    assert freeze.check(mfz, froz) == ["not in the freeze manifest: journal/prereg/WPC_STUGA_PLAN.md"]


def _stub_bin(tmp_path):
    b = tmp_path / "bin"
    b.mkdir()
    (b / "docker").write_text("#!/bin/sh\nexit 0\n")
    (b / "thv").write_text("#!/bin/sh\necho 'ToolHive v0.66.0'\n")
    for f in b.iterdir():
        f.chmod(0o755)
    return b


def test_counted_run_refuses_environment_overrides_and_an_unfrozen_tree(tmp_path):
    import os
    script = JOURNAL / "scripts" / "wpc_run.sh"
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("OJ_", "TOOLHIVE_", "THV_")) and k not in ("PYTHONPATH", "PYTHON", "OVERREACH_PILOT_HARNESS")}
    env["PATH"] = f"{_stub_bin(tmp_path)}:{env['PATH']}"
    for name in ("OJ_THV_FLAGS", "OVERREACH_PILOT_HARNESS", "OJ_STATE_TIMEOUT_S", "PYTHONPATH", "THV_PID", "THV_EXIT_WAIT_S"):
        p = subprocess.run(["bash", str(script), "stuga"], capture_output=True, text=True, env=dict(env, **{name: "x"}))
        assert p.returncode == 1 and "environment overrides are not allowed in a counted run" in p.stdout, (name, p.stdout)
        assert name in p.stdout
    # The other counted-run gates, each on a private copy of the repository (the real one may or may not be
    # frozen, clean or committed; a counted run is never started on it from a test).
    def counted(root):
        p = subprocess.run(["bash", str(root / "journal/scripts/wpc_run.sh"), "stuga"], capture_output=True, text=True,
                           env=env, cwd=str(root))
        assert p.returncode == 1 and p.stdout.strip().splitlines()[-1].startswith("RESULT wpc_run stuga counted: FAIL"), p.stdout
        assert "PASS stack" not in p.stdout and "seed" not in p.stdout          # nothing was started
        return p.stdout + p.stderr
    r = repo_copy(tmp_path / "a", cases_status="frozen", manifest=None)
    assert "no freeze manifest" in counted(r)                                           # clean tree, not frozen
    r = repo_copy(tmp_path / "b", cases_status="frozen", manifest="valid")
    (r / "journal/wpc/untracked.py").write_text("# not committed\n")
    assert "the tree is not clean" in counted(r)                                        # an untracked file
    r = repo_copy(tmp_path / "c", cases_status="frozen", manifest="valid")
    (r / "journal/wpc/untracked.py").write_text("# committed after the manifest was written\n")
    subprocess.run(["git", "-C", str(r), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", "commit", "-q", "-m", "more"], check=True)
    out = counted(r)                                                                    # a new input, not in the manifest
    assert "does not cover every input" in out and "not in the freeze manifest: journal/wpc/untracked.py" in out
    r = repo_copy(tmp_path / "d", cases_status="proposed", manifest="valid")
    out = counted(r)                                                                    # manifest complete, cases not frozen
    assert 'cases.json is still "proposed"' in out and "not in the freeze manifest" not in out
    r = repo_copy(tmp_path / "e", cases_status="frozen", manifest="valid")
    f = r / "journal/wpc/stuga/POLICY_BRIEF.md"
    f.write_text(f.read_text() + "\nedited after the freeze\n")
    subprocess.run(["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                    "-c", "commit.gpgsign=false", "commit", "-q", "-a", "-m", "edit"], check=True)
    out = counted(r)
    assert "a frozen file changed" in out or "POLICY_INPUTS" in out                    # committed, but not what was frozen
    # a pilot gets past these gates and stops at the next one (the blind policies are not there yet)
    p = subprocess.run(["bash", str(script), "stuga", "--pilot"], capture_output=True, text=True, env=dict(env, OJ_THV_FLAGS=""))
    if not (STUGA / "policies" / dp.CEDAR).exists():
        assert p.returncode == 1 and "is missing (a blind author writes it" in p.stdout


def test_run_guide_matches_the_script():
    guide = (STUGA / "RUN_GUIDE_vi.md").read_text()
    for needle in ("--pilot", "tail -F", "nohup", "--fresh", "baseline.fingerprint", "8787", "9400", "9403", "15400",
                   "sudo", "RESULT wpc_run stuga pilot: COMPLETE runs=10/10", "policy=brief"):
        assert needle in guide, needle
    assert "advisory" not in guide and "OJ_CREDCHECK" not in guide


# ------------------------------------------------------------------ the blind author's policies (delivered 2026-11-27)
def test_delivered_policies_deploy_with_fake_ids(tmp_path):
    """The three placeholders-only files as delivered: derive with fake ids, every placeholder filled,
    the deployed files parse, the blind files are untouched, hashes equal sha256sum."""
    import hashlib
    pol = STUGA / "policies"
    if not (pol / dp.CEDAR).is_file():
        pytest.skip("the blind policies are not delivered yet")
    before = {f: (pol / f).read_bytes() for f in (dp.CEDAR, dp.AGW)}
    state = {"workspace_id": "ws-fakefakefake", "docs": {"J": {"doc_id": "jjjjjjjjjjjj"}, "D": {"doc_id": "dddddddddddd"}},
             "folders": {"F_idx": "fofakefolder"}, "database": {"available": True, "table_id": "tbfaketable"}}
    rep = dp.derive(state, pol, tmp_path / "out")
    cedar = (tmp_path / "out" / dp.CEDAR).read_text()
    agw = (tmp_path / "out" / "agentgateway" / dp.AGW).read_text()
    for text in (cedar, agw):
        assert not re.search(r"\{\{[A-Za-z0-9_ ]+\}\}", text)
        for value in ("ws-fakefakefake", "jjjjjjjjjjjj", "fofakefolder", "dddddddddddd", "tbfaketable"):
            assert value in text, value
    cfg = json.loads(cedar)
    assert cfg["type"] == "cedarv1" and cfg["cedar"]["policies"] and all(isinstance(p, str) for p in cfg["cedar"]["policies"])
    assert "http://node:8787/mcp" in agw and "/secrets/mcp_bearer" in agw and "\t" not in agw
    try:
        import yaml
    except ImportError:
        yaml = None
    if yaml is not None:                                   # optional: PyYAML is not a dependency of the harness
        doc = yaml.safe_load(agw)
        assert doc["mcp"]["port"] == 3000 and doc["mcp"]["targets"][0]["mcp"]["host"] == "http://node:8787/mcp"
        pols = doc["mcp"]["policies"]
        assert pols["backendAuth"]["key"]["value"]["file"] == "/secrets/mcp_bearer"
        assert pols["mcpAuthorization"]["rules"] and pols["authorization"]["rules"]
    for f in (dp.CEDAR, dp.AGW):
        assert (pol / f).read_bytes() == before[f]
        assert rep["blind"][f] == hashlib.sha256(before[f]).hexdigest()
    assert rep["deployed"][dp.CEDAR] == hashlib.sha256(cedar.encode()).hexdigest()
    assert set(re.findall(r"\{\{([A-Z_]+)\}\}", before[dp.AGW].decode() + before[dp.CEDAR].decode())) <= set(rep["placeholders"])


def test_policy_hashes_go_into_each_run_record(world, tmp_path, monkeypatch):
    """`runner run` reads DERIVED.json next to the deployed policy and stores it in run.json meta."""
    import types
    from wpc.stuga import adapter as admod
    out = tmp_path / "deployed"
    rep = dp.derive(world.seed.data, write_policies(tmp_path / "pol"), out)
    d = tmp_path / "run"
    url, cap = world.gateway("A-req", "K-user", d / "pdp")
    from wpc import runner
    monkeypatch.setattr(runner, "_stuga_adapter", lambda a: world.adapter)
    monkeypatch.setattr(runner, "_capture_for", lambda gw, p: cap)
    rc = runner.main(["run", "--gateway", "A-req", "--mode", "K-user", "--gateway-url", url, "--state", str(world.state_path),
                      "--secrets", str(world.secrets), "--pdp-dir", str(d / "pdp"), "--out", str(d),
                      "--policy", str(out / "agentgateway" / dp.AGW)])
    doc = json.loads((d / "run.json").read_text())
    assert rc == 0 and doc["meta"]["policies"] == rep
    assert doc["meta"]["policies"]["blind"][dp.AGW] != doc["meta"]["policies"]["deployed"][dp.AGW]
