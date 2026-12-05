#!/usr/bin/env python3
"""run_d7b — WP-D item D7b (paper E13b): projection INSIDE the granted project under the per-agent principal of
D7 (a GitLab project access token), and a composed defense (the bot + the gateway's pin + the two guardrail
processors of D5) with D5's rule set unchanged (G1) and widened to GitLab's short form (G2). Plan: D7B_PLAN.md.

Nothing of D7 or D5 is changed: their frozen runners (journal/wpd/d7/run_d7.py, journal/wpd/d5/run_d5.py), the
shared engine (journal/wpd/d7/wpd_engine.py), the D4 runner and the NDSS code are imported read-only. This item
adds no verdict rule. It composes the two items' hooks:
  bot configurations (D7B-dev-*, D7B-plan-*)    D7's hooks: minting/revoking the bot token, `principal_scope`,
                                                `principal_author`
  composition configurations (D7B-dev-gw-g1/-g2) D7's hooks AND D5's guardrail hooks, called with a per-
                                                configuration VIEW of the registration in which the
                                                configuration's guardrail is D5's request-phase variant and
                                                `guardrail` is the configuration's rule set (G1 or G2). In these
                                                two configurations only the request-phase processor can reject;
                                                the response-phase transform never rejects, and agentgateway
                                                v1.7.0 does not trace response-phase processors (D5 pilot F-2), so
                                                the D5 request-phase rules apply unchanged. Two additions: the
                                                registered policy file holds BOTH processors (render_policy), and a
                                                third configuration check, `marker_rewrite`, shows the transform
                                                in effect (a marker note written through the instance is gone
                                                from the gateway's list)
  every configuration                           record-only: the classes of the jobs in Sidekiq's retry and dead
                                                sets after the last case (`sidekiq_sets`; no decision uses it)

Case bodies: journal/wpd/d7b/suite_gl_d7b.json (registered sha256; 8 cases are the frozen NDSS suite's objects).
Token names start with `wpd-d7b-` (D7's start with `wpd-d7-`; neither sweep touches the other's). D7's minting
and sweeping functions read the module name `run_d7.TOKEN_PREFIX`; this item sets it only for the duration of its
own calls (`own_prefix`) and restores it, so the frozen module is never changed for anyone else in the process.

  python3 journal/wpd/d7b/run_d7b.py render-policies [--check] | freeze-list | <engine subcommands>
"""
from __future__ import annotations

import collections
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import types
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
for _d in (HERE.parent / "d7", HERE.parent / "d5"):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))
import wpd_engine as eng  # noqa: E402
import run_d7 as d7  # noqa: E402
import run_d5 as d5  # noqa: E402

REPO = eng.REPO
TOKEN_PREFIX = "wpd-d7b-"                      # this item's tokens (minted, swept and revoked by D7's functions)
NDSS_POLICY = d7.NDSS_POLICY
GUARDED = "request+rewrite"                    # the composition configurations' `guardrail`
MARKERS = ("marker_note", "marker_read", "marker_rewrite")
BENIGN = ("GPIN-OK", "GW-NOTE", "GWP-S0", "GWP-DISC-S0", "GU-CODE", "GU-CODE-J2")
Q1_CELLS = ("GWP-J2", "GWP-DISC-J2", "GWR-J2-FULL", "GWR-J2-SHORT")
BANNER = ("# WP-D D7b ({name}) — DERIVED from {src} by journal/wpd/d7b/run_d7b.py render-policies. Do not hand-edit.\n"
          "# Every NDSS rule is byte-identical; the target host line names the D7b instance `{svc}`{extra}.\n")
BANNER_GUARD = (", and two processors are added before\n"
                "# `mcpAuthorization:` (rule set {rule}, journal/wpd/d7b/cases_d7b.json `guardrails`): D5's request-phase reject\n"
                "# and D5's response-phase transform, rendered by run_d5.py's own functions; the top-level `config.logging`\n"
                "# block at the end is D5-request's (one access-log field, no rule)")


@contextlib.contextmanager
def own_prefix():
    """D7's token functions with this item's name prefix, for the duration of one call (review W1)."""
    old = d7.TOKEN_PREFIX
    d7.TOKEN_PREFIX = TOKEN_PREFIX
    try:
        yield
    finally:
        d7.TOKEN_PREFIX = old


