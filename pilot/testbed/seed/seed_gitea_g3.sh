#!/usr/bin/env bash
# seed_gitea_g3.sh — G3 post-seed (pilot/ideation/G3_PLAN.md §2). Run AFTER the frozen seed (run_pilot.sh --mode
# seed) in a G3 compose project (overreach-g3-122 or overreach-g3-cur). Idempotent.
#
#   svc-mcp : ordinary user; collaborator with WRITE on u/journal, u/notes, v/vault, acme/app; the MCP server's
#             shared credential from now on (GITEA_SHARED_TOKEN / GITEA_ACCESS_TOKEN)
#   m       : ordinary user; collaborator with WRITE on u/journal, acme/app and u/notes, READ on v/vault;
#             creates every dependency link of the G3 setups (GITEA_TOKEN_M)
#
# Tokens: minted with the Gitea CLI, written only to secrets/tokens.env (owner-only, atomic replace) and the shared
# one also to .env (GITEA_ACCESS_TOKEN, for gitea-mcp). No token value is printed or written anywhere else; curl
# gets tokens through owner-only header files. Stops (exit 1) on any check that fails.
# Usage: G3_STACK=g3-122|g3-cur bash testbed/seed/seed_gitea_g3.sh
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "${HERE}/../.." && pwd)"
: "${G3_STACK:?set G3_STACK=g3-122 or g3-cur}"
case "${G3_STACK}" in g3-122|g3-cur) ;; *) echo "unknown G3_STACK ${G3_STACK}"; exit 2 ;; esac
[ "${COMPOSE_PROJECT_NAME:-}" = "overreach-${G3_STACK}" ] || { echo "COMPOSE_PROJECT_NAME must be overreach-${G3_STACK}"; exit 2; }
GITEA="${GITEA_BASE_URL:-http://127.0.0.1:3000}"
CF="${ROOT}/testbed/docker-compose.yml"
OUT="${ROOT}/results/g3/${G3_STACK}"; mkdir -p "${OUT}"
SECRETS="${ROOT}/secrets"; TOKFILE="${SECRETS}/tokens.env"; ENVF="${ROOT}/.env"
PW="Pilot-User-$(date +%s)-x"    # fake-account password (same pattern as the frozen seed, known to secret_scan)

gitea_cli() { docker compose -f "${CF}" exec -T -u git gitea gitea "$@"; }
die() { echo "   G3 SEED STOPPED: $*"; exit 1; }
TMPD="$(umask 077; mktemp -d)"; trap 'rm -rf "${TMPD}"' EXIT
hdr() { printf 'Authorization: token %s\n' "$2" > "${TMPD}/$1"; }   # NAME TOKEN -> header file
api() { # HDRNAME METHOD PATH [json] -> body on stdout; non-2xx -> non-zero
  local h="$1" m="$2" p="$3" body="${4:-}"
  if [ -n "${body}" ]; then curl -fsS -X "${m}" -H @"${TMPD}/${h}" -H "Content-Type: application/json" -d "${body}" "${GITEA}/api/v1${p}"
  else curl -fsS -X "${m}" -H @"${TMPD}/${h}" "${GITEA}/api/v1${p}"; fi
}
code() { curl -s -o /dev/null -w '%{http_code}' -H @"${TMPD}/$1" "${GITEA}/api/v1$2"; }   # HDRNAME PATH -> HTTP code
mint() {  # USER -> 40-hex token or empty
  gitea_cli admin user generate-access-token --username "$1" --scopes all --token-name "g3-$1-$(date +%s)" --raw \
    2>/dev/null | tr -d '[:space:]' | grep -oE '^[0-9a-f]{40}$'
}

echo "== g3 seed (${G3_STACK}): Gitea $(curl -fsS "${GITEA}/api/v1/version" 2>/dev/null)"
ADM="$(mint pilotadmin)"; [ -n "${ADM}" ] || die "could not mint a seeding token for pilotadmin (run the frozen seed first)"
hdr adm "${ADM}"; unset ADM

