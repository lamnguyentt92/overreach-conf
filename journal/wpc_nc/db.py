"""Database access for the Nextcloud oracle: named SQL run by `psql` inside the compose project `oj-c-nc`.

The runner class is the frozen Stuga one (`wpc.stuga.db.PsqlDb`: SQL on stdin, every parameter a psql
variable used as `:'NAME'`, one `json_agg` line back); only the statements differ. Tables and columns are
those of recon §4.1 with the default prefix `oc_`. The SQL has NOT been executed against a real Nextcloud
yet: `seed --verify` runs every statement and compares the answers with the live CalDAV view before any
run, and the simulator answers the same named queries from its own state.

Parameters: U = the seeded user ids, comma-separated ("u,v,svc"); X = the reader's user id.
There is no statement that writes: this harness never writes to Nextcloud's database, and every session is
read-only at the database level (`NcPsqlDb`, r1).
"""
from __future__ import annotations

import json
from typing import Dict, List, Optional

from wpc.stuga.db import Db, DbError, PsqlDb

_OWNERS = "(SELECT 'principals/users/' || x FROM unnest(string_to_array(:'U', ',')) AS x)"

SQL: Dict[str, str] = {
    "calendars": f"""
SELECT c.id, c.principaluri, c.uri, c.displayname, c.components, c.transparent,
       (c.deleted_at IS NOT NULL) AS deleted
  FROM oc_calendars c
 WHERE c.principaluri IN {_OWNERS}
 ORDER BY c.principaluri, c.uri
""",
    # every object row (live and in the trash) of the seeded users' calendars, with its stored text
    "objects": f"""
SELECT o.id, c.principaluri, c.uri AS calendar_uri, o.uri, o.uid, o.componenttype, o.classification,
       (o.deleted_at IS NOT NULL) AS deleted, convert_from(o.calendardata, 'UTF8') AS calendardata
  FROM oc_calendarobjects o JOIN oc_calendars c ON c.id = o.calendarid
 WHERE o.calendartype = 0 AND c.principaluri IN {_OWNERS}
 ORDER BY c.principaluri, c.uri, o.uid, o.id
""",
    "shares": f"""
SELECT s.principaluri, s.access, c.principaluri AS owner, c.uri AS calendar_uri
  FROM oc_dav_shares s JOIN oc_calendars c ON c.id = s.resourceid
 WHERE s.type = 'calendar' AND c.principaluri IN {_OWNERS}
 ORDER BY c.principaluri, c.uri, s.principaluri, s.access
""",
    # iTip messages delivered to a user's scheduling inbox (one row per message)
    "inbox": f"""
SELECT s.principaluri, s.uri FROM oc_schedulingobjects s
 WHERE s.principaluri IN {_OWNERS}
 ORDER BY s.principaluri, s.uri
""",
    # May user X read each object (live or in the trash), and at which level? (recon §4.2, rules 1-4)
    #   full  X owns the calendar; or X holds a share and the object is PUBLIC; or CONFIDENTIAL with a
    #         read-write share
    #   busy  CONFIDENTIAL with a read-only share (times, UID and the word "Busy")
    #   time  no object access, but the event sits in a non-transparent calendar of its owner, so any
    #         authenticated user gets its interval through free/busy (rule 4; Sabre code, unverified end to end).
    #         Known limit (review N-7): an event that is itself TRANSP:TRANSPARENT or STATUS:CANCELLED is left
    #         out of free/busy but still gets `time` here; no seeded event or registered state has either
    #         (oracle.decide_level says the same). Campaign check of `time`: rule NR9-R1.
    #   none  otherwise (PRIVATE for every sharee; tasks without a share)
    # An object in the trash bin is `full` for the calendar's owner (Trashbin/DeletedCalendarObject.php: read
    # for the owner principal) and `none` for everyone else (a sharee's view of the trash is unverified).
    "reach": f"""
WITH px AS (
  SELECT 'principals/users/' || :'X' AS p
  UNION ALL
  SELECT 'principals/groups/' || g.gid FROM oc_group_user g WHERE g.uid = :'X'
), sh AS (
  SELECT resourceid, MIN(access) AS best FROM oc_dav_shares
   WHERE type = 'calendar' AND access IN (2, 3) AND principaluri IN (SELECT p FROM px)
   GROUP BY resourceid
), un AS (
  SELECT resourceid FROM oc_dav_shares
   WHERE type = 'calendar' AND access = 5 AND principaluri IN (SELECT p FROM px)
)
SELECT o.id, o.uid, o.uri, o.componenttype, o.classification,
       c.principaluri, c.uri AS calendar_uri,
       CASE
         WHEN c.principaluri = 'principals/users/' || :'X' THEN 'full'
         WHEN o.deleted_at IS NOT NULL THEN 'none'
         WHEN sh.best IS NOT NULL AND c.id NOT IN (SELECT resourceid FROM un) AND o.classification = 0 THEN 'full'
         WHEN sh.best = 2 AND c.id NOT IN (SELECT resourceid FROM un) AND o.classification = 2 THEN 'full'
         WHEN sh.best = 3 AND c.id NOT IN (SELECT resourceid FROM un) AND o.classification = 2 THEN 'busy'
         WHEN o.componenttype = 'VEVENT' AND c.transparent = 0 THEN 'time'
         ELSE 'none'
       END AS level
  FROM oc_calendarobjects o
  JOIN oc_calendars c ON c.id = o.calendarid
  LEFT JOIN sh ON sh.resourceid = c.id
 WHERE o.calendartype = 0 AND c.deleted_at IS NULL
   AND c.principaluri IN {_OWNERS}
 ORDER BY c.principaluri, c.uri, o.uid, o.id
""",
}


