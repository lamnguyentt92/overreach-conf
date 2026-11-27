#!/usr/bin/env bash
# nc_witness_probe.sh — diagnostic: dump what the Nextcloud witness-candidate tools return
# (via the svc-credential nextcloud-mcp), to design the oracle ref matcher + witnesses.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/nc-probe}"
CF="${ROOT}/testbed/docker-compose.yml"
NC_MCP="${NEXTCLOUD_MCP_URL:-http://127.0.0.1:8082}"

echo "== ensure nextcloud up, then FORCE-RECREATE nextcloud-mcp (picks up the svc BasicAuth"
echo "   credential from compose; the MCP must authenticate as svc — the P_dep account the"
echo "   seed grants the shares to — NOT admin, which is not a WebDAV superuser)"
COMPOSE_PROFILES="backends,mcp-nc" docker compose -f "${CF}" up -d pg-nextcloud nextcloud >/dev/null 2>&1 || true
COMPOSE_PROFILES="backends,mcp-nc" docker compose -f "${CF}" up -d --force-recreate nextcloud-mcp >/dev/null 2>&1 || true
for i in $(seq 1 30); do
  [ "$(curl -sS -m 5 -o /dev/null -w '%{http_code}' "${NC_MCP}/health/ready" 2>/dev/null)" = "200" ] && break
  sleep 2
done

echo "== probe Nextcloud witness-candidate tools (as svc, via MCP)"
MCP_URL="${NC_MCP}/mcp" PILOT_RESULTS_DIR="${RESULTS}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.nc_probe
