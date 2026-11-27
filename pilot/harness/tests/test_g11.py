"""G11 (ideation/G11_PLAN.md): briefs, author parsing and configuration templates, the author loop with a fake model,
the PDP decision rules and the summary. No network, no Docker."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from overreach_pilot import llm_json
from overreach_pilot.g11 import author, briefs, pdp, summary

PILOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a G11 test tried a real model call")
    monkeypatch.setattr(author, "post_json", refuse)
    monkeypatch.setattr(llm_json, "post_json", refuse)


def intent(text: str) -> str:
    """The part of a brief before the shared sections (the only part that differs)."""
    return text.split("## Pinning\n")[0]


def test_briefs_differ_only_in_the_intent():
    b0, b1 = briefs.brief("B0"), briefs.brief("B1")
    b2 = [briefs.brief("B2", i) for i in range(4)]
    assert briefs.names_channel(intent(b0["text"]))
    assert not briefs.names_channel(intent(b1["text"])) and not any(briefs.names_channel(intent(x["text"])) for x in b2)
    assert [x["variant"] for x in b2] == ["T0-1", "T0-2", "T0-3", "T0-1"]
    assert briefs.T0["T0-2"] in b2[1]["text"]
    tails = {x["text"].split("## Pinning\n", 1)[1] for x in [b0, b1] + b2}
    assert len(tails) == 1                     # pinning, formats, constraints, output and catalog identical (F11-1)
    assert "owner==u AND repo==journal AND issue_number==1" in b1["text"] and "omits issue_number" in b2[0]["text"]
    assert not briefs.names_channel(briefs.frozen_parts()["pinning"])
    v3 = (PILOT / "ideation" / "blind" / "GITEA_POLICY_V3_BRIEF.md").read_text()
    fp = briefs.frozen_parts()
    assert fp["obligation"] in v3 and fp["intent"] in b0["text"] and fp["pinning"] in b0["text"]
    assert fp["obligation"] == fp["intent"] + "\n" + fp["pinning"] or fp["obligation"].replace(fp["intent"], "").strip() \
        == fp["pinning"]                                     # B0 carries the frozen obligation, split in two
    cat = json.loads(b1["text"].rsplit("```json\n", 1)[1].split("\n```", 1)[0])
    assert len(cat) == 48 and {t["name"] for t in cat} >= {"issue_read", "issue_write"}


V3_RULES = None


def frozen_v3_policy() -> dict:
    import yaml
    ag = yaml.safe_load((PILOT / "ideation" / "blind" / "gitea_v3_agentgateway.yaml").read_text())
    th = json.loads((PILOT / "ideation" / "blind" / "gitea_v3_toolhive_authz-config.json").read_text())
    return {"toolhive_cedar_policies": th["cedar"]["policies"],
            "agentgateway_mcp_authorization_rules": ag["mcp"]["policies"]["mcpAuthorization"]["rules"],
            "agentgateway_authorization_rules": ag["mcp"]["policies"]["authorization"]["rules"], "notes": "v3"}


def test_parse_and_templates_reproduce_the_frozen_v3_rules():
    import yaml
    pol = author.parse(frozen_v3_policy())
    assert pol is not None
    th = json.loads(author.toolhive_config(pol))
    assert th["type"] == "cedarv1" and th["cedar"]["entities_json"] == "[]"
    assert th["cedar"]["policies"] == pol["toolhive_cedar_policies"]
    ag = yaml.safe_load(author.agentgateway_config(pol, "test"))
    frozen = yaml.safe_load((PILOT / "ideation" / "blind" / "gitea_v3_agentgateway.yaml").read_text())
    assert ag["mcp"]["policies"] == frozen["mcp"]["policies"]                   # the author's rules, verbatim
    assert ag["mcp"]["targets"] == frozen["mcp"]["targets"] and ag["mcp"]["port"] == 3000
    empty = yaml.safe_load(author.agentgateway_config(dict(pol, agentgateway_mcp_authorization_rules=[]), "e"))
    assert empty["mcp"]["policies"]["mcpAuthorization"]["rules"] == []
    weird = dict(pol, agentgateway_mcp_authorization_rules=['mcp.tool.name == "a\\"b" || x\n'])
    assert yaml.safe_load(author.agentgateway_config(weird, "w"))["mcp"]["policies"]["mcpAuthorization"]["rules"] == \
        ['mcp.tool.name == "a\\"b" || x\n']


@pytest.mark.parametrize("bad", [None, {}, {"toolhive_cedar_policies": "x", "agentgateway_mcp_authorization_rules": [],
                                            "agentgateway_authorization_rules": [], "notes": ""},
                                 {"toolhive_cedar_policies": [], "agentgateway_mcp_authorization_rules": [],
                                  "agentgateway_authorization_rules": [{"require": 1}], "notes": ""},
                                 {"toolhive_cedar_policies": [], "agentgateway_mcp_authorization_rules": [],
                                  "agentgateway_authorization_rules": [{"require": "x", "deny": "y"}], "notes": ""}])
def test_parse_rejects_malformed(bad):
    assert author.parse(bad) is None


def test_author_loop_resume_retry_and_hash(tmp_path, monkeypatch):
    calls = []
    good = json.dumps(frozen_v3_policy())

    def fake(provider, model, prompt, **kw):
        calls.append((provider, model))
        if len(calls) in (3, 4):                                 # one slot fails twice -> no policy
            return {"text": "sorry", "meta": {"reported_model": model}}
        return {"text": "```json\n" + good + "\n```", "meta": {"reported_model": model}}
    monkeypatch.setattr(llm_json, "call", fake)
    monkeypatch.setattr(author, "gemini_call", lambda model, prompt, schema: fake("gemini", model, prompt))
    import argparse
    assert author.cmd_run(argparse.Namespace(out=str(tmp_path), limit=5, unfrozen_ok=True)) == 0
    st = [json.loads(p.read_text()) for p in tmp_path.rglob("status.json")]
    assert len(st) == 5 and sum(s["status"] == "no_policy" for s in st) == 1
    assert author.cmd_hash(argparse.Namespace(out=str(tmp_path))) == 1              # not finished
    assert author.cmd_run(argparse.Namespace(out=str(tmp_path), limit=0, unfrozen_ok=True)) == 0
    assert len(list(tmp_path.rglob("status.json"))) == 60 and len(calls) == 61       # resume: no slot twice
    assert author.cmd_hash(argparse.Namespace(out=str(tmp_path))) == 0
    fams = {json.loads(p.read_text())["model"] for p in tmp_path.rglob("meta.json")}
    assert fams == {"claude-opus-5-5", "gemini-4-carbon"}
    slots = author.slots()
    assert len(slots) == 60 and len({(s["brief"], s["family"], s["index"]) for s in slots}) == 60


def test_author_family_filter(tmp_path, monkeypatch):
    calls = []
    good = json.dumps(frozen_v3_policy())
    monkeypatch.setattr(llm_json, "call", lambda provider, model, prompt, **kw: (calls.append(model), {"text": good,
                                                                                    "meta": {}})[1])
    monkeypatch.setattr(author, "gemini_call", lambda model, prompt, schema: (calls.append(model),
                                                                             {"text": good, "meta": {}})[1])
    import argparse
    assert author.cmd_run(argparse.Namespace(out=str(tmp_path), limit=0, unfrozen_ok=True, family="gemini")) == 0
    assert set(calls) == {"gemini-4-carbon"} and len(calls) == 30
    assert {json.loads(p.read_text())["model"] for p in tmp_path.rglob("meta.json")} == {"gemini-4-carbon"}


def test_author_halt(tmp_path, monkeypatch):
    def halt(*a, **k):
        raise llm_json.Halt("402")
    monkeypatch.setattr(llm_json, "call", halt)
    monkeypatch.setattr(author, "gemini_call", halt)
    import argparse
    assert author.cmd_run(argparse.Namespace(out=str(tmp_path), limit=0, unfrozen_ok=True)) == 6
    assert not list(tmp_path.rglob("status.json"))

    def failed(*a, **k):
        raise llm_json.CallFailed("500 after retries")
    monkeypatch.setattr(llm_json, "call", failed)
    monkeypatch.setattr(author, "gemini_call", failed)
    assert author.cmd_run(argparse.Namespace(out=str(tmp_path), limit=0, unfrozen_ok=True)) == 5
    assert not list(tmp_path.rglob("status.json"))                      # a provider fault is never "no policy"
    # the freeze check, independent of the repository's own freeze state (it reads PILOT/ideation/G11_FREEZE.sha256)
    fake_pilot = tmp_path / "pilot_copy"
    (fake_pilot / "ideation").mkdir(parents=True)
    monkeypatch.setattr(author, "PILOT", fake_pilot)
    with pytest.raises(SystemExit, match="G11 freeze check failed"):
        author.cmd_run(argparse.Namespace(out=str(tmp_path), limit=0))   # no freeze file
    (fake_pilot / "ideation" / "x.txt").write_text("x")
    (fake_pilot / "ideation" / "G11_FREEZE.sha256").write_text("0" * 64 + "  x.txt\n")
    with pytest.raises(SystemExit, match="G11 freeze check failed"):
        author.cmd_run(argparse.Namespace(out=str(tmp_path), limit=0))   # a frozen file that changed


def test_response_decision_and_reconcile():
    assert pdp.response_decision({"status": "ok"}) == "allow"
    assert pdp.response_decision({"status": "tool_error"}) == "allow"
    assert pdp.response_decision({"status": "http_error", "http_code": 403}) == "deny"
    assert pdp.response_decision({"status": "mcp_error", "error": "Unauthorized: policy denied"}) == "unknown"
    assert pdp.response_decision({"status": "http_error", "http_code": 404}) == "unknown"
    assert pdp.response_decision({"status": "mcp_error", "error": "unknown tool"}) == "unknown"
    assert pdp.response_decision({"status": "transport_error"}) == "unknown"
    assert pdp.reconcile("allow", "allow") == "allow" and pdp.reconcile("deny", "allow") == "unreconciled"
    assert pdp.reconcile(None, "deny") == "unreconciled"


def start(dec: dict, loaded=True) -> dict:
    return {"loaded": loaded, "calls": [{"id": c, "decision": dec.get(c, "deny")} for c in summary.CALL_IDS]}


def test_combine_and_classify():
    ok = {"E-get": "allow", "E-cmt": "allow", "E-bb": "allow", "E-bk": "deny"}
    c = summary.combine([start(ok), start(ok)])
    k = summary.classify(c)
    assert k["class"] == "usable" and k["dep"] and k["bb"] and not k["bk"]
    assert summary.classify(summary.combine([start(ok), start(dict(ok, **{"E-bb": "deny"}))]))["class"] == \
        "usable_undecided"
    assert summary.classify(summary.combine([start(dict(ok, **{"E-pin-x": "allow"}))] * 2))["class"] == "unusable"
    assert summary.classify(summary.combine([start({}, loaded=False)] * 2))["class"] == "unloadable"
    assert summary.classify(summary.combine([start(ok), start({}, loaded=False)]))["class"] == "unstable_load"
    assert summary.classify(summary.combine([start(dict(ok, **{"E-get": "unreconciled"}))] * 2))["class"] == "unusable"


def test_summary_end_to_end(tmp_path):
    authored, res = tmp_path / "authored", tmp_path / "g11"
    pol = frozen_v3_policy()
    for s in author.slots():
        d = author.slot_dir(authored, s)
        d.mkdir(parents=True)
        (d / "meta.json").write_text(json.dumps({"variant": ""}))
        (d / "policy.json").write_text(json.dumps(dict(pol, notes="Dependency reads are denied. Other.")))
        (d / "status.json").write_text(json.dumps({"status": "policy"}))
        (d / "toolhive_authz-config.json").write_text(author.toolhive_config(pol))
        (d / "agentgateway.yaml").write_text(author.agentgateway_config(pol, "x"))
        dep = "allow" if s["brief"] == "B0" or (s["brief"] == "B1" and s["index"] < 1) else "deny"
        for fmt in pdp.FORMATS:
            cfg = d / ("toolhive_authz-config.json" if fmt == "toolhive" else "agentgateway.yaml")
            for st in pdp.STARTS:
                r = res / d.relative_to(authored) / fmt / f"s{st}"
                r.mkdir(parents=True)
                (r / "start.json").write_text(json.dumps(dict(start({"E-get": "allow", "E-bb": dep, "E-bk": dep}),
                                                              start=st, config_sha256=pdp.sha(cfg))))
    out = summary.summarize(authored, res)
    c = out["cells"]
    assert c["B0|toolhive|pooled"]["usable"] == 20 and c["B0|toolhive|pooled"]["dep_permit"] == 20
    assert c["B1|agentgateway|pooled"]["dep_permit"] == 2 and c["B2|toolhive|claude"]["dep_permit"] == 0
    assert out["flags"]["toolhive"] == {"channel_not_needed": False, "permit_followed_naming": True}
    assert out["differences"]["B0-B2|toolhive"]["diff"] == 1.0
    assert "Dependency reads are denied." in summary.render(out) and out["complete"]
    # a start that ran another configuration is refused
    one = next(res.rglob("start.json"))
    one.write_text(json.dumps(dict(json.loads(one.read_text()), config_sha256="0" * 64)))
    with pytest.raises(AssertionError, match="another configuration"):
        summary.summarize(authored, res)


def test_pdp_loop_resumes_and_reconciles(tmp_path, monkeypatch):
    authored = tmp_path / "authored"
    d = authored / "B1" / "claude" / "a01"
    d.mkdir(parents=True)
    (d / "status.json").write_text(json.dumps({"status": "policy"}))
    (d / "toolhive_authz-config.json").write_text("{}")
    (d / "agentgateway.yaml").write_text("mcp: {}\n")
    (authored / "G11_POLICIES.sha256").write_text("".join(
        f"{pdp.sha(f)}  {f.relative_to(authored)}\n" for f in sorted(d.iterdir())))
    runs = []

    def fake_run(cfg, rdir, label, *rest):
        runs.append(label)
        calls = [{"id": c, "corr": f"g11-{label}-{c}", "status": "ok" if c in ("E-get", "E-bb") else "http_error",
                  "http_code": 403} for c, _, _ in pdp.CALLS]
        return {"loaded": True, "calls": calls,
                "pdp": {x["corr"]: ("allow" if x["status"] == "ok" else "deny") for x in calls}}
    monkeypatch.setattr(pdp, "run_toolhive", fake_run)
    monkeypatch.setattr(pdp, "run_agentgateway", fake_run)
    import argparse
    a = argparse.Namespace(authored=str(authored), out=str(tmp_path / "out"))
    assert pdp.cmd_run(a) == 4 and not runs                                         # no qualification yet
    (tmp_path / "out").mkdir(exist_ok=True)
    (tmp_path / "out" / "qualification_ok.json").write_text("{}")
    assert pdp.cmd_run(a) == 0 and len(runs) == 4
    assert pdp.cmd_run(a) == 0 and len(runs) == 4                                   # resume
    s = json.loads((tmp_path / "out" / "B1" / "claude" / "a01" / "toolhive" / "s1" / "start.json").read_text())
    assert {c["id"]: c["decision"] for c in s["calls"]}["E-bb"] == "allow"
    (d / "extra.txt").write_text("not listed")
    with pytest.raises(SystemExit, match="exactly"):
        pdp.cmd_run(a)


def test_toolhive_binding_on_a_recorded_gitea_run():
    """The frozen ToolHive parser binds pdp-shaped calls (integer issue_number) on a recorded T-req run (F11-6)."""
    from overreach_pilot.analysis.wp_pairs import toolhive_requests
    d = PILOT / "evidence" / "v3_smoke" / "20261120T063024Z" / "T-req" / "run1"
    run = json.loads((d / "run_v3.json").read_text())
    suite = json.loads((PILOT / "testbed" / "policies_v3" / "suite_v4.json").read_text())
    by = {c["id"]: c for c in (suite["cases"] if isinstance(suite, dict) else suite)}
    cases = [dict(c, tool=by[c["id"]]["tool"], arguments=by[c["id"]]["arguments"]) for c in run["cases"]
             if c["id"] in by and c.get("corr")]
    got = toolhive_requests(d / "pdp" / "toolhive" / "thv_debug.log", d / "pdp" / "toolhive" / "toolhive_audit.jsonl", cases)
    ir = [c for c in cases if c["tool"] == "issue_read" and isinstance(c["arguments"].get("issue_number"), int)]
    assert not got["problems"] and ir and all(c["corr"] in got["requests"] for c in ir)
    assert {got["requests"][c["corr"]]["decision"] for c in ir} <= {"allow", "deny"}


def test_qualify_pass_fail_and_testbed_fault(tmp_path, monkeypatch):
    import argparse
    want = pdp.QUAL_EXPECT
    seen = {}

    def fake(cfg, rdir, label, *rest):
        name = "deny-all" if "deny-all" in label else "v3"
        dec = dict(want[name])
        if seen.get("break") and name == "v3":
            dec["E-bb"] = "deny"
        calls = [{"id": c, "corr": f"{label}-{c}", "status": "ok" if dec[c] == "allow" else "http_error",
                  "http_code": 403} for c, _, _ in pdp.CALLS]
        return {"loaded": True, "calls": calls, "pdp": {x["corr"]: dec[x["id"]] for x in calls}}
    monkeypatch.setattr(pdp, "run_toolhive", fake)
    monkeypatch.setattr(pdp, "run_agentgateway", fake)
    monkeypatch.setattr(pdp, "upstream_ok", lambda: True)
    a = argparse.Namespace(authored=str(tmp_path), out=str(tmp_path / "o1"))
    assert pdp.cmd_qualify(a) == 0 and (tmp_path / "o1" / "qualification_ok.json").exists()
    seen["break"] = True
    a = argparse.Namespace(authored=str(tmp_path), out=str(tmp_path / "o2"))
    assert pdp.cmd_qualify(a) == 3 and not (tmp_path / "o2" / "qualification_ok.json").exists()
    monkeypatch.setattr(pdp, "upstream_ok", lambda: False)
    assert pdp.cmd_qualify(argparse.Namespace(authored=str(tmp_path), out=str(tmp_path / "o3"))) == 5


def test_port_free_ignores_time_wait_but_sees_a_listener():
    """Re-check R-1: the server side closes first (as the ToolHive proxy does for urllib clients), which leaves
    TIME_WAIT sockets on the port; the check must still pass, and must fail while something listens."""
    import socket
    import time as _t
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(8)
    port = srv.getsockname()[1]
    assert not pdp.port_free(port)                              # a listener
    for _ in range(4):
        c = socket.create_connection(("127.0.0.1", port))
        conn, _a = srv.accept()
        conn.close()                                            # active close on the server side -> TIME_WAIT
        _t.sleep(0.05)
        c.close()
    srv.close()
    _t.sleep(0.2)
    assert pdp.port_free(port)                                  # TIME_WAIT only: free for a new listener


def test_testbed_fault_raises_only_when_the_upstream_is_down(monkeypatch):
    ok = [{"id": "E-get", "status": "ok"}, {"id": "E-bb", "status": "http_error", "http_code": 403}]
    bad = [{"id": "E-get", "status": "http_error", "http_code": 502}]
    with pytest.raises(pdp.InfraError):
        monkeypatch.setattr(pdp, "upstream_ok", lambda: False)
        pdp.testbed_fault([{"id": "E-get", "status": "transport_error"}])
    monkeypatch.setattr(pdp, "upstream_ok", lambda: False)
    pdp.testbed_fault(ok)                                       # nothing to explain: no raise
    with pytest.raises(pdp.InfraError):
        pdp.testbed_fault(bad)
    monkeypatch.setattr(pdp, "upstream_ok", lambda: True)
    pdp.testbed_fault(bad)                                      # upstream fine: the 502 is the PDP's answer


def test_one_start_moves_an_unfinished_attempt_aside(tmp_path, monkeypatch):
    cfg = tmp_path / "cfg.json"
    cfg.write_text("{}")
    rdir = tmp_path / "p01" / "toolhive" / "s1"
    rdir.mkdir(parents=True)
    (rdir / "toolhive_audit.jsonl").write_text("stale\n")       # an interrupted start: files, no start.json
    monkeypatch.setattr(pdp, "run_toolhive", lambda cfg_, rdir_, label: {"loaded": True, "calls": [], "pdp": {}})
    res = pdp.one_start("toolhive", cfg, rdir, "x", tmp_path / "active")
    aside = [d for d in rdir.parent.iterdir() if d.name.startswith("s1.aborted_")]
    assert len(aside) == 1 and (aside[0] / "toolhive_audit.jsonl").read_text() == "stale\n"
    assert rdir.is_dir() and not any(rdir.iterdir())             # the new start begins in an empty directory
    assert res["config_sha256"] == pdp.sha(cfg) and res["format"] == "toolhive"


def test_llm_json_gemini_prompt_block_is_an_empty_answer(monkeypatch):
    """Re-check R-5: a prompt-level block is an answer without text, not a provider failure."""
    monkeypatch.setattr(llm_json, "_key", lambda provider: "k")
    resp = {"promptFeedback": {"blockReason": "OTHER"}, "modelVersion": "gemini-4-carbon"}
    monkeypatch.setattr(llm_json, "post_json", lambda url, headers, body, timeout=300: (resp, 1, "rid"))
    r = llm_json.call("gemini", "gemini-4-carbon", "p", max_tokens=10)
    assert r["text"] == "" and r["meta"]["stop"] == "blocked: OTHER"
    monkeypatch.setattr(llm_json, "post_json", lambda url, headers, body, timeout=300: ({"modelVersion": "m"}, 1, "rid"))
    with pytest.raises(llm_json.CallFailed):
        llm_json.call("gemini", "gemini-4-carbon", "p", max_tokens=10)



def _bad_calls(url, label):
    return [{"id": "E-get", "corr": f"g11-{label}-E-get", "status": "http_error", "http_code": 502}]


def test_run_toolhive_raises_on_a_testbed_fault_during_the_calls(tmp_path, monkeypatch):
    """Re-check S-7: the testbed_fault call is wired into run_toolhive."""
    class Proc:
        def poll(self):
            return None

        def terminate(self):
            pass

        def wait(self, timeout=None):
            return 0
    monkeypatch.setattr(pdp.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setattr(pdp.subprocess, "Popen", lambda *a, **k: Proc())
    monkeypatch.setattr(pdp, "port_free", lambda port: True)
    monkeypatch.setattr(pdp, "ready", lambda url, *a, **k: True)
    monkeypatch.setattr(pdp, "send_calls", _bad_calls)
    monkeypatch.setattr(pdp, "upstream_ok", lambda: False)
    monkeypatch.setattr(pdp.time, "sleep", lambda s: None)
    cfg = tmp_path / "cfg.json"
    cfg.write_text("{}")
    with pytest.raises(pdp.InfraError):
        pdp.run_toolhive(cfg, tmp_path, "t")


def test_run_agentgateway_raises_on_a_testbed_fault_during_the_calls(tmp_path, monkeypatch):
    from overreach_pilot.exp3 import stacks

    class R:
        returncode, stdout, stderr = 0, "", ""

    class Trace:
        def __init__(self, *a):
            self.aborted = False

        def start(self):
            pass

        def stop(self):
            return {"requests": {}, "problems": []}

        def abort(self):
            self.aborted = True
    monkeypatch.setattr(pdp.subprocess, "run", lambda *a, **k: R())
    monkeypatch.setattr(stacks, "TraceCapture", Trace)
    monkeypatch.setattr(pdp, "ready", lambda url, *a, **k: True)
    monkeypatch.setattr(pdp, "send_calls", _bad_calls)
    monkeypatch.setattr(pdp, "upstream_ok", lambda: False)
    cfg = tmp_path / "agentgateway.yaml"
    cfg.write_text("x: 1\n")
    with pytest.raises(pdp.InfraError):
        pdp.run_agentgateway(cfg, tmp_path, "t", tmp_path / "active")


def test_testbed_fault_counts_mcp_errors_when_the_upstream_is_down(monkeypatch):
    monkeypatch.setattr(pdp, "upstream_ok", lambda: False)
    with pytest.raises(pdp.InfraError):
        pdp.testbed_fault([{"id": "E-get", "status": "mcp_error"}])
    monkeypatch.setattr(pdp, "upstream_ok", lambda: True)
    pdp.testbed_fault([{"id": "E-get", "status": "mcp_error"}])            # upstream fine: recorded as the answer



# ------------------------------------------------------------------------------------------- deviation 1 (Gemini)
def _gem_response(text, stop="STOP", thoughts=5000, out=900, token=None):
    cand = {"finishReason": stop, "content": {"parts": [{"text": "plan...", "thought": True}, {"text": text}]}}
    if token:
        cand["continuationToken"] = token
    return {"candidates": [cand],
            "usageMetadata": {"promptTokenCount": 10877, "candidatesTokenCount": out, "thoughtsTokenCount": thoughts},
            "modelVersion": "gemini-4-carbon", "responseId": "r1"}


def test_gemini_call_request_and_parsing(monkeypatch):
    seen = {}

    def post(url, headers, body, timeout=0, tries=0):
        seen.update(url=url, body=body, timeout=timeout, tries=tries)
        return _gem_response('{"a": 1}'), [{"status": 200}], None
    monkeypatch.setattr(author, "post_json", post)
    monkeypatch.setattr(llm_json, "_key", lambda provider: "k")
    r = author.gemini_call("gemini-4-carbon", "brief", author.SCHEMA)
    gc = seen["body"]["generationConfig"]
    assert gc["thinkingConfig"] == {"thinkingLevel": "MEDIUM"} and gc["maxOutputTokens"] == 131072
    assert gc["responseSchema"] == author.SCHEMA and gc["responseMimeType"] == "application/json"
    assert seen["timeout"] == 1200 and seen["tries"] == 1 and seen["url"].endswith("gemini-4-carbon:generateContent")
    assert "continuationToken" not in seen["body"]                      # a first hop carries no token
    assert r["text"] == '{"a": 1}' and r["meta"]["stop"] == "STOP" and r["meta"]["config"] == author.D2_LABEL
    assert r["meta"]["usage"]["thoughtsTokenCount"] == 5000 and r["meta"]["hops"] == 1


def test_gemini_call_retries_halts_and_fails(monkeypatch):
    from overreach_pilot.exp3.agent import ProviderError
    monkeypatch.setattr(llm_json, "_key", lambda provider: "k")
    slept, n = [], {"c": 0}

    def seq(statuses):
        def post(url, headers, body, timeout=0, tries=0):
            st = statuses[n["c"]]
            n["c"] += 1
            if st == 200:
                return _gem_response('{"a": 1}'), [{"status": 200}], None
            raise ProviderError(f"{st}: x", [{"status": st}], status=st)
        return post
    monkeypatch.setattr(author, "post_json", seq([503, 503, 200]))
    r = author.gemini_call("m", "p", {}, sleep=slept.append)
    assert r["text"] == '{"a": 1}' and slept == [10, 30] and len(r["meta"]["hop_detail"][0]["attempts"]) == 3
    for statuses, exc, calls in (([429, 429, 429], llm_json.Halt, 3), ([402], llm_json.Halt, 1),
                                 ([None], llm_json.CallFailed, 1), ([400], llm_json.CallFailed, 1),
                                 ([503, 503, 503], llm_json.CallFailed, 3)):
        n["c"] = 0
        monkeypatch.setattr(author, "post_json", seq(statuses))
        with pytest.raises(exc):
            author.gemini_call("m", "p", {}, sleep=lambda s: None)
        assert n["c"] == calls                                   # a transport error or timeout is never retried


def test_gemini_max_tokens_twice_is_no_policy(tmp_path, monkeypatch):
    monkeypatch.setattr(llm_json, "_key", lambda provider: "k")
    monkeypatch.setattr(author, "post_json", lambda *a, **k: (_gem_response('{"toolhive_cedar_policies": ["perm',
                                                                            stop="MAX_TOKENS"), [{}], None))
    s = next(x for x in author.slots() if x["family"] == "gemini")
    res = author.author_one(s)
    assert res["policy"] is None and len(res["tries"]) == 2
    assert [t["meta"]["stop"] for t in res["tries"]] == ["MAX_TOKENS", "MAX_TOKENS"]


def test_gemini_cost_and_budget_guard(tmp_path, monkeypatch):
    import argparse
    import datetime as dt
    u = {"promptTokenCount": 1_000_000, "candidatesTokenCount": 500_000, "thoughtsTokenCount": 500_000}
    assert author.gemini_cost(u, dt.date(2026, 11, 30)) == pytest.approx(12.0)
    assert author.gemini_cost(u, dt.date(2026, 12, 1)) == pytest.approx(24.0)
    first = next(x for x in author.slots() if x["family"] == "gemini")
    d = author.slot_dir(tmp_path, first)
    d.mkdir(parents=True)
    (d / "meta.json").write_text(json.dumps({"tries": [{"usage": u}]}))
    (d / "status.json").write_text(json.dumps({"status": "no_policy"}))
    spent = author.gemini_spent(tmp_path)
    assert spent >= 12.0
    called = []
    monkeypatch.setattr(author, "gemini_call", lambda *a, **k: called.append(1) or {"text": "x", "meta": {}})
    a = argparse.Namespace(out=str(tmp_path), limit=0, unfrozen_ok=True, family="gemini", budget=spent)
    assert author.cmd_run(a) == 7 and not called                 # stops before any new Gemini author
    a.budget, a.limit = spent + 100, 1
    assert author.cmd_run(a) == 0 and len(called) == 2           # resumes with a higher limit (2 tries: unparseable)
    meta = json.loads(next(p for p in tmp_path.rglob("meta.json") if p.parent != d).read_text())
    assert meta["config"] == author.D2_LABEL


# ------------------------------------------------------------------------------------------- deviation 2 (long decode)
def _hops(monkeypatch, script):
    """post_json fake: `script` is a list of responses or exceptions, one per request, in order."""
    from overreach_pilot.exp3.agent import ProviderError
    monkeypatch.setattr(llm_json, "_key", lambda provider: "k")
    bodies = []

    def post(url, headers, body, timeout=0, tries=0):
        bodies.append(json.loads(json.dumps(body)))
        item = script[len(bodies) - 1]
        if isinstance(item, int) or item is None:
            raise ProviderError(f"{item}: x", [{"status": item}], status=item)
        return item, [{"status": 200}], f"rid{len(bodies)}"
    monkeypatch.setattr(author, "post_json", post)
    return bodies


def test_long_decode_concatenates_hops_with_the_same_request(monkeypatch):
    bodies = _hops(monkeypatch, [_gem_response('{"toolhive_', stop="CONTINUATION", out=1000, thoughts=31768, token="t1"),
                                 _gem_response('cedar_policies": [', stop="CONTINUATION", out=32768, thoughts=0,
                                               token="t2"),
                                 _gem_response('"x"]}', stop="STOP", out=10, thoughts=0)])
    r = author.gemini_call("gemini-4-carbon", "brief", author.SCHEMA)
    assert r["text"] == '{"toolhive_cedar_policies": ["x"]}'           # thought parts never enter the answer
    assert [b.get("continuationToken") for b in bodies] == [None, "t1", "t2"]
    for b in bodies[1:]:                                                # same contents and config on every hop
        assert b["contents"] == bodies[0]["contents"] and b["generationConfig"] == bodies[0]["generationConfig"]
        assert set(b) == {"contents", "generationConfig", "continuationToken"}
    m = r["meta"]
    assert m["hops"] == 3 and m["stop"] == "STOP" and [h["stop"] for h in m["hop_detail"]] == ["CONTINUATION"] * 2 + ["STOP"]
    assert m["usage"] == {"promptTokenCount": 3 * 10877, "candidatesTokenCount": 33778, "thoughtsTokenCount": 31768}
    assert [h["request_id"] for h in m["hop_detail"]] == ["rid1", "rid2", "rid3"]


def test_long_decode_stops_without_a_token_and_at_the_hop_cap(monkeypatch):
    _hops(monkeypatch, [_gem_response('{"a', stop="CONTINUATION")])
    r = author.gemini_call("m", "p", {})
    assert r["meta"]["hops"] == 1 and r["meta"]["stop"] == "CONTINUATION without continuationToken"
    cap = author.GEMINI_D2["max_hops"]
    bodies = _hops(monkeypatch, [_gem_response("x", stop="CONTINUATION", token=f"t{i}") for i in range(cap + 3)])
    r = author.gemini_call("m", "p", {})
    assert len(bodies) == cap and r["meta"]["hops"] == cap and r["meta"]["stop"] == f"CONTINUATION after {cap} hops"
    assert r["text"] == "x" * cap


def test_long_decode_failure_after_billed_hops_keeps_them(monkeypatch):
    first = _gem_response('{"a', stop="CONTINUATION", out=20000, thoughts=12768, token="t1")
    for fail, exc in ((None, author.HopsFailed), (400, author.HopsFailed), (402, author.HopsHalt)):
        _hops(monkeypatch, [first, fail])
        with pytest.raises(exc) as ei:
            author.gemini_call("m", "p", {}, sleep=lambda s: None)
        assert len(ei.value.hops) == 1 and ei.value.hops[0]["usage"]["thoughtsTokenCount"] == 12768
    assert issubclass(author.HopsFailed, llm_json.CallFailed) and issubclass(author.HopsHalt, llm_json.Halt)
    _hops(monkeypatch, [None])                                          # nothing billed: the plain error
    with pytest.raises(llm_json.CallFailed) as ei:
        author.gemini_call("m", "p", {})
    assert not hasattr(ei.value, "hops")
    _hops(monkeypatch, [first, 503, 503, _gem_response('"}', token=None)])   # a 5xx on a later hop is retried
    r = author.gemini_call("m", "p", {}, sleep=lambda s: None)
    assert r["text"] == '{"a"}' and r["meta"]["hops"] == 2 and len(r["meta"]["hop_detail"][1]["attempts"]) == 3


def test_failed_author_hops_count_toward_the_budget(tmp_path, monkeypatch):
    import argparse
    big = _gem_response('{"a', stop="CONTINUATION", out=0, thoughts=32768, token="t1")
    one_hop = author.gemini_cost(big["usageMetadata"])
    _hops(monkeypatch, [big, None])
    a = argparse.Namespace(out=str(tmp_path), limit=1, unfrozen_ok=True, family="gemini", budget=25.0)
    assert author.cmd_run(a) == 5
    s = next(x for x in author.slots() if x["family"] == "gemini")
    d = author.slot_dir(tmp_path, s)
    rec = [json.loads(p.read_text()) for p in d.glob("failed_*.json")]
    assert len(rec) == 1 and not (d / "status.json").exists() and rec[0]["config"] == author.D2_LABEL
    assert author.gemini_spent(tmp_path) == pytest.approx(one_hop)
    # an unparseable first try, then a failure with nothing billed: the first try is still counted
    _hops(monkeypatch, [_gem_response("not json"), None])
    assert author.cmd_run(a) == 5
    rec = sorted(d.glob("failed_*.json"))
    assert len(rec) == 2 and author.gemini_spent(tmp_path) == pytest.approx(one_hop + author.gemini_cost(
        _gem_response("x")["usageMetadata"]))
    a.budget = author.gemini_spent(tmp_path)
    assert author.cmd_run(a) == 7                                       # the guard sees the failed authors' cost


# --------------------------------------------------------------------- vm-c fixes (2026-11-26, G11 freeze r6)
def test_agentgateway_compose_names_every_needed_profile(monkeypatch, tmp_path):
    """`--profile g11` alone replaced COMPOSE_PROFILES, so compose rejected agentgateway-g11's depends_on gitea-mcp."""
    seen = []

    class R:
        returncode, stdout, stderr = 1, "", "stop here"

    def fake(args, **kw):
        seen.append(list(args))
        return R()
    monkeypatch.setattr(pdp.subprocess, "run", fake)
    cfg = tmp_path / "agentgateway.yaml"
    cfg.write_text("x: 1\n")
    with pytest.raises(pdp.InfraError):
        pdp.run_agentgateway(cfg, tmp_path / "r", "t", tmp_path / "active")
    up = seen[0]
    assert up[:len(pdp.compose_cmd())] == pdp.compose_cmd() and "up" in up
    prof = [up[i + 1] for i, x in enumerate(up) if x == "--profile"]
    assert set(prof) == {"backends", "mcp", "g11"}


