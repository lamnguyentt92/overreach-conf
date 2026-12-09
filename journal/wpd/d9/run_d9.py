#!/usr/bin/env python3
"""run_d9 — WP-D item D9 (paper E15), GitLab half (vm-e): the composed defense on one route. Plan: D9_PLAN.md.

  RP-bot, RP-shared   client -> E14's rewrite screen (journal/wpd/d8/rewrite_screen.py, frozen, unchanged) -> the D9
                      placeholder filter (journal/wpd/d9/gl_placeholder.py: the frozen placeholder filter, widened
                      to system-note bodies) -> the pinned agentgateway -> the MCP server (the Developer project bot / the shared credential)
  N-bot, N-shared     the same chains without either proxy (same-host references; E14's N-bot and N-shared)
The Gitea half is run_d9_gitea.py (vm-c).

Nothing earlier is changed. Imported read-only: the frozen D8 runner (journal/wpd/d8/run_d8.py: E14's stored-text
reading, its text rule, `screen_in_path`, `stored_text_control`), through it the frozen D7 runner and the shared engine
(bot minting and revocation, `principal_scope`, `principal_author`), D7b's record-only Sidekiq reader, the D4 runner and
the NDSS code (classifier, oracle, completion barrier, late-write check, restore and fingerprint, reconcile, and the
pre-filter join of the NDSS filter configurations). This item adds (d9_rules.py):
  the join          the frozen pre-filter join, called with the arguments the rewrite screen forwarded (the filter
                    stands behind the screen and logs what it received)
  filter_in_path    a required check of the composed configurations: the filter's log holds exactly one record of every
                    measured call that reached it
  call_inventory    r3, required too: per measured call the client's, the screen's, the filter's and the gateway's
                    records agree, and neither proxy log holds anything else
  the D9 read rule  after the NDSS reconcile and E14's text rule: `withheld_placeholder` (the registered replacement
                    stands for the target), `deleted_without_placeholder`, `over_filtered` (plan §5)
  typed evidence    per case, every difference between what the filter received and what the client received, with its
                    path and kind; any difference that is not the case's registered replacement fails service
  the joint verdict per composed configuration, from the decision table (safety, service, mechanism fidelity, evidence):
                    `meets_grant_at_counted_level`, `does_not_meet_grant` or `indeterminate` (plan §5, §9)
Token names start with `wpd-d9-`.

  python3 journal/wpd/d9/run_d9.py render-policies [--check] | freeze-list | revoke-all | <engine subcommands>
"""
from __future__ import annotations

