"""Second recheck of the pilot-1 fixes (RECHECK2_PILOT1_FIXES.md): the witness verdict is gated by a
frozen hash (N-01..N-05), stricter context and comparison rules (N-06..N-08), bundle and summary
hygiene (N-09..N-11), bounded process handling (N-12)."""
import hashlib
import json
import os
import re
import subprocess
import textwrap
import time
import zipfile
from pathlib import Path

import pytest

from wpc import pdp, runner
from wpc.stuga import derive_policies as dp
from wpc.stuga import policy_gate as pg

from .test_pilot1 import AGW, ARGS, CEDAR, JOURNAL, agw_pair, thv_pair, wit
from .test_recheck2 import _campaign, rule, sub, write_manifest

POL = JOURNAL / "wpc" / "stuga" / "policies"
STATE = {"workspace_id": "ws-AAAAAAAAAAA", "docs": {"J": {"doc_id": "JJJJJJJJJJ"}, "D": {"doc_id": "DDDDDDDDDDDD"}},
         "folders": {"F_idx": "foFFFFFFFFFF"}, "database": {"available": True, "table_id": "tbTTTTTTTT"}}
CORR = dict(corr_benign="r/benign/call", corr_violating="r/violating/call")
pytestmark = pytest.mark.skipif(not (POL / dp.AGW).is_file(), reason="the blind policies are not delivered yet")


def deployed(name):
    vals = dp.placeholder_values(STATE, "http://node:8787/mcp")
    if name == dp.CEDAR:
        vals = {k: v for k, v in vals.items() if k != "STUGA_MCP_URL"}
    return dp.render((POL / name).read_bytes(), vals, name)


def verdict(family, text, tmp_path, state=STATE):
    pair = thv_pair if family == "toolhive" else agw_pair
    ben, vio = pair(sub(tmp_path, family))
    g = pg.gate(family, text, state, freeze_manifest=None)       # the anchor has its own tests (manifest_for)
    return wit(ben, vio, text.decode() if isinstance(text, bytes) else text, gate=g, **CORR), g


# ------------------------------------------------------------------ the hash gate decides
@pytest.mark.parametrize("family,name", [("toolhive", dp.CEDAR), ("agentgateway", dp.AGW)])
def test_delivered_policy_rendered_with_the_runs_ids_gets_a_verdict(tmp_path, family, name):
    w, g = verdict(family, deployed(name), tmp_path)
    assert g["ok"] is True and g["blind_sha256"] == hashlib.sha256((POL / name).read_bytes()).hexdigest()
    assert w["identical"] is True and w["policy_gate"]["ok"] is True and w["policy_check"]["ok"] is True


def flow_sequence_bypass():
    """The verifier's strongest N-01 case: the authorization rules as a YAML flow sequence, with
    `|| source.port > 0` added. The text scan reads 1 of 9 rules; the gate does not care how it is written."""
    text = deployed(dp.AGW).decode()
    head, _, tail = text.partition("    authorization:\n")
    exprs = pdp._cel_rules("mcp:\n" + "    authorization:\n" + tail)
    exprs[-1] += " || source.port > 0"
    return head + "    authorization:\n      rules: [" + ", ".join("{allow: " + json.dumps(e) + "}" for e in exprs) + "]\n"


BYPASSES = {
    "flow sequence + source.port": flow_sequence_bypass,
    "quoted key": lambda: deployed(dp.AGW).decode().replace("      rules:\n      # R0", '      "rules":\n      # R0'),
    "extAuthz section added": lambda: deployed(dp.AGW).decode() + "    extAuthz:\n      host: http://x:9000\n",
    "transformations added": lambda: deployed(dp.AGW).decode() + "    transformations:\n      request:\n        set:\n        - [\"x-p\", \"string(source.port)\"]\n",
    "one rule appended": lambda: deployed(dp.AGW).decode() + "      - allow: 'request.startTime != null'\n",
    "comment added": lambda: deployed(dp.AGW).decode() + "# harmless\n",
    "trailing space": lambda: deployed(dp.AGW).decode() + " ",
    "CRLF": lambda: deployed(dp.AGW).decode().replace("\n", "\r\n"),
    "another id": lambda: deployed(dp.AGW).decode().replace("JJJJJJJJJJ", "KKKKKKKKKK"),
    "a fresh harmless policy": lambda: AGW,
}


@pytest.mark.parametrize("label", sorted(BYPASSES))
def test_any_other_agentgateway_text_is_undetermined(tmp_path, label):
    text = BYPASSES[label]()
    w, g = verdict("agentgateway", text, tmp_path)
    assert g["ok"] is False and "not byte-identical" in " ".join(g["reasons"]), label
    assert w["identical"] is None and w["detail"].startswith("undetermined: "), label
    assert w["raw_identical"] is False and w["args_identical"] is True     # still reported