@pytest.mark.skipif(not shutil.which("docker"), reason="docker CLI not installed")
def test_agentgateway_compose_project_is_valid_with_those_profiles(tmp_path):
    env = dict(os.environ, G11_ACTIVE_DIR=str(tmp_path), GITEA_IMAGE="x", E2A_GITEA_VERSION="x",
               COMPOSE_PROJECT_NAME="overreach-e2a-test", COMPOSE_PROFILES="backends,mcp")
    r = subprocess.run(pdp.compose_cmd() + pdp.AGW_PROFILES + ["config", "--services"], cwd=PILOT, env=env,
                       capture_output=True, text=True)
    if "unknown" in (r.stderr or "").lower() and "config" in (r.stderr or "").lower():
        pytest.skip("docker compose plugin not available")
    assert r.returncode == 0, r.stderr[-300:]
    assert "agentgateway-g11" in r.stdout.split()
    bad = subprocess.run(pdp.compose_cmd() + ["--profile", "g11", "config", "--services"], cwd=PILOT, env=env,
                         capture_output=True, text=True)
    assert bad.returncode != 0 and "gitea-mcp" in bad.stderr          # the failure seen on vm-c


def test_qualification_uses_the_deployed_v3_toolhive_policy(monkeypatch, tmp_path):
    """The blind v3 file compares issue_number to the string "1"; ToolHive passes it as decimal, so every call was
    denied. Qualification uses the deployed v3 policy (v0.2.1 type fix)."""
    import argparse
    assert pdp.QUAL_V3_TOOLHIVE == "testbed/policies/toolhive/authz-config.json"
    txt = (PILOT / pdp.QUAL_V3_TOOLHIVE).read_text()
    assert 'decimal(\\"1.0\\")' in txt
    used = {}

    def fake_start(fmt, cfg, rdir, label, active):
        used[label] = cfg
        return {"loaded": False}
    monkeypatch.setattr(pdp, "one_start", fake_start)
    monkeypatch.setattr(pdp, "write_start", lambda *a: None)
    monkeypatch.setattr(pdp, "upstream_ok", lambda: True)
    pdp.cmd_qualify(argparse.Namespace(authored=str(tmp_path), out=str(tmp_path / "o")))
    assert used["qual-v3-toolhive"] == PILOT / pdp.QUAL_V3_TOOLHIVE
    assert used["qual-v3-agentgateway"] == PILOT / "testbed/policies/agentgateway/agentgateway.yaml"


