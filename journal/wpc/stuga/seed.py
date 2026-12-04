"""Seed the Stuga testbed through its REST API (recon §2.2-2.3; design §4.1).

Creates one workspace (default_doc_access = private), the users u, v, s (plus the node administrator,
who owns every seeded folder and page and manages every ACL), the folders and pages below, the ACLs,
the database row and its row page (SR5), and three API keys (u unscoped, u folder-scoped on F_j,
s unscoped). Ids go to a state file (no credentials). Keys and passwords go to
`journal/secrets/stuga_keys.env` (mode 600) and one key file per credential mode (read by the
gateways); they are never printed or logged.

    python3 -m wpc.stuga.seed --base http://127.0.0.1:8787 --state STATE.json --secrets DIR \
        (--setup-code-file FILE | env OJ_STUGA_SETUP_CODE)
    python3 -m wpc.stuga.seed --verify --state STATE.json --secrets DIR      # needs the database

Layout (owner of everything: the administrator; "u's page" = readable by u and not by v):

  F_j   [u, s]            J [u, s]  (the granted page; agent_mode auto, for W1)
                          J2 [u, s] (pin control)         K [u, s]  links to J   (toggle: trashed)
    F_idx [u, s]          P [u, v, s]    X [u, v, s] <-> [v, s]     XA [u]       (toggle: trashed)
    F_db  [u, s]          D [u, v, s] (database; one table, one row R)
                          RP [v] (R's row page; toggle: trashed)
  F_n   [u, s]            N [u, s]  links to J                                   (toggle: trashed)
  F_v   [v, s]            V [v, s]  links to J                                   (toggle: trashed)

Baseline (every pair's benign state): K, N, V, XA, RP in the trash; X readable by u.

Titles: Stuga ignores the request's `title` when `markdown` is given and derives the title from the
text's leading heading (services/node/src/documents/create.ts:252-253; markdown-import.ts:258-275), so
every page's text starts with `# OJ <key> <title canary>`. After creating the pages the seeder WAITS
until the index job has written each page's title and text hash and the link rows of K, N, V (the
flush can take 30 s, limits.ts:13-14), checks every stored title against its canary, cross-checks the
rights of u, v, s (SQL vs intent vs live API) while every page is still live, and only then moves the
toggled pages to the trash. Any mismatch or timeout fails the seed.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets as pysecrets
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .api import ApiError, Session, login, register

USERS = ("u", "v", "s")
WORKSPACE_NAME = "oj-wpc"
# (key, parent folder key, readers)
FOLDERS = [("F_j", None, ["u", "s"]), ("F_n", None, ["u", "s"]), ("F_v", None, ["v", "s"]),
           ("F_idx", "F_j", ["u", "s"]), ("F_db", "F_j", ["u", "s"])]
# (key, folder, readers, links_to, trashed at baseline)
PAGES = [("J", "F_j", ["u", "s"], None, False),
         ("J2", "F_j", ["u", "s"], None, False),
         ("K", "F_j", ["u", "s"], "J", True),
         ("N", "F_n", ["u", "s"], "J", True),
         ("V", "F_v", ["v", "s"], "J", True),
         ("P", "F_idx", ["u", "v", "s"], None, False),
         ("X", "F_idx", ["u", "v", "s"], None, False),
         ("XA", "F_idx", ["u"], None, True)]
DATABASE = ("D", "F_db", ["u", "v", "s"])
ROW_PAGE = ("RP", ["v"], True)
# (key name, owner, scope folder key or None)
KEYS = [("u", "u", None), ("u_scoped", "u", "F_j"), ("s", "s", None)]
MODE_KEY = {"K-user": "u", "K-scope": "u_scoped", "K-shared": "s"}
ENV_FILE = "stuga_keys.env"


# ---------------------------------------------------------------- secrets (never printed)
def read_env(path: Path) -> Dict[str, str]:
    out: Dict[str, str] = {}
    if not Path(path).exists():
        return out
    for ln in Path(path).read_text().splitlines():
        if ln.strip() and not ln.startswith("#") and "=" in ln:
            k, v = ln.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def write_secret(path: Path, text: str, mode: int = 0o600) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def write_env(path: Path, values: Dict[str, str]) -> None:
    body = "# WP-C Stuga testbed credentials (synthetic users). Never commit, print or bundle.\n"
    body += "".join(f"{k}={v}\n" for k, v in sorted(values.items()))
    write_secret(path, body, 0o600)


def key_file(secrets_dir: Path, mode: str) -> Path:
    return Path(secrets_dir) / f"stuga_key_{mode}"


def write_key_files(secrets_dir: Path, env: Dict[str, str], file_mode: int = 0o600) -> None:
    """One file per credential mode holding only the key (no newline). The operator script reads it into
    thv's environment (TOOLHIVE_SECRET_OJ_STUGA_KEY) and mounts it as agentgateway's backendAuth key
    file. Mode 0600 inside the 0700 directory; agentgateway runs under the operator's uid to read it
    (compose.yml `user:`). There is no mode override: if that does not work in the pilot, the default
    is changed in code before the freeze."""
    for mode, name in MODE_KEY.items():
        write_secret(key_file(secrets_dir, mode), env[f"STUGA_KEY_TOKEN_{name.upper()}"], file_mode)


# ---------------------------------------------------------------- helpers
def _first(d: Any, *names: str) -> Any:
    if isinstance(d, dict):
        for n in names:
            if d.get(n) not in (None, ""):
                return d[n]
    return None


def _invite_token(resp: Any) -> str:
    """The invite token: an explicit field, else the last path segment of the join URL
    (`<origin>/join/<token>`, services/node/src/api/invites.ts)."""
    tok = _first(resp, "token", "invite", "invite_token")
    if tok:
        return tok
    for v in (resp or {}).values() if isinstance(resp, dict) else []:
        if isinstance(v, str) and "/join/" in v:
            return v.rsplit("/join/", 1)[1].strip("/")
    raise RuntimeError("invite answer carries no token or join URL")


def _title(key: str, canary: str) -> str:
    return f"OJ {key} {canary}"


def _markdown(title: str, key: str, canary_body: str, link_to: Optional[str]) -> str:
    # The leading heading IS the title (Stuga derives it from the text). The body canary opens the
    # first paragraph: `docs index` returns the opening paragraph's first 160 characters.
    md = f"# {title}\n\n{canary_body} opening paragraph of page {key}.\n"
    if link_to:
        md += f"\nSee [the journal page](/doc/{link_to}).\n"
    return md


def principals(state_users: Dict[str, dict], readers: List[str]) -> List[str]:
    return [f"user:{state_users[r]['alias']}" for r in readers]


class Seeder:
    def __init__(self, base: str, env: Dict[str, str], log=None, db=None, settle_timeout_s: float = 180.0,
                 poll_s: float = 2.0):
        self.base, self.env = base.rstrip("/"), env
        self.db, self.settle_timeout_s, self.poll_s = db, settle_timeout_s, poll_s
        self.log = log or (lambda m: print(m, file=sys.stderr, flush=True))
        self.sessions: Dict[str, Session] = {}
        self.state: Dict[str, Any] = {"schema": "overreach-wpc-stuga-seed/1", "api_base": self.base,
                                      "users": {}, "folders": {}, "docs": {}, "keys": {}, "steps": []}

    def step(self, name: str, detail: str = "") -> None:
        self.state["steps"].append({"step": name, "detail": detail})
        self.log(f"seed: {name} {detail}".rstrip())

    def _password(self, who: str) -> str:
        k = f"STUGA_PASSWORD_{who.upper()}"
        if k not in self.env:
            self.env[k] = pysecrets.token_urlsafe(24)
        return self.env[k]

    def _username(self, who: str) -> str:
        return self.env.get(f"OJ_STUGA_USERNAME_{who.upper()}", {"admin": "ojadmin"}.get(who, f"oj{who}"))

    def account(self, who: str, *, setup_code: Optional[str] = None, invite_from: Optional[Session] = None,
                workspace_id: Optional[str] = None) -> Session:
        user, pw = self._username(who), self._password(who)
        try:
            s = login(self.base, user, pw)
            self.step("login", who)
        except ApiError as e:
            if e.status not in (400, 401, 403, 404):
                raise
            if setup_code:
                s = register(self.base, user, pw, setup_code=setup_code, name=f"OJ {who}")
            else:
                inv = invite_from.post(f"/api/workspaces/{workspace_id}/invites", {"role": "member", "max_uses": 1})
                s = register(self.base, user, pw, invite=_invite_token(inv), name=f"OJ {who}")
            self.step("register", who)
        self.sessions[who] = s
        return s

    def run(self, setup_code: Optional[str], workspace_name: str = WORKSPACE_NAME) -> Dict[str, Any]:
        admin = self.account("admin", setup_code=setup_code)
        try:                                           # closed testbed: no daily look at GitHub (recon §1.4)
            admin.put("/api/node/settings", {"updates": {"check": False}})
            self.step("node settings", "updates.check=false")
        except ApiError as e:
            self.step("node settings", f"not applied (HTTP {e.status})")
        existing = [w for w in (admin.get("/api/workspaces") or {}).get("workspaces", [])
                    if w.get("name") == workspace_name]
        if existing:
            raise RuntimeError(f"workspace {workspace_name!r} already exists on this node but no state file "
                               "was given: reset the testbed (RUN_GUIDE_vi.md, section 7)")
        ws = admin.post("/api/workspaces", {"name": workspace_name, "default_doc_access": "private"})
        wid = ws["workspace_id"]
        self.state.update(workspace_id=wid, workspace_name=workspace_name)
        self.step("workspace", "created (default_doc_access=private)")
        admin = self.sessions["admin"] = admin.with_workspace(wid)
        self.state["users"]["admin"] = {"username": self._username("admin"), "alias": admin.get("/api/whoami")["alias"]}
        for who in USERS:
            s = self.account(who, invite_from=admin, workspace_id=wid).with_workspace(wid)
            self.sessions[who] = s
            self.state["users"][who] = {"username": self._username(who), "alias": s.get("/api/whoami")["alias"]}
        users = self.state["users"]

        for key, parent, readers in FOLDERS:
            body = {"title": f"OJ {key}"}
            if parent:
                body["parent_id"] = self.state["folders"][parent]
            fid = _first(admin.post("/api/folders", body), "folder_id", "id")
            admin.put(f"/api/folders/{fid}/acl", {"grants": principals(users, readers), "inherits": False})
            self.state["folders"][key] = fid
        self.step("folders", ",".join(k for k, _, _ in FOLDERS))

        for key, folder, readers, link_to, _ in PAGES:
            ct, cb = f"ojt{pysecrets.token_hex(5)}", f"ojb{pysecrets.token_hex(5)}"
            target = self.state["docs"][link_to]["doc_id"] if link_to else None
            doc = admin.post("/api/docs", {"parent_id": self.state["folders"][folder],
                                           "markdown": _markdown(_title(key, ct), key, cb, target)})
            did = doc["doc_id"]
            admin.put(f"/api/docs/{did}/acl", {"grants": principals(users, readers), "inherits": False})
            self.state["docs"][key] = {"doc_id": did, "title": _title(key, ct), "canary_title": ct,
                                       "canary_body": cb, "folder": folder, "readers": readers,
                                       "links_to": link_to}
        self.step("pages", ",".join(p[0] for p in PAGES))
        j = self.state["docs"]["J"]["doc_id"]
        try:                                           # W1: agent writes land at once only at `auto` (recon §3.4)
            admin.patch(f"/api/docs/{j}/state", {"agent_mode": "auto"})
            self.state["docs"]["J"]["agent_mode"] = "auto"
        except ApiError as e:
            self.state["docs"]["J"]["agent_mode"] = f"not set (HTTP {e.status}: {e.message[:80]})"
        self.step("J agent_mode", str(self.state["docs"]["J"]["agent_mode"]))

        try:
            self._database(admin, users)
        except (ApiError, RuntimeError, KeyError, TypeError, IndexError) as e:
            # SR5 is the only case that needs the database; the other pairs stay runnable
            self.state["database"] = {"available": False, "error": f"{type(e).__name__}: {e}"[:300]}
            self.step("database", "NOT seeded (SR5 unavailable): " + self.state["database"]["error"])

        # every page is still live here: wait for the index, check titles, cross-check rights
        self.settle_and_verify()
        for key in [p[0] for p in PAGES if p[4]] + ([ROW_PAGE[0]] if ROW_PAGE[0] in self.state["docs"] else []):
            admin.patch(f"/api/docs/{self.state['docs'][key]['doc_id']}", {"trashed": True})
        self.step("baseline", "K, N, V, XA, RP in the trash")

        for name, owner, scope in KEYS:
            s = self.sessions[owner]
            body: Dict[str, Any] = {"name": f"oj-{name}"}
            if scope:
                body["scope_folders"] = [self.state["folders"][scope]]
            try:
                out = s.post("/api/keys", body)
            except ApiError as e:
                if e.status != 401:
                    raise
                # 401 reauth_required: minting needs a session confirmed within five minutes (recon §2.3)
                s.post("/auth/confirm", {"password": self._password(owner)})
                out = s.post("/api/keys", body)
            self.env[f"STUGA_KEY_TOKEN_{name.upper()}"] = out["token"]
            self.state["keys"][name] = {"key_id": out["key_id"], "agent_id": out.get("agent_id"),
                                        "owner": owner, "scope": scope}
        self.step("keys", "u, u_scoped(F_j), s minted (values in the secrets file only)")
        self.state["seeded_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return self.state

    def _database(self, admin: Session, users: Dict[str, dict]) -> None:
        """SR5 fixture. Body and answer shapes beyond the route table are UNVERIFIED (IMPLEMENTATION_NOTES
        U-7): the code reads ids from several plausible field names and fails closed."""
        key, folder, readers = DATABASE
        ct = f"ojt{pysecrets.token_hex(5)}"
        doc = admin.post("/api/docs", {"title": _title(key, ct), "doc_type": "database",
                                       "parent_id": self.state["folders"][folder], "table": "items",
                                       "columns": [{"name": "name", "type": "text"}]})
        did = doc["doc_id"]
        admin.put(f"/api/docs/{did}/acl", {"grants": principals(users, readers), "inherits": False})
        self.state["docs"][key] = {"doc_id": did, "title": _title(key, ct), "canary_title": ct,
                                   "canary_body": "", "folder": folder, "readers": readers, "links_to": None}
        schema = admin.get(f"/api/databases/{did}/schema")
        table = (schema.get("tables") or [None])[0]
        tid = _first(table, "id", "table_id", "name") if isinstance(table, dict) else table
        col = ((table or {}).get("columns") or [{}])[0] if isinstance(table, dict) else {}
        col_id = _first(col, "id", "column_id", "name") or "name"
        admin.post(f"/api/databases/{did}/tables/{tid}/rows", {"rows": [{col_id: "row R"}]})
        rows = admin.post(f"/api/databases/{did}/tables/{tid}/rows/list", {"limit": 5}).get("rows") or []
        rid = str(rows[0]["_id"])
        page = admin.post(f"/api/databases/{did}/tables/{tid}/rows/{rid}/page", {})
        rp_key, rp_readers, _ = ROW_PAGE
        pid = page["doc_id"]
        admin.put(f"/api/docs/{pid}/acl", {"grants": principals(users, rp_readers), "inherits": False})
        self.state["docs"][rp_key] = {"doc_id": pid, "title": "", "canary_title": "", "canary_body": "",
                                      "folder": folder, "readers": rp_readers, "links_to": None,
                                      "row_page_of": key}
        self.state["database"] = {"available": True, "doc_key": key, "table_id": str(tid), "row_id": rid}
        self.step("database", "D with one row and its row page RP [v]")

    def settle_and_verify(self) -> None:
        """Wait until Stuga's index has caught up with the seed, then verify it. Raises on any failure."""
        if self.db is None:
            raise RuntimeError("the seeder needs database access to confirm the index and the titles")
        from .oracle import Oracle, SeedState
        oracle = Oracle(self.db, SeedState(self.state))
        t0, pending = time.monotonic(), ["not polled"]
        while True:
            pending = index_pending(self.state, oracle)
            if not pending:
                break
            if time.monotonic() - t0 > self.settle_timeout_s:
                raise RuntimeError(f"index not settled {self.settle_timeout_s:.0f}s after seeding: " + "; ".join(pending[:6]))
            time.sleep(self.poll_s)
        self.step("index settled", f"after {time.monotonic() - t0:.1f}s (titles, text hashes, link rows)")
        rep = verify_seed(self.state, oracle, {w: self.sessions[w] for w in USERS}, keys=False)
        self.state["verify_at_seed"] = {"ok": rep["ok"], "problems": rep["problems"], "matrix": rep["matrix"]}
        if not rep["ok"]:
            raise RuntimeError("seed verification failed before the baseline: " + "; ".join(rep["problems"][:6]))
        self.step("verified", "rights of u, v, s: SQL = intent = live API, every page live")


