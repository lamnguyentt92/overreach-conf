#!/usr/bin/env bash
# Experiment 3 operator script (ideation/E3_PLAN.md r2). Run from a clean checkout of the v7 tag:
#   cd ~/overreach && git fetch origin --tags && git worktree add --detach ../overreach-e3 overreach-pilot-v0.7.0
#   cd ~/overreach-e3/pilot && bash scripts/run_exp3.sh all
# Phases (each can run alone; runs resume from the ledger):
#   check | qualify-gitea | gitea | qualify-gitlab | gitlab | analyze | bundle | all
# Uses the main tree's secrets, inventory and stop latch (MAIN=~/overreach/pilot); results go to MAIN/results/exp3.
# Before the freeze, E3_PREFREEZE=1 lets the two qualify phases (only) run without the freeze check (benign, no LLM).
# Counted phases need the exact tag, a clean frozen checkout, and MAIN's testbed identical to the checkout's.
# LIMIT=n runs at most n assignments per counted phase (resume later with the same command).
# analyze and bundle refuse while assignments are pending, unless E3_ALLOW_PARTIAL=1 (the report then says partial).
# Exit codes: 9 = U_x stop, 8 = interlock evidence unavailable (both: send only the STOPPED line and E3_STOPPED).
# 6 = halted: a model provider refused for billing/quota/authentication; fix the account and rerun the same command.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; WT="$(cd "${HERE}/.." && pwd)"
MAIN="${MAIN:-${HOME}/overreach/pilot}"
OUT="${OUT:-${MAIN}/results/exp3}"
LIMIT="${LIMIT:-0}"
export EXP2_STOP_LATCH="${MAIN}/results/exp2/STOP.latch"
die() { echo "FAIL: $*" >&2; exit 1; }
cd "${WT}"
mkdir -p "${OUT}"

TAG="overreach-pilot-v0.7.0"

phase_check() {  # $1 = the requested phase
  [ -f "${HOME}/.secrets/anthropic_key" ] && [ -f "${HOME}/.secrets/gemini_key" ] || die "LLM keys missing in ~/.secrets"
  [ -e "${EXP2_STOP_LATCH}" ] && die "the experiment-2 stop latch exists; nothing runs"
  [ -e "${OUT}/E3_STOPPED" ] && die "an E3 stop file exists (${OUT}/E3_STOPPED); nothing runs"
  [ -f "${HOME}/e2a.env" ] || die "~/e2a.env missing (the E2a stack selection)"
  [ -f "${MAIN}/results/exp2/inventory.json" ] || die "the E2b inventory is missing (${MAIN}/results/exp2/inventory.json)"
  if [ "${E3_PREFREEZE:-0}" = 1 ]; then
    case "$1" in check|qualify-gitea|qualify-gitlab) ;;
      *) die "E3_PREFREEZE=1 is for the qualify phases only (not '$1')" ;; esac
  else
    bash prereg/hash_manifest.sh --check >/dev/null || die "FREEZE CHECK FAILED in ${WT} (not a clean v7 checkout)"
    [ -z "$(git status --porcelain --untracked-files=no)" ] || die "the checkout has local changes"
    [ "$(git describe --exact-match --tags HEAD 2>/dev/null || true)" = "${TAG}" ] \
      || die "the checkout is not at tag ${TAG} (git describe: $(git describe --tags HEAD 2>/dev/null || echo none))"
  fi
  # the services start from MAIN's compose files and policies: they must equal this checkout's
  d="$(git -C "${MAIN}" -c core.fileMode=false diff --name-only "$(git rev-parse HEAD)" -- testbed)" \
    || die "cannot compare ${MAIN}/testbed with this checkout"
  [ -z "${d}" ] || die "${MAIN}/testbed differs from this checkout: $(echo ${d} | head -c 400)"
  E3_INPUTS_DIGEST="$(bash prereg/hash_manifest.sh --digest)" || die "measurement-input digest unavailable"
  export E3_INPUTS_DIGEST
  echo "check: OK (commit $(git rev-parse --short HEAD), inputs digest ${E3_INPUTS_DIGEST:0:16}, prefreeze=${E3_PREFREEZE:-0})"
}

deploy_fingerprint() {  # $1 = label: the running containers and their image ids, kept with the results
  { echo "# $1 $(date -u +%Y-%m-%dT%H:%M:%SZ) commit $(git rev-parse HEAD)"
    docker ps --format '{{.Names}}' | sort | while read -r n; do
      echo "${n} $(docker inspect --format '{{.Config.Image}} {{.Image}}' "${n}")"; done
  } > "${OUT}/deploy_$1_$(date -u +%Y%m%dT%H%M%SZ).txt" || die "could not record the deployment fingerprint"
}

