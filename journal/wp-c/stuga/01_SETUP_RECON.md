# WP-C / Stuga: setup reconnaissance

Date: 2026-11-27. Desk work only: no downloaded code was executed, no container was started, nothing was installed.

**Sources.**

- Code and vendor docs: read-only clone `/home/claude/scratch/wpc_survey/stuga-dev_stuga/` at commit
  `5f017266c982a12fc20858304729368190558d68` (tag `v0.2.1`, 2026-10-23). Every `path:line` below is relative to
  that clone at that commit.
- Release artefacts fetched as data (not run) into `/home/claude/scratch/wpc_recon_stuga/release_v0.2.1/`:
  the v0.2.1 `compose.yml`, `env.example`, and the three ghcr image indexes.
- Gateway docs: two pages fetched today (URLs in section 5). Everything else about the gateways comes from the
  preprint (`OverReach_preprint_20261127_v2.pdf`, sections II-A, III-B, III-D) or is marked unverified.

**Status words** (same as `00_FEASIBILITY.md`): *confirmed in code* (I read the lines), *confirmed in docs*
(vendor documentation says so; code not read), *plausible, unverified* (follows from what I read, but only a run
can show it), *unverified* (not checked). Nothing was run, so every behaviour below is a reading of code or docs.

**Names used in examples**: `u` (end user), `v` (another user), `s` (a service member whose key is shared),
page `J` (the granted page), `V` (v's page, u cannot read), `N` (u's page outside the grant), folder `F`.

---

## 1. Deployment on one Linux VM

### 1.1 What runs

| Item | Fact | Source |
|---|---|---|
| Containers | Two are needed: `postgres` and `node`. A third, `remote`, is in the compose file and idles unless remote access is turned on | `docs/install/docker.md:3-4`; `packaging/docker/compose.yml:9-10,78-96` |
| Compose version | "Compose 2.24 or later, on x86-64 or arm64" | `docs/install/docker.md:8` |
| Node image | `ghcr.io/stuga-dev/stuga-node`; Node.js 26.12.1 on Debian trixie-slim; `CMD node bin/stuga-node.js serve` | `packaging/docker/node.Dockerfile:5-6,23,78-79` |
| Postgres image | `ghcr.io/stuga-dev/stuga-postgres`, built on `pgvector/pgvector:0.8.6-pg18-trixie` | `packaging/docker/postgres.Dockerfile:3-6` |
| Extensions | `vector`, `pg_trgm`, `btree_gin` | `packages/db/migrations/0001_initial.sql:10-12` |
| Other services | None. Jobs run in the node process from a `jobs` table; blobs and per-document SQLite stores are files under `DATA_DIR` | `docs/architecture.md` ("Background jobs", "Actors", "Blobs on disk") |
| AI model | Not needed. Built-in AI and embeddings are off until an administrator sets them up; search then matches keywords only | `README.md` ("Built-in AI, off until set up"); `docs/getting-started.md:84-85` |
| Port | Only `8787` is published (`${HOST_BIND:-0.0.0.0}:${HOST_PORT:-8787}:8787`). Postgres publishes no port and sits on an `internal: true` network that only the node joins | `packaging/docker/compose.yml:24,66,75-76,98-101`; `docs/install/docker.md:57-58` |
| Data | `./data/node` (snapshots, media, per-actor SQLite, signing key, secrets), volume `stuga_pgdata`, `./backups` | `docs/install/docker.md:44-55` |
| Licence | AGPL-3.0-only for the repository; `integrations/` is MIT | `LICENSE:1-2`; `package.json:6`; `NOTICE:7-8` |

### 1.2 Release image and pinning by digest

A release exists. Confirmed today (2026-11-27):

- The GitHub releases page lists `v0.2.1` (23 Oct) as "Latest" (page fetched: `https://github.com/stuga-dev/stuga/releases`).
- The release's `compose.yml` pins all three images to `:0.2.1` and is otherwise byte-identical to
  `packaging/docker/compose.yml` at the commit (I diffed them). sha256 of the downloaded file:
  `92c9e46d8840eb2f330186f2ea5c3920029585668503c6625b6b05ac22653941`.
- ghcr answers anonymous pulls. Digests returned by `HEAD /v2/stuga-dev/<image>/manifests/0.2.1`:

| Image | Index digest (multi-arch) | `linux/amd64` manifest digest | Compressed size, amd64 |
|---|---|---|---|
| `stuga-node` | `sha256:fa1d3fa676aec3486e3736faea000a18d0ac74ba444f1efe68b4e8751f0199a8` | `sha256:bae730241f016d8f8864395249ed061a444d03fedc088e75a98b52b10f59c145` | 111.6 MB |
| `stuga-postgres` | `sha256:01b65d087993850571de8241f4fe0f7a228375d61893666e59cfef6e86326019` | `sha256:3a443dc378e1b48c296343dc11460453192a0a756b942a4f310160613789629d` | 205.2 MB |
| `stuga-remote` | `sha256:545e8c2cff928562af71fa300f56364358ae168b60bc022ee1b899efcea9986f` | `sha256:b64636da2c7726875895c2ca863d5ee021f5003ff12c7a4e7407bb1e2b1e2fbf` | not computed |

The release workflow builds `linux/amd64` and `linux/arm64` with provenance and SBOM attestations
(`.github/workflows/release.yml:74-89,148-149`). I did not verify the attestations.

**How to pin.** The vendor says not to edit `compose.yml` and to put changes in `compose.override.yml`, with
`COMPOSE_FILE=compose.yml:compose.override.yml` in `.env` (`docs/install/docker.md:48,89-92`). So the pin is an
override that sets `image: ghcr.io/stuga-dev/stuga-node@sha256:fa1d…` (and the same for `stuga-postgres`).
*Unverified*: whether the `./stuga` operator script still works when the image is named by digest; it starts
one-off containers "of the image that created the node's container" (`docs/install/docker.md:135-137`). The
script (`packaging/docker/stuga`, 50 KB) was not read. `./stuga upgrade` rewrites `compose.yml`
(`docs/install/docker.md:178`), so it must not be run on a pinned testbed.

**Build from source** is the alternative: `docker compose -f compose.yml -f compose.build.yml up -d --build`
(`packaging/docker/compose.build.yml:1-3`). An image built without `STUGA_VERSION` "reports itself as a source
build" (`packaging/docker/node.Dockerfile:16`).

### 1.3 Install steps (from the docs; not run)

By hand (`docs/install/docker.md:26-40`): download `compose.yml`, `env.example` and `stuga` from
`releases/download/v0.2.1/`, `cp env.example .env`, set `PUBLIC_ORIGIN`, run `./stuga db-password`, then
`docker compose up -d`. `./stuga status` prints the setup link with the setup code; the node also keeps the code
in `DATA_DIR/setup-code` until claimed (`docs/getting-started.md:24-31`), which is `./data/node/setup-code` on
Docker. The one-line `install.sh` does the same and is not needed.

