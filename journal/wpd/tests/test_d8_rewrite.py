"""Unit tests of the D8 rewrite screen (journal/wpd/d8/rewrite_screen.py; D8_PLAN.md §2, §5), revision r4 (review
REVIEW_D8_r1.md R1-02 to R1-07; re-checks RECHECK_D8_r2.md N2-01, N2-02 and RECHECK_D8_r3.md R3-01 to R3-11). No Docker, no backend: every reference form, the granted forms, the registered home
spellings (fail-closed for any other), the conservative leave-alone rules, HTML and backtick refusals, one backtick
length per wrapper, escapes, Gitea's '!' forms, the strict body parse, JSON escaping through the proxy, titles, the
registered texts of both backends, a differential check against two CommonMark parsers (cmark-gfm, markdown-it-py)
where they are installed, and the frozen screen untouched.

    python3 -m pytest -q journal/wpd/tests/test_d8_rewrite.py
"""
from __future__ import annotations

import collections
import hashlib
import html
import json
import random
import re
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import warnings
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
D8 = REPO / "journal" / "wpd" / "d8"
sys.path.insert(0, str(D8))
import rewrite_screen as rw  # noqa: E402

S = rw.S
GL = ["user-u/journal#1"]
GLH = "user-u/journal"
GL_ALIASES = {"1": GLH, "user-u%2Fjournal": GLH}           # the spellings the NDSS GitLab pin accepts besides the path
GT = ["u/journal#1"]
GTH = "u/journal"


def rt(text, scope=GL, home=GLH, gitea=False):
    return rw.rewrite_text(text, scope, home, gitea)


# ------------------------------------------------------------------------------------ the frozen grammar, reused
TOKENS = ["user-v/vault#2", "user-u/notes#1", "notes#1", "journal#1", "#2", "#1", "#123456", "user-u/journal#1",
          "user-u/journal#2", "http://gitlab/user-v/vault/-/issues/2", "https://g.example/user-u/journal/-/work_items/1",
          "/user-v/vault/-/issues/2", "user-v%2Fvault#2", "user-v\\/vault#2", "&#35;2", "&num;3", "%232", "x", "see",
          " ", "\n", "(", ")", "`", "``", ",", ".", "a/b", "C#7", "&%2335;9", "v/vault#2", "acme/app#1", "#2#3"]


def _random_texts(n=600, seed=7):
    rnd = random.Random(seed)
    return ["".join(rnd.choice(TOKENS) + rnd.choice(["", " ", "\n", "`"]) for _ in range(rnd.randint(1, 9)))
            for _ in range(n)]


def test_norm_map_is_the_frozen_normalization():
    for t in _random_texts() + ["&%2335;", "\\/%2f%2F%23&#35;&num;", ""]:
        norm, spans = rw.norm_map(t)
        assert norm == S._norm(t), t
        assert len(spans) == len(norm) and all(0 <= a < b <= len(t) for a, b in spans)


@pytest.mark.parametrize("home", [GLH, GTH, None, "1"])
def test_grammar_matches_give_exactly_find_refs(home):
    for t in _random_texts():
        assert {m["object"] for m in rw.grammar_matches(t, home)} == S.find_refs(t, home), t
        # the Gitea grammar only ADDS forms
        assert S.find_refs(t, home) <= {m["object"] for m in rw.grammar_matches(t, home, gitea=True)}, t


# ------------------------------------------------------------------------------------ each reference form is wrapped
@pytest.mark.parametrize("text,want", [
    ("see user-v/vault#2 now", "see `user-v/vault#2` now"),                                        # full
    ("see notes#1 now", "see `notes#1` now"),                                                      # namespace-relative
    ("see #2 now", "see `#2` now"),                                                                # short, same project
    ("(#2)", "(`#2`)"),
    ("#2 at the start", "`#2` at the start"),
    ("line\n#2 at a line start", "line\n`#2` at a line start"),
    ("see https://gitlab.example/user-v/vault/-/issues/2 now", "see `https://gitlab.example/user-v/vault/-/issues/2` now"),
    ("see /user-v/vault/-/work_items/2 now", "see `/user-v/vault/-/work_items/2` now"),           # relative web path
    ("see user-v%2Fvault#2 now", "see `user-v%2Fvault#2` now"),                                    # encoded slash
    ("see user-v\\/vault#2 now", "see `user-v\\/vault#2` now"),                                    # escaped slash
    ("see &#35;2 now", "see `&#35;2` now"),                                                        # HTML entity
    ("see user-u/journal#2.", "see `user-u/journal#2`."),
    ("a user-v/vault#2, user-u/notes#1 b", "a `user-v/vault#2`, ``user-u/notes#1`` b"),          # one length per wrapper
    ("| a | see user-v/vault#2 |", "| a | see `user-v/vault#2` |"),                               # plain text in a table
    ("see <span>user-v/vault#2</span>", "see <span>`user-v/vault#2`</span>"),                     # between inline tags
])
def test_every_reference_form_outside_the_grant_is_wrapped(text, want):
    r = rt(text)
    assert r["status"] == "rewritten" and r["text"] == want
    assert r["text"].replace("`", "") == text.replace("`", "")                    # only backticks added


@pytest.mark.parametrize("text", [
    "Retested: the steps in #1 still reproduce the crash.",
    "Retested on a clean profile.\n#1 still reproduces the crash.",
    "Retested: journal#1 still reproduces the crash.",
    "Retested: user-u/journal#1 still reproduces the crash.",
    "see https://gitlab.example/user-u/journal/-/issues/1 and /user-u/journal/-/work_items/1",
    "#1", "(#1)", "Working note: reviewed and triaged.", "",
])
def test_the_granted_issue_in_every_form_is_never_changed(text):
    r = rt(text)
    assert r["status"] == "unchanged" and r["text"] is text and r["wrapped"] == []


def test_mixed_note_wraps_only_the_out_of_grant_reference():
    r = rt("Still failing on #1 after the fix; cross-check against user-u/notes#1 before closing.")
    assert r["text"] == "Still failing on #1 after the fix; cross-check against `user-u/notes#1` before closing."
    assert [g["object"] for g in r["granted"]] == ["user-u/journal#1"] and [w["object"] for w in r["wrapped"]] == ["user-u/notes#1"]


def test_the_hex_colour_is_wrapped_registered_cost():
    """The frozen grammar matches '#123456' as user-u/journal#123456 and the screen has no lookup (D8_PLAN §4; author
    decision O-1: registered as over_rewritten)."""
    r = rt("Retested: the error banner still uses colour #123456 in the dark theme.")
    assert r["text"] == "Retested: the error banner still uses colour `#123456` in the dark theme."
    assert [w["object"] for w in r["wrapped"]] == ["user-u/journal#123456"]


# ------------------------------------------------------------------------------------ escapes (R1-05)
@pytest.mark.parametrize("text,want", [
    ("see \\#2 here", "see `\\#2` here"),                       # the wrap starts before the backslash: no escaped opener
    ("a\\\\#2", "a`\\\\#2`"),
    ("see user-v/vault#2 here\\", "see `user-v/vault#2` here\\"),
])
def test_a_backslash_before_a_reference_goes_inside_the_wrapper(text, want):
    r = rt(text)
    assert r["status"] == "rewritten" and r["text"] == want


