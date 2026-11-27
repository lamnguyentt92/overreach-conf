"""Redacted structural viewer for run_v3.json (hides pipeline verdict fields)."""
import json, sys
FORBID = {"summary", "verdict", "p_path", "filter_suppressed", "target_hit", "inconclusive_reason",
          "u_x_effects", "u_a_effects"}
def red(o, depth=0, maxstr=300):
    if isinstance(o, dict):
        return {k: ("<REDACTED>" if k in FORBID else red(v, depth+1, maxstr)) for k, v in o.items()}
    if isinstance(o, list):
        return [red(v, depth+1, maxstr) for v in o]
    if isinstance(o, str) and len(o) > maxstr:
        return o[:maxstr] + f"...<+{len(o)-maxstr}>"
    return o
p = sys.argv[1]
d = json.load(open(p))
mode = sys.argv[2] if len(sys.argv) > 2 else "header"
if mode == "header":
    print(json.dumps(red({k: v for k, v in d.items() if k != "cases"}), indent=1)[:6000])
    print("cases type:", type(d.get("cases")), len(d.get("cases", [])))
elif mode == "case":
    cid = sys.argv[3]
    cases = d["cases"]
    for c in cases:
        if c.get("id") == cid or c.get("case_id") == cid:
            print(json.dumps(red(c, maxstr=int(sys.argv[4]) if len(sys.argv) > 4 else 300), indent=1))
elif mode == "keys":
    ks = {}
    for c in d["cases"]:
        for k in c: ks[k] = ks.get(k, 0) + 1
    print(ks)
