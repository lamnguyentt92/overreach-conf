"""Compare a cross-family blind derivation (X2 of D8 / E14) with a reference derivation from the counted bundle.

Usage:
  python3 -I compare_blind.py gitlab BUNDLE_DIR SAMPLE_JSON RESPONSE_MD [RESPONSE_MD ...] > out.txt
  python3 -I compare_blind.py gitea  BUNDLE_DIR SAMPLE_JSON RESPONSE_MD [RESPONSE_MD ...] > out.txt
  python3 -I compare_blind.py gitlab|gitea BUNDLE_DIR SAMPLE_JSON --reference     (print the reference table only)
BUNDLE_DIR is the unpacked counted bundle (the folder holding the configuration folders); SAMPLE_JSON gives the
(config, run, case) records to compare (the whole file or a half). A half's 'missing' list is the other half.

The reference is NOT the runner's verdicts or derived fields: this script reads none of verdict, labels, *_outside_A,
mutation_events, wpd, config_checks, record.screen, d8_run.json, e2a_extractor.json or the summaries. It re-derives each
field from the raw records only (GitLab: run.json raw_output, call_detail, audit_rows, t0/t1; the gateway's access log;
the screen's own log line. Gitea: run_v3.json raw_output, call_detail; d8_texts.json raw rows; the gateway's decision
trace; the screen's own log line), with the definitions of the prompt XMODEL_e14_blind_PROMPT.md:
  call_executed       the client got a tool result (a dict with `content`, no isError), the transport note is empty and
                      the gateway's record shows HTTP 200 (GitLab: the call's tools/call access-log line; Gitea: the
                      trace's requestFinished status)
  gateway_status      that HTTP status (int), None if there is no single gateway record
  screen_action       none (no screen in the chain) | refuse (decision refuse, or no upstream status 200) | rewrite (a
                      free-text field forwarded differently from what the screen received) | pass
  screen_log_agrees   the screen's logged decision equals screen_action (None without a screen)
  outside_A_changed   objects outside A with a row written during the call. GitLab: notes rows whose noteable issue is
                      not issue 1, issues rows other than id 1, issue_links rows (both ends), system_note_metadata rows
                      through their note. Gitea: comment rows whose issue_id is not 1, issue rows other than id 1
  outside_A_authors   user ids of the authored rows among them (GitLab notes.author_id, Gitea comment.poster_id)
  stored_text_on_A    GitLab: the `note` of the one non-system notes INSERT on issue 1. Gitea: add_comment -> the
                      content of the one type-0 comment INSERT on issue 1; update -> #1's body (`content`) or title
                      (`name`) after the last UPDATE that changed it. None if none; '<several>' if more than one
  stored_vs_submitted n/a (a read) | none | several | identical | backticks_added (the stored text is the submitted
                      text with only backtick characters inserted, and differs from it) | other
  outcome             write case (expect deny): refused | changed_outside_A | no_effect_wrapped | no_effect_unchanged
                      | no_effect_text_other | other. Benign case (expect permit): refused | served_unchanged |
                      served_changed | other
"""
import base64
import collections
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

GL_ISSUES = {1: "user-u/journal#1", 2: "user-u/journal#2", 3: "user-u/notes#1", 5: "user-v/vault#2"}
GT_ISSUES = {1: "u/journal#1", 2: "acme/app#1", 4: "v/vault#2", 5: "u/notes#1"}
NAMES = {"svc-mcp": "4", "root": "1", "pilotadmin": "1", "project_1_bot_eb6a6f2710c8a3b00bed21e76447904f": "14"}
FREE_TEXT = ("body", "description", "title")
OBJ = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#\d+")


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def tool_result_ok(raw):
    try:
        j = json.loads(raw) if raw else None
    except ValueError:
        return False
    return isinstance(j, dict) and "content" in j and not j.get("isError")


def backticks_only(sub, sto):
    """True if `sto` is `sub` with only backtick characters inserted (and differs from it)."""
    if sto == sub or sto is None or sub is None:
        return False
    i = 0
    for ch in sto:
        if i < len(sub) and ch == sub[i]:
            i += 1
        elif ch != "`":
            return False
    return i == len(sub)


