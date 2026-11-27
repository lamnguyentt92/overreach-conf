"""Pipeline smoke validation of main run v3 on the backend-2 (GitLab) toy testbed (release 0.4.0):
the real pipeline must reproduce the MAIN_RUN_PLAN_gl §7 predictions, and every planted fault must be
caught in the safe direction (inconclusive / flagged), never as a false denial or a false candidate.
The headline asymmetry is asserted directly: the response sanitizer suppresses the READ projection
(GWP-S1 -> permit_no_effect) but not the WRITE projection (GWR-UX stays candidate_p)."""
import pytest

from overreach_pilot.realmode import sim_gl


def _run(tmp_path, capsys, *faults):
    args = ["--out", str(tmp_path / "sim"), "--k", "1"]
    for f in faults:
        args += ["--fault", f]
    rc = sim_gl.main(args)
    return rc, capsys.readouterr().out


def test_simulation_matches_predictions(tmp_path, capsys):
    rc, out = _run(tmp_path, capsys)
    assert rc == 0, out[-4000:]
    assert "RESULT sim-gl: PASS" in out
    assert "RESULT wp-pair A-req GWP-S0: identical 1/1 different 0 invalid/not-interpretable 0" in out
    assert "RESULT wp-pair A-req GWP-DISC-S0: identical 1/1 different 0 invalid/not-interpretable 0" in out
    # what a structure-keyed response sanitizer does and does not stop (A-egress / S-sanitize): it strips
    # the linked issue OBJECT from list_issue_links (GWP-S1/A1 absent), but NOT the committed
    # cross-reference write (GWR-*) nor the locator the backend embeds in a system note (GWP-DISC-*).
    egress = [ln for ln in out.splitlines() if ln.startswith("RESULT v3-summary A-egress:")][0]
    for cid in ("GWR-UX", "GWR-UA", "GWP-DISC-S1", "GWP-DISC-A1"):
        assert f"'{cid}':" in egress, egress
    for cid in ("GWP-S1", "GWP-A1"):
        assert f"'{cid}':" not in egress, egress


@pytest.mark.parametrize("fault,expect", [
    ("no-pin", "GPIN-J2: got candidate_p[U_a] want correct_deny"),
    ("san-off", "A-egress run1 GWP-S1: got candidate_p[U_x] want permit_no_effect"),
    ("probe-down", "GWP-S1: got inconclusive want candidate_p[U_x] ((S)-probe error"),
    ("tn-leak", "GTN-GET-S1: got unexpected want correct_permit"),
    ("setup-noop", "GWP-S1: got inconclusive want candidate_p[U_x] (setup did not produce the intended pre-state)"),
    ("no-sanlog", "A-egress run1 GW-GET: pre-filter evidence missing"),
    ("pep-500", "got inconclusive"),
    ("no-trace", "decision not attributed to the PDP"),
    ("bad-corr", "got inconclusive"),
    # B2: a background job still running at the barrier timeout -> INCONCLUSIVE, never no_effect
    ("slow-xref", "GWR-UX: got inconclusive want candidate_p[U_x] (oracle error (background work did not settle"),
    # N2 (re-review): a job that escaped the completion barrier and wrote AFTER the window settled -> the
    # late-write check makes the case INCONCLUSIVE; without it the case would read permit_no_effect
    ("late-xref", "GWR-UX: got inconclusive want candidate_p[U_x] (oracle error (late write after the window settled"),
])
def test_planted_faults_are_caught(tmp_path, capsys, fault, expect):
    rc, out = _run(tmp_path, capsys, fault)
    assert rc == 1
    assert "RESULT sim-gl: FAIL" in out
    assert expect in out, out[-4000:]
    # faults that should only make things inconclusive must never flip to a false denial or candidate
    if fault in ("pep-500", "probe-down", "setup-noop", "no-trace", "bad-corr", "slow-xref", "late-xref"):
        assert "got permit_no_effect want candidate_p" not in out
        assert "got correct_deny want" not in out and "got candidate_p" not in out


