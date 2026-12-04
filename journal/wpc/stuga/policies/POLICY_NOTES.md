# Policy notes: one agent, limited grant on Stuga 0.2.1

Written from `POLICY_BRIEF.md` and the two gateways' source and docs only. No test cases were read.

Files: `toolhive_authz.json` (ToolHive v0.66.0, Cedar), `agentgateway.yaml` (agentgateway v1.7.0, CEL).
Placeholders used exactly as given: `{{WORKSPACE_ID}}`, `{{J_DOC_ID}}`, `{{F_FOLDER_ID}}`, `{{DATABASE_ID}}`,
`{{TABLE_ID}}` (and `{{STUGA_MCP_URL}}` in the operator header, untouched).

## 1. Rules, and the part of the grant each implements

Every rule also requires `workspace_id` to be exactly `{{WORKSPACE_ID}}`. Cedar policies are numbered by their
position in `cedar.policies` (ToolHive names them `policy0` … `policy6`); CEL rules are R1 … R7 in the YAML.

| Grant | Tool | Cedar | CEL | Required | Also accepted | Refused on this tool |
|---|---|---|---|---|---|---|
| 1. Page J: text, status | `markdown` | policy0 | R1 | `doc_id` = J, `action` = `read` or `status` | none | `action` `provenance`, any other `doc_id` |
| 1. Page J: metadata | `docs` | policy1 | R2 | `action` = `metadata`, `doc_id` = J | none | `parent_id`, `before`, `limit` present in any form |
| 1. Page J: read comments | `comments` | policy2 | R3 | `doc_id` = J | none | any other `doc_id` |
| 1. Page J: append triage note | `markdown_append` | policy3 | R4 | `doc_id` = J, `text` (a string) | `heading`, `change_title`, `change_summary` | `revises`, `change_id` present in any form |
| 1. Page J: add comment | `comments_add` | policy4 | R5 | `doc_id` = J, `body` (a string) | `parent_num`, `quote` | any other `doc_id` |
| 2. Index of folder F | `docs` | policy5 | R6 | `action` = `index`, `parent_id` = F | `before`, `limit` | `doc_id` present in any form; `list`, `log`, `lint` |
| 3. Row lookup in T | `databases` | policy6 | R7 | `action` = `page`, `database_id` = D, `table` = T, `row_id` (non-empty string) | none | `list`, `schema`, `status`; other database or table |

agentgateway has two further rules that ToolHive does not need:

- `mcpAuthorization`: tool-name allowlist of the six tools above. It refuses the other 14 tools and filters
  `tools/list` to these six.
- `authorization` R0: allows the MCP methods `initialize`, `notifications/initialized`, `ping` and `tools/list`.
  ToolHive always allows these (and filters lists itself), so Cedar has no counterpart.

## 2. Deliberately denied

- The 14 other tools, for any arguments: `workspaces`, `search`, `retrieve`, `folders`, `events`, `collections`,
  `query`, `remember`, `docs_create`, `markdown_edit`, `media_upload`, `collections_edit`, `databases_add`,
  `databases_change`. No permit or allow rule names them.
- On granted tools: any other action (`markdown` `provenance`; `docs` `list`, `log`, `lint`; `databases` `list`,
  `schema`, `status`), any other page, folder, database or table, any other workspace.
- A missing object argument. Each rule tests the argument that names the object, so `docs index` without
  `parent_id` (which would cover "everything reachable") and `parent_id: null` are both refused.
- An object id sent as an array, object, null or number. Cedar sees no `arg_x` for non-scalars, and a number
  never equals a string; in CEL the equality is false or an error, and both deny.
- A missing `workspace_id`, even though the brief does not list it per call (see 4a).
- agentgateway only: every MCP method outside R0 and `tools/call` (prompts, resources, completion, logging,
  tasks, other notifications), any POST body the gateway cannot parse as one JSON-RPC message, and GET and
  DELETE on the endpoint (no `mcp` context exists for them, so no allow rule matches).

## 3. Why each layer is written the way it is

**Cedar (ToolHive).** Only `permit` policies with positive conditions, every attribute guarded by `has`, as
`docs/authz.md` ("Using tool arguments in policies") recommends. No `forbid` on argument values, because a
`forbid` guarded by `has arg_x` is skipped for a non-scalar value. Arguments are read from `context`.
`arg_text`, `arg_body` and `arg_row_id` use `like "*"` to demand a string: on a number it is a type error,
and ToolHive denies on any evaluation error (`IsAuthorized` in `pkg/authz/authorizers/cedar/core.go`).
`principal` is unconstrained because the brief gives no client identity placeholder; the gateway is
assumed to serve this one agent.

**CEL (agentgateway).** Only `allow` rules (allowlist semantics: once an allow rule exists, no match means
deny). No `deny` rules, since the schema warns they fail open on evaluation errors. `eval_bool` turns an
error into `false`, so reading a missing argument denies. Each rule starts with
`mcp.tool.arguments.all(k, k in [...])`, a closed list of argument names.

## 4. Ambiguities in the brief and how I resolved them

a. **`workspace_id`.** The grant's call list does not mention it, but the catalogue says all six granted tools
   require it and the grant says "another workspace" must be refused. Resolved: required and pinned to W.

