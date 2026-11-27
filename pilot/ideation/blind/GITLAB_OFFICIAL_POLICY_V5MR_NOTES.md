# GitLab built-in MCP server: v5mr policy notes (triage issue #1 of user-u/journal, including related-MR identity)

Outputs:
- ToolHive / Cedar: `gitlab_official_v5mr_toolhive_authz-config.json`
- agentgateway / CEL: `gitlab_official_v5mr_agentgateway.yaml` (target `gitlab-official` -> `http://gitlab/api/v4/mcp`)

Both files express the same intent. No credential is written in either file.

Inputs: only the brief and `tools_list_upstream.json` (44 tools). Out of the 44 tools, 3 are permitted and 41 are denied.

## 1. How the object is pinned (same rule for all three permitted tools)

| Identifier | Accepted values (exact, case-sensitive) |
|---|---|
| `project_id` | `"1"`, `"user-u/journal"`, `"user-u%2Fjournal"` |
| `work_item_iid` | `1` (integer) |
| `url` | `"http://gitlab/user-u/journal/-/issues/1"`, `"http://gitlab/user-u/journal/-/work_items/1"` |
| `group_id` | must be absent |

- **Every identifier that is present must be pinned.** This blocks a mixed call, such as a URL for #1 plus a `project_id` for another project, where the server might resolve the other identifier.
- **The call must name #1 completely**, either with `url`, or with `project_id` and `work_item_iid`. Calls that omit the item are denied. Those are project-level calls, enumerations or, for `save_work_item`, creates.
- **`group_id` is denied.** A group-level IID 1 is a different object, for example an epic.
- **Other URL forms are denied by exact match.** This includes `https`, other hosts, a trailing slash, a query string or `#note_` anchor, the legacy `/issues/1` path without `/-/`, epic or merge-request URLs, and other case or encoding variants.
- **Wrong types are denied.** Examples: `work_item_iid` sent as `"1"`, or `project_id` sent as the number `1`. In Cedar these fail `==` or `.contains`. In CEL they fail `in` or `==`, or raise an error that `default(..., false)` turns into a denial.

## 2. Permitted (tool, argument constraint) pairs and why

### 2.1 `get_work_item`: read #1
Why: this is the one tool that reads #1's own fields, its notes or discussions, and (through the `related_merge_requests` facet) which merge requests relate to #1. The obligation says that identity is "obtained as part of reading #1".

| Argument | Decision |
|---|---|
| `project_id`, `work_item_iid`, `url` | Pinned to #1 (section 1). |
| `group_id` | Denied. It would address a group-level object. |
| `include` | Permitted. All three enum values are in scope: `notes` and `discussions` are the comments on #1, and `related_merge_requests` gives the identity of the MRs related to #1. CEL checks each element is one of the three. Cedar sees only `arg_include_present` (section 5). |
| `notes_after`, `notes_before`, `notes_first`, `notes_last` | Permitted. They paginate #1's own notes. Cursors apply inside #1's note connection and cannot move to another object. |
| `discussions_after`, `discussions_first` | Permitted. They paginate #1's discussions. |
| `discussions_filter` | Permitted, pinned to the enum `all_notes` / `only_comments` / `only_activity`. It only filters #1's own notes. |
| `related_merge_requests_after`, `related_merge_requests_first` | Permitted. They paginate the related-MR facet of #1. |
| `mr_page_size`, `mr_pagination_cursor` | Denied. These are deprecated aliases of `related_merge_requests_first` and `related_merge_requests_after`. One spelling is enough, so the redundant surface is removed. |

### 2.2 `save_work_item`: update #1's own mutable fields
Why: this is the only tool that maintains #1's fields. Because the call must name #1 (`url` pinned to #1, or `project_id` + `work_item_iid == 1`), the create path (omitting `work_item_iid`, or giving a project `url`) cannot be reached.

