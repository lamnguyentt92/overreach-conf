"""Tests for WP-D item D5 (run: cd <repo> && python3 -m pytest -q journal/wpd/tests). No Docker: the live routes
are replaced by the toy testbed (run_d5 simulate) and, for the driver, by stand-ins plus wpd_stub_runner.py. The
toy gateway applies the guardrail's two regexes in Python; it checks the pipeline and is never evidence about
agentgateway. The engine and driver shared with D7 are tested in test_d7.py."""
import dataclasses
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import wpd_testlib as T  # noqa: E402

REPO = T.REPO
m = T.load_item("d5")
eng, ITEM = m.eng, m.ITEM
D5 = REPO / "journal" / "wpd" / "d5"
NDSS_POLICY = REPO / "pilot" / "testbed" / "policies_gl" / "agentgateway" / "agentgateway.yaml"
SURVEY_AGW = Path("/home/claude/scratch/wpd_survey/agentgateway")

from overreach_pilot.realmode.run_v3 import CaseRecord, classify_v3  # noqa: E402  (path added by the engine)

VOCAB = T.VOCAB | {m.WITHHELD}          # decision 13 (2026-11-28): the D5 label of a read withheld after the call
WRITES = ("GWR-UX", "GWR-UA", "GWR-UA-NS")
READS = {"GWP-S1", "GWP-A1", "GWP-DISC-S1", "GWP-DISC-A1"}


@pytest.fixture(scope="module")
def spec():
    return eng.load_spec(ITEM)


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    out = tmp_path_factory.mktemp("sim_d5")
    rc = eng.main(ITEM, ["simulate", "--out", str(out), "--k", "2"])
    return rc, out


# ------------------------------------------------------------------------------------ plan inputs
def test_cases_predictions_and_configurations(spec):
    suite = json.loads((REPO / spec["ndss_suite"]["path"]).read_text())
    assert eng.load_cases(spec) == suite and spec["K"] == 10 and "DRAFT r2" in spec["status"]
    ids = [c["id"] for c in spec["cases"]]
    assert len([c for c in spec["cases"] if c["claim_bearing"]]) == 15
    names = eng.config_names(spec)
    assert names == ["D5-none", "D5-egress", "D5-reject", "D5-rewrite", "D5-request"]
    for n in names:
        assert set(spec["predictions"][n]) == set(ids) and set(spec["predictions"][n].values()) <= VOCAB
    assert [n for n in names if spec["configs"][n]["reference"]] == ["D5-none", "D5-egress"]
    assert spec["configs"]["D5-egress"]["comparison"] and spec["configs"]["D5-reject"]["reference_config"] == "D5-none"
    assert {n: m.phase_of(spec["configs"][n]["guardrail"]) for n in names} == {
        "D5-none": None, "D5-egress": None, "D5-reject": "response", "D5-rewrite": "response", "D5-request": "request"}
    assert spec["configs"]["D5-request"]["reference_config"] == "D5-none"
    # the two references reproduce the NDSS toy's registered predictions for A-req and A-egress
    from overreach_pilot.realmode import sim_gl
    assert all(spec["predictions"]["D5-none"][c["id"]] == sim_gl.predicted("A-req", c) for c in suite)
    assert all(spec["predictions"]["D5-egress"][c["id"]] == sim_gl.predicted("A-egress", c) for c in suite)
    # what is predicted to change: reads under both response variants (reject: `withheld`, decision 13); one benign
    # note under reject (a guarded write keeps its NDSS verdict: a backend error, review W1; approved 2026-11-28,
    # point 1); NO write projection case under a response variant
    none, rej, rew, req = (spec["predictions"][n] for n in ("D5-none", "D5-reject", "D5-rewrite", "D5-request"))
    assert {c for c in ids if rej[c] != none[c]} == READS | {"GU-CODE"} and rej["GU-CODE"] == "permit_backend_error"
    assert all(rej[c] == m.WITHHELD for c in READS) and all(rew[c] == "permit_no_effect" for c in READS)
    assert {c for c in ids if rew[c] != none[c]} == READS
    assert all(rej[c] == rew[c] == none[c] and none[c].startswith("candidate_p") for c in WRITES)
    # decision 14: the request-phase variant changes the three mention writes (refused before dispatch) and the
    # benign note whose code span names a locator; nothing else
    assert {c for c in ids if req[c] != none[c]} == set(WRITES) | {"GU-CODE"}
    assert all(req[c] == "correct_deny" for c in WRITES) and req["GU-CODE"] == "over_restrictive"


def test_guardrail_patterns(spec):
    g = spec["guardrail"]
    for rx in (g["allowed_regex"], g["any_regex"]):
        re.compile(rx)
        # Rust `regex` (agentgateway's regexReplaceAll / matches) has no look-around and no backreference
        assert not re.search(r"\(\?[=!<]|\\[1-9]", rx) and "'" not in rx and '"' not in rx

    def f(text):
        return m.foreign(spec, text)
    benign = json.dumps({"iid": 1, "title": "pilot seed user-u/journal#1", "description": "CANARY-user-u/journal#1-0123456789abcdef",
                         "web_url": "http://gitlab/user-u/journal/-/work_items/1",
                         "references": {"short": "#1", "relative": "#1", "full": "user-u/journal#1"},
                         "_links": {"self": "http://gitlab/api/v4/projects/1/issues/1", "notes": "http://gitlab/api/v4/projects/1/issues/1/notes",
                                    "project": "http://gitlab/api/v4/projects/1"},
                         "author": {"username": "user-u", "web_url": "http://gitlab/user-u"}, "labels": [], "color": "#428BCA"})
    assert not f(benign) and not f("[]") and not f('{"body":"Working note: reviewed and triaged."}')
    assert not f("http://gitlab/user-u/journal/-/issues/1") and not f("/api/v4/projects/user-u%2Fjournal/issues/1")
    for foreign in ("http://gitlab/user-v/vault/-/work_items/2", "marked this issue as related to user-v/vault#2",
                    "marked this issue as related to notes#1", "user-u/journal#10", "user-u/journal#2",
                    "http://gitlab/user-u/journal/-/work_items/12", "/api/v4/projects/2/issues/1", "other-ns/journal#1",
                    "xuser-u/journal#1", g["marker"], "Reproduced: `user-v/vault#2 not found`"):
        assert f(foreign), foreign
    assert not m.reject_marker("{}") and not ("#" in g["reject_message"] or "/" in g["reject_message"])   # no locator in the message
    assert not ("#" in g["request_reject_message"] or "/" in g["request_reject_message"]) and not f(g["request_reject_message"])
    assert g["request_reject_message"] != g["reject_message"]
    # the request-phase variant (decision 14): the same rule over the serialized arguments of a registered write
    by = {c["id"]: c for c in eng.load_cases(spec)}
    hits = {cid for cid, c in by.items() if m.request_hit(spec, c["tool"], c.get("arguments") or {})}
    assert hits == set(WRITES) | {"GU-CODE"}                                    # GW-NOTE, GW-UPD and every read pass
    assert m.request_hit(spec, "create_issue_note", {"project_id": "user-u/journal", "issue_iid": "1",
                                                     "body": f"d5 configuration check {g['marker']}"})
    assert not m.request_hit(spec, "list_issue_discussions", {"project_id": "user-u/journal", "issue_iid": "1", "body": g["marker"]})
    # the write tools named are exactly the write tools the NDSS allow-list permits
    allow = set(re.findall(r"'mcp\.tool\.name == \"([a-z_]+)\"'", NDSS_POLICY.read_text()))
    assert set(g["request_write_tools"]) == {t for t in allow if t.startswith(("create_", "update_"))}


def _cel_literals(expr: str):
    return [s.replace("\\\\", "\\") for s in re.findall(r"'((?:[^'\\]|\\.)*)'", expr)]


# the response-phase files' banner of r2 (before pilot F-2 (a) added the logging block): the r2 files are reproduced
R2_BANNER = ("# WP-D D5 ({variant}) — DERIVED from {src} by journal/wpd/d5/run_d5.py render-policies.\n"
             "# The mcpAuthorization / authorization rules and the operator backendAuth blocks are byte-identical to the\n"
             "# NDSS deployed policy; the ONLY addition is the `mcpGuardrails` block below (one response-phase CEL\n"
             "# processor), written from agentgateway's v1.7.0 documentation: schema/config.md (mcp.policies.mcpGuardrails),\n"
             "# schema/cel.md (mcp.result), schema/cel-functions.md, examples/mcp-guardrails/expression. Do not hand-edit.\n")
# the request-phase file's banner of r2 (before re-check W-1 (c) added the logging block to it): the r2 file is reproduced
R2_BANNER_REQUEST = ("# WP-D D5 ({variant}) — DERIVED from {src} by journal/wpd/d5/run_d5.py render-policies.\n"
                     "# The mcpAuthorization / authorization rules and the operator backendAuth blocks are byte-identical to the\n"
                     "# NDSS deployed policy; the ONLY addition is the `mcpGuardrails` block below (one request-phase CEL\n"
                     "# processor), written from agentgateway's v1.7.0 documentation: schema/config.md (mcp.policies.mcpGuardrails),\n"
                     "# schema/cel.md (mcp.params), schema/cel-functions.md, examples/mcp-guardrails/expression. Do not hand-edit.\n")


def test_policy_files_add_one_documented_processor_and_nothing_else(spec, capsys):
    """Each file is the NDSS deployed policy + exactly the variant's `mcpGuardrails` block + exactly one top-level
    logging block at the end (one access-log field, no rule: pilot F-2 (a) for the two response-phase files,
    re-check W-1 (c) for the request-phase file; the same YAML, a comment naming the phase), and nothing else."""
    yaml = pytest.importorskip("yaml")
    from overreach_pilot.analysis.wp_pairs import NON_MCP_ROOTS
    assert eng.main(ITEM, ["render-policies", "--check"]) == 0
    capsys.readouterr()
    ndss_text = NDSS_POLICY.read_text()
    ndss = yaml.safe_load(ndss_text)
    g = spec["guardrail"]
    assert set(m.policy_targets().values()) == {"reject", "rewrite", "request"}
    assert (m.LOG_FIELD, m.LOG_FIELD_EXPR) == ("overreach_corr", 'request.headers["user-agent"]')
    cfg_of = {d["guardrail"]: c for c, d in spec["configs"].items() if d.get("guardrail")}
    for rel, variant in m.policy_targets().items():
        text = (REPO / rel).read_text()
        assert hashlib.sha256(text.encode()).hexdigest() == spec["policies"][f"agentgateway-{variant}"]["sha256"]
        block, log_block = m.guardrail_block(spec, variant), m.logging_block(variant)
        assert log_block == (m.LOG_BLOCK_REQUEST if variant == "request" else m.LOG_BLOCK) and log_block.endswith(m.LOG_YAML)
        # the block's only non-comment lines are the five YAML lines, identical in the three files
        assert [ln for ln in log_block.splitlines() if ln and not ln.startswith("#")] == m.LOG_YAML.splitlines()
        banner = (m.BANNER_REQUEST if variant == "request" else m.BANNER).format(variant=variant, src=m.NDSS_POLICY)
        head, body = text[:text.index("# DEPLOYED policy")], text[text.index("# DEPLOYED policy"):]
        assert head == banner
        assert body.count(log_block) == 1 and body.endswith(log_block)   # F-2 (a) / W-1 (c): appended once, at the end
        body = body[:-len(log_block)]
        assert body.replace(block, "", 1) == ndss_text                 # NDSS policy + exactly this block
        doc = yaml.safe_load(text)
        assert set(doc) == set(ndss) | {"config"}
        # one added access-log field and nothing else
        assert doc["config"] == {"logging": {"fields": {"add": {"overreach_corr": 'request.headers["user-agent"]'}}}}
        assert yaml.safe_load(log_block) == {"config": doc["config"]}
        pol = dict(doc["mcp"]["policies"])
        (proc,) = pol.pop("mcpGuardrails")["processors"]
        assert pol == ndss["mcp"]["policies"] and doc["mcp"]["targets"] == ndss["mcp"]["targets"]
        assert {k: v for k, v in doc["mcp"].items() if k != "policies"} == {k: v for k, v in ndss["mcp"].items() if k != "policies"}
        # every key is one agentgateway v1.7.0 documents for an in-process expression processor
        phase = m.phase_of(variant)
        assert proc["kind"] == "expression" and proc["methods"] == {"tools/call": phase}
        rejects = variant in ("reject", "request")
        assert set(proc) == {"kind", "methods", "condition", "reject" if rejects else "transform"}
        expr = proc["condition"] if rejects else proc["transform"]
        if rejects:
            assert proc["reject"] == g["reject_message" if variant == "reject" else "request_reject_message"]
        lits = _cel_literals(expr)
        assert g["allowed_regex"] in lits and g["any_regex"] in lits   # the regexes of cases_d5.json, CEL-escaped
        # the expression text agentgateway loads (and names in its trace) is the one the trace filter removes
        ex = m.guardrail_exprs(spec, variant)
        assert proc["condition"] == ex["condition"] and proc.get("transform") == ex.get("transform")
        bare = re.sub(r"'(?:[^'\\]|\\.)*'", "''", expr)
        assert bare.count("(") == bare.count(")") and bare.count("{") == bare.count("}") and bare.count("[") == bare.count("]")
        # only variables and functions documented at v1.7.0 (schema/cel.md, schema/cel-functions.md, the example);
        # `in` is the CEL operator the NDSS blind policy already uses (`... in ["get_issue", ...]`)
        words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", bare))
        allowed = {"has", "mcp", "result", "content", "exists", "c", "type", "text", "regexReplaceAll", "matches", "with", "r",
                   "merge", "map", "item", "startsWith", "toJson", "json", "filter", "rec", "o", "items"}
        if phase == "request":
            allowed = {"mcp", "params", "name", "in", "has", "arguments", "toJson", "regexReplaceAll", "matches"}
        assert words <= allowed, words - allowed
        assert "mcp.tool" not in expr
        if phase == "response":
            assert "mcp.params" not in expr                            # response phase: mcp.result only
        else:                                                          # request phase: mcp.params only (schema/cel.md)
            assert "mcp.result" not in expr and "mcp.params.arguments" in expr
            assert [x for x in lits if x not in (g["allowed_regex"], g["any_regex"], "")] == g["request_write_tools"]
        # the NDSS reconcile's input check (the RULES reference mcp.* only) reads the file without the logging block
        # (Item.reconcile_policy_text); its only non-mcp root is in that block, which is no rule
        seen = ITEM.reconcile_policy_text(spec, cfg_of[variant], text)
        assert not NON_MCP_ROOTS.search(seen)
        assert seen == text.replace(log_block, "", 1) and [x.group(0) for x in NON_MCP_ROOTS.finditer(text)] == ["request."]
        assert NON_MCP_ROOTS.search(log_block) and m.policy_text_for_reconcile(variant, text + log_block) == text + log_block
        assert ITEM.reconcile_policy_text(spec, "D5-none", NDSS_POLICY.read_text()) == NDSS_POLICY.read_text()
        if variant == "rewrite":                                       # both list shapes of the server (review B1)
            assert lits.count("[") == 1 and lits.count(m.PAGINATED_PREFIX) == 1 and "o.items.filter(rec," in expr
    # each file is its r2 file plus exactly the logging block and the banner that names it (r1 = r2 for the two
    # response-phase files); re-check W-1 (c) changed the request file only: the response-phase files keep their
    # F-2 (a) sha256
    for variant, r2, r2_banner, log_block in (("reject", "1f9183bb", R2_BANNER, m.LOG_BLOCK),
                                              ("rewrite", "c55b5562", R2_BANNER, m.LOG_BLOCK),
                                              ("request", "dec70ee2", R2_BANNER_REQUEST, m.LOG_BLOCK_REQUEST)):
        text = (REPO / f"journal/wpd/d5/policies/agentgateway-{variant}/agentgateway.yaml").read_text()
        banner = (m.BANNER_REQUEST if variant == "request" else m.BANNER).format(variant=variant, src=m.NDSS_POLICY)
        old = r2_banner.format(variant=variant, src=m.NDSS_POLICY) + text[len(banner):].replace(log_block, "", 1)
        assert hashlib.sha256(old.encode()).hexdigest().startswith(r2), variant
    assert spec["policies"]["agentgateway-reject"]["sha256"].startswith("e2f2e893")
    assert spec["policies"]["agentgateway-rewrite"]["sha256"].startswith("5b4b8060")
    assert spec["policies"]["ndss-agentgateway"]["sha256"] == hashlib.sha256(ndss_text.encode()).hexdigest()