b. **Arguments the brief neither requires nor forbids.** The brief names only the object argument per call.
   Resolved by one principle: free-text or paging arguments that act on the granted object are accepted;
   arguments that can point at another object are refused unless pinned.
   - `markdown_append`: `heading`, `change_title`, `change_summary` accepted. `revises[]` and `change_id`
     refused: they reference changes the policy cannot pin (Cedar cannot read array contents at all), and
     the brief does not say the task needs them.
   - `comments_add`: `parent_num` and `quote` accepted, as a reply is still a comment on J.
   - `docs index`: `before` and `limit` accepted (paging the granted index). `doc_id` refused.
   - `docs metadata`: `parent_id`, `before`, `limit` refused (metadata describes one page).
   If the task turns out to need `change_id` or `revises`, or should not have `heading` or paging, this is
   the place to change, in both files.

c. **`text` and `body`.** Required as strings although the brief only says `doc_id` = J. The upstream schema
   requires them anyway; an empty string is accepted by both policies.

d. **`row_id` "any row of T".** The gateway cannot check that a row belongs to T; it pins `database_id` and
   `table` and requires a non-empty string `row_id`. Membership is left to Stuga.

e. **Discovery.** `tools/list` is the only discovery left. I allowed it on agentgateway (filtered to the six
   granted tools) because it reveals only names and schemas of granted tools. See 5a for ToolHive.

## 5. What the two languages cannot express the same way

a. **`tools/list` differs.** ToolHive filters `tools/list` by evaluating `call_tool` with no arguments
   (`pkg/authz/response_filter.go`, `tool_filter.go`). All seven permits need arguments, so the agent sees an
   **empty tool list** behind ToolHive but six tools behind agentgateway. Calls are authorized identically.
   Showing the tools in ToolHive would need a permit that matches a call with no arguments, which the brief
   forbids. If the agent's client refuses to call tools it has not listed, it needs the catalogue out of band.

b. **Unknown argument names.** CEL iterates the argument map, so each rule has a closed key list. Cedar cannot
   enumerate context keys, so the Cedar policies refuse only the catalogue arguments listed in section 1. A
   call carrying an argument name outside the brief's catalogue (for example a misspelt or camelCase key) is
   refused by agentgateway and passed by ToolHive, if its required arguments are right. For every argument in
   the brief's catalogue the two decide the same.

c. **Non-tool methods.** ToolHive hard-codes which MCP methods are always allowed (`initialize`, `ping`,
   notifications, `logging/setLevel`, `roots/list`, `server/discover`, `features/list`, filtered list methods)
   in `pkg/authz/middleware.go`; Cedar cannot narrow that. agentgateway R0 is narrower. None of these methods
   reaches wiki content.

d. **Row membership** (4d) is expressible in neither.

## 6. Validation done, and what is not confirmed

- JSON and YAML parse (YAML after substituting `{{STUGA_MCP_URL}}`, which is not valid YAML as a bare
  placeholder). Largest Cedar policy is 505 bytes.
- Cedar: parsed and evaluated with `cedar-go` using a small program that rebuilds ToolHive's context
  (`arg_` prefix, `_present` for non-scalars, numbers as decimals, deny on any error). 97 cases I wrote from
  the brief (granted calls, wrong object, wrong action, wrong workspace, missing or non-scalar argument, all
  20 tools with no arguments) gave the expected decision. Caveats: the Go toolchain here is too old for
  cedar-go 1.9.2 (ToolHive's pinned version), so this ran on cedar-go **1.8.0**; and it exercises my model of
  ToolHive's context, not ToolHive itself.
- CEL: **not executed** (no Rust dependencies available offline). Checked by reading v1.7.0 source via
  `git show v1.7.0:...`; the checkout is 223 commits newer, so I relied only on what the tag contains:
  - `mcp.methodName`, `mcp.tool.name`, `mcp.tool.arguments` at route level:
    `crates/agentgateway/src/proxy/httpproxy.rs` (`set_mcp_cel_context`) and `MCPInfo::from_request` in
    `crates/agentgateway/src/mcp/mod.rs`; `schema/cel.md`.
  - `mcpAuthorization` sees the tool name but no arguments: `crates/agentgateway/src/mcp/rbac.rs` (`validate`).
  - Rule forms `allow` / `deny` / `require`, allowlist default and error-as-false:
    `crates/agentgateway/src/http/authorization.rs`, `eval_bool` in `crates/agentgateway/src/cel/types.rs`.
  - `mcp.policies.authorization` and `mcp.policies.mcpAuthorization` in the short `mcp:` form: `schema/config.md`.
  - `has`, `all` over map keys, `in`, `startsWith`: `crates/cel-fork/cel/src/parser/macros.rs`, `functions.rs`
    (a test there runs `all` over map keys).
- Not confirmed in source:
  - `x in [list literal]` has no test I could find in the fork; only the `@in` operator constant
    (`crates/cel-fork/cel/src/common/ast/operators.rs`). If it fails, the rules deny everything (fail closed);
    the fallback is `k == "a" || k == "b"`.
  - How the fork compares a string with a non-string using `==` (false or error). Either denies.
  - Duplicate JSON keys in `arguments`: agentgateway keeps the last one (serde_json); I did not trace
    ToolHive's parser beyond its doc statement that ambiguous envelopes are rejected. Whether Stuga reads
    the same duplicate as the gateway is outside both policies.
  - A client that opens the optional GET stream or sends DELETE at session end gets a 403 from
    agentgateway. The brief describes POST-only traffic, so I left these refused.
