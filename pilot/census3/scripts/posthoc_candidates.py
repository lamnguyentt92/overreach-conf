#!/usr/bin/env python3
"""Post hoc re-check, candidate selection (ideation/CENSUS3_POSTHOC_RECHECK.md). Standard library only.

    python3 -I scripts/posthoc_candidates.py OUT.jsonl

Scope: the units coder 1 coded MULTI, codable and decided, minus the 40 validation units.
P1 (axis 1 = NONE, tools_from = extracted): the packet's README or supplement names a tool identifier that is not
   among the extracted tools, or states a larger tool count, or every extracted tool comes from a bridge, example,
   test or docs path.
P2 (CRED = SHARED or PER_USER): the packet mentions the other credential mode (keyword match).
Mechanical only: no label is read beyond the fields named above, and no LLM label is read.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

C3 = Path(__file__).resolve().parents[1]
PACKETS = C3 / "coding" / "llm" / "packets"

TOOL_HEAD = re.compile(r"^### `([^`]+)`", re.M)
SRC = re.compile(r"<summary>source ([^<]+)</summary>")
TABLE_ID = re.compile(r"^\|\s*`([A-Za-z][A-Za-z0-9_.:-]{2,})`", re.M)
LIST_ID = re.compile(r"^\s*[-*]\s+`([A-Za-z][A-Za-z0-9_.:-]{2,})`", re.M)
COUNT = re.compile(r"\b(\d{1,4})\s+(?:MCP\s+)?tools\b", re.I)
SIDE_PATH = re.compile(r"(^|/)(agents?-bridges?|bridges?|examples?|samples?|demos?|tests?|__tests__|docs?)/", re.I)
PER_USER_HINT = re.compile(r"oauth|sign[ -]?in\b|log ?in\b|login\b|device[ -]code|auth login|`auth`|authorization header|"
                           r"per[- ]request|each user|own account|connect (?:your|their) own|token as (?:a )?(?:tool )?argument",
                           re.I)
SHARED_HINT = re.compile(r"\b[A-Z][A-Z0-9_]*(?:TOKEN|API_KEY|APIKEY|SECRET|PASSWORD|_PAT|_KEY)\b|refresh[_ ]token|"
                         r"service account|api key|access token in|personal access token", re.I)


def norm(s: str) -> str:
    return re.sub(r"[-_.:]", "", s).lower()


def sections(text: str) -> tuple[str, str]:
    """(tools section, README + supplement text)."""
    i = text.find("## Tools (")
    rest_at = min([j for j in (text.find("## Supplement"), text.find("## README")) if j != -1] or [len(text)])
    tools = text[i:rest_at] if i != -1 else ""
    return tools, text[rest_at:]


def p1(text: str) -> list[str]:
    tools, doc = sections(text)
    ext = TOOL_HEAD.findall(tools)
    have = {norm(t) for t in ext}
    why = []
    named = [t for t in TABLE_ID.findall(doc) + LIST_ID.findall(doc)
             if not t.isupper() and not t.startswith("-") and "/" not in t and norm(t) not in have]
    if named:
        why.append("README/supplement names tools not extracted: " + ", ".join(sorted(set(named))[:12]))
    counts = [int(n) for n in COUNT.findall(doc)]
    if counts and max(counts) > len(ext):
        why.append(f"README states {max(counts)} tools; {len(ext)} extracted")
    paths = SRC.findall(tools)
    if paths and all(SIDE_PATH.search(p) for p in paths):
        why.append("every extracted tool comes from a side path: " + paths[0][:80])
    return why


def p2(text: str, cred: str) -> list[str]:
    _, doc = sections(text)
    hint = PER_USER_HINT if cred == "SHARED" else SHARED_HINT
    hits = sorted({m.group(0).lower() for m in hint.finditer(doc)})
    return [f"mentions the other mode ({', '.join(hits[:8])})"] if hits else []


def main(argv=None) -> int:
    out = Path((sys.argv[1:] if argv is None else argv)[0])
    rows = [json.loads(l) for l in (C3 / "coding" / "coding.jsonl").open() if l.strip()]
    sample = {s["order"] for s in json.load((C3 / "validation" / "sample.json").open())["sample"]}
    scope = [r for r in rows if r.get("multi_user") == "MULTI" and r.get("codable") is True
             and r.get("axis1") not in (None, "UNCLEAR") and r["order"] not in sample]
    cands = []
    for r in scope:
        text = (PACKETS / f"{r['order']:04d}.md").read_text()
        if r["axis1"] == "NONE" and r.get("tools_from") == "extracted":
            w = p1(text)
            if w:
                cands.append({"order": r["order"], "unit": r["unit"], "pattern": "P1", "c1": r["axis1"], "why": w})
        if r.get("cred") in ("SHARED", "PER_USER"):
            w = p2(text, r["cred"])
            if w:
                cands.append({"order": r["order"], "unit": r["unit"], "pattern": "P2", "c1": r["cred"], "why": w})
    out.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cands))
    n1 = sum(c["pattern"] == "P1" for c in cands); n2 = len(cands) - n1
    print(f"scope {len(scope)} units; candidates P1 {n1}, P2 {n2} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
