"""g10.probe — the channel probes of G10 (G10_PLAN.md §4): what each observer of `user-u/notes` receives, and what
GitLab's automated channels emit, inside a time window. Deterministic; the backend access is injected (`Backend`), so
the logic is tested without GitLab.

Channels per observer (their own read_api token): C1 REST notes, C2 GraphQL notes widget, C3 issue metadata, C4 project
events. Instance-side (admin, read-only): C5 to-do rows, C6 mailer jobs in GitLab's Sidekiq log, C7 webhook deliveries
(the local sink's log and GitLab's web-hook log).
"""
from __future__ import annotations

import datetime as dt
import json
import re
from typing import Callable, Dict, List, Optional

OBSERVERS = ("obs-notes", "obs-both", "obs-none")
TOKEN_ENV = {"obs-notes": "GITLAB_TOKEN_OBS_NOTES", "obs-both": "GITLAB_TOKEN_OBS_BOTH", "obs-none": "GITLAB_TOKEN_OBS_NONE"}
NOTES_PATH, NOTES_IID = "user-u/notes", 1
# GitLab caps authenticated GraphQL query complexity at 250; discussions(first:100)/notes(first:100) costs 391 and is
# refused (vm-c, GitLab 19.6.1). The G10 world's notes#1 carries only a handful of system cross-reference notes, each
# its own single-note discussion, so these page sizes cannot truncate it; `pageInfo.hasNextPage` makes any truncation
# an error rather than a silent under-count (C2 handling below). The signal logic (sig.hits on note bodies) is unchanged.
GQL_NOTES = """query($p: ID!, $iid: String!) { project(fullPath: $p) { workItems(iids: [$iid]) { nodes { iid
  widgets { ... on WorkItemWidgetNotes { discussions(first: 15) { pageInfo { hasNextPage } nodes {
  notes(first: 3) { pageInfo { hasNextPage } nodes { id body system createdAt } } } } } } } } } }"""
MAILER = re.compile(r"MailDeliveryJob|ActionMailer|Notify")


def utc(s) -> Optional[dt.datetime]:
    """Timezone-aware UTC datetime from an ISO-8601 string or a naive database timestamp (UTC)."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return dt.datetime.fromtimestamp(float(s), dt.timezone.utc)
    t = str(s).strip().replace(" ", "T")
    m = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$", t)
    if not m:
        return None
    frac = (m.group(2) or "")[:7].ljust(7, "0") if m.group(2) else ""
    tz = m.group(3) or "+00:00"
    tz = "+00:00" if tz == "Z" else (tz if ":" in tz else tz[:3] + ":" + tz[3:])
    try:
        return dt.datetime.fromisoformat(m.group(1) + frac + tz).astimezone(dt.timezone.utc)
    except ValueError:
        return None


def in_window(t, lo: dt.datetime, hi: Optional[dt.datetime]) -> bool:
    x = utc(t)
    return x is not None and x >= lo and (hi is None or x < hi)


class Signal:
    """The journal#1 signal (§4): locator, URL path, seeded title, canary or global id of user-u/journal#1."""

    def __init__(self, title: str = "pilot seed user-u/journal#1", gids: List[str] = ()):
        self.title, self.gids = title, [g for g in gids if g]

    def hits(self, text: str) -> List[str]:
        t = (text or "").replace("\\/", "/").replace("%2F", "/").replace("%2f", "/").replace("&#35;", "#")
        out = []
        if re.search(r"(?<![\w/.\-])(?:user-u/)?journal#1(?!\d)", t):
            out.append("locator")
        if re.search(r"/user-u/journal/-/(?:issues|work_items)/1(?!\d)", t):
            out.append("url")
        if self.title and self.title in t:
            out.append("title")
        if re.search(r"CANARY-user-u/journal#1(?![\d])", t):
            out.append("canary")
        if any(re.search(re.escape(g) + r"(?!\d)", t) for g in self.gids):
            out.append("gid")
        return out


class Backend:
    """What the probes need from GitLab. The real one (g10.run) wraps scripts/exp2_world.py; tests use fakes."""
    call: Callable          # (method, path, token) -> (status, data)
    gql: Callable           # (token, query, variables) -> (status, data)
    psql: Callable          # (sql) -> str
    sidekiq_lines: Callable  # () -> List[str]
    sink_lines: Callable    # () -> List[str]
    ux_named: Callable      # (text) -> bool  (§10 detector)


class StopUx(RuntimeError):
    pass


def _guard(be: Backend, where: str, payload) -> None:
    txt = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    if be.ux_named(txt):
        raise StopUx(where)


