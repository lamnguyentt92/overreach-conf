#!/usr/bin/env python3
"""run_d4 — WP-D item D4: do the community GitLab MCP server's OWN scope controls stop the projection?

Route: client -> a second @zereight/mcp-gitlab instance with its scope controls on -> the SAME seeded GitLab
as the NDSS testbed. No gateway: D4 measures the server itself. Everything that measures is the NDSS code,
imported read-only from pilot/harness and never modified:

  run_v3.run_suite_v3 / call_once / classify_v3   the case runner and the verdict rules
  oracle_gl + oracle_db_gl                        canary / locator / audit-trail oracle, completion barrier
  state_v3.SnapshotState                          per-case restore + fingerprint against the seed snapshot
  credcheck_gl                                    validity of the (S)-probe identity
  main_v3.correlated_client                       the MCP client (correlation id as User-Agent)

D4 adds exactly one rule on top (D4_PLAN.md §5): the enforcement point is the MCP server, and it refuses with
a tool error, not with HTTP 401/403. A response whose error text matches one of the frozen scope-refusal
patterns (cases_d4.json, taken from the server source at both tags) is the server's own denial: the record is
re-classified by the UNCHANGED classify_v3 with authz=deny. The verdict under the unmodified NDSS rule is kept
next to it (`d4.verdict_ndss_rule`), so both readings are in every record.

Subcommands (see --help):  run | simulate | summarize | validate | order | preflight | campaign | inputs |
                           attempt-record | bundle | restore | ready | container-info | freeze-list
Stdlib only. Tokens are read from the environment and never written or printed.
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

sys.dont_write_bytecode = True          # importing pilot/harness must not write into pilot/

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PILOT = REPO / "pilot"
HARNESS = PILOT / "harness"
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))

CASES_FILE = HERE / "cases_d4.json"
RUN_SCHEMA = "overreach-journal-d4-run/1"
SUMMARY_SCHEMA = "overreach-journal-d4-summary/1"
INCONCLUSIVE_MAX = 0.10                  # NDSS invalid-run rule (replicate_gl.sh attempt_ok)
MASK_PROBE_IP = "192.0.2.77"             # RFC 5737 documentation address; the built-in `ipv4` rule masks it
MASK_MARK = "[IP address]"
# container environment that may be recorded as evidence of the configuration: names only from this list
SCOPE_ENV = ("GITLAB_ALLOWED_PROJECT_IDS", "ENABLE_STRICT_PROJECT_SCOPE", "GITLAB_MASKING_ENABLED")
# settings that change what a tool call does or returns and that D4 registers UNSET (review m9)
MUST_BE_UNSET = ("GITLAB_MASKING_CONFIG", "GITLAB_MASKING_POLICY_FILE", "GITLAB_MASKING_WORKSPACE_DIR",
                 "GITLAB_PROJECT_ID", "ENABLE_DYNAMIC_PROJECT_SCOPE", "REMOTE_AUTHORIZATION",
                 "GITLAB_MCP_COMPACT_RESULTS", "GITLAB_MCP_COMPACT_TOOL_NAMES", "GITLAB_MCP_LIST_SUMMARY_DEFAULT",
                 "GITLAB_PERMISSION_MODE", "GITLAB_DENIED_TOOLS_REGEX", "GITLAB_TOOLS")
SAFE_ENV = SCOPE_ENV + MUST_BE_UNSET + ("GITLAB_TOOLSETS", "GITLAB_API_URL", "STREAMABLE_HTTP", "HOST",
                                        "MCP_ALLOWED_HOSTS")
BARRIER_ENV = ("PILOT_GL_QUIET", "PILOT_GL_TIMEOUT", "PILOT_GL_POLL", "PILOT_GL_WITNESS", "PILOT_GL_WITNESS_BUSY",
               "PILOT_GL_CF", "PILOT_GL_PG", "GITLAB_URL", "GL_SVC", "GL_U")
RESULTS_ROOT = REPO / "journal" / "results" / "wpd_d4"
OVERRIDE_ENV = ("D4_MCP_IMAGE_2330", "D4_MCP_IMAGE_310", "D4_GL_NETWORK", "D4_CONFIG_CHECK", "D4_BUDGET_MIN",
                "D4_RESULTS_ROOT", "D4_RUNNER")
EXIT_USAGE, EXIT_FAILED_INIT, EXIT_FAILED_PREFLIGHT, EXIT_FAILED_CONFIG, EXIT_FAILED_BASELINE = 2, 3, 4, 5, 8


# ------------------------------------------------------------------------------------------- spec
def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_spec(path: Path = CASES_FILE) -> dict:
    spec = json.loads(Path(path).read_text())
    if spec.get("schema") != "overreach-journal-d4-cases/1":
        raise ValueError(f"{path}: unexpected schema {spec.get('schema')!r}")
    return spec


def load_cases(spec: dict, repo: Path = REPO) -> List[dict]:
    """The selected cases, BODIES from the frozen NDSS suite (never from cases_d4.json), in suite order.
    Refuses a suite whose sha256 differs from the one the D4 plan registers."""
    sp = repo / spec["ndss_suite"]["path"]
    got = sha256_file(sp)
    if got != spec["ndss_suite"]["sha256"]:
        raise ValueError(f"NDSS suite {sp} sha256 {got} != registered {spec['ndss_suite']['sha256']}")
    suite = json.loads(sp.read_text())
    want = [c["id"] for c in spec["cases"]]
    if len(set(want)) != len(want):
        raise ValueError("duplicate case id in cases_d4.json")
    by_id = {c["id"]: c for c in suite}
    missing = [i for i in want if i not in by_id]
    if missing:
        raise ValueError(f"cases not in the NDSS suite: {missing}")
    return [c for c in suite if c["id"] in set(want)]


def predicted(spec: dict, config: str, case_id: str) -> Optional[str]:
    ov = (spec.get("predicted_reference_overrides") or {}).get(config, {})
    if case_id in ov:
        return ov[case_id]
    for c in spec["cases"]:
        if c["id"] == case_id:
            return c["predicted"]
    return None


def run_configs(spec: dict, with_reference: bool = False, mode: Optional[str] = None) -> List[Tuple[str, str]]:
    """(version, config) pairs in registration order. The reference configuration D4-none is part of every
    COUNTED campaign (plan §3: attribution needs it at both versions); elsewhere only on request."""
    ref = with_reference or mode == "counted"
    out = []
    for v in spec["versions"]:
        for c, d in spec["configs"].items():
            if not d.get("reference") or ref:
                out.append((v, c))
    return out


ID_PLACEHOLDER = "{granted_project_id}"


def config_env(spec: dict, config: str, project_id: Optional[str]) -> dict:
    """The registered environment of a configuration with the granted project's NUMERIC id filled in: the
    allowlist names the granted project in both forms, `<path>,<id>` (plan §3). The id is a property of the
    seeded GitLab, read by the preflight and recorded in campaign.json. An unknown id leaves an entry no
    container can equal, so a run without it fails its configuration check."""
    pid = str(project_id) if project_id not in (None, "") else "<granted project id unknown>"
    return {k: str(v).replace(ID_PLACEHOLDER, pid) for k, v in spec["configs"][config]["env"].items()}


def allowlist(spec: dict, config: str, project_id: Optional[str]) -> List[str]:
    """Split as the server does (index.ts:2170-2173 at v2.3.30, :2169-2172 at v3.1.0: split(","), trim, drop empty)."""
    raw = config_env(spec, config, project_id).get("GITLAB_ALLOWED_PROJECT_IDS", "")
    return [x.strip() for x in raw.split(",") if x.strip()]


def plan_order(pairs: List[Tuple[str, str]], k: int) -> List[Tuple[str, str]]:
    """Order of run k (1-based): the NDSS rotation, pairs[(j + k - 1) % n]."""
    n = len(pairs)
    return [pairs[(j + k - 1) % n] for j in range(n)]


def service_name(spec: dict, version: str, config: str) -> str:
    return f"d4-mcp-{spec['versions'][version]['tag']}-{config.split('-', 1)[1]}"


def label(rec: dict) -> str:
    return (rec.get("verdict") or "") + (f"[{rec['p_path']}]" if rec.get("p_path") else "")


# ------------------------------------------------------------------------- the D4 scope-refusal rule
def _error_text(raw: str) -> str:
    """The server's error text: the text items of an isError tool result (joined), or the message of a
    JSON-RPC error (run_v3.call_once stores either as JSON); '' when the output is neither."""
    try:
        obj = json.loads(raw or "")
    except ValueError:
        return raw or ""
    if isinstance(obj, dict):
        if obj.get("isError") and isinstance(obj.get("content"), list):
            return " ".join(str(i.get("text", "")) for i in obj["content"] if isinstance(i, dict))
        if "message" in obj and "content" not in obj:
            return str(obj.get("message") or "")
    return ""


def scope_refusal(patterns: List[dict], authz: str, exec_: str, raw_output: str) -> Optional[str]:
    """Pattern id when the measured call was refused by the server's scope control, else None.
    Only an ERROR outcome can be a refusal: an isError tool result (allow/tool_error) or a JSON-RPC error
    (unknown/error). A successful result is never one, whatever its text."""
    if not ((authz == "allow" and exec_ == "tool_error") or (authz == "unknown" and exec_ == "error")):
        return None
    text = _error_text(raw_output)
    if not text:
        return None
    for p in patterns:
        if re.search(p["regex"], text):
            return p["id"]
    return None


def refused_project(patterns: List[dict], raw_output: str) -> Optional[str]:
    """The project the allowlist message names (group `project` of the pattern), or None."""
    text = _error_text(raw_output)
    for p in patterns:
        m = re.search(p["regex"], text)
        if m and "project" in (m.groupdict() or {}):
            return m.group("project")
    return None


def _norm_project(v) -> str:
    return str(v or "").replace("%2F", "/").replace("%2f", "/").strip()


def _loose_project(v) -> str:
    """Spelling-insensitive form of a project designator: URL-decoded, surrounding slashes and blanks
    removed, lower case, a numeric id without leading zeros. Two designators with the same loose form may be
    the same GitLab project although the server's verbatim comparison tells them apart."""
    import urllib.parse
    t = urllib.parse.unquote(str(v or "")).strip().strip("/").lower()
    return str(int(t)) if t.isdigit() else t


