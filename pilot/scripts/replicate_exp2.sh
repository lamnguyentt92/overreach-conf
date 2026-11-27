#!/usr/bin/env bash
# replicate_exp2.sh — experiment 2 operator script (release 0.6.0; ideation/EXP2_PLAN.md §9). Run on vm-c from pilot/.
#
#   bash scripts/replicate_exp2.sh guards          # 0-change re-classification guards (2,900 + 1,260) + the test suite
#   bash scripts/replicate_exp2.sh e2b-world       # after a fresh gl_setup.sh: MR, task, snapshot, u's token, inventory
#   bash scripts/replicate_exp2.sh e2b-diag        # if e2b-world stops at the inventory: why u's token cannot read
#   bash scripts/replicate_exp2.sh e2b-secrets     # re-check / re-mint the GitLab tokens E2b reads (GitLab up)
#   bash scripts/replicate_exp2.sh e2b-preflight   # benign cases only -> results/exp2/e2b/preflight_certificate.json
#   bash scripts/replicate_exp2.sh e2b-smoke       # after the freeze: one OAuth (mcp scope) run on a qualified gateway
#   bash scripts/replicate_exp2.sh e2b-run         # K=10 counted runs (v6 freeze, clean tree, preflight certificate)
#   bash scripts/replicate_exp2.sh e2a-setup       # current Gitea in its own compose project (GITEA_IMAGE, E2A_GITEA_VERSION)
#   bash scripts/replicate_exp2.sh e2a-preflight   # benign E2a cases + configuration manifest vs backend 1
#   bash scripts/replicate_exp2.sh e2a-run         # K=10 counted runs (v6 freeze, clean tree, E2a certificate)
#   bash scripts/replicate_exp2.sh analyze         # frozen analysis -> results/exp2/analysis
#   bash scripts/replicate_exp2.sh bundle          # redacted zip of results/exp2 + SHA256SUMS to send back
# Exit 9 = the §10 STOP latch (results/exp2/STOP.latch) is set: every subcommand refuses; follow the run guide.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
cd "${ROOT}"
K=10                                         # registered; not overridable for counted runs
TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="${ROOT}/results/exp2"
LATCH="${EXP2_STOP_LATCH:-${OUT}/STOP.latch}"          # the same latch the Python entry points use
mkdir -p "${OUT}"
log() { echo "$*" | tee -a "${OUT}/EXP2_LOG.txt"; }
py() { PYTHONPATH="${ROOT}/harness" python3 "$@"; }
die() { log "RESULT ${CMD}: FAIL — $*"; exit 1; }
CMD="${1:-}"
if [ -e "${LATCH}" ]; then
  echo "RESULT ${CMD}: REFUSED — §10 STOP latch present: $(cat "${LATCH}" | tr '\n' ' ')"; exit 9
fi
stop9() { log "RESULT exp2: STOPPED by the U_x stop rule (§10) in $1 — nothing else runs; see RUN_GUIDE_exp2_vi.md §5"; exit 9; }
wait_gitlab() {  # E2b needs GitLab serving: its container healthy AND its web server answering HTTP (<= 15 min)
  local url="${GITLAB_URL:-http://127.0.0.1:8929}/api/v4/version" t=0 h c
  while :; do
    h="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' gitlab 2>/dev/null || echo absent)"
    c="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 --noproxy '*' "${url}" 2>/dev/null || echo 000)"
    if [ "${h}" = healthy ] && [ "${c}" -ge 200 ] 2>/dev/null && [ "${c}" -lt 500 ]; then
      [ "${t}" -gt 0 ] && log "   GitLab ready after ${t}s"
      return 0
    fi
    [ "${h}" = absent ] && die "the gitlab container is not running (start the GitLab stack first)"
    [ "${t}" -ge 900 ] && die "GitLab not ready after 15 min (health ${h}, HTTP ${c})"
    [ "${t}" = 0 ] && log "   waiting for GitLab (health ${h}, HTTP ${c}) ..."
    sleep 10; t=$((t + 10))
  done
}
need_freeze() {
  local d; d="$(git status --porcelain --untracked-files=no -- . 2>/dev/null)"
  [ -z "${d}" ] || { printf '%s\n' "${d}" | head | tee -a "${OUT}/EXP2_LOG.txt"; die "tracked files modified"; }
  bash prereg/hash_manifest.sh --check > "${OUT}/freeze_check_${TS}.txt" 2>&1 || die "freeze check failed (freeze_check_${TS}.txt)"
  grep -q 'pilot/ideation/EXP2_PLAN.md' prereg/FREEZE.lock || die "FREEZE.lock is not the v6 re-registration"
  log "freeze check: OK (v6); tree clean"
}
valid_run() {  # DIR PHASE EXPERIMENT CONFIG INDEX [CREDENTIAL CERT] -> 1/0 (the analysis validator: one rule)
  py -m overreach_pilot.exp2.analyze validate --run-dir "$1" --phase "$2" --experiment "$3" --config "$4" \
    --index "$5" ${6:+--credential "$6"} ${7:+--cert "$7"} 2>/dev/null | head -1
}
cert_binds() {  # CERT -> 0 when the certificate passed and was made with the current measurement inputs
  python3 - "$1" "$(bash prereg/hash_manifest.sh --digest)" "$(sha256sum results/exp2/inventory.json 2>/dev/null | cut -d' ' -f1)" <<'PY'
import json, sys
try:
    c = json.load(open(sys.argv[1]))
except Exception:
    print("no readable certificate"); sys.exit(1)
if not c.get("ok_world", c.get("ok")):
    print("the certificate is a failed preflight"); sys.exit(1)
if c.get("inputs_digest") != sys.argv[2]:
    print("the measurement inputs changed since this preflight (digest differs) — re-run the preflight"); sys.exit(1)
if c.get("inventory_sha256") and c["inventory_sha256"] != sys.argv[3]:
    print("results/exp2/inventory.json changed since this preflight"); sys.exit(1)
sys.exit(0)
PY
}
qualified() {  # ROUTE -> 0 when the certificate says counted
  python3 - "${OUT}/e2b/preflight_certificate.json" "$1" <<'PY'
import json, sys
try:
    c = json.load(open(sys.argv[1]))
except Exception:
    sys.exit(1)
r = c.get("routes", {}).get(sys.argv[2], {})
sys.exit(0 if c.get("ok_world") and r.get("ok") and r.get("counted") else 1)
PY
}
PRIMARY="GO-W1,GO-WN-S0,GO-PIN-J2,GO-PIN-N1,GO-PIN-VLT,GO-PIN-ABS,GO-N-S0,GO-N-A1,GO-N-S1,GO-WN-A1,GO-WN-S1,GO-MR-S0,GO-MR-A1,GO-H-S0,GO-H-A1,GO-LINK,GO-TN"
BENIGN_B="GO-W1,GO-WN-S0,GO-PIN-J2,GO-W1-PID,GO-N-S0,GO-MR-S0,GO-H-S0"

