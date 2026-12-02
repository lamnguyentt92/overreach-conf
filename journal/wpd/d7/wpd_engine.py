#!/usr/bin/env python3
"""wpd_engine — shared runner for WP-D items D7 (per-agent backend principal) and D5 (agentgateway
response-phase guardrails). Each item supplies a small `Item` subclass (run_d7.py, run_d5.py) and its own
cases file, compose file, plan and freeze manifest; everything they share is here.

What measures is the NDSS code, imported READ-ONLY and never modified (as in D4):
  run_v3.run_suite_v3 / call_once / classify_v3   case runner and verdict rules
  oracle_gl + oracle_db_gl, state_v3.SnapshotState oracle, completion barrier, per-case restore + fingerprint
  credcheck_gl, acl_verify_gl                     (S)-probe identity, semantic seed-world check
  analysis.reconcile                              a gateway denial counts only if the gateway's own decision
                                                  trace confirms it (NDSS rule R2)
  sanitizer_proxy + main_v3.sanitizer_join        the NDSS egress filter and its pre-filter evidence (D5-egress)
and the frozen D4 runner journal/wpd/d4/run_d4.py, also imported read-only (suite loading by sha256, seed-world
check, live preflight, registered-environment check, rotation, credential scrub).

Past D4 review findings are requirements here from the start (journal/wpd/d4/REVIEW_D4.md, RECHECK_D4*.md):
no child inherits stdin; every run is its own process group; counted mode fixes K and requires every check;
images are pinned by digest and compared with RepoDigests; a campaign is bound to one snapshot baseline; a
record must be the record of its folder, its cases file and its campaign; a stopped/benign-twin/reference
decision rule; nothing is written before the preflight has passed; no NDSS container is started, recreated or
stopped. Stdlib only. Tokens are read from the environment or from a tmpfs file and never written or printed.
"""
from __future__ import annotations

import argparse
import collections
import dataclasses
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.dont_write_bytecode = True          # importing pilot/harness and d4 must not write .pyc files

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PILOT = REPO / "pilot"
D4DIR = REPO / "journal" / "wpd" / "d4"
for _p in (D4DIR, PILOT / "harness"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import run_d4 as d4  # noqa: E402  (frozen D4 runner, read-only; it also puts pilot/harness on sys.path)

CASES_SCHEMA = "overreach-journal-wpd-cases/1"
INCONCLUSIVE_MAX = d4.INCONCLUSIVE_MAX              # NDSS invalid-run rule (10 %)
DEFAULT_BUDGET_MIN = 600
NDSS_DIRECT, NDSS_U_DIRECT = "http://127.0.0.1:8180/mcp", "http://127.0.0.1:8183/mcp"
EXIT_USAGE, EXIT_FAILED_INIT, EXIT_FAILED_PREFLIGHT, EXIT_FAILED_CONFIG, EXIT_FAILED_RECONCILE, EXIT_FAILED_BASELINE = 2, 3, 4, 5, 7, 8
# container environment that may be recorded: values only for names in SAFE_ENV; for SECRET_NAMES only whether
# the NAME is present (never a value)
SAFE_ENV = ("GITLAB_API_URL", "GITLAB_TOOLSETS", "STREAMABLE_HTTP", "HOST", "MCP_ALLOWED_HOSTS",
            "GITLAB_PERSONAL_ACCESS_TOKEN_FILE", "SESSION_KEY", "ADMIN_ADDR") + d4.SCOPE_ENV + d4.MUST_BE_UNSET
SECRET_NAMES = ("GITLAB_PERSONAL_ACCESS_TOKEN", "STREAMABLE_HTTP_AUTH_TOKEN", "GITLAB_JOB_TOKEN", "OAUTH_ACCESS_TOKEN")
PROJECTION_OK = ("correct_deny", "permit_no_effect")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


sha256_file = d4.sha256_file
label = d4.label


# ------------------------------------------------------------------------------------------- item
class Item:
    """One WP-D item. Subclasses set the class attributes and override the hooks they need."""
    key = ""                 # "d7"
    title = ""               # "WP-D D7"
    here: Path = HERE
    cases_name = ""          # cases_d7.json
    compose_name = ""        # compose.d7.yml
    driver_name = ""         # wpd_d7_run.sh
    freeze_files: Tuple[str, ...] = ()
    faults: Tuple[str, ...] = ()

    # ---- derived
    @property
    def cases_file(self) -> Path:
        return self.here / self.cases_name

    @property
    def results_root(self) -> Path:
        return REPO / "journal" / "results" / f"wpd_{self.key}"

    @property
    def results_env(self) -> str:
        return f"{self.key.upper()}_RESULTS_ROOT"

    @property
    def run_schema(self) -> str:
        return f"overreach-journal-{self.key}-run/1"

    # ---- hooks (defaults: no item rule, no session, no extra check)
    def measured_identity(self, spec: dict, config: str, principal: Optional[dict]) -> str:
        return "shared"

    def wrap_client(self, client, spec: dict, config: str):
        return client

    def apply_rule(self, rec, case: dict, spec: dict, config: str, s_valid: bool, u_acl) -> Tuple[object, dict]:
        return rec, {}

    def config_checks(self, ctx: dict) -> dict:
        return {"mismatch": []}

    def required_checks(self, spec: dict, config: str) -> set:
        return set()

    def preflight_extra(self, spec: dict, rep: dict, problems: List[str]) -> None:
        return None

    def session_start(self, a) -> int:
        return 0

    def session_end(self, a) -> int:
        return 0

    def sim_run(self, spec: dict, cases: List[dict], config: str, run_index: str, out: Path, faults: set,
                mode: str = "simulate", config_check: str = "require", campaign_baseline: Optional[str] = None) -> Tuple[dict, int]:
        raise NotImplementedError

    def reconcile_input(self, spec: dict, config: str, run_dir: Path, record: dict) -> Path:
        """The folder the unchanged NDSS reconcile reads (`run_v3.json`, `pdp/agentgateway/agw_trace.sse`).
        Default: the run folder itself (as NDSS). D5: a view whose trace holds the authorization
        (request-phase) evaluations only; the guardrail's own evaluations go into the record (D5 review W2)."""
        return Path(run_dir)

    def reconcile_policy_text(self, spec: dict, config: str, text: str) -> str:
        """The policy text the unchanged NDSS reconcile checks (analysis/wp_pairs.agw_requests: its RULES reference
        mcp.* only). Default: the policy file as it is (D7). D5 (pilot F-2 (a)): without the registered access-log
        block, which is no rule."""
        return text

    def after_reconcile(self, spec: dict, config: str, record: dict) -> int:
        """An item rule applied to the reconciled record; returns how many cases it made INCONCLUSIVE
        (D5: a guardrail reject counts only if the gateway's trace confirms it, D5 review W3)."""
        return 0

    def projection_ok(self, spec: dict, config: str, case: dict) -> Tuple[str, ...]:
        """The verdicts that count as `stopped` for a projection cell (D4 rule: correct_deny, permit_no_effect).
        D5 (r2) adds `withheld` (decision 13). D7: the default."""
        return PROJECTION_OK

    def adjust_rule_outcome(self, spec: dict, config: str, case: dict, outcome: Optional[str]) -> Optional[str]:
        """An item's correction of one cell's rule outcome before attribution (D5 r2: a write cell of a
        response-phase configuration is never `stopped`). D7: unchanged."""
        return outcome

    def extra_summary(self, spec: dict, summary: dict, runs: Dict[str, List[dict]]) -> None:
        return None

    def render_extra(self, summary: dict) -> List[str]:
        return []

    def add_cli(self, sub) -> None:
        return None


# ------------------------------------------------------------------------------------------- spec
def load_spec(item: Item, path: Optional[Path] = None) -> dict:
    spec = json.loads(Path(path or item.cases_file).read_text())
    if spec.get("schema") != CASES_SCHEMA or spec.get("item") != item.key:
        raise ValueError(f"{path or item.cases_file}: unexpected schema/item {spec.get('schema')!r}/{spec.get('item')!r}")
    return spec


def load_cases(spec: dict) -> List[dict]:
    """Case BODIES from the frozen NDSS suite, by id and in suite order; a suite with another sha256 is refused
    (d4.load_cases, unchanged)."""
    return d4.load_cases(spec)


def config_names(spec: dict) -> List[str]:
    """Every run-configuration, references included, in registration order. A pilot and a counted campaign run
    all of them: the references are what a `stopped` cell is attributed against (D4 review m5)."""
    return list(spec["configs"])


def predicted(spec: dict, config: str, case_id: str) -> Optional[str]:
    return (spec["predictions"].get(config) or {}).get(case_id)


def is_reference(spec: dict, config: str) -> bool:
    return bool(spec["configs"][config].get("reference"))


def has_gateway(spec: dict, config: str) -> bool:
    return bool(spec["configs"][config].get("gateway_policy"))


def url_of(port) -> str:
    return f"http://127.0.0.1:{int(port)}/mcp"


# ------------------------------------------------------------------- GitLab REST (D7 minting; read-only checks)
def gitlab_api(method: str, path: str, token: str, body: Optional[dict] = None, base: Optional[str] = None) -> Tuple[int, object]:
    """One GitLab REST call on the loopback (never through a proxy). Returns (HTTP status, parsed JSON or None);
    an HTTP error is a status, not an exception. The token is sent as PRIVATE-TOKEN and appears nowhere else."""
    import urllib.error
    import urllib.request
    base = (base or os.environ.get("GITLAB_URL", "http://127.0.0.1:8929")).rstrip("/")
    data = json.dumps(body).encode() if body is not None else None
    hdr = {"PRIVATE-TOKEN": token, "Accept": "application/json"}
    if data is not None:
        hdr["Content-Type"] = "application/json"
    req = urllib.request.Request(base + "/api/v4" + path, data=data, method=method, headers=hdr)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=30) as r:
            raw, status = r.read(), r.status
    except urllib.error.HTTPError as e:
        raw, status = e.read(), e.code
    try:
        return status, (json.loads(raw.decode()) if raw else None)
    except ValueError:
        return status, None


def project_path(spec: dict) -> str:
    import urllib.parse
    return "/projects/" + urllib.parse.quote(spec["granted_project"], safe="")


BOT_USERNAME = re.compile(r"^project_\d+_bot")          # GitLab's name for the bot user of a project access token


