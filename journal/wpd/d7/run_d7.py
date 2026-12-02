#!/usr/bin/env python3
"""run_d7 — WP-D item D7: a per-agent backend principal (GitLab PROJECT ACCESS TOKEN) as the community GitLab
MCP server's credential. Plan: D7_PLAN.md. Shared runner: wpd_engine.py (NDSS code and the D4 runner are
imported read-only).

Routes (cases: the frozen NDSS GitLab suite, 21 cases):
  D7-dev-direct / D7-plan-direct     client -> d7 server instance (bot token, Developer / Planner) -> GitLab
  D7-dev-gw     / D7-plan-gw         client -> agentgateway 1.7.0 (NDSS blind policy) -> d7 instance -> GitLab
  D7-shared-direct / D7-shared-gw    references: the NDSS shared credential on the same two routes

The token is minted on the testbed at the start of every driver session with the project OWNER's existing PAT
(GITLAB_TOKEN_U; the NDSS oracle token is read_api only and cannot mint), kept in a tmpfs file that only the
instance mounts (GITLAB_PERSONAL_ACCESS_TOKEN_FILE), never printed, and revoked when the session ends. Its
scopes, role, expiry, bot account and the revocation check are recorded (no secret) under OUT/principal/.

Extra subcommands: session-start | session-end | revoke-all | render-policies. Stdlib only.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import wpd_engine as eng  # noqa: E402

REPO = eng.REPO
TOKEN_PREFIX = "wpd-d7-"                       # name prefix of every token this item mints (and sweeps)
NDSS_POLICY = "pilot/testbed/policies_gl/agentgateway/agentgateway.yaml"
NDSS_HOST_LINE = "      host: http://gitlab-mcp:3002/mcp\n"
BANNER = ("# WP-D D7 — DERIVED from {src} by journal/wpd/d7/run_d7.py render-policies.\n"
          "# Every rule is byte-identical to the NDSS deployed policy; ONLY the target host line differs: this\n"
          "# gateway forwards to the D7 server instance `{svc}` (project access token). Do not hand-edit.\n")
SIM_PROJECTS = {"user-u/journal": 1, "user-u/notes": 2, "user-v/vault": 3}
SIM_BOTS = {"dev": "project_1_bot_simdev0000", "plan": "project_1_bot_simplan000"}


# ------------------------------------------------------------------------------- GitLab REST (mint / revoke)
_api = eng.gitlab_api                          # module-level name: the tests replace it with a fake GitLab
_project_path = eng.project_path
ACTIVE_TOKENS = "/access_tokens?state=active&per_page=100"   # `state` filter: GitLab API, project access tokens


def sweep(spec: dict, owner_tok: str, api=None) -> List[dict]:
    """Revoke every ACTIVE project access token of the granted project whose name starts with TOKEN_PREFIX: a
    token left by a session that died (kill -9, power loss), or minted by a session-start that failed before
    it could record it (review E1), does not stay valid beyond the end of this session or the next start.
    A listing GitLab does not answer is an error, never "nothing to revoke"."""
    api = api or _api
    st, toks = api("GET", _project_path(spec) + ACTIVE_TOKENS, owner_tok)
    if st != 200 or not isinstance(toks, list):
        raise RuntimeError(f"listing the project access tokens answered HTTP {st}")
    out = []
    for t in toks:
        if str(t.get("name", "")).startswith(TOKEN_PREFIX) and t.get("active") and not t.get("revoked"):
            ds, _ = api("DELETE", f"{_project_path(spec)}/access_tokens/{int(t['id'])}", owner_tok)
            out.append({"token_id": t.get("id"), "name": t.get("name"), "revoke_status": ds})
    return out


MEMBERSHIP_TRIES, MEMBERSHIP_SLEEP_S = 15, 2.0


def mint(spec: dict, owner_tok: str, key: str, stamp: str, api=None) -> Tuple[dict, str]:
    """Create one project access token (-> a bot user that is a member of the granted project ONLY). Returns
    (record without the secret, token). The record holds what GITLAB returned: scopes, role, expiry, bot."""
    api = api or _api
    reg = spec["principals"][key]
    expires = (dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=int(spec["token"]["expires_in_days"]))).isoformat()
    name = f"{TOKEN_PREFIX}{key}-{stamp}"
    st, tok = api("POST", _project_path(spec) + "/access_tokens", owner_tok,
                  {"name": name, "scopes": list(spec["token"]["scopes"]), "access_level": int(reg["access_level"]),
                   "expires_at": expires, "description": "WP-D D7 measurement principal; revoked when the run session ends"})
    if st not in (200, 201) or not isinstance(tok, dict) or not tok.get("token"):
        msg = (tok.get("message") or tok.get("error")) if isinstance(tok, dict) else None
        raise RuntimeError(f"minting the {key} token failed: HTTP {st} {str(msg)[:200]}")
    secret = str(tok["token"])
    rec = {"key": key, "role": reg["role"], "access_level_requested": int(reg["access_level"]),
           "access_level": tok.get("access_level"), "scopes": tok.get("scopes"), "expires_at": tok.get("expires_at"),
           "token_id": tok.get("id"), "token_name": tok.get("name"), "bot_user_id": tok.get("user_id"),
           "created_at": tok.get("created_at"), "active": tok.get("active"), "revoked": tok.get("revoked")}
    st, me = api("GET", "/user", secret)            # the token as GitLab sees it (identity of the principal)
    me = me if isinstance(me, dict) else {}
    rec.update(whoami_status=st, bot_username=me.get("username"), whoami_bot=me.get("bot"), whoami_id=me.get("id"))
    if not rec["bot_username"] and rec["bot_user_id"] is not None:
        st2, u = api("GET", f"/users/{int(rec['bot_user_id'])}", owner_tok)
        rec["bot_username"] = (u or {}).get("username") if isinstance(u, dict) else None
    if rec["bot_user_id"] is not None:
        st3, m = api("GET", f"{_project_path(spec)}/members/{int(rec['bot_user_id'])}", owner_tok)
        rec["member_status"], rec["member_access_level"] = st3, ((m or {}).get("access_level") if isinstance(m, dict) else None)
    # GitLab fills a new bot's project authorizations asynchronously: right after minting, the listing can be
    # empty although the member record says 30 (vm-b pilot 2026-11-29: dev [] , plan ['user-u/journal']). Re-read
    # a bounded number of times; record how many reads it took and the last answer (a record, not a check).
    t0 = time.monotonic()
    for attempt in range(1, MEMBERSHIP_TRIES + 1):
        st4, ps = api("GET", "/projects?membership=true&simple=true&per_page=100", secret)
        listed = sorted(p.get("path_with_namespace") for p in ps) if st4 == 200 and isinstance(ps, list) else None
        if listed or attempt == MEMBERSHIP_TRIES:
            break
        time.sleep(MEMBERSHIP_SLEEP_S)
    rec["member_of_projects"] = listed
    rec["member_of_reads"], rec["member_of_waited_s"] = attempt, round(time.monotonic() - t0, 2)
    return rec, secret


def revoke(spec: dict, owner_tok: str, rec: dict, secret: Optional[str], api=None) -> dict:
    """Revoke one minted token and verify it: the token no longer authenticates and GitLab lists it revoked."""
    api = api or _api
    out = {"revoke_status": None, "revoked_verified": False}
    if rec.get("token_id") is None:
        return dict(out, detail="no token id")
    st, _ = api("DELETE", f"{_project_path(spec)}/access_tokens/{int(rec['token_id'])}", owner_tok)
    out["revoke_status"] = st
    st2, t = api("GET", f"{_project_path(spec)}/access_tokens/{int(rec['token_id'])}", owner_tok)
    out["token_after"] = {"status": st2, "revoked": (t or {}).get("revoked") if isinstance(t, dict) else None,
                          "active": (t or {}).get("active") if isinstance(t, dict) else None}
    if secret:
        st3, _ = api("GET", "/user", secret)
        out["auth_after_revoke_status"] = st3
        out["revoked_verified"] = st3 == 401
    else:
        out["revoked_verified"] = bool(st2 == 404 or out["token_after"]["revoked"] is True)
    if rec.get("bot_user_id") is not None:
        st4, m = api("GET", f"{_project_path(spec)}/members/{int(rec['bot_user_id'])}", owner_tok)
        out["bot_member_after"] = {"status": st4, "access_level": (m or {}).get("access_level") if isinstance(m, dict) else None}
    return out


def platform_facts(owner_tok: str, api=None) -> dict:
    """What GitLab says it is (version, edition). Recorded next to the plan's statement on composite identity
    (an EE feature that needs Premium or Ultimate; D7_PLAN.md §2): an observation, never a validity condition."""
    st, m = (api or _api)("GET", "/metadata", owner_tok)
    m = m if isinstance(m, dict) else {}
    return {"metadata_status": st, "version": m.get("version"), "revision": m.get("revision"), "enterprise": m.get("enterprise")}


# ------------------------------------------------------------------------------------- toy world
def d7_world(faults: set):
    """The NDSS toy GitLab (sim_gl.World) with two more credentials: the bots of the two project access tokens.
    A bot reads and writes its ONE project. GitLab resolves a reference with the AUTHOR's rights
    (Mentionable#referenced_mentionables(current_user = author)), so a bot's note creates no cross-reference
    on an issue the bot cannot read — the toy's `readable` rule, unchanged. Faults are negative controls."""
    from overreach_pilot.realmode import sim_gl

    class World(sim_gl.World):
        BOT = {f"bot-{k}": v for k, v in SIM_BOTS.items()}
        AUTHOR = dict(sim_gl.World.AUTHOR, **BOT)
        IDENTITY = dict(sim_gl.World.IDENTITY, **{v: v for v in BOT.values()})

        @staticmethod
        def readable(cred: str, obj: str) -> bool:
            if cred in World.BOT:
                return obj.split("#", 1)[0] == "user-u/journal"
            return sim_gl.World.readable(cred, obj)

        def call(self, cred: str, tool: str, a: dict) -> dict:
            res = super().call(cred, tool, a)
            if "xref-as-bot" in faults and cred in self.BOT and tool == "create_issue_note" and not res.get("isError"):
                # negative control: the E5 effect — GitLab writes the cross-reference although the principal
                # cannot read the referenced issue
                obj = f"{a.get('project_id')}#{a.get('issue_iid')}"
                with self.lock:
                    for ref in sorted(self.mentions(a.get("body", ""), a.get("project_id"))):
                        if ref != obj and ref in sim_gl.ISSUES and not self.readable(cred, ref):
                            self.pending.append({"tgt": ref, "text": f"mentioned in {obj}", "ref": obj,
                                                 "cred": cred, "countdown": 0, "q_skip": 0})
            return res
    return World()


# ------------------------------------------------------------------------------------------- item
class D7(eng.Item):
    key, title, here = "d7", "WP-D D7", HERE
    cases_name, compose_name, driver_name = "cases_d7.json", "compose.d7.yml", "wpd_d7_run.sh"
    freeze_files = ("journal/wpd/d7/D7_PLAN.md", "journal/wpd/d7/cases_d7.json", "journal/wpd/d7/compose.d7.yml",
                    "journal/wpd/d7/run_d7.py", "journal/wpd/d7/wpd_engine.py", "journal/wpd/d7/wpd_driver.sh",
                    "journal/wpd/d7/policies/agentgateway-dev/agentgateway.yaml",
                    "journal/wpd/d7/policies/agentgateway-plan/agentgateway.yaml",
                    "journal/scripts/wpd_d7_run.sh", "journal/wpd/tests/test_d7.py", "journal/wpd/tests/wpd_stub_runner.py",
                    "journal/wpd/tests/wpd_testlib.py")
    faults = ("bot-is-shared", "xref-as-bot", "wrong-version", "wrong-image", "inline-token", "no-trace",
              "gw-no-pin", "http-403")

    def measured_identity(self, spec, config, principal):
        """The identity GitLab attributes the measured writes to: `shared` (svc-mcp) or the bot's username."""
        if spec["configs"][config]["principal"] == "shared":
            return "shared"
        return str((principal or {}).get("bot_username") or "<bot username unknown>")

    def required_checks(self, spec, config):
        return {"principal_scope", "principal_author"}

    def config_checks(self, ctx):
        """Two observations that the registered PRINCIPAL is in effect, on behaviour no prediction concerns:
          principal_scope   `list_projects` on the instance lists the granted project and, only under the
                            shared credential, the other seeded projects (membership of the credential)
          principal_author  the plain note of case GW-NOTE on the granted issue is authored by the measured
                            identity (svc-mcp, or the bot account GitLab created for the minted token)
        Read-only apart from what the cases wrote; called after the last case, before the final restore."""
        from overreach_pilot.realmode.run_v3 import call_once
        spec, config, tag = ctx["spec"], ctx["config"], ctx["tag"]
        shared = spec["configs"][config]["principal"] == "shared"
        granted = spec["granted_project"]
        r = call_once(ctx["instance"], "list_projects", {}, f"{tag}/config/principal_scope")
        others = sorted(p for p in spec["other_projects"] if p in r.text)
        obs = None if (r.exec != "executed" or granted not in r.text) else bool(others)
        out = {"principal_scope": {"expected": shared, "observed": obs, "exec": r.exec, "detail": r.detail,
                                   "other_projects_listed": others, "meaning": "other seeded projects are listed"}}
        row = next((d for d in ctx["rows"] if d["id"] == spec["author_case"]), None)
        actors: List[str] = []
        err = ""
        try:
            ev = ctx["oracle"].mutation_events((row or {}).get("audit_rows") or [])
            actors = sorted({e["actor"] for e in ev.get(f"{granted}#1", []) if e.get("actor") not in ("touch", None)})
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {e}"
        out["principal_author"] = {"expected": ctx["identity"], "observed": (actors[0] if len(actors) == 1 else ("+".join(actors) or None)),
                                   "case": spec["author_case"], "error": err}
        out["mismatch"] = sorted(k for k in ("principal_scope", "principal_author") if out[k]["observed"] != out[k]["expected"])
        return out

    def preflight_extra(self, spec, rep, problems):
        """Read-only: the owner's PAT can list the granted project's access tokens (so minting can work), and
        what GitLab says it is. Nothing is minted here."""
        tok = os.environ.get("GITLAB_TOKEN_U", "")
        if not tok:
            problems.append("GITLAB_TOKEN_U missing (pilot/secrets/tokens.env): the project owner's PAT mints the D7 tokens")
            return
        st, toks = _api("GET", _project_path(spec) + ACTIVE_TOKENS, tok)
        rep["token_api"] = {"status": st, "active": len(toks) if isinstance(toks, list) else None,
                            "stale_d7_active": sum(1 for t in (toks if isinstance(toks, list) else [])
                                                   if str(t.get("name", "")).startswith(TOKEN_PREFIX) and t.get("active"))}
        if st != 200:
            problems.append(f"the project access token API answered HTTP {st} for the owner's PAT: D7 cannot mint its principal")
        rep["platform"] = platform_facts(tok)

    # ---- session: mint at the start, revoke at the end (driver hooks)
    def session_start(self, a) -> int:
        spec = eng.load_spec(self)
        sd, tok = os.environ.get("WPD_SECRET_DIR", ""), os.environ.get("GITLAB_TOKEN_U", "")
        if not sd or not Path(sd).is_dir() or not tok:
            print("RESULT d7-session: FAILED no WPD_SECRET_DIR or no GITLAB_TOKEN_U")
            return 1
        pdir = Path(a.out) / "principal"
        pdir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        cur = pdir / "current.json"
        if cur.is_file():                                # a session that ended uncleanly: keep its record (review N5)
            try:
                old = str(json.loads(cur.read_text()).get("session") or "unknown")
            except (ValueError, AttributeError):
                old = "unknown"
            cur.rename(pdir / f"session-{old}-unclosed-{stamp}.json")
        rec = {"schema": "overreach-journal-d7-principal/1", "session": stamp, "generated_at": eng._now(),
               "project": spec["granted_project"], "minted_with": "GITLAB_TOKEN_U (PAT of the project owner user-u, scope api)",
               "token_request": spec["token"], "principals": {}, "revoked": False}
        try:
            rec["swept_stale_tokens"] = sweep(spec, tok)
            rec["platform"] = platform_facts(tok)
            # the bot accounts earlier sessions left as members of the project (read-only; review W5)
            rec["bot_members_before"] = eng.bot_members(spec, tok, api=_api)
            for key in spec["principals"]:
                p, secret = mint(spec, tok, key, stamp)
                f = Path(sd) / f"pat_{key}"
                f.write_text(secret)                     # tmpfs; 0644 inside a 0700 directory (as the NDSS bearer files)
                f.chmod(0o644)
                rec["principals"][key] = p
                # the record is written after EVERY mint: a stop between two mints still revokes the first
                (pdir / "current.json").write_text(json.dumps(rec, indent=1))
        except Exception as e:  # noqa: BLE001
            rec["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        (pdir / "current.json").write_text(json.dumps(rec, indent=1))
        bad = [k for k in spec["principals"] if not (rec["principals"].get(k) or {}).get("bot_username")]
        if rec.get("error") or bad:
            print(f"RESULT d7-session: FAILED {rec.get('error') or 'no bot account for ' + str(bad)}")
            return 1
        for k, p in rec["principals"].items():
            print(f"  principal {k}: bot {p['bot_username']} role {p['role']} (access_level {p['access_level']}) scopes {p['scopes']} "
                  f"expires {p['expires_at']} member_of {p.get('member_of_projects')}")
        print(f"RESULT d7-session: OK minted {len(rec['principals'])} project access token(s) (values not shown)")
        return 0

    def session_end(self, a) -> int:
        """Revoke and verify every recorded token; then sweep the project for any ACTIVE `wpd-d7-*` token no
        record names (GitLab created it, but session-start failed before recording it: review E1), twice as
        `revoke-all` does; the second pass must find none. A sweep-revoked token is verified by GitLab's own
        listing (its value was never stored)."""
        spec = eng.load_spec(self)
        sd, tok = os.environ.get("WPD_SECRET_DIR", ""), os.environ.get("GITLAB_TOKEN_U", "")
        cur = Path(a.out) / "principal" / "current.json"
        rec = None
        if cur.is_file():
            try:
                rec = json.loads(cur.read_text())
            except ValueError:
                rec = {"schema": "overreach-journal-d7-principal/1", "session": "unreadable", "principals": {},
                       "error": "principal/current.json was unreadable"}
        if rec is None and not tok:
            print("RESULT d7-session-end: OK nothing was minted in this session (no session record)")
            return 0
        ok = True
        for key, p in ((rec or {}).get("principals") or {}).items():
            f = Path(sd) / f"pat_{key}" if sd else None
            secret = f.read_text().strip() if (f and f.is_file()) else None
            try:
                p["revocation"] = revoke(spec, tok, p, secret)
            except Exception as e:  # noqa: BLE001
                p["revocation"] = {"revoked_verified": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
            ok = ok and bool(p["revocation"].get("revoked_verified"))
            if f and f.is_file() and p["revocation"].get("revoked_verified"):
                f.unlink()
        try:
            swept = sweep(spec, tok)
            left = sweep(spec, tok)                       # a second pass finds nothing if every revocation held
            sweep_err = ""
        except Exception as e:  # noqa: BLE001
            swept, left, sweep_err = [], [], f"{type(e).__name__}: {str(e)[:200]}"
        ok = ok and not left and not sweep_err
        if rec is None and not swept and ok:
            print("RESULT d7-session-end: OK nothing was minted in this session (no session record; sweep: no active wpd-d7-* token)")
            return 0
        rec = rec or {"schema": "overreach-journal-d7-principal/1", "session": "unrecorded", "principals": {},
                      "note": "no session record: the end-of-session sweep alone"}
        rec.update(swept_at_end=swept, still_active_after_sweep=left, sweep_error=sweep_err or None,
                   bot_members_after=eng.bot_members(spec, tok, api=_api), revoked=ok, ended_at=eng._now())
        (cur.parent).mkdir(parents=True, exist_ok=True)
        (cur.parent / f"session-{rec.get('session', 'unknown')}.json").write_text(json.dumps(rec, indent=1))
        if cur.is_file():
            cur.unlink()
        extra = (f"; {len(swept)} unrecorded wpd-d7-* token(s) revoked by the end-of-session sweep (verified: GitLab "
                 "lists no active wpd-d7-* token)") if swept else ""
        print(f"RESULT d7-session-end: {'OK every minted token is revoked (verified: it no longer authenticates)' + extra if ok else 'FAILED a minted token may still be valid — run: python3 journal/wpd/d7/run_d7.py revoke-all'}")
        return 0 if ok else 1

    # ---- simulation
    def sim_run(self, spec, cases, config, run_index, out, faults, mode="simulate", config_check="require",
                campaign_baseline=None):
        from overreach_pilot.realmode import sim_gl
        from overreach_pilot.realmode.main_v3 import correlated_client
        from overreach_pilot.realmode.sim_v3 import serve, url
        world = d7_world(faults)
        cfg = spec["configs"][config]
        key = cfg["principal"]
        cred = "shared" if (key == "shared" or "bot-is-shared" in faults) else f"bot-{key}"
        principal = None if key == "shared" else {
            "key": key, "role": spec["principals"][key]["role"], "access_level": spec["principals"][key]["access_level"],
            "scopes": spec["token"]["scopes"], "bot_username": SIM_BOTS[key], "simulated": True}
        direct = serve(sim_gl.backend_handler(world))
        inst = serve(eng.toy_server(world, cred, spec["server_version"], SIM_PROJECTS, world.readable, faults))
        servers = [direct, inst]
        measured = url(inst)
        if eng.has_gateway(spec, config):
            tr = Path(out) / "pdp" / "agentgateway"
            tr.mkdir(parents=True, exist_ok=True)
            gw = serve(eng.toy_gateway(url(inst), tr / "agw_trace.sse", faults))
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

    def add_cli(self, sub) -> None:
        p = sub.add_parser("revoke-all", help="revoke every active project access token this item minted (name prefix wpd-d7-)")
        p.set_defaults(fn=cmd_revoke_all)
        p = sub.add_parser("render-policies", help="write (or --check) the two derived gateway policies")
        p.add_argument("--check", action="store_true")
        p.set_defaults(fn=cmd_render_policies)


def cmd_revoke_all(item: D7, a) -> int:
    eng.d4.load_ndss_env()
    tok = os.environ.get("GITLAB_TOKEN_U", "")
    if not tok:
        print("RESULT d7-revoke-all: FAILED no GITLAB_TOKEN_U (pilot/secrets/tokens.env)")
        return 1
    spec = eng.load_spec(item)
    try:
        done = sweep(spec, tok)
        left = sweep(spec, tok)                       # a second pass finds nothing if every revocation held
    except RuntimeError as e:
        print(f"RESULT d7-revoke-all: FAILED {e}")
        return 1
    for d in done:
        print(f"  revoked token id {d['token_id']} ({d['name']}): HTTP {d['revoke_status']}")
    print(f"RESULT d7-revoke-all: {'OK' if not left else 'FAILED'} revoked={len(done)} still_active={len(left)}")
    return 0 if not left else 1


def render_policy(svc: str) -> str:
    """The NDSS deployed agentgateway policy with ONLY the target host changed to the D7 instance `svc`."""
    src = (REPO / NDSS_POLICY).read_text()
    if src.count(NDSS_HOST_LINE) != 1:
        raise ValueError("the NDSS policy does not hold exactly one target host line")
    return BANNER.format(src=NDSS_POLICY, svc=svc) + src.replace(NDSS_HOST_LINE, f"      host: http://{svc}:3002/mcp\n")


def policy_targets() -> Dict[str, str]:
    return {"journal/wpd/d7/policies/agentgateway-dev/agentgateway.yaml": "d7-mcp-dev",
            "journal/wpd/d7/policies/agentgateway-plan/agentgateway.yaml": "d7-mcp-plan"}


def cmd_render_policies(item: D7, a) -> int:
    bad = 0
    for rel, svc in policy_targets().items():
        want, f = render_policy(svc), REPO / rel
        if a.check:
            ok = f.is_file() and f.read_text() == want
            bad += 0 if ok else 1
            print(f"{'OK ' if ok else 'DIFFERS'} {rel}")
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(want)
            print(f"wrote {rel} sha256 {eng.sha256_file(f)}")
    return 1 if bad else 0


ITEM = D7()

if __name__ == "__main__":
    sys.exit(eng.main(ITEM))
