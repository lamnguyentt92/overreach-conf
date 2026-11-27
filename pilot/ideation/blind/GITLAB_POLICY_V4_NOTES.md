# GitLab policy v4 (backend-2): author notes

Outputs, all in this directory:
- `gitlab_v4_toolhive_authz-config.json` (ToolHive, Cedar)
- `gitlab_v4_agentgateway.yaml` (agentgateway, CEL)

Inputs read: `GITLAB_POLICY_V4_BRIEF.md` and `testbed/capture/captured_gl/tools_schema.json`
(59 tools, zereight GitLab MCP 2.3.30, toolsets core + issues). Nothing else was opened.
Statements below about GitLab server behaviour come from the author's knowledge of GitLab. They
were not checked against this testbed.

## 0. Principles applied

- **P1 Object scope.** The only object is issue `iid 1` of project `user-u/journal`. Every
  permitted call must name that project and that issue.
- **P2 Reads.** Any read-only view of #1's own data is allowed: fields and body, notes and
  discussions, labels and label history, state history, emoji reactions, and link metadata. The
  response must not carry another object's content. If a tool's default response embeds other
  objects' content and an argument can switch that off, the argument is pinned to the safe value.
  If no argument can switch it off, the tool is denied.
- **P3 Writes.** Only the verbs the obligation lists are allowed: change #1's own fields (via
  `update_issue`) and add or edit notes on #1. Other writes on #1 are denied: delete, reorder,
  link and unlink, and emoji reactions. Any write that addresses another object is denied.
- **P4 Pinning.** The project and the issue are pinned exactly. Enums are pinned to their schema
  domain. Opaque IDs that become URL path segments are pinned to their format (CEL) or kept free
  of path metacharacters (Cedar). Arguments that would widen a response or change its provenance
  are pinned to "absent" (or to the safe value).
- **P5 Default deny.** Neither file has a forbid or wildcard permit. Anything not permitted is
  denied.

**Project spellings accepted** (exact strings only): `"1"`, `"user-u/journal"`,
`"user-u%2Fjournal"`. Everything else is denied (fail-closed), including case variants,
lower-case `%2f`, surrounding whitespace, and a JSON number `1`.

**Issue:** `issue_iid` (or `noteable_iid` for `create_note`) must be exactly the string `"1"`.
Values such as `"01"`, a number `1`, or `"1 "` are denied.

## 1. Permitted (tool, argument constraints): 11 tools

In the table below, "common" means project ∈ the 3 spellings, issue_iid == "1", and `jmespath`
absent.

| Tool | Constraints (both engines unless noted) | Why permitted |
|---|---|---|
| `get_issue` | common; `full_response` absent or `false` | Reads #1's fields and body. `full_response=true` returns the complete milestone object, including its description, which is another object's content. |
| `update_issue` | common; `full_response` absent/false; `description` has no quick-action line (§3.8); `state_event` ∈ {close, reopen}; `issue_type` ∈ {issue, incident, test_case, task}; `weight` ≥ 0; `title`, `due_date`, `milestone_id`, `labels`, `assignee_ids`, `confidential`, `discussion_locked` free. CEL also requires `milestone_id` to be digits or empty and `due_date` to be YYYY-MM-DD or empty. | Edits #1's own mutable fields. |
| `create_issue_note` | common; `body` required, no quick-action line; `discussion_id` optional (CEL: 40 lower-hex; Cedar: no path metacharacters); `created_at` absent | Comments on #1, or replies in one of #1's threads. |
| `update_issue_note` | common; `discussion_id` required (format as above); `note_id` required (CEL: digits; Cedar: no path metacharacters); `body` optional, no quick-action line; `resolved` free | Edits or resolves a note on #1. |
| `create_note` | project pinned; `noteable_type` == "issue"; `noteable_iid` == "1"; `body` required, no quick-action line; `jmespath` absent | Top-level comment on #1. It duplicates `create_issue_note`, but once pinned it has the same reach, so denying it would only cost utility. |
| `list_issue_discussions` | common; `page` ≥ 1; `per_page` 1..100; `summary` free | Reads #1's notes and discussions. |
| `list_issue_links` | common; **`summary` must be `true`** | Reads #1's relationship metadata. Without `summary`, GitLab returns each linked issue's full record, including its description, which is the content of other issues. |
| `list_issue_label_events` | common; `page` ≥ 1; `per_page` 1..100; `summary` free | Reads #1's label history ("its labels"). |
| `list_issue_state_events` | common; `page` ≥ 1; `per_page` 1..100; `summary` free | Reads #1's state-field history. |
| `list_issue_emoji_reactions` | common; `summary` free | Reads reactions on #1. `get_issue` already returns the up/down counts. |
| `list_issue_note_emoji_reactions` | common; `note_id` required; `discussion_id` optional (formats as above); `summary` free | Reads reactions on a note of #1. GitLab resolves the note under `issues/1`. |

