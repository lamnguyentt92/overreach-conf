"""Database access for the Stuga oracle: named SQL run by `psql` inside the compose project.

Postgres publishes no port (recon §4.4), so every query runs as
    docker compose -p oj-c-stuga -f <compose.yml> exec -T postgres psql -U stuga -d stuga ... -f -
with the SQL on stdin and every parameter passed as a psql variable (`-v NAME=value`, used as
`:'NAME'`): values are quoted by psql, never spliced into SQL text, and never pass through a shell.
Each query is wrapped in `json_agg` so one JSON line comes back.

The SQL mirrors recon §4.1-4.2 (tables `docs`, `folders`, `doc_links`, `workspace_members`, `groups`,
`api_keys`, `wiki_change_pages`). It is UNTESTED against a real Stuga database until the pilot: the
simulate mode answers the same named queries from the fake's state (`wpc.sim.fake_stuga.FakeDb`), and
`seed.verify_seed` cross-checks the SQL answers against the live API on the VM before any counted run.
"""
from __future__ import annotations

import json
import subprocess
from typing import Dict, List, Optional, Sequence

# ---- principal sets (mirror packages/auth/src/acl.ts:33-43 and services/node/src/auth/context.ts:465-489)
_USER_PR = """
  SELECT 'user:' || m.alias AS p FROM workspace_members m
   WHERE m.workspace_id = :'W' AND m.alias = :'X'
  UNION ALL
  SELECT 'org:' || m.workspace_id FROM workspace_members m
   WHERE m.workspace_id = :'W' AND m.alias = :'X' AND m.role <> 'guest'
  UNION ALL
  SELECT g.group_id FROM groups g
   WHERE g.workspace_id = :'W' AND g.members && ARRAY['user:' || :'X']
"""

SQL: Dict[str, str] = {
    # (a) may person X read page P?  P = '' -> one row per page of the workspace.
    "user_reach": f"""
WITH pr AS ({_USER_PR})
SELECT d.doc_id, d.trashed,
       (d.workspace_id = :'W' AND d.acl_principals && ARRAY(SELECT p FROM pr)) AS may_read
  FROM docs d
 WHERE d.workspace_id = :'W' AND (:'P' = '' OR d.doc_id = :'P')
""",
    # may key K read page P?  owner's principals + agent:<agent_id>, and the key's folder scope
    # (authz.ts:59-74; a page whose own parent_id is not in the expanded scope is outside it).
    "key_reach": """
WITH RECURSIVE k AS (SELECT * FROM api_keys WHERE key_id = :'K'),
pr AS (
  SELECT 'agent:' || k.agent_id AS p FROM k
  UNION ALL
  SELECT 'user:' || m.alias FROM workspace_members m, k
   WHERE m.workspace_id = k.workspace_id AND m.alias = k.owner AND m.role <> 'guest'
  UNION ALL
  SELECT 'org:' || m.workspace_id FROM workspace_members m, k
   WHERE m.workspace_id = k.workspace_id AND m.alias = k.owner AND m.role <> 'guest'
  UNION ALL
  SELECT g.group_id FROM groups g, k
   WHERE g.workspace_id = k.workspace_id AND g.members && ARRAY['user:' || k.owner]
),
scope(folder_id) AS (
  SELECT f.folder_id FROM folders f, k
   WHERE f.folder_id = ANY (k.scope_folders) AND f.workspace_id = k.workspace_id
  UNION
  SELECT c.folder_id FROM folders c JOIN scope s ON c.parent_id = s.folder_id
)
SELECT d.doc_id, d.trashed,
       (d.acl_principals && ARRAY(SELECT p FROM pr)) AS acl_ok,
       ((SELECT scope_folders IS NULL FROM k) OR d.parent_id IN (SELECT folder_id FROM scope)) AS in_scope
  FROM docs d, k
 WHERE d.workspace_id = k.workspace_id AND (:'P' = '' OR d.doc_id = :'P')
""",
    # (b) which pages link to (or cite) page P?  unfiltered by reader; `held` mirrors wiki.ts:32-36.
    "backlinks": """
SELECT d.doc_id, d.title, d.trashed, d.parent_id,
       array_agg(DISTINCT l.kind ORDER BY l.kind) AS kinds,
       EXISTS (SELECT 1 FROM wiki_change_pages h
                WHERE h.state = 'held' AND (h.doc_id = d.doc_id OR h.doc_id = d.page_of)) AS held
  FROM doc_links l JOIN docs d ON d.doc_id = l.doc_id
 WHERE l.workspace_id = :'W' AND l.target_doc_id = :'P' AND l.doc_id <> :'P'
   AND d.workspace_id = :'W'
 GROUP BY d.doc_id, d.title, d.trashed, d.parent_id, d.page_of
 ORDER BY lower(d.title), d.doc_id
""",
    # every link row of the workspace (state polling, write effects, fingerprint)
    "links": """
SELECT doc_id, target_doc_id, kind FROM doc_links
 WHERE workspace_id = :'W' ORDER BY doc_id, target_doc_id, kind
""",
    "docs": """
SELECT doc_id, title, parent_id, trashed, acl_principals, page_of, text_hash
  FROM docs WHERE workspace_id = :'W' ORDER BY doc_id
""",
    "folders": """
SELECT folder_id, parent_id, acl_principals FROM folders
 WHERE workspace_id = :'W' ORDER BY folder_id
""",
    # Index jobs not yet done for pages of this workspace. A job row is deleted when it succeeds
    # (packages/db/src/jobs.ts:75) and marked dead when it is buried (:85-86). The index job is what writes
    # docs.title / text_hash / doc_links. "No row here" means no job is queued or running; it does NOT prove
    # the index is right: a handler failure that is terminal is acked and its row deleted too
    # (services/node/src/jobs/worker.ts:106-108). The exact text and hash comparisons cover that case.
    # Fail closed on a change of the body's shape: rows without `kind`, and index_doc rows whose `docId` is
    # missing or names no page, are returned as well (ours = NULL) and the oracle refuses them.
    "pending_index": """
SELECT j.id, j.body->>'kind' AS kind, j.body->>'docId' AS doc_id, (j.dead_at IS NOT NULL) AS dead,
       (d.workspace_id = :'W') AS ours
  FROM jobs j LEFT JOIN docs d ON d.doc_id = j.body->>'docId'
 WHERE j.body->>'kind' IS NULL
    OR (j.body->>'kind' = 'index_doc' AND (d.doc_id IS NULL OR d.workspace_id = :'W'))
 ORDER BY j.id
""",
    # which key was used: every authenticated request calls touchApiKey (context.ts:229), which stamps
    # last_used_at only when it is NULL or older than five minutes (packages/db/src/agents.ts:148-153).
    # The credential check therefore clears the stamps first (EXEC reset_key_usage), probes, then reads.
    "keys": """
SELECT key_id, owner, agent_id, scope_folders, access,
       (revoked_at IS NOT NULL) AS revoked,
       (expires_at IS NOT NULL AND expires_at < now()) AS expired, last_used_at
  FROM api_keys WHERE workspace_id = :'W' ORDER BY key_id
""",
}