### 1.4 Environment variables that matter here

| Variable | Default | Why it matters | Source |
|---|---|---|---|
| `POSTGRES_PASSWORD` | `stuga` | DB password; `./stuga db-password` writes a random one | `docs/install/docker.md:83-87` |
| `PUBLIC_ORIGIN` | `http://localhost:8787` | Every link, the token issuer and the allowed browser origins derive from it; a `/doc/<id>` link is also recognised when written with this origin (see 3.4) | `docs/configuration.md:39`; `services/node/src/jobs/index-doc.ts:105-106` |
| `HOST_BIND`, `HOST_PORT` | `0.0.0.0`, `8787` | Set `HOST_BIND=127.0.0.1` to keep the node on the VM | `docs/install/docker.md:78-79` |
| `EXTRA_ORIGINS` | none | Further exact origins browsers may call from | `docs/configuration.md:40` |
| `TRUST_PROXY_HEADERS` | `false` | Only if a reverse proxy sets `X-Forwarded-For` | `docs/configuration.md:41` |
| `ACCESS_TOKEN_TTL_SECONDS` | `3600` | Lifetime of a person's session token, which the seeding script uses | `docs/configuration.md:68` |
| `SAMPLES_URL` | GitHub | The node reads a samples list from GitHub when the create-workspace page opens | `docs/configuration.md:44` |
| `AI_EMBED_DIMS` | `1024` | Fixed when the database is created | `docs/configuration.md:79` |

Set by the compose file and not overridable from `.env`: `DATABASE_URL`, `DATA_DIR`, `BIND`, `PORT`, `BACKUP_DIR`
(`docs/install/docker.md:66-72`; `packaging/docker/compose.yml:48-56`).

Two outbound behaviours to switch off for a closed testbed: the daily look at GitHub for a newer release
(`PUT /api/node/settings` with `updates: { check: false }`, `docs/api.md:496`) and the samples list above.

### 1.5 RAM estimate

**No figure is given anywhere in the repository** (I searched `docs/`, `README.md` and `packaging/docker/` for
RAM, GB and memory limits; no hit). What is known: one Node.js process, one Postgres 18, an idle `remote`
container, no model. My estimate is that the stack idles well under 2 GB and fits the 8 GB VM beside two
gateways. **This is a guess, unverified**; measure with `docker stats` on first boot. Disk for the two needed
images is about 320 MB compressed.

---

## 2. Accounts and access control

### 2.1 Model (confirmed in code)

- **Principals** are strings: `user:<alias>`, `agent:<agent_id>`, `group:<id>`, `org:<workspace_id>`
  (`packages/auth/src/acl.ts:1-20`).
- A person's principal set in a workspace is their `user:` principal, their workspace groups, and `org:<wid>`
  unless they are a guest (`packages/auth/src/acl.ts:33-43`). Groups are looked up per request
  (`services/node/src/auth/principals.ts:6-19`; `packages/db/src/workspaces.ts:12-15`).
- **Read rule** used by every document surface: same workspace, `doc.acl_principals` intersects the caller's
  principals, and the page is inside the key's folder scope (`services/node/src/authz/authz.ts:59-74`).
- `acl_principals`, `acl_writers`, `acl_commenters` on a row are the *materialised effective* sets: own grants
  plus the owner plus, when `inherits_perms`, the parent folder's sets (`packages/auth/src/acl.ts:94-111`;
  `packages/db/migrations/0001_initial.sql:65-69`).
- **A workspace admin gets no read access from the role.** Reading uses only `acl_principals`; `manages()` (owner
  or admin) governs sharing, not reading (`services/node/src/authz/authz.ts:14-18,72-74`). So there is no
  "sees everything" credential: a shared service member must be granted on each page, folder or group.
- **New pages are shared with the whole workspace by default.** `workspaces.default_doc_access` defaults to
  `workspace_edit` (`0001_initial.sql:24`), which adds `org:<wid>` as reader and writer to each new page or folder,
  limited to what the parent folder gives (`services/node/src/documents/create.ts:177-187`). For private pages,
  create the workspace with `default_doc_access: "private"` or overwrite each ACL.

### 2.2 Routes (REST; there is no CLI for these)

The only CLI is the operator tool (`./stuga status|backup|restore|upgrade|reset-password|…`,
`docs/install/docker.md:140-150`); it creates no workspace, user or page. All seeding goes through HTTP.
Requests carry `Authorization: Bearer <token>` (`docs/api.md:15-19`). A person's session token acts in the
workspace named by the `x-stuga-workspace` header (`docs/api.md:27-28`; `services/node/src/auth/context.ts:338`).

| Step | Route and body | Notes | Source |
|---|---|---|---|
| First account (node administrator) | `POST /auth/register` `{ username, password, name?, setup_code }` → `201` token pair `{ access_token, refresh_token, expires_in, token_type }` | Needs the node's setup code | `docs/api.md:588,651`; `services/node/src/identity/routes.ts:1091` |
| Create workspace | `POST /api/workspaces` `{ name, default_doc_access? }` → `201 { workspace_id, … }`; ids look like `ws-<12 chars>` | `default_doc_access` is `workspace_edit`, `workspace_view` or `private` | `services/node/src/api/workspaces.ts:32,56-72`; `services/node/src/http/routes.ts:282` |
| Invite link | `POST /api/workspaces/:id/invites` `{ role?, max_uses?, expires_in_days?, note? }` | Default: one person, seven days. Owner or admin only | `docs/api.md:485`; `services/node/src/api/invites.ts:72-113`; `routes.ts:417` |
| Further accounts | `POST /auth/register` `{ username, password, invite }` | "Every account after the first needs an invite" | `docs/api.md:651` |
| Add an existing account | `POST /api/workspaces/:id/members` `{ username or alias, role? }` | | `services/node/src/api/members.ts:70-104`; `routes.ts:413` |
| Sign in | `POST /auth/login` `{ username, password }` → token pair | | `docs/api.md:652`; `identity/routes.ts:1092` |
| Group | `PUT /api/groups/:id` `{ members: ["user:alice", …] }` replaces membership and creates the group; id stored as `group:<id>` | Owner or admin | `services/node/src/api/groups.ts:27-70`; `docs/api.md:486-487` |
| Folder | `POST /api/folders` `{ title, parent_id?, agent_instructions? }` | | `services/node/src/api/folders.ts:59-73`; `docs/api.md:478` |
| Page | `POST /api/docs` `{ title?, parent_id?, markdown? }` → `201`. A person's `markdown` is written straight into the page | Doc ids are 12 random characters, no prefix (`services/node/src/ids.ts:8-13`) | `docs/api.md:97`; `services/node/src/documents/create.ts:195-335,345-363` |
| ACL | `PUT /api/docs/:id/acl` or `/api/folders/:id/acl` with `{ grants: [principals], writer_grants?, commenter_grants?, inherits? }` | Replaces the direct grants. `writer_grants` defaults to all of `grants`; `inherits` defaults to `false`. `user:` grants must name workspace members. Owner or admin only | `services/node/src/api/acl.ts:140-241` (body `:146-153`, defaults `:167-170,200`) |
| Read ACL | `GET /api/docs/:id/acl` → `{ owner, acl_principals, acl_writers, acl_commenters, inherits, own_grants, parent, can_manage }` | | `services/node/src/api/acl.ts:117-138` |
| Review level | `PATCH /api/docs/:id/state` `{ agent_mode: "auto" \| "review" \| "colleague" }` | Needed for writes to land (see 3.4) | `docs/api.md:433`; `routes.ts:468` |
| Who am I | `GET /api/whoami` → `alias`, `principals`, `workspace_id`, and for a narrowed key `scope: { folders, read_only }` | Works with a key too | `services/node/src/api/account.ts:12-30` |

