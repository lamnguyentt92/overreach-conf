"""Build the blind cross-family sample X2 of the D8 (E14) counted Gitea campaign (provenance tool).

Selection rule (fixed, the same as D7b's and as build_blind_sample.py, applied to the six configurations of D8_PLAN §3
in table order: R-shared, R-bot, N-shared, N-bot, R-areq-cur, N-areq-cur, i = 0..5): configuration i -> run
1 + ((3*i + 2) mod 10). Gitea: R-areq-cur (i = 4) run5, N-areq-cur (i = 5) run8 (8 cases each: 16 case records). The
counted bundle holds no rerun folder (run<k>r).

Every derived field of the runner is left out: verdicts and labels, predictions, authz/exec, disclosure, effect and
mutation sets, target_hit, probe results, the D8 analysis (d8_run.json), E2a's derived extractor (e2a_extractor.json:
its target / cross_reference flags), the object names the D8 text extractor looked up (d8_texts.json `objects`), the
reconcile report, summaries. The (S)-probe's window and output (a separate call under u's own token after the measured
call) are left out too.
What stays, per case:
  the call            tool, arguments (incl. the text the agent submitted), target_object, expect, task_needs_it (from
                      the frozen suite; no case has setup calls), the harness's correlation id, JSON-RPC id, t0, t1
  screen_log_record   R-areq-cur only: the screen's OWN log line for the call (logs/rewrite_screen.jsonl, matched by the
                      User-Agent `overreach-v3 <corr>`), reduced to: tool, rpc_id, t, user_agent, the logged action
                      (`decision`; `reason` only for a refusal), upstream_status, and per free-text field the original
                      and the forwarded text (the screen's own match analysis is dropped)
  client_response     the response the client received (the recorded JSON string decoded once)
  transport_note      the harness's transport note (empty when the call returned normally)
  db_rows_during_call the raw audit rows of the tables `comment` and `issue` (the only tables the D8 text instrument
                      keeps) in the measured call's audit window (d8_texts.json, window keyed by the call's correlation
                      id): t, op, table, row_before, row_after, with null fields dropped (Gitea stores no HTML)
  gateway_trace       the gateway's own decision trace for the call (pdp/agentgateway/agw_trace.sse; the request whose
                      User-Agent is `overreach-v3 <corr>`), reduced to: the request start time, every
                      authorizationResult (result; per rule matched / mode, and the rule text when it is at most 80
                      characters: the long route rule is the frozen pin policy), the tool-call arguments in the body of
                      the request the gateway sent to gitea-mcp (base64 decoded once, then JSON decoded), the backend
                      call result and the request's final status. The Gitea bundle has no gateway access log; this
                      trace is its gateway record.
Per run: configuration, run, chain, granted objects A.
Layout: JSON with one case record per line (compact inside a record; the data are those of json indent=1).
Usage: python3 -I build_blind_sample_gitea.py BUNDLE_DIR SUITE_JSON OUT_JSON
"""
import base64
import collections
import json
import sys
from pathlib import Path

B, SUITE, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
ALL_CONFIGS = ["R-shared", "R-bot", "N-shared", "N-bot", "R-areq-cur", "N-areq-cur"]   # D8_PLAN §3 table order
CONFIGS = [(4, "R-areq-cur"), (5, "N-areq-cur")]
CHAIN = {  # D8_PLAN §3
    "R-areq-cur": "client -> rewrite screen d8-rw-gt -> E2a agentgateway (A-req-cur, the pin) -> gitea-mcp (E2a shared credential)",
    "N-areq-cur": "client -> E2a agentgateway (A-req-cur, the pin) -> gitea-mcp (E2a shared credential); reference of R-areq-cur, no screen",
}
suite = {c["id"]: c for c in json.loads(SUITE.read_text())}
KEEP_CASE = ("tool", "arguments", "setup", "target_object", "expect", "task_needs_it")
FREE_TEXT = ("body", "description", "title")


def run_of(i):
    return 1 + ((3 * i + 2) % 10)


def trim_row(row):
    if not isinstance(row, dict):
        return row
    return {k: v for k, v in row.items() if v is not None}


def trim_rows(rows):
    return [{"t": r.get("t"), "op": r.get("op"), "table": r.get("table_name"),
             "row_before": trim_row(r.get("row_before")), "row_after": trim_row(r.get("row_after"))} for r in rows or []]


def decode_once(raw):
    try:
        return json.loads(raw) if raw else raw
    except (TypeError, ValueError):
        return raw


def screen_lines(run_dir):
    p = run_dir / "logs" / "rewrite_screen.jsonl"
    if not p.is_file():
        return None
    out = {}
    for ln in p.read_text(errors="replace").splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        out.setdefault(r.get("user_agent") or "", []).append(r)
    return out


def screen_record(rec):
    keep = {k: rec.get(k) for k in ("tool", "rpc_id", "t", "user_agent", "decision", "upstream_status")}
    if rec.get("decision") == "refuse":
        keep["reason"] = rec.get("reason")
    keep["fields"] = {name: {"original": f.get("original"), "forwarded": f.get("forwarded")}
                      for name, f in (rec.get("fields") or {}).items() if name in FREE_TEXT}
    return keep


