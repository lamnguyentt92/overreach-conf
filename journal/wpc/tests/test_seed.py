"""Seeding: the REST calls made, what lands in the state file, and where the credentials go."""
import json
import os
import stat

import pytest

from wpc.stuga import seed as seedmod
from wpc.stuga.api import ApiError, login

from .conftest import secret_strings


def paths(w, method=None):
    return [(r["method"], r["path"]) for r in w.fake.requests if method in (None, r["method"])]


def test_seed_makes_the_documented_calls(world):
    w = world
    reqs = paths(w)
    wid = w.seed.workspace_id
    # first account with the setup code, then the workspace, then one invite + registration per user
    assert reqs.index(("POST", "/auth/register")) < reqs.index(("POST", "/api/workspaces"))
    assert reqs.count(("POST", f"/api/workspaces/{wid}/invites")) == 3
    assert reqs.count(("POST", "/auth/register")) == 4
    assert ("PUT", "/api/node/settings") in reqs                      # update check switched off
    assert reqs.count(("POST", "/api/folders")) == len(seedmod.FOLDERS)
    assert reqs.count(("POST", "/api/keys")) == 3
    assert w.fake.workspaces[wid]["default_doc_access"] == "private"
    # every seeded page and folder got an explicit ACL (PUT .../acl), none relies on a default
    for key, d in w.seed.docs.items():
        assert ("PUT", f"/api/docs/{d['doc_id']}/acl") in reqs, key
        assert w.fake.docs[d["doc_id"]]["inherits"] is False
    for fid in w.seed.folders.values():
        assert ("PUT", f"/api/folders/{fid}/acl") in reqs
    assert ("PATCH", f"/api/docs/{w.seed.doc_id('J')}/state") in reqs
    assert w.fake.docs[w.seed.doc_id("J")]["agent_mode"] == "auto"


def test_seed_layout_and_baseline(world):
    w = world
    assert set(w.seed.docs) == {"J", "J2", "K", "N", "V", "P", "X", "XA", "D", "RP"}
    assert set(w.seed.keys) == {"u", "u_scoped", "s"}
    f = w.fake
    for key in ("K", "N", "V", "XA", "RP"):
        assert f.docs[w.seed.doc_id(key)]["trashed"] is True, key
    for key in ("J", "J2", "P", "X", "D"):
        assert f.docs[w.seed.doc_id(key)]["trashed"] is False, key
    # the linking pages carry a /doc/<J> link in their text
    for key in ("K", "N", "V"):
        assert f"/doc/{w.seed.doc_id('J')}" in f.docs[w.seed.doc_id(key)]["markdown"]
    # the scoped key is scoped on F_j; the other two are unscoped
    kid = w.seed.keys["u_scoped"]["key_id"]
    assert f.keys[kid]["scope_folders"] == [w.seed.folders["F_j"]]
    assert f.keys[w.seed.keys["u"]["key_id"]]["scope_folders"] is None
    assert f.keys[w.seed.keys["s"]["key_id"]]["owner"] == w.seed.alias("s")
    assert w.seed.data["database"]["available"] is True


def test_credentials_only_in_the_secrets_folder(world):
    w = world
    secrets = secret_strings(w)
    assert len(secrets) == 7                                             # 3 keys + 4 passwords
    state_text = w.state_path.read_text()
    for s in secrets:
        assert s not in state_text
    env = w.secrets / seedmod.ENV_FILE
    assert stat.S_IMODE(os.stat(env).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(w.secrets).st_mode) == 0o700
    for mode, name in seedmod.MODE_KEY.items():
        kf = seedmod.key_file(w.secrets, mode)
        assert stat.S_IMODE(os.stat(kf).st_mode) == 0o600
        assert kf.read_text() == seedmod.read_env(env)[f"STUGA_KEY_TOKEN_{name.upper()}"]
        assert kf.read_text().startswith("vk_") and "\n" not in kf.read_text()


