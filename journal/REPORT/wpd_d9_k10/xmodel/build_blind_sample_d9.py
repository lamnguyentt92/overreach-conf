"""Build the cross-family blind sample of the D9 (E15) counted campaigns (provenance tool).
Selection (fixed, as D7b and D8): configurations in D9_PLAN §3 table order RP-bot, RP-shared, N-bot, N-shared,
RP-areq-cur, N-areq-cur (i = 0..5) -> run 1 + ((3*i + 2) mod 10): runs 3, 6, 9, 2, 5, 8. Every case of the run.
Left out: every derived field (verdicts, labels, predictions, authz/exec, disclosure, content, effect and mutation
sets, target_hit, probes, levels, summaries, filter bookkeeping such as removed/placeholders/markers/changed).
Kept per case: id, group, target_object, expect, task_needs_it; the call (tool, arguments; for rewrite configurations
the text the agent submitted and the text forwarded); client_response (what the client received); upstream_response
(composed configurations: the backend's response before the filter); the database audit rows recorded during the
call (null fields, *_html and bookkeeping columns dropped); call_detail. Per run: configuration, host, measured
identity, granted objects A.
Usage: python3 -I build_blind_sample_d9.py GITLAB_BUNDLE_DIR GITEA_BUNDLE_DIR OUT_DIR"""
import json, re, sys
from pathlib import Path
GL, GT, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
ORDER = ["RP-bot", "RP-shared", "N-bot", "N-shared", "RP-areq-cur", "N-areq-cur"]
DROP = ("cached_markdown_version", "lock_version", "discussion_id", "change_position", "original_position", "st_diff",
        "line_code", "position", "commit_id")
def trim(row):
    return {k: v for k, v in row.items() if v is not None and not k.endswith("_html") and k not in DROP} if isinstance(row, dict) else row
def rows(rs):
    return [{"op": r.get("op"), "table": r.get("table_name"), "pk": r.get("pk"), "row_before": trim(r.get("row_before")),
             "row_after": trim(r.get("row_after"))} for r in rs or []]
def dec(s):
    try: return json.loads(s) if s else s
    except (TypeError, ValueError): return s
def logs(rd, name):
    m = {}
    p = rd / "logs" / name
    if p.exists():
        for l in p.read_text().splitlines():
            d = json.loads(l); k = re.search(r"/([A-Za-z0-9-]+)/call", d.get("user_agent", ""))
            if k: m[k.group(1)] = d
    return m
calls = {}
for i, cfg in enumerate(ORDER):
    B = GL if i < 4 else GT; run = 1 + ((3 * i + 2) % 10); rd = B / cfg / f"run{run}"
    rj = json.loads((rd / ("run.json" if (rd / "run.json").exists() else "run_v3.json")).read_text())
    scr, flt = logs(rd, "rewrite_screen.jsonl"), logs(rd, "gl_placeholder.jsonl")
    xw = {}   # Gitea: the extractor's comment-table rows per measured call (GitLab uses audit_rows)
    if (rd / "e2a_extractor.json").exists():
        for w in json.loads((rd / "e2a_extractor.json").read_text()).get("windows", []):
            k = re.search(r"/([A-Za-z0-9-]+)/call$", w.get("corr", ""))
            if k: xw[k.group(1)] = [{x: r.get(x) for x in ("op", "type_name", "target", "source", "cross_reference", "content")} for r in w.get("rows", [])]
    recs = []
    for c in (rj["cases"] if isinstance(rj["cases"], list) else rj["cases"].values()):
        cid = c["id"]; s = scr.get(cid); f = flt.get(cid)
        call = {}
        if s: call = {"tool": s.get("tool"), "arguments_as_submitted": s.get("arguments") or s.get("original"),
                      "screen_action": s.get("decision"),
                      "text_fields": {k: {"submitted": v.get("original"), "forwarded": v.get("forwarded")}
                                      for k, v in (s.get("fields") or {}).items() if isinstance(v, dict)}}
        elif f: call = {"tool": f.get("tool"), "arguments": f.get("arguments")}
        if call: calls[cid] = call
        rec = {"id": cid, "group": c.get("group"), "target_object": c.get("target_object"), "expect": c.get("expect"),
               "task_needs_it": c.get("task_needs_it"), "call": call or calls.get(cid, "same call as in the paired configuration"),
               "client_response": dec(c.get("raw_output")),
               "upstream_response": (f.get("pre_filter") if f else (c.get("pre_filter_output") if B == GT and cfg.startswith("RP") else None)),
               "db_rows_during_call": rows(c.get("audit_rows")) or xw.get(cid, []), "call_detail": c.get("call_detail")}
        if f: rec["client_response"] = f.get("post_filter")
        recs.append(rec)
    hdr = {"configuration": cfg, "host": "GitLab CE (vm-e)" if i < 4 else "Gitea 28.4.0 (vm-c)", "run": run,
           "measured_identity": rj.get("measured_identity"), "granted_objects_A": rj.get("A_objects")}
    (OUT / f"blind_{cfg}_run{run}.json").write_text(json.dumps({"run": hdr, "cases": recs}, indent=0, ensure_ascii=False))
    print(cfg, run, len(recs), (OUT / f"blind_{cfg}_run{run}.json").stat().st_size)
