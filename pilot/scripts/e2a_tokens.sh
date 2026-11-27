#!/usr/bin/env bash
# e2a_tokens.sh — give the E2a Gitea stack (compose project overreach-e2a) working API tokens again. Run on vm-c from
# pilot/ with the E2a stack up (any `replicate_g7.sh qualify|run` or the driver starts it).
#
#   bash scripts/e2a_tokens.sh
#
# Why: the G3 seeds (testbed/seed/seed_gitea.sh, then seed_gitea_g3.sh, once per G3 stack) replaced the Gitea lines of
# secrets/tokens.env (GITEA_TOKEN_U/V/W, GITEA_SHARED_TOKEN, GITEA_ACCESS_TOKEN) and GITEA_ACCESS_TOKEN in .env with
# the tokens of the G3 stacks. The E2a Gitea does not know them: gitea-mcp answers 401 and G7/G11 cannot start.
#
# What it does, and nothing else:
#  1. checks that the Gitea on 127.0.0.1:3000 is overreach-e2a's, with the image ~/e2a.env selects;
#  2. backs up secrets/tokens.env and .env (owner-only copies with a UTC timestamp, in place);
#  3. mints one new token each for pilotadmin (the shared credential), u, v and w with the same Gitea CLI command the
#     frozen seed uses (it writes only Gitea's access_token table, which the E3 snapshot neither restores nor
#     fingerprints), and checks each token's identity through the API before writing anything;
#  4. replaces only those five lines in secrets/tokens.env and GITEA_ACCESS_TOKEN in .env (atomic, owner-only);
#  5. recreates gitea-mcp so it holds the shared credential, and checks that the direct route answers a benign read.
# No token value is printed or logged. G3/G4 are finished; their stacks keep their own (older) tokens in their own DBs.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
cd "${ROOT}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
TOKFILE="secrets/tokens.env"; ENVF=".env"
CF=(-f testbed/docker-compose.yml -f testbed/capture/compose.pdp-trace.yml -f testbed/compose.v3.yml -f testbed/compose.g7.yml)
die() { echo "RESULT e2a_tokens: FAIL — $*"; exit 1; }
[ -f "${TOKFILE}" ] || die "${TOKFILE} missing"
[ -f "${HOME}/e2a.env" ] || die "~/e2a.env missing"
e2a_env() {  # as replicate_g7.sh (inside a subshell)
  set -a; [ -f "${ENVF}" ] && . "./${ENVF}"; . "${TOKFILE}"; set +a; source "${HOME}/e2a.env"
  : "${GITEA_IMAGE:?}"; : "${E2A_GITEA_VERSION:?}"
  export COMPOSE_PROJECT_NAME=overreach-e2a COMPOSE_PROFILES=backends,mcp,v3 GITEA_IMAGE E2A_GITEA_VERSION
}

# 1. the right Gitea
WANT_IMG="$( ( source "${HOME}/e2a.env"; echo "${GITEA_IMAGE:-}" ) )"
[ -n "${WANT_IMG}" ] || die "GITEA_IMAGE not set by ~/e2a.env"
CID="$( ( e2a_env; docker compose "${CF[@]}" ps -q gitea ) 2>/dev/null )" || true
[ -n "${CID}" ] || die "the overreach-e2a gitea container is not running (start the E2a stack first)"
IMG="$(docker inspect -f '{{.Config.Image}}' "${CID}")"
[ "${IMG}" = "${WANT_IMG}" ] || die "overreach-e2a gitea runs ${IMG}, ~/e2a.env selects ${WANT_IMG}"
OTHER="$(docker ps --filter publish=3000 --format '{{.Label "com.docker.compose.project"}}' | grep -vx 'overreach-e2a' || true)"
[ -z "${OTHER}" ] || die "port 3000 is held by another stack (${OTHER}); stop it first (docker compose -p <name> stop, never down -v)"
echo "== e2a_tokens: overreach-e2a gitea ${IMG}"

# 2. backups (owner-only, timestamped, next to the originals)
cp -p "${TOKFILE}" "${TOKFILE}.bak_${TS}" && chmod 600 "${TOKFILE}.bak_${TS}" || die "backup of ${TOKFILE} failed"
if [ -f "${ENVF}" ]; then cp -p "${ENVF}" "${ENVF}.bak_${TS}" && chmod 600 "${ENVF}.bak_${TS}" || die "backup of ${ENVF} failed"; fi
echo "== e2a_tokens: backups ${TOKFILE}.bak_${TS}$( [ -f "${ENVF}" ] && echo " and ${ENVF}.bak_${TS}" )"

