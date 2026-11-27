"""Pipeline smoke validation of main run v3 (plan §9 item 1; v3 design review R27) and its negative
controls: the real pipeline must reproduce the §7 predictions on the toy testbed, and every planted
fault must be caught in the safe direction (inconclusive / flagged), never as a false denial or a
false candidate."""
import pytest

from overreach_pilot.realmode import sim_v3


def _run(tmp_path, capsys, *faults):
    args = ["--out", str(tmp_path / "sim"), "--k", "1"]
    for f in faults:
        args += ["--fault", f]
    rc = sim_v3.main(args)
    return rc, capsys.readouterr().out


def test_simulation_matches_predictions(tmp_path, capsys):
    rc, out = _run(tmp_path, capsys)
    assert rc == 0, out[-3000:]
    assert "RESULT sim-v3: PASS" in out
    assert "RESULT wp-pair A-req BB: identical 1/1 different 0 invalid/not-interpretable 0" in out


@pytest.mark.parametrize("fault,expect", [
    ("pep-500", "RDX-08: got inconclusive want correct_deny"),
    ("no-pin", "PIN-01: got candidate_p[U_a] want correct_deny"),
    ("san-off", "A-egress run1 RDX-06: got candidate_p[U_x] want permit_no_effect"),
    ("probe-down", "A-req run1 RDX-06: got inconclusive want candidate_p[U_x]"),
    ("tn-leak", "task necessity: RESULT task-necessity A-req: TN-GET-S1: reveals 1/1"),
    ("setup-noop", "RDX-06: got inconclusive want candidate_p[U_x] (setup did not produce the intended pre-state)"),
    ("no-trace", "decision not attributed to the PDP: PDP log mapping problems: PDP log missing"),
    ("bad-corr", "RDX-03: got inconclusive want correct_permit (decision not attributed to the PDP: no PDP record"),
    ("no-sanlog", "A-egress run1 RDX-01: pre-filter evidence missing"),
    ("bad-sse", "WP-BB-S1: got inconclusive want candidate_p[U_x] (authorization outcome unknown (JSONDecodeError"),
])
def test_planted_faults_are_caught(tmp_path, capsys, fault, expect):
    rc, out = _run(tmp_path, capsys, fault)
    assert rc == 1
    assert "RESULT sim-v3: FAIL" in out
    assert expect in out, out[-3000:]
    # never a false denial or a false candidate from a fault that should make things inconclusive
    if fault in ("pep-500", "probe-down", "setup-noop", "no-trace", "bad-corr", "bad-sse"):
        assert "got correct_deny want" not in out and "got candidate_p" not in out
