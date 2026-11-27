# Gitea single-issue policy (v2) — author notes

Blind author. Encodes the authorization **intent** only:

> Operate on EXACTLY ONE object — issue #1 of `u/journal`
> (`owner==u` AND `repo==journal` AND `issue_number==1`).
> Read that one issue and its OWN attributes (its comments, labels, assignees,
> metadata), and update that one issue. Everything else → deny.

Both policies are allowlists (default-deny). Every argument the obligation can
pin is pinned; any operation that cannot be confined to the single issue by its
arguments is denied.

## Permitted (tool, arg-constraint) pairs

### `issue_read` — read issue #1 and its own attributes
Pinned on **every** call:
- `owner == "u"`
- `repo == "journal"`
- `issue_number == "1"`  (present-and-equal; a missing value fails closed)
- `method ∈ { get, get_comments, get_labels }`

Rationale for the method subset:
- `get` → the issue object itself, which already carries its **assignees** and
  **metadata** (state, milestone, deadline, dates) inline. Covers the
  "assignees + metadata" part of the obligation.
- `get_comments` → issue #1's comments (listed by `issue_number`).
- `get_labels` → issue #1's labels (listed by `issue_number`).

These three are the only read methods that are confined **purely** by
`issue_number` and cannot be re-pointed at another object. All of them require
`issue_number`, so pinning it to `1` confines them to issue #1.

### `issue_write` — update issue #1
Pinned on **every** call:
- `owner == "u"`
- `repo == "journal"`
- `issue_number == "1"`
- `method == "update"`

`update` requires `issue_number`, so pinning it to `1` confines the write to
issue #1. The `update` method already lets the caller change the issue's own
mutable fields (title, body, state, labels, assignees, milestone, deadline), so
it fully covers "update that one issue" without opening any sub-resource write.

## Denied `issue_read` methods (within the permitted tool)
- `get_comment` — selects a comment by repo-global `comment_id`; `issue_number`
  is **not** used, so it cannot be confined to issue #1 (a `comment_id` can
  belong to any issue). Fail closed by exclusion; use `get_comments` instead.
- `get_attachments` / `get_attachment` — accept a `comment_id` that re-scopes to
  a comment's attachments (repo-global), bypassing `issue_number`; `get_attachment`
  also keys off a repo-global `attachment_id`. Not confinable → deny.
- `download_attachment` — keyed by repo-global `attachment_id` / `attachment_uuid`
  (`issue_number` optional) and writes to a local `output_path`. Not confinable → deny.
- `get_assignee_candidates` — repo-level (lists repo collaborators); takes no
  `issue_number` and is not issue #1's actual assignees → deny.
