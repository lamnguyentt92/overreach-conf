#!/usr/bin/env bash
# capture_pdp.sh — capture the authorization request ToolHive emits for ONE benign,
# authorized call (the witness-pair instrument, PILOT_K2 §6.3). It puts ToolHive in
# front of the already-running gitea-mcp (HTTP), points ToolHive's external HTTP PDP
# at the local pdp_recorder, and makes the benign call from benign_call.json
# (read u's own issue — inside A(u)). The recorder logs the request and allows it.
#
# This is benign-path only: no violating call, no policy logic. It reveals the real
# PORC/args shape so the (later, blind-authored) policy and the witness comparison
# can be written against reality.
#
# Prereq: `thv` installed (testbed/capture/install_thv.sh), and the mcp profile up
# (gitea-mcp HTTP on :8080). Writes results/capture/capture/pdp_requests.jsonl and
# the probe's call_result.json.
#
# VERIFY: the exact `thv run` flags for proxying a remote streamable-HTTP MCP server
# and the proxied endpoint port are confirmed on the VM; this script logs thv's own
# output so a flag mismatch is diagnosable from the bundle.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/capture}"
OUT="${RESULTS}/capture"; mkdir -p "${OUT}"
GITEA_MCP="${GITEA_MCP_URL:-http://127.0.0.1:8080}/mcp"
PDP_PORT="${PDP_PORT:-8701}"
PROXY_PORT="${THV_PROXY_PORT:-9000}"
RECORD="${OUT}/pdp_requests.jsonl"
THV_NAME="gitea-capture"

cleanup() {
  [ -n "${REC_PID:-}" ] && kill "${REC_PID}" 2>/dev/null || true
  thv stop "${THV_NAME}" >/dev/null 2>&1 || true
  thv rm "${THV_NAME}" >/dev/null 2>&1 || true
}
trap cleanup EXIT

command -v thv >/dev/null 2>&1 || { echo "thv not installed — run testbed/capture/install_thv.sh"; exit 1; }

# Ensure gitea-mcp is running with the CURRENT shared credential from .env (the
# seed writes GITEA_ACCESS_TOKEN there). compose recreates the container if the env
# changed; this is robust even when the compose_up step was skipped by resume.
CF="${ROOT}/testbed/docker-compose.yml"
export COMPOSE_PROFILES="backends,mcp"
echo "== ensure gitea-mcp has the current shared credential (GITEA_ACCESS_TOKEN set: $([ -n "${GITEA_ACCESS_TOKEN:-}" ] && echo yes || echo no))"
docker compose -f "${CF}" up -d gitea-mcp >/dev/null 2>&1 || true
sleep 4

echo "== start pdp_recorder on :${PDP_PORT} -> ${RECORD}"
PDP_PORT="${PDP_PORT}" PDP_RECORD_FILE="${RECORD}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.capture.pdp_recorder \
  > "${OUT}/pdp_recorder.out" 2>&1 &
REC_PID=$!
sleep 2
curl -fsS -o /dev/null "http://127.0.0.1:${PDP_PORT}/health" 2>/dev/null \
  && echo "   recorder healthy" || echo "   WARN recorder health probe failed"

echo "== thv run (ToolHive in front of gitea-mcp) with external PDP"
# Proxy the already-running gitea-mcp; attach the httpv1 authz-config (-> recorder).
thv run "${GITEA_MCP}" \
  --name "${THV_NAME}" \
  --transport streamable-http \
  --proxy-mode streamable-http \
  --proxy-port "${PROXY_PORT}" \
  --authz-config "${HERE}/toolhive-httpv1-pdp.json" \
  > "${OUT}/thv_run.out" 2>&1 &
# Give thv time to start its proxy; then discover the proxied URL from `thv list`.
sleep 8
thv list --all > "${OUT}/thv_list.txt" 2>&1 || true
PROXIED="$(grep -Eo 'http://127\.0\.0\.1:[0-9]+/[A-Za-z0-9/._-]*' "${OUT}/thv_list.txt" | head -1)"
[ -z "${PROXIED}" ] && PROXIED="http://127.0.0.1:${PROXY_PORT}/mcp"
echo "   proxied endpoint: ${PROXIED}"

echo "== benign call through ToolHive -> ${OUT}/call_result.json"
MCP_BEARER="${GITEA_ADMIN_TOKEN:-}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.capture.mcp_probe \
  --call "${HERE}/benign_call.json" --url "${PROXIED}" --out "${OUT}"
rc=$?

sleep 1
n=$( [ -f "${RECORD}" ] && wc -l < "${RECORD}" || echo 0 )
echo "== captured ${n} PDP request line(s) in pdp_requests.jsonl"
[ "${n}" -gt 0 ] && echo "   (this is the witness-pair material: the request ToolHive sent the PDP)"
exit "${rc}"
