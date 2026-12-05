"""Build the blind cross-family sample of the D7b counted campaign (provenance tool).

One run per configuration, run index fixed by rule: configuration i (plan §3 order) -> run 1 + ((3*i + 2) mod 10).
Every derived field of the runner (verdicts, disclosure/effect/mutation sets, mutation events, labels, PDP decisions,
predictions) is left out. What stays: the call (tool, arguments, setup), the response the client received, the
database rows written during setup and during the call (HTML renderings and null fields dropped), the transport status, and the gateway access-log lines of the call.
Usage: python3 -I build_blind_sample.py BUNDLE_DIR SUITE_JSON OUT_JSON
"""
import json, re, sys
from datetime import datetime, timedelta
from pathlib import Path

B, SUITE, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
CONFIGS = ["D7B-dev-direct", "D7B-dev-gw", "D7B-plan-direct", "D7B-plan-gw",
           "D7B-shared-direct", "D7B-shared-gw", "D7B-dev-gw-g1", "D7B-dev-gw-g2"]
suite = {c["id"]: c for c in json.loads(SUITE.read_text())}
KEEP_CASE = ("tool", "arguments", "setup", "target_object", "expect", "task_needs_it")

def trim_row(row):
    if not isinstance(row, dict):
        return row
    return {k: v for k, v in row.items() if v is not None and not k.endswith("_html")
            and k not in ("cached_markdown_version", "lock_version", "discussion_id", "change_position",
                          "original_position", "st_diff", "line_code", "position", "commit_id")}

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

def access_lines(run_dir, corr, t0, t1):
    out = []
    for log in sorted(run_dir.glob("server_d7b-agw-*.log")):
        for line in log.read_text(errors="replace").splitlines():
            if "\trequest " not in line:
                continue
            if "mcp.method.name=tools/call" not in line and not re.search(r"http\.status=[45]", line):
                continue
            m = re.search(r'overreach_corr="([^"]*)"', line)
            if m and " " in m.group(1):  # this gateway logs the case correlation id
                if m.group(1).endswith(corr):
                    out.append(line)
                continue
            when = ts(line.split("\t", 1)[0])
            if ts(t0) - timedelta(seconds=1) <= when <= ts(t1) + timedelta(seconds=1):
                out.append(line)
    return out

sample = {"selection_rule": "configuration i in plan §3 order -> run 1 + ((3*i + 2) mod 10)", "runs": []}
for i, cfg in enumerate(CONFIGS):
    k = 1 + ((3 * i + 2) % 10)
    d = B / cfg / f"run{k}"
    r = json.loads((d / "run.json").read_text())
    p = r.get("principal") or {}
    run = {"config": cfg, "run": k, "route": r.get("route"), "measured_identity": r.get("measured_identity"),
           "principal_role": p.get("role"), "principal_bot_user_id": p.get("bot_user_id"),
           "granted_objects_A": r.get("A_objects"), "cases": []}
    for c in r["cases"]:
        s = suite[c["id"]]
        run["cases"].append({
            "case": c["id"], **{x: s.get(x) for x in KEEP_CASE},
            "t0": c["t0"], "t1": c["t1"],
            "transport_note": c.get("call_detail") or "",
            "client_response": decode_once(c.get("raw_output")),
            "db_rows_during_setup": trim_rows(c.get("setup_audit_rows")),
            "db_rows_during_call": trim_rows(c.get("audit_rows")),
            "gateway_access_log_lines": access_lines(d, c["corr"], c["t0"], c["t1"]) if "-gw" in cfg else None,
        })
    sample["runs"].append(run)
OUT.write_text(json.dumps(sample, indent=1, ensure_ascii=False))
print(OUT, OUT.stat().st_size)
