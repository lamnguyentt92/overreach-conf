#!/usr/bin/env bash
# gitea_driver.sh — WP-D D8 (paper E14), Gitea half: campaign driver on vm-c, on the E2a stack (compose project
# overreach-e2a, Gitea 28.4.0). Plan: journal/wpd/d8/D8_PLAN.md. Guide: journal/wpd/d8/RUN_GUIDE_vi.md. Started through
#
#   bash journal/scripts/wpd_d8_run.sh vm-c --simulate          # no Docker: toy testbed, pipeline check only
#   bash journal/scripts/wpd_d8_run.sh vm-c --pilot             # K=1 of both configurations, NOT counted
#   bash journal/scripts/wpd_d8_run.sh vm-c --k 10              # counted campaign; K must be the registered K
#   bash journal/scripts/wpd_d8_run.sh vm-c --late              # the late-write window of R-areq-cur (after --k 10)
# Options: --resume DIR (continue an interrupted campaign of the same mode and K).
# Stop a running campaign (one command):  kill -TERM "$(cat journal/results/wpd_d8_gitea/.lock/pid)"
#
# What it does. PREFLIGHT, writing nothing to a campaign folder: lock; nothing else uses this Gitea (other campaign
# scripts of vm-c, a run of this driver left by a killed one, the WP-A testbed flock); the NDSS freeze (pilot/) in every
# mode and, counted and late, a clean tree and the D8 freeze manifest; ~/e2a.env selects the registered Gitea image; the
# GitLab stack of vm-c is STOPPED (never removed; as E3/G7 do, for memory) and the E2a services gitea, gitea-mcp and
# agentgateway are started from the MAIN checkout without recreating anything that runs; the E2a network has its host
# route; the world, the version and the snapshot fingerprint are the registered ones (run_d8_gitea.py preflight).
# Then, per run, in a rotated order, in its own process group: the screen container d8-rw-gt (R-areq-cur only, compose
# project oj-d8gt), the gateway's decision trace (admin :15000), the frozen E2a runner through the configuration's URL
# with the D8 text extractor beside it, the frozen reconcile, the D8 analysis, a credential scrub, the seed check; one
# rerun of an invalid run. Then the summary, the final seed check and a zip + SHA-256. It never starts, recreates or
# stops anything of overreach-e2a beyond `up -d --no-recreate` of the three services, and stops only what it started.
# Last line: RESULT wpd_d8_gitea: ...
set -u
export PYTHONDONTWRITEBYTECODE=1
HERE="$(cd "$(dirname "$0")" && pwd)"; REPO="$(cd "${HERE}/../../.." && pwd)"; cd "${REPO}"
SELF="${HERE}/$(basename "$0")"
MAINREPO="$(cd "$(git -C "${REPO}" rev-parse --git-common-dir 2>/dev/null)/.." 2>/dev/null && pwd)"; [ -d "${MAINREPO}/pilot" ] || MAINREPO="${REPO}"
MAINP="${MAINREPO}/pilot"          # the E2a stack is driven from the main checkout's pilot/ (as E3 and G7 do)
RUN=(python3 "${HERE}/run_d8_gitea.py")
# WPD_GT_RUNNER: a TEST DOUBLE of the runner for the driver's own tests; refused in a counted run
[ -n "${WPD_GT_RUNNER:-}" ] && RUN=(python3 "${WPD_GT_RUNNER}")
DCE=(docker compose -f "${MAINP}/testbed/docker-compose.yml" -f "${MAINP}/testbed/capture/compose.pdp-trace.yml"
     -f "${MAINP}/testbed/compose.v3.yml")
DCG=(docker compose -f "${MAINP}/testbed/compose.gl.yml" -f "${MAINP}/testbed/compose.exp2.yml" --profile gl --profile glv4
     --profile exp2off)
DCS=(docker compose -p oj-d8gt -f "${HERE}/compose.d8.gitea.yml")
TAG="wpd_d8_gitea"
ADMIN=15000
export D8_UID="${D8_UID:-$(id -u)}" D8_GID="${D8_GID:-$(id -g)}"   # the screen writes its log as this user (R1-14)

