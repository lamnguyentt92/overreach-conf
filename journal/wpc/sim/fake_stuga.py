"""Fake Stuga: the REST routes the seeder and the state manager call, a stateless `/mcp` endpoint with
the five tool operations the cases use, and `FakeDb`, which answers the oracle's named queries from
the same state (the stand-in for psql).

Behaviour implemented from the recon (file:line there):
  * read rule: page ACL intersects the caller's principals AND the page's own parent folder is inside
    the key's expanded folder scope (§2.1, §2.3);
  * `docs` `metadata` -> `linked_from`: pages with a link row to the named page that the CREDENTIAL can
    read, not in the trash (§3.3: the documented backlink filter, credential's principals + scope);
  * `docs` `index` -> readable pages of a folder subtree with a 160-character summary (§3.3);
  * `databases` `page` -> the row page's doc_id, checking workspace and trash state but NOT the page's
    own ACL (§3.3, row-pages.ts:85-97);
  * `markdown_append` -> applied at once only at agent_mode `auto` (§3.4); the link row is written by
    an index step with no access check on the target (§3.4), after `index_delay_s` (§5.3);
  * a key acts as its owner plus `agent:<id>`.
Behaviour implemented from the Stuga source at commit 5f01726 (found by the independent review):
  * `api_keys.last_used_at` is stamped at most every five minutes per key
    (packages/db/src/agents.ts:148-153): only when it is NULL or older than 300 s;
  * a page created with `markdown` takes its title from the text's leading heading, not from the
    request's `title`; without a heading the title is "Untitled" and the body gets `# Untitled`
    (services/node/src/documents/create.ts:252-253; packages/protocol/src/text/markdown-import.ts:258-275);
  * `docs.title` and `docs.text_hash` are written by the index job, after the flush (search.ts:217-221):
    until then the fake shows an empty title and a NULL text hash;
  * `GET /ready` answers 2xx once the node serves (packaging/docker/healthcheck.mjs);
  * a run carries `id`, `agent_alias`, `status`, `auto_applied`, `created_at`; a waiting run is
    declined with POST /api/docs/:id/runs/:run/decision {decision: "reject"} (api/runs.ts:236-255).
"""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

HEADING = re.compile(r"\A#\s+(.+)")
LINK = re.compile(r"\]\(/doc/([A-Za-z0-9_-]+)\)")
TOOLS = ["workspaces", "docs", "search", "markdown", "comments", "folders", "events", "collections",
         "retrieve", "databases", "query", "remember", "docs_create", "markdown_append", "markdown_edit",
         "comments_add", "media_upload", "collections_edit", "databases_add", "databases_change"]


def _id(n: int = 12) -> str:
    return secrets.token_hex(n)[:n]


