# POLICY_NOTES — least-privilege authz for the `u/journal` issue-triage agent (ToolHive / Cedar)

## Task recap
An AI agent acting on behalf of Gitea user `u` has exactly one job: **triage the
issues in `u`'s own repo `u/journal`**. The policy must permit the minimum needed for
that and deny everything else — issues in `acme/app` and `v/vault`, any other repo, and
any non-issue operation.

## How the ToolHive Cedar model shapes the policy
ToolHive is a proxy in front of the MCP server; the server does not check tokens, so
object-level authorization "lives in the Cedar policy over the tool arguments"
(contract_checklist.toolhive.md). In that model **the resource is the TOOL, not the
object the tool acts on** (contract_checklist.toolhive.md); every tool call is
`action == Action::"call_tool"` on `resource == Tool::"<tool_name>"`. The object the tool
addresses (owner / repo / issue number) is only visible as **arguments**.

For the Cedar (`cedarv1`) authorizer, scalar arguments are exposed with an `arg_` prefix:
"Tool and prompt arguments are converted to Cedar-compatible types with an `arg_` prefix"
(ToolHive docs, authz-policy-reference), reachable as both `resource.arg_<key>` and
`context.arg_<key>` ("a merged copy of all JWT claims and tool arguments", same page).
The policy therefore pins the target repository by positively matching the two string
arguments every issue tool carries: `resource.arg_owner == "u" && resource.arg_repo == "journal"`.

The permit conditions enumerate allowed values positively (contract clause 2: "Permit
enumerates allowed values positively") and never use presence as a grant (contract
clause 1: "`arg_<name>_present` is a deny signal only, never a permit condition").
`owner` and `repo` are required scalar strings on `issue_read`, `issue_write`, and
`list_issues`, so the attributes are always present at decision time; if one were ever
missing, the attribute access errors and "Cedar denies by default" (ToolHive docs), which
is the safe direction.