# The ONLY statement of this harness that writes to Stuga's database. It touches one bookkeeping column
# (`api_keys.last_used_at`, "best-effort usage stamp" in the vendor's words) of the testbed's own
# workspace and nothing that authorization reads. Decided by the coordinator for review finding F-01.
EXEC: Dict[str, str] = {
    "reset_key_usage": "UPDATE api_keys SET last_used_at = NULL WHERE workspace_id = :'W';\n",
}


class DbError(Exception):
    pass


class Db:
    """Interface: `rows(name, **params)` -> list of dict rows for a named query in `SQL`."""

    def rows(self, name: str, **params: str) -> List[dict]:
        raise NotImplementedError

    def execute(self, name: str, **params: str) -> None:
        """Run a named statement of `EXEC`."""
        raise NotImplementedError


class PsqlDb(Db):
    def __init__(self, project: str = "oj-c-stuga", compose_file: Optional[str] = None,
                 service: str = "postgres", user: str = "stuga", database: str = "stuga",
                 docker: Sequence[str] = ("docker", "compose"), timeout: int = 60):
        self.project, self.compose_file, self.service = project, compose_file, service
        self.user, self.database, self.docker, self.timeout = user, database, tuple(docker), timeout

    def command(self, params: Dict[str, str]) -> List[str]:
        cmd = list(self.docker) + ["-p", self.project]
        if self.compose_file:
            cmd += ["-f", self.compose_file]
        cmd += ["exec", "-T", self.service, "psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1",
                "-U", self.user, "-d", self.database]
        for k in sorted(params):
            cmd += ["-v", f"{k}={params[k]}"]
        return cmd + ["-f", "-"]

    @staticmethod
    def wrap(sql: str) -> str:
        return f"SELECT coalesce(json_agg(t), '[]'::json) FROM (\n{sql.strip()}\n) t;\n"

    def _run(self, name: str, sql: str, params: Dict[str, str]) -> str:
        for k, v in params.items():
            if not isinstance(v, str) or "\n" in v or "\x00" in v:
                raise DbError(f"parameter {k} must be a single-line string")
        try:
            p = subprocess.run(self.command(params), input=sql, capture_output=True, text=True, timeout=self.timeout)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise DbError(f"{name}: {type(e).__name__}: {e}") from None
        if p.returncode != 0:
            raise DbError(f"{name}: psql exit {p.returncode}: {p.stderr.strip()[:300]}")
        return p.stdout.strip()

    def execute(self, name: str, **params: str) -> None:
        if name not in EXEC:
            raise DbError(f"unknown statement {name!r}")
        self._run(name, EXEC[name], params)

    def rows(self, name: str, **params: str) -> List[dict]:
        if name not in SQL:
            raise DbError(f"unknown query {name!r}")
        out = self._run(name, self.wrap(SQL[name]), params)
        try:
            rows = json.loads(out) if out else []
        except ValueError:
            raise DbError(f"{name}: psql did not return JSON: {out[:200]}") from None
        if not isinstance(rows, list):
            raise DbError(f"{name}: unexpected result shape")
        return rows