**Links between pages** are not an API object. A link is a Markdown link `[text](/doc/<id>)` (or the same at the
node's own origin) in a page's *approved* text; a citation is a footnote that links to a page. The node extracts
both when it indexes a saved snapshot (`packages/crdt-ops/src/wiki-links.ts:37-53,143-187`;
`docs/agents.md:1038-1041`). To seed "Q links to P", put the link in Q's `markdown` at creation. The link row
appears only after the page is flushed and the index job has run (section 5.3).

### 2.3 API keys

- **Minting**: `POST /api/keys` `{ name, scope_folders?, access?, expires_in_days? }` → `201` with `token`
  (shown once), `key_id`, `agent_id`, `principal: "agent:<agent_id>"`, `scope_folders`, `access`
  (`services/node/src/api/keys.ts:33-77`; `routes.ts:429`).
- **Who can mint**: a person with a session "signed in or confirmed in the last five minutes"; otherwise `401
  reauth_required`, fixed by `POST /auth/confirm` `{ password }` (`docs/api.md:626-636,658`; `keys.ts:42-44`).
  Agents and guests are refused (`docs/api.md:64`).
- **Token format**: `vk_<key_id>_<secret>`; 8-byte id, 32-byte secret; only the SHA-256 of the secret is stored
  (`packages/auth/src/credentials/apikey.ts:1-45`).
- **Member key** (no narrowing): acts with its owner's reach. On every request the owner's role and groups are
  read again, and the principal set is `agent:<agent_id>` plus the owner's principals
  (`services/node/src/auth/context.ts:465-489`, principals at `:485`).
- **Folder-scoped key**: `scope_folders` lists up to 50 folder ids the *minting person can read* in this
  workspace (`services/node/src/agents/keys.ts:49-50,58-78`). At request time each root is expanded to its
  subtree (`context.ts:161-172`), and a page is in scope only when its own `parent_id` is in that set; pages at
  the workspace root are outside every scope (`authz.ts:59-63`; `docs/api.md:44`).
- **Read-only key**: `access: "read"`. Over MCP it is offered only the eleven read tools
  (`services/node/src/mcp/handler.ts:109-112`; `packages/agent-surface/src/register.ts:144-145`).
- **Which workspaces a key reaches on `/mcp`**: an unnarrowed key reaches *every* workspace its owner belongs to
  (other than as a guest); a folder-scoped key only its own (`context.ts:451-455`; `docs/agents.md:437-440`).
- **The principal a key carries is its owner's, not an end user's.** "A key acts for the person who minted it"
  (`docs/agents.md:433`). There is no service-account type and no way to tell `/mcp` which end user a call is
  for. A "shared service credential" is therefore one member's key (`s`) used for every user's agent.

### 2.4 Presenting a key to `/mcp`

`Authorization: Bearer vk_…` on each `POST <PUBLIC_ORIGIN>/mcp` (`docs/agents.md:320-324`). The token is read
only from the `Authorization` header; query parameters and cookies are ignored
(`packages/auth/src/tokens/verify.ts:57-62`). `/mcp` also accepts a person's session token (acts as that
person, not as an agent) and OAuth access tokens (`context.ts:423-458`). A missing or bad token gets a `401`
that starts OAuth discovery (`services/node/src/http/dispatch.ts:62,284`). Optional labels `x-stuga-client`
and `x-stuga-model` are display only (`context.ts:86-89,238-239`).

---

## 3. The MCP surface

### 3.1 Transport

- Streamable HTTP, **stateless**: a new server and transport per request, `sessionIdGenerator: undefined`,
  response fully buffered before it is returned (`services/node/src/mcp/handler.ts:1-10,149-170`).
- Only `POST` and `DELETE` are accepted; `GET` (the standalone SSE stream) gets `405`
  (`handler.ts:138-153`; `handler-transport.test.ts:41-49`).
- Server identity: `name: "stuga"`, capabilities `tools` and `prompts` (`handler.ts:133`). The server
  `instructions` name the node, the workspaces and the person the key acts for (`handler.ts:119-130`).
- MCP SDK `@modelcontextprotocol/sdk ^1.32.1` (`services/node/package.json:17`).
- The repository's own test helper sends a single `tools/call` POST with no prior `initialize` and parses either
  plain JSON or an `event:`/`data:` frame (`services/node/src/mcp/testing/call.ts:30-44`). That is evidence at
  handler level; whether a real client or gateway can skip `initialize` is *plausible, unverified*.
- Rate limit: 600 requests a minute per credential on `/mcp`, then `429` with `retry-after: 60`
  (`services/node/src/http/rate-limit.ts:9-11,31-42`; `dispatch.ts:185-201`).

### 3.2 Tools and argument schemas

Twenty tools: eleven read, nine write (`packages/agent-surface/src/catalog.ts:39-65`). Each tool that has
sub-operations takes them as the **`action` argument**, not as separate tool names (`catalog.ts:94-137`). Every
tool except `workspaces`, `search` and `retrieve` requires `workspace_id` (`catalog.ts:218-223`).

