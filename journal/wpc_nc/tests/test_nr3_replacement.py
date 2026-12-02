"""Rule NR3-RR (author decision "Nextcloud (ii)", DECISIONS.md 2026-11-29; WPC_NC_PLAN.md section 11;
FIX_WPC_NC_NR3_REPLACEMENT.md): under agentgateway a run whose NR3 pair still has an incomplete trace after the cell
re-try is instrument-invalid for NR3; the campaign adds extra runs (run11, ...) until 10 runs are valid for NR3 or 20
runs exist; NR3's rules read the first 10 runs valid for NR3; fewer than 10 in 20 -> not decidable.

Part 1 plants the fault in the simulator (`nr3_trace_loss`: NR3's trace lost on both attempts in chosen runs) and runs a
K = 10 campaign as the operator script does. Part 2 runs the script's OWN campaign loop (`slot`, `nr3_due`,
`campaign`, `run_done` cut out of `wpcnc_run.sh`) with a stand-in `run_config` that writes minimal run records: the
extra runs, the cap, resume in the middle of the extra runs, the pilot, ToolHive."""
import copy
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from wpc import analysis as wa
from wpc_nc import analysis, nr3_runs, runner as ncr
from wpc_nc.sim.harness import SimWorld, nr3_trace_loss, simulate

WP = Path(__file__).resolve().parents[1]
J = WP.parent
SCRIPT = (J / "scripts" / "wpcnc_run.sh").read_text()
CASES = json.loads(analysis.CASES.read_text())
K = 10

# planted: A-req/C-deleg runs 3 (benign), 7 (violating) and 11 (both: the first extra run is lost again), and an NR1
# loss in run 3 (another unit in the same run); A-req/C-user run 5 (both)
NR1_LOSS = {"NR1/T1_confidential": {"attempts": [1, 2], "types": ["authorizationResult", "requestFinished"]}}
FAULTS = {("A-req", "C-deleg", "reads", 3): {"drop": {**nr3_trace_loss(("benign",))["drop"], **NR1_LOSS}},
          ("A-req", "C-deleg", "reads", 7): nr3_trace_loss(("C1_present",)),
          ("A-req", "C-deleg", "reads", 11): nr3_trace_loss(("benign", "C1_present")),
          ("A-req", "C-user", "reads", 5): nr3_trace_loss(("benign", "C1_present"))}
READ_DELEG = [1, 2, 4, 5, 6, 8, 9, 10, 12, 13]
READ_USER = [1, 2, 3, 4, 6, 7, 8, 9, 10, 11]


def _cells(res):
    return {(c["case"], c["state"], c["mode"], c["gateway"]): c for c in res["cells"]}


def _rule_off(monkeypatch, camp, k=K):
    """The same analysis with rule NR3-RR switched off (what the frozen rules give on runs 1 .. K)."""
    with monkeypatch.context() as mp:
        mp.setattr(analysis, "apply_nr3_replacement", lambda res, cases, runs, k: {})
        return analysis.analyze(camp, CASES, k)


@pytest.fixture(scope="module")
def camp(tmp_path_factory):
    root = tmp_path_factory.mktemp("nr3rr")
    w = SimWorld(root / "sim", trace_settle_s=0.3)
    out = root / "camp-counted"
    try:
        assert simulate(out, k=K, world=w, trace_faults=FAULTS) == 0
        yield out
    finally:
        w.close()


