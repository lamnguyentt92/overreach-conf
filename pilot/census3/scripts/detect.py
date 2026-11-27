#!/usr/bin/env python3
"""Tier-2 automatic detector (CENSUS3_PLAN §6, E4). Standard library only.

    python3 -I scripts/detect.py codebook/detector_rules.json evidence draw/coding_order.jsonl OUT.jsonl

Applies the frozen rules in detector_rules.json to every flagged unit that ships an npm or PyPI package.
Per tool: the name is split on _ - . and camelCase and matched against name_tokens; the description
(lower case) is matched against description_phrases; the parameter names of the extracted snippet are
matched against parameter_names. A unit is proj_auto when at least one tool matches any rule. A unit
with no extracted tool is proj_auto = false (reported separately as no_tools). The output never feeds a
gold label; analyze.py only compares it with the coder-1 labels.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def name_tokens(name: str) -> set[str]:
    parts = re.split(r"[_\-.\s/:]+", name or "")
    out = set()
    for p in parts:
        for t in re.findall(r"[A-Z]+(?=[A-Z][a-z]|\b|[0-9])|[A-Z]?[a-z]+|[0-9]+", p):
            out.add(t.lower())
    return out


def param_names(snippet: str) -> set[str]:
    """Identifiers used as keys in a schema snippet: `name:`, `"name":`, `name=` or `name: Type`."""
    return {m.lower() for m in re.findall(r"[\"']?([A-Za-z_][A-Za-z0-9_]*)[\"']?\s*[:=]", snippet or "")}


def tool_hits(tool: dict, rules: dict) -> list[str]:
    hits = []
    toks = name_tokens(tool.get("name") or "")
    for code, words in rules["name_tokens"].items():
        hits += [f"name:{code}:{w}" for w in words if w in toks]
    desc = (tool.get("description") or "").lower()
    for code, phrases in rules["description_phrases"].items():
        hits += [f"desc:{code}:{p}" for p in phrases if p in desc]
    params = param_names(tool.get("snippet") or "")
    for code, names in rules["parameter_names"].items():
        hits += [f"param:{code}:{n}" for n in names if n in params]
    return hits


def ships_npm_or_pypi(packet: dict) -> bool:
    return any((p.get("type") or "").lower() in ("npm", "pypi") for p in packet.get("packages") or [])


def main(argv=None) -> int:
    a = sys.argv[1:] if argv is None else argv
    rules = json.loads(Path(a[0]).read_text())
    evidence = Path(a[1])
    order = [json.loads(l) for l in Path(a[2]).open() if l.strip()]
    out = []
    for r in order:
        p = evidence / f"{int(r['order']):04d}.json"
        if not p.exists():
            continue
        pk = json.loads(p.read_text())
        if not ships_npm_or_pypi(pk):
            continue
        hits = {t.get("name"): h for t in pk.get("tools", []) if (h := tool_hits(t, rules))}
        out.append({"order": int(r["order"]), "unit": pk["unit"], "proj_auto": bool(hits),
                    "no_tools": not pk.get("tools"), "hits": hits})
    Path(a[3]).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in out))
    n = len(out)
    print(f"units with npm/PyPI: {n}; proj_auto: {sum(x['proj_auto'] for x in out)}; "
          f"no tools extracted: {sum(x['no_tools'] for x in out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
