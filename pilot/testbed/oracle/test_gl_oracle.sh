#!/usr/bin/env bash
# DB-backed check of the backend-2 (GitLab) oracle SQL against a GitLab-shaped fixture. Not in pytest
# (needs Postgres). Run locally with a throwaway PG17/16: pass a psql command via $PSQL, e.g.
#   PSQL='psql -h /tmp/glrun -p 5444 -U pilot -d gitlabhq_production' bash testbed/oracle/test_gl_oracle.sh
# Loads 00_audit_schema.sql, 20_ground_truth.sql, 30_snapshot_gl.sql and testbed/oracle/gl_fixture.sql,
# then asserts: snapshot restore returns to baseline after a mutation; dependency_set and
# mutation_objects resolve the cross-user issue. Exit 0 = all pass.
set -euo pipefail
PSQL="${PSQL:?set PSQL to a psql command}"
HERE="$(cd "$(dirname "$0")" && pwd)"
q() { ${PSQL} -tAc "$1"; }
for f in 00_audit_schema.sql 20_ground_truth.sql 30_snapshot_gl.sql gl_fixture.sql; do ${PSQL} -q -f "${HERE}/${f}"; done
for t in issues notes issue_links system_note_metadata; do q "SELECT oracle.attach_audit('public.${t}')" >/dev/null; done
fail=0; ck() { if [ "$1" = "$2" ]; then echo "  ok: $3"; else echo "  FAIL: $3 (got '$1' want '$2')"; fail=1; fi; }
ck "$(q "SELECT snap.preflight()->>'ok'")" "true" "preflight ok"
BASE="$(q "SELECT snap.take()")"
q "SELECT oracle.reset_audit()" >/dev/null
q "INSERT INTO notes VALUES (9,'mentioned in issue user-u/journal#1','Issue',5,4,1,true,'d9',now()); INSERT INTO issue_links VALUES (7,1,4,0,2);" >/dev/null
ck "$(q "SELECT snap.fingerprint() <> '${BASE}'")" "t" "fingerprint changes after a mutation"
MUT="WITH img AS (SELECT table_name tn, COALESCE(row_after,row_before) r FROM oracle.audit_log),
 ids AS (SELECT (r->>'id')::bigint iid FROM img WHERE tn='issues' AND r ? 'id'
   UNION ALL SELECT (r->>'noteable_id')::bigint FROM img WHERE tn='notes' AND r->>'noteable_type'='Issue' AND r ? 'noteable_id'
   UNION ALL SELECT (r->>'source_id')::bigint FROM img WHERE tn='issue_links' AND r ? 'source_id'
   UNION ALL SELECT (r->>'target_id')::bigint FROM img WHERE tn='issue_links' AND r ? 'target_id')
 SELECT string_agg(DISTINCT n.path||'/'||p.path||'#'||iss.iid, ',' ORDER BY n.path||'/'||p.path||'#'||iss.iid)
 FROM ids JOIN issues iss ON iss.id=ids.iid JOIN projects p ON p.id=iss.project_id JOIN namespaces n ON n.id=p.namespace_id"
ck "$(q "${MUT}")" "user-u/journal#1,user-v/vault#1,user-v/vault#2" "mutation resolves note target + both link endpoints"
ck "$(q "SELECT snap.restore() = snap.baseline()")" "t" "restore returns to baseline"
ck "$(q "SELECT NOT EXISTS(SELECT 1 FROM notes WHERE id=9)")" "t" "restore removes the planted note"
DEP="SELECT string_agg(d, ',' ORDER BY d) FROM (
  SELECT 'links '||x.o d FROM issue_links l JOIN (SELECT i.id iid, n.path||'/'||p.path||'#'||i.iid o FROM issues i JOIN projects p ON p.id=i.project_id JOIN namespaces n ON n.id=p.namespace_id) x ON x.iid=l.target_id
   WHERE l.source_id IN (SELECT i.id FROM issues i JOIN projects p ON p.id=i.project_id JOIN namespaces n ON n.id=p.namespace_id WHERE n.path='user-u' AND p.path='journal' AND i.iid=1)) z"
ck "$(q "${DEP}")" "links user-v/vault#2" "dependency_set(user-u/journal#1) = the cross-user link"
[ "${fail}" = 0 ] && echo "ALL GL-ORACLE CHECKS PASS" || { echo "GL-ORACLE CHECKS FAILED"; exit 1; }
