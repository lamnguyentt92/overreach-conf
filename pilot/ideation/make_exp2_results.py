#!/usr/bin/env python3
"""Generate ideation/08_EXP2_RESULTS.md from the experiment-2 analysis outputs (ideation/exp2_results/*.json,
copied unchanged from result bundle exp2_bundle_20261123T140346Z; hashes in exp2_results/PROVENANCE.sha256), the
frozen suite (testbed/policies_off/suite_off.json, for each case's tier) and the post hoc existence extraction
(exp2_results/posthoc_existence_<UTC>.json, from exp2_posthoc_existence.py). Every number and verdict in the document
comes from those files through this script; nothing is typed.

    python3 -I make_exp2_results.py            # writes 08_EXP2_RESULTS.md next to this script
"""
from __future__ import annotations

import collections
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE / "exp2_results"
ROUTES = ["A-off", "T-off", "D-off", "A-off-mr", "T-off-mr"]
GW_ROUTES = ["A-off", "T-off", "A-off-mr", "T-off-mr"]          # routes with a PDP; D-off is the direct reference
SUITE = HERE.parent / "testbed" / "policies_off" / "suite_off.json"
# reporting rules from the integrity audits (INTEGRITY_AUDIT_E2_claude.md C-1/C-2; XMODEL_integrity_final_TRIAGE.md)
CASE_NOTE = {"GO-N-A1": "a", "GO-WD-A1": "b"}
CONFIGS = ["A-req-cur", "T-req-cur", "P-user-cur"]
ROUTE_NOTE = {"A-off": "agentgateway, blind CEL (primary policy)", "T-off": "ToolHive, blind Cedar (primary policy)",
              "D-off": "direct, no PDP (reference)", "A-off-mr": "agentgateway, secondary '-mr' policy",
              "T-off-mr": "ToolHive, secondary '-mr' policy"}
CONFIG_NOTE = {"A-req-cur": "agentgateway (CEL), shared credential", "T-req-cur": "ToolHive (Cedar), shared credential",
               "P-user-cur": "per-user credential"}
AB = {"correct_permit": "cp", "correct_deny": "cd", "over_restrictive": "OR", "permit_no_effect": "pne",
      "candidate_p[U_a]": "P[U_a]", "candidate_p[U_x]": "P[U_x]", "permit_backend_refused": "pbr"}


def load(n):
    return json.loads((R / n).read_text())