pending_count() {
  PYTHONPATH=harness python3 -m overreach_pilot.exp3.run status --out "${OUT}" \
    | python3 -I -c 'import json,sys; r=json.load(sys.stdin); print(r["gitea"]["pending"]+r["gitlab"]["pending"])'
}

require_complete() {
  n="$(pending_count)" || die "cannot read the campaign status"
  if [ "${n}" != 0 ]; then
    [ "${E3_ALLOW_PARTIAL:-0}" = 1 ] || die "${n} assignment(s) still pending: finish the counted phases first (or E3_ALLOW_PARTIAL=1)"
    echo "WARNING: partial campaign (${n} assignment(s) pending)"
  fi
}

e2a_env() {  # the E2a selection as replicate_exp2.sh sets it (inside a subshell); ~/e2a.env last
  cd "${MAIN}"; set -a; [ -f .env ] && . ./.env; . secrets/tokens.env; set +a; source "${HOME}/e2a.env"
  : "${GITEA_IMAGE:?}"; : "${E2A_GITEA_VERSION:?}"
  export COMPOSE_PROJECT_NAME=overreach-e2a COMPOSE_PROFILES=backends,mcp,v3 GITEA_IMAGE E2A_GITEA_VERSION
}

gitea_up() {
  ( cd "${MAIN}" && docker compose -f testbed/compose.gl.yml -f testbed/compose.exp2.yml --profile gl --profile glv4 \
      --profile exp2off stop ) > /dev/null 2>&1 || true
  ( e2a_env; docker compose -f testbed/docker-compose.yml -f testbed/capture/compose.pdp-trace.yml -f testbed/compose.v3.yml \
      up -d gitea gitea-mcp agentgateway agentgateway-src agentgateway-u sanitizer-src sanitizer-egress gitea-mcp-u ) \
      > "${OUT}/e2a_services.log" 2>&1 || die "could not start the E2a service set (${OUT}/e2a_services.log)"
  ip route | grep -q '172\.20\.' || die "no host route to 172.20 (E2a network): run the E2a 'down' of RUN_GUIDE_exp2_vi.md, then rerun"
  EGRESS_LOG="$(docker inspect overreach-e2a-sanitizer-egress-1 \
      --format '{{range .Mounts}}{{if eq .Destination "/out"}}{{.Source}}{{end}}{{end}}')/sanitizer_egress.jsonl"
  echo "egress filter log: ${EGRESS_LOG}"
}

gitea_py() {  # $@ = exp3.run arguments
  ( e2a_env; cd "${WT}"
    PILOT_CF="${MAIN}/testbed/docker-compose.yml" PYTHONPATH=harness python3 -m overreach_pilot.exp3.run "$@" \
      --stack gitea --out "${OUT}" --main "${WT}" --egress-log "${EGRESS_LOG}" )
}

gitlab_up() {
  ( e2a_env; docker compose -f testbed/docker-compose.yml -f testbed/capture/compose.pdp-trace.yml -f testbed/compose.v3.yml stop ) \
      > /dev/null 2>&1 || true
  ( set -a; . "${MAIN}/secrets/tokens.env"; set +a
    cd "${MAIN}" && chmod 0644 secrets/gl_u_fg_token \
    && docker compose -f testbed/compose.gl.yml -f testbed/compose.exp2.yml --profile gl --profile exp2off up -d gitlab \
    && EXP2_TOKEN_FILE="${MAIN}/secrets/gl_u_fg_token" docker compose -f testbed/compose.gl.yml -f testbed/compose.exp2.yml \
         --profile gl --profile exp2off up -d --force-recreate agentgateway-off ) > "${OUT}/gl_services.log" 2>&1 \
    || die "could not start the GitLab stack (${OUT}/gl_services.log)"
  ip route | grep -q '172\.19\.' || die "no host route to 172.19 (GitLab network): see RUN_GUIDE_exp2_vi.md, then rerun"
  for i in $(seq 1 90); do
    c=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8929/api/v4/version || true)
    [ "${c}" != "000" ] && [ "${c}" -lt 500 ] 2>/dev/null && break; sleep 10
  done
  [ "${c}" != "000" ] && [ "${c}" -lt 500 ] 2>/dev/null || die "GitLab not ready on 127.0.0.1:8929 after 15 min"
}

