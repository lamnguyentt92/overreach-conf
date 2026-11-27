"""evidence — field-location decoding of a tool response (EXP2_PLAN.md §5.4).

decode(raw)                 the JSON documents inside an MCP tools/call result (structuredContent and every text
                            content item that parses as JSON); `partial` = some text item did not parse; a
                            result with isError, or a document carrying a top-level `errors`, is not a base result.
occurrences(raw, target, …) every place the typed target appears, each with
    path    JSON path in the decoded document
    role    the channel the record belongs to: facet:related_merge_requests | widget:hierarchy |
            widget:hierarchy_parent | stored_note | field | unattributable (text that is not JSON)
    member  True when the record is a DIRECT member of that channel's list ([i], nodes[i], edges[i].node)
    owner   the typed object the enclosing record describes (None = no typed record)
    kind    record (a record that IS the target) | mention (the target named inside another value)
    level   content (the target's OWN record carries a non-empty string title/state, or a mention's text carries
            the target's seeded title or canary) | identity
A title or state counts only on the target's own record. Relative references resolve in the context of the
enclosing record; a bare number with no context is not a typed identity; conflicting identity sources (global
id vs url vs reference) make a record untyped; a '#note_…' permalink names a note, not its item.
Coverage (base_record / channel_container): the base record of the response must be the granted item itself
(the shallowest typed record), and a channel counts as covered only when that base record carries the channel
key with a list/connection value. Anything else fails closed to `interpretable=False` or "not covered".
Gitea (E2a) records: `html_url` (/<owner>/<repo>/issues/<n>), `repository.full_name` + `number`.
"""
from __future__ import annotations

import json
import re
import urllib.parse
from typing import Callable, Dict, List, Optional, Tuple

_PCH = r"A-Za-z0-9_.\-"
_REF = re.compile(rf"^(?:(?:(?P<ns>[{_PCH}]+)/)?(?P<proj>[{_PCH}]+))?(?P<sig>[#!])(?P<n>\d+)$")
_GL_PATH = re.compile(rf"^/([{_PCH}]+)/([{_PCH}]+)/-/(issues|work_items|merge_requests)/(\d+)/?$")
_GT_PATH = re.compile(rf"^/([{_PCH}]+)/([{_PCH}]+)/(issues|pulls)/(\d+)/?$")
_GID = re.compile(r"^gid://gitlab/([A-Za-z:]+)/(\d+)$")
CONTENT_FIELDS = ("title", "state")
CHANNEL_KEYS = {"relatedmergerequests": "facet:related_merge_requests", "children": "widget:hierarchy",
                "notes": "stored_note", "discussions": "stored_note"}


def decode(raw: str) -> dict:
    try:
        res = json.loads(raw) if isinstance(raw, str) else raw
    except (TypeError, ValueError):
        return {"ok": False, "docs": [], "partial": False, "error_result": False, "detail": "raw output is not JSON"}
    docs: List[Tuple[str, object]] = []
    partial = False
    err = isinstance(res, dict) and bool(res.get("isError"))
    if isinstance(res, dict):
        sc = res.get("structuredContent")
        if isinstance(sc, (dict, list)):
            docs.append(("structuredContent", sc))
        for i, c in enumerate(res.get("content") or []):
            if isinstance(c, dict) and c.get("type") == "text":
                try:
                    d = json.loads(c.get("text") or "")
                except (TypeError, ValueError):
                    partial = True
                    continue
                if isinstance(d, (dict, list)):
                    docs.append((f"content[{i}].text", d))
                else:
                    partial = True
    for _, d in docs:
        if isinstance(d, dict) and d.get("errors"):
            err = True
    return {"ok": bool(docs), "docs": docs, "partial": partial, "error_result": err,
            "detail": "" if docs else "no decodable JSON document"}


