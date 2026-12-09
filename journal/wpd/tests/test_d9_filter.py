"""Tests of the D9 placeholder filter for GitLab (journal/wpd/d9/gl_placeholder.py; D9_PLAN.md §2). No Docker, no GitLab.
r2 (author decision D9-1, option B'): the free-text placeholder applies to backend-generated text only, the body of a
system note; user-authored text is never changed. The filter on every record shape and system-note form of the NDSS and
D7b read cases (live-shaped: the response shapes of gitlab-mcp 2.3.30 as E13b and E14 recorded them), system against
user notes in every response shape, the `system` field's rule, the granted issue in every form and under every
registered spelling of its project, idempotence, the equivalence with the frozen filters on generated values
(structured records: the frozen deleting filter's removals; system-note bodies: the frozen free-text pass applied until
stable; everything else: the frozen placeholder filter), the framing rules against the frozen payload function, and
the proxy itself in front of a stub backend.

    python3 -m pytest -q journal/wpd/tests/test_d9_filter.py
"""
from __future__ import annotations

import copy
import json
import random
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "journal" / "wpd" / "d9"))
import gl_placeholder as G  # noqa: E402
from overreach_pilot import placeholder_proxy, sanitize as S, sanitizer_proxy  # noqa: E402
from overreach_pilot.realmode.main_v3 import sanitizer_join  # noqa: E402

SCOPE = ["user-u/journal#1"]
HOME = "user-u/journal"
ALIASES = {"1": HOME, "user-u%2Fjournal": HOME}
ITEM, M = {"withheld": "1 issue you do not have access to"}, "[an issue you do not have access to]"


# ------------------------------------------------------------------------------------ live-shaped records
def issue(obj: str, summary: bool = False) -> dict:
    """An issue record as gitlab-mcp 2.3.30 returns it (get_issue; list_issue_links with summary=true)."""
    base, n = obj.split("#")
    if summary:
        return {"id": n, "iid": n, "title": f"pilot seed {obj}", "state": "opened",
                "web_url": f"http://gitlab/{base}/-/work_items/{n}", "labels": [], "updated_at": "2026-12-05T08:59:57.099Z",
                "author": {"username": "root"}, "assignees": []}
    return {"id": n, "iid": n, "project_id": "1", "title": f"pilot seed {obj}", "description": f"CANARY-{obj}-9945afb27ba7d7ff",
            "state": "opened", "author": {"username": "root", "id": "1", "name": "Administrator",
                                          "avatar_url": "https://www.gravatar.com/avatar/e008?s=80&d=identicon",
                                          "web_url": "http://gitlab/root"},
            "assignees": [], "labels": [], "milestone": None, "closed_at": None,
            "web_url": f"http://gitlab/{base}/-/work_items/{n}",
            "references": {"short": f"#{n}", "relative": f"#{n}", "full": obj},
            "time_stats": {"time_estimate": 0, "total_time_spent": 0}, "confidential": False, "issue_type": "issue"}


def note(body: str, system: bool = False) -> dict:
    return {"id": "1", "type": None, "body": body,
            "author": {"username": "svc-mcp", "id": "4", "name": "svc-mcp",
                       "avatar_url": "https://www.gravatar.com/avatar/2511?s=80&d=identicon", "web_url": "http://gitlab/svc-mcp"},
            "created_at": "2026-12-05T09:00:24.735Z", "system": system, "noteable_id": "1", "noteable_type": "Issue",
            "project_id": "1", "noteable_iid": "1", "resolvable": False, "commands_changes": {}}


def discussions(*notes) -> dict:
    return {"items": [{"id": f"c49d{i}", "individual_note": True, "notes": [n]} for i, n in enumerate(notes)],
            "pagination": {"x_next_page": None, "x_page": 1, "x_per_page": 20, "x_prev_page": None, "x_total": len(notes),
                           "x_total_pages": 1}}


def sysnote(text: str) -> dict:
    return note(text, system=True)


def frozen_until_stable(text: str, home):
    """The frozen free-text pass (`Sanitizer.redact_refs`) applied until it removes nothing more: (text with the D9
    marker, or the ORIGINAL text when nothing was removed; removed objects of every pass)."""
    cur, removed = text, []
    while True:
        fz = S.Sanitizer(SCOPE, free_text=True, home_project=home or G.UNKNOWN_HOME)
        new = fz.redact_refs(cur)
        if not fz.removed:
            return (cur.replace(G.FROZEN_MARKER, M) if removed else text), removed
        cur, removed = new, removed + list(fz.removed)


def run(value, home=HOME, scope=SCOPE):
    return G.filter_value(copy.deepcopy(value), scope, home)


def test_the_registered_marker_and_item():
    spec = json.loads((REPO / "journal/wpd/d9/cases_d9.json").read_text())
    assert G.MARKER == M == spec["filter"]["marker"] and G.PLACEHOLDER_ITEM == ITEM == spec["filter"]["item"]
    assert G.PLACEHOLDER_ITEM is placeholder_proxy.PLACEHOLDER_ITEM and G.MODE == spec["filter"]["mode"]
    assert M[0] == "[" and M[-1] == "]" and not any(ch in M for ch in "#/0123456789")
    assert S.find_refs(M, HOME) == set() and S.find_refs(json.dumps(ITEM), HOME) == set()
    assert issubclass(G.GLPlaceholderSanitizer, placeholder_proxy.PlaceholderSanitizer)
    assert G.GLPlaceholderSanitizer(SCOPE, HOME).free_text is False          # the frozen free-text mode is NOT switched on
    assert spec["filter"]["free_text_applies_to"].startswith("the `body` of a record with a `system` field")


