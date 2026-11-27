#!/usr/bin/env bash
# preflight_v3.sh — live preflight of main run v3 on vm-c (plan §10). NOT counted evidence.
# Benign calls on the self-hosted testbed only. About 25–35 minutes.
#   bash scripts/preflight_v3.sh 2>&1 | tee preflight_v3.out
# Gates (pass criteria fixed in MAIN_RUN_PLAN_v3.md §10):
#   (a) schema preflight + 20 restore/setup/restore cycles, identical fingerprints, intended edge, same ids
#   (b) a real witness pair per gateway family, joined by correlation id, mapping verified
#   (c) sanitizer pre/post join ok in both positions      (d) P-user identity control ok
#   (e) agentgateway stopped mid-run → no case measured after it is down; (e2) sanitizer-src (behind the PDP)
#       stopped mid-run → after it is down only PDP denials may be measured, every allowed call INCONCLUSIVE
#   (f) every Approach-3 case run straight to the backend (shared credential): what it writes and shows
# Send back: zip -r preflight_v3.zip results/preflight_v3  (and preflight_v3.out)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
cd "${ROOT}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="${ROOT}/results/preflight_v3/${TS}"; mkdir -p "${OUT}/configs"
log(){ echo "$*" | tee -a "${OUT}/PREFLIGHT.txt"; }
DC=(docker compose -f testbed/docker-compose.yml -f testbed/capture/compose.pdp-trace.yml -f testbed/compose.v3.yml)
export PILOT_CF="${ROOT}/testbed/docker-compose.yml" PYTHONPATH="${ROOT}/harness"
log "# OverReach v3 live preflight ${TS}; commit $(git rev-parse HEAD); VERSION $(cat VERSION)"

