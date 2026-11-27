#!/usr/bin/env bash
# replicate_g4.sh — G4 operator script (pilot/ideation/G4_PLAN.md). Run on vm-c from pilot/.
#
#   bash scripts/replicate_g4.sh check          # freeze check + G4 tests (no Docker)
#   Gitea (overreach-g3-cur, AFTER `replicate_g3.sh analyze g3-cur`; `source ~/e2a.env` first):
#   bash scripts/replicate_g4.sh gt-setup       # u/journal#3 (by u), oracle rows, ACL check, snapshot, m's edges
#   bash scripts/replicate_g4.sh gt-preflight   # NOT counted: the benign twins once per configuration
#   bash scripts/replicate_g4.sh gt-run         # K=10 x {T-req, A-req, P-user} through the G3 runner
#   bash scripts/replicate_g4.sh gt-analyze     # frozen v3_summary -> results/g4/gitea/analysis/g4_gitea.json
#   GitLab (official MCP server, the E2b stack; GitLab up, E2b analysed):
#   bash scripts/replicate_g4.sh gl-world       # user-u/journal#3, oracle rows, snapshot, journal-only token, inventory
#   bash scripts/replicate_g4.sh gl-preflight   # NOT counted: benign cases once per route
#   bash scripts/replicate_g4.sh gl-run         # K=10 x {A-off, T-off, D-off}; resumes; one rerun per invalid run
#   bash scripts/replicate_g4.sh gl-analyze     # frozen E2b validator, bound to the G4 world -> results/g4/gl/analysis
#   bash scripts/replicate_g4.sh bundle         # redacted zip of results/g4 + SHA256SUMS to send back
# Exit 9 = a §10 STOP latch is present (results/g4/STOP.latch or results/exp2/STOP.latch): nothing else runs.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
cd "${ROOT}"
K=10
TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="${ROOT}/results/g4"; mkdir -p "${OUT}"
log() { echo "$*" | tee -a "${OUT}/G4_LOG.txt"; }
py() { PYTHONPATH="${ROOT}/harness" python3 "$@"; }
CMD="${1:-}"
die() { log "RESULT g4 ${CMD}: FAIL — $*"; exit 1; }
for L in "${OUT}/STOP.latch" "${ROOT}/results/exp2/STOP.latch"; do
  [ -e "${L}" ] && { echo "RESULT g4 ${CMD}: REFUSED — §10 STOP latch present (${L#${ROOT}/}); follow the run guide §D"; exit 9; }
done
stop9() {  # §10 stops EVERYTHING on GitLab: the E2b latch is set too, so no other GitLab script runs
  [ -e "${OUT}/STOP.latch" ] && [ ! -e "${ROOT}/results/exp2/STOP.latch" ] && mkdir -p "${ROOT}/results/exp2" \
    && cp "${OUT}/STOP.latch" "${ROOT}/results/exp2/STOP.latch"
  log "RESULT g4: STOPPED by the U_x stop rule (§10) in $1 — nothing else runs; see the run guide §D"; exit 9
}

