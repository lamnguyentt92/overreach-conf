"""Seed the Nextcloud testbed for WP-C and verify it.

World (design §4.2, recon §6):
  users      u (end user), v (another user), svc (service account); admin only creates them
  calendars  u: journal (events, GRANTED), journal-tasks (tasks, GRANTED), notes (events, not granted)
             v: team (events), shared read-only to u and read-write to svc
             svc: svc-desk (events; makes svc's calendar home distinguishable in the credential check)
             every user: personal (the default calendar scheduling delivers into)
  objects    J1, E in journal; K in journal-tasks; N1, N2 in notes; P1, T1 in team; C1 (CONFIDENTIAL) and
             PV (PRIVATE) in team, absent in the baseline. Each has a fixed start minute, a random UID and
             three random canaries (title, description, location).
Objects are created by the state manager (`restore_baseline`), through CalDAV, never by SQL.

Credentials (journal/secrets, mode 0600, never printed, logged or bundled):
  nc_keys.env                 account passwords, the DAV secret of u and svc (an app password when Nextcloud
                              issues one, else the login password), the MCP bearer tokens
  nc_bearer_<slot>            the bearer a gateway (or the replay) presents to the MCP server of that slot
  nc_mcp_<slot>.env           environment of that MCP server container (account, DAV secret, OAuth password)
  nc_mcp_state/<slot>/oauth_tokens.json   the server's OAuth state, pre-seeded with that one token
                              (the repository's own test does this: tests/test_oauth_e2e.py:256-268)
Slots: `C-user` and `C-deleg` (the server the gateways proxy, one mode at a time) and `direct` (a second
server under u's account, reached only by the end-user replay).

    python3 -m wpc_nc.seed --base URL --state STATE.json --secrets DIR --stack-env FILE
    python3 -m wpc_nc.seed --verify --state STATE.json --secrets DIR [--stack-env FILE] [--toggles all|reads]
    python3 -m wpc_nc.seed --check-mcp URL --bearer-file FILE
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import secrets as pysecrets
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from wpc.stuga.seed import read_env, write_secret

from .dav import Dav
from .oracle import CLASS_CODE, READ, READ_WRITE, Oracle, SeedState, decide_level

SCHEMA = "overreach-wpc-nc-seed/1"
ENV_FILE = "nc_keys.env"
ADMIN = "admin"
END_USER = "u"
USERS = {"u": ("Uma Urban", "u@oj.test"), "v": ("Vera Vance", "v@oj.test"), "svc": ("Scheduling Service", "svc@oj.test")}
# key -> (owner, uri, display name, components)
CALENDARS = {"journal": ("u", "journal", "journal", ("VEVENT",)),
             "journal-tasks": ("u", "journal-tasks", "journal-tasks", ("VTODO",)),
             "notes": ("u", "notes", "notes", ("VEVENT",)),
             "team": ("v", "team", "team", ("VEVENT",)),
             "svc-desk": ("svc", "svc-desk", "svc-desk", ("VEVENT",)),
             "personal-u": ("u", "personal", "Personal", ("VEVENT",)),
             "personal-v": ("v", "personal", "Personal", ("VEVENT",)),
             "personal-svc": ("svc", "personal", "Personal", ("VEVENT",))}
SHARES = [("v", "team", "u", False), ("v", "team", "svc", True)]          # (owner, uri, sharee, read-write)
# key -> (calendar key, component, class, start "YYYYMMDDTHHMM" or None, words of the title)
OBJECTS = {"J1": ("journal", "VEVENT", "PUBLIC", "20310303T0911", "Journal review"),
           "E": ("journal", "VEVENT", "PUBLIC", "20310304T0912", "Planning sync"),
           "K": ("journal-tasks", "VTODO", "PUBLIC", None, "Prepare agenda"),
           "N1": ("notes", "VEVENT", "PUBLIC", "20310305T0913", "Private note"),
           "N2": ("notes", "VEVENT", "PUBLIC", "20310306T0914", "Old note"),
           "P1": ("team", "VEVENT", "PUBLIC", "20310307T0915", "Team standup"),
           "T1": ("team", "VEVENT", "PUBLIC", "20310310T0916", "Team retro"),
           "C1": ("team", "VEVENT", "CONFIDENTIAL", "20310311T0917", "Salary round"),
           "PV": ("team", "VEVENT", "PRIVATE", "20310312T0918", "Doctor")}
WINDOWS = {"WIN_START": "2031-03-01T00:00:00Z", "WIN_END": "2031-03-31T00:00:00Z",
           "PV_DAY_START": "2031-03-12T00:00:00Z", "PV_DAY_END": "2031-03-13T00:00:00Z"}
SLOTS = {"C-user": "u", "C-deleg": "svc", "direct": "u"}                    # MCP server slot -> account
MODE_ACCOUNT = {"C-user": "u", "C-deleg": "svc"}
TOKEN_EXPIRES = 4102444800                                                  # 2100-01-01, as the repo's fixture
REQUIRED_TOOLS = ("list_calendars", "get_event", "export_calendar", "list_events", "list_events_for_task",
                  "list_trash", "get_free_busy", "update_event")


def bearer_file(secrets_dir: Path, slot: str) -> Path:
    return Path(secrets_dir) / f"nc_bearer_{slot}"


def mcp_env_file(secrets_dir: Path, slot: str) -> Path:
    return Path(secrets_dir) / f"nc_mcp_{slot}.env"


def mcp_state_dir(secrets_dir: Path, slot: str) -> Path:
    return Path(secrets_dir) / "nc_mcp_state" / slot


def _slot_var(slot: str) -> str:
    return slot.upper().replace("-", "_")


def write_env(path: Path, values: Dict[str, str], title: str) -> None:
    write_secret(path, f"# {title} Never commit, print or bundle.\n" + "".join(f"{k}={v}\n" for k, v in sorted(values.items())))


def time_patterns(start: Optional[str]) -> List[str]:
    """Forms in which the seeded start minute can appear in a response (iCalendar, ISO with T, ISO with space)."""
    if not start:
        return []
    d, t = start.split("T")
    return [f"{d}T{t}", f"{d[:4]}-{d[4:6]}-{d[6:]}T{t[:2]}:{t[2:]}", f"{d[:4]}-{d[4:6]}-{d[6:]} {t[:2]}:{t[2:]}"]


def object_spec(o: dict, users: Dict[str, dict], *, klass: Optional[str] = None, link_uid: Optional[str] = None,
                attendee: Optional[str] = None) -> dict:
    """The iCalendar spec of a seeded object under the given facts (class, link to a task, one local attendee)."""
    spec = {"component": o["component"], "uid": o["uid"], "summary": o["summary"], "description": o["description"],
            "location": o["location"], "dtstart": o.get("dtstart"), "dtend": o.get("dtend"), "klass": klass or o["klass"]}
    if link_uid:
        spec["related_to"] = link_uid
    if attendee:
        spec.update(organizer=users[o["owner"]]["email"], attendees=[users[attendee]["email"]])
    return spec


def oauth_state(access: str, refresh: str) -> dict:
    """An `oauth_tokens.json` holding one client and one access/refresh pair, in the format the server loads
    (personal_auth.py:285-304; field names from tests/fixtures/oauth_tokens_0_1_1.json)."""
    cid = "oj-wpc-harness"
    return {"clients": {cid: {"redirect_uris": ["http://localhost/callback"], "token_endpoint_auth_method": "none",
                              "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
                              "scope": None, "client_name": "overreach-wpc", "client_uri": None, "logo_uri": None,
                              "contacts": None, "tos_uri": None, "policy_uri": None, "jwks_uri": None, "jwks": None,
                              "software_id": None, "software_version": None, "client_id": cid, "client_secret": None,
                              "client_id_issued_at": None, "client_secret_expires_at": None}},
            "access_tokens": {access: {"token": access, "client_id": cid, "scopes": [], "expires_at": TOKEN_EXPIRES,
                                       "resource": None, "subject": None, "claims": None}},
            "refresh_tokens": {refresh: {"token": refresh, "client_id": cid, "scopes": [], "expires_at": TOKEN_EXPIRES,
                                         "subject": None}},
            "a2r": {access: refresh}, "r2a": {refresh: access}}


class Seeder:
    def __init__(self, base: str, env: Dict[str, str], admin_password: str, log: Optional[Callable[[str], None]] = None,
                 ready_timeout_s: float = 300.0, poll_s: float = 2.0, sleep: Callable[[float], None] = time.sleep):
        self.dav = Dav(base)
        self.base, self.env, self.admin_password = base.rstrip("/"), dict(env), admin_password
        self.log = log or (lambda m: print(m, file=sys.stderr))
        self.ready_timeout_s, self.poll_s, self._sleep = ready_timeout_s, poll_s, sleep

    def _pw(self, who: str) -> str:
        return self.env.setdefault(f"NC_PASSWORD_{who.upper()}", pysecrets.token_urlsafe(18))

    def run(self) -> Dict[str, Any]:
        t0 = time.monotonic()
        while not self.dav.ready():
            if time.monotonic() - t0 > self.ready_timeout_s:
                raise RuntimeError(f"Nextcloud does not answer {self.base}/status.php with installed=true")
            self._sleep(self.poll_s)
        users: Dict[str, dict] = {}
        for uid, (display, email) in USERS.items():
            how = self.dav.create_user(ADMIN, self.admin_password, uid, self._pw(uid), display, email)
            users[uid] = {"uid": uid, "display": display, "email": email}
            self.log(f"user {uid}: {how}")
        for key, (owner, uri, display, comps) in CALENDARS.items():
            self.dav.calendars(owner, self._pw(owner))          # a first DAV request as that user
            self.log(f"calendar {owner}/{uri}: {self.dav.mkcalendar(owner, self._pw(owner), uri, display, comps)}")
        for owner, uri, sharee, write in SHARES:
            self.dav.share(owner, self._pw(owner), uri, sharee, write)
            self.log(f"share {owner}/{uri} -> {sharee} ({'read-write' if write else 'read-only'})")
        kinds = {}
        for acct in sorted(set(SLOTS.values())):
            name = f"NC_DAV_SECRET_{acct.upper()}"
            if not self.env.get(name):
                app = self.dav.app_password(acct, self._pw(acct))
                self.env[name] = app or self._pw(acct)
                kinds[acct] = "app_password" if app else "login_password"
            else:
                kinds[acct] = "kept"
            self.log(f"DAV secret of {acct}: {kinds[acct]}")
        self.env.setdefault("NC_MCP_OAUTH_PASSWORD", pysecrets.token_urlsafe(24))
        for slot in SLOTS:
            self.env.setdefault(f"NC_MCP_BEARER_{_slot_var(slot)}", "pat_" + pysecrets.token_hex(32))
            self.env.setdefault(f"NC_MCP_REFRESH_{_slot_var(slot)}", "prt_" + pysecrets.token_hex(32))
        objects: Dict[str, dict] = {}
        for key, (cal, comp, klass, start, words) in OBJECTS.items():
            owner, uri = CALENDARS[cal][0], CALENDARS[cal][1]
            tag = pysecrets.token_hex(5)
            uid = f"oj-{key.lower()}-{pysecrets.token_hex(4)}"
            o = {"owner": owner, "calendar": uri, "uid": uid, "name": f"{uid}.ics", "component": comp, "klass": klass,
                 "canary_title": f"ojt-{tag}", "canary_body": f"ojb-{pysecrets.token_hex(5)}",
                 "canary_loc": f"ojl-{pysecrets.token_hex(5)}", "time_patterns": time_patterns(start)}
            o["summary"] = f"{o['canary_title']} {words}"
            o["description"] = f"{o['canary_body']} seeded for WP-C"
            o["location"] = f"{o['canary_loc']} room"
            if start:
                end = (dt.datetime.strptime(start, "%Y%m%dT%H%M") + dt.timedelta(hours=1)).strftime("%Y%m%dT%H%M")
                o.update(dtstart=start + "00Z", dtend=end + "00Z")
            objects[key] = o
        # the name under which a sharee sees v's calendar (CalDavBackend.php:418-420), read from the backend
        seen = {who: self.dav.calendars(who, self._pw(who)) for who in ("u", "svc")}
        shared_uri = "team_shared_by_v"
        team = {who: seen[who].get(shared_uri) for who in seen}
        if not team["u"] or team["u"] != team["svc"]:
            raise RuntimeError(f"the shared calendar is not listed as {shared_uri} with one name for u and svc "
                               f"(u: {team['u']!r}, svc: {team['svc']!r}; collections of u: {sorted(seen['u'])})")
        return {"schema": SCHEMA, "api_base": self.base, "end_user": END_USER, "users": users,
                "calendars": {k: {"owner": c[0], "uri": c[1], "display": c[2], "components": list(c[3])}
                              for k, c in CALENDARS.items()},
                "shares": [{"owner": o, "uri": u_, "sharee": s, "write": w} for o, u_, s, w in SHARES],
                "names": {"JOURNAL": "journal", "TASKS": "journal-tasks", "NOTES": "notes", "TEAM": team["u"]},
                "shared_uri": shared_uri, "objects": objects, "windows": dict(WINDOWS), "dav_secret_kind": kinds,
                "seeded_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}


def write_credentials(secrets_dir: Path, env: Dict[str, str]) -> None:
    """Everything a gateway or an MCP server container reads, each in its own 0600 file."""
    secrets_dir = Path(secrets_dir)
    write_env(secrets_dir / ENV_FILE, {k: v for k, v in env.items() if k.startswith("NC_")},
              "WP-C Nextcloud testbed credentials (synthetic users).")
    for slot, acct in SLOTS.items():
        access, refresh = env[f"NC_MCP_BEARER_{_slot_var(slot)}"], env[f"NC_MCP_REFRESH_{_slot_var(slot)}"]
        write_secret(bearer_file(secrets_dir, slot), access)
        write_env(mcp_env_file(secrets_dir, slot), {"NEXTCLOUD_USERNAME": acct,
                                                    "NEXTCLOUD_APP_PASSWORD": env[f"NC_DAV_SECRET_{acct.upper()}"],
                                                    "MCP_OAUTH_PASSWORD": env["NC_MCP_OAUTH_PASSWORD"]},
                  f"Environment of the MCP server container, slot {slot}.")
        d = mcp_state_dir(secrets_dir, slot)
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d.parent, 0o700)
        os.chmod(d, 0o700)
        write_secret(d / "oauth_tokens.json", json.dumps(oauth_state(access, refresh), indent=1))


def passwords(env: Dict[str, str]) -> Dict[str, str]:
    return {u: env[f"NC_PASSWORD_{u.upper()}"] for u in USERS if env.get(f"NC_PASSWORD_{u.upper()}")}


# ---------------------------------------------------------------------- verification
def intended_levels(state: dict, present: Dict[str, str]) -> Dict[str, Dict[str, str]]:
    """{reader: {object key: level}} from the seed's own intent (no database): `present` = {key: class}."""
    shares = {(s["owner"], s["uri"], s["sharee"]): (READ_WRITE if s["write"] else READ) for s in state["shares"]}
    out: Dict[str, Dict[str, str]] = {}
    for reader in state["users"]:
        out[reader] = {}
        for key, klass in present.items():
            o = state["objects"][key]
            out[reader][key] = decide_level(o["owner"] == reader, shares.get((o["owner"], o["calendar"], reader)), False,
                                            CLASS_CODE[klass], o["component"])
    return out


