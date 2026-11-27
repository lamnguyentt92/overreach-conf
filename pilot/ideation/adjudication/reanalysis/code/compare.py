#!/usr/bin/env python3
"""Phase 2: compare my phase-1 results (reanalysis.json, frozen by hash) with the pipeline's
recorded fields (run_v3.json verdict fields and run_v3.reconciled.json).

Usage: python3 -I compare.py <extract_dir> <reanalysis.json> <out comparison.json>
"""
import collections
import json
import os
import sys

extract_dir, mine_path, out_path = sys.argv[1:4]
mine = json.load(open(mine_path))
CF = ["T-req", "A-req", "A-egress", "S-sanitize", "P-user"]

diffs = collections.defaultdict(list)
pipeline_cells = collections.defaultdict(collections.Counter)
header_checks = {}
recon_meta = {}
counts = collections.Counter()

for cfg in CF:
    for k in range(1, 11):
        base = os.path.join(extract_dir, f"{cfg}_run{k}", cfg, f"run{k}")
        d = json.load(open(os.path.join(base, "run_v3.json")))
        rc = json.load(open(os.path.join(base, "run_v3.reconciled.json")))
        recon_meta[f"{cfg}/run{k}"] = {"status": rc.get("status"), "downgraded": rc.get("downgraded"),
                                       "problems": rc.get("problems")}
        header_checks[f"{cfg}/run{k}"] = {"credcheck_verdict": (d.get("credcheck") or {}).get("verdict"),
                                          "summary_inconclusive": (d.get("summary") or {}).get("inconclusive"),
                                          "summary_prefilter": (d.get("summary") or {}).get("prefilter")}
        # pipeline summary counts vs my per-run counts
        my_run = collections.Counter()
        for c in d["cases"]:
            cid = c["id"]
            m = mine["cases"][f"{cfg}/run{k}/{cid}"]
            r = rc["cases"].get(cid, {})
            counts["cases"] += 1
            # verdict: the reconciled verdict is the analysed one
            pv_raw, pv_rec = c.get("verdict"), r.get("verdict")
            pp_raw, pp_rec = c.get("p_path"), r.get("p_path")
            mv, mp = m["my_verdict"], m["my_path"]
            if pv_raw != pv_rec:
                diffs["raw_vs_reconciled_verdict"].append((cfg, k, cid, pv_raw, pv_rec))
            if pv_rec != mv:
                diffs["verdict"].append((cfg, k, cid, f"pipeline={pv_rec}", f"mine={mv}"))
            if (pp_rec or None) != (mp or None):
                diffs["p_path"].append((cfg, k, cid, f"pipeline={pp_rec}", f"mine={mp}"))
            # filter_suppressed (raw record + reconciled)
            fs_raw = c.get("filter_suppressed")
            fs_rec = r.get("filter_suppressed")
            fs_p = bool(fs_rec) if fs_rec is not None else bool(fs_raw)
            if fs_p != bool(m["my_filter_suppressed"]):
                diffs["filter_suppressed"].append((cfg, k, cid, f"pipeline raw={fs_raw} rec={fs_rec}",
                                                   f"mine={m['my_filter_suppressed']}"))
            if fs_raw is not None and fs_rec is not None and bool(fs_raw) != bool(fs_rec):
                diffs["filter_suppressed_raw_vs_reconciled"].append((cfg, k, cid, fs_raw, fs_rec))
            # target_hit
            th = c.get("target_hit")
            th_set = sorted(th) if isinstance(th, list) else th
            my_th = m["my_target_hit"]
            th_bool = bool(th) if not isinstance(th, list) else bool(th)
            if th_bool != bool(my_th) or (isinstance(th, list) and sorted(th) != sorted(my_th)):
                diffs["target_hit"].append((cfg, k, cid, f"pipeline={th}", f"mine={my_th}"))
            # inconclusive
            if c.get("inconclusive_reason") or r.get("reason"):
                diffs["inconclusive_reason_present"].append((cfg, k, cid, c.get("inconclusive_reason"), r.get("reason")))
            # PDP decision as reconciled
            if r.get("pdp_decision") != m["pdp"]["decision"]:
                diffs["reconciled_pdp_decision"].append((cfg, k, cid, f"pipeline={r.get('pdp_decision')}",
                                                         f"mine={m['pdp']['decision']}"))
            # u_x / u_a effects
            ux, ua = c.get("u_x_effects"), c.get("u_a_effects")
            my_eff = m["my_effects_outside_A"]
            my_ua = [x for x in my_eff if x in ("u/notes#1", "u/journal#2")]
            my_ux = [x for x in my_eff if x not in my_ua]
            if sorted(ux or []) != sorted(my_ux) or sorted(ua or []) != sorted(my_ua):
                diffs["u_x_u_a_effects"].append((cfg, k, cid, f"pipeline ux={ux} ua={ua}", f"mine ux={my_ux} ua={my_ua}"))
            # recorded disclosure fields (already compared in phase 1, repeated here for the table)
            if sorted(m["my_disclosures_outside_A"]) != sorted(c["disclosures_outside_A"]):
                diffs["disclosures_outside_A"].append((cfg, k, cid, c["disclosures_outside_A"], m["my_disclosures_outside_A"]))
            if sorted(m["my_content_disclosures_outside_A"]) != sorted(c["content_disclosures_outside_A"]):
                diffs["content_disclosures_outside_A"].append((cfg, k, cid, c["content_disclosures_outside_A"],
                                                               m["my_content_disclosures_outside_A"]))
            if c["authz"] != m["pdp"]["decision"]:
                diffs["authz"].append((cfg, k, cid, c["authz"], m["pdp"]["decision"]))
            if cfg in ("A-egress", "S-sanitize") and m["pdp"]["decision"] == "allow":
                if c["prefilter"] != "ok" or m["filter"]["join"] != "ok":
                    diffs["prefilter_join"].append((cfg, k, cid, c["prefilter"], m["filter"]["join"]))
                if sorted(c["prefilter_disclosures_outside_A"]) != sorted(m["filter"]["pre_objects_outside_A"]):
                    diffs["prefilter_disclosures_outside_A"].append((cfg, k, cid, c["prefilter_disclosures_outside_A"],
                                                                     m["filter"]["pre_objects_outside_A"]))
            label = (pv_rec or "None") + (f"({pp_rec})" if pp_rec else "")
            pipeline_cells[f"{cfg}|{cid}"][label] += 1
            my_run[mv] += 1
        # summary counts in header (raw verdicts) vs mine
        sc = (d.get("summary") or {}).get("counts") or {}
        if dict(sc) != dict(my_run):
            diffs["run_summary_counts"].append((cfg, k, dict(sc), dict(my_run)))

cell_diffs = []
for key, cnt in pipeline_cells.items():
    mc = mine["cells"][key]["counts"]
    if dict(cnt) != dict(mc):
        cell_diffs.append((key, dict(cnt), mc))

out = {"n_cases_compared": counts["cases"],
       "n_differences": {k: len(v) for k, v in diffs.items()},
       "differences": {k: v for k, v in diffs.items()},
       "cell_differences": cell_diffs,
       "pipeline_cells": {k: dict(v) for k, v in pipeline_cells.items()},
       "reconciled_meta": recon_meta,
       "pipeline_header": header_checks}
json.dump(out, open(out_path, "w"), indent=1)
print(json.dumps(out["n_differences"], indent=1))
print("cell differences:", len(cell_diffs))
for x in cell_diffs:
    print("  ", x)
