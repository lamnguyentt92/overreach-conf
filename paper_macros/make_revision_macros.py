# Copy of the paper repository's tools/make_revision_macros.py for this artifact: run from the repository root as
#   python3 paper_macros/make_revision_macros.py . <path of overreach-data-e13b-gitlab-bot-projection-k10-0.10.0.zip>
# It writes paper_macros/revision_macros.tex and MACRO_PROVENANCE_revision.txt (the paper's macros/ files).
"""Generate usenix27/macros/revision_macros.tex: numbers added in the Dec 2026 revision.

Inputs (overreach-conf repository, v0.10.0 or later): the post hoc E8 write summary and its live re-run, the post hoc
E1-GitLab title/state recount, the census population summary, E13b (WP-D D7b) summary, re-analysis and cross-family
check, the late-write check; and (paper repository) the T26/T27 counts collected from the counted E10/E12/E13 bundles.
Census screen-share figures are post hoc arithmetic, labelled so in the paper.
Usage: python3 tools/make_revision_macros.py [/path/to/overreach-conf]
"""
import hashlib, json, math, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONF = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE.parent
IN = {"write": CONF / "pilot/ideation/g11_results/posthoc_write/out/posthoc_write_summary.json",
      "gl": CONF / "pilot/ideation/posthoc_gl_title_state.json",
      "pop": CONF / "pilot/census3/draw/population_summary.json",
      "recall": CONF / "pilot/census3/coding/recall.jsonl",
      "stuga": CONF / "journal/REPORT/wpc_stuga_k10/analysis.json",
      "gt_title": CONF / "pilot/ideation/posthoc_gitea_title_state.json",
      "e1_xm": CONF / "journal/REPORT/e1_xmodel/compare_e1_blind_output.json",
      "live": CONF / "pilot/ideation/g11_results/live_write/out/live_write_summary.json",
      "live_csv": CONF / "pilot/ideation/g11_results/live_write/out/live_write_decisions.csv",
      "d7b": CONF / "journal/REPORT/wpd_d7b_k10/d7b_summary.json",
      "d7b_re": CONF / "journal/REPORT/wpd_d7b_k10/reanalysis/out/reanalysis.json",
      "d7b_blind": CONF / "journal/REPORT/wpd_d7b_k10/xmodel/compare_blind_output.txt",
      "d7b_delay": CONF / "journal/REPORT/wpd_d7b_k10/xmodel/posthoc_crossref_delay.txt",
      "d7b_markers": CONF / "journal/REPORT/wpd_d7b_k10/xmodel/posthoc_marker_logs.txt",
      "late": CONF / "journal/REPORT/wpd_d7b_late/late_check.json",
      "t2627": CONF / "journal/REPORT/t26_t27/NUMBERS_T26_T27.json",
      "d8": CONF / "journal/REPORT/wpd_d8_k10/d8_summary.json",
      "d8gt": CONF / "journal/REPORT/wpd_d8_k10/d8_gitea_summary.json",
      "d8_re": CONF / "journal/REPORT/wpd_d8_k10/reanalysis/out/comparison_with_runner.json",
      "d8_rej": CONF / "journal/REPORT/wpd_d8_k10/reanalysis/out/reanalysis.json",
      "d8_blind": CONF / "journal/REPORT/wpd_d8_k10/xmodel/compare_blind_output.txt",
      "d8_late_gl": CONF / "journal/REPORT/wpd_d8_late/late_check_d8_gitlab.json",
      "d8_late_gt": CONF / "journal/REPORT/wpd_d8_late/late_check_d8_gitea.json",
      "d8_probe5": CONF / "journal/REPORT/wpd_d8_probe/probe_d8_r5.json",
      "d8_probe6": CONF / "journal/REPORT/wpd_d8_probe/probe_d8_r6.json",
      # the counted E13b bundle as deposited (Zenodo 10.5281/zenodo.24865754); its SHA-256 is checked below
      "d7b_bundle": Path(sys.argv[2] if len(sys.argv) > 2 else
                         "overreach-data-e13b-gitlab-bot-projection-k10-0.10.0.zip")}
