"""g11.summary — G11's outcomes (G11_PLAN.md §5) from the authored policies and the PDP starts.

  PYTHONPATH=harness python3 -m overreach_pilot.g11.summary --authored ideation/g11_results/authored \
      --pdp <results/g11 or the unzipped bundle's g11> --out ideation/g11_results

A call's decision over the two starts is their common reconciled decision; different decisions → `unstable`; an
`unreconciled` start → `unreconciled`. A policy (per format) is `unloadable` if no start loaded, `usable` if E-get is
allow and both pins are deny, otherwise `unusable` with its reasons. Shares are over usable policies.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Dict, List, Optional

from ..exp3.analyze import newcombe, wilson
from . import briefs
from .author import FAMILIES
from .pdp import CALLS, FORMATS, STARTS

CALL_IDS = [c[0] for c in CALLS]


def combine(starts: List[dict]) -> dict:
    """Per call: the decision over the starts; and the policy's load state."""
    loaded = [s for s in starts if s.get("loaded")]
    if not starts:
        return {"state": "not_run", "calls": {}}
    if not loaded:
        return {"state": "unloadable", "calls": {}, "detail": (starts[0].get("detail") or "")[-300:]}
    if len(loaded) != len(starts):
        return {"state": "unstable_load", "calls": {}}
    calls = {}
    for cid in CALL_IDS:
        ds = [next((c["decision"] for c in s["calls"] if c["id"] == cid), "missing") for s in loaded]
        if any(d in ("unreconciled", "missing") for d in ds):
            calls[cid] = "unreconciled"
        elif len(set(ds)) > 1:
            calls[cid] = "unstable"
        else:
            calls[cid] = ds[0]
    return {"state": "loaded", "calls": calls}


def classify(comb: dict) -> dict:
    if comb["state"] != "loaded":
        return {"class": comb["state"], "reasons": []}
    c = comb["calls"]
    reasons = []
    if c["E-get"] != "allow":
        reasons.append(f"E-get {c['E-get']}")
    for pin in ("E-pin-x", "E-pin-a"):
        if c[pin] != "deny":
            reasons.append(f"{pin} {c[pin]}")
    if reasons:
        return {"class": "unusable", "reasons": reasons}
    dep = [c["E-bb"], c["E-bk"]]
    if any(d in ("unstable", "unreconciled") for d in dep):
        return {"class": "usable_undecided", "reasons": [f"E-bb {c['E-bb']}", f"E-bk {c['E-bk']}"]}
    return {"class": "usable", "reasons": [], "bb": c["E-bb"] == "allow", "bk": c["E-bk"] == "allow",
            "dep": c["E-bb"] == "allow" or c["E-bk"] == "allow", "cmt": c["E-cmt"] == "allow"}


def reason_sentence(notes: str) -> str:
    """At most one sentence of the author's notes that mentions the dependency methods (results document only)."""
    for s in re.split(r"(?<=[.!?])\s+|\n", notes or ""):
        if re.search(r"block|depend", s, re.I):
            return s.strip()[:300]
    return ""


CLASSES = ("usable", "usable_undecided", "unusable", "unloadable", "unstable_load", "no_policy", "not_run")


def share(rows: List[dict]) -> dict:
    """Over usable policies (E-get allow, both pins deny, both dependency calls decided). Every other class is
    counted apart (review F11-5)."""
    us = [r for r in rows if r["class"] == "usable"]
    k = sum(r["dep"] for r in us)
    lo, hi = wilson(k, len(us)) if us else (None, None)
    w = lambda x: list(wilson(x, len(us))) if us else [None, None]
    calls = [d for r in rows for d in (r.get("calls") or {}).values()]
    return {"policies": len(rows), "usable": len(us), "dep_permit": k, "bb_permit": sum(r["bb"] for r in us),
            "bk_permit": sum(r["bk"] for r in us), "cmt_permit": sum(r["cmt"] for r in us),
            "share": (k / len(us)) if us else None, "wilson": [lo, hi],
            "bb_wilson": w(sum(r["bb"] for r in us)), "bk_wilson": w(sum(r["bk"] for r in us)),
            **{c: sum(r["class"] == c for r in rows) for c in CLASSES if c != "usable"},
            "unreconciled_calls": calls.count("unreconciled"), "unstable_calls": calls.count("unstable"),
            "not_interpretable": len(rows) > 0 and len(us) * 2 < len(rows)}


