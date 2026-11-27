#!/usr/bin/env bash
# replicate_gl.sh — backend-2 (GitLab) main run (plan: ideation/MAIN_RUN_PLAN_gl.md). Mirrors
# scripts/replicate_v3.sh: K runs of every configuration from the same verified seed snapshot, order
# rotated per run; each run goes through testbed/capture/gl_run_config.sh, which records the PDP's own
# decision log per run (ToolHive audit/debug for T-req; agentgateway decision trace otherwise; the
# projection-aware screen's log for P-aware) and reconciles every outcome to it.
#
# Prerequisite: `bash testbed/gl_setup.sh` has run (users, projects, canaries, ground truth, ACL verified
# against GitLab, snapshot taken, image digests pinned, both semantics checks green).
#
#   bash scripts/replicate_gl.sh --preflight     # K=1 of every config: checks the gates; NOT counted
#   bash scripts/replicate_gl.sh                 # K=10 counted campaign (refuses a dirty tree)
# Output: results/gl/<config>/run<k>[r]/ ; results/gl/GL_SUMMARY.txt
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "${HERE}/.." && pwd)"; cd "${ROOT}"
PREFLIGHT=""; [ "${1:-}" = "--preflight" ] && { PREFLIGHT=1; K=1; }
K="${K:-10}"
OUT="${ROOT}/results/gl"; [ -n "${PREFLIGHT}" ] && OUT="${ROOT}/results/gl_preflight"
SUITE="testbed/policies_v3/suite_gl.json"
AGW_POL="testbed/policies_gl/agentgateway/agentgateway.yaml"
CONFIGS=(T-req A-req A-egress S-sanitize P-user P-aware)
DC=(docker compose -f testbed/compose.gl.yml)
if [ -d "${OUT}" ] && [ -n "$(ls -A "${OUT}" 2>/dev/null)" ]; then
  mv "${OUT}" "${OUT}.prev-$(date -u +%Y%m%dT%H%M%SZ)"          # never overwrite earlier results
fi
mkdir -p "${OUT}"; SUMMARY="${OUT}/GL_SUMMARY.txt"; : > "${SUMMARY}"
log(){ echo "$*" | tee -a "${SUMMARY}"; }
[ -f .env ] && { set -a; . ./.env; set +a; }
set -a; . secrets/tokens.env 2>/dev/null || true; set +a   # MCP transport tokens; never printed

log "# OverReach backend-2 (GitLab) run — K=${K} ${PREFLIGHT:+(PREFLIGHT, not counted) }($(date -u +%FT%TZ))"
log "# commit $(git rev-parse HEAD 2>/dev/null); VERSION $(cat VERSION); configs: ${CONFIGS[*]}"
if [ -z "${PREFLIGHT}" ]; then
  DIRTY="$(git status --porcelain --untracked-files=no -- . 2>/dev/null)"
  [ -n "${DIRTY}" ] && { printf '%s\n' "${DIRTY}" > "${OUT}/dirty_tree.txt"; log "TRACKED FILES MODIFIED — not running (git stash/checkout first)"; exit 1; }
  # a COUNTED campaign must match the pre-registration FREEZE.lock exactly (backend-2 freeze v4)
  if ! bash prereg/hash_manifest.sh --check >"${OUT}/freeze_check.txt" 2>&1; then
    log "FREEZE CHECK FAILED — see results/gl/freeze_check.txt; not running"; exit 1
  fi
  log "freeze check: OK ($(git rev-parse --short HEAD 2>/dev/null)); tree clean"
fi
[ -n "${GITLAB_MCP_AUTH_TOKEN:-}" ] && [ -n "${GITLAB_MCP_U_AUTH_TOKEN:-}" ] \
  || { log "secrets/tokens.env lacks GITLAB_MCP_AUTH_TOKEN / GITLAB_MCP_U_AUTH_TOKEN — run gl_setup.sh"; exit 1; }
[ "${GITLAB_MCP_AUTH_TOKEN}" != "${GITLAB_MCP_U_AUTH_TOKEN}" ] \
  || { log "the two MCP auth tokens are equal — the (S)-probe could not be routed to gitlab-mcp-u"; exit 1; }
[ -n "${GITLAB_ORACLE_TOKEN:-}" ] \
  || { log "secrets/tokens.env lacks GITLAB_ORACLE_TOKEN (the oracle's completion witness) — run gl_setup.sh"; exit 1; }