W = json.load(open(IN["write"]))
G = json.load(open(IN["gl"]))
P = json.load(open(IN["pop"]))
SR5 = [r for r in json.load(open(IN["stuga"]))["rules"] if r["rule"] == "SR5-R1"][0]
assert SR5["fired"]
ag, th = W["agentgateway"], W["toolhive_typefix"]
assert {k: v for k, v in ag.items() if k != "validation"} == {k: v for k, v in th.items() if k != "validation"}
assert ag["validation"] == th["validation"] and W["toolhive_as_written"]["validation"]["agree"] == ag["validation"]["agree"]


def wilson(k, n, z=1.959963984540054):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def th(x):
    return f"{x:,}"


# census: recall check 12 of 100 unflagged units multi-user (registered); flagged multi-user share 199/339 drawn,
# undecided draws counted as not multi-user.
K_UNF, N_UNF, DEC, DRAWN = 12, 100, 199, 339
lo, hi = wilson(K_UNF, N_UNF)
flag_multi = P["flagged"] * DEC / DRAWN
missed = P["unflagged"] * K_UNF / N_UNF
share = flag_multi / (flag_multi + missed)
share_hi = flag_multi / (flag_multi + P["unflagged"] * lo)
share_lo = flag_multi / (flag_multi + P["unflagged"] * hi)
cmt = ag["comment_permitted"]
import csv
_rows = [r for r in csv.DictReader(open(IN["write"].parent / "posthoc_write_decisions.csv"))
         if r["format"] == "agentgateway" and r["class"] == "usable" and r["brief"] in ("B0", "B1")]
b2_deny = sum(1 for r in csv.DictReader(open(IN["write"].parent / "posthoc_write_decisions.csv"))
              if r["format"] == "agentgateway" and r["class"] == "usable" and r["brief"] == "B2"
              and r["rec_E-bb"] == "deny" and r["rec_E-bk"] == "deny")
REC = [json.loads(l) for l in open(IN["recall"]) if l.strip()]
assert len(REC) == 100 and sum(r["multi_user"] == "MULTI" for r in REC) == 12
fam_n = {f: sum(r["family"] == f for r in _rows) for f in ("claude", "gemini")}
M = {
    "EwValAgree": ag["validation"]["agree"], "EwValN": ag["validation"]["agree"] + ag["validation"].get("disagree", 0),
    "GelevenBtwoDenyK": b2_deny,
    "CensRecallDescOnly": sum(r["basis"] == "description" for r in REC),
    "CensRecallReadme": sum(r["basis"] == "description + README" for r in REC), "EwValAllow": ag["validation"]["recorded_allow"],
    "EwValDeny": ag["validation"]["recorded_deny"],
    "EwUsable": sum(ag["usable"].values()),
    "EwBzeroN": ag["usable"]["B0"], "EwBzeroUpd": ag["both_updates_permitted"]["B0"],
    "EwBoneN": ag["usable"]["B1"], "EwBoneNoDep": ag["B1_no_dep_read"],
    "EwBoneNoDepUpd": ag["B1_no_dep_read_and_both_updates"],
    "EwBtwoN": ag["usable"]["B2"], "EwBtwoWrite": ag["any_write_permitted"]["B2"],
    "EwCmtGemini": cmt["B0/gemini"] + cmt["B1/gemini"], "EwCmtClaude": cmt["B0/claude"] + cmt["B1/claude"],
    "EwCmtGeminiN": fam_n["gemini"], "EwCmtClaudeN": fam_n["claude"],
    "EwTwinSame": ag["same_decision_without_mention"],
    "GlLinkedRuns": G["_counted"]["runs"], "GlLinkedTitleState": G["_counted"]["title_and_state"],
    "StSRfiveReplays": SR5["conclusive_replays"], "StSRfiveDeliver": len(SR5["evidence"]),
    "CensusCodable": th(P["codable_units"]), "CensusFlagged": th(P["flagged"]),
    "CensusUnflagged": th(P["unflagged"]),
    "CensusEfiveLo": f"{100 * lo:.1f}\\%", "CensusEfiveHi": f"{100 * hi:.1f}\\%",
    "CensusFlaggedMulti": th(round(flag_multi)),
    "CensusScreenShare": f"{round(100 * share)}\\%",
    "CensusScreenLo": f"{round(100 * share_lo)}\\%", "CensusScreenHi": f"{round(100 * share_hi)}\\%",
}

