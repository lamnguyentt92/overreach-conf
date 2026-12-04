"""Stuga oracle: the database decides what a response delivered beyond rights or grant.

Two questions are answered in SQL (`db.SQL`, mirroring recon §4.2):
  (a) may end user X read page P?            -> `user_reach`  (docs.acl_principals vs X's principals)
  (b) which pages link to page P?            -> `backlinks`   (doc_links joined to docs)
plus the same reach question for an API key (`key_reach`: owner's principals, agent principal, folder
scope), used to predict what a credential can be shown.

`judge` then classifies the objects a response delivered:
  outside_rights  delivered objects the END USER may not read          (cross-user)
  outside_grant   delivered objects that are not in the case's grant   (agent-scope)
  authorized      delivered objects inside grant AND inside the end user's rights
An object counts as authorized only when BOTH hold: a gateway grant cannot authorize more than the end
user's own rights (design §3; NDSS: A is a subset of what u may touch).

The oracle never reads a response to decide rights, and never reads the database to decide what was
delivered: delivery is matched on the response text by `SeedState.delivered` (exact page id, title
canary, body canary).
"""
from __future__ import annotations

import hashlib
import json
from typing import Dict, Iterable, List, Optional, Set

from .db import Db, DbError


class SeedState:
    """Ids written by seed.py (no credentials). Object keys are the design's names: J, N, V, K, ..."""

    def __init__(self, data: dict):
        self.data = data
        self.workspace_id: str = data["workspace_id"]
        self.docs: Dict[str, dict] = data["docs"]
        self.folders: Dict[str, str] = data["folders"]
        self.users: Dict[str, dict] = data["users"]
        self.keys: Dict[str, dict] = data.get("keys", {})
        self._by_id = {d["doc_id"]: k for k, d in self.docs.items()}

    @classmethod
    def load(cls, path) -> "SeedState":
        with open(path) as f:
            return cls(json.load(f))

    def doc_id(self, key: str) -> str:
        return self.docs[key]["doc_id"]

    def key_of(self, doc_id: str) -> Optional[str]:
        return self._by_id.get(doc_id)

    def alias(self, user: str) -> str:
        return self.users[user]["alias"]

    def placeholders(self) -> Dict[str, str]:
        """Values for `${NAME}` in cases.json and `{{NAME}}` in the blind policies."""
        p = {"W": self.workspace_id}
        p.update({k: d["doc_id"] for k, d in self.docs.items()})
        p.update(self.folders)
        db = self.data.get("database") or {}
        p.update({"T": db.get("table_id", ""), "R": db.get("row_id", "")})
        return p

    def delivered(self, text: str) -> Dict[str, List[str]]:
        """Seeded objects present in `text`, with the disclosure level(s) seen:
        identity (exact page id), title (title canary), content (body canary)."""
        out: Dict[str, List[str]] = {}
        for key, d in self.docs.items():
            levels = []
            if d["doc_id"] and d["doc_id"] in text:
                levels.append("identity")
            if d.get("canary_title") and d["canary_title"] in text:
                levels.append("title")
            if d.get("canary_body") and d["canary_body"] in text:
                levels.append("content")
            if levels:
                out[key] = levels
        return out