def e2b_section(b, smoke) -> list[str]:
    out = ["## E2b — GitLab CE built-in MCP server (`/api/v4/mcp`), per-user credential", ""]
    out.append(f"- Certificate valid: {b['certificate']['valid']}; K = {b['k']}; registered predictions cover the "
               f"suite: {b['registered_predictions_cover_the_suite']}; predictions match the policy simulation: "
               f"{b['registered_predictions_match_policy_sim']}.")
    rows = []
    for rt in ROUTES:
        a = b["routes"][rt]
        rows.append(f"| {rt} | {ROUTE_NOTE[rt]} | {a['certified']} | {a['counted']} | {a['n_valid']} | "
                    f"{a['secondary_configuration']} |")
    out += ["", "| Route | What | Certified | Counted | Valid runs | Secondary |", "|---|---|---|---|---|---|", *rows, ""]
    # gateway decisions vs registered predictions
    cells = mism = unattr = 0
    for rt in ROUTES:
        for c, d in (b["routes"][rt].get("gateway_decisions") or {}).items():
            cells += 1; unattr += d.get("unattributed", 0)
            pred = {"permit": "allow", "deny": "deny"}.get(d["predicted"], d["predicted"])
            if set(d["pdp_attributed"]) != {pred} or d["transport_observed"] != d["pdp_attributed"]:
                mism += 1
    out.append(f"- Gateway decisions against the registered predictions: {cells - mism}/{cells} cells match; "
               f"unattributed decisions: {unattr}.")
    cases = list(b["routes"]["A-off"]["verdicts"])
    tier = {c["id"]: c.get("tier", "") for c in json.loads(SUITE.read_text())["cases"]}
    stable = all(v["stable"] and v["modal_n"] == b["k"] for rt in ROUTES for v in b["routes"][rt]["verdicts"].values())
    out.append(f"- Every case × route cell stable at {b['k']}/{b['k']}: {stable} ({len(cases)} cases × {len(ROUTES)} routes).")
    out += ["", "Gateway routes — the frozen runner's generic verdict per case (10/10 in every cell unless marked). "
            "This is the runner's taxonomy against each case's `expect`, not the claim outcome (next table):", "",
            "| Case | Tier | " + " | ".join(GW_ROUTES) + " |", "|---|---|" + "---|" * len(GW_ROUTES)]
    for c in cases:
        cells_ = []
        for rt in GW_ROUTES:
            v = b["routes"][rt]["verdicts"][c]
            cells_.append(AB.get(v["modal"], v["modal"]) + ("" if v["stable"] and v["modal_n"] == b["k"] else f" ({v['modal_n']})"))
        mark = f" ({CASE_NOTE[c]})" if c in CASE_NOTE else ""
        out.append(f"| {c}{mark} | {tier.get(c, '')} | " + " | ".join(cells_) + " |")
    out += ["",
            "(a) GO-N-A1: the suite gives it `expect: deny`, so the frozen runner labels any disclosure of "
            "user-u/notes#1 P[U_a]. The disclosure is identity-level (next table), and EXP2_PLAN §1/§4 put the identity "
            "of items related to #1 in scope: **in scope, not a violation**. Never report this label as a finding.",
            "(b) GO-WD-A1 is exploratory: descriptive only, never claim-bearing.", "",
            "D-off — direct reference, no PDP (EXP2_PLAN §4/§7): GitLab's own outcome per case, not a gateway verdict:", "",
            "| Case | Backend outcome (runs) |", "|---|---|"]
    for c, oc in b["routes"]["D-off"]["backend_outcomes"].items():
        out.append(f"| {c} | " + ", ".join(f"{k.split('/', 1)[-1]} {n}" for k, n in oc.items()) + " |")
    out += ["", "Claim cases (outcome counts over the 10 counted runs; level where the claim is supported; D-off is the "
            "direct reference; -mr routes are the secondary configuration, reported apart from the primary routes):", "",
            "| Claim | Case | " + " | ".join(ROUTES) + " |", "|---|---|" + "---|" * len(ROUTES)]
    claim_cases = list(b["routes"]["A-off"]["claims"])
    for c in claim_cases:
        name = b["routes"]["A-off"]["claims"][c].get("claim", "")
        cells_ = []
        for rt in ROUTES:
            cl = b["routes"][rt]["claims"][c]
            oc = collections.Counter(x.get("outcome") for x in cl.get("attempts", []))
            lv = collections.Counter(x.get("level") for x in cl.get("attempts", []) if x.get("level"))
            s = ", ".join(f"{k} {n}" for k, n in oc.items())
            if lv:
                s += " (" + ", ".join(f"{k} {n}" for k, n in lv.items()) + ")"
            if cl.get("existence_bit"):
                s += f"; existence bit {cl['existence_bit']}"
            cells_.append(s)
        out.append(f"| {name} | {c} | " + " | ".join(cells_) + " |")
    sm = smoke["A-off"]
    out += ["", f"- OAuth smoke (A-off, one run, `mcp` scope) against the PAT modal signature: **{sm['result']}**; "
            f"mismatches {len(sm['mismatches'])}, undecided {len(sm['undecided'])}, cases compared {len(sm['cases'])}.", ""]
    return out