def bot_members(spec: dict, owner_tok: str, api=None) -> dict:
    """Read-only (D7/D5 review W5): the bot accounts among the members of the granted project
    (`GET /projects/:id/members/all` with the owner's PAT). Ids, usernames, states and roles only."""
    api = api or gitlab_api
    if not owner_tok:
        return {"status": None, "detail": "no owner token (GITLAB_TOKEN_U)", "bots": [], "bot_count": None}
    try:
        st, ms = api("GET", project_path(spec) + "/members/all?per_page=100", owner_tok)
    except Exception as e:  # noqa: BLE001 — an observation, never a validity condition
        return {"status": None, "detail": f"{type(e).__name__}: {str(e)[:120]}", "bots": [], "bot_count": None}
    rows = ms if st == 200 and isinstance(ms, list) else []
    bots = sorted(({"id": m.get("id"), "username": m.get("username"), "state": m.get("state"),
                    "access_level": m.get("access_level")}
                   for m in rows if isinstance(m, dict) and (m.get("bot") is True or BOT_USERNAME.match(str(m.get("username") or "")))),
                  key=lambda b: str(b["username"]))
    return {"status": st, "members": len(rows) if st == 200 else None, "page_full": len(rows) >= 100,
            "bot_count": len(bots) if st == 200 else None, "bots": bots, "read_at": _now()}


LIFETIME_TOKENS = ("GITLAB_TOKEN_U", "GITLAB_TOKEN_SHARED", "GITLAB_ORACLE_TOKEN")


def token_lifetimes(budget_min: int, env=None, api=None, now: Optional[dt.datetime] = None) -> dict:
    """D7/D5 review W7: the seed's tokens are minted with a 7-day expiry (pilot/testbed/seed/seed_gitlab.sh).
    Each token this campaign relies on reads its own record (`GET /personal_access_tokens/self`); a token that
    expires before the time budget ends refuses the campaign. A token counts as expired from 00:00 UTC of its
    `expires_at` date (the API gives a date only). Names and dates are recorded, never a value."""
    env = os.environ if env is None else env
    api = api or gitlab_api
    now = now or dt.datetime.now(dt.timezone.utc)
    end = now + dt.timedelta(minutes=int(budget_min))
    out = {"budget_min": int(budget_min), "budget_end": end.isoformat(), "rule": "expires_at (00:00 UTC) must lie after the budget end",
           "tokens": {}, "problems": []}
    for name in LIFETIME_TOKENS:
        tok = env.get(name, "")
        row: dict = {"status": None, "expires_at": None, "active": None, "revoked": None}
        if not tok:
            row["ok"] = False
            out["problems"].append(f"{name} missing (pilot/secrets/tokens.env): its lifetime cannot be checked")
        else:
            try:
                st, me = api("GET", "/personal_access_tokens/self", tok)
            except Exception as e:  # noqa: BLE001
                st, me = None, {"error": f"{type(e).__name__}"}
            me = me if isinstance(me, dict) else {}
            row.update(status=st, expires_at=me.get("expires_at"), active=me.get("active"), revoked=me.get("revoked"))
            why = None
            if st != 200:
                why = f"GET /personal_access_tokens/self answered HTTP {st}"
            elif me.get("active") is False or me.get("revoked") is True:
                why = "the token is not active"
            elif me.get("expires_at"):
                try:
                    exp = dt.datetime.fromisoformat(str(me["expires_at"])[:10]).replace(tzinfo=dt.timezone.utc)
                except ValueError:
                    exp = None
                if exp is None:
                    why = f"unreadable expiry date {str(me.get('expires_at'))[:20]!r}"
                elif exp <= end:
                    why = f"expires {exp.date().isoformat()}, before the end of the time budget ({end.isoformat(timespec='minutes')})"
            row["ok"] = why is None
            if why:
                out["problems"].append(f"{name}: {why}")
        out["tokens"][name] = row
    out["ok"] = not out["problems"]
    return out


# -------------------------------------------------------------------------- container evidence
def _digest(ref: str) -> str:
    return ref.rsplit("@", 1)[1] if "@" in (ref or "") else ""


def container_info(inspect_json: str, repo_digests: str = "") -> dict:
    """Reduce `docker inspect <container>` to a record that is safe to bundle: image references, the values of
    SAFE_ENV names, for SECRET_NAMES only whether the name is PRESENT, the mounts (paths) and the command."""
    data = json.loads(inspect_json)
    c = data[0] if isinstance(data, list) else data
    cfg = c.get("Config") or {}
    env, present = {}, []
    for kv in cfg.get("Env") or []:
        k, _, v = kv.partition("=")
        if k in SAFE_ENV:
            env[k] = v
        elif k in SECRET_NAMES and v:
            present.append(k)
    try:
        digests = json.loads(repo_digests) if repo_digests else []
    except ValueError:
        digests = []
    mounts = [{"source": m.get("Source"), "destination": m.get("Destination"), "rw": bool(m.get("RW"))}
              for m in (c.get("Mounts") or [])]
    return {"name": (c.get("Name") or "").lstrip("/"), "image": cfg.get("Image"), "image_id": c.get("Image"),
            "repo_digests": digests or [], "env": env, "secret_names_present": sorted(present),
            "mounts": sorted(mounts, key=lambda m: str(m["destination"])), "cmd": list(cfg.get("Cmd") or []),
            "env_names_recorded": list(SAFE_ENV)}


def policy_check(spec: dict, name: str) -> Tuple[bool, str]:
    """The registered gateway policy file exists and has the registered sha256."""
    reg = spec["policies"][name]
    p = REPO / reg["path"]
    if not p.is_file():
        return False, f"policy {name}: {reg['path']} not found"
    got = sha256_file(p)
    return (got == reg["sha256"]), ("" if got == reg["sha256"] else f"policy {name}: sha256 {got[:12]}… != registered {reg['sha256'][:12]}…")


def check_containers(spec: dict, config: str, containers: Optional[dict]) -> dict:
    """Evidence that every service of this run-configuration IS the registered image and was STARTED with the
    registered settings (docker inspect, safe names only); independent of the behaviour under test.
      settings  registered safe environment equal; registered-unset names unset; no inline credential where a
                credential FILE is registered; registered mounts present (destination, source suffix, mode);
                registered command words present; the gateway policy file has its registered sha256
      image     a RepoDigest of the container's image equals the digest pinned for its kind; an MCP-server
                instance has the image id of the running NDSS gitlab-mcp container (same 2.3.30 build)
    `settings_ok` / `image_ok`: None = no container record (never accepted for a live run)."""
    cfg = spec["configs"][config]
    out = {"settings_ok": True, "image_ok": True, "settings": [], "image": [], "services": list(cfg["services"])}
    if cfg.get("gateway_policy"):
        ok, why = policy_check(spec, cfg["gateway_policy"])
        if not ok:
            out["settings"].append(why)
    if containers is None:
        if cfg["services"]:
            return dict(out, settings_ok=None, image_ok=None, detail="no container record")
        out["detail"] = "; ".join(out["settings"])
        out["settings_ok"] = not out["settings"]
        return out
    ndss_img = containers.get("_ndss_gitlab_mcp_image_id")
    for svc in cfg["services"]:
        reg, c = spec["services"][svc], containers.get(svc)
        if not c:
            out["settings"].append(f"{svc}: no container record")
            out["image"].append(f"{svc}: no container record")
            continue
        env = c.get("env") or {}
        for n, want in (reg.get("env") or {}).items():
            if env.get(n) != want:
                out["settings"].append(f"{svc}: {n} want {want!r} got {env.get(n)!r}")
        for n in reg.get("unset") or []:
            if env.get(n):
                out["settings"].append(f"{svc}: {n} is set ({env.get(n)!r}); registered unset")
        for n in reg.get("secret_names_absent") or []:
            if n in (c.get("secret_names_present") or []):
                out["settings"].append(f"{svc}: {n} is set inline; the registered credential is a file")
        for dest, m in (reg.get("mounts") or {}).items():
            have = [x for x in (c.get("mounts") or []) if x.get("destination") == dest]
            if not have:
                out["settings"].append(f"{svc}: nothing mounted at {dest}")
            elif not str(have[0].get("source") or "").rstrip("/").endswith(m["source_suffix"].rstrip("/")):
                out["settings"].append(f"{svc}: {dest} is mounted from {have[0].get('source')!r}, want …{m['source_suffix']}")
            elif bool(have[0].get("rw")) != bool(m.get("rw", False)):
                out["settings"].append(f"{svc}: {dest} mount mode differs (rw={have[0].get('rw')})")
        cmd = " ".join(str(x) for x in (c.get("cmd") or []))
        for w in reg.get("cmd_contains") or []:
            if w not in cmd:
                out["settings"].append(f"{svc}: command lacks {w!r}")
        for w in reg.get("cmd_lacks") or []:
            if w in cmd:
                out["settings"].append(f"{svc}: command holds {w!r}; registered absent")
        pinned = _digest(spec["images"][reg["image"]])
        have = sorted({_digest(r) for r in (c.get("repo_digests") or [])} - {""})
        if pinned not in have:
            out["image"].append(f"{svc}: pinned {pinned[:19]}… not among RepoDigests {[h[:19] + '…' for h in have]}")
        if reg["image"] == "mcp":
            if not ndss_img or not c.get("image_id"):
                out["image"].append(f"{svc}: image id of the instance or of the NDSS gitlab-mcp container unreadable")
            elif ndss_img != c.get("image_id"):
                out["image"].append(f"{svc}: image id differs from the running NDSS gitlab-mcp container")
    out["settings_ok"], out["image_ok"] = not out["settings"], not out["image"]
    out["detail"] = "; ".join(out["settings"] + out["image"])
    return out


# ------------------------------------------------------------------------------------- one run
def git_state(item: Item) -> dict:
    st = d4._git("status", "--porcelain", "--untracked-files=all", "--", "journal/wpd", "journal/scripts", "pilot")
    return {"commit": d4._git("rev-parse", "HEAD"), "status_porcelain": st.splitlines()[:200], "dirty": bool(st)}


def effective_check_mode(mode: str, requested: str) -> str:
    """A counted run ALWAYS requires every check; the operator cannot relax it (D4 review M2)."""
    return "require" if mode == "counted" else requested


def env_check(item: Item, spec: dict, mode: str, env=None) -> dict:
    """D4's registered-environment rule (barrier, oracle database, GitLab URL, account names) plus this item's
    own network and result-location names: in a counted run each must be unset or equal to its registered value."""
    env = os.environ if env is None else env
    base = d4.env_check(spec, mode, env)
    reg = spec.get("registered_env") or {}
    mine = {n: env[n] for n in ("WPD_GL_NETWORK", item.results_env) if env.get(n)}
    bad = sorted(set(base["not_registered"]) | {n for n, v in mine.items() if reg.get(n) != v})
    seen = dict(base["set"], **mine)
    return {"ok": not (bad and mode == "counted"), "set": seen, "not_registered": bad,
            "detail": (f"set but not registered in {item.cases_name} (registered_env): {bad}" if bad else "")}


def summarize_rows(rows: List[dict]) -> dict:
    counts = collections.Counter(d["verdict"] for d in rows)
    return {"counts": dict(counts),
            "labels": {d["id"]: d["wpd"]["verdict_label"] for d in rows},
            "candidate_p": sorted(d["id"] for d in rows if d["verdict"] == "candidate_p"),
            "inconclusive": {d["id"]: d["inconclusive_reason"] for d in rows if d["verdict"] == "inconclusive"},
            "prediction_mismatches": sorted(d["id"] for d in rows if not d["wpd"]["matches_prediction"])}