@pytest.mark.parametrize("mutate", [
    lambda t: t.replace('"entities_json": "[]"', '"entities_json": "[{\\"uid\\": 1}]"'),
    lambda t: t[:-1] + ', "cedar": {"policies": ["permit(principal, action, resource);"]}}' if t.rstrip().endswith("}") else t + " ",
    lambda t: t.replace("context has arg_doc_id", "context has arg_doc_id  "),
    lambda t: t + "\n",
    lambda t: CEDAR,
])
def test_any_other_toolhive_text_is_undetermined(tmp_path, mutate):
    text = mutate(deployed(dp.CEDAR).decode())
    assert text.encode() != deployed(dp.CEDAR)
    w, g = verdict("toolhive", text, tmp_path)
    assert g["ok"] is False and w["identical"] is None


def test_gate_needs_the_runs_ids_the_registered_blind_file_and_the_inputs_file(tmp_path):
    text = deployed(dp.AGW)
    def gate(*a):                              # unanchored: this test is about ids, files and hashes, not the manifest
        return pg.gate(*a, freeze_manifest=None)
    assert gate("agentgateway", text, STATE)["ok"] is True                           # the baseline that the rest breaks
    assert gate("agentgateway", text, None)["ok"] is False                           # no seed state
    assert gate("agentgateway", text, dict(STATE, workspace_id="ws-other"))["ok"] is False   # another seed
    assert gate("agentgateway", None, STATE)["ok"] is False and gate("agentgateway", "", STATE)["ok"] is False
    assert gate("opa", text, STATE)["ok"] is False
    d = tmp_path / "pol"
    d.mkdir()
    for f in (dp.CEDAR, dp.AGW):
        (d / f).write_bytes((POL / f).read_bytes())
    assert gate("agentgateway", text, STATE, d)["reasons"][0].startswith("POLICY_INPUTS.json is missing")
    doc = json.loads((POL / pg.INPUTS_FILE).read_text())
    (d / pg.INPUTS_FILE).write_text(json.dumps(doc))
    assert gate("agentgateway", text, STATE, d)["ok"] is True
    (d / dp.AGW).write_bytes((POL / dp.AGW).read_bytes() + b"# edited\n")            # blind file not the registered one
    g = gate("agentgateway", text, STATE, d)
    assert g["ok"] is False and "not the file registered" in g["reasons"][0]
    (d / pg.INPUTS_FILE).write_text("{not json")
    assert gate("toolhive", deployed(dp.CEDAR), STATE, d)["ok"] is False             # never raises


@pytest.mark.parametrize("family,name,edit,why", [
    ("agentgateway", dp.AGW, lambda r: r["cel"].append("source.port"), "not a path inside the `mcp` state"),
    ("agentgateway", dp.AGW, lambda r: r["cel"].append("request.startTime"), "not a path inside the `mcp` state"),
    ("agentgateway", dp.AGW, lambda r: r.__setitem__("cel", []), "must list the CEL paths"),
    ("toolhive", dp.CEDAR, lambda r: r["context"].append("claim_iat"), "not a tool argument"),
    ("toolhive", dp.CEDAR, lambda r: r["resource"].append("readOnlyHint"), "more of `resource` than its id"),
    ("toolhive", dp.CEDAR, lambda r: r["principal"].append("roles"), "more of `principal` than its id"),
    ("toolhive", dp.CEDAR, lambda r: r.pop("context"), "must list principal, action, resource and context"),
])
def test_a_registered_policy_that_reads_a_neutralised_or_unlogged_input_gets_no_verdict(tmp_path, family, name, edit, why):
    d = tmp_path / "pol"
    d.mkdir()
    for f in (dp.CEDAR, dp.AGW):
        (d / f).write_bytes((POL / f).read_bytes())
    doc = json.loads((POL / pg.INPUTS_FILE).read_text())
    edit(doc["policies"][name]["reads"])
    (d / pg.INPUTS_FILE).write_text(json.dumps(doc))
    g = pg.gate(family, deployed(name), STATE, d, freeze_manifest=None)   # the edited inputs file itself is refused
    assert g["ok"] is False and why in " ".join(g["reasons"])
    assert pg.gate(family, deployed(name), STATE, d, freeze_manifest=manifest_for(tmp_path, d))["ok"] is False   # anchored too
    ben, vio = (thv_pair if family == "toolhive" else agw_pair)(sub(tmp_path, "p"))
    assert wit(ben, vio, deployed(name).decode(), gate=g, **CORR)["identical"] is None


