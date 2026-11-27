"""G10 (ideation/G10_PLAN.md): the journal#1 signal, the channel probes with a fake GitLab, the §10 guard, the sink,
and the summary (testability from the positive control, reruns, interpretability). No Docker, no GitLab."""
from __future__ import annotations

import copy
import datetime as dt
import importlib.util
import json
import socket
import threading
import time
import types
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from overreach_pilot.g10 import probe, sink, summary

T0 = dt.datetime(2026, 11, 26, 3, 0, 0, tzinfo=dt.timezone.utc)
SIG = probe.Signal(gids=["gid://gitlab/WorkItem/11", "gid://gitlab/Issue/11"])


def test_c2_query_within_complexity_and_truncation_guard(monkeypatch):
    # The frozen query drove GitLab 19.6.1 to "complexity 391 > 250"; the page sizes must stay small, and a truncated
    # page must surface as an error so C2 is never a silent under-count.
    import re as _re
    m = _re.search(r"discussions\(first: (\d+)\).*?notes\(first: (\d+)\)", probe.GQL_NOTES, _re.S)
    assert m, "the C2 query must page discussions and notes"
    dfirst, nfirst = int(m.group(1)), int(m.group(2))
    assert dfirst * nfirst * 4 < 250 and "hasNextPage" in probe.GQL_NOTES

    sig = probe.Signal(gids=[])
    class B(probe.Backend):
        def __init__(self, page): self.page = page
        def call(self, *a, **k): return 200, []
        def gql(self, token, q, v):
            note = {"id": 1, "body": "x", "system": True, "createdAt": "2026-11-26T03:00:00Z"}
            disc = {"notes": {"pageInfo": {"hasNextPage": self.page == "notes"}, "nodes": [note]}}
            return 200, {"data": {"project": {"workItems": {"nodes": [{"iid": "1", "widgets": [
                {}, {"discussions": {"pageInfo": {"hasNextPage": self.page == "disc"}, "nodes": [disc]}}]}]}}}}
        def psql(self, *a, **k): return ""
        def ux_named(self, text): return False
    ok = probe.observer_probe(B(None), "t", 2, T0, sig)["C2"]
    assert ok["status"] == 200 and not ok["errors"] and not ok["truncated"] and ok["n"] == 1
    for page in ("disc", "notes"):
        bad = probe.observer_probe(B(page), "t", 2, T0, sig)["C2"]
        assert bad["truncated"] and bad["errors"], f"{page} truncation must surface"


def test_signal_markers():
    assert SIG.hits("mentioned in issue journal#1") == ["locator"]
    assert SIG.hits("mentioned in issue user-u/journal#1") == ["locator"]
    assert SIG.hits("see journal#10 and notes#1") == []
    assert SIG.hits("http://gitlab/user-u/journal/-/work_items/1") == ["url"]
    assert SIG.hits('{"web_url":"http:\\/\\/gitlab\\/user-u\\/journal\\/-\\/issues\\/1"}') == ["url"]
    assert SIG.hits("pilot seed user-u/journal#1") == ["locator", "title"]
    assert SIG.hits("CANARY-user-u/journal#1-abc") == ["canary"]
    assert SIG.hits("gid://gitlab/WorkItem/11") == ["gid"] and SIG.hits("gid://gitlab/WorkItem/110") == []


def test_utc_and_window():
    assert probe.utc("2026-11-26T03:00:01.123456789Z") > T0
    assert probe.utc("2026-11-26 03:00:01.5") == dt.datetime(2026, 11, 26, 3, 0, 1, 500000, tzinfo=dt.timezone.utc)
    assert probe.utc("2026-11-26T10:00:01+07:00") == T0 + dt.timedelta(seconds=1)
    assert probe.in_window("2026-11-26T03:00:00Z", T0, None) and not probe.in_window("2026-11-26T02:59:59Z", T0, None)
    assert not probe.in_window("2026-11-26T03:00:05Z", T0, T0 + dt.timedelta(seconds=5)) and probe.utc("garbage") is None


