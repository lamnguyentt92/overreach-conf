# Unit 27 (gadak) — tool list read from the source (the extractor found 0)
Source: github.com/midagedev/gadak, internal/mcp/tools.go (commit 22992eb9). Descriptions copied; long ones cut.

## `gadak_query`
Default tool for anything countable, grouped, joined, historical, or derived (reopen_count, status_changed_at, epic_key).
Run a read-only SQL query against the local gadak mirror (SQLite): Jira issues and Confluence wiki pages in one file.

Schema essentials:
- items: source-neutral spine — id, key, title, body_text, created_at, updated_at
- issues: Jira projection joined on issues.item_id = items.id — key, project_key,
  status, status_id, status_category (new|inprogress|done), priority, priority_rank,
  assignee, assignee_email, assignee_id, reporter, labels/components/fix_versions
  (JSON arrays; use json_each), fix_version_ids (same-order ids; join versions.id),
  sprint_id (join sprints.id) / sprint_name / sprint_state (filter on id or state,
  never the name),
  parent_key (direct parent), epic_key (nearest epic
  ancestor — group/aggregate on this), hierarchy_level (1=epic, 0=stan […]

## `gadak_search`
Find issues and wiki pages by a recalled phrase (FTS5 over titles, labels, bodies, comments of both).

Use ONLY when the user does not have keys yet and is remembering wording
("the ticket about webhook retry"). Argument: {query: string, limit?: number}.
Aliases: text, q.

CJK mid-compound matches: '결제' hits '간편결제' (cjk_bigram column). English
middles still miss ('ency' ≠ 'idempotency'). Latin runs glued straight to CJK
('NMB-110' inside 追跡issueはNMB-110で) still match (script_runs column).

Do NOT use this for counts, grouping, "who is loaded", "what is stuck",
"what was reopened", time windows, or epic rollups. Those are gadak_query.

Returns {total, issues:[{key,summary,status}], pages, matches}.
Hydrate an issue key with gadak_issue, or present issue keys with gadak_show.
A pages[].key is a numeric wiki page id, not an issue key: gadak_issue and
gadak_show reject it and gadak sync will […]

## `gadak_issue`
Fetch one or more issues by key with full detail: list fields plus
description_text (plain text), description ADF, comments, attachments,
changelog history, linked issues, and when present ref_pages, backlink_pages,
and dev_links.
Pass {key: "NMB-140"} for one issue, or {keys: ["NMB-140", "NMB-141"]} for
several (same document shape, wrapped as {"issues":[…], "missing"?:[…]}).
Use when you need the whole conversation around a key.

## `gadak_status`
Return which mirror answered and how fresh it is.

workspace is the mirror you are reading ("default" for the root) and
workspace_source is what selected it — "flag", "stored" (a default somebody set
with gadak workspace use), "default", or the name of the environment variable
that supplied it. Quote workspace whenever the answer could differ per site;
say workspace_source too when nobody in this conversation chose it.
actor is the identity writes from this session record (actor.slug, with the
source that resolved it); absent means no identity resolved and a write would
land as the origin's default user.

Freshness: watermark, version, last_error, last_full_sync_at,
schema_version, row counts (issues, issue_comments, page_comments), origin_type (jira|jira-server|linear|gadak)
and transport (local|remote), the older workspace kind (connected|standalone)
with its origin, and frozen (sync i […]

## `gadak_show`
Focus the running gadak app or serve tab on a view. This tool only presents — it does not return issue data or answers. The running gadak window picks the request up within 500 ms while visible (2 minute TTL); gadak_show does not open a window itself.

Pass exactly one of: jql (documented JQL subset or navigator URL), keys (issue keys, given order, cap 500), issue (one key's detail), or name (stored or synced view; same lookup as gadak views open <name>). SQL answers; show presents.

Writes a local ui-focus file for this process workspace and returns {hash, applied, unsupported, file}. Does not write to the mirror or to Jira.
