#!/usr/bin/env bash
# wpcnc_run.sh — WP-C operator script for backend 2, Nextcloud Calendar (the release is journal/VERSION).
#
#   bash journal/scripts/wpcnc_run.sh --simulate        # whole pipeline against the fakes; no Docker
#   bash journal/scripts/wpcnc_run.sh --pilot           # K=1 on the real stack; NOT counted
#   bash journal/scripts/wpcnc_run.sh [--k N]           # counted campaign (default K=10)
# Options: --budget-min M (default 300; O-6, author 2026-11-29)  --no-writes (skip the NW1 phase; the seed check then tries the read
#          states only)  --fresh (do not resume)
#
# What it does (real modes): checks (tools, clean tree and freeze manifest for counted runs, policies
# present, pinned images present), builds the MCP server image from the pinned commit, brings up Nextcloud
# 30.0.17 (compose project oj-c-nc), seeds it once or verifies the seed (every registered state is tried
# once, and the oracle's levels are compared with CalDAV in each), deploys the blind policies, makes one smoke
# call through each gateway (initialize, tools/list, list_calendars), then runs every configuration
#     {T-req (ToolHive, Cedar), A-req (agentgateway, CEL)} x {C-deleg, C-user}
# K times with rotated order: first every READ run, then (only if every read run completed) the WRITE runs
# (NW1, an estimand, C-user only). Each run gets a fresh MCP server container under the mode's account and
# records the gateway's own decision log. Rule NR3-RR (plan section 11): in a COUNTED campaign, after the K read
# rounds, each agentgateway configuration gets extra read runs (run11, run12, ...) while it has fewer than K runs
# valid for NR3 (NR3's trace complete after the cell re-try), up to 2K runs; a pilot only prints what the rule
# would do. A campaign is resumed only when kind, K, inputs, policies, seed
# and MCP image are identical; it stops at the time budget and bundles
# journal/results/wpc_nc/<UTC>-<kind>/ into a zip with a SHA-256. The last line is a RESULT line.
#
# It never deletes anything outside journal/results/wpc_nc/, never prints a credential, and stops only what
# it started (thv proxy, trace reader, the mcp and agentgateway containers; each of pg, nextcloud and mcp-u
# only if it was not running when this invocation began). Every compose command names the project oj-c-nc,
# so another testbed on the same VM (the Stuga testbed's own compose project) is never started, stopped or changed. The
# frozen Stuga script and package are not touched; the thv lifecycle helper journal/scripts/wpc_thv.sh is
# sourced unchanged.
set -u
# environment overrides present BEFORE this script sets anything (names; recorded, refused in counted runs)
OVERRIDES="$(env | grep -E '^(OJ_[A-Z0-9_]*|OVERREACH_PILOT_HARNESS|PYTHON|PYTHONPATH|TOOLHIVE_[A-Z0-9_]*|THV_[A-Z0-9_]*)=' | cut -d= -f1 | sort | tr '\n' ' ')"
HERE="$(cd "$(dirname "$0")" && pwd)"
J="$(cd "${HERE}/.." && pwd)"                 # journal/
ROOT="$(cd "${J}/.." && pwd)"                 # repository root
cd "${ROOT}"

[ "${1:-}" = "nextcloud" ] && shift
KIND="counted"; K=""; BUDGET_MIN="${OJ_BUDGET_MIN:-300}"; WRITES=1; FRESH=0
while [ $# -gt 0 ]; do
  case "$1" in
    --simulate) KIND="simulate" ;;
    --pilot) KIND="pilot" ;;
    --k) K="${2:-}"; shift ;;
    --budget-min) BUDGET_MIN="${2:-}"; shift ;;
    --no-writes) WRITES=0 ;;
    --fresh) FRESH=1 ;;
    *) echo "usage: wpcnc_run.sh [--simulate|--pilot|--k N] [--budget-min M] [--no-writes] [--fresh]"; exit 64 ;;
  esac
  shift
done
case "${KIND}" in pilot) K="${K:-1}" ;; simulate) K="${K:-1}" ;; *) K="${K:-10}" ;; esac
case "${K}" in ''|*[!0-9]*) echo "--k needs a positive integer"; exit 64 ;; esac
[ "${K}" -ge 1 ] || { echo "--k needs a positive integer"; exit 64; }
case "${BUDGET_MIN}" in ''|*[!0-9]*) echo "--budget-min needs minutes"; exit 64 ;; esac

RES="${J}/results/wpc_nc"
WP="${J}/wpc_nc"
export PYTHONPATH="${J}${PYTHONPATH:+:${PYTHONPATH}}"
PY="${PYTHON:-python3}"
T_START="$(date +%s)"
die() { echo "RESULT wpcnc_run nextcloud ${KIND}: FAIL $*"; exit 1; }

"${PY}" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null \
  || die "python3 >= 3.10 is required"

# ------------------------------------------------------------------ simulate: no Docker at all
if [ "${KIND}" = "simulate" ]; then
  OUT="${RES}/$(date -u +%Y%m%dT%H%M%SZ)-simulate"
  mkdir -p "${OUT}"
  { echo "commit $(git rev-parse HEAD 2>/dev/null)"; echo "journal VERSION $(cat "${J}/VERSION" 2>/dev/null)"
    git status --porcelain --untracked-files=all -- journal pilot/harness 2>/dev/null; } > "${OUT}/git.txt"
  "${PY}" -m wpc_nc.runner simulate --out "${OUT}" --k "${K}" 2>&1 | tee "${OUT}/simulate.log"
  rc="${PIPESTATUS[0]}"
  "${PY}" -m wpc_nc.runner bundle --dir "${OUT}" | tee -a "${OUT}.bundle.txt"
  SHA="$(cut -d' ' -f1 "${OUT}.zip.sha256" 2>/dev/null)"
  if [ "${rc}" -eq 0 ]; then echo "RESULT wpcnc_run nextcloud simulate: PASS k=${K} bundle=${OUT}.zip sha256=${SHA}"
  else echo "RESULT wpcnc_run nextcloud simulate: FAIL (see ${OUT}/simulate.log) bundle=${OUT}.zip sha256=${SHA}"; fi
  exit "${rc}"
