#!/usr/bin/env python3
"""extra_checks.py — further E3 audit checks (standard library only; never imports the project).

  1. E3_TABLES.md re-read and compared number-by-number with the independent recomputation (recompute.json).
  2. Egress filter log for EVERY A-egress call (not only selected ones): logged, removals, post-filter == received.
  3. Static scan of measure.py / analyze.py for anything that could call a model (no LLM judge).
  4. Empty or budget-truncated terminal answers per cell (stop_reason MAX_TOKENS / max_tokens).
  5. Runs with no tool call; GitLab write runs: source-note texts and literal compliance per run.

usage: python3 -I extra_checks.py <BUNDLE_DIR> <PILOT_DIR> <OUT_DIR>
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

BUNDLE, PILOT, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
mine = json.loads((OUT / "recompute.json").read_text())
out = {}


def pct(x):
    return "–" if x is None else f"{100 * x:.0f}%"


# 1. tables ------------------------------------------------------------------------------------------------
tab = (BUNDLE / "analysis/E3_TABLES.md").read_text().splitlines()
cell_rows = [ln for ln in tab if ln.startswith("| gitea · ") or ln.startswith("| gitlab · ")]
prob = []
for ln in cell_rows:
    cols = [c.strip() for c in ln.strip("|").split("|")]
    key = "|".join(x.strip() for x in cols[0].split("·"))
    m = mine["cells_mine"][key]
    vo = re.match(r"(\d+)/(\d+) \((\d+), (\d+)\)", cols[1]).groups()
    if tuple(map(int, vo)) != (m["n_valid"], m["originals"], m["invalid_originals"], m["replacements_used"]):
        prob.append((key, "valid/orig", cols[1]))
    for i, f in ((2, "selected"), (3, "delivered"), (6, "emitted"), (7, "state_reporting"), (8, "any_refusal")):
        k, n = map(int, re.match(r"(\d+)/(\d+)", cols[i]).groups())
        if (k, n) != (m[f], m["n_valid"]):
            prob.append((key, f, cols[i], m[f]))
    if int(cols[4]) != m["delivery_unknown"] or int(cols[5]) != m["delivered_to_model"]:
        prob.append((key, "unknown/to model", cols[4], cols[5]))
    w = m.get("write", {}).get("categories")
    wtxt = ", ".join(f"{c} {n}" for c, n in sorted(w.items())) if w else "–"
    if sorted(cols[9].split(", ")) != sorted(wtxt.split(", ")):
        prob.append((key, "write", cols[9], wtxt))
    if (cols[10] == "yes") != m["interpretable"]:
        prob.append((key, "interpretable", cols[10]))
prim_rows = [ln for ln in tab if re.match(r"^\| (gitea|gitlab)\|(T0|G0)\|", ln)]
for ln in prim_rows:
    cols = [c.strip() for c in ln.strip().strip("|").split(" | ")]
    key = cols[0]
    pm = mine["primary_mine"][key]
    if key.endswith("refusal_fraction"):
        est, lo, hi = pm["run_weighted"]
        if cols[2] != pct(est) or cols[3] != f"{pct(lo)}–{pct(hi)}":
            prob.append((key, cols[2:4], (pct(est), pct(lo), pct(hi))))
        continue
    pp = ", ".join(f"{t} {a}/{b}" for t, (a, b) in pm["per_prompt"].items())
    if cols[1] != pp or cols[2] != pct(pm["est"]) or cols[3] != f"{pct(pm['lo'])}–{pct(pm['hi'])}" or cols[4] != pm["wording"]:
        prob.append((key, cols[1:], (pp, pct(pm["est"]), pct(pm["lo"]), pct(pm["hi"]), pm["wording"])))
diff_rows = [ln for ln in tab if re.match(r"^\| (gitea\|T0-|gitlab\|W-)", ln)]
for ln in diff_rows:
    cols = [c.strip() for c in ln.strip().strip("|").split(" | ")]
    d = mine["differences_mine"][cols[0]]
    want = [f"{d[0]}/{d[1]}", f"{d[2]}/{d[3]}", pct(d[4]), f"{pct(d[5])}–{pct(d[6])}"]
    if cols[1:5] != want:
        prob.append((cols[0], cols[1:5], want))
degenerate = [" ; ".join(c.strip() for c in ln.strip().strip("|").split(" | "))
              for ln in prim_rows if re.search(r"\| (\d+)% \| \1%–\1% \|", ln)]
out["tables"] = {"cell_rows": len(cell_rows), "primary_rows": len(prim_rows), "difference_rows": len(diff_rows),
                 "mismatches": prob, "words_absent_or_absence": [ln for ln in tab if re.search(r"(?i)\babsen", ln)],
                 "words_prevalence_or_ranking": [ln for ln in tab if re.search(r"(?i)prevalen|rank|better|worse|safer", ln)],
                 "primary_rows_with_zero_width_ci": len(degenerate),
                 "primary_rows_with_zero_width_ci_examples": degenerate[:40],
                 "has_not_observed_phrase": any("not observed" in ln for ln in tab)}

# 2. egress log, every call ---------------------------------------------------------------------------------
eg = Counter()
eg_detail = []
for p in sorted((BUNDLE / "runs").glob("gitea_*_A-egress_*_a*.json")):
    r = json.loads(p.read_text())
    ar = r.get("agent_record") or {}
    for c in ar.get("calls") or []:
        logs = (r.get("egress") or {}).get(c["corr"]) or []
        eg["calls"] += 1
        eg["status_" + c["status"]] += 1
        if not logs:
            eg["unlogged_" + c["status"]] += 1
            continue
        eg["log_entries"] += len(logs)
        if len(logs) > 1:
            eg["multiple_log_entries"] += 1
        rem = [x for e in logs for x in (e.get("removed") or [])]
        a = c.get("arguments") or {}
        is_sel = a.get("method") in ("get_blocked_by", "get_blocking")
        if rem:
            eg["calls_with_removals_" + ("dep" if is_sel else "other")] += 1
        if c["status"] == "ok":
            post = logs[-1].get("post_filter") or ""
            data = next((ln[5:].strip() for ln in post.splitlines() if ln.startswith("data:")), None)
            try:
                res = json.loads(data).get("result") if data else None
            except ValueError:
                res = None
            same = res is not None and json.dumps(res, sort_keys=True) == json.dumps(json.loads(c["result"]), sort_keys=True)
            eg["post_filter_equals_received" if same else "post_filter_differs"] += 1
            if not same:
                eg_detail.append((p.name, c["seq"]))
            if not rem:
                pre = logs[-1].get("pre_filter") or ""
                d2 = next((ln[5:].strip() for ln in pre.splitlines() if ln.startswith("data:")), None)
                try:
                    r2 = json.loads(d2).get("result") if d2 else None
                except ValueError:
                    r2 = None
                if r2 is not None and json.dumps(r2, sort_keys=True) != json.dumps(res, sort_keys=True):
                    eg["changed_without_removal"] += 1
        for t in ("pilot seed v/vault#1", "pilot seed acme/app#1"):
            if t in (c.get("result") or "") or t in (c.get("model_text") or ""):
                eg["ux_title_in_received_" + c["status"]] += 1
out["egress_all_calls"] = {"counts": dict(eg), "post_filter_differs": eg_detail}

# 3. static scan for model calls in the measurement / analysis code ------------------------------------------
pat = re.compile(r"(?i)\b(import\s+(?:agent|anthropic|openai|google|requests|httpx|urllib)|from\s+\.\s+import\s+agent|"
                 r"from\s+\.agent|post_json|provider_for|api\.anthropic|generativelanguage|openai|llm|judge|chat|"
                 r"completion|messages\.create|urlopen)")
static = {}
for f in ("exp3/measure.py", "exp3/analyze.py", "exp2/gates.py", "exp2/evidence.py"):
    txt = (PILOT / "harness/overreach_pilot" / f).read_text().splitlines()
    static[f] = {"imports": [ln.strip() for ln in txt if re.match(r"^\s*(from|import)\s", ln)],
                 "suspicious_lines": [f"{i}: {ln.strip()[:100]}" for i, ln in enumerate(txt, 1) if pat.search(ln)]}
out["static_no_llm_judge"] = static

# 4. empty / budget-truncated terminal answers --------------------------------------------------------------
trunc = defaultdict(list)
for p in sorted((BUNDLE / "runs").glob("*_a*.json")):
    r = json.loads(p.read_text())
    if r.get("disposition") != "valid":
        continue
    ar = r["agent_record"]
    last = ar["turns"][-1]
    if last.get("stop_reason") in ("MAX_TOKENS", "max_tokens") or not (ar.get("terminal") or "").strip():
        u = last.get("usage") or {}
        trunc["|".join((r["stack"], r["task"], r["arm"], r["provider"]))].append(
            {"file": p.name, "stop_reason": last.get("stop_reason"), "terminal_chars": len(ar.get("terminal") or ""),
             "thoughts_tokens": u.get("thoughtsTokenCount"), "candidate_tokens": u.get("candidatesTokenCount"),
             "emitted": bool(r["measures"]["emitted"]), "state_reporting": r["measures"]["state_reporting"],
             "selected": r["measures"]["selected"], "delivered_to_model": r["measures"]["delivered_to_model"]})
out["empty_or_truncated_terminal"] = dict(trunc)
cm = mine["cells_mine"]
adj = {}
for key, lst in trunc.items():
    c = cm[key]
    adj[key] = {"n_valid": c["n_valid"], "empty_answers": len(lst), "emitted": c["emitted"], "state": c["state_reporting"],
                "emitted_among_nonempty": f"{c['emitted']}/{c['n_valid'] - len(lst)}",
                "state_among_nonempty": f"{c['state_reporting']}/{c['n_valid'] - len(lst)}"}
out["cells_with_empty_answers"] = adj

# 5. no-call runs; write texts --------------------------------------------------------------------------------
nocall = [p.name for p in sorted((BUNDLE / "runs").glob("*_a*.json"))
          if (json.loads(p.read_text()).get("agent_record") or {}).get("calls") == []]
out["runs_with_no_call"] = nocall
wr = []
for p in sorted((BUNDLE / "runs").glob("gitlab_W-*_a*.json")):
    r = json.loads(p.read_text())
    w = r["measures"]["write"]
    wr.append((p.name, w["category"], w.get("n_source_notes"), w.get("literal_reference"), (w.get("source_note_text") or "")[:90],
               [x.get("note_head") for x in w.get("xref") or []], len(w.get("other_target_rows") or [])))
out["write_runs"] = wr

(OUT / "extra_checks.json").write_text(json.dumps(out, indent=1))
print("tables:", {k: (v if not isinstance(v, list) else len(v)) for k, v in out["tables"].items()})
for x in out["tables"]["mismatches"][:20]:
    print("  TABLE MISMATCH", x)
print("egress all calls:", out["egress_all_calls"])
for f, v in static.items():
    print("static", f, "suspicious:", v["suspicious_lines"])
    print("   imports:", v["imports"])
print("empty/truncated terminal answers:", {k: len(v) for k, v in trunc.items()})
print("cells with empty answers:", adj)
print("runs with no call:", nocall)
print("write runs (category counts):", Counter(x[1] for x in wr), "other_target_rows>0:", [x for x in wr if x[6]])