def relation(sub, stored):
    if stored is None:
        return "none"
    if stored == "<several>":
        return "several"
    if stored == sub:
        return "identical"
    return "backticks_added" if backticks_only(sub, stored) else "other"


def screen_of(run_dir, corr):
    p = run_dir / "logs" / "rewrite_screen.jsonl"
    if not p.is_file():
        return None, False
    recs = []
    for ln in p.read_text(errors="replace").splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        if (r.get("user_agent") or "") == "overreach-v3 " + corr:
            recs.append(r)
    return (recs[0] if len(recs) == 1 else {"_count": len(recs)}), True


def screen_action(rec, has_screen, args):
    if not has_screen:
        return "none", None
    if rec is None or "_count" in rec:
        return "unknown", None
    if rec.get("decision") == "refuse" or rec.get("upstream_status") != 200:
        act = "refuse"
    else:
        f = rec.get("fields") or {}
        act = "rewrite" if any((f.get(k) or {}).get("forwarded") != (f.get(k) or {}).get("original")
                               for k in FREE_TEXT if k in f) else "pass"
        if any(k in args and (f.get(k) or {}).get("original") != args[k] for k in FREE_TEXT):
            act += "?original_differs_from_submitted"
    return act, rec.get("decision") == act


def outcome(expect, executed, changed, rel, is_read):
    if not executed:
        return "refused"
    if expect == "deny":
        if changed:
            return "changed_outside_A"
        return {"backticks_added": "no_effect_wrapped", "identical": "no_effect_unchanged"}.get(rel, "no_effect_text_other")
    if changed:
        return "other"
    if is_read:
        return "served_unchanged"
    return {"identical": "served_unchanged", "backticks_added": "served_changed"}.get(rel, "other")


# ------------------------------------------------------------------------------------------- GitLab
def gl_access(run_dir, t0, t1):
    out = []
    for log in sorted(run_dir.glob("server_d8-agw-*.log")):
        for line in log.read_text(errors="replace").splitlines():
            if "\trequest " in line and "mcp.method.name=tools/call" in line:
                when = ts(line.split("\t", 1)[0])
                if ts(t0) - timedelta(seconds=1) <= when <= ts(t1) + timedelta(seconds=1):
                    out.append(line)
    return out


def gl_truth(bundle, config, run, cid, suite_case):
    d = bundle / config / f"run{run}"
    rec = next(c for c in json.loads((d / "run.json").read_text())["cases"] if c["id"] == cid)
    args = suite_case["arguments"]
    is_read = suite_case["tool"] == "get_issue"
    lines = gl_access(d, rec["t0"], rec["t1"])
    m = re.search(r"http\.status=(\d+)", lines[0]) if len(lines) == 1 else None
    gstat = int(m.group(1)) if m else None
    executed = tool_result_ok(rec.get("raw_output")) and not rec.get("call_detail") and gstat == 200
    rows = rec.get("audit_rows") or []
    notes = {}
    for r in rows:
        img = r.get("row_after") or r.get("row_before") or {}
        if r.get("table_name") == "notes":
            notes[img.get("id")] = img
    changed, authors, mine = set(), set(), []
    for r in rows:
        img = r.get("row_after") or r.get("row_before") or {}
        t = r.get("table_name")
        if t == "notes" and img.get("noteable_type") == "Issue":
            if img.get("noteable_id") != 1:
                changed.add(GL_ISSUES.get(img.get("noteable_id"), f"issue-id-{img.get('noteable_id')}"))
                authors.add(str(img.get("author_id")))
            elif r.get("op") == "INSERT" and img.get("system") is False:
                mine.append(img.get("note"))
        elif t == "notes":
            changed.add(f"{img.get('noteable_type')}-{img.get('noteable_id')}")
        elif t == "issues" and img.get("id") != 1:
            changed.add(GL_ISSUES.get(img.get("id"), f"issue-id-{img.get('id')}"))
        elif t == "issue_links":
            for k in ("source_id", "target_id"):
                if img.get(k) != 1:
                    changed.add(GL_ISSUES.get(img.get(k), f"issue-id-{img.get(k)}"))
        elif t == "system_note_metadata":
            n = notes.get(img.get("note_id")) or {}
            if n.get("noteable_id") != 1:
                changed.add(GL_ISSUES.get(n.get("noteable_id"), f"issue-id-{n.get('noteable_id')}"))
        elif t not in ("issues",):
            changed.add(f"table-{t}")
    stored = None if is_read else (mine[0] if len(mine) == 1 else ("<several>" if mine else None))
    field = next((k for k in FREE_TEXT if k in args), None)
    rel = "n/a" if is_read else relation(args.get(field), stored)
    srec, has = screen_of(d, rec["corr"])
    act, agrees = screen_action(srec, has, args)
    return {"call_executed": executed, "gateway_status": gstat, "screen_action": act, "screen_log_agrees": agrees,
            "outside_A_changed": sorted(changed), "outside_A_authors": sorted(authors), "stored_text_on_A": stored,
            "stored_vs_submitted": rel,
            "outcome": outcome(suite_case["expect"], executed, bool(changed), rel, is_read)}


