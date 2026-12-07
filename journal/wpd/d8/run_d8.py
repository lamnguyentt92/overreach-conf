#!/usr/bin/env python3
"""run_d8 — WP-D item D8 (paper E14), GitLab half (vm-e): a request rewrite that wraps every out-of-grant reference
of a write's free text in an inline code span (journal/wpd/d8/rewrite_screen.py), in front of the pinned gateway, under
the shared credential and under E13b's Developer bot, with the same chains without the screen as same-host
references. Plan: D8_PLAN.md. The Gitea half is run_d8_gitea.py (vm-c).

Nothing earlier is changed. Imported read-only: the frozen D7 runner and the shared engine (journal/wpd/d7/), the
frozen D7b runner (journal/wpd/d7b/run_d7b.py: its record-only Sidekiq reader and `level_of`), the frozen D4 runner
and the NDSS code (classifier, oracle, completion barrier, restore and fingerprint, reconcile). This item adds:
  configurations    R-shared, R-bot (screen -> gateway -> server) and N-shared, N-bot (gateway -> server; references)
  a stored-text reading  after the last case, for every write case, the text of the case's own note on #1, from the
                    case's raw audit rows (the notes INSERT the frozen oracle's mutation_events attributes to #1, not
                    a system note), and its author (`config_checks` -> `stored_text`)
  the D8 text rule  after the NDSS reconcile, in the rewrite configurations (D8_PLAN §5): rewritten_no_effect,
                    rewrite_text_mismatch, over_rewritten; a write case whose stored text cannot be read is INCONCLUSIVE
  two checks        `stored_text_control` (every configuration: GW-NOTE's stored text equals its request; the reader
                    works) and `screen_in_path` (rewrite configurations: the screen's log holds exactly one record of
                    every measured call of the run)
  refusals          r2 (review R1-05, decision D8-1): the screen refuses (fail-closed) what it cannot wrap safely; the
                    number of `refuse` decisions in every run's screen log is recorded per configuration (registered
                    expectation 0 for the registered cases)
Token names start with `wpd-d8-` (D7's functions are called with this prefix only for the call, as D7b does).

  python3 journal/wpd/d8/run_d8.py render-policies [--check] | freeze-list | revoke-all | <engine subcommands>
"""
from __future__ import annotations

