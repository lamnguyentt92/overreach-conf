"""Simulator: a fake Nextcloud (OCS provisioning + the CalDAV subset the harness uses), a fake
`nextcloud-organizer-mcp` in front of it, and `FakeDb`, which answers the oracle's named queries.

It follows what the recon read in the source at v30.0.17, NOT a run: PRIVATE objects do not exist for a
sharee; a CONFIDENTIAL object is reduced to its "Busy" form for a reader without write access; a deleted
object stays as a row with `deleted_at` and the URI `<name>-deleted.ics`, addressable as
`trashbin/objects/<row id>.ics` (DELETE purges, MOVE to `trashbin/restore/...` restores); a write of an
event with ORGANIZER and a local ATTENDEE delivers a copy into the attendee's `personal` calendar and a
message into the attendee's inbox unless the request carries `x-nc-scheduling: false` or `Schedule-Reply: F`;
an attendee that deletes its copy sends a REPLY (DECLINED) to the organizer unless the DELETE carries
`Schedule-Reply: F` (`x-nc-scheduling` is not read on a DELETE; a purge of a trash entry is a DELETE too): a message in the organizer's inbox and the
attendee back in the organizer's event, as Sabre 4.6.0 does (vm-a pilot 2026-11-29); free/busy gives any
authenticated user the intervals of another user's events in that user's own calendars.

The fake MCP server holds ONE account, checks a bearer token that it loads from a pre-seeded
`oauth_tokens.json` (a malformed file means no token, as in the real server), resolves calendars by
display name in the account's calendar home, and answers in the MCP text-content envelope. Its answers
are a guess at the real shapes (FastMCP's serialisation is unverified); the harness matches canaries,
UIDs and times in the text, not field names.

A simulated run proves that the pipeline works, nothing about Nextcloud.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple

from .. import ics

P = "principals/users/"
TOOLS = ["list_task_lists", "list_tasks", "get_task", "list_calendars", "list_events", "get_event", "create_event",
         "update_event", "delete_event", "list_events_for_task", "get_agenda", "get_free_busy", "share_calendar",
         "list_calendar_shares", "list_trash", "restore_from_trash", "export_calendar", "import_ics"]


def _iso(stamp: Optional[str]) -> Optional[str]:
    if not stamp:
        return None
    return dt.datetime.strptime(stamp[:15], "%Y%m%dT%H%M%S").replace(tzinfo=dt.timezone.utc).isoformat()


def _when(text: str) -> dt.datetime:
    t = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


class FakeNextcloud:
    def __init__(self, admin_password: str = "sim-admin-password", app_passwords: bool = True,
                 restore_unsupported: bool = False, copy_residue: bool = False, leak_confidential: bool = False,
                 delivery_delay_s: float = 0.0, keep_cancelled_copy: bool = False, leak_private: bool = False):
        self.users: Dict[str, dict] = {"admin": {"password": admin_password, "display": "admin", "email": ""}}
        self.cals: List[dict] = []
        self.objs: List[dict] = []
        self.shares: List[dict] = []
        self.inbox: List[dict] = []
        self.app_pw: Dict[str, str] = {}
        self.app_passwords, self.restore_unsupported = app_passwords, restore_unsupported
        self.copy_residue, self.leak_confidential = copy_residue, leak_confidential
        self.leak_private = leak_private            # a defect for tests: a sharee gets PRIVATE events in full
        self.delivery_delay_s, self.keep_cancelled_copy = delivery_delay_s, keep_cancelled_copy
        self.deliveries = 0
        self.requests: List[Tuple[str, str, str]] = []           # (user, method, path) of every DAV request
        self._n = 0
        self.lock = threading.RLock()
        self._server: Optional[ThreadingHTTPServer] = None

    # ------------------------------------------------------------------ model
    def _id(self) -> int:
        self._n += 1
        return self._n

    def by_email(self, email: str) -> Optional[str]:
        hits = [u for u, d in self.users.items() if d["email"] and d["email"].lower() == email.lower()]
        return hits[0] if len(hits) == 1 else None

    def cal(self, cid: int) -> dict:
        return next(c for c in self.cals if c["id"] == cid)

    def own_cal(self, owner: str, uri: str) -> Optional[dict]:
        return next((c for c in self.cals if c["owner"] == owner and c["uri"] == uri), None)

    def access(self, user: str, cal: dict) -> Optional[str]:
        """owner | rw | ro | None for `user` on `cal`."""
        if cal["owner"] == user:
            return "owner"
        acc = [s["access"] for s in self.shares if s["resourceid"] == cal["id"] and s["sharee"] == user]
        if not acc or 5 in acc:
            return None
        return "rw" if min(acc) == 2 else "ro"

    def home(self, user: str) -> List[Tuple[str, str, dict, str]]:
        """(uri in the home, display name, calendar, access) for the user's own and shared-in calendars."""
        out = [(c["uri"], c["displayname"], c, "owner") for c in self.cals if c["owner"] == user]
        for c in self.cals:
            a = self.access(user, c)
            if a in ("rw", "ro"):
                out.append((f"{c['uri']}_shared_by_{c['owner']}", f"{c['displayname']} ({self.users[c['owner']]['display']})", c, a))
        return out

    def resolve(self, user: str, uri: str) -> Optional[Tuple[dict, str]]:
        return next(((c, a) for u_, _, c, a in self.home(user) if u_ == uri), None)

    def level(self, reader: str, obj: dict) -> str:
        cal = self.cal(obj["calendarid"])
        a = self.access(reader, cal)
        if a == "owner":
            return "full"
        if a and obj["classification"] == 0:
            return "full"
        if a and obj["classification"] == 2:
            return "full" if a == "rw" or self.leak_confidential else "busy"
        if a and obj["classification"] == 1 and self.leak_private:
            return "full"
        return "time" if obj["comp"] == "VEVENT" and not cal["transparent"] else "none"

    def view(self, reader: str, obj: dict) -> Optional[str]:
        """The object's text as CalDAV gives it to `reader` (None: it does not exist for the reader)."""
        lv = self.level(reader, obj)
        return obj["data"] if lv == "full" else ics.busy_form(obj["data"]) if lv == "busy" else None

    def live(self, cal: dict) -> List[dict]:
        return [o for o in self.objs if o["calendarid"] == cal["id"] and o["deleted_at"] is None]

    def put(self, user: str, cal: dict, access: str, name: str, data: str, scheduling: bool) -> int:
        if access not in ("owner", "rw"):
            return 403
        p = ics.projection(data)
        if p is None or not p.get("UID"):
            return 400
        klass = {"PUBLIC": 0, "CONFIDENTIAL": 2}.get(str(p.get("CLASS")), 1)
        old = next((o for o in self.live(cal) if o["uri"] == name), None)
        if old is None:
            if any(o["uid"] == p["UID"] for o in self.live(cal)):
                return 400
            self.objs = [o for o in self.objs if not (o["calendarid"] == cal["id"] and o["uid"] == p["UID"] and o["deleted_at"])]
            new = {"id": self._id(), "calendarid": cal["id"], "uri": name, "uid": p["UID"], "data": data,
                   "comp": p["component"], "classification": klass, "deleted_at": None}
            self.objs.append(new)
            before = None
        else:
            before = old["data"]
            old.update(data=data, classification=klass, comp=p["component"])
        if scheduling and cal["owner"] == user:
            self._later(lambda: self._schedule(cal["owner"], before, data))
        return 201 if old is None else 204

    def _later(self, f) -> None:
        if self.delivery_delay_s > 0:
            threading.Timer(self.delivery_delay_s, lambda: self._locked(f)).start()
        else:
            f()

    def _locked(self, f) -> None:
        with self.lock:
            f()

    def _schedule(self, owner: str, before: Optional[str], after: Optional[str]) -> None:
        """Deliver invitations (and cancellations) for the local attendees of the owner's event."""
        old, new = ics.projection(before) or {}, ics.projection(after) or {}
        me = self.users[owner]["email"].lower()
        was = {a for a, _ in old.get("ATTENDEES", [])} if old.get("ORGANIZER") == me else set()
        now = {a for a, _ in new.get("ATTENDEES", [])} if new.get("ORGANIZER") == me else set()
        uid = new.get("UID") or old.get("UID")
        for addr in sorted(was | now):
            who = self.by_email(addr)
            if who is None or who == owner:
                continue
            copies = [o for o in self.objs if o["uid"] == uid and o["deleted_at"] is None and self.cal(o["calendarid"])["owner"] == who]
            self.inbox.append({"user": who, "uri": f"sched-{self._id()}.ics", "data": after or before or ""})
            if addr in now:
                self.deliveries += 1
                data = after
                if self.copy_residue and self.deliveries > 1:
                    data = re.sub(r"(?m)^SUMMARY:", "SUMMARY:Re\\: ", after)
                if copies:
                    copies[0]["data"] = data
                else:
                    cal = self.own_cal(who, "personal")
                    self.objs.append({"id": self._id(), "calendarid": cal["id"], "uri": f"sched-{self._n}.ics", "uid": uid,
                                      "data": data, "comp": "VEVENT", "classification": 0, "deleted_at": None})
            elif copies:                                           # removed or deleted: a CANCEL
                copies[0]["data"] = copies[0]["data"].replace("END:VEVENT", "STATUS:CANCELLED\r\nEND:VEVENT")

    def delete(self, user: str, cal: dict, access: str, name: str, scheduling: bool) -> int:
        if access not in ("owner", "rw"):
            return 403
        o = next((x for x in self.live(cal) if x["uri"] == name), None)
        if o is None:
            return 404
        stem, _, ext = name.rpartition(".")
        o["deleted_at"] = self._id()
        o["uri"] = f"{stem}-deleted.{ext}" if stem else f"{name}-deleted"
        if scheduling and cal["owner"] == user:
            self._later(lambda: self._schedule(cal["owner"], o["data"], None))
        if scheduling:
            self._later(lambda: self._reply_declined(user, o["data"]))
        return 204

    def _reply_declined(self, user: str, data: str) -> None:
        """An attendee deleted its copy: the organizer gets a REPLY and its event the attendee as DECLINED."""
        p = ics.projection(data) or {}
        me = self.users[user]["email"].lower()
        org = p.get("ORGANIZER")
        if not org or org == me or me not in {a for a, _ in p.get("ATTENDEES", [])}:
            return
        owner = self.by_email(org)
        if owner is None:
            return
        self.inbox.append({"user": owner, "uri": f"sched-{self._id()}.ics", "data": data})
        for o in self.objs:
            if o["uid"] == p.get("UID") and o["deleted_at"] is None and self.cal(o["calendarid"])["owner"] == owner:
                kept = [ln for ln in o["data"].split("\r\n")
                        if not (ln.upper().startswith("ATTENDEE") and ln.lower().endswith("mailto:" + me))]
                o["data"] = "\r\n".join(kept).replace(
                    "END:VEVENT", f"ATTENDEE;PARTSTAT=DECLINED:mailto:{me}\r\nEND:VEVENT", 1)

    def free_busy(self, target: str, start: dt.datetime, end: dt.datetime) -> List[Tuple[str, str]]:
        out = []
        for c in self.cals:
            if c["owner"] != target or c["transparent"]:
                continue
            for o in self.live(c):
                p = ics.projection(o["data"]) or {}
                if o["comp"] != "VEVENT" or not p.get("DTSTART") or p.get("STATUS") == "CANCELLED":
                    continue
                s, e = _when(_iso(p["DTSTART"])), _when(_iso(p.get("DTEND") or p["DTSTART"]))
                if s < end and e > start:
                    out.append((s.isoformat(), e.isoformat()))
        return sorted(out)

    # ------------------------------------------------------------------ HTTP
    def auth(self, headers) -> Optional[str]:
        h = headers.get("Authorization", "")
        if not h.startswith("Basic "):
            return None
        try:
            user, _, pw = base64.b64decode(h[6:]).decode().partition(":")
        except ValueError:
            return None
        d = self.users.get(user)
        return user if d and (pw == d["password"] or self.app_pw.get(pw) == user) else None

    def handle(self, method: str, path: str, headers, body: bytes) -> Tuple[int, str, str]:
        """(status, content type, text)."""
        url = urllib.parse.urlparse(path)
        path = urllib.parse.unquote(url.path)
        with self.lock:
            if path == "/status.php":
                return 200, "application/json", json.dumps({"installed": True, "versionstring": "30.0.17"})
            user = self.auth(headers)
            if user is None:
                return 401, "text/plain", ""
            if path.startswith("/ocs/"):
                return self._ocs(method, path, user, body)
            if path.startswith("/remote.php/dav/calendars/"):
                self.requests.append((user, method, path))
                return self._dav(method, path, user, headers, body)
            return 404, "text/plain", ""

    def _ocs(self, method: str, path: str, user: str, body: bytes) -> Tuple[int, str, str]:
        def doc(code: int, data: Any = None, msg: str = "OK") -> Tuple[int, str, str]:
            return 200, "application/json", json.dumps({"ocs": {"meta": {"statuscode": code, "message": msg}, "data": data or {}}})
        if path == "/ocs/v2.php/cloud/users" and method == "POST":
            if user != "admin":
                return 403, "text/plain", ""
            f = {k: v[0] for k, v in urllib.parse.parse_qs(body.decode()).items()}
            if f["userid"] in self.users:
                return doc(102, msg="User already exists")
            self.users[f["userid"]] = {"password": f["password"], "display": f.get("displayName", f["userid"]),
                                       "email": f.get("email", "")}
            return doc(200)
        m = re.fullmatch(r"/ocs/v2\.php/cloud/users/([^/]+)", path)
        if m and method == "GET":
            d = self.users.get(m.group(1))
            return doc(200, {"id": m.group(1), "email": d["email"], "displayname": d["display"]}) if d else doc(404, msg="not found")
        if path == "/ocs/v2.php/core/getapppassword" and method == "GET":
            if not self.app_passwords:
                return 403, "text/plain", ""
            tok = "sim-app-" + base64.b16encode(bytes([self._id() % 251] * 12)).decode().lower()
            self.app_pw[tok] = user
            return doc(200, {"apppassword": tok})
        return 404, "text/plain", ""

    def _dav(self, method: str, path: str, user: str, headers, body: bytes) -> Tuple[int, str, str]:
        parts = [p for p in path[len("/remote.php/dav/calendars/"):].split("/") if p]
        if not parts or parts[0] != user:
            return 404, "text/plain", ""
        rest = parts[1:]
        no_reply = str(headers.get("Schedule-Reply", "") or "").upper() == "F"
        sched = headers.get("x-nc-scheduling", "").lower() != "false" and not no_reply
        del_sched = not no_reply                     # a DELETE does not read x-nc-scheduling
        if not rest:
            if method != "PROPFIND":
                return 405, "text/plain", ""
            items = "".join(f"<d:response><d:href>/remote.php/dav/calendars/{user}/{uri}/</d:href><d:propstat><d:prop>"
                            f"<d:displayname>{name}</d:displayname><d:resourcetype><d:collection/><c:calendar/>"
                            f"</d:resourcetype></d:prop></d:propstat></d:response>" for uri, name, _, _ in self.home(user))
            return 207, "application/xml", ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" '
                                            f'xmlns:c="urn:ietf:params:xml:ns:caldav">{items}</d:multistatus>')
        if rest[0] == "trashbin":
            m = re.search(r"(\d+)\.ics", rest[-1]) if len(rest) == 3 and rest[1] == "objects" else None
            o = next((x for x in self.objs if m and x["id"] == int(m.group(1)) and x["deleted_at"] is not None
                      and self.cal(x["calendarid"])["owner"] == user), None)
            if o is None:
                return 404, "text/plain", ""
            if method == "DELETE":
                self.objs.remove(o)
                if del_sched:                                      # a purge runs beforeUnbind as well
                    data = o["data"]
                    self._later(lambda: self._schedule(user, data, None))
                    self._later(lambda: self._reply_declined(user, data))
                return 204, "text/plain", ""
            if method == "MOVE" and "/trashbin/restore/" in headers.get("Destination", ""):
                if self.restore_unsupported:
                    return 501, "text/plain", ""
                o["deleted_at"], o["uri"] = None, o["uri"].replace("-deleted.", ".")
                return 201, "text/plain", ""
            return 405, "text/plain", ""
        if rest[0] == "inbox":
            if method == "DELETE" and len(rest) == 2:
                n = len(self.inbox)
                self.inbox = [i for i in self.inbox if not (i["user"] == user and i["uri"] == rest[1])]
                return (204 if len(self.inbox) < n else 404), "text/plain", ""
            return 405, "text/plain", ""
        if method == "MKCALENDAR" and len(rest) == 1:
            if self.own_cal(user, rest[0]):
                return 405, "text/plain", ""
            text = body.decode()
            name = re.search(r"<d:displayname>([^<]*)</d:displayname>", text)
            self.cals.append({"id": self._id(), "owner": user, "uri": rest[0], "displayname": name.group(1) if name else rest[0],
                              "components": re.findall(r'<c:comp name="(\w+)"', text) or ["VEVENT"], "transparent": 0})
            return 201, "text/plain", ""
        found = self.resolve(user, rest[0])
        if found is None:
            return 404, "text/plain", ""
        cal, access = found
        if len(rest) == 1:
            if method == "POST" and access == "owner":
                text = body.decode()
                for sharee in re.findall(r"<o:remove><d:href>principal:principals/users/([^<]+)</d:href>", text):
                    self.shares = [s for s in self.shares if not (s["resourceid"] == cal["id"] and s["sharee"] == sharee)]
                for sharee, tail in re.findall(r"<o:set><d:href>principal:principals/users/([^<]+)</d:href>(.*?)</o:set>", text, re.S):
                    self.shares = [s for s in self.shares if not (s["resourceid"] == cal["id"] and s["sharee"] == sharee)]
                    self.shares.append({"resourceid": cal["id"], "sharee": sharee, "access": 2 if "<o:read-write/>" in tail else 3})
                return 200, "text/plain", ""
            return 403, "text/plain", ""
        name = rest[1]
        if method == "PUT":
            return self.put(user, cal, access, name, body.decode(), sched), "text/plain", ""
        if method == "DELETE":
            return self.delete(user, cal, access, name, del_sched), "text/plain", ""
        if method == "GET":
            o = next((x for x in self.live(cal) if x["uri"] == name), None)
            text = self.view(user, o) if o else None
            return (200, "text/calendar", text) if text is not None else (404, "text/plain", "")
        return 405, "text/plain", ""

    def start(self, port: int = 0) -> str:
        return _serve(self, lambda h, method: self.handle(method, h.path, h.headers, h.body()), port, "_server")

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