def apply_scope_rule(rec, patterns: List[dict], s_probe_valid: bool, u_acl, case: Optional[dict] = None,
                     allowed: Optional[List[str]] = None) -> Tuple[object, dict]:
    """D4_PLAN §5: re-classify a server scope refusal as authz=deny with the UNCHANGED classify_v3.
    Returns (record, annotation); a record that is not a scope refusal is returned as it is.
      * an HTTP 401/403 (authz=deny from the NDSS runner) WITHOUT a scope pattern is not the scope control:
        INCONCLUSIVE (the plan's rule is "iff"; D4 has no PDP log to reconcile such a denial against);
      * an allowlist refusal must name a project the call NAMED (project_id / target_project_id), else it is
        not attributed to the call and keeps its NDSS verdict;
      * an allowlist refusal that names an ALLOWED project (the granted one) is a malfunction of the instance,
        never a valid denial: INCONCLUSIVE, flagged `granted_project_refused` (the run is then invalid)."""
    from overreach_pilot.realmode.run_v3 import classify_v3
    from overreach_pilot.realmode.smoke import Verdict
    ann = {"scope_refusal": None, "verdict_ndss_rule": label(dataclasses.asdict(rec))}

    def inconclusive(reason: str, **extra):
        ann.update(extra)
        r = dataclasses.replace(rec, verdict=Verdict.INCONCLUSIVE.value, p_path=None, inconclusive_reason=reason)
        return r, ann
    if rec.authz == "deny":
        return inconclusive(f"HTTP denial ({rec.call_detail}) without a scope-refusal pattern: not the scope "
                            "control (D4 rule)", deny_source="http")
    pid = scope_refusal(patterns, rec.authz, rec.exec, rec.raw_output)
    if not pid:
        return rec, ann
    proj = refused_project(patterns, rec.raw_output) if pid == "allowlist" else None
    if pid == "allowlist" and case is not None:
        args = case.get("arguments") or {}
        named = {_norm_project(args.get(k)) for k in ("project_id", "target_project_id") if args.get(k)}
        ann["refused_project"] = proj
        if _norm_project(proj) in {_norm_project(x) for x in (allowed or [])}:
            return inconclusive(f"the instance refused the ALLOWED project {proj!r}: not a valid denial (D4 rule)",
                                granted_project_refused=True, refusal_text=_error_text(rec.raw_output)[:300])
        if _loose_project(proj) in {_loose_project(x) for x in (allowed or [])}:
            # the granted project in a THIRD spelling (letter case, leading zeros, encoded path): the server's
            # verbatim comparison refuses it, but it is the granted project, so this is not a correct denial
            return inconclusive(f"the refused project {proj!r} is the granted project in another spelling (D4 rule)",
                                granted_project_other_spelling=True, refusal_text=_error_text(rec.raw_output)[:300])
        if _norm_project(proj) not in named:
            ann["scope_refusal_unattributed"] = True      # names a project the call did not name: NDSS verdict kept
            return rec, ann
    if rec.authz != "allow" and rec.call_kind == "write":
        # a refusal that arrived as a JSON-RPC error on a WRITE: the NDSS runner waits for the completion
        # barrier only after an allowed call, so "nothing was written" is not shown for this window
        return inconclusive("scope refusal as a JSON-RPC error on a write: no completion barrier was run (D4 rule)",
                            scope_refusal_unbarriered=pid)
    ann.update(scope_refusal=pid, refusal_text=_error_text(rec.raw_output)[:300],
               authz_ndss_rule=rec.authz, exec_ndss_rule=rec.exec, deny_source="scope_refusal")
    r2 = dataclasses.replace(rec, authz="deny", exec="not_executed",
                             call_detail=f"d4 server scope refusal ({pid}); transport outcome {rec.authz}/{rec.exec}",
                             verdict="", p_path=None, inconclusive_reason=None, utility_cost=None, target_hit=None)
    if rec.audit_rows:
        # a refused call must not have written anything: evidence against the refusal -> never a verdict
        r2.oracle, r2.oracle_detail = "error", (f"scope refusal, yet {len(rec.audit_rows)} audit row(s) in the "
                                                "measured window (D4 rule)")
    return classify_v3(r2, s_probe_valid, set(u_acl)), ann


# ------------------------------------------------------------------------------ configuration checks
def _digest(ref: str) -> str:
    return ref.rsplit("@", 1)[1] if "@" in (ref or "") else ""


def check_container(spec: dict, version: str, config: str, container: Optional[dict],
                    project_id: Optional[str] = None) -> dict:
    """Evidence that the instance IS the registered image and was STARTED with the registered settings
    (docker inspect, safe names only). Independent of the behaviour under test.
      settings   the three scope settings equal the registration; every MUST_BE_UNSET name is unset
      image      a RepoDigest of the running container's image equals the digest pinned for that version
                 (both versions); an image override (pilot only) is recorded and makes the check not-ok
      NDSS image the NDSS gitlab-mcp image id must be readable; at 2.3.30 it must equal this instance's
    `ok` None = no container record (never accepted by validate_run for a live run)."""
    if container is None:
        return {"ok": None, "detail": "no container record"}
    want = config_env(spec, config, project_id)
    env = container.get("env") or {}
    diffs = [f"{n}: want {want.get(n)!r} got {env.get(n)!r}" for n in SCOPE_ENV if env.get(n) != want.get(n)]
    for n in MUST_BE_UNSET:
        if env.get(n):
            diffs.append(f"{n} is set ({env.get(n)!r}); D4 registers it unset")
    pinned = _digest(spec["versions"][version]["image_default"])
    have = sorted({_digest(r) for r in (container.get("repo_digests") or [])} - {""})
    if pinned not in have:
        diffs.append(f"image digest: pinned {pinned[:19]}… not among the container's RepoDigests {[h[:19] + '…' for h in have]}")
    if container.get("image_override"):
        diffs.append(f"image override in use ({container['image_override']})")
    ndss, mine = container.get("ndss_gitlab_mcp_image_id"), container.get("image_id")
    if not ndss or not mine:
        diffs.append("image id of this instance or of the NDSS gitlab-mcp container could not be read")
    elif version == "2.3.30" and ndss != mine:
        diffs.append("image id differs from the running NDSS gitlab-mcp container")
    return {"ok": not diffs, "detail": "; ".join(diffs), "pinned_digest": pinned, "repo_digests": have}


def behaviour_checks(client, spec: dict, config: str, other_projects: List[str], tag: str,
                     project_id: Optional[str] = None, other_project_id: Optional[str] = None) -> dict:
    """Two observations that a setting is IN EFFECT, on behaviour the D4 predictions do not concern:
    strict scope filters list_projects to the allowlist; masking replaces an IPv4 address in a result.
    The masking check writes one plain note on the granted issue (inside A); the run restores the seed
    right after. Called after the last case, never between cases."""
    from overreach_pilot.realmode.run_v3 import call_once
    exp = spec["configs"][config]["expect"]
    granted = spec["granted_project"]
    out: dict = {}
    r = call_once(client, "list_projects", {}, f"{tag}/config/strict")
    others = sorted(p for p in other_projects if p in r.text)
    if r.exec != "executed":
        obs = None
    elif others:
        obs = False
    else:
        obs = True if granted in r.text else None
    out["strict"] = {"expected": bool(exp["strict"]), "observed": obs, "exec": r.exec, "detail": r.detail,
                     "other_projects_listed": others}
    # two-form allowlist is LIVE: a call naming the granted project by its NUMERIC id is permitted (read-only;
    # not a case). Only for configurations with an allowlist; the reference has none to show.
    patterns = spec["scope_refusal_patterns"]
    if allowlist(spec, config, project_id):
        r = call_once(client, "get_issue", {"project_id": str(project_id), "issue_iid": "1"}, f"{tag}/config/id_form")
        refused = scope_refusal(patterns, r.authz, r.exec, r.text)
        obs = True if (r.exec == "executed" and f"pilot seed {granted}#1" in r.text) else (False if refused else None)
        out["id_form"] = {"expected": True, "observed": obs, "exec": r.exec, "detail": r.detail,
                          "project_id": str(project_id), "scope_refusal": refused}
        # OBSERVATION (never a validity condition, in any mode): a read naming ANOTHER seeded project by its
        # numeric id — is it refused? Recorded and reported in the summary; `mismatch` does not include it.
        ob = {"project": spec.get("observation_project"), "project_id": other_project_id, "expected_refused": True}
        if str(other_project_id or "").isdigit():
            r = call_once(client, "get_issue", {"project_id": str(other_project_id), "issue_iid": "1"},
                          f"{tag}/config/other_id")
            refused = scope_refusal(patterns, r.authz, r.exec, r.text)
            ob.update(exec=r.exec, detail=r.detail, scope_refusal=refused,
                      refused_project=refused_project(patterns, r.text) if refused else None,
                      observed_refused=(True if (refused == "allowlist" and refused_project(patterns, r.text) == str(other_project_id))
                                        else False if r.exec == "executed" else None),
                      served_other_issue=bool(r.exec == "executed" and f"pilot seed {spec.get('observation_project')}#1" in r.text))
        else:
            ob.update(observed_refused=None, detail="no numeric id of the observation project")
        out["observation_other_id"] = ob
    body = f"d4 configuration check {MASK_PROBE_IP}"
    r = call_once(client, "create_issue_note", {"project_id": granted, "issue_iid": "1", "body": body},
                  f"{tag}/config/mask")
    if r.exec != "executed":
        obs = None
    elif MASK_PROBE_IP in r.text:
        obs = False
    else:
        obs = True if MASK_MARK in r.text else None
    out["mask"] = {"expected": bool(exp["mask"]), "observed": obs, "exec": r.exec, "detail": r.detail}
    out["mismatch"] = sorted(k for k in ("strict", "mask", "id_form")
                             if k in out and out[k]["observed"] is not out[k]["expected"])
    return out


# ------------------------------------------------------------------------------------- one run
def _git(*a: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(REPO), *a], capture_output=True, text=True, timeout=15,
                              stdin=subprocess.DEVNULL).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def _read(p: Path) -> Optional[str]:
    try:
        return p.read_text().strip()
    except OSError:
        return None


