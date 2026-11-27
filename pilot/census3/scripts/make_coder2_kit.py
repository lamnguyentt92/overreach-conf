#!/usr/bin/env python3
"""Build the blind coder-2 packets (CENSUS3_PLAN §6, coder-2 procedure). Standard library only.

    python3 -I make_coder2_kit.py

Reads validation/sample.json, the frozen evidence packets (evidence/NNNN.json), the label-free facts
(validation/facts_c2.md), the label-free supplements (validation/supplements/NNNN_*.md) and the backend
map below, and writes validation/packets/NNNN.md (to read) and NNNN.json (to test), plus an index.
It never reads census3/coding/: a packet carries evidence only, never a coder-1 label.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VAL = ROOT / "validation"
README_MAX = 40000
SNIPPET_MAX = 700

# Backend named in each sampled unit's evidence, and the facts_c2.md entries for that backend. The map is by
# backend only (every unit of a backend gets the same entries); units whose backend has no entry get none.
BACKEND = {
    1: ("Lific (self-hosted issue tracker)", ["Lific (self-hosted issue tracker)"]),
    16: ("GitLab", ["GitLab"]),
    27: ("Jira + Confluence (local mirror)", ["Jira (Cloud / Data Center)", "Confluence"]),
    32: ("Trello", ["Trello", "Trello, supplement (correction entry)"]),
    38: ("SharePoint (Microsoft Graph)", ["SharePoint (Microsoft Graph)"]),
    41: ("GitHub Actions", ["GitHub"]),
    73: ("Mattermost", ["Mattermost"]),
    74: ("Supabase / PostgreSQL", ["Generic SQL/NoSQL database servers", "PostgreSQL"]),
    84: ("GitHub", ["GitHub"]),
    87: ("Pipedrive", ["Pipedrive", "Pipedrive, supplement (emails)"]),
    107: ("BackEngine (hosted customer context)", []),
    113: ("Bitbucket Cloud", ["Bitbucket Cloud"]),
    114: ("Supabase platform (management API + Postgres)", ["Generic SQL/NoSQL database servers", "PostgreSQL"]),
    115: ("Microsoft 365 Outlook (Graph)", ["Exchange / Outlook mailboxes"]),
    116: ("Gmail", []),
    126: ("ClickHouse", ["Generic SQL/NoSQL database servers"]),
    135: ("GitHub Actions", ["GitHub"]),
    144: ("Microsoft 365 (Outlook, Teams via Graph)", ["Exchange / Outlook mailboxes", "Microsoft Teams",
                                                     "Microsoft Teams, supplement (channels)"]),
    181: ("Gmail", []),
    189: ("Zephyr Scale on Jira Server/DC", ["Jira (Cloud / Data Center)"]),
    193: ("cob-rag-engine (self-hosted RAG, tenants)", []),
    198: ("GitHub Gists", ["GitHub"]),
    209: ("Gmail / IMAP / JMAP", []),
    227: ("Inbox Zero (hosted; Gmail, Outlook)", []),
    233: ("MediaWiki", ["MediaWiki"]),
    236: ("ClawWork (hosted agent project management)", []),
    240: ("Google Docs", ["Google Drive"]),
    246: ("PostgreSQL / MySQL / SQLite", ["Generic SQL/NoSQL database servers", "PostgreSQL"]),
    252: ("GitHub", ["GitHub"]),
    254: ("Metabase", ["Metabase"]),
    261: ("ClickUp (via Pipeworx)", ["ClickUp"]),
    273: ("Jira Cloud", ["Jira (Cloud / Data Center)"]),
    275: ("Linear", ["Linear"]),
    288: ("mwe-mcp (self-hosted multi-user memory wiki)", []),
    295: ("Anytype (local API, shared spaces)", []),
    306: ("GitHub (one repository)", ["GitHub"]),
    318: ("Oracle, SQL Server, PostgreSQL, MySQL, SQLite, MongoDB, Qdrant",
          ["Generic SQL/NoSQL database servers", "PostgreSQL"]),
    330: ("MySQL / MariaDB", ["Generic SQL/NoSQL database servers"]),
    336: ("Google BigQuery", ["Generic SQL/NoSQL database servers"]),
    337: ("Redmine", ["Redmine"]),
}

# Notes for the reader on where each packet's tool list comes from (same wording for every label).
TOOL_SOURCE_NOTE = "The tool list below was extracted automatically from the package or repository source."
NO_TOOLS_NOTE = ("The extractor found no tools in the source; read the tool list from the README below and from "
                 "any supplement.")


def facts_index() -> dict[str, str]:
    text = (VAL / "facts_c2.md").read_text()
    out = {}
    for sec in re.split(r"(?m)^## ", text)[1:]:
        head, _, body = sec.partition("\n")
        out[head.strip()] = body.strip()
    return out


def packet(order: int, facts: dict[str, str], backend_facts: tuple[str, list[str]] | None = None) -> dict:
    ev = json.loads((ROOT / "evidence" / f"{order:04d}.json").read_text())
    backend, fact_heads = backend_facts if backend_facts is not None else BACKEND[order]
    missing = [h for h in fact_heads if h not in facts]
    if missing:
        raise KeyError(f"order {order}: no facts_c2 entry {missing}")
    tools = [{"name": t.get("name"), "description": (t.get("description") or "").strip(),
              "source": f"{t.get('file')}:{t.get('line')}",
              "snippet": (t.get("snippet") or "")[:SNIPPET_MAX]} for t in ev.get("tools", [])]
    supplements = [{"file": p.name, "text": p.read_text()}
                   for p in sorted((VAL / "supplements").glob(f"{order:04d}_*.md"))]
    return {"order": order, "unit": ev["unit"], "name": ev.get("name"), "title": ev.get("title"),
            "description": ev.get("description"), "category": ev.get("category"),
            "repository": ev.get("repository"), "packages": ev.get("packages"), "source": ev.get("source"),
            "backend": backend, "facts": [{"backend": h, "text": facts[h]} for h in fact_heads],
            "tools": tools, "supplements": supplements,
            "readme_head": (ev.get("readme_head") or "")[:README_MAX]}


def render(p: dict) -> str:
    src = p.get("source") or {}
    if isinstance(src, dict):
        src_line = " ".join(str(src.get(k)) for k in ("kind", "url", "commit") if src.get(k))
    else:
        src_line = str(src)
    pk = ", ".join(f"{x.get('type')} {x.get('id')} {x.get('version') or ''}".strip() for x in p.get("packages") or [])
    lines = [f"# Unit {p['order']} — {p['name']}", "",
             f"- **Title:** {p.get('title')}",
             f"- **Description:** {p.get('description')}",
             f"- **Screen category:** {p.get('category')}",
             f"- **Backend:** {p['backend']}",
             f"- **Repository:** {p.get('repository')}",
             f"- **Packages:** {pk or '(none)'}",
             f"- **Source read:** {src_line}", "",
             "## Backend facts (condition 3)", ""]
    if p["facts"]:
        for f in p["facts"]:
            lines += [f"**{f['backend']}.** {f['text']}", ""]
    else:
        lines += ["(No fact entry for this backend: judge condition 3 from the packet; if no per-object restriction "
                  "is documented, see reading note 4.)", ""]
    lines += [f"## Tools ({len(p['tools'])} extracted)", "",
              TOOL_SOURCE_NOTE if p["tools"] else NO_TOOLS_NOTE, ""]
    for t in p["tools"]:
        lines += [f"### `{t['name']}`", "", t["description"] or "(no description string)", "",
                  f"<details><summary>source {t['source']}</summary>", "", "```", t["snippet"], "```", "",
                  "</details>", ""]
    for s in p["supplements"]:
        lines += [f"## Supplement: {s['file']}", "", s["text"], ""]
    lines += ["## README (first part, as fetched)", "", "````text", p["readme_head"], "````", ""]
    return "\n".join(lines)


def main() -> int:
    sample = json.loads((VAL / "sample.json").read_text())
    facts = facts_index()
    out = VAL / "packets"
    out.mkdir(parents=True, exist_ok=True)
    index = ["# Coder-2 packets", "", f"{sample['k']} units drawn with seed {sample['seed']} "
             f"from {sample['population']}. Code them with `python3 -I scripts/coder2.py code`.", ""]
    for i, s in enumerate(sample["sample"], 1):
        p = packet(s["order"], facts)
        (out / f"{s['order']:04d}.json").write_text(json.dumps(p, indent=1, ensure_ascii=False) + "\n")
        (out / f"{s['order']:04d}.md").write_text(render(p))
        index.append(f"{i}. [Unit {s['order']} — {p['name']}]({s['order']:04d}.md)")
    (out / "README.md").write_text("\n".join(index) + "\n")
    print(f"wrote {len(sample['sample'])} packets to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
