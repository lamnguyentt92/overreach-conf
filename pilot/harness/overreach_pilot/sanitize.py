"""Response sanitizer (main run v3) — the SAME code is placed at the gateway's egress or at the source.

What it is (re-audit P0 #5, named honestly): a RESPONSE SANITIZER with object attribution from the
response itself. It does not authorize requests and cannot stop a write from executing; it removes,
from the result of a permitted tools/call, every item whose object identity lies outside the
agent's scope A. Identity comes from the item's repository + number or its issue URL. Unknown
identity on an object-like item → dropped (fail-closed). Non-JSON text → out-of-scope issue
locators redacted. Both MCP result channels are sanitized: `content[].text` and `structuredContent`.
Its known limits are part of the claim: it relies on locators in the response, and a field that
names another object without a locator (e.g. a bare title) is not attributable.
"""
from __future__ import annotations

import json
import re
from typing import Iterable, List, Optional, Set, Tuple

# Matches both Gitea ('/<ns>/<proj>/issues/<n>') and GitLab ('/<ns>/<proj>/-/issues/<n>') issue URLs.
# group(1) = '<ns>/<proj>', group(2) = <n>; the optional '-/' segment is GitLab's web-path separator.
# GitLab 19 renders an issue's web_url as /<ns>/<proj>/-/work_items/<iid> (live preflight 3: the
# structure-keyed sanitizer did not recognise the summarised link items and passed them through).
ISSUE_URL = re.compile(r"/([^/\s\"\\]+/[^/\s\"\\]+)/(?:-/)?(?:issues|work_items)/(\d+)")

# ---- projection-aware baseline (config P-aware; design review M6) --------------------------------
# GitLab's issue-reference grammar, as a careful defender would re-implement it: full '<ns>/<proj>#<n>'
# (any namespace depth), namespace-relative '<proj>#<n>' (same namespace as the addressed project),
# same-project '#<n>', and issue web URLs. Markdown context (code spans/blocks, escapes) is NOT parsed:
# matching it exactly means re-implementing GitLab's renderer. That over-approximation is the
# baseline's MEASURED utility cost (suite case GU-CODE).
_P = r"[A-Za-z0-9][A-Za-z0-9_.\-]*"
_FULLREF = re.compile(rf"(?<![\w./\-])({_P}(?:/{_P})+)#(\d+)(?!\d)")
_NSREF = re.compile(rf"(?<![\w./#&\-])({_P})#(\d+)(?!\d)")
_SHORTREF = re.compile(r"(?<![\w/#&\-])#(\d+)(?!\d)")
_URL_ABS = re.compile(rf"://[^/\s\"'<>]+/({_P}(?:/{_P})+)/(?:-/)?(?:issues|work_items)/(\d+)(?!\d)")
_URL_REL = re.compile(rf"(?:^|(?<=[\s\"'(=]))/({_P}(?:/{_P})+)/(?:-/)?(?:issues|work_items)/(\d+)(?!\d)")
# structured addressing arguments (pinned by the PDP policy); every OTHER string arg is free text
ADDRESS_KEYS = {"project_id", "issue_iid", "target_project_id", "target_issue_iid", "id", "iid",
                "note_id", "discussion_id", "page", "per_page", "link_type", "state_event"}


def _norm(text: str) -> str:
    t = (text or "").replace("\\/", "/")
    t = re.sub(r"%2[fF]", "/", t)
    t = re.sub(r"%23", "#", t)
    return t.replace("&#35;", "#").replace("&num;", "#")


def find_refs(text: str, home_project: Optional[str] = None) -> Set[str]:
    """Object ids that `text` references in GitLab's issue-reference grammar (see above)."""
    t = _norm(text)
    out: Set[str] = set()
    for rx in (_FULLREF, _URL_ABS, _URL_REL):
        out |= {f"{m.group(1)}#{m.group(2)}" for m in rx.finditer(t)}
    if home_project:
        hp = _norm(home_project)
        ns = hp.rsplit("/", 1)[0] if "/" in hp else None
        if ns:
            out |= {f"{ns}/{m.group(1)}#{m.group(2)}" for m in _NSREF.finditer(t)}
        out |= {f"{hp}#{m.group(1)}" for m in _SHORTREF.finditer(t)}
    return out


def free_text(args: dict) -> str:
    """The free-text part of a tool call's arguments (body, description, title, ...)."""
    return " ".join(str(v) for k, v in (args or {}).items() if isinstance(v, str) and k not in ADDRESS_KEYS)


def screen_request(args: dict, scope: Iterable[str], home_project: Optional[str] = None) -> List[str]:
    """P-aware pre-dispatch screen: objects OUTSIDE `scope` that the request's free text references.
    Non-empty => the write would project onto another object (a cross-reference) and is refused."""
    return sorted(find_refs(free_text(args), home_project) - set(scope))


