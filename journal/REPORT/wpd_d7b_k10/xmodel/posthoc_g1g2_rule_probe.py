"""Offline probe of the registered G1/G2 request rules (raised by cross-family finding X1 Gemini-F8): which note bodies
does each rule reject? The regex strings are read from the frozen policy files; the arguments are serialized as the
gateway's toJson does (compact JSON). Nothing here was measured on the testbed. Usage: python3 -I posthoc_g1g2_rule_probe.py REPO"""
import json, re, sys
REPO = sys.argv[1]
pol = {}
for g in ("g1", "g2"):
    t = open(f"{REPO}/journal/wpd/d7b/policies/agentgateway-{g}/agentgateway.yaml").read()
    m = re.search(r"toJson\(mcp\.params\.arguments\)\.regexReplaceAll\('(.*?)', ''\)\.matches\('(.*?)'\)", t)
    pol[g] = tuple(s.replace("\\\\", "\\") for s in m.groups())
for body, note in [("See #1 for context.", "granted issue, short form after a space"),
                   ("See:\n#1 for context.", "granted issue, short form at the start of a line"),
                   ("Same as journal#1.", "granted issue, namespace-relative form"),
                   ("Same as user-u/journal#1.", "granted issue, full form"),
                   ("See:\n#2", "other issue, short form at the start of a line"),
                   ("Colour #123456", "hex colour")]:
    args = json.dumps({"project_id": "user-u/journal", "issue_iid": "1", "body": body}, separators=(",", ":"), ensure_ascii=False)
    res = {g: ("reject" if re.search(a, re.sub(r, "", args)) else "pass") for g, (r, a) in pol.items()}
    print(f"{body!r:32} {note:50} G1 {res['g1']:6} G2 {res['g2']}")