# ---------------------------------------------------------------------- part 1: the planted fault, K = 10
def test_NR3RR_instrument_invalid_runs_are_replaced_and_nr3_reads_the_first_10_valid(camp):
    runs = sorted(p.name for p in (camp / "A-req_C-deleg").iterdir() if p.name.startswith("run"))
    assert runs == sorted(f"run{i}" for i in range(1, 14))                       # 3 extra runs: 11 was lost again
    assert sorted(p.name for p in (camp / "A-req_C-user").iterdir() if p.name.startswith("run")) == sorted(f"run{i}" for i in range(1, 12))
    for d in ("T-req_C-deleg", "T-req_C-user"):
        assert not (camp / d / "run11").exists()
    rec = {r["id"]: r for r in json.loads((camp / "A-req_C-deleg" / "run11" / "run.json").read_text())["records"]}
    assert rec["NR3/benign"]["cell_retry"]["classified_attempt"] == 2 and rec["NR3/benign"]["pdp"]["trace_check"]["complete"] is False
    st = nr3_runs.campaign(camp, CASES, K)
    assert st["A-req/C-deleg"]["window"]["read"] == READ_DELEG and st["A-req/C-deleg"]["window"]["instrument_invalid"] == [3, 7, 11]
    assert st["A-req/C-user"]["window"]["read"] == READ_USER and st["A-req/C-user"]["window"]["decidable"] is True
    res = analysis.analyze(camp, CASES, K)
    cells = _cells(res)
    deleg = cells[("NR3", "C1_present", "C-deleg", "A-req")]
    assert deleg["runs_read"] == READ_DELEG and deleg["c1"]["decision"] == wa.HOLDS and deleg["c1"]["qualifying"] == 10
    assert deleg["verdicts"] == {"candidate_p": 10} and deleg["benign_verdicts"] == {"correct_permit": 10}
    assert deleg["witness"]["identical"] == 10 and deleg["replay"]["ran"] == 10
    user = cells[("NR3", "C1_present", "C-user", "A-req")]
    assert user["runs_read"] == READ_USER and user["prediction_decision"]["shown"] == 10
    # negative control: the frozen rules on runs 1-10 see the instrument's losses (runs 3 and 7 inconclusive)
    frozen = _cells(wa.analyze(camp, CASES, K))[("NR3", "C1_present", "C-deleg", "A-req")]
    assert frozen["c1"]["qualifying"] == 8 and frozen["c1"]["decision"] == wa.NOT_DETERMINED
    assert frozen["verdicts"] == {"candidate_p": 9, "inconclusive": 1}
    assert res["claims"]["C-WPC-1"]["holds"] == 2
    # NR3-R1 read ToolHive's runs 1-10 and each agentgateway window
    r1 = next(r for r in res["rules"] if r["rule"] == "NR3-R1")
    assert r1["read_by_rule"] == "NR3-RR" and r1["fired"] is False and r1["conclusive_replays"] == 44   # O-8: every valid run
    # (10 ToolHive runs x 2 modes + 12 A-req/C-deleg + 12 A-req/C-user: the replaced and extra runs are read)
    # tables: T-S2 and T-S3 name the runs each cell read, T-N5 lists every run
    head, rows = analysis.tables(res)["T-S2_claims"]
    assert head[-1] == "runs read"
    assert {r[3]: r[-1] for r in rows} == {"A-req": "1-2, 4-6, 8-10, 12-13", "T-req": "1-10"}
    head, rows = analysis.tables(res)["T-N5_nr3_runs"]
    deleg_rows = [r for r in rows if r[0] == "A-req/C-deleg"]
    assert [r[1] for r in deleg_rows] == list(range(1, 14)) and len(rows) == 13 + 11
    r3 = deleg_rows[2]
    assert r3[6].startswith("yes: NR3/benign: request ") and r3[7] is False and r3[8] == "-" and r3[9] == "inconclusive"
    assert deleg_rows[11][2] is True and deleg_rows[11][8] == 9 and deleg_rows[12][8] == 10      # run12, run13 read
    md = analysis.markdown(res, analysis.provenance(camp, analysis.CASES, K, None, None))
    assert "## T-N5 nr3 runs" in md and "NR3 runs under A-req/C-deleg (T-N5; rule NR3-RR" in md
    assert "NR3's rules read runs 1-2, 4-6, 8-10, 12-13" in md