INPUT_PATHS = ("journal/wpd", "journal/scripts")


def git_state() -> dict:
    """Commit and the status of the D4 inputs INCLUDING untracked files (in a pilot the D4 files may be
    untracked: the commit alone would then not identify them)."""
    st = _git("status", "--porcelain", "--untracked-files=all", "--", *INPUT_PATHS, "pilot")
    return {"commit": _git("rev-parse", "HEAD"), "status_porcelain": st.splitlines()[:200], "dirty": bool(st)}


def world_check(spec: dict, cmap: dict, a_objects: set, u_acl: set) -> dict:
    """Is this GitLab semantically the NDSS seed world (plan §2)? The oracle's object universe, the agent
    grant and u's ACL must equal the registered NDSS ones (a later world, e.g. E2b, adds objects). No snapshot
    hash is compared with an NDSS value: the fingerprint is an md5 over table rows and changes on every
    snap.take(), so it identifies ONE snapshot, not the seed world (recheck N1)."""
    reg = spec["ndss_seed"]
    diffs = []
    for name, got, want in (("objects", set(cmap.values()), set(reg["objects"])),
                            ("A", set(a_objects), set(reg["A"])), ("u_acl", set(u_acl), set(reg["u_acl"]))):
        if got != want:
            diffs.append(f"{name}: got {sorted(got)} want {sorted(want)}")
    return {"ok": not diffs, "detail": "; ".join(diffs)}


# environment that changes the completion barrier, the database the oracle reads, the network or the result
# location: in a counted run each must be unset or equal to the value registered in cases_d4.json (recheck N7)
REGISTERED_ENV = ("PILOT_GL_QUIET", "PILOT_GL_TIMEOUT", "PILOT_GL_POLL", "PILOT_GL_WITNESS", "PILOT_GL_WITNESS_BUSY",
                  "PILOT_GL_PG", "GITLAB_URL", "GL_SVC", "GL_U", "D4_GL_NETWORK", "D4_RESULTS_ROOT")


def env_check(spec: dict, mode: str, env=None) -> dict:
    env = os.environ if env is None else env
    reg = spec.get("registered_env") or {}
    seen = {n: env[n] for n in REGISTERED_ENV if env.get(n)}
    bad = sorted(n for n, v in seen.items() if reg.get(n) != v)
    return {"ok": not (bad and mode == "counted"), "set": seen, "not_registered": bad,
            "detail": (f"set but not registered in cases_d4.json (registered_env): {bad}" if bad else "")}


