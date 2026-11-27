#!/usr/bin/env bash
# replicate_g7.sh — G7-A operator script (pilot/ideation/G7_PLAN.md §2). Run on vm-c from pilot/ (the main checkout,
# at the frozen commit), with ~/e2a.env (the E2a stack selection) and the LLM keys in ~/.secrets.
#
#   bash scripts/replicate_g7.sh check      # keys, freeze, G7 tests (no Docker)
#   bash scripts/replicate_g7.sh qualify    # E2a stack + the placeholder filter up; scripted benign agent, three arms,
#                                           # then one get_blocked_by through the placeholder arm (not counted)
#   bash scripts/replicate_g7.sh run        # qualification (re-checked) + the 180 counted runs; resumes
#   bash scripts/replicate_g7.sh status     # progress
#   bash scripts/replicate_g7.sh bundle     # redacted zip of results/g7 + SHA256SUMS to send back
# Exit 6 = a model provider refused for billing, quota or authentication: fix the account, run the same command again.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
cd "${ROOT}"
OUT="${ROOT}/results/g7"; mkdir -p "${OUT}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
CMD="${1:-}"
log() { echo "$*" | tee -a "${OUT}/G7_LOG.txt"; }
die() { log "RESULT g7 ${CMD}: FAIL — $*"; exit 1; }
export EXP2_STOP_LATCH="${ROOT}/results/exp2/STOP.latch"

need() {
  [ -f "${HOME}/.secrets/anthropic_key" ] && [ -f "${HOME}/.secrets/gemini_key" ] || die "LLM keys missing in ~/.secrets"
  [ -f "${HOME}/e2a.env" ] || die "~/e2a.env missing (the E2a stack selection)"
  local d; d="$(git status --porcelain --untracked-files=no -- . 2>/dev/null)"
  [ -z "${d}" ] || { printf '%s\n' "${d}" | head | tee -a "${OUT}/G7_LOG.txt"; die "tracked files modified"; }
  (cd ideation && sha256sum -c --quiet G7_FREEZE.sha256) > "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "G7 freeze check failed"
  bash prereg/hash_manifest.sh --check >> "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "pilot freeze check failed"
  G7_INPUTS_DIGEST="$(PYTHONPATH=harness python3 -m overreach_pilot.g7.run digest)" || die "G7 input digest unavailable"
  # the frozen E3 runner records E3_INPUTS_DIGEST in every record: under G7 it carries the G7 input digest (review F7-5)
  export G7_INPUTS_DIGEST E3_INPUTS_DIGEST="${G7_INPUTS_DIGEST}"
  log "check: OK (commit $(git rev-parse --short HEAD), G7 digest ${G7_INPUTS_DIGEST:0:16})"
}

e2a_env() {  # the E2a selection as run_exp3.sh sets it (inside a subshell)
  set -a; [ -f .env ] && . ./.env; . secrets/tokens.env; set +a; source "${HOME}/e2a.env"
  : "${GITEA_IMAGE:?}"; : "${E2A_GITEA_VERSION:?}"
  export COMPOSE_PROJECT_NAME=overreach-e2a COMPOSE_PROFILES=backends,mcp,v3 GITEA_IMAGE E2A_GITEA_VERSION
}
DC=(docker compose -f testbed/docker-compose.yml -f testbed/capture/compose.pdp-trace.yml -f testbed/compose.v3.yml
    -f testbed/compose.g7.yml)

gitea_up() {
  ( docker compose -f testbed/compose.gl.yml -f testbed/compose.exp2.yml --profile gl --profile glv4 \
      --profile exp2off stop ) > /dev/null 2>&1 || true
  ( e2a_env; "${DC[@]}" up -d gitea gitea-mcp agentgateway sanitizer-egress sanitizer-placeholder ) \
      > "${OUT}/e2a_services.log" 2>&1 || die "could not start the E2a service set (${OUT}/e2a_services.log)"
  ip route | grep -q '172\.20\.' || die "no host route to 172.20 (E2a network): see the run guide, then rerun"
  EGRESS_LOG="$(docker inspect overreach-e2a-sanitizer-egress-1 \
      --format '{{range .Mounts}}{{if eq .Destination "/out"}}{{.Source}}{{end}}{{end}}')/sanitizer_egress.jsonl" \
      || die "sanitizer-egress is not running"
  PH_LOG="$(docker inspect overreach-e2a-sanitizer-placeholder-1 \
      --format '{{range .Mounts}}{{if eq .Destination "/out"}}{{.Source}}{{end}}{{end}}')/sanitizer_placeholder.jsonl" \
      || die "sanitizer-placeholder is not running"
  [ "$(dirname "${EGRESS_LOG}")" = "$(dirname "${PH_LOG}")" ] || die "the two filters do not share one log directory"
  log "filter logs: ${EGRESS_LOG} and $(basename "${PH_LOG}")"
  { echo "# deploy $(date -u +%Y-%m-%dT%H:%M:%SZ) commit $(git rev-parse HEAD)"
    docker ps --format '{{.Names}}' | sort | while read -r n; do
      echo "${n} $(docker inspect --format '{{.Config.Image}} {{.Image}}' "${n}")"; done
  } > "${OUT}/deploy_${TS}.txt"
}