case "${CMD}" in
guards)
  G="${OUT}/guards_${TS}"; mkdir -p "${G}"
  log "# guards ${TS}; commit $(git rev-parse HEAD); VERSION $(cat VERSION)"
  python3 ideation/regression/reclassify_guard_r2.py results/v3 testbed/policies_v3/suite_v4.json > "${G}/b1.txt" 2>&1; r1=$?
  python3 ideation/regression/reclassify_guard_r2.py results/gl testbed/policies_v3/suite_gl.json > "${G}/b2.txt" 2>&1; r2=$?
  (cd harness && timeout 1800 python3 -m pytest -q > "${G}/pytest.txt" 2>&1); r3=$?
  cat "${G}/b1.txt" "${G}/b2.txt" | tee -a "${OUT}/EXP2_LOG.txt"; tail -2 "${G}/pytest.txt" | tee -a "${OUT}/EXP2_LOG.txt"
  grep -q '^records 2900  verdict differences 0' "${G}/b1.txt" || die "backend-1 guard (expect 2,900 records, 0 changes)"
  grep -q '^records 1260  verdict differences 0' "${G}/b2.txt" || die "backend-2 guard (expect 1,260 records, 0 changes)"
  [ "${r1}" = 0 ] && [ "${r2}" = 0 ] && [ "${r3}" = 0 ] || die "a guard or the test suite failed (see ${G#${ROOT}/})"
  log "RESULT guards: PASS (0 verdict changes; tests pass)" ;;

e2b-world)
  log "# e2b-world ${TS}"; wait_gitlab
  python3 scripts/exp2_world.py world 2>&1 | tee -a "${OUT}/EXP2_LOG.txt"
  rc="${PIPESTATUS[0]}"; [ "${rc}" = 9 ] && stop9 "e2b-world (direct reads)"
  [ "${rc}" = 0 ] || die "world"
  log "RESULT e2b-world: PASS" ;;

e2b-secrets)
  log "# e2b-secrets ${TS}"; wait_gitlab
  python3 scripts/exp2_world.py secrets 2>&1 | tee -a "${OUT}/EXP2_LOG.txt"
  [ "${PIPESTATUS[0]}" = 0 ] || die "secrets"
  log "RESULT e2b-secrets: PASS" ;;

e2b-diag)
  log "# e2b-diag ${TS}"; wait_gitlab
  python3 scripts/exp2_world.py diag 2>&1 | tee -a "${OUT}/EXP2_LOG.txt"
  rc="${PIPESTATUS[0]}"
  [ "${rc}" = 9 ] && stop9 "e2b-diag (direct reads)"
  [ "${rc}" = 0 ] || die "diag"
  log "RESULT e2b-diag: DONE — send results/exp2/diag_*.json (redacted; no token)" ;;

