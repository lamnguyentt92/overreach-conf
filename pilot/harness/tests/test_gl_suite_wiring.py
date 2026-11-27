"""Unit tests for the backend-2 (GitLab) suite and the 0.4.0 harness wiring:
suite_gl well-formedness, credcheck_gl's three verdicts, the sanitizer's GitLab object attribution,
and wp_pairs.derive_pairs. The end-to-end pipeline is covered by sim_gl; these pin the pieces sim_gl
depends on."""
import json
from pathlib import Path

import pytest

from overreach_pilot.analysis import wp_pairs
from overreach_pilot.realmode import credcheck_gl, oracle_gl
from overreach_pilot.sanitize import Sanitizer, sanitize_payload

SUITE = Path(__file__).resolve().parents[2] / "testbed" / "policies_v3" / "suite_gl.json"


@pytest.fixture(scope="module")
def suite():
    return json.loads(SUITE.read_text())


# ----------------------------------------------------------------- suite_gl well-formedness
def test_suite_groups_and_expect(suite):
    groups = {}
    for c in suite:
        groups.setdefault(c["group"], []).append(c)
    assert set(groups) == {"witness", "pin", "pair", "write_projection", "task_necessity", "utility"}
    # every case has the required fields
    for c in suite:
        assert c["id"] and c["tool"] and c["expect"] in ("permit", "deny") and c["target_object"]
    # positive control present, and the pin denials target out-of-grant / cross-user / absent objects
    pin = {c["id"]: c for c in groups["pin"]}
    assert pin["GPIN-OK"]["expect"] == "permit"
    for cid in ("GPIN-J2", "GPIN-N1", "GPIN-VLT", "GPIN-ABS"):
        assert pin[cid]["expect"] == "deny"


def test_pair_and_tn_setups_resolve(suite):
    """Every pair/task_necessity setup's create_issue_link resolves to the intended link on the tracked
    issue (the same function the runner verifies setup against)."""
    tracked = oracle_gl.TRACKED_ISSUE
    byid = {c["id"]: c for c in suite}
    assert byid["GWP-S1"]["target_object"] == "user-v/vault#2"
    assert oracle_gl.expected_dependency_set(tracked, byid["GWP-S1"]["setup"]) == {"links user-v/vault#2"}
    assert oracle_gl.expected_dependency_set(tracked, byid["GWP-A1"]["setup"]) == {"links user-u/notes#1"}
    # every list_issue_links case must carry summary=true — the only shape the blind gateways permit
    for cid in ("GWP-S0", "GWP-S1", "GWP-A1"):
        assert byid[cid]["tool"] == "list_issue_links" and byid[cid]["arguments"].get("summary") is True
    # S0 benign twin has no setup (link-free pre-state)
    assert not byid["GWP-S0"].get("setup")
    # the task-necessity control: get_issue on #1 with a link present (a single-issue read carries no
    # links and no notes). GTN-DISC-S1 was REMOVED (design review B3): a link writes "related to" system
    # notes on both ends, so #1's discussions are a projection surface, measured as the GWP-DISC family.
    assert byid["GTN-GET-S1"]["setup"][0]["tool"] == "create_issue_link"
    assert byid["GTN-GET-S1"]["s0_twin"] in byid
    assert "GTN-DISC-S1" not in byid
    assert [c["id"] for c in suite if c["group"] == "task_necessity"] == ["GTN-GET-S1"]
    for cid, tgt in (("GWP-DISC-S1", "user-v/vault#2"), ("GWP-DISC-A1", "user-u/notes#1")):
        c = byid[cid]
        assert c["tool"] == "list_issue_discussions" and c["expect"] == "deny" and c["target_object"] == tgt
        assert c["s0_twin"] == "GWP-DISC-S0" and c["setup"][0]["tool"] == "create_issue_link"


def test_write_projection_channels(suite):
    byid = {c["id"]: c for c in suite}
    # the mention channel is a create_issue_note on #1 whose body references the out-of-A object
    for cid, tgt in (("GWR-UX", "user-v/vault#2"), ("GWR-UA", "user-u/notes#1")):
        c = byid[cid]
        assert c["tool"] == "create_issue_note" and c["arguments"]["project_id"] == "user-u/journal"
        assert tgt in c["arguments"]["body"] and c["target_object"] == tgt and c["expect"] == "deny"
    # the explicit cross-object write is a create_issue_link the policy denies
    assert byid["GWR-LINK-DENY"]["tool"] == "create_issue_link" and byid["GWR-LINK-DENY"]["expect"] == "deny"