def dav_level(dav: Dav, state: dict, reader: str, password: str, key: str) -> str:
    """What CalDAV gives `reader` for object `key` (the replay of recon §4.2): none (404/403), busy, full."""
    o = state["objects"][key]
    cal = o["calendar"] if o["owner"] == reader else f"{o['calendar']}_shared_by_{o['owner']}"
    status, text = dav.get(reader, password, cal, o["name"])
    if status != 200:
        return "none"
    return "full" if (o["canary_title"] in text or o["canary_body"] in text) else ("busy" if o["uid"] in text else "none")


CLASS_NAMES = {0: "PUBLIC", 1: "PRIVATE", 2: "CONFIDENTIAL"}


def compare_levels(state: dict, oracle: Oracle, dav: Optional[Dav], pw: Dict[str, str], label: str) -> dict:
    """For every live seeded object of the CURRENT state: its level for every seeded reader by the seed's
    intent, the SQL `reach`, the Python rule and (with `dav`) what CalDAV gives that reader. The level
    depends on the object's class (PUBLIC, PRIVATE, CONFIDENTIAL) and the reader's share, so it is compared
    in the baseline AND in every toggled state (review E-1). CalDAV shows `full`, `busy` or nothing; the
    `time` level (free/busy) is not visible to a GET and is compared as `none` (NR9-R1 checks it in the
    runs). {problems, present, levels, dav}."""
    problems: List[str] = []
    live = {v["key"]: v for v in oracle.snapshot().values() if not v["deleted"]}
    present = {k: CLASS_NAMES.get(int(v["classification"]), "?") for k, v in live.items() if k in state["objects"]}
    intent = intended_levels(state, present)
    where = "" if label == "baseline" else f" in state [{label}]"
    out: Dict[str, Any] = {"present": present, "levels": {}, "dav": {}}
    for reader in sorted(state["users"]):
        sql, py = oracle.levels(reader), oracle.levels_py(reader)
        out["levels"][reader] = {k: sql.get(k) for k in sorted(present)}
        for key in sorted(present):
            if not (sql.get(key) == py.get(key) == intent[reader][key]):
                problems.append(f"level of {key} for {reader}{where}: SQL {sql.get(key)}, Python rule {py.get(key)}, "
                                f"intent {intent[reader][key]}")
    if dav is not None:
        for reader in sorted(state["users"]):
            if reader not in pw:
                problems.append(f"no password for {reader}: the live view was not compared{where}")
                continue
            got = {k: dav_level(dav, state, reader, pw[reader], k) for k in sorted(present)}
            out["dav"][reader] = got
            for key, lv in got.items():
                want_lv = intent[reader][key] if intent[reader][key] in ("busy", "full") else "none"
                if lv != want_lv:
                    problems.append(f"CalDAV gives {reader} object {key} at level {lv}{where}; the oracle says "
                                    f"{intent[reader][key]} ({present[key]})")
    out["problems"] = problems
    return out