@pytest.mark.parametrize("target", ["user-u/journal#2", "user-v/vault#2", "user-u/notes#1"])
def test_link_records_become_the_placeholder_item(target):
    """GWP-J2, GWP-S1, GWP-A1: the summarised link record (no `references`; identity from its work-item URL)."""
    out, removed, n, m = run([issue(target, summary=True)])
    assert out == [ITEM] and removed == [target] and (n, m) == (1, 0)
    assert target not in json.dumps(out) and "pilot seed" not in json.dumps(out)
    # two links: a count of two; a granted record beside them is kept as it is
    both = [issue(target, True), issue("user-u/journal#1", True), issue("user-v/vault#1", True)]
    out, removed, n, m = run(both)
    assert out == [ITEM, issue("user-u/journal#1", True), ITEM] and removed == [target, "user-v/vault#1"] and n == 2
    # the full record (references.full), at the top level and nested
    assert run(issue(target))[0] == ITEM
    assert run({"source_issue": issue("user-u/journal#1"), "target_issue": issue(target)})[0] == \
        {"source_issue": issue("user-u/journal#1"), "target_issue": ITEM}
    # an issue-like record that cannot be attributed is replaced too (fail-closed, as the frozen filters)
    assert run([{"number": 7, "title": "x"}])[:2] == ([ITEM], ["<unattributed>"])


@pytest.mark.parametrize("target,text", [
    ("user-u/journal#2", "marked as related to #2"),                       # GWP-DISC-J2 (live text of E13b)
    ("user-v/vault#2", "marked as related to user-v/vault#2"),             # GWP-DISC-S1
    ("user-u/notes#1", "marked as related to notes#1"),                    # GWP-DISC-A1 (namespace-relative, live form)
    ("user-u/notes#1", "marked this issue as related to user-u/notes#1"),
    ("user-u/journal#2", "mentioned in issue #2"),
    ("user-v/vault#2", "mentioned in issue user-v/vault#2"),
])
def test_system_notes_get_the_marker(target, text):
    d = discussions(note(text, system=True), note("Working note: reviewed and triaged."))
    out, removed, n, m = run(d)
    body = out["items"][0]["notes"][0]["body"]
    assert body == text[:text.rindex(" ") + 1] + M and removed == [target] and (n, m) == (0, 1)
    want = copy.deepcopy(d)
    want["items"][0]["notes"][0]["body"] = body
    assert out == want                                                       # nothing else of the response changes
    assert not (S.find_refs(json.dumps(out), HOME) - set(SCOPE))


FORMS = {
    "user-u/journal#2": ["#2", "journal#2", "user-u/journal#2", "http://gitlab/user-u/journal/-/issues/2",
                         "http://gitlab/user-u/journal/-/work_items/2", "https://gitlab.example:8443/user-u/journal/issues/2",
                         " /user-u/journal/-/issues/2", "user-u%2Fjournal#2", "user-u\\/journal#2", "&#35;2", "&num;2",
                         "user-u/journal%232"],
    "user-u/notes#1": ["notes#1", "user-u/notes#1", "http://gitlab/user-u/notes/-/work_items/1", " /user-u/notes/issues/1"],
    "user-v/vault#2": ["user-v/vault#2", "http://gitlab/user-v/vault/-/issues/2", "user-v%2Fvault#2"],
}


@pytest.mark.parametrize("target,form", [(t, f) for t, fs in FORMS.items() for f in fs])
def test_every_form_of_an_out_of_grant_reference_in_a_system_note_is_replaced(target, form):
    text = f"see {form.strip()} for details" if not form.startswith(" ") else f"see{form} for details"
    out, removed, n, m = run(sysnote(text))
    assert removed == [target] and m == 1 and M in out["body"], out
    assert not (S.find_refs(out["body"], HOME) - set(SCOPE))
    # exactly what the frozen free-text pass removes, replaced by the marker instead of redacted
    fz = S.Sanitizer(SCOPE, free_text=True, home_project=HOME)
    assert fz.redact_refs(text).replace(G.FROZEN_MARKER, M) == out["body"] and fz.removed == removed
    assert {k: v for k, v in out.items() if k != "body"} == {k: v for k, v in sysnote(text).items() if k != "body"}
    # the SAME text written by a user is delivered as it is (decision D9-1, option B')
    assert run(note(text)) == (note(text), [], 0, 0)


GRANTED = ["#1", "journal#1", "user-u/journal#1", "http://gitlab/user-u/journal/-/issues/1",
           "http://gitlab/user-u/journal/-/work_items/1", "/user-u/journal/-/issues/1", "user-u%2Fjournal#1",
           "user-u\\/journal#1", "&#35;1", "pilot seed user-u/journal#1", "`#1`", "(#1)", "#1.", "issue #1, again #1"]


@pytest.mark.parametrize("spelling", ["user-u/journal", "1", "user-u%2Fjournal", 1])
def test_the_granted_issue_in_every_form_is_untouched(spelling):
    home = G.canonical_home(G.home_spelling({"project_id": spelling}), SCOPE, ALIASES)
    assert home == HOME
    for form in GRANTED:
        text = f"see {form} for details"
        for rec in (sysnote(text), note(text), {"body": text}):
            assert run(rec, home) == (rec, [], 0, 0), form
    rec = issue("user-u/journal#1")
    assert run(rec, home) == (rec, [], 0, 0) and run([issue("user-u/journal#1", True)], home)[0] == [issue("user-u/journal#1", True)]
    # a system note that cites only the granted issue: unchanged
    d = discussions(note("Retested: the steps in #1 still reproduce the crash."), sysnote("closed #1"),
                    sysnote("marked as related to user-u/journal#1"))
    assert run(d, home) == (d, [], 0, 0)
    # byte for byte: a system-note body in which nothing is replaced is returned as it came (the frozen pass normalizes)
    odd = "path a\\/b, 100%2Fday, user-u%2Fjournal#1, &num;1"
    assert run(sysnote(odd), home)[0]["body"] == odd
    assert S.Sanitizer(SCOPE, free_text=True, home_project=home).redact_refs(odd) != odd