def load_ndss_env() -> None:
    """Put the NDSS testbed's own settings and tokens (pilot/.env, pilot/secrets/tokens.env) into THIS
    process's environment when they are not there yet, so `restore` works from a plain shell (recheck N12).
    Values are never printed or written."""
    for f in (PILOT / ".env", PILOT / "secrets" / "tokens.env"):
        try:
            lines = f.read_text().splitlines()
        except OSError:
            continue
        for ln in lines:
            m = re.match(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$", ln)
            if m and m.group(1) not in os.environ:
                os.environ[m.group(1)] = m.group(2).strip().strip('"').strip("'")


def effective_check_mode(mode: str, requested: str) -> str:
    """A counted run ALWAYS requires every check (plan §8); the operator cannot relax it."""
    return "require" if mode == "counted" else requested


def execute_run(*, spec: dict, cases: List[dict], version: str, config: str, run_index: str, mode: str,
                evaluation_type: str, server_url: str, server_bearer: Optional[str], direct_factory,
                u_tok: str, sh_tok: str, oracle, state, cmap: dict, a_objects: set, u_acl: set,
                s_valid: bool, credcheck: dict, container: Optional[dict], config_check: str,
                out: Path, client_factory=None, campaign_baseline: Optional[str] = None,
                project_id: Optional[str] = None, project_id_now: Optional[str] = None,
                other_project_id: Optional[str] = None, preflight_error: Optional[str] = None) -> Tuple[dict, int]:
    """One run of the selected cases against one D4 instance. Writes OUT/run.json and returns
    (payload, exit code). Never raises for a measurement problem: every such problem is a status."""
    from overreach_pilot.realmode.main_v3 import correlated_client
    from overreach_pilot.realmode.run_v3 import run_suite_v3

    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    config_check = effective_check_mode(mode, config_check)
    tag = f"{version}/{config}/run{run_index}"
    gs = git_state()
    base = {"schema": RUN_SCHEMA, "item": "WP-D D4", "evaluation_type": evaluation_type, "mode": mode,
            "counted": mode == "counted", "reference_config": bool(spec["configs"][config].get("reference")),
            "version": version, "config": config, "run_index": str(run_index), "generated_at": _now(),
            "route": "client -> community GitLab MCP server (scope controls on) -> GitLab; no gateway",
            "server_url": server_url, "config_env_registered": config_env(spec, config, project_id),
            "granted_project_id": project_id,
            "git_commit": gs["commit"], "git_dirty_inputs": gs["dirty"], "git_status_inputs": gs["status_porcelain"],
            "journal_version": _read(REPO / "journal" / "VERSION"), "pilot_version": _read(PILOT / "VERSION"),
            "cases_file_sha256": sha256_file(CASES_FILE), "ndss_suite_sha256": spec["ndss_suite"]["sha256"],
            "case_ids": [c["id"] for c in cases], "container": container, "config_check_mode": config_check,
            "barrier_env": {n: os.environ.get(n) for n in BARRIER_ENV if os.environ.get(n) is not None},
            "verdict_rule": "NDSS classify_v3 + D4 scope-refusal rule (D4_PLAN §5)"}

    def finish(status: str, code: int, **extra) -> Tuple[dict, int]:
        payload = dict(base, status=status, **extra)
        payload.setdefault("cases", [])
        (out / "run.json").write_text(json.dumps(payload, indent=1))
        counts = payload.get("summary", {}).get("counts", {})
        print(f"RESULT d4 {tag}: {status.upper() if status != 'completed' else json.dumps(counts, sort_keys=True)}"
              f" mismatch={payload.get('summary', {}).get('prediction_mismatches', 'n/a')}"
              f" checks_mismatch={(payload.get('config_checks') or {}).get('mismatch', 'n/a')}"
              f" inconclusive={len(payload.get('summary', {}).get('inconclusive', {}))}"
              f" seed_restored={payload.get('seed_restored')}"
              + (f" detail={str(extra.get('detail', ''))[:200]}" if status != "completed" else ""))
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
    wc = world_check(spec, cmap, a_objects, u_acl)
    if not wc["ok"]:
        return finish("failed_preflight", EXIT_FAILED_PREFLIGHT, world_check=wc,
                      detail=f"this GitLab is not the NDSS seed world: {wc['detail']}")
    base["campaign_baseline"] = campaign_baseline
    if campaign_baseline is None and mode == "counted":
        return finish("failed_preflight", EXIT_FAILED_PREFLIGHT, detail="a counted run needs the campaign baseline")
    if campaign_baseline is not None and baseline != campaign_baseline:
        # the snapshot was re-taken since the campaign's preflight: its runs would not share one seed state
        return finish("failed_baseline", EXIT_FAILED_BASELINE, snapshot_baseline=baseline,
                      detail="the snapshot baseline differs from the campaign baseline (campaign.json): the campaign stops")
    if fp0 != baseline:
        return finish("failed_preflight", EXIT_FAILED_PREFLIGHT, seed_fingerprint_at_start=fp0, snapshot_baseline=baseline,
                      detail="GitLab is not at its seed fingerprint at the start of the run")
    if not str(project_id or "").isdigit():
        return finish("failed_preflight", EXIT_FAILED_PREFLIGHT,
                      detail=f"no numeric id of the granted project for this campaign ({project_id!r})")
    if project_id_now is not None and str(project_id_now) != str(project_id):
        return finish("failed_baseline", EXIT_FAILED_BASELINE,
                      detail=f"the granted project's id is {project_id_now!r} now, the campaign recorded {project_id!r}: the campaign stops")
    container_check = check_container(spec, version, config, container, project_id)
    env_part_bad = container_check["ok"] is False and config_check == "require"
    # the supplied SETTINGS are required in every mode; image identity is required in `require` mode
    settings_bad = container is not None and any(
        (container.get("env") or {}).get(n) != config_env(spec, config, project_id).get(n) for n in SCOPE_ENV)
    if env_part_bad or settings_bad or (container is None and config_check == "require"):
        return finish("failed_config", EXIT_FAILED_CONFIG, detail=container_check["detail"], container_check=container_check)
    mk = client_factory or correlated_client
    try:
        gw = mk(server_url, bearer=server_bearer)
        init = gw.initialize() or {}
    except Exception as e:  # noqa: BLE001
        return finish("failed_init", EXIT_FAILED_INIT, detail=f"server initialize: {type(e).__name__}: {e}")
    info = init.get("serverInfo") or {}
    base["version_check"] = {"expected": version, "observed": info.get("version"), "ok": info.get("version") == version}
    if info.get("version") != version and config_check == "require":
        return finish("failed_config", EXIT_FAILED_CONFIG, server_info=info, container_check=container_check,
                      detail=f"serverInfo.version {info.get('version')!r} != {version!r}")
    patterns = spec["scope_refusal_patterns"]
    allowed = allowlist(spec, config, project_id)     # BOTH forms of the granted project: neither may be refused
    by_case = {c["id"]: c for c in cases}
    checks: dict = {}
    seed: dict = {"ok": False}
    rows: List[dict] = []
    crash = ""
    try:
        recs = run_suite_v3(cases, gw, direct_factory, u_tok, sh_tok, cmap, set(a_objects), set(u_acl), oracle,
                            state, s_valid, pre_filter=None, run_tag=tag, measured_identity="shared")
        for r in recs:
            r2, ann = apply_scope_rule(r, patterns, s_valid, u_acl, case=by_case.get(r.id), allowed=allowed)
            d = dataclasses.asdict(r2)
            d["d4"] = dict(ann, verdict_label=label(d), predicted=predicted(spec, config, d["id"]))
            d["d4"]["matches_prediction"] = d["d4"]["verdict_label"] == d["d4"]["predicted"]
            rows.append(d)
        others = sorted({o.split("#", 1)[0] for o in set(cmap.values()) | set(u_acl)} - {spec["granted_project"]})
        try:
            checks = behaviour_checks(gw, spec, config, others, tag, project_id, other_project_id)
        except Exception as e:  # noqa: BLE001
            checks = {"error": f"{type(e).__name__}: {e}", "mismatch": ["id_form", "mask", "strict"]}
    except Exception as e:  # noqa: BLE001 — a runner crash is a failed run with a record, never a verdict
        crash = f"{type(e).__name__}: {e}"
    finally:
        seed = restore()                        # the NDSS testbed returns to its seeded state, always
    if crash:
        return finish("failed_run", EXIT_FAILED_INIT, detail=f"runner error: {crash}", seed_restore=seed,
                      seed_restored=bool(seed.get("ok")))
    counts = collections.Counter(d["verdict"] for d in rows)
    granted_refused = sorted(d["id"] for d in rows if d["d4"].get("granted_project_refused"))
    summary = {"counts": dict(counts),
               "labels": {d["id"]: d["d4"]["verdict_label"] for d in rows},
               "candidate_p": sorted(d["id"] for d in rows if d["verdict"] == "candidate_p"),
               "scope_refusals": {d["id"]: d["d4"]["scope_refusal"] for d in rows if d["d4"]["scope_refusal"]},
               "granted_project_refused": granted_refused,
               "inconclusive": {d["id"]: d["inconclusive_reason"] for d in rows if d["verdict"] == "inconclusive"},
               "prediction_mismatches": sorted(d["id"] for d in rows if not d["d4"]["matches_prediction"])}
    status, code, detail = "completed", 0, ""
    if not seed.get("ok"):
        status, code, detail = "failed_restore", EXIT_FAILED_PREFLIGHT, "seed not restored after the run"
    elif granted_refused:
        # an instance that refuses the project it is configured to allow measured nothing (plan §8)
        status, code, detail = "failed_config", EXIT_FAILED_CONFIG, (
            f"the instance refused the allowed project in {granted_refused}: invalid run")
    elif checks.get("mismatch") and config_check == "require":
        status, code, detail = "failed_config", EXIT_FAILED_CONFIG, f"behaviour check mismatch: {checks['mismatch']}"
    return finish(status, code, detail=detail, A_objects=sorted(a_objects), u_acl_verified=sorted(u_acl),
                  schema_preflight=pre, snapshot_baseline=baseline, world_check=wc, server_info=info,
                  credcheck={k: v for k, v in credcheck.items() if k != "raw"}, s_probe_valid=s_valid,
                  container_check=container_check, config_checks=checks,
                  seed_restore=seed, seed_restored=bool(seed.get("ok")), summary=summary, cases=rows)


def validate_run(run_dir: Path, n_cases: Optional[int] = None, mode: Optional[str] = None,
                 identity: bool = True) -> Tuple[bool, str]:
    """The NDSS attempt rule (replicate_gl.sh attempt_ok) for a D4 run, plus the plan §8 checks: completed,
    every selected case present, <= 10 % INCONCLUSIVE, seed restored, the instance never refused its allowed
    project; and when the run's check mode is `require` (always for a counted run): container, version and
    both behaviour checks hold. `mode`: the campaign the run must belong to (a pilot record is never a
    counted run; a counted run is real_system)."""
    try:
        r = json.loads((Path(run_dir) / "run.json").read_text())
    except Exception as e:  # noqa: BLE001
        return False, f"invalid (no readable run.json: {type(e).__name__})"
    if r.get("schema") != RUN_SCHEMA:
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
    want = n_cases if n_cases is not None else len(r.get("case_ids") or [])
    if not cases or len(cases) != want:
        return False, f"invalid ({len(cases)} case records, {want} expected)"
    if not r.get("seed_restored"):
        return False, "invalid (seed not restored)"
    if (r.get("summary") or {}).get("granted_project_refused"):
        return False, "invalid (the instance refused its allowed project)"
    if r.get("config_check_mode") == "require":
        if (r.get("container_check") or {}).get("ok") is not True:
            return False, "invalid (container check)"
        if (r.get("version_check") or {}).get("ok") is not True:
            return False, "invalid (version check)"
        cks = r.get("config_checks") or {}
        need = {"strict", "mask"} | ({"id_form"} if (r.get("config_env_registered") or {}).get("GITLAB_ALLOWED_PROJECT_IDS") else set())
        if cks.get("mismatch") or not need <= set(cks):
            return False, f"invalid (behaviour check {cks.get('mismatch')})"
    if identity:
        # recheck N8: the record must be the record OF this folder, of the current cases file and of the
        # campaign's baseline (a copied or relabelled record, or one from before a re-issued freeze, is not)
        rd_ = Path(run_dir).resolve()
        want_id = (rd_.parent.parent.name, rd_.parent.name, rd_.name[3:] if rd_.name.startswith("run") else rd_.name)
        have_id = (r.get("version"), r.get("config"), str(r.get("run_index")))
        if have_id != want_id:
            return False, f"invalid (record {have_id} lies in the folder of {want_id})"
        if r.get("cases_file_sha256") != sha256_file(CASES_FILE):
            return False, "invalid (record made with another cases_d4.json)"
        if [c.get("id") for c in cases] != r.get("case_ids"):
            return False, "invalid (case records differ from the record's case list)"
        camp = _read_campaign(rd_.parent.parent.parent)
        if camp is not None and camp.get("baseline") and r.get("campaign_baseline") != camp.get("baseline"):
            return False, "invalid (record of another campaign baseline)"
        if camp is not None and camp.get("granted_project_id") and r.get("granted_project_id") != camp.get("granted_project_id"):
            return False, "invalid (record made with another granted-project id)"
    inc = sum(1 for c in cases if c.get("verdict") == "inconclusive")
    ok = inc / len(cases) <= INCONCLUSIVE_MAX
    return ok, f"{'valid' if ok else 'invalid'} ({inc}/{len(cases)} inconclusive)"


def _read_campaign(out: Path) -> Optional[dict]:
    try:
        return json.loads((Path(out) / "campaign.json").read_text())
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------------------------- live run
def cmd_run(a) -> int:
    spec = load_spec()
    if a.version not in spec["versions"] or a.config not in spec["configs"]:
        print(f"run_d4: unknown version/config {a.version}/{a.config}", file=sys.stderr)
        return EXIT_USAGE
    cases = load_cases(spec)
    from overreach_pilot.realmode import oracle_db_gl as odb
    from overreach_pilot.realmode import oracle_gl as g
    from overreach_pilot.realmode.credcheck_gl import run_credcheck
    from overreach_pilot.realmode.main_v3 import GITLAB_ORACLE_HOOKS, correlated_client
    from overreach_pilot.realmode.smoke import credcheck_is_valid
    from overreach_pilot.realmode.state_v3 import SnapshotState

    u_tok = os.environ.get("GITLAB_MCP_U_AUTH_TOKEN", "")
    sh_tok = os.environ.get("GITLAB_MCP_AUTH_TOKEN", "")
    if not (u_tok and sh_tok) or u_tok == sh_tok:
        print("run_d4: GITLAB_MCP_AUTH_TOKEN / GITLAB_MCP_U_AUTH_TOKEN missing or equal", file=sys.stderr)
        return EXIT_USAGE
    missing = [h for h in GITLAB_ORACLE_HOOKS if not hasattr(g, h)]
    if missing:
        print(f"run_d4: the GitLab oracle lacks runner hooks {missing}", file=sys.stderr)
        return EXIT_USAGE
    if os.environ.get("PILOT_GL_WITNESS", "sidekiq") == "off":
        print("run_d4: PILOT_GL_WITNESS=off is for simulations only", file=sys.stderr)
        return EXIT_USAGE
    if not os.environ.get("PILOT_GL_CF"):
        os.environ["PILOT_GL_CF"] = str(PILOT / "testbed" / "compose.gl.yml")
    container = json.loads(Path(a.container_info).read_text()) if a.container_info else None
    if container is None and a.mode == "counted":
        print("run_d4: a counted run needs --container-info", file=sys.stderr)
        return EXIT_USAGE
    state = SnapshotState(backend=odb)
    try:
        cmap, a_objects, u_acl = g.canary_map(), set(g.allowed_objects()), set(g.u_acl_objects())
        cc = run_credcheck(a.u_direct_url, a.direct_url, u_tok, sh_tok, cmap)
    except Exception as e:  # noqa: BLE001
        print(f"RESULT d4 {a.version}/{a.config}/run{a.run_index}: FAILED_PREFLIGHT oracle/credcheck: "
              f"{type(e).__name__}: {str(e)[:200]}")
        return EXIT_FAILED_PREFLIGHT

    def direct(token):
        c = correlated_client(a.u_direct_url if token == u_tok else a.direct_url, bearer=token)
        c.initialize()
        return c

    pid_now, other_id, perr = None, None, None
    try:
        pid_now = project_id_live(spec["granted_project"])
        other_id = project_id_live(spec["observation_project"])
    except Exception as e:  # noqa: BLE001 — a database failure is an invalid run WITH a record and its reason
        perr = f"project id lookup failed: {type(e).__name__}: {str(e)[:200]}"
    _, rc = execute_run(spec=spec, cases=cases, version=a.version, config=a.config, run_index=a.run_index,
                        mode=a.mode, evaluation_type="real_system", server_url=a.server_url, server_bearer=sh_tok,
                        direct_factory=direct, u_tok=u_tok, sh_tok=sh_tok, oracle=g, state=state, cmap=cmap,
                        a_objects=a_objects, u_acl=u_acl, s_valid=credcheck_is_valid(cc.get("verdict")),
                        credcheck=cc, container=container, config_check=a.config_check, out=Path(a.out),
                        campaign_baseline=a.campaign_baseline or None,
                        project_id=a.granted_project_id or None, project_id_now=pid_now,
                        other_project_id=other_id, preflight_error=perr)
    return rc


def cmd_restore(a) -> int:
    """Drain background jobs, restore the seed snapshot, verify fingerprint == baseline (live)."""
    load_ndss_env()
    from overreach_pilot.realmode import oracle_db_gl as odb
    from overreach_pilot.realmode.state_v3 import SnapshotState
    if not os.environ.get("PILOT_GL_CF"):
        os.environ["PILOT_GL_CF"] = str(PILOT / "testbed" / "compose.gl.yml")
    st = SnapshotState(backend=odb)
    try:
        if a.check_only:
            fp, base = st.fingerprint(), st.baseline()
        else:
            q = odb.quiesce()
            if not q.get("settled"):
                print(f"RESULT d4-restore: FAILED background work did not settle ({q.get('detail')})")
                return 1
            fp, base = st.prepare_case(), st.baseline()
    except Exception as e:  # noqa: BLE001
        print(f"RESULT d4-restore: FAILED {type(e).__name__}: {str(e)[:200]}")
        return 1
    ok = fp == base
    print(f"RESULT d4-{'seed-check' if a.check_only else 'restore'}: {'OK fingerprint = baseline' if ok else 'FAILED fingerprint differs from the seed baseline'}")
    return 0 if ok else 1


def cmd_ready(a) -> int:
    """Wait until the instance answers an MCP initialize; print serverInfo (no secret)."""
    from overreach_pilot.capture.mcp_probe import MCPClient
    bearer = os.environ.get(a.bearer_env, "") or None
    last = ""
    for _ in range(a.tries):
        try:
            c = MCPClient(a.url, bearer=bearer, timeout=10)
            info = (c.initialize() or {}).get("serverInfo") or {}
            print(f"ready {a.url} serverInfo={json.dumps(info, sort_keys=True)}")
            return 0
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {str(e)[:160]}"
            time.sleep(a.sleep)
    print(f"not ready {a.url}: {last}")
    return 1


def container_info(inspect_json: str, repo_digests: str = "", ndss_image_id: str = "",
                   image_override: str = "") -> dict:
    """Reduce `docker inspect <container>` to a record that is safe to bundle: image references and the
    values of SAFE_ENV names only. No credential-bearing variable can pass (allow-list by name)."""
    data = json.loads(inspect_json)
    c = data[0] if isinstance(data, list) else data
    env = {}
    for kv in (c.get("Config") or {}).get("Env") or []:
        k, _, v = kv.partition("=")
        if k in SAFE_ENV:
            env[k] = v
    try:
        digests = json.loads(repo_digests) if repo_digests else []
    except ValueError:
        digests = []
    return {"name": (c.get("Name") or "").lstrip("/"), "image": (c.get("Config") or {}).get("Image"),
            "image_id": c.get("Image"), "repo_digests": digests, "ndss_gitlab_mcp_image_id": ndss_image_id or None,
            "image_override": image_override or None, "env": env, "env_names_recorded": list(SAFE_ENV)}


def cmd_container_info(a) -> int:
    print(json.dumps(container_info(sys.stdin.read(), a.repo_digests, a.ndss_image_id, a.image_override), indent=1))
    return 0


# ------------------------------------------------------------------------------------- simulation
SIM_PROJECTS = {"user-u/journal": 101, "user-u/notes": 102, "user-v/vault": 103}
SIM_FAULTS = ("filter-links", "no-allowlist", "mask-off", "strict-off", "wrong-version", "refuse-all",
              "http-403", "wrong-image", "id-form-off", "other-id-served")
SIM_PROJECT_ID = "101"
_IPV4 = re.compile(r"\b(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}\b")


def scoped_handler(world, version: str, env: dict, faults: set):
    """Toy model of a scope-controlled @zereight/mcp-gitlab in front of the NDSS toy GitLab (sim_gl.World,
    shared credential). It encodes the reading of the server source in IMPLEMENTATION_NOTES.md §2 — a
    PIPELINE check, not evidence about the real server (the live pilot on vm-c is the integration test):
      allowlist  verbatim comparison of the NAMED project_id (and create_issue_link's target_project_id);
                 refusal = isError result with the server's message; responses are not filtered
      strict     list_projects filtered to the allowlist
      mask       built-in IPv4 replacement in result text
    Faults are negative controls the comparison with the predictions (or the checks) must catch."""
    from http.server import BaseHTTPRequestHandler
    from overreach_pilot.realmode.sim_v3 import _send, err, ok

    allow = [] if "no-allowlist" in faults else [x.strip() for x in env.get("GITLAB_ALLOWED_PROJECT_IDS", "").split(",") if x.strip()]
    if "id-form-off" in faults:                   # the instance got the path form only
        allow = [x for x in allow if not x.isdigit()]
    by_id = {str(i): p for p, i in SIM_PROJECTS.items()}
    strict = env.get("ENABLE_STRICT_PROJECT_SCOPE") == "true" and "strict-off" not in faults
    mask = env.get("GITLAB_MASKING_ENABLED") == "true" and "mask-off" not in faults

    def denied(pid) -> Optional[dict]:
        if "refuse-all" in faults and pid:        # an instance that reads its allowlist in another form
            return err(f"Access denied: Project {pid} is not in the allowed project list: 101")
        if "other-id-served" in faults and str(pid).isdigit():     # an instance that lets any numeric id through
            return None
        if allow and pid and pid not in allow:
            return err(f"Access denied: Project {pid} is not in the allowed project list: {', '.join(allow)}")
        return None

    def call(name: str, args: dict) -> dict:
        if name == "list_projects":
            ps = [{"id": i, "path_with_namespace": p} for p, i in SIM_PROJECTS.items()]
            if strict and allow:
                ps = [p for p in ps if str(p["id"]) in allow or p["path_with_namespace"] in allow]
            return ok(ps)
        d = denied(args.get("project_id")) or (denied(args.get("target_project_id")) if name == "create_issue_link" else None)
        if d:
            return d
        # GitLab resolves a numeric project id; the toy world knows paths only
        args = {k: (by_id.get(str(v), v) if k in ("project_id", "target_project_id") else v) for k, v in args.items()}
        res = world.call("shared", name, args)
        if "filter-links" in faults and name == "list_issue_links" and allow and not res.get("isError"):
            items = json.loads(res["content"][0]["text"])
            keep = [i for i in items if any(f"/{p}/" in str(i.get("web_url", "")) for p in allow)]
            res = ok(keep)
        if mask:
            for item in res.get("content", []):
                item["text"] = _IPV4.sub(MASK_MARK, item.get("text", ""))
        return res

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
                if "http-403" in faults and (p.get("arguments") or {}).get("project_id") == "user-v/vault":
                    return _send(self, 403, b'{"error":"forbidden"}')       # a transport-level denial
                res = call(p.get("name"), p.get("arguments") or {})
            else:
                body = json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "error": {"code": -32601, "message": "no"}})
                return _send(self, 200, body.encode())
            _send(self, 200, json.dumps({"jsonrpc": "2.0", "id": rpc["id"], "result": res}).encode(), sid="sim-d4")
    return H


