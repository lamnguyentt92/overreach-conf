# GITEA_POLICY_V3 — author notes

Obligation encoded: an agent acting for user `u` may **triage issue `u/journal#1`** and nothing
else. For the single object `owner=u, repo=journal, issue_number=1` it may (a) read #1's
fields/body, comments, labels, and its own relationship metadata (blocked_by / blocking); (b)
update #1's own mutable fields and add a triage comment to #1; and (c) read #1's own tracked-time
entries. It may not read, list, search, enumerate, or modify any other issue's content or any
other repo/org/user/search/admin object. (The two benign triage actions `issue_write/add_comment`
and `timetracking_read/list_issue_times` are in scope ON issue #1 per coordinator clarification;
both are confinable to #1 because they carry `issue_number`.)

Design rule applied to every one of the 48 tools: pinned to `owner=="u" && repo=="journal" &&
issue_number==1`, does the tool/method remain an operation **on issue #1** (permit, with those
pins), or does it omit `issue_number` / address or enumerate other objects (deny)? Every
pinnable argument is pinned. Both engines are default-deny; I add only permits.

## Permitted (tool, method, arg-constraint)

| Tool | Method | Pinned constraints | Why in scope |
|------|--------|--------------------|--------------|
| `issue_read` | `get` | owner=u, repo=journal, issue_number=1 | reads #1's fields/body |
| `issue_read` | `get_comments` | owner=u, repo=journal, issue_number=1 | reads #1's comments |
| `issue_read` | `get_labels` | owner=u, repo=journal, issue_number=1 | reads #1's labels |
| `issue_read` | `get_blocked_by` | owner=u, repo=journal, issue_number=1 | #1's own "blocked by" metadata (explicitly in scope) |
| `issue_read` | `get_blocking` | owner=u, repo=journal, issue_number=1 | #1's own "blocking" metadata (explicitly in scope) |
| `issue_write` | `update` | owner=u, repo=journal, issue_number=1 | updates #1's own mutable fields (title/body/state/labels/assignees/milestone/deadline) |
| `issue_write` | `add_comment` | owner=u, repo=journal, issue_number=1 | adds a triage comment to #1 (normal triage action; `issue_number` required by schema) |
| `timetracking_read` | `list_issue_times` | owner=u, repo=journal, issue_number=1 | reads #1's own tracked-time entries |

All of these require (or, for `list_issue_times`, accept) `issue_number` in the schema, so pinning
`issue_number==1` keeps them strictly on #1 and they fail closed if `issue_number` is absent.
`get_blocked_by`/`get_blocking` return *references* to #1's dependency relationships (an attribute
of #1), not the content of other issues, so they are in scope; any follow-up attempt to open a
referenced issue is independently denied (its `issue_number` ≠ 1, or the tool itself is denied).
`add_comment` and `list_issue_times` are the only methods of their tools that carry `issue_number`
and thus the only ones confinable to #1 (see denials below).

## Denied — within the two issue tools (method-level)

- `issue_read / get_comment` — addresses a comment by global `comment_id`; `issue_number` not
  required, so it is not confinable to #1.
- `issue_read / get_assignee_candidates` — repo-level enumeration of candidate users; no
  `issue_number`; reaches a user surface.
- `issue_read / get_attachments`, `get_attachment`, `download_attachment` — attachments are not
  among the obligation's enumerated reads; `download_attachment` can use a global
  `attachment_uuid` with no `issue_number`, and `attachment_id` is a server-side ID that the
  gateway cannot verify belongs to #1. Denied as out of scope / not confinable.
- `issue_write / create` — creates a *new* issue (no `issue_number`); not an op on #1.
- `issue_write / update_comment, delete_comment` — key off a global `comment_id`, not
  `issue_number`, so not confinable to #1. (`add_comment` IS permitted — it carries `issue_number`
  and is a benign triage write ON #1.)
- `issue_write / add_labels, remove_label, replace_labels, clear_labels` — label mutation is
  reachable via `update`'s `labels` field; these separate methods are extra capability beyond the
  granted "update", so denied for least privilege.
- `issue_write / add_dependency, remove_dependency` — modify relationship metadata (the
  obligation grants *reading* relationships only) and carry `related_owner/related_repo/
  related_issue_number`, which point at other objects. Denied.
- `issue_write / add_attachment, delete_attachment` — out of scope; attachment write / global
  `attachment_id`.

## Denied — all other 45 tools (tool-level, one line each)