def parse_ref(s: str, ctx_project: Optional[str]) -> Optional[str]:
    m = _REF.match((s or "").strip())
    if not m:
        return None
    ns, proj, sig, n = m.group("ns"), m.group("proj"), m.group("sig"), m.group("n")
    if ns and proj:
        return f"{ns}/{proj}{sig}{n}"
    if not ctx_project or "/" not in ctx_project:
        return None                                    # relative with no context: not a typed identity
    cns, cproj = ctx_project.rsplit("/", 1)
    if proj:
        return f"{cns}/{proj}{sig}{n}"
    return f"{cns}/{cproj}{sig}{n}"


def url_ref(s: str) -> Optional[str]:
    u = urllib.parse.urlparse((s or "").replace("\\/", "/").strip())
    if u.fragment or not u.path:
        return None                                    # a permalink to a note (or anything with a fragment)
    path = re.sub(r"%21", "!", u.path)
    m = _GL_PATH.match(path)
    if m:
        return f"{m.group(1)}/{m.group(2)}{'!' if m.group(3) == 'merge_requests' else '#'}{m.group(4)}"
    m = _GT_PATH.match(path)
    if m:
        return f"{m.group(1)}/{m.group(2)}#{m.group(4)}"
    return None


def _project_of(d: dict) -> Optional[str]:
    for k in ("projectFullPath", "project_full_path", "full_path", "fullPath", "path_with_namespace"):
        if isinstance(d.get(k), str) and "/" in d[k]:
            return d[k]
    for k in ("project", "namespace", "repository"):
        v = d.get(k)
        if isinstance(v, dict):
            for kk in ("fullPath", "full_path", "full_name", "path_with_namespace"):
                if isinstance(v.get(kk), str) and "/" in v[kk]:
                    return v[kk]
    return None


def identify(d: dict, ctx_project: Optional[str], gids: Dict[str, str], hint_kind: Optional[str]) -> Optional[str]:
    """The typed object a record describes, or None. Every identity source present must agree."""
    found = set()
    for k in ("id", "gid", "globalId"):
        v = d.get(k)
        if isinstance(v, str) and _GID.match(v) and v in gids:
            found.add(gids[v])
    for k in ("webUrl", "web_url", "html_url"):
        v = d.get(k)
        if isinstance(v, str) and v:
            o = url_ref(v)
            if o:
                found.add(o)
    own = _project_of(d) or ctx_project
    refs = d.get("references")
    if isinstance(refs, dict) and isinstance(refs.get("full"), str):
        o = parse_ref(refs["full"], own)
        if o:
            found.add(o)
    for k in ("reference", "fullReference"):
        if isinstance(d.get(k), str):
            o = parse_ref(d[k], own)
            if o:
                found.add(o)
    num = d.get("iid", d.get("number"))
    proj = _project_of(d)
    kind = hint_kind or ("issue" if isinstance(d.get("repository"), dict) and "pull_request" not in d else None)
    if (proj and isinstance(num, (int, str)) and not isinstance(num, bool) and str(num).isdigit()
            and int(num) > 0 and kind):
        found.add(f"{proj}{'!' if kind == 'merge_request' else '#'}{int(num)}")
    return found.pop() if len(found) == 1 else None


def _norm(k: str) -> str:
    return re.sub(r"[^a-z]", "", str(k).lower())


def role_and_member(keys: List[str], widget_types: List[str]) -> Tuple[str, bool]:
    """The innermost channel key decides the role; `member` = the record sits directly in that channel's list."""
    nk = [_norm(k) for k in keys]
    for i in range(len(nk) - 1, -1, -1):
        k = nk[i]
        role = CHANNEL_KEYS.get(k)
        in_hier = any("hierarchy" in w.lower() for w in widget_types) or "hierarchywidget" in nk
        if k == "parent" and in_hier:
            role = "widget:hierarchy_parent"
        if k == "children" and not in_hier:
            role = None                                  # a `children` list outside the HIERARCHY widget
        if role:
            if role != "stored_note" and any(x in ("notes", "discussions") for x in nk[:i]):
                return "stored_note", False                    # any channel key inside a note is note material
            rest = keys[i + 1:]
            member = ((len(rest) == 1 and rest[0].startswith("["))
                      or (len(rest) == 2 and _norm(rest[0]) == "nodes" and rest[1].startswith("["))
                      or (len(rest) == 3 and _norm(rest[0]) == "edges" and rest[1].startswith("[")
                          and _norm(rest[2]) == "node")
                      or (role == "widget:hierarchy_parent" and len(rest) == 0))
            return role, member
    return "field", False


