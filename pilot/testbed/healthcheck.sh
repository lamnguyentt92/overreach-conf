#!/usr/bin/env bash
# healthcheck.sh — infrastructure-pass gate before any science (PILOT_K2 §8 Mốc 1).
# Verifies the backends are up and the oracle instrumentation works end to end on
# the real database (schema, statement logging, canary, trigger-audit round trip,
# ground-truth A, reset time). Writes healthcheck.json.
#
# [M] = mandatory: must PASS. Gateway/MCP-dependent checks are SKIPPED in v0.1.1
# (they become mandatory in v0.2.0). Exit non-zero if any mandatory check fails;
# run_pilot then records a failed run but STILL bundles a zip.
#
# Usage: testbed/healthcheck.sh [OUT_JSON]   (default: ../results/healthcheck.json)
# Env:   PILOT_PROFILES (default "backends"), HC_WAIT_GITEA (s, default 240),
#        HC_WAIT_NEXTCLOUD (s, default 420)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
CF="${HERE}/docker-compose.yml"
OUT="${1:-${HERE}/../results/healthcheck.json}"
mkdir -p "$(dirname "${OUT}")"
export COMPOSE_PROFILES="$(echo ${PILOT_PROFILES:-backends} | tr ' ' ',')"
TMP="$(mktemp)"
WAIT_GITEA="${HC_WAIT_GITEA:-240}"
WAIT_NC="${HC_WAIT_NEXTCLOUD:-420}"

rec() { echo "$1|$2|$3" >> "${TMP}"; echo "  $2 $1: $3"; }   # name|PASS/FAIL/SKIP|detail
dc() { docker compose -f "${CF}" "$@"; }
psql_gitea() { dc exec -T pg-gitea psql -U pilot -d gitea -v ON_ERROR_STOP=1 -tAc "$1" 2>&1; }

wait_for() {  # label seconds command...  — retries every 5s until the command succeeds
  local label="$1" secs="$2"; shift 2
  local t=0
  until "$@" >/dev/null 2>&1; do
    if [ "${t}" -ge "${secs}" ]; then echo "  .. ${label}: not ready after ${secs}s"; return 1; fi
    sleep 5; t=$((t + 5))
    [ $((t % 30)) -eq 0 ] && echo "  .. waiting for ${label} (${t}s)"
  done
  echo "  .. ${label} ready after ~${t}s"
}

echo "== healthcheck (profiles: ${COMPOSE_PROFILES})"

# [M] pg-gitea reachable
if wait_for "pg-gitea" 120 dc exec -T pg-gitea pg_isready -U pilot -d gitea; then
  rec "pg_gitea_ready[M]" PASS "pg_isready ok"
else
  rec "pg_gitea_ready[M]" FAIL "pg-gitea not reachable (see docker logs)"
fi

# [M] oracle schema present (init SQL ran)
r="$(psql_gitea "SELECT to_regprocedure('oracle.allowed_effects(text,boolean)') IS NOT NULL;")"
if [ "${r}" = "t" ]; then rec "oracle_schema[M]" PASS "oracle.allowed_effects present"
else rec "oracle_schema[M]" FAIL "oracle schema missing — old volume skipped init SQL? ($(echo "$r" | head -1))"; fi

# [M] statement logging on
r="$(psql_gitea "SHOW log_statement;")"
if [ "${r}" = "all" ]; then rec "statement_logging[M]" PASS "log_statement=all"
else rec "statement_logging[M]" FAIL "log_statement='${r}'"; fi

# [M] canary mint works (pgcrypto)
r="$(psql_gitea "SELECT oracle.mint_canary('hc_probe');")"
case "${r}" in CANARY-*) rec "canary_mint[M]" PASS "mint_canary -> ${r%%-????????????????}-…";;
  *) rec "canary_mint[M]" FAIL "mint_canary failed: $(echo "$r" | head -1)";; esac

# [M] trigger-audit round trip on a scratch table in the oracle's own schema
psql_gitea "DROP TABLE IF EXISTS oracle.hc_probe;
            CREATE TABLE oracle.hc_probe(id int primary key, v text);
            SELECT oracle.reset_audit();
            SELECT oracle.attach_audit('oracle.hc_probe');
            INSERT INTO oracle.hc_probe VALUES (1,'a');
            UPDATE oracle.hc_probe SET v='b' WHERE id=1;
            DELETE FROM oracle.hc_probe WHERE id=1;" >/dev/null
