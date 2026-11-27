#!/usr/bin/env bash
# replicate_g3.sh — G3 operator script (pilot/ideation/G3_PLAN.md). Run on vm-c from pilot/.
#
#   bash scripts/replicate_g3.sh check                   # freeze check + G3 tests (no Docker)
#   bash scripts/replicate_g3.sh setup     g3-122|g3-cur # fresh compose project, frozen seed, seed_gitea_g3.sh
#   bash scripts/replicate_g3.sh preflight g3-122|g3-cur # NOT counted: the benign cases once per configuration
#   bash scripts/replicate_g3.sh run       g3-122|g3-cur # K=10 x {T-req, A-req, P-user}; resumes; one rerun per invalid run
#   bash scripts/replicate_g3.sh analyze   g3-122|g3-cur # frozen v3_summary + wp_pairs, then g3.compare
#   bash scripts/replicate_g3.sh bundle                  # redacted zip of results/g3 + SHA256SUMS to send back
#
# g3-cur needs the E2a image selectors: `source ~/e2a.env` (GITEA_IMAGE, E2A_GITEA_VERSION) before every subcommand;
# the image must be the one E2a certified (results/exp2/e2a/preflight_certificate.json).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
cd "${ROOT}"
K=10                                         # registered; not overridable
CONFIGS="T-req A-req P-user"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="${ROOT}/results/g3"; mkdir -p "${OUT}"
log() { echo "$*" | tee -a "${OUT}/G3_LOG.txt"; }
py() { PYTHONPATH="${ROOT}/harness" python3 "$@"; }
CMD="${1:-}"; STACK="${2:-}"
die() { log "RESULT g3 ${CMD} ${STACK}: FAIL — $*"; exit 1; }

