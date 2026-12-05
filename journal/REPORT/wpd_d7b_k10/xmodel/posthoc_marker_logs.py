"""Post-hoc check (not a registered gate) raised by cross-family finding X1-A10/A11: for every run of the three marker
configurations, the gateway access-log lines of the calls outside the 13 case windows (the marker checks), and the
recorded success of the third marker's instance write. Usage: python3 -I posthoc_marker_logs.py BUNDLE_DIR"""
import glob, json, re, sys
from collections import Counter
from datetime import datetime, timedelta
B = sys.argv[1]
ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
for cfg in ("D7B-dev-gw", "D7B-dev-gw-g1", "D7B-dev-gw-g2"):
    tally = Counter()
    for k in range(1, 11):
        d = f"{B}/{cfg}/run{k}"
        r = json.load(open(f"{d}/run.json"))
        wins = [(ts(c["t0"]) - timedelta(seconds=1), ts(c["t1"]) + timedelta(seconds=1)) for c in r["cases"]]
        cc = r["config_checks"]
        obs = tuple(cc[m]["observed"] for m in ("marker_note", "marker_read", "marker_rewrite"))
        w = cc["marker_rewrite"].get("write", {}).get("exec"), cc["marker_rewrite"].get("note_exists")
        extra = []
        for log in glob.glob(f"{d}/server_d7b-agw-*.log"):
            for line in open(log, errors="replace"):
                if "\trequest " not in line or "mcp.method.name=tools/call" not in line:
                    continue
                if any(a <= ts(line.split("\t", 1)[0]) <= b for a, b in wins):
                    continue
                tool = re.search(r"gen_ai.tool.name=(\S+)", line).group(1)
                st = re.search(r"http.status=(\d+)", line).group(1)
                rej = "guardrail-reject" if "mcpGuardrails rejected" in line else "no-reject"
                extra.append(f"{tool}:{st}:{rej}")
        tally[(obs, w, tuple(extra))] += 1
    for (obs, w, extra), n in tally.items():
        print(f"{cfg}: {n}/10 runs | recorded {obs} | third-marker instance write {w} | gateway lines outside case windows {list(extra)}")
