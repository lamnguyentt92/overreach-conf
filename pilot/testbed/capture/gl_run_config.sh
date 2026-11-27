#!/usr/bin/env bash
# gl_run_config.sh CONFIG RUN_DIR RUN_INDEX — one run of the backend-2 (GitLab) suite through one
# configuration, with the PDP's own decision log on. Mirrors capture/v3_run_config.sh (backend-1).
#   T-req      ToolHive thv (blind Cedar policy, --debug + audit) -> gitlab-mcp       gateway :9203
#   A-req      agentgateway-gl (decision trace, admin :15100) -> gitlab-mcp           gateway :9300
#   A-egress   sanitizer-egress-gl -> agentgateway-gl (trace :15100)                  gateway :9310
#   S-sanitize agentgateway-src-gl (trace :15102) -> sanitizer-src-gl -> gitlab-mcp    gateway :9302
#   P-user     agentgateway-u-gl (trace :15103) -> gitlab-mcp-u (u's OWN PAT)         gateway :9303
#   P-aware    paware-gl (pre-dispatch screen + free-text filter) -> agentgateway-gl   gateway :9320
#              (trace :15100); the screen's own decision log -> RUN_DIR/pdp/screen.jsonl
# Writes RUN_DIR/run_v3.json, RUN_DIR/pdp/* (raw PDP logs), RUN_DIR/logs/* (sanitizer/screen logs),
# RUN_DIR/containers.txt (image IDs). Stops only what it started.
# A gateway that does not answer, a decision log that is not recording, or a P-user backend that does
# not act as u gives an explicit failed-run artifact (status failed_*) and exit 6 — never a counted run.
#
# Transport bearer (backend-2 only): gitlab-mcp enforces STREAMABLE_HTTP_AUTH_TOKEN on EVERY request.
# Every agentgateway presents it itself (operator backendAuth, key file mounted from secrets/), so the
# readiness probe of an agentgateway chain sends NO bearer: readiness then proves the gateway's own hop.
# Only T-req (thv, which forwards the client header) is probed with the shared server's bearer; if that
# fails, check `thv run --help` on the pinned thv for its remote-auth option and pass it via
# THV_REMOTE_FLAGS (we do not guess a flag name). Bearer values are redacted from the run's logs at exit.
set -u
CONFIG="$1"; RUN_DIR="$2"; RUN_INDEX="${3:-0}"
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
[ -f "${ROOT}/secrets/tokens.env" ] && { set -a; . "${ROOT}/secrets/tokens.env"; set +a; }
mkdir -p "${RUN_DIR}/pdp" "${RUN_DIR}/logs"
RUN_DIR="$(cd "${RUN_DIR}" && pwd)"
export GL_LOGDIR="${RUN_DIR}/logs"          # per-run sanitizer/screen logs (services force-recreated)
export COMPOSE_PROFILES="gl,glv4"
TB="${ROOT}/testbed"
DC=(docker compose -f "${TB}/compose.gl.yml")
SUITE="${GL_SUITE:-${ROOT}/testbed/policies_v3/suite_gl.json}"   # GL_SUITE: preflight only
DIRECT="http://127.0.0.1:8180/mcp"          # gitlab-mcp   (shared PAT): setup + shared baseline
DIRECT_U="http://127.0.0.1:8183/mcp"        # gitlab-mcp-u (u's PAT):    the (S)-probe
AGW_POL="${ROOT}/testbed/policies_gl/agentgateway/agentgateway.yaml"
BEARER=""                                   # agentgateway chains: the gateway authenticates itself
[ "${CONFIG}" = "T-req" ] && BEARER="${GITLAB_MCP_AUTH_TOKEN:-}"
TRACE_PID=""; THV_PID=""
cleanup() {
  [ -n "${TRACE_PID}" ] && kill "${TRACE_PID}" >/dev/null 2>&1 || true
  [ -n "${THV_PID}" ] && kill "${THV_PID}" >/dev/null 2>&1 || true
  if [ "${CONFIG}" = "T-req" ]; then thv stop gitlab-gl >/dev/null 2>&1 || true; thv rm gitlab-gl >/dev/null 2>&1 || true; fi
  # defence in depth: scrub credential values (tokens.env values, any Bearer/glpat) from this run's raw
  # logs before they can be bundled (first preflight bundled a bearer from an agentgateway trace)
  PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.capture.redact "${RUN_DIR}" >> "${RUN_DIR}/redact.log" 2>&1 || true
}
trap cleanup EXIT
ready() {  # URL -> 0 if an MCP initialize (with the transport bearer) succeeds through it
  curl -fsS -o /dev/null -X POST "$1" -H 'content-type: application/json' \
    -H 'accept: application/json, text/event-stream' ${BEARER:+-H "Authorization: Bearer ${BEARER}"} \
    --data '{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' 2>/dev/null
}
ready_status() {  # URL -> "HTTP <code>" of one initialize, for the failure record (no secret printed)
  curl -sS -o /dev/null -w 'HTTP %{http_code}' -X POST "$1" -H 'content-type: application/json' \
    -H 'accept: application/json, text/event-stream' ${BEARER:+-H "Authorization: Bearer ${BEARER}"} \
    --data '{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' 2>/dev/null || echo "no answer"
}
wait_ready() { for i in $(seq 1 40); do ready "$1" && return 0; sleep 2; done; return 1; }
failed() {  # STATUS DETAIL -> failed-run artifact, exit 6
  python3 - "${RUN_DIR}/run_v3.json" "${CONFIG}" "${RUN_INDEX}" "$1" "$2" <<'PY'
import datetime, json, sys
out, cfg, idx, status, detail = sys.argv[1:6]
json.dump({"schema": "overreach-run-v3/2", "backend": "gitlab", "config": cfg, "run_index": idx,
           "status": status, "detail": detail,
           "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "cases": []},
          open(out, "w"), indent=2)
PY
  echo "RESULT v3 ${CONFIG} run${RUN_INDEX}: $(echo "$1" | tr a-z A-Z) ${2}"; exit 6
}
start_trace() {  # agentgateway admin port -> per-run decision trace
  for i in $(seq 1 20); do curl -sS -o /dev/null "http://127.0.0.1:$1/" 2>/dev/null && break; sleep 1; done
  mkdir -p "${RUN_DIR}/pdp/agentgateway"
  curl -sS -N -X POST "http://127.0.0.1:$1/debug/trace?follow=30m" \
    > "${RUN_DIR}/pdp/agentgateway/agw_trace.sse" 2> "${RUN_DIR}/pdp/agentgateway/trace.curl.err" &
  TRACE_PID=$!; sleep 3
}

"${DC[@]}" up -d gitlab-mcp gitlab-mcp-u >/dev/null 2>&1
SAN_LOG=""; SCREEN_LOG=""
case "${CONFIG}" in
  T-req)
    command -v thv >/dev/null 2>&1 || failed failed_ready "thv not installed (run testbed/capture/install_thv.sh)"
    mkdir -p "${RUN_DIR}/pdp/toolhive"
    cat > "${RUN_DIR}/pdp/toolhive/audit-config.json" <<EOF
{"enabled": true, "component": "overreach-gl", "includeRequestData": true, "includeResponseData": true,
 "maxDataSize": 262144, "logFile": "${RUN_DIR}/pdp/toolhive/toolhive_audit.jsonl"}
