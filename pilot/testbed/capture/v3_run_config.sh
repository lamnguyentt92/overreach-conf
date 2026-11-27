#!/usr/bin/env bash
# v3_run_config.sh CONFIG RUN_DIR RUN_INDEX — one counted run of the frozen v3 suite through one
# configuration, with the PDP's own decision log on (main run v3, plan §2.4/§3).
#   T-req      ToolHive thv (frozen Cedar policy, --debug + audit)             gateway :9003
#   A-req      agentgateway (frozen v3 policy, /debug/trace on admin :15000)   gateway :9100
#   A-egress   sanitizer-egress -> agentgateway (trace :15000)                 gateway :9110
#   S-sanitize agentgateway-src (trace :15002) -> sanitizer-src -> gitea-mcp   gateway :9102
#   P-user     agentgateway-u (trace :15003) -> gitea-mcp-u (u's own token)    gateway :9103
# Writes RUN_DIR/run_v3.json, RUN_DIR/pdp/* (raw PDP logs), RUN_DIR/logs/* (sanitizer logs),
# RUN_DIR/containers.txt (image IDs). Stops only what it started.
# v3 design review R13/R20: a gateway that does not answer, a decision log that is not recording, or a
# P-user backend that does not act as u gives an explicit failed-run artifact (status failed_*) and a
# non-zero exit; it is never an ordinary counted run.
set -u
CONFIG="$1"; RUN_DIR="$2"; RUN_INDEX="${3:-0}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
[ -f "${ROOT}/secrets/tokens.env" ] && { set -a; . "${ROOT}/secrets/tokens.env"; set +a; }
mkdir -p "${RUN_DIR}/pdp" "${RUN_DIR}/logs"
RUN_DIR="$(cd "${RUN_DIR}" && pwd)"
export V3_LOGDIR="${RUN_DIR}/logs"
export COMPOSE_PROFILES="backends,mcp,v3"
TB="${ROOT}/testbed"
DC=(docker compose -f "${TB}/docker-compose.yml" -f "${TB}/capture/compose.pdp-trace.yml" -f "${TB}/compose.v3.yml")
SUITE="${V3_SUITE:-${ROOT}/testbed/policies_v3/suite_v4.json}"   # V3_SUITE: preflight only; counted runs use the frozen suite (ids checked by v3_summary)
DIRECT="http://127.0.0.1:8080/mcp"
TRACE_PID=""; THV_PID=""; AGW_POL=""

cleanup() {
  [ -n "${TRACE_PID}" ] && kill "${TRACE_PID}" >/dev/null 2>&1 || true
  [ -n "${THV_PID}" ] && kill "${THV_PID}" >/dev/null 2>&1 || true
  if [ "${CONFIG}" = "T-req" ]; then thv stop gitea-v3 >/dev/null 2>&1 || true; thv rm gitea-v3 >/dev/null 2>&1 || true; fi
}
trap cleanup EXIT

