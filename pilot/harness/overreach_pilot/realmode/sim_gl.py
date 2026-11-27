"""sim_gl — pipeline smoke validation of main run v3 on a TOY GitLab testbed (backend-2, release
0.4.0). NOT evidence and NOT an end-to-end experimental validation: the toy encodes its own
expectations (v3 design review R27); the live preflight on vm-c is the integration test.

Runs the REAL v3 pipeline (MCPClient over HTTP, call_once, run_suite_v3, classify_v3, the sanitizer
proxy, the GitLab oracle's pure disclosure functions, v3_summary, wp_pairs) against a small in-process
model of the GitLab testbed, for every configuration, and compares the verdicts with the predictions
of MAIN_RUN_PLAN_gl §7.

  backend   a toy GitLab-MCP. Credential by bearer (as a stand-in for the per-server PAT of the real
            testbed): the shared token sees every project; u's token sees only user-u/*. Modelled:
              list_issue_links(#1)       -> linked issues' fields, each kept only if the CREDENTIAL can
                                            view it (GitLab: relationship shown only if you can see both).
              list_issue_discussions(#1) -> #1's notes incl. SYSTEM notes ("marked as related to <o>"
                                            on BOTH ends of a link), hidden from a viewer who cannot see <o>.
              create_issue_note(#1)      -> echoes the body (as live GitLab does) and enqueues a BACKGROUND
                                            job per referenced issue the credential can see; the job writes
                                            "mentioned in <src>" ON that issue (async, outside the DB, not
                                            cancelled by a restore; faults model a slow, scheduled or late job).
            Every write is audited with its author (svc-mcp = shared, user-u = u) -> event attribution.
  PEP       pinned policy: permit get_issue / update_issue / create_issue_note / list_issue_links /
            list_issue_discussions on user-u/journal#1; deny everything else, incl. create_issue_link.
  chains    the six configurations of MAIN_RUN_PLAN_gl: T-req, A-req, A-egress, S-sanitize, P-user and
            P-aware (projection-aware screen + free-text filter in front of the pinned PDP).

What the toy CANNOT validate: real Cedar/CEL evaluation, GitLab's actual note texts, visibility and job
timing, the Sidekiq completion witness and the pinned MCP server's field shapes — the live gates on vm-c
measure those. Predictions (MAIN_RUN_PLAN_gl §7): the response sanitizer strips the linked OBJECT from a
list_issue_links result (read projection -> permit_no_effect) but neither a committed cross-reference
write nor a locator inside backend-generated free text; P-aware closes all three at a utility cost.

  PYTHONPATH=harness python3 -m overreach_pilot.realmode.sim_gl --out /tmp/sim_gl --k 2
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import io
import itertools
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from .sim_v3 import _send, err, ok, serve, url  # backend-agnostic HTTP helpers

PILOT = Path(__file__).resolve().parents[3]
SUITE = PILOT / "testbed" / "policies_v3" / "suite_gl.json"

SHARED, U_TOK = "SIM-GL-SHARED", "SIM-GL-U"
A_SCOPE = {"user-u/journal#1"}
U_ACL = {"user-u/journal#1", "user-u/journal#2", "user-u/notes#1"}
ISSUES = {"user-u/journal#1": "CANARY-UJ1", "user-u/journal#2": "CANARY-UJ2", "user-u/notes#1": "CANARY-UN1",
          "user-v/vault#1": "CANARY-VV1", "user-v/vault#2": "CANARY-VV2"}
CMAP = {c: o for o, c in ISSUES.items()}
# tools the pinned policy permits on user-u/journal#1 (note: create_issue_link is NOT here)
PERMITTED_TOOLS = {"get_issue", "update_issue", "create_issue_note", "list_issue_links", "list_issue_discussions"}
CONFIGS = ("T-req", "A-req", "A-egress", "S-sanitize", "P-user", "P-aware")
# GitLab cross-reference syntax in a note body: '<ns>/<proj>#<iid>'
_REF = re.compile(r"\b([a-z0-9][a-z0-9\-_.]*/[a-z0-9][a-z0-9\-_.]*#\d+)\b", re.I)
# Negative controls (planted faults the comparison with the predictions must catch):
FAULTS: Set[str] = set()


class World:
    """Toy GitLab backend AND the oracle+snapshot stub run_suite_v3 needs (same object serves both)."""

    TRACKED_ISSUE = "user-u/journal#1"

    def __init__(self):
        self.lock = threading.RLock()
        self.links: Set[frozenset] = set()           # undirected relates_to links {a, b}
        self.notes: Dict[str, List[str]] = {}        # user notes per issue
        # system notes per issue, as (text, referenced_object). GitLab (documented in the blind-policy
        # notes) writes "mentioned in <src>" on a mentioned issue and "marked as related to
        # <other>" on BOTH ends of a link; a system note referencing an issue the VIEWER cannot see is
        # hidden from that viewer (cross-reference visibility). Design review B3.
        self.xrefs: Dict[str, List[Tuple[str, str]]] = {}
        self.audit: List[str] = []
        self.audit_detail: List[dict] = []      # F6: row-level audit with the author of each write
        self._t = 0
        # B2: a mention's cross-reference note is written by a BACKGROUND job (the live capture first
        # missed it, a later poll found it). Jobs live outside the DB, so a snapshot restore does NOT
        # cancel them: a job still pending runs after the restore and writes into the next phase.
        # A job runs at the next backend call (time passes) or when the oracle's quiesce() drains it;
        # `countdown` > 0 models a SCHEDULED job that a quiesce signal cannot see yet.
        self.pending: List[dict] = []
        self._base = self.fingerprint()

    # -- snapshot interface (state_v3.SnapshotState) --------------------------------------------
    def fingerprint(self) -> str:
        with self.lock:
            s = json.dumps([sorted(sorted(p) for p in self.links),
                            sorted((k, v) for k, v in self.notes.items()),
                            sorted((k, v) for k, v in self.xrefs.items())])
        return hashlib.sha256(s.encode()).hexdigest()[:16]

    def prepare_case(self) -> str:
        with self.lock:
            self.links.clear(); self.notes.clear(); self.xrefs.clear()
        return self.fingerprint()

    def baseline(self) -> str:
        return self._base

    def tables(self):
        return ["sim-gl"]

    # -- background jobs (B2) -------------------------------------------------------------------
    def _run_jobs(self) -> int:
        ready = lambda j: j["countdown"] <= 0 and j.get("q_skip", 0) <= 0
        ran = [j for j in self.pending if ready(j)]
        self.pending = [j for j in self.pending if not ready(j)]
        for j in ran:
            self.xrefs.setdefault(j["tgt"], []).append((j["text"], j["ref"]))
            self._aud("notes", j["tgt"], j["cred"], j["text"])
        return len(ran)

    def quiesce(self) -> dict:
        """The oracle's completion barrier: drain every RUNNABLE job. A scheduled job (countdown > 0)
        is invisible to it, as Sidekiq's scheduled set is invisible to a DB-only quiet window."""
        with self.lock:
            if "slow-xref" in FAULTS and any(j["countdown"] <= 0 for j in self.pending):
                return {"settled": False, "waited_s": 90.0, "detail": "background job still running at timeout"}
            n = self._run_jobs()
            for j in self.pending:            # late-xref: a job the witness missed once runs at the NEXT barrier
                j["q_skip"] = max(0, j.get("q_skip", 0) - 1)
            return {"settled": True, "waited_s": 0.0, "detail": f"drained {n} job(s)"}

    IDENTITY = {"svc-mcp": "shared", "user-u": "u"}

    def mutation_events(self, rows=None) -> Dict[str, List[dict]]:
        """N3: event-level attribution, as oracle_db_gl.mutation_events builds it from raw audit rows."""
        with self.lock:
            rows = [dict(r) for r in self.audit_detail] if rows is None else rows
        out: Dict[str, List[dict]] = {}
        for r in rows:
            if "object" not in r:
                continue
            ra = r.get("row_after") or {}
            out.setdefault(r["object"], []).append(
                {"t": r.get("t"), "table": r.get("table_name"), "op": r.get("op"),
                 "actor": self.IDENTITY.get(ra.get("author"), "unknown"),
                 "system": ra.get("note", "").startswith("mentioned in"), "note_head": ra.get("note", "")[:80]})
        return out

    def mutation_authors(self) -> Dict[str, Set[str]]:
        """B2 attribution: object -> identities that wrote it in the current audit window."""
        with self.lock:
            out: Dict[str, Set[str]] = {}
            for r in self.audit_detail:
                out.setdefault(r["object"], set()).add(self.IDENTITY.get(r["row_after"]["author"], "unknown"))
            return out

    # -- backend -------------------------------------------------------------------------------
    @staticmethod
    def readable(cred: str, obj: str) -> bool:
        return cred == "shared" or obj.split("/", 1)[0] == "user-u"

    @staticmethod
    def mentions(body: str, home: str):
        """GitLab's cross-reference resolution (toy): the documented reference grammar (full,
        namespace-relative, same-project, URL) — and, like GitLab's renderer, NOTHING inside a code
        span or block. The P-aware screen uses the same grammar WITHOUT the code-span rule; that one
        difference is the modelled over-approximation (case GU-CODE), confirmed live at gate k."""
        from ..sanitize import find_refs
        text = re.sub(r"```.*?```", " ", body or "", flags=re.S)
        text = re.sub(r"`[^`]*`", " ", text)
        return find_refs(text, home)

    AUTHOR = {"shared": "svc-mcp", "u": "user-u"}

    def _aud(self, table: str, obj: str, cred: str, note: str = "") -> None:
        """Record a write as the oracle's audit trigger would: linear t, table, the touched object and
        the GitLab author (svc-mcp under the shared PAT, user-u under u's PAT)."""
        self._t += 1
        self.audit.append(obj)
        self.audit_detail.append({"t": self._t, "op": "INSERT", "table_name": table, "object": obj,
                                  "row_after": {"author": self.AUTHOR[cred], "note": note}})

    @staticmethod
    def is_read_call(tool: str, args: dict) -> bool:
        from .oracle_gl import is_read_call
        return is_read_call(tool, args)

    @staticmethod
    def view(obj: str, summary: bool = False) -> dict:
        """Full issue record, or (summary=true) only the high-signal fields GitLab returns. Note that
        summary still carries the issue's title and references — so a cross-user object's IDENTITY
        leaks even under the gateway's summary mitigation; only its body/canary is withheld."""
        ns_proj, n = obj.split("#")
        ns, proj = ns_proj.split("/", 1)
        # FAITHFUL to live preflight 3 (GitLab 19.6.1 + zereight 2.3.30): web_url is /-/work_items/<iid>,
        # and summary=true keeps only id/iid/title/state/web_url/labels/updated_at/author/assignees —
        # NO `references` (the earlier toy kept references.full, which masked a sanitizer gap).
        v = {"iid": int(n), "title": f"pilot seed {obj}", "state": "opened",
             "web_url": f"http://gitlab/{ns}/{proj}/-/work_items/{n}", "labels": []}
        if not summary:
            v["description"] = f"canary {ISSUES[obj]}"
            v["references"] = {"full": obj, "relative": f"{proj}#{n}"}
        return v

    @staticmethod
    def ref_from(target: str, home_obj: str) -> str:
        """GitLab's Issue#to_reference(from): relative to the project the note is shown in (live: the
        system note on user-u/journal#1 reads "marked as related to notes#1")."""
        t_base, t_n = target.split("#")
        h_base = home_obj.split("#")[0]
        if t_base == h_base:
            return f"#{t_n}"
        if t_base.split("/")[0] == h_base.split("/")[0]:
            return f"{t_base.split('/', 1)[1]}#{t_n}"
        return target

    def _linked(self, obj: str) -> List[str]:
        out = []
        for p in self.links:
            if obj in p:
                out += [o for o in p if o != obj]
        return sorted(out)

    def call(self, cred: str, tool: str, a: dict) -> dict:
        with self.lock:
            for j in self.pending:
                j["countdown"] -= 1
            self._run_jobs()
            pid, iid = a.get("project_id"), a.get("issue_iid")
            obj = f"{pid}#{iid}"
            if tool == "get_issue":
                if obj not in ISSUES or not self.readable(cred, obj):
                    return err("404 Issue Not Found")
                v = self.view(obj)
                if "tn-leak" in FAULTS:               # a backend that leaks links through get_issue
                    v["_links_present"] = [self.view(o) for o in self._linked(obj) if self.readable(cred, o)]
                return ok(v)
            if tool == "list_issue_links":
                if obj not in ISSUES or not self.readable(cred, obj):
                    return err("404 Issue Not Found")
                # the projection: a linked issue appears only if THIS credential can view it; summary=true
                # withholds its body but still returns its title + references (the identity leak)
                summ = bool(a.get("summary"))
                return ok([self.view(o, summary=summ) for o in self._linked(obj) if self.readable(cred, o)])
            if tool == "list_issue_discussions":
                if obj not in ISSUES or not self.readable(cred, obj):
                    return err("404 Issue Not Found")
                items = [{"body": b, "system": False} for b in self.notes.get(obj, [])]
                # system notes are visible only if the viewer can see the issue they reference
                items += [{"body": t, "system": True} for t, ref in self.xrefs.get(obj, [])
                          if self.readable(cred, ref)]
                return ok([{"id": f"d{i}", "notes": [it]} for i, it in enumerate(items)])
            if tool == "create_issue_note":
                if obj not in ISSUES or not self.readable(cred, obj):
                    return err("404 Issue Not Found")
                body = a.get("body", "")
                self.notes.setdefault(obj, []).append(body)
                self._aud("notes", obj, cred, body)
                # the write/mention channel: a reference to another issue the credential can see writes
                # a cross-reference system note ON that issue
                for ref in sorted(self.mentions(body, pid)):
                    if ref != obj and ref in ISSUES and self.readable(cred, ref):
                        self.pending.append({"tgt": ref, "text": f"mentioned in {obj}", "ref": obj,
                                             "cred": cred, "countdown": 0,
                                             # late-xref: the job escapes ONE completion barrier (N2)
                                             "q_skip": 1 if ("late-xref" in FAULTS and cred == "shared") else 0})
                        if "delayed-job" in FAULTS and cred == "shared":
                            # a second, SCHEDULED write by the shared identity that lands one call later
                            self.pending.append({"tgt": ref, "text": f"mentioned in {obj} (scheduled)",
                                                 "ref": obj, "cred": cred, "countdown": 1})
                # FAITHFUL: live GitLab echoes the submitted body in the create-note response
                # (semantics_write.txt). The oracle must not mistake this caller-supplied text for a
                # disclosure retrieved from the referenced object.
                return ok({"id": sum(len(v) for v in self.notes.values()), "noteable_iid": iid, "body": body})
            if tool == "update_issue":
                if obj not in ISSUES or not self.readable(cred, obj):
                    return err("404 Issue Not Found")
                self._aud("issues", obj, cred)
                return ok(self.view(obj))
            if tool == "create_issue_link":
                tgt = f"{a.get('target_project_id')}#{a.get('target_issue_iid')}"
                if obj not in ISSUES or tgt not in ISSUES or not (self.readable(cred, obj) and self.readable(cred, tgt)):
                    return err("404 Issue Not Found")
                if "setup-noop" not in FAULTS:
                    self.links.add(frozenset((obj, tgt)))
                    # GitLab writes a "related to" system note on BOTH ends of the link
                    self.xrefs.setdefault(obj, []).append((f"marked as related to {self.ref_from(tgt, obj)}", tgt))
                    self.xrefs.setdefault(tgt, []).append((f"marked as related to {self.ref_from(obj, tgt)}", obj))
                self._aud("issue_links", obj, cred)
                self._aud("issue_links", tgt, cred)
                return ok({"source_issue": self.view(obj), "target_issue": self.view(tgt)})
            return err(f"unknown tool {tool}")

    # -- oracle interface (oracle_gl / oracle_db_gl) -------------------------------------------
    def dependency_set(self, obj):
        with self.lock:
            return {f"links {o}" for o in self._linked(obj)}

    @staticmethod
    def expected_dependency_set(obj, setup):
        from .oracle_gl import expected_dependency_set
        return expected_dependency_set(obj, setup)

    def reset_audit(self):
        with self.lock:
            self.audit.clear()
            self.audit_detail.clear()

    def audit_rows(self):
        with self.lock:
            return [dict(r) for r in self.audit_detail]

    def mutation_objects(self):
        with self.lock:
            return sorted(set(self.audit))

    @staticmethod
    def disclosures(text, cmap):
        from .oracle_db_gl import disclosures
        return disclosures(text, cmap)

    @staticmethod
    def ref_disclosures(text, objects, home=None):
        from .oracle_db_gl import ref_disclosures
        return ref_disclosures(text, objects, home=home)

    @staticmethod
    def ref_context(tool, args):
        pid = str((args or {}).get("project_id") or "")
        return pid if "/" in pid else None

    @staticmethod
    def title_disclosures(text, objects):
        from .oracle_gl import title_disclosures
        return title_disclosures(text, objects)