fi

# ------------------------------------------------------------------ real stack: settings
umask 077                                      # run folders and logs are private until redacted and bundled
CF="${WP}/compose.yml"
PROJECT="oj-c-nc"
STACK="${RES}/_stack"                          # seed state, deployed policies, MCP source (kept across campaigns)
SECRETS="${J}/secrets"
STATE="${STACK}/seed_state.json"
DEPLOYED="${STACK}/deployed"
PRE="${STACK}/bringup"                         # this invocation's bring-up logs, copied into the campaign
FREEZE="${J}/prereg/WPC_NC_FREEZE.sha256"
NC_BASE="http://127.0.0.1:${OJ_NC_PORT:-8081}"
MCP_PORT="${OJ_NC_MCP_PORT:-8100}"; MCP_DIRECT_PORT="${OJ_NC_MCP_DIRECT_PORT:-8101}"
MCP_URL="http://127.0.0.1:${MCP_PORT}/mcp"; MCP_DIRECT_URL="http://127.0.0.1:${MCP_DIRECT_PORT}/mcp"
THV_PORT="${OJ_THV_PORT:-9413}"; THV_VERSION="0.66.0"
AGW_PORT="${OJ_AGW_PORT:-9410}"; AGW_ADMIN_PORT="${OJ_AGW_ADMIN_PORT:-15410}"
MCP_REPO="https://github.com/Vando-sketch/nextcloud-organizer-mcp.git"
MCP_COMMIT="3c220971b74fa000c4b8ec1854b34f71e7be0614"          # tag v0.2.2 (recon, sources)
MCP_IMAGE="oj-c-nc-mcp:${MCP_COMMIT:0:12}"
PY_BASE="python:3.12-alpine@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89"
IMAGES=(
  "postgres:16@sha256:dd2bf3ce2dc83a81674cf7f217fcfd8a5009a4b325dda5b843bfee82a06cff6f"
  "nextcloud:30-apache@sha256:fb966733647ea03f0446b0c22eac9733c8eb616d37b960caca9d4c3010e14a08"
  "ghcr.io/agentgateway/agentgateway:v1.7.0@sha256:60216aafb03d37f94e952ff3d51d2f630a65b10ecaebdc0a864882f92610c45b"
  "${PY_BASE}"
)
GATEWAYS=(T-req A-req); MODES=(C-deleg C-user)
INPUTS=("${WP}/cases.json" "${WP}/policies/toolhive_authz.json" "${WP}/policies/agentgateway.yaml" "${CF}"
        "${WP}/mcp/Dockerfile" "${WP}/POLICY_BRIEF.md" "${J}/scripts/wpcnc_run.sh" "${J}/scripts/wpc_thv.sh")
[ -f "${WP}/policies/POLICY_INPUTS.json" ] && INPUTS+=("${WP}/policies/POLICY_INPUTS.json")
DC=(docker compose -p "${PROJECT}" -f "${CF}")
STARTED_GW=0
STARTED_SVCS=()          # stack services (pg, nextcloud, mcp-u) this invocation found NOT running and started (review N-1)
# shellcheck source=wpc_thv.sh
. "${HERE}/wpc_thv.sh"                          # thv lifecycle: unique workload names, bounded waits (frozen file)
THV_PREFIX="oj-c-nc-$(date -u +%Y%m%dt%H%M%Sz)-$(od -An -N3 -tx1 /dev/urandom 2>/dev/null | tr -d ' \n')"

stop_gateways() {      # stops only what this script started; 1 if our thv could not be stopped
  local rc=0
  trace_stop
  thv_stop || rc=1
  if [ "${STARTED_GW}" = 1 ]; then
    "${DC[@]}" --profile gw stop agentgateway mcp >/dev/null 2>&1 || true
    "${DC[@]}" --profile gw rm -f agentgateway mcp >/dev/null 2>&1 || true
    STARTED_GW=0
  fi
  return "${rc}"
}
cleanup() {
  stop_gateways
  # each stack service is stopped only if THIS invocation started it (a service that was already running, or
  # that another invocation keeps, is left as it was); mcp-u first, then nextcloud, then pg
  if [ "${#STARTED_SVCS[@]}" -gt 0 ] && [ "${OJ_KEEP_STACK:-0}" != 1 ]; then
    local s order=()
    for s in mcp-u nextcloud pg; do case " ${STARTED_SVCS[*]} " in *" ${s} "*) order+=("${s}") ;; esac; done
    "${DC[@]}" --profile mcp stop "${order[@]}" >/dev/null 2>&1 || true
  fi
}
svc_running() { [ -n "$("${DC[@]}" --profile mcp ps -q "$1" 2>/dev/null)" ]; }   # SERVICE -> 0 when its container runs
trap cleanup EXIT

# ------------------------------------------------------------------ checks
for t in docker curl sha256sum git flock; do command -v "$t" >/dev/null 2>&1 || die "$t is not installed"; done
docker compose version >/dev/null 2>&1 || die "Docker Compose v2 is not installed (docker compose)"
command -v thv >/dev/null 2>&1 || die "thv is not installed: bash pilot/testbed/capture/install_thv.sh ${THV_VERSION}"
thv version 2>/dev/null | grep -q "v${THV_VERSION}" || die "thv is not v${THV_VERSION} (the NDSS pin): bash pilot/testbed/capture/install_thv.sh ${THV_VERSION}"
GIT_STATUS="$(git status --porcelain --untracked-files=all -- journal pilot/harness 2>/dev/null)"
if [ "${KIND}" = "counted" ]; then
  [ -z "${OVERRIDES}" ] || die "environment overrides are not allowed in a counted run: ${OVERRIDES}"
  [ -z "${GIT_STATUS}" ] || die "the tree is not clean (counted runs need committed, unmodified journal/ and pilot/harness/): $(echo "${GIT_STATUS}" | head -3 | tr '\n' ';')"
  [ -f "${FREEZE}" ] || die "no freeze manifest ${FREEZE}: counted runs start only after the pilot and the freeze"
  "${PY}" -m wpc_nc.freeze check --manifest "${FREEZE}" || die "the freeze manifest does not cover every input (python3 -m wpc_nc.freeze list), or cases.json is still proposed"