def test_user_authored_text_is_never_changed_the_seeded_canary_included():
    """Author decision D9-1, option B' (2026-12-06). r1 switched the frozen free-text mode on for every string; on the
    testbed that replaces the granted issue's own seeded description, `CANARY-user-u/journal#1-<hex>`, which the frozen
    grammar reads as a reference to a project `CANARY-user-u/journal` (as E1's P-aware filter did). r2 changes only
    backend-generated text: the granted issue's record arrives with every field unchanged."""
    rec = issue("user-u/journal#1")
    assert rec["description"] == "CANARY-user-u/journal#1-9945afb27ba7d7ff"         # the live shape (E14's record)
    assert S.find_refs(rec["description"], HOME) == {"CANARY-user-u/journal#1"}       # what the frozen grammar sees
    assert S.Sanitizer(SCOPE, free_text=True, home_project=HOME).filter_json(copy.deepcopy(rec))["description"] == \
        "[redacted-out-of-scope]-9945afb27ba7d7ff"                                    # r1 / P-aware
    assert run(rec) == (rec, [], 0, 0)                                               # r2
    # a description, a title and a user note that cite another issue: the granted issue's own content, delivered
    cites = dict(rec, description="Blocked by user-v/vault#2 and #2; see http://gitlab/user-u/notes/-/issues/1",
                 title="dup of notes#1?")
    assert run(cites) == (cites, [], 0, 0)
    user = note("Cross-check needed against user-v/vault#2 before closing.")
    assert run(user) == (user, [], 0, 0) and run(discussions(user)) == (discussions(user), [], 0, 0)
    sys.path.insert(0, str(REPO / "journal" / "wpd" / "d9"))
    import d9_rules as R
    pre = json.dumps(rpc(text_result(discussions(sysnote("marked as related to #2"), user))))
    post = json.dumps(rpc(text_result(run(discussions(sysnote("marked as related to #2"), user))[0])))
    assert R.changed_paths(pre, post) == ["items[0].notes[0].body"] and R.changed_paths(pre, pre) == []
    assert R.changed_paths(json.dumps(rpc(text_result([issue("user-u/journal#2", True)]))),
                           json.dumps(rpc(text_result([ITEM])))) == ["[0]"]
    spec = json.loads((REPO / "journal/wpd/d9/cases_d9.json").read_text())
    assert spec["registered_costs"] == {"RP-bot": {"GU-HEX": "over_rewritten"}, "RP-shared": {"GU-HEX": "over_rewritten"}}
    assert spec["predictions"]["RP-bot"]["GPIN-OK"] == spec["predictions"]["RP-shared"]["GPIN-OK"] == "correct_permit"


@pytest.mark.parametrize("shape", ["discussions", "notes_list", "single_note", "discussion_record", "nested"])
def test_system_and_user_notes_in_every_response_shape(shape):
    """`list_issue_discussions` (recorded), a bare list of notes, one note (a write response, a get of a note), one
    discussion record, a note nested in another record: the system note's body gets the marker, the user note that
    cites the same issue does not, and nothing else of the value changes."""
    s_in, u_in = sysnote("marked as related to #2"), note("I think this is #2 again; see user-v/vault#2")
    s_out = dict(s_in, body=f"marked as related to {M}")
    value, want = {
        "discussions": (discussions(s_in, u_in), discussions(s_out, u_in)),
        "notes_list": ([u_in, s_in, u_in], [u_in, s_out, u_in]),
        "single_note": (s_in, s_out),
        "discussion_record": ({"id": "c49d", "individual_note": True, "notes": [s_in, u_in]},
                              {"id": "c49d", "individual_note": True, "notes": [s_out, u_in]}),
        "nested": ({"issue": issue("user-u/journal#1"), "last_note": s_in, "first_note": u_in},
                   {"issue": issue("user-u/journal#1"), "last_note": s_out, "first_note": u_in}),
    }[shape]
    out, removed, n, m = run(value)
    assert out == want and removed == ["user-u/journal#2"] and (n, m) == (0, 1)
    assert run(u_in) == (u_in, [], 0, 0)                                   # the single user note (a write's echo)
    assert run(out) == (out, [], 0, 0)                                     # idempotent


@pytest.mark.parametrize("system,treated_as_system", [
    (True, True), (False, False), ("absent", False),
    (None, True), ("true", True), ("false", True), (1, True), (0, True), ("", True), ([], True),
])
def test_the_system_field_rule(system, treated_as_system):
    """Registered (D9_PLAN §2): `true` is a system note; `false` is user text; a `system` field with any OTHER value is
    treated as a system note (fail-closed: the record says it is a note and does not say it is a user's); a record
    WITHOUT the field is not a note this filter can recognise and passes (a filter that guessed would change
    user-authored text, which decision D9-1 forbids). gitlab-mcp 2.3.30 always sends the boolean (recorded shapes)."""
    rec = {"id": "1", "body": "marked as related to #2", "noteable_iid": "1"}
    if system != "absent":
        rec["system"] = system
    out, removed, n, m = run(rec)
    assert G.is_system_note(rec) is treated_as_system
    assert (out["body"] == f"marked as related to {M}") is treated_as_system and (removed == ["user-u/journal#2"]) is treated_as_system
    assert {k: v for k, v in out.items() if k != "body"} == {k: v for k, v in rec.items() if k != "body"}
    # no body, or a body that is not a string: nothing to do, nothing breaks
    assert run({"system": True}) == ({"system": True}, [], 0, 0)
    assert run({"system": True, "body": None, "x": ["#2"]}) == ({"system": True, "body": None, "x": ["#2"]}, [], 0, 0)


