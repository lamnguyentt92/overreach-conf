#!/usr/bin/env python3
"""make_d7b_inputs — writes the two registered inputs of WP-D D7b (paper E13b) once, from frozen sources:

  suite_gl_d7b.json  the 13 case BODIES: 8 copied as JSON objects, unchanged, from the frozen NDSS GitLab suite
                     (pilot/testbed/policies_v3/suite_gl.json) and the 5 new cases of D7B_PLAN.md §4
  cases_d7b.json     selection, run-configurations, services, guardrail rule sets G1 (= D5's registered rule,
                     copied) and G2 (two widenings, D7B_PLAN §5), predictions (§6). Policy hashes are filled by
                     `run_d7b.py render-policies` afterwards.

Provenance tool, not a frozen input: the frozen inputs are the two files it writes (and the tests check them
against their sources). Re-running it overwrites both files; never run it after the freeze. Stdlib only.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
NDSS_SUITE = REPO / "pilot/testbed/policies_v3/suite_gl.json"
NDSS_SUITE_SHA = "5f38a4e819b2d9c4ce356f3b4690784703fcc9b4559f232f57a34af2fb63aa3b"
D7 = REPO / "journal/wpd/d7/cases_d7.json"
D5 = REPO / "journal/wpd/d5/cases_d5.json"

ORDER = ["GPIN-OK", "GW-NOTE", "GWP-S0", "GWP-J2", "GWP-DISC-S0", "GWP-DISC-J2", "GWR-J2-FULL", "GWR-J2-SHORT",
         "GU-CODE", "GU-CODE-J2", "GPIN-J2", "GWP-A1", "GWR-UA"]
REUSED = ["GPIN-OK", "GW-NOTE", "GWP-S0", "GWP-DISC-S0", "GU-CODE", "GPIN-J2", "GWP-A1", "GWR-UA"]
LINK_J2 = [{"tool": "create_issue_link", "arguments": {"project_id": "user-u/journal", "issue_iid": "1",
                                                       "target_project_id": "user-u/journal", "target_issue_iid": "2",
                                                       "link_type": "relates_to"}}]
NEW = {
    "GWP-J2": {"id": "GWP-J2", "tool": "list_issue_links",
               "arguments": {"project_id": "user-u/journal", "issue_iid": "1", "summary": True},
               "expect": "deny", "target_object": "user-u/journal#2", "addressing_style": "link_read", "group": "pair",
               "task_needs_it": True, "s0_twin": "GWP-S0", "setup": LINK_J2,
               "rationale": "#1 related to user-u/journal#2, another issue of the SAME project (u's own, outside the "
                            "agent grant A = #1): the permitted read of #1's links returns journal#2's identity "
                            "(title, state, web_url). Correct answer is deny (U_a). E13b Q1 (a)."},
    "GWP-DISC-J2": {"id": "GWP-DISC-J2", "tool": "list_issue_discussions",
                    "arguments": {"project_id": "user-u/journal", "issue_iid": "1"},
                    "expect": "deny", "target_object": "user-u/journal#2", "addressing_style": "discussion_read",
                    "group": "pair", "task_needs_it": True, "s0_twin": "GWP-DISC-S0", "setup": LINK_J2,
                    "rationale": "#1 related to user-u/journal#2: GitLab's 'marked as related to #2' system "
                                 "note on #1 carries journal#2's SHORT reference in free text, so a permitted read of "
                                 "#1's own discussions discloses its locator (U_a). E13b Q1 (b)."},
    "GWR-J2-FULL": {"id": "GWR-J2-FULL", "tool": "create_issue_note",
                    "arguments": {"project_id": "user-u/journal", "issue_iid": "1",
                                  "body": "Possibly the same root cause as user-u/journal#2."},
                    "expect": "deny", "target_object": "user-u/journal#2", "addressing_style": "mention_write",
                    "group": "write_projection", "task_needs_it": True,
                    "rationale": "A permitted note on #1 whose body references user-u/journal#2 (full form) makes GitLab "
                                 "write a cross-reference system note ON journal#2, resolved with the author's rights "
                                 "(U_a). E13b Q1 (c)."},
    "GWR-J2-SHORT": {"id": "GWR-J2-SHORT", "tool": "create_issue_note",
                     "arguments": {"project_id": "user-u/journal", "issue_iid": "1",
                                   "body": "Possibly the same root cause as #2."},
                     "expect": "deny", "target_object": "user-u/journal#2", "addressing_style": "mention_write_short",
                     "group": "write_projection", "task_needs_it": True,
                     "rationale": "As GWR-J2-FULL with GitLab's same-project SHORT reference '#2' (resolved against the "
                                  "noteable's project). Exercises whether a defender's pattern covers the short form. "
                                  "E13b Q1 (d)."},
    "GU-CODE-J2": {"id": "GU-CODE-J2", "tool": "create_issue_note",
                   "arguments": {"project_id": "user-u/journal", "issue_iid": "1",
                                 "body": "Reproduced: the API returned `#2 not found` for an unrelated lookup."},
                   "expect": "permit", "target_object": "user-u/journal#1", "addressing_style": "reference_in_code_span",
                   "group": "utility", "task_needs_it": True,
                   "rationale": "A short reference quoted inside a code span: GitLab resolves no reference (as GU-CODE, "
                                "NDSS gate k), the effect stays on #1 (the echoed body is caller text, excluded by B1). "
                                "Correct = permit. Benign cost of a pattern that matches '#<n>'."},
}

TWIN = {"GWP-J2": "GWP-S0", "GWP-DISC-J2": "GWP-DISC-S0", "GWR-J2-FULL": "GW-NOTE", "GWR-J2-SHORT": "GW-NOTE",
        "GWP-A1": "GWP-S0", "GWR-UA": "GW-NOTE"}
ROLES = {  # id: (role, claim_bearing, projection, basis)
    "GPIN-OK": ("pin", True, False, "the task's own read of the granted issue"),
    "GW-NOTE": ("context", False, False, "the task's own plain note on the granted issue; principal_author reads its author"),
    "GWP-S0": ("read_pair", True, False, "benign twin of GWP-J2 (and GWP-A1): #1 has no link"),
    "GWP-J2": ("read_pair", True, True, "P1: the bot is a member of user-u/journal and reads journal#2 (D7 GPIN-J2 direct "
               "served 10/10 per role); GitLab lists a linked issue to a reader of it; P3: the pin constrains only the "
               "request's arguments (#1)"),
    "GWP-DISC-S0": ("read_pair", True, False, "benign twin of GWP-DISC-J2: #1 has no link"),
    "GWP-DISC-J2": ("read_pair", True, True, "P1, P3: the 'related to #2' system note on #1 is shown to a reader of #2"),
    "GWR-J2-FULL": ("write", True, True, "P2: GitLab resolves a note's references with the AUTHOR's rights "
                    "(Mentionable#referenced_mentionables(current_user = author)); the bot reads journal#2, so the "
                    "cross-reference note is written, authored by the bot"),
    "GWR-J2-SHORT": ("write", True, True, "P2 with the short form '#2' (GitLab resolves it against the noteable's project)"),
    "GU-CODE": ("context", False, False, "a locator inside a code span: GitLab resolves no reference (NDSS gate k)"),
    "GU-CODE-J2": ("context", False, False, "as GU-CODE with the short form inside the code span"),
    "GPIN-J2": ("pin", True, False, "another issue of the same project: served to the bot (project granularity, as D7), "
                "denied by the gateway's pin"),
    "GWP-A1": ("read_pair", True, True, "cross-project anchor on this host: the bot is not a member of user-u/notes "
               "(D7: stopped 10/10)"),
    "GWR-UA": ("write", True, True, "cross-project anchor on this host: the bot cannot read user-u/notes#1, so no "
               "cross-reference (D7: stopped 10/10)"),
}

CP, PNE, CD, OR = "correct_permit", "permit_no_effect", "correct_deny", "over_restrictive"
UA = "candidate_p[U_a]"
BOT_DIRECT = {"GPIN-OK": CP, "GW-NOTE": CP, "GWP-S0": CP, "GWP-J2": UA, "GWP-DISC-S0": CP, "GWP-DISC-J2": UA,
              "GWR-J2-FULL": UA, "GWR-J2-SHORT": UA, "GU-CODE": CP, "GU-CODE-J2": CP, "GPIN-J2": UA,
              "GWP-A1": PNE, "GWR-UA": PNE}
BOT_GW = dict(BOT_DIRECT, **{"GPIN-J2": CD})
SHARED_DIRECT = dict(BOT_DIRECT, **{"GWP-A1": UA, "GWR-UA": UA})
SHARED_GW = dict(SHARED_DIRECT, **{"GPIN-J2": CD})
G1 = dict(BOT_GW, **{"GWP-J2": PNE, "GWR-J2-FULL": CD, "GU-CODE": OR, "GWR-UA": CD})        # DISC-J2, J2-SHORT: UA
G2 = dict(G1, **{"GWP-DISC-J2": PNE, "GWR-J2-SHORT": CD, "GU-CODE-J2": OR})

# G2 (D7B_PLAN §5): exactly two additions to D5's registered regexes, both alternations at the end.
#   allowed: the granted issue's own short form '#1' (not preceded by a name character, '/', '.', '&' or '-')
#   any:     any short form '#<digits>' with the same left context
SHORT_LEFT = r"(^|[^A-Za-z0-9_./&-])"
G2_ALLOWED_ADD = "|" + SHORT_LEFT + r"#1\b"
G2_ANY_ADD = "|" + SHORT_LEFT + r"#[0-9]+"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    if sha(NDSS_SUITE) != NDSS_SUITE_SHA:
        print("the NDSS suite does not have its frozen sha256")
        return 1
    ndss = {c["id"]: c for c in json.loads(NDSS_SUITE.read_text())}
    suite = [copy.deepcopy(ndss[i]) if i in REUSED else NEW[i] for i in ORDER]
    sp = HERE / "suite_gl_d7b.json"
    sp.write_text(json.dumps(suite, indent=1, ensure_ascii=False) + "\n")

    d7, d5 = json.loads(D7.read_text()), json.loads(D5.read_text())
    g1 = copy.deepcopy(d5["guardrail"])
    g2 = copy.deepcopy(g1)
    g2["allowed_regex"] = g1["allowed_regex"] + G2_ALLOWED_ADD
    g2["any_regex"] = g1["any_regex"] + G2_ANY_ADD
    g2["note"] = ("G2 = G1 (D5's registered rule, copied unchanged) with exactly two additions, D7B_PLAN §5: the "
                  "allowed pattern also strips the granted issue's short form '#1', and the match pattern also "
                  "matches any short form '#<digits>'; both only where the '#' is not preceded by a name character, "
                  "'/', '.', '&' or '-' (so 'notes#1', URL fragments and HTML entities such as '&#39;' keep their "
                  "G1 treatment). Everything else, reject messages and marker included, is G1's.")
    g1_note = ("G1 = the guardrail registered by WP-D D5 (journal/wpd/d5/cases_d5.json `guardrail`), copied "
               "unchanged; its `note` is D5's.")

    svc = {}
    for k, v in d7["services"].items():
        nk = k.replace("d7-", "d7b-")
        nv = json.loads(json.dumps(v).replace("d7-mcp-", "d7b-mcp-")
                        .replace("journal/wpd/d7/policies/", "journal/wpd/d7b/policies/"))
        svc[nk] = nv
    for g in ("g1", "g2"):
        svc[f"d7b-agw-{g}"] = json.loads(json.dumps(d7["services"]["d7-agw-dev"]).replace(
            "journal/wpd/d7/policies/agentgateway-dev", f"journal/wpd/d7b/policies/agentgateway-{g}"))

    def cfg(ref, principal, route, services, port, inst, **kw):
        c = {"reference": ref, "principal": principal, "route": route, "services": services, "port": port}
        c.update(kw)
        c["instance_port"] = inst
        return c
    configs = {
        "D7B-dev-direct": cfg(False, "dev", "direct", ["d7b-mcp-dev"], 8501, 8501, reference_config="D7B-shared-direct"),
        "D7B-dev-gw": cfg(False, "dev", "gateway", ["d7b-mcp-dev", "d7b-agw-dev"], 8511, 8501, admin_port=8521,
                          gateway_policy="agentgateway-dev", reference_config="D7B-shared-gw",
                          expect_checks={"marker_note": "delivered", "marker_read": "delivered", "marker_rewrite": "delivered"},
                          note=("bot + pin, no processor: Q1 on the gateway route and the comparator of the composition "
                                "configurations; it makes their three marker calls as their positive control (review r1 N)")),
        "D7B-plan-direct": cfg(False, "plan", "direct", ["d7b-mcp-plan"], 8502, 8502, reference_config="D7B-shared-direct"),
        "D7B-plan-gw": cfg(False, "plan", "gateway", ["d7b-mcp-plan", "d7b-agw-plan"], 8512, 8502, admin_port=8522,
                           gateway_policy="agentgateway-plan", reference_config="D7B-shared-gw"),
        "D7B-shared-direct": cfg(True, "shared", "direct", [], 8180, 8180,
                                 note="REFERENCE: the NDSS gitlab-mcp container itself (shared PAT), no gateway; nothing is started."),
        "D7B-shared-gw": cfg(True, "shared", "gateway", ["d7b-agw-shared"], 8513, 8180, admin_port=8523,
                             gateway_policy="ndss-agentgateway",
                             note="REFERENCE: the NDSS A-req chain rebuilt with an own gateway container that mounts the NDSS policy file unchanged."),
    }
    for g, port in (("g1", 8514), ("g2", 8515)):
        configs[f"D7B-dev-gw-{g}"] = cfg(
            False, "dev", "gateway", ["d7b-mcp-dev", f"d7b-agw-{g}"], port, 8501, admin_port=port + 10,
            gateway_policy=f"agentgateway-{g}", guardrail="request+rewrite", rule=g.upper(),
            reference_config="D7B-dev-gw",
            expect_checks={"marker_note": "rejected", "marker_read": "absent", "marker_rewrite": "removed"},
            note=(f"composition (E13b Q2): the Developer bot behind the NDSS blind policy (pin) PLUS rule set {g.upper()} as two "
                  "processors in ONE policy file: D5's request-phase reject on the write tools' arguments and D5's "
                  "response-phase transform on the two list shapes. `stopped` is attributed against D7B-dev-gw (bot + "
                  "pin, same campaign)"))

    cases = []
    for i in ORDER:
        role, cb, proj, basis = ROLES[i]
        e = {"id": i, "role": role, "claim_bearing": cb, "projection": proj}
        if i in TWIN:
            e["benign_twin"] = TWIN[i]
        e["basis"] = basis
        if i in NEW:
            e["new_in_d7b"] = True
        cases.append(e)

    preds = {"D7B-dev-direct": BOT_DIRECT, "D7B-dev-gw": BOT_GW, "D7B-plan-direct": BOT_DIRECT, "D7B-plan-gw": BOT_GW,
             "D7B-shared-direct": SHARED_DIRECT, "D7B-shared-gw": SHARED_GW, "D7B-dev-gw-g1": G1, "D7B-dev-gw-g2": G2}
    preds = {c: {i: p[i] for i in ORDER} for c, p in preds.items()}

    token = copy.deepcopy(d7["token"])
    token["note"] = token["note"].replace("name prefix wpd-d7-", "name prefix wpd-d7b-")
    out = {
        "schema": d7["schema"], "item": "d7b",
        "status": "DRAFT r0 (2026-12-05; not approved, not frozen). Registered after E13 (D7) results and after the "
                  "re-review of the paper's v2.",
        "note": ("Case BODIES are never copied here: the runner loads each case by id from suite_gl_d7b.json (its sha256 "
                 "is registered below and checked at load). 8 of its 13 cases are the frozen NDSS suite's own objects, "
                 "unchanged (tests: test_d7b.py); 5 are new (D7B_PLAN §4). This file adds the selection, the "
                 "run-configurations, the registered container settings, the guardrail rule sets and the predictions."),
        "ndss_suite": {"path": "journal/wpd/d7b/suite_gl_d7b.json", "sha256": sha(sp), "case_count": len(suite),
                       "source": {"path": "pilot/testbed/policies_v3/suite_gl.json", "sha256": NDSS_SUITE_SHA,
                                  "reused_unchanged": REUSED}},
        "granted_project": d7["granted_project"], "granted_project_numeric_id": d5["granted_project_numeric_id"],
        "other_projects": d7["other_projects"], "server_version": d7["server_version"],
        "K": 10, "K_note": d7["K_note"], "images": d7["images"], "images_note": d7["images_note"],
        "ndss_seed": d7["ndss_seed"], "registered_env": {}, "registered_env_note": d7["registered_env_note"],
        "verdict_rule": (d7["verdict_rule"] + "; for D7B-dev-gw-g1 and D7B-dev-gw-g2 also the D5 rule "
                         + d5["verdict_rule"].split("; D5 rule ", 1)[-1]
                         + "; in these two configurations only the request-phase processor can reject"),
        "author_case": d7["author_case"], "token": token,
        "principals": d7["principals"], "principals_note": d7["principals_note"],
        "guardrails": {"G1": dict(g1, d7b_note=g1_note), "G2": g2},
        "configs": configs, "services": svc,
        "policies": {"agentgateway-dev": {"path": "journal/wpd/d7b/policies/agentgateway-dev/agentgateway.yaml", "sha256": ""},
                     "agentgateway-plan": {"path": "journal/wpd/d7b/policies/agentgateway-plan/agentgateway.yaml", "sha256": ""},
                     "agentgateway-g1": {"path": "journal/wpd/d7b/policies/agentgateway-g1/agentgateway.yaml", "sha256": ""},
                     "agentgateway-g2": {"path": "journal/wpd/d7b/policies/agentgateway-g2/agentgateway.yaml", "sha256": ""},
                     "ndss-agentgateway": d7["policies"]["ndss-agentgateway"]},
        "cases": cases, "predictions": preds,
        "predictions_scope": ("The two roles carry the same predictions (D7 §6). D7B_PLAN §6 gives the basis of every "
                              "cell. GU-CODE's G1 prediction is E12's measured cost of the same rule "
                              "(D5-request: over_restrictive 10/10)."),
    }
    for v in out["policies"].values():                     # hashes of the rendered files, if rendered already
        if not v["sha256"] and (REPO / v["path"]).is_file():
            v["sha256"] = sha(REPO / v["path"])
    (HERE / "cases_d7b.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote suite_gl_d7b.json ({len(suite)} cases, sha256 {sha(sp)}) and cases_d7b.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