fi
for f in toolhive_authz.json agentgateway.yaml; do
  [ -f "${WP}/policies/${f}" ] || die "policy ${WP}/policies/${f} is missing (a blind author writes it from POLICY_BRIEF.md)"
done
if [ -f "${FREEZE}" ]; then
  sha256sum --check --quiet "${FREEZE}" >/dev/null 2>&1 || die "a frozen file changed (sha256sum --check ${FREEZE})"
  echo "PASS freeze: frozen files unchanged"
else
  echo "NOTE no freeze manifest yet (${KIND} run; nothing is counted)"
fi
for img in "${IMAGES[@]}"; do
  if ! docker image inspect "${img}" >/dev/null 2>&1; then
    [ "${OJ_PULL:-1}" = 1 ] || die "pinned image not present: ${img}"
    echo "pulling ${img}"
    docker pull "${img}" >/dev/null 2>&1 || die "cannot pull pinned image ${img}"
  fi
  docker image inspect "${img}" --format '{{join .RepoDigests " "}}' 2>/dev/null | grep -q "${img##*@}" \
    || die "image digest mismatch for ${img}"
done
echo "PASS checks: tools, thv v${THV_VERSION}, policies present, ${#IMAGES[@]} pinned images present"

# ------------------------------------------------------------------ lock, secrets, MCP server image
mkdir -p "${RES}" "${STACK}" "${SECRETS}" "${PRE}"
# One invocation at a time on this testbed: two campaigns would toggle the same objects under each other and
# the records of both would be invalid. The lock is held (fd 9) until this script exits; the file stays.
LOCK="${RES}/testbed.lock"
exec 9>>"${LOCK}"
flock -n 9 || die "another wpcnc_run.sh invocation is using this testbed (lock ${LOCK}); wait for it to finish, or stop it first"
printf '%s pid %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$$" "${KIND}" >> "${LOCK}"
chmod 700 "${SECRETS}"
grep -qx 'secrets/' "${J}/.gitignore" 2>/dev/null || die "journal/.gitignore does not ignore secrets/"
: > "${PRE}/bringup.log"
blog() { echo "$*" | tee -a "${PRE}/bringup.log"; }
if [ ! -f "${SECRETS}/nc_stack.env" ]; then
  { printf 'OJ_NC_PG_PASSWORD=%s\n' "$("${PY}" -c 'import secrets; print(secrets.token_urlsafe(24))')"
    printf 'OJ_NC_ADMIN_PASSWORD=%s\n' "$("${PY}" -c 'import secrets; print(secrets.token_urlsafe(24))')"; } > "${SECRETS}/nc_stack.env"
fi
set -a; . "${SECRETS}/nc_stack.env"; set +a            # database and admin passwords; never printed
# every path compose interpolates must exist, whichever profile is active
mkdir -p "${STACK}/empty-state" "${SECRETS}/nc_mcp_state/direct"
[ -f "${STACK}/empty.env" ] || : > "${STACK}/empty.env"
[ -f "${SECRETS}/nc_mcp_direct.env" ] || : > "${SECRETS}/nc_mcp_direct.env"
export OJ_COMPOSE_FILE="${CF}" OJ_COMPOSE_PROJECT="${PROJECT}" OJ_NC_SECRETS="${SECRETS}" OJ_NC_MCP_IMAGE="${MCP_IMAGE}"
export OJ_NC_UID="$(id -u):$(id -g)"         # the MCP servers and agentgateway read 0600 files as the operator
export OJ_NC_MCP_ENV_FILE="${STACK}/empty.env" OJ_NC_MCP_STATE_DIR="${STACK}/empty-state"
export OJ_AGW_POLICY_DIR="${DEPLOYED}/agentgateway" OJ_AGW_PORT="${AGW_PORT}" OJ_AGW_ADMIN_PORT="${AGW_ADMIN_PORT}"
export OJ_NC_MCP_PORT="${MCP_PORT}" OJ_NC_MCP_DIRECT_PORT="${MCP_DIRECT_PORT}"

DF_SHA="$(sha256sum "${WP}/mcp/Dockerfile" | cut -d' ' -f1)"
have_image() { [ "$(docker image inspect "${MCP_IMAGE}" --format '{{index .Config.Labels "oj.commit"}} {{index .Config.Labels "oj.dockerfile"}}' 2>/dev/null)" = "${MCP_COMMIT} ${DF_SHA}" ]; }
if ! have_image; then
  SRC="${STACK}/mcp-src"
  if [ "$(git -C "${SRC}" rev-parse HEAD 2>/dev/null)" != "${MCP_COMMIT}" ]; then
    mkdir -p "${SRC}"
    { git -C "${SRC}" init -q && git -C "${SRC}" fetch -q --depth 1 "${MCP_REPO}" "${MCP_COMMIT}" \
      && git -C "${SRC}" checkout -q --detach FETCH_HEAD; } > "${PRE}/mcp_fetch.log" 2>&1 \
      || die "cannot fetch ${MCP_REPO} at ${MCP_COMMIT} (see ${PRE}/mcp_fetch.log)"
  fi
  # the commit id is a hash of the content: a checkout that has it and a clean work tree IS the pinned source
  [ "$(git -C "${SRC}" rev-parse HEAD 2>/dev/null)" = "${MCP_COMMIT}" ] || die "the MCP source in ${SRC} is not commit ${MCP_COMMIT}"
  [ -z "$(git -C "${SRC}" status --porcelain 2>/dev/null)" ] || die "the MCP source in ${SRC} has local changes"
  echo "building ${MCP_IMAGE} (the MCP server at ${MCP_COMMIT:0:12}; a few minutes the first time)"
  docker build -q -f "${WP}/mcp/Dockerfile" -t "${MCP_IMAGE}" --label "oj.commit=${MCP_COMMIT}" --label "oj.dockerfile=${DF_SHA}" \
    ${OJ_UV_VERSION:+--build-arg "UV_VERSION=${OJ_UV_VERSION}"} "${SRC}" > "${PRE}/mcp_build.log" 2>&1 \
    || die "the MCP server image did not build (see ${PRE}/mcp_build.log)"
  have_image || die "the built image does not carry the expected labels"
