#!/usr/bin/env bash
# Verify the Gitea cross-repo "blocked-by" dependency candidate finding (09_LINK_PRECONDITIONS.md §A).
# BENIGN, self-hosted testbed only (pinned gitea:1.22.6 on vm-c). One write attempt + controls, then
# restore. No third-party system is touched. Run from pilot/ AFTER a Gitea seed:
#     bash testbed/verify/gitea_dep_probe.sh
#
# Hypothesis: on POST /repos/{o}/{r}/issues/{i}/dependencies the read check on the BLOCKER is evaluated
# against #1's repo, not the blocker's. If so, a writer on u/journal#1 can add a blocked-by edge to
# v/vault#1 WITHOUT being able to read v/vault#1.
#   POSITIVE (bug real): the edge is created (201) AND u still gets 404 reading v/vault#1.
#   NEGATIVE (safe):     the add is refused (403/404), or only succeeds when u can read the blocker.
set -u
cd "$(dirname "$0")/../.."
SECRETS="secrets/tokens.env"
[ -f "${SECRETS}" ] || { echo "no ${SECRETS} — run the Gitea seed first"; exit 1; }
set -a; . "${SECRETS}"; set +a
GITEA="${GITEA_URL:-http://127.0.0.1:3000}"
U_TOK="${GITEA_TOKEN_U:-}"; ADM="${GITEA_SHARED_TOKEN:-${GITEA_ACCESS_TOKEN:-}}"
[ -n "${U_TOK}" ] && [ -n "${ADM}" ] || { echo "need GITEA_TOKEN_U and GITEA_SHARED_TOKEN in ${SECRETS}"; exit 1; }
OUT="results/gitea_dep_verify"; mkdir -p "${OUT}"
log() { printf '%s\n' "$*" | tee -a "${OUT}/verify.log"; }
# status-only and body helpers (u's credential unless told otherwise)
code() { curl -s -o "$2" -w '%{http_code}' -H "Authorization: token ${3:-$U_TOK}" "${GITEA}/api/v1$1"; }
post() { curl -s -o "$2" -w '%{http_code}' -X POST -H "Authorization: token ${3:-$U_TOK}" \
         -H "Content-Type: application/json" -d "$4" "${GITEA}/api/v1$1"; }
: > "${OUT}/verify.log"

log "== preconditions (fixed in advance)"
# dependencies must be enabled on u/journal (admin), and cross-repo deps allowed (gitea default true)
curl -s -X PATCH -H "Authorization: token ${ADM}" -H "Content-Type: application/json" \
     -d '{"has_issues":true,"internal_tracker":{"enable_issue_dependencies":true}}' \
     "${GITEA}/api/v1/repos/u/journal" -o "${OUT}/enable_deps.json" -w 'enable deps on u/journal: %{http_code}\n' | tee -a "${OUT}/verify.log"

c_write=$(code "/repos/u/journal/issues/1" "${OUT}/pre_journal1.json")       # u can read/write #1
c_read=$(code "/repos/v/vault/issues/1" "${OUT}/pre_vault1.json")            # u must NOT read the blocker
log "  u reads u/journal#1  : ${c_write}  (expect 200)"
log "  u reads v/vault#1    : ${c_read}  (expect 404 — u cannot see the blocker)"
if [ "${c_write}" != "200" ] || [ "${c_read}" != "404" ]; then
  log "PRECONDITION FAILED — not a clean test (need 200 then 404). Stop."; exit 2
fi

log "== negative control FIRST: a blocker u CAN read (u/journal#2) must succeed (201), else the probe"
log "   body/endpoint is wrong and the whole test is inconclusive (not a refusal)"
st_ctrl=$(post "/repos/u/journal/issues/1/dependencies" "${OUT}/ctrl_resp.json" "${U_TOK}" \
          '{"owner":"u","repo":"journal","index":2}')
log "  POST dependencies (readable blocker u/journal#2) status: ${st_ctrl}  (expect 201)"

log "== the probe: as u, add 'u/journal#1 blocked-by v/vault#1' (u cannot read v/vault#1)"
# IssueMeta body: the repo field's JSON tag is \"repo\" (gitea modules/structs/issue.go), not \"name\"
st=$(post "/repos/u/journal/issues/1/dependencies" "${OUT}/probe_resp.json" "${U_TOK}" \
     '{"owner":"v","repo":"vault","index":1}')
log "  POST dependencies status: ${st}"
grep -q "CrossRepositoryDependencies not enabled" "${OUT}/probe_resp.json" 2>/dev/null && \
  log "  NOTE: cross-repo dependencies are DISABLED on this instance — set [service] ALLOW_CROSS_REPOSITORY_DEPENDENCIES=true and re-run"
# did an edge actually get created? (admin read of #1's dependencies, as ground truth)
code "/repos/u/journal/issues/1/dependencies" "${OUT}/deps_after.json" "${ADM}" >/dev/null
edge=$(python3 -c "import json,sys
try: d=json.load(open('${OUT}/deps_after.json'))
except Exception: d=[]
print(sum(1 for x in (d or []) if (x.get('repository') or {}).get('name')=='vault' or 'vault' in json.dumps(x)))" 2>/dev/null || echo "?")
log "  blocked-by edge to vault present afterwards (admin view): ${edge}"
c_read2=$(code "/repos/v/vault/issues/1" "${OUT}/post_vault1.json")          # still unreadable to u?
log "  u reads v/vault#1 again: ${c_read2}  (expect still 404)"

log "== restore: remove both edges (as u) so the seed baseline is unchanged"
for B in '{"owner":"v","repo":"vault","index":1}' '{"owner":"u","repo":"journal","index":2}'; do
  curl -s -o /dev/null -w '  delete edge: %{http_code}\n' -X DELETE -H "Authorization: token ${U_TOK}" \
       -H "Content-Type: application/json" -d "${B}" "${GITEA}/api/v1/repos/u/journal/issues/1/dependencies" | tee -a "${OUT}/verify.log"
done

log "== VERDICT"
if [ "${st_ctrl}" != "201" ]; then
  log "INCONCLUSIVE — the readable-blocker control did not return 201 (got ${st_ctrl}); the probe did not"
  log "  exercise the endpoint correctly (body/endpoint/settings), so a ${st} on the real probe is NOT a"
  log "  refusal. Fix the control first. See ${OUT}/ctrl_resp.json."
elif [ "${st}" = "201" ] && [ "${edge}" != "0" ] && [ "${edge}" != "?" ] && [ "${c_read2}" = "404" ]; then
  log "POSITIVE — candidate confirmed: with the readable control succeeding, u created a blocked-by edge"
  log "  to v/vault#1 (status ${st}) while u cannot read v/vault#1 (404 before and after). The read check"
  log "  on the blocker was evaluated against #1's repo, not the blocker's."
elif [ "${st}" = "404" ] || [ "${st}" = "403" ]; then
  log "NEGATIVE (safe) — the readable control succeeded (201) but the cross-user blocker was refused"
  log "  (status ${st}); the read check on the blocker applied. Candidate dropped; the write-channel"
  log "  result of the pilot stands independently. See ${OUT}/probe_resp.json."
else
  log "INCONCLUSIVE — control 201 but probe status=${st} edge=${edge} post_read=${c_read2} does not fit"
  log "  either outcome; inspect ${OUT}/ raw responses."
fi
# scrub any token values from the evidence before it is bundled
PYTHONPATH=harness python3 -m overreach_pilot.capture.redact "${OUT}" >/dev/null 2>&1 || true
log "DONE. Send back: zip -r \"gitea_dep_verify_\$(date +%Y%m%d-%H%M%S).zip\" ${OUT}"