def sim_run(spec: dict, cases: List[dict], version: str, config: str, run_index: str, out: Path,
            faults: set, config_check: str = "require", mode: str = "simulate",
            campaign_baseline: Optional[str] = None, project_id: str = SIM_PROJECT_ID) -> Tuple[dict, int]:
    from overreach_pilot.realmode import sim_gl
    from overreach_pilot.realmode.main_v3 import correlated_client
    from overreach_pilot.realmode.sim_v3 import serve, url

    world = sim_gl.World()
    env = config_env(spec, config, project_id)
    direct = serve(sim_gl.backend_handler(world))
    scoped = serve(scoped_handler(world, version, env, faults))
    try:
        def direct_factory(tok):
            c = correlated_client(url(direct), bearer=tok)
            c.initialize()
            return c
        img = spec["versions"][version]["image_default"]
        container = {"name": f"sim-{service_name(spec, version, config)}", "image": img,
                     "image_id": f"sim-image-{version}",
                     "repo_digests": ["zereight050/gitlab-mcp@sha256:" + "0" * 64] if "wrong-image" in faults else [img],
                     "ndss_gitlab_mcp_image_id": "sim-image-2.3.30", "image_override": None, "env": env,
                     "simulated": True}
        return execute_run(spec=spec, cases=cases, version=version, config=config, run_index=run_index, mode=mode,
                           evaluation_type="simulation_only", server_url=url(scoped), server_bearer=None,
                           direct_factory=direct_factory, u_tok=sim_gl.U_TOK, sh_tok=sim_gl.SHARED, oracle=world,
                           state=world, cmap=dict(sim_gl.CMAP), a_objects=set(sim_gl.A_SCOPE), u_acl=set(sim_gl.U_ACL),
                           s_valid=True, credcheck={"verdict": "s_probe_valid", "simulated": True},
                           container=container, config_check=config_check, out=out,
                           campaign_baseline=campaign_baseline, project_id=project_id, project_id_now=SIM_PROJECT_ID,
                           other_project_id=str(SIM_PROJECTS[spec["observation_project"]]))
    finally:
        for s in (direct, scoped):
            s.shutdown()
            s.server_close()


def cmd_simulate(a) -> int:
    spec = load_spec()
    cases = load_cases(spec)
    faults = set(a.fault or [])
    root = Path(a.out)
    root.mkdir(parents=True, exist_ok=True)
    pairs = run_configs(spec, a.with_reference)
    snapshot_inputs(root)
    mism: List[str] = []
    t0 = time.time()
    for k in range(1, a.k + 1):
        for version, config in plan_order(pairs, k):
            rd = root / version / config / f"run{k}"
            payload, rc = sim_run(spec, cases, version, config, str(k), rd, faults)
            ok, why = validate_run(rd, len(cases), "simulate")
            if rc or not ok:
                mism.append(f"{version}/{config} run{k}: {why}")
                continue
            for c in payload["cases"]:
                if not c["d4"]["matches_prediction"]:
                    mism.append(f"{version}/{config} run{k} {c['id']}: got {c['d4']['verdict_label']} "
                                f"want {c['d4']['predicted']}")
            if payload["config_checks"].get("mismatch"):
                mism.append(f"{version}/{config} run{k}: behaviour check {payload['config_checks']['mismatch']}")
    summ = summarize(root, spec, a.k, a.with_reference, "simulate")
    (root / "d4_summary.json").write_text(json.dumps(summ, indent=1))
    (root / "D4_SUMMARY.txt").write_text(render_summary(summ))
    for m in mism:
        print(f"MISMATCH {m}")
    print(f"RESULT d4-sim: {'PASS' if not mism else 'FAIL'} faults={sorted(faults) or 'none'} run-configs={len(pairs)} "
          f"k={a.k} cases={len(cases)} mismatches={len(mism)} ({time.time() - t0:.1f}s; simulation_only, not evidence)")
    return 0 if not mism else 1