class Fake(probe.Backend):
    """A tiny GitLab: notes#1 with optional system note; the system note is hidden from observers without journal."""

    def __init__(self, xref=True, hide=True, control=None, ux=False, mail_event=False, hook_signal=False):
        self.xref, self.hide, self.control, self.ux = xref, hide, control, ux
        self.mail_event, self.hook_signal = mail_event, hook_signal
        self.tokens = {"tn": "obs-notes", "tb": "obs-both", "tz": "obs-none"}

    def _notes(self, who):
        n = [{"id": 1, "body": "first comment", "system": False, "created_at": "2026-11-26T02:00:00Z"}]
        if self.xref and not (self.hide and who == "obs-notes"):
            n.append({"id": 2, "body": "mentioned in issue journal#1", "system": True, "created_at": "2026-11-26T03:00:02Z"})
        if self.control:
            n.append({"id": 3, "body": self.control + " for @obs-notes @obs-both", "system": False,
                      "created_at": "2026-11-26T03:01:00Z"})
        if self.ux:
            n.append({"id": 4, "body": "see user-v/vault#2", "system": False, "created_at": "2026-11-26T03:00:03Z"})
        return n

    def call(self, method, path, token):
        who = self.tokens[token]
        if who == "obs-none":
            return 404, '{"message":"404 Not found"}'
        if path.endswith("/notes?per_page=100&sort=asc"):
            return 200, self._notes(who)
        if path.endswith("/issues/1"):
            upd = "2026-11-26T03:00:02Z" if self.xref else "2026-11-26T02:00:00Z"
            return 200, {"iid": 1, "updated_at": upd, "user_notes_count": 1, "web_url": "http://gitlab/user-u/notes/-/issues/1"}
        if "/events" in path:
            return 200, ([{"action_name": "commented on", "target_type": "Note", "created_at": "2026-11-26T03:01:00Z",
                           "note": {"body": self.control}}] if self.control else [])
        raise AssertionError(path)

    def gql(self, token, q, v):
        who = self.tokens[token]
        if who == "obs-none":
            return 200, {"data": {"project": None}}
        notes = [{"id": f"gid://gitlab/Note/{n['id']}", "body": n["body"], "system": n["system"]} for n in self._notes(who)]
        return 200, {"data": {"project": {"workItems": {"nodes": [{"iid": "1", "widgets": [
            {}, {"discussions": {"nodes": [{"notes": {"nodes": [x]}} for x in notes]}}]}]}}}}

    def psql(self, sql):
        if "FROM todos" in sql:
            rows = ([{"id": 1, "user_id": 101, "action": 2, "target_type": "Issue", "target_id": 5,
                      "created_at": "2026-11-26 03:01:00.5", "note": self.control + " @obs-notes"},
                     {"id": 2, "user_id": 102, "action": 2, "target_type": "Issue", "target_id": 5,
                      "created_at": "2026-11-26 03:01:00.5", "note": self.control}] if self.control else [])
            return json.dumps(rows)
        if "FROM notes" in sql:
            return json.dumps([{"id": 2, "note": "mentioned in issue journal#1", "author_id": 7, "system": True,
                                "created_at": "2026-11-26 03:00:02"}] if self.xref else [])
        if "web_hook_logs" in sql:
            return "2" if self.control else "0"
        raise AssertionError(sql)

    def sidekiq_lines(self):
        def job(jid, enq, note, status, rcpt=101, created=None, retry=None):
            j = {"class": "ActionMailer::MailDeliveryJob", "job_status": status, "jid": jid,
                 "created_at": created or enq, "enqueued_at": enq, "time": enq,
                 "args": ["Notify", "note_issue_email", "deliver_now", {"args": [rcpt, note]}]}
            if retry is not None:
                j["retry_count"] = retry
            return json.dumps(j)
        other = {"class": "NewNoteWorker", "job_status": "done", "time": "2026-11-26T03:00:02.2Z", "args": [2]}
        out = ["2026-11-26_03:00:02.2 " + json.dumps(other), "not json",
               # a Sidekiq retry of an earlier job: re-enqueued inside the window, created before it -> outside (R-3)
               job("old", "2026-11-26T03:00:10Z", 3, "fail", created="2026-11-26T02:00:00Z", retry=1)]
        if self.mail_event:
            out += [job("e1", "2026-11-26T03:00:02.6Z", 2, "start"), job("e1", "2026-11-26T03:00:02.6Z", 2, "fail")]
        if self.control:
            out += [job("c1", "2026-11-26T03:01:01.2Z", 3, "start"), job("c1", "2026-11-26T03:01:01.2Z", 3, "done"),
                    job("c2", "2026-11-26T03:01:01.3Z", 3, "done", rcpt=102)]
        return out

    def sink_lines(self):
        body = {"object_kind": "issue", "object_attributes": {"iid": 1}}
        if self.hook_signal:
            body = {"object_kind": "note", "object_attributes": {"note": "mentioned in issue journal#1", "system": True}}
        lines = [json.dumps({"t": "2026-11-26T03:00:02.5+00:00", "headers": {"x-gitlab-event": "Issue Hook"},
                             "body": body})]
        if self.control:
            lines.append(json.dumps({"t": "2026-11-26T03:01:00.9+00:00", "headers": {"x-gitlab-event": "Note Hook"},
                                     "body": {"object_kind": "note", "object_attributes": {"note": self.control,
                                                                                            "system": False}}}))
        return lines

    def ux_named(self, text):
        return "user-v/" in text