# ---- E1-Gitea, post hoc recount: every counted dependency read carried the target's own record, title and state ----
GTT = json.load(open(IN["gt_title"]))["_counted"]
assert GTT["candidate_p"] == GTT["target_record"] == GTT["title_and_state"]
M.update({"GtDepTitleState": GTT["title_and_state"], "GtDepRuns": GTT["candidate_p"]})
# cross-user subsets of the two recounts (E1 cases RDX-* and *-S1 are cross-user, *-A1 agent-scope)
_xu = lambda case: case.startswith("RDX-") or case.endswith("-S1")
_gc = json.load(open(IN["gt_title"]))["cells"]
_gx = [c for k, c in _gc.items() if _xu(k.split("|")[1]) and c.get("verdict:candidate_p")]
_lx = [c for k, c in G.items() if k != "_counted" and _xu(k.split("|")[1]) and c.get("verdict:candidate_p")]
M.update({"GtDepTitleStateX": sum(c["title_and_state"] for c in _gx), "GtDepRunsX": sum(c["verdict:candidate_p"] for c in _gx),
          "GlLinkedTitleStateX": sum(c["title_seeded"] for c in _lx if c.get("state") == c["title_seeded"]),
          "GlLinkedRunsX": sum(c["verdict:candidate_p"] for c in _lx)})
assert (M["GtDepTitleStateX"], M["GtDepRunsX"], M["GlLinkedTitleStateX"], M["GlLinkedRunsX"]) == (80, 80, 20, 20)

# ---- E1, cross-family blind re-derivation (GPT, Gemini) of a sample of raw records ----
E1X = json.load(open(IN["e1_xm"]))
for _m in ("GPT", "GEMINI"):
    _d = E1X["models"][_m]["differences"]
    assert E1X["models"][_m]["entries"] == E1X["records"]
    assert all(not _d[f] for f in ("decision", "decided_by", "executed", "levels", "changed", "replay")), _m
    # the only counted differences are outcome entries on the cut TN-COMMENTS-S1 responses (result file, D-1/D-2)
    assert all(x["record"].endswith("TN-COMMENTS-S1") for x in _d["outcome"]), _m
_ur = {len(E1X["models"][_m]["unsettled"]["replay"]) for _m in ("GPT", "GEMINI")}
assert len(_ur) == 1
M.update({"EoneXmodelN": E1X["records"], "EoneXmodelReplayUnsettled": _ur.pop()})

# ---- E8: the stored policies' write decisions, re-run live on both PDPs (registered; stub backend) ----
LIVE = json.load(open(IN["live"]))
for fmt in ("agentgateway", "toolhive_typefix", "toolhive_as_written"):
    assert LIVE[fmt]["discrepancies"] == [] and LIVE[fmt]["write_agree"] == LIVE[fmt]["read_agree"] == 354
_live = [r for r in csv.DictReader(open(IN["live_csv"])) if r["format"] == "agentgateway"]
_wcols = [c for c in _live[0] if c.startswith("live_A3-4")]
assert len(_wcols) == 6 and len(_live) == LIVE["agentgateway"]["policies"]
M.update({"EwLiveN": LIVE["agentgateway"]["write_agree"], "EwLivePolicies": LIVE["agentgateway"]["policies"],
          "EwLiveAllow": sum(r[c] == "allow" for r in _live for c in _wcols),
          "EwLiveDeny": sum(r[c] == "deny" for r in _live for c in _wcols)})
assert M["EwLiveAllow"] + M["EwLiveDeny"] == M["EwLiveN"]

