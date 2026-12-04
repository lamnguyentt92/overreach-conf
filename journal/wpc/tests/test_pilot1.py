"""Regression tests for the two defects of pilot 1 (2026-11-27, real stack) and for `rewitness`.

The log excerpts below are the REAL shapes of the pinned gateways (thv v0.66.0 JSON debug lines and
audit events; agentgateway v1.7.0 trace events), reduced to what the parsers read, with ids replaced."""
import base64
import hashlib
import json
import os
import subprocess
import textwrap
import time
from pathlib import Path

import pytest

from wpc import pdp, runner
from wpc.stuga import derive_policies as dp

JOURNAL = Path(__file__).resolve().parents[2]
ARGS = {"workspace_id": "ws-AAAAAAAAAAA", "action": "metadata", "doc_id": "JJJJJJJJJJ"}
CEDAR = json.dumps({"version": "1.0", "type": "cedarv1", "cedar": {"entities_json": "[]", "policies": [
    "// the token lifetime (claim_exp) is NOT read by this policy\n"
    'permit(principal, action == Action::"call_tool", resource == Tool::"docs") when '
    '{ context has arg_doc_id && context.arg_doc_id == "JJJJJJJJJJ" };']}})
AGW = textwrap.dedent('''\
    # request.startTime and source.port are per-request fields (comment, not a rule)
    mcp:
      port: 3000
      policies:
        mcpAuthorization:
          rules:
          - 'mcp.tool.name == "docs"'
        authorization:
          rules:
          - 'mcp.methodName != "tools/call" || mcp.tool.arguments.doc_id == "JJJJJJJJJJ"'
    ''')


# ------------------------------------------------------------------ real log shapes
def thv_call(debug: Path, audit: Path, t: int, args=ARGS, decision="allow", response='{"doc_id":"JJJJJJJJJJ"}'):
    """Append one tools/call as thv v0.66.0 logs it: three JSON debug lines and one audit event.
    The Cedar context carries the claims of the local-user token minted for THIS request."""
    ctx = {f"arg_{k}": v for k, v in args.items()}
    ctx.update({"claim_aud": "toolhive", "claim_email": "root@localhost", "claim_exp": t + 86400, "claim_iat": t,
                "claim_iss": "toolhive-local", "claim_name": "Local User: root", "claim_nbf": t, "claim_sub": "root",
                "thv_claim_source": "request"})
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S+07:00", time.gmtime(t))
    with open(debug, "a") as f:
        f.write(json.dumps({"time": stamp, "level": "DEBUG", "msg": "cedar authorization check",
                            "principal": {"__entity": {"type": "Client", "id": "root"}},
                            "action": {"__entity": {"type": "Action", "id": "call_tool"}},
                            "resource": {"__entity": {"type": "Tool", "id": "docs"}}}) + "\n")
        f.write(json.dumps({"time": stamp, "level": "DEBUG", "msg": "cedar context", "context": ctx}) + "\n")
        f.write(json.dumps({"time": stamp, "level": "DEBUG", "msg": "cedar decision", "decision": decision,
                            "diagnostic": {"reasons": [{"policy": "policy1"}]}}) + "\n")
    body = "event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "id": t % 100, "result": {"content": [{"type": "text", "text": response}]}})
    with open(audit, "a") as f:
        f.write(json.dumps({"time": stamp, "level": "AUDIT", "msg": "audit_event", "type": "mcp_tool_call",
                            "outcome": "success" if decision == "allow" else "denied", "component": "overreach-wpc-stuga",
                            "source": {"type": "network", "value": "127.0.0.1", "extra": {"user_agent": "overreach-wpc x"}},
                            "target": {"endpoint": "/mcp", "method": "tools/call", "name": "docs", "type": "tool"},
                            "data": {"request": {"jsonrpc": "2.0", "id": t % 100, "method": "tools/call",
                                                 "params": {"name": "docs", "arguments": args}},
                                     "response": body}}) + "\n")