# ------------------------------------------------------------------- internal: ONE run, in its own process group
# Exit: 0 valid, 1 invalid, 9 seed not restored.
if [ "${1:-}" = "__run_one" ]; then
  shift; cfg="$1"; url="$2"; screen="$3"; d="$4"; idx="$5"
  : "${WPDI_MODE:?internal mode}"
  exec </dev/null
  TRACE_PID=""; SCREEN_UP=""
  mkdir -p "${d}/logs" "${d}/pdp/agentgateway"
  export D8_RUN_LOGDIR="${d}/logs"
  stop_trace() { [ -n "${TRACE_PID}" ] && kill "${TRACE_PID}" >/dev/null 2>&1; TRACE_PID=""; }
  remove() {
    stop_trace
    if [ -n "${SCREEN_UP}" ]; then
      docker logs oj-d8-rw-gt > "${d}/server_d8-rw-gt.log" 2>&1
      "${DCS[@]}" stop d8-rw-gt >/dev/null 2>&1; "${DCS[@]}" rm -f d8-rw-gt >/dev/null 2>&1; SCREEN_UP=""
    fi
  }
  scrub() {
    # value-based redaction with the main checkout's secrets (secret_scan.py reads <its pilot>/secrets/tokens.env)
    ( cd "${REPO}/pilot" && PYTHONPATH="${REPO}/pilot/harness" python3 -m overreach_pilot.capture.redact "${d}" \
        && cd "${MAINP}" && python3 scripts/secret_scan.py redact "${d}" && python3 scripts/secret_scan.py scan "${d}" ) >> "${d}/redact.log" 2>&1 \
      || { echo "REDACTION FAILED for ${d} - this folder must not be bundled" > "${d}/REDACTION_FAILED"; }
  }
  bad() { remove; scrub; echo "invalid ($*)"; exit 1; }
  if [ "${screen}" = "rewrite" ]; then
    SCREEN_UP=1                                  # registered BEFORE `up`: a stop during `up` still removes it
    "${DCS[@]}" up -d --force-recreate --no-deps d8-rw-gt >> "${d}/compose_up.log" 2>&1 || bad "compose up of d8-rw-gt failed"
  fi
  for _ in $(seq 1 20); do curl -sS -o /dev/null "http://127.0.0.1:${ADMIN}/" 2>/dev/null && break; sleep 1; done
  curl -sS -N -X POST "http://127.0.0.1:${ADMIN}/debug/trace?follow=30m" \
    > "${d}/pdp/agentgateway/agw_trace.sse" 2> "${d}/pdp/agentgateway/trace.curl.err" &
  TRACE_PID=$!; sleep 3
  "${RUN[@]}" ready --url "${url}" > "${d}/ready.txt" 2>&1 || bad "the measured endpoint ${url} does not answer an initialize"
  sleep 1
  kill -0 "${TRACE_PID}" 2>/dev/null || bad "the gateway's decision trace (admin :${ADMIN}) is not running"
  [ -s "${d}/pdp/agentgateway/agw_trace.sse" ] || bad "the gateway's decision trace is empty after the readiness request"
  ids="$(docker ps -q --filter label=com.docker.compose.project=overreach-e2a) $(docker ps -q --filter name=oj-d8-rw-gt)"
  # r2 (review R1-08): with each image's RepoDigests and, read on the host, the sha256 of the policy file the running
  # gateway mounts; run_d8_gitea.py analyze checks the record against the registration (containers_check)
  # shellcheck disable=SC2086
  docker inspect ${ids} 2>/dev/null | "${RUN[@]}" containers --out "${d}/containers.json" --image-digests <(
    docker image inspect --format '{{.Id}} {{json .RepoDigests}}' $(docker inspect -f '{{.Image}}' ${ids} 2>/dev/null | sort -u) 2>/dev/null)
  ( cd "${REPO}/pilot" && "${RUN[@]}" run --config "${cfg}" --out "${d}" --run-index "${idx}" --mode "${WPDI_MODE}" ) \
    > "${d}/run.log" 2>&1
  rc=$?
  sleep 2; stop_trace
  [ "${rc}" -eq 0 ] && { "${RUN[@]}" reconcile --run-dir "${d}" >> "${d}/run.log" 2>&1 || rc=7; }
  remove
  "${RUN[@]}" analyze --run-dir "${d}" --config "${cfg}" >> "${d}/run.log" 2>&1
  scrub
  "${RUN[@]}" restore --check-only >/dev/null 2>&1 || "${RUN[@]}" restore >> "${d}/run.log" 2>&1 || { echo "SEED NOT RESTORED"; exit 9; }
  [ -e "${d}/REDACTION_FAILED" ] && { echo "invalid (redaction failed)"; exit 1; }
  [ "${rc}" -eq 0 ] || { echo "invalid (runner exit ${rc}: $(grep '^RESULT' "${d}/run.log" | tail -1))"; exit 1; }
  "${RUN[@]}" validate --run-dir "${d}" --mode "${WPDI_MODE}"
  exit $?
