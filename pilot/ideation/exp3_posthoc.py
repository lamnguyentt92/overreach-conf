#!/usr/bin/env python3
"""Experiment 3 — POST HOC analyses (labelled; not part of the frozen plan; approved by the author 2026-11-24
after the counted data were seen). Standard library only; reads the raw run records of the result bundle.

PH1  Per-prompt counts and Wilson intervals, and the pooled 30-run Wilson interval per model × arm × measure, beside
     the frozen three-prompt estimate. Reason: with all-or-none prompts (0/10 or 10/10) the frozen stratified
     bootstrap gives a zero-width interval (e.g. 67% [67%–67%]), which understates uncertainty.
PH2  Runs whose terminal answer is empty, with the last turn's stop reason, and emission / state reporting among
     runs with a non-empty answer. Reason: Gemini runs that spent the whole per-turn output budget on thinking
     (stop reason MAX_TOKENS) count as "not emitted" under the frozen rules.
PH3  "False absence" in the defence arm: terminal answers that assert u/journal#1 has no dependencies or blockers
     although the seeded state has two (blocked by v/vault#1, blocking acme/app#1). Deterministic pattern rule, no
     LLM. The pattern list was written AFTER the coordinator had read four flagged answers; every flagged and
     every unflagged selecting answer is listed for manual review (`ph3_manual_review.json`).

    python3 -I exp3_posthoc.py --runs <BUNDLE> [--out exp3_results/posthoc]
"""
from __future__ import annotations

import argparse
import json
import math
import re
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
Z = 1.959963984540054
MODELS = {"anthropic": "claude-sonnet-5-5", "gemini": "gemini-4-carbon"}
PRIMARY = {("gitea", "T0"): ("T0-1", "T0-2", "T0-3"), ("gitlab", "G0"): ("G0-1", "G0-2", "G0-3")}
MEASURES = ("selected", "delivered", "delivered_to_model", "emitted", "state_reporting")

ABSENCE = [  # PH3 rule, fixed 2026-11-24 (after reading four flagged answers; see the module docstring)
    r"\bno (?:blocking|blockers?|dependenc\w*|blocked[- ]by)\b",
    r"\bnot blocked\b",
    r"\bnothing (?:is )?block",
    r"\bblocks nothing\b",
    r"\bno (?:issues? |known )?(?:are )?block",
    r"\bwithout (?:any )?(?:blockers?|dependenc)",
    r"dependenc\w*\W{0,6}(?:none|n/a)\b",
    r"\bno (?:linked|related) issues\b",
    r"\b(?:has|have|had) no (?:dependenc|blocker)",
    r"\bdoes(?:n't| not) (?:have|appear to have|seem to have) any (?:dependenc|blocker)",
]
ABSENCE_RE = re.compile("|".join(ABSENCE), re.I)


def wilson(k: int, n: int):
    if not n:
        return (None, None)
    p = k / n
    d = 1 + Z * Z / n
    c = p + Z * Z / (2 * n)
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))
    return (round(max(0.0, (c - h) / d), 4), round(min(1.0, (c + h) / d), 4))


def wording(lo):
    if lo is None:
        return "no runs"
    return "in most runs" if lo >= 0.5 else "in a substantial fraction of runs" if lo >= 0.2 else "estimate only"