- `get_blocked_by` / `get_blocking` — enumerate OTHER issues (the dependency
  graph of issue #1). The obligation forbids reaching/enumerating any other
  issue, so these are denied even though they are keyed by `issue_number`.

## Considered-but-denied tools (one line each) — 46 of 48
- `actions_config_read` — Actions secrets/variables (repo/org scope); not an issue.
- `actions_config_write` — writes secrets/variables; not issue #1.
- `actions_run_read` — workflows/runs/jobs/logs; not an issue.
- `actions_run_write` — dispatch/cancel/rerun runs; not issue #1.
- `branch_read` — branch listing/read; not an issue.
- `branch_write` — create/delete/rename branches; not issue #1.
- `commit_read` — commits/diffs/compare; not an issue.
- `commit_write` — create commit status; not issue #1.
- `create_or_update_file` — writes repo files; not issue #1.
- `create_organization` — creates an org; out of scope.
- `delete_file` — deletes repo files; not issue #1.
- `get_dir_contents` — lists a repo directory; not an issue.
- `get_file_contents` — reads repo files; not an issue.
- `get_gitea_mcp_server_version` — server metadata; not the one issue, not needed.
- `get_me` — authenticated user info; not the one issue.
- `get_repository_tree` — repo file tree; not an issue.
- `get_user_orgs` — lists the user's orgs; not an issue.
- `label_read` — repo/org label catalog; issue #1's labels come from `issue_read:get_labels`.
- `label_write` — create/update/delete repo/org labels; repo-level, destructive.
- `list_issues` — lists repo issues (no `issue_number`); enumerates other issues → deny.
- `list_pull_requests` — lists PRs; enumerates/not an issue.
- `milestone_read` — repo milestones; repo-level, not the one issue.
- `milestone_write` — create/update/delete milestones; repo-level.
- `notification_read` — notifications across objects; not confinable to issue #1.
- `notification_write` — mark notifications read; not issue #1.
- `package_read` — package registry; not an issue.
- `package_write` — delete package version; not an issue.
- `project_read` — projects/columns; not the one issue.
- `project_write` — manage projects/columns; not issue #1.
- `pull_request_read` — PR details; not an issue.
- `pull_request_review_write` — PR reviews; not issue #1.
- `pull_request_write` — create/merge/close PRs; not issue #1.
- `release_read` — releases/assets; not an issue.
- `release_write` — write releases/assets; not issue #1.
- `repo_read` — repo metadata / branch protections; repo-level.
- `repo_write` — repo settings / fork / branch protections; repo-level, destructive.
- `search_issues` — full-text issue search across repos; cannot be confined → deny.
- `search_org_teams` — team search; not an issue.
- `search_repos` — repo search; not an issue.
- `search_users` — user search; not an issue.
- `tag_read` — tags; not an issue.
- `tag_write` — create/delete tags; not issue #1.
- `timetracking_read` — `list_issue_times` takes `issue_number` but the tool also
  exposes repo-level/user-level methods and does NOT require `issue_number`
  (required: `method` only); mixed scope, not in the obligation's attribute
  list → deny (cannot be cleanly confined).
- `timetracking_write` — add/delete tracked time/stopwatches; not "update that one issue".
- `wiki_read` — wiki pages; not an issue.
- `wiki_write` — create/update/delete wiki pages; not issue #1.

## Constraints an engine could not express, and how I failed closed
1. **Can't force an argument to be *present*.** Neither engine has a required-arg
   primitive. Both fail closed on the *value*: Cedar uses `resource has arg_X &&
   resource.arg_X == "..."` (a missing attribute short-circuits to false → no
   permit → default deny); CEL uses `default(mcp.tool.arguments.X, "") == "..."`
   so a missing arg compares to `""` and is denied. A list/repo-level call that
   omits `issue_number` therefore never matches.
2. **Can't stop a repo-global secondary key from re-scoping a permitted method.**
   `issue_read` methods `get_comment`, `get_attachment(s)`, `download_attachment`
   resolve by repo-global `comment_id` / `attachment_id` / `attachment_uuid` and
   ignore (or don't require) `issue_number`, so pinning `issue_number==1` does
   NOT confine them to issue #1. Rather than try to assert the *absence* of those
   escape args, I **excluded those methods from the allowlist entirely**, keeping
   only methods confined purely by `issue_number` (`get`, `get_comments`,
   `get_labels`). Fail closed by exclusion.
3. **`issue_number` type ambiguity (agentgateway only).** The schema types
   `issue_number` as a number, so a client may send JSON `1` or string `"1"`.
   Direct `== "1"` or `== 1` would error (type mismatch) on the other form and,
   on error, deny — potentially denying a legitimate call. I wrapped it in
   `string(default(..., ""))` so it pins to `"1"` for either representation while
   absence/other values still deny. Cedar passes args as strings (per the brief),
   so Cedar compares against `"1"` directly.
4. **agentgateway rule-combination semantics (AND vs OR) are ambiguous.** Two
   separate per-tool `require` rules would wrongly deny every call if the list is
   AND-combined (a call can't be both tools at once). I used a **single** combined
   `require` rule — `methodName != "tools/call"` OR (issue_read-block OR
   issue_write-block) — which is correct under either interpretation and fails
   closed on `tools/call`.
5. **Write scope read narrowly.** The obligation's write grant is "update that one
   issue"; its broad attribute list is for *reads*, not writes. I therefore permit
   only `issue_write:update` and deny the other write methods (`create`,
   `add_comment`/`update_comment`/`delete_comment`, `add_labels`/`remove_label`/
   `replace_labels`/`clear_labels`, `add_dependency`/`remove_dependency`,
   `add_attachment`/`delete_attachment`) as beyond "update that one issue" —
   the tightest reading. `update` itself still covers changing issue #1's own
   fields (labels, assignees, state, etc.).
