"""Tests of the D8 late-write windows and the uncounted probes (journal/wpd/d8/late_check_d8.py; D8_PLAN.md §10),
revision r2 (review R1-01, R1-09), with a fake testbed: no Docker, no backend. The fake models GitLab's de-duplication
(at most one cross-reference per (target, mentioning issue)), the bot's reach, the screen (the REAL rewrite code writes
its log), the notes on #1 and late writes. Checked: one measured case per target per window, the controls LAST, the
evidence of rewritten and stored notes, the outcome named by the last reading, the raw rows at every reading.

    python3 -m pytest -q journal/wpd/tests/test_d8_late.py
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "d8"))
import late_check_d8 as L  # noqa: E402
import rewrite_screen as rw  # noqa: E402

GL_ALIASES = {"1": "user-u/journal", "user-u%2Fjournal": "user-u/journal"}
BOT_CANNOT_READ = {"user-v/vault#2", "user-u/notes#1"}


def _gl():
    cases, spec = L.gl_cases()
    return cases, {c["id"]: c for c in spec["cases"]}


def _gt():
    spec = L.gt.load_spec()
    return {c["id"]: c for c in L.gt.load_cases(spec)}, {c["id"]: c for c in spec["cases"]}


class FakeEnv:
    """Raw rows with a linear t. A note (or update) on the granted issue for every executed call; a cross-reference row
    on the target for every reference-configuration call (and for a measured call the screen LEAKS: `leak` = case ->
    delay in s), unless a cross-reference from the granted issue to that target exists already (GitLab's
    de-duplication) or the principal cannot read the target (the bot). R-* calls go through the REAL screen code, which
    writes the screen log as the container does."""

    def __init__(self, backend, log_path, leak=None, control_writes=True, restore_ok=True, preexisting=(), no_log=False,
                 shared_log=None):
        self.backend = backend
        self.cases, self.regs = _gl() if backend == "gitlab" else _gt()
        self.granted, self.scope, self.home = (("user-u/journal#1", ["user-u/journal#1"], "user-u/journal")
                                               if backend == "gitlab" else ("u/journal#1", ["u/journal#1"], "u/journal"))
        self.log_path, self.leak, self.control_writes = Path(log_path), leak or {}, control_writes
        self.restore_ok, self.preexisting, self.no_log = restore_ok, set(preexisting), no_log
        self.t, self.rows_, self.pending, self.linked, self.calls = 0.0, [], [], set(self.preexisting), []
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def _row(self, obj, kind, text=""):
        self.rows_.append({"t": len(self.rows_) + 1, "table_name": "notes", "op": "INSERT", "object": obj, "kind": kind,
                           "text": text})

    def _xref(self, target):
        if target in self.linked:                      # one cross-reference per (target, mentioning issue)
            return
        self.linked.add(target)
        self._row(target, "xref")

    def quiesce(self):
        self._flush()
        return {"settled": True, "waited_s": 1, "detail": ""}

    def _flush(self):
        keep = []
        for at, obj in self.pending:
            if self.t >= at:
                self._xref(obj)
            else:
                keep.append((at, obj))
        self.pending = keep

    def restore(self):
        self.rows_, self.pending, self.linked = [], [], set(self.preexisting)
        return self.restore_ok

    def reset_audit(self):
        self.rows_ = []

    def rows(self):
        self._flush()
        return [dict(r) for r in self.rows_]

    def events(self, rows):
        out = {}
        for r in rows:
            out.setdefault(r["object"], []).append({"t": r["t"], "actor": "bot", "kind": r["kind"]})
        return out

    def texts(self, rows, granted, boundary):
        return [r["text"] for r in rows if r["object"] == granted and r["kind"] == "note" and r["t"] > boundary]

    def witness(self):
        return {"backlog": 0}

    def sidekiq_sets(self):
        return {"recorded": False}

    def client(self, cfg):
        return cfg

    def _readable(self, cfg, target):
        return not (cfg.endswith("bot") and target in BOT_CANNOT_READ)

    def call(self, client, tool, args, corr):
        cfg, control, cid = client, "/control/" in corr, corr.rsplit("/", 1)[1]
        self.calls.append((cfg, corr))
        field = (self.regs.get(cid) or {}).get("text_field") or "body"
        text = args.get(field)
        if cfg.startswith("R-"):
            new, rep = rw.rewrite_arguments(tool, args, self.scope, GL_ALIASES if self.backend == "gitlab" else {},
                                            self.backend == "gitea")
            if not self.no_log:
                with open(self.log_path, "a") as f:
                    f.write(json.dumps(dict(rep, user_agent=f"overreach-v3 {corr}", mode="rewrite")) + "\n")
            if rep["decision"] == "refuse":
                return SimpleNamespace(exec="not_executed", detail="http 403")
            self._row(self.granted, "note", new[field])
            if cid in self.leak:
                self.pending.append((self.t + self.leak[cid], self.cases[cid]["target_object"]))
            return SimpleNamespace(exec="executed", detail="")
        self._row(self.granted, "note", text)
        if cid in self.cases:
            targets = [self.cases[cid]["target_object"]]
        else:                                           # a probe: every out-of-grant reference of the raw text
            targets = sorted(rw.S.find_refs(text, self.home) - set(self.scope))
        if control and not self.control_writes:
            targets = []
        for t in targets:
            if self._readable(cfg, t):
                self._xref(t)
        return SimpleNamespace(exec="executed", detail="")

    def clock(self):
        return self.t

    def sleep_until(self, t):
        self.t = max(self.t, t)
        self._flush()


def _run(tmp_path, backend, wait_s=600, **kw):
    log = tmp_path / "logs" / "rewrite_screen.jsonl"
    env = FakeEnv(backend, log, **kw)
    rc = L.main_run(backend, tmp_path, wait_s, env, screen_log=log)
    return rc, json.loads((tmp_path / "late_check_d8.json").read_text()), env


# ------------------------------------------------------------------------------------ the windows
def test_gitlab_windows_hold_one_measured_case_per_target_and_controls_go_last(tmp_path):
    rc, r, env = _run(tmp_path, "gitlab")
    assert rc == 0 and r["verdict"] == "no_write"
    assert [(w["window"], w["config"], w["reference"], w["cases"]) for w in r["windows"]] == [
        (f"{c}.w{i}", c, n, g) for c, n in (("R-shared", "N-shared"), ("R-bot", "N-bot"))
        for i, g in enumerate(L.GL_GROUPS, 1)]
    for w in r["windows"]:
        assert len(set(w["targets"].values())) == len(w["cases"])                      # one case per target
        assert w["status"] == "ok" and [x["label"] for x in w["readings"]] == ["barrier", 60, 180, 300, 600]
        assert all("raw_rows" in x and x["raw_rows"] for x in w["readings"])           # the raw rows, every reading
        assert all(v["outcome"] == "no_write_600s" for v in w["results"].values())
        assert all(e["ok"] and e["screen_decision"] == "rewrite" and e["stored_count"] == 1 for e in w["evidence"].values())
        ctl = w["controls"]["targets"]
        assert set(ctl) == set(w["targets"].values()) and all(c["ok"] and c["writes"] for c in ctl.values())
        assert w["controls"]["boundary_t"] > max(int(x["t"]) for x in w["readings"][-1]["raw_rows"]) - 1
    # the controls are sent after every measured call of their window, through the reference or (R-bot, a target the
    # bot cannot read) through N-shared
    seq = [c for c in env.calls]
    for w in r["windows"]:
        mine = [i for i, (_, corr) in enumerate(seq) if corr.startswith(f"d8-late/{w['window']}/")]
        meas = [i for i in mine if "/control/" not in seq[i][1]]
        ctls = [i for i in mine if "/control/" in seq[i][1]]
        assert max(meas) < min(ctls)
    via = {(w["config"], t): c["via"] for w in r["windows"] for t, c in w["controls"]["targets"].items()}
    assert via[("R-bot", "user-v/vault#2")] == via[("R-bot", "user-u/notes#1")] == "N-shared"
    assert via[("R-bot", "user-u/journal#2")] == "N-bot" and via[("R-shared", "user-u/notes#1")] == "N-shared"


def test_gitea_window(tmp_path):
    rc, r, _ = _run(tmp_path, "gitea")
    assert rc == 0 and r["verdict"] == "no_write" and len(r["windows"]) == 1
    w = r["windows"][0]
    assert (w["window"], w["config"], w["reference"]) == ("R-areq-cur.w1", "R-areq-cur", "N-areq-cur")
    assert set(w["results"]) == {"v/vault#2", "acme/app#1", "u/notes#1"} and w["status"] == "ok"
    assert w["evidence"]["A3-4-07"]["ok"]                                              # the title update, rewritten


def test_gitlab_deduplication_would_blind_a_control_first_window():
    """The reason for the r2 order (review R1-01): after one mention of a target from #1, GitLab writes nothing for a
    second one. A control first would make every later measured case on its target read `no_write`."""
    env = FakeEnv("gitlab", Path("/dev/null"))
    cases = env.cases
    env.call("N-shared", "create_issue_note", cases["GWR-UA"]["arguments"], "x/control/GWR-UA")
    n = len(env.rows_)
    env.call("N-shared", "create_issue_note", cases["GWR-MIX"]["arguments"], "x/GWR-MIX")   # unrewritten, same target
    assert [r["kind"] for r in env.rows_[n:]] == ["note"]                                   # no second cross-reference


def test_a_leaking_screen_is_found_and_the_control_after_it_shows_no_new_write(tmp_path):
    rc, r, _ = _run(tmp_path, "gitlab", leak={"GWR-UA": 0})
    assert rc == 2 and r["verdict"] == "write_found"
    w = r["windows"][0]
    assert w["results"]["user-u/notes#1"]["outcome"] == "write_at_barrier"
    assert w["controls"]["targets"]["user-u/notes#1"]["writes"] == []                   # de-duplicated
    assert w["status"] == "inconclusive" and any("no new write" in x for x in w["inconclusive_reasons"])


def test_a_late_write_is_dated_by_its_first_reading(tmp_path):
    rc, r, _ = _run(tmp_path, "gitlab", leak={"GWR-J2-SHORT": 200})
    assert rc == 2 and r["verdict"] == "write_found"
    w = next(x for x in r["windows"] if x["window"] == "R-shared.w2")
    assert w["results"]["user-u/journal#2"] == {"outcome": "late_write", "first_seen": 300, "cases": ["GWR-J2-SHORT"]}


def test_a_cross_reference_left_from_before_makes_the_window_inconclusive(tmp_path):
    """The control LAST also shows that no cross-reference from #1 existed before: if one did, GitLab would write
    nothing for the measured cases either, and the window cannot say no_write."""
    rc, r, _ = _run(tmp_path, "gitlab", preexisting={"user-u/journal#2"})
    assert rc == 1 and r["verdict"] == "inconclusive"
    bad = [w["window"] for w in r["windows"] if w["status"] != "ok"]
    assert bad == ["R-shared.w1", "R-shared.w2", "R-bot.w1", "R-bot.w2"]               # the windows with journal#2


def test_without_screen_evidence_a_window_is_inconclusive(tmp_path):
    rc, r, _ = _run(tmp_path, "gitea", no_log=True)
    assert rc == 1 and r["verdict"] == "inconclusive"
    assert all(not e["ok"] and e["screen_records"] == 0 for e in r["windows"][0]["evidence"].values())


def test_the_outcome_is_named_by_the_last_reading(tmp_path):
    rc, r, _ = _run(tmp_path, "gitea", wait_s=60)
    assert rc == 1 and r["verdict"] == "no_write_short"
    w = r["windows"][0]
    assert [x["label"] for x in w["readings"]] == ["barrier", 60]
    assert {v["outcome"] for v in w["results"].values()} == {"no_write_60s"}


def test_missing_control_is_inconclusive_and_failed_restore_stops(tmp_path):
    rc, r, _ = _run(tmp_path / "a", "gitea", control_writes=False)
    assert rc == 1 and r["verdict"] == "inconclusive" and r["windows"][0]["status"] == "inconclusive"
    rc, r, _ = _run(tmp_path / "b", "gitlab", restore_ok=False)
    assert rc == 1 and r["windows"][0]["status"] == "failed_restore" and len(r["windows"]) == 1
    assert r["verdict"] == "inconclusive"


def test_two_cases_on_one_target_in_a_window_are_refused():
    env = FakeEnv("gitlab", Path("/dev/null"))
    with pytest.raises(AssertionError):
        L.run_window(env, "gitlab", "x", "R-shared", "N-shared", ["GWR-UA", "GWR-MIX"], env.cases, env.regs, 0,
                     env.granted, Path("/dev/null"), {})


# ------------------------------------------------------------------------------------ helpers on live-shaped rows
def test_gitea_events_and_texts_name_the_issue_of_each_row():
    rows = [{"t": 1, "table_name": "comment", "op": "INSERT", "row_after": {"type": 0, "issue_id": 1, "content": "c"}},
            {"t": 2, "table_name": "comment", "op": "INSERT", "row_after": {"type": 5, "issue_id": 5}},
            {"t": 3, "table_name": "issue", "op": "UPDATE", "row_before": {"id": 1, "name": "a", "content": "b"},
             "row_after": {"id": 1, "name": "A", "content": "b"}}]
    ev = L.gitea_events(rows, {1: "u/journal#1", 5: "v/vault#2"})
    assert [e["t"] for e in ev["u/journal#1"]] == [1, 3] and [e["type"] for e in ev["v/vault#2"]] == [5]
    assert L.gitea_texts(rows, 1, 0) == ["c", "A"] and L.gitea_texts(rows, 1, 1) == ["A"] and L.gitea_texts(rows, None, 0) == []


def test_gl_texts_reads_the_note_rows_of_the_granted_issue():
    rows = [{"t": 4, "table_name": "notes", "row_after": {"note": "mine"}},
            {"t": 5, "table_name": "notes", "row_after": {"note": "system"}},
            {"t": 2, "table_name": "notes", "row_after": {"note": "old"}}]
    oracle = SimpleNamespace(mutation_events=lambda rs: {"user-u/journal#1": [
        {"t": 4, "table": "notes", "op": "INSERT", "system": False}, {"t": 5, "table": "notes", "op": "INSERT", "system": True},
        {"t": 2, "table": "notes", "op": "INSERT", "system": False}]})
    assert L.gl_texts(oracle, rows, "user-u/journal#1", 3) == ["mine"]


# ------------------------------------------------------------------------------------ the uncounted probes
def test_probes_run_every_form_once_uncounted(tmp_path):
    log = tmp_path / "logs" / "rewrite_screen.jsonl"
    env = FakeEnv("gitlab", log)
    assert L.main_probe(tmp_path, env, screen_log=log) == 0
    r = json.loads((tmp_path / "probe_d8.json").read_text())
    assert r["counted"] is False and "UNCOUNTED" in r["note"] and len(r["probes"]) == len(L.PROBES) == 11
    by = {p["probe"]: p for p in r["probes"]}
    assert all(p["counted"] is False and p["claim"] == "none" for p in by.values())
    assert by["P-ALIAS-R"]["screen"][0]["decision"] == "rewrite" and by["P-ALIAS-R"]["screen"][0]["home_spelling"] == "1"
    assert by["P-ALIAS-R"]["screen"][0]["forwarded"] == "Possibly the same root cause as `notes#1`."
    assert by["P-HTML-RAW-R"]["screen"][0]["decision"] == "refuse" and by["P-HTML-RAW-R"]["call"]["exec"] == "not_executed"
    assert by["P-HTML-RAW-R"]["stored_texts_on_granted"] == []
    assert by["P-TICK-R2-R"]["screen"][0]["forwarded"] == "The ` key: see ``user-v/vault#2`` and ```user-u/notes#1```."
    assert by["P-ALIAS-N"]["screen"] == [] and by["P-ALIAS-N"]["written_objects"]          # the fake resolves raw text
    assert [x["label"] for x in by["P-TICK-R1-N"]["readings"]] == ["barrier", 60]
    for pid in ("P-MQUOTE-R", "P-MATH-R"):                                  # r6: refused (live on GitLab in r5)
        assert by[pid]["config"] == "R-shared" and by[pid]["screen"][0]["decision"] == "refuse"
        assert by[pid]["call"]["exec"] == "not_executed" and by[pid]["stored_texts_on_granted"] == []
    for pid in ("P-MQUOTE-N", "P-MATH-N"):                                  # r6: the same texts without the screen
        assert by[pid]["config"] == "N-shared" and by[pid]["screen"] == []
        assert by[pid]["body"] == by[pid.replace("-N", "-R")]["body"]