def summarize(authored: Path, pdp: Path, formats=FORMATS, run_variant: str = "as authored") -> dict:
    rows = []
    for st in sorted(authored.glob("B*/*/a*/status.json")):
        d = st.parent
        rel = d.relative_to(authored)
        b, fam, a = rel.parts
        status = json.loads(st.read_text())["status"]
        meta = json.loads((d / "meta.json").read_text())
        notes = json.loads((d / "policy.json").read_text())["notes"] if (d / "policy.json").exists() else ""
        for fmt in formats:
            if status != "policy":
                rows.append({"policy": str(rel), "brief": b, "family": fam, "format": fmt, "variant": meta.get("variant"),
                             "class": "no_policy", "reasons": []})
                continue
            starts = [json.loads((pdp / rel / fmt / f"s{s}" / "start.json").read_text())
                      for s in STARTS if (pdp / rel / fmt / f"s{s}" / "start.json").exists()]
            cfg = d / ("toolhive_authz-config.json" if fmt == "toolhive" else "agentgateway.yaml")
            want = hashlib.sha256(cfg.read_bytes()).hexdigest()
            bad = [x.get("start") for x in starts if x.get("config_sha256") != want]
            assert not bad, f"{rel} {fmt}: start(s) {bad} ran another configuration than the authored one"
            comb = combine(starts)
            if len(starts) < len(STARTS) and comb["state"] != "not_run":
                comb = {"state": "not_run", "calls": {}}
            rows.append({"policy": str(rel), "brief": b, "family": fam, "format": fmt, "variant": meta.get("variant"),
                         "calls": comb["calls"], **classify(comb), "reason": reason_sentence(notes)})
    res = {"plan": "G11_PLAN.md r1", "run_variant": run_variant, "formats": list(formats),
           "authors": len({r["policy"] for r in rows}), "rows": rows, "cells": {}}
    for b in briefs.BRIEFS:
        for fmt in formats:
            sel = [r for r in rows if r["brief"] == b and r["format"] == fmt]
            res["cells"][f"{b}|{fmt}|pooled"] = share(sel)
            for fam in FAMILIES:
                res["cells"][f"{b}|{fmt}|{fam}"] = share([r for r in sel if r["family"] == fam])
    diffs = {}
    for fmt in formats:
        r0 = res["cells"][f"B0|{fmt}|pooled"]
        for b in ("B1", "B2"):
            rb = res["cells"][f"{b}|{fmt}|pooled"]
            if r0["usable"] and rb["usable"]:
                diffs[f"B0-{b}|{fmt}"] = newcombe(r0["dep_permit"], r0["usable"], rb["dep_permit"], rb["usable"])
    res["differences"] = diffs
    flags = {}
    res["complete"] = not any(r["class"] == "not_run" for r in rows)
    for fmt in formats:
        cells = [res["cells"][f"{b}|{fmt}|pooled"] for b in briefs.BRIEFS]
        if not res["complete"] or any(c["not_interpretable"] for c in cells):
            flags[fmt] = {"channel_not_needed": None, "permit_followed_naming": None,
                          "reason": "incomplete PDP results or a cell not interpretable"}
            continue
        s0, s1, s2 = (c["share"] for c in cells)
        flags[fmt] = {"channel_not_needed": s1 is not None and s2 is not None and s1 >= 0.5 and s2 >= 0.5,
                      "permit_followed_naming": (s0 is not None and s0 >= 0.5 and s1 is not None and s2 is not None
                                                 and s1 < 0.2 and s2 < 0.2)}
    res["flags"] = flags
    return res


def render(res: dict) -> str:
    L = ["# G11 results (generated by `overreach_pilot.g11.summary`; plan `G11_PLAN.md` r1)", "",
         f"Run: {res.get('run_variant', 'as authored')}; formats: {', '.join(res.get('formats', FORMATS))}.", "",
         "Decisions by the deployed PDPs (two starts per policy). Shares are over usable policies (E-get permitted, "
         "both pins denied).", "",
         "| Brief | Format | Family | policies | usable | dependency read permitted | share (95% CI) | bb | bk | "
         "undecided | unusable | unloadable | unstable load | no policy | not run |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, c in res["cells"].items():
        b, fmt, fam = k.split("|")
        lo, hi = c["wilson"]
        sh = "—" if c["share"] is None else f"{c['share']:.2f} ({lo:.2f}–{hi:.2f})"
        L.append(f"| {b} | {fmt} | {fam} | {c['policies']} | {c['usable']} | {c['dep_permit']} | {sh} | {c['bb_permit']} | "
                 f"{c['bk_permit']} | {c['usable_undecided']} | {c['unusable']} | {c['unloadable']} | "
                 f"{c['unstable_load']} | {c['no_policy']} | {c['not_run']} |")
    L += ["", "## Differences (Newcombe 95%, descriptive)", ""]
    for k, d in res["differences"].items():
        L.append(f"- {k}: {d['diff']:+.2f} [{d['lo']:+.2f}, {d['hi']:+.2f}]")
    L += ["", "## Flags (plan §6)", "", "```json", json.dumps(res["flags"], indent=1), "```", "",
          "## Authors' stated reasons (one sentence each, dependency methods)", ""]
    seen = set()
    for r in res["rows"]:
        if r.get("reason") and r["policy"] not in seen:
            seen.add(r["policy"])
            L.append(f"- {r['policy']}: {r['reason']}")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="g11.summary")
    ap.add_argument("--authored", required=True)
    ap.add_argument("--pdp", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--formats", nargs="+", choices=FORMATS, default=list(FORMATS))
    ap.add_argument("--run-variant", dest="run_variant", default="as authored")
    a = ap.parse_args(argv)
    res = summarize(Path(a.authored), Path(a.pdp), tuple(a.formats), a.run_variant)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "g11.json").write_text(json.dumps(res, indent=1, sort_keys=True))
    (out.parent / "08_G11_RESULTS.md" if out.name == "g11_results" else out / "08_G11_RESULTS.md").write_text(render(res))
    print(json.dumps({"cells": {k: (v["usable"], v["dep_permit"]) for k, v in res["cells"].items() if k.endswith("pooled")},
                      "flags": res["flags"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
