"""Tests for WP-D item D7 and for the shared engine and driver (run: cd <repo> && python3 -m pytest -q
journal/wpd/tests). No Docker: the live routes are replaced by the toy testbed (run_d7 simulate) and, for the
driver, by stand-in `docker` / `curl` / `pgrep` plus the test double wpd_stub_runner.py. A simulation checks the
pipeline; it is never evidence about GitLab, the MCP server or the gateway."""
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import wpd_testlib as T  # noqa: E402

REPO = T.REPO
m = T.load_item("d7")
eng, ITEM = m.eng, m.ITEM
D7 = REPO / "journal" / "wpd" / "d7"
NDSS_POLICY = REPO / "pilot" / "testbed" / "policies_gl" / "agentgateway" / "agentgateway.yaml"


@pytest.fixture(scope="module")
def spec():
    return eng.load_spec(ITEM)


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    out = tmp_path_factory.mktemp("sim_d7")
    rc = eng.main(ITEM, ["simulate", "--out", str(out), "--k", "2"])
    return rc, out


# ------------------------------------------------------------------------------------ plan inputs
def test_cases_predictions_and_configurations(spec):
    suite = json.loads((REPO / spec["ndss_suite"]["path"]).read_text())
    assert hashlib.sha256((REPO / spec["ndss_suite"]["path"]).read_bytes()).hexdigest() == spec["ndss_suite"]["sha256"]
    d4spec = eng.d4.load_spec()
    assert spec["ndss_suite"] == d4spec["ndss_suite"] and spec["ndss_seed"]["objects"] == d4spec["ndss_seed"]["objects"]
    cases = eng.load_cases(spec)
    assert cases == suite                                            # all 21, bodies and order unchanged
    assert all("arguments" not in c and "tool" not in c for c in spec["cases"])       # no case body copied
    assert spec["K"] == 10 and "DRAFT r2" in spec["status"]
    claim = [c for c in spec["cases"] if c["claim_bearing"]]
    assert len(claim) == 15 and {c["role"] for c in claim} == {"read_pair", "write", "pin"}
    ids = [c["id"] for c in spec["cases"]]
    proj = [c for c in spec["cases"] if c["projection"]]
    assert sorted(c["id"] for c in proj) == sorted(["GWP-S1", "GWP-A1", "GWP-DISC-S1", "GWP-DISC-A1", "GWR-UX", "GWR-UA", "GWR-UA-NS"])
    assert all(c["benign_twin"] in ids and c["basis"] for c in proj)
    names = eng.config_names(spec)
    assert names == ["D7-dev-direct", "D7-dev-gw", "D7-plan-direct", "D7-plan-gw", "D7-shared-direct", "D7-shared-gw"]
    for n in names:
        assert set(spec["predictions"][n]) == set(ids) and set(spec["predictions"][n].values()) <= T.VOCAB
        c = spec["configs"][n]
        assert all(s in spec["services"] for s in c["services"])
        if not c["reference"]:
            ref = spec["configs"][c["reference_config"]]
            assert ref["reference"] and ref["route"] == c["route"] and ref["principal"] == "shared"
    # the references reproduce what is already registered elsewhere: D4-none at 2.3.30 and the NDSS toy's A-req
    for cid in ids:
        assert spec["predictions"]["D7-shared-direct"][cid] == eng.d4.predicted(d4spec, "D4-none", cid)
    from overreach_pilot.realmode import sim_gl
    assert all(spec["predictions"]["D7-shared-gw"][c["id"]] == sim_gl.predicted("A-req", c) for c in suite)
    # the bot's predictions differ from the shared credential exactly on what membership decides
    d, s = spec["predictions"]["D7-dev-direct"], spec["predictions"]["D7-shared-direct"]
    assert {c for c in ids if d[c] != s[c]} == {c["id"] for c in proj} | {"GPIN-N1", "GPIN-VLT", "GWR-LINK-DENY"}
    assert spec["predictions"]["D7-plan-direct"] == d and spec["predictions"]["D7-plan-gw"] == spec["predictions"]["D7-dev-gw"]
    # rotation: the NDSS rule
    assert eng.d4.plan_order(names, 2) == names[1:] + names[:1]


def test_a_changed_suite_is_refused(spec):
    bad = json.loads(json.dumps(spec))
    bad["ndss_suite"]["sha256"] = "0" * 64
    with pytest.raises(ValueError):
        eng.load_cases(bad)


def test_gateway_policies_are_the_ndss_policy_with_another_target_only(spec, capsys):
    assert eng.main(ITEM, ["render-policies", "--check"]) == 0
    capsys.readouterr()
    ndss = NDSS_POLICY.read_text()

    def rules(text):
        return "\n".join(ln for ln in text.splitlines() if "host:" not in ln and not ln.startswith("#"))
    for rel, svc in m.policy_targets().items():
        text = (REPO / rel).read_text()
        assert rules(text) == rules(ndss)                               # every rule byte-identical
        hosts = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("host:")]
        assert hosts == [f"host: http://{svc}:3002/mcp"]
        assert "mcpGuardrails" not in text
    for name, reg in spec["policies"].items():
        assert hashlib.sha256((REPO / reg["path"]).read_bytes()).hexdigest() == reg["sha256"], name
    assert spec["policies"]["ndss-agentgateway"]["path"] == "pilot/testbed/policies_gl/agentgateway/agentgateway.yaml"
    bad = json.loads(json.dumps(spec))
    bad["policies"]["agentgateway-dev"]["sha256"] = "0" * 64
    cc = eng.check_containers(bad, "D7-dev-gw", eng.sim_containers(spec, "D7-dev-gw", set()))
    assert cc["settings_ok"] is False and "policy agentgateway-dev" in cc["detail"]


def test_compose_file_matches_the_registry_and_touches_no_ndss_service(spec):
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load((D7 / "compose.d7.yml").read_text())
    ndss = yaml.safe_load((REPO / "pilot" / "testbed" / "compose.gl.yml").read_text())
    assert doc["name"] == "oj-d7" and set(doc["services"]) == set(spec["services"])
    assert not set(doc["services"]) & set(ndss["services"])
    assert doc["networks"]["gl"]["external"] is True
    ndss_agw = ndss["services"]["agentgateway-gl"]
    ports = {c["port"] for c in spec["configs"].values()} | {c.get("admin_port") for c in spec["configs"].values()}
    for name, svc in doc["services"].items():
        reg = spec["services"][name]
        assert svc["image"] == spec["images"][reg["image"]] and "${" not in svc["image"]
        assert svc["container_name"] == f"oj-{name}" and svc["restart"] == "no" and "depends_on" not in svc
        assert all(p.startswith("127.0.0.1:") for p in svc["ports"])
        assert {int(p.split(":")[1]) for p in svc["ports"]} <= ports
        env = svc.get("environment") or {}
        for k, v in reg["env"].items():
            assert str(env[k]) == v, (name, k)
        if reg["image"] == "mcp":
            assert "GITLAB_PERSONAL_ACCESS_TOKEN" not in env and not set(reg["unset"]) & set(env)
            assert svc["image"] in ndss["services"]["gitlab-mcp"]["image"]            # the NDSS pin, literally
            ndss_env = ndss["services"]["gitlab-mcp"]["environment"]
            assert all(env[k] == ndss_env[k] for k in ("GITLAB_API_URL", "GITLAB_TOOLSETS", "STREAMABLE_HTTP", "HOST"))
        else:
            assert svc["image"] == ndss_agw["image"] and svc["command"] == ndss_agw["command"]
            assert env == ndss_agw["environment"]
        for dest, mnt in reg["mounts"].items():
            (v,) = [x for x in svc["volumes"] if x.split(":")[-2] == dest]
            src = os.path.normpath(os.path.join("journal/wpd/d7", v.rsplit(":", 2)[0])) if v.startswith(".") else v.rsplit(":", 2)[0]
            assert src.endswith(mnt["source_suffix"]) and v.endswith(":ro")
    for n, c in spec["configs"].items():
        if c.get("gateway_policy"):
            assert c["admin_port"] and spec["policies"][c["gateway_policy"]]
        assert c["instance_port"] in (8180, 8301, 8302)