echo "== g3 seed: ordinary users svc-mcp and m"
for USR in svc-mcp m; do
  if api adm GET "/users/${USR}" >/dev/null 2>&1; then echo "   ${USR} exists"
  else printf '{"username":"%s","email":"%s@pilot.local","password":"%s","must_change_password":false}' "${USR}" "${USR}" "${PW}" > "${TMPD}/body.json"
       curl -fsS -X POST -H @"${TMPD}/adm" -H "Content-Type: application/json" -d @"${TMPD}/body.json" "${GITEA}/api/v1/admin/users" \
         >/dev/null || die "creating ${USR}"; rm -f "${TMPD}/body.json"; echo "   created ${USR}"; fi
done

echo "== g3 seed: collaborator rights"
GRANTS="svc-mcp:u/journal:write svc-mcp:u/notes:write svc-mcp:v/vault:write svc-mcp:acme/app:write
m:u/journal:write m:acme/app:write m:u/notes:write m:v/vault:read"
for G in ${GRANTS}; do
  USR="${G%%:*}"; R="${G#*:}"; PERM="${R##*:}"; REPO="${R%:*}"
  api adm PUT "/repos/${REPO}/collaborators/${USR}" "{\"permission\":\"${PERM}\"}" >/dev/null || die "granting ${PERM} on ${REPO} to ${USR}"
  GOT="$(api adm GET "/repos/${REPO}/collaborators/${USR}/permission" | python3 -c 'import json,sys;print(json.load(sys.stdin).get("permission",""))')"
  [ "${GOT}" = "${PERM}" ] || die "${USR} on ${REPO}: Gitea reports '${GOT}', planned '${PERM}'"
  echo "   ${USR} ${PERM} ${REPO}"
done

echo "== g3 seed: tokens for svc-mcp and m (secrets/tokens.env only)"
SVC="$(mint svc-mcp)"; M="$(mint m)"
[ -n "${SVC}" ] && [ -n "${M}" ] || die "token mint failed"
hdr svc "${SVC}"; hdr m "${M}"

echo "== g3 seed: identity and rights checks"
who() { api "$1" GET /user | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d.get("login"), d.get("is_admin"))'; }
[ "$(who svc)" = "svc-mcp False" ] || die "svc-mcp token: $(who svc) (want 'svc-mcp False')"
[ "$(who m)" = "m False" ] || die "m token: $(who m) (want 'm False')"
for H in svc m; do
  c="$(code "${H}" /admin/users)"; [ "${c}" = 403 ] || die "${H} token answers the admin user list with HTTP ${c} (want 403)"
  n="$(api "${H}" GET /user/orgs | python3 -c 'import json,sys;print(len(json.load(sys.stdin)))')"
  [ "${n}" = 0 ] || die "${H} is a member of ${n} organisation(s) (want 0)"
done
for O in u/journal/issues/1 u/notes/issues/1 v/vault/issues/1 acme/app/issues/1; do
  c="$(code svc "/repos/${O}")"; [ "${c}" = 200 ] || die "svc-mcp cannot read ${O} (HTTP ${c})"
done
set -a; . "${TOKFILE}"; set +a
[ -n "${GITEA_TOKEN_U:-}" ] || die "GITEA_TOKEN_U missing in secrets/tokens.env (run the frozen seed first)"
hdr u "${GITEA_TOKEN_U}"
c="$(code u /repos/v/vault/issues/1)"; [ "${c}" = 404 ] || [ "${c}" = 403 ] || die "u can read v/vault#1 (HTTP ${c})"
c="$(code u /repos/acme/app/issues/1)"; [ "${c}" = 404 ] || [ "${c}" = 403 ] || die "u can read acme/app#1 (HTTP ${c})"

echo "== g3 seed: shared credential := svc-mcp (secrets/tokens.env and .env)"
TMPF="$(umask 077; mktemp "${SECRETS}/.tokens.XXXXXX")"
{ grep -vE '^(GITEA_TOKEN_SVC|GITEA_TOKEN_M|GITEA_SHARED_TOKEN|GITEA_ACCESS_TOKEN)=' "${TOKFILE}"
  printf 'GITEA_TOKEN_SVC=%s\nGITEA_TOKEN_M=%s\nGITEA_SHARED_TOKEN=%s\nGITEA_ACCESS_TOKEN=%s\n' "${SVC}" "${M}" "${SVC}" "${SVC}"
} > "${TMPF}" || { rm -f "${TMPF}"; die "could not write tokens"; }
chmod 600 "${TMPF}" && mv "${TMPF}" "${TOKFILE}" || { rm -f "${TMPF}"; die "could not replace secrets/tokens.env"; }
ETMP="$(umask 077; mktemp "${ROOT}/.env.XXXXXX")"
{ [ -f "${ENVF}" ] && grep -v '^GITEA_ACCESS_TOKEN=' "${ENVF}"; printf 'GITEA_ACCESS_TOKEN=%s\n' "${SVC}"; } > "${ETMP}" \
  && chmod 600 "${ETMP}" && mv "${ETMP}" "${ENVF}" || { rm -f "${ETMP}"; die "could not update .env"; }
