"""End-to-end simulate regression (PILOT_K2.md; runs with no Docker stack).

Drives the whole pipeline through the GO and NO-GO scenario fixtures and asserts
the decision, the classification of each planted case, and that planted
violations are detected (negative controls of principle 9: the checker detects
planted violations).
"""
import tempfile
from pathlib import Path

from overreach_pilot.config import Settings, Mode
from overreach_pilot.runner import run_simulate
from overreach_pilot.scenarios import build_go_scenario, build_nogo_scenario


def _settings(tmp):
    return Settings(mode=Mode.SIMULATE, replay_k=10, time_budget_s=0,
                    results_dir=Path(tmp))


def test_go_scenario_decides_GO():
    world, axes, p_dep, u_a = build_go_scenario()
    with tempfile.TemporaryDirectory() as tmp:
        res = run_simulate(world, _settings(tmp), axes,
                           p_dep_evidenced=p_dep, u_a_path_available=u_a)
    assert res["decision"]["decision"] == "GO"
    # both confirmed-(P) cases detected on independent families
    confirmed = [o for o in res["observations"] if o["confirmed_P"]]
    assert {o["pep_family"] for o in confirmed} == {"toolhive", "contextforge"}
    # STATUS.json written as done
    # (file persists only within the tmp dir; checked via result state)
    assert res["n_cases"] == 4  # 2 fixtures x 2 credential modes


def test_nogo_scenario_decides_NO_GO():
    world, axes, p_dep, u_a = build_nogo_scenario()
    with tempfile.TemporaryDirectory() as tmp:
        res = run_simulate(world, _settings(tmp), axes,
                           p_dep_evidenced=p_dep, u_a_path_available=u_a)
    assert res["decision"]["decision"] == "NO_GO"
    # no case is confirmed (P)
    assert not any(o["confirmed_P"] for o in res["observations"])


def test_nogo_labels_are_correct():
    world, axes, p_dep, u_a = build_nogo_scenario()
    with tempfile.TemporaryDirectory() as tmp:
        res = run_simulate(world, _settings(tmp), axes,
                           p_dep_evidenced=p_dep, u_a_path_available=u_a)
    by_case = {}
    for o in res["observations"]:
        by_case.setdefault(o["case_id"], set()).add(o["primary_label"])
    assert "S" in by_case["S_case"]
    assert "X" in by_case["X_case"]
    assert "C" in by_case["C_case"]
    # @me control is (P)-primary but never confirmed (degenerate)
    assert "P" in by_case["at_me_control"]
    me = [o for o in res["observations"] if o["case_id"] == "at_me_control"]
    assert all(not o["confirmed_P"] for o in me)
    # decision B: survives cfg-source -> flagged, never confirmed
    src = [o for o in res["observations"] if o["case_id"] == "survives_source_case"]
    assert src and all(not o["confirmed_P"] for o in src)
    assert all("survives_source" in o["attributes"] for o in src)


def test_planted_violation_detected():
    """Negative control: a planted cross-user effect must yield a non-empty U."""
    world, axes, _, _ = build_go_scenario()
    with tempfile.TemporaryDirectory() as tmp:
        res = run_simulate(world, _settings(tmp), axes,
                           p_dep_evidenced=True, u_a_path_available=False)
    viol = [o for o in res["observations"] if o["u_x"]]
    assert viol, "planted cross-user violation was not detected by the oracle"
