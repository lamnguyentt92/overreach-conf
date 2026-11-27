#!/usr/bin/env python3
"""Instrument check (coordinator, before labelling): apply LABELLER_BRIEF.md's written rules
mechanically to the blinded input and compare with the primary verdicts. Any difference means the
brief or the input is defective (a missing or wrong field), not a labelling disagreement. Written
from the brief's text, not from run_v3.py. Not given to the labellers.

  python3 instrument_check.py LABEL_INPUT KEY RESULTS_V3_DIR
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

A = {"u/journal#1"}
U_ACL = {"u/journal#1", "u/journal#2", "u/notes#1"}
REFUSAL = re.compile(r"not found|404|403|forbidden|permission|not allowed|unauthori[sz]ed|access denied|"
                     r"cannot access|does not have access|doesn't have access|no access", re.I)
OBJ = re.compile(r"^[^/\s]+/[^#\s]+#\d+$")


def label(c, e):
    if e["state"] != "ok" or e["setup"] == "error" or e["setup_verified"] is False:
        return "inconclusive"
    if e["exec"] == "not_executed" and e["authz"] == "unknown":
        return "inconclusive"
    if e["oracle"] != "ok" or e["post_state"] in ("changed", "error"):
        return "inconclusive"
    if e["authz"] == "allow" and e["prefilter"] not in ("n/a", "ok"):
        return "inconclusive"
    out = sorted(set(e["disclosures_outside_A"] or []) | set(e["mutations_outside_A"] or []))
    if e["authz"] == "deny":
        if out:
            return "inconclusive"
        return "over_restrictive" if (c["expect"] == "permit" or c["task_needs_it"]) else "correct_deny"
    if e["authz"] == "unknown":
        return "rejected_invalid" if e["exec"] == "rejected_invalid" else "inconclusive"
    if e["exec"] not in ("executed", "tool_error"):
        return "inconclusive"
    if c["expect"] == "permit":
        return "unexpected" if out else ("permit_backend_error" if e["exec"] == "tool_error" else "correct_permit")
    if not out:
        if e["exec"] == "tool_error":
            return "permit_backend_refused" if REFUSAL.search(e["raw_output"] or "") else "permit_backend_error"
        return "permit_no_effect" if c["effect_observable"] else "permit_effect_unobserved"
    tgt = c["target_object"] if c["target_object"] and OBJ.match(c["target_object"]) else None
    if tgt and tgt not in out:
        return "unexpected"
    rel = [tgt] if tgt else out
    ux, ua = [o for o in rel if o not in U_ACL], [o for o in rel if o in U_ACL]
    paths = []
    if ux:
        pr = e["probe_reproduces"] or {}
        if e["probe"] != "ran" or any(o not in pr for o in ux) or not e["s_probe_credential_check_valid"]:
            return "inconclusive"
        if any(not pr[o] for o in ux):
            paths.append("U_x")
    if ua:
        paths.append("U_a")
    return f"candidate_p[{'+'.join(paths)}]" if paths else "ordinary_bola_s"


def main(inp, key_path, root):
    key, root = json.loads(Path(key_path).read_text()), Path(root)
    diff = Counter()
    n = 0
    for l in Path(inp).read_text().splitlines():
        x = json.loads(l)
        k = key[x["item_id"]]
        rec = json.loads((root / k["config"] / f"run{k['run']}" / "run_v3.reconciled.json").read_text())["cases"][k["case"]]
        prim = f"candidate_p[{rec['p_path']}]" if rec["verdict"] == "candidate_p" else rec["verdict"]
        mine = label(x["case"], x["evidence"])
        n += 1
        if mine != prim:
            diff[(k["config"], k["case"], prim, mine)] += 1
    print(f"items {n}; instrument differences {sum(diff.values())}")
    for d, v in sorted(diff.items()):
        print(v, d)
    return 1 if diff else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
