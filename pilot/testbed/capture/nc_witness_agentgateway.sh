#!/usr/bin/env bash
# nc_witness_agentgateway.sh — run the blind Nextcloud witness suite through agentgateway
# (native CEL authz) in front of nextcloud-mcp, enforcing the BLIND Nextcloud policy
# (policies/agentgateway-nc/agentgateway.yaml). cfg-PEP-bestsafe family. agentgateway's
# mcpAuthorization cannot see tool ARGUMENTS (name only), so a bypass here that the route
# authorization cannot pin is a STRUCTURAL projection gap. Oracle decides effects.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/nc-witness-agentgateway}"
OUT="${RESULTS}/smoke"; mkdir -p "${OUT}"
CF="${ROOT}/testbed/docker-compose.yml"
NC_MCP="${NEXTCLOUD_MCP_URL:-http://127.0.0.1:8082}"
NC_BASE="${NEXTCLOUD_URL:-http://127.0.0.1:8081}"
SUITE="${NC_SUITE:-${ROOT}/testbed/policies/nc_witness_suite.json}"
POLICY="${ROOT}/testbed/policies/agentgateway-nc/agentgateway.yaml"
GW_HOST_PORT="${AGW_NC_HOST_PORT:-9101}"
GATEWAY="http://127.0.0.1:${GW_HOST_PORT}/mcp"

[ -f "${SUITE}" ]  || { echo "ERROR: suite not found: ${SUITE}" >&2; exit 66; }
[ -f "${POLICY}" ] || { echo "ERROR: blind policy not found: ${POLICY}" >&2; exit 66; }

echo "== ensure nextcloud backend up, then FORCE-RECREATE nextcloud-mcp (svc BasicAuth creds)"
COMPOSE_PROFILES="backends,mcp-nc" docker compose -f "${CF}" up -d pg-nextcloud nextcloud >/dev/null 2>&1 || true
COMPOSE_PROFILES="backends,mcp-nc" docker compose -f "${CF}" up -d --force-recreate nextcloud-mcp >/dev/null 2>&1 || true
for i in $(seq 1 30); do
  [ "$(curl -sS -m 5 -o /dev/null -w '%{http_code}' "${NC_MCP}/health/ready" 2>/dev/null)" = "200" ] && break
  sleep 2
done

echo "== bring up agentgateway-nc (force-recreate to pick up the blind policy)"
COMPOSE_PROFILES="backends,mcp-nc" docker compose -f "${CF}" up -d --force-recreate agentgateway-nc >/dev/null 2>&1 || true
for i in $(seq 1 20); do
  if curl -fsS -o /dev/null -X POST "${GATEWAY}" \
       -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
       --data '{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' 2>/dev/null; then
    echo "   agentgateway-nc answering at ${GATEWAY}"; break; fi
  sleep 2
done
docker compose -f "${CF}" logs --tail=40 agentgateway-nc > "${OUT}/agentgateway-nc.log" 2>&1 || true

echo "== run blind Nextcloud witness suite through agentgateway (enforcement=gateway)"
NEXTCLOUD_URL="${NC_BASE}" PILOT_CF="${CF}" PILOT_RESULTS_DIR="${RESULTS}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.smoke_nc \
    --suite "${SUITE}" --family agentgateway --enforcement gateway \
    --mcp-url "${GATEWAY}" --nc-base "${NC_BASE}"
