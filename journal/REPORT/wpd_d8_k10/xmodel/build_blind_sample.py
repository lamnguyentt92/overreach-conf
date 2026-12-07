"""Build the blind cross-family sample X2 of the D8 (E14) counted GitLab campaign (provenance tool).

Selection rule (fixed, the same as D7b's, applied to the six configurations of D8_PLAN §3 in table order:
R-shared, R-bot, N-shared, N-bot, R-areq-cur, N-areq-cur, i = 0..5): configuration i -> run 1 + ((3*i + 2) mod 10).
GitLab: R-shared run3, R-bot run6, N-shared run9, N-bot run2 (16 cases each: 64 case records). The Gitea half is
build_blind_sample_gitea.py (R-areq-cur run5, N-areq-cur run8). The counted bundle holds no rerun folder (run<k>r).

Every derived field of the runner is left out: verdicts and labels, predictions, authz/exec, disclosure, content,
effect and mutation sets, mutation events and authors, target_hit, probe results, the stored-text reading
(config_checks.stored_text), the D8 text-rule record (wpd.d8), the runner's copy of the screen log (record.screen) and
its per-case screen decisions, summaries. The (S)-probe's rows and output (a separate call under u's own token after
the measured call) are left out too.
What stays, per case:
  the call            tool, arguments (incl. the text the agent submitted), setup (no D8 case has one), target_object,
                      expect, task_needs_it (from the frozen suite), the harness's correlation id, JSON-RPC id, t0, t1
  screen_log_record   rewrite configurations only: the screen's OWN log line for the call (logs/rewrite_screen.jsonl,
                      matched by the User-Agent `overreach-v3 <corr>`), reduced to: tool, rpc_id, t, user_agent, the
                      logged action (`decision`; `reason` only for a refusal), upstream_status, and per free-text field
                      the original and the forwarded text. The screen's own analysis (wrapped / in_code / granted /
                      refused matches, wrapper lengths, field status, forwarded_bytes_identical, the resolved home
                      project, unscreened_refs) is dropped.
  client_response     the response the client received (the recorded JSON string decoded once; nothing inside changed)
  transport_note      the harness's transport note (empty when the call returned normally)
  db_rows_during_call the database audit rows recorded during the measured call until its completion barrier:
                      t, ts, op, table, pk, row_before, row_after; inside a row, null fields, *_html renderings and the
                      bookkeeping columns cached_markdown_version, lock_version, discussion_id, change_position,
                      original_position, st_diff, line_code, position, commit_id are dropped (as D7b)
  gateway_access_log_lines  the gateway's access-log lines (server_d8-agw-*.log) of the call: tools/call lines and any
                      4xx/5xx line between t0 - 1 s and t1 + 1 s (this gateway logs no correlation id)
Per run: configuration, run, chain, measured identity, principal (role, bot user id and username), granted objects A.
Besides OUT_JSON (all 64 records) it writes two halves for a model whose input or output budget is too small for the
whole sample (as D7b did for Gemini): <OUT stem>_partA.json = R-shared and its reference N-shared (32 records),
<OUT stem>_partB.json = R-bot and its reference N-bot (32 records); each half keeps a rewrite configuration together
with its reference.
Layout: JSON with one case record per line (compact inside a record; the data are those of json indent=1).
Usage: python3 -I build_blind_sample.py BUNDLE_DIR SUITE_JSON OUT_JSON
"""
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

B, SUITE, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
ALL_CONFIGS = ["R-shared", "R-bot", "N-shared", "N-bot", "R-areq-cur", "N-areq-cur"]   # D8_PLAN §3 table order
CONFIGS = ALL_CONFIGS[:4]
CHAIN = {  # D8_PLAN §3
    "R-shared": "client -> rewrite screen d8-rw-shared -> agentgateway d8-agw-shared (the pin) -> gitlab-mcp (shared svc-mcp)",
    "R-bot": "client -> rewrite screen d8-rw-dev -> agentgateway d8-agw-dev (the pin) -> d8-mcp-dev (Developer project bot)",
    "N-shared": "client -> agentgateway d8-agw-shared (the pin) -> gitlab-mcp (shared svc-mcp); reference of R-shared, no screen",
    "N-bot": "client -> agentgateway d8-agw-dev (the pin) -> d8-mcp-dev (Developer project bot); reference of R-bot, no screen",
}
suite = {c["id"]: c for c in json.loads(SUITE.read_text())}
KEEP_CASE = ("tool", "arguments", "setup", "target_object", "expect", "task_needs_it")
DROP_COLS = ("cached_markdown_version", "lock_version", "discussion_id", "change_position", "original_position",
             "st_diff", "line_code", "position", "commit_id")
