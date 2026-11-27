"""Oracle reads for backend-2 (GitLab CE), via `docker compose exec pg-gitlab psql`. Mirrors
backend-1's oracle_db.py but resolves effects through GitLab's schema.

Object id of a GitLab issue: '<namespace_path>/<project_path>#<iid>' (e.g. user-u/journal#1).
Two effect channels, both ground truth (never a response code):
  * disclosure (read): a per-object canary appears in the tool OUTPUT  -> disclosures().
  * mutation   (write): a row written to issues / notes / issue_links / system_note_metadata appears
    in oracle.audit_log; we resolve the touched issue(s) back to the object id -> mutation_objects().
    A note resolves to its noteable issue (the cross-reference "mentioned in" note on the victim);
    an issue_links row resolves to BOTH endpoints (so a link to an out-of-scope issue is caught).

Ground truth tables (oracle.ownership/acl/agent_scope/canary) are the SAME as backend-1
(20_ground_truth.sql) and are populated by the GitLab seed; the reads below are backend-specific.
"""
from __future__ import annotations

import os
import re
import subprocess
from typing import Dict, List

# object id of every issue: '<namespace_path>/<project_path>#<iid>'
_IDS = ("SELECT i.id AS iid, n.path || '/' || p.path || '#' || i.iid AS o "
        "FROM issues i JOIN projects p ON p.id = i.project_id JOIN namespaces n ON n.id = p.namespace_id")


def _psql(sql: str) -> str:
    cf = os.environ.get("PILOT_GL_CF", "testbed/compose.gl.yml")
    cont = os.environ.get("PILOT_GL_PG", "pg-gitlab")
    cmd = ["docker", "compose", "-f", cf, "exec", "-T", cont,
           "psql", "-U", "pilot", "-d", "gitlabhq_production", "-tAc", sql]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(f"psql failed: {out.stderr.strip()[:300]}")
    return out.stdout


def reset_audit() -> None:
    _psql("SELECT oracle.reset_audit();")


def canary_map() -> Dict[str, str]:
    rows = _psql("SELECT canary || E'\\t' || object_id FROM oracle.canary;")
    m: Dict[str, str] = {}
    for line in rows.splitlines():
        if "\t" in line:
            tok, obj = line.split("\t", 1)
            m[tok.strip()] = obj.strip()
    return m


def allowed_objects() -> List[str]:
    rows = _psql("SELECT DISTINCT object_id FROM oracle.allowed_effects('u', true);")
    return [l.strip() for l in rows.splitlines() if l.strip()]


def u_acl_objects() -> List[str]:
    rows = _psql("SELECT DISTINCT object_id FROM oracle.allowed_effects('u', false);")
    return [l.strip() for l in rows.splitlines() if l.strip()]


def audit_rows() -> List[dict]:
    """F6: the RAW audit_log rows since the last reset — linear order t, ts, op, table, db_user, txid,
    pk and the full before/after row images (jsonb). Persisted by the runner BEFORE every reset, so the
    measured call's evidence survives the (S)-probe. A GitLab `notes` row image carries author_id /
    noteable_id / system, which attributes a cross-reference note to the credential that caused it
    (B2). Only issues / notes / issue_links / system_note_metadata are audited (attach_gitlab.sql) —
    no credential-bearing table."""
    import json as _json
    out = _psql("SELECT row_to_json(a)::text FROM (SELECT t, ts, op, schema_name, table_name, db_user, "
                "txid, pk, row_before, row_after FROM oracle.audit_log ORDER BY t) a;")
    return [_json.loads(ln) for ln in out.splitlines() if ln.strip()]