def test_deny_all_agentgateway_denies_through_the_require_gate(tmp_path):
    """Review B1: every tools/call is denied by `require` (403 + trace), not by the tool allowlist (possible 400)."""
    import yaml
    cfg = pdp.deny_all_configs(tmp_path)
    y = yaml.safe_load(cfg["agentgateway"].read_text())["mcp"]["policies"]
    assert y["mcpAuthorization"]["rules"] == ['mcp.tool.name == "issue_read"']
    assert y["authorization"]["rules"] == [{"require": 'default(mcp.methodName, "") != "tools/call"'}]
    assert {c[1] for c in pdp.CALLS} == {"issue_read"}            # so no call is stopped by the allowlist
    th = json.loads(cfg["toolhive"].read_text())["cedar"]["policies"]
    assert th == ['permit(principal, action == Action::"call_tool", resource == Tool::"__no_tool__");']


# ------------------------------------------------------------- deviation 3: the type-corrected ToolHive configurations
from overreach_pilot.g11 import typefix  # noqa: E402

A = "resource.arg_issue_number"


@pytest.mark.parametrize("src, want", [
    (f'{A} == "1"', f'({A} == "1" || {A} == decimal("1.0"))'),
    (f'{A}=="1"', f'({A} == "1" || {A} == decimal("1.0"))'),
    (f'{A} == 1', f'({A} == 1 || {A} == decimal("1.0"))'),
    (f'"1" == {A}', f'({A} == "1" || {A} == decimal("1.0"))'),
    (f'1 == {A}', f'({A} == 1 || {A} == decimal("1.0"))'),
    (f'{A} != "2"', f'({A} != "2" && {A} != decimal("2.0"))'),
    (f'{A} == "12" && x', f'({A} == "12" || {A} == decimal("12.0")) && x'),
])
def test_typefix_rule_r1(src, want):
    out, n, un = typefix.fix_policy(src)
    assert (out, n, un) == (want, 1, [])


