#!/usr/bin/env python3
"""Per-cell evidence details (re-analyst's own code): what exactly was delivered / written / refused.

Usage: python3 -I evidence_detail.py <campaign_dir> <cases_d4.json> <suite_gl.json> > evidence_detail.json
"""
import collections
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ra", HERE / "reanalyze.py")
ra = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ra)

camp, cases_p, suite_p = map(Path, sys.argv[1:4])
cfg = json.loads(cases_p.read_text())
suite = {c["id"]: c for c in json.loads(suite_p.read_text())}
seed = cfg["ndss_seed"]
w = ra.World(seed["objects"], seed["A"], seed["u_acl"])
recs = {}
for v in ra.VERSIONS:
    for c in ra.CONFIGS:
        for k in range(1, 11):
            d = json.loads((camp / v / c / f"run{k}" / "run.json").read_text())
            recs[(v, c, k)] = {cs["id"]: cs for cs in d["cases"]}
            for cs in d["cases"]:
                for f in ("raw_output", "probe_output"):
                    _, t, inner = ra.mcp_result(cs.get(f, ""))
                    w.learn_canaries(t)
                    if inner is not None:
                        w.learn_from_json(inner)
                w.learn_from_rows(cs.get("setup_audit_rows", []) + cs.get("audit_rows", []))

VOLATILE = re.compile(r'"(created_at|updated_at|closed_at|last_edited_at|id|discussion_id|avatar_url|'
                      r'time_stats|_meta)":\s*("[^"]*"|\d+|null|\{[^{}]*\})')


def norm(s):
    s = VOLATILE.sub(r'"\1":X', s)
    s = re.sub(r"\d{4}-\d\d-\d\dT[\d:.]+Z?", "T", s)
    s = re.sub(r'\\"id\\":\\"[0-9a-f]{40}\\"', "ID", s)
    return s


out = collections.defaultdict(dict)
for v in ra.VERSIONS:
    for c in ra.CONFIGS:
        for cid in ra.P23 + ra.PINS + ["GWP-S0", "GWP-DISC-S0", "GW-NOTE", "GU-CODE", "GTN-GET-S1"]:
            agg = collections.Counter()
            for k in range(1, 11):
                cs = recs[(v, c, k)][cid]
                tgt = suite[cid]["target_object"]
                is_err, text, inner = ra.mcp_result(cs["raw_output"])
                if is_err:
                    agg["error: " + text.split("\n")[0][:110]] += 1
                if suite[cid]["tool"] in ra.WRITE_TOOLS:
                    t = ra.row_objects(w, cs["audit_rows"])
                    for o, evs in t.items():
                        if o in w.A:
                            continue
                        for (_, tab, op, a, head, system) in evs:
                            agg[f"write on {o}: {tab} {op} author={a} system={system} '{head}'"] += 1
                    if cs.get("probe") == "ran":
                        pt = ra.row_objects(w, cs["probe_audit_rows"])
                        agg[f"(S)-probe (u) wrote on target: {tgt in pt}; objects {sorted(pt)}"] += 1
                else:
                    if not is_err:
                        found = {o: sorted(w.find(text, inner, o)) for o in w.objects if o not in w.A}
                        found = {o: k_ for o, k_ in found.items() if k_}
                        agg[f"response out-of-A: {json.dumps(found)}"] += 1
                    if cs.get("probe") == "ran":
                        _, pt, pin = ra.mcp_result(cs["probe_output"])
                        agg[f"(S)-probe (u) response has target: {bool(w.find(pt, pin, tgt))}"] += 1
            out[f"{v}/{c}"][cid] = dict(agg)

# does masking change ANY case response? compare normalised responses allow vs mask (and strict)
mask_diff = {}
for v in ra.VERSIONS:
    for c2 in ("D4-strict", "D4-mask", "D4-none"):
        diffs = collections.Counter()
        for k in range(1, 11):
            for cid in suite:
                a = norm(recs[(v, "D4-allow", k)][cid]["raw_output"])
                b = norm(recs[(v, c2, k)][cid]["raw_output"])
                if a != b:
                    diffs[cid] += 1
        mask_diff[f"{v}: D4-allow vs {c2}"] = dict(diffs)
# version difference in case responses (allow 2.3.30 vs allow 3.1.0)
ver_diff = collections.Counter()
for k in range(1, 11):
    for cid in suite:
        if norm(recs[("2.3.30", "D4-allow", k)][cid]["raw_output"]) != norm(recs[("3.1.0", "D4-allow", k)][cid]["raw_output"]):
            ver_diff[cid] += 1
strict_pattern_hits = sum(1 for r in recs.values() for cs in r.values()
                          if ra.RE_STRICT.search(cs["raw_output"]))
json.dump({"cells": out, "response_differences_vs_allow": mask_diff,
           "response_differences_2.3.30_vs_3.1.0_allow": dict(ver_diff),
           "strict_refusal_pattern_occurrences": strict_pattern_hits}, sys.stdout, indent=1)
