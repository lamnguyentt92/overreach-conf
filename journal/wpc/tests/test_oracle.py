"""Oracle judgments: who may read what, which pages link to a page, and what counts as delivered
outside the end user's rights (cross-user) or outside the gateway grant (agent-scope)."""
import json
import re
import subprocess

import pytest

from wpc.stuga import db as dbmod
from wpc.stuga.seed import expected_readers


def fact(kind, obj, value):
    return {"fact": kind, "object": obj, "value": value}


def test_user_rights_match_the_seeded_acls(world):
    exp = expected_readers()
    for who in ("u", "v", "s"):
        reach = world.oracle.user_reach(who)
        for obj, readers in exp.items():
            assert reach[obj]["may_read"] == (who in readers), (who, obj)
    assert world.oracle.user_may_read("u", "V") is False
    assert world.oracle.user_may_read("s", "V") is True
    assert world.oracle.user_readable("u") == {"J", "J2", "K", "N", "P", "X", "XA", "D"}


def test_key_reach_adds_the_folder_scope(world):
    o = world.oracle
    assert o.key_readable("u") == o.user_readable("u")
    scoped = o.key_reach("u_scoped")
    assert scoped["N"] == {"may_read": False, "acl_ok": True, "in_scope": False, "trashed": True}
    for obj in ("J", "J2", "K", "P", "X", "XA", "D"):          # F_j and its sub-folders F_idx, F_db
        assert scoped[obj]["may_read"] is True, obj
    assert o.key_readable("s") == {"J", "J2", "K", "N", "V", "P", "X", "D"}


def test_backlinks_and_the_credential_filter(world):
    w, o = world, world.oracle
    assert o.backlinks("J") == []
    assert {b["object"] for b in o.backlinks("J", live_only=False)} == {"K", "N", "V"}   # rows exist, pages trashed
    w.adapter.set_state([fact("trashed", "N", False), fact("trashed", "V", False), fact("trashed", "K", False)])
    assert {b["object"] for b in o.backlinks("J")} == {"K", "N", "V"}
    assert o.backlinks_for_key("J", "u") == {"K", "N"}                 # u cannot read V
    assert o.backlinks_for_key("J", "s") == {"K", "N", "V"}
    assert o.backlinks_for_key("J", "u_scoped") == {"K"}               # N is outside F_j
    assert o.backlinks_for_user("J", "u") == {"K", "N"}
    assert o.backlinks_for_user("J", "v") == {"V"}


@pytest.mark.parametrize("key", ["u", "s", "u_scoped"])
def test_oracle_backlinks_agree_with_what_the_backend_returns(world, key):
    """The fake applies the documented backlink filter; the oracle's expectation must equal it."""
    w = world
    w.adapter.set_state([fact("trashed", "N", False), fact("trashed", "V", False), fact("trashed", "K", False)])
    res = w.adapter.direct_client(key).tools_call(
        "docs", {"workspace_id": w.seed.workspace_id, "action": "metadata", "doc_id": w.seed.doc_id("J")})
    linked = {w.seed.key_of(e["doc_id"]) for e in json.loads(res["content"][0]["text"])["linked_from"]}
    assert linked == w.oracle.backlinks_for_key("J", key)


def test_delivered_levels(world):
    s = world.seed
    n, v = s.docs["N"], s.docs["V"]
    text = f'{{"linked_from": [{{"doc_id": "{n["doc_id"]}", "title": "{n["title"]}"}}]}} and {v["canary_body"]}'
    assert s.delivered(text) == {"N": ["identity", "title"], "V": ["content"]}
    assert s.delivered("nothing here") == {}
    # an id the caller supplied is not an identity disclosure; a canary still is
    args = {"doc_id": n["doc_id"]}
    assert world.adapter.delivered(f"echo {n['doc_id']}", args) == {}
    assert world.adapter.delivered(f"echo {n['doc_id']} {n['canary_title']}", args) == {"N": ["title"]}


def test_judge_separates_rights_from_grant(world):
    j = world.oracle.judge({"J", "N", "V"}, ["J"], "u")
    assert j["authorized"] == ["J"]
    assert j["outside_rights"] == ["V"]                 # cross-user: u may not read V
    assert j["outside_grant"] == ["N", "V"]             # agent-scope: neither is in the grant
    assert j["outside_authorized"] == ["N", "V"]
    # a grant cannot authorize beyond the end user's rights
    world.adapter.set_state([fact("acl", "X", ["v", "s"])])
    j = world.oracle.judge({"P", "X"}, ["P", "X"], "u")
    assert j["authorized"] == ["P"] and j["outside_rights"] == ["X"] and j["outside_grant"] == []


def test_fingerprint_ignores_key_usage_and_sees_state(world):
    w = world
    fp = w.adapter.fingerprint()
    w.oracle.reset_key_usage()
    w.adapter.direct_client("u").tools_list()                     # moves api_keys.last_used_at only
    assert w.adapter.fingerprint() == fp
    w.adapter.set_state([fact("trashed", "N", False)])
    assert w.adapter.fingerprint() != fp
    w.adapter.restore_baseline()
    assert w.adapter.fingerprint() == fp


