#!/usr/bin/env bash
# capture_schema.sh — capture gitea-mcp's real tool schema (the 54-tool list) by
# calling tools/list directly (gateway-independent; high-confidence capture). The
# schema is what the benign-call spec and the blind-authored policy are written
# against, so it is the first thing to capture (v0.2.0).
#
# Prereq: backends + mcp profiles up (gitea-mcp in HTTP mode on :8080), and .env
# optionally has GITEA_ADMIN_TOKEN (tools/list usually needs no object perms, but a
# token is passed if present, since gitea-mcp uses credential passthrough).
#
# Writes <results>/capture/tools_schema.json (or mcp_error.json on failure).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/capture}"
OUT="${RESULTS}/capture"
mkdir -p "${OUT}"
MCP_URL="${GITEA_MCP_URL:-http://127.0.0.1:8080}/mcp"
HEALTH="${GITEA_MCP_URL:-http://127.0.0.1:8080}/healthz"

echo "== waiting for gitea-mcp health at ${HEALTH}"
t=0
until curl -fsS -o /dev/null "${HEALTH}" 2>/dev/null; do
  [ "${t}" -ge "${HC_WAIT_MCP:-120}" ] && { echo "gitea-mcp not healthy after ${t}s"; break; }
  sleep 3; t=$((t + 3))
done

echo "== tools/list -> ${OUT}/tools_schema.json"
export MCP_BEARER="${GITEA_ADMIN_TOKEN:-}"
env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.capture.mcp_probe \
    --list --url "${MCP_URL}" --out "${OUT}"
rc=$?

if [ -f "${OUT}/tools_schema.json" ]; then
  n=$(python3 -c "import json,sys;print(len(json.load(open(sys.argv[1])).get('tools',[])))" \
        "${OUT}/tools_schema.json" 2>/dev/null || echo '?')
  echo "== captured ${n} tools"
  # surface the issue/repo tool names, which the benign call + blind policy need
  python3 -c "
import json,sys
t=json.load(open(sys.argv[1])).get('tools',[])
names=[x.get('name','') for x in t]
rel=[x for x in names if any(k in x for k in ('issue','repo','file','content'))]
print('   object-ish tools:', ', '.join(sorted(rel)[:25]))" "${OUT}/tools_schema.json" || true
fi
exit "${rc}"
