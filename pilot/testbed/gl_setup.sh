#!/usr/bin/env bash
# Backend-2 (GitLab CE) one-shot CAMPAIGN setup for vm-c (release 0.4.0). Run from the repo's pilot/ dir:
#     bash testbed/gl_setup.sh                      # normal
#     bash testbed/gl_setup.sh --rotate-mcp-tokens  # also replace the two MCP transport bearers
# Generates testbed passwords/tokens, pins the images, brings up Postgres + GitLab, runs the FULL
# campaign seed (oracle schema, users, projects, canary-bearing issues, ground truth, audit triggers,
# ACL verified against GitLab, link-free snapshot), starts BOTH MCP servers (shared PAT and u's PAT) and
# records the tool/DB schema. Re-runnable: the seed is idempotent and re-takes the snapshot each time.
# NOT a counted run. Success = last line `RESULT gl_setup: OK`.
#
# Outputs go to results/gl_setup/ (git-ignored): a setup never modifies tracked files, so the counted
# campaign's clean-tree check and later `git pull`s are not disturbed. The live semantics are measured
# by `replicate_gl.sh --preflight` (gl_gates), which restores the snapshot after every check — the
# earlier state-mutating checks were removed from this script. Secrets stay in secrets/tokens.env.
set -euo pipefail
cd "$(dirname "$0")/.."                      # -> pilot/
SECRETS="secrets/tokens.env"
ENVF=".env"
GL="http://127.0.0.1:8929"
OUTD="results/gl_setup"; mkdir -p secrets "${OUTD}/captured_gl"
umask 077; touch "${SECRETS}"; chmod 700 secrets; chmod 600 "${SECRETS}"

ROTATE=""; [ "${1:-}" = "--rotate-mcp-tokens" ] && ROTATE=1

note() { printf '\n== %s\n' "$*"; }
die()  { printf '\nFAILED: %s\n' "$*" >&2; exit 1; }
getset() {  # getset VAR  -> ensure VAR exists in secrets, generating a password if missing
  local v="$1"
  if ! grep -q "^${v}=" "${SECRETS}" 2>/dev/null; then
    local p; p="$(openssl rand -base64 18 2>/dev/null | tr -d '/+=' | cut -c1-20 || head -c16 /dev/urandom | od -An -tx1 | tr -d ' \n')"
    echo "${v}=${p}" >> "${SECRETS}"
  fi
}

note "0. testbed passwords (auto-generated into ${SECRETS}; testbed only)"
if [ -n "${ROTATE}" ]; then                  # drop the two transport bearers; getset regenerates them
  tmp="$(mktemp secrets/.tokens.XXXXXX)"
  grep -v -e '^GITLAB_MCP_AUTH_TOKEN=' -e '^GITLAB_MCP_U_AUTH_TOKEN=' "${SECRETS}" > "${tmp}" || true
  mv "${tmp}" "${SECRETS}"; chmod 600 "${SECRETS}"
  echo "  MCP transport bearers rotated (old values removed)"
fi
getset GITLAB_ROOT_PASSWORD
getset SEED_USER_PASSWORD
getset GITLAB_MCP_AUTH_TOKEN          # gateway -> gitlab-mcp (shared PAT) bearer (STREAMABLE_HTTP_AUTH_TOKEN)
getset GITLAB_MCP_U_AUTH_TOKEN        # gateway-u/probe -> gitlab-mcp-u (u's PAT) bearer; DISTINCT from the
                                      # shared one so main_v3 can route the (S)-probe to the u server by token
set -a; # shellcheck disable=SC1090
source "${SECRETS}"; set +a
# backendAuth key files for the agentgateway configs (compose.gl.yml mounts them read-only at
# /secrets/mcp_bearer): value only, no trailing newline. The directory stays 0700 (host users cannot
# reach them); the files are 0644 so the gateway container's (possibly non-root) user can read the
# bind-mounted file. Written before any glv4 container starts, refreshed on every setup.
for pair in "gl_mcp_bearer:GITLAB_MCP_AUTH_TOKEN" "gl_mcp_u_bearer:GITLAB_MCP_U_AUTH_TOKEN"; do
  f="secrets/${pair%%:*}"; var="${pair#*:}"
  [ -n "${!var:-}" ] || die "${var} empty in ${SECRETS}"
  [ -d "${f}" ] && die "${f} is a DIRECTORY (docker created it because a glv4 container started before
  this setup). Remove it, then re-run:  docker compose -f testbed/compose.gl.yml --profile glv4 down; sudo rmdir ${f}"
  printf '%s' "${!var}" > "${f}"; chmod 644 "${f}"
done
echo "  root/seed passwords + MCP transport bearers ready in ${SECRETS} (+ secrets/gl_mcp_*bearer)"

note "1. pin images (records what we freeze against)"
for ref in "gitlab/gitlab-ce:latest" "zereight050/gitlab-mcp:latest" "postgres:17"; do
  docker pull "${ref}" >/dev/null || die "docker pull ${ref}"
done
PGD="$(docker image inspect postgres:17 --format '{{index .RepoDigests 0}}')"
grep -q '^GITLAB_PG_IMAGE=' "${ENVF}" 2>/dev/null || echo "GITLAB_PG_IMAGE=${PGD}" >> "${ENVF}"
GLD="$(docker image inspect gitlab/gitlab-ce:latest --format '{{index .RepoDigests 0}}')"
MCPD="$(docker image inspect zereight050/gitlab-mcp:latest --format '{{index .RepoDigests 0}}')"
grep -q '^GITLAB_IMAGE='     "${ENVF}" 2>/dev/null || echo "GITLAB_IMAGE=${GLD}"   >> "${ENVF}"
grep -q '^GITLAB_MCP_IMAGE=' "${ENVF}" 2>/dev/null || echo "GITLAB_MCP_IMAGE=${MCPD}" >> "${ENVF}"
set -a; source "${ENVF}"; set +a
echo "  GITLAB_IMAGE=${GLD}"
echo "  GITLAB_MCP_IMAGE=${MCPD}"
echo "  GITLAB_PG_IMAGE=${PGD}"
{ echo "gitlab-ce ${GLD}"; echo "zereight-gitlab-mcp ${MCPD}"; echo "postgres ${PGD}"; } > "${OUTD}/captured_gl/image_digests.txt"