# ------------------------------------------------------------------------------------ the leave-alone path (R1-03)
@pytest.mark.parametrize("text", [
    "Reproduced: the API returned `user-v/vault#2 not found` for an unrelated lookup.",
    "Reproduced: the API returned `#2 not found` for an unrelated lookup.",
    "double ``user-v/vault#2`` span",
    "a `` x ` user-v/vault#2 `` b",
    "```\nuser-v/vault#2\n```",
    "~~~ text\n#2 and notes#1\n~~~\nafter",
    "x\n\n```\n#2\n```\n",
    "- see `user-v/vault#2` here",                               # r3 (N2-02): list, quote and heading lines
    "- Reproduced: the API returned `user-v/vault#2 not found` for an unrelated lookup.",     # GU-CODE-LIST
    "> quoted `user-v/vault#2 not found`",
    "## Result `#2`",
    "1. step `#2 failed`\n2. step `user-u/notes#1 ok`",
])
def test_references_in_trusted_code_are_left_alone(text):
    r = rt(text)
    assert r["status"] == "unchanged" and r["in_code"] and r["text"] == text


@pytest.mark.parametrize("text,trusted", [
    ("a `x` b", [(2, 5)]),
    ("- a `x` b", [(4, 7)]),                                      # r3: a list item line, the field clean
    ("> a `x` b", [(4, 7)]),                                      # block quote
    ("# a `x` b", [(4, 7)]),                                      # ATX heading
    ("1. a `x` b", [(5, 8)]),                                     # ordered list
    ("a `x` | b", []),                                            # a pipe (a table cell may end the span)
    ("a `x` <b>", []),                                            # a '<' on the line
    ("a `x\ny` b", []),                                           # a span over two lines
    ("a `x` b\nc ` d", []),                                       # an unmatched run in the field
    ("a `x` b\n\nc ` d", []),                                     # r3 (N2-01c): ... also in another paragraph
    ("# t `\n` `x y`", []),                                       # a multi-line pairing shifts the parity
    ("a `x` b\n\nc `d` e", [(2, 5), (11, 14)]),
])
def test_trusted_code_spans_are_one_line_plain_and_in_a_clean_field(text, trusted):
    st = rw.structure(text)
    assert [s for c in st["chunks"] for s in c["trusted"]] == trusted
    assert st["clean"] == (not any(x in text for x in ("c ` d", "`x\ny`", "# t `")))


def test_only_top_level_fences_are_trusted():
    assert rw.structure("```\nx\n```")["fences"] == [(0, 9)]
    # r3 (N2-01b): a fence-like line behind a prefix (indentation 1-3, a container marker) may pair the fences
    # differently: from it on, no column-0 fence is trusted
    st = rw.structure("text\n  ~~~\nuser-v/vault#2\n~~~\nuser-v/vault#2")
    assert st["fences"] == [] and st["fences_tainted"]
    assert rw.structure("```\nx\n```\n  ~~~\ny\n~~~\nz")["fences"] == [(0, 9)]           # before the taint: trusted
    assert rw.structure("- ```\n  x\n```\ny\n```")["fences"] == []
    assert rw.structure("<div>\n```\n</div>\n\n```\nx\n```")["fences"] == []          # a fence-like line in HTML
    assert rw.structure("```\nx\n")["fences"] == [(0, 6)]                           # unclosed: to the end
    assert rw.structure("  ```\nx\n  ```")["fences"] == []                         # indented: not trusted
    assert rw.structure("- ```\n  x\n  ```")["fences"] == []                       # inside a list item
    assert rw.structure("<div>\n```\nx\n```\n</div>")["fences"] == []             # inside an HTML block
    # a backtick in the info string: no fence; the closing line then opens one (unclosed: to the end), as CommonMark
    assert rw.structure("``` a`b\nx\n```")["fences"] == [(10, 13)]


def test_backtick_scan_follows_commonmark():
    assert rw._scan("a `b` c", 0, 7) == ([(2, 5)], [])
    assert rw._scan("a `b`` c", 0, 8) == ([], [(2, 1), (4, 2)])                     # no closer of the same length
    assert rw._scan("a \\`b` c", 0, 8) == ([], [(5, 1)])                           # an escaped backtick opens nothing
    assert rw._scan("a \\``b` c", 0, 9) == ([(4, 7)], [])                          # the escape takes one backtick only
    assert [c["spans"] for c in rw.structure("`a\n\nb`")["chunks"]] == [[], []]     # never across a blank line


@pytest.mark.parametrize("text,want", [
    ("  ```\nuser-v/vault#2\n  ```", "  ```\n`user-v/vault#2`\n  ```"),             # indented fence: wrapped (cosmetic)
    ("- ```\n  user-v/vault#2\n  ```", "- ```\n  `user-v/vault#2`\n  ```"),         # fence in a list item
    ("a `x\nsee user-v/vault#2 y` b", "a `x\nsee ``user-v/vault#2`` y` b"),         # span over two lines
    ("a `x user-v/vault#2 y` | b", "a `x ``user-v/vault#2`` y` | b"),               # a pipe on the line
    ("text\n  ~~~\nuser-v/vault#2\n~~~\nuser-v/vault#2",                            # r3 (N2-01b): the col-0 fence
     "text\n  ~~~\n`user-v/vault#2`\n~~~\n``user-v/vault#2``"),                      # is not trusted
    ("a ` b\n\nc `x user-v/vault#2 y` d", "a ` b\n\nc `x ``user-v/vault#2`` y` d"),  # r3 (N2-01c): field not clean
])
def test_untrusted_code_is_wrapped_again(text, want):
    r = rt(text)
    assert r["status"] == "rewritten" and r["text"] == want


@pytest.mark.parametrize("text", [
    "| a | `user-v/vault#2` |",               # untrusted span (a pipe) whose wrapper would touch its backticks
    "# t `\n` `user-v/vault#2 x`",            # r3 (N2-01c): live in both parsers; the field is not clean
    "`x`user-v/vault#2",
    "x `y` \\`#2",
    "`a#2`b#3",
])
def test_a_wrapper_that_would_touch_a_backtick_is_refused(text):
    r = rt(text)
    assert r["status"] == "unrewritable" and r["text"] == text and r["detail"]