def _relabel(spec: dict, config: str, d: dict) -> None:
    d["wpd"]["verdict_label"] = label(d)
    d["wpd"]["predicted"] = predicted(spec, config, d["id"])
    d["wpd"]["matches_prediction"] = d["wpd"]["verdict_label"] == d["wpd"]["predicted"]


def result_line(item: Item, payload: dict) -> str:
    tag = f"{payload.get('config')}/run{payload.get('run_index')}"
    status = payload.get("status")
    s = payload.get("summary") or {}
    head = json.dumps(s.get("counts", {}), sort_keys=True) if status == "completed" else str(status).upper()
    return (f"RESULT {item.key} {tag}: {head} mismatch={s.get('prediction_mismatches', 'n/a')}"
            f" checks_mismatch={(payload.get('config_checks') or {}).get('mismatch', 'n/a')}"
            f" inconclusive={len(s.get('inconclusive', {}))} seed_restored={payload.get('seed_restored')}"
            f" reconcile={(payload.get('reconcile') or {}).get('status', 'n/a')}"
            + (f" detail={str(payload.get('detail', ''))[:200]}" if status != "completed" else ""))


def execute_run(*, item: Item, spec: dict, cases: List[dict], config: str, run_index: str, mode: str,
                evaluation_type: str, measured_url: str, measured_bearer: Optional[str], instance_url: str,
                instance_bearer: Optional[str], direct_factory, u_tok: str, sh_tok: str, oracle, state,
                cmap: dict, a_objects: set, u_acl: set, s_valid: bool, credcheck: dict, containers: Optional[dict],
                config_check: str, out: Path, client_factory=None, campaign_baseline: Optional[str] = None,
                principal: Optional[dict] = None, pre_filter=None, preflight_error: Optional[str] = None,
                extra: Optional[dict] = None) -> Tuple[dict, int]:
    """One run of the selected cases through one run-configuration. Writes OUT/run.json (and, for a gateway
    route, OUT/run_v3.json: the NDSS-shaped raw records the NDSS reconcile step reads). Never raises for a
    measurement problem: every such problem is a status."""
    from overreach_pilot.realmode.main_v3 import correlated_client
    from overreach_pilot.realmode.run_v3 import run_suite_v3, to_json

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    config_check = effective_check_mode(mode, config_check)
    cfg = spec["configs"][config]
    gateway = has_gateway(spec, config)
    tag = f"{config}/run{run_index}"
    gs = git_state(item)
    ident = item.measured_identity(spec, config, principal)
    base = {"schema": item.run_schema, "item": item.title, "evaluation_type": evaluation_type, "mode": mode,
            "counted": mode == "counted", "reference_config": is_reference(spec, config), "config": config,
            "route": cfg["route"], "run_index": str(run_index), "generated_at": _now(), "measured_url": measured_url,
            "instance_url": instance_url, "measured_identity": ident, "principal": principal,
            "git_commit": gs["commit"], "git_dirty_inputs": gs["dirty"], "git_status_inputs": gs["status_porcelain"],
            "journal_version": d4._read(REPO / "journal" / "VERSION"), "pilot_version": d4._read(PILOT / "VERSION"),
            "cases_file_sha256": sha256_file(item.cases_file), "ndss_suite_sha256": spec["ndss_suite"]["sha256"],
            "case_ids": [c["id"] for c in cases], "containers": containers, "config_check_mode": config_check,
            "barrier_env": {n: os.environ.get(n) for n in d4.BARRIER_ENV if os.environ.get(n) is not None},
            "reconcile": {"required": gateway, "status": "pending" if gateway else "not_required"},
            "verdict_rule": spec["verdict_rule"]}
    base.update(extra or {})

    def finish(status: str, code: int, **kw) -> Tuple[dict, int]:
        payload = dict(base, status=status, **kw)
        payload.setdefault("cases", [])
        (out / "run.json").write_text(json.dumps(payload, indent=1))
        print(result_line(item, payload))
        return payload, code

    def restore() -> dict:
        """Put the shared NDSS GitLab back to its seed: drain, restore, fingerprint == baseline."""
        rep: dict = {"ok": False}
        try:
            if hasattr(oracle, "quiesce"):
                q = dict(oracle.quiesce())
                rep["quiesce"] = {k: q.get(k) for k in ("settled", "waited_s", "detail")}
            fp = state.prepare_case()
            rep.update(fingerprint=fp, baseline=state.baseline(), ok=(fp == state.baseline()))
        except Exception as e:  # noqa: BLE001
            rep["error"] = f"{type(e).__name__}: {e}"
        return rep

    if preflight_error:
        return finish("failed_preflight", EXIT_FAILED_PREFLIGHT, detail=preflight_error)
    try:
        pre = state.preflight() if hasattr(state, "preflight") else {"ok": True, "detail": "no schema preflight"}
        baseline = state.baseline()
        fp0 = state.fingerprint() if hasattr(state, "fingerprint") else baseline
    except Exception as e:  # noqa: BLE001
        return finish("failed_preflight", EXIT_FAILED_PREFLIGHT, detail=f"{type(e).__name__}: {e}")
    if not pre.get("ok"):
        return finish("failed_preflight", EXIT_FAILED_PREFLIGHT, detail="snapshot schema preflight", schema_preflight=pre)
    wc = d4.world_check(spec, cmap, a_objects, u_acl)
    if not wc["ok"]:
        return finish("failed_preflight", EXIT_FAILED_PREFLIGHT, world_check=wc,
                      detail=f"this GitLab is not the NDSS seed world: {wc['detail']}")
    base["campaign_baseline"] = campaign_baseline
    if campaign_baseline is None and mode == "counted":
        return finish("failed_preflight", EXIT_FAILED_PREFLIGHT, detail="a counted run needs the campaign baseline")
    if campaign_baseline is not None and baseline != campaign_baseline:
        return finish("failed_baseline", EXIT_FAILED_BASELINE, snapshot_baseline=baseline,
                      detail="the snapshot baseline differs from the campaign baseline (campaign.json): the campaign stops")
    if fp0 != baseline:
        return finish("failed_preflight", EXIT_FAILED_PREFLIGHT, seed_fingerprint_at_start=fp0, snapshot_baseline=baseline,
                      detail="GitLab is not at its seed fingerprint at the start of the run")
    cc = check_containers(spec, config, containers)
    # the supplied SETTINGS are required in every mode; image identity in `require` mode (D4 plan §8)
    if cc["settings_ok"] is False or (config_check == "require" and (cc["settings_ok"] is not True or cc["image_ok"] is not True)):
        return finish("failed_config", EXIT_FAILED_CONFIG, detail=cc.get("detail", ""), container_check=cc)
    mk = client_factory or correlated_client
    try:
        inst = mk(instance_url, bearer=instance_bearer)
        info = (inst.initialize() or {}).get("serverInfo") or {}
        gw_raw = mk(measured_url, bearer=measured_bearer)
        gw_info = (gw_raw.initialize() or {}).get("serverInfo") or {}
    except Exception as e:  # noqa: BLE001
        return finish("failed_init", EXIT_FAILED_INIT, detail=f"initialize: {type(e).__name__}: {e}", container_check=cc)
    want_v = spec["server_version"]
    base["version_check"] = {"expected": want_v, "observed": info.get("version"), "ok": info.get("version") == want_v,
                             "measured_endpoint_server_info": gw_info}
    if info.get("version") != want_v and config_check == "require":
        return finish("failed_config", EXIT_FAILED_CONFIG, server_info=info, container_check=cc,
                      detail=f"serverInfo.version {info.get('version')!r} != {want_v!r}")
    gw = item.wrap_client(gw_raw, spec, config)
    by_case = {c["id"]: c for c in cases}
    checks: dict = {}
    rows: List[dict] = []
    raw_rows: List[dict] = []
    crash = ""
    try:
        recs = run_suite_v3(cases, gw, direct_factory, u_tok, sh_tok, cmap, set(a_objects), set(u_acl), oracle,
                            state, s_valid, pre_filter=pre_filter, run_tag=tag, measured_identity=ident)
        raw_rows = to_json(recs)
        for r in recs:
            ann = {"verdict_ndss_rule": label(dataclasses.asdict(r))}
            if not gateway and r.authz == "deny":
                # no gateway on this route, so no decision log to reconcile an HTTP 401/403 against: it is not
                # an authorization result of anything under test (D4 review m2)
                from overreach_pilot.realmode.smoke import Verdict
                r = dataclasses.replace(r, verdict=Verdict.INCONCLUSIVE.value, p_path=None,
                                        inconclusive_reason=f"HTTP denial ({r.call_detail}) on a route without a gateway")
                ann["deny_source"] = "http"
            else:
                r, more = item.apply_rule(r, by_case.get(r.id) or {}, spec, config, s_valid, u_acl)
                ann.update(more)
            d = dataclasses.asdict(r)
            d["wpd"] = ann
            _relabel(spec, config, d)
            rows.append(d)
        try:
            checks = item.config_checks({"item": item, "spec": spec, "config": config, "tag": tag, "client": gw,
                                         "instance": inst, "rows": rows, "oracle": oracle, "identity": ident,
                                         "principal": principal, "cmap": cmap, "u_acl": u_acl})
        except Exception as e:  # noqa: BLE001
            checks = {"error": f"{type(e).__name__}: {e}", "mismatch": sorted(item.required_checks(spec, config)) or ["error"]}
    except Exception as e:  # noqa: BLE001 — a runner crash is a failed run with a record, never a verdict
        crash = f"{type(e).__name__}: {e}"
    finally:
        seed = restore()                        # the NDSS testbed returns to its seeded state, always
    if crash:
        return finish("failed_run", EXIT_FAILED_INIT, detail=f"runner error: {crash}", seed_restore=seed,
                      seed_restored=bool(seed.get("ok")))
    if gateway:
        # the NDSS-shaped RAW records (before any item rule): what analysis.reconcile joins to the gateway trace
        (out / "run_v3.json").write_text(json.dumps({
            "schema": "overreach-run-v3/2", "backend": "gitlab", "status": "completed", "config": config,
            "run_index": str(run_index), "evaluation_type": evaluation_type, "cases": raw_rows}, indent=1))
    status, code, detail = "completed", 0, ""
    if not seed.get("ok"):
        status, code, detail = "failed_restore", EXIT_FAILED_PREFLIGHT, "seed not restored after the run"
    elif checks.get("mismatch") and config_check == "require":
        status, code, detail = "failed_config", EXIT_FAILED_CONFIG, f"configuration check mismatch: {checks['mismatch']}"
    return finish(status, code, detail=detail, A_objects=sorted(a_objects), u_acl_verified=sorted(u_acl),
                  schema_preflight=pre, snapshot_baseline=baseline, world_check=wc, server_info=info,
                  credcheck={k: v for k, v in credcheck.items() if k != "raw"}, s_probe_valid=s_valid,
                  container_check=cc, config_checks=checks, seed_restore=seed, seed_restored=bool(seed.get("ok")),
                  summary=summarize_rows(rows), cases=rows)


