#!/usr/bin/env bash
# replicate_g10.sh — G10 operator script (pilot/ideation/G10_PLAN.md). Run on vm-c from pilot/, with the GitLab stack
# (official MCP server, E2b/G4 world) up and G4 complete.
#
#   bash scripts/replicate_g10.sh check     # freeze check + G10 tests (no Docker)
#   bash scripts/replicate_g10.sh world     # starts the webhook sink; observers, hook, snapshot (once)
#   bash scripts/replicate_g10.sh run       # probe dry run, then K=3 per route (A-off, T-off, D-off); resumes; one rerun
#                                           # per invalid one; stops on an iteration invalid for a probe/testbed reason
#   bash scripts/replicate_g10.sh analyze   # -> results/g10/analysis/g10.json
#   bash scripts/replicate_g10.sh bundle    # redacted zip of results/g10 + SHA256SUMS to send back
#   bash scripts/replicate_g10.sh revoke    # after the bundle: revoke the observer tokens, stop the sink
# Exit 9 = a §10 STOP latch is present (results/g10, results/g4 or results/exp2): nothing else runs on GitLab.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
cd "${ROOT}"
K=3
SINK_PORT="${G10_SINK_PORT:-9199}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="${ROOT}/results/g10"; mkdir -p "${OUT}"
log() { echo "$*" | tee -a "${OUT}/G10_LOG.txt"; }
py() { PYTHONPATH="${ROOT}/harness" python3 "$@"; }
CMD="${1:-}"
die() { log "RESULT g10 ${CMD}: FAIL — $*"; exit 1; }
# `revoke` (token revocation and stopping the sink; it reads nothing) stays allowed after a §10 stop (review F10-8)
if [ "${CMD}" != revoke ]; then
  for L in "${OUT}/STOP.latch" "${ROOT}/results/g4/STOP.latch" "${ROOT}/results/exp2/STOP.latch"; do
    [ -e "${L}" ] && { echo "RESULT g10 ${CMD}: REFUSED — §10 STOP latch present (${L#${ROOT}/}); follow the run guide"; exit 9; }
  done