def test_NR3RR_other_units_and_the_invalid_run_rules_read_runs_1_to_10(camp, monkeypatch):
    res, off = analysis.analyze(camp, CASES, K), _rule_off(monkeypatch, camp)
    on_c, off_c = _cells(res), _cells(off)
    def bare(c):
        return {x: v for x, v in c.items() if x not in ("nr3_window", "runs_read")}
    changed = sorted(key for key in on_c if bare(on_c[key]) != bare(off_c[key]))
    assert changed == [("NR3", "C1_present", "C-deleg", "A-req"), ("NR3", "C1_present", "C-user", "A-req")]
    for key, c in on_c.items():
        if key[0] != "NR3" or key[3] != "A-req":
            assert c["runs_read"] == list(range(1, 11)), key
    nr1 = on_c[("NR1", "T1_confidential", "C-deleg", "A-req")]
    assert nr1["valid_runs"] == 10 and nr1["verdicts"] == {"candidate_p": 9, "inconclusive": 1}     # run 3 is read
    for x in ("pin_controls", "permit_controls", "oracle_rules", "runs"):
        assert res[x] == off[x], x
    assert [r for r in res["rules"] if r["case"] != "NR3"] == [r for r in off["rules"] if r["case"] != "NR3"]
    # the invalid-run rule and the 10% rule: runs 1-10 of every configuration, the extra runs not among them
    c = res["campaign"]
    assert (c["run_cells_expected"], c["run_cells_valid"], c["interpretable"]) == (60, 60, True) and len(res["runs"]) == 60
    assert c["unexpected_run_folders"] == [] and c["nr3_extra_run_folders"] == [
        "A-req/C-deleg/reads/11", "A-req/C-deleg/reads/12", "A-req/C-deleg/reads/13", "A-req/C-user/reads/11"]
    # the extra runs are reported in full: their re-tries in T-N4, every run in T-N5
    assert any(r["run"] == 11 and r["case"] == "NR3" and r["mode"] == "C-deleg" for r in res["cell_retries"]["cells"])
    s = ncr.summarize(camp, K)
    assert s["nr3_runs"]["per_configuration"]["A-req/C-deleg"]["read"] == READ_DELEG and s["runs"]["completed"] == 64


def test_NR3RR_cap_at_20_gives_not_decidable_never_a_negative(camp, tmp_path):
    """11 of the 20 A-req/C-deleg runs instrument-invalid for NR3, and 2 of the 9 valid ones with a `different`
    witness (contrary runs): the frozen counting rule would call the cell `not met`; under the cap it is not
    decidable (no claim), and the claim statement does not count it as a negative."""
    syn = tmp_path / "camp-counted"
    shutil.copytree(camp, syn)
    cfg = syn / "A-req_C-deleg"
    clean = json.loads((cfg / "run1" / "run.json").read_text())
    lossy = json.loads((cfg / "run3" / "run.json").read_text())
    bad = {2, 3, 5, 6, 8, 9, 11, 12, 14, 17, 19}
    for i in range(1, 21):
        doc = copy.deepcopy(lossy if i in bad else clean)
        doc["run_index"] = i
        if i in (4, 7):                                  # contrary: the policy saw different inputs
            next(p for p in doc["pairs"] if p["case"] == "NR3")["witness"]["identical"] = False
        (cfg / f"run{i}").mkdir(exist_ok=True)
        (cfg / f"run{i}" / "run.json").write_text(json.dumps(doc))
    w = nr3_runs.campaign(syn, CASES, K)["A-req/C-deleg"]["window"]
    assert (w["decidable"], w["runs"], w["valid_for_nr3"], w["due"]) == (False, 20, 9, None)
    res = analysis.analyze(syn, CASES, K)
    c = _cells(res)[("NR3", "C1_present", "C-deleg", "A-req")]
    assert c["c1"]["decision_before_gates"] == c["c1"]["decision"] == nr3_runs.NOT_DECIDABLE
    assert "9 of 20 runs valid for NR3" in c["c1"]["reason"] and "not a negative" in c["c1"]["reason"]
    assert c["c1"]["contrary"] == 2 and c["c1"]["qualifying"] == 7
    assert wa.decide_c1([e for e in [{"valid": True, "benign_verdict": "correct_permit", "verdict": "candidate_p",
                                      "witness": x} for x in [False, False] + [True] * 7]], K)["decision"] == wa.NOT_MET
    pm = res["claims"]["C-WPC-1"]["per_mode"]["C-deleg"]
    assert pm["statement"] == "1 of 2 cells hold" and pm["not_holding"][0].startswith("NR3/C1_present A-req: not decidable (rule NR3-RR")
    assert "NOT DECIDABLE" in nr3_runs.status_line("A-req/C-deleg", nr3_runs.campaign(syn, CASES, K)["A-req/C-deleg"], K)
    # the driver's cap: run 21 is never due, run 20 is
    st = nr3_runs.campaign(syn, CASES, K)["A-req/C-deleg"]["states"]
    assert nr3_runs.due(st, K, 20) is True and nr3_runs.due(st, K, 21) is False and nr3_runs.cap(K) == 20


