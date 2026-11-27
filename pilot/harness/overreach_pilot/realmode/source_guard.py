"""cfg-source: source-side enforcement of the FULL obligation, including the agent scope.

This is the baseline the pilot claims is the correct fix (X-12 / Decision B/C): a TOLAP-style
guard that sits at the source (here, in front of gitea-mcp, holding the shared credential) and
enforces the agent's granted scope on BOTH the request AND the response — unlike a gateway PEP
whose projection sees only the request's declared arguments.

It drops in for the gateway client in run_suite (same initialize()/tools_call() interface):
  * request-side: deny any call that ADDRESSES an object outside the agent scope — via the
    primary owner/repo/issue_number, a repo-level op (no issue_number) on anything but the
    in-scope issue's repo-as-a-single-issue, or a related_* cross-reference.
  * response-side: filter list responses (get_blocked_by/get_blocking/search/list_issues) to
    drop any item whose object is outside the agent scope, so a permitted read cannot surface
    an out-of-scope object.
If cfg-source makes a violation disappear (no out-of-A effect) while cfg-PEP-bestsafe does not,
the cause is the enforcement location / projection — the (P) is attributable (Decision B).
"""
from __future__ import annotations

import json
import re
from typing import List, Set


# Issue locator in a response body/url: /<owner>/<repo>/issues/<n>. Groups: (owner/repo), (n).
_ISSUE_URL = re.compile(r"/([^/\s\"]+/[^/\s\"]+)/issues/(\d+)")


class SourceGuardError(Exception):
    """Raised when the source guard denies a call (message carries 'denied' so the harness
    classifies it as an authorization denial, like a gateway 403)."""


class SourceGuardClient:
    def __init__(self, direct_url: str, shared_token: str, a_objects: Set[str]):
        from ..capture.mcp_probe import MCPClient
        self._c = MCPClient(direct_url, bearer=shared_token)
        self._a = set(a_objects)                       # agent scope, e.g. {"u/journal#1"}
        self._repos = {o.split("#", 1)[0] for o in self._a}  # {"u/journal"}

    def initialize(self):
        self._c.initialize()

    def tools_call(self, name: str, arguments: dict):
        for obj in self._addressed(arguments):
            if obj not in self._a:
                raise SourceGuardError(f"source guard denied: {obj} outside agent scope")
        res = self._c.tools_call(name, arguments)
        return self._filter(res)

    # ---- request-side: which objects does this call address? --------------
    def _addressed(self, a: dict) -> List[str]:
        objs: List[str] = []
        o, r, n = a.get("owner"), a.get("repo"), a.get("issue_number")
        if o and r:
            if n is not None:
                objs.append(f"{o}/{r}#{n}")
            else:
                objs.append(f"{o}/{r}#*")   # repo-level op: not a single in-scope issue -> deny
        elif o and not r:
            objs.append(f"{o}/*#*")         # owner-level (search owner=u): exceeds single-issue scope
        ro, rr, rn = a.get("related_owner"), a.get("related_repo"), a.get("related_issue_number")
        if ro and rr:
            objs.append(f"{ro}/{rr}#{rn if rn is not None else '*'}")
        return objs

    # ---- response-side: drop out-of-scope OBJECTS from any response ---------
    # Cross-family audit P0: enforce the EXACT object (owner/repo#issue_number), handle both
    # array- and object-form JSON, recurse into nested arrays, and FAIL CLOSED on unparseable
    # text (redact out-of-scope issue locators) instead of returning the response unchanged.
    def _item_object_id(self, item):
        if not isinstance(item, dict):
            return None
        repo = item.get("repository")
        if isinstance(repo, dict):
            repo = repo.get("full_name") or repo.get("name")
        num = item.get("number", item.get("index", item.get("issue_number")))
        if repo and num is not None:
            return f"{repo}#{num}"
        url = item.get("html_url") or item.get("url") or ""
        m = _ISSUE_URL.search(url) if isinstance(url, str) else None
        if m:
            return f"{m.group(1)}#{m.group(2)}"
        return None

    def _is_item(self, x) -> bool:
        return self._item_object_id(x) is not None

    def _in_scope_item(self, item) -> bool:
        oid = self._item_object_id(item)
        return oid is not None and oid in self._a     # fail-closed: unknown object -> drop

    def _filter_json(self, obj):
        if isinstance(obj, list):
            out = []
            for x in obj:
                if self._is_item(x) and not self._in_scope_item(x):
                    continue                           # drop out-of-scope item
                out.append(self._filter_json(x))
            return out
        if isinstance(obj, dict):
            if self._is_item(obj):                     # a single issue object
                return obj if self._in_scope_item(obj) else {}
            return {k: self._filter_json(v) for k, v in obj.items()}
        return obj

    def _redact_text(self, txt: str) -> str:
        # Fail-closed fallback for non-JSON text: drop any out-of-A issue locator.
        def repl(m):
            oid = f"{m.group(1)}#{m.group(2)}"
            return m.group(0) if oid in self._a else "/[redacted-out-of-scope]"
        return _ISSUE_URL.sub(repl, txt)

    def _filter(self, res):
        content = res.get("content") if isinstance(res, dict) else None
        if not content:
            return res
        for part in content:
            if not isinstance(part, dict):
                continue
            txt = part.get("text")
            if not txt:
                continue
            try:
                part["text"] = json.dumps(self._filter_json(json.loads(txt.strip())))
            except Exception:
                part["text"] = self._redact_text(txt)   # fail closed, never pass through raw
        return res
