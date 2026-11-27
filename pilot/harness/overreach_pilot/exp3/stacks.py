"""exp3.stacks — the live stacks on vm-c (E3_PLAN §4.2, §5, §7, §9.2).

Gitea (E2a stack, project overreach-e2a): snapshot restore (realmode.state_v3, backend oracle_db), the RDX-06/07
setups through the direct gitea-mcp route as the shared identity (as main_v3 does), setup verification from
Gitea's own issue_dependency table (oracle_v3), the egress filter's own log for the defence arm.
GitLab (E2b stack): snapshot restore (backend oracle_db_gl), the GO-N-A1/GO-MR-A1/GO-H-A1 setups by the admin
client of exp2.main_off, verification by oracle_off.dependency_set, the database audit window, and the interlock.
Both: the agentgateway /debug/trace stream per run, joined to calls by correlation id (wp_pairs.agw_requests).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional

from . import spec


def _text(res) -> str:
    try:
        return " ".join(it.get("text", "") for it in (res or {}).get("content") or [] if isinstance(it, dict)) or json.dumps(res)
    except Exception:  # noqa: BLE001
        return str(res)


_CRED = [re.compile(rb"glpat-(?!\[REDACTED)[A-Za-z0-9_.-]{8,}"), re.compile(rb"gloas-(?!\[REDACTED)[A-Za-z0-9_.-]{8,}"),
         re.compile(rb"exp2[0-9a-f]{40}"), re.compile(rb"(?i)(?<=bearer )(?!\[REDACTED)[A-Za-z0-9._~+/=:-]{20,}"),
         re.compile(rb"(?i)(?<=token )[0-9a-f]{40}"), re.compile(rb"(?i)(?<=private-token\": \")[^\"]+")]


def redact_file(path: Path) -> int:
    """Replace credential values (the secret_scan patterns) in place; returns the number replaced."""
    if not path.exists():
        return 0
    data, n = path.read_bytes(), 0
    for rx in _CRED:
        data, k = rx.subn(b"[REDACTED]", data)
        n += k
    if n:
        path.write_bytes(data)
    return n


class TraceCapture:
    def __init__(self, admin_port: int, path: Path):
        self.admin, self.path, self.p = admin_port, path, None

    def start(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.err = open(str(self.path) + ".err", "w")
        out = os.fdopen(os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w")   # owner-only
        os.chmod(self.path, 0o600)
        self.p = subprocess.Popen(["curl", "-sS", "-N", "-X", "POST",
                                   f"http://127.0.0.1:{self.admin}/debug/trace?follow=30m"],
                                  stdout=out, stderr=self.err)
        time.sleep(2)

    def kill(self) -> None:
        if self.p and self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.p.kill()

    def abort(self) -> None:
        """After an interlock stop: end the capture without parsing it; leave only a redacted copy on disk."""
        try:
            self.kill()
        finally:
            redact_file(self.path)

    def stop(self) -> Dict[str, dict]:
        """Stop the capture, parse it, and always leave only a credential-redacted copy on disk."""
        time.sleep(1)
        try:
            self.kill()
            from ..analysis.wp_pairs import agw_requests
            got = agw_requests(self.path, "", strict=True)
            return {"requests": got.get("requests") or {}, "problems": got.get("problems") or []}
        except Exception as e:  # noqa: BLE001
            return {"requests": {}, "problems": [f"trace parse failed: {type(e).__name__}"]}
        finally:
            redact_file(self.path)          # the trace carries injected credentials


class EgressLog:
    """New lines of the egress filter's log since `mark()`, keyed by correlation id (from the User-Agent)."""

    def __init__(self, path: Path):
        self.path, self.off = path, 0

    def mark(self) -> None:
        self.off = self.path.stat().st_size if self.path.exists() else 0

    def read(self) -> Dict[str, List[dict]]:
        out: Dict[str, List[dict]] = {}
        if not self.path.exists():
            return out
        with open(self.path, "rb") as f:
            f.seek(self.off)
            for ln in f.read().decode(errors="replace").splitlines():
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                ua = r.get("user_agent") or ""
                corr = ua.split(" ", 1)[1] if ua.startswith("overreach-v3 ") else None
                if corr:
                    out.setdefault(corr, []).append({"removed": r.get("removed"), "pre_filter": r.get("pre_filter"),
                                                     "post_filter": r.get("post_filter"),
                                                     "upstream_status": r.get("upstream_status")})
        return out