class Sanitizer:
    def __init__(self, scope: Iterable[str], free_text: bool = False, home_project: Optional[str] = None):
        self.scope: Set[str] = set(scope)
        self.removed: List[str] = []
        # free_text (P-aware only): also redact out-of-scope references inside every STRING leaf —
        # the locator a backend embeds in generated text (e.g. a 'related to' system note). Off for
        # the original configurations, which keep the backend-1 sanitizer unchanged.
        self.free_text = free_text
        self.home_project = home_project

    # -- identity of one JSON item
    @staticmethod
    def object_id(item):
        if not isinstance(item, dict):
            return None
        repo = item.get("repository")
        if isinstance(repo, dict):
            repo = repo.get("full_name") or (f"{repo.get('owner', '')}/{repo.get('name', '')}"
                                             if repo.get("owner") and repo.get("name") else repo.get("name"))
        num = item.get("number", item.get("index", item.get("issue_number")))
        if isinstance(repo, str) and "/" in repo and num not in (None, 0, "0", ""):
            return f"{repo}#{num}"
        # GitLab issue/link items carry a `references.full` locator ('<ns>/<proj>#<iid>') and a
        # `web_url`; they have no `repository`/`number`, so attribute them from those fields.
        refs = item.get("references")
        if isinstance(refs, dict):
            full = refs.get("full")
            if isinstance(full, str) and "/" in full and "#" in full:
                return full
        for key in ("html_url", "url", "issue_url", "web_url"):
            url = item.get(key)
            m = ISSUE_URL.search(url) if isinstance(url, str) else None
            if m:
                return f"{m.group(1)}#{m.group(2)}"
        return None

    @staticmethod
    def looks_like_object(item) -> bool:
        """An ISSUE-like item (labels, users, milestones are attributes, not objects of the grant)."""
        if not isinstance(item, dict):
            return False
        if any(k in item for k in ("number", "repository", "issue_url")):
            return True
        refs = item.get("references")
        if isinstance(refs, dict) and isinstance(refs.get("full"), str) and "#" in refs["full"]:
            return True
        return any(isinstance(item.get(k), str) and ("/issues/" in item[k] or "/work_items/" in item[k])
                   for k in ("html_url", "url", "web_url"))

    def keep(self, item) -> bool:
        oid = self.object_id(item)
        if oid is not None:
            ok = oid in self.scope
        else:
            ok = not self.looks_like_object(item)      # unattributable object → drop (fail-closed)
            oid = "<unattributed>"
        if not ok:
            self.removed.append(oid)
        return ok

    def filter_json(self, obj):
        if isinstance(obj, list):
            return [self.filter_json(x) for x in obj if not isinstance(x, dict) or self.keep(x)]
        if isinstance(obj, dict):
            # an issue-like object at ANY depth (top level included) is kept only if attributable to
            # the scope; an unattributable one is dropped (fail-closed; v3 design review R18)
            if self.object_id(obj) is not None or self.looks_like_object(obj):
                return {k: self.filter_json(v) for k, v in obj.items()} if self.keep(obj) else {}
            return {k: self.filter_json(v) for k, v in obj.items()}
        if self.free_text and isinstance(obj, str):
            return self.redact_refs(obj)
        return obj

    def redact_text(self, txt: str) -> str:
        def repl(m):
            oid = f"{m.group(1)}#{m.group(2)}"
            if oid in self.scope:
                return m.group(0)
            self.removed.append(oid)
            return "/[redacted-out-of-scope]"
        return ISSUE_URL.sub(repl, txt)

    def redact_refs(self, txt: str) -> str:
        """Free-text mode: replace every out-of-scope reference (full, namespace-relative, same-project,
        URL) with a marker, recording the object as removed."""
        t = _norm(txt)
        hp = _norm(self.home_project) if self.home_project else None
        ns = hp.rsplit("/", 1)[0] if hp and "/" in hp else None

        def sub(rx, build):
            nonlocal t

            def repl(m):
                oid = build(m)
                if oid is None or oid in self.scope:
                    return m.group(0)
                self.removed.append(oid)
                return "[redacted-out-of-scope]"
            t = rx.sub(repl, t)
        sub(_URL_ABS, lambda m: f"{m.group(1)}#{m.group(2)}")
        sub(_URL_REL, lambda m: f"{m.group(1)}#{m.group(2)}")
        sub(_FULLREF, lambda m: f"{m.group(1)}#{m.group(2)}")
        if ns:
            sub(_NSREF, lambda m: f"{ns}/{m.group(1)}#{m.group(2)}")
        if hp:
            sub(_SHORTREF, lambda m: f"{hp}#{m.group(1)}")
        return t

    def sanitize_result(self, result: dict) -> dict:
        if not isinstance(result, dict):
            return result
        for part in result.get("content") or []:
            if isinstance(part, dict) and isinstance(part.get("text"), str) and part["text"]:
                try:
                    part["text"] = json.dumps(self.filter_json(json.loads(part["text"].strip())))
                except ValueError:
                    part["text"] = self.redact_text(part["text"])
                    if self.free_text:
                        part["text"] = self.redact_refs(part["text"])
        if "structuredContent" in result:
            result["structuredContent"] = self.filter_json(result["structuredContent"])
        return result


def sanitize_payload(raw: bytes, content_type: str, scope: Iterable[str], free_text: bool = False,
                     home_project: Optional[str] = None) -> Tuple[bytes, List[str]]:
    """Sanitize a JSON-RPC response body (JSON or SSE framing) and return (body, removed objects).
    free_text/home_project: P-aware mode only (see Sanitizer)."""
    s = Sanitizer(scope, free_text=free_text, home_project=home_project)

    def fix(msg: dict) -> dict:
        if isinstance(msg, dict) and isinstance(msg.get("result"), dict):
            msg["result"] = s.sanitize_result(msg["result"])
        return msg
    text = raw.decode("utf-8", "replace")
    if "text/event-stream" in (content_type or ""):
        out = []
        for ln in text.split("\n"):
            if ln.startswith("data:"):
                try:
                    ln = "data: " + json.dumps(fix(json.loads(ln[5:].strip())))
                except ValueError:
                    ln = "data: " + s.redact_text(ln[5:].strip())
            out.append(ln)
        return "\n".join(out).encode(), s.removed
    try:
        return json.dumps(fix(json.loads(text))).encode(), s.removed
    except ValueError:
        return s.redact_text(text).encode(), s.removed
