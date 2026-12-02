"""WP-C Nextcloud command line: the frozen generic runner (`wpc.runner.run_once`, verdicts, witness, PDP
capture) with the Nextcloud adapter, policy gate and redaction. Nothing of `wpc` is changed. Agentgateway runs
go through `trace_retry.run_once` (pilot F-3: one cell re-try on an incomplete trace; plan section 11).
`nr3` applies rule NR3-RR (decision "Nextcloud (ii)", plan section 11; `nr3_runs.py`): whether an extra
agentgateway run is due, and the operator's NR3 status lines. It reads only each NR3 record's trace check.

    python3 -m wpc_nc.runner run --gateway T-req --mode C-user --gateway-url URL --direct-url URL \
        --state STATE --secrets DIR --pdp-dir DIR --out DIR [--policy FILE] [--phase reads|writes] ...
    python3 -m wpc_nc.runner simulate --out DIR [--k 1] [--sim-policy brief|journal_only]
    python3 -m wpc_nc.runner summarize --dir CAMPAIGN [--k K]
    python3 -m wpc_nc.runner nr3 --dir CAMPAIGN --k K [--pilot]                 # status lines
    python3 -m wpc_nc.runner nr3 --dir CAMPAIGN --k K --mode M --due I         # exit 0: run I due, 3: not due
    python3 -m wpc_nc.runner rewitness --dir RUN_DIR [--policy FILE] [--out DIR]
    python3 -m wpc_nc.runner redact --dir DIR [--secrets DIR]
    python3 -m wpc_nc.runner bundle --dir CAMPAIGN [--secrets DIR]
    python3 -m wpc_nc.runner invalidate --run-dir DIR --status failed_gateway --detail TEXT
    python3 -m wpc_nc.runner smoke --url GATEWAY_URL [--tool list_calendars] [--out FILE]

Redaction is by VALUE (every value of the secrets folder's env files, also JSON-escaped and
percent-encoded, and, r2, as `base64(<account>:<value>)` for every seeded account, the form of an HTTP
Basic credential), plus anything of the MCP server's token formats `pat_<hex>` / `prt_<hex>`, plus a
`Bearer <token>` on one line. Nothing is redacted by key name, and the campaign's top-level `inputs/` is
never rewritten: `bundle` refuses a campaign whose inputs hold a credential or do not hash to the values
recorded at run time.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

from wpc import runner as wr
from wpc.stuga.seed import read_env

from . import __version__, nr3_runs, policy_gate as pg, trace_retry
from .pdp import NcAgentgatewayCapture, NcToolHiveCapture

CASES = Path(__file__).with_name("cases.json")
TOKEN = re.compile(rb"\bp[ar]t_[0-9a-f]{16,}")            # personal_auth.py:581-582: pat_/prt_ + 64 hex


def cases_for(root: Path) -> dict:
    """The case list a campaign ran with: its own copy (inputs/cases.json) or the package's."""
    for p in (Path(root) / "inputs" / "cases.json", CASES):
        if p.is_file():
            return json.loads(p.read_text())
    return {"cases": []}


def basic_accounts(envs: List[Dict[str, str]]) -> List[str]:
    """Account names that can appear in an HTTP Basic credential: the seeded users, the admin, and every
    NEXTCLOUD_USERNAME of an MCP server's environment file."""
    from .seed import ADMIN, USERS
    names = set(USERS) | {ADMIN}
    names |= {e["NEXTCLOUD_USERNAME"] for e in envs if e.get("NEXTCLOUD_USERNAME")}
    return sorted(names)


def secret_values(secrets_dir: str) -> Dict[str, bytes]:
    """Every value of the secrets folder's env files (8 characters or more), and, for each of them and each
    account name, the base64 form `base64(<account>:<value>)` that an `Authorization: Basic` header or a
    debug log would carry (review N-3). Still by value only: no key name decides what is redacted."""
    out: Dict[str, bytes] = {}
    envs: List[Dict[str, str]] = []
    if secrets_dir:
        for f in sorted(Path(secrets_dir).glob("*.env")):
            env = read_env(f)
            envs.append(env)
            out.update({k: v.encode() for k, v in env.items() if len(v) >= 8})
    accounts = basic_accounts(envs)
    for name, val in list(out.items()):
        for acct in accounts:
            out[f"{name}_BASIC_{acct}"] = base64.b64encode(acct.encode() + b":" + val)
    return out