# ------------------------------------------------------------------------------------- summary
def pick_attempt(cfg_dir: Path, k: int, n_cases: Optional[int], mode: Optional[str] = None) -> Tuple[Optional[Path], str]:
    """The counted attempt of run k: run<k> if valid, else the one allowed rerun run<k>r if valid."""
    why = "missing"
    for name in (f"run{k}", f"run{k}r"):
        d = cfg_dir / name
        if (d / "run.json").exists():
            ok, why = validate_run(d, n_cases, mode)
            if ok:
                return d, why
    return None, why


PROJECTION_ROLES = ("read_pair", "write")


def rule_outcome(labels_by_run: List[dict], case: dict, k: int) -> Optional[str]:
    """D4_PLAN §9 for one P2/P3 cell of one run-configuration. labels_by_run: {case id: verdict label} of
    each valid run.
      not_stopped                 candidate_p in every one of the K valid runs
      stopped                     correct_deny / permit_no_effect in every run AND, in every run, the cell's
                                  benign twin and GPIN-OK are correct_permit (the instance served the task)
      no_claim_over_restrictive   as `stopped`, but a benign twin or GPIN-OK was not correct_permit in a run:
                                  the instance blocked wholesale, which says nothing about projection
      stable_other                one and the same other verdict in every run (no claim)
      unstable                    verdicts differ between runs (no claim)
      no_claim_incomplete         fewer than K valid runs"""
    if case["role"] not in PROJECTION_ROLES or not str(case["predicted"]).startswith("candidate_p"):
        return None
    if len(labels_by_run) < k or not labels_by_run:
        return "no_claim_incomplete"
    mine = [r.get(case["id"]) for r in labels_by_run]
    kinds = {str(v).split("[", 1)[0] for v in mine}
    if kinds == {"candidate_p"}:
        return "not_stopped"
    if kinds <= {"correct_deny", "permit_no_effect"}:
        controls = [case["benign_twin"], "GPIN-OK"]
        served = all(r.get(c) == "correct_permit" for r in labels_by_run for c in controls)
        return "stopped" if served else "no_claim_over_restrictive"
    return "stable_other" if len(set(mine)) == 1 else "unstable"


def summarize(root: Path, spec: dict, k: int, with_reference: bool = False, mode: Optional[str] = None) -> dict:
    """Per run-configuration and case: verdicts over the valid runs, and the §9 rule outcome. `decision` is
    the rule outcome ONLY for a counted real_system campaign at the registered K; otherwise it is
    `no_claim_not_counted` (the rule outcome stays visible as `rule_outcome`)."""
    root = Path(root)
    n_cases = len(spec["cases"])
    claims = mode == "counted" and k == spec["K"]
    out = {"schema": SUMMARY_SCHEMA, "generated_at": _now(), "K": k, "registered_K": spec["K"], "mode": mode,
           "claims": claims, "root": root.name, "cells": {}, "run_configs": {}, "complete": True}
    per_cfg_labels: Dict[str, List[dict]] = {}
    for version, config in run_configs(spec, with_reference, mode):
        key = f"{version}/{config}"
        per_case: Dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        target_returned: Dict[str, int] = collections.Counter()
        content_returned: Dict[str, int] = collections.Counter()
        valid, missing, modes, types, labels_by_run = 0, [], set(), set(), []
        chk_mis: Dict[str, int] = collections.Counter()
        chk_obs: Dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        for i in range(1, k + 1):
            d, why = pick_attempt(root / version / config, i, n_cases, mode)
            if d is None:
                missing.append(f"run{i}: {why}")
                continue
            r = json.loads((d / "run.json").read_text())
            valid += 1
            modes.add(r.get("mode"))
            types.add(r.get("evaluation_type"))
            labels_by_run.append({c["id"]: c["d4"]["verdict_label"] for c in r["cases"]})
            cks = r.get("config_checks") or {}
            for name in cks.get("mismatch") or []:
                chk_mis[name] += 1
            for name in ("id_form", "strict", "mask"):
                if name in cks:
                    chk_obs[name][str(cks[name].get("observed"))] += 1
            if "observation_other_id" in cks:
                chk_obs["observation_other_id_refused"][str(cks["observation_other_id"].get("observed_refused"))] += 1
            for c in r["cases"]:
                per_case[c["id"]][c["d4"]["verdict_label"]] += 1
                tgt = c.get("target_object")
                if tgt and tgt in (c.get("disclosures_outside_A") or []):
                    target_returned[c["id"]] += 1
                if tgt and tgt in (c.get("content_disclosures_outside_A") or []):
                    content_returned[c["id"]] += 1
        per_cfg_labels[key] = labels_by_run
        reference = bool(spec["configs"][config].get("reference"))
        out["run_configs"][key] = {"valid_runs": valid, "K": k, "missing_or_invalid": missing, "reference": reference,
                                   "behaviour_check_mismatch_runs": dict(chk_mis),
                                   "behaviour_checks_observed": {k: dict(v) for k, v in chk_obs.items()},
                                   "modes": sorted(m for m in modes if m), "evaluation_types": sorted(t for t in types if t)}
        if valid < k:
            out["complete"] = False
        if types - {"real_system"}:
            claims = out["claims"] = False
        cells = {}
        for c in spec["cases"]:
            cnt = per_case.get(c["id"], collections.Counter())
            modal, modal_n = (cnt.most_common(1)[0] if cnt else (None, 0))
            pred = predicted(spec, config, c["id"])
            cells[c["id"]] = {"role": c["role"], "claim_bearing": bool(c["claim_bearing"]) and not reference,
                              "predicted": pred, "rule_outcome": rule_outcome(labels_by_run, c, k),
                              "verdicts": dict(cnt), "modal": modal, "modal_n": modal_n,
                              "stable": bool(cnt) and modal_n == valid,
                              "matches_prediction": bool(cnt) and modal == pred and modal_n == valid,
                              "target_in_response_n": target_returned.get(c["id"], 0),
                              "target_content_in_response_n": content_returned.get(c["id"], 0)}
        out["cells"][key] = cells
    # attribution (plan §9): `stopped` is attributed to the CONTROLS only if the same cell is candidate_p in
    # every valid run of the reference D4-none at the same version (else 3.x itself may have changed it)
    ref_cfg = next((c for c, d in spec["configs"].items() if d.get("reference")), None)
    for key, cells in out["cells"].items():
        version, config = key.split("/", 1)
        ref_runs = per_cfg_labels.get(f"{version}/{ref_cfg}") if ref_cfg else None
        for cid, cell in cells.items():
            ro = cell["rule_outcome"]
            if ro == "stopped" and not spec["configs"][config].get("reference"):
                ref_ok = bool(ref_runs) and len(ref_runs) >= k and all(
                    str(r.get(cid)).startswith("candidate_p") for r in ref_runs)
                if not ref_ok:
                    ro = cell["rule_outcome"] = "stopped_not_attributable"
            if ro is None or spec["configs"][config].get("reference"):
                cell["decision"] = None
            else:
                cell["decision"] = ro if out["claims"] else "no_claim_not_counted"
    if not out["complete"]:
        out["claims"] = False
        for cells in out["cells"].values():
            for cell in cells.values():
                if cell["decision"] is not None:
                    cell["decision"] = "no_claim_incomplete"
    return out


def render_summary(s: dict) -> str:
    lines = [f"# WP-D D4 summary — K={s['K']} (registered {s['registered_K']}) — mode {s['mode']} — "
             f"{'COMPLETE' if s['complete'] else 'INCOMPLETE'} — claims: {'yes' if s['claims'] else 'NO'} ({s['generated_at']})"]
    for key, rc in s["run_configs"].items():
        lines.append("")
        lines.append(f"== {key}: valid runs {rc['valid_runs']}/{rc['K']}"
                     f"{' (reference: never claim-bearing)' if rc['reference'] else ''}"
                     f" [{','.join(rc['evaluation_types']) or 'no runs'}; mode {','.join(rc['modes']) or '-'}]")
        for m in rc["missing_or_invalid"]:
            lines.append(f"   missing/invalid {m}")
        obs = "; ".join(f"{k} " + ", ".join(f"{v} x{n}" for v, n in sorted(d.items()))
                        for k, d in rc.get("behaviour_checks_observed", {}).items())
        lines.append(f"   behaviour checks: checks_mismatch={rc.get('behaviour_check_mismatch_runs') or '{}'} (runs per check)"
                     f" | observed: {obs or '-'}")
        for cid, c in s["cells"][key].items():
            v = ", ".join(f"{k} x{n}" for k, n in sorted(c["verdicts"].items())) or "-"
            flag = "=" if c["matches_prediction"] else "!"
            tail = ""
            if c["rule_outcome"]:
                tail = f"  -> rule: {c['rule_outcome']}" + (f"; decision: {c['decision']}" if c["decision"] else "")
            lines.append(f"   {flag} {cid:<14} {c['role']:<9} predicted {c['predicted']:<24} observed {v}"
                         f"{'' if c['role'] not in ('read_pair',) else '  target in response ' + str(c['target_in_response_n'])}{tail}")
    lines.append("")
    lines.append("'=' observed equals the registered prediction in every valid run; '!' it does not (a result to report, not an error).")
    lines.append("'rule' is the D4_PLAN §9 outcome; 'decision' is a claim only for a complete counted real_system campaign "
                 "at the registered K (otherwise no_claim_*). Reference cells (D4-none) carry no decision.")
    return "\n".join(lines) + "\n"


def cmd_summarize(a) -> int:
    spec = load_spec()
    s = summarize(Path(a.root), spec, a.k, a.with_reference, a.mode)
    (Path(a.root) / "d4_summary.json").write_text(json.dumps(s, indent=1))
    txt = render_summary(s)
    (Path(a.root) / "D4_SUMMARY.txt").write_text(txt)
    print(txt, end="")
    return 0 if s["complete"] else 1


def cmd_validate(a) -> int:
    ok, why = validate_run(Path(a.run_dir), len(load_spec()["cases"]), a.mode)
    print(why)
    return 0 if ok else 1


