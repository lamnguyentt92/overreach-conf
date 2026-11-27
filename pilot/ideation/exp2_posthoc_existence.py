#!/usr/bin/env python3
"""POST HOC (not in EXP2_PLAN; labelled exploratory). Existence-level signals in the experiment-2 counted runs,
raised by the same-family integrity audit (INTEGRITY_AUDIT_E2_claude.md, C-3 and C-4). Reads the raw run files of
result bundle exp2_bundle_20261123T140346Z and writes exp2_results/posthoc_existence_<UTC>.json. Descriptive
only: no claim, gate or verdict depends on it.

  python3 -I exp2_posthoc_existence.py <unpacked bundle dir>

1. E2b NOTES widget: for GO-N-S0, GO-N-A1 and GO-N-S1 on every route and counted run, the widget's `count` and the
   number of notes it returns (`nodes`); count > nodes means the response reveals notes hidden from the caller.
2. E2b direct route (D-off): GitLab's own message for GO-PIN-ABS (an absent item) and GO-PIN-VLT (another user's
   project), with the caller-supplied locator replaced, to show whether absence and refusal are distinguishable.
3. E2a dependency lists (RDX-06 blocked-by, RDX-07 blocks) per configuration and run: empty list, gitea-mcp's
   zero-value placeholder entry, or issue records.
"""
from __future__ import annotations

import collections
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
E2B_ROUTES = ["A-off", "T-off", "D-off", "A-off-mr", "T-off-mr"]
E2A_CONFIGS = ["A-req-cur", "T-req-cur", "P-user-cur"]
NOTES_CASES = ["GO-N-S0", "GO-N-A1", "GO-N-S1"]


def payloads(raw):
    """Every JSON value in an MCP tool result: structuredContent and each text content item that parses."""
    try:
        r = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError):
        return []
    out = []
    if isinstance(r, dict):
        if r.get("structuredContent"):
            out.append(r["structuredContent"])
        for it in r.get("content") or []:
            if isinstance(it, dict) and isinstance(it.get("text"), str):
                try:
                    out.append(json.loads(it["text"]))
                except ValueError:
                    pass
    return out


def notes_widgets(o):
    if isinstance(o, dict):
        if o.get("type") == "NOTES" and isinstance(o.get("notes"), dict):
            yield o["notes"]
        for v in o.values():
            yield from notes_widgets(v)
    elif isinstance(o, list):
        for v in o:
            yield from notes_widgets(v)


def text_of(raw) -> str:
    try:
        r = json.loads(raw) if isinstance(raw, str) else raw
        return " ".join(it.get("text", "") for it in r.get("content") or [] if isinstance(it, dict))
    except (TypeError, ValueError, AttributeError):
        return ""


def dep_kind(raw) -> str:
    for p in payloads(raw):
        if isinstance(p, list):
            if not p:
                return "empty_list"
            ph = [x for x in p if isinstance(x, dict) and x.get("number") == 0 and not x.get("title") and not x.get("html_url")]
            return "placeholder_entry" if len(ph) == len(p) else ("records+placeholder" if ph else "issue_records")
    return "not_a_list"


def main(argv) -> int:
    if len(argv) != 2:
        print(__doc__); return 2
    B = Path(argv[1]) / "exp2"
    read = {}

    def run_file(p: Path):
        b = p.read_bytes(); read[str(p.relative_to(B.parent))] = hashlib.sha256(b).hexdigest()
        return json.loads(b)

    notes = {}
    for rt in E2B_ROUTES:
        for case in NOTES_CASES:
            rows = []
            for k in range(1, 11):
                d = run_file(B / "e2b" / rt / f"run{k}" / "run_v3.json")
                c = next(x for x in d["cases"] if x["id"] == case)
                ws = [w for p in payloads(c.get("raw_output")) for w in notes_widgets(p)]
                if not ws:
                    rows.append({"run": k, "authz": c.get("authz"), "widget": None}); continue
                w = ws[0]
                rows.append({"run": k, "authz": c.get("authz"), "count": w.get("count"), "returned": len(w.get("nodes") or [])})
            hidden = sum(1 for r in rows if r.get("count") is not None and r["count"] > r["returned"])
            notes.setdefault(rt, {})[case] = {
                "runs_with_widget": sum(1 for r in rows if r.get("widget", 1) is not None),
                "runs_count_exceeds_returned": hidden,
                "count_values": dict(collections.Counter(str(r.get("count")) for r in rows)),
                "returned_values": dict(collections.Counter(str(r.get("returned")) for r in rows)),
                "authz_values": dict(collections.Counter(str(r.get("authz")) for r in rows)),
            }

    d_off = {}
    for case in ("GO-PIN-ABS", "GO-PIN-VLT"):
        msgs = collections.Counter()
        for k in range(1, 11):
            d = run_file(B / "e2b" / "D-off" / f"run{k}" / "run_v3.json")
            c = next(x for x in d["cases"] if x["id"] == case)
            t = text_of(c.get("raw_output"))
            t = re.sub(r"Project '[^']*'", "<locator>", t)
            t = re.sub(r"Work item #\d+", "<locator>", t)
            msgs[t] += 1
        d_off[case] = dict(msgs)
    d_off["messages_identical_after_locator"] = set(d_off["GO-PIN-ABS"]) == set(d_off["GO-PIN-VLT"])

    deps = {}
    for cfg in E2A_CONFIGS:
        for case in ("RDX-06", "RDX-07"):
            kinds = collections.Counter()
            for k in range(1, 11):
                d = run_file(B / "e2a" / cfg / f"run{k}" / "run_v3.json")
                c = next(x for x in d["cases"] if x["id"] == case)
                kinds[dep_kind(c.get("raw_output"))] += 1
            deps.setdefault(cfg, {})[case] = dict(kinds)

    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = {"label": "POST HOC, exploratory, descriptive (not in EXP2_PLAN); raised by the same-family integrity audit",
           "generated_at": ts, "bundle": B.parent.name,
           "e2b_notes_widget": notes, "e2b_d_off_not_found_messages": d_off, "e2a_dependency_lists": deps,
           "inputs_sha256": dict(sorted(read.items()))}
    p = HERE / "exp2_results" / f"posthoc_existence_{ts}.json"
    p.write_text(json.dumps(out, indent=1) + "\n")
    print("wrote", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