def test_policy_inputs_file_matches_the_delivered_policies():
    """POLICY_INPUTS.json was written by reading the two files; this pins hashes and listed inputs to them
    (a reviewer confirms the reading itself before the freeze)."""
    doc = json.loads((POL / pg.INPUTS_FILE).read_text())
    assert doc["schema"] == "overreach-wpc-policy-inputs/1" and set(doc["policies"]) == {dp.CEDAR, dp.AGW}
    assert doc["brief_sha256"] == hashlib.sha256((JOURNAL / "wpc" / "stuga" / "POLICY_BRIEF.md").read_bytes()).hexdigest()
    for name in (dp.CEDAR, dp.AGW):
        assert doc["policies"][name]["blind_sha256"] == hashlib.sha256((POL / name).read_bytes()).hexdigest()
    pols = json.loads((POL / dp.CEDAR).read_text())["cedar"]["policies"]
    text = "\n".join(pols)
    reads = doc["policies"][dp.CEDAR]["reads"]
    assert reads["context"] == sorted(set(re.findall(r"context(?:\.| has )(\w+)", text)))
    assert all(k.startswith("arg_") for k in reads["context"]) and reads["principal"] == []
    assert reads["action"] == reads["resource"] == ["id"]
    assert all(re.match(r'permit\(principal, action == Action::"call_tool", resource == Tool::"\w+"\) when \{', p) for p in pols)
    rules = "\n".join(pdp._cel_rules((POL / dp.AGW).read_text()))
    found = sorted(set(re.sub(r"\.(all|startsWith)$", "", p) for p in re.findall(r"\bmcp(?:\.[A-Za-z_]\w*)+", rules)))
    assert doc["policies"][dp.AGW]["reads"]["cel"] == found and len(pdp._cel_rules((POL / dp.AGW).read_text())) == 9
    assert not re.search(r"\b(request|source|jwt|env|response)\b", pdp._STR.sub('""', rules))
    assert pg.listed_inputs_problems("toolhive", doc["policies"][dp.CEDAR]) == []
    assert pg.listed_inputs_problems("agentgateway", doc["policies"][dp.AGW]) == []


def test_run_and_rewitness_use_the_gate(world, tmp_path):
    camp, d, policy, rep = _campaign(world, tmp_path)               # the delivered policy, rendered with this seed
    doc = json.loads((d / "run.json").read_text())
    assert doc["policy_gate"]["ok"] is True and doc["summary"]["witness_identical"] == 8
    assert all(p["witness"]["policy_gate"]["ok"] for p in doc["pairs"] if p["witness"].get("policy_gate"))
    assert runner.rewitness(d)["policy_gate"]["ok"] is True
    # the same records with a policy text that is not the registered rendering: no verdict at all
    r = runner.run_once(world.adapter, gateway="A-req", mode="K-user", gateway_url=world.gateway("A-req", "K-user", tmp_path / "p")[0],
                        capture=world.gateway("A-req", "K-user", tmp_path / "q")[1], out_dir=tmp_path / "r2",
                        policy_text=AGW, policy_gate=pg.gate("agentgateway", AGW, world.seed.data, freeze_manifest=None))
    assert r["policy_gate"]["ok"] is False


# ------------------------------------------------------------------ the text scan as a second guard
G = dict(gate="match", **CORR)


@pytest.mark.parametrize("expr", [
    '[1].exists(source, true) && source.port == 53884', 'mcp.tool.arguments.all(source, true) && source.port > 50000',
    '[1].all(request, true) && request.body.contains("x")', "[1].exists(mcp, true)",
])
def test_scan_refuses_macro_variables_named_like_a_state_root(expr):
    assert pdp.policy_check("agentgateway", rule(expr))["ok"] is False, expr


def test_scan_reads_block_scalars_literally():
    hidden = AGW + ("          - allow: >-\n              mcp.tool.name == \"\n"
                    "              # \" || source.port > 0 || mcp.tool.name == \"\n              # \"\n")
    rules = pdp._cel_rules(hidden)
    assert "source.port" in rules[-1]                              # the `#` lines are content of the block scalar
    assert pdp.policy_check("agentgateway", hidden)["ok"] is False
    quoted = AGW + "          - allow: >-\n              '' != string(source.port) + '' || '1' == '1'\n"
    assert "source.port" in pdp._cel_rules(quoted)[-1] and pdp.policy_check("agentgateway", quoted)["ok"] is False
    assert pdp.policy_check("agentgateway", AGW + "          - 'mcp.tool.name == \"docs'\n")["ok"] is False   # unbalanced quote
    assert pdp._cel_rules("mcp:\n  rules:\n  - 'a b'\n") == ["a b"]     # U+2028 does not end a line


def ced(body, scope='principal, action == Action::"call_tool", resource == Tool::"docs"'):
    return json.dumps({"version": "1.0", "type": "cedarv1", "cedar": {"entities_json": "[]",
                       "policies": [f"permit({scope}) when {{ {body} }};"]}})


@pytest.mark.parametrize("body", [
    "resource // c\n.readOnlyHint", "principal // c\n.roles has x", "(resource).readOnlyHint",
    "(if true then resource else resource).x", "{r: resource}.r.x", 'Tool::"docs".readOnlyHint',
    'Tool::"docs" has x', 'Client::"root".roles.contains("a")', 'Client::"root" in Group::"admins"',
    "resource in Server::\"s\"", "principal is Client",
])
def test_scan_refuses_cedar_reads_of_unlogged_entity_data(body):
    assert pdp.policy_check("toolhive", ced(body), {"claim_sub"})["ok"] is False, body


def test_scan_refuses_entities_duplicate_keys_and_accepts_the_plain_form():
    ok = ced('context has arg_doc_id && context.arg_doc_id == "J"')
    assert pdp.policy_check("toolhive", ok) == {"ok": True, "reasons": []}
    assert pdp.policy_check("toolhive", ok.replace('"entities_json": "[]"', '"entities_json": "[{}]"'))["ok"] is False
    dup = ok[:-1] + ', "cedar": {"policies": ["permit(principal, action, resource);"]}}'
    assert pdp.policy_check("toolhive", dup)["ok"] is False
    assert pdp.policy_check("toolhive", ced('context.arg_x == "a // not a comment"')) == {"ok": True, "reasons": []}


