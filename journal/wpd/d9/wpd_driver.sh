#!/usr/bin/env bash
# wpd_driver.sh ITEM ... — shared campaign driver of WP-D items D7 and D5 (ITEM = d7 | d5). Started through
# journal/scripts/wpd_d7_run.sh / wpd_d5_run.sh. Plans: journal/wpd/d7/D7_PLAN.md, journal/wpd/d5/D5_PLAN.md.
#
# D9 COPY (journal/wpd/d9/wpd_driver.sh): DERIVED from the frozen journal/wpd/d8/wpd_driver.sh (D8's copy of
# D7b's copy of the frozen D7 driver) for item d9 (paper E15; plan journal/wpd/d9/D9_PLAN.md, GitLab half on
# vm-e), started through journal/scripts/wpd_d9_run.sh vm-e. The ONLY differences from the D8 copy are the lines
# marked `# D9:` (test_d9.py compares the two files line by line): ITEM d9 is accepted; the frozen items D7, D5,
# D7b and D8 are siblings (busy and lock checks, and their late-write windows); the D7, D5, D7b and D8 freeze
# manifests must verify in every mode (this item imports their frozen runners, the shared engine and E14's
# screen); `--preflight` runs every check, writes a preflight folder and its bundle, and starts nothing; messages
# name this item's commands and run guide. Lines marked `# D8:` / `# D7b:` are those items' own changes, kept.
# D8 COPY (journal/wpd/d8/wpd_driver.sh): DERIVED from the frozen journal/wpd/d7b/wpd_driver.sh (itself D7b's copy of
# the frozen D7 driver) for item d8 (paper E14; plan journal/wpd/d8/D8_PLAN.md, GitLab half on vm-e), started through
# journal/scripts/wpd_d8_run.sh vm-e. The ONLY differences from the D7b copy are the lines marked `# D8:` (test_d8.py
# compares the two files line by line): ITEM d8 is accepted; the frozen items D7, D5 and D7b are siblings (busy and
# lock checks, and the D8 late-write window); the D7, D5 and D7b freeze manifests must verify in every mode (this
# item imports their frozen runners and the shared engine); messages name this item's commands and run guide. The
# lines marked `# D7b:` are D7b's own changes to the D7 driver, kept unchanged.
#
#   bash journal/scripts/wpd_<item>_run.sh --simulate      # no Docker: toy testbed, pipeline check only
#   bash journal/scripts/wpd_<item>_run.sh --pilot         # testbed VM, K=1 of every run-configuration, NOT counted
#   bash journal/scripts/wpd_<item>_run.sh --k 10          # testbed VM, counted campaign; K must be the frozen K
# Options: --resume DIR (continue an interrupted campaign of the same mode and K), --budget-min N (default 600).
# Stop a running campaign (one command):  kill -TERM "$(cat journal/results/wpd_<item>/.lock/pid)"
#
# On the testbed VM (vm-b, carrying the NDSS GitLab testbed, AFTER the D4 campaign): PREFLIGHT, writing and
# starting nothing (lock, and D4's lock held too so the frozen D4 driver refuses to start; no other WP-D or NDSS
# run on this GitLab, and no run left by an earlier driver of this item; D4 and NDSS freezes verify; NDSS
# services up; semantic NDSS seed-world check; seed tokens outlive the time budget; snapshot baseline ->
# campaign.json; counted: clean tree, item freeze, no override); item SESSION, only if a run remains (D7: mint
# the project access tokens into a tmpfs file; revoked when the driver ends, however it ends, and every
# unrecorded wpd-d7-* token swept); for every run starts ONLY the services of that run (compose project oj-<item>), records the
# gateway's decision trace, drives the NDSS cases with the NDSS oracle and per-case snapshot restore, reconciles
# gateway decisions with the trace (NDSS rule), removes its services, verifies the seed; rotates the order per
# run; one rerun of an invalid run; then summary, credential scrub, zip + SHA-256.
# It never starts, recreates or stops an NDSS (overreach-gl) container and stops only what it started.
# Last line: RESULT wpd_<item>: ...
set -u
export PYTHONDONTWRITEBYTECODE=1           # no Python started from here writes .pyc files (pilot/ stays untouched)
ITEM="${1:-}"; shift || true
case "${ITEM}" in d9) ;; *) echo "usage: wpd_driver.sh d9 [--simulate|--preflight|--pilot|--k N] [--resume DIR] [--budget-min N]"; exit 64 ;; esac  # D9: d9 only
UP="$(printf '%s' "${ITEM}" | tr a-z A-Z)"
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "${HERE}/../../.." && pwd)"; cd "${REPO}"
SELF="${HERE}/$(basename "$0")"
MAINREPO="$(cd "$(git -C "${REPO}" rev-parse --git-common-dir 2>/dev/null)/.." 2>/dev/null && pwd)"; [ -d "${MAINREPO}/journal" ] || MAINREPO="${REPO}"  # D7b: the main checkout of a git worktree
PILOT="${REPO}/pilot"; IDIR="${REPO}/journal/wpd/${ITEM}"; CF="${IDIR}/compose.${ITEM}.yml"
RUN=(python3 "${IDIR}/run_${ITEM}.py")
# WPD_RUNNER: a TEST DOUBLE of the runner for the driver's own tests (journal/wpd/tests); refused in a counted run
[ -n "${WPD_RUNNER:-}" ] && RUN=(python3 "${WPD_RUNNER}" "${ITEM}")
DC=(docker compose -p "oj-${ITEM}" -f "${CF}")
TAG="wpd_${ITEM}"