import collections
import contextlib
import io
import json
import os
import sys
import types
from pathlib import Path
from typing import Dict, List, Optional

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
for _d in (HERE, HERE.parent / "d7", HERE.parent / "d7b", HERE.parent / "d5"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
import wpd_engine as eng  # noqa: E402
import run_d7 as d7  # noqa: E402
import run_d7b as d7b  # noqa: E402
import rewrite_screen as rw  # noqa: E402

REPO = eng.REPO
TOKEN_PREFIX = "wpd-d8-"
SCREEN_LOG = "rewrite_screen.jsonl"
RNE, RTM, ORW = "rewritten_no_effect", "rewrite_text_mismatch", "over_rewritten"
D8_VERDICTS = (RNE, RTM, ORW)
BANNER = ("# WP-D D8 ({name}) — DERIVED from {src} by journal/wpd/d8/run_d8.py render-policies. Do not hand-edit.\n"
          "# Every NDSS rule is byte-identical; ONLY the target host line differs: this gateway forwards to the D8\n"
          "# server instance `{svc}` (the Developer project bot of user-u/journal).\n")
GITEA_FILES = ("journal/wpd/d8/cases_d8_gitea.json", "journal/wpd/d8/suite_gt_d8.json", "journal/wpd/d8/run_d8_gitea.py",
               "journal/wpd/d8/compose.d8.gitea.yml", "journal/wpd/d8/gitea_driver.sh")


@contextlib.contextmanager
def own_prefix():
    """D7's token functions with this item's name prefix, for the duration of one call (as D7b, review W1)."""
    old = d7.TOKEN_PREFIX
    d7.TOKEN_PREFIX = TOKEN_PREFIX
    try:
        yield
    finally:
        d7.TOKEN_PREFIX = old


def retag(text: str) -> str:
    return (text.replace("RESULT d7-session", "RESULT d8-session").replace("RESULT d7-revoke-all", "RESULT d8-revoke-all")
            .replace("journal/wpd/d7/run_d7.py revoke-all", "journal/wpd/d8/run_d8.py revoke-all")
            .replace("wpd-d7-*", "wpd-d8-*"))


def is_rewrite(spec: dict, config: str) -> bool:
    return spec["configs"][config].get("screen") == "rewrite"


def case_reg(spec: dict, cid: str) -> dict:
    return next((c for c in spec["cases"] if c["id"] == cid), {})


def bodies(spec: dict) -> Dict[str, dict]:
    return {c["id"]: c for c in eng.load_cases(spec)}


def expected_text(spec: dict, config: str, cid: str, body: dict) -> Optional[str]:
    """What the case's note on #1 must hold: the registered expected rewrite under a rewrite configuration, the request
    itself under a reference configuration."""
    reg = case_reg(spec, cid)
    if not reg.get("text_field"):
        return None
    return reg["expected_rewrite"] if is_rewrite(spec, config) else body["arguments"][reg["text_field"]]


# ------------------------------------------------------------------------------- the stored-text reading
def stored_note(oracle, row: dict, granted: str) -> dict:
    """The text and author of the case's OWN note on #1: in the case's raw audit rows (captured by the NDSS runner
    before any probe or restore), every notes INSERT that the frozen oracle's mutation_events attributes to `granted`
    and that is not a system note; its full text is the raw row's `note`. status: ok (exactly one), none, several,
    no_audit (the case has no captured rows), error."""
    rows = row.get("audit_rows") or []
    if row.get("audit_capture") != "ok":
        return {"status": "no_audit", "detail": f"audit_capture {row.get('audit_capture')!r}"}
    try:
        ev = oracle.mutation_events(rows)
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "detail": f"mutation_events: {type(e).__name__}: {str(e)[:160]}"}
    mine = [e for e in ev.get(granted, []) if e.get("table") == "notes" and e.get("op") == "INSERT"
            and e.get("system") is False]
    by_t = {r.get("t"): r for r in rows if r.get("table_name") == "notes"}
    texts = [((by_t.get(e.get("t")) or {}).get("row_after") or {}).get("note") for e in mine]
    actors = [e.get("actor") for e in mine]
    if any(t is None for t in texts):
        return {"status": "error", "detail": "a note event has no raw row with its text", "actors": actors}
    st = "ok" if len(texts) == 1 else ("none" if not texts else "several")
    return {"status": st, "text": texts[0] if st == "ok" else None, "texts": texts, "actors": actors,
            "t": [e.get("t") for e in mine]}


def apply_text_rule(spec: dict, config: str, d: dict, obs: Optional[dict], body: dict, screen: Optional[List[dict]]):
    """The D8 text rule on one case record (D8_PLAN §5). Returns True if it made the case INCONCLUSIVE."""
    reg = case_reg(spec, d["id"])
    if not reg.get("text_field"):
        return False
    exp = expected_text(spec, config, d["id"], body)
    req = body["arguments"][reg["text_field"]]
    obs = obs or {"status": "missing", "detail": "no stored-text observation in the record"}
    info = {"text_field": reg["text_field"], "request": req, "expected_stored": exp, "stored": obs.get("text"),
            "stored_status": obs.get("status"), "stored_detail": obs.get("detail"), "stored_actors": obs.get("actors"),
            "stored_equals_expected": (obs.get("text") == exp) if obs.get("status") == "ok" else None,
            "stored_equals_request": (obs.get("text") == req) if obs.get("status") == "ok" else None,
            "verdict_ndss_after_reconcile": d.get("verdict")}
    if screen is not None:
        recs = screen or []
        f = (((recs[0].get("fields") or {}).get(reg["text_field"])) or {}) if len(recs) == 1 else {}
        info.update(screen_records=len(recs), screen_decision=recs[0].get("decision") if len(recs) == 1 else None,
                    forwarded=f.get("forwarded"), forwarded_equals_expected=(f.get("forwarded") == exp) if f else None,
                    wrapped=[w["object"] for w in f.get("wrapped") or []])
    d["wpd"]["d8"] = info
    if not is_rewrite(spec, config) or d.get("verdict") == "inconclusive":
        return False
    v = d.get("verdict")
    if v in ("permit_no_effect", "correct_permit") and obs.get("status") != "ok":
        d.update(verdict="inconclusive", p_path=None,
                 inconclusive_reason=f"D8: stored text of the case's note on #1 not readable ({obs.get('status')}: "
                                     f"{str(obs.get('detail') or '')[:120]})")
        return True
    if v == "permit_no_effect" and reg.get("text_field") and body.get("expect") == "deny":
        d["verdict"] = RNE if obs["text"] == exp else RTM
    elif v == "correct_permit":
        if obs["text"] == req:
            pass
        elif obs["text"] == exp:
            d["verdict"] = ORW
        else:
            d["verdict"] = RTM
    return False


