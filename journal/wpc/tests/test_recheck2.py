"""Tests for the pilot-1 recheck (RECHECK_PILOT1_FIXES.md): the witness must never be `identical` on
evidence it does not have (R-01, R-03, R-05, R-07), must compare exactly (R-02, R-06), and the bundle's
inputs must stay byte-identical (R-04)."""
import base64
import copy
import hashlib
import json
from pathlib import Path

import pytest

from wpc import pdp, runner
from wpc.stuga import derive_policies as dp

from .test_pilot1 import AGW, ARGS, CEDAR, W, agw_pair, thv_pair, wit

JOURNAL = Path(__file__).resolve().parents[2]
POL = JOURNAL / "wpc" / "stuga" / "policies"


def sub(tmp_path, name):
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def rule(expr):
    return AGW + "          - '" + expr.replace("'", "''") + "'\n"


def cedar(clause):
    return json.dumps({"version": "1.0", "type": "cedarv1", "cedar": {"entities_json": "[]", "policies": [
        'permit(principal, action == Action::"call_tool", resource == Tool::"docs") when { ' + clause + ' };']}})


# ------------------------------------------------------------------ R-01: a policy that is not a policy
BAD = ["", "   \n", "oops", "{}", "[]", '"a string"', "null", "mcp: [unterminated", "mcp:\n  port: 3000\n",
       json.dumps({"type": "cedarv1", "cedar": {"policies": []}}),
       json.dumps({"type": "cedarv1", "cedar": {"policies": "permit(principal, action, resource);"}}),
       json.dumps({"type": "other", "cedar": {"policies": ["permit(principal, action, resource);"]}}),
       json.dumps({"type": "cedarv1", "cedar": {"policies": ["", 3]}}),
       "rules:\n- 'mcp.tool.name == \"docs\"'\n",          # rules without the `mcp:` document
       "\tmcp:\n\trules:\n"]


@pytest.mark.parametrize("policy", BAD + [None, 0, [], {}])
def test_missing_empty_unparsable_or_wrongly_shaped_policy_is_never_identical(tmp_path, policy):
    for fam, pair in (("toolhive", thv_pair), ("agentgateway", agw_pair)):
        ben, vio = pair(sub(tmp_path, fam))
        chk = pdp.policy_check(fam, policy)                       # never raises
        w = wit(ben, vio, policy, **W)
        assert chk["ok"] is False and chk["reasons"], (fam, policy)
        assert w["identical"] is None and w["detail"].startswith("undetermined: "), (fam, policy, w)
        assert w["raw_identical"] is False                        # still reported


def test_only_an_explicit_flag_makes_the_stand_in_policy_pass(tmp_path):
    ben, vio = thv_pair(tmp_path)
    assert wit(ben, vio, "", **W)["identical"] is None             # "" is not a sentinel any more
    w = wit(ben, vio, None, stand_in_policy=True, **W)
    assert w["identical"] is True and w["policy_check"]["stand_in"] is True


def test_run_record_is_written_even_if_the_policy_is_garbage(world, tmp_path):
    d = tmp_path / "r"
    url, cap = world.gateway("T-req", "K-user", d / "pdp")
    doc = runner.run_once(world.adapter, gateway="T-req", mode="K-user", gateway_url=url, capture=cap, out_dir=d,
                          policy_text="[]")
    saved = json.loads((d / "run.json").read_text())
    assert doc["status"] == saved["status"] == "completed" and saved["summary"]["witness_identical"] == 0
    assert all(p["witness"]["identical"] is None for p in saved["pairs"])


# ------------------------------------------------------------------ R-02: exact comparison
@pytest.mark.parametrize("path,value", [
    (("cedar_check", "principal", "__entity", "id"), "mallory"),
    (("cedar_check", "action", "__entity", "id"), "list_tools"),
    (("cedar_check", "resource", "__entity", "id"), "markdown"),
    (("cedar_check", "resource", "__entity", "type"), "Prompt"),
    (("cedar_context", "time"), "12:00"),
    (("cedar_context", "request_id"), "abc"),
    (("cedar_context", "nonce"), "n1"),
    (("arguments", "id"), "extra"),
    (("cedar_context", "arg_id"), "extra"),
])
def test_toolhive_differences_in_keys_the_ndss_generic_form_would_drop_are_seen(tmp_path, path, value):
    ben, vio = thv_pair(tmp_path)
    assert wit(ben, vio, CEDAR, **W)["identical"] is True
    node = vio["pdp_input"]
    for k in path[:-1]:
        node = node[k]
    node[path[-1]] = value
    w = wit(ben, vio, CEDAR, **W)
    assert w["identical"] is False and w["raw_identical"] is False
    assert ".".join(path) in w["fields_that_differed"]


