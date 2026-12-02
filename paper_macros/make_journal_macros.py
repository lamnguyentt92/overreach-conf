#!/usr/bin/env python3
"""Generate usenix27/macros/journal_macros.tex from the frozen analysis outputs of the five campaigns added for the
USENIX version (WP-C Stuga, WP-C Nextcloud, WP-D D4, D5, D7). Nobody types these numbers.

Usage: python3 paper_macros/make_journal_macros.py REPO_ROOT OUT_DIR [--without-stuga]
  REPO_ROOT  the directory that holds journal/REPORT (the root of this repository)
  OUT_DIR    where to write journal_macros.tex and MACRO_PROVENANCE_journal.txt (sha256 of every input)
  --without-stuga  skip the macros of the Stuga campaign (names starting with St); its analysis outputs are withheld
                   from the public repository until the vendor has responded to a private report

This is the script that generated the paper's macros; only the command-line paths and --without-stuga differ.
"""
import hashlib, json, re, sys
from pathlib import Path

ROOT = Path(sys.argv[1]); R = ROOT / "journal/REPORT"
OUT = Path(sys.argv[2]); WITH_STUGA = "--without-stuga" not in sys.argv[3:]
inputs = {
    **({"stuga": R / "wpc_stuga_k10/analysis.json",
        "stuga_re": R / "wpc_stuga_k10/reanalysis/REANALYSIS.md"} if WITH_STUGA else {}),
    "nc": R / "wpc_nc_k10/analysis.json",
    "d4": R / "wpd_d4_k10/d4_summary.json",
    "d5": R / "wpd_d5_k10/d5_summary.json",
    "d7": R / "wpd_d7_k10/d7_summary.json",
    "strict": R / "INTEGRITY_AUDIT_2026-12-01/strict_completeness.json",
}
m = {}
def put(name, value):
    assert re.fullmatch(r"[A-Za-z]+", name), name
    m[name] = value

# ---- WP-C Stuga -------------------------------------------------------------------------------------------
if WITH_STUGA:
    s = json.load(open(inputs["stuga"]))
    c1 = s["claims"]["C-WPC-1"]; c2 = s["claims"]["C-WPC-2"]
    put("StClaimCells", c1["cells"]); put("StClaimHold", c1["holds"])
    cb = [c for c in s["cells"] if c.get("claim") == "C-WPC-1" and c.get("claim_bearing") and c.get("role") == "violating"]
    put("StViolRuns", sum(c["verdicts"].get("candidate_p", 0) for c in cb))
    put("StWitnessIdent", sum(c["witness"]["identical"] for c in cb))
    put("StViolRunsN", sum(c["valid_runs"] for c in cb))
    put("StNarrowCrossCells", c2["cross_user_cells_narrowest"]); put("StNarrowCrossRemoved", c2["cross_user_removed_narrowest"])
    nar = [c for c in s["cells"] if c.get("mode") == c2["narrowest_mode"] and c.get("class") == "cross-user"
           and c.get("prediction") == "removed"]
    put("StNarrowRemovedRuns", sum(c.get("removed_with_positive_evidence", 0) for c in nar))
    put("StNarrowRemovedRunsN", sum(c["valid_runs"] for c in nar))
    ag = lambda st: [c for c in s["cells"] if c.get("mode") == c2["narrowest_mode"] and c.get("case") == "SR1-A"
                     and c.get("state") == st and c.get("role") == "violating"]
    put("StScopeInFolderDeliveredMin", min(c["observed"].get("delivered", 0) for c in ag("K_links")))
    put("StScopeOutFolderRemovedMin", min(c["observed"].get("removed", 0) for c in ag("N_links")))
    pins = [c for c in s["cells"] if c.get("control") == "pin"]
    put("StPinDenied", sum(c["verdicts"].get("correct_deny", 0) for c in pins)); put("StPinRuns", sum(c["valid_runs"] for c in pins))
    t = open(inputs["stuga_re"], encoding="utf-8").read()
    mt = re.search(r"allowed (\d+) of (\d+) tools", t)
    put("StToolsAllowed", int(mt.group(1))); put("StToolsTotal", int(mt.group(2)))