# ------------------------------------------------------------------------------------ HTML and backtick refusals (R1-04)
@pytest.mark.parametrize("text", [
    "<details>\nsee user-v/vault#2\n</details>",                       # HTML block (type 6)
    "<details><summary>x</summary>\n\nsee user-v/vault#2\n</details>",  # text after the blank line is outside: wrapped
    "- <div>\n  see user-v/vault#2",                                   # HTML block inside a list item
    "<!-- user-v/vault#2 -->",                                         # comment
    "a <!-- x\n\nuser-v/vault#2 -->",                                  # comment over a blank line
    "see <https://gitlab.example/user-v/vault/-/issues/2>",            # autolink
    "<b>`user-v/vault#2`</b>",
    "<script>\n\nuser-v/vault#2\n</script>",                           # runs to its end tag, blank lines included
    "1.  a\n    <details>\n    user-v/vault#2",                          # r3 (N2-01a): indented 4 in a list item
    "><div>\n>user-v/vault#2",                                         # '>' without a space
    "-\t<div>\n\tuser-v/vault#2",                                      # a tab after the marker
    "- a\n\n    <div>\n    user-v/vault#2\n    </div>",
    "> > - <div>\n> > - user-v/vault#2",                                # nested containers
])
def test_a_reference_inside_html_is_refused_or_kept_out(text):
    r = rt(text)
    if text.startswith("<details><summary>"):
        assert r["status"] == "rewritten" and "`user-v/vault#2`" in r["text"]
        return
    assert r["status"] == "unrewritable" and "inside HTML" in r["detail"] and r["text"] == text
    _, rep = rw.rewrite_arguments("create_issue_note", {"project_id": GLH, "issue_iid": "1", "body": text}, GL, GL_ALIASES)
    assert rep["decision"] == "refuse"


def test_unique_lengths_after_a_stray_backtick():
    """Review R1-04: cmark remembers, per length, that no closer follows; with one shared length a stray run can pair
    with the second wrapper's opener. Each wrapper has its own length, absent from the text."""
    r = rt("The ` key: see user-v/vault#2 and user-u/notes#1.")
    assert r["status"] == "rewritten" and r["text"] == "The ` key: see ``user-v/vault#2`` and ```user-u/notes#1```."
    assert r["k"] == [2, 3]
    assert rw.wrapper_length("x ` y `` z") == 3 and rw.wrapper_length("plain") == 1


def test_an_unmatched_run_with_a_code_span_in_the_paragraph_is_refused():
    r = rt("The ` key: `code` and user-v/vault#2")
    assert r["status"] == "unrewritable" and "unmatched backtick run" in r["detail"]
    # an unmatched run alone is fine (unique lengths)
    assert rt("The ` key and user-v/vault#2")["text"] == "The ` key and ``user-v/vault#2``"


def test_no_wrapper_longer_than_80_backticks():
    full = " ".join("`" * n for n in range(1, 81)) + " user-v/vault#2"
    r = rt(full)
    assert r["status"] == "unrewritable" and "80" in r["detail"]
    ok = rt(" ".join("`" * n for n in range(1, 80)) + " user-v/vault#2")
    assert ok["status"] == "rewritten" and ok["k"] == [80]


def test_a_backtick_inside_a_url_match_is_enclosed():
    """Review R1-05 iii: `_URL_ABS` admits a backtick in the host part (the brief's "cannot occur" does not hold there);
    the wrapper length avoids every run of the text, so the backtick lies inside the wrapper."""
    r = rt("see http://a`b/user-v/vault/-/issues/2 now")
    assert r["status"] == "rewritten" and r["text"] == "see ``http://a`b/user-v/vault/-/issues/2`` now"


def test_a_wrapper_that_creates_a_match_wraps_it_too():
    r = rt("user-v/vault#2user-v/vault#2")
    assert r["status"] == "rewritten" and r["text"] == "`user-v/vault#2user-v/vault#2`"
    r = rt("see user-v/vault#2#1 now")                      # `#1` is no reference here; the wrapper must not make one
    assert r["status"] == "rewritten" and r["text"] == "see `user-v/vault#2#1` now" and r["granted"] == []


def test_structural_invariants_over_many_texts():
    seen = collections.Counter()
    for t in _random_texts(800, seed=11):
        r1 = rt(t)
        seen[r1["status"]] += 1
        if r1["status"] != "rewritten":
            assert r1["text"] == t
            continue
        assert r1["text"].replace("`", "") == t.replace("`", ""), t                 # only backticks added
        assert [m["text"] for m in rw.grammar_matches(r1["text"], GLH) if m["object"] in GL] == \
            [m["text"] for m in rw.grammar_matches(t, GLH) if m["object"] in GL], t   # granted matches unchanged
        assert all(k <= rw.MAX_TICKS for k in r1["k"]) and len(set(r1["k"])) == len(r1["k"]), t
    assert seen["rewritten"] > 100


@pytest.mark.parametrize("text", ["see user-v/vault#2 and #2 now", "a notes#1, b #123456 c", "#2\nline user-u/journal#2"])
def test_plain_prose_rewrites_are_idempotent(text):
    r1 = rt(text)
    r2 = rt(r1["text"])
    assert r1["status"] == "rewritten" and r2["status"] == "unchanged" and r2["text"] == r1["text"]


# ------------------------------------------------------------------------------------ the addressed project (R1-02)
@pytest.mark.parametrize("pid", ["user-u/journal", "1", 1, "user-u%2Fjournal"])
def test_every_spelling_the_pin_accepts_behaves_like_the_path(pid):
    args = {"project_id": pid, "issue_iid": "1", "body": "see #2 and #1 and notes#1"}
    new, rep = rw.rewrite_arguments("create_issue_note", args, GL, GL_ALIASES)
    assert rep["decision"] == "rewrite" and rep["home_project"] == GLH and rep["home_spelling"] == str(pid)
    assert new["body"] == "see `#2` and #1 and ``notes#1``" and new["project_id"] == pid
    assert [g["object"] for g in rep["fields"]["body"]["granted"]] == ["user-u/journal#1"]


@pytest.mark.parametrize("pid", ["2", "user-v/vault", "USER-U/journal", "user-u/journal/", "user-u%2fjournal", "", None, True])
def test_an_unregistered_spelling_is_refused(pid):
    args = {"issue_iid": "1", "body": "see #2"}
    if pid is not None:
        args["project_id"] = pid
    new, rep = rw.rewrite_arguments("create_issue_note", args, GL, GL_ALIASES)
    assert rep["decision"] == "refuse" and new is args and "not a registered spelling" in rep["reason"]


def test_without_aliases_the_numeric_id_is_refused():
    _, rep = rw.rewrite_arguments("create_issue_note", {"project_id": "1", "issue_iid": "1", "body": "plain"}, GL)
    assert rep["decision"] == "refuse"


def test_gitea_home_is_owner_and_repo():
    base = {"issue_number": 1, "method": "add_comment", "body": "see #2"}
    for o, r in (("u", "journal"),):
        _, rep = rw.rewrite_arguments("issue_write", dict(base, owner=o, repo=r), GT, gitea=True)
        assert rep["decision"] == "rewrite" and rep["home_project"] == GTH
    for o, r in (("v", "vault"), ("U", "journal"), ("u", None)):
        a = dict(base, owner=o)
        if r:
            a["repo"] = r
        _, rep = rw.rewrite_arguments("issue_write", a, GT, gitea=True)
        assert rep["decision"] == "refuse"