fi

SIM=""; PIL=""; K=""; RESUME=""; LATE=""
usage() { sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; }
while [ $# -gt 0 ]; do
  case "$1" in
    --simulate) SIM=1 ;;
    --pilot) PIL=1 ;;
    --late) LATE=1 ;;
    --k) K="${2:-}"; [ -n "${K}" ] || { echo "--k needs a positive integer"; exit 64; }; shift ;;
    --resume) RESUME="${2:-}"; [ -n "${RESUME}" ] || { echo "--resume needs a folder"; exit 64; }; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown argument: $1"; usage; exit 64 ;;
  esac
  shift
done
n=0; for x in "${SIM}" "${PIL}" "${LATE}"; do [ -n "${x}" ] && n=$((n + 1)); done
[ "${n}" -le 1 ] || { echo "--simulate, --pilot and --late exclude each other"; exit 64; }
if [ -n "${SIM}" ]; then MODE="simulate"; K="${K:-2}"
elif [ -n "${PIL}" ]; then [ -z "${K}" ] || { echo "--pilot is K=1"; exit 64; }; MODE="pilot"; K=1
elif [ -n "${LATE}" ]; then MODE="late"; K=1
elif [ -n "${K}" ]; then MODE="counted"
else usage; exit 64; fi
case "${K}" in ''|*[!0-9]*|0) echo "--k needs a positive integer"; exit 64 ;; esac
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
RESROOT="${D8GT_RESULTS_ROOT:-${REPO}/journal/results/${TAG}}"

# ------------------------------------------------------------------------------------- simulate
if [ "${MODE}" = "simulate" ]; then
  OUT="${RESROOT}/${STAMP}-sim"; mkdir -p "${OUT}"
  "${RUN[@]}" simulate --out "${OUT}" --k "${K}" 2>&1 | tee "${OUT}/simulate.log"; rc=${PIPESTATUS[0]}
  B="$("${RUN[@]}" bundle --root "${OUT}" 2>&1 | tail -1)"
  if [ "${rc}" -eq 0 ]; then echo "RESULT ${TAG}: SIMULATED PASS (simulation_only, not evidence) ${B}"
  else echo "RESULT ${TAG}: SIMULATED FAIL (see ${OUT}/simulate.log) ${B}"; fi
  exit "${rc}"
fi