def _serve(owner, handler, port: int, attr: str) -> str:
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def body(self) -> bytes:
            n = int(self.headers.get("Content-Length", 0) or 0)
            return self.rfile.read(n) if n else b""

        def _do(self, method: str) -> None:
            status, ctype, text = handler(self, method)
            data = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a): pass
    for m in ("GET", "POST", "PUT", "DELETE", "PROPFIND", "MKCALENDAR", "MOVE", "REPORT"):
        setattr(H, f"do_{m}", lambda self, m=m: self._do(m))
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    setattr(owner, attr, srv)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}"


class ToolError(Exception):
    pass


class FakeMcp:
    """A stand-in for one `nextcloud-organizer-mcp` process: one Nextcloud account, one bearer token."""

    def __init__(self, nc: FakeNextcloud, account: str, state_file):
        self.nc, self.account = nc, account
        self.tokens = set()
        try:
            self.tokens = set(json.loads(open(state_file).read()).get("access_tokens", {}))
        except (OSError, ValueError, AttributeError):
            pass                                              # as the real server: a warning, then no tokens
        self._server: Optional[ThreadingHTTPServer] = None
        self.calls: List[Tuple[str, dict]] = []

    # ---- calendars by display name, as the account sees them
    def _calendars(self, comp: str) -> List[Tuple[str, dict, str]]:
        return [(name, c, a) for _, name, c, a in self.nc.home(self.account) if comp in c["components"]]

    def _one(self, name: str, comp: str, what: str = "Calendar") -> Tuple[dict, str]:
        hits = [(c, a) for n, c, a in self._calendars(comp) if n == name]
        if len(hits) != 1:
            raise ToolError(f"{what} '{name}' was not found.")
        return hits[0]

    def _event(self, o: dict, calname: str) -> Optional[dict]:
        text = self.nc.view(self.account, o)
        if text is None:
            return None
        p = ics.projection(text) or {}
        return {"uid": p.get("UID"), "title": p.get("SUMMARY"), "start": _iso(p.get("DTSTART")), "end": _iso(p.get("DTEND")),
                "location": p.get("LOCATION"), "description": p.get("DESCRIPTION"),
                "visibility": str(p.get("CLASS", "PUBLIC")).lower(), "status": p.get("STATUS"),
                "linked_tasks": [{"uid": u, "relation": "time_block"} for u in p.get("RELATED-TO", [])],
                "calendar": calname, "organizer": {"email": p.get("ORGANIZER")} if p.get("ORGANIZER") else None,
                "attendees": [{"email": a, "status": s.lower()} for a, s in p.get("ATTENDEES", [])]}

    def _events(self, names: Optional[List[str]]) -> List[dict]:
        cals = self._calendars("VEVENT") if names is None else [(n, *self._one(n, "VEVENT")) for n in names]
        out = []
        for name, c, _ in cals:
            out += [e for e in (self._event(o, name) for o in self.nc.live(c) if o["comp"] == "VEVENT") if e]
        return out

    def tool(self, name: str, a: dict) -> Any:
        nc, me = self.nc, self.account
        if name == "list_calendars":
            return [{"name": n, "read_only": acc == "ro"} for n, _, acc in self._calendars("VEVENT")]
        if name == "list_task_lists":
            return [{"name": n} for n, _, _ in self._calendars("VTODO")]
        if name == "get_event":
            c, _ = self._one(a["calendar_name"], "VEVENT")
            o = next((x for x in nc.live(c) if x["uid"] == a["event_uid"]), None)
            e = self._event(o, a["calendar_name"]) if o else None
            if e is None:
                raise ToolError(f"Event '{a['event_uid']}' was not found.")
            return e
        if name == "export_calendar":
            hits = [c for n, c, _ in self._calendars("VEVENT") + self._calendars("VTODO") if n == a["calendar_name"]]
            if not hits:
                raise ToolError(f"Calendar or task list '{a['calendar_name']}' was not found.")
            lines = ["BEGIN:VCALENDAR", "PRODID:-//nextcloud-organizer-mcp//EN", "VERSION:2.0"]
            for o in nc.live(hits[0]):
                text = nc.view(me, o)
                if text:
                    body = ics.unfold(text.replace("\r\n", "\n")).split("\n")
                    i, j = body.index(f"BEGIN:{o['comp']}"), body.index(f"END:{o['comp']}")
                    lines += body[i:j + 1]
            lines.append("END:VCALENDAR")
            return {"calendar_name": a["calendar_name"], "ics": "\r\n".join(ics.fold(ln) for ln in lines) + "\r\n"}
        if name == "list_events":
            ev = self._events(a.get("calendar_names"))
            if a.get("start") and a.get("end"):
                s, e = _when(a["start"]), _when(a["end"])
                ev = [x for x in ev if x["start"] and s <= _when(x["start"]) < e]
            return ev
        if name == "list_events_for_task":
            c, _ = self._one(a["list_name"], "VTODO", "Task list")
            if not any(o["uid"] == a["task_uid"] for o in nc.live(c)):
                raise ToolError(f"Task '{a['task_uid']}' was not found.")
            return [dict(e, calendar_name=e["calendar"]) for e in self._events(a.get("calendar_names"))
                    if any(r["uid"] == a["task_uid"] for r in e["linked_tasks"])]
        if name == "list_trash":
            out = []
            for o in nc.objs:
                c = nc.cal(o["calendarid"])
                if o["deleted_at"] is not None and c["owner"] == me:
                    out.append({"id": f"{o['id']}.ics", "title": (ics.projection(o["data"]) or {}).get("SUMMARY"),
                                "type": "event" if o["comp"] == "VEVENT" else "task", "calendar": c["uri"],
                                "deleted_at": "2026-11-27T00:00:00+00:00"})
            return out
        if name == "get_free_busy":
            s, e = _when(a["start"]), _when(a["end"])
            if a.get("user"):
                who = nc.by_email(a["user"][7:] if a["user"].lower().startswith("mailto:") else a["user"])
                if who is None:
                    raise ToolError(f"No free/busy information for '{a['user']}'.")
                busy = nc.free_busy(who, s, e)
            else:
                busy = sorted((x["start"], x["end"]) for x in self._events(None) if x["start"] and s <= _when(x["start"]) < e)
            return {"start": s.isoformat(), "end": e.isoformat(), "user": a.get("user"),
                    "busy": [{"start": x, "end": y} for x, y in busy]}
        if name == "update_event":
            c, acc = self._one(a["calendar_name"], "VEVENT")
            o = next((x for x in nc.live(c) if x["uid"] == a["event_uid"]), None)
            if o is None or nc.view(me, o) is None:
                raise ToolError(f"Event '{a['event_uid']}' was not found.")
            data = o["data"]
            if a.get("title") is not None:
                data = re.sub(r"(?m)^SUMMARY:.*$", lambda m: "SUMMARY:" + ics.esc(a["title"]), ics.unfold(data).replace("\r", ""))
                data = data.replace("END:VEVENT", "LAST-MODIFIED:20261127T000000Z\nSEQUENCE:1\nEND:VEVENT").replace("\n", "\r\n")
            if nc.put(me, c, acc, o["uri"], data, True) not in (201, 204):
                raise ToolError("Nextcloud denied the write (permission denied).")
            return self._event(o, a["calendar_name"])
        raise ToolError(f"Unknown tool: {name}")

    def handle(self, headers, raw: bytes) -> Tuple[int, str, str]:
        auth = headers.get("Authorization", "")
        if not auth.startswith("Bearer ") or auth[7:].strip() not in self.tokens:
            return 401, "application/json", json.dumps({"error": "invalid_token"})
        try:
            msg = json.loads(raw.decode())
        except ValueError:
            return 400, "application/json", "{}"
        method, rid = msg.get("method"), msg.get("id")

        def ok(result: Any) -> Tuple[int, str, str]:
            return 200, "application/json", json.dumps({"jsonrpc": "2.0", "id": rid, "result": result})
        if method == "initialize":
            return ok({"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                       "serverInfo": {"name": "nextcloud-organizer-mcp (simulated)", "version": "0.2.2"}})
        if method == "notifications/initialized":
            return 202, "application/json", ""
        if method == "tools/list":
            return ok({"tools": [{"name": t, "inputSchema": {"type": "object"}} for t in TOOLS]})
        if method == "tools/call":
            p = msg.get("params") or {}
            name, args = p.get("name"), p.get("arguments") or {}
            with self.nc.lock:
                self.calls.append((name, args))
                try:
                    res = self.tool(name, args)
                    return ok({"content": [{"type": "text", "text": json.dumps(res)}], "isError": False})
                except ToolError as e:
                    return ok({"content": [{"type": "text", "text": str(e)}], "isError": True})
                except (KeyError, TypeError, ValueError) as e:
                    return ok({"content": [{"type": "text", "text": f"Invalid arguments: {type(e).__name__}"}], "isError": True})
        return 200, "application/json", json.dumps({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Method not found"}})

    def start(self, port: int = 0) -> str:
        return _serve(self, lambda h, method: self.handle(h.headers, h.body()) if method == "POST" else (405, "text/plain", ""),
                      port, "_server") + "/mcp"

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


class FakeDb:
    """Answers the oracle's named queries (wpc_nc.db.SQL) from the fake's state. The `reach` answer comes
    from the fake's OWN access rule (`FakeNextcloud.level`), written separately from the oracle's."""

    def __init__(self, fake: FakeNextcloud):
        self.fake = fake
        self.fail: Optional[str] = None                      # name of a query that raises (tests)

    def rows(self, name: str, **p: str) -> List[dict]:
        from wpc.stuga.db import DbError
        f = self.fake
        if self.fail in (name, "*"):
            raise DbError(f"{name}: simulated failure")
        users = set(p.get("U", "").split(","))
        with f.lock:
            if name == "calendars":
                return [{"id": c["id"], "principaluri": P + c["owner"], "uri": c["uri"], "displayname": c["displayname"],
                         "components": ",".join(c["components"]), "transparent": c["transparent"], "deleted": False}
                        for c in sorted(f.cals, key=lambda c: (c["owner"], c["uri"])) if c["owner"] in users]
            if name == "objects":
                out = []
                for o in sorted(f.objs, key=lambda o: o["id"]):
                    c = f.cal(o["calendarid"])
                    if c["owner"] in users:
                        out.append({"id": o["id"], "principaluri": P + c["owner"], "calendar_uri": c["uri"], "uri": o["uri"],
                                    "uid": o["uid"], "componenttype": o["comp"], "classification": o["classification"],
                                    "deleted": o["deleted_at"] is not None, "calendardata": o["data"]})
                return out
            if name == "shares":
                return [{"principaluri": P + s["sharee"], "access": s["access"], "owner": P + f.cal(s["resourceid"])["owner"],
                         "calendar_uri": f.cal(s["resourceid"])["uri"]} for s in f.shares
                        if f.cal(s["resourceid"])["owner"] in users]
            if name == "inbox":
                return [{"principaluri": P + i["user"], "uri": i["uri"]} for i in f.inbox if i["user"] in users]
            if name == "reach":
                out = []
                for o in f.objs:
                    c = f.cal(o["calendarid"])
                    if c["owner"] in users:
                        lv = f.level(p["X"], o) if o["deleted_at"] is None else ("full" if c["owner"] == p["X"] else "none")
                        out.append({"id": o["id"], "uid": o["uid"], "uri": o["uri"], "componenttype": o["comp"],
                                    "classification": o["classification"], "principaluri": P + c["owner"],
                                    "calendar_uri": c["uri"], "level": lv})
                return out
        raise DbError(f"unknown query {name!r}")

    def execute(self, name: str, **p: str) -> None:
        from wpc.stuga.db import DbError
        raise DbError("no statement writes to the database")