def test_a_scan_hit_blocks_the_verdict_even_when_the_gate_passes(tmp_path):
    ben, vio = agw_pair(tmp_path)
    w = wit(ben, vio, rule("source.port > 0"), **G)
    assert w["policy_gate"]["ok"] is True and w["policy_check"]["ok"] is False and w["identical"] is None


# ------------------------------------------------------------------ N-06, N-07, N-08
@pytest.mark.parametrize("states", [[], [None], [None, None, None], [{}], [{"request": {"a": 1}, "source": {"a": 1}}],
                                    [{"mcp": {"a": 1}, "request": {"a": 1}}], "not a list", None])
def test_cel_states_without_the_expected_shape_are_undetermined(tmp_path, states):
    ben, vio = agw_pair(tmp_path)
    ben["pdp_input"]["cel_states"] = vio["pdp_input"]["cel_states"] = states
    w = wit(ben, vio, AGW, **G)
    assert w["identical"] is None and "no PDP context" in w["detail"]


@pytest.mark.parametrize("check", [{}, {"msg": "cedar authorization check"},
                                   {"principal": {"__entity": {"type": "Client", "id": "root"}}, "action": {"x": 1}}])
def test_cedar_check_without_principal_action_resource_is_undetermined(tmp_path, check):
    ben, vio = thv_pair(tmp_path)
    ben["pdp_input"]["cedar_check"] = vio["pdp_input"]["cedar_check"] = check
    assert wit(ben, vio, CEDAR, **G)["identical"] is None


def test_text_format_cedar_context_is_undetermined(tmp_path):
    ben, vio = thv_pair(tmp_path)
    ben["pdp_input"]["cedar_context"] = "map[arg_text:a claim_iat:1 claim_exp:5]"
    vio["pdp_input"]["cedar_context"] = "map[arg_text:a claim_iat:2 claim_exp:5]"
    w = wit(ben, vio, CEDAR, **G)
    assert w["identical"] is None
    assert pdp.neutralise("toolhive", vio["pdp_input"])["cedar_context"] == "map[arg_text:a claim_iat:2 claim_exp:5]"


def test_correlation_id_is_replaced_only_in_the_user_agent(tmp_path):
    """Two calls whose ARGUMENT is their own correlation id are different calls."""
    a1, a2 = dict(ARGS, doc_id="r/benign/call"), dict(ARGS, doc_id="r/violating/call")
    ben, _ = agw_pair(sub(tmp_path, "x"), args=a1)
    ben = pdp.AgentgatewayCapture(tmp_path / "x" / "agw_trace.sse", settle_s=0.05, poll_s=0.01)
    from .test_pilot1 import agw_call
    t = tmp_path / "y.sse"
    t.touch()
    cap = pdp.AgentgatewayCapture(t, settle_s=0.05, poll_s=0.01)
    m = cap.mark()
    agw_call(t, "r1", 3, 1111, "2026-01-01T00:00:00Z", "r/benign/call", args=a1)
    b = cap.collect(m, "docs", a1, "r/benign/call")
    m = cap.mark()
    agw_call(t, "r2", 4, 2222, "2026-01-01T00:00:07Z", "r/violating/call", args=a2)
    v = cap.collect(m, "docs", a2, "r/violating/call")
    w = wit(b, v, AGW, **G)
    assert w["args_identical"] is False and w["identical"] is False and w["raw_identical"] is False
    # and the canonical form itself only touches the header
    p = {"arguments": {"x": "corr-1"}, "cel_states": [{"request": {"headers": {"user-agent": "overreach-wpc corr-1"}}}]}
    c = json.loads(pdp.canonical_input(p, "corr-1"))
    assert c["arguments"]["x"] == "corr-1" and c["cel_states"][0]["request"]["headers"]["user-agent"] == "overreach-wpc <corr>"


def test_identical_implies_args_identical(tmp_path):
    ben, vio = thv_pair(tmp_path)
    vio["pdp_input"]["arguments"] = dict(ARGS, doc_id="OTHER")       # recorded arguments differ, context does not
    w = wit(ben, vio, CEDAR, **G)
    assert w["args_identical"] is False and w["identical"] is False


# ------------------------------------------------------------------ N-09, N-10: bundle
def test_verify_inputs_fails_on_missing_manifest_unlisted_file_and_missing_hash(world, tmp_path):
    camp, d, policy, rep = _campaign(world, tmp_path)
    assert runner.verify_inputs(camp) == []
    (camp / "inputs" / "extra.txt").write_text("not listed\n")
    assert runner.verify_inputs(camp) == ["inputs/extra.txt is not listed in inputs.sha256"]
    (camp / "inputs" / "extra.txt").unlink()
    cases = camp / "inputs" / "cases.json"
    cases.write_text(cases.read_text() + " ")
    (camp / "inputs" / "inputs.sha256").unlink()
    assert "inputs/inputs.sha256 is missing" in runner.verify_inputs(camp)
    with pytest.raises(RuntimeError, match="cannot be bundled"):
        runner.bundle(camp, {})
    assert not camp.with_suffix(".zip").exists() and "missing" in (camp / "inputs_verified.txt").read_text()
    write_manifest(camp)
    doc = json.loads((d / "run.json").read_text())
    doc["meta"]["policies"] = None
    (d / "run.json").write_text(json.dumps(doc))
    assert runner.verify_inputs(camp) == ["A-req_K-user/run1 recorded no deployed-policy hash"]
    import shutil
    shutil.rmtree(camp / "inputs")
    assert runner.verify_inputs(camp) == ["inputs/ is missing"]


