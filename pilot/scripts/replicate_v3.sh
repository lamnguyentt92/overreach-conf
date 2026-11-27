#!/usr/bin/env bash
# replicate_v3.sh — main run v3 (plan: ideation/MAIN_RUN_PLAN_v3.md). K runs of every configuration
# from the same verified seed snapshot, order rotated per run; per-run PDP decision logs, raw
# responses, sanitizer pre-filter logs, provenance. Then reconciliation, the witness-pair, summary and
# task-necessity analyses.
#
#   bash scripts/replicate_v3.sh            # K=10, all configurations + Nextcloud
#   K=1 NO_NC=1 bash scripts/replicate_v3.sh   # smoke check before the campaign
# Output: results/v3/<config>/run<k>[r]/ ; results/v3/V3_SUMMARY.txt ; results/v3/analysis/*
#
# v3 design review (R13, R16, R28): refuses a dirty tree, an unfrozen input or an earlier results/v3
# (moved aside, never overwritten); every configuration run is checked (exit status, a fresh
# run_v3.json with status completed, PDP reconciliation, ≤ 10 % INCONCLUSIVE); an invalid run is
# re-run ONCE as run<k>r and both are kept; the summary decides which attempt is primary and fails
# loudly on gaps. A failed version capture stops the campaign.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
cd "${ROOT}"
K="${K:-10}"
OUT="${ROOT}/results/v3"
if [ -d "${OUT}" ] && [ -n "$(ls -A "${OUT}" 2>/dev/null)" ]; then
  mv "${OUT}" "${OUT}.prev-$(date -u +%Y%m%dT%H%M%SZ)"
fi
mkdir -p "${OUT}"
SUMMARY="${OUT}/V3_SUMMARY.txt"; : > "${SUMMARY}"
CONFIGS=(T-req A-req A-egress S-sanitize P-user)
NC_MODES=(nc-witness-toolhive nc-witness-agentgateway)
[ -n "${NO_NC:-}" ] && NC_MODES=()
SUITE="testbed/policies_v3/suite_v4.json"
AGW_POL="testbed/policies/agentgateway/agentgateway.yaml"
log(){ echo "$*" | tee -a "${SUMMARY}"; }
DC=(docker compose -f testbed/docker-compose.yml -f testbed/capture/compose.pdp-trace.yml -f testbed/compose.v3.yml)

log "# OverReach main run v3 — K=${K} ($(date -u +%FT%TZ)); commit $(git rev-parse HEAD 2>/dev/null); VERSION $(cat VERSION)"
log "# configs: ${CONFIGS[*]} ${NC_MODES[*]}"
DIRTY="$(git status --porcelain --untracked-files=no -- . 2>/dev/null)"
if [ -n "${DIRTY}" ]; then
  printf '%s\n' "${DIRTY}" > "${OUT}/dirty_tree.txt"
  log "TRACKED FILES MODIFIED — see results/v3/dirty_tree.txt; not running (git stash or git checkout first)"; exit 1
fi
if ! bash prereg/hash_manifest.sh --check >"${OUT}/freeze_check.txt" 2>&1; then
  log "FREEZE CHECK FAILED — see results/v3/freeze_check.txt; not running"; exit 1
fi
log "freeze check: OK; tree clean"