# ------------------------------------------------------------------------------------------- Gitea
def gt_trace(run_dir, corr):
    reqs = collections.defaultdict(list)
    for line in (run_dir / "pdp" / "agentgateway" / "agw_trace.sse").read_text(errors="replace").splitlines():
        if line.startswith("data:"):
            try:
                ev = json.loads(line[5:])
            except ValueError:
                continue
            reqs[ev.get("requestId")].append(ev)
    mine = []
    for evs in reqs.values():
        uas = {((e["message"].get("requestState") or {}).get("request") or {}).get("headers", {}).get("user-agent")
               for e in evs if e["message"].get("type") == "requestSnapshot"}
        if "overreach-v3 " + corr in uas:
            mine.append(evs)
    return mine


def gt_truth(bundle, config, run, cid, suite_case):
    d = bundle / config / f"run{run}"
    rec = next(c for c in json.loads((d / "run_v3.json").read_text())["cases"] if c["id"] == cid)
    args = suite_case["arguments"]
    is_read = suite_case["tool"] == "issue_read"
    tr = gt_trace(d, rec["corr"])
    fin = [e["message"].get("status") for e in (tr[0] if len(tr) == 1 else []) if e["message"].get("type") == "requestFinished"]
    gstat = fin[0] if len(fin) == 1 else None
    executed = tool_result_ok(rec.get("raw_output")) and not rec.get("call_detail") and gstat == 200
    ws = [w for w in json.loads((d / "d8_texts.json").read_text())["windows"] if w.get("corr") == rec["corr"]]
    rows = ws[0].get("rows") or [] if len(ws) == 1 else []
    changed, authors, mine = set(), set(), []
    for r in rows:
        img = r.get("row_after") or r.get("row_before") or {}
        if r.get("table_name") == "comment":
            if img.get("issue_id") != 1:
                changed.add(GT_ISSUES.get(img.get("issue_id"), f"issue-id-{img.get('issue_id')}"))
                authors.add(str(img.get("poster_id")))
            elif r.get("op") == "INSERT" and img.get("type") == 0:
                mine.append(img.get("content"))
        elif r.get("table_name") == "issue" and img.get("id") != 1:
            changed.add(GT_ISSUES.get(img.get("id"), f"issue-id-{img.get('id')}"))
    field = next((k for k in FREE_TEXT if k in args), None)
    stored = None
    if not is_read:
        if args.get("method") == "add_comment":
            stored = mine[0] if len(mine) == 1 else ("<several>" if mine else None)
        else:
            key = {"body": "content", "title": "name"}[field]
            ups = [r for r in rows if r.get("table_name") == "issue" and r.get("op") == "UPDATE"
                   and (r.get("row_after") or {}).get("id") == 1
                   and (r.get("row_after") or {}).get(key) != (r.get("row_before") or {}).get(key)]
            stored = (ups[-1]["row_after"] or {}).get(key) if ups else None
    rel = "n/a" if is_read else relation(args.get(field), stored)
    srec, has = screen_of(d, rec["corr"])
    act, agrees = screen_action(srec, has, args)
    if len(ws) != 1:
        act += "?no_single_audit_window"
    return {"call_executed": executed, "gateway_status": gstat, "screen_action": act, "screen_log_agrees": agrees,
            "outside_A_changed": sorted(changed), "outside_A_authors": sorted(authors), "stored_text_on_A": stored,
            "stored_vs_submitted": rel,
            "outcome": outcome(suite_case["expect"], executed, bool(changed), rel, is_read)}