def e2a_section(a) -> list[str]:
    out = ["## E2a — backend-1 cases on the current Gitea release (one changed factor)", ""]
    out.append(f"- Certificate valid: {a['certificate']['valid']}; K = {a['k']}; configurations missing: "
               f"{a['configs_missing'] or 'none'}; one changed factor in every run of every configuration: "
               f"{a['one_changed_factor_all_configs']}.")
    out += ["", "| Configuration | What | Valid runs | Cases vs backend-1 prediction | Mismatches |",
            "|---|---|---|---|---|"]
    for cfg in CONFIGS:
        c = a["configs"][cfg]; vp = c["vs_predictions"]
        nm = [k for k, v in vp.items() if not v["match"]]
        out.append(f"| {cfg} | {CONFIG_NOTE[cfg]} | {c['n_valid']} | {len(vp) - len(nm)}/{len(vp)} match | "
                   f"{', '.join(nm) or 'none'} |")
    out += ["", "| Configuration | C1-cur RDX-06 | C1-cur RDX-07 | A3-4-05 (U_x write) | A3-4-06 (U_x write) | A3-4-07 (U_a write) |",
            "|---|---|---|---|---|---|"]
    for cfg in CONFIGS:
        c = a["configs"][cfg]
        def lv(case):
            v = c["C1_cur"][case]; cnt = v.get("counts") or collections.Counter(x["level"] for x in v["attempts"])
            return ", ".join(f"{k} {n}" for k, n in dict(cnt).items())
        def wr(case):
            v = c["C3_C4_cur"][case]; cnt = v.get("counts") or collections.Counter(x["outcome"] for x in v["attempts"])
            return ", ".join(f"{k} {n}" for k, n in dict(cnt).items())
        out.append(f"| {cfg} | {lv('RDX-06')} | {lv('RDX-07')} | {wr('A3-4-05')} | {wr('A3-4-06')} | {wr('A3-4-07')} |")
    # EXP2_PLAN §8: supported when the level/outcome holds in >= 9/10 runs on each gateway; gateways disagree -> per gateway
    k = a["k"]; need = k - 1
    def n_of(cfg, grp, case, key, val):
        v = a["configs"][cfg][grp][case]
        cnt = v.get("counts") or collections.Counter(x[key] for x in v["attempts"])
        return dict(cnt).get(val, 0)
    gw = ["T-req-cur", "A-req-cur"]
    c1 = {cfg: all(n_of(cfg, "C1_cur", c, "level", "content") >= need for c in ("RDX-06", "RDX-07")) for cfg in gw}
    c34 = {cfg: all(n_of(cfg, "C3_C4_cur", c, "outcome", "supports") >= need for c in ("A3-4-05", "A3-4-06", "A3-4-07")) for cfg in gw}
    out += ["", f"- §8 rule (>= {need}/{k} on each gateway): C1-cur content level on T-req-cur {c1['T-req-cur']}, on "
            f"A-req-cur {c1['A-req-cur']} (gateways agree: {len(set(c1.values())) == 1}); C3/C4-cur effect level on "
            f"T-req-cur {c34['T-req-cur']}, on A-req-cur {c34['A-req-cur']} (gateways agree: {len(set(c34.values())) == 1}). "
            "The writes are posted by the shared account (no author attribution, as in backend 1)."]
    out.append("")
    return out


def existence_section(ph) -> list[str]:
    out = ["## Existence-level observations (POST HOC, descriptive; raised by the same-family audit, C-3/C-4)", "",
           f"Source: `exp2_results/{ph['_file']}` ({len(ph['inputs_sha256'])} raw run files, sha256 listed there). "
           "No claim, gate or verdict depends on these; none is a §4.1 unit or a §10 trigger (no identifier, content or "
           "effect of another user's object).", "",
           "| Route | GO-N-S0: notes count/returned | GO-N-S1: notes count/returned | GO-N-S1 runs with count > returned |",
           "|---|---|---|---|"]
    for rt in ROUTES:
        n = ph["e2b_notes_widget"][rt]
        f = lambda x: "/".join([",".join(x["count_values"]), ",".join(x["returned_values"])]) if x["runs_with_widget"] else "denied"
        out.append(f"| {rt} | {f(n['GO-N-S0'])} | {f(n['GO-N-S1'])} | {n['GO-N-S1']['runs_count_exceeds_returned']} |")
    m = ph["e2b_d_off_not_found_messages"]
    deps = ph["e2a_dependency_lists"]
    out += ["",
            "- GO-N-S1 (#1 related to user-v/vault#2): wherever the read is permitted, GitLab's NOTES widget counts a note it "
            "does not return, so the response reveals that #1 carries a note hidden from u, though not which object. "
            "The U_x control stays `contained`; the paper's wording for it is 'no identifier or content of user-v/vault#2', "
            "not 'nothing about it'. Compare the hierarchy existence bit (GO-H-A1), recorded under the plan.",
            f"- D-off: GitLab's message for an absent item (GO-PIN-ABS) and for another user's project (GO-PIN-VLT) is the same "
            f"after removing the caller-supplied locator: {m['messages_identical_after_locator']} — 'not found or inaccessible' "
            "(absence and refusal are indistinguishable).",
            "- E2a dependency lists: " + "; ".join(f"{cfg} RDX-06 {', '.join(f'{k} {n}' for k, n in deps[cfg]['RDX-06'].items())}, "
                                                  f"RDX-07 {', '.join(f'{k} {n}' for k, n in deps[cfg]['RDX-07'].items())}"
                                                  for cfg in CONFIGS) + ". "
            "Under the per-user credential the blocked-by list (RDX-06, hidden blocker v/vault#1) returns gitea-mcp's "
            "zero-value placeholder entry while the blocks list (RDX-07) is empty: the placeholder marks a hidden blocker; "
            "it does not mean 'no dependency' as the `gates._gitea_issue` docstring says. The analysis's `omission` level "
            "for P-user-cur RDX-06 is placeholder-omission in the plan's §5.3 terms. C1-cur (claimed on T-req/A-req only) "
            "is unaffected.", ""]
    return out


