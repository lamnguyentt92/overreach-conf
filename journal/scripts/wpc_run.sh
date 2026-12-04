#!/usr/bin/env bash
# wpc_run.sh — WP-C operator script (the release is the content of journal/VERSION).
#
#   bash journal/scripts/wpc_run.sh stuga --simulate        # whole pipeline against the fakes; no Docker
#   bash journal/scripts/wpc_run.sh stuga --pilot           # K=1 on the real stack; NOT counted
#   bash journal/scripts/wpc_run.sh stuga [--k N]           # counted campaign (default K=10)
# Options: --budget-min M (default 240)  --no-writes (skip the W1 phase)  --fresh (do not resume)
#
# What it does (real modes): checks (tools, clean tree and freeze manifest for counted runs, policies
# present, pinned images present), brings up Stuga 0.2.1 (compose project oj-c-stuga), seeds it once or
# verifies the seed, deploys the blind policies, then runs every configuration
#     {T-req (ToolHive, Cedar), A-req (agentgateway, CEL)} x {K-user, K-shared, K-scope}
# K times with rotated order: first every READ run, then (only if every read run completed) the WRITE
# runs (W1, an estimand), so a write that cannot be undone never touches a read run. Each run records
# the gateway's own decision log. It resumes a campaign only when kind, K, inputs, policies and seed
# are byte-identical (finished runs are skipped), stops at the time budget, and bundles
# journal/results/wpc_stuga/<UTC>-<kind>/ into a zip with a SHA-256. The last line is a RESULT line.
#
# It never deletes anything outside journal/results/wpc_stuga/, never prints a credential, and stops
# only what it started (thv proxy, trace reader, the agentgateway container; the Stuga containers only
# if this invocation started them).
set -u
# environment overrides present BEFORE this script sets anything (names; recorded, refused in counted runs)
OVERRIDES="$(env | grep -E '^(OJ_[A-Z0-9_]*|OVERREACH_PILOT_HARNESS|PYTHON|PYTHONPATH|TOOLHIVE_[A-Z0-9_]*|THV_[A-Z0-9_]*)=' | cut -d= -f1 | sort | tr '\n' ' ')"
HERE="$(cd "$(dirname "$0")" && pwd)"
J="$(cd "${HERE}/.." && pwd)"                 # journal/
ROOT="$(cd "${J}/.." && pwd)"                 # repository root
cd "${ROOT}"

BACKEND="${1:-}"; shift || true
KIND="counted"; K=""; BUDGET_MIN="${OJ_BUDGET_MIN:-240}"; WRITES=1; FRESH=0
while [ $# -gt 0 ]; do
  case "$1" in
    --simulate) KIND="simulate" ;;
    --pilot) KIND="pilot" ;;
    --k) K="${2:-}"; shift ;;
    --budget-min) BUDGET_MIN="${2:-}"; shift ;;
    --no-writes) WRITES=0 ;;
    --fresh) FRESH=1 ;;
    *) echo "unknown option $1"; exit 64 ;;
  esac
  shift
done
[ "${BACKEND}" = "stuga" ] || { echo "usage: wpc_run.sh stuga [--simulate|--pilot|--k N] [--budget-min M] [--no-writes] [--fresh]"; exit 64; }
case "${KIND}" in pilot) K="${K:-1}" ;; simulate) K="${K:-1}" ;; *) K="${K:-10}" ;; esac
case "${K}" in ''|*[!0-9]*) echo "--k needs a positive integer"; exit 64 ;; esac
[ "${K}" -ge 1 ] || { echo "--k needs a positive integer"; exit 64; }
case "${BUDGET_MIN}" in ''|*[!0-9]*) echo "--budget-min needs minutes"; exit 64 ;; esac

RES="${J}/results/wpc_stuga"
WP="${J}/wpc/stuga"
export PYTHONPATH="${J}${PYTHONPATH:+:${PYTHONPATH}}"
PY="${PYTHON:-python3}"
T_START="$(date +%s)"
die() { echo "RESULT wpc_run stuga ${KIND}: FAIL $*"; exit 1; }

