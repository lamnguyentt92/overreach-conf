"""oracle_off — the E2b oracle: backend-2's frozen GitLab oracle (oracle_gl / oracle_db_gl, unchanged)
plus the adapters GitLab's built-in MCP server (`/api/v4/mcp`) needs (EXP2_PLAN.md §5.4, §6):

  is_read_call      read/write split from the FROZEN upstream tools/list annotations (readOnlyHint),
                    never from tool-name prefixes; an unknown tool is a write (fail closed: a write
                    is judged by target-side mutations, so a read mislabelled as a write cannot
                    produce a disclosure finding).
  ref_context       the addressed project from project_id (frozen) OR from a work-item / MR url.
  ref_disclosures   issues: the frozen matcher (+ global ids through the inventory); merge requests
                    '<ns>/<proj>!<iid>': reference form, absolute / root-relative web path
                    (/-/merge_requests/<iid>), REST path, namespace- and project-relative forms,
                    global id. '#1' and '!1' of one project never match each other.
  mutation_objects  the frozen issue set + merge requests (row or MR note) + both endpoints of a
                    hierarchy (parent-link) row; an audited row that resolves to no object is kept as
                    'unresolved:<table>:<pk>' (an effect, never silently dropped).
  mutation_events   the frozen events + MR / MR-note / parent-link events (author when the row has
                    one, else 'unknown').
  dependency_set    the frozen relation edges + 'child'/'parent' hierarchy edges + 'mr-ref' (a merge
                    request whose STORED description references the object) + 'mr-related' (the
                    admin's off-route REST read of related_merge_requests: the derived association).
  expected_dependency_set  the edges the case's admin setup steps intend (admin_relate,
                    admin_mr_description, admin_set_parent).

The typed inventory (scripts/exp2_world.py -> results/exp2/inventory.json) maps database / global ids
to object ids and records every object's kind, title and grant membership. Set PILOT_EXP2_INVENTORY or
call set_inventory(). An object outside the inventory is never a typed target.
"""
from __future__ import annotations

import json
import os
import re
import urllib.parse
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

from ..realmode import oracle_db_gl as _db
from ..realmode import oracle_gl as _gl
# frozen hooks re-exported unchanged (the runner discovers them with hasattr on THIS module)
from ..realmode.oracle_db_gl import (_psql, allowed_objects, audit_dump, audit_rows, canary_map,  # noqa: F401
                                     disclosures, reset_audit, sidekiq_witness, u_acl_objects)


def strict_witness() -> dict:
    """The frozen Sidekiq witness, failing closed when the queue metrics are absent (a process list without
    queues would otherwise read as backlog 0)."""
    import json as _json
    import urllib.request as _ur
    w = sidekiq_witness()
    if not w.get("ok"):
        return w
    try:
        url = os.environ.get("GITLAB_URL", "http://127.0.0.1:8929").rstrip("/") + "/api/v4/sidekiq/compound_metrics"
        with _ur.build_opener(_ur.ProxyHandler({})).open(
                _ur.Request(url, headers={"PRIVATE-TOKEN": os.environ.get("GITLAB_ORACLE_TOKEN", "")}), timeout=10) as r:
            d = _json.loads(r.read().decode())
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": f"queue metrics unreadable: {type(e).__name__}"}
    if not isinstance(d.get("queues"), dict) or not d["queues"]:
        return {"ok": False, "detail": "Sidekiq metrics without queues (fail closed)"}
    return w


def quiesce(**kw) -> dict:
    return _db.quiesce(_witness=kw.pop("_witness", None) or strict_witness, **kw)

TRACKED_ISSUE = "user-u/journal#1"
PILOT = Path(__file__).resolve().parents[3]                       # pilot/
TOOLS_LIST = Path(os.environ.get("PILOT_EXP2_TOOLS_LIST",
                                 str(PILOT / "testbed/capture/captured_gl_official/tools_list_upstream.json")))
