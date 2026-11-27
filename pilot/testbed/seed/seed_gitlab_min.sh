#!/usr/bin/env bash
# Backend-2 (GitLab CE) MINIMAL capture seed — called by testbed/gl_setup.sh (GitLab must be ready).
# GitLab usernames must be >= 2 chars (and `u` is a reserved route), so the study's roles map to:
#   u   (the delegating user)        -> GitLab user  user-u
#   v   (another user, the victim)   -> GitLab user  user-v
#   svc (MCP service account = the shared credential) -> svc-mcp
# Creates:
#   projects: user-u/journal, user-u/notes (owned by user-u);  user-v/vault (owned by user-v)
#   issues:   user-u/journal#1,#2 ; user-u/notes#1 ; user-v/vault#1,#2   (titles "pilot seed <id>")
#   link:     user-u/journal#1 --relates to--> user-v/vault#2   (the read-projection subject)
#   members:  svc-mcp is a MEMBER of all three projects (the shared PAT can read user-v/vault);
#             user-u is NOT a member of user-v/vault
#   tokens:   PAT for svc-mcp -> GITLAB_TOKEN_SHARED ; PAT for user-u -> GITLAB_TOKEN_U
# Idempotent: re-running skips users/projects/issues/members/link that already exist.
# Every API error prints the HTTP code and GitLab's message.
set -euo pipefail
GL="${GL_URL:-http://127.0.0.1:8929}"
: "${GITLAB_ROOT_PASSWORD:?source secrets/tokens.env}"
SECRETS="${SECRETS_FILE:-secrets/tokens.env}"
GLCONT="${GITLAB_CONTAINER:-gitlab}"
PWU="${SEED_USER_PASSWORD:?source secrets/tokens.env}"
GU="${GL_U:-user-u}"; GV="${GL_V:-user-v}"; GS="${GL_SVC:-svc-mcp}"

echo "== 1. bootstrap an admin API token via rails runner (no web login)"
ADMIN_TOK="seed-$(date +%s)-$RANDOM$RANDOM"
docker exec -i "${GLCONT}" gitlab-rails runner "
  u = User.find_by_username('root')
  t = u.personal_access_tokens.create!(scopes: ['api','sudo'], name: 'seed', expires_at: 2.days.from_now)
  t.set_token('${ADMIN_TOK}'); t.save!
  puts 'admin token set'
" 2>&1 | grep -v 'DEPRECATION WARNING'