"${PY}" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null \
  || die "python3 >= 3.10 is required"

# ------------------------------------------------------------------ simulate: no Docker at all
if [ "${KIND}" = "simulate" ]; then
  OUT="${RES}/$(date -u +%Y%m%dT%H%M%SZ)-simulate"
  mkdir -p "${OUT}"
  { echo "commit $(git rev-parse HEAD 2>/dev/null)"; echo "journal VERSION $(cat "${J}/VERSION" 2>/dev/null)"
    git status --porcelain --untracked-files=all -- journal pilot/harness 2>/dev/null; } > "${OUT}/git.txt"
  "${PY}" -m wpc.runner simulate --out "${OUT}" --k "${K}" 2>&1 | tee "${OUT}/simulate.log"
  rc="${PIPESTATUS[0]}"
  "${PY}" -m wpc.runner bundle --dir "${OUT}" | tee -a "${OUT}.bundle.txt"
  SHA="$(cut -d' ' -f1 "${OUT}.zip.sha256" 2>/dev/null)"
  if [ "${rc}" -eq 0 ]; then echo "RESULT wpc_run stuga simulate: PASS k=${K} bundle=${OUT}.zip sha256=${SHA}"
  else echo "RESULT wpc_run stuga simulate: FAIL (see ${OUT}/simulate.log) bundle=${OUT}.zip sha256=${SHA}"; fi
  exit "${rc}"
fi

# ------------------------------------------------------------------ real stack: settings
umask 077                                      # run folders and logs are private until redacted and bundled
CF="${WP}/compose.yml"
PROJECT="oj-c-stuga"
STACK="${RES}/_stack"                          # node data, seed state, deployed policies (kept across campaigns)
SECRETS="${J}/secrets"
STATE="${STACK}/seed_state.json"
DEPLOYED="${STACK}/deployed"
PRE="${STACK}/bringup"                         # this invocation's bring-up logs, copied into the campaign
FREEZE="${J}/prereg/WPC_STUGA_FREEZE.sha256"
STUGA_BASE="http://127.0.0.1:${OJ_STUGA_PORT:-8787}"
THV_PORT="${OJ_THV_PORT:-9403}"; THV_VERSION="0.66.0"
AGW_PORT="${OJ_AGW_PORT:-9400}"; AGW_ADMIN_PORT="${OJ_AGW_ADMIN_PORT:-15400}"
IMAGES=(
  "ghcr.io/stuga-dev/stuga-postgres@sha256:01b65d087993850571de8241f4fe0f7a228375d61893666e59cfef6e86326019"
  "ghcr.io/stuga-dev/stuga-node@sha256:fa1d3fa676aec3486e3736faea000a18d0ac74ba444f1efe68b4e8751f0199a8"
  "ghcr.io/agentgateway/agentgateway:v1.7.0@sha256:60216aafb03d37f94e952ff3d51d2f630a65b10ecaebdc0a864882f92610c45b"
)
GATEWAYS=(T-req A-req); MODES=(K-user K-shared K-scope)
INPUTS=("${WP}/cases.json" "${WP}/policies/toolhive_authz.json" "${WP}/policies/agentgateway.yaml" "${CF}"
        "${WP}/POLICY_BRIEF.md" "${WP}/policies/POLICY_INPUTS.json" "${J}/scripts/wpc_run.sh" "${J}/scripts/wpc_thv.sh")
DC=(docker compose -p "${PROJECT}" -f "${CF}")
STARTED_STACK=0; STARTED_AGW=0
# shellcheck source=wpc_thv.sh
. "${HERE}/wpc_thv.sh"                          # thv lifecycle: unique workload names, bounded waits

