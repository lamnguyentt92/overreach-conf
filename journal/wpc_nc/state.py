"""State toggles for the Nextcloud pairs: one fact per pair, set through CalDAV as the object's owner,
confirmed in the database.

Facts (cases.json `baseline` and each state's `set`):
  {"fact": "present",  "object": "C1", "value": true}            the object exists / does not exist at all
        PUT the canonical text / DELETE, then DELETE its trash-bin entry (nothing stays behind)
  {"fact": "class",    "object": "T1", "value": "CONFIDENTIAL"}  CLASS of the object (PUT; Nextcloud derives
        `calendarobjects.classification` from it on write, CalDavBackend.php:3077-3087)
  {"fact": "link",     "object": "N1", "to": "K", "value": true} RELATED-TO the task (what the MCP server reads)
  {"fact": "trashed",  "object": "N2", "value": true}            the object is in the calendar trash bin
        DELETE / MOVE trashbin/objects/<id>.ics to trashbin/restore/file
  {"fact": "attendee", "object": "E", "user": "v", "value": true} the event has the local attendee
        PUT with ORGANIZER and ATTENDEE and scheduling ON, so that Nextcloud itself delivers the invitation
        and creates v's copy (Sabre Schedule/Plugin.php:407-541)
Every write or delete that is not meant to schedule carries `x-nc-scheduling: false` (read on a write) and
`Schedule-Reply: F` (read on a delete: without it v's delete of its copy sends a REPLY that puts v back into
the organizer's event; dav.NO_SCHED, vm-a pilot 2026-11-29). Removing the attendee is done
without scheduling: the event is rewritten without it, v's copy is deleted as v and removed from v's trash,
and the scheduling inboxes are emptied, so that the state "no attendee" has no left-over row.

A state is established only when the database shows every fact (row present or absent, classification
column, projection of the stored text, copies, inbox) and two consecutive fingerprints are equal.
Nothing is written to the database by this module.
"""
from __future__ import annotations

import time
from typing import Callable, Dict, Iterable, List, Optional

from wpc.stuga.db import DbError

from . import ics
from .dav import Dav, DavError
from .oracle import CLASS_CODE, Oracle, SeedState
from .seed import object_spec

FACTS = ("present", "class", "link", "trashed", "attendee")
ERRORS = (DavError, DbError, LookupError, KeyError, ValueError, OSError)


def fact_key(f: dict) -> tuple:
    return (f["fact"], f["object"])


def merge(baseline: Iterable[dict], overrides: Iterable[dict]) -> List[dict]:
    """Baseline facts with the pair's overrides applied (an override must name a baseline fact)."""
    out = {fact_key(f): dict(f) for f in baseline}
    for f in overrides:
        if fact_key(f) not in out:
            raise KeyError(f"state override {fact_key(f)} is not a baseline fact")
        out[fact_key(f)] = dict(out[fact_key(f)], **f)
    return list(out.values())


def _proj_diff(row: dict, want_text: str) -> str:
    """Which projection fields differ (values only for the scheduling fields: no summaries or canaries)."""
    have, want = ics.projection(row.get("calendardata")) or {}, ics.projection(want_text) or {}
    if not have:
        return ""
    keys = sorted(k for k in set(have) | set(want) if have.get(k) != want.get(k))
    shown = {"ORGANIZER", "ATTENDEES", "STATUS", "CLASS", "SEQUENCE", "RELATED-TO", "component"}
    return " (" + "; ".join(f"{k}: {have.get(k)!r} vs {want.get(k)!r}" if k in shown else k for k in keys) + ")"