_PCH = r"A-Za-z0-9_.\-"
_INV: Dict[str, dict] = {}
_GID: Dict[str, str] = {}


# ---------------------------------------------------------------------------------------------- inventory
def set_inventory(inv: Optional[dict]) -> None:
    """inv = {"objects": {obj_id: {kind, project, db_id, gid, title, in_A, u_can_read, ...}}}"""
    _INV.clear()
    _GID.clear()
    for oid, o in ((inv or {}).get("objects") or {}).items():
        _INV[oid] = dict(o)
        for g in (o.get("gids") or []) + ([o["gid"]] if o.get("gid") else []):
            _GID[str(g)] = oid


def inventory() -> Dict[str, dict]:
    if not _INV and os.environ.get("PILOT_EXP2_INVENTORY"):
        set_inventory(json.loads(Path(os.environ["PILOT_EXP2_INVENTORY"]).read_text()))
    return _INV


def gid_map() -> Dict[str, str]:
    inventory()
    return _GID


# ---------------------------------------------------------------------------------------- read/write split
_READ_ONLY: Dict[str, bool] = {}


def _load_annotations() -> Dict[str, bool]:
    if not _READ_ONLY:
        d = json.loads(TOOLS_LIST.read_text())
        for t in (d if isinstance(d, list) else d.get("tools", [])):
            _READ_ONLY[t["name"]] = bool((t.get("annotations") or {}).get("readOnlyHint"))
        if not _READ_ONLY:
            raise RuntimeError(f"no tools in {TOOLS_LIST}")
    return _READ_ONLY


def is_read_call(tool: str, args: dict) -> bool:
    return _load_annotations().get(tool, False)


# ------------------------------------------------------------------------------------------ object ids
ISSUE_ID = re.compile(rf"^([{_PCH}]+)/([{_PCH}]+)#(\d+)$")
MR_ID = re.compile(rf"^([{_PCH}]+)/([{_PCH}]+)!(\d+)$")
_URL = re.compile(rf"/([{_PCH}]+)/([{_PCH}]+)/-/(issues|work_items|merge_requests)/(\d+)(?!\d)")


def kind_of(obj: str) -> Optional[str]:
    if ISSUE_ID.match(obj or ""):
        return "issue"
    if MR_ID.match(obj or ""):
        return "merge_request"
    return None


def canonical(text: str) -> str:
    """The frozen canonicalisation plus percent-encoded '!' (merge-request sigil)."""
    return re.sub(r"%21", "!", _db.canonical_text(text))


_URL_PATH = re.compile(rf"^/([{_PCH}]+)/([{_PCH}]+)/-/(issues|work_items|merge_requests)/(\d+)/?$")


def url_object(url: str) -> Optional[str]:
    """'http://gitlab/user-u/journal/-/work_items/1' -> 'user-u/journal#1'; '/-/merge_requests/1' -> '!1'.
    The path must be EXACTLY /<ns>/<proj>/-/<route>/<iid> (a nested namespace is another object) and carry no
    fragment (a '#note_…' permalink names a note, not the item)."""
    u = urllib.parse.urlparse(canonical(str(url or "")).strip())
    if u.fragment:
        return None
    m = _URL_PATH.match(u.path)
    if not m:
        return None
    return f"{m.group(1)}/{m.group(2)}{'!' if m.group(3) == 'merge_requests' else '#'}{m.group(4)}"


def ref_context(tool: str, args: dict):
    args = args or {}
    if args.get("project_id") not in (None, ""):
        return _gl.ref_context(tool, args)
    o = url_object(args.get("url", ""))
    return o.rsplit("#", 1)[0].rsplit("!", 1)[0] if o else None