note "2. Postgres + extensions"
docker compose -f testbed/compose.gl.yml --profile gl up -d pg-gitlab || die "pg-gitlab up"
for i in $(seq 1 30); do docker exec -e PGPASSWORD=pilot pg-gitlab pg_isready -U pilot -d gitlabhq_production >/dev/null 2>&1 && break; sleep 2; done
docker exec -e PGPASSWORD=pilot pg-gitlab psql -U pilot -d gitlabhq_production \
  -c "CREATE EXTENSION IF NOT EXISTS pg_trgm; CREATE EXTENSION IF NOT EXISTS btree_gist;" >/dev/null \
  || die "create extensions (send: docker logs pg-gitlab | tail)"
PGV="$(docker exec -e PGPASSWORD=pilot pg-gitlab psql -U pilot -d gitlabhq_production -tAc 'show server_version_num' | tr -d ' ')"
[ "${PGV:-0}" -ge 170000 ] || die "pg-gitlab is PostgreSQL ${PGV} (< 17): an old data volume is in use. Run:
  docker compose -f testbed/compose.gl.yml --profile gl down -v
and re-run this script."
LOCKS="$(docker exec -e PGPASSWORD=pilot pg-gitlab psql -U pilot -d gitlabhq_production -tAc 'show max_locks_per_transaction' | tr -d ' ')"
echo "  pg-gitlab ready: PostgreSQL ${PGV}, max_locks_per_transaction=${LOCKS}, extensions created"

note "3. GitLab (first boot runs migrations, 5-10 min)"
[ -n "${GITLAB_ROOT_PASSWORD:-}" ] || die "GITLAB_ROOT_PASSWORD empty in ${SECRETS}"
docker compose -f testbed/compose.gl.yml --profile gl up -d gitlab || die "gitlab up"
printf "  waiting for GitLab to serve the sign-in page "
ok=""
for i in $(seq 1 150); do                    # up to ~25 min; fail fast if GitLab's setup crashed
  if curl -fsS -o /dev/null "${GL}/users/sign_in" 2>/dev/null; then ok=1; break; fi
  if docker logs gitlab 2>&1 | grep -q "FATAL: Stacktrace dumped"; then
    echo; die "GitLab setup crashed (send: docker logs gitlab 2>&1 | grep -v '^$' | tail -80)"
  fi
  sleep 10; printf "."
done
[ -n "${ok}" ] || die "GitLab not ready in ~25 min (send: docker logs gitlab 2>&1 | tail -80)"
echo " ready"

note "4. FULL campaign seed (oracle schema, accounts, canaries, ground truth, audit, ACL check, snapshot)"
bash testbed/seed/seed_gitlab.sh 2>&1 | tee "${OUTD}/seed.log"
[ "${PIPESTATUS[0]}" -eq 0 ] || die "campaign seed (send ${OUTD}/seed.log)"
set -a; source "${SECRETS}"; set +a          # the seed (re)minted the PATs

note "5. both MCP servers up with the new PATs (shared: gitlab-mcp :8180, u's own: gitlab-mcp-u :8183)"
[ -n "${GITLAB_TOKEN_SHARED:-}" ] && [ -n "${GITLAB_TOKEN_U:-}" ] \
  || die "PATs missing in ${SECRETS} after the seed (send ${OUTD}/seed.log)"
docker compose -f testbed/compose.gl.yml --profile gl up -d --force-recreate gitlab-mcp gitlab-mcp-u \
  || die "MCP servers up"
for pair in "8180:GITLAB_MCP_AUTH_TOKEN:gitlab-mcp" "8183:GITLAB_MCP_U_AUTH_TOKEN:gitlab-mcp-u"; do
  port="${pair%%:*}"; rest="${pair#*:}"; var="${rest%%:*}"; svc="${rest#*:}"; ok=""
  for i in $(seq 1 24); do
    if PYTHONPATH=harness python3 -c "
import os, sys
from overreach_pilot.capture.mcp_probe import MCPClient
c = MCPClient('http://127.0.0.1:${port}/mcp', bearer=os.environ['${var}']); c.initialize()" 2>/dev/null; then ok=1; break; fi
    sleep 5
  done
  [ -n "${ok}" ] || die "${svc} not answering (send: docker logs ${svc} 2>&1 | tail -40)"
  echo "  ${svc} ready"
done

note "6. record tool/version/DB schema (read-only) into ${OUTD}/captured_gl"
GL_CAPTURE_OUT="${OUTD}/captured_gl" bash testbed/capture/gl_capture.sh || die "capture (send: docker logs gitlab-mcp 2>&1 | tail -30)"

note "7. the seed snapshot is intact"
FP="$(docker compose -f testbed/compose.gl.yml exec -T pg-gitlab psql -U pilot -d gitlabhq_production -tAc \
  "SELECT snap.fingerprint() = snap.baseline();" | tr -d '[:space:]')"
[ "${FP}" = "t" ] || die "database differs from the seed snapshot after setup (send ${OUTD}/seed.log)"
echo "  fingerprint = baseline"

echo
echo "RESULT gl_setup: OK  (next: bash scripts/replicate_gl.sh --preflight)"