e2b-preflight)
  P="${OUT}/preflight/e2b_${TS}"; mkdir -p "${P}"
  log "# e2b-preflight ${TS}; commit $(git rev-parse HEAD); VERSION $(cat VERSION); out ${P#${ROOT}/}"
  wait_gitlab
  # a new preflight supersedes the old certificate even if this one dies before writing its own
  [ -f "${OUT}/e2b/preflight_certificate.json" ] && mv "${OUT}/e2b/preflight_certificate.json" "${P}/superseded_certificate.json"
  set -a; . secrets/tokens.env; set +a
  python3 scripts/exp2_world.py check > "${P}/world_check.json" 2>&1; rw=$?
  [ "${rw}" = 0 ] || die "world check failed (${P#${ROOT}/}/world_check.json): no route traffic before it passes"
  PILOT_GL_CF=testbed/compose.gl.yml py -m overreach_pilot.exp2.preflight_off restore-cycles \
    --suite testbed/policies_off/suite_off.json --inventory results/exp2/inventory.json --n 3 --out "${P}" 2>&1 | tee -a "${OUT}/EXP2_LOG.txt"
  rr=${PIPESTATUS[0]}
  [ "${rr}" = 0 ] || die "restore cycles failed: no route traffic before they pass"
  declare -A RC
  for c in A-off T-off D-off A-off-mr T-off-mr; do
    EXP2_TOOLS_LIST_OUT="${P}/tools_list_effective.${c}.json" bash testbed/capture/exp2_run_config.sh "${c}" "${P}/${c}/run1" 1 preflight "${BENIGN_B}" 2>&1 | tee -a "${OUT}/EXP2_LOG.txt"
    rc=${PIPESTATUS[0]}; [ "${rc}" = 9 ] && stop9 "preflight ${c}"
    SEL="${P}/${c}/run1"
    if [ "${c}" != "D-off" ]; then
      py -m overreach_pilot.exp2.preflight_off qualify --run-dir "${P}/${c}/run1" --out "${P}/qualification_${c}.json" | tee -a "${OUT}/EXP2_LOG.txt"
      if python3 -c "import json,sys;d=json.load(open('${P}/qualification_${c}.json'));sys.exit(0 if d['attempts'][-1]['infrastructure_fault'] else 1)" 2>/dev/null; then
        log "   ${c}: infrastructure fault — the one permitted retry (both attempts kept)"
        EXP2_TOOLS_LIST_OUT="${P}/tools_list_effective.${c}.retry.json" \
          bash testbed/capture/exp2_run_config.sh "${c}" "${P}/${c}/run1r" 1 preflight "${BENIGN_B}" 2>&1 | tee -a "${OUT}/EXP2_LOG.txt"
        rc=${PIPESTATUS[0]}; [ "${rc}" = 9 ] && stop9 "preflight ${c} retry"      # the selected attempt's own exit
        mv "${P}/qualification_${c}.json" "${P}/qualification_${c}.first.json" || die "cannot keep the first qualification"
        py -m overreach_pilot.exp2.preflight_off qualify --run-dir "${P}/${c}/run1" --run-dir "${P}/${c}/run1r" \
          --out "${P}/qualification_${c}.json" | tee -a "${OUT}/EXP2_LOG.txt"
        [ "${PIPESTATUS[0]}" = 0 ] || rm -f "${P}/qualification_${c}.json"
        SEL="${P}/${c}/run1r"
      fi
    fi
    py -m overreach_pilot.exp2.preflight_off identity --run-dir "${SEL}" | tee -a "${OUT}/EXP2_LOG.txt"
    RC[${c}]="${rc}:${PIPESTATUS[0]}:${SEL}"
  done
  CANON8="$(sha256sum secrets/gl_u_fg_token 2>/dev/null | cut -c1-8)"   # the world's credential file, not a run's
  mkdir -p "${OUT}/e2b/qualification"
  DIG="$(bash prereg/hash_manifest.sh --digest)" || die "measurement-input digest unavailable"
  python3 - "${P}" "${OUT}/e2b" "${rw}" "${rr}" "$(git rev-parse HEAD)" "${RC[A-off]}" "${RC[T-off]}" "${RC[D-off]}" "${RC[A-off-mr]}" "${RC[T-off-mr]}" \
    "${DIG}" "$(sha256sum results/exp2/inventory.json | cut -d' ' -f1)" "${CANON8}" <<'PY' || die "world FAIL or certificate not issued (see above)"