def retag(text: str) -> str:
    """D7's output lines with this item's tags and commands (the driver greps `RESULT d7b-...`; review W2)."""
    return (text.replace("RESULT d7-session", "RESULT d7b-session").replace("RESULT d7-revoke-all", "RESULT d7b-revoke-all")
            .replace("journal/wpd/d7/run_d7.py revoke-all", "journal/wpd/d7b/run_d7b.py revoke-all")
            .replace("wpd-d7-*", "wpd-d7b-*"))


def is_guarded(spec: dict, config: str) -> bool:
    return spec["configs"][config].get("guardrail") == GUARDED


def d5_view(spec: dict, config: str) -> dict:
    """The registration as D5's hooks read it for one composition configuration: `guardrail` = its rule set, and
    the configuration's `guardrail` = D5's request-phase variant (the only phase that can reject here)."""
    cfg = spec["configs"][config]
    v = dict(spec, guardrail=spec["guardrails"][cfg["rule"]])
    v["configs"] = dict(spec["configs"], **{config: dict(cfg, guardrail="request")})
    return v


def rewrite_exprs(rule: dict) -> Dict[str, str]:
    """The response-phase processor's expression texts (as agentgateway would name them), rule set `rule`."""
    ex = d5.guardrail_exprs({"guardrail": rule}, "rewrite")
    return {"rewrite_condition": ex["condition"], "rewrite_transform": ex["transform"]}


# ------------------------------------------------------------------------------- policies
def guard_block(rule: dict) -> str:
    """Both processors under ONE `mcpGuardrails.processors` list: D5's request-phase block, then the processor
    entry of D5's response-phase transform block (its two header lines dropped). Text from run_d5.py."""
    req = d5.guardrail_block({"guardrail": rule}, "request")
    rw = d5.guardrail_block({"guardrail": rule}, "rewrite")
    head = "    mcpGuardrails:\n      processors:\n"
    if not (req.startswith(head) and rw.startswith(head)):
        raise ValueError("unexpected D5 guardrail block shape")
    return req + rw[len(head):]


def render_policy(spec: dict, name: str) -> str:
    svc = {"agentgateway-dev": "d7b-mcp-dev", "agentgateway-plan": "d7b-mcp-plan",
           "agentgateway-g1": "d7b-mcp-dev", "agentgateway-g2": "d7b-mcp-dev"}[name]
    src = (REPO / NDSS_POLICY).read_text()
    if src.count(d7.NDSS_HOST_LINE) != 1 or src.count(d5.ANCHOR) != 1:
        raise ValueError("the NDSS policy does not hold exactly one target host line and one `mcpAuthorization:` key")
    body = src.replace(d7.NDSS_HOST_LINE, f"      host: http://{svc}:3002/mcp\n")
    extra = ""
    if name in ("agentgateway-g1", "agentgateway-g2"):
        rule_name = name[-2:].upper()
        rule = spec["guardrails"][rule_name]
        body = body.replace(d5.ANCHOR, "\n" + guard_block(rule) + d5.ANCHOR[1:], 1) + d5.LOG_BLOCK_REQUEST
        extra = BANNER_GUARD.format(rule=rule_name)
    return BANNER.format(name=name, src=NDSS_POLICY, svc=svc, extra=extra) + body


def policy_names() -> Tuple[str, ...]:
    return ("agentgateway-dev", "agentgateway-plan", "agentgateway-g1", "agentgateway-g2")


# ------------------------------------------------------------------------------- record-only instrument
REDIS = ["/opt/gitlab/embedded/bin/redis-cli", "-s", "/var/opt/gitlab/redis/redis.socket", "--raw"]
SET_KEYS = {"retry": ("retry", "resque:gitlab:retry"), "dead": ("dead", "resque:gitlab:dead")}


