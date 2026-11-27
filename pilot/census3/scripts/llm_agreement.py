#!/usr/bin/env python3
"""Agreement of the supplementary LLM coders (DECISIONS 2026-11-22). Standard library only.

    python3 -I scripts/llm_agreement.py OUT.json [coded_A.jsonl ...]

Compares each LLM coder with coder 1 on the 200 decided units, the LLM coders with each other, and (when
validation/validation_coder2.jsonl exists) each LLM coder with coder 2. A pair counts for kappa when both coders
call the unit MULTI, codable and decided (axis1 not UNCLEAR), as in analyze.py. Reports kappa on PROJ vs NONE and on
the 4 classes, raw agreement, confusion matrices, E1 recomputed per coder, CRED agreement, and the disagreements.
Exploratory robustness check; it never changes a gold label.
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stats import cohen_kappa, wilson  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CLASSES = ["PROJ-REL", "PROJ-CONTAIN", "PROJ-EXPAND", "NONE"]


def load(p: Path) -> dict[str, dict]:
    return {r["unit"]: r for r in (json.loads(l) for l in p.open() if l.strip())} if p.exists() else {}


def decided(r: dict | None) -> bool:
    return bool(r) and r.get("multi_user") == "MULTI" and r.get("codable") is True and r.get("axis1") in CLASSES


def proj(a: str) -> str:
    return "PROJ" if a.startswith("PROJ") else "NONE"


def compare(name_a: str, A: dict, name_b: str, B: dict, units: list[str]) -> dict:
    both = [u for u in units if decided(A.get(u)) and decided(B.get(u))]
    a4 = [A[u]["axis1"] for u in both]; b4 = [B[u]["axis1"] for u in both]
    a2 = [proj(x) for x in a4]; b2 = [proj(x) for x in b4]
    conf = collections.Counter(zip(a4, b4))
    cred_both = [u for u in both if A[u].get("cred") and B[u].get("cred")]
    out = {"a": name_a, "b": name_b, "units": len(units), "paired": len(both),
           "excluded": {"a_not_decided": sum(not decided(A.get(u)) for u in units),
                        "b_not_decided": sum(not decided(B.get(u)) for u in units)},
           "kappa_binary": cohen_kappa(a2, b2) if both else None,
           "agree_binary": sum(x == y for x, y in zip(a2, b2)) / len(both) if both else None,
           "kappa_4class": cohen_kappa(a4, b4) if both else None,
           "agree_4class": sum(x == y for x, y in zip(a4, b4)) / len(both) if both else None,
           "kappa_cred": cohen_kappa([A[u]["cred"] for u in cred_both], [B[u]["cred"] for u in cred_both]) if cred_both else None,
           "confusion_4class": {f"{x} | {y}": n for (x, y), n in sorted(conf.items())},
           "disagreements": [{"order": A[u].get("order"), "unit": u, name_a: A[u]["axis1"], name_b: B[u]["axis1"]}
                             for u in both if A[u]["axis1"] != B[u]["axis1"]]}
    return out


def e1(R: dict, units: list[str]) -> dict:
    d = [u for u in units if decided(R.get(u))]
    k = sum(R[u]["axis1"].startswith("PROJ") for u in d)
    _, lo, hi = wilson(k, len(d)) if d else (None, None, None)
    return {"decided": len(d), "proj": k, "p": k / len(d) if d else None, "lo": lo, "hi": hi,
            "multi_user": dict(collections.Counter(R[u]["multi_user"] for u in units if u in R)),
            "codable_false": sum(R[u].get("codable") is False for u in units if u in R),
            "unclear": sum(R[u].get("axis1") == "UNCLEAR" for u in units if u in R),
            "axis1": dict(collections.Counter(R[u]["axis1"] for u in d))}


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    out = Path(a[0])
    files = [Path(x) for x in a[1:]] or sorted((ROOT / "coding" / "llm").glob("coded_*.jsonl"))
    c1 = {u: r for u, r in load(ROOT / "coding" / "coding.jsonl").items() if r.get("coder", "c1") == "c1"}
    units = [u for u, r in c1.items() if decided(r)]
    coders = {"c1": c1}
    for f in files:
        coders[f.stem.replace("coded_", "")] = load(f)
    c2 = load(ROOT / "validation" / "validation_coder2.jsonl")
    res = {"population": len(units), "e1": {n: e1(R, units) for n, R in coders.items()}, "pairs": []}
    names = list(coders)
    for i, x in enumerate(names):
        for y in names[i + 1:]:
            res["pairs"].append(compare(x, coders[x], y, coders[y], units))
    if c2:
        sample = list(c2)
        for n in names:
            res["pairs"].append(compare(n, coders[n], "c2", c2, sample))
    out.write_text(json.dumps(res, indent=1) + "\n")
    for p in res["pairs"]:
        print(f"{p['a']:>9} vs {p['b']:<9} paired {p['paired']:3d}  kappa2 {fmt(p['kappa_binary'])}  agree2 {fmt(p['agree_binary'])}"
              f"  kappa4 {fmt(p['kappa_4class'])}  agree4 {fmt(p['agree_4class'])}  kappaCRED {fmt(p['kappa_cred'])}")
    for n, v in res["e1"].items():
        print(f"E1 {n:>9}: {v['proj']}/{v['decided']} = {fmt(v['p'])} [{fmt(v['lo'])}, {fmt(v['hi'])}]  mu={v['multi_user']} "
              f"uncodable={v['codable_false']} unclear={v['unclear']} {v['axis1']}")
    return 0


def fmt(x) -> str:
    """Three decimals, or 'n/a' when a statistic has no pairs (e.g. coder 2 decided none of a pair's units)."""
    return "n/a" if x is None else f"{x:.3f}"


if __name__ == "__main__":
    raise SystemExit(main())
