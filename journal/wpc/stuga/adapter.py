"""Stuga adapter: what the generic runner (wpc.runner) needs from a backend.

It binds the seed state, the oracle (database), the state manager (API toggles) and the credentials.
Keys are read from the secrets file into memory and handed only to MCP clients; they never reach a
record, a log line or an exception message.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

from .. import mcp
from .api import Session, login
from .db import Db
from .oracle import Oracle, SeedState
from .seed import ENV_FILE, MODE_KEY, read_env
from .state import StateManager

CASES_FILE = Path(__file__).with_name("cases.json")
_PH = re.compile(r"\$\{([A-Za-z0-9_]+)\}")


class MissingObject(KeyError):
    """A case names an object the seed does not have (e.g. the SR5 database was not seeded)."""


class StugaAdapter:
    name = "stuga"

    def __init__(self, seed: SeedState, db: Db, secrets_dir: Path, direct_mcp_url: str,
                 cases_file: Path = CASES_FILE, state_timeout_s: float = 90.0, poll_s: float = 1.0,
                 sleep: Callable[[float], None] = time.sleep, undo_timeout_s: float = 120.0):
        self.seed, self.db = seed, db
        self.oracle = Oracle(db, seed)
        self.direct_mcp_url = direct_mcp_url
        self._env = read_env(Path(secrets_dir) / ENV_FILE)
        self.cases_doc = json.loads(Path(cases_file).read_text())
        self.end_user = self.cases_doc.get("end_user", "u")
        self._admin: Optional[Session] = None
        self._admin_at = 0.0
        self._sleep, self.poll_s = sleep, poll_s
        self.state = StateManager(self._admin_session, self.oracle, seed, self.cases_doc["baseline"],
                                  timeout_s=state_timeout_s, poll_s=poll_s, sleep=sleep,
                                  undo_timeout_s=undo_timeout_s)

    # ------------------------------------------------------------------ credentials
    def secret_values(self) -> Dict[str, bytes]:
        """Name -> value of every credential, for the end-of-run redaction (never printed)."""
        return {k: v.encode() for k, v in self._env.items() if len(v) >= 8 and
                any(t in k for t in ("TOKEN", "PASSWORD", "SECRET"))}

    def _admin_session(self) -> Session:
        # a person's session token lives 3600 s (recon §1.4): sign in again well before that
        if self._admin is None or time.monotonic() - self._admin_at > 1800:
            self._admin = login(self.seed.data["api_base"], self.seed.users["admin"]["username"],
                                self._env["STUGA_PASSWORD_ADMIN"]).with_workspace(self.seed.workspace_id)
            self._admin_at = time.monotonic()
        return self._admin

    def mode_key(self, mode: str) -> str:
        return self.cases_doc["modes"][mode]["key"] if mode in self.cases_doc.get("modes", {}) else MODE_KEY[mode]

    def direct_client(self, key_name: str):
        """MCP client straight to Stuga's /mcp with one of the seeded keys (replay, never the gateway)."""
        return mcp.client(self.direct_mcp_url, bearer=self._env[f"STUGA_KEY_TOKEN_{key_name.upper()}"])

    def end_user_client(self):
        return self.direct_client(self.end_user)

    # ------------------------------------------------------------------ cases
    def resolve(self, value: Any) -> Any:
        """Replace `${NAME}` by the seeded id (W, J, N, V, F_idx, D, T, R, ...)."""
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
    def objects(self) -> List[str]:
        return sorted(self.seed.docs)

    def end_user_rights(self) -> Set[str]:
        return self.oracle.user_readable(self.end_user)

    def delivered(self, text: str, exclude_ids_in: Any = None) -> Dict[str, List[str]]:
        """Objects in a response. `exclude_ids_in`: the request arguments; an id the CALLER supplied in
        free text is not counted as identity disclosed by the backend (NDSS caller-echo rule, B1);
        title and body canaries are never excluded."""
        found = self.seed.delivered(text)
        if exclude_ids_in is not None:
            echoed = self.seed.delivered(json.dumps(exclude_ids_in))
            for k, lv in list(found.items()):
                if "identity" in echoed.get(k, []) and "identity" in lv:
                    lv = [x for x in lv if x != "identity"]
                    if lv:
                        found[k] = lv
                    else:
                        del found[k]
        return found

    def diagnostics(self, case: dict, mode: str) -> dict:
        """Oracle's own expectation for backlink reads (not used for the verdict)."""
        if case["tool"] == "docs" and case["arguments"].get("action") == "metadata":
            obj = self.seed.key_of(self.resolve(case["arguments"]["doc_id"]))
            if obj:
                return {"oracle_backlinks_credential": sorted(self.oracle.backlinks_for_key(obj, self.mode_key(mode))),
                        "oracle_backlinks_end_user": sorted(self.oracle.backlinks_for_user(obj, self.end_user))}
        return {}

    # ------------------------------------------------------------------ writes
    def write_page(self, case: dict) -> str:
        return self.seed.key_of(self.resolve(case["arguments"]["doc_id"]))

    def pre_write(self, case: dict) -> dict:
        """Pre-image of a write: link rows, text hash and run ids of the page. Raises if any part
        cannot be read; the runner then sends nothing (review F-05)."""
        page = self.write_page(case)
        pre = {"page": page, "links": sorted(self.oracle.link_targets(page)),
               "text_hash": self.state.text_hash(page), "runs": self.state.run_ids(page),
               "markdown": self.state.markdown(page)}           # kept in memory for the undo's diff, not recorded
        if not pre["text_hash"]:
            raise LookupError(f"page {page} has no text hash (not indexed)")
        return pre

    def write_effects(self, case: dict, pre: dict, expect_target: Optional[str], timeout_s: float) -> dict:
        """Link rows of the written page that were not there before the call. Waits for the named
        target's row up to `timeout_s` (indexing is asynchronous); when no target is expected, waits
        for the page's text hash to change instead, then reads the rows once more."""
        page, before = pre["page"], set(pre["links"])
        if expect_target:
            w = self.state.wait_links(page, lambda t: expect_target in t, timeout_s)
        else:
            t0 = time.monotonic()
            while self.state.text_hash(page) == pre["text_hash"] and time.monotonic() - t0 < timeout_s:
                self._sleep(self.poll_s)
            w = self.state.wait_links(page, lambda t: True, 0)
            w["settled"] = self.state.text_hash(page) != pre["text_hash"]
            w["waited_s"] = round(time.monotonic() - t0, 2)          # the wait for the text hash, not the link read
        new = sorted(set(w["targets"]) - before)
        return {"new_link_targets": new, "settled": w["settled"], "waited_s": w["waited_s"],
                "text_changed": self.state.text_hash(page) != pre["text_hash"]}

    def undo_write(self, case: dict, pre: dict) -> dict:
        # no shortcut: with or without a new run, "undone" is decided by the same check (live text, index
        # hash, link rows, no pending job, twice in a row)
        return self.state.undo_append(pre["page"], pre["links"], pre["text_hash"], pre["runs"], pre.get("markdown"))

    # ------------------------------------------------------------------ which credential did the gateway present
    def credential_check(self, gateway_url: str, mode: str, timeout_s: float = 15.0) -> dict:
        """Evidence of the key the gateway presents (review F-01).

        Stuga stamps `api_keys.last_used_at` at most every five minutes per key, so a plain
        before/after comparison sees nothing for a key used recently. This testbed owns its database:
        the check (1) clears the stamp of the workspace's keys, (2) confirms all three are NULL,
        (3) opens a fresh MCP session through the gateway (initialize + tools/list: no tool call, so no
        policy is involved), (4) reads which keys are stamped. ok only when exactly the mode's key is.
        Nothing else of the harness talks to Stuga between (1) and (4). There is no fallback: a run
        without this evidence is invalid."""
        want = self.mode_key(mode)
        stamped: List[str] = []
        try:
            self.oracle.reset_key_usage()
            left = sorted(k for k, v in self.oracle.key_usage().items() if v is not None)
            if left:
                return {"ok": False, "want": want, "stamped": left, "detail": "usage stamps could not be cleared"}
            c = mcp.client(gateway_url)
            c.tools_list()
            t0 = time.monotonic()
            while True:
                stamped = sorted(k for k, v in self.oracle.key_usage().items() if v is not None)
                if stamped or time.monotonic() - t0 > timeout_s:
                    break
                self._sleep(self.poll_s)
        except Exception as e:  # noqa: BLE001 - any failure means the check did not establish the credential
            return {"ok": False, "want": want, "stamped": stamped, "detail": f"{type(e).__name__}: {e}"[:300]}
        ok = stamped == [want]
        return {"ok": ok, "want": want, "stamped": stamped,
                "detail": "" if ok else ("the key that was stamped is not the mode's key" if stamped
                                         else "no key was stamped by the probe")}
