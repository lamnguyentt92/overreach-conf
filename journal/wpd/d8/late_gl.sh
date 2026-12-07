#!/usr/bin/env bash
# late_gl.sh — WP-D D8 (paper E14), GitLab half on vm-e: the late-write windows of R-shared and R-bot (D8_PLAN.md §10)
# and, in the pilot phase, the UNCOUNTED probes (D8_PLAN.md §10.3). Started from the d8 worktree through
#
#   bash journal/scripts/wpd_d8_run.sh vm-e --late     # AFTER the counted GitLab campaign; about 75 min (6 windows)
#   bash journal/scripts/wpd_d8_run.sh vm-e --probe    # in the pilot phase, after the GitLab pilot; about 18 min
#   stop:  kill -TERM "$(cat journal/results/wpd_d8_late/.lock/pid)"
#
# --late: checks every frozen manifest INCLUDING the D8 freeze and a clean tree (the window is registered evidence),
# opens one bot session with D7's own code (token wpd-d8-* in tmpfs), starts only d8-mcp-dev, d8-agw-shared, d8-agw-dev,
# d8-rw-shared and d8-rw-dev (compose project oj-d8), runs late_check_d8.py gitlab, then removes the containers,
# scrubs, revokes the token (session end), restores the seed and zips the run folder.
# --probe: no bot session (no token minted); starts only d8-agw-shared and d8-rw-shared; runs late_check_d8.py probe
# (eleven single calls, each from the restored seed; nothing counted, no claim); same cleanup. Never touches an NDSS
# container; refuses to start while a D8 campaign, another late check or probe, or a WP-A/WP-D run holds the testbed.
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1
REPO="$(cd "$(dirname "$0")/../../.." && pwd)"; cd "${REPO}"
MAINREPO="$(cd "$(git rev-parse --git-common-dir 2>/dev/null)/.." 2>/dev/null && pwd)"; [ -d "${MAINREPO}/journal" ] || MAINREPO="${REPO}"
MODE="late"
case "${1:-}" in
  "") ;;
  --probe) MODE="probe" ;;
  *) echo "usage: late_gl.sh [--probe]"; exit 64 ;;
esac
RUN=(python3 journal/wpd/d8/run_d8.py)
DC=(docker compose -p oj-d8 -f journal/wpd/d8/compose.d8.yml)
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
if [ "${MODE}" = "late" ]; then
  SVCS=(d8-mcp-dev d8-agw-shared d8-agw-dev d8-rw-shared d8-rw-dev); PORTS=(8611 8612 8631 8632)
  OUT="${REPO}/journal/results/wpd_d8_late/gitlab_${STAMP}"; TAG="wpd_d8_late gitlab"; ZIPP="wpd_d8_late"
else
  SVCS=(d8-agw-shared d8-rw-shared); PORTS=(8611 8631)
  OUT="${REPO}/journal/results/wpd_d8_probe/gitlab_${STAMP}"; TAG="wpd_d8_probe gitlab (UNCOUNTED)"; ZIPP="wpd_d8_probe"
fi
export D8_UID="${D8_UID:-$(id -u)}" D8_GID="${D8_GID:-$(id -g)}"   # the screen writes its log as this user (R1-14)
LOCK="${REPO}/journal/results/wpd_d8_late/.lock"; LOCKED=""; SECRET_DIR=""
unlock() { if [ -n "${LOCKED}" ]; then rm -f "${LOCK}/pid"; rmdir "${LOCK}" 2>/dev/null; LOCKED=""; fi; return 0; }
die() { [ -n "${SECRET_DIR}" ] && rm -rf "${SECRET_DIR}"; unlock; echo "RESULT ${TAG}: ABORTED $* (nothing started)"; exit 1; }
say() { echo "$*" | tee -a "${OUT}/LATE_RUN_LOG.txt"; }
# a signal from here on removes the lock (review R1-09d); the full cleanup replaces this trap once services may run
trap 'die "stopped during the preflight"' INT TERM HUP