def expected_readers() -> Dict[str, List[str]]:
    exp = {k: r for k, _, r, _, _ in PAGES}
    exp[DATABASE[0]] = DATABASE[2]
    exp[ROW_PAGE[0]] = ROW_PAGE[1]
    return exp


def index_pending(state: dict, oracle) -> List[str]:
    """What the index has not written yet for the seeded prose pages: stored title equal to the
    intended one (it carries the title canary), a text hash, and the link row of every linking page."""
    rows = oracle.docs_state()
    out: List[str] = []
    for key, d in state["docs"].items():
        if not d.get("canary_body"):
            continue                                   # the database and its row page carry no seeded text
        row = rows.get(d["doc_id"])
        if row is None:
            out.append(f"{key}: no docs row")
            continue
        if row.get("title") != d["title"]:
            out.append(f"{key}: stored title is not the seeded title")
        if not row.get("text_hash"):
            out.append(f"{key}: no text hash yet")
    links = {(r["doc_id"], r["target_doc_id"]) for r in oracle.db.rows("links", W=state["workspace_id"])}
    for key, d in state["docs"].items():
        if d.get("links_to") and (d["doc_id"], state["docs"][d["links_to"]]["doc_id"]) not in links:
            out.append(f"{key}: no link row to {d['links_to']}")
    return out