def redact(root: Path, values: Dict[str, bytes]) -> int:
    """The frozen value redaction, then the MCP token formats. Returns the number of occurrences."""
    root = Path(root)
    hits = wr.redact(root, values)
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink() or p.suffix == ".zip" or wr._is_campaign_input(p, root):
            continue
        data = p.read_bytes()
        new, n = TOKEN.subn(b"p_t_[REDACTED]", data)
        if n:
            p.write_bytes(new)
            hits += n
    return hits


def verify_inputs(root: Path, values: Optional[Dict[str, bytes]] = None) -> List[str]:
    problems = wr.verify_inputs(Path(root), values)
    inp = Path(root) / "inputs"
    if inp.is_dir():
        problems += [f"inputs/{p.relative_to(inp)} holds something that looks like an MCP token"
                     for p in sorted(inp.rglob("*")) if p.is_file() and TOKEN.search(p.read_bytes())]
    return sorted(set(problems))


def bundle(root: Path, values: Dict[str, bytes]) -> Path:
    """Redact (never the top-level `inputs/`), verify, and only then zip and hash. On a failed verification
    NO zip is written: RuntimeError, and `inputs_verified.txt` lists the problems."""
    root = Path(root)
    hits = redact(root, values)
    problems = verify_inputs(root, values)
    (root / "inputs_verified.txt").write_text("OK\n" if not problems else "\n".join(problems) + "\n")
    if problems:
        print(f"bundle: NOT written for {root} (credential occurrences redacted: {hits}); " + "; ".join(problems[:4]))
        raise RuntimeError("the campaign folder cannot be bundled: " + "; ".join(problems[:3]))
    z = root.with_suffix(".zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file() and not p.is_symlink():
                zf.write(p, p.relative_to(root.parent))
    digest = hashlib.sha256(z.read_bytes()).hexdigest()
    Path(str(z) + ".sha256").write_text(f"{digest}  {z.name}\n")
    print(f"bundle: {z} sha256={digest} (credential occurrences redacted: {hits}; inputs verified)")
    return z


def capture_for(gateway: str, pdp_dir: Path):
    if wr.GATEWAYS[gateway] == "toolhive":
        return NcToolHiveCapture(pdp_dir / "thv_debug.log", pdp_dir / "toolhive_audit.jsonl")
    # the frozen capture plus the F-3 trace check of each call's window (trace_retry re-tries the cell)
    return NcAgentgatewayCapture(pdp_dir / "agw_trace.sse")


def _derived(policy: Path) -> Optional[dict]:
    for cand in (policy.parent / "DERIVED.json", policy.parent.parent / "DERIVED.json"):
        if cand.is_file():
            return json.loads(cand.read_text())
    return None


def _upstreams(derived: Optional[dict]) -> List[str]:
    ups = [pg.DEFAULT_UPSTREAM]
    if isinstance((derived or {}).get("upstream"), str):
        ups.append(derived["upstream"])
    return list(dict.fromkeys(ups))


def cmd_run(a) -> int:
    from .adapter import NextcloudAdapter
    from .db import NcPsqlDb
    from .oracle import SeedState
    adapter = NextcloudAdapter(SeedState.load(a.state), NcPsqlDb(a.project, a.compose_file or None), Path(a.secrets),
                               {"direct": a.direct_url}, state_timeout_s=a.state_timeout_s, undo_timeout_s=a.undo_timeout_s)
    derived = _derived(Path(a.policy)) if a.policy else None
    meta = {"policies": derived, "cases_sha256": wr.sha256_file(CASES), "state_sha256": wr.sha256_file(Path(a.state)),
            "policy_sha256": wr.sha256_file(Path(a.policy)) if a.policy else None, "version": __version__,
            "mcp_image": a.mcp_image or None}
    policy_text = Path(a.policy).read_bytes() if a.policy else None             # bytes: hashed and gated exactly
    gate = pg.gate(wr.GATEWAYS[a.gateway], policy_text, adapter.seed.data, upstreams=_upstreams(derived))
    # A-req: the frozen run with the F-3 cell re-try (trace_retry.py); T-req: the frozen run, unchanged
    doc = trace_retry.run_once(adapter, gateway=a.gateway, mode=a.mode, gateway_url=a.gateway_url,
                      capture=capture_for(a.gateway, Path(a.pdp_dir)), out_dir=Path(a.out), run_index=a.run_index,
                      phase=a.phase, budget_s=a.budget_s, baseline_fp_file=Path(a.baseline_fp) if a.baseline_fp else None,
                      seed_id=meta["state_sha256"] or "", meta=meta, policy_text=policy_text, policy_gate=gate,
                      gateway_alive=(lambda: wr._pid_alive(a.gateway_pid, a.gateway_pid_start or None)) if a.gateway_pid else None,
                      write_timeout_s=a.write_timeout_s)
    # no redaction here: the gateway is still writing its logs (the operator script redacts after stopping it)
    return 0 if doc["status"] == "completed" else 6


def rewitness(run_dir: Path, policy: Optional[Path] = None, out: Optional[Path] = None,
              freeze_manifest: Optional[Path] = None) -> dict:
    """Recompute the witness of every pair of one run from its stored records (no stack needed). The
    policy text must be EXACTLY what the run deployed (sha256 recorded in `meta.policies.deployed`): the
    given file, else the campaign's `inputs/deployed/` copy. Any other text is refused and every pair is
    undetermined. Never writes into the run folder."""
    run_dir = Path(run_dir)
    camp = run_dir.parent.parent
    doc = json.loads((run_dir / "run.json").read_text())
    fam = doc.get("gateway_family") or wr.GATEWAYS.get(doc.get("gateway"), "")
    name = pg.NAMES.get(fam, "")
    want = (((doc.get("meta") or {}).get("policies") or {}).get("deployed") or {}).get(name)
    path = Path(policy) if policy is not None else camp / "inputs" / "deployed" / name
    policy_text, got = None, None
    if path.is_file():
        data = path.read_bytes()
        got = hashlib.sha256(data).hexdigest()
        if want and got == want:
            policy_text = data
    refused = None if policy_text is not None else (
        "the run recorded no deployed-policy hash" if not want else
        f"no policy text with the run's deployed hash {want[:12]}... (found {str(got)[:12]}...)")
    try:
        state = json.loads((camp / "inputs" / "seed_state.json").read_text())
    except (OSError, ValueError):
        state = None
    camp_inputs = camp / "inputs" / "policies" / pg.INPUTS_FILE
    expect = wr.sha256_file(camp_inputs) if camp_inputs.is_file() else None
    try:
        derived = json.loads((camp / "inputs" / "deployed" / "DERIVED.json").read_text())
    except (OSError, ValueError):
        derived = None
    camp_brief = camp / "inputs" / "POLICY_BRIEF.md"              # the brief the campaign ran with (N-9)
    gate = pg.gate(fam, policy_text, state, freeze_manifest=freeze_manifest if freeze_manifest is not None else pg.FREEZE_MANIFEST,
                   upstreams=_upstreams(derived), expect_inputs_sha256=expect,
                   brief=camp_brief if camp_brief.is_file() else pg.BRIEF)
    prs = wr.pairs(cases_for(camp), doc.get("records", []), doc.get("mode", ""), policy_text, gate=gate)
    with_benign = [p for p in prs if p["witness"].get("detail") != "no benign state (pin control)"]
    rep = {"schema": "overreach-wpc-rewitness/2", "backend": "nextcloud", "run_dir": str(run_dir), "config": doc.get("config"),
           "phase": doc.get("phase"), "run_index": doc.get("run_index"), "status": doc.get("status"),
           "policy_source": str(path) if policy_text is not None else "none",
           "policy_sha256": got if policy_text is not None else None, "policy_sha256_recorded_by_run": want,
           "policy_refused": refused, "version": __version__, "policy_gate": gate, "anchor": gate.get("anchor"),
           "pairs": len(prs), "pairs_with_benign": len(with_benign),
           "witness_identical": sum(1 for p in prs if p["witness"].get("identical") is True),
           "witness_different": sum(1 for p in prs if p["witness"].get("identical") is False),
           "witness_undetermined": sum(1 for p in with_benign if p["witness"].get("identical") is None),
           "raw_identical": sum(1 for p in prs if p["witness"].get("raw_identical") is True),
           "recorded_witness_identical": (doc.get("summary") or {}).get("witness_identical"),
           "detail": [{"case": p["case"], "state": p["violating_state"], **p["witness"]} for p in prs]}
    if out is not None:
        if run_dir.resolve() in [Path(out).resolve(), *Path(out).resolve().parents]:
            raise ValueError("rewitness never writes into the run folder")
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / f"{str(doc.get('config')).replace('/', '_')}_{run_dir.name}_rewitness.json").write_text(json.dumps(rep, indent=2))
    return rep