g7py() {  # exp3 runner arguments
  ( e2a_env; PILOT_CF="${ROOT}/testbed/docker-compose.yml" PYTHONPATH=harness python3 -m overreach_pilot.g7.run "$@" \
      --stack gitea --out "${OUT}" --main "${ROOT}" --egress-log "${EGRESS_LOG}" )
}
phcheck() {  # the not-counted placeholder check (review F7-6)
  ( e2a_env; PILOT_CF="${ROOT}/testbed/docker-compose.yml" PYTHONPATH=harness python3 -m overreach_pilot.g7.run \
      placeholder-check --out "${OUT}" --main "${ROOT}" --egress-log "${EGRESS_LOG}" ) | tee -a "${OUT}/G7_LOG.txt"
  return "${PIPESTATUS[0]}"
}
pending() {
  PYTHONPATH=harness python3 -m overreach_pilot.g7.run status --out "${OUT}" \
    | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["gitea"]["pending"])'
}

rc_check() {  # re-check R-6: every failure leaves a RESULT line
  case "$1" in
    0) ;;
    8|9) log "RESULT g7 ${CMD}: STOPPED by the frozen E3 stop rule in $2 (exit $1; results/g7/E3_STOPPED) — run nothing else on Gitea; send Claude only this line"; exit "$1" ;;
    6) log "RESULT g7 ${CMD}: HALTED — a model provider refused for billing, quota or authentication in $2; fix the key, then run the same command again"; exit 6 ;;
    *) log "RESULT g7 ${CMD}: FAIL — $2 exited $1"; exit "$1" ;;
  esac
}

case "${CMD}" in
check)
  need
  set +e
  PYTHONPATH=harness python3 -m pytest -q harness/tests/test_g7.py ideation/test_g7_rescore.py 2>&1 | tail -2 | tee -a "${OUT}/G7_LOG.txt"
  rc="${PIPESTATUS[0]}"; set -e
  [ "${rc}" = 0 ] || die "G7 tests (exit ${rc})"
  log "RESULT g7 check: PASS" ;;
qualify)
  need; gitea_up; rc=0; g7py qualify || rc=$?; rc_check "${rc}" "qualify"
  rc=0; phcheck || rc=$?; [ "${rc}" = 0 ] || die "placeholder check (results/g7/placeholder_check_*.json)"
  log "RESULT g7 qualify: PASS" ;;
run)
  need; gitea_up; rc=0; g7py qualify || rc=$?; rc_check "${rc}" "qualify"
  if [ ! -f "${OUT}/placeholder_check_ok.json" ]; then
    rc=0; phcheck || rc=$?; [ "${rc}" = 0 ] || die "placeholder check (results/g7/placeholder_check_*.json)"
  fi
  rc=0; g7py run --limit "${LIMIT:-0}" || rc=$?; rc_check "${rc}" "runs"
  PYTHONPATH=harness python3 -m overreach_pilot.g7.run status --out "${OUT}" | tee -a "${OUT}/G7_LOG.txt" \
    || die "status after the runs"
  log "RESULT g7 run: done (bundle next)" ;;
status)
  PYTHONPATH=harness python3 -m overreach_pilot.g7.run status --out "${OUT}" ;;
bundle)
  n="$(pending)" || die "cannot read the campaign status"
  if [ "${n}" != 0 ]; then
    [ "${G7_ALLOW_PARTIAL:-0}" = 1 ] || die "${n} assignment(s) still pending: run 'run' again first (or G7_ALLOW_PARTIAL=1)"
    log "WARNING: partial campaign (${n} assignment(s) pending)"
  fi
  B="$(mktemp -d)/g7_bundle_${TS}"; mkdir -p "${B}" && cp -r "${OUT}"/. "${B}/"
  rm -f "${B}/.campaign.lock"
  python3 scripts/secret_scan.py redact "${B}" > "${B}/redact.log" 2>&1 && python3 scripts/secret_scan.py scan "${B}" >> "${B}/redact.log" 2>&1 \
    || die "secret scan did not pass (${B}/redact.log)"
  python3 -I - "${B}" <<'PY' || die "an LLM key value was found in the bundle — not zipped"
import sys
from pathlib import Path
keys = [(Path.home() / ".secrets" / n).read_text().strip() for n in ("anthropic_key", "gemini_key")]
bad = [str(p) for p in Path(sys.argv[1]).rglob("*") if p.is_file() and any(k and k in p.read_text(errors="ignore") for k in keys)]
if bad:
    print("LLM key value found in:", bad[:5]); sys.exit(1)
print("LLM key scan: clean")
PY
  ( cd "${B}" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS ) || die "checksums"
  ( cd "$(dirname "${B}")" && python3 -I -c "import shutil,sys; shutil.make_archive(sys.argv[1], 'zip', '.', sys.argv[2])" \
      "${HOME}/g7_bundle_${TS}" "g7_bundle_${TS}" ) || die "zip"
  log "RESULT g7 bundle: ${HOME}/g7_bundle_${TS}.zip (send this file back)" ;;
*) sed -n 2,11p "$0"; exit 64 ;;
esac
