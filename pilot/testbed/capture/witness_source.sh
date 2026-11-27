#!/usr/bin/env bash
# witness_source.sh — run the witness suite under cfg-source (a source-side agent-scope guard
# in front of gitea-mcp), NOT through a gateway PEP. Decision B baseline: if a (P) that survives
# cfg-PEP-bestsafe DISAPPEARS here, the cause is the enforcement location / projection.
# Writes results/witness-source/smoke/smoke_<family>.json.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
[ -f "${ROOT}/secrets/tokens.env" ] && { set -a; . "${ROOT}/secrets/tokens.env"; set +a; }
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/witness-source}"
CF="${ROOT}/testbed/docker-compose.yml"
export COMPOSE_PROFILES="backends,mcp"
GITEA_MCP="${GITEA_MCP_URL:-http://127.0.0.1:8080}"
SUITE="${PILOT_SUITE:-${ROOT}/testbed/policies/witness_suite.json}"
FAMILY="${PILOT_FAMILY:-source}"

echo "== ensure gitea-mcp up (shared credential)"
docker compose -f "${CF}" up -d gitea-mcp >/dev/null 2>&1 || true
sleep 3

echo "== run witness suite under cfg-source (agent-scope guard, no gateway)"
GITEA_MCP_URL="${GITEA_MCP}" GITEA_TOKEN_U="${GITEA_TOKEN_U:-}" \
  GITEA_SHARED_TOKEN="${GITEA_SHARED_TOKEN:-${GITEA_ACCESS_TOKEN:-}}" \
  PILOT_CF="${CF}" PILOT_RESULTS_DIR="${RESULTS}" PILOT_ENFORCEMENT="source" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.smoke \
    --family "${FAMILY}" --suite "${SUITE}" --enforcement source \
    --gateway-url "${GITEA_MCP}/mcp" --direct-url "${GITEA_MCP}/mcp"