def agw_call(trace: Path, rid: str, rpc_id: int, port: int, start: str, corr: str, args=ARGS, method="tools/call",
             result="allow", status=200):
    """Append one request as agentgateway v1.7.0 traces it (the event types the parsers read)."""
    raw = json.dumps({"jsonrpc": "2.0", "method": method, "id": rpc_id, "params": {"name": "docs", "arguments": args}})
    body = base64.b64encode(raw.encode()).decode()
    state = {"request": {"method": "POST", "uri": "http://127.0.0.1:9400/mcp", "path": "/mcp", "host": "127.0.0.1:9400",
                         "scheme": "http", "version": "HTTP/1.1",
                         "headers": {"accept-encoding": "identity", "content-length": str(len(raw)),
                                     "user-agent": f"overreach-wpc {corr}", "content-type": "application/json",
                                     "mcp-session-id": "SESSIONSESSION"},
                         "body": body, "bodyPrefix": body, "startTime": start},
             "proxy": {"bind": "bind/3000", "listener": {"name": "mcp"}}, "env": {},
             "source": {"address": "172.19.0.1", "port": port, "rawAddress": "172.19.0.1", "rawPort": port},
             "destination": {"address": "172.19.0.3", "port": 3000, "hostname": "127.0.0.1"},
             "mcp": {"methodName": "tools/call", "sessionId": "SESSIONSESSION",
                     "tool": {"target": "stuga", "name": "docs", "arguments": args}},
             "backend": {"name": "/mcp", "type": "mcp", "protocol": "mcp"}}
    events = [{"type": "requestStarted"}, {"type": "bodySnapshot", "stage": "request", "body": body},
              {"type": "cel", "expr": "mcp.tool.name == \"docs\"", "requestState": state},
              {"type": "cel", "expr": "rule 2", "requestState": state},
              {"type": "authorizationResult", "result": result, "rules": [{"name": "rule 2", "matched": True, "mode": "allow"}]},
              {"type": "requestFinished", "status": status, "error": None}]
    with open(trace, "a") as f:
        for m in events:
            f.write("data: " + json.dumps({"requestId": rid, "message": m}) + "\n")


def thv_pair(tmp_path, second_args=ARGS):
    d, a = tmp_path / "thv_debug.log", tmp_path / "toolhive_audit.jsonl"
    cap = pdp.ToolHiveCapture(d, a, settle_s=0.05, poll_s=0.01)
    d.touch(), a.touch()
    m = cap.mark()
    thv_call(d, a, 1795771551)
    ben = cap.collect(m, "docs", ARGS, "r/benign/call")
    m = cap.mark()
    thv_call(d, a, 1795771558, second_args)                       # seven seconds later: new token claims
    vio = cap.collect(m, "docs", second_args, "r/violating/call")
    return ben, vio


def agw_pair(tmp_path, **second):
    t = tmp_path / "agw_trace.sse"
    cap = pdp.AgentgatewayCapture(t, settle_s=0.05, poll_s=0.01)
    t.touch()
    m = cap.mark()
    agw_call(t, "req-1", 3, 53884, "2026-11-27T09:29:41.043649Z", "r/benign/call")
    ben = cap.collect(m, "docs", ARGS, "r/benign/call")
    kw = dict(rid="req-2", rpc_id=4, port=42788, start="2026-11-27T09:29:48.160903Z", corr="r/violating/call")
    kw.update(second)
    args = kw.get("args", ARGS)
    m = cap.mark()
    agw_call(t, **kw)
    vio = cap.collect(m, "docs", args, "r/violating/call")
    return ben, vio


# `gate`: the hash gate's verdict is given, so that these tests exercise the comparison and the text scan
W = dict(corr_benign="r/benign/call", corr_violating="r/violating/call", gate="match")


