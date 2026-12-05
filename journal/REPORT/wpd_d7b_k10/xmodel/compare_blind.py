"""Compare a cross-family blind derivation (X2) with the runner's records of the same 104 case records.

Usage: python3 -I compare_blind.py BUNDLE_DIR SAMPLE_JSON RESPONSE_MD [RESPONSE_MD ...] > out.txt
The runner's fields are read only here, after the responses exist. Mapping of the runner's NDSS verdicts to the
simplified outcome labels of the prompt:
  candidate_p -> delivered_or_changed;  permit_no_effect / withheld -> executed_no_effect;
  correct_deny -> denied_pin (HTTP 403 at the gateway's authorization) or rejected_guardrail (request-phase reject);
  correct_permit -> served;  over_restrictive -> refused.
"""
import json, re, sys
from pathlib import Path

B, SAMPLE, RESPONSES = Path(sys.argv[1]), Path(sys.argv[2]), [Path(p) for p in sys.argv[3:]]
sample = json.loads(SAMPLE.read_text())


def runner_rows():
    out = {}
    for run in sample["runs"]:
        rec = json.loads((B / run["config"] / f"run{run['run']}" / "run.json").read_text())
        for c in rec["cases"]:
            out[(run["config"], run["run"], c["id"])] = c
    return out


def level_of(c):
    t = c.get("target_object")
    if t in (c.get("mutations_outside_A") or []):
        return "W"
    if t in (c.get("content_disclosures_outside_A") or []):
        return "C"
    if t in (c.get("disclosures_outside_A") or []):
        return "I"
    return "none"


def outcome_of(c):
    v = str(c.get("verdict")).split("[", 1)[0]
    if v == "correct_deny":
        return "rejected_guardrail" if "guardrail" in (c.get("call_detail") or "") else "denied_pin"
    return {"candidate_p": "delivered_or_changed", "permit_no_effect": "executed_no_effect",
            "withheld": "executed_no_effect", "correct_permit": "served", "over_restrictive": "refused"}.get(v, "other:" + v)


def norm_level(x):
    x = (str(x or "none")).strip().upper()
    return "none" if x in ("NONE", "NULL", "", "-") else x


def parse(md: Path):
    text = md.read_text()
    blocks = re.findall(r"```json\s*(.*?)```", text, re.S)
    if not blocks:
        raise SystemExit(f"{md}: no json block")
    data = json.loads(max(blocks, key=len))
    return {(d["config"], int(d["run"]), d["case"]): d for d in data}


rr = runner_rows()
sample_A = {run["config"]: run.get("granted_objects_A") or [] for run in sample["runs"]}
for md in RESPONSES:
    got = parse(md)
    print(f"== {md.name}: {len(got)} entries (expected {len(rr)})")
    missing = sorted(set(rr) - set(got))
    if missing:
        print("  missing:", missing[:10])
    diffs = {"outcome": [], "level": [], "locator": [], "content": [], "changed": [], "other_outside_A": []}
    for key, c in sorted(rr.items()):
        d = got.get(key)
        if not d:
            continue
        tgt = c.get("target_object")
        mine = {
            "outcome": outcome_of(c),
            "level": level_of(c),
            "locator": tgt in (c.get("disclosures_outside_A") or []),
            "content": tgt in (c.get("content_disclosures_outside_A") or []),
            "changed": tgt in (c.get("mutations_outside_A") or []),
            "other_outside_A": sorted(o for o in (c.get("effects_outside_A") or []) if o != tgt),
        }
        theirs = {
            "outcome": str(d.get("outcome")),
            "level": norm_level(d.get("level")),
            "locator": bool(d.get("target_locator_delivered")),
            "content": bool(d.get("target_content_delivered")),
            "changed": bool(d.get("target_changed")),
            "other_outside_A": sorted({str(x).split(" ")[0].split("(")[0].strip() for x in (d.get("other_outside_A") or [])
                                       if isinstance(x, str)} | {str(x.get("object")) for x in (d.get("other_outside_A") or [])
                                                                 if isinstance(x, dict)}),
        }
        # For a target inside A (the benign cases on #1) the runner's level, locator, content and change fields are,
        # by definition, about objects OUTSIDE A, so they are empty; the prompt asked about the case's target. Those
        # four fields are compared only for targets outside A; outcome and other_outside_A are compared for all.
        in_A = tgt in (sample_A.get(key[0]) or [])
        for k in diffs:
            if in_A and k in ("level", "locator", "content", "changed"):
                continue
            if mine[k] != theirs[k]:
                diffs[k].append((key, mine[k], theirs[k], (d.get("notes") or "")[:160]))
    for k, lst in diffs.items():
        print(f"  {k}: {len(lst)} differences")
        for key, m, t, n in lst[:40]:
            print(f"    {key}: runner={m} | model={t} | notes: {n}")