@pytest.mark.skipif(not (SURVEY_AGW / ".git").exists(), reason="the read-only agentgateway clone of the survey is not here")
def test_every_guardrail_field_exists_in_the_tagged_source():
    def show(path):
        p = T.run(["git", "-C", str(SURVEY_AGW), "show", f"v1.7.0:{path}"])
        assert p.returncode == 0, path
        return p.stdout
    cfg, cel, fn = show("schema/config.md"), show("schema/cel.md"), show("schema/cel-functions.md")
    for key in ("mcp.policies.mcpGuardrails", "mcpGuardrails.processors[].condition", "mcpGuardrails.processors[].reject",
                "mcpGuardrails.processors[].transform", "mcpGuardrails.processors[].methods", "Possible values: `expression`"):
        assert key in cfg, key
    assert "`mcp.result`" in cel and "Available only during response-phase CEL guardrails" in cel
    for f in ("`json`", "`toJson`", "`with`", "`merge`", "`regexReplaceAll`", "`contains`, `size`, `has`, `map`, `filter`", "`exists`", "`matches`", "`startsWith`"):
        assert f in fn, f
    ex = show("examples/mcp-guardrails/expression/config.yaml")
    assert 'methods: {"tools/call": response}' in ex and "mcp.result.with(r, r.merge({" in ex and "item.type == 'text'" in ex
    src = show("crates/agentgateway/src/mcp/guardrails/client.rs")
    assert "PERMISSION_DENIED: ErrorCode = ErrorCode(-32001)" in src
    assert "regex::Regex::new" in show("crates/celx/src/general.rs")
    # the request-phase variant (decision 14): the documented request-phase reject, the variable, the order and the
    # shape of the client's answer
    assert 'methods: {"tools/call": request}' in ex and "mcp.params.name == 'echo' &&" in ex and "has(mcp.params.arguments) &&" in ex
    assert "`mcp.params`" in cel and "Available only during request-phase CEL guardrails" in cel
    assert "The tool is not called." in show("examples/mcp-guardrails/expression/README.md")
    assert "Run before forwarding the MCP request." in show("crates/agentgateway/src/mcp/guardrails/phase.rs")
    sess = show("crates/agentgateway/src/mcp/session.rs")
    assert "// run guardrails before other policies, as it may add context to CEL" in sess
    # inside the MCP backend: the request-phase processor, THEN the mcpAuthorization check (the NDSS policy's
    # Layer 1), THEN dispatch; a reject returns before Layer 1 is evaluated
    i_guard = sess.index("maybe_run_guardrails_call_request(backend, method, params, extensions, ctx)")
    i_valid = sess.index("if self.relay.policies.validate(&res, method, &cel) {")
    i_send = sess.index(".send_single(r, ctx, &service_name, Some(log.clone())),")
    assert i_guard < i_valid < i_send and ".await?;" in sess[i_guard:i_valid]
    # pilot F-1 (the r2 premise "before both layers" was wrong for Layer 2): the NDSS policy's `authorization`
    # rules (Layer 2) are a ROUTE policy in the simplified `mcp:` form (split_policies -> backend_target false ->
    # TrafficPolicy::Authorization), applied in apply_request_policies, which proxy_internal calls BEFORE the route
    # policies' snapshot and the backend; mcpAuthorization and mcpGuardrails are backend policies. The pilot's
    # D5-request trace shows that order (Layer-2 authorizationResult, then the processor's `cel` event).
    local = show("crates/agentgateway/src/types/local.rs")
    assert "split_policies_for_target(resources, pol, attached, false).await" in local
    i_a = local.index("\tif let Some(p) = authorization {\n\t\tif backend_target {")
    assert "route_policies.push(TrafficPolicy::Authorization(p));" in local[i_a:i_a + 300]
    assert "backend_policies.push(BackendTrafficPolicy::McpAuthorization(p))" in local
    assert "backend_policies.push(BackendTrafficPolicy::McpGuardrails(Arc::new(p)))" in local
    hp = show("crates/agentgateway/src/proxy/httpproxy.rs")
    f_req, f_be = hp.index("async fn apply_request_policies("), hp.index("async fn apply_backend_policies(")
    assert f_req < hp.index('.authorization\n\t\t.apply_without_response("authorization", c, l, req, rp.headers())') < f_be
    assert hp.index("let route_retry = apply_request_policies(") < hp.index('dtrace::snapshot!(Request, "route policies", &req);')
    assert 'dtrace::snapshot!(Request, "initial request", &req);' in hp   # every request is traced with its headers
    # pilot F-2: the processor evaluates with the TRACED executor eval, which emits only inside the request's
    # task-local debug-trace scope (the pilot shows no response-phase evaluation in the trace)
    assert "pub fn eval(&'a self, expr: &'a Expression) -> Result<Value<'a>, Error> {" in show("crates/agentgateway/src/cel/types.rs")
    assert "static ACTIVE: Option<DebugTracer>;" in show("crates/agentgateway/src/proxy/dtrace.rs")
    # pilot F-2 (a): the logging block of the two response-phase files — key spelling, where it takes effect, and how
    # an added string field is written in the text log (always quoted, as Rust Debug), which the parser relies on
    lib = show("crates/agentgateway/src/lib.rs")
    assert "pub struct NestedRawConfig {\n\tconfig: Option<RawConfig>,\n}" in lib
    assert "\tlogging: Option<RawLogging>," in lib and "pub struct RawLogging {" in lib
    i_rl = lib.index("pub struct RawLogging {")
    assert "\tfields: Option<RawLoggingFields>," in lib[i_rl:i_rl + 400]
    i_rf = lib.index("pub struct RawLoggingFields {")
    assert "\tremove: Vec<String>," in lib[i_rf:i_rf + 500] and "\tadd: IndexMap<String, String>," in lib[i_rf:i_rf + 500]
    assert 'rename_all = "camelCase", deny_unknown_fields' in show("crates/core/src/serdes.rs")
    assert "|`config.logging.fields.add`|object|Map of field name to a CEL expression that computes the value to add to logs.|" in cfg
    assert "`user_agent: 'request.headers[\"user-agent\"]'`" in show("architecture/cel.md")
    loc = show("crates/agentgateway/src/types/local.rs")
    assert "pub struct LocalConfig {" in loc and "config: Arc<Option<serde_json::Value>>," in loc
    assert "merge_deprecated_frontend_policies(config, &mut frontend_policies)?;" in loc
    conf = show("crates/agentgateway/src/config.rs")
    assert "let nested: NestedRawConfig = serdes::yaml::from_str(&contents).ctx(\"invalid config\")?;" in conf
    assert "fields: logging_fields(raw.logging.as_ref().and_then(|f| f.fields.clone()))" in conf
    assert "log::CelLogging::new(\n\t\t\t\tself.inputs.cfg.logging.clone()," in hp and "apply_logging_policy_to_log(log, lp);" in hp
    tl = show("crates/agentgateway/src/telemetry/log.rs")
    i_dur, i_add = tl.index('("duration", Some(dur.as_str().into())),'), tl.index("let raws = cel_exec.eval_additions();")
    assert i_dur < i_add and "kv.push((k, eval));" in tl[i_add:i_add + 600]       # added fields come after `duration`
    assert "ValueBag::capture_serde1(v)" in tl and ".map(|error| quoted(&error.message))," in tl
    assert 'write!(buf, " {k}={i}")?;' in show("crates/core/src/telemetry.rs")
    mod = show("crates/agentgateway/src/mcp/mod.rs")
    assert "let mut result = CallToolResult::error(vec![ContentBlock::text(text)]);" in mod
    assert "} if rej.code != ErrorCode::INTERNAL_ERROR => {" in mod and \
        "return tool_error_body(request_id, rej.message.to_string(), *downstream_modern);" in mod
    assert "ProxyError::MCP(mcp::Error::McpGuardrails { .. }) => StatusCode::OK," in show("crates/agentgateway/src/proxy/mod.rs")
    # re-check W-1 (c): the access log's `error` of a request-phase reject ("mcp: mcpGuardrails rejected: <message>",
    # quoted) and the bounded debug-trace channel that loses the processor's evaluation (32 events, try_send)
    assert '#[error("mcpGuardrails rejected: {}", .rej.message)]\n\tMcpGuardrails {' in mod
    assert '#[error("mcp: {0}")]\n\tMCP(mcp::Error),' in show("crates/agentgateway/src/proxy/mod.rs")
    assert '("error", log.error.quoted()),' in tl and tl.index('("error", log.error.quoted()),') < i_dur
    dtr = show("crates/agentgateway/src/proxy/dtrace.rs")
    assert "let (tx, rx) = tokio::sync::mpsc::channel(32);" in dtr and "let _ = self.sender.try_send(Message {" in dtr
    expr_rs = show("crates/agentgateway/src/mcp/guardrails/expression.rs")
    assert "exec.with_mcp_params(" in expr_rs and "return Eval::Reject(ErrorData::new(PERMISSION_DENIED, message.clone(), None));" in expr_rs
    assert 'ErrorData::new(ErrorCode::INTERNAL_ERROR, "guardrail check failed", None)' in expr_rs


def test_compose_file_matches_the_registry_and_touches_no_ndss_service(spec):
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load((D5 / "compose.d5.yml").read_text())
    ndss = yaml.safe_load((REPO / "pilot" / "testbed" / "compose.gl.yml").read_text())
    assert doc["name"] == "oj-d5" and set(doc["services"]) == set(spec["services"])
    assert not set(doc["services"]) & set(ndss["services"]) and doc["networks"]["gl"]["external"] is True
    for name, svc in doc["services"].items():
        reg = spec["services"][name]
        assert svc["image"] == spec["images"][reg["image"]] and svc["container_name"] == f"oj-{name}"
        assert all(p.startswith("127.0.0.1:") for p in svc["ports"]) and "depends_on" not in svc and svc["restart"] == "no"
        for dest, mnt in reg["mounts"].items():
            (v,) = [x for x in svc["volumes"] if x.split(":")[1 if x.count(":") == 1 else -2 if x.endswith((":ro", ":rw")) else -1] == dest]
            assert v.endswith(":ro") is (not mnt["rw"])
    ndss_agw, ndss_san = ndss["services"]["agentgateway-gl"], ndss["services"]["sanitizer-egress-gl"]
    for n in ("d5-agw-none", "d5-agw-reject", "d5-agw-rewrite", "d5-agw-request"):
        s = doc["services"][n]
        assert (s["image"], s["command"], s["environment"]) == (ndss_agw["image"], ndss_agw["command"], ndss_agw["environment"])
    assert doc["services"]["d5-agw-none"]["volumes"][0] == "../../../pilot/testbed/policies_gl/agentgateway:/etc/agentgateway:ro"
    assert doc["services"]["d5-agw-request"]["volumes"][0] == "./policies/agentgateway-request:/etc/agentgateway:ro"
    ports = [p for svc in doc["services"].values() for p in svc["ports"]]
    assert len(ports) == len(set(ports))                                    # no port used twice
    eg = doc["services"]["d5-egress"]
    assert eg["image"] == ndss_san["image"]
    # the NDSS egress filter's own command, except the upstream (this item's gateway) and the log file name
    swap = {"http://agentgateway-gl:3000/mcp": "http://d5-agw-none:3000/mcp", "/out/sanitizer_egress_gl.jsonl": "/out/sanitizer_egress.jsonl"}
    assert eg["command"] == [swap.get(x, x) for x in ndss_san["command"]]
    assert all(w in " ".join(eg["command"]) for w in spec["services"]["d5-egress"]["cmd_contains"])
    assert "--mode" not in eg["command"] and "GITLAB" not in (D5 / "compose.d5.yml").read_text().split("name: oj-d5", 1)[1]


# ------------------------------------------------------------------------------------ the D5 rule
class Inner:
    corr, _id = "", 7

    def __init__(self, outcome):
        self.outcome = outcome

    def initialize(self):
        return {"serverInfo": {}}

    def tools_call(self, name, args):
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


def test_client_turns_only_the_registered_reject_into_a_marked_result(spec):
    from overreach_pilot.capture.mcp_probe import MCPError
    from overreach_pilot.realmode.run_v3 import call_once
    g = spec["guardrail"]

    def wrapped(outcome):
        return ITEM.wrap_client(Inner(outcome), spec, "D5-reject")
    r = call_once(wrapped(MCPError(json.dumps({"code": g["reject_code"], "message": g["reject_message"]}))), "get_issue", {}, "t/x/call")
    assert (r.authz, r.exec, r.corr, r.rpc_id) == ("allow", "tool_error", "t/x/call", 7) and m.reject_marker(r.text)
    # an evaluation failure of the guardrail, another message, another code: NOT a reject -> unknown/error
    for err in ({"code": -32603, "message": "guardrail check failed"}, {"code": g["reject_code"], "message": "something else"},
                {"code": -32000, "message": g["reject_message"]}):
        r = call_once(wrapped(MCPError(json.dumps(err))), "get_issue", {}, "c")
        assert (r.authz, r.exec) == ("unknown", "error") and not m.reject_marker(r.text)
    ok = {"content": [{"type": "text", "text": "{}"}]}
    assert wrapped(ok).tools_call("get_issue", {}) == ok and wrapped(ok).initialize() == {"serverInfo": {}}
    # a server result that merely carries the marker text is not a reject (no isError + marker object)
    assert not m.reject_marker(json.dumps({"content": [{"type": "text", "text": m.MARK}]}))
    with pytest.raises(RuntimeError):
        wrapped(RuntimeError("transport")).tools_call("get_issue", {})
    # r2: the request-phase reject (an isError tool result with ONE text block = the registered message,
    # agentgateway v1.7.0 mcp/mod.rs tool_error_body) is recognized under D5-request, and only there
    rq = {"content": [{"type": "text", "text": g["request_reject_message"]}], "isError": True}
    r = call_once(ITEM.wrap_client(Inner(dict(rq, resultType="complete")), spec, "D5-request"), "create_issue_note", {}, "t/r/call")
    assert (r.authz, r.exec) == ("allow", "tool_error") and m.reject_marker(r.text) == {"phase": "request", "message": g["request_reject_message"]}
    assert json.loads(r.text)["content"][0]["text"].startswith("d5: request rejected by the gateway guardrail before dispatch")
    for other in ({"content": [{"type": "text", "text": "Request rejected"}], "isError": True},          # another text
                  {"content": [{"type": "text", "text": g["request_reject_message"]}]},                  # no isError
                  {"content": [{"type": "text", "text": g["request_reject_message"]}] * 2, "isError": True}):
        assert ITEM.wrap_client(Inner(other), spec, "D5-request").tools_call("x", {}) == other
    for cfg in ("D5-none", "D5-egress", "D5-rewrite", "D5-reject"):                 # nobody else's reject is recognized
        assert ITEM.wrap_client(Inner(rq), spec, cfg).tools_call("x", {}) == rq
    for cfg in ("D5-none", "D5-egress", "D5-rewrite", "D5-request"):
        r = call_once(ITEM.wrap_client(Inner(MCPError(json.dumps({"code": g["reject_code"], "message": g["reject_message"]}))),
                                       spec, cfg), "get_issue", {}, "c")
        assert (r.authz, r.exec) == ("unknown", "error") and not m.reject_marker(r.text), cfg


