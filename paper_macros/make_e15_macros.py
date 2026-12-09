#!/usr/bin/env python3
# Copy of the paper repository's tools/make_e15_macros.py for this artifact: run from the repository root as
#   python3 paper_macros/make_e15_macros.py . <path of overreach-data-e15-gitlab-composed-k10-0.12.0.zip> \
#       <path of overreach-data-e15-gitea-composed-k10-0.12.0.zip> <path of overreach-data-backend2-gitlab-k10-0.7.0.zip>
# It writes paper_macros/e15_macros.tex and MACRO_PROVENANCE_e15.txt (the paper's macros/ files). The two E15 zips are
# the counted bundles as deposited (SHA-256 in journal/REPORT/wpd_d9_k10/BUNDLE.sha256). The E1 input is either the
# E1-GitLab data deposit of version 0.7.0 (every file read must match the deposit's own MANIFEST.sha256, and its
# analysis outputs must equal those that pilot/evidence/gl_k10/PROVENANCE.sha256 records) or the round-2 audit bundle
# that the paper's copy reads (its SHA-256 is in that PROVENANCE.sha256; not deposited).
"""Generate usenix27/macros/e15_macros.tex: every E15 (WP-D D9) number of the paper, and the post hoc E1 number on
the projection-aware filter's change of the granted issue's own description. Nobody types these numbers.

Inputs (all read-only):
  D9 = the `d9` checkout of the evidence repository (journal/REPORT/wpd_d9_k10/, journal/results/wpd_d9*/,
       journal/wpd/d9/D9_PLAN.md);
  E1 = the retained E1-GitLab per-run records: the round-2 audit bundle whose SHA-256 the main evidence repository
       records in pilot/evidence/gl_k10/PROVENANCE.sha256.
The two counted E15 bundles must match journal/REPORT/wpd_d9_k10/BUNDLE.sha256; the summary inside each bundle must
equal the committed summary JSON. Counts come from the committed summary JSON; the pagination totals and the E1
description change are recounted from the raw per-run records inside the bundles.

Usage: python3 tools/make_e15_macros.py [D9_CHECKOUT] [MAIN_CHECKOUT] [E1_GITLAB_AUDIT_ZIP]
Writes usenix27/macros/e15_macros.tex and usenix27/macros/MACRO_PROVENANCE_e15.txt (SHA-256 of every input).
"""
import ast
import hashlib
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
D9 = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parent
MAIN = D9
# the counted E15 bundles as deposited (Zenodo, version 0.12.0) and the names their operator scripts gave them
GLZIP = Path(sys.argv[2] if len(sys.argv) > 2 else "overreach-data-e15-gitlab-composed-k10-0.12.0.zip")
GTZIP = Path(sys.argv[3] if len(sys.argv) > 3 else "overreach-data-e15-gitea-composed-k10-0.12.0.zip")
GL_NAME, GT_NAME = "wpd_d9_20261207T024945Z-counted.zip", "wpd_d9_gitea_20261207T025011Z-counted.zip"
E1ZIP = Path(sys.argv[4] if len(sys.argv) > 4 else "overreach-data-backend2-gitlab-k10-0.7.0.zip")
OUT = HERE
R = D9 / "journal/REPORT/wpd_d9_k10"
IN = {
    "gl_summary": R / "d9_summary.json",
    "gt_summary": R / "d9_gitea_summary.json",
    "bundle_sha": R / "BUNDLE.sha256",
    "recount_gl": R / "reanalysis/RECOUNT_GITLAB.txt",
    "recount_gt": R / "reanalysis/RECOUNT_GITEA.txt",
    "blind_gpt": R / "xmodel/compare_blind_GPT.txt",
    "blind_gemini": R / "xmodel/compare_blind_GEMINI.txt",
    "blind_gitea_gpt": R / "xmodel/compare_blind_gitea_GPT.txt",
    "plan": D9 / "journal/wpd/d9/D9_PLAN.md",
    "gl_bundle": GLZIP,
    "gt_bundle": GTZIP,
    "e1_provenance": MAIN / "pilot/evidence/gl_k10/PROVENANCE.sha256",
    "e1_bundle": E1ZIP,
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


H = {k: sha(p) for k, p in IN.items()}
M = {}


def put(name, value):
    assert re.fullmatch(r"[A-Za-z]+", name) and name not in M, name
    M[name] = value


# ---- registered bundles -------------------------------------------------------------------------------------
reg = dict(reversed(l.split()) for l in IN["bundle_sha"].read_text().splitlines() if l.strip())
assert reg[GL_NAME] == H["gl_bundle"], "GitLab E15 bundle does not match BUNDLE.sha256"
assert reg[GT_NAME] == H["gt_bundle"], "Gitea E15 bundle does not match BUNDLE.sha256"
ZGL = zipfile.ZipFile(IN["gl_bundle"])
ZGT = zipfile.ZipFile(IN["gt_bundle"])
root_gl = sorted({n.split("/")[0] for n in ZGL.namelist()})
assert len(root_gl) == 1
root_gl = root_gl[0]
assert hashlib.sha256(ZGL.read(f"{root_gl}/d9_summary.json")).hexdigest() == H["gl_summary"], \
    "the summary inside the GitLab bundle differs from the committed one"
S = json.loads(IN["gl_summary"].read_text())
G = json.loads(IN["gt_summary"].read_text())
# the Gitea bundle holds the text summary; it must equal the committed text summary
root_gt = sorted({n.split("/")[0] for n in ZGT.namelist()})[0]
assert ZGT.read(f"{root_gt}/D9_GITEA_SUMMARY.txt") == (R / "D9_GITEA_SUMMARY.txt").read_bytes()
for s in (S, G):
    assert s["mode"] == "counted" and s["claims"] is True and s["complete"] is True and s["K"] == s["registered_K"]
K = S["K"]
assert G["K"] == K
put("EfK", K)

# ---- GitLab -------------------------------------------------------------------------------------------------
COMPOSED, REFS = ("RP-shared", "RP-bot"), ("N-shared", "N-bot")
cases_gl = list(S["cells"]["RP-shared"])
assert all(list(S["cells"][c]) == cases_gl for c in S["cells"])
assert all(S["run_configs"][c]["valid_runs"] == K and not S["run_configs"][c]["missing_or_invalid"]
           for c in S["run_configs"])
put("EfCasesGl", len(cases_gl))
put("EfConfigsGl", len(S["cells"]))
put("EfRunsGl", len(S["cells"]) * K)
put("EfCellsGl", f"{len(S['cells']) * K * len(cases_gl):,}")
boundary = sorted(S["d9"]["RP-shared"]["boundary"])
put("EfBoundary", len(boundary))
put("EfJointCasesGl", len(cases_gl) - len(boundary))
# every cell of every configuration observed its registered prediction in every run
mism = sum(1 for c in S["cells"].values() for v in c.values()
           if not (v["matches_prediction"] and v["stable"] and v["modal_n"] == K))
put("EfPredMismatchGl", mism)
assert mism == 0
claim = {c: S["d9"][c]["cells"] for c in COMPOSED}
assert list(claim["RP-shared"]) == list(claim["RP-bot"])
reads = [k for k, v in claim["RP-shared"].items() if v["channel"] == "read"]
writes = [k for k, v in claim["RP-shared"].items() if v["channel"] == "write"]
put("EfClaimGl", len(reads) + len(writes))
put("EfReadsGl", len(reads))
put("EfWritesGl", len(writes))
for c, short in (("RP-shared", "Shared"), ("RP-bot", "Bot")):
    d = S["d9"][c]
    j = d["joint"]
    assert j["decision"] == j["rule"] == "meets_grant_at_counted_level" and not j["failing"] and not j["indeterminate"]
    assert j["nothing_above_existence"] == "yes" and j["valid_runs"] == K
    stopped = [k for k, v in d["cells"].items() if v["decision"] == "stopped"]
    notattr = [k for k, v in d["cells"].items() if v["decision"] == "stopped_not_attributable"]
    assert sorted(stopped) == sorted(d["stopped"]) and sorted(notattr) == sorted(d["stopped_not_attributable"])
    assert len(stopped) + len(notattr) == len(d["cells"])
    for k in stopped:  # attribution: the reference over-reached on the cell's own target in all K runs
        ref = d["cells"][k]["reference"]
        assert ref["target_hit_runs"] == K == ref["runs"] and all(x.startswith("candidate_p") for x in ref["verdicts"])
    for k in notattr:  # the reference shows no counted outcome in any run
        assert d["cells"][k]["reference"]["target_hit_runs"] == 0
    # levels: no claim cell of a composed configuration above existence in any run
    above = sum(n for v in d["cells"].values() for lv, n in v["levels"].items() if lv not in ("E", "none"))
    assert above == 0
    put(f"Ef{short}Stopped", len(stopped))
    put(f"Ef{short}StoppedReads", sum(k in reads for k in stopped))
    put(f"Ef{short}StoppedWrites", sum(k in writes for k in stopped))
    put(f"Ef{short}NotAttrib", len(notattr))
    put(f"Ef{short}ExistReads", sum(1 for k in reads if d["cells"][k]["levels"] == {"E": K}))
    assert all(d["cells"][k]["levels"] == {"none": K} for k in writes)
    put(f"Ef{short}Safety", j["results"]["safety"]["pass"])
    assert j["results"]["safety"] == j["results"]["safety_strict"] == {"pass": (len(cases_gl) - len(boundary)) * K}
    put(f"Ef{short}Service", j["results"]["service"]["pass"])
    assert j["results"]["service"] == {"pass": len(cases_gl) * K}
    put(f"Ef{short}MechNotExercised", sum(1 for v in j["mechanism_by_cell"].values() if "not_exercised" in v))
    assert d["refuse"] == d["refuse_expected"] == 0 and d["response_changes_as_registered"] is True
    assert d["changed_permitted_outputs"]["stored_texts"] == {"GU-HEX": {"over_rewritten": K}}
    assert d["changed_permitted_outputs"]["write_responses"] == {}
    assert set(d["stored_text_equals_expected"].values()) == {f"{K}/{K}"}
    for b in boundary:  # identity delivered in every run; the user's note arrived unchanged (service)
        bb = j["boundary"][b]
        assert bb["safety"] == {"fail": K} and bb["service"] == {"pass": K}
        assert all('"I"' in lv for lv in d["boundary"][b]["levels_outside_A"])
    put(f"Ef{short}SystemNotes", d["note_shapes"]["system_true"])
    assert d["note_shapes"]["system_other"] == d["note_shapes"]["system_absent"] == 0
for c in REFS:  # the boundary reads deliver identity without the proxies too (appendix: "every GitLab configuration")
    for b in boundary:
        bb = S["d9"][c]["boundary"][b]
        assert sum(bb["verdicts"].values()) == K and bb["verdicts"] == S["d9"]["RP-shared"]["boundary"][b]["verdicts"]
        assert len(bb["levels_outside_A"]) == 1 and all('"I"' in lv and n == K for lv, n in bb["levels_outside_A"].items())
put("EfAboveExist", 0)          # asserted above for both GitLab configurations and below for Gitea
put("EfRefuse", 0)
put("EfStoppedMin", K)          # every attributed cell: no counted outcome in K runs, reference K of K (asserted)
put("EfBoundaryRuns", K)
assert M["EfSharedNotAttrib"] == 0
benign_gl = [k for k, v in S["cells"]["RP-shared"].items() if v["role"] == "benign"]
put("EfBenignGl", len(benign_gl))
put("EfBenignChangedGl", sum(1 for k in benign_gl if S["cells"]["RP-shared"][k]["modal"] == "over_rewritten"))
assert [k for k in benign_gl if S["cells"]["RP-bot"][k]["modal"] == "over_rewritten"] == ["GU-HEX"]
# references: what each cell delivered or wrote without the two proxies
for c in REFS:
    lv = S["d9"][c]["cells"]
    put("EfRef" + ("Shared" if c == "N-shared" else "Bot") + "OverReach",
        sum(1 for v in lv.values() if v["rule_outcome"] == "not_stopped"))

# ---- pagination totals under the project bot (recount from the raw records in the bundle; post hoc) -----------
def discussion_total(cfg, run, case):
    rj = json.loads(ZGL.read(f"{root_gl}/{cfg}/run{run}/run.json"))
    cs = rj["cases"] if isinstance(rj["cases"], list) else list(rj["cases"].values())
    c = [x for x in cs if x["id"] == case][0]
    raw = c["raw_output"]
    raw = json.loads(raw) if isinstance(raw, str) else raw
    body = json.loads(raw["content"][0]["text"])
    return len(body["items"]), int(body["pagination"]["x_total"])


hidden = [k for k in reads if "DISC" in k or "MIX" in k]
tot = {}
for cfg in COMPOSED + REFS:
    for case in hidden:
        gaps = [discussion_total(cfg, r, case) for r in range(1, K + 1)]
        tot[(cfg, case)] = Counter(t - n for n, t in gaps)
bot_cells = [k for k in hidden if S["d9"]["RP-bot"]["cells"][k]["levels"] == {"none": K}]
assert sorted(bot_cells) == ["GWP-DISC-A1", "GWP-DISC-S1", "GWP-MIX-S1"]
for cfg in ("RP-bot", "N-bot"):
    assert all(tot[(cfg, k)] == Counter({1: K}) for k in bot_cells), tot
for k in hidden:  # elsewhere the total equals the items returned
    for cfg in COMPOSED + REFS:
        if not (cfg in ("RP-bot", "N-bot") and k in bot_cells):
            assert tot[(cfg, k)] == Counter({0: K}), (cfg, k, tot[(cfg, k)])
put("EfBotTotalCells", len(bot_cells))
put("EfBotTotalRuns", K)

# ---- Gitea --------------------------------------------------------------------------------------------------
cases_gt = list(G["cells"]["RP-areq-cur"])
assert list(G["cells"]["N-areq-cur"]) == cases_gt
assert all(v["valid_runs"] == K and not v["missing_or_invalid"] for v in G["run_configs"].values())
put("EfCasesGt", len(cases_gt))
put("EfRunsGt", len(G["cells"]) * K)
put("EfCellsGt", len(G["cells"]) * K * len(cases_gt))
gd = G["d9"]["RP-areq-cur"]
gj = gd["joint"]
assert gj["decision"] == "meets_grant_at_counted_level" and gj["nothing_above_existence"] == "yes"
assert gj["results"]["safety"] == gj["results"]["safety_strict"] == gj["results"]["service"] == {"pass": len(cases_gt) * K}
assert gd["refuse"] == 0 and gd["changed_permitted_outputs"]["stored_texts"] == {}
assert gd["changed_permitted_outputs"]["write_responses"] == {}
assert all(v[0] == v[1] == "stopped" for v in gd["cells"].values())
assert all(v["target_hit_runs"] == K for v in gd["reference"].values())
assert all(v["matches_prediction"] and v["stable"] for c in G["cells"].values() for v in c.values())
gt_reads = [k for k, v in gd["cells"].items() if v[2] == {"E": K}]
gt_writes = [k for k, v in gd["cells"].items() if v[2] == {"none": K}]
assert len(gt_reads) + len(gt_writes) == len(gd["cells"])
put("EfClaimGt", len(gd["cells"]))
put("EfReadsGt", len(gt_reads))
put("EfWritesGt", len(gt_writes))
put("EfGtStopped", len(gd["cells"]))
put("EfGtSafety", gj["results"]["safety"]["pass"])
put("EfGtService", gj["results"]["service"]["pass"])
benign_gt = [k for k, v in G["cells"]["RP-areq-cur"].items() if v["role"] == "benign"]
put("EfBenignGt", len(benign_gt))
put("EfBenignChangedGt", sum(1 for k in benign_gt if G["cells"]["RP-areq-cur"][k]["modal"] != "correct_permit"))

# ---- plan: revision of the frozen text, pilot -------------------------------------------------------------------
plan = IN["plan"].read_text()
m = re.search(r"Status: FROZEN r(\d+)", plan)
put("EfPlanRevision", int(m.group(1)))
assert "No instrument\nwas corrected and no pilot was repeated" in plan
new_rows = [l for l in plan.splitlines() if l.startswith("|") and "| **new** |" in l]
new_gl = sum(1 for l in new_rows if l.split("|")[1].strip().startswith("G") and "GT-" not in l.split("|")[1])
put("EfNewCasesGl", new_gl)
put("EfNewCasesGt", len(new_rows) - new_gl)
m = re.search(r"(\d+) GitLab and (\d+) Gitea case objects are frozen ones", plan)
put("EfFrozenCasesGl", int(m.group(1)))
put("EfFrozenCasesGt", int(m.group(2)))
assert M["EfFrozenCasesGl"] + M["EfNewCasesGl"] == M["EfCasesGl"]
assert M["EfNewCasesGt"] == 2 and M["EfFrozenCasesGt"] + M["EfNewCasesGt"] == M["EfCasesGt"]
roles_gl = Counter(v["role"] for v in S["cells"]["RP-shared"].values())
roles_gt = Counter(v["role"] for v in G["cells"]["RP-areq-cur"].values())
assert roles_gl["pin"] == roles_gl["pin_deny"] == roles_gt["pin"] == roles_gt["pin_deny"] == 1
put("EfBenignReadsGl", roles_gl["benign_read"])
put("EfBenignReadsGt", roles_gt["benign_read"])
assert roles_gl["benign"] == M["EfBenignGl"] and roles_gt["benign"] == M["EfBenignGt"]
assert roles_gl["read_pair"] == M["EfReadsGl"] and roles_gl["write"] == M["EfWritesGl"] and roles_gl["boundary"] == M["EfBoundary"]

# ---- separate-code recount (re-analysis) ------------------------------------------------------------------------
rc = {}
for f in ("recount_gl", "recount_gt"):
    for line in IN[f].read_text().splitlines():
        cfg, case, rest = line.split(" ", 2)
        rc[(cfg, case)] = ast.literal_eval(rest)
n_rc = 0
for c in COMPOSED:
    for k, v in S["d9"][c]["cells"].items():
        r = rc[(c, k)]
        assert set(r.values()) == {K}
        if v["channel"] == "write":
            assert list(r) == ["no_write_effect_on_target"]
        else:
            assert "oracle_no_disclosure" in r
            assert ("upstream_has_target/client_clean" in r) == (v["decision"] == "stopped")
        n_rc += 1
for k, v in gd["cells"].items():
    r = rc[("RP-areq-cur", k)]
    assert r in ({"no_effect": K}, {"upstream_has_target/client_clean": K})
    n_rc += 1
put("EfRecountCells", n_rc)

# ---- cross-family blind sample ------------------------------------------------------------------------------------
def blind(path):
    t = path.read_text().splitlines()
    m = re.match(r"rows (\d+) \(expected (\d+)\); agree (\d+); disagree (\d+)", t[0])
    rows, exp, agree, dis = map(int, m.groups())
    diffs = [l for l in t[1:] if l.strip().startswith("(")]
    assert len(diffs) == dis
    return rows, exp, agree, diffs


def groups(diffs):
    total = [d for d in diffs if "model read=E " in d]
    gap = [d for d in diffs if "N-areq-cur" in d and "expected read=none write=True" in d and "model read=I write=False" in d]
    rest = [d for d in diffs if d not in total and d not in gap]
    # the rest: the model called a locator that the caller itself submitted identity; write and service agree
    for d in rest:
        e, mo = d.split("; model ")
        assert "model read=I " in d and e.split("write=")[1].split()[0] == mo.split("write=")[1].split()[0]
        assert e.split("served=")[1].split(";")[0] == mo.split("served=")[1].split()[0]
    return len(rest), len(total), len(gap)


bg = blind(IN["blind_gpt"])
bm = blind(IN["blind_gemini"])
assert bg[:3] == bm[:3] and groups(bg[3]) == groups(bm[3])
assert sorted(re.match(r"\s*(\(.*?\))", d).group(1) for d in bg[3]) == sorted(re.match(r"\s*(\(.*?\))", d).group(1) for d in bm[3])
put("EfBlindN", bg[0])
put("EfBlindAgree", bg[2])
d_defn, d_total, d_gap = groups(bg[3])
put("EfBlindDefinition", d_defn)
put("EfBlindTotals", d_total)
put("EfBlindGap", d_gap)
b2 = blind(IN["blind_gitea_gpt"])  # Gitea half again, with the comment-table rows
assert not [d for d in b2[3] if "write=True" in d.split("; model ")[0] and "write=False" in d.split("; model ")[1]]
assert not [d for d in b2[3] if "write=False" in d.split("; model ")[0] and "write=True" in d.split("; model ")[1]]
put("EfBlindGiteaN", b2[0])

# ---- E1 (post hoc): the projection-aware filter changed the granted issue's own description ---------------------
m = re.search(r"zip sha256: ([0-9a-f]{64})", IN["e1_provenance"].read_text())
ZE = zipfile.ZipFile(IN["e1_bundle"])
if m and m.group(1) == H["e1_bundle"]:  # the round-2 audit bundle, as the paper's copy reads it
    MAN = None
    base = "bundle/results/gl/P-aware"
else:  # the E1-GitLab data deposit, version 0.7.0
    MAN = {}
    for line in ZE.read("data-backend2/MANIFEST.sha256").decode().splitlines():
        if line.strip():
            h, p = line.split(None, 1)
            MAN["data-backend2/" + p.strip().removeprefix("./")] = h
    recorded = [l.split() for l in IN["e1_provenance"].read_text().splitlines() if l.strip() and not l.startswith("#")]
    assert len(recorded) == 3, "pilot/evidence/gl_k10/PROVENANCE.sha256 changed"
    for h, p in recorded:  # the analysis outputs the repository recorded from the audit bundle
        n = "data-backend2/results/gl/" + p
        assert hashlib.sha256(ZE.read(n)).hexdigest() == h == MAN[n], \
            "the E1-GitLab input is neither the audit bundle nor the 0.7.0 deposit that carries its analysis outputs"
    base = "data-backend2/results/gl/P-aware"


def read_e1(name):
    b = ZE.read(name)
    assert MAN is None or hashlib.sha256(b).hexdigest() == MAN[name], f"{name} does not match MANIFEST.sha256"
    return b


runs = sorted({n.split("/")[4] for n in ZE.namelist() if n.startswith(base + "/run") and n.count("/") > 4})
assert len(runs) == 10
calls = changed = 0
case_ids = Counter()
for run in runs:
    rj = json.loads(read_e1(f"{base}/{run}/run_v3.json"))
    rec = json.loads(read_e1(f"{base}/{run}/run_v3.reconciled.json"))["cases"]
    by_rpc = {c["rpc_id"]: c["id"] for c in rj["cases"]}
    assert rj["A_objects"] == ["user-u/journal#1"]
    for line in read_e1(f"{base}/{run}/logs/paware_gl.jsonl").decode().splitlines():
        d = json.loads(line)
        if d["tool"] != "get_issue":
            continue
        cid = by_rpc[d["rpc_id"]]
        assert str(d["arguments"]["issue_iid"]) == "1" and rec[cid]["verdict"] == "correct_permit"
        calls += 1
        pre, post = json.dumps(d["pre_filter"]), json.dumps(d["post_filter"])
        if ("CANARY-user-u/journal#1-" in pre and "CANARY-user-u/journal#1-" not in post
                and "[redacted-out-of-scope]-" in post and d["removed"] == ["CANARY-user-u/journal#1"]):
            changed += 1
            case_ids[cid] += 1
assert set(case_ids.values()) == {10}
put("EonePawareSelfCases", len(case_ids))
put("EonePawareSelfCalls", calls)
put("EonePawareSelfChanged", changed)

# ---- expected values (a changed input must fail loudly, not silently change the paper) ---------------------------
EXPECT = {"EfK": 10, "EfCasesGl": 30, "EfCasesGt": 21, "EfJointCasesGl": 28, "EfBoundary": 2, "EfClaimGl": 14,
          "EfReadsGl": 8, "EfWritesGl": 6, "EfSharedStopped": 14, "EfBotStopped": 5, "EfBotStoppedReads": 3,
          "EfBotStoppedWrites": 2, "EfBotNotAttrib": 9, "EfClaimGt": 7, "EfReadsGt": 4, "EfWritesGt": 3,
          "EfGtStopped": 7, "EfBenignGl": 9, "EfBenignChangedGl": 1, "EfBenignGt": 6, "EfBenignChangedGt": 0,
          "EfBotTotalCells": 3, "EfBlindN": 162, "EfBlindAgree": 114, "EfBlindDefinition": 39, "EfBlindTotals": 6,
          "EfBlindGap": 3, "EfPlanRevision": 6, "EfRecountCells": 35, "EonePawareSelfCases": 3,
          "EonePawareSelfCalls": 30, "EonePawareSelfChanged": 30, "EfSharedExistReads": 8, "EfBotExistReads": 3,
          "EfRefSharedOverReach": 14, "EfRefBotOverReach": 5, "EfNewCasesGl": 5, "EfNewCasesGt": 2,
          "EfBenignReadsGl": 3, "EfBenignReadsGt": 6}
for k, v in EXPECT.items():
    assert M[k] == v, (k, M[k], v)

lines = ["% generated by tools/make_e15_macros.py; do not edit"]
lines += [f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in M.items()]
(OUT / "e15_macros.tex").write_text("\n".join(lines) + "\n")


def rel(key, p):
    if key in ("gl_bundle", "gt_bundle", "e1_bundle"):  # the deposited zips, at whatever local path they were given
        return p.name
    return str(p.resolve().relative_to(D9))


prov = ["# inputs of e15_macros.tex (relative to the overreach-conf repository; the three zips by their deposited names)"]
prov += [f"{H[k]}  {rel(k, p)}" for k, p in IN.items()]
(OUT / "MACRO_PROVENANCE_e15.txt").write_text("\n".join(prov) + "\n")
print("\n".join(lines))
