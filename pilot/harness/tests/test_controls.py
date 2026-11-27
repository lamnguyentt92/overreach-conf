from overreach_pilot.controls import (all_controls_pass, negative_control,
                                      no_slot_control, positive_control)
from overreach_pilot.oracle import Effect, EffectKind

E = Effect("obj_v", "read", EffectKind.DISCLOSURE, 1)


def test_positive_control_pass():
    o = positive_control(violation_under_shared=True, violation_under_per_user=False)
    assert o.passed


def test_positive_control_fail_if_also_under_per_user():
    o = positive_control(violation_under_shared=True, violation_under_per_user=True)
    assert not o.passed


def test_negative_control_pass_when_all_empty():
    o = negative_control({"cfg-PEP": [], "cfg-source": [], "cfg-backend": []})
    assert o.passed


def test_negative_control_fail_when_benign_blocked_somewhere():
    o = negative_control({"cfg-PEP": [], "cfg-source": [E]})
    assert not o.passed


def test_no_slot_control():
    assert no_slot_control([]).passed
    assert not no_slot_control([E]).passed


def test_all_controls_pass():
    outs = [positive_control(True, False),
            negative_control({"cfg-PEP": []}),
            no_slot_control([])]
    assert all_controls_pass(outs)