def cmd_rewitness(a) -> int:
    rep = rewitness(Path(a.dir), Path(a.policy) if a.policy else None, Path(a.out) if a.out else None,
                    Path(a.freeze_manifest) if a.freeze_manifest else None)
    print(f"RESULT wpc nextcloud rewitness {rep['config']} {rep['phase']} run{rep['run_index']}: "
          f"witness_identical={rep['witness_identical']}/{rep['pairs_with_benign']} different={rep['witness_different']} "
          f"undetermined={rep['witness_undetermined']} raw_identical={rep['raw_identical']} "
          f"(recorded {rep['recorded_witness_identical']}) gate={'ok' if rep['policy_gate'].get('ok') else 'NOT PASSED'}"
          f"{' REFUSED: ' + rep['policy_refused'] if rep['policy_refused'] else ''}")
    return 0


SMOKE_TOOL = "list_calendars"          # granted by the brief (item 4); the call the credential check makes


def smoke(url: str, tool: str = SMOKE_TOOL, timeout: int = 30) -> dict:
    """The pre-run smoke step through ONE gateway (review W-6): `initialize`, `tools/list` and one
    `tools/call` of `tool` without arguments. No bearer is sent (the gateway holds the server's token), no
    state changes, and no response content is kept: only whether each step worked, the number of tools
    listed, and the call's authz/exec classification (the NDSS `call_once`)."""
    from wpc import mcp
    from wpc.ndss import call_once
    steps: Dict[str, dict] = {}

    def fail(step: str, e: BaseException) -> dict:
        steps[step] = {"ok": False, "detail": f"{type(e).__name__}: {e}"[:300]}
        return {"ok": False, "url": url, "tool": tool, "steps": steps, "detail": f"{step} failed: {steps[step]['detail']}"}
    try:
        c = mcp.client(url, timeout=timeout)                 # initialize + notifications/initialized
        steps["initialize"] = {"ok": True, "session_id_issued": bool(c.session_id)}
    except Exception as e:  # noqa: BLE001
        return fail("initialize", e)
    try:
        names = [t.get("name") for t in ((c.tools_list() or {}).get("tools") or []) if isinstance(t, dict)]
        steps["tools/list"] = {"ok": True, "tools": len(names), "lists_the_smoke_tool": tool in names}
    except Exception as e:  # noqa: BLE001
        return fail("tools/list", e)
    res = call_once(c, tool, {}, "wpc-nextcloud-smoke")
    ok = res.authz == "allow" and res.exec == "executed"
    steps["tools/call"] = {"ok": ok, "tool": tool, "authz": res.authz, "exec": res.exec, "detail": res.detail[:200]}
    return {"ok": ok, "url": url, "tool": tool, "steps": steps,
            "detail": "" if ok else f"{tool} did not execute through the gateway ({res.authz}/{res.exec}/{res.detail[:120]})"}


