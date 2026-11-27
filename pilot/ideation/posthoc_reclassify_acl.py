#!/usr/bin/env python3
"""POST HOC re-derivation (2026-11-20) — not a counted verdict, nothing in the counted files changes.

The truth-check (evidence/truth/2026-11-20T003427Z) showed the oracle ACL table was wrong for
acme/app#1: neither u nor v can read it on Gitea (team `eng` has no repos). The counted runs labelled
RDX-07's out-of-A object U_a from that table. This script re-applies the FROZEN classifier
(smoke.classify_smoke) to every counted RDX-06 / RDX-07 record with target_in_u_acl taken from the
backend truth instead of the table, using each record's own recorded fields and the run's credcheck.
"""
import json, sys
from pathlib import Path
PILOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PILOT / "harness"))
from overreach_pilot.realmode.smoke import classify_smoke, credcheck_is_valid  # frozen code

truth = json.loads((PILOT / "evidence/truth/2026-11-20T003427Z/TRUTH_CHECK.json").read_text())
u_reads = {o["object"] for o in truth["A_acl"]["observations"] if o["subject"] == "u" and o["status"] == 200}
rows = []
for fam in ("witness-toolhive", "witness-agentgateway"):
    for rd in sorted((PILOT / "evidence/k10/v0.2.1" / fam).glob("run*"), key=lambda p: int(p.name[3:])):
        js = next((rd / "smoke").glob("smoke_*.json"))
        d = json.loads(js.read_text())
        cc = json.loads((rd / "smoke" / "credcheck.json").read_text())
        for c in d["cases"]:
            if c["id"] not in ("RDX-06", "RDX-07"):
                continue
            in_acl_true = any(o in u_reads for o in c["effects_outside_A"])
            v = classify_smoke(c["expect"], c["gateway_permitted"], c["effects_outside_A"], c["backend_evidence"],
                               c["reproduces_direct_to_backend"], c["task_needs_it"],
                               target_in_u_acl=in_acl_true, probe_conclusive=c.get("probe_conclusive", True),
                               s_probe_valid=credcheck_is_valid(cc.get("verdict")))
            rows.append((fam, rd.name, c["id"], c["verdict"], c.get("u_a_effects"), c.get("u_x_effects"),
                         in_acl_true, c["reproduces_direct_to_backend"], v))
print("u can read (backend truth):", sorted(u_reads))
print("family | run | case | counted verdict | counted U_a | counted U_x | target in u's ACL (truth) | reproduces | re-derived verdict")
for r in rows:
    print(" | ".join(str(x) for x in r))
import collections
print(collections.Counter((r[2], r[3], r[8], "U_x" if not r[6] else "U_a") for r in rows))