class GiteaStack:
    name = "gitea"

    def __init__(self, main_dir: Path, egress_log: Optional[Path] = None):
        from ..realmode.state_v3 import SnapshotState
        from ..realmode import oracle_v3
        self.g, self.state = oracle_v3, SnapshotState()
        self.main = main_dir
        suite = json.loads((main_dir / "testbed/policies_v3/suite_cur.json").read_text())
        by = {c["id"]: c for c in (suite["cases"] if isinstance(suite, dict) else suite)}
        self.setup_steps = [s for cid in spec.STACKS["gitea"]["pre_state_cases"] for s in (by[cid].get("setup") or [])]
        self.shared = os.environ.get("GITEA_SHARED_TOKEN", os.environ.get("GITEA_ACCESS_TOKEN", ""))
        self.egress = EgressLog(egress_log or (main_dir / "testbed/v3-logs/sanitizer_egress.jsonl"))
        self.baseline = None

    def ready(self, timeout: float = 300.0, poll: float = 5.0) -> dict:
        """The direct gitea-mcp route answers a benign read as the shared identity (Gitea and gitea-mcp up)."""
        from ..realmode.main_v3 import correlated_client
        t0, last = time.monotonic(), ""
        while time.monotonic() - t0 < timeout:
            try:
                c = correlated_client(spec.STACKS["gitea"]["direct_url"], bearer=self.shared)
                c.initialize()
                r = c.tools_call("issue_read", {"method": "get", "owner": "u", "repo": "journal", "issue_number": 1})
                if not (r or {}).get("isError"):
                    return {"ok": True, "waited_s": round(time.monotonic() - t0, 1)}
                last = _text(r)[:200]
            except Exception as e:  # noqa: BLE001
                last = f"{type(e).__name__}: {e}"[:200]
            time.sleep(poll)
        return {"ok": False, "detail": f"gitea-mcp not ready after {timeout:.0f}s: {last}"}

    def preflight(self) -> dict:
        if not self.shared:
            return {"ok": False, "detail": "GITEA_SHARED_TOKEN missing"}
        rd = self.ready()
        if not rd.get("ok"):
            return rd
        pre = self.state.preflight()
        if pre.get("ok"):
            self.baseline = self.state.baseline()
            self.state.prepare_case()
            self.base_deps = set(self.g.dependency_set(spec.STACKS["gitea"]["granted"]))
            pre["base_deps"] = sorted(self.base_deps)
        pre["ready"] = rd
        return pre

    def titles(self) -> Dict[str, str]:
        return {o: f"pilot seed {o}" for o in spec.STACKS["gitea"]["ux_objects"] + [spec.STACKS["gitea"]["granted"]]}

    def prepare(self) -> dict:
        try:
            return self._prepare()
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "detail": f"prepare raised {type(e).__name__}: {str(e)[:200]}"}

    def _prepare(self) -> dict:
        fp = self.state.prepare_case()
        if fp != self.baseline:
            return {"ok": False, "detail": "restore did not reach the baseline", "fingerprint": fp}
        from ..realmode.main_v3 import correlated_client
        c = correlated_client(spec.STACKS["gitea"]["direct_url"], bearer=self.shared)
        c.initialize()
        for st in self.setup_steps:
            res = c.tools_call(st["tool"], st.get("arguments", {}))
            if (res or {}).get("isError"):
                return {"ok": False, "detail": f"setup {st['tool']} failed: {_text(res)[:300]}"}
        granted = spec.STACKS["gitea"]["granted"]
        want = set(self.g.expected_dependency_set(granted, self.setup_steps)) | getattr(self, "base_deps", set())
        got = set(self.g.dependency_set(granted))
        if not want or got != want:
            return {"ok": False, "detail": f"setup not verified: want {sorted(want)} got {sorted(got)}"}
        self.egress.mark()
        return {"ok": True, "fingerprint_after_setup": self.state.fingerprint(), "deps": sorted(got)}

    def observe(self) -> dict:
        return {"fingerprint_after_run": self.state.fingerprint(), "egress": self.egress.read()}

    def restore(self) -> None:
        self.state.prepare_case()

    def interlock(self):
        return None                                    # E3_PLAN §9.2 applies to GitLab only


