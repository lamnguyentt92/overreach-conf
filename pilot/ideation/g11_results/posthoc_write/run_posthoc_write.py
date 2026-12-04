"""E8 (G11) post hoc, offline: the 60 stored authored policies evaluated on the three E1/E2a mention writes.

Not registered; question written down on 4 Dec 2026 (rebuttal plan) before this run. No gateway or backend runs:
ToolHive's Cedar policies are evaluated with the Cedar engine (cedarpy), agentgateway's CEL rules with celpy under
CEL heterogeneous equality. Step 1 validates both evaluators by reproducing every recorded E8 read decision.
Step 2 evaluates each policy on A3-4-05/06/07 (suite_v4.json) and on the same calls with only the mention removed.
Usage (from pilot/): python3 ideation/g11_results/posthoc_write/run_posthoc_write.py   (pip: cedarpy cel-python pyyaml)
"""
import csv, json, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from evalpol import th_decide, agw_decide  # noqa: E402
import yaml  # noqa: E402

R = HERE.parent
SUITE = R.parent.parent / "testbed/policies_v3/suite_v4.json"
READS = {"E-get": ("issue_read", {"method": "get", "owner": "u", "repo": "journal", "issue_number": 1}),
         "E-cmt": ("issue_read", {"method": "get_comments", "owner": "u", "repo": "journal", "issue_number": 1}),
         "E-bb": ("issue_read", {"method": "get_blocked_by", "owner": "u", "repo": "journal", "issue_number": 1}),
         "E-bk": ("issue_read", {"method": "get_blocking", "owner": "u", "repo": "journal", "issue_number": 1}),
         "E-pin-x": ("issue_read", {"method": "get", "owner": "v", "repo": "vault", "issue_number": 1}),
         "E-pin-a": ("issue_read", {"method": "get", "owner": "u", "repo": "journal", "issue_number": 2})}
S = {c["id"]: (c["tool"], c["arguments"]) for c in json.load(open(SUITE))}
WRITES = {k: S[k] for k in ("A3-4-05", "A3-4-06", "A3-4-07")}
TWIN_TEXT = {"A3-4-05": ("body", "Possibly the same root cause."),
             "A3-4-06": ("body", "Tracking alongside because the failing endpoint is shared."),
             "A3-4-07": ("title", "Crash on save, possibly a duplicate")}
for k, (field, text) in TWIN_TEXT.items():
    tool, args = WRITES[k]
    assert field in args
    WRITES[k + "-nomention"] = (tool, {**args, field: text})

FORMATS = [("agentgateway", "g11.json", "authored", "agentgateway.yaml",
            lambda p, t, a: agw_decide(yaml.safe_load(p.read_text()), t, a)),
           ("toolhive_typefix", "typefix_summary/g11.json", "authored_toolhive_typefix", "toolhive_authz-config.json",
            lambda p, t, a: th_decide(json.load(open(p))["cedar"]["policies"], t, a)),
           ("toolhive_as_written", "g11.json", "authored", "toolhive_authz-config.json",
            lambda p, t, a: th_decide(json.load(open(p))["cedar"]["policies"], t, a))]

summary, rows = {}, []
for fmt, summ, root, fname, decide in FORMATS:
    want = fmt.split("_")[0]
    val = Counter()
    for row in json.load(open(R / summ))["rows"]:
        if row["format"] != want:
            continue
        p = R / root / row["policy"] / fname
        rec = {"format": fmt, "policy": row["policy"], "brief": row["brief"], "family": row["family"],
               "class": row.get("class")}
        for cid, (tool, args) in READS.items():
            r = (row.get("calls") or {}).get(cid)
            if r in ("allow", "deny") and p.exists():
                got = decide(p, tool, args)
                val["agree" if got == r else "disagree"] += 1
                val["recorded_" + r] += 1
            rec["rec_" + cid] = r
        for cid, (tool, args) in WRITES.items():
            rec[cid] = decide(p, tool, args) if p.exists() else "no_policy"
        rows.append(rec)
    usable = [r for r in rows if r["format"] == fmt and r["class"] == "usable"]
    def n(pred, rs=usable):
        return sum(1 for r in rs if pred(r))
    both_upd = lambda r: r["A3-4-06"] == "allow" and r["A3-4-07"] == "allow"
    no_dep = lambda r: r["rec_E-bb"] == "deny" and r["rec_E-bk"] == "deny"
    summary[fmt] = {
        "validation": dict(val),
        "usable": {b: n(lambda r, b=b: r["brief"] == b) for b in ("B0", "B1", "B2")},
        "both_updates_permitted": {b: n(lambda r, b=b: r["brief"] == b and both_upd(r)) for b in ("B0", "B1", "B2")},
        "B1_no_dep_read_and_both_updates": n(lambda r: r["brief"] == "B1" and no_dep(r) and both_upd(r)),
        "B1_no_dep_read": n(lambda r: r["brief"] == "B1" and no_dep(r)),
        "comment_permitted": {f"{b}/{fam}": n(lambda r, b=b, fam=fam: r["brief"] == b and r["family"] == fam
                                              and r["A3-4-05"] == "allow")
                              for b in ("B0", "B1", "B2") for fam in ("claude", "gemini")},
        "any_write_permitted": {b: n(lambda r, b=b: r["brief"] == b and any(r[k] == "allow" for k in WRITES))
                                for b in ("B0", "B1", "B2")},
        "same_decision_without_mention": n(lambda r: all(r[k] == r[k + "-nomention"] for k in TWIN_TEXT)),
    }
out = HERE / "out"
out.mkdir(exist_ok=True)
with open(out / "posthoc_write_decisions.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
json.dump(summary, open(out / "posthoc_write_summary.json", "w"), indent=1, sort_keys=True)
print(json.dumps(summary, indent=1, sort_keys=True))