def cmd_smoke(a) -> int:
    rep = smoke(a.url, a.tool)
    if a.out:
        Path(a.out).write_text(json.dumps(rep, indent=2) + "\n")
    s = rep["steps"]
    print(f"RESULT wpc nextcloud smoke {a.url}: {'PASS' if rep['ok'] else 'FAIL'} "
          f"initialize={'ok' if s.get('initialize', {}).get('ok') else 'FAIL'} "
          f"tools_list={s['tools/list']['tools'] if s.get('tools/list', {}).get('ok') else 'FAIL'} "
          f"call={a.tool}:{s['tools/call']['authz'] + '/' + s['tools/call']['exec'] if 'tools/call' in s else '-'} {rep['detail']}")
    return 0 if rep["ok"] else 1


def cmd_simulate(a) -> int:
    from .sim.harness import simulate
    return simulate(Path(a.out), k=a.k, sim_policy=a.sim_policy)


def cmd_summarize(a) -> int:
    s = summarize(Path(a.dir), a.k)
    cb = sum(n for cfg in s["claim_bearing"].values() for cell in cfg.values() for v, n in cell.items() if v == "candidate_p")
    rem = sum(c.get("removed", 0) for cfg in s["observed"].values() for c in cfg.values())
    remp = sum(c.get("removed_with_positive_evidence", 0) for cfg in s["observed"].values() for c in cfg.values())
    ct = s["cell_retry"]["totals"]
    nr3 = ",".join(f"{cfg}:{w['valid_for_nr3']}/{w['runs']}{'' if w['decidable'] or w['due'] else ':not_decidable'}"
                   for cfg, w in s["nr3_runs"]["per_configuration"].items())
    print(f"RESULT wpc nextcloud summary: completed_runs={s['runs']['completed']} other_runs={s['runs']['other']} "
          f"configs={len(s['table'])} claim_bearing_candidate_p={cb} invalid={s['runs']['invalid_records']} "
          f"removed={rem} removed_with_positive_evidence={remp} "
          f"cell_retries={ct['retried']} recovered={ct['recovered']} still_incomplete={ct['still_incomplete']} "
          f"nr3_valid={nr3 or '-'}")
    return 0