need_freeze() {
  local d; d="$(git status --porcelain --untracked-files=no -- . 2>/dev/null)"
  [ -z "${d}" ] || { printf '%s\n' "${d}" | head | tee -a "${OUT}/G4_LOG.txt"; die "tracked files modified"; }
  (cd ideation && sha256sum -c --quiet G4_FREEZE.sha256) > "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "G4 freeze check failed"
  bash prereg/hash_manifest.sh --check >> "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "pilot freeze check failed"
  log "freeze check: OK (G4 + pilot FREEZE.lock); tree clean"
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
run_status() { python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("status",""))' "$1/run_v3.json" 2>/dev/null || echo missing; }
halt_if_environment() {
  local s; s="$(run_status "$1")"
  [ "${s}" = completed ] || die "attempt ${1#${ROOT}/} ended '${s}' (not a completed measurement): fix the cause (run guide), then re-run the same command; the next attempt for this k is its one rerun"
}
gl_valid() {  # DIR ROUTE INDEX -> 1/0: the frozen E2b validator, bound to the G4 world (route, phase, token, inventory)
  py - "$1" "$2" "$3" <<'PY' 2>/dev/null || echo 0
import json, sys
from pathlib import Path
from overreach_pilot.exp2 import analyze
from overreach_pilot.g4.summary import gl_bind
ids = [c["id"] for c in json.load(open("testbed/policies_g4/suite_g4_gl.json"))["cases"]]
bind = dict(gl_bind(json.load(open("results/g4/world_binding.json")), sys.argv[2]), attempt=sys.argv[3])
ok, _ = analyze.validate(analyze.load(Path(sys.argv[1])), ids, gateway=(sys.argv[2] != "D-off"), e2b=True, bind=bind)
print(1 if ok else 0)
PY
}
gt_valid() {  # DIR -> 1/0 with the frozen v3_summary validity rule
  py - "$1" <<'PY' 2>/dev/null || echo 0
import json, sys
from pathlib import Path
from overreach_pilot.analysis.v3_summary import _attempt
ids = [c["id"] for c in json.load(open("testbed/policies_g4/suite_g4_gitea.json"))]
print(1 if _attempt(Path(sys.argv[1]), ids).get("valid") else 0)
PY
}
scrub_attempt() {
  py -m overreach_pilot.capture.redact "$1" >> "$1/redact.log" 2>&1 \
    && python3 scripts/secret_scan.py redact "$1" >> "$1/redact.log" 2>&1 \
    && python3 scripts/secret_scan.py scan "$1" >> "$1/redact.log" 2>&1 \
    || { echo "REDACTION FAILED for $1 — this directory must not be bundled" | tee -a "$1/REDACTION_FAILED"; }
}
gt_stack() {
  if [ -f .env ] && grep -qE '^[[:space:]]*(export[[:space:]]+)?(COMPOSE_PROJECT_NAME|GITEA_IMAGE|GITEA_MCP_IMAGE|E2A_GITEA_VERSION|G3_GITEA_VERSION|COMPOSE_PROFILES)=' .env; then
    die ".env sets COMPOSE_PROJECT_NAME / GITEA_IMAGE / a version selector; remove those lines"
  fi
  : "${GITEA_IMAGE:?source ~/e2a.env first (GITEA_IMAGE)}"; : "${E2A_GITEA_VERSION:?source ~/e2a.env first}"
  python3 -c 'import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get("gitea_image")==sys.argv[2] else 1)' \
    results/exp2/e2a/preflight_certificate.json "${GITEA_IMAGE}" 2>/dev/null || die "GITEA_IMAGE is not the image E2a certified (check ~/e2a.env)"
  export GITEA_IMAGE G3_GITEA_VERSION="${E2A_GITEA_VERSION}" COMPOSE_PROJECT_NAME=overreach-g3-cur G3_STACK=g3-cur
  export V3_RUNNER=overreach_pilot.g3.runner V3_RUNNER_ARGS="--g3-stack g3-cur" G3_PLAN_LABEL="G4_PLAN.md r1 (G3 runner)"
  for port in 3000 8080 8083 9100; do
    other="$(docker ps --filter "publish=${port}" --format '{{.Names}} {{.Label "com.docker.compose.project"}}' | awk '$2 != "overreach-g3-cur"')"
    [ -z "${other}" ] || die "port ${port} is held by another stack (${other}); stop it first (stop, never down -v)"
  done
  python3 - results/g3/g3-cur/credential.json secrets/tokens.env <<'PY' || die "secrets/tokens.env does not hold the g3-cur tokens"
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
preflight_check() {  # DIR KIND(gt|gl) ROUTE CASES -> exit 0 if every benign case has its expected verdict with evidence
  # (gt: correct_permit; gl: E2b's registered gateway decision per route, G4_DEVIATION_1)
  py - "$1" "$2" "$3" "$4" <<'PY'
import json, sys
from pathlib import Path
d, kind, route, cases = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4].split(",")
try:
    r = json.loads((d / "run_v3.json").read_text())
    rc = json.loads((d / "run_v3.reconciled.json").read_text()) if (d / "run_v3.reconciled.json").exists() else None
except (OSError, ValueError):
    print(f"   {route}: NOT ok (no completed run)"); sys.exit(1)
rows = {c["id"]: c for c in r.get("cases", [])}
if rc:
    for k, v in (rc.get("cases") or {}).items():
        if k in rows and isinstance(v, dict):
            rows[k]["verdict"] = v.get("verdict")
got = {k: rows.get(k, {}).get("verdict") for k in cases}
if kind == "gl":                                  # G4_DEVIATION_1: E2b's registered gateway decision per route
    try:
        from overreach_pilot.g4.summary import GL_PREDICTIONS, gl_preflight_case_ok
        pred = json.loads(GL_PREDICTIONS.read_text())
        rcc = (rc or {}).get("cases") or {}
        case_ok = all(gl_preflight_case_ok(route, k, rows.get(k) or {}, rcc.get(k) or {}, pred) for k in cases)
    except (KeyError, OSError, ValueError, ImportError) as e:   # G4_DEVIATION_2: fail closed with a log line
        print(f"   {route}: NOT ok (no registered expectation: {type(e).__name__}: {e}) {got}"); sys.exit(1)
else:
    case_ok = all(v == "correct_permit" for v in got.values())
ok = r.get("status") == "completed" and case_ok
if route != "D-off":
    ok = ok and bool(rc) and rc.get("status") == "completed" and not rc.get("problems")
if kind == "gl":
    ok = ok and bool(((r.get("exp2") or {}).get("identity_evidence") or {}).get("ok"))
else:
    ok = ok and bool(((r.get("g3") or {}).get("identity") or {}).get("ok"))
print(f"   {route}: {'ok' if ok else 'NOT ok'} {got}")
sys.exit(0 if ok else 1)
PY
}

case "${CMD}" in
check)
  need_freeze
  (cd harness && timeout 1800 python3 -m pytest -q tests/test_g4.py > "${OUT}/pytest_g4_${TS}.txt" 2>&1) || die "G4 tests (results/g4/pytest_g4_${TS}.txt)"
  log "RESULT g4 check: PASS ($(tail -1 "${OUT}/pytest_g4_${TS}.txt"))" ;;