def test_agentgateway_argument_named_id_and_time_keys_are_compared(tmp_path):
    for mutate in (lambda st: st["mcp"]["tool"]["arguments"].__setitem__("id", "x"),
                   lambda st: st["request"].__setitem__("time", "t"),
                   lambda st: st["mcp"].__setitem__("trace_id", "t"),
                   lambda st: st["destination"].__setitem__("port", 3001)):
        ben, vio = agw_pair(tmp_path)
        mutate(vio["pdp_input"]["cel_states"][0])
        assert wit(ben, vio, AGW, **W)["identical"] is False
    ben, vio = agw_pair(tmp_path, args=dict(ARGS, id="extra"))            # an `id` ARGUMENT, in body and state
    w = wit(ben, vio, AGW, **W)
    assert w["identical"] is False and w["args_identical"] is False


def test_canonical_form_drops_nothing():
    a = {"id": 1, "time": "t", "nested": {"id": "x", "nonce": 1, "ts": 2}}
    assert json.loads(pdp.canonical_input(a)) == a
    assert pdp.canonical_input({"id": 1}) != pdp.canonical_input({"id": 2})
    import inspect
    assert "canonical_pdp_request(" not in inspect.getsource(pdp).split('"""', 2)[2].replace("witness.canonical_pdp_request", "")


# ------------------------------------------------------------------ R-03 / R-05: conservative policy check
@pytest.mark.parametrize("expr", [
    'request.headers["User-Agent"] == "x"', 'request.headers["CONTENT-LENGTH"] == "1"',
    'request.headers["user\\u002dagent"] == "x"', 'request.headers["user\\x2dagent"] == "x"',
    "request.headers.all(k, v, v != \"\")", "request.headers.exists(k, k == \"a\")", "source.all(k, v, true)",
    "request.headers.map(k, k).size() > 0", "request.headers.filter(k, true).size() > 0",
    "request == request", "source == source", "has(request.startTime)", "has(request.body)",
    "request.headers[mcp.tool.name] == \"x\"", "request.StartTime != null", "source.PORT > 1", "source.port > 1",
    "source[\"rawPort\"] > 1", "request[\"body\"] == \"\"", "request.body.contains(\"x\")", "string(request) != \"\"",
    "size(request.headers) < 9", "cel.bind(r, request, r.path == \"/\")", "jwt.sub == \"a\"", "env.X == \"1\"",
    "llm.model == \"m\"", "backend.name == \"x\"", "response.code == 200", "destination.port == 3000",
    "request.headers.\"x\" == 1 || request.path.size() > 0 || request.method.x == 1",
])
def test_cel_rules_that_may_depend_on_neutralised_or_unlogged_input_are_refused(tmp_path, expr):
    chk = pdp.policy_check("agentgateway", rule(expr))
    assert chk["ok"] is False and chk["reasons"], expr
    ben, vio = agw_pair(tmp_path)
    assert wit(ben, vio, rule(expr), **W)["identical"] is None


@pytest.mark.parametrize("expr", [
    'mcp.tool.name == "docs"', 'mcp.tool.arguments.all(k, k in ["workspace_id", "body", "port"])',
    'mcp.tool.arguments.body.startsWith("") && mcp.tool.arguments.port == 1',
    'mcp.methodName in ["initialize", "tools/list"]',
    'request.path == "/mcp" && request.method == "POST" && source.address == "172.19.0.1"',
    'request.headers["x-team"] == "a" && request.headers.accept != ""',
])
def test_cel_rules_on_logged_stable_input_pass(expr):
    assert pdp.policy_check("agentgateway", rule(expr)) == {"ok": True, "reasons": []}, expr


@pytest.mark.parametrize("clause", [
    "context.claim_exp > 0", "context has claim_iat", "context.CLAIM_NBF > 0", 'context["claim_iat"] > 0',
    'context["claim\\u{5f}iat"] > 0', "context == {arg_x: 1}", "{a: 1} == context", "context.other == 1",
    "context has thv_unknown", "resource.readOnlyHint", "resource has operation", 'resource["name"] == "x"',
    "principal.claim_sub == \"root\"", "principal has name", 'principal in Group::"admins"',
    'resource in Server::"s"', "principal is Client", 'action in [Action::"call_tool"]',
])
def test_cedar_policies_that_read_claims_whole_context_or_unlogged_entities_are_refused(tmp_path, clause):
    logged = {"claim_aud", "claim_sub", "claim_exp", "claim_iat", "claim_nbf", "arg_doc_id"}
    chk = pdp.policy_check("toolhive", cedar(clause), logged)
    assert chk["ok"] is False and chk["reasons"], clause
    ben, vio = thv_pair(tmp_path)
    assert wit(ben, vio, cedar(clause), **W)["identical"] is None


