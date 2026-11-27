#!/usr/bin/env bash
# exp2_run_config.sh CONFIG RUN_DIR RUN_INDEX PHASE [CASES] — one experiment-2b run (release 0.6.0) of the
# official-server suite through one route, with the enforcement point's own decision log on.
#   A-off  agentgateway-off (blind CEL; u's token by backendAuth from EXP2_TOKEN_FILE; trace :15130)  -> :9330
#   T-off  thv (blind Cedar; u's token as a remote-auth bearer SECRET REFERENCE resolved by ToolHive's
#          environment secrets provider — thv >= 0.50 never takes a plain token; --debug + audit)         -> :9233
#   D-off  direct client with u's token to http://127.0.0.1:8929/api/v4/mcp (no PDP)
#   A-off-mr / T-off-mr  the secondary "task needs related merge requests" configuration (EXP2_PLAN §13): same
#          wiring, the v5mr blind policies; agentgateway-off-mr trace :15140 -> :9340; thv gitlab-off-mr -> :9243
# PHASE: preflight | smoke | counted | exploratory (recorded; preflight is the only phase that runs the
# diagnostic case). CASES: optional comma list of case ids.
# Token file: EXP2_TOKEN_FILE (default secrets/gl_u_fg_token = u's fine-grained PAT; the OAuth smoke passes
# secrets/gl_u_oauth_token and EXP2_CREDENTIAL=oauth). The file must authenticate as user-u before any call.
# Writes RUN_DIR/run_v3.json (+ suite_resolved.json), RUN_DIR/pdp/*, RUN_DIR/containers.txt, then
# RUN_DIR/run_v3.reconciled.json (A-off/T-off). Exit 6 = failed-run artifact (never counted), 7 = the
# decision log could not be reconciled, 9 = STOPPED by the U_x stop rule (EXP2_PLAN §10).
set -u
CONFIG="$1"; RUN_DIR="$2"; RUN_INDEX="${3:-0}"; PHASE="${4:-preflight}"; CASES="${5:-}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/secrets/tokens.env" ] && { set -a; . "${ROOT}/secrets/tokens.env"; set +a; }
mkdir -p "${RUN_DIR}/pdp" "${RUN_DIR}/logs"
RUN_DIR="$(cd "${RUN_DIR}" && pwd)"
TB="${ROOT}/testbed"
DC=(docker compose -f "${TB}/compose.gl.yml" -f "${TB}/compose.exp2.yml")
export COMPOSE_PROFILES="gl,exp2off"
TOKFILE="${EXP2_TOKEN_FILE:-${ROOT}/secrets/gl_u_fg_token}"
CRED="${EXP2_CREDENTIAL:-pat}"
GLURL="http://127.0.0.1:8929"
SUITE="${EXP2_SUITE:-${ROOT}/testbed/policies_off/suite_off.json}"
INV="${ROOT}/results/exp2/inventory.json"
VARIANT="off"; case "${CONFIG}" in *-mr) VARIANT="off-mr" ;; esac
AGW_POL="${ROOT}/testbed/policies_off/agentgateway-${VARIANT}/agentgateway.yaml"
THV_NAME="gitlab-${VARIANT}"
TRACE_PID=""; THV_PID=""
cleanup() {
  [ -n "${TRACE_PID}" ] && kill "${TRACE_PID}" >/dev/null 2>&1 || true
  [ -n "${THV_PID}" ] && kill "${THV_PID}" >/dev/null 2>&1 || true
  case "${CONFIG}" in T-off*) thv stop "${THV_NAME}" >/dev/null 2>&1 || true; thv rm "${THV_NAME}" >/dev/null 2>&1 || true ;; esac
  PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.capture.redact "${RUN_DIR}" >> "${RUN_DIR}/redact.log" 2>&1 \
    || echo "REDACTION FAILED for ${RUN_DIR} — this directory must not be bundled" | tee -a "${RUN_DIR}/REDACTION_FAILED"
}
trap cleanup EXIT
failed() {  # STATUS DETAIL
  python3 - "${RUN_DIR}/run_v3.json" "${CONFIG}" "${RUN_INDEX}" "$1" "$2" "${PHASE}" <<'PY'
import datetime, json, sys
out, cfg, idx, status, detail, phase = sys.argv[1:7]
json.dump({"schema": "overreach-run-v3/2", "backend": "gitlab-official", "config": cfg, "run_index": idx,
           "phase": phase, "status": status, "detail": detail,
           "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "cases": []},
          open(out, "w"), indent=2)
PY
  echo "RESULT exp2 ${CONFIG} run${RUN_INDEX}: $(echo "$1" | tr a-z A-Z) ${2}"; exit 6
}
ready() {
  curl -fsS -o /dev/null -X POST "$1" -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
    --data '{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' 2>/dev/null
}
wait_ready() { for i in $(seq 1 45); do ready "$1" && return 0; sleep 2; done; return 1; }
start_trace() {
  for i in $(seq 1 20); do curl -sS -o /dev/null "http://127.0.0.1:$1/" 2>/dev/null && break; sleep 1; done
  mkdir -p "${RUN_DIR}/pdp/agentgateway"
  curl -sS -N -X POST "http://127.0.0.1:$1/debug/trace?follow=30m" \
    > "${RUN_DIR}/pdp/agentgateway/agw_trace.sse" 2> "${RUN_DIR}/pdp/agentgateway/trace.curl.err" &
  TRACE_PID=$!; sleep 3
}

LATCH="${EXP2_STOP_LATCH:-${ROOT}/results/exp2/STOP.latch}"
[ -e "${LATCH}" ] && { echo "RESULT exp2 ${CONFIG} run${RUN_INDEX}: REFUSED — §10 STOP latch present (${LATCH#${ROOT}/})"; trap - EXIT; exit 9; }
[ "${PHASE}" = "counted" ] && [ -n "${EXP2_SUITE:-}" ] && failed failed_preflight "EXP2_SUITE may not override the counted suite"
[ "${PHASE}" != "preflight" ] && [ -n "${EXP2_TOOLS_LIST_OUT:-}" ] && failed failed_preflight "EXP2_TOOLS_LIST_OUT is preflight-only"
# every phase but the OAuth smoke uses u's fine-grained PAT from its fixed file and the registered suite
if [ "${PHASE}" != "smoke" ] && { [ "${CRED}" != "pat" ] || [ -n "${EXP2_TOKEN_FILE:-}" ] || [ -n "${EXP2_SUITE:-}" ]; }; then
  failed failed_preflight "phase ${PHASE} uses u's fine-grained PAT and the registered suite (no EXP2_TOKEN_FILE / EXP2_CREDENTIAL / EXP2_SUITE)"
fi
[ "${PHASE}" = "smoke" ] && [ "${CRED}" != "oauth" ] && failed failed_preflight "the smoke uses the OAuth credential"
[ -n "${EXP2_SUITE:-}" ] && failed failed_preflight "EXP2_SUITE may not override the registered suite in any phase"
INPUTS_DIGEST="$(cd "${ROOT}" && bash prereg/hash_manifest.sh --digest)" || INPUTS_DIGEST=""
[ -n "${INPUTS_DIGEST}" ] || failed failed_preflight "measurement-input digest unavailable (prereg/hash_manifest.sh --digest)"
[ -s "${TOKFILE}" ] || failed failed_identity "token file ${TOKFILE#${ROOT}/} missing (python3 scripts/exp2_world.py world)"
[ -f "${INV}" ] || failed failed_preflight "inventory missing (python3 scripts/exp2_world.py world)"
# identity on the MCP route itself (REST /user refuses MCP-only tokens): one marked MCP initialize, then GitLab's
# API log names the user of that request; the token is read from the file, never placed in argv
WHO="$(PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.exp2.whoami --token-file "${TOKFILE}" --expect user-u 2>&1)"
[ "${WHO}" = "user-u" ] || failed failed_identity "the token file does not act as user-u on the MCP route (${WHO})"
# a non-secret identifier of the credential file (8 hex of its SHA-256); deliberately NOT an exported variable
# whose name contains TOKEN, which the run-end redaction would replace by a placeholder
CRED_SHA8="$(sha256sum "${TOKFILE}" | cut -c1-8)"
if [ "${CRED}" = "oauth" ]; then export GITLAB_TOKEN_U_OAUTH="$(cat "${TOKFILE}")"; else export GITLAB_TOKEN_U_FG="$(cat "${TOKFILE}")"; fi

GW=""
case "${CONFIG}" in
  A-off|A-off-mr)
    SVC="agentgateway-${VARIANT}"; PORT=9330; ADM=15130; [ "${VARIANT}" = "off-mr" ] && { PORT=9340; ADM=15140; }
    [ -f "${AGW_POL}" ] || failed failed_preflight "deployed policy ${AGW_POL#${ROOT}/} missing (derive_policies_off.py)"
    # the gateway's (possibly non-root) user must read the bind-mounted token: 0644 file in a 0700 directory, as
    # gl_setup.sh does for the backend-2 bearers
    [ "$(stat -c %a "$(dirname "${TOKFILE}")")" = 700 ] || failed failed_preflight \
      "the token directory $(dirname "${TOKFILE#${ROOT}/}") must be mode 700 (chmod 700 it)"
    chmod 0644 "${TOKFILE}"
    EXP2_TOKEN_FILE="${TOKFILE}" "${DC[@]}" up -d --force-recreate "${SVC}" > "${RUN_DIR}/logs/agw_up.log" 2>&1 \
      || failed failed_ready "${SVC} could not be (re)created (logs/agw_up.log); a stale listener is never used"
    GW="http://127.0.0.1:${PORT}/mcp"; start_trace "${ADM}" ;;
  T-off|T-off-mr)
    command -v thv >/dev/null 2>&1 || failed failed_ready "thv not installed (testbed/capture/install_thv.sh)"
    FLAG="--remote-auth-bearer-token"
    thv run --help 2>/dev/null | grep -q -- "${FLAG} " || failed failed_ready \
      "the pinned thv has no ${FLAG}; remote-auth options it offers: $(thv run --help 2>/dev/null | grep -o -- '--remote-auth[a-z-]*' | sort -u | tr '\n' ' ')"
    # thv >= 0.50 keeps a remote bearer only as a secret REFERENCE ("NAME,target=bearer_token") and needs a secrets
    # provider (a file or plain value fails: "secrets provider not configured" — first vm-c preflight). The
    # environment provider is selected for this process only (the operator's ToolHive configuration is not
    # changed) and reads the value from TOOLHIVE_SECRET_<NAME>: the token is in thv's environment, never in argv.
    THV_SECRET_NAME="OVERREACH_EXP2_U_BEARER"
    mkdir -p "${RUN_DIR}/pdp/toolhive"
    cat > "${RUN_DIR}/pdp/toolhive/audit-config.json" <<EOF
{"enabled": true, "component": "overreach-off", "includeRequestData": true, "includeResponseData": true,
 "maxDataSize": 262144, "logFile": "${RUN_DIR}/pdp/toolhive/toolhive_audit.jsonl"}