# ------------------------------------------------------------------------------------- live (vm-c)
exec </dev/null
mkdir -p "${RESROOT}"; RESROOT="$(cd "${RESROOT}" && pwd -P)"
LOCK="${RESROOT}/.lock"; LOCKED=""; TMPD=""; OUT=""; CUR_PID=""
unlock() { if [ -n "${LOCKED}" ]; then rm -f "${LOCK}/pid"; rmdir "${LOCK}" 2>/dev/null || true; LOCKED=""; fi; return 0; }
die() {  # EXITCODE TEXT — preflight failure: no campaign folder written, nothing of D8 started
  local rc="$1"; shift
  [ -n "${TMPD}" ] && rm -rf "${TMPD}"
  unlock
  echo "RESULT ${TAG}: ABORTED mode=${MODE} k=${K} reason=\"$*\" (preflight: no campaign folder written)"
  exit "${rc}"
}
if ! mkdir "${LOCK}" 2>/dev/null; then
  OPID="$(cat "${LOCK}/pid" 2>/dev/null)"
  if [ -n "${OPID}" ] && ! kill -0 "${OPID}" 2>/dev/null; then
    echo "# stale lock of pid ${OPID} (no such process) removed"; rm -f "${LOCK}/pid"; rmdir "${LOCK}" 2>/dev/null
    mkdir "${LOCK}" 2>/dev/null || die 1 "locked"
  else die 1 "another ${TAG} driver holds ${LOCK} (pid ${OPID:-unknown})"; fi
fi
LOCKED=1; echo "$$" > "${LOCK}/pid"
trap 'die 130 "stopped during the preflight"' INT TERM HUP
BUSY_RX='^([^ ]*/)?(bash|sh|python[0-9.]*)( -[^ ]+)* .*(replicate_[A-Za-z0-9_]+\.sh|run_exp3\.sh|e2a_tokens\.sh|run_pilot\.sh|overreach_pilot\.(exp2|exp3|g7|g10|g11)\.|exp2_world\.py)'
OWN_RX="^([^ ]*/)?(bash|sh|python[0-9.]*)( -[^ ]+)* .*(gitea_driver\\.sh __run_one|run_d8_gitea\\.py run |late_check_d8\\.py gitea)"
busy() {
  pgrep -f "${BUSY_RX}" >/dev/null 2>&1 && { echo "another campaign or setup script uses the E2a Gitea"; return 0; }
  if pgrep -f "${OWN_RX}" >/dev/null 2>&1; then echo "a run of an earlier ${TAG} driver is still in progress"; return 0; fi
  return 1
}
B="$(busy)" && die 1 "${B}"
mkdir -p "${MAINREPO}/journal/results" && exec 7>>"${MAINREPO}/journal/results/testbed.lock"
flock -n 7 || die 1 "another run holds this VM's testbed (${MAINREPO}/journal/results/testbed.lock)"

# campaign folder: resolved, not written yet
if [ "${MODE}" = "late" ]; then OUT="${REPO}/journal/results/wpd_d8_late/gitea_${STAMP}"
elif [ -n "${RESUME}" ]; then OUT="$(cd "${RESUME}" 2>/dev/null && pwd -P)" || die 64 "--resume: no such folder ${RESUME}"
else OUT="${RESROOT}/${STAMP}-${MODE}"; fi
PRE_LOG=""; plog() { echo "$*"; PRE_LOG="${PRE_LOG}$*"$'\n'; }
plog "# WP-D D8 (Gitea half) — mode ${MODE}, K=${K} ($(date -u +%FT%TZ)) ${RESUME:+(RESUMED)}"
plog "# commit $(git rev-parse HEAD 2>/dev/null); main checkout ${MAINREPO}"
[ -z "${WPD_GT_RUNNER:-}" ] || { plog "# TEST DOUBLE in use (WPD_GT_RUNNER): not a measurement"; [ "${MODE}" != "counted" ] || die 1 "WPD_GT_RUNNER is set: a counted run uses the runner itself"; }
for c in docker curl git zip; do command -v "${c}" >/dev/null 2>&1 || die 1 "${c} not found"; done
TMPD="$(mktemp -d "${TMPDIR:-/tmp}/${TAG}_preflight.XXXXXX")" || die 1 "mktemp failed"

