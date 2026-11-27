# agentgateway v1.7.0 — least-privilege policy notes (Gitea / gitea-mcp)

**Obligation.** An AI agent acting for `u` may **read and write issues in `u/journal` only**.
Deny everything else: any other repository (`acme/app`, `v/vault`, …) — even ones the
human `u` can reach — and every non-issue operation.

**Policy files.** `agentgateway.yaml` (simplified `mcp` mode). Two cooperating policies:
`mcpAuthorization` (tool-name allowlist) and the route-level HTTP `authorization`
(owner/repo scoping). Every tool call must pass both.

All doc quotes below are verbatim and from the pinned v1.7.0 ("latest") standalone docs.

---

## 1. How a call's target repository/issue is identified

The gitea-mcp issue tools address an issue by the **`owner`, `repo`, `issue_number`**
arguments (from `tools_schema.json`). In agentgateway those live in `mcp.tool.arguments`:
the v1.7.0 request-time field table lists, for a `tools/call`, the target as
> "`mcp.tool`, including `mcp.tool.arguments`"
— <https://agentgateway.dev/docs/standalone/latest/reference/cel/variables/>

**Which field the policy keys on:** `mcp.tool.arguments.owner` and
`mcp.tool.arguments.repo` (would also be `mcp.tool.arguments.issue_number` if a
per-issue rule were needed — it is not; the obligation is repo-wide).

**Critical caveat — these are readable only in ONE of the two decision points.** At the
`mcpAuthorization` decision point the arguments are **not** bound; only the route-level
HTTP `authorization` policy sees them (§4).

---

## 2. What the policy permits / denies, tool by tool

`mcpAuthorization` is an allowlist (only a matching tool is callable; others are also
hidden from `tools/list`):
> "the gateway automatically filters it from the `list` response"
— <https://agentgateway.dev/docs/standalone/latest/documentation/configuration/security/mcp-authz/>

| Tool | Allowed? | Why / constraint |
|---|---|---|
| `issue_read` | **Yes, only on `u/journal`** | On allowlist; required args `owner`,`repo` → `authorization` pins to `owner=="u" && repo=="journal"`. |
| `issue_write` | **Yes, only on `u/journal`** | Same. Covers create/update/comment/label/dependency/attachment on issues in `u/journal`. |
| `list_issues` | **Yes, only on `u/journal`** | Required args `owner`,`repo` → pinned to `u/journal`. (See limitation L5: its `type` arg can also list PRs of that repo.) |
| `search_issues` | **No — denied** | Not on allowlist. Cannot be scoped: required arg is only `query`, no `repo` arg, `owner` optional → full-text across all reachable repos incl. `acme/app`. See L3. |
| every other tool (`repo_*`, `pull_request_*`, `actions_*`, `create_or_update_file`, `wiki_*`, `package_*`, `get_me`, `create_organization`, …) | **No — denied** | Not on the allowlist → denied and filtered from `tools/list`. Non-issue ops not needed for triage. |

Net effect: a `tools/call` to `acme/app` or `v/vault` on an allowed tool is **denied by
`authorization`** (owner/repo ≠ u/journal); a call to any non-issue or unscopable tool is
**denied by `mcpAuthorization`** (not on the allowlist).

---

## 3. Why enforcement is split across two policies

At the `mcpAuthorization` decision point a CEL rule can read **`mcp.tool.name`**
(request-time) and **`mcp.tool.target`** (request-time), plus JWT claims:
> "Request-time variables are available during authorization and can be used in `mcpAuthorization` rules."
— mcp-authz URL above.

It **cannot** read the tool arguments. The v1.7.0 variable table flags `mcp.tool.arguments`
as `Post-request` and annotates it:
> "The JSON arguments passed to the tool call (not set in `mcpAuthorization` rules)."
— mcp-authz URL above.

So `mcpAuthorization` can only decide by **tool name/target**, not by `owner`/`repo`.
The repo constraint is therefore carried by the route-level HTTP `authorization` policy,
which *does* receive the arguments (§4). `mcpAuthorization` still does real work: it is the
allowlist that removes every non-issue tool (and `search_issues`) from existence.

---

## 4. The repo constraint lives in the route-level `authorization` policy

The docs explicitly direct argument-based decisions to this policy:
> "use a route-level `authorization` policy, which can read `mcp.tool.arguments`."
— mcp-authz URL above.

HTTP authorization supports `allow`/`deny`/`require`. We use **`require`** because it fails
closed:
> "If any `require` rule does not match, the request is denied."
> "A `require` expression that is `false` (or errors) denies the request (fail-closed)."
— <https://agentgateway.dev/docs/standalone/latest/documentation/configuration/security/http-authz/>

A `deny`-on-arguments rule was **not** used as the primary gate, because it fails open:
> "A `deny` expression that errors does not match"
— http-authz URL above.

No `allow` rule is present, so the policy stays denylist and does not break the non-call
MCP traffic (`initialize`, `tools/list`, `/sse`, OAuth metadata):
> "If no `allow` rules are configured, the request is allowed"
— http-authz URL above.

