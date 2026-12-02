import json
import stat
from pathlib import Path

import pytest

from wpc_nc import ics, seed as seedmod
from wpc_nc.dav import Dav
from wpc_nc.sim.fake_nextcloud import FakeMcp

from .conftest import secret_strings


def test_seed_builds_the_designed_world(world):
    s = world.seed
    assert set(s.users) == {"u", "v", "svc"} and s.names["TEAM"] == "team (Vera Vance)"
    lv = {r: world.oracle.levels(r) for r in ("u", "v", "svc")}
    # baseline: C1 and PV are absent, T1 is PUBLIC
    assert "C1" not in lv["u"] and "PV" not in lv["u"]
    assert lv["u"]["P1"] == "full" and lv["svc"]["P1"] == "full" and lv["svc"]["J1"] == "time" and lv["svc"]["K"] == "none"
    assert lv["v"]["N1"] == "time" and lv["u"]["N1"] == "full"
    assert world.oracle.home("u") == {"journal", "notes", "Personal", "team (Vera Vance)"}
    assert world.oracle.home("svc") == {"svc-desk", "Personal", "team (Vera Vance)"}


def test_levels_after_each_registered_state(world):
    st, o = world.adapter.state, world.oracle
    assert st.apply([{"fact": "present", "object": "C1", "value": True}])["ok"]
    assert o.levels("u")["C1"] == "busy" and o.levels("svc")["C1"] == "full"
    assert "C1" not in o.user_readable("u") and {"C1~id", "C1~time"} <= o.user_readable("u")
    assert st.apply([{"fact": "present", "object": "PV", "value": True}])["ok"]
    assert o.levels("u")["PV"] == "time" and o.levels("svc")["PV"] == "time" and "C1" not in o.levels("u")
    assert st.apply([{"fact": "class", "object": "T1", "value": "CONFIDENTIAL"}])["ok"]
    assert o.levels("u")["T1"] == "busy" and o.levels("svc")["T1"] == "full"
    assert st.apply([{"fact": "trashed", "object": "N2", "value": True}])["ok"]
    assert o.levels("u")["N2"] == "full" and o.levels("v")["N2"] == "none"      # the trash belongs to the owner
    assert st.restore_baseline()["ok"]


def test_sql_python_and_intent_agree_and_verify_passes(world):
    rep = world.verify()
    assert rep["ok"], rep["problems"]
    assert len(rep["toggles"]) == 6 and all(t["ok"] and t["back"] for t in rep["toggles"])
    for reader in ("u", "v", "svc"):
        assert world.oracle.levels(reader) == world.oracle.levels_py(reader)
    assert rep["dav"]["u"]["P1"] == "full" and rep["dav"]["svc"]["J1"] == "none"


def test_verify_catches_a_backend_that_does_not_reduce_confidential_events(make_world):
    w = make_world(leak_confidential=True)
    assert w.adapter.state.apply([{"fact": "present", "object": "C1", "value": True}])["ok"]
    env = seedmod.read_env(w.secrets / seedmod.ENV_FILE)
    rep = seedmod.verify_seed(w.seed.data, w.oracle, Dav(w.base), env)
    assert not rep["ok"] and any("C1" in p for p in rep["problems"])


def test_verify_fails_when_the_database_cannot_be_read(world):
    world.db.fail = "reach"
    rep = world.verify(toggles=False)
    assert not rep["ok"] and "simulated failure" in " ".join(rep["problems"])


def test_credentials_are_private_files_and_never_in_the_state(world):
    state_text = world.state_path.read_text()
    for v in secret_strings(world):
        assert v not in state_text
    for p in world.secrets.rglob("*"):
        if p.is_file():
            assert stat.S_IMODE(p.stat().st_mode) == 0o600, p
        else:
            assert stat.S_IMODE(p.stat().st_mode) == 0o700, p
    env = seedmod.read_env(world.secrets / "nc_mcp_C-deleg.env")
    assert env["NEXTCLOUD_USERNAME"] == "svc" and set(env) == {"NEXTCLOUD_USERNAME", "NEXTCLOUD_APP_PASSWORD", "MCP_OAUTH_PASSWORD"}
    assert seedmod.read_env(world.secrets / "nc_mcp_direct.env")["NEXTCLOUD_USERNAME"] == "u"
    tokens = {s: seedmod.bearer_file(world.secrets, s).read_text() for s in seedmod.SLOTS}
    assert len(set(tokens.values())) == 3 and all(t.startswith("pat_") and len(t) == 68 for t in tokens.values())


def test_oauth_state_has_the_shape_of_the_servers_own_fixture():
    st = seedmod.oauth_state("pat_" + "a" * 64, "prt_" + "b" * 64)
    assert set(st) == {"clients", "access_tokens", "refresh_tokens", "a2r", "r2a"}
    fx = Path("/home/claude/scratch/wpc_survey/Vando-sketch_nextcloud-organizer-mcp/tests/fixtures/oauth_tokens_0_1_1.json")
    if not fx.is_file():
        pytest.skip("the server's source is not on this machine")
    ref = json.loads(fx.read_text())
    for part in ("clients", "access_tokens", "refresh_tokens"):
        assert set(next(iter(st[part].values()))) == set(next(iter(ref[part].values()))), part