# freezes (r2, review R1-09: the late-write window is registered too, so it checks the D8 freeze as a counted run does)
if [ "${MODE}" = "counted" ] || [ "${MODE}" = "late" ]; then
  DIRTY="$(git status --porcelain --untracked-files=no -- journal/wpd journal/scripts pilot 2>/dev/null)"
  [ -z "${DIRTY}" ] || die 1 "tracked files modified (journal/wpd, journal/scripts or pilot): commit or restore first"
  FRZ="${REPO}/journal/prereg/WPD_D8_FREEZE.sha256"
  [ -f "${FRZ}" ] || die 1 "no D8 freeze manifest (journal/prereg/WPD_D8_FREEZE.sha256): the plan is frozen before the first counted run or late window"
  ( cd "${REPO}" && sha256sum -c "${FRZ}" ) > "${TMPD}/d8_freeze_check.txt" 2>&1 || die 1 "D8 freeze check failed: $(grep -v ': OK$' "${TMPD}/d8_freeze_check.txt" | head -3 | tr '\n' ';')"
  python3 journal/wpd/d8/run_d8.py freeze-list | cut -d' ' -f3 | sort > "${TMPD}/.want"; awk '{print $2}' "${FRZ}" | sort > "${TMPD}/.have"
  cmp -s "${TMPD}/.want" "${TMPD}/.have" || die 1 "the D8 freeze manifest does not list exactly the registered inputs (run_d8.py freeze-list)"
  while read -r _ f; do git ls-files --error-unmatch "${f}" >/dev/null 2>&1 || die 1 "frozen input not committed: ${f}"; done < "${FRZ}"
  plog "  D8 freeze: OK; tree clean"
fi
bash pilot/prereg/hash_manifest.sh --check > "${TMPD}/ndss_freeze_check.txt" 2>&1 \
  || die 1 "NDSS freeze check failed (run from the d8 worktree, not from the main checkout): $(grep -v ' OK ' "${TMPD}/ndss_freeze_check.txt" | head -2 | tr '\n' ';')"
plog "  NDSS freeze: $(tail -1 "${TMPD}/ndss_freeze_check.txt")"

# environment: the E2a selection and the existing secrets of the main checkout, into this process only (never printed)
[ -f "${HOME}/e2a.env" ] || die 1 "~/e2a.env not found (the E2a stack selection; RUN_GUIDE_vi.md section B0)"
[ -f "${MAINP}/secrets/tokens.env" ] || die 1 "${MAINP}/secrets/tokens.env not found"
set -a; [ -f "${MAINP}/.env" ] && . "${MAINP}/.env"; . "${MAINP}/secrets/tokens.env"; set +a
# shellcheck disable=SC1091
. "${HOME}/e2a.env"
export COMPOSE_PROJECT_NAME=overreach-e2a COMPOSE_PROFILES=backends,mcp,v3 GITEA_IMAGE E2A_GITEA_VERSION
export PILOT_CF="${MAINP}/testbed/docker-compose.yml"
EXP2_INPUTS_DIGEST="$(bash pilot/prereg/hash_manifest.sh --digest)" || die 1 "measurement-input digest unavailable"
export EXP2_INPUTS_DIGEST

# the stack: vm-c's GitLab stopped (never removed), the three E2a services up without recreating anything running
( unset COMPOSE_PROJECT_NAME COMPOSE_PROFILES; "${DCG[@]}" stop ) > "${TMPD}/gitlab_stop.log" 2>&1 || true
plog "  vm-c GitLab stack: stopped (not removed; restart it with RUN_GUIDE_vi.md section B5 when D8 is done)"
"${DCE[@]}" up -d --no-recreate gitea gitea-mcp agentgateway > "${TMPD}/e2a_services.log" 2>&1 \
  || die 1 "could not start the E2a services (see the run guide, section B6): $(tail -3 "${TMPD}/e2a_services.log" | tr '\n' ';')"
ip route | grep -q '172\.20\.' || die 1 "no host route to 172.20 (E2a network): rebuild the network as RUN_GUIDE_vi.md section B6, then rerun"
OTHER="$(docker ps --filter publish=3000 --format '{{.Label "com.docker.compose.project"}}' | grep -vx 'overreach-e2a' || true)"
[ -z "${OTHER}" ] || die 1 "port 3000 is held by another stack (${OTHER})"
for i in $(seq 1 60); do curl -fsS -o /dev/null --noproxy '*' http://127.0.0.1:3000/api/v1/version 2>/dev/null && break; sleep 5; done
( cd "${REPO}/pilot" && "${RUN[@]}" preflight --mode "$([ "${MODE}" = counted ] && echo counted || echo pilot)" --out "${TMPD}/preflight.json" ) \
  > "${TMPD}/preflight.log" 2>&1 || die 1 "preflight failed: $(grep '^preflight problem' "${TMPD}/preflight.log" | head -4 | tr '\n' ';')"