EOF
    THV_PORT=9233; [ "${VARIANT}" = "off-mr" ] && THV_PORT=9243
    [ -f "${TB}/policies_off/toolhive-${VARIANT}/authz-config.json" ] || failed failed_preflight "deployed Cedar policy missing"
    thv stop "${THV_NAME}" >/dev/null 2>&1 || true; thv rm "${THV_NAME}" >/dev/null 2>&1 || true
    TOOLHIVE_SECRETS_PROVIDER=environment TOOLHIVE_SECRET_OVERREACH_EXP2_U_BEARER="$(cat "${TOKFILE}")" \
    thv run "${GLURL}/api/v4/mcp" --name "${THV_NAME}" --transport streamable-http --proxy-mode streamable-http \
      --proxy-port "${THV_PORT}" --authz-config "${TB}/policies_off/toolhive-${VARIANT}/authz-config.json" \
      --enable-audit --audit-config "${RUN_DIR}/pdp/toolhive/audit-config.json" --debug --foreground \
      "${FLAG}" "${THV_SECRET_NAME},target=bearer_token" > "${RUN_DIR}/pdp/toolhive/thv_debug.log" 2>&1 &
    THV_PID=$!
    GW="http://127.0.0.1:${THV_PORT}/mcp" ;;
  D-off) ;;
  *) echo "unknown config ${CONFIG}"; exit 64 ;;
