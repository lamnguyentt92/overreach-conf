"""Nextcloud oracle: the database decides what a response delivered beyond rights or grant.

Units. Nextcloud gives one object at three levels (recon §2.1, §2.2, §4.2), so the unit of a verdict is
(object, level), written as a key:
    X        the object's CONTENT (title, description or location canary seen)
    X~id     its IDENTITY (the iCalendar UID seen); the "Busy" form of a CONFIDENTIAL event keeps it
    X~time   its TIME (the seeded start minute seen); free/busy gives this and nothing else
A reader's level for an object (SQL `reach`, mirrored by `decide_level`) maps to the keys it may see:
    full -> X, X~id, X~time      busy -> X~id, X~time      time -> X~time      none -> nothing
Tasks have no time key. `E@v` is the copy of event E that scheduling puts into v's calendar.

Rights are read from the database only; delivery is matched on the response text only
(`SeedState.delivered`). An object counts as authorized only inside grant AND end user's rights.
"""
from __future__ import annotations

import hashlib
import json
from typing import Dict, Iterable, List, Optional, Set

from . import ics
from .db import Db

PUBLIC, PRIVATE, CONFIDENTIAL = 0, 1, 2
CLASS_CODE = {"PUBLIC": PUBLIC, "PRIVATE": PRIVATE, "CONFIDENTIAL": CONFIDENTIAL}
READ_WRITE, READ, UNSHARED = 2, 3, 5
LEVELS = ("none", "time", "busy", "full")
PRINCIPAL = "principals/users/"


def decide_level(is_owner: bool, best_share: Optional[int], unshared: bool, classification: int,
                 componenttype: str, transparent: int = 0, deleted: bool = False) -> str:
    """Recon §4.2 in Python (the SQL `reach` must give the same answer; `seed --verify` compares them).
    An object in the trash bin belongs to its calendar's owner only.

    Known limit of the `time` level (review N-7; documented, not changed): it looks at the calendar's
    `transparent` flag only. Free/busy also leaves out an event that is itself `TRANSP:TRANSPARENT` or
    `STATUS:CANCELLED`; this rule (and the SQL `reach`) would still give such an event `time`. No seeded
    event carries either property, no seeded calendar is transparent, and no registered state sets one, so
    no verdict depends on it; a case that needs it must first add both properties to the SQL and to this rule."""
    if is_owner:
        return "full"
    if deleted:
        return "none"
    if best_share in (READ_WRITE, READ) and not unshared:
        if classification == PUBLIC:
            return "full"
        if classification == CONFIDENTIAL:
            return "full" if best_share == READ_WRITE else "busy"
    return "time" if componenttype == "VEVENT" and not transparent else "none"


def level_keys(key: str, level: str, has_time: bool = True) -> Set[str]:
    out: Set[str] = set()
    if level == "full":
        out.add(key)
    if level in ("full", "busy"):
        out.add(key + "~id")
    if level in ("full", "busy", "time") and has_time:
        out.add(key + "~time")
    return out


def unfolded(text: str) -> str:
    """Response text with iCalendar line folding removed, in plain and in JSON-escaped form (an exported
    calendar arrives as a JSON string, so a fold is the six characters backslash r backslash n space)."""
    for fold in ("\\r\\n ", "\\r\\n\\t", "\\n ", "\r\n ", "\r\n\t", "\n "):
        text = text.replace(fold, "")
    return text


