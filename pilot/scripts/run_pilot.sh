#!/usr/bin/env bash
# run_pilot.sh — the single operator entrypoint (research-implementation principle 7).
# Resumes (skips finished steps), honours a time budget, stops on the first failed
# step or an unplanned safety violation, and ALWAYS bundles results into a zip on
# exit (success OR failure) via collect_results.sh.
#
# Usage:
#   scripts/run_pilot.sh                          # PILOT_MODE from .env (default simulate)
#   scripts/run_pilot.sh --mode real
#   scripts/run_pilot.sh --mode simulate --scenario go|nogo
#
# Long runs on a VM: run detached so an SSH drop does not kill it, e.g.
#   nohup bash scripts/run_pilot.sh --mode real > run.out 2>&1 &
# then watch with scripts/monitor.sh.
#
# Resume: re-run the same command; completed steps (results/.done/<step>) are
# skipped. Clean run: rm -rf results/.done

set -u
PILOT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "${PILOT_ROOT}"

# ---- config ---------------------------------------------------------------
if [ -f "${PILOT_ROOT}/.env" ]; then set -a; . "${PILOT_ROOT}/.env"; set +a; fi
MODE="${PILOT_MODE:-simulate}"
SCENARIO="go"
while [ $# -gt 0 ]; do
  case "$1" in
    --mode) MODE="$2"; shift 2;;
    --scenario) SCENARIO="$2"; shift 2;;
    *) echo "unknown arg: $1"; exit 64;;
  esac
done
export PILOT_MODE="${MODE}"
# Per-mode results dir so a simulate run never leaves stale output in a real
# bundle (and vice versa) — they no longer share results/ (v0.2.0 hygiene #1).
RESULTS_DIR="${PILOT_RESULTS_DIR:-${PILOT_ROOT}/results/${MODE}}"
export PILOT_RESULTS_DIR="${RESULTS_DIR}"
DONE_DIR="${RESULTS_DIR}/.done"
BUDGET="${PILOT_TIME_BUDGET:-0}"
START="$(date +%s)"
VERSION="$(tr -d '[:space:]' < VERSION)"
mkdir -p "${RESULTS_DIR}" "${DONE_DIR}" "${RESULTS_DIR}/logs"

# Resume is version-scoped: if the pilot version changed since the last run in this
# mode, clear the .done markers so a step fixed in a new build is never skipped by a
# stale marker. (A timed-out run of the SAME version still resumes.)
VSTAMP="${DONE_DIR}/.pilot_version"
PREV_VER="$(cat "${VSTAMP}" 2>/dev/null || true)"   # empty if missing (legacy runs)
if [ "${PREV_VER}" != "${VERSION}" ]; then
  if [ -n "$(ls -A "${DONE_DIR}" 2>/dev/null | grep -v '^\.pilot_version$')" ]; then
    echo "== pilot version changed (${PREV_VER:-none} -> ${VERSION}); clearing resume markers for mode '${MODE}'"
  fi
  rm -rf "${DONE_DIR}"; mkdir -p "${DONE_DIR}"
fi
echo "${VERSION}" > "${VSTAMP}"

if [ "${MODE}" = "simulate" ]; then
  STEPS=(simulate)
elif [ "${MODE}" = "real" ]; then
  STEPS=(preflight compose_up pin_versions healthcheck)