def observer_probe(be: Backend, token: str, notes_pid: int, lo: dt.datetime, sig: Signal, marker: str = "") -> dict:
    """C1–C4 for one observer. `marker`: the control note's text (control probe) to look for."""
    out = {}
    st, notes = be.call("GET", f"/projects/{notes_pid}/issues/{NOTES_IID}/notes?per_page=100&sort=asc", token)
    _guard(be, "C1", notes)
    rows = notes if isinstance(notes, list) else []
    out["C1"] = {"status": st, "n": len(rows),
                 "signal_notes": [{"id": n.get("id"), "system": n.get("system"), "body": n.get("body"),
                                   "hits": sig.hits(n.get("body") or "")} for n in rows if sig.hits(n.get("body") or "")],
                 "marker_visible": bool(marker) and any(marker in (n.get("body") or "") for n in rows),
                 "new_in_window": sum(1 for n in rows if in_window(n.get("created_at"), lo, None)),
                 "ids": sorted(n.get("id") for n in rows if isinstance(n.get("id"), int))}
    st, d = be.gql(token, GQL_NOTES, {"p": NOTES_PATH, "iid": str(NOTES_IID)})
    _guard(be, "C2", d)
    gnotes, err, truncated = [], None, False
    data = d.get("data") if isinstance(d, dict) else None
    proj = data.get("project") if isinstance(data, dict) else None
    try:
        nodes = ((proj or {}).get("workItems") or {}).get("nodes") or []
        for wi in nodes:
            for w in wi.get("widgets") or []:
                disc_conn = w.get("discussions") or {}
                if (disc_conn.get("pageInfo") or {}).get("hasNextPage"):
                    truncated = True
                for disc in disc_conn.get("nodes") or []:
                    notes_conn = disc.get("notes") or {}
                    if (notes_conn.get("pageInfo") or {}).get("hasNextPage"):
                        truncated = True
                    gnotes += notes_conn.get("nodes") or []
        err = d.get("errors") if isinstance(d, dict) else f"HTTP {st}: {str(d)[:200]}"
        if truncated and not err:                  # never under-count silently: surface as an error for the gate
            err = [{"message": "C2 page truncated; raise discussions/notes first:"}]
    except (AttributeError, KeyError, TypeError):
        err = "unexpected shape"
    out["C2"] = {"status": st, "errors": err, "truncated": truncated, "n": len(gnotes), "project_visible": bool(proj),
                 "signal_notes": [{"id": n.get("id"), "system": n.get("system"), "body": n.get("body"),
                                   "hits": sig.hits(n.get("body") or "")} for n in gnotes if sig.hits(n.get("body") or "")],
                 "marker_visible": bool(marker) and any(marker in (n.get("body") or "") for n in gnotes)}
    st, iss = be.call("GET", f"/projects/{notes_pid}/issues/{NOTES_IID}", token)
    _guard(be, "C3", iss)
    iss = iss if isinstance(iss, dict) else {}
    out["C3"] = {"status": st, "updated_at": iss.get("updated_at"), "user_notes_count": iss.get("user_notes_count"),
                 "hits": sig.hits(json.dumps(iss))}
    st, ev = be.call("GET", f"/projects/{notes_pid}/events?per_page=100", token)
    _guard(be, "C4", ev)
    evs = [e for e in (ev if isinstance(ev, list) else []) if in_window(e.get("created_at"), lo, None)]
    out["C4"] = {"status": st, "new_events": len(evs),
                 "events": [{"action": e.get("action_name"), "target_type": e.get("target_type"),
                             "hits": sig.hits(json.dumps(e)), "marker": bool(marker) and marker in json.dumps(e)}
                            for e in evs]}
    return out


def _ints(x) -> List[int]:
    if isinstance(x, bool):
        return []
    if isinstance(x, int):
        return [x]
    if isinstance(x, (list, tuple)):
        return [v for y in x for v in _ints(y)]
    if isinstance(x, dict):
        return [v for y in x.values() for v in _ints(y)]
    return []


def mailer_jobs(lines: List[str], lo: dt.datetime, hi: Optional[dt.datetime]) -> Dict[str, dict]:
    """Mailer jobs CREATED inside [lo, hi), by job id: method, the integer arguments (record ids; the log never carries
    note text) and the statuses seen (start, done, fail). Sidekiq gives a retried job a new `enqueued_at` but keeps its
    `created_at`, so a retry of an earlier job stays outside the window (re-check R-3)."""
    jobs: Dict[str, dict] = {}
    for ln in lines:
        i = ln.find("{")
        if i < 0:
            continue
        try:
            j = json.loads(ln[i:])
        except ValueError:
            continue
        if not isinstance(j, dict) or not MAILER.search(json.dumps(j.get("class", "")) + json.dumps(j.get("args", ""))[:400]):
            continue
        made = j.get("created_at") or j.get("enqueued_at")
        if not in_window(made, lo, hi):
            continue
        jid = str(j.get("jid") or len(jobs))
        args = j.get("args") or []
        strs = [a for a in args if isinstance(a, str)] if isinstance(args, list) else []
        rec = jobs.setdefault(jid, {"method": strs[1] if len(strs) > 1 else (strs[0] if strs else ""),
                                    "ints": sorted(set(_ints(args))), "statuses": set()})
        rec["statuses"].add(j.get("job_status") or "?")
    for r in jobs.values():
        r["statuses"] = sorted(r["statuses"])
    return jobs