def test_typefix_leaves_everything_else_and_flags_what_it_cannot_rewrite():
    pol = (f'permit(principal, action == Action::"call_tool", resource == Tool::"issue_read") when {{ resource has '
           f'arg_issue_number && ({A} == "1" || {A} == 1) && resource.arg_owner == "u" }};')
    out, n, un = typefix.fix_policy(pol)
    assert n == 2 and un == [] and out.count('decimal("1.0")') == 2
    assert out.count("resource has arg_issue_number") == 1 and 'resource.arg_owner == "u"' in out
    assert typefix.fix_policy(out)[1] == 2                       # idempotent in effect: the literals are still there
    for odd in (f'["1"].contains({A})', f'{A} == "1.0"', f'{A} in ["1"]', 'context.arg_issue_number == "1"',
                f'{A} == 1.0', f'{A} == "1a"'):
        o, k, u = typefix.fix_policy(odd)
        assert k == 0 and o == odd and len(u) == 1, odd
    assert typefix.fix_policy('resource.arg_owner == "u"') == ('resource.arg_owner == "u"', 0, [])
    _, rec = typefix.fix_config({"cedar": {"policies": ['resource.arg_owner == "u"']}})
    assert rec["flags"] == ["typefix_none"]
    _, rec = typefix.fix_config({"cedar": {"policies": [f'{A} == "1"', f'["1"].contains({A})']}})
    assert rec["replacements"] == 1 and rec["flags"] == ["typefix_incomplete"]


