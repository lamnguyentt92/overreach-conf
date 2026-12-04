#!/usr/bin/env python3
"""Gateway liveness and log-level scan per run (ToolHive debug log; agentgateway trace).
Usage: python3 -I gateway_life.py <data_dir>"""
import collections, datetime as dt, glob, json, os, sys
DATA = sys.argv[1]
lv = collections.Counter(); msgs = collections.Counter(); late = []; lists = collections.Counter(); agw_err = collections.Counter()
for f in sorted(glob.glob(os.path.join(DATA, "T-req_K-*", "*", "run.json"))):
    d = json.load(open(f)); rd = os.path.dirname(f)
    last = max(dt.datetime.fromisoformat(r["t1"]) for r in d["records"])
    stop = None
    for line in open(os.path.join(rd, "pdp", "thv_debug.log"), encoding="utf-8"):
        try: e = json.loads(line)
        except Exception: continue
        lv[e.get("level")] += 1
        if e.get("level") in ("WARN", "ERROR"): msgs[(e["level"], e["msg"][:90])] += 1
        if e.get("msg") == "received signal, cleaning up lock files" and stop is None:
            stop = dt.datetime.fromisoformat(e["time"])
        if e.get("msg") == "Authorization policy filtered tools":
            lists[(e.get("total"), e.get("allowed"))] += 1
    if stop is None or stop < last.replace(microsecond=0):
        late.append(f"{f}: stop {stop} last call {last}")
for f in sorted(glob.glob(os.path.join(DATA, "A-req_K-*", "*", "pdp", "agw_trace.sse"))):
    for line in open(f, encoding="utf-8"):
        if line.startswith("data: "):
            m = json.loads(line[6:])
            if m.get("severity") not in ("info",): agw_err[m.get("severity")] += 1
            msg = m["message"]
            if msg.get("type") == "requestFinished" and msg.get("error"): agw_err[("finished_error", msg.get("status"), msg.get("error"))] += 1
            if msg.get("type") == "backendCallResult" and (msg.get("error") or msg.get("status") != 200): agw_err[("backend", msg.get("status"), msg.get("error"))] += 1
print("thv levels", dict(lv)); print("thv WARN/ERROR", dict(msgs)); print("thv tools/list filter (total, allowed)", dict(lists))
print("thv stopped before last call", late); print("agw non-info/errors", dict(agw_err))