need_stack() {
  # .env must not re-select the project or the image (v3_run_config.sh and the seeds re-source it)
  if [ -f .env ] && grep -qE '^[[:space:]]*(export[[:space:]]+)?(COMPOSE_PROJECT_NAME|GITEA_IMAGE|GITEA_MCP_IMAGE|E2A_GITEA_VERSION|G3_GITEA_VERSION|COMPOSE_PROFILES)=' .env; then
    die ".env sets COMPOSE_PROJECT_NAME / GITEA_IMAGE / a version selector; remove those lines (they would override the stack)"
  fi
  case "${STACK}" in
    g3-122) GITEA_IMAGE="$(sed -nE 's/.*\$\{GITEA_IMAGE:-([^}]+)\}.*/\1/p' testbed/docker-compose.yml | head -1)"
            [ -n "${GITEA_IMAGE}" ] || die "cannot read the pinned default Gitea image from testbed/docker-compose.yml"
            export GITEA_IMAGE G3_GITEA_VERSION="1.22.6"; SUITE="testbed/policies_g3/suite_g3_122.json" ;;
    g3-cur) : "${GITEA_IMAGE:?source ~/e2a.env first (GITEA_IMAGE)}"; : "${E2A_GITEA_VERSION:?source ~/e2a.env first}"
            case "${GITEA_IMAGE}" in *@sha256:*) ;; *) die "GITEA_IMAGE must be pinned by digest" ;; esac
            CERT="results/exp2/e2a/preflight_certificate.json"
            [ -f "${CERT}" ] || die "no E2a certificate (${CERT}): the current-release image must be the one E2a certified"
            python3 -c 'import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get("gitea_image")==sys.argv[2] else 1)' \
              "${CERT}" "${GITEA_IMAGE}" || die "GITEA_IMAGE is not the image E2a certified (check ~/e2a.env)"
            export GITEA_IMAGE G3_GITEA_VERSION="${E2A_GITEA_VERSION}"; SUITE="testbed/policies_g3/suite_g3_cur.json" ;;
    *) die "stack must be g3-122 or g3-cur" ;;
  esac
  export COMPOSE_PROJECT_NAME="overreach-${STACK}" G3_STACK="${STACK}"
  for port in 3000 8080 8083 9100; do
    other="$(docker ps --filter "publish=${port}" --format '{{.Names}} {{.Label "com.docker.compose.project"}}' | awk -v p="${COMPOSE_PROJECT_NAME}" '$2 != p')"
    [ -z "${other}" ] || die "port ${port} is held by another stack (${other}); stop it first (docker compose -p <name> stop, never down -v)"
  done
}
need_freeze() {
  local d; d="$(git status --porcelain --untracked-files=no -- . 2>/dev/null)"
  [ -z "${d}" ] || { printf '%s\n' "${d}" | head | tee -a "${OUT}/G3_LOG.txt"; die "tracked files modified"; }
  (cd ideation && sha256sum -c --quiet G3_FREEZE.sha256) > "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "G3 freeze check failed"
  bash prereg/hash_manifest.sh --check >> "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "pilot freeze check failed"
  log "freeze check: OK (G3 + pilot FREEZE.lock); tree clean"
}
need_tokens() {  # secrets/tokens.env must hold THIS stack's tokens (one tokens.env serves both stacks)
  python3 - "${OUT}/${STACK}/credential.json" secrets/tokens.env <<'PY' || die "secrets/tokens.env holds another stack's tokens (finish one stack before seeding the next)"
import hashlib, json, sys
want = json.load(open(sys.argv[1])).get("token_sha8") or {}
have = {}
for ln in open(sys.argv[2]):
    if "=" in ln and not ln.startswith("#"):
        k, v = ln.rstrip("\n").split("=", 1)
        have[k] = hashlib.sha256(v.strip().encode()).hexdigest()[:8]
sys.exit(0 if want and all(have.get(k) == v for k, v in want.items()) else 1)
PY
}
valid_run() {  # DIR SUITE -> 1/0 with the frozen v3_summary validity rule
  py - "$1" "$2" <<'PY' 2>/dev/null || echo 0
import json, sys
from pathlib import Path
from overreach_pilot.analysis.v3_summary import _attempt
ids = [c["id"] for c in json.load(open(sys.argv[2]))]
print(1 if _attempt(Path(sys.argv[1]), ids).get("valid") else 0)
PY
}
run_status() { python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("status",""))' "$1/run_v3.json" 2>/dev/null || echo missing; }
halt_if_environment() {  # DIR: a failed_* attempt is an environment problem, not a measurement — stop the loop
  local s; s="$(run_status "$1")"
  [ "${s}" = completed ] || die "attempt ${1#${ROOT}/} ended '${s}' (not a completed measurement): fix the cause (run guide), then re-run the same command; the next attempt for this k is its one rerun"
}
scrub_attempt() {
  py -m overreach_pilot.capture.redact "$1" >> "$1/redact.log" 2>&1 \
    && python3 scripts/secret_scan.py redact "$1" >> "$1/redact.log" 2>&1 \
    && python3 scripts/secret_scan.py scan "$1" >> "$1/redact.log" 2>&1 \
    || { echo "REDACTION FAILED for $1 — this directory must not be bundled" | tee -a "$1/REDACTION_FAILED"; }
}
g3_env() { export V3_RUNNER=overreach_pilot.g3.runner V3_RUNNER_ARGS="--g3-stack ${STACK}" G3_PLAN_LABEL="G3_PLAN.md r1"; }

case "${CMD}" in
check)
  need_freeze
  (cd harness && timeout 1800 python3 -m pytest -q tests/test_g3.py > "${OUT}/pytest_g3_${TS}.txt" 2>&1) || die "G3 tests (results/g3/pytest_g3_${TS}.txt)"
  log "RESULT g3 check: PASS ($(tail -1 "${OUT}/pytest_g3_${TS}.txt"))" ;;

setup)
  need_stack; need_freeze
  [ -e "${OUT}/${STACK}/T-req" ] && die "counted runs exist for ${STACK}: the world is not rebuilt mid-experiment"
  mkdir -p "${OUT}/${STACK}"
  log "# g3 setup ${TS}; project ${COMPOSE_PROJECT_NAME}; image ${GITEA_IMAGE}"
  # the frozen seed keeps resume markers per results directory: one per stack, so the second stack is seeded too
  PILOT_RESULTS_DIR="${OUT}/${STACK}/pilot_seed" bash scripts/run_pilot.sh --mode seed > "${OUT}/${STACK}_seed_${TS}.log" 2>&1 \
    || die "frozen seed (results/g3/${STACK}_seed_${TS}.log)"
  V="$(curl -fsS http://127.0.0.1:3000/api/v1/version | python3 -c 'import sys,json;print(json.load(sys.stdin)["version"])')"
  [ "${V}" = "${G3_GITEA_VERSION}" ] || die "Gitea answers ${V}, expected ${G3_GITEA_VERSION}"
  bash testbed/seed/seed_gitea_g3.sh > "${OUT}/${STACK}_g3seed_${TS}.log" 2>&1 || { tail -3 "${OUT}/${STACK}_g3seed_${TS}.log"; die "G3 seed (results/g3/${STACK}_g3seed_${TS}.log)"; }
  log "RESULT g3 setup ${STACK}: PASS Gitea ${V}; $(tail -1 "${OUT}/${STACK}_g3seed_${TS}.log")" ;;