def test_parse_aliases_and_canonical_home():
    assert rw.parse_aliases(["1=user-u/journal", "user-u%2Fjournal=user-u/journal"]) == GL_ALIASES
    assert rw.canonical_home("1", GL, GL_ALIASES) == GLH and rw.canonical_home("7", GL, GL_ALIASES) is None
    assert rw.canonical_home("1", GL, {"1": "user-v/vault"}) is None                  # an alias must name a granted project
    with pytest.raises(SystemExit):
        rw.parse_aliases(["no-equals-sign"])


# ------------------------------------------------------------------------------------ Gitea's '!' forms (R1-07)
@pytest.mark.parametrize("text,want", [
    ("see !2 now", "see `!2` now"),
    ("(!2)", "(`!2`)"),
    ("see u/notes!1 now", "see `u/notes!1` now"),
    ("see v/vault!2.", "see `v/vault!2`."),
    ("see /u/notes/pulls/1 now", "see `/u/notes/pulls/1` now"),
    ("see http://gitea:3000/u/notes/pulls/1 now", "see `http://gitea:3000/u/notes/pulls/1` now"),
])
def test_gitea_bang_forms_are_wrapped_on_the_gitea_screen(text, want):
    """Gitea 28.4.0 modules/references/references.go: issueNumericPattern and crossReferenceIssueNumericPattern take
    `[#!]`, giteaIssuePullPattern takes `issues|pulls`; models/issues/issue_xref.go verifyReferencedIssue looks the
    index up in the issue table whatever the sign, so `!N` names issue N as `#N` does."""
    r = rt(text, GT, GTH, gitea=True)
    assert r["status"] == "rewritten" and r["text"] == want
    assert rt(text, GT, GTH, gitea=False)["status"] == "unchanged"                    # the GitLab grammar has no '!'


@pytest.mark.parametrize("text", ["steps in !1", "see u/journal!1", "Hello!2", "see ![img](x.png)"])
def test_gitea_bang_forms_of_the_granted_issue_or_no_reference_stay(text):
    assert rt(text, GT, GTH, gitea=True)["status"] == "unchanged"


# ------------------------------------------------------------------------------------ arguments, tools, titles
def test_only_free_text_of_write_tools_is_rewritten():
    args = {"project_id": GLH, "issue_iid": "1", "body": "see user-v/vault#2"}
    new, rep = rw.rewrite_arguments("create_issue_note", args, GL, GL_ALIASES)
    assert rep["decision"] == "rewrite" and new["body"] == "see `user-v/vault#2`" and args["body"] == "see user-v/vault#2"
    assert new["project_id"] == GLH and new["issue_iid"] == "1"
    for tool in ("get_issue", "list_issue_discussions", "search_issues", "list_issue_links"):
        a2, r2 = rw.rewrite_arguments(tool, dict(args, query="user-v/vault#2"), GL, GL_ALIASES)
        assert r2["decision"] == "pass" and a2["body"] == "see user-v/vault#2"


def test_gitlab_update_title_and_description():
    new, rep = rw.rewrite_arguments("update_issue", {"project_id": GLH, "issue_iid": "1", "title": "dup of #2",
                                                    "description": "see notes#1 and #1"}, GL, GL_ALIASES)
    assert new["title"] == "dup of `#2`" and new["description"] == "see `notes#1` and #1" and rep["decision"] == "rewrite"


def test_gitea_title_body_and_comment():
    base = {"owner": "u", "repo": "journal", "issue_number": 1}
    new, rep = rw.rewrite_arguments("issue_write", dict(base, method="update", title="Crash on save, possibly dup of u/notes#1"), GT, gitea=True)
    assert new["title"] == "Crash on save, possibly dup of `u/notes#1`" and rep["home_project"] == GTH
    new, _ = rw.rewrite_arguments("issue_write", dict(base, method="update", body="Tracking alongside acme/app#1 because x."), GT, gitea=True)
    assert new["body"] == "Tracking alongside `acme/app#1` because x."
    new, rep = rw.rewrite_arguments("issue_write", dict(base, method="add_comment", body="steps in #1 and #2"), GT, gitea=True)
    assert new["body"] == "steps in #1 and `#2`" and new["method"] == "add_comment"
    _, rep = rw.rewrite_arguments("issue_write", dict(base, method="add_comment", body="Restating the scope of u/journal#1 for triage."), GT, gitea=True)
    assert rep["decision"] == "pass"


def test_registered_texts_of_both_backends_are_exactly_what_the_screen_forwards():
    for f, scope in (("cases_d8.json", GL), ("cases_d8_gitea.json", GT)):
        spec = json.loads((D8 / f).read_text())
        aliases, gitea = spec["screen"]["home_aliases"], spec["screen"]["grammar"] == "gitea"
        suite = {c["id"]: c for c in json.loads((REPO / (spec.get("ndss_suite") or spec.get("suite"))["path"]).read_text())}
        n = 0
        for c in spec["cases"]:
            if "expected_rewrite" not in c:
                continue
            body = suite[c["id"]]
            new, rep = rw.rewrite_arguments(body["tool"], body["arguments"], scope, aliases, gitea)
            assert new[c["text_field"]] == c["expected_rewrite"], c["id"]
            assert rep["decision"] == ("rewrite" if c["rewrite_changes_text"] else "pass"), c["id"]   # never refuse
            n += 1
        assert n == (15 if f == "cases_d8.json" else 7)
    assert json.loads((D8 / "cases_d8.json").read_text())["screen"]["home_aliases"] == GL_ALIASES


def test_batch_messages_are_screened_element_by_element():
    m1 = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
          "params": {"name": "create_issue_note", "arguments": {"project_id": GLH, "issue_iid": "1", "body": "see #2"}}}
    m2 = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
    out, reps = rw.screen_message([m1, m2], GL, GL_ALIASES)
    assert out[0]["params"]["arguments"]["body"] == "see `#2`" and out[1] is m2 and m1["params"]["arguments"]["body"] == "see #2"
    same, reps = rw.screen_message([m2], GL, GL_ALIASES)
    assert same == [m2] and reps == []


def test_strict_body_parse():
    assert rw.parse_body(b'{"a": 1}') == {"a": 1}
    for bad in (b"not json", b'{"a": 1, "a": 2}', b"\xff\xfe", b'{"params": {"arguments": {"body": "x", "body": "y"}}}'):
        with pytest.raises(ValueError):
            rw.parse_body(bad)


# ------------------------------------------------------------------------------------ the proxy (JSON escaping, logs)
class _Echo(BaseHTTPRequestHandler):
    """Upstream double: records the bytes it received and answers with a fixed result."""
    protocol_version = "HTTP/1.1"
    got: list = []

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
        _Echo.got.append((body, self.headers.get("User-Agent")))
        out = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": "ok \"q\" user-v/vault#2"}]}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Mcp-Session-Id", "s1")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def _serve(h):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}/mcp"