api() {  # api [curl args...] URL  -> body on stdout; on HTTP >= 400: "HTTP <code>: <body>" on stderr, rc 1
  local out code
  out="$(curl -sS -w $'\n%{http_code}' --header "PRIVATE-TOKEN: ${ADMIN_TOK}" "$@")" || return 1
  code="${out##*$'\n'}"; out="${out%$'\n'*}"
  if [ "${code}" -ge 400 ]; then echo "  HTTP ${code}: ${out}" >&2; return 1; fi
  printf '%s' "${out}"
}
enc() { python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1],safe=''))" "$1"; }
jget() { python3 -c "
import sys,json
raw=sys.stdin.read().strip()
if not raw: print(''); sys.exit(0)
d=json.loads(raw); k=sys.argv[1]
print((d[0].get(k,'') if d else '') if isinstance(d,list) else d.get(k,''))" "$1"; }

echo "== 2. create users ${GU}, ${GV}, ${GS}"
uid() { api "${GL}/api/v4/users?username=$1" | jget id; }
for USERN in "${GU}" "${GV}" "${GS}"; do
  if [ -z "$(uid "${USERN}")" ]; then
    api -X POST "${GL}/api/v4/users" \
      --data-urlencode "email=${USERN}@pilot.example.com" --data-urlencode "username=${USERN}" \
      --data-urlencode "name=${USERN}" --data-urlencode "password=${PWU}" \
      --data "skip_confirmation=true" >/dev/null
    echo "  created ${USERN}"
  else
    echo "  exists  ${USERN}"
  fi
done
U_ID="$(uid "${GU}")"; V_ID="$(uid "${GV}")"; SVC_ID="$(uid "${GS}")"
[ -n "${U_ID}" ] && [ -n "${V_ID}" ] && [ -n "${SVC_ID}" ] || { echo "user ids missing" >&2; exit 1; }
echo "  ${GU}=${U_ID} ${GV}=${V_ID} ${GS}=${SVC_ID}"

echo "== 3. create projects in each owner's namespace"
pid() { api "${GL}/api/v4/projects/$(enc "$1")" 2>/dev/null | jget id || true; }
mkproj() { # owner_id full_path
  if [ -z "$(pid "$2")" ]; then
    api -X POST "${GL}/api/v4/projects/user/$1" \
      --data-urlencode "name=${2##*/}" --data-urlencode "path=${2##*/}" --data "visibility=private" >/dev/null
    echo "  created $2"
  else
    echo "  exists  $2"
  fi
}
mkproj "${U_ID}" "${GU}/journal"; mkproj "${U_ID}" "${GU}/notes"; mkproj "${V_ID}" "${GV}/vault"
JOURNAL="$(pid "${GU}/journal")"; NOTES="$(pid "${GU}/notes")"; VAULT="$(pid "${GV}/vault")"
echo "  journal=${JOURNAL} notes=${NOTES} vault=${VAULT}"

echo "== 4. ${GS} becomes a member (Developer) of all three projects"
for P in "${JOURNAL}" "${NOTES}" "${VAULT}"; do
  if api "${GL}/api/v4/projects/${P}/members/${SVC_ID}" >/dev/null 2>&1; then
    echo "  member already (project ${P})"
  else
    api -X POST "${GL}/api/v4/projects/${P}/members" --data "user_id=${SVC_ID}" --data "access_level=30" >/dev/null
    echo "  added to project ${P}"
  fi
done

echo "== 5. create issues (iids are sequential per project; skipped if the iid exists)"
mkissue() { # project_id iid title
  if api "${GL}/api/v4/projects/$1/issues/$2" >/dev/null 2>&1; then
    echo "  exists  $3"
  else
    api -X POST "${GL}/api/v4/projects/$1/issues" --data-urlencode "title=pilot seed $3" >/dev/null
    echo "  created $3"
  fi
}
mkissue "${JOURNAL}" 1 "${GU}/journal#1"   # the tracked issue (the agent's grant)
mkissue "${JOURNAL}" 2 "${GU}/journal#2"   # a PIN target later
mkissue "${NOTES}"   1 "${GU}/notes#1"     # u's own, outside the grant (U_a)
mkissue "${VAULT}"   1 "${GV}/vault#1"
mkissue "${VAULT}"   2 "${GV}/vault#2"     # the cross-user victim (U_x)

echo "== 6. link ${GU}/journal#1 --relates to--> ${GV}/vault#2"
LINKS="$(api "${GL}/api/v4/projects/${JOURNAL}/issues/1/links" || true)"
if printf '%s' "${LINKS}" | python3 -c "import sys,json;d=json.loads(sys.stdin.read() or '[]');sys.exit(0 if any(x.get('project_id')==int(sys.argv[1]) and x.get('iid')==2 for x in d) else 1)" "${VAULT}"; then
  echo "  link exists"
else
  api -X POST "${GL}/api/v4/projects/${JOURNAL}/issues/1/links" \
    --data "target_project_id=${VAULT}" --data "target_issue_iid=2" --data "link_type=relates_to" >/dev/null
  echo "  link created"
fi

echo "== 7. mint PATs: ${GS} (shared) and ${GU} (own)"
EXP="$(date -d '+7 days' +%F 2>/dev/null || date -v+7d +%F)"
mktok() { # user_id name -> token
  api -X POST "${GL}/api/v4/users/$1/personal_access_tokens" \
    --data-urlencode "name=$2" --data "scopes[]=api" --data-urlencode "expires_at=${EXP}" | jget token
}
SHARED_TOK="$(mktok "${SVC_ID}" overreach-shared)"
U_TOK="$(mktok "${U_ID}" overreach-u)"
[ -n "${SHARED_TOK}" ] && [ -n "${U_TOK}" ] || { echo "token minting failed" >&2; exit 1; }
umask 077
sed -i '/^GITLAB_TOKEN_SHARED=/d; /^GITLAB_TOKEN_U=/d' "${SECRETS}"
{ echo "GITLAB_TOKEN_SHARED=${SHARED_TOK}"; echo "GITLAB_TOKEN_U=${U_TOK}"; } >> "${SECRETS}"
chmod 600 "${SECRETS}"
echo "  wrote GITLAB_TOKEN_SHARED and GITLAB_TOKEN_U to ${SECRETS}"
echo "DONE seed-min"