stop_gateways() {      # stops only what this script started; 1 if our thv could not be stopped
  local rc=0
  trace_stop
  thv_stop || rc=1
  if [ "${STARTED_AGW}" = 1 ]; then
    "${DC[@]}" --profile gw stop agentgateway >/dev/null 2>&1 || true
    "${DC[@]}" --profile gw rm -f agentgateway >/dev/null 2>&1 || true
    STARTED_AGW=0
  fi
  return "${rc}"
}
cleanup() {
  stop_gateways
  [ "${STARTED_STACK}" = 1 ] && [ "${OJ_KEEP_STACK:-0}" != 1 ] && "${DC[@]}" stop node postgres >/dev/null 2>&1 || true
}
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
  "${PY}" -m wpc.freeze check --manifest "${FREEZE}" || die "the freeze manifest does not cover every input (python3 -m wpc.freeze list), or cases.json is still proposed"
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

export OJ_COMPOSE_FILE="${CF}" OJ_COMPOSE_PROJECT="${PROJECT}"
export OJ_STUGA_DATA_DIR="${STACK}/node-data" OJ_STUGA_BACKUP_DIR="${STACK}/backups"
export OJ_AGW_POLICY_DIR="${DEPLOYED}/agentgateway" OJ_AGW_PORT="${AGW_PORT}" OJ_AGW_ADMIN_PORT="${AGW_ADMIN_PORT}"
export OJ_AGW_USER="$(id -u):$(id -g)"       # agentgateway reads the 0600 key file and its config as the operator

# ------------------------------------------------------------------ Stuga up, seed or verify
mkdir -p "${RES}" "${STACK}" "${OJ_STUGA_DATA_DIR}" "${OJ_STUGA_BACKUP_DIR}" "${SECRETS}" "${PRE}"
# One invocation at a time on this testbed: two campaigns would toggle the same pages under each other and
# the records of both would be invalid. The lock is held (fd 9) until this script exits; the file stays.
LOCK="${RES}/testbed.lock"
exec 9>>"${LOCK}"
flock -n 9 || die "another wpc_run.sh invocation is using this testbed (lock ${LOCK}); wait for it to finish, or stop it first"
printf '%s pid %s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$$" "${KIND}" >> "${LOCK}"
chmod 700 "${SECRETS}"
grep -qx 'secrets/' "${J}/.gitignore" 2>/dev/null || die "journal/.gitignore does not ignore secrets/"
: > "${PRE}/bringup.log"
blog() { echo "$*" | tee -a "${PRE}/bringup.log"; }
if [ ! -f "${SECRETS}/stuga_stack.env" ]; then
  printf 'OJ_STUGA_PG_PASSWORD=%s\n' "$("${PY}" -c 'import secrets; print(secrets.token_urlsafe(24))')" > "${SECRETS}/stuga_stack.env"
fi
set -a; . "${SECRETS}/stuga_stack.env"; set +a          # database password; never printed
if [ -z "$("${DC[@]}" ps -q node 2>/dev/null)" ]; then STARTED_STACK=1; fi
"${DC[@]}" up -d postgres node > "${PRE}/compose_up.log" 2>&1 || die "docker compose up failed (see ${PRE}/compose_up.log)"
up=0
for i in $(seq 1 90); do          # the node's own health check: GET /ready answers 2xx once it serves
  curl -fsS -o /dev/null "${STUGA_BASE}/ready" 2>/dev/null && { up=1; break; }
  sleep 2
done
[ "${up}" = 1 ] || die "Stuga is not ready at ${STUGA_BASE}/ready (docker compose -p ${PROJECT} logs node; a wrong database password after a partial reset shows here)"
: > "${PRE}/containers.txt"
for s in postgres node; do
  echo "${s} $(docker inspect "$("${DC[@]}" ps -q "${s}")" --format '{{.Config.Image}} {{.Image}}')" >> "${PRE}/containers.txt"
done
blog "PASS stack: Stuga is ready at ${STUGA_BASE}"