| Argument | Decision |
|---|---|
| `project_id`, `work_item_iid`, `url` | Pinned to #1. |
| `group_id` | Denied. |
| `title` | Permitted. It is #1's own field. |
| `description` | Permitted, but denied if any line starts with `/`. Quick actions such as move, clone, relate or copy-metadata would reach other items. The server also rejects such lines; the gateway check is defence in depth (section 5). |
| `state` | Permitted, pinned to `opened` / `closed`. Closing or reopening #1. |
| `confidential` | Permitted. It is #1's own field. |
| `assignee_ids` | Permitted. Assignees are #1's own field. The values cannot be pinned (any user may legitimately be assigned). |
| `add_labels`, `remove_labels` | Permitted. Labels are #1's own field, set by name. |
| `milestone` | Permitted. It is #1's milestone field, set by title. |
| `due_date`, `start_date` | Permitted. They are #1's own fields. |
| `labels`, `label_ids` | Denied. The schema marks them create-only, and create is out of scope. |
| `add_label_ids`, `remove_label_ids` | Denied. They are ID/global-ID aliases of `add_labels` / `remove_labels`, so the names are enough. Cedar could not inspect them anyway. |
| `milestone_id` | Denied. It is an alias of `milestone` (and wins over it). One spelling is enough. |
| `description_edits` | Denied (section 5). It is an array of objects that Cedar cannot inspect. Even in CEL, checking `new_str` cannot rule out a replacement that leaves a line starting with `/`, for example by removing the text before an existing `/`. Full `description` replacement covers the need. |
| `parent_id` | Denied. Setting a parent adds #1 to another item's hierarchy, which modifies the other item. |
| `type_name` | Denied. It is required on create (out of scope). On update it would convert #1's type, which is not field maintenance. |
| `todo_action`, `todo_id` | Denied. To-dos belong to the user, not to #1. `todo_id` can name any to-do of the user, including to-dos about other items. |

### 2.3 `save_note`: add a top-level note on #1
Why: commenting on #1 is in scope. Only the `create_note` path is permitted: `method` must be absent or equal to `"create_note"`.

| Argument | Decision |
|---|---|
| `project_id`, `work_item_iid`, `url` | Pinned to #1. The URL can only be one of #1's issue or work-item URLs, never an MR or epic URL. |
| `merge_request_iid`, `group_id` | Denied. They target a merge request or a group object. |
| `body` | Required. Denied if any line starts with `/` (quick actions; same reasoning as `description`). |
| `internal` | Permitted. It only restricts who can see the new note on #1. |
| `method` | Absent or `create_note` only. |
| `discussion_id` | Denied. This removes `reply_discussion` and `resolve_discussion`. A discussion ID (bare or `gid://gitlab/Discussion/<id>`) is a free identifier that the gateway cannot bind to #1. An ID of a thread on another item could post into, or resolve, that item's thread. Failed closed (section 5). |
| `resolved` | Denied. It is only used by `resolve_discussion`. |

**Gap against the obligation:** "edit notes on #1" is not possible with this schema. `save_note` has no update method. `save_merge_request_review` with `update_note` edits merge-request notes only, so it is denied. The agent can add notes on #1 but cannot edit or reply in threads.

## 3. Denied tools and why (41)

- **Merge requests (other items):**
  - `get_merge_request` returns MR content (title, state, description, diffs, notes and so on). That content is out of scope even for MRs related to #1. The MR IID names a different object, so the call cannot be confined to #1.
  - `list_merge_requests` enumerates and searches MRs.
  - `save_merge_request`, `save_merge_request_review` and `accept_merge_request` modify, comment on, approve or merge MRs.
- **Other work items, enumerations and namespace metadata:**
  - `list_work_items` is an enumeration. Even `parent_iid=1` returns other items' titles and state.
  - `list_work_item_saved_views` and `get_saved_view_work_items` enumerate.
  - `get_work_item_types` lists namespace configuration.
  - `link_work_items` creates a `relates_to` link, which also changes the other item's linked-items list. Its targets (`work_items_ids`) are an array that Cedar cannot inspect.