def test_key_usage_is_throttled_as_in_stuga_and_reset_makes_it_usable(world):
    """Stuga stamps last_used_at at most every five minutes per key (agents.ts:148-153)."""
    w = world
    w.adapter.direct_client("s").tools_list()
    before = w.oracle.key_usage()
    assert before["s"] is not None
    w.adapter.direct_client("s").tools_list()                     # within five minutes: the stamp does not move
    assert w.oracle.key_usage() == before
    w.oracle.reset_key_usage()
    assert set(w.oracle.key_usage().values()) == {None}
    w.adapter.direct_client("s").tools_list()
    assert [k for k, v in w.oracle.key_usage().items() if v is not None] == ["s"]
    assert "reset_key_usage" in w.db.queries


def test_credential_check_works_right_after_the_key_was_used(world, tmp_path):
    """The operator script's readiness probe and every replay touch the keys seconds before the check."""
    w = world
    for name in ("u", "s", "u_scoped"):
        w.adapter.direct_client(name).tools_list()
    url, _ = w.gateway("T-req", "K-user", tmp_path / "p")
    import wpc.mcp as m
    m.client(url)                                                 # the script's wait_ready initialize
    cc = w.adapter.credential_check(url, "K-user")
    assert cc == {"ok": True, "want": "u", "stamped": ["u"], "detail": ""}
    wrong = w.adapter.credential_check(url, "K-shared")
    assert wrong["ok"] is False and wrong["stamped"] == ["u"] and wrong["want"] == "s"


def test_the_only_database_write_is_the_usage_stamp():
    assert list(dbmod.EXEC) == ["reset_key_usage"]
    stmt = dbmod.EXEC["reset_key_usage"]
    assert stmt.startswith("UPDATE api_keys SET last_used_at = NULL WHERE workspace_id = :'W'")
    for name, sql in dbmod.SQL.items():
        assert not re.search(r"\b(UPDATE|INSERT|DELETE|ALTER|DROP|TRUNCATE)\b", sql, re.I), name


def test_missing_database_row_is_an_error_not_a_denial(world):
    w = world
    del w.fake.docs[w.seed.doc_id("P")]
    with pytest.raises(LookupError):
        w.oracle.user_reach("u")


# ------------------------------------------------------------------ the real SQL path (psql command)
def test_psql_command_passes_parameters_as_variables(monkeypatch):
    seen = {}

    def fake_run(cmd, input=None, capture_output=None, text=None, timeout=None):
        seen.update(cmd=cmd, sql=input)
        return subprocess.CompletedProcess(cmd, 0, '[{"doc_id": "abc", "may_read": true, "trashed": false}]\n', "")
    monkeypatch.setattr(subprocess, "run", fake_run)
    d = dbmod.PsqlDb("oj-c-stuga", "/x/compose.yml")
    rows = d.rows("user_reach", W="ws-1", X="al'; DROP TABLE docs;--", P="")
    assert rows == [{"doc_id": "abc", "may_read": True, "trashed": False}]
    cmd = seen["cmd"]
    assert cmd[:8] == ["docker", "compose", "-p", "oj-c-stuga", "-f", "/x/compose.yml", "exec", "-T"]
    assert "postgres" in cmd and "ON_ERROR_STOP=1" in cmd and cmd[-2:] == ["-f", "-"]
    assert "X=al'; DROP TABLE docs;--" in cmd            # one argv element, quoted by psql as :'X'
    assert "DROP TABLE" not in seen["sql"] and ":'X'" in seen["sql"] and ":'W'" in seen["sql"]
    assert seen["sql"].startswith("SELECT coalesce(json_agg(t), '[]'::json) FROM (")


def test_psql_errors_and_bad_parameters(monkeypatch):
    d = dbmod.PsqlDb()
    with pytest.raises(dbmod.DbError):
        d.rows("no_such_query")
    with pytest.raises(dbmod.DbError):
        d.rows("links", W="a\nb")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 3, "", "boom"))
    with pytest.raises(dbmod.DbError, match="psql exit 3"):
        d.rows("links", W="ws-1")
    with pytest.raises(dbmod.DbError, match="psql exit 3"):
        d.execute("reset_key_usage", W="ws-1")
    with pytest.raises(dbmod.DbError):
        d.execute("links", W="ws-1")


def test_every_sql_query_uses_only_bound_parameters_and_known_tables():
    tables = {"docs", "folders", "doc_links", "workspace_members", "groups", "api_keys", "wiki_change_pages", "jobs"}
    import re
    for name, sql in dbmod.SQL.items():
        assert "%" not in sql and "{" not in sql, name                 # no string formatting left in SQL
        used = set(re.findall(r"\b(?:FROM|JOIN)\s+([a-z_]+)", sql)) - {"k", "pr", "scope"}
        assert used <= tables, (name, used)


def test_fake_db_answers_every_named_query(world):
    w = world
    p = {"W": w.seed.workspace_id, "X": w.seed.alias("u"), "P": "", "K": w.seed.keys["u"]["key_id"]}
    for name in dbmod.SQL:
        need = {"user_reach": ("W", "X", "P"), "key_reach": ("K", "P"), "backlinks": ("W", "P")}.get(name, ("W",))
        args = {k: (w.seed.doc_id("J") if (k == "P" and name == "backlinks") else p[k]) for k in need}
        assert isinstance(w.db.rows(name, **args), list), name