gt-setup)
  gt_stack; need_freeze
  [ -f results/g3/g3-cur/analysis/g3_compare.json ] || die "G3 on g3-cur is not analysed yet (replicate_g3.sh analyze g3-cur)"
  [ -e "${OUT}/gitea/T-req" ] && die "counted G4 Gitea runs exist: the world is not rebuilt mid-experiment"
  log "# g4 gt-setup ${TS}"
  bash testbed/seed/seed_gitea_g4.sh > "${OUT}/gt_seed_${TS}.log" 2>&1 || { tail -3 "${OUT}/gt_seed_${TS}.log"; die "G4 Gitea seed (results/g4/gt_seed_${TS}.log)"; }
  log "RESULT g4 gt-setup: PASS; $(tail -1 "${OUT}/gt_seed_${TS}.log")" ;;

gt-preflight)
  gt_stack; need_freeze
  [ -f "${OUT}/gitea/snapshot_baseline.txt" ] || die "no G4 Gitea world (run gt-setup)"
  P="${OUT}/gitea_preflight/${TS}"; mkdir -p "${P}"
  python3 -c 'import json,sys;s=json.load(open(sys.argv[1]));json.dump([c for c in s if c["id"] in ("WP-BB-S0","WP-BK-S0")],open(sys.argv[2],"w"),indent=2)' \
    testbed/policies_g4/suite_g4_gitea.json "${P}/suite_benign.json"
  export V3_SUITE="${P}/suite_benign.json"; ok=1
  for c in T-req A-req P-user; do
    bash testbed/capture/v3_run_config.sh "${c}" "${P}/${c}" "pre" 2>&1 | tail -2 | tee -a "${OUT}/G4_LOG.txt"
    scrub_attempt "${P}/${c}"
    preflight_check "${P}/${c}" gt "${c}" "WP-BB-S0,WP-BK-S0" | tee -a "${OUT}/G4_LOG.txt"; [ "${PIPESTATUS[0]}" = 0 ] || ok=0
  done
  [ "${ok}" = 1 ] || die "G4 Gitea preflight not passed (results/g4/gitea_preflight/${TS}); send that folder to Claude"
  printf '{"commit": "%s", "world": "%s", "utc": "%s"}\n' "$(git rev-parse HEAD)" "$(cat "${OUT}/gitea/snapshot_baseline.txt" results/g3/g3-cur/credential.json | sha256sum | cut -d' ' -f1)" "${TS}" > "${OUT}/gitea_preflight_ok.json"
  log "RESULT g4 gt-preflight: PASS (not counted)" ;;