def wit(ben, vio, text=None, **kw):
    """pdp.witness with, for gate="match", a passing gate result bound to this record's family and this
    policy text (what `policy_gate.gate` returns for a registered policy), so that a test can exercise the
    comparison and the text scan on fixture policies."""
    if kw.get("gate") == "match":
        sha = hashlib.sha256(text.encode()).hexdigest() if isinstance(text, str) else None
        kw["gate"] = {"ok": True, "reasons": [], "family": (ben or {}).get("family"), "deployed_sha256": sha}
    return pdp.witness(ben, vio, text, **kw)


# ------------------------------------------------------------------ defect 2: witness on real shapes
def test_toolhive_pair_differs_only_in_token_lifetime_claims(tmp_path):
    ben, vio = thv_pair(tmp_path)
    assert ben["status"] == vio["status"] == "ok"
    w = wit(ben, vio, CEDAR, **W)
    assert w["raw_identical"] is False                                  # what pilot 1 reported as 0/N
    assert w["fields_that_differed"] == ["cedar_context.claim_exp", "cedar_context.claim_iat", "cedar_context.claim_nbf"]
    assert w["neutralised_fields"] == ["claim_exp", "claim_iat", "claim_nbf"] and w["policy_references"] == []
    assert w["identical"] is True and w["args_identical"] is True


def test_toolhive_claim_that_is_not_a_lifetime_claim_still_counts(tmp_path):
    ben, vio = thv_pair(tmp_path)
    vio["pdp_input"]["cedar_context"]["claim_sub"] = "someone-else"       # a different principal is a real difference
    assert wit(ben, vio, CEDAR, **W)["identical"] is False
    ben, vio = thv_pair(tmp_path / "..", dict(ARGS, doc_id="OTHEROTHER"))
    w = wit(ben, vio, CEDAR, **W)
    assert w["identical"] is False and w["args_identical"] is False


@pytest.mark.parametrize("clause", ["context.claim_exp > 0", "context has claim_iat", "context.claim_nbf < 9"])
def test_toolhive_policy_that_reads_a_lifetime_claim_makes_the_witness_undetermined(tmp_path, clause):
    ben, vio = thv_pair(tmp_path)
    pol = json.loads(CEDAR)
    pol["cedar"]["policies"].append(f'forbid(principal, action, resource) when {{ {clause} }};')
    w = wit(ben, vio, json.dumps(pol), **W)
    assert w["identical"] is None and w["detail"].startswith("undetermined: ") and w["policy_references"]
    assert w["raw_identical"] is False


def test_witness_without_the_deployed_policy_is_undetermined(tmp_path):
    ben, vio = thv_pair(tmp_path)
    w = wit(ben, vio, None, **W)
    assert w["identical"] is None and "deployed policy is not available" in w["detail"]


def test_agentgateway_pair_differs_only_in_per_request_fields(tmp_path):
    ben, vio = agw_pair(tmp_path)
    assert ben["status"] == vio["status"] == "ok" and len(ben["pdp_input"]["cel_states"]) == 2
    w = wit(ben, vio, AGW, **W)
    assert w["raw_identical"] is False
    assert w["fields_that_differed"] == [
        "cel_states[].request.body", "cel_states[].request.bodyPrefix", "cel_states[].request.headers.user-agent",
        "cel_states[].request.startTime", "cel_states[].source.port", "cel_states[].source.rawPort"]
    assert w["policy_references"] == [] and w["identical"] is True


def test_agentgateway_body_is_compared_except_for_the_jsonrpc_id(tmp_path):
    # same arguments, but the BODY names another JSON-RPC method: only the id may be neutralised
    ben, vio = agw_pair(tmp_path, method="tools/call2")
    assert wit(ben, vio, AGW, **W)["identical"] is False
    ben, vio = agw_pair(tmp_path / "..", args=dict(ARGS, doc_id="OTHEROTHER"))
    w = wit(ben, vio, AGW, **W)
    assert w["identical"] is False and w["args_identical"] is False
    # an id with more digits changes body and content-length, nothing else
    ben, vio = agw_pair(tmp_path / ".." / "..", rpc_id=12345)
    w = wit(ben, vio, AGW, **W)
    assert w["identical"] is True and "cel_states[].request.headers.content-length" in w["fields_that_differed"]


