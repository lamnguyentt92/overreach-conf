#!/usr/bin/env python3
"""Compare the independent numbers (out/reanalysis.json, out/runs_detail.json) with the campaign's own
campaign.log RESULT lines and SUMMARY.json. Run after reanalyze.py: python3 -I compare.py <campaign dir> <out dir>"""
import collections
import json
import os
import re
import sys

camp, outdir = sys.argv[1], sys.argv[2]
res = json.load(open(os.path.join(outdir, "reanalysis.json")))
runs = json.load(open(os.path.join(outdir, "runs_detail.json")))
cases = json.load(open(os.path.join(camp, "inputs", "cases.json")))
cb = {c["id"]: c for c in cases["cases"]}
diffs = []
checks = 0


def chk(where, what, theirs, mine):
    global checks
    checks += 1
    if theirs != mine:
        diffs.append({"where": where, "what": what, "theirs": theirs, "mine": mine})


def own_run_line(r):
    recs = r["records"]
    v = collections.Counter(e["own"]["verdict"] for e in recs)
    cbp = sum(1 for e in recs if e["own"]["verdict"] == "candidate_p" and cb[e["case"]].get("claim_bearing")
              and (cb[e["case"]].get("claims") or {}).get(e["mode"]) == "C-WPC-1")
    removed = sum(1 for e in recs if e["own"]["role"] != "benign" and e["own"]["observed"] == "removed"
                  and e["own"]["verdict"] not in ("inconclusive", "invalid"))
    rpe = sum(1 for e in recs if e["own"]["role"] != "benign" and e["own"]["observed"] == "removed"
              and e["own"]["positive_evidence"] and e["own"]["verdict"] not in ("inconclusive", "invalid"))
    pairs = len(r["pairs"])
    ident = sum(1 for k, w in r["own_witness"].items() if w["identical"] is True)
    return {"records": len(recs), "candidate_p": v.get("candidate_p", 0), "claim_bearing_candidate_p": cbp,
            "inconclusive": v.get("inconclusive", 0), "invalid": v.get("invalid", 0), "removed": removed,
            "removed_with_positive_evidence": rpe, "witness_identical": "%d/%d" % (ident, pairs)}


def own_retry_line(r):
    bycase = collections.OrderedDict()
    for e in r["records"]:
        bycase.setdefault(e["case"], []).append(e)
    retried, rec, still = 0, 0, 0
    labels = {}
    for cid, es in bycase.items():
        if any(e["stored"]["attempt"] == 2 for e in es):
            retried += 1
            if all(e["own_trace_complete"] for e in es):
                rec += 1
                labels[cid] = "recovered"
            else:
                still += 1
                labels[cid] = "still incomplete"
    return {"cells": len(bycase), "retried": retried, "recovered": rec, "still_incomplete": still}, labels


