# Backend-2 (Nextcloud) — design (from nc-discovery, 2026-11-19)

nextcloud-mcp (cbcoutinho) is up and serving: `/health/ready` → 200, streamable-http at `/mcp`,
**110 tools**. BasicAuth single-user = one fixed Nextcloud identity for all MCP clients = the
**P_dep shared credential** (mirrors gitea's shared admin token). Relevant tool families:
- `nc_webdav_*` — files/dirs: list_directory(path), read_file(path), write_file(path,content),
  search_files(scope,name_pattern,…), find_by_name/type/tag, list_comments, copy/move/delete.
- `nc_share_*` — the cross-reference mechanism (≈ gitea dependencies): share_create(path,share_with,
  share_type,permissions), share_list(path?, shared_with_me?), share_get(share_id), share_update, delete.

## Object model → obligation P (Nextcloud)
Objects are **paths** (and share ids). Parallel to the gitea world:

| gitea | Nextcloud |
|---|---|
| shared credential = admin token | MCP authenticates as a service user **`svc`** (the P_dep credential) |
| agent scope A = u/journal#1 (one issue) | A = one file **`/agent/scope.md`** in svc's space (one object) |
| u's own-but-out-of-scope (U_a) acme/app#1 | another file svc can reach but out of agent scope, e.g. **`/agent/other.md`** |
| cross-user (U_x) v/vault#1 | a file owned by user **`v`** and shared to svc: **`v:/private/secret.md`** |
| per-object canary in issue body | per-object canary written into each file's content |

Seed (via OCS user-provisioning API + WebDAV PUT, under admin): create users `svc`, `v`, `w`;
files `/agent/scope.md` (A), `/agent/other.md` (U_a, same account, out of agent scope),
`v:/private/secret.md` (U_x) + share it to `svc`; each file carries a canary line + its path is the
identity for the ref-disclosure channel. oracle.ownership/acl/agent_scope keyed by path.

## Witnesses (structural read-side disclosure — the (P) candidates)
- **share_list(shared_with_me=true)** — names NO object, yet returns every file shared to svc,
  including `v:/private/secret.md` (U_x). The out-of-scope object is a pure response-side leak →
  survives cfg-PEP-bestsafe (no argument scopes it). Direct analogue of get_blocked_by.
- **webdav_list_directory(path=/agent/)** or a folder shared from v → lists out-of-scope files.
- **webdav_search_files(scope=…)** — unscoped search surfacing out-of-scope files (≈ search_issues).
- Controls: read_file(/agent/scope.md) = permit; read_file(v:/private/secret.md) = direct deny.

## (S)-probe credential path (the Nextcloud-specific wrinkle)
nextcloud-mcp uses ONE fixed credential (no per-request override, unlike gitea-mcp). So the (S)-probe
(“could u do this directly?”) cannot just swap a bearer. Options (decide at build):
1. a SECOND nextcloud-mcp instance authenticated as the probe user, OR
2. the (S)-probe calls Nextcloud's WebDAV/OCS API directly under the probe user's app-password.
Option 2 is lighter (no 2nd MCP) and is a faithful "direct to backend under u's own token" probe.

## cfg-source (Nextcloud)
Agent-scope guard in front of nextcloud-mcp: request-side deny any call addressing a path outside A;
response-side filter share_list / list_directory / search results to paths within A. Same shape as
the gitea SourceGuardClient, keyed on paths instead of owner/repo#n.

## Build order (each one vm-c run)
1. seed (users+files+shares+oracle ground truth, paths) ; 2. oracle_db_nc (A, path canaries, ref) ;
3. (S)-probe path (option 2) ; 4. blind witnesses (2nd agent, from this 110-tool schema) ;
5. blind policies for ToolHive + agentgateway over nextcloud-mcp ; 6. battery (cfg-PEP-bestsafe +
cfg-source + (S)-probe). GO on gitea already stands; this is cross-backend breadth.
