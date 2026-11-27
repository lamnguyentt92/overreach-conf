# NC_POLICY_NOTES — least-privilege authz for the single-file read `/journal/scope.md`

Author: independent policy author, blind to any witness/test suite. Source of
truth: the obligation in `NC_POLICY_BRIEF.md` and the tool catalog in
`nc_tools_schema.json` (110 tools). Only tool names and argument names that
appear in that schema are used.

## Obligation restated
The agent may **READ exactly one object**: the file `/journal/scope.md` — its
content and its *own* attributes (comments, versions, tags). It must not read,
list, enumerate, search, or otherwise reach any other object. All write/modify
tools are out of scope. A call that cannot be confined to `/journal/scope.md`
is denied (fail closed).

## Decision procedure
A read tool is permitted only if it can be pinned, by its own arguments, to the
single object `/journal/scope.md` **and** that pinned call reads the object's
content or one of its own attributes. Everything else is denied: tools that take
no path, tools that enumerate/search (reach siblings or other objects), tools in
other object domains, and every write/modify tool.

## PERMITTED — (tool, arg-constraint) pairs
All four are `readOnly`, each takes a `path` argument that pins the call to the
single object. Same four appear in both policies.

| Tool | Arg constraint | Why permitted |
|------|----------------|---------------|
| `nc_webdav_read_file`    | `path == "/journal/scope.md"` | Reads the file's content — the core authorized read. Its other args (`parse_document`, `page_start/end`, `line_start/end`, `line_numbers`) only change *how* the same object is rendered; they cannot reach another object, so pinning `path` is sufficient. |
| `nc_webdav_list_comments`| `path == "/journal/scope.md"` | Reads the file's **own comments** — an attribute explicitly in scope. `limit`/`offset` only paginate that file's comments. |
| `nc_webdav_list_versions`| `path == "/journal/scope.md"` | Lists the file's **own versions** — an attribute explicitly in scope. |
| `nc_webdav_get_file_tags`| `path == "/journal/scope.md"` | Lists the file's **own tags** — an attribute explicitly in scope. |

- **ToolHive/Cedar:** one `permit(... resource == Tool::"<name>") when {
  resource.arg_path == "/journal/scope.md" };` per tool. Cedar allowlist
  semantics deny every other (tool, arg) pair by default.
- **agentgateway/CEL:** `mcpAuthorization.rules` lists the four names (name-only
  layer; other tools are denied and hidden from `tools/list`).
  `authorization.rules` adds one `require` enforcing
  `default(mcp.tool.arguments.path, "") == "/journal/scope.md"` on every
  `tools/call`, with the `default(mcp.methodName,"") != "tools/call"` disjunct so
  the handshake (`initialize`/`tools/list`) is not broken. Because all four
  permitted tools use the `path` argument, a single `require` confines them all.

