"""Census-3 script tests on SYNTHETIC data only (the real sample order is drawn after the plan freeze)."""
import json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sample, stats

CATS = json.loads((Path(__file__).resolve().parents[1] / "codebook" / "multiuser_screen.json").read_text())["categories"]

def row(name, desc="", repo=None, pkgs=None, status="active", upd="2026-01-01"):
    return {"name": name, "title": None, "description": desc, "repository": repo, "packages": pkgs or [],
            "status": status, "updatedAt": upd, "version": "1"}

def test_norm_repo_forms_and_monorepo_subpaths():
    n = sample.norm_repo
    assert n("https://github.com/Org/Repo.git") == n("git@github.com:org/repo") == n("git+https://github.com/org/repo/") == "github.com/org/repo"
    assert n("https://github.com/modelcontextprotocol/servers/tree/main/src/gitlab") == "github.com/modelcontextprotocol/servers/src/gitlab"
    assert n("https://github.com/modelcontextprotocol/servers/tree/main/src/slack") != n("https://github.com/modelcontextprotocol/servers/tree/main/src/gitlab")

def test_population_codability_dedup_and_screen():
    rows = [row("a/jira", "Jira issues", repo="https://github.com/a/jira"),
            row("b/jira-fork", "Jira issues", repo="https://github.com/A/jira.git", upd="2026-02-01"),   # same unit, newer
            row("c/remote-only", "Slack", repo=None, pkgs=[]),                                          # not codable
            row("d/old", "Notion", repo="https://github.com/d/n", status="deprecated"),                 # not active
            row("e/pkg", "weather data", pkgs=[{"type": "npm", "id": "@e/weather"}]),                   # codable, unflagged
            row("f/wiki", "A wiki for teams", pkgs=[{"type": "pypi", "id": "f-wiki"}])]
    summary, flagged, recall = sample.build(rows, CATS, 7)
    assert summary["codable_units"] == 3 and summary["flagged"] == 2 and summary["unflagged"] == 1
    names = {r["name"] for r in flagged}
    assert names == {"b/jira-fork", "f/wiki"}            # newest entry represents the unit
    assert {r["category"] for r in flagged} == {"issue_work", "docs_knowledge"}

def test_whole_word_screen_and_category_order():
    assert sample.screen(row("x", "GitHub issues and Jira"), CATS) == "code_hosting"   # first category wins
    assert sample.screen(row("x", "outlined text tools"), CATS) is None                  # 'outline' needs a whole word
    assert sample.screen(row("x", "nonslackware"), CATS) is None

def test_seeded_order_is_deterministic():
    rows = [row(f"s{i}", "Slack bot", repo=f"https://github.com/o/s{i}") for i in range(30)]
    a = [r["name"] for r in sample.build(rows, CATS, 42)[1]]
    b = [r["name"] for r in sample.build(rows, CATS, 42)[1]]
    c = [r["name"] for r in sample.build(rows, CATS, 43)[1]]
    assert a == b and a != c

def test_wilson_kappa_rg_bounds():
    p, lo, hi = stats.wilson(8, 11)
    assert abs(lo - 0.4344) < 1e-3 and abs(hi - 0.9025) < 1e-3          # matches tranche-1+2 reported CI [0.43, 0.90]
    assert stats.cohen_kappa(list("aabb"), list("aabb")) == 1.0
    assert abs(stats.cohen_kappa([1, 1, 0, 0], [1, 0, 0, 0]) - 0.5) < 1e-9
    assert stats.rogan_gladen(0.5, 1.0, 1.0) == 0.5
    assert math.isnan(stats.rogan_gladen(0.5, 0.5, 0.5))                 # chance detector -> not interpretable
    assert stats.rogan_gladen(0.1, 0.9, 0.95) == 0.0 or stats.rogan_gladen(0.1, 0.9, 0.95) >= 0
    assert stats.bounds([1, 1, 0, 0], [1, 0, 1, 0]) == (0.25, 0.75)

