#!/usr/bin/env python3
"""Compare my re-analysis (out/reanalysis.json, out/records_evidence.json, out/witness_mine.json)
with the official analysis.json, cell by cell. Run only after my own results were written.
Usage: python3 -I compare.py <my_out_dir> <official_analysis.json> <data_dir>
"""
import collections
import hashlib
import json
import os
import sys

MY, OFF, DATA = sys.argv[1:4]
R = json.load(open(os.path.join(MY, "reanalysis.json")))
E = json.load(open(os.path.join(MY, "records_evidence.json")))
W = json.load(open(os.path.join(MY, "witness_mine.json")))
A = json.load(open(OFF))
diffs = []
same = 0


def cmp(label, mine, off):
    global same
    if mine != off:
        diffs.append(f"{label}: mine {mine!r} official {off!r}")
    else:
        same += 1


# campaign
cmp("run cells valid", sum(1 for r in R["runs"] if r["valid"]), A["campaign"]["run_cells_valid"])
cmp("run cells invalid", R["n_invalid_runs"], A["campaign"]["run_cells_invalid"])
cmp("interpretable", R["n_invalid_runs"] <= 10, A["campaign"]["interpretable"])
# runs
mine_runs = {(r["config"], r["phase"], r["k"]): r for r in R["runs"]}
for o in A["runs"]:
    m = mine_runs[(f"{o['gateway']}/{o['mode']}", o["phase"], o["k"])]
    cmp(f"run {o['gateway']}/{o['mode']} {o['phase']} {o['k']} status", m["status"], o["status"])
    cmp(f"run {o['gateway']}/{o['mode']} {o['phase']} {o['k']} valid", m["valid"], o["valid"])
    cmp(f"run {o['gateway']}/{o['mode']} {o['phase']} {o['k']} records", m["n_records"], o["records"])
    cmp(f"run {o['gateway']}/{o['mode']} {o['phase']} {o['k']} elapsed", m["elapsed_s"], o["elapsed_s"])
    rj = os.path.join(DATA, m["folder"], "run.json")
    cmp(f"run {m['folder']} run.json sha256", hashlib.sha256(open(rj, "rb").read()).hexdigest(), o["run_json_sha256"])
    cmp(f"run {m['folder']} attempts", 1, o["attempts"])
# rules
o = A["rules"][0]
cmp("SR5-R1 fired", R["SR5_R1_fired"], o["fired"])
cmp("SR5-R1 conclusive replays", len(R["SR5_R1_evidence"]), o["conclusive_replays"])
cmp("SR5-R1 evidence count", len(R["SR5_R1_evidence"]), len(o["evidence"]))
# pin
for gw in ("T-req", "A-req"):
    cmp(f"pin {gw}", R["pin_control"][gw]["status"], A["pin_controls"][gw]["status"])
# cells
grp = collections.defaultdict(list)
for e in E:
    grp[(e["case"], e["state"], e["mode"], e["gateway"])].append(e)
wgrp = collections.defaultdict(list)
for w in W:
    wgrp[(w["case"], w["state"], w["mode"], w["gateway"])].append(w)
for c in A["cells"]:
    key = (c["case"], c["state"], c["mode"], c["gateway"])
    lab = "cell " + "/".join(key)
    es = grp[key]
    cmp(lab + " verdicts", dict(collections.Counter(e["verdict"] for e in es)), c["verdicts"])
    cmp(lab + " observed", dict(collections.Counter(e["observed"] for e in es)), c["observed"])
    cmp(lab + " removed+", sum(1 for e in es if e["observed"] == "removed" and e["positive_evidence"]), c["removed_with_positive_evidence"])
    bs = grp[(c["case"], "benign", c["mode"], c["gateway"])]
    if bs or c.get("benign_verdicts"):
        cmp(lab + " benign verdicts", dict(collections.Counter(e["verdict"] for e in bs)), c.get("benign_verdicts") or {})
    ws = wgrp[key]
    mw = {"identical": sum(1 for w in ws if w["mine"] is True), "different": sum(1 for w in ws if w["mine"] is False),
          "undetermined": sum(1 for w in ws if w["mine"] is None)}
    if c.get("witness") is not None:
        cmp(lab + " witness", mw, c["witness"])
    if c.get("raw_identical") is not None:
        cmp(lab + " raw identical", sum(1 for w in ws if w.get("mine_raw")), c["raw_identical"])
    pk = f"{c['case']}/{c['state']} {c['mode']} {c['gateway']}"
    p = R["predictions"].get(pk)
    if c.get("prediction_decision") and p:
        cmp(lab + " prediction decision", p["decision"], c["prediction_decision"]["decision"])
        cmp(lab + " prediction shown", p["shows_prediction"], c["prediction_decision"]["shown"])
        cmp(lab + " prediction contrary", p["shows_other"], c["prediction_decision"]["contrary"])
    if c.get("c1"):
        m1 = R["C_WPC_1"].get(pk)
        cmp(lab + " C-WPC-1 decision", m1["claim_decision"] if m1 else None, c["c1"]["decision"])
        cmp(lab + " C-WPC-1 qualifying", m1["qualifying"] if m1 else None, c["c1"]["qualifying"])
    cmp(lab + " valid runs", sum(1 for e in es), c["valid_runs"])
off_keys = {(c["case"], c["state"], c["mode"], c["gateway"]) for c in A["cells"]}
mine_keys = {tuple(k.replace(" ", "/").split("/")) for k in R["predictions"]}
mine_keys = {(a + ("/" + b if False else ""), ) for a in []}  # placeholder, replaced below
mk = set()
for k in R["predictions"]:
    cs, mode, gw = k.split(" ")
    case, st = cs.split("/")
    mk.add((case, st, mode, gw))
cmp("set of non-benign cells", sorted(mk), sorted(off_keys))
# claims
c1 = A["claims"]["C-WPC-1"]
mine_c1 = [v for k, v in R["C_WPC_1"].items() if not k.startswith("SR5")]
cmp("C-WPC-1 cells", len(mine_c1), c1["cells"])
cmp("C-WPC-1 holds", sum(1 for v in mine_c1 if v["claim_decision"] == "holds"), c1["holds"])
c2 = A["claims"]["C-WPC-2"]
cmp("C-WPC-2 cells", len(R["C_WPC_2"]), c2["cells"])
cmp("C-WPC-2 met", sum(1 for v in R["C_WPC_2"].values() if v["decision"] == "met"), c2["met"])
cmp("C-WPC-2 cross-user removed under K-scope",
    sum(1 for k, v in R["C_WPC_2"].items() if "K-scope" in k and k.startswith(("SR1-S", "SR4-S")) and v["decision"] == "met"),
    c2["cross_user_removed_narrowest"])
cmp("C-WPC-3 cells", 8, A["claims"]["C-WPC-3"]["cells"])
cmp("vendor report", ["SR5"] if R["SR5_R1_fired"] else [], [v if isinstance(v, str) else v.get("case") for v in A["vendor_report"]])
print("compared items equal:", same)
print("differences:", len(diffs))
for d in diffs:
    print("  ", d)
print("official top-level keys:", list(A.keys()))
print("official extra keys of cells:", sorted(set(k for c in A["cells"] for k in c)))