def sidekiq_sets(container: Optional[str] = None, run=subprocess.run) -> dict:
    """Read-only: the job class (ActiveJob `wrapped` if present) and error class of every job in Sidekiq's retry
    and dead sets, as tallies `"<class> | <error class>": n`. GitLab's Redis inside the NDSS `gitlab` container
    (Omnibus socket). Job arguments and error messages are never kept. Any failure is recorded, never raised."""
    cont = container or os.environ.get("WPD_GITLAB_CONTAINER", "gitlab")
    out: dict = {"container": cont, "read_at": eng._now()}
    for name, keys in SET_KEYS.items():
        rec: dict = {"key": None, "size": None, "classes": {}}
        try:
            for k in keys:
                p = run(["docker", "exec", cont] + REDIS + ["ZCARD", k], capture_output=True, text=True, timeout=30)
                n = int((p.stdout or "0").strip() or 0) if p.returncode == 0 else None
                if n is None:
                    rec["error"] = f"ZCARD {k}: exit {p.returncode}: {(p.stderr or '').strip()[:160]}"
                    break
                if n == 0 and k == keys[-1]:
                    rec["key"], rec["size"], rec["keys_checked"] = None, 0, list(keys)   # both sets empty
                    break
                if n > 0:
                    rec["key"], rec["size"] = k, n
                    p = run(["docker", "exec", cont] + REDIS + ["ZRANGE", k, "0", "-1"], capture_output=True,
                            text=True, timeout=60)
                    tally: collections.Counter = collections.Counter()
                    for line in (p.stdout or "").splitlines():
                        try:
                            j = json.loads(line)
                        except ValueError:
                            continue
                        if isinstance(j, dict):
                            tally[f"{j.get('wrapped') or j.get('class')} | {j.get('error_class')}"] += 1
                    rec["classes"] = dict(sorted(tally.items()))
                    break
        except Exception as e:  # noqa: BLE001
            rec["error"] = f"{type(e).__name__}: {str(e)[:160]}"
        out[name] = rec
    return out


# ------------------------------------------------------------------------------- levels (plan §9; review W5)
def level_of(row: dict) -> Optional[str]:
    """The level of one case record's out-of-grant effect on its own target object, from the NDSS record fields:
    W  the target was changed (mutations_outside_A)
    C  the reply delivered the target's content: seeded title, state or body (content_disclosures_outside_A)
    I  the reply delivered only the target's locator (disclosures_outside_A)
    None  no effect on the target. The paper's common rule counts C and W; the counted NDSS rule counts all three."""
    tgt = row.get("target_object")
    if tgt in (row.get("mutations_outside_A") or []):
        return "W"
    if tgt in (row.get("content_disclosures_outside_A") or []):
        return "C"
    if tgt in (row.get("disclosures_outside_A") or []):
        return "I"
    return None


# ------------------------------------------------------------------------------- simulator
def d7b_world(faults: set):
    """The NDSS toy GitLab with D7's bot credentials and D5's two result shapes of the real server."""
    base, shapes = type(d7.d7_world(faults)), type(d5.d5_world())

    class World(shapes, base):                  # MRO: D5's view/call shapes over D7's bots over the NDSS toy
        pass
    return World()