# ---- WP-C Nextcloud ---------------------------------------------------------------------------------------
n = json.load(open(inputs["nc"]))
put("NcClaimCells", n["claims"]["C-WPC-1"]["cells"]); put("NcClaimHold", n["claims"]["C-WPC-1"]["holds"])
nr3 = [c for c in n["cells"] if c.get("case") == "NR3" and c.get("claim") == "C-WPC-1" and c.get("role") == "violating"]
q = {c["gateway"]: c["c1"]["qualifying"] for c in nr3}
put("NcQualTreq", q["T-req"]); put("NcQualAreq", q["A-req"])
rows = n["nr3_runs"]["per_configuration"]["A-req/C-deleg"]["rows"]
first10 = [r for r in rows if not r["extra"] and r["run"] <= 10]
put("NcAreqFirstTenValid", sum(1 for r in first10 if all(r["nr3_trace_complete"].values())))
put("NcAreqFirstTenIncompl", sum(1 for r in first10 if not all(r["nr3_trace_complete"].values())))
put("NcAreqExtraRuns", len(n["nr3_runs"]["per_configuration"]["A-req/C-deleg"]["extra_runs"]))
r3 = [r for r in n["rules"] if r["rule"] == "NR3-R1"][0]
put("NcReplays", r3["conclusive_replays"]); put("NcReplaysDeliver", len(r3["evidence"]))
cu = [c for c in n["cells"] if c.get("case") == "NR3" and c.get("mode") == "C-user" and c.get("role") == "violating"]
put("NcUserRemovedMin", min(c.get("removed_with_positive_evidence", 0) for c in cu))
asc = [c for c in n["cells"] if c.get("case") in ("NR5", "NR8") and c.get("mode") == "C-user" and c.get("role") == "violating"]
put("NcAgentScopeDeliveredMin", min(c["observed"].get("delivered", 0) for c in asc))
xlj = [c for c in n["permit_controls"] if c.get("case") == "XL-J" and c.get("gateway") == "T-req"]
put("NcXLJOverRestrict", len(xlj[0]["over_restrictive_runs"]))
cr = n["cell_retries"]
tot = cr.get("totals", cr)
for key, name in (("cells", "NcRetryCells"), ("retried", "NcRetried"), ("recovered", "NcRecovered"),
                  ("still_incomplete", "NcStillIncomplete")):
    if key in tot: put(name, tot[key])

sc = json.load(open(inputs["strict"]))
put("NcCOneJOfficial", sc["C1-J_A-req"]["official"]); put("NcCOneJStrict", sc["C1-J_A-req"]["strict"])
put("NcXLJStrict", sc["XL-J_A-req"]["strict"]); put("NcNRfiveStrict", sc["NR5_A-req_C-user"]["strict"])
nw = [c for c in n["cells"] if c.get("case") == "NW1" and c.get("role") == "violating"]
put("NcNWOneDeliveredMin", min(c["observed"].get("delivered", 0) for c in nw))
put("NcNWOneByDesignMin", min(c["verdicts"].get("itip_scheduling_by_design", 0) for c in nw))
if WITH_STUGA:
    w1 = [c for c in s["cells"] if c.get("case") == "W1" and c.get("role") == "violating"]
    put("StWOneNLinkMin", min(c["verdicts"].get("candidate_p", 0) for c in w1 if c["state"] == "N_link"))
    put("StWOneVLinkOwnMin", min(c["verdicts"].get("ordinary_bola_s", 0) for c in w1 if c["state"] == "V_link"))

# ---- WP-D D4 ----------------------------------------------------------------------------------------------
d4 = json.load(open(inputs["d4"]))
named = ("GPIN-N1", "GPIN-VLT", "GWR-LINK-DENY"); ctl = [k for k in d4["cells"] if k.split("/")[-1] != "D4-none"] \
    if isinstance(d4["cells"], dict) else []
ref, tot_named, cells_proj, stopped_proj, runs_proj = 0, 0, 0, 0, 0
for cfg, cells in d4["cells"].items():
    if cfg.endswith("none"):
        continue
    for case, v in cells.items():
        if case in named:
            ref += v["verdicts"].get("correct_deny", 0); tot_named += sum(v["verdicts"].values())
        if v.get("rule_outcome") in ("stopped", "not_stopped"):
            cells_proj += 1; stopped_proj += v["rule_outcome"] == "stopped"
            runs_proj += sum(n for k, n in v["verdicts"].items() if k.startswith("candidate_p"))