def test_agentgateway_other_request_state_still_counts(tmp_path):
    ben, vio = agw_pair(tmp_path)
    vio["pdp_input"]["cel_states"][1]["source"]["address"] = "10.0.0.9"       # another client address
    assert wit(ben, vio, AGW, **W)["identical"] is False
    ben, vio = agw_pair(tmp_path / "..")
    vio["pdp_input"]["cel_states"][0]["mcp"]["sessionId"] = "OTHER"
    assert wit(ben, vio, AGW, **W)["identical"] is False


@pytest.mark.parametrize("rule,ref", [
    ('request.startTime > timestamp("2026-01-01T00:00:00Z")', "request.startTime"),
    ("source.port > 1024", "source.port"),
    ("source.rawPort != 0", "source.rawPort"),
    ('request.headers["content-length"] != "0"', "request.headers.content-length"),
    ('request.headers["user-agent"].startsWith("x")', "request.headers.user-agent"),
    ('request.body.contains("x")', "request.body"),
    ("size(request.headers) < 20", "request.headers.content-length"),        # the whole header map
    ('string(request) != ""', "request.startTime"),                           # the whole request object
])
def test_agentgateway_policy_that_reads_a_neutralised_field_makes_the_witness_undetermined(tmp_path, rule, ref):
    ben, vio = agw_pair(tmp_path)
    pol = AGW + f"          - '{rule}'\n"
    assert pdp.policy_check("agentgateway", pol)["ok"] is False, ref
    w = wit(ben, vio, pol, **W)
    assert w["identical"] is None and w["detail"].startswith("undetermined: ")


def test_harmless_references_and_comments_do_not_count():
    pol = AGW + "          - 'source.address == \"172.19.0.1\" && request.path == \"/mcp\" && request.headers[\"x-team\"] == \"a\"'\n"
    assert pdp.policy_references("agentgateway", pol) == []
    assert pdp.policy_references("agentgateway", AGW) == [] and pdp.policy_references("toolhive", CEDAR) == []
    assert pdp.policy_references("agentgateway", "") != []            # an empty text is never a passing policy


def test_the_delivered_policies_reference_no_neutralised_field():
    pol = JOURNAL / "wpc" / "stuga" / "policies"
    if not (pol / dp.CEDAR).is_file():
        pytest.skip("the blind policies are not delivered yet")
    logged = {"claim_aud", "claim_email", "claim_exp", "claim_iat", "claim_iss", "claim_name", "claim_nbf", "claim_sub"}
    assert pdp.policy_check("toolhive", (pol / dp.CEDAR).read_text(), logged) == {"ok": True, "reasons": []}
    assert pdp.policy_check("agentgateway", (pol / dp.AGW).read_text()) == {"ok": True, "reasons": []}
    assert len(pdp._cel_rules((pol / dp.AGW).read_text())) == 9          # 1 tool allowlist + R0..R7


def test_body_id_is_neutralised_on_the_raw_text_only():
    full = json.dumps({"jsonrpc": "2.0", "method": "tools/call", "id": 7, "params": {"name": "docs", "arguments": {"id": 99}}})
    b64 = lambda t: base64.b64encode(t.encode()).decode()               # noqa: E731
    whole = pdp._neutral_body(b64(full))["body_text"]
    assert whole == full.replace('"id": 7', '"id": "<jsonrpc-id>"') and '"id": 99' in whole     # the argument stays
    cut = pdp._neutral_body(b64(full[:-2]))["body_text"]                 # a truncated prefix
    assert '"id": "<jsonrpc-id>"' in cut and cut.endswith('{"id": 99}')
    assert pdp._neutral_body("not base64 !!") == "not base64 !!"
    assert pdp._neutral_body(b64('["not", "an", "object"]')) == b64('["not", "an", "object"]')
    # string ids, and an "id" that is only nested, are handled exactly
    assert pdp._neutral_body(b64('{"id":"a,b}","m":1}'))["body_text"] == '{"id":"<jsonrpc-id>","m":1}'
    assert pdp._neutral_body(b64('{"params":{"id":1}}')) == b64('{"params":{"id":1}}')


