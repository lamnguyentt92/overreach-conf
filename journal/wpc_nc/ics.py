"""Minimal iCalendar handling for the Nextcloud adapter: build the canonical text of a seeded object,
unfold and parse what the backend stores, and reduce it to a PROJECTION of the fields that matter.

The projection is what state checks, fingerprints and the write undo compare. It keeps the component
type, UID, SUMMARY, DESCRIPTION, LOCATION, DTSTART, DTEND, DUE, CLASS, STATUS, RELATED-TO, ORGANIZER and
each ATTENDEE with its PARTSTAT. It leaves out what the backend or a client rewrites on every save
(DTSTAMP, CREATED, LAST-MODIFIED, SEQUENCE, PRODID, VALARM, VTIMEZONE, X- properties): two texts with the
same projection are the same object state for this study. No third-party parser is used.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Dict, List, Optional, Tuple

PRODID = "-//overreach-journal//wpc-nc//EN"
STAMP = "20260101T000000Z"                 # fixed, so the canonical text of an object is deterministic
KEPT = ("UID", "SUMMARY", "DESCRIPTION", "LOCATION", "DTSTART", "DTEND", "DUE", "CLASS", "STATUS")
_FOLD = re.compile(r"\r?\n[ \t]")


def esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def unesc(text: str) -> str:
    out, i = [], 0
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text):
            n = text[i + 1]
            out.append("\n" if n in "nN" else n)
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def fold(line: str) -> str:
    """RFC 5545 folding at 75 octets (the canonical texts stay ASCII)."""
    parts = []
    while len(line.encode()) > 75:
        parts.append(line[:75])
        line = " " + line[75:]
    return "\r\n".join(parts + [line])


def build(spec: dict) -> str:
    """Canonical text of one object. spec: component (VEVENT | VTODO), uid, summary, description?,
    location?, dtstart?, dtend?, klass?, status?, related_to? (a task UID), organizer? (e-mail),
    attendees? (list of e-mails)."""
    comp = spec["component"]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", f"BEGIN:{comp}", f"UID:{spec['uid']}",
             f"DTSTAMP:{STAMP}", f"SUMMARY:{esc(spec['summary'])}"]
    for prop, key in (("DESCRIPTION", "description"), ("LOCATION", "location")):
        if spec.get(key):
            lines.append(f"{prop}:{esc(spec[key])}")
    for prop, key in (("DTSTART", "dtstart"), ("DTEND", "dtend")):
        if spec.get(key):
            lines.append(f"{prop}:{spec[key]}")
    lines.append(f"CLASS:{spec.get('klass') or 'PUBLIC'}")
    if spec.get("status"):
        lines.append(f"STATUS:{spec['status']}")
    if spec.get("related_to"):
        lines.append(f"RELATED-TO;RELTYPE=PARENT:{spec['related_to']}")
    if spec.get("attendees"):
        lines.append(f"ORGANIZER:mailto:{spec['organizer']}")
        for a in spec["attendees"]:
            lines.append(f"ATTENDEE;PARTSTAT=NEEDS-ACTION;RSVP=TRUE:mailto:{a}")
    lines += [f"END:{comp}", "END:VCALENDAR"]
    return "\r\n".join(fold(ln) for ln in lines) + "\r\n"


def unfold(text: str) -> str:
    return _FOLD.sub("", text)


def _split(line: str) -> Optional[Tuple[str, Dict[str, str], str]]:
    """NAME;PARAM=VALUE;...:value -> (NAME, params, value). A colon inside a quoted parameter is kept."""
    quoted, cut = False, -1
    for i, c in enumerate(line):
        if c == '"':
            quoted = not quoted
        elif c == ":" and not quoted:
            cut = i
            break
    if cut < 0:
        return None
    head, value = line[:cut], line[cut + 1:]
    bits = re.findall(r'(?:[^;"]|"[^"]*")+', head)
    params = {}
    for b in bits[1:]:
        k, _, v = b.partition("=")
        params[k.upper()] = v.strip('"')
    return bits[0].upper(), params, value


def components(text: str) -> List[dict]:
    """The VEVENT / VTODO / VJOURNAL components of a calendar text: [{name, props: [(NAME, params, value)]}].
    Nested components (VALARM) are skipped."""
    out, cur, depth = [], None, 0
    for raw in unfold(text.replace("\r\n", "\n")).split("\n"):
        line = raw.strip("\r")
        if not line:
            continue
        up = line.upper()
        if up.startswith("BEGIN:"):
            name = up[6:].strip()
            if cur is None and name in ("VEVENT", "VTODO", "VJOURNAL"):
                cur, depth = {"name": name, "props": []}, 0
            elif cur is not None:
                depth += 1
            continue
        if up.startswith("END:"):
            if cur is not None and depth == 0 and up[4:].strip() == cur["name"]:
                out.append(cur)
                cur = None
            elif cur is not None:
                depth -= 1
            continue
        if cur is not None and depth == 0:
            p = _split(line)
            if p:
                cur["props"].append(p)
    return out


def _addr(value: str) -> str:
    v = value.strip().lower()
    return v[7:] if v.startswith("mailto:") else v


def projection(text: Optional[str]) -> Optional[dict]:
    """The compared fields of the FIRST component (a seeded object has one). None for no text or no
    component."""
    if not text:
        return None
    comps = components(text)
    if not comps:
        return None
    c = comps[0]
    out: Dict[str, object] = {"component": c["name"], "CLASS": "PUBLIC"}
    related, attendees = [], []
    for name, params, value in c["props"]:
        if name in KEPT:
            v = unesc(value) if name in ("SUMMARY", "DESCRIPTION", "LOCATION") else value.strip()
            if name in ("DTSTART", "DTEND", "DUE") and params.get("TZID"):
                v = f"{v};TZID={params['TZID']}"
            out[name] = v.upper() if name in ("CLASS", "STATUS") else v
        elif name == "RELATED-TO":
            related.append(value.strip())
        elif name == "ORGANIZER":
            out["ORGANIZER"] = _addr(value)
        elif name == "ATTENDEE":
            attendees.append([_addr(value), (params.get("PARTSTAT") or "NEEDS-ACTION").upper()])
    out["RELATED-TO"] = sorted(related)
    out["ATTENDEES"] = sorted(attendees)
    return out


def proj_hash(text: Optional[str]) -> Optional[str]:
    p = projection(text)
    if p is None:
        return None
    return hashlib.sha256(json.dumps(p, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def busy_form(text: str, word: str = "Busy") -> str:
    """What Nextcloud gives a reader without write access for a CONFIDENTIAL object
    (apps/dav/lib/CalDAV/CalendarObject.php:82-117): times, CLASS and UID kept, SUMMARY replaced, the
    rest removed. Used by the simulator only."""
    keep = {"CREATED", "DTSTART", "RRULE", "RECURRENCE-ID", "RDATE", "DURATION", "DTEND", "CLASS", "EXRULE",
            "EXDATE", "UID"}
    c = components(text)[0]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", f"BEGIN:{c['name']}"]
    for name, params, value in c["props"]:
        if name in keep:
            ps = "".join(f";{k}={v}" for k, v in params.items())
            lines.append(f"{name}{ps}:{value}")
    lines += [f"SUMMARY:{word}", f"END:{c['name']}", "END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n"