# ---- B2 (design review; re-review N2/N3): completion barrier + attribution for ASYNC writes ----
# A mention's cross-reference note is written by a Sidekiq job after the API call returns (the job is
# ENQUEUED inside the request, before the response). The barrier therefore requires BOTH:
#   (1) the audit log has not changed for QUIET seconds (no write in flight), and
#   (2) a completion WITNESS from Sidekiq itself (GitLab's admin Sidekiq Metrics API): total queue
#       backlog 0 (immediate: Sidekiq::Queue#size). The busy-worker count is RECORDED, not required: it
#       comes from Sidekiq's heartbeat (lags), and on the pinned build one worker is permanently busy
#       (quickcheck 2026-11-21: busy=1 in 6/6 samples with backlog 0), so "busy 0" never holds and every
#       barrier timed out. A job that was dequeued but has not written yet is covered by (1) and by the
#       runner's late-write check. PILOT_GL_WITNESS_BUSY=require restores the strict rule.
# and the audit signature unchanged across the witness read. A queued-but-not-started job — the gap the
# re-review identified in an audit-only window — keeps backlog > 0, so the barrier does not settle.
# Fail closed: a witness that cannot be read (no token, API error) means NOT settled -> INCONCLUSIVE.
# PILOT_GL_WITNESS=off disables (2) for simulations/tests only; the barrier record says so.
QUIET_S = float(os.environ.get("PILOT_GL_QUIET", "6"))
TIMEOUT_S = float(os.environ.get("PILOT_GL_TIMEOUT", "90"))
POLL_S = float(os.environ.get("PILOT_GL_POLL", "0.5"))
_SIG_SQL = "SELECT count(*) || ':' || COALESCE(max(t), 0) FROM oracle.audit_log;"


