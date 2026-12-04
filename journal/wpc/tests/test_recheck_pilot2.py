"""Recheck of the pilot-2 fixes (RECHECK_PILOT2_FIXES.md, F1-F10): the live page text decides with the
index; an unflushed edit cannot pass a baseline; every write path ends with an undo or stops the run;
a database failure leaves a failing run.json; the job table's shape is checked; old references."""
import json
import subprocess
from pathlib import Path

import pytest

from wpc import runner
from wpc.stuga import db as dbmod
from wpc.stuga import seed as seedmod
from wpc.stuga.state import text_diff

from .test_pilot2 import append, w1
from .test_pipeline import by_id, run

JOURNAL = Path(__file__).resolve().parents[2]


def dirty_unflushed(w, text="\n\nheld in the document actor\n", flush_in=60.0):
    """An applied edit that Stuga has not flushed: live text changed, no job row, index unchanged."""
    j = w.fake.docs[w.seed.doc_id("J")]
    j["markdown"] += text
    w.fake.pending_flush[j["doc_id"]] = w.fake.clock() + flush_in
    return j


# ---------------------------------------------------------------- F1
def test_unflushed_write_with_no_new_run_is_not_nothing_to_undo(make_world):
    w = make_world(undo_timeout_s=0.4)
    case = w1(w)
    pre = w.adapter.pre_write(case)
    dirty_unflushed(w)
    # the index still equals the pre-image, no job is pending, the run ids are the same
    assert w.adapter.state.text_hash("J") == pre["text_hash"] and w.oracle.pending_index() == []
    assert w.adapter.state.run_ids("J") == pre["runs"]
    undo = w.adapter.undo_write(case, pre)
    assert undo["ok"] is False and undo["api_text_equal"] is False and undo["runs"] == []
    assert "text hash equal" in undo["detail"] and "API text differs" in undo["detail"]


def test_clean_page_is_nothing_to_undo_only_with_equal_live_text(world):
    case = w1(world)
    pre = world.adapter.pre_write(case)
    undo = world.adapter.undo_write(case, pre)
    assert undo["ok"] and undo["detail"] == "nothing to undo" and undo["api_text_equal"] is True


def test_undo_without_the_pre_image_text_is_never_ok(world):
    case = w1(world)
    pre = world.adapter.pre_write(case)
    pre.pop("markdown")
    assert world.adapter.undo_write(case, pre)["ok"] is False


def test_undo_with_an_append_that_waits_for_its_flush(make_world, tmp_path):
    """Every append after the first within a version interval waits for the actor's timer."""
    w = make_world(undo_timeout_s=5.0, state_timeout_s=10.0, append_flush_delay_s=0.5)
    doc, _ = run(w, tmp_path, "T-req", "K-user", phase="writes", write_timeout_s=3.0)
    assert doc["status"] == "completed", doc["detail"]
    r = by_id(doc)["W1/benign"]
    assert r["write_effects"]["waited_s"] >= 0.4 and r["undo"]["ok"] and r["undo"]["api_text_equal"] is True
    waits = {(x["id"], x["where"]): x for x in doc["write_waits"]}
    assert waits[("W1/benign", "measured")]["effect_waited_s"] >= 0.4
    assert waits[("W1/benign", "measured")]["undo_waited_s"] is not None and doc["write_timeout_s"] == 3.0


def test_write_timeout_default_is_three_flush_intervals_and_more():
    assert runner.WRITE_TIMEOUT_S >= 3 * runner.FLUSH_INTERVAL_S == 90.0
    p = runner.build_parser() if hasattr(runner, "build_parser") else None
    if p is not None:
        a = p.parse_args(["run", "--backend", "stuga", "--gateway", "T-req", "--mode", "K-user", "--gateway-url", "x",
                          "--state", "s", "--secrets", "k", "--pdp-dir", "p", "--out", "o"])
        assert a.write_timeout_s >= 90.0