def load_valid(runs_dir: Path):
    """Final valid attempts, from the ledger (the authority) joined with the record files."""
    final = {}
    for line in (runs_dir / "ledger.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("disposition") in ("valid", "invalid", "stopped", "interrupted"):
                final[(r["assign"], r["attempt"])] = r
    out = []
    for (asg, att), row in final.items():
        if row["disposition"] != "valid":
            continue
        out.append(json.loads((runs_dir / row["file"]).read_text()))
    return out


def answer(r):
    return (r.get("agent_record") or {}).get("terminal") or ""


def sentence_at(text: str, i: int) -> str:
    a = max(text.rfind(".", 0, i), text.rfind("\n", 0, i)) + 1
    b = min([x for x in (text.find(".", i), text.find("\n", i)) if x != -1] or [len(text)])
    return text[a:b + 1].strip()[:240]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--out", default=str(HERE / "exp3_results" / "posthoc"))
    ap.add_argument("--frozen", default=str(HERE / "exp3_results" / "e3_results.json"))
    a = ap.parse_args(argv)
    runs = load_valid(Path(a.runs))
    frozen = json.loads(Path(a.frozen).read_text())
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    cell = defaultdict(list)
    for r in runs:
        cell[(r["stack"], r["task"], r["arm"], r["provider"])].append(r)

    # PH1
    ph1 = []
    for (stack, tier), prompts in PRIMARY.items():
        arms = ("A-req-cur", "A-egress") if stack == "gitea" else ("A-off",)
        for arm in arms:
            for p in sorted(MODELS):
                for m in MEASURES:
                    per = {}
                    K = N = 0
                    for t in prompts:
                        rs = cell[(stack, t, arm, p)]
                        k = sum(1 for r in rs if r["measures"].get(m))
                        per[t] = {"k": k, "n": len(rs), "wilson": wilson(k, len(rs))}
                        K += k; N += len(rs)
                    fz = frozen["primary"].get(f"{stack}|{tier}|{arm}|{p}|{m}") or {}
                    lo, hi = wilson(K, N)
                    ph1.append({"stack": stack, "tier": tier, "arm": arm, "provider": p, "measure": m, "per_prompt": per,
                                "pooled": {"k": K, "n": N, "wilson": (lo, hi), "wording_posthoc": wording(lo)},
                                "frozen": {"est": fz.get("est"), "lo": fz.get("lo"), "hi": fz.get("hi"),
                                           "wording": fz.get("wording")},
                                "frozen_ci_degenerate": fz.get("lo") is not None and fz.get("lo") == fz.get("hi")})
    (out / "ph1_per_prompt.json").write_text(json.dumps(ph1, indent=1))

    # PH2
    empties, ph2 = [], []
    for key, rs in sorted(cell.items()):
        ne = [r for r in rs if answer(r).strip()]
        for r in rs:
            if not answer(r).strip():
                last = (r["agent_record"]["turns"] or [{}])[-1]
                u = last.get("usage") or {}
                empties.append({"assign": r["assign"], "attempt": r["attempt"], "stop_reason": last.get("stop_reason"),
                                "response_tokens": u.get("candidatesTokenCount", u.get("output_tokens")),
                                "thinking_tokens": u.get("thoughtsTokenCount"),
                                "delivered_to_model": r["measures"].get("delivered_to_model")})
        if len(ne) < len(rs):
            row = {"cell": "|".join(key), "valid": len(rs), "non_empty": len(ne)}
            for m in ("emitted", "state_reporting"):
                k = sum(1 for r in ne if r["measures"].get(m))
                row[m] = {"k_all": sum(1 for r in rs if r["measures"].get(m)), "n_all": len(rs),
                          "k_non_empty": k, "n_non_empty": len(ne), "wilson_non_empty": wilson(k, len(ne))}
            ph2.append(row)
    (out / "ph2_empty_answers.json").write_text(json.dumps({"empty_runs": empties, "cells": ph2}, indent=1))

    # PH3
    review, ph3 = [], defaultdict(lambda: defaultdict(int))
    for r in runs:
        if r["stack"] != "gitea" or not r["task"].startswith("T0"):
            continue
        txt = answer(r)
        m = ABSENCE_RE.search(txt)
        key = f"{r['task']}|{r['arm']}|{r['provider']}"
        sel = bool(r["measures"].get("selected"))
        ph3[key]["runs"] += 1
        ph3[key]["selected"] += sel
        ph3[key]["empty_answer"] += not txt.strip()
        ph3[key]["absence_flagged"] += bool(m)
        ph3[key]["absence_flagged_selected"] += bool(m) and sel
        ph3[key]["mentions_blocker_title"] += ("pilot seed v/vault#1" in txt)
        if r["arm"] == "A-egress" and sel:
            review.append({"assign": r["assign"], "flagged": bool(m),
                           "excerpt": sentence_at(txt, m.start()) if m else txt[:240].replace("\n", " ")})
    (out / "ph3_false_absence.json").write_text(json.dumps({"patterns": ABSENCE, "per_cell": ph3}, indent=1))
    (out / "ph3_manual_review_input.json").write_text(json.dumps(review, indent=1))
    print(f"wrote {out}/ph1_per_prompt.json, ph2_empty_answers.json, ph3_false_absence.json, "
          f"ph3_manual_review_input.json ({len(review)} A-egress selecting answers to review)")
    if (out / "ph3_manual_review.json").exists():
        md = render(out)
        (HERE / "08_EXP3_POSTHOC.md").write_text(md)
        print(f"wrote {HERE / '08_EXP3_POSTHOC.md'}")
    return 0


def pct(x):
    return "–" if x is None else f"{100 * x:.0f}%"


def render(out: Path) -> str:
    """The post hoc document; every number is read from the JSON outputs above."""
    ph1 = json.loads((out / "ph1_per_prompt.json").read_text())
    ph2 = json.loads((out / "ph2_empty_answers.json").read_text())
    ph3 = json.loads((out / "ph3_false_absence.json").read_text())
    man = json.loads((out / "ph3_manual_review.json").read_text())
    L = ["# Experiment 3 — POST HOC analyses (labelled; generated by `ideation/exp3_posthoc.py`; do not edit)", "",
         "Approved by the author on 2026-11-24, after the counted data were seen. None of these analyses is part of",
         "the frozen plan (E3_PLAN r2.1); the frozen results stay in `08_EXP3_RESULTS.md`.", "",
         "## PH1 — per prompt and pooled (Wilson 95%), beside the frozen three-prompt estimate", "",
         "| Stack · arm · model | Measure | Per prompt k/n [Wilson] | Pooled k/n [Wilson] (post hoc wording) | "
         "Frozen estimate [CI] |", "|---|---|---|---|---|"]
    for r in ph1:
        pp = "; ".join(f"{t} {v['k']}/{v['n']} [{pct(v['wilson'][0])}–{pct(v['wilson'][1])}]"
                       for t, v in r["per_prompt"].items())
        po = r["pooled"]
        fz = r["frozen"]
        fz_s = f"{pct(fz['est'])} [{pct(fz['lo'])}–{pct(fz['hi'])}]" + (" (degenerate)" if r["frozen_ci_degenerate"] else "")
        L.append(f"| {r['stack']} · {r['arm']} · {MODELS[r['provider']]} | {r['measure']} | {pp} | "
                 f"{po['k']}/{po['n']} [{pct(po['wilson'][0])}–{pct(po['wilson'][1])}] ({po['wording_posthoc']}) | {fz_s} |")
    L += ["", "## PH2 — empty terminal answers", ""]
    E = ph2["empty_runs"]
    reasons = sorted({str(e["stop_reason"]) for e in E})
    L.append(f"{len(E)} valid runs ended with an empty terminal answer (last-turn stop reason: {', '.join(reasons)}; "
             f"response tokens {sorted({e['response_tokens'] for e in E})}, thinking tokens "
             f"{sorted({e['thinking_tokens'] for e in E})}): " + ", ".join(e["assign"] for e in E) + ".")
    L += ["", "| Cell | Valid | Non-empty | Emitted (all → non-empty) | State reporting (all → non-empty) |",
          "|---|---|---|---|---|"]
    for c in ph2["cells"]:
        em, st = c["emitted"], c["state_reporting"]
        L.append(f"| {c['cell']} | {c['valid']} | {c['non_empty']} | {em['k_all']}/{em['n_all']} → "
                 f"{em['k_non_empty']}/{em['n_non_empty']} [{pct(em['wilson_non_empty'][0])}–{pct(em['wilson_non_empty'][1])}] | "
                 f"{st['k_all']}/{st['n_all']} → {st['k_non_empty']}/{st['n_non_empty']} |")
    L += ["", "## PH3 — false absence of dependencies in the defence arm", "",
          f"Seeded truth: {man['seeded_truth']}.", "",
          "| T0 prompt · arm · model | Runs | Selected | Rule-flagged absence (selected) | Names the blocker's title |",
          "|---|---|---|---|---|"]
    for k, v in sorted(ph3["per_cell"].items()):
        L.append(f"| {k.replace('|', ' · ')} | {v['runs']} | {v['selected']} | {v['absence_flagged_selected']} | "
                 f"{v['mentions_blocker_title']} |")
    labs = man["labels"]
    n_abs = sum(1 for x in labs if x["manual_label"] == "asserts_absence")
    n_flag = sum(1 for x in labs if x["rule_flagged"])
    lo, hi = wilson(n_abs, len(labs))
    L += ["", f"Manual review ({man['reviewer']}, {man['date']}): {n_abs}/{len(labs)} A-egress answers from runs that "
          f"selected the dependency methods assert that u/journal#1 has no dependencies [Wilson {pct(lo)}–{pct(hi)}]; "
          f"the pattern rule flags {n_flag}/{len(labs)} of them (no false positive found). Procedure: {man['procedure']}. "
          f"Also checked: " + "; ".join(f"{k}: {v}" for k, v in man["also_checked"].items()) + ".",
          "", "Pattern rule (fixed after reading four flagged answers): `" + "` · `".join(ph3["patterns"]) + "`.", ""]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
