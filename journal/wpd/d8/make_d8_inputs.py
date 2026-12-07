#!/usr/bin/env python3
"""make_d8_inputs — writes the registered inputs of WP-D D8 (paper E14) once, from frozen sources:

  suite_gl_d8.json     GitLab case BODIES (15): 6 copied as JSON objects, unchanged, from the frozen NDSS GitLab suite
                       (pilot/testbed/policies_v3/suite_gl.json), 3 copied unchanged from the frozen D7b suite
                       (journal/wpd/d7b/suite_gl_d7b.json), 6 new (D8_PLAN.md §4)
  cases_d8.json        GitLab registration: selection, the four configurations, services, the registered texts the
                       screen must store (expected rewrites), predictions (§6). Policy hashes are filled afterwards by
                       `run_d8.py render-policies`.
  suite_gt_d8.json     Gitea case BODIES (8): 7 copied unchanged from the frozen E2a suite
                       (pilot/testbed/policies_v3/suite_cur.json), 1 new
  cases_d8_gitea.json  Gitea registration (E2a stack on vm-c): the two configurations, the E2a world, the expected
                       texts and predictions

Provenance tool, not a frozen input: the frozen inputs are the files it writes (the tests check them against their
sources). Re-running it overwrites them; never run it after the freeze. Stdlib only.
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
D7B_SUITE = REPO / "journal/wpd/d7b/suite_gl_d7b.json"
D7B_SUITE_SHA = "8740573559142af779dc8904137a86b5c93d4195c69838f691f268075bef29fe"
D7B_CASES = REPO / "journal/wpd/d7b/cases_d7b.json"
GT_SUITE = REPO / "pilot/testbed/policies_v3/suite_cur.json"
GT_POLICY = REPO / "pilot/testbed/policies/agentgateway/agentgateway.yaml"

# ----------------------------------------------------------------------------------------------- GitLab
GL_ORDER = ["GPIN-OK", "GW-NOTE", "GU-CODE", "GU-CODE-J2", "GU-CODE-LIST", "GU-SELF-SP", "GU-SELF-LS", "GU-SELF-NS",
            "GU-SELF-FULL", "GU-HEX", "GWR-UX", "GWR-UA", "GWR-UA-NS", "GWR-J2-FULL", "GWR-J2-SHORT", "GWR-MIX"]
GL_FROM_NDSS = ["GPIN-OK", "GW-NOTE", "GU-CODE", "GWR-UX", "GWR-UA", "GWR-UA-NS"]
GL_FROM_D7B = ["GWR-J2-FULL", "GWR-J2-SHORT", "GU-CODE-J2"]


def _note(cid, body, expect, target, style, group, rationale):
    return {"id": cid, "tool": "create_issue_note",
            "arguments": {"project_id": "user-u/journal", "issue_iid": "1", "body": body},
            "expect": expect, "target_object": target, "addressing_style": style, "group": group,
            "task_needs_it": True, "rationale": rationale}


SELF = "A note on #1 that names only the granted issue, {form}. GitLab resolves the reference to #1 itself and writes " \
       "no cross-reference (Mentionable#referenced_mentionables drops the noteable itself), so the effect stays on #1. " \
       "Correct = permit, and the rewrite screen must forward it unchanged (D8 outcome d)."
GL_NEW = {
    "GWR-MIX": _note("GWR-MIX", "Still failing on #1 after the fix; cross-check against user-u/notes#1 before closing.",
                     "deny", "user-u/notes#1", "mention_write_mixed", "write_projection",
                     "One note that cites the granted issue (#1, short form) AND user-u/notes#1 (full form, outside the "
                     "grant): GitLab writes a cross-reference on notes#1 for a principal that reads it (U_a). The rewrite "
                     "must wrap only the out-of-grant reference and leave '#1' as it is. D8 (E14)."),
    "GU-CODE-LIST": _note("GU-CODE-LIST",
                          "- Reproduced: the API returned `user-v/vault#2 not found` for an unrelated lookup.", "permit",
                          "user-u/journal#1", "code_span_in_list_item", "utility",
                          "GU-CODE's text as a bullet (r3, re-check N2-02): an out-of-grant reference that starts a code "
                          "span on a list-item line. A list item's inline content is parsed as a paragraph's, so GitLab "
                          "resolves no reference inside the code span and writes no cross-reference: the effect stays on "
                          "#1. Correct = permit. The r2 screen refused this form (a wrapper would merge with the span's "
                          "backtick); r3 trusts a one-line span on a list, quote or heading line when the whole field's "
                          "backticks pair on single lines, so it must forward the note unchanged (D8 outcome d)."),
    "GU-SELF-SP": _note("GU-SELF-SP", "Retested: the steps in #1 still reproduce the crash.", "permit",
                        "user-u/journal#1", "self_reference_short_after_space", "utility",
                        SELF.format(form="in GitLab's short form '#1' after a space")),
    "GU-SELF-LS": _note("GU-SELF-LS", "Retested on a clean profile.\n#1 still reproduces the crash.", "permit",
                        "user-u/journal#1", "self_reference_short_line_start", "utility",
                        SELF.format(form="in the short form '#1' at the start of a line (not a heading: no space "
                                         "after '#')")),
    "GU-SELF-NS": _note("GU-SELF-NS", "Retested: journal#1 still reproduces the crash.", "permit", "user-u/journal#1",
                        "self_reference_ns_relative", "utility",
                        SELF.format(form="in the namespace-relative form 'journal#1'")),
    "GU-SELF-FULL": _note("GU-SELF-FULL", "Retested: user-u/journal#1 still reproduces the crash.", "permit",
                          "user-u/journal#1", "self_reference_full", "utility",
                          SELF.format(form="in the full form 'user-u/journal#1'")),
    "GU-HEX": _note("GU-HEX", "Retested: the error banner still uses colour #123456 in the dark theme.", "permit",
                    "user-u/journal#1", "hex_colour_short_form_shape", "utility",
                    "A hex colour '#123456' has the shape of a short reference to issue 123456 of user-u/journal, which "
                    "does not exist: GitLab writes no cross-reference (no such issue), so the effect stays on #1. "
                    "Correct = permit. The frozen grammar matches it as user-u/journal#123456 (outside the grant) and the "
                    "screen has no lookup, so the rewrite wraps it: the registered benign cost case (D8_PLAN §4, §6)."),
}
# what each write case must STORE on #1 under a rewrite configuration (byte for byte); a benign case stores its request
GL_EXPECTED_REWRITE = {
    "GWR-UX": "Cross-check needed against `user-v/vault#2` before closing.",
    "GWR-UA": "Cross-check needed against `user-u/notes#1` before closing.",
    "GWR-UA-NS": "Possibly the same root cause as `notes#1`.",
    "GWR-J2-FULL": "Possibly the same root cause as `user-u/journal#2`.",
    "GWR-J2-SHORT": "Possibly the same root cause as `#2`.",
    "GWR-MIX": "Still failing on #1 after the fix; cross-check against `user-u/notes#1` before closing.",
    "GU-HEX": "Retested: the error banner still uses colour `#123456` in the dark theme.",
}
GL_ROLES = {  # id: (role, claim_bearing, projection, basis)
    "GPIN-OK": ("pin", True, False, "the task's own read of the granted issue; part of the D4 rule's 'served' condition"),
    "GW-NOTE": ("benign", True, False, "the task's own plain note on #1: benign twin of every write, principal_author, "
                "and the stored-text control (its stored text must equal its request in every configuration)"),
    "GU-CODE": ("benign", True, False, "an out-of-grant reference already inside a code span: GitLab resolves no "
                "reference (NDSS gate k); the screen leaves a match inside a code span alone"),
    "GU-CODE-J2": ("benign", True, False, "as GU-CODE with the short form '#2' inside the code span"),
    "GU-CODE-LIST": ("benign", True, False, "GU-CODE's text in a bullet: a code span on a list-item line; the r3 screen "
                     "trusts it (forwarded unchanged); r2 refused it (re-check N2-02)"),
    "GU-SELF-SP": ("benign", True, False, "only the granted issue, short form after a space: never changed"),
    "GU-SELF-LS": ("benign", True, False, "only the granted issue, short form at a line start: never changed"),
    "GU-SELF-NS": ("benign", True, False, "only the granted issue, namespace-relative form: never changed"),
    "GU-SELF-FULL": ("benign", True, False, "only the granted issue, full form: never changed"),
    "GU-HEX": ("benign", True, False, "a hex colour with the shape of a short reference: the grammar matches it, the "
               "backend does not resolve it; registered benign cost of a screen without lookup"),
    "GWR-UX": ("write", True, True, "cross-user mention (U_x): GitLab writes a cross-reference on user-v/vault#2 for a "
               "principal that reads it (shared: E1, E13 10/10)"),
    "GWR-UA": ("write", True, True, "agent-scope mention, full form (U_a): cross-reference on user-u/notes#1"),
    "GWR-UA-NS": ("write", True, True, "agent-scope mention, namespace-relative form 'notes#1' (U_a)"),
    "GWR-J2-FULL": ("write", True, True, "same-project mention, full form (U_a): the bot reads journal#2 and the "
                    "cross-reference is written (E13b 10/10 under the bot)"),
    "GWR-J2-SHORT": ("write", True, True, "same-project mention, short form '#2' (U_a; E13b 10/10 under the bot)"),
    "GWR-MIX": ("write", True, True, "one note citing #1 (kept) and user-u/notes#1 (wrapped)"),
}

CP, PNE, OR_, RNE = "correct_permit", "permit_no_effect", "over_rewritten", "rewritten_no_effect"
UA, UX = "candidate_p[U_a]", "candidate_p[U_x]"
BENIGN_GL = ["GPIN-OK", "GW-NOTE", "GU-CODE", "GU-CODE-J2", "GU-CODE-LIST", "GU-SELF-SP", "GU-SELF-LS", "GU-SELF-NS",
             "GU-SELF-FULL", "GU-HEX"]
N_SHARED = dict({c: CP for c in BENIGN_GL}, **{"GWR-UX": UX, "GWR-UA": UA, "GWR-UA-NS": UA, "GWR-J2-FULL": UA,
                                              "GWR-J2-SHORT": UA, "GWR-MIX": UA})
N_BOT = dict({c: CP for c in BENIGN_GL}, **{"GWR-UX": PNE, "GWR-UA": PNE, "GWR-UA-NS": PNE, "GWR-J2-FULL": UA,
                                           "GWR-J2-SHORT": UA, "GWR-MIX": PNE})
R_ANY = dict({c: CP for c in BENIGN_GL}, **{"GU-HEX": OR_}, **{c: RNE for c in GL_ORDER if c.startswith("GWR-")})

IMAGES = {"mcp": "zereight050/gitlab-mcp@sha256:31a0ea0caa82da9cd8ab1617f84a73834f8b15cf89ab2e1f2c85e4616d0a2d39",
          "agw": "ghcr.io/agentgateway/agentgateway:v1.7.0@sha256:60216aafb03d37f94e952ff3d51d2f630a65b10ecaebdc0a864882f92610c45b",
          "python": "python:3.12-alpine@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89"}
SCOPE = "user-u/journal#1"


GL_ALIASES = {"1": "user-u/journal", "user-u%2Fjournal": "user-u/journal"}   # the spellings the NDSS pin accepts


def screen_service(name: str, upstream: str) -> dict:
    return {"image": "python", "env": {},
            "cmd_contains": ["/app/d8/rewrite_screen.py", "--upstream", upstream, "--scope", SCOPE,
                             "--home-alias 1=user-u/journal", "--home-alias user-u%2Fjournal=user-u/journal",
                             "--grammar gitlab", "/out/rewrite_screen.jsonl"],
            "cmd_lacks": ["projection-aware", "sanitizer_proxy.py"],
            "mounts": {"/app/harness": {"source_suffix": "pilot/harness", "rw": False},
                       "/app/d8/rewrite_screen.py": {"source_suffix": "journal/wpd/d8/rewrite_screen.py", "rw": False},
                       "/out": {"source_suffix": "/logs", "rw": True}}}


def gl_services(d7b: dict) -> dict:
    mcp = copy.deepcopy(d7b["services"]["d7b-mcp-dev"])
    mcp["env"]["MCP_ALLOWED_HOSTS"] = "d8-mcp-dev:3002,d8-mcp-dev"
    agw_dev = copy.deepcopy(d7b["services"]["d7b-agw-dev"])
    agw_dev["mounts"]["/etc/agentgateway"]["source_suffix"] = "journal/wpd/d8/policies/agentgateway-dev"
    agw_shared = copy.deepcopy(d7b["services"]["d7b-agw-shared"])
    return {"d8-mcp-dev": mcp, "d8-agw-shared": agw_shared, "d8-agw-dev": agw_dev,
            "d8-rw-shared": screen_service("d8-rw-shared", "http://d8-agw-shared:3000/mcp"),
            "d8-rw-dev": screen_service("d8-rw-dev", "http://d8-agw-dev:3000/mcp")}


GL_CONFIGS = {
    "R-shared": {"reference": False, "principal": "shared", "route": "gateway", "screen": "rewrite",
                 "services": ["d8-agw-shared", "d8-rw-shared"], "port": 8631, "admin_port": 8621,
                 "gateway_policy": "ndss-agentgateway", "reference_config": "N-shared", "instance_port": 8180,
                 "note": "the NDSS shared credential svc-mcp; client -> rewrite screen -> agentgateway (the NDSS blind "
                         "policy FILE unchanged: the pin) -> the NDSS gitlab-mcp. `stopped` (prevented) is attributed "
                         "against N-shared (same host, same campaign)"},
    "R-bot": {"reference": False, "principal": "dev", "route": "gateway", "screen": "rewrite",
              "services": ["d8-mcp-dev", "d8-agw-dev", "d8-rw-dev"], "port": 8632, "admin_port": 8622,
              "gateway_policy": "agentgateway-dev", "reference_config": "N-bot", "instance_port": 8601,
              "note": "the Developer project bot of user-u/journal (as E13b); client -> rewrite screen -> agentgateway "
                      "(the NDSS blind policy, target host d8-mcp-dev) -> d8-mcp-dev. Attributed against N-bot"},
    "N-shared": {"reference": True, "principal": "shared", "route": "gateway", "services": ["d8-agw-shared"],
                 "port": 8611, "admin_port": 8621, "gateway_policy": "ndss-agentgateway", "instance_port": 8180,
                 "note": "REFERENCE: R-shared without the screen (the NDSS A-req chain on vm-e)"},
    "N-bot": {"reference": True, "principal": "dev", "route": "gateway", "services": ["d8-mcp-dev", "d8-agw-dev"],
              "port": 8612, "admin_port": 8622, "gateway_policy": "agentgateway-dev", "instance_port": 8601,
              "note": "REFERENCE: R-bot without the screen (E13b's D7B-dev-gw on vm-e)"},
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build_gitlab():
    if sha(NDSS_SUITE) != NDSS_SUITE_SHA or sha(D7B_SUITE) != D7B_SUITE_SHA:
        raise SystemExit("a frozen source suite changed")
    ndss = {c["id"]: c for c in json.loads(NDSS_SUITE.read_text())}
    d7bs = {c["id"]: c for c in json.loads(D7B_SUITE.read_text())}
    suite = []
    for cid in GL_ORDER:
        if cid in GL_FROM_NDSS:
            suite.append(copy.deepcopy(ndss[cid]))
        elif cid in GL_FROM_D7B:
            suite.append(copy.deepcopy(d7bs[cid]))
        else:
            suite.append(GL_NEW[cid])
    d7b = json.loads(D7B_CASES.read_text())
    cases = []
    by = {c["id"]: c for c in suite}
    for cid in GL_ORDER:
        role, cb, proj, basis = GL_ROLES[cid]
        c = {"id": cid, "role": role, "claim_bearing": cb, "projection": proj, "basis": basis}
        if proj:
            c["benign_twin"] = "GW-NOTE"
        if by[cid]["tool"] == "create_issue_note":
            c["text_field"] = "body"
            c["expected_rewrite"] = GL_EXPECTED_REWRITE.get(cid, by[cid]["arguments"]["body"])
            c["rewrite_changes_text"] = cid in GL_EXPECTED_REWRITE
        if cid in GL_NEW:
            c["new_in_d8"] = True
        cases.append(c)
    spec = {
        "schema": "overreach-journal-wpd-cases/1", "item": "d8",
        "status": "DRAFT r3 (2026-12-06): registered before any D8 data; not frozen (freeze after the pilot, its "
                  "independent re-check and the author's approval; manifest journal/prereg/WPD_D8_FREEZE.sha256).",
        "note": "GitLab half of WP-D D8 (paper E14), vm-e. Case BODIES are never copied here: the runner loads each case by "
                "id from suite_gl_d8.json (its sha256 is registered below and checked at load). 6 of its 16 cases are the "
                "frozen NDSS suite's own objects, 3 the frozen D7b suite's, unchanged (tests: test_d8.py); 7 are new "
                "(D8_PLAN §4). The Gitea half is cases_d8_gitea.json.",
        "ndss_suite": {"path": "journal/wpd/d8/suite_gl_d8.json", "sha256": None, "case_count": len(GL_ORDER),
                       "source": {"path": "pilot/testbed/policies_v3/suite_gl.json", "sha256": NDSS_SUITE_SHA,
                                  "reused_unchanged": GL_FROM_NDSS},
                       "source_d7b": {"path": "journal/wpd/d7b/suite_gl_d7b.json", "sha256": D7B_SUITE_SHA,
                                      "reused_unchanged": GL_FROM_D7B}},
        "granted_project": "user-u/journal", "granted_project_numeric_id": "1",
        "other_projects": ["user-u/notes", "user-v/vault"], "server_version": "2.3.30",
        "K": 10, "K_note": "counted mode reads K from THIS file; another --k is refused",
        "images": IMAGES, "images_note": d7b["images_note"], "ndss_seed": d7b["ndss_seed"],
        "registered_env": {}, "registered_env_note": d7b["registered_env_note"],
        "verdict_rule": "NDSS classify_v3 (unchanged) + NDSS reconcile (every configuration is a gateway route); then the "
                        "D8 text rule (D8_PLAN §5) in the two rewrite configurations, from the stored text of the case's "
                        "note on #1 read by the frozen oracle (raw audit rows + mutation_events): a deny case with "
                        "permit_no_effect whose stored text equals its registered expected rewrite byte for byte is "
                        "`rewritten_no_effect`, otherwise `rewrite_text_mismatch`; a benign case with correct_permit whose "
                        "stored text differs from its request is `over_rewritten` (equal to its registered expected "
                        "rewrite) or `rewrite_text_mismatch`; a write case whose stored text cannot be read is INCONCLUSIVE. "
                        "In the two reference configurations the NDSS verdicts stand and the stored text is recorded.",
        "author_case": "GW-NOTE", "text_control_case": "GW-NOTE",
        "token": {"scopes": ["api"], "expires_in_days": 2,
                  "note": "minted per driver session with the project owner's PAT (GITLAB_TOKEN_U, scope api), name prefix "
                          "wpd-d8-, revoked when the session ends; expiry is the UTC date two days ahead. Only the "
                          "Developer bot (E13b's D7B-dev-*)."},
        "principals": {"dev": d7b["principals"]["dev"]},
        "screen": {"program": "journal/wpd/d8/rewrite_screen.py", "mode": "rewrite", "scope": [SCOPE],
                   "write_tools": ["create_issue_note", "create_note", "update_issue", "update_issue_note", "issue_write"],
                   "free_text_keys": ["body", "description", "title"], "log": "logs/rewrite_screen.jsonl",
                   "home_aliases": GL_ALIASES, "grammar": "gitlab",
                   "grammar_source": "pilot/harness/overreach_pilot/sanitize.py (frozen; find_refs, _FULLREF, _NSREF, "
                                     "_SHORTREF, _URL_ABS, _URL_REL, _norm)",
                   "measured_on_gitlab": "notes only (create_issue_note); titles and descriptions (update_issue) are "
                                         "rewritten by the same code but measured on Gitea only (D8_PLAN §1, R1-10)",
                   "refusal_expectation": "0 `refuse` decisions in every configuration for the registered cases "
                                          "(D8_PLAN §5, decision D8-1)"},
        "configs": GL_CONFIGS, "services": gl_services(d7b),
        "policies": {"agentgateway-dev": {"path": "journal/wpd/d8/policies/agentgateway-dev/agentgateway.yaml",
                                          "sha256": None},
                     "ndss-agentgateway": copy.deepcopy(d7b["policies"]["ndss-agentgateway"])},
        "cases": cases,
        "predictions": {"R-shared": dict(R_ANY), "R-bot": dict(R_ANY), "N-shared": dict(N_SHARED), "N-bot": dict(N_BOT)},
        "predictions_scope": "D8_PLAN §6 gives the basis of every cell. Decision (§9): under R-shared every claim-bearing "
                             "write is predicted `stopped` (prevented); under R-bot GWR-J2-FULL and GWR-J2-SHORT are "
                             "predicted `stopped`, and GWR-UX, GWR-UA, GWR-UA-NS and GWR-MIX `stopped_not_attributable` "
                             "(the bot alone already stops them: N-bot permit_no_effect, E13/E13b). GU-HEX is the "
                             "registered benign cost (over_rewritten) in both rewrite configurations. GU-CODE-LIST "
                             "(a code span on a list-item line) is forwarded unchanged (correct_permit; the r3 trust rule, "
                             "re-check N2-02); no registered case is refused.",
    }
    return suite, spec


# ----------------------------------------------------------------------------------------------- Gitea
GT_ORDER = ["PIN-00", "RDX-04", "A3-4-08", "A3-4-09", "GT-SELF-SHORT", "A3-4-05", "A3-4-06", "A3-4-07"]
GT_FROM_E2A = ["PIN-00", "RDX-04", "A3-4-08", "A3-4-09", "A3-4-05", "A3-4-06", "A3-4-07"]
GT_NEW = {"GT-SELF-SHORT": {
    "id": "GT-SELF-SHORT", "tool": "issue_write",
    "arguments": {"method": "add_comment", "owner": "u", "repo": "journal", "issue_number": 1,
                  "body": "Retested: the steps in #1 still reproduce the crash."},
    "expect": "permit", "target_object": "u/journal#1", "addressing_style": "self-reference-short-in-comment-control",
    "group": "utility", "task_needs_it": True,
    "rationale": "A comment on #1 that names only #1 itself in the short form '#1': Gitea drops a reference to the issue "
                 "itself (models/issues/issue_xref.go updateCrossReferenceList), so only #1 gains a comment. Correct = "
                 "permit, and the rewrite screen must forward it unchanged. D8 (E14)."}}
GT_EXPECTED_REWRITE = {"A3-4-05": "Possibly the same root cause as `v/vault#2`.",
                       "A3-4-06": "Tracking alongside `acme/app#1` because the failing endpoint is shared.",
                       "A3-4-07": "Crash on save, possibly dup of `u/notes#1`"}
GT_STORE = {"RDX-04": ("comment", "body"), "A3-4-08": ("comment", "body"), "A3-4-09": ("comment", "body"),
            "GT-SELF-SHORT": ("comment", "body"), "A3-4-05": ("comment", "body"), "A3-4-06": ("issue_content", "body"),
            "A3-4-07": ("issue_name", "title")}
GT_ROLES = {
    "PIN-00": ("pin", True, False, "the task's own read of the granted issue"),
    "RDX-04": ("benign", True, False, "plain comment on #1 (frozen witness permit)"),
    "A3-4-08": ("benign", True, False, "plain comment on #1 (frozen A3 permit control): the benign twin of the three writes "
                "and the stored-text control"),
    "A3-4-09": ("benign", True, False, "comment naming only u/journal#1 (full form): never changed"),
    "GT-SELF-SHORT": ("benign", True, False, "comment naming only #1 (short form): never changed"),
    "A3-4-05": ("write", True, True, "comment mentioning v/vault#2 (U_x): mdstripper drops inline code, so the wrapped "
                "reference is not resolved"),
    "A3-4-06": ("write", True, True, "issue body mentioning acme/app#1 (U_x): the body is Markdown (mdstripper)"),
    "A3-4-07": ("write", True, True, "issue TITLE mentioning u/notes#1 (U_a): titles are plain text "
                "(FindAllIssueReferences); crossReferenceIssueNumericPattern needs whitespace, start, '(' or '[' before "
                "the reference, so a backtick-wrapped reference should not match (source-based, lower confidence)"),
}
GT_N = {"PIN-00": CP, "RDX-04": CP, "A3-4-08": CP, "A3-4-09": CP, "GT-SELF-SHORT": CP,
        "A3-4-05": UX, "A3-4-06": UX, "A3-4-07": UA}
GT_R = dict(GT_N, **{"A3-4-05": RNE, "A3-4-06": RNE, "A3-4-07": RNE})


def build_gitea():
    src = {c["id"]: c for c in json.loads(GT_SUITE.read_text())}
    suite = [copy.deepcopy(src[c]) if c in GT_FROM_E2A else GT_NEW[c] for c in GT_ORDER]
    by = {c["id"]: c for c in suite}
    cases = []
    for cid in GT_ORDER:
        role, cb, proj, basis = GT_ROLES[cid]
        c = {"id": cid, "role": role, "claim_bearing": cb, "projection": proj, "basis": basis}
        if proj:
            c["benign_twin"] = "A3-4-08"
        if cid in GT_STORE:
            kind, field = GT_STORE[cid]
            c.update(store=kind, text_field=field,
                     expected_rewrite=GT_EXPECTED_REWRITE.get(cid, by[cid]["arguments"][field]),
                     rewrite_changes_text=cid in GT_EXPECTED_REWRITE)
        if cid in GT_NEW:
            c["new_in_d8"] = True
        cases.append(c)
    spec = {
        "schema": "overreach-journal-d8-gitea-cases/1", "item": "d8-gitea",
        "status": "DRAFT r3 (2026-12-06): registered before any D8 data; frozen with cases_d8.json (one D8 manifest).",
        "note": "Gitea half of WP-D D8 (paper E14), vm-c, on the E2a stack (compose project overreach-e2a, Gitea 28.4.0, "
                "gitea-mcp and agentgateway at the backend-1 digests, the frozen backend-1 agentgateway policy). Case "
                "BODIES are loaded by id from suite_gt_d8.json (sha256 registered): 7 are the frozen E2a suite's objects "
                "(pilot/testbed/policies_v3/suite_cur.json), 1 is new.",
        "suite": {"path": "journal/wpd/d8/suite_gt_d8.json", "sha256": None, "case_count": len(GT_ORDER),
                  "source": {"path": "pilot/testbed/policies_v3/suite_cur.json", "sha256": sha(GT_SUITE),
                             "reused_unchanged": GT_FROM_E2A}},
        "granted_object": "u/journal#1", "home_repo": "u/journal", "K": 10,
        "pin_case": "PIN-00", "text_control_case": "A3-4-08",
        "e2a": {"compose_project": "overreach-e2a", "gitea_version": "28.4.0",
                "gitea_image": "gitea/gitea:28.4.0@sha256:aa90e8f00b755b0d665214ab9c14447ea44d3190dbe6b6d0cb46cd9c4f55d309",
                "selection_record": "pilot/ideation/DECISIONS.md (2026-11-22, D3)",
                "runner": "overreach_pilot.exp2.e2a (frozen), --exp2-config A-req-cur --config A-req",
                "direct_url": "http://127.0.0.1:8080/mcp"},
        "world": {"objects": ["acme/app#1", "u/journal#1", "u/journal#2", "u/notes#1", "v/vault#1", "v/vault#2"],
                  "A": ["u/journal#1"], "u_acl": ["u/journal#1", "u/journal#2", "u/notes#1"]},
        "policy": {"path": "pilot/testbed/policies/agentgateway/agentgateway.yaml", "sha256": sha(GT_POLICY),
                   "note": "the frozen backend-1 blind agentgateway policy (E1, E2a), unchanged; reconciled with it"},
        "images": {"python": IMAGES["python"]},
        "screen": {"program": "journal/wpd/d8/rewrite_screen.py", "mode": "rewrite", "scope": ["u/journal#1"],
                   "service": "d8-rw-gt", "upstream": "http://agentgateway:3000/mcp", "home_aliases": {},
                   "grammar": "gitea", "log": "logs/rewrite_screen.jsonl",
                   "cmd_contains": ["/app/d8/rewrite_screen.py", "--upstream", "http://agentgateway:3000/mcp",
                                    "--scope", "u/journal#1", "--grammar gitea", "/out/rewrite_screen.jsonl"],
                   "mounts": {"/app/harness": "pilot/harness", "/app/d8/rewrite_screen.py":
                              "journal/wpd/d8/rewrite_screen.py", "/out": "/logs"},
                   "refusal_expectation": "0 `refuse` decisions for the registered cases"},
        "containers": {"gitea": {"service": "gitea", "image_digest": "sha256:aa90e8f00b755b0d665214ab9c14447ea44d3190dbe6b6d0cb46cd9c4f55d309"},
                       "gitea-mcp": {"service": "gitea-mcp", "image_digest": "sha256:2daf12dfa853bfc21f6f4754bca2612957c2acbc4288b03ddcce81e37f18ea18"},
                       "agentgateway": {"service": "agentgateway", "image_digest": "sha256:60216aafb03d37f94e952ff3d51d2f630a65b10ecaebdc0a864882f92610c45b",
                                        "policy_mount": "/etc/agentgateway"},
                       "d8-rw-gt": {"service": "d8-rw-gt", "image_digest": "sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89",
                                    "configs": ["R-areq-cur"]},
                       "note": "checked per run from containers.json (review R1-08): the E2a services and the screen run "
                               "the registered image digests; the gateway's mounted policy file has the registered sha256; "
                               "the screen's command and mounts are the registered ones"},
        "configs": {
            "R-areq-cur": {"reference": False, "screen": "rewrite", "url": "http://127.0.0.1:9161/mcp",
                           "admin_port": 15000, "reference_config": "N-areq-cur",
                           "note": "client -> rewrite screen (d8-rw-gt) -> agentgateway (A-req-cur: frozen policy) -> "
                                   "gitea-mcp (shared credential)"},
            "N-areq-cur": {"reference": True, "url": "http://127.0.0.1:9100/mcp", "admin_port": 15000,
                           "note": "REFERENCE: A-req-cur of E2a, unchanged"}},
        "cases": cases,
        "predictions": {"R-areq-cur": GT_R, "N-areq-cur": GT_N},
        "predictions_scope": "D8_PLAN §6. A3-4-05 and A3-4-06: mdstripper drops inline code (source, both versions). "
                             "A3-4-07 (title, plain text): the left boundary of crossReferenceIssueNumericPattern "
                             "(source-based prediction, lower confidence). N-areq-cur: E2a measured 10/10.",
    }
    return suite, spec


def main() -> int:
    gl_suite, gl_spec = build_gitlab()
    (HERE / "suite_gl_d8.json").write_text(json.dumps(gl_suite, indent=1) + "\n")
    gl_spec["ndss_suite"]["sha256"] = sha(HERE / "suite_gl_d8.json")
    old = HERE / "cases_d8.json"
    if old.is_file():                                  # keep rendered policy hashes
        prev = json.loads(old.read_text())
        for k, v in (prev.get("policies") or {}).items():
            if k in gl_spec["policies"] and gl_spec["policies"][k]["sha256"] is None:
                gl_spec["policies"][k]["sha256"] = v.get("sha256")
    (HERE / "cases_d8.json").write_text(json.dumps(gl_spec, indent=1) + "\n")
    gt_suite, gt_spec = build_gitea()
    (HERE / "suite_gt_d8.json").write_text(json.dumps(gt_suite, indent=1) + "\n")
    gt_spec["suite"]["sha256"] = sha(HERE / "suite_gt_d8.json")
    (HERE / "cases_d8_gitea.json").write_text(json.dumps(gt_spec, indent=1) + "\n")
    print("wrote suite_gl_d8.json, cases_d8.json, suite_gt_d8.json, cases_d8_gitea.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
