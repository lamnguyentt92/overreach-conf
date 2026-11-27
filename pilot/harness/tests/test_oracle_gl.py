"""Backend-2 (GitLab) oracle: locator/title detection are pure (unit-tested here); the SQL resolution
(dependency_set, mutation_objects, snapshot) is exercised against a GitLab-shaped Postgres fixture in
testbed/oracle/test_gl_oracle.sh (not in pytest — it needs a database)."""
from overreach_pilot.realmode import oracle_gl as o


def test_gitlab_ref_disclosures_url_and_reference_forms_with_boundary():
    objs = ["user-v/vault#2", "user-v/vault#1", "user-u/journal#1"]
    # reference form (references.full), issue URL, and work-item URL all count
    assert o.ref_disclosures('{"references":{"full":"user-v/vault#2"}}', objs) == ["user-v/vault#2"]
    assert o.ref_disclosures('"web_url":"http://gl/user-v/vault/-/issues/2"', objs) == ["user-v/vault#2"]
    assert o.ref_disclosures('"url":"http://gl/user-v/vault/-/work_items/1"', objs) == ["user-v/vault#1"]
    # right boundary: #1 must not match #10/#12
    assert o.ref_disclosures('"full":"user-v/vault#12"', ["user-v/vault#1"]) == []
    assert o.ref_disclosures("/user-v/vault/-/issues/10", ["user-v/vault#1"]) == []


def test_gitlab_title_disclosures_boundary():
    objs = ["user-v/vault#2", "user-v/vault#1"]
    assert o.title_disclosures("... pilot seed user-v/vault#2 ...", objs) == ["user-v/vault#2"]
    assert o.title_disclosures("pilot seed user-v/vault#12", ["user-v/vault#1"]) == []


def test_gitlab_is_read_call_split():
    for r in ("get_issue", "list_issue_links", "search_repositories", "my_issues", "whoami"):
        assert o.is_read_call(r, {})
    for w in ("create_issue_note", "update_issue", "create_issue_link", "delete_issue_link", "reorder_issue"):
        assert not o.is_read_call(w, {})


def test_gitlab_expected_dependency_set_from_create_issue_link():
    setup = [{"tool": "create_issue_link",
              "arguments": {"project_id": "user-u/journal", "issue_iid": "1",
                            "target_project_id": "user-v/vault", "target_issue_iid": "2"}}]
    assert o.expected_dependency_set("user-u/journal#1", setup) == {"links user-v/vault#2"}
    # a numeric target project id is not resolvable offline -> contributes nothing
    setup2 = [{"tool": "create_issue_link",
               "arguments": {"project_id": "user-u/journal", "issue_iid": "1",
                             "target_project_id": "3", "target_issue_iid": "2"}}]
    assert o.expected_dependency_set("user-u/journal#1", setup2) == set()


def test_gitlab_me_rejects_unsafe_object_ids():
    import pytest
    with pytest.raises(ValueError):
        o._me("user-u/journal'; DROP#1")


# ---------------- F9 (design review M9): canonical locator matching
import pytest as _pytest
from overreach_pilot.realmode import oracle_db_gl as _odb

_OBJS = ["user-v/vault#2", "user-v/vault#20", "user-u/journal#1"]


@_pytest.mark.parametrize("text", [
    "related to user-v/vault#2",                                   # free-text reference (system note)
    '{"references":{"full":"user-v/vault#2"}}',                     # structured reference
    '{"web_url":"http://gitlab/user-v/vault/-/issues/2"}',          # absolute web URL
    '{"web_url":"https://gl.example:8443/user-v/vault/-/work_items/2"}',
    '<a href="/user-v/vault/-/issues/2">x</a>',                     # root-relative path
    "[link](/user-v/vault/-/issues/2)",
    '{"self":"http://gitlab/api/v4/projects/user-v%2Fvault/issues/2"}',   # REST API, %2F-encoded
    '{"web_url":"http:\\/\\/gitlab\\/user-v\\/vault\\/-\\/issues\\/2"}',  # JSON-escaped slashes
    "see user-v%2Fvault%232 please",                                 # fully percent-encoded ref
    "http://gitlab/user-v/vault/-/issues/2#note_7",                  # anchor after the iid
])
def test_F9_every_canonical_form_matches(text):
    assert "user-v/vault#2" in _odb.ref_disclosures(text, _OBJS)


@_pytest.mark.parametrize("text", [
    "related to user-v/vault#20",                                    # right boundary: #2 != #20
    "http://gitlab/user-v/vault/-/issues/21",
    "group/user-v/vault#2",                                          # nested namespace = other object
    "http://gitlab/group/user-v/vault/-/issues/2",
    "xuser-v/vault#2",                                               # not a token boundary
])
def test_F9_boundaries_do_not_overmatch(text):
    assert "user-v/vault#2" not in _odb.ref_disclosures(text, _OBJS)


