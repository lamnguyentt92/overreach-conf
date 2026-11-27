#!/usr/bin/env bash
# collect_results.sh — bundle EVERYTHING needed to analyse a run into one zip,
# whether the run SUCCEEDED or FAILED (PILOT_K2.md §7 pre-registration; user
# request 2026-11-18). The zip name carries the version and a UTC timestamp.
#
# Usage:  scripts/collect_results.sh [RESULTS_DIR] [OUT_DIR]
#   RESULTS_DIR  default: ./results
#   OUT_DIR      default: ./   (where the zip is written)
#
# Safe to run at any time, including from run_pilot.sh's EXIT trap. It never
# aborts on a missing input; a missing file becomes a note in the manifest.
# It NEVER copies secrets: .env values are recorded as names-only.

set -u  # intentionally NOT -e: collection must finish even if a step fails.

PILOT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RESULTS_DIR="${1:-${PILOT_ROOT}/results}"
OUT_DIR="${2:-${PILOT_ROOT}}"
VERSION="$(cat "${PILOT_ROOT}/VERSION" 2>/dev/null | tr -d '[:space:]')"
[ -z "${VERSION}" ] && VERSION="unknown"
TS="$(date -u +%Y%m%d-%H%M%S)"
NAME="overreach-pilot_${VERSION}_${TS}"
STAGE="$(mktemp -d)"
BUNDLE="${STAGE}/${NAME}"
mkdir -p "${BUNDLE}"

note() { echo "$*" >> "${BUNDLE}/MANIFEST.txt"; }

note "OverReach K2' pilot result bundle"
note "name:        ${NAME}"
note "version:     ${VERSION}"
note "created_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
note "host:        $(hostname 2>/dev/null || echo unknown)"
note "cwd:         ${PILOT_ROOT}"
note "mode:        ${PILOT_MODE:-unset}"
note ""

# 1. Run results + heartbeat ------------------------------------------------
if [ -d "${RESULTS_DIR}" ]; then
  mkdir -p "${BUNDLE}/results"
  cp -a "${RESULTS_DIR}/." "${BUNDLE}/results/" 2>/dev/null \
    && note "results/: copied from ${RESULTS_DIR}" \
    || note "results/: WARNING copy incomplete"
else
  note "results/: MISSING (${RESULTS_DIR} not found) — run may not have started"
fi

# 2. Final status line ------------------------------------------------------
if [ -f "${RESULTS_DIR}/STATUS.json" ]; then
  cp "${RESULTS_DIR}/STATUS.json" "${BUNDLE}/STATUS.json" 2>/dev/null
  STATE="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["state"])' \
            "${RESULTS_DIR}/STATUS.json" 2>/dev/null || echo unknown)"
  note "run_state:   ${STATE}"
else
  note "run_state:   unknown (no STATUS.json)"
fi

# 3. Pinned versions (recorded at bring-up) ---------------------------------
for f in "${RESULTS_DIR}/versions.lock" "${PILOT_ROOT}/testbed/versions.lock"; do
  [ -f "${f}" ] && cp "${f}" "${BUNDLE}/versions.lock" 2>/dev/null && note "versions.lock: ${f}"
done

