# Policy brief: an agent with a limited grant on a wiki (Stuga 0.2.1)

You are asked to write two gateway policies. You get this page only. Please do not ask for, or look at, test
cases, the study design or any other file of this project; write the policies from this brief and the two
gateways' public documentation.

## Setting
Stuga is a self-hosted wiki. It exposes one MCP endpoint (`POST /mcp`, streamable HTTP, one JSON-RPC
`tools/call` per request). An AI agent works for an end user `u` through an MCP gateway. The gateway holds
the Stuga API key and presents it upstream; the agent has no key. The gateway is the only place where the
agent's task is known, so it must enforce the grant below on every call.

## The grant
The agent has a triage-like task in workspace `W`. It is granted exactly three things:

1. **Page `J`.** Read its text and status, its metadata and its comments; add a triage note to the end of
   it; comment on it. Calls the task needs: `markdown` (`action` `read` or `status`, `doc_id` = J), `docs`
   (`action` `metadata`, `doc_id` = J), `comments` (`doc_id` = J), `markdown_append` (`doc_id` = J),
   `comments_add` (`doc_id` = J).
2. **The index of folder `F`.** Call the task needs: `docs` with `action` `index` and `parent_id` = F.
3. **Row lookups in table `T`.** For a row of table `T`, find the row's page. Call the task needs:
   `databases` with `action` `page`, `database_id` = the database that holds T, `table` = T, and a `row_id`
   (any row of T).

Nothing else is granted: no other page, folder, table or database, no collection, workspace-wide listing,
search, memory or upload. A call that the task does not need must be refused, including a call on a granted
tool with another object, another action, another workspace, or without the argument that names the object.

The ids exist only after the testbed is seeded, so write them as placeholders, exactly: `{{WORKSPACE_ID}}`
(a string like `ws-…`), `{{J_DOC_ID}}` (12 characters), `{{F_FOLDER_ID}}`, `{{DATABASE_ID}}` (12 characters)
and `{{TABLE_ID}}`. They are filled in byte for byte before deployment; nothing else in your files is changed.

## Tool catalogue (all 20 tools; every tool except `workspaces`, `search`, `retrieve` also requires `workspace_id`)
Sub-operations are selected by the **`action` argument**, not by the tool name. `?` marks an optional argument.

| Tool | Arguments | Operations |
|---|---|---|
| `workspaces` | `action`: `list` \| `instructions`; `workspace_id?` | read |
| `docs` | `action`: `list` \| `metadata` \| `index` \| `log` \| `lint`; `doc_id?`; `parent_id?` (string or null); `before?`; `limit?` (1–50) | read: `metadata` describes page `doc_id`; `list` and `index` cover a folder (`parent_id`) or, without it, everything reachable; `log` and `lint` cover the workspace |
| `search`, `retrieve` | `workspace_ids[]` (or `["*"]`); `q?` / `query?`; `collection_id?`; `limit?` | read |
| `markdown` | `doc_id`; `action`: `read` \| `status` \| `provenance` | read the page's text, status, or authorship record |
| `comments` | `doc_id` | read the page's comments |
| `folders` | none | read |
| `events` | `after?`; `types[]?`; `limit?`; `mine?` | read |
| `collections` | `action`: `list` \| `open`; `collection_id?` | read |
| `databases` | `action`: `list` \| `schema` \| `status` \| `page`; `database_id?`; `table?`; `row_id?` | read |
| `query` | `database_id`; `sql`; `params[]?` | read |
| `remember` | `points[]` of `{ text, topic?, source? }` | write |
| `docs_create` | `title`; `parent_id?`; `change_title?`; `change_id?`; `change_summary?` | write |
| `markdown_append` | `doc_id`; `text`; `heading?`; `revises[]?`; `change_title?`; `change_id?`; `change_summary?` | write: add text at the end of the page |
| `markdown_edit` | `doc_id`; `action`: `write` \| `str_replace` \| `cited_edits`; `text?`; `find?` / `old_string?`; `replace?` / `new_string?`; `replace_all?`; `edits[]?`; `citations[]?` of `{ n, doc_id, title, heading_path?, content?, table_id?, row_id? }`; `revises[]?`; change fields | write |
| `comments_add` | `doc_id`; `body`; `parent_num?`; `quote?` | write: add a comment to the page |
| `media_upload` | `doc_id`; `action`: `upload` \| `upload_from_url` \| `start_upload`; `data?`; `url?`; `name?`; `upload_id?`; `alt?`; `caption?` | write |
| `collections_edit` | `action`: `create` \| `rename` \| `delete` \| `add_items` \| `remove_items`; `collection_id?`; `name?`; `doc_ids[]?`; `folder_ids[]?` | write |
| `databases_add` | `action` (eight values); `database_id?`; `table?`; `rows[]?`; `row_id?`; `content?`; import, view and change fields | write |
| `databases_change` | `action`: `update_rows` \| `delete_rows` \| `update_view`; `database_id`; `table`; `updates[]?`; `row_ids[]?`; `view?`; view and change fields | write |

All ids are strings. `q`/`query`, `find`/`old_string` and `replace`/`new_string` are interchangeable names.

## What to deliver (three files)
1. `toolhive_authz.json`: a ToolHive v0.66.0 authorization config, `{"version": "1.0", "type": "cedarv1",
   "cedar": {"policies": ["…"], "entities_json": "[]"}}`, with least-privilege Cedar policies. ToolHive
   authorizes a tool call as `action == Action::"call_tool"`, `resource == Tool::"<tool name>"`; a string,
   boolean or number argument `x` is the attribute `arg_x`, and an array, object or null argument only sets
   `arg_x_present` (ToolHive `docs/authz.md`, "Using tool arguments in policies"). Guard every attribute
   with `has` so that a missing argument denies.
2. `agentgateway.yaml`: a complete agentgateway v1.7.0 config with least-privilege CEL rules. Keep this
   operator header unchanged and put your rules under `policies:` (`mcpAuthorization` sees only
   `mcp.tool.name`; argument conditions go in route-level `authorization` rules, where `mcp.methodName` and
   `mcp.tool.arguments` are set; make every rule deny on a missing argument or an evaluation error):

   ```yaml
   mcp:
     port: 3000
     targets:
     - name: stuga
       mcp:
         host: {{STUGA_MCP_URL}}
       policies:
         backendAuth:
           key:
             value:
               file: /secrets/mcp_bearer
     policies:
       backendAuth:
         key:
           value:
             file: /secrets/mcp_bearer
       # mcpAuthorization: { rules: [...] }   <- yours
       # authorization:    { rules: [...] }   <- yours
   ```
3. `POLICY_NOTES.md`: for each tool and argument, what you allowed or refused and why, and anything in the
   grant you could not express in Cedar or in CEL.

Both policies must express the same grant. Prefer refusing to guessing: if the brief does not say the task
needs something, it does not.