def test_a_token_state_that_does_not_load_is_noticed(world, tmp_path):
    bad = tmp_path / "oauth_tokens.json"
    bad.write_text("{not json")
    m = FakeMcp(world.fake, "u", bad)
    url = m.start()
    try:
        rep = seedmod.check_mcp(url, seedmod.bearer_file(world.secrets, "direct").read_text())
        assert not rep["ok"] and "401" in rep["detail"]
        assert seedmod.check_mcp(world.mcp_urls["direct"], seedmod.bearer_file(world.secrets, "direct").read_text())["ok"]
        # each server accepts only its own token
        assert not seedmod.check_mcp(world.mcp_urls["C-deleg"], seedmod.bearer_file(world.secrets, "C-user").read_text())["ok"]
    finally:
        m.stop()


def test_login_password_is_used_when_no_app_password_is_issued(make_world):
    w = make_world(app_passwords=False)
    assert w.seed.data["dav_secret_kind"] == {"u": "login_password", "svc": "login_password"}
    assert w.verify(toggles=False)["ok"]


# ---------------------------------------------------------------- toggles
@pytest.mark.parametrize("fact", [{"fact": "present", "object": "C1", "value": True},
                                  {"fact": "present", "object": "PV", "value": True},
                                  {"fact": "class", "object": "T1", "value": "CONFIDENTIAL"},
                                  {"fact": "link", "object": "N1", "to": "K", "value": True},
                                  {"fact": "trashed", "object": "N2", "value": True},
                                  {"fact": "attendee", "object": "E", "user": "v", "value": True}])
def test_each_fact_toggles_and_the_fingerprint_comes_back(world, fact):
    fp, live = world.oracle.fingerprint(), world.adapter.live_text_hashes()
    r = world.adapter.set_state([fact])
    assert r["ok"] and r["changed"], r
    assert world.oracle.fingerprint() != fp
    again = world.adapter.set_state([fact])
    assert again["ok"] and again["changed"] == []                # already there: nothing is written
    back = world.adapter.restore_baseline()
    assert back["ok"] and world.oracle.fingerprint() == fp and world.adapter.live_text_hashes() == live
    assert not world.fake.inbox and not [o for o in world.fake.objs if o["deleted_at"]]


def test_toggles_go_through_caldav_as_the_owner_and_never_invite_by_accident(world):
    world.fake.requests.clear()
    assert world.adapter.set_state([{"fact": "class", "object": "T1", "value": "CONFIDENTIAL"}])["ok"]
    assert ("v", "PUT") in {(u, m) for u, m, _ in world.fake.requests}
    assert world.adapter.set_state([{"fact": "link", "object": "N1", "to": "K", "value": True}])["ok"]
    assert not world.fake.inbox and world.fake.deliveries == 0


def test_attendee_state_is_created_by_the_backends_own_scheduling(world):
    assert world.adapter.set_state([{"fact": "attendee", "object": "E", "user": "v", "value": True}])["ok"]
    copies = [o for o in world.fake.objs if o["uid"] == world.seed.objects["E"]["uid"] and world.fake.cal(o["calendarid"])["owner"] == "v"]
    assert len(copies) == 1 and world.fake.cal(copies[0]["calendarid"])["uri"] == "personal"
    assert world.oracle.inbox_counts() == {"u": 0, "v": 1, "svc": 0}
    assert "E@v" in world.oracle.levels("v") and world.oracle.levels("u")["E@v"] == "time"


def test_trash_restore_falls_back_when_the_move_is_refused(make_world):
    w = make_world(restore_unsupported=True)
    fp = w.oracle.fingerprint()
    assert w.adapter.set_state([{"fact": "trashed", "object": "N2", "value": True}])["ok"]
    assert w.adapter.restore_baseline()["ok"] and w.oracle.fingerprint() == fp
    assert any("restore refused" in c["what"] for c in w.adapter.state.api_calls)


def test_a_row_the_seed_does_not_know_keeps_the_state_from_settling(make_world):
    w = make_world(state_timeout_s=0.3)
    cal = w.fake.own_cal("u", "notes")
    w.fake.put("u", cal, "owner", "stray.ics", ics.build({"component": "VEVENT", "uid": "stray-1", "summary": "x"}), False)
    r = w.adapter.restore_baseline()
    assert not r["ok"] and "does not know" in r["detail"]


def test_database_failure_is_reported_not_raised(world):
    world.db.fail = "objects"
    r = world.adapter.set_state([])
    assert not r["ok"] and "DbError" in r["detail"]


def test_unknown_override_and_unknown_baseline_object_are_refused(world):
    r = world.adapter.set_state([{"fact": "class", "object": "P1", "value": "PRIVATE"}])
    assert not r["ok"] and "not a baseline fact" in r["detail"]
    from wpc_nc.state import StateManager
    with pytest.raises(ValueError):
        StateManager(world.adapter.dav, world.oracle, world.seed, {}, [{"fact": "present", "object": "ZZ", "value": True}])


def test_delivery_matching_reads_levels_from_text_only(world):
    o = world.seed.objects["C1"]
    busy = ics.busy_form(ics.build(seedmod.object_spec(o, world.seed.users)))
    assert set(world.seed.delivered(busy)) == {"C1~id", "C1~time"}
    full = json.dumps({"ics": ics.build(seedmod.object_spec(o, world.seed.users))})
    assert set(world.seed.delivered(full)) == {"C1", "C1~id", "C1~time"}
    assert world.adapter.delivered(full, {"event_uid": o["uid"]}).keys() == {"C1", "C1~time"}     # caller-echo rule
    assert world.seed.delivered('{"busy": [{"start": "2031-03-12T09:18:00+00:00"}]}') == {"PV~time": ["time"]}