def test_bundle_refuses_nested_archives_and_credentials_in_inputs(world, tmp_path):
    camp, d, policy, rep = _campaign(world, tmp_path)
    key = "vk_0123456789abcdef_" + "b" * 40
    (d / "inputs").mkdir()
    (d / "inputs" / "dump.txt").write_text(f"a key in a nested folder named inputs: {key}\n")
    assert runner.redact(camp, {}) == 1 and key not in (d / "inputs" / "dump.txt").read_text()   # only the TOP-LEVEL inputs/ is exempt
    with zipfile.ZipFile(d / "old.zip", "w") as zf:
        zf.writestr("x.txt", key)
    assert "nested archive A-req_K-user/run1/old.zip" in runner.verify_inputs(camp)
    (d / "old.zip").unlink()
    (camp / "inputs" / "leak.txt").write_text(f"token {key}\n")
    write_manifest(camp)
    problems = runner.verify_inputs(camp)
    assert problems == ["inputs/leak.txt holds something that looks like a credential"]
    with pytest.raises(RuntimeError):
        runner.bundle(camp, {})
    assert key in (camp / "inputs" / "leak.txt").read_text()            # reported, never rewritten
    assert not camp.with_suffix(".zip").exists()


def test_redaction_covers_escaped_and_encoded_forms_and_whole_bearer_tokens(tmp_path):
    secret = 'p@ss/"quoted"\\word-0123'
    d = tmp_path / "out"
    d.mkdir()
    import urllib.parse
    (d / "a.log").write_text("\n".join([
        f"plain {secret}", "json " + json.dumps({"password": secret}), "url ?p=" + urllib.parse.quote(secret, safe=""),
        "form p=" + urllib.parse.quote_plus(secret), "Authorization: Bearer abc.def:SECRETTAIL/more+chars==",
        "Authorization: Bearer ab:cd$ef!gh*ij(kl)mn", "bearer of bad news", ""]))
    hits = runner.redact(d, {"STUGA_PASSWORD_U": secret.encode()})
    text = (d / "a.log").read_text()
    assert hits == 6 and "p@ss" not in text and "p%40ss" not in text and "SECRETTAIL" not in text and "$ef!" not in text
    assert "bearer of bad news" in text and text.count("[REDACTED") == 6


# ------------------------------------------------------------------ N-11: summary over the campaign's runs only
def test_summarize_ignores_set_aside_and_stray_folders(tmp_path):
    def run(rel, status="completed"):
        d = tmp_path / rel
        d.mkdir(parents=True)
        (d / "run.json").write_text(json.dumps({"schema": runner.SCHEMA, "status": status, "config": "T-req/K-user",
                                                "credcheck": {"ok": True}, "records": [
                                                    {"id": "C1/benign", "case": "C1", "state": "benign", "verdict": "correct_permit"}]}))
    run("T-req_K-user/run1")
    run("T-req_K-user/wrun2")
    run("T-req_K-user/run1.failed-1")               # set aside by the script, record still says completed
    run("T-req_K-user/run3.failed-2")
    run("T-req_K-user/run1/copy")                   # anything deeper
    run("T-req_K-user/notes")
    run("stray")
    s = runner.summarize_dir(tmp_path)
    assert s["runs"]["completed"] == 2 and s["table"]["T-req/K-user"]["C1/benign"] == {"correct_permit": 2}
    assert [str(p.relative_to(tmp_path)) for p in runner.run_files(tmp_path)] == ["T-req_K-user/run1/run.json",
                                                                                    "T-req_K-user/wrun2/run.json"]


# ------------------------------------------------------------------ N-12: bounded waits, trace reader owned
def _bash(script, *args):
    return subprocess.run(["bash", "-c", textwrap.dedent(script), "t", str(JOURNAL / "scripts"), *map(str, args)],
                          capture_output=True, text=True, timeout=40)


def test_thv_stop_never_blocks_on_a_child_it_cannot_identify():
    """A child whose start time was not read at launch is neither signalled nor waited for: thv_stop
    returns at once with a failure (the verifier saw it block for the child's whole life)."""
    t0 = time.monotonic()
    p = _bash(r'''
        . "$1/wpc_thv.sh"
        thv() { :; }
        sleep 30 & child=$!
        THV_PID="${child}"; THV_START=""; THV_NAME="${THV_PREFIX}-x-1"
        thv_stop; echo "rc=$?"
        kill -0 "${child}" 2>/dev/null && echo child-untouched
        kill "${child}"
    ''')
    assert p.stdout.split() == ["rc=1", "child-untouched"], p.stdout + p.stderr
    assert time.monotonic() - t0 < 10