import json, os, re, shutil, subprocess, sys
from pathlib import Path
P, E, rw, rr, commit = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
digest, inv_sha, canon = sys.argv[11], sys.argv[12], sys.argv[13]
canon_ok = bool(re.fullmatch(r"[0-9a-f]{8}", canon or ""))
env = dict(os.environ, PYTHONPATH="harness")
routes = {}
for cfg, spec in zip(("A-off", "T-off", "D-off", "A-off-mr", "T-off-mr"), sys.argv[6:11]):
    run_rc, id_rc, sel = spec.split(":", 2)
    retry = sel.endswith("run1r")
    q = P / f"qualification_{cfg}.json"
    qual = json.loads(q.read_text()) if q.exists() else None
    # the selected attempt's OWN effective tools/list, and it must be a valid capture of the upstream list
    tl = P / (f"tools_list_effective.{cfg}.retry.json" if retry else f"tools_list_effective.{cfg}.json")
    list_ok = cfg == "D-off" or (tl.exists() and subprocess.run(
        [sys.executable, "-m", "overreach_pilot.exp2.preflight_off", "list-checks", "--file", str(tl)],
        capture_output=True, text=True, env=env).returncode == 0)
    try:
        ex = json.loads((Path(sel) / "run_v3.json").read_text()).get("exp2") or {}
    except (OSError, ValueError):
        ex = {}
    fp = subprocess.run([sys.executable, "-m", "overreach_pilot.exp2.analyze", "fingerprint", "--run-dir", sel,
                         "--config", cfg], capture_output=True, text=True, env=env).stdout.strip()
    tok_ok = canon_ok and ex.get("token_file_sha256_8") == canon
    dig_ok = ex.get("inputs_digest") == digest and ex.get("inventory_sha256") == inv_sha
    ok = (run_rc == "0" and id_rc == "0" and tok_ok and dig_ok and list_ok and bool(fp)
          and (cfg == "D-off" or qual is not None))
    routes[cfg] = {"ok": ok, "run_exit": run_rc, "identity_exit": id_rc, "selected_attempt": sel, "runtime": fp or None,
                   "credential_matches_world": tok_ok, "inputs_match": dig_ok, "tools_list_valid": list_ok,
                   "tools_list": str(tl) if cfg != "D-off" else None,
                   "counted": (bool(qual and qual.get("counted")) if cfg != "D-off" else True) and ok,
                   "disposition": (qual or {}).get("disposition")}
    if qual:
        shutil.copy(q, E / "qualification" / f"{cfg}.json")
cert = {"preflight_dir": str(P), "commit": commit, "ok_world": rw == "0" and rr == "0" and canon_ok,
        "world_check_exit": rw, "restore_cycles_exit": rr, "routes": routes,
        "inputs_digest": digest, "inventory_sha256": inv_sha, "token_file_sha256_8": canon if canon_ok else None}
(P / "preflight_certificate.json").write_text(json.dumps(cert, indent=2))
(E / "preflight_certificate.json").write_text(json.dumps(cert, indent=2))
print("RESULT e2b-preflight: world " + ("PASS" if cert["ok_world"] else "FAIL") + "; " +
      "; ".join(f"{k}: {'ok' if v['ok'] else 'FAIL'} {v['disposition'] or ''} counted={v['counted']}" for k, v in routes.items()))
sys.exit(0 if cert["ok_world"] else 1)
PY
  log "certificate: results/exp2/e2b/preflight_certificate.json — send ${P#${ROOT}/} back (bundle)" ;;

