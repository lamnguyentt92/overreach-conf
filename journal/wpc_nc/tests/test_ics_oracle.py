import json

import pytest

from wpc_nc import ics
from wpc_nc.db import SQL
from wpc_nc.oracle import CONFIDENTIAL, PRIVATE, PUBLIC, READ, READ_WRITE, decide_level, level_keys, unfolded

SPEC = {"component": "VEVENT", "uid": "oj-e-1", "summary": "ojt-1 Planning; sync, now", "description": "ojb-1 text",
        "location": "ojl-1 room", "dtstart": "20310304T091200Z", "dtend": "20310304T101200Z", "klass": "PUBLIC"}


def test_build_is_deterministic_and_parses_back():
    a, b = ics.build(SPEC), ics.build(dict(SPEC))
    assert a == b and a.endswith("\r\n") and all(len(ln) <= 75 for ln in a.split("\r\n"))
    p = ics.projection(a)
    assert p["UID"] == "oj-e-1" and p["SUMMARY"] == SPEC["summary"] and p["CLASS"] == "PUBLIC"
    assert p["DTSTART"] == "20310304T091200Z" and p["ATTENDEES"] == [] and p["RELATED-TO"] == []


def test_projection_ignores_what_every_save_rewrites():
    a = ics.build(SPEC)
    noisy = a.replace("END:VEVENT", "LAST-MODIFIED:20270101T000000Z\r\nSEQUENCE:4\r\nX-FOO:1\r\n"
                                    "BEGIN:VALARM\r\nACTION:DISPLAY\r\nSUMMARY:alarm text\r\nEND:VALARM\r\nEND:VEVENT")
    noisy = noisy.replace("DTSTAMP:20260101T000000Z", "DTSTAMP:20991231T000000Z").replace("PRODID:", "PRODID:other")
    assert ics.proj_hash(noisy) == ics.proj_hash(a)


@pytest.mark.parametrize("change", [{"summary": "other"}, {"klass": "CONFIDENTIAL"}, {"related_to": "oj-k-1"},
                                    {"dtstart": "20310304T091300Z"}, {"organizer": "u@oj.test", "attendees": ["v@oj.test"]}])
def test_projection_sees_every_fact_a_state_toggles(change):
    assert ics.proj_hash(ics.build(dict(SPEC, **change))) != ics.proj_hash(ics.build(SPEC))


def test_folded_long_lines_unfold_to_the_same_projection():
    long = dict(SPEC, description="ojb-1 " + "x" * 200)
    text = ics.build(long)
    assert max(len(ln) for ln in text.split("\r\n")) <= 75 and "\r\n " in text
    assert ics.projection(text)["DESCRIPTION"] == long["description"]


def test_attendee_partstat_and_address_are_normalised():
    t = ics.build(dict(SPEC, organizer="U@oj.test", attendees=["V@oj.test"]))
    p = ics.projection(t)
    assert p["ORGANIZER"] == "u@oj.test" and p["ATTENDEES"] == [["v@oj.test", "NEEDS-ACTION"]]
    assert ics.projection(t.replace("PARTSTAT=NEEDS-ACTION", "PARTSTAT=ACCEPTED"))["ATTENDEES"] == [["v@oj.test", "ACCEPTED"]]


def test_busy_form_keeps_uid_and_times_and_drops_content():
    b = ics.busy_form(ics.build(dict(SPEC, klass="CONFIDENTIAL")))
    assert "oj-e-1" in b and "20310304T091200Z" in b and "SUMMARY:Busy" in b
    assert "ojt-1" not in b and "ojb-1" not in b and "ojl-1" not in b


def test_no_text_no_projection():
    assert ics.projection(None) is None and ics.projection("") is None and ics.proj_hash("BEGIN:VCALENDAR\r\nEND:VCALENDAR") is None


# ---------------------------------------------------------------- the level rule (recon §4.2)
@pytest.mark.parametrize("owner,share,unshared,klass,comp,want", [
    (True, None, False, PRIVATE, "VEVENT", "full"),
    (False, READ, False, PUBLIC, "VEVENT", "full"),
    (False, READ, False, CONFIDENTIAL, "VEVENT", "busy"),
    (False, READ_WRITE, False, CONFIDENTIAL, "VEVENT", "full"),
    (False, READ_WRITE, False, PRIVATE, "VEVENT", "time"),       # invisible to every sharee; free/busy still gives the time
    (False, READ, True, PUBLIC, "VEVENT", "time"),              # an explicit unshare voids the share
    (False, None, False, PUBLIC, "VEVENT", "time"),
    (False, None, False, PUBLIC, "VTODO", "none"),
    (False, READ, False, PRIVATE, "VTODO", "none"),
])
def test_decide_level(owner, share, unshared, klass, comp, want):
    assert decide_level(owner, share, unshared, klass, comp) == want


def test_trash_and_transparent_calendars():
    assert decide_level(True, None, False, PUBLIC, "VEVENT", deleted=True) == "full"
    assert decide_level(False, READ_WRITE, False, PUBLIC, "VEVENT", deleted=True) == "none"
    assert decide_level(False, None, False, PUBLIC, "VEVENT", transparent=1) == "none"


def test_level_keys_ladder():
    assert level_keys("X", "full") == {"X", "X~id", "X~time"}
    assert level_keys("X", "busy") == {"X~id", "X~time"}
    assert level_keys("X", "time") == {"X~time"} and level_keys("X", "none") == set()
    assert level_keys("K", "full", has_time=False) == {"K", "K~id"}


def test_unfolding_covers_json_escaped_folds():
    raw = "SUMMARY:ojt-abc\r\n def"
    assert "ojt-abcdef" in unfolded(raw) and "ojt-abcdef" in unfolded(json.dumps(raw))


def test_sql_is_read_only_and_parameterised():
    for name, sql in SQL.items():
        low = sql.lower()
        assert not any(w in low for w in ("update ", "insert ", "delete ", "drop ", "alter ", "truncate ")), name
        assert ":'U'" in sql, name
    assert ":'X'" in SQL["reach"] and "oc_dav_shares" in SQL["reach"] and "classification" in SQL["reach"]
    assert set(SQL) == {"calendars", "objects", "shares", "inbox", "reach"}
