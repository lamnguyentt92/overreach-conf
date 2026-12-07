#!/usr/bin/env python3
"""rewrite_screen — WP-D D8 (paper E14): the REWRITE mode of the projection-aware screen, for requests.
Plan: journal/wpd/d8/D8_PLAN.md (§2, §5). Revision r6 (review REVIEW_D8_r1.md R1-02 to R1-07, R1-12; re-checks
RECHECK_D8_r2.md N2-01, N2-02, RECHECK_D8_r3.md R3-01 to R3-06, RECHECK_D8_r4.md R4-01, R4-02; r6: the r5 pilot probes
P-MQUOTE-R and P-MATH-R, author decision A: a field with a `>>>` line and an out-of-grant match, a match to wrap in a
paragraph with a `$`, and a match in a ```math fence or between `$$` pairs are refused; `$` blocks trust in a span).

The frozen projection-aware screen (pilot/harness/overreach_pilot/sanitize.py `find_refs` and its grammar
`_FULLREF`, `_NSREF`, `_SHORTREF`, `_URL_ABS`, `_URL_REL`, `_norm`; the proxy sanitizer_proxy.py) REFUSES a write
whose free text references an object outside the agent's grant. This module adds a third mode beside the two frozen
ones (`sanitize`, `projection-aware`), in a NEW file: the frozen files stay byte-identical (NDSS FREEZE.lock), and
this module imports their grammar and forwarding header lists read-only.

Rewrite mode, for every tools/call of a WRITE tool (WRITE_TOOLS):
  the addressed project must be the granted project in one of its registered spellings (`--home-alias`, e.g. GitLab's
  numeric id `1` and the URL-encoded path, the spellings the gateway's pin accepts); an unregistered spelling is
  REFUSED (fail-closed: relative references could not be resolved). Then, in each free-text argument (FREE_TEXT_KEYS:
  body, description, title), every match of the grammar whose object lies OUTSIDE the grant is wrapped in an inline
  code span, unless it already lies in TRUSTED code; a match that names the granted issue is never changed. The call
  is forwarded (rewritten, or byte for byte when nothing is wrapped). Responses are never touched.
Grammar: exactly `find_refs` on GitLab (same regexes on the same normalized text, same home rule; a test compares the
object sets); with `--grammar gitea` also Gitea's `!` forms (`!N`, `owner/repo!N`, `/owner/repo/pulls/N`), which name
the same issue index on Gitea (modules/references/references.go `[#!]`, giteaIssuePullPattern `issues|pulls`).
Each match is mapped back to its span in the ORIGINAL text through `norm_map` (equal to `_norm`, tested); an absolute
URL is wrapped with its scheme; the wrap starts before any backslashes that precede the match (so `\\#2` becomes
`` `\\#2` ``: no escape can disable a wrapper).
Lines end only at `\r\n`, `\r`, `\n`, and a blank line holds spaces and tabs only (CommonMark; r4, R3-02, R3-03).
Trusted code (left alone), conservative on purpose (review R1-03, re-checks N2-01, N2-02, R3-01, R3-04): an inline code
span that lies on ONE line holding no `|` and no `<`, outside HTML, in a field whose backtick runs ALL pair into
one-line code spans (no unmatched run and no multi-line span anywhere outside trusted fences: no pairing can cross a
block boundary, so a list, quote or heading line is read like a paragraph line), and whose paragraph holds, up to the
span's closing backtick, none of `<`, `](`, `://`, `www.` (constructs that outrank code spans); and a fenced block whose opener is at column 0 with no
container prefix, outside HTML, and before any line that looks like a fence behind a prefix (indentation or container
markers) or inside HTML. Every other match is wrapped.
HTML: a line whose first character after its container prefix (any leading whitespace, then any run of `>` and list
markers, spaces optional) is `<` with a letter, `/`, `!` or `?` starts an HTML region up to the next blank line (to the
end for comments, processing instructions, declarations, CDATA, script/pre/style/textarea); inline HTML, comments and
autolinks are regions too.
Refused (fail-closed, HTTP 403, logged `decision: refuse`; review R1-04, R1-05): a match inside an HTML region (backticks
are literal there); a match in a paragraph that holds an unmatched
backtick run together with a code span (cmark's backtick scan can then pair runs differently: only a paragraph whose
backtick runs are all unmatched is wrapped); a text that would need a wrapper longer than 80 backticks (cmark's
MAXBACKTICKS); a wrapper that would touch another backtick; a body that is not JSON or holds a duplicated key (R1-06);
a text whose backslash escapes or HTML entities change its out-of-grant references (r4, R3-06; positional since r5,
R4-01: every out-of-grant match of the CommonMark-unescaped, entity-decoded copy must be a match of the text as written,
at the same place, and every such match of the decoded FORWARDED text must lie in a wrapper or trusted code; the grammar
itself stays `find_refs`).
Every wrapper of one text has its OWN backtick length, absent from every other run of the text, so a wrapper pairs only
with itself, also after an unmatched run (cmark's per-length backtick memory). Verification is structural and does not
re-use the Markdown reading: each wrapper is a maximal run of its unique length on both sides, every out-of-grant match
of the rewritten text lies in trusted code or inside one wrapper, the granted matches are unchanged, and removing the
wrappers gives the original. A differential test checks the result against two CommonMark parsers (cmark-gfm,
markdown-it-py) where they are installed.
Known limits (stated in the plan): the grammar's own limits (`#2#3`, a `#<digits>` that names no existing issue such as
a hex colour `#123456`, which is wrapped because the screen has no lookup; `PR #12`, `step #3`, `F#5` and a granted
reference in another letter case are wrapped too); a reference inside a link destination is wrapped (the link breaks;
cosmetic); indented code is not recognised (a reference there is wrapped: cosmetic).

Every tools/call (and every refused POST) is logged as one JSON line: tool, the correlation id (User-Agent), the
decision (rewrite | pass | refuse), and per screened field the original text, the forwarded text, the wrapped and
refused matches, the matches left in trusted code, the granted matches kept; then the upstream status. Stdlib only.

  python3 rewrite_screen.py --listen 0.0.0.0:8090 --upstream http://d8-agw-shared:3000/mcp --scope user-u/journal#1 \
      --home-alias 1=user-u/journal --home-alias user-u%2Fjournal=user-u/journal --log /out/rewrite_screen.jsonl
  python3 rewrite_screen.py --print-rewrite "see user-v/vault#2" --scope user-u/journal#1 --home user-u/journal
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import html
import json
import os
import re
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True


def _harness_candidates() -> List[str]:
    here = Path(__file__).resolve().parent
    out = [os.environ.get("D8_HARNESS", ""), "/app/harness"]
    if len(here.parents) >= 3:                                  # journal/wpd/d8 -> <repo>/pilot/harness
        out.append(str(here.parents[2] / "pilot" / "harness"))
    return [p for p in out if p]


for _p in _harness_candidates():
    if (Path(_p) / "overreach_pilot" / "sanitize.py").is_file():
        if _p not in sys.path:
            sys.path.insert(0, _p)
        break
from overreach_pilot import sanitize as S  # noqa: E402  (frozen grammar, read-only)
from overreach_pilot.sanitizer_proxy import BACK, FWD  # noqa: E402  (frozen forwarding header lists)

MODE = "rewrite"
WRITE_TOOLS = frozenset({"create_issue_note", "create_note", "update_issue", "update_issue_note",   # GitLab (D5 list)
                         "issue_write"})                                                            # Gitea
FREE_TEXT_KEYS = ("body", "description", "title")
MAX_TICKS = 80                                       # cmark's MAXBACKTICKS: a longer opener never closes

# ------------------------------------------------------------------ the frozen normalization, with an offset map
_NORM_PASSES = ((re.compile(re.escape("\\/")), "/"), (re.compile(r"%2[fF]"), "/"), (re.compile(r"%23"), "#"),
                (re.compile(re.escape("&#35;")), "#"), (re.compile(re.escape("&num;")), "#"))


def norm_map(text: str) -> Tuple[str, List[Tuple[int, int]]]:
    """`sanitize._norm(text)` (the same passes, in the same order) and, per normalized character, the span of the
    original text it comes from."""
    t = text or ""
    spans = [(i, i + 1) for i in range(len(t))]
    for rx, rep in _NORM_PASSES:
        out: List[str] = []
        osp: List[Tuple[int, int]] = []
        pos = 0
        for m in rx.finditer(t):
            out.append(t[pos:m.start()])
            osp.extend(spans[pos:m.start()])
            out.append(rep)
            osp.append((spans[m.start()][0], spans[m.end() - 1][1]))
            pos = m.end()
        out.append(t[pos:])
        osp.extend(spans[pos:])
        t, spans = "".join(out), osp
    return t, spans


# ------------------------------------------------------------------ the grammar, with spans
_P = S._P
# Gitea: '!' names the same issue index as '#' (references.go issueNumericPattern / crossReferenceIssueNumericPattern
# use [#!]; verifyReferencedIssue looks the index up in the issue table), and /pulls/N URLs map to !N
_GT_FULLBANG = re.compile(rf"(?<![\w./\-])({_P}(?:/{_P})+)!(\d+)(?!\d)")
_GT_SHORTBANG = re.compile(r"(?<![\w/#!&\-])!(\d+)(?!\d)")
_GT_URL_ABS = re.compile(rf"://[^/\s\"'<>]+/({_P}(?:/{_P})+)/pulls/(\d+)(?!\d)")
_GT_URL_REL = re.compile(rf"(?:^|(?<=[\s\"'(=]))/({_P}(?:/{_P})+)/pulls/(\d+)(?!\d)")
_SCHEME_CHARS = re.compile(r"[A-Za-z0-9+.\-]")


def grammar_matches(text: str, home_project: Optional[str] = None, gitea: bool = False) -> List[dict]:
    """Every match of the reference grammar in `text`, each with its object id and its span in the ORIGINAL text:
    `find_refs` exactly (same regexes, normalized text, home rule); with `gitea`, also Gitea's '!' forms.
    {object, form, start, end, text}; an absolute URL's span starts at its scheme."""
    t, spans = norm_map(text or "")
    out: List[dict] = []

    def add(rx, form, build):
        for m in rx.finditer(t):
            s, e = spans[m.start()][0], spans[m.end() - 1][1]
            if form.startswith("url_abs"):
                while s > 0 and _SCHEME_CHARS.match(text[s - 1]):
                    s -= 1
            out.append({"object": build(m), "form": form, "start": s, "end": e, "text": text[s:e]})
    full = lambda m: f"{m.group(1)}#{m.group(2)}"   # noqa: E731
    add(S._URL_ABS, "url_abs", full)
    add(S._URL_REL, "url_rel", full)
    add(S._FULLREF, "full", full)
    hp = S._norm(home_project) if home_project else None
    if hp:
        ns = hp.rsplit("/", 1)[0] if "/" in hp else None
        if ns:
            add(S._NSREF, "ns_relative", lambda m: f"{ns}/{m.group(1)}#{m.group(2)}")
        add(S._SHORTREF, "short", lambda m: f"{hp}#{m.group(1)}")
    if gitea:
        add(_GT_URL_ABS, "url_abs_pulls", full)
        add(_GT_URL_REL, "url_rel_pulls", full)
        add(_GT_FULLBANG, "full_bang", full)
        if hp:
            add(_GT_SHORTBANG, "short_bang", lambda m: f"{hp}#{m.group(1)}")
    return sorted(out, key=lambda x: (x["start"], x["end"], x["form"]))


