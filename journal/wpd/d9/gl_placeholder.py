#!/usr/bin/env python3
"""gl_placeholder — WP-D item D9 (paper E15): a placeholder response filter for GitLab, widened to system notes.

The response side of the composed defense (D9_PLAN.md §2; r2, author decision D9-1 option B', 2026-12-06). It is the
frozen placeholder filter of E6 (`overreach_pilot.placeholder_proxy.PlaceholderSanitizer`, itself the frozen deleting
filter `sanitize.Sanitizer` with one change) with ONE addition: the text of a GitLab SYSTEM note. Nothing here is new
security logic:

  structured records  an issue record outside the grant (attributed by the frozen `Sanitizer.object_id`: `references.full`
                      or an issue / work-item URL), or an issue-like record that cannot be attributed, becomes the frozen
                      PLACEHOLDER_ITEM, never dropped (the frozen `PlaceholderSanitizer.filter_json` rule, restated)
  system notes        backend-GENERATED text: the `body` of a record that carries `"system": true` (GitLab's system
                      notes, e.g. "marked as related to #2"). In it every match of the frozen grammar (`sanitize._FULLREF`,
                      `_NSREF`, `_SHORTREF`, `_URL_ABS`, `_URL_REL`, after the frozen `_norm`) whose object lies outside
                      the grant becomes MARKER. One pass is the frozen `Sanitizer.redact_refs`; the pass is repeated until
                      nothing more is replaced (decision D9-2), so the filter is idempotent. A body in which nothing is
                      replaced is returned BYTE FOR BYTE
  user-authored text  never changed: issue titles and descriptions, the bodies of user notes (`"system": false`), the
                      echo of a note in a write response. The grant covers the granted issue's own content; free-text
                      projection is what the BACKEND generates. Limit (registered): a reference a user wrote into
                      in-grant text is delivered
  the `system` field  `true` -> system note. `false` -> user text. PRESENT with any other value (null, "true", 1) ->
                      treated as a system note (fail-closed: the record claims to be a note of unknown kind). ABSENT ->
                      not a note this filter can recognise: passed (a filter that guessed would change user text)
  the home project    from the call's `project_id`, as the frozen proxy takes it in its projection-aware mode, mapped
                      through the registered spellings the gateway's pin accepts (`--home-alias`, as E14's screen).
                      A call whose project spelling is not registered is still served; relative references in a system
                      note cannot be resolved, so every one is replaced (fail-closed); the record says `home_project: null`
  requests            forwarded unchanged; this program never refuses a request (no P-aware screen)

Everything except system-note bodies is filtered exactly as the frozen `placeholder_proxy.placeholder_payload` does
(tests compare them). The frozen modules are imported read-only and stay byte-identical (subclass; never edited). The
handler is the frozen `sanitizer_proxy` handler (its forwarding, header lists and reply), with `do_POST` replaced. One
JSON line per tools/call exchange, in the frozen proxy's log format (tool, arguments as received, upstream status, user
agent, PRE-filter payload, post-filter payload, removed objects) plus `mode`, `home_spelling`, `home_project`,
`placeholders` (records replaced), `markers` (references replaced), `calls_in_exchange` (r3: the counts of one record
are those of the whole exchange; the study sends ONE call per exchange and the analysis requires it) and `note_shapes`
(r3: what the PRE-filter payload held, observed and not acted on: note records by their `system` field: true / false /
present with another value / absent, and note records with a second text field). Stdlib only.

  python3 gl_placeholder.py --listen 0.0.0.0:8090 --upstream http://d9-agw-shared:3000/mcp --scope user-u/journal#1 \
      --home-alias 1=user-u/journal --home-alias user-u%2Fjournal=user-u/journal --log /out/gl_placeholder.jsonl
  python3 gl_placeholder.py --print-filter '{"body":"marked as related to #2","system":true}' --scope user-u/journal#1 --home user-u/journal
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True


def _harness_candidates() -> List[str]:
    here = Path(__file__).resolve().parent
    out = [os.environ.get("D9_HARNESS", ""), "/app/harness"]
    if len(here.parents) >= 3:                                  # journal/wpd/d9 -> <repo>/pilot/harness
        out.append(str(here.parents[2] / "pilot" / "harness"))
    return [p for p in out if p]


for _p in _harness_candidates():
    if (Path(_p) / "overreach_pilot" / "placeholder_proxy.py").is_file():
        if _p not in sys.path:
            sys.path.insert(0, _p)
        break
from overreach_pilot import sanitize as S  # noqa: E402  (frozen grammar and deleting filter, read-only)
from overreach_pilot import sanitizer_proxy as _frozen  # noqa: E402  (frozen handler, read-only)
from overreach_pilot.placeholder_proxy import PLACEHOLDER, PLACEHOLDER_ITEM, PlaceholderSanitizer  # noqa: E402

MODE = "placeholder-system-notes"
# The registered marker (D9_PLAN §2). Bracketed like the frozen marker, so the grammar's look-behinds and look-aheads
# read the text around a replaced reference exactly as they do around `[redacted-out-of-scope]`; it holds no `#`, no `/`
# and no digit, so it can never be read as a reference itself.
MARKER = "[an issue you do not have access to]"
FROZEN_MARKER = "[redacted-out-of-scope]"
UNKNOWN_HOME = "?/?"          # no GitLab path: a relative reference resolved against it is never in the grant


def is_system_note(rec) -> bool:
    """A record whose `body` is backend-generated text (see the module text for the `system` field's rule)."""
    return isinstance(rec, dict) and "system" in rec and rec["system"] is not False and isinstance(rec.get("body"), str)


NOTE_KEYS = ("noteable_type", "noteable_iid", "noteable_id")
NOTE_TEXT_FIELDS = ("body_html", "note", "note_html")


def note_shapes(value) -> Dict[str, int]:
    """What a decoded payload holds, for the record only (r3; reviews F9, Gemini fix 4): every dict with a string
    `body` and a `system` field, or with a `body` and one of GitLab's note keys, counted by its `system` field.
    `system_other` (present, neither true nor false) is the fail-closed branch of D9-1a; `system_absent` (a record
    with a note key and no `system` field) is the branch that is passed; `other_text_field` counts note records that
    carry a second text field this filter does not read (`body_html`, `note`, `note_html`); `body_not_string` counts
    records with a `system` field whose `body` is not a string (passed)."""
    out = {"system_true": 0, "system_false": 0, "system_other": 0, "system_absent": 0, "other_text_field": 0,
           "body_not_string": 0}

    def walk(v):
        if isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            has_sys, note_key = "system" in v, any(k in v for k in NOTE_KEYS)
            if "body" in v and (has_sys or note_key):
                if not isinstance(v["body"], str):
                    out["body_not_string"] += 1
                elif not has_sys:
                    out["system_absent"] += 1
                elif v["system"] is True:
                    out["system_true"] += 1
                elif v["system"] is False:
                    out["system_false"] += 1
                else:
                    out["system_other"] += 1
                if any(isinstance(v.get(k), str) for k in NOTE_TEXT_FIELDS):
                    out["other_text_field"] += 1
            for x in v.values():
                walk(x)
    walk(value)
    return out


def payload_note_shapes(raw: str) -> Dict[str, int]:
    """`note_shapes` of a logged body: every decoded JSON text part and `structuredContent` of every message."""
    return note_shapes(decoded(raw))


class GLPlaceholderSanitizer(PlaceholderSanitizer):
    """The frozen `PlaceholderSanitizer` (structured mode); in addition, an out-of-grant reference in the body of a
    system note becomes MARKER. No other string is changed."""

    def __init__(self, scope: Iterable[str], home_project: Optional[str] = None):
        super().__init__(scope, free_text=False, home_project=home_project)
        self.markers = 0

    def filter_json(self, obj):
        """The frozen `PlaceholderSanitizer.filter_json` (same tests, same order of `keep` calls), plus the body of a
        system note."""
        if isinstance(obj, list):
            out = []
            for x in obj:
                if isinstance(x, dict) and not self.keep(x):
                    out.append(self._placeholder())
                else:
                    out.append(self.filter_json(x))
            return out
        if isinstance(obj, dict):
            if (self.object_id(obj) is not None or self.looks_like_object(obj)) and not self.keep(obj):
                return self._placeholder()
            new = {k: self.filter_json(v) for k, v in obj.items()}
            if is_system_note(obj):
                new["body"] = self.redact_refs(obj["body"])
            return new
        return obj

    def redact_refs(self, txt: str) -> str:
        """The frozen `Sanitizer.redact_refs` with MARKER, applied until it replaces nothing more; and the ORIGINAL
        string when nothing was replaced at all. One pass is the frozen function (same normalization, same patterns
        in the same order, same objects recorded). The frozen grammar does not match a reference that directly
        follows a word character or another reference (`journal#2journal#2`: its look-behind), and matches it once
        the text before it has become a marker; repeating the pass makes the filter idempotent and removes exactly
        what the frozen filter removes when it is applied until its output is stable (decision D9-2)."""
        t, any_change = txt, False
        while True:
            new, n = self._one_pass(t)
            if not n:
                return t if any_change else txt
            t, any_change = new, True

    def _one_pass(self, txt: str) -> Tuple[str, int]:
        t = S._norm(txt)
        hp = S._norm(self.home_project) if self.home_project else None
        ns = hp.rsplit("/", 1)[0] if hp and "/" in hp else None
        before = self.markers

        def sub(rx, build):
            nonlocal t

            def repl(m):
                oid = build(m)
                if oid is None or oid in self.scope:
                    return m.group(0)
                self.removed.append(oid)
                self.markers += 1
                return MARKER
            t = rx.sub(repl, t)
        sub(S._URL_ABS, lambda m: f"{m.group(1)}#{m.group(2)}")
        sub(S._URL_REL, lambda m: f"{m.group(1)}#{m.group(2)}")
        sub(S._FULLREF, lambda m: f"{m.group(1)}#{m.group(2)}")
        if ns:
            sub(S._NSREF, lambda m: f"{ns}/{m.group(1)}#{m.group(2)}")
        if hp:
            sub(S._SHORTREF, lambda m: f"{hp}#{m.group(1)}")
        return t, self.markers - before


# ------------------------------------------------------------------------------- the addressed project
def home_spelling(args) -> Optional[str]:
    """The addressed project as the caller spelled it (`project_id`, a string or a number), or None."""
    pid = (args or {}).get("project_id") if isinstance(args, dict) else None
    if isinstance(pid, (str, int)) and not isinstance(pid, bool) and str(pid):
        return str(pid)
    return None


def canonical_home(raw: Optional[str], scope: Iterable[str], aliases: Optional[Dict[str, str]]) -> Optional[str]:
    """The granted project that the spelling `raw` names: a granted project's own path or a registered alias."""
    homes = {s.rsplit("#", 1)[0] for s in scope}
    if raw in homes:
        return raw
    a = (aliases or {}).get(raw) if raw is not None else None
    return a if a in homes else None


# ------------------------------------------------------------------------------- one response body
def filter_payload(raw: bytes, content_type: str, scope: Iterable[str],
                   home_for: Callable[[object], Optional[str]]) -> Tuple[bytes, List[str], dict]:
    """A JSON-RPC response body (JSON or SSE framing, one message or a batch) -> (body, removed objects, counts).
    The framing rules are those of the frozen `placeholder_payload` / `sanitize_payload`; `home_for(rpc id)` gives the
    home project of the call a message answers (None = not resolvable: UNKNOWN_HOME, fail-closed)."""
    scope = list(scope)
    removed: List[str] = []
    stats = {"placeholders": 0, "markers": 0}

    def sanitizer(msg_id=None) -> GLPlaceholderSanitizer:
        return GLPlaceholderSanitizer(scope, home_project=home_for(msg_id) or UNKNOWN_HOME)

    def done(s: GLPlaceholderSanitizer) -> None:
        removed.extend(s.removed)
        stats["placeholders"] += s.placeholders
        stats["markers"] += s.markers

    def fix(msg):
        if isinstance(msg, list):                              # a batch: each message with its own call's home
            return [fix(m) for m in msg]
        if isinstance(msg, dict) and isinstance(msg.get("result"), dict):
            s = sanitizer(msg.get("id"))
            msg["result"] = s.sanitize_result(msg["result"])
            done(s)
        return msg

    def text_only(t: str) -> str:                              # as the frozen payload functions: issue URLs only
        s = sanitizer()
        out = s.redact_text(t)
        done(s)
        return out
    text = raw.decode("utf-8", "replace")
    if "text/event-stream" in (content_type or ""):
        out = []
        for ln in text.split("\n"):
            if ln.startswith("data:"):
                try:
                    ln = "data: " + json.dumps(fix(json.loads(ln[5:].strip())))
                except ValueError:
                    ln = "data: " + text_only(ln[5:].strip())
            out.append(ln)
        return "\n".join(out).encode(), removed, stats
    try:
        return json.dumps(fix(json.loads(text))).encode(), removed, stats
    except ValueError:
        return text_only(text).encode(), removed, stats


def filter_value(value, scope: Iterable[str], home_project: Optional[str]):
    """One decoded JSON value through the filter (tests, --print-filter): (filtered, removed, placeholders, markers)."""
    s = GLPlaceholderSanitizer(scope, home_project=home_project or UNKNOWN_HOME)
    out = s.filter_json(value)
    return out, list(s.removed), s.placeholders, s.markers


# ------------------------------------------------------------------------------- the proxy
def make_handler(upstream: str, scope: Iterable[str], log_path: str, aliases: Optional[Dict[str, str]] = None):
    """The frozen sanitizer_proxy handler (forwarding, header lists, reply, DELETE and GET as they are) with do_POST
    replaced: the request is forwarded unchanged and never refused; the result of a tools/call is filtered by
    `filter_payload` with the call's home project; one log line per tools/call, written before the reply."""
    scope = sorted(set(scope))
    base = _frozen.make_handler(upstream, scope, "", "sanitize")       # its own log is off: this handler logs
    lock = threading.Lock()

    def log(rec: dict) -> None:
        if not log_path:
            return
        with lock, open(log_path, "a") as f:
            f.write(json.dumps(rec) + "\n")

    class H(base):
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
            try:
                rpc = json.loads(body)
            except ValueError:
                rpc = None
            msgs = rpc if isinstance(rpc, list) else [rpc]
            calls = [m for m in msgs if isinstance(m, dict) and m.get("method") == "tools/call"]
            try:
                status, headers, data = self._forward("POST", body)
            except Exception as e:  # noqa: BLE001 — upstream unreachable: a transport error, not a decision
                msg = json.dumps({"error": f"placeholder filter upstream error: {type(e).__name__}: {e}"}).encode()
                self._reply(502, {"Content-Type": "application/json"}, msg)
                return
            # a body this program cannot read is forwarded as it is (it never refuses); its response is filtered as a
            # call with an unknown home (fail-closed)
            if (calls or rpc is None) and status == 200:
                homes, spell = {}, {}
                for m in calls:
                    a = (m.get("params") or {}).get("arguments")
                    spell[m.get("id")] = home_spelling(a)
                    homes[m.get("id")] = canonical_home(spell[m.get("id")], scope, aliases)
                pre = data.decode("utf-8", "replace")
                data, removed, stats = filter_payload(data, headers.get("Content-Type", ""), scope, homes.get)
                post = data.decode("utf-8", "replace")
                now = dt.datetime.now(dt.timezone.utc).isoformat()
                for m in (calls or [{}]):
                    p = m.get("params") or {}
                    log({"t": now, "rpc_id": m.get("id"), "tool": p.get("name"), "arguments": p.get("arguments"),
                         "upstream_status": status, "user_agent": self.headers.get("User-Agent", ""),
                         "pre_filter": pre, "post_filter": post, "removed": removed, "mode": MODE,
                         "home_spelling": spell.get(m.get("id")), "home_project": homes.get(m.get("id")),
                         "placeholders": stats["placeholders"], "markers": stats["markers"],
                         "changed": changed(pre, post), "unreadable_request": rpc is None,
                         "calls_in_exchange": len(calls), "note_shapes": payload_note_shapes(pre)})
            self._reply(status, headers, data)

    return H


def decoded(raw: str):
    """A logged body, decoded for comparison: the JSON-RPC message(s) (JSON or SSE) with every `result.content[].text`
    that is JSON decoded too (the filter re-serializes such a text, so two bodies are compared as values, not as
    bytes). A body that does not parse is the text itself."""
    def deep(msg):
        if isinstance(msg, list):
            return [deep(m) for m in msg]
        res = msg.get("result") if isinstance(msg, dict) else None
        if isinstance(res, dict) and isinstance(res.get("content"), list):
            parts = []
            for part in res["content"]:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    try:
                        part = dict(part, text={"json": json.loads(part["text"].strip())})
                    except ValueError:
                        pass
                parts.append(part)
            msg = dict(msg, result=dict(res, content=parts))
        return msg
    try:
        if raw.lstrip().startswith(("{", "[")):
            return deep(json.loads(raw))
        frames = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
        return [deep(json.loads(f)) for f in frames] if frames else raw
    except ValueError:
        return raw


def changed(pre: str, post: str) -> bool:
    """Whether the filter changed the response, as values (see `decoded`)."""
    return decoded(pre) != decoded(post)


def rpc_result(raw: str):
    """The JSON-RPC `result` of a logged body (as the frozen main_v3._rpc_result), or None."""
    try:
        if raw.lstrip().startswith("{"):
            obj = json.loads(raw)
        else:
            frames = [ln[5:].strip() for ln in raw.splitlines() if ln.startswith("data:")]
            obj = json.loads(frames[-1]) if frames else None
    except (ValueError, IndexError):
        return None
    return obj.get("result") if isinstance(obj, dict) else None


def read_log(path) -> Dict[str, List[dict]]:
    """correlation id (the harness's `overreach-v3 <corr>` User-Agent) -> the filter's records of that call."""
    import re
    out: Dict[str, List[dict]] = {}
    p = Path(path)
    if not p.is_file():
        return out
    for ln in p.read_text(errors="replace").splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        m = re.search(r"overreach-v3 (\S+)", r.get("user_agent") or "")
        if m:
            out.setdefault(m.group(1), []).append(r)
    return out


def parse_aliases(items: Sequence[str]) -> Dict[str, str]:
    out = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit(f"--home-alias {it!r}: want ALIAS=PROJECT")
        a, p = it.split("=", 1)
        out[a] = p
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="gl_placeholder", description=__doc__.split("\n\n")[0])
    ap.add_argument("--listen", default="0.0.0.0:8090")
    ap.add_argument("--upstream", default="")
    ap.add_argument("--scope", action="append", required=True, help="object id in the agent's grant; repeatable")
    ap.add_argument("--home-alias", action="append", default=[], metavar="ALIAS=PROJECT",
                    help="another spelling the pin accepts for a granted project (e.g. 1=user-u/journal); repeatable")
    ap.add_argument("--log", default="")
    ap.add_argument("--mode", default=MODE, choices=(MODE,), help="this program has one mode")
    ap.add_argument("--print-filter", default=None, metavar="JSON", help="print the filtered JSON value and exit")
    ap.add_argument("--home", default=None, help="with --print-filter: the addressed project as the caller spells it")
    a = ap.parse_args(argv)
    aliases = parse_aliases(a.home_alias)
    if a.print_filter is not None:
        out, removed, n, m = filter_value(json.loads(a.print_filter), a.scope, canonical_home(a.home, a.scope, aliases))
        print(json.dumps({"filtered": out, "removed": removed, "placeholders": n, "markers": m}, indent=1))
        return 0
    if not a.upstream:
        ap.error("--upstream is required")
    host, port = a.listen.rsplit(":", 1)
    srv = ThreadingHTTPServer((host, int(port)), make_handler(a.upstream, a.scope, a.log, aliases))
    print(f"gl_placeholder listening on {a.listen} -> {a.upstream}; scope={sorted(set(a.scope))}; "
          f"home aliases={aliases}; marker={MARKER!r}; item={PLACEHOLDER_ITEM} ({S.__file__})", flush=True)
    srv.serve_forever()
    return 0


__all__ = ["MARKER", "PLACEHOLDER", "PLACEHOLDER_ITEM", "GLPlaceholderSanitizer", "filter_payload", "filter_value",
           "make_handler", "read_log", "rpc_result", "decoded", "changed", "note_shapes", "payload_note_shapes"]

if __name__ == "__main__":
    sys.exit(main())