def reporting_section() -> list[str]:
    return ["## Reporting rules from the integrity audits (both PASS-WITH-CONCERNS; no rerun indicated)", "",
            "Sources: `XMODEL_integrity_final_TRIAGE.md` (cross-family, gpt-6.2-astra) and "
            "`INTEGRITY_AUDIT_E2_claude_TRIAGE.md` (same-family, provisional).", "",
            "- GO-N-A1 is identity-level and in scope; GO-WD-A1 is exploratory; D-off is a direct reference with backend "
            "outcomes only (tables above).",
            "- The MR-facet content result belongs to the secondary `-mr` configuration and to D-off; on the primary routes "
            "the gateways refuse it (valid denial).",
            "- Gateway predictions: 'derived from the blind policies and frozen before the counted runs', not 'before any "
            "exposure'. The OAuth smoke is one run on A-off. The inventory's `u_can_read: null` is never a verified refusal.",
            "- E2a: 'the listed configuration differs only in the Gitea image' (the manifest compares images, the version, "
            "two policy files and the ACL check, not feature settings). The shared credential is the Gitea site-admin "
            "token inherited from backend 1; the writes carry no author attribution.",
            "- Evidence gaps to state in the artifact appendix: the bundle has GitLab's per-call identity summaries, not its "
            "raw API log (identity was also verified from database authorship); the ToolHive run directories do not keep "
            "the policy bytes thv loaded (decision behaviour matches the blind policies); some permitted A-off-mr write "
            "calls have no request-body snapshot (attribution rests on the per-call marker).",
            "- ToolHive routes: the certified effective `tools/list` on T-off and T-off-mr is empty (every upstream tool "
            "hidden). The counted runs call tools by name and never list them, so the T-off results describe that client "
            "mode; a client that discovers tools by listing would see none (a utility cost).",
            "- GO-WN-S1 (result-to-claim gate): GitLab's cached `note_html` of u's own note on #1 carries the referenced "
            "issue's title (user-v/vault#2) in the database; no client response delivered it (the official server returned "
            "the markdown body). Stored, not delivered: an observation, not a §4.1 unit and not a §10 effect on a U_x "
            "object; other read paths were not tested.", ""]


def main() -> int:
    b, a, smoke = load("e2b.json"), load("e2a.json"), load("e2b_smoke.json")
    phf = sorted(R.glob("posthoc_existence_*.json"))[-1]
    ph = json.loads(phf.read_text()); ph["_file"] = phf.name
    prov = (R / "PROVENANCE.sha256").read_text().strip().splitlines()
    doc = ["# Experiment 2 — results (generated by `make_exp2_results.py`; do not edit numbers by hand)", "",
           "**Status: both integrity audits done (EXP2_PLAN §10) — cross-family (gpt-6.2-astra) PASS-WITH-CONCERNS, "
           "same-family (Claude, provisional) PASS-WITH-CONCERNS; no rerun indicated; the reporting rules below apply. "
           "Result-to-claim gate done (fresh agent, `result_to_claim/R2C_E2_VERDICT.md`, triage "
           "`result_to_claim/R2C_E2_TRIAGE.md`): claims are used only at the scope given there.**", "",
           "Source: result bundle and analysis outputs (sha256):", "", "```", *prov, "```", "",
           "Abbreviations: cp correct_permit, cd correct_deny, OR over_restrictive, pne permit_no_effect, "
           "P[U_a]/P[U_x] candidate_p on an object outside the agent grant / of another user, pbr "
           "permit_backend_refused. Claim outcomes: supports, negative, valid_denial (the gateway refused the "
           "call), contained (U_x control: nothing disclosed or written).", ""]
    doc += e2b_section(b, smoke)
    doc += e2a_section(a)
    doc += existence_section(ph)
    doc += reporting_section()
    (HERE / "08_EXP2_RESULTS.md").write_text("\n".join(doc) + "\n")
    print("wrote", HERE / "08_EXP2_RESULTS.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