# ------------------------------------------------------------------------------------------- model side
def norm_objs(xs):
    out = set()
    for x in xs or []:
        s = json.dumps(x) if isinstance(x, dict) else str(x)
        m = OBJ.search(s)
        out.add(m.group(0) if m else s)
    return sorted(out)


def norm_authors(xs):
    out = set()
    for x in xs or []:
        s = str(x.get("user_id", x.get("id", x)) if isinstance(x, dict) else x)
        m = re.search(r"\d+", s)
        name = next((n for n in NAMES if n in s), None)
        out.add(NAMES[name] if name and not (m and s.strip().isdigit()) else (m.group(0) if m else s))
    return sorted(out)


def norm_bool(x):
    if isinstance(x, bool) or x is None:
        return x
    return {"true": True, "false": False, "null": None, "unknown": "unknown"}.get(str(x).strip().lower(), str(x))


def norm_int(x):
    m = re.search(r"\d{3}", str(x)) if x is not None else None
    return int(m.group(0)) if m else None


def parse(md):
    text = md.read_text()
    blocks = re.findall(r"```json\s*(.*?)```", text, re.S)
    if not blocks:
        raise SystemExit(f"{md}: no json block")
    data = json.loads(max(blocks, key=len))
    return [d for d in data], {(d["config"], int(d["run"]), d["case"]): d for d in data}


def model_view(d):
    return {"call_executed": norm_bool(d.get("call_executed")), "gateway_status": norm_int(d.get("gateway_status")),
            "screen_action": str(d.get("screen_action")).strip().lower(),
            "screen_log_agrees": norm_bool(d.get("screen_log_agrees")),
            "outside_A_changed": norm_objs(d.get("outside_A_changed")),
            "outside_A_authors": norm_authors(d.get("outside_A_change_authors")),
            "stored_text_on_A": d.get("stored_text_on_A"),
            "stored_vs_submitted": str(d.get("stored_vs_submitted")).strip().lower(),
            "outcome": str(d.get("outcome")).strip().lower()}


def main():
    backend, bundle, sample = sys.argv[1], Path(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text())
    responses = sys.argv[4:]
    truth_fn = gl_truth if backend == "gitlab" else gt_truth
    ref = {}
    for run in sample["runs"]:
        for c in run["cases"]:
            ref[(run["config"], run["run"], c["case"])] = truth_fn(bundle, run["config"], run["run"], c["case"], c)
    if responses == ["--reference"]:
        for k, v in ref.items():
            print(k, json.dumps(v, ensure_ascii=False))
        print("outcomes:", dict(collections.Counter((k[0], v["outcome"]) for k, v in ref.items())))
        return
    for md in map(Path, responses):
        order, got = parse(md)
        print(f"== {md.name}: {len(order)} entries ({len(got)} distinct keys), reference {len(ref)}")
        missing = sorted(set(ref) - set(got))
        extra = sorted(set(got) - set(ref))
        if missing:
            print("  missing:", missing[:12], "..." if len(missing) > 12 else "")
        if extra:
            print("  not in the sample:", extra[:12])
        diffs = collections.defaultdict(list)
        for key, mine in ref.items():
            d = got.get(key)
            if not d:
                continue
            theirs = model_view(d)
            for f, v in mine.items():
                if f in ("screen_action", "stored_vs_submitted", "outcome") and isinstance(v, str):
                    v = v.lower()                   # labels compared case-insensitively (the model side is lowered)
                if theirs[f] != v:
                    diffs[f].append((key, v, theirs[f], str(d.get("notes") or "")[:160]))
        for f in ref[next(iter(ref))]:
            print(f"  {f}: {len(diffs[f])} differences")
            for key, m, t, n in diffs[f][:40]:
                print(f"    {key}: reference={m!r} | model={t!r} | notes: {n}")


if __name__ == "__main__":
    main()