def test_bootstrap_rg_is_seeded_and_ordered():
    gold = [1] * 40 + [0] * 60; auto = [1] * 36 + [0] * 4 + [1] * 6 + [0] * 54
    a = stats.bootstrap_rg(gold, auto, 0.4, B=500, seed=1); b = stats.bootstrap_rg(gold, auto, 0.4, B=500, seed=1)
    assert a == b and a[0] <= a[1]


import analyze

def _c(unit, axis1, cat="issue_work", mu="MULTI", codable=True, cred="SHARED"):
    return {"unit": unit, "axis1": axis1, "category": cat, "multi_user": mu, "codable": codable, "cred": cred}

def test_analyse_estimands_exclusions_and_sensitivity():
    coding = [_c("u1", "PROJ-REL"), _c("u2", "NONE"), _c("u3", "PROJ-CONTAIN", cat="docs_knowledge", cred="PER_USER"),
              _c("u4", "UNCLEAR"), _c("u5", "NONE", mu="NOT"), _c("u6", "NONE", codable=False), _c("u7", "NONE", mu="UNKNOWN")]
    out = analyze.analyse(coding, [], [], [], {"unflagged": 1000})
    assert out["drawn"] == 7
    assert out["excluded"] == {"not_multi_user": 1, "multi_user_unknown": 1, "uncodable": 1, "unclear": 1}
    assert (out["E1"]["k"], out["E1"]["n"]) == (2, 3)
    assert (out["E1_sensitivity"]["unclear_as_none"]["k"], out["E1_sensitivity"]["unclear_as_none"]["n"]) == (2, 4)
    assert (out["E1_sensitivity"]["unclear_as_proj"]["k"], out["E1_sensitivity"]["unclear_as_proj"]["n"]) == (3, 4)
    assert out["E2_proj_and_shared_capable"]["k"] == 1          # u3 is PER_USER
    assert out["E3_by_category"]["docs_knowledge"]["k"] == 1 and out["E3_by_category"]["issue_work"]["n"] == 2

def test_analyse_reliability_recall_and_detector():
    coding = [_c(f"u{i}", "PROJ-REL" if i < 10 else "NONE") for i in range(20)]
    validation = [_c(f"u{i}", "PROJ-REL" if i < 9 else "NONE") for i in range(20)]       # one disagreement (u9)
    recall = [{"unit": f"r{i}", "multi_user": "MULTI" if i < 10 else "NOT"} for i in range(100)]
    auto = [{"unit": f"u{i}", "proj_auto": i < 8 or i == 15} for i in range(20)] + [{"unit": f"x{i}", "proj_auto": i < 30} for i in range(80)]
    out = analyze.analyse(coding, validation, recall, auto, {"unflagged": 5000})
    r = out["reliability"]
    assert r["n"] == 20 and abs(r["agreement"] - 0.95) < 1e-9 and 0.85 < r["kappa_binary"] < 0.95
    assert out["E5_unflagged_multi_user"]["estimated_missed_units"] == 500
    d = out["E4_detector"]
    assert d["validated_on"] == 20 and abs(d["sensitivity"] - 0.8) < 1e-9 and abs(d["specificity"] - 0.9) < 1e-9
    assert 0 <= d["corrected"] <= 1 and d["corrected_ci"][0] <= d["corrected_ci"][1]

def test_analyse_without_optional_inputs():
    out = analyze.analyse([_c("u1", "NONE")], [], [], [], {})
    assert "reliability" not in out and "E4_detector" not in out and "E5_unflagged_multi_user" not in out


def test_v51_namespace_does_not_drive_the_screen():
    # the v5.0 defect: the reverse-DNS namespace 'io.github.<owner>' matched 'github' for every server
    assert sample.screen(row("io.github.someone/agentsnap", "Snapshot tests for AI tool-call traces"), CATS) is None
    assert sample.screen(row("io.github.someone/food", "Food ordering across Canada"), CATS) is None
    assert sample.screen(row("io.github.someone/jira-mcp", "MCP server"), CATS) == "issue_work"      # slug still counts
    assert sample.screen(row("io.github.someone/x", "Manage GitHub issues and pull requests"), CATS) == "code_hosting"
    assert sample.server_slug("com.example.team/notion-sync") == "notion-sync"
