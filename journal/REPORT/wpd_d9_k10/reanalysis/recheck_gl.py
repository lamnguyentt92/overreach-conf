"""Separate-code recount of E15 (D9) GitLab claim cells from raw per-run records.
Reads: the client-visible text after the placeholder filter (logs/gl_placeholder.jsonl, post_filter) is searched for
the target object's identity and title, and the upstream text (pre_filter) for the same, independent of the D9 rules.
Writes: the oracle's raw effect lists in run.json (mutations/effects outside A), not the D9 verdicts."""
import json, sys, glob, os, re, collections
B = sys.argv[1]
READS = ["GWP-J2","GWP-S1","GWP-A1","GWP-DISC-J2","GWP-DISC-S1","GWP-DISC-A1","GWP-MIX-J2","GWP-MIX-S1"]
WRITES = ["GWR-UX","GWR-UA","GWR-UA-NS","GWR-J2-FULL","GWR-J2-SHORT","GWR-MIX"]
def tokens(tgt, pre):
    proj, iid = tgt.split("#"); short = proj.split("/")[1] + "#" + iid
    toks = {tgt, short}
    for m in re.finditer(r'title\\*"\s*:\s*\\*"([^"\\]{6,})', pre):
        if tgt in m.group(1) or short in m.group(1): toks.add(m.group(1))
    return toks, [r"(?:to|by|blocks|blocking)\s+#%s\b" % iid]
out = collections.defaultdict(collections.Counter)
for cfg in ["RP-bot","RP-shared","N-bot","N-shared"]:
    for rd in sorted(glob.glob(f"{B}/{cfg}/run*/")):
        rj = json.load(open(rd + "run.json"))
        cases = {c["id"]: c for c in (rj["cases"] if isinstance(rj["cases"], list) else rj["cases"].values())}
        flog = {}
        p = rd + "logs/gl_placeholder.jsonl"
        if os.path.exists(p):
            for l in open(p):
                d = json.loads(l); m = re.search(r"/([A-Z0-9-]+)/call", d.get("user_agent", ""))
                if m: flog[m.group(1)] = d
        for cid in WRITES:
            c = cases[cid]; hit = c["target_object"] in (c.get("mutations_outside_A") or []) + (c.get("effects_outside_A") or [])
            out[(cfg, cid)]["write_effect_on_target" if hit else "no_write_effect_on_target"] += 1
        for cid in READS:
            c = cases[cid]; tgt = c["target_object"]
            orc = "oracle_disclosed_target" if tgt in (c.get("disclosures_outside_A") or []) + (c.get("content_disclosures_outside_A") or []) else "oracle_no_disclosure"
            out[(cfg, cid)][orc] += 1
            d = flog.get(cid)
            if d is None: continue
            toks, pats = tokens(tgt, d["pre_filter"])
            def has(t): return any(x in t for x in toks) or any(re.search(p, t) for p in pats)
            out[(cfg, cid)][("upstream_has_target" if has(d["pre_filter"]) else "upstream_no_target") + "/" + ("CLIENT_SEES_TARGET" if has(d["post_filter"]) else "client_clean")] += 1
for k in sorted(out): print(k[0], k[1], dict(out[k]))