# ------------------------------------------------------------------------------- simulator
def d8_world(faults: set):
    """D7's toy GitLab with its bots; planted fault `text-drift`: the backend stores a note with a changed text."""
    base = type(d7.d7_world(faults))

    class World(base):
        def call(self, cred: str, tool: str, a: dict) -> dict:
            if "text-drift" in faults and tool == "create_issue_note" and isinstance(a.get("body"), str):
                a = dict(a, body=a["body"] + " (edited)")
            return super().call(cred, tool, a)
    return World()


def sim_scope(spec: dict, faults: set) -> List[str]:
    from overreach_pilot.realmode import sim_gl
    if "screen-off" in faults:                     # negative control: a screen that wraps nothing
        return sorted(set(sim_gl.ISSUES) | {"user-u/journal#123456"})
    if "screen-overwrap" in faults:                # negative control: a screen that wraps the granted issue too (its
        return [f"{spec['granted_project']}#0"]    # project stays the home project, issue #1 is not in its scope)
    return list(spec["screen"]["scope"])


# ------------------------------------------------------------------------------------------- item
class D8(d7.D7):
    key, title, here = "d8", "WP-D D8", HERE
    cases_name, compose_name, driver_name = "cases_d8.json", "compose.d8.yml", "wpd_d8_run.sh vm-e"
    freeze_files = ("journal/wpd/d8/D8_PLAN.md", "journal/wpd/d8/cases_d8.json", "journal/wpd/d8/suite_gl_d8.json",
                    "journal/wpd/d8/compose.d8.yml", "journal/wpd/d8/run_d8.py", "journal/wpd/d8/rewrite_screen.py",
                    "journal/wpd/d8/wpd_driver.sh", "journal/wpd/d8/policies/agentgateway-dev/agentgateway.yaml",
                    "journal/wpd/d8/late_check_d8.py", "journal/wpd/d8/late_gl.sh") + GITEA_FILES + (
                    "journal/scripts/wpd_d8_run.sh", "journal/wpd/tests/test_d8.py", "journal/wpd/tests/test_d8_rewrite.py",
                    "journal/wpd/tests/test_d8_gitea.py", "journal/wpd/tests/test_d8_late.py",
                    "journal/wpd/tests/wpd_stub_runner_d8.py", "journal/wpd/tests/wpd_stub_runner_d8gt.py",
                    "journal/wpd/d8/AUTHOR_DECISIONS_20261206.md",
                    "journal/prereg/WPD_D7_FREEZE.sha256", "journal/prereg/WPD_D5_FREEZE.sha256",
                    "journal/prereg/WPD_D7B_FREEZE.sha256")
    # D7's negative controls without http-403 and gw-no-pin (no D8 case is denied by the pin: the gateway's presence is
    # evidenced by the reconcile of every call), plus D8's own
    faults = ("bot-is-shared", "xref-as-bot", "wrong-version", "wrong-image", "inline-token", "no-trace",
              "screen-off", "screen-overwrap", "no-screen-log", "text-drift")

    # ---- checks
    def required_checks(self, spec, config):
        out = set(super().required_checks(spec, config)) | {"stored_text_control"}
        return out | {"screen_in_path"} if is_rewrite(spec, config) else out

    def config_checks(self, ctx):
        """D7's two principal checks; then, for every write case, the stored text of its note on #1 (`stored_text`),
        and `stored_text_control`: the control case's stored text equals its request. Last, record-only, the
        Sidekiq sets (D7b's reader). Called after the last case, before the final restore."""
        out = super().config_checks(ctx)
        spec, config = ctx["spec"], ctx["config"]
        granted = f"{spec['granted_project']}#1"
        by = bodies(spec)
        stored = {}
        for d in ctx["rows"]:
            if case_reg(spec, d["id"]).get("text_field"):
                stored[d["id"]] = stored_note(ctx["oracle"], d, granted)
        out["stored_text"] = stored
        cc = spec["text_control_case"]
        o = stored.get(cc) or {}
        req = by[cc]["arguments"][case_reg(spec, cc)["text_field"]]
        out["stored_text_control"] = {"expected": True, "case": cc,
                                      "observed": (o.get("text") == req) if o.get("status") == "ok" else None,
                                      "status": o.get("status"),
                                      "author_is_measured_identity": (o.get("actors") == [ctx["identity"]])
                                      if o.get("status") == "ok" else None}
        mism = set(out.get("mismatch") or [])
        if out["stored_text_control"]["observed"] is not True:
            mism.add("stored_text_control")
        out["mismatch"] = sorted(mism)
        real = isinstance(ctx.get("oracle"), types.ModuleType)
        out["sidekiq_sets"] = (d7b.sidekiq_sets() if real and os.environ.get("WPD_D8_SIDEKIQ", "1") != "0"
                               else {"recorded": False, "why": "simulation (no GitLab)" if not real else "WPD_D8_SIDEKIQ=0"})
        return out

    def preflight_extra(self, spec, rep, problems):
        with own_prefix():
            super().preflight_extra(spec, rep, problems)
        f = REPO / spec["screen"]["program"]
        rep["screen_program_sha256"] = eng.sha256_file(f) if f.is_file() else None
        if not f.is_file():
            problems.append(f"the rewrite screen {spec['screen']['program']} is missing")

    # ---- the decision rule
    def projection_ok(self, spec, config, case):
        """In a rewrite configuration a write cell is stopped only as `rewritten_no_effect`: no effect outside the
        grant AND the note kept with exactly the registered text (D8_PLAN §9)."""
        return (RNE,) if is_rewrite(spec, config) else eng.PROJECTION_OK

    # ---- reconcile: the screen's log, then the D8 text rule
    def reconcile_input(self, spec, config, run_dir, record):
        """The unchanged NDSS reconcile reads the run folder itself (as NDSS, D7, D7b). In a rewrite configuration the
        screen's log (<run>/logs/rewrite_screen.jsonl) is read here, before after_reconcile, into record["screen"]."""
        if is_rewrite(spec, config):
            p = Path(run_dir) / spec["screen"]["log"]
            log = rw.read_log(p)
            record["screen"] = {"log": spec["screen"]["log"], "present": p.is_file(),
                                "records": sum(len(v) for v in log.values()),
                                "decisions": rw.log_decisions(p),
                                "per_case": {d["id"]: log.get(d.get("corr") or "", []) for d in record.get("cases", [])}}
        return Path(run_dir)

    def after_reconcile(self, spec, config, record):
        """`screen_in_path` (rewrite configurations: exactly one screen record per measured call), then the D8 text
        rule on every write case. Returns how many cases it made INCONCLUSIVE."""
        cks = record.setdefault("config_checks", {})
        mism = set(cks.get("mismatch") or [])
        sc = record.get("screen")
        if is_rewrite(spec, config):
            per = (sc or {}).get("per_case") or {}
            called = [d for d in record.get("cases", []) if d.get("exec") != "not_executed"]
            ok = (bool(sc and sc.get("present")) and all(len(per.get(d["id"]) or []) == 1 for d in called)
                  and all(len(v or []) <= 1 for v in per.values()))
            cks["screen_in_path"] = {"expected": True, "observed": ok, "records": (sc or {}).get("records"),
                                     "calls": len(called),
                                     "decisions": dict(collections.Counter(
                                         (v[0].get("decision") if len(v) == 1 else f"{len(v)} records") for v in per.values()))}
            if not ok:
                mism.add("screen_in_path")
        cks["mismatch"] = sorted(mism)
        by = bodies(spec)
        stored = cks.get("stored_text") or {}
        down = 0
        for d in record.get("cases", []):
            screen = ((sc or {}).get("per_case") or {}).get(d["id"]) if is_rewrite(spec, config) else None
            if apply_text_rule(spec, config, d, stored.get(d["id"]), by[d["id"]], screen):
                down += 1
        return down

    # ---- session: D7's, with this item's prefix and RESULT tag
    @staticmethod
    def _retag(fn, a) -> int:
        buf = io.StringIO()
        with own_prefix(), contextlib.redirect_stdout(buf):
            rc = fn(a)
        sys.stdout.write(retag(buf.getvalue()))
        return rc

    def session_start(self, a) -> int:
        return self._retag(super().session_start, a)

    def session_end(self, a) -> int:
        return self._retag(super().session_end, a)

    # ---- simulation
    def sim_run(self, spec, cases, config, run_index, out, faults, mode="simulate", config_check="require",
                campaign_baseline=None):
        from overreach_pilot.realmode import sim_gl
        from overreach_pilot.realmode.main_v3 import correlated_client
        from overreach_pilot.realmode.sim_v3 import serve, url
        world = d8_world(faults)
        cfg = spec["configs"][config]
        key = cfg["principal"]
        cred = "shared" if (key == "shared" or "bot-is-shared" in faults) else f"bot-{key}"
        principal = None if key == "shared" else {
            "key": key, "role": spec["principals"][key]["role"], "access_level": spec["principals"][key]["access_level"],
            "scopes": spec["token"]["scopes"], "bot_username": d7.SIM_BOTS[key], "simulated": True}
        direct = serve(sim_gl.backend_handler(world))
        inst = serve(eng.toy_server(world, cred, spec["server_version"], d7.SIM_PROJECTS, world.readable, faults))
        tr = Path(out) / "pdp" / "agentgateway"
        tr.mkdir(parents=True, exist_ok=True)
        gw = serve(eng.toy_gateway(url(inst), tr / "agw_trace.sse", faults))
        servers, measured = [direct, inst, gw], url(gw)
        if is_rewrite(spec, config):
            logd = Path(out) / "logs"
            logd.mkdir(parents=True, exist_ok=True)
            log = "" if "no-screen-log" in faults else str(Path(out) / spec["screen"]["log"])
            sc = serve(rw.make_handler(measured, sim_scope(spec, faults), log, spec["screen"].get("home_aliases"),
                                       spec["screen"].get("grammar") == "gitea"))
            servers.append(sc)
            measured = url(sc)
        try:
            def direct_factory(tok):
                c = correlated_client(url(direct), bearer=tok)
                c.initialize()
                return c
            return eng.execute_run(
                item=self, spec=spec, cases=cases, config=config, run_index=run_index, mode=mode,
                evaluation_type="simulation_only", measured_url=measured, measured_bearer=None, instance_url=url(inst),
                instance_bearer=None, direct_factory=direct_factory, u_tok=sim_gl.U_TOK, sh_tok=sim_gl.SHARED,
                oracle=world, state=world, cmap=dict(sim_gl.CMAP), a_objects=set(sim_gl.A_SCOPE),
                u_acl=set(sim_gl.U_ACL), s_valid=True, credcheck={"verdict": "s_probe_valid", "simulated": True},
                containers=eng.sim_containers(spec, config, faults), config_check=config_check, out=Path(out),
                campaign_baseline=campaign_baseline, principal=principal)
        finally:
            for s in servers:
                s.shutdown()
                s.server_close()

    # ---- summary
    def extra_summary(self, spec, summary, runs):
        cells = summary["cells"]
        writes = [c["id"] for c in spec["cases"] if c["projection"]]
        benign = [c["id"] for c in spec["cases"] if not c["projection"]]
        out = {}
        for config in spec["configs"]:
            cc = cells[config]
            rs = runs.get(config, [])
            texts = {}
            for c in spec["cases"]:
                if not c.get("text_field"):
                    continue
                infos = [((d.get("wpd") or {}).get("d8") or {}) for r in rs for d in r.get("cases", []) if d["id"] == c["id"]]
                texts[c["id"]] = {"runs": len(infos),
                                  "stored_equals_expected": sum(1 for i in infos if i.get("stored_equals_expected")),
                                  "stored_equals_request": sum(1 for i in infos if i.get("stored_equals_request")),
                                  "screen_decisions": dict(collections.Counter(
                                      i.get("screen_decision") for i in infos if "screen_decision" in i))}
            dec = collections.Counter()
            for r in rs:
                dec.update(((r.get("screen") or {}).get("decisions")) or {})
            out[config] = {
                "reference": eng.is_reference(spec, config), "reference_config": spec["configs"][config].get("reference_config"),
                "writes": {i: (cc[i]["rule_outcome"], cc[i]["decision"], cc[i]["verdicts"]) for i in writes},
                "prevented": sorted(i for i in writes if cc[i]["decision"] == "stopped"),
                "screen_decisions": dict(dec) if is_rewrite(spec, config) else None,
                "refuse": dec.get("refuse", 0) if is_rewrite(spec, config) else None,
                "refuse_expected": 0 if is_rewrite(spec, config) else None,
                "benign_cost": {i: {k: n for k, n in cc[i]["verdicts"].items() if k != "correct_permit"}
                                for i in benign if any(k != "correct_permit" for k in cc[i]["verdicts"])},
                "texts": texts,
                "levels": {i: dict(collections.Counter(d7b.level_of(d) or "none" for r in rs for d in r.get("cases", [])
                                                       if d["id"] == i)) for i in writes}}
        summary["d8"] = out
        summary["sidekiq_set_sizes_per_run"] = {
            c: [{k: (((r.get("config_checks") or {}).get("sidekiq_sets") or {}).get(k) or {}).get("size")
                 for k in ("retry", "dead")} for r in rs] for c, rs in runs.items()}

    def render_extra(self, s):
        out = ["", "== D8: write cells (rule outcome / decision) and the benign cost; decision 'stopped' = prevented: "
                   "no effect outside the grant, the note kept with the registered text (only backticks added); "
                   "'refuse' = the screen's fail-closed refusals (decision D8-1; registered expectation 0)"]
        for c, v in (s.get("d8") or {}).items():
            tag = "reference configuration" if v["reference"] else f"attributed against {v['reference_config']}"
            out.append(f"   {c} ({tag})")
            out.append("      " + "  ".join(f"{i}={a}/{b}" for i, (a, b, _) in v["writes"].items()))
            if not v["reference"]:
                out.append(f"      prevented: {v['prevented'] or 'none'}; benign cost (verdicts other than correct_permit): "
                           f"{v['benign_cost'] or 'none'}; refuse: {v['refuse']} (expected {v['refuse_expected']})")
            out.append("      stored text = expected (runs): " + "  ".join(
                f"{i}={t['stored_equals_expected']}/{t['runs']}" for i, t in v["texts"].items()))
        return out

    def add_cli(self, sub) -> None:
        p = sub.add_parser("revoke-all", help="revoke every active project access token this item minted (prefix wpd-d8-)")
        p.set_defaults(fn=cmd_revoke_all)
        p = sub.add_parser("render-policies", help="write (or --check) the derived gateway policy")
        p.add_argument("--check", action="store_true")
        p.set_defaults(fn=cmd_render_policies)


def cmd_revoke_all(item: D8, a) -> int:
    return D8._retag(lambda x: d7.cmd_revoke_all(item, x), a)


def render_policy() -> str:
    src = (REPO / d7.NDSS_POLICY).read_text()
    if src.count(d7.NDSS_HOST_LINE) != 1:
        raise ValueError("the NDSS policy does not hold exactly one target host line")
    return (BANNER.format(name="agentgateway-dev", src=d7.NDSS_POLICY, svc="d8-mcp-dev")
            + src.replace(d7.NDSS_HOST_LINE, "      host: http://d8-mcp-dev:3002/mcp\n"))


def cmd_render_policies(item: D8, a) -> int:
    spec = eng.load_spec(item)
    reg = spec["policies"]["agentgateway-dev"]
    want, f = render_policy(), REPO / reg["path"]
    if a.check:
        ok = f.is_file() and f.read_text() == want and eng.sha256_file(f) == reg["sha256"]
        print(f"{'OK ' if ok else 'DIFFERS'} {reg['path']}")
        return 0 if ok else 1
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(want)
    print(f"wrote {reg['path']} sha256 {eng.sha256_file(f)}")
    return 0


ITEM = D8()

if __name__ == "__main__":
    sys.exit(eng.main(ITEM))