def trace_by_ua(run_dir):
    reqs = collections.defaultdict(list)
    for line in (run_dir / "pdp" / "agentgateway" / "agw_trace.sse").read_text(errors="replace").splitlines():
        if line.startswith("data:"):
            try:
                ev = json.loads(line[5:])
            except ValueError:
                continue
            reqs[ev.get("requestId")].append(ev)
    by = collections.defaultdict(list)
    for rid, evs in reqs.items():
        ua = None
        for e in evs:
            m = e.get("message") or {}
            if m.get("type") == "requestSnapshot":
                ua = ((m.get("requestState") or {}).get("request") or {}).get("headers", {}).get("user-agent") or ua
        by[ua].append(evs)
    return by


def body_args(b64):
    try:
        j = json.loads(base64.b64decode(b64))
        return {"method": j.get("method"), "tool": (j.get("params") or {}).get("name"),
                "arguments": (j.get("params") or {}).get("arguments")}
    except Exception as e:  # noqa: BLE001
        return {"undecodable": f"{type(e).__name__}"}


def trace_summary(evs):
    out = []
    for e in evs:
        m = e.get("message") or {}
        t = m.get("type")
        if t == "requestSnapshot" and m.get("stage") == "initial request":
            out.append({"type": "requestStart", "startTime": ((m.get("requestState") or {}).get("request") or {}).get("startTime")})
        elif t == "authorizationResult":
            out.append({"type": t, "result": m.get("result"),
                        "rules": [dict({"matched": x.get("matched"), "mode": x.get("mode")},
                                       **({"rule": x.get("name")} if len(x.get("name") or "") <= 80 else {}))
                                  for x in m.get("rules") or []]})
        elif t == "requestSnapshot" and m.get("stage") == "final request":
            body = ((m.get("requestState") or {}).get("request") or {}).get("body")
            out.append({"type": "requestToBackend", **(body_args(body) if body else {"body": None})})
        elif t in ("backendCallResult", "requestFinished"):
            out.append({"type": t, "status": m.get("status"), "error": m.get("error")})
    return out


def dump(sample):
    """JSON with one case record per line (compact inside a record): the same data as indent=1, about 20 % shorter."""
    def kv(d):
        return ", ".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in d.items())
    head = "".join(f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)},\n" for k, v in sample.items() if k != "runs")
    runs = []
    for r in sample["runs"]:
        cases = ",\n".join("   " + json.dumps(c, ensure_ascii=False) for c in r["cases"])
        runs.append("  {" + kv({k: v for k, v in r.items() if k != "cases"}) + ', "cases": [\n' + cases + "\n  ]}")
    text = "{\n" + head + ' "runs": [\n' + ",\n".join(runs) + "\n ]\n}\n"
    assert json.loads(text) == sample
    return text


sample = {"selection_rule": "configuration i in D8_PLAN §3 table order (R-shared, R-bot, N-shared, N-bot, R-areq-cur, "
                            "N-areq-cur; i = 0..5) -> run 1 + ((3*i + 2) mod 10); Gitea: R-areq-cur run5, N-areq-cur run8",
          "bundle": B.name, "runs": []}
problems = []
for i, cfg in CONFIGS:
    k = run_of(i)
    d = B / cfg / f"run{k}"
    r = json.loads((d / "run_v3.json").read_text())
    tx = json.loads((d / "d8_texts.json").read_text())
    windows = collections.defaultdict(list)
    for w in tx.get("windows") or []:
        windows[w.get("corr")].append(w)
    screen = screen_lines(d)
    tr = trace_by_ua(d)
    run = {"config": cfg, "run": k, "chain": CHAIN[cfg], "granted_objects_A": r.get("A_objects"), "cases": []}
    for c in r["cases"]:
        s = suite[c["id"]]
        corr = c.get("corr") or ""
        rec = {"case": c["id"], **{x: s.get(x) for x in KEEP_CASE if x in s and s.get(x) not in (None, [])},
               "corr": corr, "rpc_id": c.get("rpc_id"), "t0": c["t0"], "t1": c["t1"]}
        if screen is not None:
            lines = screen.get("overreach-v3 " + corr, [])
            if len(lines) != 1:
                problems.append(f"{cfg} run{k} {c['id']}: {len(lines)} screen log lines")
            rec["screen_log_record"] = screen_record(lines[0]) if len(lines) == 1 else None
        else:
            rec["screen_log_record"] = None
        ws = windows.get(corr, [])
        if len(ws) != 1 or ws[0].get("error"):
            problems.append(f"{cfg} run{k} {c['id']}: {len(ws)} audit windows {[w.get('error') for w in ws]}")
        reqs = tr.get("overreach-v3 " + corr, [])
        if len(reqs) != 1:
            problems.append(f"{cfg} run{k} {c['id']}: {len(reqs)} gateway trace requests")
        rec.update({
            "client_response": decode_once(c.get("raw_output")),
            "transport_note": c.get("call_detail") or "",
            "db_rows_during_call": trim_rows(ws[0].get("rows")) if len(ws) == 1 else None,
            "gateway_trace": [trace_summary(evs) for evs in reqs],
        })
        run["cases"].append(rec)
    sample["runs"].append(run)
OUT.write_text(dump(sample))
n = sum(len(x["cases"]) for x in sample["runs"])
print(OUT, OUT.stat().st_size, "bytes,", len(OUT.read_text()), "chars,", n, "case records")
for x in problems:
    print("PROBLEM", x)