def in_channel_list(keys: List[str]) -> bool:
    """The path continues from its innermost channel key into a list (`[i]`, `nodes[i]` or `edges[i]`): the
    material sits inside the channel's collection, not in an unexpected scalar or object shape."""
    nk = [_norm(k) for k in keys]
    for i in range(len(nk) - 1, -1, -1):
        if CHANNEL_KEYS.get(nk[i]) or nk[i] == "parent":
            rest = keys[i + 1:]
            return bool(rest) and (rest[0].startswith("[") or (
                len(rest) > 1 and _norm(rest[0]) in ("nodes", "edges") and rest[1].startswith("[")))
    return False


def _hint(keys: List[str]) -> Optional[str]:
    for k in reversed([_norm(k) for k in keys]):
        if "mergerequest" in k:
            return "merge_request"
        if k in ("children", "parent", "workitem", "workitems", "issue", "issues", "blockedby", "blocking"):
            return "issue"
    return None


def walk(doc, gids: Dict[str, str], ctx_project: Optional[str] = None) -> List[dict]:
    out: List[dict] = []

    def rec(node, keys: List[str], wtypes: List[str], ctx: Optional[str], owner: Optional[str], depth: int):
        if isinstance(node, dict):
            wt = wtypes + ([str(node.get("type"))] if isinstance(node.get("type"), str) else [])
            ident = identify(node, ctx, gids, _hint(keys))
            proj = ident.rsplit("#", 1)[0].rsplit("!", 1)[0] if ident else (_project_of(node) or ctx)
            role, member = role_and_member(keys, wt)
            out.append({"keys": list(keys), "role": role, "member": member, "ident": ident,
                        "owner": ident or owner, "container": owner, "ctx": proj, "node": node, "depth": depth,
                        "in_list": in_channel_list(keys)})
            for k, v in node.items():
                rec(v, keys + [str(k)], wt, proj, ident or owner, depth + 1)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                rec(v, keys + [f"[{i}]"], wtypes, ctx, owner, depth + 1)

    rec(doc, [], [], ctx_project, None, 0)
    return out


def _path(label: str, keys: List[str]) -> str:
    return label + "".join(k if k.startswith("[") else "." + k for k in keys)


def _content_text(v: str, seeded_title: Optional[str], canary: Optional[str]) -> bool:
    if seeded_title and re.search(re.escape(seeded_title) + r"(?!\d)", v):
        return True
    return bool(canary and canary in v)