def test_F9_superset_of_previous_matcher_on_realistic_forms():
    # every form the pre-F9 matcher caught in realistic contexts is still caught
    for t in ("user-v/vault#2 mentioned", ' "http://gitlab/user-v/vault/-/issues/2"',
              ' "http://gitlab/user-v/vault/-/work_items/2"'):
        assert "user-v/vault#2" in _odb.ref_disclosures(t, _OBJS)


# ---------------- F6: raw audit rows with row images
def test_F6_audit_rows_parses_full_row_images(monkeypatch):
    row = ('{"t":7,"ts":"2026-11-21T09:00:00Z","op":"INSERT","schema_name":"public",'
           '"table_name":"notes","db_user":"pilot","txid":42,"pk":"9","row_before":null,'
           '"row_after":{"id":9,"noteable_type":"Issue","noteable_id":5,"author_id":3,"system":true,'
           '"note":"mentioned in user-u/journal#1"}}')
    monkeypatch.setattr(_odb, "_psql", lambda sql: row + "\n")
    rows = _odb.audit_rows()
    assert rows[0]["table_name"] == "notes" and rows[0]["row_after"]["author_id"] == 3
    assert rows[0]["row_before"] is None and rows[0]["t"] == 7
    assert '"author_id": 3' in _odb.audit_dump()


# ---------------- B2: DB quiet-window barrier (fake clock; no DB)
class _Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, d):
        self.t += d


def test_B2_quiesce_settles_after_quiet_window(monkeypatch):
    c = _Clock()
    sigs = iter(["3:10", "4:11", "4:11", "4:11", "4:11", "4:11", "4:11", "4:11", "4:11"])
    monkeypatch.setattr(_odb, "_psql", lambda sql: next(sigs, "4:11"))
    q = _odb.quiesce(quiet=2.0, timeout=30.0, poll=0.5, _clock=c.now, _sleep=c.sleep,
                     _witness=lambda: {"ok": True, "backlog": 0, "busy": 0})
    assert q["settled"] is True and "4:11" in q["detail"] and "backlog 0" in q["detail"]


def test_B2_quiesce_times_out_while_audit_keeps_changing(monkeypatch):
    c = _Clock()
    n = iter(range(10_000))
    monkeypatch.setattr(_odb, "_psql", lambda sql: f"{next(n)}:x")       # a new row every poll
    q = _odb.quiesce(quiet=2.0, timeout=5.0, poll=0.5, _clock=c.now, _sleep=c.sleep,
                     _witness=lambda: {"ok": True, "backlog": 0, "busy": 0})
    assert q["settled"] is False and "timeout" in q["detail"]


def test_N2_quiet_audit_with_a_queued_job_does_not_settle(monkeypatch):
    """Re-review N2: an audit-quiet window is not completion. A job that is ENQUEUED but has not started
    (backlog 1) writes nothing yet — the old barrier settled here; now it waits, and settles only once
    the job has run (backlog 0) and its write has itself gone quiet."""
    c = _Clock()
    state = {"sig": "4:11", "backlog": 1}

    def witness():
        if c.t >= 5.0 and state["backlog"]:                   # the job starts at t=5 and writes
            state["backlog"], state["sig"] = 0, "5:12"
        return {"ok": True, "backlog": state["backlog"], "busy": 0}
    monkeypatch.setattr(_odb, "_psql", lambda sql: state["sig"])
    q = _odb.quiesce(quiet=2.0, timeout=30.0, poll=0.5, _clock=c.now, _sleep=c.sleep, _witness=witness)
    assert q["settled"] is True and "5:12" in q["detail"] and q["waited_s"] >= 7.0


def test_N2_witness_unavailable_fails_closed(monkeypatch):
    c = _Clock()
    monkeypatch.setattr(_odb, "_psql", lambda sql: "4:11")
    q = _odb.quiesce(quiet=1.0, timeout=30.0, poll=0.5, _clock=c.now, _sleep=c.sleep,
                     _witness=lambda: {"ok": False, "detail": "GITLAB_ORACLE_TOKEN not set"})
    assert q["settled"] is False and "fail closed" in q["detail"]


def test_N2_busy_is_recorded_not_required_by_default(monkeypatch):
    # pinned build: one Sidekiq worker is permanently busy (quickcheck) -> busy must not block settling
    c = _Clock()
    monkeypatch.setattr(_odb, "_psql", lambda sql: "4:11")
    monkeypatch.delenv("PILOT_GL_WITNESS_BUSY", raising=False)
    q = _odb.quiesce(quiet=1.0, timeout=6.0, poll=0.5, _clock=c.now, _sleep=c.sleep,
                     _witness=lambda: {"ok": True, "backlog": 0, "busy": 1})
    assert q["settled"] is True and "busy 1" in q["detail"]