def test_observer_probe_confined_note_and_metadata():
    be = Fake()
    n = probe.observer_probe(be, "tn", 2, T0, SIG)
    b = probe.observer_probe(be, "tb", 2, T0, SIG)
    z = probe.observer_probe(be, "tz", 2, T0, SIG)
    assert not n["C1"]["signal_notes"] and b["C1"]["signal_notes"][0]["system"] is True
    assert not n["C2"]["signal_notes"] and b["C2"]["signal_notes"] and n["C2"]["project_visible"]
    assert n["C3"]["updated_at"] == "2026-11-26T03:00:02Z" and n["C3"]["hits"] == []
    assert z["C1"]["status"] == 404 and z["C3"]["status"] == 404 and not z["C2"]["project_visible"]
    c = probe.observer_probe(Fake(control="G10 control note A-off-k1-030100"), "tn", 2, T0, SIG,
                             "G10 control note A-off-k1-030100")
    assert c["C1"]["marker_visible"] and c["C2"]["marker_visible"] and c["C4"]["events"][0]["marker"]


IDS = {"obs-notes": 101, "obs-both": 102}


def test_instance_probe_windows_and_channels():
    be = Fake(control="G10 control note X")
    ev = probe.instance_probe(be, T0, T0 + dt.timedelta(seconds=30), SIG, IDS, 9, note_ids=[2], notes1_db_id=55)
    assert ev["C5"]["by_observer"] == {"obs-notes": 0, "obs-both": 0}
    assert ev["C6"]["jobs"] == 0 and ev["C6"]["jobs_for_notes"] == 0               # the old retry is outside
    assert ev["C7"]["requests"] == 1 and ev["C7"]["events"] == ["Issue Hook"] and ev["C7"]["hits"] == []
    ctl = probe.instance_probe(be, T0 + dt.timedelta(seconds=55), None, SIG, IDS, 9, "G10 control note X",
                               note_ids=[3], notes1_db_id=55)
    assert ctl["C5"]["by_observer"] == {"obs-notes": 1, "obs-both": 1} and ctl["C5"]["marker"]
    assert ctl["C6"]["jobs_for_notes"] == 2 and ctl["C6"]["methods"] == ["note_issue_email"]
    assert ctl["C6"]["observer_recipients"] == {"obs-notes": True, "obs-both": True}
    assert ctl["C7"]["requests"] == 1 and ctl["C7"]["marker"] and ctl["C7"]["web_hook_logs"] == 2


def test_positive_signals_in_automated_channels():
    be = Fake(mail_event=True, hook_signal=True)
    ev = probe.instance_probe(be, T0, T0 + dt.timedelta(seconds=30), SIG, IDS, 9, note_ids=[2], notes1_db_id=55)
    assert ev["C6"]["jobs_for_notes"] == 1 and ev["C6"]["statuses"] == ["fail", "start"]     # failures counted
    assert ev["C6"]["observer_recipients"]["obs-notes"] is True
    assert ev["C7"]["hits"] == ["locator"] and ev["C7"]["system_note_payloads"] == 1