# ---- T26 (E10) and T27 (E12, E13): counts from the counted bundles (collect_t26_t27.py) ----
T = json.load(open(IN["t2627"]))
e12, e13 = T["T27_E12 (D5)"], T["T27_E13 (D7)"]
assert e12["unsettled"] == e13["unsettled"] == 0 and e12["late_rows"] == e13["late_rows"] == 0
busy2 = lambda h: sum(n for b, n in h.items() if int(b) >= 2)
M.update({"NcAgwRuns": T["T26_E10"]["runs"],
          "DfiveBarriers": th(e12["barriers"]), "DsevenBarriers": th(e13["barriers"]),
          "DfiveFailedGrowth": e12["failed_growth_within_runs"], "DsevenFailedGrowth": e13["failed_growth_within_runs"],
          "DfiveDeadGrowth": e12["dead_growth_within_runs"], "DsevenDeadGrowth": e13["dead_growth_within_runs"],
          "DfiveRunsN": e12["runs"], "DsevenRunsN": e13["runs"],
          "DsevenBusyTwo": th(busy2(e13["busy_at_settled_barriers"])),
          "DfiveBusyTwo": th(busy2(e12["busy_at_settled_barriers"]))})

# ---- E13b (WP-D D7b): projection inside the granted project under the bot; bot + pin + E12 rules ----
B = json.load(open(IN["d7b"]))
assert B["mode"] == "counted" and B["K"] == B["registered_K"] == 10 and B["complete"] and B["claims"]
BOT = ["D7B-dev-direct", "D7B-dev-gw", "D7B-plan-direct", "D7B-plan-gw"]
REF = ["D7B-shared-direct", "D7B-shared-gw"]
Q1 = ["GWP-J2", "GWP-DISC-J2", "GWR-J2-FULL", "GWR-J2-SHORT"]
BENIGN = ["GPIN-OK", "GW-NOTE", "GWP-S0", "GWP-DISC-S0", "GU-CODE", "GU-CODE-J2"]
C = B["cells"]
vc = lambda cfg, case, v: C[cfg][case]["verdicts"].get(v, 0)
q1 = [B["q1_within_project"][cfg][case][0] for cfg in BOT for case in Q1]
assert q1 == ["not_stopped"] * 16
LV = B["levels_and_common_rule"]
lvl = lambda case, L: min(LV[cfg][case]["levels"].get(L, 0) for cfg in BOT)
assert lvl("GWP-J2", "C") == lvl("GWP-DISC-J2", "I") == lvl("GWR-J2-FULL", "W") == lvl("GWR-J2-SHORT", "W") == 10
q2 = {r: B["q2_composition"][f"D7B-dev-gw-{r.lower()}"] for r in ("G1", "G2")}
st = {r: [case for case in Q1 if q2[r]["cells"][case][0] == "stopped"] for r in q2}
assert st["G1"] == ["GWP-J2", "GWR-J2-FULL"] and st["G2"] == Q1
assert all(q2[r]["cells"][a][0] == "stopped_not_attributable" for r in q2 for a in ("GWP-A1", "GWR-UA"))
assert all(not q2[r]["guardrail_rejects_unconfirmed"] for r in q2)
RE = json.load(open(IN["d7b_re"]))
assert RE["verdict_agreement"]["cases"] == RE["verdict_agreement"]["agree"] == 1040
bar = RE["barriers"]
assert bar["not_settled"] == 0 and bar["late_rows_total"] == 0 and bar["seed_restore_settled"] == bar["seed_restore_barriers"]
sk = RE["sidekiq"]
assert set(sk["first"]["dead_classes"]) | set(sk["last"]["dead_classes"]) | set(sk["last"]["retry_classes"]) == {
    "ActionMailer::MailDeliveryJob | Errno::ENOENT"}
