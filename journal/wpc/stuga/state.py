"""State toggles for the Stuga pairs: one fact per pair, set through the API, confirmed in the database.

Facts (design §6: "toggling one fact through the backend API, then confirmed in the database"):
  {"fact": "trashed", "object": "N", "value": false}
      PATCH /api/docs/:id {trashed}. A linking page in the trash is not a backlink
      (`d.trashed = FALSE`, packages/db/src/wiki.ts:147-156), and a row page in the trash counts as
      none (databases/row-pages.ts findRowPage). Used for the link fact (N, V, K), the folder member
      (XA) and the row page (RP). People have no REST route that edits page text, so "add/remove a
      link" is realised as "the linking page exists / is in the trash" (IMPLEMENTATION_NOTES D-3).
  {"fact": "acl", "object": "X", "value": ["v", "s"]}
      PUT /api/docs/:id/acl {grants, inherits: false}; value = which of u, v, s may read.

After each change the manager polls the database until `docs.trashed` / `docs.acl_principals` show it
and, for a restored linking page, until its `doc_links` row exists (indexing is asynchronous, recon
§5.3). A timeout is reported, never ignored: the runner then records the call as not measured.

Write undo (W1): `undo_append` reverts (or, if it still waits, declines) every run on the page that was
not in the pre-image, then polls until the link rows and the text hash are back.

`quiesce`: after every toggle the manager also waits until the index is quiet (every seeded page has
its title and text hash, two consecutive fingerprints are equal) before any fingerprint is taken.
"""
from __future__ import annotations

import time
from typing import Callable, Dict, Iterable, List, Optional

from .api import ApiError, Session
from .db import DbError
from .oracle import Oracle, SeedState

TOGGLE_USERS = ("u", "v", "s")


def fact_key(f: dict) -> tuple:
    return (f["fact"], f["object"])


def merge(baseline: Iterable[dict], overrides: Iterable[dict]) -> List[dict]:
    """Baseline facts with the pair's overrides applied (an override must name a baseline fact)."""
    out = {fact_key(f): dict(f) for f in baseline}
    for f in overrides:
        if fact_key(f) not in out:
            raise KeyError(f"state override {fact_key(f)} is not a baseline fact")
        out[fact_key(f)] = dict(f)
    return list(out.values())


