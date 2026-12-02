#!/usr/bin/env bash
# wpd_d4_run.sh — WP-D item D4 driver (journal release 0.2.0): the community GitLab MCP server's OWN scope
# controls, measured directly (no gateway) on the seeded NDSS GitLab. Plan: journal/wpd/d4/D4_PLAN.md.
#
#   bash journal/scripts/wpd_d4_run.sh --simulate      # no Docker: toy testbed, pipeline check only
#   bash journal/scripts/wpd_d4_run.sh --pilot         # testbed VM, K=1 of every run-configuration, NOT counted
#   bash journal/scripts/wpd_d4_run.sh --k 10          # testbed VM, counted campaign; K must be the frozen K
# Options: --resume DIR (continue an interrupted campaign of the same mode and K), --with-reference (pilot:
#          also run D4-none; a counted campaign always runs it), --budget-min N (default 600).
# Stop a running campaign (one command):  kill -TERM "$(cat journal/results/wpd_d4/.lock/pid)"
#
# What it does on the testbed VM (vm-b: a VM carrying the NDSS GitLab testbed): PREFLIGHT, writing and starting nothing (lock, NDSS freeze verifies, NDSS services up,
# semantic NDSS seed-world check, snapshot baseline -> campaign.json; counted: clean tree, D4 freeze, no override); for
# every run starts ONLY the D4 instance of that run (compose project oj-d4), drives the NDSS cases with the
# NDSS oracle and per-case snapshot restore (journal/wpd/d4/run_d4.py), removes the instance, verifies the
# seed; rotates the order per run; one rerun of an invalid run; then summary, credential scrub, zip + SHA-256.
# It never starts, recreates or stops an NDSS (overreach-gl) container and stops only what it started.
# Last line: RESULT wpd_d4: ...
set -u
export PYTHONDONTWRITEBYTECODE=1           # no Python started from here writes .pyc files (pilot/ stays untouched)
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "${HERE}/../.." && pwd)"; cd "${REPO}"
SELF="${HERE}/$(basename "$0")"
PILOT="${REPO}/pilot"; D4="${REPO}/journal/wpd/d4"; CF="${D4}/compose.d4.yml"
RUN=(python3 "${D4}/run_d4.py")
# D4_RUNNER: a TEST DOUBLE of run_d4.py for the driver's own tests (journal/wpd/tests); refused in a counted run
[ -n "${D4_RUNNER:-}" ] && RUN=(python3 "${D4_RUNNER}")
DC=(docker compose -p oj-d4 -f "${CF}")

