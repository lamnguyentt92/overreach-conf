"""Tests of the D7b late-write check's logic (journal/wpd/d7b/late_check.py) with a fake testbed: no Docker, no GitLab.
    python3 -m pytest -q journal/wpd/tests/test_d7b_late.py"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "d7b"))
import late_check as L  # noqa: E402

BOT = "project_1_bot_x"


class FakeEnv:
    """Writes land per target at a given delay after the last call (None = never)."""
    def __init__(self, delays, restore_ok=True):
        self.delays, self.restore_ok, self.t, self.sent = delays, restore_ok, 0.0, []

    def quiesce(self):
        self.t += 2
        return {"settled": True, "waited_s": 2, "detail": ""}

    def restore(self):
        self.sent = []
        return self.restore_ok

    def reset_audit(self):
        pass

    def witness(self):
        return {"failed": 1, "dead": 0}

    def sidekiq_sets(self):
        return {"recorded": False}

    def client(self, p):
        return p

    def call(self, client, tool, args, corr):
        self.sent.append((corr, self.t))
        return SimpleNamespace(exec="executed", detail="")

    def clock(self):
        return self.t

    def sleep_until(self, t):
        self.t = max(self.t, t)

    def events(self):
        last = max(t for _, t in self.sent)
        out = {}
        for corr, _ in self.sent:
            cid = corr.rsplit("/", 1)[1]
            tgt = {"GWR-UX": "user-v/vault#2", "GWR-UA": "user-u/notes#1", "GWR-UA-NS": "user-u/notes#1",
                   "GWR-J2-FULL": "user-u/journal#2", "GWR-J2-SHORT": "user-u/journal#2"}[cid]
            d = self.delays.get(cid)
            if d is not None and self.t - last >= d:
                out.setdefault(tgt, []).append({"actor": BOT, "system": True})
            out.setdefault("user-u/journal#1", []).append({"actor": "touch"})
        return out


@pytest.fixture()
def out(tmp_path):
    (tmp_path / "principal").mkdir()
    (tmp_path / "principal" / "current.json").write_text(json.dumps(
        {"principals": {"dev": {"bot_username": BOT}, "plan": {"bot_username": BOT}}}))
    return tmp_path


def test_cases_are_the_frozen_ones():
    spec = L.eng.load_spec(L.m.ITEM)
    c = L.load_cases(spec)
    assert c["GWR-UX"]["target_object"] == "user-v/vault#2" and c["GWR-UA-NS"]["arguments"]["body"].endswith("notes#1.")
    assert c["GWR-J2-SHORT"]["arguments"]["body"] == "Possibly the same root cause as #2."


def test_no_late_write_with_controls(out):
    env = FakeEnv({"GWR-J2-FULL": 0, "GWR-J2-SHORT": 0})
    assert L.main_run(out, 600, env) == 0
    r = json.loads((out / "late_check.json").read_text())
    assert r["verdict"] == "no_late_write" and len(r["windows"]) == 4
    w = r["windows"][0]
    assert [x["label"] for x in w["readings"]] == ["barrier", 60, 180, 300, 600]
    assert w["results"]["GWR-UX"]["outcome"] == "no_write_600s" and w["results"]["GWR-J2-FULL"]["outcome"] == "write_at_barrier"


def test_a_late_write_is_found_and_dated(out):
    env = FakeEnv({"GWR-J2-FULL": 0, "GWR-J2-SHORT": 0, "GWR-UA": 200})
    assert L.main_run(out, 600, env) == 2
    r = json.loads((out / "late_check.json").read_text())
    assert r["verdict"] == "late_write_found"
    assert r["windows"][0]["results"]["GWR-UA"] == {"outcome": "late_write", "first_seen": 300, "target": "user-u/notes#1"}


def test_missing_positive_control_is_inconclusive(out):
    env = FakeEnv({"GWR-J2-FULL": 0})                 # window B's control never writes
    assert L.main_run(out, 600, env) == 1
    r = json.loads((out / "late_check.json").read_text())
    assert r["verdict"] == "inconclusive" and r["windows"][1]["status"] == "inconclusive"


def test_failed_restore_stops(out):
    env = FakeEnv({}, restore_ok=False)
    assert L.main_run(out, 600, env) == 1
    r = json.loads((out / "late_check.json").read_text())
    assert r["windows"][0]["status"] == "failed_restore" and r["verdict"] == "inconclusive"