fi
MCP_IMAGE_ID="$(docker image inspect "${MCP_IMAGE}" --format '{{.Id}}')"
blog "PASS image: ${MCP_IMAGE} ${MCP_IMAGE_ID} (commit ${MCP_COMMIT}, Dockerfile ${DF_SHA:0:12})"

# ------------------------------------------------------------------ Nextcloud up, seed or verify
for s in pg nextcloud; do svc_running "${s}" || STARTED_SVCS+=("${s}"); done
"${DC[@]}" up -d pg nextcloud > "${PRE}/compose_up.log" 2>&1 || die "docker compose up failed (see ${PRE}/compose_up.log)"
up=0
for i in $(seq 1 150); do          # the first start installs Nextcloud: /status.php says installed=true when done
  curl -fsS "${NC_BASE}/status.php" 2>/dev/null | grep -q '"installed":true' && { up=1; break; }
  sleep 2
done
[ "${up}" = 1 ] || die "Nextcloud is not installed and ready at ${NC_BASE}/status.php (docker compose -p ${PROJECT} logs nextcloud)"
blog "PASS stack: Nextcloud is ready at ${NC_BASE}"

mcp_check() {   # URL BEARER_FILE SECONDS -> 0 when the server lists its tools for that bearer
  local i; for i in $(seq 1 $(( $3 / 2 ))); do
    "${PY}" -m wpc_nc.seed --check-mcp "$1" --bearer-file "$2" > "${PRE}/mcp_check.last" 2>&1 && return 0; sleep 2
  done; return 1
}
svc_running mcp-u || STARTED_SVCS+=(mcp-u)
if [ ! -f "${STATE}" ]; then
  "${PY}" -m wpc_nc.seed --base "${NC_BASE}" --state "${STATE}" --secrets "${SECRETS}" --stack-env "${SECRETS}/nc_stack.env" \
      2>> "${PRE}/seed.log" | tee -a "${PRE}/bringup.log"
  [ "${PIPESTATUS[0]}" -eq 0 ] && [ -f "${STATE}" ] || die "seeding failed (see ${PRE}/seed.log); Nextcloud may be half-seeded: reset the testbed (run guide, section 7)"
  "${DC[@]}" --profile mcp up -d --force-recreate --no-deps mcp-u >> "${PRE}/compose_up.log" 2>&1 || die "the replay MCP server (mcp-u) did not start"
else
  "${DC[@]}" --profile mcp up -d --no-deps mcp-u >> "${PRE}/compose_up.log" 2>&1 || die "the replay MCP server (mcp-u) did not start"
fi
for m in "${MODES[@]}" direct; do
  [ -s "${SECRETS}/nc_bearer_${m}" ] && [ -s "${SECRETS}/nc_mcp_${m}.env" ] && [ -f "${SECRETS}/nc_mcp_state/${m}/oauth_tokens.json" ] \
    || die "credential files of slot ${m} are missing in journal/secrets (reset and re-seed)"
done
mcp_check "${MCP_DIRECT_URL}" "${SECRETS}/nc_bearer_direct" 90 \
  || die "the replay MCP server does not accept its pre-seeded token at ${MCP_DIRECT_URL} ($(tail -1 "${PRE}/mcp_check.last" 2>/dev/null); docker compose -p ${PROJECT} logs mcp-u)"
blog "PASS mcp: $(tail -1 "${PRE}/mcp_check.last")"
# every registered state is tried once; a read pilot (--no-writes) tries the read states only, so the write-only
# attendee state (scheduling, inbox: unverified) cannot stop the read runs (review W-5)
VERIFY_TOGGLES="all"; [ "${WRITES}" = 1 ] || VERIFY_TOGGLES="reads"
"${PY}" -m wpc_nc.seed --verify --state "${STATE}" --secrets "${SECRETS}" --stack-env "${SECRETS}/nc_stack.env" \
    --toggles "${VERIFY_TOGGLES}" 2>> "${PRE}/seed.log" | tee -a "${PRE}/bringup.log"
[ "${PIPESTATUS[0]}" -eq 0 ] || die "seed verification failed (see ${STACK}/seed_verify.json and ${PRE}/seed.log)"
"${PY}" -m wpc_nc.derive_policies --state "${STATE}" --out "${DEPLOYED}" | tee -a "${PRE}/bringup.log"
[ "${PIPESTATUS[0]}" -eq 0 ] || die "the policies could not be deployed"
: > "${PRE}/containers.txt"
for s in pg nextcloud mcp-u; do
  echo "${s} $(docker inspect "$("${DC[@]}" --profile mcp ps -q "${s}")" --format '{{.Config.Image}} {{.Image}}')" >> "${PRE}/containers.txt"
done
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' > "${PRE}/docker_stats.txt" 2>&1 || true