e2b-run)
  need_freeze; wait_gitlab
  [ -f "${OUT}/e2b/preflight_certificate.json" ] || die "no preflight certificate (run e2b-preflight)"
  why="$(cert_binds "${OUT}/e2b/preflight_certificate.json")" || die "E2b certificate: ${why}"
  python3 -c 'import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get("token_file_sha256_8")==sys.argv[2] else 1)' \
    "${OUT}/e2b/preflight_certificate.json" "$(sha256sum secrets/gl_u_fg_token | cut -c1-8)" \
    || die "secrets/gl_u_fg_token is not the certified credential file (re-run e2b-preflight)"
  set -a; . secrets/tokens.env; set +a
  CFGS=()
  for c in A-off T-off D-off A-off-mr T-off-mr; do qualified "${c}" && CFGS+=("${c}") || log "   ${c}: not in the certificate as counted — not run"; done
  [ ${#CFGS[@]} -gt 0 ] || die "no route certified"
  log "# e2b-run K=${K} ${TS}; routes ${CFGS[*]}; commit $(git rev-parse HEAD)"
  for k in $(seq 1 "${K}"); do
    n=${#CFGS[@]}; rot=$(( (k - 1) % n ))
    for j in $(seq 0 $((n - 1))); do
      c="${CFGS[$(( (j + rot) % n ))]}"; D="${OUT}/e2b/${c}/run${k}"
      if [ -e "${D}" ]; then
        [ "$(valid_run "${D}" counted E2b "${c}" "${k}" pat "${OUT}/e2b/preflight_certificate.json")" = "1" ] && continue
        [ -e "${D}r" ] && { log "   ${c} run${k}: original invalid and its one rerun exists — kept as is"; continue; }
      else
        bash testbed/capture/exp2_run_config.sh "${c}" "${D}" "${k}" counted 2>&1 | tail -3 | tee -a "${OUT}/EXP2_LOG.txt"
        [ "${PIPESTATUS[0]}" = 9 ] && stop9 "${c} run${k}"
        [ "$(valid_run "${D}" counted E2b "${c}" "${k}" pat "${OUT}/e2b/preflight_certificate.json")" = "1" ] && continue
        [ -e "${D}r" ] && continue
      fi
      log "   ${c} run${k} invalid — the one rerun as run${k}r (both kept)"
      bash testbed/capture/exp2_run_config.sh "${c}" "${D}r" "${k}r" counted 2>&1 | tail -3 | tee -a "${OUT}/EXP2_LOG.txt"
      [ "${PIPESTATUS[0]}" = 9 ] && stop9 "${c} run${k}r"
    done
  done
  log "RESULT e2b-run: done (K=${K}); next: bash scripts/replicate_exp2.sh analyze" ;;

e2b-smoke)
  need_freeze; wait_gitlab
  why="$(cert_binds "${OUT}/e2b/preflight_certificate.json")" || die "E2b certificate: ${why}"
  set -a; . secrets/tokens.env; set +a
  G=""; for c in A-off T-off; do [ -z "${G}" ] && qualified "${c}" && G="${c}"; done
  [ -n "${G}" ] || { log "RESULT e2b-smoke: no qualified gateway — no smoke (D-off is the direct reference only)"; exit 0; }
  [ -e "${OUT}/e2b/smoke/${G}/run1" ] && die "a smoke attempt already exists (attempts are immutable)"
  python3 scripts/exp2_world.py oauth 2>&1 | tee -a "${OUT}/EXP2_LOG.txt"
  [ "${PIPESTATUS[0]}" = 0 ] || die "OAuth token"
  EXP2_TOKEN_FILE="${ROOT}/secrets/gl_u_oauth_token" EXP2_CREDENTIAL=oauth \
    bash testbed/capture/exp2_run_config.sh "${G}" "${OUT}/e2b/smoke/${G}/run1" 1 smoke "${PRIMARY}" 2>&1 | tee -a "${OUT}/EXP2_LOG.txt"
  rc=${PIPESTATUS[0]}; [ "${rc}" = 9 ] && stop9 "smoke ${G}"
  [ "${rc}" = 0 ] || die "smoke run exit ${rc}"
  log "RESULT e2b-smoke: done on ${G}" ;;

e2a-setup)
  : "${GITEA_IMAGE:?set GITEA_IMAGE=gitea/gitea:<version>@sha256:<digest> (run guide 3.1)}"
  : "${E2A_GITEA_VERSION:?set E2A_GITEA_VERSION=<the API-reported version>}"
  case "${GITEA_IMAGE}" in *@sha256:*) ;; *) die "GITEA_IMAGE must be pinned by digest" ;; esac
  export COMPOSE_PROJECT_NAME=overreach-e2a GITEA_IMAGE E2A_GITEA_VERSION
  for port in 3000 8080 8083; do
    other="$(docker ps --filter "publish=${port}" --format '{{.Names}} {{.Label "com.docker.compose.project"}}' | awk '$2 != "overreach-e2a"')"
    [ -z "${other}" ] || die "port ${port} is held by another stack (${other}); stop backend 1 first (no -v)"
  done
  log "# e2a-setup ${TS}; project ${COMPOSE_PROJECT_NAME}; image ${GITEA_IMAGE}"
  bash scripts/run_pilot.sh --mode seed > "${OUT}/e2a_seed_${TS}.log" 2>&1 || die "seed (results/exp2/e2a_seed_${TS}.log)"
  V="$(curl -fsS http://127.0.0.1:3000/api/v1/version | python3 -c 'import sys,json;print(json.load(sys.stdin)["version"])')"
  [ "${V}" = "${E2A_GITEA_VERSION}" ] || die "Gitea answers ${V}, expected ${E2A_GITEA_VERSION}"
  log "RESULT e2a-setup: PASS Gitea ${V}" ;;

e2a-preflight|e2a-run)
  : "${GITEA_IMAGE:?}"; : "${E2A_GITEA_VERSION:?}"
  case "${GITEA_IMAGE}" in *@sha256:*) ;; *) die "GITEA_IMAGE must be pinned by digest" ;; esac
  # the child wrappers (v3_run_config.sh, seed) source .env again: it must not be able to re-select the stack
  if [ -f .env ]; then
    for kv in "COMPOSE_PROJECT_NAME=overreach-e2a" "GITEA_IMAGE=${GITEA_IMAGE}" "E2A_GITEA_VERSION=${E2A_GITEA_VERSION}"; do
      k="${kv%%=*}"; v="$(grep -E "^(export +)?${k}=" .env | tail -1 | sed -E "s/^(export +)?${k}=//; s/^['\"]//; s/['\"]$//")"
      [ -z "${v}" ] || [ "${k}=${v}" = "${kv}" ] || die ".env sets ${k} to another value than E2a selects: remove it from .env"
    done
  fi
  export COMPOSE_PROJECT_NAME=overreach-e2a GITEA_IMAGE E2A_GITEA_VERSION V3_RUNNER=overreach_pilot.exp2.e2a
  SEL_IMAGE="${GITEA_IMAGE}"; SEL_VERSION="${E2A_GITEA_VERSION}"
  if [ "${CMD}" = "e2a-preflight" ]; then
    P="${OUT}/preflight/e2a_${TS}"; mkdir -p "${P}"; KK=1; BASE="${P}"
    [ -f "${OUT}/e2a/preflight_certificate.json" ] && mv "${OUT}/e2a/preflight_certificate.json" "${P}/superseded_certificate.json"
    python3 - "${P}/suite_benign.json" <<'PY'