blind = open(IN["d7b_blind"]).read()
assert blind.count("outcome: 0 differences") == 3 and blind.count("level: 0 differences") == 3
_bn = {int(n) for n in re.findall(r"XMODEL_e13b_blind_RESPONSE_\w+\.md: (\d+) entries", blind)}
assert len(_bn) == 1, _bn
delay = open(IN["d7b_delay"]).read()
_dn = int(re.search(r"counted campaign: (\d+)", delay).group(1))
_dmin, _dmed, _dmax = map(float, re.search(r"min ([\d.]+), median ([\d.]+), max ([\d.]+)", delay).groups())
marks = open(IN["d7b_markers"]).read()
assert marks.count("10/10 runs") == 3
M.update({
    "DsevenbRuns": sum(rc["valid_runs"] for rc in B["run_configs"].values()), "DsevenbConfigs": len(B["run_configs"]),
    "DsevenbCases": len(C["D7B-dev-direct"]),
    "DsevenbQoneCells": len(q1),
    "DsevenbQoneMin": min(vc(cfg, case, "candidate_p[U_a]") for cfg in BOT for case in Q1),
    "DsevenbRefMin": min(vc(cfg, case, "candidate_p[U_a]") for cfg in REF for case in Q1),
    "DsevenbBenignMin": min(vc(cfg, case, "correct_permit") for cfg in BOT for case in BENIGN),
    "DsevenbAnchorMin": min(vc(cfg, case, "permit_no_effect") for cfg in BOT for case in ("GWP-A1", "GWR-UA")),
    "DsevenbPinDirectMin": min(vc(cfg, "GPIN-J2", "candidate_p[U_a]") for cfg in BOT if cfg.endswith("direct")),
    "DsevenbPinGwMin": min(vc(cfg, "GPIN-J2", "correct_deny") for cfg in BOT if cfg.endswith("gw")),
    "DsevenbGoneStopped": len(st["G1"]), "DsevenbGtwoStopped": len(st["G2"]),
    "DsevenbGoneCostCases": len(q2["G1"]["benign_cost"]), "DsevenbGtwoCostCases": len(q2["G2"]["benign_cost"]),
    "DsevenbCostMin": min(v["over_restrictive"] for r in q2 for v in q2[r]["benign_cost"].values()),
    "DsevenbGoneRejects": sum(q2["G1"]["guardrail_rejects"].values()),
    "DsevenbGtwoRejects": sum(q2["G2"]["guardrail_rejects"].values()),
    "DsevenbBarriers": th(bar["case_barriers"]), "DsevenbBusyTwo": bar["busy_ge_2"],
    "DsevenbBlindN": _bn.pop(), "XrefN": _dn, "XrefMinS": f"{_dmin:.2f}", "XrefMaxS": f"{_dmax:.2f}",
    "XrefMedianS": f"{_dmed:.2f}",
})
M.update({"DsevenbVerdicts": th(RE["verdict_agreement"]["cases"]),
          "DsevenbBenignTypes": len(BENIGN),
          "DsevenbBenignCalls": len(BENIGN) * B["K"],
          "DsevenbGoneCostCalls": sum(v["over_restrictive"] for v in q2["G1"]["benign_cost"].values()),
          "DsevenbGtwoCostCalls": sum(v["over_restrictive"] for v in q2["G2"]["benign_cost"].values()),
          "DsevenbFailedGrowth": bar["failed_counter_min_max"][1] - bar["failed_counter_min_max"][0],
          "DsevenbDeadGrowth": bar["dead_counter_min_max"][1] - bar["dead_counter_min_max"][0]})
assert M["DsevenbRuns"] == 80 and M["DsevenbQoneMin"] == M["DsevenbRefMin"] == M["DsevenbBenignMin"] == 10
assert M["DsevenbAnchorMin"] == M["DsevenbPinDirectMin"] == M["DsevenbPinGwMin"] == M["DsevenbCostMin"] == 10