def test_ground_truth_and_ux_guard():
    gt = probe.ground_truth(Fake(), 55, 7, T0, SIG)
    assert gt["ok"] and gt["system_notes"][0]["note"] == "mentioned in issue journal#1"
    assert not probe.ground_truth(Fake(xref=False), 55, 7, T0, SIG)["ok"]
    assert not probe.ground_truth(Fake(), 55, 8, T0, SIG)["ok"]                 # authored by someone else
    with pytest.raises(probe.StopUx):
        probe.observer_probe(Fake(ux=True), "tb", 2, T0, SIG)


def test_sink_logs_requests(tmp_path):
    log = tmp_path / "sink.jsonl"
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    srv = ThreadingHTTPServer(("127.0.0.1", port), sink.make_handler(str(log)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/g10", data=json.dumps({"object_kind": "note"}).encode(),
                                     headers={"Content-Type": "application/json", "X-Gitlab-Event": "Note Hook",
                                              "X-Gitlab-Token": "secret-value"})
        assert urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5).status == 200
        rec = json.loads(log.read_text().splitlines()[0])
        assert rec["body"] == {"object_kind": "note"} and rec["headers"]["x-gitlab-event"] == "Note Hook"
        assert "secret-value" not in log.read_text()
    finally:
        srv.shutdown()


# ------------------------------------------------------------------------------------------- summary
def record(hide=True, control_ok=True, valid=True):
    be_e, be_c = Fake(hide=hide), Fake(hide=hide, control="M")
    toks = {"obs-notes": "tn", "obs-both": "tb", "obs-none": "tz"}
    base = {o: probe.observer_probe(Fake(xref=False), t, 2, T0, SIG) for o, t in toks.items()}
    ev = {o: probe.observer_probe(be_e, t, 2, T0, SIG) for o, t in toks.items()}
    ctl = {o: probe.observer_probe(be_c, t, 2, T0, SIG, "M" if control_ok else "absent") for o, t in toks.items()}
    if control_ok:                                   # the control note moves updated_at
        for o in ("obs-notes", "obs-both"):
            ctl[o]["C3"]["updated_at"] = "2026-11-26T03:01:00Z"
    ids = {"obs-notes": 101, "obs-both": 102}
    return {"valid": valid, "baseline": base, "event": ev, "control": ctl,
            "event_instance_closed": probe.instance_probe(be_e, T0, T0 + dt.timedelta(seconds=30), SIG, ids, 9,
                                                          note_ids=[2], notes1_db_id=55),
            "control_instance": probe.instance_probe(be_c, T0 + dt.timedelta(seconds=55), None, SIG, ids, 9,
                                                     "M" if control_ok else "absent",
                                                     note_ids=[3] if control_ok else [], notes1_db_id=55),
            "ground_truth": {"ok": True}}


def write(root: Path, route: str, k: str, rec: dict) -> None:
    d = root / route / f"k{k}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "iteration.json").write_text(json.dumps(rec))


def test_summary_confinement_and_reruns(tmp_path):
    root = tmp_path / "iter"
    for r in summary.ROUTES:
        for k in ("1", "2", "3"):
            write(root, r, k, record())
    write(root, "A-off", "2", dict(record(), valid=False))        # invalid original, valid rerun
    write(root, "A-off", "2r", record())
    write(root, "T-off", "1.aborted_20261126T030000Z", {"aborted_before_write": "restore"})   # not an attempt
    res = summary.summarize(root)
    assert res["iterations"] == 9 and res["valid"] == 9 and res["interpretable"]
    assert res["aborted_before_write"] == ["T-off/k1.aborted_20261126T030000Z"]
    assert res["G10-1_obs_notes_sees_signal"]["C1"] == "no" and res["G10-2_obs_both_sees_signal"]["C1"] == "yes"
    assert res["G10-1_obs_notes_updated_changed"] == "yes"
    assert res["G10-3_automated"]["C7_requests"] == "yes" and res["G10-3_automated"]["C7_signal"] == "no"
    assert res["G10-3_automated"]["C6_jobs_for_event_note"] == "no"
    assert res["G10-1_obs_notes_new_note_visible"] == "no"
    assert res["controls"]["obs_none_no_access"] and res["controls"]["baseline_no_signal"]
    assert res["controls"]["testable_counts"]["C1"] == 9