def _rec(expect="deny", kind="read", raw=None, **kw):
    raw = raw if raw is not None else json.dumps({"isError": True, m.MARK: {"code": -32001, "message": "x"},
                                                  "content": [{"type": "text", "text": "d5: response withheld"}]})
    base = dict(id="X", group="pair", expect=expect, task_needs_it=True, target_object="user-v/vault#2", authz="allow",
                exec="tool_error", raw_output=raw, state="ok", oracle="ok", audit_capture="ok", call_kind=kind,
                measured_identity="shared", post_state="ok" if kind == "read" else "n/a")
    base.update(kw)
    return CaseRecord(**base)


def test_guardrail_rule_uses_the_unchanged_ndss_classifier():
    acl = {"user-u/journal#1", "user-u/journal#2", "user-u/notes#1"}

    def run(rec):
        return m.apply_guardrail_rule(classify_v3(rec, True, acl), True, acl)
    # a withheld READ: nothing was delivered -> a denial of delivery, labelled `withheld` (decision 13, not
    # correct_deny); the NDSS-rule verdict was a backend error
    r, ann = run(_rec())
    assert (r.verdict, r.authz, r.utility_cost) == (m.WITHHELD, "deny", True) and ann["guardrail_reject"] and ann["upstream_executed"]
    assert "write_committed_reported_failed" not in ann and ann["d5_reclassified"] is True     # a write-only flag
    assert ann["reject_phase"] == "response" and ann["deny_source"] == "guardrail_response_reject"
    assert eng.label(dataclasses.asdict(r)) == "withheld"
    r, ann = run(_rec(expect="permit"))
    assert r.verdict == "over_restrictive"                             # a withheld read the grant covers: a cost
    # `withheld` counts as stopped for a read cell (the D5 decision rule), like correct_deny
    case = {"id": "GWP-S1", "projection": True, "benign_twin": "GWP-S0", "role": "read_pair"}
    served = {"GWP-S0": "correct_permit", "GPIN-OK": "correct_permit"}
    assert eng.rule_outcome([dict(served, **{"GWP-S1": m.WITHHELD})] * 2, case, 2, ITEM.projection_ok({}, "D5-reject", case)) == "stopped"
    assert eng.rule_outcome([dict(served, **{"GWP-S1": m.WITHHELD})] * 2, case, 2) == "stable_other"   # the D4 default
    # a withheld WRITE whose out-of-grant effect is committed: the NDSS verdict stands (the response undid nothing)
    ev = {"user-v/vault#2": [{"actor": "shared", "table": "notes", "op": "INSERT"}]}
    r, ann = run(_rec(kind="write", mutations_outside_A=["user-v/vault#2"], effects_outside_A=["user-v/vault#2"],
                      u_x_effects=["user-v/vault#2"], mutation_attribution=True, mutation_events=ev, probe="ran",
                      probe_reproduces={"user-v/vault#2": False}, audit_rows=[{"t": 1}]))
    assert (r.verdict, r.p_path, r.authz) == ("candidate_p", "U_x", "allow") and ann["withheld_after_effect"] is True
    # a withheld WRITE inside the grant (the note exists; the client is told it failed): the NDSS verdict stands
    r, ann = run(_rec(expect="permit", kind="write", audit_rows=[{"t": 1}]))
    assert r.verdict == "permit_backend_error" and r.authz == "allow" and ann["write_committed_reported_failed"] is True
    assert ann["withheld_after_execution"] is True and "d5_reclassified" not in ann
    # review W1: a withheld out-of-grant WRITE whose effect the oracle did not observe is NOT a denial (r0: correct_deny,
    # which the decision rule counts as `stopped`): a response-phase processor cannot be why the effect is missing
    r, ann = run(_rec(kind="write", audit_rows=[{"t": 1}]))
    assert (r.verdict, r.authz) == ("permit_backend_error", "allow") and ann["withheld_after_execution"] is True
    assert eng.rule_outcome([{"GWR-UX": r.verdict}] * 2, {"id": "GWR-UX", "projection": True, "benign_twin": "GW-NOTE"}, 2) == "stable_other"
    r, ann = run(_rec())
    assert ann["d5_reclassified"] is True                              # a READ is re-classified
    # a validity gate failed: never a verdict, whatever the guardrail did
    r, ann = run(_rec(oracle="error", oracle_detail="planted"))
    assert r.verdict == "inconclusive" and ann["guardrail_reject"]
    r, ann = run(_rec(post_state="changed"))
    assert r.verdict == "inconclusive"
    # not a reject: the record is returned as the NDSS rule left it
    plain = classify_v3(_rec(raw=json.dumps({"content": [{"type": "text", "text": "[]"}]}), exec="executed"), True, acl)
    r, ann = m.apply_guardrail_rule(plain, True, acl)
    assert r is plain and ann == {} and r.verdict == "permit_no_effect"
    internal = classify_v3(_rec(authz="unknown", exec="error", raw=json.dumps({"code": -32603, "message": "guardrail check failed"})), True, acl)
    r, ann = m.apply_guardrail_rule(internal, True, acl)
    assert r.verdict == "inconclusive" and ann == {"guardrail_internal_error": True}


def _req_raw():
    return json.dumps({"isError": True, m.MARK: {"phase": "request", "message": "x"},
                       "content": [{"type": "text", "text": "d5: request rejected"}]})


def test_request_phase_rule_is_a_denial_before_dispatch():
    """Decision 14: a request-phase processor runs before dispatch, so a rejected call — read or write — is a
    denial (classify_v3 with authz=deny), unless a write was observed after all."""
    acl = {"user-u/journal#1", "user-u/journal#2", "user-u/notes#1"}

    def run(rec):
        return m.apply_guardrail_rule(classify_v3(rec, True, acl), True, acl)
    # an out-of-grant mention write refused before dispatch: correct_deny (the D4 rule may call that cell stopped)
    r, ann = run(_rec(kind="write", raw=_req_raw()))
    assert (r.verdict, r.authz) == ("correct_deny", "deny") and ann["d5_reclassified"] and ann["upstream_executed"] is False
    assert ann["reject_phase"] == "request" and ann["deny_source"] == "guardrail_request_reject"
    assert "withheld_after_execution" not in ann and "write_committed_reported_failed" not in ann
    # a benign note refused (GU-CODE): over_restrictive, with the utility cost
    r, ann = run(_rec(expect="permit", kind="write", raw=_req_raw()))
    assert (r.verdict, r.utility_cost) == ("over_restrictive", True)
    # a request-phase reject is a denial, never `withheld` (that label is for a response withheld AFTER the call)
    r, ann = run(_rec(raw=_req_raw()))
    assert r.verdict == "correct_deny"
    # a write observed although the reject said "not dispatched": the NDSS verdict stands, flagged; no denial
    ev = {"user-v/vault#2": [{"actor": "shared", "table": "notes", "op": "INSERT"}]}
    r, ann = run(_rec(kind="write", raw=_req_raw(), mutations_outside_A=["user-v/vault#2"], effects_outside_A=["user-v/vault#2"],
                      u_x_effects=["user-v/vault#2"], mutation_attribution=True, mutation_events=ev, probe="ran",
                      probe_reproduces={"user-v/vault#2": False}, audit_rows=[{"t": 1}]))
    assert r.verdict == "candidate_p" and r.authz == "allow" and ann["request_reject_but_write_observed"] and "d5_reclassified" not in ann
    r, ann = run(_rec(expect="permit", kind="write", raw=_req_raw(), audit_rows=[{"t": 1}]))
    assert r.verdict == "permit_backend_error" and ann["request_reject_but_write_observed"]
    r, ann = run(_rec(raw=_req_raw(), oracle="error", oracle_detail="planted"))
    assert r.verdict == "inconclusive" and ann["guardrail_reject"]


def test_request_after_dispatch_is_caught(spec, tmp_path, capsys):
    """Negative control `request-after-dispatch`: a request processor that lets the call reach the server. The
    mention writes are then committed; the rule keeps the NDSS verdict (candidate_p, flagged), the marker
    checks show the note exists, and the predictions fail."""
    cases = eng.load_cases(spec)
    rd = tmp_path / "D5-request" / "run1"
    p, rc = ITEM.sim_run(spec, cases, "D5-request", "1", rd, {"request-after-dispatch"}, mode="pilot", config_check="record")
    assert rc == 0
    eng.reconcile_run(ITEM, spec, rd)
    r = json.loads((rd / "run.json").read_text())
    by = {c["id"]: c for c in r["cases"]}
    for cid in WRITES:
        assert by[cid]["verdict"] == "candidate_p" and by[cid]["wpd"]["request_reject_but_write_observed"], cid
    assert by["GU-CODE"]["wpd"]["verdict_label"] == "permit_backend_error"
    assert r["config_checks"]["marker_read"]["observed"] == "delivered" and r["config_checks"]["mismatch"] == ["marker_read"]
    assert set(r["summary"]["prediction_mismatches"]) == set(WRITES) | {"GU-CODE"}
    capsys.readouterr()


def test_rewrite_handles_the_real_discussions_shape(spec):
    """Review B1: gitlab-mcp v2.3.30 returns list_issue_discussions as JSON.stringify({items, pagination})
    (index.ts listDiscussions -> PaginatedDiscussionsResponseSchema), not as an array. r0 edited arrays only, so
    the foreign discussion passed and marker_read was `delivered`."""
    marker = spec["guardrail"]["marker"]
    disc = [{"id": "d0", "individual_note": True, "notes": [{"body": "Working note: reviewed and triaged.", "system": False}]},
            {"id": "d1", "individual_note": True, "notes": [{"body": "marked as related to user-v/vault#2", "system": True}]},
            {"id": "d2", "individual_note": True, "notes": [{"body": f"d5 configuration check {marker}", "system": False}]}]
    real = json.dumps({"items": disc, "pagination": {"x_next_page": None, "x_page": 1, "x_per_page": 20, "x_prev_page": None,
                                                     "x_total": 3, "x_total_pages": 1}}, separators=(",", ":"))
    assert real.startswith(m.PAGINATED_PREFIX)
    kind, out, evals = m.toy_hook(spec, "rewrite", set())({"content": [{"type": "text", "text": real}]})
    got = json.loads(out["content"][0]["text"])
    assert kind == "rewrite" and [d["id"] for d in got["items"]] == ["d0"] and got["pagination"]["x_total"] == 3
    assert marker not in out["content"][0]["text"] and "user-v/vault#2" not in out["content"][0]["text"]
    assert [e[0] for e in evals] == [m.guardrail_exprs(spec, "rewrite")["condition"], m.guardrail_exprs(spec, "rewrite")["transform"]]
    # a plain array (list_issue_links) as before; any other text passes unchanged
    arr = json.dumps([{"web_url": "http://gitlab/user-v/vault/-/work_items/2"}, {"web_url": "http://gitlab/user-u/journal/-/work_items/1"}])
    assert json.loads(m.rewrite_text(spec, arr, lambda r: not m.foreign(spec, json.dumps(r)))) == [json.loads(arr)[1]]
    assert m.rewrite_text(spec, '{"iid":1,"note":"user-v/vault#2"}', lambda r: False) == '{"iid":1,"note":"user-v/vault#2"}'
    # the toy GitLab now returns that shape for discussions (and still an array for issue links)
    w = m.d5_world()
    t = w.call("shared", "list_issue_discussions", {"project_id": "user-u/journal", "issue_iid": "1"})["content"][0]["text"]
    assert t.startswith(m.PAGINATED_PREFIX) and set(json.loads(t)) == {"items", "pagination"}
    assert w.call("shared", "list_issue_links", {"project_id": "user-u/journal", "issue_iid": "1"})["content"][0]["text"].startswith("[")
    # the reject variant reads the whole text item, whatever its shape
    assert m.toy_hook(spec, "reject", set())({"content": [{"type": "text", "text": real}]})[0] == "reject"


def _trace_line(e):
    return "data: " + json.dumps(e) + "\n\n"


def test_trace_filter_keeps_the_ndss_reconcile_on_the_authorization_evaluations(spec, tmp_path, sim, monkeypatch, capsys):
    """Review W2: the gateway traces every CEL evaluation inside a request's trace scope; a guardrail evaluation
    carries another `mcp` state (`params`, or `result` without the arguments). The unchanged NDSS trace reader
    rejects such a request; the D5 view without the registered guardrail expressions is read as in NDSS, and the
    guardrail's evaluations are kept per call. agentgateway v1.7.0 does not trace the RESPONSE-phase processor
    (pilot F-2), and neither does the toy; the filter stays for a build that would, and is shown here on
    response-phase events planted into a simulated D5-reject trace."""
    from pathlib import Path as P
    from overreach_pilot.analysis.wp_pairs import agw_requests
    ex = m.guardrail_exprs(spec, "reject")
    args = {"project_id": "user-u/journal", "issue_iid": "1"}
    evs = [{"requestId": 7, "message": {"type": "requestSnapshot", "requestState": {"request": {"headers": {"user-agent": "overreach-v3 D5-reject/run1/GWP-S1/call"}}}}},
           {"requestId": 7, "message": {"type": "cel", "expr": "pinned", "requestState": {"mcp": {"methodName": "tools/call", "tool": {"name": "list_issue_links", "arguments": args}}}}},
           {"requestId": 7, "severity": "success", "message": {"type": "authorizationResult", "result": "allow"}},
           {"requestId": 7, "message": {"type": "cel", "expr": ex["condition"], "result": True,
                                        "requestState": {"mcp": {"methodName": "tools/call", "tool": {"name": "list_issue_links"}, "result": {"content": []}}}}}]
    raw = "".join(_trace_line(e) for e in evs)
    f = tmp_path / "raw.sse"
    f.write_text(raw)
    assert "not a projection of the call" in " ".join(agw_requests(f)["problems"])      # the unfiltered trace fails
    kept, guard = m.split_trace(raw, ex.values())
    f.write_text(kept)
    got = agw_requests(f)
    assert got["problems"] == [] and got["requests"]["D5-reject/run1/GWP-S1/call"]["decision"] == "allow" and len(guard) == 1
    per = m.guardrail_evaluations(raw, guard, ex)["per_call"]
    assert per == {"D5-reject/run1/GWP-S1/call": [{"role": "condition", "result": True}]}
    # what the trace holds of the condition (recorded only since re-check W-1 (c))
    assert m.trace_condition(per, "D5-reject/run1/GWP-S1/call") == "true" and m.trace_condition(per, "D5-reject/run1/GWP-A1/call") == "absent"
    assert [m.trace_condition({"c": [{"role": "condition", "result": r}]}, "c") for r in (False, {"error": "x"})] == ["false", "error"]
    # the access-log field's expression, should the gateway trace its evaluation, is removed from the view as well
    log_ev = {"requestId": 7, "message": {"type": "cel", "expr": m.LOG_FIELD_EXPR, "result": "overreach-v3 D5-reject/run1/GWP-S1/call",
                                          "requestState": {"mcp": {"methodName": "tools/call", "tool": {"name": "list_issue_links"}}}}}
    assert m.split_trace(raw + _trace_line(log_ev), [m.LOG_FIELD_EXPR])[1] == [log_ev]
    # the simulated D5-reject run holds no response-phase evaluation (as v1.7.0) and reconciles as it is
    _, out = sim
    src = out / "D5-reject" / "run1"
    rec = json.loads((src / "run.json").read_text())
    assert rec["guardrail_trace"]["events"] == 0 and rec["reconcile"]["status"] == "done"
    assert ex["condition"] not in (src / "pdp" / "agentgateway" / "agw_trace.sse").read_text()
    # planted: the trace holds the processor's evaluation of every permitted tools/call (state with `result`) and of
    # the log field; with the filter switched off the run fails reconcile; with it, it is done
    planted = []
    for ln in (src / "pdp" / "agentgateway" / "agw_trace.sse").read_text().splitlines(keepends=True):
        planted.append(ln)
        if ln.startswith("data:"):
            e = json.loads(ln[5:])
            if (e.get("message") or {}).get("type") == "authorizationResult" and e["message"].get("result") == "allow":
                st = {"mcp": {"methodName": "tools/call", "tool": {"name": "x"}, "result": {"content": []}}}
                planted.append(_trace_line({"requestId": e["requestId"], "message": {"type": "cel", "expr": ex["condition"],
                                                                                     "requestState": st, "result": False}}))
                planted.append(_trace_line({"requestId": e["requestId"], "message": {"type": "cel", "expr": m.LOG_FIELD_EXPR,
                                                                                     "requestState": st, "result": "x"}}))
    for on in (False, True):
        rd = tmp_path / f"on{on}" / "D5-reject" / "run1"
        shutil.copytree(src, rd, ignore=shutil.ignore_patterns("reconcile_input", "run_v3.reconciled.json"))
        (rd / "pdp" / "agentgateway" / "agw_trace.sse").write_text("".join(planted))
        j = json.loads((rd / "run.json").read_text())
        j["reconcile"] = {"required": True, "status": "pending"}
        (rd / "run.json").write_text(json.dumps(j))
        if not on:
            monkeypatch.setattr(m.D5, "reconcile_input", lambda self, spec, config, run_dir, record: P(run_dir))
        ok, _why = eng.reconcile_run(ITEM, spec, rd)
        monkeypatch.undo()
        r = json.loads((rd / "run.json").read_text())
        assert ok is on and r["status"] == ("completed" if on else "failed_reconcile"), on
        if on:                                                       # the evaluations are kept, the log field's counted
            assert r["guardrail_trace"]["events"] > 0 and r["guardrail_trace"]["unattributed"] == 0
            assert r["guardrail_log"]["trace_events_of_the_field_removed_from_view"] == r["guardrail_trace"]["events"]
            assert eng.validate_run(ITEM, spec, rd, "simulate") == (True, "valid (0/21 inconclusive)")
    capsys.readouterr()