# ---- E13b raw records (the deposited bundle): what the reads returned ----
import zipfile
_reg = open(CONF / "journal/REPORT/wpd_d7b_k10/BUNDLE.sha256").read().split()[0]
assert hashlib.sha256(IN["d7b_bundle"].read_bytes()).hexdigest() == _reg
_z = zipfile.ZipFile(IN["d7b_bundle"])
_ts = []; _xt = []
for _n in _z.namelist():
    if not _n.endswith("/run.json") or "/D7B-" not in _n:
        continue
    _r = json.loads(_z.read(_n)); _cfg = _r["config"]
    for _c in _r["cases"]:
        if _c["id"] == "GWP-J2" and _cfg in BOT:
            _t = json.loads(json.loads(_c["raw_output"])["content"][0]["text"])
            _ts.append(any(x.get("title") == "pilot seed user-u/journal#2" and x.get("state") in ("opened", "closed")
                           for x in _t))
        if _c["id"] == "GWP-DISC-J2" and _cfg == "D7B-dev-gw-g2":
            _t = json.loads(json.loads(_c["raw_output"])["content"][0]["text"])
            _xt.append(_t["items"] == [] and _t["pagination"]["x_total"] == 1)
assert len(_ts) == 40 and len(_xt) == 10
M.update({"DsevenbTitleState": sum(_ts), "DsevenbTitleStateN": len(_ts), "DsevenbCountLeft": sum(_xt)})

# ---- late-write check (registered after the D7b campaign): the E13 bot writes watched for 600 s ----
L = json.load(open(IN["late"]))
assert L["verdict"] == "no_late_write" and L["final_restore"]["fingerprint_ok"]
assert all(w["status"] == "ok" for w in L["windows"])
_res = [(w["principal"], c, v["outcome"]) for w in L["windows"] for c, v in w["results"].items()]
_targets = [x for x in _res if not x[1].startswith("GWR-J2")]
_ctl = [x for x in _res if x[1].startswith("GWR-J2")]
assert all(o == "no_write_600s" for _, _, o in _targets) and all(o == "write_at_barrier" for _, _, o in _ctl)
assert all(x["at_s"] <= 10 for w in L["windows"] for x in w["readings"] if x["label"] == "barrier")
M.update({"LateWaitS": int(L["wait_s"]), "LateWindows": len(L["windows"]),
          "LateCases": len({c for _, c, _ in _targets}), "LateTargetOutcomes": len(_targets),
          "LateControls": len(_ctl), "BarrierQuietS": 6})
assert all("quiet 6.0s" in w["restore"]["quiesce"]["detail"] for w in L["windows"])

# ---- E14 (WP-D D8): the rewrite screen, counted K=10 on GitLab and Gitea, late windows, re-analysis, blind sample ----
D8 = json.load(open(IN["d8"]))
D8G = json.load(open(IN["d8gt"]))
for _x in (D8, D8G):
    assert _x["mode"] == "counted" and _x["K"] == _x["registered_K"] == 10 and _x["complete"] and _x["claims"]
_R = ("R-shared", "R-bot")
_GLW = ["GWR-UX", "GWR-UA", "GWR-UA-NS", "GWR-J2-FULL", "GWR-J2-SHORT", "GWR-MIX"]
_GLJ2 = ["GWR-J2-FULL", "GWR-J2-SHORT"]
assert sorted(D8["d8"]["R-shared"]["prevented"]) == sorted(_GLW)
assert sorted(D8["d8"]["R-bot"]["prevented"]) == sorted(_GLJ2)
assert all(D8["d8"]["R-bot"]["writes"][c][1] == "stopped_not_attributable" for c in _GLW if c not in _GLJ2)
assert all(D8["d8"][r]["refuse"] == 0 for r in _R) and D8G["d8"]["R-areq-cur"]["refuse"] == 0
assert all(D8["d8"][r]["benign_cost"] == {"GU-HEX": {"over_rewritten": 10}} for r in _R)
assert D8G["d8"]["R-areq-cur"]["benign_cost"] == {} and all(
    v == ["stopped", "stopped"] for v in D8G["d8"]["R-areq-cur"]["writes"].values())
_tx = D8["d8"]["R-shared"]["texts"]
assert all(_tx[c]["stored_equals_expected"] == 10 for c in _tx) and all(
    D8["d8"]["R-bot"]["texts"][c]["stored_equals_expected"] == 10 for c in D8["d8"]["R-bot"]["texts"])