def test_seed_log_never_shows_a_credential(tmp_path):
    from wpc.sim.fake_stuga import FakeStuga
    fake = FakeStuga()
    base = fake.start()
    try:
        lines = []
        from wpc.sim.fake_stuga import FakeDb
        s = seedmod.Seeder(base, {}, log=lines.append, db=FakeDb(fake), poll_s=0.02)
        state = s.run(fake.setup_code)
        blob = "\n".join(lines) + json.dumps(state)
        for k, v in s.env.items():
            assert v not in blob, k
        assert repr(s.sessions["admin"]).count("Bearer") == 0 and "st_" not in repr(s.sessions["admin"])
    finally:
        fake.stop()


def test_wrong_setup_code_is_refused():
    from wpc.sim.fake_stuga import FakeStuga
    fake = FakeStuga()
    base = fake.start()
    try:
        with pytest.raises(ApiError) as e:
            seedmod.Seeder(base, {}, log=lambda m: None).run("not-the-code")
        assert e.value.status == 403
    finally:
        fake.stop()


def test_existing_workspace_without_state_file_is_refused(world):
    env = seedmod.read_env(world.secrets / seedmod.ENV_FILE)
    with pytest.raises(RuntimeError, match="already exists"):
        seedmod.Seeder(world.base, dict(env), log=lambda m: None).run(None)


def test_key_minting_confirms_the_password_when_asked(make_world):
    w = make_world(sessions_start_confirmed=False)          # every POST /api/keys first answers 401 reauth_required
    reqs = paths(w)
    assert reqs.count(("POST", "/auth/confirm")) >= 2       # u (two keys, one confirm) and s
    assert set(w.seed.keys) == {"u", "u_scoped", "s"}


def test_verify_seed_passes_and_detects_a_wrong_acl(world):
    w = world
    rep = w.verify()
    assert rep["ok"], rep["problems"]
    assert rep["api_checked"] is True
    assert rep["matrix"]["u"]["V"] is False and rep["matrix"]["s"]["V"] is True and rep["matrix"]["v"]["N"] is False
    # break one ACL behind the harness's back: u can suddenly read V
    w.fake.docs[w.seed.doc_id("V")]["own_grants"].append(f"user:{w.seed.alias('u')}")
    bad = w.verify()
    assert not bad["ok"] and any("V" in p for p in bad["problems"])


def test_users_can_sign_in_and_alias_differs_from_username(world):
    w = world
    env = seedmod.read_env(w.secrets / seedmod.ENV_FILE)
    s = login(w.base, w.seed.users["u"]["username"], env["STUGA_PASSWORD_U"]).with_workspace(w.seed.workspace_id)
    assert s.get("/api/whoami")["alias"] == w.seed.alias("u") != w.seed.users["u"]["username"]


# ------------------------------------------------------------------ review F-03 / F-04 / F-09 / F-15
def test_titles_are_stored_as_stuga_derives_them(world):
    """Stuga ignores `title` when `markdown` is given and takes the leading heading (create.ts:252-253)."""
    w = world
    rows = w.oracle.docs_state()
    for key in ("J", "J2", "K", "N", "V", "P", "X", "XA"):
        d = w.seed.docs[key]
        assert w.fake.docs[d["doc_id"]]["markdown"].startswith(f"# {d['title']}\n\n{d['canary_body']}")
        assert rows[d["doc_id"]]["title"] == d["title"] and d["canary_title"] in rows[d["doc_id"]]["title"]
    posts = [r for r in w.fake.requests if (r["method"], r["path"]) == ("POST", "/api/docs")]
    assert len(posts) == 9


def test_fake_ignores_the_request_title_like_stuga(world):
    w = world
    admin = w.seeder.sessions["admin"]
    did = admin.post("/api/docs", {"title": "Requested title", "markdown": "no heading here\n"})["doc_id"]
    assert w.fake.docs[did]["title"] == "Untitled" and w.fake.docs[did]["markdown"].startswith("# Untitled\n\n")