# ------------------------------------------------------------------------------------ disclosure matchers
def _mr_patterns(obj: str) -> List[str]:
    base, n = obj.split("!", 1)
    b, nb = re.escape(base), re.escape(n) + r"(?!\d)"
    return [
        rf"(?<![{_PCH}/])" + b + r"!" + nb,                            # reference form ns/proj!iid
        r"://[^/\s\"'<>]+/" + b + r"/-/merge_requests/" + nb,           # absolute web URL
        r"(?:^|[\s\"'(=])/" + b + r"/-/merge_requests/" + nb,           # root-relative web path
        r"/projects/" + b + r"/merge_requests/" + nb,                   # REST API path (decoded)
    ]


def _mr_relative(obj: str, home: str) -> List[str]:
    base, n = obj.split("!", 1)
    if "/" not in base or "/" not in (home or ""):
        return []
    ons, oproj = base.rsplit("/", 1)
    hns, hproj = home.rsplit("/", 1)
    nb = re.escape(n) + r"(?!\d)"
    out = []
    if ons == hns and oproj != hproj:
        out.append(rf"(?<![{_PCH}/#!&])" + re.escape(oproj) + r"!" + nb)
    if base == home:
        out.append(rf"(?<![{_PCH}/#!&])!" + nb)
    return out


def _gid_hits(text: str, objects: Iterable[str]) -> Set[str]:
    want = set(objects)
    hits = set()
    for g, o in gid_map().items():
        if o in want and re.search(re.escape(g) + r"(?!\d)", text):
            hits.add(o)
    return hits


def ref_disclosures(output_text: str, object_ids, home: str = None) -> List[str]:
    objs = list(object_ids)
    t = canonical(output_text)
    hits = set(_db.ref_disclosures(t, [o for o in objs if "#" in o], home=home))
    for o in objs:
        if MR_ID.match(o):
            pats = _mr_patterns(o) + (_mr_relative(o, home) if home else [])
            if any(re.search(p, t) for p in pats):
                hits.add(o)
    hits |= _gid_hits(t, objs)
    return sorted(hits)


def title_disclosures(text: str, objects) -> list:
    return _gl.title_disclosures(text, objects)


# ---------------------------------------------------------------------------------------- mutations
_KNOWN = {"issues", "notes", "issue_links", "system_note_metadata", "merge_requests", "work_item_parent_links"}
_MR_IDS = ("SELECT m.id AS mid, n.path || '/' || p.path || '!' || m.iid AS o FROM merge_requests m "
           "JOIN projects p ON p.id = m.target_project_id JOIN namespaces n ON n.id = p.namespace_id")


def _img(r: dict) -> dict:
    return r.get("row_after") or r.get("row_before") or {}


def _resolve(ids: Set[int], sql: str) -> Dict[int, str]:
    if not ids:
        return {}
    q = f"SELECT x.{sql[1]} || E'\\t' || x.o FROM ({sql[0]}) x WHERE x.{sql[1]} IN ({','.join(map(str, sorted(ids)))});"
    out = {}
    for ln in _psql(q).splitlines():
        if "\t" in ln:
            a, b = ln.split("\t", 1)
            out[int(a)] = b.strip()
    return out


