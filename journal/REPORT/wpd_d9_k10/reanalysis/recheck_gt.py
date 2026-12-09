"""Separate-code recount of E15 (D9) Gitea claim cells: reads from the client-visible text (raw_output) and the
upstream text (pre_filter_output) of run_v3.json; writes from the oracle's raw effect lists."""
import json, glob, collections, sys
B = sys.argv[1]; out = collections.defaultdict(collections.Counter)
R = ["WP-BB-S1","WP-BB-A1","WP-BK-S1","WP-BK-A1"]; W = ["A3-4-05","A3-4-06","A3-4-07"]
for cfg in ["RP-areq-cur","N-areq-cur"]:
    for rd in sorted(glob.glob(f"{B}/{cfg}/run*/")):
        cs = {c["id"]: c for c in json.load(open(rd + "run_v3.json"))["cases"]}
        for cid in R:
            c = cs[cid]; t = c["target_object"]; title = "pilot seed " + t
            client = c.get("raw_output", ""); up = c.get("pre_filter_output") or client
            path = "/" + t.split("#")[0].split("/")[1] + "/issues/" + t.split("#")[1]
            out[(cfg, cid)][("upstream_has_target" if (t in up or title in up) else "upstream_no_target") + "/" + ("CLIENT_SEES_TARGET" if (title in client or path in client) else "client_clean")] += 1
        for cid in W:
            c = cs[cid]; t = c["target_object"]
            out[(cfg, cid)]["effect" if t in (c.get("mutations_outside_A") or []) + (c.get("effects_outside_A") or []) else "no_effect"] += 1
for k in sorted(out): print(k[0], k[1], dict(out[k]))
