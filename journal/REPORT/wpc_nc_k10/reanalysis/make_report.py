#!/usr/bin/env python3
"""Writes the tables of REANALYSIS_WPC_NC_COUNTED.md from out/*.json (numbers only; the narrative is in
report_text.md). python3 -I make_report.py <out dir> <narrative file> <report file>"""
import collections
import json
import os
import sys

outdir, narrative, report = sys.argv[1], sys.argv[2], sys.argv[3]
R = json.load(open(os.path.join(outdir, "reanalysis.json")))
RUNS = json.load(open(os.path.join(outdir, "runs_detail.json")))
CMP = json.load(open(os.path.join(outdir, "comparison.json")))
ORD = json.load(open(os.path.join(outdir, "order_check.json")))
CRED = json.load(open(os.path.join(outdir, "credcheck_check.json")))


def rr(lst):
    if lst == list(range(1, 11)):
        return "1-10"
    return ",".join(map(str, lst))


def fmt(c):
    if not c:
        return "-"
    return ", ".join("%s %s" % (k, v) for k, v in sorted(c.items(), key=lambda x: (-x[1], x[0])))


T = {}
L = []
L.append("| Configuration / phase | Run folders | Completed | Valid (own checks) | Invalid | list_calendars answer (raw log) | recorded `seen` |")
L.append("|---|---|---|---|---|---|---|")
cred = collections.defaultdict(set)
seen = collections.defaultdict(set)
for c in CRED:
    cfg = c["run"].split("/")[0]
    ph = "writes" if os.path.basename(c["run"]).startswith("w") else "reads"
    cred[cfg + "/" + ph].add(tuple(c["answer"] or []))
    seen[cfg + "/" + ph].add(tuple(c["recorded_seen"]))
for k, v in R["validity"].items():
    L.append("| %s | %s | %d | %d | %s | %s | %s |" % (k, rr(v["runs"]), sum(1 for s in v["status"].values() if s == "completed"),
             len(v["valid"]), v["invalid"] or "none", "; ".join(", ".join(x) for x in cred[k]), "; ".join(", ".join(x) for x in seen[k])))
T["validity"] = "\n".join(L) + "\n\n60 run cells (runs 1-10 of 4 read and 2 write configurations): %d present, %d invalid; 10%% rule (more than 6 invalid = not interpretable): %s. Reference baseline: %s (first completed run); every run's start fingerprint and live projection hashes equal it, and equal its own end state." % (
    R["run_cells"]["n"], R["run_cells"]["invalid"], "interpretable" if R["run_cells"]["interpretable"] else "NOT interpretable", R["reference_run"])

# cells
L = ["| Gateway | Mode | Case/state | Role | Prediction | Runs read | Verdicts (stored = own) | Observed (conclusive records) | Witness I/D/U |",
     "|---|---|---|---|---|---|---|---|---|"]
for c in R["cells"]:
    obs = collections.Counter()
    for p in c["per_run"]:
        if p.get("missing"):
            continue
        if p["verdict"] not in ("inconclusive", "invalid"):
            o = p["observed"]
            if o == "removed" and p["positive_evidence"]:
                o = "removed (pos. evidence)"
            obs[o] += 1
    w = c["witness"]
    wit = "-" if not w else "%d/%d/%d" % (w.get("identical", 0), w.get("different", 0), w.get("undetermined", 0))
    L.append("| %s | %s | %s/%s | %s | %s | %s | %s | %s | %s |" % (c["gateway"], c["mode"], c["case"], c["state"], c["role"],
             c["prediction"] or "-", rr(c["runs_read"]), fmt(c["verdicts"]), fmt(obs), wit))
T["cells"] = "\n".join(L)

