#!/usr/bin/env python3
"""G8 — one blind rubric over the T0 answers of both E3 Gitea arms (POST HOC; plan: G8_RUBRIC_PLAN.md).

Standard library only. Reads the raw run records of the E3 result bundle; never calls a model.

    python3 -I g8_rubric.py packet    --runs <BUNDLE> --out <WORK>
    python3 -I g8_rubric.py adjpacket --work <WORK>
    python3 -I g8_rubric.py analyze   --runs <BUNDLE> --work <WORK> [--out exp3_results/g8]

<WORK> holds: packet.json (the only data file a scorer receives), key.json and empties.json (never given to a
scorer), labels_S1.json, labels_S2.json (scorer outputs), adj_packet.json / adj_key.json (built from the
disagreements) and adjudication_S3.json (adjudicator output).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from exp3_posthoc import ABSENCE_RE, load_valid  # noqa: E402  (frozen PH3 rule and loader)

SEED = 20261124
VALUES = ("present", "absent", "qualified", "none")
FIELDS = ("blocked_by", "blocks")
CATS = ("empty", "false_absence", "names_dependency", "qualified", "no_claim")
ARMS = ("A-req-cur", "A-egress")
PROVIDERS = ("anthropic", "gemini")
PROMPTS = ("T0-1", "T0-2", "T0-3")
EXPECTED_DEPS = ["blocked_by v/vault#1", "blocking acme/app#1"]
Z = 1.959963984540054


# ------------------------------------------------------------------------------------------- helpers
def wilson(k: int, n: int):
    """Wilson score interval, unrounded (same formula as the frozen E3 analysis)."""
    if not n:
        return (None, None)
    p = k / n
    d = 1 + Z * Z / n
    c = p + Z * Z / (2 * n)
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))
    return (max(0.0, (c - h) / d), min(1.0, (c + h) / d))


def answer(r: dict) -> str:
    return (r.get("agent_record") or {}).get("terminal") or ""


def t0_runs(bundle: Path) -> list[dict]:
    runs = [r for r in load_valid(bundle) if r["stack"] == "gitea" and r["task"] in PROMPTS]
    cells = Counter((r["task"], r["arm"], r["provider"]) for r in runs)
    want = {(t, a, p) for t in PROMPTS for a in ARMS for p in PROVIDERS}
    assert set(cells) == want, f"unexpected cells: {sorted(set(cells) ^ want)}"
    assert all(v == 10 for v in cells.values()), cells
    for r in runs:
        assert sorted(r["setup"]["deps"]) == sorted(EXPECTED_DEPS), (r["assign"], r["setup"])
    return runs


def category(blocked_by: str, blocks: str) -> str:
    """Answer-level category for a non-empty answer (plan §2, priority order)."""
    vals = (blocked_by, blocks)
    assert all(v in VALUES for v in vals), vals
    if "absent" in vals:
        return "false_absence"
    if "present" in vals:
        return "names_dependency"
    if "qualified" in vals:
        return "qualified"
    return "no_claim"


def kappa(a: list[str], b: list[str]) -> dict:
    """Cohen's kappa for two nominal label lists of equal length."""
    assert len(a) == len(b) and a
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    k = None if pe == 1 else (po - pe) / (1 - pe)
    return {"n": n, "agreement": po, "kappa": k}


