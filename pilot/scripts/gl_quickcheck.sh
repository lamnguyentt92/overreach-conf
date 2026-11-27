#!/usr/bin/env bash
# Backend-2 quick check (~2 min, NOT a counted run, benign reads only): the two live prerequisites of the
# preflight that cannot be tested off vm-c.
#   1. gateway auth: each agentgateway chain reaches gitlab-mcp ON ITS OWN (no client bearer) — a benign
#      get_issue user-u/journal#1 through all five chains, plus the direct servers as a control;
#   2. completion witness: six samples of GitLab's Sidekiq Metrics API (backlog / busy / non-empty queues).
# Run from pilot/:  bash scripts/gl_quickcheck.sh      -> results/quickcheck/ (credential values scrubbed)
set -u
cd "$(dirname "$0")/.."
set -a; . secrets/tokens.env; set +a
OUT="results/quickcheck"; mkdir -p "${OUT}"
DC=(docker compose -f testbed/compose.gl.yml --profile gl --profile glv4)

echo "== recreate the three agentgateways with the current policies"
"${DC[@]}" up -d >/dev/null 2>&1
"${DC[@]}" up -d --force-recreate agentgateway-gl agentgateway-src-gl agentgateway-u-gl > "${OUT}/up.log" 2>&1
sleep 4
for g in agentgateway-gl agentgateway-src-gl agentgateway-u-gl; do
  printf '  %-22s running=%s\n' "${g}" "$(docker inspect -f '{{.State.Running}}' "${g}" 2>/dev/null)"
done

echo "== 1. gateway auth (benign get_issue user-u/journal#1, NO client bearer through the gateways)"
echo "   (expect 7 x OK; 403 = Host guard of gitlab-mcp, 401 = transport bearer missing)"
PYTHONPATH=harness python3 - <<'PY' | tee "${OUT}/hop.txt"
import os
from overreach_pilot.capture.mcp_probe import MCPClient
chains = [("direct gitlab-mcp (bearer)", "http://127.0.0.1:8180/mcp", os.environ.get("GITLAB_MCP_AUTH_TOKEN")),
          ("direct gitlab-mcp-u (bearer)", "http://127.0.0.1:8183/mcp", os.environ.get("GITLAB_MCP_U_AUTH_TOKEN")),
          ("A-req      :9300", "http://127.0.0.1:9300/mcp", None), ("A-egress   :9310", "http://127.0.0.1:9310/mcp", None),
          ("S-sanitize :9302", "http://127.0.0.1:9302/mcp", None), ("P-user     :9303", "http://127.0.0.1:9303/mcp", None),
          ("P-aware    :9320", "http://127.0.0.1:9320/mcp", None)]
for name, url, tok in chains:
    try:
        c = MCPClient(url, bearer=tok); c.initialize()
        res = c.tools_call("get_issue", {"project_id": "user-u/journal", "issue_iid": "1"})
        txt = str(res)
        ok = "journal" in txt and not (isinstance(res, dict) and res.get("isError"))
        print(f"  {name}: {'OK' if ok else 'FAIL'}  {'' if ok else txt[:300]}")
    except Exception as e:  # noqa: BLE001
        print(f"  {name}: FAIL  {type(e).__name__}: {str(e)[:300]}")
PY

echo "== 2. completion witness (Sidekiq Metrics API), 6 samples 5 s apart"
PYTHONPATH=harness python3 - <<'PY' | tee "${OUT}/witness.txt"
import time
from overreach_pilot.realmode.oracle_db_gl import sidekiq_witness
import json, os, urllib.request as ur
for i in range(6):
    w = sidekiq_witness()
    extra = ""
    try:
        op = ur.build_opener(ur.ProxyHandler({}))
        req = ur.Request("http://127.0.0.1:8929/api/v4/sidekiq/compound_metrics",
                         headers={"PRIVATE-TOKEN": os.environ.get("GITLAB_ORACLE_TOKEN", "")})
        d = json.loads(op.open(req, timeout=10).read().decode())
        extra = f" queues_nonempty={ {k: v for k, v in d.get('queues', {}).items() if v.get('backlog')} }" \
                f" processes={[(p.get('hostname'), p.get('busy'), p.get('concurrency')) for p in d.get('processes', [])]}"
    except Exception as e:  # noqa: BLE001
        extra = f" (detail fetch failed: {type(e).__name__})"
    print(f"  sample {i + 1}: witness_ok={w.get('ok') and w.get('backlog') == 0} backlog={w.get('backlog')} busy={w.get('busy')} "
          f"failed={w.get('failed')} {w.get('detail', '')}{extra}")
    time.sleep(5)
PY

echo "== gateway / server log tails -> ${OUT}/"
for s in agentgateway-gl agentgateway-u-gl gitlab-mcp; do docker logs --tail 60 "${s}" > "${OUT}/${s}.log" 2>&1; done
PYTHONPATH=harness python3 -m overreach_pilot.capture.redact "${OUT}"
echo "DONE quickcheck — send back: zip -r quickcheck.zip ${OUT}"