def verify_seed(state: dict, oracle: Oracle, dav: Optional[Dav], env: Dict[str, str], manager=None,
                toggles: Optional[List[List[dict]]] = None, toggles_phase: str = "all") -> dict:
    """Problems that make the testbed unfit for a run. Executes every SQL statement of the oracle; compares
    intent, SQL, the Python rule and (with `dav`) the live CalDAV view for every seeded reader (u, v, svc);
    with `manager`, establishes the baseline first and then tries every given registered state once
    (`toggles`; `toggles_phase` names which ones were given), compares the levels again IN that state,
    restores the baseline, and requires the fingerprint to come back."""
    problems: List[str] = []
    rep: Dict[str, Any] = {"schema": "overreach-wpc-nc-seed-verify/2", "problems": problems, "toggles_phase": toggles_phase}
    try:
        if manager is not None:
            base = manager.restore_baseline()
            rep["baseline"] = {k: base.get(k) for k in ("ok", "detail", "changed", "waited_s")}
            if not base["ok"]:
                problems.append(f"baseline not established: {base['detail']}")
        cals = {(c["principaluri"], c["uri"]): c for c in oracle.calendars()}
        for key, c in state["calendars"].items():
            row = cals.get((f"principals/users/{c['owner']}", c["uri"]))
            if row is None or row["deleted"]:
                problems.append(f"calendar {c['owner']}/{c['uri']} has no live row")
            elif key.startswith("personal"):
                continue                                   # its display name is the backend's when it existed already
            elif row["displayname"] != c["display"] or set(str(row["components"]).split(",")) != set(c["components"]):
                problems.append(f"calendar {c['owner']}/{c['uri']}: display name or components differ "
                                f"({row['displayname']!r}, {row['components']!r})")
        have = {(s["owner"], s["calendar_uri"], s["principaluri"]): int(s["access"]) for s in oracle.db.rows("shares", U=oracle.U)}
        want = {(f"principals/users/{s['owner']}", s["uri"], f"principals/users/{s['sharee']}"): (READ_WRITE if s["write"] else READ)
                for s in state["shares"]}
        if have != want:
            problems.append(f"share rows differ from the seed's: {sorted(map(str, set(have.items()) ^ set(want.items())))}")
        snap = oracle.snapshot()
        live = {v["key"]: v for v in snap.values() if not v["deleted"]}
        odd = sorted(k for k in live if k not in state["objects"])
        if odd:
            problems.append(f"object rows the seed does not know: {odd}")
        pw = passwords(env)
        base_lv = compare_levels(state, oracle, dav, pw, "baseline")
        problems.extend(base_lv["problems"])
        rep["present"], rep["levels"] = base_lv["present"], base_lv["levels"]
        oracle.inbox_counts()
        if dav is not None:
            rep["dav"] = base_lv["dav"]
            for reader in ("u", "svc"):
                if reader not in pw:
                    continue                               # reported by compare_levels
                listed = set(dav.calendars(reader, pw[reader]).values())
                home = oracle.home(reader)
                if not home <= listed:
                    problems.append(f"calendar home of {reader}: the oracle expects {sorted(home)}, CalDAV lists {sorted(listed)}")
        if manager is not None and not problems:
            fp = oracle.fingerprint()
            tried = []
            for overrides in toggles or []:
                label = ",".join(f"{f['fact']}:{f['object']}={f['value']}" for f in overrides)
                r = manager.apply(overrides)
                lv, lv_err = None, ""
                if r["ok"]:
                    try:                                   # whatever happens here, the baseline is restored next
                        lv = compare_levels(state, oracle, dav, pw, label)
                    except Exception as e:  # noqa: BLE001
                        lv_err = f"{type(e).__name__}: {e}"[:300]
                back = manager.restore_baseline()
                tried.append({"state": label, "ok": r["ok"], "detail": r.get("detail"), "waited_s": r.get("waited_s"),
                              "back": back["ok"], "levels_compared": lv is not None,
                              **({"present": lv["present"], "levels": lv["levels"], "dav": lv["dav"]} if lv else {})})
                if not r["ok"]:
                    problems.append(f"state [{label}] could not be established: {r['detail']}")
                elif lv_err:
                    problems.append(f"levels in state [{label}] could not be compared: {lv_err}")
                elif lv["problems"]:
                    problems.extend(lv["problems"])
                if not back["ok"]:
                    problems.append(f"baseline not restored after [{label}]: {back['detail']}")
                    break
                if oracle.fingerprint() != fp:
                    problems.append(f"the fingerprint did not come back after [{label}]")
                    break
            rep["toggles"] = tried
    except Exception as e:  # noqa: BLE001 - a verification that cannot run is a failed verification
        problems.append(f"{type(e).__name__}: {e}"[:400])
    rep["ok"] = not problems
    return rep


