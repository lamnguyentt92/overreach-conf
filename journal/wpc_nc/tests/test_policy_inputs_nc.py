"""The Nextcloud blind agentgateway policy passes the frozen scan and the gate once the two documented
Nextcloud exemptions apply (`list` as a CEL type word; `request.method` as a logged, non-neutralised input)."""
import json
from pathlib import Path

from wpc import pdp as frozen_pdp
from wpc_nc import pdp as nc_pdp  # noqa: F401  (applies the `list` exemption)
from wpc_nc import derive_policies as dpol
from wpc_nc import policy_gate as pg

POL = Path(__file__).resolve().parents[1] / "policies"
VALS = {"JOURNAL_CALENDAR": "journal", "JOURNAL_TASK_LIST": "journal-tasks", "TEAM_CALENDAR": "team",
        "NC_MCP_URL": "http://127.0.0.1:8100/mcp"}


def _rendered(name):
    out = dpol.render_one(name, (POL / name).read_bytes(), VALS)
    return out.decode() if isinstance(out, bytes) else out


def test_list_is_a_cel_word_after_import():
    assert "list" in frozen_pdp._CEL_WORDS


def test_rendered_agentgateway_policy_passes_the_frozen_scan():
    r = frozen_pdp.policy_check("agentgateway", _rendered(dpol.AGW))
    assert r["ok"], r["reasons"]


def test_request_method_is_exempt_only_by_name():
    entry = json.loads((POL / pg.INPUTS_FILE).read_text())["policies"][dpol.AGW]
    assert "request.method" in entry["reads"]["cel"]
    assert pg._for_frozen_grammar("agentgateway", entry)["reads"]["cel"] == \
        [p for p in entry["reads"]["cel"] if p != "request.method"]
    bad = dict(entry, reads=dict(entry["reads"], cel=entry["reads"]["cel"] + ["request.headers"]))
    from wpc.stuga import policy_gate as spg
    assert spg.listed_inputs_problems("agentgateway", pg._for_frozen_grammar("agentgateway", bad))
