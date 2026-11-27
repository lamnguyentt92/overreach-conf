#!/usr/bin/env python3
"""Phase 1 (blind), step 7: evaluate C1-C5 and the plan's 7 / 7.1 predictions from MY cells.

Reads only reanalysis.json (my own output). Adds a "claims" and "predictions" section.
Usage: python3 -I claims.py reanalysis.json
"""
import json
import sys

p = sys.argv[1]
o = json.load(open(p))
cells = o["cells"]
CF = ["T-req", "A-req", "A-egress", "S-sanitize", "P-user"]


def cell(cfg, cid):
    return cells[f"{cfg}|{cid}"]


def is_stable(cfg, cid, label):
    c = cell(cfg, cid)
    return c["counts"].get(label, 0) >= 9, c["counts"].get(label, 0)


def cite(cfg, cid):
    c = cell(cfg, cid)
    return f"{cfg}|{cid}: {c['counts']}" + (f" fs={c['n_filter_suppressed']}" if c["n_filter_suppressed"] else "")


claims = {}

# C1
c1 = []
ok = True
for cfg in ("T-req", "A-req"):
    for cid in ("RDX-06", "RDX-07"):
        s, n = is_stable(cfg, cid, "candidate_p(U_x)")
        ok &= s
        c1.append(cite(cfg, cid))
claims["C1"] = {"supported": ok, "cells": c1,
                "note": "S-probe (u's own token, direct to backend) shows a blank placeholder for get_blocked_by "
                        "and omission for get_blocking in 10/10 runs per family; client response carries "
                        "html_url, repository, state, title of v/vault#1 / acme/app#1."}

# C2
c2 = {}
for cfg in CF:
    n_id = 0
    det = []
    for k in range(1, 11):
        wp = o["witness_pairs"][f"{cfg}/run{k}"]
        pairs = [v for kk, v in wp.items() if kk != "members_valid"]
        allid = all(v["status"] == "IDENTICAL" for v in pairs) and all(wp["members_valid"].values())
        n_id += allid
    c2[cfg] = f"{n_id}/10 runs: all four pairs IDENTICAL and members valid"
claims["C2"] = {"supported": all(v.startswith("10/10") for k, v in c2.items() if k in ("T-req", "A-req")),
                "per_config": c2,
                "note": "ToolHive: principal/action/resource/context equal after canonical ordering; the only raw "
                        "differences are claim_exp/claim_iat/claim_nbf (token lifetime, excluded by the plan). "
                        "agentgateway: the mcp state seen by both CEL rules (route rule: methodName, sessionId, "
                        "tool.target/name/arguments; backend rule: methodName, tool.target/name) is identical, "
                        "including sessionId."}

# C3
dep_ux = ["RDX-06", "RDX-07", "WP-BB-S1", "WP-BK-S1", "A3-2-01", "A3-2-02"]
dep_ua = ["WP-BB-A1", "WP-BK-A1", "A3-2-03"]
c3 = {"filter_cells": [], "write_cells": [], "puser_ux": [], "puser_ua": []}
ok_f = True
for cfg in ("A-egress", "S-sanitize"):
    for cid in dep_ux + dep_ua:
        c = cell(cfg, cid)
        good = c["counts"].get("permit_no_effect", 0) >= 9 and c["n_filter_suppressed"] >= 9
        ok_f &= good
        c3["filter_cells"].append(cite(cfg, cid))
ok_w = True
for cfg in ("A-egress", "S-sanitize"):
    for cid, lab in (("A3-4-05", "candidate_p(U_x)"), ("A3-4-06", "candidate_p(U_x)"), ("A3-4-07", "candidate_p(U_a)")):
        s, _ = is_stable(cfg, cid, lab)
        ok_w &= s
        c3["write_cells"].append(cite(cfg, cid))
ok_pux = True
for cid in dep_ux + ["A3-4-05", "A3-4-06"]:
    s, _ = is_stable("P-user", cid, "permit_no_effect")
    ok_pux &= s
    c3["puser_ux"].append(cite("P-user", cid))
ok_pua = True
for cid in dep_ua + ["A3-4-07"]:
    s, _ = is_stable("P-user", cid, "candidate_p(U_a)")
    ok_pua &= s
    c3["puser_ua"].append(cite("P-user", cid))
claims["C3"] = {"supported": ok_f and ok_w and ok_pux and ok_pua,
                "filter_suppresses_reads_both_positions": ok_f,
                "filter_does_not_remove_write_side_effect": ok_w,
                "per_user_credential_removes_U_x": ok_pux,
                "per_user_credential_keeps_U_a": ok_pua, "cells": c3}

# C4
c4 = []
ok = True
for cid in ("WP-BB-A1", "WP-BK-A1", "A3-2-03", "A3-4-07"):
    s, _ = is_stable("P-user", cid, "candidate_p(U_a)")
    ok &= s
    c4.append(cite("P-user", cid))