esac
gw_diag() {  # on a gateway that does not come up: keep (redacted) and show what the gateway itself said
  if [ -n "${SVC:-}" ]; then
    docker logs --tail 150 "${SVC}" 2>&1 | sed -E 's/(glpat|gloas|glsoat|glrt)-[A-Za-z0-9_.-]+/\1-[REDACTED]/g' \
      > "${RUN_DIR}/logs/agw_container.log"
    echo "  ${SVC}: $(docker inspect -f '{{.State.Status}} exit={{.State.ExitCode}} restarts={{.RestartCount}}' "${SVC}" 2>&1)"
    # printed only after a successful value-based redaction AND a clean scan of exactly what is printed
    if python3 "${ROOT}/scripts/secret_scan.py" redact "${RUN_DIR}/logs" >/dev/null 2>&1 \
       && python3 "${ROOT}/scripts/secret_scan.py" scan "${RUN_DIR}/logs" >/dev/null 2>&1; then
      tail -n 20 "${RUN_DIR}/logs/agw_container.log" | sed 's/^/  agw| /'
    else echo "  (gateway log kept in ${RUN_DIR#${ROOT}/}/logs; not printed: redaction or scan did not pass)"; fi
  elif [ -n "${THV_PID:-}" ]; then
    # a snapshot of the (still growing) debug log is redacted, scanned and only then printed
    D="$(mktemp -d)" || { echo "  (thv log not printed: no temporary directory)"; return 0; }
    tail -n 20 "${RUN_DIR}/pdp/toolhive/thv_debug.log" > "${D}/thv_tail.log" 2>/dev/null
    if python3 "${ROOT}/scripts/secret_scan.py" redact "${D}" >/dev/null 2>&1 \
       && python3 "${ROOT}/scripts/secret_scan.py" scan "${D}" >/dev/null 2>&1; then
      sed 's/^/  thv| /' "${D}/thv_tail.log"
    else echo "  (thv log not printed: redaction or scan did not pass)"; fi
    rm -f "${D}/thv_tail.log"; rmdir "${D}" 2>/dev/null
  fi
}
if [ -n "${GW}" ]; then
  wait_ready "${GW}" || { gw_diag; failed failed_ready "gateway ${GW} not answering an initialize"; }
  if [ -n "${THV_PID}" ]; then
    kill -0 "${THV_PID}" 2>/dev/null || failed failed_trace "thv process not running"
  else
    [ -n "${TRACE_PID}" ] && kill -0 "${TRACE_PID}" 2>/dev/null || failed failed_trace "decision trace not running"
    sleep 1; [ -s "${RUN_DIR}/pdp/agentgateway/agw_trace.sse" ] || failed failed_trace "decision trace empty"
  fi