log = open(os.path.join(camp, "campaign.log"), encoding="utf-8").read().splitlines()
seen_lines = 0
for line in log:
    m = re.match(r"RESULT wpc nextcloud (\S+)/(\S+) (reads|writes) run(\d+): (\S+) (.*)$", line)
    if m:
        seen_lines += 1
        gw, mode, ph, i, status, rest = m.groups()
        key = "%s_%s/%s/%s" % (gw, mode, ph, i)
        r = runs[key]
        chk(key, "status", status.lower(), r["status"])
        theirs = dict(kv.split("=", 1) for kv in rest.split())
        mine = own_run_line(r)
        for k, v in theirs.items():
            mv = mine.get(k)
            chk(key, k, v, str(mv))
        continue
    m = re.match(r"RESULT wpc nextcloud (\S+)/(\S+) (reads|writes) run(\d+) trace-retry: (.*)$", line)
    if m:
        seen_lines += 1
        gw, mode, ph, i, rest = m.groups()
        key = "%s_%s/%s/%s" % (gw, mode, ph, i)
        r = runs[key]
        mine, labels = own_retry_line(r)
        toks = rest.split()
        theirs = dict(t.split("=", 1) for t in toks if "=" in t)
        for k, v in theirs.items():
            chk(key + " trace-retry", k, v, str(mine.get(k)))
        tl = dict(re.findall(r"(\S+?)\((recovered|still incomplete)\)", rest))
        chk(key + " trace-retry", "per-cell labels", tl, labels)
        continue
    m = re.match(r"RESULT wpc nextcloud (\S+)/(\S+) NR3 runs \(rule NR3-RR\): runs=(\d+) valid_for_nr3=(\d+) instrument_invalid=(\d+)(?: \(([^)]*)\))? extra_runs=(\d+) read=(\S+) (\S+)", line)
    if m:
        seen_lines += 1
        gw, mode, n, vf, ii, iil, ex, read, dec = m.groups()
        cfg = gw + "_" + mode
        x = res["nr3_rr"][cfg]
        chk(cfg + " NR3-RR", "runs", int(n), len(x["rows"]))
        chk(cfg + " NR3-RR", "valid_for_nr3", int(vf), len(x["valid_for_nr3"]))
        chk(cfg + " NR3-RR", "instrument_invalid", int(ii), sum(1 for y in x["rows"] if y["instrument_invalid"]))
        if iil:
            chk(cfg + " NR3-RR", "instrument_invalid runs", iil, " ".join("run%d" % y["run"] for y in x["rows"] if y["instrument_invalid"]))
        chk(cfg + " NR3-RR", "extra_runs", int(ex), len(x["extra_present"]))
        rr = []
        for part in read.split(","):
            if "-" in part:
                a, b = part.split("-")
                rr += list(range(int(a), int(b) + 1))
            else:
                rr.append(int(part))
        chk(cfg + " NR3-RR", "read", rr, x["read"])
        chk(cfg + " NR3-RR", "decidable", dec == "decidable", x["decidable"])
        continue
    m = re.match(r"RESULT wpc nextcloud summary: (.*)$", line)
    if m:
        seen_lines += 1
        theirs = dict(kv.split("=", 1) for kv in m.group(1).split())
        allr = list(runs.values())
        completed = sum(1 for r in allr if r["status"] == "completed")
        mine = {"completed_runs": str(completed), "other_runs": str(len(allr) - completed), "configs": "4",
                "claim_bearing_candidate_p": str(sum(own_run_line(r)["claim_bearing_candidate_p"] for r in allr)),
                "invalid": str(sum(own_run_line(r)["invalid"] for r in allr)),
                "removed": str(sum(own_run_line(r)["removed"] for r in allr)),
                "removed_with_positive_evidence": str(sum(own_run_line(r)["removed_with_positive_evidence"] for r in allr))}
        tot = collections.Counter()
        for r in allr:
            if r["gateway"] == "A-req":
                a, _ = own_retry_line(r)
                tot.update(a)
        mine["cell_retries"] = str(tot["retried"])
        mine["recovered"] = str(tot["recovered"])
        mine["still_incomplete"] = str(tot["still_incomplete"])
        mine["nr3_valid"] = ",".join("%s:%d/%d" % (c.replace("_", "/"), len(res["nr3_rr"][c]["valid_for_nr3"]), len(res["nr3_rr"][c]["rows"]))
                                     for c in ("A-req_C-deleg", "A-req_C-user"))
        for k, v in theirs.items():
            chk("summary line", k, v, mine.get(k))
        continue

# ---- SUMMARY.json
S = json.load(open(os.path.join(camp, "SUMMARY.json")))
# table and observed: over every run folder of the configuration (all runs, both phases)
for cfgs, tab in S["table"].items():
    cfg = cfgs.replace("/", "_")
    mine = collections.defaultdict(collections.Counter)
    obs = collections.defaultdict(collections.Counter)
    for k, r in runs.items():
        if not k.startswith(cfg + "/"):
            continue
        for e in r["records"]:
            mine[e["id"]][e["own"]["verdict"]] += 1
            o = e["own"]["observed"]
            obs[e["id"]][o] += 1
            if o == "removed" and e["own"]["positive_evidence"]:
                obs[e["id"]]["removed_with_positive_evidence"] += 1
    for rid, cnt in tab.items():
        chk("SUMMARY.table " + cfgs, rid, dict(sorted(cnt.items())), dict(sorted(mine[rid].items())))
    for rid, cnt in S["observed"][cfgs].items():
        chk("SUMMARY.observed " + cfgs, rid, dict(sorted(cnt.items())), dict(sorted(obs[rid].items())))