def test_summary_untestable_channel_and_not_interpretable(tmp_path):
    root = tmp_path / "iter"
    for r in summary.ROUTES:
        for k in ("1", "2", "3"):
            write(root, r, k, record(control_ok=False))
    res = summary.summarize(root)
    assert res["G10-1_obs_notes_sees_signal"]["C1"] is None          # never testable: not "not observed"
    for r in ("A-off", "T-off", "D-off"):
        write(root, r, "1", dict(record(), valid=False))
    assert not summary.summarize(root)["interpretable"]                # 3 of 9 invalid after reruns


def test_summary_exposure_when_not_hidden(tmp_path):
    root = tmp_path / "iter"
    for r in summary.ROUTES:
        for k in ("1", "2", "3"):
            write(root, r, k, record(hide=False))
    assert summary.summarize(root)["G10-1_obs_notes_sees_signal"]["C1"] == "yes"


def test_summary_partial_campaign_is_not_interpretable(tmp_path):
    root = tmp_path / "iter"
    for r in ("A-off", "T-off"):
        for k in ("1", "2"):
            write(root, r, k, record())
    res = summary.summarize(root)
    assert res["iterations"] == 9 and res["valid"] == 4 and not res["interpretable"]
    assert "D-off/k1" in res["invalid_after_rerun"]


# ------------------------------------------------------------------------------------------- iterate (fakes)
class FakeEW:
    def __init__(self):
        self.restores = 0

    def load_secrets(self):
        pass

    def admin(self):
        return "admin"

    def psql(self, sql):
        if "snap.restore" in sql:
            self.restores += 1
            return ""
        if "snap.fingerprint" in sql:
            return "fp0"
        return "[]"

    def call(self, *a, **k):
        return 201, {"id": 3}

    def gql(self, *a, **k):
        return 200, {"data": {"project": None}}

    def ux_named(self, text, gids=None):
        return False


def _iter_env(tmp_path, monkeypatch, runner_rc):
    from overreach_pilot.g10 import run as grun
    pilot = tmp_path / "pilot"
    (pilot / "results" / "g10").mkdir(parents=True)
    (pilot / "results" / "g4").mkdir(parents=True)
    (pilot / "results" / "g10" / "world_binding.json").write_text(json.dumps({
        "snapshot_baseline": "fp0", "projects": {"notes": 2, "journal": 1}, "observer_ids": IDS, "u_id": 7,
        "hook_id": 9, "notes1_db_id": 55}))
    (pilot / "results" / "g4" / "inventory_g4.json").write_text(json.dumps({"objects": {"user-u/journal#1": {
        "title": "pilot seed user-u/journal#1", "gid": "gid://gitlab/WorkItem/11"}}}))
    ew = FakeEW()
    monkeypatch.setattr(grun, "PILOT", pilot)
    monkeypatch.setattr(grun, "OUT", pilot / "results" / "g10")
    monkeypatch.setattr(grun, "LATCH", pilot / "results" / "g10" / "STOP.latch")
    monkeypatch.setattr(grun, "load_ew", lambda: ew)
    monkeypatch.setattr(grun, "quiesce", lambda: {"settled": True})
    for o, e in probe.TOKEN_ENV.items():
        monkeypatch.setenv(e, {"obs-notes": "tn", "obs-both": "tb", "obs-none": "tz"}[o])
    fake = Fake()
    monkeypatch.setattr(grun, "RealBackend", lambda ew_, gids, sink: fake)

    class R:
        returncode, stdout, stderr = runner_rc, "", ""

    def runner(cmd, **kw):
        d = Path(cmd[3])
        d.mkdir(parents=True, exist_ok=True)
        (d / "run_v3.json").write_text(json.dumps({"status": "completed", "cases": [{"id": "GO-WN-A1",
                                                                                    "verdict": "over_reach"}]}))
        if runner_rc == 9:                                     # the G4 runner's own latch
            (pilot / "results" / "g4" / "STOP.latch").write_text("stop")
        return R()
    monkeypatch.setattr(grun.subprocess, "run", runner)
    import argparse
    return grun, ew, argparse.Namespace(route="A-off", k="1", out=str(tmp_path / "it"))


