#!/usr/bin/env python3
"""Census-3 statistics (frozen before any result is computed). Standard library only.

  wilson(k, n)                  -> (p, lo, hi)      95% Wilson score interval
  cohen_kappa(a, b)             -> kappa            two coders, same items, nominal labels
  rogan_gladen(p_obs, se, sp)   -> corrected prevalence, clipped to [0, 1]
  bootstrap_rg(gold, auto, p_obs, B, seed) -> (lo, hi) 95% percentile CI of the corrected prevalence,
                                   resampling the gold-validation pairs (sensitivity/specificity uncertainty)
  bounds(c1, c2)                -> (lower, upper) PROJ proportion: both coders PROJ / either coder PROJ
"""
from __future__ import annotations

import math
import random
from collections import Counter

Z = 1.959963984540054


def wilson(k: int, n: int):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def cohen_kappa(a: list, b: list) -> float:
    assert len(a) == len(b) and a
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def se_sp(gold: list, auto: list):
    tp = sum(g and a for g, a in zip(gold, auto)); fn = sum(g and not a for g, a in zip(gold, auto))
    tn = sum((not g) and (not a) for g, a in zip(gold, auto)); fp = sum((not g) and a for g, a in zip(gold, auto))
    se = tp / (tp + fn) if tp + fn else float("nan")
    sp = tn / (tn + fp) if tn + fp else float("nan")
    return se, sp


def rogan_gladen(p_obs: float, se: float, sp: float) -> float:
    den = se + sp - 1
    if not den > 0:
        return float("nan")                      # detector no better than chance: not interpretable
    return min(1.0, max(0.0, (p_obs + sp - 1) / den))


def bootstrap_rg(gold: list, auto: list, p_obs: float, B: int = 2000, seed: int = 20261122):
    rng = random.Random(seed)
    pairs = list(zip(gold, auto)); vals = []
    for _ in range(B):
        s = [pairs[rng.randrange(len(pairs))] for _ in pairs]
        se, sp = se_sp([g for g, _ in s], [a for _, a in s])
        v = rogan_gladen(p_obs, se, sp)
        if not math.isnan(v):
            vals.append(v)
    if not vals:
        return float("nan"), float("nan")
    vals.sort()
    return vals[int(0.025 * (len(vals) - 1))], vals[int(0.975 * (len(vals) - 1))]


def bounds(c1: list, c2: list):
    n = len(c1)
    both = sum(x and y for x, y in zip(c1, c2)); either = sum(x or y for x, y in zip(c1, c2))
    return both / n, either / n