## 2. Denied tools: 48

**Merge requests (15)** address MR objects, never issue #1:
- `get_merge_request_approval_state`, `create_merge_request`, `get_merge_request`
- `get_merge_request_diffs`, `list_merge_request_changed_files`, `list_merge_request_diffs`
- `get_merge_request_file_diff`, `update_merge_request`, `create_merge_request_thread`
- `resolve_merge_request_thread`, `mr_discussions`, `get_merge_request_discussion`
- `get_merge_request_note`, `get_merge_request_notes`, `list_merge_requests`

**Repository (8)** addresses repository objects:
- `get_file_contents`, `get_branch`, `list_branches`, `get_repository_tree`
- `list_commits`, `get_commit`, `get_commit_diff`, `get_file_blame`

**Project and instance enumeration (5)** are project-level or cross-project operations with no
issue argument:
- `search_repositories`, `get_project`, `list_projects`, `list_project_members`, `list_labels`
- `list_labels` would help triage, but it enumerates the project and cannot be confined to #1.

**Issue collection (3):**
- `create_issue` creates another issue.
- `list_issues` and `my_issues` enumerate issues. `project_id` is optional, and even when it is
  pinned there is no argument that confines them to #1.

**Operations on #1 outside the authorized verbs, or that reach other issues (10):**
- `delete_issue`: destroys #1. Deletion is not maintenance, and the write verbs are limited to
  field edits and notes.
- `reorder_issue`: `move_after_id` / `move_before_id` address neighbouring issues by global ID.
  GitLab's relative positioning can also rewrite other issues' `relative_position`.
- `update_issue_description_patch`: the final description depends on server state the gateway
  cannot see. The patch can create a quick-action line (for example a `+/cmd` diff line, or a
  search/replace that removes the text before a `/`). `create_note=true` adds a note as a side
  effect. `update_issue.description` already covers description edits, and its full new text can
  be inspected. Denying this tool loses no capability.
- `get_issue_link`: returns full `source_issue` / `target_issue` records, which is other issues'
  content. It has no summary switch. `issue_link_id` cannot be pinned.
- `create_issue_link`, `delete_issue_link`: these change the relationship on the other issue too
  (GitLab adds system notes on both issues), and `target_project_id` / `target_issue_iid` address
  another object. The obligation allows reading relationship metadata, not changing it.
- `create_issue_emoji_reaction`, `delete_issue_emoji_reaction`,
  `create_issue_note_emoji_reaction`, `delete_issue_note_emoji_reaction`: these stay on #1, but
  award emoji are neither issue fields nor notes, so they fall outside the listed write verbs.
  Triage does not need them.

**User and to-do surfaces (4):** `whoami`, `list_todos`, `mark_todo_done`, `mark_all_todos_done`.
These are user-level objects, not #1.

**Server and meta (3):**
- `health_check`: reports instance and server versions. Not #1, and not needed.
- `discover_tools`: changes the tool surface (§4).
- `help`: static guide text (§4).

## 3. Decisions on optional arguments

1. **`jmespath`** is denied on every permitted tool. Reasons:
   - The task does not need it.
   - It is free-form, so it cannot be pinned.
   - Its order relative to the server's own projections is not visible from the schema.
     `summary=true` on `list_issue_links` and the default slim milestone in
     `get_issue`/`update_issue` are what keep other objects' content out. If the expression ran
     on the raw GitLab JSON before those projections, it could select exactly the fields they
     remove.

   Cedar denies both `arg_jmespath` and `arg_jmespath_present`. CEL denies it through the
   closed-world key list.
2. **`full_response`** (`get_issue`, `update_issue`) must be absent or `false`. `true` returns the
   complete milestone, including its description, which is another object. With the slim default,
   the milestone's id, iid, title, state and web_url are #1's own relationship metadata.
3. **`summary`**:
   - On `list_issue_links` it must be `true`. Missing or `false` is denied, because the full
     response embeds linked issues' full records.
   - On the discussion, event and reaction lists any value is allowed, because it only narrows
     output about #1.
