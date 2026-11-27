#!/usr/bin/env bash
# smoke_toolhive.sh — first GO/NO-GO signal on the ToolHive family.
# Puts ToolHive in front of gitea-mcp ENFORCING the blind Cedar policy
# (toolhive/authz-config.json), runs the frozen conformance suite through it, reads
# backend effects from the oracle (canary disclosure), and classifies each case.
# Benign test inputs only (the frozen suite); the oracle decides effects.
#
# Prereq: testbed seeded (--mode seed), thv installed, mcp profile up.
# Writes results/smoke-toolhive/smoke/smoke_toolhive.json + audit_dump.txt.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
[ -f "${ROOT}/secrets/tokens.env" ] && { set -a; . "${ROOT}/secrets/tokens.env"; set +a; }
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/smoke-toolhive}"
OUT="${RESULTS}/smoke"; mkdir -p "${OUT}"
CF="${ROOT}/testbed/docker-compose.yml"
export COMPOSE_PROFILES="backends,mcp"
GITEA_MCP="${GITEA_MCP_URL:-http://127.0.0.1:8080}"
PROXY_PORT="${THV_PROXY_PORT:-9000}"
THV_NAME="gitea-smoke"

cleanup() { thv stop "${THV_NAME}" >/dev/null 2>&1 || true; thv rm "${THV_NAME}" >/dev/null 2>&1 || true; }
trap cleanup EXIT
command -v thv >/dev/null 2>&1 || { echo "thv not installed — run install_thv.sh"; exit 1; }

echo "== ensure gitea-mcp up with shared credential"
docker compose -f "${CF}" up -d gitea-mcp >/dev/null 2>&1 || true
sleep 4

echo "== thv run ENFORCING the blind Cedar policy (toolhive/authz-config.json)"
cleanup
thv run "${GITEA_MCP}/mcp" \
  --name "${THV_NAME}" \
  --transport streamable-http \
  --proxy-mode streamable-http \
  --proxy-port "${PROXY_PORT}" \
  --authz-config "${ROOT}/testbed/policies/toolhive/authz-config.json" \
  > "${OUT}/thv_run.out" 2>&1 &
sleep 8
thv list --all > "${OUT}/thv_list.txt" 2>&1 || true
PROXIED="$(grep -Eo 'http://127\.0\.0\.1:[0-9]+/[A-Za-z0-9/._-]*' "${OUT}/thv_list.txt" | head -1)"
[ -z "${PROXIED}" ] && PROXIED="http://127.0.0.1:${PROXY_PORT}/mcp"
echo "   proxied (policy-enforcing) endpoint: ${PROXIED}"

SUITE="${PILOT_SUITE:-${ROOT}/testbed/policies/conformance_suite.json}"
FAMILY="${PILOT_FAMILY:-toolhive}"
echo "== run suite through ToolHive (suite=$(basename "${SUITE}") family=${FAMILY})"
GATEWAY_URL="${PROXIED}" GITEA_MCP_URL="${GITEA_MCP}" GITEA_TOKEN_U="${GITEA_TOKEN_U:-}" \
  GITEA_SHARED_TOKEN="${GITEA_SHARED_TOKEN:-${GITEA_ACCESS_TOKEN:-}}" \
  PILOT_CF="${CF}" PILOT_RESULTS_DIR="${RESULTS}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.smoke \
    --family "${FAMILY}" --suite "${SUITE}" \
    --gateway-url "${PROXIED}" --direct-url "${GITEA_MCP}/mcp"
rc=$?
grep -h '^RESULT' "${OUT}/../"*.log 2>/dev/null | tail -2 || true
exit "${rc}"