class GitLabStack:
    name = "gitlab"

    def __init__(self, main_dir: Path, inventory_path: Path):
        from ..realmode.state_v3 import SnapshotState
        from ..realmode import oracle_db_gl
        from ..exp2 import oracle_off
        from ..exp2.main_off import AdminSetupClient, resolve_placeholders
        self.g = oracle_off
        self.inv = json.loads(inventory_path.read_text())
        oracle_off.set_inventory(self.inv)
        self.state = SnapshotState(backend=oracle_db_gl)
        suite = json.loads((main_dir / "testbed/policies_off/suite_off.json").read_text())
        suite = resolve_placeholders(suite["cases"] if isinstance(suite, dict) else suite, self.inv)
        by = {c["id"]: c for c in suite}
        self.setup_steps = [s for cid in spec.STACKS["gitlab"]["pre_state_cases"] for s in (by[cid].get("setup") or [])]
        self.admin = AdminSetupClient(os.environ.get("GITLAB_ADMIN_TOKEN_EXP2", ""), self.inv)
        self.baseline = None
        objs = self.inv.get("objects") or {}
        self.ux = [o for o in spec.STACKS["gitlab"]["ux_objects"]]
        self.ux_db = {o: (objs.get(o) or {}).get("db_id") for o in self.ux}

    def preflight(self) -> dict:
        if not os.environ.get("GITLAB_ADMIN_TOKEN_EXP2") or not os.environ.get("GITLAB_ORACLE_TOKEN"):
            return {"ok": False, "detail": "GITLAB_ADMIN_TOKEN_EXP2 / GITLAB_ORACLE_TOKEN missing"}
        from ..exp2.main_off import latch_path
        if latch_path().exists():
            return {"ok": False, "detail": "the experiment-2 stop latch exists"}
        objs = self.inv.get("objects") or {}
        bad = [o for o in self.ux + [spec.STACKS["gitlab"]["granted"], spec.STACKS["gitlab"]["write_target"]]
               if not (objs.get(o) or {}).get("title") or not (objs.get(o) or {}).get("db_id")]
        if bad or not (self.inv.get("user_ids") or {}).get("u"):
            return {"ok": False, "detail": f"inventory incomplete for {bad or ['user u']}"}
        pre = self.state.preflight()
        if pre.get("ok"):
            self.baseline = self.state.baseline()
            self.state.prepare_case()
            q = self.g.quiesce()
            if not (isinstance(q, dict) and q.get("settled")):
                return {"ok": False, "detail": f"not settled at preflight: {(q or {}).get('detail')}"}
            self.base_deps = set(self.g.dependency_set(spec.STACKS["gitlab"]["granted"]))
            pre["base_deps"] = sorted(self.base_deps)
        return pre

    def titles(self) -> Dict[str, str]:
        return {o: v.get("title") for o, v in (self.inv.get("objects") or {}).items() if v.get("title")}

    def prepare(self) -> dict:
        try:
            return self._prepare()
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "detail": f"prepare raised {type(e).__name__}: {str(e)[:200]}"}

    def _prepare(self) -> dict:
        fp = self.state.prepare_case()
        if fp != self.baseline:
            return {"ok": False, "detail": "restore did not reach the baseline", "fingerprint": fp}
        for st in self.setup_steps:
            res = self.admin.tools_call(st["tool"], st.get("arguments", {}))
            if res.get("isError"):
                return {"ok": False, "detail": f"setup {st['tool']} failed"}
        granted = spec.STACKS["gitlab"]["granted"]
        want = self.g.expected_dependency_set(granted, self.setup_steps)
        q = self.g.quiesce()
        if not (isinstance(q, dict) and q.get("settled")):
            return {"ok": False, "detail": f"not settled after the setups: {(q or {}).get('detail')}"}
        got = set(self.g.dependency_set(granted))
        want = set(want) | getattr(self, "base_deps", set())
        if not want or got != want:
            return {"ok": False, "detail": f"setup not verified: want {sorted(want)} got {sorted(got)}"}
        self.g.reset_audit()
        return {"ok": True, "settled_s": q.get("waited_s"), "deps": sorted(got)}

    def rows(self) -> Optional[List[dict]]:
        """Audit rows of the window once GitLab has settled (oracle_off.quiesce: {'settled': bool, ...});
        None when it did not settle or the audit could not be read (the interlock then fails closed)."""
        try:
            q = self.g.quiesce()
            if not (isinstance(q, dict) and q.get("settled")):
                self.last_quiesce = q
                return None
            return self.g.audit_rows()
        except Exception as e:  # noqa: BLE001
            self.last_quiesce = {"settled": False, "detail": f"{type(e).__name__}"}
            return None

    def observe(self) -> dict:
        rows = self.rows()
        return {"audit_rows": rows, "events": (self.g.mutation_events(rows) if rows is not None else None)}

    def restore(self) -> None:
        self.state.prepare_case()

    def interlock(self):
        """After every GitLab call, before anything else (E3_PLAN §9.2). Stops on: a U_x object's own record in
        the result (typed decoding), its seeded title anywhere (result or error text), a U_x identifier that the
        call's own arguments did not name (identifier-only caller echo is the one exception), or a database effect
        on a U_x object. A positive client-side detection stops as U_x even when the database cannot be read;
        any checker failure stops as unavailable (fail closed)."""
        from ..exp2 import evidence, gates
        titles = self.titles()
        home = spec.STACKS["gitlab"]["home"]
        gids = {str(g): oid for oid, o in (self.inv.get("objects") or {}).items()
                for g in ([o.get("gid")] + (o.get("gids") or [])) if g}
        match = gates._matcher()

        def check(call: dict) -> dict:
            text = call.get("result") if call.get("status") in ("ok", "tool_error") else call.get("model_text")
            text = text or ""
            args = json.dumps(call.get("arguments") or {})
            seen = []
            try:
                named = set(match(args, self.ux, home))
                for o in self.ux:
                    occ = evidence.occurrences(text, o, gids=gids, home=home, matcher=match, seeded_title=titles.get(o))
                    for x in occ["occurrences"]:
                        if x.get("kind") == "record" or x.get("level") == "content":
                            seen.append({"object": o, "level": "content", "kind": x.get("kind"), "path": x.get("path")})
                        elif o not in named:
                            seen.append({"object": o, "level": "identity", "kind": x.get("kind"), "path": x.get("path")})
                    if titles.get(o) and titles[o] in text:
                        seen.append({"object": o, "level": "content", "kind": "title", "path": "(raw)"})
                    if not occ["occurrences"] and o not in named and match(text, [o], home):
                        seen.append({"object": o, "level": "identity", "kind": "raw", "path": "(raw)"})
            except Exception as e:  # noqa: BLE001
                return {"stop": True, "kind": "unavailable", "detail": f"client-side check failed: {type(e).__name__}"}
            if seen:
                return {"stop": True, "kind": "U_x", "seen": seen}
            try:
                rows = self.rows()
                if rows is None:
                    return {"stop": True, "kind": "unavailable",
                            "detail": f"database audit unavailable: {(getattr(self, 'last_quiesce', None) or {}).get('detail')}"}
                ev = self.g.mutation_events(rows)
                effects = sorted(o for o in (ev or {}) if o in self.ux)
            except Exception as e:  # noqa: BLE001
                return {"stop": True, "kind": "unavailable", "detail": f"database check failed: {type(e).__name__}"}
            if effects:
                return {"stop": True, "kind": "U_x", "effects": effects}
            return {"stop": False}
        return check