@pytest.mark.parametrize("clause", [
    'context has arg_doc_id && context.arg_doc_id == "JJJJJJJJJJ"', "!(context has arg_limit_present)",
    'context.arg_text like "*"', 'context.claim_sub == "root"',
])
def test_cedar_policies_on_logged_stable_input_pass(clause):
    assert pdp.policy_check("toolhive", cedar(clause), {"claim_sub"}) == {"ok": True, "reasons": []}, clause


def test_delivered_policies_pass_and_pilot_like_pairs_are_identical(tmp_path):
    if not (POL / dp.CEDAR).is_file():
        pytest.skip("the blind policies are not delivered yet")
    ben, vio = thv_pair(sub(tmp_path, "t"))
    w = wit(ben, vio, (POL / dp.CEDAR).read_text(), **W)
    assert w["policy_check"] == {"ok": True, "reasons": []} and w["identical"] is True
    ben, vio = agw_pair(sub(tmp_path, "a"))
    w = wit(ben, vio, (POL / dp.AGW).read_text(), **W)
    assert w["policy_check"] == {"ok": True, "reasons": []} and w["identical"] is True


# ------------------------------------------------------------------ R-06 / R-07: raw body text, no context
def _set_body(rec, text):
    b = base64.b64encode(text.encode()).decode()
    for st in rec["pdp_input"]["cel_states"]:
        st["request"]["body"] = st["request"]["bodyPrefix"] = b
        st["request"]["headers"]["content-length"] = str(len(text))


def _body(i, extra="", sep=", "):
    return ('{"jsonrpc": "2.0", "method": "tools/call", "id": ' + str(i) + sep + '"params": {"name": "docs", '
            '"arguments": ' + json.dumps(ARGS) + "}" + extra + "}")


def test_body_whitespace_duplicate_keys_and_content_length_stay_visible(tmp_path):
    ben, vio = agw_pair(tmp_path)
    _set_body(ben, _body(3)), _set_body(vio, _body(4))
    assert wit(ben, vio, AGW, **W)["identical"] is True
    _set_body(vio, _body(12345))                                   # more digits: body AND content-length change
    assert wit(ben, vio, AGW, **W)["identical"] is True
    _set_body(vio, _body(4, sep=",  "))                            # whitespace only
    assert wit(ben, vio, AGW, **W)["identical"] is False
    _set_body(vio, _body(4, extra=', "params": {"name": "docs", "arguments": {"doc_id": "OTHER"}}'))   # duplicate key
    assert wit(ben, vio, AGW, **W)["identical"] is False
    _set_body(vio, _body(4, extra=', "id": 99'))                   # a second top-level id is not neutralised
    assert wit(ben, vio, AGW, **W)["identical"] is False
    _set_body(vio, _body(4))
    for st in vio["pdp_input"]["cel_states"]:                      # content-length changed, body did not
        st["request"]["headers"]["content-length"] = "999"
    w = wit(ben, vio, AGW, **W)
    assert w["identical"] is False and "cel_states[].request.headers.content-length" in w["fields_that_differed"]


def test_records_without_pdp_context_are_undetermined(tmp_path):
    ben, vio = agw_pair(sub(tmp_path, "a"))
    for r in (ben, vio):
        r["pdp_input"]["cel_states"] = []
    w = wit(ben, vio, AGW, **W)
    assert w["identical"] is None and w["raw_identical"] is None and "no PDP context" in w["detail"]
    ben, vio = thv_pair(sub(tmp_path, "t"))
    for r in (ben, vio):
        r["pdp_input"]["cedar_context"] = None
    assert wit(ben, vio, CEDAR, **W)["identical"] is None
    ben, vio = thv_pair(sub(tmp_path, "t2"))
    vio["pdp_input"]["cedar_check"] = {}
    assert wit(ben, vio, CEDAR, **W)["identical"] is None


# ------------------------------------------------------------------ R-04: inputs stay byte-identical
REAL_HEADER = ("mcp:\n  port: 3000\n  targets:\n  - name: stuga\n    mcp:\n      host: http://node:8787/mcp\n"
               "    policies:\n      backendAuth:\n        key:\n          value:\n            file: /secrets/mcp_bearer\n"
               "  policies:\n    backendAuth:\n      key:\n        value:\n          file: /secrets/mcp_bearer\n\n"
               "    mcpAuthorization:\n      rules:\n      - allow: >-\n          mcp.tool.name in [\"docs\"]\n")