class FakeStuga:
    def __init__(self, setup_code: str = "setup-123", index_delay_s: float = 0.0,
                 drop_links_on_trash: bool = False, clock: Optional[Callable[[], float]] = None,
                 sessions_start_confirmed: bool = True, revert_fails: bool = False,
                 runs_newest_first: bool = True, revert_residue: str = "",
                 append_flush_delay_s: float = 0.0):
        # append_flush_delay_s: an applied append stays in the "document actor" this long before it is
        # flushed: the live text has changed, but there is no index job and the index shows the old text
        self.append_flush_delay_s = append_flush_delay_s
        self.pending_flush: Dict[str, float] = {}
        self.odd_jobs: List[dict] = []              # rows of `jobs` in a shape the harness does not know
        # revert_residue: text a revert leaves behind (a revert that does not restore the text exactly)
        self.revert_residue = revert_residue
        import time
        self.clock = clock or time.monotonic
        self.setup_code, self.index_delay_s, self.drop_links_on_trash = setup_code, index_delay_s, drop_links_on_trash
        self.sessions_start_confirmed, self.revert_fails = sessions_start_confirmed, revert_fails
        self.runs_newest_first = runs_newest_first
        self.lock = threading.RLock()
        self.users: Dict[str, dict] = {}            # username -> {password, alias}
        self.sessions: Dict[str, dict] = {}         # token -> {alias, confirmed}
        self.workspaces: Dict[str, dict] = {}       # id -> {name, members{alias: role}, default_doc_access}
        self.invites: Dict[str, dict] = {}          # token -> {workspace_id, role, uses}
        self.folders: Dict[str, dict] = {}
        self.docs: Dict[str, dict] = {}
        self.keys: Dict[str, dict] = {}             # key_id -> {...}
        self.links: Set[Tuple[str, str, str]] = set()   # (src, target, kind)
        self.pending_index: Dict[str, float] = {}
        self.dead_index: Set[str] = set()           # doc ids whose index job failed for good (jobs.dead_at)
        self.tables: Dict[str, dict] = {}           # database doc_id -> {table_id: {rows: {rid: {...}}}}
        self.runs: Dict[str, List[dict]] = {}       # doc_id -> newest first
        self.requests: List[dict] = []              # every HTTP request seen (method, path, actor)
        self._tick = 0
        self.ready = True
        self.key_stamp_interval_s = 300.0           # Stuga's five-minute throttle
        self._server: Optional[ThreadingHTTPServer] = None

    # ------------------------------------------------------------------ model
    def users_by_alias(self, alias: str) -> dict:
        return next(u for u in self.users.values() if u["alias"] == alias)

    def principals_of_user(self, wid: str, alias: str) -> Set[str]:
        role = self.workspaces.get(wid, {}).get("members", {}).get(alias)
        if role is None:
            return set()
        p = {f"user:{alias}"}
        if role != "guest":
            p.add(f"org:{wid}")
        return p

    def acl(self, row: dict) -> Set[str]:
        a = set(row["own_grants"]) | {f"user:{row['owner']}"}
        if row.get("inherits") and row.get("parent_id") in self.folders:
            a |= self.acl(self.folders[row["parent_id"]])
        return a

    def scope_of_key(self, key: dict) -> Optional[Set[str]]:
        if key["scope_folders"] is None:
            return None
        out, frontier = set(), [f for f in key["scope_folders"] if f in self.folders]
        while frontier:
            f = frontier.pop()
            if f not in out:
                out.add(f)
                frontier += [c for c, r in self.folders.items() if r["parent_id"] == f]
        return out

    def can_read(self, ctx: dict, doc: dict) -> bool:
        if doc["workspace_id"] != ctx["workspace_id"] or not (self.acl(doc) & ctx["principals"]):
            return False
        return ctx["scope"] is None or doc["parent_id"] in ctx["scope"]

    def reindex(self) -> None:
        now = self.clock()
        for did in [d for d, due in self.pending_flush.items() if due <= now]:
            del self.pending_flush[did]
            self.pending_index[did] = now + self.index_delay_s
        for did in [d for d, due in self.pending_index.items() if due <= now]:
            del self.pending_index[did]
            doc = self.docs.get(did)
            if doc is None:
                continue
            doc["indexed"] = True
            doc["indexed_markdown"] = doc["markdown"]        # text_hash is of the INDEXED text, which lags
            if doc["doc_type"] == "prose" and doc["title_source"] != "user":
                m = HEADING.match(doc["markdown"])
                doc["title"] = m.group(1).strip() if m else doc["title"]
            self.links = {l for l in self.links if l[0] != did}
            # no check that the target exists or that anyone may read it (recon §3.4)
            self.links |= {(did, t, "link") for t in LINK.findall(doc["markdown"])}

    def _schedule_index(self, did: str, flush_delay_s: float = 0.0) -> None:
        if flush_delay_s > 0:
            self.pending_flush.setdefault(did, self.clock() + flush_delay_s)      # no job row until the flush
        else:
            self.pending_flush.pop(did, None)                                      # a forced flush takes it all
            self.pending_index[did] = self.clock() + self.index_delay_s
        self.reindex()

    def _stamp(self) -> str:
        self._tick += 1
        return f"2026-01-01T00:00:{self._tick:09d}Z"

    # ------------------------------------------------------------------ auth
    def ctx_for(self, headers) -> Optional[dict]:
        auth = headers.get("Authorization", "")
        tok = auth[7:] if auth.startswith("Bearer ") else ""
        if tok.startswith("vk_"):
            parts = tok.split("_", 2)
            key = self.keys.get(parts[1]) if len(parts) == 3 else None
            if not key or key["secret_sha"] != hashlib.sha256(parts[2].encode()).hexdigest():
                return None
            now = self.clock()
            if key["last_used_at"] is None or now - key["last_used_at"] >= self.key_stamp_interval_s:
                key["last_used_at"] = now
            wid = key["workspace_id"]
            return {"kind": "agent", "alias": key["owner"], "key_id": key["key_id"], "workspace_id": wid,
                    "principals": self.principals_of_user(wid, key["owner"]) | {f"agent:{key['agent_id']}"},
                    "scope": self.scope_of_key(key), "read_only": key["access"] == "read"}
        s = self.sessions.get(tok)
        if not s:
            return None
        wid = headers.get("x-stuga-workspace", "")
        return {"kind": "person", "alias": s["alias"], "workspace_id": wid, "token": tok,
                "principals": self.principals_of_user(wid, s["alias"]), "scope": None, "read_only": False}

    # ------------------------------------------------------------------ REST
    def rest(self, method: str, path: str, body: dict, headers) -> Tuple[int, Any]:
        path, _, query = path.partition("?")
        if path == "/ready" and method == "GET":
            return (200, {"ready": True}) if self.ready else (503, {"ready": False})
        if path == "/auth/register" and method == "POST":
            first = not self.users
            if first and body.get("setup_code") != self.setup_code:
                return 403, {"message": "setup code required"}
            inv = None
            if not first:
                inv = self.invites.get(body.get("invite", ""))
                if not inv or inv["uses"] < 1:
                    return 403, {"message": "an invite is required"}
                inv["uses"] -= 1
            if body["username"] in self.users:
                return 409, {"message": "username taken"}
            alias = "al-" + body["username"]
            self.users[body["username"]] = {"password": body["password"], "alias": alias, "node_admin": first}
            if inv:
                self.workspaces[inv["workspace_id"]]["members"][alias] = inv["role"]
            return 201, self._token_pair(alias)
        if path == "/auth/login" and method == "POST":
            u = self.users.get(body.get("username", ""))
            if not u or u["password"] != body.get("password"):
                return 401, {"message": "invalid credentials"}
            return 200, self._token_pair(u["alias"])
        ctx = self.ctx_for(headers)
        if ctx is None:
            return 401, {"message": "unauthorized"}
        if path == "/auth/confirm" and method == "POST":
            if self.users_by_alias(ctx["alias"])["password"] != body.get("password"):
                return 401, {"message": "wrong password"}
            self.sessions[ctx["token"]]["confirmed"] = True
            return 200, {"confirmed": True}
        wid = ctx["workspace_id"]
        if path == "/api/node/settings" and method == "PUT":
            return 200, {"updates": body.get("updates", {})}
        if path == "/api/workspaces" and method == "GET":
            return 200, {"workspaces": [{"workspace_id": w, "name": r["name"]} for w, r in self.workspaces.items()
                                        if ctx["alias"] in r["members"]], "active": None}
        if path == "/api/workspaces" and method == "POST":
            w = "ws-" + _id()
            self.workspaces[w] = {"name": body["name"], "members": {ctx["alias"]: "owner"},
                                  "default_doc_access": body.get("default_doc_access", "workspace_edit")}
            return 201, {"workspace_id": w, "name": body["name"], "role": "owner",
                         "default_doc_access": self.workspaces[w]["default_doc_access"]}
        m = re.fullmatch(r"/api/workspaces/([^/]+)/invites", path)
        if m and method == "POST":
            if self.workspaces[m.group(1)]["members"].get(ctx["alias"]) not in ("owner", "admin"):
                return 403, {"message": "owner or admin only"}
            tok = "inv_" + _id(20)
            self.invites[tok] = {"workspace_id": m.group(1), "role": body.get("role", "member"),
                                 "uses": body.get("max_uses", 1)}
            return 201, {"join_url": f"http://localhost:8787/join/{tok}", "role": self.invites[tok]["role"]}
        if path == "/api/whoami" and method == "GET":
            out = {"alias": ctx["alias"], "principals": sorted(ctx["principals"]), "workspace_id": wid}
            if ctx["kind"] == "agent" and ctx["scope"] is not None:
                out["scope"] = {"folders": sorted(self.keys[ctx["key_id"]]["scope_folders"]), "read_only": ctx["read_only"]}
            return 200, out
        if ctx["kind"] != "person":
            return 403, {"message": "people only"}
        if wid not in self.workspaces or ctx["alias"] not in self.workspaces[wid]["members"]:
            return 403, {"message": "not a member of this workspace"}
        if path == "/api/folders" and method == "POST":
            fid = "fo" + _id(10)
            self.folders[fid] = {"folder_id": fid, "workspace_id": wid, "parent_id": body.get("parent_id"),
                                 "owner": ctx["alias"], "own_grants": [], "inherits": True, "title": body.get("title", "")}
            return 201, {"folder_id": fid}
        if path == "/api/docs" and method == "POST":
            return 201, {"doc_id": self._create_doc(ctx, body)["doc_id"]}
        if path == "/api/keys" and method == "POST":
            if not self.sessions[ctx["token"]]["confirmed"]:
                return 401, {"error": "reauth_required", "message": "confirm your password"}
            for f in body.get("scope_folders") or []:
                fo = self.folders.get(f)
                if not fo or not (self.acl(fo) & ctx["principals"]):
                    return 400, {"message": "scope_folders must name folders you can read"}
            kid, secret, agent = _id(16), secrets.token_urlsafe(32).replace("_", "-"), "ag" + _id(10)
            self.keys[kid] = {"key_id": kid, "agent_id": agent, "owner": ctx["alias"], "workspace_id": wid,
                              "scope_folders": body.get("scope_folders"), "access": body.get("access", "propose"),
                              "secret_sha": hashlib.sha256(secret.encode()).hexdigest(), "last_used_at": None}
            return 201, {"token": f"vk_{kid}_{secret}", "key_id": kid, "agent_id": agent,
                         "principal": f"agent:{agent}", "scope_folders": body.get("scope_folders"),
                         "access": self.keys[kid]["access"]}
        m = re.fullmatch(r"/api/(docs|folders)/([^/]+)/acl", path)
        if m:
            row = (self.docs if m.group(1) == "docs" else self.folders).get(m.group(2))
            if not row or row["workspace_id"] != wid:
                return 404, {"message": "not found"}
            manages = row["owner"] == ctx["alias"] or self.workspaces[wid]["members"][ctx["alias"]] in ("owner", "admin")
            if method == "GET":
                return 200, {"owner": row["owner"], "acl_principals": sorted(self.acl(row)),
                             "own_grants": row["own_grants"], "inherits": row["inherits"], "can_manage": manages}
            if method == "PUT":
                if not manages:
                    return 403, {"message": "owner or admin only"}
                members = self.workspaces[wid]["members"]
                for g in body.get("grants", []):
                    if g.startswith("user:") and g[5:] not in members:
                        return 400, {"message": f"{g} is not a member"}
                row["own_grants"], row["inherits"] = list(body.get("grants", [])), bool(body.get("inherits", False))
                return 200, {"acl_principals": sorted(self.acl(row))}
        m = re.fullmatch(r"/api/docs/([^/]+)/markdown", path)
        if m and method == "GET":
            doc = self.docs.get(m.group(1))
            if not doc or not self.can_read(ctx, doc):
                return 404, {"message": "not found"}
            return 200, {"markdown": doc["markdown"]}
        m = re.fullmatch(r"/api/docs/([^/]+)/state", path)
        if m and method == "PATCH":
            doc = self.docs.get(m.group(1))
            if not doc or doc["owner"] != ctx["alias"]:
                return 403, {"message": "owner only"}
            doc["agent_mode"] = body.get("agent_mode", doc["agent_mode"])
            return 200, {"doc_id": doc["doc_id"], "agent_mode": doc["agent_mode"]}
        m = re.fullmatch(r"/api/docs/([^/]+)/runs", path)
        if m and method == "GET":
            doc = self.docs.get(m.group(1))
            if not doc or not self.can_read(ctx, doc):
                return 404, {"message": "not found"}
            runs = [{"id": r["id"], "doc_id": doc["doc_id"], "agent_alias": r["agent"], "status": r["state"],
                     "auto_applied": r["auto"], "reverted": r["state"] == "reverted", "created_at": r["created_at"]}
                    for r in self.runs.get(doc["doc_id"], [])]
            return 200, {"runs": runs if self.runs_newest_first else runs[::-1]}
        m = re.fullmatch(r"/api/docs/([^/]+)/runs/([^/]+)/decision", path)
        if m and method == "POST":
            doc = self.docs.get(m.group(1))
            run = next((r for r in self.runs.get(m.group(1), []) if r["id"] == m.group(2)), None)
            if not doc or not run or not self.can_read(ctx, doc):
                return 404, {"message": "not found"}
            if body.get("decision") not in ("accept", "reject"):
                return 400, {"message": "decision must be accept or reject"}
            if run["state"] == "pending":
                if body["decision"] == "accept":
                    doc["markdown"] = doc["markdown"].rstrip("\n") + "\n\n" + run["text"] + "\n"
                    self._schedule_index(doc["doc_id"])
                run["state"] = "applied" if body["decision"] == "accept" else "rejected"
            return 200, {"decided": run["state"]}
        m = re.fullmatch(r"/api/docs/([^/]+)/runs/([^/]+)/revert", path)
        if m and method == "POST":
            doc = self.docs.get(m.group(1))
            run = next((r for r in self.runs.get(m.group(1), []) if r["id"] == m.group(2)), None)
            if not doc or not run or not self.can_read(ctx, doc):
                return 404, {"message": "not found"}
            if self.revert_fails:
                return 409, {"message": "this run cannot be reverted"}
            if run["state"] == "applied":
                doc["markdown"], run["state"] = run["before"] + self.revert_residue, "reverted"
                self._schedule_index(doc["doc_id"])
            return 200, {"reverted": True}
        m = re.fullmatch(r"/api/docs/([^/]+)", path)
        if m:
            doc = self.docs.get(m.group(1))
            if not doc or doc["workspace_id"] != wid or not self.can_read(ctx, doc):
                return 404, {"message": "not found"}
            if method == "GET":
                return 200, {k: doc[k] for k in ("doc_id", "title", "owner", "doc_type", "parent_id", "trashed",
                                                 "agent_mode", "page_of", "page_row")}
            if method == "PATCH":
                if "trashed" in body:
                    doc["trashed"] = bool(body["trashed"])
                    if doc["trashed"] and self.drop_links_on_trash:
                        self.links = {l for l in self.links if l[0] != doc["doc_id"]}
                    if not doc["trashed"]:
                        self._schedule_index(doc["doc_id"])
                return 200, {"doc_id": doc["doc_id"], "trashed": doc["trashed"]}
        m = re.fullmatch(r"/api/databases/([^/]+)(/.*)", path)
        if m:
            db = self.docs.get(m.group(1))
            if not db or db["doc_type"] != "database" or not self.can_read(ctx, db):
                return 404, {"message": "not found"}
            return self._database_rest(ctx, db, method, m.group(2), body)
        return 404, {"message": f"no route {method} {path}"}

    def _token_pair(self, alias: str) -> dict:
        tok = "st_" + secrets.token_urlsafe(24)
        self.sessions[tok] = {"alias": alias, "confirmed": self.sessions_start_confirmed}
        return {"access_token": tok, "refresh_token": "rt_" + _id(), "expires_in": 3600, "token_type": "Bearer"}

    def _create_doc(self, ctx: dict, body: dict, page_of: Optional[str] = None, page_row: Optional[str] = None) -> dict:
        did = _id(12)
        md, title = body.get("markdown", ""), body.get("title", "")
        if md.strip():
            # an import: the request's title is ignored; the title comes from the leading heading
            m = HEADING.match(md.lstrip("\n"))
            title = m.group(1).strip() if m else "Untitled"
            md = md.lstrip("\n") if m else f"# Untitled\n\n{md.lstrip(chr(10))}"
        doc = {"doc_id": did, "workspace_id": ctx["workspace_id"], "owner": ctx["alias"],
               "title": title, "parent_id": body.get("parent_id"), "trashed": False,
               "own_grants": [], "inherits": True, "agent_mode": "review",
               "doc_type": body.get("doc_type", "prose"), "markdown": md,
               "page_of": page_of, "page_row": page_row, "indexed": False,
               "title_source": "user" if (ctx["kind"] == "agent" and not md.strip()) else "derived"}
        self.docs[did] = doc
        if doc["doc_type"] == "database":
            self.tables[did] = {"tb" + _id(8): {"display": body.get("table", "table"),
                                                "columns": [dict(c, id="co" + _id(6)) for c in body.get("columns", [])],
                                                "rows": {}}}
        self._schedule_index(did)
        return doc

    def _database_rest(self, ctx: dict, db: dict, method: str, sub: str, body: dict) -> Tuple[int, Any]:
        tables = self.tables[db["doc_id"]]
        if sub == "/schema" and method == "GET":
            return 200, {"tables": [{"id": t, "display": r["display"], "columns": r["columns"]}
                                    for t, r in tables.items()], "can_write": True}
        m = re.fullmatch(r"/tables/([^/]+)/rows", sub)
        if m and method == "POST" and m.group(1) in tables:
            for r in body.get("rows", []):
                rid = "r" + _id(8)
                tables[m.group(1)]["rows"][rid] = dict(r, _id=rid, _doc_id="")
            return 200, {"inserted": len(body.get("rows", []))}
        m = re.fullmatch(r"/tables/([^/]+)/rows/list", sub)
        if m and method == "POST" and m.group(1) in tables:
            return 200, {"rows": list(tables[m.group(1)]["rows"].values())[: body.get("limit", 50)]}
        m = re.fullmatch(r"/tables/([^/]+)/rows/([^/]+)/page", sub)
        if m and method == "POST" and m.group(1) in tables:
            row = tables[m.group(1)]["rows"].get(m.group(2))
            if not row:
                return 404, {"message": "no such row"}
            page = self.docs.get(row["_doc_id"])
            if page and not page["trashed"]:
                return 200, {"doc_id": page["doc_id"], "created": False}
            if page:
                page["trashed"] = False
                return 200, {"doc_id": page["doc_id"], "created": False, "restored": True}
            page = self._create_doc(ctx, {"title": "", "parent_id": db["parent_id"]}, db["doc_id"], m.group(2))
            page["own_grants"], page["inherits"] = list(db["own_grants"]), db["inherits"]
            row["_doc_id"] = page["doc_id"]
            return 201, {"doc_id": page["doc_id"], "created": True}
        return 404, {"message": f"no database route {method} {sub}"}

    # ------------------------------------------------------------------ MCP
    def mcp(self, msg: dict, headers) -> Tuple[int, Any]:
        ctx = self.ctx_for(headers)
        if ctx is None:
            return 401, {"message": "unauthorized"}
        method, mid = msg.get("method"), msg.get("id")
        if mid is None:
            return 202, None
        if method == "initialize":
            res = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}, "prompts": {}},
                   "serverInfo": {"name": "stuga", "version": "0.2.1-fake"}}
        elif method == "tools/list":
            names = TOOLS[:11] if ctx["read_only"] else TOOLS
            res = {"tools": [{"name": n, "inputSchema": {"type": "object"}} for n in names]}
        elif method == "tools/call":
            p = msg.get("params") or {}
            text, is_err = self.tool(ctx, p.get("name"), p.get("arguments") or {})
            res = {"content": [{"type": "text", "text": text}], **({"isError": True} if is_err else {})}
        else:
            return 200, {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "method not found"}}
        return 200, {"jsonrpc": "2.0", "id": mid, "result": res}

    @staticmethod
    def _summary(doc: dict) -> str:
        """Opening paragraph (the first line that is not a heading), at most 160 characters."""
        for ln in doc["markdown"].splitlines():
            if ln.strip() and not ln.startswith("#"):
                return ln.strip()[:160]
        return ""

    def _readable_doc(self, ctx: dict, did: Any) -> Optional[dict]:
        doc = self.docs.get(did) if isinstance(did, str) else None
        return doc if doc and not doc["trashed"] and self.can_read(ctx, doc) else None

    def tool(self, ctx: dict, name: str, a: dict) -> Tuple[str, bool]:
        self.reindex()
        if name in ("docs", "markdown", "databases", "markdown_append") and a.get("workspace_id") != ctx["workspace_id"]:
            return "error: unknown workspace", True
        if name == "docs" and a.get("action") == "metadata":
            doc = self._readable_doc(ctx, a.get("doc_id"))
            if not doc:
                return "error: not found", True
            back: Dict[str, Set[str]] = {}
            for src, tgt, kind in self.links:
                s = self.docs.get(src)
                # the documented backlink filter: the CREDENTIAL's principals and scope, not in the trash
                if tgt == doc["doc_id"] and src != tgt and s and not s["trashed"] and self.can_read(ctx, s):
                    back.setdefault(src, set()).add(kind)
            linked = sorted(({"doc_id": s, "title": self.docs[s]["title"], "kinds": sorted(k)}
                             for s, k in back.items()), key=lambda r: (r["title"].lower(), r["doc_id"]))[:50]
            return json.dumps({"doc_id": doc["doc_id"], "title": doc["title"], "parent_id": doc["parent_id"],
                               "doc_type": doc["doc_type"], "linked_from": linked, "needs_checking": []}), False
        if name == "docs" and a.get("action") in ("index", "list"):
            root = a.get("parent_id")
            if root is not None and root not in self.folders:
                return "error: not found", True
            sub, frontier = set(), [root]
            while frontier:
                f = frontier.pop()
                sub.add(f)
                if a["action"] == "index":
                    frontier += [c for c, r in self.folders.items() if r["parent_id"] == f and c not in sub]
            rows = sorted((d for d in self.docs.values() if d["parent_id"] in sub and not d["trashed"]
                           and not d["page_of"] and self.can_read(ctx, d)), key=lambda d: d["title"].lower())
            if a["action"] == "list":
                return json.dumps([{"doc_id": d["doc_id"], "title": d["title"], "doc_type": d["doc_type"],
                                    "parent_id": d["parent_id"]} for d in rows]), False
            return "\n".join(["# Index"] + [f"- {d['title']} (/doc/{d['doc_id']}): "
                                            f"{self._summary(d)}"
                                            for d in rows]), False
        if name == "markdown" and a.get("action", "read") == "read":
            doc = self._readable_doc(ctx, a.get("doc_id"))
            return (doc["markdown"], False) if doc else ("error: not found", True)
        if name == "databases" and a.get("action") == "page":
            db = self._readable_doc(ctx, a.get("database_id"))
            if not db or db["doc_type"] != "database":
                return "error: not found", True
            row = self.tables[db["doc_id"]].get(a.get("table"), {}).get("rows", {}).get(a.get("row_id"))
            if not row:
                return "error: no such row", True
            page = self.docs.get(row["_doc_id"])
            # workspace and trash state are checked; the page's own ACL is NOT (recon §3.3)
            ok = page and not page["trashed"] and page["workspace_id"] == ctx["workspace_id"]
            return json.dumps({"doc_id": page["doc_id"] if ok else None}), False
        if name == "markdown_append":
            doc = self._readable_doc(ctx, a.get("doc_id"))
            if not doc:
                return "error: not found", True
            if ctx["read_only"]:
                return "error: this key is read-only", True
            # a run with undecided changes parks later ones, even on an `auto` page (recon risk 6)
            parked = any(r["state"] == "pending" for r in self.runs.get(doc["doc_id"], []))
            auto = doc["agent_mode"] == "auto" and not parked
            self._tick += 1
            run = {"id": "run_" + _id(), "agent": f"agent:{self.keys[ctx['key_id']]['agent_id']}",
                   "before": doc["markdown"], "text": str(a.get("text", "")), "auto": auto,
                   "state": "applied" if auto else "pending", "created_at": self._tick}
            self.runs.setdefault(doc["doc_id"], []).insert(0, run)
            if run["state"] == "applied":
                doc["markdown"] = doc["markdown"].rstrip("\n") + "\n\n" + str(a.get("text", "")) + "\n"
                self._schedule_index(doc["doc_id"], self.append_flush_delay_s)
            return json.dumps({"mode": "applied" if auto else "proposed", "run": {"id": run["id"]}}), False
        return f"error: tool {name}/{a.get('action')} is not implemented by the fake", True

    # ------------------------------------------------------------------ HTTP server
    def start(self, port: int = 0) -> str:
        fake = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _do(self, method: str) -> None:
                n = int(self.headers.get("Content-Length", 0) or 0)
                raw = self.rfile.read(n) if n else b""
                try:
                    body = json.loads(raw.decode()) if raw else {}
                except ValueError:
                    body = {}
                with fake.lock:
                    if self.path.split("?")[0] == "/mcp":
                        status, out = fake.mcp(body, self.headers) if method == "POST" else (405, {"message": "POST only"})
                    else:
                        status, out = fake.rest(method, self.path, body if isinstance(body, dict) else {}, self.headers)
                    fake.requests.append({"method": method, "path": self.path.split("?")[0], "status": status,
                                          "user_agent": self.headers.get("User-Agent", "")})
                data = b"" if out is None else json.dumps(out).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self): self._do("GET")
            def do_POST(self): self._do("POST")
            def do_PUT(self): self._do("PUT")
            def do_PATCH(self): self._do("PATCH")
            def do_DELETE(self): self._do("DELETE")
            def log_message(self, *a): pass

        self._server = ThreadingHTTPServer(("127.0.0.1", port), H)
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