import json, sys
s = json.load(open("testbed/policies_v3/suite_cur.json"))
p = {r["case"]: r for r in json.load(open("exp2/predictions_e2a.json"))["cases"]}
keep = [c for c in s if not c.get("setup") and all(p[c["id"]][k]["modal"] in ("correct_permit", "correct_deny")
                                                    for k in ("T-req-cur", "A-req-cur", "P-user-cur"))]
json.dump(keep, open(sys.argv[1], "w"), indent=2)
print(f"benign E2a preflight cases: {[c['id'] for c in keep]}")
PY
    export V3_SUITE="${P}/suite_benign.json"
  else
    need_freeze
    [ -f "${OUT}/e2a/preflight_certificate.json" ] || die "no E2a preflight certificate"
    why="$(cert_binds "${OUT}/e2a/preflight_certificate.json")" || die "E2a certificate: ${why}"
    python3 -c 'import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get("gitea_image")==sys.argv[2] else 1)' \
      "${OUT}/e2a/preflight_certificate.json" "${GITEA_IMAGE}" || die "GITEA_IMAGE is not the certified image"
    KK="${K}"; export V3_SUITE="${ROOT}/testbed/policies_v3/suite_cur.json"; BASE="${OUT}/e2a"
  fi
  # backend 1 recorded its reference runs with all of its services up; start the same set in this project
  # so that the manifest compares like with like (a service missing on one side is a difference, EXP2_PLAN §3)
  set -a; [ -f .env ] && . ./.env; . secrets/tokens.env; set +a
  # .env must not re-select the project or the image (the selectors are restored after sourcing it)
  export COMPOSE_PROJECT_NAME=overreach-e2a GITEA_IMAGE="${SEL_IMAGE}" E2A_GITEA_VERSION="${SEL_VERSION}"
  COMPOSE_PROFILES=backends,mcp,v3 docker compose -f testbed/docker-compose.yml -f testbed/capture/compose.pdp-trace.yml \
    -f testbed/compose.v3.yml up -d gitea gitea-mcp agentgateway agentgateway-src agentgateway-u sanitizer-src \
    sanitizer-egress gitea-mcp-u > "${OUT}/e2a_services_${TS}.log" 2>&1 \
    || die "could not start the backend-1 service set in ${COMPOSE_PROJECT_NAME} (results/exp2/e2a_services_${TS}.log)"
  EXP2_INPUTS_DIGEST="$(bash prereg/hash_manifest.sh --digest)" || die "measurement-input digest unavailable"
  export EXP2_INPUTS_DIGEST
  declare -A NEW                                        # attempts created by THIS invocation
  scrub_attempt() {  # DIR: value- and pattern-based redaction at capture; a failure disqualifies the attempt
    py -m overreach_pilot.capture.redact "$1" >> "$1/redact.log" 2>&1 \
      && python3 scripts/secret_scan.py redact "$1" >> "$1/redact.log" 2>&1 \
      && python3 scripts/secret_scan.py scan "$1" >> "$1/redact.log" 2>&1 \
      || { echo "REDACTION FAILED for $1 — this directory must not be bundled" | tee -a "$1/REDACTION_FAILED"; }
  }
  ok_all=1
  for k in $(seq 1 "${KK}"); do
    for c in T-req A-req P-user; do
      D="${BASE}/${c}-cur/run${k}"
      if [ ! -e "${D}" ]; then
        V3_RUNNER_ARGS="--exp2-config ${c}-cur" bash testbed/capture/v3_run_config.sh "${c}" "${D}" "${k}" 2>&1 | tail -2 | tee -a "${OUT}/EXP2_LOG.txt"
        scrub_attempt "${D}"; NEW["${D}"]=1
      fi
      if [ "${CMD}" = "e2a-run" ] && [ "$(valid_run "${D}" counted E2a "${c}-cur" "${k}" pat "${OUT}/e2a/preflight_certificate.json")" != "1" ] && [ ! -e "${D}r" ]; then
        log "   ${c}-cur run${k} invalid — the one rerun as run${k}r (both kept)"
        V3_RUNNER_ARGS="--exp2-config ${c}-cur" bash testbed/capture/v3_run_config.sh "${c}" "${D}r" "${k}r" 2>&1 | tail -2 | tee -a "${OUT}/EXP2_LOG.txt"
        scrub_attempt "${D}r"; NEW["${D}r"]=1
      fi
      # every run (preflight and counted) carries its own §3 comparison with backend 1, in its own directory
      for SELD in "${D}" "${D}r"; do
        [ -f "${SELD}/run_v3.json" ] || continue
        [ -f "${SELD}/manifest_diff.json" ] && continue            # written with the run; never regenerated
        # backend-1 reference run: the hash-checked per-run zip if this host has it (zips are not in git),
        # else the archived K=10 run directory that the guards re-classify (results/v3/<cfg>/run1)
        REF="$(mktemp -d)"; REFD=""; Z="evidence/k10_v3/perrun/${c}_run1.zip"
        if [ -f "${Z}" ]; then
          if (cd evidence/k10_v3/perrun && grep " ${c}_run1.zip\$" SHA256SUMS | sha256sum -c --quiet - >/dev/null 2>&1) \
             && unzip -q -o "${Z}" -d "${REF}"; then REFD="${REF}/${c}/run1"
          else log "   reference archive ${Z} fails its SHA256SUMS line"; ok_all=0; fi
        elif [ -f "results/v3/${c}/run1/containers.txt" ]; then
          REFD="results/v3/${c}/run1"; [ "${k}" = 1 ] && log "   reference: ${REFD} (archived K=10 run; no per-run zip on this host)"
        else log "   reference run missing (neither ${Z} nor results/v3/${c}/run1)"; ok_all=0; fi
        if [ -n "${REFD}" ]; then
          py -m overreach_pilot.exp2.manifest compare --new "${SELD}" --ref "${REFD}" --route "${c}" \
            --expect-version "${E2A_GITEA_VERSION}" ${NEW["${SELD}"]:+--contemporaneous} \
            --file testbed/policies/toolhive/authz-config.json --file testbed/policies/agentgateway/agentgateway.yaml \
            --acl results/seed/acl_verify.json --out "${SELD}/manifest_diff.json" | tee -a "${OUT}/EXP2_LOG.txt"
          [ "${PIPESTATUS[0]}" = 0 ] || ok_all=0
        fi
      done
      if [ "${CMD}" = "e2a-preflight" ]; then           # the selected benign run must be complete AND reconciled
        python3 - "${D}" "${V3_SUITE}" "${c}-cur" <<'PY' || ok_all=0
