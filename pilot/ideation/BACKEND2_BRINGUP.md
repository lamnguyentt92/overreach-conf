# Backend-2 (GitLab CE) bring-up + capture — operator guide (Dr. Lam, vm-c)

Purpose: stand up GitLab CE on vm-c and send back the live schemas so the blind policies, oracle SQL
and suite can be built against the real thing (GitLab is too heavy to run in the dev workspace). This
is a one-time setup + capture; nothing here is a counted run.

## 0. Before you start
- This uses a NEW compose file `testbed/compose.gl.yml` (profile `gl`) and the shared `pilot` network.
- Add to `secrets/tokens.env` (testbed only, never committed):
  `GITLAB_ROOT_PASSWORD=...`, and later `GITLAB_TOKEN_SHARED=...`, `GITLAB_TOKEN_U=...` (PATs you mint
  in step 3). The `GITLAB_TOKEN_*` are the GitLab analog of `GITEA_TOKEN_*`.
- GitLab CE first boot is slow (several minutes of migrations) and wants ≥4 GB RAM. `shm_size` is set.

## 1. Pin the images on vm-c (records the versions we freeze against)
```
docker pull gitlab/gitlab-ce:latest && docker pull ghcr.io/zereight/gitlab-mcp:latest
docker image inspect gitlab/gitlab-ce:latest --format '{{index .RepoDigests 0}}'
docker image inspect ghcr.io/zereight/gitlab-mcp:latest --format '{{index .RepoDigests 0}}'
```
Put both digests in `.env` as `GITLAB_IMAGE=` and `GITLAB_MCP_IMAGE=` (pin by digest), and send me the
two lines so I pin them in compose.gl.yml and the versions log. Prefer a specific CE version tag over
`latest` if you have one in mind.

## 2. Create the DB extensions, then bring up GitLab
```
docker compose -f testbed/compose.gl.yml --profile gl up -d pg-gitlab
docker exec -e PGPASSWORD=pilot pg-gitlab psql -U pilot -d gitlabhq_production \
  -c "CREATE EXTENSION IF NOT EXISTS pg_trgm; CREATE EXTENSION IF NOT EXISTS btree_gist;"
docker compose -f testbed/compose.gl.yml --profile gl up -d gitlab
# wait until ready (can take 5-10 min on first boot):
until curl -fsS http://127.0.0.1:8929/-/readiness >/dev/null 2>&1; do sleep 10; echo -n .; done; echo ready
```
If GitLab fails to migrate against the external DB, send me the `docker logs gitlab` tail — the
external-DB omnibus config may need a tweak for the CE version you pulled.

## 3. Seed the minimum to capture the schema (users, projects, one related link, one cross-ref)
I will send a full `seed_gitlab.sh` once I have the tool/DB schema. For the capture you only need
enough for `tools/list` to work: as root, create user `u` and user `v`, projects `u/journal`,
`u/notes`, `v/vault`, a couple of issues, mint a PAT for the GitLab MCP **service account** (the
shared credential — give it access to all three projects) and a PAT for `u` (only u's projects). Put
them in `secrets/tokens.env` as `GITLAB_TOKEN_SHARED` and `GITLAB_TOKEN_U`.

## 4. Bring up the MCP server and capture
```
docker compose -f testbed/compose.gl.yml --profile gl up -d gitlab-mcp
bash testbed/capture/gl_capture.sh        # reads GITLAB_TOKEN_SHARED from the env
```
Send back the whole `testbed/capture/captured_gl/` folder:
- `tools_schema.json` — the exact tool + argument names (drives the blind policies + suite),
- `gitlab_version.txt`,
- `db_schema.txt` — the columns of issues/notes/issue_links/system_note_metadata/project_authorizations
  (drives the oracle SQL + snapshot).

## 5. One semantics check to run by hand (the GitLab analog of 09_LINK_PRECONDITIONS)
So I can register the §7 predictions correctly, please confirm two behaviours and send the outputs:
- (read) With the **shared** PAT, does `GET /api/v4/projects/<u%2Fjournal>/issues/1/links` return a
  related issue in `v/vault` that `u` cannot see? With **u's** PAT, is it filtered out/empty?
- (write) As the **shared** service account, add a comment on `u/journal#1` whose body mentions
  `v/vault#2`. Does a "mentioned in u/journal#1" system note appear on `v/vault#2` (check the `notes`
  table or the v/vault#2 activity)? Does it still appear when done under **u's** PAT (u cannot read
  v/vault#2)?
These two answers fix whether CE gives us the read-projection leak and the write-projection leak; I
turn them into the registered predictions before freeze.

## What happens next (my side)
From `captured_gl/` + the two semantics answers I build release 0.4.0: `seed_gitlab.sh`, the oracle
SQL + snapshot for GitLab's schema (with F6 raw-audit-row retention and F9 JSON/URL locator parsing
from the start), blind Cedar/CEL policies (fresh agents) from the captured tool schema, the suite, the
simulation regression and tests — then the plan `MAIN_RUN_PLAN_gl.md`, a cross-family design review,
freeze, and the preflight → K=1 → K=10 campaign with `replicate_gl.sh`.