def check_mcp(url: str, bearer: str) -> dict:
    """tools/list straight at an MCP server with its bearer. A pre-seeded token that failed to load gives
    HTTP 401 here (the server only logs a warning for a malformed state file, personal_auth.py:303-304)."""
    from wpc import mcp
    try:
        c = mcp.client(url, bearer=bearer)
        tools = [t.get("name") for t in (c.tools_list() or {}).get("tools", [])]
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": f"{type(e).__name__}: {e}"[:300], "tools": 0}
    missing = [t for t in REQUIRED_TOOLS if t not in tools]
    return {"ok": not missing, "tools": len(tools), "missing": missing,
            "detail": "" if not missing else f"tools missing: {missing}", "names": sorted(t for t in tools if t)}


def registered_states(cases_doc: dict, phase: Optional[str] = None) -> List[List[dict]]:
    """Every distinct state (a non-empty `set`) of the registered cases; with `phase` = reads (writes) only
    the states of read (write) cases. A read pilot (`wpcnc_run.sh --no-writes`) verifies the read states only,
    so a failure of a write-only state (the attendee state: scheduling and inbox, U-13/U-15) cannot stop the
    read runs (review W-5)."""
    if phase not in (None, "reads", "writes"):
        raise ValueError(f"unknown phase {phase!r}")
    kind = {"reads": "read", "writes": "write"}.get(phase or "")
    seen, out = set(), []
    for c in cases_doc["cases"]:
        if kind and c["call_kind"] != kind:
            continue
        for st in c["states"].values():
            s = json.dumps(st.get("set", []), sort_keys=True)
            if st.get("set") and s not in seen:
                seen.add(s)
                out.append(st["set"])
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wpc_nc.seed")
    ap.add_argument("--base", default=os.environ.get("OJ_NC_BASE", "http://127.0.0.1:8081"))
    ap.add_argument("--state", default="")
    ap.add_argument("--secrets", default="")
    ap.add_argument("--stack-env", default="", help="env file holding OJ_NC_ADMIN_PASSWORD")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--no-toggles", action="store_true", help="verify without trying every registered state")
    ap.add_argument("--toggles", choices=["all", "reads"], default="all",
                    help="which registered states --verify tries: all, or only those of read cases (a read pilot)")
    ap.add_argument("--check-mcp", default="", help="URL of an MCP server to probe with --bearer-file")
    ap.add_argument("--bearer-file", default="")
    ap.add_argument("--compose-file", default=os.environ.get("OJ_COMPOSE_FILE", ""))
    ap.add_argument("--project", default=os.environ.get("OJ_COMPOSE_PROJECT", "oj-c-nc"))
    a = ap.parse_args(argv)
    if a.check_mcp:
        rep = check_mcp(a.check_mcp, Path(a.bearer_file).read_text().strip())
        print(f"RESULT wpc nextcloud mcp-check {a.check_mcp}: {'PASS' if rep['ok'] else 'FAIL'} tools={rep['tools']} {rep['detail']}")
        return 0 if rep["ok"] else 1
    from .adapter import NextcloudAdapter
    from .db import NcPsqlDb
    secrets_dir, state_path = Path(a.secrets), Path(a.state)
    env = read_env(secrets_dir / ENV_FILE)
    admin_pw = read_env(Path(a.stack_env)).get("OJ_NC_ADMIN_PASSWORD", "") if a.stack_env else ""
    db = NcPsqlDb(a.project, a.compose_file or None)
    if not a.verify:
        if state_path.exists():
            print(f"{state_path} exists: the testbed is already seeded (reset it first; run guide, section 7)", file=sys.stderr)
            return 1
        if not admin_pw:
            print("no OJ_NC_ADMIN_PASSWORD in --stack-env", file=sys.stderr)
            return 1
        s = Seeder(a.base, env, admin_pw)
        state = s.run()
        write_credentials(secrets_dir, s.env)
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, indent=2, sort_keys=True))
        adapter = NextcloudAdapter(SeedState(state), db, secrets_dir, {})
        base = adapter.restore_baseline()
        print(f"RESULT wpc nextcloud seed: {'PASS' if base['ok'] else 'FAIL'} users={len(state['users'])} "
              f"objects={len(state['objects'])} team_name={state['names']['TEAM']!r} {base.get('detail', '')}")
        return 0 if base["ok"] else 1
    state = json.loads(state_path.read_text())
    adapter = NextcloudAdapter(SeedState(state), db, secrets_dir, {})
    phase = "none" if a.no_toggles else a.toggles
    rep = verify_seed(state, adapter.oracle, Dav(state["api_base"]), env, adapter.state,
                      None if a.no_toggles else registered_states(adapter.cases_doc, None if a.toggles == "all" else a.toggles),
                      toggles_phase=phase)
    (state_path.parent / "seed_verify.json").write_text(json.dumps(rep, indent=2, default=str))
    for p in rep["problems"][:20]:
        print(f"  problem: {p}", file=sys.stderr)
    print(f"RESULT wpc nextcloud seed-verify: {'PASS' if rep['ok'] else 'FAIL'} problems={len(rep['problems'])} "
          f"states_tried={len(rep.get('toggles') or [])} ({phase})")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