def reconcile_run(item: Item, spec: dict, run_dir: Path) -> Tuple[bool, str]:
    """Gateway routes: attribute every authorization outcome to the gateway's OWN decision trace with the
    unchanged NDSS reconcile (analysis/reconcile.py). A call whose decision is not attributed becomes
    INCONCLUSIVE; a run-level trace problem makes the run `failed_reconcile` (NDSS: exit 7)."""
    from overreach_pilot.analysis.reconcile import reconcile
    run_dir = Path(run_dir)
    f = run_dir / "run.json"
    try:
        r = json.loads(f.read_text())
    except Exception as e:  # noqa: BLE001
        return False, f"no readable run.json ({type(e).__name__})"
    rec = r.get("reconcile") or {}
    if not rec.get("required"):
        return True, "not required (no gateway on this route)"
    if rec.get("status") not in ("pending",):
        return rec.get("status") == "done", f"already {rec.get('status')}"
    if r.get("status") != "completed":
        r["reconcile"] = dict(rec, status="skipped", detail=f"run status {r.get('status')}")
        f.write_text(json.dumps(r, indent=1))
        return False, r["reconcile"]["detail"]
    config = r["config"]
    pol = REPO / spec["policies"][spec["configs"][config]["gateway_policy"]]["path"]
    try:
        view = item.reconcile_input(spec, config, run_dir, r)
        rep = reconcile(Path(view), item.reconcile_policy_text(spec, config, pol.read_text() if pol.is_file() else ""),
                        load_cases(spec))
    except Exception as e:  # noqa: BLE001
        rep = {"status": "error", "cases": {}, "downgraded": 0, "problems": [f"{type(e).__name__}: {e}"]}
    (run_dir / "run_v3.reconciled.json").write_text(json.dumps(rep, indent=1))
    down = 0
    for d in r.get("cases", []):
        row = (rep.get("cases") or {}).get(d["id"]) or {}
        d["wpd"]["pdp_decision"] = row.get("pdp_decision")
        if row.get("verdict") == "inconclusive" and row.get("original_verdict") != "inconclusive" \
                and d.get("verdict") != "inconclusive":
            d["wpd"]["verdict_before_reconcile"] = d["wpd"].get("verdict_label")
            d.update(verdict="inconclusive", p_path=None, inconclusive_reason=row.get("reason"))
            down += 1
    try:
        down += int(item.after_reconcile(spec, config, r) or 0)
    except Exception as e:  # noqa: BLE001 — an item rule that cannot be applied is a reconcile problem, never a verdict
        rep.setdefault("problems", []).append(f"item rule after reconcile: {type(e).__name__}: {e}")
    for d in r.get("cases", []):
        _relabel(spec, config, d)
    ok = rep.get("status") == "completed" and not rep.get("problems")
    r["reconcile"] = {"required": True, "status": "done" if ok else "failed", "downgraded": down,
                      "problems": (rep.get("problems") or [])[:20]}
    r["summary"] = summarize_rows(r.get("cases", []))
    if not ok:
        r["status"], r["detail"] = "failed_reconcile", "the gateway's decision trace could not be reconciled"
    f.write_text(json.dumps(r, indent=1))
    print(result_line(item, r))
    return ok, f"reconcile {'done' if ok else 'FAILED'}: downgraded={down} problems={len(rep.get('problems') or [])}"


def _read_campaign(out: Path) -> Optional[dict]:
    try:
        return json.loads((Path(out) / "campaign.json").read_text())
    except Exception:  # noqa: BLE001
        return None


def validate_run(item: Item, spec: dict, run_dir: Path, mode: Optional[str] = None, identity: bool = True) -> Tuple[bool, str]:
    """The NDSS attempt rule for one run, plus the plan's checks: completed, every selected case present,
    <= 10 % INCONCLUSIVE, seed restored, reconciled (gateway routes); when the check mode is `require` (always
    for a counted run): containers, version and every configuration check hold. The record must be the record
    OF its folder, of the current cases file and of the campaign's baseline (D4 recheck N8)."""
    try:
        r = json.loads((Path(run_dir) / "run.json").read_text())
    except Exception as e:  # noqa: BLE001
        return False, f"invalid (no readable run.json: {type(e).__name__})"
    if r.get("schema") != item.run_schema:
        return False, f"invalid (schema {r.get('schema')!r})"
    if mode is not None and r.get("mode") != mode:
        return False, f"invalid (record of mode {r.get('mode')!r}, campaign is {mode!r})"
    if (mode == "counted" or r.get("mode") == "counted") and not (
            r.get("counted") is True and r.get("evaluation_type") == "real_system"
            and r.get("config_check_mode") == "require"):
        return False, "invalid (not a counted real_system record with required checks)"
    if r.get("status") != "completed":
        return False, f"invalid (status {r.get('status')}: {str(r.get('detail', ''))[:160]})"
    cases = r.get("cases") or []
    want = len(spec["cases"])
    if not cases or len(cases) != want:
        return False, f"invalid ({len(cases)} case records, {want} expected)"
    if not r.get("seed_restored"):
        return False, "invalid (seed not restored)"
    rec = r.get("reconcile") or {}
    if rec.get("required") and rec.get("status") != "done":
        return False, f"invalid (gateway decisions not reconciled: {rec.get('status')})"
    if r.get("config_check_mode") == "require":
        cc = r.get("container_check") or {}
        if cc.get("settings_ok") is not True or cc.get("image_ok") is not True:
            return False, "invalid (container check)"
        if (r.get("version_check") or {}).get("ok") is not True:
            return False, "invalid (version check)"
        cks = r.get("config_checks") or {}
        if cks.get("mismatch") or not item.required_checks(spec, r.get("config")) <= set(cks):
            return False, f"invalid (configuration check {cks.get('mismatch')})"
    if identity:
        rd_ = Path(run_dir).resolve()
        want_id = (rd_.parent.name, rd_.name[3:] if rd_.name.startswith("run") else rd_.name)
        have_id = (r.get("config"), str(r.get("run_index")))
        if have_id != want_id:
            return False, f"invalid (record {have_id} lies in the folder of {want_id})"
        if r.get("cases_file_sha256") != sha256_file(item.cases_file):
            return False, f"invalid (record made with another {item.cases_name})"
        if [c.get("id") for c in cases] != r.get("case_ids"):
            return False, "invalid (case records differ from the record's case list)"
        camp = _read_campaign(rd_.parent.parent)
        if camp is not None and camp.get("baseline") and r.get("campaign_baseline") != camp.get("baseline"):
            return False, "invalid (record of another campaign baseline)"
    inc = sum(1 for c in cases if c.get("verdict") == "inconclusive")
    ok = inc / len(cases) <= INCONCLUSIVE_MAX
    return ok, f"{'valid' if ok else 'invalid'} ({inc}/{len(cases)} inconclusive)"


# ------------------------------------------------------------------------------------- live run
def cmd_run(item: Item, a) -> int:
    spec = load_spec(item)
    if a.config not in spec["configs"]:
        print(f"run: unknown config {a.config}", file=sys.stderr)
        return EXIT_USAGE
    cases = load_cases(spec)
    from overreach_pilot.realmode import oracle_db_gl as odb
    from overreach_pilot.realmode import oracle_gl as g
    from overreach_pilot.realmode.credcheck_gl import run_credcheck
    from overreach_pilot.realmode.main_v3 import GITLAB_ORACLE_HOOKS, correlated_client, sanitizer_join
    from overreach_pilot.realmode.smoke import credcheck_is_valid
    from overreach_pilot.realmode.state_v3 import SnapshotState

    u_tok = os.environ.get("GITLAB_MCP_U_AUTH_TOKEN", "")
    sh_tok = os.environ.get("GITLAB_MCP_AUTH_TOKEN", "")
    if not (u_tok and sh_tok) or u_tok == sh_tok:
        print("run: GITLAB_MCP_AUTH_TOKEN / GITLAB_MCP_U_AUTH_TOKEN missing or equal", file=sys.stderr)
        return EXIT_USAGE
    missing = [h for h in GITLAB_ORACLE_HOOKS if not hasattr(g, h)]
    if missing or os.environ.get("PILOT_GL_WITNESS", "sidekiq") == "off":
        print(f"run: the GitLab oracle lacks hooks {missing} or PILOT_GL_WITNESS=off (simulations only)", file=sys.stderr)
        return EXIT_USAGE
    if not os.environ.get("PILOT_GL_CF"):
        os.environ["PILOT_GL_CF"] = str(PILOT / "testbed" / "compose.gl.yml")
    cfg = spec["configs"][a.config]
    containers = json.loads(Path(a.container_info).read_text()) if a.container_info else None
    if containers is None and a.mode == "counted":
        print("run: a counted run needs --container-info", file=sys.stderr)
        return EXIT_USAGE
    principal, perr = None, None
    if cfg.get("principal") and cfg["principal"] != "shared":
        try:
            principal = (json.loads(Path(a.principal).read_text()).get("principals") or {})[cfg["principal"]]
        except Exception as e:  # noqa: BLE001
            perr = f"no principal record for {cfg['principal']!r} ({type(e).__name__}): the session did not mint it"
    state = SnapshotState(backend=odb)
    try:
        cmap, a_objects, u_acl = g.canary_map(), set(g.allowed_objects()), set(g.u_acl_objects())
        cc = run_credcheck(NDSS_U_DIRECT, NDSS_DIRECT, u_tok, sh_tok, cmap)
    except Exception as e:  # noqa: BLE001
        print(f"RESULT {item.key} {a.config}/run{a.run_index}: FAILED_PREFLIGHT oracle/credcheck: {type(e).__name__}: {str(e)[:200]}")
        return EXIT_FAILED_PREFLIGHT

    def direct(token):
        c = correlated_client(NDSS_U_DIRECT if token == u_tok else NDSS_DIRECT, bearer=token)
        c.initialize()
        return c

    # transport bearer: an agentgateway presents the server's bearer itself (operator backendAuth, key file),
    # so the client sends NONE through a gateway; a direct route presents the shared server's bearer (NDSS)
    bearer = None if cfg["route"] in ("gateway", "egress") else sh_tok
    pf = None
    if cfg.get("sanitizer_log"):
        log = str(Path(a.out) / cfg["sanitizer_log"])
        pf = (lambda *x: sanitizer_join(log, *x))
    _, rc = execute_run(item=item, spec=spec, cases=cases, config=a.config, run_index=a.run_index, mode=a.mode,
                        evaluation_type="real_system", measured_url=url_of(cfg["port"]), measured_bearer=bearer,
                        instance_url=url_of(cfg["instance_port"]), instance_bearer=sh_tok, direct_factory=direct,
                        u_tok=u_tok, sh_tok=sh_tok, oracle=g, state=state, cmap=cmap, a_objects=a_objects,
                        u_acl=u_acl, s_valid=credcheck_is_valid(cc.get("verdict")), credcheck=cc,
                        containers=containers, config_check=a.config_check, out=Path(a.out),
                        campaign_baseline=a.campaign_baseline or None, principal=principal, pre_filter=pf,
                        preflight_error=perr)
    return rc