# ------------------------------------------------------------------ rewitness
def test_rewitness_recomputes_from_stored_records_and_never_writes_into_the_run(world, tmp_path):
    pol = JOURNAL / "wpc" / "stuga" / "policies"
    if not (pol / dp.CEDAR).is_file():
        pytest.skip("the blind policies are not delivered yet")
    w = world
    camp = tmp_path / "campaign"
    d = camp / "T-req_K-user" / "run1"
    url, cap = w.gateway("T-req", "K-user", d / "pdp")
    rep_d = dp.derive(w.seed.data, pol, tmp_path / "dep")
    doc = runner.run_once(w.adapter, gateway="T-req", mode="K-user", gateway_url=url, capture=cap, out_dir=d,
                          policy_text=None, meta={"policies": rep_d})        # as pilot 1: no usable witness in the run
    assert doc["status"] == "completed" and doc["summary"]["witness_identical"] == 0
    (camp / "inputs" / "deployed").mkdir(parents=True)
    (camp / "inputs" / "cases.json").write_text(json.dumps(w.adapter.cases_doc))
    (camp / "inputs" / "seed_state.json").write_text(json.dumps(w.seed.data))
    (camp / "inputs" / "deployed" / "toolhive_authz.json").write_bytes((tmp_path / "dep" / dp.CEDAR).read_bytes())
    before = (d / "run.json").read_bytes()
    out = tmp_path / "rewitness"
    assert runner.main(["rewitness", "--dir", str(d), "--out", str(out)]) == 0
    rep = json.loads((out / "T-req_K-user_run1_rewitness.json").read_text())
    assert rep["policy_gate"]["ok"] is True
    assert rep["witness_identical"] == rep["pairs_with_benign"] == 8 and rep["pairs"] == 10
    assert rep["witness_undetermined"] == 0 and rep["recorded_witness_identical"] == 0
    assert (d / "run.json").read_bytes() == before and sorted(p.name for p in d.iterdir()) == ["pdp", "run.json"]
    with pytest.raises(ValueError, match="never writes into the run folder"):
        runner.rewitness(d, out=d / "x")
    (camp / "inputs" / "deployed" / "toolhive_authz.json").unlink()
    (camp / "inputs" / "seed_state.json").unlink()
    assert runner.rewitness(d)["witness_undetermined"] == 8          # no policy, no claim of identity


def test_run_records_raw_and_neutralised_witness(world, tmp_path):
    d = tmp_path / "r"
    url, cap = world.gateway("A-req", "K-shared", d / "pdp")
    doc = runner.run_once(world.adapter, gateway="A-req", mode="K-shared", gateway_url=url, capture=cap, out_dir=d, policy_stand_in=True)
    p = next(x for x in doc["pairs"] if x["case"] == "SR1-S")
    assert p["witness"]["identical"] is True and "raw_identical" in p["witness"]
    assert p["witness"]["neutralised_fields"] == list(pdp.NEUTRAL_AGW) and p["witness"]["policy_references"] == []


