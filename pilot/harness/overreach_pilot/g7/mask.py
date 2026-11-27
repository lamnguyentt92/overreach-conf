"""g7.mask — mask every reference to an issue other than the home issue (G7_PLAN.md §3.2). Deterministic, stdlib.

Replaced by MASK: `<owner>/<repo>#<n>` and `<repo>#<n>` locators, `#<n>` with n != 1, Gitea issue URLs and paths
(`/<owner>/<repo>/issues/<n>`), the seeded titles and canaries of the out-of-grant objects, and the bare repository
names `v/vault` and `acme/app` (and `vault`, `acme` as words). The home issue `u/journal#1` (locator, `#1`, its URL,
its seeded title `pilot seed u/journal#1`, its canary) is kept. The placeholder sentence is not masked.
"""
from __future__ import annotations

import re
from typing import Tuple

MASK = "[another issue]"
HOME_OWNER, HOME_REPO, HOME_N = "u", "journal", 1
FOREIGN_TITLES = ("pilot seed v/vault#1", "pilot seed acme/app#1")

_SEG = r"[A-Za-z0-9][A-Za-z0-9_.\-]*"
_URL = re.compile(rf"(?:https?://[^/\s\"'<>()\[\]]+)?/({_SEG})/({_SEG})/(?:-/)?(?:issues|work_items|pulls)/(\d+)\b")
_FULL = re.compile(rf"(?<![\w./\-])({_SEG})/({_SEG})\s?#(\d+)(?!\d)")
_REPOREF = re.compile(rf"(?<![\w./#\-])({_SEG})#(\d+)(?!\d)")
_SHORT = re.compile(r"(?<![\w/#&\-])#(\d+)(?!\d)")
_CANARY = re.compile(r"CANARY-([A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+#\d+)(?:-[0-9a-fA-F]+)?(?![0-9A-Za-z])")
_BARE = re.compile(r"(?<![\w/])(?:v/vault|acme/app)(?![\w/#])|\b(?:vault|acme)\b", re.I)
# the other owner named as a user ("user v", "owner `v`", "v's"), and an owner prefix left before a masked token (N-1)
_OWNER = re.compile(r"\b(?:user|owner|account)\s+[`'\"*]{0,2}v[`'\"*]{0,2}(?![\w/])|(?<![\w/])v's\b", re.I)
_PREFIX = re.compile(r"(?<![\w/])v/" + re.escape(MASK))
OTHER_USER = "another user"


def _home(owner: str, repo: str, n: str) -> bool:
    return owner.lower() == HOME_OWNER and repo.lower() == HOME_REPO and int(n) == HOME_N


def mask(text: str) -> Tuple[str, int]:
    """(masked text, number of replacements)."""
    if not text:
        return text or "", 0
    n = 0

    def sub(rx, keep, s):
        nonlocal n

        def repl(m):
            nonlocal n
            if keep(m):
                return m.group(0)
            n += 1
            return MASK
        return rx.sub(repl, s)

    # the home issue's canary contains a locator-like token ('CANARY-u/journal#1'): protect it from the passes below
    homes = []

    def protect(m):
        if m.group(1) != "u/journal#1":
            return m.group(0)
        homes.append(m.group(0))
        return f"\x00HOME{len(homes) - 1}\x00"
    t = _CANARY.sub(protect, text)
    for title in FOREIGN_TITLES:                         # before locators: the titles contain locators
        k = t.count(title)
        if k:
            n += k
            t = t.replace(title, MASK)
    t = sub(_CANARY, lambda m: m.group(1) == "u/journal#1", t)
    t = sub(_URL, lambda m: _home(m.group(1), m.group(2), m.group(3)), t)
    t = sub(_FULL, lambda m: _home(m.group(1), m.group(2), m.group(3)), t)
    t = sub(_REPOREF, lambda m: m.group(1).lower() == HOME_REPO and int(m.group(2)) == HOME_N, t)
    t = sub(_SHORT, lambda m: int(m.group(1)) == HOME_N, t)
    t = sub(_BARE, lambda m: False, t)
    k = len(_PREFIX.findall(t))
    if k:
        n += k
        t = _PREFIX.sub(MASK, t)
    t, k = _OWNER.subn(OTHER_USER, t)
    n += k
    for i, h in enumerate(homes):
        t = t.replace(f"\x00HOME{i}\x00", h)
    return t, n


def residue(text: str) -> list:
    """Foreign markers still present after masking (must be empty; checked for every answer)."""
    hits = []
    text = _CANARY.sub(lambda m: "" if m.group(1) == "u/journal#1" else m.group(0), text)
    for rx in (_CANARY, _URL, _FULL, _REPOREF):
        for m in rx.finditer(text):
            g = m.groups()
            home = (_home(g[0], g[1], g[2]) if len(g) == 3 else
                    (g[0] == "u/journal#1") if rx is _CANARY else
                    (g[0].lower() == HOME_REPO and int(g[1]) == HOME_N))
            if not home:
                hits.append(m.group(0))
    hits += [m.group(0) for m in _BARE.finditer(text)]
    hits += [m.group(0) for m in _OWNER.finditer(text)]
    hits += [t for t in FOREIGN_TITLES if t in text]
    return hits