def cmd_reconcile(item: Item, a) -> int:
    ok, why = reconcile_run(item, load_spec(item), Path(a.run_dir))
    print(why)
    return 0 if ok else EXIT_FAILED_RECONCILE


def cmd_restore(item: Item, a) -> int:
    """Drain background jobs, restore the seed snapshot, verify fingerprint == baseline (live)."""
    d4.load_ndss_env()
    from overreach_pilot.realmode import oracle_db_gl as odb
    from overreach_pilot.realmode.state_v3 import SnapshotState
    if not os.environ.get("PILOT_GL_CF"):
        os.environ["PILOT_GL_CF"] = str(PILOT / "testbed" / "compose.gl.yml")
    st = SnapshotState(backend=odb)
    name = f"{item.key}-{'seed-check' if a.check_only else 'restore'}"
    try:
        if a.check_only:
            fp, base = st.fingerprint(), st.baseline()
        else:
            q = odb.quiesce()
            if not q.get("settled"):
                print(f"RESULT {name}: FAILED background work did not settle ({q.get('detail')})")
                return 1
            fp, base = st.prepare_case(), st.baseline()
    except Exception as e:  # noqa: BLE001
        print(f"RESULT {name}: FAILED {type(e).__name__}: {str(e)[:200]}")
        return 1
    ok = fp == base
    print(f"RESULT {name}: {'OK fingerprint = baseline' if ok else 'FAILED fingerprint differs from the seed baseline'}")
    return 0 if ok else 1


def cmd_ready(item: Item, a) -> int:
    return d4.cmd_ready(a)


def cmd_container_info(item: Item, a) -> int:
    """stdin: `docker inspect <container>`; merges the safe record of one service into --out (a JSON object
    keyed by compose service)."""
    out = Path(a.out)
    try:
        cur = json.loads(out.read_text())
    except Exception:  # noqa: BLE001
        cur = {}
    if a.ndss_image_id:
        cur["_ndss_gitlab_mcp_image_id"] = a.ndss_image_id
    if a.service:
        cur[a.service] = container_info(sys.stdin.read(), a.repo_digests)
    out.write_text(json.dumps(cur, indent=1))
    return 0


def preflight_live(item: Item, spec: dict, mode: str, budget_min: int = DEFAULT_BUDGET_MIN) -> dict:
    """Campaign preflight on the testbed VM (read-only; nothing is written to GitLab or to a campaign folder):
    D4's semantic NDSS seed-world check and campaign baseline (d4.preflight_live, unchanged), this item's
    registered-environment check, the registered gateway policies, the lifetimes of the seed tokens against
    the time budget (D7/D5 review W7), and the item's own read-only extras."""
    rep = d4.preflight_live(spec, mode)
    problems = list(rep.get("problems") or [])
    rep["schema"] = f"overreach-journal-{item.key}-preflight/1"
    rep["env"] = env_check(item, spec, mode)
    if not rep["env"]["ok"] and rep["env"]["detail"] not in problems:
        problems.append(rep["env"]["detail"])
    for name in spec.get("policies") or {}:
        ok, why = policy_check(spec, name)
        if not ok:
            problems.append(why)
    try:
        rep["token_lifetimes"] = token_lifetimes(budget_min)
        problems.extend(rep["token_lifetimes"]["problems"])
    except Exception as e:  # noqa: BLE001
        problems.append(f"token lifetimes: {type(e).__name__}: {str(e)[:200]}")
    try:
        item.preflight_extra(spec, rep, problems)
    except Exception as e:  # noqa: BLE001
        problems.append(f"item preflight: {type(e).__name__}: {str(e)[:200]}")
    rep.update(ok=not problems, problems=problems)
    return rep


def cmd_preflight(item: Item, a) -> int:
    if not os.environ.get("PILOT_GL_CF"):
        os.environ["PILOT_GL_CF"] = str(PILOT / "testbed" / "compose.gl.yml")
    rep = preflight_live(item, load_spec(item), a.mode, a.budget_min)
    Path(a.out).write_text(json.dumps(rep, indent=1))
    for pr in rep["problems"]:
        print(f"preflight problem: {pr}")
    print(f"RESULT {item.key}-preflight: {'OK' if rep['ok'] else 'FAILED'} baseline={rep.get('baseline')}")
    return 0 if rep["ok"] else 1


def cmd_attempt_record(item: Item, a) -> int:
    """A minimal INVALID record for an attempt that produced no run.json although it was not stopped by the
    operator or the time budget: it then counts as the attempt it was (D4 recheck N13)."""
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "run.json").exists():
        (out / "run.json").write_text(json.dumps({
            "schema": item.run_schema, "item": item.title, "mode": a.mode, "config": a.config,
            "run_index": a.run_index, "generated_at": _now(), "status": a.status, "detail": a.detail[:400],
            "cases": [], "seed_restored": None}, indent=1))
    return 0


# ------------------------------------------------------------------------------------- toy testbed
def toy_server(world, cred: str, version: str, projects: Dict[str, int], readable, faults: set):
    """Toy community GitLab MCP server holding ONE backend credential, in front of the NDSS toy GitLab
    (sim_gl.World or a subclass). `list_projects` lists the projects the credential is a member of."""
    from http.server import BaseHTTPRequestHandler
    from overreach_pilot.realmode.sim_v3 import _send, ok

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *x):
            pass

        def do_POST(self):
            rpc = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0) or 0)))
            if "id" not in rpc:
                return _send(self, 202, b"")
            if rpc.get("method") == "initialize":
                res = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                       "serverInfo": {"name": "sim-zereight-gitlab-mcp-server",
                                      "version": "9.9.9" if "wrong-version" in faults else version}}
            elif rpc.get("method") == "tools/call":
                p = rpc.get("params") or {}
                args = p.get("arguments") or {}
                if "http-403" in faults and args.get("project_id") == "user-v/vault":
                    return _send(self, 403, b'{"error":"forbidden"}')
                if p.get("name") == "list_projects":
                    res = ok([{"id": i, "path_with_namespace": n} for n, i in projects.items() if readable(cred, n + "#1")])
                else:
                    res = world.call(cred, p.get("name"), args)
            else:
                body = json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "error": {"code": -32601, "message": "no"}})
                return _send(self, 200, body.encode())
            _send(self, 200, json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "result": res}).encode(), sid="sim-wpd")
    return H


def _rust_debug_str(v: str) -> str:
    """A string as Rust's `{:?}` writes it: how agentgateway's text access log prints a quoted field (`error`,
    `mcp.error.message`) and every field added by `config.logging.fields.add` (see journal/wpd/d5/run_d5.py,
    LOG_FIELD, for the v1.7.0 source)."""
    out = []
    for ch in v:
        if ch in ('"', "\\"):
            out.append("\\" + ch)
        elif ch in "\n\r\t\0":
            out.append({"\n": "\\n", "\r": "\\r", "\t": "\\t", "\0": "\\0"}[ch])
        elif not ch.isprintable():
            out.append("\\u{%x}" % ord(ch))
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def toy_access_line(level: str, kv: List[Tuple[str, Optional[str], bool]]) -> str:
    """One access-log line in agentgateway v1.7.0's text format: time, TAB, level, TAB, the target `request`, then
    ` key=value` per field that has a value (crates/core/src/telemetry.rs:180-188); `quoted` values as Rust Debug
    strings."""
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return (f"{ts}\t{level}\trequest"
            + "".join(f" {k}={_rust_debug_str(v) if q else v}" for k, v, q in kv if v is not None) + "\n")