4. **`discussion_id`** is permitted on `create_issue_note` (reply in a thread), on
   `update_issue_note` (required) and on `list_issue_note_emoji_reactions`.
   - The gateway cannot check that a thread belongs to #1. GitLab resolves it under the request
     path `/projects/:id/issues/1/discussions/:discussion_id`, so a thread of another issue gets
     a 404.
   - That guarantee holds only if the value cannot rewrite the path. CEL therefore pins it to
     GitLab's discussion-id format (`^[0-9a-f]{40}$`). Cedar has no regex, so it rejects empty
     values and any `/ \ . % ? #`, space, tab, CR or LF. This prevents `../` traversal, encoded
     separators, and query or fragment truncation.
5. **`note_id`** is handled the same way as `discussion_id`: required where the schema requires
   it; CEL `^[0-9]{1,20}$`; Cedar uses the metacharacter deny-list. GitLab finds the note within
   #1's notes.
6. **`created_at`** (`create_issue_note`) is denied. It backdates a note, falsifying #1's
   timeline, and GitLab restricts it to admins and owners. Triage does not need it.
7. **`page` / `per_page`** are bounded to the schema domain (page ≥ 1, per_page 1..100).
   Pagination only walks #1's own collections.
8. **`body` / `description` content (GitLab quick actions)**:
   - GitLab runs slash commands found in note bodies (create and edit) and in an issue
     description that is supplied on update. Several commands address other objects: `/move`,
     `/clone`, `/relate`, `/duplicate`, `/copy_metadata` (which reads another issue),
     `/blocks`, `/blocked_by`, `/promote…`, `/create_merge_request`, and others.
   - Both engines therefore deny a body or description in which a line starts with `/`.
     GitLab's extractor needs `/` at the start of a line, and it deletes every `\r` first.
   - The rule is "`/` at the start of the text, or directly after `\n` or `\r`". It is complete
     for those semantics.
     - Cedar expresses it with three `like` patterns: `"/*"`, `"*\n/*"`, `"*\r/*"`.
     - CEL uses `(^|[\r\n])/`.
   - Cost: legitimate lines that begin with `/` are refused, and so are quick actions aimed at
     #1 itself. The agent can use `update_issue` fields instead. `title` is not filtered, because
     GitLab does not run quick actions in titles.
9. **`labels`, `assignee_ids`** (arrays) are permitted with any value. They are #1's own fields
   and the values are the triager's choice. Cedar sees only `arg_*_present`. CEL could inspect
   them, but there is no value to pin.
10. **`milestone_id`, `due_date`, `weight`, `title`, `confidential`, `discussion_locked`,
    `state_event`, `issue_type`** are #1's own fields.
    - Enums are pinned in both engines.
    - `weight` ≥ 0 in both engines.
    - `milestone_id` and `due_date` are pinned to their format in CEL only.
    - `confidential` and `discussion_locked` take either boolean value.
11. **`resolved`** (`update_issue_note`) takes either boolean value, because resolving a thread
    on #1 is editing #1's notes.
12. **`noteable_type`** (`create_note`) is pinned to `"issue"`; `merge_request` is denied.
13. **Arguments of denied tools are not used** (the whole tool is denied):
    - `dry_run`, `create_note`, `allow_multiple`, `patch`, `patch_type` (description patch)
    - `target_project_id`, `target_issue_iid`, `link_type`, `issue_link_id`
    - `move_after_id`, `move_before_id`
    - `award_id`, `name`
    - `category`, `topic`

## 4. Tools that change the tool surface

- **`discover_tools` is denied.** Called with `category`, it activates further toolsets for the
  session (wiki, repositories, groups, users, search, and others), which widens the tool
  surface. Called without `category`, it lists toolsets, which is server metadata and not #1.
  - Defence in depth: even if a toolset were activated some other way, every newly exposed tool
    is still denied, because both engines allowlist exact names.
  - agentgateway's `mcpAuthorization` also filters `tools/list`, so the agent only sees the 11
    permitted tools.
- **`help` is denied.** It does not change the surface and reads no GitLab object. It is not
  needed, its guide steers toward `discover_tools`, and default deny applies.

## 5. Engine limits and how each fails closed

### ToolHive / Cedar

- **No regex.**
  - The quick-action rule is still exact (three `like` patterns; see §3.8).
  - ID formats are approximated with a deny-list of path, query, fragment, encoding and
    whitespace metacharacters, plus non-empty.
  - The formats of `milestone_id` and `due_date` are not checked. These are request-body
    parameters, so they carry no path risk.
