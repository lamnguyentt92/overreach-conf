"""Offline tests of the experiment-2 capability capture: no secret reaches the outputs; the secrets file is
updated in place with mode 600; the table delta and the steps' failure recording work. No network, no docker."""
import importlib.util
import json
import os
import stat
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "exp2_capture.py"


@pytest.fixture()
def cap(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("exp2_capture", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "OUT", tmp_path / "out")
    monkeypatch.setattr(m, "SECRETS", tmp_path / "tokens.env")
    (tmp_path / "out").mkdir()
    m.REC["steps"].clear(); m.LOG.clear()
    return m


def test_outputs_never_contain_secrets(cap, monkeypatch):
    monkeypatch.setenv("GITLAB_TOKEN_U", "glpat-legacyLEGACY123")
    monkeypatch.setenv("GITLAB_TOKEN_U_FG", "fgsecretvalue987654")
    monkeypatch.setenv("SEED_USER_PASSWORD", "pw-seed-555")
    cap.ADMIN["tok"] = "exp2cap-adminsecret"
    cap.ADMIN["u_tok"] = "exp2capu-usersecret"
    cap.REC["steps"]["x"] = {"ok": True, "echo": "fgsecretvalue987654 exp2cap-adminsecret pw-seed-555 glpat-abcdefgh1234 "
                                                 "exp2capu-usersecret"}
    cap.log("answer had glpat-legacyLEGACY123 and fgsecretvalue987654")
    cap.finish(0)
    blob = (cap.OUT / "capability.json").read_text() + (cap.OUT / "LOG.txt").read_text()
    for s in ("glpat-legacyLEGACY123", "fgsecretvalue987654", "exp2cap-adminsecret", "pw-seed-555", "glpat-abcdefgh1234",
              "exp2capu-usersecret"):
        assert s not in blob
    assert "[REDACTED]" in blob


def test_save_secret_replaces_line_mode_600(cap):
    cap.SECRETS.write_text("A=1\nGITLAB_TOKEN_U_FG=old\nB=2\n")
    cap.save_secret("GITLAB_TOKEN_U_FG", "new")
    lines = cap.SECRETS.read_text().splitlines()
    assert lines.count("GITLAB_TOKEN_U_FG=new") == 1 and "GITLAB_TOKEN_U_FG=old" not in lines and "A=1" in lines
    assert stat.S_IMODE(os.stat(cap.SECRETS).st_mode) == 0o600


def test_delta_and_step_failure_recorded(cap):
    assert cap.delta({"a": 1, "b": 2}, {"a": 1, "b": 3, "c": 1}) == ["b", "c"]

    @cap.step("boom")
    def boom():
        raise RuntimeError("no docker here")
    assert boom() is None
    assert cap.REC["steps"]["boom"]["ok"] is False and "no docker" in cap.REC["steps"]["boom"]["error"]
    cap.finish(0)
    assert json.loads((cap.OUT / "capability.json").read_text())["steps"]["boom"]["ok"] is False