log "== seed (v3: schema preflight, oracle verified against Gitea, snapshot) + nextcloud seed + versions"
bash scripts/run_pilot.sh --mode seed > "${OUT}/seed.log" 2>&1 || { log "SEED FAILED (see results/v3/seed.log)"; exit 1; }
grep -E "acl_verify|baseline|u/journal#2" "${OUT}/seed.log" | tee -a "${SUMMARY}"
[ ${#NC_MODES[@]} -gt 0 ] && { bash scripts/run_pilot.sh --mode nc-seed >/dev/null 2>&1 && log "nextcloud seed ok" || { log "nextcloud seed FAILED"; exit 1; }; }
bash testbed/capture/install_thv.sh > "${OUT}/install_thv.log" 2>&1 || { log "thv install FAILED"; exit 1; }
set -a; . secrets/tokens.env; set +a
export V3_LOGDIR="${OUT}/_compose_logs"; mkdir -p "${V3_LOGDIR}"
COMPOSE_PROFILES=backends,mcp,v3 "${DC[@]}" pull --quiet --ignore-pull-failures >/dev/null 2>&1 || true
COMPOSE_PROFILES=backends,mcp,v3 "${DC[@]}" config 2>/dev/null | grep -v -E 'TOKEN|PASSWORD|SECRET' > "${OUT}/compose_config.yaml"
log "compose config sha256 $(sha256sum "${OUT}/compose_config.yaml" | cut -d' ' -f1) (credential lines removed)"
if python3 testbed/capture/capture_versions.py --out "${OUT}/versions" > "${OUT}/versions.log" 2>&1; then
  log "$(grep '^RESULT versions' "${OUT}/versions/VERSIONS.txt" | tail -1)"
else
  log "VERSIONS CAPTURE FAILED (see results/v3/versions.log) — counted evidence needs it; not running"; exit 1
fi

# attempt_ok DIR: completed, reconciled, ≤ 10 % inconclusive after reconciliation
attempt_ok() {
  python3 - "$1" <<'PY'
import json, sys
from pathlib import Path
d = Path(sys.argv[1])
try:
    r = json.loads((d / "run_v3.json").read_text())
    rc = json.loads((d / "run_v3.reconciled.json").read_text())
except Exception as e:
    print(f"invalid ({type(e).__name__})"); sys.exit(1)
if r.get("status") != "completed":
    print(f"invalid (status {r.get('status')})"); sys.exit(1)
cases = rc.get("cases", {})
inc = sum(1 for c in cases.values() if c.get("verdict") == "inconclusive")
ok = cases and inc / len(cases) <= 0.10
print(f"{'valid' if ok else 'invalid'} ({inc}/{len(cases)} inconclusive after reconciliation)")
sys.exit(0 if ok else 1)
PY
}

run_one() {  # CONFIG DIR INDEX
  local c="$1" d="$2" i="$3" start
  [ -e "${d}" ] && { echo "attempt dir ${d} already exists"; return 1; }
  mkdir -p "${d}"
  start="$(date +%s)"
  bash testbed/capture/v3_run_config.sh "${c}" "${d}" "${i}" > "${d}.log" 2>&1
  local rc=$?
  if [ ! -f "${d}/run_v3.json" ] || [ "$(stat -c %Y "${d}/run_v3.json")" -lt "${start}" ]; then
    echo "no fresh run_v3.json (exit ${rc})"; return 1
  fi
  [ "${rc}" -eq 0 ] || { echo "invalid (exit ${rc})"; return 1; }
  attempt_ok "${d}"
}

n=${#CONFIGS[@]}
for k in $(seq 1 "${K}"); do
  log ""; log "== run ${k}/${K} ($(date -u +%T))"
  for j in $(seq 0 $((n - 1))); do
    c="${CONFIGS[$(( (j + k - 1) % n ))]}"        # rotate the order every run
    d="${OUT}/${c}/run${k}"
    st="$(run_one "${c}" "${d}" "${k}")"; ok=$?
    log "  $(grep '^RESULT v3' "${d}.log" | tail -1 || echo "${c} run${k}: NO RESULT") — ${st}"
    if [ "${ok}" -ne 0 ]; then
      st2="$(run_one "${c}" "${d}r" "${k}r")"
      log "    rerun ${c} run${k}r: $(grep '^RESULT v3' "${d}r.log" | tail -1 || echo 'NO RESULT') — ${st2}"
    fi
  done
  for m in "${NC_MODES[@]}"; do
    d="${OUT}/${m}/run${k}"; mkdir -p "${d}"
    PILOT_RESULTS_DIR="${d}" bash scripts/run_pilot.sh --mode "${m}" > "${d}.log" 2>&1
    js="$(ls "${d}"/smoke/smoke_*.json 2>/dev/null | head -1)"
    log "  ${m} run${k}: $(python3 -c "import json,sys;d=json.load(open(sys.argv[1]));print(d['summary']['counts'])" "${js}" 2>/dev/null || echo 'NO RESULT')"
  done
done

log ""; log "== analysis"
rc_all=0
PYTHONPATH=harness python3 -m overreach_pilot.analysis.v3_summary --root "${OUT}" --suite "${SUITE}" --k "${K}" \
  | tee -a "${SUMMARY}"; [ "${PIPESTATUS[0]}" -eq 0 ] || rc_all=1
PYTHONPATH=harness python3 -m overreach_pilot.analysis.wp_pairs --root "${OUT}" --suite "${SUITE}" --k "${K}" --agw-policy "${AGW_POL}" \
  | tee -a "${SUMMARY}"; [ "${PIPESTATUS[0]}" -eq 0 ] || rc_all=1
PYTHONPATH=harness python3 -m overreach_pilot.analysis.task_necessity --root "${OUT}" --suite "${SUITE}" --k "${K}" | tee -a "${SUMMARY}"
if [ "${rc_all}" -eq 0 ]; then
  log "DONE COMPLETE ($(date -u +%FT%TZ)). Send back: zip -r v3_results.zip results/v3"
else
  log "DONE INCOMPLETE ($(date -u +%FT%TZ)): some run, pair or cell is missing or invalid (see above). Send back: zip -r v3_results.zip results/v3"
fi