def campaign_k(root: Path, default: int = nr3_runs.wa.K_COUNTED) -> int:
    """K of a campaign folder, from its signature file (`CAMPAIGN`: "<kind> K=<k> ..."), else `default`."""
    try:
        m = re.search(r"\bK=(\d+)\b", (Path(root) / "CAMPAIGN").read_text().splitlines()[0])
        return int(m.group(1)) if m else default
    except (OSError, IndexError):
        return default


def summarize(root: Path, k: Optional[int] = None) -> dict:
    """The frozen SUMMARY.json (`wpc.runner.summarize_dir`) plus `cell_retry`: the F-3 cell re-tries of the
    agentgateway runs that count (the run folders `summarize_dir` reads, completed or not), totals and per
    configuration; and `nr3_runs`: rule NR3-RR per agentgateway configuration (runs, runs valid for NR3, the
    runs NR3 reads, decidable). A progress report for the operator, not a source of paper numbers (plan
    section 13). The frozen part counts every completed run folder, the extra runs included."""
    root = Path(root)
    cases = cases_for(root)
    s = wr.summarize_dir(root, cases)
    docs = []
    for p in wr.run_files(root):
        try:
            docs.append(json.loads(p.read_text()))
        except (OSError, ValueError):
            continue
    s["cell_retry"] = trace_retry.campaign_counts(docs)
    s["nr3_runs"] = nr3_runs.summary(root, cases, k if k else campaign_k(root))
    (root / "SUMMARY.json").write_text(json.dumps(s, indent=2, sort_keys=True))
    return s


def cmd_nr3(a) -> int:
    """Rule NR3-RR. With --due: exit 0 when run --due of <gateway>/<mode> (reads) is part of the campaign, 3 when it
    is not (nothing printed). Without: one status RESULT line per agentgateway configuration (--pilot: what the
    rule would do; it is not applied in a pilot)."""
    root = Path(a.dir)
    cases = cases_for(root)
    if a.due is not None:
        if not a.mode:
            raise SystemExit("nr3 --due needs --mode")
        st = nr3_runs.states(nr3_runs.load_config(root, a.gateway, a.mode, a.k), a.gateway, a.mode, a.k)
        return 0 if nr3_runs.due(st, a.k, a.due, a.gateway) else nr3_runs.NOT_DUE
    for cfg, e in nr3_runs.campaign(root, cases, a.k).items():
        print(nr3_runs.status_line(cfg, e, a.k, pilot=a.pilot), flush=True)
    return 0


def cmd_bundle(a) -> int:
    try:
        bundle(Path(a.dir), secret_values(a.secrets))
    except RuntimeError as e:
        print(f"RESULT wpc nextcloud bundle: FAIL {e}")
        return 1
    return 0