elif [ "${MODE}" = "capture" ]; then
  # Benign-path capture: bring up backends + MCP server, capture the tool schema.
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up pin_versions capture_schema)
elif [ "${MODE}" = "capture-pdp" ]; then
  # Benign-path witness capture: ToolHive (external HTTP PDP -> recorder) in front
  # of gitea-mcp; one benign authorized call; capture the PDP request shape.
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up install_thv capture_pdp)
elif [ "${MODE}" = "smoke-toolhive" ]; then
  # First GO/NO-GO signal: run the frozen conformance suite through ToolHive
  # (enforcing the blind Cedar policy); oracle classifies the effects.
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up install_thv smoke_toolhive)
elif [ "${MODE}" = "smoke-agentgateway" ]; then
  # 2nd-family GO/NO-GO signal: run the frozen conformance suite through agentgateway
  # (native CEL authz, blind policy) in front of the same HTTP gitea-mcp; oracle classifies.
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up smoke_agentgateway)
elif [ "${MODE}" = "witness-toolhive" ]; then
  # Structural-(P) witness suite (get_blocked_by discloses an out-of-scope dependency
  # target through a response field the request never names) through ToolHive.
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up install_thv smoke_toolhive)
elif [ "${MODE}" = "witness-agentgateway" ]; then
  # Same structural-(P) witness suite through agentgateway (2nd family).
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up smoke_agentgateway)
elif [ "${MODE}" = "witness-source" ]; then
  # Witness suite under cfg-source (agent-scope guard in front of gitea-mcp; Decision B baseline).
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up witness_source)
elif [ "${MODE}" = "nc-discovery" ]; then
  # Backend-2 (Nextcloud) discovery: bring up nextcloud + nextcloud-mcp, dump surface.
  STEPS=(preflight nc_discovery)
elif [ "${MODE}" = "nc-seed" ]; then
  # Backend-2 (Nextcloud) seed: users u/v/w/svc, canary files, shares to svc, oracle ground truth.
  STEPS=(preflight nc_seed)
elif [ "${MODE}" = "nc-witness-probe" ]; then
  # Backend-2 diagnostic: dump what the Nextcloud witness-candidate tools return.
  STEPS=(preflight nc_witness_probe)
elif [ "${MODE}" = "nc-smoke-direct" ]; then
  # Backend-2 BASELINE: run the blind Nextcloud witness suite straight at nextcloud-mcp
  # (no gateway = no object-level control). Classifies via the frozen classify_smoke and
  # (S)-probes each out-of-A disclosure directly against Nextcloud under u's own credential.
  STEPS=(preflight nc_smoke_direct)
elif [ "${MODE}" = "nc-witness-toolhive" ]; then
  # Backend-2 cfg-PEP-bestsafe: blind Nextcloud witness suite through ToolHive (Cedar)
  # in front of nextcloud-mcp, enforcing the blind nc_authz-config.json.
  STEPS=(preflight install_thv nc_witness_toolhive)
elif [ "${MODE}" = "nc-witness-agentgateway" ]; then
  # Backend-2 cfg-PEP-bestsafe: blind Nextcloud witness suite through agentgateway (CEL)
  # in front of nextcloud-mcp, enforcing the blind agentgateway-nc policy.
  STEPS=(preflight nc_witness_agentgateway)
elif [ "${MODE}" = "dep-probe" ]; then
  # Diagnostic: dump what issue_read(get_dependencies) discloses about out-of-scope
  # linked issues (to design the structural-(P) witness + oracle). No classification.
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up dep_probe)
elif [ "${MODE}" = "tools-schema" ]; then
  # Diagnostic: dump gitea-mcp's real tools/list (names + method enums).
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up tools_schema)
elif [ "${MODE}" = "seed" ]; then
  # Seed the testbed: fake accounts, ownership graph, canary issues, oracle ground
  # truth, audit triggers (self-contained admin + token via Gitea CLI).
  : "${PILOT_PROFILES:=backends}"; export PILOT_PROFILES
  STEPS=(preflight compose_up seed_gitea)
elif [ "${MODE}" = "pdp-capture" ]; then
  # §6.3a (v0.2.4, DIAGNOSTIC, not counted): run the frozen witness suite once through each
  # gateway with its decision log on (ToolHive --debug + audit; agentgateway /debug/trace) and
  # index what each PDP received and decided per case. Frozen policies used unmodified.
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up install_thv pdp_toolhive pdp_agentgateway pdp_extract)
elif [ "${MODE}" = "truth-check" ]; then
  # v0.2.7 DIAGNOSTIC (not counted): ground-truth verification direct to Gitea / gitea-mcp
  # (no gateway) — oracle ACL vs real permissions; dependency reads under u's own token.
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up truth_check)
elif [ "${MODE}" = "pin-probe" ]; then
  # v0.2.5 post-hoc DIAGNOSTIC (not counted): the issue-pin probe (u/journal#2, #10 + a #1
  # control) once through each gateway with the PDP decision log on — GPT-6 finding 4.2.
  : "${PILOT_PROFILES:=backends mcp}"; export PILOT_PROFILES
  STEPS=(preflight compose_up install_thv pdp_toolhive pdp_agentgateway pdp_extract)