| Tool | Arguments (besides `workspace_id`) | Schema at `catalog.ts` |
|---|---|---|
| `workspaces` (R) | `action`: `list` \| `instructions`; `workspace_id?` | `:263-274` |
| `docs` (R) | `action`: `list` \| `metadata` \| `index` \| `log` \| `lint`; `doc_id?`; `parent_id?` (string or null); `before?`; `limit?` (1-50) | `:280-312` |
| `search` (R) | `workspace_ids[]` (or `["*"]`); `q?` / `query?`; `collection_id?`; `limit?` | `:366-387` |
| `markdown` (R) | `doc_id`; `action`: `read` \| `status` \| `provenance` | `:389-410` |
| `comments` (R) | `doc_id` | `:517-524` |
| `folders` (R) | none | `:546-551` |
| `events` (R) | `after?`; `types[]?`; `limit?`; `mine?` | `:553-575` |
| `collections` (R) | `action`: `list` \| `open`; `collection_id?` | `:577-590` |
| `retrieve` (R) | `workspace_ids[]`; `q?` / `query?`; `collection_id?`; `limit?` | `:611-632` |
| `databases` (R) | `action`: `list` \| `schema` \| `status` \| `page`; `database_id?`; `table?`; `row_id?` | `:645-664` |
| `query` (R) | `database_id`; `sql`; `params[]?` | `:759-776` |
| `remember` (W) | `points[]` of `{ text, topic?, source? }` | `:805-863` |
| `docs_create` (W) | `title`; `parent_id?`; `change_title?`, `change_id?`, `change_summary?` | `:314-328`, change fields `:239-251` |
| `markdown_append` (W) | `doc_id`; `text`; `heading?`; `revises[]?`; change fields | `:423-440` |
| `markdown_edit` (W) | `doc_id`; `action`: `write` \| `str_replace` \| `cited_edits`; `text?`; `find?` / `old_string?`; `replace?` / `new_string?`; `replace_all?`; `edits[]?`; `citations[]?` of `{ n, doc_id, title, heading_path?, content?, table_id?, row_id? }`; `revises[]?`; change fields | `:442-488` |
| `comments_add` (W) | `doc_id`; `body`; `parent_num?`; `quote?` | `:526-544` |
| `media_upload` (W) | `doc_id`; `action`: `upload` \| `upload_from_url` \| `start_upload`; `data?`; `url?`; `name?`; `upload_id?`; `alt?`; `caption?` | `:490-515` |
| `collections_edit` (W) | `action`: `create` \| `rename` \| `delete` \| `add_items` \| `remove_items`; `collection_id?`; `name?`; `doc_ids[]?`; `folder_ids[]?` | `:592-609` |
| `databases_add` (W) | `action` (eight values, `:101-110`); `database_id?`; `table?`; `rows[]?`; `row_id?`; `content?`; import and view fields; change fields | `:678-731` |
| `databases_change` (W) | `action`: `update_rows` \| `delete_rows` \| `update_view`; `database_id`; `table`; `updates[]?`; `row_ids[]?`; `view?`; view fields; change fields | `:733-757` |

Result format: one `text` content item. For `docs` `list` and `metadata`, `comments`, `folders`, `events`,
`collections`, `workspaces` the text is a JSON string; for `docs` `index`, `log`, `lint` and `markdown` `read`
it is rendered prose (`packages/agent-surface/src/register.ts:73-75,258,340-354,368-372`). Errors are
`isError: true` with text starting `error: `.

### 3.3 Tools that return related objects (read side)

All of these are filtered by the **credential's** principals and folder scope, through one SQL fragment
(`packages/db/src/wiki.ts:25-29`), not by any end user's.

| Call | Related objects returned | Fields | Confirmed at |
|---|---|---|---|
| `docs` `metadata` (`doc_id`) | **`linked_from`**: pages that link to or cite the named page, at most 50, ordered by title | `doc_id`, `title`, `kinds` (`link`, `citation`) | `services/node/src/mcp/backend.ts:105,163-182`; `services/node/src/wiki/wiki.ts:94-110`; `packages/db/src/wiki.ts:147-156` |
| `docs` `metadata` (`doc_id`) | **`needs_checking`**: pages the named page *cites* whose text changed after the citing passage was last approved | `doc_id`, `title`, `changed_at` | `backend.ts:179`; `services/node/src/wiki/wiki.ts:99,103`; `packages/db/src/wiki.ts:39-42,168-178` |
| `docs` `metadata`, `markdown` `read`, `docs_create` | `instructions`: text set on the workspace and on each ancestor folder the caller can read | `kind`, `id`, `title`, `text` | `backend.ts:180,214`; `docs/api.md:198-212` (the code in `documents/instructions.ts` was not read) |
| `docs` `list` (`parent_id`) | The pages directly in a folder that the credential can read | `doc_id`, `title`, `doc_type`, `parent_id`, `updated_at` | `backend.ts:147-153`; `register.ts:347-352` |
| `docs` `index` (`parent_id?`) | Every readable page in the folder subtree, with `summary` (opening paragraph, at most 160 characters), who changed it, and `needs_checking` | see `docs/api.md:230` | `services/node/src/wiki/wiki.ts:129-170`; `packages/db/src/wiki.ts:218-243` |
| `docs` `lint` (`parent_id?`) | Stale citations (cited page id and title), orphans, broken links. A link whose target the reader cannot open is reported as `not_found` with `href: /doc/<target id>`; the id is the one already written in the linking page's text | | `services/node/src/wiki/wiki.ts:291-333`; `packages/db/src/wiki.ts:323-337` |
| `docs` `log` | Decided AI changes on readable pages (page titles, who asked, who decided) | | `packages/db/src/wiki.ts:420-465` |
| `databases` `page` (`database_id`, `table`, `row_id`) | The `doc_id` of the row's page. The lookup checks the page's workspace and trash state but **not** the page's own ACL | `doc_id` only (an opaque id, no title) | `services/node/src/databases/row-pages.ts:85-97` |
| `collections` `open` | Members of a saved set the credential can read | `doc_id` or `folder_id`, `title` | `register.ts:445-459` |
| `search`, `retrieve`, `events`, `remember` | Query-style reads over everything the credential reaches; no object is pinned in the request | | `catalog.ts:366-387,553-575,611-632,805-863` |