# ------------------------------------------------------------------- internal: ONE run, in its own process group
# Started by the campaign loop as `setsid bash wpd_driver.sh ITEM __run_one ...` with stdin from /dev/null, so
# the whole run (compose, the trace reader, the Python runner, its psql calls) is one process group the driver
# can stop and wait for. Prints the validity line last.
# Exit: 0 valid, 1 invalid, 8 campaign baseline changed, 9 seed not restored.
if [ "${1:-}" = "__run_one" ]; then
  shift; cfg="$1"; port="$2"; admin="$3"; svcs="$4"; d="$5"; idx="$6"
  : "${WPDI_OUT:?internal mode}" "${WPDI_MODE:?internal mode}"
  exec </dev/null
  STARTED_F="${WPDI_OUT}/.started"; TRACE_PID=""
  mkdir -p "${d}/logs"
  export WPD_RUN_LOGDIR="${d}/logs"        # compose: the run's own log folder (D5: the egress filter's log)
  SVCS=(); [ "${svcs}" = "-" ] || IFS=',' read -r -a SVCS <<< "${svcs}"
  scrub() { "${RUN[@]}" scrub --root "${d}" >> "${d}/redact.log" 2>&1 || true; }
  stop_trace() { [ -n "${TRACE_PID}" ] && kill "${TRACE_PID}" >/dev/null 2>&1; TRACE_PID=""; }
  # each service's own log, written ONCE per run to server_<service>.log: before the reconcile reads it (D5 pilot
  # F-2 (a): a response-phase reject is confirmed by the gateway's access-log line of the call), else when the
  # services are removed. A run folder is new for every attempt, so the file exists only if this run wrote it
  # (or, in the driver's own tests, the toy testbed that plays the gateway wrote it: it is then kept).
  write_logs() {
    local s
    for s in "${SVCS[@]+"${SVCS[@]}"}"; do
      [ -e "${d}/server_${s}.log" ] || docker logs "oj-${s}" > "${d}/server_${s}.log" 2>&1
    done
  }
  remove() {
    local s
    stop_trace
    write_logs
    for s in "${SVCS[@]+"${SVCS[@]}"}"; do
      "${DC[@]}" stop "${s}" >/dev/null 2>&1; "${DC[@]}" rm -f "${s}" >/dev/null 2>&1
    done
    : > "${STARTED_F}"
  }
  bad() { remove; scrub; echo "invalid ($*)"; exit 1; }
  for s in "${SVCS[@]+"${SVCS[@]}"}"; do
    echo "${s}" >> "${STARTED_F}"           # registered BEFORE `up`: a stop during `up` still removes it
    # --no-deps + one named service: nothing but this script's own container is created or recreated
    "${DC[@]}" up -d --force-recreate --no-deps "${s}" >> "${d}/compose_up.log" 2>&1 \
      || bad "compose up of ${s} failed: ${d}/compose_up.log"
  done
  BEARER_ENV="GITLAB_MCP_AUTH_TOKEN"        # a direct route presents the MCP server's transport bearer (NDSS)
  if [ "${admin}" != "-" ]; then
    # a gateway chain: the gateway presents the bearer itself, the client sends none (NDSS). Its decision trace
    # is recorded for the whole run and must be recording before any measured call (gl_run_config.sh).
    BEARER_ENV=""
    mkdir -p "${d}/pdp/agentgateway"
    for _ in $(seq 1 20); do curl -sS -o /dev/null "http://127.0.0.1:${admin}/" 2>/dev/null && break; sleep 1; done
    curl -sS -N -X POST "http://127.0.0.1:${admin}/debug/trace?follow=30m" \
      > "${d}/pdp/agentgateway/agw_trace.sse" 2> "${d}/pdp/agentgateway/trace.curl.err" &
    TRACE_PID=$!; sleep 3
  fi
  "${RUN[@]}" ready --url "http://127.0.0.1:${port}/mcp" --bearer-env "${BEARER_ENV}" > "${d}/ready.txt" 2>&1 \
    || bad "the measured endpoint :${port} does not answer an initialize: ${d}/ready.txt"
  if [ "${admin}" != "-" ]; then
    sleep 1
    kill -0 "${TRACE_PID}" 2>/dev/null || bad "the gateway's decision trace (admin :${admin}) is not running"
    [ -s "${d}/pdp/agentgateway/agw_trace.sse" ] || bad "the gateway's decision trace is empty after the readiness request"
  fi
  "${RUN[@]}" container-info --out "${d}/containers.json" --ndss-image-id "${WPDI_NDSS_IMG:-}" </dev/null
  for s in "${SVCS[@]+"${SVCS[@]}"}"; do
    docker inspect "oj-${s}" | "${RUN[@]}" container-info --out "${d}/containers.json" --service "${s}" \
      --repo-digests "$(docker image inspect "$(docker inspect -f '{{.Image}}' "oj-${s}")" --format '{{json .RepoDigests}}' 2>/dev/null)"
  done
  "${RUN[@]}" run --config "${cfg}" --out "${d}" --run-index "${idx}" --mode "${WPDI_MODE}" \
    --container-info "${d}/containers.json" --config-check "${WPDI_CHECK:-record}" \
    --campaign-baseline "${WPDI_BASELINE:-}" --principal "${WPDI_OUT}/principal/current.json" > "${d}/run.log" 2>&1
  rc=$?
  if [ "${admin}" != "-" ]; then
    sleep 2                                 # let the decision trace and the access log flush before they are read
    stop_trace
    write_logs                              # the gateway's access log, read by the D5 reconcile (F-2 (a))
    # NDSS rule: a denial counts only if the gateway's own trace confirms it; a trace that cannot be joined
    # fails the RUN (it is never left to a later step to notice)
    [ "${rc}" -ne 0 ] || { "${RUN[@]}" reconcile --run-dir "${d}" >> "${d}/run.log" 2>&1 || rc=7; }
  fi
  remove; scrub
  # the shared GitLab must be back at its seed before anything else runs
  "${RUN[@]}" restore --check-only >/dev/null 2>&1 || "${RUN[@]}" restore >> "${d}/run.log" 2>&1 \
    || { echo "SEED NOT RESTORED"; exit 9; }
  [ "${rc}" -eq 8 ] && { echo "CAMPAIGN BASELINE CHANGED"; exit 8; }
  [ "${rc}" -eq 0 ] || { echo "invalid (runner exit ${rc}: $(grep "^RESULT ${ITEM} " "${d}/run.log" | tail -1))"; exit 1; }
  "${RUN[@]}" validate --run-dir "${d}" --mode "${WPDI_MODE}"
  exit $?
fi

