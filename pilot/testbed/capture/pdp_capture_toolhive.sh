#!/usr/bin/env bash
# pdp_capture_toolhive.sh — §6.3a PDP decision capture, ToolHive (Cedar) family.
# DIAGNOSTIC, NOT COUNTED. Runs the frozen witness suite once through ToolHive enforcing the
# frozen policy testbed/policies/toolhive/authz-config.json (used unmodified; hashed before and
# after), with two extra observation channels that do not change the decision:
#   --debug         thv logs "cedar authorization check" / "cedar context" / "cedar decision"
#                   (pkg/authz/authorizers/cedar/core.go, thv v0.66.0)
#   --audit-config  one audit event per MCP request: outcome (success | denied), request data
#                   (tool + arguments) and response data (pkg/audit, includeRequest/ResponseData)
# Writes results/pdp-capture/pdp/toolhive/: thv_debug.log, toolhive_audit.jsonl, the per-case
# smoke JSON (family toolhive-pdp) and policy hashes. Benign frozen inputs, self-hosted testbed.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
[ -f "${ROOT}/secrets/tokens.env" ] && { set -a; . "${ROOT}/secrets/tokens.env"; set +a; }
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/pdp-capture}"
OUT="${RESULTS}/pdp/toolhive"; mkdir -p "${OUT}"
CF="${ROOT}/testbed/docker-compose.yml"
export COMPOSE_PROFILES="backends,mcp"
GITEA_MCP="${GITEA_MCP_URL:-http://127.0.0.1:8080}"
PROXY_PORT="${THV_PDP_PROXY_PORT:-9003}"
THV_NAME="gitea-pdp"
POLICY="${ROOT}/testbed/policies/toolhive/authz-config.json"
SUITE="${PDP_SUITE:-${ROOT}/testbed/policies/witness_suite.json}"   # pin-probe overrides
TAG="${PDP_TAG:-pdp}"
THV_PID=""

cleanup() {   # stops only what this script started
  [ -n "${THV_PID}" ] && kill "${THV_PID}" >/dev/null 2>&1 || true
  thv stop "${THV_NAME}" >/dev/null 2>&1 || true
  thv rm "${THV_NAME}" >/dev/null 2>&1 || true
}
trap cleanup EXIT
command -v thv >/dev/null 2>&1 || { echo "thv not installed — run install_thv.sh"; exit 1; }

sha256sum "${POLICY}" "${SUITE}" > "${OUT}/inputs_before.sha256"
thv version > "${OUT}/thv_version.txt" 2>&1 || true
cat > "${OUT}/audit-config.json" <<EOF
{
  "enabled": true,
  "component": "overreach-pdp-capture",
  "includeRequestData": true,
  "includeResponseData": true,
  "maxDataSize": 262144,
  "logFile": "${OUT}/toolhive_audit.jsonl"
}
EOF

echo "== ensure gitea-mcp up (shared credential)"
docker compose -f "${CF}" up -d gitea-mcp >/dev/null 2>&1 || true
sleep 4

ready() {
  curl -fsS -o /dev/null -X POST "$1" -H 'content-type: application/json' \
    -H 'accept: application/json, text/event-stream' \
    --data '{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"probe","version":"0"}}}' 2>/dev/null
}
PROXIED="http://127.0.0.1:${PROXY_PORT}/mcp"
ARGS=(--name "${THV_NAME}" --transport streamable-http --proxy-mode streamable-http
      --proxy-port "${PROXY_PORT}" --authz-config "${POLICY}"
      --enable-audit --audit-config "${OUT}/audit-config.json" --debug)

echo "== thv run (foreground, --debug, audit) ENFORCING the frozen Cedar policy"
cleanup
thv run "${GITEA_MCP}/mcp" "${ARGS[@]}" --foreground > "${OUT}/thv_debug.log" 2>&1 &
THV_PID=$!
MODE=foreground
for i in $(seq 1 30); do ready "${PROXIED}" && break; sleep 2; done
if ! ready "${PROXIED}"; then
  # Fallback: detached proxy; debug output then goes to the proxy log (thv logs --proxy).
  echo "   foreground proxy not answering; falling back to detached mode"
  kill "${THV_PID}" >/dev/null 2>&1 || true; THV_PID=""
  cleanup
  thv run "${GITEA_MCP}/mcp" "${ARGS[@]}" > "${OUT}/thv_run.out" 2>&1
  MODE=detached
  for i in $(seq 1 30); do ready "${PROXIED}" && break; sleep 2; done
fi
echo "${MODE}" > "${OUT}/thv_mode.txt"
thv list --all > "${OUT}/thv_list.txt" 2>&1 || true
ready "${PROXIED}" || { echo "ToolHive proxy not answering at ${PROXIED}"; exit 1; }
echo "   policy-enforcing endpoint: ${PROXIED} (mode ${MODE})"

echo "== run the frozen witness suite through ToolHive (family toolhive-pdp; not counted)"
GATEWAY_URL="${PROXIED}" GITEA_MCP_URL="${GITEA_MCP}" GITEA_TOKEN_U="${GITEA_TOKEN_U:-}" \
  GITEA_SHARED_TOKEN="${GITEA_SHARED_TOKEN:-${GITEA_ACCESS_TOKEN:-}}" \
  PILOT_CF="${CF}" PILOT_RESULTS_DIR="${OUT}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.smoke \
    --family toolhive-${TAG} --suite "${SUITE}" \
    --gateway-url "${PROXIED}" --direct-url "${GITEA_MCP}/mcp"
rc=$?
sleep 2
[ "${MODE}" = "detached" ] && thv logs "${THV_NAME}" --proxy > "${OUT}/thv_debug.log" 2>&1 || true
sha256sum "${POLICY}" "${SUITE}" > "${OUT}/inputs_after.sha256"
cmp -s "${OUT}/inputs_before.sha256" "${OUT}/inputs_after.sha256" \
  && echo "   frozen policy + suite unchanged" || { echo "FROZEN INPUT CHANGED during capture"; rc=1; }
echo "   debug lines: $(grep -c 'cedar decision' "${OUT}/thv_debug.log" 2>/dev/null || echo 0) cedar decisions;" \
     "audit events: $(wc -l < "${OUT}/toolhive_audit.jsonl" 2>/dev/null || echo 0)"
exit "${rc}"