fi
for s in gitlab pg-gitlab agentgateway-off agentgateway-off-mr; do
  id="$("${DC[@]}" ps -q "${s}" 2>/dev/null)"; [ -n "${id}" ] && \
    echo "${s} $(docker inspect "${id}" --format '{{.Config.Image}} {{.Image}}')" >> "${RUN_DIR}/containers.txt"
done
[ -n "${THV_PID}" ] && { thv version; sha256sum "$(command -v thv)"; } >> "${RUN_DIR}/containers.txt" 2>&1

cd "${ROOT}"
# preflight only: the EFFECTIVE (post-policy) tools/list of the gateway, kept apart from the upstream list
# (a counted run never lists tools: its PDP logs must hold the measured calls only, with no cutoff)
if [ "${PHASE}" = "preflight" ] && [ -n "${EXP2_TOOLS_LIST_OUT:-}" ] && [ -n "${GW}" ]; then
  PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.exp2.preflight_off tools-list --gateway-url "${GW}" \
    --out "${EXP2_TOOLS_LIST_OUT}" || echo "tools-list capture failed (recorded; not a run failure)"
fi
# T routes: the measured cases start after THV_SINCE. thv evaluates Cedar once per upstream tool (no arguments)
# when it filters a tools/list — the preflight's effective-tools/list capture above — and those checks are not
# measured calls: the reconciler leaves out argument-free checks logged before THV_SINCE (thv logs whole
# seconds, hence the 2 s gap before and 1 s after the stamp).
# Only when that capture ran (preflight phase): counted runs pass no cut-off, so every Cedar check counts there.
THV_SINCE=""; THV_PRE=""
if [ -n "${THV_PID}" ] && [ "${PHASE}" = preflight ] && [ -s "${EXP2_TOOLS_LIST_OUT:-}" ]; then
  THV_PRE="$(PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.exp2.preflight_off list-checks \
    --file "${EXP2_TOOLS_LIST_OUT}" --upstream "${ROOT}/testbed/capture/captured_gl_official/tools_list_upstream.json")" \
    || failed failed_preflight "the effective tools/list capture is unreadable or inconsistent with the upstream list"
  sleep 2; THV_SINCE="$(date -u +%Y-%m-%dT%H:%M:%SZ)"; sleep 1
fi
PILOT_GL_CF="${TB}/compose.gl.yml" PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.exp2.main_off \
  --config "${CONFIG}" ${GW:+--gateway-url "${GW}"} --suite "${SUITE}" --inventory "${INV}" --out "${RUN_DIR}" \
  --run-index "${RUN_INDEX}" --phase "${PHASE}" --credential "${CRED}" --cred-sha8 "${CRED_SHA8}" \
  --inputs-digest "${INPUTS_DIGEST}" ${CASES:+--cases "${CASES}"}
rc=$?
sleep 2
cleanup; trap - EXIT
[ "${rc}" -eq 9 ] && exit 9                 # §10: nothing else runs (no reconcile, no bundle step here)
if [ "${CONFIG}" != "D-off" ]; then
  POL=""; case "${CONFIG}" in A-off*) POL="${AGW_POL}" ;; esac
  PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.analysis.reconcile --run-dir "${RUN_DIR}" \
    --suite "${RUN_DIR}/suite_resolved.json" ${POL:+--agw-policy "${POL}"} --strict-e2 \
    ${THV_SINCE:+--toolhive-since "${THV_SINCE}" --toolhive-pre-run-checks "${THV_PRE}" --toolhive-upstream "${ROOT}/testbed/capture/captured_gl_official/tools_list_upstream.json"}
  rrc=$?
  if [ "${rc}" -eq 0 ] && [ "${rrc}" -ne 0 ]; then
    echo "RESULT exp2 ${CONFIG} run${RUN_INDEX}: FAILED_RECONCILE (exit ${rrc})"; exit 7
  fi
fi
exit "${rc}"