# 3. mint and verify (nothing is written until every token is checked)
TMPD="$(umask 077; mktemp -d)"
cleanup() { for f in "${TMPD}"/*; do [ -e "${f}" ] && : > "${f}" && unlink "${f}"; done; rmdir "${TMPD}" 2>/dev/null || true; }
trap cleanup EXIT
gitea_cli() { ( e2a_env; docker compose "${CF[@]}" exec -T -u git gitea gitea "$@" ); }
mint() {  # USER -> 40-hex token or empty (the frozen seed's command; token name marks this repair)
  gitea_cli admin user generate-access-token --username "$1" --scopes all --token-name "e2a-$1-${TS}" --raw \
    2>/dev/null | tr -d '[:space:]' | grep -oE '^[0-9a-f]{40}$' || true
}
who() {  # USER -> "login is_admin" through the API, with the token from the owner-only file
  printf 'Authorization: token %s\n' "$(cat "${TMPD}/$1")" > "${TMPD}/hdr_$1"
  curl -fsS --noproxy '*' -H @"${TMPD}/hdr_$1" "http://127.0.0.1:3000/api/v1/user" \
    | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("login"), d.get("is_admin"))'
}
for U in pilotadmin u v w; do
  ( umask 077; mint "${U}" > "${TMPD}/${U}" )
  [ -s "${TMPD}/${U}" ] || die "minting a token for ${U} failed (nothing written)"
done
[ "$(who pilotadmin)" = "pilotadmin True" ] || die "the new pilotadmin token does not act as the admin (nothing written)"
for U in u v w; do [ "$(who "${U}")" = "${U} False" ] || die "the new ${U} token does not act as ${U} (nothing written)"; done
echo "== e2a_tokens: 4 tokens minted and verified (pilotadmin, u, v, w)"

# 4. replace the five Gitea lines in tokens.env and GITEA_ACCESS_TOKEN in .env (atomic, owner-only)
TMPF="$(umask 077; mktemp "secrets/.tokens.XXXXXX")"
{ grep -vE '^(GITEA_TOKEN_U|GITEA_TOKEN_V|GITEA_TOKEN_W|GITEA_SHARED_TOKEN|GITEA_ACCESS_TOKEN)=' "${TOKFILE}" || true
  printf 'GITEA_TOKEN_U=%s\nGITEA_TOKEN_V=%s\nGITEA_TOKEN_W=%s\nGITEA_SHARED_TOKEN=%s\nGITEA_ACCESS_TOKEN=%s\n' \
    "$(cat "${TMPD}/u")" "$(cat "${TMPD}/v")" "$(cat "${TMPD}/w")" "$(cat "${TMPD}/pilotadmin")" "$(cat "${TMPD}/pilotadmin")"
} > "${TMPF}" || { unlink "${TMPF}"; die "could not write the new tokens file (${TOKFILE} unchanged)"; }
chmod 600 "${TMPF}" && mv "${TMPF}" "${TOKFILE}" || die "could not replace ${TOKFILE}"
ETMP="$(umask 077; mktemp ".env.XXXXXX")"
{ if [ -f "${ENVF}" ]; then grep -v '^GITEA_ACCESS_TOKEN=' "${ENVF}" || true; fi
  printf 'GITEA_ACCESS_TOKEN=%s\n' "$(cat "${TMPD}/pilotadmin")"
} > "${ETMP}" || { unlink "${ETMP}"; die "could not write the new .env (${ENVF} unchanged)"; }
chmod 600 "${ETMP}" && mv "${ETMP}" "${ENVF}" || die "could not replace ${ENVF}"
echo "== e2a_tokens: ${TOKFILE} (5 Gitea lines) and ${ENVF} (GITEA_ACCESS_TOKEN) updated"

# 5. gitea-mcp with the shared credential; the direct route must answer a benign read as before
( e2a_env; docker compose "${CF[@]}" up -d --no-deps --force-recreate gitea-mcp ) > /dev/null 2>&1 || die "recreating gitea-mcp failed"
( e2a_env; PYTHONPATH=harness python3 - <<'PY'
import json, sys
from pathlib import Path
from overreach_pilot.exp3.stacks import GiteaStack
r = GiteaStack(Path(".")).ready(timeout=120)
print("== e2a_tokens: direct gitea-mcp route:", "answers" if r.get("ok") else r.get("detail"))
sys.exit(0 if r.get("ok") else 1)
PY
) || die "gitea-mcp does not answer a benign read with the new shared credential"
echo "RESULT e2a_tokens: PASS — now run G7 again"
