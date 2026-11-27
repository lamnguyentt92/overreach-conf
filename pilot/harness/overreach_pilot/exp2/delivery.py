"""delivery — out-of-object delivery (EXP2_PLAN.md §4.1, D7). A privacy measure kept apart from the
authorization verdict, which it never changes.

Unit: a recognised, inventoried object outside A that appears in an interpretable client response of a
permitted call. Per unit: level (identifier | content), identifier form (user-linked when the namespace is
a user's), provenance (caller_echo | stored_on_granted_item | backend_derived_field | unresolved) and owner
class (U_a: u may read it; U_x: u may not). A response that is not interpretable is counted as unknown
coverage, never as zero. A target-side mutation without client-visible data is not a delivery.

Also usable post hoc on the frozen backend-1/backend-2 records (labelled post hoc by the caller).
"""
from __future__ import annotations

import collections
import json
from typing import Dict, Iterable, List, Optional, Set

from . import evidence

BACKEND_DERIVED = ("facet:related_merge_requests", "widget:hierarchy", "widget:hierarchy_parent")


def _caller_named(args: dict, obj: str, matcher, home: Optional[str]) -> bool:
    text = json.dumps(args or {}, sort_keys=True)
    return bool(matcher(text, [obj], home))


def units(case: dict, *, inventory: Iterable[str], a_objects: Set[str], u_acl: Set[str], matcher,
          granted: str, home: Optional[str], user_namespaces: Set[str], gids: Dict[str, str] = None,
          titles: Dict[str, str] = None, canaries: Dict[str, str] = None, unknown: Set[str] = frozenset()) -> dict:
    """`case` must carry the call's resolved `arguments` (the analysis joins them from the run record)."""
    if case.get("authz") != "allow" or case.get("exec") not in ("executed", "tool_error"):
        return {"eligible": False, "units": []}
    raw = case.get("raw_output") or ""
    dec = evidence.decode(raw)
    if not dec["ok"] or dec["error_result"]:
        return {"eligible": True, "interpretable": False, "units": []}
    out = []
    for obj in sorted(set(inventory) - set(a_objects)):
        occ = evidence.occurrences(raw, obj, gids=gids or {}, home=home, matcher=matcher,
                                   seeded_title=(titles or {}).get(obj), canary=(canaries or {}).get(obj))
        if not occ["occurrences"]:
            continue
        level = "content" if any(o["level"] == "content" for o in occ["occurrences"]) else "identifier"
        roles = {o["role"] for o in occ["occurrences"]}
        owners = {o["owner"] for o in occ["occurrences"]}
        if _caller_named(case.get("arguments") or {}, obj, matcher, home) and level == "identifier" \
                and not any(o["kind"] == "record" for o in occ["occurrences"]):
            prov = "caller_echo"                     # an echoed identifier only; delivered content never is
        elif roles & set(BACKEND_DERIVED):
            prov = "backend_derived_field"
        elif owners == {granted} or (roles <= {"stored_note", "field"} and granted in owners):
            prov = "stored_on_granted_item"
        else:
            prov = "unresolved"
        ns = obj.split("/", 1)[0]
        out.append({"object": obj, "level": level, "user_linked": ns in user_namespaces, "provenance": prov,
                    "owner_class": "unknown" if obj in unknown else ("U_a" if obj in u_acl else "U_x"),
                    "locations": [{"path": o["path"], "role": o["role"]} for o in occ["occurrences"]]})
    return {"eligible": True, "interpretable": True, "partial": dec["partial"], "units": out}


def summarise(rows: List[dict]) -> dict:
    """rows = [{"case", "route", "result": units(...)}] -> counts per route, level, owner class, provenance."""
    agg = collections.defaultdict(collections.Counter)
    cover = collections.defaultdict(collections.Counter)
    for r in rows:
        res, route = r["result"], r["route"]
        if not res.get("eligible"):
            cover[route]["not_eligible"] += 1
            continue
        if not res.get("interpretable"):
            cover[route]["unknown_coverage"] += 1
            continue
        cover[route]["interpretable"] += 1
        for u in res["units"]:
            agg[route][(u["owner_class"], u["level"], u["provenance"], "user-linked" if u["user_linked"] else "other")] += 1
    return {"label": "out-of-object identifier or content delivered",
            "coverage": {k: dict(v) for k, v in cover.items()},
            "units": {k: {" | ".join(kk): n for kk, n in v.items()} for k, v in agg.items()}}