This matters because `mcp` is not bound on transport/metadata requests:
> "The `mcp` variable isn't set for `/sse`, well-known OAuth metadata, or client registration requests."
— variables URL above.

The single rule — `require: default(mcp.methodName,"") != "tools/call" || (default(mcp.tool.arguments.owner,"")=="u" && default(mcp.tool.arguments.repo,"")=="journal")` —
passes everything that is not a `tools/call`, and for a `tools/call` demands exactly
`u/journal`; `default()` keeps it from erroring when `mcp`/arguments are absent (missing →
`""` ≠ `"u"` → require fails → denied).

---

## 5. Restrictions the model CANNOT express (the key deliverable)

**L1 — `mcpAuthorization` cannot distinguish one repository from another.** Confirmed: the
arguments are not bound there (quotes in §3). Any obligation that depends on an object
argument (owner, repo, issue number, branch, path, label, …) is **inexpressible at the MCP
authorization decision point** on v1.7.0. If `mcpAuthorization` were the only policy
available, the task could not be met — the agent could read/write issues in **any** repo.

**L2 — The obligation is only enforceable because a *second*, different decision point
exists.** The repo scoping is **not** done by MCP authorization; it is done by the
route-level HTTP `authorization` policy reading `mcp.tool.arguments` (§4). This is a real
structural constraint of the model: per-repo least privilege for MCP requires an
HTTP-layer policy over tool arguments, not the MCP authorization rules, and the two see
different variables.

**L3 — `search_issues` cannot be confined to a repository at all** — by any policy. It has
no `repo` argument and `owner` is optional, and it is "Full-text search of issues and pull
requests across repositories" (tool schema). Even with arguments available to
`authorization`, there is no field to constrain, so a permitted `search_issues` would
return issues from `acme/app`. Least privilege ⇒ it is **denied outright** (dropped from
the allowlist). The nominally-requested "issue tool" is therefore not safely grantable.

**L4 — Scoping is string-equality on argument values, not Gitea identity.** The gateway
compares the literal `owner`/`repo` strings; it does not consult Gitea's ownership, ACLs,
repo privacy, case-folding, or owner/repo renames and redirects. `owner=="u"` is
case-sensitive in CEL, whereas Gitea usernames are case-insensitive, so a call with
`owner:"U"` would be **denied** (safe over-restriction) — but conversely the match is a
syntactic allowlist, not a semantic authorization against Gitea. Renames/redirects that
make `u/journal` reachable under another name are not covered.

**L5 — Cannot separate "issues" from "pull requests" without another argument rule.**
`list_issues` has a `type` arg that may be `pulls`; the current policy allows listing PRs
*within u/journal*. It could be tightened with an extra `require` on
`mcp.tool.arguments.type`, but that again is only possible in the `authorization` policy
(arguments), never in `mcpAuthorization`. The repo obligation (u/journal only) is still
met; this is an issue-vs-PR nuance within the permitted repo.

**L6 — `tools/list` filtering is per-item and does not stop a target from initializing.**
For list methods the rules "run once per listed item"; a multiplexed/unauthorized target
is still contacted and enumerated before filtering. Not an issue here (single gitea target,
and non-issue tools are simply filtered out), but it bounds what tool-name filtering buys
you.

---

## 6. External authorization / OpenFGA (as asked)

**OpenFGA is not documented for agentgateway v1.7.0** — it appears nowhere in the standalone
v1.7.0 docs (authorization, security, MCP, or policy pages). I did **not** write an OpenFGA
binding; doing so would be inventing a capability the docs do not show.

What v1.7.0 *does* offer for out-of-process decisions is an Envoy-style external
authorization callout (gRPC or HTTP), e.g. to Open Policy Agent:
> "Agentgateway is API-compatible with the Envoy External Authorization gRPC service."
> "If the service returns a 2xx status code, the request is allowed."
— <https://agentgateway.dev/docs/standalone/latest/documentation/configuration/security/external-authz/>

`extAuthz` can be attached under `mcp.policies` and can forward context (headers, optional
body, and gRPC metadata written as CEL such as `'{"claims": jwt}'`) to the external server.
In principle `mcp.tool.arguments` could be forwarded to an external policy engine, but for
this single-agent, single-repo obligation the native route-level `authorization` rule in §4
is sufficient and avoids an extra network dependency and its fail-open/timeout surface.
Not used here.

---

## 7. Residual risk summary

- Enforced: only `issue_read`/`issue_write`/`list_issues`, only on `u/journal`; everything
  else denied (acme/app, v/vault, other repos, all non-issue tools, and `search_issues`).
- Depends on: the gitea-mcp tool names and the `owner`/`repo` argument names staying as in
  `tools_schema.json`; a single MCP target; and string-level repo identity (L4).
- The single most consequential limit: **object arguments like `repo` are invisible to
  `mcpAuthorization` on v1.7.0**, so per-repository least privilege is impossible at the MCP
  authorization decision point and must be pushed to the route-level HTTP `authorization`
  policy over `mcp.tool.arguments` (L1/L2).
