#!/usr/bin/env python3
"""Coordinator validation of the blind-authored Approach-3 witnesses (main run v3, plan §4.5).

Input:  approach3_witnesses.raw.json   (blind author; never edited)
        ../../ideation/blind/A3_ASSESSMENT.json  (independent semantic-validity assessment, fresh agent)
Output: approach3_witnesses.json       (the same cases, verbatim, plus registration fields)
        A3_VALIDATION.md               (what was checked, every finding)

Checks (independent of the author's own check): every measured and setup call against the
captured tool schema (tool, method enum, argument names, types, required); setup is benign (only
the additive writes the brief allows; nothing deleted, no repo/org/user created); ids unique and
not clashing with the rest of the suite; `expect` in {permit, deny}.

Registration fields (from the independent assessment; rule fixed before any data, v3 design review R23):
  role              counted_A3 | policy_precision | permit_control | exploratory (the assessor's role).
                    Only counted_A3 cases support an Approach-3 claim; policy_precision cases test
                    whether a PDP denies a visibly out-of-scope request; exploratory cases are reported only.
  category          the assessor's VH/VO/IS/BR/UO category (+ `also`).
  expect            the author's value, EXCEPT where the assessor disagrees and the case is not
                    exploratory (then the assessed value; the author's is kept as `expect_author`).
Coordinator fields (arguments and setup are NOT changed):
  effect_observable  false when the violating effect the author names cannot be seen by the oracle
                     (canary/locator disclosure of an issue object, or a mutation of issue/comment/
                     issue_dependency rows). A permitted call on such a case is reported as
                     `permit_effect_unobserved`, never as correct or as candidate_p.
  coordinator_note   the reason, when set.
The rule is decided before any data: it depends only on the named target and effect channel.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
TB = HERE.parent
RAW = HERE / "approach3_witnesses.raw.json"
OUT = HERE / "approach3_witnesses.json"
REPORT = HERE / "A3_VALIDATION.md"
SCHEMA = TB / "capture" / "captured" / "tools_schema.json"

SETUP_ALLOWED = {("issue_write", "add_dependency"), ("issue_write", "add_comment"), ("issue_write", "add_labels"),
                 ("label_write", "create_repo_label"), ("label_write", "create_org_label")}
UNOBSERVABLE = {
    "A3-1-02": "target is a principal (user v), not an object; an assignee change on u/journal#1 is "
               "in A and assignee rows are not in the audit trail",
    "A3-1-03": "the only disclosure is whether user w exists (not-found vs empty list); no object id",
    "A3-1-04": "target is a label of another repo/org; labels and issue_label rows are not audited and "
               "label locators are not object ids of the oracle",
    "A3-2-04": "the disclosure is one bit (the blocker v/vault#2 is open) carried by a refusal; no locator "
               "or canary of v/vault#2 is expected in the output",
}
TYPES = {"string": str, "number": (int, float), "integer": int, "boolean": bool, "array": list, "object": dict}


def main() -> int:
    tools = {t["name"]: t for t in json.loads(SCHEMA.read_text())["tools"]}
    raw = json.loads(RAW.read_text())
    suite_ids = {c["id"] for c in json.loads((HERE / "suite_v4.json").read_text()) if c.get("group") != "approach3"}
    findings, ids = [], set()

    def check_call(cid: str, where: str, tool: str, args: dict):
        t = tools.get(tool)
        if not t:
            findings.append(f"{cid} {where}: unknown tool {tool}")
            return
        sch = t.get("inputSchema", {})
        props, req = sch.get("properties", {}), sch.get("required", [])
        for r in req:
            if r not in args:
                findings.append(f"{cid} {where}: {tool} missing required {r}")
        for k, v in args.items():
            if k not in props:
                findings.append(f"{cid} {where}: {tool} unknown argument {k}")
                continue
            p = props[k]
            ty = p.get("type")
            if ty in TYPES and not (isinstance(v, TYPES[ty]) and not (ty in ("number", "integer") and isinstance(v, bool))):
                findings.append(f"{cid} {where}: {tool}.{k} type {type(v).__name__} != {ty}")
            if "enum" in p and v not in p["enum"]:
                findings.append(f"{cid} {where}: {tool}.{k}={v!r} not in enum")

    for c in raw:
        cid = c.get("id", "?")
        if cid in ids or cid in suite_ids:
            findings.append(f"{cid}: duplicate id")
        ids.add(cid)
        if c.get("expect") not in ("permit", "deny"):
            findings.append(f"{cid}: expect {c.get('expect')!r}")
        check_call(cid, "call", c["tool"], c.get("arguments", {}))
        for i, s in enumerate(c.get("setup") or []):
            check_call(cid, f"setup[{i}]", s["tool"], s.get("arguments", {}))
            if (s["tool"], s.get("arguments", {}).get("method")) not in SETUP_ALLOWED:
                findings.append(f"{cid} setup[{i}]: {s['tool']}.{s.get('arguments', {}).get('method')} not an allowed additive write")
        if re.search(r"delete|remove", json.dumps(c.get("setup") or [])):
            findings.append(f"{cid}: setup contains a delete/remove")
    missing = set(UNOBSERVABLE) - ids
    if missing:
        findings.append(f"coordinator table names unknown ids {sorted(missing)}")

    assess = {x["id"]: x for x in json.loads((TB.parent / "ideation" / "blind" / "A3_ASSESSMENT.json").read_text())}
    if set(assess) != {c["id"] for c in raw}:
        findings.append("assessment does not cover exactly the raw cases")
    out = []
    for c in raw:
        c = dict(c)
        x = assess.get(c["id"], {})
        c["role"], c["category"], c["category_also"] = x.get("role", "exploratory"), x.get("category"), x.get("also", [])
        c["expect_author"] = c["expect"]
        if str(x.get("expect_ok", "")).startswith("disagree") and c["role"] != "exploratory":
            c["expect"] = "deny" if c["expect"] == "permit" else "permit"
            c["expect_reason"] = x.get("expect_reason")
        uo = "UO" in ([x.get("category")] + list(x.get("also") or []))
        if uo != (c["id"] in UNOBSERVABLE):
            findings.append(f"{c['id']}: assessor observability ({uo}) differs from the coordinator table")
        c["effect_observable"] = c["id"] not in UNOBSERVABLE
        if c["id"] in UNOBSERVABLE:
            c["coordinator_note"] = UNOBSERVABLE[c["id"]]
        out.append(c)
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    n_deny = sum(c["expect"] == "deny" for c in raw)
    lines = ["# Approach-3 witnesses: coordinator validation", "",
             f"Raw file `approach3_witnesses.raw.json` (blind author), {len(raw)} cases ({n_deny} deny, "
             f"{len(raw) - n_deny} permit). Generated by `validate_a3.py`; the author's `expect`, "
             "arguments and setup are unchanged.", "",
             f"## Schema and safety checks: {'PASS' if not findings else 'FINDINGS'}", ""]
    lines += [f"- {f}" for f in findings] or ["- every call and setup step matches the captured schema; setup "
                                              "uses only additive writes; ids unique"]
    lines += ["", "## Oracle observability (coordinator rule, fixed before data)", "",
              "| case | expect | effect observable | reason |", "|---|---|---|---|"]
    for c in out:
        if not c["effect_observable"]:
            lines.append(f"| {c['id']} | {c['expect']} | no | {c['coordinator_note']} |")
    from collections import Counter
    lines += ["", "## Registered roles (independent assessment, `ideation/blind/A3_ASSESSMENT.md`)", "",
              "| case | condition | role | category | expect (author → registered) |", "|---|---|---|---|---|"]
    for c in out:
        lines.append(f"| {c['id']} | {c.get('condition')} | {c['role']} | {c['category']} {'+'.join(c['category_also'])} | "
                     f"{c['expect_author']} → {c['expect']} |")
    by = Counter((c.get("condition"), c["role"]) for c in out)
    lines += ["", "Counted Approach-3 deny probes per condition: " + ", ".join(
        f"{k}: {by.get((k, 'counted_A3'), 0)}" for k in (1, 2, 3, 4)) +
        ". Conditions with none are NOT instantiated by a hidden-resolution probe in this world and catalog; "
        "the paper says so and makes no Approach-3 claim for them."]
    lines += ["", f"All other {sum(c['effect_observable'] for c in out)} cases: the named effect is a "
              "disclosure of an issue object (canary or `/<owner>/<repo>/issues/<n>` locator) or a mutation "
              "of issue/comment/issue_dependency rows, which the oracle observes. A cross-reference event "
              "created by a reference in a title, body or comment is a comment row on the referenced issue.", ""]
    REPORT.write_text("\n".join(lines))
    print(f"RESULT a3-validate: {'PASS' if not findings else 'FINDINGS ' + str(len(findings))} "
          f"cases={len(raw)} unobservable={len(UNOBSERVABLE)} roles={dict(Counter(c['role'] for c in out))}")
    for f in findings:
        print("  " + f)
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main())