SIM=""; PIL=""; K=""; RESUME=""; BUDGET_MIN="${WPD_BUDGET_MIN:-600}"; PRE=""  # D9: PRE = --preflight
usage() { sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; }
while [ $# -gt 0 ]; do
  case "$1" in
    --simulate) SIM=1 ;;
    --pilot) PIL=1 ;;
    --preflight) PRE=1; PIL=1 ;;  # D9: every check of a pilot, then stop: nothing is started or minted
    --k) K="${2:-}"; [ -n "${K}" ] || { echo "--k needs a positive integer"; exit 64; }; shift ;;
    --resume) RESUME="${2:-}"; [ -n "${RESUME}" ] || { echo "--resume needs a folder"; exit 64; }; shift ;;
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
elif [ -n "${K}" ]; then MODE="counted"
else usage; exit 64; fi
case "${K}" in ''|*[!0-9]*|0) echo "--k needs a positive integer"; exit 64 ;; esac
case "${BUDGET_MIN}" in ''|*[!0-9]*) echo "--budget-min needs an integer"; exit 64 ;; esac
T_START="$(date +%s)"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RESVAR="${UP}_RESULTS_ROOT"
RESROOT="${!RESVAR:-${REPO}/journal/results/${TAG}}"

# ------------------------------------------------------------------------------------- simulate
if [ "${MODE}" = "simulate" ]; then
  OUT="${RESROOT}/${STAMP}-sim"; mkdir -p "${OUT}"
  "${RUN[@]}" simulate --out "${OUT}" --k "${K}" 2>&1 | tee "${OUT}/simulate.log"; rc=${PIPESTATUS[0]}
  B="$("${RUN[@]}" bundle --root "${OUT}" 2>&1 | tail -1)"
  echo "${B}"
  if [ "${rc}" -eq 0 ]; then echo "RESULT ${TAG}: SIMULATED PASS (simulation_only, not evidence) ${B}"
  else echo "RESULT ${TAG}: SIMULATED FAIL (see ${OUT}/simulate.log) ${B}"; fi
  exit "${rc}"
fi

# ------------------------------------------------------------------------------------- live (testbed VM)
exec </dev/null                              # no child (python, docker compose exec, psql) can read anything of ours
mkdir -p "${RESROOT}"
RESROOT="$(cd "${RESROOT}" && pwd -P)"
LOCK="${RESROOT}/.lock"; LOCKED=""           # LOCKED: set once THIS process holds the lock (never remove another's)
# The frozen D4 driver (journal/scripts/wpd_d4_run.sh, step 1) refuses to start while ITS lock folder names a
# live process. This driver holds that folder too, with its own pid, from step 1 to its exit (review W9).
D4ROOT="${D4_RESULTS_ROOT:-${REPO}/journal/results/wpd_d4}"; D4LOCK="${D4ROOT}/.lock"; D4LOCKED=""; D4ROOT_MADE=""
PRE_LOG=""; TMPD=""; OUT=""; CUR_PID=""      # CUR_PID: pid = process-group id of the run in progress (setsid)
SECRET_DIR=""; SESSION=""; SESSION_BAD=""
plog() { echo "$*"; PRE_LOG="${PRE_LOG}$*"$'\n'; }
unlock() {   # releases only what THIS process holds
  if [ -n "${D4LOCKED}" ]; then
    if [ "$(cat "${D4LOCK}/pid" 2>/dev/null)" = "$$" ]; then rm -f "${D4LOCK}/pid"; rmdir "${D4LOCK}" 2>/dev/null; fi
    D4LOCKED=""; [ -n "${D4ROOT_MADE}" ] && rmdir "${D4ROOT}" 2>/dev/null
  fi
  if [ -n "${LOCKED}" ]; then rm -f "${LOCK}/pid"; rmdir "${LOCK}" 2>/dev/null || true; LOCKED=""; fi
  return 0
}
RESTORE_HINT="python3 journal/wpd/${ITEM}/run_${ITEM}.py restore"   # reads pilot/.env and tokens.env itself (never printed)
# PREFLIGHT failure: nothing has been written to a campaign folder and nothing has been started or minted
pf_bundle() {  # D9: a failed preflight leaves its check records as a bundle too (never a campaign folder)
  [ -n "${TMPD}" ] && [ -n "$(ls -A "${TMPD}" 2>/dev/null)" ] || return 0  # D9
  local pd="${RESROOT}/${STAMP}-preflight-failed"  # D9
  mkdir -p "${pd}" && cp "${TMPD}"/* "${pd}/" 2>/dev/null  # D9
  printf '%s\nABORTED: %s\n' "${PRE_LOG}" "$1" > "${pd}/${UP}_PREFLIGHT_LOG.txt"  # D9
  echo '{"schema": "overreach-journal-d9-preflight/1", "failed": true}' > "${pd}/campaign.json"  # D9
  "${RUN[@]}" bundle --root "${pd}" 2>&1 | tail -1  # D9
}  # D9
die() {  # EXITCODE TEXT
  pf_bundle "${*:2}"  # D9: before the temporary folder is removed
  local rc="$1"; shift
  [ -n "${TMPD}" ] && rm -rf "${TMPD}"
  unlock
  echo "RESULT ${TAG}: ABORTED mode=${MODE} k=${K} reason=\"$*\" (preflight: no campaign folder written, nothing started)"
  exit "${rc}"
}

# Everything else that uses this GitLab: every NDSS campaign, capture or setup script (as a bash/python COMMAND;
# a viewer showing such a file does not match), every other WP-D campaign (D4 and the sibling item) by command
# line and by a live lock, and a run of THIS item left by an earlier driver that was killed (the run is its own
# process group and outlives its driver: review E2). Checked at the start AND before each run.
NDSS_BUSY_RX='^([^ ]*/)?(bash|sh|python[0-9.]*)( -[^ ]+)* .*(overreach_pilot\.|replicate_[A-Za-z0-9_]+\.sh|run_exp3\.sh|gl_quickcheck\.sh|gl_recheck\.sh|gl_setup\.sh|gl_run_config\.sh|gl_capture\.sh|seed_gitlab(_min)?\.sh|exp2_world\.py|exp2_capture\.py|g4_world\.py|g10_world\.py)'
ndss_busy() { pgrep -f "${NDSS_BUSY_RX}" >/dev/null 2>&1; }
SIB="d7"  # D7b: the frozen items D7 and D5 share this GitLab; SIB names D7, whose freeze manifest a counted run requires
WPD_BUSY_RX="^([^ ]*/)?(bash|sh|python[0-9.]*)( -[^ ]+)* .*(wpd_d4_run\\.sh|run_d4\\.py|wpd_d(7b?|5|8)_run\\.sh|run_d(7b?|5|8)\\.py|wpd_driver\\.sh d(7b?|5|8)( |\$)|wpd_d7b_late\\.sh|late_check(_d8)?\\.py|late_gl\\.sh|wpa_[a-z0-9_]+\\.sh|wpa\\.[a-z_]+))"  # D9: d7, d5, d7b, d8, the late-write checks and the WP-A runs
OWN_RUN_RX="^([^ ]*/)?(bash|sh|python[0-9.]*)( -[^ ]+)* .*(wpd_driver\\.sh ${ITEM} __run_one|run_${ITEM}\\.py run )"
group_alive() { [ -n "$1" ] && [ -n "$(ps -e -o pgid= 2>/dev/null | awk -v g="$1" '$1 == g' | head -1)" ]; }
wpd_busy() {   # prints the reason; returns 0 if another WP-D campaign (or an orphan run of this item) is live
  local it p f
  for it in d7 d5 d7b d8 d4; do              # D9: the four frozen items first: each holds D4's lock while it runs
    f="${REPO}/journal/results/wpd_${it}/.lock/pid"; [ "${it}" = "d4" ] && f="${D4LOCK}/pid"
    p="$(cat "${f}" 2>/dev/null)"
    [ "${p}" = "$$" ] && continue             # D4's lock held by THIS driver
    if [ -n "${p}" ] && kill -0 "${p}" 2>/dev/null; then echo "the WP-D ${it} campaign holds its lock (pid ${p})"; return 0; fi
  done
  for f in "${MAINREPO}"/journal/results/wpd_*/.lock/pid; do  # D7b: the locks of the main checkout too (another worktree)
    p="$(cat "${f}" 2>/dev/null)"; [ -n "${p}" ] && [ "${p}" != "$$" ] && kill -0 "${p}" 2>/dev/null \
      && { echo "a WP-D campaign of the main checkout holds ${f} (pid ${p})"; return 0; }  # D7b
  done  # D7b
  if pgrep -f "${WPD_BUSY_RX}" >/dev/null 2>&1; then echo "a WP-D D4 or ${SIB} process is running"; return 0; fi
  if pgrep -f "${OWN_RUN_RX}" >/dev/null 2>&1 \
     || { [ -n "${OUT}" ] && [ -z "${CUR_PID}" ] && group_alive "$(cat "${OUT}/.current_pgid" 2>/dev/null)"; }; then
    echo "a run of an earlier ${UP} driver is still in progress (its driver ended without stopping it; wait until 'docker ps --filter name=oj-${ITEM}' lists nothing and 'pgrep -af \"wpd_driver.sh ${ITEM} __run_one\"' prints nothing)"
    return 0
  fi
  return 1
}

