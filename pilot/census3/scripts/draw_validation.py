#!/usr/bin/env python3
"""Draw the coder-2 validation sample (CENSUS3_PLAN §6, Reliability). Standard library only.

    python3 -I draw_validation.py CODING.jsonl OUT.json

Population: the units coder 1 coded MULTI, codable and decided (axis1 != UNCLEAR), i.e. the units that
analyze.py can pair for kappa. Size: 20% of that population, at least 40. Seed 20261124 (frozen in the
plan). The population is sorted by draw order before sampling, so the draw is reproducible. The output
holds orders and unit keys only, never a coder-1 label.
"""
from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

SEED = 20261124
MIN_N = 40


def population(rows: list[dict]) -> list[dict]:
    el = [r for r in rows if r.get("coder", "c1") == "c1" and r.get("multi_user") == "MULTI"
          and r.get("codable") is True and r.get("axis1") not in (None, "UNCLEAR")]
    return sorted(el, key=lambda r: int(r["order"]))


def draw(rows: list[dict]) -> dict:
    pop = population(rows)
    k = max(MIN_N, math.ceil(0.2 * len(pop)))
    k = min(k, len(pop))
    picked = random.Random(SEED).sample([int(r["order"]) for r in pop], k)
    by_order = {int(r["order"]): r for r in pop}
    sample = [{"order": o, "unit": by_order[o]["unit"], "name": by_order[o]["name"],
               "category": by_order[o]["category"]} for o in sorted(picked)]
    return {"seed": SEED, "population": len(pop), "k": k, "sample": sample}


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    rows = [json.loads(l) for l in Path(a[0]).open() if l.strip()]
    out = draw(rows)
    Path(a[1]).parent.mkdir(parents=True, exist_ok=True)
    Path(a[1]).write_text(json.dumps(out, indent=2) + "\n")
    print(f"population {out['population']}, drew {out['k']} with seed {out['seed']} -> {a[1]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