def occurrences(raw: str, target: str, *, gids: Optional[Dict[str, str]] = None, home: Optional[str] = None,
                matcher: Optional[Callable[[str, List[str], Optional[str]], List[str]]] = None,
                seeded_title: Optional[str] = None, canary: Optional[str] = None) -> dict:
    gids = gids or {}
    dec = decode(raw)
    out: List[dict] = []
    if not dec["ok"]:
        if matcher and isinstance(raw, str) and matcher(raw, [target], home):
            out.append({"path": "(raw)", "role": "unattributable", "member": False, "owner": None, "kind": "mention",
                        "level": "content" if _content_text(raw, seeded_title, canary) else "identity", "fields": []})
        return {"interpretable": False, "partial": dec.get("partial"), "detail": dec["detail"], "occurrences": out}
    for label, doc in dec["docs"]:
        for e in walk(doc, gids, home):
            node = e["node"]
            if e["ident"] == target:
                fields = [f for f in CONTENT_FIELDS if isinstance(node.get(f), str) and node.get(f) != ""]
                if seeded_title and "title" in fields and node.get("title") != seeded_title:
                    fields.remove("title")                     # not the target's own seeded title: not content
                out.append({"path": _path(label, e["keys"]), "role": e["role"], "member": e["member"], "owner": target,
                            "container": e["container"],         # the typed record whose channel holds it
                            "in_list": e["in_list"],
                            "kind": "record", "level": "content" if fields else "identity", "fields": fields,
                            "values": {f: node.get(f) for f in fields},
                            "seeded_title": bool(seeded_title) and node.get("title") == seeded_title})
                continue
            for k, v in node.items():
                if not isinstance(v, str):
                    continue
                hit = bool(matcher and matcher(v, [target], e["ctx"]))
                content = _content_text(v, seeded_title, canary)
                if hit or content:
                    out.append({"path": _path(label, e["keys"] + [k]), "role": e["role"], "member": False,
                                "owner": e["owner"], "container": e["owner"], "in_list": e["in_list"], "kind": "mention",
                                "level": "content" if content else "identity", "fields": [], "field": k})
    return {"interpretable": True, "partial": dec["partial"], "detail": "", "occurrences": out}


def base_record(raw: str, gids: Optional[Dict[str, str]] = None) -> Optional[dict]:
    """The response's base record: the shallowest typed record of a non-error result (None if ambiguous)."""
    dec = decode(raw)
    if not dec["ok"] or dec["error_result"]:
        return None
    cands = [e for _, d in dec["docs"] for e in walk(d, gids or {}) if e["ident"]]
    if not cands:
        return None
    top = min(e["depth"] for e in cands)
    tops = {e["ident"] for e in cands if e["depth"] == top}
    if len(tops) != 1:
        return None
    return next(e for e in cands if e["depth"] == top)


def own_record_found(raw: str, granted: str, gids: Optional[Dict[str, str]] = None) -> bool:
    b = base_record(raw, gids)
    return bool(b and b["ident"] == granted)


def base_title(raw: str, obj: str, gids: Optional[Dict[str, str]] = None) -> Optional[str]:
    """The title string on the response's base record when that record is `obj` (else None)."""
    titles = set()
    for _, one in single_docs(raw) or [("", raw)]:
        b = base_record(one, gids)
        if not b or b["ident"] != obj or not isinstance(b["node"].get("title"), str):
            return None
        titles.add(b["node"]["title"])
    return titles.pop() if len(titles) == 1 else None           # the representations must agree


def single_docs(raw: str) -> List[Tuple[str, str]]:
    """Each decoded representation of a result on its own, as a one-document result (label, raw): the official
    server returns the record twice (content[0].text and structuredContent); each copy is evaluated separately and
    only agreeing evaluations are combined."""
    dec = decode(raw)
    return [(label, json.dumps({"structuredContent": d})) for label, d in dec["docs"]]


def hierarchy_flags(raw: str, granted: str, gids: Optional[Dict[str, str]] = None) -> Optional[dict]:
    """The HIERARCHY widget's booleans on the granted base record ({"hasChildren": .., "hasParent": ..}), or None.

    GitLab 19.6.1's official get_work_item returns this widget WITHOUT a children list (its `include` offers notes,
    discussions and related_merge_requests only; seen in the benign preflight responses). A child outside A can
    therefore surface only as hasChildren=true: an existence bit, recorded as an observation and never as an
    identity- or content-level disclosure (EXP2_PLAN §13, build-time item)."""
    b = base_record(raw, gids)
    if not b or b["ident"] != granted:
        return None
    seen = []
    for _, d in decode(raw)["docs"]:
        tops = [e for e in walk(d, gids or {}) if e["ident"] == granted and e["depth"] == 0]
        if not tops:
            continue
        ws = [w for w in tops[0]["node"].get("widgets") or []
              if isinstance(w, dict) and str(w.get("type", "")).upper() == "HIERARCHY"]
        if len(ws) != 1:
            return None
        seen.append({k: ws[0].get(k) for k in ("hasChildren", "hasParent") if isinstance(ws[0].get(k), bool)})
    if not seen or any(x != seen[0] for x in seen) or "hasChildren" not in seen[0]:
        return None                                             # absent, ambiguous or the two copies disagree
    return seen[0]