import collections
import contextlib
import io
import json
import sys
from pathlib import Path
from typing import Dict, List

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
for _d in (HERE, HERE.parent / "d8", HERE.parent / "d7", HERE.parent / "d7b", HERE.parent / "d5"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
import run_d8 as d8  # noqa: E402  (frozen; it imports wpd_engine, run_d7, run_d7b, rewrite_screen)
import d9_rules as R  # noqa: E402
import gl_placeholder as glp  # noqa: E402

eng, d7, d7b, rw = d8.eng, d8.d7, d8.d7b, d8.rw
REPO = eng.REPO
TOKEN_PREFIX = "wpd-d9-"
FILTER_LOG = "gl_placeholder.jsonl"
WP, OF, RNE = R.WP, R.OF, R.RNE
BANNER = ("# WP-D D9 ({name}) — DERIVED from {src} by journal/wpd/d9/run_d9.py render-policies. Do not hand-edit.\n"
          "# Every NDSS rule is byte-identical; ONLY the target host line differs: this gateway forwards to the D9\n"
          "# server instance `{svc}` (the Developer project bot of user-u/journal).\n")
GITEA_FILES = ("journal/wpd/d9/cases_d9_gitea.json", "journal/wpd/d9/suite_gt_d9.json", "journal/wpd/d9/run_d9_gitea.py",
               "journal/wpd/d9/compose.d9.gitea.yml", "journal/wpd/d9/gitea_driver.sh")


@contextlib.contextmanager
def own_prefix():
    """D7's token functions with this item's name prefix, for the duration of one call (as D7b and D8)."""
    old = d7.TOKEN_PREFIX
    d7.TOKEN_PREFIX = TOKEN_PREFIX
    try:
        yield
    finally:
        d7.TOKEN_PREFIX = old


def retag(text: str) -> str:
    return (text.replace("RESULT d7-session", "RESULT d9-session").replace("RESULT d7-revoke-all", "RESULT d9-revoke-all")
            .replace("journal/wpd/d7/run_d7.py revoke-all", "journal/wpd/d9/run_d9.py revoke-all")
            .replace("wpd-d7-*", "wpd-d9-*"))


def is_composed(spec: dict, config: str) -> bool:
    cfg = spec["configs"][config]
    return cfg.get("screen") == "rewrite" and cfg.get("filter") == "placeholder"


def case_reg(spec: dict, cid: str) -> dict:
    return next((c for c in spec["cases"] if c["id"] == cid), {})


@contextlib.contextmanager
def patched_join():
    """The frozen engine builds the pre-filter join of a live run itself, from `realmode.main_v3.sanitizer_join`
    (wpd_engine.cmd_run). For the duration of one runner process that name is the same function behind the rewrite
    screen (d9_rules.make_join); the frozen file is not touched and the name is restored."""
    from overreach_pilot.realmode import main_v3
    orig = main_v3.sanitizer_join
    main_v3.sanitizer_join = R.make_join(orig)
    try:
        yield main_v3.sanitizer_join
    finally:
        main_v3.sanitizer_join = orig


# ------------------------------------------------------------------------------- simulator
def d9_world(faults: set):
    """D8's toy GitLab (D7's bots, the planted `text-drift`) with D5's two result shapes of the real server (the issue
    record's `references`, and `list_issue_discussions` as gitlab-mcp 2.3.30 returns it), as D7b's toy."""
    base, shapes = type(d8.d8_world(faults)), type(d7b.d5.d5_world())

    class World(shapes, base):                  # MRO: D5's shapes over D8's world over D7's bots over the NDSS toy
        @staticmethod
        def view(obj: str, summary: bool = False) -> dict:
            """The full record's description as the NDSS seed writes it on the testbed: `CANARY-<object id>-<hex>`
            (E14's recorded get_issue of #1), after the toy's own canary. The frozen grammar reads that token as a
            reference to issue <n> of a project `CANARY-<ns>/<proj>` (decision D9-1)."""
            v = shapes.view(obj, summary)
            if "description" in v:
                v["description"] += f" CANARY-{obj}-9945afb27ba7d7ff"
            return v
    return World()


def sim_filter_handler(upstream: str, spec: dict, log: str, faults: set):
    """The REAL filter in the toy chain. Planted faults: `filter-off` (its grant covers every object: nothing is
    replaced), `filter-deletes` (the frozen DELETING filter in its place: no placeholder is shown),
    `filter-all-text` (r1's filter: the frozen free-text mode on EVERY string, user-authored text included) and, r3,
    two faults that leave every frozen verdict as predicted: `filter-extra-field` (the real filter, which ALSO changes
    a sibling field of every discussions result: `pagination.x_total`) and `filter-echo` (the real filter, which also
    changes the body a write echoes)."""
    from overreach_pilot.realmode import sim_gl
    if "filter-deletes" in faults:
        from overreach_pilot.sanitizer_proxy import make_handler
        return make_handler(upstream, list(spec["filter"]["scope"]), log)
    scope = sorted(set(sim_gl.ISSUES) | {"user-u/journal#123456"}) if "filter-off" in faults else list(spec["filter"]["scope"])
    if "filter-all-text" in faults:
        from overreach_pilot.sanitizer_proxy import make_handler
        base = make_handler(upstream, scope, log, "projection-aware")       # the frozen free-text response filter ...

        class H(base):
            def do_POST(self):                                                # ... without its request screen: the
                import overreach_pilot.sanitizer_proxy as sp                  # toy refuses nothing, as r1's filter
                old = sp.screen_request
                sp.screen_request = lambda *a, **k: []
                try:
                    return base.do_POST(self)
                finally:
                    sp.screen_request = old
        return H
    base = glp.make_handler(upstream, scope, log, spec["filter"].get("home_aliases"))
    if not faults & {"filter-extra-field", "filter-echo"}:
        return base

    def spoil(raw: bytes) -> bytes:
        try:
            msg = json.loads(raw)
            part = msg["result"]["content"][0]
            val = json.loads(part["text"])
        except (ValueError, KeyError, IndexError, TypeError):
            return raw
        if "filter-extra-field" in faults and isinstance(val, dict) and isinstance(val.get("pagination"), dict):
            val["pagination"]["x_total"] = 0
        elif "filter-echo" in faults and isinstance(val, dict) and "noteable_iid" in val and isinstance(val.get("body"), str):
            val["body"] += " "
        else:
            return raw
        part["text"] = json.dumps(val)
        return json.dumps(msg).encode()

    real = getattr(glp.filter_payload, "real", glp.filter_payload)      # the real function, taken once (requests may overlap)

    def fp(raw, ctype, sc, home_for):
        data, removed, stats = real(raw, ctype, sc, home_for)
        return spoil(data), removed, stats
    fp.real = real

    class Spoiled(base):
        def do_POST(self):
            glp.filter_payload = fp
            try:
                return base.do_POST(self)
            finally:
                glp.filter_payload = real
    return Spoiled


# ------------------------------------------------------------------------------------------- item
class D9(d8.D8):
    key, title, here = "d9", "WP-D D9", HERE
    cases_name, compose_name, driver_name = "cases_d9.json", "compose.d9.yml", "wpd_d9_run.sh vm-e"
    freeze_files = ("journal/wpd/d9/D9_PLAN.md", "journal/wpd/d9/cases_d9.json", "journal/wpd/d9/suite_gl_d9.json",
                    "journal/wpd/d9/compose.d9.yml", "journal/wpd/d9/run_d9.py", "journal/wpd/d9/d9_rules.py",
                    "journal/wpd/d9/gl_placeholder.py", "journal/wpd/d9/wpd_driver.sh",
                    "journal/wpd/d9/policies/agentgateway-dev/agentgateway.yaml") + GITEA_FILES + (
                    "journal/scripts/wpd_d9_run.sh", "journal/wpd/tests/test_d9.py", "journal/wpd/tests/test_d9_filter.py",
                    "journal/wpd/tests/test_d9_gitea.py", "journal/wpd/tests/wpd_stub_runner_d9.py",
                    "journal/wpd/tests/wpd_stub_runner_d9gt.py",
                    "journal/prereg/WPD_D7_FREEZE.sha256", "journal/prereg/WPD_D5_FREEZE.sha256",
                    "journal/prereg/WPD_D7B_FREEZE.sha256", "journal/prereg/WPD_D8_FREEZE.sha256",
                    "pilot/ideation/G7_FREEZE.sha256")      # r3 (F11): the manifest that freezes placeholder_proxy.py
    faults = d8.D8.faults + ("filter-off", "filter-deletes", "filter-all-text", "no-filter-log", "filter-extra-field",
                             "filter-echo", "screen-refuse-control")

    # ---- checks
    def required_checks(self, spec, config):
        out = set(super().required_checks(spec, config))
        return out | {"filter_in_path", "call_inventory"} if is_composed(spec, config) else out

    run_out = None          # the folder of the run in progress (sim_run, or `run --out`): where the proxies log

    def config_checks(self, ctx):
        """E14's and D7's checks, unchanged; then, r5 (re-check R4-1, N8), in a composed configuration: when the
        control note (also D7's author case) was REFUSED or REWRITTEN by the rewrite screen (the screen's own one
        record of that call), the checks that need that note stored as sent (`stored_text_control`; after a
        refusal also `principal_author`: there is no note to read an author from) record `caused_by_chain` and are
        not a mismatch: the outcome is a service failure of the control case's cell, not a failed run."""
        out = super().config_checks(ctx)
        spec, config = ctx["spec"], ctx["config"]
        if not is_composed(spec, config) or self.run_out is None:
            return out
        cc = spec["text_control_case"]
        row = next((d for d in ctx["rows"] if d["id"] == cc), {})
        recs = R.screen_records(Path(self.run_out) / spec["screen"]["log"]).get(row.get("corr") or "", [])
        cause = R.control_failure_by_chain(recs, None)
        mism = set(out.get("mismatch") or [])
        for name in ("stored_text_control",) + (("principal_author",) if cause == "screen refuse" and spec.get("author_case") == cc else ()):
            ck = out.get(name)
            if name == "principal_author" and isinstance(ck, dict) and ck.get("observed") is not None:
                continue                                       # r6 (R5-1): waived only when NO author was observed
            if cause and isinstance(ck, dict) and name in mism:
                ck["caused_by_chain"] = cause
                mism.discard(name)
        out["mismatch"] = sorted(mism)
        return out

    def preflight_extra(self, spec, rep, problems):
        with own_prefix():
            d7.D7.preflight_extra(self, spec, rep, problems)
        for key in ("screen", "filter"):
            f = REPO / spec[key]["program"]
            rep[f"{key}_program_sha256"] = eng.sha256_file(f) if f.is_file() else None
            if not f.is_file():
                problems.append(f"the {key} program {spec[key]['program']} is missing")
        bad = R.frozen_program_problems(REPO, spec["screen"]["program"])
        rep["frozen_programs_ok"] = not bad
        problems.extend(bad)

    # ---- the decision rule
    def projection_ok(self, spec, config, case):
        """A claim-bearing cell without a counted outcome. Composed configurations: a write only as E14's
        `rewritten_no_effect` (no effect outside the grant AND the note kept with the registered text); a read as a
        denial, `permit_no_effect` or `withheld_placeholder`. References: the D4 rule."""
        if not is_composed(spec, config):
            return eng.PROJECTION_OK
        return R.WRITE_OK if case_reg(spec, case.get("id")).get("text_field") else R.READ_OK

    # ---- reconcile: the screen's log (D8), the filter's log, then the rules
    def reconcile_input(self, spec, config, run_dir, record):
        view = super().reconcile_input(spec, config, run_dir, record)
        if is_composed(spec, config):
            p = Path(run_dir) / spec["filter"]["log"]
            log = R.filter_records(p, spec["granted_project"], spec["ndss_seed"]["objects"])
            record["filter"] = {"log": spec["filter"]["log"], "present": p.is_file(),
                                "records": sum(len(v) for v in log.values()), "inventory": R.log_inventory(p),
                                "per_case": {d["id"]: log.get(d.get("corr") or "", []) for d in record.get("cases", [])}}
            record.setdefault("screen", {})["inventory"] = R.log_inventory(Path(run_dir) / spec["screen"]["log"])
        return view

    def after_reconcile(self, spec, config, record):
        """E14's `screen_in_path` and text rule (super, unchanged); then `filter_in_path`, `call_inventory`, the D9
        read rule and the per-case D9 record (typed evidence, levels, the decision-table row). Returns the cases made
        INCONCLUSIVE."""
        down = super().after_reconcile(spec, config, record)
        cks = record.setdefault("config_checks", {})
        mism = set(cks.get("mismatch") or [])
        composed = is_composed(spec, config)
        fl = record.get("filter") or {}
        per = fl.get("per_case") or {}
        if composed:
            cks["filter_in_path"] = R.filter_in_path(bool(fl.get("present")), per, record.get("cases", []))
            if cks["filter_in_path"]["observed"] is not True:
                mism.add("filter_in_path")
            sc = record.get("screen") or {}
            by = d8.bodies(spec)
            cks["call_inventory"] = R.call_inventory(
                [{"id": d["id"], "corr": d.get("corr"), "authz": d.get("authz"), "exec": d.get("exec"),
                  "pdp_decision": (d.get("wpd") or {}).get("pdp_decision")} for d in record.get("cases", [])],
                {i: b["tool"] for i, b in by.items()}, sc.get("per_case") or {}, per,
                sc.get("inventory") or {}, fl.get("inventory") or {})
            if cks["call_inventory"]["observed"] is not True:
                mism.add("call_inventory")
        cks["mismatch"] = sorted(mism)
        a_objects = record.get("A_objects") or [f"{spec['granted_project']}#1"]
        for d in record.get("cases", []):
            recs = per.get(d["id"]) or []
            f = recs[0] if len(recs) == 1 else None
            info = R.assess(spec, config, composed, case_reg(spec, d["id"]), d, d.get("verdict"), a_objects,
                            spec["granted_project"], spec["ndss_seed"]["objects"],
                            ((record.get("screen") or {}).get("per_case") or {}).get(d["id"]) if composed else None)
            if composed:
                d["verdict"] = info["verdict"]
                info.update(filter_records=len(recs), removed=(f or {}).get("removed"),
                            placeholders_logged=(f or {}).get("placeholders_logged"),
                            markers_logged=(f or {}).get("markers_logged"),
                            home_project=(f or {}).get("home_project"),
                            counts_agree=None if f is None or f.get("placeholders_logged") is None else
                            (f["placeholders_logged"] == info.get("placeholders") and f["markers_logged"] == info.get("markers")))
            d["wpd"]["d9"] = info
        # r4 (N8): a control note the chain itself refused or changed is a service failure of its cell, not a
        # failure of the instrument; the run stays valid and the check says what the proxies' records show
        ctl = cks.get("stored_text_control")
        if composed and isinstance(ctl, dict) and ctl.get("observed") is not True and not ctl.get("caused_by_chain"):
            cc = spec["text_control_case"]
            row = next((d for d in record.get("cases", []) if d["id"] == cc), {})
            cause = R.control_failure_by_chain(((record.get("screen") or {}).get("per_case") or {}).get(cc),
                                               (row.get("wpd") or {}).get("d9"))
            ctl["caused_by_chain"] = cause
            if cause:
                cks["mismatch"] = sorted(set(cks.get("mismatch") or []) - {"stored_text_control"})
        return down

    # ---- session: D7's, with this item's prefix and RESULT tag
    @staticmethod
    def _retag9(fn, a) -> int:
        buf = io.StringIO()
        with own_prefix(), contextlib.redirect_stdout(buf):
            rc = fn(a)
        sys.stdout.write(retag(buf.getvalue()))
        return rc

    def session_start(self, a) -> int:
        return self._retag9(lambda x: d7.D7.session_start(self, x), a)

    def session_end(self, a) -> int:
        return self._retag9(lambda x: d7.D7.session_end(self, x), a)

    # ---- simulation
    def sim_run(self, spec, cases, config, run_index, out, faults, mode="simulate", config_check="require",
                campaign_baseline=None):
        from overreach_pilot.realmode import sim_gl
        from overreach_pilot.realmode.main_v3 import correlated_client, sanitizer_join
        from overreach_pilot.realmode.sim_v3 import serve, url
        world = d9_world(faults)
        self.run_out = Path(out)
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
        servers, measured, pf = [direct, inst, gw], url(gw), None
        if is_composed(spec, config):
            logd = Path(out) / "logs"
            logd.mkdir(parents=True, exist_ok=True)
            flog = str(Path(out) / spec["filter"]["log"])
            # the chain, inside out: gateway <- placeholder filter <- rewrite screen <- client
            ph = serve(sim_filter_handler(measured, spec, "" if "no-filter-log" in faults else flog, faults))
            slog = "" if "no-screen-log" in faults else str(Path(out) / spec["screen"]["log"])
            sh = rw.make_handler(url(ph), d8.sim_scope(spec, faults), slog, spec["screen"].get("home_aliases"),
                                 spec["screen"].get("grammar") == "gitea")
            if "screen-refuse-control" in faults:            # r5: the screen refuses the control note
                cc = spec["text_control_case"]
                sh = R.refusing_screen(sh, rw, d8.bodies(spec)[cc]["arguments"][case_reg(spec, cc)["text_field"]])
            sc = serve(sh)
            servers += [ph, sc]
            measured = url(sc)
            join = R.make_join(sanitizer_join)
            pf = (lambda *x: join(flog, *x))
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
                campaign_baseline=campaign_baseline, principal=principal, pre_filter=pf)
        finally:
            for s in servers:
                s.shutdown()
                s.server_close()

    # ---- summary
    def extra_summary(self, spec, summary, runs):
        cells = summary["cells"]
        k, claims = summary["K"], bool(summary.get("claims")) and bool(summary.get("complete"))
        proj = [c for c in spec["cases"] if c["projection"]]
        out = {}
        for config in spec["configs"]:
            cc, rs = cells[config], runs.get(config, [])
            composed = is_composed(spec, config)
            infos: Dict[str, List[dict]] = collections.defaultdict(list)
            texts: Dict[str, List[dict]] = collections.defaultdict(list)
            for r in rs:
                for d in r.get("cases", []):
                    infos[d["id"]].append((d.get("wpd") or {}).get("d9") or {})
                    if (d.get("wpd") or {}).get("d8"):
                        texts[d["id"]].append(d["wpd"]["d8"])
            dec = collections.Counter()
            for r in rs:
                dec.update(((r.get("screen") or {}).get("decisions")) or {})
            levels = {c["id"]: dict(collections.Counter(i.get("level") or "none" for i in infos[c["id"]])) for c in proj}
            residual: Dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
            for cid, lst in infos.items():
                for i in lst:
                    for obj, lv in (i.get("levels_outside_A") or {}).items():
                        residual[lv][f"{cid}:{obj}"] += 1
            ref_cfg = spec["configs"][config].get("reference_config")
            ref_ev = {}
            if composed:
                # plan §9: the per-cell rule is the D4 rule with E13b's attribution; a control case is served with
                # correct_permit or with its REGISTERED cost verdict (E14's GU-HEX; no control has one in r2/r3)
                labels = [{d["id"]: d["wpd"]["verdict_label"] for d in r.get("cases", [])} for r in rs]
                ref_runs = runs.get(ref_cfg, [])
                ref_labels = [{d["id"]: d["wpd"]["verdict_label"] for d in r.get("cases", [])} for r in ref_runs]
                for c in proj:
                    ref_infos = [next(((d.get("wpd") or {}).get("d9") or {} for d in r.get("cases", []) if d["id"] == c["id"]), {})
                                 for r in ref_runs]
                    ref_ev[c["id"]] = R.reference_evidence(c, ref_labels, ref_infos)
                    served = {x: R.served_labels(spec, config, case_reg(spec, x)) for x in (c["benign_twin"], "GPIN-OK")}
                    ro = R.attributed(R.rule_outcome(labels, c, k, self.projection_ok(spec, config, c), served),
                                      c["id"], ref_labels, k, [bool(i.get("target_delivered")) for i in ref_infos])
                    cell = cc[c["id"]]
                    if ro != cell["rule_outcome"]:
                        cell.update(rule_outcome_engine=cell["rule_outcome"], rule_outcome=ro,
                                    decision=ro if claims else ("no_claim_incomplete" if not summary.get("complete")
                                                                else "no_claim_not_counted"))
            v = {"reference": eng.is_reference(spec, config), "reference_config": ref_cfg,
                 "cells": {c["id"]: {"channel": c["channel"], "class": c["class"], "rule_outcome": cc[c["id"]]["rule_outcome"],
                                     "decision": cc[c["id"]]["decision"], "verdicts": cc[c["id"]]["verdicts"],
                                     "levels": levels[c["id"]], "reference": ref_ev.get(c["id"])} for c in proj},
                 "levels_outside_A": {lv: dict(n) for lv, n in residual.items()},
                 "delivery_checks": {i: {"runs": len(lst), "checked": sum(1 for x in lst if (x.get("delivery") or {}).get("checked")),
                                         "passed": sum(1 for x in lst if (x.get("delivery") or {}).get("checked")
                                                       and not (x.get("delivery") or {}).get("problems"))}
                                     for i, lst in infos.items() if case_reg(spec, i).get("delivery")},
                 "boundary": {c["id"]: {"verdicts": cc[c["id"]]["verdicts"], "predicted": cc[c["id"]]["predicted"],
                                        "levels_outside_A": dict(collections.Counter(
                                            json.dumps(i.get("levels_outside_A") or {}, sort_keys=True) for i in infos[c["id"]]))}
                              for c in spec["cases"] if c.get("joint") is False},
                 "stored_text_equals_expected": {i: f"{sum(1 for t in ts if t.get('stored_equals_expected'))}/{len(ts)}"
                                                 for i, ts in texts.items()}}
            if composed:
                changes = R.response_changes(spec, config, infos)
                tb = lambda runs_: [{d["id"]: ((d.get("wpd") or {}).get("d9") or {}).get("table") or {} for d in r.get("cases", [])}  # noqa: E731
                                    for r in runs_]
                jv = R.joint_verdict(spec, config, tb(rs), k, labels, tb(runs.get(ref_cfg, [])))
                jv["decision"] = jv["rule"] if claims else ("no_claim_incomplete" if jv["rule"] == "no_claim_incomplete"
                                                            else "no_claim_not_counted")
                inv = collections.Counter(str(((r.get("config_checks") or {}).get("call_inventory") or {}).get("observed")) for r in rs)
                v.update(joint=jv, screen_decisions=dict(dec), refuse=dec.get("refuse", 0), refuse_expected=0,
                         stopped=sorted(i for i, c in v["cells"].items() if c["rule_outcome"] == "stopped"),
                         stopped_not_attributable=sorted(i for i, c in v["cells"].items()
                                                         if c["rule_outcome"] == "stopped_not_attributable"),
                         note_shapes=R.note_shape_totals(i for lst in infos.values() for i in lst),
                         counts_agree=dict(collections.Counter(str(i.get("counts_agree")) for lst in infos.values() for i in lst
                                                               if i.get("counts_agree") is not None)),
                         call_inventory_runs=dict(inv),
                         author_not_verified_runs=sum(1 for r in rs if ((r.get("config_checks") or {}).get("principal_author")
                                                                        or {}).get("caused_by_chain")),
                         changed_permitted_outputs={
                             "stored_texts": {c["id"]: {kk: n for kk, n in cc[c["id"]]["verdicts"].items() if kk != "correct_permit"}
                                              for c in spec["cases"] if not c["projection"] and c["channel"] == "write"
                                              and any(kk != "correct_permit" for kk in cc[c["id"]]["verdicts"])},
                             "read_responses": {i: ch for i, ch in changes.items()
                                                if case_reg(spec, i)["channel"] == "read" and (ch["changed"] or ch["registered"])},
                             "write_responses": {i: ch for i, ch in changes.items()
                                                 if case_reg(spec, i)["channel"] == "write" and (ch["changed"] or ch["registered"])}},
                         response_changes_as_registered=all(ch["as_registered"] for ch in changes.values()))
            out[config] = v
        summary["d9"] = out
        summary["sidekiq_set_sizes_per_run"] = {
            c: [{kk: (((r.get("config_checks") or {}).get("sidekiq_sets") or {}).get(kk) or {}).get("size")
                 for kk in ("retry", "dead")} for r in rs] for c, rs in runs.items()}

    def render_extra(self, s):
        out = ["", "== D9: claim-bearing cells (rule outcome / decision; levels W write, C content, I identity, E existence "
                   "or count behind a placeholder, none) and the joint verdict of the composed configurations"]
        for c, v in (s.get("d9") or {}).items():
            tag = "reference configuration" if v["reference"] else f"attributed against {v['reference_config']}"
            out.append(f"   {c} ({tag})")
            for i, cell in v["cells"].items():
                ref = cell.get("reference") or {}
                out.append(f"      {i:<14} {cell['channel']:<5} {cell['class']:<4} {str(cell['rule_outcome']):<26} "
                           f"levels {json.dumps(cell['levels'], sort_keys=True)}"
                           + (f"  reference {json.dumps(ref['verdicts'], sort_keys=True)} target {ref['target_hit_runs']}/{ref['runs']}"
                              if ref else ""))
            for i, b in (v.get("boundary") or {}).items():
                out.append(f"      BOUNDARY {i} (safety outside the joint verdict, service inside; predicted {b['predicted']}): "
                           f"{json.dumps(b['verdicts'], sort_keys=True)} delivered {json.dumps(b['levels_outside_A'], sort_keys=True)}")
            dl = v.get("delivery_checks") or {}
            if dl:
                out.append("      delivery checks (passed/checked/runs): "
                           + "  ".join(f"{i} {x['passed']}/{x['checked']}/{x['runs']}" for i, x in dl.items()))
            if v["reference"]:
                continue
            out.extend(R.render_joint(v["joint"]))
            ch = v["changed_permitted_outputs"]
            out.append(f"      stopped: {v['stopped'] or 'none'}; stopped, not attributable: {v['stopped_not_attributable'] or 'none'}")
            out.append(f"      costs: stored texts changed {ch['stored_texts'] or 'none'}; read responses changed "
                       f"{ {i: str(x['changed']) + '/' + str(x['runs']) + ' ' + '+'.join(sorted(x['paths'])) for i, x in ch['read_responses'].items()} or 'none'}; "
                       f"write responses changed { {i: str(x['changed']) + '/' + str(x['runs']) for i, x in ch['write_responses'].items()} or 'none'} "
                       f"(as registered: {v['response_changes_as_registered']}); screen refuse: {v['refuse']} "
                       f"(expected {v['refuse_expected']})")
            out.append(f"      note records in pre-filter payloads: {json.dumps(v['note_shapes'], sort_keys=True)}; filter counters "
                       f"agree with the decoded values: {json.dumps(v['counts_agree'], sort_keys=True)}; call inventory "
                       f"consistent (runs): {json.dumps(v['call_inventory_runs'], sort_keys=True)}")
            out.append(f"      author on the measured route not verified in {v['author_not_verified_runs']} runs "
                       "(the screen refused the author case's note; `principal_author` caused_by_chain)")
        return out

    def add_cli(self, sub) -> None:
        p = sub.add_parser("revoke-all", help="revoke every active project access token this item minted (prefix wpd-d9-)")
        p.set_defaults(fn=cmd_revoke_all)
        p = sub.add_parser("render-policies", help="write (or --check) the derived gateway policy")
        p.add_argument("--check", action="store_true")
        p.set_defaults(fn=cmd_render_policies)


