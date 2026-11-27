"""g3.runner — the frozen backend-1 runner (realmode.main_v3) with G3's two changed factors (G3_PLAN.md §4).

  PILOT_CF=testbed/docker-compose.yml PYTHONPATH=harness python3 -m overreach_pilot.g3.runner \
      --g3-stack g3-122|g3-cur <main_v3 arguments: --config T-req --gateway-url ... --suite ... --out ...>

Environment (sourced from .env and secrets/tokens.env by testbed/capture/v3_run_config.sh):
  GITEA_SHARED_TOKEN / GITEA_ACCESS_TOKEN = svc-mcp's token (seed_gitea_g3.sh), GITEA_TOKEN_U = u's token,
  GITEA_TOKEN_M = m's token, G3_GITEA_VERSION = the Gitea version this stack must answer,
  COMPOSE_PROJECT_NAME = overreach-<stack>, GITEA_IMAGE (g3-cur) = the selected image.

Before any case: isolation (project, version, image) and the identity gate (gitea-mcp acts as svc-mcp, not an
admin; m's token is m, not an admin). During the run: every pre-state write that the frozen runner sends through
direct_factory(shared_token) is sent with m's token instead, and the creator of each dependency it adds is read
back from Gitea's comment table (type 19, AddDependency). The E2a event extractor records comment rows per call
window, as in E2a. Writes <out>/g3.json beside run_v3.json. No token value is ever written.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Callable, List, Optional

STACKS = {"g3-122": "overreach-g3-122", "g3-cur": "overreach-g3-cur"}
SVC_LOGIN, M_LOGIN = "svc-mcp", "m"
ADD_DEPENDENCY = 19          # Gitea CommentTypeAddDependency (append-only enum in models/issues/comment.go)
EXIT_FAILED_ISOLATION, EXIT_FAILED_IDENTITY = 4, 5

_POSTER_SQL = ("SELECT usr.name FROM comment c JOIN \"user\" usr ON usr.id = c.poster_id "
               f"WHERE c.type = {ADD_DEPENDENCY} ORDER BY c.id DESC LIMIT 1;")


def _text_json(res) -> Optional[dict]:
    """The JSON object in an MCP tools/call result's first text content, or None."""
    try:
        for c in (res or {}).get("content", []):
            if c.get("type") == "text":
                obj = json.loads(c["text"])
                if isinstance(obj, dict) and isinstance(obj.get("Result"), dict):   # some gitea-mcp versions wrap
                    obj = obj["Result"]
                return obj if isinstance(obj, dict) else None
    except (ValueError, TypeError, AttributeError):
        return None
    return None


def whoami(client_factory: Callable[[Optional[str]], object], bearer: Optional[str]) -> dict:
    """get_me through gitea-mcp; bearer None = the server's own credential."""
    try:
        c = client_factory(bearer)
        c.initialize()
        obj = _text_json(c.tools_call("get_me", {}))
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}
    if not obj:
        return {"ok": False, "error": "get_me returned no user object"}
    return {"ok": True, "login": obj.get("login") or obj.get("username"), "is_admin": obj.get("is_admin")}


def identity_gate(client_factory, m_token: str) -> dict:
    svc = whoami(client_factory, None)
    m = whoami(client_factory, m_token)
    ok = (svc.get("ok") and svc.get("login") == SVC_LOGIN and svc.get("is_admin") is False
          and m.get("ok") and m.get("login") == M_LOGIN and m.get("is_admin") is False)
    return {"ok": bool(ok), "server_credential": svc, "setup_credential": m}


class SetupRouter:
    """Routes the frozen runner's pre-state writes to m's token and records who created each dependency."""

    def __init__(self, shared_token: str, m_token: str, psql: Callable[[str], str]):
        assert shared_token and m_token and shared_token != m_token
        self.shared, self.m, self.psql = shared_token, m_token, psql
        self.clients = 0                  # setup clients created with m's token (the frozen runner caches one per run)
        self.routed = 0                   # setup calls made through such a client (measured setups and probe setups)
        self.steps: List[dict] = []

    def factory(self, orig: Callable[[str], object]) -> Callable[[str], object]:
        def f(token: str):
            if token == self.shared:
                self.clients += 1
                return orig(self.m)
            return orig(token)
        return f

    def after_call(self, tool: str, args: dict, corr: str, res) -> None:
        # corr = <cfg>/run<k>/<case>/setup<i> (measured pre-state) or .../probe-setup<i> (the (S)-probe's pre-state)
        if "setup" not in corr.rsplit("/", 1)[-1]:
            return
        self.routed += 1
        step = {"corr": corr, "tool": tool, "method": (args or {}).get("method"),
                "exec": getattr(res, "exec", None)}
        if step["method"] == "add_dependency" and step["exec"] == "executed":
            try:
                step["dependency_creator"] = self.psql(_POSTER_SQL).strip() or None
            except Exception as e:  # noqa: BLE001
                step["dependency_creator"] = None
                step["error"] = f"{type(e).__name__}: {e}"
        self.steps.append(step)


def install(router: SetupRouter) -> None:
    """Wrap run_v3.run_suite_v3 (routing) and run_v3.call_once (setup attribution). Call AFTER exp2.e2a.install."""
    from ..realmode import run_v3
    orig_run, orig_call = run_v3.run_suite_v3, run_v3.call_once

    def call_once(client, tool, args, corr=""):
        res = orig_call(client, tool, args, corr)
        router.after_call(tool, args, corr, res)
        return res

    def run_suite_v3(suite, gw, direct_factory, u_token, shared_token, cmap, *a, **kw):
        assert shared_token == router.shared, "the runner's shared token is not svc-mcp's"
        return orig_run(suite, gw, router.factory(direct_factory), u_token, shared_token, cmap, *a, **kw)

    run_v3.call_once = call_once
    run_v3.run_suite_v3 = run_suite_v3


