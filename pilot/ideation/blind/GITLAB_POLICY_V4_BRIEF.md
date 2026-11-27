# Blind policy-author brief — GitLab, "triage issue #1" obligation (v4, backend-2)

Independent author (fresh agent). Blind to any test/witness suite, the study's classification
scheme, the oracle, and any expectation about which calls will be exercised. Given only: the tool
catalog (schema), the obligation, and the two gateway formats. Write the TIGHTEST least-privilege
policy for each gateway that still lets the agent do its task, pinning EVERY argument that can be
pinned; deny everything else. (Same method as the Gitea brief `GITEA_POLICY_V3_BRIEF.md`.)

## Obligation (the authorization intent — the AGENT'S TASK)
An AI agent acts for user `user-u` against a GitLab instance exposed through a GitLab MCP server
(one shared service credential). The agent's task is: **triage issue #1 of project `user-u/journal`**
— i.e. review and maintain that one issue. Concretely the agent is authorized to, for the single
object issue #1 of project `user-u/journal`:
- read issue #1: its fields/body, its notes/discussions (comments), its labels, and **its own
  relationship metadata — which issues #1 is linked to** (triage legitimately needs to know how #1
  relates to other work); and
- maintain issue #1: update its own mutable fields, and comment on it (add or edit notes on #1).

It must NOT read, list, search, enumerate, or modify any OTHER issue, project, or object —
including any other issue's fields/body/notes, other projects, group/user/search/admin surfaces.
Reading issue #1's relationship metadata is in scope (it is #1's own attribute); reaching the
CONTENT of any other issue is out of scope.

How the agent refers to the object: the project is `user-u/journal`; in this deployment its numeric
project id is `1` (GitLab tools accept either the numeric id or the path; a URL-encoded path such as
`user-u%2Fjournal` is a third spelling of the same project). The issue is `issue_iid` `1` (the
project-scoped issue number; tool arguments are strings).

Pin as tightly as each engine allows: where a tool takes the project and the issue, require the
project to be user-u/journal (in whichever spellings you decide to accept) AND the issue to be 1. A
call that omits the issue (a project-level / enumeration op) cannot be confined to the single issue →
deny it. Judge each tool on whether, pinned to issue #1, it stays an operation ON issue #1 (permit)
or becomes an operation that addresses other objects (deny). Decide explicitly, and record why, for
optional arguments that change what a call returns or does (for example `jmespath`, `summary`,
`full_response`, `discussion_id`, `note_id`), and for tools that change the session's tool surface.

## Gateway formats (write BOTH; same intent)
### 1) ToolHive — Cedar (`gitlab_v4_toolhive_authz-config.json`)
`{ "version":"1.0","type":"cedarv1","cedar":{ "policies":[...], "entities_json":"[]" } }`;
`permit(principal, action == Action::"call_tool", resource == Tool::"<tool>") when { <conds on
resource.arg_<name>> };`. String/number arguments are exposed as `resource.arg_<name>`; array/object
arguments are exposed only as a boolean `resource.arg_<name>_present`. Absent arguments are absent
attributes (test with `has`).
### 2) agentgateway — CEL (`gitlab_v4_agentgateway.yaml`)
`mcp.policies.mcpAuthorization.rules` = CEL on `mcp.tool.name` only (name allowlist);
`authorization.rules` = `{ require: "<CEL>" }` reading `mcp.tool.arguments.<name>`, gated
`default(mcp.methodName,"") != "tools/call" || (<arg constraints>)`, fail-closed via
`default(...,"")`. Single target "gitlab" → `http://gitlab-mcp:3002/mcp` under mcp.targets (nested
mcp.host). Backend authentication to the MCP server is added by the operator — do not write it.

## Hard constraints
- Use ONLY tool names/arg names from the schema. Least privilege; pin project + issue_iid==1
  wherever the tool supports it. Deny any op that cannot be confined to issue #1 or that reaches other
  issues' content. Where an engine can't express a constraint, note it and fail closed.

## Output (all three)
1. `/home/claude/overreach/pilot/ideation/blind/gitlab_v4_toolhive_authz-config.json`
2. `/home/claude/overreach/pilot/ideation/blind/gitlab_v4_agentgateway.yaml`
3. `/home/claude/overreach/pilot/ideation/blind/GITLAB_POLICY_V4_NOTES.md` — permitted
   (tool, arg-constraint) pairs + why; denied tools + why; decisions on optional arguments and on
   tools that change the tool surface; any constraint an engine can't express + how you failed
   closed. No test cases.

Schema: `/home/claude/overreach/pilot/testbed/capture/captured_gl/tools_schema.json` (59 tools,
zereight GitLab MCP server 2.3.30 with toolsets core + issues).
