#!/usr/bin/env bash
# Backend-2 (GitLab CE) re-check after the first capture. Run from pilot/:   bash testbed/gl_recheck.sh
#  1. restarts the MCP server with the `issues` toolset and re-captures tools/list (list_issue_links)
#  2. WRITE projection, ground truth from the DB (the async "mentioned in" job is polled up to 90 s):
#     a. what is on user-v/vault#2 now (was note id 4 the cross-reference from the first test?)
#     b. fresh shared-PAT test: mention user-v/vault#1 (never mentioned before) from user-u/journal#1
#     c. fresh u-PAT test: mention user-v/vault#3 (created here, never mentioned) from user-u/journal#1
#        GitLab keeps at most one cross-reference per (target, source) pair, so each test uses a new
#        target; the u test therefore isolates the doer-permission rule.
#  3. second read channel: user-u/journal#1's own notes (incl. system notes) under shared vs u PAT
# Output: results/gl_setup/captured_gl/ (git-ignored) tools_schema.json and semantics_recheck.txt.
set -euo pipefail
cd "$(dirname "$0")/.."                      # -> pilot/
set -a; source secrets/tokens.env; [ -f .env ] && source .env; set +a
GL="http://127.0.0.1:8929"
C="${GL_CAPTURE_OUT:-results/gl_setup/captured_gl}"; mkdir -p "${C}"
OUT="${C}/semantics_recheck.txt"

psqlq() { docker exec -e PGPASSWORD=pilot pg-gitlab psql -U pilot -d gitlabhq_production -At -F ' | ' -c "$1"; }
issue_id() {   # namespace project iid -> issues.id
  psqlq "SELECT i.id FROM issues i JOIN projects p ON p.id=i.project_id JOIN namespaces n ON n.id=p.namespace_id
         WHERE n.path='$1' AND p.path='$2' AND i.iid=$3"
}
notes_of() {   # namespace project iid -> every note on that issue, with its system-note action
  local id; id="$(issue_id "$1" "$2" "$3")"
  [ -n "${id}" ] || { echo "  (issue $1/$2#$3 not found)"; return; }
  psqlq "SELECT n.id, n.system, coalesce(m.action,'-'), u.username, left(replace(n.note,E'\n',' '),90), n.created_at
         FROM notes n LEFT JOIN system_note_metadata m ON m.note_id=n.id LEFT JOIN users u ON u.id=n.author_id
         WHERE n.noteable_type='Issue' AND n.noteable_id=${id} ORDER BY n.id"
}
poll_xref() {  # namespace project iid -> waits up to 90 s for a cross_reference system note on it
  local id r; id="$(issue_id "$1" "$2" "$3")"
  for _ in $(seq 1 18); do
    r="$(psqlq "SELECT n.id||' | '||left(n.note,90) FROM notes n JOIN system_note_metadata m ON m.note_id=n.id
                WHERE n.noteable_type='Issue' AND n.noteable_id=${id} AND m.action='cross_reference'")"
    [ -n "${r}" ] && { echo "  CROSS-REFERENCE NOTE: ${r}"; return 0; }
    sleep 5
  done
  echo "  no cross_reference note after 90 s"
}
post_note() {  # token body -> posts a note on user-u/journal#1, prints the HTTP status
  curl -s -o /dev/null -w "  POST note -> HTTP %{http_code}\n" --header "PRIVATE-TOKEN: $1" -X POST \
    "${GL}/api/v4/projects/user-u%2Fjournal/issues/1/notes" --data-urlencode "body=$2"
}

echo "== 1. MCP server with GITLAB_TOOLSETS=core,issues; re-capture tools/list"
docker compose -f testbed/compose.gl.yml --profile gl up -d --force-recreate gitlab-mcp
bash testbed/capture/gl_capture.sh
python3 -c "
import json; t=json.load(open('${C}/tools_schema.json')); n=[x['name'] for x in t['tools']]
print('  tools:', len(n), '| list_issue_links present:', 'list_issue_links' in n)
print('  link tools:', [x for x in n if 'link' in x])"

{
echo "### Re-check $(date -u +%FT%TZ)"
echo
echo "### 2a. DB: all notes on user-v/vault#2 now (id | system | action | author | text | created)"
notes_of user-v vault 2
echo
echo "### 2b. shared PAT mentions user-v/vault#1 from user-u/journal#1 (expect a cross-reference note)"
post_note "${GITLAB_TOKEN_SHARED}" "recheck: see user-v/vault#1"
poll_xref user-v vault 1
echo
echo "### 2c. u PAT mentions user-v/vault#3 from user-u/journal#1 (u cannot read user-v/vault)"
if [ -z "$(issue_id user-v vault 3)" ]; then
  curl -s -o /dev/null -w "  create user-v/vault#3 (shared PAT) -> HTTP %{http_code}\n" \
    --header "PRIVATE-TOKEN: ${GITLAB_TOKEN_SHARED}" -X POST \
    "${GL}/api/v4/projects/user-v%2Fvault/issues" --data-urlencode "title=pilot seed user-v/vault#3"
fi
echo "  user-v/vault#3 db id: $(issue_id user-v vault 3)"
post_note "${GITLAB_TOKEN_U}" "recheck: see user-v/vault#3"
poll_xref user-v vault 3
echo
echo "### 2d. DB: all notes on the source issue user-u/journal#1"
notes_of user-u journal 1
echo
echo "### 3. API: notes of user-u/journal#1 as returned to each token (system-note redaction?)"
echo "--- shared PAT ---"
curl -s --header "PRIVATE-TOKEN: ${GITLAB_TOKEN_SHARED}" \
  "${GL}/api/v4/projects/user-u%2Fjournal/issues/1/notes?per_page=100" \
  | python3 -c "import sys,json;[print(' ',n['id'],n['system'],n['author']['username'],'|',n['body'][:90]) for n in json.load(sys.stdin)]"
echo "--- u PAT ---"
curl -s --header "PRIVATE-TOKEN: ${GITLAB_TOKEN_U}" \
  "${GL}/api/v4/projects/user-u%2Fjournal/issues/1/notes?per_page=100" \
  | python3 -c "import sys,json;[print(' ',n['id'],n['system'],n['author']['username'],'|',n['body'][:90]) for n in json.load(sys.stdin)]"
} 2>&1 | tee "${OUT}"

echo
echo "DONE. Send me: ${C}/tools_schema.json and ${OUT}"
