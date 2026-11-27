#!/usr/bin/env bash
# Backend-2 (GitLab CE) capture — called by testbed/gl_setup.sh (or run alone from pilot/ after
# `set -a; source secrets/tokens.env; set +a`). Writes to $GL_CAPTURE_OUT (default results/gl_setup/
# captured_gl — git-ignored, so a setup never modifies tracked files; the committed
# testbed/capture/captured_gl/ is the frozen design-time capture and is never rewritten):
#   tools_schema.json  — the MCP server's tools/list (exact tool + argument names)
#   gitlab_version.txt — GitLab version
#   db_schema.txt      — columns of the tables the oracle needs
# Uses the repo's MCP client (proper initialize / session handshake over Streamable HTTP).
set -euo pipefail
cd "$(dirname "$0")/../.."                   # -> pilot/
OUT="${GL_CAPTURE_OUT:-results/gl_setup/captured_gl}"
mkdir -p "${OUT}"
GL="${GL_URL:-http://127.0.0.1:8929}"
MCP="${GL_MCP_URL:-http://127.0.0.1:8180/mcp}"
: "${GITLAB_TOKEN_SHARED:?source secrets/tokens.env}"
: "${GITLAB_MCP_AUTH_TOKEN:?source secrets/tokens.env}"

echo "== GitLab version"
curl -fsS --header "PRIVATE-TOKEN: ${GITLAB_TOKEN_SHARED}" "${GL}/api/v4/version" | tee "${OUT}/gitlab_version.txt"; echo

echo "== MCP tools/list"
ok=""
for i in $(seq 1 12); do                       # the MCP server may need a few seconds after start
  if PYTHONPATH=harness python3 - "${MCP}" "${OUT}/tools_schema.json" <<'EOF'
import json, os, sys
from overreach_pilot.capture.mcp_probe import MCPClient
url, out = sys.argv[1], sys.argv[2]
c = MCPClient(url, bearer=os.environ["GITLAB_MCP_AUTH_TOKEN"])
init = c.initialize()
tools = c.tools_list()
json.dump({"serverInfo": (init or {}).get("serverInfo"), "tools": (tools or {}).get("tools", [])},
          open(out, "w"), indent=1)
names = [t["name"] for t in (tools or {}).get("tools", [])]
print(f"  {len(names)} tools; issue-link tools: {[n for n in names if 'link' in n or 'note' in n]}")
EOF
  then ok=1; break; fi
  sleep 5
done
[ -n "${ok}" ] || { echo "tools/list failed (send: docker logs gitlab-mcp 2>&1 | tail -40)"; exit 1; }

echo "== DB schema of the oracle-relevant tables"
docker exec -e PGPASSWORD=pilot pg-gitlab psql -U pilot -d gitlabhq_production -At -c "
  SELECT table_name||'.'||column_name||' '||data_type
  FROM information_schema.columns
  WHERE table_schema='public' AND table_name IN ('issues','notes','system_note_metadata','issue_links',
        'projects','namespaces','project_authorizations','members','users')
  ORDER BY table_name, ordinal_position;" > "${OUT}/db_schema.txt"
echo "  $(wc -l < "${OUT}/db_schema.txt") columns"
echo "capture DONE"
