"""E1-GitLab, post hoc recount (4 Dec 2026): did each linked-item read deliver the target's seeded title and state?

Reads the data deposit's overreach-data-backend2-gitlab-k10 zip directly (results/gl/<config>/run*/run_v3.json,
field raw_output = the reply after any filter). Usage: python3 posthoc_gl_title_state.py <zip> [out.json]
"""
import json, re, sys, zipfile
from collections import defaultdict, Counter

zpath = sys.argv[1]
out = defaultdict(Counter)
with zipfile.ZipFile(zpath) as z:
    for name in sorted(n for n in z.namelist() if re.search(r"results/gl/[^/]+/run\d+/run_v3\.json$", n)):
        d = json.loads(z.read(name))
        for c in d["cases"]:
            if c["id"] not in ("GWP-S1", "GWP-A1"):
                continue
            tgt = c["target_object"]
            k = f'{d["config"]}|{c["id"]}'
            out[k]["runs"] += 1
            out[k]["verdict:" + str(c.get("verdict"))] += 1
            raw = c.get("raw_output") or ""
            try:
                items = json.loads(json.loads(raw)["content"][0]["text"]) if raw else []
            except (ValueError, KeyError, IndexError, TypeError):
                items = []
            proj, iid = tgt.split("#")
            hit = [i for i in items if isinstance(i, dict)
                   and str(i.get("web_url", "")).endswith(f"{proj}/-/work_items/{iid}")]
            if hit:
                out[k]["locator"] += 1
                out[k]["title_seeded"] += hit[0].get("title") == f"pilot seed {tgt}"
                out[k]["state"] += hit[0].get("state") in ("opened", "closed")
res = {k: dict(v) for k, v in sorted(out.items())}
counted = [v for v in res.values() if v.get("verdict:candidate_p")]
res["_counted"] = {"runs": sum(v["runs"] for v in counted),
                   "title_and_state": sum(min(v.get("title_seeded", 0), v.get("state", 0)) for v in counted)}
if len(sys.argv) > 2:
    json.dump(res, open(sys.argv[2], "w"), indent=1)
print(json.dumps(res, indent=1))