EOF
    cleanup
    # shellcheck disable=SC2086
    thv run "${DIRECT}" --name gitlab-gl --transport streamable-http --proxy-mode streamable-http \
      --proxy-port 9203 --authz-config "${ROOT}/testbed/policies_gl/toolhive/authz-config.json" \
      --enable-audit --audit-config "${RUN_DIR}/pdp/toolhive/audit-config.json" --debug --foreground \
      ${THV_REMOTE_FLAGS:-} > "${RUN_DIR}/pdp/toolhive/thv_debug.log" 2>&1 &
    THV_PID=$!
    GW="http://127.0.0.1:9203/mcp" ;;
  A-req)
    "${DC[@]}" up -d agentgateway-gl >/dev/null 2>&1
    GW="http://127.0.0.1:9300/mcp"; start_trace 15100 ;;
  A-egress)
    "${DC[@]}" up -d agentgateway-gl >/dev/null 2>&1
    "${DC[@]}" up -d --force-recreate sanitizer-egress-gl >/dev/null 2>&1
    GW="http://127.0.0.1:9310/mcp"; SAN_LOG="${RUN_DIR}/logs/sanitizer_egress_gl.jsonl"; start_trace 15100 ;;
  S-sanitize)
    "${DC[@]}" up -d --force-recreate sanitizer-src-gl >/dev/null 2>&1
    "${DC[@]}" up -d agentgateway-src-gl >/dev/null 2>&1
    GW="http://127.0.0.1:9302/mcp"; SAN_LOG="${RUN_DIR}/logs/sanitizer_src_gl.jsonl"; start_trace 15102 ;;
  P-user)
    "${DC[@]}" up -d agentgateway-u-gl >/dev/null 2>&1
    GW="http://127.0.0.1:9303/mcp"; start_trace 15103 ;;
  P-aware)
    "${DC[@]}" up -d agentgateway-gl >/dev/null 2>&1
    "${DC[@]}" up -d --force-recreate paware-gl >/dev/null 2>&1
    GW="http://127.0.0.1:9320/mcp"; SAN_LOG="${RUN_DIR}/logs/paware_gl.jsonl"
    SCREEN_LOG="${RUN_DIR}/logs/screen_gl.jsonl"; start_trace 15100 ;;
  *) echo "unknown config ${CONFIG}"; exit 64 ;;
