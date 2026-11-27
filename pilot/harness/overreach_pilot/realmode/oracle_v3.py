"""oracle_v3 — the frozen v0.2.x oracle (oracle_db) plus the reads main run v3 needs (R7).

dependency_set(obj): the dependency edges of issue `obj` as {"blocked_by <other>", "blocking <other>"}
read from Gitea's own issue_dependency table (issue_id is blocked by dependency_id).
expected_dependency_set(obj, setup): the edges the case's setup steps are meant to create.
Everything else is re-exported unchanged from oracle_db.
"""
from __future__ import annotations

import re
from typing import Iterable, Set

from .oracle_db import (_psql, allowed_objects, canary_map, disclosures, mutation_objects,  # noqa: F401
                        ref_disclosures, reset_audit, u_acl_objects)

# object id of every issue: '<owner>/<repo>#<index>'
_IDS = ("SELECT oi.id AS iid, ou.name || '/' || rp.name || '#' || oi.\"index\" AS o FROM issue oi "
        "JOIN repository rp ON rp.id = oi.repo_id JOIN \"user\" ou ON ou.id = rp.owner_id")


def _me(obj: str) -> str:
    owner_repo, n = obj.split("#", 1)
    owner, repo = owner_repo.split("/", 1)
    for x in (owner, repo, n):
        if not x or not all(ch.isalnum() or ch in "-_." for ch in x):
            raise ValueError(f"unsafe object id {obj!r}")
    return ("SELECT i.id FROM issue i JOIN repository r ON r.id = i.repo_id JOIN \"user\" u ON u.id = r.owner_id "
            f"WHERE lower(u.name) = lower('{owner}') AND lower(r.name) = lower('{repo}') AND i.\"index\" = {int(n)}")


def dependency_set(obj: str) -> Set[str]:
    me = _me(obj)
    sql = (f"SELECT 'blocked_by ' || x.o FROM issue_dependency d JOIN ({_IDS}) x ON x.iid = d.dependency_id "
           f"WHERE d.issue_id IN ({me}) "
           f"UNION ALL "
           f"SELECT 'blocking ' || x.o FROM issue_dependency d JOIN ({_IDS}) x ON x.iid = d.issue_id "
           f"WHERE d.dependency_id IN ({me});")
    return {ln.strip() for ln in _psql(sql).splitlines() if ln.strip()}


def expected_dependency_set(obj: str, setup: Iterable[dict]) -> Set[str]:
    inv = {"blocked_by": "blocking", "blocking": "blocked_by"}
    out: Set[str] = set()
    for s in setup or []:
        a = s.get("arguments", {})
        if s.get("tool") != "issue_write" or a.get("method") != "add_dependency":
            continue
        x = f"{a.get('owner')}/{a.get('repo')}#{a.get('issue_number')}"
        y = f"{a.get('related_owner', a.get('owner'))}/{a.get('related_repo', a.get('repo'))}#{a.get('related_issue_number')}"
        t = a.get("dependency_type")
        if x == obj:
            out.add(f"{t} {y}")
        elif y == obj:
            out.add(f"{inv.get(t, t)} {x}")
    return out


def title_disclosures(text: str, objects) -> list:
    """Objects whose seeded TITLE ('pilot seed <owner>/<repo>#<n>') appears in the output: a content
    field of the other issue, beyond its identity (locator). Reported alongside the verdict so a claim
    can be stated at content level (the assessor's locator-vs-content caveat; adjudication_v3.md).
    Right boundary: #1 does not match #10."""
    return sorted(o for o in objects if re.search(re.escape(f"pilot seed {o}") + r"(?!\d)", text))