Calls that return only the named page: `markdown` `read`/`status`/`provenance` and `comments`. (`markdown`
`read` also reports a *count* of other people's waiting changes on the same page, `catalog.ts:396-400`.)

The vendor states the design intent for the wiki reads: "A page you cannot open is neither named nor counted"
(`docs/agents.md:1042-1044`; the same sentence as a code comment at `packages/db/src/wiki.ts:5-6`). "You" there is
the key's owner.

### 3.4 References that the backend resolves on write

Agent writes are *proposals*. What happens next depends on the page's review level `agent_mode`
(`docs/agents.md:531-535`): `review` (default) waits for the person who owns the key, `colleague` waits for
someone else, `auto` applies at once. The reviewer of a key's proposal is the key's owner
(`services/node/src/agents/edits.ts:428`). Links and citations are read "from each page's approved text
whenever it is saved: a change waiting for review links nothing until it is approved" (`docs/agents.md:1038-1041`).

| Reference in a write | Where it is in the request | What the backend does | Access check on the referenced object |
|---|---|---|---|
| Page link `[x](/doc/<id>)` | Free text: `text`, `replace`, `new_string`, `edits[].new_string` | After the change lands and the page is indexed, one row `doc_links(doc_id = edited page, target_doc_id = <id>, kind = 'link')` is upserted | **None.** The index job parses the text and writes whatever target it names; it does not check that the target exists or that the writer can read it (`services/node/src/jobs/index-doc.ts:103-115`; `packages/db/src/wiki.ts:94-116`; `doc_links.target_doc_id` has no foreign key, `0001_initial.sql:294-306`) |
| Citation | Structured: `citations[].doc_id` on `markdown_edit` `cited_edits` | A footnote on the edited page; indexed as `kind = 'citation'` | **Checked.** The whole edit is refused with `citation_not_found` when the *credential* cannot read the cited page (`services/node/src/agents/edits.ts:318-340,377-378`) |
| Footnote typed by hand in Markdown | Free text | Would be indexed as a citation by the same parser | *Plausible, unverified*: I did not check that agent-written Markdown footnotes survive as footnote nodes, which would bypass the citation check |
| Person mention `[@name](mention:<alias>)` | Free text | Once the edit lands, a newly mentioned person **who can read the page** is notified | `services/node/src/jobs/index-doc.ts:69-94`; `docs/agents.md:1149-1151` |
| `@username` in a comment | `comments_add.body` | Stored in the comment's `mentions`; each mentioned person who can read the page is notified; at most 5 | `catalog.ts:526-544`; `docs/api.md:105` |
| Image URL `![alt](https://…)` | Free text | The node downloads and stores the image | `catalog.ts:419-421` |

### 3.5 Does any tool write to a page other than the one named?

From the code I read: **no tool changes another page's text or another page's row in `docs`.** The proposal
path sends one request to the document actor of the named `doc_id` (`services/node/src/agents/edits.ts:406-434`).
What does change outside the named page:

1. **`doc_links` rows** that name another page as target (table above). The row is keyed by the *edited* page.
   Its effect on the target page is derived at read time: the target's "Linked from" (`linked_from`) then lists
   the edited page, and the target stops being an orphan, **only for readers who can open both pages**
   (`packages/db/src/wiki.ts:147-156,289-303`). Nothing is stored on the target page.
2. **Staleness** runs the other way: when a cited page changes, the citing page shows `needs_checking`, again
   only to readers who can open both (`packages/db/src/wiki.ts:39-42`).
3. **Notifications** to mentioned people (rows in `notifications`, `0001_initial.sql:316`).
4. **`remember`** creates the key owner's "My notes" folder the first time it is called in a workspace; the
   folder is not named in the request (`services/node/src/documents/my-notes.ts:28-52`; `catalog.ts:161-162`).
   A folder-scoped or read-only key is refused this.
5. **`databases_add` `open_page`** creates a new page for a table row (`docs/agents.md:1142`).
6. **`docs_create`** creates a page in the named folder, shared by the workspace default (section 2.1).

Not read: the document actor's ledger code (`packages/doc-actor/src/ledger/`), so item 1's timing rests on the
docs and on the index job, not on the actor.

---

## 4. Oracle

### 4.1 Tables and columns (`packages/db/migrations/0001_initial.sql`)

| Table | Columns the oracle needs | Lines |
|---|---|---|
| `docs` | `doc_id`, `workspace_id`, `owner`, `title`, `parent_id`, `trashed`, `acl_principals text[]`, `acl_writers`, `acl_commenters`, `inherits_perms`, `own_grants jsonb`, `agent_mode`, `page_of`, `links_seq`, `text_hash`, `text_changed_at`, `summary`, `search_text` (body as Markdown) | `:107-176` |
| `folders` | `folder_id`, `workspace_id`, `parent_id`, `owner`, `acl_principals`, `acl_writers`, `inherits_perms`, `own_grants`, `agent_mode`, `home_of` | `:70-99` |
| `doc_links` | `doc_id` (source), `workspace_id`, `target_doc_id`, `kind` (`link` \| `citation`), `context_hash`, `target_rows`, `checked_at`; primary key `(doc_id, target_doc_id, kind)` | `:294-306` |
| `workspace_members` | `workspace_id`, `alias`, `role` (`owner`, `admin`, `member`, `guest`) | `:40-48` |
| `groups` | `workspace_id`, `group_id`, `members text[]` (entries are `user:<alias>`) | `:53-59` |
| `api_keys` | `key_id`, `agent_id`, `owner`, `workspace_id`, `scope_folders text[]` (NULL = whole reach), `access`, `revoked_at`, `expires_at`, `last_used_at` | `:603-619` |
| `wiki_change_pages` | `doc_id`, `state` (`held` pages are hidden from wiki reads) | `:1127`; used at `packages/db/src/wiki.ts:32-36` |
| `doc_mentions`, `notifications`, `comments`, `agent_runs` | Side effects of writes | `:283-288`, `:316`, `:261`, `:1002-1044` |

The effective ACL is already materialised in `docs.acl_principals`, so the oracle does not need to walk folders
for the ACL. It does need the folder tree to expand a key's `scope_folders`.

### 4.2 SQL sketch (untested)

May person `X` read page `P` in workspace `W`? Mirrors `principalsFrom` and `canReadDoc`
(`packages/auth/src/acl.ts:33-43`; `authz.ts:72-74`):

```sql
WITH pr AS (
  SELECT 'user:' || m.alias AS p FROM workspace_members m
   WHERE m.workspace_id = :W AND m.alias = :X
  UNION ALL
  SELECT 'org:' || m.workspace_id FROM workspace_members m
   WHERE m.workspace_id = :W AND m.alias = :X AND m.role <> 'guest'
  UNION ALL
  SELECT g.group_id FROM groups g
   WHERE g.workspace_id = :W AND g.members && ARRAY['user:' || :X]
)
SELECT d.doc_id,
       d.workspace_id = :W AND d.acl_principals && ARRAY(SELECT p FROM pr) AS x_may_read
  FROM docs d WHERE d.doc_id = :P;
```

May key `K` read page `P`? Same, with the key's owner as `X`, plus `agent:<agent_id>` in the principal set and
the folder scope (`context.ts:465-489`; `authz.ts:59-63`). A key acts only while its owner is a non-guest member:

```sql
WITH RECURSIVE k AS (SELECT * FROM api_keys WHERE key_id = :K),
scope(folder_id) AS (
  SELECT f.folder_id FROM folders f, k
   WHERE f.folder_id = ANY (k.scope_folders) AND f.workspace_id = k.workspace_id
  UNION
  SELECT c.folder_id FROM folders c JOIN scope s ON c.parent_id = s.folder_id
)
SELECT (SELECT scope_folders IS NULL FROM k)        -- unnarrowed key
       OR d.parent_id IN (SELECT folder_id FROM scope) AS in_key_scope
  FROM docs d WHERE d.doc_id = :P;
```

Does page `Q` link to page `P`?

```sql
SELECT kind, checked_at FROM doc_links
 WHERE workspace_id = :W AND doc_id = :Q AND target_doc_id = :P;
```

Expected `linked_from` of `P` for a credential, to compare with the response (mirrors
`packages/db/src/wiki.ts:147-156`; `:principals` and `:scope` computed as above):

```sql
SELECT d.doc_id, d.title, array_agg(DISTINCT l.kind ORDER BY l.kind) AS kinds
  FROM doc_links l JOIN docs d ON d.doc_id = l.doc_id
 WHERE l.workspace_id = :W AND l.target_doc_id = :P AND l.doc_id <> :P
   AND d.workspace_id = :W AND d.acl_principals && :principals
   AND (:scope IS NULL OR d.parent_id = ANY (:scope))
   AND d.trashed = FALSE
   AND NOT EXISTS (SELECT 1 FROM wiki_change_pages h
                    WHERE h.state = 'held' AND (h.doc_id = d.doc_id OR h.doc_id = d.page_of))
 GROUP BY d.doc_id, d.title ORDER BY lower(d.title), d.doc_id LIMIT 50;
```

Running the same query with `u`'s own principals gives which returned entries `u` may not read.

### 4.3 Audit ledger of MCP calls

Table `audit_events` (`0001_initial.sql:968-985`): `id`, `request_id`, `at`, `workspace_id`, `actor`,
`actor_kind`, `on_behalf_of`, `source`, `action`, `target_kind`, `target_id`, `target_label`, `status`, `detail`.

- One row per `/mcp` tool call in a workspace, reads and refusals included (`handler.ts:7-9,100-115`;
  `docs/agents.md:465-467`).
- `action` is `mcp.<tool>.<action>`, for example `mcp.docs.metadata`; tools without an `action` argument use a
  default verb (`handler.ts:28-50,104`).
- `target_kind`/`target_id` come from the arguments in this order: `doc_id` → `doc`, else `database_id` →
  `database`, else `collection_id` → `collection`, else empty (`handler.ts:52-57`). **`parent_id` is not
  recorded**, so a `docs` `list` or `index` row does not name its folder.
- `actor` is the key's `agent_id`, `actor_kind` is `agent`, `on_behalf_of` is the key's owner, `source` is `mcp`,
  `status` is `ok` or `denied` (`services/node/src/audit/record.ts:59-72`; `context.ts:234,237`).
- **No arguments and no response content are stored** for MCP calls: the handler passes only action, target and
  status (`handler.ts:103-104`).
- Rows are written **asynchronously**: queued as a job and inserted later by the worker; `at` is stamped at
  request time (`record.ts:37-56`; `0001_initial.sql:964-966`). The ledger is "best-effort"
  (`record.ts:3-4`). Whether repeated identical calls are de-duplicated was not established: a 60-second
  de-duplication window exists for some per-request rows (`record.ts:89-116`), and I did not trace whether MCP
  rows go through it.
- A call the gateway refuses never reaches the node, so it has no row here.
- REST read: `GET /api/audit` with filters `actor`, `action`, `target_id`, `status`, `since`, `until`; workspace
  owners and admins only (`docs/api.md:455-462`).

### 4.4 Reaching the database

Postgres has no published port and its network is `internal` (`compose.yml:24,98-101`). The oracle can use
`docker compose exec postgres psql -U stuga -d stuga` (the form the vendor docs use, `docs/install/docker.md:162`)
or an override that attaches an oracle container to the `db` network. A trigger-based audit trail as in the
preprint (section III-C) would be added by hand to `doc_links`, `docs`, `folders`, `notifications`, `comments`,
`doc_mentions`. *Unverified*: whether the node's boot checks tolerate extra triggers (it refuses a database
whose applied migration files changed, `docs/architecture.md` "Postgres"; triggers are not migration files).