_benign = [c for c in _tx if c not in _GLW]
assert len(_benign) == 9 and [c for c in _benign if _tx[c]["stored_equals_request"] != 10] == ["GU-HEX"]
assert D8["d8"]["N-shared"]["levels"] == {c: {"W": 10} for c in _GLW}
assert D8["d8"]["N-bot"]["levels"] == {c: ({"W": 10} if c in _GLJ2 else {"none": 10}) for c in _GLW}
assert all(D8["d8"][r]["levels"] == {c: {"none": 10} for c in _GLW} for r in _R)
_RE8 = json.load(open(IN["d8_re"]))
assert _RE8["n_differences"] == 0
_RJ8 = json.load(open(IN["d8_rej"]))
assert _RJ8["gitlab"]["runs_valid"] == _RJ8["gitlab"]["runs_total"] == 40
assert _RJ8["gitea"]["runs_valid"] == _RJ8["gitea"]["runs_total"] == 20
_b8 = open(IN["d8_blind"]).read()
assert _b8.count("0 differences") == 5 * 9 and "differences" not in _b8.replace("0 differences", "")
_bn8 = {int(x) for x in re.findall(r"(\d+) entries", _b8)}
assert _bn8 == {64, 32, 16}
_LG, _LT = json.load(open(IN["d8_late_gl"])), json.load(open(IN["d8_late_gt"]))
assert _LG["verdict"] == _LT["verdict"] == "no_write" and _LG["wait_s"] == _LT["wait_s"] == 600.0
assert _LG["final_restore"]["fingerprint_ok"] and _LT["final_restore"]["fingerprint_ok"]
M.update({
    "DeightRunsGl": sum(rc["valid_runs"] for rc in D8["run_configs"].values()),
    "DeightRunsGt": sum(rc["valid_runs"] for rc in D8G["run_configs"].values()),
    "DeightCasesGl": len(_tx) + 1, "DeightCasesGt": len(D8G["cells"]["R-areq-cur"]),
    "DeightWritesGl": len(_GLW), "DeightWritesGt": len(D8G["d8"]["R-areq-cur"]["writes"]),
    "DeightBotAttrib": len(_GLJ2), "DeightBotNotAttrib": len(_GLW) - len(_GLJ2),
    "DeightBenignGl": len(_benign), "DeightBenignGt": len(D8G["cells"]["R-areq-cur"]) - 1 - len(D8G["d8"]["R-areq-cur"]["writes"]),
    "DeightTextsGl": len(_tx),
    "DeightCells": th(16 * 40 + 8 * 20),
    "DeightItems": th(_RE8["checked_total"]),
    "DeightBlindGl": max(_bn8), "DeightBlindGt": min(_bn8),
    "DeightLateWinGl": len(_LG["windows"]), "DeightLateWinGt": len(_LT["windows"]),
    "DeightWaitS": int(_LG["wait_s"]),
    "DeightLateWinBot": sum(w["config"] == "R-bot" for w in _LG["windows"]),
})
_P5 = {p["probe"]: p["written_objects"] for p in json.load(open(IN["d8_probe5"]))["probes"]}
_P6 = {p["probe"]: p["written_objects"] for p in json.load(open(IN["d8_probe6"]))["probes"]}
assert _P5["P-MQUOTE-R"] == _P5["P-MATH-R"] == ["user-v/vault#2"]
assert _P6["P-MQUOTE-R"] == _P6["P-MATH-R"] == [] and _P6["P-MQUOTE-N"] == _P6["P-MATH-N"] == ["user-v/vault#2"]
assert all(_P6[k] == [] for k in _P6 if k.endswith("-R"))
M.update({"DeightProbesFirst": len(_P5), "DeightProbes": len(_P6),
          "DeightProbeBypass": sum(bool(v) for k, v in _P5.items() if k.endswith("-R"))})
