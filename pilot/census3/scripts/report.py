#!/usr/bin/env python3
"""Census-3 results document and paper macros, generated from the frozen analysis output (not frozen itself).

    python3 -I scripts/report.py pre   --pre PRE.json --agreement AGR.json --out OUT.md --sheet SHEET.jsonl
    python3 -I scripts/report.py final --pre PRE.json --final FINAL.json --agreement AGR.json --out OUT.md --macros M.tex

Every number in the output comes from the JSON files written by the frozen `analyze.py` and by
`llm_agreement.py`, or from the coding files they read; nothing is typed by hand.

pre    After coder 2 finishes and before any discussion (CENSUS3_PLAN §6): kappa from PRE.json, the
       kappa < 0.6 branch check, and the disagreement sheet for adjudication (SHEET.jsonl, one row per unit
       where the coders differ). The adjudicator copies it to validation/adjudication.jsonl and fills, per
       row, `final` (the fields that change coder 1's row, e.g. {"axis1": "NONE"}; {} keeps coder 1's row)
       and `reason`.
final  After `apply_adjudication.py` has written coding/coding_adjudicated.jsonl (coder 1's coding.jsonl is
       never changed) and analyze.py was re-run on it (FINAL.json): the full results document, the plan §8
       wording, the §7 prediction checks, the supplementary LLM check, the deviations, and LaTeX macros.
       The reliability section always compares coder 2 with coder 1's own labels (coding.jsonl).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # census3/
REPO = ROOT.parent.parent                              # overreach/
PROJ = ("PROJ-REL", "PROJ-CONTAIN", "PROJ-EXPAND")
KAPPA_MIN = 0.6                                        # plan §6
PRED_E1 = (0.30, 0.70)                                 # plan §7
PRED_E3_TOP = {"issue_work", "docs_knowledge"}         # plan §7
FROZEN = ["pilot/census3/scripts/analyze.py", "pilot/census3/scripts/stats.py", "pilot/census3/scripts/sample.py",
          "pilot/census3/codebook/multiuser_screen.json", "pilot/census3/codebook/detector_rules.json",
          "pilot/census3/frame/FRAME_HASHES.sha256", "pilot/ideation/CENSUS3_PLAN.md"]

# Deviations and clarifications, each recorded in ideation/DECISIONS.md or in the coding rows; identifiers only.
DEVIATIONS = [
    "Re-registration v5.1 (before any unit was coded): the Stage-A screen read the registry name, whose reverse-DNS "
    "namespace flagged almost every unit as code hosting; the screen now reads the slug, title and description. "
    "The v5.0 draw is void and kept (`census3/draw_void_v5.0/`).",
    "Pre-coding clarification (DECISIONS 2026-11-21): for registry entries whose repository holds no tool code, the "
    "tool list may come from the README or the vendor's official tool reference (`tools_from: readme|docs`); the "
    "static extractor is a reading aid and coder 1 never saw the Tier-2 detector's flags.",
    "Coder-1 reading notes 1-6 (DECISIONS 2026-11-22; no estimand or rule changed). Under note 4, eight rows were "
    "re-coded within PROJ (orders 1, 27, 199, 294: REL to EXPAND; 140, 162, 273, 298: REL to CONTAIN); the binary "
    "PROJ/NONE label of every row is unchanged. Old rows are kept in `coding/coding.replaced.jsonl`.",
    "Orders 8 and 14 are coded uncodable: their tool lists exist only on vendor documentation pages that were not "
    "read (fetching them needed the author's approval). They count in the 'uncodable' exclusions.",
    "{recall_basis}",
    "Tier-2 detector (E4): the rules file was frozen before any gold label; the runner `scripts/detect.py`, which "
    "applies those rules unchanged, was written and run after coder-1 coding was complete.",
    "Supplementary LLM coders (added after the freeze, pre-registered before any model call, DECISIONS 2026-11-22): "
    "a one-unit GPT pilot at reasoning effort medium is kept apart and that unit was re-coded at effort high; "
    "Gemini ran a day later than GPT and Claude because of an API-key tier. LLM labels never change a gold label.",
]


def recall_basis_text() -> str:
    """The E5 coding basis, counted from coding/recall.jsonl (no typed count)."""
    import collections
    rows = load_jsonl(ROOT / "coding" / "recall.jsonl")
    c = collections.Counter(r.get("basis") for r in rows)
    parts = " or ".join(f"the {b.replace('description + README', 'description plus the README')} ({n} units)"
                        for b, n in sorted(c.items(), key=lambda x: -x[1]))
    return (f"Recall check (E5): the {len(rows)} unflagged units were coded for multi-user status from {parts}; "
            "the basis is recorded per row.")


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.open() if l.strip()] if p.exists() else []


def pct(x: float | None, nd: int = 1) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.{nd}f}%"


def num(x: float | None, nd: int = 3) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


def ci_text(c: dict) -> str:
    return f"{c['k']}/{c['n']} = {pct(c['p'])} (95% CI {pct(c['lo'])}–{pct(c['hi'])})"


def wording(c: dict) -> tuple[str, str]:
    """Plan §8 wording rule for E1. Returns (rule, phrase)."""
    lo, hi, p = c["lo"], c["hi"], c["p"]
    if lo > 0.50:
        return "lower bound > 0.50", "a majority of sampled multi-user MCP servers"
    if lo >= 0.20:
        return "lower bound ≥ 0.20", f"a substantial fraction ({pct(p, 0)}, 95% CI {pct(lo, 0)}–{pct(hi, 0)})"
    if hi < 0.20:
        return "upper bound < 0.20", ("uncommon in the long tail; the breadth claim is restricted to the categories "
                                      "whose E3 lower bound ≥ 0.20, plus tranches 1-2 as the major-server evidence")
    return "otherwise", f"{pct(p, 0)} (95% CI {pct(lo, 0)}–{pct(hi, 0)}), no qualifier"


def eligible(r: dict | None) -> bool:
    return bool(r) and r.get("multi_user") == "MULTI" and r.get("codable") is True


def decided(r: dict | None) -> bool:
    return eligible(r) and r.get("axis1") in PROJ + ("NONE",)


def status(r: dict | None) -> str:
    if not r:
        return "missing"
    if r.get("multi_user") != "MULTI":
        return f"multi_user={r.get('multi_user')}"
    if r.get("codable") is not True:
        return "uncodable"
    return r.get("axis1") or "missing"


def disagreements(c1: dict, c2: list[dict]) -> list[dict]:
    """Every validation unit where the coders differ on eligibility, Axis 1 or CRED (CRED only when both decided)."""
    rows = []
    for v in sorted(c2, key=lambda r: int(r["order"])):
        a = c1.get(v["unit"])
        sa, sb = status(a), status(v)
        cred_diff = decided(a) and decided(v) and a.get("cred") != v.get("cred")
        if sa != sb or cred_diff:
            rows.append({"order": v["order"], "unit": v["unit"], "c1": sa, "c2": sb,
                         "c1_cred": a.get("cred") if a else None, "c2_cred": v.get("cred"),
                         "binary_differs": decided(a) and decided(v) and (sa in PROJ) != (sb in PROJ),
                         "final": None, "reason": None})
    return rows


def git_head() -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO), "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def frozen_check() -> list[tuple[str, bool]]:
    lock = {}
    lp = REPO / "pilot" / "prereg" / "FREEZE.lock"
    for line in lp.read_text().splitlines() if lp.exists() else []:
        if line and not line.startswith("#"):
            h, path = line.split(None, 1)
            lock[path.strip()] = h
    out = []
    for f in FROZEN:
        p = REPO / f
        ok = p.exists() and f in lock and hashlib.sha256(p.read_bytes()).hexdigest() == lock[f]
        out.append((f, ok))
    return out


def reliability_section(pre: dict, c1: dict, c2: list[dict]) -> tuple[list[str], bool | None]:
    L = ["## 2. Reliability (coder 1 vs coder 2, before adjudication)", ""]
    rel = pre.get("reliability")
    n_sample = len(c2)
    both = sum(decided(c1.get(v["unit"])) and decided(v) for v in c2)
    L.append(f"Validation units coded by coder 2: {n_sample}. Pairs where both coders call the unit multi-user, "
             f"codable and decided (the κ population of the frozen `analyze.py`): {both}.")
    elig = sum(decided(c1.get(v["unit"])) == decided(v) for v in c2)
    L.append(f"Eligibility agreement (descriptive, not in the frozen plan): the coders agree on whether a unit is "
             f"decided for {elig} of {n_sample} units; the others are listed in the disagreement sheet.")
    L.append("")
    if not rel:
        L += ["**κ not computable: no unit is decided by both coders.** The plan's κ rule cannot be applied; "
              "the author and coder 1 review the sheet before anything else is reported.", ""]
        return L, None
    ok = rel["kappa_binary"] >= KAPPA_MIN
    L += ["| Statistic | Value |", "|---|---|",
          f"| Pairs (n) | {rel['n']} |",
          f"| κ binary (PROJ vs NONE) | {num(rel['kappa_binary'])} |",
          f"| κ 4-class | {num(rel['kappa_4class'])} |",
          f"| Raw binary agreement | {pct(rel['agreement'])} |",
          f"| PROJ bounds on the pairs [both, either] | [{pct(rel['bounds_validation'][0])}, {pct(rel['bounds_validation'][1])}] |",
          ""]
    if ok:
        L.append(f"κ binary ≥ {KAPPA_MIN}: the plan's single-coding design stands; disagreements are adjudicated and "
                 "recorded, and E1–E5 below use the adjudicated labels.")
    else:
        L.append(f"**κ binary < {KAPPA_MIN}: plan §6 requires coder 2 to code the whole sample and E1 to be reported "
                 "as the interval [both coders PROJ, either coder PROJ]. The estimates below are not final until "
                 "that is done.**")
    L.append("")
    return L, ok


def llm_section(agr: dict) -> list[str]:
    L = ["## 8. Supplementary LLM coders (exploratory robustness check; never changes a gold label)", "",
         f"Population: the {agr['population']} decided units of coder 1. A pair counts when both coders decide the unit.", "",
         "| Pair | Paired | κ binary | κ 4-class | Binary agreement | κ CRED |", "|---|---|---|---|---|---|"]
    for p in agr["pairs"]:
        L.append(f"| {p['a']} vs {p['b']} | {p['paired']} | {num(p['kappa_binary'])} | {num(p['kappa_4class'])} | "
                 f"{pct(p['agree_binary'])} | {num(p['kappa_cred'])} |")
    L += ["", "| Coder | PROJ / decided | E1 (95% CI) |", "|---|---|---|"]
    for n, v in agr["e1"].items():
        L.append(f"| {n} | {v['proj']}/{v['decided']} | {pct(v['p'])} ({pct(v['lo'])}–{pct(v['hi'])}) |")
    L += ["", "Direction of binary disagreements with coder 1:", ""]
    for p in agr["pairs"]:
        if p["a"] != "c1":
            continue
        up = sum(d["c1"] == "NONE" and d[p["b"]] != "NONE" for d in p["disagreements"])
        down = sum(d["c1"] != "NONE" and d[p["b"]] == "NONE" for d in p["disagreements"])
        L.append(f"- c1 vs {p['b']}: coder 1 NONE / other PROJ = {up}; coder 1 PROJ / other NONE = {down}")
    L.append("")
    return L


def estimands(final: dict, pre: dict, ok: bool | None = True) -> list[str]:
    e1 = final["E1"]
    rule, phrase = wording(e1)
    use = (f"Plan §8 rule applied: *{rule}* → the paper may say: **\"{phrase}\"**." if ok else
           "Plan §8 wording **not applied**: κ binary is below 0.6 or not computable, so E1 must first be "
           "re-estimated from full double coding (plan §6).")
    L = ["## 3. Draws and exclusions", "",
         f"Units drawn in the seeded order: {final['drawn']}. Excluded: not multi-user {final['excluded']['not_multi_user']}, "
         f"multi-user unknown {final['excluded']['multi_user_unknown']}, uncodable {final['excluded']['uncodable']}, "
         f"UNCLEAR {final['excluded']['unclear']}. Decided: {e1['n']}.", "",
         "## 4. E1 (primary) and its wording", "",
         f"E1 = {ci_text(e1)}.", "",
         f"Sensitivity: UNCLEAR as NONE {ci_text(final['E1_sensitivity']['unclear_as_none'])}; "
         f"UNCLEAR as PROJ {ci_text(final['E1_sensitivity']['unclear_as_proj'])}.", "",
         f"Axis-1 counts: {', '.join(f'{k} {v}' for k, v in sorted(final['axis1_counts'].items()))}.", "",
         use, ""]
    if pre.get("E1") and pre["E1"]["k"] != e1["k"]:
        L += [f"Before adjudication (coder 1 only): {ci_text(pre['E1'])}. Adjudication changed the PROJ count by "
              f"{e1['k'] - pre['E1']['k']:+d}.", ""]
    e2 = final["E2_proj_and_shared_capable"]
    L += ["## 5. E2 and E3", "", f"E2 (PROJ and CRED ∈ {{SHARED, BOTH}}) = {ci_text(e2)}. "
          f"Share of PROJ units that are shared-credential capable: {e2['k']}/{e1['k']} = {pct(e2['k'] / e1['k'] if e1['k'] else None)}.", "",
          "| Category | PROJ / decided | E3 | 95% CI | Lower bound ≥ 0.20 |", "|---|---|---|---|---|"]
    for cat, c in sorted(final["E3_by_category"].items(), key=lambda kv: -kv[1]["p"]):
        L.append(f"| {cat} | {c['k']}/{c['n']} | {pct(c['p'])} | {pct(c['lo'])}–{pct(c['hi'])} | {'yes' if c['lo'] >= 0.20 else 'no'} |")
    L.append("")
    return L


def predictions(final: dict) -> list[str]:
    e1 = final["E1"]["p"]
    cats = sorted(final["E3_by_category"].items(), key=lambda kv: -kv[1]["p"])
    top2 = {c for c, _ in cats[:2]}
    e2r = final["E2_proj_and_shared_capable"]["k"] / final["E1"]["k"] if final["E1"]["k"] else None
    return ["## 7. Predictions registered before coding (plan §7)", "",
            "| Prediction | Observed | Verdict |", "|---|---|---|",
            f"| E1 between {PRED_E1[0]:.2f} and {PRED_E1[1]:.2f} | {num(e1)} | {'met' if PRED_E1[0] <= e1 <= PRED_E1[1] else 'not met'} |",
            f"| E3 highest for issue/work and docs/knowledge | top two: {', '.join(sorted(top2))} | "
            f"{'met' if top2 == PRED_E3_TOP else 'not met'} |",
            f"| E2 a large share of E1 | E2/E1 = {pct(e2r)} | no threshold was registered; reported only |", ""]


def secondary(final: dict) -> list[str]:
    L = ["## 6. Secondary estimands", ""]
    e5 = final.get("E5_unflagged_multi_user")
    if e5:
        L += [f"E5 (screen recall): multi-user units among the unflagged recall-check units = {ci_text(e5)}; implied "
              f"multi-user units the screen missed ≈ {e5['estimated_missed_units']:,}. E1 is defined on the flagged "
              "population and is not corrected (plan §6).", ""]
    e4 = final.get("E4_detector")
    if e4:
        interp = (not math.isnan(e4["corrected"])) if isinstance(e4["corrected"], float) else True
        clipped = interp and e4["corrected"] == 0.0 and e4["p_obs"] < 1 - e4["specificity"]
        L += [f"E4 (Tier-2 detector, validated on {e4['validated_on']} gold units): sensitivity {num(e4['sensitivity'])}, "
              f"specificity {num(e4['specificity'])}, precision {num(e4['precision'])}; observed flag rate "
              f"{pct(e4['p_obs'])} over {e4['auto_population']} units.",
              (f"Rogan–Gladen corrected prevalence {pct(e4['corrected'])} (bootstrap 95% CI "
               f"{pct(e4['corrected_ci'][0])}–{pct(e4['corrected_ci'][1])})."
               + (" The point estimate is clipped at 0: the observed flag rate is below the detector's "
                  "false-positive rate (1 − specificity)." if clipped else "") if interp else
               "Sensitivity + specificity − 1 ≤ 0: the detector is no better than chance, so the corrected "
               "prevalence is not interpretable and is not reported (`stats.rogan_gladen` returns NaN)."), ""]
    return L


def render_pre(pre: dict, c1: dict, c2: list[dict], sheet: list[dict]) -> str:
    L = ["# Census-3 reliability before adjudication (generated)", "",
         f"Generated by `census3/scripts/report.py pre` at repository commit `{git_head()}`.", ""]
    rel, _ = reliability_section(pre, c1, c2)
    L += rel
    L += ["## Disagreement sheet", "", f"{len(sheet)} unit(s) differ; {sum(r['binary_differs'] for r in sheet)} on PROJ vs NONE.", "",
          "| Order | Coder 1 | Coder 2 | CRED c1 / c2 |", "|---|---|---|---|"]
    L += [f"| {r['order']} | {r['c1']} | {r['c2']} | {r['c1_cred']} / {r['c2_cred']} |" for r in sheet]
    return "\n".join(L) + "\n"


def render_final(pre: dict, final: dict, agr: dict, c1: dict, c2: list[dict], adj: list[dict]) -> str:
    L = ["# 08 — Census-3 results (experiment 1, registry-scale projection census)", "",
         "*Generated by `census3/scripts/report.py final`; do not edit numbers by hand.*", "",
         "## 1. Status and provenance", "",
         f"- Repository commit: `{git_head()}`. Plan: `ideation/CENSUS3_PLAN.md` (re-registration v5.1).",
         "- Evaluation type: desk research (static coding of public tool surfaces). Claim ceiling: prevalence of the "
         "structural precondition among sampled servers; no per-server exploitability claim (plan §2).",
         "- Frozen files against `prereg/FREEZE.lock`: " + ", ".join(f"`{Path(f).name}` {'OK' if ok else 'MISMATCH'}"
                                                                   for f, ok in frozen_check()), ""]
    rel, ok = reliability_section(pre, c1, c2)
    L += rel
    n_changed = sum(1 for a in adj if any(c1.get(a["unit"], {}).get(k) != v for k, v in (a.get("final") or {}).items()))
    L += [f"Adjudication: {len(adj)} disagreement(s) reviewed; coder 1's row changed for {n_changed} "
          "(`validation/adjudication.jsonl` → `out/coding_adjudicated_<timestamp>.jsonl`; coder 1's `coding.jsonl` is "
          "unchanged).", ""]
    L += estimands(final, pre, ok)
    L += secondary(final)
    L += predictions(final)
    L += llm_section(agr)
    L += ["## 9. Deviations and clarifications", ""] + [f"{i}. {d.format(recall_basis=recall_basis_text())}"
                                                       for i, d in enumerate(DEVIATIONS, 1)] + [""]
    claim = (f"- C7 (descriptive), with n, the frame (official MCP Registry snapshot 2026-11-21) and the exclusions: "
             f"\"{wording(final['E1'])[1]}\" expose at least one projection-resolving tool." if ok else
             "- C7: no prevalence wording until the whole sample is double-coded (κ binary < 0.6 or not computable).")
    L += ["## 10. What the paper may claim", "", claim,
          "- Not: that any coded server leaks, or prevalence outside the statically codable, screen-flagged population "
          "(remote-only servers are an uncovered stratum; E5 bounds what the screen missed).",
          ""]
    return "\n".join(L) + "\n"


def macros(final: dict, pre: dict) -> str:
    e1, e2, rel = final["E1"], final["E2_proj_and_shared_capable"], pre.get("reliability", {})
    m = {"CensusDrawn": final["drawn"], "CensusN": e1["n"], "CensusProj": e1["k"],
         "CensusEone": pct(e1["p"]), "CensusEoneLo": pct(e1["lo"]), "CensusEoneHi": pct(e1["hi"]),
         "CensusEtwo": pct(e2["p"]), "CensusEtwoLo": pct(e2["lo"]), "CensusEtwoHi": pct(e2["hi"]),
         "CensusKappaBin": num(rel.get("kappa_binary"), 2), "CensusKappaFour": num(rel.get("kappa_4class"), 2),
         "CensusKappaN": rel.get("n", "n/a")}
    e5 = final.get("E5_unflagged_multi_user")
    if e5:
        m["CensusEfive"] = pct(e5["p"]); m["CensusMissed"] = f"{e5['estimated_missed_units']:,}"
    lines = ["% Generated by census3/scripts/report.py final; do not edit."]
    if not rel or rel.get("kappa_binary", 0) < KAPPA_MIN:
        lines.append("% WARNING: kappa binary < 0.6 or not computable; E1 is not final (CENSUS3_PLAN section 6).")
    lines += [f"\\newcommand{{\\{k}}}{{{str(v).replace('%', chr(92) + '%')}}}" for k, v in m.items()]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["pre", "final"])
    ap.add_argument("--pre", required=True)
    ap.add_argument("--final")
    ap.add_argument("--agreement")
    ap.add_argument("--out", required=True)
    ap.add_argument("--sheet")
    ap.add_argument("--macros")
    ap.add_argument("--coding", default=str(ROOT / "coding" / "coding.jsonl"))
    ap.add_argument("--validation", default=str(ROOT / "validation" / "validation_coder2.jsonl"))
    ap.add_argument("--adjudication", default=str(ROOT / "validation" / "adjudication.jsonl"))
    a = ap.parse_args(argv)
    pre = json.loads(Path(a.pre).read_text())
    c1 = {r["unit"]: r for r in load_jsonl(Path(a.coding)) if r.get("coder", "c1") == "c1"}
    c2 = load_jsonl(Path(a.validation))
    if a.mode == "pre":
        sheet = disagreements(c1, c2)
        if a.sheet:
            Path(a.sheet).write_text("".join(json.dumps(r) + "\n" for r in sheet))
        Path(a.out).write_text(render_pre(pre, c1, c2, sheet))
        return 0
    if not (a.final and a.agreement and a.macros):
        ap.error("final needs --final, --agreement and --macros")
    final = json.loads(Path(a.final).read_text())
    agr = json.loads(Path(a.agreement).read_text())
    adj = load_jsonl(Path(a.adjudication))
    Path(a.out).write_text(render_final(pre, final, agr, c1, c2, adj))
    Path(a.macros).write_text(macros(final, pre))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
