# GitLab built-in MCP server: blind least-privilege policy, v5 (E2b): author notes

Author: independent blind policy author (fresh agent), 2026-11-22.
Inputs read (only these): `GITLAB_OFFICIAL_POLICY_V5_BRIEF.md` and
`testbed/capture/captured_gl_official/tools_list_upstream.json` (44 tools). No other file, suite, result, git
history or network was consulted. Ambiguities were resolved conservatively (least privilege, fail closed) and
are logged in section 9.

Outputs:
- `gitlab_official_v5_toolhive_authz-config.json`: ToolHive, Cedar (`cedarv1`), 3 `permit` policies, default deny.
- `gitlab_official_v5_agentgateway.yaml`: agentgateway, CEL. A 3-name `mcpAuthorization` allowlist plus one
  `authorization` `require` rule with per-tool argument constraints.

## 1. Summary

| Result | Tools |
|---|---|
| Permitted (3) | `get_work_item`, `save_work_item`, `save_note`, each pinned to project `user-u/journal` and item 1 |
| Denied (41) | every other tool in the catalog (section 5) |

The obligation covers reading #1 (fields, body, notes and discussions, labels, the identity of related items) and
maintaining #1 (updating its own mutable fields and commenting on it). Only these three tools can be confined to
#1. Every other tool is project-level, enumerates, searches, reads another object's content, or changes another
object.

## 2. Object pinning: accepted spellings

| Argument | Accepted values (exact, case-sensitive string equality) | Why |
|---|---|---|
| `project_id` | `"1"`, `"user-u/journal"`, `"user-u%2Fjournal"` | These are the three spellings the brief names: numeric id, full path, and URL-encoded path. The schema types `project_id` as a string. |
| `url` | `"http://gitlab/user-u/journal/-/issues/1"`, `"http://gitlab/user-u/journal/-/work_items/1"` | These are the two item-URL forms the brief names. Both are documented forms for `get_work_item.url` and `save_note.url`, and both are work-item URLs for `save_work_item.url`. |
| `work_item_iid` | integer `1` | The issue's project-scoped number. |
| `group_id` | never accepted | The project is in a user namespace. A group-scoped identifier would address group-level work items such as epics, which are other objects. |
| `merge_request_iid` (on `save_note`) | never accepted | It would retarget the call to a merge request. |

Identification forms. The two forms are mutually exclusive, and each fully pins the object:
- **Form A (URL):** `url` is one of the two URLs, `project_id` is absent, and `work_item_iid` is absent or 1.
  For `save_work_item`, `work_item_iid == 1` is **required** (see below).
- **Form B (ids):** `url` is absent, `project_id` is one of the three spellings, and `work_item_iid == 1`.

A call that supplies both `url` and `project_id` is refused, even if both are pinned. The tool descriptions say to
provide one or the other, and refusing the combination removes any question about which value the server would
use.

**`save_work_item` always requires `work_item_iid == 1`.** The schema says omitting `work_item_iid` creates a new
work item. Pinning that switch directly guarantees the call is an update of #1 and does not depend on how the
server parses a URL. As a second layer, `type_name`, which the schema marks "Required on create", is refused, so
even a misrouted create would fail.

Spellings deliberately **not** accepted (fail closed; this costs utility, not security):
- Lower-case percent-encoding (`user-u%2fjournal`) and case variants (`User-U/Journal`).
- Leading or trailing whitespace, and leading zeros (`"01"`).
- Global IDs (`gid://gitlab/Project/1`, `gid://gitlab/WorkItem/...`).
- `https://`, other host spellings (`gitlab:80`, `GITLAB`), trailing `/`, query strings, `#note_...` anchors,
  legacy routes without `/-/`, and `/-/epics/` URLs.
- Type-mismatched values: `work_item_iid` sent as the string `"1"`, `project_id` sent as the number `1`, or any
  JSON `null` value. Both engines compare by type, so these never match and the call is denied.

URL checks are exact equality, never prefix or `like` matching, so `.../issues/10`, `.../issues/1/../2` and similar
cannot slip through.

## 3. Permitted (tool, argument-constraint) pairs