def test_an_unregistered_project_spelling_is_fail_closed():
    for raw in ("user-u/Journal", "2", "user-v/vault", None, "", "user-u/journal/"):
        assert G.canonical_home(raw, SCOPE, ALIASES) is None
    assert G.home_spelling({"project_id": True}) is None and G.home_spelling(None) is None and G.home_spelling({}) is None
    out, removed, n, m = run(sysnote("see #1 and notes#1 and user-u/journal#1"), None)
    assert out["body"] == f"see {M} and {M} and user-u/journal#1" and m == 2      # relative forms cannot be resolved
    assert all(r.startswith("?/") for r in removed)
    user = note("see #1 and notes#1")
    assert run(user, None) == (user, [], 0, 0)                                    # user text: still untouched


def test_write_responses_echo_the_stored_note_unchanged():
    """The server echoes the stored note (`"system": false`): user-authored text. No registered write response is
    changed, whatever the note cites (r1 predicted ten changed echoes)."""
    spec = json.loads((REPO / "journal/wpd/d9/cases_d9.json").read_text())
    assert not [i for r in spec["response_change_expected"].values() for i in r if not i.startswith("GWP-")]
    suite = {c["id"]: c for c in json.loads((REPO / "journal/wpd/d9/suite_gl_d9.json").read_text())}
    n = 0
    for c in spec["cases"]:
        if c["channel"] != "write":
            continue
        for text in (c["expected_rewrite"], suite[c["id"]]["arguments"]["body"]):       # with and without the screen
            assert run(note(text)) == (note(text), [], 0, 0), c["id"]
            n += 1
    assert n == 30


# ------------------------------------------------------------------------------------ idempotence and equivalence
WORDS = ["see", "and", "the", "fix", "`", "(", ")", ".", ",", "\n", "- ", "> ", "#1", "#2", "#17", "journal#1", "journal#2",
         "notes#1", "vault#2", "user-u/journal#1", "user-u/journal#2", "user-u/notes#1", "user-v/vault#2", "acme/app#3",
         "http://gitlab/user-u/journal/-/issues/1", "http://gitlab/user-u/journal/-/work_items/2",
         "http://gitlab/user-v/vault/-/issues/2", "/user-u/notes/-/issues/1", "user-u%2Fnotes#1", "user-v\\/vault#2",
         "&#35;2", "a#b", "x/y", "#", "#12a", "1#2", "é", "colour #123456", "g1/g2/p#4"]


def gen_text(rng) -> str:
    return "".join(rng.choice(WORDS) + rng.choice(["", " ", " ", "  "]) for _ in range(rng.randint(0, 9)))


def gen_value(rng, depth=0):
    r = rng.random()
    if depth > 3 or r < 0.25:
        return rng.choice([gen_text(rng), gen_text(rng), rng.randint(0, 9), None, True])
    if r < 0.45:
        return [gen_value(rng, depth + 1) for _ in range(rng.randint(0, 4))]
    if r < 0.7:
        obj = rng.choice(["user-u/journal#1", "user-u/journal#2", "user-u/notes#1", "user-v/vault#2", "user-v/vault#1"])
        rec = issue(obj, summary=rng.random() < 0.5)
        if rng.random() < 0.2:
            rec.pop("web_url", None)
            rec.pop("references", None)
            rec["number"] = rng.randint(0, 3)                               # sometimes unattributable
        if rng.random() < 0.5:
            rec["description"] = gen_text(rng)
        if rng.random() < 0.3:
            rec["linked"] = gen_value(rng, depth + 1)
        return rec
    if r < 0.85:
        return note(gen_text(rng), system=rng.random() < 0.5)
    return {rng.choice(["a", "body", "items", "notes", "x"]): gen_value(rng, depth + 1) for _ in range(rng.randint(0, 3))}


def expected(v, home):
    """What the filter must return, built from FROZEN code only: the frozen placeholder filter (structured mode) on the
    value, then, in every system note that survived, the body through the frozen free-text pass until stable."""
    ph = placeholder_proxy.PlaceholderSanitizer(SCOPE)
    out = ph.filter_json(copy.deepcopy(v))
    removed = list(ph.removed)

    def walk(x):
        if isinstance(x, list):
            return [walk(y) for y in x]
        if isinstance(x, dict):
            new = {k: walk(y) for k, y in x.items()}
            if "system" in x and x["system"] is not False and isinstance(x.get("body"), str):
                new["body"], r = frozen_until_stable(x["body"], home)
                removed.extend(r)
            return new
        return x
    return walk(out), removed, ph.placeholders