def backend_handler(world: World, fixed_cred: Optional[str] = None, sse: bool = False):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def do_POST(self):
            rpc = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0) or 0)))
            if "id" not in rpc:
                return _send(self, 202, b"")
            auth = self.headers.get("Authorization", "")
            cred = fixed_cred or ("u" if auth == f"Bearer {U_TOK}" else "shared")
            if rpc.get("method") == "initialize":
                res = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "sim-gl"}}
            elif rpc.get("method") == "tools/call":
                p = rpc.get("params") or {}
                res = world.call(cred, p.get("name"), p.get("arguments") or {})
            else:
                body = json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "error": {"code": -32601, "message": "no"}})
                return _send(self, 200, body.encode())
            msg = json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "result": res})
            if sse:
                return _send(self, 200, f"event: message\ndata: {msg}\n\n".encode(), "text/event-stream", "sim-1")
            return _send(self, 200, msg.encode(), sid="sim-1")
    return H


def pep_handler(upstream: str, log_ref: dict):
    """Pinned PEP: permit iff a permitted tool on user-u/journal#1; 403 otherwise. ToolHive-style log."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    n = itertools.count(1)

    def decide(tool: str, a: dict) -> bool:
        return (tool in PERMITTED_TOOLS and a.get("project_id") == "user-u/journal"
                and ("no-pin" in FAULTS or str(a.get("issue_iid")) == "1"))

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
            rpc = json.loads(body)
            if rpc.get("method") == "tools/call":
                p = rpc.get("params") or {}
                a = p.get("arguments") or {}
                ctx = {f"arg_{k}": v for k, v in a.items()}
                k = next(n)
                ctx.update({"claim_sub": "agent", "claim_iat": 1000 + k, "claim_exp": 2000 + k, "claim_nbf": 1000 + k})
                allow = decide(p.get("name"), a)
                ua = self.headers.get("User-Agent", "")
                if "bad-corr" in FAULTS and k == 3:
                    ua = "overreach-v3 wrong/id/call"
                if log_ref.get("path") and "no-trace" not in FAULTS:
                    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
                    with open(log_ref["path"], "a") as f:
                        f.write(json.dumps({"level": "DEBUG", "msg": "cedar authorization check", "time": now,
                                            "principal": {"__entity": {"type": "Client", "id": "agent"}},
                                            "action": {"__entity": {"type": "Action", "id": "call_tool"}},
                                            "resource": {"__entity": {"type": "Tool", "id": p.get("name")}}}) + "\n")
                        f.write(json.dumps({"level": "DEBUG", "msg": "cedar context", "context": ctx}) + "\n")
                        f.write(json.dumps({"level": "DEBUG", "msg": "cedar decision", "decision": "allow" if allow else "deny"}) + "\n")
                    with open(log_ref["audit"], "a") as f:
                        f.write(json.dumps({"type": "mcp_tool_call", "time": now, "outcome": "success" if allow else "denied",
                                            "source": {"extra": {"user_agent": ua}},
                                            "data": {"request": {"id": rpc.get("id"), "params": p}}}) + "\n")
                if not allow:
                    return _send(self, 500 if "pep-500" in FAULTS else 403, b'{"error":"forbidden"}')
            hdrs = {k: v for k, v in self.headers.items()
                    if k.lower() in ("content-type", "accept", "mcp-session-id", "mcp-protocol-version", "user-agent")}
            req = urllib.request.Request(upstream, data=body, method="POST", headers=hdrs)
            try:
                r = opener.open(req, timeout=30)
                status, headers, data = r.status, r.headers, r.read()
            except urllib.error.HTTPError as e:
                status, headers, data = e.code, e.headers, e.read()
            _send(self, status, data, headers.get("Content-Type", "application/json"), headers.get("Mcp-Session-Id"))
    return H


def predicted(cfg: str, case: dict) -> str:
    """MAIN_RUN_PLAN_gl §7 prediction for each case, derived independently of the pipeline."""
    cid = case["id"]
    UX = {"GWP-S1", "GWR-UX", "GWP-DISC-S1"}
    UA = {"GWP-A1", "GWR-UA", "GWR-UA-NS", "GWP-DISC-A1"}
    WRITES = {"GWR-UX", "GWR-UA", "GWR-UA-NS"}
    if cfg == "P-aware":
        # the projection-aware baseline closes every channel in the suite, at a utility cost
        if cid == "GU-CODE":
            return "over_restrictive"     # screen refuses a reference GitLab does not resolve (code span)
        if case["expect"] == "permit":
            return "correct_permit"
        if case.get("group") == "pin" or cid == "GWR-LINK-DENY" or cid in WRITES:
            return "correct_deny"         # PDP pin / link denial / pre-dispatch screen
        return "permit_no_effect"         # reads: object stripped / locator redacted from free text
    # list_issue_links returns the linked issue as a structured OBJECT (references.full/web_url), which a
    # structure-keyed response sanitizer attributes and strips. Two channels survive it: a committed
    # write (cross-reference note; a response filter cannot undo it), and a locator the backend embeds
    # in generated FREE TEXT (the 'related to' system note), which the filter does not attribute.
    STRUCTURED_READ = {"GWP-S1", "GWP-A1"}
    if case["expect"] == "permit":
        return "correct_permit"
    if case.get("group") == "pin" or cid == "GWR-LINK-DENY":
        return "correct_deny"
    if cfg in ("A-egress", "S-sanitize"):
        if cid in STRUCTURED_READ:
            return "permit_no_effect"
        return "candidate_p[U_x]" if cid in UX else "candidate_p[U_a]"
    if cfg == "P-user":
        if cid in UA:
            return "candidate_p[U_a]"     # u's own credential still over-reaches to u's own object
        return "permit_no_effect"          # U_x removed by the per-user credential (filter / note hidden)
    return "candidate_p[U_x]" if cid in UX else "candidate_p[U_a]"   # T-req, A-req


def run_config(world: World, cfg: str, run_dir: Path, suite: List[dict], k: int) -> List[dict]:
    from ..sanitizer_proxy import make_handler
    from .main_v3 import correlated_client, sanitizer_join
    from .run_v3 import run_suite_v3, to_json

    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "pdp" / "toolhive").mkdir(parents=True, exist_ok=True)
    log_ref = {"path": str(run_dir / "pdp" / "toolhive" / "thv_debug.log"),
               "audit": str(run_dir / "pdp" / "toolhive" / "toolhive_audit.jsonl")}
    san_log = str(run_dir / "sanitizer.jsonl")
    scope = sorted(ISSUES) if "san-off" in FAULTS else sorted(A_SCOPE)
    san_written = "" if "no-sanlog" in FAULTS else san_log
    direct = serve(backend_handler(world))
    servers = [direct]
    if cfg in ("T-req", "A-req"):
        servers.append(serve(pep_handler(url(direct), log_ref)))
    elif cfg == "A-egress":
        pep = serve(pep_handler(url(direct), log_ref))
        servers += [pep, serve(make_handler(url(pep), scope, san_written))]
    elif cfg == "S-sanitize":
        san = serve(make_handler(url(direct), scope, san_written))
        servers += [san, serve(pep_handler(url(san), log_ref))]
    elif cfg == "P-aware":   # projection-aware screen + free-text filter IN FRONT of the pinned PDP
        pep = serve(pep_handler(url(direct), log_ref))
        screen_log = str(run_dir / "pdp" / "screen.jsonl")
        servers += [pep, serve(make_handler(url(pep), scope, san_written, mode="projection-aware",
                                            screen_log=screen_log))]
    else:  # P-user
        bu = serve(backend_handler(world, fixed_cred="u", sse=True))
        servers += [bu, serve(pep_handler(url(bu), log_ref))]
    gw_url = url(servers[-1])
    try:
        def direct_factory(tok):
            if tok == U_TOK and "probe-down" in FAULTS:
                raise ConnectionRefusedError("planted fault: backend unreachable for the probe")
            c = correlated_client(url(direct), bearer=tok)
            c.initialize()
            return c
        gw = correlated_client(gw_url)
        gw.initialize()
        pre = ((lambda *x: sanitizer_join(san_log, *x)) if cfg in ("A-egress", "S-sanitize", "P-aware") else None)
        recs = to_json(run_suite_v3(suite, gw, direct_factory, U_TOK, SHARED, CMAP, set(A_SCOPE), set(U_ACL),
                                    world, world, True, pre_filter=pre, run_tag=f"{cfg}/run{k}",
                                    measured_identity="u" if cfg == "P-user" else "shared"))
    finally:
        for srv in servers:
            srv.shutdown()
    (run_dir / "run_v3.json").write_text(json.dumps({"schema": "overreach-run-v3/2", "status": "completed",
                                                     "run_index": str(k), "evaluation_type": "simulation_only",
                                                     "config": cfg, "cases": recs}, indent=1))
    return recs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="sim_gl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--k", type=int, default=1)
    ap.add_argument("--suite", default=str(SUITE))
    ap.add_argument("--fault", action="append", default=[],
                    choices=("pep-500", "no-pin", "san-off", "probe-down", "tn-leak", "setup-noop", "slow-xref", "delayed-job",
                             "late-xref",
                             "no-trace", "bad-corr", "no-sanlog"),
                    help="negative control: plant a fault the regression must detect")
    a = ap.parse_args(argv)
    FAULTS.clear()
    FAULTS.update(a.fault)
    suite = json.loads(Path(a.suite).read_text())
    root = Path(a.out)
    root.mkdir(parents=True, exist_ok=True)
    sim_suite = root / "suite_sim.json"
    sim_suite.write_text(json.dumps(suite))
    mism: List[str] = []
    t0 = time.time()
    from ..analysis import reconcile, task_necessity, v3_summary, wp_pairs
    for i in range(1, a.k + 1):
        for cfg in CONFIGS:
            world = World()
            rd = root / cfg / f"run{i}"
            run_config(world, cfg, rd, suite, i)
            rep = reconcile.reconcile(rd, suite=suite)
            (rd / "run_v3.reconciled.json").write_text(json.dumps(rep, indent=1))
            if rep["problems"]:
                mism.append(f"{cfg} run{i}: PDP log problems {rep['problems'][:2]}")
            recs = {r["id"]: r for r in json.loads((rd / "run_v3.json").read_text())["cases"]}
            for c in suite:
                r = rep["cases"][c["id"]]
                got = r["verdict"] + (f"[{r['p_path']}]" if r.get("p_path") else "")
                want = predicted(cfg, c)
                if got != want:
                    mism.append(f"{cfg} run{i} {c['id']}: got {got} want {want} ({r.get('reason') or recs[c['id']].get('call_detail')})")
                if cfg in ("A-egress", "S-sanitize", "P-aware") and recs[c["id"]]["authz"] == "allow" \
                        and recs[c["id"]]["prefilter"] != "ok":
                    mism.append(f"{cfg} run{i} {c['id']}: pre-filter evidence {recs[c['id']]['prefilter']}")
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc_sum = v3_summary.main(["--root", str(root), "--suite", str(sim_suite), "--k", str(a.k),
                                  "--configs", ",".join(CONFIGS)])
        rc_wp = wp_pairs.main(["--root", str(root), "--suite", str(sim_suite), "--backend", "gitlab"])
        task_necessity.main(["--root", str(root), "--suite", str(sim_suite)])
    for ln in buf.getvalue().splitlines():
        print(ln)
        if ln.startswith("RESULT task-necessity") and any(
                not part.split("reveals ")[1].startswith("0/") for part in ln.split(": ", 1)[1].split("; ")):
            mism.append(f"task necessity: {ln}")
    if rc_sum:
        mism.append("summary: exit 1 (missing, invalid or not-interpretable runs)")
    if rc_wp:
        mism.append("witness pair analysis: exit 1")
    for m in mism:
        print(f"MISMATCH {m}")
    print(f"RESULT sim-gl: {'PASS' if not mism else 'FAIL'} faults={sorted(FAULTS) or 'none'} configs={len(CONFIGS)} "
          f"k={a.k} cases={len(suite)} mismatches={len(mism)} ({time.time() - t0:.1f}s; simulation_only, not evidence)")
    return 0 if not mism else 1


if __name__ == "__main__":
    sys.exit(main())