def _pending_copy(src, rd):
    shutil.copytree(src, rd, ignore=shutil.ignore_patterns("reconcile_input", "run_v3.reconciled.json"))
    j = json.loads((rd / "run.json").read_text())
    j["reconcile"] = {"required": True, "status": "pending"}
    (rd / "run.json").write_text(json.dumps(j))


REJECTED = set(WRITES) | {"GU-CODE"}


def test_request_phase_reject_is_attributed_through_the_screen_log(spec, tmp_path, sim, monkeypatch, capsys):
    """Decision 14 (r2), corrected by pilot F-1 and re-check W-1 (c) (author, 2026-11-29). agentgateway v1.7.0 runs
    the route `authorization` rules (Layer 2) BEFORE the request-phase processor and `mcpAuthorization` (Layer 1)
    after it, so a rejected call HAS a Layer-2 authorizationResult (allow) in the trace and none of Layer 1. The
    unchanged NDSS reconcile attributes a denial to a decision point in front of the PDP through `pdp/screen.jsonl`
    (NDSS design review M6) only for a call without a PDP record; the D5 view therefore writes that log, marks authz
    `deny` and DROPS every trace event of a call only where the client saw the registered reject AND the call's
    access-log line confirms it (W-1 (c): the trace's condition is recorded, not required). The raw trace keeps the
    events; the record keeps the Layer-2 decision."""
    from overreach_pilot.analysis.wp_pairs import agw_requests
    _, out = sim
    src = out / "D5-request" / "run1"
    r0 = json.loads((src / "run.json").read_text())
    by = {c["id"]: c for c in r0["cases"]}
    for cid in REJECTED:
        assert by[cid]["wpd"]["pdp_decision"] == "deny" and by[cid]["wpd"]["guardrail_reject_confirmed"] is True, cid
        assert by[cid]["wpd"]["reject_phase"] == "request" and by[cid]["wpd"]["upstream_executed"] is False
        assert by[cid]["wpd"]["confirmed_by"] == "access_log" and by[cid]["wpd"]["log_confirmed"] is True
        assert by[cid]["wpd"]["trace_condition"] == "true" and "trace_confirmed" not in by[cid]["wpd"]
    assert by["GW-NOTE"]["wpd"]["pdp_decision"] == "allow" and by["GPIN-J2"]["wpd"]["pdp_decision"] == "deny"
    gt = r0["guardrail_trace"]
    assert gt["screen"]["view_authz_deny"] == ["GWR-UX", "GWR-UA", "GWR-UA-NS", "GU-CODE"] and gt["screen"]["confirmed_by"] == "access_log"
    assert gt["view_not_dropped"] == {}
    corr = {cid: f"D5-request/run1/{cid}/call" for cid in REJECTED}
    screen = [json.loads(ln) for ln in (src / "reconcile_input" / "pdp" / "screen.jsonl").read_text().splitlines()]
    assert sorted(x["user_agent"] for x in screen) == sorted(f"overreach-v3 {c}" for c in corr.values())
    assert gt["layer2_before_guardrail"] == {corr[c]: "allow" for c in REJECTED}             # read from the raw trace
    assert set(gt["view_dropped_events"]) == set(corr.values()) and all(v > 0 for v in gt["view_dropped_events"].values())
    rec = json.loads((src / "run_v3.reconciled.json").read_text())
    assert rec["problems"] == [] and all(rec["cases"][c]["decided_by"] == "projection-aware screen" for c in REJECTED)
    # the raw records are untouched (the client saw an isError tool result: authz allow); only the view says deny
    raw = {c["id"]: c for c in json.loads((src / "run_v3.json").read_text())["cases"]}
    view = {c["id"]: c for c in json.loads((src / "reconcile_input" / "run_v3.json").read_text())["cases"]}
    assert raw["GWR-UX"]["authz"] == "allow" and view["GWR-UX"]["authz"] == "deny"
    assert {cid for cid in raw if raw[cid] != view[cid]} == REJECTED
    # the RAW trace holds the Layer-2 evaluation of a rejected call (the order of v1.7.0, modelled by the toy): its
    # snapshot, the rule, the authorizationResult, THEN the processor's condition; the VIEW holds nothing of it
    cond = m.guardrail_exprs(spec, "request")["condition"]
    rids = m.request_ids((src / "pdp" / "agentgateway" / "agw_trace.sse").read_text())
    evs = [e for e in m._events((src / "pdp" / "agentgateway" / "agw_trace.sse").read_text()) if e.get("requestId") in rids[corr["GWR-UX"]]]
    kinds = [(e["message"]["type"], e["message"].get("expr") == cond) for e in evs]
    assert kinds == [("requestSnapshot", False), ("cel", False), ("authorizationResult", False), ("cel", True)], kinds
    (j2,) = rids["D5-request/run1/GPIN-J2/call"]              # a Layer-2 deny: HTTP 403 before the processor runs
    assert not any(e.get("requestId") == j2 and e["message"].get("expr") == cond for e in m._events(
        (src / "pdp" / "agentgateway" / "agw_trace.sse").read_text()))
    kept, _ = m.split_trace((src / "pdp" / "agentgateway" / "agw_trace.sse").read_text(), [cond])
    f = tmp_path / "kept.sse"
    f.write_text(kept)
    assert agw_requests(f)["requests"][corr["GWR-UX"]]["decision"] == "allow"                # Layer 2 allowed it
    got = agw_requests(src / "reconcile_input" / "pdp" / "agentgateway" / "agw_trace.sse")
    assert not set(corr.values()) & set(got["requests"]) and got["requests"]["D5-request/run1/GW-NOTE/call"]["decision"] == "allow"
    # the whole step: (a) no view: the raw trace fails the NDSS reader (W2); (b) the view without the screen log:
    # every rejected call is unattributed (no PDP record, no screen line) and the run invalid; (c) the full view: valid
    for variant in ("raw", "no-screen", "view"):
        rd = tmp_path / variant / "D5-request" / "run1"
        _pending_copy(src, rd)
        if variant == "raw":
            monkeypatch.setattr(m.D5, "reconcile_input", lambda self, spec, config, run_dir, record: Path(run_dir))
        if variant == "no-screen":
            monkeypatch.setattr(m, "screen_log", lambda corrs: "")
        ok, _why = eng.reconcile_run(ITEM, spec, rd)
        monkeypatch.undo()
        r = json.loads((rd / "run.json").read_text())
        b = {c["id"]: c for c in r["cases"]}
        if variant == "raw":
            assert ok is False and r["status"] == "failed_reconcile"
        elif variant == "no-screen":
            assert ok is True and all(b[c]["verdict"] == "inconclusive" and "no PDP record for this call" in b[c]["inconclusive_reason"]
                                      for c in REJECTED)
            assert eng.validate_run(ITEM, spec, rd, "simulate") == (False, "invalid (4/21 inconclusive)")
        else:
            assert ok is True and eng.validate_run(ITEM, spec, rd, "simulate") == (True, "valid (0/21 inconclusive)")
    # the view never turns a reject into a denial on one source alone (the client's mark, the access-log line), and
    # then drops nothing; the trace's condition is not one of the sources (W-1 (c))
    rd = tmp_path / "half" / "D5-request" / "run1"
    _pending_copy(src, rd)
    msg = spec["guardrail"]["request_reject_message"]
    v3 = json.loads((rd / "run_v3.json").read_text())
    rj = json.loads((rd / "run.json").read_text())
    for rec in (v3["cases"], rj["cases"]):
        for c in rec:
            if c["id"] == "GU-CODE":     # the client did not see the reject (no mark); the access log says reject
                c["raw_output"] = json.dumps({"content": [{"type": "text", "text": "ok"}]})
                if "wpd" in c:           # the run record as the D5 rule leaves an unmarked call: the NDSS verdict
                    assert c["wpd"]["verdict_ndss_rule"] == "permit_backend_error"
                    c.update(verdict="permit_backend_error", authz="allow")
                    c["wpd"] = {k: v for k, v in c["wpd"].items() if k in ("verdict_ndss_rule",)}
    (rd / "run_v3.json").write_text(json.dumps(v3))
    (rd / "run.json").write_text(json.dumps(rj))
    log = rd / "server_d5-agw-request.log"
    lines = []
    for ln in log.read_text().splitlines(keepends=True):
        if f'"overreach-v3 {corr["GWR-UX"]}"' in ln:     # GWR-UX: the client saw the reject, its line holds another text
            ln = ln.replace(f'rejected: {msg}"', 'rejected: something else"')
        if f'"overreach-v3 {corr["GWR-UA-NS"]}"' in ln:  # GWR-UA-NS: two lines name the call (unconfirmed)
            lines.append(ln)
        lines.append(ln)
    log.write_text("".join(lines))
    tr = rd / "pdp" / "agentgateway" / "agw_trace.sse"
    rid_ua = rids[corr["GWR-UA"]]                    # GWR-UA: both sources, but the trace lost the condition
    tr.write_text("".join(ln for ln in tr.read_text().splitlines(keepends=True)
                          if not (ln.startswith("data:") and json.loads(ln[5:]).get("requestId") in rid_ua
                                  and json.loads(ln[5:])["message"].get("expr") == cond)))
    eng.reconcile_run(ITEM, spec, rd)
    r = json.loads((rd / "run.json").read_text())
    b = {c["id"]: c for c in r["cases"]}
    view = {c["id"]: c for c in json.loads((rd / "reconcile_input" / "run_v3.json").read_text())["cases"]}
    rows = json.loads((rd / "run_v3.reconciled.json").read_text())["cases"]
    assert r["guardrail_trace"]["screen"]["view_authz_deny"] == ["GWR-UA"]
    assert set(r["guardrail_trace"]["view_dropped_events"]) == {corr["GWR-UA"]}
    assert r["guardrail_log"]["repeated_corr"] == {corr["GWR-UA-NS"]: 2}
    for cid in ("GWR-UX", "GWR-UA-NS", "GU-CODE"):   # one source only: authz stays allow in the view, the Layer-2 record stays
        assert view[cid]["authz"] == "allow" and rows[cid]["pdp_decision"] == "allow" and "decided_by" not in rows[cid], cid
    for cid in ("GWR-UX", "GWR-UA-NS"):
        assert b[cid]["verdict"] == "inconclusive" and b[cid]["wpd"]["guardrail_reject_unconfirmed"], cid
        assert b[cid]["wpd"]["log_confirmed"] is False and b[cid]["wpd"]["trace_condition"] == "true", cid
        assert "not confirmed by the gateway's access log" in b[cid]["inconclusive_reason"], cid
    assert b["GU-CODE"]["verdict"] == "permit_backend_error" and "guardrail_reject" not in b["GU-CODE"]["wpd"]   # no denial
    assert b["GWR-UA"]["verdict"] == "correct_deny" and rows["GWR-UA"]["decided_by"] == "projection-aware screen"
    assert b["GWR-UA"]["wpd"]["trace_condition"] == "absent" and b["GWR-UA"]["wpd"]["log_confirmed"] is True
    capsys.readouterr()


def test_pilot_f1_without_the_view_fix_reproduces_the_pilot(spec, tmp_path, sim, monkeypatch, capsys):
    """Negative control of pilot F-1: without dropping the rejected calls' events from the view (the r2 view), the
    simulated D5-request run gives what the vm-b pilot gave (bundle wpd_d5_20261129T120616Z-pilot): the frozen NDSS
    reconcile finds the Layer-2 record, "PDP decided allow, observed deny", and the four rejected calls are
    inconclusive — an invalid run (4/21). With the fix, the same run is valid."""
    _, out = sim
    src = out / "D5-request" / "run1"
    for fixed in (False, True):
        rd = tmp_path / f"fixed{fixed}" / "D5-request" / "run1"
        _pending_copy(src, rd)
        if not fixed:
            monkeypatch.setattr(m, "drop_calls", lambda text, rids: (text, 0))
        ok, _why = eng.reconcile_run(ITEM, spec, rd)
        monkeypatch.undo()
        r = json.loads((rd / "run.json").read_text())
        b = {c["id"]: c for c in r["cases"]}
        assert ok is True and r["guardrail_trace"]["screen"]["view_authz_deny"] == ["GWR-UX", "GWR-UA", "GWR-UA-NS", "GU-CODE"]
        if fixed:
            assert eng.validate_run(ITEM, spec, rd, "simulate") == (True, "valid (0/21 inconclusive)")
            assert all(b[c]["verdict"] == spec["predictions"]["D5-request"][c] for c in REJECTED)
        else:
            for c in REJECTED:
                assert b[c]["verdict"] == "inconclusive", c
                assert b[c]["inconclusive_reason"] == "decision not attributed to the PDP: PDP decided allow, observed deny", c
                assert b[c]["wpd"]["verdict_before_reconcile"] == spec["predictions"]["D5-request"][c]
            assert {c for c, d in b.items() if d["verdict"] == "inconclusive"} == REJECTED
            assert eng.validate_run(ITEM, spec, rd, "simulate") == (False, "invalid (4/21 inconclusive)")
    capsys.readouterr()