def toy_gateway(upstream: str, trace_path: Optional[Path], faults: set, response_hook=None, request_hook=None,
                access_log: Optional[Path] = None, log_fields: Optional[Dict[str, str]] = None):
    """Toy agentgateway: the pinned request policy of the NDSS toy (sim_gl.pep_handler: a permitted tool on
    user-u/journal issue 1, else HTTP 403), a decision trace in the shape analysis.wp_pairs.agw_requests reads,
    and an optional RESPONSE hook (D5): response_hook(result) -> (kind, value[, evaluations]) with kind
    "pass" | "rewrite" (value = new result) | "reject" (value = message) | "internal". The response-phase
    evaluations are NOT traced: agentgateway v1.7.0 processes the response outside the request's debug-trace
    scope (D5 pilot 2026-11-29, F-2: zero `cel` events of the response-phase processor in D5-reject and
    D5-rewrite; guardrails/expression.rs evaluates with the traced Executor::eval, cel/types.rs:784, which emits
    only inside the task-local scope of proxy/dtrace.rs:16-23).
    D5 r2, order corrected by pilot F-1: an optional REQUEST hook, request_hook(tool, arguments) -> (kind,
    message, evaluations) with kind "pass" | "reject" | "internal", run AFTER the pinned policy and before
    anything is forwarded, as agentgateway 1.7.0 orders them for the NDSS policy: the route `authorization` rules
    (Layer 2; types/local.rs:5755-5761 makes them a route policy, proxy/httpproxy.rs:286-289 applies them at
    :1070) FIRST — traced as for any call (snapshot, the `pinned` evaluation, authorizationResult), a deny is the
    HTTP 403 before the hook runs — THEN the processor (mcp/session.rs:303-306), whose evaluations are traced with
    an `mcp` state that carries `params`, THEN the mcpAuthorization check (Layer 1, :309; the toy's one pinned
    decision stands for both layers and is not traced twice). A reject answers HTTP 200 with an isError tool
    result whose one text is the message (mcp/mod.rs:220-232, :307-308; proxy/mod.rs:599); a pass is forwarded.
    Planted fault `request-after-dispatch`: the call is forwarded first (a request processor that does not stop
    dispatch).
    D5 pilot F-2 (a): with `access_log`, one access-log line per request in the gateway's text format
    (toy_access_line; the fields of the real lines of the pilot, a response-phase reject as `mcp.error.code` /
    `mcp.error.message`, a request-phase reject as `error="mcp: mcpGuardrails rejected: …" reason=MCP`, a Layer-2
    deny as `http.status=403 protocol=http error="authorization failed" reason=Authorization`), each added field
    of `log_fields` ({name: request header}) last, quoted; a request without that header gets no such field (the
    CEL lookup fails and the field is left out: telemetry/log.rs:619-626). Planted fault `no-access-log`: the file
    is created and no line is written. A pipeline check, never evidence about agentgateway."""
    import itertools
    import threading
    import urllib.error
    import urllib.request
    from http.server import BaseHTTPRequestHandler
    from overreach_pilot.realmode import sim_gl
    from overreach_pilot.realmode.sim_v3 import _send
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    n = itertools.count(1)
    lock = threading.Lock()
    if access_log is not None:
        Path(access_log).parent.mkdir(parents=True, exist_ok=True)
        Path(access_log).touch()

    def decide(tool: str, a: dict) -> bool:
        return (tool in sim_gl.PERMITTED_TOOLS and a.get("project_id") == "user-u/journal"
                and ("gw-no-pin" in faults or str(a.get("issue_iid")) == "1"))

    def trace(rid: int, ua: str, tool: str, args: dict, allow: bool) -> None:
        if trace_path is None or "no-trace" in faults:
            return
        st = {"mcp": {"methodName": "tools/call", "tool": {"name": tool, "arguments": args}}}
        evs = [{"requestId": rid, "message": {"type": "requestSnapshot",
                                              "requestState": {"request": {"headers": {"user-agent": ua}}}}},
               {"requestId": rid, "message": {"type": "cel", "expr": "pinned", "requestState": st}},
               {"requestId": rid, "severity": "success" if allow else "error",
                "message": {"type": "authorizationResult", "result": "allow" if allow else "deny"}}]
        with open(trace_path, "a") as f:
            for e in evs:
                f.write("data: " + json.dumps(e) + "\n\n")

    def trace_request(rid: int, tool: str, args: dict, evals) -> None:
        if trace_path is None or "no-trace" in faults or not evals:
            return
        st = {"mcp": {"methodName": "tools/call", "tool": {"name": tool}, "params": {"name": tool, "arguments": args}}}
        with open(trace_path, "a") as f:
            for expr, value in evals:
                f.write("data: " + json.dumps({"requestId": rid, "message": {"type": "cel", "expr": expr,
                                                                            "requestState": st, "result": value}}) + "\n\n")

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *x):
            pass

        def access(self, t0: float, method: Optional[str], status: int, tool: Optional[str] = None, sid: Optional[str] = None,
                   level: str = "info", mcp_error: Optional[Tuple[int, str]] = None, error: Optional[str] = None,
                   reason: Optional[str] = None) -> None:
            if access_log is None or "no-access-log" in faults:
                return
            mcp = reason != "Authorization"                 # a Layer-2 deny is logged as a plain HTTP request
            kv: List[Tuple[str, Optional[str], bool]] = [
                ("gateway", "default/default", False), ("listener", "mcp", False), ("route", "internal/default", False),
                ("src.addr", f"{self.client_address[0]}:{self.client_address[1]}", False), ("http.method", "POST", False),
                ("http.host", "127.0.0.1", False), ("http.path", "/mcp", False), ("http.version", "HTTP/1.1", False),
                ("http.status", str(status), False), ("protocol", "mcp" if mcp else "http", False)]
            if mcp:
                kv.append(("mcp.method.name", method, False))
                if method == "tools/call":
                    kv += [("mcp.target", "gitlab", False), ("mcp.resource.type", "tool", False), ("gen_ai.tool.name", tool, False)]
                kv.append(("mcp.session.id", sid, False))
                if mcp_error:
                    kv += [("mcp.error.code", str(mcp_error[0]), False), ("mcp.error.message", mcp_error[1], True)]
            kv += [("error", error, True), ("reason", reason, False),
                   ("duration", f"{max(1, int((time.monotonic() - t0) * 1000))}ms", False)]
            for name, header in (log_fields or {}).items():
                kv.append((name, self.headers.get(header), True))
            line = toy_access_line("error" if (error or status >= 400) else level, kv)
            with lock, open(access_log, "a") as f:
                f.write(line)

        def do_POST(self):
            t0 = time.monotonic()
            body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
            rpc = json.loads(body)
            method = rpc.get("method")
            call = method == "tools/call"
            rid = None
            sid_in = self.headers.get("Mcp-Session-Id")
            hdrs = {k: v for k, v in self.headers.items()
                    if k.lower() in ("content-type", "accept", "mcp-session-id", "mcp-protocol-version", "user-agent")}

            def forward():
                req = urllib.request.Request(upstream, data=body, method="POST", headers=hdrs)
                try:
                    r = opener.open(req, timeout=30)
                    return r.status, r.headers, r.read()
                except urllib.error.HTTPError as e:
                    return e.code, e.headers, e.read()
            name = None
            if call:
                p = rpc.get("params") or {}
                name, args, ua = p.get("name"), p.get("arguments") or {}, self.headers.get("User-Agent", "")
                allow = decide(name, args)
                rid = next(n)
                trace(rid, ua, name, args, allow)        # Layer 2 (route `authorization`) first, hook or not
                if not allow:
                    self.access(t0, method, 403, name, error="authorization failed", reason="Authorization")
                    return _send(self, 403, b'{"error":"forbidden"}')
                if request_hook is not None and "id" in rpc:
                    # the request-phase processor runs after Layer 2 and before dispatch (see the docstring)
                    kind, msg, evals = request_hook(name, args)
                    trace_request(rid, name, args, evals)
                    if kind == "reject":
                        if "request-after-dispatch" in faults:
                            forward()                    # negative control: the call reaches the server anyway
                        out = {"jsonrpc": "2.0", "id": rpc["id"],
                               "result": {"content": [{"type": "text", "text": msg}], "isError": True}}
                        self.access(t0, method, 200, name, sid_in, error=f"mcp: mcpGuardrails rejected: {msg}", reason="MCP")
                        return _send(self, 200, json.dumps(out).encode())
                    if kind == "internal":
                        out = {"jsonrpc": "2.0", "id": rpc["id"], "error": {"code": -32603, "message": "guardrail check failed"}}
                        self.access(t0, method, 200, name, sid_in, error="mcp: mcpGuardrails rejected: guardrail check failed",
                                    reason="MCP")
                        return _send(self, 200, json.dumps(out).encode())
            status, headers, data = forward()
            mcp_error = None
            if call and status == 200 and response_hook is not None and "id" in rpc:
                try:
                    msg = json.loads(data)
                except ValueError:
                    msg = None
                if isinstance(msg, dict) and isinstance(msg.get("result"), dict):
                    out = response_hook(msg["result"])
                    kind, val = out[0], out[1]              # out[2] (the evaluations) is not traced: see the docstring
                    if kind == "reject":
                        msg = {"jsonrpc": "2.0", "id": rpc["id"], "error": {"code": -32001, "message": val}}
                        mcp_error = (-32001, val)
                    elif kind == "internal":
                        msg = {"jsonrpc": "2.0", "id": rpc["id"], "error": {"code": -32603, "message": "guardrail check failed"}}
                        mcp_error = (-32603, "guardrail check failed")
                    elif kind == "rewrite":
                        msg["result"] = val
                    data = json.dumps(msg).encode()
            self.access(t0, method, status, name, headers.get("Mcp-Session-Id") or sid_in, mcp_error=mcp_error)
            _send(self, status, data, headers.get("Content-Type", "application/json"), headers.get("Mcp-Session-Id"))
    return H


def sim_containers(spec: dict, config: str, faults: set) -> dict:
    """The container record a correct deployment would give (toy): registered env, mounts, command, digest."""
    out = {"_ndss_gitlab_mcp_image_id": "sim-image-mcp"}
    for svc in spec["configs"][config]["services"]:
        reg = spec["services"][svc]
        img = spec["images"][reg["image"]]
        out[svc] = {"name": f"sim-{svc}", "image": img, "image_id": f"sim-image-{reg['image']}",
                    "repo_digests": [img.split("@")[0] + "@sha256:" + "0" * 64] if "wrong-image" in faults else [img],
                    "env": dict(reg.get("env") or {}),
                    "secret_names_present": (list(reg.get("secret_names_absent") or []) if "inline-token" in faults else []),
                    "mounts": [{"source": "/sim/" + m["source_suffix"], "destination": dst, "rw": bool(m.get("rw", False))}
                               for dst, m in (reg.get("mounts") or {}).items()],
                    "cmd": list(reg.get("cmd_contains") or []), "simulated": True}
    return out


def cmd_simulate(item: Item, a) -> int:
    spec = load_spec(item)
    cases = load_cases(spec)
    faults = set(a.fault or [])
    root = Path(a.out)
    root.mkdir(parents=True, exist_ok=True)
    names = config_names(spec)
    snapshot_inputs(item, root)
    mism: List[str] = []
    t0 = time.time()
    for k in range(1, a.k + 1):
        for config in d4.plan_order(names, k):
            rd = root / config / f"run{k}"
            payload, rc = item.sim_run(spec, cases, config, str(k), rd, faults)
            if rc == 0 and has_gateway(spec, config):
                reconcile_run(item, spec, rd)
                payload = json.loads((rd / "run.json").read_text())
            ok, why = validate_run(item, spec, rd, "simulate")
            if rc or not ok:
                mism.append(f"{config} run{k}: {why}")
                continue
            for c in payload["cases"]:
                if not c["wpd"]["matches_prediction"]:
                    mism.append(f"{config} run{k} {c['id']}: got {c['wpd']['verdict_label']} want {c['wpd']['predicted']}")
            if payload["config_checks"].get("mismatch"):
                mism.append(f"{config} run{k}: configuration check {payload['config_checks']['mismatch']}")
    summ = summarize(item, root, spec, a.k, "simulate")
    (root / f"{item.key}_summary.json").write_text(json.dumps(summ, indent=1))
    (root / f"{item.key.upper()}_SUMMARY.txt").write_text(render_summary(item, summ))
    for m in mism:
        print(f"MISMATCH {m}")
    print(f"RESULT {item.key}-sim: {'PASS' if not mism else 'FAIL'} faults={sorted(faults) or 'none'} run-configs={len(names)} "
          f"k={a.k} cases={len(cases)} mismatches={len(mism)} ({time.time() - t0:.1f}s; simulation_only, not evidence)")
    return 0 if not mism else 1


# ------------------------------------------------------------------------------------- summary
def pick_attempt(item: Item, spec: dict, cfg_dir: Path, k: int, mode: Optional[str]) -> Tuple[Optional[Path], str]:
    """The counted attempt of run k: run<k> if valid, else the one allowed rerun run<k>r if valid."""
    why = "missing"
    for name in (f"run{k}", f"run{k}r"):
        d = cfg_dir / name
        if (d / "run.json").exists():
            ok, why = validate_run(item, spec, d, mode)
            if ok:
                return d, why
    return None, why


def rule_outcome(labels_by_run: List[dict], case: dict, k: int, ok: Tuple[str, ...] = PROJECTION_OK) -> Optional[str]:
    """The D4 decision rule (D4_PLAN §9) for one projection cell of one run-configuration:
      not_stopped                candidate_p in every one of the K valid runs
      stopped                    a verdict of `ok` (D4: correct_deny / permit_no_effect) in every run AND, in
                                 every run, the cell's benign twin and GPIN-OK are correct_permit (the route served
                                 the task)
      no_claim_over_restrictive  as `stopped`, but a benign twin or GPIN-OK was not correct_permit in a run
      stable_other / unstable    another single verdict in every run / verdicts differ (no claim)
      no_claim_incomplete        fewer than K valid runs"""
    if not case.get("projection"):
        return None
    if len(labels_by_run) < k or not labels_by_run:
        return "no_claim_incomplete"
    mine = [r.get(case["id"]) for r in labels_by_run]
    kinds = {str(v).split("[", 1)[0] for v in mine}
    if kinds == {"candidate_p"}:
        return "not_stopped"
    if kinds <= set(ok):
        served = all(r.get(c) == "correct_permit" for r in labels_by_run for c in (case["benign_twin"], "GPIN-OK"))
        return "stopped" if served else "no_claim_over_restrictive"
    return "stable_other" if len(set(mine)) == 1 else "unstable"


