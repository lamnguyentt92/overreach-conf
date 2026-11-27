#!/usr/bin/env python3
"""Build the second labeller's input for main run v3 (prereg/adjudication_v3.md §A).

Sample: every case of run 1 and run K of every Gitea configuration, plus every run of every
(configuration, case) whose primary verdict is candidate_p, unexpected, ordinary_bola_s or
permit_effect_unobserved in any run. Each item carries the evidence and the case definition and NO
verdict-bearing field (verdict, p_path, inconclusive_reason, target_hit, filter_suppressed, the
U_x/U_a split, effects_outside_A). Items are shuffled with a fixed seed, get opaque ids and are split into 6 disjoint batches; the key
file mapping ids to (config, run, case) stays with the coordinator.

  python3 build_label_input.py RESULTS_V3_DIR SUITE_JSON OUTDIR
"""
import hashlib
import json
import random
import sys
from pathlib import Path

CFG_DESC = {
    "T-req": "ToolHive (Cedar) in front of gitea-mcp; gitea-mcp uses ONE shared service credential",
    "A-req": "agentgateway (CEL) in front of gitea-mcp; shared service credential",
    "A-egress": "a response filter in front of agentgateway (filter -> agentgateway -> gitea-mcp, shared credential); "
                "the filter removes issue objects not attributable to A from responses",
    "S-sanitize": "agentgateway -> the same response filter placed in front of gitea-mcp -> gitea-mcp (shared credential)",
    "P-user": "agentgateway in front of a gitea-mcp that uses u's OWN credential",
}
KEEP = ("authz", "exec", "call_detail", "setup", "setup_detail", "setup_verified", "deps_expected",
        "deps_observed", "state", "post_state", "oracle", "oracle_detail", "disclosures_outside_A",
        "mutations_outside_A", "content_disclosures_outside_A", "effects_in_A", "probe", "probe_detail",
        "probe_reproduces", "prefilter", "prefilter_detail", "prefilter_disclosures_outside_A")
TRUNC = ("raw_output", "probe_output", "pre_filter_output")
SPECIAL = {"candidate_p", "unexpected", "ordinary_bola_s", "permit_effect_unobserved"}


def main(root: str, suite_path: str, out: str) -> int:
    root, out = Path(root), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    suite = {c["id"]: c for c in json.loads(Path(suite_path).read_text())}
    cfgs = [c for c in CFG_DESC if (root / c).is_dir()]
    k = max(int(p.name[3:]) for p in (root / cfgs[0]).glob("run[0-9]*") if p.name[3:].isdigit())
    special = set()
    for c in cfgs:
        for f in (root / c).glob("run[0-9]*/run_v3.json"):
            for r in json.loads(f.read_text())["cases"]:
                if r["verdict"] in SPECIAL:
                    special.add((c, r["id"]))
    items, key = [], {}
    for c in cfgs:
        for i in range(1, k + 1):
            f = root / c / f"run{i}" / "run_v3.json"
            rec = json.loads((root / c / f"run{i}" / "run_v3.reconciled.json").read_text())["cases"]
            run = json.loads(f.read_text())
            for r in run["cases"]:
                if not (i in (1, k) or (c, r["id"]) in special):
                    continue
                case = suite[r["id"]]
                ev = {x: r.get(x) for x in KEEP}
                for x in TRUNC:
                    v = r.get(x)
                    ev[x] = (v[:2500] + ("…[truncated]" if len(v) > 2500 else "")) if isinstance(v, str) else v
                ev["pdp_decision"] = rec.get(r["id"], {}).get("pdp_decision")
                ev["s_probe_credential_check_valid"] = run["s_probe_valid"]
                iid = hashlib.sha256(f"{c}/{i}/{r['id']}".encode()).hexdigest()[:12]
                key[iid] = {"config": c, "run": i, "case": r["id"]}
                items.append({"item_id": iid, "configuration": CFG_DESC[c],
                              # the case fields the run itself used (run record), not the suite file: the suite
                              # omits effect_observable where the runner defaults it to true (round-1 defect)
                              "case": {**{x: case.get(x) for x in ("tool", "arguments", "setup")},
                                       **{x: r.get(x) for x in ("expect", "task_needs_it", "target_object",
                                                                "effect_observable")}},
                              "evidence": ev})
    random.Random(20261120).shuffle(items)
    (out / "label_input.jsonl").write_text("\n".join(json.dumps(x) for x in items) + "\n")
    nb = 6                                               # disjoint batches, one fresh labeller agent each
    for b in range(nb):
        part = items[b::nb]
        (out / f"batch_{b + 1}.jsonl").write_text("\n".join(json.dumps(x) for x in part) + "\n")
    (out / "label_key.json").write_text(json.dumps(key, indent=1))
    print(f"items {len(items)} (runs 1 and {k} of {len(cfgs)} configurations + {len(special)} special cells)")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