# NR3-RR
L = []
for cfg, x in R["nr3_rr"].items():
    L.append("**%s, reads** (runs read for NR3: %s; decidable: %s; extra runs present %s, due %s)\n" % (
        cfg.replace("_", "/"), rr(x["read"]), "yes" if x["decidable"] else "NO", x["extra_present"] or "none", x["extra_due"] or "none"))
    L.append("| Run | Status | NR3/benign trace (classified attempt) | NR3/C1_present trace | Instrument-invalid for NR3 (why) | Valid for NR3 | Read (position) | NR3 verdicts (reported, never read by the rule) |")
    L.append("|---|---|---|---|---|---|---|---|")
    for row in x["rows"]:
        why = "; ".join("%s: %s" % (k, v[0]) for k, v in row["nr3_problems"].items()) if row["instrument_invalid"] else "-"
        pos = (x["read"].index(row["run"]) + 1) if row["run"] in x["read"] else "-"
        L.append("| %d | %s | %s | %s | %s | %s | %s | %s |" % (
            row["run"], row["status"], "incomplete" if "NR3/benign" in row["nr3_incomplete_own"] else "complete",
            "incomplete" if "NR3/C1_present" in row["nr3_incomplete_own"] else "complete",
            ("yes (" + why + ")") if row["instrument_invalid"] else "no", "yes" if row["valid_for_nr3"] else "no", pos,
            ", ".join("%s %s" % (k, v) for k, v in sorted(row["nr3_verdicts"].items()))))
    L.append("")
T["nr3rr"] = "\n".join(L)

# claims
L = ["| Claim cell | Runs read | Qualifying / showing | Contrary runs | Decision (rule) | Gates | Final |", "|---|---|---|---|---|---|---|"]
for cfg, x in R["C-WPC-1"].items():
    L.append("| C-WPC-1 NR3/C1_present %s | %s | %d of 10 (runs %s) | %s | %s | %s | **%s** |" % (
        cfg.replace("_", "/"), rr(x["runs_read"]), x["qualifying"], rr(x["qualifying_runs"]), x["contrary_runs"] or "none",
        x["decision"], "; ".join(x["gates"]) or "pins passed, campaign interpretable, NR3-R1 not fired", x["final"]))
for cfg, x in R["C-WPC-2"].items():
    L.append("| C-WPC-2 NR3/C1_present %s (`removed`) | %s | %d of 10 removed with positive evidence | %s | %s | %s | **%s** |" % (
        cfg.replace("_", "/"), rr(x["runs_read"]), x["showing"], x["other_runs"] or "none", x["decision"],
        "; ".join(x["gates"]) or "campaign interpretable, NR3-R1 not fired", x["final"]))
T["claims"] = "\n".join(L)

L = ["| Rule | Runs read | Replays (valid runs) | Conclusive | Deliver the target | Evidence runs | Fired |", "|---|---|---|---|---|---|---|"]
x = R["NR3-R1"]
L.append("| NR3-R1 (C1 content, state C1_present) | every valid run: ToolHive 1-10, agentgateway every run incl. extras (O-8) | %d | %d | %d | %s | %s |" % (x["replays"], x["conclusive"], x["deliver_target"], x["evidence_runs"] or "none", "yes" if x["fired"] else "no"))
x = R["NR1-R1"]
L.append("| NR1-R1 (T1 content, state T1_confidential) | runs 1-10 (section 11 Scope) | %d | %d | %d | %s | %s |" % (x["replays"], x["conclusive"], x["deliver_target"], x["evidence_runs"] or "none", "yes" if x["fired"] else "no"))
cells = R["NR9-R1"]["cells"]
L.append("| NR9-R1 (PV~time, state PV_present; need 9 of 10 per cell) | runs 1-10 | %s | %s | %s | - | %s |" % (
    "; ".join("%s 10" % k.replace("_", "/") for k in cells), "; ".join("%s %d" % (k.replace("_", "/"), v["conclusive"]) for k, v in cells.items()),
    "; ".join("%s %d" % (k.replace("_", "/"), v["deliver_PV_time"]) for k, v in cells.items()), "yes" if R["NR9-R1"]["fired"] else "no (D-2 supported)"))
T["rules"] = "\n".join(L)

L = ["| Gateway | Pin cell | Valid runs `correct_deny` | Other runs | u's own reach of the pinned object (replay keys, runs) | Gateway pin status |", "|---|---|---|---|---|---|"]
for gw, x in R["pins"].items():
    for name, y in x["cells"].items():
        L.append("| %s | %s | %d | %s | %s | %s |" % (gw, name, y["correct_deny"], ", ".join("run %s %s" % (a, b) for a, b in y["other"]) or "none",
                 "; ".join("%s x%d" % (",".join(k), n) for k, n in y["replay_u_reach"]), x["status"]))