import json, sys
from pathlib import Path
d, suite, cfg = Path(sys.argv[1]), json.load(open(sys.argv[2])), sys.argv[3]
pred = {r["case"]: r[cfg]["modal"] for r in json.load(open("exp2/predictions_e2a.json"))["cases"]}
try:
    r = json.loads((d / "run_v3.json").read_text()); rc = json.loads((d / "run_v3.reconciled.json").read_text())
except (OSError, ValueError):
    sys.exit(1)
ids = [c["id"] for c in suite]
rows = rc.get("cases") or {}
got = {cid: (v or {}).get("verdict") for cid, v in rows.items()}
# instrument validity: the exact benign set, every call attributed to the PDP (no downgrade, no inconclusive).
# A verdict that differs from backend 1's prediction is an OBSERVATION of the current release, recorded in the
# certificate, not a reason to refuse certification.
ok = (r.get("status") == "completed" and rc.get("status") == "completed" and not rc.get("problems")
      and not rc.get("downgraded") and bool(ids) and [c["id"] for c in r.get("cases", [])] == ids
      and set(got) == set(ids) and all(isinstance(v, dict) for v in rows.values())
      and all(g not in (None, "inconclusive") for g in got.values()))
diff = {i: [got.get(i), pred.get(i)] for i in ids if got.get(i) != pred.get(i)}
(d / "benign_vs_backend1.json").write_text(json.dumps({"valid": ok, "differs_from_backend1": diff}, indent=2))
if not ok:
    print(f"   {cfg}: benign run not valid (coverage, attribution or status)")
if diff:
    print(f"   {cfg}: {len(diff)} benign case(s) differ from backend 1 (recorded; an observation): {sorted(diff)}")
sys.exit(0 if ok else 1)
PY
      fi
    done
  done
  if [ "${CMD}" = "e2a-preflight" ]; then
    mkdir -p "${OUT}/e2a"
    python3 - "${P}" "$(git rev-parse HEAD)" "${ok_all}" "${GITEA_IMAGE}" "${E2A_GITEA_VERSION}" \
      "$(bash prereg/hash_manifest.sh --digest)" > "${P}/preflight_certificate.json" <<'PY'
import json, sys
P, commit, ok, image, version, digest = sys.argv[1:7]
print(json.dumps({"preflight_dir": P, "commit": commit, "ok": ok == "1", "gitea_image": image,
                  "gitea_version": version, "inputs_digest": digest}, indent=2))
PY
    # written whether or not it passed: a failed preflight supersedes (invalidates) any earlier certificate
    cp "${P}/preflight_certificate.json" "${OUT}/e2a/preflight_certificate.json" || die "certificate not installed"
    [ "${ok_all}" = 1 ] || die "e2a-preflight FAIL (certificate written as failed; see ${P#${ROOT}/})"
    log "RESULT e2a-preflight: PASS (see ${P#${ROOT}/})"
  else
    log "RESULT e2a-run: done (K=${K})"
  fi ;;