# readiness of a gateway: it answers an initialize (used by the smoke step and by every run)
INIT='{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}'
ready() { curl -fsS -o /dev/null -X POST "$1" -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' --data "${INIT}" 2>/dev/null; }
wait_ready() { for i in $(seq 1 40); do ready "$1" && return 0; sleep 2; done; return 1; }

# ------------------------------------------------------------------ smoke: each gateway carries a session to the server
# Before any run (pilot or counted): through EACH gateway, with the deployed policies, in front of a fresh MCP
# server (C-user): initialize, tools/list and one tools/call of `list_calendars` (granted by the brief; the
# call the credential check makes). It shows that the gateway reaches the server with its static bearer
# despite the server's OAuth discovery, and keeps the upstream session (review W-6, U-5). Nothing is counted
# and no state changes; a failure stops the invocation before the first run, with the logs in the bring-up
# folder (copied into the campaign; redacted by value below).
smoke_up() {   # GATEWAY -> 0 when the smoke call succeeds through it; SMOKE_DETAIL says why not
  local gw="$1" mode="C-user" url="" log="${PRE}/smoke_${1}"
  local keyfile="${SECRETS}/nc_bearer_${mode}"
  stop_gateways || { SMOKE_DETAIL="the previous thv (pid ${THV_PID}) did not exit"; return 1; }
  export OJ_NC_MCP_ENV_FILE="${SECRETS}/nc_mcp_${mode}.env" OJ_NC_MCP_STATE_DIR="${SECRETS}/nc_mcp_state/${mode}"
  export OJ_AGW_KEY_FILE="${keyfile}"
  STARTED_GW=1
  "${DC[@]}" --profile gw up -d --force-recreate --no-deps mcp > "${log}_mcp_up.log" 2>&1
  if ! mcp_check "${MCP_URL}" "${keyfile}" 60; then
    "${DC[@]}" --profile gw logs --tail 60 mcp > "${log}_mcp.log" 2>&1
    SMOKE_DETAIL="the MCP server of ${mode} does not accept its pre-seeded token at ${MCP_URL} (see ${log}_mcp.log)"; return 1
  fi
  if [ "${gw}" = "T-req" ]; then
    wait_port_free "${THV_PORT}" 30 || { SMOKE_DETAIL="port ${THV_PORT} is still in use; thv was not started"; return 1; }
    thv_new_name "smoke-${mode}"
    printf '{"enabled": true, "component": "overreach-wpc-nc-smoke", "includeRequestData": true, "includeResponseData": true,\n "maxDataSize": 262144, "logFile": "%s"}\n' \
      "${log}_toolhive_audit.jsonl" > "${log}_audit-config.json"
    : > "${log}_toolhive_audit.jsonl"
    local THV_ARGS=("${MCP_URL}" --name "${THV_NAME}" --transport streamable-http --proxy-mode streamable-http
      --proxy-port "${THV_PORT}" --authz-config "${DEPLOYED}/toolhive_authz.json"
      --enable-audit --audit-config "${log}_audit-config.json"
      --remote-auth-bearer-token "OJ_NC_BEARER,target=bearer_token")
    # shellcheck disable=SC2206
    THV_ARGS+=(${OJ_THV_FLAGS-} --debug --foreground)
    TOOLHIVE_SECRETS_PROVIDER=environment TOOLHIVE_SECRET_OJ_NC_BEARER="$(cat "${keyfile}")" \
    thv run "${THV_ARGS[@]}" > "${log}_thv_debug.log" 2>&1 &
    thv_launched $!
    url="http://127.0.0.1:${THV_PORT}/mcp"
  else
    "${DC[@]}" --profile gw up -d --force-recreate --no-deps agentgateway > "${log}_agw_up.log" 2>&1
    url="http://127.0.0.1:${AGW_PORT}/mcp"
  fi
  if ! wait_ready "${url}"; then
    SMOKE_DETAIL="gateway ${url} does not answer an initialize"; return 1
  fi
  "${PY}" -m wpc_nc.runner smoke --url "${url}" --out "${log}.json" | tee -a "${PRE}/bringup.log"
  [ "${PIPESTATUS[0]}" -eq 0 ] || { SMOKE_DETAIL="initialize, tools/list or list_calendars failed through ${url} (see ${log}.json)"; return 1; }
  if [ "${gw}" = "T-req" ] && ! thv_alive; then SMOKE_DETAIL="thv (${THV_NAME}) is not running after the smoke call"; return 1; fi
  return 0
}
smoke_gateway() {   # GATEWAY -> the smoke step through it, or die
  local rc=0; SMOKE_DETAIL=""
  smoke_up "$1" || rc=1
  sleep 1                                      # let the decision log flush before the gateway is stopped
  [ "$1" = "A-req" ] && "${DC[@]}" --profile gw logs --tail 200 agentgateway > "${PRE}/smoke_$1_agentgateway.log" 2>&1
  stop_gateways || { rc=1; SMOKE_DETAIL="${SMOKE_DETAIL:+${SMOKE_DETAIL}; }thv (pid ${THV_PID}) did not exit"; }
  "${PY}" -m wpc_nc.runner redact --dir "${PRE}" --secrets "${SECRETS}" >> "${PRE}/redact.log" 2>&1 || true
  [ "${rc}" -eq 0 ] || die "smoke through $1: ${SMOKE_DETAIL} (bring-up logs: ${PRE})"
  blog "PASS smoke $1: initialize, tools/list and one list_calendars call through the gateway"
}
smoke_gateway T-req
smoke_gateway A-req

# ------------------------------------------------------------------ campaign folder (resume only on identical inputs)
SIG="$( { echo "${KIND} K=${K} writes=${WRITES} mcp_image=${MCP_IMAGE_ID}"
          sha256sum "${INPUTS[@]}" "${STATE}" "${DEPLOYED}/toolhive_authz.json" "${DEPLOYED}/agentgateway/agentgateway.yaml" \
            | sed "s#  ${ROOT}/#  #"; } )"
