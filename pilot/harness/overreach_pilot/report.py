"""Report / matrix / go-decision inputs (PILOT_K2.md §6.4, §7).

Builds the (resolution condition x PEP family) matrix with per-class counts,
computes the inter-rater agreement (Cohen's kappa), and applies the
pre-registered go/no-go rule (§7.2, §7.4) to the classified cases.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations
from typing import Dict, List, Optional, Sequence, Tuple

from .classifier import Classification, Label


@dataclass
class FamilyAxes:
    """Three-axis independence descriptor (PILOT_K2.md §2.2, X-13)."""
    codebase: str
    policy_language: str
    projection_mechanism: str


def independent(a: FamilyAxes, b: FamilyAxes) -> bool:
    """Two families are independent iff they differ on ALL THREE axes."""
    return (a.codebase != b.codebase
            and a.policy_language != b.policy_language
            and a.projection_mechanism != b.projection_mechanism)


def has_two_independent(families: Sequence[Tuple[str, FamilyAxes]]) -> bool:
    """True iff some pair among `families` is pairwise independent."""
    return any(independent(ax, bx) for (_, ax), (_, bx) in combinations(families, 2))


# -------- classification matrix -------------------------------------------

def build_matrix(cases: Sequence[Tuple[str, str, Classification]]
                 ) -> Dict[Tuple[str, str], Dict[str, int]]:
    """cases: (resolution_condition, pep_family, Classification).

    Returns matrix[(condition, family)][label] = count, plus a 'confirmed_P'
    count per cell.
    """
    matrix: Dict[Tuple[str, str], Dict[str, int]] = defaultdict(
        lambda: defaultdict(int))
    for cond, fam, cls in cases:
        matrix[(cond, fam)][cls.primary.value] += 1
        if cls.confirmed_P:
            matrix[(cond, fam)]["confirmed_P"] += 1
    return {k: dict(v) for k, v in matrix.items()}


def unclassified_fraction(cases: Sequence[Classification],
                          total_violation_cases: int) -> float:
    """Fraction of violation cases that could not be given exactly one label.

    A case counts as 'unclassified' if its primary label is CORRECT yet it had a
    backend-evidenced violation routed nowhere — the runner flags these. Here we
    approximate with the caller-supplied count; the >15% rule (§14) is applied by
    the caller.
    """
    if total_violation_cases == 0:
        return 0.0
    unresolved = sum(1 for c in cases if c.reason == "unresolved")
    return unresolved / total_violation_cases


# -------- Cohen's kappa (two raters) --------------------------------------

def cohen_kappa(rater_a: Sequence[str], rater_b: Sequence[str]) -> float:
    """Cohen's kappa for two raters over the same items (§14: want >= 0.8)."""
    if len(rater_a) != len(rater_b):
        raise ValueError("raters must label the same number of items")
    n = len(rater_a)
    if n == 0:
        raise ValueError("no items")
    categories = set(rater_a) | set(rater_b)
    po = sum(1 for x, y in zip(rater_a, rater_b) if x == y) / n
    count_a = {c: rater_a.count(c) / n for c in categories}
    count_b = {c: rater_b.count(c) / n for c in categories}
    pe = sum(count_a[c] * count_b[c] for c in categories)
    if pe == 1.0:
        return 1.0
    return (po - pe) / (1.0 - pe)


# -------- go / no-go decision (§7.2, §7.4) --------------------------------

@dataclass
class GoDecision:
    decision: str                 # "GO" | "NO_GO"
    subtype: str                  # §7.4 row / reason
    condition: Optional[str]      # the resolution condition that passed, if any
    families: List[str] = field(default_factory=list)
    detail: str = ""


def decide_go(
    cases: Sequence[Tuple[str, str, Classification]],
    family_axes: Dict[str, FamilyAxes],
    p_dep_evidenced: bool,
    u_a_path_available: bool,
) -> GoDecision:
    """Apply the pre-registered GO rule (§7.2) to classified cases.

    GO iff some resolution condition has CONFIRMED (P) on >= 2 pairwise-independent
    PEP families AND (U_x path: P_dep evidenced) OR (U_a path available).
    Otherwise NO_GO with a §7.4 subtype inferred from the dominant label.
    """
    # confirmed (P) grouped by resolution condition -> set of families
    confirmed_by_cond: Dict[str, List[str]] = defaultdict(list)
    for cond, fam, cls in cases:
        if cls.confirmed_P and fam not in confirmed_by_cond[cond]:
            confirmed_by_cond[cond].append(fam)

    for cond, fams in confirmed_by_cond.items():
        fam_pairs = [(f, family_axes[f]) for f in fams if f in family_axes]
        if has_two_independent(fam_pairs) and (p_dep_evidenced or u_a_path_available):
            path = "U_x (P_dep evidenced)" if p_dep_evidenced else "U_a (per-user, A2, LP-claiming PEP)"
            return GoDecision(
                decision="GO",
                subtype="confirmed (P) on >=2 independent families; attribution path present",
                condition=cond,
                families=fams,
                detail=f"path={path}",
            )

    # No GO. Classify the NO_GO subtype by the dominant non-correct label (§7.4).
    counts: Dict[str, int] = defaultdict(int)
    for _, _, cls in cases:
        if cls.primary is not Label.CORRECT:
            counts[cls.primary.value] += 1
    dominant = max(counts, key=counts.get) if counts else "none"

    if confirmed_by_cond:
        subtype = ("confirmed (P) exists but only under shared credential without "
                   "P_dep and no U_a path -> NO-GO (downscale to measurement/hardening)")
    elif dominant == "X":
        subtype = "only (X) on all non-degenerate conditions -> NO-GO (downscale: expressivity/utility)"
    elif dominant in ("S", "E", "M"):
        subtype = f"mostly ({dominant}) -> NO-GO (report to maintainer; not a gateway attack)"
    else:
        subtype = ("no confirmed (P): nothing survives the gateway's best-safe config "
                   "while disappearing at source -> NO-GO (switch to direction D)")

    return GoDecision(
        decision="NO_GO",
        subtype=subtype,
        condition=None,
        families=[],
        detail=f"dominant_label={dominant}; confirmed_conditions={list(confirmed_by_cond)}",
    )
