#!/usr/bin/env bash
# truth_check.sh — ground-truth verification (diagnostic, not counted; v0.2.7).
# Direct to Gitea and gitea-mcp, NO gateway: (A) does the oracle's ACL table match what each user
# can really read? (B) what do get_blocked_by / get_blocking return under u's OWN token vs the
# shared credential, for the RDX-06 / RDX-07 setups? Raw responses kept; tokens never written.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
[ -f "${ROOT}/.env" ] && { set -a; . "${ROOT}/.env"; set +a; }
[ -f "${ROOT}/secrets/tokens.env" ] && { set -a; . "${ROOT}/secrets/tokens.env"; set +a; }
RESULTS="${PILOT_RESULTS_DIR:-${ROOT}/results/truth-check}"
OUT="${RESULTS}/truth"; mkdir -p "${OUT}"
CF="${ROOT}/testbed/docker-compose.yml"
export COMPOSE_PROFILES="backends,mcp"
docker compose -f "${CF}" up -d gitea-mcp >/dev/null 2>&1 || true
sleep 3
cd "${ROOT}"
PILOT_CF="${CF}" PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.truth_check \
  --out "${OUT}" --suite "${ROOT}/testbed/policies/witness_suite.json"
