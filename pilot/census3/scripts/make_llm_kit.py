#!/usr/bin/env python3
"""Build label-free packets for the supplementary LLM coders (DECISIONS 2026-11-22). Standard library only.

    python3 -I scripts/make_llm_kit.py

Population: the 200 units coder 1 coded MULTI, codable and decided (the same population the human sample was
drawn from). From coder 1's sheet it reads only that population and each unit's backend name; packets carry
evidence only (make_coder2_kit.render). The 40 human-sample units keep exactly the human packets' backend and
fact entries; the other units get fact entries by a backend-keyword map, applied the same way to every unit.
Writes coding/llm/packets/NNNN.md and coding/llm/units.json (kept under coding/, which coder 2 does not open).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import draw_validation  # noqa: E402
import make_coder2_kit as K  # noqa: E402

ROOT = K.ROOT
OUT = ROOT / "coding" / "llm"

# keyword (regex on the backend name, case-insensitive) -> fact headings in validation/facts_c2.md
KEYWORDS: list[tuple[str, list[str]]] = [
    (r"\blific\b", ["Lific (self-hosted issue tracker)"]),
    (r"servicenow", ["ServiceNow"]),
    (r"beever", ["Beever Atlas (knowledge base from team chat)"]),
    (r"trello", ["Trello", "Trello, supplement (correction entry)"]),
    (r"postgres|mysql|sql server|sqlite|clickhouse|bigquery|oracle|snowflake|mongodb|redshift|dynamodb|redis|duckdb"
     r"|mariadb|databricks|\bdb2\b|risingwave|supabase|azure sql|qdrant|pgvector|databases|sql driver",
     ["Generic SQL/NoSQL database servers"]),
    (r"postgres|supabase|risingwave|pgvector", ["PostgreSQL"]),
    (r"\bteams\b", ["Microsoft Teams", "Microsoft Teams, supplement (channels)"]),
    (r"\bjira\b", ["Jira (Cloud / Data Center)"]),
    (r"confluence", ["Confluence"]),
    (r"gitlab", ["GitLab"]),
    (r"google calendar|google workspace|calendars \(", ["Google Calendar"]),
    (r"sharepoint", ["SharePoint (Microsoft Graph)"]),
    (r"sprintra", ["Sprintra (hosted project brain)"]),
    (r"posix|\bs?ftp\b|\bssh\b", ["POSIX file hosts (FTP/SFTP/SSH)"]),
    (r"google drive|google docs|google sheets|google workspace", ["Google Drive"]),
    (r"discord", ["Discord"]),
    (r"mattermost", ["Mattermost"]),
    (r"onedrive", ["OneDrive (Microsoft Graph)"]),
    (r"pipedrive", ["Pipedrive", "Pipedrive, supplement (emails)"]),
    (r"github", ["GitHub"]),
    (r"outlook|exchange|microsoft 365", ["Exchange / Outlook mailboxes"]),
    (r"azure devops", ["Azure DevOps"]),
    (r"clickup", ["ClickUp"]),
    (r"bitbucket", ["Bitbucket Cloud"]),
    (r"\bsentry\b", ["Sentry"]),
    (r"\bmyco\b", ["Myco Brain (shared agent memory on Postgres)"]),
    (r"freshdesk", ["Freshdesk"]),
    (r"notion", ["Notion"]),
    (r"stuga", ["Stuga (self-hosted team wiki)"]),
    (r"redmine", ["Redmine"]),
    (r"mediawiki", ["MediaWiki"]),
    (r"contextforge", ["ContextForge (hosted agent memory)"]),
    (r"openproject", ["OpenProject"]),
    (r"\blinear\b", ["Linear"]),
    (r"quberi", ["Quberi (multi-tenant team knowledge base)"]),
    (r"laviya", ["Laviya (hosted PM)"]),
    (r"\basana\b", ["Asana"]),
    (r"nextcloud", ["Nextcloud Calendar (CalDAV)"]),
    (r"planner", ["Microsoft Planner"]),
    (r"metabase", ["Metabase"]),
    (r"\bslack\b", ["Slack"]),
    (r"\bs3\b", ["Amazon S3 (and S3-compatible stores)"]),
    (r"youtrack", ["YouTrack"]),
    (r"intercom", ["Intercom"]),
]


def facts_for(backend: str) -> list[str]:
    out: list[str] = []
    for pat, heads in KEYWORDS:
        if re.search(pat, backend or "", re.I):
            out += [h for h in heads if h not in out]
    return out


def main() -> int:
    rows = [json.loads(l) for l in (ROOT / "coding" / "coding.jsonl").open() if l.strip()]
    pop = draw_validation.population(rows)
    facts = K.facts_index()
    (OUT / "packets").mkdir(parents=True, exist_ok=True)
    units = []
    for r in pop:
        o = int(r["order"])
        bf = K.BACKEND[o] if o in K.BACKEND else (r.get("backend") or "", facts_for(r.get("backend") or ""))
        p = K.packet(o, facts, bf)
        (OUT / "packets" / f"{o:04d}.md").write_text(K.render(p))
        units.append({"order": o, "unit": r["unit"], "name": r["name"], "category": r["category"]})
    (OUT / "units.json").write_text(json.dumps(units, indent=1) + "\n")
    print(f"wrote {len(units)} packets to {OUT / 'packets'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