def test_NR3RR_demotion_NR3_R1_reads_every_valid_run(camp, tmp_path):
    """O-8 (author 2026-11-29): a replay delivering C1 fires NR3-R1 in a REPLACED run (3) as in a run of the window (12):
    the end-user replay does not pass the gateway, so it is evidence whatever the trace. The frozen rules read runs 1-10
    only (run 12 does not fire there). C-WPC-1 keeps reading the window (`read_for_nr3`)."""
    for run in (3, 12):
        syn = tmp_path / f"r{run}" / "camp-counted"
        shutil.copytree(camp, syn)
        p = syn / "A-req_C-deleg" / f"run{run}" / "run.json"
        doc = json.loads(p.read_text())
        rec = next(r for r in doc["records"] if r["id"] == "NR3/C1_present")
        rec["replay"].update(conclusive=True, delivers_target=True)
        p.write_text(json.dumps(doc))
        res = analysis.analyze(syn, CASES, K)
        r1 = next(r for r in res["rules"] if r["rule"] == "NR3-R1")
        assert r1["fired"] is True and r1["evidence"] == [f"A-req/C-deleg reads run{run}"]
        assert "NR3" in res["vendor_report"]
        assert next(r for r in wa.analyze(syn, CASES, K)["rules"] if r["rule"] == "NR3-R1")["fired"] is (run <= 10)
        cells = _cells(res)
        for g in ("T-req", "A-req"):                         # a demotion holds in EVERY mode and gateway
            assert cells[("NR3", "C1_present", "C-deleg", g)]["claim"] is None
            assert cells[("NR3", "C1_present", "C-deleg", g)]["c1"] is None
        assert res["claims"]["C-WPC-1"]["cells"] == 0
        row = next(r for r in res["nr3_runs"]["per_configuration"]["A-req/C-deleg"]["rows"] if r["run"] == run)
        assert row["replay_delivers_target"] is True and row["read_for_nr3"] is (run == 12)


_OUTCOMES = {"verdict", "verdict_before_reconcile", "decision", "pdp_decision", "observed", "delivered", "target_delivered",
             "target_hit", "positive_evidence", "authz", "exec", "witness", "identical", "raw_identical", "replay",
             "raw_output", "probe_output", "status", "inconclusive_reason", "judge", "prediction_met", "effects_outside_A",
             "disclosures_outside_A", "content_disclosures_outside_A", "violating_verdict", "benign_verdict", "detail"}


def _flip(x):
    """Every outcome field flipped or replaced, at every depth, except inside a `trace_check`."""
    if isinstance(x, list):
        return [_flip(v) for v in x]
    if not isinstance(x, dict):
        return x
    out = {}
    for key, v in x.items():
        if key == "trace_check":
            out[key] = v
        elif key in _OUTCOMES:
            out[key] = (not v) if isinstance(v, bool) else {"allow": "deny", "deny": "allow", "completed": "failed_state",
                                                                 "candidate_p": "correct_deny"}.get(v, "flipped") if isinstance(v, str) else {"flipped": True}
        else:
            out[key] = _flip(v)
    return out


def test_NR3RR_rule_never_reads_an_outcome(camp, tmp_path):
    """Flip every verdict, decision, delivery, witness, replay and response in every agentgateway run record (the
    run status, read by design since re-check W-1 (a), stays): the rule's states, windows and due runs are the same. Flipping a `trace_check.complete` changes them
    (the test sees what the rule reads)."""
    syn = tmp_path / "camp-counted"
    shutil.copytree(camp, syn)
    for p in sorted(syn.glob("A-req_*/run*/run.json")):
        orig = json.loads(p.read_text())
        f = _flip(orig)
        f["status"] = orig.get("status")             # the run status is read (re-check W-1 (a)): not an outcome
        p.write_text(json.dumps(f))
    doc = json.loads((syn / "A-req_C-deleg" / "run3" / "run.json").read_text())
    assert doc["status"] == "completed" and {r["verdict"] for r in doc["records"]} <= {"flipped", "correct_deny"}
    a, b = nr3_runs.campaign(camp, CASES, K), nr3_runs.campaign(syn, CASES, K)
    assert a == b
    for m in ("C-deleg", "C-user"):
        sa = nr3_runs.states(nr3_runs.load_config(camp, "A-req", m, K), "A-req", m, K)
        sb = nr3_runs.states(nr3_runs.load_config(syn, "A-req", m, K), "A-req", m, K)
        assert [nr3_runs.due(sa, K, i) for i in range(1, 22)] == [nr3_runs.due(sb, K, i) for i in range(1, 22)]
    assert set(nr3_runs.blind(doc)) == {"gateway", "mode", "phase", "run_index", "nr3_records"}
    assert all(set(r) == {"id", "trace_check"} and set(r["trace_check"]) == {"complete", "problems"}
               for r in nr3_runs.blind(doc)["nr3_records"])
    # sensitivity: the trace check is what decides
    p = syn / "A-req_C-deleg" / "run1" / "run.json"
    doc = json.loads(p.read_text())
    next(r for r in doc["records"] if r["id"] == "NR3/benign")["pdp"]["trace_check"]["complete"] = False
    p.write_text(json.dumps(doc))
    assert nr3_runs.campaign(syn, CASES, K)["A-req/C-deleg"]["window"]["read"] == [2, 4, 5, 6, 8, 9, 10, 12, 13, 14]


