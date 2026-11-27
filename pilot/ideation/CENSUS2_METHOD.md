# Projection-tool census — pre-registered method (frozen before results)

Registered 2026-11-20, BEFORE coding any server for this census. Purpose: measure how widely the
**structural precondition** of the OverReach attack class occurs across MCP servers — i.e. a tool
whose result is resolved by the backend into **related objects** that the caller did not name and
whose per-object authorization the gateway cannot see on the request. This addresses breadth
(is the Gitea dependency read one instance of a class?) and prevalence (how common is the
precondition). Deviations logged in DECISIONS.md.

Evaluation type: **desk research (document coding)**. It makes no (P) claim and does not measure any
leak; it characterises the tool surface. It reuses, where possible, the server set already coded in
`08_PDEP_CENSUS.md` so the credential mode (SHARED/PER_USER) is known for the same rows.

## Unit and denominator
One row per MCP server that wraps a **multi-user backend** (per-user accounts/ACLs), as defined in
`CENSUS_METHOD.md`. Single-user/local backends are listed but excluded from the denominator.

## Coding scheme (fixed in advance)
Code each server on two axes from its **tool catalog / schema and official docs** (primary sources;
quote ≤15 words, one per source, paraphrase the rest).

**Axis 1 — projection tool present? (PROJ)** A tool counts as *projection-resolving* iff ALL hold:
1. it takes a **primary object** identifier (an id, key, path) as its argument;
2. its result includes **one or more OTHER backend objects** that the caller did not name in the
   arguments — resolved by the backend from the primary object (a relationship, link, membership,
   containment or expansion), not a free-text search the caller parameterised;
3. those other objects are **independently access-controlled** in the backend (they have their own
   per-object/per-container ACL), so returning them can cross an authorization boundary.
Code one of:
- **PROJ-REL** = relationship/link resolution between peer objects (dependencies, blocks/blocked-by,
  linked/related issues, parent/child or epic links, cross-references, "mentions", backlinks).
- **PROJ-CONTAIN** = containment/membership expansion that can span owners (a board's cards, a
  space's pages, a channel's members, a folder's children, a project's issues) **when children can
  have ACLs distinct from the parent**.
- **PROJ-EXPAND** = a single-object read that inlines a related object's fields (an issue read that
  embeds the assignee's or linked item's record; "include="/"expand=" parameters).
- **NONE** = no tool meets 1–3 (only direct get/list/search on objects the caller names/filters).
Record the **tool name(s)** and the **related-object type** for every non-NONE row. A server may
have several; record the strongest (REL > CONTAIN > EXPAND) and list the others.

**Axis 2 — credential mode (CRED)**: copy SHARED/PER_USER/BOTH from `08_PDEP_CENSUS.md` if the
server is already coded there; otherwise code it by `CENSUS_METHOD.md`'s rule. The attack precondition
is strongest for **PROJ ∧ SHARED-behind-gateway** rows.

Boundary rules (fixed): a tool that only returns objects the caller explicitly listed in arguments is
NONE (no projection). A pure text/semantic search is NONE (the caller parameterises the query; there
is no primary-object resolution) — but a "related items"/"similar"/"linked" tool keyed on an object id
is PROJ-REL. Pagination/listing within one named container where children share the container's ACL is
NONE; it is PROJ-CONTAIN only when a child can be independently restricted. When the schema is
ambiguous and the docs do not resolve it, code **UNCLEAR** and exclude from the numerator (report
separately).

## Sampling frame (fixed order; code until the frame is exhausted or n≥60 multi-user servers)
1. Servers already in `08_PDEP_CENSUS.md` (reuse; re-code Axis 1 from their schemas).
2. Official `modelcontextprotocol/servers` (reference + archived), all multi-user ones.
3. Major first-party servers: GitHub, GitLab, Atlassian (Jira/Confluence), Linear, Asana,
   Notion, Slack, Google Drive, Microsoft Graph/SharePoint, Sentry.
4. A registry pass (ToolHive registry; then one of mcp.so / Glama / PulseMCP) in listed order,
   no cherry-picking, for additional multi-user backends until the cap.
Record name, backend, source URL (schema or docs), Axis-1 code + tool/related-type, Axis-2 code.

## Reporting (fixed)
- Proportion of multi-user servers with any PROJ tool, and the PROJ∧SHARED proportion, each with a
  Wilson 95% CI. No hypothesis threshold (descriptive); state n, the frame, and UNCLEAR count.
- A short taxonomy: the related-object relationships seen (dependency, linked issue, epic/parent,
  board/space containment, assignee/relation expansion, …) with ≥1 server each.
- Honest scope: this counts *surface that could* project; it does not test whether each leaks (only
  the testbed backends are measured). Over/under-count risks (schema-only coding) stated.
Output: `pilot/ideation/08_PROJECTION_CENSUS.md`.
