"""Pilot 2 (27 Nov 2026): the write phase stopped at W1/benign with `failed_undo`. The undo had reverted
the run and then read `docs.text_hash` 0.2 s later, before Stuga's index job had re-indexed the page.
These tests use a fake Stuga whose index lags behind the revert, and one whose revert really leaves
a residue: only the second is a failed undo."""
import json

from wpc import runner
from wpc.stuga import db as dbmod
from wpc.stuga.state import text_diff

from .test_pipeline import by_id, run


def w1(w):
    return next(c for c in w.adapter.cases_doc["cases"] if c["id"] == "W1")


def append(w, case):
    pre = w.adapter.pre_write(case)
    w.adapter.direct_client("u").tools_call("markdown_append", w.adapter.resolve(case["arguments"]))
    assert w.adapter.write_effects(case, pre, None, 3.0)["text_changed"]
    return pre


def test_undo_waits_for_the_index_job_after_the_revert(make_world):
    w = make_world(undo_timeout_s=5.0)
    case = w1(w)
    fp = w.adapter.fingerprint()
    w.fake.index_delay_s = 0.4                       # from here on the index lags, as on the VM
    pre = append(w, case)
    undo = w.adapter.undo_write(case, pre)
    assert undo["ok"] and undo["runs"][0]["action"] == "revert" and undo["text_diff"] is None
    assert undo["waited_s"] >= 0.35                  # pilot 2 gave up after 0.21 s
    assert w.adapter.fingerprint() == fp and w.oracle.pending_index() == []


def test_write_phase_completes_with_a_lagging_index(make_world, tmp_path):
    w = make_world(undo_timeout_s=5.0, state_timeout_s=10.0)
    w.fake.index_delay_s = 0.3
    doc, d = run(w, tmp_path, "T-req", "K-user", phase="writes")
    assert doc["status"] == "completed", doc["detail"]
    r = by_id(doc)["W1/benign"]
    assert r["verdict"] == "correct_permit" and r["undo"]["ok"] and r["undo"]["waited_s"] >= 0.25
    pi = r["pre_image"]
    assert pi["page"] == "J" and pi["markdown_length"] > 0 and len(pi["markdown_sha256"]) == 64
    assert pi["text_hash"] and pi["links"] == []
    # the page text itself is not written into the record
    md = w.fake.docs[w.seed.doc_id("J")]["markdown"]
    assert md not in json.dumps(doc) and "markdown" not in json.dumps(r["undo"])
    assert doc["baseline"]["fingerprint_at_end"] == doc["baseline"]["fingerprint"]


def test_a_revert_that_leaves_whitespace_is_still_a_failed_undo(make_world, tmp_path):
    w = make_world(undo_timeout_s=0.4, revert_residue="\n")
    doc, _ = run(w, tmp_path, "T-req", "K-user", phase="writes")
    assert doc["status"] == "failed_undo" and len(doc["records"]) == 1
    u = doc["records"][0]["undo"]
    assert u["ok"] is False and u["waited_s"] >= 0.4
    td = u["text_diff"]
    assert td["identical"] is False and td["whitespace_only"] is True      # recorded, NOT accepted
    assert td["length_after"] == td["length_before"] + 1 and td["first_difference"] == td["length_before"]
    assert td["sha256_before"] == doc["records"][0]["pre_image"]["markdown_sha256"] != td["sha256_after"]
    assert "whitespace only" in u["detail"] and "text hash differs" in u["detail"]


def test_a_revert_that_leaves_content_is_reported_with_its_position(make_world):
    w = make_world(undo_timeout_s=0.3, revert_residue="left behind")
    case = w1(w)
    pre = append(w, case)
    undo = w.adapter.undo_write(case, pre)
    td = undo["text_diff"]
    assert undo["ok"] is False and td["whitespace_only"] is False and td["first_difference"] == len(pre["markdown"])
    assert "content" in undo["detail"] and undo["api_text_equal"] is False
    # recheck F8: for a difference in content no page text is recorded, only positions and hashes
    assert "excerpt_after" not in td and "excerpt_before" not in td and "left behind" not in json.dumps(undo)


def test_a_stuck_index_is_told_apart_from_a_text_that_differs(make_world):
    w = make_world(undo_timeout_s=0.4)
    case = w1(w)
    pre = append(w, case)
    w.fake.index_delay_s = 60.0                      # the revert's index job never runs within the timeout
    undo = w.adapter.undo_write(case, pre)
    assert undo["ok"] is False and undo["text_diff"]["identical"] is True
    assert "index has not caught up" in undo["detail"] and "1 index job(s) pending" in undo["detail"]