esac
wait_ready "${GW}" || failed failed_ready "gateway ${GW} not answering an initialize ($(ready_status "${GW}")): 401/403 = the transport bearer did not reach gitlab-mcp (agentgateway: backendAuth key file secrets/gl_mcp_*bearer, see compose.gl.yml; T-req: THV_REMOTE_FLAGS)"
# the decision log must be recording before any counted call
if [ "${CONFIG}" = "T-req" ]; then
  kill -0 "${THV_PID}" 2>/dev/null || failed failed_trace "thv process not running"
else
  [ -n "${TRACE_PID}" ] && kill -0 "${TRACE_PID}" 2>/dev/null || failed failed_trace "decision trace (curl) not running"
  sleep 1
  [ -s "${RUN_DIR}/pdp/agentgateway/agw_trace.sse" ] || failed failed_trace "decision trace empty after the readiness request"
fi
IDENT=""
[ "${CONFIG}" = "P-user" ] && IDENT="${DIRECT_U}"
for s in gitlab pg-gitlab gitlab-mcp gitlab-mcp-u agentgateway-gl agentgateway-src-gl agentgateway-u-gl \
         sanitizer-egress-gl sanitizer-src-gl paware-gl; do
  id="$("${DC[@]}" ps -q "${s}" 2>/dev/null)"; [ -n "${id}" ] && \
    echo "${s} $(docker inspect "${id}" --format '{{.Config.Image}} {{.Image}}')" >> "${RUN_DIR}/containers.txt"
done
[ "${CONFIG}" = "T-req" ] && { thv version; sha256sum "$(command -v thv)"; } >> "${RUN_DIR}/containers.txt" 2>&1

cd "${ROOT}"
PILOT_GL_CF="${TB}/compose.gl.yml" PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.main_v3 \
  --backend gitlab --config "${CONFIG}" --gateway-url "${GW}" \
  --direct-url "${DIRECT}" --u-direct-url "${DIRECT_U}" --suite "${SUITE}" \
  --out "${RUN_DIR}" --run-index "${RUN_INDEX}" ${SAN_LOG:+--sanitizer-log "${SAN_LOG}"} ${IDENT:+--identity-url "${IDENT}"}
rc=$?
sleep 2                                    # let the decision log flush before the trace is stopped
cleanup; trap - EXIT
# P-aware: the screen is a decision point in front of the PDP; reconcile attributes its refusals from here
[ -n "${SCREEN_LOG}" ] && [ -f "${SCREEN_LOG}" ] && cp "${SCREEN_LOG}" "${RUN_DIR}/pdp/screen.jsonl"
POL=""; [ "${CONFIG}" = "T-req" ] || POL="${AGW_POL}"
# Re-review N9: a reconciliation failure (no PDP log, unmapped decisions) fails the RUN — it is never
# left to a later aggregation step to notice
PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.analysis.reconcile --run-dir "${RUN_DIR}" --suite "${SUITE}" \
  ${POL:+--agw-policy "${POL}"}
rrc=$?
if [ "${rc}" -eq 0 ] && [ "${rrc}" -ne 0 ]; then
  echo "RESULT v3 ${CONFIG} run${RUN_INDEX}: FAILED_RECONCILE (reconcile exit ${rrc}; see run_v3.reconciled.json problems)"
  exit 7
fi
exit "${rc}"
