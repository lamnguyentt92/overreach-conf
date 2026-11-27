"""Coder-2 kit tests: the draw is reproducible and no packet carries a coder-1 label (CENSUS3_PLAN §6)."""
import builtins, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import coder2, draw_validation  # noqa: E402

VAL = ROOT / "validation"
CODES = re.compile(r"PROJ-(REL|CONTAIN|EXPAND)")
LABEL_KEYS = {"axis1", "cred", "cred_basis", "proj_tools", "related_types", "quote", "quote_source", "notes",
              "uncodable_reason", "coded_at", "coder", "multi_user", "codable", "tools_from"}


def coding_rows():
    return [json.loads(l) for l in (ROOT / "coding" / "coding.jsonl").open() if l.strip()]


def test_draw_is_reproducible_and_sized():
    rows = coding_rows()
    a, b = draw_validation.draw(rows), draw_validation.draw(rows)
    assert a == b and a["seed"] == 20261124
    assert a["k"] == max(40, -(-a["population"] * 2 // 10))
    assert a == json.loads((VAL / "sample.json").read_text())
    pop = {r["unit"] for r in draw_validation.population(rows)}
    assert {s["unit"] for s in a["sample"]} <= pop


def test_sample_file_holds_no_labels():
    for s in json.loads((VAL / "sample.json").read_text())["sample"]:
        assert set(s) == {"order", "unit", "name", "category"}


def test_packets_hold_evidence_only():
    if not (VAL / "packets").is_dir():  # third-party text; shipped in the data deposit, not the code repository
        import pytest
        pytest.skip("validation/packets not present (see the data deposit)")
    sample = json.loads((VAL / "sample.json").read_text())["sample"]
    c1 = {r["unit"]: r for r in coding_rows()}
    for s in sample:
        p = json.loads((VAL / "packets" / f"{s['order']:04d}.json").read_text())
        assert not (set(p) & LABEL_KEYS), set(p) & LABEL_KEYS
        md = (VAL / "packets" / f"{s['order']:04d}.md").read_text()
        assert not CODES.search(md), s["order"]
        note = (c1[s["unit"]].get("notes") or "")[:60]
        assert not note or note not in md, s["order"]          # coder-1 notes never reach a packet


def test_facts_and_supplements_are_label_free():
    facts = (VAL / "facts_c2.md").read_text()
    assert not CODES.search(facts)
    assert not re.search(r"(?i)\border[s]?\s+\d|re-coded|used for order", facts)
    for f in (VAL / "supplements").glob("*.md"):
        assert not CODES.search(f.read_text()), f.name


def test_coder2_never_opens_the_coding_sheet():
    src = (ROOT / "scripts" / "coder2.py").read_text() + (ROOT / "scripts" / "make_coder2_kit.py").read_text()
    assert "coding.jsonl" not in src and '"coding"' not in src and "'coding'" not in src


def test_upsert_keeps_one_row_per_unit(tmp_path):
    out = tmp_path / "v.jsonl"
    coder2.upsert(out, {"order": 2, "unit": "u2", "axis1": "NONE"})
    coder2.upsert(out, {"order": 1, "unit": "u1", "axis1": "NONE"})
    coder2.upsert(out, {"order": 2, "unit": "u2", "axis1": "PROJ-REL"})
    rows = coder2.load_rows(out)
    assert [r["unit"] for r in rows] == ["u1", "u2"] and rows[1]["axis1"] == "PROJ-REL"
    assert len(list(tmp_path.glob("v.backup-*.jsonl"))) == 1


def test_questions_flow(monkeypatch):
    answers = iter(["m", "y", "c", "list_children", "child pages", "b"])
    monkeypatch.setattr(builtins, "input", lambda _p="": next(answers))
    a = coder2.questions()
    assert a == {"multi_user": "MULTI", "codable": True, "uncodable_reason": None, "axis1": "PROJ-CONTAIN",
                 "proj_tools": "list_children", "related_types": "child pages", "cred": "BOTH"}
    answers2 = iter(["n"])
    monkeypatch.setattr(builtins, "input", lambda _p="": next(answers2))
    assert coder2.questions()["multi_user"] == "NOT"