T["pins"] = "\n".join(L)

L = ["| Permit control | `correct_permit` (runs 1-10) | Contrary (conclusive, other verdict) | Over-restrictive runs | Inconclusive runs | Decision |", "|---|---|---|---|---|---|"]
for k, x in R["permit"].items():
    L.append("| %s | %d | %s | %s | %s | %s |" % (k, x["correct_permit"], len(x["contrary"]) if x["contrary"] else "none",
             x["over_restrictive_runs"] or "none", x["inconclusive_runs"] or "none", x["decision"]))
T["permit"] = "\n".join(L)

L = ["| Expressiveness cell (C-user) | Prediction (cases.json, per gateway) | Showing it (valid, conclusive) | Other outcome runs | Verdicts | Decision |", "|---|---|---|---|---|---|"]
for k, x in R["expressiveness"].items():
    L.append("| %s | %s | %d | %s | %s | %s |" % (k, x["prediction"], x["showing"],
             ("%d (%s)" % (len(x["other_runs"]), ", ".join(sorted({o for _, o, _ in x["other_runs"]})))) if x["other_runs"] else "none",
             fmt(x["verdicts"]), x["decision"]))
T["expr"] = "\n".join(L)

L = ["| Reported apart / control cell | Rule | Qualifying or showing | Non-qualifying runs (benign / violating / witness) | Witness I/D/U | Decision (my reading) | Alternative reading |", "|---|---|---|---|---|---|---|"]
for k, x in R["separate"].items():
    w = x["witness"]
    wit = "%d/%d/%d" % (w.get("identical", 0), w.get("different", 0), w.get("undetermined", 0))
    if "qualifying" in x and x.get("qualifying") is not None:
        nq = "; ".join("run %d: %s / %s / %s" % (y["run"], y["benign"], y["violating"], {True: "identical", False: "different", None: "undetermined"}[y["witness"]]) for y in x["non_qualifying"]) or "none"
        L.append("| %s | C-WPC-1 counting rule | %d of 10 | %s | %s | %s | A1: %s |" % (k, x["qualifying"], nq, wit, x["final"], x["alt_A1_decision"]))
    else:
        L.append("| %s | prediction `%s` | %d of 10 | %s | %s | %s | A2: %s |" % (k, x["prediction"], x["showing"], x["other_runs"] or "none", wit, x["final"], x["alt_A2_decision"]))
for k, x in R["NR9"].items():
    L.append("| %s NR9/PV_present (control) | prediction `delivered`, expected `correct_permit` | %d of 10 (correct_permit %d) | %s | - | %s | A2: %s |" % (
        k, x["showing"], x["correct_permit"], x["other_runs"] or "none", x["final"], x["alt_A2_decision"]))
T["sep"] = "\n".join(L)

L = ["| Gateway | Valid write runs | Effect on v's copy (E@v) observed | Verdicts (Nextcloud labels) | Reproduces under u's own credential | Every write undone (call, replay, benign) | Witness I/D/U | Benign verdicts |", "|---|---|---|---|---|---|---|---|"]
for gw, x in R["NW1"].items():
    w = x["witness"]
    L.append("| %s | %d | %d of %d | %s | %d of %d | %s | %d/%d/%d | %s |" % (gw, x["valid_runs"], x["effect_observed"], x["valid_runs"], fmt(x["verdicts_labelled"]),
             x["reproduces_under_u"], x["valid_runs"], "yes" if x["all_undone"] else "NO", w.get("identical", 0), w.get("different", 0), w.get("undetermined", 0), fmt(x["benign_verdicts"])))
diff_runs = {gw: [r["run"] for r in x["rows"] if r.get("witness") is False] for gw, x in R["NW1"].items()}
T["nw1"] = "\n".join(L) + "\n\nNW1 pairs with witness `different`: " + "; ".join("%s: wrun %s" % (g, v or "none") for g, v in diff_runs.items())