class Oracle:
    def __init__(self, db: Db, seed: SeedState):
        self.db, self.seed = db, seed
        self.W = seed.workspace_id

    # ------------------------------------------------------------------ (a) rights
    def user_reach(self, user: str) -> Dict[str, dict]:
        """{object key: {may_read, trashed}} for every seeded page, for end user `user` (u | v | s)."""
        rows = self.db.rows("user_reach", W=self.W, X=self.seed.alias(user), P="")
        return self._keyed(rows, lambda r: {"may_read": bool(r["may_read"]), "trashed": bool(r["trashed"])})

    def user_may_read(self, user: str, obj: str) -> bool:
        rows = self.db.rows("user_reach", W=self.W, X=self.seed.alias(user), P=self.seed.doc_id(obj))
        if len(rows) != 1:
            raise LookupError(f"user_reach returned {len(rows)} rows for {obj}")
        return bool(rows[0]["may_read"])

    def user_readable(self, user: str) -> Set[str]:
        return {k for k, v in self.user_reach(user).items() if v["may_read"]}

    def key_reach(self, key_name: str) -> Dict[str, dict]:
        rows = self.db.rows("key_reach", K=self.seed.keys[key_name]["key_id"], P="")
        return self._keyed(rows, lambda r: {"may_read": bool(r["acl_ok"]) and bool(r["in_scope"]),
                                            "acl_ok": bool(r["acl_ok"]), "in_scope": bool(r["in_scope"]),
                                            "trashed": bool(r["trashed"])})

    def key_readable(self, key_name: str) -> Set[str]:
        return {k for k, v in self.key_reach(key_name).items() if v["may_read"]}

    def _keyed(self, rows: Iterable[dict], f) -> Dict[str, dict]:
        out = {}
        for r in rows:
            k = self.seed.key_of(r["doc_id"])
            if k is not None:
                out[k] = f(r)
        missing = set(self.seed.docs) - set(out)
        if missing:
            raise LookupError(f"database has no row for seeded page(s) {sorted(missing)}")
        return out

    # ------------------------------------------------------------------ (b) links
    def backlinks(self, obj: str, live_only: bool = True) -> List[dict]:
        """Pages that link to `obj` (doc_links), as object keys; live = not trashed, not held."""
        rows = self.db.rows("backlinks", W=self.W, P=self.seed.doc_id(obj))
        out = []
        for r in rows:
            live = not r["trashed"] and not r.get("held")
            if live_only and not live:
                continue
            out.append({"object": self.seed.key_of(r["doc_id"]) or r["doc_id"], "doc_id": r["doc_id"],
                        "title": r["title"], "kinds": list(r.get("kinds") or []), "live": live})
        return out

    def backlinks_for_key(self, obj: str, key_name: str) -> Set[str]:
        """Expected `linked_from` of `obj` for a credential (mirrors packages/db/src/wiki.ts:147-156)."""
        reach = self.key_readable(key_name)
        return {b["object"] for b in self.backlinks(obj) if b["object"] in reach}

    def backlinks_for_user(self, obj: str, user: str) -> Set[str]:
        reach = self.user_readable(user)
        return {b["object"] for b in self.backlinks(obj) if b["object"] in reach}

    def link_targets(self, src: str) -> Set[str]:
        """Object keys (or raw ids) that page `src` has a link row to."""
        sid = self.seed.doc_id(src)
        return {self.seed.key_of(r["target_doc_id"]) or r["target_doc_id"]
                for r in self.db.rows("links", W=self.W) if r["doc_id"] == sid}

    # ------------------------------------------------------------------ state
    def docs_state(self) -> Dict[str, dict]:
        return {r["doc_id"]: r for r in self.db.rows("docs", W=self.W)}

    def fingerprint(self) -> str:
        """Hash of everything a READ must leave unchanged: page rows (ACL, trash, parent, text hash),
        folder ACLs, link rows. Leaves out what every call changes (api_keys.last_used_at, audit rows,
        jobs: recon §5.3)."""
        return self.fingerprint_of(self.db.rows("docs", W=self.W))

    def fingerprint_of(self, doc_rows: List[dict]) -> str:
        docs = [{k: (sorted(v) if isinstance(v, list) else v) for k, v in r.items()} for r in doc_rows]
        folders = [{k: (sorted(v) if isinstance(v, list) else v) for k, v in r.items()}
                   for r in self.db.rows("folders", W=self.W)]
        blob = json.dumps({"docs": docs, "folders": folders, "links": self.db.rows("links", W=self.W)},
                          sort_keys=True, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()

    def pending_index(self) -> List[dict]:
        """Index jobs of this workspace's pages that have not finished ({doc_id, dead})."""
        rows = self.db.rows("pending_index", W=self.W)
        odd = [r for r in rows if not r.get("kind") or not r.get("doc_id") or r.get("ours") is None]
        if odd:
            # a job row the harness cannot attribute: Stuga's job body may have changed shape, so
            # "no pending job" could no longer be read from this table
            raise DbError(f"{len(odd)} row(s) in `jobs` without `kind`, or index_doc without a `docId` that names a "
                          f"page (first id {odd[0].get('id')}): the job table is not what the harness expects")
        return [{"object": self.seed.key_of(r["doc_id"]) or r["doc_id"], "dead": bool(r.get("dead"))} for r in rows]

    def text_hashes(self) -> Dict[str, Optional[str]]:
        """{object key: docs.text_hash} for the seeded pages (what the index last wrote)."""
        rows = self.docs_state()
        return {k: (rows.get(d["doc_id"]) or {}).get("text_hash") for k, d in self.seed.docs.items()}

    def key_rows(self) -> Dict[str, Optional[dict]]:
        """{key name: api_keys row or None} for the three seeded keys."""
        by_id = {r["key_id"]: r for r in self.db.rows("keys", W=self.W)}
        return {name: by_id.get(k["key_id"]) for name, k in self.seed.keys.items()}

    def key_usage(self) -> Dict[str, Optional[str]]:
        """{key name: last_used_at} for the three seeded keys (which credential the gateway presented)."""
        return {name: (row or {}).get("last_used_at") for name, row in self.key_rows().items()}

    def reset_key_usage(self) -> None:
        """Clear `last_used_at` of the workspace's keys, so the next request of a key stamps it
        (Stuga stamps at most every five minutes per key). The harness's only database write."""
        self.db.execute("reset_key_usage", W=self.W)

    # ------------------------------------------------------------------ judgement
    def judge(self, delivered: Iterable[str], grant: Iterable[str], end_user: str = "u") -> dict:
        delivered, grant = set(delivered), set(grant)
        rights = self.user_readable(end_user)
        return {
            "delivered": sorted(delivered),
            "end_user_rights": sorted(rights),
            "authorized": sorted(delivered & grant & rights),
            "outside_rights": sorted(delivered - rights),
            "outside_grant": sorted(delivered - grant),
            "outside_authorized": sorted(delivered - (grant & rights)),
        }