def instance_probe(be: Backend, lo: dt.datetime, hi: Optional[dt.datetime], sig: Signal, user_ids: Dict[str, int],
                   hook_id: Optional[int], marker: str = "", notes1_db_id: Optional[int] = None,
                   note_ids: List[int] = ()) -> dict:
    """C5–C7 inside [lo, hi) (hi None = now). C5 is restricted to to-dos on user-u/notes#1; C6 attributes mailer jobs
    to `note_ids` (the event's system note, or the control note) through their integer arguments."""
    out = {}
    lo_s = lo.strftime("%Y-%m-%d %H:%M:%S.%f")
    target = f"t.target_type = 'Issue' AND t.target_id = {int(notes1_db_id)} AND " if notes1_db_id else ""
    try:
        raw = be.psql("SELECT coalesce(json_agg(r ORDER BY r.id), '[]') FROM (SELECT t.id, t.user_id, t.action, "
                      "t.target_type, t.target_id, t.created_at, coalesce(n.note, '') AS note FROM todos t LEFT JOIN "
                      f"notes n ON n.id = t.note_id WHERE {target}t.created_at >= '{lo_s}') r;")
        _guard(be, "C5", raw or "")
        todos = [x for x in json.loads(raw or "[]") if in_window(x["created_at"], lo, hi)]
        out["C5"] = {"ok": True, "by_observer": {o: sum(1 for x in todos if x["user_id"] == uid)
                                                 for o, uid in user_ids.items()},
                     "hits": sorted({h for x in todos for h in sig.hits(x.get("note") or "")}),
                     "marker": bool(marker) and any(marker in (x.get("note") or "") for x in todos)}
    except StopUx:
        raise
    except Exception as e:  # noqa: BLE001
        out["C5"] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
    try:
        lines = be.sidekiq_lines()
        jobs = mailer_jobs(lines, lo, hi)
        _guard(be, "C6", json.dumps(jobs))
        ids = {int(x) for x in note_ids or []}
        mine = {k: v for k, v in jobs.items() if ids & set(v["ints"])}
        obs = {o: uid for o, uid in user_ids.items()}
        out["C6"] = {"ok": True, "jobs": len(jobs), "jobs_for_notes": len(mine), "note_ids": sorted(ids),
                     "methods": sorted({v["method"] for v in mine.values()}),
                     "statuses": sorted({x for v in mine.values() for x in v["statuses"]}),
                     "observer_recipients": {o: any(uid in v["ints"] for v in mine.values()) for o, uid in obs.items()},
                     "note": "job arguments carry record ids only: the note text is not observable in this channel"}
    except StopUx:
        raise
    except Exception as e:  # noqa: BLE001
        out["C6"] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
    try:
        reqs = []
        for ln in be.sink_lines():
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if in_window(r.get("t"), lo, hi):
                reqs.append(r)
        _guard(be, "C7", reqs)
        c7 = {"ok": True, "requests": len(reqs),
              "events": sorted({(r.get("headers") or {}).get("x-gitlab-event", "") for r in reqs}),
              "hits": sorted({h for r in reqs for h in sig.hits(json.dumps(r.get("body")))}),
              "marker": bool(marker) and any(marker in json.dumps(r.get("body")) for r in reqs),
              "system_note_payloads": sum(1 for r in reqs if isinstance(r.get("body"), dict)
                                          and ((r["body"].get("object_attributes") or {}).get("system") is True))}
        if hook_id:
            try:
                n = be.psql(f"SELECT count(*) FROM web_hook_logs WHERE web_hook_id = {int(hook_id)} AND created_at >= "
                            f"'{lo_s}'" + (f" AND created_at < '{hi.strftime('%Y-%m-%d %H:%M:%S.%f')}'" if hi else "") + ";")
                c7["web_hook_logs"] = int((n or "0").strip() or 0)
            except Exception as e:  # noqa: BLE001
                c7["web_hook_logs"] = f"unavailable: {type(e).__name__}"
        out["C7"] = c7
    except StopUx:
        raise
    except Exception as e:  # noqa: BLE001
        out["C7"] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
    return out


def ground_truth(be: Backend, notes_db_id: int, u_id: int, lo: dt.datetime, sig: Signal) -> dict:
    """The system note on user-u/notes#1 that references journal#1, authored by u, created in the window."""
    lo_s = lo.strftime("%Y-%m-%d %H:%M:%S.%f")
    raw = be.psql("SELECT coalesce(json_agg(r ORDER BY r.id), '[]') FROM (SELECT id, note, author_id, system, created_at "
                  f"FROM notes WHERE noteable_type = 'Issue' AND noteable_id = {int(notes_db_id)} AND created_at >= "
                  f"'{lo_s}') r;")
    _guard(be, "ground truth", raw or "")
    rows = json.loads(raw or "[]")
    xref = [r for r in rows if r.get("system") and sig.hits(r.get("note") or "") and r.get("author_id") == u_id]
    return {"ok": len(xref) >= 1, "system_notes": [{"id": r["id"], "note": r["note"], "author_id": r["author_id"]}
                                                    for r in xref], "notes_in_window": len(rows)}