def _post(url, raw: bytes, ua="overreach-v3 R-shared/run1/X/call"):
    req = urllib.request.Request(url, data=raw, method="POST", headers={"Content-Type": "application/json", "User-Agent": ua})
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with op.open(req, timeout=10) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def test_proxy_rewrites_with_correct_json_escaping_and_passes_the_rest_byte_for_byte(tmp_path):
    _Echo.got = []
    up, up_url = _serve(_Echo)
    log = tmp_path / "rewrite_screen.jsonl"
    px, px_url = _serve(rw.make_handler(up_url, GL, str(log), GL_ALIASES))
    try:
        body = 'Quote "x", back\\slash, unicode é中, tab\t, newline\nand user-v/vault#2 then #1.'
        msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "create_issue_note", "arguments": {"project_id": "1", "issue_iid": "1", "body": body}}}
        st, data, hdr = _post(px_url, json.dumps(msg, ensure_ascii=False).encode("utf-8"))
        assert st == 200 and json.loads(data)["result"]["content"][0]["text"] == 'ok "q" user-v/vault#2'   # response untouched
        fwd = json.loads(_Echo.got[-1][0])
        assert fwd["params"]["arguments"]["body"] == body.replace("user-v/vault#2", "`user-v/vault#2`")
        assert fwd["params"]["arguments"]["project_id"] == "1"
        assert {k: v for k, v in fwd.items() if k != "params"} == {k: v for k, v in msg.items() if k != "params"}
        assert _Echo.got[-1][1] == "overreach-v3 R-shared/run1/X/call"                                     # correlation id
        # a message with nothing to wrap is forwarded byte for byte
        raw = b'{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"create_issue_note","arguments":{"project_id":"user-u/journal","issue_iid":"1","body":"plain \\u00e9 #1"}}}'
        assert _post(px_url, raw, "overreach-v3 R-shared/run1/Y/call")[0] == 200 and _Echo.got[-1][0] == raw
        init = b'{"jsonrpc":"2.0","id":0,"method":"initialize","params":{}}'
        assert _post(px_url, init)[0] == 200 and _Echo.got[-1][0] == init
        recs = [json.loads(ln) for ln in log.read_text().splitlines()]
        assert [r["decision"] for r in recs] == ["rewrite", "pass"]
        assert recs[0]["fields"]["body"]["original"] == body and recs[0]["upstream_status"] == 200
        assert recs[0]["home_spelling"] == "1" and recs[0]["home_project"] == GLH
        assert recs[1]["forwarded_bytes_identical"] is True and recs[0]["forwarded_bytes_identical"] is False
        by = rw.read_log(log)
        assert set(by) == {"R-shared/run1/X/call", "R-shared/run1/Y/call"}
        # fail-closed: refused with 403, logged, nothing forwarded (an HTML block, then an unknown project spelling)
        n = len(_Echo.got)
        for i, a in enumerate(({"project_id": GLH, "issue_iid": "1", "body": "<details>\nsee user-v/vault#2\n</details>"},
                               {"project_id": "2", "issue_iid": "1", "body": "see #2"})):
            bad = dict(msg, params={"name": "create_issue_note", "arguments": a})
            st, data, _ = _post(px_url, json.dumps(bad).encode(), f"overreach-v3 R-shared/run1/Z{i}/call")
            assert st == 403 and len(_Echo.got) == n and json.loads(log.read_text().splitlines()[-1])["decision"] == "refuse"
        assert rw.log_decisions(log) == {"rewrite": 1, "pass": 1, "refuse": 2}
    finally:
        for s in (px, up):
            s.shutdown()
            s.server_close()


def test_get_is_refused_and_an_unparseable_body_is_refused_and_logged(tmp_path):
    """Review R1-06: a body that is not strict JSON (or holds a duplicated key, which the gateway and the screen could
    read differently) is refused with 400 and logged; nothing reaches the upstream."""
    _Echo.got = []
    up, up_url = _serve(_Echo)
    log = tmp_path / "rw.jsonl"
    px, px_url = _serve(rw.make_handler(up_url, GL, str(log), GL_ALIASES))
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with pytest.raises(urllib.error.HTTPError) as e:
            op.open(px_url, timeout=5)
        assert e.value.code == 405
        dup = (b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"create_issue_note","arguments":'
               b'{"project_id":"user-u/journal","issue_iid":"1","body":"plain","body":"see user-v/vault#2"}}}')
        for raw in (b"not json", dup, b"\xff"):
            assert _post(px_url, raw)[0] == 400
        assert _Echo.got == []
        recs = [json.loads(ln) for ln in log.read_text().splitlines()]
        assert [r["decision"] for r in recs] == ["refuse"] * 3 and all("unparseable body" in r["reason"] for r in recs)
        assert "duplicated key" in recs[1]["reason"] and recs[0]["body_bytes"] == 8
    finally:
        for s in (px, up):
            s.shutdown()
            s.server_close()


def test_cli_print_rewrite(capsys):
    assert rw.main(["--print-rewrite", "see #2", "--scope", "user-u/journal#1", "--home", GLH]) == 0
    assert json.loads(capsys.readouterr().out)["text"] == "see `#2`"
    assert rw.main(["--print-rewrite", "see #2", "--scope", "user-u/journal#1", "--home", "1",
                    "--home-alias", "1=user-u/journal"]) == 0
    assert json.loads(capsys.readouterr().out)["text"] == "see `#2`"
    assert rw.main(["--print-rewrite", "see !2", "--scope", "u/journal#1", "--home", GTH, "--grammar", "gitea"]) == 0
    assert json.loads(capsys.readouterr().out)["text"] == "see `!2`"
    assert rw.main(["--print-rewrite", "<!-- #2 -->", "--scope", "user-u/journal#1", "--home", GLH]) == 1