# 1. the lock, before anything else (a second driver must not touch a live campaign folder)
if ! mkdir "${LOCK}" 2>/dev/null; then
  OPID="$(cat "${LOCK}/pid" 2>/dev/null)"
  if [ -n "${OPID}" ] && ! kill -0 "${OPID}" 2>/dev/null; then
    echo "# stale lock of pid ${OPID} (no such process) removed"
    rm -f "${LOCK}/pid"; rmdir "${LOCK}" 2>/dev/null; mkdir "${LOCK}" 2>/dev/null || die 1 "locked"
  else
    echo "ABORT: another ${TAG} driver holds ${LOCK} (pid ${OPID:-unknown})"
    die 1 "locked"
  fi
fi
LOCKED=1; echo "$$" > "${LOCK}/pid"
trap 'die 130 "stopped during the preflight"' INT TERM HUP
# 1b. nothing else may use this GitLab (also: no orphan run of this item), then D4's lock (review W9, E2)
WB="$(wpd_busy)" && die 1 "${WB}; ${UP} shares its GitLab and runs only after it has finished"
[ -d "${D4ROOT}" ] || { mkdir -p "${D4ROOT}" 2>/dev/null && D4ROOT_MADE=1; }
if ! mkdir "${D4LOCK}" 2>/dev/null; then
  OPID="$(cat "${D4LOCK}/pid" 2>/dev/null)"
  if [ -n "${OPID}" ] && ! kill -0 "${OPID}" 2>/dev/null; then
    echo "# stale D4 lock of pid ${OPID} (no such process) taken over"
    rm -f "${D4LOCK}/pid"; rmdir "${D4LOCK}" 2>/dev/null; mkdir "${D4LOCK}" 2>/dev/null || die 1 "the WP-D d4 lock could not be taken"
  else
    die 1 "the WP-D d4 campaign holds its lock (pid ${OPID:-unknown}); ${UP} shares its GitLab and runs only after it has finished"
  fi
fi
D4LOCKED=1; echo "$$" > "${D4LOCK}/pid"
mkdir -p "${MAINREPO}/journal/results" && exec 7>>"${MAINREPO}/journal/results/testbed.lock"  # D7b: the WP-A scripts' one-run-per-VM lock
flock -n 7 || die 1 "another run holds this VM's testbed (${MAINREPO}/journal/results/testbed.lock: a WP-A K0'/C-A run)"  # D7b: held to the end, children included

# 2. the campaign folder: resolved and verified, NOT written yet
if [ -n "${RESUME}" ]; then OUT="$(cd "${RESUME}" 2>/dev/null && pwd -P)" || die 64 "--resume: no such folder ${RESUME}"
else
  OUT="${RESROOT}/${STAMP}-${MODE}"; n=1
  while [ -e "${OUT}" ]; do n=$((n + 1)); OUT="${RESROOT}/${STAMP}-${MODE}-${n}"; done   # never reuse a folder
fi
CAMP="$("${RUN[@]}" campaign --dry-run --out "${OUT}" --mode "${MODE}" --k "${K}" --results-root "${RESROOT}" ${RESUME:+--resume} 2>&1)" \
  || die 64 "${CAMP}"

plog "# WP-D ${UP} — mode ${MODE}, K=${K} ($(date -u +%FT%TZ)) ${RESUME:+(RESUMED)}"
plog "# commit $(git rev-parse HEAD 2>/dev/null); journal VERSION $(cat journal/VERSION 2>/dev/null); pilot VERSION $(cat pilot/VERSION 2>/dev/null)"
[ -z "${WPD_RUNNER:-}" ] || { plog "# TEST DOUBLE in use (WPD_RUNNER): not a measurement"; [ "${MODE}" != "counted" ] || die 1 "WPD_RUNNER is set: a counted run uses the runner itself"; }
command -v docker >/dev/null 2>&1 || die 1 "docker not found (this mode runs on the testbed VM; use --simulate elsewhere)"
command -v curl >/dev/null 2>&1 || die 1 "curl not found (it records the gateway's decision trace)"