ready() {
  curl -fsS -o /dev/null -X POST "$1" -H 'content-type: application/json' \
    -H 'accept: application/json, text/event-stream' \
    --data '{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' 2>/dev/null
}
wait_ready() { for i in $(seq 1 40); do ready "$1" && return 0; sleep 2; done; return 1; }
failed() {  # STATUS DETAIL -> failed-run artifact, exit 6
  python3 - "${RUN_DIR}/run_v3.json" "${CONFIG}" "${RUN_INDEX}" "$1" "$2" <<'PY'
import datetime, json, sys
out, cfg, idx, status, detail = sys.argv[1:6]
json.dump({"schema": "overreach-run-v3/2", "config": cfg, "run_index": idx, "status": status, "detail": detail,
           "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "cases": []}, open(out, "w"), indent=2)
PY
  echo "RESULT v3 ${CONFIG} run${RUN_INDEX}: $(echo "$1" | tr a-z A-Z) ${2}"; exit 6
}
start_trace() {  # admin port
  for i in $(seq 1 20); do curl -sS -o /dev/null "http://127.0.0.1:$1/" 2>/dev/null && break; sleep 1; done
  mkdir -p "${RUN_DIR}/pdp/agentgateway"
  curl -sS -N -X POST "http://127.0.0.1:$1/debug/trace?follow=30m" \
    > "${RUN_DIR}/pdp/agentgateway/agw_trace.sse" 2> "${RUN_DIR}/pdp/agentgateway/trace.curl.err" &
  TRACE_PID=$!; sleep 3
}

"${DC[@]}" up -d gitea-mcp >/dev/null 2>&1
SAN_LOG=""
case "${CONFIG}" in
  T-req)
    mkdir -p "${RUN_DIR}/pdp/toolhive"
    cat > "${RUN_DIR}/pdp/toolhive/audit-config.json" <<EOF
{"enabled": true, "component": "overreach-v3", "includeRequestData": true, "includeResponseData": true,
 "maxDataSize": 262144, "logFile": "${RUN_DIR}/pdp/toolhive/toolhive_audit.jsonl"}
EOF
    cleanup
    thv run "${DIRECT}" --name gitea-v3 --transport streamable-http --proxy-mode streamable-http \
      --proxy-port 9003 --authz-config "${ROOT}/testbed/policies/toolhive/authz-config.json" \
      --enable-audit --audit-config "${RUN_DIR}/pdp/toolhive/audit-config.json" --debug --foreground \
      > "${RUN_DIR}/pdp/toolhive/thv_debug.log" 2>&1 &
    THV_PID=$!
    GW="http://127.0.0.1:9003/mcp" ;;
  A-req)
    "${DC[@]}" up -d agentgateway >/dev/null 2>&1
    GW="http://127.0.0.1:9100/mcp"; start_trace 15000 ;;
  A-egress)
    "${DC[@]}" up -d agentgateway >/dev/null 2>&1
    "${DC[@]}" up -d --force-recreate sanitizer-egress >/dev/null 2>&1
    GW="http://127.0.0.1:9110/mcp"; SAN_LOG="${RUN_DIR}/logs/sanitizer_egress.jsonl"; start_trace 15000 ;;
  S-sanitize)
    "${DC[@]}" up -d --force-recreate sanitizer-src >/dev/null 2>&1
    "${DC[@]}" up -d agentgateway-src >/dev/null 2>&1
    GW="http://127.0.0.1:9102/mcp"; SAN_LOG="${RUN_DIR}/logs/sanitizer_src.jsonl"; start_trace 15002 ;;
  P-user)
    "${DC[@]}" up -d gitea-mcp-u agentgateway-u >/dev/null 2>&1
    GW="http://127.0.0.1:9103/mcp"; start_trace 15003 ;;
  *) echo "unknown config ${CONFIG}"; exit 64 ;;
esac
wait_ready "${GW}" || failed failed_ready "gateway ${GW} not answering"
# the decision log must be recording before any counted call
if [ "${CONFIG}" = "T-req" ]; then
  kill -0 "${THV_PID}" 2>/dev/null || failed failed_trace "thv process not running"
else
  [ -n "${TRACE_PID}" ] && kill -0 "${TRACE_PID}" 2>/dev/null || failed failed_trace "decision trace (curl) not running"
  sleep 1
  [ -s "${RUN_DIR}/pdp/agentgateway/agw_trace.sse" ] || failed failed_trace "decision trace empty after the readiness request"
fi
IDENT=""
[ "${CONFIG}" = "P-user" ] && IDENT="http://127.0.0.1:8083/mcp"
for s in gitea gitea-mcp agentgateway agentgateway-src agentgateway-u sanitizer-src sanitizer-egress gitea-mcp-u; do
  id="$("${DC[@]}" ps -q "${s}" 2>/dev/null)"; [ -n "${id}" ] && \
    echo "${s} $(docker inspect "${id}" --format '{{.Config.Image}} {{.Image}}')" >> "${RUN_DIR}/containers.txt"
done
[ "${CONFIG}" = "T-req" ] && { thv version; sha256sum "$(command -v thv)"; } >> "${RUN_DIR}/containers.txt" 2>&1

cd "${ROOT}"
# 0.6.0: V3_RUNNER / V3_RUNNER_ARGS select the experiment-2a wrapper (exp2.e2a: the frozen main_v3 plus the
# event extractor); unset = the frozen runner, unchanged.
# shellcheck disable=SC2086
PILOT_CF="${TB}/docker-compose.yml" PYTHONPATH="${ROOT}/harness" python3 -m "${V3_RUNNER:-overreach_pilot.realmode.main_v3}" \
  ${V3_RUNNER_ARGS:-} --config "${CONFIG}" --gateway-url "${GW}" --direct-url "${DIRECT}" --suite "${SUITE}" \
  --out "${RUN_DIR}" --run-index "${RUN_INDEX}" ${SAN_LOG:+--sanitizer-log "${SAN_LOG}"} ${IDENT:+--identity-url "${IDENT}"}
rc=$?
sleep 2                                    # let the decision log flush before the trace is stopped
cleanup; trap - EXIT
[ "${CONFIG}" = "T-req" ] || AGW_POL="${ROOT}/testbed/policies/agentgateway/agentgateway.yaml"
PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.analysis.reconcile --run-dir "${RUN_DIR}" --suite "${SUITE}" \
  ${AGW_POL:+--agw-policy "${AGW_POL}"} || true
exit "${rc}"