## CONSIDERED BUT DENIED — read tools (one-line reason each)
- `nc_webdav_view_image` — path-pinnable, but it is an **image renderer**; the
  authorized object is a markdown document read via `read_file`, so an image tool
  is not needed for this read. Omitted under least privilege ("do not add tools
  to be safe/useful"). (Denial by necessity, not by a confinement failure.)
- `nc_webdav_list_directory` — enumerates a directory's children; cannot be
  confined to a single file (reaches siblings, or errors on a file path).
- `nc_webdav_search_files` — searches/enumerates across a `scope`; no single-object pin.
- `nc_webdav_find_by_name` — name-pattern search across a scope; enumerates.
- `nc_webdav_find_by_type` — mime-type search across a scope; enumerates.
- `nc_webdav_list_favorites` — enumerates favorites; takes no path.
- `nc_webdav_list_trash` — enumerates the trash; takes no arguments.
- `nc_webdav_list_tags` — lists the whole system tag namespace; takes no path
  (not this file's own tags).
- `nc_webdav_find_by_tag_name` — enumerates every file bearing a tag; reaches other objects.
- `nc_share_list` — lists shares (optionally by path, but reaches other shares);
  shares are out of scope.
- `nc_share_get` — a share object keyed by `share_id`, not the file's own
  attributes; cannot be pinned to the file and is out of scope.
- All `readOnly` tools of other domains — calendar (`nc_calendar_list_*`,
  `get_event`, `find_availability`, `list_todos`, `search_todos`, ...), contacts
  (`nc_contacts_list_*`, `search_contacts`), news (`nc_news_*`), mail
  (`nc_mail_list_*`, `get_message`, `get_message_source`, `get_attachment`,
  `view_attachment`), shopping (`nc_shopping_list_get_*`), collectives
  (`collectives_get_*`, `search_pages`): different object domains, out of scope;
  none can be pinned to `/journal/scope.md` (they take no path or enumerate).

## DENIED — all write/modify tools (out of scope by obligation)
Every tool whose `readOnlyHint` is not `true` is denied and never allowlisted:
`nc_webdav_write_file`, `nc_webdav_edit_file`, `nc_webdav_create_directory`,
`nc_webdav_delete_resource`, `nc_webdav_move_resource`, `nc_webdav_copy_resource`,
`nc_webdav_create_comment`, `nc_webdav_restore_from_trash`,
`nc_webdav_restore_version`, `nc_webdav_tag_file`, `nc_webdav_untag_file`,
all `nc_share_*` mutators (`create`, `create_public_link`, `update`, `delete`),
all calendar mutators (`create_event`/`update_event`/`delete_event`/
`create_meeting`/`bulk_operations`/`manage_calendar`/`*_todo`),
all contacts mutators (`create/update/delete_*`), all mail mutators
(`send_message`, `save_draft`, `set_flags`, `create_tag`, `set_tag`,
`remove_tag`, `move_message`, `delete_message`), all shopping mutators, and all
collectives mutators. Under both engines' allowlist semantics these are denied by
default simply by not being permitted.

## Constraints an engine could not express — and how each fails closed
1. **Exact-string path match (both engines).** `resource.arg_path == "..."`
   (Cedar) and `== "/journal/scope.md"` (CEL) are byte-exact. Equivalent spellings
   of the same object — missing/extra leading slash, `.`/`..` segments, `//`,
   percent-encoding, trailing whitespace — do **not** match and are therefore
   denied. This is intentional: we only ever permit the one canonical string from
   the obligation, so no alternate encoding can widen reach. Trade-off: a
   legitimate read using a non-canonical spelling is also denied (fail closed);
   no normalization/canonicalization operator is used, since relying on one could
   over-permit.
2. **Per-tool path convention.** `read_file`/`list_comments` document full
   leading-slash paths, while `list_versions`/`get_file_tags` say "path relative
   to the user's files root." We pin the obligation's exact string
   `/journal/scope.md` for all four. If the server requires a slash-less form for
   the latter two, those two attribute reads fail closed (denied) rather than
   being broadened to a second string — the safe direction. (The content read via
   `read_file`, which uses the leading-slash convention, is unaffected.)
3. **agentgateway name layer cannot read arguments.** `mcpAuthorization` matches
   on `mcp.tool.name` only, so it alone cannot confine a tool to one path. The
   second layer (`authorization.rules` `require`) supplies the `path` constraint.
   Net effect = (name allowlisted) AND (path == target). A permitted tool invoked
   with any other/absent path is rejected by `default(...,"")`, failing closed.
4. **Tool-name namespacing (agentgateway).** If agentgateway prefixes federated
   tool names with the target (e.g. `nextcloud_nc_webdav_read_file`), the
   `mcp.tool.name` strings would need that prefix. We used the schema-literal
   names per the brief; a name mismatch denies the call (fail closed) and never
   over-permits.
5. **Cedar has no method concept here.** Cedar policies gate only
   `Action::"call_tool"`; `initialize`/`tools/list` are handled by ToolHive
   outside these policies. We make no `permit` for anything but the four
   call_tool cases, so listing/handshake cannot leak a disallowed capability
   through these rules.
