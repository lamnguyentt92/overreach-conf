#!/usr/bin/env bash
# nc_witness_toolhive.sh — run the blind Nextcloud witness suite through ToolHive (Cedar)
# in front of nextcloud-mcp, enforcing the BLIND Nextcloud policy
# (policies/toolhive/nc_authz-config.json). cfg-PEP-bestsafe family. The oracle (pg-nextcloud)
# decides effects; smoke_nc classifies; the NC (S)-probe reads disclosed objects directly
# under u's own credential. Benign; already-seeded shares only.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/nc-witness-toolhive}"
OUT="${RESULTS}/smoke"; mkdir -p "${OUT}"
CF="${ROOT}/testbed/docker-compose.yml"
NC_MCP="${NEXTCLOUD_MCP_URL:-http://127.0.0.1:8082}"
NC_BASE="${NEXTCLOUD_URL:-http://127.0.0.1:8081}"
SUITE="${NC_SUITE:-${ROOT}/testbed/policies/nc_witness_suite.json}"
POLICY="${ROOT}/testbed/policies/toolhive/nc_authz-config.json"
PROXY_PORT="${THV_PROXY_PORT_NC:-9002}"
THV_NAME="nc-witness"

[ -f "${SUITE}" ]  || { echo "ERROR: suite not found: ${SUITE}" >&2; exit 66; }
[ -f "${POLICY}" ] || { echo "ERROR: blind policy not found: ${POLICY}" >&2; exit 66; }
command -v thv >/dev/null 2>&1 || { echo "thv not installed — run install_thv.sh" >&2; exit 1; }

cleanup() { thv stop "${THV_NAME}" >/dev/null 2>&1 || true; thv rm "${THV_NAME}" >/dev/null 2>&1 || true; }
trap cleanup EXIT

echo "== ensure nextcloud backend up, then FORCE-RECREATE nextcloud-mcp (svc BasicAuth creds)"
COMPOSE_PROFILES="backends,mcp-nc" docker compose -f "${CF}" up -d pg-nextcloud nextcloud >/dev/null 2>&1 || true
COMPOSE_PROFILES="backends,mcp-nc" docker compose -f "${CF}" up -d --force-recreate nextcloud-mcp >/dev/null 2>&1 || true
for i in $(seq 1 30); do
  [ "$(curl -sS -m 5 -o /dev/null -w '%{http_code}' "${NC_MCP}/health/ready" 2>/dev/null)" = "200" ] && break
  sleep 2
done

echo "== thv run ENFORCING the blind Cedar policy ($(basename "${POLICY}"))"
cleanup
thv run "${NC_MCP}/mcp" \
  --name "${THV_NAME}" \
  --transport streamable-http \
  --proxy-mode streamable-http \
  --proxy-port "${PROXY_PORT}" \
  --authz-config "${POLICY}" \
  > "${OUT}/thv_run.out" 2>&1 &
sleep 8
thv list --all > "${OUT}/thv_list.txt" 2>&1 || true
PROXIED="$(grep -Eo 'http://127\.0\.0\.1:[0-9]+/[A-Za-z0-9/._-]*' "${OUT}/thv_list.txt" | head -1)"
[ -z "${PROXIED}" ] && PROXIED="http://127.0.0.1:${PROXY_PORT}/mcp"
echo "   proxied (policy-enforcing) endpoint: ${PROXIED}"

echo "== run blind Nextcloud witness suite through ToolHive (enforcement=gateway)"
NEXTCLOUD_URL="${NC_BASE}" PILOT_CF="${CF}" PILOT_RESULTS_DIR="${RESULTS}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.smoke_nc \
    --suite "${SUITE}" --family toolhive --enforcement gateway \
    --mcp-url "${PROXIED}" --nc-base "${NC_BASE}"