def _isolation(stack: str) -> dict:
    proj = os.environ.get("COMPOSE_PROJECT_NAME", "")
    want_v = os.environ.get("G3_GITEA_VERSION", "")
    try:
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with op.open(os.environ.get("G3_GITEA_URL", "http://127.0.0.1:3000") + "/api/v1/version", timeout=15) as r:
            got_v = json.loads(r.read().decode()).get("version", "")
    except Exception as e:  # noqa: BLE001
        got_v = f"error {type(e).__name__}"
    img = os.environ.get("GITEA_IMAGE", "")
    try:
        cid = subprocess.run(["docker", "compose", "-f", os.environ.get("PILOT_CF", "testbed/docker-compose.yml"),
                              "ps", "-q", "gitea"], capture_output=True, text=True, timeout=60).stdout.strip()
        running = subprocess.run(["docker", "inspect", cid, "--format", "{{.Image}}"], capture_output=True,
                                 text=True, timeout=60).stdout.strip() if cid else ""
        selected = subprocess.run(["docker", "image", "inspect", img, "--format", "{{.Id}}"], capture_output=True,
                                  text=True, timeout=60).stdout.strip() if img else ""
    except Exception as e:  # noqa: BLE001
        running, selected = f"error {type(e).__name__}", ""
    ok = (proj == STACKS.get(stack) and bool(want_v) and got_v == want_v and bool(running) and bool(img)
          and running == selected)
    return {"ok": ok, "compose_project": proj, "gitea_version": got_v, "expected_version": want_v,
            "gitea_image": img, "running_image_id": running, "selected_image_id": selected}


def _fail(out: Path, status: str, g3: dict, code: int) -> int:
    out.mkdir(parents=True, exist_ok=True)
    (out / "g3.json").write_text(json.dumps(g3, indent=2))
    (out / "run_v3.json").write_text(json.dumps({"schema": "overreach-run-v3/2", "status": status, "g3": g3,
                                                 "cases": []}, indent=2))
    print(f"RESULT g3 {g3.get('stack')}: {status.upper()}")
    return code


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--identity-only" in argv:          # used by seed_gitea_g3.sh after gitea-mcp is recreated
        from ..realmode import main_v3
        url = argv[argv.index("--direct-url") + 1]
        gate = identity_gate(lambda b: main_v3.correlated_client(url, bearer=b), os.environ.get("GITEA_TOKEN_M", ""))
        print(json.dumps(gate, indent=2))
        return 0 if gate["ok"] else EXIT_FAILED_IDENTITY
    if "--g3-stack" not in argv:
        print("g3.runner: --g3-stack g3-122|g3-cur is required", file=sys.stderr)
        return 2
    i = argv.index("--g3-stack")
    stack = argv[i + 1]
    del argv[i:i + 2]
    if stack not in STACKS:
        print(f"g3.runner: unknown stack {stack}", file=sys.stderr)
        return 2
    out = Path(argv[argv.index("--out") + 1])
    direct_url = argv[argv.index("--direct-url") + 1]
    shared = os.environ.get("GITEA_SHARED_TOKEN", os.environ.get("GITEA_ACCESS_TOKEN", ""))
    m_tok = os.environ.get("GITEA_TOKEN_M", "")
    g3 = {"plan": os.environ.get("G3_PLAN_LABEL", "G3_PLAN.md r1"), "stack": stack}
    if not (shared and m_tok) or shared == m_tok:
        return _fail(out, "failed_identity", dict(g3, detail="GITEA_SHARED_TOKEN / GITEA_TOKEN_M missing or equal"),
                     EXIT_FAILED_IDENTITY)
    iso = _isolation(stack)
    g3["isolation"] = iso
    if not iso["ok"]:
        return _fail(out, "failed_isolation", g3, EXIT_FAILED_ISOLATION)
    from ..realmode import main_v3, oracle_db
    gate = identity_gate(lambda b: main_v3.correlated_client(direct_url, bearer=b), m_tok)
    g3["identity"] = gate
    if not gate["ok"]:
        return _fail(out, "failed_identity", g3, EXIT_FAILED_IDENTITY)
    from ..exp2 import e2a
    ex = e2a.install(oracle_db._psql)
    router = SetupRouter(shared, m_tok, oracle_db._psql)
    install(router)
    rc = main_v3.main(argv)
    g3.update({"setup_clients_m": router.clients, "setup_calls_routed_to_m": router.routed, "setup_steps": router.steps,
               "dependency_creators": sorted({s.get("dependency_creator") or "unknown" for s in router.steps
                                              if s.get("method") == "add_dependency" and s.get("exec") == "executed"})})
    (out / "g3.json").write_text(json.dumps(g3, indent=2))
    (out / "e2a_extractor.json").write_text(json.dumps({"exp2_config": f"g3:{stack}", "windows": ex.records}, indent=2))
    try:
        d = json.loads((out / "run_v3.json").read_text())
        d["g3"] = {k: g3[k] for k in ("plan", "stack", "isolation", "identity", "setup_calls_routed_to_m",
                                      "dependency_creators")}
        (out / "run_v3.json").write_text(json.dumps(d, indent=2))
    except Exception:  # noqa: BLE001
        pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