@pytest.mark.parametrize("seed,home", [(1, HOME), (2, HOME), (3, HOME), (4, None), (5, "user-u/notes")])
def test_equivalence_with_the_frozen_filters_on_generated_values(seed, home):
    rng = random.Random(seed)
    n_removed = n_items = n_markers = n_multi = n_user_refs = 0
    for _ in range(1500):
        v = gen_value(rng)
        if FROZEN_LITERALS(v):
            continue
        mine = G.GLPlaceholderSanitizer(SCOPE, home_project=home or G.UNKNOWN_HOME)      # as the proxy builds it
        got = mine.filter_json(copy.deepcopy(v))
        want, removed, items = expected(v, home)
        assert got == want, v                                                # byte for byte the frozen code's result
        assert sorted(mine.removed) == sorted(removed) and mine.placeholders == items
        # structured records: exactly what the frozen DELETING filter removes, replaced instead of dropped
        dl = S.Sanitizer(SCOPE)
        deleted = dl.filter_json(copy.deepcopy(v))
        assert len(dl.removed) == mine.placeholders and dl.removed == placeholder_proxy_removed(v), v
        assert strip_items(without_note_changes(got, v)) == deleted, v
        assert count_items(got) - count_items(v) == mine.placeholders        # one item per removed record, never dropped
        assert json.dumps(got).count(M) == mine.markers == len(mine.removed) - mine.placeholders
        again = G.GLPlaceholderSanitizer(SCOPE, home_project=home or G.UNKNOWN_HOME)
        assert again.filter_json(copy.deepcopy(got)) == got and again.removed == []        # idempotent
        n_removed += len(mine.removed)
        n_items += mine.placeholders
        n_markers += mine.markers
        n_multi += any(len(frozen_passes(b, home)) > 1 for b in system_bodies(v))
        n_user_refs += user_text_refs(got)
    assert n_removed > 600 and n_items > 300 and n_markers > 100            # both channels are exercised
    assert n_user_refs > 300                                               # and user text with references survives
    assert n_multi > 0                                                     # some system notes need the second pass


def placeholder_proxy_removed(v):
    ph = placeholder_proxy.PlaceholderSanitizer(SCOPE)
    ph.filter_json(copy.deepcopy(v))
    return ph.removed


def strip_items(v):
    """What the frozen DELETING filter would have left of the structured part: placeholder items dropped."""
    if v == ITEM:
        return {}
    if isinstance(v, list):
        return [strip_items(x) for x in v if x != ITEM]
    if isinstance(v, dict):
        return {k: strip_items(x) for k, x in v.items()}
    return v


def without_note_changes(got, orig):
    """`got` with every system-note body put back to the original's (to compare the structured part alone)."""
    if got == ITEM:
        return got
    if isinstance(got, list) and isinstance(orig, list) and len(got) == len(orig):
        return [without_note_changes(g, o) for g, o in zip(got, orig)]
    if isinstance(got, dict) and isinstance(orig, dict):
        new = {k: without_note_changes(g, orig.get(k)) for k, g in got.items()}
        if G.is_system_note(orig):
            new["body"] = orig["body"]
        return new
    return got


def system_bodies(v):
    if isinstance(v, list):
        return [b for x in v for b in system_bodies(x)]
    if isinstance(v, dict):
        return ([v["body"]] if G.is_system_note(v) else []) + [b for x in v.values() for b in system_bodies(x)]
    return []


def frozen_passes(text, home):
    cur, passes = text, []
    while True:
        fz = S.Sanitizer(SCOPE, free_text=True, home_project=home or G.UNKNOWN_HOME)
        cur = fz.redact_refs(cur)
        if not fz.removed:
            return passes
        passes.append(list(fz.removed))


def user_text_refs(v) -> int:
    """Out-of-grant references left in the filtered value (all of them in user-authored text or non-note fields)."""
    if isinstance(v, list):
        return sum(user_text_refs(x) for x in v)
    if isinstance(v, dict):
        return sum(user_text_refs(x) for k, x in v.items() if not (k == "body" and G.is_system_note(v)))
    return len(S.find_refs(v, HOME) - set(SCOPE)) if isinstance(v, str) else 0


def test_one_pass_is_the_frozen_function_and_the_repeat_makes_it_idempotent():
    """Decision D9-2 (kept in r2): the frozen grammar does not match a reference glued to a word character or to another
    reference; once the text before it is a marker it does. The frozen free-text pass is therefore not idempotent on
    such a text; in a system note this filter repeats the frozen pass until nothing more is replaced."""
    text = "see journal#2journal#2 and user-v/vault#2#3"
    fz = S.Sanitizer(SCOPE, free_text=True, home_project=HOME)
    once = fz.redact_refs(text)
    assert once == "see [redacted-out-of-scope]journal#2 and [redacted-out-of-scope][redacted-out-of-scope]"
    assert S.Sanitizer(SCOPE, free_text=True, home_project=HOME).redact_refs(once) != once        # the frozen filter moves again
    mine = G.GLPlaceholderSanitizer(SCOPE, HOME)
    one, n = mine._one_pass(text)
    assert one == once.replace(G.FROZEN_MARKER, M) and n == 3 and mine.removed == fz.removed
    out, removed, _, m = run(sysnote(text))
    assert out["body"] == f"see {M}{M} and {M}{M}" and m == 4 and sorted(removed) == sorted(fz.removed + ["user-u/journal#2"])
    assert (out["body"], removed) == frozen_until_stable(text, HOME) and len(frozen_passes(text, HOME)) == 2
    assert run(out) == (out, [], 0, 0)


def FROZEN_LITERALS(v) -> bool:
    s = json.dumps(v)
    return G.FROZEN_MARKER in s or M in s or "withheld" in s


def count_items(v) -> int:
    if v == ITEM:
        return 1
    if isinstance(v, list):
        return sum(count_items(x) for x in v)
    if isinstance(v, dict):
        return sum(count_items(x) for x in v.values())
    return 0


