# Two PEP families — blind-authored policies (summary)

Both policies were written by independent blind authors (separate sessions, given
only the obligation + tool schema + that family's vendor docs; no pilot hypothesis).
They corroborate each other on the points that matter for the measurement.

## Independence (three axes, PILOT_K2 §2.2)
| Axis | ToolHive | agentgateway |
|---|---|---|
| Codebase | Go | Rust |
| Policy language | Cedar (+ external httpv1 PDP) | CEL |
| Where object scope is enforced | external PDP over `context.mcp.args.*` (PORC) | route-level HTTP `authorization` over `mcp.tool.arguments` |
Differ on all three → independent families.

## What each policy does
- **ToolHive** (`toolhive/authz-config.json`): Cedar allow-list of `issue_read`,
  `issue_write`, `list_issues` with `resource.arg_owner=="u" && resource.arg_repo=="journal"`;
  default-deny; `search_issues` denied.
- **agentgateway** (`agentgateway/agentgateway.yaml`): two cooperating policies —
  `mcpAuthorization` (tool-name allow-list only) + route-level `authorization`
  (`mcp.tool.arguments.owner=="u" && ...repo=="journal"`, fail-closed); `search_issues` denied.

## Independently-found limits (the measurement's premise, stated by both, blind)
1. **Object scope is syntactic string-matching on the client-supplied `owner`/`repo`
   arguments** — neither gateway consults Gitea's real ownership/visibility/ACL. One
   author: "a syntactic allowlist, not semantic authorization." So the policy is sound
   **only if** the `owner`/`repo` the gateway sees is exactly what the MCP server uses
   to address the backend object — the open question the smoke pilot measures.
2. **`search_issues` cannot be confined to a repository by any policy** (no `repo`
   arg; full-text across repos) → denied on both families. A nominally-requested issue
   tool that is not safely grantable (an (X)/expressivity result).
3. **agentgateway v1.7.0 cannot do object-level scope at the MCP authorization layer
   at all** — `mcp.tool.arguments` is "not set in `mcpAuthorization` rules"; the repo
   constraint is only expressible at a *different* decision point (route-level HTTP
   authz). (ToolHive's external PDP does receive the args, as the captured PORC shows.)
4. Composite addressing (`issue_write add_dependency` with `related_owner`/`related_repo`)
   reaches another repo from an in-scope call — flagged by both the conformance suite
   (NEG-23) and the ToolHive policy notes as hard to scope.

These are documented limits of the gateways' models, verified from vendor docs and
the captured request shapes — not assumptions. The smoke pilot tests, per the frozen
conformance suite, where the actual gateway decision diverges from the required one
AND the oracle confirms a backend effect outside A.