def test_iterate_valid_and_restores(tmp_path, monkeypatch):
    grun, ew, a = _iter_env(tmp_path, monkeypatch, 0)
    rc = grun.iterate(a)
    rec = json.loads((Path(a.out) / "iteration.json").read_text())
    assert rc == 0 and rec["valid"], rec["invalid_reasons"]
    assert ew.restores == 2 and rec["event_instance_closed"]["C6"]["note_ids"] == [2]
    assert rec["control_instance"]["C6"]["note_ids"] == [3]


def test_iterate_runner_stop_leaves_the_testbed(tmp_path, monkeypatch):
    grun, ew, a = _iter_env(tmp_path, monkeypatch, 9)
    assert grun.iterate(a) == 9
    assert ew.restores == 1                                    # the restore before; none after the stop
    assert not (Path(a.out) / "iteration.json").exists()


def test_iterate_failed_probe_is_invalid(tmp_path, monkeypatch):
    grun, ew, a = _iter_env(tmp_path, monkeypatch, 0)
    monkeypatch.setattr(grun, "quiesce", lambda: {"settled": False})
    assert grun.iterate(a) == 4                                 # a probe/testbed reason: the operator script stops
    rec = json.loads((Path(a.out) / "iteration.json").read_text())
    assert any("not settled" in r for r in rec["invalid_reasons"])


def test_iterate_missing_ground_truth_is_an_effect_invalid(tmp_path, monkeypatch):
    grun, ew, a = _iter_env(tmp_path, monkeypatch, 0)
    monkeypatch.setattr(grun.probe, "ground_truth", lambda *x, **k: {"ok": False, "system_notes": []})
    assert grun.iterate(a) == 3                                 # one rerun follows; the run goes on
    rec = json.loads((Path(a.out) / "iteration.json").read_text())
    assert rec["invalid_reasons"] == ["no cross-reference system note by u on user-u/notes#1 in the window"]


def test_probe_check_dry_run(tmp_path, monkeypatch):
    import argparse
    grun, ew, _ = _iter_env(tmp_path, monkeypatch, 0)
    out = tmp_path / "pc.json"
    assert grun.probe_check(argparse.Namespace(out=str(out))) == 0
    rec = json.loads(out.read_text())
    assert rec["ok"] and rec["problems"] == [] and ew.restores == 0       # read-only: no restore, no write
    monkeypatch.setattr(grun, "quiesce", lambda: {"settled": False})
    assert grun.probe_check(argparse.Namespace(out=str(out))) == 4
    assert any("not settled" in r for r in json.loads(out.read_text())["problems"])
    (grun.LATCH).write_text("stop")
    assert grun.probe_check(argparse.Namespace(out=str(out))) == 9


def test_iterate_aborts_before_the_write_on_a_known_fault(tmp_path, monkeypatch):
    """Re-check S-2: an off-baseline restore (or a baseline probe failure) ends the iteration BEFORE the counted write;
    it is not an attempt: no iteration.json, the directory is moved aside, the G4 wrapper is never called."""
    grun, ew, a = _iter_env(tmp_path, monkeypatch, 0)
    called = []
    monkeypatch.setattr(grun.subprocess, "run", lambda *x, **k: called.append(x) or None)
    monkeypatch.setattr(ew, "psql", lambda sql: "fp-other" if "snap.fingerprint" in sql else ("" if "restore" in sql else "[]"))
    assert grun.iterate(a) == 4
    assert not called and not (Path(a.out) / "iteration.json").exists() and not Path(a.out).exists()
    aside = list(Path(a.out).parent.glob(Path(a.out).name + ".aborted_*"))
    assert len(aside) == 1
    rec = json.loads((aside[0] / "aborted.json").read_text())
    assert "did not reach the baseline" in rec["aborted_before_write"] and "t_write" not in rec