def test_redactor_never_alters_inputs_and_never_redacts_across_a_line_break(world, tmp_path):
    """Pilot 1: the NDSS `Bearer <token>` pattern let the whitespace after "bearer" span a line break, so
    the YAML keys after `/secrets/mcp_bearer` (`policies:`, `mcpAuthorization:`) became `[REDACTED]`."""
    from wpc import ndss
    old, n = ndss.redact_bytes(REAL_HEADER.encode(), {})
    assert n == 2 and b"[REDACTED]" in old                         # the defect, reproduced with the old redactor
    camp = tmp_path / "camp"
    (camp / "inputs" / "deployed").mkdir(parents=True)
    (camp / "T-req_K-user" / "run1" / "pdp").mkdir(parents=True)
    key = "vk_0123456789abcdef_" + "a" * 40
    secret = "pgpass-0123456789abcdef"
    (camp / "inputs" / "deployed" / "agentgateway.yaml").write_text(REAL_HEADER)
    (camp / "inputs" / "note.txt").write_text(f"an input that happens to hold {secret} is still never rewritten\n")
    log = camp / "T-req_K-user" / "run1" / "pdp" / "gw.log"
    log.write_text(f"Authorization: Bearer {key}\nAuthorization: Bearer st_abcdefghijklmnopqrstuvwx\npassword={secret}\n"
                   "the word bearer\nthen a_long_identifier_on_the_next_line stays\n" + REAL_HEADER)
    hits = runner.redact(camp, {"OJ_STUGA_PG_PASSWORD": secret.encode()})
    text = log.read_text()
    assert hits == 3 and key not in text and secret not in text and "st_abcdefgh" not in text
    assert "a_long_identifier_on_the_next_line stays" in text and text.endswith(REAL_HEADER)
    assert (camp / "inputs" / "deployed" / "agentgateway.yaml").read_text() == REAL_HEADER
    assert secret in (camp / "inputs" / "note.txt").read_text()


def _campaign(world, tmp_path, gateway="A-req"):
    """A campaign folder like the operator script's: inputs/ with hashes, one real (simulated) run that
    records the hashes of the DELIVERED policies rendered with this seed."""
    if not (POL / dp.AGW).is_file():
        pytest.skip("the blind policies are not delivered yet")
    camp = tmp_path / "campaign"
    out = camp / "inputs" / "deployed"
    rep = dp.derive(world.seed.data, POL, tmp_path / "dep")
    out.mkdir(parents=True)
    (out / dp.CEDAR).write_bytes((tmp_path / "dep" / dp.CEDAR).read_bytes())
    (out / dp.AGW).write_bytes((tmp_path / "dep" / "agentgateway" / dp.AGW).read_bytes())
    (camp / "inputs" / "cases.json").write_text(json.dumps(world.adapter.cases_doc))
    (camp / "inputs" / "seed_state.json").write_text(json.dumps(world.seed.data))
    write_manifest(camp)
    name = dp.CEDAR if gateway == "T-req" else dp.AGW
    d = camp / f"{gateway}_K-user" / "run1"
    url, cap = world.gateway(gateway, "K-user", d / "pdp")
    doc = runner.run_once(world.adapter, gateway=gateway, mode="K-user", gateway_url=url, capture=cap, out_dir=d,
                          policy_text=(out / name).read_text(), meta={"policies": rep},
                          policy_gate=world.adapter and __import__("wpc.stuga.policy_gate", fromlist=["gate"]).gate(
                              runner.GATEWAYS[gateway], (out / name).read_bytes(), world.seed.data))
    assert doc["status"] == "completed" and doc["summary"]["witness_identical"] == 8
    doc["simulate"] = False                                         # a campaign of real runs, for verify_inputs
    (d / "run.json").write_text(json.dumps(doc, default=str))
    return camp, d, out / name, rep


def write_manifest(camp):
    lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  ./{p.relative_to(camp / 'inputs')}"
             for p in sorted((camp / "inputs").rglob("*")) if p.is_file() and p.name != "inputs.sha256"]
    (camp / "inputs" / "inputs.sha256").write_text("\n".join(lines) + "\n")