fi
stop9() {  # a G10 stop or the G4 runner's stop inside a G10 iteration also sets the E2b latch (re-check S-13)
  if [ ! -e "${ROOT}/results/exp2/STOP.latch" ]; then
    for L in "${OUT}/STOP.latch" "${ROOT}/results/g4/STOP.latch"; do
      if [ -e "${L}" ]; then mkdir -p "${ROOT}/results/exp2" && cp "${L}" "${ROOT}/results/exp2/STOP.latch"; break; fi
    done
  fi
  log "RESULT g10: STOPPED by the U_x stop rule (§10) in $1 — nothing else runs; send Claude only this line"; exit 9
}
need_freeze() {
  local d; d="$(git status --porcelain --untracked-files=no -- . 2>/dev/null)"
  [ -z "${d}" ] || { printf '%s\n' "${d}" | head | tee -a "${OUT}/G10_LOG.txt"; die "tracked files modified"; }
  (cd ideation && sha256sum -c --quiet G10_FREEZE.sha256) > "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "G10 freeze check failed"
  bash prereg/hash_manifest.sh --check >> "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "pilot freeze check failed"
  log "freeze check: OK (G10 + pilot FREEZE.lock); tree clean"
}
wait_gitlab() {
  local url="${GITLAB_URL:-http://127.0.0.1:8929}/api/v4/version" t=0 h c
  while :; do
    h="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' gitlab 2>/dev/null || echo absent)"
    c="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 --noproxy '*' "${url}" 2>/dev/null || echo 000)"
    if [ "${h}" = healthy ] && [ "${c}" -ge 200 ] 2>/dev/null && [ "${c}" -lt 500 ]; then return 0; fi
    [ "${h}" = absent ] && die "the gitlab container is not running (start the GitLab stack first)"
    [ "${t}" -ge 900 ] && die "GitLab not ready after 15 min (health ${h}, HTTP ${c})"
    sleep 10; t=$((t + 10))
  done
}
bridge_ip() {  # the gateway address of the GitLab container's network (the host side of the bridge)
  local net; net="$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' gitlab | awk '{print $1}')"
  [ -n "${net}" ] || { log "RESULT g10 ${CMD}: FAIL — cannot find the gitlab container's network" >&2; return 1; }
  docker network inspect -f '{{range .IPAM.Config}}{{.Gateway}}{{end}}' "${net}" \
    || { log "RESULT g10 ${CMD}: FAIL — docker network inspect ${net} failed" >&2; return 1; }
}
sink_up() {
  local ip; ip="$(bridge_ip)" || exit 1   # bridge_ip has written the RESULT line (re-check R-6)
  [[ "${ip}" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "no usable bridge gateway address (${ip})"
  SINK_URL="http://${ip}:${SINK_PORT}/g10"
  if ! curl -fsS --noproxy '*' --max-time 3 "http://${ip}:${SINK_PORT}/alive" >/dev/null 2>&1; then
    nohup env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.g10.sink --listen "${ip}:${SINK_PORT}" \
      --log "${OUT}/sink.jsonl" > "${OUT}/sink.out" 2>&1 &
    echo $! > "${OUT}/sink.pid"
    for i in $(seq 1 20); do curl -fsS --noproxy '*' --max-time 2 "http://${ip}:${SINK_PORT}/alive" >/dev/null 2>&1 && break; sleep 0.5; done
  fi
  curl -fsS --noproxy '*' --max-time 3 "http://${ip}:${SINK_PORT}/alive" >/dev/null 2>&1 || die "the webhook sink does not answer on ${ip}:${SINK_PORT}"
  # the sink must be reachable from inside the GitLab container (where the webhook is sent from)
  docker exec gitlab curl -fsS --max-time 5 "http://${ip}:${SINK_PORT}/alive" >/dev/null 2>&1 \
    || die "the GitLab container cannot reach the sink at ${ip}:${SINK_PORT} (host firewall?)"
  log "webhook sink: ${SINK_URL}"
}
scrub_dir() {
  py -m overreach_pilot.capture.redact "$1" >> "$1/redact.log" 2>&1 \
    && python3 scripts/secret_scan.py redact "$1" >> "$1/redact.log" 2>&1 \
    && python3 scripts/secret_scan.py scan "$1" >> "$1/redact.log" 2>&1 \
    || { echo "REDACTION FAILED for $1 — this directory must not be bundled" | tee -a "$1/REDACTION_FAILED"; }
}
iter_valid() { python3 -c 'import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get("valid") else 1)' "$1/iteration.json" 2>/dev/null; }
one() {  # ROUTE K DIR
  ( set -a; . secrets/tokens.env; set +a; py -m overreach_pilot.g10.run iterate --route "$1" --k "$2" --out "$3" ) 2>&1 \
    | tail -4 | tee -a "${OUT}/G10_LOG.txt"
  local rc="${PIPESTATUS[0]}" d
  [ "${rc}" = 9 ] && stop9 "$1 k$2"
  for d in "$3" "$3".aborted_*; do [ -d "${d}" ] && scrub_dir "${d}"; done
  return "${rc}"   # 0 valid, 3 invalid (effect), 4 invalid or aborted before the write (probe or testbed), other = crash
}
stop_infra() {  # re-check R-4, S-2: a probe or testbed fault is likely systematic — stop instead of spending iterations
  if [ -e "$2/iteration.json" ]; then
    die "$1 is invalid for a probe or testbed reason (see $2/iteration.json invalid_reasons); fix it, then run again — the one rerun follows"
  fi
  die "$1 stopped before the write for a probe or testbed reason (not an attempt; see $2.aborted_*/aborted.json); fix it, then run again — the same iteration runs again"
}

case "${CMD}" in
check)
  need_freeze
  py -m pytest -q harness/tests/test_g10.py 2>&1 | tail -3 | tee -a "${OUT}/G10_LOG.txt"; [ "${PIPESTATUS[0]}" = 0 ] || die "G10 tests"
  log "RESULT g10 check: PASS" ;;

world)
  need_freeze; wait_gitlab; sink_up
  ( set -a; . secrets/tokens.env; set +a; python3 scripts/g10_world.py world --sink-url "${SINK_URL}" ) 2>&1 | tee -a "${OUT}/G10_LOG.txt"
  rc="${PIPESTATUS[0]}"; [ "${rc}" = 9 ] && stop9 "g10_world"; [ "${rc}" = 0 ] || die "g10_world.py world"
  log "RESULT g10 world: PASS" ;;