# 1. lock (a stale one, whose pid is gone, is removed), then nothing else on this testbed
mkdir -p "${REPO}/journal/results/wpd_d8_late" "${MAINREPO}/journal/results"
if ! mkdir "${LOCK}" 2>/dev/null; then
  OPID="$(cat "${LOCK}/pid" 2>/dev/null)"
  if [ -n "${OPID}" ] && ! kill -0 "${OPID}" 2>/dev/null; then
    echo "# stale lock of pid ${OPID} (no such process) removed"; rm -f "${LOCK}/pid"; rmdir "${LOCK}" 2>/dev/null
    mkdir "${LOCK}" 2>/dev/null || die "another D8 late check or probe took ${LOCK}"
  else
    die "another D8 late check or probe holds ${LOCK} (pid ${OPID:-unknown}; if none runs: rmdir ${LOCK})"
  fi
fi
LOCKED=1; echo "$$" > "${LOCK}/pid"
p="$(cat "${REPO}/journal/results/wpd_d8/.lock/pid" 2>/dev/null)"; [ -n "${p}" ] && kill -0 "${p}" 2>/dev/null \
  && die "the D8 campaign still holds its lock (pid ${p})"
pgrep -af '^([^ ]*/)?(bash|sh|python[0-9.]*)( -[^ ]+)* .*(wpd_driver\.sh|wpd_d[0-9]b?_run\.sh|run_d[0-9]b?\.py (run|campaign)|wpd_d7b_late\.sh|late_check(_d8)?\.py|wpa_[a-z0-9_]+\.sh|wpa\.[a-z_]+)' \
  | grep -v "^$$ " >/dev/null && die "another WP-D or WP-A process is running"
[ -z "$(docker ps -q --filter name=oj-d8)" ] || die "oj-d8 containers are running"
exec 7>>"${MAINREPO}/journal/results/testbed.lock"
flock -n 7 || die "another run holds this VM's testbed (${MAINREPO}/journal/results/testbed.lock)"

# 2. freezes (the late window also the D8 freeze and a clean tree: review R1-09a), environment, seed
for it in D4 D7 D5 D7B; do
  ( sha256sum -c --quiet "journal/prereg/WPD_${it}_FREEZE.sha256" ) >/dev/null 2>&1 || die "${it} freeze check failed"
done
bash pilot/prereg/hash_manifest.sh --check >/dev/null 2>&1 || die "NDSS freeze check failed (run from the d8 worktree)"
D8FRZ="not checked (probe: uncounted)"
if [ "${MODE}" = "late" ]; then
  FRZ="journal/prereg/WPD_D8_FREEZE.sha256"
  [ -f "${FRZ}" ] || die "no D8 freeze manifest (${FRZ}): the late window runs after the counted campaign"
  ( sha256sum -c --quiet "${FRZ}" ) >/dev/null 2>&1 || die "D8 freeze check failed"
  cmp -s <("${RUN[@]}" freeze-list 2>/dev/null | cut -d' ' -f3 | sort) <(awk '{print $2}' "${FRZ}" | sort) \
    || die "the D8 freeze manifest does not list exactly the registered inputs (run_d8.py freeze-list)"
  [ -z "$(git status --porcelain --untracked-files=no -- journal/wpd journal/scripts pilot 2>/dev/null)" ] \
    || die "tracked files modified (journal/wpd, journal/scripts or pilot): commit or restore first"
  D8FRZ="OK; tree clean"
fi
[ -f pilot/secrets/tokens.env ] || die "pilot/secrets/tokens.env not found"
set -a; [ -f pilot/.env ] && . pilot/.env; . pilot/secrets/tokens.env; set +a
for c in pg-gitlab gitlab gitlab-mcp gitlab-mcp-u; do
  [ "$(docker inspect -f '{{.State.Status}}' "$c" 2>/dev/null)" = "running" ] || die "NDSS container $c is not running"
done
o="$("${RUN[@]}" restore --check-only 2>&1)"
grep -q "OK fingerprint = baseline" <<< "${o}" \
  || die "the seed is not at its baseline (run: python3 journal/wpd/d8/run_d8.py restore)"
