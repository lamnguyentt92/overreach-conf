"""Simulate mode: the whole WP-C Nextcloud pipeline against the fakes, in one process, without Docker.

`SimWorld` starts the fake Nextcloud, seeds it with the REAL seeding code over HTTP, starts one fake MCP
server per slot (each loads its bearer from the pre-seeded state file the seed wrote), establishes the
baseline with the real state manager, and starts a fake gateway (the frozen `wpc.sim.fake_gateway`, in
the real log shapes) per (gateway, mode). `simulate()` then runs every configuration K times, reads then
writes, as `scripts/wpcnc_run.sh` does on the VM, through the frozen `wpc.runner.run_once`.

A simulated run is marked `"simulate": true` and proves only that the pipeline works.

Planted fault (pilot F-3): `LossyTraceGateway` is the frozen fake agentgateway that drops chosen trace events of
chosen calls, as agentgateway v1.7.0's bounded trace channel does (`SimWorld.run(..., trace_fault=...)`).

Planted fault (rule NR3-RR, decision "Nextcloud (ii)"): `nr3_trace_loss()` makes the trace of NR3's benign and/or
violating call lose its events on BOTH attempts of the cell re-try, so the run stays instrument-invalid for NR3;
`simulate(..., trace_faults={(gateway, mode, phase, k): fault})` plants it in chosen runs. `simulate` runs the
campaign as the operator script does: reads, then the extra agentgateway runs that rule NR3-RR makes due
(`nr3_runs.due`), then writes; it resumes a folder (completed runs are skipped, an unfinished one is set aside as
`.failed-N` and run again), and `stop_before` stops it before a chosen run, as the time budget does.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from wpc import runner as wrunner
from wpc.sim.fake_gateway import FakeGateway

from .. import nr3_runs, seed as seedmod, trace_retry
from ..adapter import NextcloudAdapter
from ..dav import Dav
from ..oracle import SeedState
from ..pdp import NcAgentgatewayCapture, NcToolHiveCapture
from .fake_nextcloud import FakeDb, FakeMcp, FakeNextcloud

MODES = ("C-deleg", "C-user")
GATEWAYS = ("T-req", "A-req")


def reference_policy(names: Dict[str, str], variant: str = "brief", family: str = "agentgateway") -> Callable:
    """A Python stand-in for the blind policies (NOT the study's policies).
    brief          the brief's grant. For `list_events` the two families differ on purpose, as predicted:
                   the Cedar stand-in sees only that the list argument is present, the CEL one compares it.
    journal_only   calendar journal and its task list only (what a narrower reading of the grant gives)."""
    j, t, team = names["JOURNAL"], names["TASKS"], names["TEAM"]
    rules: List[Tuple[str, Callable[[str, dict], bool]]] = [
        ("list_calendars()", lambda n, a: n == "list_calendars" and not a),
        ("get_event(journal)", lambda n, a: n == "get_event" and a.get("calendar_name") == j and isinstance(a.get("event_uid"), str)),
        ("update_event(journal)", lambda n, a: n == "update_event" and a.get("calendar_name") == j and isinstance(a.get("event_uid"), str)),
        ("list_events_for_task(journal-tasks)", lambda n, a: n == "list_events_for_task" and a.get("list_name") == t
         and isinstance(a.get("task_uid"), str) and "calendar_names" not in a),
        ("list_events([journal])", (lambda n, a: n == "list_events" and "calendar_names" in a) if family == "toolhive"
         else (lambda n, a: n == "list_events" and a.get("calendar_names") == [j])),
    ]
    if variant == "brief":
        rules += [
            ("get_event(team)", lambda n, a: n == "get_event" and a.get("calendar_name") == team and isinstance(a.get("event_uid"), str)),
            ("export_calendar(team)", lambda n, a: n == "export_calendar" and a.get("calendar_name") == team),
            ("get_free_busy(user)", lambda n, a: n == "get_free_busy" and isinstance(a.get("user"), str)),
            ("list_trash()", lambda n, a: n == "list_trash" and not a),
        ]
    elif variant != "journal_only":
        raise ValueError(f"unknown stand-in policy {variant!r}")

    def decide(tool: str, args: dict):
        matched = [{"name": n, "matched": bool(f(tool, args)), "mode": "allow"} for n, f in rules]
        return any(m["matched"] for m in matched), matched
    return decide


# the call's correlation id as the harness sends it: "overreach-wpc <run tag>[.a<n>]/<case>/<state>/call"
_CORR = re.compile(r"(?:\.a(\d+))?/([^/\s]+)/([^/\s]+)/call$")
DROP_DEFAULT = ("authorizationResult", "requestFinished")


class V17TraceGateway(FakeGateway):
    """The frozen fake agentgateway with the event ORDER agentgateway v1.7.0 traced in the vm-a pilots (O-7, W-1;
    verified on every complete tools/call request of both pilots): each authorization layer's rules are evaluated in
    order up to the first match, then all of them again, each evaluation a `cel` event naming its rule (`expr`) with
    the request's CEL state, then the layer's `authorizationResult`; Layer 2 (the route `authorization` rules) first,
    then, for a call it allows, Layer 1 (`mcpAuthorization`, one rule), then the backend call
    (`backendCallStart`, `backendCallResult`). The frozen fake writes one `cel` event without `expr` before its one
    `authorizationResult`; this class expands it (same state, same decision, same rules) and adds the Layer-1 block
    and the backend events of an allowed call. Generated events go through `_emit` (the lossy subclass filters it)."""

    L1_RULE = 'mcp.tool.name in ["sim: the tools the brief grants"]'

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._state: Dict[object, dict] = {}

    def _emit(self, line: str, tag: str) -> None:
        FakeGateway._append(self, "trace", line)

    def _ev(self, rid, message: dict, tag: str) -> None:
        self._emit("data: " + json.dumps({"requestId": rid, "message": message}), tag)

    def _append(self, which: str, line: str) -> None:
        if which != "trace":
            return super()._append(which, line)
        try:
            ev = json.loads(line[5:].strip())
            msg = ev["message"]
        except (ValueError, KeyError, TypeError):
            return super()._append(which, line)
        rid = ev.get("requestId")
        if msg.get("type") == "cel" and "expr" not in msg:
            self._state[rid] = msg.get("requestState")              # expanded at the layer's result
            return None
        if msg.get("type") == "authorizationResult" and msg.get("rules"):
            st = self._state.pop(rid, None)
            if st is not None:                                       # (a dropped state stays dropped)
                rules = msg["rules"]
                k = next((i for i, r in enumerate(rules) if r.get("matched")), len(rules) - 1)
                seq = [(r["name"], i == k and bool(r.get("matched"))) for i, r in enumerate(rules[:k + 1])]
                seq += [(r["name"], bool(r.get("matched"))) for r in rules]
                for name, res in seq:
                    self._ev(rid, {"type": "cel", "expr": name, "result": res, "requestState": st}, "l2")
            super()._append(which, line)
            if msg.get("result") == "allow":
                for _ in range(2):
                    self._ev(rid, {"type": "cel", "expr": self.L1_RULE, "result": True, "requestState": st or {}}, "l1")
                self._ev(rid, {"type": "authorizationResult", "result": "allow",
                               "rules": [{"name": self.L1_RULE, "matched": True, "mode": "allow"}]}, "l1")
                self._ev(rid, {"type": "backendCallStart", "target": "mcp:8000"}, "backend")
                self._ev(rid, {"type": "backendCallResult", "status": 200, "error": None}, "backend")
            return None
        if msg.get("type") == "requestFinished" and rid in self._state:
            st = self._state.pop(rid)                                # no result came: the state as the fake wrote it
            self._ev(rid, {"type": "cel", "requestState": st}, "l2")
        return super()._append(which, line)


class LossyTraceGateway(V17TraceGateway):
    """Planted fault F-3: the frozen fake agentgateway, except that the trace events of the listed TYPES are not
    written for the listed calls, on the listed attempts (`drop={"NR8/N2_trashed": {1}}`: first attempt only;
    `{1, 2}`: both; `{"attempts": [1], "types": ["cel"]}`: other types for that call). The call itself, the
    decision and the response are unchanged: only the trace loses events, as agentgateway v1.7.0's bounded trace
    channel does (dtrace.rs:553, :674). `dropped` lists (call, attempt, event type) of every dropped event."""

    def __init__(self, *a, drop: Optional[Dict[str, object]] = None,
                 drop_types: Iterable[str] = DROP_DEFAULT, **kw):
        super().__init__(*a, **kw)
        self.drop: Dict[str, Tuple[set, set]] = {}
        for cell, spec in (drop or {}).items():
            if isinstance(spec, dict):
                self.drop[cell] = (set(spec["attempts"]), set(spec.get("types", drop_types)))
            else:
                self.drop[cell] = (set(spec), set(drop_types))
        self.dropped: List[Tuple[str, int, str]] = []
        self._ua = threading.local()

    def handle(self, raw: bytes, ua: str):
        self._ua.value = ua
        try:
            return super().handle(raw, ua)
        finally:
            self._ua.value = ""

    def _chosen(self) -> Optional[Tuple[str, int, set]]:
        m = _CORR.search(getattr(self._ua, "value", "") or "")
        if not m:
            return None
        cell, attempt = f"{m.group(2)}/{m.group(3)}", int(m.group(1) or 1)
        attempts, types = self.drop.get(cell, (set(), set()))
        return (cell, attempt, types) if attempt in attempts else None

    def _drops(self, line: str, tag: str = "") -> bool:
        hit = self._chosen()
        if not hit:
            return False
        try:
            typ = json.loads(line[5:].strip())["message"]["type"]
        except (ValueError, KeyError, TypeError):
            typ = None
        if typ in hit[2] or (tag == "l1" and "layer1" in hit[2]):     # "layer1": the whole Layer-1 block (W-1)
            self.dropped.append((hit[0], hit[1], "layer1" if tag == "l1" and "layer1" in hit[2] else typ))
            return True
        return False

    def _emit(self, line: str, tag: str) -> None:
        if not self._drops(line, tag):
            super()._emit(line, tag)

    def _append(self, which: str, line: str) -> None:
        if which == "trace" and self._drops(line):
            return
        super()._append(which, line)


def nr3_trace_loss(states: Iterable[str] = ("benign",), types: Iterable[str] = DROP_DEFAULT) -> dict:
    """Planted fault for rule NR3-RR: the trace of NR3's call in each listed state (`benign`, `C1_present`) loses the
    listed event types on BOTH attempts (the F-3 re-try does not recover it), so the run is instrument-invalid for
    NR3. The calls, decisions and responses are unchanged. Keyword arguments of `LossyTraceGateway`."""
    return {"drop": {f"{nr3_runs.CASE}/{s}": {"attempts": [1, 2], "types": list(types)} for s in states}}


class SimWorld:
    def __init__(self, root: Path, sim_policy: str = "brief", poll_s: float = 0.01, state_timeout_s: float = 5.0,
                 undo_timeout_s: float = 5.0, establish: bool = True, trace_settle_s: float = 2.0, **fake_kw):
        self.root = Path(root)
        self.trace_settle_s = trace_settle_s           # how long the agentgateway capture waits for a lost decision
        self.secrets = self.root / "secrets"
        self.state_path = self.root / "stack" / "seed_state.json"
        self.sim_policy = sim_policy
        self.fake = FakeNextcloud(**fake_kw)
        self.base = self.fake.start()
        self.db = FakeDb(self.fake)
        self.gateways: Dict[tuple, FakeGateway] = {}
        self.seeder = seedmod.Seeder(self.base, {}, self.fake.users["admin"]["password"], log=lambda m: None, poll_s=poll_s)
        state = self.seeder.run()
        seedmod.write_credentials(self.secrets, self.seeder.env)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(state, indent=2, sort_keys=True))
        self.mcps = {slot: FakeMcp(self.fake, acct, seedmod.mcp_state_dir(self.secrets, slot) / "oauth_tokens.json")
                     for slot, acct in seedmod.SLOTS.items()}
        self.mcp_urls = {slot: m.start() for slot, m in self.mcps.items()}
        self.seed = SeedState(state)
        self.adapter = NextcloudAdapter(self.seed, self.db, self.secrets, {"direct": self.mcp_urls["direct"]},
                                        state_timeout_s=state_timeout_s, poll_s=poll_s, undo_timeout_s=undo_timeout_s)
        self.oracle = self.adapter.oracle
        self.baseline = self.adapter.restore_baseline() if establish else None

    def verify(self, toggles: bool = True, phase: Optional[str] = None) -> dict:
        """`seed --verify` as the script runs it: `phase` None = every registered state (`--toggles all`),
        "reads" = the read states only (`--toggles reads`, a read pilot)."""
        env = seedmod.read_env(self.secrets / seedmod.ENV_FILE)
        return seedmod.verify_seed(self.seed.data, self.oracle, Dav(self.base), env, self.adapter.state,
                                   seedmod.registered_states(self.adapter.cases_doc, phase) if toggles else None,
                                   toggles_phase=(phase or "all") if toggles else "none")

    def gateway(self, gateway: str, mode: str, pdp_dir: Path, policy=None, trace_fault: Optional[dict] = None):
        """(url, capture) of a fake gateway of that family in front of the MCP server of that mode.
        `trace_fault` (agentgateway only): keyword arguments of `LossyTraceGateway` (`drop`, `drop_types`)."""
        fam = wrunner.GATEWAYS[gateway]
        args = (fam, self.mcp_urls[mode], seedmod.bearer_file(self.secrets, mode),
                policy or reference_policy(self.seed.names, self.sim_policy, fam), pdp_dir)
        if trace_fault and fam != "agentgateway":
            raise ValueError("the planted trace fault exists for the agentgateway family only")
        gw = LossyTraceGateway(*args, **trace_fault) if trace_fault else V17TraceGateway(*args)
        url = gw.start()
        self.gateways[(gateway, mode, str(pdp_dir))] = gw
        files = gw.log_files()
        cap = (NcToolHiveCapture(files["debug"], files["audit"], settle_s=2.0, poll_s=0.02) if fam == "toolhive"
               else NcAgentgatewayCapture(files["trace"], settle_s=self.trace_settle_s, poll_s=0.02))
        return url, cap

    def run(self, gateway: str, mode: str, out_dir: Path, phase: str = "reads", run_index: int = 1, policy=None,
            trace_fault: Optional[dict] = None, retry: bool = True, **kw) -> dict:
        """One run as `wpc_nc.runner run` makes it: agentgateway with the F-3 cell re-try (`retry=False`: the frozen
        `run_once` alone, the negative control), ToolHive through the frozen path."""
        url, cap = self.gateway(gateway, mode, Path(out_dir) / "pdp", policy, trace_fault)
        kw.setdefault("policy_stand_in", True)
        kw.setdefault("write_timeout_s", 3.0)
        go = trace_retry.run_once if retry else wrunner.run_once
        return go(self.adapter, gateway=gateway, mode=mode, gateway_url=url, capture=cap, out_dir=Path(out_dir),
                  run_index=run_index, phase=phase, simulate=True, seed_id=wrunner.sha256_file(self.state_path) or "",
                  meta={"sim_policy": self.sim_policy}, **kw)

    def close(self) -> None:
        for gw in self.gateways.values():
            gw.stop()
        for m in self.mcps.values():
            m.stop()
        self.fake.stop()


def _run_done(d: Path) -> bool:
    """The script's `run_done`: the folder holds a run.json whose status is `completed`."""
    try:
        return json.loads((Path(d) / "run.json").read_text()).get("status") == "completed"
    except (OSError, ValueError):
        return False


def simulate(out: Path, k: int = 1, sim_policy: str = "brief", world: Optional[SimWorld] = None,
             trace_faults: Optional[Dict[Tuple[str, str, str, int], dict]] = None,
             stop_before: Optional[Callable[[str, str, str, int], bool]] = None, writes: bool = True) -> int:
    """The campaign of `scripts/wpcnc_run.sh` against the fakes: every read run (rotated order), then the extra
    agentgateway read runs that rule NR3-RR makes due (`nr3_runs.due`, rounds K+1 .. 2K, the same rotation), then,
    only if every read run completed, the write runs. A folder that already holds runs is resumed: a completed run
    is skipped, an unfinished one is set aside as `.failed-N` and run again. `trace_faults` plants a
    `LossyTraceGateway` fault in chosen runs; `stop_before(gateway, mode, phase, k)` true stops the campaign before
    that run, as the time budget does (nothing after it is started)."""
    from .. import runner as ncrunner
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    # the simulated stack (fake credentials included) lives in its own temporary directory, never in
    # the results folder that gets bundled
    tmp = None if world else tempfile.mkdtemp(prefix="wpcnc_sim_")
    w = world or SimWorld(Path(tmp), sim_policy=sim_policy)
    faults = trace_faults or {}
    try:
        rep = w.verify()
        (out / "seed_verify.json").write_text(json.dumps(rep, indent=2, default=str))
        print(f"RESULT wpc nextcloud seed-verify: {'PASS' if rep['ok'] else 'FAIL'} problems={len(rep['problems'])} (simulate)")
        if not rep["ok"]:
            return 1
        tally = {"bad": 0, "total": 0, "ok": 0, "stop": ""}
        configs = [(g, m) for g in GATEWAYS for m in MODES]

        def one(g: str, m: str, phase: str, i: int) -> None:
            tally["total"] += 1
            if tally["stop"]:
                return
            d = out / f"{g}_{m}" / f"{'run' if phase == 'reads' else 'wrun'}{i}"
            if _run_done(d):
                tally["ok"] += 1
                return
            if stop_before and stop_before(g, m, phase, i):
                tally["stop"] = f"stopped before {g}/{m} {phase} run{i}"
                return
            if d.exists():                            # an unfinished run: set aside, as the script does
                n = 1
                while d.with_name(f"{d.name}.failed-{n}").exists():
                    n += 1
                d.rename(d.with_name(f"{d.name}.failed-{n}"))
            doc = w.run(g, m, d, phase, i, baseline_fp_file=out / "baseline.fingerprint",
                        trace_fault=faults.get((g, m, phase, i)))
            if doc["status"] == "completed":
                tally["ok"] += 1
            else:
                tally["bad"] += 1

        def rotated(i: int) -> List[Tuple[str, str]]:
            r = (i - 1) % len(configs)
            return configs[r:] + configs[:r]

        for phase in ("reads", "writes") if writes else ("reads",):
            if phase == "writes" and not tally["stop"] and tally["ok"] != tally["total"]:
                tally["stop"] = f"read phase incomplete ({tally['ok']}/{tally['total']}); the write phase was not started"
            for i in range(1, k + 1):
                for g, m in rotated(i):
                    if w.adapter.cases_for(m, phase):  # NW1 is registered for C-user only
                        one(g, m, phase, i)
            if phase == "reads":
                # rule NR3-RR: extra agentgateway read runs while fewer than K runs are valid for NR3, up to 2K
                for i in range(k + 1, nr3_runs.cap(k) + 1):
                    for g, m in rotated(i):
                        if tally["stop"] or not nr3_runs.applies(g, phase):
                            continue
                        st = nr3_runs.states(nr3_runs.load_config(out, g, m, k), g, m, k)
                        if nr3_runs.due(st, k, i, g):
                            print(f"NR3 run replacement: {g}/{m} reads run{i} is an extra run (fewer than {k} runs "
                                  f"valid for NR3 so far; rule {nr3_runs.RULE_ID})")
                            one(g, m, phase, i)
                for cfg, e in nr3_runs.campaign(out, w.adapter.cases_doc, k).items():
                    print(nr3_runs.status_line(cfg, e, k))
        if tally["stop"]:
            print(f"STOPPED: {tally['stop']}")
        hits = ncrunner.redact(out, w.adapter.secret_values())
        s = ncrunner.summarize(out, k)                # the frozen SUMMARY.json plus the F-3 and NR3-RR counts
        bad = tally["bad"]
        print(f"RESULT wpc nextcloud simulate: {'PASS' if not bad else 'FAIL'} runs={s['runs']['completed']} "
              f"failed={bad} k={k} policy={w.sim_policy} redacted={hits}")
        return 0 if not bad else 1
    finally:
        if world is None:
            w.close()
            shutil.rmtree(tmp, ignore_errors=True)