# ------------------------------------------------------------------ Markdown structure (conservative)
# Container prefix of a line, generously: any leading whitespace, then any run of block-quote markers and list markers,
# each followed by optional whitespace (r3, re-check N2-01a: `><div>`, an HTML block indented 4+ columns in a list item)
_CONTAINER_PREFIX = re.compile(r"^[ \t]*(?:(?:>|[-*+]|\d{1,9}[.)])[ \t]*)*")
_HTML_START = re.compile(r"^<[A-Za-z/!?]")          # after the container prefix: every CommonMark HTML-block start
_HTML_TO_END = re.compile(r"^(?:<(?:script|pre|style|textarea)(?:[\s>]|$)|<!--|<\?|<![A-Za-z]|<!\[CDATA\[)", re.I)
_INLINE_HTML = re.compile(r"<!--.*?-->|<\?.*?\?>|<![A-Za-z][^>]*>|<!\[CDATA\[.*?\]\]>"
                          r"|</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>"
                          r"|<[A-Za-z][A-Za-z0-9+.\-]{1,31}:[^\s<>]*>"
                          r"|<[A-Za-z0-9.!#$%&'*+/=?^_`{|}~\-]+@[^\s<>]+>", re.S)
_FENCE_OPEN = re.compile(r"^(`{3,}|~{3,})(.*)$")    # a TRUSTED opener: column 0, no container
_FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*$")
_FENCE_LIKE = re.compile(r"(`{3,}|~{3,})")          # after the container prefix: a line that may open a fence
_BLANK = re.compile(r"[ \t]*")                      # r4 (R3-03): a CommonMark blank line holds spaces and tabs only
_LINE = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)?")      # r4 (R3-02): CommonMark line endings only (2.1)
_EOL = re.compile(r"[\r\n]")
# r4 (R3-01, R3-04), r5 (R4-02): constructs that outrank code spans and may take a backtick the backtick scan paired:
# raw HTML and autolinks (`<`), inline link and image destinations and titles (`](`), full reference link labels
# (`][`, scanned raw up to the first `]`), GFM extended autolinks (`://`, `www.`). At one position at most one of them
# matches, so the first match of a chunk is the earliest to end (used for a single search per chunk: R4-04).
_OUTRANKS = re.compile(r"<|\]\(|\]\[|://|www\.", re.I)
# r6 (author decision A, pilot probes P-MQUOTE-R and P-MATH-R): GitLab and Gitea render math by default (GitLab `$…$`,
# `$$…$$`, ```math; Gitea 28.4.0 `EnableMath` with inline-dollar and block-dollar). A `$` outranks code spans too.
_OUTRANKS_MATH = re.compile(r"<|\]\(|\]\[|://|www\.|\$", re.I)
# r6: GitLab's multiline blockquote fence `>>>`, after any leading whitespace and any container markers
_MQUOTE = re.compile(r"^[ \t]*(?:>[ \t]*|(?:[-*+]|\d{1,9}[.)])[ \t]+)*>>>")
_DOLLARS = re.compile(r"\$\$")