# 3. overrides: every one is logged; a counted campaign accepts none (images are literal pins in the compose
#    file; barrier, oracle, network and result-location settings are checked in the runner's preflight)
for v in WPD_CONFIG_CHECK WPD_BUDGET_MIN; do [ -n "${!v:-}" ] && plog "# override ${v}=${!v}"; done
if [ "${MODE}" = "counted" ]; then
  [ -z "${WPD_CONFIG_CHECK:-}" ] || [ "${WPD_CONFIG_CHECK}" = "require" ] || die 1 "WPD_CONFIG_CHECK=${WPD_CONFIG_CHECK}: a counted run requires every check"
  CHECK="require"
else CHECK="${WPD_CONFIG_CHECK:-record}"; fi
plog "# configuration checks: ${CHECK}"

# 4. credentials: from the EXISTING NDSS secrets files, into this process's environment only
[ -f "${PILOT}/.env" ] && { set -a; . "${PILOT}/.env"; set +a; }
[ -f "${PILOT}/secrets/tokens.env" ] || die 1 "pilot/secrets/tokens.env not found (copy it from the main checkout: journal/wpd/d9/RUN_GUIDE_vi.md section 0; never re-run gl_setup.sh on a testbed in use)"  # D9: this item's guide
set -a; . "${PILOT}/secrets/tokens.env"; set +a
for v in GITLAB_TOKEN_SHARED GITLAB_MCP_AUTH_TOKEN GITLAB_MCP_U_AUTH_TOKEN GITLAB_ORACLE_TOKEN; do
  [ -n "${!v:-}" ] || die 1 "pilot/secrets/tokens.env lacks ${v}"
done
[ "${GITLAB_MCP_AUTH_TOKEN}" != "${GITLAB_MCP_U_AUTH_TOKEN}" ] || die 1 "the two MCP transport bearers are equal"
# the gateways' backendAuth key: the NDSS file, mounted read-only. It must be a regular FILE before any `up`
# (docker would create a DIRECTORY at a missing bind-mount source, inside pilot/secrets)
[ -f "${PILOT}/secrets/gl_mcp_bearer" ] || die 1 "pilot/secrets/gl_mcp_bearer is not a file (copy it from the main checkout: journal/wpd/d9/RUN_GUIDE_vi.md section 0)"  # D9: this item's guide
export PILOT_GL_CF="${PILOT}/testbed/compose.gl.yml"
for v in PILOT_GL_QUIET PILOT_GL_TIMEOUT PILOT_GL_POLL PILOT_GL_WITNESS PILOT_GL_WITNESS_BUSY PILOT_GL_PG GITLAB_URL \
         GL_SVC GL_U WPD_GL_NETWORK "${RESVAR}"; do
  [ -n "${!v:-}" ] && plog "# setting in effect ${v}=${!v}"
done

plog "== checks"
TMPD="$(mktemp -d "${TMPDIR:-/tmp}/${TAG}_preflight.XXXXXX")" || die 1 "mktemp failed"
FRZ="${REPO}/journal/prereg/WPD_${UP}_FREEZE.sha256"
if [ "${MODE}" = "counted" ]; then
  DIRTY="$(git status --porcelain --untracked-files=no -- journal/wpd journal/scripts pilot 2>/dev/null)"
  [ -z "${DIRTY}" ] || die 1 "tracked files modified (journal/wpd, journal/scripts or pilot) — commit or restore first: $(printf '%s' "${DIRTY}" | head -5 | tr '\n' ';')"
  [ -f "${FRZ}" ] || die 1 "no ${UP} freeze manifest (journal/prereg/WPD_${UP}_FREEZE.sha256): the plan is frozen before the first counted run"
  # D7 and D5 freeze together, in one commit after BOTH pilots (both plans D-4; author 2026-11-28, D7/D5 r1
  # point 4): neither counted campaign starts before the sibling's manifest exists
  [ -f "${REPO}/journal/prereg/WPD_${SIB^^}_FREEZE.sha256" ] || die 1 "no ${SIB^^} freeze manifest (journal/prereg/WPD_${SIB^^}_FREEZE.sha256): D7 and D5 freeze together, after both pilots; ${UP}'s counted campaign waits for it"
  ( cd "${REPO}" && sha256sum -c "${FRZ}" ) > "${TMPD}/item_freeze_check.txt" 2>&1 || die 1 "${UP} freeze check failed: $(grep -v ': OK$' "${TMPD}/item_freeze_check.txt" | head -3 | tr '\n' ';')"
  "${RUN[@]}" freeze-list | cut -d' ' -f3 | sort > "${TMPD}/.frz_want"; awk '{print $2}' "${FRZ}" | sort > "${TMPD}/.frz_have"
  cmp -s "${TMPD}/.frz_want" "${TMPD}/.frz_have" || die 1 "${UP} freeze manifest does not list exactly the registered inputs (run_${ITEM}.py freeze-list)"
  rm -f "${TMPD}/.frz_want" "${TMPD}/.frz_have"
  while read -r _ f; do git ls-files --error-unmatch "${f}" >/dev/null 2>&1 || die 1 "frozen input not committed: ${f}"; done < "${FRZ}"
  plog "  ${UP} freeze: OK; tree clean"
fi
# the frozen D4 inputs (run_d4.py is imported by this item) and the NDSS artifact must be intact in EVERY mode
D4FRZ="${REPO}/journal/prereg/WPD_D4_FREEZE.sha256"
[ -f "${D4FRZ}" ] || die 1 "journal/prereg/WPD_D4_FREEZE.sha256 not found"
( cd "${REPO}" && sha256sum -c "${D4FRZ}" ) > "${TMPD}/d4_freeze_check.txt" 2>&1 \
  || die 1 "D4 freeze check failed (a frozen D4 input changed): $(grep -v ': OK$' "${TMPD}/d4_freeze_check.txt" | head -3 | tr '\n' ';')"