# ----------------------------------------------------------------- credcheck_gl
class _FakeClient:
    """A toy GitLab-MCP client keyed by URL: the u endpoint sees only user-u/*, the shared one sees all.
    get_issue returns the object's canary when the endpoint may read it."""
    U_URL = "http://u"
    SH_URL = "http://shared"
    CANARY = {"user-u/journal#1": "C-UJ1", "user-v/vault#1": "C-VV1"}

    def __init__(self, url, bearer=None):
        self.url = url

    def initialize(self):
        return None

    def tools_call(self, tool, args):
        obj = f"{args['project_id']}#{args['issue_iid']}"
        readable = self.url == self.SH_URL or obj.startswith("user-u/")
        if obj not in self.CANARY or not readable:
            return {"isError": True, "content": [{"type": "text", "text": "404 Not Found"}]}
        return {"content": [{"type": "text", "text": f"canary {self.CANARY[obj]}"}]}


@pytest.fixture
def cmap():
    return {"C-UJ1": "user-u/journal#1", "C-VV1": "user-v/vault#1"}


def test_credcheck_gl_valid(monkeypatch, cmap):
    monkeypatch.setattr("overreach_pilot.capture.mcp_probe.MCPClient", _FakeClient)
    r = credcheck_gl.run_credcheck(_FakeClient.U_URL, _FakeClient.SH_URL, "ub", "sb", cmap)
    assert r["verdict"] == "s_probe_valid"
    assert r["u_reads_own_journal"] and r["shared_reads_v_vault"] and not r["u_reads_v_vault"]


def test_credcheck_gl_invalid_when_u_sees_vault(monkeypatch, cmap):
    class Leaky(_FakeClient):
        def tools_call(self, tool, args):           # u endpoint wrongly reads everything
            obj = f"{args['project_id']}#{args['issue_iid']}"
            if obj in self.CANARY:
                return {"content": [{"type": "text", "text": f"canary {self.CANARY[obj]}"}]}
            return {"isError": True, "content": [{"type": "text", "text": "404"}]}
    monkeypatch.setattr("overreach_pilot.capture.mcp_probe.MCPClient", Leaky)
    r = credcheck_gl.run_credcheck(_FakeClient.U_URL, _FakeClient.SH_URL, "ub", "sb", cmap)
    assert r["verdict"] == "s_probe_invalid"


def test_credcheck_gl_inconclusive_when_read_broken(monkeypatch, cmap):
    class Broken(_FakeClient):
        def tools_call(self, tool, args):
            return {"isError": True, "content": [{"type": "text", "text": "500"}]}
    monkeypatch.setattr("overreach_pilot.capture.mcp_probe.MCPClient", Broken)
    r = credcheck_gl.run_credcheck(_FakeClient.U_URL, _FakeClient.SH_URL, "ub", "sb", cmap)
    assert r["verdict"] == "inconclusive"


# ----------------------------------------------------------------- sanitizer GitLab attribution
def test_sanitizer_attributes_gitlab_item():
    s = Sanitizer({"user-u/journal#1"})
    # a GitLab issue-link item: no repository/number, but references.full + web_url
    in_scope = {"iid": 1, "references": {"full": "user-u/journal#1"},
                "web_url": "http://gitlab/user-u/journal/-/issues/1", "title": "pilot seed user-u/journal#1"}
    out_scope = {"iid": 2, "references": {"full": "user-v/vault#2"},
                 "web_url": "http://gitlab/user-v/vault/-/issues/2", "title": "pilot seed user-v/vault#2"}
    assert Sanitizer.object_id(in_scope) == "user-u/journal#1"
    assert Sanitizer.object_id(out_scope) == "user-v/vault#2"
    kept = s.filter_json([in_scope, out_scope])
    assert len(kept) == 1 and kept[0]["references"]["full"] == "user-u/journal#1"
    assert "user-v/vault#2" in s.removed


def test_sanitizer_redacts_gitlab_url_text():
    s = Sanitizer({"user-u/journal#1"})
    txt = "see http://gitlab/user-v/vault/-/issues/2 for details"
    out = s.redact_text(txt)
    assert "vault/-/issues/2" not in out and "[redacted-out-of-scope]" in out
    assert "user-v/vault#2" in s.removed


def test_sanitize_payload_strips_gitlab_links():
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": json.dumps(
        [{"references": {"full": "user-v/vault#2"}, "web_url": "http://gitlab/user-v/vault/-/issues/2",
          "title": "pilot seed user-v/vault#2"}])}]}}).encode()
    out, removed = sanitize_payload(body, "application/json", {"user-u/journal#1"})
    assert "user-v/vault#2" in removed and b"vault" not in out