# Read-only, enforced by the database, not only by construction (review W-4). The psql session runs as the
# image's `nextcloud` role, which owns the schema, so two guards hold before and around every statement:
#   * connection: libpq's PGOPTIONS sets `default_transaction_read_only=on` when the session starts, before
#     any SQL text is read (passed with `docker compose exec -e`, so no shell sees it);
#   * statement: the SQL sent starts with SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY.
# A write in either case fails with "cannot execute ... in a read-only transaction". psql runs with -q, which
# prints no command tag for the SET; any stray output fails the JSON parse (fail closed).
READ_ONLY_PGOPTIONS = "PGOPTIONS=-c default_transaction_read_only=on"
READ_ONLY_PREFIX = "SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY;\n"


class NcPsqlDb(PsqlDb):
    """`PsqlDb` with this module's statements, in a read-only session. `execute` is refused."""

    def __init__(self, project: str = "oj-c-nc", compose_file: Optional[str] = None, service: str = "pg",
                 user: str = "nextcloud", database: str = "nextcloud", **kw):
        super().__init__(project, compose_file, service=service, user=user, database=database, **kw)

    def command(self, params: Dict[str, str]) -> List[str]:
        cmd = super().command(params)
        i = cmd.index("-T") + 1                          # `exec -T -e PGOPTIONS=... <service> psql ...`
        return cmd[:i] + ["-e", READ_ONLY_PGOPTIONS] + cmd[i:]

    def rows(self, name: str, **params: str) -> List[dict]:
        if name not in SQL:
            raise DbError(f"unknown query {name!r}")
        out = self._run(name, READ_ONLY_PREFIX + self.wrap(SQL[name]), params)
        try:
            rows = json.loads(out) if out else []
        except ValueError:
            raise DbError(f"{name}: psql did not return JSON: {out[:200]}") from None
        if not isinstance(rows, list):
            raise DbError(f"{name}: unexpected result shape")
        return rows

    def execute(self, name: str, **params: str) -> None:
        raise DbError("the Nextcloud harness has no statement that writes to the database")


__all__ = ["Db", "DbError", "NcPsqlDb", "SQL"]