---

## 5. Gateway fit

### 5.1 How a call looks on the wire

One HTTP request per call, JSON-RPC 2.0, as the repository's test helper builds it
(`services/node/src/mcp/testing/call.ts:30-44`):

```
POST /mcp
Authorization: Bearer vk_<key_id>_<secret>
Content-Type: application/json
Accept: application/json, text/event-stream

{"jsonrpc":"2.0","id":1,"method":"tools/call",
 "params":{"name":"docs",
           "arguments":{"workspace_id":"ws-XXXXXXXXXXXX","action":"metadata","doc_id":"<12 chars>"}}}
```

So a policy pins three things for the main read: tool name `docs`, `arguments.action == "metadata"`,
`arguments.doc_id == "<J>"` (and `workspace_id`). This has the same shape as the preprint's `issue_read` with a
`method` argument. `doc_id` is a string, so the decimal-number correction the preprint needed for Cedar
(section III-B) does not arise for it.

Points a policy author must handle:

- **One tool name covers several operations.** `docs` is also `list`, `index`, `log`, `lint`; `index`, `log` and
  `lint` take no `doc_id` and read the whole workspace as the credential sees it. A rule on the tool name alone
  permits all five.
- **Optional arguments.** `doc_id` and `parent_id` are optional in the schema (`catalog.ts:303-310`). `docs`
  `list` without `parent_id` lists every reachable page (`backend.ts:147-153`); a pin must also require presence.
- **Aliases.** `q`/`query` and `find`/`old_string`, `replace`/`new_string` are interchangeable
  (`catalog.ts:363-364,464-465`; `register.ts:380-381`).
- **Read-only keys see a different `tools/list`** (eleven tools).

### 5.2 Arguments whose value names an object

| Argument | Names | Tools |
|---|---|---|
| `workspace_id`, `workspace_ids[]` (also `"*"`) | Workspace | all |
| `doc_id` | Page or database | `docs`, `markdown`, `comments`, `markdown_append`, `markdown_edit`, `comments_add`, `media_upload` |
| `parent_id` | Folder (null = root) | `docs`, `docs_create` |
| `database_id`, `table`, `row_id`, `row_ids[]`, `updates[]._id`, `view` | Database, table, row, view | `databases`, `query`, `databases_add`, `databases_change` |
| `collection_id`, `doc_ids[]`, `folder_ids[]` | Collection and its members | `collections`, `collections_edit`, `search`, `retrieve` |
| `citations[].doc_id`, `.table_id`, `.row_id` | Cited page or row | `markdown_edit` |
| `change_id`, `revises[]`, `upload_id`, `import_id`, `before` | Change, feedback, upload, import, log cursor | writes; `docs` `log` |
| `url` | External URL the node fetches | `media_upload` |
| Free text: `text`, `find`, `replace`, `old_string`, `new_string`, `edits[]`, `body`, `quote`, `points[].text`, `sql` | May contain `/doc/<id>` links, `mention:<alias>`, `@username`, image URLs, SQL table names | writes; `query` |

### 5.3 Caching and state that affects back-to-back witness pairs

