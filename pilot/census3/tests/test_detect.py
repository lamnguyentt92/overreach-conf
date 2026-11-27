"""Tier-2 detector runner tests on synthetic tools (the rules themselves are frozen in codebook/)."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import detect  # noqa: E402

RULES = json.loads((ROOT / "codebook" / "detector_rules.json").read_text())

def test_name_split_on_separators_and_camel_case():
    assert detect.name_tokens("getIssueLinks") == {"get", "issue", "links"}
    assert detect.name_tokens("get_page_children") == {"get", "page", "children"}
    assert detect.name_tokens("list-sub.tasks") == {"list", "sub", "tasks"}

def test_rules_fire_on_name_description_and_parameters():
    assert detect.tool_hits({"name": "list_issue_links"}, RULES) == ["name:REL:links"]
    assert any(h.startswith("desc:CONTAIN") for h in detect.tool_hits({"name": "x", "description": "List the child pages"}, RULES))
    assert detect.tool_hits({"name": "get_issue", "snippet": "inputSchema: { key, expand: z.string() }"}, RULES) == ["param:EXPAND:expand"]
    assert detect.tool_hits({"name": "search_issues", "description": "Full-text search"}, RULES) == []

def test_population_is_npm_or_pypi_only():
    assert detect.ships_npm_or_pypi({"packages": [{"type": "npm"}]})
    assert not detect.ships_npm_or_pypi({"packages": [{"type": "oci"}, {"type": "mcpb"}]})