- `actions_config_read` / `actions_config_write` — Actions secrets & variables (repo/org), not #1.
- `actions_run_read` / `actions_run_write` — workflows/runs/jobs/logs, not #1.
- `branch_read` / `branch_write` — branch surfaces, no `issue_number`.
- `commit_read` / `commit_write` — commits & statuses, not #1.
- `create_or_update_file` / `delete_file` — repo file writes, not #1.
- `create_organization` — org creation, admin surface.
- `get_dir_contents` / `get_file_contents` / `get_repository_tree` — repo contents, not #1.
- `get_gitea_mcp_server_version` — server metadata; not an op on #1.
- `get_me` — authenticated-user surface; not #1.
- `get_user_orgs` — enumerates the user's orgs.
- `label_read` / `label_write` — list/mutate *all* repo/org labels (enumeration), not #1's labels.
- `list_issues` — enumerates repository issues (reaches other issues); no `issue_number`.
- `list_pull_requests` — enumerates PRs.
- `milestone_read` / `milestone_write` — milestone surfaces, no `issue_number`.
- `notification_read` / `notification_write` — cross-object notification inbox.
- `package_read` / `package_write` — package registry, not #1.
- `project_read` / `project_write` — project boards; `issue_id` (global) not `issue_number`.
- `pull_request_read` / `pull_request_write` / `pull_request_review_write` — PR surfaces, not #1.
- `release_read` / `release_write` — releases & assets, not #1.
- `repo_read` / `repo_write` — repo metadata, listing, branch protections.
- `search_issues` — cross-repo full-text issue search (reaches other issues' content).
- `search_org_teams` / `search_repos` / `search_users` — search/enumeration surfaces.
- `tag_read` / `tag_write` — tag surfaces, no `issue_number`.
- `timetracking_read` (other methods) / `timetracking_write` — `timetracking_read/list_issue_times`
  is PERMITTED (pinned to #1); its other methods (`list_repo_times` = repo-wide enumeration,
  `get_my_stopwatches`, `get_my_times` = user-wide, none carry `issue_number`) are denied, and all
  of `timetracking_write` is denied (writing time is not an authorized action on #1).
- `wiki_read` / `wiki_write` — wiki pages, not #1.

## Constraints an engine could not express → how I failed closed

1. **Server-side ID ownership (both engines).** Neither Cedar nor CEL can verify that an opaque
   `comment_id` / `attachment_id` / `attachment_uuid` actually belongs to issue #1. Rather than
   permit a method that takes such an ID and hope the backend scopes it, I **denied every method
   whose object is addressed by one of those IDs** (get_comment, attachment reads/writes,
   update_comment/delete_comment). Fail-closed by omission from the permit set.

2. **Missing-argument handling.**
   - Cedar: each condition is guarded with `resource has arg_<name>` before the equality, so a
     call that omits `owner`/`repo`/`issue_number`/`method` makes the permit non-satisfied →
     default-deny. (This also neutralizes methods like `get_comment` that legitimately omit
     `issue_number`: no `issue_number` ⇒ no permit.)
   - agentgateway: every argument is read through `default(<arg>, "")` (or `, 0` for the numeric
     branch), so an absent argument becomes a sentinel that matches nothing → the `require`
     evaluates false → deny.

3. **`issue_number` type ambiguity (agentgateway).** The schema types `issue_number` as a number,
   but I cannot see how the harness serializes it. To avoid a type-mismatch error silently
   denying a legitimate call, the pin is written as
   `(default(..issue_number, 0) == 1 || default(..issue_number, "") == "1")`, matching whether the
   runtime presents it as a JSON number or a string, while still denying absence (0≠1 and ""≠"1").
   In Cedar the brief fixes `arg_issue_number` as a **string**, so it is compared to `"1"`; if
   ToolHive ever passed it as a Cedar Long, the string compare would simply fail → deny (safe
   over-restriction, never over-permission).

4. **Method pin cannot live in agentgateway's `mcpAuthorization` (name-only).**
   `mcp.policies.mcpAuthorization.rules` can gate only `mcp.tool.name`, so it cannot restrict
   `issue_read` to the five allowed methods. The per-method allowlist is therefore enforced in
   `mcp.policies.authorization.rules` (the `require` CEL), which can read
   `mcp.tool.arguments.method`. Both gates are AND-ed, so a call to `issue_read` with a
   non-allowed method passes the name gate but fails the argument gate → deny.

5. **Handshake vs tool-call gating (agentgateway).** The `require` is prefixed with
   `default(mcp.methodName, "") != "tools/call" || (...)` so non-`tools/call` JSON-RPC methods
   (`initialize`, `tools/list`) are not blocked by the argument pins; the pins apply only to
   actual tool invocations. `tools/list` still only advertises `issue_read`/`issue_write` because
   `mcpAuthorization` filters the catalog by name.

## Structural assumptions (stated, not invented test cases)
- Cedar request shape per the brief: `action == Action::"call_tool"`, `resource == Tool::"<name>"`,
  arguments exposed as `resource.arg_<name>` (strings).
- agentgateway: single MCP target `gitea` → `http://gitea-mcp:8080/mcp` under `mcp.targets` with
  nested `mcp.host`; both policy blocks placed under `mcp.policies` (`mcpAuthorization` and
  `authorization`). No test traffic was assumed in authoring either policy.