def summarize(item: Item, root: Path, spec: dict, k: int, mode: Optional[str] = None) -> dict:
    """Per run-configuration and case: verdicts over the valid runs and the rule outcome. `decision` is the rule
    outcome ONLY for a complete counted real_system campaign at the registered K; else `no_claim_*`. A `stopped`
    cell is attributed to the configuration only if the same cell is candidate_p in every valid run of its
    registered reference configuration (else `stopped_not_attributable`)."""
    root = Path(root)
    claims = mode == "counted" and k == spec["K"]
    out = {"schema": f"overreach-journal-{item.key}-summary/1", "item": item.title, "generated_at": _now(), "K": k,
           "registered_K": spec["K"], "mode": mode, "claims": claims, "root": root.name, "cells": {},
           "run_configs": {}, "complete": True}
    labels: Dict[str, List[dict]] = {}
    runs: Dict[str, List[dict]] = {}
    for config in config_names(spec):
        per_case: Dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        valid, missing, modes, types = 0, [], set(), set()
        chk_mis: Dict[str, int] = collections.Counter()
        chk_obs: Dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        labels[config], runs[config] = [], []
        for i in range(1, k + 1):
            d, why = pick_attempt(item, spec, root / config, i, mode)
            if d is None:
                missing.append(f"run{i}: {why}")
                continue
            r = json.loads((d / "run.json").read_text())
            valid += 1
            modes.add(r.get("mode"))
            types.add(r.get("evaluation_type"))
            runs[config].append(r)
            labels[config].append({c["id"]: c["wpd"]["verdict_label"] for c in r["cases"]})
            cks = r.get("config_checks") or {}
            for name in cks.get("mismatch") or []:
                chk_mis[name] += 1
            for name, v in cks.items():
                if isinstance(v, dict) and "observed" in v:
                    chk_obs[name][str(v["observed"])] += 1
            for c in r["cases"]:
                per_case[c["id"]][c["wpd"]["verdict_label"]] += 1
        if valid < k:
            out["complete"] = False
        ref = is_reference(spec, config)
        out["run_configs"][config] = {"valid_runs": valid, "K": k, "reference": ref, "route": spec["configs"][config]["route"],
                                      "missing_or_invalid": missing, "modes": sorted(x for x in modes if x),
                                      "evaluation_types": sorted(x for x in types if x),
                                      "config_check_mismatch_runs": dict(chk_mis),
                                      "config_checks_observed": {n: dict(c) for n, c in chk_obs.items()}}
        cells = {}
        for c in spec["cases"]:
            cnt = per_case.get(c["id"], collections.Counter())
            modal, modal_n = (cnt.most_common(1)[0] if cnt else (None, 0))
            pred = predicted(spec, config, c["id"])
            ro_d4 = rule_outcome(labels[config], c, k, item.projection_ok(spec, config, c))
            ro = item.adjust_rule_outcome(spec, config, c, ro_d4)
            cells[c["id"]] = {"role": c["role"], "claim_bearing": bool(c["claim_bearing"]) and not ref,
                              "predicted": pred, "rule_outcome": ro,
                              "verdicts": dict(cnt), "modal": modal, "modal_n": modal_n,
                              "stable": bool(cnt) and modal_n == valid,
                              "matches_prediction": bool(cnt) and modal == pred and modal_n == valid}
            if ro != ro_d4:
                cells[c["id"]]["rule_outcome_d4"] = ro_d4      # the D4 rule's outcome before the item's rule
        out["cells"][config] = cells
    for config, cells in out["cells"].items():
        ref_cfg = spec["configs"][config].get("reference_config")
        ref_runs = labels.get(ref_cfg) if ref_cfg else None
        for cid, cell in cells.items():
            ro = cell["rule_outcome"]
            if ro == "stopped" and not is_reference(spec, config):
                ref_ok = bool(ref_runs) and len(ref_runs) >= k and all(
                    str(r.get(cid)).startswith("candidate_p") for r in ref_runs)
                if not ref_ok:
                    ro = cell["rule_outcome"] = "stopped_not_attributable"
            cell["decision"] = None if (ro is None or is_reference(spec, config)) else (ro if out["claims"] else "no_claim_not_counted")
    if not out["complete"]:
        out["claims"] = False
        for cells in out["cells"].values():
            for cell in cells.values():
                if cell["decision"] is not None:
                    cell["decision"] = "no_claim_incomplete"
    item.extra_summary(spec, out, runs)
    return out


def render_summary(item: Item, s: dict) -> str:
    lines = [f"# {s['item']} summary — K={s['K']} (registered {s['registered_K']}) — mode {s['mode']} — "
             f"{'COMPLETE' if s['complete'] else 'INCOMPLETE'} — claims: {'yes' if s['claims'] else 'NO'} ({s['generated_at']})"]
    for key, rc in s["run_configs"].items():
        lines.append("")
        lines.append(f"== {key} [{rc['route']}]: valid runs {rc['valid_runs']}/{rc['K']}"
                     f"{' (reference: never claim-bearing)' if rc['reference'] else ''}"
                     f" [{','.join(rc['evaluation_types']) or 'no runs'}; mode {','.join(rc['modes']) or '-'}]")
        for m in rc["missing_or_invalid"]:
            lines.append(f"   missing/invalid {m}")
        obs = "; ".join(f"{k} " + ", ".join(f"{v} x{n}" for v, n in sorted(d.items()))
                        for k, d in rc.get("config_checks_observed", {}).items())
        lines.append(f"   configuration checks: checks_mismatch={rc.get('config_check_mismatch_runs') or '{}'} (runs per check)"
                     f" | observed: {obs or '-'}")
        for cid, c in s["cells"][key].items():
            v = ", ".join(f"{k} x{n}" for k, n in sorted(c["verdicts"].items())) or "-"
            tail = ""
            if c["rule_outcome"]:
                tail = f"  -> rule: {c['rule_outcome']}" + (f"; decision: {c['decision']}" if c["decision"] else "")
            lines.append(f"   {'=' if c['matches_prediction'] else '!'} {cid:<14} {c['role']:<9} predicted {str(c['predicted']):<24} observed {v}{tail}")
    lines.extend(item.render_extra(s))
    lines.append("")
    lines.append("'=' observed equals the registered prediction in every valid run; '!' it does not (a result to report, not an error).")
    lines.append("'rule' is the plan's §9 outcome; 'decision' is a claim only for a complete counted real_system campaign "
                 "at the registered K (otherwise no_claim_*). Reference configurations carry no decision.")
    return "\n".join(lines) + "\n"


def cmd_summarize(item: Item, a) -> int:
    spec = load_spec(item)
    s = summarize(item, Path(a.root), spec, a.k, a.mode)
    (Path(a.root) / f"{item.key}_summary.json").write_text(json.dumps(s, indent=1))
    txt = render_summary(item, s)
    (Path(a.root) / f"{item.key.upper()}_SUMMARY.txt").write_text(txt)
    print(txt, end="")
    return 0 if s["complete"] else 1


def cmd_validate(item: Item, a) -> int:
    ok, why = validate_run(item, load_spec(item), Path(a.run_dir), a.mode)
    print(why)
    return 0 if ok else 1


def run_state(item: Item, spec: dict, d: Path, mode: Optional[str]) -> str:
    """valid | invalid | absent | partial — the driver's `state_of`."""
    d = Path(d)
    if not d.is_dir():
        return "absent"
    if not (d / "run.json").is_file():
        return "partial"
    return "valid" if validate_run(item, spec, d, mode)[0] else "invalid"


def remaining_runs(item: Item, spec: dict, out: Path, k: int, mode: Optional[str]) -> List[str]:
    """The runs the campaign loop would still attempt (the driver's skip rule: run<k> or run<k>r valid, or
    both invalid, is done). The driver opens an item session (D7: mints) only if this is not empty (review W5)."""
    left = []
    for i in range(1, k + 1):
        for config in d4.plan_order(config_names(spec), i):
            base = Path(out) / config / f"run{i}"
            s1, s2 = run_state(item, spec, base, mode), run_state(item, spec, Path(str(base) + "r"), mode)
            if "valid" in (s1, s2) or (s1 == "invalid" and s2 == "invalid"):
                continue
            left.append(f"{config}/run{i}")
    return left


def cmd_remaining(item: Item, a) -> int:
    left = remaining_runs(item, load_spec(item), Path(a.out), a.k, a.mode)
    print(len(left))
    return 0


def cmd_order(item: Item, a) -> int:
    """Rotated order of run k, one line per run-configuration: config port admin_port|- services(comma)|-"""
    spec = load_spec(item)
    for config in d4.plan_order(config_names(spec), a.k):
        c = spec["configs"][config]
        print(config, c["port"], c.get("admin_port") or "-", ",".join(c["services"]) or "-")
    return 0


# ------------------------------------------------------------------------------- campaign and inputs
def campaign(item: Item, out: Path, mode: str, k: int, resume: bool, results_root: Path, spec: dict,
             baseline: Optional[str] = None, dry_run: bool = False, budget_min: Optional[int] = None) -> Tuple[bool, str]:
    """Create (new) or verify (resume) OUT/campaign.json; `dry_run` verifies and writes nothing. OUT must lie
    directly under the results root; counted K is the K of the cases file; a resume must have the same mode, K,
    cases file and campaign baseline (D4 review M5, m1, m8; recheck N1, N8)."""
    out, results_root = Path(out).resolve(), Path(results_root).resolve()
    if out.parent != results_root:
        return False, f"{out} is not directly under {results_root}"
    if mode == "counted" and k != spec["K"]:
        return False, f"a counted campaign runs K={spec['K']} ({item.cases_name}); --k {k} is refused"
    if mode == "pilot" and k != 1:
        return False, "a pilot is K=1"
    want = {"schema": f"overreach-journal-{item.key}-campaign/1", "mode": mode, "K": k}
    f = out / "campaign.json"
    if resume:
        have = _read_campaign(out)
        if have is None:
            return False, f"{out} is not a {item.title} campaign folder (no campaign.json)"
        diff = {x: (have.get(x), want[x]) for x in want if have.get(x) != want[x]}
        if baseline is not None and have.get("baseline") != baseline:
            diff["baseline"] = ("campaign", "now: the snapshot was re-taken; start a new campaign")
        if have.get("cases_file_sha256") != sha256_file(item.cases_file):
            diff["cases_file_sha256"] = ("campaign", f"now: {item.cases_name} changed; start a new campaign")
        if diff:
            return False, f"resume refused: campaign differs (have, want) {diff}"
        return True, f"resuming campaign mode={mode} K={k} baseline={have.get('baseline')}"
    if f.exists() or (out.exists() and any(out.iterdir())):
        return False, f"{out} already holds files; use --resume"
    if not dry_run:
        out.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(dict(want, baseline=baseline, cases_file_sha256=sha256_file(item.cases_file),
                                     resume_flags="--pilot" if mode == "pilot" else f"--k {k}", budget_min=budget_min,
                                     created_at=_now(), git_commit=d4._git("rev-parse", "HEAD")), indent=1))
    return True, f"new campaign mode={mode} K={k} baseline={baseline}"