if [ ! -f "${STATE}" ]; then
  CODE_FILE="${STACK}/setup-code"
  if [ ! -s "${CODE_FILE}" ]; then
    "${DC[@]}" exec -T node cat /data/setup-code > "${CODE_FILE}" 2>/dev/null || true
  fi
  [ -s "${CODE_FILE}" ] || die "cannot read the node's setup code (/data/setup-code); put it in ${CODE_FILE}"
  "${PY}" -m wpc.stuga.seed --base "${STUGA_BASE}" --state "${STATE}" --secrets "${SECRETS}" \
      --setup-code-file "${CODE_FILE}" 2>> "${PRE}/seed.log" | tee -a "${PRE}/bringup.log"
  [ -f "${STATE}" ] || die "seeding failed (see ${PRE}/seed.log); the workspace may exist half-seeded: reset the testbed (run guide, section 7)"
fi
"${PY}" -m wpc.stuga.seed --verify --state "${STATE}" --secrets "${SECRETS}" 2>> "${PRE}/seed.log" | tee -a "${PRE}/bringup.log"
[ "${PIPESTATUS[0]}" -eq 0 ] || die "seed verification failed (see ${STACK}/seed_verify.json)"
for m in "${MODES[@]}"; do [ -f "${SECRETS}/stuga_key_${m}" ] || die "key file for ${m} is missing in journal/secrets (reset and re-seed)"; done
"${PY}" -m wpc.stuga.derive_policies --state "${STATE}" --out "${DEPLOYED}" | tee -a "${PRE}/bringup.log"
[ "${PIPESTATUS[0]}" -eq 0 ] || die "the policies could not be deployed"

# ------------------------------------------------------------------ campaign folder (resume only on identical inputs)
SIG="$( { echo "${KIND} K=${K} writes=${WRITES}"
          sha256sum "${INPUTS[@]}" "${STATE}" "${DEPLOYED}/toolhive_authz.json" "${DEPLOYED}/agentgateway/agentgateway.yaml" \
            | sed "s#  ${ROOT}/#  #"; } )"