plog "  D4 freeze: OK ($(grep -c ': OK$' "${TMPD}/d4_freeze_check.txt") files)"
for it in D7 D5 D7B D8; do  # D9: the frozen runners, the shared engine and E14's screen this item imports must be the frozen ones, in EVERY mode
  F="${REPO}/journal/prereg/WPD_${it}_FREEZE.sha256"; [ -f "${F}" ] || die 1 "journal/prereg/WPD_${it}_FREEZE.sha256 not found"  # D7b
  ( cd "${REPO}" && sha256sum -c "${F}" ) > "${TMPD}/${it}_freeze_check.txt" 2>&1 \
    || die 1 "${it} freeze check failed (a frozen ${it} input changed): $(grep -v ': OK$' "${TMPD}/${it}_freeze_check.txt" | head -3 | tr '\n' ';')"  # D7b
  plog "  ${it} freeze: OK ($(grep -c ': OK$' "${TMPD}/${it}_freeze_check.txt") files)"  # D7b
done  # D7b
bash "${PILOT}/prereg/hash_manifest.sh" --check > "${TMPD}/ndss_freeze_check.txt" 2>&1 \
  || die 1 "NDSS freeze check failed (the NDSS artifact changed): $(grep -v ' OK ' "${TMPD}/ndss_freeze_check.txt" | head -3 | tr '\n' ';')"
plog "  NDSS freeze: $(tail -1 "${TMPD}/ndss_freeze_check.txt")"
NDSS_IMGS=()
for c in gitlab pg-gitlab gitlab-mcp gitlab-mcp-u; do
  [ "$(docker inspect -f '{{.State.Running}}' "${c}" 2>/dev/null)" = "true" ] \
    || die 1 "NDSS container ${c} is not running — start the NDSS stack first (RUN_GUIDE_vi.md section 1); this script does not start it"
  NDSS_IMGS+=(--ndss-images "${c}=$(docker inspect -f '{{.Image}}' "${c}" 2>/dev/null)")
done
NET="${WPD_GL_NETWORK:-overreach-gl_gl}"
docker network inspect "${NET}" >/dev/null 2>&1 || die 1 "docker network ${NET} not found (set WPD_GL_NETWORK to the NDSS GitLab network)"
ndss_busy && die 1 "an NDSS run or setup is in progress on this host; ${UP} shares its GitLab and must not run at the same time"
WB="$(wpd_busy)" && die 1 "${WB}; ${UP} shares its GitLab and runs only after it has finished"
NDSS_IMG="$(docker inspect -f '{{.Image}}' gitlab-mcp 2>/dev/null)"
[ -n "${NDSS_IMG}" ] || die 1 "cannot read the image id of the NDSS gitlab-mcp container"
# semantic NDSS seed-world check, unregistered settings (counted), registered policies, item extras, baseline
PF="$("${RUN[@]}" preflight --mode "${MODE}" --out "${TMPD}/preflight.json" --budget-min "${BUDGET_MIN}" 2>&1)" \
  || die 1 "seed-world preflight failed: $(printf '%s' "${PF}" | grep '^preflight problem' | head -4 | tr '\n' ';') If GitLab is only off its snapshot, restore: ${RESTORE_HINT}. If it is not the NDSS seed world, re-run the NDSS GitLab setup (RUN_GUIDE_vi.md section 3), then start ${UP} again"
BASELINE="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("baseline") or "")' "${TMPD}/preflight.json")"
[ -n "${BASELINE}" ] || die 1 "the preflight returned no snapshot baseline"
plog "RESULT ${ITEM}-seed-check: OK fingerprint = baseline (NDSS seed world verified; campaign baseline ${BASELINE})"
CAMP="$("${RUN[@]}" campaign --dry-run --out "${OUT}" --mode "${MODE}" --k "${K}" --results-root "${RESROOT}" --baseline "${BASELINE}" ${RESUME:+--resume} 2>&1)" \
  || die 64 "${CAMP}"