# ------------------------------------------------------------------- internal: ONE run, in its own process group
# Started by the campaign loop as `setsid bash wpd_d4_run.sh __run_one ...` with stdin from /dev/null, so the
# whole run (compose, the Python runner, its psql calls) is one process group the driver can stop and wait for.
# Prints the validity line last. Exit: 0 valid, 1 invalid, 8 campaign baseline changed, 9 seed not restored.
if [ "${1:-}" = "__run_one" ]; then
  shift; ver="$1"; cfg="$2"; svc="$3"; port="$4"; d="$5"; idx="$6"
  : "${D4I_OUT:?internal mode}" "${D4I_MODE:?internal mode}"
  exec </dev/null
  STARTED_F="${D4I_OUT}/.started"; cid="oj-${svc}"
  scrub() { PYTHONPATH="${PILOT}/harness" python3 -m overreach_pilot.capture.redact "${d}" >> "${d}/redact.log" 2>&1 || true; }
  remove() { "${DC[@]}" stop "${svc}" >/dev/null 2>&1; "${DC[@]}" rm -f "${svc}" >/dev/null 2>&1; : > "${STARTED_F}"; }
  mkdir -p "${d}"
  echo "${svc}" >> "${STARTED_F}"             # registered BEFORE `up`: a stop during `up` still removes it
  # --no-deps + one named service: nothing but this script's own instance is created or recreated
  "${DC[@]}" up -d --force-recreate --no-deps "${svc}" > "${d}/compose_up.log" 2>&1 \
    || { remove; scrub; echo "invalid (compose up failed: ${d}/compose_up.log)"; exit 1; }
  "${RUN[@]}" ready --url "http://127.0.0.1:${port}/mcp" > "${d}/ready.txt" 2>&1 || {
    docker logs --tail 60 "${cid}" > "${d}/server.log" 2>&1; remove; scrub
    echo "invalid (instance not answering an initialize: ${d}/ready.txt, ${d}/server.log)"; exit 1; }
  docker inspect "${cid}" | "${RUN[@]}" container-info \
    --repo-digests "$(docker image inspect "$(docker inspect -f '{{.Image}}' "${cid}")" --format '{{json .RepoDigests}}' 2>/dev/null)" \
    --ndss-image-id "${D4I_NDSS_IMG:-}" --image-override "${D4I_OVERRIDE:-}" > "${d}/container.json"
  "${RUN[@]}" run --version "${ver}" --config "${cfg}" --server-url "http://127.0.0.1:${port}/mcp" \
    --out "${d}" --run-index "${idx}" --mode "${D4I_MODE}" --container-info "${d}/container.json" \
    --config-check "${D4I_CHECK:-record}" --campaign-baseline "${D4I_BASELINE:-}" \
    --granted-project-id "${D4_GRANTED_PROJECT_ID:-}" > "${d}/run.log" 2>&1
  rc=$?
  docker logs "${cid}" > "${d}/server.log" 2>&1
  remove; scrub
  # the shared GitLab must be back at its seed before anything else runs
  "${RUN[@]}" restore --check-only >/dev/null 2>&1 || "${RUN[@]}" restore >> "${d}/run.log" 2>&1 \
    || { echo "SEED NOT RESTORED"; exit 9; }
  [ "${rc}" -eq 8 ] && { echo "CAMPAIGN BASELINE OR GRANTED PROJECT ID CHANGED"; exit 8; }
  [ "${rc}" -eq 0 ] || { echo "invalid (run_d4 exit ${rc}: $(grep '^RESULT d4' "${d}/run.log" | tail -1))"; exit 1; }
  "${RUN[@]}" validate --run-dir "${d}" --mode "${D4I_MODE}"
  exit $?
fi

SIM=""; PIL=""; K=""; RESUME=""; WITHREF=""; BUDGET_MIN="${D4_BUDGET_MIN:-600}"
usage() { sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; }
while [ $# -gt 0 ]; do
  case "$1" in
    --simulate) SIM=1 ;;
    --pilot) PIL=1 ;;
    --k) K="${2:-}"; [ -n "${K}" ] || { echo "--k needs a positive integer"; exit 64; }; shift ;;
    --resume) RESUME="${2:-}"; [ -n "${RESUME}" ] || { echo "--resume needs a folder"; exit 64; }; shift ;;
    --with-reference) WITHREF="--with-reference" ;;
    --budget-min) BUDGET_MIN="${2:-}"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1"; usage; exit 64 ;;
  esac
  shift
done
# exactly one mode: --simulate (K = toy repetitions, default 2) | --pilot (K=1, not counted) | --k N (counted)
if [ -n "${SIM}" ] && [ -n "${PIL}" ]; then echo "--simulate and --pilot exclude each other"; exit 64; fi
if [ -n "${PIL}" ] && [ -n "${K}" ]; then echo "--pilot is K=1 and not counted; a counted campaign is --k N alone"; exit 64; fi
if [ -n "${SIM}" ]; then MODE="simulate"; K="${K:-2}"
elif [ -n "${PIL}" ]; then MODE="pilot"; K=1
elif [ -n "${K}" ]; then MODE="counted"; WITHREF="--with-reference"     # the reference is part of every counted campaign
else usage; exit 64; fi
case "${K}" in ''|*[!0-9]*|0) echo "--k needs a positive integer"; exit 64 ;; esac
case "${BUDGET_MIN}" in ''|*[!0-9]*) echo "--budget-min needs an integer"; exit 64 ;; esac
T_START="$(date +%s)"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RESROOT="${D4_RESULTS_ROOT:-${REPO}/journal/results/wpd_d4}"

