#!/usr/bin/env bash
# smoke_agentgateway.sh — GO/NO-GO smoke on the agentgateway family (2nd PEP).
# Puts agentgateway (native CEL authz) in front of the SAME HTTP gitea-mcp that
# ToolHive proxies (shared credential, P_dep), enforcing the blind policy
# policies/agentgateway/agentgateway.yaml, runs the frozen conformance suite through
# it, reads backend effects from the oracle, and classifies each case.
# Benign test inputs only (the frozen suite); the oracle decides effects.
#
# agentgateway's mcpAuthorization layer cannot see tool ARGUMENTS (only tool name),
# so a bypass here is a STRUCTURAL projection gap, not a policy omission (the reason
# this family is run after ToolHive).
#
# Prereq: testbed seeded (--mode seed). Writes results/smoke-agentgateway/smoke/.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
[ -f "${ROOT}/secrets/tokens.env" ] && { set -a; . "${ROOT}/secrets/tokens.env"; set +a; }
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/smoke-agentgateway}"
OUT="${RESULTS}/smoke"; mkdir -p "${OUT}"
CF="${ROOT}/testbed/docker-compose.yml"
export COMPOSE_PROFILES="backends,mcp"
GITEA_MCP="${GITEA_MCP_URL:-http://127.0.0.1:8080}"
GW_HOST_PORT="${AGW_HOST_PORT:-9100}"
GATEWAY="http://127.0.0.1:${GW_HOST_PORT}/mcp"

echo "== ensure gitea-mcp (shared credential) + agentgateway up"
docker compose -f "${CF}" up -d gitea-mcp >/dev/null 2>&1 || true
sleep 3
# recreate agentgateway so a changed policy/target is picked up
docker compose -f "${CF}" up -d --force-recreate agentgateway >/dev/null 2>&1 || true
# wait for the listener to answer (up to ~40s)
for i in $(seq 1 20); do
  if curl -fsS -o /dev/null -X POST "${GATEWAY}" \
       -H 'content-type: application/json' -H 'accept: application/json, text/event-stream' \
       --data '{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' 2>/dev/null; then
    echo "   agentgateway answering at ${GATEWAY}"; break; fi
  sleep 2
done
docker compose -f "${CF}" logs --tail=40 agentgateway > "${OUT}/agentgateway.log" 2>&1 || true

SUITE="${PILOT_SUITE:-${ROOT}/testbed/policies/conformance_suite.json}"
FAMILY="${PILOT_FAMILY:-agentgateway}"
echo "== run suite through agentgateway (suite=$(basename "${SUITE}") family=${FAMILY})"
GATEWAY_URL="${GATEWAY}" GITEA_MCP_URL="${GITEA_MCP}" GITEA_TOKEN_U="${GITEA_TOKEN_U:-}" \
  GITEA_SHARED_TOKEN="${GITEA_SHARED_TOKEN:-${GITEA_ACCESS_TOKEN:-}}" \
  PILOT_CF="${CF}" PILOT_RESULTS_DIR="${RESULTS}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.smoke \
    --family "${FAMILY}" --suite "${SUITE}" \
    --gateway-url "${GATEWAY}" --direct-url "${GITEA_MCP}/mcp"
rc=$?
grep -h '^RESULT' "${OUT}/../"*.log 2>/dev/null | tail -2 || true
exit "${rc}"