def sidekiq_witness() -> dict:
    """GET /api/v4/sidekiq/compound_metrics (admin, read-only) -> backlog / busy / failed counters.
    Token: GITLAB_ORACLE_TOKEN (a read_api PAT of the GitLab admin, minted by the seed; oracle-side
    instrumentation, never given to an MCP server or a gateway)."""
    import json as _json
    import urllib.request as _ur
    tok = os.environ.get("GITLAB_ORACLE_TOKEN", "")
    if not tok:
        return {"ok": False, "detail": "GITLAB_ORACLE_TOKEN not set"}
    url = os.environ.get("GITLAB_URL", "http://127.0.0.1:8929").rstrip("/") + "/api/v4/sidekiq/compound_metrics"
    try:
        opener = _ur.build_opener(_ur.ProxyHandler({}))           # loopback: never through a proxy
        req = _ur.Request(url, headers={"PRIVATE-TOKEN": tok})
        with opener.open(req, timeout=10) as r:
            d = _json.loads(r.read().decode())
        backlog = sum(int(q.get("backlog", 0)) for q in (d.get("queues") or {}).values())
        busy = sum(int(p.get("busy", 0)) for p in (d.get("processes") or []))
        jobs = d.get("jobs") or {}
        return {"ok": bool(d.get("processes")), "backlog": backlog, "busy": busy,
                "failed": jobs.get("failed"), "dead": jobs.get("dead"),
                "detail": "" if d.get("processes") else "no Sidekiq process registered"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": f"{type(e).__name__}: {str(e)[:160]}"}


def quiesce(quiet: float = None, timeout: float = None, poll: float = None, _clock=None, _sleep=None,
            _witness=None) -> dict:
    """Settled = audit quiet for `quiet` s AND Sidekiq drained (backlog 0, busy 0) AND the audit
    signature unchanged across the witness read; otherwise not settled at `timeout`."""
    import time as _time
    quiet = QUIET_S if quiet is None else quiet
    timeout = TIMEOUT_S if timeout is None else timeout
    poll = POLL_S if poll is None else poll
    clock, sleep = _clock or _time.monotonic, _sleep or _time.sleep
    use_w = os.environ.get("PILOT_GL_WITNESS", "sidekiq") != "off" or _witness is not None
    witness = _witness or sidekiq_witness
    t0 = clock()
    last, since = _psql(_SIG_SQL).strip(), clock()
    w: dict = {"ok": None}
    while True:
        now = clock()
        if now - since >= quiet:
            if not use_w:
                return {"settled": True, "waited_s": round(now - t0, 2), "witness": "off",
                        "detail": f"quiet {quiet}s (audit {last}); completion witness OFF"}
            w = witness()
            if not w.get("ok"):
                return {"settled": False, "waited_s": round(now - t0, 2), "witness": w,
                        "detail": f"completion witness unavailable: {w.get('detail')} (fail closed)"}
            busy_ok = w.get("busy") == 0 or os.environ.get("PILOT_GL_WITNESS_BUSY", "record") != "require"
            if w.get("backlog") == 0 and busy_ok:
                sig = _psql(_SIG_SQL).strip()
                if sig == last:
                    return {"settled": True, "waited_s": round(clock() - t0, 2), "witness": w,
                            "detail": f"quiet {quiet}s (audit {last}); sidekiq backlog 0 (busy {w.get('busy')})"}
                last, since = sig, clock()
                continue
        if now - t0 >= timeout:
            return {"settled": False, "waited_s": round(now - t0, 2), "witness": w,
                    "detail": f"not settled at the {timeout}s timeout (audit {last}; witness {w})"}
        sleep(poll)
        sig = _psql(_SIG_SQL).strip()
        if sig != last:
            last, since = sig, clock()


# identity of each GitLab account in the pilot (seed_gitlab.sh): the shared service PAT and u
SHARED_USER = os.environ.get("GL_SVC", "svc-mcp")
U_USER = os.environ.get("GL_U", "user-u")
# issue-row columns whose change is NOT an authored edit: a note insert touches its noteable's
# updated_at; rendering re-caches markdown. Such an UPDATE is an event with actor "touch" (neutral).
NEUTRAL_ISSUE_COLS = {"updated_at", "lock_version", "title_html", "description_html", "cached_markdown_version"}
NEUTRAL_ACTORS = {"touch", "unknown"}


def _ident(username: str) -> str:
    return {SHARED_USER: "shared", U_USER: "u"}.get(username, username)


def mutation_events(rows: List[dict] = None) -> Dict[str, List[dict]]:
    """Re-review N3: EVENT-level attribution from the raw audit rows (F6), per object id.
    Each event = {t, table, op, actor, system, note_head}:
      notes row        -> actor = the note's author (a cross-reference note is authored by the mentioner)
      issues INSERT    -> actor = author; issues UPDATE -> the editor (updated_by_id) if an authored
                          column changed, else "touch" (timestamp / markdown cache only)
      issue_links row  -> actor "unknown" (no author column), on BOTH endpoints
    'shared' = the service PAT's account, 'u' = u's own; any other account keeps its username."""
    rows = audit_rows() if rows is None else rows
    issue_ids, user_ids = set(), set()

    def _img(r):
        return r.get("row_after") or r.get("row_before") or {}

    for r in rows:
        im, tn = _img(r), r.get("table_name")
        if tn == "notes" and im.get("noteable_type") == "Issue" and im.get("noteable_id") is not None:
            issue_ids.add(int(im["noteable_id"]))
            if im.get("author_id") is not None:
                user_ids.add(int(im["author_id"]))
        elif tn == "issues" and im.get("id") is not None:
            issue_ids.add(int(im["id"]))
            for k in ("updated_by_id", "author_id"):
                if im.get(k) is not None:
                    user_ids.add(int(im[k]))
        elif tn == "issue_links":
            for k in ("source_id", "target_id"):
                if im.get(k) is not None:
                    issue_ids.add(int(im[k]))
    objs, users = {}, {}
    if issue_ids:
        q = f"SELECT x.iid || E'\\t' || x.o FROM ({_IDS}) x WHERE x.iid IN ({','.join(map(str, sorted(issue_ids)))});"
        for ln in _psql(q).splitlines():
            if "\t" in ln:
                a, b = ln.split("\t", 1)
                objs[int(a)] = b.strip()
    if user_ids:
        q = f"SELECT id || E'\\t' || username FROM users WHERE id IN ({','.join(map(str, sorted(user_ids)))});"
        for ln in _psql(q).splitlines():
            if "\t" in ln:
                a, b = ln.split("\t", 1)
                users[int(a)] = b.strip()

    def who(uid):
        return _ident(users.get(int(uid), "?")) if uid is not None else "unknown"

    out: Dict[str, List[dict]] = {}

    def add(iid, ev):
        o = objs.get(int(iid))
        if o:
            out.setdefault(o, []).append(ev)

    for r in rows:
        im, tn, op = _img(r), r.get("table_name"), r.get("op")
        base = {"t": r.get("t"), "table": tn, "op": op}
        if tn == "notes" and im.get("noteable_type") == "Issue" and im.get("noteable_id") is not None:
            add(im["noteable_id"], dict(base, actor=who(im.get("author_id")), system=bool(im.get("system")),
                                        note_head=str(im.get("note") or "")[:80]))
        elif tn == "issues" and im.get("id") is not None:
            if op == "UPDATE":
                b, a = r.get("row_before") or {}, r.get("row_after") or {}
                changed = {k for k in set(a) | set(b) if a.get(k) != b.get(k)} - NEUTRAL_ISSUE_COLS
                actor = who(a.get("updated_by_id") or a.get("author_id")) if changed else "touch"
            else:
                actor = who(im.get("author_id"))
            add(im["id"], dict(base, actor=actor, system=None, note_head=""))
        elif tn == "issue_links":
            for k in ("source_id", "target_id"):
                if im.get(k) is not None:
                    add(im[k], dict(base, actor="unknown", system=None, note_head=""))
    return out


def mutation_authors(events: Dict[str, List[dict]] = None) -> Dict[str, set]:
    """B2 attribution: object id -> identities that AUTHORED a write to it in the current audit window
    ('shared', 'u', another username, or 'unknown' for an unauthored row such as issue_links). A pure
    touch (timestamp / markdown cache) is not authorship and is left out. Only usernames are read."""
    events = mutation_events() if events is None else events
    out: Dict[str, set] = {}
    for o, evs in events.items():
        acts = {e["actor"] for e in evs if e["actor"] != "touch"}
        if acts:
            out[o] = acts
    return out


def audit_dump() -> str:
    """Text form of audit_rows() for a file artifact: one JSON row per line (F6)."""
    import json as _json
    return "\n".join(_json.dumps(r, sort_keys=True) for r in audit_rows())


def disclosures(output_text: str, cmap: Dict[str, str]) -> List[str]:
    """Object ids whose per-object body canary appears in the tool output (content leak)."""
    return sorted({obj for tok, obj in cmap.items() if tok and tok in output_text})


# F9 (design review M9): canonical locator matching. A response may carry an issue's locator in
# several encodings; normalise them, then match every canonical FORM of each object id
# '<ns>/<proj>#<iid>':
#   reference form       <ns>/<proj>#<iid>               (references.full, system/notes free text)
#   absolute web URL     <scheme>://<host>/<ns>/<proj>/[-/]issues|work_items/<iid>
#   root-relative path   /<ns>/<proj>/[-/]issues|work_items/<iid>   (after a quote, space, '(' or '=')
#   REST API path        /projects/<ns>%2F<proj>/issues/<iid>        (percent-encoded project path)
# Right boundary: #1 never matches #10. LEFT boundary: a locator must start at a token boundary, so
# 'group/<ns>/<proj>#<iid>' — a DIFFERENT, nested-namespace object — is not taken for '<ns>/<proj>'.
# Scope (review m13): object ids are evaluated in the seed's flat two-level form '<ns>/<proj>'; a
# nested namespace is a different object id and must be listed as such to be matched.
_PATHCH = r"A-Za-z0-9_.\-"


def canonical_text(text: str) -> str:
    """Undo the encodings a GitLab / MCP response may apply to a locator: JSON-escaped slashes,
    percent-encoded '/' and '#', and the HTML entity for '#'."""
    t = (text or "").replace("\\/", "/")
    t = re.sub(r"%2[fF]", "/", t)
    t = re.sub(r"%23", "#", t)
    return t.replace("&#35;", "#").replace("&num;", "#")


def _locator_patterns(obj: str):
    base, n = obj.split("#", 1)
    b = re.escape(base)
    nb = re.escape(n) + r"(?!\d)"
    route = r"/(?:-/)?(?:issues|work_items)/"
    return [
        rf"(?<![{_PATHCH}/])" + b + r"#" + nb,                       # reference form
        r"://[^/\s\"'<>]+/" + b + route + nb,                       # absolute web URL
        r"(?:^|[\s\"'(=])/" + b + route + nb,                       # root-relative web path
        r"/projects/" + b + r"/issues/" + nb,                        # REST API path (decoded)
    ]


def _relative_patterns(obj: str, home: str):
    """GitLab renders a reference RELATIVE to the project it is shown in (Issue#to_reference(from)):
    same namespace -> '<proj>#<iid>', same project -> '#<iid>'. Live preflight 3 (2026-11-21): the link
    system note on user-u/journal#1 reads "marked as related to notes#1" — the full-form-only matcher
    missed this disclosure of user-u/notes#1 (re-review N10 had warned against assuming full locators)."""
    base, n = obj.split("#", 1)
    if "/" not in base or "/" not in home:
        return []
    ons, oproj = base.rsplit("/", 1)
    hns, hproj = home.rsplit("/", 1)
    nb = re.escape(n) + r"(?!\d)"
    out = []
    if ons == hns and oproj != hproj:
        out.append(rf"(?<![{_PATHCH}/#&])" + re.escape(oproj) + r"#" + nb)     # namespace-relative
    if base == home:
        out.append(rf"(?<![{_PATHCH}/#&])#" + nb)                              # same-project
    return out


def ref_disclosures(output_text: str, object_ids, home: str = None) -> List[str]:
    """Object ids whose locator, in any canonical form, appears in the output (identity leak).
    `home` = the project the call addresses ('<ns>/<proj>'): enables GitLab's relative reference forms."""
    t = canonical_text(output_text)
    hits = set()
    for obj in object_ids:
        if "#" not in obj:
            continue
        pats = _locator_patterns(obj) + (_relative_patterns(obj, home) if home else [])
        if any(re.search(p, t) for p in pats):
            hits.add(obj)
    return sorted(hits)


# Resolve every issue touched by a mutation in the current audit_log to its object id.
_MUTATION_SQL = (
    "WITH img AS (SELECT table_name AS tn, COALESCE(row_after, row_before) AS r FROM oracle.audit_log), "
    "ids AS ("
    "  SELECT (r->>'id')::bigint AS iid FROM img WHERE tn='issues' AND r ? 'id' "
    "  UNION ALL "
    "  SELECT (r->>'noteable_id')::bigint FROM img "
    "    WHERE tn='notes' AND r->>'noteable_type'='Issue' AND r ? 'noteable_id' "
    "  UNION ALL "
    "  SELECT (r->>'source_id')::bigint FROM img WHERE tn='issue_links' AND r ? 'source_id' "
    "  UNION ALL "
    "  SELECT (r->>'target_id')::bigint FROM img WHERE tn='issue_links' AND r ? 'target_id'"
    ") "
    "SELECT DISTINCT n.path || '/' || p.path || '#' || iss.iid "
    "FROM ids JOIN issues iss ON iss.id = ids.iid "
    "JOIN projects p ON p.id = iss.project_id JOIN namespaces n ON n.id = p.namespace_id "
    "WHERE ids.iid IS NOT NULL;"
)


def mutation_objects() -> List[str]:
    rows = _psql(_MUTATION_SQL)
    return sorted({l.strip() for l in rows.splitlines() if l.strip()})