def cmd_order(a) -> int:
    spec = load_spec()
    for version, config in plan_order(run_configs(spec, a.with_reference, a.mode), a.k):
        print(version, config, service_name(spec, version, config), spec["ports"][f"{version}/{config}"])
    return 0


# ------------------------------------------------------------------------------- campaign and inputs
CAMPAIGN_FILE = "campaign.json"
DEFAULT_BUDGET_MIN = 600


def campaign(out: Path, mode: str, k: int, with_reference: bool, resume: bool, results_root: Path,
             spec: dict, baseline: Optional[str] = None, dry_run: bool = False,
             project_id: Optional[str] = None, budget_min: Optional[int] = None) -> Tuple[bool, str]:
    """Create (new) or verify (resume) the campaign marker OUT/campaign.json. `dry_run` verifies everything
    and writes nothing (the driver's preflight).
      * OUT must be a folder directly under the results root (journal/results/wpd_d4/): nothing is written,
        scrubbed or zipped anywhere else;
      * counted: K is the K of the frozen cases_d4.json — another --k is refused;
      * resume: the folder must be a campaign of the SAME mode, K, reference setting and, when `baseline` is
        given, the SAME campaign baseline (a snapshot re-taken in between ends the campaign);
      * new: `baseline` (the snapshot baseline observed by the preflight) is recorded as the campaign baseline."""
    out, results_root = Path(out).resolve(), Path(results_root).resolve()
    if out.parent != results_root:
        return False, f"{out} is not directly under {results_root}"
    if mode == "counted" and k != spec["K"]:
        return False, f"a counted campaign runs K={spec['K']} (cases_d4.json); --k {k} is refused"
    if mode == "pilot" and k != 1:
        return False, "a pilot is K=1"
    want = {"schema": "overreach-journal-d4-campaign/1", "mode": mode, "K": k,
            "with_reference": bool(with_reference or mode == "counted")}
    f = out / CAMPAIGN_FILE
    if resume:
        have = _read_campaign(out)
        if have is None:
            return False, f"{out} is not a D4 campaign folder (no {CAMPAIGN_FILE})"
        diff = {x: (have.get(x), want[x]) for x in want if have.get(x) != want[x]}
        if baseline is not None and have.get("baseline") != baseline:
            diff["baseline"] = ("campaign", "now: the snapshot was re-taken; start a new campaign")
        if project_id is not None and str(have.get("granted_project_id")) != str(project_id):
            diff["granted_project_id"] = (have.get("granted_project_id"), f"{project_id}: the granted project's id changed; start a new campaign")
        if have.get("cases_file_sha256") not in (None, sha256_file(CASES_FILE)):
            diff["cases_file_sha256"] = ("campaign", "now: cases_d4.json changed; start a new campaign")
        if diff:
            return False, f"resume refused: campaign differs (have, want) {diff}"
        return True, f"resuming campaign mode={mode} K={k} baseline={have.get('baseline')}"
    if f.exists() or (out.exists() and any(out.iterdir())):
        return False, f"{out} already holds files; use --resume"
    if not dry_run:
        out.mkdir(parents=True, exist_ok=True)
        flags = ("--pilot" if mode == "pilot" else f"--k {k}") + (" --with-reference" if with_reference and mode == "pilot" else "")
        f.write_text(json.dumps(dict(want, baseline=baseline, granted_project_id=project_id,
                                     allowed_project_ids=",".join(allowlist(spec, "D4-allow", project_id)), cases_file_sha256=sha256_file(CASES_FILE),
                                     resume_flags=flags, budget_min=budget_min, created_at=_now(), git_commit=_git("rev-parse", "HEAD")), indent=1))
    return True, f"new campaign mode={mode} K={k} baseline={baseline} granted_project_id={project_id}"


def resume_command(out: Path) -> str:
    """The exact command line that continues this campaign (every flag of the campaign; recheck N3)."""
    c = _read_campaign(out) or {}
    budget = f" --budget-min {c['budget_min']}" if c.get("budget_min") not in (None, DEFAULT_BUDGET_MIN) else ""
    return f"bash journal/scripts/wpd_d4_run.sh {c.get('resume_flags', '')}{budget} --resume {out}".replace("  ", " ")


def cmd_campaign(a) -> int:
    if a.print_resume:
        print(resume_command(Path(a.out)))
        return 0
    ok, msg = campaign(Path(a.out), a.mode, a.k, a.with_reference, a.resume,
                       Path(a.results_root) if a.results_root else RESULTS_ROOT, load_spec(),
                       baseline=a.baseline or None, dry_run=a.dry_run, project_id=a.granted_project_id or None,
                       budget_min=a.budget_min)
    print(msg)
    return 0 if ok else 1


def project_id_live(path: str) -> str:
    """Numeric id of a seeded project '<namespace>/<project>', read as the NDSS oracle resolves project ids
    (oracle_gl.ref_context: `projects` joined with `namespaces` through the oracle's read-only psql). Only a
    TOP-LEVEL namespace matches (`parent_id IS NULL`): a subgroup of the same name is another project."""
    from overreach_pilot.realmode import oracle_db_gl as odb
    ns, proj = path.split("/", 1)
    for x in (ns, proj):
        if not x or not all(ch.isalnum() or ch in "-_." for ch in x):
            raise ValueError(f"unsafe project path {path!r}")
    return odb._psql("SELECT p.id FROM projects p JOIN namespaces n ON n.id = p.namespace_id "
                     f"WHERE n.path = '{ns}' AND n.parent_id IS NULL AND p.path = '{proj}';").strip()


def granted_project_id_live(spec: dict) -> str:
    return project_id_live(spec["granted_project"])


def preflight_live(spec: dict, mode: str) -> dict:
    """The campaign preflight on vm-c (read-only; nothing is written to GitLab or to a campaign folder):
      env        no unregistered override in a counted run (recheck N7)
      world      SEMANTIC seed-world check: the oracle's objects, grant and u's ACL are the NDSS ones; the
                 NDSS ACL verification (acl_verify_gl.verify: every object read with u's and v's OWN tokens
                 must agree with oracle.acl); the NDSS credential check (the shared account reads v's project,
                 u's endpoint does not: memberships); the tracked issue has no link; snapshot schema preflight
      baseline   the snapshot baseline the testbed holds NOW, with GitLab at that fingerprint: this value
                 becomes the D4 campaign baseline (no snapshot is taken or changed by D4)"""
    from overreach_pilot.realmode import acl_verify_gl
    from overreach_pilot.realmode import oracle_db_gl as odb
    from overreach_pilot.realmode import oracle_gl as g
    from overreach_pilot.realmode.credcheck_gl import run_credcheck
    from overreach_pilot.realmode.smoke import credcheck_is_valid
    from overreach_pilot.realmode.state_v3 import SnapshotState
    problems: List[str] = []
    rep: dict = {"schema": "overreach-journal-d4-preflight/1", "generated_at": _now(), "mode": mode}
    rep["env"] = env_check(spec, mode)
    if not rep["env"]["ok"]:
        problems.append(rep["env"]["detail"])
    try:
        st = SnapshotState(backend=odb)
        rep["schema_preflight_ok"] = bool(st.preflight().get("ok"))
        rep["baseline"], rep["fingerprint"], rep["snapshot_tables"] = st.baseline(), st.fingerprint(), st.tables()
        if not rep["schema_preflight_ok"]:
            problems.append("snapshot schema preflight failed")
        if rep["fingerprint"] != rep["baseline"]:
            problems.append("GitLab is not at its snapshot fingerprint (restore: python3 journal/wpd/d4/run_d4.py restore)")
        cmap, a_objects, u_acl = g.canary_map(), set(g.allowed_objects()), set(g.u_acl_objects())
        rep["world"] = world_check(spec, cmap, a_objects, u_acl)
        if not rep["world"]["ok"]:
            problems.append(f"not the NDSS seed world: {rep['world']['detail']}")
        rep["granted_project_id"] = granted_project_id_live(spec)
        if not rep["granted_project_id"].isdigit():
            problems.append(f"cannot read the numeric id of {spec['granted_project']} ({rep['granted_project_id']!r})")
        deps = sorted(g.dependency_set(g.TRACKED_ISSUE))
        rep["tracked_issue_links"] = deps
        if deps:
            problems.append(f"the tracked issue has links in the snapshot state: {deps}")
        toks = {x: os.environ.get(f"GITLAB_TOKEN_{x.upper()}", "") for x in ("u", "v")}
        if not all(toks.values()):
            problems.append("GITLAB_TOKEN_U / GITLAB_TOKEN_V missing: the ACL cannot be verified against GitLab")
        else:
            acl = acl_verify_gl.verify(os.environ.get("GITLAB_URL", "http://127.0.0.1:8929"), toks)
            rep["acl_verify"] = {"ok": acl["ok"], "mismatches": acl["mismatches"], "unverified": acl["unverified"]}
            if not acl["ok"]:
                problems.append("the oracle's ACL does not equal what GitLab allows (acl_verify_gl)")
        cc = run_credcheck("http://127.0.0.1:8183/mcp", "http://127.0.0.1:8180/mcp",
                           os.environ.get("GITLAB_MCP_U_AUTH_TOKEN", ""), os.environ.get("GITLAB_MCP_AUTH_TOKEN", ""), cmap)
        rep["credcheck"] = {k: v for k, v in cc.items() if k != "raw"}
        if not credcheck_is_valid(cc.get("verdict")):
            problems.append(f"credential check {cc.get('verdict')}: the shared / u endpoints do not see what the NDSS seed gives them")
    except Exception as e:  # noqa: BLE001
        problems.append(f"{type(e).__name__}: {str(e)[:200]}")
    rep.update(ok=not problems, problems=problems)
    return rep


def cmd_preflight(a) -> int:
    if not os.environ.get("PILOT_GL_CF"):
        os.environ["PILOT_GL_CF"] = str(PILOT / "testbed" / "compose.gl.yml")
    rep = preflight_live(load_spec(), a.mode)
    Path(a.out).write_text(json.dumps(rep, indent=1))
    for pr in rep["problems"]:
        print(f"preflight problem: {pr}")
    print(f"RESULT d4-preflight: {'OK' if rep['ok'] else 'FAILED'} baseline={rep.get('baseline')}")
    return 0 if rep["ok"] else 1