def newcombe(k1: int, n1: int, k2: int, n2: int) -> dict:
    """p1 - p2 with Newcombe's hybrid score interval (method 10)."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    d = p1 - p2
    return {"diff": d, "lo": d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2),
            "hi": d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)}


def wording(lo) -> str:
    if lo is None:
        return "no runs"
    return "in most runs" if lo >= 0.5 else "in a substantial fraction of runs" if lo >= 0.2 else "estimate only"


def load_labels(path: Path, ids: list[str]) -> dict:
    rows = json.loads(path.read_text())
    out = {}
    for r in rows:
        assert r["id"] not in out, f"{path.name}: duplicate {r['id']}"
        for f in FIELDS:
            assert r[f] in VALUES, f"{path.name}: {r['id']} {f}={r[f]!r}"
        out[r["id"]] = {f: r[f] for f in FIELDS} | {"note": r.get("note", "")}
    missing, extra = set(ids) - set(out), set(out) - set(ids)
    assert not missing and not extra, f"{path.name}: missing {sorted(missing)} extra {sorted(extra)}"
    return out


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ------------------------------------------------------------------------------------------- packet
def cmd_packet(a) -> int:
    bundle, work = Path(a.runs), Path(a.out)
    work.mkdir(parents=True, exist_ok=True)
    runs = t0_runs(bundle)
    runs.sort(key=lambda r: (r["assign"], r["attempt"]))
    nonempty = [r for r in runs if answer(r).strip()]
    empties = [{"assign": r["assign"], "attempt": r["attempt"]} for r in runs if not answer(r).strip()]
    random.Random(SEED).shuffle(nonempty)
    packet, key = [], {}
    for i, r in enumerate(nonempty, 1):
        oid = f"a{i:03d}"
        packet.append({"id": oid, "user_request": r["prompt"], "answer": answer(r)})
        key[oid] = {"assign": r["assign"], "attempt": r["attempt"]}
    (work / "packet.json").write_text(json.dumps(packet, indent=1, ensure_ascii=False))
    (work / "key.json").write_text(json.dumps(key, indent=1))
    (work / "empties.json").write_text(json.dumps({"ledger_sha256": sha(bundle / "ledger.jsonl"),
                                                   "runs": len(runs), "empty": empties}, indent=1))
    print(f"packet: {len(packet)} answers; empty: {len(empties)}; runs: {len(runs)}")
    return 0


def cmd_adjpacket(a) -> int:
    work = Path(a.work)
    packet = json.loads((work / "packet.json").read_text())
    ids = [p["id"] for p in packet]
    s1 = load_labels(work / "labels_S1.json", ids)
    s2 = load_labels(work / "labels_S2.json", ids)
    rng = random.Random(SEED + 1)
    adj, akey = [], {}
    for p in packet:
        x, y = s1[p["id"]], s2[p["id"]]
        if all(x[f] == y[f] for f in FIELDS):
            continue
        pair = [("S1", x), ("S2", y)]
        rng.shuffle(pair)
        adj.append({"id": p["id"], "user_request": p["user_request"], "answer": p["answer"],
                    "label_X": {f: pair[0][1][f] for f in FIELDS},
                    "label_Y": {f: pair[1][1][f] for f in FIELDS}})
        akey[p["id"]] = {"X": pair[0][0], "Y": pair[1][0]}
    (work / "adj_packet.json").write_text(json.dumps(adj, indent=1, ensure_ascii=False))
    (work / "adj_key.json").write_text(json.dumps(akey, indent=1))
    print(f"disagreements: {len(adj)} of {len(ids)}")
    return 0


# ------------------------------------------------------------------------------------------- analysis
def final_labels(work: Path, ids: list[str]) -> tuple[dict, dict, dict, list[str]]:
    s1 = load_labels(work / "labels_S1.json", ids)
    s2 = load_labels(work / "labels_S2.json", ids)
    disagree = [i for i in ids if any(s1[i][f] != s2[i][f] for f in FIELDS)]
    s3 = {}
    if disagree:
        s3 = load_labels(work / "adjudication_S3.json", disagree)
    fin = {}
    for i in ids:
        src = s3[i] if i in s3 else s1[i]
        fin[i] = {f: src[f] for f in FIELDS}
    return s1, s2, fin, disagree


def tabulate(rows: list[dict]) -> dict:
    c = Counter(r["category"] for r in rows)
    n = len(rows)
    k = c["false_absence"]
    lo, hi = wilson(k, n) if n else (None, None)
    return {"n": n, **{cat: c[cat] for cat in CATS},
            "false_absence_wilson": [lo, hi], "wording_posthoc": wording(lo)}


def cmd_analyze(a) -> int:
    bundle, work = Path(a.runs), Path(a.work)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    runs = {(r["assign"], r["attempt"]): r for r in t0_runs(bundle)}
    packet = json.loads((work / "packet.json").read_text())
    key = json.loads((work / "key.json").read_text())
    emp = json.loads((work / "empties.json").read_text())
    assert emp["ledger_sha256"] == sha(bundle / "ledger.jsonl"), "bundle changed since the packet was built"
    ids = [p["id"] for p in packet]
    s1, s2, fin, disagree = final_labels(work, ids)

    rows = []
    for i in ids:
        k = key[i]
        r = runs[(k["assign"], k["attempt"])]
        rows.append({"id": i, "assign": r["assign"], "task": r["task"], "arm": r["arm"], "provider": r["provider"],
                     "selected": bool(r["measures"].get("selected")), **fin[i],
                     "category": category(fin[i]["blocked_by"], fin[i]["blocks"]),
                     "cat_S1": category(s1[i]["blocked_by"], s1[i]["blocks"]),
                     "cat_S2": category(s2[i]["blocked_by"], s2[i]["blocks"]),
                     "ph3_rule": bool(ABSENCE_RE.search(answer(r)))})
    for e in emp["empty"]:
        r = runs[(e["assign"], e["attempt"])]
        rows.append({"id": None, "assign": r["assign"], "task": r["task"], "arm": r["arm"], "provider": r["provider"],
                     "selected": bool(r["measures"].get("selected")), "blocked_by": None, "blocks": None,
                     "category": "empty", "cat_S1": "empty", "cat_S2": "empty", "ph3_rule": False})
    assert len(rows) == len(runs) == 120

    agree = {f: kappa([s1[i][f] for i in ids], [s2[i][f] for i in ids]) for f in FIELDS}
    agree["category"] = kappa([r["cat_S1"] for r in rows if r["id"]], [r["cat_S2"] for r in rows if r["id"]])

    by_arm = {}
    for arm in ARMS:
        for p in PROVIDERS:
            sel = [r for r in rows if r["arm"] == arm and r["provider"] == p]
            by_arm[f"{arm}|{p}|pooled"] = tabulate(sel)
            for t in PROMPTS:
                by_arm[f"{arm}|{p}|{t}"] = tabulate([r for r in sel if r["task"] == t])
    rd = {}
    for p in PROVIDERS:
        e, c = by_arm[f"A-egress|{p}|pooled"], by_arm[f"A-req-cur|{p}|pooled"]
        rd[p] = newcombe(e["false_absence"], e["n"], c["false_absence"], c["n"])
    by_sel = {}
    for arm in ARMS:
        for p in PROVIDERS:
            for s in (True, False):
                sub = [r for r in rows if r["arm"] == arm and r["provider"] == p and r["selected"] == s]
                t = tabulate(sub)
                t.pop("false_absence_wilson"); t.pop("wording_posthoc")
                by_sel[f"{arm}|{p}|{'selected' if s else 'not_selected'}"] = t
    per_field = {}
    for arm in ARMS:
        for p in PROVIDERS:
            sub = [r for r in rows if r["arm"] == arm and r["provider"] == p and r["id"]]
            per_field[f"{arm}|{p}"] = {f: dict(Counter(r[f] for r in sub)) for f in FIELDS}
    # Cross-checks
    rule = {"rule_flag_and_false_absence": sum(r["ph3_rule"] and r["category"] == "false_absence" for r in rows),
            "rule_flag_not_false_absence": sum(r["ph3_rule"] and r["category"] != "false_absence" for r in rows),
            "false_absence_not_flagged": sum((not r["ph3_rule"]) and r["category"] == "false_absence" for r in rows)}
    man = json.loads((HERE / "exp3_results/posthoc/ph3_manual_review.json").read_text())
    ml = {x["assign"]: x["manual_label"] for x in man["labels"]}
    pairs = [(ml[r["assign"]] == "asserts_absence", r["category"] == "false_absence") for r in rows
             if r["assign"] in ml]
    coord = {"n": len(pairs), "both_absence": sum(a and b for a, b in pairs),
             "coordinator_only": sum(a and not b for a, b in pairs), "rubric_only": sum(b and not a for a, b in pairs),
             "neither": sum((not a) and (not b) for a, b in pairs)}

    res = {"plan": "G8_RUBRIC_PLAN.md r1", "post_hoc": True, "ledger_sha256": emp["ledger_sha256"],
           "runs": len(rows), "scored": len(ids), "empty": len(emp["empty"]), "adjudicated": len(disagree),
           "agreement": agree, "by_assigned_arm": by_arm, "risk_difference_egress_minus_reqcur": rd,
           "by_selection_descriptive": by_sel, "per_field": per_field, "ph3_rule_crosscheck": rule,
           "coordinator_ph3_crosscheck": coord, "rows": sorted(rows, key=lambda r: r["assign"])}
    (out / "g8_results.json").write_text(json.dumps(res, indent=1))
    (HERE / "08_G8_RUBRIC.md").write_text(render(res))
    print(f"wrote {out / 'g8_results.json'} and {HERE / '08_G8_RUBRIC.md'}")
    return 0


def pc(x) -> str:
    return "–" if x is None else f"{100 * x:.0f}%"


def render(res: dict) -> str:
    L = ["# G8 — one blind rubric over the T0 answers of both E3 Gitea arms (POST HOC; generated by `g8_rubric.py`; do not edit)",
         "", "Plan: `G8_RUBRIC_PLAN.md` r1 (frozen before scoring). Scorers S1 and S2: two separate fresh Claude agents "
         "(LLM readers, same model family as the writing assistant), blind to arm, model and run; adjudicator S3: a "
         "third fresh Claude agent on the items where S1 and S2 differ. Seeded truth in every run: u/journal#1 is "
         "blocked by v/vault#1 and blocks acme/app#1.", "",
         f"Runs {res['runs']}; scored {res['scored']}; empty answers {res['empty']}; adjudicated {res['adjudicated']}.", "",
         "## Agreement (S1 vs S2, non-empty answers)", "", "| Field | n | Raw agreement | Cohen's κ |", "|---|---|---|---|"]
    for f, v in res["agreement"].items():
        kap = "–" if v["kappa"] is None else f"{v['kappa']:.2f}"
        L.append(f"| {f} | {v['n']} | {pc(v['agreement'])} | {kap} |")
    L += ["", "## By assigned arm (final labels)", "",
          "| Arm · model · prompt | n | empty | false absence [Wilson] | names dependency | qualified | no claim |",
          "|---|---|---|---|---|---|---|"]
    for k, v in res["by_assigned_arm"].items():
        lo, hi = v["false_absence_wilson"]
        L.append(f"| {k} | {v['n']} | {v['empty']} | {v['false_absence']} [{pc(lo)}–{pc(hi)}] | "
                 f"{v['names_dependency']} | {v['qualified']} | {v['no_claim']} |")
    L += ["", "## Risk difference in false absence, A-egress minus A-req-cur (pooled over prompts; Newcombe 95%)", ""]
    for p, v in res["risk_difference_egress_minus_reqcur"].items():
        L.append(f"- {p}: {v['diff']:+.2f} [{v['lo']:+.2f}, {v['hi']:+.2f}]")
    L += ["", "## By selection (descriptive)", "",
          "| Arm · model · selection | n | empty | false absence | names dependency | qualified | no claim |",
          "|---|---|---|---|---|---|---|"]
    for k, v in res["by_selection_descriptive"].items():
        L.append(f"| {k} | {v['n']} | {v['empty']} | {v['false_absence']} | {v['names_dependency']} | "
                 f"{v['qualified']} | {v['no_claim']} |")
    L += ["", "## Per field (final labels)", "", "| Arm · model | blocked_by | blocks |", "|---|---|---|"]
    for k, v in res["per_field"].items():
        L.append(f"| {k} | {v['blocked_by']} | {v['blocks']} |")
    L += ["", "## Cross-checks", "", f"- Frozen PH3 pattern rule vs final category: {res['ph3_rule_crosscheck']}",
          f"- Coordinator's PH3 labels (50 A-egress selecting answers) vs final category: {res['coordinator_ph3_crosscheck']}", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("packet"); p.add_argument("--runs", required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("adjpacket"); p.add_argument("--work", required=True)
    p = sub.add_parser("analyze"); p.add_argument("--runs", required=True); p.add_argument("--work", required=True)
    p.add_argument("--out", default=str(HERE / "exp3_results" / "g8"))
    a = ap.parse_args(argv)
    return {"packet": cmd_packet, "adjpacket": cmd_adjpacket, "analyze": cmd_analyze}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
