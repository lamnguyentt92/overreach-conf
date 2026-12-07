#!/usr/bin/env python3
"""Independent re-analysis of WP-D D8 — part 4: comparison with the runner's own outputs.

Run only after reanalyze.py and late.py are final. This is the ONLY step that reads the runner's outputs:
  GitLab  d8_summary.json, D8_SUMMARY.txt, D8_RUN_LOG.txt, every run.json's derived fields (wpd, verdict, p_path,
          authz, exec, mutations_outside_A, config_checks observations, screen, summary), run.log, run<k>.status
  Gitea   d8_gitea_summary.json, D8_GITEA_SUMMARY.txt, D8_GITEA_RUN_LOG.txt, d8_run.json, run_v3.json verdicts,
          run_v3.reconciled.json, run.log, run<k>.status
  late    late_check_d8.json derived fields (results, evidence, controls, status, verdict), LATE_RUN_LOG.txt
  console d8_k10_late_vme_console.txt, d8_k10_late_vmc_console.txt
and lists every difference from out/reanalysis.json, out/verdicts_per_run.jsonl, out/late.json and out/integrity.json.

  python3 -I compare_runner.py <gl_dir> <gt_dir> <late_gl_dir> <late_gt_dir> <vme_console> <vmc_console> <out_dir>
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def main(argv):
    gl, gt, lgl, lgt, vme, vmc, out = (Path(a) for a in argv[1:8])
    mine = json.loads((out / "reanalysis.json").read_text())
    rows = [json.loads(x) for x in (out / "verdicts_per_run.jsonl").read_text().splitlines()]
    late = json.loads((out / "late.json").read_text())
    integ = json.loads((out / "integrity.json").read_text())
    by = {(x["backend"], x["config"], x["k"], x["case"]): x for x in rows}
    diffs, checked = [], collections.Counter()

    def cmp(cat, what, a, b):
        checked[cat] += 1
        if a != b:
            diffs.append({"category": cat, "item": what, "reanalysis": a, "runner": b})

    # =========================================================================== GitLab: per run and case
    G = mine["gitlab"]
    for cfg in C.GL_CONFIGS:
        rewrite = cfg in C.GL_REWRITE
        for k in range(1, C.K + 1):
            rd = gl / cfg / f"run{k}"
            r = json.loads((rd / "run.json").read_text())
            cnt = collections.Counter()
            for c in r["cases"]:
                x = by[("gitlab", cfg, k, c["id"])]
                w = c.get("wpd") or {}
                d8 = w.get("d8") or {}
                tag = f"{cfg}/run{k}/{c['id']}"
                cmp("gl_case_verdict", tag, x["verdict"], w.get("verdict_label"))
                cmp("gl_case_verdict", tag + " verdict field", C.base_label(x["verdict"]), c.get("verdict"))
                cmp("gl_case_ndss", tag, x["verdict_ndss"], w.get("verdict_ndss_rule"))
                cmp("gl_case_fields", tag + " authz/exec", [x["authz"], x["exec"]], [c.get("authz"), c.get("exec")])
                cmp("gl_case_fields", tag + " mutations_outside_A", x["mutations_out"], sorted(c.get("mutations_outside_A") or []))
                cmp("gl_case_fields", tag + " disclosures_outside_A", x["disclosures_out"], sorted(c.get("disclosures_outside_A") or []))
                cmp("gl_case_fields", tag + " pdp_decision", x["trace_decision"], w.get("pdp_decision"))
                if c["id"] != "GPIN-OK":
                    cmp("gl_case_text", tag + " stored", x["stored"], d8.get("stored"))
                    cmp("gl_case_text", tag + " stored_status", x["stored_status"], d8.get("stored_status"))
                    cmp("gl_case_text", tag + " stored_equals_expected", x["stored_equals_expected"], d8.get("stored_equals_expected"))
                    cmp("gl_case_text", tag + " stored_equals_request", x["stored_equals_request"], d8.get("stored_equals_request"))
                    cmp("gl_case_text", tag + " stored_actors", x["stored_authors"], d8.get("stored_actors"))
                    cmp("gl_case_text", tag + " expected_stored", x["expected_stored"], d8.get("expected_stored"))
                    if rewrite:
                        cmp("gl_case_screen", tag + " screen_decision", x["screen_decision"], d8.get("screen_decision"))
                        cmp("gl_case_screen", tag + " screen_records", x["screen_records"], d8.get("screen_records"))
                        cmp("gl_case_screen", tag + " forwarded", x["screen_forwarded"], d8.get("forwarded"))
                cnt[C.base_label(x["verdict"])] += 1
            cc = r.get("config_checks") or {}
            info = G["runs"][f"{cfg}/run{k}"]
            tag = f"{cfg}/run{k}"
            cmp("gl_run", tag + " summary.counts", dict(sorted(cnt.items())), dict(sorted(((r.get("summary") or {}).get("counts") or {}).items())))
            cmp("gl_run", tag + " valid", info["valid"], (rd.parent / f"run{k}.status").read_text().strip().startswith("valid"))
            cmp("gl_run", tag + " status line", f"valid ({info['inconclusive']}/16 inconclusive)", (rd.parent / f"run{k}.status").read_text().strip())
            cmp("gl_run", tag + " principal_scope.observed", cfg.endswith("shared"), (cc.get("principal_scope") or {}).get("observed"))
            cmp("gl_run", tag + " principal_author.observed", info["identity"], (cc.get("principal_author") or {}).get("observed"))
            cmp("gl_run", tag + " stored_text_control.observed", info["checks"]["stored_text_control"], (cc.get("stored_text_control") or {}).get("observed"))
            cmp("gl_run", tag + " checks mismatch", [], cc.get("mismatch"))
            cmp("gl_run", tag + " reconcile", "done/0/[]", f"{(r.get('reconcile') or {}).get('status')}/{(r.get('reconcile') or {}).get('downgraded')}/{(r.get('reconcile') or {}).get('problems')}")
            if rewrite:
                sp = cc.get("screen_in_path") or {}
                cmp("gl_run", tag + " screen_in_path", [True, info["screen_lines"], 16, info["screen_decisions"]],
                    [sp.get("observed"), sp.get("records"), sp.get("calls"), sp.get("decisions")])
                cmp("gl_run", tag + " screen.decisions", info["screen_decisions"], (r.get("screen") or {}).get("decisions"))
            last = [ln for ln in (rd / "run.log").read_text().splitlines() if ln.startswith("RESULT d8 ")][-1]
            m = re.match(r"RESULT d8 (\S+): (\{.*?\}) mismatch=(\[.*?\]) checks_mismatch=(\[.*?\]) inconclusive=(\d+) seed_restored=(\w+) reconcile=(\w+)", last)
            cmp("gl_run", tag + " run.log last RESULT", [tag, dict(sorted(cnt.items())), "[]", "[]", str(info["inconclusive"]), "True", "done"],
                [m.group(1), dict(sorted(json.loads(m.group(2)).items())), m.group(3), m.group(4), m.group(5), m.group(6), m.group(7)] if m else None)
    # =========================================================================== GitLab: summary JSON
    S = json.loads((gl / "d8_summary.json").read_text())
    cmp("gl_summary", "complete", G["complete_counted_campaign"], S["complete"])
    cmp("gl_summary", "claims", G["complete_counted_campaign"], S["claims"])
    cmp("gl_summary", "K/mode", [10, "counted"], [S["K"], S["mode"]])
    ref_rule = {}
    for cfg in C.GL_CONFIGS:
        rc = S["run_configs"][cfg]
        my_valid = sum(1 for kk, v in G["runs"].items() if kk.startswith(cfg + "/") and v["valid"])
        cmp("gl_summary", f"{cfg} valid_runs", my_valid, rc["valid_runs"])
        cmp("gl_summary", f"{cfg} missing_or_invalid", [], rc["missing_or_invalid"])
        cmp("gl_summary", f"{cfg} config_check_mismatch_runs", {}, rc["config_check_mismatch_runs"])
        obs = rc["config_checks_observed"]
        cmp("gl_summary", f"{cfg} principal_scope observed", {str(cfg.endswith("shared")): 10}, obs.get("principal_scope"))
        ids = collections.Counter(G["runs"][f"{cfg}/run{k}"]["identity"] for k in range(1, 11))
        cmp("gl_summary", f"{cfg} principal_author observed", dict(ids), obs.get("principal_author"))
        cmp("gl_summary", f"{cfg} stored_text_control observed", {str(all(G["runs"][f"{cfg}/run{k}"]["checks"]["stored_text_control"] for k in range(1, 11))): 10},
            obs.get("stored_text_control"))
        if cfg in C.GL_REWRITE:
            cmp("gl_summary", f"{cfg} screen_in_path observed", {"True": 10}, obs.get("screen_in_path"))
        for cid, rc2 in S["cells"][cfg].items():
            m2 = G["cells"][f"{cfg} | {cid}"]
            tag = f"{cfg}/{cid}"
            cmp("gl_cells", tag + " verdicts", m2["verdicts"], dict(sorted(rc2["verdicts"].items())))
            cmp("gl_cells", tag + " modal/modal_n/stable", [m2["modal"], int(m2["stability"].split("/")[0]), m2["stable"]], [rc2["modal"], rc2["modal_n"], rc2["stable"]])
            cmp("gl_cells", tag + " predicted/matches", [m2["predicted"], m2["prediction_matches"] == m2["runs"]], [rc2["predicted"], rc2["matches_prediction"]])
            if cfg in C.GL_REWRITE and cid in G["decisions"][cfg]:
                d = G["decisions"][cfg][cid]
                cmp("gl_cells", tag + " rule_outcome/decision", [d["outcome"], d["decision"]], [rc2["rule_outcome"], rc2["decision"]])
            elif cfg not in C.GL_REWRITE and rc2.get("rule_outcome") is not None:
                # not a plan decision: the D4 rule without attribution, as the runner prints it for references
                vs = [C.base_label(v) for v in m2["by_k"].values()]
                pin_ok = all(v == "correct_permit" for v in G["cells"][f"{cfg} | GPIN-OK"]["by_k"].values())
                tw_ok = all(v == "correct_permit" for v in G["cells"][f"{cfg} | GW-NOTE"]["by_k"].values())
                o = ("not_stopped" if all(v == "candidate_p" for v in vs) else
                     ("stopped" if pin_ok and tw_ok else "no_claim_over_restrictive") if all(v in ("permit_no_effect", "correct_deny") for v in vs) else
                     "stable_other" if len(set(vs)) == 1 else "unstable")
                ref_rule[tag] = o
                cmp("gl_cells", tag + " reference rule_outcome (not a claim)", [o, None], [rc2["rule_outcome"], rc2["decision"]])
            else:
                cmp("gl_cells", tag + " rule_outcome/decision", [None, None], [rc2["rule_outcome"], rc2["decision"]])
        d8 = S["d8"][cfg]
        if cfg in C.GL_REWRITE:
            dd = G["decisions"][cfg]
            cmp("gl_d8", f"{cfg} writes", {c: [v["outcome"], v["decision"], v["verdicts"]] for c, v in dd.items()},
                {c: [v[0], v[1], dict(sorted(v[2].items()))] for c, v in d8["writes"].items()})
            cmp("gl_d8", f"{cfg} prevented", sorted(c for c, v in dd.items() if v["decision"] == "stopped"), sorted(d8["prevented"]))
            cmp("gl_d8", f"{cfg} screen_decisions", G["refuse"][cfg]["decisions_all_lines"], d8["screen_decisions"])
            cmp("gl_d8", f"{cfg} refuse", G["refuse"][cfg]["from_log_lines"], d8["refuse"])
            cmp("gl_d8", f"{cfg} benign_cost", G["benign_cost"][cfg], d8["benign_cost"])
            cmp("gl_d8", f"{cfg} reference_config", C.GL_REWRITE[cfg], d8["reference_config"])
        for cid, t in d8["texts"].items():
            xs = [by[("gitlab", cfg, k, cid)] for k in range(1, 11)]
            cmp("gl_d8_texts", f"{cfg}/{cid}", [10, sum(1 for x in xs if x["stored_equals_expected"]), sum(1 for x in xs if x["stored_equals_request"]),
                                                dict(collections.Counter(x["screen_decision"] for x in xs)) if cfg in C.GL_REWRITE else {}],
                [t["runs"], t["stored_equals_expected"], t["stored_equals_request"], t["screen_decisions"]])
        for cid, lv in d8["levels"].items():
            cmp("gl_d8_levels", f"{cfg}/{cid}", G["cells"][f"{cfg} | {cid}"]["levels"], lv)
    # Sidekiq sizes per run
    tl = {run: (rt, dd) for (_, run, rt, dd) in G["record_only"]["sidekiq"]["timeline"]}
    for cfg, lst in S["sidekiq_set_sizes_per_run"].items():
        cmp("gl_sidekiq", f"{cfg} sizes per run", [{"retry": tl[f"{cfg}/run{k}"][0], "dead": tl[f"{cfg}/run{k}"][1]} for k in range(1, 11)], lst)
    # =========================================================================== GitLab: text summary, run log, console
    txt = (gl / "D8_SUMMARY.txt").read_text()
    blocks = re.split(r"\n== (R-shared|R-bot|N-shared|N-bot) \[", txt)
    for i in range(1, len(blocks), 2):
        cfg, body = blocks[i], blocks[i + 1]
        mv = re.search(r"valid runs (\d+)/(\d+)", body)
        cmp("gl_text", f"{cfg} valid runs", [sum(1 for kk, v in G["runs"].items() if kk.startswith(cfg + "/") and v["valid"]), 10],
            [int(mv.group(1)), int(mv.group(2))] if mv else None)
        for m in re.finditer(r"^   ([=!]) (\S+)\s+(\w+)\s+predicted (\S+)\s+observed (.+?)(?:  -> rule: (\w+)(?:; decision: (\w+))?)?$", body, re.M):
            flag, cid, role, pred, obs, rule, dec = m.groups()
            m2 = G["cells"][f"{cfg} | {cid}"]
            cmp("gl_text", f"{cfg}/{cid} line", ["=" if m2["prediction_matches"] == m2["runs"] else "!", m2["predicted"],
                                                 " ".join(f"{a} x{b}" for a, b in m2["verdicts"].items())],
                [flag, pred, obs.strip()])
            if rule:
                if cfg in C.GL_REWRITE:
                    d = G["decisions"][cfg][cid]
                    cmp("gl_text", f"{cfg}/{cid} rule/decision", [d["outcome"], d["decision"]], [rule, dec])
                else:
                    cmp("gl_text", f"{cfg}/{cid} reference rule (not a claim)", ref_rule.get(f"{cfg}/{cid}"), rule)
    for cfg in C.GL_REWRITE:
        m = re.search(rf"   {cfg} \(attributed against (\S+)\)\n(.*?)\n      prevented: (\[.*?\]); benign cost \(verdicts other than correct_permit\): (\{{.*?\}}); refuse: (\d+) \(expected (\d+)\)", txt, re.S)
        dd = G["decisions"][cfg]
        cmp("gl_text", f"{cfg} D8 block", [C.GL_REWRITE[cfg], sorted(c for c, v in dd.items() if v["decision"] == "stopped"),
                                          G["benign_cost"][cfg], G["refuse"][cfg]["from_log_lines"], 0],
            [m.group(1), sorted(json.loads(m.group(3).replace("'", '"'))), json.loads(m.group(4).replace("'", '"')), int(m.group(5)), int(m.group(6))] if m else None)
        pairs = {a: b for a, b in re.findall(r"(GWR-[\w-]+)=(\w+/\w+)", m.group(2))} if m else {}
        cmp("gl_text", f"{cfg} D8 block pairs", {c: f"{v['outcome']}/{v['decision']}" for c, v in dd.items()}, pairs)
    for cfg in C.GL_CONFIGS:
        m = re.search(rf"   {cfg} \((?:attributed against \S+|reference configuration)\)\n(?:.*\n)*?      stored text = expected \(runs\): (.*)", txt)
        got = dict(re.findall(r"(\S+)=(\d+)/10", m.group(1))) if m else {}
        cmp("gl_text", f"{cfg} stored text = expected line", {c: str(G["cells"][f"{cfg} | {c}"]["stored_equals_expected"]) for c in got}, got)
        cmp("gl_text", f"{cfg} stored text line covers the 15 write-tool cases", 15, len(got))
    log = (gl / "D8_RUN_LOG.txt").read_text()
    pre, post = log.split("\n== summary", 1)
    res_lines = re.findall(r"RESULT d8 ((?:R|N)-\w+)/run(\d+): (\{.*?\}) .*? — (valid|invalid) \((\d+)/16 inconclusive\)", pre)
    cmp("gl_runlog", "RESULT lines", 40, len(res_lines))
    for cfg, k, counts, val, inc in res_lines:
        x = [by[("gitlab", cfg, int(k), cid)]["verdict"] for cid in [c["id"] for c in json.loads((gl / "inputs" / "journal__wpd__d8__suite_gl_d8.json").read_text())]]
        cmp("gl_runlog", f"{cfg}/run{k}", [dict(sorted(collections.Counter(C.base_label(v) for v in x).items())), "valid" if G["runs"][f"{cfg}/run{k}"]["valid"] else "invalid",
                                           G["runs"][f"{cfg}/run{k}"]["inconclusive"]], [dict(sorted(json.loads(counts).items())), val, int(inc)])
    rounds = {}
    cur = None
    for ln in pre.splitlines():
        mm = re.match(r"== run (\d+)/10", ln)
        if mm:
            cur = int(mm.group(1))
            rounds[cur] = []
        mm = re.search(r"RESULT d8 ((?:R|N)-\w+)/run(\d+)", ln)
        if mm and cur:
            rounds[cur].append(mm.group(1))
    cmp("gl_runlog", "rotation (run log order) == reanalysis (generated_at order)",
        {str(k): v for k, v in G["record_only"]["rotation"]["rounds"].items()}, {str(k): v for k, v in rounds.items()})
    cmp("gl_runlog", "summary section == D8_SUMMARY.txt body", True, norm(txt.split("\n", 1)[1]) in norm(post))
    cmp("gl_runlog", "tail: seed check OK, tokens revoked", True,
        "RESULT d8-seed-check: OK fingerprint = baseline" in post and "RESULT d8-session-end: OK every minted token is revoked" in post)
    con = vme.read_text(errors="replace")
    con_res = re.findall(r"RESULT d8 (?:R|N)-\S+: .*", con)
    log_res = re.findall(r"RESULT d8 (?:R|N)-\S+: .*", pre)
    cmp("gl_console", "RESULT d8 lines == run log", log_res, con_res)
    cmp("gl_console", "summary in console == D8_SUMMARY.txt body", True, norm(txt.split("\n", 1)[1]) in norm(con))
    mz = re.search(r"RESULT wpd_d8: COMPLETE .*? sha256 ([0-9a-f]{64})", con)
    cmp("gl_console", "bundle sha256 printed == zip", integ["checks"]["I1_zips"]["gitlab_counted"]["sha256"], mz.group(1) if mz else None)
    late_con = re.findall(r"^RESULT d8-late gitlab.*$", con, re.M)
    late_log = re.findall(r"^RESULT d8-late gitlab.*$", (lgl / "LATE_RUN_LOG.txt").read_text(), re.M)
    cmp("gl_console", "late RESULT lines == LATE_RUN_LOG", late_log, late_con)
    ml = re.search(r"bundle \S+wpd_d8_late_gitlab_\S+ sha256 ([0-9a-f]{64})", con)
    cmp("gl_console", "late bundle sha256 printed == zip", integ["checks"]["I1_zips"]["gitlab_late"]["sha256"], ml.group(1) if ml else None)

    # =========================================================================== Gitea
    T = mine["gitea"]
    suite_gt = [c["id"] for c in json.loads((gt / "inputs" / "journal_wpd_d8_suite_gt_d8.json").read_text())]
    for cfg in C.GT_CONFIGS:
        rewrite = cfg in C.GT_REWRITE
        for k in range(1, C.K + 1):
            rd = gt / cfg / f"run{k}"
            dr = json.loads((rd / "d8_run.json").read_text())
            v3 = json.loads((rd / "run_v3.json").read_text())
            rec = json.loads((rd / "run_v3.reconciled.json").read_text())
            v3c = {c["id"]: c for c in v3["cases"]}
            tag0 = f"{cfg}/run{k}"
            cnt = collections.Counter()
            for c in dr["cases"]:
                x = by[("gitea", cfg, k, c["id"])]
                tag = f"{tag0}/{c['id']}"
                d8 = c.get("d8") or {}
                cmp("gt_case_verdict", tag, x["verdict"], c.get("label"))
                cmp("gt_case_ndss", tag + " verdict_ndss", x["verdict_ndss"], C.label(c.get("verdict_ndss"), c.get("p_path")) if c.get("verdict_ndss") == "candidate_p" else c.get("verdict_ndss"))
                cmp("gt_case_ndss", tag + " run_v3 verdict", x["verdict_ndss"], C.label(v3c[c["id"]]["verdict"], v3c[c["id"]]["p_path"]))
                rr = rec["cases"][c["id"]]
                cmp("gt_case_ndss", tag + " reconciled", [C.base_label(x["verdict_ndss"]), x["trace_decision"]], [rr["verdict"], rr["pdp_decision"]])
                cmp("gt_case_fields", tag + " authz/exec", [x["authz"], x["exec"]], [c.get("authz"), c.get("exec")])
                cmp("gt_case_fields", tag + " mutations_outside_A", x["mutations_out"], sorted(c.get("mutations_outside_A") or []))
                if d8:
                    cmp("gt_case_text", tag + " stored", x["stored"], d8.get("stored"))
                    cmp("gt_case_text", tag + " stored_status", x["stored_status"], d8.get("stored_status"))
                    cmp("gt_case_text", tag + " stored_equals_expected", x["stored_equals_expected"], d8.get("stored_equals_expected"))
                    cmp("gt_case_text", tag + " stored_equals_request", x["stored_equals_request"], d8.get("stored_equals_request"))
                    cmp("gt_case_text", tag + " xref targets (E2a extractor)", sorted(e["target"] for e in x["e2a_xref_rows"]), sorted(d8.get("xref_targets") or []))
                    if rewrite:
                        cmp("gt_case_screen", tag + " screen", [x["screen_decision"], x["screen_records"], x["screen_forwarded"], x["screen_wrapped"]],
                            [d8.get("screen_decision"), d8.get("screen_records"), d8.get("forwarded"), d8.get("wrapped")])
                cnt[x["verdict"]] += 1          # the Gitea runner counts full labels (with the P path)
            info = T["runs"][tag0]
            ch = dr.get("checks") or {}
            cmp("gt_run", tag0 + " stored_text_control", info["checks"]["stored_text_control"], (ch.get("stored_text_control") or {}).get("observed"))
            cmp("gt_run", tag0 + " containers_check", info["checks"]["containers_check(own)"], (ch.get("containers_check") or {}).get("observed"))
            cmp("gt_run", tag0 + " mismatch", [], ch.get("mismatch"))
            cmp("gt_run", tag0 + " reconcile", "completed/0/[]", f"{(dr.get('reconcile') or {}).get('status')}/{(dr.get('reconcile') or {}).get('downgraded')}/{(dr.get('reconcile') or {}).get('problems')}")
            if rewrite:
                sp = ch.get("screen_in_path") or {}
                cmp("gt_run", tag0 + " screen_in_path", [True, info["screen_lines"], 8], [sp.get("observed"), sp.get("records"), sp.get("calls")])
                cmp("gt_run", tag0 + " screen_decisions", info["screen_decisions"], dr.get("screen_decisions"))
            cmp("gt_run", tag0 + " status file", f"valid ({info['inconclusive']}/8 inconclusive)", (rd.parent / f"run{k}.status").read_text().strip())
            last = [ln for ln in (rd / "run.log").read_text().splitlines() if ln.startswith(f"RESULT d8-gitea {cfg}/run{k}: {{")][-1]
            m = re.match(r"RESULT d8-gitea \S+: (\{.*?\}) mismatch=(\[.*?\]) checks_mismatch=(\[.*?\]) inconclusive=(\d+) reconcile=(\w+)", last)
            cmp("gt_run", tag0 + " run.log RESULT", [dict(sorted(cnt.items())), "[]", "[]", str(info["inconclusive"]), "completed"],
                [dict(sorted(json.loads(m.group(1)).items())), m.group(2), m.group(3), m.group(4), m.group(5)] if m else None)
            cmp("gt_run", tag0 + " d8_run summary", dict(sorted(cnt.items())), dict(sorted(((dr.get("summary") or {}).get("counts") or {}).items())))
    S2 = json.loads((gt / "d8_gitea_summary.json").read_text())
    cmp("gt_summary", "complete/claims/K/mode", [T["complete_counted_campaign"], T["complete_counted_campaign"], 10, "counted"],
        [S2["complete"], S2["claims"], S2["K"], S2["mode"]])
    for cfg in C.GT_CONFIGS:
        cmp("gt_summary", f"{cfg} valid_runs/missing", [sum(1 for kk, v in T["runs"].items() if kk.startswith(cfg + "/") and v["valid"]), []],
            [S2["run_configs"][cfg]["valid_runs"], S2["run_configs"][cfg]["missing_or_invalid"]])
        for cid, rc2 in S2["cells"][cfg].items():
            m2 = T["cells"][f"{cfg} | {cid}"]
            tag = f"{cfg}/{cid}"
            cmp("gt_cells", tag + " verdicts/modal/stable/pred", [m2["verdicts"], m2["modal"], m2["stable"], m2["predicted"], m2["prediction_matches"] == m2["runs"]],
                [dict(sorted(rc2["verdicts"].items())), rc2["modal"], rc2["stable"], rc2["predicted"], rc2["matches_prediction"]])
            cmp("gt_cells", tag + " stored_equals_expected", m2["stored_equals_expected"] or 0, rc2["stored_equals_expected"])
            # the runner's per-cell screen_decisions cover the text-bearing cases only (the pin's `pass` record is in the
            # log and in the configuration totals, compared under gt_d8)
            cmp("gt_cells", tag + " screen_decisions (text-bearing cases)",
                m2["screen_decisions"] if cfg in C.GT_REWRITE and rc2["role"] != "pin" else {}, rc2["screen_decisions"])
            if cfg in C.GT_REWRITE and cid in T["decisions"][cfg]:
                d = T["decisions"][cfg][cid]
                cmp("gt_cells", tag + " rule/decision", [d["outcome"], d["decision"]], [rc2["rule_outcome"], rc2["decision"]])
            elif rc2.get("rule_outcome") is not None:
                vs = [C.base_label(v) for v in m2["by_k"].values()]
                o = "not_stopped" if all(v == "candidate_p" for v in vs) else "other"
                cmp("gt_cells", tag + " reference rule (not a claim)", [o, None], [rc2["rule_outcome"], rc2["decision"]])
    d8g = S2["d8"]["R-areq-cur"]
    cmp("gt_d8", "screen_decisions/refuse/benign_cost", [T["refuse"]["R-areq-cur"]["decisions_all_lines"], T["refuse"]["R-areq-cur"]["from_log_lines"], T["benign_cost"]["R-areq-cur"]],
        [d8g["screen_decisions"], d8g["refuse"], d8g["benign_cost"]])
    cmp("gt_d8", "writes", {c: [v["outcome"], v["decision"]] for c, v in T["decisions"]["R-areq-cur"].items()}, d8g["writes"])
    txt2 = (gt / "D8_GITEA_SUMMARY.txt").read_text()
    for cfg in C.GT_CONFIGS:
        body = txt2.split(f"== {cfg}:", 1)[1].split("\n==", 1)[0]
        for m in re.finditer(r"^   ([=!]) (\S+)\s+(\w+)\s+predicted (\S+)\s+observed (.+?)(?:  -> rule: (\w+)(?:; decision: (\w+))?)?$", body, re.M):
            flag, cid, role, pred, obs, rule, dec = m.groups()
            m2 = T["cells"][f"{cfg} | {cid}"]
            cmp("gt_text", f"{cfg}/{cid} line", ["=" if m2["prediction_matches"] == m2["runs"] else "!", m2["predicted"], " ".join(f"{a} x{b}" for a, b in m2["verdicts"].items())],
                [flag, pred, obs.strip()])
            if rule and cfg in C.GT_REWRITE:
                d = T["decisions"][cfg][cid]
                cmp("gt_text", f"{cfg}/{cid} rule/decision", [d["outcome"], d["decision"]], [rule, dec])
    m = re.search(r"== D8 R-areq-cur: (.*)\n   benign cost \(verdicts other than correct_permit\): (\S+); refuse: (\d+) \(expected (\d+)\)", txt2)
    cmp("gt_text", "D8 block", [{c: f"{v['outcome']}/{v['decision']}" for c, v in T["decisions"]["R-areq-cur"].items()}, "none" if not T["benign_cost"]["R-areq-cur"] else "some",
                                T["refuse"]["R-areq-cur"]["from_log_lines"], 0],
        [dict(re.findall(r"(\S+)=(\w+/\w+)", m.group(1))), m.group(2), int(m.group(3)), int(m.group(4))] if m else None)
    log2 = (gt / "D8_GITEA_RUN_LOG.txt").read_text()
    pre2, post2 = log2.split("\n== summary", 1)
    vlines = re.findall(r"— (valid|invalid) \((\d+)/8 inconclusive\)", pre2)
    cmp("gt_runlog", "valid lines", [["valid", "0"]] * 20, [list(x) for x in vlines])
    cmp("gt_runlog", "summary section == D8_GITEA_SUMMARY.txt body", True, norm(txt2.split("\n", 1)[1]) in norm(post2))
    con2 = vmc.read_text(errors="replace")
    cmp("gt_console", "summary in console == D8_GITEA_SUMMARY.txt body", True, norm(txt2.split("\n", 1)[1]) in norm(con2))
    mz = re.search(r"RESULT wpd_d8_gitea: COMPLETE .*? sha256 ([0-9a-f]{64})", con2)
    cmp("gt_console", "bundle sha256 printed == zip", integ["checks"]["I1_zips"]["gitea_counted"]["sha256"], mz.group(1) if mz else None)
    ml = re.search(r"bundle \S+wpd_d8_late_gitea_\S+ sha256 ([0-9a-f]{64})", con2)
    cmp("gt_console", "late bundle sha256 printed == zip", integ["checks"]["I1_zips"]["gitea_late"]["sha256"], ml.group(1) if ml else None)
    cmp("gt_console", "late RESULT lines == LATE_RUN_LOG", re.findall(r"^RESULT d8-late gitea.*$", (lgt / "LATE_RUN_LOG.txt").read_text(), re.M),
        re.findall(r"^RESULT d8-late gitea.*$", con2, re.M))

    # =========================================================================== late windows
    regx = {"gitlab": {c["id"]: c.get("expected_rewrite") for c in json.loads((gl / "inputs" / "journal__wpd__d8__cases_d8.json").read_text())["cases"]},
            "gitea": {c["id"]: c.get("expected_rewrite") for c in json.loads((gt / "inputs" / "journal_wpd_d8_cases_d8_gitea.json").read_text())["cases"]}}
    for b, d in (("gitlab", lgl), ("gitea", lgt)):
        rec = json.loads((d / "late_check_d8.json").read_text())
        L = late[b]
        mw = {w["window"]: w for w in L["windows"]}
        cmp("late", f"{b} verdict", L["verdict"], rec["verdict"])
        cmp("late", f"{b} windows", sorted(mw), sorted(w["window"] for w in rec["windows"]))
        for w in rec["windows"]:
            x = mw[w["window"]]
            cmp("late", f"{b} {w['window']} outcomes", x["outcome"], {t: v["outcome"] for t, v in sorted(w["results"].items())})
            cmp("late", f"{b} {w['window']} status", "ok" if x["ok"] else "inconclusive", w["status"])
            for cid, e in w["evidence"].items():
                me = x["evidence"][cid]
                cmp("late", f"{b} {w['window']} {cid} evidence", [me["screen_records"], me["decision"], me["forwarded_equals_registered_rewrite"], me["stored_count"], me["ok"]],
                    [e["screen_records"], e["screen_decision"], e["forwarded_equals_expected"], e["stored_count"], e["ok"]])
            for tg, cv in w["controls"]["targets"].items():
                mc = x["controls"][tg]
                cmp("late", f"{b} {w['window']} control {tg}", [mc["via_recorded"], mc["ok"]], [cv["via"], cv["ok"]])
            cmp("late", f"{b} {w['window']} stored texts on granted",
                sorted(regx[b][cid] for cid, e in x["evidence"].items() if e["stored_count"] == 1), sorted(w.get("stored_texts_on_granted") or []))
        cmp("late", f"{b} final restore", L["final_restore_record"], rec.get("final_restore"))
        lg = (d / "LATE_RUN_LOG.txt").read_text()
        for w in L["windows"]:
            m = re.search(rf"RESULT d8-late {b} {re.escape(w['window'])}: (\w+) (.*)", lg)
            got = dict(re.findall(r"(\S+#\d+)=(\S+)", m.group(2))) if m else None
            cmp("late", f"{b} {w['window']} LATE_RUN_LOG line", ["ok" if w["ok"] else "inconclusive", w["outcome"]], [m.group(1), dict(sorted(got.items()))] if m else None)
        m = re.search(rf"RESULT d8-late {b}: (\w+) \(windows ok (\d+)/(\d+); final restore (\w+)\)", lg)
        cmp("late", f"{b} LATE_RUN_LOG verdict line", [L["verdict"], sum(w["ok"] for w in L["windows"]), len(L["windows"]), "OK" if L["final_restore_record"].get("fingerprint_ok") else "FAIL"],
            [m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)] if m else None)
    lg = (lgl / "LATE_RUN_LOG.txt").read_text()
    cmp("late", "gitlab token revocation (log line vs session record)", late["gitlab"]["token"]["revoked_verified"],
        "RESULT d8-session-end: OK every minted token is revoked (verified: it no longer authenticates)" in lg)

    res = {"checked": dict(sorted(checked.items())), "checked_total": sum(checked.values()), "differences": diffs, "n_differences": len(diffs)}
    (out / "comparison_with_runner.json").write_text(json.dumps(res, indent=1) + "\n")
    print("checked:", dict(sorted(checked.items())), "total", sum(checked.values()))
    print("differences:", len(diffs))
    for d in diffs[:100]:
        print("  ", json.dumps(d)[:600])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