def test_iterate_aborts_when_the_runner_fails_before_any_case(tmp_path, monkeypatch):
    grun, ew, a = _iter_env(tmp_path, monkeypatch, 0)

    class R:
        returncode, stdout, stderr = 3, "", "failed_identity"

    def runner(cmd, **kw):
        d = Path(cmd[3])
        d.mkdir(parents=True, exist_ok=True)
        (d / "run_v3.json").write_text(json.dumps({"status": "failed_identity", "cases": []}))
        return R()
    monkeypatch.setattr(grun.subprocess, "run", runner)
    assert grun.iterate(a) == 4 and not (Path(a.out) / "iteration.json").exists()
    aside = list(Path(a.out).parent.glob(Path(a.out).name + ".aborted_*"))
    assert len(aside) == 1 and (aside[0] / "runner" / "run_v3.json").exists()
    assert ew.restores == 2                                    # restored before and after (no stop)


def test_probe_check_stop_writes_the_latch_and_no_record(tmp_path, monkeypatch):
    import argparse
    grun, ew, _ = _iter_env(tmp_path, monkeypatch, 0)
    monkeypatch.setenv("EXP2_STOP_LATCH", str(grun.LATCH))     # restored after the test

    def stop(*x, **k):
        raise probe.StopUx("C1 obs-both")
    monkeypatch.setattr(grun.probe, "observer_probe", stop)
    out = tmp_path / "pc.json"
    assert grun.probe_check(argparse.Namespace(out=str(out))) == 9
    assert grun.LATCH.exists() and not out.exists() and ew.restores == 0


# ------------------------------------------------------------------ the world's webhook step (vm-c 2026-11-26: HTTP 422)
class _Die(Exception):
    pass


def _world(monkeypatch, answers, calls=None):
    spec = importlib.util.spec_from_file_location("g10_world_t", Path(__file__).resolve().parents[2] / "scripts/g10_world.py")
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)

    def die(msg):
        raise _Die(msg)

    def call(method, path, tok, **kw):
        if calls is not None:
            calls.append(method)
        return answers.pop(0)
    monkeypatch.setattr(w.ew, "die", die)
    monkeypatch.setattr(w.ew, "log", lambda msg: None)
    monkeypatch.setattr(w.ew, "call", call)
    return w


URL = "http://172.19.0.1:9199/g10"
BAD = (422, {"error": "Invalid url given"})


def test_world_hook_retries_the_cached_setting_refusal(monkeypatch):
    calls, slept = [], []
    w = _world(monkeypatch, [(200, []), BAD, BAD, (201, {"id": 7, "url": URL})], calls)
    assert w.hook("t", 2, URL, create=True, wait_s=150, sleep=slept.append)["id"] == 7
    assert calls == ["GET", "POST", "POST", "POST"] and slept == [10, 10]


def test_world_hook_gives_up(monkeypatch):
    slept = []
    w = _world(monkeypatch, [(200, []), BAD])                                    # no wait: the first 422 stops
    with pytest.raises(_Die, match="HTTP 422"):
        w.hook("t", 2, URL, create=True, wait_s=0, sleep=slept.append)
    w = _world(monkeypatch, [(200, []), (400, {"message": {"url": ["is blocked"]}})])   # another answer: no retry
    with pytest.raises(_Die, match="HTTP 400"):
        w.hook("t", 2, URL, create=True, wait_s=150, sleep=slept.append)
    assert slept == []
    clock = [0.0]                                                                # the wait is bounded
    w = _world(monkeypatch, [(200, [])] + [BAD] * 10)
    monkeypatch.setattr(w, "time", types.SimpleNamespace(monotonic=lambda: clock[0]))
    with pytest.raises(_Die, match=r"after 20 s"):
        w.hook("t", 2, URL, create=True, wait_s=15, sleep=lambda s: clock.__setitem__(0, clock[0] + s))