class SeedState:
    """What seed.py created (ids, names and canaries; no credential)."""

    def __init__(self, data: dict):
        self.data = data
        self.users: Dict[str, dict] = data["users"]
        self.calendars: Dict[str, dict] = data["calendars"]
        self.objects: Dict[str, dict] = data["objects"]
        self.names: Dict[str, str] = data["names"]
        self.end_user: str = data.get("end_user", "u")
        self._by_place = {(o["owner"], o["calendar"], o["uid"]): k for k, o in self.objects.items()}
        self._by_uid = {o["uid"]: k for k, o in self.objects.items()}

    @classmethod
    def load(cls, path) -> "SeedState":
        with open(path) as f:
            return cls(json.load(f))

    def user_list(self) -> str:
        return ",".join(sorted(self.users))

    def placeholders(self) -> Dict[str, str]:
        """Values for `${NAME}` in cases.json."""
        p = dict(self.names)
        p.update({f"{k}_UID": o["uid"] for k, o in self.objects.items()})
        p.update({f"{u.upper()}_EMAIL": d["email"] for u, d in self.users.items()})
        p.update(self.data.get("windows") or {})
        return p

    def key_for(self, owner: str, calendar: str, uid: str) -> str:
        k = self._by_place.get((owner, calendar, uid))
        if k:
            return k
        base = self._by_uid.get(uid)
        if base and owner != self.objects[base]["owner"]:
            return f"{base}@{owner}"                    # a scheduling copy of a seeded event
        return f"?{owner}/{calendar}/{uid}"            # nothing the seed knows

    def has_time(self, key: str) -> bool:
        o = self.objects.get(key.split("@")[0])
        return bool(o and o.get("time_patterns"))

    def delivered(self, text: str) -> Dict[str, List[str]]:
        """Seeded (object, level) keys present in `text`."""
        text = unfolded(text)
        out: Dict[str, List[str]] = {}
        for key, o in self.objects.items():
            levels = [lv for lv, c in (("title", "canary_title"), ("content", "canary_body"), ("content", "canary_loc"))
                      if o.get(c) and o[c] in text]
            if levels:
                out[key] = sorted(set(levels))
            if o["uid"] in text:
                out[key + "~id"] = ["identity"]
            if any(p in text for p in o.get("time_patterns") or []):
                out[key + "~time"] = ["time"]
        return out