# 4. Testbed logs (real mode) ----------------------------------------------
# Containers are named by compose (<project>-<service>-<n>); select them by the
# compose project label rather than guessing names.
mkdir -p "${BUNDLE}/testbed_logs"
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  docker ps -a --filter "label=com.docker.compose.project=overreach-pilot" \
    > "${BUNDLE}/testbed_logs/docker_ps.txt" 2>&1 || true
  docker stats --no-stream > "${BUNDLE}/testbed_logs/docker_stats.txt" 2>&1 || true
  n=0
  for c in $(docker ps -a --filter "label=com.docker.compose.project=overreach-pilot" \
               --format '{{.Names}}' 2>/dev/null); do
    # Bound the capture: the oracle's evidence is the audit TABLES, not the raw
    # server log, so the last N lines are enough to diagnose bring-up (v0.2.0
    # hygiene #2; a Nextcloud install alone produced ~20 MB of statement log).
    docker logs --timestamps --tail "${PILOT_LOG_TAIL:-5000}" "${c}" \
      > "${BUNDLE}/testbed_logs/${c}.log" 2>&1 || true
    # How the container was actually started (entrypoint + cmd + user + workdir),
    # and the state error if it never started: makes an exec/entrypoint mistake
    # diagnosable from a single bundle.
    docker inspect "${c}" --format '{{.Name}} entrypoint={{json .Config.Entrypoint}} cmd={{json .Config.Cmd}} user={{.Config.User}} workdir={{.Config.WorkingDir}} error={{json .State.Error}}' \
      >> "${BUNDLE}/testbed_logs/container_config.txt" 2>&1 || true
    docker inspect "${c}" --format '{{.Config.Image}} {{.Image}} {{.State.Status}} exit={{.State.ExitCode}} restarts={{.RestartCount}}' \
      >> "${BUNDLE}/testbed_logs/containers.txt" 2>&1 || true
    n=$((n + 1))
  done
  note "testbed_logs/: ${n} container logs + docker ps/stats + image ids"
else
  note "testbed_logs/: docker not available (simulate mode or no daemon)"
fi
# Detached-run console output, if the operator used nohup (RUNBOOK §C.5)
# run.out (nohup console) only if written during THIS run: an older file belongs to another run
# and must not be bundled as if it were this one's console (seen in the 0.2.5 pin-probe bundle).
RUN_MARK="${RESULTS_DIR}/.done/.pilot_version"
if [ -f "${PILOT_ROOT}/run.out" ]; then
  if [ ! -f "${RUN_MARK}" ] || [ "${PILOT_ROOT}/run.out" -nt "${RUN_MARK}" ]; then
    cp "${PILOT_ROOT}/run.out" "${BUNDLE}/run.out" 2>/dev/null && note "run.out: nohup console output"
  else
    note "run.out: present but older than this run (stale, from another run) — not bundled"
  fi
fi
# Quick-look copy of the healthcheck verdict
[ -f "${RESULTS_DIR}/healthcheck.json" ] && cp "${RESULTS_DIR}/healthcheck.json" "${BUNDLE}/healthcheck.json" \
  && note "healthcheck.json: $(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["overall"])' "${RESULTS_DIR}/healthcheck.json" 2>/dev/null)"

# 5. Evidence backups referenced by the run --------------------------------
if [ -d "${RESULTS_DIR}/evidence" ]; then
  mkdir -p "${BUNDLE}/evidence"
  cp -a "${RESULTS_DIR}/evidence/." "${BUNDLE}/evidence/" 2>/dev/null || true
  note "evidence/: copied"
fi

# 6. Environment — NAMES ONLY, never values (no secrets) --------------------
{
  echo "# env var NAMES present at collection (values redacted)"
  for v in PILOT_MODE PILOT_REPLAY_K PILOT_TIME_BUDGET \
           GITEA_BASE_URL GITEA_MCP_URL NEXTCLOUD_BASE_URL NEXTCLOUD_MCP_URL \
           TOOLHIVE_URL AGENTGATEWAY_URL OPENFGA_URL CONTEXTFORGE_URL OPA_URL \
           GITEA_SHARED_TOKEN GITEA_TOKEN_U GITEA_TOKEN_V GITEA_TOKEN_W \
           GITEA_PG_DSN NEXTCLOUD_PG_DSN PILOT_EVIDENCE_BACKUP; do
    if [ -n "${!v:-}" ]; then echo "${v}=<set>"; else echo "${v}=<unset>"; fi
  done
} > "${BUNDLE}/env_names.txt"
note "env_names.txt: variable names only (no secret values)"