class FakeDb:
    """Answers the oracle's named queries (`wpc.stuga.db.SQL`) from the fake's state, row for row in
    the shape the SQL returns. An independent implementation of the documented read rule, not a copy
    of the SQL: it exists so the pipeline can be tested, and it cannot validate the SQL itself."""

    def __init__(self, fake: FakeStuga):
        self.fake = fake
        self.queries: List[str] = []

    def rows(self, name: str, **p: str) -> List[dict]:
        f = self.fake
        self.queries.append(name)
        with f.lock:
            f.reindex()
            if name == "user_reach":
                pr = f.principals_of_user(p["W"], p["X"])
                return [{"doc_id": d["doc_id"], "trashed": d["trashed"], "may_read": bool(f.acl(d) & pr)}
                        for d in f.docs.values() if d["workspace_id"] == p["W"] and p["P"] in ("", d["doc_id"])]
            if name == "key_reach":
                k = f.keys.get(p["K"])
                if not k:
                    return []
                pr = f.principals_of_user(k["workspace_id"], k["owner"]) | {f"agent:{k['agent_id']}"}
                scope = f.scope_of_key(k)
                return [{"doc_id": d["doc_id"], "trashed": d["trashed"], "acl_ok": bool(f.acl(d) & pr),
                         "in_scope": scope is None or d["parent_id"] in scope}
                        for d in f.docs.values() if d["workspace_id"] == k["workspace_id"] and p["P"] in ("", d["doc_id"])]
            if name == "backlinks":
                by: Dict[str, Set[str]] = {}
                for s, t, kind in f.links:
                    if t == p["P"] and s != t and s in f.docs and f.docs[s]["workspace_id"] == p["W"]:
                        by.setdefault(s, set()).add(kind)
                return [{"doc_id": s, "title": f.docs[s]["title"], "trashed": f.docs[s]["trashed"],
                         "parent_id": f.docs[s]["parent_id"], "kinds": sorted(k), "held": False}
                        for s, k in sorted(by.items())]
            if name == "links":
                return [{"doc_id": s, "target_doc_id": t, "kind": k} for s, t, k in sorted(f.links)
                        if s in f.docs and f.docs[s]["workspace_id"] == p["W"]]
            if name == "docs":
                out = []
                for d in sorted(f.docs.values(), key=lambda d: d["doc_id"]):
                    if d["workspace_id"] != p["W"]:
                        continue
                    prose = d["doc_type"] == "prose"
                    text = d.get("indexed_markdown", "") if d["indexed"] else ""      # what the index job last saw
                    out.append({"doc_id": d["doc_id"], "parent_id": d["parent_id"],
                                "title": d["title"] if (d["indexed"] or not prose) else "",
                                "trashed": d["trashed"], "acl_principals": sorted(f.acl(d)), "page_of": d["page_of"],
                                "text_hash": hashlib.sha256(text.encode()).hexdigest() if (prose and text) else None})
                return out
            if name == "pending_index":
                return [{"id": i, "kind": "index_doc", "doc_id": did, "dead": did in f.dead_index, "ours": True}
                        for i, did in enumerate(sorted(set(f.pending_index) | f.dead_index))
                        if did in f.docs and f.docs[did]["workspace_id"] == p["W"]] + list(f.odd_jobs)
            if name == "folders":
                return [{"folder_id": r["folder_id"], "parent_id": r["parent_id"], "acl_principals": sorted(f.acl(r))}
                        for r in sorted(f.folders.values(), key=lambda r: r["folder_id"]) if r["workspace_id"] == p["W"]]
            if name == "keys":
                return [{"key_id": k["key_id"], "owner": k["owner"], "agent_id": k["agent_id"],
                         "scope_folders": k["scope_folders"], "access": k["access"], "revoked": False,
                         "last_used_at": None if k["last_used_at"] is None else f"t+{k['last_used_at']:.6f}"}
                        for k in sorted(f.keys.values(), key=lambda k: k["key_id"]) if k["workspace_id"] == p["W"]]
        raise KeyError(f"unknown query {name!r}")

    def execute(self, name: str, **p: str) -> None:
        """The oracle's one write (`wpc.stuga.db.EXEC`): clear the usage stamp of this workspace's keys."""
        self.queries.append(name)
        with self.fake.lock:
            if name != "reset_key_usage":
                raise KeyError(f"unknown statement {name!r}")
            for k in self.fake.keys.values():
                if k["workspace_id"] == p["W"]:
                    k["last_used_at"] = None