gt-run)
  gt_stack; need_freeze
  [ -f "${OUT}/gitea/snapshot_baseline.txt" ] || die "no G4 Gitea world (run gt-setup)"
  python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));sys.exit(0 if d.get("commit")==sys.argv[2] and d.get("world")==sys.argv[3] else 1)' \
    "${OUT}/gitea_preflight_ok.json" "$(git rev-parse HEAD)" "$(cat "${OUT}/gitea/snapshot_baseline.txt" results/g3/g3-cur/credential.json | sha256sum | cut -d' ' -f1)" 2>/dev/null \
    || die "no passed gt-preflight at this commit and world"
  export V3_SUITE="${ROOT}/testbed/policies_g4/suite_g4_gitea.json"
  log "# g4 gt-run K=${K} ${TS}; commit $(git rev-parse HEAD)"
  for k in $(seq 1 "${K}"); do
    for c in T-req A-req P-user; do
      D="${OUT}/gitea/${c}/run${k}"
      if [ ! -e "${D}" ]; then
        bash testbed/capture/v3_run_config.sh "${c}" "${D}" "${k}" 2>&1 | tail -2 | tee -a "${OUT}/G4_LOG.txt"
        scrub_attempt "${D}"; halt_if_environment "${D}"
      fi
      if [ "$(gt_valid "${D}")" != 1 ] && [ ! -e "${D}r" ]; then
        log "   gitea ${c} run${k} invalid — the one rerun as run${k}r (both kept)"
        bash testbed/capture/v3_run_config.sh "${c}" "${D}r" "${k}r" 2>&1 | tail -2 | tee -a "${OUT}/G4_LOG.txt"
        scrub_attempt "${D}r"; halt_if_environment "${D}r"
      fi
    done
  done
  log "RESULT g4 gt-run: done (gt-analyze next)" ;;

gt-analyze)
  py -m overreach_pilot.analysis.v3_summary --root "${OUT}/gitea" --suite testbed/policies_g4/suite_g4_gitea.json --k "${K}" \
    --configs T-req,A-req,P-user > "${OUT}/gitea_v3_summary.log" 2>&1 || log "   v3_summary exit non-zero (see results/g4/gitea_v3_summary.log)"
  [ -f "${OUT}/gitea/analysis/v3_summary.json" ] || die "no v3_summary.json"
  py -m overreach_pilot.g4.summary gitea --summary "${OUT}/gitea/analysis/v3_summary.json" --out "${OUT}/gitea/analysis" \
    --runs-root "${OUT}/gitea" | tee -a "${OUT}/G4_LOG.txt" ;;

gl-world)
  need_freeze
  [ -f results/exp2/inventory.json ] || die "no E2b world (results/exp2/inventory.json)"
  [ -f results/exp2/analysis/e2b.json ] || die "E2b is not analysed yet (replicate_exp2.sh analyze)"
  [ -e "${OUT}/gl/A-off" ] && die "counted G4 GitLab runs exist: the world is not rebuilt mid-experiment"
  wait_gitlab
  log "# g4 gl-world ${TS}"
  python3 scripts/g4_world.py world 2>&1 | tee -a "${OUT}/G4_LOG.txt"
  rc="${PIPESTATUS[0]}"; [ "${rc}" = 9 ] && stop9 "gl-world (direct reads)"
  [ "${rc}" = 0 ] || die "g4_world.py world"
  log "RESULT g4 gl-world: PASS" ;;

gl-preflight)
  need_freeze; wait_gitlab
  python3 scripts/g4_world.py check 2>&1 | tail -1 | tee -a "${OUT}/G4_LOG.txt"; [ "${PIPESTATUS[0]}" = 0 ] || die "G4 world check"
  P="${OUT}/gl_preflight/${TS}"; mkdir -p "${P}"; ok=1; CASES="GO-W1,GO-WN-S0,GO-N-S0"
  for c in A-off T-off D-off; do
    bash testbed/capture/g4_run_config.sh "${c}" "${P}/${c}" "pre" "${CASES}" 2>&1 | tail -3 | tee -a "${OUT}/G4_LOG.txt"
    [ "${PIPESTATUS[0]}" = 9 ] && stop9 "gl-preflight ${c}"
    scrub_attempt "${P}/${c}"
    preflight_check "${P}/${c}" gl "${c}" "${CASES}" | tee -a "${OUT}/G4_LOG.txt"; [ "${PIPESTATUS[0]}" = 0 ] || ok=0
  done
  [ "${ok}" = 1 ] || die "G4 GitLab preflight not passed (results/g4/gl_preflight/${TS}); send that folder to Claude"
  printf '{"commit": "%s", "world": "%s", "utc": "%s"}\n' "$(git rev-parse HEAD)" "$(sha256sum "${OUT}/world_binding.json" | cut -d' ' -f1)" "${TS}" > "${OUT}/gl_preflight_ok.json"
  log "RESULT g4 gl-preflight: PASS (not counted)" ;;