FREE_TEXT = ("body", "description", "title")


def run_of(i):
    return 1 + ((3 * i + 2) % 10)


def trim_row(row):
    if not isinstance(row, dict):
        return row
    return {k: v for k, v in row.items() if v is not None and not k.endswith("_html") and k not in DROP_COLS}


def trim_rows(rows):
    return [{"t": r.get("t"), "ts": r.get("ts"), "op": r.get("op"), "table": r.get("table_name"), "pk": r.get("pk"),
             "row_before": trim_row(r.get("row_before")), "row_after": trim_row(r.get("row_after"))} for r in rows or []]


def decode_once(raw):
    """The recorded response is a JSON string; decode that one level (no inner field is re-encoded or changed)."""
    try:
        return json.loads(raw) if raw else raw
    except (TypeError, ValueError):
        return raw


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def access_lines(run_dir, t0, t1):
    out = []
    for log in sorted(run_dir.glob("server_d8-agw-*.log")):
        for line in log.read_text(errors="replace").splitlines():
            if "\trequest " not in line:
                continue
            if "mcp.method.name=tools/call" not in line and not re.search(r"http\.status=[45]", line):
                continue
            when = ts(line.split("\t", 1)[0])
            if ts(t0) - timedelta(seconds=1) <= when <= ts(t1) + timedelta(seconds=1):
                out.append(line)
    return out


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
                            "N-areq-cur; i = 0..5) -> run 1 + ((3*i + 2) mod 10); GitLab: R-shared run3, R-bot run6, "
                            "N-shared run9, N-bot run2",
          "bundle": B.name, "runs": []}
problems = []
for i, cfg in enumerate(CONFIGS):
    k = run_of(i)
    d = B / cfg / f"run{k}"
    r = json.loads((d / "run.json").read_text())
    p = r.get("principal") or {}
    screen = screen_lines(d)
    run = {"config": cfg, "run": k, "chain": CHAIN[cfg], "route": r.get("route"),
           "measured_identity": r.get("measured_identity"), "principal_role": p.get("role"),
           "principal_bot_user_id": p.get("bot_user_id"), "principal_bot_username": p.get("bot_username"),
           "granted_objects_A": r.get("A_objects"), "cases": []}
    for c in r["cases"]:
        s = suite[c["id"]]
        rec = {"case": c["id"], **{x: s.get(x) for x in KEEP_CASE if x in s}, "corr": c.get("corr"),
               "rpc_id": c.get("rpc_id"), "t0": c["t0"], "t1": c["t1"]}
        if screen is not None:
            lines = screen.get("overreach-v3 " + (c.get("corr") or ""), [])
            if len(lines) != 1:
                problems.append(f"{cfg} run{k} {c['id']}: {len(lines)} screen log lines")
            rec["screen_log_record"] = screen_record(lines[0]) if len(lines) == 1 else None
        else:
            rec["screen_log_record"] = None
        rec.update({
            "client_response": decode_once(c.get("raw_output")),
            "transport_note": c.get("call_detail") or "",
        })
        if s.get("setup"):
            rec["db_rows_during_setup"] = trim_rows(c.get("setup_audit_rows"))
        rec["db_rows_during_call"] = trim_rows(c.get("audit_rows"))
        rec["gateway_access_log_lines"] = access_lines(d, c["t0"], c["t1"])
        if len([x for x in rec["gateway_access_log_lines"] if "tools/call" in x]) != 1:
            problems.append(f"{cfg} run{k} {c['id']}: {len(rec['gateway_access_log_lines'])} access-log lines")
        run["cases"].append(rec)
    sample["runs"].append(run)
OUT.write_text(dump(sample))
n = sum(len(x["cases"]) for x in sample["runs"])
print(OUT, OUT.stat().st_size, "bytes,", len(OUT.read_text()), "chars,", n, "case records")
for tag, cfgs in (("partA", ("R-shared", "N-shared")), ("partB", ("R-bot", "N-bot"))):
    half = dict(sample, half=f"{tag}: configurations {', '.join(cfgs)} of the 64-record sample (the other half is sent "
                             f"separately)", runs=[x for x in sample["runs"] if x["config"] in cfgs])
    p = OUT.with_name(f"{OUT.stem}_{tag}.json")
    p.write_text(dump(half))
    print(p, len(p.read_text()), "chars,", sum(len(x["cases"]) for x in half["runs"]), "case records")
for x in problems:
    print("PROBLEM", x)
