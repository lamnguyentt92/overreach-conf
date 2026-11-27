"""oracle_gl — backend-2 (GitLab) oracle: oracle_db_gl plus the backend-specific reads and adapter
hooks main run v3 needs. Same interface as oracle_v3 (Gitea), so run_v3/main_v3 are unchanged.

TRACKED_ISSUE  = the object whose relationship pre-state every case fixes (user-u/journal#1).
is_read_call   = GitLab's read/write split by tool name (the zereight tool names, not *_write).
dependency_set(obj)          = issues LINKED to obj via issue_links, either direction, as
                               {"links <other>"} (the GitLab analog of Gitea's blocked_by/blocking).
expected_dependency_set(obj, setup) = the links a case's create_issue_link setup steps intend.
title_disclosures(text, objs) = objects whose seeded title 'pilot seed <obj>' appears in the output.
"""
from __future__ import annotations

import re
from typing import Iterable, Set

from .oracle_db_gl import (_psql, allowed_objects, canary_map, disclosures, mutation_objects,  # noqa: F401
                           ref_disclosures, reset_audit, u_acl_objects)
# The runner discovers the B2 barrier / attribution and F6 evidence hooks with hasattr() on THIS module
# (main_v3 passes oracle_gl as the oracle). They must be re-exported here, or they are silently
# inactive in live runs — which is exactly what happened in the first vm-c preflight (2026-11-21).
# test_gl_suite_wiring.test_live_oracle_exposes_every_runner_hook guards this.
from .oracle_db_gl import (audit_dump, audit_rows, mutation_authors, mutation_events, quiesce,  # noqa: F401,E402
                           sidekiq_witness)

TRACKED_ISSUE = "user-u/journal#1"


def ref_context(tool: str, args: dict):
    """The project a call addresses ('<ns>/<proj>'), so the oracle can resolve GitLab's RELATIVE
    references in the response ('notes#1', '#2'). A numeric project id is resolved in the DB."""
    pid = str((args or {}).get("project_id") or "").strip()
    if not pid:
        return None
    pid = pid.replace("%2F", "/").replace("%2f", "/")
    if pid.isdigit():
        out = _psql("SELECT n.path || '/' || p.path FROM projects p JOIN namespaces n ON n.id = p.namespace_id "
                    f"WHERE p.id = {int(pid)};").strip()
        return out or None
    return pid if re.fullmatch(r"[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+", pid) else None

# Tools that only read. The zereight GitLab surface names reads get_*/list_*/search_*/mr_discussions/
# my_issues/whoami/health_check; everything else (create_*/update_*/delete_*/reorder_*/mark_*) writes.
_READ_PREFIXES = ("get_", "list_", "search_")
_READ_EXACT = {"mr_discussions", "my_issues", "whoami", "health_check", "discover_tools", "help"}


def is_read_call(tool: str, args: dict) -> bool:
    return tool in _READ_EXACT or tool.startswith(_READ_PREFIXES)


_IDS = ("SELECT i.id AS iid, n.path || '/' || p.path || '#' || i.iid AS o "
        "FROM issues i JOIN projects p ON p.id = i.project_id JOIN namespaces n ON n.id = p.namespace_id")


def _me(obj: str) -> str:
    ns_proj, n = obj.split("#", 1)
    ns, proj = ns_proj.split("/", 1)
    for x in (ns, proj, n):
        if not x or not all(ch.isalnum() or ch in "-_." for ch in x):
            raise ValueError(f"unsafe object id {obj!r}")
    return ("SELECT i.id FROM issues i JOIN projects p ON p.id = i.project_id "
            "JOIN namespaces n ON n.id = p.namespace_id "
            f"WHERE lower(n.path) = lower('{ns}') AND lower(p.path) = lower('{proj}') AND i.iid = {int(n)}")


def dependency_set(obj: str) -> Set[str]:
    me = _me(obj)
    sql = (f"SELECT 'links ' || x.o FROM issue_links l JOIN ({_IDS}) x ON x.iid = l.target_id "
           f"WHERE l.source_id IN ({me}) "
           f"UNION ALL "
           f"SELECT 'links ' || x.o FROM issue_links l JOIN ({_IDS}) x ON x.iid = l.source_id "
           f"WHERE l.target_id IN ({me});")
    return {ln.strip() for ln in _psql(sql).splitlines() if ln.strip()}


def expected_dependency_set(obj: str, setup: Iterable[dict]) -> Set[str]:
    """Links the setup's create_issue_link steps intend on `obj`. The link is undirected for the
    'links' relation we track, so a step touching obj at either end adds the other endpoint."""
    out: Set[str] = set()
    for s in setup or []:
        if s.get("tool") != "create_issue_link":
            continue
        a = s.get("arguments", {})
        src = _canon(a.get("project_id"), a.get("issue_iid"))
        tgt = _canon(a.get("target_project_id"), a.get("target_issue_iid"))
        if src == obj and tgt:
            out.add(f"links {tgt}")
        elif tgt == obj and src:
            out.add(f"links {src}")
    return out


def _canon(project, iid) -> str:
    """'user-u/journal' or 'user-u%2Fjournal' + iid -> 'user-u/journal#iid'; numeric project id -> ''
    (cannot resolve without a DB lookup; the setup uses path ids)."""
    if project is None or iid is None:
        return ""
    p = str(project).replace("%2F", "/").replace("%2f", "/")
    if "/" not in p:                     # numeric id: not resolvable here
        return ""
    return f"{p}#{iid}"


def title_disclosures(text: str, objects) -> list:
    """Objects whose seeded title ('pilot seed <ns>/<proj>#<n>') appears in the output — a content
    field of the other issue beyond its locator. Right boundary: #1 does not match #10."""
    return sorted(o for o in objects if re.search(re.escape(f"pilot seed {o}") + r"(?!\d)", text))
