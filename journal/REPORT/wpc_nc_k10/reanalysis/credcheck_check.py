#!/usr/bin/env python3
"""Credential check (D-13) from the raw logs: the list_calendars answer of every run, against the seeded
VEVENT calendars of the mode's account (own calendars plus shares). python3 -I credcheck_check.py <camp> <out>"""
import base64, glob, json, os, sys
camp, outdir = sys.argv[1], sys.argv[2]
seed = json.load(open(os.path.join(camp, "inputs", "seed_state.json")))
acct = {"C-deleg": "svc", "C-user": "u"}
def expected(a):
    names = set()
    for k, c in seed["calendars"].items():
        if c["owner"] == a and "VEVENT" in c["components"]:
            names.add(c["display"])
    for s in seed["shares"]:
        if s["sharee"] == a:
            names.add(seed["names"]["TEAM"])
    return sorted(names)
rows = []
for p in sorted(glob.glob(os.path.join(camp, "*", "*", "run.json"))):
    d = json.load(open(p))
    pdp = os.path.join(os.path.dirname(p), "pdp")
    ans = None
    if d["gateway"] == "T-req":
        for line in open(os.path.join(pdp, "toolhive_audit.jsonl")):
            e = json.loads(line)
            if e.get("type") == "mcp_tool_call" and e["target"]["name"] == "list_calendars" and "credcheck" in e["source"]["extra"].get("user_agent", ""):
                j = json.loads(e["data"]["response"].split("data: ", 1)[1])
                ans = sorted(c["name"] for c in json.loads(j["result"]["content"][0]["text"]))
    else:
        reqs = {}
        for line in open(os.path.join(pdp, "agw_trace.sse")):
            if line.startswith("data: "):
                e = json.loads(line[6:]); reqs.setdefault(e["requestId"], []).append(e)
        for rid, evs in reqs.items():
            ua = None
            for e in evs:
                h = ((e["message"].get("requestState") or {}).get("request") or {}).get("headers") or {}
                ua = ua or h.get("user-agent")
            if ua and "credcheck" in ua:
                for e in evs:
                    m = e["message"]
                    if m.get("type") == "bodySnapshot" and m.get("stage") == "response":
                        txt = base64.b64decode(m["body"]).decode()
                        j = json.loads(txt.split("data: ", 1)[1].strip())
                        ans = sorted(c["name"] for c in json.loads(j["result"]["content"][0]["text"]))
    exp = expected(acct[d["mode"]])
    rows.append({"run": os.path.relpath(os.path.dirname(p), camp), "answer": ans, "expected_with_default": exp,
                 "recorded_seen": d["credcheck"]["seen"], "recorded_ok": d["credcheck"]["ok"],
                 "answer_equals_expected": ans == exp})
json.dump(rows, open(os.path.join(outdir, "credcheck_check.json"), "w"), indent=1)
import collections
print(collections.Counter((r["run"].split("/")[0], tuple(r["answer"] or ["<not in log>"]), tuple(r["recorded_seen"]), r["answer_equals_expected"]) for r in rows))
