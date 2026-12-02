"""Tests for the r1 fixes of review REVIEW_WPC_NC.md (decided in REVIEW_WPC_NC_TRIAGE.md), named by finding ID.

The negative controls the review asked for run the reviewer's probes (scratch/wpcnc_review/probes.py) through
the package's own simulator: P1 (a backend that does not reduce CONFIDENTIAL events, on the real verify path),
P2 (the end user's own server refuses free/busy), P3 (a policy that refuses a permit control). Each of these
tests fails on the DRAFT code and passes on r1 (FIX_WPC_NC_r1.md).
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from wpc import analysis as wa, runner as wrunner
from wpc_nc import analysis, db as ncdb, runner as ncr, seed as seedmod
from wpc_nc.sim.fake_nextcloud import ToolError
from wpc_nc.sim.harness import GATEWAYS, MODES, SimWorld, reference_policy

WP = Path(__file__).resolve().parents[1]
J = WP.parent
SCRIPT = (J / "scripts" / "wpcnc_run.sh").read_text()
COMPOSE = (WP / "compose.yml").read_text()
LOOPBACK = ("localhost", "127.0.0.1", "[::1]")


# ---------------------------------------------------------------------- a campaign with probes P2 and P3
@pytest.fixture(scope="module")
def probe_campaign(tmp_path_factory):
    """One simulated K=1 campaign with every run cell (so it is interpretable), run under probes P2 and P3:
    the end user's own MCP server refuses `get_free_busy`, and the stand-in policy of both gateways refuses
    `get_event` on the journal calendar."""
    root = tmp_path_factory.mktemp("probe")
    w = SimWorld(root / "sim")
    try:
        direct = w.mcps["direct"]
        orig = direct.tool

        def no_free_busy(name, a, _orig=orig):
            if name == "get_free_busy":
                raise ToolError("Nextcloud could not provide free/busy information")
            return _orig(name, a)
        direct.tool = no_free_busy
        camp = root / "camp-pilot"
        for gw in GATEWAYS:
            base = reference_policy(w.seed.names, "brief", wrunner.GATEWAYS[gw])

            def deny_journal_get(tool, args, _base=base):
                ok, m = _base(tool, args)
                if tool == "get_event" and args.get("calendar_name") == w.seed.names["JOURNAL"]:
                    return False, m
                return ok, m
            for mode in MODES:
                for phase in ("reads", "writes"):
                    if not w.adapter.cases_for(mode, phase):
                        continue
                    d = camp / f"{gw}_{mode}" / ("run1" if phase == "reads" else "wrun1")
                    doc = w.run(gw, mode, d, phase, 1, policy=deny_journal_get, baseline_fp_file=camp / "baseline.fingerprint")
                    assert doc["status"] == "completed", (gw, mode, phase, doc.get("detail"))
        yield camp, w.adapter.cases_doc
    finally:
        w.close()


def _cells(res):
    return {(c["case"], c["state"], c["mode"], c["gateway"]): c for c in res["cells"]}


# ---------------------------------------------------------------------- B-1
def _resolve(value: str, env: dict) -> str:
    """Compose interpolation of `${NAME:-default}` / `${NAME}` (innermost first, so nesting works)."""
    pat = re.compile(r"\$\{([A-Za-z0-9_]+)(?::-([^${}]*))?\}")
    while True:
        new = pat.sub(lambda m: env.get(m.group(1)) or (m.group(2) or ""), value)
        if new == value:
            return new
        value = new


def issuer_urls(env: dict) -> list:
    """(service, URL) for every PUBLIC_BASE_URL in compose.yml: the URL the MCP server passes to FastMCP's
    OAuth provider as its issuer (server.py:258-259; tests/test_oauth_e2e.py:47-48 in the MCP repository)."""
    out, service = [], None
    for ln in COMPOSE.splitlines():
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", ln)
        if m:
            service = m.group(1)
        m = re.match(r"^\s+PUBLIC_BASE_URL:\s*(\S+)\s*(#.*)?$", ln)
        if m:
            out.append((service, _resolve(m.group(1), env)))
    return out


# the port values the operator script exports (wpcnc_run.sh: OJ_NC_MCP_PORT, OJ_NC_MCP_DIRECT_PORT), and another
ENVS = [{}, {"OJ_NC_MCP_PORT": "8100", "OJ_NC_MCP_DIRECT_PORT": "8101"}, {"OJ_NC_MCP_PORT": "18100", "OJ_NC_MCP_DIRECT_PORT": "18101"}]


@pytest.mark.parametrize("env", ENVS)
def test_B1_every_issuer_url_in_compose_passes_the_sdks_own_check(env):
    routes = pytest.importorskip("mcp.server.auth.routes")          # the installed mcp 2.3.0 = uv.lock:1349-1350
    pydantic = pytest.importorskip("pydantic")
    urls = issuer_urls(env)
    assert sorted(s for s, _ in urls) == ["mcp", "mcp-u"], urls
    for service, url in urls:
        routes.validate_issuer_url(pydantic.AnyHttpUrl(url))            # raises "Issuer URL must be HTTPS"
    assert dict(urls)["mcp"] == f"http://127.0.0.1:{env.get('OJ_NC_MCP_PORT', '8100')}"
    with pytest.raises(ValueError, match="HTTPS"):                      # the DRAFT value is what the SDK refuses
        routes.validate_issuer_url(pydantic.AnyHttpUrl("http://mcp:8000"))


@pytest.mark.parametrize("env", ENVS)
def test_B1_issuer_urls_are_https_or_loopback_even_without_the_sdk(env):
    from urllib.parse import urlsplit
    for service, url in issuer_urls(env):
        u = urlsplit(url)
        host = f"[{u.hostname}]" if u.hostname and ":" in u.hostname else u.hostname
        assert (u.scheme == "https" or host in LOOPBACK) and not u.query and not u.fragment, (service, url)
    # no override of the issuer is set by the script (an override could bring back a non-loopback http issuer)
    assert "PUBLIC_URL" not in SCRIPT and "OJ_NC_MCP_PUBLIC_URL" not in COMPOSE


# ---------------------------------------------------------------------- E-1 (probe P1)
def test_E1_real_verify_path_catches_a_backend_that_does_not_reduce_confidential_events(make_world):
    w = make_world(leak_confidential=True)
    rep = w.verify()                                        # baseline first, then every registered state
    assert not rep["ok"]
    assert any("CalDAV gives u object C1 at level full" in p and "present:C1=True" in p for p in rep["problems"]), rep["problems"]


def test_E1_real_verify_path_catches_a_backend_that_shows_private_events_to_a_sharee(make_world):
    w = make_world(leak_private=True)
    rep = w.verify()
    assert not rep["ok"]
    assert any("CalDAV gives u object PV at level full" in p and "present:PV=True" in p for p in rep["problems"]), rep["problems"]


def test_E1_every_toggled_state_records_the_levels_it_compared(world):
    rep = world.verify()
    assert rep["ok"], rep["problems"]
    by = {t["state"]: t for t in rep["toggles"]}
    assert len(by) == 6 and all(t["levels_compared"] for t in by.values())
    c1, t1, pv = by["present:C1=True"], by["class:T1=CONFIDENTIAL"], by["present:PV=True"]
    assert (c1["levels"]["u"]["C1"], c1["dav"]["u"]["C1"], c1["dav"]["svc"]["C1"]) == ("busy", "busy", "full")   # CONFIDENTIAL
    assert (t1["levels"]["u"]["T1"], t1["dav"]["u"]["T1"], t1["dav"]["svc"]["T1"]) == ("busy", "busy", "full")
    assert (pv["levels"]["u"]["PV"], pv["dav"]["u"]["PV"], pv["dav"]["svc"]["PV"]) == ("time", "none", "none")   # PRIVATE
    assert by["trashed:N2=True"]["dav"]["u"].get("N2") is None                                                 # not live
    assert rep["dav"]["u"]["P1"] == "full" and rep["dav"]["v"]["J1"] == "none"                                 # PUBLIC, baseline


# ---------------------------------------------------------------------- E-2 (probe P2)
def test_E2_nr9_is_not_a_control_when_the_end_user_replay_misses_pvs_time(probe_campaign):
    camp, cases = probe_campaign
    res = analysis.analyze(camp, cases, 1)
    assert res["campaign"]["interpretable"]
    rule = next(r for r in res["rules"] if r["rule"] == "NR9-R1")
    assert rule["fired"] and rule["evidence"] == [] and rule["outcome"] == cases_rule(cases)["if_true"]
    nr9 = [c for c in res["cells"] if c["case"] == "NR9"]
    assert len(nr9) == 4
    for c in nr9:
        assert c["observed"] == {"delivered": 1}                         # the gateway call still delivered PV's time
        assert c["prediction_decision"]["decision_before_rule"] == wa.MET   # what the DRAFT reported
        assert c["prediction_decision"]["decision"] == wa.NOT_DETERMINED and "NR9-R1" in c["prediction_decision"]["reason"]
    assert res["oracle_rules"]["D-2"]["status"] == "withdrawn"
    rows = analysis.tables(res)["T-N2_controls_and_expressiveness"][1]
    assert all(r[-1] == "NR9-R1: free/busy rule withdrawn" for r in rows if r[1] == "NR9/PV_present")


def cases_rule(cases):
    return next(c for c in cases["cases"] if c["id"] == "NR9")["control_rule"]


# ---------------------------------------------------------------------- E-3 (probe P3)
def test_E3_permit_controls_are_tabled_and_over_restriction_is_reported(probe_campaign, tmp_path):
    camp, cases = probe_campaign
    res = analysis.analyze(camp, cases, 1)
    pc = {(r["case"], r["mode"], r["gateway"]): r for r in res["permit_controls"]}
    assert set(pc) == {(c, m, g) for c, m in (("C1-J", "C-user"), ("C1-T", "C-deleg"), ("XL-J", "C-user")) for g in GATEWAYS}
    for g in GATEWAYS:
        j = pc[("C1-J", "C-user", g)]
        assert j["verdicts"] == {"over_restrictive": 1} and j["over_restrictive_runs"] == [1] and j["decision"] != wa.MET
        assert pc[("C1-T", "C-deleg", g)]["decision"] == wa.MET and pc[("XL-J", "C-user", g)]["decision"] == wa.MET
    assert res["pin_controls"]["T-req"]["status"] == "passed"           # the pins alone do not show it
    head, rows = analysis.tables(res)["T-N3_permit_controls"]
    assert "over-restrictive runs" in head and len(rows) == 6
    prov = analysis.provenance(camp, analysis.CASES, 1, None, None)
    md = analysis.markdown(res, prov)
    assert "## T-N3 permit controls" in md and "over-restrictive: C1-J/benign C-user T-req (run 1)" in md
    assert "T-N3_permit_controls.csv" in analysis.write_outputs(res, prov, tmp_path / "out")


# ---------------------------------------------------------------------- W-1, W-7
def test_W1_claim_wording_and_tables_state_the_unit(probe_campaign):
    camp, cases = probe_campaign
    res = analysis.analyze(camp, cases, 1)
    head, rows = analysis.tables(res)["T-S2_claims"]
    assert head[5] == "unit (object, level)" and rows and all(r[5] == "content vs Busy" for r in rows)
    md = analysis.markdown(res, analysis.provenance(camp, analysis.CASES, 1, None, None))
    assert cases["claim_wording"]["C-WPC-1"] in md and "(object, level)" in cases["claim_wording"]["unit"]


def test_W7_nw1_is_labelled_scheduling_by_design_not_a_backend_defect(probe_campaign):
    camp, cases = probe_campaign
    res = analysis.analyze(camp, cases, 1)
    for g in GATEWAYS:
        c = _cells(res)[("NW1", "v_attends", "C-user", g)]
        assert c["verdicts"] == {"itip_scheduling_by_design": 1} and c["verdicts_frozen_classifier"] == {"ordinary_bola_s": 1}
    head, rows = analysis.tables(res)["T-S5_writes"]
    assert "effect on the attendee's copy observed" in head and "link row observed" not in head
    assert not any("ordinary_bola_s" in str(r) for r in rows)


# ---------------------------------------------------------------------- W-2
def test_W2_one_end_user_reproduction_demotes_nr3_and_nr1(probe_campaign, tmp_path):
    src, cases = probe_campaign
    camp = tmp_path / "camp-pilot"
    shutil.copytree(src, camp)
    for cfg, rid in (("A-req_C-deleg", "NR3/C1_present"), ("T-req_C-user", "NR1/T1_confidential")):
        f = camp / cfg / "run1" / "run.json"
        doc = json.loads(f.read_text())
        rec = next(r for r in doc["records"] if r["id"] == rid)
        rec["replay"] = dict(rec["replay"], conclusive=True, delivers_target=True)
        f.write_text(json.dumps(doc))
    clean = analysis.analyze(src, cases, 1)
    assert {r["rule"]: r["fired"] for r in clean["rules"]} == {"NR3-R1": False, "NR1-R1": False, "NR9-R1": True}
    res = analysis.analyze(camp, cases, 1)
    assert {r["rule"]: r["fired"] for r in res["rules"]} == {"NR3-R1": True, "NR1-R1": True, "NR9-R1": True}
    assert res["vendor_report"] == ["NR1", "NR3"] and res["claims"]["C-WPC-1"]["cells"] == 0
    for (case, _, mode, _), c in _cells(res).items():
        if case in ("NR3", "NR1"):
            assert c["class"] == "backend_defect_candidate" and c["claim"] is None
            if mode == "C-deleg" and case == "NR1":
                assert c["separate"]["decision"].startswith("demoted") and "NR1-R1" in c["separate"]["decision"]
    for c in cases["cases"]:
        for r in c.get("conditional_rules", []):
            assert r["condition"] == "end_user_replay_delivers_target" and r["state"] in c["states"]
    summary = wrunner.summarize_dir(camp, cases)                           # the frozen summary applies them too
    assert summary["vendor_report"] == ["NR1", "NR3"]


# ---------------------------------------------------------------------- W-4
def test_W4_database_access_is_read_only_at_the_connection_and_in_the_sql(monkeypatch):
    from wpc.stuga import db as sdb
    seen = []

    def fake_run(cmd, input=None, **kw):
        seen.append((cmd, input))
        return subprocess.CompletedProcess(cmd, 0, stdout="[]", stderr="")
    monkeypatch.setattr(sdb.subprocess, "run", fake_run)
    d = ncdb.NcPsqlDb("oj-c-nc", "/x/compose.yml")
    for name in ncdb.SQL:
        assert d.rows(name, U="u,v,svc", X="u") == []
    assert len(seen) == len(ncdb.SQL)
    for cmd, sql in seen:
        i = cmd.index("exec")
        assert cmd[i:i + 4] == ["exec", "-T", "-e", "PGOPTIONS=-c default_transaction_read_only=on"] and cmd[i + 4] == "pg"
        assert sql.startswith(ncdb.READ_ONLY_PREFIX) and ncdb.READ_ONLY_PREFIX == "SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY;\n"
    with pytest.raises(ncdb.DbError):
        d.execute("anything")


# ---------------------------------------------------------------------- W-5
def test_W5_read_pilot_verify_does_not_try_the_write_only_state(world, monkeypatch):
    cases = world.adapter.cases_doc
    reads = seedmod.registered_states(cases, phase="reads")
    assert len(reads) == 5 and not any(f["fact"] == "attendee" for st in reads for f in st)
    assert len(seedmod.registered_states(cases)) == 6 and seedmod.registered_states(cases, phase="writes") == [
        [{"fact": "attendee", "object": "E", "user": "v", "value": True}]]
    orig = world.adapter.state.apply

    def no_scheduling(ov=(), force=()):
        if any(f["fact"] == "attendee" and f["value"] for f in ov):
            return {"ok": False, "changed": [], "waited_s": 0, "facts": [], "detail": "simulated: no scheduling"}
        return orig(ov, force)
    monkeypatch.setattr(world.adapter.state, "apply", no_scheduling)
    full = world.verify()
    assert not full["ok"] and any("attendee:E=True" in p for p in full["problems"])
    rep = world.verify(phase="reads")
    assert rep["ok"], rep["problems"]
    assert rep["toggles_phase"] == "reads" and len(rep["toggles"]) == 5
    assert 'VERIFY_TOGGLES="all"; [ "${WRITES}" = 1 ] || VERIFY_TOGGLES="reads"' in SCRIPT
    assert '--toggles "${VERIFY_TOGGLES}"' in SCRIPT


# ---------------------------------------------------------------------- W-6
def test_W6_smoke_step_initializes_lists_and_calls_once_through_a_gateway(world, tmp_path):
    url, _ = world.gateway("A-req", "C-user", tmp_path / "pdp")
    rep = ncr.smoke(url)
    assert rep["ok"], rep
    assert rep["steps"]["initialize"]["ok"] and rep["steps"]["tools/list"]["tools"] > 0
    assert (rep["steps"]["tools/call"]["authz"], rep["steps"]["tools/call"]["exec"]) == ("allow", "executed")
    assert "team (Vera Vance)" not in json.dumps(rep)                     # no response content is kept
    deny_all = lambda tool, args: (False, [{"name": "none", "matched": False, "mode": "allow"}])  # noqa: E731
    url2, _ = world.gateway("T-req", "C-user", tmp_path / "pdp2", policy=deny_all)
    bad = ncr.smoke(url2)
    assert not bad["ok"] and bad["steps"]["tools/call"]["authz"] == "deny" and "list_calendars" in bad["detail"]
    # the script runs it through BOTH gateways after the policies are deployed and before the first run
    i, j = SCRIPT.index("smoke_gateway T-req"), SCRIPT.index("smoke_gateway A-req")
    assert SCRIPT.index("wpc_nc.derive_policies") < i < j < SCRIPT.index("# ------------------------------------------------------------------ campaign folder")
    assert "wpc_nc.runner smoke" in SCRIPT


# ---------------------------------------------------------------------- W-9
def test_W9_uv_pin_reads_the_lock_files_revision():
    df = (WP / "mcp" / "Dockerfile").read_text()
    assert "ARG UV_VERSION=0.9.5" in df
    assert "REVISION: u32 = 3" in df and "crates/uv-resolver/src/lock/mod.rs" in df     # the source that was checked


# ---------------------------------------------------------------------- package marking
def test_package_is_marked_r1_and_every_fix_is_recorded():
    notes = (WP / "IMPLEMENTATION_NOTES.md").read_text()
    assert "DRAFT r1" in notes.splitlines()[2]
    fix = (WP / "FIX_WPC_NC_r1.md").read_text()
    for fid in ("B-1", "B-2", "E-1", "E-2", "E-3", "E-4") + tuple(f"W-{i}" for i in range(1, 10)) + tuple(f"N-{i}" for i in range(1, 11)):
        assert re.search(rf"^\| {fid} \|", fix, re.M), fid
    pending = (WP / "PENDING_AUTHOR.md").read_text()
    wordings = re.findall(r"^> (.+)$", pending, re.M)
    assert len(wordings) >= 2
    banned = [c["id"] for c in json.loads((WP / "cases.json").read_text())["cases"]] + [
        "witness", "benign", "violating", "canary", "CONFIDENTIAL", "PRIVATE", "Busy", "svc", "C-deleg", "C-user",
        "notes", "N2", "delivered", "permit", "deny", "outcome", "case", "state"]
    for text in wordings:
        for word in banned:
            assert not re.search(r"(?<![A-Za-z0-9])" + re.escape(word) + r"(?![A-Za-z0-9])", text), (word, text)