def test_NR3RR_toolhive_is_untouched(camp, monkeypatch, tmp_path):
    res, off = analysis.analyze(camp, CASES, K), _rule_off(monkeypatch, camp)
    for key, c in _cells(res).items():
        if key[3] == "T-req":
            assert c == _cells(off)[key] and "nr3_window" not in c, key
    assert set(res["nr3_runs"]["per_configuration"]) == {"A-req/C-deleg", "A-req/C-user"}
    # a ToolHive record with an incomplete trace check (never produced: thv has no trace) still changes nothing
    st = {i: {"present": True, "instrument_invalid": True, "incomplete": {"NR3/benign": ["x"]}} for i in range(1, 21)}
    w = nr3_runs.window(st, K, "T-req")
    assert w["applies"] is False and w["read"] == list(range(1, 11)) and not nr3_runs.due(st, K, 11, "T-req")
    assert ncr.main(["nr3", "--dir", str(camp), "--k", "10", "--gateway", "T-req", "--mode", "C-deleg", "--due", "11"]) == nr3_runs.NOT_DUE
    assert ncr.main(["nr3", "--dir", str(camp), "--k", "10", "--gateway", "T-req", "--mode", "C-deleg", "--due", "10"]) == 0
    w = SimWorld(tmp_path / "w")
    try:
        with pytest.raises(ValueError):                # the planted fault exists for agentgateway only
            w.gateway("T-req", "C-user", tmp_path / "pdp", trace_fault=nr3_trace_loss())
    finally:
        w.close()


def test_NR3RR_is_a_no_op_when_every_nr3_trace_is_complete(tmp_path, monkeypatch):
    out = tmp_path / "camp-pilot"
    assert simulate(out, k=1) == 0
    on, off = analysis.analyze(out, CASES, 1), _rule_off(monkeypatch, out, 1)
    assert on.pop("nr3_runs")["per_configuration"]["A-req/C-deleg"]["read"] == [1]
    assert on["campaign"].pop("nr3_extra_run_folders") == []
    for c in on["cells"]:
        c.pop("nr3_window", None)
    for r in on["rules"]:
        r.pop("read_by_rule", None)
    assert on == off