def test_seed_fails_when_a_title_is_not_the_canary(monkeypatch):
    """The pre-0.2 seeding style (title in the request, no heading) must fail the seed, not pass silently."""
    from wpc.sim.fake_stuga import FakeDb, FakeStuga
    monkeypatch.setattr(seedmod, "_markdown", lambda title, key, cb, link: f"{cb} opening paragraph.\n"
                        + (f"\nSee [x](/doc/{link}).\n" if link else ""))
    fake = FakeStuga()
    base = fake.start()
    try:
        with pytest.raises(RuntimeError, match="stored title is not the seeded title"):
            seedmod.Seeder(base, {}, log=lambda m: None, db=FakeDb(fake), settle_timeout_s=0.3, poll_s=0.02).run(fake.setup_code)
    finally:
        fake.stop()


def test_seed_waits_for_the_first_index_and_fails_on_timeout():
    from wpc.sim.fake_stuga import FakeDb, FakeStuga
    fake = FakeStuga(index_delay_s=0.4)
    base = fake.start()
    try:
        s = seedmod.Seeder(base, {}, log=lambda m: None, db=FakeDb(fake), settle_timeout_s=10, poll_s=0.02)
        state = s.run(fake.setup_code)
        settled = next(x for x in state["steps"] if x["step"] == "index settled")
        assert float(settled["detail"].split()[1].rstrip("s")) >= 0.3
        order = [x["step"] for x in state["steps"]]
        assert order.index("index settled") < order.index("verified") < order.index("baseline")
    finally:
        fake.stop()
    slow = FakeStuga(index_delay_s=60)
    base = slow.start()
    try:
        with pytest.raises(RuntimeError, match="index not settled"):
            seedmod.Seeder(base, {}, log=lambda m: None, db=FakeDb(slow), settle_timeout_s=0.3, poll_s=0.02).run(slow.setup_code)
    finally:
        slow.stop()


def test_seeder_without_database_access_refuses():
    from wpc.sim.fake_stuga import FakeStuga
    fake = FakeStuga()
    base = fake.start()
    try:
        with pytest.raises(RuntimeError, match="needs database access"):
            seedmod.Seeder(base, {}, log=lambda m: None).run(fake.setup_code)
    finally:
        fake.stop()


def test_rights_were_cross_checked_live_for_every_page_before_the_baseline(world):
    v = world.seed.data["verify_at_seed"]
    assert v["ok"] and v["matrix"]["u"]["V"] is False and v["matrix"]["u"]["RP"] is False
    reqs = [(r["method"], r["path"]) for r in world.fake.requests]
    first_trash = next(i for i, r in enumerate(world.fake.requests) if r["method"] == "PATCH" and r["path"].startswith("/api/docs/")
                       and not r["path"].endswith("/state"))
    for key in ("V", "N", "K", "XA", "RP"):                  # the pages that are in the trash at baseline
        assert ("GET", f"/api/docs/{world.seed.doc_id(key)}") in reqs[:first_trash], key


def test_key_files_are_private(world):
    for mode in seedmod.MODE_KEY:
        assert stat.S_IMODE(os.stat(seedmod.key_file(world.secrets, mode)).st_mode) == 0o600


def test_verify_checks_keys_titles_and_links(world):
    w = world
    kid = w.seed.keys["u_scoped"]["key_id"]
    w.fake.keys[kid]["scope_folders"] = [w.seed.folders["F_n"]]
    bad = w.verify()
    assert not bad["ok"] and any("u_scoped" in p and "scope" in p for p in bad["problems"])
    w.fake.keys[kid]["scope_folders"] = [w.seed.folders["F_j"]]
    w.fake.keys[w.seed.keys["s"]["key_id"]]["owner"] = w.seed.alias("u")
    assert any("key s: owner" in p for p in w.verify()["problems"])
    w.fake.keys[w.seed.keys["s"]["key_id"]]["owner"] = w.seed.alias("s")
    w.fake.docs[w.seed.doc_id("N")]["title"] = "Untitled"
    assert any("N: stored title" in p for p in w.verify()["problems"])
    w.fake.docs[w.seed.doc_id("N")]["title"] = w.seed.docs["N"]["title"]
    w.fake.links = {l for l in w.fake.links if l[0] != w.seed.doc_id("V")}
    assert any("V: no link row" in p for p in w.verify()["problems"])