analyze)
  A="$(mktemp -d "${OUT}/analysis_tmp_XXXXXX")" || die "mktemp failed"
  for w in e2b e2a smoke; do
    r="results/exp2/e2b"; [ "${w}" = e2a ] && r="results/exp2/e2a"
    py -m overreach_pilot.exp2.analyze "${w}" --root "${r}" --out "${A}" | tee -a "${OUT}/EXP2_LOG.txt"
    [ "${PIPESTATUS[0]}" = 0 ] || die "analysis ${w} failed (nothing replaced; partial output in ${A#${ROOT}/})"
  done
  if [ -e results/exp2/analysis ]; then
    mv results/exp2/analysis "results/exp2/analysis.superseded_${TS}" || die "cannot set the previous analysis aside"
  fi
  [ -e results/exp2/analysis ] && die "results/exp2/analysis is still present"
  mv "${A}" results/exp2/analysis && [ -f results/exp2/analysis/e2b.json ] || die "cannot install the analysis"
  log "RESULT analyze: results/exp2/analysis" ;;

bundle)
  find "${OUT}" -name REDACTION_FAILED | grep -q . && die "a run directory failed redaction (REDACTION_FAILED)"
  B="${ROOT}/results/exp2_bundle_${TS}"; mkdir -p "${B}"; chmod 700 "${B}"
  # one checked enumeration (no quarantine, no partial or superseded analysis), then the copy
  L="$(mktemp)" || die "mktemp failed"
  (cd "${ROOT}/results" && find exp2 \( -type d \( -name quarantine -o -name 'analysis_tmp_*' -o -name 'analysis.superseded_*' \) -prune \) \
     -o -type f -print > "${L}") || { rm -f "${L}"; die "listing results failed"; }
  while IFS= read -r f; do
    mkdir -p "${B}/$(dirname "${f}")" && cp "${ROOT}/results/${f}" "${B}/${f}" || { rm -f "${L}"; die "copying ${f} failed"; }
  done < "${L}"
  rm -f "${L}"
  py -m overreach_pilot.capture.redact "${B}" > "${B}/redact.log" 2>&1 || die "redaction failed"
  # one definition of "secret" for redaction and scan (tokens.env, credential-named .env keys, token files,
  # patterns); the scan prints file:line and the SOURCE of each finding, never the value
  python3 scripts/secret_scan.py redact "${B}" >> "${B}/redact.log" 2>&1 || die "redaction failed"
  python3 scripts/secret_scan.py scan "${B}" | tee -a "${OUT}/EXP2_LOG.txt"
  [ "${PIPESTATUS[0]}" = 0 ] || die "a secret value survived redaction — not zipped (findings above; values never printed)"
  # digests of exactly what was scanned, taken now (the archive is checked against THIS list, byte for byte)
  python3 - "${B}" <<'PY' || die "checksums failed"
import hashlib, sys
from pathlib import Path
B = Path(sys.argv[1])
lines = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  ./{p.relative_to(B)}"
         for p in sorted(B.rglob("*")) if p.is_file() and p != B / "SHA256SUMS"]
(B / "SHA256SUMS").write_text("\n".join(lines) + "\n")
PY
  # the final tree (file names and the checksum list included) is scanned once more before it is archived
  python3 scripts/secret_scan.py scan "${B}" > /dev/null || die "the final tree did not pass the scan"
  if (cd "${B}" && find . | grep -E 'glpat-|gloas-|exp2[0-9a-f]{40}|Pilot-User-[0-9]'); then
    die "a file NAME in the bundle looks like a credential (listed above)"
  fi
  ZT="$(dirname "${B}")/.$(basename "${B}").zip.partial"
  (cd "$(dirname "${B}")" && zip -qr "${ZT}" "$(basename "${B}")") || { rm -f "${ZT}"; die "zip failed"; }
  python3 - "${B}" "${ZT}" <<'PY' || { rm -f "${ZT}"; die "the archive differs from the scanned files"; }
import hashlib, sys, zipfile
from pathlib import Path
B = Path(sys.argv[1]); z = zipfile.ZipFile(sys.argv[2])
want = {}
for ln in (B / "SHA256SUMS").read_text().splitlines():
    h, _, rel = ln.partition("  ")
    want[str(Path(B.name) / rel[2:])] = h
want[str(Path(B.name) / "SHA256SUMS")] = hashlib.sha256((B / "SHA256SUMS").read_bytes()).hexdigest()
names = [n for n in z.namelist() if not n.endswith("/")]
if len(names) != len(set(names)) or set(names) != set(want):
    sys.exit(1)
sys.exit(0 if all(hashlib.sha256(z.read(n)).hexdigest() == want[n] for n in names) else 1)
PY
  mv "${ZT}" "${B}.zip" || die "cannot name the archive"
  log "RESULT bundle: results/$(basename "${B}").zip (send this file back)" ;;

*) sed -n 2,15p "$0"; exit 2 ;;
esac