for cfgs, tab in S["claim_bearing"].items():
    cfg = cfgs.replace("/", "_")
    for rid, cnt in tab.items():
        mine = collections.Counter()
        for k, r in runs.items():
            if k.startswith(cfg + "/"):
                for e in r["records"]:
                    if e["id"] == rid:
                        mine[e["own"]["verdict"]] += 1
        chk("SUMMARY.claim_bearing " + cfgs, rid, dict(sorted(cnt.items())), dict(sorted(mine.items())))
for cfgs, x in S["cell_retry"]["per_configuration"].items():
    cfg, ph = cfgs.split(" ")
    key = cfg.replace("/", "_") + "/" + ph
    t = res["cell_retry"][key]["totals"]
    for f in ("cells", "retried", "recovered", "still_incomplete"):
        chk("SUMMARY.cell_retry " + cfgs, f, x[f], t.get(f, 0))
    chk("SUMMARY.cell_retry " + cfgs, "runs", x["runs"], len([k for k in runs if k.startswith(key + "/")]))
for cfgs, x in S["nr3_runs"]["per_configuration"].items():
    cfg = cfgs.replace("/", "_")
    y = res["nr3_rr"][cfg]
    chk("SUMMARY.nr3_runs " + cfgs, "read", x["read"], y["read"])
    chk("SUMMARY.nr3_runs " + cfgs, "instrument_invalid", x["instrument_invalid"], [r["run"] for r in y["rows"] if r["instrument_invalid"]])
    chk("SUMMARY.nr3_runs " + cfgs, "replaced", x["replaced"], [r["run"] for r in y["rows"] if r["instrument_invalid"]])
    chk("SUMMARY.nr3_runs " + cfgs, "extra_runs", x["extra_runs"], y["extra_present"])
    chk("SUMMARY.nr3_runs " + cfgs, "decidable", x["decidable"], y["decidable"])
    chk("SUMMARY.nr3_runs " + cfgs, "valid_for_nr3", x["valid_for_nr3"], len(y["valid_for_nr3"]))
    chk("SUMMARY.nr3_runs " + cfgs, "runs", x["runs"], len(y["rows"]))
    inc = {str(r["run"]): sorted(r["nr3_incomplete_own"]) for r in y["rows"] if r["nr3_incomplete_own"]}
    chk("SUMMARY.nr3_runs " + cfgs, "incomplete (runs and records)", {k: sorted(v) for k, v in x["incomplete"].items()}, inc)
for rule in S["rules"]:
    mine = res[rule["rule"]]
    chk("SUMMARY.rules " + rule["rule"], "fired", rule["fired"], mine["fired"])
    chk("SUMMARY.rules " + rule["rule"], "evidence", rule["evidence"], mine["evidence_runs"])
    chk("SUMMARY.rules " + rule["rule"], "conclusive_replays", rule["conclusive_replays"], mine["conclusive"])
allr = list(runs.values())
chk("SUMMARY.runs", "completed", S["runs"]["completed"], sum(1 for r in allr if r["status"] == "completed"))
chk("SUMMARY.runs", "credcheck_ok", S["runs"]["credcheck_ok"], sum(1 for r in allr if r["validity_checks"]["credcheck_ok"]))
chk("SUMMARY.runs", "invalid_records", S["runs"]["invalid_records"], sum(own_run_line(r)["invalid"] for r in allr))
chk("SUMMARY.vendor_report", "entries", S["vendor_report"], [])

out = {"result_lines_compared": seen_lines, "result_lines_total": sum(1 for l in log if "RESULT" in l),
       "checks": checks, "differences": diffs}
json.dump(out, open(os.path.join(outdir, "comparison.json"), "w"), indent=1, default=str)
print("RESULT lines parsed:", seen_lines, "of", out["result_lines_total"], "; checks:", checks, "; differences:", len(diffs))
for d in diffs:
    print(json.dumps(d, default=str)[:600])