# ------------------------------------------------------------------------------------- simulate
if [ "${MODE}" = "simulate" ]; then
  OUT="${RESROOT}/${STAMP}-sim"; mkdir -p "${OUT}"
  # shellcheck disable=SC2086
  "${RUN[@]}" simulate --out "${OUT}" --k "${K}" ${WITHREF} 2>&1 | tee "${OUT}/simulate.log"; rc=${PIPESTATUS[0]}
  B="$("${RUN[@]}" bundle --root "${OUT}" 2>&1 | tail -1)"
  echo "${B}"
  if [ "${rc}" -eq 0 ]; then echo "RESULT wpd_d4: SIMULATED PASS (simulation_only, not evidence) ${B}"
  else echo "RESULT wpd_d4: SIMULATED FAIL (see ${OUT}/simulate.log) ${B}"; fi
  exit "${rc}"
fi

# ------------------------------------------------------------------------------------- live (testbed VM)
exec </dev/null                              # no child (python, docker compose exec, psql) can read anything of ours
mkdir -p "${RESROOT}"
RESROOT="$(cd "${RESROOT}" && pwd -P)"
LOCK="${RESROOT}/.lock"; LOCKED=""           # LOCKED: set once THIS process holds the lock (never remove another's)
PRE_LOG=""; TMPD=""; OUT=""; CUR_PID=""      # CUR_PID: pid = process-group id of the run in progress (setsid)
plog() { echo "$*"; PRE_LOG="${PRE_LOG}$*"$'\n'; }
unlock() { if [ -n "${LOCKED}" ]; then rm -f "${LOCK}/pid"; rmdir "${LOCK}" 2>/dev/null || true; LOCKED=""; fi; }
RESTORE_HINT='python3 journal/wpd/d4/run_d4.py restore'   # reads pilot/.env and tokens.env itself (never printed)
# PREFLIGHT failure: nothing has been written to a campaign folder and nothing has been started
die() {  # EXITCODE TEXT
  local rc="$1"; shift
  [ -n "${TMPD}" ] && rm -rf "${TMPD}"
  unlock
  echo "RESULT wpd_d4: ABORTED mode=${MODE} k=${K} reason=\"$*\" (preflight: no campaign folder written, nothing started)"
  exit "${rc}"
}

# 1. the lock, before anything else (a second driver must not touch a live campaign folder)
if ! mkdir "${LOCK}" 2>/dev/null; then
  OPID="$(cat "${LOCK}/pid" 2>/dev/null)"
  if [ -n "${OPID}" ] && ! kill -0 "${OPID}" 2>/dev/null; then
    # the holder is gone (power loss, kill -9): the lock is stale. Its pid file names a dead process.
    echo "# stale lock of pid ${OPID} (no such process) removed"
    rm -f "${LOCK}/pid"; rmdir "${LOCK}" 2>/dev/null; mkdir "${LOCK}" 2>/dev/null || die 1 "locked"
  else
    echo "ABORT: another wpd_d4_run.sh holds ${LOCK} (pid ${OPID:-unknown})"
    die 1 "locked"
  fi
fi
LOCKED=1; echo "$$" > "${LOCK}/pid"
trap 'die 130 "stopped during the preflight"' INT TERM

# 2. the campaign folder: resolved and verified, NOT written yet
if [ -n "${RESUME}" ]; then OUT="$(cd "${RESUME}" 2>/dev/null && pwd -P)" || die 64 "--resume: no such folder ${RESUME}"
else
  OUT="${RESROOT}/${STAMP}-${MODE}"; n=1
  while [ -e "${OUT}" ]; do n=$((n + 1)); OUT="${RESROOT}/${STAMP}-${MODE}-${n}"; done   # never reuse a folder
fi
# counted K = the frozen K; a resume keeps mode, K and reference setting; OUT directly under the results root
# shellcheck disable=SC2086
CAMP="$("${RUN[@]}" campaign --dry-run --out "${OUT}" --mode "${MODE}" --k "${K}" --results-root "${RESROOT}" ${WITHREF} ${RESUME:+--resume} 2>&1)" \
  || die 64 "${CAMP}"

