#!/usr/bin/env python3
"""Coder-1 reading view of one evidence packet: identity, source, ALL tools, README head.
Deliberately shows NO Tier-2 detector flag (DECISIONS 2026-11-21: coder 1 is blind to the detector).

    python3 -I coder1_view.py EVIDENCE_DIR ORDER [--readme N]
"""
import json
import sys
from pathlib import Path


def view(pkt: dict, readme_chars: int = 2500) -> str:
    src = pkt.get("source") or {}
    lines = [f"#{pkt['order']}  {pkt['name']}   [screen: {pkt.get('category')}]",
             f"title: {pkt.get('title')}", f"desc : {pkt.get('description')}",
             f"repo : {pkt.get('repository')}   pkgs: {[(p.get('type'), p.get('id')) for p in pkt.get('packages') or []]}",
             f"src  : {src.get('kind')} {src.get('id') or src.get('url')} {src.get('version') or src.get('commit') or ''}"
             f"  files={pkt.get('files_scanned')}  errors={pkt.get('fetch_errors')}",
             f"tools: {len(pkt.get('tools') or [])}"]
    tools = pkt.get("tools") or []
    width = 140 if len(tools) <= 80 else 70
    for t in tools:
        d = " ".join((t.get("description") or "").split())
        lines.append(f"  - {t['name']}: {d[:width]}")
    rh = pkt.get("readme_head") or ""
    if rh:
        lines.append(f"--- README head ({len(rh)} chars stored; showing {readme_chars}) ---")
        lines.append(rh[:readme_chars])
    return "\n".join(lines)


if __name__ == "__main__":
    ev, order = Path(sys.argv[1]), int(sys.argv[2])
    n = int(sys.argv[sys.argv.index("--readme") + 1]) if "--readme" in sys.argv else 2500
    print(view(json.loads((ev / f"{order:04d}.json").read_text()), n))