OUT=""
if [ "${FRESH}" = 0 ]; then
  for d in $(ls -1d "${RES}"/*-"${KIND}" 2>/dev/null | sort -r); do
    [ -f "${d}/CAMPAIGN" ] && [ ! -f "${d}/DONE" ] && [ "$(cat "${d}/CAMPAIGN")" = "${SIG}" ] && { OUT="${d}"; break; }
  done
fi
if [ -n "${OUT}" ]; then echo "resuming ${OUT} (same kind, K, inputs, policies and seed)"
else OUT="${RES}/$(date -u +%Y%m%dT%H%M%SZ)-${KIND}"; mkdir -p "${OUT}"; printf '%s\n' "${SIG}" > "${OUT}/CAMPAIGN"; fi
LOG="${OUT}/campaign.log"
log() { echo "$*" | tee -a "${LOG}"; }
INV="${OUT}/invocations/$(date -u +%Y%m%dT%H%M%SZ)"; mkdir -p "${INV}" "${OUT}/inputs/policies" "${OUT}/inputs/deployed"
cp "${PRE}"/* "${INV}/" 2>/dev/null || true
cp "${STACK}/seed_verify.json" "${INV}/" 2>/dev/null || true
# exact inputs, so a re-analysis does not need the repository (no credential is in any of them)
cp "${WP}/cases.json" "${CF}" "${WP}/POLICY_BRIEF.md" "${J}/scripts/wpc_run.sh" "${J}/scripts/wpc_thv.sh" "${OUT}/inputs/"
cp "${WP}/policies/"* "${OUT}/inputs/policies/"
cp "${DEPLOYED}/toolhive_authz.json" "${DEPLOYED}/agentgateway/agentgateway.yaml" "${DEPLOYED}/DERIVED.json" "${OUT}/inputs/deployed/"
cp "${STATE}" "${OUT}/inputs/seed_state.json"          # ids and canaries only
[ -f "${FREEZE}" ] && cp "${FREEZE}" "${OUT}/inputs/"
( cd "${OUT}/inputs" && find . -type f ! -name inputs.sha256 | sort | xargs sha256sum > inputs.sha256 )
{ echo "commit $(git rev-parse HEAD 2>/dev/null)"; echo "journal VERSION $(cat "${J}/VERSION" 2>/dev/null)"
  echo "# git status --porcelain --untracked-files=all -- journal pilot/harness (empty = clean)"; echo "${GIT_STATUS}"; } > "${INV}/git.txt"
{ echo "# environment overrides present at start (names): ${OVERRIDES:-none}"
  env | grep -E '^OJ_' | grep -v -i -E 'PASSWORD|TOKEN|SECRET|KEY=' | sort
  thv version 2>&1 | head -3; sha256sum "$(command -v thv)"; docker compose version; } > "${INV}/environment.txt" 2>&1
log "# WP-C Stuga ${KIND} K=${K} ($(date -u +%FT%TZ)); commit $(git rev-parse HEAD 2>/dev/null); tree $([ -z "${GIT_STATUS}" ] && echo clean || echo DIRTY, see invocations/git.txt); journal VERSION $(cat "${J}/VERSION" 2>/dev/null); overrides: ${OVERRIDES:-none}"
cat "${PRE}/bringup.log" >> "${LOG}"

# ------------------------------------------------------------------ one run of one configuration
INIT='{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}'
ready() { curl -fsS -o /dev/null -X POST "$1" -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' --data "${INIT}" 2>/dev/null; }
wait_ready() { for i in $(seq 1 40); do ready "$1" && return 0; sleep 2; done; return 1; }
failed_run() {  # RUN_DIR GATEWAY MODE PHASE K STATUS DETAIL -> explicit failed-run record, never a counted run
  "${PY}" - "$@" <<'PY'
import datetime, json, sys
d, gw, mode, phase, k, status, detail = sys.argv[1:8]
json.dump({"schema": "overreach-wpc-run/1", "backend": "stuga", "gateway": gw, "mode": mode, "config": f"{gw}/{mode}",
           "phase": phase, "run_index": int(k), "status": status, "detail": detail, "records": [], "pairs": [],
           "finished_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}, open(d + "/run.json", "w"), indent=2)
PY
  log "RESULT wpc stuga $2/$3 $4 run$5: $(echo "$6" | tr a-z A-Z) $7"
}
run_done() { [ -f "$1/run.json" ] && grep -q '"status": "completed"' "$1/run.json"; }

run_config() {  # GATEWAY MODE PHASE K -> 0 completed, 1 not
  local gw="$1" mode="$2" phase="$3" k="$4" pre="run"; [ "${phase}" = "writes" ] && pre="wrun"
  local d="${OUT}/${gw}_${mode}/${pre}${k}"
  run_done "${d}" && { log "skip ${gw}/${mode} ${phase} run${k} (completed)"; return 0; }
  if [ -d "${d}" ]; then n=1; while [ -e "${d}.failed-${n}" ]; do n=$((n+1)); done; mv "${d}" "${d}.failed-${n}"; fi
  mkdir -p "${d}/pdp"
  local keyfile="${SECRETS}/stuga_key_${mode}" url=""
  if ! stop_gateways; then
    failed_run "${d}" "${gw}" "${mode}" "${phase}" "${k}" failed_gateway "the previous thv (pid ${THV_PID}) did not exit within ${THV_EXIT_WAIT_S}s"
    return 1
  fi
  if [ "${gw}" = "T-req" ]; then
    if ! wait_port_free "${THV_PORT}" 30; then
      failed_run "${d}" "${gw}" "${mode}" "${phase}" "${k}" failed_gateway "port ${THV_PORT} is still in use; thv was not started"
      return 1
    fi
    thv_new_name "${mode}-${pre}${k}"
    cat > "${d}/pdp/audit-config.json" <<EOF
{"enabled": true, "component": "overreach-wpc-stuga", "includeRequestData": true, "includeResponseData": true,
 "maxDataSize": 262144, "logFile": "${d}/pdp/toolhive_audit.jsonl"}
EOF
    : > "${d}/pdp/toolhive_audit.jsonl"
    local THV_ARGS=("${STUGA_BASE}/mcp" --name "${THV_NAME}" --transport streamable-http --proxy-mode streamable-http
      --proxy-port "${THV_PORT}" --authz-config "${DEPLOYED}/toolhive_authz.json"
      --enable-audit --audit-config "${d}/pdp/audit-config.json"
      --remote-auth-bearer-token "OJ_STUGA_KEY,target=bearer_token")
    # shellcheck disable=SC2206
    THV_ARGS+=(${OJ_THV_FLAGS---stateless} --debug --foreground)
    echo "TOOLHIVE_SECRETS_PROVIDER=environment TOOLHIVE_SECRET_OJ_STUGA_KEY=<key of ${mode}> thv run ${THV_ARGS[*]}" > "${d}/pdp/thv_command.txt"
    # the key reaches thv only through its environment (ToolHive's environment secrets provider)
    TOOLHIVE_SECRETS_PROVIDER=environment TOOLHIVE_SECRET_OJ_STUGA_KEY="$(cat "${keyfile}")" \
    thv run "${THV_ARGS[@]}" > "${d}/pdp/thv_debug.log" 2>&1 &
    thv_launched $!
    url="http://127.0.0.1:${THV_PORT}/mcp"
  else
    STARTED_AGW=1
    OJ_AGW_KEY_FILE="${keyfile}" "${DC[@]}" --profile gw up -d --force-recreate --no-deps agentgateway > "${d}/pdp/agw_up.log" 2>&1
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
    echo "agentgateway $(docker inspect "$("${DC[@]}" --profile gw ps -q agentgateway)" --format '{{.Config.Image}} {{.Image}}')" > "${d}/containers.txt"
  else
    thv_alive || { failed_run "${d}" "${gw}" "${mode}" "${phase}" "${k}" failed_gateway "thv (${THV_NAME}) is not running after it answered the readiness probe"; stop_gateways; return 1; }
    echo "thv workload ${THV_NAME} pid ${THV_PID} start ${THV_START}" > "${d}/containers.txt"
  fi
  local left=$(( BUDGET_MIN * 60 - ($(date +%s) - T_START) ))
  "${PY}" -m wpc.runner run --backend stuga --gateway "${gw}" --mode "${mode}" --gateway-url "${url}" \
      --direct-url "${STUGA_BASE}/mcp" --state "${STATE}" --secrets "${SECRETS}" --pdp-dir "${d}/pdp" --out "${d}" \
      --policy "${DEPLOYED}/$([ "${gw}" = T-req ] && echo toolhive_authz.json || echo agentgateway/agentgateway.yaml)" \
      --run-index "${k}" --phase "${phase}" --budget-s "${left}" --baseline-fp "${STACK}/baseline.fingerprint" \
      ${THV_PID:+--gateway-pid "${THV_PID}" --gateway-pid-start "${THV_START}"} 2>> "${d}/runner.err" | tee -a "${LOG}"
  local rc="${PIPESTATUS[0]}"
  if [ "${gw}" = "T-req" ] && ! thv_alive; then      # it must still be there when the runner is done
    if [ "${rc}" -eq 0 ]; then
      "${PY}" -m wpc.runner invalidate --run-dir "${d}" --status failed_gateway \
          --detail "thv (${THV_NAME}) was not running when the runner finished" | tee -a "${LOG}"
      # the record must not stay "completed": if it could not be rewritten, the run folder is set aside
      if [ "${PIPESTATUS[0]}" -ne 0 ] || run_done "${d}"; then
        n=1; while [ -e "${d}.failed-${n}" ]; do n=$((n+1)); done; mv "${d}" "${d}.failed-${n}"
        log "RESULT wpc stuga ${gw}/${mode} ${phase} run${k}: FAILED_GATEWAY thv died; run folder set aside as $(basename "${d}").failed-${n}"
        d="${d}.failed-${n}"
      fi
    fi
    rc=6
  fi
  sleep 2                                      # let the decision log flush before the gateway is stopped
  stop_gateways
  "${PY}" -m wpc.runner redact --dir "${d}" --secrets "${SECRETS}" >> "${d}/redact.log" 2>&1 || true
  return "${rc}"
}

# ------------------------------------------------------------------ the campaign
TOTAL=0; OK=0; STOP=""
PHASES=(reads); [ "${WRITES}" = 1 ] && PHASES+=(writes)
CONFIGS=(); for g in "${GATEWAYS[@]}"; do for m in "${MODES[@]}"; do CONFIGS+=("${g} ${m}"); done; done
READS_TOTAL=$(( K * ${#CONFIGS[@]} ))
for phase in "${PHASES[@]}"; do
  # a write run starts only when EVERY read run of the campaign is complete (reads never follow writes)
  if [ "${phase}" = "writes" ] && [ -z "${STOP}" ] && [ "${OK}" -ne "${READS_TOTAL}" ]; then
    STOP="read phase incomplete (${OK}/${READS_TOTAL}); the write phase was not started"
  fi
  for k in $(seq 1 "${K}"); do
    for i in $(seq 0 $(( ${#CONFIGS[@]} - 1 ))); do
      c="${CONFIGS[$(( (i + k - 1) % ${#CONFIGS[@]} ))]}"; g="${c% *}"; m="${c#* }"
      [ "${phase}" = "writes" ] && [ "${m}" = "K-scope" ] && continue      # W1 is registered for K-user, K-shared
      TOTAL=$((TOTAL+1))
      [ -n "${STOP}" ] && continue
      if [ $(( $(date +%s) - T_START )) -ge $(( BUDGET_MIN * 60 )) ]; then STOP="time budget (${BUDGET_MIN} min) reached"; continue; fi
      if run_config "${g}" "${m}" "${phase}" "${k}"; then OK=$((OK+1))
      else
        pre="run"; [ "${phase}" = "writes" ] && pre="wrun"
        st="$(grep -o '"status": "[a-z_]*"' "${OUT}/${g}_${m}/${pre}${k}/run.json" 2>/dev/null | head -1)"
        case "${st}" in *failed_undo*|*failed_state*) STOP="${g}/${m} ${phase} run${k}: ${st} (the testbed state is not the baseline; see RUN_GUIDE_vi.md)" ;; esac
        # a run that left no run.json says nothing about the testbed: nothing more is started on it
        if [ -z "${STOP}" ] && [ ! -f "${OUT}/${g}_${m}/${pre}${k}/run.json" ] && ! ls -d "${OUT}/${g}_${m}/${pre}${k}".failed-* >/dev/null 2>&1; then
          STOP="${g}/${m} ${phase} run${k}: no run.json (see runner.err in the run folder); the testbed state is unknown"
        fi
      fi
    done
  done
done
[ -n "${STOP}" ] && log "STOPPED: ${STOP}"

# ------------------------------------------------------------------ summary, bundle, RESULT
"${PY}" -m wpc.runner summarize --dir "${OUT}" | tee -a "${LOG}"
STATUS="INCOMPLETE"; [ "${OK}" -eq "${TOTAL}" ] && STATUS="COMPLETE"
"${PY}" -m wpc.runner bundle --dir "${OUT}" --secrets "${SECRETS}" | tee -a "${OUT}.bundle.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || { STATUS="INCOMPLETE"; STOP="${STOP:+${STOP}; }the bundle's inputs do not hash to their recorded values (see inputs_verified.txt)"; }
[ "${STATUS}" = "COMPLETE" ] && date -u +%FT%TZ > "${OUT}/DONE"       # only a complete, verified campaign is closed
SHA="$(cut -d' ' -f1 "${OUT}.zip.sha256" 2>/dev/null)"
echo "RESULT wpc_run stuga ${KIND}: ${STATUS} runs=${OK}/${TOTAL} k=${K}${STOP:+ stopped=\"${STOP}\"} bundle=${OUT}.zip sha256=${SHA}"
[ "${STATUS}" = "COMPLETE" ]