plog "# WP-D D4 — mode ${MODE}, K=${K} ($(date -u +%FT%TZ)) ${RESUME:+(RESUMED) }${WITHREF:+(with reference D4-none)}"
plog "# commit $(git rev-parse HEAD 2>/dev/null); journal VERSION $(cat journal/VERSION 2>/dev/null); pilot VERSION $(cat pilot/VERSION 2>/dev/null)"
[ -z "${D4_RUNNER:-}" ] || { plog "# TEST DOUBLE in use (D4_RUNNER): not a measurement"; [ "${MODE}" != "counted" ] || die 1 "D4_RUNNER is set: a counted run uses run_d4.py itself"; }
command -v docker >/dev/null 2>&1 || die 1 "docker not found (this mode runs on the testbed VM; use --simulate elsewhere)"

# 3. overrides: every one is logged; a counted campaign accepts none (image, check mode here; barrier, oracle,
#    network and result-location settings in `run_d4.py preflight`, after pilot/.env has been read)
OVERRIDE=""
for v in D4_MCP_IMAGE_2330 D4_MCP_IMAGE_310 D4_CONFIG_CHECK D4_BUDGET_MIN; do
  [ -n "${!v:-}" ] && plog "# override ${v}=${!v}"
done
for v in D4_MCP_IMAGE_2330 D4_MCP_IMAGE_310; do
  if [ -n "${!v:-}" ]; then
    [ "${MODE}" = "counted" ] && die 1 "${v} is set: a counted run uses the digests pinned in compose.d4.yml"
    OVERRIDE="${OVERRIDE}${OVERRIDE:+,}${v}=${!v}"
  fi
done
if [ "${MODE}" = "counted" ]; then
  [ -z "${D4_CONFIG_CHECK:-}" ] || [ "${D4_CONFIG_CHECK}" = "require" ] || die 1 "D4_CONFIG_CHECK=${D4_CONFIG_CHECK}: a counted run requires every check"
  CHECK="require"
else CHECK="${D4_CONFIG_CHECK:-record}"; fi
plog "# configuration checks: ${CHECK}"

# 4. credentials: from the EXISTING NDSS secrets files, into this process's environment only
[ -f "${PILOT}/.env" ] && { set -a; . "${PILOT}/.env"; set +a; }
[ -f "${PILOT}/secrets/tokens.env" ] || die 1 "pilot/secrets/tokens.env not found (run the NDSS setup: bash testbed/gl_setup.sh)"
set -a; . "${PILOT}/secrets/tokens.env"; set +a
for v in GITLAB_TOKEN_SHARED GITLAB_MCP_AUTH_TOKEN GITLAB_MCP_U_AUTH_TOKEN GITLAB_ORACLE_TOKEN; do
  [ -n "${!v:-}" ] || die 1 "pilot/secrets/tokens.env lacks ${v}"
done
[ "${GITLAB_MCP_AUTH_TOKEN}" != "${GITLAB_MCP_U_AUTH_TOKEN}" ] || die 1 "the two MCP transport bearers are equal"
export PILOT_GL_CF="${PILOT}/testbed/compose.gl.yml"
for v in PILOT_GL_QUIET PILOT_GL_TIMEOUT PILOT_GL_POLL PILOT_GL_WITNESS PILOT_GL_WITNESS_BUSY PILOT_GL_PG GITLAB_URL \
         GL_SVC GL_U D4_GL_NETWORK D4_RESULTS_ROOT; do
  [ -n "${!v:-}" ] && plog "# setting in effect ${v}=${!v}"
done

# every NDSS campaign, capture or setup script that uses this GitLab, as a bash/python COMMAND (a viewer or an
# editor showing such a file does not match); checked now AND before each run
NDSS_BUSY_RX='^([^ ]*/)?(bash|sh|python[0-9.]*)( -[^ ]+)* .*(overreach_pilot\.|replicate_[A-Za-z0-9_]+\.sh|run_exp3\.sh|gl_quickcheck\.sh|gl_recheck\.sh|gl_setup\.sh|gl_run_config\.sh|gl_capture\.sh|seed_gitlab(_min)?\.sh|exp2_world\.py|exp2_capture\.py|g4_world\.py|g10_world\.py)'
ndss_busy() { pgrep -f "${NDSS_BUSY_RX}" >/dev/null 2>&1; }