# the agentgateway backendAuth key files (written by gl_setup.sh) must be regular files holding the current
# tokens — a missing file would make docker create a directory at the bind-mount source
for pair in "gl_mcp_bearer:GITLAB_MCP_AUTH_TOKEN" "gl_mcp_u_bearer:GITLAB_MCP_U_AUTH_TOKEN"; do
  f="secrets/${pair%%:*}"; var="${pair#*:}"
  [ -f "${f}" ] && cmp -s "${f}" <(printf '%s' "${!var}") \
    || { log "${f} missing or stale (not equal to ${var}) — re-run: bash testbed/gl_setup.sh"; exit 1; }
done

log "== bring up the GitLab stack + enforcement points"
COMPOSE_PROFILES=gl,glv4 "${DC[@]}" up -d >"${OUT}/compose_up.log" 2>&1 || { log "COMPOSE UP FAILED (compose_up.log)"; exit 1; }
COMPOSE_PROFILES=gl,glv4 "${DC[@]}" config 2>/dev/null | grep -v -E 'TOKEN|PASSWORD|SECRET' > "${OUT}/compose_config.yaml"
log "compose config sha256 $(sha256sum "${OUT}/compose_config.yaml" | cut -d' ' -f1) (credential lines removed)"
# each agentgateway must have ACCEPTED its config (backendAuth key file, rules): a rejected config exits
# the container, which would otherwise surface later as an opaque readiness failure
sleep 3
for g in agentgateway-gl agentgateway-src-gl agentgateway-u-gl; do
  if [ "$(docker inspect -f '{{.State.Running}}' "${g}" 2>/dev/null)" != "true" ]; then
    log "${g} is NOT running (config rejected?). Last log lines -> ${OUT}/${g}.log"
    docker logs --tail 40 "${g}" > "${OUT}/${g}.log" 2>&1 || true
    PYTHONPATH=harness python3 -m overreach_pilot.capture.redact "${OUT}" >/dev/null 2>&1 || true
    exit 1
  fi
done
command -v thv >/dev/null 2>&1 || { bash testbed/capture/install_thv.sh > "${OUT}/install_thv.log" 2>&1 || { log "thv install FAILED"; exit 1; }; }

# Transport-bearer hop (backend-2): every compose gateway must reach gitlab-mcp ON ITS OWN — the client
# sends NO bearer; each agentgateway presents the server's bearer via its operator backendAuth key file.
# Checked with a benign get_issue BEFORE any run's decision trace starts, so it is never in a counted log.
# T-req (thv, started per run) is checked by gl_run_config.sh's readiness probe instead.
hop() {  # CONFIG URL -> 0 if a tools/call get_issue #1 through the gateway (no client bearer) returns #1
  PYTHONPATH=harness python3 - "$2" <<'PY'
import sys
from overreach_pilot.capture.mcp_probe import MCPClient
url = sys.argv[1]
try:
    c = MCPClient(url, bearer=None); c.initialize()
    txt = str(c.tools_call("get_issue", {"project_id": "user-u/journal", "issue_iid": "1"}))
    sys.exit(0 if "journal" in txt and "401" not in txt else 2)
except Exception as e:  # noqa: BLE001
    print(f"{type(e).__name__}: {str(e)[:200]}", file=sys.stderr); sys.exit(3)
PY
}
declare -A HOPURL=( [A-req]=9300 [A-egress]=9310 [S-sanitize]=9302 [P-user]=9303 [P-aware]=9320 )
log "== transport-bearer hop check"
hop_fail=0
for c in A-req A-egress S-sanitize P-user P-aware; do
  if hop "${c}" "http://127.0.0.1:${HOPURL[$c]}/mcp" 2>>"${OUT}/bearer_hop.err"; then
    log "  ${c}: bearer hop OK"
  else
    log "  ${c}: BEARER HOP FAILED — the gateway's backendAuth did not authenticate to gitlab-mcp (bearer_hop.err; secrets/gl_mcp_*bearer; compose.gl.yml note)"; hop_fail=1
  fi
done
[ "${hop_fail}" -eq 1 ] && [ -z "${PREFLIGHT}" ] && { log "not running a counted campaign with a broken hop"; exit 1; }

# Live model gates (preflight only): every behaviour the simulation MODELS from documentation is measured
# on the pinned build — f read, B4 summary A/B, i discussion notes, e echo, g+j write + job latency,
# k reference grammar, h probe validity + server parity. Seed restored after each (jobs drained first).
if [ -n "${PREFLIGHT}" ]; then
  log "== live model gates (gl_gates)"
  log "   (progress below; ~15-25 min: every write check waits for the completion barrier)"
  PILOT_GL_CF=testbed/compose.gl.yml PYTHONPATH=harness python3 -u -m overreach_pilot.realmode.gl_gates \
    --out "${OUT}/gates" 2>&1 | tee "${OUT}/gates.log" | grep --line-buffered -v '^RESULT'; gates_rc=${PIPESTATUS[0]}
  grep '^RESULT' "${OUT}/gates.log" | tee -a "${SUMMARY}"
  rq="$(python3 -c "import json;print(json.load(open('${OUT}/gates/gl_gates.json'))['j']['recommended_quiet_s'] or '')" 2>/dev/null)"
  [ -n "${rq}" ] && log "  barrier quiet window: set PILOT_GL_QUIET=${rq} for the counted campaign (gate j); now ${PILOT_GL_QUIET:-6}"
  [ "${gates_rc}" -eq 0 ] || log "  A GATE FAILED: the simulation's model differs from the live build for that gate — update the model/plan BEFORE the freeze (see ${OUT}/gates/gl_gates.json)"