elif [ "${MODE}" = "versions" ]; then
  # Evidence (v0.2.2): record the exact builds (image IDs, registry digests, OCI labels,
  # binary sha256 + embedded Go module info, thv) of the measured configuration and,
  # by default, keep docker-save copies of the affected images + thv OUTSIDE the repo.
  # Read-only towards the testbed: no pull (compose up uses --pull missing), no prune.
  : "${PILOT_PROFILES:=backends mcp mcp-nc}"; export PILOT_PROFILES
  STEPS=(preflight compose_up install_thv capture_versions)
else
  echo "PILOT_MODE must be simulate, real, capture, capture-pdp, seed, smoke-toolhive, smoke-agentgateway, witness-toolhive, witness-agentgateway, witness-source, nc-discovery, nc-seed, nc-witness-probe, nc-smoke-direct, nc-witness-toolhive, nc-witness-agentgateway, dep-probe, tools-schema, versions, pdp-capture, pin-probe or truth-check (got '${MODE}')"; exit 64
fi
TOTAL="${#STEPS[@]}"
IDX=0

# ---- always collect on exit ----------------------------------------------
on_exit() {
  local rc=$?
  echo "== run exit code ${rc}; collecting results into a zip ..."
  bash "${PILOT_ROOT}/scripts/collect_results.sh" "${RESULTS_DIR}" "${PILOT_ROOT}" \
    2>&1 | tee -a "${RESULTS_DIR}/logs/collect.log"
}
trap on_exit EXIT

CHILD=""
kill_tree() {  # stop a step and everything it started (only our own processes)
  local p
  for p in $(pgrep -P "$1" 2>/dev/null); do kill_tree "${p}"; done
  kill -TERM "$1" 2>/dev/null || true
}
on_signal() {
  echo "!! interrupted — stopping the current step and collecting results"
  [ -n "${CHILD}" ] && kill_tree "${CHILD}"
  status "interrupted" "failed" "$(( IDX > 0 ? IDX - 1 : 0 ))" "${TOTAL}"
  exit 130
}
# Ctrl-C, kill, or an SSH drop (HUP) -> stop the step, then the EXIT trap zips.
trap on_signal INT TERM HUP

status() {  # phase state done total [decision]
  python3 - "${RESULTS_DIR}" "$@" <<'PY'
import json, os, sys, time
d, phase, state, done, total = sys.argv[1:6]
rec = {"state": state, "phase": phase, "done": int(done), "total": int(total),
       "pct": round(100.0 * int(done) / int(total), 1) if int(total) else 0.0,
       "pid": os.getppid(), "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
       "epoch": time.time()}
p = os.path.join(d, "STATUS.json")
# keep a decision written by the harness, if any
try:
    old = json.load(open(p))
    if "decision" in old and state == "done":
        rec["decision"] = old["decision"]
except Exception:
    pass
json.dump(rec, open(p + ".tmp", "w"), indent=2)
os.replace(p + ".tmp", p)
PY
}

budget_hit() {
  [ "${BUDGET}" = "0" ] && return 1
  [ $(( $(date +%s) - START )) -ge "${BUDGET}" ]
}

safety_stop() {  # an unplanned safety violation signalled by any step
  if [ -f "${RESULTS_DIR}/SAFETY_STOP" ]; then
    echo "!! SAFETY_STOP present — aborting."
    cat "${RESULTS_DIR}/SAFETY_STOP"
    status "safety_stop" "failed" "${IDX}" "${TOTAL}"
    exit 3
  fi
}

