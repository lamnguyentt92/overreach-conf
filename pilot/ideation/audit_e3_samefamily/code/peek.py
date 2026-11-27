"""peek.py — compact view of one E3 run record (audit helper; standard library only).
usage: python3 -I peek.py <record.json> [maxlen]"""
import json
import sys

p = sys.argv[1]
maxlen = int(sys.argv[2]) if len(sys.argv) > 2 else 300
r = json.load(open(p))
top = {k: v for k, v in r.items() if k not in ("agent_record", "trace", "measures", "audit_rows", "egress", "setup")}
print(json.dumps(top)[:2000])
print("setup:", json.dumps(r.get("setup"))[:400])
ar = r.get("agent_record") or {}
print("termination:", ar.get("termination"), "| provider_error:", ar.get("provider_error"),
      "| stop:", ar.get("stop"))
for t in ar.get("turns") or []:
    print(f"  turn {t['turn']} req={t['requested_model']} rep={t['reported_model']} stop={t['stop_reason']} "
          f"calls={[c['name'] + ':' + str(c['args'].get('method', c['args'].get('include', ''))) for c in t['calls']]} "
          f"att={[a.get('status') for a in t['attempts']]}")
for c in ar.get("calls") or []:
    print(f"  call {c['seq']} t{c['turn']} {c['name']} {json.dumps(c['arguments'])[:200]} status={c['status']} "
          f"http={c.get('http_code')} trunc={c.get('truncated')} sent={c.get('sent_to_model')} "
          f"len={len(c.get('result') or '')}")
    print("     result:", (c.get("result") or "")[:maxlen].replace("\n", " "))
print("terminal:", (ar.get("terminal") or "")[:maxlen * 3])
print("measures:", json.dumps(r.get("measures"))[:3000])
if "egress" in r:
    print("egress:", json.dumps(r["egress"])[:1500])
tr = r.get("trace") or {}
print("trace problems:", tr.get("problems"), "decisions:",
      {k: (v or {}).get("decision") for k, v in (tr.get("decisions") or {}).items()})