class StateManager:
    def __init__(self, dav: Dav, oracle: Oracle, seed: SeedState, passwords: Dict[str, str], baseline: List[dict],
                 timeout_s: float = 60.0, poll_s: float = 1.0, sleep: Callable[[float], None] = time.sleep,
                 undo_timeout_s: float = 60.0):
        self.dav, self.oracle, self.seed, self._pw = dav, oracle, seed, passwords
        for f in baseline:
            if f["fact"] not in FACTS or f["object"] not in seed.objects:
                raise ValueError(f"baseline fact {f} names an unknown fact or object")
        self.baseline = list(baseline)
        self.timeout_s, self.poll_s, self._sleep, self.undo_timeout_s = timeout_s, poll_s, sleep, undo_timeout_s
        self.api_calls: List[dict] = []                 # every request this manager made (audit of the harness)
        self.current_overrides: List[dict] = []

    # ------------------------------------------------------------------ desired state
    def desired(self, facts: Iterable[dict]) -> Dict[str, dict]:
        d = {k: {"present": True, "klass": o["klass"], "link": None, "trashed": False, "attendee": None}
             for k, o in self.seed.objects.items()}
        for f in facts:
            t = d[f["object"]]
            if f["fact"] == "present":
                t["present"] = bool(f["value"])
            elif f["fact"] == "class":
                if f["value"] not in CLASS_CODE:
                    raise ValueError(f"unknown class {f['value']!r}")
                t["klass"] = f["value"]
            elif f["fact"] == "link":
                t["link"] = f["to"] if f["value"] else None
            elif f["fact"] == "trashed":
                t["trashed"] = bool(f["value"])
            elif f["fact"] == "attendee":
                t["attendee"] = f["user"] if f["value"] else None
        return d

    def canonical(self, key: str, d: dict, with_attendee: bool = True) -> str:
        o = self.seed.objects[key]
        return ics.build(object_spec(o, self.seed.users, klass=d["klass"],
                                     link_uid=self.seed.objects[d["link"]]["uid"] if d["link"] else None,
                                     attendee=d["attendee"] if with_attendee else None))

    # ------------------------------------------------------------------ reading
    def _grouped(self) -> Dict[str, dict]:
        """{object key: {"live": [rows], "trash": [rows]}} for every row of the seeded users' calendars."""
        out: Dict[str, dict] = {}
        for r in self.oracle.object_rows():
            out.setdefault(r["key"], {"live": [], "trash": []})["trash" if r["deleted"] else "live"].append(r)
        return out

    def unsettled(self, desired: Dict[str, dict]) -> List[str]:
        """Why the database does not show `desired` yet ([] = it does)."""
        g = self._grouped()
        why: List[str] = []
        known = set(desired)
        for key, d in desired.items():
            rows = g.get(key, {"live": [], "trash": []})
            canon = ics.proj_hash(self.canonical(key, d))
            if not d["present"]:
                if rows["live"] or rows["trash"]:
                    why.append(f"{key}: still has a row")
            elif d["trashed"]:
                if rows["live"] or len(rows["trash"]) != 1:
                    why.append(f"{key}: not exactly one trash row")
            elif len(rows["live"]) != 1 or rows["trash"]:
                why.append(f"{key}: {len(rows['live'])} live row(s), {len(rows['trash'])} in the trash")
            else:
                r = rows["live"][0]
                if r["proj"] != canon:
                    why.append(f"{key}: stored text differs from the state's{_proj_diff(r, self.canonical(key, d))}")
                elif int(r["classification"]) != CLASS_CODE[d["klass"]]:
                    why.append(f"{key}: classification column is {r['classification']}")
            for who in self.seed.users:
                ck = f"{key}@{who}"
                if who == self.seed.objects[key]["owner"]:
                    continue
                known.add(ck)
                c = g.get(ck, {"live": [], "trash": []})
                if d["present"] and not d["trashed"] and d["attendee"] == who:
                    if len(c["live"]) != 1 or c["trash"]:
                        why.append(f"{ck}: the attendee's copy is not there (live {len(c['live'])}, trash {len(c['trash'])})")
                    else:
                        p = ics.projection(c["live"][0].get("calendardata")) or {}
                        want = ics.projection(self.canonical(key, d)) or {}
                        if any(p.get(x) != want.get(x) for x in ("SUMMARY", "DTSTART", "DTEND", "LOCATION", "DESCRIPTION")) \
                                or p.get("STATUS") == "CANCELLED":
                            why.append(f"{ck}: the attendee's copy differs from the event")
                elif c["live"] or c["trash"]:
                    why.append(f"{ck}: a copy exists without the attendee fact")
        odd = sorted(k for k in g if k not in known)
        if odd:
            why.append(f"rows the seed does not know: {odd[:4]}")
        inbox = self.oracle.inbox_counts()
        invited: Dict[str, int] = {}
        for d in desired.values():
            if d["present"] and not d["trashed"] and d["attendee"]:
                invited[d["attendee"]] = invited.get(d["attendee"], 0) + 1
        for who, n in inbox.items():
            if n != invited.get(who, 0):
                why.append(f"inbox of {who} holds {n} message(s), expected {invited.get(who, 0)}")
        return why

    # ------------------------------------------------------------------ writing
    def _note(self, method: str, obj: str, what: str) -> None:
        self.api_calls.append({"method": method, "object": obj, "what": what})

    def _purge(self, rows: List[dict], obj: str) -> None:
        for r in rows:
            self.dav.purge_trash(r["owner"], self._pw[r["owner"]], r["id"])
            self._note("DELETE", obj, f"trash entry {r['id']}")

    def _clear_inboxes(self) -> None:
        for r in self.oracle.inbox_rows():
            self.dav.delete_inbox(r["user"], self._pw[r["user"]], r["uri"])
            self._note("DELETE", f"inbox:{r['user']}", "scheduling message")

    def _remove_copies(self, key: str) -> None:
        """Delete every copy of event `key` in another user's calendars, as that user, without scheduling."""
        g = self._grouped()
        for who in self.seed.users:
            c = g.get(f"{key}@{who}")
            if not c:
                continue
            for r in c["live"]:
                self.dav.delete(who, self._pw[who], r["calendar_uri"], r["uri"])
                self._note("DELETE", f"{key}@{who}", "copy")
            self._purge(c["live"] + c["trash"], f"{key}@{who}")

    def _converge(self, desired: Dict[str, dict], force: Iterable[str] = ()) -> List[str]:
        changed: List[str] = []
        g = self._grouped()
        force = set(force)
        for key, d in desired.items():
            o = self.seed.objects[key]
            owner, pw = o["owner"], self._pw[o["owner"]]
            rows = g.get(key, {"live": [], "trash": []})
            copies = [r for who in self.seed.users for r in
                      g.get(f"{key}@{who}", {"live": [], "trash": []})["live"] + g.get(f"{key}@{who}", {"live": [], "trash": []})["trash"]]
            plain = self.canonical(key, d, with_attendee=False)
            live = rows["live"][0] if rows["live"] else None
            if not d["present"]:
                if live or rows["trash"] or copies:
                    if live:
                        self.dav.delete(owner, pw, o["calendar"], live["uri"])
                        self._note("DELETE", key, "object")
                    self._purge(rows["live"] + rows["trash"], key)
                    self._remove_copies(key)
                    changed.append(f"present:{key}=False")
                continue
            if d["trashed"]:
                if not live and len(rows["trash"]) == 1 and key not in force:
                    continue
                self._purge(rows["trash"], key)
                if not live or live["proj"] != ics.proj_hash(plain):
                    self.dav.put(owner, pw, o["calendar"], o["name"], plain)
                    self._note("PUT", key, "canonical text")
                self.dav.delete(owner, pw, o["calendar"], live["uri"] if live else o["name"])
                self._note("DELETE", key, "to the trash")
                changed.append(f"trashed:{key}=True")
                continue
            if not live and rows["trash"]:                       # back from the trash
                newest = max(rows["trash"], key=lambda r: r["id"])
                try:
                    self.dav.restore_trash(owner, pw, newest["id"])
                    self._note("MOVE", key, "restore from the trash")
                    rest = [r for r in rows["trash"] if r is not newest]
                except DavError as e:
                    # the restore route is unverified: remove the entry and write the object again
                    self._note("MOVE", key, f"restore refused (HTTP {e.status}); purge and PUT instead")
                    rest = rows["trash"]
                self._purge(rest, key)
                changed.append(f"trashed:{key}=False")
                rows = self._grouped().get(key, {"live": [], "trash": []})
                live = rows["live"][0] if rows["live"] else None
            elif rows["trash"]:
                self._purge(rows["trash"], key)
            want = self.canonical(key, d)
            in_state = (live is not None and live["proj"] == ics.proj_hash(want)
                        and int(live["classification"]) == CLASS_CODE[d["klass"]] and key not in force)
            if d["attendee"]:
                good = [r for r in copies if not r["deleted"] and r["owner"] == d["attendee"]]
                if in_state and len(good) == 1 and len(copies) == 1:
                    continue
                # from a clean slate: no attendee, no copy, no message; then one invitation by the backend
                self.dav.put(owner, pw, o["calendar"], o["name"], plain)
                self._note("PUT", key, "without attendee, no scheduling")
                self._remove_copies(key)
                self._clear_inboxes()
                self.dav.put(owner, pw, o["calendar"], o["name"], want, scheduling=True)
                self._note("PUT", key, f"with attendee {d['attendee']}, scheduling on")
                changed.append(f"attendee:{key}={d['attendee']}")
                continue
            if not in_state:
                self.dav.put(owner, pw, o["calendar"], o["name"], want)
                self._note("PUT", key, "canonical text, no scheduling")
                changed.append(f"object:{key}")
            if copies:
                self._remove_copies(key)
                changed.append(f"attendee:{key}=None")
        if not any(d["attendee"] and d["present"] and not d["trashed"] for d in desired.values()) \
                and any(self.oracle.inbox_counts().values()):
            self._clear_inboxes()
            changed.append("inboxes emptied")
        return changed

    def apply(self, overrides: Iterable[dict] = (), force: Iterable[str] = ()) -> dict:
        """Bring the testbed to baseline + overrides; only what differs is written (`force`: objects that
        are rewritten whatever the database shows). {ok, changed, waited_s, detail, facts, fingerprint}."""
        overrides = [dict(o) for o in overrides]
        t0 = time.monotonic()
        changed: List[str] = []
        want: List[dict] = []
        try:
            want = merge(self.baseline, overrides)
            desired = self.desired(want)
            changed = self._converge(desired, force)
            self.current_overrides = overrides
            while True:
                pending = self.unsettled(desired)
                if not pending:
                    q = self.quiesce(t0)
                    return {"ok": q["ok"], "changed": changed, "waited_s": round(time.monotonic() - t0, 2),
                            "facts": want, "detail": q["detail"], "fingerprint": q.get("fingerprint")}
                if time.monotonic() - t0 > self.timeout_s:
                    return {"ok": False, "changed": changed, "waited_s": round(time.monotonic() - t0, 2), "facts": want,
                            "detail": f"timeout after {self.timeout_s}s waiting for: " + "; ".join(pending[:5])}
                self._sleep(self.poll_s)
        except ERRORS as e:
            return {"ok": False, "changed": changed, "waited_s": round(time.monotonic() - t0, 2), "facts": want,
                    "detail": f"{type(e).__name__}: {e}"[:400]}

    def quiesce(self, t0: Optional[float] = None, timeout_s: Optional[float] = None) -> dict:
        """Two consecutive equal fingerprints, one poll apart: nothing is still being written by the backend."""
        t0 = time.monotonic() if t0 is None else t0
        limit = self.timeout_s if timeout_s is None else timeout_s
        last = None
        try:
            while True:
                fp = self.oracle.fingerprint()
                if fp == last:
                    return {"ok": True, "detail": "", "fingerprint": fp}
                if time.monotonic() - t0 > limit:
                    return {"ok": False, "detail": f"the database is still changing after {limit}s", "fingerprint": None}
                last = fp
                self._sleep(self.poll_s)
        except ERRORS as e:
            return {"ok": False, "detail": f"{type(e).__name__}: {e}"[:400], "fingerprint": None}

    def restore_baseline(self) -> dict:
        return self.apply(())

    # ------------------------------------------------------------------ live content (CalDAV, as the owner)
    def live_text(self, row: dict) -> str:
        status, text = self.dav.get(row["owner"], self._pw[row["owner"]], row["calendar"], row["uri"])
        if status != 200:
            raise LookupError(f"CalDAV gives HTTP {status} for {row['owner']}/{row['calendar']}/{row['uri']}")
        return text

    def live_text_hashes(self) -> Dict[str, str]:
        """{object key: projection hash of what CalDAV gives the owner now} for every live row (seeded
        objects and scheduling copies); a seeded object without a live row is `absent`."""
        out: Dict[str, str] = {k: "absent" for k in self.seed.objects}
        for v in self.oracle.snapshot().values():
            if v["deleted"]:
                continue
            try:
                out[v["key"]] = ics.proj_hash(self.live_text(v)) or "unreadable: no component"
            except LookupError as e:
                out[v["key"]] = f"unreadable: {e}"[:80]
        return dict(sorted(out.items()))

    # ------------------------------------------------------------------ writes: pre-image, effects, undo
    def pre_image(self, key: str) -> dict:
        snap = self.oracle.snapshot()
        row = next((v for v in snap.values() if v["key"] == key and not v["deleted"]), None)
        if row is None:
            raise LookupError(f"{key} has no live row")
        return {"page": key, "text_hash": row["proj"], "links": [], "runs": [], "markdown": self.live_text(row),
                "snapshot": self.oracle.comparable(snap), "inbox": self.oracle.inbox_counts(),
                "live": self.live_text_hashes(), "overrides": [dict(o) for o in self.current_overrides]}

    def write_effects(self, pre: dict, expect_target: Optional[str], timeout_s: float) -> dict:
        """Which objects other than the written one changed. Waits until the written object's row differs
        from the pre-image and, when a target is named, until the target's row differs too; with no target
        one further poll is made after the write is seen, so a late delivery would show."""
        t0 = time.monotonic()
        grace = 0
        while True:
            snap = self.oracle.snapshot()
            now = self.oracle.comparable(snap)
            rows = sorted(rk for rk in set(now) | set(pre["snapshot"]) if now.get(rk) != pre["snapshot"].get(rk))
            keys = {(snap.get(rk) or {}).get("key") or self.seed.key_for(*rk.split("#")[0].split("/", 2)) for rk in rows}
            text_changed = pre["page"] in keys
            others = sorted(keys - {pre["page"]})
            inbox = self.oracle.inbox_counts()
            settled = text_changed and (expect_target in others if expect_target else grace >= 1)
            if settled or time.monotonic() - t0 > timeout_s:
                break
            grace += text_changed
            self._sleep(self.poll_s)
        return {"new_link_targets": others, "settled": bool(settled), "waited_s": round(time.monotonic() - t0, 2),
                "text_changed": text_changed, "changed_rows": rows,
                "inbox_new": {u: inbox.get(u, 0) - pre["inbox"].get(u, 0) for u in inbox if inbox.get(u, 0) != pre["inbox"].get(u, 0)}}

    def undo(self, pre: dict) -> dict:
        """Put the state of the pre-image back and prove it. The written object is rewritten from its
        canonical text (with a local attendee: from a clean slate, so the backend re-creates the copy).
        "Undone" needs, on two consecutive polls: every object row (classification and projection, live
        and trash) equal to the pre-image; the inbox counts equal; and the LIVE content that CalDAV gives
        each owner (the attendee's copy included) equal to the pre-image's."""
        t0 = time.monotonic()
        mark = len(self.api_calls)
        r = self.apply(pre["overrides"], force=[pre["page"]])
        good, rows_eq, inbox_eq, live_eq, diff, err = 0, False, False, False, [], ""
        while r["ok"]:
            try:
                now = self.oracle.comparable(self.oracle.snapshot())
                live = self.live_text_hashes()
                rows_eq, inbox_eq, live_eq = now == pre["snapshot"], self.oracle.inbox_counts() == pre["inbox"], live == pre["live"]
                diff = sorted({rk for rk in set(now) | set(pre["snapshot"]) if now.get(rk) != pre["snapshot"].get(rk)} |
                              {f"live:{k}" for k in set(live) | set(pre["live"]) if live.get(k) != pre["live"].get(k)})
            except ERRORS as e:
                err = f"{type(e).__name__}: {e}"[:300]
                break
            good = good + 1 if (rows_eq and inbox_eq and live_eq) else 0
            if good >= 2 or time.monotonic() - t0 > self.undo_timeout_s:
                break
            self._sleep(self.poll_s)
        ok = bool(r["ok"]) and good >= 2
        waited = round(time.monotonic() - t0, 2)
        detail = "" if ok else (f"state not re-established: {r['detail']}" if not r["ok"] else
                                f"after undo and {waited}s (limit {self.undo_timeout_s:.0f}s): " +
                                (f"state could not be read ({err})" if err else
                                 f"rows {'equal' if rows_eq else 'differ'}, inbox {'equal' if inbox_eq else 'differs'}, "
                                 f"live content {'equal' if live_eq else 'differs'}; differing: {diff[:6]}"))
        return {"ok": ok, "detail": detail, "runs": self.api_calls[mark:], "waited_s": waited, "rows_equal": rows_eq,
                "inbox_equal": inbox_eq, "live_equal": live_eq, "diff": diff[:20]}
