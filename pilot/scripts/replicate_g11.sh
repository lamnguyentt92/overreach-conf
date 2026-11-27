#!/usr/bin/env bash
# replicate_g11.sh — G11 operator script (pilot/ideation/G11_PLAN.md §4). Run on vm-c from pilot/ (the main checkout at
# the frozen commit, which already contains the authored policies), with ~/e2a.env (the E2a stack selection).
#
#   bash scripts/replicate_g11.sh check     # freeze + policy hashes + G11 tests (no Docker)
#   bash scripts/replicate_g11.sh run       # E2a stack up; qualification (frozen v3 + deny-all, not counted);
#                                           # every policy, both formats, two starts; resumes
#   bash scripts/replicate_g11.sh bundle    # zip of results/g11 + SHA256SUMS to send back
#   bash scripts/replicate_g11.sh typefix-run     # deviation 3 (ideation/G11_DEVIATION_3.md): the type-corrected
#                                                 # ToolHive configurations; same qualification; ToolHive only;
#                                                 # results/g11_typefix; resumes
#   bash scripts/replicate_g11.sh typefix-bundle  # zip of results/g11_typefix + SHA256SUMS to send back
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
cd "${ROOT}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
CMD="${1:-}"
TFX="${ROOT}/ideation/g11_results/authored_toolhive_typefix"
case "${CMD}" in
  typefix-*) OUT="${ROOT}/results/g11_typefix"; BNAME="g11_typefix_bundle" ;;
  *) OUT="${ROOT}/results/g11"; BNAME="g11_bundle" ;;
esac
mkdir -p "${OUT}"
log() { echo "$*" | tee -a "${OUT}/G11_LOG.txt"; }
die() { log "RESULT g11 ${CMD}: FAIL — $*"; exit 1; }
AUTH="${ROOT}/ideation/g11_results/authored"

need() {
  [ -f "${HOME}/e2a.env" ] || die "~/e2a.env missing (the E2a stack selection)"
  command -v thv >/dev/null || die "thv (ToolHive CLI) not on PATH"
  local d; d="$(git status --porcelain --untracked-files=no -- . 2>/dev/null)"
  [ -z "${d}" ] || { printf '%s\n' "${d}" | sed -n 1,10p | tee -a "${OUT}/G11_LOG.txt"; die "tracked files modified"; }
  (cd ideation && sha256sum -c --quiet G11_FREEZE.sha256) > "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "G11 freeze check failed"
  (cd "${AUTH}" && sha256sum -c --quiet G11_POLICIES.sha256) >> "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "authored policies differ from G11_POLICIES.sha256"
  bash prereg/hash_manifest.sh --check >> "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "pilot freeze check failed"
  if [ -d "${TFX}" ] || [ "${CMD#typefix-}" != "${CMD}" ]; then
    (cd "${TFX}" && sha256sum -c --quiet G11_TYPEFIX.sha256) >> "${OUT}/freeze_check_${TS}.txt" 2>&1 \
      || die "type-corrected configurations differ from G11_TYPEFIX.sha256"
  fi
  log "check: OK (commit $(git rev-parse --short HEAD)); thv $(thv version 2>/dev/null | sed -n 1p)"
}
e2a_env() {
  set -a; [ -f .env ] && . ./.env; . secrets/tokens.env; set +a; source "${HOME}/e2a.env"
  : "${GITEA_IMAGE:?}"; : "${E2A_GITEA_VERSION:?}"
  export COMPOSE_PROJECT_NAME=overreach-e2a COMPOSE_PROFILES=backends,mcp GITEA_IMAGE E2A_GITEA_VERSION
  export G11_ACTIVE_DIR="${OUT}/active"
}
gitea_up() {
  ( docker compose -f testbed/compose.gl.yml -f testbed/compose.exp2.yml --profile gl --profile glv4 \
      --profile exp2off stop ) > /dev/null 2>&1 || true
  ( e2a_env; mkdir -p "${G11_ACTIVE_DIR}"; docker compose -f testbed/docker-compose.yml up -d gitea gitea-mcp ) \
      > "${OUT}/e2a_services.log" 2>&1 || die "could not start Gitea and gitea-mcp (${OUT}/e2a_services.log)"
  local up=0
  for i in $(seq 1 60); do
    curl -fsS --noproxy '*' -o /dev/null -X POST http://127.0.0.1:8080/mcp -H 'content-type: application/json' \
      -H 'accept: application/json, text/event-stream' \
      --data '{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' \
      2>/dev/null && { up=1; break; }; sleep 3
  done
  [ "${up}" = 1 ] || die "gitea-mcp does not answer on 127.0.0.1:8080 after 3 min"
  { echo "# deploy $(date -u +%Y-%m-%dT%H:%M:%SZ) commit $(git rev-parse HEAD)"; thv version 2>&1 | sed -n 1,2p   # sed reads all input: head would end thv with SIGPIPE (exit 141 under pipefail)
    sha256sum "$(command -v thv)"
    docker ps --format '{{.Names}}' | sort | while read -r n; do echo "${n} $(docker inspect --format '{{.Config.Image}} {{.Image}}' "${n}")"; done
  } > "${OUT}/deploy_${TS}.txt"
}