SECRET_DIR="$(mktemp -d /dev/shm/wpd_d8_late.$$.XXXXXX)" || die "no tmpfs (/dev/shm)"
chmod 700 "${SECRET_DIR}"
mkdir -p "${OUT}/logs"
say "# WP-D D8 ${MODE} on GitLab ($(date -u +%FT%TZ)); commit $(git rev-parse HEAD); D8 freeze: ${D8FRZ}"
echo "${o}" >> "${OUT}/LATE_RUN_LOG.txt"
export WPD_SECRET_DIR="${SECRET_DIR}" WPD_RUN_LOGDIR="${OUT}/logs"

# 3. cleanup on every exit from here on
cleanup() {
  trap '' INT TERM HUP
  for s in "${SVCS[@]}"; do docker logs "oj-${s}" > "${OUT}/logs/server_${s}.log" 2>&1; done
  "${DC[@]}" rm -fs "${SVCS[@]}" >/dev/null 2>&1
  "${RUN[@]}" scrub --root "${OUT}" >> "${OUT}/LATE_RUN_LOG.txt" 2>&1 \
    || echo "SCRUB FAILED - do not send this folder" | tee "${OUT}/REDACTION_FAILED"   # while the token file still exists
  [ "${MODE}" = "late" ] && "${RUN[@]}" session-end --out "${OUT}" 2>&1 | tee -a "${OUT}/LATE_RUN_LOG.txt"
  rm -rf "${SECRET_DIR}"
  "${RUN[@]}" restore 2>&1 | tee -a "${OUT}/LATE_RUN_LOG.txt"
  ( cd "$(dirname "${OUT}")" && zip -qr -X "${ZIPP}_$(basename "${OUT}").zip" "$(basename "${OUT}")" \
      && sha256sum "${ZIPP}_$(basename "${OUT}").zip" > "${ZIPP}_$(basename "${OUT}").zip.sha256" \
      && echo "bundle $(pwd)/${ZIPP}_$(basename "${OUT}").zip sha256 $(cut -d' ' -f1 "${ZIPP}_$(basename "${OUT}").zip.sha256")" )
  unlock
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
if [ "${MODE}" = "late" ]; then
  o="$("${RUN[@]}" session-start --out "${OUT}" --mode pilot 2>&1)"; echo "${o}" >> "${OUT}/LATE_RUN_LOG.txt"; echo "${o}"
  grep -q "^RESULT d8-session: OK" <<< "${o}" || { echo "RESULT ${TAG}: ABORTED the bot session could not be opened (see ${OUT}/LATE_RUN_LOG.txt)"; exit 1; }
fi

# 4. the services, then the windows (or the probes)
"${DC[@]}" up -d --force-recreate --no-deps "${SVCS[@]}" >> "${OUT}/LATE_RUN_LOG.txt" 2>&1 \
  || { echo "RESULT ${TAG}: ABORTED the D8 services did not start"; exit 1; }
if [ "${MODE}" = "late" ]; then
  "${RUN[@]}" ready --url "http://127.0.0.1:8601/mcp" --bearer-env GITLAB_MCP_AUTH_TOKEN --tries 30 --sleep 5 \
    >> "${OUT}/LATE_RUN_LOG.txt" 2>&1 || { echo "RESULT ${TAG}: ABORTED the bot instance (8601) is not ready"; exit 1; }
fi
for port in "${PORTS[@]}"; do
  "${RUN[@]}" ready --url "http://127.0.0.1:${port}/mcp" --bearer-env "" --tries 30 --sleep 5 \
    >> "${OUT}/LATE_RUN_LOG.txt" 2>&1 || { echo "RESULT ${TAG}: ABORTED the endpoint on port ${port} is not ready"; exit 1; }
done
WHAT="gitlab"; [ "${MODE}" = "probe" ] && WHAT="probe"
python3 journal/wpd/d8/late_check_d8.py "${WHAT}" --out "${OUT}" --screen-log "${OUT}/logs/rewrite_screen.jsonl" 2>&1 \
  | tee -a "${OUT}/LATE_RUN_LOG.txt"
rc=${PIPESTATUS[0]}
echo "RESULT ${TAG}: $( [ ${rc} -eq 0 ] && echo COMPLETE || echo "FINISHED rc=${rc}" ) ($(date -u +%FT%TZ)); folder ${OUT}"
exit ${rc}