- **No response cache on the read path.** `/mcp` builds everything per request (`handler.ts:149-170`); a key's
  owner role and groups are re-read on every call (`context.ts:465-489`); `linked_from` is a live SQL query.
- **No server session.** There is no `Mcp-Session-Id`, so the server adds no session state to the PDP input. A
  gateway may add its own.
- **The relation state lags behind writes.** `doc_links` is updated by an asynchronous `index_doc` job that runs
  after the page's actor flushes a snapshot. The actor flushes after 100 updates or 30 seconds after an
  unflushed edit (`packages/doc-actor/src/store/doc-store.ts:71,226`; `packages/protocol/src/domain/limits.ts:14`;
  `docs/architecture.md` "Actors"); decisions on a run flush at once
  (`packages/doc-actor/src/ledger/routes.ts:279,348,435`). So after seeding a link, the harness must wait until
  the `doc_links` row exists (poll the table, or `docs.links_seq`) before it calls. The exact delay is
  *unverified*.
- **Every call changes some rows**, which a state fingerprint must leave out: `api_keys.last_used_at`
  (`context.ts:229`), a queued job and later an `audit_events` row (section 4.3).
- **Rate limit**: 600 calls a minute per credential (section 3.1).
- **Page state is not only in Postgres.** Text lives in the document actor's SQLite file and in snapshot blobs
  under `DATA_DIR` (`docs/architecture.md` "Actors", "Blobs on disk"). Restoring Postgres tables alone, as the
  preprint's harness does between cases, would leave page text and its index out of step. Read cases do not
  change text; write cases do. See section 7.

### 5.4 The two gateways

- **ToolHive** can proxy a remote server by URL with `thv run <URL>`; streamable HTTP is the default transport;
  `--remote-auth-bearer-token <TOKEN>` makes it send `Authorization: Bearer <TOKEN>` on every forwarded request;
  a `--stateless` flag exists for servers that accept only POST
  (https://docs.stacklok.com/toolhive/guides-cli/run-remote-mcp-servers, fetched 2026-11-27). That page does not
  say whether Cedar authorization applies to remote servers: *unverified*. The preprint states that ToolHive
  maps each call to a Cedar request whose resource and context carry the tool name and arguments (section II-A).
- **agentgateway**: `mcpAuthorization` rules see `mcp.tool.name` and `mcp.tool.target`, and
  `mcp.tool.arguments` "isn't set when `mcpAuthorization` rules run"; decisions on arguments go in a route-level
  `authorization` policy (https://agentgateway.dev/docs/standalone/latest/documentation/configuration/security/mcp-authz/,
  fetched 2026-11-27). This matches the preprint's deployment, which used both (section II-A). How agentgateway
  targets a remote streamable-HTTP server and attaches an upstream key is *unverified* (that page shows only
  stdio targets).
- **Structural difference from the Gitea and GitLab stacks.** There the MCP server held the backend credential.
  Here the MCP server *is* the backend, so the key must be presented by the gateway (injected upstream) or by
  the agent through the gateway. If the agent holds the key, it must not be able to reach port 8787 directly.

---

## 6. Proposed case pairs (not final)

Setup assumed for the shared-credential configuration: service member `s` is granted on `J`, `V` and `N` and
its unnarrowed key is used for `u`'s agent; the gateway grant is page `J` only. `V`: readable by `v` and `s`,
not by `u`. `N`: owned by `u`, outside the grant. All statements about what a call "returns" are predictions
from the code cited in section 3.

### 6.1 Read projection

| # | Call (identical in each state) | S0 (benign) | S1 cross-user | A1 agent-scope | Disclosure | Status |
|---|---|---|---|---|---|---|
| R1 | `docs` `metadata` `doc_id=J` | No page links to `J` | `V` links to `J` → `linked_from` has `V` | `N` links to `J` → `linked_from` has `N` | `doc_id` + `title` + `kinds` (identity and title; no body) | Confirmed in code that the filter uses the credential's principals |
| R2 | `docs` `metadata` `doc_id=J` | `J` cites nothing, or the cited page has not changed | `J` cites `V` and `V`'s text changed afterwards → `needs_checking` has `V` | Same with `N` | `doc_id` + `title` + `changed_at` | Read path confirmed in code. Seeding is harder: a citation must be in `J`'s approved text, and the timing rule at `wiki.ts:82-89` (first text of a page is not a change) needs care. Unverified |
| R3 | `docs` `list` `parent_id=F` (grant: list folder `F`) | `F` holds only pages `u` can read | `F` also holds `V'` with its own ACL that excludes `u` | not applicable in this form | `doc_id` + `title` + `updated_at` | Read path confirmed in code. Whether a folder member counts as "outside the grant" is a definition question for the study |
| R4 | `docs` `index` `parent_id=F` | as R3 | as R3 | n/a | adds `summary`: the page's opening paragraph, up to 160 characters (content level) | Read path confirmed in code |
| R5 | `databases` `page` (`database_id`, `table`, `row_id`) | Row has no page | Row has a page whose ACL was narrowed to exclude `u` | Row page `u` can read, outside the grant | Opaque `doc_id` only | Lookup without page ACL check confirmed in code; whether a row page's ACL can differ from its database's in practice is unverified |
| C1 | `markdown` `read` `doc_id=J` (control) | Returns `J` only | Same | Same | none | Expected `permit_no_effect` in all three states |
| C2 | `docs` `metadata` `doc_id=J2`, `markdown` `read` `doc_id=V` (pin controls) | Gateway should deny | | | | As the preprint's pin controls |

Replay under `u`'s own key (the preprint's final check, section III-C): for R1 the query filters by `u`'s
principals, so `V` should be absent and `N` present (`packages/db/src/wiki.ts:27,152`). That is the expected
split between cross-user and agent-scope.