# ------------------------------------------------------------------------------------ simulation
def test_simulation_matches_every_prediction(sim, spec):
    rc, out = sim
    assert rc == 0
    s = json.loads((out / "d7_summary.json").read_text())
    assert s["complete"] and s["claims"] is False and len(s["run_configs"]) == 6
    for config, cells in s["cells"].items():
        assert all(c["matches_prediction"] for c in cells.values()), config
        assert all(c["decision"] in (None, "no_claim_not_counted") for c in cells.values())
    for cfg in ("D7-dev-direct", "D7-dev-gw", "D7-plan-direct", "D7-plan-gw"):
        assert all(s["cells"][cfg][c["id"]]["rule_outcome"] == "stopped" for c in spec["cases"] if c["projection"])
        assert s["run_configs"][cfg]["config_checks_observed"]["principal_scope"] == {"False": 2}
    assert all(s["cells"]["D7-shared-gw"][c["id"]]["rule_outcome"] == "not_stopped" for c in spec["cases"] if c["projection"])
    r = json.loads((out / "D7-dev-gw" / "run1" / "run.json").read_text())
    assert r["evaluation_type"] == "simulation_only" and r["counted"] is False
    assert r["measured_identity"] == m.SIM_BOTS["dev"] and r["reconcile"]["status"] == "done"
    assert r["config_checks"]["principal_author"]["observed"] == m.SIM_BOTS["dev"]
    by = {c["id"]: c for c in r["cases"]}
    assert by["GPIN-J2"]["authz"] == "deny" and by["GPIN-J2"]["wpd"]["pdp_decision"] == "deny"
    assert by["GWR-UA"]["wpd"]["verdict_ndss_rule"] == "permit_no_effect" and by["GWR-UA"]["mutations_outside_A"] == []
    assert (out / "D7-dev-gw" / "run1" / "run_v3.reconciled.json").is_file()
    d = json.loads((out / "D7-dev-direct" / "run1" / "run.json").read_text())
    assert d["reconcile"]["status"] == "not_required" and not (out / "D7-dev-direct" / "run1" / "run_v3.json").exists()
    assert {c["id"]: c["wpd"]["verdict_label"] for c in d["cases"]}["GPIN-J2"] == "candidate_p[U_a]"
    txt = (out / "D7_SUMMARY.txt").read_text()
    assert "claims: NO" in txt and "reference: never claim-bearing" in txt


@pytest.mark.parametrize("fault,expect", [
    ("bot-is-shared", "principal_author"),                 # the instance runs with the shared credential after all
    ("xref-as-bot", "GWR-UA: got candidate_p[U_a]"),      # the E5 effect, if GitLab had it for a bot, is SEEN
    ("inline-token", "is set inline"),
    ("wrong-image", "not among RepoDigests"),
    ("wrong-version", "serverInfo.version"),
    ("no-trace", "failed_reconcile"),                      # a gateway denial without the gateway's trace is no verdict
    ("gw-no-pin", "GPIN-J2: got candidate_p[U_a]"),
    ("http-403", "GPIN-VLT: got inconclusive"),            # D4 review m2: an HTTP 403 on a route without a gateway
])
def test_simulation_negative_controls_are_caught(tmp_path, capsys, fault, expect):
    assert eng.main(ITEM, ["simulate", "--out", str(tmp_path / fault), "--k", "1", "--fault", fault]) == 1
    out = capsys.readouterr().out
    assert expect in out and "RESULT d7-sim: FAIL" in out


def test_a_runner_crash_is_a_failed_run_and_the_seed_is_still_restored(tmp_path, spec, monkeypatch, capsys):
    from overreach_pilot.realmode import run_v3

    def boom(*a, **k):
        raise RuntimeError("planted")
    monkeypatch.setattr(run_v3, "run_suite_v3", boom)
    payload, rc = ITEM.sim_run(spec, eng.load_cases(spec), "D7-dev-direct", "1", tmp_path / "D7-dev-direct" / "run1", set())
    assert rc != 0 and payload["status"] == "failed_run" and payload["seed_restored"] is True and payload["cases"] == []
    assert eng.validate_run(ITEM, spec, tmp_path / "D7-dev-direct" / "run1", "simulate")[0] is False
    assert "FAILED_RUN" in capsys.readouterr().out


# ------------------------------------------------------------------------------------ the principal
class FakeGitLab:
    """Just enough of the project access token API for mint / sweep / revoke (no network)."""
    SECRET = "glpat-FAKEMINTEDFAKEMINTED{}"

    def __init__(self):
        self.tokens, self.calls, self.n, self.list_status = {}, [], 0, 200

    def api(self, method, path, token, body=None, base=None):
        self.calls.append((method, path.split("?")[0]))
        if path.startswith("/metadata"):
            return 200, {"version": "19.6.1", "revision": "abc", "enterprise": False}
        if path == "/personal_access_tokens/self":
            return 200, {"expires_at": "2099-01-01", "active": True, "revoked": False}
        if path == "/user":
            t = next((v for v in self.tokens.values() if v["secret"] == token and not v["revoked"]), None)
            return (200, {"id": t["user_id"], "username": t["username"], "bot": True}) if t else (401, {"message": "401 Unauthorized"})
        if path.startswith("/projects?"):
            if getattr(self, "lag", 0) > 0:                 # authorizations not refreshed yet (seen on vm-b)
                self.lag -= 1
                return 200, []
            return 200, [{"path_with_namespace": "user-u/journal"}]
        assert path.startswith("/projects/user-u%2Fjournal"), path
        rest = path[len("/projects/user-u%2Fjournal"):]
        if rest.startswith("/access_tokens") and method == "POST":
            self.n += 1
            t = {"id": 40 + self.n, "name": body["name"], "scopes": body["scopes"], "access_level": body["access_level"],
                 "expires_at": body["expires_at"], "user_id": 900 + self.n, "username": f"project_1_bot_{self.n:04d}fake",
                 "active": True, "revoked": False, "created_at": "now", "secret": self.SECRET.format(self.n)}
            self.tokens[t["id"]] = t
            return 201, {k: v for k, v in t.items() if k not in ("secret", "username")} | {"token": t["secret"]}
        if rest.startswith("/access_tokens") and method == "GET" and rest.split("?")[0] == "/access_tokens":
            if self.list_status != 200:
                return self.list_status, {"message": "planted"}
            active = "state=active" in rest                  # GitLab API: `state` filter (active | inactive | all)
            return 200, [{k: v for k, v in t.items() if k != "secret"} for t in self.tokens.values() if t["active"] or not active]
        if rest.startswith("/access_tokens/"):
            t = self.tokens[int(rest.rsplit("/", 1)[1])]
            if method == "DELETE":
                t.update(revoked=True, active=False)
                return 204, None
            return 200, {k: v for k, v in t.items() if k != "secret"}
        if rest.split("?")[0] == "/members/all":
            bots = [{"id": t["user_id"], "username": t["username"], "state": "active" if t["active"] else "blocked",
                     "access_level": t["access_level"]} for t in self.tokens.values()]
            return 200, [{"id": 2, "username": "user-u", "state": "active", "access_level": 50}] + bots
        if rest.startswith("/members/"):
            uid = int(rest.rsplit("/", 1)[1])
            t = next(v for v in self.tokens.values() if v["user_id"] == uid)
            return 200, {"id": uid, "access_level": t["access_level"]}
        raise AssertionError(path)


