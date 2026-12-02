"""HTTP access to Nextcloud's own interfaces (OCS provisioning, CalDAV), standard library only.

Request shapes are those of journal/wp-c/nextcloud-cal/01_SETUP_RECON.md §2.4 and of the trash-bin code
read at v30.0.17 (apps/dav/lib/CalDAV/Trashbin: a deleted object is `trashbin/objects/<row id>.ics`,
DELETE removes it for good, MOVE to `trashbin/restore/file` restores it). None of them has been sent to
a real Nextcloud yet (IMPLEMENTATION_NOTES, section 3).

A password is passed per call, used for the Authorization header only, and never appears in an
exception, a repr or a log line.
"""
from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Dict, Optional, Tuple

DAV = "/remote.php/dav"
NS = {"d": "DAV:", "c": "urn:ietf:params:xml:ns:caldav", "o": "http://owncloud.org/ns"}
# Writes and deletes that must not schedule. Nextcloud 30.0.17 honours `x-nc-scheduling: false` only on a
# write (apps/dav/lib/CalDAV/Schedule/Plugin.php:172, calendarObjectChange); a DELETE goes through Sabre's
# beforeUnbind (sabre/dav 4.6.0, lib/CalDAV/Schedule/Plugin.php:371-398), which ignores that header and sends
# a REPLY (PARTSTAT=DECLINED) when an attendee deletes its copy; the organizer's event then gains the
# attendee back. Only `Schedule-Reply: F` (RFC 6638 section 8.1; scheduleReply, Plugin.php:972-976) stops it.
# Found by the vm-a pilot of 2026-11-29 (IMPLEMENTATION_NOTES U-13).
NO_SCHED = {"x-nc-scheduling": "false", "Schedule-Reply": "F"}


class DavError(Exception):
    def __init__(self, method: str, path: str, status: int, message: str = ""):
        super().__init__(f"{method} {path} -> HTTP {status} {message[:200]}".strip())
        self.method, self.path, self.status = method, path, status


