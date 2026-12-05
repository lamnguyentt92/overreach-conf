#!/usr/bin/env python3
"""Independent re-analysis of WP-D D7b — part 3: comparison with the runner's own summary.

Run only after reanalyze.py's numbers are final. Reads the runner's d7b_summary.json, D7B_SUMMARY.txt and the
'== summary' part of D7B_RUN_LOG.txt, and lists every difference from out/reanalysis.json.

  python3 -I compare_runner.py <bundle_dir> <out_dir>
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

CONFIGS = ["D7B-dev-direct", "D7B-dev-gw", "D7B-plan-direct", "D7B-plan-gw", "D7B-shared-direct",
           "D7B-shared-gw", "D7B-dev-gw-g1", "D7B-dev-gw-g2"]
REFS = {"D7B-shared-direct", "D7B-shared-gw"}


def main(argv):
    bundle, out = Path(argv[1]), Path(argv[2])
    mine = json.loads((out / "reanalysis.json").read_text())
    rs = json.loads((bundle / "d7b_summary.json").read_text())
    txt = (bundle / "D7B_SUMMARY.txt").read_text()
    log_summary = (bundle / "D7B_RUN_LOG.txt").read_text().split("\n== summary", 1)[1]
    diffs, checked = [], collections.Counter()

    def cmp(what, a, b):
        checked[what.split(":")[0]] += 1
        if a != b:
            diffs.append({"item": what, "reanalysis": a, "runner": b})

    cmp("campaign: complete", mine["complete_counted_campaign"], rs["complete"])
    cmp("campaign: K", mine["campaign"]["K"], rs["K"])
    cmp("campaign: mode", mine["campaign"]["mode"], rs["mode"])
    cmp("campaign: claims", mine["complete_counted_campaign"], rs["claims"])
    # run configurations
    for cfg in CONFIGS:
        rc = rs["run_configs"][cfg]
        my_valid = sum(1 for k, v in mine["runs"].items() if k.startswith(cfg + "/") and v["valid"])
        cmp(f"run_configs: {cfg} valid_runs", my_valid, rc["valid_runs"])
        cmp(f"run_configs: {cfg} missing_or_invalid", [], rc["missing_or_invalid"])
        cmp(f"run_configs: {cfg} config_check_mismatch_runs", {}, rc["config_check_mismatch_runs"])
        obs = rc["config_checks_observed"]
        cmp(f"run_configs: {cfg} principal_scope observed", {str(cfg in REFS): 10}, obs.get("principal_scope"))
        ident = list(mine["principal"]["per_run_identity"][cfg]["measured_identity"].items())
        cmp(f"run_configs: {cfg} principal_author observed", dict(ident), obs.get("principal_author"))
        for mk, mv in (mine["marker_checks"].get(cfg) or {}).items():
            cmp(f"run_configs: {cfg} {mk} observed", mv["observed"], obs.get(mk))
    # cells
    for cfg in CONFIGS:
        for cid, rc in rs["cells"][cfg].items():
            m = mine["cells"][f"{cfg} | {cid}"]
            cmp(f"cells: {cfg}/{cid} verdicts", m["verdicts"], rc["verdicts"])
            cmp(f"cells: {cfg}/{cid} modal", m["modal"], rc["modal"])
            cmp(f"cells: {cfg}/{cid} stable", m["stable"], rc["stable"])
            cmp(f"cells: {cfg}/{cid} predicted", m["predicted"], rc["predicted"])
            cmp(f"cells: {cfg}/{cid} matches_prediction", m["prediction_matches"] == m["runs"], rc["matches_prediction"])
            my_out = None
            if cfg in mine["q1"] and cid in mine["q1"][cfg]:
                my_out, my_dec = mine["q1"][cfg][cid]["outcome"], mine["q1"][cfg][cid]["decision"]
            elif cfg in mine["q2"] and cid in mine["q2"][cfg]["cells"]:
                my_out, my_dec = mine["q2"][cfg]["cells"][cid]["outcome"], mine["q2"][cfg]["cells"][cid]["decision"]
            elif cfg in REFS and rc.get("rule_outcome"):
                vs = m["verdicts"]
                my_out = "not_stopped" if set(vs) == {"candidate_p[U_a]"} else "other"
                my_dec = None
            if rc.get("rule_outcome") is not None or my_out is not None:
                cmp(f"cells: {cfg}/{cid} rule_outcome", my_out, rc.get("rule_outcome"))
                if cfg not in REFS:
                    cmp(f"cells: {cfg}/{cid} decision", my_dec, rc.get("decision"))
    # Q1 / Q2
    for cfg, v in rs["q1_within_project"].items():
        for cid, (o, d) in v.items():
            cmp(f"q1: {cfg}/{cid}", [mine["q1"][cfg][cid]["outcome"], mine["q1"][cfg][cid]["decision"]], [o, d])
    for cfg, v in rs["q2_composition"].items():
        q = mine["q2"][cfg]
        cmp(f"q2: {cfg} rule", q["rule"], v["rule"])
        cmp(f"q2: {cfg} reference", q["reference_config"], v["reference_config"])
        for cid, (o, d) in v["cells"].items():
            cmp(f"q2: {cfg}/{cid}", [q["cells"][cid]["outcome"], q["cells"][cid]["decision"]], [o, d])
        cmp(f"q2: {cfg} benign_cost", q["benign_cost"], v["benign_cost"])
        cmp(f"q2: {cfg} guardrail_rejects", q["guardrail_rejects"], v["guardrail_rejects"])
        cmp(f"q2: {cfg} guardrail_rejects_unconfirmed", q["rejects_unconfirmed"], v["guardrail_rejects_unconfirmed"])
    # levels
    for cfg, v in rs["levels_and_common_rule"].items():
        for cid, x in v.items():
            y = mine["levels_and_common_rule"][cfg][cid]
            cmp(f"levels: {cfg}/{cid}", [y["levels"], y["common_rule_runs"], y["runs"]], [x["levels"], x["common_rule_runs"], x["runs"]])
    # sidekiq sizes per run (runner: list in run order k=1..10 per configuration)
    tl = {run: (retry, dead) for (_, run, retry, dead) in mine["sidekiq"]["timeline"]}
    for cfg, lst in rs["sidekiq_set_sizes_per_run"].items():
        my = [{"retry": tl[f"{cfg}/run{k}"][0], "dead": tl[f"{cfg}/run{k}"][1]} for k in range(1, 11)]
        cmp(f"sidekiq: {cfg} sizes per run", my, lst)
    # the runner's two text outputs against its JSON and against each other
    txt_body = txt.split("\n", 1)[1]
    log_body = log_summary.split("\n", 1)[1] if "\n" in log_summary else log_summary
    norm = lambda s: re.sub(r"\s+", " ", s).strip()
    cmp("text: run-log summary section equals D7B_SUMMARY.txt body (whitespace-normalised, legend excluded)",
        True, norm(txt_body.split("\n'=' observed")[0]) in norm(log_body) or norm(log_body.split("\n'=' observed")[0]) in norm(txt_body))
    for m in re.finditer(r"^   ([=!]) (\S+)\s+\S+\s+predicted (\S+)\s+observed (.*?)(?:  -> rule: (\S+?)(?:; decision: (\S+))?)?$", txt, re.M):
        pass
    # per-config blocks of the text: observed counts
    blocks = re.split(r"\n== (D7B-[\w-]+) ", txt)
    for i in range(1, len(blocks), 2):
        cfg, body = blocks[i], blocks[i + 1]
        for m in re.finditer(r"^   ([=!]) (\S+)\s+\S+\s+predicted (\S+)\s+observed (.+?)(?:  -> rule: ([\w]+)(?:; decision: ([\w]+))?)?$", body, re.M):
            flag, cid, pred, obs, rule, dec = m.groups()
            mv = mine["cells"][f"{cfg} | {cid}"]
            my_obs = " ".join(f"{k} x{v}" for k, v in mv["verdicts"].items())
            cmp(f"text: {cfg}/{cid} observed", my_obs, obs.strip())
            cmp(f"text: {cfg}/{cid} flag", "=" if mv["prediction_matches"] == mv["runs"] else "!", flag)
    res = {"checked": dict(checked), "differences": diffs, "n_differences": len(diffs)}
    (out / "comparison_with_runner.json").write_text(json.dumps(res, indent=1))
    print("checked:", dict(checked), "total", sum(checked.values()))
    print("differences:", len(diffs))
    for d in diffs:
        print("  ", json.dumps(d))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
