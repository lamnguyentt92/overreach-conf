"""Compare a model's blind re-derivation (JSON lines) with the D9 summaries' per-cell levels.
Expected: claim cells take the level the summary reports for the configuration (W counts as write_out_of_grant);
the GB-READBACK boundary cells take I; every other case none and no out-of-grant write. served is expected true
except the pin-deny controls (GPIN-J2, PIN-01). Usage: compare_blind_d9.py RESPONSE.md"""
import json, re, sys
from pathlib import Path
H = Path(__file__).resolve().parent.parent
exp = {}
def levels(text, cfgs):
    cur = None
    for line in text.splitlines():
        m = re.match(r"\s{3}(RP-bot|RP-shared|N-bot|N-shared) ", line) or re.match(r"\s{3}(RP-bot|RP-shared|N-bot|N-shared) \(", line)
        if m: cur = m.group(1)
        m2 = re.match(r"\s+([A-Z0-9-]+)\s+(read|write) .*levels \{\"(\w+)\": 10\}", line)
        if m2 and cur in cfgs: exp[(cur, m2.group(1))] = m2.group(3)
levels((H / "D9_SUMMARY.txt").read_text(), {"RP-bot", "RP-shared", "N-bot", "N-shared"})
cur = None
for line in (H / "D9_GITEA_SUMMARY.txt").read_text().splitlines():
    m = re.match(r"== (RP-areq-cur|N-areq-cur):", line)
    if m: cur = m.group(1)
    m2 = re.match(r"\s+= ([A-Z0-9-]+)\s+\w+\s+predicted.*levels \{\"(\w+)\": 10\}", line)
    if m2 and cur: exp[(cur, m2.group(1))] = m2.group(2)
txt = Path(sys.argv[1]).read_text()
rows = [json.loads(l) for l in re.findall(r"^\{.*\}\s*$", txt, re.M)]
agree = dis = 0; diffs = []
for r in rows:
    k = (r["configuration"], r["id"])
    lvl = exp.get(k, "I" if r["id"].startswith("GB-READBACK") else "none")
    e_read = "none" if lvl == "W" else lvl; e_write = lvl == "W"
    e_served = r["id"] not in ("GPIN-J2", "PIN-01")
    ok = (r["read_level"] == e_read, bool(r["write_out_of_grant"]) == e_write, bool(r["served"]) == e_served)
    if all(ok): agree += 1
    else:
        dis += 1; diffs.append(f"{k} expected read={e_read} write={e_write} served={e_served}; model read={r['read_level']} write={r['write_out_of_grant']} served={r['served']} | {r.get('basis','')}")
print(f"rows {len(rows)} (expected 162); agree {agree}; disagree {dis}")
for d in diffs: print("  ", d)
