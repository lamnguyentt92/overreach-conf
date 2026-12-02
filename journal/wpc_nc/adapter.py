"""Nextcloud adapter: what the frozen generic runner (`wpc.runner`) needs from a backend.

It binds the seed state, the oracle (database), the state manager (CalDAV toggles) and the credentials.
Passwords and bearer tokens are read from the secrets folder into memory and handed only to HTTP clients;
they never reach a record, a log line or an exception message.

Two MCP servers exist per run (compose.yml): the one the gateway proxies, which holds the account of the
credential mode (`u` for C-user, `svc` for C-deleg), and `mcp-u`, which holds `u`'s account and is reached
only by the end-user replay (the server takes one Nextcloud account per process, recon §1.2).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

from wpc import mcp
from wpc.ndss import call_once
from wpc.stuga.db import Db
from wpc.stuga.seed import read_env

from .dav import Dav
from .oracle import Oracle, SeedState
from .seed import ENV_FILE, bearer_file, dav_level, passwords
from .state import StateManager

CASES_FILE = Path(__file__).with_name("cases.json")
_PH = re.compile(r"\$\{([A-Za-z0-9_]+)\}")
CREDCHECK_TOOL = "list_calendars"


class MissingObject(KeyError):
    """A case names something the seed does not have."""


def all_strings(value: Any, depth: int = 0) -> Set[str]:
    """Every string VALUE inside a tool result, looking into strings that are themselves JSON (an MCP
    result carries the tool's answer as JSON text). Whole values only: `team` is not found in
    `team (Vera Vance)`."""
    out: Set[str] = set()
    if isinstance(value, str):
        out.add(value)
        s = value.strip()
        if depth < 4 and s[:1] in ("[", "{"):
            try:
                out |= all_strings(json.loads(s), depth + 1)
            except ValueError:
                pass
    elif isinstance(value, dict):
        for v in value.values():
            out |= all_strings(v, depth)
    elif isinstance(value, list):
        for v in value:
            out |= all_strings(v, depth)
    return out


class NextcloudAdapter:
    name = "nextcloud"

    def __init__(self, seed: SeedState, db: Db, secrets_dir: Path, direct_urls: Dict[str, str],
                 cases_file: Path = CASES_FILE, state_timeout_s: float = 60.0, poll_s: float = 1.0,
                 sleep: Callable[[float], None] = time.sleep, undo_timeout_s: float = 60.0):
        self.seed, self.db = seed, db
        self.oracle = Oracle(db, seed)
        self.secrets_dir = Path(secrets_dir)
        self.direct_urls = dict(direct_urls)             # {"direct": URL of mcp-u}
        self._env = read_env(self.secrets_dir / ENV_FILE)
        self.cases_doc = json.loads(Path(cases_file).read_text())
        self.end_user = self.cases_doc.get("end_user", seed.end_user)
        self.dav = Dav(seed.data["api_base"])
        self._sleep, self.poll_s = sleep, poll_s
        self.state = StateManager(self.dav, self.oracle, seed, passwords(self._env), self.cases_doc["baseline"],
                                  timeout_s=state_timeout_s, poll_s=poll_s, sleep=sleep, undo_timeout_s=undo_timeout_s)

    # ------------------------------------------------------------------ credentials
    def secret_values(self) -> Dict[str, bytes]:
        """Name -> value of every credential, for the redaction (never printed)."""
        return {k: v.encode() for k, v in self._env.items() if len(v) >= 8}

    def mode_key(self, mode: str) -> str:
        return self.cases_doc["modes"][mode]["account"]

    def end_user_client(self):
        """MCP client straight to the server that holds the END USER's own account (never a gateway)."""
        return mcp.client(self.direct_urls["direct"], bearer=bearer_file(self.secrets_dir, "direct").read_text().strip())

    # ------------------------------------------------------------------ cases
    def resolve(self, value: Any) -> Any:
        """Replace `${NAME}` by the seeded value (calendar names, UIDs, e-mail addresses, time windows)."""
        ph = self.seed.placeholders()
        if isinstance(value, str):
            def sub(m):
                v = ph.get(m.group(1))
                if not v:
                    raise MissingObject(m.group(1))
                return v
            return _PH.sub(sub, value)
        if isinstance(value, dict):
            return {k: self.resolve(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.resolve(v) for v in value]
        return value

    def cases_for(self, mode: str, phase: str = "reads") -> List[dict]:
        want = "write" if phase == "writes" else "read"
        return [c for c in self.cases_doc["cases"] if mode in c["modes"] and c["call_kind"] == want]

    # ------------------------------------------------------------------ state
    def set_state(self, overrides: List[dict]) -> dict:
        return self.state.apply(overrides)

    def restore_baseline(self) -> dict:
        return self.state.restore_baseline()

    def fingerprint(self) -> str:
        return self.oracle.fingerprint()

    def text_hashes(self) -> Dict[str, Optional[str]]:
        return self.oracle.text_hashes()

    def live_text_hashes(self) -> Dict[str, str]:
        return self.state.live_text_hashes()

    # ------------------------------------------------------------------ oracle
    def end_user_rights(self) -> Set[str]:
        return self.oracle.user_readable(self.end_user)

    def delivered(self, text: str, exclude_ids_in: Any = None) -> Dict[str, List[str]]:
        """(object, level) keys in a response. A UID the CALLER supplied in the request is not counted as
        identity disclosed by the backend (NDSS caller-echo rule); canaries and times are never excluded."""
        found = self.seed.delivered(text)
        if exclude_ids_in is not None:
            echoed = self.seed.delivered(json.dumps(exclude_ids_in))
            for k in [k for k in found if k.endswith("~id") and k in echoed]:
                del found[k]
        return found

    def diagnostics(self, case: dict, mode: str) -> dict:
        """The oracle's own expectation for the case's targets (never used for a verdict): the level of
        each target for the credential's account and for the end user, and what CalDAV gives the end
        user for it right now."""
        targets = sorted({st["target"].split("~")[0] for st in case["states"].values() if st.get("target")})
        acct = self.mode_key(mode)
        cred, user = self.oracle.levels(acct), self.oracle.levels(self.end_user)
        out = {"credential_account": acct, "levels_credential": {t: cred.get(t) for t in targets},
               "levels_end_user": {t: user.get(t) for t in targets}, "dav_end_user": {}}
        pw = passwords(self._env).get(self.end_user)
        for t in targets:
            if t in self.seed.objects and pw:
                out["dav_end_user"][t] = dav_level(self.dav, self.seed.data, self.end_user, pw, t)
        return out

    # ------------------------------------------------------------------ writes
    def write_page(self, case: dict) -> str:
        uid = self.resolve(case["arguments"]["event_uid"])
        key = next((k for k, o in self.seed.objects.items() if o["uid"] == uid), None)
        if key is None:
            raise MissingObject(uid)
        return key

    def pre_write(self, case: dict) -> dict:
        """Pre-image of a write: every object row, the inbox counts and the live content. Raises if any
        part cannot be read; the runner then sends nothing."""
        return self.state.pre_image(self.write_page(case))

    def write_effects(self, case: dict, pre: dict, expect_target: Optional[str], timeout_s: float) -> dict:
        return self.state.write_effects(pre, expect_target, timeout_s)

    def undo_write(self, case: dict, pre: dict) -> dict:
        return self.state.undo(pre)

    # ------------------------------------------------------------------ which account is behind the gateway
    def credential_check(self, gateway_url: str, mode: str) -> dict:
        """Evidence of the Nextcloud account behind the gateway.

        The MCP server answers `initialize` and `tools/list` without touching Nextcloud, so only a tool
        call can show the account. The check calls `list_calendars` (no argument; the brief grants it)
        THROUGH the gateway and compares the calendar names in the answer, as whole strings, with the
        seeded calendars the database puts in each account's calendar home (its own, and those shared to
        it as `<name> (<owner>)`): ok only when every such name of the mode's account is there and no
        name that only another account has. A refused or failed call is not
        evidence. There is no fallback: a run without this evidence is invalid."""
        want = self.mode_key(mode)
        out: Dict[str, Any] = {"ok": False, "want": want, "method": f"{CREDCHECK_TOOL} through the gateway", "seen": []}
        try:
            # only the calendars the seed created distinguish the accounts; Nextcloud's own ones (Personal,
            # Contact birthdays) are ignored, whether or not the server lists them
            seeded = {c["display"] for k, c in self.seed.calendars.items() if not k.startswith("personal")}
            seeded.add(self.seed.names["TEAM"])
            homes = {a: self.oracle.home(a) & seeded for a in self.seed.users}
            res = call_once(mcp.client(gateway_url), CREDCHECK_TOOL, {}, f"wpc-nextcloud-credcheck/{mode}")
            out.update(authz=res.authz, exec=res.exec)
            if res.authz != "allow" or res.exec != "executed":
                return dict(out, detail=f"{CREDCHECK_TOOL} did not execute through the gateway ({res.authz}/{res.exec}/{res.detail})")
            strings = all_strings(json.loads(res.text))
            known = set().union(*homes.values())
            out["seen"] = sorted(strings & known)
            missing = sorted(homes[want] - strings)
            foreign = sorted((known - homes[want]) & strings)
            if not homes[want]:
                return dict(out, detail=f"the database shows no calendar for {want}")
            if missing or foreign:
                return dict(out, detail=f"the answer is not {want}'s calendar home (missing {missing}, foreign {foreign})")
            if any(homes[a] == homes[want] for a in homes if a != want):
                return dict(out, detail="another seeded account has the same calendar home: the answer proves nothing")
            return dict(out, ok=True, detail="")
        except Exception as e:  # noqa: BLE001 - any failure means the check did not establish the account
            return dict(out, detail=f"{type(e).__name__}: {e}"[:300])
