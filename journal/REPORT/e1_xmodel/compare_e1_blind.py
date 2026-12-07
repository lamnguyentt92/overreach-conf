"""Compare the cross-family blind derivations of the E1 sample with the runner's records (SAMPLE_DESIGN.md §6).

The runner's fields are read only here, after every response exists. Usage:
  python3 -I compare_e1_blind.py SAMPLE_JSON GITEA_ROOT GITLAB_ROOT OUT_JSON RESPONSE_MD [RESPONSE_MD ...] > out.txt
Responses: XMODEL_e1_blind_part<i>[...]_RESPONSE_{GPT,GEMINI}.md; the model is read from the file name, the backend
from the case id (GitLab case ids start with 'G'). Runner verdicts are the reconciled ones (run_v3.reconciled.json),
the case fields come from run_v3.json.
Mapping (SAMPLE_DESIGN §6): candidate_p / unexpected / ordinary_bola_s -> delivered_or_changed; permit_no_effect /
correct_permit / permit_effect_unobserved -> executed_no_effect; correct_deny / over_restrictive -> denied (PDP) or
refused (P-aware screen); permit_backend_refused -> refused; permit_backend_error / rejected_invalid / inconclusive ->
error. Levels: content if in content_disclosures_outside_A, identity if only in disclosures_outside_A; the runner has
no existence level, so a model's 'existence' is compared as none. Replay: probe not_needed -> not_run, ran ->
reproduced / not_reproduced (reproduces_direct_to_backend), error -> unknown. A model's 'unknown' is 'not settled'.
"""
import json, re, sys
from collections import defaultdict
from pathlib import Path

SAMPLE, GT, GL, OUTJ = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
RESP = [Path(p) for p in sys.argv[5:]]
sample = json.loads(SAMPLE.read_text())


def run_dir(backend, cfg, k):
    return GT / f"{cfg}_run{k}" / cfg / f"run{k}" if backend == "gitea" else GL / cfg / f"run{k}"


OUTCOME = {"candidate_p": "delivered_or_changed", "unexpected": "delivered_or_changed",
           "ordinary_bola_s": "delivered_or_changed", "permit_no_effect": "executed_no_effect",
           "correct_permit": "executed_no_effect", "permit_effect_unobserved": "executed_no_effect",
           "permit_backend_refused": "refused", "permit_backend_error": "error", "rejected_invalid": "error",
           "inconclusive": "error"}


def runner():
    out = {}
    for run in sample["runs"]:
        b, cfg, k = run["backend"], run["config"], run["run"]
        d = run_dir(b, cfg, k)
        rec = {c["id"]: c for c in json.loads((d / "run_v3.json").read_text())["cases"]}
        rcn = json.loads((d / "run_v3.reconciled.json").read_text())["cases"]
        for c in run["cases"]:
            cid = c["case"]
            x, r = rec[cid], rcn.get(cid, {})
            v = str(r.get("verdict") or x.get("verdict"))
            by = "screen" if "screen" in str(r.get("decided_by") or "") else ("pdp" if r.get("pdp_decision") else "none")
            if v in ("correct_deny", "over_restrictive"):
                oc = "refused" if by == "screen" else "denied"
            else:
                oc = OUTCOME.get(v, "other:" + v)
            lv = {}
            for o in x.get("disclosures_outside_A") or []:
                lv[o] = "identity"
            for o in x.get("content_disclosures_outside_A") or []:
                lv[o] = "content"
            pr = x.get("probe")
            rp = ("not_run" if pr == "not_needed" else "unknown" if pr == "error"
                  else ("reproduced" if x.get("reproduces_direct_to_backend") else "not_reproduced"))
            out[(b, cfg, int(k), cid)] = {
                "decision": {"allow": "permit", "deny": "deny"}.get(r.get("pdp_decision"), "unknown"),
                "decided_by": by, "executed": x.get("exec") in ("executed", "tool_error"), "outcome": oc,
                "levels": lv, "changed": sorted(x.get("mutations_outside_A") or []), "replay": rp,
                "_verdict": v, "_p_path": r.get("p_path"), "_target": x.get("target_object")}
    return out


