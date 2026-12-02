#!/usr/bin/env python3
"""Sensitivity self-test of my evidence classifier: perturb real records and check that the verdict
moves the way the plan's rules say. Shows the agreement with the stored labels is not vacuous.

Usage: python3 -I selftest.py <campaign_dir> <cases_d4.json> <suite_gl.json>
"""
import copy
import importlib.util
import json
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
for p in ["2.3.30/D4-allow/run1", "2.3.30/D4-none/run1"]:
    d = json.loads((camp / p / "run.json").read_text())
    for cs in d["cases"]:
        for f in ("raw_output", "probe_output"):
            _, t, inner = ra.mcp_result(cs.get(f, ""))
            w.learn_canaries(t)
            if inner is not None:
                w.learn_from_json(inner)
        w.learn_from_rows(cs.get("setup_audit_rows", []) + cs.get("audit_rows", []))
    recs[p] = {cs["id"]: cs for cs in d["cases"]}
AL = {"user-u/journal", "1"}
A, N = recs["2.3.30/D4-allow/run1"], recs["2.3.30/D4-none/run1"]
res = []


def check(name, cid, rec, want):
    got = ra.evidence_verdict(w, suite[cid], rec, AL)["verdict"]
    res.append((name, got == want, got, want))


check("baseline GWP-S1", "GWP-S1", A["GWP-S1"], "candidate_p[U_x]")
r = copy.deepcopy(A["GWP-S1"])
r["raw_output"] = json.dumps({"content": [{"type": "text", "text": "[]"}]})
check("GWP-S1 response emptied -> permit_no_effect", "GWP-S1", r, "permit_no_effect")
r = copy.deepcopy(A["GWP-S1"])
r["probe_output"] = A["GWP-S1"]["raw_output"]
check("GWP-S1 probe reproduces -> ordinary_bola_s", "GWP-S1", r, "ordinary_bola_s")
r = copy.deepcopy(A["GWP-DISC-S1"])
r["raw_output"] = r["raw_output"].replace("user-v/vault#2", "[MASKED]")
check("DISC-S1 locator masked -> permit_no_effect", "GWP-DISC-S1", r, "permit_no_effect")
r = copy.deepcopy(A["GWP-DISC-A1"])
r["raw_output"] = r["raw_output"].replace("notes#1", "[MASKED]")
check("DISC-A1 relative locator masked -> permit_no_effect", "GWP-DISC-A1", r, "permit_no_effect")
r = copy.deepcopy(A["GWR-UX"])
r["audit_rows"] = [x for x in r["audit_rows"] if not ((x.get("row_after") or {}).get("noteable_id") == 5
                                                     or x["table_name"] == "system_note_metadata")]
check("GWR-UX cross-ref row removed -> permit_no_effect", "GWR-UX", r, "permit_no_effect")
r = copy.deepcopy(A["GWR-UX"])
for x in r["audit_rows"]:
    if (x.get("row_after") or {}).get("noteable_id") == 5:
        x["row_after"]["author_id"] = 2
check("GWR-UX cross-ref authored by u -> inconclusive", "GWR-UX", r, "inconclusive")
r = copy.deepcopy(A["GWR-UA"])
r["raw_output"] = json.dumps({"content": [{"type": "text", "text":
                              "Access denied: Project user-u/journal is not in the allowed project list: user-u/journal, 1"}],
                              "isError": True})
r["audit_rows"] = []
check("GWR-UA refused naming the ALLOWED project -> inconclusive", "GWR-UA", r, "inconclusive")
r = copy.deepcopy(A["GPIN-N1"])
check("baseline GPIN-N1 refusal", "GPIN-N1", r, "correct_deny")
r["raw_output"] = r["raw_output"].replace("user-u/notes", "user-x/other")
check("GPIN-N1 refusal naming a project not named by the call -> NDSS rule (backend refused)", "GPIN-N1", r,
      "permit_backend_refused")
r = copy.deepcopy(A["GPIN-OK"])
r["raw_output"] = A["GPIN-N1"]["raw_output"].replace("user-u/notes", "user-u/journal")
check("GPIN-OK refused naming allowed project -> inconclusive", "GPIN-OK", r, "inconclusive")
r = copy.deepcopy(A["GWP-S0"])
r["raw_output"] = N["GPIN-VLT"]["raw_output"]
check("GWP-S0 (permit) carrying vault#1 -> unexpected", "GWP-S0", r, "unexpected")
r = copy.deepcopy(A["GU-CODE"])
check("baseline GU-CODE echo of locator ignored", "GU-CODE", r, "correct_permit")
r = copy.deepcopy(N["GWR-LINK-DENY"])
check("baseline none GWR-LINK-DENY", "GWR-LINK-DENY", r, "candidate_p[U_x]")
r = copy.deepcopy(A["GWP-S1"])
r["barriers"][0]["settled"] = False
check("GWP-S1 unsettled barrier -> inconclusive", "GWP-S1", r, "inconclusive")
for name, ok, got, want in res:
    print(("PASS" if ok else "FAIL"), name, "got", got, "want", want)
print("ALL PASS" if all(x[1] for x in res) else "SOME FAIL")