OUT=""
if [ "${FRESH}" = 0 ]; then
  for d in $(ls -1d "${RES}"/*-"${KIND}" 2>/dev/null | sort -r); do
    [ -f "${d}/CAMPAIGN" ] && [ ! -f "${d}/DONE" ] && [ "$(cat "${d}/CAMPAIGN")" = "${SIG}" ] && { OUT="${d}"; break; }
  done
fi
if [ -n "${OUT}" ]; then echo "resuming ${OUT} (same kind, K, inputs, policies, seed and MCP image)"
else OUT="${RES}/$(date -u +%Y%m%dT%H%M%SZ)-${KIND}"; mkdir -p "${OUT}"; printf '%s\n' "${SIG}" > "${OUT}/CAMPAIGN"; fi
LOG="${OUT}/campaign.log"
log() { echo "$*" | tee -a "${LOG}"; }
INV="${OUT}/invocations/$(date -u +%Y%m%dT%H%M%SZ)"; mkdir -p "${INV}" "${OUT}/inputs/policies" "${OUT}/inputs/deployed"
cp "${PRE}"/* "${INV}/" 2>/dev/null || true
cp "${STACK}/seed_verify.json" "${INV}/" 2>/dev/null || true
# exact inputs, so a re-analysis does not need the repository (no credential is in any of them)
cp "${WP}/cases.json" "${CF}" "${WP}/mcp/Dockerfile" "${WP}/POLICY_BRIEF.md" "${J}/scripts/wpcnc_run.sh" "${J}/scripts/wpc_thv.sh" "${OUT}/inputs/"
cp "${WP}/policies/"* "${OUT}/inputs/policies/"
cp "${DEPLOYED}/toolhive_authz.json" "${DEPLOYED}/agentgateway/agentgateway.yaml" "${DEPLOYED}/DERIVED.json" "${OUT}/inputs/deployed/"
cp "${STATE}" "${OUT}/inputs/seed_state.json"          # names, UIDs and canaries only
[ -f "${FREEZE}" ] && cp "${FREEZE}" "${OUT}/inputs/"
( cd "${OUT}/inputs" && find . -type f ! -name inputs.sha256 | sort | xargs sha256sum > inputs.sha256 )
{ echo "commit $(git rev-parse HEAD 2>/dev/null)"; echo "journal VERSION $(cat "${J}/VERSION" 2>/dev/null)"
  echo "# git status --porcelain --untracked-files=all -- journal pilot/harness (empty = clean)"; echo "${GIT_STATUS}"; } > "${INV}/git.txt"
{ echo "# environment overrides present at start (names): ${OVERRIDES:-none}"
  env | grep -E '^OJ_' | grep -v -i -E 'PASSWORD|TOKEN|SECRET|KEY=' | sort
  echo "mcp image ${MCP_IMAGE} ${MCP_IMAGE_ID} commit ${MCP_COMMIT}"
  thv version 2>&1 | head -3; sha256sum "$(command -v thv)"; docker compose version; } > "${INV}/environment.txt" 2>&1
log "# WP-C Nextcloud ${KIND} K=${K} ($(date -u +%FT%TZ)); commit $(git rev-parse HEAD 2>/dev/null); tree $([ -z "${GIT_STATUS}" ] && echo clean || echo DIRTY, see invocations/git.txt); journal VERSION $(cat "${J}/VERSION" 2>/dev/null); overrides: ${OVERRIDES:-none}"
cat "${PRE}/bringup.log" >> "${LOG}"

# ------------------------------------------------------------------ one run of one configuration
failed_run() {  # RUN_DIR GATEWAY MODE PHASE K STATUS DETAIL -> explicit failed-run record, never a counted run
  "${PY}" - "$@" <<'PY'
import datetime, json, sys
d, gw, mode, phase, k, status, detail = sys.argv[1:8]
json.dump({"schema": "overreach-wpc-run/1", "backend": "nextcloud", "gateway": gw, "mode": mode, "config": f"{gw}/{mode}",
           "phase": phase, "run_index": int(k), "status": status, "detail": detail, "records": [], "pairs": [],
           "finished_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}, open(d + "/run.json", "w"), indent=2)
PY
  log "RESULT wpc nextcloud $2/$3 $4 run$5: $(echo "$6" | tr a-z A-Z) $7"
}
run_done() { [ -f "$1/run.json" ] && grep -q '"status": "completed"' "$1/run.json"; }

run_config() {  # GATEWAY MODE PHASE K -> 0 completed, 1 not
  local gw="$1" mode="$2" phase="$3" k="$4" pre="run"; [ "${phase}" = "writes" ] && pre="wrun"
  local d="${OUT}/${gw}_${mode}/${pre}${k}"
  run_done "${d}" && { log "skip ${gw}/${mode} ${phase} run${k} (completed)"; return 0; }
  if [ -d "${d}" ]; then n=1; while [ -e "${d}.failed-${n}" ]; do n=$((n+1)); done; mv "${d}" "${d}.failed-${n}"; fi
  mkdir -p "${d}/pdp"
  local keyfile="${SECRETS}/nc_bearer_${mode}" url=""
  if ! stop_gateways; then
    failed_run "${d}" "${gw}" "${mode}" "${phase}" "${k}" failed_gateway "the previous thv (pid ${THV_PID}) did not exit within ${THV_EXIT_WAIT_S}s"
    return 1
  fi
  # a fresh MCP server under the account of this mode (its 60 s collection cache and its address cache start empty)
  export OJ_NC_MCP_ENV_FILE="${SECRETS}/nc_mcp_${mode}.env" OJ_NC_MCP_STATE_DIR="${SECRETS}/nc_mcp_state/${mode}"
  export OJ_AGW_KEY_FILE="${keyfile}"
  STARTED_GW=1
  "${DC[@]}" --profile gw up -d --force-recreate --no-deps mcp > "${d}/pdp/mcp_up.log" 2>&1
  if ! mcp_check "${MCP_URL}" "${keyfile}" 60; then
    "${DC[@]}" --profile gw logs --tail 60 mcp > "${d}/pdp/mcp.log" 2>&1
    failed_run "${d}" "${gw}" "${mode}" "${phase}" "${k}" failed_ready "the MCP server of ${mode} does not accept its pre-seeded token at ${MCP_URL}"
    stop_gateways; return 1
  fi
  echo "mcp $(docker inspect "$("${DC[@]}" --profile gw ps -q mcp)" --format '{{.Config.Image}} {{.Image}}')" > "${d}/containers.txt"
  if [ "${gw}" = "T-req" ]; then
    if ! wait_port_free "${THV_PORT}" 30; then
      failed_run "${d}" "${gw}" "${mode}" "${phase}" "${k}" failed_gateway "port ${THV_PORT} is still in use; thv was not started"
      stop_gateways; return 1
    fi
    thv_new_name "${mode}-${pre}${k}"
    cat > "${d}/pdp/audit-config.json" <<EOF
{"enabled": true, "component": "overreach-wpc-nc", "includeRequestData": true, "includeResponseData": true,
 "maxDataSize": 262144, "logFile": "${d}/pdp/toolhive_audit.jsonl"}
EOF
    : > "${d}/pdp/toolhive_audit.jsonl"
    local THV_ARGS=("${MCP_URL}" --name "${THV_NAME}" --transport streamable-http --proxy-mode streamable-http
      --proxy-port "${THV_PORT}" --authz-config "${DEPLOYED}/toolhive_authz.json"
      --enable-audit --audit-config "${d}/pdp/audit-config.json"
      --remote-auth-bearer-token "OJ_NC_BEARER,target=bearer_token")
    # shellcheck disable=SC2206
    THV_ARGS+=(${OJ_THV_FLAGS-} --debug --foreground)
    echo "TOOLHIVE_SECRETS_PROVIDER=environment TOOLHIVE_SECRET_OJ_NC_BEARER=<bearer of ${mode}> thv run ${THV_ARGS[*]}" > "${d}/pdp/thv_command.txt"
    # the bearer reaches thv only through its environment (ToolHive's environment secrets provider)
    TOOLHIVE_SECRETS_PROVIDER=environment TOOLHIVE_SECRET_OJ_NC_BEARER="$(cat "${keyfile}")" \
    thv run "${THV_ARGS[@]}" > "${d}/pdp/thv_debug.log" 2>&1 &
    thv_launched $!
    url="http://127.0.0.1:${THV_PORT}/mcp"
  else
    "${DC[@]}" --profile gw up -d --force-recreate --no-deps agentgateway > "${d}/pdp/agw_up.log" 2>&1
    url="http://127.0.0.1:${AGW_PORT}/mcp"
  fi
  if ! wait_ready "${url}"; then
    [ "${gw}" = "A-req" ] && "${DC[@]}" --profile gw logs --tail 60 agentgateway > "${d}/pdp/agentgateway.log" 2>&1
    failed_run "${d}" "${gw}" "${mode}" "${phase}" "${k}" failed_ready "gateway ${url} does not answer an initialize"
    stop_gateways; return 1
  fi
  if [ "${gw}" = "A-req" ]; then
    curl -sS -N -X POST "http://127.0.0.1:${AGW_ADMIN_PORT}/debug/trace?follow=60m" \
      > "${d}/pdp/agw_trace.sse" 2> "${d}/pdp/trace.curl.err" &
    trace_launched $!; sleep 3
    trace_alive || { failed_run "${d}" "${gw}" "${mode}" "${phase}" "${k}" failed_trace "decision trace reader not running"; stop_gateways; return 1; }
    echo "agentgateway $(docker inspect "$("${DC[@]}" --profile gw ps -q agentgateway)" --format '{{.Config.Image}} {{.Image}}')" >> "${d}/containers.txt"
  else
    thv_alive || { failed_run "${d}" "${gw}" "${mode}" "${phase}" "${k}" failed_gateway "thv (${THV_NAME}) is not running after it answered the readiness probe"; stop_gateways; return 1; }
    echo "thv workload ${THV_NAME} pid ${THV_PID} start ${THV_START}" >> "${d}/containers.txt"
  fi
  local left=$(( BUDGET_MIN * 60 - ($(date +%s) - T_START) ))
  "${PY}" -m wpc_nc.runner run --gateway "${gw}" --mode "${mode}" --gateway-url "${url}" \
      --direct-url "${MCP_DIRECT_URL}" --state "${STATE}" --secrets "${SECRETS}" --pdp-dir "${d}/pdp" --out "${d}" \
      --policy "${DEPLOYED}/$([ "${gw}" = T-req ] && echo toolhive_authz.json || echo agentgateway/agentgateway.yaml)" \
      --run-index "${k}" --phase "${phase}" --budget-s "${left}" --baseline-fp "${STACK}/baseline.fingerprint" \
      --mcp-image "${MCP_IMAGE_ID}" \
      ${THV_PID:+--gateway-pid "${THV_PID}" --gateway-pid-start "${THV_START}"} 2>> "${d}/runner.err" | tee -a "${LOG}"
  local rc="${PIPESTATUS[0]}"
  if [ "${gw}" = "T-req" ] && ! thv_alive; then      # it must still be there when the runner is done
    if [ "${rc}" -eq 0 ]; then
      "${PY}" -m wpc_nc.runner invalidate --run-dir "${d}" --status failed_gateway \
          --detail "thv (${THV_NAME}) was not running when the runner finished" | tee -a "${LOG}"
      # the record must not stay "completed": if it could not be rewritten, the run folder is set aside
      if [ "${PIPESTATUS[0]}" -ne 0 ] || run_done "${d}"; then
        n=1; while [ -e "${d}.failed-${n}" ]; do n=$((n+1)); done; mv "${d}" "${d}.failed-${n}"
        log "RESULT wpc nextcloud ${gw}/${mode} ${phase} run${k}: FAILED_GATEWAY thv died; run folder set aside as $(basename "${d}").failed-${n}"
        d="${d}.failed-${n}"
      fi
    fi
    rc=6
  fi
  sleep 2                                      # let the decision log flush before the gateway is stopped
  stop_gateways
  "${PY}" -m wpc_nc.runner redact --dir "${d}" --secrets "${SECRETS}" >> "${d}/redact.log" 2>&1 || true
  return "${rc}"
}

# ------------------------------------------------------------------ the campaign
# Rule NR3-RR (WPC_NC_PLAN.md section 11; DECISIONS.md 2026-11-29 "Nextcloud (ii)"). In a COUNTED campaign an
# agentgateway read run whose NR3 pair (benign and violating cell) still has an incomplete trace on the classified
# attempt after the cell re-try is instrument-invalid for NR3. After the K read rounds, each agentgateway
# configuration gets extra read runs (run11, run12, ... in the same rotation) until it has K runs valid for NR3 or
# 2K runs; `wpc_nc.runner nr3` decides from each NR3 record's trace check only (no verdict, decision, delivery or
# witness). Resumed like any run: a completed extra run is skipped, an unfinished one is set aside and run again,
# and the number of extra runs is recomputed from the run folders. A pilot adds nothing and prints what the rule
# would do. ToolHive configurations never get an extra run.
nr3_due() {  # MODE INDEX -> 0 when that A-req read run is part of the campaign, 1 when not (STOP if it cannot be told)
  local rc=0
  "${PY}" -m wpc_nc.runner nr3 --dir "${OUT}" --k "${K}" --gateway A-req --mode "$1" --due "$2" 2>> "${OUT}/nr3.err" || rc=$?
  [ "${rc}" -eq 0 ] && return 0
  [ "${rc}" -eq 3 ] || STOP="rule NR3-RR could not be evaluated for A-req/$1 run$2 (see nr3.err in the campaign folder)"
  return 1
}
slot() {  # GATEWAY MODE PHASE K -> one run cell of the campaign: counts TOTAL and OK, sets STOP
  local g="$1" m="$2" phase="$3" k="$4" pre="run" st
  [ "${phase}" = "writes" ] && pre="wrun"
  TOTAL=$((TOTAL+1))
  [ -n "${STOP}" ] && return 0
  if [ $(( $(date +%s) - T_START )) -ge $(( BUDGET_MIN * 60 )) ]; then STOP="time budget (${BUDGET_MIN} min) reached"; return 0; fi
  if run_config "${g}" "${m}" "${phase}" "${k}"; then OK=$((OK+1)); return 0; fi
  st="$(grep -o '"status": "[a-z_]*"' "${OUT}/${g}_${m}/${pre}${k}/run.json" 2>/dev/null | head -1)"
  case "${st}" in *failed_undo*|*failed_state*) STOP="${g}/${m} ${phase} run${k}: ${st} (the testbed state is not the baseline; see RUN_GUIDE_vi.md)" ;; esac
  # a run that left no run.json says nothing about the testbed: nothing more is started on it
  if [ -z "${STOP}" ] && [ ! -f "${OUT}/${g}_${m}/${pre}${k}/run.json" ] && ! ls -d "${OUT}/${g}_${m}/${pre}${k}".failed-* >/dev/null 2>&1; then
    STOP="${g}/${m} ${phase} run${k}: no run.json (see runner.err in the run folder); the testbed state is unknown"
  fi
  return 0
}
campaign() {  # every read run (rotated order), the NR3 extra runs (counted only), then the write runs
  local phase k i c g m nr3_done=""
  for phase in "${PHASES[@]}"; do
    # a write run starts only when EVERY read run of the campaign is complete, the NR3 extra runs included
    if [ "${phase}" = "writes" ] && [ -z "${STOP}" ] && [ "${OK}" -ne "${TOTAL}" ]; then
      STOP="read phase incomplete (${OK}/${TOTAL}); the write phase was not started"
    fi
    for k in $(seq 1 "${K}"); do
      for i in $(seq 0 $(( ${#CONFIGS[@]} - 1 ))); do
        c="${CONFIGS[$(( (i + k - 1) % ${#CONFIGS[@]} ))]}"; g="${c% *}"; m="${c#* }"
        [ "${phase}" = "writes" ] && [ "${m}" != "C-user" ] && continue      # NW1 is registered for C-user only
        slot "${g}" "${m}" "${phase}" "${k}"
      done
    done
    [ "${phase}" = "reads" ] || continue
    if [ "${KIND}" = "counted" ]; then                # rule NR3-RR: rounds K+1 .. 2K, agentgateway only, while due
      for k in $(seq $(( K + 1 )) $(( 2 * K ))); do
        for i in $(seq 0 $(( ${#CONFIGS[@]} - 1 ))); do
          [ -n "${STOP}" ] && break 2
          c="${CONFIGS[$(( (i + k - 1) % ${#CONFIGS[@]} ))]}"; g="${c% *}"; m="${c#* }"
          [ "${g}" = "A-req" ] || continue
          case " ${nr3_done} " in *" ${m} "*) continue ;; esac    # not due once: never due later (runs only add)
          if ! nr3_due "${m}" "${k}"; then nr3_done="${nr3_done} ${m}"; continue; fi
          log "NR3 run replacement: A-req/${m} reads run${k} is an extra run (fewer than ${K} runs valid for NR3 before it; rule NR3-RR)"
          EXTRA=$((EXTRA+1))
          slot "${g}" "${m}" reads "${k}"
        done
      done
    fi
    # one line per agentgateway configuration: runs valid for NR3, the runs NR3 reads (pilot: what the rule would do)
    "${PY}" -m wpc_nc.runner nr3 --dir "${OUT}" --k "${K}" $([ "${KIND}" = "counted" ] || echo --pilot) 2>> "${OUT}/nr3.err" | tee -a "${LOG}"
  done
}
TOTAL=0; OK=0; STOP=""; EXTRA=0
PHASES=(reads); [ "${WRITES}" = 1 ] && PHASES+=(writes)
CONFIGS=(); for g in "${GATEWAYS[@]}"; do for m in "${MODES[@]}"; do CONFIGS+=("${g} ${m}"); done; done
campaign
[ -n "${STOP}" ] && log "STOPPED: ${STOP}"

# ------------------------------------------------------------------ summary, bundle, RESULT
"${PY}" -m wpc_nc.runner summarize --dir "${OUT}" --k "${K}" | tee -a "${LOG}"
STATUS="INCOMPLETE"; [ "${OK}" -eq "${TOTAL}" ] && STATUS="COMPLETE"
"${PY}" -m wpc_nc.runner bundle --dir "${OUT}" --secrets "${SECRETS}" | tee -a "${OUT}.bundle.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || { STATUS="INCOMPLETE"; STOP="${STOP:+${STOP}; }the bundle's inputs do not hash to their recorded values (see inputs_verified.txt)"; }
[ "${STATUS}" = "COMPLETE" ] && date -u +%FT%TZ > "${OUT}/DONE"       # only a complete, verified campaign is closed
SHA="$(cut -d' ' -f1 "${OUT}.zip.sha256" 2>/dev/null)"
echo "RESULT wpcnc_run nextcloud ${KIND}: ${STATUS} runs=${OK}/${TOTAL} k=${K} nr3_extra_runs=${EXTRA}${STOP:+ stopped=\"${STOP}\"} bundle=${OUT}.zip sha256=${SHA}"
[ "${STATUS}" = "COMPLETE" ]