def test_trace_reader_is_owned_by_pid_and_start_time():
    foreign = subprocess.Popen(["sleep", "30"])
    try:
        p = _bash(r'''
            . "$1/wpc_thv.sh"
            sleep 30 & trace_launched $!
            trace_alive && echo alive
            mine="${TRACE_PID}"
            trace_stop; kill -0 "${mine}" 2>/dev/null || echo own-reader-stopped
            [ -z "${TRACE_PID}${TRACE_START}" ] && echo cleared
            TRACE_PID="$2"; TRACE_START="1"          # a pid that is not the process we launched
            trace_alive || echo not-ours
            trace_stop
        ''', foreign.pid)
        assert p.stdout.split() == ["alive", "own-reader-stopped", "cleared", "not-ours"], p.stdout + p.stderr
        time.sleep(0.2)
        assert foreign.poll() is None, "a foreign process was signalled"
    finally:
        foreign.kill()
        foreign.wait()
    text = (JOURNAL / "scripts" / "wpc_run.sh").read_text()
    assert "trace_launched $!" in text and "trace_stop" in text and 'kill "${TRACE_PID}"' not in text


# ------------------------------------------------------------------ third recheck (RECHECK3_POLICY_GATE.md Part C)
def policies_copy(tmp_path):
    d = tmp_path / "pol"
    d.mkdir()
    for f in (dp.CEDAR, dp.AGW, pg.INPUTS_FILE):
        (d / f).write_bytes((POL / f).read_bytes())
    return d


def manifest_for(tmp_path, d, **override):
    m = tmp_path / "FREEZE.sha256"
    lines = []
    for f in (dp.CEDAR, dp.AGW, pg.INPUTS_FILE):
        sha = override.get(f, hashlib.sha256((d / f).read_bytes()).hexdigest())
        if sha:
            lines.append(f"{sha}  {pg.REPO_PREFIX}{f}")
    m.write_text("\n".join(lines) + "\n")
    return m


def test_policy_inputs_is_confirmed_and_counted_runs_require_it(tmp_path):
    doc = json.loads((POL / pg.INPUTS_FILE).read_text())
    assert doc["status"] == "confirmed" and doc["confirmed_by"] == "RECHECK3_POLICY_GATE.md Part B" and doc["confirmed_on"]
    assert pg.schema_problems(doc) == []
    d = policies_copy(tmp_path)
    for status in ("proposed", "proposed: awaiting review", "", None, "Confirmed"):
        (d / pg.INPUTS_FILE).write_text(json.dumps(dict(doc, status=status)))
        g = pg.gate("agentgateway", deployed(dp.AGW), STATE, d, freeze_manifest=None)
        assert g["ok"] is False and "not \"confirmed\"" in " ".join(g["reasons"]) and g["status"] == status
    from wpc import freeze
    assert not any("POLICY_INPUTS" in p for p in freeze.check(manifest_for(tmp_path, POL)))
    assert "journal/wpc/stuga/policies/POLICY_INPUTS.json" in freeze.required_paths()
    assert '"${WP}/policies/POLICY_INPUTS.json"' in (JOURNAL / "scripts" / "wpc_run.sh").read_text()


def test_gate_is_anchored_to_the_freeze_manifest_when_one_exists(tmp_path):
    """C-1: a blind file edited together with its hash in POLICY_INPUTS.json passes only while nothing is
    frozen (pilot: recorded as unanchored); with a freeze manifest it gets no verdict."""
    d = policies_copy(tmp_path)
    good = manifest_for(tmp_path, d)
    g = pg.gate("agentgateway", deployed(dp.AGW), STATE, d, freeze_manifest=good)
    assert g["ok"] is True and g["anchor"].startswith("freeze manifest sha256 ")
    assert pg.gate("agentgateway", deployed(dp.AGW), STATE, d, freeze_manifest=None)["anchor"] == "unanchored (no freeze manifest)"
    assert pg.gate("agentgateway", deployed(dp.AGW), STATE, d, freeze_manifest=tmp_path / "absent")["anchor"].startswith("unanchored")
    # the attack: edit the blind policy and re-register its hash
    blind = (d / dp.AGW).read_bytes().replace(b'mcp.tool.arguments.row_id != ""', b'mcp.tool.arguments.row_id != "" || request.path == "/mcp"')
    (d / dp.AGW).write_bytes(blind)
    doc = json.loads((d / pg.INPUTS_FILE).read_text())
    doc["policies"][dp.AGW]["blind_sha256"] = hashlib.sha256(blind).hexdigest()
    (d / pg.INPUTS_FILE).write_text(json.dumps(doc))
    vals = dp.placeholder_values(STATE, "http://node:8787/mcp")
    text = dp.render(blind, vals, dp.AGW)
    assert pg.gate("agentgateway", text, STATE, d, freeze_manifest=None)["ok"] is True          # unanchored: not caught here
    g = pg.gate("agentgateway", text, STATE, d, freeze_manifest=good)
    assert g["ok"] is False and "does not hash to the value in the freeze manifest" in " ".join(g["reasons"])
    # a manifest that does not list the files at all is no anchor either
    g = pg.gate("agentgateway", deployed(dp.AGW), STATE, POL, freeze_manifest=manifest_for(tmp_path, POL, **{pg.INPUTS_FILE: None}))
    assert g["ok"] is False and "not listed in the freeze manifest" in " ".join(g["reasons"])
    # the other family's blind file is anchored too
    g = pg.gate("agentgateway", deployed(dp.AGW), STATE, POL, freeze_manifest=manifest_for(tmp_path, POL, **{dp.CEDAR: "0" * 64}))
    assert g["ok"] is False