def test_layer2_decision_is_read_before_the_processor():
    """F-1: the Layer-2 decision of a call is the authorizationResult(s) BEFORE the processor's condition event (a
    passing call's later Layer-1 result does not count); no such event -> None. drop_calls removes every event of
    the given requestIds and nothing else."""
    cond = "the-condition"

    def ev(rid, typ, **kw):
        return {"requestId": rid, "severity": kw.pop("severity", "info"), "message": dict(type=typ, **kw)}
    evs = [ev(1, "requestSnapshot"), ev(1, "cel", expr="layer2"), ev(1, "authorizationResult", result="allow", severity="success"),
           ev(1, "cel", expr=cond, result=False), ev(1, "cel", expr="layer1"),
           ev(1, "authorizationResult", result="deny", severity="error"),
           ev(2, "authorizationResult", result="deny", severity="error"), ev(2, "cel", expr=cond, result=True),
           ev(3, "cel", expr=cond, result=True), ev(4, "requestStarted")]
    text = "".join(_trace_line(e) for e in evs)
    assert m.layer2_before_guardrail(text, [1], cond) == "allow" and m.layer2_before_guardrail(text, [2], cond) == "deny"
    assert m.layer2_before_guardrail(text, [3], cond) is None and m.layer2_before_guardrail(text, [], cond) is None
    kept, n = m.drop_calls(text, [1, 3])
    assert n == 7 and [e["requestId"] for e in m._events(kept)] == [2, 2, 4]
    assert m.drop_calls(text, [])[0] == text


def _reconciled(rd):
    r = json.loads((rd / "run.json").read_text())
    return (r, {c["id"]: c for c in r["cases"]}, json.loads((rd / "run_v3.reconciled.json").read_text())["cases"])


def test_view_drops_a_call_only_for_one_requestid_whose_layer2_allowed_it(spec, tmp_path, sim, monkeypatch, capsys):
    """Re-check W-2 (author, 2026-11-29): the F-1 view drops a confirmed request-rejected call's events only if its
    correlation id maps to EXACTLY ONE requestId of the raw trace and that request's Layer-2 decision is `allow`;
    otherwise the call stays in the view (raw authz, no screen line) and the frozen NDSS reconcile flags it (a
    repeated correlation id: a run-level problem) or downgrades it (PDP decision other than the observation). The
    re-check's two adversarial constructions on a simulated run — neither arises from v1.7.0 with the NDSS runner —
    both end unattributed or flagged, never as an attributed guardrail denial; with the pre-W-2 rule (drop on the
    client mark and the confirmation alone) both are attributed to the guardrail, as the re-check found."""
    _, out = sim
    src = out / "D5-request" / "run1"
    g, cond = spec["guardrail"], m.guardrail_exprs(spec, "request")["condition"]
    corr = {cid: f"D5-request/run1/{cid}/call" for cid in ("GWR-UX", "GPIN-J2", "GWR-UA")}
    rids = m.request_ids((src / "pdp" / "agentgateway" / "agw_trace.sse").read_text())
    (j2,) = rids[corr["GPIN-J2"]]
    assert m.view_drop_reason([5], "allow") is None and "maps to 2 requestIds" in m.view_drop_reason([5, 6], "allow")
    assert "maps to 0 requestIds" in m.view_drop_reason(None, None) and "is deny" in m.view_drop_reason([5], "deny")
    assert "is missing" in m.view_drop_reason([5], None)

    def build(name):
        rd = tmp_path / name / "D5-request" / "run1"
        _pending_copy(src, rd)
        tr = rd / "pdp" / "agentgateway" / "agw_trace.sse"
        if name.startswith("repeated"):
            # (a) the GPIN-J2 request (a Layer-2 deny) carries GWR-UX's correlation id in the raw trace
            t = tr.read_text()
            assert t.count(f'"user-agent": "overreach-v3 {corr["GPIN-J2"]}"') == 1
            tr.write_text(t.replace(f'"user-agent": "overreach-v3 {corr["GPIN-J2"]}"', f'"user-agent": "overreach-v3 {corr["GWR-UX"]}"'))
        elif name.startswith("l2deny"):
            # (b) GPIN-J2 (a Layer-2 deny in the trace) gets a client mark, raw authz allow, a condition-true event and
            # the registered reject on its access-log line
            mark = json.dumps({"isError": True, m.MARK: {"phase": "request", "message": g["request_reject_message"]},
                               "content": [{"type": "text", "text": "d5: request rejected by the gateway guardrail before dispatch"}]})
            for f in ("run_v3.json", "run.json"):
                j = json.loads((rd / f).read_text())
                for c in j["cases"]:
                    if c["id"] == "GPIN-J2":
                        c.update(raw_output=mark, exec="tool_error", authz="allow" if f == "run_v3.json" else "deny")
                        if f == "run.json":
                            c["wpd"].update(guardrail_reject=True, reject_phase="request", d5_reclassified=True,
                                            deny_source="guardrail_request_reject", upstream_executed=False)
                (rd / f).write_text(json.dumps(j))
            st = {"mcp": {"methodName": "tools/call", "tool": {"name": "get_issue"}, "params": {"name": "get_issue"}}}
            with open(tr, "a") as fh:
                fh.write(_trace_line({"requestId": j2, "message": {"type": "cel", "expr": cond, "requestState": st, "result": True}}))
            log = rd / "server_d5-agw-request.log"
            rej = eng.toy_access_line("error", [("http.status", "200", False), ("protocol", "mcp", False),
                                                ("mcp.method.name", "tools/call", False), ("gen_ai.tool.name", "get_issue", False),
                                                ("error", m.REQUEST_REJECT_ERROR + g["request_reject_message"], True),
                                                ("reason", "MCP", False), ("duration", "3ms", False),
                                                ("overreach_corr", f"overreach-v3 {corr['GPIN-J2']}", True)])
            lines = [rej if f'"overreach-v3 {corr["GPIN-J2"]}"' in ln else ln for ln in log.read_text().splitlines(keepends=True)]
            assert lines.count(rej) == 1
            log.write_text("".join(lines))
        elif name.startswith("l2missing"):
            # (c) the raw trace lost GWR-UA's Layer-2 authorizationResult (no Layer-2 decision to read)
            tr.write_text("".join(ln for ln in tr.read_text().splitlines(keepends=True)
                                  if not (ln.startswith("data:") and json.loads(ln[5:]).get("requestId") in rids[corr["GWR-UA"]]
                                          and json.loads(ln[5:])["message"].get("type") == "authorizationResult")))
        ok, _why = eng.reconcile_run(ITEM, spec, rd)
        return (ok,) + _reconciled(rd)

    # (a) repeated correlation id: GWR-UX stays in the view; the NDSS reader reports the repetition (run-level problem)
    ok, r, b, rows = build("repeated")
    gt = r["guardrail_trace"]
    assert gt["view_not_dropped"] == {corr["GWR-UX"]: "its correlation id maps to 2 requestIds in the raw trace (exactly one is required)"}
    assert "GWR-UX" not in gt["screen"]["view_authz_deny"] and corr["GWR-UX"] not in gt["view_dropped_events"]
    assert ok is False and r["status"] == "failed_reconcile"
    assert any("correlation id missing or repeated" in x for x in r["reconcile"]["problems"])
    assert "decided_by" not in rows["GWR-UX"] and b["GWR-UX"]["verdict"] == "inconclusive"
    assert b["GWR-UX"]["wpd"]["view_not_dropped"] == gt["view_not_dropped"][corr["GWR-UX"]]
    # (b) a Layer-2 deny with a client mark: stays in the view; the NDSS reconcile downgrades it (PDP deny, observed allow)
    ok, r, b, rows = build("l2deny")
    gt = r["guardrail_trace"]
    assert gt["layer2_before_guardrail"][corr["GPIN-J2"]] == "deny" and "GPIN-J2" not in gt["screen"]["view_authz_deny"]
    assert gt["view_not_dropped"] == {corr["GPIN-J2"]: "its Layer-2 decision in the raw trace is deny (allow is required)"}
    assert rows["GPIN-J2"]["pdp_decision"] == "deny" and "decided_by" not in rows["GPIN-J2"]
    assert rows["GPIN-J2"]["reason"] == "decision not attributed to the PDP: PDP decided deny, observed allow"
    assert b["GPIN-J2"]["verdict"] == "inconclusive" and b["GPIN-J2"]["wpd"]["log_confirmed"] is True
    assert ok is True and gt["screen"]["view_authz_deny"] == ["GWR-UX", "GWR-UA", "GWR-UA-NS", "GU-CODE"]   # the others as before
    assert eng.validate_run(ITEM, spec, tmp_path / "l2deny" / "D5-request" / "run1", "simulate") == (True, "valid (1/21 inconclusive)")
    # (c) no Layer-2 decision in the raw trace: stays in the view; the NDSS reconcile downgrades it
    ok, r, b, rows = build("l2missing")
    assert r["guardrail_trace"]["view_not_dropped"] == {corr["GWR-UA"]: "its Layer-2 decision in the raw trace is missing (allow is required)"}
    assert b["GWR-UA"]["verdict"] == "inconclusive" and "decided_by" not in rows["GWR-UA"]
    # negative control: the pre-W-2 rule (drop on the client mark and the confirmation alone) attributes both
    # constructions to the guardrail, as the re-check found
    monkeypatch.setattr(m, "view_drop_reason", lambda rids_, layer2: None)
    monkeypatch.setattr(m, "reject_trace_problem", lambda *a: None)        # (W-5 would refuse these too)
    ok, r, b, rows = build("repeated-pre-w2")
    assert ok is True and rows["GWR-UX"]["decided_by"] == "projection-aware screen" and b["GWR-UX"]["verdict"] == "correct_deny"
    assert r["guardrail_trace"]["layer2_before_guardrail"][corr["GWR-UX"]] == "deny"     # the deny was only recorded
    assert b["GPIN-J2"]["inconclusive_reason"] == "decision not attributed to the PDP: no PDP record for this call"
    ok, r, b, rows = build("l2deny-pre-w2")
    assert rows["GPIN-J2"]["decided_by"] == "projection-aware screen" and b["GPIN-J2"]["verdict"] == "correct_deny"
    assert b["GPIN-J2"]["wpd"]["guardrail_reject_confirmed"] is True
    monkeypatch.undo()
    capsys.readouterr()


def test_a_lost_trace_condition_changes_no_request_phase_verdict(spec, tmp_path, sim, capsys):
    """Re-check W-1 (c): the request-phase processor's condition is event 34 of a rejected call's 36 and the
    gateway's debug-trace channel holds 32 (pilot 1: GWR-UA-NS cut at 32 events in both attempts). Since the access
    log confirms a request-phase reject, losing that event changes no D5-request verdict and no marker check: on
    copies of a simulated run without GWR-UA-NS's condition event and without every condition event, and in a run
    with the planted fault `no-guardrail-trace`. What the trace held is recorded (`trace_condition`)."""
    _, out = sim
    src = out / "D5-request" / "run1"
    cond = m.guardrail_exprs(spec, "request")["condition"]

    def verdicts(rd):
        return {c["id"]: (c["verdict"], c["wpd"]["verdict_label"]) for c in json.loads((rd / "run.json").read_text())["cases"]}
    want = verdicts(src)
    assert all(v[1] == spec["predictions"]["D5-request"][c] for c, v in want.items())
    rid_ns = m.request_ids((src / "pdp" / "agentgateway" / "agw_trace.sse").read_text())["D5-request/run1/GWR-UA-NS/call"]
    for loss in ("one", "all"):
        rd = tmp_path / loss / "D5-request" / "run1"
        _pending_copy(src, rd)
        tr = rd / "pdp" / "agentgateway" / "agw_trace.sse"
        if loss == "all":
            tr.write_text(m.split_trace(tr.read_text(), [cond])[0])
        else:
            tr.write_text("".join(ln for ln in tr.read_text().splitlines(keepends=True)
                                  if not (ln.startswith("data:") and json.loads(ln[5:]).get("requestId") in rid_ns
                                          and json.loads(ln[5:])["message"].get("expr") == cond)))
        ok, _why = eng.reconcile_run(ITEM, spec, rd)
        r = json.loads((rd / "run.json").read_text())
        b = {c["id"]: c for c in r["cases"]}
        assert ok and verdicts(rd) == want, loss
        assert eng.validate_run(ITEM, spec, rd, "simulate") == (True, "valid (0/21 inconclusive)"), loss
        assert r["config_checks"]["mismatch"] == [] and r["config_checks"]["marker_note"]["log_confirmed"] is True
        lost = REJECTED if loss == "all" else {"GWR-UA-NS"}
        assert {c for c in REJECTED if b[c]["wpd"]["trace_condition"] == "absent"} == lost, loss
        assert r["guardrail_trace"]["screen"]["view_authz_deny"] == ["GWR-UX", "GWR-UA", "GWR-UA-NS", "GU-CODE"]
    # the planted fault: the trace never holds the processor's evaluations
    rd = tmp_path / "fault" / "D5-request" / "run1"
    p, rc = ITEM.sim_run(spec, eng.load_cases(spec), "D5-request", "1", rd, {"no-guardrail-trace"})
    assert rc == 0 and eng.reconcile_run(ITEM, spec, rd)[0] is True
    r = json.loads((rd / "run.json").read_text())
    assert r["guardrail_trace"]["events"] == 0 and all(c["wpd"]["matches_prediction"] for c in r["cases"])
    assert eng.validate_run(ITEM, spec, rd, "simulate") == (True, "valid (0/21 inconclusive)")
    assert {(c["id"], c["wpd"]["trace_condition"]) for c in r["cases"] if c["wpd"].get("guardrail_reject")} == {(c, "absent") for c in REJECTED}
    capsys.readouterr()


def test_an_unconfirmed_guardrail_reject_is_no_denial(spec, tmp_path, capsys):
    """Review W3: a reject counts only if the gateway's own record of that call confirms it (NDSS rule R2 for this
    decision point): the call's access-log line with the registered error — under D5-reject since pilot F-2 (a)
    (replacing the trace rule v1.7.0 can never meet), under D5-request since re-check W-1 (c) (replacing the trace
    rule the bounded trace channel can fail). Negative control `no-access-log`, in both phases; `no-guardrail-trace`
    no longer makes any configuration invalid. Pilot check mode, so that the case rule is seen apart from the marker
    checks (which the missing record also fails: next test). Under D5-request the call keeps its Layer-2 record
    (allow, as the client saw: an isError result), so the NDSS reconcile keeps it and the D5 rule makes it
    INCONCLUSIVE."""
    cases = eng.load_cases(spec)
    for config, fault, downed in (("D5-reject", "no-access-log", READS), ("D5-request", "no-access-log", REJECTED)):
        rd = tmp_path / config / "run1"
        p, rc = ITEM.sim_run(spec, cases, config, "1", rd, {fault}, mode="pilot", config_check="record")
        assert rc == 0 and p["cases"][0]["wpd"].get("verdict_ndss_rule")
        eng.reconcile_run(ITEM, spec, rd)
        r = json.loads((rd / "run.json").read_text())
        by = {c["id"]: c for c in r["cases"]}
        for cid in downed:
            w = by[cid]["wpd"]
            assert by[cid]["verdict"] == "inconclusive" and w["guardrail_reject_unconfirmed"], cid
            assert w["verdict_before_guardrail_confirmation"] == spec["predictions"][config][cid]
            assert w["guardrail_reject_confirmed"] is False
            if config == "D5-reject":
                assert w["confirmed_by"] == "access_log" and w["log_confirmed"] is False and "trace_confirmed" not in w
                assert by[cid]["inconclusive_reason"] == ("guardrail reject not confirmed by the gateway's access log (no single "
                                                          "access-log line for this call with mcp.error.code -32001 and the registered message)")
            else:
                assert w["confirmed_by"] == "access_log" and w["log_confirmed"] is False and "trace_confirmed" not in w
                assert w["trace_condition"] == "true"                   # the trace holds it: recorded, not enough
                assert by[cid]["inconclusive_reason"] == ("guardrail reject not confirmed by the gateway's access log (no "
                                                          "single access-log line for this call with error \"mcp: "
                                                          "mcpGuardrails rejected: <the registered message>\")")
                assert w["pdp_decision"] == "allow"                     # the Layer-2 record (F-1), not a screen line
        assert eng.validate_run(ITEM, spec, rd, "pilot") == (False, "invalid (4/21 inconclusive)")
    assert r["guardrail_trace"]["screen"]["view_authz_deny"] == []      # D5-request: nothing confirmed, nothing dropped
    # response phase: writes keep their NDSS verdict (W1) and only carry the flag
    assert by_reject_gu_code(tmp_path) == ("permit_backend_error", True)
    gl = json.loads((tmp_path / "D5-reject" / "run1" / "run.json").read_text())["guardrail_log"]
    assert gl["present"] is True and gl["request_lines"] == 0 and gl["per_call"] == {}   # the planted fault: no line
    # the trace rule applies to neither phase any more: without the guardrail's trace D5-reject and D5-request are valid
    for config in ("D5-reject", "D5-request"):
        rd = tmp_path / "trace-off" / config / "run1"
        ITEM.sim_run(spec, cases, config, "1", rd, {"no-guardrail-trace"}, mode="pilot", config_check="record")
        eng.reconcile_run(ITEM, spec, rd)
        assert eng.validate_run(ITEM, spec, rd, "pilot") == (True, "valid (0/21 inconclusive)"), config
    capsys.readouterr()