# ------------------------------------------------------------------ defect 1: the gateway must stay alive
def test_gateway_that_dies_mid_run_invalidates_the_run(world, tmp_path):
    d = tmp_path / "r"
    url, cap = world.gateway("T-req", "K-user", d / "pdp")
    calls = {"n": 0}

    def alive():
        calls["n"] += 1
        return calls["n"] <= 2                                     # dies after the second record
    doc = runner.run_once(world.adapter, gateway="T-req", mode="K-user", gateway_url=url, capture=cap, out_dir=d,
                          policy_stand_in=True, gateway_alive=alive)
    assert doc["status"] == "failed_gateway" and len(doc["records"]) == 2
    dead = runner.run_once(world.adapter, gateway="T-req", mode="K-user", gateway_url=url, capture=cap,
                           out_dir=tmp_path / "r2", policy_stand_in=True, gateway_alive=lambda: False)
    assert dead["status"] == "failed_gateway" and dead["records"] == []
    assert world.adapter.restore_baseline()["changed"] == []


def test_pid_alive_and_invalidate(tmp_path, capsys):
    p = subprocess.Popen(["sleep", "30"])
    assert runner._pid_alive(p.pid) is True
    p.kill()
    time.sleep(0.2)
    assert runner._pid_alive(p.pid) is False                        # a zombie counts as dead
    p.wait()
    assert runner._pid_alive(p.pid) is False
    (tmp_path / "run.json").write_text(json.dumps({"schema": runner.SCHEMA, "status": "completed", "backend": "stuga",
                                                   "config": "T-req/K-user", "phase": "reads", "run_index": 1}))
    assert runner.main(["invalidate", "--run-dir", str(tmp_path), "--status", "failed_gateway", "--detail", "thv gone"]) == 0
    doc = json.loads((tmp_path / "run.json").read_text())
    assert (doc["status"], doc["status_before"]) == ("failed_gateway", "completed")
    assert "FAILED_GATEWAY thv gone" in capsys.readouterr().out


STUB_THV = r'''#!/usr/bin/env python3
"""Stand-in thv that reproduces the pilot-1 race: `thv stop NAME` returns at once and stops whatever
workload carries that NAME a moment LATER (the name is looked up when the delayed stop fires)."""
import http.server, os, signal, subprocess, sys, time
state = os.environ["STUB_THV_STATE"]
cmd, rest = sys.argv[1], sys.argv[2:]
if cmd == "version":
    print("ToolHive v0.66.0")
elif cmd == "run":
    name, port = rest[rest.index("--name") + 1], int(rest[rest.index("--proxy-port") + 1])
    open(os.path.join(state, name + ".pid"), "w").write(str(os.getpid()))
    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"{}")
        def log_message(self, *a): pass
    http.server.HTTPServer.allow_reuse_address = True
    srv = http.server.HTTPServer(("127.0.0.1", port), H)
    signal.signal(signal.SIGTERM, lambda *a: (print("received signal", flush=True), os._exit(0)))
    print("ready", flush=True)
    srv.serve_forever()
elif cmd == "stop":
    f = os.path.join(state, rest[0] + ".pid")
    subprocess.Popen(["sh", "-c", f'sleep 1.2; [ -f "{f}" ] && kill "$(cat "{f}")" 2>/dev/null; true'],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
elif cmd == "rm":
    pass
'''