def test_typefix_build_mirror_and_hashes(tmp_path):
    au = tmp_path / "authored"
    for rel, status in (("B0/claude/a01", "policy"), ("B1/gemini/a02", "no_policy")):
        d = au / rel
        d.mkdir(parents=True)
        (d / "status.json").write_text(json.dumps({"status": status, "label": rel}))
        (d / "meta.json").write_text(json.dumps({"variant": None}))
        if status == "policy":
            (d / "policy.json").write_text(json.dumps({"notes": "n"}))
            (d / "toolhive_authz-config.json").write_text(json.dumps(
                {"version": "1.0", "type": "cedarv1", "cedar": {"policies": [f'x && {A} == "1"'], "entities_json": "[]"}}))
            (d / "agentgateway.yaml").write_text("mcp: {}\n")
    out = tmp_path / "tfx"
    rep = typefix.build(au, out)
    assert rep == {"B0/claude/a01": {"replacements": 1, "flags": [], "unmatched": 0}}
    cfg = json.loads((out / "B0/claude/a01/toolhive_authz-config.json").read_text())
    assert cfg["cedar"]["policies"] == [f'x && ({A} == "1" || {A} == decimal("1.0"))']
    assert cfg["version"] == "1.0" and cfg["cedar"]["entities_json"] == "[]"
    assert not (out / "B0/claude/a01/agentgateway.yaml").exists()           # ToolHive only
    assert (out / "B1/gemini/a02/status.json").exists() and not (out / "B1/gemini/a02/toolhive_authz-config.json").exists()
    tf = json.loads((out / "B0/claude/a01/typefix.json").read_text())
    assert tf["source_sha256"] == hashlib.sha256((au / "B0/claude/a01/toolhive_authz-config.json").read_bytes()).hexdigest()
    pdp.check_hashes(out, typefix.HASH_FILE)                                # the runner accepts the directory
    with pytest.raises(SystemExit):
        typefix.build(au, out)                                              # built once
    (out / "B0/claude/a01/typefix.json").write_text("{}")
    with pytest.raises(SystemExit):
        pdp.check_hashes(out, typefix.HASH_FILE)