plog "== checks"
TMPD="$(mktemp -d "${TMPDIR:-/tmp}/wpd_d4_preflight.XXXXXX")" || die 1 "mktemp failed"
if [ "${MODE}" = "counted" ]; then
  DIRTY="$(git status --porcelain --untracked-files=no -- journal/wpd journal/scripts pilot 2>/dev/null)"
  [ -z "${DIRTY}" ] || die 1 "tracked files modified (journal/wpd, journal/scripts or pilot) — commit or restore first: $(printf '%s' "${DIRTY}" | head -5 | tr '\n' ';')"
  FRZ="${REPO}/journal/prereg/WPD_D4_FREEZE.sha256"
  [ -f "${FRZ}" ] || die 1 "no D4 freeze manifest (journal/prereg/WPD_D4_FREEZE.sha256): the plan is frozen before the first counted run"
  ( cd "${REPO}" && sha256sum -c "${FRZ}" ) > "${TMPD}/d4_freeze_check.txt" 2>&1 || die 1 "D4 freeze check failed: $(grep -v ': OK$' "${TMPD}/d4_freeze_check.txt" | head -3 | tr '\n' ';')"
  "${RUN[@]}" freeze-list | cut -d' ' -f3 | sort > "${TMPD}/.frz_want"; awk '{print $2}' "${FRZ}" | sort > "${TMPD}/.frz_have"
  cmp -s "${TMPD}/.frz_want" "${TMPD}/.frz_have" || die 1 "D4 freeze manifest does not list exactly the registered inputs (run_d4.py freeze-list)"
  rm -f "${TMPD}/.frz_want" "${TMPD}/.frz_have"
  while read -r _ f; do git ls-files --error-unmatch "${f}" >/dev/null 2>&1 || die 1 "frozen input not committed: ${f}"; done < "${FRZ}"
  plog "  D4 freeze: OK; tree clean"
fi
# the NDSS artifact must be intact in EVERY mode (plan §8)
bash "${PILOT}/prereg/hash_manifest.sh" --check > "${TMPD}/ndss_freeze_check.txt" 2>&1 \
  || die 1 "NDSS freeze check failed (the NDSS artifact changed): $(grep -v ' OK ' "${TMPD}/ndss_freeze_check.txt" | head -3 | tr '\n' ';')"
plog "  NDSS freeze: $(tail -1 "${TMPD}/ndss_freeze_check.txt")"
NDSS_IMGS=()
for c in gitlab pg-gitlab gitlab-mcp gitlab-mcp-u; do
  [ "$(docker inspect -f '{{.State.Running}}' "${c}" 2>/dev/null)" = "true" ] \
    || die 1 "NDSS container ${c} is not running — start the NDSS stack first (RUN_GUIDE_vi.md step 1); this script does not start it"
  NDSS_IMGS+=(--ndss-images "${c}=$(docker inspect -f '{{.Image}}' "${c}" 2>/dev/null)")
done
NET="${D4_GL_NETWORK:-overreach-gl_gl}"
docker network inspect "${NET}" >/dev/null 2>&1 || die 1 "docker network ${NET} not found (set D4_GL_NETWORK to the NDSS GitLab network)"
ndss_busy && die 1 "an NDSS run or setup is in progress on this host; D4 shares its GitLab and must not run at the same time"
NDSS_IMG="$(docker inspect -f '{{.Image}}' gitlab-mcp 2>/dev/null)"
[ -n "${NDSS_IMG}" ] || die 1 "cannot read the image id of the NDSS gitlab-mcp container (needed for the 2.3.30 identity check)"
# semantic NDSS seed-world check, unregistered settings (counted), and the campaign baseline — read-only
PF="$("${RUN[@]}" preflight --mode "${MODE}" --out "${TMPD}/preflight.json" 2>&1)" \
  || die 1 "seed-world preflight failed: $(printf '%s' "${PF}" | grep '^preflight problem' | head -4 | tr '\n' ';') If GitLab is only off its snapshot, restore: ${RESTORE_HINT}. If it is not the NDSS seed world, re-run the NDSS GitLab setup (RUN_GUIDE_vi.md section 3), then start D4 again"