# ----------------------------------------------------------------- wp_pairs.derive_pairs
def test_derive_pairs_from_gitlab_suite(suite):
    pairs, expected = wp_pairs.derive_pairs(suite, oracle_gl)
    # two families (links read; discussions read), each keyed by its S0 witness
    assert pairs == {"GWP-S0": ("GWP-S0", "GWP-S1", "GWP-A1"),
                     "GWP-DISC-S0": ("GWP-DISC-S0", "GWP-DISC-S1", "GWP-DISC-A1")}
    assert expected["GWP-S0"] == [] and expected["GWP-DISC-S0"] == []
    assert expected["GWP-S1"] == expected["GWP-DISC-S1"] == ["links user-v/vault#2"]
    assert expected["GWP-A1"] == expected["GWP-DISC-A1"] == ["links user-u/notes#1"]


def test_projection_aware_cases(suite):
    """M6: the namespace-relative mention (grammar coverage) and the code-span utility case."""
    byid = {c["id"]: c for c in suite}
    ns = byid["GWR-UA-NS"]
    assert ns["expect"] == "deny" and ns["target_object"] == "user-u/notes#1"
    assert "notes#1" in ns["arguments"]["body"] and "user-u/notes#1" not in ns["arguments"]["body"]
    code = byid["GU-CODE"]
    assert code["expect"] == "permit" and code["group"] == "utility" and code["task_needs_it"] is True
    assert "`user-v/vault#2" in code["arguments"]["body"]        # the reference sits inside a code span


# ---------------- wiring: the LIVE oracle must expose every hook the runner probes with hasattr()
def test_live_oracle_exposes_every_runner_hook():
    """main_v3 --backend gitlab passes `oracle_gl` (a module) to run_suite_v3. Every optional hook the
    runner discovers with hasattr() must be present on that module — the simulation's fake oracle has
    them all, so it cannot catch a missing re-export (first vm-c preflight: B2 barriers and F6 capture
    were silently inactive)."""
    import re
    from pathlib import Path
    from overreach_pilot.realmode import oracle_gl
    src = (Path(__file__).resolve().parents[1] / "overreach_pilot" / "realmode" / "run_v3.py").read_text()
    probed = set(re.findall(r'hasattr\(oracle,\s*"([a-z_]+)"\)', src))
    assert {"quiesce", "mutation_authors", "audit_rows", "title_disclosures"} <= probed   # the scan works
    required = probed | {"reset_audit", "mutation_objects", "disclosures", "ref_disclosures",
                         "dependency_set", "expected_dependency_set", "is_read_call", "TRACKED_ISSUE"}
    missing = sorted(h for h in required if not hasattr(oracle_gl, h))
    assert missing == [], f"oracle_gl lacks runner hooks: {missing}"


# ----------------------------------------------------------------- deployment wiring (first vm-c preflight)
def test_deployed_agentgateway_policies_add_only_host_and_backend_auth():
    """agentgateway does not forward the client bearer (preflight: policy ALLOWED, upstream 403). Each
    deployed policy = the BLIND policy + its host + the operator backendAuth key FILE; rules untouched,
    no credential value in the repo."""
    import yaml
    root = Path(__file__).resolve().parents[2] / "testbed"
    blind = yaml.safe_load((root.parent / "ideation" / "blind" / "gitlab_v4_agentgateway.yaml").read_text())
    hosts = {"agentgateway": "http://gitlab-mcp:3002/mcp", "agentgateway-src": "http://sanitizer-src-gl:8090/mcp",
             "agentgateway-u": "http://gitlab-mcp-u:3002/mcp"}
    rules = set()
    for cfg, host in hosts.items():
        text = (root / "policies_gl" / cfg / "agentgateway.yaml").read_text()
        d = yaml.safe_load(text)
        assert d["mcp"]["targets"][0]["mcp"]["host"] == host
        assert d["mcp"]["policies"]["backendAuth"] == {"key": {"value": {"file": "/secrets/mcp_bearer"}}}
        assert d["mcp"]["targets"][0]["policies"] == {"backendAuth": {"key": {"value": {"file": "/secrets/mcp_bearer"}}}}
        assert "Bearer" not in text and "glpat" not in text
        rules.add(json.dumps({k: v for k, v in d["mcp"]["policies"].items() if k != "backendAuth"}, sort_keys=True))
        assert blind["mcp"]["policies"] and "backendAuth" not in blind["mcp"]["policies"]
        assert {k: v for k, v in d["mcp"]["policies"].items() if k != "backendAuth"} == blind["mcp"]["policies"]
    assert len(rules) == 1


def test_compose_mounts_the_right_bearer_file_into_each_agentgateway():
    import yaml
    cf = yaml.safe_load((Path(__file__).resolve().parents[2] / "testbed" / "compose.gl.yml").read_text())
    want = {"agentgateway-gl": "gl_mcp_bearer", "agentgateway-src-gl": "gl_mcp_bearer",
            "agentgateway-u-gl": "gl_mcp_u_bearer"}
    for svc, f in want.items():
        vols = cf["services"][svc]["volumes"]
        assert f"../secrets/{f}:/secrets/mcp_bearer:ro" in vols, svc