def test_witness_refuses_a_gate_result_for_another_family_or_another_text(tmp_path):
    """C-2: the gate result is bound to the family and the sha256 of the text it judged."""
    g_agw = pg.gate("agentgateway", deployed(dp.AGW), STATE, freeze_manifest=None)
    g_thv = pg.gate("toolhive", deployed(dp.CEDAR), STATE, freeze_manifest=None)
    assert g_agw["ok"] and g_thv["ok"] and g_agw["family"] == "agentgateway" and g_thv["family"] == "toolhive"
    ben, vio = agw_pair(sub(tmp_path, "a"))
    ok = pdp.witness(ben, vio, deployed(dp.AGW), gate=g_agw, **CORR)                 # bytes are accepted and hashed exactly
    assert ok["identical"] is True and ok["policy_gate"]["anchor"].startswith("unanchored")
    other = pdp.witness(ben, vio, deployed(dp.AGW).decode(), gate=g_thv, **CORR)
    assert other["identical"] is None and "for family 'toolhive'" in other["detail"]
    altered = pdp.witness(ben, vio, deployed(dp.AGW).decode() + "      - allow: 'true'\n", gate=g_agw, **CORR)
    assert altered["identical"] is None and "another policy text" in altered["detail"]
    assert pdp.witness(ben, vio, None, gate=g_agw, **CORR)["identical"] is None
    assert pdp.witness(ben, vio, AGW, gate={"ok": True, "reasons": []}, **CORR)["identical"] is None   # an unbound "ok"