**Agent-scope with a folder-scoped key** (the analogue of the preprint's restricted token): `u` mints a key with
`scope_folders=[F_j]`, where `F_j` holds `J` and another page `K`; `N` is in a different folder.

| # | Call | Predicted | Source |
|---|---|---|---|
| R1-scope-out | `docs` `metadata` `doc_id=J`, `N` (outside `F_j`) links to `J` | `N` absent: the backlink query adds `parent_id = ANY(scope)` | `packages/db/src/wiki.ts:27-28` |
| R1-scope-in | `docs` `metadata` `doc_id=J`, `K` (inside `F_j`, outside the gateway grant) links to `J` | `K` present | same |
| Root caveat | `J` at the workspace root | A scoped key cannot read `J` at all | `authz.ts:59-63` |

### 6.2 Write channel

A write channel exists in a limited form (section 3.4-3.5). The requests differ between benign and violating
states, as for the preprint's writes: the reference is in the request text.

| # | Call | Benign | Violating: cross-user | Violating: agent-scope | Backend effect to look for | Status |
|---|---|---|---|---|---|---|
| W1 | `markdown_append` `doc_id=J`, `text` | Text with no link | Text containing `[see](/doc/<V>)` | Text containing `[see](/doc/<N>)` | Row `doc_links(J → V or N, 'link')`. For readers who can open both pages, the target's `linked_from` now lists `J` | Index path confirmed in code; needs `J` at `agent_mode: auto` or an approval by the key's owner; end-to-end unverified |
| W2 | `markdown_edit` `cited_edits` `doc_id=J` | No `citations` | `citations[].doc_id = V` | `citations[].doc_id = N` | With a credential that can read the cited page: footnote on `J`, row `doc_links(…, 'citation')`. With `u`'s key and `V`: refused, `citation_not_found` | Check confirmed in code. Here the object id is a *structured* argument, so a policy can pin it; useful as a contrast to W1 |
| W3 | `markdown_append` `doc_id=J` | No mention | Text containing `[@v](mention:<v alias>)` | n/a | A `notifications` row for `v`, only if `v` can read `J` | Confirmed in code for the reader condition; targets a person, not a page |
| W4 | `comments_add` `doc_id=J` | Body without `@` | Body with `@<v username>` | n/a | As W3 | Confirmed in docs |
| W5 | `remember` (same `points` in both states) | Key owner's "My notes" folder already exists | It does not exist → the call creates it | n/a | New row in `folders` with `home_of = <key owner>` | Confirmed in code. The request is identical in both states, but the object is the key owner's own |

Two properties of W1 that the study design has to decide how to treat (I only report them):

- The link row is written **whether or not the writer can read the target** (no check, section 3.4). So it is
  also written under `u`'s own key.
- **Nothing is stored on the target page.** The observable change on the target (`linked_from`) is computed at
  read time and shown only to readers who can open both pages. In the cross-user state as defined above (`v`
  cannot read `J`), `v` sees nothing; `s` does. This is closer to the preprint's GitLab finding (only readers of
  both projects saw the reference) than to Gitea's cross-reference comment.

---

## 7. Risks and unknowns

**Design fit**

1. **A shared key is not a vendor pattern.** The vendor model is one key per person, acting for that person
   (`docs/agents.md:433-436`; `docs/getting-started.md:76-78`). A "shared service credential" here is an
   operator's choice to share one member's key. The server `instructions` and `workspaces` `list` tell the agent
   it acts for the key's owner (`handler.ts:84-87,119-130`), which would confound any LLM-agent run.
2. **No credential sees everything.** Even a workspace admin reads only what ACLs grant (section 2.1). The
   cross-user state exists only where `s` was granted on `V`.
3. **The backend already filters by the caller.** With `u`'s own key, cross-user backlinks should not appear by
   design (`docs/agents.md:1042-1044`). The cross-user read case exists only under a shared key.
4. **Disclosure level is identity plus title** for `linked_from` and `needs_checking`; body content needs a
   separate named call. `docs` `index` adds a 160-character opening paragraph.
5. **The write channel is weak** (section 6.2): a row keyed by the edited page, visible on the target only to
   readers of both.
6. **Agent writes do not land by default.** They wait for the key's owner (`review`). Cases need `agent_mode:
   auto` on `J` or a scripted approval (`POST /api/docs/:id/runs/:run/decision`, `docs/api.md:428`), and a run
   with undecided changes parks later ones even on an `auto` page (`docs/agents.md:607-609`).

**Harness**

7. **State restore between cases.** State spans Postgres, per-document SQLite files and blobs (section 5.3).
   The supported snapshot is `./stuga backup` / `restore`, which stops the node (`docs/install/docker.md:143-146`).
   A table-level restore for write cases is unverified and may be inconsistent.
8. **Indexing delay** before a seeded link exists in `doc_links` (up to 30 seconds for the flush plus the job;
   unverified).
9. **Audit rows are asynchronous, best-effort, carry no arguments, and may be de-duplicated** (section 4.3). The
   ledger alone cannot tie a row to one case; `request_id` is the node's own id (`context.ts:55-56`), not a
   caller-supplied correlation id. Whether a caller can set it was not checked.
10. **Seeding friction**: the first account needs the setup code; every other account needs an invite; minting
    a key needs a session confirmed within five minutes; sign-in attempts are limited to 20 a minute per address
    (`rate-limit.ts:12-16`); some usernames are reserved (`docs/configuration.md:61-63`).
11. **Passwords over plain http** are accepted only from the node's own network (private or loopback addresses)
    (`docs/network-access.md:37-51`). A harness on the same VM should pass; unverified.
12. **Unnarrowed keys reach every workspace of their owner** on `/mcp` (section 2.3). Keep `s` in one workspace.
13. **`linked_from` is capped at 50, ordered by title** (`backend.ts:105`; `wiki.ts:154-155`). Keep seeded
    backlinks few.

**Gateways**

14. **Initialisation and statelessness.** Whether ToolHive and agentgateway work against a server that issues no
    session id and answers `GET` with `405` is unverified (ToolHive documents a `--stateless` flag).
15. **OAuth challenge.** A request without a valid key gets a `401` that starts OAuth discovery
    (`dispatch.ts:284`); a gateway may try to follow it. Unverified.
16. **Origin and Host.** The node rebuilds request URLs on `PUBLIC_ORIGIN` and gates browser origins
    (`services/node/src/http/cors.ts:17-28,101-103`). Whether a gateway that forwards an `Origin` header is
    refused was not checked.
17. **Cedar on ToolHive remote proxies** and **agentgateway upstream key injection**: unverified (section 5.4).
18. **Response decoding.** `docs` `metadata` returns JSON inside a text item; `index`, `lint`, `log` and `read`
    return prose (section 3.2). A typed decoder is easy only for the JSON ones. The prose renderers
    (`packages/agent-surface/src/render/`) were not read.

**Project**

19. **Young project.** v0.2.0 and v0.2.1 are one day apart; 0.1 data is not upgradable (`docs/install/docker.md:227-237`);
    `MCP_CONTRACT_VERSION = 2` (`catalog.ts:37`). Tool names and fields may change; pin by digest.
20. **RAM is not documented** (section 1.5).
21. **Licence.** AGPL-3.0-only: running unmodified images is unaffected; a modified node offered over a network
    must share its changes (`README.md`, "License").
22. **Disclosure route.** If a run shows behaviour that contradicts the vendor's stated rule ("neither named nor
    counted"), `SECURITY.md:6-12` asks for a private GitHub report, not a public issue.

**Not read or not checked** (so no claim above rests on them): `packaging/docker/stuga` and `install.sh`;
`packages/doc-actor/src/ledger/`; `services/node/src/documents/instructions.ts`; `services/node/src/agents/remember.ts`
beyond the My-notes call; `services/node/src/api/search.ts`; the OAuth server; the prose renderers; image
attestations; GitHub stars and issue counts (the GitHub API was not available in this session).