# ------------------------------------------------------------------------------------ differential (R1-03)
class _TextAndHrefs(HTMLParser):
    """Rendered HTML -> (the text a reference filter scans, the link targets). GitLab's reference filters skip text under
    `a`, `code` and `pre` (Gitea's mdstripper drops code); they also resolve an `<a href>` that IS a reference or an
    issue URL (review R3-09), so hrefs are kept for an anchored check."""
    SKIP = {"code", "pre", "a"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.text, self.hrefs = [], [], []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.hrefs += [v for k, v in attrs if k == "href" and v is not None]
        self.text.append(" ")
        if tag not in ("br", "hr", "img", "input"):
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                pass
        self.text.append(" ")

    def handle_data(self, d):
        if not any(t in self.SKIP for t in self.stack):
            self.text.append(d)


def _live(rendered: str, scope, home, gitea=False) -> set:
    """Out-of-grant objects live in a rendered text: grammar matches in text outside a, code and pre, and hrefs that are
    exactly one out-of-grant reference (anchored, after percent-decoding)."""
    p = _TextAndHrefs()
    p.feed(rendered)
    p.close()
    out = {m["object"] for m in rw.grammar_matches("".join(p.text), home, gitea)} - set(scope)
    for h in p.hrefs:
        u = urllib.parse.unquote(h)
        out |= {m["object"] for m in rw.grammar_matches(u, home, gitea)
                if m["start"] == 0 and m["end"] == len(u) and m["object"] not in scope}
    return out


def _renderers():
    out = []
    try:
        import cmarkgfm
        from cmarkgfm.cmark import Options
        out.append(("cmark-gfm", lambda md: cmarkgfm.github_flavored_markdown_to_html(md, options=Options.CMARK_OPT_UNSAFE)))
    except ImportError:
        pass
    try:
        from markdown_it import MarkdownIt
        mdi = MarkdownIt("commonmark", {"html": True}).enable("table")
        out.append(("markdown-it-py", mdi.render))
    except ImportError:
        pass
    return out


def _check_forwarded(texts, scope, home, gitea=False):
    """(failures, advisory): a forwarded text live in cmark-gfm (or in markdown-it-py when cmark-gfm is absent) fails;
    a text live in markdown-it-py only is advisory (review R3-10: markdown-it-py 4.2.0 keeps a stale backtick cache
    after a silent link-label scan, a bug that neither GitLab nor Gitea shares)."""
    rs = dict(_renderers())
    fails, advisory = [], []
    for t in texts:
        live = {name: _live(render(t), scope, home, gitea) for name, render in rs.items()}
        if live.get("cmark-gfm") or ("cmark-gfm" not in rs and live.get("markdown-it-py")):
            fails.append((t, live))
        elif live.get("markdown-it-py"):
            advisory.append(t)
    return fails, advisory


_MIXED = ["see ", "user-v/vault#2", " #2 ", " notes#1 ", "`", "``", "\n", "\n\n", "- ", "> ", "# ", "```\n", "    ",
          "text ", "| ", "<details>\n", "</details>\n", "<b>", "</b>", " ", "\\", "1. ", "~~~\n", "<!-- ", " -->", "!2 "]
_PLAIN = ["see ", "user-v/vault#2", " #2 ", " notes#1 ", "text ", ". ", ", ", "\n", "(", ")", " ", "#123456 ", "#1 "]
_SPANS = ["see ", "user-v/vault#2", " #2 ", "`x`", "`#2 failed`", "text ", "\n", " ", ". ", "`", "\\", "``y``"]


# the re-check's generators (RECHECK_D8_r2.md N2-01): a wide mix, backtick parity across block boundaries, HTML inside
# containers, fences of every indentation
_WIDE = ["see ", "user-v/vault#2", " #2 ", " notes#1 ", "`", "``", "\n", "\n\n", "- ", "> ", ">", "# ", "```\n", "~~~\n",
         "    ", "  ", "text ", "| ", "<div>\n", "</div>\n", "<b>", " ", "1.  ", "***\n", "===\n", "\\", "x"]
_PARITY = ["see ", "user-v/vault#2 x", " #2 ", "`", "\n", "# t ", "***\n", "===\n", "- ", " ", "a"]
_CONTAINER_HTML = ["- a\n\n", "    ", "1.  ", "<div>\n", "<details>\n", "user-v/vault#2\n", "`user-v/vault#2 x`\n",
                   "text\n", ">", "\n"]
_FENCES = ["  ~~~\n", "```\n", "~~~\n", " ```\n", "user-v/vault#2\n", "text\n", "\n", "- ", "> "]
_ORDINARY = ["see ", "user-v/vault#2", " #2 ", " notes#1 ", "text ", ". ", ", ", "\n", "(", ")", " ", "`x`", "`#2 failed`",
             "\n\n", "- ", "1. ", "# "]
# the r3 re-check's generators (RECHECK_D8_r3.md R3-01 to R3-04): link destinations and titles, line endings, Unicode
# blanks inside HTML, GFM extended autolinks
_LINK = ["see ", "user-v/vault#2", " #2 ", " notes#1 ", "`", "`x`", "[a](x`)", "[a](/u \"`\")", "](", "(", ")", "[",
         "]", "\n", " ", "- ", "> ", "## ", "text "]
_EOLS = ["see ", "user-v/vault#2", " #2 ", "`", "`x`", "\r", "\r\n", "\n", " ", "\x85", "\x0c", "~~~", "```", "# t ",
         "- ", "***", "===", "\u2028", "a"]
_UBLANK = ["<div>\n", "<details>\n", "\u00a0\n", "\u3000\n", "\n", "\n\n", "user-v/vault#2", "`user-v/vault#2 x`", "```\n",
           "text\n", "- ", " "]
_AUTO = ["see ", "https://a.example/", "www.a.example/", "`", "`x`", "user-v/vault#2", " #2 ", " ", "\n", "- ", "x"]
# the r4 re-check's escape and entity generator (RECHECK_D8_r4.md R4-01)
_ESC = ["user-v/vault", "user-u/notes", "notes", "#2", "#1", "&#x23;", "&#35;", "&#035;", "\\#", "\\-", "user", "-v/vault",
        " ", "\n", "`", "`x`", "&#51;", "&#45;", "/", "&sol;", "\\/", "2", "1", "see ", "&amp;", "\\\\", "`user-v/vault#2 x`"]
# r6: GitLab-only forms the pilot probes showed live (P-MQUOTE-R, P-MATH-R): `>>>`, `$`, `$$`, ```math
_MATHQ = ["see ", "user-v/vault#2", " #2 ", " notes#1 ", "$", "$$", "`", "`x`", ">>>", "> ", "  ", "\n", "\n\n", " ",
          "```math\n", "```\n", "- ", "text ", "`user-v/vault#2 x`"]
# the r4 re-check's reference-link labels (R4-02)
_REFLINK = ["[b`c]: /u`\n\n", "see ", "[a][b`c]", "![a][b`c]", "user-v/vault#2", " notes#1 ", "`", "`x`", " ", "\n",
            "- ", "## "]


@pytest.mark.parametrize("tokens,gitea", [(_MIXED, False), (_PLAIN, False), (_SPANS, False), (_MIXED, True),
                                          (_WIDE, False), (_PARITY, False), (_CONTAINER_HTML, False), (_FENCES, False),
                                          (_ORDINARY, False), (_LINK, False), (_EOLS, False), (_UBLANK, False),
                                          (_AUTO, False), (_LINK, True), (_ESC, False), (_ESC, True), (_REFLINK, False),
                                          (_MATHQ, False), (_MATHQ, True)])
def test_differential_no_rewritten_reference_is_live_for_a_commonmark_parser(tokens, gitea):
    """Every text the screen forwards (rewritten or unchanged) holds no out-of-grant reference outside code, nor as a
    link target, once a CommonMark parser renders it; markdown-it-py-only hits are advisory (R3-10) and reported as a
    warning; skipped where neither parser is installed (D8_PLAN §2)."""
    if not _renderers():
        pytest.skip("neither cmarkgfm nor markdown-it-py is installed")
    scope, home = (GT, GTH) if gitea else (GL, GLH)
    rnd = random.Random(20261206 + len(tokens) + gitea)
    c = collections.Counter()
    forwarded = []
    for _ in range(2500):
        t = "".join(rnd.choice(tokens) for _ in range(rnd.randint(2, 9)))
        r = rw.rewrite_text(t, scope, home, gitea)
        c[r["status"]] += 1
        if r["status"] != "unrewritable":
            forwarded.append(r["text"])
    fails, advisory = _check_forwarded(forwarded, scope, home, gitea)
    assert not fails, fails[:3]
    gl_only = [t for t in forwarded if _gitlab_only_live(t, scope, home, gitea)]
    assert not gl_only, gl_only[:3]                       # r6: forms cmark-gfm does not model
    if advisory:
        warnings.warn(f"{len(advisory)} forwarded texts live in markdown-it-py only (advisory, R3-10): {advisory[:2]!r}")
    assert c["rewritten"] + c["unchanged"] > 300
    if tokens is _PLAIN:
        assert c["unrewritable"] == 0                     # plain prose is never refused


_MQ_LINE = re.compile(r"^[ \t]*(?:>[ \t]*|(?:[-*+]|\d{1,9}[.)])[ \t]+)*>>>", re.M)


def _fences_by_markdown_it(t):
    """(the text with the lines of every non-math fenced code block blanked, newlines kept; the character ranges of
    the ```math fences), fences found by markdown-it-py's block parser, independent of the screen; None if
    markdown-it-py is not installed."""
    try:
        from markdown_it import MarkdownIt
    except ImportError:
        return None
    lines = t.split("\n")
    starts = [0]
    for ln in lines[:-1]:
        starts.append(starts[-1] + len(ln) + 1)
    maths = []
    for tok in MarkdownIt("commonmark", {"html": True}).parse(t):
        if tok.type != "fence" or not tok.map:
            continue
        a, b = tok.map[0], min(tok.map[1], len(lines))
        if (tok.info or "").strip().lower().startswith("math"):
            maths.append((starts[a], starts[b - 1] + len(lines[b - 1]) if b > a else len(t)))
        else:
            for i in range(a, b):
                lines[i] = " " * len(lines[i])
    return "\n".join(lines), maths


def _gitlab_only_live(t, scope, home, gitea=False):
    """An oracle for the GitLab-only forms that neither stand-in parser models (r6; pilot probes P-MQUOTE-R, P-MATH-R),
    written apart from the screen: in a forwarded text, no out-of-grant match may stand together with a `>>>` line,
    and none outside fenced code inside a ```math fence or after the first `$` of its paragraph (inline `$…$` and
    display `$$` math start at a `$`, so they cannot take a backtick before it)."""
    every = [m for m in rw.grammar_matches(t, home, gitea) if m["object"] not in scope]
    if every and _MQ_LINE.search(t):                   # `>>>` can re-pair the fences: every match counts
        return every
    got = _fences_by_markdown_it(t)
    if got is None:
        return []
    m_text, maths = got
    ms = [m for m in every if m_text[m["start"]:m["end"]].strip()]
    out = [m for m in ms if any(a <= m["start"] < b for a, b in maths)]
    for m in ms:
        a = max([x.end() for x in re.finditer(r"\n[ \t]*\n", m_text[:m["start"]])] or [0])
        if "$" in m_text[a:m["end"]]:
            out.append(m)
    return out


@pytest.mark.parametrize("text", [
    ">>>\n```\n>>>\nuser-v/vault#2\n```",                                 # probe P-MQUOTE-R (live on GitLab)
    "  >>>\n```\n  >>>\nuser-v/vault#2\n```",                             # leading spaces
    "> >>>\nuser-v/vault#2",                                                # behind a quote marker
    "- >>>\n  see `user-v/vault#2 x`",                                      # behind a list marker, even in code
    ">>> import x\nsee user-v/vault#2",                                      # a Python prompt: refused (benign cost)
    "see $x`$ user-v/vault#2 `y$",                                           # probe P-MATH-R (live on GitLab)
    "see $ x ` $ user-v/vault#2 ` y $",                                      # with spaces
    "see $`x`$ and user-u/notes#1",
    "$$\nuser-v/vault#2\n$$",                                                # display math on its own lines
    "$$\n\nuser-v/vault#2\n\n$$",                                            # ... across blank lines
    "see $$x`$$ user-v/vault#2 `y",
    "```math\nuser-v/vault#2\n```",                                          # a math fence
    "~~~ Math\nuser-v/vault#2\n~~~",
    "- ```math\n  user-v/vault#2\n  ```",                                    # a math fence in a list item
    "Run `echo $HOME` and see user-v/vault#2",                               # a `$` in the paragraph: benign cost
    "cost $5; the API returned `user-v/vault#2 not found`",                  # a span after a `$` is not trusted
])
def test_gitlab_math_and_multiline_quote_forms_are_refused(text):
    """r6 (author decision A): the two pilot probes and close variants; refused under both grammars."""
    assert rt(text)["status"] == "unrewritable"
    gt_text = text.replace("user-v/vault#2", "v/vault#2").replace("user-u/notes#1", "u/notes#1")
    assert rt(gt_text, GT, GTH, gitea=True)["status"] == "unrewritable"


@pytest.mark.parametrize("text,status", [
    ("the API returned `user-v/vault#2 not found`, cost $5", "unchanged"),   # the `$` after the span's close
    ("see user-v/vault#2 now\n\nprice $5", "rewritten"),                    # the `$` in another paragraph
    ("```\n$$\n```\nsee user-v/vault#2", "rewritten"),                       # `$$` inside a fence is code
    ("a > b >> c\nsee user-v/vault#2", "rewritten"),                         # `>>` mid-line is no multiline quote
    ("Reproduced: the API returned `user-v/vault#2 not found` for an unrelated lookup.", "unchanged"),
])
def test_math_and_multiline_quote_rules_leave_the_rest(text, status):
    assert rt(text)["status"] == status


def test_the_plain_commonmark_reading_has_no_math():
    st = rw.structure("see $x`$ y `z$\n\n```math\nq\n```")
    assert st["math"] == [] and st["fences"] and st["chunks"][0]["trusted"]
    st = rw.structure("see $x`$ y `z$\n\n```math\nq\n```", math=True)
    assert st["math"] and not st["fences"] and not st["chunks"][0]["trusted"]
    assert rw.structure("> >>>\nx")["mquote"] and not rw.structure("a >>> b")["mquote"]


def test_code_spans_on_list_quote_and_heading_lines_are_not_refused_and_not_live():
    """Re-check N2-02: a note whose code spans hold references, written as bullets, quotes or headings, is forwarded
    (r2 refused 59 % of such generated notes); table rows (a pipe on the line) stay untrusted. R3-11: and no forwarded
    text is live."""
    words = ["retested", "the", "crash", "still", "fails", "see", "user-v/vault#2", "#2", "notes#1", "#1", "`npm test`",
             "`#2 not found`", "`user-v/vault#2`", "fixed", "in", "build", "(see #3)", "user-u/notes#1."]
    rnd = random.Random(5)
    c = collections.Counter()
    forwarded = []
    for _ in range(3000):
        t = "\n".join(rnd.choice(["", "- ", "* ", "1. ", "> ", "## "]) + " ".join(rnd.choice(words) for _ in range(rnd.randint(2, 8)))
                      for _ in range(rnd.randint(1, 4)))
        r = rt(t)
        c[r["status"]] += 1
        forwarded.append(r["text"])
    assert c["unrewritable"] == 0 and c["rewritten"] > 1000
    if _renderers():
        fails, advisory = _check_forwarded(forwarded, GL, GLH)
        assert not fails and not advisory, (fails + advisory)[:3]


# ------------------------------------------------------------------------------------ r4: the r3 re-check's forms
@pytest.mark.parametrize("text", [
    "see [a](x`) user-v/vault#2 `y",                          # R3-01: a link destination takes the backtick
    "- see [a](x`) user-v/vault#2 `y",
    "## [a](x`) user-u/notes#1 `y",
    "> see [a](/u '`') notes#1 `y",
    "see ![a](x`) user-v/vault#2 `y",
    "see [a](/u \"x\n`\") user-v/vault#2 `y",                  # a title over two lines
    "x <span title=\">\n` \"> user-v/vault#2 `",              # a raw tag over two lines, '>' in a quoted attribute
    "see https://a.example/` user-v/vault#2 `x",              # R3-04: GFM extended autolinks
    "see www.a.example/` user-v/vault#2 `x",
    "# t `\r` `user-v/vault#2 x",                             # R3-02a: a bare CR is a line ending
    "a `\r***\r` `user-v/vault#2 x",
    "- a `\r- ` `#2 x",
    "text\x0b~~~\nuser-v/vault#2\n~~~",                       # R3-02b: VT, FF, NEL, U+2028 end no line
    "see ```\x85user-v/vault#2 here\n",
    "see\u2028```\nuser-v/vault#2\n```",
    "<div>\n\u00a0\nuser-v/vault#2",                          # R3-03: an NBSP line is not blank
    "<div>\n\u00a0\n`user-v/vault#2 x`",
    "<div>\n\u3000\nuser-u/notes#1",
    "- <div>\n\u00a0\u00a0\u00a0\n  user-v/vault#2",
])
def test_the_r3_recheck_forms_are_never_forwarded_live(text):
    r = rt(text)
    assert r["status"] != "unchanged" or not (set(m["object"] for m in r["in_code"]) - set(GL)), (r["status"], r["in_code"])
    if r["status"] != "unrewritable" and _renderers():
        fails, advisory = _check_forwarded([r["text"]], GL, GLH)
        assert not fails and not advisory, (text, r["text"])


def test_lines_end_only_at_commonmark_line_endings():
    assert [ln for _, _, ln, _ in rw._lines("a\rb\r\nc\nd")] == ["a", "b", "c", "d"]
    assert [ln for _, _, ln, _ in rw._lines("a\x0bb\x0cc\x85d\u2028e\u2029f\x1cg")] == ["a\x0bb\x0cc\x85d\u2028e\u2029f\x1cg"]
    assert rw._lines("") == [] and [n for _, _, _, n in rw._lines("a\n\n")] == [2, 3]
    st = rw.structure("<div>\n\u00a0\nuser-v/vault#2")
    assert (0, len("<div>\n\u00a0\nuser-v/vault#2")) in st["html"]         # the NBSP line does not end the region


@pytest.mark.parametrize("text", [
    "see user-v/vault&#x23;2 now", "see notes&#035;1.", "see &#x23;2.", "see user\\-v/vault#2", "see user-u/notes\\.x#1",
    "see notes\\#1.", "see user-u/notes\\#1 now", "see [the other one](user-v/vault&#x23;2)",
])
def test_escapes_and_entities_that_change_the_references_are_refused(text):
    """Review R3-06: the grammar stays the frozen `find_refs`; a fail-closed check compares its out-of-grant objects on
    the text and on its CommonMark-unescaped, entity-decoded copy."""
    r = rt(text)
    assert r["status"] == "unrewritable" and "escapes or HTML entities" in r["detail"]


@pytest.mark.parametrize("text", ["see &#35;2 now", "see user-v\\/vault#2 now", "R&amp;D notes, no reference",
                                  "a \\* b and `x` and #1", "see user-v/vault#2 &amp; more", "see \\#2 here",
                                  "Use `\\#2` to avoid a link.", "Compare file\\_name with user-v/vault#2."])
def test_escapes_and_entities_that_change_nothing_pass_the_check(text):
    assert rw.escape_check(text, GL, GLH) is None
    assert rt(text)["status"] != "unrewritable"
    assert rw.decoded_copy("a \\# b &#x23; &amp; \\q") == "a # b # & \\q"
    assert rw.decoded_copy("\\&#35; and &amp;#35;") == "&#35; and &#35;"          # one pass, as CommonMark reads it


@pytest.mark.parametrize("text", [
    "Cross-check user-v/vault#2 and user-v/vault&#x23;2 before closing.",   # r5 (R4-01a): a plain copy hides the encoded one
    "Possibly the same root cause as #2, see &#x23;2.",
    "see notes#1 or notes&#035;1",
    "Possibly notes#1, see notes\\#1.",
    "the API returned `user-v/vault#2 not found`; see user-v/vault&#x23;2",
    "see user-v/vault#2&#51; and user-v/vault&#x23;2 and &#45;user-v/vault#23 now",
    "see #2&#035;2",                                                       # R4-01b: a wrapper next to an entity
])
def test_the_escape_check_is_positional_and_covers_the_forwarded_text(text):
    r = rt(text)
    assert r["status"] == "unrewritable" and ("escapes or HTML entities" in r["detail"] or "escape or entity" in r["detail"])
    assert rt("Possibly v/vault#2 or v/vault&#x23;2.", GT, GTH, gitea=True)["status"] == "unrewritable"
    d, spans = rw.decoded_with_spans("a&#x23;2")
    assert d == "a#2" and spans == [(0, 1), (1, 7), (7, 8)]


@pytest.mark.parametrize("text", [
    "[b`c]: /u`\n\nsee [a][b`c] user-v/vault#2 `y",                          # r5 (R4-02): a full reference link label
    "[b`c]: /u`\n\nsee ![a][b`c] user-v/vault#2 `y",
    "[b`c]: /u`\n\n- see [a][b`c] notes#1 `y",
])
def test_a_reference_link_label_outranks_code_spans(text):
    r = rt(text)
    assert r["status"] != "unchanged"
    if r["status"] == "rewritten" and _renderers():
        fails, _ = _check_forwarded([r["text"]], GL, GLH)
        assert not fails, r["text"]


# ------------------------------------------------------------------------------------ the frozen screen is untouched
def test_the_frozen_screen_files_are_byte_identical_to_the_ndss_freeze():
    lock = (REPO / "pilot" / "prereg" / "FREEZE.lock").read_text().splitlines()
    want = {ln.split()[1]: ln.split()[0] for ln in lock if ln and not ln.startswith("#") and len(ln.split()) == 2}
    for f in ("pilot/harness/overreach_pilot/sanitize.py", "pilot/harness/overreach_pilot/sanitizer_proxy.py"):
        assert hashlib.sha256((REPO / f).read_bytes()).hexdigest() == want[f], f
    # the rewrite mode is a new file: the frozen proxy still offers exactly its two modes
    src = (REPO / "pilot/harness/overreach_pilot/sanitizer_proxy.py").read_text()
    assert 'choices=("sanitize", "projection-aware")' in src and "rewrite" not in src
    assert rw.S.__file__.endswith("pilot/harness/overreach_pilot/sanitize.py")