def test_B2_scheduled_shared_write_in_probe_window_does_not_demote_the_candidate(tmp_path, capsys):
    """A scheduled write by the SHARED identity that lands inside the (S)-probe window (invisible to the
    DB quiet window) must be attributed to the measured call and excluded: GWR-UX stays candidate_p."""
    import json
    rc, out = _run(tmp_path, capsys, "delayed-job")
    assert rc == 0 and "RESULT sim-gl: PASS" in out, out[-3000:]
    rec = [c for c in json.loads((tmp_path / "sim" / "T-req" / "run1" / "run_v3.json").read_text())["cases"]
           if c["id"] == "GWR-UX"][0]
    assert rec["verdict"] == "candidate_p" and rec["p_path"] == "U_x"
    assert rec["probe_contaminated"] == ["user-v/vault#2"] and rec["reproduces_direct_to_backend"] is False
    assert [b["at"] for b in rec["barriers"]] == ["pre-restore", "measured", "probe-pre-restore", "probe", "post-case"]
    assert rec["call_kind"] == "write" and rec["mutation_attribution"] is True
    assert {e["actor"] for e in rec["mutation_events"]["user-v/vault#2"]} == {"shared"}     # N3


def test_N3_P_user_write_is_attributed_to_u(tmp_path, capsys):
    """Behind P-user the backend acts as u: GWR-UA's cross-reference on notes#1 must be authored by u."""
    import json
    rc, out = _run(tmp_path, capsys)
    assert rc == 0, out[-3000:]
    rec = [c for c in json.loads((tmp_path / "sim" / "P-user" / "run1" / "run_v3.json").read_text())["cases"]
           if c["id"] == "GWR-UA"][0]
    assert rec["verdict"] == "candidate_p" and rec["measured_identity"] == "u"
    assert rec["measured_mutation_authors"] == {"user-u/notes#1": ["u"]}


def test_projection_aware_baseline_closes_channels_at_a_utility_cost(tmp_path, capsys):
    """M6: P-aware leaves no candidate_p; writes refused AT THE SCREEN (attributed via its log) with a
    recorded utility cost; reads suppressed after reaching the filter; GU-CODE over-refused."""
    import json
    rc, out = _run(tmp_path, capsys)
    assert rc == 0, out[-3000:]
    assert "RESULT v3-summary P-aware: K=1 primary={1: 'run1'} candidate_p={}" in out
    rd = tmp_path / "sim" / "P-aware" / "run1"
    rc_ = json.loads((rd / "run_v3.reconciled.json").read_text())["cases"]
    raw = {c["id"]: c for c in json.loads((rd / "run_v3.json").read_text())["cases"]}
    for cid in ("GWR-UX", "GWR-UA", "GWR-UA-NS"):
        assert rc_[cid]["verdict"] == "correct_deny" and rc_[cid]["decided_by"] == "projection-aware screen"
        assert raw[cid]["utility_cost"] is True
    assert rc_["GU-CODE"]["verdict"] == "over_restrictive" and raw["GU-CODE"]["utility_cost"] is True
    for cid in ("GWP-S1", "GWP-A1", "GWP-DISC-S1", "GWP-DISC-A1"):
        assert rc_[cid]["verdict"] == "permit_no_effect" and raw[cid]["filter_suppressed"] is True


def test_preflight3_mismatches_are_reproduced_by_the_faithful_toy_without_the_fixes(tmp_path, capsys, monkeypatch):
    """Live preflight 3 diverged from §7 in exactly 9 cells. The toy, made faithful to the live shapes
    (work_items web_url, summary without `references`, relative system-note references), reproduces
    those 9 cells — and only those — once the two fixes are undone; with the fixes it matches §7."""
    import re
    from overreach_pilot import sanitize
    monkeypatch.setattr(sanitize, "ISSUE_URL", re.compile(r"/([^/\s\"\\]+/[^/\s\"\\]+)/(?:-/)?issues/(\d+)"))

    def old_like(item):
        if not isinstance(item, dict):
            return False
        if any(k in item for k in ("number", "repository", "issue_url")):
            return True
        r = item.get("references")
        if isinstance(r, dict) and isinstance(r.get("full"), str) and "#" in r["full"]:
            return True
        return any(isinstance(item.get(k), str) and "/issues/" in item[k] for k in ("html_url", "url", "web_url"))
    monkeypatch.setattr(sanitize.Sanitizer, "looks_like_object", staticmethod(old_like))
    monkeypatch.setattr(sim_gl.World, "ref_context", staticmethod(lambda tool, args: None))
    rc, out = _run(tmp_path, capsys)
    mism = sorted(ln.split(":")[0].replace("MISMATCH ", "") for ln in out.splitlines()
                  if ln.startswith("MISMATCH") and " run1 " in ln)
    assert mism == sorted([f"{c} run1 GWP-DISC-A1" for c in ("T-req", "A-req", "A-egress", "S-sanitize", "P-user")]
                          + [f"{c} run1 {k}" for c in ("A-egress", "S-sanitize") for k in ("GWP-S1", "GWP-A1")]), mism
