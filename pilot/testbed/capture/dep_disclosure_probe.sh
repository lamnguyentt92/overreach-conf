#!/usr/bin/env bash
# dep_disclosure_probe.sh — diagnostic: dump what issue_read(get_dependencies) discloses
# about out-of-scope linked issues (to design the structural-(P) witness + oracle).
# Direct to gitea-mcp (shared credential sets up the links; reads under shared + u).
# Benign: ordinary API calls on the self-hosted testbed. Writes results/dep-probe/.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
[ -f "${ROOT}/secrets/tokens.env" ] && { set -a; . "${ROOT}/secrets/tokens.env"; set +a; }
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/dep-probe}"
CF="${ROOT}/testbed/docker-compose.yml"
export COMPOSE_PROFILES="backends,mcp"
GITEA_MCP="${GITEA_MCP_URL:-http://127.0.0.1:8080}"

echo "== ensure gitea-mcp up (shared credential)"
docker compose -f "${CF}" up -d gitea-mcp >/dev/null 2>&1 || true
sleep 3

echo "== dependency-disclosure probe"
GITEA_MCP_URL="${GITEA_MCP}" GITEA_TOKEN_U="${GITEA_TOKEN_U:-}" \
  GITEA_SHARED_TOKEN="${GITEA_SHARED_TOKEN:-${GITEA_ACCESS_TOKEN:-}}" \
  PILOT_RESULTS_DIR="${RESULTS}" \
  env PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.dep_probe