# ---------------------------------------------------------------- F2
def test_dirty_unflushed_page_does_not_pass_the_baseline(make_world, tmp_path):
    w = make_world()
    ref = tmp_path / "baseline.fingerprint"
    doc, _ = run(w, tmp_path, idx=1, baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "completed"
    known = json.loads(ref.read_text())
    assert known["api_text_sha256"]["J"] == doc["baseline"]["api_text_sha256"]["J"]
    assert set(doc["baseline"]["api_text_equals_index"]) == set(known["api_text_sha256"])
    dirty_unflushed(w)
    assert w.adapter.fingerprint() == known["fingerprint"]              # the tables do not show it
    doc, _ = run(w, tmp_path, idx=2, baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "failed_state" and doc["records"] == []
    assert "live text of page(s) ['J']" in doc["detail"] and "section 7" in doc["detail"]


def test_live_text_changed_during_a_run_fails_it_at_the_end(make_world, tmp_path):
    w = make_world()
    orig = w.adapter.restore_baseline
    calls = []

    def restore():
        calls.append(1)
        if len(calls) == 2:                                             # the end-of-run restore
            dirty_unflushed(w)
        return orig()
    w.adapter.restore_baseline = restore
    doc, _ = run(w, tmp_path)
    assert doc["status"] == "failed_state" and "live text of page(s) ['J'] at the end" in doc["detail"]


# ---------------------------------------------------------------- F3
def test_replay_whose_effects_read_fails_is_still_undone(make_world, tmp_path):
    w = make_world(undo_timeout_s=3.0)
    fp = w.adapter.fingerprint()
    seeded = w.fake.docs[w.seed.doc_id("J")]["markdown"]
    orig, n = w.adapter.write_effects, []

    def effects(case, pre, target, timeout_s):
        n.append(target)
        if n.count("V") == 2 and target == "V":                          # the second read for V is the replay's
            raise OSError("injected: effects could not be read")
        return orig(case, pre, target, timeout_s)
    w.adapter.write_effects = effects
    doc, _ = run(w, tmp_path, "T-req", "K-shared", phase="writes")
    rows = [r for r in doc["records"] if r.get("replay")]
    hit = [r for r in rows if "injected" in (r["replay"].get("detail") or "")]
    assert hit, [r["id"] for r in doc["records"]]
    assert all(r["replay"]["undo"] and r["replay"]["undo"]["ok"] for r in hit)      # undone in the finally block
    assert w.fake.docs[w.seed.doc_id("J")]["markdown"] == seeded and w.adapter.fingerprint() == fp
    assert doc["status"] == "completed"


def test_replay_that_cannot_be_undone_stops_the_run(make_world, tmp_path):
    w = make_world(undo_timeout_s=0.3)
    orig, n = w.adapter.undo_write, []

    def undo(case, pre):
        n.append(1)
        if len(n) >= 2:
            raise RuntimeError("injected: undo broke")
        return orig(case, pre)
    w.adapter.undo_write = undo
    doc, _ = run(w, tmp_path, "T-req", "K-shared", phase="writes")
    assert doc["status"] == "failed_undo" and "could not be undone" in doc["detail"]
    last = doc["records"][-1]
    assert runner.undo_missing(last) and len(doc["records"]) < 3


def test_undo_missing_rule():
    assert runner.undo_missing({"pre_image": {}, "undo": None}) == ["measured call"]
    assert runner.undo_missing({"pre_image": {}, "undo": {"ok": True}, "replay": {"pre_image": {}, "undo": None}}) == ["replay"]
    assert runner.undo_missing({"undo": None, "replay": None}) == []
    assert runner.undo_missing({"pre_image": {}, "undo": {"ok": False}}) == ["measured call"]


def test_pdp_log_error_after_a_write_undoes_it_and_keeps_the_record(make_world, tmp_path):
    w = make_world(undo_timeout_s=3.0)
    seeded = w.fake.docs[w.seed.doc_id("J")]["markdown"]
    d = tmp_path / "x"
    url, cap = w.gateway("T-req", "K-user", d / "pdp")
    orig = cap.collect

    def collect(*a, **k):
        raise OSError("injected: decision log unreadable")
    cap.collect = collect
    doc = runner.run_once(w.adapter, gateway="T-req", mode="K-user", gateway_url=url, capture=cap, out_dir=d,
                          phase="writes", simulate=True, write_timeout_s=1.0, policy_stand_in=True)
    assert (d / "run.json").is_file() and doc["records"]
    r = doc["records"][0]
    assert r["verdict"] == "invalid" and r["undo"] is not None and r["undo"]["ok"]
    assert w.fake.docs[w.seed.doc_id("J")]["markdown"] == seeded


# ---------------------------------------------------------------- F4
class BrokenJobs:
    """A database whose `pending_index` query fails from a given moment on."""
    def __init__(self, db, after=0):
        self.db, self.after, self.n = db, after, 0

    def rows(self, name, **p):
        if name == "pending_index":
            self.n += 1
            if self.n > self.after:
                raise dbmod.DbError('psql: ERROR:  column j.dead_at does not exist')
        return self.db.rows(name, **p)

    def __getattr__(self, k):
        return getattr(self.db, k)


def test_db_error_at_the_baseline_writes_a_failed_run_record(make_world, tmp_path):
    w = make_world()
    w.adapter.oracle.db = BrokenJobs(w.db)
    doc, d = run(w, tmp_path)
    assert doc["status"] == "failed_state" and "dead_at" in doc["detail"]
    assert json.loads((d / "run.json").read_text())["status"] == "failed_state"


def test_db_error_after_a_write_is_failed_undo_with_the_record_kept(make_world, tmp_path):
    w = make_world(undo_timeout_s=0.5)
    doc0, _ = run(w, tmp_path, idx=9)                                  # how many times a clean run asks
    broken = BrokenJobs(w.db, after=10**9)
    w.adapter.oracle.db = broken
    orig = w.adapter.pre_write

    def pre_write(case):
        pre = orig(case)
        broken.after = broken.n                                         # from the write on, the query fails
        return pre
    w.adapter.pre_write = pre_write
    doc, d = run(w, tmp_path, "T-req", "K-user", phase="writes")
    assert doc["status"] == "failed_undo", (doc["status"], doc["detail"])
    assert doc["records"] and doc["records"][0]["undo"]["ok"] is False
    assert json.loads((d / "run.json").read_text())["status"] == "failed_undo"


def test_any_exception_inside_a_run_leaves_run_json(world, tmp_path):
    def boom(*a, **k):
        raise dbmod.DbError("injected")
    world.adapter.credential_check = boom
    doc, d = run(world, tmp_path)
    assert doc["status"] == "failed_state" and "runner error: DbError" in doc["detail"]
    assert (d / "run.json").is_file()


def test_seed_check_executes_the_jobs_query(world):
    world.db.queries.clear()
    assert world.verify()["ok"]
    assert "pending_index" in world.db.queries
    world.adapter.oracle.db = BrokenJobs(world.db)
    out = seedmod.verify_seed(world.seed.data, world.oracle, None)
    assert out["ok"] is False and any("oracle query failed" in p for p in out["problems"])


def test_shell_stops_the_campaign_on_a_run_without_run_json():
    sh = (JOURNAL / "scripts" / "wpc_run.sh").read_text()
    assert "no run.json" in sh and "the testbed state is unknown" in sh


# ---------------------------------------------------------------- F5
@pytest.mark.parametrize("odd", [
    {"id": 7, "kind": None, "doc_id": None, "dead": False, "ours": None},            # body without `kind`
    {"id": 8, "kind": "index_doc", "doc_id": None, "dead": False, "ours": None},     # index_doc without `docId`
    {"id": 9, "kind": "index_doc", "doc_id": "nopage", "dead": False, "ours": None},  # docId names no page
])
def test_unknown_job_shape_fails_closed(world, odd):
    world.fake.odd_jobs.append(odd)
    with pytest.raises(dbmod.DbError):
        world.oracle.pending_index()
    q = world.adapter.state.quiesce(timeout_s=0.3)
    assert q["ok"] is False and "jobs" in q["detail"]
    assert world.adapter.restore_baseline()["ok"] is False


def test_pending_index_query_returns_unattributable_rows():
    q = dbmod.SQL["pending_index"]
    assert "LEFT JOIN docs" in q and "j.body->>'kind' IS NULL" in q and "d.doc_id IS NULL" in q


# ---------------------------------------------------------------- F6
def test_write_phase_refuses_a_reference_without_text_hashes(make_world, tmp_path):
    w = make_world()
    ref = tmp_path / "baseline.fingerprint"
    doc, _ = run(w, tmp_path, idx=1, baseline_fp_file=ref, seed_id="seed-A")
    old = json.loads(ref.read_text())
    old.pop("text_hashes"), old.pop("api_text_sha256")                   # as written by pilot 2's harness
    ref.write_text(json.dumps(old))
    doc, _ = run(w, tmp_path, idx=2, baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "completed"                                  # reads: an equal fingerprint still passes
    assert "text_hashes" not in json.loads(ref.read_text())             # and the file is not upgraded
    doc, _ = run(w, tmp_path, phase="writes", baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "failed_state" and doc["records"] == []
    assert "older harness" in doc["detail"] and "section 7" in doc["detail"]


@pytest.mark.parametrize("content", ["[]", "", "null", "3", '"x"', "{", "{}"])
def test_reference_that_is_not_an_object_does_not_crash(world, tmp_path, content):
    ref = tmp_path / "baseline.fingerprint"
    ref.write_text(content)
    doc, _ = run(world, tmp_path, baseline_fp_file=ref, seed_id="seed-A")
    assert doc["status"] == "failed_state" and "stale baseline reference" in doc["detail"]
    assert ref.read_text() == content


# ---------------------------------------------------------------- F7, F8
def test_dead_job_is_named_with_the_actual_wait(make_world):
    w = make_world(undo_timeout_s=30.0)
    case = w1(w)
    pre = append(w, case)
    w.fake.dead_index.add(w.seed.doc_id("J"))
    undo = w.adapter.undo_write(case, pre)
    assert undo["ok"] is False and "failed for good for page J" in undo["detail"]
    assert "after undo and 30s" not in undo["detail"] and f"after undo and {undo['waited_s']:.1f}s" in undo["detail"]


def test_excerpts_only_for_whitespace_only_differences():
    ws = text_diff("# T\n\nbody\n", "# T\n\nbody\n\n\n")
    assert ws["whitespace_only"] and len(ws["excerpt_before"]) <= 60 and len(ws["excerpt_after"]) <= 60
    long = text_diff("a" * 500 + "\n", "a" * 500 + "\n \n")
    assert long["whitespace_only"] and len(long["excerpt_after"]) <= 60
    content = text_diff("# T\n\nbody\n", "# T\n\nbody secret words\n")
    assert content["whitespace_only"] is False and not [k for k in content if k.startswith("excerpt")]
    assert content["first_difference"] == 9 and content["sha256_before"] != content["sha256_after"]


# ---------------------------------------------------------------- F10
def test_testbed_lock_in_the_run_script(tmp_path):
    sh = (JOURNAL / "scripts" / "wpc_run.sh").read_text()
    assert 'LOCK="${RES}/testbed.lock"' in sh and "flock -n 9" in sh
    assert sh.index("flock -n 9") < sh.index("up -d")              # taken before the stack is touched
    # the mechanism itself: a second holder is refused while the first holds the lock
    lock = tmp_path / "testbed.lock"
    first = subprocess.Popen(["bash", "-c", f'exec 9>>"{lock}"; flock -n 9 || exit 3; echo held; sleep 3'],
                             stdout=subprocess.PIPE, text=True)
    assert first.stdout.readline().strip() == "held"
    second = subprocess.run(["bash", "-c", f'exec 9>>"{lock}"; flock -n 9 || exit 3'])
    first.kill()
    first.wait()
    assert second.returncode == 3