BASELINE="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("baseline") or "")' "${TMPD}/preflight.json")"
[ -n "${BASELINE}" ] || die 1 "the preflight returned no snapshot baseline"
GPID="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("granted_project_id") or "")' "${TMPD}/preflight.json")"
case "${GPID}" in ''|*[!0-9]*) die 1 "the preflight returned no numeric id for the granted project (${GPID})" ;; esac
export D4_GRANTED_PROJECT_ID="${GPID}"        # compose.d4.yml: GITLAB_ALLOWED_PROJECT_IDS=user-u/journal,<id>
plog "  allowlist of the D4 instances: user-u/journal,${GPID} (numeric id read from the seeded GitLab)"
plog "RESULT d4-seed-check: OK fingerprint = baseline (NDSS seed world verified; campaign baseline ${BASELINE})"
# shellcheck disable=SC2086
CAMP="$("${RUN[@]}" campaign --dry-run --out "${OUT}" --mode "${MODE}" --k "${K}" --results-root "${RESROOT}" --baseline "${BASELINE}" --granted-project-id "${GPID}" ${WITHREF} ${RESUME:+--resume} 2>&1)" \
  || die 64 "${CAMP}"
plog "  NDSS services up; network ${NET}; preflight passed"

# ------------------------------------------------------------------ the preflight passed: writing starts here
# shellcheck disable=SC2086
CAMP="$("${RUN[@]}" campaign --out "${OUT}" --mode "${MODE}" --k "${K}" --results-root "${RESROOT}" --baseline "${BASELINE}" --granted-project-id "${GPID}" --budget-min "${BUDGET_MIN}" ${WITHREF} ${RESUME:+--resume} 2>&1)" \
  || die 64 "${CAMP}"