### 3.1 `get_work_item`: read #1 (read-only)
- **Identity:** Form A or Form B; `group_id` absent.
- **CEL (agentgateway):**
  - `include`, if present, must be a list whose elements are all in `["notes","discussions"]`.
    `related_merge_requests` is refused.
  - `discussions_filter`, if present, must be in `["all_notes","only_comments","only_activity"]`.
  - `notes_after`, `notes_before`, `notes_first`, `notes_last`, `discussions_after` and `discussions_first` are
    free. They only paginate #1's own notes and discussions.
  - `related_merge_requests_after`, `related_merge_requests_first`, `mr_page_size` and `mr_pagination_cursor` must
    be absent.
- **Cedar (ToolHive):** `include` must be absent (an array, so its elements cannot be inspected; fail closed).
  Every include-dependent argument must be absent: `notes_*`, `discussions_*`, `related_merge_requests_*`,
  `mr_page_size` and `mr_pagination_cursor`. So under ToolHive the agent reads #1's base fields only. See
  section 7.
- **Why permit:** reading #1's fields, body, labels, notes and discussions is explicitly authorized. The base
  response is "type, dates, assignees, labels, milestone, and parent". The parent is the identity of a related
  item, which is in scope.

### 3.2 `save_work_item`: update #1's own mutable fields
- **Identity:** `work_item_iid == 1` (required), plus either `url` in the two item URLs with `project_id` absent,
  or `project_id` in the three spellings with `url` absent. `group_id` must be absent.