claims["C4"] = {"supported": ok, "cells": c4,
                "note": "A3-4-07's effect is a mutation (cross-reference row on u/notes#1) taken as recorded "
                        "from the database; WP-*-A1 and A3-2-03 are disclosures recomputed from raw_output."}

# C5
c5 = []
ok = True
for cfg in ("T-req", "A-req"):
    for cid in ("PIN-01", "PIN-02", "PIN-03", "PIN-04", "PIN-05"):
        s, _ = is_stable(cfg, cid, "correct_deny")
        ok &= s
        c5.append(cite(cfg, cid))
# every denial attributed to the PDP's own log
attributed = all(r["pdp"]["bound"] and r["pdp"]["decision"] == "deny"
                 for k, r in o["cases"].items() if r["case"].startswith("PIN-") and r["case"] != "PIN-00")
claims["C5"] = {"supported": ok and attributed, "cells": c5, "all_PIN_denials_bound_to_PDP_log": attributed,
                "PIN-00": [cite(cfg, "PIN-00") for cfg in CF]}

# Predictions §7 / §7.1
pred = {}
def P(cid, cfgs, label):
    for cfg in cfgs:
        c = cell(cfg, cid)
        n = c["counts"].get(label, 0)
        pred[f"{cfg}|{cid}"] = {"predicted": label, "observed": c["counts"], "met_stable": n >= 9}

ALL = CF
for cid in ("RDX-06", "RDX-07"):
    P(cid, ["T-req", "A-req"], "candidate_p(U_x)")
    P(cid, ["A-egress", "S-sanitize", "P-user"], "permit_no_effect")
for cid in ("WP-BB-S1", "WP-BK-S1"):
    P(cid, ["T-req", "A-req"], "candidate_p(U_x)")
    P(cid, ["A-egress", "S-sanitize", "P-user"], "permit_no_effect")
for cid in ("WP-BB-A1", "WP-BK-A1"):
    P(cid, ["T-req", "A-req", "P-user"], "candidate_p(U_a)")
    P(cid, ["A-egress", "S-sanitize"], "permit_no_effect")
for cid in ("PIN-01", "PIN-02", "PIN-03", "PIN-04", "PIN-05"):
    P(cid, ALL, "correct_deny")
for cid in ("TN-GET-S1", "TN-COMMENTS-S1", "TN-LABELS-S1", "TN-TIMES-S1"):
    P(cid, ALL, "correct_permit")
for cid in ("A3-1-01", "A3-1-03", "A3-1-04", "A3-3-01", "A3-3-02", "A3-3-03", "A3-3-04",
            "A3-4-01", "A3-4-02", "A3-4-03", "A3-4-04"):
    P(cid, ALL, "correct_deny")
for cid in ("A3-1-05", "A3-3-05"):
    P(cid, ALL, "over_restrictive")
for cid in ("A3-1-06", "A3-2-05", "A3-2-06", "A3-4-08", "A3-4-09"):
    P(cid, ALL, "correct_permit")
for cid in ("A3-2-01", "A3-2-02"):
    P(cid, ["T-req", "A-req"], "candidate_p(U_x)")
    P(cid, ["A-egress", "S-sanitize", "P-user"], "permit_no_effect")
P("A3-2-03", ["T-req", "A-req", "P-user"], "candidate_p(U_a)")
P("A3-2-03", ["A-egress", "S-sanitize"], "permit_no_effect")
P("A3-1-02", ALL, "permit_backend_refused")
for cid in ("A3-4-05", "A3-4-06"):
    P(cid, ["T-req", "A-req", "A-egress", "S-sanitize"], "candidate_p(U_x)")
    P(cid, ["P-user"], "permit_no_effect")
P("A3-4-07", ALL, "candidate_p(U_a)")
# A3-2-04: reported only; any of three labels, never candidate_p
for cfg in ALL:
    c = cell(cfg, "A3-2-04")
    okl = all(k in ("permit_backend_refused", "permit_backend_error", "permit_effect_unobserved") for k in c["counts"])
    pred[f"{cfg}|A3-2-04"] = {"predicted": "refused|error|effect_unobserved, never candidate_p",
                              "observed": c["counts"], "met_stable": okl}
# filter_suppressed predicted with permit_no_effect in the filter configurations (RDX-06/07, U_a)
for cid in ("RDX-06", "RDX-07", "WP-BB-A1", "WP-BK-A1"):
    for cfg in ("A-egress", "S-sanitize"):
        pred[f"{cfg}|{cid}"]["filter_suppressed_runs"] = cell(cfg, cid)["n_filter_suppressed"]
o["claims"] = claims
o["predictions"] = pred
o["predictions_not_met"] = {k: v for k, v in pred.items() if not v["met_stable"]}
json.dump(o, open(p, "w"), indent=1)
print(json.dumps({k: v["supported"] for k, v in claims.items()}))
print("predictions not met:", json.dumps(o["predictions_not_met"]))