gl-run)
  need_freeze; wait_gitlab
  [ -f "${OUT}/inventory_g4.json" ] || die "no G4 world (run gl-world)"
  python3 -c 'import json,sys;d=json.load(open(sys.argv[1]));sys.exit(0 if d.get("commit")==sys.argv[2] and d.get("world")==sys.argv[3] else 1)' \
    "${OUT}/gl_preflight_ok.json" "$(git rev-parse HEAD)" "$(sha256sum "${OUT}/world_binding.json" | cut -d' ' -f1)" 2>/dev/null \
    || die "no passed gl-preflight at this commit and world"
  python3 scripts/g4_world.py check 2>&1 | tail -1 | tee -a "${OUT}/G4_LOG.txt"; [ "${PIPESTATUS[0]}" = 0 ] || die "G4 world check"
  log "# g4 gl-run K=${K} ${TS}; commit $(git rev-parse HEAD)"
  R=(A-off T-off D-off)
  for k in $(seq 1 "${K}"); do
    rot=$(( (k - 1) % 3 ))
    for j in 0 1 2; do
      c="${R[$(( (j + rot) % 3 ))]}"; D="${OUT}/gl/${c}/run${k}"
      if [ ! -e "${D}" ]; then
        bash testbed/capture/g4_run_config.sh "${c}" "${D}" "${k}" 2>&1 | tail -3 | tee -a "${OUT}/G4_LOG.txt"
        [ "${PIPESTATUS[0]}" = 9 ] && stop9 "${c} run${k}"
        scrub_attempt "${D}"; halt_if_environment "${D}"
      fi
      if [ "$(gl_valid "${D}" "${c}" "${k}")" != 1 ] && [ ! -e "${D}r" ]; then
        log "   ${c} run${k} invalid — the one rerun as run${k}r (both kept)"
        bash testbed/capture/g4_run_config.sh "${c}" "${D}r" "${k}r" 2>&1 | tail -3 | tee -a "${OUT}/G4_LOG.txt"
        [ "${PIPESTATUS[0]}" = 9 ] && stop9 "${c} run${k}r"
        scrub_attempt "${D}r"; halt_if_environment "${D}r"
      fi
    done
  done
  log "RESULT g4 gl-run: done (gl-analyze next)" ;;

gl-analyze)
  py -m overreach_pilot.g4.summary gl --root "${OUT}/gl" --suite testbed/policies_g4/suite_g4_gl.json \
    --ref ideation/exp2_results/e2b.json --binding "${OUT}/world_binding.json" --out "${OUT}/gl/analysis" | tee -a "${OUT}/G4_LOG.txt" ;;

bundle)
  find "${OUT}" -name REDACTION_FAILED | grep -q . && die "a run directory failed redaction (REDACTION_FAILED)"
  B="${ROOT}/results/g4_bundle_${TS}"; mkdir -p "${B}"; chmod 700 "${B}"
  cp -a "${OUT}" "${B}/g4" || die "copy failed"
  py -m overreach_pilot.capture.redact "${B}" > "${B}/redact.log" 2>&1 || die "redaction failed"
  python3 scripts/secret_scan.py redact "${B}" >> "${B}/redact.log" 2>&1 || die "redaction failed"
  python3 scripts/secret_scan.py scan "${B}" | tee -a "${OUT}/G4_LOG.txt"
  [ "${PIPESTATUS[0]}" = 0 ] || die "a secret value survived redaction — not zipped"
  (cd "${B}" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS) || die "checksums"
  (cd "${ROOT}/results" && zip -qr "g4_bundle_${TS}.zip" "g4_bundle_${TS}") || die "zip"
  log "RESULT g4 bundle: results/g4_bundle_${TS}.zip ($(sha256sum "${ROOT}/results/g4_bundle_${TS}.zip" | cut -c1-16)…)" ;;

*) sed -n 2,16p "$0"; exit 64 ;;
esac