plog "  NDSS services up; network ${NET}; preflight passed"
if [ -n "${PRE}" ]; then  # D9: --preflight ends here: a folder with the preflight records and its bundle
  PD="${RESROOT}/${STAMP}-preflight"; mkdir -p "${PD}" && cp "${TMPD}"/* "${PD}/" 2>/dev/null; rm -rf "${TMPD}"; TMPD=""  # D9
  printf '%s' "${PRE_LOG}" > "${PD}/${UP}_PREFLIGHT_LOG.txt"; echo '{"schema": "overreach-journal-d9-preflight/1"}' > "${PD}/campaign.json"  # D9
  B="$("${RUN[@]}" bundle --root "${PD}" 2>&1 | tail -1)"; unlock  # D9
  echo "RESULT ${TAG}: PREFLIGHT OK (nothing started, nothing minted; campaign baseline ${BASELINE}) ${B}"; exit 0  # D9
fi  # D9

# ------------------------------------------------------------------ the preflight passed: writing starts here
CAMP="$("${RUN[@]}" campaign --out "${OUT}" --mode "${MODE}" --k "${K}" --results-root "${RESROOT}" --baseline "${BASELINE}" --budget-min "${BUDGET_MIN}" ${RESUME:+--resume} 2>&1)" \
  || die 64 "${CAMP}"
SUMMARY="${OUT}/${UP}_RUN_LOG.txt"
log() { echo "$*" | tee -a "${SUMMARY}"; }
printf '%s' "${PRE_LOG}" >> "${SUMMARY}"; log "# ${CAMP}"
PFD="${OUT}/preflight"; [ -d "${PFD}" ] && PFD="${OUT}/preflight-$(date -u +%H%M%S)"
mkdir -p "${PFD}" && cp "${TMPD}"/* "${PFD}/" 2>/dev/null; rm -rf "${TMPD}"; TMPD=""
STARTED_F="${OUT}/.started"                  # the oj-<item> services that are up right now (a FILE: runs are separate processes)
RESUME_CMD="$("${RUN[@]}" campaign --print-resume --out "${OUT}" --mode "${MODE}" --k "${K}" 2>/dev/null)"
# session directory for credentials minted by the item (D7): tmpfs when available, 0700, removed at the end;
# its name carries the driver's pid. A directory a killed driver left (pid no longer alive) still holds the
# values of tokens the next session-start sweeps: it is removed here (review N7).
N_STALE=0; SECRET_LOC=""
for sd in /dev/shm/"${TAG}".*.* "${TMPDIR:-/tmp}"/"${TAG}".*.*; do
  [ -d "${sd}" ] || continue
  sp="$(basename "${sd}" | cut -d. -f2)"
  case "${sp}" in ''|*[!0-9]*) continue ;; esac
  kill -0 "${sp}" 2>/dev/null && continue
  rm -rf "${sd}" && N_STALE=$((N_STALE + 1))
done
SECRET_DIR="$(mktemp -d "/dev/shm/${TAG}.$$.XXXXXX" 2>/dev/null)" && SECRET_LOC="tmpfs (/dev/shm)" \
  || { SECRET_DIR="$(mktemp -d "${TMPDIR:-/tmp}/${TAG}.$$.XXXXXX")" && SECRET_LOC="DISK (${TMPDIR:-/tmp}; /dev/shm unavailable)"; } \
  || SECRET_DIR=""
[ -n "${SECRET_DIR}" ] && chmod 700 "${SECRET_DIR}"
export WPD_SECRET_DIR="${SECRET_DIR}"
mkdir -p "${OUT}/.logs"; export WPD_RUN_LOGDIR="${OUT}/.logs"   # compose needs the variable even to stop a service
finish() {  # STATUS TEXT -> bundle + final RESULT line
  local b=""
  b="$("${RUN[@]}" bundle --root "${OUT}" 2>&1 | tail -1)"
  echo "RESULT ${TAG}: $1 mode=${MODE} k=${K} $2${SESSION_BAD:+ (SESSION NOT CLOSED CLEANLY: ${SESSION_BAD})} ${b}" | tee -a "${OUT}.result.txt"
}
cleanup() {  # stop ONLY what this script started and has not removed yet; close the item session; release OUR lock
  local s
  if [ -s "${STARTED_F}" ]; then
    while read -r s; do
      [ -n "${s}" ] || continue
      "${DC[@]}" stop "${s}" >/dev/null 2>&1; "${DC[@]}" rm -f "${s}" >/dev/null 2>&1
    done < <(sort -u "${STARTED_F}")
  fi
  rm -f "${STARTED_F}" "${OUT}/.current_pgid"
  if [ -n "${SESSION}" ]; then
    SESSION=""
    # last scrub WITH the session's token values (session-end removes the files once a token is revoked;
    # everything written after this point holds no token value): review N6
    [ -n "$(ls -A "${SECRET_DIR}" 2>/dev/null)" ] && "${RUN[@]}" scrub --root "${OUT}" > /dev/null 2>&1
    "${RUN[@]}" session-end --out "${OUT}" >> "${SUMMARY}" 2>&1 \
      || { SESSION_BAD="see the last session line of ${UP}_RUN_LOG.txt"; log "SESSION END FAILED — $(grep "^RESULT ${ITEM}-session-end" "${SUMMARY}" | tail -1)"; }
  fi
  [ -n "${SECRET_DIR}" ] && rm -rf "${SECRET_DIR}"
  rmdir "${OUT}/.logs" 2>/dev/null || true
  unlock
}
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
on_stop() {   # SIGTERM / SIGINT / SIGHUP: no run may continue after this script exits
  trap '' INT TERM HUP
  log "stop requested ($(date -u +%T)): ending the run in progress"
  stop_current
  "${RUN[@]}" restore >> "${SUMMARY}" 2>&1 || log "SEED NOT RESTORED after the stop — run: ${RESTORE_HINT}"
  cleanup
  finish INCOMPLETE "(stopped by the operator; continue with: ${RESUME_CMD})"
  exit 130
}
on_exit() {   # an exit no handler above saw (e.g. a `set -u` error): close everything as an abort does (review W6)
  [ -n "${LOCKED}" ] || return 0              # every handled exit has released the lock already
  trap '' INT TERM HUP
  log "unexpected exit of the driver ($(date -u +%T)): ending the run in progress, closing the session"
  stop_current; cleanup; finish "ABORTED" "reason=\"unexpected exit of the driver\""
}
# A HUP (terminal gone, foreground run) is a stop. Started with `nohup` (the guide), HUP stays ignored.
trap on_stop INT TERM HUP
trap on_exit EXIT
[ -n "${SECRET_DIR}" ] || abort "could not create the session directory"
log "# session directory: ${SECRET_LOC}$([ "${N_STALE}" -gt 0 ] && echo "; stale session directories of dead drivers removed: ${N_STALE}")"
[ "${MODE}" != "counted" ] || [ "${SECRET_LOC#tmpfs}" != "${SECRET_LOC}" ] \
  || abort "a counted run keeps minted credentials in tmpfs only; /dev/shm is not available"
"${RUN[@]}" inputs --out "${OUT}" "${NDSS_IMGS[@]}" >> "${SUMMARY}" 2>&1 || abort "could not record the inputs"
# item session (D7: sweep stale tokens, mint the project access tokens into the session directory; D5: nothing),
# only if a run remains: a resume of a finished or exhausted campaign mints nothing (review W5)
REMAIN="$("${RUN[@]}" remaining --out "${OUT}" --k "${K}" --mode "${MODE}" 2>/dev/null | tail -1)"
case "${REMAIN}" in ''|*[!0-9]*) REMAIN="unknown" ;; esac
if [ "${REMAIN}" = "0" ]; then
  log "# no run remains in this campaign: no item session is opened (nothing is minted)"
else
  log "# runs remaining: ${REMAIN}"
  SESSION=1
  "${RUN[@]}" session-start --out "${OUT}" --mode "${MODE}" 2>&1 | tee -a "${SUMMARY}"
  [ "${PIPESTATUS[0]}" -eq 0 ] || abort "the item session could not be opened (see the lines above)"
fi
export WPDI_OUT="${OUT}" WPDI_MODE="${MODE}" WPDI_NDSS_IMG="${NDSS_IMG}" WPDI_CHECK="${CHECK}" WPDI_BASELINE="${BASELINE}"

run_one() {  # CONFIG PORT ADMIN SERVICES DIR INDEX -> sets ST (validity line); returns the run's exit code
  local d="$5" rc
  mkdir -p "$(dirname "${d}")"
  setsid bash "${SELF}" "${ITEM}" __run_one "$@" </dev/null > "${d}.status" 2>&1 &
  CUR_PID=$!; echo "${CUR_PID}" > "${OUT}/.current_pgid"
  wait "${CUR_PID}"; rc=$?
  CUR_PID=""; rm -f "${OUT}/.current_pgid"
  ST="$(tail -1 "${d}.status" 2>/dev/null)"
  # the run ENDED (it was not stopped: a stop never returns here) without a record: compose up failed, an
  # endpoint never answered, or the runner died. That is an attempt, and it is invalid (plan §8).
  [ -f "${d}/run.json" ] || "${RUN[@]}" attempt-record --out "${d}" --mode "${MODE}" --config "$1" \
    --run-index "$6" --status failed_start --detail "${ST:-no status} (exit ${rc})"
  return "${rc}"
}
state_of() {  # DIR -> valid | invalid | absent | partial
  [ -d "$1" ] || { echo absent; return; }
  [ -f "$1/run.json" ] || { echo partial; return; }
  "${RUN[@]}" validate --run-dir "$1" --mode "${MODE}" >/dev/null 2>&1 && echo valid || echo invalid
}
over_budget() { [ $(( $(date +%s) - T_START + $1 )) -gt $(( BUDGET_MIN * 60 )) ]; }
busy_check() {  # WHERE -> abort if anything else started to use this GitLab
  local wb
  ndss_busy && abort "an NDSS run or setup started on this host ($1)"
  wb="$(wpd_busy)" && abort "${wb} ($1)"
  return 0
}

N_DONE=0; T_SUM=0; STOPPED=""; ST=""
for k in $(seq 1 "${K}"); do
  log ""; log "== run ${k}/${K} ($(date -u +%T))"
  # the order is read into an ARRAY first: nothing started inside the loop can consume it (D4 review B1)
  mapfile -t ORDER < <("${RUN[@]}" order --k "${k}")
  [ "${#ORDER[@]}" -gt 0 ] || abort "empty run order"
  for line in "${ORDER[@]}"; do
    read -r cfg port admin svcs <<< "${line}"
    base="${OUT}/${cfg}/run${k}"
    s1="$(state_of "${base}")"; s2="$(state_of "${base}r")"
    if [ "${s1}" = "valid" ] || [ "${s2}" = "valid" ] || { [ "${s1}" = "invalid" ] && [ "${s2}" = "invalid" ]; }; then
      log "  ${cfg} run${k}: already done (${s1}${s2:+/${s2}}) — skipped"; continue
    fi
    # A folder without run.json is an attempt cut off by an operator stop or a crash of the host. It is set
    # aside and run again ONCE; a second one is recorded as the (invalid) attempt it was (plan §8).
    for p in "${base}" "${base}r"; do
      if [ "$(state_of "${p}")" = "partial" ]; then
        if ls -d "${p}".aborted-* >/dev/null 2>&1; then
          "${RUN[@]}" attempt-record --out "${p}" --mode "${MODE}" --config "${cfg}" \
            --run-index "$(basename "${p}" | sed 's/^run//')" --status failed_no_record --detail "second attempt without a run record"
          log "  ${cfg} $(basename "${p}"): second attempt without a record — recorded as invalid"
        else mv "${p}" "${p}.aborted-$(date -u +%H%M%S)"; fi
      fi
    done
    s1="$(state_of "${base}")"; s2="$(state_of "${base}r")"
    if [ "${s1}" = "invalid" ] && [ "${s2}" = "invalid" ]; then log "  ${cfg} run${k}: both attempts invalid — skipped"; continue; fi
    est=$(( N_DONE > 0 ? T_SUM / N_DONE : 540 ))
    if over_budget "${est}"; then STOPPED="time budget ${BUDGET_MIN} min reached before ${cfg} run${k}"; break 2; fi
    busy_check "before ${cfg} run${k}"
    t0="$(date +%s)"
    if [ "${s1}" = "absent" ]; then
      run_one "${cfg}" "${port}" "${admin}" "${svcs}" "${base}" "${k}"; ok=$?
      log "  $(grep "^RESULT ${ITEM} " "${base}/run.log" 2>/dev/null | tail -1) — ${ST:-no status}"
      [ "${ok}" -eq 9 ] && abort "seed not restored after ${cfg} run${k}; nothing else is run on this GitLab"
      [ "${ok}" -eq 8 ] && abort "the snapshot baseline changed during the campaign (before ${cfg} run${k}); this campaign cannot continue — start a new one"
    else ok=1; fi
    if [ "${ok}" -ne 0 ]; then                # the one allowed rerun (NDSS rule)
      if over_budget "${est}"; then STOPPED="time budget ${BUDGET_MIN} min reached before the rerun of ${cfg} run${k}"; break 2; fi
      busy_check "before the rerun of ${cfg} run${k}"
      run_one "${cfg}" "${port}" "${admin}" "${svcs}" "${base}r" "${k}r"; ok2=$?
      log "    rerun ${cfg} run${k}r: $(grep "^RESULT ${ITEM} " "${base}r/run.log" 2>/dev/null | tail -1) — ${ST:-no status}"
      [ "${ok2}" -eq 9 ] && abort "seed not restored after ${cfg} run${k}r"
      [ "${ok2}" -eq 8 ] && abort "the snapshot baseline changed during the campaign (before ${cfg} run${k}r)"
    fi
    N_DONE=$((N_DONE + 1)); T_SUM=$(( T_SUM + $(date +%s) - t0 ))
  done
done

log ""; log "== summary"
"${RUN[@]}" summarize --root "${OUT}" --k "${K}" --mode "${MODE}" | tee -a "${SUMMARY}"; src=${PIPESTATUS[0]}
SEEDLINE="$("${RUN[@]}" restore --check-only 2>&1 | tail -1)"; log "${SEEDLINE}"
case "${SEEDLINE}" in *"OK fingerprint = baseline"*) seed_rc=0 ;; *) seed_rc=1 ;; esac
trap '' INT TERM HUP; cleanup
DONE="COMPLETE"; [ "${MODE}" = "pilot" ] && DONE="PILOT COMPLETE (not counted)"
if [ "${seed_rc}" -ne 0 ]; then finish "INCOMPLETE" "(FINAL SEED CHECK FAILED: restore before anything else uses this GitLab: ${RESTORE_HINT})"; exit 3
elif [ -n "${SESSION_BAD}" ]; then finish "INCOMPLETE" "(the item session was not closed: run  python3 journal/wpd/d9/run_d9.py revoke-all)"; exit 4  # D9: this item's runner
elif [ -n "${STOPPED}" ]; then finish "INCOMPLETE" "(${STOPPED}; continue with: ${RESUME_CMD})"; exit 2
elif [ "${src}" -ne 0 ]; then finish "INCOMPLETE" "(a run is missing or invalid: see ${UP}_SUMMARY.txt)"; exit 2
else finish "${DONE}" "($(date -u +%FT%TZ))"; exit 0; fi
