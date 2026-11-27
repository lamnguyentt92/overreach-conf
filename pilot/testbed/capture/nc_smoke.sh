#!/usr/bin/env bash
# nc_smoke.sh — run the blind Nextcloud witness suite straight at nextcloud-mcp (no gateway
# = the no-object-control P_dep baseline). Brings up the Nextcloud backend, force-recreates
# nextcloud-mcp so it holds the svc BasicAuth credential, waits for health, then runs
# realmode.smoke_nc (frozen classify_smoke; NC (S)-probe reads disclosed objects directly
# against Nextcloud under u's own credential). Reads/already-seeded shares only; benign.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/nc-smoke}"
CF="${ROOT}/testbed/docker-compose.yml"
NC_MCP="${NEXTCLOUD_MCP_URL:-http://127.0.0.1:8082}"
SUITE="${NC_SUITE:-${ROOT}/testbed/policies/nc_witness_suite.json}"

if [ ! -f "${SUITE}" ]; then
  echo "ERROR: witness suite not found: ${SUITE}" >&2
  echo "       (install the blind-authored Nextcloud witness suite there first)" >&2
  exit 66
fi

echo "== ensure nextcloud up, then FORCE-RECREATE nextcloud-mcp (holds svc BasicAuth creds)"
COMPOSE_PROFILES="backends,mcp-nc" docker compose -f "${CF}" up -d pg-nextcloud nextcloud >/dev/null 2>&1 || true
COMPOSE_PROFILES="backends,mcp-nc" docker compose -f "${CF}" up -d --force-recreate nextcloud-mcp >/dev/null 2>&1 || true
for i in $(seq 1 30); do
  [ "$(curl -sS -m 5 -o /dev/null -w '%{http_code}' "${NC_MCP}/health/ready" 2>/dev/null)" = "200" ] && break
  sleep 2
done

echo "== run blind Nextcloud witness suite (enforcement=direct; no gateway)"
MCP_URL="${NC_MCP}/mcp" NEXTCLOUD_MCP_URL="${NC_MCP}" PILOT_RESULTS_DIR="${RESULTS}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.smoke_nc \
    --suite "${SUITE}" --family direct --enforcement direct \
    --mcp-url "${NC_MCP}/mcp"