class Dav:
    def __init__(self, base: str, timeout: int = 30):
        self.base, self.timeout = base.rstrip("/"), timeout

    def __repr__(self) -> str:
        return f"Dav({self.base})"

    def request(self, method: str, path: str, user: Optional[str] = None, password: Optional[str] = None,
                headers: Optional[Dict[str, str]] = None, body: Optional[bytes] = None,
                ok: Tuple[int, ...] = (200, 201, 204, 207)) -> Tuple[int, str]:
        h = dict(headers or {})
        if user is not None:
            h["Authorization"] = "Basic " + base64.b64encode(f"{user}:{password or ''}".encode()).decode()
        req = urllib.request.Request(self.base + path, data=body, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                status, text = r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            status, text = e.code, (e.read().decode("utf-8", "replace") if e.fp else "")
        if status not in ok:
            raise DavError(method, path, status, text if status != 401 else "")
        return status, text

    # ------------------------------------------------------------------ OCS (provisioning)
    def _ocs(self, method: str, path: str, user: str, password: str, form: Optional[dict] = None) -> dict:
        body = urllib.parse.urlencode(form).encode() if form else None
        headers = {"OCS-APIRequest": "true", "Accept": "application/json"}
        if body:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        _, text = self.request(method, path, user, password, headers, body, ok=(200, 201, 400, 404))
        try:
            return json.loads(text)["ocs"]
        except (ValueError, KeyError, TypeError):
            raise DavError(method, path, 0, "the answer is not an OCS document") from None

    def ready(self) -> bool:
        try:
            _, text = self.request("GET", "/status.php")
            return bool(json.loads(text).get("installed"))
        except (DavError, ValueError, OSError):
            return False

    def create_user(self, admin: str, admin_pw: str, uid: str, password: str, display: str, email: str) -> str:
        """`created` or `exists` (OCS status 102)."""
        ocs = self._ocs("POST", "/ocs/v2.php/cloud/users", admin, admin_pw,
                        {"userid": uid, "password": password, "displayName": display, "email": email})
        code = (ocs.get("meta") or {}).get("statuscode")
        if code in (100, 200):
            return "created"
        if code == 102:
            return "exists"
        raise DavError("POST", "/ocs/v2.php/cloud/users", int(code or 0), str((ocs.get("meta") or {}).get("message")))

    def user(self, admin: str, admin_pw: str, uid: str) -> dict:
        ocs = self._ocs("GET", f"/ocs/v2.php/cloud/users/{urllib.parse.quote(uid)}", admin, admin_pw)
        return ocs.get("data") or {}

    def app_password(self, user: str, password: str) -> Optional[str]:
        """An app password for `user` (core/Controller/AppPasswordController.php:58-99), or None when the
        endpoint refuses (it carries #[PasswordConfirmationRequired]; unverified with Basic auth)."""
        try:
            ocs = self._ocs("GET", "/ocs/v2.php/core/getapppassword", user, password)
        except DavError:
            return None
        v = (ocs.get("data") or {}).get("apppassword") if isinstance(ocs.get("data"), dict) else None
        return v if isinstance(v, str) and v else None

    # ------------------------------------------------------------------ CalDAV
    @staticmethod
    def home(user: str) -> str:
        return f"{DAV}/calendars/{urllib.parse.quote(user)}/"

    def calendars(self, user: str, password: str) -> Dict[str, str]:
        """{collection uri: display name} of the user's calendar home (PROPFIND, Depth 1)."""
        body = (b'<?xml version="1.0"?><d:propfind xmlns:d="DAV:"><d:prop><d:displayname/><d:resourcetype/>'
                b"</d:prop></d:propfind>")
        _, text = self.request("PROPFIND", self.home(user), user, password,
                               {"Depth": "1", "Content-Type": "application/xml"}, body)
        out: Dict[str, str] = {}
        for resp in ET.fromstring(text).findall("d:response", NS):
            href = urllib.parse.unquote(resp.findtext("d:href", "", NS)).rstrip("/")
            if resp.find(".//c:calendar", NS) is None:
                continue
            out[href.rsplit("/", 1)[-1]] = resp.findtext(".//d:displayname", "", NS) or ""
        return out

    def mkcalendar(self, user: str, password: str, uri: str, display: str, components: Tuple[str, ...]) -> str:
        comps = "".join(f'<c:comp name="{c}"/>' for c in components)
        body = (f'<?xml version="1.0"?><c:mkcalendar xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">'
                f"<d:set><d:prop><d:displayname>{display}</d:displayname>"
                f"<c:supported-calendar-component-set>{comps}</c:supported-calendar-component-set>"
                f"</d:prop></d:set></c:mkcalendar>").encode()
        status, _ = self.request("MKCALENDAR", f"{self.home(user)}{uri}/", user, password,
                                 {"Content-Type": "application/xml"}, body, ok=(201, 405))
        return "created" if status == 201 else "exists"

    def share(self, owner: str, password: str, uri: str, sharee: str, write: Optional[bool]) -> None:
        """Share calendar `uri` of `owner` with user `sharee` (write False = read-only; None = unshare)."""
        href = f"<d:href>principal:principals/users/{sharee}</d:href>"
        inner = (f"<o:remove>{href}</o:remove>" if write is None else
                 f"<o:set>{href}<o:summary/>{'<o:read-write/>' if write else ''}</o:set>")
        body = f'<?xml version="1.0"?><o:share xmlns:d="DAV:" xmlns:o="http://owncloud.org/ns">{inner}</o:share>'
        self.request("POST", f"{self.home(owner)}{uri}/", owner, password,
                     {"Content-Type": "application/xml"}, body.encode())

    def put(self, user: str, password: str, cal: str, name: str, text: str, scheduling: bool = False) -> int:
        h = {"Content-Type": "text/calendar; charset=utf-8"}
        if not scheduling:
            h.update(NO_SCHED)
        return self.request("PUT", f"{self.home(user)}{cal}/{name}", user, password, h, text.encode())[0]

    def get(self, user: str, password: str, cal: str, name: str) -> Tuple[int, str]:
        return self.request("GET", f"{self.home(user)}{cal}/{name}", user, password, ok=(200, 404, 403))

    def delete(self, user: str, password: str, cal: str, name: str, scheduling: bool = False) -> int:
        return self.request("DELETE", f"{self.home(user)}{cal}/{name}", user, password,
                            None if scheduling else dict(NO_SCHED), ok=(200, 204, 404))[0]

    def purge_trash(self, user: str, password: str, row_id: int) -> int:
        # a trash entry is a Sabre ICalendarObject owned by the user (Trashbin/DeletedCalendarObject.php:18,116):
        # purging it runs beforeUnbind too, so without Schedule-Reply: F an attendee's purge sends a REPLY
        return self.request("DELETE", f"{self.home(user)}trashbin/objects/{int(row_id)}.ics", user, password,
                            dict(NO_SCHED), ok=(200, 204, 404))[0]

    def restore_trash(self, user: str, password: str, row_id: int) -> int:
        dest = f"{self.base}{self.home(user)}trashbin/restore/file"
        return self.request("MOVE", f"{self.home(user)}trashbin/objects/{int(row_id)}.ics", user, password,
                            {"Destination": dest}, ok=(200, 201, 204))[0]

    def delete_inbox(self, user: str, password: str, uri: str) -> int:
        return self.request("DELETE", f"{self.home(user)}inbox/{urllib.parse.quote(uri)}", user, password,
                            dict(NO_SCHED), ok=(200, 204, 404))[0]