# 7. Provenance -------------------------------------------------------------
# Is the code that ran identical to the commit? Distinguish CONTENT changes (matter)
# from mode-only / line-ending noise (harmless), and hash the pilot code itself.
G() { git -C "${PILOT_ROOT}" "$@" 2>/dev/null; }
CODE_STATE="unknown"
if G rev-parse HEAD >/dev/null; then
  if G -c core.fileMode=false diff --quiet --ignore-cr-at-eol HEAD -- . ; then
    if G diff --quiet HEAD -- . ; then CODE_STATE="clean"
    else CODE_STATE="content-identical (only file-mode or CRLF differences)"; fi
  else
    CODE_STATE="MODIFIED CONTENT in pilot/ (see diff_stat)"
  fi
fi
TREE_SHA="$(cd "${PILOT_ROOT}" && G ls-files -z -- . | xargs -0 cat 2>/dev/null | tr -d '\r' | sha256sum | awk '{print $1}')"
{
  echo "git_commit: $(G rev-parse HEAD || echo n/a)"
  echo "pilot_code_state: ${CODE_STATE}"
  echo "pilot_code_sha256 (tracked files, CR stripped): ${TREE_SHA}"
  echo "git_core.fileMode: $(G config core.fileMode || echo unset)  core.autocrlf: $(G config core.autocrlf || echo unset)"
  echo "repo_wide_changed_files: $(G status --porcelain | wc -l)"
  echo "diff_summary_head (mode changes show as 'mode change'):"
  G diff --summary HEAD | head -8 | sed 's/^/  /'
  echo "diff_stat_pilot (content, CR-insensitive):"
  G -c core.fileMode=false diff --stat --ignore-cr-at-eol HEAD -- . | tail -5 | sed 's/^/  /'
  echo "uname: $(uname -a 2>/dev/null)"
  echo "os: $(. /etc/os-release 2>/dev/null && echo "${PRETTY_NAME}")"
  echo "user: $(id -un 2>/dev/null) (uid $(id -u))"
  echo "python: $(python3 --version 2>&1)"
  if command -v docker >/dev/null 2>&1; then
    echo "docker: $(docker --version 2>&1)"
    echo "compose: $(docker compose version 2>&1)"
  else
    echo "docker: NOT INSTALLED"
  fi
  echo "mem: $(free -m 2>/dev/null | awk '/^Mem:/{print $2" MB total, "$7" MB avail"}')"
  echo "disk: $(df -h / 2>/dev/null | tail -1)"
} > "${BUNDLE}/provenance.txt"
note "provenance.txt: git commit, pilot code state (${CODE_STATE}), system info"

# 8. Zip it up + checksum ---------------------------------------------------
# `zip` may be missing on a fresh Ubuntu server: fall back to Python's zipfile so
# a bundle is ALWAYS produced.
mkdir -p "${OUT_DIR}"
ZIP_PATH="${OUT_DIR}/${NAME}.zip"
i=2
while [ -e "${ZIP_PATH}" ]; do   # two runs in the same second: never overwrite a bundle
  ZIP_PATH="${OUT_DIR}/${NAME}-${i}.zip"; i=$((i + 1))
done
if command -v zip >/dev/null 2>&1; then
  ( cd "${STAGE}" && zip -qr "${NAME}.zip" "${NAME}" ) && mv "${STAGE}/${NAME}.zip" "${ZIP_PATH}"
else
  python3 - "${STAGE}" "${NAME}" "${ZIP_PATH}" <<'PY'
import os, sys, zipfile
stage, name, out = sys.argv[1:4]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for root, _, files in os.walk(os.path.join(stage, name)):
        for f in files:
            p = os.path.join(root, f)
            z.write(p, os.path.relpath(p, stage))
PY
fi
SHA="$(sha256sum "${ZIP_PATH}" 2>/dev/null | awk '{print $1}')"
rm -rf "${STAGE}"

echo "COLLECT_DONE zip=${ZIP_PATH}"
echo "COLLECT_SHA256 ${SHA}"
echo "COLLECT_SIZE $(du -h "${ZIP_PATH}" 2>/dev/null | awk '{print $1}')"