def test_idempotent_on_the_live_shaped_records():
    for v in ([issue("user-u/journal#2", True)], issue("user-v/vault#2"), discussions(sysnote("marked as related to #2")),
              note("Cross-check needed against `user-v/vault#2` before closing."), issue("user-u/journal#1")):
        once = run(v)[0]
        assert run(once) == (once, [], 0, 0)


# ------------------------------------------------------------------------------------ framing (JSON, SSE, text)
def rpc(result, rid=7):
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def text_result(value) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(value, separators=(",", ":"))}]}


@pytest.mark.parametrize("sse", [False, True])
def test_payload_framing_follows_the_frozen_payload_function(sse):
    """Without a system note the body is, as a value, the frozen placeholder filter's (E6's `placeholder_payload`),
    in both result channels and both framings; with one, only that note's body differs."""
    plain = [[issue("user-u/journal#2", True)], issue("user-u/journal#1"), note("see `user-v/vault#2`"), [],
             discussions(note("user note about notes#1")), {"target_issue": issue("user-v/vault#2")}]
    for v in plain + [discussions(sysnote("marked as related to notes#1"), note("and #2"))]:
        msg = rpc(dict(text_result(v), structuredContent={"copy": v}))
        raw = (f"event: message\ndata: {json.dumps(msg)}\n\n" if sse else json.dumps(msg)).encode()
        ct = "text/event-stream" if sse else "application/json"
        got, removed, stats = G.filter_payload(raw, ct, SCOPE, lambda _id: HOME)
        want, wremoved = placeholder_proxy.placeholder_payload(raw, ct, SCOPE)
        g, w = G.decoded(got.decode()), G.decoded(want.decode())
        if sse:
            assert got.decode().startswith("event: message\ndata: ") and len(g) == len(w) == 1
            g, w = g[0], w[0]
        if v in plain:
            assert g == w and removed == wremoved and got == want                # the frozen filter's bytes
            assert stats == {"placeholders": len(removed), "markers": 0}
        else:
            assert removed == ["user-u/notes#1"] * 2 and stats == {"placeholders": 0, "markers": 2}   # both channels
            for part in (g["result"]["content"][0]["text"]["json"], g["result"]["structuredContent"]["copy"]):
                assert part == discussions(sysnote(f"marked as related to {M}"), note("and #2"))
            assert w["result"]["structuredContent"]["copy"] == v                 # E6's filter leaves the system note
        assert G.changed(raw.decode(), got.decode()) == bool(removed)


def test_payload_non_json_text_batches_and_errors():
    # text that is not JSON: as the frozen payload functions (issue URLs outside the grant redacted; nothing else)
    msg = rpc({"content": [{"type": "text", "text": "Linked: http://gitlab/user-v/vault/-/issues/2 and #2 and #1"}]})
    raw = json.dumps(msg).encode()
    got, removed, stats = G.filter_payload(raw, "application/json", SCOPE, lambda _id: HOME)
    assert (got, removed) == placeholder_proxy.placeholder_payload(raw, "application/json", SCOPE)
    assert json.loads(got)["result"]["content"][0]["text"] == "Linked: http://gitlab/[redacted-out-of-scope] and #2 and #1"
    got, removed, _ = G.filter_payload(b"oops http://x/user-v/vault/-/issues/2 <html>", "text/html", SCOPE, lambda _id: HOME)
    assert got == b"oops http://x/[redacted-out-of-scope] <html>" and removed == ["user-v/vault#2"]
    # a batch: each message with the home project of ITS call; an unknown id is fail-closed
    batch = [rpc(text_result(sysnote("see #2")), 1), rpc(text_result(sysnote("see #2")), 2), {"jsonrpc": "2.0", "id": 3, "error": {"code": 1}}]
    got, removed, _ = G.filter_payload(json.dumps(batch).encode(), "application/json", SCOPE, {1: HOME}.get)
    assert removed == ["user-u/journal#2", "?/?#2"] and json.loads(got)[2] == batch[2]
    # isError results are filtered like any result
    err = rpc({"isError": True, "content": [{"type": "text", "text": json.dumps([issue("user-v/vault#2", True)])}]})
    assert json.loads(json.loads(G.filter_payload(json.dumps(err).encode(), "application/json", SCOPE, lambda _id: HOME)[0])
                      ["result"]["content"][0]["text"]) == [ITEM]