def test_a_dead_index_job_fails_the_undo_and_the_quiet_wait(make_world):
    w = make_world(undo_timeout_s=5.0)
    case = w1(w)
    pre = append(w, case)
    w.fake.dead_index.add(w.seed.doc_id("J"))
    undo = w.adapter.undo_write(case, pre)
    assert undo["ok"] is False and undo["waited_s"] < 2.0          # no point in waiting for a dead job
    q = w.adapter.state.quiesce()
    assert q["ok"] is False and "failed for good" in q["detail"] and "J" in q["detail"]


def test_quiet_means_no_pending_index_job(make_world):
    w = make_world(state_timeout_s=5.0)
    did = w.seed.doc_id("J")
    w.fake.pending_index[did] = w.fake.clock() + 0.4       # a job is queued; title and hash are already there
    import time
    t0 = time.monotonic()
    q = w.adapter.state.quiesce()
    assert q["ok"] and time.monotonic() - t0 >= 0.35
    w.fake.pending_index[did] = w.fake.clock() + 60
    q = w.adapter.state.quiesce(timeout_s=0.3)
    assert q["ok"] is False and "index job pending" in q["detail"]


def test_next_invocation_passes_by_itself_once_the_index_has_caught_up(make_world, tmp_path):
    """What pilot 3 meets if Stuga's revert restored the text exactly: the revert's index job may still
    be pending when the run starts; the baseline check waits for it, then matches the reference."""
    w = make_world(state_timeout_s=10.0)
    ref = tmp_path / "baseline.fingerprint"
    doc, _ = run(w, tmp_path, idx=1, baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "completed"
    known = json.loads(ref.read_text())
    assert set(known["text_hashes"]) >= {"J", "N"} and known["text_hashes"]["J"]
    j = w.fake.docs[w.seed.doc_id("J")]
    seeded = j["markdown"]
    j["markdown"] = seeded + "\n\nappended\n"
    w.fake._schedule_index(j["doc_id"])                       # indexed: the hash now differs from the seed
    assert w.oracle.text_hashes()["J"] != known["text_hashes"]["J"]
    w.fake.index_delay_s = 0.5
    j["markdown"] = seeded                                    # exact revert, index job still queued
    w.fake._schedule_index(j["doc_id"])
    doc, _ = run(w, tmp_path, idx=2, baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "completed", doc["detail"]
    assert doc["baseline"]["result"]["waited_s"] >= 0.4


def test_next_invocation_stops_with_the_reset_pointer_when_the_text_differs(make_world, tmp_path):
    w = make_world(undo_timeout_s=0.3, revert_residue="\n")
    ref = tmp_path / "baseline.fingerprint"
    doc, _ = run(w, tmp_path, idx=1, baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "completed"
    doc, _ = run(w, tmp_path, phase="writes", idx=1, baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "failed_undo"
    doc, _ = run(w, tmp_path, idx=2, baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "failed_state" and doc["records"] == []
    assert "page(s) ['J']" in doc["detail"] and "section 7" in doc["detail"] and "index went quiet" in doc["detail"]


def test_a_reference_without_text_hashes_still_stops_and_points_to_the_reset(make_world, tmp_path):
    """The reference file on the VM was written by pilot 2 (fingerprint only)."""
    w = make_world()
    ref = tmp_path / "baseline.fingerprint"
    doc, _ = run(w, tmp_path, idx=1, baseline_fp_file=ref, seed_id="seed-A")
    old = json.loads(ref.read_text())
    old.pop("text_hashes")
    ref.write_text(json.dumps(old))
    doc, _ = run(w, tmp_path, idx=2, baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "completed"                       # same state: the old reference still matches
    j = w.fake.docs[w.seed.doc_id("J")]
    j["markdown"] += "\n"
    w.fake._schedule_index(j["doc_id"])
    doc, _ = run(w, tmp_path, idx=3, baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "failed_state" and "section 7" in doc["detail"] and "not named" in doc["detail"]


def test_text_diff():
    assert text_diff("abc", "abc") == {**text_diff("abc", "abc"), "identical": True, "first_difference": None,
                                       "whitespace_only": False}
    d = text_diff("# T\n\nbody\n", "# T\n\nbody\n\n")
    assert (d["identical"], d["whitespace_only"], d["first_difference"]) == (False, True, 10)
    d = text_diff("# T\n\nbody\n", "# T\n\nbodx\n")
    assert (d["whitespace_only"], d["first_difference"]) == (False, 8) and d["length_before"] == d["length_after"]


def test_pending_index_query_reads_the_jobs_table():
    q = dbmod.SQL["pending_index"]
    assert "FROM jobs" in q and "index_doc" in q and "dead_at" in q and ":'W'" in q
    assert not any(w in q.upper() for w in ("UPDATE", "DELETE", "INSERT"))