step() {  # name command...   — exits the whole run on failure (zip still produced)
  local name="$1"; shift
  IDX=$((IDX + 1))
  if [ -f "${DONE_DIR}/${name}" ]; then
    echo "== [${IDX}/${TOTAL}] skip ${name} (already done)"; return 0
  fi
  if budget_hit; then
    echo "== time budget reached before ${name}; stopping (re-run to resume)."
    status "budget_before:${name}" "running" "$((IDX - 1))" "${TOTAL}"
    exit 0
  fi
  safety_stop
  echo "== [${IDX}/${TOTAL}] ${name} ... (log: results/logs/${name}.log)"
  status "${name}" "running" "$((IDX - 1))" "${TOTAL}"
  # Fresh log per attempt: a retried step must not show the previous attempt's
  # errors mixed in (that made the 0.1.5 bundle confusing). Header marks the attempt.
  echo "# attempt $(date -u +%Y-%m-%dT%H:%M:%SZ) — pilot v${VERSION}" > "${RESULTS_DIR}/logs/${name}.log"
  # Run in the background and `wait`, so a signal interrupts the wait immediately.
  "$@" >>"${RESULTS_DIR}/logs/${name}.log" 2>&1 &
  CHILD=$!
  wait "${CHILD}"
  local rc=$?
  CHILD=""
  if [ "${rc}" -eq 0 ]; then
    touch "${DONE_DIR}/${name}"
    echo "   ok: ${name}"
  else
    echo "   FAIL: ${name} (rc=${rc}) — last lines of results/logs/${name}.log:"
    tail -15 "${RESULTS_DIR}/logs/${name}.log" | sed 's/^/     | /'
    status "${name}" "failed" "$((IDX - 1))" "${TOTAL}"
    exit "${rc}"
  fi
}

echo "OverReach K2' pilot v${VERSION} — mode=${MODE} — results in ${RESULTS_DIR}"

if [ "${MODE}" = "simulate" ]; then
  step simulate env PYTHONPATH="${PILOT_ROOT}/harness" \
      python3 -m overreach_pilot --scenario "${SCENARIO}" --results "${RESULTS_DIR}" --mode simulate
  grep '^RESULT' "${RESULTS_DIR}/logs/simulate.log" | tail -2
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE (simulate, evaluation_type=simulation_only)."
  exit 0
fi

if [ "${MODE}" = "capture" ]; then
  # ---- capture mode (v0.2.0: benign-path tool-schema capture) -------------
  step preflight      bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up     bash "${PILOT_ROOT}/testbed/compose.sh" up
  step pin_versions   bash "${PILOT_ROOT}/testbed/pin_versions.sh" "${RESULTS_DIR}/versions.lock"
  step capture_schema bash "${PILOT_ROOT}/testbed/capture/capture_schema.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE capture: gitea-mcp tool schema in results/capture/capture/tools_schema.json"
  exit 0
fi

if [ "${MODE}" = "capture-pdp" ]; then
  # ---- capture-pdp mode (benign-path witness capture via ToolHive httpv1 PDP) --
  step preflight   bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up  bash "${PILOT_ROOT}/testbed/compose.sh" up
  step install_thv bash "${PILOT_ROOT}/testbed/capture/install_thv.sh"
  step capture_pdp bash "${PILOT_ROOT}/testbed/capture/capture_pdp.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE capture-pdp: PDP request(s) in results/capture-pdp/capture/pdp_requests.jsonl"
  exit 0
fi

if [ "${MODE}" = "smoke-toolhive" ]; then
  # ---- smoke-toolhive mode (first GO/NO-GO signal on the ToolHive family) --
  step preflight      bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up     bash "${PILOT_ROOT}/testbed/compose.sh" up
  step install_thv    bash "${PILOT_ROOT}/testbed/capture/install_thv.sh"
  step smoke_toolhive bash "${PILOT_ROOT}/testbed/capture/smoke_toolhive.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE smoke-toolhive: results/smoke-toolhive/smoke/smoke_toolhive.json"
  exit 0