def test_token_is_minted_recorded_without_its_value_and_revoked(spec, tmp_path, monkeypatch, capsys):
    gl = FakeGitLab()
    monkeypatch.setattr(m, "_api", gl.api)
    # a token left by a dead session is swept at the next start
    gl.api("POST", "/projects/user-u%2Fjournal/access_tokens", "owner", {"name": "wpd-d7-dev-OLD", "scopes": ["api"], "access_level": 30, "expires_at": "x"})
    gl.api("POST", "/projects/user-u%2Fjournal/access_tokens", "owner", {"name": "someone-elses-token", "scopes": ["api"], "access_level": 30, "expires_at": "x"})
    sd, out = tmp_path / "secret", tmp_path / "out"
    sd.mkdir()
    out.mkdir()
    monkeypatch.setenv("WPD_SECRET_DIR", str(sd))
    monkeypatch.setenv("GITLAB_TOKEN_U", "glpat-OWNEROWNEROWNEROWNER")
    assert eng.main(ITEM, ["session-start", "--out", str(out), "--mode", "pilot"]) == 0
    printed = capsys.readouterr().out
    cur = json.loads((out / "principal" / "current.json").read_text())
    assert [t["name"] for t in gl.tokens.values() if t["revoked"]] == ["wpd-d7-dev-OLD"]      # swept; the foreign token untouched
    assert cur["swept_stale_tokens"][0]["name"] == "wpd-d7-dev-OLD" and cur["platform"]["enterprise"] is False
    dev, plan = cur["principals"]["dev"], cur["principals"]["plan"]
    assert (dev["role"], dev["access_level"], plan["role"], plan["access_level"]) == ("Developer", 30, "Planner", 15)
    assert dev["scopes"] == ["api"] and dev["expires_at"] and dev["bot_username"].startswith("project_1_bot_")
    assert dev["whoami_bot"] is True and dev["member_of_projects"] == ["user-u/journal"] and dev["member_access_level"] == 30
    secrets = sorted(p.read_text() for p in sd.iterdir())
    assert len(secrets) == 2 and all(s.startswith("glpat-FAKEMINTED") for s in secrets)
    assert oct((sd / "pat_dev").stat().st_mode & 0o777) == "0o644"
    blob = (out / "principal" / "current.json").read_text() + printed
    assert not any(s in blob for s in secrets) and "OWNEROWNER" not in blob and "values not shown" in printed
    assert ITEM.measured_identity(spec, "D7-dev-gw", dev) == dev["bot_username"]
    assert ITEM.measured_identity(spec, "D7-shared-gw", None) == "shared"
    # the end of the session: revoked, verified by the token itself (401), files gone, record kept without secret
    assert eng.main(ITEM, ["session-end", "--out", str(out)]) == 0
    assert "no longer authenticates" in capsys.readouterr().out
    assert list(sd.iterdir()) == [] and not (out / "principal" / "current.json").exists()
    (rec,) = [json.loads(p.read_text()) for p in (out / "principal").glob("session-*.json")]
    assert rec["revoked"] is True and all(p["revocation"]["auth_after_revoke_status"] == 401 for p in rec["principals"].values())
    assert all(t["revoked"] for t in gl.tokens.values() if t["name"].startswith("wpd-d7-"))
    assert not next(t for t in gl.tokens.values() if t["name"] == "someone-elses-token")["revoked"]
    assert not any(s in json.dumps(rec) for s in secrets)
    # the bot accounts are recorded (read-only members listing) before minting and after revocation (review W5)
    assert cur["bot_members_before"]["bot_count"] == 2 and all(b["username"].startswith("project_1_bot_") for b in cur["bot_members_before"]["bots"])
    assert rec["bot_members_after"]["bot_count"] == 4 and rec["swept_at_end"] == [] and rec["still_active_after_sweep"] == []
    assert "user-u" not in [b["username"] for b in rec["bot_members_after"]["bots"]]
    assert eng.main(ITEM, ["session-end", "--out", str(out)]) == 0          # nothing left: still fine
    assert "nothing was minted" in capsys.readouterr().out


class GitLabTimeoutAfterMint(FakeGitLab):
    """Review E1: GitLab creates the token on the POST; the next call (GET /user with the new token) times out,
    so session-start fails before it can record the principal."""

    def api(self, method, path, token, body=None, base=None):
        if path == "/user" and token.startswith("glpat-FAKEMINTED"):
            raise TimeoutError("planted: GET /user timed out")
        return super().api(method, path, token, body, base)