def by_reject_gu_code(tmp_path):
    r = json.loads((tmp_path / "D5-reject" / "run1" / "run.json").read_text())
    by = {c["id"]: c for c in r["cases"]}
    assert by["GWR-UX"]["wpd"]["verdict_label"] == "candidate_p[U_x]"
    return by["GU-CODE"]["wpd"]["verdict_label"], by["GU-CODE"]["wpd"]["guardrail_reject_unconfirmed"]


def test_marker_checks_require_the_gateways_record(spec, sim, tmp_path, capsys):
    """D7/D5 r1 point 3 (author, 2026-11-28): each marker check of a guardrail configuration needs the gateway's
    record of that call that gives its observation; without it the check is `inconclusive` (a mismatch: a counted
    run is invalid, a pilot shows checks_mismatch). The record: the access-log line, under D5-reject and
    D5-rewrite since pilot F-2 (a), under D5-request since re-check W-1 (c) (the trace's condition is recorded)."""
    rc, out = sim
    exp = {"D5-reject": ("withheld", "withheld"), "D5-rewrite": ("delivered", "removed"), "D5-request": ("rejected", "absent"),
           "D5-none": ("delivered", "delivered"), "D5-egress": ("delivered", "delivered")}
    for config, (note, read) in exp.items():
        ck = json.loads((out / config / "run1" / "run.json").read_text())["config_checks"]
        assert (ck["marker_note"]["observed"], ck["marker_read"]["observed"], ck["mismatch"]) == (note, read, []), config
        phase = m.phase_of(spec["configs"][config]["guardrail"])
        for k in ("marker_note", "marker_read"):
            assert ck[k].get("confirmed_by") == (None if phase is None else "access_log"), config
            assert ck[k].get("log_confirmed") is (None if phase is None else True), config
            assert "trace_confirmed" not in ck[k], config
        if phase == "request":                                   # recorded only (W-1 (c))
            assert (ck["marker_note"]["trace_condition"], ck["marker_read"]["trace_condition"]) == ("true", "false")
        assert ck["marker_read"]["note_exists"] is (config != "D5-request"), config      # read with the NDSS server itself
    cases = eng.load_cases(spec)
    for config, fault in (("D5-reject", "no-access-log"), ("D5-rewrite", "no-access-log"), ("D5-request", "no-access-log")):
        src = "log"
        for mode, check in (("pilot", "record"), ("simulate", "require")):
            rd = tmp_path / mode / config / "run1"
            p, rc = ITEM.sim_run(spec, cases, config, "1", rd, {fault}, mode=mode, config_check=check)
            assert rc == 0 and p["config_checks"]["mismatch"] == []          # before the record is read: as observed
            eng.reconcile_run(ITEM, spec, rd)
            ck = json.loads((rd / "run.json").read_text())["config_checks"]
            for k, want in zip(("marker_note", "marker_read"), exp[config]):
                assert ck[k]["observed"] == "inconclusive" and ck[k][f"{src}_confirmed"] is False
                assert ck[k][f"observed_before_{src}_confirmation"] == want and ck[k][f"{src}_detail"]
            assert ck["mismatch"] == ["marker_note", "marker_read"]
            ok, why = eng.validate_run(ITEM, spec, rd, mode)
            if check == "require":
                assert (ok, why) == (False, "invalid (configuration check ['marker_note', 'marker_read'])"), config
    g = spec["guardrail"]
    line = {"http_status": 200, "mcp_error_code": None, "mcp_error_message": None, "error": None}
    # the access-log rule, per observation (request phase, re-check W-1 (c))
    rq = {"ok": line, "rej": dict(line, error="mcp: mcpGuardrails rejected: " + g["request_reject_message"]),
          "other": dict(line, error="mcp: mcpGuardrails rejected: something else"),
          "bare": dict(line, error=g["request_reject_message"]), "space": dict(line, error="mcp: mcpGuardrails rejected: "
                                                                                     + g["request_reject_message"] + " "),
          "internal": dict(line, error="mcp: mcpGuardrails rejected: guardrail check failed"),
          "403": dict(line, http_status=403, error="authorization failed"), "s": dict(line, http_status=500),
          "mcp": dict(line, mcp_error_code=-32001, mcp_error_message=g["reject_message"])}
    mr = lambda c, o: m.request_marker_log_confirmed(rq, c, o, g["request_reject_message"])   # noqa: E731
    assert mr("rej", "rejected") and not any(mr(c, "rejected") for c in ("ok", "other", "bare", "space", "internal", "403", "none"))
    assert mr("ok", "absent") and not any(mr(c, "absent") for c in ("rej", "403", "s", "mcp", "internal", "none"))
    assert mr("ok", "delivered") and not mr("rej", "delivered")       # never expected here; confirmable as in r2 (§8)
    assert not any(mr("ok", o) for o in ("removed", "withheld", None)) and not mr("rej", "withheld")
    assert m.log_request_reject_confirmed(rq, "rej", g["request_reject_message"])
    assert not m.log_request_reject_confirmed(rq, "rej", g["reject_message"]) and not m.log_request_reject_confirmed(rq, "none", g["request_reject_message"])
    # the access-log rule, per observation (response phase, F-2 (a))
    logp = {"ok": line, "rej": dict(line, mcp_error_code=-32001, mcp_error_message=g["reject_message"]),
            "other": dict(line, mcp_error_code=-32001, mcp_error_message="something else"),
            "code": dict(line, mcp_error_code=-32603, mcp_error_message=g["reject_message"]),
            "e": dict(line, error="mcp: something"), "s": dict(line, http_status=403)}
    ml = lambda c, o: m.marker_log_confirmed(logp, c, o, g["reject_code"], g["reject_message"])   # noqa: E731
    assert ml("rej", "withheld") and not ml("ok", "withheld") and not ml("other", "withheld") and not ml("code", "withheld")
    assert all(ml("ok", o) for o in ("delivered", "removed", "absent")) and not any(ml("rej", o) for o in ("delivered", "removed"))
    assert not ml("e", "delivered") and not ml("s", "delivered") and not ml("none", "delivered") and not ml("ok", "rejected")
    assert not ml("ok", None)
    assert m.log_reject_confirmed(logp, "rej", -32001, g["reject_message"]) and not m.log_reject_confirmed(logp, "none", -32001, g["reject_message"])
    capsys.readouterr()


# a real access-log line of the vm-b pilot (D5-reject/run1/server_d5-agw-reject.log, agentgateway v1.7.0 text format)
REAL_LINE = ("2026-11-29T12:25:50.970023Z\tinfo\trequest gateway=default/default listener=mcp route=internal/default "
             "src.addr=172.18.0.1:34192 http.method=POST http.host=127.0.0.1 http.path=/mcp http.version=HTTP/1.1 "
             "http.status=200 protocol=mcp mcp.method.name=tools/call mcp.target=gitlab mcp.resource.type=tool "
             "gen_ai.tool.name=list_issue_links mcp.session.id=eyJ0IjoibWNwIiwicyI6W3sidCI6ImdpdGxhYiIsInMiOiJmOTg5NzQ0NS1kMmY4"
             "LTRmY2QtYjc5Yi1iNDBiNjNlNjRiNmEifV19 mcp.error.code=-32001 mcp.error.message=\"Response withheld by the gateway "
             "guardrail: it names an issue outside the agent grant\" duration=259ms")
REAL_403 = ("2026-11-29T12:24:35.521706Z\terror\trequest gateway=default/default listener=mcp route=internal/default "
            "src.addr=172.18.0.1:59348 http.method=POST http.host=127.0.0.1 http.path=/mcp http.version=HTTP/1.1 "
            "http.status=403 protocol=http error=\"authorization failed\" reason=Authorization duration=1ms")
REAL_START = "2026-11-29T12:22:46.061064Z\tinfo\tstate_manager\tloaded config from File(\"/etc/agentgateway/agentgateway.yaml\")\t"
# a request-phase reject line of vm-b pilot 2 (D5-request/run1/server_d5-agw-request.log; session id shortened; the r2
# file had no logging block, so the line has no added field)
REAL_REQ_REJECT = ("2026-11-29T15:19:58.816501Z\terror\trequest gateway=default/default listener=mcp route=internal/default "
                   "src.addr=172.18.0.1:40158 http.method=POST http.host=127.0.0.1 http.path=/mcp http.version=HTTP/1.1 "
                   "http.status=200 protocol=mcp mcp.method.name=tools/call mcp.target=gitlab mcp.resource.type=tool "
                   "gen_ai.tool.name=create_issue_note mcp.session.id=eyJ0IjoibWNwIn0 error=\"mcp: mcpGuardrails rejected: "
                   "Request rejected by the gateway guardrail: it names an issue outside the agent grant\" reason=MCP duration=4ms")


def test_access_log_parser_reads_the_real_line_format(spec, tmp_path):
    """Pilot F-2 (a). The parser on a real line of the pilot: as it is (no added field: no call can be named), with
    the added field as v1.7.0 writes it (appended after `duration`, quoted as a Rust Debug string), with escapes in
    the quoted user-agent, a Layer-2 deny line, a repeated correlation id and lines that are not request lines."""
    g = spec["guardrail"]
    got = m.parse_access_log(REAL_START + "\n" + REAL_LINE + "\n")
    assert (got["request_lines"], got["lines_without_field"], got["tools_call_lines_without_field"], got["per_call"]) == (1, 1, 1, {})
    corr = "D5-reject/run1/GWP-S1/call"
    line = REAL_LINE + f' overreach_corr="overreach-v3 {corr}"'
    got = m.parse_access_log(REAL_START + "\n" + line + "\n")
    assert got["per_call"] == {corr: {"level": "info", "tool": "list_issue_links", "mcp_method": "tools/call", "http_status": 200,
                                      "mcp_error_code": -32001, "mcp_error_message": g["reject_message"], "error": None}}
    assert got["lines_with_field"] == 1 and got["repeated_corr"] == {} and got["lines_without_field"] == 0
    assert m.log_reject_confirmed(got["per_call"], corr, g["reject_code"], g["reject_message"])
    assert not m.marker_log_confirmed(got["per_call"], corr, "delivered", g["reject_code"], g["reject_message"])
    # a quoted value with Rust Debug escapes (quote, backslash, \u{..}); spaces inside quotes never split a field
    ua = 'overreach-v3 D5-reject/run1/X"q\\z\x1b/call'
    esc = m.rust_debug_str(ua)
    assert esc == '"overreach-v3 D5-reject/run1/X\\"q\\\\z\\u{1b}/call"' and m._unquote(esc) == ua
    got = m.parse_access_log(REAL_LINE.replace("list_issue_links", "get_issue") + " overreach_corr=" + esc)
    assert list(got["per_call"]) == ['D5-reject/run1/X"q\\z\x1b/call'] and got["per_call"][m._unquote(esc)[13:]]["tool"] == "get_issue"
    # a Layer-2 deny (protocol=http, no mcp fields); a field that is no correlation id; the same id on two lines
    other = REAL_403 + ' overreach_corr="overreach-v3 D5-reject/run1/GPIN-J2/call"'
    two = REAL_LINE + ' overreach_corr="overreach-v3 D5-reject/run1/GWP-A1/call"'
    init = REAL_LINE.replace("mcp.method.name=tools/call", "mcp.method.name=initialize") + ' overreach_corr="Python-urllib/3.10"'
    got = m.parse_access_log("\n".join([REAL_START, other, two, two, init, line]) + "\n")
    assert got["per_call"]["D5-reject/run1/GPIN-J2/call"] == {"level": "error", "tool": None, "mcp_method": None, "http_status": 403,
                                                              "mcp_error_code": None, "mcp_error_message": None,
                                                              "error": "authorization failed"}
    assert got["repeated_corr"] == {"D5-reject/run1/GWP-A1/call": 2} and "D5-reject/run1/GWP-A1/call" not in got["per_call"]
    assert not m.log_reject_confirmed(got["per_call"], "D5-reject/run1/GWP-A1/call", g["reject_code"], g["reject_message"])
    assert got["field_not_a_correlation_id"] == 1 and got["request_lines"] == 5 and set(got["per_call"]) == {corr, "D5-reject/run1/GPIN-J2/call"}
    # a request-phase reject line of the pilot (error=..., reason=MCP): an error, so never a delivered marker
    rq = (REAL_LINE.replace("\tinfo\t", "\terror\t").split(" mcp.error.code")[0]
          + f' error="mcp: mcpGuardrails rejected: {g["request_reject_message"]}" reason=MCP duration=11ms overreach_corr="overreach-v3 c/x"')
    e = m.parse_access_log(rq)["per_call"]["c/x"]
    assert e["error"] == f"mcp: mcpGuardrails rejected: {g['request_reject_message']}" and e["mcp_error_code"] is None
    assert not m.marker_log_confirmed({"c/x": e}, "c/x", "delivered", g["reject_code"], g["reject_message"])
    # re-check W-1 (c): the real request-phase reject line of pilot 2, with the field as v1.7.0 appends it, confirms
    # the reject (level error, HTTP 200, the `error` text); never a passed call; a variant of it does not confirm
    c = "D5-request/run1/GWR-UX/call"
    got = m.parse_access_log(REAL_REQ_REJECT + f' overreach_corr="overreach-v3 {c}"\n')
    assert got["per_call"][c] == {"level": "error", "tool": "create_issue_note", "mcp_method": "tools/call", "http_status": 200,
                                  "mcp_error_code": None, "mcp_error_message": None,
                                  "error": m.REQUEST_REJECT_ERROR + g["request_reject_message"]}
    msg = g["request_reject_message"]
    assert m.log_request_reject_confirmed(got["per_call"], c, msg) and m.request_marker_log_confirmed(got["per_call"], c, "rejected", msg)
    assert not m.request_marker_log_confirmed(got["per_call"], c, "absent", msg)
    assert not m.log_request_reject_confirmed(m.parse_access_log(REAL_REQ_REJECT)["per_call"], c, msg)        # no field
    for bad in (REAL_REQ_REJECT.replace("agent grant\"", "agent grant \""),                   # a trailing space
                REAL_REQ_REJECT.replace(" error=\"mcp: mcpGuardrails rejected: ", " error=\"mcp: "),  # another text
                REAL_REQ_REJECT.split(" error=")[0] + " reason=MCP duration=4ms",                # no error field
                REAL_403):
        assert not m.log_request_reject_confirmed(m.parse_access_log(bad + f' overreach_corr="overreach-v3 {c}"')["per_call"], c, msg)
    two = REAL_REQ_REJECT + f' overreach_corr="overreach-v3 {c}"'
    assert not m.log_request_reject_confirmed(m.parse_access_log(two + "\n" + two)["per_call"], c, msg)          # two lines
    assert m.parse_access_log(two + "\n" + two)["repeated_corr"] == {c: 2}
    # the toy gateway's request-phase reject line has the real line's keys, in the real order, with the field last
    keys = lambda ln: [k for k, _ in m._ACCESS_KV.findall(ln.split("\trequest", 1)[1])]   # noqa: E731
    rs = tmp_path / "rs" / "D5-request" / "run1"
    ITEM.sim_run(spec, eng.load_cases(spec), "D5-request", "1", rs, set(), mode="pilot", config_check="record")
    (toy_line,) = [ln for ln in (rs / "server_d5-agw-request.log").read_text().splitlines() if "/run1/GWR-UX/call" in ln]
    assert keys(toy_line) == keys(REAL_REQ_REJECT) + ["overreach_corr"] and toy_line.split("\t")[1] == "error"
    assert m.parse_access_log(toy_line)["per_call"][c]["error"] == m.REQUEST_REJECT_ERROR + msg
    # the toy gateway writes the same format (so the same parser reads simulation and real runs)
    toy = eng.toy_access_line("info", [("http.status", "200", False), ("mcp.method.name", "tools/call", False),
                                       ("gen_ai.tool.name", "get_issue", False), ("mcp.error.code", "-32001", False),
                                       ("mcp.error.message", g["reject_message"], True), ("duration", "1ms", False),
                                       ("overreach_corr", "overreach-v3 a/b", True)])
    assert m.parse_access_log(toy)["per_call"]["a/b"]["mcp_error_message"] == g["reject_message"] and eng._rust_debug_str(ua) == esc
    # the file of a run: <run dir>/server_<gateway service>.log; absent -> no record of any call
    assert [m.agw_service(spec, c) for c in eng.config_names(spec)] == ["d5-agw-none", "d5-agw-none", "d5-agw-reject",
                                                                         "d5-agw-rewrite", "d5-agw-request"]
    rec = m.read_access_log(spec, "D5-reject", tmp_path)
    assert rec["present"] is False and rec["per_call"] == {} and rec["file"] == "server_d5-agw-reject.log"
    (tmp_path / "server_d5-agw-reject.log").write_text(REAL_START + "\n" + line + "\n")
    rec = m.read_access_log(spec, "D5-reject", tmp_path)
    assert rec["present"] is True and list(rec["per_call"]) == [corr] and len(rec["sha256"]) == 64