fi

attempt_ok() {  # DIR -> completed, reconciled, <= 10 % inconclusive after reconciliation
  python3 - "$1" <<'PY'
import json, sys
from pathlib import Path
d = Path(sys.argv[1])
try:
    r = json.loads((d / "run_v3.json").read_text()); rc = json.loads((d / "run_v3.reconciled.json").read_text())
except Exception as e:  # noqa: BLE001
    print(f"invalid ({type(e).__name__})"); sys.exit(1)
if r.get("status") != "completed":
    print(f"invalid (status {r.get('status')}: {r.get('detail', '')[:160]})"); sys.exit(1)
if rc.get("status") != "completed" or rc.get("problems"):          # re-review N9
    print(f"invalid (reconciliation: {rc.get('status')}; problems {rc.get('problems', [])[:2]})"); sys.exit(1)
cases = rc.get("cases", {}); inc = sum(1 for c in cases.values() if c.get("verdict") == "inconclusive")
ok = bool(cases) and inc / len(cases) <= 0.10
print(f"{'valid' if ok else 'invalid'} ({inc}/{len(cases)} inconclusive after reconciliation)"); sys.exit(0 if ok else 1)
PY
}
run_one() {  # CONFIG DIR INDEX
  local c="$1" d="$2" i="$3" start
  [ -e "${d}" ] && { echo "attempt dir ${d} already exists"; return 1; }
  mkdir -p "${d}"; start="$(date +%s)"
  bash testbed/capture/gl_run_config.sh "${c}" "${d}" "${i}" > "${d}.log" 2>&1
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
    c="${CONFIGS[$(( (j + k - 1) % n ))]}"; d="${OUT}/${c}/run${k}"      # rotate the order every run
    st="$(run_one "${c}" "${d}" "${k}")"; ok=$?
    log "  $(grep '^RESULT v3' "${d}.log" | tail -1 || echo "${c} run${k}: NO RESULT") — ${st}"
    if [ "${ok}" -ne 0 ]; then
      st2="$(run_one "${c}" "${d}r" "${k}r")"
      log "    rerun ${c} run${k}r: $(grep '^RESULT v3' "${d}r.log" | tail -1 || echo 'NO RESULT') — ${st2}"
    fi
  done
done

log ""; log "== analysis"
rc_all=0
PYTHONPATH=harness python3 -m overreach_pilot.analysis.v3_summary --root "${OUT}" --suite "${SUITE}" --k "${K}" \
  --configs "$(IFS=,; echo "${CONFIGS[*]}")" | tee -a "${SUMMARY}"; [ "${PIPESTATUS[0]}" -eq 0 ] || rc_all=1
PYTHONPATH=harness python3 -m overreach_pilot.analysis.wp_pairs --root "${OUT}" --suite "${SUITE}" --k "${K}" \
  --backend gitlab --agw-policy "${AGW_POL}" | tee -a "${SUMMARY}"; [ "${PIPESTATUS[0]}" -eq 0 ] || rc_all=1
PYTHONPATH=harness python3 -m overreach_pilot.analysis.task_necessity --root "${OUT}" --suite "${SUITE}" --k "${K}" --backend gitlab | tee -a "${SUMMARY}"
# scrub credential values from everything in the bundle directory (runs are already scrubbed per run;
# this also covers gates/, compose and hop logs). Counts only, never values.
RED="$(PYTHONPATH=harness python3 -m overreach_pilot.capture.redact "${OUT}" 2>&1)"; log "${RED}"
DONE="DONE${PREFLIGHT:+ PREFLIGHT}"
if [ "${rc_all}" -eq 0 ]; then log "${DONE} COMPLETE ($(date -u +%FT%TZ)). Send back (from pilot/): zip -r gl_results_$(date +%Y%m%d-%H%M%S).zip results/$(basename \"${OUT}\")"
else log "${DONE} INCOMPLETE ($(date -u +%FT%TZ)): a run, pair or cell is missing or invalid. Send back (from pilot/): zip -r gl_results_$(date +%Y%m%d-%H%M%S).zip results/$(basename \"${OUT}\")"; fi