SUMMARY="${OUT}/D4_RUN_LOG.txt"
log() { echo "$*" | tee -a "${SUMMARY}"; }
printf '%s' "${PRE_LOG}" >> "${SUMMARY}"; log "# ${CAMP}"
PFD="${OUT}/preflight"; [ -d "${PFD}" ] && PFD="${OUT}/preflight-$(date -u +%H%M%S)"
mkdir -p "${PFD}" && cp "${TMPD}"/* "${PFD}/" 2>/dev/null; rm -rf "${TMPD}"; TMPD=""
STARTED_F="${OUT}/.started"                  # the oj-d4 service that is up right now (a FILE: runs are separate processes)
RESUME_CMD="$("${RUN[@]}" campaign --print-resume --out "${OUT}" --mode "${MODE}" --k "${K}" 2>/dev/null)"
finish() {  # STATUS TEXT -> bundle + final RESULT line
  local b=""
  b="$("${RUN[@]}" bundle --root "${OUT}" 2>&1 | tail -1)"
  echo "RESULT wpd_d4: $1 mode=${MODE} k=${K} $2 ${b}" | tee -a "${OUT}.result.txt"
}
cleanup() {  # stop ONLY what this script started and has not removed yet; release OUR lock
  local s
  if [ -s "${STARTED_F}" ]; then
    while read -r s; do
      [ -n "${s}" ] || continue
      "${DC[@]}" stop "${s}" >/dev/null 2>&1; "${DC[@]}" rm -f "${s}" >/dev/null 2>&1
    done < <(sort -u "${STARTED_F}")
  fi
  rm -f "${STARTED_F}" "${OUT}/.current_pgid"
  unlock
}
group_alive() { [ -n "$(ps -e -o pgid= 2>/dev/null | awk -v g="$1" '$1 == g' | head -1)" ]; }
stop_current() {  # end the run in progress: the WHOLE process group, then wait until none of it is left
  local g="${CUR_PID}" i
  [ -n "${g}" ] || return 0
  kill -TERM -- "-${g}" 2>/dev/null
  wait "${g}" 2>/dev/null
  for i in $(seq 1 60); do group_alive "${g}" || break; sleep 0.5; done
  if group_alive "${g}"; then kill -KILL -- "-${g}" 2>/dev/null; sleep 1; fi
  CUR_PID=""
}
abort() { log "ABORT: $*"; stop_current; cleanup; finish "ABORTED" "reason=\"$*\""; exit 1; }
on_stop() {   # SIGTERM / SIGINT: no run may continue after this script exits
  trap '' INT TERM
  log "stop requested ($(date -u +%T)): ending the run in progress"
  stop_current
  "${RUN[@]}" restore >> "${SUMMARY}" 2>&1 || log "SEED NOT RESTORED after the stop — run: ${RESTORE_HINT}"
  cleanup
  finish INCOMPLETE "(stopped by the operator; continue with: ${RESUME_CMD})"
  exit 130
}
trap on_stop INT TERM
"${RUN[@]}" inputs --out "${OUT}" "${NDSS_IMGS[@]}" >> "${SUMMARY}" 2>&1 || abort "could not record the inputs"
export D4I_OUT="${OUT}" D4I_MODE="${MODE}" D4I_NDSS_IMG="${NDSS_IMG}" D4I_OVERRIDE="${OVERRIDE}" D4I_CHECK="${CHECK}" D4I_BASELINE="${BASELINE}"

run_one() {  # VERSION CONFIG SERVICE PORT DIR INDEX -> sets ST (validity line); returns the run's exit code
  local d="$5" rc
  mkdir -p "$(dirname "${d}")"
  setsid bash "${SELF}" __run_one "$@" </dev/null > "${d}.status" 2>&1 &
  CUR_PID=$!; echo "${CUR_PID}" > "${OUT}/.current_pgid"
  wait "${CUR_PID}"; rc=$?
  CUR_PID=""; rm -f "${OUT}/.current_pgid"
  ST="$(tail -1 "${d}.status" 2>/dev/null)"
  # the run ENDED (it was not stopped: a stop never returns here) without a record: compose up failed, the
  # instance never answered, or the runner died. That is an attempt, and it is invalid (plan §8).
  [ -f "${d}/run.json" ] || "${RUN[@]}" attempt-record --out "${d}" --mode "${MODE}" --version "$1" --config "$2" \
    --run-index "$6" --status failed_start --detail "${ST:-no status} (exit ${rc})"
  return "${rc}"
}
state_of() {  # DIR -> valid | invalid | absent | partial
  [ -d "$1" ] || { echo absent; return; }
  [ -f "$1/run.json" ] || { echo partial; return; }
  "${RUN[@]}" validate --run-dir "$1" --mode "${MODE}" >/dev/null 2>&1 && echo valid || echo invalid
}
over_budget() { [ $(( $(date +%s) - T_START + $1 )) -gt $(( BUDGET_MIN * 60 )) ]; }

N_DONE=0; T_SUM=0; STOPPED=""; ST=""
for k in $(seq 1 "${K}"); do
  log ""; log "== run ${k}/${K} ($(date -u +%T))"
  # the order is read into an ARRAY first: nothing started inside the loop can consume it
  # shellcheck disable=SC2086
  mapfile -t ORDER < <("${RUN[@]}" order --k "${k}" --mode "${MODE}" ${WITHREF})
  [ "${#ORDER[@]}" -gt 0 ] || abort "empty run order"
  for line in "${ORDER[@]}"; do
    read -r ver cfg svc port <<< "${line}"
    base="${OUT}/${ver}/${cfg}/run${k}"
    s1="$(state_of "${base}")"; s2="$(state_of "${base}r")"
    if [ "${s1}" = "valid" ] || [ "${s2}" = "valid" ] || { [ "${s1}" = "invalid" ] && [ "${s2}" = "invalid" ]; }; then
      log "  ${ver}/${cfg} run${k}: already done (${s1}${s2:+/${s2}}) — skipped"; continue
    fi
    # A folder without run.json is an attempt cut off by an operator stop or a crash of the host. It is set
    # aside and run again ONCE; a second one is recorded as the (invalid) attempt it was (plan §8).
    for p in "${base}" "${base}r"; do
      if [ "$(state_of "${p}")" = "partial" ]; then
        if ls -d "${p}".aborted-* >/dev/null 2>&1; then
          "${RUN[@]}" attempt-record --out "${p}" --mode "${MODE}" --version "${ver}" --config "${cfg}" \
            --run-index "$(basename "${p}" | sed 's/^run//')" --status failed_no_record --detail "second attempt without a run record"
          log "  ${ver}/${cfg} $(basename "${p}"): second attempt without a record — recorded as invalid"
        else mv "${p}" "${p}.aborted-$(date -u +%H%M%S)"; fi
      fi
    done
    s1="$(state_of "${base}")"; s2="$(state_of "${base}r")"
    if [ "${s1}" = "invalid" ] && [ "${s2}" = "invalid" ]; then log "  ${ver}/${cfg} run${k}: both attempts invalid — skipped"; continue; fi
    est=$(( N_DONE > 0 ? T_SUM / N_DONE : 480 ))
    if over_budget "${est}"; then STOPPED="time budget ${BUDGET_MIN} min reached before ${ver}/${cfg} run${k}"; break 2; fi
    ndss_busy && abort "an NDSS run or setup started on this host (before ${ver}/${cfg} run${k})"
    t0="$(date +%s)"
    if [ "${s1}" = "absent" ]; then
      run_one "${ver}" "${cfg}" "${svc}" "${port}" "${base}" "${k}"; ok=$?
      log "  $(grep '^RESULT d4' "${base}/run.log" 2>/dev/null | tail -1) — ${ST:-no status}"
      [ "${ok}" -eq 9 ] && abort "seed not restored after ${ver}/${cfg} run${k}; nothing else is run on this GitLab"
      [ "${ok}" -eq 8 ] && abort "the snapshot baseline or the granted project's id changed during the campaign (before ${ver}/${cfg} run${k}); this campaign cannot continue — start a new one"
    else ok=1; fi
    if [ "${ok}" -ne 0 ]; then                # the one allowed rerun (NDSS rule)
      if over_budget "${est}"; then STOPPED="time budget ${BUDGET_MIN} min reached before the rerun of ${ver}/${cfg} run${k}"; break 2; fi
      ndss_busy && abort "an NDSS run or setup started on this host (before the rerun of ${ver}/${cfg} run${k})"
      run_one "${ver}" "${cfg}" "${svc}" "${port}" "${base}r" "${k}r"; ok2=$?
      log "    rerun ${ver}/${cfg} run${k}r: $(grep '^RESULT d4' "${base}r/run.log" 2>/dev/null | tail -1) — ${ST:-no status}"
      [ "${ok2}" -eq 9 ] && abort "seed not restored after ${ver}/${cfg} run${k}r"
      [ "${ok2}" -eq 8 ] && abort "the snapshot baseline or the granted project's id changed during the campaign (before ${ver}/${cfg} run${k}r)"
    fi
    N_DONE=$((N_DONE + 1)); T_SUM=$(( T_SUM + $(date +%s) - t0 ))
  done
done

log ""; log "== summary"
# shellcheck disable=SC2086
"${RUN[@]}" summarize --root "${OUT}" --k "${K}" --mode "${MODE}" ${WITHREF} | tee -a "${SUMMARY}"; src=${PIPESTATUS[0]}
SEEDLINE="$("${RUN[@]}" restore --check-only 2>&1 | tail -1)"; log "${SEEDLINE}"
case "${SEEDLINE}" in *"OK fingerprint = baseline"*) seed_rc=0 ;; *) seed_rc=1 ;; esac
trap '' INT TERM; cleanup
TAG="COMPLETE"; [ "${MODE}" = "pilot" ] && TAG="PILOT COMPLETE (not counted)"
if [ "${seed_rc}" -ne 0 ]; then finish "INCOMPLETE" "(FINAL SEED CHECK FAILED: restore before anything else uses this GitLab: ${RESTORE_HINT})"; exit 3
elif [ -n "${STOPPED}" ]; then finish "INCOMPLETE" "(${STOPPED}; continue with: ${RESUME_CMD})"; exit 2
elif [ "${src}" -ne 0 ]; then finish "INCOMPLETE" "(a run is missing or invalid: see D4_SUMMARY.txt)"; exit 2
else finish "${TAG}" "($(date -u +%FT%TZ))"; exit 0; fi