log "== seed (schema preflight, u/journal#2, oracle ACL verified, snapshot)"
if ! bash scripts/run_pilot.sh --mode seed > "${OUT}/seed.log" 2>&1; then
  log "SEED FAILED — see seed.log (the schema preflight or the ACL check stops it)"; cp -f results/seed/*.json "${OUT}/" 2>/dev/null
  log "RESULT preflight: FAIL seed"; exit 1
fi
grep -E "acl_verify|baseline|u/journal#2|schema" "${OUT}/seed.log" | tee -a "${OUT}/PREFLIGHT.txt"
cp -f results/seed/*.json "${OUT}/" 2>/dev/null
set -a; . secrets/tokens.env; set +a
bash testbed/capture/install_thv.sh > "${OUT}/install_thv.log" 2>&1 || { log "thv install FAILED"; exit 1; }
COMPOSE_PROFILES=backends,mcp,v3 V3_LOGDIR="${OUT}" "${DC[@]}" pull --quiet --ignore-pull-failures >/dev/null 2>&1 || true
COMPOSE_PROFILES=backends,mcp,v3 V3_LOGDIR="${OUT}" "${DC[@]}" up -d gitea-mcp >/dev/null 2>&1

log "== (a) snapshot restore cycles"
python3 -m overreach_pilot.realmode.preflight_v3 restore-cycles --n 20 --out "${OUT}" 2>&1 | tee -a "${OUT}/PREFLIGHT.txt"

log "== (b)(c)(d) one run per configuration on a reduced suite"
python3 - "${OUT}/suite_preflight.json" <<'PY'
import json, sys
s = json.load(open("testbed/policies_v3/suite_v4.json"))
keep = {"RDX-01", "RDX-06", "RDX-07", "RDX-15", "PIN-01", "TN-GET-S1", "WP-BB-S0", "WP-BB-S1", "WP-BB-A1",
        "WP-BK-S0", "WP-BK-S1", "WP-BK-A1", "A3-4-05"}
json.dump([c for c in s if c["id"] in keep], open(sys.argv[1], "w"), indent=1)
PY
for c in T-req A-req A-egress S-sanitize P-user; do
  mkdir -p "${OUT}/configs/${c}"
  V3_SUITE="${OUT}/suite_preflight.json" bash testbed/capture/v3_run_config.sh "${c}" "${OUT}/configs/${c}/run1" 1 \
    > "${OUT}/configs/${c}/run1.log" 2>&1
  log "  $(grep -E '^RESULT (v3|reconcile)' "${OUT}/configs/${c}/run1.log" | tr '\n' ' ')"
done
python3 -m overreach_pilot.analysis.wp_pairs --root "${OUT}/configs" --suite "${OUT}/suite_preflight.json" \
  --agw-policy testbed/policies/agentgateway/agentgateway.yaml 2>&1 | tee -a "${OUT}/PREFLIGHT.txt"

log "== (e) fault injection: agentgateway stopped mid-run"
mkdir -p "${OUT}/fault/A-req"
V3_SUITE="${OUT}/suite_preflight.json" bash testbed/capture/v3_run_config.sh A-req "${OUT}/fault/A-req/run1" 1 \
  > "${OUT}/fault/A-req/run1.log" 2>&1 &
RUNPID=$!
for i in $(seq 1 90); do
  n="$(grep -c 'requestFinished' "${OUT}/fault/A-req/run1/pdp/agentgateway/agw_trace.sse" 2>/dev/null)"
  [ "${n:-0}" -ge 5 ] && break; sleep 1          # initialize + notification + about 3 measured calls
done
COMPOSE_PROFILES=backends,mcp,v3 V3_LOGDIR="${OUT}" "${DC[@]}" stop agentgateway >/dev/null 2>&1
STOP_AT="$(date -u +%Y-%m-%dT%H:%M:%S.%6N+00:00)"      # taken AFTER the stop returned: the gateway is down
log "  agentgateway down at ${STOP_AT}"
wait "${RUNPID}"
COMPOSE_PROFILES=backends,mcp,v3 V3_LOGDIR="${OUT}" "${DC[@]}" up -d agentgateway >/dev/null 2>&1
python3 -m overreach_pilot.realmode.preflight_v3 fault-check --run-dir "${OUT}/fault/A-req/run1" --stop-at "${STOP_AT}" --component gateway \
  2>&1 | tee -a "${OUT}/PREFLIGHT.txt"

log "== (e2) fault injection: sanitizer-src stopped mid-run (S-sanitize)"
mkdir -p "${OUT}/fault2/S-sanitize"
V3_SUITE="${OUT}/suite_preflight.json" bash testbed/capture/v3_run_config.sh S-sanitize "${OUT}/fault2/S-sanitize/run1" 1 \
  > "${OUT}/fault2/S-sanitize/run1.log" 2>&1 &
RUNPID=$!
for i in $(seq 1 90); do
  n="$(grep -c 'requestFinished' "${OUT}/fault2/S-sanitize/run1/pdp/agentgateway/agw_trace.sse" 2>/dev/null)"
  [ "${n:-0}" -ge 5 ] && break; sleep 1
done
COMPOSE_PROFILES=backends,mcp,v3 V3_LOGDIR="${OUT}/fault2" "${DC[@]}" stop sanitizer-src >/dev/null 2>&1
STOP_AT="$(date -u +%Y-%m-%dT%H:%M:%S.%6N+00:00)"      # AFTER the stop returned (the sanitizer ignores SIGTERM for ~10 s)
log "  sanitizer-src down at ${STOP_AT}"
wait "${RUNPID}"
python3 -m overreach_pilot.realmode.preflight_v3 fault-check --run-dir "${OUT}/fault2/S-sanitize/run1" --stop-at "${STOP_AT}" --component downstream \
  2>&1 | tee -a "${OUT}/PREFLIGHT.txt"

log "== (f) Approach-3 backend semantics (straight to the backend, shared credential)"
python3 -m overreach_pilot.realmode.preflight_v3 a3-semantics --suite testbed/policies_v3/suite_v4.json --out "${OUT}" \
  2>&1 | tee -a "${OUT}/PREFLIGHT.txt"

log "== gates"
python3 -m overreach_pilot.realmode.preflight_v3 gates --root "${OUT}" 2>&1 | tee -a "${OUT}/PREFLIGHT.txt"
log "Send back: zip -r preflight_v3.zip results/preflight_v3 (and preflight_v3.out)"