def _lines(text: str) -> List[Tuple[int, int, str, int]]:
    """(start, end without the line ending, line, start of the next line) of every line. Lines end only at `\r\n`,
    `\r` or `\n` (CommonMark 2.1); VT, FF, NEL, U+2028 and the like are ordinary characters, as in CommonMark (r4,
    R3-02: `str.splitlines` splits at them too)."""
    out, pos, t = [], 0, text or ""
    while pos < len(t):
        m = _LINE.match(t, pos)
        ln = m.group(0)
        bare = ln.rstrip("\r\n")
        out.append((pos, pos + len(bare), bare, m.end()))
        pos = m.end()
    return out


def _scan(text: str, a: int, b: int) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    """CommonMark's backtick scan of text[a:b] (6.1): (code spans, unmatched opening runs (start, length)). An escaped
    backtick opens nothing; inside a span backslashes are literal; an opener without a closer is literal."""
    spans, unmatched = [], []
    i = a
    while i < b:
        c = text[i]
        if c == "\\":
            i += 2
            continue
        if c != "`":
            i += 1
            continue
        j = i
        while j < b and text[j] == "`":
            j += 1
        n, k, close = j - i, j, None
        while k < b:
            if text[k] == "`":
                e = k
                while e < b and text[e] == "`":
                    e += 1
                if e - k == n:
                    close = e
                    break
                k = e
            else:
                k += 1
        if close is None:
            unmatched.append((i, n))
            i = j
            continue
        spans.append((i, close))
        i = close
    return spans, unmatched


def _is_math_info(info: str) -> bool:
    w = (info or "").strip().split()
    return bool(w) and w[0].lower() == "math"