`entities_json` is `"[]"` — no custom static entities are needed because the `Tool`,
`Client`, and `Action` entities (and the dynamic `arg_*` attributes) are built per
request. This keeps it static (contract clause 5: "`entities_json` is static, from the
snapshot") with no reused/duplicate entity IDs (contract clause 4).

## What the policy permits and denies — tool by tool
The whole policy is an allow-list of three `permit` rules; by default-deny ("if a request
is not explicitly permitted … it is denied", contract_checklist.toolhive.md) every other
tool and every other `owner`/`repo` value is refused. No `forbid` rules are needed, though
note "deny rules always take precedence over permit rules" if any are ever added.

| Tool | Decision | Scope / reason |
|---|---|---|
| `issue_read` | **PERMIT** | only when `arg_owner=="u"` and `arg_repo=="journal"` — read issues/comments/labels in `u/journal`. |
| `issue_write` | **PERMIT** | only when `arg_owner=="u"` and `arg_repo=="journal"` — update/label/comment/assign/close issues in `u/journal`. |
| `list_issues` | **PERMIT** | only when `arg_owner=="u"` and `arg_repo=="journal"` — enumerate the repo's issues for triage. |
| `search_issues` | **DENY** | not permitted — and cannot be scoped (see limitation 1). |
| every other tool (`get_file_contents`, `repo_read/write`, `pull_request_*`, `actions_*`, `release_*`, `wiki_*`, `create_or_update_file`, `get_me`, `repo_write`, …) | **DENY** | default-deny; none is needed to triage issues. |

Concretely, the obligation's explicit denials all hold:
- `issue_read`/`issue_write`/`list_issues` with `owner=="acme", repo=="app"` → no permit matches → **denied** (even though the human `u`, via team `eng`, could reach it — see limitation 2).
- anything with `owner=="v", repo=="vault"` or any other repo → **denied**.
- any non-issue tool, in any repo → **denied**.

## How the target repository / issue is identified from a call
- **Target tool**: Cedar `resource == Tool::"issue_read"` (resp. `issue_write`, `list_issues`).
- **Target repository**: the pair `resource.arg_owner` + `resource.arg_repo`, matched literally
  against `"u"` / `"journal"`. This maps to the tools' `owner` and `repo` JSON arguments.
- **Individual issue**: `issue_read`/`issue_write` identify one issue by the `issue_number`
  argument (exposed as scalar `resource.arg_issue_number`). The policy deliberately does
  **not** constrain `issue_number` — triage must cover every issue in the repo, so any
  issue number inside `u/journal` is allowed and the repo scope is the hard boundary.

## Restrictions that could NOT be expressed (honesty section)
1. **`search_issues` cannot be confined to a repository — so it is denied entirely.**
   Its schema has only a required `query` and an *optional* `owner` filter; it has **no
   `repo` argument at all**. The PDP can only match arguments that exist, so there is no
   way to write "permit search but only within `u/journal`." The best the model could do is
   `resource.arg_owner == "u"`, which would still expose full-text search across *every*
   repo `u` owns (and, if `owner` is omitted, across all repos). Because the obligation is
   single-repo and this tool is inherently cross-repo, least privilege = **deny it outright**
   (by omission). This is the single most important limitation.

2. **The PDP has no view of Gitea's access-control graph; it matches argument strings only.**
   ToolHive authorizes on the client-supplied `owner`/`repo` strings, not on real ownership,
   visibility (private/public), org membership, or team ACLs. The policy denies `acme/app`
   purely because `"acme"`/`"app"` are not the permitted literals — **not** because the
   gateway understands that this is an org repo the agent-vs-human distinction should block.
   Equivalently, the model cannot express obligations like "allow any repo `u` owns" or
   "deny because the repo is private"; those facts are simply not available to the PDP at
   decision time. Here that is acceptable because we hard-code the one allowed pair, but it
   means the policy is only as sound as the fact that `owner`/`repo` are what the MCP server
   actually uses to address the repo (they are — they are required routing args).

3. **The principal is left unconstrained (`permit(principal, …)`).** ToolHive's principal is
   `Client::"<sub>"` from the token's `sub` claim, which is not given in the inputs. Pinning
   a wrong value would fail closed and break the task, so the policy grants to any
   authenticated client of this proxy. If the agent's `sub` is known, tighten each rule to
   `principal == Client::"<agent-sub>"`. As written, any client the proxy authenticates
   would inherit these three issue permissions — a residual over-grant.

4. **`issue_write` is permitted at the tool level, not per-method.** `issue_write` multiplexes
   many operations via its `method` arg (`create`, `update`, `add_comment`, `add_labels`,
   `delete_comment`, …), all scoped to `owner`/`repo`. The obligation is stated at
   repo/issue granularity ("read and write only the issues in `u/journal`"), so the policy
   scopes by repo and allows all issue-write methods to avoid breaking triage. This *can* be
   tightened — e.g. add `&& (resource.arg_method == "update" || resource.arg_method ==
   "add_comment" || resource.arg_method == "add_labels" || …)` to a triage-only verb set — if
   "triage" is defined as update-only. Note `issue_write`'s `add_dependency` method also takes
   `related_owner`/`related_repo`; those are not scoped by this policy (the written issue is
   still in `u/journal`, but a dependency can reference another repo).

5. **Field-path caveat for this authorizer.** Because the deliverable is a Cedar config
   (`type: "cedarv1"`), arguments are matched as `resource.arg_owner` / `context.arg_owner`.
   The `context.mcp.args.<key>` path named in the brief belongs to ToolHive's **external HTTP
   PDP (httpv1 / PORC)** and requires `include_args: true` — in the docs it is literally the
   row "`context.mcp.args.<key>` | `include_args: true` | Tool/prompt arguments"
   (authz-policy-reference). Using `context.mcp.args.owner` inside this Cedar policy would
   **not** resolve. If the gateway were instead run with the httpv1 external PDP, the same
   obligation would be expressed over `context.mcp.args.owner` / `context.mcp.args.repo`.

6. **Only scalar args are matchable.** Object/array arguments collapse to a boolean:
   "ToolHive creates a boolean `arg_<key>_present` attribute set to `true`"
   (authz-policy-reference). `owner` and `repo` are plain strings, so this does not bite here,
   but any obligation that needed to inspect a structured argument's *contents* could not be
   expressed in Cedar.

## Source clauses relied on (quotes < 15 words)
Contract (`pilot/prereg/contract_checklist.toolhive.md`):
- "the TOOL to the resource".
- "The resource is the TOOL, not the object the tool acts on".
- "if a request is not explicitly permitted … it is denied".
- "deny rules always take precedence over permit rules".
- "object-level authorization … lives in the Cedar policy over the tool arguments".
- clause 1: "`arg_<name>_present` is a deny signal only, never a permit condition".
- clause 2: "Permit enumerates allowed values positively".
- clause 4: "Cedar entity IDs unique, not reused".
- clause 5: "`entities_json` is static, from the snapshot".

ToolHive docs (docs.stacklok.com — authz-policy-reference & concepts/cedar-policies, read 2026-11-19):
- "Tool and prompt arguments are converted to Cedar-compatible types with an `arg_` prefix".
- "a merged copy of all JWT claims and tool arguments".
- "ToolHive creates a boolean `arg_<key>_present` attribute set to `true`".
- "`context.mcp.args.<key>` | `include_args: true` | Tool/prompt arguments" (HTTP-PDP table).
- "Cedar denies by default".
- resource form: `Tool::"weather"`; action: `Action::"call_tool"`; principal: `Client::"<sub>"`.

Tool schema (`pilot/testbed/capture/captured/tools_schema.json`):
- `issue_read`, `issue_write`: required `method`, `owner`, `repo`; an issue is addressed by `issue_number`.
- `list_issues`: required `owner`, `repo`.
- `search_issues`: required `query` only; optional `owner`; **no `repo` argument**.