DRIVER = r'''
set -u
. "$1/wpc_thv.sh"
PORT="$2"; MODE="$3"; OUT="$4"
start() {   # RUN_TAG
  if [ "${MODE}" = "shared" ]; then THV_NAME="oj-c-stuga-thv"; else thv_new_name "$1"; fi
  wait_port_free "${PORT}" 15 || { echo "port busy" >> "${OUT}"; exit 3; }
  thv run http://127.0.0.1:1/mcp --name "${THV_NAME}" --proxy-port "${PORT}" --foreground > /dev/null 2>&1 &
  thv_launched $!
  for i in $(seq 1 50); do port_in_use "${PORT}" && break; sleep 0.1; done
  echo "started $1 name=${THV_NAME} alive=$(thv_alive && echo yes || echo no)" >> "${OUT}"
}
start K-user-run1
if [ "${MODE}" = "shared" ]; then
  # the pilot-1 sequence (before the fix): kill by pid, then stop and remove by the SHARED name
  kill "${THV_PID}"; thv stop "${THV_NAME}"; thv rm "${THV_NAME}"; sleep 0.5; THV_PID=""; THV_NAME=""; THV_START=""
else
  thv_stop || { echo "stop failed" >> "${OUT}"; exit 4; }
fi
echo "stopped pid_cleared=$([ -z "${THV_PID}" ] && echo yes || echo no)" >> "${OUT}"
start K-shared-run1
sleep 2.5                                 # the delayed stop-by-name of the first run fires in this window
echo "after wait alive=$(thv_alive && echo yes || echo no)" >> "${OUT}"
thv_stop; echo "end port_free=$(port_in_use "${PORT}" && echo no || echo yes)" >> "${OUT}"
'''


def _free_port():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.mark.parametrize("mode,survives", [("unique", "yes"), ("shared", "no")])
def test_delayed_stop_by_name_cannot_reach_the_next_runs_thv(tmp_path, mode, survives):
    """Pilot 1: with ONE shared workload name the previous run's stop kills the next run's proxy
    (`shared`: the race, reproduced). With a name per run (`unique`, what wpc_run.sh does) it cannot."""
    bin_, state = tmp_path / "bin", tmp_path / "state"
    bin_.mkdir(), state.mkdir()
    (bin_ / "thv").write_text(STUB_THV)
    (bin_ / "thv").chmod(0o755)
    out = tmp_path / "out.txt"
    env = dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", STUB_THV_STATE=str(state))
    p = subprocess.run(["bash", "-c", DRIVER, "driver", str(JOURNAL / "scripts"), str(_free_port()), mode, str(out)],
                       env=env, capture_output=True, text=True, timeout=60)
    lines = out.read_text().splitlines()
    assert p.returncode == 0, (p.stderr, lines)
    assert lines[0].startswith("started K-user-run1") and lines[0].endswith("alive=yes")
    assert lines[1] == "stopped pid_cleared=yes"
    assert lines[2].startswith("started K-shared-run1") and lines[2].endswith("alive=yes")
    assert lines[3] == f"after wait alive={survives}"
    assert lines[4] == "end port_free=yes"
    names = [ln.split("name=")[1].split()[0] for ln in lines if "name=" in ln]
    assert (names[0] != names[1]) == (mode == "unique")
    if mode == "unique":
        # invocation prefix (UTC + random suffix) + run tag + sequence; valid for thv (<= 100 chars)
        import re as _re
        assert all(_re.fullmatch(r"oj-c-stuga-\d{8}t\d{6}z-[0-9a-f]{6}-k-(user|shared)-run1-\d", n) for n in names), names


def _bash(script, *args, env=None):
    return subprocess.run(["bash", "-c", textwrap.dedent(script), "t", str(JOURNAL / "scripts"), *map(str, args)],
                          capture_output=True, text=True, timeout=60, env=env)


def test_thv_helper_waits_for_exit_and_for_the_port(tmp_path):
    p = _bash(r'''
        set -u
        . "$1/wpc_thv.sh"
        thv() { :; }
        THV_EXIT_WAIT_S=1
        ( trap "" TERM; sleep 30 ) & thv_launched $!
        sleep 0.2
        thv_stop && echo "stopped-after-kill" || echo "still-running"
        python3 -c "import socket,time,sys; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('127.0.0.1', int(sys.argv[1]))); s.listen(); time.sleep(1.5)" "$2" &
        sleep 0.4
        port_in_use "$2" && echo "busy"
        wait_port_free "$2" 5 && echo "free"
        thv_new_name "K-user-run1"; a="${THV_NAME}"; thv_new_name "K-user-run1"; [ "$a" != "${THV_NAME}" ] && echo "names-differ"
    ''', _free_port())
    assert p.stdout.split() == ["stopped-after-kill", "busy", "free", "names-differ"], (p.stdout, p.stderr)