case "${CMD}" in
check)
  need
  set +e
  PYTHONPATH=harness python3 -m pytest -q harness/tests/test_g11.py 2>&1 | tail -2 | tee -a "${OUT}/G11_LOG.txt"
  rc="${PIPESTATUS[0]}"; set -e
  [ "${rc}" = 0 ] || die "G11 tests (exit ${rc})"
  log "RESULT g11 check: PASS" ;;
run)
  need; gitea_up
  set +e
  if [ ! -f "${OUT}/qualification_ok.json" ]; then
    ( e2a_env; PYTHONPATH=harness python3 -m overreach_pilot.g11.pdp qualify --authored "${AUTH}" --out "${OUT}" ) 2>&1 \
      | tee -a "${OUT}/G11_LOG.txt"
    rc="${PIPESTATUS[0]}"
    [ "${rc}" = 0 ] || { set -e; die "PDP qualification (exit ${rc}; results/g11/qualification/)"; }
  fi
  ( e2a_env; PYTHONPATH=harness python3 -m overreach_pilot.g11.pdp run --authored "${AUTH}" --out "${OUT}" ) 2>&1 \
    | tee -a "${OUT}/G11_LOG.txt"
  rc="${PIPESTATUS[0]}"; set -e
  [ "${rc}" = 0 ] || die "PDP runs (exit ${rc})"
  log "RESULT g11 run: done (bundle next)" ;;
typefix-run)
  if pgrep -f "run_g7g10g11\.sh|replicate_g10\.sh|overreach_pilot\.g11\.pdp|overreach_pilot\.g10" >/dev/null; then
    die "the main run (G11 or G10) is still running; start typefix-run after it has finished"
  fi
  need; gitea_up
  set +e
  if [ ! -f "${OUT}/qualification_ok.json" ]; then
    ( e2a_env; PYTHONPATH=harness python3 -m overreach_pilot.g11.pdp qualify --authored "${TFX}" --out "${OUT}" ) 2>&1 \
      | tee -a "${OUT}/G11_LOG.txt"
    rc="${PIPESTATUS[0]}"
    [ "${rc}" = 0 ] || { set -e; die "PDP qualification (exit ${rc}; results/g11_typefix/qualification/)"; }
  fi
  ( e2a_env; PYTHONPATH=harness python3 -m overreach_pilot.g11.pdp run --authored "${TFX}" --hash-file G11_TYPEFIX.sha256 \
      --formats toolhive --out "${OUT}" ) 2>&1 | tee -a "${OUT}/G11_LOG.txt"
  rc="${PIPESTATUS[0]}"; set -e
  [ "${rc}" = 0 ] || die "PDP runs (exit ${rc})"
  log "RESULT g11 typefix-run: done (typefix-bundle next)" ;;
bundle|typefix-bundle)
  B="$(mktemp -d)/${BNAME}_${TS}"; mkdir -p "${B}" && cp -r "${OUT}"/. "${B}/" || die "copy failed"
  if [ -d "${B}/active" ]; then mv "${B}/active" "$(mktemp -d)/" || die "cannot set the active directory aside"; fi
  python3 scripts/secret_scan.py redact "${B}" > "${B}/redact.log" 2>&1 && python3 scripts/secret_scan.py scan "${B}" >> "${B}/redact.log" 2>&1 \
    || die "secret scan did not pass (${B}/redact.log)"
  ( cd "${B}" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS ) || die "checksums"
  ( cd "$(dirname "${B}")" && python3 -I -c "import shutil,sys; shutil.make_archive(sys.argv[1], 'zip', '.', sys.argv[2])" \
      "${HOME}/${BNAME}_${TS}" "${BNAME}_${TS}" ) || die "zip"
  log "RESULT g11 ${CMD}: ${HOME}/${BNAME}_${TS}.zip (send this file back)" ;;
*) sed -n 2,12p "$0"; exit 64 ;;
esac