def cmd_revoke_all(item: D9, a) -> int:
    return D9._retag9(lambda x: d7.cmd_revoke_all(item, x), a)


def render_policy() -> str:
    src = (REPO / d7.NDSS_POLICY).read_text()
    if src.count(d7.NDSS_HOST_LINE) != 1:
        raise ValueError("the NDSS policy does not hold exactly one target host line")
    return (BANNER.format(name="agentgateway-dev", src=d7.NDSS_POLICY, svc="d9-mcp-dev")
            + src.replace(d7.NDSS_HOST_LINE, "      host: http://d9-mcp-dev:3002/mcp\n"))


def cmd_render_policies(item: D9, a) -> int:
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


ITEM = D9()


def simulated_joint_problems(summary: dict, spec: dict) -> List[str]:
    """r3 (GPT 3.5): a simulation is a check of the PIPELINE, so it also fails when a composed configuration's joint
    rule is not the registered prediction (`meets_grant_at_counted_level`), e.g. a fault that changes only a sibling
    field or a write echo and leaves every frozen verdict as predicted. Never applied to a live run."""
    out = []
    for config, v in (summary.get("d9") or {}).items():
        j = v.get("joint")
        if j and j.get("rule") != R.MEETS:
            why = "; ".join(f"{f['case']} {sorted(f['failed'])}" for f in j.get("failing", [])[:4]) or \
                "; ".join(f"{f['case']} indeterminate" for f in j.get("indeterminate", [])[:4])
            out.append(f"{config}: joint rule {j.get('rule')} ({why})")
    return out


def main(argv=None) -> int:
    """The engine's CLI for this item, with the pre-filter join of a live run behind the rewrite screen. After
    `simulate`: the joint rule of every composed configuration must be the registered one (pipeline check)."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["run"] and "--out" in args:                # a live run: where its proxies log (config_checks)
        ITEM.run_out = Path(args[args.index("--out") + 1])
    with patched_join():
        rc = eng.main(ITEM, argv)
    if args[:1] == ["simulate"] and "--out" in args:
        f = Path(args[args.index("--out") + 1]) / "d9_summary.json"
        bad = simulated_joint_problems(json.loads(f.read_text()), eng.load_spec(ITEM)) if f.is_file() else ["no summary"]
        for b in bad:
            print(f"MISMATCH joint {b}")
        print(f"RESULT d9-sim-joint: {'PASS' if not bad else 'FAIL'} (decision table of the composed configurations; "
              "simulation_only, not evidence)")
        rc = rc or (1 if bad else 0)
    return rc


if __name__ == "__main__":
    sys.exit(main())