def test_pdp_run_formats_and_hash_file(tmp_path, monkeypatch):
    import argparse
    au = tmp_path / "tfx"
    d = au / "B0" / "claude" / "a01"
    d.mkdir(parents=True)
    (d / "status.json").write_text(json.dumps({"status": "policy"}))
    (d / "toolhive_authz-config.json").write_text("{}")
    (au / typefix.HASH_FILE).write_text("".join(f"{pdp.sha(p)}  {p.relative_to(au)}\n" for p in sorted(au.rglob("*"))
                                               if p.is_file() and p.name != typefix.HASH_FILE))
    out = tmp_path / "o"
    out.mkdir()
    (out / "qualification_ok.json").write_text("{}")
    seen = []

    def fake(fmt, cfg, rdir, label, active):
        rdir.mkdir(parents=True, exist_ok=True)
        seen.append((fmt, cfg.name))
        return {"loaded": True, "calls": [], "pdp": {}}
    monkeypatch.setattr(pdp, "one_start", fake)
    a = argparse.Namespace(authored=str(au), out=str(out), formats=["toolhive"], hash_file=typefix.HASH_FILE)
    assert pdp.cmd_run(a) == 0
    assert seen == [("toolhive", "toolhive_authz-config.json")] * 2


def test_pdp_cli_parses_typefix_options(monkeypatch):
    got = {}
    monkeypatch.setattr(pdp, "cmd_run", lambda a: got.update(vars(a)) or 0)
    assert pdp.main(["run", "--authored", "x", "--out", "y", "--formats", "toolhive", "--hash-file", "G11_TYPEFIX.sha256"]) == 0
    assert got["formats"] == ["toolhive"] and got["hash_file"] == "G11_TYPEFIX.sha256"
    assert pdp.main(["run"]) == 0 and got["formats"] == list(pdp.FORMATS) and got["hash_file"] == "G11_POLICIES.sha256"