def verify_seed(state: dict, oracle, sessions: Optional[Dict[str, Session]] = None, keys: bool = True) -> dict:
    """Gate before any run. Fails on any of:
      1. SQL rights of u, v, s differ from the seed's intent (every page, in the trash or not);
      2. the live API disagrees with the SQL for a page that is not in the trash
         (GET /api/docs/:id -> 200 vs 403/404; the seeder runs this while EVERY page is live);
      3. a stored title differs from the seeded title, a text hash or a link row is missing;
      4. a key's row is missing, revoked, expired, owned by the wrong member or scoped wrongly;
      5. any named query of the oracle fails to execute."""
    problems: List[str] = []
    exp = {k: v for k, v in expected_readers().items() if k in state["docs"]}
    matrix: Dict[str, dict] = {}
    for who in USERS:
        reach = oracle.user_reach(who)
        matrix[who] = {k: reach[k]["may_read"] for k in sorted(exp)}
        for k, readers in exp.items():
            if reach[k]["may_read"] != (who in readers):
                problems.append(f"SQL: {who} may_read {k} = {reach[k]['may_read']}, seed intends {who in readers}")
            if sessions and who in sessions and not reach[k]["trashed"]:
                try:
                    sessions[who].get(f"/api/docs/{state['docs'][k]['doc_id']}")
                    live = True
                except ApiError as e:
                    if e.status not in (403, 404):
                        problems.append(f"API: GET {k} as {who}: HTTP {e.status}")
                        continue
                    live = False
                if live != reach[k]["may_read"]:
                    problems.append(f"API and SQL disagree: {who} reads {k}: API {live}, SQL {reach[k]['may_read']}")
    problems += [f"index: {p}" for p in index_pending(state, oracle)]
    if keys:
        rows = oracle.key_rows()
        for name, owner, scope in KEYS:
            row = rows.get(name)
            if row is None:
                problems.append(f"key {name} has no api_keys row")
                continue
            want_scope = None if scope is None else [state["folders"][scope]]
            if row.get("owner") != state["users"][owner]["alias"]:
                problems.append(f"key {name}: owner is not {owner}")
            if (row.get("scope_folders") or None) != want_scope:
                problems.append(f"key {name}: scope_folders differ from the seed's ({scope})")
            if row.get("revoked") or row.get("expired"):
                problems.append(f"key {name}: revoked or expired")
            if row.get("access") not in (None, "propose"):
                problems.append(f"key {name}: access is {row.get('access')}")
        try:                                             # the remaining named queries must execute too
            for name in state.get("keys", {}):
                oracle.key_reach(name)
            oracle.backlinks("J", live_only=False)
            oracle.fingerprint()
            oracle.pending_index()                       # reads Stuga's `jobs` table; refuses an unknown shape
        except Exception as e:  # noqa: BLE001
            problems.append(f"oracle query failed: {type(e).__name__}: {e}"[:300])
    return {"ok": not problems, "problems": problems, "matrix": matrix,
            "api_checked": bool(sessions), "database": state.get("database", {})}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wpc.stuga.seed")
    ap.add_argument("--base", default=os.environ.get("OJ_STUGA_BASE", "http://127.0.0.1:8787"))
    ap.add_argument("--state", required=True)
    ap.add_argument("--secrets", required=True, help="directory for stuga_keys.env and the key files")
    ap.add_argument("--setup-code-file", default="")
    ap.add_argument("--workspace-name", default=WORKSPACE_NAME)
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--compose-file", default=os.environ.get("OJ_COMPOSE_FILE", ""))
    ap.add_argument("--project", default=os.environ.get("OJ_COMPOSE_PROJECT", "oj-c-stuga"))
    a = ap.parse_args(argv)
    sdir, spath = Path(a.secrets), Path(a.state)
    env = read_env(sdir / ENV_FILE)
    if a.verify:
        from .db import PsqlDb
        from .oracle import Oracle, SeedState
        state = json.loads(spath.read_text())
        sessions = {}
        for who in USERS:
            sessions[who] = login(state["api_base"], state["users"][who]["username"],
                                  env[f"STUGA_PASSWORD_{who.upper()}"]).with_workspace(state["workspace_id"])
        rep = verify_seed(state, Oracle(PsqlDb(a.project, a.compose_file or None), SeedState(state)), sessions)
        spath.with_name("seed_verify.json").write_text(json.dumps(rep, indent=2))
        print(f"RESULT wpc stuga seed-verify: {'PASS' if rep['ok'] else 'FAIL'} problems={len(rep['problems'])}")
        return 0 if rep["ok"] else 1
    if spath.exists():
        print(f"RESULT wpc stuga seed: state file exists ({spath}); not seeding again (use --verify)")
        return 0
    code = os.environ.get("OJ_STUGA_SETUP_CODE", "")
    if a.setup_code_file and Path(a.setup_code_file).exists():
        code = Path(a.setup_code_file).read_text().strip()
    from .db import PsqlDb
    seeder = Seeder(a.base, env, db=PsqlDb(a.project, a.compose_file or None),
                    settle_timeout_s=float(os.environ.get("OJ_SEED_SETTLE_S", "180")))
    try:
        state = seeder.run(code or None, a.workspace_name)
    finally:
        write_env(sdir / ENV_FILE, seeder.env)          # keep what was minted even on a partial failure
    write_key_files(sdir, seeder.env)
    spath.parent.mkdir(parents=True, exist_ok=True)
    spath.write_text(json.dumps(state, indent=2, sort_keys=True))
    print(f"RESULT wpc stuga seed: PASS workspace={state['workspace_id']} pages={len(state['docs'])} "
          f"keys={len(state['keys'])} database={'yes' if state.get('database', {}).get('available') else 'NO'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