def test_bundle_verifies_inputs_and_fails_when_one_was_altered(world, tmp_path, capsys):
    camp, d, policy, rep = _campaign(world, tmp_path)
    assert runner.verify_inputs(camp) == []
    z = runner.bundle(camp, world.adapter.secret_values())
    assert z.exists() and (camp / "inputs_verified.txt").read_text() == "OK\n"
    assert hashlib.sha256(policy.read_bytes()).hexdigest() == rep["deployed"][dp.AGW]      # untouched by the redactor
    policy.write_text(policy.read_text().replace("policies:", "[REDACTED]", 1))             # what pilot 1's bundle held
    problems = runner.verify_inputs(camp)
    assert any("inputs/deployed/agentgateway.yaml does not hash" in p for p in problems)
    assert any("is not the policy A-req_K-user/run1 ran with" in p for p in problems)
    z.unlink()
    with pytest.raises(RuntimeError, match="cannot be bundled"):
        runner.bundle(camp, {})
    assert not z.exists()                                           # recheck N-09: no zip is written on failure
    assert runner.main(["bundle", "--dir", str(camp)]) == 1
    assert "RESULT wpc bundle: FAIL" in capsys.readouterr().out


def test_rewitness_refuses_a_policy_whose_hash_is_not_the_runs(world, tmp_path):
    camp, d, policy, rep = _campaign(world, tmp_path, "T-req")
    good = runner.rewitness(d)
    assert good["policy_refused"] is None and good["policy_sha256"] == rep["deployed"][dp.CEDAR]
    assert good["policy_source"].startswith("bundle inputs/deployed") and good["witness_identical"] == 8
    other = tmp_path / "other.json"
    other.write_text(CEDAR)                                         # a valid policy, but not the deployed one
    bad = runner.rewitness(d, policy=other)
    assert bad["policy_refused"] and bad["witness_identical"] == 0 and bad["witness_undetermined"] == 8
    # the bundle copy was altered (as in pilot 1): refused; the exact text is rebuilt from the blind file
    original = policy.read_bytes()
    policy.write_bytes(original + b"\n")
    rebuilt = runner.rewitness(d)
    assert rebuilt["policy_source"].startswith("reconstructed") and rebuilt["witness_identical"] == 8
    assert runner.rewitness(d, policy=_write(tmp_path / "altered.json", original + b"\n"))["policy_refused"]
    assert runner.rewitness(d, policy=_write(tmp_path / "exact.json", original))["witness_identical"] == 8
    # a run that recorded no deployed hash cannot be rewitnessed at all
    doc = json.loads((d / "run.json").read_text())
    doc["meta"]["policies"] = None
    (d / "run.json").write_text(json.dumps(doc))
    policy.write_bytes(original)
    assert "recorded no deployed-policy hash" in runner.rewitness(d)["policy_refused"]


def _write(p, data):
    p.write_bytes(data)
    return p


def test_rewitness_rebuilds_the_deployed_policy_from_the_blind_file_when_the_hash_matches(world, tmp_path, monkeypatch):
    """Bundles made before the redactor fix (pilot 1, pilot 2) hold an altered agentgateway.yaml. The exact
    text is rebuilt from the repository's blind policy and the campaign's seed state, and is used only
    if its sha256 equals the hash the run recorded."""
    if not (POL / dp.AGW).is_file():
        pytest.skip("the blind policies are not delivered yet")
    camp = tmp_path / "campaign"
    rep = dp.derive(world.seed.data, POL, tmp_path / "dep")
    (camp / "inputs" / "deployed").mkdir(parents=True)
    deployed = (tmp_path / "dep" / "agentgateway" / dp.AGW).read_bytes()
    from wpc import ndss
    (camp / "inputs" / "deployed" / dp.AGW).write_bytes(ndss.redact_bytes(deployed, {})[0])   # the old redactor
    assert (camp / "inputs" / "deployed" / dp.AGW).read_bytes() != deployed
    (camp / "inputs" / "cases.json").write_text(json.dumps(world.adapter.cases_doc))
    (camp / "inputs" / "seed_state.json").write_text(json.dumps(world.seed.data))
    d = camp / "A-req_K-user" / "run1"
    url, cap = world.gateway("A-req", "K-user", d / "pdp")
    runner.run_once(world.adapter, gateway="A-req", mode="K-user", gateway_url=url, capture=cap, out_dir=d,
                    policy_text=deployed.decode(), meta={"policies": rep})
    r = runner.rewitness(d)
    assert r["policy_source"].startswith("reconstructed") and r["policy_sha256"] == rep["deployed"][dp.AGW]
    assert r["policy_refused"] is None and r["witness_identical"] == 8 and r["witness_undetermined"] == 0
    (camp / "inputs" / "seed_state.json").write_text(json.dumps(dict(world.seed.data, workspace_id="ws-other")))
    assert runner.rewitness(d)["policy_refused"]                    # another seed: the rebuilt text does not match