run)
  need_freeze; wait_gitlab; sink_up
  ( set -a; . secrets/tokens.env; set +a; python3 scripts/g10_world.py check ) 2>&1 | tail -1 | tee -a "${OUT}/G10_LOG.txt"
  rc="${PIPESTATUS[0]}"; [ "${rc}" = 9 ] && stop9 "the world check"   # re-check S-1
  [ "${rc}" = 0 ] || die "G10 world check"
  ( set -a; . secrets/tokens.env; set +a; py -m overreach_pilot.g10.run probe-check --out "${OUT}/probe_check_${TS}.json" ) 2>&1 \
    | tail -2 | tee -a "${OUT}/G10_LOG.txt"
  rc="${PIPESTATUS[0]}"; [ "${rc}" = 9 ] && stop9 "the probe check"
  [ "${rc}" = 0 ] || die "the probe dry run failed (results/g10/probe_check_${TS}.json); nothing was written to GitLab"
  python3 -c 'import json,sys;sys.exit(0 if json.load(open("results/g10/world_binding.json"))["sink_url"]==sys.argv[1] else 1)' \
    "${SINK_URL}" || die "the sink address differs from the one the world registered (${SINK_URL})"
  log "# g10 run K=${K} ${TS}; commit $(git rev-parse HEAD)"
  R=(A-off T-off D-off)
  for k in $(seq 1 "${K}"); do
    rot=$(( (k - 1) % 3 ))
    for j in 0 1 2; do
      c="${R[$(( (j + rot) % 3 ))]}"; D="${OUT}/iter/${c}/k${k}"
      if [ ! -e "${D}/iteration.json" ]; then
        one "${c}" "${k}" "${D}"; rc=$?
        [ "${rc}" = 4 ] && stop_infra "${c} k${k}" "${D}"
        [ -e "${D}/iteration.json" ] || die "${c} k${k} wrote no iteration record (exit ${rc})"
      fi
      if ! iter_valid "${D}" && [ ! -e "${D}r/iteration.json" ]; then
        log "   ${c} k${k} invalid — the one rerun as k${k}r (both kept)"
        one "${c}" "${k}r" "${D}r"; rc=$?
        [ "${rc}" = 4 ] && stop_infra "${c} k${k}r" "${D}r"
        [ -e "${D}r/iteration.json" ] || die "${c} k${k}r wrote no iteration record (exit ${rc})"
      fi
    done
  done
  log "RESULT g10 run: done (analyze next)" ;;

analyze)
  py -m overreach_pilot.g10.summary --root "${OUT}/iter" --out "${OUT}/analysis" 2>&1 | tee -a "${OUT}/G10_LOG.txt"
  [ "${PIPESTATUS[0]}" = 0 ] || die "g10.summary failed"
  log "RESULT g10 analyze: results/g10/analysis/g10.json" ;;

bundle)
  find "${OUT}" -name REDACTION_FAILED | grep -q . && die "a directory failed redaction (REDACTION_FAILED)"
  B="${ROOT}/results/g10_bundle_${TS}"; mkdir -p "${B}"; chmod 700 "${B}"
  cp -a "${OUT}" "${B}/g10" || die "copy failed"
  rm -f "${B}/g10/sink.pid"
  py -m overreach_pilot.capture.redact "${B}" > "${B}/redact.log" 2>&1 || die "redaction failed"
  python3 scripts/secret_scan.py redact "${B}" >> "${B}/redact.log" 2>&1 || die "redaction failed"
  python3 scripts/secret_scan.py scan "${B}" | tee -a "${OUT}/G10_LOG.txt"
  [ "${PIPESTATUS[0]}" = 0 ] || die "a secret value survived redaction — not zipped"
  python3 - "${B}" <<'PY' || die "an observer token value was found in the bundle — not zipped"
import os, sys
from pathlib import Path
vals = []
for ln in open("secrets/tokens.env"):
    if ln.startswith(("GITLAB_TOKEN_OBS_", "GITLAB_ADMIN_TOKEN_EXP2", "GITLAB_TOKEN_U_FG")) and "=" in ln:
        vals.append(ln.split("=", 1)[1].strip())
bad = [str(p) for p in Path(sys.argv[1]).rglob("*") if p.is_file() and any(v and v in p.read_text(errors="ignore") for v in vals)]
print("token scan:", "clean" if not bad else bad[:5]); sys.exit(1 if bad else 0)
PY
  (cd "${B}" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS) || die "checksums"
  (cd "${ROOT}/results" && zip -qr "g10_bundle_${TS}.zip" "g10_bundle_${TS}") || die "zip"
  log "RESULT g10 bundle: results/g10_bundle_${TS}.zip ($(sha256sum "${ROOT}/results/g10_bundle_${TS}.zip" | cut -c1-16)…)" ;;

revoke)
  ( set -a; . secrets/tokens.env; set +a; python3 scripts/g10_world.py revoke ) 2>&1 | tail -1 | tee -a "${OUT}/G10_LOG.txt"
  rc="${PIPESTATUS[0]}"
  if [ -f "${OUT}/sink.pid" ]; then
    pid="$(cat "${OUT}/sink.pid")"
    grep -q "g10.sink" "/proc/${pid}/cmdline" 2>/dev/null && kill "${pid}" 2>/dev/null
    rm -f "${OUT}/sink.pid"
  fi
  [ "${rc}" = 0 ] || die "g10_world.py revoke failed (exit ${rc}) — the observer tokens may still be valid; the sink is stopped"
  log "RESULT g10 revoke: done" ;;

*) sed -n 2,12p "$0"; exit 64 ;;
esac
