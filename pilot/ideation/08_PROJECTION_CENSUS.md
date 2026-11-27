# Projection-tool census — results (tranche 1; method frozen in CENSUS2_METHOD.md)

Evaluation type: **desk research (document coding)**. It makes no (P) claim and measures no leak; it
characterises how widely the attack's *structural precondition* — a tool that resolves a primary
object into other, independently access-controlled backend objects — occurs across MCP servers.
Coding scheme frozen 2026-11-20 before coding (`CENSUS2_METHOD.md`). Quotes ≤15 words, one per source;
rest paraphrased. This is **tranche 1** (primary-sourced rows in hand); the frame is not yet
exhausted — UNCLEAR rows await schema retrieval. Extensible without changing the scheme.

## Coded rows (multi-user backends)
PROJ codes: REL = relationship/link between peer objects; CONTAIN = containment that can cross ACLs;
EXPAND = a single read that inlines a related object. CRED from `08_PDEP_CENSUS.md` where present.

| # | Server (backend) | Axis-1 | Projection tool(s) → related object | CRED (self-hosted / remote) | Source |
|---|---|---|---|---|---|
| 1 | gitea-mcp (Gitea) | PROJ-REL | `issue_read` methods `get_blocked_by`/`get_blocking` → blocker/blocked issue | SHARED (PAT) | testbed schema (1.13.0) |
| 2 | github-mcp-server (GitHub) | PROJ-REL | `get_sub_issues`; `issue_read` `get_sub_issues`; dependencies (blocked-by/blocking) → other issues | SHARED (PAT) | Docker Hub tool list; awesome-copilot skill ref |
| 3 | GitLab MCP (GitLab) | PROJ-REL | `list_issue_links`/`get_issue_link` → linked issues; `list_epic_issues`/epic links → issues/child epics | SHARED (PAT) | docs.gitlab.com; pkg.go.dev; glama |
| 4 | mcp-atlassian (Jira) | PROJ-REL+EXPAND | `jira_get_issue` "Epic links and relationship information"; `expand=subtasks,issuelinks`; `jira_list_issue_links` | SHARED (API token/PAT) / PER_USER (Rovo remote OAuth) | Docker Hub atlassian; sooperset docs |
| 5 | Linear MCP (Linear) | PROJ-REL+EXPAND | `list_issues` `include_relations` (blocks, dependencies), `include_children` (sub-issues); issue read inlines relations | SHARED (API key) / PER_USER (remote OAuth) | arcade.dev; stackone; workato |
| 6 | Slack MCP (Slack) | NONE | reads/posts in a channel the caller names; no primary-object relationship resolution | SHARED (stdio) | 08_PDEP_CENSUS |
| 7 | Postgres/DBHub MCP | NONE | caller writes the query/JOIN; no backend-resolved object relationship | SHARED (DSN) | 08_PDEP_CENSUS |
| 8 | Sentry MCP (Sentry) | NONE | an issue's events share the issue's ACL (not independently controlled) | SHARED (token) | 08_PDEP_CENSUS |
| 9 | Notion MCP (Notion) | PROJ-REL+CONTAIN | `retrieve_block_children`/`get-block-children` → child blocks/pages; `relation` properties → pages in another database | SHARED (internal integration token) / PER_USER (OAuth) | makenotion & suekou tool docs; Notion API |
| 10 | Confluence MCP (Confluence) | PROJ-CONTAIN | `confluence_get_page_children`/`get_page_hierarchy` → child pages (per-page restrictions distinct from the parent) | SHARED (API token/PAT) / PER_USER | sooperset & Workato tool docs; Atlassian ECO-1494 |
| 11 | Google Drive MCP (Drive) | PROJ-CONTAIN | `list_folder_items`/`drive_folder_children` → folder children (each file independently shareable) | PER_USER (OAuth) / SHARED (service account) | Workato, Arcade, StackOne tool docs |

Coded in **tranche 2** (2026-11-21) from their published tool schemas: Notion (row 9), Confluence
(row 10), Google Drive (row 11) — the three UNCLEAR rows of tranche 1, now primary-sourced. The frame is
still extensible (further multi-user MCP servers can be coded without changing the scheme); no row has
been removed or recoded.

## Proportions (Wilson 95% CI; descriptive, no threshold)
- Multi-user servers coded (PROJ or NONE), n = 11: **PROJ = 8/11 = 0.73, CI [0.43, 0.90]** (tranche 1+2).
- Within **issue / work-tracking** backends (rows 1–5), n = 5: **PROJ = 5/5 = 1.00, CI [0.57, 1.00]**.
- Within **docs / knowledge** backends (Notion, Confluence, Drive; rows 9–11), n = 3:
  **PROJ = 3/3 = 1.00, CI [0.44, 1.00]**.
- The category numbers are the load-bearing ones: every issue/work tracker AND every docs/knowledge
  backend coded exposes a projection-resolving tool (an issue link / dependency, a page or folder
  child, a relation property). The Gitea dependency read is one instance of a pattern that holds across
  two independent backend families, not a Gitea quirk. The all-backends number (wide CI) shows the
  pattern is common but **not universal** — chat, SQL and error-tracking servers have none, because
  their reads do not resolve a primary object into a *separately* access-controlled one.

## Relationship taxonomy observed (≥1 server each, with the tool that exposes it)
- **Dependencies / blocks** (REL): Gitea `get_blocked_by`/`get_blocking`; GitHub blocked-by/blocking;
  Linear `include_relations`.
- **Linked / related issues** (REL): GitLab `list_issue_links`; Jira `jira_list_issue_links`,
  `issuelinks` expand.
- **Sub-issues / parent-child** (REL/CONTAIN): GitHub `get_sub_issues`; Linear `include_children`;
  Jira `subtasks` expand.
- **Epic / initiative → issues** (CONTAIN that crosses projects): GitLab `list_epic_issues`, epic
  links; Jira Epic links.
- **Relation/assignee expansion** (EXPAND): Linear issue read inlines labels, assignee, relations;
  Jira single-call `expand=subtasks,issuelinks`.

## Honest scope and limits
- Coding is from tool catalogs and docs (surface that *can* project), not from testing each server;
  only the testbed backends (Gitea measured; Nextcloud control) are known to actually leak under a
  gateway. A PROJ code means "could cross a boundary if the gateway cannot see the projected object",
  which is exactly the condition the measured study demonstrates for Gitea.
- n is small and the frame is not exhausted; the 5/8 CI is wide. Tranche 2 (resolve UNCLEAR rows;
  extend the registry pass per the frame) will tighten it. Report tranche 1 as-is; do not merge
  categories to inflate n.
- Credential mode: the SHARED column is the P_dep-relevant deployment (`08_PDEP_CENSUS.md`); Jira and
  Linear also ship PER_USER remote servers, which are the safer deployment for those backends.
- This census supports a **breadth** statement ("projection tools are standard in issue/work
  trackers, and present across other multi-user backends") and bounds **prevalence**; it does not by
  itself establish that each additional backend leaks. That requires the measured protocol
  (`research-implementation` Stages 5–8) on at least one more backend — the GitLab CE / Plane plan.