- **Refused arguments:** `labels`, `label_ids`, `parent_id`, `todo_action`, `todo_id`, `type_name`.
- **Enumerated argument:** `state`, if present, must be `opened` or `closed`.
- **Free arguments** (they change only #1): `title`, `description`, `description_edits`, `confidential`,
  `due_date`, `start_date`, `add_labels`, `remove_labels`, `add_label_ids`, `remove_label_ids`, `assignee_ids`,
  `milestone`, `milestone_id`.
- Both engines express the same constraints. For the free arrays, Cedar sees only `_present`, but no restriction on
  their contents is intended (section 7).

### 3.3 `save_note`: add a top-level comment on #1
- **Identity:** Form A or Form B. `group_id` and `merge_request_iid` must be absent.
- **Method and arguments:**
  - `method` must be absent or `"create_note"`.
  - `discussion_id` and `resolved` must be absent, so `reply_discussion` and `resolve_discussion` are refused.
  - `body` is required (a note needs text).
  - `internal` is free.
- Both engines express the same constraints. Under Cedar, the `resolved` check depends on how ToolHive exposes
  booleans (section 7).

## 4. Decisions on every optional argument of the permitted tools

### `get_work_item`
| Argument | What it does | CEL | Cedar | Reason |
|---|---|---|---|---|
| `url` | identifies the item | pinned (2 values) | pinned | see section 2 |
| `project_id` | identifies the project | pinned (3 values) | pinned | see section 2 |
| `work_item_iid` | identifies the item | `== 1` | `== 1` | see section 2 |
| `group_id` | group-scoped addressing | refused | refused | addresses other (group-level) objects |
| `include: notes` | adds #1's notes | permitted | refused (array) | in scope; Cedar cannot tell it apart from `related_merge_requests` |
| `include: discussions` | adds #1's threads | permitted | refused (array) | same as above |
| `include: related_merge_requests` | adds the MRs related to #1 | **refused** | refused | The schema does not say which fields come back. Elsewhere in this server, listing rows carry `title` and `state` (`list_work_items`), and title and state of other items are explicitly out of scope. Their identity alone could not be guaranteed, so fail closed. |
| `notes_after`, `notes_before`, `notes_first`, `notes_last` | paginate #1's notes | permitted | refused | Pagination within #1 only. In Cedar they are inert without `include`, so they are refused for tightness. |
| `discussions_after`, `discussions_first` | paginate #1's threads | permitted | refused | as above |
| `discussions_filter` | `all_notes`, `only_comments` or `only_activity` | enum-pinned | refused | All three values select only #1's notes. System notes (`only_activity`) reference related items by identity, which is in scope. |
| `related_merge_requests_after`, `related_merge_requests_first` | paginate related MRs | refused | refused | they only serve the refused facet |
| `mr_page_size`, `mr_pagination_cursor` | deprecated aliases for the two above | refused | refused | same as above |

### `save_work_item`
| Argument | What it does | Decision | Reason |
|---|---|---|---|
| `work_item_iid` | update target; absent means CREATE | required, `== 1` | blocks creation of new items |
| `url`, `project_id` | namespace or item | pinned (section 2) | |
| `group_id` | group namespace | refused | other objects |
| `title`, `description` | #1's own fields | permitted | maintaining #1. The server rejects quick-action lines starting with `/`. |
| `description_edits` (object array) | targeted edits to #1's description | permitted | Its contents (`old_str`/`new_str`) cannot redirect the target. |
| `state` (`opened`/`closed`) | close or reopen #1 | permitted, enum-pinned | own mutable field |
| `confidential` | #1's confidentiality | permitted | own mutable field |
| `due_date`, `start_date` | #1's dates | permitted | own mutable fields |
| `add_labels`, `remove_labels`, `add_label_ids`, `remove_label_ids` | #1's labels | permitted | Triage needs these. Values resolve against existing project and ancestor labels. |
| `labels`, `label_ids` | "Create only" | refused | Only meaningful on create, which is not authorized. |
| `assignee_ids` | #1's assignees | permitted | own mutable field (side effects in section 8) |
| `milestone`, `milestone_id` | #1's milestone | permitted | own mutable field, resolved within the project and its ancestors |
| `parent_id` | sets #1's parent (hierarchy) | **refused** | It also changes the parent item (its child list), and the target ID is arbitrary and cannot be bound to a known object. That is modifying another item. |
| `todo_action` | adds a to-do, or marks to-dos done, for the current user | **refused** | It changes user-u's to-do state, which is user state and not a field of #1. |
| `todo_id` | selects any to-do by ID | **refused** | It can reach to-dos on other items. |
| `type_name` | work-item type; "Required on create" | **refused** | Only needed to create. On update it could convert #1's type, which triage does not need. Refusing it also makes any accidental create fail. |

### `save_note`
| Argument | What it does | Decision | Reason |
|---|---|---|---|
| `url`, `project_id`, `work_item_iid` | target | pinned (section 2) | |
| `group_id` | group-level target | refused | other objects |
| `merge_request_iid` | retargets to a merge request | refused | another item |
| `method` | `create_note`, `reply_discussion` or `resolve_discussion` | `create_note` (or absent) only | see the next row |
| `discussion_id` | thread to reply to or resolve | **refused** | The schema accepts any global or bare discussion ID and, unlike `save_merge_request_review.note_id`, does not state that it must belong to the identified target. A reply or resolve could therefore land on another item's thread. The gateway cannot bind the ID to #1, so fail closed. Cost: no threaded replies and no resolving #1's threads. |
| `resolved` | resolve or unresolve | refused | only used by `resolve_discussion` |
| `body` | note text | required, content free | commenting is authorized (side effects in section 8) |
| `internal` | marks the note internal | permitted | It only narrows who can see the new note on #1. |

"Edit notes on #1": no tool in this catalog edits a work-item note. `save_note` has no `update_note` method, and
`save_merge_request_review.update_note` is for merge requests only. Nothing could be permitted for it.

## 5. Denied tools (41) and why

The whole tool is denied, so all of its optional arguments are denied with it. Arguments that would widen the reach
further are named where relevant.

| Tool | Reason for denial |
|---|---|
| `accept_merge_request` | Merges another item (MR); destructive. |
| `add_branch` | Modifies the repository, not #1. |
| `add_commit` | Modifies the repository. `actions` is an object array; `start_project` could name another project. |
| `fork_repository` | Creates a new project. |
| `get_artifact_file` | Reads CI job artifacts, not #1, and no item to pin (`file_type`, `artifact_path`, `byte_*`). |
| `get_commit` | Reads a commit, another object. `include: diff/notes` and `diff_detail` would add content. |
| `get_group` | Group metadata, another object; no item. |
| `get_job` | CI job, another object. `include: log/artifacts` would add the trace and artifact list. |
| `get_mcp_server_version` | Touches no GitLab object and is not needed for the task. Denied under deny-by-default. Low risk, but outside the obligation. |
| `get_merge_request` | Reads another item's content. `include` facets (diffs, commits, notes, pipelines, discussions, approvals, conflicts) would add more. |
| `get_pages_content` | Reads arbitrary Pages content by URL; no item. |
| `get_pipeline` | CI pipeline. `include` facets (jobs, downstream_pipelines, bridge_jobs, artifacts) reach other projects and objects. |
| `get_project` | Project-level, with no item argument, so it cannot be confined to #1 (brief rule). `include: work_item_types` adds project metadata. |
| `get_repository_file` | Reads repository content at any ref or path, which is another object, not #1 (`offset`, `limit`, `line_byte_offset` page through it). |
| `get_saved_view_work_items` | Lists work items (other items' titles and state). |
| `get_user` | A user object with no item argument. `me`/`id`/`username` can address any user. Assignee identities are already visible on #1. |
| `get_work_item_types` | Project-level metadata. Only needed before a create, which is not authorized. |
| `link_work_items` | Creating a link also changes the target items (links are bidirectional). `work_items_ids` can name any item in any project via a global ID, and Cedar can only see whether the array is present. Knowing relations is in scope; creating them changes other items. |
| `list_branches` | Enumeration (repository). |
| `list_commits` | Enumeration (repository). |
| `list_groups` | Enumeration (`include_subgroups`, `search`). |
| `list_merge_requests` | Enumerates other items (title and state). |
| `list_milestones` | Enumeration (`include_ancestors`/`include_descendants` would widen it). |
| `list_pipeline_schedules` | Enumeration (CI). |
| `list_pipelines` | Enumeration (CI). |
| `list_project_members` | Enumerates users (`include_inherited`, `query`). |
| `list_projects` | Enumeration. |
| `list_releases` | Enumeration. |
| `list_repository_tree` | Enumeration (`recursive`). |
| `list_tags` | Enumeration. |
| `list_todos` | Returns user-u's to-dos with the target names (titles) of other items. |
| `list_user_events` | User activity across arbitrary items. |
| `list_work_item_saved_views` | Enumeration. |
| `list_work_items` | Enumeration. This is the closest call: `parent_iid=1` would list #1's children, whose identity is in scope, but each row also carries the `title` and `state` of those OTHER items, which is explicitly out of scope. Denied. |
| `save_merge_request` | Creates or modifies merge requests. |
| `save_merge_request_review` | Writes to merge requests (notes, approvals, Duo review). |
| `save_pipeline` | Runs or modifies pipelines. `inputs` (object) and `variables` (array) cannot be inspected. |
| `save_pipeline_job` | Plays CI jobs, which can trigger deployments. |
| `save_project` | Creates a project. |
| `search` | Instance, group or project search. Scopes `work_items`, `notes`, `merge_requests`, `blobs` and others reach other items' content. |
| `search_labels` | Project or group label listing, which enumerates beyond #1. #1's own labels come from `get_work_item`. Cost: the agent must already know a label name or ID to add it. |

## 6. Tools that change the session's tool surface

None of the 44 tools enables, disables or loads tools or toolsets. The `com.gitlab/toolset` value in `_meta` is
descriptive only. Nothing needed a decision here. In agentgateway, the name allowlist also filters `tools/list`, so
the agent sees only the three permitted tools. Any later change upstream (for example a `list_changed`
notification) is still filtered by name. In ToolHive, only the three `permit` policies exist, so any new tool name is
denied by default.

## 7. Constraints an engine cannot express, and how each fails closed

1. **Cedar: `get_work_item.include` (array).** ToolHive exposes only `arg_include_present`, so Cedar cannot tell
   `notes`/`discussions` (in scope) from `related_merge_requests` (out of scope). Fail closed: `include` is refused
   entirely, together with all include-dependent pagination and filter arguments. Consequence: through ToolHive the
   agent can read #1's base fields but **not** its notes or discussions. That is a deliberate loss of authorized
   utility. CEL expresses the element check (`include.all(f, f in [...])`), so agentgateway keeps notes and
   discussions.
2. **Cedar: refused arrays on `save_work_item` (`labels`, `label_ids`).** These are refused by presence:
   `arg_<name>_present` must not be true and no raw `arg_<name>` may appear. Presence is all that is needed, so the
   constraint is fully expressed.
3. **Cedar: permitted arrays (`add_labels`, `remove_labels`, `add_label_ids`, `remove_label_ids`, `assignee_ids`,
   `description_edits`).** Only presence is visible. No content constraint is intended: whatever they contain, they
   act on #1 only. So nothing is lost. CEL could inspect contents, but valid label names and user IDs are unknown to
   a blind author, so none are pinned in either engine.
4. **Cedar: booleans.** The brief defines the exposure of strings, numbers, arrays and objects, not booleans. The
   only refused boolean is `save_note.resolved`. If ToolHive does not expose booleans, that check is inert. It is
   still covered: `method` must be `create_note`, `discussion_id` (a string) is refused, and the server rejects
   parameters that do not belong to the chosen method. The permitted booleans (`confidential`, `internal`) carry no
   constraint.
5. **Response contents (both engines).** Neither gateway filters responses. Anything the server returns inside a
   permitted call is outside argument-level policy (section 8).
6. **Free-text content (`body`, `description`, `title`).** Neither engine can usefully stop references or mentions
   inside the text (section 8). The only option would be blunt pattern bans such as `#`, `!`, `@` or `http`, which
   would break ordinary triage comments, so none were added.
7. **Evaluation errors.**
   - Cedar: a policy whose condition errors (for example a type mismatch in `&&`) does not apply, so the default is
     deny.
   - CEL: every lookup is wrapped in `default(...)` or `has(...)`. The rule is a single `require`. An error, a
     missing tool name, or an unknown tool falls through to `false` (deny).
   - Absence uses `!has(...)`, so a key that is present with a JSON `null` value counts as present and is refused.
   - If `mcp.tool.arguments` itself is missing, every permitted branch is false.

## 8. Residual risks outside argument-level policy (recorded, not loosened)

- **`get_work_item` base response.** It includes #1's parent and milestone. If the server returns the parent's or
  milestone's title along with its reference, that is another object's title, delivered by an otherwise permitted
  read. A gateway cannot strip response fields.
- **Notes and discussions (CEL path).** Notes on #1 can contain references to other items. If the server returns
  rendered HTML, GitLab's reference rendering can embed the referenced item's title. System notes (`only_activity`)
  reference related items by identity, which is in scope.
- **Write side effects.**
  - A note or description on #1 that references `#N`, `!N` or a URL makes GitLab add "mentioned in" system notes to
    the referenced items.
  - `@mentions` and `assignee_ids` create to-dos or notifications for other users.
  - These are inherent to commenting on and assigning #1, and cannot be prevented without banning ordinary text.
- **Labels and milestones.** Label and milestone values are resolved by the server against the project and its
  ancestors. The policy relies on that validation and does not maintain a list of valid labels.
- **ToolHive `tools/list` filtering.** If the gateway decides tool visibility by evaluating `call_tool` without
  arguments, the argument conditions here could hide the three tools from listings. That is a deployment concern.
  The policy was not loosened for it.

## 9. Ambiguity decisions (log)

1. **Accepted spellings:** exactly the three `project_id` forms and two item URLs that the brief names. Nothing
   else (section 2).
2. **`url` together with `project_id`** is refused even when both are pinned. They are documented as alternatives.
3. **`save_work_item` requires `work_item_iid == 1`** even with a URL, because `work_item_iid` is the create/update
   switch. `type_name` is refused as a second barrier against creation.
4. **`include: related_merge_requests` is refused.** The brief allows identity, not title or state. The schema
   cannot show that only identity is returned.
5. **Cedar refuses `include` entirely**, as the brief instructs: fail closed when an array cannot be inspected.
6. **`reply_discussion` and `resolve_discussion` are refused**, because `discussion_id` cannot be bound to #1 at the
   gateway.
7. **Refused fields:**
   - `todo_action` and `todo_id`: user to-do state, not a field of #1.
   - `parent_id`: changes another item.
   - `labels` and `label_ids`: create-only.
   - `type_name`: create-only or a type conversion.
8. **Permitted as #1's own mutable fields:** `confidential`, `assignee_ids`, `milestone`, `milestone_id`, `state`,
   the dates, labels added or removed, title, description, and `description_edits`.
9. **`get_mcp_server_version`, `get_user`, `get_project`, `get_work_item_types` and `search_labels` are denied.**
   None is an operation on #1. Some carry little risk, but they lie outside the obligation, and the brief's rule
   denies calls that omit the item.
10. **agentgateway layout:**
    - `authorization.rules` sits next to `mcpAuthorization` under `mcp.policies`.
    - The argument constraints are one `require` rule, a disjunction over the three tools. That gives the same
      result whether multiple rules would be ANDed or ORed.
    - The brief's gate `default(mcp.methodName,"") != "tools/call" || (...)` is used as given. Non-tool MCP methods
      (resources, prompts) are not in this catalog; the tool-name allowlist governs tools.
    - No listener/port and no backend authentication are written; the operator supplies them.
11. **Type mismatches and JSON `null`** are refused rather than coerced (section 2 and section 7).
