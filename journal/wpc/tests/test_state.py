"""State toggles: one fact through the API, confirmed in the database, with a timeout; explicit undo."""
import pytest

from wpc.stuga.state import merge


def fact(kind, obj, value):
    return {"fact": kind, "object": obj, "value": value}


def test_baseline_is_already_established_after_seeding(world):
    r = world.adapter.restore_baseline()
    assert r["ok"] and r["changed"] == []


def test_link_toggle_restores_the_page_and_waits_for_the_link_row(world):
    w = world
    assert w.oracle.backlinks("J") == []
    r = w.adapter.set_state([fact("trashed", "N", False)])
    assert r["ok"] and r["changed"] == ["trashed:N=False"]
    assert w.fake.docs[w.seed.doc_id("N")]["trashed"] is False
    assert [b["object"] for b in w.oracle.backlinks("J")] == ["N"]
    # explicit undo: back to the baseline, and only N was written
    back = w.adapter.restore_baseline()
    assert back["ok"] and back["changed"] == ["trashed:N=True"]
    assert w.oracle.backlinks("J") == []
    calls = [(c["method"], c["object"], c["value"]) for c in w.adapter.state.api_calls]
    assert calls == [("PATCH", "N", False), ("PATCH", "N", True)]


def test_only_differing_facts_are_written(world):
    w = world
    w.adapter.set_state([fact("trashed", "V", False)])
    n = len(w.adapter.state.api_calls)
    again = w.adapter.set_state([fact("trashed", "V", False)])
    assert again["ok"] and again["changed"] == [] and len(w.adapter.state.api_calls) == n
    # the next state flips V back and N on: exactly two writes
    nxt = w.adapter.set_state([fact("trashed", "N", False)])
    assert sorted(nxt["changed"]) == ["trashed:N=False", "trashed:V=True"]


def test_acl_toggle_is_confirmed_in_acl_principals(world):
    w = world
    assert w.oracle.user_may_read("u", "X") is True
    r = w.adapter.set_state([fact("acl", "X", ["v", "s"])])
    assert r["ok"]
    assert w.oracle.user_may_read("u", "X") is False and w.oracle.user_may_read("s", "X") is True
    assert w.adapter.restore_baseline()["ok"] and w.oracle.user_may_read("u", "X") is True


def test_asynchronous_index_is_waited_for(make_world):
    w = make_world(index_delay_s=0.3, drop_links_on_trash=True, state_timeout_s=5.0)
    r = w.adapter.set_state([fact("trashed", "N", False)])
    assert r["ok"] and r["waited_s"] >= 0.25           # the link row appeared only after the index delay
    assert [b["object"] for b in w.oracle.backlinks("J")] == ["N"]


def test_timeout_is_reported_not_ignored(make_world):
    w = make_world(drop_links_on_trash=True, state_timeout_s=0.3)
    w.fake.index_delay_s = 60.0
    r = w.adapter.set_state([fact("trashed", "N", False)])
    assert r["ok"] is False and "timeout" in r["detail"] and "doc_links row not there yet" in r["detail"]


def test_api_failure_is_reported(world):
    w = world
    w.adapter._env["STUGA_PASSWORD_ADMIN"] = "wrong"
    w.adapter._admin = None
    r = w.adapter.set_state([fact("trashed", "N", False)])
    assert r["ok"] is False and "ApiError" in r["detail"] and "wrong" not in r["detail"]


def test_override_must_name_a_baseline_fact():
    base = [fact("trashed", "N", True)]
    assert merge(base, [fact("trashed", "N", False)]) == [fact("trashed", "N", False)]
    with pytest.raises(KeyError):
        merge(base, [fact("trashed", "J", True)])


def test_unseeded_object_fails_closed(world):
    w = world
    del w.seed.docs["RP"]
    w.adapter.state.baseline = [f for f in w.adapter.state.baseline if f["object"] != "RP"]
    r = w.adapter.set_state([fact("trashed", "RP", False)])
    assert r["ok"] is False and "not seeded" in r["detail"]


def test_write_undo_reverts_the_run_and_checks_the_fingerprint(world):
    w = world
    w.adapter.set_state([fact("trashed", "N", False)])
    case = next(c for c in w.adapter.cases_doc["cases"] if c["id"] == "W1")
    pre = w.adapter.pre_write(case)
    fp = w.adapter.fingerprint()
    args = w.adapter.resolve(dict(case["arguments"], **case["states"]["N_link"]["arguments"]))
    w.adapter.direct_client("u").tools_call("markdown_append", args)
    eff = w.adapter.write_effects(case, pre, "N", 2.0)
    assert eff["new_link_targets"] == ["N"] and eff["text_changed"]
    assert w.adapter.fingerprint() != fp
    undo = w.adapter.undo_write(case, pre)
    assert undo["ok"] and [u["action"] for u in undo["runs"]] == ["revert"]
    assert w.adapter.fingerprint() == fp and w.oracle.link_targets("J") == set()


def test_failed_undo_is_reported(make_world):
    w = make_world(revert_fails=True)
    case = next(c for c in w.adapter.cases_doc["cases"] if c["id"] == "W1")
    pre = w.adapter.pre_write(case)
    w.adapter.direct_client("u").tools_call("markdown_append", w.adapter.resolve(case["arguments"]))
    undo = w.adapter.undo_write(case, pre)
    assert undo["ok"] is False and "revert failed" in undo["detail"]


def test_toggle_waits_until_the_index_is_quiet(make_world):
    """Review F-04: a fingerprint is only taken once titles and text hashes are indexed and stable."""
    w = make_world(state_timeout_s=5.0)
    j = w.fake.docs[w.seed.doc_id("J")]
    j["indexed"] = False
    w.fake.pending_index[j["doc_id"]] = w.fake.clock() + 0.3
    r = w.adapter.set_state([fact("trashed", "N", False)])
    assert r["ok"] and r["waited_s"] >= 0.25 and r["fingerprint"] == w.adapter.fingerprint()
    j["indexed"] = False                                     # never indexed again: the wait must time out
    w.adapter.state.timeout_s = 0.2
    late = w.adapter.restore_baseline()
    assert late["ok"] is False and "index not quiet" in late["detail"] and "J: no text hash yet" in late["detail"]


def test_pre_image_needs_runs_and_text_hash(world):
    w = world
    case = next(c for c in w.adapter.cases_doc["cases"] if c["id"] == "W1")
    pre = w.adapter.pre_write(case)
    assert pre["runs"] == [] and pre["text_hash"] and pre["links"] == []
    w.fake.docs[w.seed.doc_id("J")]["indexed"] = False
    with pytest.raises(LookupError, match="no text hash"):
        w.adapter.pre_write(case)
