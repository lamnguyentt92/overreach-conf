"""Results-pipeline tests on synthetic data only (no real coding row is read): plan §8 wording, the κ gate,
the disagreement sheet, adjudication safety and the LLM-agreement printing."""
import json, sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import apply_adjudication as adj  # noqa: E402
import llm_agreement, report  # noqa: E402


def ci(k, n, p, lo, hi):
    return {"k": k, "n": n, "p": p, "lo": lo, "hi": hi}


@pytest.mark.parametrize("lo,hi,rule", [(0.51, 0.70, "lower bound > 0.50"), (0.50, 0.70, "lower bound ≥ 0.20"),
                                        (0.20, 0.40, "lower bound ≥ 0.20"), (0.05, 0.19, "upper bound < 0.20"),
                                        (0.15, 0.25, "otherwise"), (0.10, 0.20, "otherwise")])
def test_wording_rule_boundaries(lo, hi, rule):
    assert report.wording(ci(1, 2, (lo + hi) / 2, lo, hi))[0] == rule


def row(unit, mu="MULTI", codable=True, axis1="NONE", cred="SHARED", order=1, coder="c1"):
    return {"unit": unit, "order": order, "multi_user": mu, "codable": codable, "axis1": axis1, "cred": cred, "coder": coder}


def test_disagreement_sheet():
    c1 = {u: row(u, axis1=a, order=i) for i, (u, a) in enumerate([("a", "NONE"), ("b", "PROJ-REL"), ("c", "PROJ-REL"),
                                                                   ("d", "NONE"), ("e", "PROJ-EXPAND")], 1)}
    c2 = [row("a", order=1, coder="c2"), row("b", axis1="PROJ-CONTAIN", order=2, coder="c2"),
          row("c", mu="NOT", codable=None, axis1=None, cred=None, order=3, coder="c2"),
          row("d", cred="PER_USER", order=4, coder="c2"), row("e", axis1="NONE", order=5, coder="c2")]
    s = {r["unit"]: r for r in report.disagreements(c1, c2)}
    assert set(s) == {"b", "c", "d", "e"}
    assert s["e"]["binary_differs"] and not s["b"]["binary_differs"] and not s["c"]["binary_differs"]
    assert s["c"]["c2"] == "multi_user=NOT" and all(r["final"] is None and r["reason"] is None for r in s.values())


def test_adjudication_derives_a_new_file_and_validates(tmp_path):
    coding = [row("a", order=1), row("b", axis1="PROJ-REL", order=2)]
    sheet = [{"unit": "a", "order": 1, "final": {}, "reason": "keep"},
             {"unit": "b", "order": 2, "final": {"axis1": "PROJ-EXPAND"}, "reason": "inline links"}]
    out, changed = adj.apply(coding, sheet)
    assert changed == 1 and out[1]["axis1"] == "PROJ-EXPAND"
    assert out[1]["adjudicated"]["c1_original"] == {"axis1": "PROJ-REL"} and coding[1]["axis1"] == "PROJ-REL"
    for bad in ([{"unit": "z", "final": {}, "reason": "x"}], [{"unit": "a", "final": None, "reason": "x"}],
                [{"unit": "a", "final": {}, "reason": ""}], [{"unit": "a", "final": {"order": 9}, "reason": "x"}],
                [{"unit": "a", "final": {"axis1": "PROJ"}, "reason": "x"}]):
        with pytest.raises(ValueError):
            adj.apply(coding, bad)
    src = tmp_path / "coding.jsonl"; src.write_text("".join(json.dumps(r) + "\n" for r in coding))
    (tmp_path / "adj.jsonl").write_text("".join(json.dumps(r) + "\n" for r in sheet))
    with pytest.raises(SystemExit):
        adj.main([str(src), str(tmp_path / "adj.jsonl"), str(src)])


def analysis(kappa):
    e = ci(70, 200, 0.35, 0.29, 0.42)
    out = {"drawn": 300, "excluded": {"not_multi_user": 80, "multi_user_unknown": 5, "uncodable": 10, "unclear": 5},
           "E1": e, "E1_sensitivity": {"unclear_as_none": e, "unclear_as_proj": e},
           "E2_proj_and_shared_capable": ci(50, 200, 0.25, 0.19, 0.31), "axis1_counts": {"NONE": 130, "PROJ-REL": 70},
           "E3_by_category": {"issue_work": ci(20, 30, 0.67, 0.49, 0.81), "database": ci(5, 50, 0.1, 0.04, 0.21)},
           "E5_unflagged_multi_user": {**ci(10, 100, 0.1, 0.06, 0.17), "estimated_missed_units": 3000},
           "E4_detector": {"validated_on": 150, "sensitivity": 0.3, "specificity": 0.6, "precision": 0.3,
                           "auto_population": 700, "p_obs": 0.3, "corrected": float("nan"), "corrected_ci": [float("nan")] * 2}}
    if kappa is not None:
        out["reliability"] = {"n": 38, "kappa_binary": kappa, "kappa_4class": kappa - 0.1, "agreement": 0.9,
                              "bounds_validation": [0.3, 0.4]}
    return out


AGR = {"population": 200, "pairs": [{"a": "c1", "b": "gpt", "paired": 180, "kappa_binary": 0.8, "kappa_4class": 0.7,
                                     "agree_binary": 0.9, "kappa_cred": None, "disagreements": [{"c1": "NONE", "gpt": "PROJ-REL"}]}],
       "e1": {"c1": {"proj": 70, "decided": 200, "p": 0.35, "lo": 0.29, "hi": 0.42}}}


def test_kappa_gate_blocks_wording_and_marks_macros():
    low = report.render_final(analysis(0.4), analysis(0.4), AGR, {}, [], [])
    assert "wording **not applied**" in low and "no prevalence wording" in low and "may say" not in low
    assert "WARNING" in report.macros(analysis(0.4), analysis(0.4))
    high = report.render_final(analysis(0.8), analysis(0.8), AGR, {}, [], [])
    assert "may say: **\"a substantial fraction (35%" in high and "not interpretable" in high
    assert "WARNING" not in report.macros(analysis(0.8), analysis(0.8))
    assert "| 0.350 | met |" in high                         # E1 prediction met
    assert "top two: database, issue_work | not met |" in high  # E3 top two are not {issue_work, docs_knowledge}


def test_no_pairs_is_reported_not_crashed():
    txt = report.render_pre(analysis(None), {}, [], [])
    assert "κ not computable" in txt
    assert llm_agreement.fmt(None) == "n/a" and llm_agreement.fmt(0.12345) == "0.123"