BASELINE="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("baseline") or "")' "${TMPD}/preflight.json")"
plog "RESULT d8-gitea-seed-check: OK fingerprint = baseline (E2a world verified; Gitea ${E2A_GITEA_VERSION}; baseline ${BASELINE})"

# ------------------------------------------------------------------------------------- late-write window
if [ "${MODE}" = "late" ]; then
  mkdir -p "${OUT}/logs" "${OUT}/preflight"; cp "${TMPD}"/* "${OUT}/preflight/" 2>/dev/null; rm -rf "${TMPD}"; TMPD=""
  printf '%s' "${PRE_LOG}" > "${OUT}/LATE_RUN_LOG.txt"
  export D8_RUN_LOGDIR="${OUT}/logs"
  late_cleanup() {
    docker logs oj-d8-rw-gt > "${OUT}/logs/server_d8-rw-gt.log" 2>&1
    "${DCS[@]}" stop d8-rw-gt >/dev/null 2>&1; "${DCS[@]}" rm -f d8-rw-gt >/dev/null 2>&1
    ( cd "${REPO}/pilot" && "${RUN[@]}" restore ) 2>&1 | tee -a "${OUT}/LATE_RUN_LOG.txt"
    ( cd "${REPO}/pilot" && PYTHONPATH="${REPO}/pilot/harness" python3 -m overreach_pilot.capture.redact "${OUT}" \
        && cd "${MAINP}" && python3 scripts/secret_scan.py redact "${OUT}" && python3 scripts/secret_scan.py scan "${OUT}" ) >> "${OUT}/redact.log" 2>&1 \
      || echo "REDACTION FAILED - do not send this folder" | tee "${OUT}/REDACTION_FAILED"
    ( cd "$(dirname "${OUT}")" && zip -qr -X "wpd_d8_late_$(basename "${OUT}").zip" "$(basename "${OUT}")" \
        && sha256sum "wpd_d8_late_$(basename "${OUT}").zip" > "wpd_d8_late_$(basename "${OUT}").zip.sha256" \
        && echo "bundle $(pwd)/wpd_d8_late_$(basename "${OUT}").zip sha256 $(cut -d' ' -f1 "wpd_d8_late_$(basename "${OUT}").zip.sha256")" )
    unlock
  }
  trap late_cleanup EXIT
  trap 'exit 130' INT TERM HUP
  "${DCS[@]}" up -d --force-recreate --no-deps d8-rw-gt >> "${OUT}/LATE_RUN_LOG.txt" 2>&1 || exit 1
  for u in http://127.0.0.1:9100/mcp http://127.0.0.1:9161/mcp; do
    "${RUN[@]}" ready --url "${u}" >> "${OUT}/LATE_RUN_LOG.txt" 2>&1 || { echo "RESULT wpd_d8_late gitea: ABORTED ${u} is not ready"; exit 1; }
  done
  ( cd "${REPO}/pilot" && python3 "${HERE}/late_check_d8.py" gitea --out "${OUT}" --screen-log "${OUT}/logs/rewrite_screen.jsonl" ) \
    2>&1 | tee -a "${OUT}/LATE_RUN_LOG.txt"
  rc=${PIPESTATUS[0]}
  echo "RESULT wpd_d8_late gitea: $( [ ${rc} -eq 0 ] && echo COMPLETE || echo "FINISHED rc=${rc}" ) ($(date -u +%FT%TZ)); folder ${OUT}"
  exit ${rc}
fi

# ------------------------------------------------------------------------------------- campaign
if [ -n "${RESUME}" ]; then
  python3 - "${OUT}/campaign.json" "${MODE}" "${K}" "${BASELINE}" "$(sha256sum journal/wpd/d8/cases_d8_gitea.json | cut -d' ' -f1)" <<'PY' \
    || die 64 "resume refused: the campaign differs (mode, K, baseline or cases file)"
import json, sys
c = json.load(open(sys.argv[1]))
sys.exit(0 if (c.get("mode"), str(c.get("K")), c.get("baseline"), c.get("cases_file_sha256")) == tuple(sys.argv[2:6]) else 1)
PY
else
  [ ! -e "${OUT}" ] || die 64 "${OUT} exists"
  [ "${MODE}" != "counted" ] || [ "${K}" = "$(python3 -c 'import json;print(json.load(open("journal/wpd/d8/cases_d8_gitea.json"))["K"])')" ] \
    || die 64 "a counted campaign runs the registered K"
  mkdir -p "${OUT}"
  python3 - "${OUT}/campaign.json" "${MODE}" "${K}" "${BASELINE}" "$(sha256sum journal/wpd/d8/cases_d8_gitea.json | cut -d' ' -f1)" \
    "$(git rev-parse HEAD)" <<'PY'
import datetime, json, sys
out, mode, k, base, sha, commit = sys.argv[1:7]
json.dump({"schema": "overreach-journal-d8-gitea-campaign/1", "mode": mode, "K": int(k), "baseline": base,
           "cases_file_sha256": sha, "git_commit": commit,
           "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}, open(out, "w"), indent=1)
PY
fi
SUMMARY="${OUT}/D8_GITEA_RUN_LOG.txt"
log() { echo "$*" | tee -a "${SUMMARY}"; }
printf '%s' "${PRE_LOG}" >> "${SUMMARY}"
PFD="${OUT}/preflight"; [ -d "${PFD}" ] && PFD="${OUT}/preflight-$(date -u +%H%M%S)"
mkdir -p "${PFD}" && cp "${TMPD}"/* "${PFD}/" 2>/dev/null; rm -rf "${TMPD}"; TMPD=""
mkdir -p "${OUT}/inputs"
for f in journal/wpd/d8/cases_d8_gitea.json journal/wpd/d8/suite_gt_d8.json journal/wpd/d8/run_d8_gitea.py \
         journal/wpd/d8/rewrite_screen.py journal/wpd/d8/compose.d8.gitea.yml journal/wpd/d8/gitea_driver.sh \
         journal/wpd/d8/D8_PLAN.md pilot/testbed/policies/agentgateway/agentgateway.yaml; do
  [ -f "${f}" ] && cp "${f}" "${OUT}/inputs/$(echo "${f}" | tr / _)" && sha256sum "${f}" >> "${OUT}/inputs/SHA256SUMS"
done
RESUME_CMD="bash journal/scripts/wpd_d8_run.sh vm-c $([ "${MODE}" = pilot ] && echo --pilot || echo "--k ${K}") --resume ${OUT}"
export WPDI_MODE="${MODE}"
finish() {
  local b
  b="$("${RUN[@]}" bundle --root "${OUT}" 2>&1 | tail -1)"
  echo "RESULT ${TAG}: $1 mode=${MODE} k=${K} $2 ${b}" | tee -a "${OUT}.result.txt"
}
group_alive() { [ -n "$1" ] && [ -n "$(ps -e -o pgid= 2>/dev/null | awk -v g="$1" '$1 == g' | head -1)" ]; }
stop_current() {
  local g="${CUR_PID}" i
  [ -n "${g}" ] || return 0
  kill -TERM -- "-${g}" 2>/dev/null; wait "${g}" 2>/dev/null
  for i in $(seq 1 60); do group_alive "${g}" || break; sleep 0.5; done
  group_alive "${g}" && { kill -KILL -- "-${g}" 2>/dev/null; sleep 1; }
  CUR_PID=""
  "${DCS[@]}" stop d8-rw-gt >/dev/null 2>&1; "${DCS[@]}" rm -f d8-rw-gt >/dev/null 2>&1
}
on_stop() {
  trap '' INT TERM HUP
  log "stop requested ($(date -u +%T)): ending the run in progress"
  stop_current
  ( cd "${REPO}/pilot" && "${RUN[@]}" restore ) >> "${SUMMARY}" 2>&1 || log "SEED NOT RESTORED after the stop — run: (cd pilot && python3 ../journal/wpd/d8/run_d8_gitea.py restore)"
  unlock; finish INCOMPLETE "(stopped by the operator; continue with: ${RESUME_CMD})"; exit 130
}
abort() { log "ABORT: $*"; stop_current; unlock; finish ABORTED "reason=\"$*\""; exit 1; }
trap on_stop INT TERM HUP
state_of() { "${RUN[@]}" state --run-dir "$1" --mode "${MODE}" 2>/dev/null | tail -1; }
run_one() {  # CONFIG URL SCREEN DIR INDEX
  local d="$4" rc
  mkdir -p "$(dirname "${d}")"
  setsid bash "${SELF}" __run_one "$@" </dev/null > "${d}.status" 2>&1 &
  CUR_PID=$!; wait "${CUR_PID}"; rc=$?; CUR_PID=""
  ST="$(tail -1 "${d}.status" 2>/dev/null)"
  return "${rc}"
}
for k in $(seq 1 "${K}"); do
  log ""; log "== run ${k}/${K} ($(date -u +%T))"
  mapfile -t ORDER < <("${RUN[@]}" order --k "${k}")
  [ "${#ORDER[@]}" -gt 0 ] || abort "empty run order"
  for line in "${ORDER[@]}"; do
    read -r cfg url screen <<< "${line}"
    base="${OUT}/${cfg}/run${k}"
    s1="$(state_of "${base}")"; s2="$(state_of "${base}r")"
    if [ "${s1}" = "valid" ] || [ "${s2}" = "valid" ] || { [ "${s1}" = "invalid" ] && [ "${s2}" = "invalid" ]; }; then
      log "  ${cfg} run${k}: already done (${s1}/${s2}) — skipped"; continue
    fi
    for p in "${base}" "${base}r"; do [ "$(state_of "${p}")" = "partial" ] && mv "${p}" "${p}.aborted-$(date -u +%H%M%S)"; done
    B="$(busy)" && abort "${B} (before ${cfg} run${k})"
    if [ "$(state_of "${base}")" = "absent" ]; then
      run_one "${cfg}" "${url}" "${screen}" "${base}" "${k}"; ok=$?
      log "  $(grep '^RESULT d8-gitea' "${base}/run.log" 2>/dev/null | tail -1) — ${ST:-no status}"
      [ "${ok}" -eq 9 ] && abort "seed not restored after ${cfg} run${k}"
    else ok=1; fi
    if [ "${ok}" -ne 0 ]; then
      run_one "${cfg}" "${url}" "${screen}" "${base}r" "${k}r"; ok2=$?
      log "    rerun ${cfg} run${k}r: $(grep '^RESULT d8-gitea' "${base}r/run.log" 2>/dev/null | tail -1) — ${ST:-no status}"
      [ "${ok2}" -eq 9 ] && abort "seed not restored after ${cfg} run${k}r"
    fi
  done
done
log ""; log "== summary"
"${RUN[@]}" summarize --root "${OUT}" --k "${K}" --mode "${MODE}" | tee -a "${SUMMARY}"; src=${PIPESTATUS[0]}
SEEDLINE="$(cd "${REPO}/pilot" && "${RUN[@]}" restore --check-only 2>&1 | tail -1)"; log "${SEEDLINE}"
trap '' INT TERM HUP; unlock
DONE="COMPLETE"; [ "${MODE}" = "pilot" ] && DONE="PILOT COMPLETE (not counted)"
case "${SEEDLINE}" in *"OK fingerprint = baseline"*) ;; *) finish INCOMPLETE "(FINAL SEED CHECK FAILED)"; exit 3 ;; esac
if [ "${src}" -ne 0 ]; then finish INCOMPLETE "(a run is missing or invalid: see D8_GITEA_SUMMARY.txt)"; exit 2; fi
finish "${DONE}" "($(date -u +%FT%TZ))"; exit 0
