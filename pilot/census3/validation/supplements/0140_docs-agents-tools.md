# Unit 140 (Stuga) — the tools section of the repository docs
The npm package forwards to the Stuga node. Source: github.com/stuga-dev/stuga, docs/agents.md, section
"The tools" (commit 5f017266), copied.

## The tools

`/mcp` registers twenty tools from `@stuga/agent-surface`, and runs them in-process over the
node's own code, through the same permission checks and run ledger as the REST routes. The stdio
server lists the node's tools as they are. Reads and writes are separate tools, and each carries MCP
annotations: `readOnlyHint`, `destructiveHint`, `idempotentHint` and `openWorldHint`. A client shows
them or acts on them, such as asking before a destructive call. They grant nothing: permissions and
the item's `agent_mode` decide what a call does.

**Reads.** Every one is read-only and idempotent.

| Tool | Actions and use |
|---|---|
| `workspaces` | `list` · `instructions`. The workspaces this connection reaches and the node each is on ([above](#one-connection-and-which-node-a-call-lands-on)), whom the connection acts for (`user`), and one workspace's instructions for agents. |
| `docs` | `list` · `metadata` · `index` · `log` · `lint`. `list` takes an optional folder (`parent_id`, null for the root). `metadata` includes this agent's `review` answer for the document, its `instructions`, `linked_from` and `needs_checking`. `index`, `log` and `lint` read [the wiki](#the-wiki). |
| `search` | Hybrid keyword and semantic search that returns documents, across `workspace_ids`, optionally within a collection. Each result says who last changed it and when, and what waits for approval, and `rows` lists the table rows that hold the query's words ([Asking](#save-to-stuga-and-ask-stuga)). |
| `markdown` | `read` · `status` · `provenance`. `read` lists the changes that wait for approval, then shows the document's instructions in a marked block, then the text with the waiting changes made through the connection laid over it. `status` reports what became of its edits. |
| `comments` | A document's comments. An `author` of `panel:<alias>` is that person's [in-app co-author](#questions-in-comments), and the agent's own comments carry `you: true`. |
| `folders` | The folders the credential can read in the workspace. |
| `events` | What changed in the workspace since `after`, optionally narrowed by `types`. Without `after` it starts from the newest event. |
| `collections` | `list` · `open`. The saved document sets of the credential's person, which `search` and `retrieve` can be scoped to. `open` lists the members the credential can read ([collections.md](collections.md)). |
| `retrieve` | The passages most relevant to a question across `workspace_ids`, with their sources, who last changed each and what waits for approval, optionally within a collection ([rag-cross-doc-qa.md](rag-cross-doc-qa.md)), and the table rows that hold the question's words. With embeddings off, the passages that hold the question's words. |
| `databases` | `list` · `schema` · `status` · `page`. `schema` returns tables, columns with their physical SQL names and `description` (what the column holds, written by the people here), saved views and the database's `instructions`. `page` returns the `doc_id` of a row's page, or null when it has none. |
| `query` | One read-only `SELECT` (SQLite dialect) against one database, with `?` parameters: the answer to a precise question over a table. At most 8 KB of SQL, 1,000 rows, 1 MB per value and five seconds of work. `WITH RECURSIVE` is refused, because a recursive query that never ends cannot be stopped. |

**Writes.** None but `remember` is idempotent. *Destructive* ones may replace or remove what exists;
*open-world* ones may make the node download an image or file from the web.

| Tool | Actions and use | Destructive | Open-world |
|---|---|---|---|
| `remember` | Save to Stuga: where each of 1 to 20 points belongs, a page or a table's row ([above](#save-to-stuga-and-ask-stuga)). It writes no text, and makes the person's [My notes](#my-notes) the first time. | no | no |
| `docs_create` | A document with a title, optionally in a folder. Returns its `instructions`, and its `change_id` when it is in a [change](#changes-one-piece-of-work-reviewed-as-one). | no | no |
| `markdown_append` | Adds text at the end of a document, or under `heading`, and touches nothing else. Under a heading it goes at the end of that heading's own text: before its first subsection when it has any (so under a page's title heading, in the page's opening), and the answer says where it went and names the subsections; else at the end of its section. A heading the page lacks is refused with the headings it has, or, on a page with none, a note to put the heading in the text. | no | yes |
| `markdown_edit` | `write` · `str_replace` · `cited_edits`. `write` replaces the whole document, `str_replace` swaps `find` for `replace` (one occurrence, or all with `replace_all`; `old_string` and `new_string` are the same), and `cited_edits` makes several exact edits at once with citations that become footnotes, each of a page the caller can read or a row of a database they can read (`citation_not_found` otherwise). | yes | yes |
| `comments_add` | A comment on a document, a reply in a thread (`parent_num`), or a comment on a passage (`quote`, its exact text). It may mention at most 5 people, and those who can read the document are notified, as are the document's owner and, for a reply, the thread's people ([Agents in comment threads](#agents-in-comment-threads)). | no | no |
| `media_upload` | `upload` · `upload_from_url` · `start_upload`. Stores an image or any other file with a document, or a file with a database: from base64 of up to 3 MB with its `name`, from a public URL the node downloads, or, after `start_upload`, from the `upload_url` the caller sends it to itself, by `upload_id`. A document gets the Markdown that places it, an image shown and any other file a link that downloads; a database gets the link for a `files` cell. | no | yes |
| `collections_edit` | `create` · `rename` · `delete` · `add_items` · `remove_items`. `add_items` skips ids the credential cannot read and says how many. | yes | no |
| `databases_add` | `create_database` · `create_table` · `add_column` · `insert_rows` · `import` · `start_import` · `create_view` · `open_page`. `add_column` may set a column's `description`. `import` loads a whole CSV or JSONL file as one reviewable change, from its text in `content` or from an upload by `import_id`, so bulk data never passes through `insert_rows`. `start_import` returns an `upload_url` for a caller that can send the file itself, and the `import_id` to commit. `open_page` returns a row's page, a document read and edited like any other, and creates it the first time. | no | no |
| `databases_change` | `update_rows` · `delete_rows` · `update_view`. | yes | no |

Edits to a document's text and to a database are proposals. The writes that make or change a page or
a database take `change_title`, `change_id` and `change_summary`
([Changes](#changes-one-piece-of-work-reviewed-as-one)). Writing `![alt](https://…)` or a `data:`
URI through `markdown_edit` or `markdown_append` downloads and stores the image, behind the node's
outbound address checks. A mention of a person reads and writes as `[@username](mention:<alias>)`;
keep it as written, and once an edit lands, a newly mentioned person who can read the document is
notified. The answer to a proposal names the instructions that apply beyond the workspace's.

When a file is too large to carry, `import` hands the agent a link to the table's Import dialog to
give the person. A `files` column holds a row's attachments as links, one per line; an agent adds
one by storing the file with `media_upload` on the database and writing the link into the cell
through `databases_change`, a proposal like any other. The stdio server also takes a local `file`
for `import` and `upload` ([above](#the-stdio-server)).

### Searching several workspaces

`search` and `retrieve` take `workspace_ids`: from 1 to 50 ids from `workspaces` action `list`, or
`["*"]` for every workspace the connection reaches.

- Each workspace is searched on its own, under its own permissions. Scores from different workspaces
  do not compare, so the answers are merged by rank: each workspace's first result, then each one's
  second, and so on. Scores are left out.
- Each result names its `workspace_id` and carries a `url` that opens the document.
- `collection_id` narrows a search of exactly one workspace.
- `unavailable: [{ workspace_id, reason }]` lists each workspace the call could not cover: one the
  connection cannot use. The agent is told to say so and never to present the rest as complete.
  When the only workspace named fails, its reason is the tool's error.

### Read-only credentials

A read-only key, or a connection given **Read only**, is offered the eleven reading tools and the
Ask Stuga and Check Stuga prompts, and nothing else. The server instructions say that it may change nothing, and to tell the user what it
would change instead. `workspaces` action `list` reports `access: "read"`. A write tool it names
anyway is unknown to it, and the node's own read-only check stands behind that. Ask over REST is a
read too, and a read-only key keeps its own Ask threads ([api.md](api.md#read-only-keys)).

Two rules hold whatever a client does:

- Raw Yjs writes from an agent's socket are refused (`approval_required`). Proposals are the only way
  an agent changes content.
- A successful proposal is recorded even while review is pending. An agent that sees no change on
  re-read is looking at its own pending edits, not a lost write. The tool results say `Proposed` and
  tell the agent not to retry.