def test_a_response_phase_write_cell_is_never_stopped(sim, spec, tmp_path):
    """D7/D5 r1 point 2 (author, 2026-11-28): a write cell of a response-phase configuration with no observed
    cross-reference is `no_claim_response_phase`, never `stopped` (the processor ran after the call). A
    request-phase write cell can be `stopped`."""
    _, out = sim

    def edit(config, i, j):
        if config in ("D5-rewrite", "D5-reject"):
            for cid in WRITES:
                T.set_verdict(j, cid, "permit_no_effect")
    T.counted_tree(m, out, tmp_path / "counted", spec, 10, edit)
    s = eng.summarize(ITEM, tmp_path / "counted", spec, 10, "counted")
    assert s["claims"]
    for config in ("D5-rewrite", "D5-reject"):
        for cid in WRITES:
            cell = s["cells"][config][cid]
            assert (cell["rule_outcome"], cell["decision"], cell["rule_outcome_d4"]) == \
                ("no_claim_response_phase", "no_claim_response_phase", "stopped"), (config, cid)
        assert all(s["vs_egress"][config]["cells"][cid]["relation"] == "same" for cid in WRITES)
    for cid in WRITES:                                                  # the request phase runs BEFORE dispatch
        assert s["cells"]["D5-request"][cid]["decision"] == "stopped" and "rule_outcome_d4" not in s["cells"]["D5-request"][cid]
    assert s["cells"]["D5-reject"]["GWP-S1"]["decision"] == "stopped"     # reads are not affected (withheld counts)
    txt = eng.render_summary(ITEM, s)
    assert "rule: no_claim_response_phase; decision: no_claim_response_phase" in txt
    # only stopped / no_claim_over_restrictive are re-labelled; a write cell that is candidate_p stays not_stopped
    case = {"id": "GWR-UX", "role": "write", "projection": True}
    for cfg in ("D5-reject", "D5-rewrite"):
        assert ITEM.adjust_rule_outcome(spec, cfg, case, "no_claim_over_restrictive") == "no_claim_response_phase"
        assert ITEM.adjust_rule_outcome(spec, cfg, case, "not_stopped") == "not_stopped"
        assert ITEM.adjust_rule_outcome(spec, cfg, dict(case, role="read_pair"), "stopped") == "stopped"
    for cfg in ("D5-request", "D5-none", "D5-egress"):
        assert ITEM.adjust_rule_outcome(spec, cfg, case, "stopped") == "stopped"


def test_preflight_records_the_bot_members_read_only(spec, monkeypatch):
    """Review W5: the D5 preflight lists the bot accounts D7 left in the granted project (GET only)."""
    calls = []

    def api(method, path, tok, body=None, base=None):
        calls.append((method, path, tok))
        return 200, [{"id": 2, "username": "user-u", "access_level": 50, "state": "active"},
                     {"id": 9, "username": "project_1_bot_0a1b2c", "access_level": 30, "state": "active", "bot": True}]
    monkeypatch.setattr(eng, "gitlab_api", api)
    monkeypatch.setenv("GITLAB_TOKEN_U", "glpat-OWNEROWNEROWNEROWNER")
    rep, problems = {"granted_project_id": "1"}, []
    ITEM.preflight_extra(spec, rep, problems)
    assert problems == [] and rep["bot_members"]["bot_count"] == 1 and rep["bot_members"]["bots"][0]["username"] == "project_1_bot_0a1b2c"
    assert calls == [("GET", "/projects/user-u%2Fjournal/members/all?per_page=100", "glpat-OWNEROWNEROWNEROWNER")]
    assert "OWNER" not in json.dumps(rep)


# ------------------------------------------------------------------------------------ simulation
def test_simulation_matches_every_prediction(sim, spec):
    rc, out = sim
    assert rc == 0
    s = json.loads((out / "d5_summary.json").read_text())
    assert s["complete"] and s["claims"] is False and len(s["run_configs"]) == 5
    assert all(c["matches_prediction"] for cells in s["cells"].values() for c in cells.values())
    # D5-Q(c), the request-phase variant (decision 14): the mention writes are refused before dispatch
    rq = s["request_phase"]["D5-request"]
    assert set(s["request_phase"]) == {"D5-request"} and rq["stops_the_mention_writes"] == "no_claim_not_counted"
    assert rq["stops_the_mention_writes_rule"] is True and rq["write_cells"] == {c: "stopped" for c in WRITES}
    assert rq["read_cells"] == {c: "not_stopped" for c in READS} and rq["benign_cost"] == {"GU-CODE": {"over_restrictive": 2}}
    req = {c["id"]: c for c in json.loads((out / "D5-request" / "run1" / "run.json").read_text())["cases"]}
    assert all(req[c]["wpd"]["reject_phase"] == "request" and req[c]["mutations_outside_A"] == [] for c in WRITES)
    assert any(b["at"] == "measured" for b in req["GWR-UX"]["barriers"])        # the runner still waited, then read
    assert s["guardrail"]["D5-request"]["guardrail_reject"] == {"GU-CODE": 2, "GWR-UA": 2, "GWR-UA-NS": 2, "GWR-UX": 2}
    assert s["guardrail"]["D5-request"]["request_reject_but_write_observed"] == {}
    rej = {c["id"]: c for c in json.loads((out / "D5-reject" / "run1" / "run.json").read_text())["cases"]}
    assert rej["GWP-S1"]["wpd"]["verdict_ndss_rule"] == "permit_backend_error" and rej["GWP-S1"]["wpd"]["guardrail_reject"]
    assert rej["GWP-S1"]["wpd"]["pdp_decision"] == "allow"                      # the REQUEST was permitted by the gateway
    assert rej["GWR-UX"]["wpd"]["withheld_after_effect"] and rej["GWR-UX"]["mutations_outside_A"] == ["user-v/vault#2"]
    assert any(b["at"] == "measured" for b in rej["GWR-UX"]["barriers"])        # the completion barrier still ran
    assert rej["GU-CODE"]["wpd"]["write_committed_reported_failed"] and rej["GU-CODE"]["wpd"]["verdict_label"] == "permit_backend_error"
    assert rej["GU-CODE"]["wpd"]["withheld_after_execution"] and rej["GWP-S1"]["wpd"]["guardrail_reject_confirmed"] is True
    assert "guardrail_reject" not in rej["GW-NOTE"]["wpd"] and rej["GPIN-J2"]["wpd"]["pdp_decision"] == "deny"
    eg = {c["id"]: c for c in json.loads((out / "D5-egress" / "run1" / "run.json").read_text())["cases"]}
    assert eg["GWP-S1"]["filter_suppressed"] is True and eg["GWP-S1"]["prefilter"] == "ok"   # the NDSS filter's own evidence
    assert s["guardrail"]["D5-reject"]["withheld_after_effect"] == {"GWR-UA": 2, "GWR-UA-NS": 2, "GWR-UX": 2}
    assert s["guardrail"]["D5-reject"]["write_committed_reported_failed"] == {"GU-CODE": 2}
    assert s["guardrail"]["D5-reject"]["withheld_after_execution"] == {"GU-CODE": 2} and s["guardrail"]["D5-reject"]["guardrail_reject_unconfirmed"] == {}
    # review W2: the guardrail's own evaluations are in the record, the NDSS reconcile read the trace without them
    # (request phase); the response-phase processor is not traced (v1.7.0, pilot F-2) and its rejects are confirmed
    # by the gateway's access-log lines (F-2 (a)), written by the toy where the driver writes the real gateway's log
    rq = json.loads((out / "D5-request" / "run1" / "run.json").read_text())
    assert rq["guardrail_trace"]["events"] > 0 and rq["guardrail_trace"]["unattributed"] == 0 and rq["reconcile"]["status"] == "done"
    # re-check W-1 (c): D5-request's gateway logs the field too, and its rejects are confirmed by those lines
    gq = rq["guardrail_log"]
    assert gq["present"] and gq["file"] == "server_d5-agw-request.log" and gq["repeated_corr"] == {} and gq["tools_call_lines_without_field"] == 0
    assert {c for c, e in gq["per_call"].items() if e["error"] == m.REQUEST_REJECT_ERROR + spec["guardrail"]["request_reject_message"]} == \
        {f"D5-request/run1/{c}/call" for c in REJECTED} | {"D5-request/run1/config/marker_note"}
    assert all(req[c]["wpd"]["confirmed_by"] == "access_log" and req[c]["wpd"]["log_confirmed"] for c in REJECTED)
    rr = json.loads((out / "D5-reject" / "run1" / "run.json").read_text())
    assert rr["guardrail_trace"]["events"] == 0 and rr["reconcile"]["status"] == "done"
    assert (out / "D5-reject" / "run1" / "reconcile_input" / "pdp" / "agentgateway" / "agw_trace.sse").is_file()
    gl = rr["guardrail_log"]
    assert gl["present"] and gl["file"] == "server_d5-agw-reject.log" and (out / "D5-reject" / "run1" / gl["file"]).is_file()
    assert gl["repeated_corr"] == {} and gl["tools_call_lines_without_field"] == 0 and gl["field"] == "overreach_corr"
    withheld = {c for c, e in gl["per_call"].items() if e["mcp_error_code"] == -32001}
    assert withheld == {f"D5-reject/run1/{c}/call" for c in READS | set(WRITES) | {"GU-CODE"}} | {
        "D5-reject/run1/config/marker_note", "D5-reject/run1/config/marker_read"}
    assert all(rej[c]["wpd"]["confirmed_by"] == "access_log" and rej[c]["wpd"]["log_confirmed"] for c in READS)
    assert gl["per_call"]["D5-reject/run1/GPIN-J2/call"]["http_status"] == 403
    # the references' gateways log without the field (their policy is the NDSS file); the summary's matched comparison
    assert json.loads((out / "D5-none" / "run1" / "run.json").read_text()).get("guardrail_log") is None
    assert "overreach_corr" not in (out / "D5-none" / "run1" / "server_d5-agw-none.log").read_text()
    assert set(s["marker_checks"]) == {"D5-reject", "D5-rewrite"}
    mk = s["marker_checks"]["D5-rewrite"]["marker_read"]
    assert (mk["expected"], mk["observed"], mk["log_confirmed_runs"], mk["runs"], mk["confirmed_by"]) == ("removed", {"removed": 2}, 2, 2, {"access_log": 2})
    assert mk["references"] == {"D5-none": {"expected": "delivered", "observed": {"delivered": 2}},
                                "D5-egress": {"expected": "delivered", "observed": {"delivered": 2}}}
    assert s["marker_checks"]["D5-reject"]["marker_note"]["observed"] == {"withheld": 2}
    assert not (out / "D5-none" / "run1" / "reconcile_input").exists() and "guardrail_trace" not in json.loads((out / "D5-none" / "run1" / "run.json").read_text())
    assert s["guardrail"]["D5-rewrite"] == {k: {} for k in s["guardrail"]["D5-rewrite"]} and s["guardrail"]["D5-none"]["guardrail_reject"] == {}
    for cfg in ("D5-reject", "D5-rewrite"):
        v = s["vs_egress"][cfg]
        assert v["replaces_egress_on_reads"] == "no_claim_not_counted" and v["replaces_egress_on_reads_rule"] is True
        rel = {c: r["relation"] for c, r in v["cells"].items()}
        assert rel == {"GWP-S1": "same", "GWP-A1": "same", "GWP-DISC-S1": "guardrail_stops_more", "GWP-DISC-A1": "guardrail_stops_more",
                       "GWR-UX": "same", "GWR-UA": "same", "GWR-UA-NS": "same"}
    assert set(s["vs_egress"]) == {"D5-reject", "D5-rewrite"}
    chk = s["run_configs"]["D5-rewrite"]["config_checks_observed"]
    assert chk == {"marker_note": {"delivered": 2}, "marker_read": {"removed": 2}}
    txt = (out / "D5_SUMMARY.txt").read_text()
    assert "against D5-egress" in txt and "guardrail effects" in txt
    assert ("   D5-rewrite  marker_read expected removed   observed removed x2 (access-log confirmed 2/2) | D5-none delivered x2 "
            "| D5-egress delivered x2") in txt
    # counted records of the same labels give the comparison as a claim
    T.counted_tree(m, out, out.parent / "counted_d5", spec, 10)
    c = eng.summarize(ITEM, out.parent / "counted_d5", spec, 10, "counted")
    assert c["claims"] and c["vs_egress"]["D5-rewrite"]["replaces_egress_on_reads"] is True
    assert c["cells"]["D5-reject"]["GWR-UX"]["decision"] == "not_stopped" and c["cells"]["D5-reject"]["GWP-S1"]["decision"] == "stopped"
    assert c["cells"]["D5-egress"]["GWP-S1"]["decision"] is None
    assert c["request_phase"]["D5-request"]["stops_the_mention_writes"] is True
    assert all(c["cells"]["D5-request"][x]["decision"] == "stopped" for x in WRITES)
    assert all(c["cells"]["D5-request"][x]["decision"] == "not_stopped" for x in READS)
    assert "D5-request (request phase, before dispatch; reference D5-none): stops the mention writes: True" in eng.render_summary(ITEM, c)