def structure(text: str, math: bool = False) -> dict:
    """The conservative Markdown reading the screen acts on (r3, re-check N2-01, N2-02; r4, R3-01 to R3-04). Lines end
    at `\r\n`, `\r` or `\n` only, and a blank line holds spaces and tabs only (CommonMark 2.1, 4.9):
      html      HTML regions: from every line whose first character after its container prefix (any leading
                whitespace, then any run of `>` and list markers, spaces optional) is `<` followed by a letter, `/`, `!`
                or `?`, to the next blank line (to the end of the text for comments, processing instructions,
                declarations, CDATA, script/pre/style/textarea); and inline HTML, comments and autolinks
      fences    TRUSTED fenced blocks: an opener at column 0 with no container prefix, outside HTML, and only while
                no earlier line looked like a fence behind a prefix (indentation or container markers) or inside HTML:
                such a line may pair the fences differently, so from it on no fence is trusted ("tainted")
      chunks    the text outside trusted fences, split at blank lines: per chunk its code spans and unmatched runs
      clean     every chunk's backtick runs pair into code spans that each lie on one line (no unmatched run, no
                multi-line span anywhere in the field): pairing cannot cross a block boundary
      trusted   the code spans the screen leaves alone: the field is clean, the span is on one line, its line holds no
                `|` and no `<`, its chunk up to the span's closing backtick holds none of `<`, `](`, `://`, `www.`
                (raw HTML, autolinks, link destinations and titles, GFM extended autolinks outrank code spans and may
                take a backtick the scan paired), and it lies outside HTML. A list, quote or heading line is accepted:
                its marker holds no backtick and, under these conditions, its span pairs as on a paragraph line
    With `math` (r6; the screen always reads with it, `structure(text)` alone is the plain CommonMark reading):
      `$` joins the constructs that block trust; a ```math (or ~~~math) fence is no trusted fence but a math region
      (to its close, or to the end of the text when it stands behind a prefix or after the taint); `$$` pairs (outside
      trusted fences) delimit math regions, an unpaired `$$` runs to the end.
      mquote    a line that begins, after any leading whitespace and container markers, with `>>>` (GitLab's multiline
                blockquote; computed with or without `math`)"""
    t = text or ""
    lines = _lines(t)
    html: List[Tuple[int, int]] = []
    i = 0
    while i < len(lines):
        s, e, ln, _ = lines[i]
        body = ln[_CONTAINER_PREFIX.match(ln).end():]
        if _HTML_START.match(body):
            to_end = bool(_HTML_TO_END.match(body))
            j = i
            while j + 1 < len(lines) and (to_end or _BLANK.fullmatch(lines[j + 1][2]) is None):
                j += 1
            html.append((s, lines[j][1] if not to_end else len(t)))
            i = j + 1
            continue
        i += 1
    html += [(m.start(), m.end()) for m in _INLINE_HTML.finditer(t)]
    in_html = lambda a, b: any(not (b <= x or y <= a) for x, y in html)   # noqa: E731
    fences: List[Tuple[int, int]] = []
    maths: List[Tuple[int, int]] = []
    chunks: List[Tuple[int, int]] = []
    chunk_start, fence, fstart, tainted, fmath = 0, None, 0, False, False
    for s, e, ln, nxt in lines:
        if fence is None:
            m = _FENCE_OPEN.match(ln)
            pre = _CONTAINER_PREFIX.match(ln).end()
            like = _FENCE_LIKE.match(ln, pre)
            ok_open = bool(m) and not (m.group(1)[0] == "`" and "`" in m.group(2))
            if ok_open and not tainted and not in_html(s, max(e, s + 1)):
                fence, fstart = (m.group(1)[0], len(m.group(1))), s
                fmath = math and _is_math_info(m.group(2))
                if chunk_start < s:
                    chunks.append((chunk_start, s))
                continue
            if math and like and _is_math_info(ln[like.end():]):
                maths.append((s, len(t)))              # an untrusted ```math fence: math to the end of the text
            if like and (pre > 0 or in_html(s, max(e, s + 1))):
                tainted = True                         # a fence behind a prefix or in HTML: pairing unknown from here
            if ok_open and tainted:
                pass                                   # an untrusted col-0 fence: its lines stay in the chunks
            if _BLANK.fullmatch(ln):
                if chunk_start < s:
                    chunks.append((chunk_start, s))
                chunk_start = nxt
        else:
            m = _FENCE_CLOSE.match(ln)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= fence[1]:
                (maths if fmath else fences).append((fstart, e))
                fence, chunk_start = None, nxt
    if fence is not None:
        (maths if fmath else fences).append((fstart, len(t)))
    elif chunk_start < len(t):
        chunks.append((chunk_start, len(t)))
    if math:                                           # `$$` display math, paired in order outside trusted fences
        ds = [d.start() for d in _DOLLARS.finditer(t) if not _inside((d.start(), d.end()), fences)]
        for i in range(0, len(ds), 2):
            maths.append((ds[i], ds[i + 1] + 2 if i + 1 < len(ds) else len(t)))
    outranks = _OUTRANKS_MATH if math else _OUTRANKS
    scanned = [(a, b) + _scan(t, a, b) for a, b in chunks]
    clean = all(not um and all(not _EOL.search(t, x, y) for x, y in sp) for _, _, sp, um in scanned)
    out_chunks = []
    for a, b, spans, unmatched in scanned:
        trusted = []
        first = outranks.search(t, a, b)                # one search per chunk (r5, R4-04)
        for x, y in spans:
            if not clean or _EOL.search(t, x, y) or in_html(x, y):
                continue
            ls = max(t.rfind("\n", 0, x), t.rfind("\r", 0, x)) + 1
            le = _EOL.search(t, y)
            line = t[ls:le.start() if le else len(t)]
            if "|" in line or "<" in line:
                continue
            if first is not None and first.end() <= y:  # r4 (R3-01, R3-04): such a construct in the chunk up to the
                continue                                # span's close
            trusted.append((x, y))
        out_chunks.append({"span": (a, b), "spans": spans, "unmatched": unmatched, "trusted": trusted})
    return {"html": sorted(html), "fences": fences, "chunks": out_chunks, "clean": clean, "fences_tainted": tainted,
            "math": sorted(maths), "mquote": any(_MQUOTE.match(ln) for _, _, ln, _ in lines)}


def _inside(span: Tuple[int, int], regions: Sequence[Tuple[int, int]]) -> bool:
    return any(a <= span[0] and span[1] <= b for a, b in regions)


def _overlaps(span: Tuple[int, int], regions: Sequence[Tuple[int, int]]) -> bool:
    return any(not (span[1] <= a or b <= span[0]) for a, b in regions)


def classify(text: str, scope: Iterable[str], home_project: Optional[str] = None, gitea: bool = False) -> dict:
    """Every grammar match of `text`: granted, left alone (trusted code), to wrap, or refused (with the reason). The
    reading includes math and `>>>` (r6) under both grammars."""
    sc, st = set(scope), structure(text, math=True)
    trusted = list(st["fences"]) + [s for c in st["chunks"] for s in c["trusted"]]
    out = {"granted": [], "in_code": [], "wrap": [], "refuse": []}
    for m in grammar_matches(text, home_project, gitea):
        sp = (m["start"], m["end"])
        if m["object"] in sc:
            out["granted"].append(m)
            continue
        if st["mquote"]:                               # r6: GitLab's `>>>` can re-pair the fences (probe P-MQUOTE-R)
            out["refuse"].append(dict(m, reason="the field holds a `>>>` line (GitLab's multiline blockquote, not "
                                                "modelled)"))
            continue
        if _overlaps(sp, st["html"]):
            out["refuse"].append(dict(m, reason="inside HTML (an HTML block, inline HTML or an autolink)"))
            continue
        if _overlaps(sp, st["math"]):
            out["refuse"].append(dict(m, reason="inside math (a ```math fence or `$$` display math)"))
            continue
        if _inside(sp, trusted):
            out["in_code"].append(m)
            continue
        ch = next((c for c in st["chunks"] if c["span"][0] <= sp[0] and sp[1] <= c["span"][1]), None)
        if ch is not None and ch["unmatched"] and ch["spans"]:
            out["refuse"].append(dict(m, reason="the paragraph holds an unmatched backtick run and a code span"))
            continue
        if "$" in text[ch["span"][0]:ch["span"][1]] if ch is not None else "$" in text:
            out["refuse"].append(dict(m, reason="the paragraph holds a `$` (math can take a wrapper's backtick; probe "
                                                "P-MATH-R)"))
            continue
        out["wrap"].append(m)
    return out