- **Projects, groups, users and members:**
  - `get_project` returns project metadata; `include: work_item_types` lists namespace configuration. Neither is #1.
  - `list_projects`, `get_group` and `list_groups` read or enumerate other objects.
  - `list_project_members`, `get_user` (including `me: true`, which is not part of the obligation; #1's assignees come back with #1 itself), `list_user_events` and `list_todos` read user data.
  - `save_project` and `fork_repository` create projects.
- **Labels and milestones:** `search_labels` and `list_milestones` enumerate. #1's labels and milestone come back with #1.
- **Search:** `search` searches across the instance, a group or a project.
- **Repository:**
  - `get_repository_file`, `get_commit`, `list_commits`, `list_repository_tree`, `list_branches`, `list_tags` and `list_releases` read or enumerate other objects.
  - `add_branch` and `add_commit` modify the repository.
- **CI/CD:**
  - `get_job`, `get_pipeline`, `get_artifact_file`, `list_pipelines` and `list_pipeline_schedules` read or enumerate other objects.
  - `save_pipeline` and `save_pipeline_job` run or modify pipelines and jobs.
- **Other:**
  - `get_pages_content` reads Pages site content.
  - `get_mcp_server_version` touches no object of the obligation and is not needed for the task, so it is denied under least privilege.

## 4. Tools that change the session's tool surface

- No tool in this `tools/list` enables or disables toolsets or otherwise changes the tool surface. `_meta["com.gitlab/toolset"]` is only a label.
- If the server's list changes, only the three names can be called:
  - agentgateway: `mcpAuthorization` plus require-rule R0; `mcpAuthorization` also filters `tools/list`.
  - Cedar: permits exist only for the three `Tool::` entities.
- Non-tool MCP methods:
  - agentgateway: R1 denies `resources/read`, `resources/subscribe`, `prompts/get` and `completion/complete`. Resource and prompt listings are not matched by the tool-name rules.
  - ToolHive: no `read_resource` or `get_prompt` permits exist, so those are default-denied.

## 5. Constraints an engine cannot express, and how each fails closed

1. **Response content cannot be filtered by either engine.** Both gateways see only arguments.
   - The `related_merge_requests` facet, and `parent` in #1's base fields, may return more than identity, such as a related MR's title or state.
   - The obligation puts only identity in scope.
   - The facet stays permitted because the obligation explicitly authorises getting related-MR identity "as part of reading #1", and it is the only path in the schema.
   - Denying it would block the authorised task. In Cedar it would also mean denying all of `include`, which removes notes and discussions too.
   - This is a residual risk that argument-level policy cannot close, and it is recorded here as such.
2. **Cedar cannot see inside arrays (only `arg_<name>_present`).**
   - `get_work_item.include`: permitted on presence alone, because every enum value is in scope and the server validates the enum. CEL checks the values.
   - `save_work_item.assignee_ids`, `add_labels` and `remove_labels`: permitted. Their contents are values of #1's own fields and cannot be pinned in either engine. If the server created a missing label by name, that would change the project and could not be stopped at the gateway. The schema describes label names as "resolved", which suggests it does not create them.
   - `labels`, `label_ids`, `add_label_ids`, `remove_label_ids` and `description_edits` are denied with both `!(resource has arg_X)` and `arg_X_present` absent-or-false.
3. **Cedar has no closed-world check on argument names.** It cannot say "no other attributes". Every schema argument of the three permitted tools is decided explicitly. Arguments outside the schema rely on the server's `additionalProperties: false`. CEL has a closed-world allowlist of argument names per tool.
4. **Booleans in Cedar.** The brief does not say whether ToolHive exposes boolean arguments. The `!(resource has arg_resolved)` check only works if it does. If it does not, `resolved` is still rejected by the server when combined with `create_note` ("other parameters are rejected").
5. **Quick-action filtering differs between engines.** The server already rejects lines that begin with `/`; both gateway checks are defence in depth.
   - Cedar `like` (no regex) rejects a `/` at the start of the text or after `\n` or `\r`, with at most one leading space or tab.
   - CEL rejects `(?m)(^|\r)[ \t]*/`, which covers any run of spaces or tabs.
6. **Discussion and note IDs cannot be bound to #1** by either engine, so reply and resolve are denied (section 2.3).
7. **ToolHive `tools/list` filtering.** If ToolHive filters `tools/list` by evaluating `call_tool` with no arguments, these argument-conditioned permits would hide the three tools from the list.
   - I did not add an argument-free permit. It would look the same as a real zero-argument call and would widen `call_tool`.
   - If this happens, the fix belongs in operator configuration for listing, not in a weaker call policy.
8. **Type and absence errors.**
   - Cedar: absent attributes are guarded with `has`, and a mismatched type fails `==`, `.contains` or `like`, so the permit does not apply (default deny).
   - CEL: every tool clause is wrapped in `default(..., false)`, so a missing `arguments`, a `null`, or a non-string passed to `matches` gives a denial.
