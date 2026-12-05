#!/usr/bin/env bash
# wpd_d7b_late.sh — WP-D D7b late-write check (plan: journal/wpd/d7b/LATE_CHECK_PLAN.md). Run on the testbed VM from
# the e13b checkout AFTER the D7b counted campaign has finished:
#
#   bash journal/scripts/wpd_d7b_late.sh
#
# Opens one bot session with D7's own code (tokens wpd-d7b-* in tmpfs), starts only d7b-mcp-dev and d7b-mcp-plan
# (compose project oj-d7b), runs late_check.py (about 50 min), then removes the two containers, revokes the tokens
# (session end), restores the seed and zips the run folder. Never touches an NDSS container; refuses to start while a
# D7b campaign or a WP-A run holds the testbed.
set -uo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"; cd "${REPO}"
MAINREPO="$(cd "$(git rev-parse --git-common-dir 2>/dev/null)/.." 2>/dev/null && pwd)"; [ -d "${MAINREPO}/journal" ] || MAINREPO="${REPO}"
RUN=(python3 journal/wpd/d7b/run_d7b.py)
DC=(docker compose -p oj-d7b -f journal/wpd/d7b/compose.d7b.yml)
SVCS=(d7b-mcp-dev d7b-mcp-plan)
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="${REPO}/journal/results/wpd_d7b_late/${STAMP}"
LOCK="${REPO}/journal/results/wpd_d7b_late/.lock"
say() { echo "$*" | tee -a "${OUT}/LATE_RUN_LOG.txt"; }
die() { echo "RESULT wpd_d7b_late: ABORTED $*"; exit 1; }

# 1. nothing else on this testbed
p="$(cat "${REPO}/journal/results/wpd_d7b/.lock/pid" 2>/dev/null)"; [ -n "${p}" ] && kill -0 "${p}" 2>/dev/null \
  && die "the D7b campaign still holds its lock (pid ${p})"
pgrep -af '^([^ ]*/)?(bash|sh|python[0-9.]*)( -[^ ]+)* .*(wpd_driver\.sh|wpd_d[0-9]b?_run\.sh|run_d[0-9]b?\.py (run|campaign)|wpa_[a-z0-9_]+\.sh|wpa\.[a-z_]+)' \
  | grep -v "^$$ " >/dev/null && die "another WP-D or WP-A process is running"
[ -z "$(docker ps -q --filter name=oj-d7b)" ] || die "oj-d7b containers are running"
mkdir -p "${REPO}/journal/results/wpd_d7b_late" "${MAINREPO}/journal/results"
mkdir "${LOCK}" 2>/dev/null || die "another late check holds ${LOCK}"
echo "$$" > "${LOCK}/pid"
exec 7>>"${MAINREPO}/journal/results/testbed.lock"
flock -n 7 || { rm -rf "${LOCK}"; die "another run holds this VM's testbed (${MAINREPO}/journal/results/testbed.lock)"; }
mkdir -p "${OUT}"

# 2. environment and seed
set -a; . pilot/.env; . pilot/secrets/tokens.env; set +a
say "# WP-D D7b late-write check ($(date -u +%FT%TZ)); commit $(git rev-parse HEAD)"
for c in pg-gitlab gitlab gitlab-mcp gitlab-mcp-u; do
  [ "$(docker inspect -f '{{.State.Status}}' "$c" 2>/dev/null)" = "running" ] || { rm -rf "${LOCK}"; die "NDSS container $c is not running"; }
done
o="$("${RUN[@]}" restore --check-only 2>&1)"; echo "${o}" >> "${OUT}/LATE_RUN_LOG.txt"; echo "${o}"
grep -q "OK fingerprint = baseline" <<< "${o}" \
  || { rm -rf "${LOCK}"; die "the seed is not at its baseline (run: python3 journal/wpd/d7b/run_d7b.py restore)"; }

# 3. session (tmpfs) and cleanup on every exit
SECRET_DIR="$(mktemp -d /dev/shm/wpd_d7b_late.$$.XXXXXX)" || { rm -rf "${LOCK}"; die "no tmpfs (/dev/shm)"; }
chmod 700 "${SECRET_DIR}"; export WPD_SECRET_DIR="${SECRET_DIR}"
cleanup() {
  "${DC[@]}" rm -fs "${SVCS[@]}" >/dev/null 2>&1
  "${RUN[@]}" session-end --out "${OUT}" 2>&1 | tee -a "${OUT}/LATE_RUN_LOG.txt"
  rm -rf "${SECRET_DIR}"
  "${RUN[@]}" restore 2>&1 | tee -a "${OUT}/LATE_RUN_LOG.txt"
  ( cd "$(dirname "${OUT}")" && zip -qr -X "wpd_d7b_late_${STAMP}.zip" "${STAMP}" \
      && sha256sum "wpd_d7b_late_${STAMP}.zip" > "wpd_d7b_late_${STAMP}.zip.sha256" \
      && echo "bundle $(pwd)/wpd_d7b_late_${STAMP}.zip sha256 $(cut -d' ' -f1 "wpd_d7b_late_${STAMP}.zip.sha256")" )
  rm -rf "${LOCK}"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
o="$("${RUN[@]}" session-start --out "${OUT}" --mode pilot 2>&1)"; echo "${o}" >> "${OUT}/LATE_RUN_LOG.txt"; echo "${o}"
grep -q "^RESULT d7b-session: OK" <<< "${o}" || die "the bot session could not be opened (see ${OUT}/LATE_RUN_LOG.txt)"

# 4. the two instances, then the check
"${DC[@]}" up -d --force-recreate --no-deps "${SVCS[@]}" >> "${OUT}/LATE_RUN_LOG.txt" 2>&1 || die "the D7b instances did not start"
for port in 8501 8502; do
  "${RUN[@]}" ready --url "http://127.0.0.1:${port}/mcp" --bearer-env GITLAB_MCP_AUTH_TOKEN --tries 30 --sleep 5 \
    >> "${OUT}/LATE_RUN_LOG.txt" 2>&1 || die "the instance on port ${port} is not ready"
done
python3 journal/wpd/d7b/late_check.py run --out "${OUT}" 2>&1 | tee -a "${OUT}/LATE_RUN_LOG.txt"
rc=${PIPESTATUS[0]}
echo "RESULT wpd_d7b_late: $( [ ${rc} -eq 0 ] && echo COMPLETE || echo "FINISHED rc=${rc}" ) ($(date -u +%FT%TZ)); folder ${OUT}"
exit ${rc}