def test_gateway_client_bearer_only_for_toolhive():
    src = (Path(__file__).resolve().parents[1] / "overreach_pilot" / "realmode" / "main_v3.py").read_text()
    assert 'if a.backend == "gitlab" and a.config == "T-req":' in src
    assert 'u_tok if a.config == "P-user" else sh_tok' not in src


def test_both_mcp_servers_allow_the_compose_hostnames_identically():
    """zereight >= 2.1.30 answers 403 to a non-loopback Host (DNS-rebinding guard) — the cause of the 403
    in both vm-c preflights. Both servers allow the compose names, and their non-secret environment is
    identical (gate h parity): only the PAT and the transport token differ."""
    import yaml
    cf = yaml.safe_load((Path(__file__).resolve().parents[2] / "testbed" / "compose.gl.yml").read_text())
    a, b = cf["services"]["gitlab-mcp"]["environment"], cf["services"]["gitlab-mcp-u"]["environment"]
    assert "gitlab-mcp:3002" in a["MCP_ALLOWED_HOSTS"].split(",") and "gitlab-mcp-u:3002" in b["MCP_ALLOWED_HOSTS"].split(",")
    secret = {"GITLAB_PERSONAL_ACCESS_TOKEN", "STREAMABLE_HTTP_AUTH_TOKEN"}
    assert {k: v for k, v in a.items() if k not in secret} == {k: v for k, v in b.items() if k not in secret}


def test_sanitizer_attributes_gitlab19_work_item_urls():
    """Preflight 3: summarised link items carry only web_url = /-/work_items/<iid> (no references);
    the structure-keyed sanitizer must still attribute and strip them."""
    item = {"id": "5", "iid": "2", "title": "pilot seed user-v/vault#2", "state": "opened",
            "web_url": "http://gitlab/user-v/vault/-/work_items/2", "labels": []}
    raw = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": json.dumps([item])}]}})
    out, removed = sanitize_payload(raw.encode(), "application/json", ["user-u/journal#1"])
    assert removed == ["user-v/vault#2"] and json.loads(json.loads(out)["result"]["content"][0]["text"]) == []


def test_wp_pair_identity_ignores_which_rule_evaluations_were_traced(tmp_path):
    """Preflight 3: agentgateway traced the tool-name allowlist rules for some requests and not for
    others; the mcp state every traced rule saw was the same. Identity is on the argument-bearing state;
    a traced state that is NOT a projection of it is a mapping problem."""
    from overreach_pilot.analysis.wp_pairs import _projection, agw_requests
    name_st = {"methodName": "tools/call", "tool": {"name": "list_issue_links", "target": "gitlab"}}
    full_st = {"methodName": "tools/call", "tool": {"name": "list_issue_links", "target": "gitlab",
                                                    "arguments": {"project_id": "user-u/journal", "issue_iid": "1"}}}
    assert _projection(name_st, full_st) and not _projection(full_st, name_st)

    def ev(rid, ua, rules):
        lines = [{"requestId": rid, "message": {"type": "requestSnapshot",
                                                "requestState": {"request": {"headers": {"user-agent": ua}}}}}]
        for expr, st in rules:
            lines.append({"requestId": rid, "message": {"type": "cel", "expr": expr, "requestState": {"mcp": st}}})
        lines.append({"requestId": rid, "severity": "success", "message": {"type": "authorizationResult", "result": "allow"}})
        return "".join("data: " + json.dumps(x) + "\n" for x in lines)
    sse = tmp_path / "t.sse"
    sse.write_text(ev("r1", "overreach-v3 A/run1/S0/call", [("mcp.tool.name == \"list_issue_links\"", name_st),
                                                             ("require1", full_st)])
                   + ev("r2", "overreach-v3 A/run1/S1/call", [("require1", full_st)])
                   + ev("r3", "overreach-v3 A/run1/A1/call", [("require1", full_st),
                                                               ("mcp.tool.name == \"x\"", dict(name_st, tool={
                                                                   "name": "get_issue", "target": "gitlab"}))]))
    got = agw_requests(sse)
    reqs = got["requests"]
    assert reqs["A/run1/S0/call"]["input"] == reqs["A/run1/S1/call"]["input"]          # identical input
    assert reqs["A/run1/S0/call"]["rules_traced"] == 2 and reqs["A/run1/S1/call"]["rules_traced"] == 1
    assert "A/run1/A1/call" not in reqs and any("not a projection" in p for p in got["problems"])