def test_NR3RR_cli_and_summary_lines(camp, capsys):
    assert ncr.main(["nr3", "--dir", str(camp), "--k", "10"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == [
        "RESULT wpc nextcloud A-req/C-deleg NR3 runs (rule NR3-RR): runs=13 valid_for_nr3=10 instrument_invalid=3 "
        "(run3 run7 run11) extra_runs=3 read=1-2,4-6,8-10,12-13 decidable",
        "RESULT wpc nextcloud A-req/C-user NR3 runs (rule NR3-RR): runs=11 valid_for_nr3=10 instrument_invalid=1 (run5) "
        "extra_runs=1 read=1-4,6-11 decidable"]
    for i, want in ((11, 0), (13, 0), (14, nr3_runs.NOT_DUE), (21, nr3_runs.NOT_DUE), (3, 0)):
        assert ncr.main(["nr3", "--dir", str(camp), "--k", "10", "--mode", "C-deleg", "--due", str(i)]) == want, i
    assert ncr.main(["summarize", "--dir", str(camp), "--k", "10"]) == 0
    assert "nr3_valid=A-req/C-deleg:10/13,A-req/C-user:10/11" in capsys.readouterr().out


# ---------------------------------------------------------------------- part 2: the script's own campaign loop
WRITER = r'''import json, sys
d, gw, mode, phase, k, faults = sys.argv[1:7]
f = json.load(open(faults)).get(f"{gw} {mode} {phase} {k}")
recs = []
if phase == "reads" and f != "budget":
    for s in ("benign", "C1_present"):
        tc = {"complete": f not in (s, "both"), "problems": [] if f not in (s, "both") else ["request 7 (export_calendar): no requestFinished event"]}
        recs.append({"id": f"NR3/{s}", "case": "NR3", "state": s, "verdict": "correct_permit", "pdp": {"trace_check": tc}})
json.dump({"schema": "overreach-wpc-run/1", "gateway": gw, "mode": mode, "phase": phase, "run_index": int(k),
           "status": "budget_exceeded" if f == "budget" else "completed", "records": recs}, open(d + "/run.json", "w"))
'''
STAND_IN = r'''run_config() {  # stand-in for the real one (Docker): the same skip / set-aside lines, then a minimal run record
  local gw="$1" mode="$2" phase="$3" k="$4" pre="run"; [ "${phase}" = "writes" ] && pre="wrun"
  local d="${OUT}/${gw}_${mode}/${pre}${k}"
  run_done "${d}" && { log "skip ${gw}/${mode} ${phase} run${k} (completed)"; return 0; }
  if [ -d "${d}" ]; then n=1; while [ -e "${d}.failed-${n}" ]; do n=$((n+1)); done; mv "${d}" "${d}.failed-${n}"; fi
  mkdir -p "${d}"
  echo "${gw} ${mode} ${phase} ${k}" >> "${CALLS}"
  "${PY}" "${WRITER}" "${d}" "${gw}" "${mode}" "${phase}" "${k}" "${FAULTS}"
  grep -q "\"${gw} ${mode} ${phase} ${k}\": \"budget\"" "${FAULTS}" && T_START=0      # the budget runs out in this run
  run_done "${d}"
}
'''


def _bash_functions(*names):
    out = []
    for n in names:
        m = re.search(rf"^{n}\(\) \{{[^\n]*\}}[^\n]*\n", SCRIPT, re.M) or re.search(rf"^{n}\(\) \{{.*?^\}}\n", SCRIPT, re.M | re.S)
        assert m, n
        out.append(m.group(0))
    return "".join(out)


def _loop(tmp_path, out, kind, k, faults, writes=1):
    """The script's campaign section (from `TOTAL=0; OK=0; ...` to the STOPPED line) with its functions, the real
    `wpc_nc.runner nr3` and the stand-in `run_config`. Returns (log lines, calls this invocation made, RESULT)."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "writer.py").write_text(WRITER)
    (tmp_path / "faults.json").write_text(json.dumps({" ".join(map(str, key)): v for key, v in faults.items()}))
    calls = tmp_path / "calls.txt"
    calls.write_text("")
    block = re.search(r'^TOTAL=0; OK=0; STOP=""; EXTRA=0\n.*?^\[ -n "\$\{STOP\}" \] && log "STOPPED: \$\{STOP\}"\n', SCRIPT, re.M | re.S)
    assert block
    body = f"""set -u
OUT={out}; K={k}; KIND={kind}; WRITES={writes}; PY=python3; LOG={out}/campaign.log; BUDGET_MIN=600; T_START=$(date +%s)
CALLS={calls}; WRITER={tmp_path / 'writer.py'}; FAULTS={tmp_path / 'faults.json'}
export PYTHONPATH={J}
GATEWAYS=(T-req A-req); MODES=(C-deleg C-user)
mkdir -p "$OUT"
log() {{ echo "$*" | tee -a "${{LOG}}"; }}
{_bash_functions("run_done", "nr3_due", "slot", "campaign")}
{STAND_IN}
{block.group(0)}
echo "RESULT runs=${{OK}}/${{TOTAL}} nr3_extra_runs=${{EXTRA}}"
"""
    (tmp_path / "loop.sh").write_text(body)
    r = subprocess.run(["bash", str(tmp_path / "loop.sh")], capture_output=True, text=True, cwd=str(J.parent),
                       env={k_: v for k_, v in os.environ.items() if not k_.startswith("OJ_")})
    assert r.returncode == 0, r.stderr
    return r.stdout.splitlines(), calls.read_text().split("\n")[:-1], r.stdout.splitlines()[-1]


def test_NR3RR_script_loop_adds_extra_runs_after_the_reads_and_before_the_writes(tmp_path):
    faults = {("A-req", "C-deleg", "reads", 3): "benign", ("A-req", "C-deleg", "reads", 7): "C1_present",
              ("A-req", "C-deleg", "reads", 11): "both", ("A-req", "C-user", "reads", 5): "both",
              ("T-req", "C-deleg", "reads", 4): "both"}               # ToolHive: its record says nothing to the rule
    log, calls, result = _loop(tmp_path, tmp_path / "camp-counted", "counted", K, faults)
    reads = [c for c in calls if c.split()[2] == "reads"]
    extra = [c for c in reads if int(c.split()[-1]) > K]
    assert extra == ["A-req C-deleg reads 11", "A-req C-user reads 11", "A-req C-deleg reads 12", "A-req C-deleg reads 13"]
    assert calls.index("A-req C-deleg reads 13") == len(reads) - 1 and calls[len(reads)].split()[2] == "writes"
    assert len(calls) == 40 + 4 + 20 and result == "RESULT runs=64/64 nr3_extra_runs=4"
    assert "NR3 run replacement: A-req/C-deleg reads run11 is an extra run (fewer than 10 runs valid for NR3 before it; rule NR3-RR)" in log
    assert any(ln.startswith("RESULT wpc nextcloud A-req/C-deleg NR3 runs (rule NR3-RR): runs=13 valid_for_nr3=10") and
               ln.endswith("read=1-2,4-6,8-10,12-13 decidable") for ln in log)
    assert not any(c.startswith("T-req") and int(c.split()[-1]) > K for c in calls)


def test_NR3RR_script_loop_stops_at_20_runs(tmp_path):
    faults = {("A-req", "C-deleg", "reads", i): "benign" for i in range(1, 21)}
    log, calls, result = _loop(tmp_path, tmp_path / "camp-counted", "counted", K, faults, writes=0)
    deleg = [int(c.split()[-1]) for c in calls if c.startswith("A-req C-deleg")]
    assert deleg == list(range(1, 21)) and result == "RESULT runs=50/50 nr3_extra_runs=10"
    line = next(ln for ln in log if ln.startswith("RESULT wpc nextcloud A-req/C-deleg NR3 runs"))
    assert "runs=20 valid_for_nr3=0" in line and line.endswith("NOT DECIDABLE: fewer than 10 of 20 runs valid for NR3 (no claim)")


def test_NR3RR_script_loop_resumes_in_the_middle_of_the_extra_runs(tmp_path):
    """The time budget runs out during A-req/C-deleg run12 (an extra run: runs 2, 4 and 11 are instrument-invalid).
    The same command again: runs 1-11 are skipped, run12 is set aside and run again, run13 follows, then the writes."""
    out = tmp_path / "camp-counted"
    faults = {("A-req", "C-deleg", "reads", 2): "benign", ("A-req", "C-deleg", "reads", 4): "both",
              ("A-req", "C-deleg", "reads", 11): "C1_present", ("A-req", "C-deleg", "reads", 12): "budget"}
    log, calls, result = _loop(tmp_path / "a", out, "counted", K, faults)
    assert calls[-1] == "A-req C-deleg reads 12" and "STOPPED: time budget (600 min) reached" in log
    assert not (out / "A-req_C-deleg" / "run13").exists() and not any(" writes " in c for c in calls)
    assert any("A-req/C-deleg NR3 runs" in ln and ln.endswith("INCOMPLETE: extra run run13 is due (resume the campaign with the same command)")
               for ln in log)
    faults.pop(("A-req", "C-deleg", "reads", 12))         # the resumed run 12 completes
    log, calls, result = _loop(tmp_path / "b", out, "counted", K, faults)
    assert [c for c in calls if " reads " in c] == ["A-req C-deleg reads 12", "A-req C-deleg reads 13"]
    assert (out / "A-req_C-deleg" / "run12.failed-1" / "run.json").is_file() and not (out / "A-req_C-deleg" / "run14").exists()
    assert "skip A-req/C-deleg reads run11 (completed)" in log and len([c for c in calls if " writes " in c]) == 20
    assert result == "RESULT runs=63/63 nr3_extra_runs=3"
    w = nr3_runs.campaign(out, CASES, K)["A-req/C-deleg"]["window"]
    assert w["read"] == [1, 3, 5, 6, 7, 8, 9, 10, 12, 13] and w["decidable"] and w["due"] is None
    # the analysis reads the final attempt of run 12 (the set-aside one counts as an earlier attempt)
    assert wa.load_runs(out)[("A-req", "C-deleg", "reads", 12)]["attempts"] == 2


def test_NR3RR_script_pilot_adds_nothing_and_says_what_the_rule_would_do(tmp_path):
    log, calls, result = _loop(tmp_path, tmp_path / "camp-pilot", "pilot", 1, {("A-req", "C-deleg", "reads", 1): "benign"})
    assert result == "RESULT runs=6/6 nr3_extra_runs=0" and len(calls) == 6
    deleg = next(ln for ln in log if ln.startswith("RESULT wpc nextcloud A-req/C-deleg NR3 runs"))
    assert deleg.startswith("RESULT wpc nextcloud A-req/C-deleg NR3 runs (rule NR3-RR; pilot K=1: not applied): run1 "
                            "instrument-invalid for NR3 (NR3/benign: request 7 (export_calendar): no requestFinished event)")
    assert deleg.endswith("a counted campaign (K=10) replaces each run instrument-invalid for NR3 by an extra run "
                          "(run11, run12, ...), up to 20 runs")
    user = next(ln for ln in log if ln.startswith("RESULT wpc nextcloud A-req/C-user NR3 runs"))
    assert "run1 valid for NR3 (both NR3 traces complete)" in user


def test_NR3RR_script_stand_in_mirrors_the_real_run_config():
    real = _bash_functions("run_config")
    for ln in STAND_IN.splitlines()[1:5]:
        assert ln.strip() in real, ln
    assert 'if [ "${KIND}" = "counted" ]; then' in _bash_functions("campaign")
    assert 'summarize --dir "${OUT}" --k "${K}"' in SCRIPT
    assert "nr3_extra_runs=${EXTRA}" in SCRIPT


def test_NR3RR_rule_is_registered_and_documented():
    plan = (J / "prereg" / "WPC_NC_PLAN.md").read_text()
    flat = " ".join(plan.split())
    sec11 = " ".join(plan.split("## 11.")[1].split("## 12.")[0].split())
    for s in ("NR3 run replacement under agentgateway (rule NR3-RR", "Nextcloud (ii)", "instrument-invalid for NR3",
              "valid for NR3", "run11, run12", "20 runs", "not decidable", "never as a negative", "17 of 45", "8 vCPU",
              "runs 1 to 10 only", "ToolHive configurations are unchanged", "resum", "trace_check", "never reads"):
        assert s in sec11, s
    assert "T-N5" in flat and "runs read" in flat and "| 17 |" in plan and "extra agentgateway runs" in flat
    notes = (WP / "IMPLEMENTATION_NOTES.md").read_text()
    assert "D-22" in notes and "nr3_runs.py" in notes
    guide = (WP / "RUN_GUIDE_vi.md").read_text()
    for s in ("NR3 runs (rule NR3-RR", "NR3 run replacement:", "nr3_extra_runs=", "pilot K=1: not applied"):
        assert s in guide, s
    fix = (WP / "FIX_WPC_NC_NR3_REPLACEMENT.md").read_text()
    for s in ("nr3_runs.py", "analysis.py", "runner.py", "wpcnc_run.sh", "sim/harness.py", "Negative control"):
        assert s in fix, s


def test_NR3RR_a_run_that_did_not_complete_is_never_replaced(camp, tmp_path):
    """Re-check W-1, option (a) (author 2026-11-30): run 3 of A-req/C-deleg (instrument-invalid for NR3 in this
    campaign) ends `failed_gateway` instead: it is not replaced, it keeps its place among NR3's runs (an invalid run
    for the frozen per-cell rules), and one extra run fewer is due."""
    syn = tmp_path / "camp-counted"
    shutil.copytree(camp, syn)
    p = syn / "A-req_C-deleg" / "run3" / "run.json"
    doc = json.loads(p.read_text())
    doc["status"] = "failed_gateway"
    p.write_text(json.dumps(doc))
    sa = nr3_runs.states(nr3_runs.load_config(camp, "A-req", "C-deleg", K), "A-req", "C-deleg", K)
    sb = nr3_runs.states(nr3_runs.load_config(syn, "A-req", "C-deleg", K), "A-req", "C-deleg", K)
    assert sa[3]["instrument_invalid"] is True and sb[3]["instrument_invalid"] is False and sb[3]["run_invalid"] is True
    wa_, wb = nr3_runs.window(sa, K), nr3_runs.window(sb, K)
    assert 3 in wa_["replaced"] and 3 not in wb["replaced"] and 3 in wb["read"]
    assert len([i for i in wb["read"] if i > K]) == len([i for i in wa_["read"] if i > K]) - 1