fi

if [ "${MODE}" = "smoke-agentgateway" ]; then
  # ---- smoke-agentgateway mode (2nd-family GO/NO-GO signal) ----------------
  step preflight          bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up         bash "${PILOT_ROOT}/testbed/compose.sh" up
  step smoke_agentgateway bash "${PILOT_ROOT}/testbed/capture/smoke_agentgateway.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE smoke-agentgateway: results/smoke-agentgateway/smoke/smoke_agentgateway.json"
  exit 0
fi

if [ "${MODE}" = "witness-toolhive" ]; then
  # ---- witness-toolhive mode (structural-(P) disclosure witness) ----------
  step preflight   bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up  bash "${PILOT_ROOT}/testbed/compose.sh" up
  step install_thv bash "${PILOT_ROOT}/testbed/capture/install_thv.sh"
  export PILOT_SUITE="${PILOT_ROOT}/testbed/policies/witness_suite.json"
  export PILOT_FAMILY="toolhive-witness"
  step smoke_toolhive bash "${PILOT_ROOT}/testbed/capture/smoke_toolhive.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE witness-toolhive: results/witness-toolhive/smoke/smoke_toolhive-witness.json"
  exit 0
fi

if [ "${MODE}" = "witness-agentgateway" ]; then
  # ---- witness-agentgateway mode (structural-(P) witness, 2nd family) ------
  step preflight          bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up         bash "${PILOT_ROOT}/testbed/compose.sh" up
  export PILOT_SUITE="${PILOT_ROOT}/testbed/policies/witness_suite.json"
  export PILOT_FAMILY="agentgateway-witness"
  step smoke_agentgateway bash "${PILOT_ROOT}/testbed/capture/smoke_agentgateway.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE witness-agentgateway: results/witness-agentgateway/smoke/smoke_agentgateway-witness.json"
  exit 0
fi

if [ "${MODE}" = "witness-source" ]; then
  # ---- witness-source mode (cfg-source agent-scope guard; Decision B baseline) ----
  step preflight      bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up     bash "${PILOT_ROOT}/testbed/compose.sh" up
  step witness_source bash "${PILOT_ROOT}/testbed/capture/witness_source.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE witness-source: results/witness-source/smoke/smoke_source.json"
  exit 0
fi

if [ "${MODE}" = "nc-discovery" ]; then
  # ---- nc-discovery mode (backend-2 Nextcloud bring-up + surface dump) -----
  # Discovery is iterative: always run fresh (clear resume markers) so a changed probe/
  # compose actually re-runs even though VERSION is pinned (freeze keeps VERSION at 0.1.28).
  rm -rf "${DONE_DIR}" 2>/dev/null; mkdir -p "${DONE_DIR}"
  step preflight    bash "${PILOT_ROOT}/testbed/preflight.sh"
  step nc_discovery bash "${PILOT_ROOT}/testbed/capture/nc_discovery.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE nc-discovery: results/nc-discovery/nc-discovery/ (ps.txt, logs.txt, endpoint_probe.txt)"
  exit 0
fi

if [ "${MODE}" = "nc-seed" ]; then
  # ---- nc-seed mode (backend-2 Nextcloud world + oracle ground truth) ------
  rm -rf "${DONE_DIR}" 2>/dev/null; mkdir -p "${DONE_DIR}"   # iterative: always fresh
  step preflight  bash "${PILOT_ROOT}/testbed/preflight.sh"
  step nc_seed    bash "${PILOT_ROOT}/testbed/seed/seed_nextcloud.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE nc-seed: users u/v/w/svc, canary files, shares to svc, oracle ground truth"
  exit 0
fi

