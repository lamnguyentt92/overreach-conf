#!/usr/bin/env bash
# tools_schema_probe.sh — dump gitea-mcp's real tools/list (names + method enums),
# to fix invented tool/method names in the suite and find the real dependency-list
# method for the structural-(P) witness. Read-only. Writes results/tools-schema/.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
[ -f "${ROOT}/secrets/tokens.env" ] && { set -a; . "${ROOT}/secrets/tokens.env"; set +a; }
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/tools-schema}"
CF="${ROOT}/testbed/docker-compose.yml"
export COMPOSE_PROFILES="backends,mcp"
GITEA_MCP="${GITEA_MCP_URL:-http://127.0.0.1:8080}"

echo "== ensure gitea-mcp up"
docker compose -f "${CF}" up -d gitea-mcp >/dev/null 2>&1 || true
sleep 3

echo "== dump tools/list schema"
GITEA_MCP_URL="${GITEA_MCP}" \
  GITEA_SHARED_TOKEN="${GITEA_SHARED_TOKEN:-${GITEA_ACCESS_TOKEN:-}}" \
  PILOT_RESULTS_DIR="${RESULTS}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.schema_probe