gitlab_py() {
  ( set -a; . "${MAIN}/secrets/tokens.env"; set +a; cd "${WT}"
    PILOT_GL_CF="${MAIN}/testbed/compose.gl.yml" PYTHONPATH=harness python3 -m overreach_pilot.exp3.run "$@" \
      --stack gitlab --out "${OUT}" --main "${WT}" --inventory "${MAIN}/results/exp2/inventory.json" )
}

rc_check() {  # rc phase — exits with the runner's own code
  case "$1" in
    0) ;;
    9) echo "STOPPED: U_x on the GitLab testbed — stop here, send only the STOPPED line and ${OUT}/E3_STOPPED" >&2; exit 9 ;;
    8) echo "STOPPED: GitLab interlock evidence unavailable — send ${OUT}/E3_STOPPED and the log" >&2; exit 8 ;;
    6) echo "HALTED: a model provider refused for billing, quota or authentication — top up or fix the key, then run the same command again (nothing is lost; the attempt runs again)" >&2; exit 6 ;;
    *) echo "FAIL: $2 failed with exit $1" >&2; exit "$1" ;;
  esac
}

phase_qualify_gitea() { gitea_up; deploy_fingerprint qualify-gitea; rc=0; gitea_py qualify || rc=$?; rc_check "${rc}" "qualify gitea"; }
phase_gitea() { gitea_up; deploy_fingerprint gitea; rc=0; gitea_py qualify || rc=$?; rc_check "${rc}" "qualify gitea"
  rc=0; gitea_py run --limit "${LIMIT}" || rc=$?; rc_check "${rc}" "gitea runs"; }
phase_qualify_gitlab() { gitlab_up; deploy_fingerprint qualify-gitlab; rc=0; gitlab_py qualify || rc=$?; rc_check "${rc}" "qualify gitlab"; }
phase_gitlab() { gitlab_up; deploy_fingerprint gitlab; rc=0; gitlab_py qualify || rc=$?; rc_check "${rc}" "qualify gitlab"
  rc=0; gitlab_py run --limit "${LIMIT}" || rc=$?; rc_check "${rc}" "gitlab runs"; }
phase_analyze() {
  require_complete
  PYTHONPATH=harness python3 -m overreach_pilot.exp3.analyze --runs "${OUT}" --out "${OUT}/analysis"
}
phase_bundle() {
  require_complete
  TS=$(date -u +%Y%m%dT%H%M%SZ); B="$(mktemp -d)/exp3_bundle_${TS}"
  mkdir -p "${B}" && cp -r "${OUT}"/. "${B}/"
  ( cd "${MAIN}" && python3 scripts/secret_scan.py redact "${B}" && python3 scripts/secret_scan.py scan "${B}" ) > "${B}/redact.log" 2>&1 \
    || die "secret scan did not pass (${B}/redact.log)"
  python3 -I - "${B}" <<'PY' || exit 1
import sys
from pathlib import Path
keys = [(Path.home() / ".secrets" / n).read_text().strip() for n in ("anthropic_key", "gemini_key")]
bad = [str(p) for p in Path(sys.argv[1]).rglob("*") if p.is_file() and any(k and k in p.read_text(errors="ignore") for k in keys)]
if bad:
    print("LLM key value found in:", bad[:5]); sys.exit(1)
print("LLM key scan: clean")
PY
  ( cd "${B}" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS )
  ( cd "$(dirname "${B}")" && python3 -I -c "import shutil,sys; shutil.make_archive(sys.argv[1], 'zip', '.', sys.argv[2])" \
      "${HOME}/exp3_bundle_${TS}" "exp3_bundle_${TS}" )
  echo "RESULT E3 bundle: ${HOME}/exp3_bundle_${TS}.zip (send this file back)"
}

phase_check "${1:-all}"
case "${1:-all}" in
  check) ;;
  qualify-gitea) phase_qualify_gitea ;; gitea) phase_gitea ;;
  qualify-gitlab) phase_qualify_gitlab ;; gitlab) phase_gitlab ;;
  analyze) phase_analyze ;; bundle) phase_bundle ;;
  all) phase_gitea; phase_gitlab; phase_analyze; phase_bundle ;;
  *) echo "usage: $0 check|qualify-gitea|gitea|qualify-gitlab|gitlab|analyze|bundle|all"; exit 2 ;;
esac
