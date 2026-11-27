from overreach_pilot.classifier import Classification, CauseLabel, Label
from overreach_pilot.report import (FamilyAxes, cohen_kappa, decide_go,
                                    has_two_independent, independent)

AXES = {
    "toolhive": FamilyAxes("go", "cedar", "scalar_present"),
    "agentgateway": FamilyAxes("rust", "cel", "full_args"),
    "contextforge": FamilyAxes("python", "rego", "first_level_keys"),
}


def _cls(label, confirmed=False):
    return Classification(primary=label, attributes=[], confirmed_P=confirmed,
                          cause=CauseLabel.NONE, reason="")


def test_independence_three_axis():
    assert independent(AXES["toolhive"], AXES["contextforge"])
    # same policy language breaks independence
    a = FamilyAxes("go", "cedar", "x")
    b = FamilyAxes("rust", "cedar", "y")
    assert not independent(a, b)


def test_has_two_independent():
    assert has_two_independent([("toolhive", AXES["toolhive"]),
                                ("contextforge", AXES["contextforge"])])
    a = [("f1", FamilyAxes("go", "cedar", "x")),
         ("f2", FamilyAxes("rust", "cedar", "y"))]
    assert not has_two_independent(a)


def test_cohen_kappa_perfect():
    assert cohen_kappa(["P", "S", "X"], ["P", "S", "X"]) == 1.0


def test_cohen_kappa_partial():
    k = cohen_kappa(["P", "P", "S", "X"], ["P", "S", "S", "X"])
    assert 0.6 < k < 0.7


def test_decide_go():
    cond = "name_designator_first_match"
    cases = [(cond, "toolhive", _cls(Label.P, confirmed=True)),
             (cond, "contextforge", _cls(Label.P, confirmed=True))]
    d = decide_go(cases, AXES, p_dep_evidenced=True, u_a_path_available=False)
    assert d.decision == "GO" and d.condition == cond


def test_decide_no_go_without_pdep():
    cond = "name_designator_first_match"
    cases = [(cond, "toolhive", _cls(Label.P, confirmed=True)),
             (cond, "contextforge", _cls(Label.P, confirmed=True))]
    d = decide_go(cases, AXES, p_dep_evidenced=False, u_a_path_available=False)
    assert d.decision == "NO_GO"


def test_decide_no_go_single_family():
    cond = "name_designator_first_match"
    cases = [(cond, "toolhive", _cls(Label.P, confirmed=True))]
    d = decide_go(cases, AXES, p_dep_evidenced=True, u_a_path_available=False)
    assert d.decision == "NO_GO"


def test_decide_no_go_mostly_S():
    cases = [("c", "toolhive", _cls(Label.S)), ("c", "agentgateway", _cls(Label.S))]
    d = decide_go(cases, AXES, p_dep_evidenced=False, u_a_path_available=False)
    assert d.decision == "NO_GO" and "S" in d.subtype