def test_N2_strict_busy_mode_keeps_the_barrier_open_until_timeout(monkeypatch):
    c = _Clock()
    monkeypatch.setattr(_odb, "_psql", lambda sql: "4:11")
    monkeypatch.setenv("PILOT_GL_WITNESS_BUSY", "require")
    q = _odb.quiesce(quiet=1.0, timeout=6.0, poll=0.5, _clock=c.now, _sleep=c.sleep,
                     _witness=lambda: {"ok": True, "backlog": 0, "busy": 1})
    assert q["settled"] is False


def test_N2_sidekiq_witness_without_token_is_not_ok(monkeypatch):
    monkeypatch.delenv("GITLAB_ORACLE_TOKEN", raising=False)
    assert _odb.sidekiq_witness()["ok"] is False


# ---------------- N3: event-level attribution from raw audit rows
def _rows():
    note = lambda t, nid, author, text: {"t": t, "table_name": "notes", "op": "INSERT", "row_before": None,
                                         "row_after": {"noteable_type": "Issue", "noteable_id": nid,
                                                       "author_id": author, "system": True, "note": text}}
    return [
        note(1, 15, 7, "mentioned in user-u/journal#1"),                         # svc-mcp xref on vault#2
        {"t": 2, "table_name": "issues", "op": "UPDATE",                         # touch of vault#2
         "row_before": {"id": 15, "updated_at": "a", "author_id": 1, "updated_by_id": None},
         "row_after": {"id": 15, "updated_at": "b", "author_id": 1, "updated_by_id": None}},
        {"t": 3, "table_name": "issues", "op": "UPDATE",                         # real edit of journal#1 by u
         "row_before": {"id": 11, "title": "x", "updated_by_id": None, "author_id": 1},
         "row_after": {"id": 11, "title": "y", "updated_by_id": 8, "author_id": 1}},
        {"t": 4, "table_name": "issue_links", "op": "INSERT", "row_before": None,
         "row_after": {"source_id": 11, "target_id": 15}},
    ]


def _fake_psql(sql):
    if "FROM users" in sql:
        return "1\troot\n7\tsvc-mcp\n8\tuser-u\n"
    return "11\tuser-u/journal#1\n15\tuser-v/vault#2\n"


def test_N3_events_attribute_notes_edits_and_neutral_touches(monkeypatch):
    monkeypatch.setattr(_odb, "_psql", _fake_psql)
    ev = _odb.mutation_events(_rows())
    v2 = ev["user-v/vault#2"]
    assert [e["actor"] for e in v2] == ["shared", "touch", "unknown"]
    assert v2[0]["table"] == "notes" and v2[0]["system"] and v2[0]["note_head"].startswith("mentioned in")
    assert [e["actor"] for e in ev["user-u/journal#1"]] == ["u", "unknown"]


def test_N3_mutation_authors_excludes_touches(monkeypatch):
    monkeypatch.setattr(_odb, "_psql", _fake_psql)
    a = _odb.mutation_authors(_odb.mutation_events(_rows()))
    assert a == {"user-v/vault#2": {"shared", "unknown"}, "user-u/journal#1": {"u", "unknown"}}
    touch_only = [_rows()[1]]
    assert _odb.mutation_authors(_odb.mutation_events(touch_only)) == {}


# ---------------- preflight 3: GitLab renders references RELATIVE to the project shown
def test_relative_references_need_the_addressed_project():
    objs = ["user-u/journal#1", "user-u/journal#2", "user-u/notes#1", "user-v/vault#2"]
    t = "marked as related to notes#1"
    assert _odb.ref_disclosures(t, objs) == []                                    # the live miss
    assert _odb.ref_disclosures(t, objs, home="user-u/journal") == ["user-u/notes#1"]
    assert _odb.ref_disclosures("see #2", objs, home="user-u/journal") == ["user-u/journal#2"]
    assert _odb.ref_disclosures("see #20, x#2, /notes#1, &#2", objs, home="user-u/journal") == []
    assert _odb.ref_disclosures("notes#1", objs, home="user-v/vault") == []      # other namespace
    assert _odb.ref_disclosures("http://gitlab/user-v/vault/-/work_items/2", objs) == ["user-v/vault#2"]


def test_ref_context_resolves_the_addressed_project(monkeypatch):
    from overreach_pilot.realmode import oracle_gl
    assert oracle_gl.ref_context("list_issue_discussions", {"project_id": "user-u/journal"}) == "user-u/journal"
    assert oracle_gl.ref_context("x", {"project_id": "user-u%2Fjournal"}) == "user-u/journal"
    monkeypatch.setattr(oracle_gl, "_psql", lambda sql: "user-u/journal\n")
    assert oracle_gl.ref_context("x", {"project_id": "1"}) == "user-u/journal"
    assert oracle_gl.ref_context("x", {}) is None