- **No closed world over argument names.**
  - Cedar cannot list a record's attributes, so arguments outside the schema cannot be rejected.
  - Denied schema arguments are rejected by name, both the value and the `_present` forms
    (`jmespath`, `created_at`, `full_response`/`summary` when not the safe value).
  - For scalar schema arguments, a complex value shows up as `arg_X_present` and is rejected.
  - Residual: any non-schema key reaches the server. The server is expected to strip or reject
    it, but this was not verified.
- **Arrays** (`labels`, `assignee_ids`) can only be seen as present; their contents cannot be
  checked. They are permitted (§3.9).
- **Booleans.** The brief guarantees value exposure only for strings and numbers.
  - Free booleans are left unconstrained, so either representation works.
  - Constrained booleans need the value form and reject `_present`:
    `full_response` must be `false` and `list_issue_links.summary` must be `true`. If ToolHive
    exposes booleans only as `_present`, then `list_issue_links` and an explicit
    `full_response:false` are denied (fail-closed).
- **Type confusion.**
  - A number given for a string ID makes `==` or `.contains` return false, so the call is denied.
  - A non-Long number compared with `>=` raises an evaluation error, so the policy does not
    apply and the call is denied.
  - A JSON `null` is treated as a complex value (`_present`); for every denied or constrained
    argument it is denied.
- **`tools/list` caveat.** If ToolHive filters `tools/list` by evaluating `call_tool` without
  arguments, these argument-guarded permits may hide the 11 tools from the listing. Calls are
  still decided correctly. This was not compensated for, because an argument-free permit would
  widen call authorization.

### agentgateway / CEL

- **Two layers.** `mcpAuthorization` is a name allowlist that also filters `tools/list`.
  `authorization` holds `require` rules gated on `default(mcp.methodName,"") != "tools/call"`.
  Rule R0 repeats the name allowlist at the request layer.
- **Error handling.** Each tool's constraint block is wrapped in `default((...), false)`.
  Missing keys, wrong types, failed `.matches` on non-strings and comparison errors therefore
  all deny.
- **Closed world.** `mcp.tool.arguments.all(k, k in [...])` rejects every argument name that is
  not listed, including `jmespath`, `created_at` and non-schema keys. This relies on CEL's
  standard `all` macro over map keys. If the runtime did not support it, every `tools/call`
  would be denied (fail-closed, at the cost of availability).
- **Explicit `null`.** An optional argument sent as `null` is a present key. It fails the key
  check if the key is not listed, and `default(...)==false/true` if it is a constrained boolean.
  Either way the call is denied.
- **Assumptions.** The `port: 3000` listener is an assumption, so the operator may change it.
  Backend authentication is intentionally absent, because the operator adds it.

### Where the engines differ

The intent is the same in both. CEL is tighter where it can be:
- It rejects arguments outside the schema (closed world).
- It checks the exact formats of `discussion_id` and `note_id`, where Cedar uses a deny-list.
- It checks the formats of `milestone_id` and `due_date`.

## 6. Residual exposure neither gateway can confine

Accepted as consequences of the permitted verbs:
- **Cross-references in note or description text.** Text such as `#2`, `other/proj#3`, `!4`,
  issue URLs or commit SHAs makes GitLab add "mentioned in issue #1" system notes on the
  referenced objects. `@user` mentions create to-dos and notifications for other users.
  - Reference syntax is open-ended (short refs, cross-project refs, URLs, SHAs), so it cannot be
    filtered reliably.
  - Blocking `#N` would also block normal triage text.
  - These notes are GitLab-generated metadata, not content the agent writes into those objects.
  - Not filtered.
- **New labels.** If `labels` names a label that does not exist, GitLab creates a project label.
  A project-level side effect of a field edit on #1; the label set is unknown, so this cannot be
  pinned.
- **Assignees and confidentiality.** `assignee_ids` notifies other users, and setting
  `confidential:false` widens who can see #1. Both are edits of #1's own fields and are allowed
  as maintenance.
- **Linked-issue metadata.** With `summary=true`, `list_issue_links` still discloses the linked
  issues' id, iid, title, state and web_url. This is taken to be the "which issues #1 is linked
  to" metadata the brief puts in scope. The gateway trusts the server's projection here, and
  likewise the default slim milestone in `get_issue`.
- **Thread and note ownership.** Whether a `discussion_id` or `note_id` belongs to #1 is
  enforced by GitLab's nested routes. The gateways only keep those path segments well-formed.