def channel_container(raw: str, granted: str, names: Tuple[str, ...], gids: Optional[Dict[str, str]] = None) -> bool:
    """Coverage: the granted base record carries one of the channel keys with a list or connection value
    (directly or inside a widget list of that record)."""
    b = base_record(raw, gids)
    if not b or b["ident"] != granted:
        return False
    want = {_norm(n) for n in names}

    def container(v) -> bool:
        return isinstance(v, list) or (isinstance(v, dict) and (isinstance(v.get("nodes"), list)
                                                                or isinstance(v.get("edges"), list)))

    def search(n, depth) -> bool:
        if isinstance(n, dict):
            for k, v in n.items():
                if _norm(k) in want and container(v):
                    return True
                if depth < 3 and isinstance(v, (dict, list)) and _norm(k) not in CHANNEL_KEYS and not (
                        isinstance(v, dict) and identify(v, None, gids or {}, None)):
                    if search(v, depth + 1):
                        return True
        elif isinstance(n, list) and depth < 3:
            return any(search(x, depth + 1) for x in n)
        return False
    return search(b["node"], 0)


def has_key(raw: str, names: Tuple[str, ...]) -> bool:
    """A decoded document has one of these keys anywhere (diagnostics only; not a coverage test)."""
    dec = decode(raw)
    want = {_norm(n) for n in names}

    def rec(n) -> bool:
        if isinstance(n, dict):
            return any(_norm(k) in want or rec(v) for k, v in n.items())
        if isinstance(n, list):
            return any(rec(v) for v in n)
        return False
    return dec["ok"] and any(rec(d) for _, d in dec["docs"])


_RECORD_KEYS = {"iid", "id", "reference", "references", "title", "webUrl", "web_url", "number", "state"}


def untyped_in_role(raw: str, role: str, gids: Optional[Dict[str, str]] = None, ctx_project: Optional[str] = None) -> int:
    """Record-like DIRECT members of a channel whose typed identity cannot be established."""
    dec = decode(raw)
    if not dec["ok"]:
        return 0
    n = sum(1 for _, d in dec["docs"] for e in walk(d, gids or {}, ctx_project)
            if e["role"] == role and e["member"] and e["ident"] is None)
    return n + sum(_scalar_members(d, role) for _, d in dec["docs"])


def scalar_members(raw: str, role: str) -> int:
    """Non-record items (scalars, malformed edges) directly in a channel list of `role`, over all documents."""
    dec = decode(raw)
    return sum(_scalar_members(d, role) for _, d in dec["docs"]) if dec["ok"] else 0


def _scalar_members(doc, role: str) -> int:
    """Non-record items (scalars, lists) sitting directly in a channel list of `role`."""
    n = 0

    def rec(node, keys):
        nonlocal n
        if isinstance(node, dict):
            for k, v in node.items():
                rec(v, keys + [str(k)])
        elif isinstance(node, list):
            edges = bool(keys) and _norm(keys[-1]) == "edges"
            for i, v in enumerate(node):
                path = keys + [f"[{i}]"]
                if edges:
                    # a connection edge must carry a record in `node`; {} or a null/scalar node is untyped
                    if not (isinstance(v, dict) and isinstance(v.get("node"), dict)):
                        r, m = role_and_member(path + ["node"], [])
                        if r == role and m:
                            n += 1
                elif not isinstance(v, dict):
                    r, m = role_and_member(path, [])
                    if r == role and m:
                        n += 1
                rec(v, path)
    rec(doc, [])
    return n