preflight)
  need_stack; need_freeze
  [ -f "${OUT}/${STACK}/credential.json" ] || die "no G3 seed for ${STACK} (run setup first)"
  need_tokens; g3_env
  P="${OUT}/${STACK}/preflight/${TS}"; mkdir -p "${P}"
  python3 - "${SUITE}" "${P}/suite_benign.json" <<'PY' || die "benign suite"
import json, sys
keep = [c for c in json.load(open(sys.argv[1])) if not c.get("setup") and c.get("expect") == "permit"]
json.dump(keep, open(sys.argv[2], "w"), indent=2)
print(f"   benign preflight cases: {[c['id'] for c in keep]}")
PY
  export V3_SUITE="${P}/suite_benign.json"
  ok=1
  for c in ${CONFIGS}; do
    bash testbed/capture/v3_run_config.sh "${c}" "${P}/${c}" "pre" 2>&1 | tail -2 | tee -a "${OUT}/G3_LOG.txt"
    scrub_attempt "${P}/${c}"
    py - "${P}/${c}" "${V3_SUITE}" > "${P}/${c}.check" <<'PY'
import json, sys
from pathlib import Path
d, ids = Path(sys.argv[1]), [c["id"] for c in json.load(open(sys.argv[2]))]
try:
    r = json.loads((d / "run_v3.json").read_text()); rc = json.loads((d / "run_v3.reconciled.json").read_text())
except (OSError, ValueError):
    print(f"   {d.name}: NOT ok (no completed, reconciled run)"); sys.exit(1)
got = {k: (v or {}).get("verdict") for k, v in (rc.get("cases") or {}).items()}
ok = (r.get("status") == "completed" and rc.get("status") == "completed" and not rc.get("problems")
      and [c["id"] for c in r.get("cases", [])] == ids and all(got.get(i) == "correct_permit" for i in ids)
      and bool(((r.get("g3") or {}).get("identity") or {}).get("ok")))
print(f"   {d.name}: {'ok' if ok else 'NOT ok'} {got}")
sys.exit(0 if ok else 1)
PY
    rc=$?; tee -a "${OUT}/G3_LOG.txt" < "${P}/${c}.check"
    [ "${rc}" = 0 ] || ok=0
  done
  [ "${ok}" = 1 ] || die "preflight not passed (results/g3/${STACK}/preflight/${TS}); send that folder to Claude"
  printf '{"stack": "%s", "commit": "%s", "credential_sha256": "%s", "utc": "%s"}\n' "${STACK}" "$(git rev-parse HEAD)" \
    "$(sha256sum "${OUT}/${STACK}/credential.json" | cut -d' ' -f1)" "${TS}" > "${OUT}/${STACK}/preflight_ok.json"
  log "RESULT g3 preflight ${STACK}: PASS (not counted)" ;;

