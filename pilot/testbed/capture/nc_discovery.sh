#!/usr/bin/env bash
# nc_discovery.sh — backend-2 (Nextcloud) discovery. Bring up nextcloud + nextcloud-mcp
# (BasicAuth single-user = P_dep shared credential), wait for /health/ready, then dump the
# real tool surface (tools/list). Pure discovery; no seed, no classification.
# Writes results/nc-discovery/nc-discovery/.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
OUT="${PILOT_RESULTS_DIR:-${ROOT}/results/nc-discovery}/nc-discovery"; mkdir -p "${OUT}"
CF="${ROOT}/testbed/docker-compose.yml"
NC_MCP="${NEXTCLOUD_MCP_URL:-http://127.0.0.1:8082}"

echo "== bring up nextcloud + nextcloud-mcp (force-recreate mcp to apply BasicAuth env/command)"
COMPOSE_PROFILES="backends,mcp-nc" docker compose -f "${CF}" up -d pg-nextcloud nextcloud \
  > "${OUT}/compose_up.log" 2>&1
COMPOSE_PROFILES="backends,mcp-nc" docker compose -f "${CF}" up -d --force-recreate nextcloud-mcp \
  >> "${OUT}/compose_up.log" 2>&1
echo "   (see compose_up.log)"

echo "== wait for nextcloud-mcp /health/ready (up to ~60s)"
ready=""
for i in $(seq 1 30); do
  code="$(curl -sS -m 5 -o /dev/null -w '%{http_code}' "${NC_MCP}/health/ready" 2>/dev/null || true)"
  echo "   [$i] GET /health/ready -> ${code}" >> "${OUT}/health.txt"
  if [ "${code}" = "200" ]; then ready=1; echo "   ready after ~$((i*2))s"; break; fi
  sleep 2
done
[ -z "${ready}" ] && echo "   NOT ready (see health.txt + logs.txt)"

echo "== container status + logs"
docker compose -f "${CF}" ps > "${OUT}/ps.txt" 2>&1 || true
docker compose -f "${CF}" logs --tail=80 nextcloud-mcp > "${OUT}/logs.txt" 2>&1 || true

echo "== dump tools/list (streamable-http /mcp, BasicAuth handled server-side)"
MCP_URL="${NC_MCP}/mcp" PILOT_RESULTS_DIR="${PILOT_RESULTS_DIR:-${ROOT}/results/nc-discovery}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.schema_probe \
  > "${OUT}/tools_dump.txt" 2>&1 || true
echo "--- tools_dump (head) ---"; head -30 "${OUT}/tools_dump.txt" 2>/dev/null | sed 's/^/   /'
echo "== done. Files: compose_up.log, health.txt, ps.txt, logs.txt, tools_dump.txt + tools-schema/tools_schema.json"
