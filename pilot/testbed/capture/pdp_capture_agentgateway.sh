#!/usr/bin/env bash
# pdp_capture_agentgateway.sh — §6.3a PDP decision capture, agentgateway (CEL) family.
# DIAGNOSTIC, NOT COUNTED. Recreates the `agentgateway` service with its admin API exposed on
# the host loopback (compose.pdp-trace.yml: ADMIN_ADDR + port; same image digest, same frozen
# policy file mounted read-only), starts agentgateway's own decision trace
# (POST /debug/trace?follow=…; agentgateway v1.7.0 crates/agentgateway/src/proxy/dtrace.rs),
# runs the frozen witness suite once, then restores the service without the overlay.
# The trace records, per request id: authorizationResult (every rule: expression, matched,
# mode; final allow/deny) for mcpAuthorization and for the authorization `require` rule, CEL
# evaluations with the request state they saw, body snapshots and the final status.
# Writes results/pdp-capture/pdp/agentgateway/: agw_trace.sse, agentgateway.log, the per-case
# smoke JSON (family agentgateway-pdp) and policy hashes. Benign frozen inputs, own testbed.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
[ -f "${ROOT}/secrets/tokens.env" ] && { set -a; . "${ROOT}/secrets/tokens.env"; set +a; }
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/pdp-capture}"
OUT="${RESULTS}/pdp/agentgateway"; mkdir -p "${OUT}"
CF="${ROOT}/testbed/docker-compose.yml"
OVL="${HERE}/compose.pdp-trace.yml"
export COMPOSE_PROFILES="backends,mcp"
GITEA_MCP="${GITEA_MCP_URL:-http://127.0.0.1:8080}"
GATEWAY="http://127.0.0.1:${AGW_HOST_PORT:-9100}/mcp"
ADMIN="http://127.0.0.1:${AGW_ADMIN_HOST_PORT:-15000}"
POLICY="${ROOT}/testbed/policies/agentgateway/agentgateway.yaml"
SUITE="${PDP_SUITE:-${ROOT}/testbed/policies/witness_suite.json}"   # pin-probe overrides
TAG="${PDP_TAG:-pdp}"
TRACE_PID=""

restore() {   # stop only our trace reader; put the service back exactly as compose defines it
  [ -n "${TRACE_PID}" ] && kill "${TRACE_PID}" >/dev/null 2>&1 || true
  docker compose -f "${CF}" up -d --force-recreate agentgateway >/dev/null 2>&1 || true
}
trap restore EXIT

sha256sum "${POLICY}" "${SUITE}" > "${OUT}/inputs_before.sha256"

echo "== ensure gitea-mcp up; recreate agentgateway with the admin API on ${ADMIN}"
docker compose -f "${CF}" up -d gitea-mcp >/dev/null 2>&1 || true
sleep 3
docker compose -f "${CF}" -f "${OVL}" up -d --force-recreate agentgateway > "${OUT}/compose_up.log" 2>&1
# effective service definition (compose renders dependencies too): credential values redacted
docker compose -f "${CF}" -f "${OVL}" config agentgateway 2>&1 \
  | sed -E 's/^([[:space:]]*[A-Za-z0-9_]*(TOKEN|PASSWORD|SECRET|PASS|KEY)[A-Za-z0-9_]*:).*/\1 <redacted>/' \
  > "${OUT}/effective_service.yaml" || true
docker inspect "$(docker compose -f "${CF}" ps -q agentgateway)" \
  --format '{{.Config.Image}} {{.Image}}' > "${OUT}/container_image.txt" 2>&1 || true

ready=0
for i in $(seq 1 30); do
  if curl -fsS -o /dev/null -X POST "${GATEWAY}" -H 'content-type: application/json' \
       -H 'accept: application/json, text/event-stream' \
       --data '{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' 2>/dev/null \
     && curl -sS -o /dev/null "${ADMIN}/" 2>/dev/null; then ready=1; break; fi
  sleep 2
done
[ "${ready}" = 1 ] || { echo "agentgateway or its admin API not answering"; docker compose -f "${CF}" logs --tail=60 agentgateway > "${OUT}/agentgateway.log" 2>&1; exit 1; }
echo "   gateway ${GATEWAY}; admin ${ADMIN}"

echo "== start agentgateway decision trace (follow 30m, all requests)"
curl -sS -N -X POST "${ADMIN}/debug/trace?follow=30m" > "${OUT}/agw_trace.sse" 2> "${OUT}/agw_trace.curl.err" &
TRACE_PID=$!
sleep 3

echo "== run the frozen witness suite through agentgateway (family agentgateway-pdp; not counted)"
GATEWAY_URL="${GATEWAY}" GITEA_MCP_URL="${GITEA_MCP}" GITEA_TOKEN_U="${GITEA_TOKEN_U:-}" \
  GITEA_SHARED_TOKEN="${GITEA_SHARED_TOKEN:-${GITEA_ACCESS_TOKEN:-}}" \
  PILOT_CF="${CF}" PILOT_RESULTS_DIR="${OUT}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.smoke \
    --family agentgateway-${TAG} --suite "${SUITE}" \
    --gateway-url "${GATEWAY}" --direct-url "${GITEA_MCP}/mcp"
rc=$?
sleep 3
kill "${TRACE_PID}" >/dev/null 2>&1 || true; TRACE_PID=""
docker compose -f "${CF}" logs --tail=400 agentgateway > "${OUT}/agentgateway.log" 2>&1 || true
sha256sum "${POLICY}" "${SUITE}" > "${OUT}/inputs_after.sha256"
cmp -s "${OUT}/inputs_before.sha256" "${OUT}/inputs_after.sha256" \
  && echo "   frozen policy + suite unchanged" || { echo "FROZEN INPUT CHANGED during capture"; rc=1; }
echo "   trace events: $(grep -c '^data: ' "${OUT}/agw_trace.sse" 2>/dev/null || echo 0);" \
     "authorizationResult: $(grep -c '"authorizationResult"' "${OUT}/agw_trace.sse" 2>/dev/null || echo 0)"
exit "${rc}"