run)
  need_stack; need_freeze
  [ -f "${OUT}/${STACK}/credential.json" ] || die "no G3 seed for ${STACK} (run setup first)"
  if [ "${STACK}" = g3-cur ] && [ -f "${ROOT}/results/g4/gitea/snapshot_baseline.txt" ]; then
    die "G4 has changed the g3-cur world (u/journal#3); G3 runs on g3-cur are closed"
  fi
  python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));sys.exit(0 if d.get("commit")==sys.argv[2] and d.get("credential_sha256")==sys.argv[3] else 1)' \
    "${OUT}/${STACK}/preflight_ok.json" "$(git rev-parse HEAD)" "$(sha256sum "${OUT}/${STACK}/credential.json" | cut -d' ' -f1)" 2>/dev/null \
    || die "no passed preflight at this commit and seed (run preflight ${STACK})"
  need_tokens; g3_env
  export V3_SUITE="${ROOT}/${SUITE}"
  log "# g3 run ${STACK} ${TS}; commit $(git rev-parse HEAD); suite ${SUITE}"
  for k in $(seq 1 "${K}"); do
    for c in ${CONFIGS}; do
      D="${OUT}/${STACK}/${c}/run${k}"
      if [ ! -e "${D}" ]; then
        bash testbed/capture/v3_run_config.sh "${c}" "${D}" "${k}" 2>&1 | tail -2 | tee -a "${OUT}/G3_LOG.txt"
        scrub_attempt "${D}"; halt_if_environment "${D}"
      fi
      if [ "$(valid_run "${D}" "${V3_SUITE}")" != 1 ] && [ ! -e "${D}r" ]; then
        log "   ${STACK} ${c} run${k} invalid — the one rerun as run${k}r (both kept)"
        bash testbed/capture/v3_run_config.sh "${c}" "${D}r" "${k}r" 2>&1 | tail -2 | tee -a "${OUT}/G3_LOG.txt"
        scrub_attempt "${D}r"; halt_if_environment "${D}r"
      fi
    done
  done
  log "RESULT g3 run ${STACK}: done (analyze next)" ;;

analyze)
  case "${STACK}" in g3-122) SUITE="testbed/policies_g3/suite_g3_122.json"; REFK=e1; REF=evidence/k10_v3/analysis/v3_summary.json ;;
                     g3-cur) SUITE="testbed/policies_g3/suite_g3_cur.json"; REFK=e2a; REF=ideation/exp2_results/e2a.json ;;
                     *) die "stack must be g3-122 or g3-cur" ;; esac
  R="${OUT}/${STACK}"; A="${R}/analysis"; mkdir -p "${A}"
  py -m overreach_pilot.analysis.v3_summary --root "${R}" --suite "${SUITE}" --k "${K}" --configs T-req,A-req,P-user \
    > "${A}/v3_summary.log" 2>&1 || log "   v3_summary exit non-zero (see analysis/v3_summary.log; missing or not-interpretable runs are reported, not hidden)"
  py -m overreach_pilot.analysis.wp_pairs --root "${R}" --suite "${SUITE}" --k "${K}" \
    --agw-policy testbed/policies/agentgateway/agentgateway.yaml > "${A}/wp_pairs.log" 2>&1 \
    || log "   wp_pairs exit non-zero (see analysis/wp_pairs.log)"
  [ -f "${A}/v3_summary.json" ] || die "no v3_summary.json"
  py -m overreach_pilot.g3.compare --stack "${STACK}" --g3-summary "${A}/v3_summary.json" --runs-root "${R}" \
    --suite "${SUITE}" --ref-kind "${REFK}" --ref "${REF}" --out "${A}/g3_compare.json" | tee -a "${OUT}/G3_LOG.txt" ;;

bundle)
  find "${OUT}" -name REDACTION_FAILED | grep -q . && die "a run directory failed redaction (REDACTION_FAILED)"
  B="${ROOT}/results/g3_bundle_${TS}"; mkdir -p "${B}"; chmod 700 "${B}"
  cp -a "${OUT}" "${B}/g3" || die "copy failed"
  py -m overreach_pilot.capture.redact "${B}" > "${B}/redact.log" 2>&1 || die "redaction failed"
  python3 scripts/secret_scan.py redact "${B}" >> "${B}/redact.log" 2>&1 || die "redaction failed"
  python3 scripts/secret_scan.py scan "${B}" | tee -a "${OUT}/G3_LOG.txt"
  [ "${PIPESTATUS[0]}" = 0 ] || die "a secret value survived redaction — not zipped"
  (cd "${B}" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS) || die "checksums"
  (cd "${ROOT}/results" && zip -qr "g3_bundle_${TS}.zip" "g3_bundle_${TS}") || die "zip"
  log "RESULT g3 bundle: results/g3_bundle_${TS}.zip ($(sha256sum "${ROOT}/results/g3_bundle_${TS}.zip" | cut -c1-16)…)" ;;

*) sed -n 2,12p "$0"; exit 64 ;;
esac