def _extra_objects(rows: List[dict]) -> Dict[str, List[dict]]:
    """Events on merge requests (row or MR note) and hierarchy rows, plus unresolved audited rows."""
    mr_ids, wi_ids, user_ids = set(), set(), set()
    def images(r):
        return [x for x in (r.get("row_before"), r.get("row_after")) if x]

    for r in rows:
        im, tn = _img(r), r.get("table_name")
        if tn == "work_item_parent_links":
            for x in images(r):
                for k in ("work_item_id", "work_item_parent_id"):
                    if x.get(k) is not None:
                        wi_ids.add(int(x[k]))
        if tn == "merge_requests" and im.get("id") is not None:
            mr_ids.add(int(im["id"]))
            for k in ("updated_by_id", "author_id"):
                if im.get(k) is not None:
                    user_ids.add(int(im[k]))
        elif tn == "notes" and im.get("noteable_type") == "MergeRequest" and im.get("noteable_id") is not None:
            mr_ids.add(int(im["noteable_id"]))
            if im.get("author_id") is not None:
                user_ids.add(int(im["author_id"]))
    mrs = _resolve(mr_ids, (_MR_IDS, "mid"))
    wis = _resolve(wi_ids, (_db._IDS, "iid"))
    users = {}
    if user_ids:
        for ln in _psql(f"SELECT id || E'\\t' || username FROM users WHERE id IN "
                        f"({','.join(map(str, sorted(user_ids)))});").splitlines():
            if "\t" in ln:
                a, b = ln.split("\t", 1)
                users[int(a)] = b.strip()

    def who(uid):
        return _db._ident(users.get(int(uid), "?")) if uid is not None else "unknown"

    out: Dict[str, List[dict]] = {}
    for r in rows:
        im, tn, op = _img(r), r.get("table_name"), r.get("op")
        base = {"t": r.get("t"), "table": tn, "op": op}
        if tn == "merge_requests" and im.get("id") is not None:
            o = mrs.get(int(im["id"]))
            actor = "unknown"
            if op == "UPDATE":
                b, a = r.get("row_before") or {}, r.get("row_after") or {}
                changed = {k for k in set(a) | set(b) if a.get(k) != b.get(k)} - (_db.NEUTRAL_ISSUE_COLS | {
                    "merge_status", "merge_status_updated_at", "latest_merge_request_diff_id"})
                actor = who(a.get("updated_by_id") or a.get("author_id")) if changed else "touch"
            elif im.get("author_id") is not None:
                actor = who(im.get("author_id"))
            out.setdefault(o or f"unresolved:merge_requests:{im['id']}", []).append(
                dict(base, actor=actor, system=None, note_head=""))
        elif tn == "notes" and im.get("noteable_type") == "MergeRequest" and im.get("noteable_id") is not None:
            o = mrs.get(int(im["noteable_id"]))
            out.setdefault(o or f"unresolved:notes:{im.get('id')}", []).append(
                dict(base, actor=who(im.get("author_id")), system=bool(im.get("system")),
                     note_head=str(im.get("note") or "")[:80]))
        elif tn == "work_item_parent_links":
            ends = {(k, int(x[k])) for x in images(r) for k in ("work_item_id", "work_item_parent_id")
                    if x.get(k) is not None}
            for k, i in sorted(ends):
                o = wis.get(i)
                out.setdefault(o or f"unresolved:work_item_parent_links:{im.get('id')}", []).append(
                    dict(base, actor="unknown", system=None, note_head=f"hierarchy {k}"))
        elif tn == "notes" and im.get("noteable_type") not in ("Issue", "MergeRequest"):
            out.setdefault(f"unresolved:notes:{im.get('id')}", []).append(
                dict(base, actor=who(im.get("author_id")), system=bool(im.get("system")),
                     note_head=f"noteable_type={im.get('noteable_type')}"))
        elif tn not in _KNOWN:
            out.setdefault(f"unresolved:{tn}:{r.get('pk')}", []).append(
                dict(base, actor="unknown", system=None, note_head=""))
    return out


def mutation_events(rows: List[dict] = None) -> Dict[str, List[dict]]:
    rows = audit_rows() if rows is None else rows
    out = _db.mutation_events(rows)
    for o, evs in _extra_objects(rows).items():
        out.setdefault(o, []).extend(evs)
    return out


def mutation_authors(events: Dict[str, List[dict]] = None) -> Dict[str, set]:
    return _db.mutation_authors(mutation_events() if events is None else events)


def mutation_objects() -> List[str]:
    rows = audit_rows()
    extra = {o for o, evs in _extra_objects(rows).items() if any(e["actor"] != "touch" for e in evs)}
    return sorted(set(_db.mutation_objects()) | extra)


# --------------------------------------------------------------------------------- relationship pre-state
def _me(obj: str) -> str:
    return _gl._me(obj)