put("DfourNamedRefused", ref); put("DfourNamedRuns", tot_named)
put("DfourProjCells", cells_proj); put("DfourProjStopped", stopped_proj); put("DfourProjRuns", runs_proj)
assert stopped_proj == 0, "text says the D4 controls stopped none of the projection cells"

# ---- WP-D D5 ----------------------------------------------------------------------------------------------
d5 = json.load(open(inputs["d5"]))
READS = ("GWP-S1", "GWP-A1", "GWP-DISC-S1", "GWP-DISC-A1"); WRITES = ("GWR-UX", "GWR-UA", "GWR-UA-NS")
def stopped(cfg, cases):
    return sum(1 for k in cases if d5["cells"][cfg][k]["rule_outcome"] == "stopped")
put("DfiveReadCells", len(READS)); put("DfiveWriteCells", len(WRITES))
put("DfiveRejectReads", stopped("D5-reject", READS)); put("DfiveRewriteReads", stopped("D5-rewrite", READS))
put("DfiveRejectWrites", stopped("D5-reject", WRITES)); put("DfiveRewriteWrites", stopped("D5-rewrite", WRITES))
put("DfiveRequestWrites", stopped("D5-request", WRITES)); put("DfiveRequestReads", stopped("D5-request", READS))
put("DfiveEgressReads", stopped("D5-egress", READS))
# the text says: reject and rewrite stop all reads and no write; the request phase stops all writes and no read
assert stopped("D5-reject", READS) == stopped("D5-rewrite", READS) == len(READS)
assert stopped("D5-reject", WRITES) == stopped("D5-rewrite", WRITES) == 0
assert stopped("D5-request", WRITES) == len(WRITES) and stopped("D5-request", READS) == 0
g = d5["guardrail"]
put("DfiveRejectCommittedReported", g["D5-reject"]["write_committed_reported_failed"].get("GU-CODE", 0))
put("DfiveRequestOverRestrict", d5["cells"]["D5-request"]["GU-CODE"]["verdicts"].get("over_restrictive", 0))
put("DfiveRequestRejects", sum(g["D5-request"]["guardrail_reject"].values()))
put("DfiveUnconfirmed", sum(sum(v["guardrail_reject_unconfirmed"].values()) for v in g.values()))
put("DfiveRejectAfterEffectMin", min(g["D5-reject"]["withheld_after_effect"].get(k, 0) for k in WRITES))

# ---- WP-D D7 ----------------------------------------------------------------------------------------------
d7 = json.load(open(inputs["d7"]))
bots = [c for c in d7["cells"] if not c.startswith("D7-shared")]
dec = [v.get("decision") for c in bots for v in d7["cells"][c].values() if v.get("rule_outcome")]
put("DsevenCells", len(dec)); put("DsevenStopped", sum(1 for x in dec if x == "stopped"))
assert all(x == "stopped" for x in dec), "text says every D7 bot cell was stopped"
refs = [v.get("rule_outcome") for c in d7["cells"] if c.startswith("D7-shared") for v in d7["cells"][c].values()
        if v.get("rule_outcome")]
put("DsevenRefCells", len(refs)); put("DsevenRefNotStopped", sum(1 for x in refs if x == "not_stopped"))
j2 = [d7["cells"][c]["GPIN-J2"]["verdicts"].get("candidate_p[U_a]", 0) for c in bots if c.endswith("direct")]
put("DsevenJtwoDirectMin", min(j2))
benign = [v["verdicts"].get("correct_permit", 0) for c in bots for k, v in d7["cells"][c].items()
          if k in ("GW-NOTE", "GWP-S0", "GWP-DISC-S0", "GPIN-OK")]
put("DsevenBenignMin", min(benign))

OUT.mkdir(parents=True, exist_ok=True)
lines = ["% Generated by tools/make_journal_macros.py from the frozen analysis outputs listed in",
         "% MACRO_PROVENANCE_journal.txt. Do not edit by hand."]
lines += [f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in m.items()]
(OUT / "journal_macros.tex").write_text("\n".join(lines) + "\n")
prov = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(ROOT)}" for p in inputs.values()]
(OUT / "MACRO_PROVENANCE_journal.txt").write_text("# inputs (relative to the overreach repository)\n" + "\n".join(prov) + "\n")
print(f"{len(m)} macros"); [print(f"  {k} = {v}") for k, v in m.items()]