def test_thv_helper_ignores_inherited_state_and_foreign_workloads(tmp_path):
    """Recheck R-08: THV_PID / THV_NAME exported in the operator's shell must never be killed or stopped."""
    victim = subprocess.Popen(["sleep", "30"])
    log = tmp_path / "thv_calls.txt"
    try:
        env = dict(os.environ, THV_PID=str(victim.pid), THV_NAME="someone-elses-workload", THV_SEQ="41",
                   THV_EXIT_WAIT_S="0", THV_PREFIX="evil", CALLS=str(log))
        p = _bash(r'''
            set -u
            . "$1/wpc_thv.sh"
            thv() { echo "$*" >> "${CALLS}"; }
            echo "pid=[${THV_PID}] name=[${THV_NAME}] seq=${THV_SEQ} wait=${THV_EXIT_WAIT_S}"
            case "${THV_PREFIX}" in oj-c-stuga-*) echo prefix-own ;; *) echo prefix-inherited ;; esac
            thv_stop; echo "stop rc=$?"
            # a name without this invocation's prefix is never stopped, even if the variables are set later
            THV_NAME="someone-elses-workload"; THV_PID="$2"; THV_START="not-its-start-time"
            thv_alive && echo alive || echo not-ours
            thv_stop; echo "stop2 rc=$?"
        ''', victim.pid, env=env)
        assert p.stdout.split("\n")[:5] == ["pid=[] name=[] seq=0 wait=20", "prefix-own", "stop rc=0", "not-ours", "stop2 rc=0"], p.stdout + p.stderr
        time.sleep(0.3)
        assert victim.poll() is None, "the foreign process was signalled"
        assert not log.exists() or "someone-elses-workload" not in log.read_text()
    finally:
        victim.kill()
        victim.wait()


def test_liveness_is_pid_plus_start_time(tmp_path):
    """Recheck R-09: a pid that now belongs to another process is not our thv."""
    a = subprocess.Popen(["sleep", "30"])
    try:
        start = runner.pid_start(a.pid)
        assert start and runner._pid_alive(a.pid, start) is True
        assert runner._pid_alive(a.pid, str(int(start) + 1)) is False      # same pid, another process
        p = _bash(r'''
            . "$1/wpc_thv.sh"
            [ "$(pid_start "$2")" = "$3" ] && echo same-start
            THV_PID="$2"; THV_START="$3"; thv_alive && echo alive
            THV_START="1"; thv_alive || echo reused-pid-is-not-ours
        ''', a.pid, start)
        assert p.stdout.split() == ["same-start", "alive", "reused-pid-is-not-ours"], p.stdout + p.stderr
    finally:
        a.kill()
        a.wait()
    assert runner.pid_start(a.pid) is None and runner._pid_alive(a.pid, start) is False


def test_operator_script_uses_the_helper():
    text = (JOURNAL / "scripts" / "wpc_run.sh").read_text()
    assert '. "${HERE}/wpc_thv.sh"' in text and 'THV_NAME="oj-c-stuga-thv"' not in text
    assert "thv_new_name" in text and "wait_port_free" in text and "--gateway-pid" in text and "invalidate" in text
    assert text.count("thv_alive") >= 2                              # after readiness and after the runner
    assert "thv_launched $!" in text and "--gateway-pid-start" in text
    assert "THV_[A-Z0-9_]*" in text                                  # THV_* is a refused override in counted runs
    helper = (JOURNAL / "scripts" / "wpc_thv.sh").read_text()
    assert 'THV_PID=""; THV_NAME=""; THV_START=""; THV_SEQ=0' in helper and "${THV_PID:-" not in helper
    assert subprocess.run(["bash", "-n", str(JOURNAL / "scripts" / "wpc_thv.sh")]).returncode == 0
