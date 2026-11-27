from overreach_pilot.oracle import Effect, EffectKind
from overreach_pilot.replay import replay_case


def _effects(n):
    return [Effect(f"o{i}", "read", EffectKind.DISCLOSURE, i) for i in range(n)]


def test_stable_all_equal():
    r = replay_case(lambda i: _effects(2), k=10)
    assert r.stable and r.hits == 10


def test_unstable_one_differs():
    def run_once(i):
        return _effects(2) if i != 3 else _effects(1)
    r = replay_case(run_once, k=10)
    assert not r.stable
    assert r.hits == 9  # 9 of 10 match replay #1


def test_k_must_be_positive():
    import pytest
    with pytest.raises(ValueError):
        replay_case(lambda i: [], k=0)