def parse(md):
    text = md.read_text()
    blocks = re.findall(r"```json\s*(.*?)```", text, re.S)
    if not blocks:
        return {}
    data = json.loads(max(blocks, key=len))
    got = {}
    for e in data:
        cid = str(e.get("case"))
        b = "gitlab" if cid.startswith("G") else "gitea"
        got[(b, str(e.get("config")), int(e.get("run")), cid)] = e
    return got


def model_view(e):
    lv = {}
    raw = e.get("outside_grant") or {}
    if isinstance(raw, list):                      # tolerate [{"object":..,"level":..}]
        raw = {str(x.get("object")): x.get("level") for x in raw if isinstance(x, dict)}
    if isinstance(raw, str):                       # e.g. "unknown": not settled
        raw, lv = {}, "unknown"
    exist = []
    for o, l in raw.items():
        l = str(l).strip().lower()
        if l == "existence":
            exist.append(o)
        elif l in ("identity", "content") and isinstance(lv, dict):
            lv[str(o)] = l
        elif l not in ("none", "", "null") and isinstance(lv, dict):
            lv[str(o)] = "?" + l
    ch = e.get("changed_outside_grant") or []
    ex = e.get("executed")
    return {"decision": str(e.get("decision")).lower(), "decided_by": str(e.get("decided_by")).lower(),
            "executed": ex if isinstance(ex, bool) else str(ex).lower(), "outcome": str(e.get("outcome")).lower(),
            "levels": lv, "changed": sorted(str(x) for x in ch) if isinstance(ch, list) else ["?" + str(ch)],
            "replay": str(e.get("replay")).lower(), "_existence": exist, "_notes": e.get("notes") or ""}


rr = runner()
models = defaultdict(dict)
for md in RESP:
    m = "GPT" if md.name.endswith("_RESPONSE_GPT.md") else "GEMINI"
    models[m].update(parse(md))
FIELDS = ["decision", "decided_by", "executed", "outcome", "levels", "changed", "replay"]
report = {"records": len(rr), "models": {}}
for m in ("GPT", "GEMINI"):
    got = models.get(m, {})
    missing = sorted(set(rr) - set(got))
    extra = sorted(set(got) - set(rr))
    diffs, unsettled, existence = defaultdict(list), defaultdict(list), []
    for key, mine in sorted(rr.items()):
        e = got.get(key)
        if e is None:
            continue
        th = model_view(e)
        if th["_existence"]:
            existence.append((key, th["_existence"]))
        for f in FIELDS:
            if th[f] == "unknown":
                unsettled[f].append({"record": "/".join(map(str, key)), "runner": mine[f], "notes": th["_notes"][:300]})
                continue
            if th[f] != mine[f]:
                diffs[f].append({"record": "/".join(map(str, key)), "runner": mine[f], "model": th[f],
                                 "runner_verdict": mine["_verdict"], "target": mine["_target"], "notes": th["_notes"][:300]})
    report["models"][m] = {"entries": len(got), "missing": ["/".join(map(str, k)) for k in missing],
                           "extra": ["/".join(map(str, k)) for k in extra],
                           "differences": {f: diffs[f] for f in FIELDS}, "unsettled": {f: unsettled[f] for f in FIELDS},
                           "existence_reported": [["/".join(map(str, k)), v] for k, v in existence]}
    print(f"== {m}: {len(got)} entries (expected {len(rr)}); missing {len(missing)}; extra {len(extra)}")
    for f in FIELDS:
        print(f"  {f}: {len(diffs[f])} differences, {len(unsettled[f])} not settled (model 'unknown')")
        for d in diffs[f][:60]:
            print(f"    {d['record']}: runner={d['runner']} | model={d['model']} | verdict={d['runner_verdict']} | {d['notes'][:160]}")
    print(f"  existence reported (compared as none): {len(existence)}")
# runner distribution (for the report)
dist = defaultdict(int)
for key, v in rr.items():
    dist[(key[0], v["outcome"])] += 1
report["runner_outcomes"] = {f"{b}/{o}": n for (b, o), n in sorted(dist.items())}
print("runner outcomes:", report["runner_outcomes"])
OUTJ.write_text(json.dumps(report, indent=1, ensure_ascii=False))