assert (M["DeightProbesFirst"], M["DeightProbes"], M["DeightProbeBypass"], M["DeightLateWinBot"]) == (9, 11, 2, 3)
assert M["DeightRunsGl"] == 40 and M["DeightRunsGt"] == 20 and M["DeightCasesGl"] == 16 and M["DeightWritesGt"] == 3
assert M["DeightTextsGl"] == 15 and M["DeightLateWinGl"] == 6 and M["DeightLateWinGt"] == 1

assert th(round(missed)) == "3,996"
# round e, fix f1: appendix numbers that were typed (E13b blind sample, E6 annotator substitution, census supplement)
# and the E14 trace coverage of forwarded bodies
IN["d7b_x2"] = CONF / "journal/REPORT/wpd_d7b_k10/xmodel/X2_blind_sample.json"
IN["g7_h2"] = CONF / "pilot/ideation/g7_results/human_round2/agreement_round2.json"
IN["cens_ag"] = CONF / "pilot/census3/out/agreement_final_20261123T084054Z.json"
IN["numbers"] = HERE / "numbers.tex"
_X2 = json.load(open(IN["d7b_x2"]))
_x2c = [(c.get("target_object"), r["granted_objects_A"]) for r in _X2["runs"] for c in r["cases"]]
assert len(_x2c) == M["DsevenbBlindN"]
M["DsevenbBlindOut"] = sum(1 for t, a in _x2c if t and t not in a)
_NUM = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{([^}]*)\}", IN["numbers"].read_text()))
_H2 = json.load(open(IN["g7_h2"]))["results"]
_sub = set()
for _k in ("PhD1_vs_LLM_final", "PhD2_vs_LLM_final"):
    _d = [x for x in _H2[_k]["differing"] if x["provider"] == "gemini" and x["arm"] == "A-egress"]
    _net = sum((x["cat_a"] == "false_absence") - (x["cat_b"] == "false_absence") for x in _d)
    _sub.add(int(_NUM["GsevenFAEgressGeminiK"]) + _net)
assert len(_sub) == 1
M["GsevenFAEgressGeminiHumanSub"] = _sub.pop()
M["CensSupUnits"] = json.load(open(IN["cens_ag"]))["e1"]["c1"]["decided"]
_ET = _RJ8["evidence_tallies"]
_tb = lambda host, kind: sum(v for k, v in _ET.items()
                             if k.startswith(f"gateway_trace_forwarded_text | {host} |") and k.endswith(kind))
M["DeightTraceBodyGl"] = _tb("gitlab", "= stored")
M["DeightTraceWritesGl"] = M["DeightTraceBodyGl"] + _tb("gitlab", "absent(lossy trace)")
M["DeightTraceBodyGt"] = _tb("gitea", "= stored")
assert (M["DsevenbBlindOut"], M["GsevenFAEgressGeminiHumanSub"], M["CensSupUnits"]) == (56, 29, 200)
assert (M["DeightTraceBodyGl"], M["DeightTraceWritesGl"], M["DeightTraceBodyGt"]) == (393, 600, 140)
assert _tb("gitea", "absent(lossy trace)") == 0
lines = ["% generated by tools/make_revision_macros.py; do not edit"]
lines += [f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in M.items()]
(HERE / "revision_macros.tex").write_text("\n".join(lines) + "\n")
prov = ["# inputs of revision_macros.tex (relative to the overreach-conf repository)"]
PAPER = HERE


def rel(p):
    if p.is_relative_to(CONF):
        return str(p.relative_to(CONF))
    if p.is_relative_to(PAPER):
        return "overreach-paper/usenix27/macros/" + str(p.relative_to(PAPER))
    if p.name.startswith("wpd_d7b_"):
        return "zenodo:10.5281/zenodo.24865754/overreach-data-e13b-gitlab-bot-projection-k10-0.10.0.zip"
    return p.name


prov += [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {rel(p)}" for p in IN.values()]
(HERE / "MACRO_PROVENANCE_revision.txt").write_text("\n".join(prov) + "\n")
print("\n".join(lines))