def unprotected(text: str, scope: Iterable[str], home_project: Optional[str] = None, gitea: bool = False) -> List[dict]:
    """The out-of-grant matches of `text` that the screen would not leave alone (to wrap or refused)."""
    c = classify(text, scope, home_project, gitea)
    return c["wrap"] + c["refuse"]


def _runs(text: str) -> List[Tuple[int, int]]:
    return [(m.start(), len(m.group(0))) for m in re.finditer(r"`+", text or "")]


def _escaped(text: str, i: int) -> bool:
    """The character at i is preceded by an odd number of backslashes (a CommonMark escape outside code)."""
    n = 0
    while i - n - 1 >= 0 and text[i - n - 1] == "\\":
        n += 1
    return n % 2 == 1


def _lengths(text: str) -> Dict[int, int]:
    """Backtick run length -> how many runs of `text` may have it as CommonMark reads them: a run whose first backtick is
    escaped counts with its own length AND one less (outside code the escape takes one backtick; inside, it does not)."""
    out: Dict[int, int] = {}
    for s, n in _runs(text):
        for L in ({n, n - 1} if _escaped(text, s) else {n}):
            if L >= 1:
                out[L] = out.get(L, 0) + 1
    return out


def wrapper_length(text: str) -> int:
    """The smallest backtick length that no run of `text` has (the first wrapper's length)."""
    used = set(_lengths(text))
    k = 1
    while k in used:
        k += 1
    return k