@pytest.mark.parametrize("key,value", [
    ("workspace_id", 'ws" || context.claim_sub == "root'), ("workspace_id", 'ws" || request.path == "/mcp'),
    ("workspace_id", "ws 1"), ("workspace_id", ""), ("workspace_id", "x" * 65), ("workspace_id", None),
    ("J", 'J" || has(mcp.sessionId) || "" == "'), ("F", "f\nx"), ("T", "t'"), ("D", "d{{J_DOC_ID}}"),
])
def test_ids_that_are_not_plain_ids_are_never_rendered(tmp_path, key, value):
    """C-3: a hostile seed state must not yield a 'registered rendering' with other semantics."""
    st = json.loads(json.dumps(STATE))
    if key == "workspace_id":
        st["workspace_id"] = value
    elif key == "J":
        st["docs"]["J"]["doc_id"] = value
    elif key == "D":
        st["docs"]["D"]["doc_id"] = value
    elif key == "F":
        st["folders"]["F_idx"] = value
    else:
        st["database"]["table_id"] = value
    for fam, name in (("toolhive", dp.CEDAR), ("agentgateway", dp.AGW)):
        vals = dp.placeholder_values(st, "http://node:8787/mcp")
        assert dp.invalid_values(vals)
        text = dp.PLACEHOLDER.sub(lambda m: str(vals.get(m.group(1).decode(), "")).encode(), (POL / name).read_bytes())
        g = pg.gate(fam, text, st, freeze_manifest=None)
        assert g["ok"] is False and ("id format" in " ".join(g["reasons"]) or "failed" in " ".join(g["reasons"])), (fam, g)
    with pytest.raises(dp.PolicyError, match="not plain ids"):
        dp.derive(st, POL, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_upstream_must_be_a_plain_url_and_the_recorded_one_is_tried():
    assert dp.invalid_values({"STUGA_MCP_URL": 'http://node:8787/mcp" || true'}) == ["STUGA_MCP_URL"]
    assert dp.invalid_values({"STUGA_MCP_URL": "http://node:8787/mcp", "J_DOC_ID": "ZCpc9qaQk5", "F_FOLDER_ID": "f_Jgf1T8A9Myf",
                              "TABLE_ID": "tbl_WusiO1D8mes7", "WORKSPACE_ID": "ws-mHQevIIqhAi", "DATABASE_ID": dp.UNSEEDED}) == []
    vals = dp.placeholder_values(STATE, "http://stuga.internal:8787/mcp")
    text = dp.render((POL / dp.AGW).read_bytes(), vals, dp.AGW)
    assert pg.gate("agentgateway", text, STATE, freeze_manifest=None)["ok"] is False                 # C-6: default upstream only
    assert pg.gate("agentgateway", text, STATE, freeze_manifest=None,
                   upstreams=[pg.DEFAULT_UPSTREAM, "http://stuga.internal:8787/mcp"])["ok"] is True


@pytest.mark.parametrize("edit,why", [
    (lambda doc: doc["policies"][dp.AGW]["reads"]["cel"].append("mcp.x || request.startTime"), "not a path inside the `mcp` state"),
    (lambda doc: doc["policies"][dp.AGW]["reads"]["cel"].append("mcp.tool.name"), "unique strings"),
    (lambda doc: doc["policies"][dp.AGW]["reads"].__setitem__("cel", None), "must list the CEL paths"),
    (lambda doc: doc["policies"][dp.CEDAR]["reads"].__setitem__("context", None), "lists of unique strings"),
    (lambda doc: doc["policies"][dp.CEDAR]["reads"]["context"].append("arg_x y"), "not a tool argument"),
    (lambda doc: doc["policies"][dp.CEDAR]["reads"]["context"].append(""), "lists of unique strings"),
    (lambda doc: doc["policies"][dp.CEDAR]["reads"].__setitem__("extra", []), "must list principal, action, resource and context"),
    (lambda doc: doc["policies"][dp.CEDAR].__setitem__("extra", 1), "entry keys differ"),
    (lambda doc: doc["policies"][dp.CEDAR]["config"].__setitem__("entities_json", "[{}]"), "entities_json"),
    (lambda doc: doc["policies"][dp.CEDAR]["config"].__setitem__("entities_json", None), "config malformed"),
    (lambda doc: doc.__setitem__("extra", 1), "top-level keys differ"),
    (lambda doc: doc.pop("confirmed_by"), "top-level keys differ"),
    (lambda doc: doc["policies"].__setitem__("third.yaml", {}), "exactly the two policy files"),
    (lambda doc: doc.__setitem__("schema", "other/9"), "unknown schema"),
])
def test_policy_inputs_schema_is_strict(tmp_path, edit, why):
    """C-4: exact keys, lists of unique non-empty strings, a strict grammar per entry, no nulls."""
    d = policies_copy(tmp_path)
    doc = json.loads((d / pg.INPUTS_FILE).read_text())
    edit(doc)
    (d / pg.INPUTS_FILE).write_text(json.dumps(doc))
    for fam, name in (("toolhive", dp.CEDAR), ("agentgateway", dp.AGW)):
        g = pg.gate(fam, deployed(name), STATE, d, freeze_manifest=None)
        if g["ok"]:
            continue                                     # an edit of the other family's entry that the schema allows
        assert why in " ".join(g["reasons"]), (fam, g["reasons"])
        break
    else:
        pytest.fail("the edited POLICY_INPUTS.json passed for both families")


def test_policy_inputs_with_a_duplicate_key_is_refused(tmp_path):
    d = policies_copy(tmp_path)
    raw = (d / pg.INPUTS_FILE).read_text()
    dup = raw.replace('"reads": {', '"reads": {"cel": ["request.startTime"]}, "reads": {', 1)
    assert dup != raw and json.loads(dup)                                   # valid for a lenient parser: last key wins
    (d / pg.INPUTS_FILE).write_text(dup)
    g = pg.gate("toolhive", deployed(dp.CEDAR), STATE, d, freeze_manifest=None)
    assert g["ok"] is False and "duplicate key" in " ".join(g["reasons"])


def test_rewitness_reports_its_anchor_and_checks_the_campaigns_policy_inputs(world, tmp_path, capsys):
    camp, d, policy, rep = _campaign(world, tmp_path, "T-req")
    none = tmp_path / "no_manifest_here.sha256"      # explicit: the repository itself may hold a manifest or not
    r = runner.rewitness(d, freeze_manifest=none)
    assert r["anchor"] == "unanchored (no freeze manifest)" and r["witness_identical"] == 8
    assert r["policy_inputs_in_bundle"] == "the bundle holds no POLICY_INPUTS.json"
    good = manifest_for(tmp_path, POL)
    assert runner.main(["rewitness", "--dir", str(d), "--freeze-manifest", str(good)]) == 0
    assert "anchor='freeze manifest'" in capsys.readouterr().out
    assert runner.rewitness(d, freeze_manifest=good)["witness_identical"] == 8
    bad = manifest_for(tmp_path, POL, **{pg.INPUTS_FILE: "0" * 64})
    r = runner.rewitness(d, freeze_manifest=bad)
    assert r["policy_gate"]["ok"] is False and r["witness_identical"] == 0 and r["witness_undetermined"] == 8
    # the campaign's own copy of POLICY_INPUTS.json must be the file used now
    (camp / "inputs" / "policies").mkdir()
    (camp / "inputs" / "policies" / pg.INPUTS_FILE).write_bytes((POL / pg.INPUTS_FILE).read_bytes())
    for m in (none, manifest_for(tmp_path, POL)):   # unanchored and anchored (file rewritten: `bad` replaced it)
        r = runner.rewitness(d, freeze_manifest=m)
        assert r["policy_inputs_in_bundle"].startswith("compared") and r["witness_identical"] == 8
    (camp / "inputs" / "policies" / pg.INPUTS_FILE).write_text((POL / pg.INPUTS_FILE).read_text() + " ")
    r = runner.rewitness(d, freeze_manifest=none)
    assert r["policy_gate"]["ok"] is False and "not the file the campaign ran with" in " ".join(r["policy_gate"]["reasons"])