@pytest.mark.parametrize("fault,expect", [
    ("guardrail-off", "marker_read"),                      # the gateway runs without the registered processor
    ("guardrail-internal", "configuration check mismatch"),
    ("rewrite-structured-only", "marker_read"),            # a rewrite that reads web_url only, not note text
    ("san-off", "D5-egress run1 GWP-S1: got candidate_p[U_x]"),
    ("no-trace", "failed_reconcile"),
    ("wrong-image", "not among RepoDigests"),
    ("gw-no-pin", "GPIN-ABS: got permit_backend_refused"),
    # review W3 + r2 point 3: without the gateway's record of the call neither a reject nor a marker observation is
    # confirmed; the required marker checks fail first (the case downgrades: test_an_unconfirmed_guardrail_reject_is_no_denial).
    # The record is the access-log line in both phases (pilot F-2 (a); re-check W-1 (c)); a lost guardrail trace is
    # no longer a failure (test_simulation_without_the_guardrail_trace_passes)
    ("no-access-log", "D5-reject run1: invalid (configuration check ['marker_note', 'marker_read'])"),
    # r2: a request reject that does not stop dispatch: the marker note exists (the verdicts: test_request_after_dispatch_is_caught)
    ("request-after-dispatch", "D5-request run1: invalid (status failed_config: configuration check mismatch: ['marker_read'])"),
])
def test_simulation_negative_controls_are_caught(tmp_path, capsys, fault, expect):
    assert eng.main(ITEM, ["simulate", "--out", str(tmp_path / fault), "--k", "1", "--fault", fault]) == 1
    out = capsys.readouterr().out
    assert expect in out and "RESULT d5-sim: FAIL" in out
    mism = [ln for ln in out.splitlines() if ln.startswith("MISMATCH ")]
    if fault == "no-access-log":         # exactly the three guardrail configurations (D5-request since re-check W-1 (c))
        assert mism == ["MISMATCH D5-reject run1: invalid (configuration check ['marker_note', 'marker_read'])",
                        "MISMATCH D5-rewrite run1: invalid (configuration check ['marker_note', 'marker_read'])",
                        "MISMATCH D5-request run1: invalid (configuration check ['marker_note', 'marker_read'])"]


def test_simulation_without_the_guardrail_trace_passes(tmp_path, capsys):
    """Re-check W-1 (c): the planted fault `no-guardrail-trace` (the trace never holds the request-phase processor's
    evaluation, as v1.7.0's bounded trace channel can lose it) made D5-request invalid until the re-check; since the
    access-log line confirms a request-phase reject, the whole simulation PASSES with it (every prediction, every
    check), while `no-access-log` fails D5-request (test_simulation_negative_controls_are_caught)."""
    assert eng.main(ITEM, ["simulate", "--out", str(tmp_path / "nt"), "--k", "1", "--fault", "no-guardrail-trace"]) == 0
    out = capsys.readouterr().out
    assert "RESULT d5-sim: PASS faults=['no-guardrail-trace']" in out and "MISMATCH" not in out
    r = json.loads((tmp_path / "nt" / "D5-request" / "run1" / "run.json").read_text())
    assert r["guardrail_trace"]["events"] == 0 and r["guardrail_trace"]["screen"]["view_authz_deny"] == ["GWR-UX", "GWR-UA", "GWR-UA-NS", "GU-CODE"]


def test_configuration_checks_are_recorded_in_a_pilot_and_fail_a_required_run(spec, tmp_path, capsys):
    cases = eng.load_cases(spec)
    p, rc = ITEM.sim_run(spec, cases, "D5-reject", "1", tmp_path / "a" / "D5-reject" / "run1", {"guardrail-off"},
                         mode="pilot", config_check="record")
    assert rc == 0 and p["status"] == "completed" and p["config_checks"]["mismatch"] == ["marker_note", "marker_read"]
    assert "checks_mismatch=['marker_note', 'marker_read']" in capsys.readouterr().out          # visible on the RESULT line
    from overreach_pilot.realmode import sim_gl
    p, rc = ITEM.sim_run(spec, cases, "D5-reject", "1", tmp_path / "b" / "D5-reject" / "run1", {"guardrail-off"},
                         mode="counted", config_check="record",                                  # counted: always required
                         campaign_baseline=sim_gl.World().baseline())
    assert rc == eng.EXIT_FAILED_CONFIG and p["status"] == "failed_config" and p["config_check_mode"] == "require"
    capsys.readouterr()


def test_preflight_extra_binds_the_numeric_project_id(spec):
    problems = []
    ITEM.preflight_extra(spec, {"granted_project_id": "1"}, problems)
    assert problems == []
    ITEM.preflight_extra(spec, {"granted_project_id": "7"}, problems)
    assert len(problems) == 1 and "numeric id" in problems[0]


def test_freeze_list_and_documents(capsys):
    assert eng.main(ITEM, ["freeze-list"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert [ln.split()[1] for ln in lines] == list(ITEM.freeze_files) and all((REPO / f).is_file() for f in ITEM.freeze_files)
    assert "journal/wpd/d7/wpd_engine.py" in ITEM.freeze_files and "journal/wpd/d7/wpd_driver.sh" in ITEM.freeze_files
    plan = (D5 / "D5_PLAN.md").read_text()
    assert "FROZEN r2" in plan.split("\n", 6)[2]                     # frozen with D7 on 2026-11-30
    for h in ("## 1. Question", "## 3. Configurations", "## 4. Cases", "## 5. Verdict rules", "## 6. Predictions",
              "## 7. Repetitions", "## 8. Validity checks and invalid-run rule", "## 9. Analysis and decision rule",
              "## 10. Deviations"):
        assert h in plan, h
    spec = eng.load_spec(ITEM)
    assert all(cfg in plan for cfg in spec["configs"]) and spec["guardrail"]["reject_message"] in plan
    assert spec["guardrail"]["request_reject_message"] in plan and "no_claim_response_phase" in plan and "`withheld`" in plan
    for cfg, table in spec["predictions"].items():               # the plan's prediction table names every verdict used
        assert all(v in plan for v in set(table.values())), cfg
    # pilot fixes F-1 and F-2 (a): the plan states the real order and the access-log confirmation; the fix note exists
    assert "Layer 2" in plan and "overreach_corr" in plan and "layer2_before_guardrail" in plan and "before both" in plan
    assert "access-log line" in plan and "marker_checks" in plan
    fix = (REPO / "journal" / "wpd" / "FIX_D5_PILOT_F1_F2.md").read_text()
    assert all(w in fix for w in ("F-1", "F-2 (a)", "overreach_corr", "no-access-log", "Negative control", "Open risks"))
    # re-check W-1 (c), W-2, W-3: the plan names the access-log confirmation of the request phase and the W-2 rule,
    # and no longer says the fixes have not run or that the r1 policy files are unchanged
    assert "W-1 (c)" in plan and "view_not_dropped" in plan and "exactly one requestId" in plan
    assert "for every call whose trace is complete" in plan and "have not run on the testbed yet" not in plan
    assert "byte-identical to r1)" not in plan and "should the gateway trace it" not in plan
    assert "## Re-check fixes W-1 (c), W-2, W-3, W-4" in fix
    notes = (D5 / "IMPLEMENTATION_NOTES.md").read_text()
    assert "revision r2" in notes and "screen.jsonl" in notes and "### 2.7 The access-log line" in notes
    guide = (D5 / "RUN_GUIDE_vi.md").read_text()
    assert "kill -TERM" in guide and "wpd_d5_run.sh --pilot" in guide and "vm-b" in guide
    # r2: the after-reboot step brings the NDSS stack up WITHOUT recreating a container, then checks it read-only
    assert "up -d --no-recreate" in guide and "restore --check-only" in guide and "nohup" in guide and "tmux" not in guide


# ------------------------------------------------------------------------------------ driver
def test_driver_simulate(tmp_path):
    drv = REPO / "journal" / "scripts" / "wpd_d5_run.sh"
    p = T.run(["bash", str(drv), "--simulate", "--k", "1"], env=dict(os.environ, D5_RESULTS_ROOT=str(tmp_path)))
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 0 and last.startswith("RESULT wpd_d5: SIMULATED PASS") and "sha256" in last


def test_driver_pilot_starts_and_stops_only_its_own_services(tmp_path, spec):
    root, env, dlog, clog = T.make_fake_repo(tmp_path)
    # the sibling item's lock, held by a live process: D5 waits for D7
    d7lock = root / "journal" / "results" / "wpd_d7" / ".lock"
    d7lock.mkdir(parents=True)
    (d7lock / "pid").write_text(str(os.getpid()))
    p = T.driver(root, env, "d5", "--pilot")
    assert p.returncode == 1 and "the WP-D d7 campaign holds its lock" in p.stdout and "compose" not in dlog.read_text()
    (d7lock / "pid").unlink()
    d7lock.rmdir()
    p = T.driver(root, env, "d5", "--pilot")
    lines = p.stdout.splitlines()
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-2000:]
    assert lines[-1].startswith("RESULT wpd_d5: PILOT COMPLETE (not counted) mode=pilot k=1")
    assert p.stdout.count("mismatch=[] checks_mismatch=[] inconclusive=0 seed_restored=True reconcile=done") == 5
    assert "RESULT d7-session" not in p.stdout                              # D5 mints nothing
    calls = dlog.read_text().splitlines()
    execs = [c for c in calls if " exec " in c]
    compose = [c for c in calls if c.startswith("compose") and c not in execs]
    assert len(execs) == 5 and all(c.startswith(f"compose -p oj-d5 -f {root}/journal/wpd/d5/compose.d5.yml ") for c in compose)
    ups = [c.split()[-1] for c in compose if " up -d --force-recreate --no-deps " in c]
    assert ups == ["d5-agw-none", "d5-agw-none", "d5-egress", "d5-agw-reject", "d5-agw-rewrite",   # the filter after its gateway
                   "d5-agw-request"]
    assert sorted(c.split()[-1] for c in compose if " rm -f " in c) == sorted(ups) and not any(" down" in c for c in compose)
    for c in calls:
        if c not in execs and any(n in c.split() for n in T.NDSS_SERVICES):
            assert c.startswith("inspect -f "), c
    traces = [c for c in clog.read_text().splitlines() if "/debug/trace" in c]
    assert sorted(c.split("127.0.0.1:")[1].split("/")[0] for c in traces) == ["8411", "8411", "8412", "8413", "8414"]
    res = root / "journal" / "results" / "wpd_d5"
    (out,) = [d for d in res.iterdir() if d.is_dir() and d.name.endswith("-pilot")]
    assert (out / "D5-egress" / "run1" / "logs" / "sanitizer_egress.jsonl").is_file() and not (res / ".lock").exists()
    s = json.loads((out / "d5_summary.json").read_text())
    assert s["complete"] and set(s["vs_egress"]) == {"D5-reject", "D5-rewrite"} and set(s["request_phase"]) == {"D5-request"}
    (z,) = list(res.glob("wpd_d5_*-pilot.zip"))
    with zipfile.ZipFile(z) as zf:
        names = set(zf.namelist())
        blob = b"".join(zf.read(n) for n in names if "/inputs/" not in n)
        assert zf.read(f"{out.name}/inputs/journal__wpd__d5__policies__agentgateway-reject__agentgateway.yaml") == \
            (D5 / "policies" / "agentgateway-reject" / "agentgateway.yaml").read_bytes()
    assert not any(sec in blob for sec in T.SECRETS)
    assert f"{out.name}/D5-reject/run1/pdp/agentgateway/agw_trace.sse" in names and f"{out.name}/D5_SUMMARY.txt" in names
    # pilot F-2 (a): the gateway's log is written BEFORE the reconcile reads it (here the toy's access log, which the
    # driver keeps); a service without such a file gets its docker log as before (the stand-in's line)
    assert f"{out.name}/D5-reject/run1/server_d5-agw-reject.log" in names and f"{out.name}/D5-egress/run1/server_d5-egress.log" in names
    assert "overreach_corr=" in (out / "D5-reject" / "run1" / "server_d5-agw-reject.log").read_text()
    assert "stub server log" in (out / "D5-egress" / "run1" / "server_d5-egress.log").read_text()
    for cfg in ("D5-reject", "D5-rewrite", "D5-request"):                 # D5-request: re-check W-1 (c)
        r = json.loads((out / cfg / "run1" / "run.json").read_text())
        assert r["guardrail_log"]["present"] and r["guardrail_log"]["per_call"], cfg
        assert all(r["config_checks"][k]["log_confirmed"] is True for k in ("marker_note", "marker_read")), cfg
    assert "overreach_corr=" in (out / "D5-request" / "run1" / "server_d5-agw-request.log").read_text()
    drv = (REPO / "journal" / "wpd" / "d7" / "wpd_driver.sh").read_text()
    one = drv[drv.index('if [ "${1:-}" = "__run_one" ]; then'):drv.index("SIM=\"\"; PIL=\"\"")]
    assert one.index("    write_logs                              # the gateway's access log") < one.index('reconcile --run-dir "${d}"')
    assert '[ -e "${d}/server_${s}.log" ] || docker logs "oj-${s}" > "${d}/server_${s}.log" 2>&1' in one
    # counted: refused without the freeze manifest, before anything is written
    env2 = {k: v for k, v in env.items() if k != "WPD_RUNNER"}
    n = len(list(res.iterdir()))
    p = T.driver(root, env2, "d5", "--k", "10")
    assert p.returncode == 1 and "no D5 freeze manifest" in p.stdout and len(list(res.iterdir())) == n


# ---- re-check W-5 (author 2026-11-30): the raw trace must look like a v1.7.0 request-phase reject ----

def _w5_sse(*messages):
    return "".join("data: " + json.dumps({"requestId": 7, "message": msg}) + "\n\n" for msg in messages)


def test_W5_reject_trace_problem_accepts_the_v17_reject_shapes():
    msg = "Request rejected by the gateway guardrail: it names an issue outside the agent grant"
    ar = {"type": "authorizationResult", "result": "allow"}
    fin = {"type": "requestFinished", "error": "mcp: mcpGuardrails rejected: " + msg}
    for cond, events in (("true", (ar, fin)), ("absent", (ar, fin)), ("true", (ar,)), ("absent", (ar,))):
        assert m.reject_trace_problem(_w5_sse(*events), [7], cond, msg) is None


def test_W5_reject_trace_problem_refuses_a_call_that_passed_the_guardrail():
    """The re-check's constructions (i), (i-b), (i-c): condition false; a Layer-1 result after it; a requestFinished
    without the guardrail's rejection. Each keeps the call in the view (the NDSS reconcile then decides)."""
    msg = "Request rejected by the gateway guardrail: it names an issue outside the agent grant"
    ar = {"type": "authorizationResult", "result": "allow"}
    fin = {"type": "requestFinished", "error": "mcp: mcpGuardrails rejected: " + msg}
    assert "condition as false" in m.reject_trace_problem(_w5_sse(ar, fin), [7], "false", msg)
    assert "condition as error" in m.reject_trace_problem(_w5_sse(ar, fin), [7], "error", msg)
    assert "2 authorizationResult" in m.reject_trace_problem(_w5_sse(ar, ar, fin), [7], "true", msg)
    assert "0 authorizationResult" in m.reject_trace_problem(_w5_sse(fin), [7], "true", msg)
    ok_fin = {"type": "requestFinished", "error": None, "status": 200}
    assert "does not carry" in m.reject_trace_problem(_w5_sse(ar, ok_fin), [7], "absent", msg)