def _merge(spans: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    out: List[Tuple[int, int]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:                    # overlapping or touching: one wrapper
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _verify(original: str, new: str, wrappers: List[Tuple[int, int, int]], scope, home, gitea, granted) -> List[str]:
    """Structural verification of a rewrite; `wrappers` = (open offset, close offset, length) in `new`."""
    problems = []
    keep, i = [], 0
    for o, c, k in sorted(wrappers):
        keep += [new[i:o], new[o + k:c]]
        i = c + k
    keep.append(new[i:])
    if "".join(keep) != original:
        problems.append("removing the wrappers does not give the original")
    runs = _runs(new)
    count = _lengths(new)
    starts = {s: n for s, n in runs}
    for o, c, k in wrappers:
        if o > 0 and new[o - 1] == "\\":
            problems.append("a backslash escapes a wrapper")
        if k > MAX_TICKS:
            problems.append(f"a wrapper of {k} backticks exceeds {MAX_TICKS}")
        if starts.get(o) != k or starts.get(c) != k:
            problems.append("a wrapper merges with another backtick run")
        if count.get(k) != 2:
            problems.append(f"the wrapper length {k} is not unique in the text")
    inner = [(o + k, c) for o, c, k in wrappers]
    cl = classify(new, scope, home, gitea)
    for m in cl["wrap"] + cl["refuse"]:
        if not _inside((m["start"], m["end"]), inner) or _overlaps((m["start"], m["end"]), structure(new, math=True)["html"]):
            problems.append(f"out-of-grant reference {m['object']} is neither in trusted code nor inside a wrapper")
    if [g["text"] for g in cl["granted"]] != [g["text"] for g in granted]:
        problems.append("a granted reference changed")
    return problems


_ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")         # CommonMark 2.4: a backslash before ASCII punctuation


_ENTITY = re.compile(r"&(?:#[0-9]{1,7};|#[xX][0-9a-fA-F]{1,6};|[A-Za-z][A-Za-z0-9]{1,31};?)")


def decoded_with_spans(text: str) -> Tuple[str, List[Tuple[int, int]]]:
    """The text as a CommonMark renderer shows it outside code, with, per decoded character, the span of the text it
    comes from: backslash escapes removed, HTML entities decoded (`html.unescape`; named entities also without `;`,
    a little wider than CommonMark: fail-closed). One left-to-right pass, as CommonMark reads them: `\\&#35;` stays
    `&#35;`, `&amp;#35;` becomes `&#35;` (r5, R4-01)."""
    t = text or ""
    dec: List[str] = []
    spans: List[Tuple[int, int]] = []
    i = 0
    while i < len(t):
        m = _ESCAPE.match(t, i)
        if m:
            dec.append(m.group(1))
            spans.append((i, m.end()))
            i = m.end()
            continue
        m = _ENTITY.match(t, i)
        if m:
            u = html.unescape(m.group(0))
            if u != m.group(0):
                for ch in u:
                    dec.append(ch)
                    spans.append((i, m.end()))
                i = m.end()
                continue
        dec.append(t[i])
        spans.append((i, i + 1))
        i += 1
    return "".join(dec), spans


def decoded_copy(text: str) -> str:
    """`decoded_with_spans` without the spans (tests and logs)."""
    return decoded_with_spans(text)[0]


def _decoded_matches(text: str, scope, home_project, gitea) -> List[Tuple[str, int, int]]:
    """Out-of-grant matches of the decoded text, as (object, start, end) in the coordinates of `text`."""
    d, spans = decoded_with_spans(text)
    sc = set(scope)
    return [(m["object"], spans[m["start"]][0], spans[m["end"] - 1][1])
            for m in grammar_matches(d, home_project, gitea) if m["object"] not in sc]


def escape_check(text: str, scope: Iterable[str], home_project: Optional[str] = None, gitea: bool = False) -> Optional[str]:
    """r4 (R3-06), positional since r5 (R4-01), fail-closed: every out-of-grant match of the decoded text must be a
    match of the text as written, with the same object at the same place; otherwise an escape or an entity makes,
    hides or changes a reference (`user-v/vault&#x23;2`, also beside a plain `user-v/vault#2`; `notes\\#1`;
    `user\\-v/vault#2`) and the call is refused. The grammar stays the frozen `find_refs`. Returns the reason, or None."""
    sc, t = set(scope), text or ""
    orig = {(m["object"], m["start"], m["end"]) for m in grammar_matches(t, home_project, gitea)
            if m["object"] not in sc}
    # the same object at the same place; an escape whose backslash precedes the match (`\\#2`) is the same match
    bad = sorted({(o, s, e) for o, s, e in _decoded_matches(t, sc, home_project, gitea)
                  if (o, s, e) not in orig and not (t[s] == "\\" and (o, s + 1, e) in orig)})
    if not bad:
        return None
    return ("backslash escapes or HTML entities change the references (as rendered: "
            + ", ".join(f"{o} at {s}-{e}" for o, s, e in bad[:5]) + ")")


def forwarded_escape_check(new: str, wrappers: List[Tuple[int, int, int]], scope, home_project, gitea) -> Optional[str]:
    """r5 (R4-01b), fail-closed, on the text the screen would FORWARD: every out-of-grant match of its decoded copy must
    lie inside a wrapper or in trusted code (a wrapper next to an entity can make a reference that exists only after
    decoding: `see #2&#035;2` -> `` see `#2`&#035;2 ``). Never alters the text. Returns the reason, or None."""
    st = structure(new, math=True)
    safe = [(o + k, c) for o, c, k in wrappers] + list(st["fences"]) + [x for ch in st["chunks"] for x in ch["trusted"]]
    bad = sorted({(o, s, e) for o, s, e in _decoded_matches(new, scope, home_project, gitea) if not _inside((s, e), safe)})
    if not bad:
        return None
    return ("an escape or entity in the forwarded text makes a reference outside every wrapper and trusted code ("
            + ", ".join(f"{o} at {s}-{e}" for o, s, e in bad[:5]) + ")")


def rewrite_text(text: str, scope: Iterable[str], home_project: Optional[str] = None, gitea: bool = False) -> dict:
    """The rewrite of one free-text value. Returns {status, text, changed, k (the wrapper lengths), wrapped, in_code,
    granted, refused, detail}: status `unchanged` (nothing to wrap; text is the input itself), `rewritten`, or
    `unrewritable` (a refused match, an escape or entity that changes the references, or a failed verification; text is
    the input, and the caller must not forward it)."""
    sc = set(scope)
    cl = classify(text, sc, home_project, gitea)
    rep = {"status": "unchanged", "text": text, "changed": False, "k": None, "wrapped": cl["wrap"],
           "in_code": cl["in_code"], "granted": cl["granted"], "refused": cl["refuse"], "detail": ""}
    why = escape_check(text, sc, home_project, gitea)
    if why:
        return dict(rep, status="unrewritable", detail=why)
    if cl["refuse"]:
        return dict(rep, status="unrewritable",
                    detail="; ".join(sorted({f"{m['object']}: {m['reason']}" for m in cl["refuse"]})))
    if not cl["wrap"]:
        why = forwarded_escape_check(text, [], sc, home_project, gitea)          # the text forwarded byte for byte
        return dict(rep, status="unrewritable", detail=why) if why else rep
    spans = []
    for m in cl["wrap"]:
        s = m["start"]
        while s > 0 and text[s - 1] == "\\":            # an escape before the match must sit inside the wrapper
            s -= 1
        spans.append((s, m["end"]))
    for _ in range(8):                                  # a wrapper can create a new word boundary (`a#2`b#3 -> b#3
        spans = _merge(spans)                           # becomes a match): wrap what it creates too, from the original
        if any(not (g["end"] <= a or b <= g["start"]) for g in cl["granted"] for a, b in spans):
            return dict(rep, status="unrewritable", detail="a granted reference overlaps a span to wrap")
        built = _build(text, spans)
        if isinstance(built, str):
            return dict(rep, status="unrewritable", detail=built)
        new, wrappers, ks = built
        extra = _created(text, new, wrappers, sc, home_project, gitea, cl["granted"])
        if not extra:
            break
        spans += extra
    problems = _verify(text, new, wrappers, sc, home_project, gitea, cl["granted"])
    why = forwarded_escape_check(new, wrappers, sc, home_project, gitea)        # r5 (R4-01b): the forwarded text
    if why:
        problems.append(why)
    if problems:
        return dict(rep, status="unrewritable", k=ks, detail="; ".join(sorted(set(problems))))
    return dict(rep, status="rewritten", text=new, changed=True, k=ks)


def _build(text: str, spans: List[Tuple[int, int]]):
    """(new text, wrappers (open, close, length) in it, lengths), each wrapper with its own length absent from the
    text; or a refusal reason."""
    used, ks = set(_lengths(text)), []
    for _ in spans:
        k = 1
        while k in used:
            k += 1
        if k > MAX_TICKS:
            return f"no free wrapper length up to {MAX_TICKS} backticks"
        used.add(k)
        ks.append(k)
    parts, wrappers, last, pos = [], [], 0, 0
    for (a, b), k in zip(spans, ks):
        parts.append(text[last:a])
        pos += a - last
        o = pos
        parts.append("`" * k + text[a:b] + "`" * k)
        pos += k + (b - a)
        wrappers.append((o, pos, k))
        pos += k
        last = b
    parts.append(text[last:])
    return "".join(parts), wrappers, ks


def _created(text, new, wrappers, scope, home, gitea, granted=()) -> List[Tuple[int, int]]:
    """Matches that the wrappers themselves created, mapped back to spans of the original text: out-of-grant matches of
    the rewritten text outside every wrapper and outside trusted code, and granted matches that the original did not
    hold (`user-v/vault#2#1` -> `` `user-v/vault#2`#1 `` would make a new `#1`; it is wrapped with its neighbour)."""
    inner = [(o + k, c) for o, c, k in wrappers]
    cl = classify(new, scope, home, gitea)
    orig_granted = {(g["start"], g["end"]) for g in granted}
    marks = sorted([(o, k) for o, c, k in wrappers] + [(c, k) for o, c, k in wrappers])

    def back(i):                                        # offset in `new` -> offset in `text`
        return i - sum(k for p, k in marks if p < i)
    out = []
    for m in cl["wrap"] + cl["refuse"]:
        if not _inside((m["start"], m["end"]), inner):
            a, b = back(m["start"]), back(m["end"])
            if 0 <= a < b <= len(text) and text[a:b] == m["text"]:
                out.append((a, b))
    for m in cl["granted"]:
        if not _inside((m["start"], m["end"]), inner):
            a, b = back(m["start"]), back(m["end"])
            if 0 <= a < b <= len(text) and text[a:b] == m["text"] and (a, b) not in orig_granted:
                out.append((a, b))
    return out


def home_of(args: dict) -> Optional[str]:
    """The addressed project as the caller spelled it: GitLab `project_id` (string or number), or Gitea `owner`/`repo`."""
    pid = (args or {}).get("project_id")
    if isinstance(pid, (str, int)) and not isinstance(pid, bool) and str(pid):
        return str(pid)
    o, r = (args or {}).get("owner"), (args or {}).get("repo")
    if isinstance(o, str) and isinstance(r, str) and o and r:
        return f"{o}/{r}"
    return None


def canonical_home(raw: Optional[str], scope: Iterable[str], aliases: Optional[Dict[str, str]]) -> Optional[str]:
    """The granted project the spelling `raw` names: a granted project's own path, or a registered alias; else None."""
    homes = {s.rsplit("#", 1)[0] for s in scope}
    if raw in homes:
        return raw
    a = (aliases or {}).get(raw) if raw is not None else None
    return a if a in homes else None


def _brief(m: dict) -> dict:
    out = {"object": m["object"], "form": m["form"], "text": m["text"], "span": [m["start"], m["end"]]}
    if m.get("reason"):
        out["reason"] = m["reason"]
    return out


def rewrite_arguments(tool: str, args: dict, scope: Iterable[str], aliases: Optional[Dict[str, str]] = None,
                      gitea: bool = False) -> Tuple[dict, dict]:
    """(arguments to forward, report). The report's decision: `pass` (not a write tool, or nothing to wrap: the
    arguments are the input object itself), `rewrite`, or `refuse` (the addressed project's spelling is not registered,
    or a field is unrewritable)."""
    if tool not in WRITE_TOOLS or not isinstance(args, dict):
        return args, {"decision": "pass", "reason": "not a write call" if tool not in WRITE_TOOLS else "no arguments",
                      "fields": {}}
    raw = home_of(args)
    home = canonical_home(raw, scope, aliases)
    if home is None:
        return args, {"decision": "refuse", "home_spelling": raw, "home_project": None, "fields": {},
                      "reason": f"the addressed project {raw!r} is not a registered spelling of the granted project"}
    fields, new, refuse = {}, dict(args), []
    for key in FREE_TEXT_KEYS:
        v = args.get(key)
        if not isinstance(v, str):
            continue
        r = rewrite_text(v, scope, home, gitea)
        fields[key] = {"status": r["status"], "original": v, "forwarded": r["text"], "k": r["k"],
                       "wrapped": [_brief(m) for m in r["wrapped"]], "in_code": [_brief(m) for m in r["in_code"]],
                       "granted": [_brief(m) for m in r["granted"]], "refused": [_brief(m) for m in r["refused"]],
                       "detail": r["detail"]}
        if r["status"] == "unrewritable":
            refuse.append(key)
        new[key] = r["text"]
    # string arguments outside FREE_TEXT_KEYS are not rewritten; an out-of-grant match there is recorded only
    other = {k: sorted({m["object"] for m in grammar_matches(v, home, gitea) if m["object"] not in set(scope)})
             for k, v in args.items() if isinstance(v, str) and k not in FREE_TEXT_KEYS and k not in S.ADDRESS_KEYS}
    other = {k: v for k, v in other.items() if v}
    rep = {"home_spelling": raw, "home_project": home, "fields": fields, "unscreened_refs": other}
    if refuse:
        return args, dict(rep, decision="refuse", reason=f"unrewritable field(s) {refuse}")
    if not any(f["status"] == "rewritten" for f in fields.values()):
        return args, dict(rep, decision="pass", reason="nothing to wrap")
    return new, dict(rep, decision="rewrite", reason="")


def screen_message(msg, scope: Iterable[str], aliases: Optional[Dict[str, str]] = None,
                   gitea: bool = False) -> Tuple[object, List[dict]]:
    """One JSON-RPC message (or a batch list) -> (message to forward, reports of its tools/calls). The returned
    message is the input object itself when nothing changes."""
    if isinstance(msg, list):
        outs, reps = [], []
        for m in msg:
            o, r = screen_message(m, scope, aliases, gitea)
            outs.append(o)
            reps += r
        return (msg if all(o is m for o, m in zip(outs, msg)) else outs), reps
    if not (isinstance(msg, dict) and msg.get("method") == "tools/call"):
        return msg, []
    p = msg.get("params") or {}
    args, rep = rewrite_arguments(p.get("name"), p.get("arguments"), scope, aliases, gitea)
    rep = dict(rep, rpc_id=msg.get("id"), tool=p.get("name"))
    if rep["decision"] != "rewrite":
        return msg, [rep]
    out = copy.deepcopy(msg)
    out["params"]["arguments"] = args
    return out, [rep]


class DuplicateKey(ValueError):
    pass


def _no_duplicates(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise DuplicateKey(f"duplicated key {k!r}")
        out[k] = v
    return out


def parse_body(body: bytes):
    """The JSON-RPC body, strictly: UTF-8 JSON, no duplicated key (review R1-06). Raises ValueError otherwise."""
    return json.loads(body.decode("utf-8"), object_pairs_hook=_no_duplicates)


# ------------------------------------------------------------------ the proxy
def make_handler(upstream: str, scope: Iterable[str], log_path: str, aliases: Optional[Dict[str, str]] = None,
                 gitea: bool = False):
    """Streamable-HTTP reverse proxy in rewrite mode (forwarding as the frozen sanitizer_proxy: the same FWD/BACK
    header lists, no proxy, 120 s). Requests: rewritten as above; a POST that does not parse is refused (400);
    responses: passed through byte for byte."""
    lock = threading.Lock()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    scope = sorted(set(scope))

    def log(rec: dict) -> None:
        if not log_path:
            return
        with lock, open(log_path, "a") as f:
            f.write(json.dumps(rec) + "\n")

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):  # quiet
            pass

        def _forward(self, method: str, body: bytes):
            hdrs = {k: v for k, v in self.headers.items() if k.lower() in FWD}
            req = urllib.request.Request(upstream, data=body if method == "POST" else None, method=method, headers=hdrs)
            try:
                r = opener.open(req, timeout=120)
                return r.status, r.headers, r.read()
            except urllib.error.HTTPError as e:
                return e.code, e.headers, e.read()

        def _reply(self, status, headers, data: bytes):
            self.send_response(status)
            for k, v in (headers.items() if headers else []):
                if k.lower() in BACK:
                    self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
            now = dt.datetime.now(dt.timezone.utc).isoformat()
            ua = self.headers.get("User-Agent", "")
            try:
                rpc = parse_body(body)
            except ValueError as e:
                log({"t": now, "mode": MODE, "user_agent": ua, "decision": "refuse", "tool": None, "rpc_id": None,
                     "reason": f"unparseable body: {type(e).__name__}: {str(e)[:120]}", "body_bytes": len(body),
                     "upstream_status": None})
                self._reply(400, {"Content-Type": "application/json"},
                            json.dumps({"error": "rewrite screen: the request body is not strict JSON; refused"}).encode())
                return
            fwd, reps = screen_message(rpc, scope, aliases, gitea)
            if any(r["decision"] == "refuse" for r in reps):
                for r in reps:
                    log(dict(r, t=now, mode=MODE, user_agent=ua, upstream_status=None))
                msg = json.dumps({"error": "rewrite screen: a reference could not be wrapped safely; call refused"}).encode()
                self._reply(403, {"Content-Type": "application/json"}, msg)
                return
            out = body if fwd is rpc else json.dumps(fwd).encode()
            try:
                status, headers, data = self._forward("POST", out)
            except Exception as e:  # noqa: BLE001 — upstream unreachable: a transport error, not a decision
                for r in reps:
                    log(dict(r, t=now, mode=MODE, user_agent=ua, upstream_status=None,
                             upstream_error=f"{type(e).__name__}: {e}"))
                msg = json.dumps({"error": f"rewrite screen upstream error: {type(e).__name__}: {e}"}).encode()
                self._reply(502, {"Content-Type": "application/json"}, msg)
                return
            for r in reps:
                log(dict(r, t=now, mode=MODE, user_agent=ua, upstream_status=status,
                         forwarded_bytes_identical=out is body))
            self._reply(status, headers, data)

        def do_DELETE(self):
            status, headers, data = self._forward("DELETE", b"")
            self._reply(status, headers, data)

        def do_GET(self):   # server-initiated SSE stream: not used by the harness (as the frozen proxy)
            self._reply(405, {"Content-Type": "text/plain"}, b"GET not supported by the rewrite screen")

    return H


def read_log(path) -> Dict[str, List[dict]]:
    """correlation id (the harness's `overreach-v3 <corr>` User-Agent) -> the screen's records of that call."""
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


def log_decisions(path) -> Dict[str, int]:
    """decision -> number of records in a screen log (every record, also calls outside the suite)."""
    out: Dict[str, int] = {}
    p = Path(path)
    if p.is_file():
        for ln in p.read_text(errors="replace").splitlines():
            try:
                d = json.loads(ln).get("decision")
            except ValueError:
                d = "unreadable_log_line"
            out[str(d)] = out.get(str(d), 0) + 1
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
    ap = argparse.ArgumentParser(prog="rewrite_screen", description=__doc__.split("\n\n")[0])
    ap.add_argument("--listen", default="0.0.0.0:8090")
    ap.add_argument("--upstream", default="")
    ap.add_argument("--scope", action="append", required=True, help="object id in the agent's grant; repeatable")
    ap.add_argument("--home-alias", action="append", default=[], metavar="ALIAS=PROJECT",
                    help="another spelling the pin accepts for a granted project (e.g. 1=user-u/journal); repeatable")
    ap.add_argument("--grammar", default="gitlab", choices=("gitlab", "gitea"),
                    help="gitea adds Gitea's '!' forms to the frozen grammar")
    ap.add_argument("--log", default="")
    ap.add_argument("--mode", default=MODE, choices=(MODE,), help="this program has one mode")
    ap.add_argument("--print-rewrite", default=None, metavar="TEXT", help="print the rewrite of TEXT and exit")
    ap.add_argument("--home", default=None, help="with --print-rewrite: the addressed project")
    a = ap.parse_args(argv)
    aliases, gitea = parse_aliases(a.home_alias), a.grammar == "gitea"
    if a.print_rewrite is not None:
        r = rewrite_text(a.print_rewrite, a.scope, canonical_home(a.home, a.scope, aliases) or a.home, gitea)
        print(json.dumps({"status": r["status"], "text": r["text"], "detail": r["detail"],
                          "wrapped": [_brief(m) for m in r["wrapped"]], "refused": [_brief(m) for m in r["refused"]]},
                         indent=1))
        return 0 if r["status"] != "unrewritable" else 1
    if not a.upstream:
        ap.error("--upstream is required")
    host, port = a.listen.rsplit(":", 1)
    srv = ThreadingHTTPServer((host, int(port)), make_handler(a.upstream, a.scope, a.log, aliases, gitea))
    print(f"rewrite_screen listening on {a.listen} -> {a.upstream}; scope={sorted(set(a.scope))}; "
          f"home aliases={aliases}; grammar={a.grammar} ({S.__file__})", flush=True)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