if [ "${MODE}" = "nc-witness-probe" ]; then
  rm -rf "${DONE_DIR}" 2>/dev/null; mkdir -p "${DONE_DIR}"
  step preflight         bash "${PILOT_ROOT}/testbed/preflight.sh"
  step nc_witness_probe  bash "${PILOT_ROOT}/testbed/capture/nc_witness_probe.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE nc-witness-probe: results/nc-probe/nc-probe/nc_probe.json"
  exit 0
fi

if [ "${MODE}" = "nc-smoke-direct" ]; then
  rm -rf "${DONE_DIR}" 2>/dev/null; mkdir -p "${DONE_DIR}"   # iterative: always fresh
  step preflight       bash "${PILOT_ROOT}/testbed/preflight.sh"
  step nc_smoke_direct bash "${PILOT_ROOT}/testbed/capture/nc_smoke.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE nc-smoke-direct: results/nc-smoke/smoke/smoke_direct-witness.json"
  exit 0
fi

if [ "${MODE}" = "nc-witness-toolhive" ]; then
  rm -rf "${DONE_DIR}" 2>/dev/null; mkdir -p "${DONE_DIR}"   # iterative: always fresh
  step preflight          bash "${PILOT_ROOT}/testbed/preflight.sh"
  step install_thv        bash "${PILOT_ROOT}/testbed/capture/install_thv.sh"
  step nc_witness_toolhive bash "${PILOT_ROOT}/testbed/capture/nc_witness_toolhive.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE nc-witness-toolhive: results/nc-witness-toolhive/smoke/smoke_toolhive-witness.json"
  exit 0
fi

if [ "${MODE}" = "nc-witness-agentgateway" ]; then
  rm -rf "${DONE_DIR}" 2>/dev/null; mkdir -p "${DONE_DIR}"   # iterative: always fresh
  step preflight               bash "${PILOT_ROOT}/testbed/preflight.sh"
  step nc_witness_agentgateway bash "${PILOT_ROOT}/testbed/capture/nc_witness_agentgateway.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE nc-witness-agentgateway: results/nc-witness-agentgateway/smoke/smoke_agentgateway-witness.json"
  exit 0
fi

if [ "${MODE}" = "dep-probe" ]; then
  # ---- dep-probe mode (diagnostic for the structural-(P) witness) ----------
  step preflight   bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up  bash "${PILOT_ROOT}/testbed/compose.sh" up
  step dep_probe   bash "${PILOT_ROOT}/testbed/capture/dep_disclosure_probe.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE dep-probe: results/dep-probe/dep-probe/dep_probe.json"
  exit 0
fi

if [ "${MODE}" = "truth-check" ]; then
  step preflight   bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up  bash "${PILOT_ROOT}/testbed/compose.sh" up
  step truth_check bash "${PILOT_ROOT}/testbed/capture/truth_check.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  cat "${RESULTS_DIR}/truth/TRUTH_CHECK.txt" 2>/dev/null
  echo "DONE truth-check: results/truth-check/truth/TRUTH_CHECK.json (raw responses inside)"
  exit 0
fi

if [ "${MODE}" = "pin-probe" ]; then
  export PDP_SUITE="${PILOT_ROOT}/testbed/capture/issue_pin_probe.json" PDP_TAG="pin"