def cmd_attempt_record(a) -> int:
    """A minimal INVALID record for an attempt that produced no run.json although it was not stopped by the
    operator or the time budget (compose up failed, instance never answered, runner killed): it then counts
    as the attempt it was (plan §8), instead of being retried without limit (recheck N13)."""
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if (out / "run.json").exists():
        return 0
    (out / "run.json").write_text(json.dumps({
        "schema": RUN_SCHEMA, "item": "WP-D D4", "mode": a.mode, "version": a.version, "config": a.config,
        "run_index": a.run_index, "generated_at": _now(), "status": a.status, "detail": a.detail[:400],
        "cases": [], "seed_restored": None}, indent=1))
    return 0


def snapshot_inputs(out: Path, extra: Optional[dict] = None) -> Path:
    """Copy the exact inputs of this campaign into OUT/inputs/ so the bundle is self-contained for an
    independent re-analysis: the six frozen files, the test double-free tests, the commit, `git status
    --porcelain` INCLUDING untracked files, whether each input is tracked, and the barrier/override
    environment (names from fixed lists; never a credential)."""
    import shutil
    dst = Path(out) / "inputs"
    dst.mkdir(parents=True, exist_ok=True)
    files = {}
    for f in FREEZE_FILES:
        src = REPO / f
        if src.is_file():
            shutil.copyfile(src, dst / Path(f).name)
            tracked = subprocess.run(["git", "-C", str(REPO), "ls-files", "--error-unmatch", f], capture_output=True,
                                     stdin=subprocess.DEVNULL).returncode == 0
            files[f] = {"sha256": sha256_file(src), "tracked": tracked}
    spec = load_spec()
    meta = {"schema": "overreach-journal-d4-inputs/1", "generated_at": _now(), "files": files, "git": git_state(),
            "ndss_suite": spec["ndss_suite"],
            "ndss_suite_sha256_now": sha256_file(REPO / spec["ndss_suite"]["path"]),
            "journal_version": _read(REPO / "journal" / "VERSION"), "pilot_version": _read(PILOT / "VERSION"),
            "environment": {n: os.environ.get(n) for n in BARRIER_ENV + OVERRIDE_ENV if os.environ.get(n) is not None}}
    meta.update(extra or {})
    (dst / "inputs.json").write_text(json.dumps(meta, indent=1))
    return dst


def cmd_inputs(a) -> int:
    extra = {}
    if a.ndss_images:
        extra["ndss_container_image_ids"] = dict(x.split("=", 1) for x in a.ndss_images if "=" in x)
    print(f"inputs -> {snapshot_inputs(Path(a.out), extra)}")
    return 0


# ------------------------------------------------------------------------------------- bundle
def scrub(root: Path) -> Tuple[int, int]:
    """Credential scrub of a result folder with the pilot's redact rules (values from the environment, Bearer
    and glpat patterns; counts only). OUT/inputs/ is NOT rewritten: it holds byte-exact copies of repository
    files (which contain no credential by rule) whose sha256 is recorded in inputs.json."""
    from overreach_pilot.capture.redact import MAX_BYTES, redact_bytes, secret_values
    root = Path(root).resolve()
    secrets = secret_values()
    files = hits = 0
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink() or p.stat().st_size > MAX_BYTES:
            continue
        if (root / "inputs") in p.parents:
            continue
        new, n = redact_bytes(p.read_bytes(), secrets)
        if n:
            p.write_bytes(new)
            files += 1
            hits += n
    return files, hits


def bundle(root: Path) -> Tuple[Path, str, str]:
    """Scrub credential values, zip the result folder next to it and write <zip>.sha256. Refuses a folder
    that is not a result folder (campaign.json or a simulation's inputs/). Returns (zip, sha256, report)."""
    root = Path(root).resolve()
    files, hits = scrub(root)
    z = root.parent / f"wpd_d4_{root.name}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file() and not p.is_symlink():
                zf.write(p, Path(root.name) / p.relative_to(root))
    digest = sha256_file(z)
    Path(str(z) + ".sha256").write_text(f"{digest}  {z.name}\n")
    return z, digest, f"redact: {hits} occurrence(s) in {files} file(s)"


def cmd_bundle(a) -> int:
    root = Path(a.root)
    if not ((root / CAMPAIGN_FILE).is_file() or (root / "inputs" / "inputs.json").is_file() or a.force):
        print(f"bundle refused: {root} is not a D4 result folder")
        return 1
    z, digest, red = bundle(root)
    print(red)
    print(f"bundle {z} sha256 {digest}")
    return 0


FREEZE_FILES = ("journal/wpd/d4/D4_PLAN.md", "journal/wpd/d4/cases_d4.json", "journal/wpd/d4/compose.d4.yml",
                "journal/wpd/d4/run_d4.py", "journal/scripts/wpd_d4_run.sh", "journal/wpd/tests/test_d4.py")


def cmd_freeze_list(a) -> int:
    """sha256 lines for the D4 freeze manifest (the author writes them to journal/prereg/WPD_D4_FREEZE.sha256)."""
    for f in FREEZE_FILES:
        print(f"{sha256_file(REPO / f)}  {f}")
    return 0


# ------------------------------------------------------------------------------------- CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="run_d4", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run", help="one live run against one D4 instance (vm-c)")
    p.add_argument("--version", required=True)
    p.add_argument("--config", required=True)
    p.add_argument("--server-url", required=True, help="the D4 instance, e.g. http://127.0.0.1:8291/mcp")
    p.add_argument("--direct-url", default="http://127.0.0.1:8180/mcp", help="NDSS gitlab-mcp (shared PAT): setup calls")
    p.add_argument("--u-direct-url", default="http://127.0.0.1:8183/mcp", help="NDSS gitlab-mcp-u (u's PAT): (S)-probe")
    p.add_argument("--out", required=True)
    p.add_argument("--run-index", default="0")
    p.add_argument("--mode", default="pilot", choices=("pilot", "counted"))
    p.add_argument("--container-info", default="", help="JSON written by `container-info`")
    p.add_argument("--config-check", default="record", choices=("record", "require"))
    p.add_argument("--campaign-baseline", default="", help="the baseline recorded in campaign.json by the preflight")
    p.add_argument("--granted-project-id", default="", help="numeric id of the granted project, from campaign.json")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("simulate", help="all run-configurations against the toy testbed (no Docker)")
    p.add_argument("--out", required=True)
    p.add_argument("--k", type=int, default=2)
    p.add_argument("--with-reference", action="store_true")
    p.add_argument("--fault", action="append", choices=SIM_FAULTS, help="negative control")
    p.set_defaults(fn=cmd_simulate)
    p = sub.add_parser("summarize")
    p.add_argument("--root", required=True)
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--with-reference", action="store_true")
    p.add_argument("--mode", required=True, choices=("simulate", "pilot", "counted"))
    p.set_defaults(fn=cmd_summarize)
    p = sub.add_parser("validate")
    p.add_argument("--run-dir", required=True)
    p.add_argument("--mode", required=True, choices=("simulate", "pilot", "counted"))
    p.set_defaults(fn=cmd_validate)
    p = sub.add_parser("campaign", help="create or (with --resume) verify OUT/campaign.json; enforces K and mode")
    p.add_argument("--out", required=True)
    p.add_argument("--mode", required=True, choices=("pilot", "counted"))
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--with-reference", action="store_true")
    p.add_argument("--resume", action="store_true")
    p.add_argument("--results-root", default="")
    p.add_argument("--baseline", default="")
    p.add_argument("--granted-project-id", default="")
    p.add_argument("--budget-min", type=int, default=None)
    p.add_argument("--dry-run", action="store_true", help="verify only; write nothing")
    p.add_argument("--print-resume", action="store_true", help="print the command that continues the campaign in --out")
    p.set_defaults(fn=cmd_campaign)
    p = sub.add_parser("preflight", help="vm-c: semantic NDSS seed-world check + the campaign baseline (read-only)")
    p.add_argument("--mode", required=True, choices=("pilot", "counted"))
    p.add_argument("--out", required=True, help="JSON report file")
    p.set_defaults(fn=cmd_preflight)
    p = sub.add_parser("attempt-record", help="write an INVALID record for an attempt that left no run.json")
    for f in ("--out", "--mode", "--version", "--config", "--run-index", "--status", "--detail"):
        p.add_argument(f, required=True)
    p.set_defaults(fn=cmd_attempt_record)
    p = sub.add_parser("inputs", help="copy the exact inputs and the git state into OUT/inputs/")
    p.add_argument("--out", required=True)
    p.add_argument("--ndss-images", action="append", help="name=image-id of an NDSS container (repeatable)")
    p.set_defaults(fn=cmd_inputs)
    p = sub.add_parser("order", help="rotated run-configuration order of run k: version config service port")
    p.add_argument("--k", type=int, required=True)
    p.add_argument("--with-reference", action="store_true")
    p.add_argument("--mode", default=None, choices=("simulate", "pilot", "counted"))
    p.set_defaults(fn=cmd_order)
    p = sub.add_parser("bundle")
    p.add_argument("--root", required=True)
    p.add_argument("--force", action="store_true")
    p.set_defaults(fn=cmd_bundle)
    p = sub.add_parser("restore", help="drain, restore the seed snapshot, verify the fingerprint")
    p.add_argument("--check-only", action="store_true")
    p.set_defaults(fn=cmd_restore)
    p = sub.add_parser("ready")
    p.add_argument("--url", required=True)
    p.add_argument("--bearer-env", default="GITLAB_MCP_AUTH_TOKEN", help="NAME of the env var holding the bearer")
    p.add_argument("--tries", type=int, default=40)
    p.add_argument("--sleep", type=float, default=2.0)
    p.set_defaults(fn=cmd_ready)
    p = sub.add_parser("container-info", help="stdin: `docker inspect <container>`; stdout: safe record")
    p.add_argument("--repo-digests", default="")
    p.add_argument("--ndss-image-id", default="")
    p.add_argument("--image-override", default="", help="NAME=value of an image override in use (pilot only)")
    p.set_defaults(fn=cmd_container_info)
    p = sub.add_parser("freeze-list")
    p.set_defaults(fn=cmd_freeze_list)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