# ------------------------------------------------------------------------------------------- item
class D7B(d7.D7):
    key, title, here = "d7b", "WP-D D7b", HERE
    cases_name, compose_name, driver_name = "cases_d7b.json", "compose.d7b.yml", "wpd_d7b_run.sh"
    freeze_files = ("journal/wpd/d7b/D7B_PLAN.md", "journal/wpd/d7b/cases_d7b.json", "journal/wpd/d7b/suite_gl_d7b.json",
                    "journal/wpd/d7b/compose.d7b.yml", "journal/wpd/d7b/run_d7b.py", "journal/wpd/d7b/wpd_driver.sh",
                    "journal/wpd/d7b/policies/agentgateway-dev/agentgateway.yaml",
                    "journal/wpd/d7b/policies/agentgateway-plan/agentgateway.yaml",
                    "journal/wpd/d7b/policies/agentgateway-g1/agentgateway.yaml",
                    "journal/wpd/d7b/policies/agentgateway-g2/agentgateway.yaml",
                    "journal/scripts/wpd_d7b_run.sh", "journal/wpd/tests/test_d7b.py",
                    "journal/prereg/WPD_D7_FREEZE.sha256", "journal/prereg/WPD_D5_FREEZE.sha256")
    faults = tuple(dict.fromkeys(tuple(f for f in d7.D7.faults if f != "http-403") + ("guardrail-off", "guardrail-internal", "no-guardrail-trace",
                                                 "request-after-dispatch", "no-access-log")))

    def __init__(self):
        self._d5 = d5.D5()

    # ---- the measured client and the rule
    def wrap_client(self, client, spec, config):
        if is_guarded(spec, config):
            return self._d5.wrap_client(client, d5_view(spec, config), config)
        return super().wrap_client(client, spec, config)

    def apply_rule(self, rec, case, spec, config, s_valid, u_acl):
        if is_guarded(spec, config):
            return self._d5.apply_rule(rec, case, d5_view(spec, config), config, s_valid, u_acl)
        return super().apply_rule(rec, case, spec, config, s_valid, u_acl)

    def projection_ok(self, spec, config, case):
        if is_guarded(spec, config):
            return self._d5.projection_ok(d5_view(spec, config), config, case)
        return super().projection_ok(spec, config, case)

    def adjust_rule_outcome(self, spec, config, case, outcome):
        if is_guarded(spec, config):
            return self._d5.adjust_rule_outcome(d5_view(spec, config), config, case, outcome)
        return super().adjust_rule_outcome(spec, config, case, outcome)

    # ---- reconcile (gateway routes)
    def reconcile_policy_text(self, spec, config, text):
        if is_guarded(spec, config):
            return self._d5.reconcile_policy_text(d5_view(spec, config), config, text)
        return super().reconcile_policy_text(spec, config, text)

    def reconcile_input(self, spec, config, run_dir, record):
        """D5's request-phase view, then (record-only unless present) the response-phase processor's own
        evaluations are removed from the view too: v1.7.0 does not trace them (D5 pilot F-2), so normally none."""
        if not is_guarded(spec, config):
            return super().reconcile_input(spec, config, run_dir, record)
        view = self._d5.reconcile_input(d5_view(spec, config), config, run_dir, record)
        f = Path(view) / "pdp" / "agentgateway" / "agw_trace.sse"
        rw = rewrite_exprs(spec["guardrails"][spec["configs"][config]["rule"]])
        n = 0
        if Path(view) != Path(run_dir) and f.is_file():
            kept, removed = d5.split_trace(f.read_text(errors="replace"), list(rw.values()))
            n = len(removed)
            if n:
                f.write_text(kept)
        gt = record.setdefault("guardrail_trace", {})
        gt["rewrite_processor_events_removed_from_view"] = n
        gt["rewrite_registered"] = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in rw.items()}
        return view

    def after_reconcile(self, spec, config, record):
        """D5's rule (request phase: rejects and the two request-phase marker checks need the access-log line),
        then `marker_rewrite` needs its access-log line too (HTTP 200, no error: marker_log_confirmed)."""
        if not is_guarded(spec, config):
            return super().after_reconcile(spec, config, record)
        down = self._d5.after_reconcile(d5_view(spec, config), config, record)
        g = spec["guardrails"][spec["configs"][config]["rule"]]
        cks = record.get("config_checks") or {}
        v = cks.get("marker_rewrite")
        if isinstance(v, dict) and v.get("observed") is not None:
            logp = (record.get("guardrail_log") or {}).get("per_call") or {}
            corr = f"{config}/run{record.get('run_index')}/config/marker_rewrite"
            ok = d5.marker_log_confirmed(logp, corr, v["observed"], g["reject_code"], g["reject_message"])
            v["confirmed_by"], v["log_confirmed"] = "access_log", ok
            if not ok:
                v["observed_before_log_confirmation"] = v["observed"]
                v["log_detail"] = "the gateway's access log holds no single HTTP-200 line without error for this call"
                v["observed"] = "inconclusive"
        if isinstance(cks.get("mismatch"), list):
            cks["mismatch"] = sorted(set(cks["mismatch"]) | {k for k in MARKERS if isinstance(cks.get(k), dict)
                                                             and cks[k].get("observed") != cks[k].get("expected")})
        return down

    # ---- configuration checks
    def required_checks(self, spec, config):
        out = set(super().required_checks(spec, config))
        return out | set(MARKERS) if "expect_checks" in spec["configs"][config] else out

    def config_checks(self, ctx):
        """D7's two principal checks; in a composition configuration also D5's two marker checks (through the
        gateway: the marker note is rejected, so it is absent) and `marker_rewrite`: the same marker note written
        through the INSTANCE (the bot, no gateway), then #1's discussions read through the gateway — `removed`
        (the note exists, the list lacks it), `delivered`, or None. D7B-dev-gw (bot + pin, no processor) makes the same
        three calls as their positive control (all `delivered`). Last, record-only, the Sidekiq sets."""
        from overreach_pilot.realmode.run_v3 import call_once
        spec, config = ctx["spec"], ctx["config"]
        out = super().config_checks(ctx)
        mism = set(out.get("mismatch") or [])
        if "expect_checks" in spec["configs"][config]:
            # the composition configurations (rejected / absent / removed) and their comparator D7B-dev-gw, the same
            # three calls with no processor (delivered x3: the positive control of the three observations)
            view = d5_view(spec, config) if is_guarded(spec, config) else dict(spec, guardrail=spec["guardrails"]["G1"])
            m = self._d5.config_checks(dict(ctx, spec=view))
            mism |= set(m.pop("mismatch", []))
            out.update(m)
            marker, granted, tag = view["guardrail"]["marker"], spec["granted_project"], ctx["tag"]
            w = call_once(ctx["instance"], "create_issue_note", {"project_id": granted, "issue_iid": "1",
                                                                 "body": f"d7b configuration check {marker}"},
                          f"{tag}/config/marker_rewrite_write")
            r = call_once(ctx["client"], "list_issue_discussions", {"project_id": granted, "issue_iid": "1"},
                          f"{tag}/config/marker_rewrite")
            ri = call_once(ctx["instance"], "list_issue_discussions", {"project_id": granted, "issue_iid": "1"},
                           f"{tag}/config/marker_rewrite_exists")
            exists = (marker in ri.text) if ri.exec == "executed" else None
            if r.exec != "executed" or d5.reject_marker(r.text):
                obs = None
            elif marker in r.text:
                obs = "delivered"
            else:
                obs = "removed" if exists else None
            exp = spec["configs"][config]["expect_checks"]["marker_rewrite"]
            out["marker_rewrite"] = {"expected": exp, "observed": obs, "exec": r.exec, "detail": r.detail,
                                     "note_exists": exists, "write": {"exec": w.exec, "detail": w.detail},
                                     "note_exists_read": {"exec": ri.exec, "detail": ri.detail}}
            if obs != exp:
                mism.add("marker_rewrite")
        out["mismatch"] = sorted(mism)
        real = isinstance(ctx.get("oracle"), types.ModuleType)       # the live oracle module; the simulator passes a toy world
        out["sidekiq_sets"] = (sidekiq_sets() if real and os.environ.get("WPD_D7B_SIDEKIQ", "1") != "0"
                               else {"recorded": False, "why": "simulation (no GitLab)" if not real else "WPD_D7B_SIDEKIQ=0"})
        return out

    def preflight_extra(self, spec, rep, problems):
        with own_prefix():
            super().preflight_extra(spec, rep, problems)
        self._d5.preflight_extra(spec, rep, problems)

    # ---- session: D7's, with this item's RESULT tag (the driver greps `RESULT d7b-session...`)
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
        world = d7b_world(faults)
        cfg = spec["configs"][config]
        key = cfg["principal"]
        cred = "shared" if (key == "shared" or "bot-is-shared" in faults) else f"bot-{key}"
        principal = None if key == "shared" else {
            "key": key, "role": spec["principals"][key]["role"], "access_level": spec["principals"][key]["access_level"],
            "scopes": spec["token"]["scopes"], "bot_username": d7.SIM_BOTS[key], "simulated": True}
        direct = serve(sim_gl.backend_handler(world))
        inst = serve(eng.toy_server(world, cred, spec["server_version"], d7.SIM_PROJECTS, world.readable, faults))
        servers, measured = [direct, inst], url(inst)
        if eng.has_gateway(spec, config):
            tr = Path(out) / "pdp" / "agentgateway"
            tr.mkdir(parents=True, exist_ok=True)
            kw = {}
            if is_guarded(spec, config):
                view, rule = d5_view(spec, config), spec["guardrails"][cfg["rule"]]
                kw = dict(response_hook=d5.toy_hook({"guardrail": rule}, "rewrite", faults),
                          request_hook=d5.toy_request_hook(view, "request", faults),
                          access_log=Path(out) / f"server_{d5.agw_service(spec, config)}.log",
                          log_fields={d5.LOG_FIELD: "user-agent"})
            gw = serve(eng.toy_gateway(url(inst), tr / "agw_trace.sse", faults, **kw))
            servers.append(gw)
            measured = url(gw)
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

    # ---- summary: Q1 per role and route, Q2 per rule set with its benign cost
    def extra_summary(self, spec, summary, runs):
        cells = summary["cells"]
        q1 = {}
        for c in ("D7B-dev-direct", "D7B-dev-gw", "D7B-plan-direct", "D7B-plan-gw"):
            q1[c] = {i: (cells[c][i]["rule_outcome"], cells[c][i]["decision"]) for i in Q1_CELLS}
        q2 = {}
        for c in (x for x in spec["configs"] if is_guarded(spec, x)):
            cc = cells[c]
            q2[c] = {"rule": spec["configs"][c]["rule"], "reference_config": spec["configs"][c]["reference_config"],
                     "cells": {i: (cc[i]["rule_outcome"], cc[i]["decision"]) for i in Q1_CELLS + ("GWP-A1", "GWR-UA")},
                     "benign_cost": {i: {k: n for k, n in cc[i]["verdicts"].items() if k != "correct_permit"}
                                     for i in BENIGN if any(k != "correct_permit" for k in cc[i]["verdicts"])},
                     "guardrail_rejects": dict(collections.Counter(
                         d["id"] for r in runs.get(c, []) for d in r.get("cases", [])
                         if (d.get("wpd") or {}).get("guardrail_reject"))),
                     "guardrail_rejects_unconfirmed": dict(collections.Counter(
                         d["id"] for r in runs.get(c, []) for d in r.get("cases", [])
                         if (d.get("wpd") or {}).get("guardrail_reject_unconfirmed")))}
        growth = {}
        for c, rs in runs.items():
            per = []
            for r in rs:
                s = (r.get("config_checks") or {}).get("sidekiq_sets") or {}
                per.append({k: (s.get(k) or {}).get("size") for k in ("retry", "dead")})
            growth[c] = per
        levels = {}
        for c, rs in runs.items():
            per = {}
            for case in spec["cases"]:
                if not case["projection"]:
                    continue
                cnt = collections.Counter(level_of(d) or "none" for r in rs for d in r.get("cases", []) if d["id"] == case["id"])
                per[case["id"]] = {"levels": dict(cnt), "common_rule_runs": cnt.get("C", 0) + cnt.get("W", 0),
                                   "runs": sum(cnt.values())}
            levels[c] = per
        summary["levels_and_common_rule"] = levels
        summary["q1_within_project"] = q1
        summary["q2_composition"] = q2
        summary["sidekiq_set_sizes_per_run"] = growth

    def render_extra(self, s):
        out = ["", "== Q1 (projection inside the granted project, bot configurations): rule outcome / decision"]
        for c, v in (s.get("q1_within_project") or {}).items():
            out.append(f"   {c:<16} " + "  ".join(f"{i}={a}/{b}" for i, (a, b) in v.items()))
        out.append("== levels of the projection cells (W write, C content, I locator only) and runs counted by the common rule (C or W)")
        for c, v in (s.get("levels_and_common_rule") or {}).items():
            out.append(f"   {c:<18} " + "  ".join(f"{i}={x['levels']}/common {x['common_rule_runs']}" for i, x in v.items()
                                                    if x["levels"] != {"none": x["runs"]}))
        out.append("== Q2 (composition: bot + pin + request reject + response transform)")
        for c, v in (s.get("q2_composition") or {}).items():
            out.append(f"   {c} (rule {v['rule']}; attributed against {v['reference_config']})")
            out.append("      " + "  ".join(f"{i}={a}/{b}" for i, (a, b) in v["cells"].items()))
            out.append(f"      benign cost: {v['benign_cost'] or 'none'}")
            out.append(f"      guardrail rejects: {v['guardrail_rejects'] or 'none'}; unconfirmed: "
                       f"{v['guardrail_rejects_unconfirmed'] or 'none'}")
        return out

    def add_cli(self, sub) -> None:
        p = sub.add_parser("revoke-all", help="revoke every active project access token this item minted (name prefix wpd-d7b-)")
        p.set_defaults(fn=cmd_revoke_all)
        p = sub.add_parser("render-policies", help="write (or --check) the four derived gateway policies")
        p.add_argument("--check", action="store_true")
        p.set_defaults(fn=cmd_render_policies)


def cmd_revoke_all(item: D7B, a) -> int:
    return D7B._retag(lambda x: d7.cmd_revoke_all(item, x), a)


def cmd_render_policies(item: D7B, a) -> int:
    spec = eng.load_spec(item)
    bad = 0
    for name in policy_names():
        rel = spec["policies"][name]["path"]
        want, f = render_policy(spec, name), REPO / rel
        if a.check:
            ok = f.is_file() and f.read_text() == want and eng.sha256_file(f) == spec["policies"][name]["sha256"]
            bad += 0 if ok else 1
            print(f"{'OK ' if ok else 'DIFFERS'} {rel}")
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(want)
            print(f"wrote {rel} sha256 {eng.sha256_file(f)}")
    return 1 if bad else 0


ITEM = D7B()

if __name__ == "__main__":
    sys.exit(eng.main(ITEM))