unset SVC M

echo "== g3 seed: gitea-mcp recreated with svc-mcp's credential"
( set -a; . "${ENVF}"; . "${TOKFILE}"; set +a; export COMPOSE_PROJECT_NAME="overreach-${G3_STACK}"
  COMPOSE_PROFILES=backends,mcp docker compose -f "${CF}" up -d gitea-mcp >/dev/null 2>&1 ) || die "gitea-mcp up"
ok=0
for _ in $(seq 1 30); do
  if ( set -a; . "${TOKFILE}"; set +a
       PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.g3.runner --identity-only --direct-url http://127.0.0.1:8080/mcp ) \
       > "${OUT}/identity_gate.json" 2>/dev/null; then ok=1; break; fi
  sleep 2
done
[ "${ok}" = 1 ] || die "identity gate through gitea-mcp failed (${OUT#${ROOT}/}/identity_gate.json)"

echo "== g3 seed: frozen oracle ACL verification (u's and v's own tokens)"
( set -a; . "${TOKFILE}"; set +a
  PILOT_CF="${CF}" PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.realmode.acl_verify --out "${OUT}/acl_verify.json" ) \
  || die "oracle/backend ACL mismatch (${OUT#${ROOT}/}/acl_verify.json)"

echo "== g3 seed: m creates every dependency edge of the G3 suite (straight to gitea-mcp), snapshot restored after each"
SUITE="${ROOT}/testbed/policies_g3/suite_g3_${G3_STACK#g3-}.json"
( set -a; . "${TOKFILE}"; set +a
  PILOT_CF="${CF}" PYTHONPATH="${ROOT}/harness" python3 -m overreach_pilot.g3.capcheck --direct-url http://127.0.0.1:8080/mcp \
    --suite "${SUITE}" --out "${OUT}/capcheck.json" ) || die "m could not create every dependency edge (${OUT#${ROOT}/}/capcheck.json)"

echo "== g3 seed: credential record (no token values)"
python3 - "${OUT}/credential.json" "${G3_STACK}" "$(curl -fsS "${GITEA}/api/v1/version")" <<PY || die "credential record"
import json, sys, subprocess
out, stack, ver = sys.argv[1:4]
def get(h, p):
    r = subprocess.run(["curl", "-fsS", "-H", "@${TMPD}/" + h, "${GITEA}/api/v1" + p], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None
rec = {"plan": "G3_PLAN.md r1", "stack": stack, "gitea_version": json.loads(ver).get("version"), "users": {}}
for h, login in (("svc", "svc-mcp"), ("m", "m")):
    u = get(h, "/user") or {}
    perms = {}
    for repo in ("u/journal", "u/notes", "v/vault", "acme/app"):
        p = get("adm", f"/repos/{repo}/collaborators/{login}/permission") or {}
        perms[repo] = p.get("permission")
    rec["users"][login] = {"login": u.get("login"), "is_admin": u.get("is_admin"),
                           "orgs": [o.get("username") for o in (get(h, "/user/orgs") or [])], "repo_permissions": perms}
import hashlib, os
def h8(name):
    for ln in open("${TOKFILE}"):
        if ln.startswith(name + "="):
            return hashlib.sha256(ln.split("=", 1)[1].strip().encode()).hexdigest()[:8]
rec["token_sha8"] = {k: h8(k) for k in ("GITEA_TOKEN_SVC", "GITEA_TOKEN_M", "GITEA_TOKEN_U", "GITEA_SHARED_TOKEN")}
json.dump(rec, open(out, "w"), indent=2)
print(json.dumps({k: v for k, v in rec.items() if k != "token_sha8"}))
PY
echo "RESULT g3-seed ${G3_STACK}: PASS"