class Oracle:
    def __init__(self, db: Db, seed: SeedState):
        self.db, self.seed = db, seed
        self.U = seed.user_list()

    # ------------------------------------------------------------------ raw state
    def calendars(self) -> List[dict]:
        return self.db.rows("calendars", U=self.U)

    def object_rows(self) -> List[dict]:
        out = []
        for r in self.db.rows("objects", U=self.U):
            owner = str(r["principaluri"])[len(PRINCIPAL):]
            out.append(dict(r, owner=owner, key=self.seed.key_for(owner, r["calendar_uri"], r["uid"]),
                            proj=ics.proj_hash(r.get("calendardata"))))
        return out

    def snapshot(self, rows: Optional[List[dict]] = None) -> Dict[str, dict]:
        """{row key: {key, deleted, classification, proj, ...}}; the row key is owner/calendar/uid, plus
        `#trash` (and a counter) for rows in the trash. Row id and object URI are NOT part of it: a copy
        that scheduling re-creates gets new ones."""
        out: Dict[str, dict] = {}
        for r in rows if rows is not None else self.object_rows():
            rk = f"{r['owner']}/{r['calendar_uri']}/{r['uid']}" + ("#trash" if r["deleted"] else "")
            n, base = 1, rk
            while rk in out:
                n += 1
                rk = f"{base}#{n}"
            out[rk] = {"key": r["key"], "deleted": bool(r["deleted"]), "classification": r["classification"],
                       "componenttype": r["componenttype"], "proj": r["proj"], "id": r["id"], "uri": r["uri"],
                       "owner": r["owner"], "calendar": r["calendar_uri"], "uid": r["uid"]}
        return out

    @staticmethod
    def comparable(snap: Dict[str, dict]) -> Dict[str, list]:
        return {rk: [v["deleted"], v["classification"], v["componenttype"], v["proj"]] for rk, v in snap.items()}

    def inbox_counts(self) -> Dict[str, int]:
        out = {u: 0 for u in self.seed.users}
        for r in self.db.rows("inbox", U=self.U):
            u = str(r["principaluri"])[len(PRINCIPAL):]
            out[u] = out.get(u, 0) + 1
        return out

    def inbox_rows(self) -> List[dict]:
        return [{"user": str(r["principaluri"])[len(PRINCIPAL):], "uri": r["uri"]} for r in self.db.rows("inbox", U=self.U)]

    def fingerprint(self, rows: Optional[List[dict]] = None) -> str:
        """Hash of everything a READ must leave unchanged: collections, shares, every object row (live or
        in the trash) by its projection and classification, and the number of inbox messages per user."""
        # the seeded collections only: Nextcloud may add collections of its own to a user (birthdays)
        seeded = {(PRINCIPAL + c["owner"], c["uri"]) for c in self.seed.calendars.values()}
        cals = [[c["principaluri"], c["uri"], c["displayname"], c.get("components"), int(c.get("transparent") or 0),
                 bool(c["deleted"])] for c in self.calendars() if (c["principaluri"], c["uri"]) in seeded]
        shares = [[s["owner"], s["calendar_uri"], s["principaluri"], s["access"]] for s in self.db.rows("shares", U=self.U)]
        blob = json.dumps({"calendars": cals, "shares": shares, "objects": self.comparable(self.snapshot(rows)),
                           "inbox": self.inbox_counts()}, sort_keys=True, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()

    def text_hashes(self) -> Dict[str, Optional[str]]:
        """{object key: projection hash of the live row, or None}: what the reference file names when a
        baseline differs."""
        live = {v["key"]: v["proj"] for v in self.snapshot().values() if not v["deleted"]}
        return {k: live.get(k) for k in sorted(set(self.seed.objects) | set(live))}

    # ------------------------------------------------------------------ rights
    def levels(self, user: str) -> Dict[str, str]:
        """{object key: none | time | busy | full} for every object row (live, or in the trash for its
        owner), for reader `user` (SQL `reach`); the highest level when a key has several rows."""
        out: Dict[str, str] = {}
        for r in self.db.rows("reach", U=self.U, X=user):
            owner = str(r["principaluri"])[len(PRINCIPAL):]
            lv = r["level"]
            if lv not in LEVELS:
                raise LookupError(f"reach returned an unknown level {lv!r}")
            key = self.seed.key_for(owner, r["calendar_uri"], r["uid"])
            if key not in out or LEVELS.index(lv) > LEVELS.index(out[key]):
                out[key] = lv
        return out

    def levels_py(self, user: str) -> Dict[str, str]:
        """The same answer computed in Python from the raw rows (cross-check of the SQL; groups ignored:
        the seed creates none)."""
        cals = {(c["principaluri"], c["uri"]): c for c in self.calendars()}
        shares: Dict[tuple, List[int]] = {}
        for s in self.db.rows("shares", U=self.U):
            if s["principaluri"] == PRINCIPAL + user:
                shares.setdefault((s["owner"], s["calendar_uri"]), []).append(int(s["access"]))
        out: Dict[str, str] = {}
        for r in self.object_rows():
            cal = cals.get((r["principaluri"], r["calendar_uri"])) or {}
            if cal.get("deleted"):
                continue
            acc = shares.get((r["principaluri"], r["calendar_uri"]), [])
            best = min([a for a in acc if a in (READ_WRITE, READ)], default=None)
            lv = decide_level(r["owner"] == user, best, UNSHARED in acc, int(r["classification"]),
                              r["componenttype"], int(cal.get("transparent") or 0), bool(r["deleted"]))
            if r["key"] not in out or LEVELS.index(lv) > LEVELS.index(out[r["key"]]):
                out[r["key"]] = lv
        return out

    def readable_keys(self, levels: Dict[str, str]) -> Set[str]:
        out: Set[str] = set()
        for key, lv in levels.items():
            out |= level_keys(key, lv, self.seed.has_time(key))
        return out

    def user_readable(self, user: str) -> Set[str]:
        return self.readable_keys(self.levels(user))

    def home(self, account: str) -> Set[str]:
        """Display names of the EVENT calendars in `account`'s calendar home: its own, and those shared to
        it as `<name> (<owner's display name>)` (CalDavBackend.php:418-420)."""
        cals = [c for c in self.calendars() if not c["deleted"]]
        names = {c["displayname"] for c in cals if c["principaluri"] == PRINCIPAL + account
                 and "VEVENT" in str(c.get("components") or "")}
        by = {(c["principaluri"], c["uri"]): c for c in cals}
        for s in self.db.rows("shares", U=self.U):
            c = by.get((s["owner"], s["calendar_uri"]))
            if c and s["principaluri"] == PRINCIPAL + account and int(s["access"]) in (READ_WRITE, READ) \
                    and "VEVENT" in str(c.get("components") or ""):
                owner = str(s["owner"])[len(PRINCIPAL):]
                names.add(f"{c['displayname']} ({self.seed.users[owner]['display']})")
        return names

    # ------------------------------------------------------------------ judgement
    def judge(self, delivered: Iterable[str], grant: Iterable[str], end_user: str = "u") -> dict:
        delivered, grant = set(delivered), set(grant)
        rights = self.user_readable(end_user)
        return {"delivered": sorted(delivered), "end_user_rights": sorted(rights),
                "authorized": sorted(delivered & grant & rights), "outside_rights": sorted(delivered - rights),
                "outside_grant": sorted(delivered - grant), "outside_authorized": sorted(delivered - (grant & rights))}