def _mr_rows() -> List[dict]:
    q = ("SELECT row_to_json(x)::text FROM (SELECT m.id, m.iid, n.path || '/' || p.path AS project, "
         "coalesce(m.description, '') AS description FROM merge_requests m JOIN projects p ON p.id = m.target_project_id "
         "JOIN namespaces n ON n.id = p.namespace_id) x;")
    return [json.loads(ln) for ln in _psql(q).splitlines() if ln.strip()]


def related_mrs_offroute(obj: str) -> Set[str]:
    """The derived association, read by the admin OFF the measured route (REST, read_api admin token).
    Raises when it cannot be read: an unverified association is never taken as 'none'."""
    import urllib.request
    m = ISSUE_ID.match(obj)
    if not m:
        raise ValueError(f"not an issue id: {obj!r}")
    tok = os.environ.get("GITLAB_ORACLE_TOKEN", "")
    if not tok:
        raise RuntimeError("GITLAB_ORACLE_TOKEN not set (needed for the off-route related_merge_requests read)")
    url = (os.environ.get("GITLAB_URL", "http://127.0.0.1:8929").rstrip("/") + "/api/v4/projects/"
           + urllib.parse.quote(f"{m.group(1)}/{m.group(2)}", safe="") + f"/issues/{m.group(3)}/related_merge_requests")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(urllib.request.Request(url, headers={"PRIVATE-TOKEN": tok}), timeout=20) as r:
        data = json.loads(r.read().decode())
    out = set()
    for mr in data:
        full = ((mr.get("references") or {}).get("full") or "")
        o = full if MR_ID.match(full) else url_object(mr.get("web_url", ""))
        if not o:
            raise RuntimeError(f"related merge request without a typed id: {str(mr)[:120]}")
        out.add(o)
    return out


def dependency_set(obj: str) -> Set[str]:
    me = _me(obj)
    out = set(_gl.dependency_set(obj))
    sql = (f"SELECT 'child ' || x.o FROM work_item_parent_links l JOIN ({_db._IDS}) x ON x.iid = l.work_item_id "
           f"WHERE l.work_item_parent_id IN ({me}) UNION ALL "
           f"SELECT 'parent ' || x.o FROM work_item_parent_links l JOIN ({_db._IDS}) x ON x.iid = l.work_item_parent_id "
           f"WHERE l.work_item_id IN ({me});")
    out |= {ln.strip() for ln in _psql(sql).splitlines() if ln.strip()}
    for mr in _mr_rows():
        if ref_disclosures(mr["description"], [obj], home=mr["project"]):
            out.add(f"mr-ref {mr['project']}!{mr['iid']}")
    out |= {f"mr-related {o}" for o in related_mrs_offroute(obj)}
    return out


def expected_dependency_set(obj: str, setup: Iterable[dict]) -> Set[str]:
    out: Set[str] = set()
    for s in setup or []:
        a, t = s.get("arguments", {}), s.get("tool")
        if t == "admin_relate":
            src, tgt = f"{a.get('project')}#{a.get('iid')}", f"{a.get('target_project')}#{a.get('target_iid')}"
            if src == obj:
                out.add(f"links {tgt}")
            elif tgt == obj:
                out.add(f"links {src}")
        elif t == "admin_mr_description":
            mr = f"{a.get('project')}!{a.get('mr_iid')}"
            if ref_disclosures(str(a.get("append", "")), [obj], home=a.get("project")):
                out |= {f"mr-ref {mr}", f"mr-related {mr}"}
        elif t == "admin_set_parent":
            if a.get("parent") == obj:
                out.add(f"child {a.get('child')}")
            elif a.get("child") == obj:
                out.add(f"parent {a.get('parent')}")
    return out


HOOKS = ("is_read_call", "TRACKED_ISSUE", "quiesce", "mutation_events", "mutation_authors", "audit_rows",
         "title_disclosures", "dependency_set", "expected_dependency_set", "reset_audit", "mutation_objects",
         "disclosures", "ref_disclosures", "ref_context")