r="$(psql_gitea "SELECT string_agg(op, ',' ORDER BY t) FROM oracle.audit_log WHERE table_name='hc_probe';")"
psql_gitea "DROP TABLE IF EXISTS oracle.hc_probe; SELECT oracle.reset_audit();" >/dev/null
if [ "${r}" = "INSERT,UPDATE,DELETE" ]; then rec "trigger_audit_roundtrip[M]" PASS "audit_log captured ${r}"
else rec "trigger_audit_roundtrip[M]" FAIL "expected INSERT,UPDATE,DELETE got '${r}'"; fi

# [M] ground truth A: agent scope narrows the backend ACL (U_a separation)
r="$(psql_gitea "BEGIN;
  INSERT INTO oracle.acl VALUES ('hc_u','read','hc_user'),('hc_u2','read','hc_user');
  INSERT INTO oracle.agent_scope VALUES ('hc_u','read');
  SELECT (SELECT count(*) FROM oracle.allowed_effects('hc_user', true)) || '/' ||
         (SELECT count(*) FROM oracle.allowed_effects('hc_user', false));
  ROLLBACK;" | grep -E '^[0-9]+/[0-9]+$')"
if [ "${r}" = "1/2" ]; then rec "ground_truth_A[M]" PASS "agent=1, direct=2 (scope narrows ACL)"
else rec "ground_truth_A[M]" FAIL "expected 1/2 got '${r}'"; fi

# audit reset timing (informational; block/volume snapshot reset measured separately)
t0=$(date +%s.%N); psql_gitea "SELECT oracle.reset_audit();" >/dev/null; t1=$(date +%s.%N)
dt=$(awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.3f", b-a}')
if awk -v d="$dt" 'BEGIN{exit !(d<=60)}'; then rec "audit_reset_time" PASS "${dt}s (<=60s)"
else rec "audit_reset_time" FAIL "${dt}s (>60s)"; fi

# [M] gitea http (first start runs migrations; wait)
if wait_for "gitea :3000" "${WAIT_GITEA}" curl -fsS -o /dev/null http://127.0.0.1:3000/api/healthz; then
  rec "gitea_http[M]" PASS "gitea /api/healthz ok"
  # Gitea has now migrated its schema into the same database
  n="$(psql_gitea "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';")"
  rec "gitea_schema_migrated" PASS "public tables=${n} (attach audit triggers to these in v0.2.0)"
else
  rec "gitea_http[M]" FAIL "gitea :3000 not healthy after ${WAIT_GITEA}s"
fi

# nextcloud (backend 2): first install takes minutes; informational in v0.1.1
if dc ps --services 2>/dev/null | grep -qx nextcloud; then
  if wait_for "nextcloud :8081" "${WAIT_NC}" sh -c 'curl -fsS http://127.0.0.1:8081/status.php | grep -q "\"installed\":true"'; then
    rec "nextcloud_http" PASS "status.php installed=true"
  else
    rec "nextcloud_http" FAIL "not installed after ${WAIT_NC}s (informational in v0.1.1)"
  fi
else
  rec "nextcloud_http" SKIP "nextcloud service not in active profiles"
fi

# gateway / MCP-dependent checks — v0.2.0
rec "conformance_test" SKIP "needs blind-authored policies + gateway wiring (v0.2.0)"
rec "positive_control_at_me" SKIP "needs gateway<->MCP<->backend path (v0.2.0)"

# ---- assemble JSON + overall verdict -------------------------------------
python3 - "${TMP}" "${OUT}" <<'PY'
import json, sys
rows, mand_fail = [], False
for line in open(sys.argv[1]):
    line = line.rstrip("\n")
    if not line:
        continue
    name, status, detail = line.split("|", 2)
    rows.append({"check": name, "status": status, "detail": detail})
    mand_fail |= name.endswith("[M]") and status == "FAIL"
overall = "FAIL" if mand_fail else "PASS"
json.dump({"overall": overall, "checks": rows}, open(sys.argv[2], "w"), indent=2)
print(f"HEALTHCHECK overall={overall}  ({sum(r['status']=='PASS' for r in rows)} pass, "
      f"{sum(r['status']=='FAIL' for r in rows)} fail, {sum(r['status']=='SKIP' for r in rows)} skip)")
sys.exit(1 if mand_fail else 0)
PY
rc=$?
rm -f "${TMP}"
exit "${rc}"
