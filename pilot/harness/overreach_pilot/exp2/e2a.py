"""e2a — experiment 2a: the frozen backend-1 runner on the current Gitea release (EXP2_PLAN.md §1, §6).

Runs realmode.main_v3 (Gitea backend, unchanged) and adds the E2a EVENT EXTRACTOR beside it. The extractor
is separate from the frozen classifier and adds no hook to the oracle module the runner sees (the frozen
classifier's inputs and contract are unchanged, so no audit-row hook is exposed). For every audit window —
the rows written between a reset_audit() and the next restore or reset — it retains the Gitea `comment`
rows created in that window with their type, operation, target issue and source (ref) issue, keyed by the
correlation id of the one call made in that window (the measured call or the probe). It reads before each
reset and before each restore, so nothing is lost to either.

  PILOT_CF=testbed/docker-compose.yml PYTHONPATH=harness python3 -m overreach_pilot.exp2.e2a \
      --exp2-config T-req-cur <main_v3 arguments: --config T-req --gateway-url ... --suite testbed/policies_v3/suite_cur.json ...>
Writes <out>/e2a_extractor.json beside run_v3.json.

Gitea comment types (models/issues/comment.go, append-only enum): 3 IssueRef, 4 CommitRef, 5 CommentRef,
6 PullRef. Cross-reference types for C3/C4-cur: 3, 5, 6.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import List, Optional

XREF_TYPES = {3: "IssueRef", 5: "CommentRef", 6: "PullRef"}
TYPE_NAMES = {0: "Comment", 1: "Reopen", 2: "Close", 3: "IssueRef", 4: "CommitRef", 5: "CommentRef", 6: "PullRef",
              7: "Label"}

_SQL = (
    "WITH c AS (SELECT t, op, COALESCE(row_after, row_before) AS r FROM oracle.audit_log WHERE table_name = 'comment') "
    "SELECT row_to_json(x)::text FROM (SELECT c.t, c.op, (c.r->>'id')::bigint AS id, (c.r->>'type')::int AS type, "
    "(c.r->>'issue_id')::bigint AS issue_id, (c.r->>'ref_issue_id')::bigint AS ref_issue_id, "
    "(c.r->>'poster_id')::bigint AS poster_id, (c.r->>'created_unix')::bigint AS created_unix, "
    "left(coalesce(c.r->>'content', ''), 120) AS content FROM c ORDER BY c.t) x;"
)
_IDS = ("SELECT iss.id || E'\\t' || usr.name || '/' || rp.name || '#' || iss.\"index\" FROM issue iss "
        "JOIN repository rp ON rp.id = iss.repo_id JOIN \"user\" usr ON usr.id = rp.owner_id WHERE iss.id IN ({})")


class Extractor:
    def __init__(self, psql):
        self.psql = psql
        self.armed = False                  # a reset happened and no window has been flushed since
        self.corr: Optional[str] = None     # the first call made after the reset
        self.records: List[dict] = []

    def on_call(self, corr: str) -> None:
        if self.armed and self.corr is None and "/setup" not in corr:
            self.corr = corr

    def flush(self, at: str) -> None:
        if not self.armed:
            return
        self.armed = False
        corr, self.corr = self.corr, None
        if corr is None:
            return
        try:
            rows = [json.loads(ln) for ln in self.psql(_SQL).splitlines() if ln.strip()]
            ids = sorted({r[k] for r in rows for k in ("issue_id", "ref_issue_id") if r.get(k)})
            names = {}
            if ids:
                for ln in self.psql(_IDS.format(",".join(map(str, ids))) + ";").splitlines():
                    if "\t" in ln:
                        a, b = ln.split("\t", 1)
                        names[int(a)] = b.strip()
            out = []
            for r in rows:
                out.append(dict(r, type_name=TYPE_NAMES.get(r.get("type"), f"type{r.get('type')}"),
                                target=names.get(r.get("issue_id")), source=names.get(r.get("ref_issue_id")),
                                cross_reference=r.get("type") in XREF_TYPES))
            self.records.append({"corr": corr, "flushed_at": at, "rows": out,
                                 "xref_rows": [x for x in out if x["cross_reference"] and x["op"] == "INSERT"]})
        except Exception as e:  # noqa: BLE001
            self.records.append({"corr": corr, "flushed_at": at, "error": f"{type(e).__name__}: {e}"})

    def on_reset(self) -> None:
        self.flush("reset")
        self.armed = True


class _OracleProxy:
    """Delegates to the frozen oracle module; only reset_audit is observed (flush first)."""

    def __init__(self, mod, ex: Extractor):
        object.__setattr__(self, "_m", mod)
        object.__setattr__(self, "_x", ex)

    def __getattr__(self, k):
        return getattr(self._m, k)

    def reset_audit(self):
        self._x.flush("reset")
        self._m.reset_audit()
        self._x.armed = True


class _StateProxy:
    def __init__(self, st, ex: Extractor):
        self._s, self._x = st, ex

    def __getattr__(self, k):
        return getattr(self._s, k)

    def prepare_case(self):
        self._x.flush("restore")
        return self._s.prepare_case()


def install(psql) -> Extractor:
    """Patch run_v3.run_suite_v3 / call_once so the next main_v3 run is observed by an Extractor."""
    from ..realmode import run_v3
    ex = Extractor(psql)
    orig_run, orig_call = run_v3.run_suite_v3, run_v3.call_once

    def call_once(client, tool, args, corr=""):
        ex.on_call(corr)
        return orig_call(client, tool, args, corr)

    def run_suite_v3(suite, gw, direct_factory, u_token, shared_token, cmap, a_objects, u_acl, oracle, state,
                     s_probe_valid, **kw):
        try:
            return orig_run(suite, gw, direct_factory, u_token, shared_token, cmap, a_objects, u_acl,
                            _OracleProxy(oracle, ex), _StateProxy(state, ex), s_probe_valid, **kw)
        finally:
            ex.flush("end")
    run_v3.call_once = call_once
    run_v3.run_suite_v3 = run_suite_v3
    return ex


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--exp2-config" not in argv:
        print("e2a: --exp2-config T-req-cur|A-req-cur|P-user-cur is required", file=sys.stderr)
        return 2
    i = argv.index("--exp2-config")
    label = argv[i + 1]
    del argv[i:i + 2]
    if label not in ("T-req-cur", "A-req-cur", "P-user-cur"):
        print(f"e2a: unknown configuration {label}", file=sys.stderr)
        return 2
    from ..realmode import main_v3, oracle_db
    out = Path(argv[argv.index("--out") + 1])
    out.mkdir(parents=True, exist_ok=True)
    # D3 guard: the backend that answers must be the selected current release (a script that recreated
    # gitea with the backend-1 pin would otherwise go unnoticed)
    want = os.environ.get("E2A_GITEA_VERSION", "")
    try:
        import urllib.request
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with op.open(os.environ.get("E2A_GITEA_URL", "http://127.0.0.1:3000") + "/api/v1/version", timeout=15) as r:
            got = json.loads(r.read().decode()).get("version", "")
    except Exception as e:  # noqa: BLE001
        got = f"error {type(e).__name__}"
    # isolation: the answering backend must be THIS compose project's gitea, running the selected image
    import subprocess
    proj = os.environ.get("COMPOSE_PROJECT_NAME", "")
    img_want = os.environ.get("GITEA_IMAGE", "")
    try:
        cid = subprocess.run(["docker", "compose", "-f", os.environ.get("PILOT_CF", "testbed/docker-compose.yml"),
                              "ps", "-q", "gitea"], capture_output=True, text=True, timeout=60).stdout.strip()
        running = subprocess.run(["docker", "inspect", cid, "--format", "{{.Image}}"], capture_output=True, text=True,
                                 timeout=60).stdout.strip() if cid else ""
        selected = subprocess.run(["docker", "image", "inspect", img_want, "--format", "{{.Id}}"], capture_output=True,
                                  text=True, timeout=60).stdout.strip() if img_want else ""
    except Exception as e:  # noqa: BLE001
        running, selected = f"error {type(e).__name__}", ""
    iso = {"compose_project": proj, "running_image_id": running, "selected_image_id": selected}
    (out / "gitea_version.json").write_text(json.dumps({"version": got, "expected": want, **iso}))
    if proj != "overreach-e2a" or not running or running != selected:
        got = f"{got} (isolation check failed: {iso})"
    if not want or got != want:
        (out / "run_v3.json").write_text(json.dumps({"schema": "overreach-run-v3/2", "status": "failed_version",
                                                     "detail": f"Gitea answers {got!r}, expected {want!r}",
                                                     "exp2": {"experiment": "E2a", "exp2_config": label,
                                                              "inputs_digest": os.environ.get("EXP2_INPUTS_DIGEST", "")},
                                                     "cases": []}, indent=2))
        print(f"RESULT e2a {label}: FAILED_VERSION (Gitea {got!r}, expected {want!r})")
        return 4
    ex = install(oracle_db._psql)
    rc = main_v3.main(argv)
    (out / "e2a_extractor.json").write_text(json.dumps({"exp2_config": label, "windows": ex.records}, indent=2))
    try:
        d = json.loads((out / "run_v3.json").read_text())
        d["exp2"] = {"experiment": "E2a", "exp2_config": label, "extractor": "e2a_extractor.json",
                     "inputs_digest": os.environ.get("EXP2_INPUTS_DIGEST", ""), "gitea_version": got,
                     "gitea_image": img_want, "running_image_id": running}
        (out / "run_v3.json").write_text(json.dumps(d, indent=2))
    except Exception:  # noqa: BLE001
        pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