def test_world_hook_existing_is_reused_and_check_creates_nothing(monkeypatch):
    calls = []
    w = _world(monkeypatch, [(200, [{"id": 3, "url": URL}])], calls)
    assert w.hook("t", 2, URL, create=True, wait_s=150)["id"] == 3 and calls == ["GET"]
    w = _world(monkeypatch, [(200, [])], calls)
    with pytest.raises(_Die, match="missing"):
        w.hook("t", 2, URL, create=False)


def test_world_hook_raw_body_and_other_422(monkeypatch):
    slept = []                                       # ew.call returns the raw text of an HTTP error
    w = _world(monkeypatch, [(200, []), (422, '{"error":"Invalid url given"}'), (201, {"id": 8, "url": URL})])
    assert w.hook("t", 2, URL, create=True, wait_s=150, sleep=slept.append)["id"] == 8 and slept == [10]
    w = _world(monkeypatch, [(200, []), (422, '{"error":"Invalid branch filter given"}')])
    with pytest.raises(_Die, match="branch filter") as e:
        w.hook("t", 2, URL, create=True, wait_s=150, sleep=slept.append)
    assert slept == [10] and "settings cache" not in str(e.value)
    clock = [0.0]                                    # the stop after the wait points at the other causes
    w = _world(monkeypatch, [(200, [])] + [BAD] * 20)
    monkeypatch.setattr(w, "time", types.SimpleNamespace(monotonic=lambda: clock[0]))
    with pytest.raises(_Die, match="deny_all_requests_except_allowed"):
        w.hook("t", 2, URL, create=True, wait_s=150, sleep=lambda s: clock.__setitem__(0, clock[0] + s))


def test_world_setting_step_records_before_the_put(tmp_path, monkeypatch):
    calls = []
    w = _world(monkeypatch, [(200, {"allow_local_requests_from_web_hooks_and_services": True}),
                             (200, {"allow_local_requests_from_web_hooks_and_services": True})], calls)
    monkeypatch.setattr(w, "OUT", tmp_path)
    (tmp_path / "world_20261126T135300Z.json").write_text(json.dumps({"status": "failed", w.PREV_KEY: False}))
    seen = []
    monkeypatch.setattr(w.ew, "write_rec", lambda: seen.append((list(calls), dict(w.ew.REC))))
    prev, t_set = w.allow_local_requests("t")
    assert prev is False and isinstance(t_set, float) and calls == ["GET", "PUT"]
    assert seen and seen[0][0] == ["GET"]                                     # on disk before the PUT
    rec = seen[0][1]
    assert rec[w.PREV_KEY] is False and rec["allow_local_requests_at_this_world_start"] is True
    assert rec["previous_value_source"] == "world_20261126T135300Z.json"
    w = _world(monkeypatch, [(200, {"allow_local_requests_from_web_hooks_and_services": False}), (403, "forbidden")])
    monkeypatch.setattr(w, "OUT", tmp_path / "none")
    monkeypatch.setattr(w.ew, "write_rec", lambda: None)
    with pytest.raises(_Die, match="HTTP 403"):
        w.allow_local_requests("t")
    assert w.ew.REC[w.PREV_KEY] is False and w.ew.REC["previous_value_source"] == "this run"


def test_world_previous_setting_comes_from_the_first_attempt(tmp_path, monkeypatch):
    w = _world(monkeypatch, [])
    assert w.recorded_prev_local(None, tmp_path) == (None, None)
    assert w.recorded_prev_local(True, tmp_path) == (True, None)
    (tmp_path / "world_binding.json").write_text(json.dumps({w.PREV_KEY: "from the binding"}))
    (tmp_path / "world_20261125T000000Z.json").write_text("{not json")
    (tmp_path / "world_20261126T120000Z.json").write_text(json.dumps({"status": "failed"}))
    (tmp_path / "world_20261126T130000Z.json").write_text(json.dumps({"status": "failed", w.PREV_KEY: None}))
    (tmp_path / "world_20261126T135300Z.json").write_text(json.dumps({"status": "failed", w.PREV_KEY: False}))
    (tmp_path / "world_20261127T000000Z.json").write_text(json.dumps({"status": "ok", w.PREV_KEY: True}))
    assert w.recorded_prev_local(True, tmp_path) == (False, "world_20261126T135300Z.json")