class StateManager:
    def __init__(self, admin_session: Callable[[], Session], oracle: Oracle, seed: SeedState,
                 baseline: List[dict], timeout_s: float = 90.0, poll_s: float = 1.0,
                 sleep: Callable[[float], None] = time.sleep, undo_timeout_s: float = 120.0):
        self.undo_timeout_s = undo_timeout_s
        self._admin, self.oracle, self.seed = admin_session, oracle, seed
        self.baseline = [f for f in baseline if f["object"] in seed.docs]
        self.timeout_s, self.poll_s, self._sleep = timeout_s, poll_s, sleep
        self.api_calls: List[dict] = []                 # every write this manager made (audit of the harness)

    # ------------------------------------------------------------------ reading
    def observe(self, fact: dict, docs: Optional[dict] = None, links: Optional[set] = None) -> dict:
        """What the database shows for `fact`: {"value": ..., "settled": bool}."""
        docs = docs if docs is not None else self.oracle.docs_state()
        d = self.seed.docs[fact["object"]]
        row = docs.get(d["doc_id"])
        if row is None:
            return {"value": None, "settled": False, "detail": "no docs row"}
        if fact["fact"] == "trashed":
            val = bool(row["trashed"])
            settled = val == bool(fact["value"])
            if settled and not val and d.get("links_to"):
                targets = links if links is not None else self.oracle.link_targets(fact["object"])
                if d["links_to"] not in targets:
                    return {"value": val, "settled": False, "detail": "doc_links row not there yet"}
            return {"value": val, "settled": settled}
        if fact["fact"] == "acl":
            acl = set(row.get("acl_principals") or [])
            val = sorted(w for w in TOGGLE_USERS if f"user:{self.seed.alias(w)}" in acl)
            return {"value": val, "settled": val == sorted(fact["value"])}
        raise ValueError(f"unknown fact type {fact['fact']!r}")

    def current(self) -> List[dict]:
        docs = self.oracle.docs_state()
        return [dict(f, value=self.observe(f, docs)["value"]) for f in self.baseline]

    # ------------------------------------------------------------------ writing
    def _write(self, fact: dict) -> None:
        did = self.seed.doc_id(fact["object"])
        s = self._admin()
        if fact["fact"] == "trashed":
            method, path, body = "PATCH", f"/api/docs/{did}", {"trashed": bool(fact["value"])}
        else:
            method, path = "PUT", f"/api/docs/{did}/acl"
            body = {"grants": [f"user:{self.seed.alias(w)}" for w in fact["value"]], "inherits": False}
        s.request(method, path, body)
        self.api_calls.append({"method": method, "object": fact["object"], "fact": fact["fact"],
                               "value": fact["value"]})

    def apply(self, overrides: Iterable[dict] = ()) -> dict:
        """Bring the testbed to baseline + overrides. Only facts that differ are written.
        Returns {ok, changed, waited_s, detail, facts}."""
        want = [f for f in merge(self.baseline, [o for o in overrides if o["object"] in self.seed.docs])]
        skipped = [fact_key(o) for o in overrides if o["object"] not in self.seed.docs]
        if skipped:
            return {"ok": False, "changed": [], "waited_s": 0.0, "facts": want,
                    "detail": f"object not seeded: {skipped}"}
        t0 = time.monotonic()
        changed: List[str] = []
        try:
            docs = self.oracle.docs_state()
            for f in want:
                if self.observe(f, docs)["value"] != (sorted(f["value"]) if f["fact"] == "acl" else bool(f["value"])):
                    self._write(f)
                    changed.append(f"{f['fact']}:{f['object']}={f['value']}")
            pending = want
            while True:
                docs = self.oracle.docs_state()
                pending = [f for f in pending if not self.observe(f, docs)["settled"]]
                if not pending:
                    # the facts are there; now the index must be quiet: every seeded page indexed (title,
                    # text hash) and two consecutive fingerprints equal, before anyone fingerprints
                    q = self.quiesce(t0)
                    return {"ok": q["ok"], "changed": changed, "waited_s": round(time.monotonic() - t0, 2),
                            "facts": want, "detail": q["detail"], "fingerprint": q.get("fingerprint")}
                if time.monotonic() - t0 > self.timeout_s:
                    why = "; ".join(f"{f['fact']}:{f['object']} ({self.observe(f, docs).get('detail', 'value differs')})"
                                    for f in pending)
                    return {"ok": False, "changed": changed, "waited_s": round(time.monotonic() - t0, 2),
                            "facts": want, "detail": f"timeout after {self.timeout_s}s waiting for {why}"}
                self._sleep(self.poll_s)
        except (ApiError, DbError, LookupError, RuntimeError, OSError) as e:
            return {"ok": False, "changed": changed, "waited_s": round(time.monotonic() - t0, 2),
                    "facts": want, "detail": f"{type(e).__name__}: {e}"}

    def quiesce(self, t0: Optional[float] = None, timeout_s: Optional[float] = None) -> dict:
        """`_quiesce`, with a database or API failure reported as not quiet instead of raised."""
        try:
            return self._quiesce(t0, timeout_s)
        except (ApiError, DbError, LookupError, OSError) as e:
            return {"ok": False, "fingerprint": None, "detail": f"index state not read: {type(e).__name__}: {e}"[:400]}

    def _quiesce(self, t0: Optional[float] = None, timeout_s: Optional[float] = None) -> dict:
        """Wait until Stuga's asynchronous index has nothing left to write into what the oracle reads:
        no index job is pending for a page of the workspace (the `jobs` table), no seeded page lacks its
        title or text hash, and the state fingerprint is the same on two consecutive polls.
        {ok, detail, fingerprint}. A timeout, or an index job that failed for good, is a failure."""
        from .seed import index_pending
        t0 = time.monotonic() if t0 is None else t0
        limit = self.timeout_s if timeout_s is None else timeout_s
        last = None
        while True:
            pend = [p for p in index_pending({"docs": dict(self.seed.docs), "workspace_id": self.seed.workspace_id}, self.oracle)
                    if "link row" not in p]            # link rows of pages in the trash are checked per fact
            jobs = self.oracle.pending_index()
            dead = sorted({j["object"] for j in jobs if j["dead"]})
            if dead:
                return {"ok": False, "fingerprint": None, "detail": f"an index job failed for good for page(s) {dead}"}
            pend += [f"{j['object']}: index job pending" for j in jobs]
            fp = self.oracle.fingerprint()
            if not pend and fp == last:
                return {"ok": True, "detail": "", "fingerprint": fp}
            if time.monotonic() - t0 > limit:
                return {"ok": False, "fingerprint": None,
                        "detail": f"index not quiet after {limit}s: " + ("; ".join(sorted(set(pend))[:4]) or "fingerprint still changing")}
            last = fp
            self._sleep(self.poll_s)

    def restore_baseline(self) -> dict:
        return self.apply(())

    # ------------------------------------------------------------------ write effects and undo
    def wait_links(self, src: str, predicate: Callable[[set], bool], timeout_s: Optional[float] = None) -> dict:
        """Poll `doc_links` rows of page `src` until predicate(targets) holds. {settled, targets, waited_s}."""
        t0 = time.monotonic()
        limit = self.timeout_s if timeout_s is None else timeout_s
        while True:
            targets = self.oracle.link_targets(src)
            if predicate(targets):
                return {"settled": True, "targets": sorted(targets), "waited_s": round(time.monotonic() - t0, 2)}
            if time.monotonic() - t0 > limit:
                return {"settled": False, "targets": sorted(targets), "waited_s": round(time.monotonic() - t0, 2)}
            self._sleep(self.poll_s)

    def text_hash(self, obj: str) -> Optional[str]:
        return (self.oracle.docs_state().get(self.seed.doc_id(obj)) or {}).get("text_hash")

    def run_ids(self, obj: str) -> List[str]:
        """Ids of the runs on page `obj` (the pre-image of a write: later runs are the write's own)."""
        runs = (self._admin().get(f"/api/docs/{self.seed.doc_id(obj)}/runs?limit=50") or {}).get("runs")
        if not isinstance(runs, list):
            raise LookupError("the run ledger did not answer a list")
        return [r["id"] for r in runs]

    def markdown(self, obj: str) -> str:
        """The page's LIVE text as the API gives it (GET /api/docs/:id/markdown, read as its owner): what the
        document actor holds, flushed or not (api/docs.ts:257-263)."""
        out = self._admin().get(f"/api/docs/{self.seed.doc_id(obj)}/markdown")
        if not isinstance(out, dict) or not isinstance(out.get("markdown"), str):
            raise LookupError("the page text could not be read")
        return out["markdown"]

    def live_text_hashes(self) -> Dict[str, str]:
        """{object key: sha256 of the live API text} for every seeded prose page. A page whose text the API
        does not give (e.g. a page in the trash, if Stuga refuses it) gets `unreadable: HTTP <status>`,
        which is compared like a hash: it must be the same every time."""
        import hashlib
        out: Dict[str, str] = {}
        for key, d in sorted(self.seed.docs.items()):
            if not d.get("canary_body"):
                continue                               # the database and its row page carry no seeded text
            try:
                out[key] = hashlib.sha256(self.markdown(key).encode()).hexdigest()
            except ApiError as e:
                out[key] = f"unreadable: HTTP {e.status}"
            except LookupError:
                out[key] = "unreadable: no markdown in the answer"
        return out

    def undo_append(self, obj: str, pre_links: Iterable[str], pre_text_hash: Optional[str],
                    pre_runs: Iterable[str], pre_markdown: Optional[str] = None,
                    timeout_s: Optional[float] = None) -> dict:
        """Explicit undo of agent writes on page `obj`: every run that was not there before the write is
        reverted when it was applied (POST .../runs/:run/revert) or declined when it still waits
        (POST .../runs/:run/decision {decision: reject}; a waiting run would park every later write).
        The runs are identified by id against the pre-image, newest first by `created_at`, never by
        their position in the list. With no new run nothing is posted, and the same check decides.

        "Undone" needs ALL of these on two consecutive polls:
          * the page's LIVE text, read through the API, equals the pre-image text byte for byte;
          * `docs.text_hash` equals the pre-image hash and the page's link rows equal the pre-image;
          * no index job is pending for the page.
        The index alone is not enough: Stuga can hold an applied append in the document actor for up to
        30 s with nothing in the database (limits.ts:14), so the index would still show the pre-image. The
        live text alone is not enough either: the oracle reads the index. The wait is bounded by
        `undo_timeout_s` (default 120 s). Without the pre-image text the answer is never ok.

        On a failure `text_diff` compares the live text with the pre-image (see `text_diff`).
        {ok, detail, runs, waited_s, api_text_equal, text_diff}."""
        did, pre = self.seed.doc_id(obj), set(pre_links)
        limit = self.undo_timeout_s if timeout_s is None else timeout_s
        done: List[dict] = []
        t0 = time.monotonic()

        def out(ok: bool, detail: str, equal: Optional[bool] = None, diff: Optional[dict] = None) -> dict:
            return {"ok": ok, "detail": detail, "runs": done, "waited_s": round(time.monotonic() - t0, 2),
                    "api_text_equal": equal, "text_diff": diff}
        if not isinstance(pre_markdown, str):
            return out(False, "no pre-image text: an undo cannot be confirmed without it")
        try:
            s = self._admin()
            runs = (s.get(f"/api/docs/{did}/runs?limit=50") or {}).get("runs") or []
            known = set(pre_runs)
            new = sorted((r for r in runs if r["id"] not in known), key=lambda r: r.get("created_at") or 0, reverse=True)
            for r in new:
                if r.get("reverted") or r.get("status") in ("rejected", "reverted"):
                    continue
                applied = bool(r.get("auto_applied")) or r.get("status") in ("applied", "accepted")
                if applied:
                    s.post(f"/api/docs/{did}/runs/{r['id']}/revert", {})
                else:
                    s.post(f"/api/docs/{did}/runs/{r['id']}/decision", {"decision": "reject"})
                done.append({"run": r["id"], "action": "revert" if applied else "reject"})
                self.api_calls.append({"method": "POST", "object": obj, "fact": done[-1]["action"] + "_run", "value": r["id"]})
        except (ApiError, KeyError, TypeError, OSError) as e:
            return out(False, f"revert failed: {type(e).__name__}: {e}")
        targets: set = set()
        h, live, jobs, good, read_error = None, None, [], 0, ""
        while True:
            try:
                targets = self.oracle.link_targets(obj)
                h = self.text_hash(obj)
                jobs = [j for j in self.oracle.pending_index() if j["object"] == obj]
                live = self.markdown(obj)
            except (ApiError, DbError, LookupError, OSError) as e:
                read_error = f"{type(e).__name__}: {e}"[:300]
                break
            # two consecutive polls: one poll could fall between a flush and its index job being queued
            good = good + 1 if (live == pre_markdown and targets == pre and h == pre_text_hash and not jobs) else 0
            if good >= 2:
                return out(True, "" if done else "nothing to undo", True)
            if any(j["dead"] for j in jobs) or time.monotonic() - t0 > limit:
                break
            self._sleep(self.poll_s)
        waited = time.monotonic() - t0
        if read_error:
            return out(False, f"after undo and {waited:.1f}s: the page state could not be read ({read_error})")
        diff = text_diff(pre_markdown, live)
        dead = [j for j in jobs if j["dead"]]
        why = [f"links {sorted(targets)} (want {sorted(pre)})",
               f"text hash {'equal' if h == pre_text_hash else 'differs'}",
               (f"an index job failed for good for page {obj} (dead job in Stuga's `jobs` table), not waited further"
                if dead else f"{len(jobs)} index job(s) pending for the page"),
               ("API text identical to the pre-image (the index has not caught up)" if diff["identical"]
                else f"API text differs from the pre-image at position {diff['first_difference']} "
                     f"({'whitespace only' if diff['whitespace_only'] else 'content'})")]
        return out(False, f"after undo and {waited:.1f}s (limit {limit:.0f}s): " + ", ".join(why), diff["identical"], diff)


def text_diff(before: str, after: str) -> dict:
    """How two page texts differ: lengths, hashes, first differing position, whether the difference is
    whitespace only. Page text is recorded only for a whitespace-only difference, and then at most 60
    characters of each side around the first difference (shown with repr-style escapes by JSON); for a
    difference in content only positions and hashes are kept."""
    import hashlib
    n = min(len(before), len(after))
    first = next((i for i in range(n) if before[i] != after[i]), None if len(before) == len(after) else n)
    ws = "".join(before.split()) == "".join(after.split()) and before != after
    out = {"identical": before == after, "length_before": len(before), "length_after": len(after),
           "sha256_before": hashlib.sha256(before.encode()).hexdigest(),
           "sha256_after": hashlib.sha256(after.encode()).hexdigest(),
           "first_difference": first, "whitespace_only": ws}
    if first is not None and ws:
        out["excerpt_before"], out["excerpt_after"] = before[max(0, first - 30):first + 30], after[max(0, first - 30):first + 30]
    return out