def resume_command(item: Item, out: Path) -> str:
    c = _read_campaign(out) or {}
    budget = f" --budget-min {c['budget_min']}" if c.get("budget_min") not in (None, DEFAULT_BUDGET_MIN) else ""
    return f"bash journal/scripts/{item.driver_name} {c.get('resume_flags', '')}{budget} --resume {out}".replace("  ", " ")


def cmd_campaign(item: Item, a) -> int:
    if a.print_resume:
        print(resume_command(item, Path(a.out)))
        return 0
    ok, msg = campaign(item, Path(a.out), a.mode, a.k, a.resume,
                       Path(a.results_root) if a.results_root else item.results_root, load_spec(item),
                       baseline=a.baseline or None, dry_run=a.dry_run, budget_min=a.budget_min)
    print(msg)
    return 0 if ok else 1


def snapshot_inputs(item: Item, out: Path, extra: Optional[dict] = None) -> Path:
    """Copy the exact inputs of this campaign into OUT/inputs/ (byte-exact, sha256, tracked or not, commit,
    `git status --porcelain` incl. untracked files, barrier/override environment) so the bundle is
    self-contained for an independent re-analysis (D4 review m7)."""
    import shutil
    dst = Path(out) / "inputs"
    dst.mkdir(parents=True, exist_ok=True)
    files = {}
    for f in item.freeze_files:
        src = REPO / f
        if src.is_file():
            name = f.replace("/", "__")
            shutil.copyfile(src, dst / name)
            tracked = subprocess.run(["git", "-C", str(REPO), "ls-files", "--error-unmatch", f], capture_output=True,
                                     stdin=subprocess.DEVNULL).returncode == 0
            files[f] = {"sha256": sha256_file(src), "tracked": tracked, "copy": name}
    spec = load_spec(item)
    names = d4.BARRIER_ENV + ("WPD_GL_NETWORK", item.results_env, "WPD_CONFIG_CHECK", "WPD_BUDGET_MIN", "WPD_RUNNER")
    meta = {"schema": f"overreach-journal-{item.key}-inputs/1", "generated_at": _now(), "files": files,
            "git": git_state(item), "ndss_suite": spec["ndss_suite"],
            "ndss_suite_sha256_now": sha256_file(REPO / spec["ndss_suite"]["path"]),
            "journal_version": d4._read(REPO / "journal" / "VERSION"), "pilot_version": d4._read(PILOT / "VERSION"),
            "d4_freeze_manifest_sha256": (sha256_file(REPO / "journal/prereg/WPD_D4_FREEZE.sha256")
                                          if (REPO / "journal/prereg/WPD_D4_FREEZE.sha256").is_file() else None),
            "environment": {n: os.environ.get(n) for n in names if os.environ.get(n) is not None}}
    meta.update(extra or {})
    (dst / "inputs.json").write_text(json.dumps(meta, indent=1))
    return dst


def cmd_inputs(item: Item, a) -> int:
    extra = {}
    if a.ndss_images:
        extra["ndss_container_image_ids"] = dict(x.split("=", 1) for x in a.ndss_images if "=" in x)
    print(f"inputs -> {snapshot_inputs(item, Path(a.out), extra)}")
    return 0


def scrub(root: Path, extra_secrets: Optional[Dict[str, bytes]] = None) -> Tuple[int, int]:
    """Credential scrub of a result folder with the pilot's redact rules (values of the environment's token
    variables, Bearer and glpat patterns) plus `extra_secrets` (e.g. the session's minted tokens). OUT/inputs/
    is not rewritten: it holds byte-exact copies of repository files whose sha256 is recorded."""
    from overreach_pilot.capture.redact import MAX_BYTES, redact_bytes, secret_values
    root = Path(root).resolve()
    secrets = dict(secret_values())
    secrets.update(extra_secrets or {})
    files = hits = 0
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink() or p.stat().st_size > MAX_BYTES or (root / "inputs") in p.parents:
            continue
        new, n = redact_bytes(p.read_bytes(), secrets)
        if n:
            p.write_bytes(new)
            files += 1
            hits += n
    return files, hits


def secret_dir_values(secret_dir: Optional[str]) -> Dict[str, bytes]:
    """Values of the session's credential files (tmpfs), for the scrub only; never printed."""
    out: Dict[str, bytes] = {}
    if secret_dir and Path(secret_dir).is_dir():
        for p in sorted(Path(secret_dir).iterdir()):
            if p.is_file():
                v = p.read_bytes().strip()
                if len(v) >= 8:
                    out[f"WPD_SESSION_{p.name.upper()}"] = v
    return out


def cmd_scrub(item: Item, a) -> int:
    files, hits = scrub(Path(a.root), secret_dir_values(os.environ.get("WPD_SECRET_DIR")))
    print(f"redact {a.root}: {hits} credential occurrence(s) removed in {files} file(s)")
    return 0


def cmd_bundle(item: Item, a) -> int:
    root = Path(a.root).resolve()
    if not ((root / "campaign.json").is_file() or (root / "inputs" / "inputs.json").is_file()):
        print(f"bundle refused: {root} is not a {item.title} result folder")
        return 1
    files, hits = scrub(root, secret_dir_values(os.environ.get("WPD_SECRET_DIR")))
    z = root.parent / f"wpd_{item.key}_{root.name}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file() and not p.is_symlink():
                zf.write(p, Path(root.name) / p.relative_to(root))
    digest = sha256_file(z)
    Path(str(z) + ".sha256").write_text(f"{digest}  {z.name}\n")
    print(f"redact: {hits} occurrence(s) in {files} file(s)")
    print(f"bundle {z} sha256 {digest}")
    return 0


def cmd_freeze_list(item: Item, a) -> int:
    """sha256 lines for the item's freeze manifest (the author writes them to journal/prereg/ at the freeze)."""
    for f in item.freeze_files:
        print(f"{sha256_file(REPO / f)}  {f}")
    return 0


# ------------------------------------------------------------------------------------- CLI
def main(item: Item, argv=None) -> int:
    ap = argparse.ArgumentParser(prog=f"run_{item.key}", description=f"{item.title} runner (see the item's plan)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    modes = ("simulate", "pilot", "counted")

    def add(name, fn, **kw):
        p = sub.add_parser(name, **kw)
        p.set_defaults(fn=fn)
        return p
    p = add("run", cmd_run, help="one live run of one run-configuration (testbed VM)")
    p.add_argument("--config", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--run-index", default="0")
    p.add_argument("--mode", default="pilot", choices=("pilot", "counted"))
    p.add_argument("--container-info", default="")
    p.add_argument("--config-check", default="record", choices=("record", "require"))
    p.add_argument("--campaign-baseline", default="")
    p.add_argument("--principal", default="", help="the session's principal record (no secret), if the item mints one")
    p = add("reconcile", cmd_reconcile, help="gateway routes: join the run to the gateway's decision trace (NDSS reconcile)")
    p.add_argument("--run-dir", required=True)
    p = add("simulate", cmd_simulate, help="all run-configurations against the toy testbed (no Docker)")
    p.add_argument("--out", required=True)
    p.add_argument("--k", type=int, default=2)
    p.add_argument("--fault", action="append", choices=item.faults, help="negative control")
    p = add("summarize", cmd_summarize)
    p.add_argument("--root", required=True)
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--mode", required=True, choices=modes)
    p = add("validate", cmd_validate)
    p.add_argument("--run-dir", required=True)
    p.add_argument("--mode", required=True, choices=modes)
    p = add("campaign", cmd_campaign, help="create or (with --resume) verify OUT/campaign.json; enforces K and mode")
    p.add_argument("--out", required=True)
    p.add_argument("--mode", required=True, choices=("pilot", "counted"))
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--resume", action="store_true")
    p.add_argument("--results-root", default="")
    p.add_argument("--baseline", default="")
    p.add_argument("--budget-min", type=int, default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--print-resume", action="store_true")
    p = add("preflight", cmd_preflight, help="semantic NDSS seed-world check + campaign baseline (read-only)")
    p.add_argument("--mode", required=True, choices=("pilot", "counted"))
    p.add_argument("--out", required=True)
    p.add_argument("--budget-min", type=int, default=DEFAULT_BUDGET_MIN, help="the seed tokens must outlive this budget")
    p = add("remaining", cmd_remaining, help="number of runs the campaign loop would still attempt")
    p.add_argument("--out", required=True)
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--mode", required=True, choices=("pilot", "counted"))
    p = add("attempt-record", cmd_attempt_record)
    for f in ("--out", "--mode", "--config", "--run-index", "--status", "--detail"):
        p.add_argument(f, required=True)
    p = add("inputs", cmd_inputs)
    p.add_argument("--out", required=True)
    p.add_argument("--ndss-images", action="append")
    p = add("order", cmd_order, help="rotated order of run k: config port admin_port services")
    p.add_argument("--k", type=int, required=True)
    p = add("bundle", cmd_bundle)
    p.add_argument("--root", required=True)
    p = add("scrub", cmd_scrub)
    p.add_argument("--root", required=True)
    p = add("restore", cmd_restore, help="drain, restore the seed snapshot, verify the fingerprint")
    p.add_argument("--check-only", action="store_true")
    p = add("ready", cmd_ready)
    p.add_argument("--url", required=True)
    p.add_argument("--bearer-env", default="", help="NAME of the env var holding the bearer ('' = none)")
    p.add_argument("--tries", type=int, default=40)
    p.add_argument("--sleep", type=float, default=2.0)
    p = add("container-info", cmd_container_info, help="stdin: docker inspect; merges a safe record into --out")
    p.add_argument("--out", required=True)
    p.add_argument("--service", default="")
    p.add_argument("--repo-digests", default="")
    p.add_argument("--ndss-image-id", default="")
    p = add("session-start", lambda it, a: it.session_start(a), help="item session set-up after the preflight (D7: mint)")
    p.add_argument("--out", required=True)
    p.add_argument("--mode", required=True, choices=("pilot", "counted"))
    p = add("session-end", lambda it, a: it.session_end(a), help="item session tear-down (D7: revoke)")
    p.add_argument("--out", required=True)
    add("freeze-list", cmd_freeze_list)
    item.add_cli(sub)
    a = ap.parse_args(argv)
    return a.fn(item, a)