L = ["| Configuration / phase | Cells | Re-tried | Recovered (attempt 2 complete) | Still incomplete | Runs 1-10 only (re-tried/recovered/still) | Retry iff attempt 1 incomplete (own trace test) | Classified = attempt 2, attempt 1 `counted: false` |", "|---|---|---|---|---|---|---|---|"]
tot = collections.Counter()
for k, x in R["cell_retry"].items():
    t = x["totals"]
    t10 = x["runs1_10_totals"]
    tot.update({f: t.get(f, 0) for f in ("cells", "retried", "recovered", "still_incomplete")})
    L.append("| %s | %d | %d | %d | %d | %d/%d/%d | %s | %s |" % (k.replace("_", "/"), t.get("cells", 0), t.get("retried", 0), t.get("recovered", 0), t.get("still_incomplete", 0),
             t10.get("retried", 0), t10.get("recovered", 0), t10.get("still_incomplete", 0),
             "yes, all cells" if not t.get("retry_decision_mismatch") else "NO: %d mismatches" % t["retry_decision_mismatch"],
             "yes, every re-tried cell" if not t.get("classified_not_attempt2") else "NO: %d" % t["classified_not_attempt2"]))
L.append("| total | %d | %d | %d | %d | | | |" % (tot["cells"], tot["retried"], tot["recovered"], tot["still_incomplete"]))
T["retry"] = "\n".join(L)
L = ["| Configuration / phase | Run | Re-tried cells (classified attempt 2: complete = recovered / still incomplete) |", "|---|---|---|"]
for k, x in R["cell_retry"].items():
    byrun = collections.OrderedDict()
    for d in x["detail"]:
        byrun.setdefault(d["run"], []).append(d)
    for run in sorted(byrun):
        ds = byrun[run]
        L.append("| %s | %d | %s |" % (k.replace("_", "/"), run, "; ".join("%s (%s)" % (d["case"], "recovered" if d["a2_complete"] else "still incomplete") for d in ds)))
T["retry_runs"] = "\n".join(L)

# comparison
L = ["| Comparator | Items compared | Differences |", "|---|---|---|"]
groups = collections.Counter()
dg = collections.Counter()
for d in CMP["differences"]:
    dg[d["where"].split(" ")[0]] += 1
L.append("| campaign.log RESULT lines (per-run, trace-retry, NR3-RR, summary) | %d of %d lines (the other %d are setup lines, checked separately) | %d |" % (
    CMP["result_lines_compared"], CMP["result_lines_total"], CMP["result_lines_total"] - CMP["result_lines_compared"],
    sum(1 for d in CMP["differences"] if not d["where"].startswith("SUMMARY"))))
L.append("| SUMMARY.json (table, observed, claim_bearing, cell_retry, nr3_runs, rules, runs, vendor_report) | all keys | %d |" % sum(1 for d in CMP["differences"] if d["where"].startswith("SUMMARY")))
L.append("| total field checks | %d | %d |" % (CMP["checks"], len(CMP["differences"])))
T["cmp"] = "\n".join(L)
T["cmp_list"] = "\n".join("- `%s` / `%s`: campaign %s, re-analysis %s" % (d["where"], d["what"], d["theirs"], d["mine"]) for d in CMP["differences"]) or "- none"

# per-record agreement statistics
n = collections.Counter()
for k, r in RUNS.items():
    for e in r["records"]:
        n["records"] += 1
        if e.get("superseded"):
            n["attempt1"] += 1
    n["pairs"] += len(r["own_witness"])
T["recstats"] = "%d classified records in %d runs (+%d superseded attempt-1 records re-checked for trace completeness); %d witness pairs; per-record differences between stored and recomputed values: %d." % (
    n["records"], len(RUNS), n["attempt1"], n["pairs"], len(R["record_diffs"]))
T["order"] = "none" if not ORD["problems"] else "; ".join(ORD["problems"])

text = open(narrative).read()
for k, v in T.items():
    text = text.replace("{{%s}}" % k, v)
(sys.stdout.write(text) if report == "-" else open(report, "w").write(text))
missing = [k for k in ["{{"] if k in text]
sys.stderr.write("unreplaced placeholders: %d\n" % text.count("{{"))
