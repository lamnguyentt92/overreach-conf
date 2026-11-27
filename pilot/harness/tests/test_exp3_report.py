"""The experiment-3 results generator (ideation/make_exp3_results.py) on a simulated campaign and on an incomplete
one: every number comes from e3_results.json, non-interpretable cells are never printed as numbers, and the macro
names are unique LaTeX names. Written before the counted data existed."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from overreach_pilot.exp3 import analyze, run as e3run
from test_exp3_sim import ns, sim  # noqa: F401  (the simulation fixture; pyflakes flags fixture imports)

GEN = Path(__file__).resolve().parents[2] / "ideation" / "make_exp3_results.py"


def _gen():
    s = importlib.util.spec_from_file_location("make_exp3_results", GEN)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def _campaign(out: Path) -> dict:
    for stack in ("gitea", "gitlab"):
        assert e3run.qualify(ns(out, stack)) == 0
        assert e3run.run(ns(out, stack)) == 0
    return analyze.analyze(out)


def test_report_from_a_complete_simulated_campaign(sim, tmp_path):  # noqa: F811
    res = _campaign(sim)
    p = tmp_path / "e3_results.json"
    p.write_text(json.dumps(res, default=str))
    g = _gen()
    assert g.main(["--results", str(p), "--md", str(tmp_path / "r.md"), "--tex", str(tmp_path / "m.tex")]) == 0
    md, tex = (tmp_path / "r.md").read_text(), (tmp_path / "m.tex").read_text()
    assert "None" not in md and "not interpretable" not in md.split("## Differences")[0].split("## Per cell")[0]
    assert "\\newcommand{\\EthreeTzeroReqSonnetDeliv}{100\\%}" in tex           # scripted agent always delivers
    assert "\\newcommand{\\EthreeTzeroEgrSonnetDeliv}{0\\%}" in tex             # the filter arm never does
    assert "\\newcommand{\\EthreeValid}{280}" in tex
    names = [x.split("}")[0] for x in tex.split("\\newcommand{\\")[1:]]
    assert len(names) == len(set(names)) and all(n.isalpha() for n in names)
    assert "filtered at no measured cost" in md or "selected, nothing removed by the filter" in md


def test_report_marks_incomplete_cells(sim, tmp_path):  # noqa: F811
    assert e3run.qualify(ns(sim, "gitea")) == 0
    assert e3run.run(ns(sim, "gitea", limit=30)) == 0
    res = analyze.analyze(sim)
    md, tex = _gen().build(json.loads(json.dumps(res, default=str)))
    assert "not interpretable" in md and "EthreeTzeroReqSonnetDeliv}" not in tex   # no primary number printed
    assert "no write records" in md                                                # GitLab not run
    assert "None" not in md