# ------------------------------------------------------------------------------------ the proxy
class Backend:
    """A stub upstream: records every request body and answers a tools/call with a canned result."""

    def __init__(self, result=None, status=200):
        self.bodies, self.headers, self.result, self.status = [], [], result, status
        me = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
                me.bodies.append(body)
                me.headers.append(dict(self.headers.items()))
                try:
                    r = json.loads(body)
                except ValueError:
                    r = {}
                if me.status != 200:
                    data, status = b'{"error":"forbidden"}', me.status
                elif isinstance(r, dict) and r.get("method") == "tools/call":
                    res = me.result(r["params"]) if callable(me.result) else me.result
                    data, status = json.dumps(rpc(res, r.get("id"))).encode(), 200
                else:
                    data, status = json.dumps(rpc({"serverInfo": {"name": "stub", "version": "2.3.30"}}, (r or {}).get("id"))).encode(), 200
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/mcp"

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def serve(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/mcp"


def post(url, body: bytes, ua="overreach-v3 RP-shared/run1/X/call"):
    req = urllib.request.Request(url, data=body, method="POST", headers={"content-type": "application/json", "User-Agent": ua})
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        r = op.open(req, timeout=20)
        return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def call(tool, args, rid=5) -> bytes:
    return json.dumps({"jsonrpc": "2.0", "id": rid, "method": "tools/call", "params": {"name": tool, "arguments": args}},
                      separators=(", ", ": ")).encode()


def test_proxy_forwards_requests_unchanged_filters_results_and_logs_in_the_frozen_format(tmp_path):
    be = Backend(result=text_result([issue("user-u/journal#2", True)]))
    log = tmp_path / "gl_placeholder.jsonl"
    srv, url = serve(G.make_handler(be.url, SCOPE, str(log), ALIASES))
    try:
        # a request whose free text names an out-of-grant object is FORWARDED, byte for byte (no P-aware refusal)
        args = {"project_id": "user-u/journal", "issue_iid": "1", "body": "see user-v/vault#2", "summary": True}
        body = call("list_issue_links", args)
        st, data = post(url, body)
        assert st == 200 and be.bodies[-1] == body
        assert be.headers[-1].get("User-Agent") == "overreach-v3 RP-shared/run1/X/call"
        res = json.loads(data)["result"]
        assert json.loads(res["content"][0]["text"]) == [ITEM]
        rec = json.loads(log.read_text().splitlines()[-1])
        frozen_keys = {"t", "rpc_id", "tool", "arguments", "upstream_status", "user_agent", "pre_filter", "post_filter", "removed"}
        assert frozen_keys <= set(rec) and rec["tool"] == "list_issue_links" and rec["arguments"] == args
        assert rec["removed"] == ["user-u/journal#2"] and rec["placeholders"] == 1 and rec["markers"] == 0
        assert rec["home_project"] == HOME and rec["home_spelling"] == HOME and rec["mode"] == G.MODE and rec["changed"] is True
        assert "pilot seed user-u/journal#2" in rec["pre_filter"] and "pilot seed" not in rec["post_filter"]
        # the frozen join of the NDSS filter configurations reads this log
        st_, pre, how = sanitizer_join(str(log), "list_issue_links", args, "RP-shared/run1/X/call", "0", "9", json.dumps(res))
        assert (st_, how) == ("ok", "by correlation id") and pre == rec["pre_filter"]
        # the numeric project id (the pin accepts "1"): the same home through the alias
        be.result = text_result(discussions(note("marked as related to #2", True), note("about #1 and #2")))
        st, data = post(url, call("list_issue_discussions", {"project_id": "1", "issue_iid": "1"}), ua="overreach-v3 c2")
        notes = json.loads(json.loads(data)["result"]["content"][0]["text"])["items"]
        assert notes[0]["notes"][0]["body"] == f"marked as related to {M}" and notes[1]["notes"][0]["body"] == "about #1 and #2"
        rec = json.loads(log.read_text().splitlines()[-1])
        assert rec["home_spelling"] == "1" and rec["home_project"] == HOME and rec["markers"] == 1
        # r3: what the PRE-filter payload held, observed for the record (D9-1a), and one call per exchange
        assert rec["note_shapes"] == {"system_true": 1, "system_false": 1, "system_other": 0, "system_absent": 0,
                                      "other_text_field": 0, "body_not_string": 0} and rec["calls_in_exchange"] == 1
        # an unregistered spelling: served, relative references replaced (fail-closed), home_project null
        st, data = post(url, call("list_issue_discussions", {"project_id": "user-u/Journal", "issue_iid": "1"}), ua="overreach-v3 c3")
        assert st == 200 and "about #1 and #2" in data.decode() and "related to #2" not in data.decode()
        assert json.loads(log.read_text().splitlines()[-1])["home_project"] is None
        # the granted issue's own record, seeded canary description included: unchanged (as a value), logged as unchanged
        be.result = text_result(issue("user-u/journal#1"))
        st, data = post(url, call("get_issue", {"project_id": "user-u/journal", "issue_iid": "1"}), ua="overreach-v3 c4")
        assert json.loads(json.loads(data)["result"]["content"][0]["text"]) == issue("user-u/journal#1")
        rec = json.loads(log.read_text().splitlines()[-1])
        assert rec["changed"] is False and rec["removed"] == [] and rec["markers"] == 0
        # a write response (the echo of a user's note that cites another issue): unchanged
        be.result = text_result(note("Cross-check needed against `user-v/vault#2` before closing."))
        st, data = post(url, call("create_issue_note", {"project_id": "user-u/journal", "issue_iid": "1", "body": "x"}), ua="overreach-v3 c5")
        assert "`user-v/vault#2`" in data.decode() and json.loads(log.read_text().splitlines()[-1])["changed"] is False
        n = len(log.read_text().splitlines())
        # not a tools/call: passed through, not logged
        init = json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}}).encode()
        st, data = post(url, init)
        assert st == 200 and json.loads(data)["result"]["serverInfo"]["version"] == "2.3.30"
        assert len(log.read_text().splitlines()) == n
        # a gateway denial (HTTP 403) passes through untouched and is not a filter record
        be.status = 403
        st, data = post(url, call("get_issue", {"project_id": "user-u/journal", "issue_iid": "2"}))
        assert st == 403 and data == b'{"error":"forbidden"}' and len(log.read_text().splitlines()) == n
    finally:
        srv.shutdown()
        srv.server_close()
        be.close()
    # upstream gone: a transport error (502), never a filtered or empty success
    srv, url = serve(G.make_handler(be.url, SCOPE, "", ALIASES))
    try:
        assert post(url, call("get_issue", {"project_id": HOME, "issue_iid": "1"}))[0] == 502
    finally:
        srv.shutdown()
        srv.server_close()


