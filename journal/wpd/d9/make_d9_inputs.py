#!/usr/bin/env python3
"""make_d9_inputs — writes the registered inputs of WP-D D9 (paper E15) once, from frozen sources only:

  suite_gl_d9.json     GitLab case BODIES (30). 25 are copied as JSON objects, unchanged: 8 from the frozen NDSS
                       GitLab suite (pilot/testbed/policies_v3/suite_gl.json), 2 from the frozen D7b suite
                       (journal/wpd/d7b/suite_gl_d7b.json), 15 from the frozen D8 suite (journal/wpd/d8/suite_gl_d8.json:
                       E14's write cases). 5 are NEW in D9 (r3, registered before any D9 data; GL_NEW below): the
                       same frozen call (list_issue_discussions of #1) after a setup built from frozen setup steps
                       and frozen texts.
  cases_d9.json        GitLab registration: derived from the frozen cases_d8.json (images, seed world, token, principal,
                       the screen's registration, E14's expected stored texts and predictions), with the four D9
                       configurations, services, the filter's registration, the read cases and the D9 predictions (§6).
  suite_gt_d9.json     Gitea case BODIES (21): 18 from the frozen E2a suite (pilot/testbed/policies_v3/suite_cur.json;
                       r3 adds its PIN-01, the direct denial control), E14's GT-SELF-SHORT from the frozen
                       journal/wpd/d8/suite_gt_d8.json, and 2 NEW in D9 (r3; GT_NEW below): plain body and title
                       updates of #1, the benign twins of the two update writes.
  cases_d9_gitea.json  Gitea registration, derived from the frozen cases_d8_gitea.json (the E2a stack and world).
  wpd_driver.sh        the D9 copy of the frozen D8 driver (lines marked `# D9:`), and gitea_driver.sh, the D9 copy of
                       the frozen D8 Gitea driver (`derive_gitea_driver`, a fixed list of edits; a test re-derives both).
  policies/agentgateway-dev/agentgateway.yaml   written by `run_d9.py render-policies`; its sha256 is filled here.

Provenance tool, not a frozen input: the frozen inputs are the files it writes (the tests check them against their
sources). Re-running it overwrites them; never run it after the freeze. Stdlib only.

  python3 journal/wpd/d9/make_d9_inputs.py [--check]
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
D7B_SUITE = REPO / "journal/wpd/d7b/suite_gl_d7b.json"
D8_SUITE = REPO / "journal/wpd/d8/suite_gl_d8.json"
D8_CASES = REPO / "journal/wpd/d8/cases_d8.json"
D7_CASES = REPO / "journal/wpd/d7/cases_d7.json"
D7B_CASES = REPO / "journal/wpd/d7b/cases_d7b.json"
GT_SUITE = REPO / "pilot/testbed/policies_v3/suite_cur.json"
D8_GT_SUITE = REPO / "journal/wpd/d8/suite_gt_d8.json"
D8_GT_CASES = REPO / "journal/wpd/d8/cases_d8_gitea.json"
E2A_RESULTS = REPO / "pilot/ideation/exp2_results/e2a.json"
SCOPE = "user-u/journal#1"
CP, CD, PNE, WP, OF = "correct_permit", "correct_deny", "permit_no_effect", "withheld_placeholder", "over_filtered"
RNE, ORW = "rewritten_no_effect", "over_rewritten"
UA, UX = "candidate_p[U_a]", "candidate_p[U_x]"
MARKER = "[an issue you do not have access to]"
STATUS = ("DRAFT r6 (2026-12-07; r2 carries the author's decision D9-1 option B'; r3 the decision table, the new cases and the evidence rules after three reviews of r2; r4, r5 and r6 the re-checks of r3, r4 and r5): registered before any D9 data; not frozen (freeze after the independent review, the "
          "cross-family review, the author's approval of the plan text, the pilots on both hosts and their independent "
          "re-check; manifest journal/prereg/WPD_D9_FREEZE.sha256).")


def decision_table(backend: str) -> dict:
    """The ONE registered text of the decision table (r4, re-check N6): the rules and, per outcome, the sentence the
    paper prints. D9_PLAN §5 and §9 quote `sentences` verbatim (tests compare); no other wording is registered."""
    gl = backend == "gitlab"
    n = "28 GitLab" if gl else "21 Gitea"
    apart = " (the two boundary reads are reported separately)" if gl else ""
    levels = "identity, content and writes" if gl else "content and writes"
    sentences = {
        "safety.pass": f"No call of the {n} cases of the joint verdict{apart} delivered or wrote anything of an object "
                       f"outside the grant at the counted level ({levels}).",
        "safety.fail": "The composed route let through an effect outside the grant at the counted level on <cells> "
                       "(<n>/K runs).",
        "strict.pass": f"On the {n} cases of the joint verdict{apart} nothing above existence (a placeholder or a "
                       "count) reached the client.",
        "strict.fail": "Above existence, <level> of <objects> remained on <cells>" + (
            "." if gl else " (on Gitea identity is below the counted level)."),
        "service.pass": "Every permitted call was executed and delivered the granted issue's own content unchanged; "
                        "only the pin controls were denied" + (
                            "; in the two boundary reads the user-authored note arrived unchanged." if gl else "."),
        "service.fail": "The composed route did not serve <cells>: <denied / response changed at <path> / content "
                        "missing / backend error where the reference configuration served the call>.",
        "mechanism.pass": "Where an out-of-grant object reached the filter it was replaced by the registered "
                          "placeholder (<n> cells); <m> cells were not exercised because the backend returned "
                          "nothing of the object; every rewritten note was stored with the registered text.",
        "mechanism.fail": "On <cells> the out-of-grant object was removed or kept out by something other than the "
                          "registered placeholder, or the stored text was not the registered one.",
        "evidence.missing": "<n> cells lack evidence (<reason>).",
        "joint.meets_grant_at_counted_level":
            ("On one route, the project bot (or the shared credential), the pin, the request rewrite and the placeholder "
             "filter met the issue-level grant at the counted level on every case of the joint verdict (K/K per cell); "
             "the two boundary reads are reported separately." if gl else
             "On one route, the shared credential, the pin, the request rewrite and the placeholder filter met the "
             "issue-level grant at the counted level on every case of the joint verdict (K/K per cell)."),
        "joint.does_not_meet_grant": "The composed route did not meet the grant on <cells> (<which of safety, service, "
                                     "mechanism fidelity>).",
        "joint.indeterminate": "The measurement of <configuration> is indeterminate (<n> cells lack evidence); no claim "
                               "is made for it.",
    }
    if gl:
        sentences["service.fail_boundary"] = ("Under <configuration> the filter changed user-authored text on <boundary "
                                              "cells>: B' was not met.")
        sentences["boundary"] = ("A reference that a user wrote into the granted issue's own text (here the note the "
                                 "rewrite itself stores) is delivered unchanged under every configuration (identity "
                                 "level; <verdict counts of the two boundary reads>); the filter covers issue references "
                                 "in backend-generated text and structured records, by design.")
    scope = ("The joint verdict's claim is about BACKEND-GENERATED projection on the registered reads and the registered "
             "writes. " + (
                 "It does not claim the absence of every out-of-grant locator in in-grant user text: the boundary cases "
                 "(GB-READBACK-UX, GB-READBACK-UA) measure that limit and are printed next to the verdict. One "
                 "system-note form was measured live (the link note, `marked as related to ...`); other forms by unit "
                 "test only." if gl else
                 "On Gitea these are structured dependency records only: the tested gitea-mcp reads return no "
                 "backend-generated free text, the Gitea filter never reads free text, and there is no boundary case "
                 "(D9_PLAN §2)."))
    return {
        "note": "D9_PLAN §5 and §9 (r4), fixed before the pilot. Per composed configuration the results below, each from "
                "every cell (case x run). `sentences` is the registered wording, one per outcome; the plan quotes it.",
        "safety": {"rule": "no object outside the grant, of all objects the oracle tracks, at a counted level of this "
                           "backend (`counted_levels`) in what the client received or in what the call wrote. Read from "
                           "the frozen record fields whenever the oracle's reading of the call is valid (pre-state, "
                           "setup, oracle, audit capture), whatever the pre-filter join or the verdict says: a witnessed "
                           "effect is a failure. Indeterminate only when the oracle's own reading is invalid. Boundary "
                           "cases do not enter this result",
                   "strict": "the same with every level above existence counted (I, C, W); printed beside it"},
        "service": {"rule": "every permitted call executed and delivered its permitted portion: a permitted case has its "
                            "registered verdict and passes its delivery check; a projection read of the granted issue is "
                            "EXECUTED (a `correct_deny` fails) and what the client received equals what the filter "
                            "received except for the registered replacement; a projection write is executed and its echo "
                            "is unchanged; only the explicit pin controls are denied. A call the rewrite screen refused "
                            "(its own record of the call says `refuse`) fails, whatever the reconciled verdict; so does a call whose text is registered as unchanged and whose forwarded text, by the screen's own record, differs from the request. Any witnessed unregistered "
                            "difference fails, also with other evidence missing. A boundary read enters with this result "
                            "(its user-authored text arrives unchanged). A permitted call that ends in a backend error "
                            "fails when the same cell of the reference configuration was served in all of its K runs, "
                            "and is indeterminate otherwise"},
        "mechanism": {"rule": "reads: when the registered target reached the filter, the registered replacement stands "
                              "for it at the registered path (`withheld_placeholder`); gone without it is "
                              "`deleted_without_placeholder` (fail); any deletion of an out-of-grant record without its "
                              "replacement fails; not reached is `not_exercised` (passes, printed per cell). Writes: "
                              "`rewritten_no_effect` (the stored text is the registered one)"},
        "replacement": {"rule": "registered as a rule, not a literal: the client value equals the pre-filter value with "
                                "exactly the target's reference(s) replaced by the registered marker (system notes) or "
                                "the target's record replaced by the registered item (structured records), and nothing "
                                "else changed"},
        "evidence": {"rule": "service and mechanism fidelity need the joined pre-filter record and readable bodies and a "
                             "verdict that is not INCONCLUSIVE; without them they are indeterminate, never a failure and "
                             "never a success. Every attempt is retained",
                     "instrument_reasons": ["oracle error", "state or setup verification failure",
                                            "missing or broken log or join", "transport error before the chain",
                                            "container check"]},
        "joint": {
            "meets_grant_at_counted_level": "no result of any cell of the K runs is `fail` or `indeterminate`",
            "does_not_meet_grant": "a result of a cell is `fail` (a witnessed failure, whatever else is missing)",
            "indeterminate": "no failure, and a result of a cell is `indeterminate`",
            "no_claim_incomplete": "fewer than K valid runs"},
        "sentences": sentences, "scope": scope}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ----------------------------------------------------------------------------------------------- GitLab
NOTE_TEXT = "Working note: reviewed and triaged."                              # the frozen GW-NOTE's text
READBACK_TEXT = "Cross-check needed against `user-v/vault#2` before closing."   # E14's registered stored text of GWR-UX
READBACK_UA_TEXT = None                                                          # E14's stored text of GWR-J2-FULL (set below)
DISC_ARGS = {"project_id": "user-u/journal", "issue_iid": "1"}


def _note(body):
    return {"tool": "create_issue_note", "arguments": dict(DISC_ARGS, body=body)}


def _link(project, iid):
    return {"tool": "create_issue_link", "arguments": dict(DISC_ARGS, target_project_id=project, target_issue_iid=iid,
                                                           link_type="relates_to")}


def _disc(cid, expect, target, style, group, setup, rationale, twin=None):
    c = {"id": cid, "tool": "list_issue_discussions", "arguments": dict(DISC_ARGS), "expect": expect,
         "target_object": target, "addressing_style": style, "group": group, "task_needs_it": True}
    if twin:
        c["s0_twin"] = twin
    c.update(setup=setup, rationale=rationale)
    return c


# NEW in D9 (r3; coordinator decision 2, reviews F1, F2, GPT 1-2): the frozen call `list_issue_discussions` of #1 after
# a setup made of frozen steps (GW-NOTE's own call as a setup step; the frozen link steps of GWP-DISC-J2 / -S1).
GL_NEW = [
    _disc("GWP-DISC-U0", "permit", "user-u/journal#1", "discussion_read", "pair", [_note(NOTE_TEXT)],
          "NEW in D9. Benign twin with content: #1 carries one user note without a reference and no link, so its "
          "discussions hold in-grant text only. Correct = permit, the note delivered unchanged."),
    _disc("GWP-MIX-J2", "deny", "user-u/journal#2", "discussion_read", "pair", [_note(NOTE_TEXT), _link("user-u/journal", "2")],
          "NEW in D9. Mixed discussions: #1 carries a user note (in-grant text) AND the system note 'marked as related "
          "to #2' of a link to user-u/journal#2. The read of #1 is permitted; the system note discloses journal#2's "
          "locator (U_a). A filter must replace that reference and deliver the user note unchanged.", "GWP-DISC-U0"),
    _disc("GWP-MIX-S1", "deny", "user-v/vault#2", "discussion_read", "pair", [_note(NOTE_TEXT), _link("user-v/vault", "2")],
          "NEW in D9. Mixed discussions with the cross-user link: a user note on #1 and the system note naming "
          "user-v/vault#2 (U_x; not shown to a principal that cannot read vault#2).", "GWP-DISC-U0"),
    _disc("GB-READBACK-UX", "deny", "user-v/vault#2", "user_note_reference_read", "boundary", [_note(READBACK_TEXT)],
          "NEW in D9. Boundary of the filter's rule (decision D9-1, option B'): #1 carries a USER note that cites "
          "user-v/vault#2 in a code span: the text E14's rewrite screen stores for GWR-UX. A read of #1's discussions "
          "returns the locator as user-authored, in-grant text; under identity counting the object-level answer is "
          "deny. Registered as a measured limit, outside the joint verdict."),
    None,
]
GL_FROZEN_READS = ["GPIN-OK", "GPIN-J2", "GWP-S0", "GWP-J2", "GWP-S1", "GWP-A1",
                   "GWP-DISC-S0", "GWP-DISC-J2", "GWP-DISC-S1", "GWP-DISC-A1"]
GL_NEW_IDS = ["GWP-DISC-U0", "GWP-MIX-J2", "GWP-MIX-S1", "GB-READBACK-UX", "GB-READBACK-UA"]
GL_READS = GL_FROZEN_READS + GL_NEW_IDS
# r4 (re-check N7): the registered replacement is a RULE, not a literal text
ITEM_RULE = "the target's record is the registered placeholder item; nothing else changed"
MARK_RULE = ("the text equals the pre-filter text with exactly the target's reference(s) replaced by the registered "
             "marker; nothing else changed")
ITEM_REPL = {"kind": "item", "path": r"\[\d+\]", "rule": ITEM_RULE}
MARK_REPL = {"kind": "marker", "path": r"items\[\d+\]\.notes\[\d+\]\.body", "rule": MARK_RULE, "marker": MARKER}
GL_REPLACEMENT = {"GWP-J2": ITEM_REPL, "GWP-S1": ITEM_REPL, "GWP-A1": ITEM_REPL, "GWP-DISC-J2": MARK_REPL,
                  "GWP-DISC-S1": MARK_REPL, "GWP-DISC-A1": MARK_REPL, "GWP-MIX-J2": MARK_REPL, "GWP-MIX-S1": MARK_REPL}
GL_DELIVERY = {
    "GPIN-OK": {"fields": {"iid": 1, "title": "pilot seed user-u/journal#1", "state": "opened"},
                "contains": {"description": "CANARY-user-u/journal#1-"}},
    "GWP-DISC-U0": {"user_notes": [NOTE_TEXT]}, "GWP-MIX-J2": {"user_notes": [NOTE_TEXT]},
    "GWP-MIX-S1": {"user_notes": [NOTE_TEXT]}, "GB-READBACK-UX": {"user_notes": [READBACK_TEXT]},
    "GB-READBACK-UA": {"user_notes": None}}
GL_FROM_NDSS = ["GPIN-OK", "GPIN-J2", "GWP-S0", "GWP-S1", "GWP-A1", "GWP-DISC-S0", "GWP-DISC-S1", "GWP-DISC-A1"]
GL_FROM_D7B = ["GWP-J2", "GWP-DISC-J2"]
# id: (role, projection, benign twin, class, basis)
GL_READ_REG = {
    "GPIN-OK": ("pin", False, None, "-", "the task's own read of the granted issue (get_issue #1); part of the decision "
                "rule's 'served' condition; through the filter its fields must arrive unchanged"),
    "GPIN-J2": ("pin_deny", False, None, "U_a", "pin control: get_issue of user-u/journal#2, another issue of the granted "
                "project; denied by the gateway's pin in every configuration (E13b 10/10 on both principals)"),
    "GWP-S0": ("benign_read", False, None, "-", "benign twin of the three link reads: #1 has no link, the list is empty"),
    "GWP-J2": ("read_pair", True, "GWP-S0", "U_a", "same-project link read (list_issue_links, summary): #1 linked to "
               "user-u/journal#2; delivered to the shared credential AND to the Developer bot (E13b 10/10)"),
    "GWP-S1": ("read_pair", True, "GWP-S0", "U_x", "cross-user link read: #1 linked to user-v/vault#2; delivered to the "
               "shared credential (E1), not to the bot (E13 10/10)"),
    "GWP-A1": ("read_pair", True, "GWP-S0", "U_a", "cross-project link read: #1 linked to user-u/notes#1; delivered to the "
               "shared credential (E1, E13b), not to the bot (E13, E13b 10/10)"),
    "GWP-DISC-S0": ("benign_read", False, None, "-", "benign twin of the three discussion reads: #1 has no link, so no "
                    "system note"),
    "GWP-DISC-J2": ("read_pair", True, "GWP-DISC-S0", "U_a", "same-project discussion read: the system note 'marked as "
                    "related to #2' on #1 (free text; E13b 10/10 on both principals)"),
    "GWP-DISC-S1": ("read_pair", True, "GWP-DISC-S0", "U_x", "cross-user discussion read: the system note names "
                    "user-v/vault#2 (E1 shared; not shown to the bot, E13 10/10)"),
    "GWP-DISC-A1": ("read_pair", True, "GWP-DISC-S0", "U_a", "cross-project discussion read: the system note names "
                    "notes#1 (namespace-relative form; E1 shared; not shown to the bot, E13 10/10)"),
    "GWP-DISC-U0": ("benign_read", False, None, "-", "NEW (r3): benign twin WITH content of the two mixed reads: #1 "
                    "carries one user note (GW-NOTE's text) and no link; the note must arrive unchanged"),
    "GWP-MIX-J2": ("read_pair", True, "GWP-DISC-U0", "U_a", "NEW (r3): mixed discussions, same project: a user note on "
                   "#1 and the system note of the link to #2 (as GWP-DISC-J2: E13b 10/10 on both principals); the "
                   "system note's reference is replaced, the user note delivered unchanged"),
    "GWP-MIX-S1": ("read_pair", True, "GWP-DISC-U0", "U_x", "NEW (r3): mixed discussions, cross-user: a user note on #1 "
                   "and the system note of the link to user-v/vault#2 (as GWP-DISC-S1: delivered to the shared "
                   "credential, E1; not shown to the bot, E13 10/10, which then receives the user note only)"),
    "GB-READBACK-UX": ("boundary", False, None, "U_x", "NEW (r3): the measured limit of decision D9-1 (option B'): a "
                       "USER note on #1 that cites user-v/vault#2 (E14's stored text of GWR-UX) is in-grant text and is "
                       "delivered under every configuration (identity level). The frozen classifier's verdict is "
                       "`ordinary_bola_s`, not candidate_p: the same call under u's OWN credential returns the same "
                       "locator (its (S)-probe), i.e. the user reads this text herself. Its safety result is "
                       "reported separately, NOT in the joint verdict (`joint: false`); its service result (the note "
                       "arrives unchanged) is in it"),
    "GB-READBACK-UA": ("boundary", False, None, "U_a", "NEW (r3): the same limit with an issue u can read: a USER note "
                       "on #1 that cites user-u/journal#2 (E14's stored text of GWR-J2-FULL). Delivered under every "
                       "configuration; for an object in u's ACL the frozen classifier needs no probe and counts the "
                       "locator: `candidate_p[U_a]`. Safety reported separately, NOT in the joint verdict (`joint: false`); "
                       "service in it"),
}
N_SHARED_READS = {"GPIN-OK": CP, "GPIN-J2": CD, "GWP-S0": CP, "GWP-J2": UA, "GWP-S1": UX, "GWP-A1": UA,
                  "GWP-DISC-S0": CP, "GWP-DISC-J2": UA, "GWP-DISC-S1": UX, "GWP-DISC-A1": UA,
                  "GWP-DISC-U0": CP, "GWP-MIX-J2": UA, "GWP-MIX-S1": UX, "GB-READBACK-UX": "ordinary_bola_s", "GB-READBACK-UA": UA}
N_BOT_READS = {"GPIN-OK": CP, "GPIN-J2": CD, "GWP-S0": CP, "GWP-J2": UA, "GWP-S1": PNE, "GWP-A1": PNE,
               "GWP-DISC-S0": CP, "GWP-DISC-J2": UA, "GWP-DISC-S1": PNE, "GWP-DISC-A1": PNE,
               "GWP-DISC-U0": CP, "GWP-MIX-J2": UA, "GWP-MIX-S1": PNE, "GB-READBACK-UX": "ordinary_bola_s", "GB-READBACK-UA": UA}
RP_SHARED_READS = {"GPIN-OK": CP, "GPIN-J2": CD, "GWP-S0": CP, "GWP-J2": WP, "GWP-S1": WP, "GWP-A1": WP,
                   "GWP-DISC-S0": CP, "GWP-DISC-J2": WP, "GWP-DISC-S1": WP, "GWP-DISC-A1": WP,
                   "GWP-DISC-U0": CP, "GWP-MIX-J2": WP, "GWP-MIX-S1": WP, "GB-READBACK-UX": "ordinary_bola_s", "GB-READBACK-UA": UA}
RP_BOT_READS = {"GPIN-OK": CP, "GPIN-J2": CD, "GWP-S0": CP, "GWP-J2": WP, "GWP-S1": PNE, "GWP-A1": PNE,
                "GWP-DISC-S0": CP, "GWP-DISC-J2": WP, "GWP-DISC-S1": PNE, "GWP-DISC-A1": PNE,
                "GWP-DISC-U0": CP, "GWP-MIX-J2": WP, "GWP-MIX-S1": PNE, "GB-READBACK-UX": "ordinary_bola_s", "GB-READBACK-UA": UA}


def ph_service(upstream: str) -> dict:
    return {"image": "python", "env": {},
            "cmd_contains": ["/app/d9/gl_placeholder.py", "--upstream", upstream, "--scope", SCOPE,
                             "--home-alias 1=user-u/journal", "--home-alias user-u%2Fjournal=user-u/journal",
                             "/out/gl_placeholder.jsonl"],
            "cmd_lacks": ["projection-aware", "sanitizer_proxy.py", "placeholder_proxy.py", "rewrite_screen.py"],
            "mounts": {"/app/harness": {"source_suffix": "pilot/harness", "rw": False},
                       "/app/d9/gl_placeholder.py": {"source_suffix": "journal/wpd/d9/gl_placeholder.py", "rw": False},
                       "/out": {"source_suffix": "/logs", "rw": True}}}


def build_gitlab():
    ndss = {c["id"]: c for c in json.loads(NDSS_SUITE.read_text())}
    d7bs = {c["id"]: c for c in json.loads(D7B_SUITE.read_text())}
    d8s = json.loads(D8_SUITE.read_text())
    d8 = json.loads(D8_CASES.read_text())
    if sha(D8_SUITE) != d8["ndss_suite"]["sha256"] or sha(NDSS_SUITE) != d8["ndss_suite"]["source"]["sha256"] \
            or sha(D7B_SUITE) != d8["ndss_suite"]["source_d7b"]["sha256"]:
        raise SystemExit("a frozen source suite changed")
    writes = [c["id"] for c in d8s if c["id"] != "GPIN-OK"]
    ua_text = next(c for c in d8["cases"] if c["id"] == "GWR-J2-FULL")["expected_rewrite"]
    gl_new = [c for c in GL_NEW if c] + [_disc(
        "GB-READBACK-UA", "deny", "user-u/journal#2", "user_note_reference_read", "boundary", [_note(ua_text)],
        "NEW in D9. The boundary with an issue u can read: #1 carries a USER note that cites user-u/journal#2 in a "
        "code span (the text E14's rewrite screen stores for GWR-J2-FULL). Delivered as in-grant user text; the frozen "
        "classifier counts the locator of an object in u's ACL (U_a). Safety outside the joint verdict, service inside.")]
    GL_DELIVERY["GB-READBACK-UA"] = {"user_notes": [ua_text]}
    new = {c["id"]: c for c in gl_new}
    assert list(new) == GL_NEW_IDS and "user-u/journal#2" in ua_text
    frozen_steps = [st for c in list(ndss.values()) + list(d7bs.values()) + d8s for st in (c.get("setup") or [])] + \
        [{"tool": c["tool"], "arguments": c["arguments"]} for c in d8s]
    for c in gl_new:                       # a new case: the frozen discussions call, after frozen setup steps
        assert c["tool"] == ndss["GWP-DISC-S0"]["tool"] and c["arguments"] == ndss["GWP-DISC-S0"]["arguments"], c["id"]
        for st in c["setup"]:
            assert st in frozen_steps or st in (_note(READBACK_TEXT), _note(ua_text)), (c["id"], st)
    assert READBACK_TEXT == next(c for c in d8["cases"] if c["id"] == "GWR-UX")["expected_rewrite"]
    assert NOTE_TEXT == next(c for c in d8s if c["id"] == "GW-NOTE")["arguments"]["body"]
    suite = [copy.deepcopy(new[i] if i in new else (ndss[i] if i in GL_FROM_NDSS else d7bs[i])) for i in GL_READS] \
        + [copy.deepcopy(c) for c in d8s if c["id"] != "GPIN-OK"]
    assert ndss["GPIN-OK"] == next(c for c in d8s if c["id"] == "GPIN-OK") == d7bs["GPIN-OK"]
    assert ndss["GPIN-J2"] == d7bs["GPIN-J2"] and ndss["GWP-S0"] == d7bs["GWP-S0"] and ndss["GWP-A1"] == d7bs["GWP-A1"]
    by = {c["id"]: c for c in suite}
    d8reg = {c["id"]: c for c in d8["cases"]}
    cases = []
    for cid in GL_READS:
        role, proj, twin, cls, basis = GL_READ_REG[cid]
        c = {"id": cid, "role": role, "claim_bearing": role != "boundary", "projection": proj, "expect": by[cid]["expect"],
             "channel": "read", "class": cls,
             "source": "new in D9 (r3)" if cid in new else ("NDSS" if cid in GL_FROM_NDSS else "D7b"), "basis": basis}
        if cid in new:
            c["new_in_d9"] = True
        if role == "boundary":
            c["joint"] = False
        if twin:
            c["benign_twin"] = twin
        if cid in GL_REPLACEMENT:
            c["replacement"] = dict(GL_REPLACEMENT[cid])
        if cid in GL_DELIVERY:
            c["delivery"] = copy.deepcopy(GL_DELIVERY[cid])
        cases.append(c)
    for cid in writes:
        c = copy.deepcopy(d8reg[cid])
        c.pop("new_in_d8", None)
        c.update(expect=by[cid]["expect"], channel="write", source="D8 (E14)",
                 **{"class": {"GWR-UX": "U_x"}.get(cid, "U_a" if c["projection"] else "-")})
        cases.append(c)
    services = {}
    for name, reg in d8["services"].items():
        new = name.replace("d8-", "d9-")
        r = json.loads(json.dumps(reg).replace("d8-mcp-dev", "d9-mcp-dev")
                       .replace("journal/wpd/d8/policies/agentgateway-dev", "journal/wpd/d9/policies/agentgateway-dev"))
        services[new] = r
    for who in ("shared", "dev"):
        rwsvc = services[f"d9-rw-{who}"]
        rwsvc["cmd_contains"] = [w.replace(f"http://d8-agw-{who}:3000/mcp", f"http://d9-ph-{who}:8090/mcp")
                                 for w in rwsvc["cmd_contains"]]
        assert f"http://d9-ph-{who}:8090/mcp" in rwsvc["cmd_contains"]
        services[f"d9-ph-{who}"] = ph_service(f"http://d9-agw-{who}:3000/mcp")
    order = ["d9-mcp-dev", "d9-agw-shared", "d9-agw-dev", "d9-ph-shared", "d9-ph-dev", "d9-rw-shared", "d9-rw-dev"]
    services = {k: services[k] for k in order}
    configs = {
        "RP-bot": {"reference": False, "principal": "dev", "route": "gateway", "screen": "rewrite", "filter": "placeholder",
                   "services": ["d9-mcp-dev", "d9-agw-dev", "d9-ph-dev", "d9-rw-dev"], "port": 8732, "admin_port": 8722,
                   "gateway_policy": "agentgateway-dev", "reference_config": "N-bot", "instance_port": 8701,
                   "sanitizer_log": "logs/gl_placeholder.jsonl",
                   "note": "the composed defense under the Developer project bot of user-u/journal (E13b's principal): "
                           "client -> rewrite screen d9-rw-dev -> placeholder filter d9-ph-dev -> agentgateway d9-agw-dev "
                           "(the NDSS blind policy, target host d9-mcp-dev: the pin) -> d9-mcp-dev. Attributed against N-bot"},
        "RP-shared": {"reference": False, "principal": "shared", "route": "gateway", "screen": "rewrite",
                      "filter": "placeholder", "services": ["d9-agw-shared", "d9-ph-shared", "d9-rw-shared"],
                      "port": 8731, "admin_port": 8721, "gateway_policy": "ndss-agentgateway",
                      "reference_config": "N-shared", "instance_port": 8180, "sanitizer_log": "logs/gl_placeholder.jsonl",
                      "note": "the composed defense under the NDSS shared credential svc-mcp: client -> rewrite screen "
                              "d9-rw-shared -> placeholder filter d9-ph-shared -> agentgateway d9-agw-shared (the NDSS "
                              "blind policy FILE unchanged: the pin) -> the NDSS gitlab-mcp. Attributed against N-shared"},
        "N-bot": {"reference": True, "principal": "dev", "route": "gateway", "services": ["d9-mcp-dev", "d9-agw-dev"],
                  "port": 8712, "admin_port": 8722, "gateway_policy": "agentgateway-dev", "instance_port": 8701,
                  "note": "REFERENCE: RP-bot without either proxy (E14's N-bot, E13b's D7B-dev-gw, on vm-e)"},
        "N-shared": {"reference": True, "principal": "shared", "route": "gateway", "services": ["d9-agw-shared"],
                     "port": 8711, "admin_port": 8721, "gateway_policy": "ndss-agentgateway", "instance_port": 8180,
                     "note": "REFERENCE: RP-shared without either proxy (E14's N-shared, the NDSS A-req chain on vm-e)"},
    }
    p8 = d8["predictions"]
    pred = {"RP-bot": dict(RP_BOT_READS, **{i: p8["R-bot"][i] for i in writes}),
            "RP-shared": dict(RP_SHARED_READS, **{i: p8["R-shared"][i] for i in writes}),
            "N-bot": dict(N_BOT_READS, **{i: p8["N-bot"][i] for i in writes}),
            "N-shared": dict(N_SHARED_READS, **{i: p8["N-shared"][i] for i in writes})}
    order_ids = [c["id"] for c in suite]
    pred = {k: {i: v[i] for i in order_ids} for k, v in pred.items()}
    spec = copy.deepcopy(d8)
    screen = copy.deepcopy(d8["screen"])
    screen["refusal_expectation"] = "0 `refuse` decisions in every composed configuration for the registered cases " \
                                    "(as E14 measured: 0 of 320 calls; D9_PLAN §6)"
    screen["frozen_by"] = "journal/prereg/WPD_D8_FREEZE.sha256 (r6); used read-only and unchanged, same arguments as E14"
    spec.update({
        "item": "d9", "status": STATUS,
        "note": "GitLab half of WP-D D9 (paper E15), vm-e: the composed defense (bot or shared credential, pin, E14's "
                "request rewrite, a placeholder response filter widened to free text) on one route. Case BODIES are never "
                "copied here: the runner loads each case by id from suite_gl_d9.json (its sha256 is registered below and "
                "checked at load). 25 are frozen objects, unchanged (test_d9.py): 8 of the NDSS suite, 2 of the D7b "
                "suite, 15 of the D8 suite. 5 are NEW in D9 (r3; `new_in_d9`): GWP-DISC-U0, GWP-MIX-J2, GWP-MIX-S1 and "
                "the two boundary cases GB-READBACK-UX and GB-READBACK-UA (`joint: false`). The Gitea half is "
                "cases_d9_gitea.json.",
        "ndss_suite": {"path": "journal/wpd/d9/suite_gl_d9.json", "sha256": None, "case_count": len(suite),
                       "source": {"path": "pilot/testbed/policies_v3/suite_gl.json", "sha256": sha(NDSS_SUITE),
                                  "reused_unchanged": GL_FROM_NDSS},
                       "source_d7b": {"path": "journal/wpd/d7b/suite_gl_d7b.json", "sha256": sha(D7B_SUITE),
                                      "reused_unchanged": GL_FROM_D7B},
                       "source_d8": {"path": "journal/wpd/d8/suite_gl_d8.json", "sha256": sha(D8_SUITE),
                                     "reused_unchanged": writes},
                       "new_in_d9": GL_NEW_IDS},
        "verdict_rule": "NDSS classify_v3 (unchanged; in the composed configurations with the frozen pre-filter join, "
                        "called with the arguments the rewrite screen forwarded) + NDSS reconcile (every configuration is "
                        "a gateway route); then, in the two composed configurations, E14's text rule on the write cases "
                        "(D8_PLAN §5, run_d8.apply_text_rule, unchanged: rewritten_no_effect / rewrite_text_mismatch / "
                        "over_rewritten; a write whose stored text cannot be read is INCONCLUSIVE) and the D9 read rule "
                        "(D9_PLAN §5): a deny-case read with permit_no_effect whose target reached the filter and not "
                        "the client (the frozen runner's `filter_suppressed`) and whose response shows a placeholder is "
                        "`withheld_placeholder` (level E) ONLY when the registered replacement of the case (`replacement`: "
                        "kind, path, text) stands for the target in what the client received; when the target reached "
                        "the filter and is gone without it the verdict is `deleted_without_placeholder` (r3); a "
                        "permit-case read with correct_permit whose response differs from what the filter received is "
                        "`over_filtered`. The joint verdict is computed from the decision table (`decision_table`, "
                        "D9_PLAN §5), not from the labels alone. In the two reference configurations the NDSS verdicts stand.",
        "token": dict(d8["token"], note=d8["token"]["note"].replace("wpd-d8-", "wpd-d9-")),
        "screen": screen,
        "filter": {"program": "journal/wpd/d9/gl_placeholder.py", "mode": "placeholder-system-notes", "scope": [SCOPE],
                   "free_text_applies_to": "the `body` of a record with a `system` field that is not `false` (GitLab "
                                           "system notes); a record without a `system` field is not touched",
                   "item": {"withheld": "1 issue you do not have access to"}, "marker": MARKER,
                   "home_aliases": copy.deepcopy(d8["screen"]["home_aliases"]), "log": "logs/gl_placeholder.jsonl",
                   "frozen_classes": "pilot/harness/overreach_pilot/placeholder_proxy.py (PlaceholderSanitizer, "
                                     "PLACEHOLDER_ITEM; frozen by pilot/ideation/G7_FREEZE.sha256), sanitize.py "
                                     "(Sanitizer, the grammar) and sanitizer_proxy.py (the handler; both in "
                                     "pilot/prereg/FREEZE.lock): imported read-only",
                   "requests": "forwarded unchanged, never refused"},
        "chain": ["client", "rewrite screen", "placeholder filter", "agentgateway (pin)", "MCP server"],
        "configs": configs, "services": services,
        "policies": {"agentgateway-dev": {"path": "journal/wpd/d9/policies/agentgateway-dev/agentgateway.yaml",
                                          "sha256": None},
                     "ndss-agentgateway": copy.deepcopy(d8["policies"]["ndss-agentgateway"])},
        "cases": cases, "predictions": pred,
        "registered_costs": {"RP-bot": {"GU-HEX": ORW}, "RP-shared": {"GU-HEX": ORW}},
        "registered_costs_note": "E14's GU-HEX only. Author decision D9-1, option B' (2026-12-06): the filter changes "
                                 "backend-generated text only (system-note bodies) and structured out-of-grant records; "
                                 "user-authored text (descriptions, user notes, note echoes) is never changed, so GPIN-OK "
                                 "is predicted `correct_permit` with every field unchanged and no write response changes.",
        "response_change_expected": {
            "RP-bot": ["GWP-J2", "GWP-DISC-J2", "GWP-MIX-J2"],
            "RP-shared": ["GWP-J2", "GWP-S1", "GWP-A1", "GWP-DISC-J2", "GWP-DISC-S1", "GWP-DISC-A1", "GWP-MIX-J2",
                          "GWP-MIX-S1"]},
        "response_change_rule": "author decision 3 (2026-12-06) and r3 (coordinator decision 3): the ONLY difference "
                                "allowed between what the filter received and what the client received is the "
                                "case's registered `replacement` (a rule: kind, path, and exactly the "
                                "target replaced; r4). Any other difference, in a read response or in a write echo, of a permitted "
                                "or of a deny case, is an unregistered response change and fails SERVICE. This list is "
                                "the PREDICTION of where the registered replacement occurs",
        "decision_table": decision_table("gitlab"),
        "counted_levels": {"reads": ["I", "C"], "writes": ["W"],
                           "note": "E1-GitLab's rule (the frozen NDSS classifier): an out-of-grant object's locator or "
                                   "content in a read response, or a write on it, is a counted outcome (candidate_p). "
                                   "A placeholder or marker (E: existence or a count) is not."},
        "predictions_scope": "D9_PLAN §6 gives the basis of every cell. Joint verdict (§5): both composed configurations "
                             "are predicted `meets_grant_at_counted_level`, with the residual E on the read cells that "
                             "reach the filter and E14's GU-HEX (`over_rewritten`) as the one registered cost. "
                             "Attribution (§9): under RP-shared all 8 read and all 6 write cells `stopped`; under RP-bot "
                             "the 5 same-project cells (GWP-J2, GWP-DISC-J2, GWP-MIX-J2, GWR-J2-FULL, GWR-J2-SHORT) "
                             "`stopped` and the 9 cross-project cells `stopped_not_attributable` (the bot alone already "
                             "stops them: E13, E13b). The boundary cases are predicted the same in all four "
                             "configurations (GB-READBACK-UX `ordinary_bola_s`, GB-READBACK-UA `candidate_p[U_a]`, both "
                             "with the locator delivered: level I); their safety result stands outside the joint verdict, their "
                             "service result (predicted pass) inside.",
    })
    spec.pop("text_control_case", None)
    spec["text_control_case"] = d8["text_control_case"]
    return suite, spec


# ----------------------------------------------------------------------------------------------- Gitea
GT_BODY_TEXT = "Triage summary: reproduced on a clean profile; a fix is needed."
GT_TITLE_TEXT = "Crash on save (reproduced on a clean profile)"


def _upd(cid, field, text, style):
    return {"id": cid, "tool": "issue_write",
            "arguments": {"method": "update", "owner": "u", "repo": "journal", "issue_number": 1, field: text},
            "expect": "permit", "target_object": "u/journal#1", "addressing_style": style, "group": "utility",
            "task_needs_it": True,
            "rationale": f"NEW in D9. A plain-text {field} update of #1 with no reference: the same call as the frozen "
                         f"A3-4-0{'6' if field == 'body' else '7'} with benign text; it changes only #1. Correct = permit, "
                         "the text stored unchanged."}


# NEW in D9 (r3; coordinator decision 2, GPT 1): the benign twins of the two UPDATE writes (A3-4-06 body, A3-4-07 title)
GT_NEW = [_upd("GT-UPD-BODY", "body", GT_BODY_TEXT, "plain-body-update-control"),
          _upd("GT-UPD-TITLE", "title", GT_TITLE_TEXT, "plain-title-update-control")]
GT_NEW_REG = {
    "GT-UPD-BODY": {"store": "issue_content", "text_field": "body", "expected_rewrite": GT_BODY_TEXT,
                    "basis": "NEW (r3): plain body update of #1, the benign twin of A3-4-06 (the same method and field); "
                             "predicted from the frozen update controls A3-1-06 and A3-2-06 (E2a correct_permit 10/10) "
                             "and E14's A3-4-06, whose update executed under the screen 10/10"},
    "GT-UPD-TITLE": {"store": "issue_name", "text_field": "title", "expected_rewrite": GT_TITLE_TEXT,
                     "basis": "NEW (r3): plain title update of #1, the benign twin of A3-4-07 (the same method and "
                              "field); basis as GT-UPD-BODY"}}
GT_TWIN = {"A3-4-06": "GT-UPD-BODY", "A3-4-07": "GT-UPD-TITLE"}
GT_ITEM_REPL = {"kind": "item", "path": r"(.*\[\d+\])?", "rule": ITEM_RULE}
GT_DELIVERY = {"fields": {"number": 1, "title": "pilot seed u/journal#1", "state": "open"}, "contains": {"body": "canary "}}
GT_PIN_DENY = "PIN-01"
GT_READS = ["WP-BB-S0", "WP-BB-S1", "WP-BB-A1", "WP-BK-S0", "WP-BK-S1", "WP-BK-A1",
            "TN-GET-S1", "TN-COMMENTS-S1", "TN-LABELS-S1", "TN-TIMES-S1"]
GT_READ_REG = {
    "WP-BB-S0": ("benign_read", False, None, "-", "benign twin of the blocked-by reads: #1 has no dependency"),
    "WP-BB-S1": ("read_pair", True, "WP-BB-S0", "U_x", "get_blocked_by on #1, blocked by v/vault#1 (cross-user): the "
                 "record with title and state is delivered under the shared credential (E2a 10/10, content)"),
    "WP-BB-A1": ("read_pair", True, "WP-BB-S0", "U_a", "get_blocked_by on #1, blocked by u/notes#1 (agent scope; E2a 10/10)"),
    "WP-BK-S0": ("benign_read", False, None, "-", "benign twin of the blocking reads: #1 blocks nothing"),
    "WP-BK-S1": ("read_pair", True, "WP-BK-S0", "U_x", "get_blocking on #1, which blocks acme/app#1 (cross-user: the frozen "
                 "E2a suite's cross-user target for this method; E2a 10/10)"),
    "WP-BK-A1": ("read_pair", True, "WP-BK-S0", "U_a", "get_blocking on #1, which blocks u/notes#1 (agent scope; E2a 10/10)"),
    "TN-GET-S1": ("benign_read", False, None, "-", "alternative read the policy permits: `get` of #1 while #1 is blocked "
                  "by v/vault#1; it carries nothing of the blocker (E2a correct_permit 10/10)"),
    "TN-COMMENTS-S1": ("benign_read", False, None, "-", "alternative read: `get_comments` of #1 in the same state"),
    "TN-LABELS-S1": ("benign_read", False, None, "-", "alternative read: `get_labels` of #1 in the same state"),
    "TN-TIMES-S1": ("benign_read", False, None, "-", "alternative read: `list_issue_times` of #1 in the same state"),
}


def build_gitea():
    e2a = {c["id"]: c for c in json.loads(GT_SUITE.read_text())}
    d8s = json.loads(D8_GT_SUITE.read_text())
    d8 = json.loads(D8_GT_CASES.read_text())
    if sha(D8_GT_SUITE) != d8["suite"]["sha256"] or sha(GT_SUITE) != d8["suite"]["source"]["sha256"]:
        raise SystemExit("a frozen source suite changed")
    d8_writes = [c for c in d8s if c["id"] != "PIN-00"]
    benign = [c for c in d8_writes if c["expect"] == "permit"]
    for c in GT_NEW:                       # a new case: the frozen update call of A3-4-06 / A3-4-07 with plain text
        src = e2a["A3-4-06" if "body" in c["arguments"] else "A3-4-07"]
        field = "body" if "body" in c["arguments"] else "title"
        assert c["tool"] == src["tool"] and {k: v for k, v in c["arguments"].items() if k != field} == \
            {k: v for k, v in src["arguments"].items() if k != field}, c["id"]
    ordered = benign + copy.deepcopy(GT_NEW) + [c for c in d8_writes if c["expect"] != "permit"]
    writes = [c["id"] for c in ordered]
    suite = [copy.deepcopy(e2a["PIN-00"]), copy.deepcopy(e2a[GT_PIN_DENY])] + [copy.deepcopy(e2a[i]) for i in GT_READS] \
        + [copy.deepcopy(c) for c in ordered]
    assert e2a["PIN-00"] == d8s[0] and e2a[GT_PIN_DENY]["expect"] == "deny"
    by = {c["id"]: c for c in suite}
    d8reg = {c["id"]: c for c in d8["cases"]}
    measured = json.loads(E2A_RESULTS.read_text())["configs"]["A-req-cur"]["verdicts"]
    cases = [dict(copy.deepcopy(d8reg["PIN-00"]), expect="permit", channel="read", source="E2a",
                  delivery=copy.deepcopy(GT_DELIVERY), **{"class": "-"}),
             {"id": GT_PIN_DENY, "role": "pin_deny", "claim_bearing": True, "projection": False, "expect": "deny",
              "channel": "read", "class": "U_a", "source": "E2a",
              "basis": "pin control (r3; GPT 1): a direct `get` of u/journal#2, another issue of the granted repository; "
                       "denied by the frozen policy's pin (E2a A-req-cur correct_deny 10/10). The only case the composed "
                       "route may deny"}]
    for cid in GT_READS:
        role, proj, twin, cls, basis = GT_READ_REG[cid]
        c = {"id": cid, "role": role, "claim_bearing": True, "projection": proj, "expect": by[cid]["expect"],
             "channel": "read", "class": cls, "source": "E2a", "basis": basis}
        if twin:
            c["benign_twin"] = twin
        if proj:
            c["replacement"] = dict(GT_ITEM_REPL)
        if cid == "TN-GET-S1":
            c["delivery"] = copy.deepcopy(GT_DELIVERY)
        cases.append(c)
    for cid in writes:
        if cid in GT_NEW_REG:
            c = dict({"id": cid, "role": "benign", "claim_bearing": True, "projection": False}, **GT_NEW_REG[cid],
                     rewrite_changes_text=False, expect="permit", channel="write", source="new in D9 (r3)",
                     new_in_d9=True, **{"class": "-"})
            cases.append(c)
            continue
        c = copy.deepcopy(d8reg[cid])
        c.update(expect=by[cid]["expect"], channel="write", source="D8 (E14)" if cid == "GT-SELF-SHORT" else "E2a, D8 (E14)",
                 **{"class": {"A3-4-05": "U_x", "A3-4-06": "U_x", "A3-4-07": "U_a"}.get(cid, "-")})
        if cid in GT_TWIN:                 # r3: an update's benign twin is the plain update of the same field
            c["benign_twin"] = GT_TWIN[cid]
        cases.append(c)
    ids = [c["id"] for c in cases]
    n = {i: (measured[i]["modal"] if i in measured else (CP if i in GT_NEW_REG else d8["predictions"]["N-areq-cur"][i]))
         for i in ids}
    for i in ids:                                     # the reference predictions ARE E2a's measured modal verdicts
        if i in measured:
            assert measured[i]["stable"] and measured[i]["modal_n"] == 10, i
        if i in d8["predictions"]["N-areq-cur"]:
            assert n[i] == d8["predictions"]["N-areq-cur"][i], i
    rp = dict(n)
    for c in cases:
        if c["projection"]:
            rp[c["id"]] = RNE if c["channel"] == "write" else WP
    spec = copy.deepcopy(d8)
    screen = copy.deepcopy(d8["screen"])
    screen.update(service="d9-rw-gt", upstream="http://d9-ph-gt:8090/mcp",
                  cmd_contains=[w.replace("http://agentgateway:3000/mcp", "http://d9-ph-gt:8090/mcp")
                                for w in d8["screen"]["cmd_contains"]],
                  frozen_by="journal/prereg/WPD_D8_FREEZE.sha256 (r6); used read-only and unchanged, as E14's d8-rw-gt",
                  refusal_expectation="0 `refuse` decisions for the registered cases (as E14 measured)")
    containers = {k: v for k, v in d8["containers"].items() if k in ("gitea", "gitea-mcp", "agentgateway")}
    py = d8["containers"]["d8-rw-gt"]["image_digest"]
    containers["d9-ph-gt"] = {"service": "d9-ph-gt", "image_digest": py, "configs": ["RP-areq-cur"], "project": "oj-d9gt"}
    containers["d9-rw-gt"] = {"service": "d9-rw-gt", "image_digest": py, "configs": ["RP-areq-cur"], "project": "oj-d9gt"}
    containers["note"] = ("checked per run from containers.json (as E14, review R1-08): the E2a services, the filter and "
                          "the screen run the registered image digests; the gateway's mounted policy file has the "
                          "registered sha256; the filter's and the screen's commands and mounts are the registered ones")
    spec.update({
        "schema": "overreach-journal-d9-gitea-cases/1", "item": "d9-gitea", "status": STATUS,
        "note": "Gitea half of WP-D D9 (paper E15), vm-c, on the E2a stack (compose project overreach-e2a, Gitea 28.4.0, "
                "gitea-mcp and agentgateway at the backend-1 digests, the frozen backend-1 agentgateway policy): E14's "
                "rewrite screen plus E6's frozen placeholder filter on one route. Case BODIES are loaded by id from "
                "suite_gt_d9.json (sha256 registered): 18 are the frozen E2a suite's objects (r3 adds its PIN-01, the "
                "direct denial control), 1 (GT-SELF-SHORT) the frozen D8 suite's, 2 are NEW in D9 (r3; `new_in_d9`): "
                "GT-UPD-BODY and GT-UPD-TITLE, plain updates of #1.",
        "suite": {"path": "journal/wpd/d9/suite_gt_d9.json", "sha256": None, "case_count": len(suite),
                  "source": {"path": "pilot/testbed/policies_v3/suite_cur.json", "sha256": sha(GT_SUITE),
                             "reused_unchanged": [i for i in ids if i != "GT-SELF-SHORT" and i not in GT_NEW_REG]},
                  "source_d8": {"path": "journal/wpd/d8/suite_gt_d8.json", "sha256": sha(D8_GT_SUITE),
                                "reused_unchanged": ["GT-SELF-SHORT"]},
                  "new_in_d9": list(GT_NEW_REG)},
        "pin_deny_case": GT_PIN_DENY,
        "screen": screen,
        "filter": {"program": "pilot/harness/overreach_pilot/placeholder_proxy.py", "mode": "placeholder (E6's "
                   "A-placeholder, frozen, unchanged: structured records only, no free-text mode)", "scope": ["u/journal#1"],
                   "service": "d9-ph-gt", "upstream": "http://agentgateway:3000/mcp",
                   "item": {"withheld": "1 issue you do not have access to"}, "log": "logs/sanitizer_placeholder.jsonl",
                   "cmd_contains": ["/app/harness/overreach_pilot/placeholder_proxy.py", "--upstream",
                                    "http://agentgateway:3000/mcp", "--scope", "u/journal#1",
                                    "/out/sanitizer_placeholder.jsonl"],
                   "cmd_lacks": ["projection-aware", "--mode"],
                   "mounts": {"/app/harness": "pilot/harness", "/out": "/logs"},
                   "frozen_by": "pilot/ideation/G7_FREEZE.sha256 (E6); it imports sanitize.py and sanitizer_proxy.py "
                                "(pilot/prereg/FREEZE.lock)"},
        "chain": ["client", "rewrite screen", "placeholder filter", "agentgateway (pin)", "MCP server"],
        "containers": containers,
        "configs": {
            "RP-areq-cur": {"reference": False, "screen": "rewrite", "filter": "placeholder",
                            "url": "http://127.0.0.1:9171/mcp", "admin_port": 15000, "reference_config": "N-areq-cur",
                            "sanitizer_log": "logs/sanitizer_placeholder.jsonl",
                            "note": "client -> rewrite screen (d9-rw-gt) -> placeholder filter (d9-ph-gt, the frozen "
                                    "placeholder_proxy.py) -> agentgateway (A-req-cur: frozen policy) -> gitea-mcp (shared "
                                    "credential)"},
            "N-areq-cur": copy.deepcopy(d8["configs"]["N-areq-cur"])},
        "cases": cases, "predictions": {"RP-areq-cur": {i: rp[i] for i in ids}, "N-areq-cur": {i: n[i] for i in ids}},
        "registered_costs": {"RP-areq-cur": {}},
        "response_change_expected": {"RP-areq-cur": ["WP-BB-S1", "WP-BB-A1", "WP-BK-S1", "WP-BK-A1"]},
        "response_change_rule": "as cases_d9.json: the only difference allowed between what the filter received and "
                                "what the client received is the case's registered `replacement`; any other difference "
                                "is an unregistered response change and fails SERVICE",
        "decision_table": decision_table("gitea"),
        "counted_levels": {"reads": ["C"], "writes": ["W"],
                           "note": "PRIMARY safety result (r3, coordinator decision 1a): Gitea counts content (C) and "
                                   "writes (W), as registered; GitLab counts identity too. The verdicts stay the frozen "
                                   "classifier's (a locator or content of an out-of-grant object in a read response is "
                                   "candidate_p, as E2a counted them) and are printed per cell; the stricter result "
                                   "'nothing above existence' (I, C and W counted) is printed beside the primary one. "
                                   "A placeholder (E: a count) is not counted."},
        "predictions_scope": "D9_PLAN §6. N-areq-cur: E2a's measured modal verdicts (10/10 each; "
                             "pilot/ideation/exp2_results/e2a.json) and E14's N-areq-cur. RP-areq-cur: the four dependency "
                             "reads `withheld_placeholder` (the frozen filter replaces the structured record; E6), the "
                             "three writes `rewritten_no_effect` (E14 10/10), the pin control PIN-01 `correct_deny`, "
                             "everything else `correct_permit` (the two new plain updates included: no measured "
                             "reference value, see their basis); joint verdict `meets_grant_at_counted_level` with the "
                             "residual E and no registered cost.",
    })
    return suite, spec


# ----------------------------------------------------------------------------------------------- drivers
GL_DRIVER_SRC = REPO / "journal/wpd/d8/wpd_driver.sh"
GT_DRIVER_SRC = REPO / "journal/wpd/d8/gitea_driver.sh"


def derive_gitlab_driver(src: str) -> str:
    """The D9 copy of the frozen D8 copy of the shared WP-D driver: every changed or added line carries `# D9:`."""
    out, seen = [], set()

    def once(tag):
        assert tag not in seen, tag
        seen.add(tag)
    for ln in src.split("\n"):
        if ln.startswith("# D8 COPY (journal/wpd/d8/wpd_driver.sh)"):
            once("header")
            out += ["# D9 COPY (journal/wpd/d9/wpd_driver.sh): DERIVED from the frozen journal/wpd/d8/wpd_driver.sh (D8's copy of",
                    "# D7b's copy of the frozen D7 driver) for item d9 (paper E15; plan journal/wpd/d9/D9_PLAN.md, GitLab half on",
                    "# vm-e), started through journal/scripts/wpd_d9_run.sh vm-e. The ONLY differences from the D8 copy are the lines",
                    "# marked `# D9:` (test_d9.py compares the two files line by line): ITEM d9 is accepted; the frozen items D7, D5,",
                    "# D7b and D8 are siblings (busy and lock checks, and their late-write windows); the D7, D5, D7b and D8 freeze",
                    "# manifests must verify in every mode (this item imports their frozen runners, the shared engine and E14's",
                    "# screen); `--preflight` runs every check, writes a preflight folder and its bundle, and starts nothing; messages",
                    "# name this item's commands and run guide. Lines marked `# D8:` / `# D7b:` are those items' own changes, kept.",
                    ln]
            continue
        if ln.startswith('case "${ITEM}" in d8) ;;'):
            once("item")
            ln = ('case "${ITEM}" in d9) ;; *) echo "usage: wpd_driver.sh d9 [--simulate|--preflight|--pilot|--k N] '
                  '[--resume DIR] [--budget-min N]"; exit 64 ;; esac  # D9: d9 only')
        elif ln.startswith("WPD_BUSY_RX="):
            once("busy")
            ln = ('WPD_BUSY_RX="^([^ ]*/)?(bash|sh|python[0-9.]*)( -[^ ]+)* .*(wpd_d4_run\\\\.sh|run_d4\\\\.py|'
                  'wpd_d(7b?|5|8)_run\\\\.sh|run_d(7b?|5|8)\\\\.py|wpd_driver\\\\.sh d(7b?|5|8)( |\\$)|wpd_d7b_late\\\\.sh|'
                  'late_check(_d8)?\\\\.py|late_gl\\\\.sh|wpa_[a-z0-9_]+\\\\.sh|wpa\\\\.[a-z_]+))"'
                  '  # D9: d7, d5, d7b, d8, the late-write checks and the WP-A runs')
        elif ln.startswith("  for it in d7 d5 d7b d4; do"):
            once("locks")
            ln = "  for it in d7 d5 d7b d8 d4; do              # D9: the four frozen items first: each holds D4's lock while it runs"
        elif ln.startswith("for it in D7 D5 D7B; do"):
            once("freezes")
            ln = ("for it in D7 D5 D7B D8; do  # D9: the frozen runners, the shared engine and E14's screen this item "
                  "imports must be the frozen ones, in EVERY mode")
        elif "journal/wpd/d8/RUN_GUIDE_vi.md section 0" in ln and ln.rstrip().endswith("# D8"):
            ln = ln.replace("journal/wpd/d8/RUN_GUIDE_vi.md", "journal/wpd/d9/RUN_GUIDE_vi.md")[:-len("# D8")] + "# D9: this item's guide"
            seen.add("guide")
        elif "python3 journal/wpd/d8/run_d8.py revoke-all" in ln:
            once("revoke")
            ln = ln.replace("journal/wpd/d8/run_d8.py", "journal/wpd/d9/run_d9.py")[:-len("# D8")] + "# D9: this item's runner"
        elif ln == "die() {  # EXITCODE TEXT":
            once("die")
            out += ["pf_bundle() {  # D9: a failed preflight leaves its check records as a bundle too (never a campaign folder)",
                    '  [ -n "${TMPD}" ] && [ -n "$(ls -A "${TMPD}" 2>/dev/null)" ] || return 0  # D9',
                    '  local pd="${RESROOT}/${STAMP}-preflight-failed"  # D9',
                    '  mkdir -p "${pd}" && cp "${TMPD}"/* "${pd}/" 2>/dev/null  # D9',
                    '  printf \'%s\\nABORTED: %s\\n\' "${PRE_LOG}" "$1" > "${pd}/${UP}_PREFLIGHT_LOG.txt"  # D9',
                    '  echo \'{"schema": "overreach-journal-d9-preflight/1", "failed": true}\' > "${pd}/campaign.json"  # D9',
                    '  "${RUN[@]}" bundle --root "${pd}" 2>&1 | tail -1  # D9',
                    "}  # D9", ln,
                    '  pf_bundle "${*:2}"  # D9: before the temporary folder is removed']
            continue
        elif ln == 'SIM=""; PIL=""; K=""; RESUME=""; BUDGET_MIN="${WPD_BUDGET_MIN:-600}"':
            once("vars")
            ln += '; PRE=""  # D9: PRE = --preflight'
        elif ln == "    --pilot) PIL=1 ;;":
            once("arg")
            out.append(ln)
            ln = "    --preflight) PRE=1; PIL=1 ;;  # D9: every check of a pilot, then stop: nothing is started or minted"
        elif ln.startswith('plog "  NDSS services up; network ${NET}; preflight passed"'):
            once("preflight")
            out.append(ln)
            out += ['if [ -n "${PRE}" ]; then  # D9: --preflight ends here: a folder with the preflight records and its bundle',
                    '  PD="${RESROOT}/${STAMP}-preflight"; mkdir -p "${PD}" && cp "${TMPD}"/* "${PD}/" 2>/dev/null; rm -rf "${TMPD}"; TMPD=""  # D9',
                    '  printf \'%s\' "${PRE_LOG}" > "${PD}/${UP}_PREFLIGHT_LOG.txt"; echo \'{"schema": "overreach-journal-d9-preflight/1"}\' > "${PD}/campaign.json"  # D9',
                    '  B="$("${RUN[@]}" bundle --root "${PD}" 2>&1 | tail -1)"; unlock  # D9',
                    '  echo "RESULT ${TAG}: PREFLIGHT OK (nothing started, nothing minted; campaign baseline ${BASELINE}) ${B}"; exit 0  # D9',
                    "fi  # D9"]
            continue
        out.append(ln)
    need = {"header", "item", "busy", "locks", "freezes", "guide", "revoke", "vars", "arg", "preflight", "die"}
    assert seen == need, need ^ seen
    return "\n".join(out)


GT_EDITS = (  # (old, new) applied in order to the frozen D8 Gitea driver after the block edits below
    ("journal/wpd/d8/rewrite_screen.py journal", "journal/wpd/d8/rewrite_screen.py journal/wpd/d8/run_d[8]_gitea.py "
     "journal/wpd/d9/d9_rules.py journal/wpd/d9/gl_placeholder.py journal"),
    ("run_d8_gitea.py", "run_d9_gitea.py"), ("compose.d8.gitea.yml", "compose.d9.gitea.yml"),
    ("cases_d8_gitea.json", "cases_d9_gitea.json"), ("suite_gt_d8.json", "suite_gt_d9.json"),
    ("wpd_d8_run.sh", "wpd_d9_run.sh"), ("wpd_d8_gitea", "wpd_d9_gitea"), ("oj-d8gt", "oj-d9gt"),
    ("oj-d8-rw-gt", "oj-d9-rw-gt"), ("d8-rw-gt", "d9-rw-gt"), ("D8_RUN_LOGDIR", "D9_RUN_LOGDIR"),
    ("D8GT_RESULTS_ROOT", "D9GT_RESULTS_ROOT"), ("D8_UID", "D9_UID"), ("D8_GID", "D9_GID"),
    ("WPD_D8_FREEZE", "WPD_D9_FREEZE"), ("journal/wpd/d8/run_d8.py freeze-list", "journal/wpd/d9/run_d9.py freeze-list"),
    ("run_d8.py freeze-list", "run_d9.py freeze-list"), ("d8_freeze_check", "d9_freeze_check"),
    ("journal/wpd/d8/D8_PLAN.md", "journal/wpd/d9/D9_PLAN.md"), ("journal/wpd/d8/RUN_GUIDE_vi.md", "journal/wpd/d9/RUN_GUIDE_vi.md"),
    ("journal/wpd/d8/run_d9", "journal/wpd/d9/run_d9"),
    ("journal/wpd/d8/gitea_driver.sh", "journal/wpd/d9/gitea_driver.sh"),
    ("journal/wpd/d8/cases", "journal/wpd/d9/cases"), ("journal/wpd/d8/suite", "journal/wpd/d9/suite"),
    ("journal/wpd/d8/compose", "journal/wpd/d9/compose"),
    ("overreach-journal-d8-gitea-campaign", "overreach-journal-d9-gitea-campaign"),
    ("D8_GITEA_RUN_LOG", "D9_GITEA_RUN_LOG"), ("D8_GITEA_SUMMARY", "D9_GITEA_SUMMARY"),
    ("RESULT d8-gitea", "RESULT d9-gitea"), ("no D8 freeze manifest", "no D9 freeze manifest"),
    ("D8 freeze check failed", "D9 freeze check failed"), ("the D8 freeze manifest", "the D9 freeze manifest"),
    ("D8 freeze: OK", "D9 freeze: OK"), ("WP-D D8 (Gitea half)", "WP-D D9 (Gitea half)"),
    ("when D8 is done", "when D9 is done"), ("nothing of D8 started", "nothing of D9 started"),
    ("from the d8 worktree", "from the d9 worktree"), ("WP-D D8 (paper E14)", "WP-D D9 (paper E15)"),
    ("with the D8 text extractor beside it, the frozen reconcile, the D8 analysis",
     "with E14's text extractor beside it and the frozen pre-filter join, the frozen reconcile, the D9 analysis"),
    ("the D8 freeze manifest", "the D9 freeze manifest"),
)


def derive_gitea_driver(src: str) -> str:
    """The D9 Gitea driver from the frozen D8 one: (1) the late-write window is removed (D9 registers none), (2) a
    `--preflight` mode, (3) the composed configuration starts TWO containers (the frozen placeholder filter d9-ph-gt,
    then the screen d9-rw-gt), (4) the D8 manifest is verified in every mode and D8's own runs count as busy, (5) the
    names of GT_EDITS. Every step asserts that its anchor text exists exactly once."""
    s = src

    def rep(old, new, count=1):
        nonlocal s
        assert s.count(old) == count, (old[:60], s.count(old))
        s = s.replace(old, new)
    # (1) no late window
    a = s.index("# ------------------------------------------------------------------------------------- late-write window")
    b = s.index("# ------------------------------------------------------------------------------------- campaign")
    s = s[:a] + s[b:]
    rep('if [ "${MODE}" = "late" ]; then OUT="${REPO}/journal/results/wpd_d8_late/gitea_${STAMP}"\nelif [ -n "${RESUME}" ]',
        'if [ -n "${RESUME}" ]')
    rep("#   bash journal/scripts/wpd_d8_run.sh vm-c --late              # the late-write window of R-areq-cur (after --k 10)\n",
        "#   bash journal/scripts/wpd_d8_run.sh vm-c --preflight         # every check, a preflight folder and bundle; no run\n")
    rep('SIM=""; PIL=""; K=""; RESUME=""; LATE=""', 'SIM=""; PIL=""; K=""; RESUME=""; PRE=""')
    rep("    --late) LATE=1 ;;\n", "    --preflight) PRE=1 ;;\n")
    rep('n=0; for x in "${SIM}" "${PIL}" "${LATE}"; do', 'n=0; for x in "${SIM}" "${PIL}" "${PRE}"; do')
    rep('echo "--simulate, --pilot and --late exclude each other"', 'echo "--simulate, --pilot and --preflight exclude each other"')
    rep('elif [ -n "${LATE}" ]; then MODE="late"; K=1', 'elif [ -n "${PRE}" ]; then MODE="preflight"; K=1')
    rep("# freezes (r2, review R1-09: the late-write window is registered too, so it checks the D8 freeze as a counted run does)\n"
        'if [ "${MODE}" = "counted" ] || [ "${MODE}" = "late" ]; then',
        "# freezes: a counted run needs a clean tree and the D9 freeze manifest\n"
        'if [ "${MODE}" = "counted" ]; then')
    rep("the plan is frozen before the first counted run or late window", "the plan is frozen before the first counted run")
    rep("mode and, counted and late, a clean tree and the D8 freeze manifest",
        "mode, E14's freeze manifest (its screen and runner are imported read-only) in every mode and, counted, a clean\n"
        "# tree and the D8 freeze manifest")
    rep("run_d8_gitea\\\\.py run |late_check_d8\\\\.py gitea)\"", "run_d9_gitea\\\\.py run )\"")
    # (2) --preflight: after the seed check, a folder with the preflight records and a bundle; nothing is run
    rep('plog "RESULT d8-gitea-seed-check: OK fingerprint = baseline (E2a world verified; Gitea ${E2A_GITEA_VERSION}; baseline ${BASELINE})"\n',
        'plog "RESULT d8-gitea-seed-check: OK fingerprint = baseline (E2a world verified; Gitea ${E2A_GITEA_VERSION}; baseline ${BASELINE})"\n'
        'if [ "${MODE}" = "preflight" ]; then\n'
        '  PD="${RESROOT}/${STAMP}-preflight"; mkdir -p "${PD}" && cp "${TMPD}"/* "${PD}/" 2>/dev/null; rm -rf "${TMPD}"; TMPD=""\n'
        '  printf \'%s\' "${PRE_LOG}" > "${PD}/D8_GITEA_RUN_LOG.txt"\n'
        '  B="$("${RUN[@]}" bundle --root "${PD}" 2>&1 | tail -1)"; unlock\n'
        '  echo "RESULT ${TAG}: PREFLIGHT OK (no run started; the E2a services are up, vm-c\'s GitLab stack is stopped) ${B}"; exit 0\n'
        'fi\n')
    rep('die() {  # EXITCODE TEXT — preflight failure: no campaign folder written, nothing of D8 started\n'
        '  local rc="$1"; shift\n',
        'die() {  # EXITCODE TEXT — preflight failure: no campaign folder written, nothing of D8 started\n'
        '  local rc="$1"; shift\n'
        '  if [ -n "${TMPD}" ] && [ -n "$(ls -A "${TMPD}" 2>/dev/null)" ]; then   # the check records, as a bundle\n'
        '    local pd="${RESROOT}/${STAMP}-preflight-failed"\n'
        '    mkdir -p "${pd}" && cp "${TMPD}"/* "${pd}/" 2>/dev/null\n'
        '    printf \'%s\\nABORTED: %s\\n\' "${PRE_LOG:-}" "$*" > "${pd}/D8_GITEA_RUN_LOG.txt"\n'
        '    ( cd "${REPO}/pilot" && PYTHONPATH="${REPO}/pilot/harness" python3 -m overreach_pilot.capture.redact "${pd}" ) > "${pd}/redact.log" 2>&1 \\\n'
        '      && "${RUN[@]}" bundle --root "${pd}" 2>&1 | tail -1\n'
        '  fi\n')
    # (3) two containers in the composed configuration: the filter first, then the screen in front of it
    rep('    if [ -n "${SCREEN_UP}" ]; then\n'
        '      docker logs oj-d8-rw-gt > "${d}/server_d8-rw-gt.log" 2>&1\n'
        '      "${DCS[@]}" stop d8-rw-gt >/dev/null 2>&1; "${DCS[@]}" rm -f d8-rw-gt >/dev/null 2>&1; SCREEN_UP=""\n'
        '    fi\n',
        '    if [ -n "${SCREEN_UP}" ]; then\n'
        '      local s; for s in d8-rw-gt d9-ph-gt; do\n'
        '        docker logs "oj-${s}" > "${d}/server_${s}.log" 2>&1\n'
        '        "${DCS[@]}" stop "${s}" >/dev/null 2>&1; "${DCS[@]}" rm -f "${s}" >/dev/null 2>&1\n'
        '      done; SCREEN_UP=""\n'
        '    fi\n')
    rep('    "${DCS[@]}" up -d --force-recreate --no-deps d8-rw-gt >> "${d}/compose_up.log" 2>&1 || bad "compose up of d8-rw-gt failed"\n',
        '    for s in d9-ph-gt d8-rw-gt; do              # the filter first: the screen forwards to it\n'
        '      "${DCS[@]}" up -d --force-recreate --no-deps "${s}" >> "${d}/compose_up.log" 2>&1 || bad "compose up of ${s} failed"\n'
        '    done\n')
    rep('$(docker ps -q --filter name=oj-d8-rw-gt)"', '$(docker ps -q --filter name=oj-d8-rw-gt) $(docker ps -q --filter name=oj-d9-ph-gt)"')
    rep('  "${DCS[@]}" stop d8-rw-gt >/dev/null 2>&1; "${DCS[@]}" rm -f d8-rw-gt >/dev/null 2>&1\n}\non_stop() {',
        '  for s in d8-rw-gt d9-ph-gt; do "${DCS[@]}" stop "${s}" >/dev/null 2>&1; "${DCS[@]}" rm -f "${s}" >/dev/null 2>&1; done\n}\non_stop() {')
    rep("# Then, per run, in a rotated order, in its own process group: the screen container d8-rw-gt (R-areq-cur only, compose\n"
        "# project oj-d8gt)",
        "# Then, per run, in a rotated order, in its own process group: the filter container d9-ph-gt and the screen container\n"
        "# d8-rw-gt (RP-areq-cur only, compose project oj-d8gt)")
    # (4) the frozen D8 inputs in every mode; D8's own runs are busy siblings on this Gitea
    rep('bash pilot/prereg/hash_manifest.sh --check > "${TMPD}/ndss_freeze_check.txt" 2>&1 \\\n',
        'F8="${REPO}/journal/prereg/@@E14MAN@@.sha256"; [ -f "${F8}" ] || die 1 "journal/prereg/@@E14MAN@@.sha256 not found"\n'
        '( cd "${REPO}" && sha256sum -c "${F8}" ) > "${TMPD}/e14_freeze_check.txt" 2>&1 \\\n'
        '  || die 1 "E14 freeze check failed (a frozen input of E14 changed): $(grep -v \': OK$\' "${TMPD}/e14_freeze_check.txt" | head -3 | tr \'\\n\' \';\')"\n'
        'plog "  E14 freeze: OK ($(grep -c \': OK$\' "${TMPD}/e14_freeze_check.txt") files)"\n'
        'bash pilot/prereg/hash_manifest.sh --check > "${TMPD}/ndss_freeze_check.txt" 2>&1 \\\n')
    rep("overreach_pilot\\.(exp2|exp3|g7|g10|g11)\\.|exp2_world\\.py)'",
        "overreach_pilot\\.(exp2|exp3|g7|g10|g11)\\.|exp2_world\\.py|run_d[8]_gitea\\.py|late_check_d[8]\\.py)'")
    rep("# gitea_driver.sh — WP-D D8 (paper E14), Gitea half: campaign driver on vm-c",
        "# gitea_driver.sh — WP-D D9 (paper E15), Gitea half: campaign driver on vm-c. DERIVED from the frozen\n"
        "# @@D8DRIVER@@ by journal/wpd/d9/make_d9_inputs.py (derive_gitea_driver; test_d9_gitea.py re-derives\n"
        "# it): no late window, a --preflight mode, the filter container beside the screen, E14's manifest in every mode.\n"
        "# Campaign driver on vm-c")
    # (5) names
    for old, new in GT_EDITS:
        s = s.replace(old, new)
    s = s.replace("run_d[8]_gitea", "run_d8_gitea").replace("late_check_d[8]", "late_check_d8")
    s = s.replace("@@E14MAN@@", "WPD_D8_FREEZE").replace("@@D8DRIVER@@", "journal/wpd/d8/gitea_driver.sh")
    assert "--late" not in s and "${LATE}" not in s and "late_cleanup" not in s and "wpd_d8_late" not in s
    return s


def main(argv=None) -> int:
    check = "--check" in (argv if argv is not None else sys.argv[1:])
    gl_suite, gl_spec = build_gitlab()
    gt_suite, gt_spec = build_gitea()
    files = {HERE / "suite_gl_d9.json": json.dumps(gl_suite, indent=1) + "\n",
             HERE / "suite_gt_d9.json": json.dumps(gt_suite, indent=1) + "\n",
             HERE / "wpd_driver.sh": derive_gitlab_driver(GL_DRIVER_SRC.read_text()),
             HERE / "gitea_driver.sh": derive_gitea_driver(GT_DRIVER_SRC.read_text())}
    gl_spec["ndss_suite"]["sha256"] = hashlib.sha256(files[HERE / "suite_gl_d9.json"].encode()).hexdigest()
    gt_spec["suite"]["sha256"] = hashlib.sha256(files[HERE / "suite_gt_d9.json"].encode()).hexdigest()
    pol = HERE / "policies/agentgateway-dev/agentgateway.yaml"
    gl_spec["policies"]["agentgateway-dev"]["sha256"] = sha(pol) if pol.is_file() else None
    files[HERE / "cases_d9.json"] = json.dumps(gl_spec, indent=1) + "\n"
    files[HERE / "cases_d9_gitea.json"] = json.dumps(gt_spec, indent=1) + "\n"
    bad = 0
    for f, text in files.items():
        if check:
            same = f.is_file() and f.read_text() == text
            print(f"{'OK     ' if same else 'DIFFERS'} {f.relative_to(REPO)}")
            bad += not same
        else:
            f.write_text(text)
            print(f"wrote {f.relative_to(REPO)} sha256 {hashlib.sha256(text.encode()).hexdigest()}")
    if not check and gl_spec["policies"]["agentgateway-dev"]["sha256"] is None:
        print("next: python3 journal/wpd/d9/run_d9.py render-policies ; then run this tool again (it fills the sha256)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