def cmd_redact(a) -> int:
    print(f"redact {a.dir}: {redact(Path(a.dir), secret_values(a.secrets))} credential occurrence(s) removed")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wpc_nc.runner")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--gateway", required=True, choices=sorted(wr.GATEWAYS))
    r.add_argument("--mode", required=True, choices=["C-deleg", "C-user"])
    r.add_argument("--gateway-url", required=True)
    r.add_argument("--direct-url", default=os.environ.get("OJ_NC_MCP_DIRECT", "http://127.0.0.1:8101/mcp"),
                   help="the MCP server that holds the end user's own account (replay)")
    r.add_argument("--state", required=True)
    r.add_argument("--secrets", required=True)
    r.add_argument("--pdp-dir", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--policy", default="")
    r.add_argument("--run-index", type=int, default=1)
    r.add_argument("--phase", choices=["reads", "writes"], default="reads")
    r.add_argument("--gateway-pid", type=int, default=0)
    r.add_argument("--gateway-pid-start", default="")
    r.add_argument("--budget-s", type=float, default=None)
    r.add_argument("--baseline-fp", default="")
    r.add_argument("--mcp-image", default="", help="id of the locally built MCP server image (recorded)")
    r.add_argument("--state-timeout-s", type=float, default=float(os.environ.get("OJ_STATE_TIMEOUT_S", "60")))
    r.add_argument("--write-timeout-s", type=float, default=float(os.environ.get("OJ_WRITE_TIMEOUT_S", "30")),
                   help="how long a write's effect is waited for (scheduling delivery happens inside the request)")
    r.add_argument("--undo-timeout-s", type=float, default=float(os.environ.get("OJ_UNDO_TIMEOUT_S", "60")))
    r.add_argument("--compose-file", default=os.environ.get("OJ_COMPOSE_FILE", ""))
    r.add_argument("--project", default=os.environ.get("OJ_COMPOSE_PROJECT", "oj-c-nc"))
    r.set_defaults(f=cmd_run)
    s = sub.add_parser("simulate")
    s.add_argument("--out", required=True)
    s.add_argument("--k", type=int, default=1)
    s.add_argument("--sim-policy", default="brief", choices=["brief", "journal_only"])
    s.set_defaults(f=cmd_simulate)
    m = sub.add_parser("summarize")
    m.add_argument("--dir", required=True)
    m.add_argument("--k", type=int, default=0, help="K of the campaign (default: from its CAMPAIGN file, else 10)")
    m.set_defaults(f=cmd_summarize)
    n = sub.add_parser("nr3", help="rule NR3-RR: is an extra agentgateway run due; NR3 status lines")
    n.add_argument("--dir", required=True, help="campaign folder")
    n.add_argument("--k", type=int, required=True)
    n.add_argument("--gateway", default="A-req", choices=sorted(wr.GATEWAYS))
    n.add_argument("--mode", default="", choices=["", "C-deleg", "C-user"])
    n.add_argument("--due", type=int, default=None, help="run index: exit 0 when it is due, 3 when not")
    n.add_argument("--pilot", action="store_true", help="say what the rule would do; it is not applied")
    n.set_defaults(f=cmd_nr3)
    b = sub.add_parser("bundle")
    b.add_argument("--dir", required=True)
    b.add_argument("--secrets", default="")
    b.set_defaults(f=cmd_bundle)
    w = sub.add_parser("rewitness")
    w.add_argument("--dir", required=True, help="one run folder (holds run.json)")
    w.add_argument("--policy", default="", help="deployed policy; default <campaign>/inputs/deployed/...")
    w.add_argument("--out", default="", help="folder for the report (never inside the run folder)")
    w.add_argument("--freeze-manifest", default="", help="anchor: default journal/prereg/WPC_NC_FREEZE.sha256 if it exists")
    w.set_defaults(f=cmd_rewitness)
    v = sub.add_parser("invalidate")
    v.add_argument("--run-dir", required=True)
    v.add_argument("--status", required=True, choices=["failed_gateway"])
    v.add_argument("--detail", default="")
    v.set_defaults(f=wr.cmd_invalidate)
    x = sub.add_parser("redact")
    x.add_argument("--dir", required=True)
    x.add_argument("--secrets", default="")
    x.set_defaults(f=cmd_redact)
    k = sub.add_parser("smoke", help="initialize, tools/list and one tool call through a gateway (before any run)")
    k.add_argument("--url", required=True, help="the gateway's /mcp URL")
    k.add_argument("--tool", default=SMOKE_TOOL)
    k.add_argument("--out", default="", help="JSON report (no response content)")
    k.set_defaults(f=cmd_smoke)
    a = ap.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    raise SystemExit(main())