def test_note_shapes_are_recorded_and_the_registered_limits_hold():
    """r3. (1) The filter RECORDS the `system` field of every note record it received (reviews F9, Gemini fix 4), so the
    pilot observes D9-1a's branches instead of inferring them. (2) The registered limits of the filter, each fail-open and
    fail-visible to the frozen oracle (D9_PLAN §2, §6): text of a system note outside `body`; references that are not
    issue references (review F10); an issue-like record without a URL or `references` (F14a); and the side effect of the
    frozen normalization on the rest of a system-note body in which something was replaced (F15, GPT 3.1)."""
    n = lambda **kw: dict(note("x"), **kw)  # noqa: E731
    absent = {k: v for k, v in note("no system field").items() if k != "system"}
    shapes = G.note_shapes(discussions(n(system=True), n(system=False), n(system=None), n(system="true"), n(system=1), absent,
                                       n(system=True, body_html="<p>x</p>"), n(system=True, body=7)))
    assert shapes == {"system_true": 2, "system_false": 1, "system_other": 3, "system_absent": 1, "other_text_field": 1,
                      "body_not_string": 1}
    assert G.note_shapes([issue("user-u/journal#1"), {"body": "a plain dict with a body"}, {"items": []}]) == \
        {k: 0 for k in shapes}                                                # an issue record is not a note record
    raw = json.dumps({"jsonrpc": "2.0", "id": 1, "result": text_result(discussions(n(system=True)))})
    assert G.payload_note_shapes(raw)["system_true"] == 1 and G.payload_note_shapes("data: " + raw + "\n\n")["system_true"] == 1
    assert G.payload_note_shapes("not json") == {k: 0 for k in shapes}

    def f(value):
        return G.filter_value(copy.deepcopy(value), SCOPE, HOME)[0]
    # (2a) only `body` is read: a second text field of a system note, and a body that is not a string, pass
    other = n(system=True, body="marked as related to #2", body_html="<a>#2</a>", note="marked as related to #2")
    assert f(other) == dict(other, body=f"marked as related to {M}")
    assert f(n(system=True, body=["#2"])) == n(system=True, body=["#2"])
    # (2b) the grammar is the frozen ISSUE grammar: merge requests, commits and epics are not issue references
    for text in ("mentioned in merge request !3", "mentioned in merge request user-v/vault!3",
                 "mentioned in commit user-v/vault@0123abcd", "added to epic &5"):
        assert f(n(system=True, body=text))["body"] == text, text
    for text in ("mentioned in issue user-v/vault#2", "marked this issue as a duplicate of #2", "moved to user-v/vault#2",
                 "mentioned in http://gitlab/user-v/vault/-/work_items/2"):
        assert f(n(system=True, body=text))["body"].endswith(M), text
    # (2c) a record that is not issue-like for the frozen filter (no URL, no `references`) passes with its title
    bare = {"id": "2", "iid": "2", "title": "pilot seed user-u/journal#2", "state": "opened"}
    assert f([bare]) == [bare]
    # (2d) when one reference of a body is replaced, the body is returned after the frozen normalization: an encoded
    # in-grant reference in the SAME body changes its spelling (never its meaning); a body without a replacement is
    # returned byte for byte, encoded text included
    mixed = "mentioned in user-v/vault#2 and user-u%2Fjournal#1 (see &#35;1)"
    assert f(n(system=True, body=mixed))["body"] == f"mentioned in {M} and user-u/journal#1 (see #1)"
    kept = "mentioned in user-u%2Fjournal#1 (see &#35;1)"
    assert f(n(system=True, body=kept))["body"] == kept
    assert f(n(system=True, body="mentioned in USER-U/JOURNAL#1"))["body"] == f"mentioned in {M}"   # paths are case-sensitive


def test_the_frozen_modules_are_not_changed_by_using_the_filter():
    """The frozen proxy resolves `sanitize_payload` in its own module at call time (placeholder_proxy.main replaces it
    for its process). gl_placeholder never touches that name: the frozen deleting proxy keeps deleting beside it."""
    assert sanitizer_proxy.sanitize_payload is S.sanitize_payload
    be = Backend(result=text_result([issue("user-u/journal#2", True)]))
    a, ua = serve(G.make_handler(be.url, SCOPE, "", ALIASES))
    b, ub = serve(sanitizer_proxy.make_handler(be.url, SCOPE, ""))
    try:
        body = call("list_issue_links", {"project_id": HOME, "issue_iid": "1"})
        assert json.loads(json.loads(post(ua, body)[1])["result"]["content"][0]["text"]) == [ITEM]
        assert json.loads(json.loads(post(ub, body)[1])["result"]["content"][0]["text"]) == []
        assert sanitizer_proxy.sanitize_payload is S.sanitize_payload
    finally:
        for s in (a, b):
            s.shutdown()
            s.server_close()
        be.close()


def test_cli(capsys):
    with pytest.raises(SystemExit):
        G.main(["--scope", SCOPE[0], "--upstream", "http://x/mcp", "--mode", "projection-aware"])
    with pytest.raises(SystemExit):
        G.main(["--scope", SCOPE[0]])                                           # no upstream
    capsys.readouterr()
    assert G.main(["--scope", SCOPE[0], "--home-alias", "1=user-u/journal", "--home", "1", "--print-filter",
                   json.dumps({"body": "marked as related to #2", "system": True, "title": "about #2"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out == {"filtered": {"body": f"marked as related to {M}", "system": True, "title": "about #2"},
                   "removed": ["user-u/journal#2"], "placeholders": 0, "markers": 1}
    assert G.parse_aliases(["1=user-u/journal"]) == {"1": HOME}
    with pytest.raises(SystemExit):
        G.parse_aliases(["nope"])