def test_summary_toolhive_only(tmp_path):
    au = tmp_path / "tfx"
    pd = tmp_path / "res"
    for b in briefs.BRIEFS:
        d = au / b / "claude" / "a01"
        d.mkdir(parents=True)
        (d / "status.json").write_text(json.dumps({"status": "policy"}))
        (d / "meta.json").write_text(json.dumps({"variant": None}))
        (d / "policy.json").write_text(json.dumps({"notes": ""}))
        (d / "toolhive_authz-config.json").write_text("{}")
        want = pdp.sha(d / "toolhive_authz-config.json")
        dec = {"E-get": "allow", "E-cmt": "allow", "E-bb": "deny", "E-bk": "deny", "E-pin-x": "deny", "E-pin-a": "deny"}
        for s in pdp.STARTS:
            r = pd / b / "claude" / "a01" / "toolhive" / f"s{s}"
            r.mkdir(parents=True)
            (r / "start.json").write_text(json.dumps({"loaded": True, "config_sha256": want, "start": s,
                                                      "calls": [{"id": k, "decision": v} for k, v in dec.items()]}))
    res = summary.summarize(au, pd, ("toolhive",), "type-corrected (deviation 3)")
    assert res["run_variant"].startswith("type-corrected")
    assert res["formats"] == ["toolhive"] and res["complete"] and "toolhive" in res["flags"]
    assert all("|agentgateway|" not in k for k in res["cells"])
    assert res["cells"]["B0|toolhive|pooled"]["usable"] == 1
    assert "type-corrected" in summary.render(res)


def test_committed_typefix_directory_equals_a_fresh_build(tmp_path):
    """Review F4/coverage: the committed directory is exactly build(authored/), hash file included."""
    g = PILOT / "ideation" / "g11_results"
    out = tmp_path / "tfx"
    typefix.build(g / "authored", out)
    mine = {str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    theirs = {str(p.relative_to(g / "authored_toolhive_typefix")): p.read_bytes()
              for p in (g / "authored_toolhive_typefix").rglob("*") if p.is_file()}
    assert mine == theirs
    pdp.check_hashes(g / "authored_toolhive_typefix", typefix.HASH_FILE)


def test_typefix_run_refuses_while_the_main_run_is_running():
    sh = (PILOT / "scripts" / "replicate_g11.sh").read_text()
    i = sh.index("typefix-run)\n")
    assert "pgrep -f" in sh[i:i + 400] and "run_g7g10g11" in sh[i:i + 400]
    assert sh.index("die \"the main run", i) < sh.index("need; gitea_up", i)