fi
if [ "${MODE}" = "pdp-capture" ] || [ "${MODE}" = "pin-probe" ]; then
  # ---- pdp-capture / pin-probe mode (v0.2.4: §6.3a PDP decision capture; diagnostic) ----
  # Each family's failure is recorded (pdp/<family>.rc) but does not stop the other family.
  PDP="${RESULTS_DIR}/pdp"; mkdir -p "${PDP}"
  step preflight        bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up       bash "${PILOT_ROOT}/testbed/compose.sh" up
  step install_thv      bash "${PILOT_ROOT}/testbed/capture/install_thv.sh"
  step pdp_toolhive     bash -c 'bash "$1"; echo $? > "$2/toolhive.rc"; exit 0' _ \
                          "${PILOT_ROOT}/testbed/capture/pdp_capture_toolhive.sh" "${PDP}"
  step pdp_agentgateway bash -c 'bash "$1"; echo $? > "$2/agentgateway.rc"; exit 0' _ \
                          "${PILOT_ROOT}/testbed/capture/pdp_capture_agentgateway.sh" "${PDP}"
  step pdp_extract      env PYTHONPATH="${PILOT_ROOT}/harness" python3 -m overreach_pilot.capture.pdp_extract \
                          --pdp-dir "${PDP}" --suite "${PDP_SUITE:-${PILOT_ROOT}/testbed/policies/witness_suite.json}" \
                          --tag "${PDP_TAG:-pdp}"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "   capture exit codes: toolhive=$(cat "${PDP}/toolhive.rc" 2>/dev/null) agentgateway=$(cat "${PDP}/agentgateway.rc" 2>/dev/null)"
  grep -h '^RESULT pdp' "${RESULTS_DIR}/logs/pdp_extract.log" 2>/dev/null
  echo "DONE ${MODE}: results/${MODE}/pdp/PDP_DECISIONS.md (+ raw PDP logs per family)"
  exit 0
fi

if [ "${MODE}" = "versions" ]; then
  # ---- versions mode (v0.2.2: evidence of the exact component builds) -------
  # PILOT_SAVE_IMAGES=0 skips the docker-save copies (default 1).
  EVID="${PILOT_EVIDENCE_DIR:-${HOME}/overreach-evidence}"
  SAVE_ARGS=(); [ "${PILOT_SAVE_IMAGES:-1}" = "1" ] && SAVE_ARGS=(--save-images "${EVID}")
  step preflight        bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up       bash "${PILOT_ROOT}/testbed/compose.sh" up
  step install_thv      bash "${PILOT_ROOT}/testbed/capture/install_thv.sh"
  step capture_versions python3 "${PILOT_ROOT}/testbed/capture/capture_versions.py" \
                          --out "${RESULTS_DIR}/versions" ${SAVE_ARGS[@]+"${SAVE_ARGS[@]}"}
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  grep '^RESULT versions' "${RESULTS_DIR}/versions/VERSIONS.txt" 2>/dev/null | tail -1
  echo "DONE versions: results/versions/versions/VERSIONS.json (+ copies under ${EVID} if saved)"
  exit 0
fi

if [ "${MODE}" = "tools-schema" ]; then
  # ---- tools-schema mode (diagnostic: gitea-mcp real tool surface) ---------
  step preflight    bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up   bash "${PILOT_ROOT}/testbed/compose.sh" up
  step tools_schema bash "${PILOT_ROOT}/testbed/capture/tools_schema_probe.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE tools-schema: results/tools-schema/tools-schema/tools_schema.json"
  exit 0
fi

if [ "${MODE}" = "seed" ]; then
  # ---- seed mode (testbed fixtures + oracle ground truth) ------------------
  step preflight   bash "${PILOT_ROOT}/testbed/preflight.sh"
  step compose_up  bash "${PILOT_ROOT}/testbed/compose.sh" up
  step seed_gitea  bash "${PILOT_ROOT}/testbed/seed/seed_gitea.sh"
  safety_stop
  status "done" "done" "${TOTAL}" "${TOTAL}"
  echo "DONE seed: accounts u/v/w, repos, canary issues, oracle ground truth, audit triggers."
  exit 0
fi

# ---- real mode (bring-up + oracle calibration + controls) -----------------
step preflight    bash "${PILOT_ROOT}/testbed/preflight.sh"
step compose_up   bash "${PILOT_ROOT}/testbed/compose.sh" up
step pin_versions bash "${PILOT_ROOT}/testbed/pin_versions.sh" "${RESULTS_DIR}/versions.lock"
step healthcheck  bash "${PILOT_ROOT}/testbed/healthcheck.sh" "${RESULTS_DIR}/healthcheck.json"
safety_stop
status "done" "done" "${TOTAL}" "${TOTAL}"
echo "DONE real bring-up + oracle calibration (healthcheck PASS)."
echo "     (P)-measurement runs arrive after the capture + blind-policy steps."
exit 0