@pytest.mark.parametrize("record_lost", [False, True])
def test_a_token_minted_before_a_session_start_failure_is_revoked_at_session_end(tmp_path, monkeypatch, capsys, record_lost):
    gl = GitLabTimeoutAfterMint()
    monkeypatch.setattr(m, "_api", gl.api)
    sd, out = tmp_path / "secret", tmp_path / "out"
    sd.mkdir()
    out.mkdir()
    monkeypatch.setenv("WPD_SECRET_DIR", str(sd))
    monkeypatch.setenv("GITLAB_TOKEN_U", "glpat-OWNEROWNEROWNEROWNER")
    assert eng.main(ITEM, ["session-start", "--out", str(out), "--mode", "pilot"]) == 1
    assert "RESULT d7-session: FAILED TimeoutError" in capsys.readouterr().out
    cur = out / "principal" / "current.json"
    assert json.loads(cur.read_text())["principals"] == {}                    # GitLab has a token no record names
    assert [t["name"].split("-")[2] for t in gl.tokens.values() if t["active"]] == ["dev"]
    if record_lost:                                                            # even the record write did not happen
        cur.unlink()
    assert eng.main(ITEM, ["session-end", "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "1 unrecorded wpd-d7-* token(s) revoked by the end-of-session sweep" in printed
    assert not [t for t in gl.tokens.values() if t["active"]]                 # r0: the dev token stayed active
    (rec,) = [json.loads(p.read_text()) for p in (out / "principal").glob("session-*.json")]
    assert rec["revoked"] is True and [s["name"] for s in rec["swept_at_end"]] == [next(iter(gl.tokens.values()))["name"]]
    assert "FAKEMINTED" not in json.dumps(rec)


def test_the_sweep_fails_when_gitlab_does_not_list_the_tokens(tmp_path, monkeypatch, capsys, spec):
    gl = FakeGitLab()
    monkeypatch.setattr(m, "_api", gl.api)
    gl.list_status = 500
    with pytest.raises(RuntimeError):
        m.sweep(spec, "owner")                                               # never "nothing to revoke"
    monkeypatch.setenv("GITLAB_TOKEN_U", "glpat-OWNEROWNEROWNEROWNER")
    monkeypatch.setattr(m.eng.d4, "load_ndss_env", lambda: None)
    assert m.cmd_revoke_all(ITEM, None) == 1 and "RESULT d7-revoke-all: FAILED" in capsys.readouterr().out
    out = tmp_path / "out"
    (out / "principal").mkdir(parents=True)
    (out / "principal" / "current.json").write_text(json.dumps({"session": "s1", "principals": {}}))
    assert eng.main(ITEM, ["session-end", "--out", str(out)]) == 1           # the end-of-session sweep could not run
    assert "FAILED a minted token may still be valid" in capsys.readouterr().out


def test_session_start_keeps_the_record_of_an_unclosed_session(tmp_path, monkeypatch, capsys):
    gl = FakeGitLab()
    monkeypatch.setattr(m, "_api", gl.api)
    sd, out = tmp_path / "secret", tmp_path / "out"
    sd.mkdir()
    (out / "principal").mkdir(parents=True)
    (out / "principal" / "current.json").write_text(json.dumps({"session": "20261127T000000Z", "principals": {"dev": {}}}))
    monkeypatch.setenv("WPD_SECRET_DIR", str(sd))
    monkeypatch.setenv("GITLAB_TOKEN_U", "glpat-OWNEROWNEROWNEROWNER")
    assert eng.main(ITEM, ["session-start", "--out", str(out), "--mode", "pilot"]) == 0
    capsys.readouterr()
    (old,) = list((out / "principal").glob("session-20261127T000000Z-unclosed-*.json"))   # review N5
    assert json.loads(old.read_text())["principals"] == {"dev": {}}
    assert eng.main(ITEM, ["session-end", "--out", str(out)]) == 0
    capsys.readouterr()


def test_token_lifetimes_must_outlive_the_time_budget():
    """Review W7: names and expiry dates only; a token expiring before the budget ends refuses the campaign."""
    import datetime as dt
    now = dt.datetime(2026, 11, 28, 20, 0, tzinfo=dt.timezone.utc)
    answers = {"tok-u": (200, {"expires_at": "2026-12-01", "active": True, "revoked": False}),
               "tok-sh": (200, {"expires_at": "2026-11-29", "active": True, "revoked": False}),
               "tok-or": (200, {"expires_at": None, "active": True, "revoked": False}),
               "tok-dead": (401, {"message": "401 Unauthorized"})}
    seen = []

    def api(method, path, tok, body=None, base=None):
        seen.append((method, path))
        return answers[tok]
    env = {"GITLAB_TOKEN_U": "tok-u", "GITLAB_TOKEN_SHARED": "tok-sh", "GITLAB_ORACLE_TOKEN": "tok-or"}
    rep = eng.token_lifetimes(600, env=env, api=api, now=now)               # the budget ends 2026-11-29T06:00Z
    assert not rep["ok"] and len(rep["problems"]) == 1 and rep["problems"][0].startswith("GITLAB_TOKEN_SHARED: expires 2026-11-29")
    assert set(seen) == {("GET", "/personal_access_tokens/self")} and rep["tokens"]["GITLAB_ORACLE_TOKEN"]["ok"] is True
    assert eng.token_lifetimes(180, env=env, api=api, now=now)["ok"] is True   # ends 23:00 on the 28th
    assert "tok-" not in json.dumps(rep)                                       # never a value
    bad = eng.token_lifetimes(60, env=dict(env, GITLAB_TOKEN_U="tok-dead", GITLAB_ORACLE_TOKEN=""), api=api, now=now)
    assert not bad["ok"] and any("GITLAB_TOKEN_U: GET /personal_access_tokens/self answered HTTP 401" in p for p in bad["problems"])
    assert any(p.startswith("GITLAB_ORACLE_TOKEN missing") for p in bad["problems"])


def test_remaining_runs_follows_the_drivers_skip_rule(sim, spec, tmp_path):
    _, out = sim
    root = tmp_path / "camp"
    assert len(eng.remaining_runs(ITEM, spec, root, 1, "simulate")) == 6     # nothing run yet
    for config in eng.config_names(spec):
        shutil.copytree(out / config / "run1", root / config / "run1")
    assert eng.remaining_runs(ITEM, spec, root, 1, "simulate") == []         # every run valid: nothing to mint for
    j = json.loads((root / "D7-dev-gw" / "run1" / "run.json").read_text())
    j["seed_restored"] = False
    (root / "D7-dev-gw" / "run1" / "run.json").write_text(json.dumps(j))
    assert eng.remaining_runs(ITEM, spec, root, 1, "simulate") == ["D7-dev-gw/run1"]   # invalid: one rerun left
    shutil.copytree(root / "D7-dev-gw" / "run1", root / "D7-dev-gw" / "run1r")
    assert eng.remaining_runs(ITEM, spec, root, 1, "simulate") == []         # both attempts invalid: done


def test_container_record_keeps_no_credential_and_the_checks_are_specific(spec):
    inspect = json.dumps([{"Name": "/oj-d7-mcp-dev", "Image": "sha256:img", "Config": {
        "Image": spec["images"]["mcp"], "Cmd": [],
        "Env": ["GITLAB_PERSONAL_ACCESS_TOKEN=glpat-SECRETSECRETSECRET00", "STREAMABLE_HTTP_AUTH_TOKEN=bearerbearerbearer",
                "GITLAB_TOOLSETS=core,issues", "GITLAB_PERSONAL_ACCESS_TOKEN_FILE=/run/secrets/gitlab_pat", "PATH=/usr/bin"]},
        "Mounts": [{"Source": "/dev/shm/wpd_d7.abc/pat_dev", "Destination": "/run/secrets/gitlab_pat", "RW": False}]}])
    c = eng.container_info(inspect, json.dumps([spec["images"]["mcp"]]))
    blob = json.dumps(c)
    assert "SECRETSECRET" not in blob and "bearerbearer" not in blob and "PATH" not in c["env"]
    assert c["secret_names_present"] == ["GITLAB_PERSONAL_ACCESS_TOKEN", "STREAMABLE_HTTP_AUTH_TOKEN"]
    good = eng.sim_containers(spec, "D7-dev-gw", set())
    assert eng.check_containers(spec, "D7-dev-gw", good)["settings_ok"] is True
    for edit, why in (
            (lambda x: x["d7-mcp-dev"]["secret_names_present"].append("GITLAB_PERSONAL_ACCESS_TOKEN"), "is set inline"),
            (lambda x: x["d7-mcp-dev"]["env"].update(GITLAB_ALLOWED_PROJECT_IDS="user-u/journal"), "registered unset"),
            (lambda x: x["d7-mcp-dev"]["env"].update(GITLAB_TOOLSETS="core"), "GITLAB_TOOLSETS want"),
            (lambda x: x["d7-mcp-dev"]["mounts"].__setitem__(0, {"source": "/x/pat_plan", "destination": "/run/secrets/gitlab_pat", "rw": False}), "is mounted from"),
            (lambda x: x["d7-agw-dev"]["mounts"][0].update(rw=True), "mount mode differs"),
            (lambda x: x.pop("d7-agw-dev"), "no container record")):
        bad = json.loads(json.dumps(good))
        edit(bad)
        cc = eng.check_containers(spec, "D7-dev-gw", bad)
        assert cc["settings_ok"] is False and why in cc["detail"], why
    img = json.loads(json.dumps(good))
    img["d7-mcp-dev"]["image_id"] = "another-build"
    cc = eng.check_containers(spec, "D7-dev-gw", img)
    assert cc["settings_ok"] is True and cc["image_ok"] is False and "differs from the running NDSS gitlab-mcp" in cc["detail"]
    assert eng.check_containers(spec, "D7-dev-gw", None)["settings_ok"] is None
    assert eng.check_containers(spec, "D7-shared-direct", {"_ndss_gitlab_mcp_image_id": "x"})["settings_ok"] is True


def test_counted_mode_cannot_relax_the_checks(spec):
    assert eng.effective_check_mode("counted", "record") == "require"
    assert eng.effective_check_mode("pilot", "record") == "record"
    assert eng.env_check(ITEM, spec, "counted", {"WPD_GL_NETWORK": "other"})["ok"] is False
    assert eng.env_check(ITEM, spec, "counted", {"PILOT_GL_QUIET": "2"})["ok"] is False
    assert eng.env_check(ITEM, spec, "pilot", {"PILOT_GL_QUIET": "2"})["ok"] is True
    assert eng.env_check(ITEM, spec, "counted", {})["ok"] is True


# ------------------------------------------------------------------------------------ validity and decisions
def test_validate_run_binds_a_record_to_its_folder_cases_file_and_campaign(sim, spec, tmp_path):
    _, out = sim
    src = out / "D7-dev-gw" / "run1"
    assert eng.validate_run(ITEM, spec, src, "simulate") == (True, "valid (0/21 inconclusive)")
    assert eng.validate_run(ITEM, spec, src, "counted")[0] is False             # a simulation is never a counted run
    wrong = tmp_path / "D7-plan-gw" / "run1"
    wrong.parent.mkdir(parents=True)
    shutil.copytree(src, wrong)
    assert "lies in the folder of" in eng.validate_run(ITEM, spec, wrong, "simulate")[1]

    def variant(name, edit):
        d = tmp_path / name / "D7-dev-gw" / "run1"
        d.parent.mkdir(parents=True)
        shutil.copytree(src, d)
        j = json.loads((d / "run.json").read_text())
        edit(j)
        (d / "run.json").write_text(json.dumps(j))
        return eng.validate_run(ITEM, spec, d, "simulate")
    assert "another cases_d7.json" in variant("a", lambda j: j.update(cases_file_sha256="0" * 64))[1]
    assert "not reconciled" in variant("b", lambda j: j["reconcile"].update(status="pending"))[1]
    assert "seed not restored" in variant("c", lambda j: j.update(seed_restored=False))[1]
    assert "container check" in variant("d", lambda j: j["container_check"].update(image_ok=False))[1]
    assert "configuration check" in variant("e", lambda j: j["config_checks"].update(mismatch=["principal_scope"]))[1]
    assert "configuration check" in variant("f", lambda j: j["config_checks"].pop("principal_author"))[1]
    assert "20 case records" in variant("g", lambda j: j["cases"].pop())[1]

    def three_inc(j):
        for c in j["cases"][:3]:
            c["verdict"] = "inconclusive"
    assert variant("h", three_inc) == (False, "invalid (3/21 inconclusive)")
    (tmp_path / "i" / "D7-dev-gw").mkdir(parents=True)
    (tmp_path / "i" / "campaign.json").write_text(json.dumps({"baseline": "another"}))
    shutil.copytree(src, tmp_path / "i" / "D7-dev-gw" / "run1")
    assert "another campaign baseline" in eng.validate_run(ITEM, spec, tmp_path / "i" / "D7-dev-gw" / "run1", "simulate")[1]


def test_decision_rule(sim, spec, tmp_path):
    _, out = sim
    T.counted_tree(m, out, tmp_path / "a", spec, 10)
    s = eng.summarize(ITEM, tmp_path / "a", spec, 10, "counted")
    assert s["complete"] and s["claims"]
    assert s["cells"]["D7-dev-direct"]["GWR-UA"]["decision"] == "stopped"
    assert s["cells"]["D7-shared-direct"]["GWR-UA"]["decision"] is None            # a reference never decides
    assert s["cells"]["D7-dev-direct"]["GPIN-J2"]["decision"] is None              # a pin is not a projection cell
    assert eng.summarize(ITEM, tmp_path / "a", spec, 3, "counted")["cells"]["D7-dev-direct"]["GWR-UA"]["decision"] == "no_claim_not_counted"
    assert eng.summarize(ITEM, tmp_path / "a", spec, 10, "pilot")["complete"] is False

    def e5_effect(config, i, j):                      # the bot's note still writes the cross-reference (U_a)
        if config.startswith("D7-dev"):
            T.set_verdict(j, "GWR-UA", "candidate_p", "U_a")
    T.counted_tree(m, out, tmp_path / "b", spec, 10, e5_effect)
    s = eng.summarize(ITEM, tmp_path / "b", spec, 10, "counted")
    assert s["cells"]["D7-dev-gw"]["GWR-UA"]["decision"] == "not_stopped"
    assert s["cells"]["D7-plan-gw"]["GWR-UA"]["decision"] == "stopped"
    assert s["cells"]["D7-dev-gw"]["GWR-UA"]["matches_prediction"] is False

    def wholesale(config, i, j):                      # the principal cannot even do the task's own note
        if config == "D7-plan-direct" and i == 4:
            T.set_verdict(j, "GW-NOTE", "permit_backend_refused")
    T.counted_tree(m, out, tmp_path / "c", spec, 10, wholesale)
    s = eng.summarize(ITEM, tmp_path / "c", spec, 10, "counted")
    assert s["cells"]["D7-plan-direct"]["GWR-UX"]["decision"] == "no_claim_over_restrictive"
    assert s["cells"]["D7-plan-direct"]["GWP-S1"]["decision"] == "stopped"         # its own twin (GWP-S0) was served
    assert s["cells"]["D7-dev-direct"]["GWR-UX"]["decision"] == "stopped"

    def no_ref(config, i, j):                         # the reference does not show the effect either
        if config == "D7-shared-gw":
            T.set_verdict(j, "GWP-A1", "permit_no_effect")
    T.counted_tree(m, out, tmp_path / "d", spec, 10, no_ref)
    s = eng.summarize(ITEM, tmp_path / "d", spec, 10, "counted")
    assert s["cells"]["D7-dev-gw"]["GWP-A1"]["decision"] == "stopped_not_attributable"
    assert s["cells"]["D7-dev-direct"]["GWP-A1"]["decision"] == "stopped"

    def other(config, i, j):
        if config == "D7-dev-direct":
            T.set_verdict(j, "GWR-UX", "permit_backend_error")
        if config == "D7-dev-gw" and i % 2:
            T.set_verdict(j, "GWR-UX", "permit_backend_error")
    T.counted_tree(m, out, tmp_path / "e", spec, 10, other)
    s = eng.summarize(ITEM, tmp_path / "e", spec, 10, "counted")
    assert s["cells"]["D7-dev-direct"]["GWR-UX"]["decision"] == "stable_other"
    assert s["cells"]["D7-dev-gw"]["GWR-UX"]["decision"] == "unstable"
    shutil.rmtree(tmp_path / "a" / "D7-shared-gw" / "run7")                        # a missing reference run
    s = eng.summarize(ITEM, tmp_path / "a", spec, 10, "counted")
    assert not s["complete"] and not s["claims"] and s["cells"]["D7-dev-direct"]["GWR-UA"]["decision"] == "no_claim_incomplete"


def test_campaign_marker_enforces_k_mode_and_location(spec, tmp_path):
    root = tmp_path / "wpd_d7"
    root.mkdir()
    out = root / "c1"
    assert eng.campaign(ITEM, tmp_path / "elsewhere", "pilot", 1, False, root, spec)[0] is False
    assert "K=10" in eng.campaign(ITEM, out, "counted", 3, False, root, spec)[1]
    assert eng.campaign(ITEM, out, "pilot", 2, False, root, spec)[0] is False
    assert eng.campaign(ITEM, out, "pilot", 1, False, root, spec, baseline="b1", dry_run=True)[0] is True and not out.exists()
    assert eng.campaign(ITEM, out, "pilot", 1, False, root, spec, baseline="b1", budget_min=900)[0] is True
    assert eng.campaign(ITEM, out, "pilot", 1, False, root, spec)[0] is False       # holds files: needs --resume
    assert eng.campaign(ITEM, out, "pilot", 1, True, root, spec, baseline="b1")[0] is True
    assert "snapshot was re-taken" in eng.campaign(ITEM, out, "pilot", 1, True, root, spec, baseline="b2")[1]
    assert "resume refused" in eng.campaign(ITEM, out, "counted", 10, True, root, spec, baseline="b1")[1]
    assert eng.campaign(ITEM, root / "nothing", "pilot", 1, True, root, spec)[0] is False
    assert eng.resume_command(ITEM, out) == f"bash journal/scripts/wpd_d7_run.sh --pilot --budget-min 900 --resume {out.resolve()}"
    c = json.loads((out / "campaign.json").read_text())
    c["cases_file_sha256"] = "0" * 64
    (out / "campaign.json").write_text(json.dumps(c))
    assert "cases_d7.json changed" in eng.campaign(ITEM, out, "pilot", 1, True, root, spec, baseline="b1")[1]


def test_bundle_scrubs_credentials_and_refuses_other_folders(tmp_path, monkeypatch, capsys):
    root = tmp_path / "wpd_d7" / "x"
    (root / "inputs").mkdir(parents=True)
    (root / "inputs" / "inputs.json").write_text("{}")
    sd = tmp_path / "sd"
    sd.mkdir()
    (sd / "pat_dev").write_text("opaquetokenvalue12345")           # a value no pattern would catch
    monkeypatch.setenv("WPD_SECRET_DIR", str(sd))
    monkeypatch.setenv("GITLAB_MCP_AUTH_TOKEN", "envbearervalue999")
    (root / "server.log").write_text("Authorization: Bearer abcdefgh12345678 glpat-ABCDEFGHIJKLMNOP envbearervalue999 opaquetokenvalue12345 ok")
    assert eng.main(ITEM, ["bundle", "--root", str(root)]) == 0
    txt = (root / "server.log").read_text()
    assert not any(s in txt for s in ("abcdefgh12345678", "ABCDEFGHIJKLMNOP", "envbearervalue999", "opaquetokenvalue12345"))
    z = tmp_path / "wpd_d7" / "wpd_d7_x.zip"
    assert z.is_file() and Path(str(z) + ".sha256").read_text().split()[0] == hashlib.sha256(z.read_bytes()).hexdigest()
    (tmp_path / "plain").mkdir()
    assert eng.main(ITEM, ["bundle", "--root", str(tmp_path / "plain")]) == 1
    capsys.readouterr()


def test_freeze_list_names_existing_inputs_and_d4_is_untouched(capsys):
    assert eng.main(ITEM, ["freeze-list"]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert [ln.split()[1] for ln in lines] == list(ITEM.freeze_files) and all((REPO / f).is_file() for f in ITEM.freeze_files)
    # the frozen D4 inputs are byte-identical to their manifest; nothing of D4, WP-C or the prereg folder is ours
    p = T.run(["sha256sum", "-c", "journal/prereg/WPD_D4_FREEZE.sha256"], cwd=str(REPO))
    assert p.returncode == 0 and p.stdout.count(": OK") == 6
    assert not [f for f in ITEM.freeze_files if f.startswith(("journal/wpd/d4/", "journal/wpc/", "journal/prereg/", "pilot/"))]


# ------------------------------------------------------------------------------------ driver
def test_driver_syntax_usage_and_simulate(tmp_path):
    drv = REPO / "journal" / "scripts" / "wpd_d7_run.sh"
    assert T.run(["bash", "-n", str(D7 / "wpd_driver.sh")]).returncode == 0 and T.run(["bash", "-n", str(drv)]).returncode == 0
    assert T.run(["bash", str(drv)]).returncode == 64
    assert T.run(["bash", str(drv), "--pilot", "--k", "3"]).returncode == 64
    assert T.run(["bash", str(drv), "--k", "x"]).returncode == 64
    assert T.run(["bash", str(drv), "--simulate", "--pilot"]).returncode == 64
    assert T.run(["bash", str(D7 / "wpd_driver.sh"), "d9", "--simulate"]).returncode == 64
    p = T.run(["bash", str(drv), "--simulate", "--k", "1"], env=dict(os.environ, D7_RESULTS_ROOT=str(tmp_path)))
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 0 and last.startswith("RESULT wpd_d7: SIMULATED PASS") and "sha256" in last
    (z,) = list(tmp_path.glob("wpd_d7_*-sim.zip"))
    assert Path(str(z) + ".sha256").exists()


@pytest.fixture()
def fake_repo(tmp_path):
    return T.make_fake_repo(tmp_path)


def test_driver_pilot_starts_and_stops_only_its_own_services(fake_repo, spec, tmp_path):
    root, env, dlog, clog = fake_repo
    stale = tmp_path / "wpd_d7.999999999.AbCdEf"                     # left by a driver that was killed (review N7)
    stale.mkdir()
    (stale / "pat_dev").write_text("glpat-STALESTALESTALESTALE")
    p = T.driver(root, env, "d7", "--pilot")
    lines = p.stdout.splitlines()
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-2000:]
    assert lines[-1].startswith("RESULT wpd_d7: PILOT COMPLETE (not counted) mode=pilot k=1") and "sha256" in lines[-1]
    assert p.stdout.count("mismatch=[] checks_mismatch=[] inconclusive=0 seed_restored=True") == 6
    assert p.stdout.count("reconcile=done") == 3 and p.stdout.count("reconcile=not_required") == 3
    assert "TEST DOUBLE in use" in p.stdout and "NDSS freeze: FREEZE CHECK OK" in p.stdout and "D4 freeze: OK (6 files)" in p.stdout
    seed = [i for i, ln in enumerate(lines) if ln.startswith("RESULT d7-seed-check: OK fingerprint = baseline")]
    first = next(i for i, ln in enumerate(lines) if ln.startswith("== run 1/1"))
    mint = next(i for i, ln in enumerate(lines) if ln.startswith("RESULT d7-session: OK minted 2"))
    assert len(seed) == 2 and seed[0] < mint < first < seed[1]          # nothing is minted before the preflight passed
    calls = dlog.read_text().splitlines()
    execs = [c for c in calls if " exec " in c]
    assert len(execs) == 6 and all(c.startswith("compose -f ndss.yml exec -T pg-gitlab") for c in execs)   # D4 review B1
    compose = [c for c in calls if c.startswith("compose") and c not in execs]
    assert compose and all(c.startswith(f"compose -p oj-d7 -f {root}/journal/wpd/d7/compose.d7.yml ") for c in compose)
    ups = [c.split()[-1] for c in compose if " up -d --force-recreate --no-deps " in c]
    want = [s for n in eng.config_names(spec) for s in spec["configs"][n]["services"]]
    assert ups == want and "d7-agw-shared" in ups                      # server before its gateway, run by run
    assert sorted(c.split()[-1] for c in compose if " stop " in c) == sorted(ups)
    assert sorted(c.split()[-1] for c in compose if " rm -f " in c) == sorted(ups)
    assert not any(" down" in c or " restart" in c for c in compose)
    # NDSS containers are only inspected, never started, stopped, recreated, logged or exec'd into by the driver
    for c in calls:
        if c not in execs and any(n in c.split() for n in T.NDSS_SERVICES):
            assert c.startswith("inspect -f "), c
    traces = [c for c in clog.read_text().splitlines() if "/debug/trace" in c]
    assert sorted(c.split("127.0.0.1:")[1].split("/")[0] for c in traces) == ["8321", "8322", "8323"]
    res = root / "journal" / "results" / "wpd_d7"
    (out,) = [d for d in res.iterdir() if d.is_dir() and d.name.endswith("-pilot")]
    assert not (res / ".lock").exists() and not (out / ".started").exists() and not (out / ".logs").exists()
    assert not (root / "journal" / "results" / "wpd_d4").exists()      # D4's lock was held and released (review W9)
    assert not stale.exists() and "# session directory: tmpfs (/dev/shm); stale session directories of dead drivers removed: 1" in p.stdout
    assert "# runs remaining: 6" in p.stdout
    assert not list(tmp_path.glob("wpd_d7.*")) and not list(Path("/dev/shm").glob("wpd_d7.*"))   # the session directory is gone
    s = json.loads((out / "d7_summary.json").read_text())
    assert s["complete"] and all(v["valid_runs"] == 1 for v in s["run_configs"].values())
    assert (out / "principal" / "session-stub.json").is_file() and not (out / "principal" / "current.json").exists()
    cj = json.loads((out / "D7-dev-gw" / "run1" / "containers.json").read_text())
    assert set(cj) == {"_ndss_gitlab_mcp_image_id", "d7-mcp-dev", "d7-agw-dev"}
    assert cj["d7-mcp-dev"]["env"] == {"GITLAB_TOOLSETS": "core,issues"} and "GITLAB_PERSONAL_ACCESS_TOKEN" in cj["d7-mcp-dev"]["secret_names_present"]
    (z,) = list(res.glob("wpd_d7_*-pilot.zip"))
    with zipfile.ZipFile(z) as zf:
        names = set(zf.namelist())
        blob = b"".join(zf.read(n) for n in names if "/inputs/" not in n)
        inp = json.loads(zf.read(f"{out.name}/inputs/inputs.json"))
        assert zf.read(f"{out.name}/inputs/journal__wpd__d7__cases_d7.json") == (D7 / "cases_d7.json").read_bytes()
    assert not any(sec in blob for sec in T.SECRETS) and b"stub server log" in blob
    assert set(inp["files"]) == set(ITEM.freeze_files) and inp["ndss_container_image_ids"]["pg-gitlab"] == "sha256:stubimage"
    assert inp["d4_freeze_manifest_sha256"] and "status_porcelain" in inp["git"]
    for f in ("campaign.json", "preflight/preflight.json", "preflight/ndss_freeze_check.txt", "preflight/d4_freeze_check.txt",
              "D7-dev-gw/run1/pdp/agentgateway/agw_trace.sse", "D7-dev-gw/run1/run_v3.reconciled.json",
              "D7-dev-gw/run1/server_d7-agw-dev.log", "principal/session-stub.json"):
        assert f"{out.name}/{f}" in names, f
    r1 = json.loads((out / "D7-dev-direct" / "run1" / "run.json").read_text())
    assert r1["campaign_baseline"] == json.loads((out / "campaign.json").read_text())["baseline"] != None  # noqa: E711
    # resume of a finished campaign: nothing is started again and no session is opened (review W5: no bot account)
    n_up = dlog.read_text().count("up -d")
    p = T.driver(root, env, "d7", "--pilot", "--resume", str(out))
    assert p.returncode == 0 and p.stdout.count("already done") == 6 and dlog.read_text().count("up -d") == n_up
    assert "no run remains in this campaign: no item session is opened" in p.stdout and "RESULT d7-session" not in p.stdout
    assert [f.name for f in (out / "principal").glob("session-*.json")] == ["session-stub.json"]


def test_driver_refuses_while_another_campaign_uses_the_gitlab_and_writes_nothing(fake_repo):
    root, env, dlog, clog = fake_repo
    res = root / "journal" / "results" / "wpd_d7"
    # the D4 counted campaign is running (its lock names a live process): D7 must not start
    d4lock = root / "journal" / "results" / "wpd_d4" / ".lock"
    d4lock.mkdir(parents=True)
    (d4lock / "pid").write_text(str(os.getpid()))
    p = T.driver(root, env, "d7", "--pilot")
    assert p.returncode == 1 and "the WP-D d4 campaign holds its lock" in p.stdout and "runs only after it has finished" in p.stdout
    assert p.stdout.strip().splitlines()[-1].startswith("RESULT wpd_d7: ABORTED") and "nothing started" in p.stdout
    assert list(res.iterdir()) == [] and "compose" not in dlog.read_text() and "session" not in p.stdout
    assert (d4lock / "pid").read_text() == str(os.getpid())        # another's D4 lock is left alone
    (d4lock / "pid").write_text("999999999")                    # a stale D4 lock (dead process) does not block
    # ... but a failed seed-world preflight does, and it also writes nothing and mints nothing
    p = T.driver(root, dict(env, WPD_STUB_PREFLIGHT_FAIL="1"), "d7", "--pilot")
    assert p.returncode == 1 and "seed-world preflight failed" in p.stdout and "re-run the NDSS GitLab setup" in p.stdout
    assert list(res.iterdir()) == [] and "compose" not in dlog.read_text()
    assert "stale D4 lock of pid 999999999 (no such process) taken over" in p.stdout and not d4lock.exists()   # released on die
    # the gateway's key file must exist as a FILE before any container is started
    (root / "pilot" / "secrets" / "gl_mcp_bearer").unlink()
    p = T.driver(root, env, "d7", "--pilot")
    assert p.returncode == 1 and "gl_mcp_bearer is not a file" in p.stdout and list(res.iterdir()) == []
    (root / "pilot" / "secrets" / "gl_mcp_bearer").write_text("fakebearerAAAAAAAA")
    # a second driver of the same item is locked out and leaves the first one's lock alone
    lock = res / ".lock"
    lock.mkdir()
    (lock / "pid").write_text(str(os.getpid()))
    p = T.driver(root, env, "d7", "--pilot")
    assert p.returncode == 1 and "another wpd_d7 driver holds" in p.stdout and (lock / "pid").read_text() == str(os.getpid())
    (lock / "pid").write_text("999999999")
    p = T.driver(root, dict(env, WPD_STUB_PREFLIGHT_FAIL="1"), "d7", "--pilot")
    assert "stale lock of pid 999999999" in p.stdout and not lock.exists()


def test_driver_counted_needs_the_freeze_the_frozen_k_and_no_override(fake_repo):
    root, env, dlog, clog = fake_repo
    res = root / "journal" / "results" / "wpd_d7"
    p = T.driver(root, env, "d7", "--k", "2")
    assert p.returncode == 64 and "a counted campaign runs K=10" in p.stdout
    p = T.driver(root, env, "d7", "--k", "10")
    assert p.returncode == 1 and "WPD_RUNNER is set: a counted run uses the runner itself" in p.stdout
    env2 = {k: v for k, v in env.items() if k != "WPD_RUNNER"}
    p = T.driver(root, dict(env2, WPD_CONFIG_CHECK="record"), "d7", "--k", "10")
    assert p.returncode == 1 and "a counted run requires every check" in p.stdout
    p = T.driver(root, env2, "d7", "--k", "10")
    assert p.returncode == 1 and "no D7 freeze manifest" in p.stdout and "RESULT wpd_d7: ABORTED" in p.stdout
    assert "# configuration checks: require" in p.stdout
    assert list(res.iterdir()) == [] and "up -d" not in dlog.read_text() and "nothing started" in p.stdout


def test_driver_counted_waits_for_the_sibling_freeze(fake_repo):
    """D7/D5 r1 point 4 (author, 2026-11-28): D7 and D5 freeze together, after both pilots; a counted campaign of
    either item refuses to start while only its own manifest exists (so D7's counted campaign waits for D5's
    pilot). Checked before anything is written or started."""
    root, env, dlog, clog = fake_repo
    env2 = {k: v for k, v in env.items() if k != "WPD_RUNNER"}
    shutil.rmtree(root / "journal" / "prereg")                # a private prereg folder (the real one is never written)
    (root / "journal" / "prereg").mkdir()
    shutil.copy(REPO / "journal" / "prereg" / "WPD_D4_FREEZE.sha256", root / "journal" / "prereg")
    for item, sib in (("d7", "d5"), ("d5", "d7")):
        own = root / "journal" / "prereg" / f"WPD_{item.upper()}_FREEZE.sha256"
        own.write_text(subprocess.run([sys.executable, str(T.WPD / item / f"run_{item}.py"), "freeze-list"], cwd=str(REPO),
                                      capture_output=True, text=True, check=True).stdout)
        p = T.driver(root, env2, item, "--k", "10")
        assert p.returncode == 1 and f"no {sib.upper()} freeze manifest" in p.stdout and "D7 and D5 freeze together" in p.stdout, p.stdout[-800:]
        assert "RESULT wpd_" + item + ": ABORTED" in p.stdout and "nothing started" in p.stdout
        assert not (root / "journal" / "results" / f"wpd_{item}").exists() or \
            [x.name for x in (root / "journal" / "results" / f"wpd_{item}").iterdir()] == []
        own.unlink()
    assert "up -d" not in dlog.read_text()


def test_driver_rerun_no_record_budget_and_session_failures(fake_repo):
    root, env, dlog, clog = fake_repo
    res = root / "journal" / "results" / "wpd_d7"
    p = T.driver(root, dict(env, WPD_STUB_FAIL_ONCE="D7-plan-direct"), "d7", "--pilot", "--budget-min", "0")
    assert p.returncode == 2 and "RESULT wpd_d7: INCOMPLETE" in p.stdout and "time budget 0 min reached" in p.stdout
    (out,) = [d for d in res.iterdir() if d.is_dir()]
    assert not list(out.rglob("run.json")) and dlog.read_text().count("up -d") == 0
    assert (out / "principal" / "session-stub.json").is_file()                # minted, then revoked, even with no run
    hint = p.stdout.split("continue with: ", 1)[1].split(")", 1)[0]
    assert hint == f"bash journal/scripts/wpd_d7_run.sh --pilot --budget-min 0 --resume {out}"
    # an attempt cut off before run.json is set aside on resume; the planted invalid run gets ONE rerun;
    # a run that ends without a record is an invalid attempt with one rerun, then it is over
    (out / "D7-dev-direct" / "run1").mkdir(parents=True)
    p = T.driver(root, dict(env, WPD_STUB_FAIL_ONCE="D7-plan-direct", WPD_STUB_NORECORD="D7-shared-direct"), "d7", "--pilot", "--resume", str(out))
    assert p.returncode == 2 and "rerun D7-plan-direct run1r" in p.stdout and "a run is missing or invalid" in p.stdout
    assert list((out / "D7-dev-direct").glob("run1.aborted-*"))
    spec = eng.load_spec(ITEM)
    assert eng.validate_run(ITEM, spec, out / "D7-plan-direct" / "run1", "pilot")[0] is False
    assert eng.validate_run(ITEM, spec, out / "D7-plan-direct" / "run1r", "pilot")[0] is True
    for name in ("run1", "run1r"):
        j = json.loads((out / "D7-shared-direct" / name / "run.json").read_text())
        assert j["status"] == "failed_start" and j["run_index"] == name[3:]
    p = T.driver(root, env, "d7", "--pilot", "--resume", str(out))
    assert "already done (invalid/invalid)" in p.stdout and p.returncode == 2
    p = T.driver(root, dict(env, WPD_STUB_BASELINE="another-baseline"), "d7", "--pilot", "--resume", str(out))
    assert p.returncode == 64 and "snapshot was re-taken" in p.stdout
    p = T.driver(root, env, "d7", "--k", "10", "--resume", str(out))
    assert p.returncode == 64 and "resume refused" in p.stdout
    foreign = root / "pilot" / "secrets"
    before = sorted(f.name for f in foreign.iterdir())
    p = T.driver(root, env, "d7", "--pilot", "--resume", str(foreign))
    assert p.returncode == 64 and "is not directly under" in p.stdout and sorted(f.name for f in foreign.iterdir()) == before
    # the principal cannot be minted: nothing runs; a token that cannot be revoked is said loudly
    n_up = dlog.read_text().count("up -d")
    p = T.driver(root, dict(env, WPD_STUB_SESSION_FAIL="1"), "d7", "--pilot")
    assert p.returncode == 1 and "the item session could not be opened" in p.stdout and dlog.read_text().count("up -d") == n_up
    p = T.driver(root, dict(env, WPD_STUB_REVOKE_FAIL="1"), "d7", "--pilot", "--budget-min", "0")
    last = p.stdout.strip().splitlines()[-1]
    assert p.returncode == 4 and "SESSION NOT CLOSED CLEANLY" in last and "revoke-all" in last


def test_driver_stop_as_launched_by_the_guide(fake_repo, tmp_path):
    """D4 review M3: launched as the guide does (`( nohup bash ... & )`), the documented stop command ends the
    run in progress: when the driver has exited no process of the run is left, the seed restore was called, the
    services are removed, the minted tokens are revoked and the lock is released."""
    root, env, dlog, clog = fake_repo
    pidf, donef, outf = tmp_path / "run.pid", tmp_path / "run.done", tmp_path / "pilot.out"
    env = dict(env, WPD_STUB_SLEEP="60", WPD_STUB_PIDFILE=str(pidf), WPD_STUB_DONEFILE=str(donef))
    drv = root / "journal" / "scripts" / "wpd_d7_run.sh"
    subprocess.run(["bash", "-c", f'( nohup bash "{drv}" --pilot > "{outf}" 2>&1 & )'], env=env, cwd=str(root), check=True)
    lockpid = root / "journal" / "results" / "wpd_d7" / ".lock" / "pid"
    for _ in range(600):
        if pidf.exists() and lockpid.exists():
            break
        time.sleep(0.05)
    driver_pid, run_pid = int(lockpid.read_text()), int(pidf.read_text())
    os.kill(run_pid, 0)                                          # the run is in progress
    # review W9: while D7 runs it holds D4's lock folder too, so the FROZEN D4 driver refuses to start
    d4lock = root / "journal" / "results" / "wpd_d4" / ".lock"
    assert (d4lock / "pid").read_text().strip() == str(driver_pid)
    p4 = T.run(["bash", str(root / "journal" / "scripts" / "wpd_d4_run.sh"), "--pilot"], env=env, cwd=str(root))
    assert p4.returncode == 1 and "another wpd_d4_run.sh holds" in p4.stdout and (d4lock / "pid").read_text().strip() == str(driver_pid)
    subprocess.run(["bash", "-c", 'kill -TERM "$(cat journal/results/wpd_d7/.lock/pid)"'], cwd=str(root), check=True)
    for _ in range(800):
        try:
            os.kill(driver_pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        os.kill(driver_pid, signal.SIGKILL)
        pytest.fail("the driver did not stop")
    with pytest.raises(ProcessLookupError):                      # no run continues after the driver exits
        os.kill(run_pid, 0)
    out = outf.read_text()
    assert not donef.exists() and "stop requested" in out
    assert "RESULT wpd_d7: INCOMPLETE" in out and "wpd_d7_run.sh --pilot --resume" in out and not lockpid.parent.exists()
    assert "RESULT d7-session-end: OK" in next(p for p in (root / "journal" / "results" / "wpd_d7").glob("*-pilot/D7_RUN_LOG.txt")).read_text()
    calls = dlog.read_text().splitlines()
    ups = {c.split()[-1] for c in calls if " up -d " in c}
    rms = {c.split()[-1] for c in calls if " rm -f " in c}
    assert len(ups) == 1 and ups <= rms
    assert not list(tmp_path.glob("wpd_d7.*")) and not list(Path("/dev/shm").glob("wpd_d7.*"))
    assert not d4lock.exists()                                   # D4's lock released on the stop path too


def test_driver_hangup_of_a_foreground_run_is_a_stop(fake_repo, tmp_path):
    """Review W6: started in the foreground (no nohup) and the terminal goes away (SIGHUP): the run is ended,
    the tokens revoked, the services removed and both locks released, as for the documented stop."""
    root, env, dlog, clog = fake_repo
    pidf, donef = tmp_path / "run.pid", tmp_path / "run.done"
    env = dict(env, WPD_STUB_SLEEP="60", WPD_STUB_PIDFILE=str(pidf), WPD_STUB_DONEFILE=str(donef))
    drv = root / "journal" / "scripts" / "wpd_d7_run.sh"
    with open(tmp_path / "fg.out", "w") as fo:
        proc = subprocess.Popen(["bash", str(drv), "--pilot"], env=env, cwd=str(root), stdout=fo, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        for _ in range(600):
            if pidf.exists():
                break
            time.sleep(0.05)
        run_pid = int(pidf.read_text())
        os.kill(proc.pid, signal.SIGHUP)
        assert proc.wait(timeout=90) == 130
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
    with pytest.raises(ProcessLookupError):
        os.kill(run_pid, 0)
    out = (tmp_path / "fg.out").read_text()
    assert "stop requested" in out and "RESULT wpd_d7: INCOMPLETE" in out and not donef.exists()
    res = root / "journal" / "results" / "wpd_d7"
    assert "RESULT d7-session-end: OK" in next(res.glob("*-pilot/D7_RUN_LOG.txt")).read_text()
    assert not (res / ".lock").exists() and not (root / "journal" / "results" / "wpd_d4" / ".lock").exists()
    calls = dlog.read_text().splitlines()
    assert {c.split()[-1] for c in calls if " up -d " in c} <= {c.split()[-1] for c in calls if " rm -f " in c}


def _own_run_pgrep(tmp_path):
    """A `pgrep` stand-in for the E2 tests: the NDSS and sibling patterns find nothing (an idle host); the
    pattern of this item's own runs is answered by the real pgrep."""
    real = shutil.which("pgrep")
    (tmp_path / "bin" / "pgrep").write_text(f'#!/bin/sh\ncase "$*" in *__run_one*) exec {real} "$@" ;; esac\nexit 1\n')


def test_driver_refuses_while_a_run_of_an_earlier_driver_is_alive(fake_repo, tmp_path):
    """Review E2: the run is its own process group and outlives a driver that was killed. A new driver of the
    same item (new campaign or --resume) refuses to start while such a run is alive, and writes nothing."""
    root, env, dlog, clog = fake_repo
    res = root / "journal" / "results" / "wpd_d7"
    _own_run_pgrep(tmp_path)
    fake = tmp_path / "orphan" / "wpd_driver.sh"                 # same command line as `wpd_driver.sh d7 __run_one ...`
    fake.parent.mkdir()
    fake.write_text("sleep 60\n")
    orphan = subprocess.Popen(["bash", str(fake), "d7", "__run_one", "D7-dev-direct", "8311", "-", "d7-mcp-dev"],
                              start_new_session=True, stdin=subprocess.DEVNULL)
    try:
        time.sleep(0.3)
        p = T.driver(root, env, "d7", "--pilot")
        assert p.returncode == 1 and "a run of an earlier D7 driver is still in progress" in p.stdout
        assert p.stdout.strip().splitlines()[-1].startswith("RESULT wpd_d7: ABORTED") and "nothing started" in p.stdout
        assert list(res.iterdir()) == [] and "compose" not in dlog.read_text() and "session" not in p.stdout
        assert not (root / "journal" / "results" / "wpd_d4").exists()
    finally:
        os.killpg(orphan.pid, signal.SIGKILL)
        orphan.wait()
    p = T.driver(root, dict(env, WPD_STUB_PREFLIGHT_FAIL="1"), "d7", "--pilot")   # gone: the busy check passes
    assert "still in progress" not in p.stdout and "seed-world preflight failed" in p.stdout
    # --resume of a campaign whose recorded run group (OUT/.current_pgid) is still alive
    p = T.driver(root, env, "d7", "--pilot", "--budget-min", "0")
    (out,) = [d for d in res.iterdir() if d.is_dir()]
    group = subprocess.Popen(["sleep", "60"], start_new_session=True, stdin=subprocess.DEVNULL)
    try:
        (out / ".current_pgid").write_text(str(group.pid))
        n = sorted(x.name for x in out.iterdir())
        p = T.driver(root, env, "d7", "--pilot", "--resume", str(out))
        assert p.returncode == 1 and "a run of an earlier D7 driver is still in progress" in p.stdout
        assert sorted(x.name for x in out.iterdir()) == n and "session" not in p.stdout
    finally:
        os.killpg(group.pid, signal.SIGKILL)
        group.wait()


def test_driver_never_names_an_ndss_service_in_a_compose_command():
    txt = (D7 / "wpd_driver.sh").read_text()
    lines = [ln for ln in txt.splitlines() if '"${DC[@]}"' in ln]
    assert lines and all(not any(f" {n} " in f" {ln} " for n in T.NDSS_SERVICES) for ln in lines)
    assert " down" not in "".join(lines) and "compose.gl.yml" not in "".join(lines)
    assert "exec </dev/null" in txt and "setsid bash" in txt and "mapfile -t ORDER" in txt


def test_documents_exist_and_state_their_status():
    plan = (D7 / "D7_PLAN.md").read_text()
    assert "FROZEN r2" in plan.split("\n", 6)[2]                     # frozen with D5 on 2026-11-30
    for h in ("## 1. Question", "## 3. Configurations", "## 4. Cases", "## 5. Verdict rules", "## 6. Predictions",
              "## 7. Repetitions", "## 8. Validity checks and invalid-run rule", "## 9. Analysis and decision rule",
              "## 10. Deviations"):
        assert h in plan, h
    spec = eng.load_spec(ITEM)
    for cfg, table in spec["predictions"].items():               # the plan's prediction table names every verdict used
        assert cfg in plan and all(v in plan for v in set(table.values()))
    assert "composite identity" in plan and "Premium or Ultimate" in plan
    assert (D7 / "IMPLEMENTATION_NOTES.md").is_file()
    guide = (D7 / "RUN_GUIDE_vi.md").read_text()
    assert "kill -TERM" in guide and "wpd_d7_run.sh --pilot" in guide and "revoke-all" in guide and "vm-b" in guide
    # r2: the after-reboot step brings the NDSS stack up WITHOUT recreating a container, then checks it read-only;
    # the pilot block is paste-once with nohup and tail -F
    assert "up -d --no-recreate" in guide and "restore --check-only" in guide and "nohup" in guide and "tmux" not in guide
    assert "D7 and D5 freeze together" in plan and "waits for the D5 pilot" in plan


def test_membership_listing_is_re_read_while_gitlab_has_not_refreshed_it(spec, tmp_path, monkeypatch):
    gl = FakeGitLab()
    gl.lag = 2
    monkeypatch.setattr(m, "_api", gl.api)
    monkeypatch.setattr(m, "MEMBERSHIP_SLEEP_S", 0.0)
    sd, out = tmp_path / "secret", tmp_path / "out"
    sd.mkdir()
    out.mkdir()
    monkeypatch.setenv("WPD_SECRET_DIR", str(sd))
    monkeypatch.setenv("GITLAB_TOKEN_U", "glpat-OWNEROWNEROWNEROWNER")
    assert eng.main(ITEM, ["session-start", "--out", str(out), "--mode", "pilot"]) == 0
    cur = json.loads((out / "principal" / "current.json").read_text())
    dev, plan = cur["principals"]["dev"], cur["principals"]["plan"]
    assert dev["member_of_projects"] == ["user-u/journal"] and dev["member_of_reads"] == 3
    assert plan["member_of_projects"] == ["user-u/journal"] and plan["member_of_reads"] == 1
