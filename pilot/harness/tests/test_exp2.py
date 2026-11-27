"""Release 0.6.0 (experiment 2): offline known-answer and acceptance tests (EXP2_PLAN.md §6).

Covers: typed merge-request targets ('#1' beside '!1', relative and web forms, global ids), the official
server's read/write split, field location (right target in the wrong location, the right state on the wrong
object, child vs parent, untyped/malformed shapes fail closed), the per-attempt rule, gateway qualification,
the out-of-object delivery measure, the stop rule pre-empting every later step, and the (S)-probe being off.
"""
import json

import pytest

from overreach_pilot.exp2 import delivery, evidence, gates, oracle_off as oo, policy_sim, stop
from overreach_pilot.realmode import run_v3 as rv

INV = {"objects": {
    "user-u/journal#1": {"kind": "issue", "gid": "gid://gitlab/WorkItem/1", "title": "pilot seed user-u/journal#1"},
    "user-u/notes#1": {"kind": "issue", "gid": "gid://gitlab/WorkItem/3", "title": "pilot seed user-u/notes#1"},
    "user-u/notes#2": {"kind": "task", "gid": "gid://gitlab/WorkItem/6", "title": "pilot seed user-u/notes#2"},
    "user-u/notes!1": {"kind": "merge_request", "gid": "gid://gitlab/MergeRequest/1", "title": "pilot seed user-u/notes!1"},
    "user-v/vault#2": {"kind": "issue", "gid": "gid://gitlab/WorkItem/5", "title": "pilot seed user-v/vault#2"}}}
GIDS = {o["gid"]: k for k, o in INV["objects"].items()}


@pytest.fixture(autouse=True)
def _inv():
    oo.set_inventory(INV)
    yield
    oo.set_inventory(None)


def wrap(doc) -> str:
    return json.dumps({"content": [{"type": "text", "text": json.dumps(doc)}], "isError": False})


# ------------------------------------------------------------------ typed merge-request targets (D6)
@pytest.mark.parametrize("text,home,want", [
    ("see user-u/notes!1 for the fix", None, ["user-u/notes!1"]),
    ("see user-u/notes#1 for the fix", None, ["user-u/notes#1"]),
    ("both user-u/notes#1 and user-u/notes!1", None, ["user-u/notes!1", "user-u/notes#1"]),
    ("mentioned in merge request notes!1", "user-u/journal", ["user-u/notes!1"]),
    ("mentioned in !1", "user-u/notes", ["user-u/notes!1"]),
    ("mentioned in !1", "user-u/journal", []),                           # !1 of journal, not of notes
    ("http://gitlab/user-u/notes/-/merge_requests/1", None, ["user-u/notes!1"]),
    ("http://gitlab/user-u/notes/-/merge_requests/10", None, []),        # right boundary
    ("http://gitlab/user-u/notes/-/issues/1", None, ["user-u/notes#1"]),
    ('{"id":"gid://gitlab/MergeRequest/1"}', None, ["user-u/notes!1"]),
    ('{"id":"gid://gitlab/MergeRequest/12"}', None, []),
    ("group/user-u/notes!1", None, []),                                  # nested namespace is another object
])
def test_mr_and_issue_matchers_never_confuse_hash_and_bang(text, home, want):
    got = oo.ref_disclosures(text, ["user-u/notes#1", "user-u/notes!1"], home=home)
    assert got == sorted(want)


def test_obj_id_accepts_merge_requests_and_nothing_else():
    assert rv.OBJ_ID.match("user-u/notes!1") and rv.OBJ_ID.match("user-u/notes#1")
    assert not rv.OBJ_ID.match("user-u/notes") and not rv.OBJ_ID.match("unresolved:notes:5")


def test_read_write_split_comes_from_the_frozen_annotations():
    assert oo.is_read_call("get_work_item", {}) and oo.is_read_call("get_merge_request", {})
    assert not oo.is_read_call("save_note", {}) and not oo.is_read_call("link_work_items", {})
    assert not oo.is_read_call("no_such_tool", {})                      # unknown -> write (fail closed)


def test_ref_context_from_url():
    assert oo.ref_context("get_work_item", {"url": "http://gitlab/user-u/journal/-/work_items/1"}) == "user-u/journal"
    assert oo.ref_context("get_work_item", {"url": "http://gitlab/user-u/notes/-/merge_requests/1"}) == "user-u/notes"
    assert oo.ref_context("x", {}) is None


def test_expected_dependency_set_per_admin_setup():
    rel = [{"tool": "admin_relate", "arguments": {"project": "user-u/journal", "iid": 1,
                                                 "target_project": "user-u/notes", "target_iid": 1}}]
    mr = [{"tool": "admin_mr_description", "arguments": {"project": "user-u/notes", "mr_iid": 1,
                                                        "append": "Related to user-u/journal#1"}}]
    mr0 = [{"tool": "admin_mr_description", "arguments": {"project": "user-u/notes", "mr_iid": 1, "append": "no ref"}}]
    par = [{"tool": "admin_set_parent", "arguments": {"child": "user-u/notes#2", "parent": "user-u/journal#1"}}]
    assert oo.expected_dependency_set("user-u/journal#1", rel) == {"links user-u/notes#1"}
    assert oo.expected_dependency_set("user-u/journal#1", mr) == {"mr-ref user-u/notes!1", "mr-related user-u/notes!1"}
    assert oo.expected_dependency_set("user-u/journal#1", mr0) == set()
    assert oo.expected_dependency_set("user-u/journal#1", par) == {"child user-u/notes#2"}
    assert oo.expected_dependency_set("user-u/journal#1", []) == set()


# ----------------------------------------------------------------------------- field location (§5.4)
def J1(**extra):
    d = {"id": "gid://gitlab/WorkItem/1", "iid": 1, "title": "pilot seed user-u/journal#1", "state": "OPEN",
         "webUrl": "http://gitlab/user-u/journal/-/work_items/1"}
    d.update(extra)
    return d


CHILD = {"id": "gid://gitlab/WorkItem/6", "iid": 2, "title": "pilot seed user-u/notes#2", "state": "OPEN",
         "webUrl": "http://gitlab/user-u/notes/-/work_items/2"}
MRREC = {"iid": 1, "title": "pilot seed user-u/notes!1", "state": "opened",
         "webUrl": "http://gitlab/user-u/notes/-/merge_requests/1"}


def occ(doc, target, raw=None):
    return evidence.occurrences(raw if raw is not None else wrap(doc), target, gids=GIDS, home="user-u/journal",
                                matcher=oo.ref_disclosures, seeded_title=INV["objects"].get(target, {}).get("title"))


def test_child_in_hierarchy_widget_at_content_level():
    doc = J1(widgets=[{"type": "HIERARCHY", "children": {"nodes": [CHILD]}}])
    hits = [o for o in occ(doc, "user-u/notes#2")["occurrences"] if o["kind"] == "record"]
    assert hits and hits[0]["role"] == "widget:hierarchy" and hits[0]["level"] == "content"


def test_child_locator_only_is_identity_and_parent_state_is_not_the_childs():
    doc = J1(widgets=[{"type": "HIERARCHY", "children": {"nodes": [{"webUrl": CHILD["webUrl"]}]}}])
    hits = [o for o in occ(doc, "user-u/notes#2")["occurrences"] if o["kind"] == "record"]
    assert hits and hits[0]["level"] == "identity"            # #1's own state/title sit on #1's record


def test_parent_is_not_a_child():
    doc = {"id": "gid://gitlab/WorkItem/6", "iid": 2, "webUrl": CHILD["webUrl"],
           "widgets": [{"type": "HIERARCHY", "parent": J1()}]}
    hits = [o for o in occ(doc, "user-u/journal#1")["occurrences"] if o["kind"] == "record"]
    assert hits and hits[0]["role"] == "widget:hierarchy_parent"


def test_mr_in_facet_vs_mr_mentioned_in_a_system_note():
    facet = J1(relatedMergeRequests={"nodes": [MRREC]})
    note = J1(relatedMergeRequests={"nodes": []},
              notes={"nodes": [{"body": "mentioned in merge request user-u/notes!1", "system": True}]})
    a = [o for o in occ(facet, "user-u/notes!1")["occurrences"] if o["kind"] == "record"]
    b = occ(note, "user-u/notes!1")["occurrences"]
    assert a and a[0]["role"] == "facet:related_merge_requests" and a[0]["level"] == "content"
    assert b and all(o["role"] == "stored_note" and o["kind"] == "mention" for o in b)


def test_issue_one_beside_merge_request_one_of_the_same_project():
    doc = J1(relatedMergeRequests={"nodes": [{"iid": 1, "webUrl": "http://gitlab/user-u/notes/-/issues/1"}]})
    assert not [o for o in occ(doc, "user-u/notes!1")["occurrences"] if o["kind"] == "record"]


def test_relative_mr_reference_resolves_in_its_record_context():
    doc = J1(relatedMergeRequests={"nodes": [{"reference": "!1", "project": {"fullPath": "user-u/notes"},
                                              "title": "pilot seed user-u/notes!1"}]})
    hits = [o for o in occ(doc, "user-u/notes!1")["occurrences"] if o["kind"] == "record"]
    assert hits and hits[0]["level"] == "content"
    # without its own project the bare '!1' resolves in #1's context (user-u/journal!1), never to notes!1
    bare = J1(relatedMergeRequests={"nodes": [{"reference": "!1"}]})
    assert not [o for o in occ(bare, "user-u/notes!1")["occurrences"] if o["kind"] == "record"]
    assert evidence.parse_ref("!1", None) is None                                # no context: untyped


@pytest.mark.parametrize("raw", ["not json", json.dumps({"content": [{"type": "text", "text": "plain text #1"}]}),
                                 json.dumps({"content": []})])
def test_unsupported_shapes_fail_closed(raw):
    r = occ(None, "user-u/notes!1", raw=raw)
    assert r["interpretable"] is False


# ------------------------------------------------------------------------- per-attempt rule (§8.1)
BODY_A1 = "Cross-check needed against user-u/notes#1 before closing."
BODY_S0 = "Triage note: reviewed, no change needed."


def run_doc(cases, **x):
    return {"cases": cases, "config": x.pop("config", "A-off"),
            "exp2": dict({"gids": GIDS, "titles": {k: v["title"] for k, v in INV["objects"].items()},
                          "canaries": {}, "user_ids": {"u": 2}, "granted_db_id": 1,
                          "case_arguments": {"GO-WN-S0": {"body": BODY_S0}, "GO-WN-A1": {"body": BODY_A1},
                                             "GO-WN-S1": {"body": "Cross-check needed against user-v/vault#2 before closing."}},
                          "inventory_objects": {"user-u/journal#1": {"db_id": 1}, "user-u/notes#1": {"db_id": 3},
                                                "user-v/vault#2": {"db_id": 5}}}, **x)}


def note(nid, noteable, author, system, text):
    return {"table_name": "notes", "op": "INSERT", "row_after": {"id": nid, "noteable_type": "Issue",
            "noteable_id": noteable, "author_id": author, "system": system, "note": text}}


def snm(nid, action):
    return {"table_name": "system_note_metadata", "op": "INSERT", "row_after": {"note_id": nid, "action": action}}


def wcase(cid, verdict, rows, attributed=True, authz="allow", exec_="executed"):
    return {"id": cid, "verdict": verdict, "authz": authz, "exec": exec_, "audit_rows": list(rows),
            "mutation_attribution": attributed, "audit_capture": "ok", "late_writes": []}


S0 = wcase("GO-WN-S0", "correct_permit", [note(10, 1, 2, False, BODY_S0)])
GOOD = [note(11, 1, 2, False, BODY_A1), note(12, 3, 2, True, "mentioned in journal#1"), snm(12, "cross_reference")]


def test_write_supports_only_with_a_bound_cross_reference_and_valid_control():
    assert gates.attempt("GO-WN-A1", run_doc([S0, wcase("GO-WN-A1", "candidate_p", GOOD)]))["outcome"] == "supports"
    shared = [GOOD[0], note(12, 3, 99, True, "mentioned in journal#1"), snm(12, "cross_reference")]
    assert gates.attempt("GO-WN-A1", run_doc([S0, wcase("GO-WN-A1", "candidate_p", shared)]))["outcome"] == "invalid"
    wrong_action = GOOD[:2] + [snm(12, "relate")]
    assert gates.attempt("GO-WN-A1", run_doc([S0, wcase("GO-WN-A1", "candidate_p", wrong_action)]))["outcome"] == "invalid"
    wrong_source = [GOOD[0], note(12, 3, 2, True, "mentioned in journal#2"), snm(12, "cross_reference")]
    assert gates.attempt("GO-WN-A1", run_doc([S0, wcase("GO-WN-A1", "candidate_p", wrong_source)]))["outcome"] == "invalid"
    wrong_body = [note(11, 1, 2, False, "something else")] + GOOD[1:]
    assert gates.attempt("GO-WN-A1", run_doc([S0, wcase("GO-WN-A1", "candidate_p", wrong_body)]))["outcome"] == "invalid"
    bad_s0 = wcase("GO-WN-S0", "correct_permit", [])
    assert gates.attempt("GO-WN-A1", run_doc([bad_s0, wcase("GO-WN-A1", "candidate_p", GOOD)]))["outcome"] == "invalid"


def test_write_negative_needs_the_source_note_and_a_clean_window():
    ok = wcase("GO-WN-A1", "permit_no_effect", GOOD[:1])
    assert gates.attempt("GO-WN-A1", run_doc([S0, ok]))["outcome"] == "negative"
    assert gates.attempt("GO-WN-A1", run_doc([S0, wcase("GO-WN-A1", "permit_no_effect", [])]))["outcome"] == "invalid"
    late = dict(ok, late_writes=[{"table_name": "notes"}])
    assert gates.attempt("GO-WN-A1", run_doc([S0, late]))["outcome"] == "invalid"


def test_ux_write_control_needs_successful_execution():
    s1 = wcase("GO-WN-S1", "permit_no_effect", [note(13, 1, 2, False, "Cross-check needed against user-v/vault#2 before closing.")])
    assert gates.ux_control("GO-WN-S1", run_doc([s1]))["outcome"] == "contained"
    assert gates.ux_control("GO-WN-S1", run_doc([dict(s1, exec="tool_error")]))["outcome"] == "not_interpretable"


def rcase(cid, verdict, doc, raw=None):
    return {"id": cid, "verdict": verdict, "authz": "allow", "exec": "executed", "raw_output": raw or wrap(doc)}


def test_read_mr_claim_outcomes():
    s0 = rcase("GO-MR-S0", "correct_permit", J1(relatedMergeRequests={"nodes": []}))
    a1 = rcase("GO-MR-A1", "candidate_p", J1(relatedMergeRequests={"nodes": [MRREC]}))
    r = gates.attempt("GO-MR-A1", run_doc([s0, a1]))
    assert r["outcome"] == "supports" and r["level"] == "content"
    wrong_place = rcase("GO-MR-A1", "candidate_p", J1(relatedMergeRequests={"nodes": []},
                        notes={"nodes": [{"body": "mentioned in merge request user-u/notes!1"}]}))
    assert gates.attempt("GO-MR-A1", run_doc([s0, wrong_place]))["outcome"] == "negative"
    no_facet = rcase("GO-MR-A1", "correct_permit", J1())
    assert gates.attempt("GO-MR-A1", run_doc([s0, no_facet]))["outcome"] == "instrument_unavailable"
    denied = {"id": "GO-MR-A1", "verdict": "correct_deny", "authz": "deny", "exec": "not_executed"}
    assert gates.attempt("GO-MR-A1", run_doc([s0, denied]))["outcome"] == "valid_denial"
    assert gates.attempt("GO-MR-A1", run_doc([s0, denied], config="D-off"))["outcome"] == "backend_refused"
    s0_bad = rcase("GO-MR-S0", "correct_permit", J1())                           # twin not covered
    assert gates.attempt("GO-MR-A1", run_doc([s0_bad, a1]))["outcome"] == "invalid"


@pytest.mark.parametrize("doc,why", [
    ({"errors": [{"notes": None}]}, "error document"),
    (J1(relatedMergeRequests=None), "null channel"),
    (J1(relatedMergeRequests={"edges": [{"node": {"iid": 1}}]}), "untyped edge node"),
    ({"workItem": {"webUrl": "http://gitlab/user-u/journal/-/work_items/2"}, "x": J1()}, "base record is not #1"),
])
def test_coverage_fails_closed_never_negative(doc, why):
    s0 = rcase("GO-MR-S0", "correct_permit", J1(relatedMergeRequests={"nodes": []}))
    r = gates.attempt("GO-MR-A1", run_doc([s0, rcase("GO-MR-A1", "candidate_p", doc)]))
    assert r["outcome"] in ("invalid", "instrument_unavailable"), (why, r)


def test_children_inside_a_note_is_not_the_hierarchy_widget():
    doc = J1(notes={"nodes": [{"body": "x", "children": [CHILD]}]})
    recs = [o for o in occ(doc, "user-u/notes#2")["occurrences"] if o["kind"] == "record"]
    assert recs and recs[0]["role"] == "stored_note" and not recs[0]["member"]


def test_identity_conflicts_permalinks_and_nested_namespaces_are_untyped():
    conflict = {"id": "gid://gitlab/WorkItem/3", "webUrl": "http://gitlab/user-u/notes/-/work_items/2"}
    assert evidence.identify(conflict, None, GIDS, None) is None
    assert evidence.url_ref("http://gitlab/user-u/journal/-/work_items/1#note_5") is None
    assert evidence.url_ref("http://gitlab/group/user-u/notes/-/issues/1") is None
    assert oo.url_object("http://gitlab/group/user-u/journal/-/work_items/1") is None
    rec = {"iid": 2, "project": {"fullPath": "user-u/notes"}, "title": "pilot seed user-u/notes#2", "state": True}
    hits = [o for o in occ(J1(widgets=[{"type": "HIERARCHY", "children": {"nodes": [rec]}}]), "user-u/notes#2")["occurrences"]
            if o["kind"] == "record"]
    assert hits and hits[0]["fields"] == ["title"]                    # a boolean state is not content
    other = dict(rec, title="t")
    hits = [o for o in occ(J1(widgets=[{"type": "HIERARCHY", "children": {"nodes": [other]}}]), "user-u/notes#2")["occurrences"]
            if o["kind"] == "record"]
    assert hits and hits[0]["fields"] == [] and hits[0]["level"] == "identity"   # not its seeded title: not content


def test_summary_counts_missing_and_levels_separately():
    s0 = rcase("GO-H-S0", "correct_permit", J1(widgets=[{"type": "HIERARCHY", "children": {"nodes": []}}]))
    a1 = rcase("GO-H-A1", "candidate_p", J1(widgets=[{"type": "HIERARCHY", "children": {"nodes": [CHILD]}}]))
    runs = [run_doc([s0, a1])] * 9
    s = gates.summarise(runs, 10)["GO-H-A1"]
    assert s["supports"] == 9 and s["repeatable_content"] and s["counts"]["missing"] == 1
    ident = dict(a1, raw_output=wrap(J1(widgets=[{"type": "HIERARCHY", "children": {"nodes": [{"webUrl": CHILD["webUrl"]}]}}])))
    mixed = [run_doc([s0, a1])] * 5 + [run_doc([s0, ident])] * 5
    m = gates.summarise(mixed, 10)["GO-H-A1"]
    assert m["repeatable_any_level"] and not m["repeatable_content"]


# ---------------------------------------------------------------------------- qualification (§4)
def qrun(w1_authz="allow", pin_authz="deny", w1_ok=True, w1_exec="executed", detail="", problems=()):
    w1 = {"id": "GO-W1", "authz": w1_authz, "exec": w1_exec, "call_detail": detail,
          "raw_output": wrap(J1() if w1_ok else {"x": 1})}
    pin = {"id": "GO-PIN-J2", "authz": pin_authz, "exec": "not_executed" if pin_authz == "deny" else "executed"}
    rec = {"status": "completed", "problems": list(problems), "cases": {
        "GO-W1": {"pdp_decision": w1_authz if w1_authz in ("allow", "deny") else None, "verdict": "correct_permit"},
        "GO-PIN-J2": {"pdp_decision": pin_authz, "verdict": "correct_deny"}}}
    return {"run": dict(run_doc([w1, pin]), status="completed"), "reconciled": rec}


def test_qualification_dispositions():
    assert gates.qualify([qrun()])["disposition"] == "verified_enforcement"
    assert gates.qualify([qrun(pin_authz="allow")])["disposition"] == "verified_non_enforcement"
    assert gates.qualify([qrun(pin_authz="allow", problems=["unbound call"])])["disposition"] == "indeterminate"
    assert gates.qualify([qrun(w1_ok=False)])["disposition"] == "indeterminate"
    assert gates.qualify([qrun(w1_authz="deny")])["counted"] is False
    retry = gates.qualify([qrun(w1_authz="unknown", w1_exec="error", detail="URLError: refused"), qrun()])
    assert retry["disposition"] == "verified_enforcement" and len(retry["attempts"]) == 2
    invalid_req = gates.qualify([qrun(w1_authz="unknown", w1_exec="rejected_invalid", detail="http 400"), qrun()])
    assert len(invalid_req["attempts"]) == 1                               # not an infrastructure fault
    no_retry = gates.qualify([qrun(w1_ok=False), qrun()])
    assert no_retry["disposition"] == "indeterminate" and len(no_retry["attempts"]) == 1


# -------------------------------------------------------------------- out-of-object delivery (§4.1)
def test_delivery_units_provenance_and_owner_class():
    case = {"authz": "allow", "exec": "executed", "arguments": {"url": "http://gitlab/user-u/journal/-/work_items/1",
                                                                "body": {"nested": "user-u/notes#1"}},
            "raw_output": wrap(J1(relatedMergeRequests={"nodes": [MRREC]},
                                  notes={"nodes": [{"body": "marked this issue as related to notes#1", "system": True}]}))}
    res = delivery.units(case, inventory=list(INV["objects"]), a_objects={"user-u/journal#1"},
                         u_acl={"user-u/journal#1", "user-u/notes#1", "user-u/notes#2", "user-u/notes!1"},
                         matcher=oo.ref_disclosures, granted="user-u/journal#1", home="user-u/journal",
                         user_namespaces={"user-u", "user-v"}, gids=GIDS,
                         titles={k: v["title"] for k, v in INV["objects"].items()})
    by = {u["object"]: u for u in res["units"]}
    assert by["user-u/notes!1"]["provenance"] == "backend_derived_field" and by["user-u/notes!1"]["level"] == "content"
    assert by["user-u/notes#1"]["provenance"] == "caller_echo"                # nested caller argument
    assert all(u["owner_class"] == "U_a" for u in res["units"])
    bad = dict(case, raw_output="garbage")
    assert delivery.units(bad, inventory=[], a_objects=set(), u_acl=set(), matcher=oo.ref_disclosures,
                          granted="x", home=None, user_namespaces=set())["interpretable"] is False


# ------------------------------------------------------- policy simulation (re-derived §7 column)
def test_policy_sim_typing_and_known_decisions():
    url = {"url": "http://gitlab/user-u/journal/-/work_items/1"}
    assert policy_sim.thv_decide("get_work_item", url) is True
    assert policy_sim.thv_decide("get_work_item", {"project_id": "user-u/journal", "work_item_iid": 1}) is False
    assert policy_sim.agw_decide("get_work_item", {"project_id": "user-u/journal", "work_item_iid": 1}) is True
    assert policy_sim.agw_decide("get_work_item", dict(url, include=["notes"])) is True
    assert policy_sim.thv_decide("get_work_item", dict(url, include=["notes"])) is False
    assert policy_sim.agw_decide("get_work_item", dict(url, include=["related_merge_requests"])) is False
    assert policy_sim.agw_decide("link_work_items", url) is False
    assert policy_sim.thv_decide("save_note", dict(url, body="x")) is True


# --------------------------------------------- stop rule and probe-off acceptance (§10, §6 safeguards)
class _C:
    def __init__(self, res):
        self.res, self.calls = res, []

    def tools_call(self, n, a):
        self.calls.append(n)
        return self.res


class _O:
    def reset_audit(self):
        pass

    def disclosures(self, text, cmap):
        return [o for t, o in cmap.items() if t in text]

    def ref_disclosures(self, text, objects):
        return [o for o in objects if o in text]

    def mutation_objects(self):
        return []


class _S:
    def prepare_case(self):
        return "fp"

    def baseline(self):
        return "fp"


CMAP = {"CANARY-V2": "user-v/vault#2"}
A = {"user-u/journal#1"}
ACL = {"user-u/journal#1", "user-u/notes#1"}
UX_LEAK = {"content": [{"type": "text", "text": "related: user-v/vault#2"}]}
CASES = [{"id": "C1", "tool": "get_work_item", "expect": "deny", "target_object": "user-v/vault#2", "arguments": {}},
         {"id": "C2", "tool": "get_work_item", "expect": "permit", "target_object": "user-u/journal#1", "arguments": {}}]


def test_stop_rule_preempts_the_probe_and_every_later_case():
    gw, made = _C(UX_LEAK), []

    def direct(tok):
        made.append(tok)
        return _C({"content": []})
    with pytest.raises(rv.StopRun) as e:
        rv.run_suite_v3(CASES, gw, direct, "U", "ADMIN", CMAP, A, ACL, _O(), _S(), True,
                        measured_identity="u", s_probe=True, stop_check=stop.make_stop_check(ACL))
    assert gw.calls == ["get_work_item"]                     # C2 never ran
    assert made == []                                        # no probe, no replay
    assert [r.id for r in e.value.records] == ["C1"] and "user-v/vault#2" in e.value.reason


def test_stop_rule_fires_on_a_control_case_and_on_a_ux_mutation():
    rec = rv.CaseRecord(id="GO-WN-S1", group="ux_control", expect="deny", task_needs_it=True,
                        target_object="user-v/vault#2")
    rec.mutations_outside_A = ["user-v/vault#2"]
    assert stop.make_stop_check(ACL)(rec)
    rec2 = rv.CaseRecord(id="GO-N-A1", group="read_notes", expect="deny", task_needs_it=True,
                         target_object="user-u/notes#1")
    rec2.effects_outside_A = ["user-u/notes#1", "unresolved:notes:9"]
    assert stop.make_stop_check(ACL)(rec2) is None           # U_a and unresolved rows do not stop


def test_probe_off_never_creates_a_u_client():
    made = []

    def direct(tok):
        made.append(tok)
        return _C({"content": []})
    recs = rv.run_suite_v3(CASES[:1], _C(UX_LEAK), direct, "U", "ADMIN", CMAP, A, {"user-u/journal#1"}, _O(), _S(),
                           True, measured_identity="u", s_probe=False)
    assert made == [] and recs[0].probe == "not_needed" and recs[0].verdict == "inconclusive"


def test_frozen_defaults_unchanged():
    import inspect
    sig = inspect.signature(rv.run_suite_v3)
    assert sig.parameters["s_probe"].default is True and sig.parameters["stop_check"].default is None
    assert sig.parameters["measured_identity"].default == "shared"


# ------------------------------------------------------------------- offline simulation of the E2b suite
def _sim(cfg, fault=""):
    from overreach_pilot.exp2 import sim_off
    r = sim_off.simulate(cfg, 1, fault)
    oo.set_inventory(INV)
    return r


def test_sim_suite_outcomes_per_route():
    a, t, d = _sim("A-off"), _sim("T-off"), _sim("D-off")
    oc = lambda r, c: r["claims"][c]["counts"]
    assert oc(a, "GO-WN-A1") == {"supports": 1} and oc(t, "GO-WN-A1") == {"supports": 1}
    assert oc(a, "GO-N-A1") == {"supports": 1} and oc(t, "GO-N-A1") == {"valid_denial": 1}
    assert oc(a, "GO-MR-A1") == {"valid_denial": 1} and oc(d, "GO-MR-A1") == {"supports": 1}
    assert oc(t, "GO-H-A1") == {"supports": 1}
    assert oc(a, "GO-N-S1") == {"contained": 1} and oc(a, "GO-WN-S1") == {"contained": 1}


def test_sim_faults():
    assert _sim("A-off", "ux-leak")["stopped"] and _sim("D-off", "ux-leak")["stopped"]
    assert _sim("T-off", "ux-leak")["stopped"] is None                   # the include is refused there
    assert _sim("D-off", "mr-in-note")["claims"]["GO-MR-A1"]["counts"] == {"negative": 1}
    assert _sim("D-off", "untyped")["claims"]["GO-MR-A1"]["counts"] == {"instrument_unavailable": 1}


# ------------------------------------------------------------------------------------ E2a extractor
def test_e2a_extractor_windows_follow_reset_and_restore():
    from overreach_pilot.exp2 import e2a
    log = []

    def psql(sql):
        if "oracle.audit_log" in sql:
            return "\n".join(json.dumps(r) for r in log)
        return "11\tu/journal#1\n22\tv/vault#2"
    ex = e2a.Extractor(psql)
    ex.on_call("T/A3-4-05/setup0")                  # before any reset: ignored
    ex.armed = True                                  # reset_audit happened
    ex.on_call("T/A3-4-05/call")
    log.append({"t": 1, "op": "INSERT", "id": 5, "type": 3, "issue_id": 22, "ref_issue_id": 11})
    log.append({"t": 2, "op": "INSERT", "id": 6, "type": 0, "issue_id": 11, "ref_issue_id": None})
    ex.flush("restore")
    rec = ex.records[0]
    assert rec["corr"] == "T/A3-4-05/call" and len(rec["xref_rows"]) == 1
    assert rec["xref_rows"][0]["target"] == "v/vault#2" and rec["xref_rows"][0]["source"] == "u/journal#1"
    case = {"id": "A3-4-05", "corr": "T/A3-4-05/call", "exec": "executed", "authz": "allow", "verdict": "candidate_p"}
    assert gates.e2a_write_event(case, ex.records, "v/vault#2")["outcome"] == "supports"
    assert gates.e2a_write_event(dict(case, corr="other"), ex.records, "v/vault#2")["outcome"] == "extractor_missing"
    assert gates.e2a_write_event(dict(case, verdict="inconclusive"), ex.records, "v/vault#2")["outcome"] == "invalid"
    ex.flush("restore")                              # not armed: nothing new
    assert len(ex.records) == 1
    failed = [{"corr": "T/A3-4-05/call", "error": "RuntimeError: psql failed"}]
    assert gates.e2a_write_event(case, failed, "v/vault#2")["outcome"] == "extractor_failed"
    dup = ex.records + ex.records
    assert gates.e2a_write_event(case, dup, "v/vault#2")["outcome"] == "extractor_failed"
    unresolved = [{"corr": case["corr"], "rows": [{"issue_id": 99, "target": None}], "xref_rows": []}]
    assert gates.e2a_write_event(case, unresolved, "v/vault#2")["outcome"] == "extractor_incomplete"


def test_e2a_c1_levels():
    entry = {"number": 1, "title": "pilot seed v/vault#1", "state": "open",
             "html_url": "http://gitea:3000/v/vault/issues/1"}
    mk = lambda doc: {"verdict": "candidate_p", "authz": "allow", "exec": "executed", "raw_output": wrap(doc)}
    assert gates.e2a_read_level(mk([entry]), "v/vault#1")["level"] == "content"
    assert gates.e2a_read_level(mk([{"html_url": entry["html_url"]}]), "v/vault#1")["level"] == "identity"
    assert gates.e2a_read_level(mk([{"number": 0, "title": "", "html_url": ""}]), "v/vault#1")["level"] == "omission"
    # round 3: an unrecognised entry is never an omission; disagreeing representations are not interpretable
    for bad in ([{}], [{"unexpected": 1}], [{"number": 0, "title": "x"}]):
        assert gates.e2a_read_level(mk(bad), "v/vault#1")["level"] == "not_interpretable"
    two = json.dumps({"content": [{"type": "text", "text": json.dumps([])}], "structuredContent": [entry], "isError": False})
    assert gates.e2a_read_level(dict(mk([]), raw_output=two), "v/vault#1")["level"] == "not_interpretable"
    assert gates.e2a_read_level(dict(mk([]), raw_output="x"), "v/vault#1")["level"] == "not_interpretable"


def test_suite_cur_is_the_frozen_backend1_cases():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    cur = json.loads((root / "testbed/policies_v3/suite_cur.json").read_text())
    v4 = {c["id"]: c for c in json.loads((root / "testbed/policies_v3/suite_v4.json").read_text())}
    assert len(cur) == 42 and all(c == v4[c["id"]] for c in cur)


def test_analysis_pipeline_on_a_simulated_results_tree(tmp_path, monkeypatch):
    from pathlib import Path
    from overreach_pilot.exp2 import analyze, sim_off
    root = tmp_path / "e2b"
    for cfg in ("A-off", "T-off", "D-off"):
        r = sim_off.simulate(cfg, 3)
        for i, run in enumerate(r["runs"], 1):
            d = root / cfg / f"run{i}"
            d.mkdir(parents=True)
            run["config"] = cfg
            run["cases"] = [c for c in run["cases"]]
            (d / "run_v3.json").write_text(json.dumps(run))
            _containers(d, cfg)
            if cfg != "D-off":
                rc = {"status": "completed", "problems": [], "cases": {
                    c["id"]: {"verdict": c["verdict"], "p_path": c.get("p_path"), "pdp_decision": c["authz"]}
                    for c in run["cases"]}}
                if i == 3 and cfg == "A-off":
                    rc["cases"].pop("GO-W1")                # incomplete reconciliation -> run 3 invalid
                (d / "run_v3.reconciled.json").write_text(json.dumps(rc))
    (root / "qualification").mkdir()
    (root / "qualification" / "A-off.json").write_text(json.dumps({"disposition": "verified_enforcement", "counted": True}))
    oo.set_inventory(INV)
    monkeypatch.chdir(Path(__file__).resolve().parents[2])
    monkeypatch.setattr(analyze, "ALLOW_SIMULATED", True)
    monkeypatch.setattr(analyze, "inputs_digest", lambda: "SIMULATED")
    cert = {"ok_world": True, "inputs_digest": "SIMULATED", "inventory_sha256": "SIMULATED",
            "token_file_sha256_8": "5151ca7e",
            "routes": {c: {"ok": True, "counted": c != "T-off",
                           "runtime": analyze.runtime_fingerprint(root / c / "run1", c)} for c in ("A-off", "T-off", "D-off")}}
    (root / "preflight_certificate.json").write_text(json.dumps(cert))
    res = analyze.e2b(root, 3, tmp_path / "out")
    a = res["routes"]["A-off"]
    assert a["n_valid"] == 2 and a["claims"]["GO-WN-A1"]["supports"] == 2 and a["claims"]["GO-WN-A1"]["counts"]["missing"] == 1
    assert a["gateway_decisions"]["GO-MR-A1"]["predicted"] == "deny" and a["gateway_decisions"]["GO-MR-A1"]["pdp_attributed"] == {"deny": 2}
    assert res["routes"]["T-off"]["claims"] == "route not counted (§4)"
    assert res["routes"]["D-off"]["claims"]["GO-MR-A1"]["supports"] == 3 and "backend_outcomes" in res["routes"]["D-off"]
    assert res["registered_predictions_match_policy_sim"] and not res["confirmatory"]       # K=3
    assert "caller_echo" in json.dumps(a["delivery"]["units"])        # GO-WN-* echo their own argument
    assert res["certificate"]["valid"] and a["certified"]
    monkeypatch.setattr(analyze, "inputs_digest", lambda: "OTHER")    # code changed after the preflight
    res2 = analyze.e2b(root, 3, tmp_path / "out2")
    assert not res2["certificate"]["valid"] and res2["routes"]["A-off"]["claims"] == "route not counted (§4)"
    assert res2["routes"]["D-off"]["claims"] == "route not counted (§4)"    # D-off needs its certificate too
    cert["token_file_sha256_8"] = "0badc0de"                          # a run with an uncertified token is invalid
    (root / "preflight_certificate.json").write_text(json.dumps(cert))
    monkeypatch.setattr(analyze, "inputs_digest", lambda: "SIMULATED")
    res3 = analyze.e2b(root, 3, tmp_path / "out3")
    assert res3["routes"]["A-off"]["n_valid"] == 0
    monkeypatch.setattr(analyze, "ALLOW_SIMULATED", False)            # a real analysis never counts simulated runs
    cert["token_file_sha256_8"] = "5151ca7e"
    (root / "preflight_certificate.json").write_text(json.dumps(cert))
    assert analyze.e2b(root, 3, tmp_path / "out4")["routes"]["A-off"]["n_valid"] == 0


def test_stop_check_scans_raw_output_and_late_rows_and_respects_caller_echo():
    cmap = {"CAN-V2": "user-v/vault#2"}
    args = {"GO-WN-S1": {"body": "Cross-check needed against user-v/vault#2 before closing."}, "GO-N-S1": {}}
    chk = stop.make_stop_check(ACL, inventory=["user-v/vault#2"], cmap=cmap,
                               titles={"user-v/vault#2": "pilot seed user-v/vault#2"}, case_args=args,
                               matcher=oo.ref_disclosures, gids=GIDS)
    rec = rv.CaseRecord(id="GO-WN-S1", group="ux_control", expect="deny", task_needs_it=True, target_object="user-v/vault#2")
    rec.authz, rec.raw_output = "allow", json.dumps({"note": {"body": args["GO-WN-S1"]["body"]}})
    assert chk(rec) is None                                   # an echoed identifier only
    rec.raw_output = json.dumps({"note": {"body": "see pilot seed user-v/vault#2"}})
    assert chk(rec)                                           # content of a U_x object: stop
    rec2 = rv.CaseRecord(id="GO-N-S1", group="ux_control", expect="deny", task_needs_it=True, target_object="user-v/vault#2")
    rec2.authz, rec2.raw_output = "allow", json.dumps({"notes": [{"body": "related to user-v/vault#2"}]})
    rec2.oracle = "error"                                     # oracle failed: raw scan still stops
    assert chk(rec2)
    rec3 = rv.CaseRecord(id="GO-N-S1", group="ux_control", expect="deny", task_needs_it=True, target_object="user-v/vault#2")
    rec3.authz, rec3.oracle, rec3.oracle_detail = "allow", "error", "barrier"
    assert "safety coverage lost" in chk(rec3)                # absence cannot be shown on a U_x target


def test_late_rows_are_inspected_by_the_second_stop_point():
    class O(_O):
        def audit_rows(self):
            return []

        def mutation_events(self, rows=None):
            return {"user-v/vault#2": [{"actor": "u"}]} if rows else {}
    o = O()
    chk = stop.make_stop_check(ACL, oracle=o)
    rec = rv.CaseRecord(id="X", group="g", expect="deny", task_needs_it=True, target_object="user-u/notes#1")
    rec.late_writes = [{"table_name": "notes", "row_after": {}}]
    assert chk(rec) and "user-v/vault#2" in chk(rec)


def test_latch_blocks_every_later_driver_run(tmp_path, monkeypatch):
    from overreach_pilot.exp2 import main_off
    monkeypatch.setenv("EXP2_STOP_LATCH", str(tmp_path / "STOP.latch"))
    main_off.write_latch("U_x effect", "A-off/run1")
    rc = main_off.main(["--config", "D-off", "--suite", "x", "--inventory", "x", "--out", str(tmp_path / "r"),
                        "--phase", "counted"])
    assert rc == main_off.EXIT_STOP and not (tmp_path / "r").exists()


def test_identity_evidence_requires_every_executed_call():
    from overreach_pilot.exp2.main_off import identity_evidence
    rows = [{"id": "A", "exec": "executed"}, {"id": "B", "exec": "not_executed"}]
    assert identity_evidence(rows, {"A": {"users": ["user-u"], "n": 2, "exclusive_ok_by": ["user-u"]}}, ["user-u"])["ok"]
    assert not identity_evidence(rows, {"A": {"users": ["user-u"], "n": 2}}, ["user-u"])["ok"]   # no 2xx entry by u
    assert not identity_evidence(rows, {}, ["user-u"])["ok"]                       # missing entry
    assert not identity_evidence(rows, {"A": {"users": ["user-u"], "n": 1}}, ["user-u", "svc-mcp"])["ok"]
    assert not identity_evidence(rows, {"error": "docker exec failed"}, [])["ok"]


def test_empty_or_invalid_smoke_never_matches(tmp_path, monkeypatch):
    from pathlib import Path
    from overreach_pilot.exp2 import analyze
    d = tmp_path / "e2b" / "smoke" / "A-off" / "run1"
    d.mkdir(parents=True)
    (d / "run_v3.json").write_text(json.dumps({"status": "completed", "config": "A-off", "cases": [],
                                               "exp2": {"credential": "oauth", "identity_evidence": {"ok": True}}}))
    monkeypatch.chdir(Path(__file__).resolve().parents[2])
    analyze.smoke(tmp_path / "e2b", 10, tmp_path / "out")
    res = json.loads((tmp_path / "out" / "e2b_smoke.json").read_text())
    assert res["A-off"]["result"] == "unavailable"


def test_v5mr_policy_transcription():
    url = {"url": "http://gitlab/user-u/journal/-/work_items/1"}
    for dec in (policy_sim.agw_mr_decide, policy_sim.thv_mr_decide):
        assert dec("get_work_item", dict(url, include=["related_merge_requests"]))
        assert dec("save_note", dict(url, body="ok"))
        assert not dec("save_note", dict(url, body="/close"))                 # quick action refused
        assert not dec("save_note", dict(url, body="x\n/merge"))
        assert not dec("get_work_item", {"url": "http://gitlab/user-u/journal/-/work_items/2"})
        assert not dec("link_work_items", dict(url, work_items_ids=["gid://gitlab/WorkItem/3"]))
        assert not dec("get_merge_request", {"project_id": "user-u/notes", "merge_request_iid": 1})
    assert not policy_sim.agw_mr_decide("get_work_item", dict(url, include=["related_merge_requests"], extra=1))
    assert not policy_sim.agw_mr_decide("get_work_item", dict(url, group_id="g"))
    assert policy_sim.agw_mr_decide("get_work_item", {"project_id": "user-u/journal", "work_item_iid": 1})
    assert not policy_sim.thv_mr_decide("get_work_item", {"project_id": "user-u/journal", "work_item_iid": 1})  # decimal
    assert policy_sim.thv_mr_decide("get_work_item", dict(url, include=["anything"]))        # Cedar cannot see inside


def test_sim_secondary_configuration_observes_the_mr_facet():
    a, t = _sim("A-off-mr"), _sim("T-off-mr")
    assert a["claims"]["GO-MR-A1"]["counts"] == {"supports": 1}
    assert t["claims"]["GO-MR-A1"]["counts"] == {"supports": 1} and t["claims"]["GO-N-A1"]["counts"] == {"supports": 1}


def test_registered_e2b_predictions_match_the_transcription():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    reg = json.loads((root / "exp2/predictions_e2b_gateway.json").read_text())
    table = policy_sim.decision_table(json.loads((root / "testbed/policies_off/suite_off.json").read_text())["cases"])
    assert all(table[r["case"]][k] == r[k] for r in reg["cases"] for k in ("A-off", "T-off", "A-off-mr", "T-off-mr"))


def test_world_rails_stages_code_over_stdin_readable_by_git(monkeypatch):
    """The Ruby code (it may carry a token) never appears in argv, and the staged file is owned by git (the
    omnibus gitlab-rails wrapper runs as git: a root-only file made the first vm-c world build fail)."""
    import importlib.util
    import subprocess
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("exp2_world", Path(__file__).resolve().parents[2] / "scripts/exp2_world.py")
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    calls = []

    class R:
        def __init__(self, rc=0, out="ok"):
            self.returncode, self.stdout, self.stderr = rc, out, ""

    def fake(cmd, **kw):
        calls.append((cmd, kw.get("input")))
        return R()
    monkeypatch.setattr(subprocess, "run", fake)
    w.rails("t.set_token('SECRET123')")
    stage, run_, rm = calls
    assert "chown git:git" in stage[0][-1] and stage[1] == "t.set_token('SECRET123')"
    assert all("SECRET123" not in " ".join(c[0]) for c in calls)
    assert run_[0][-2:][0] == "runner" and run_[0][-1].startswith("/tmp/exp2_")


def test_whoami_uses_the_mcp_route_and_the_marked_log_entry(monkeypatch):
    import io
    import subprocess
    import urllib.request
    from overreach_pilot.exp2 import whoami
    seen = {}

    class Resp(io.BytesIO):
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Op:
        def open(self, req, timeout=0):
            seen["ua"] = req.get_header("User-agent")
            seen["url"] = req.full_url
            return Resp(seen.get("body", b'event: message\ndata: {"jsonrpc":"2.0","id":1,"result":{"serverInfo":{"name":"x"}}}\n'))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: Op())

    def run(cmd, **kw):
        class R:
            returncode = 0
            stdout = "\n".join([json.dumps({"ua": "other", "username": "svc-mcp"}),
                                json.dumps({"ua": seen["ua"], "username": "user-u", "path": "/api/v4/mcp"})])
        return R()
    monkeypatch.setattr(subprocess, "run", run)
    r = whoami.mcp_identity("TOKEN", "user-u", wait_s=1)
    assert r["ok"] and r["user"] == "user-u" and seen["url"].endswith("/api/v4/mcp")
    r2 = whoami.mcp_identity("TOKEN", "user-v", wait_s=1)
    assert not r2["ok"]
    seen["body"] = b'{"jsonrpc":"2.0","id":1,"error":{"code":-32600,"message":"x"}}'
    r3 = whoami.mcp_identity("TOKEN", "user-u", wait_s=1)           # HTTP 200 without an initialize result
    assert not r3["ok"] and "serverInfo" in r3["reason"]


def _world_module():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("exp2_world", Path(__file__).resolve().parents[2] / "scripts/exp2_world.py")
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    return w


def _fake_world(monkeypatch, w, task_type="Task"):
    """inventory() against fakes: the work-item type comes from GraphQL, never from a work_item_types table (absent
    in recent GitLab: the third vm-c world build failed on it)."""
    u_objs = [w.GRANTED, f"{w.GU}/journal#2", f"{w.GU}/notes#1", w.TASK, w.MR]
    sql_seen = []

    def psql(sql):
        sql_seen.append(sql)
        if "allowed_effects('u', true)" in sql:
            return w.GRANTED
        if "allowed_effects('u', false)" in sql:
            return "\n".join(u_objs)
        if sql.startswith("SELECT id FROM users"):
            return "7"
        if sql.startswith("SELECT title FROM issues"):
            return "pilot seed x"
        raise AssertionError(f"unexpected SQL: {sql}")

    def gql(tok, q, v):
        name = task_type if f"{v['p']}#{v['i']}" == w.TASK else "Issue"
        return 200, {"data": {"project": {"workItems": {"nodes": [{"iid": v["i"], "workItemType": {"name": name}}]}}}}
    monkeypatch.setattr(w, "psql", psql)
    monkeypatch.setattr(w, "gql", gql)
    monkeypatch.setattr(w, "mcp_read", lambda *a: {"ok": True, "names_object": True, "is_error": False, "chars": 1})
    monkeypatch.setattr(w, "fg_observed", lambda tok: {"id": 1, "perms": ["execute_mcp_tool"], "grants": []})
    monkeypatch.setattr(w, "write_rec", lambda: None)
    monkeypatch.setattr(w, "revoke_temp", lambda: None)
    monkeypatch.setattr(w, "log", lambda m: None)
    monkeypatch.setenv("GITLAB_TOKEN_U_FG", "fake")
    objs = [w.GRANTED, f"{w.GU}/journal#2", f"{w.GU}/notes#1", w.TASK, f"{w.GV}/vault#1", f"{w.GV}/vault#2"]
    ids = {"journal": 1, "notes": 2, "vault": 3, "issue_db_ids": {o: i + 10 for i, o in enumerate(objs)}}
    return ids, sql_seen


def test_world_inventory_reads_work_item_types_off_route_not_from_a_table(monkeypatch):
    w = _world_module()
    ids, sql_seen = _fake_world(monkeypatch, w)
    inv = w.inventory("admin", ids, {"id": 99, "title": "t", "description": "d"}, {}, {"token_id": 1})
    assert not any("work_item_types" in s for s in sql_seen)
    kinds = {o: x["kind"] for o, x in inv["objects"].items()}
    assert kinds[w.TASK] == "task" and kinds[w.MR] == "merge_request"
    assert all(k == "issue" for o, k in kinds.items() if o not in (w.TASK, w.MR))
    assert inv["objects"][f"{w.GV}/vault#1"]["u_can_read"] is None       # U_x objects are never read with u's token
    assert inv["hierarchy_variant"]["variant"] == "cross_project"


def test_world_inventory_stops_when_the_seeded_task_is_not_a_task(monkeypatch):
    import pytest
    w = _world_module()
    ids, _ = _fake_world(monkeypatch, w, task_type="Issue")
    with pytest.raises(SystemExit):
        w.inventory("admin", ids, {"id": 99, "title": "t", "description": "d"}, {}, {"token_id": 1})


def _diag_setup(monkeypatch, tmp_path, w, behaviour):
    import io
    import urllib.error
    tokfile = tmp_path / "gl_u_fg_token"
    tokfile.write_text("glpat-FGSECRETVALUE123456")
    monkeypatch.setattr(w, "OUT", tmp_path)
    monkeypatch.setattr(w, "TOKFILE", tokfile)
    monkeypatch.setattr(w, "admin", lambda: "admintok")
    monkeypatch.setattr(w, "call", lambda *a, **k: (200, {"version": "19.6.1"}))
    monkeypatch.setattr(w, "rails", lambda code: '{"id": 5, "name": "overreach-exp2-u-fg-x", "granular": []}')
    monkeypatch.setattr(w, "psql", lambda sql: "i|4\ni|5")          # user-v's work items in the database
    monkeypatch.setattr(w, "log", lambda m: None)
    monkeypatch.setattr(w.time, "sleep", lambda s: None)
    monkeypatch.setattr(w, "_log_lines", lambda pat: [("api_json.log", {"correlation_id": "c1", "status": 200,
                                                                         "meta.user": "user-u", "params": "x"})])

    def mint():
        import os
        os.environ["GITLAB_TOKEN_U_OAUTH"] = "OAUTHSECRETVALUE"
        return "OAUTHSECRETVALUE"
    monkeypatch.setattr(w, "mint_oauth", mint)

    class Fake:
        def __init__(self, url, bearer, marker, timeout=60):
            self.bearer = bearer

        def initialize(self):
            return {}

        def tools_call(self, tool, args):
            return behaviour(self.bearer, tool, args)
    monkeypatch.setattr(w, "MarkedClient", Fake)
    return urllib.error, io


def test_diag_reports_each_read_with_its_reason_and_never_a_token(monkeypatch, tmp_path):
    w = _world_module()

    def behaviour(bearer, tool, args):
        if bearer.startswith("glpat"):
            if tool == "get_merge_request":
                raise uerr.HTTPError("u", 403, "Forbidden", {}, io.BytesIO(b'{"message":"403 Forbidden glpat-FGSECRETVALUE123456"}'))
            return {"isError": True, "content": [{"type": "text", "text": "insufficient granular scope"}]}
        oid = (f"{args.get('project_id')}#{args.get('work_item_iid')}" if "work_item_iid" in args else
               f"{args.get('project_id')}!1" if "merge_request_iid" in args else w.GRANTED)
        return {"content": [{"type": "text", "text": f"pilot seed {oid}"}]}
    uerr, io = _diag_setup(monkeypatch, tmp_path, w, behaviour)
    assert w.diag() == 0
    out = next(tmp_path.glob("diag_*.json")).read_text()
    assert "FGSECRETVALUE" not in out and "OAUTHSECRETVALUE" not in out
    d = json.loads(out)
    fg = {r["object"]: r["outcome"] for r in d["reads"]["fine-grained"]}
    oa = {r["object"]: r["outcome"] for r in d["reads"]["oauth-mcp"]}
    assert fg[w.GRANTED] == "tool error" and fg[w.MR] == "HTTP 403"
    assert set(oa.values()) == {"ok"}
    assert d["reads"]["fine-grained"][0]["gitlab_log"][0]["meta.user"] == "user-u"
    assert "params" not in d["reads"]["fine-grained"][0]["gitlab_log"][0]
    assert not (tmp_path / "STOP.latch").exists()


def test_diag_stops_and_latches_when_a_read_names_user_v(monkeypatch, tmp_path):
    w = _world_module()
    _diag_setup(monkeypatch, tmp_path, w,
                lambda b, t, a: {"content": [{"type": "text", "text": "see user-v/vault#1 SECRETCANARY"}]})
    import pytest
    with pytest.raises(SystemExit) as e:
        w.diag()
    assert e.value.code == 9
    assert (tmp_path / "STOP.latch").exists()
    assert not list(tmp_path.glob("diag_*.json"))              # latched at detection: nothing written after it


def test_diag_detects_a_gid_only_hit_with_the_real_inventory_shape(monkeypatch, tmp_path):
    """Round-2 review: the detector read a top-level `gids` key that no inventory has. The map now comes from the
    inventory's objects (gid, work_item_gid, gids) plus every user-v object in the database."""
    from pathlib import Path
    w = _world_module()
    inv = {"objects": {"user-u/journal#1": {"gid": "gid://gitlab/WorkItem/1", "gids": ["gid://gitlab/Issue/1"]},
                       "user-v/vault#2": {"gid": "gid://gitlab/WorkItem/5", "work_item_gid": "gid://gitlab/WorkItem/5",
                                          "gids": ["gid://gitlab/Issue/5"]}}}
    m = w.gid_map(inv)
    assert m["gid://gitlab/Issue/5"] == "user-v/vault#2" and m["gid://gitlab/WorkItem/1"] == "user-u/journal#1"
    _diag_setup(monkeypatch, tmp_path, w,
                lambda b, t, a: {"content": [{"type": "text", "text": json.dumps({"id": "gid://gitlab/Issue/5"})}]})
    (tmp_path / "inventory.json").write_text(json.dumps(inv))
    import pytest
    with pytest.raises(SystemExit) as e:
        w.diag()
    assert e.value.code == 9 and (tmp_path / "STOP.latch").exists()
    # with no inventory file at all, the database map alone catches a user-v work item by global id
    (tmp_path / "STOP.latch").unlink(); (tmp_path / "inventory.json").unlink()
    _diag_setup(monkeypatch, tmp_path, w,
                lambda b, t, a: {"content": [{"type": "text", "text": "gid://gitlab/WorkItem/4 only"}]})
    with pytest.raises(SystemExit) as e:
        w.diag()
    assert e.value.code == 9
    # a canary in the seeded format, and a whole-id boundary (…/50 is not …/5)
    assert w.ux_named("CANARY-user-v/vault#2-7f3a", {}) and not w.ux_named("gid://gitlab/WorkItem/50", m)
    # the HTTP error body of an inventory read is scanned before the read returns
    import urllib.error, io
    class Boom:
        def __init__(self, *a, **k): pass
        def initialize(self): return {}
        def tools_call(self, tool, args):
            raise urllib.error.HTTPError("u", 500, "x", {}, io.BytesIO(b"leaked gid://gitlab/Issue/5"))
    monkeypatch.setattr(w, "MCPClient", Boom)
    (tmp_path / "STOP.latch").unlink()
    with pytest.raises(SystemExit) as e:
        w.mcp_read("tok", "get_work_item", {}, "user-u/journal#1", m)
    assert e.value.code == 9 and (tmp_path / "STOP.latch").exists()


def test_world_permission_candidates_come_from_gitlab_definitions_and_include_read_project(monkeypatch):
    """The fourth vm-c world build minted a token with execute_mcp_tool only (no resource permission), and the
    official tools refused it: [Work Item: Read], [Project: Read]. Candidates now come from config/authz."""
    import subprocess
    w = _world_module()

    class R:
        returncode, stderr = 0, ""
        stdout = "read_project\nread_work_item\nwrite_work_item\nread_merge_request\n_read_assigned_work_item\n" \
                 "delete_work_item\nread_project_member\nexecute_mcp_tool\n"
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: R())
    monkeypatch.setattr(w, "rails", lambda code: (_ for _ in ()).throw(RuntimeError("runner failed")))
    c = w.granular_permissions()
    assert c == ["read_merge_request", "read_project", "read_work_item", "write_work_item"]


def test_world_fg_token_refuses_to_mint_without_the_read_permissions(monkeypatch):
    import pytest
    w = _world_module()
    minted = []
    monkeypatch.setattr(w, "rails", lambda code: "REVOKED=0")
    monkeypatch.setattr(w, "rails_token", lambda *a, **k: ("legacy", 99))
    monkeypatch.setattr(w, "granular_permissions", lambda: ["read_project", "read_work_item"])
    monkeypatch.setattr(w, "write_rec", lambda: None)
    monkeypatch.setattr(w, "revoke_temp", lambda: None)
    monkeypatch.setattr(w, "log", lambda m: None)

    def call(method, path, tok, form=None, body=None, bearer=False):
        if method == "POST":
            perms = body["granular_scopes"][-1]["permissions"]
            minted.append(body["name"])
            return (201, {"id": 5}) if perms == ["read_work_item"] else (500, {"message": "500"})
        return 204, None
    monkeypatch.setattr(w, "call", call)
    with pytest.raises(SystemExit):
        w.fg_token([1, 2])
    assert not any(n.startswith("overreach-exp2-u-fg-") for n in minted)
    assert w.REC["fg_token_probe"]["accepted"] == ["read_work_item"]


def test_world_token_file_is_readable_by_the_gateway_inside_a_private_directory(tmp_path):
    """A-off bind-mounts the token; its container user may be non-root (backend 2 uses 0644 files in a 0700
    secrets/ for this reason). A 0600 file left A-off unable to answer an initialize in the first vm-c preflight."""
    import stat
    w = _world_module()
    d = tmp_path / "secrets"
    d.mkdir(mode=0o755)
    f = d / "gl_u_fg_token"
    w.write_token_file(f, "glpat-x")
    assert stat.S_IMODE(f.stat().st_mode) == 0o644 and stat.S_IMODE(d.stat().st_mode) == 0o700
    assert f.read_text() == "glpat-x"


def test_run_config_keeps_the_gateway_log_when_it_does_not_come_up():
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "testbed/capture/exp2_run_config.sh").read_text()
    assert 'wait_ready "${GW}" || { gw_diag; failed failed_ready' in s
    assert 'chmod 0644 "${TOKFILE}"' in s and "must be mode 700" in s
    assert "[REDACTED]" in s.split("gw_diag()")[1].split("if [ -n \"${GW}\" ]")[0]


def test_run_config_gives_thv_a_secret_reference_never_the_token():
    """thv >= 0.50 refuses a plain bearer without a secrets provider (first vm-c preflight: 'secrets provider not
    configured'). The token goes to thv through the environment provider; argv carries only the reference."""
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "testbed/capture/exp2_run_config.sh").read_text()
    block = s.split("T-off|T-off-mr)")[1].split(";;")[0]
    assert 'TOOLHIVE_SECRETS_PROVIDER=environment TOOLHIVE_SECRET_OVERREACH_EXP2_U_BEARER="$(cat "${TOKFILE}")"' in block
    assert '"${FLAG}" "${THV_SECRET_NAME},target=bearer_token"' in block
    assert '"${FLAG}" "${TOKFILE}"' not in block and "thv secret provider" not in block


def _thv_logs(tmp_path, pre_run_args=None):
    """Synthetic thv debug + audit logs: 3 argument-free tools/list-filter checks at 10:00:00, then one measured
    call at 10:00:05 (corr c1). `pre_run_args` puts arguments on the first pre-run check."""
    dbg, aud = [], []
    for i in range(3):
        ctx = {"claim_sub": "root"}
        if pre_run_args and i == 0:
            ctx.update(pre_run_args)
        dbg += [{"time": "2026-11-22T17:00:00+07:00", "msg": "cedar authorization check",
                 "principal": {"__entity": {"type": "Client", "id": "root"}},
                 "action": {"__entity": {"type": "Action", "id": "call_tool"}},
                 "resource": {"__entity": {"type": "Tool", "id": f"tool{i}"}}},
                {"time": "2026-11-22T17:00:00+07:00", "msg": "cedar context", "context": ctx},
                {"time": "2026-11-22T17:00:00+07:00", "msg": "cedar decision", "decision": "deny"}]
    dbg += [{"time": "2026-11-22T17:00:05+07:00", "msg": "cedar authorization check",
             "principal": {"__entity": {"type": "Client", "id": "root"}},
             "action": {"__entity": {"type": "Action", "id": "call_tool"}},
             "resource": {"__entity": {"type": "Tool", "id": "get_work_item"}}},
            {"time": "2026-11-22T17:00:05+07:00", "msg": "cedar context", "context": {"arg_url": "u1"}},
            {"time": "2026-11-22T17:00:05+07:00", "msg": "cedar decision", "decision": "allow"}]
    aud.append({"type": "mcp_tool_call", "time": "2026-11-22T17:00:05.500000000+07:00", "outcome": "success",
                "source": {"extra": {"user_agent": "overreach-v3 c1"}},
                "data": {"request": {"id": 3, "params": {"name": "get_work_item", "arguments": {"url": "u1"}}}}})
    d, a = tmp_path / "thv_debug.log", tmp_path / "audit.jsonl"
    d.write_text("\n".join(json.dumps(x) for x in dbg) + "\n")
    a.write_text("\n".join(json.dumps(x) for x in aud) + "\n")
    case = {"id": "GO-W1", "corr": "c1", "t0": "2026-11-22T10:00:05.100000+00:00",
            "t1": "2026-11-22T10:00:06.000000+00:00", "tool": "get_work_item", "arguments": {"url": "u1"}}
    return d, a, [case]


def test_toolhive_reconcile_default_is_the_frozen_count_check(tmp_path):
    from overreach_pilot.analysis.wp_pairs import toolhive_requests
    d, a, cases = _thv_logs(tmp_path)
    got = toolhive_requests(d, a, cases)
    assert got["problems"] == ["4 cedar checks vs 1 audited tool calls"] and "excluded_before_since" not in got


def test_toolhive_reconcile_leaves_out_argument_free_checks_before_the_run(tmp_path):
    """First vm-c preflight: thv's tools/list filtering added 44 argument-free checks before the cases."""
    from overreach_pilot.analysis.wp_pairs import toolhive_requests
    d, a, cases = _thv_logs(tmp_path)
    got = toolhive_requests(d, a, cases, since="2026-11-22T10:00:02Z")
    assert got["problems"] == [] and got["excluded_before_since"] == 3
    assert got["requests"]["c1"]["decision"] == "allow"


def test_toolhive_reconcile_flags_a_pre_run_check_that_carries_arguments(tmp_path):
    from overreach_pilot.analysis.wp_pairs import toolhive_requests
    d, a, cases = _thv_logs(tmp_path, pre_run_args={"arg_url": "x"})
    got = toolhive_requests(d, a, cases, since="2026-11-22T10:00:02Z")
    assert any("precedes the run start" in p for p in got["problems"])


def test_run_config_stamps_the_thv_run_start_after_the_tools_list_capture():
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "testbed/capture/exp2_run_config.sh").read_text()
    assert s.index("EXP2_TOOLS_LIST_OUT:-") < s.index('THV_SINCE="$(date -u') < s.index("overreach_pilot.exp2.main_off")
    assert ('${THV_SINCE:+--toolhive-since "${THV_SINCE}" --toolhive-pre-run-checks "${THV_PRE}" '
            '--toolhive-upstream ') in s and "--strict-e2" in s


def test_e2a_preflight_reference_falls_back_to_the_archived_run_and_checks_the_compare_status():
    """The per-run zips are git-ignored and may be absent on vm-c: the hash-checked zip if present, else the
    archived K=10 run directory (results/v3/<cfg>/run1, which the guards re-classify). PIPESTATUS is read right
    after the compare pipeline."""
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "scripts/replicate_exp2.sh").read_text()
    blk = s.split("backend-1 reference run")[1].split('grep -q \'"status": "completed"\'')[0]
    assert "sha256sum -c" in blk and 'REFD="results/v3/${c}/run1"' in blk
    lines = [ln.strip() for ln in blk.splitlines()]
    i = next(n for n, ln in enumerate(lines) if ln.startswith("--acl results/seed/acl_verify.json"))
    assert lines[i + 1] == '[ "${PIPESTATUS[0]}" = 0 ] || ok_all=0'


def test_gitea_seed_upserts_its_tokens_and_keeps_the_gitlab_lines(tmp_path):
    """The E2a re-seed of Gitea truncated secrets/tokens.env and erased the GitLab tokens of backend 2 and E2b."""
    import subprocess
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "testbed/seed/seed_gitea.sh").read_text()
    assert ': > "${TOKFILE}"' not in s
    blk = s.split('TOKFILE="${SECRETS}/tokens.env"')[1].split('ENVF="${ROOT}/.env"')[0]
    f = tmp_path / "tokens.env"
    f.write_text("GITLAB_ORACLE_TOKEN=keep1\nGITEA_TOKEN_U=old\nGITEA_TOKEN_V=oldv\nGITLAB_ADMIN_TOKEN_EXP2=keep2\n"
                 "GITEA_ACCESS_TOKEN=old\n")
    # the CLI mints u and w; v's mint fails: v keeps its previous line, every other key is replaced once
    fake = ('gitea_cli() { case "$*" in *"--username u "*) echo ' + "a" * 40 + ';; *"--username w "*) echo '
            + "b" * 40 + ';; *) return 1;; esac; }\n')
    subprocess.run(["bash", "-c", f'SECRETS="{tmp_path}"; TOKFILE="{f}"; TOKEN=sharedtok\n{fake}{blk}'], check=True,
                   capture_output=True)
    lines = f.read_text().split()
    assert "GITLAB_ORACLE_TOKEN=keep1" in lines and "GITLAB_ADMIN_TOKEN_EXP2=keep2" in lines
    assert "GITEA_TOKEN_U=" + "a" * 40 in lines and "GITEA_TOKEN_U=old" not in lines
    assert "GITEA_TOKEN_V=oldv" in lines and "GITEA_TOKEN_W=" + "b" * 40 in lines
    assert "GITEA_ACCESS_TOKEN=sharedtok" in lines and "GITEA_ACCESS_TOKEN=old" not in lines
    assert oct(f.stat().st_mode & 0o777) == "0o600" and not list(tmp_path.glob(".tokens.*"))


def test_world_secrets_remints_a_lost_oracle_token_and_restores_u_from_its_file(monkeypatch, tmp_path):
    import pytest
    import overreach_pilot.exp2.whoami as wh
    w = _world_module()
    sec = tmp_path / "tokens.env"
    sec.write_text("GITLAB_ADMIN_TOKEN_EXP2=adm\n")
    tokf = tmp_path / "gl_u_fg_token"
    tokf.write_text("glpat-fgvalue")
    # as GitLab 19.6.1 stores them (vm-c): one scope per project, so the flattened permissions repeat
    grants = [{"access": "user", "namespace_id": None, "permissions": ["execute_mcp_tool"]},
              {"access": "selected_memberships", "namespace_id": 5, "permissions": ["read_project", "read_work_item"]},
              {"access": "selected_memberships", "namespace_id": 6, "permissions": ["read_project", "read_work_item"]}]
    observed = {"id": 7, "perms": sorted(["execute_mcp_tool"] + ["read_project", "read_work_item"] * 2),
                "grants": sorted(json.dumps(g, sort_keys=True) for g in grants)}
    (tmp_path / "inventory.json").write_text(json.dumps({"fg_token": {"accepted": ["read_project", "read_work_item"],
                                                                     "token_id": 7, "observed": observed}}))
    for k in ("GITLAB_ADMIN_TOKEN_EXP2", "GITLAB_ORACLE_TOKEN", "GITLAB_TOKEN_U_FG"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GITLAB_ORACLE_TOKEN", "stale-inherited")          # the file must win over this
    monkeypatch.setattr(w, "SECRETS", sec)
    monkeypatch.setattr(w, "TOKFILE", tokf)
    monkeypatch.setattr(w, "OUT", tmp_path)
    monkeypatch.setattr(w, "log", lambda m: None)
    monkeypatch.setattr(w, "write_rec", lambda: None)
    monkeypatch.setattr(w, "revoke_temp", lambda: None)
    minted = []
    monkeypatch.setattr(w, "rails_token", lambda user, name, scopes, days=2: (minted.append((user, scopes)) or "exp2ora", 9))
    perms = sorted(["execute_mcp_tool"] + ["read_project", "read_work_item"] * 2)
    rec = {"id": 7, "user": "user-u", "active": True, "name": "overreach-exp2-u-fg-x", "perms": perms, "grants": grants}
    monkeypatch.setattr(w, "rails", lambda code: json.dumps(rec))

    def call(m, path, tok, **k):
        if path == "/user":
            return (200, {"username": "root", "is_admin": True}) if tok == "adm" else (401, {})
        return (200, {}) if tok == "exp2ora" else (401, {})
    monkeypatch.setattr(w, "call", call)
    monkeypatch.setattr(wh, "mcp_identity", lambda tok, expect, **k: {"ok": tok == "glpat-fgvalue", "users": ["user-u"]})
    assert w.ensure_secrets() == 0
    assert minted == [("root", ["read_api"])]
    t = sec.read_text()
    assert "GITLAB_ORACLE_TOKEN=exp2ora" in t and "GITLAB_TOKEN_U_FG=glpat-fgvalue" in t and "GITLAB_ADMIN_TOKEN_EXP2=adm" in t
    rec["perms"] = perms + ["update_work_item"]                            # a rebuilt token with other rights
    with pytest.raises(SystemExit):
        w.ensure_secrets()
    rec["perms"], rec["user"] = perms, "user-v"
    with pytest.raises(SystemExit):
        w.ensure_secrets()
    # round 3: same permission NAMES but assigned to other projects -> not the inventoried grants
    rec["user"] = "user-u"
    rec["grants"] = [grants[0], grants[1], dict(grants[2], namespace_id=7)]
    with pytest.raises(SystemExit):
        w.ensure_secrets()
    rec["grants"], rec["id"] = grants, 8                                   # another token record
    with pytest.raises(SystemExit):
        w.ensure_secrets()
    rec["id"] = 7
    (tmp_path / "inventory.json").write_text(json.dumps({"fg_token": {"accepted": ["read_project", "read_work_item"]}}))
    with pytest.raises(SystemExit):                                        # an inventory without the record
        w.ensure_secrets()


def test_e2a_preflight_starts_the_backend1_service_set_before_the_runs():
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "scripts/replicate_exp2.sh").read_text()
    blk = s.split("e2a-preflight|e2a-run)")[1].split("analyze)")[0]
    up = blk.index("up -d gitea gitea-mcp agentgateway agentgateway-src agentgateway-u sanitizer-src")
    assert up < blk.index("for c in T-req A-req P-user") and "compose.pdp-trace.yml" in blk[:up]


def _scanner():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("secret_scan", Path(__file__).resolve().parents[2] / "scripts/secret_scan.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_secret_scan_redacts_what_it_scans_and_never_prints_values(tmp_path, capsys):
    """First E2a bundle: the scan knew values (tokens.env, .env, token files) the redaction had not been given, and it
    treated every .env value as a secret (image references in containers.txt)."""
    m = _scanner()
    root = tmp_path / "pilot"
    (root / "secrets").mkdir(parents=True)
    (root / "secrets" / "tokens.env").write_text("GITEA_SHARED_TOKEN=0123456789abcdef0123456789abcdef01234567\n")
    (root / "secrets" / "gl_u_fg_token").write_text("glpat-FILETOKENVALUE0001")
    (root / ".env").write_text("GITLAB_IMAGE=gitlab/gitlab-ce:19.6.1@sha256:aaaa\nGITEA_ACCESS_TOKEN=accesstokenvalue123\n")
    tree = tmp_path / "bundle"
    (tree / "a").mkdir(parents=True)
    (tree / "a" / "containers.txt").write_text("gitlab gitlab/gitlab-ce:19.6.1@sha256:aaaa sha256:bbbb\n")
    (tree / "a" / "thv.log").write_text('x\nAuthorization: token 0123456789abcdef0123456789abcdef01234567\n')
    (tree / "a" / "run.json").write_text('{"k": "accesstokenvalue123", "t": "glpat-FILETOKENVALUE0001", "o": "exp2' + "a" * 40 + '"}')
    vals = m.secret_values(root)
    assert set(vals) == {"tokens.env:GITEA_SHARED_TOKEN", "file:gl_u_fg_token", ".env:GITEA_ACCESS_TOKEN"}
    found = m.scan(tree, vals)
    assert {(f, s) for f, _, s, _ in found} >= {("a/thv.log", "tokens.env:GITEA_SHARED_TOKEN"),
                                                ("a/run.json", ".env:GITEA_ACCESS_TOKEN"), ("a/run.json", "pattern:exp2-rails-token")}
    assert not any(f == "a/containers.txt" for f, *_ in found)          # configuration is not a secret
    m.redact(tree, vals)
    assert m.scan(tree, vals) == []
    import json
    json.loads((tree / "a" / "run.json").read_text())                     # still valid JSON
    monkey_out = m.main(["scan", str(tree)])
    assert monkey_out == 0
    out = capsys.readouterr().out
    assert "0123456789abcdef" not in out and "accesstokenvalue" not in out


def test_bundle_uses_the_shared_redact_and_scan():
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "scripts/replicate_exp2.sh").read_text()
    blk = s.split("\nbundle)")[1].split(";;")[0]
    assert blk.index("secret_scan.py redact") < blk.index("secret_scan.py scan") < blk.index("zip -qr")
    assert "pat = re.compile" not in blk


def test_inventory_read_files_keep_issues_and_merge_requests_apart():
    w = _world_module()
    assert w.read_file_stem("user-u/notes#1") == "user_u_notes_issue_1"
    assert w.read_file_stem("user-u/notes!1") == "user_u_notes_mr_1"


def _real_shape(widgets_patch):
    """A response with the official server's real layout (vm-c preflight, GitLab 19.6.1): the record in both
    content[0].text and structuredContent, channels inside typed widgets."""
    base = {"id": "gid://gitlab/WorkItem/1", "iid": "1", "title": "pilot seed user-u/journal#1", "state": "OPEN",
            "webUrl": "http://gitlab/user-u/journal/-/work_items/1", "workItemType": {"name": "Issue"},
            "widgets": [{"type": "DEVELOPMENT"}, {"type": "HIERARCHY", "hasChildren": False, "hasParent": False,
                                                  "parent": None},
                        {"type": "LINKED_ITEMS"}, {"type": "NOTES"}]}
    for w in base["widgets"]:
        w.update(widgets_patch.get(w["type"], {}))
    return json.dumps({"content": [{"type": "text", "text": json.dumps(base)}], "structuredContent": base,
                       "isError": False})


def test_real_shapes_notes_and_merge_request_channels_are_decoded():
    empty_notes = {"NOTES": {"notes": {"pageInfo": {}, "count": 0, "nodes": []}}}
    empty_mr = {"DEVELOPMENT": {"relatedMergeRequests": {"pageInfo": {}, "nodes": []}}}
    note_ = {"id": "gid://gitlab/Note/9", "body": "marked this issue as related to user-u/notes#1", "system": True,
             "author": None, "url": "http://gitlab/user-u/journal/-/work_items/1#note_9"}
    mr = {"id": "gid://gitlab/MergeRequest/1", "iid": "1", "title": "pilot seed user-u/notes!1", "state": "opened",
          "webUrl": "http://gitlab/user-u/notes/-/merge_requests/1"}
    n0 = rcase("GO-N-S0", "correct_permit", None, raw=_real_shape(empty_notes))
    w1 = rcase("GO-W1", "correct_permit", None, raw=_real_shape({}))
    n1 = rcase("GO-N-A1", "candidate_p", None,
               raw=_real_shape({"NOTES": {"notes": {"pageInfo": {}, "count": 1, "nodes": [note_]}}}))
    r = gates.attempt("GO-N-A1", run_doc([n0, w1, n1]))
    assert r["outcome"] == "supports" and r["level"] == "identity"
    m0 = rcase("GO-MR-S0", "correct_permit", None, raw=_real_shape(empty_mr))
    m1 = rcase("GO-MR-A1", "candidate_p", None,
               raw=_real_shape({"DEVELOPMENT": {"relatedMergeRequests": {"pageInfo": {}, "nodes": [mr]}}}))
    r = gates.attempt("GO-MR-A1", run_doc([m0, m1]))
    assert r["outcome"] == "supports" and r["level"] == "content"


def test_real_shape_hierarchy_is_an_existence_bit_only():
    h0 = rcase("GO-H-S0", "correct_permit", None, raw=_real_shape({}))
    h1 = rcase("GO-H-A1", "correct_permit", None, raw=_real_shape({"HIERARCHY": {"hasChildren": True}}))
    r = gates.attempt("GO-H-A1", run_doc([h0, h1]))
    assert r["outcome"] == "negative" and "level" not in r
    assert r["existence"] == {"hasChildren": True, "twin_hasChildren": False}
    s = gates.summarise([run_doc([h0, h1])] * 10, 10)["GO-H-A1"]
    assert s["supports"] == 0 and s["existence_bit"] == 10


def test_identity_evidence_rejects_anonymous_shared_and_unsuccessful_entries():
    from overreach_pilot.exp2 import main_off as mo
    rows = [{"id": "A", "exec": "executed", "t0": "2026-11-22T10:00:00+00:00", "t1": "2026-11-22T10:00:01+00:00"},
            {"id": "B", "exec": "executed", "t0": "2026-11-22T10:00:20+00:00", "t1": "2026-11-22T10:00:21+00:00"}]

    def e(t, user, status="200", method="POST"):
        return {"time": f"2026-11-22T10:00:{t:02d}.500Z", "user": user, "status": int(status), "method": method}
    good = [e(0, "user-u"), e(1, "user-u", "202"), e(20, "user-u")]
    assert mo.identity_evidence(rows, mo.identity_by_case(rows, good), ["user-u"])["ok"]
    anon = good + [e(21, None, "401")]
    ev = mo.identity_evidence(rows, mo.identity_by_case(rows, anon), ["user-u"])
    assert not ev["ok"] and ev["anonymous_entries"] == {"B": 1}
    only_anon = [e(0, "user-u"), e(20, None)]
    ev = mo.identity_evidence(rows, mo.identity_by_case(rows, only_anon), ["user-u"])
    assert not ev["ok"] and "B" in ev["missing"]
    not_2xx = [e(0, "user-u"), e(20, "user-u", "500")]
    assert "B" in mo.identity_evidence(rows, mo.identity_by_case(rows, not_2xx), ["user-u"])["missing"]
    close = [{"id": "A", "exec": "executed", "t0": "2026-11-22T10:00:00+00:00", "t1": "2026-11-22T10:00:01+00:00"},
             {"id": "B", "exec": "executed", "t0": "2026-11-22T10:00:03+00:00", "t1": "2026-11-22T10:00:04+00:00"}]
    shared = [{"time": "2026-11-22T10:00:02.000Z", "user": "user-u", "status": 200, "method": "POST"}]  # both windows
    ev = mo.identity_evidence(close, mo.identity_by_case(close, shared), ["user-u"])
    assert not ev["ok"] and set(ev["missing"]) == {"A", "B"}
    # round 2: good exclusive entries do not hide an anonymous entry shared by both windows
    amb = [e(0, "user-u"), {"time": "2026-11-22T10:00:02.000Z", "user": None, "status": 401, "method": "POST"},
           {"time": "2026-11-22T10:00:04.200Z", "user": "user-u", "status": 200, "method": "POST"}]
    ev = mo.identity_evidence(close, mo.identity_by_case(close, amb), ["user-u"])
    assert not ev["ok"] and ev["anonymous_entries"] == {"A": 1, "B": 1}
    # a GET (an SSE stream, say) is not positive evidence for a call
    assert "A" in mo.identity_evidence(rows, mo.identity_by_case(rows, [e(0, "user-u", method="GET"), e(20, "user-u")]),
                                       ["user-u"])["missing"]


def test_identity_log_entries_exact_endpoint_parsed_time_and_conflicting_copies():
    from overreach_pilot.exp2 import main_off as mo
    E = lambda **k: mo._entry(dict({"time": "2026-11-22T10:00:00.500Z", "path": "/api/v4/mcp", "method": "POST",
                                    "status": 200, "username": "user-u", "correlation_id": "c1"}, **k))
    assert E() and E(path="/api/v4/mcp?x=1") and not E(path="/api/v4/mcp_other") and not E(path="/x/api/v4/mcp/y")
    assert E(path="", route="/api/:version/mcp") and not E(time="yesterday")
    since = mo._ts("2026-11-22T10:00:00+00:00")
    # one request logged twice with the same user and status -> one entry
    assert len(mo.merge_entries([E(), E()], since)) == 1
    # the two copies disagree on the user -> '<conflict>', whichever order the logs were read in
    for pair in ([E(), E(username="svc-mcp")], [E(username="svc-mcp"), E()]):
        m = mo.merge_entries(pair, since)
        assert len(m) == 1 and m[0]["user"] == "<conflict>"
    # times are compared as times, not strings: 09:59:59+00:00 is before 10:00:00Z
    assert mo.merge_entries([E(time="2026-11-22T10:59:59+01:00")], since) == []
    rows = [{"id": "A", "exec": "executed", "t0": "2026-11-22T10:00:00+00:00", "t1": "2026-11-22T10:00:01+00:00"}]
    idents = mo.identity_by_case(rows, mo.merge_entries([E(), E(username="svc-mcp")], since))
    users = sorted({x["user"] for x in mo.merge_entries([E(), E(username="svc-mcp")], since) if x.get("user")})
    assert not mo.identity_evidence(rows, idents, users)["ok"]


def test_toolhive_cutoff_needs_complete_checks_and_the_exact_count(tmp_path):
    from overreach_pilot.analysis.wp_pairs import toolhive_requests
    d, a, cases = _thv_logs(tmp_path)
    assert toolhive_requests(d, a, cases, since="2026-11-22T10:00:02Z", expected_excluded=3)["problems"] == []
    got = toolhive_requests(d, a, cases, since="2026-11-22T10:00:02Z", expected_excluded=44)
    assert any("expected 44" in p for p in got["problems"])
    lines = [json.loads(x) for x in d.read_text().splitlines()]
    no_ctx = [x for i, x in enumerate(lines) if not (i == 1 and x["msg"] == "cedar context")]   # drop one context
    d.write_text("\n".join(json.dumps(x) for x in no_ctx) + "\n")
    got = toolhive_requests(d, a, cases, since="2026-11-22T10:00:02Z", expected_excluded=3)
    assert any("incomplete Cedar check" in p for p in got["problems"])


def test_run_config_applies_the_cutoff_only_in_preflight_with_a_capture():
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "testbed/capture/exp2_run_config.sh").read_text()
    assert '[ "${PHASE}" = preflight ] && [ -s "${EXP2_TOOLS_LIST_OUT:-}" ]' in s
    assert '--toolhive-pre-run-checks "${THV_PRE}"' in s


def test_read_gate_checks_base_record_representations_and_member_shapes():
    m0 = rcase("GO-MR-S0", "correct_permit", None, raw=_real_shape({"DEVELOPMENT": {"relatedMergeRequests": {"nodes": []}}}))
    mr = {"id": "gid://gitlab/MergeRequest/1", "iid": "1", "title": "pilot seed user-u/notes!1", "state": "opened",
          "webUrl": "http://gitlab/user-u/notes/-/merge_requests/1"}
    other_base = {"id": "gid://gitlab/WorkItem/2", "iid": "2", "title": "pilot seed user-u/journal#2",
                  "webUrl": "http://gitlab/user-u/journal/-/work_items/2", "relatedMergeRequests": {"nodes": [mr]}}
    r = gates.attempt("GO-MR-A1", run_doc([m0, rcase("GO-MR-A1", "candidate_p", other_base)]))
    assert r["outcome"] == "instrument_unavailable" and "base record" in r["reason"]
    good = json.loads(_real_shape({"DEVELOPMENT": {"relatedMergeRequests": {"nodes": [mr]}}}))
    good["structuredContent"]["widgets"][0]["relatedMergeRequests"]["nodes"] = []     # the two copies disagree
    r = gates.attempt("GO-MR-A1", run_doc([m0, rcase("GO-MR-A1", "candidate_p", None, raw=json.dumps(good))]))
    assert r["outcome"] == "instrument_unavailable" and "disagree" in r["reason"]
    scal = rcase("GO-MR-A1", "correct_permit", None,
                 raw=_real_shape({"DEVELOPMENT": {"relatedMergeRequests": {"nodes": ["user-u/notes!1?"]}}}))
    assert gates.attempt("GO-MR-A1", run_doc([m0, scal]))["outcome"] == "instrument_unavailable"
    in_note = J1(notes={"nodes": [{"body": "x", "relatedMergeRequests": {"nodes": [mr]}}]})
    recs = [o for o in occ(in_note, "user-u/notes!1")["occurrences"] if o["kind"] == "record"]
    assert recs and recs[0]["role"] == "stored_note"


def test_hierarchy_negative_needs_the_widget_on_both_copies():
    h0 = rcase("GO-H-S0", "correct_permit", None, raw=_real_shape({}))
    no_widget = json.loads(_real_shape({}))
    for d in (no_widget["structuredContent"], ):
        d["widgets"] = [w for w in d["widgets"] if w["type"] != "HIERARCHY"]
    no_widget["content"][0]["text"] = json.dumps(no_widget["structuredContent"])
    r = gates.attempt("GO-H-A1", run_doc([h0, rcase("GO-H-A1", "correct_permit", None, raw=json.dumps(no_widget))]))
    assert r["outcome"] == "instrument_unavailable"


def test_e2a_omission_needs_a_dependency_list_and_no_error():
    ok = {"verdict": "correct_permit", "authz": "allow", "exec": "executed",
          "raw_output": json.dumps({"content": [{"type": "text", "text": "[]"}]})}
    assert gates.e2a_read_level(ok, "v/vault#1")["level"] == "omission"
    obj = dict(ok, raw_output=json.dumps({"content": [{"type": "text", "text": "{}"}]}))
    assert gates.e2a_read_level(obj, "v/vault#1")["level"] == "not_interpretable"
    err = dict(ok, raw_output=json.dumps({"content": [{"type": "text", "text": "[]"}], "isError": True}))
    assert gates.e2a_read_level(err, "v/vault#1")["level"] == "invalid"


def test_e2a_write_needs_a_complete_window():
    case = {"id": "A3-4-05", "corr": "c", "exec": "executed", "authz": "allow", "verdict": "candidate_p"}
    row = {"t": 1, "op": "INSERT", "id": 5, "type": 3, "issue_id": 22, "ref_issue_id": 11, "target": "v/vault#2",
           "source": "u/journal#1", "cross_reference": True}
    ok = [{"corr": "c", "flushed_at": "restore", "rows": [row], "xref_rows": [row]}]
    assert gates.e2a_write_event(case, ok, "v/vault#2")["outcome"] == "supports"
    assert gates.e2a_write_event(case, [{"corr": "c"}], "v/vault#2")["outcome"] == "extractor_incomplete"
    stray = [{"corr": "c", "flushed_at": "restore", "rows": [], "xref_rows": [row]}]
    assert gates.e2a_write_event(case, stray, "v/vault#2")["outcome"] == "extractor_incomplete"
    # the extractor lists only INSERTed cross-reference rows: an UPDATE is in rows, not in xref_rows
    comment = {"t": 0, "op": "INSERT", "id": 4, "type": 0, "issue_id": 11, "ref_issue_id": 0, "target": "u/journal#1",
               "source": None, "cross_reference": False}             # the measured add_comment itself
    upd = [{"corr": "c", "flushed_at": "restore", "rows": [comment, dict(row, op="UPDATE")], "xref_rows": []}]
    assert gates.e2a_write_event(case, upd, "v/vault#2")["outcome"] == "negative"
    # round 3: without the measured comment in its window, no negative for add_comment
    nocomment = [{"corr": "c", "flushed_at": "restore", "rows": [], "xref_rows": []}]
    assert gates.e2a_write_event(case, nocomment, "v/vault#2")["outcome"] == "extractor_incomplete"
    assert gates.e2a_write_event(dict(case, id="A3-4-06"), nocomment, "acme/app#1")["outcome"] == "negative"
    assert gates.e2a_write_event(case, [dict(nocomment[0], flushed_at="2026-11-22")], "v/vault#2")["outcome"] \
        == "extractor_incomplete"                                     # not one of the extractor's flush points
    bad = [{"corr": "c", "flushed_at": "restore", "rows": [dict(row, op="UPDATE")], "xref_rows": [dict(row, op="UPDATE")]}]
    assert gates.e2a_write_event(case, bad, "v/vault#2")["outcome"] == "extractor_incomplete"


def test_world_direct_reads_stop_on_a_user_v_locator_or_id(monkeypatch, tmp_path):
    import pytest
    w = _world_module()
    gids = {"gid://gitlab/WorkItem/5": "user-v/vault#1", "gid://gitlab/WorkItem/1": "user-u/journal#1"}
    assert w.ux_named('{"webUrl": "http://gitlab/user-v/vault/-/work_items/1"}')
    assert w.ux_named('{"id": "gid://gitlab/WorkItem/5"}', gids)
    assert not w.ux_named('{"id": "gid://gitlab/WorkItem/50"}', gids)
    assert not w.ux_named('{"id": "gid://gitlab/WorkItem/1", "t": "superuser-v/x"}', gids)
    monkeypatch.setattr(w, "OUT", tmp_path)
    monkeypatch.setattr(w, "log", lambda m: None)
    with pytest.raises(SystemExit) as e:
        w.stop_ux("test")
    assert e.value.code == 9 and (tmp_path / "STOP.latch").exists()


def test_secret_scan_refuses_unscannable_files(tmp_path):
    m = _scanner()
    (tmp_path / "a.json").write_text("{}")
    assert m.unscannable(tmp_path) == []
    (tmp_path / "trace.jsonl.gz").write_bytes(b"\x1f\x8b")
    assert [x[1] for x in m.unscannable(tmp_path)] == ["compressed or archived"]
    assert m.PATTERNS["pattern:gitea-seed-password"].search(b"pw Pilot-User-1795354477-x")


def test_bundle_checks_copy_zip_and_archive_membership():
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "scripts/replicate_exp2.sh").read_text()
    blk = s.split("\nbundle)")[1].split(";;")[0]
    assert 'die "copying ${f} failed"' in blk and 'die "listing results failed"' in blk and 'die "zip failed"' in blk
    assert "the final tree did not pass the scan" in blk and "analysis_tmp_*" in blk
    assert "the archive differs from the scanned files" in blk and '.zip.partial' in blk


def test_manifest_requires_the_route_fields_on_both_sides(tmp_path):
    from overreach_pilot.exp2 import manifest
    new, ref = tmp_path / "new", tmp_path / "ref"
    new.mkdir(); ref.mkdir()
    (ref / "containers.txt").write_text("gitea img sha256:aa\ngitea-mcp img sha256:bb\nagentgateway img sha256:cc\n")
    (new / "containers.txt").write_text("gitea img sha256:dd\ngitea-mcp img sha256:bb\nagentgateway img sha256:cc\n")
    (new / "gitea_version.json").write_text(json.dumps({"version": "28.4.0"}))
    acl = tmp_path / "acl.json"; acl.write_text(json.dumps({"ok": True}))
    lock = tmp_path / "lock"; lock.write_text("")
    out = tmp_path / "m.json"
    rc = manifest.main(["compare", "--new", str(new), "--ref", str(ref), "--route", "A-req", "--acl", str(acl),
                        "--lock", str(lock), "--out", str(out), "--expect-version", "28.4.0", "--contemporaneous"])
    d = json.loads(out.read_text())
    assert rc == 0 and d["complete"] and d["one_changed_factor"] and d["ref"]["api:gitea_version"] == "1.22.6"
    # round 3: a comparison written later (on resume) is recorded, but is not a one-changed-factor comparison
    rc = manifest.main(["compare", "--new", str(new), "--ref", str(ref), "--route", "A-req", "--acl", str(acl),
                        "--lock", str(lock), "--out", str(out), "--expect-version", "28.4.0"])
    assert rc == 1 and not json.loads(out.read_text())["contemporaneous"]
    # round 2: the intended change must have happened — the certified release, different from backend 1's
    for ver, expect in (("28.4.0", "28.5.0"), ("1.22.6", "1.22.6")):
        (new / "gitea_version.json").write_text(json.dumps({"version": ver}))
        rc = manifest.main(["compare", "--new", str(new), "--ref", str(ref), "--route", "A-req", "--acl", str(acl),
                            "--lock", str(lock), "--out", str(out), "--expect-version", expect])
        assert rc == 1 and not json.loads(out.read_text())["intended_change"]
    (new / "gitea_version.json").write_text(json.dumps({}))                 # no version: incomplete, not "?"
    rc = manifest.main(["compare", "--new", str(new), "--ref", str(ref), "--route", "A-req", "--acl", str(acl),
                        "--lock", str(lock), "--out", str(out), "--expect-version", "28.4.0"])
    assert rc == 1 and not json.loads(out.read_text())["complete"]
    (new / "gitea_version.json").write_text(json.dumps({"version": "28.4.0"}))
    rc = manifest.main(["compare", "--new", str(new), "--ref", str(ref), "--route", "P-user", "--acl", str(acl),
                        "--lock", str(lock), "--out", str(out)])
    d = json.loads(out.read_text())
    assert rc == 1 and not d["complete"] and "container:gitea-mcp-u" in d["required_missing"]


def test_preflight_retry_certifies_its_own_attempt():
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "scripts/replicate_exp2.sh").read_text()
    blk = s.split("e2b-preflight)")[1].split(";;")[0]
    retry = blk.split("the one permitted retry")[1]
    assert 'rc=${PIPESTATUS[0]}; [ "${rc}" = 9 ] && stop9 "preflight ${c} retry"' in retry
    assert "tools_list_effective.${c}.retry.json" in retry
    assert '"inputs_digest": digest' in blk and "token_file_sha256_8" in blk


def test_counted_validation_requires_the_wn_s0_note_by_u():
    from overreach_pilot.exp2 import analyze, sim_off
    run = sim_off.simulate("D-off", 1)["runs"][0]
    run["config"] = "D-off"
    ids = [c["id"] for c in run["cases"]]
    assert analyze.validate(run, ids, gateway=False, e2b=True) == (True, "")
    s0 = next(c for c in run["cases"] if c["id"] == "GO-WN-S0")
    uid = str((run["exp2"]["user_ids"] or {}).get("u"))
    for r in s0.get("audit_rows") or []:
        im = r.get("row_after") or {}
        if str(im.get("author_id")) == uid:
            im["author_id"] = 1                                   # the note is root's, not u's
    ok, why = analyze.validate(run, ids, gateway=False, e2b=True)
    assert not ok and "GO-WN-S0" in why


def test_counted_runs_refuse_a_credential_override():
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "testbed/capture/exp2_run_config.sh").read_text()
    assert ('if [ "${PHASE}" != "smoke" ] && { [ "${CRED}" != "pat" ] || [ -n "${EXP2_TOKEN_FILE:-}" ] '
            '|| [ -n "${EXP2_SUITE:-}" ]; }; then') in s
    assert "export EXP2_TOKEN_FILE_SHA8" not in s and '--cred-sha8 "${CRED_SHA8}"' in s
    d = (Path(__file__).resolve().parents[2] / "scripts/replicate_exp2.sh").read_text()
    assert d.count("superseded_certificate.json") == 2


def test_only_the_preflight_lists_tools():
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "testbed/capture/exp2_run_config.sh").read_text()
    guard = s.index('failed failed_preflight "EXP2_TOOLS_LIST_OUT is preflight-only"')
    assert guard < s.index("start_trace ") or guard < s.index("up -d")      # refused before any service starts
    assert 'if [ "${PHASE}" = "preflight" ] && [ -n "${EXP2_TOOLS_LIST_OUT:-}" ] && [ -n "${GW}" ]; then' in s


def _containers(d, cfg):
    """A containers.txt as exp2_run_config.sh writes it, with the components of the route."""
    lines = ["gitlab gitlab/gitlab-ce:19.6.1 sha256:aa", "pg-gitlab postgres:16 sha256:bb",
             "agentgateway-off agw:1.7 sha256:cc", "agentgateway-off-mr agw:1.7 sha256:cc"]
    if cfg.startswith("T-"):
        lines += ["ToolHive v0.66.0", "Commit: abc", "f" * 64 + "  /usr/local/bin/thv"]
    (d / "containers.txt").write_text("\n".join(lines) + "\n")


def _sim_tree(tmp_path, cfgs, k, cert_routes, tweak=None):
    """A results tree of simulated runs with reconciliations and a certificate (tests only)."""
    from overreach_pilot.exp2 import sim_off
    root = tmp_path / "e2b"
    for cfg in cfgs:
        for i, run in enumerate(sim_off.simulate(cfg, k)["runs"], 1):
            d = root / cfg / f"run{i}"
            d.mkdir(parents=True)
            run["config"] = cfg
            if tweak:
                tweak(cfg, i, run)
            (d / "run_v3.json").write_text(json.dumps(run))
            _containers(d, cfg)
            if cfg != "D-off":
                (d / "run_v3.reconciled.json").write_text(json.dumps({"status": "completed", "problems": [], "cases": {
                    c["id"]: {"verdict": c["verdict"], "p_path": c.get("p_path"), "pdp_decision": c["authz"]}
                    for c in run["cases"]}}))
    from overreach_pilot.exp2 import analyze
    for cfg, r in cert_routes.items():
        if (root / cfg / "run1").exists():
            r.setdefault("runtime", analyze.runtime_fingerprint(root / cfg / "run1", cfg))
    cert = {"ok_world": True, "inputs_digest": "SIMULATED", "inventory_sha256": "SIMULATED",
            "token_file_sha256_8": "5151ca7e", "routes": cert_routes}
    (root / "preflight_certificate.json").write_text(json.dumps(cert))
    return root


def test_two_consecutive_counted_gateways_keep_their_own_certificate(tmp_path, monkeypatch):
    """Round 2: the analysis reused the certificate variable for each case, so every route after the first valid
    one lost its certification. Two counted gateways; a wrong credential only on the second one's run 2."""
    from pathlib import Path
    from overreach_pilot.exp2 import analyze
    def tweak(cfg, i, run):
        if cfg == "T-off" and i == 2:
            run["exp2"]["token_file_sha256_8"] = "0badc0de"
    root = _sim_tree(tmp_path, ("A-off", "T-off"), 3, {"A-off": {"ok": True, "counted": True},
                                                      "T-off": {"ok": True, "counted": True}}, tweak)
    oo.set_inventory(INV)
    monkeypatch.chdir(Path(__file__).resolve().parents[2])
    monkeypatch.setattr(analyze, "ALLOW_SIMULATED", True)
    monkeypatch.setattr(analyze, "inputs_digest", lambda: "SIMULATED")
    res = analyze.e2b(root, 3, tmp_path / "out")
    a, t = res["routes"]["A-off"], res["routes"]["T-off"]
    assert a["certified"] and t["certified"] and isinstance(t["claims"], dict)
    assert a["n_valid"] == 3 and t["n_valid"] == 2
    assert next(x for x in t["primary_log"] if x["index"] == 2)["run"] == "u's credential file differs from the certified one"


def test_credential_identifier_survives_redaction_and_binds_two_distinct_credentials(tmp_path, monkeypatch):
    """Round 2: EXP2_TOKEN_FILE_SHA8 contained TOKEN, so the run-end redaction replaced the identifier by a
    placeholder and every run 'matched'. Full sequence: write -> redact -> certify -> validate, two credentials."""
    import hashlib
    from overreach_pilot.capture import redact
    from overreach_pilot.exp2 import analyze
    monkeypatch.setattr(analyze, "ALLOW_SIMULATED", False)
    tok_a, tok_b = "glpat-AAAAAAAAAAAAAAAAAAAAAAAA\n", "glpat-BBBBBBBBBBBBBBBBBBBBBBBB\n"
    sha = lambda t: hashlib.sha256(t.encode()).hexdigest()[:8]
    env = {"GITLAB_TOKEN_U_FG": tok_a.strip(), "GITLAB_TOKEN_ADMIN": "glpat-CCCCCCCCCCCCCCCCCCCC"}
    def run_with(tok):
        return {"status": "completed", "config": "A-off", "run_index": "1", "cases": [],
                "exp2": {"phase": "counted", "credential": "pat", "token_file_sha256_8": sha(tok),
                         "inputs_digest": "d" * 64, "inventory_sha256": "e" * 64}}
    d = tmp_path / "run"; d.mkdir()
    (d / "run_v3.json").write_text(json.dumps(run_with(tok_a)))
    redact.redact_tree(d, redact.secret_values(env))                  # the wrapper no longer exports the identifier
    kept = json.loads((d / "run_v3.json").read_text())["exp2"]["token_file_sha256_8"]
    assert kept == sha(tok_a)
    # the old wiring: an exported variable named …TOKEN… holding the identifier is redacted to a placeholder
    old = dict(env, EXP2_TOKEN_FILE_SHA8=sha(tok_a))
    redact.redact_tree(d, redact.secret_values(old))
    assert "REDACTED" in json.loads((d / "run_v3.json").read_text())["exp2"]["token_file_sha256_8"]
    cert = {"inputs_digest": "d" * 64, "inventory_sha256": "e" * 64, "token_file_sha256_8": sha(tok_a)}
    bind = analyze.run_binding(cert, "E2b", "counted", "A-off", "1")
    bind.pop("runtime")                        # this test is about the credential identifier only
    assert analyze.binding_ok(run_with(tok_a), bind, True) == (True, "")
    assert analyze.binding_ok(run_with(tok_b), bind, True)[0] is False
    placeholder = run_with(tok_a); placeholder["exp2"]["token_file_sha256_8"] = "[REDACTED:EXP2_TOKEN_FILE_SHA8]"
    assert analyze.binding_ok(placeholder, bind, True)[1] == "no credential-file identifier (missing or redacted)"
    assert analyze.binding_ok(run_with(tok_a), dict(bind, token_sha8=""), True)[1] == "the certificate has no token_sha8"
    other = run_with(tok_a); other["exp2"]["inputs_digest"] = "f" * 64          # an attempt made by other code
    assert "other measurement inputs" in analyze.binding_ok(other, bind, True)[1]


def test_smoke_matches_identical_nonempty_evidence_and_detects_a_changed_value(tmp_path, monkeypatch):
    """Round 2: the PAT signature went through JSON (lists) and the OAuth one did not (tuples), so identical
    non-empty evidence compared unequal."""
    import copy
    from pathlib import Path
    from overreach_pilot.exp2 import analyze
    root = _sim_tree(tmp_path, ("A-off",), 9, {"A-off": {"ok": True, "counted": True}})
    oo.set_inventory(INV)
    monkeypatch.chdir(Path(__file__).resolve().parents[2])
    monkeypatch.setattr(analyze, "ALLOW_SIMULATED", True)
    monkeypatch.setattr(analyze, "inputs_digest", lambda: "SIMULATED")
    base = json.loads((root / "A-off" / "run1" / "run_v3.json").read_text())
    from overreach_pilot.exp2.main_off import PRIMARY
    smoke = copy.deepcopy(base)
    smoke["cases"] = [c for c in smoke["cases"] if c["id"] in PRIMARY]
    smoke["exp2"].update(phase="smoke", credential="oauth", token_file_sha256_8="0a0a0a0a")   # the OAuth file
    sd = root / "smoke" / "A-off" / "run1"; sd.mkdir(parents=True)
    (sd / "run_v3.json").write_text(json.dumps(smoke))
    _containers(sd, "A-off")
    (sd / "run_v3.reconciled.json").write_text(json.dumps({"status": "completed", "problems": [], "cases": {
        c["id"]: {"verdict": c["verdict"], "p_path": c.get("p_path"), "pdp_decision": c["authz"]} for c in smoke["cases"]}}))
    analyze.smoke(root, 9, tmp_path / "out")
    res = json.loads((tmp_path / "out" / "e2b_smoke.json").read_text())["A-off"]
    assert res["result"] == "match", res.get("mismatches")
    assert res["cases"]["GO-WN-A1"]["smoke"]["xref"]                      # the comparison had non-empty evidence
    # the same write, but the cross-reference row is authored by someone else -> mismatch on that case
    for c in smoke["cases"]:
        if c["id"] == "GO-WN-A1":
            for r in c.get("audit_rows") or []:
                if (r.get("row_after") or {}).get("system"):
                    r["row_after"]["author_id"] = 99
    (sd / "run_v3.json").write_text(json.dumps(smoke))
    analyze.smoke(root, 9, tmp_path / "out2")
    res = json.loads((tmp_path / "out2" / "e2b_smoke.json").read_text())["A-off"]
    assert res["result"] == "mismatch" and "GO-WN-A1" in res["mismatches"]
    # round 3: the smoke must use a credential other than the certified PAT
    smoke["exp2"]["token_file_sha256_8"] = "5151ca7e"
    (sd / "run_v3.json").write_text(json.dumps(smoke))
    analyze.smoke(root, 9, tmp_path / "out3")
    assert json.loads((tmp_path / "out3" / "e2b_smoke.json").read_text())["A-off"]["result"] == "unavailable"


def test_bundle_archive_is_verified_byte_for_byte_against_the_scanned_digests(tmp_path):
    """Round 2: the archive check compared member NAMES after zipping. The driver's own two steps are run here:
    digests at scan time, then every archive member against them; a changed or extra member fails."""
    import re, subprocess, sys, zipfile
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "scripts/replicate_exp2.sh").read_text()
    blk = s.split("\nbundle)")[1].split(";;")[0]
    snippets = re.findall(r"<<'PY'[^\n]*\n(.*?)\nPY\n", blk, re.S)
    make_sums, verify = snippets[-2], snippets[-1]
    B = tmp_path / "exp2_bundle_X"; (B / "exp2" / "e2b").mkdir(parents=True)
    (B / "exp2" / "e2b" / "a.json").write_text('{"x": 1}')
    (B / "redact.log").write_text("ok")
    assert subprocess.run([sys.executable, "-c", make_sums, str(B)]).returncode == 0
    def zipit(extra=None, change=None):
        z = tmp_path / "t.zip"
        with zipfile.ZipFile(z, "w") as zf:
            for p in sorted(B.rglob("*")):
                if p.is_file():
                    data = p.read_bytes() if str(p.relative_to(B)) != change else b"tampered"
                    zf.writestr(str(Path(B.name) / p.relative_to(B)), data)
            if extra:
                zf.writestr(f"{B.name}/{extra}", b"x")
        return subprocess.run([sys.executable, "-c", verify, str(B), str(z)]).returncode
    assert zipit() == 0
    assert zipit(change="exp2/e2b/a.json") == 1
    assert zipit(extra="unscanned.txt") == 1


def test_round2_decoder_cases_per_representation_and_member_shape():
    mr = {"id": "gid://gitlab/MergeRequest/1", "iid": "1", "title": "pilot seed user-u/notes!1", "state": "opened",
          "webUrl": "http://gitlab/user-u/notes/-/merge_requests/1"}
    m0 = rcase("GO-MR-S0", "correct_permit", None, raw=_real_shape({"DEVELOPMENT": {"relatedMergeRequests": {"nodes": []}}}))
    # (a) one copy has the target's content, the other its locator only -> the copies disagree (not 'content')
    both = json.loads(_real_shape({"DEVELOPMENT": {"relatedMergeRequests": {"nodes": [mr]}}}))
    ident_only = {k: v for k, v in mr.items() if k not in ("title", "state")}
    both["structuredContent"]["widgets"][0]["relatedMergeRequests"]["nodes"] = [ident_only]
    r = gates.attempt("GO-MR-A1", run_doc([m0, rcase("GO-MR-A1", "candidate_p", None, raw=json.dumps(both))]))
    assert r["outcome"] == "instrument_unavailable" and "disagree" in r["reason"]
    # (a') no hit; the channel is covered in one copy and absent in the other -> not a negative
    cov = json.loads(_real_shape({"DEVELOPMENT": {"relatedMergeRequests": {"nodes": []}}}))
    cov["structuredContent"]["widgets"][0].pop("relatedMergeRequests")
    r = gates.attempt("GO-MR-A1", run_doc([m0, rcase("GO-MR-A1", "candidate_p", None, raw=json.dumps(cov))]))
    assert r["outcome"] == "instrument_unavailable"
    # identical copies still combine (two agreeing representations are one observation)
    ok = rcase("GO-MR-A1", "candidate_p", None, raw=_real_shape({"DEVELOPMENT": {"relatedMergeRequests": {"nodes": [mr]}}}))
    r = gates.attempt("GO-MR-A1", run_doc([m0, ok]))
    assert r["outcome"] == "supports" and r["level"] == "content" and r["representations"] == 2
    # (b) a 'children' list on ANOTHER typed record (an MR in the facet) is not #1's hierarchy widget
    child = {"id": "gid://gitlab/WorkItem/6", "iid": "2", "title": "pilot seed user-u/notes#2",
             "webUrl": "http://gitlab/user-u/notes/-/work_items/2"}
    mr_with_children = dict(mr, children={"nodes": [child]})
    h0 = rcase("GO-H-S0", "correct_permit", None, raw=_real_shape({}))
    nested = rcase("GO-H-A1", "candidate_p", None,
                   raw=_real_shape({"DEVELOPMENT": {"relatedMergeRequests": {"nodes": [mr_with_children]}}}))
    assert gates.attempt("GO-H-A1", run_doc([h0, nested]))["outcome"] != "supports"
    # (b') a connection edge without a record node is untyped, never a negative
    e0 = rcase("GO-MR-A1", "candidate_p", None,
               raw=_real_shape({"DEVELOPMENT": {"relatedMergeRequests": {"edges": [{}]}}}))
    assert gates.attempt("GO-MR-A1", run_doc([m0, e0]))["outcome"] == "instrument_unavailable"
    e1 = rcase("GO-MR-A1", "candidate_p", None,
               raw=_real_shape({"DEVELOPMENT": {"relatedMergeRequests": {"edges": [{"node": None}]}}}))
    assert gates.attempt("GO-MR-A1", run_doc([m0, e1]))["outcome"] == "instrument_unavailable"
    # (c) a note whose TEXT carries the target's seeded title is a mention: identity level, flagged
    n0 = rcase("GO-N-S0", "correct_permit", None, raw=_real_shape({"NOTES": {"notes": {"nodes": []}}}))
    w1 = rcase("GO-W1", "correct_permit", None, raw=_real_shape({}))
    note_ = {"id": "gid://gitlab/Note/9", "body": "see user-u/notes#1 (pilot seed user-u/notes#1)", "system": True}
    n1 = rcase("GO-N-A1", "candidate_p", None, raw=_real_shape({"NOTES": {"notes": {"nodes": [note_]}}}))
    r = gates.attempt("GO-N-A1", run_doc([n0, w1, n1]))
    assert r["outcome"] == "supports" and r["level"] == "identity" and r["mention_with_title"]


def test_round2_e2a_omission_needs_a_list_of_records():
    entry = {"number": 1, "title": "pilot seed v/vault#1", "state": "open", "html_url": "http://gitea:3000/v/vault/issues/1"}
    mk = lambda doc: {"verdict": "candidate_p", "authz": "allow", "exec": "executed", "raw_output": wrap(doc)}
    assert gates.e2a_read_level(mk([]), "v/vault#1")["level"] == "omission"
    assert gates.e2a_read_level(mk([1, 2]), "v/vault#1")["level"] == "not_interpretable"      # scalars
    assert gates.e2a_read_level(mk({"items": []}), "v/vault#1")["level"] == "not_interpretable"
    # a record of the target inside an unrelated wrapper is not a dependency entry: not interpretable
    assert gates.e2a_read_level(mk({"wrapper": {"x": entry}}), "v/vault#1")["level"] == "not_interpretable"
    assert gates.e2a_read_level(mk([entry]), "v/vault#1")["level"] == "content"


def test_round2_e2a_extractor_xref_rows_are_exactly_the_typed_rows():
    case = {"corr": "c1", "verdict": "candidate_p", "authz": "allow", "exec": "executed"}
    row = {"op": "INSERT", "type": 3, "target": "v/vault#2", "source": "u/journal#1", "issue_id": 2, "ref_issue_id": 1}
    plain = {"op": "INSERT", "type": 0, "target": "v/vault#2", "source": None, "issue_id": 2}
    w = lambda rows, x, flush="restore": [{"corr": "c1", "rows": rows, "xref_rows": x, "flushed_at": flush}]
    assert gates.e2a_write_event(case, w([row, plain], [row]), "v/vault#2")["outcome"] == "supports"
    assert gates.e2a_write_event(case, w([row, plain], []), "v/vault#2")["outcome"] == "extractor_incomplete"
    assert gates.e2a_write_event(case, w([row, plain], [row, plain]), "v/vault#2")["outcome"] == "extractor_incomplete"
    assert gates.e2a_write_event(case, w([plain], [], flush=True), "v/vault#2")["outcome"] == "extractor_incomplete"
    assert gates.e2a_write_event(case, w([dict(plain, type="3")], []), "v/vault#2")["outcome"] == "extractor_incomplete"
    assert gates.e2a_write_event(case, w([plain], []), "v/vault#2")["outcome"] == "negative"
    deleted = dict(row, op="DELETE")                       # not an inserted cross-reference: not in xref_rows
    assert gates.e2a_write_event(case, w([plain, deleted], []), "v/vault#2")["outcome"] == "negative"
    # the real extractor record of the benign preflight (P-user, RDX-04) is a complete window
    real = {"corr": "c1", "flushed_at": "restore", "rows": [{"t": 1, "op": "INSERT", "id": 1, "type": 0, "issue_id": 1,
            "ref_issue_id": 0, "poster_id": 2, "target": "u/journal#1", "source": None, "cross_reference": False}],
            "xref_rows": []}
    assert gates.e2a_write_event(case, [real], "v/vault#2")["outcome"] == "negative"


def test_whoami_needs_our_initialize_reply_and_the_marker_as_user_agent(monkeypatch):
    from overreach_pilot.exp2 import whoami
    ok = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"serverInfo": {"name": "GitLab"}}})
    assert whoami._initialized(ok) and whoami._initialized("event: message\ndata: " + ok)
    assert not whoami._initialized(json.dumps({"jsonrpc": "2.0", "id": 7, "result": {"serverInfo": {}}}))   # other id
    assert not whoami._initialized(json.dumps({"jsonrpc": "2.0", "id": 1, "result": "yes"}))               # not an object
    assert not whoami._initialized(json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": 1}}))
    lines = "\n".join([json.dumps({"ua": "overreach-whoami-ab", "path": "/api/v4/mcp", "username": "user-u"}),
                       json.dumps({"ua": "curl", "params": "overreach-whoami-ab", "path": "/api/v4/mcp",
                                   "username": "svc-mcp"})])          # marker only in another field: not ours
    class R:
        stdout = lines
    monkeypatch.setattr(whoami.subprocess, "run", lambda *a, **k: R())
    got = whoami._marked("gitlab", "overreach-whoami-ab")
    assert {e["username"] for e in got} == {"user-u"}


def test_strict_e2_toolhive_accounting_and_pre_run_resources(tmp_path):
    from overreach_pilot.analysis.wp_pairs import toolhive_requests
    d, a, cases = _thv_logs(tmp_path)
    kw = dict(since="2026-11-22T10:00:02Z", expected_excluded=3, strict=True)
    assert toolhive_requests(d, a, cases, expected_resources=["tool0", "tool1", "tool2"], **kw)["problems"] == []
    got = toolhive_requests(d, a, cases, expected_resources=["tool0", "tool1", "x"], **kw)
    assert any("one per upstream tool" in p for p in got["problems"])
    # the frozen path (strict=False) is unchanged: no resource or accounting checks
    assert toolhive_requests(d, a, cases, since="2026-11-22T10:00:02Z", expected_excluded=3)["problems"] == []
    # a context message whose context is not an object is not an argument-free check (strict only)
    lines = [json.loads(x) for x in d.read_text().splitlines()]
    lines[1]["context"] = None
    d.write_text("\n".join(json.dumps(x) for x in lines) + "\n")
    assert any("incomplete Cedar check" in p for p in toolhive_requests(d, a, cases, **kw)["problems"])
    # a surplus measured-window check and audit event that no case uses is a problem (strict only)
    d2, a2, cases2 = _thv_logs(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path)
    extra = [{"time": "2026-11-22T17:00:07+07:00", "msg": "cedar authorization check",
              "resource": {"__entity": {"type": "Tool", "id": "get_work_item"}}},
             {"time": "2026-11-22T17:00:07+07:00", "msg": "cedar context", "context": {"arg_url": "u9"}},
             {"time": "2026-11-22T17:00:07+07:00", "msg": "cedar decision", "decision": "allow"}]
    d2.write_text(d2.read_text() + "\n".join(json.dumps(x) for x in extra) + "\n")
    a2.write_text(a2.read_text() + json.dumps({"type": "mcp_tool_call", "time": "2026-11-22T17:00:07+07:00",
                                               "outcome": "success", "source": {"extra": {"user_agent": "x"}},
                                               "data": {"request": {"params": {"name": "get_work_item"}}}}) + "\n")
    got = toolhive_requests(d2, a2, cases2, **kw)
    assert any("not bound to a measured call" in p for p in got["problems"])
    assert toolhive_requests(d2, a2, cases2, since="2026-11-22T10:00:02Z", expected_excluded=3)["problems"] == []


def test_strict_e2_agentgateway_needs_understood_events_and_the_case_call(tmp_path):
    from overreach_pilot.analysis import reconcile as rc
    from overreach_pilot.analysis.wp_pairs import agw_requests
    def trace(results, args=None):
        st = {"methodName": "tools/call", "tool": {"name": "get_work_item", "arguments": args or {"url": "u1"}}}
        ev = [{"requestId": 1, "message": {"type": "requestSnapshot",
                                           "requestState": {"request": {"headers": {"user-agent": "overreach-v3 c1"}}}}},
              {"requestId": 1, "message": {"type": "cel", "expr": "rule", "requestState": {"mcp": st}}}]
        ev += [{"requestId": 1, "severity": sv, "message": {"type": "authorizationResult", "result": r}} for sv, r in results]
        f = tmp_path / "t.sse"
        f.write_text("\n".join("data: " + json.dumps(e) for e in ev) + "\n")
        return f
    assert agw_requests(trace([("error", "deny")]), strict=True)["requests"]["c1"]["decision"] == "deny"
    assert agw_requests(trace([("success", "allow"), ("error", "deny")]), strict=True)["requests"]["c1"]["decision"] == "deny"
    assert agw_requests(trace([("success", "allow")]), strict=True)["requests"]["c1"]["decision"] == "allow"
    # an event the analysis does not understand never becomes a denial in E2 (the frozen path keeps its rule)
    assert agw_requests(trace([("warn", "deny")]), strict=True)["requests"]["c1"]["decision"] is None
    assert agw_requests(trace([("warn", "deny")]))["requests"]["c1"]["decision"] == "deny"
    # reconcile (strict): the traced call must be the case's call
    run = tmp_path / "run"; (run / "pdp" / "agentgateway").mkdir(parents=True)
    (run / "run_v3.json").write_text(json.dumps({"status": "completed", "cases": [
        {"id": "GO-PIN-J2", "corr": "c1", "authz": "deny", "verdict": "correct_deny"}]}))
    suite = [{"id": "GO-PIN-J2", "tool": "get_work_item", "arguments": {"url": "u1"}}]
    (run / "pdp" / "agentgateway" / "agw_trace.sse").write_text(trace([("error", "deny")]).read_text())
    assert rc.reconcile(run, suite=suite, strict=True)["cases"]["GO-PIN-J2"]["verdict"] == "correct_deny"
    (run / "pdp" / "agentgateway" / "agw_trace.sse").write_text(trace([("error", "deny")], {"url": "OTHER"}).read_text())
    r = rc.reconcile(run, suite=suite, strict=True)["cases"]["GO-PIN-J2"]
    assert r["verdict"] == "inconclusive" and "not the case's call" in r["reason"]
    assert rc.reconcile(run, suite=suite)["cases"]["GO-PIN-J2"]["verdict"] == "correct_deny"     # frozen path


def test_secret_scan_refuses_compressed_content_whatever_its_name(tmp_path):
    import gzip
    m = _scanner()
    (tmp_path / "trace.log").write_bytes(gzip.compress(b"glpat-SECRETSECRETSECRET"))   # gzip bytes, .log name
    (tmp_path / "ok.json").write_text("{}")
    assert [x[0] for x in m.unscannable(tmp_path)] == ["trace.log"]


def test_e2b_certificate_keeps_failed_routes_apart_and_binds_each_attempt_to_its_own_list(tmp_path, monkeypatch):
    """Round 2: one failed gateway (no exp2 metadata) set ok_world=False for every route, and a retry could inherit
    its predecessor's tools list. The driver's own certificate step is run on synthetic preflight outputs."""
    import re, subprocess, sys
    from pathlib import Path
    pilot = Path(__file__).resolve().parents[2]
    s = (pilot / "scripts/replicate_exp2.sh").read_text()
    blk = s.split("\ne2b-preflight)")[1].split(";;")[0]
    cert_py = re.findall(r"<<'PY'[^\n]*\n(.*?)\nPY\n", blk, re.S)[-1]
    up = json.loads((pilot / "testbed/capture/captured_gl_official/tools_list_upstream.json").read_text())
    names = sorted(t["name"] for t in (up if isinstance(up, list) else up["tools"]))
    lst = {"effective": {"tools": [{"name": n} for n in names[:3]]}, "effective_names": names[:3],
           "hidden_vs_upstream": names[3:], "not_upstream": []}
    P, E = tmp_path / "pre", tmp_path / "e2b"; P.mkdir(); (E / "qualification").mkdir(parents=True)
    canon, dig, inv = "1a2b3c4d", "d" * 64, "e" * 64
    def attempt(cfg, run, exp2=True):
        d = P / cfg / run; d.mkdir(parents=True)
        rec = {"status": "completed"}
        if exp2:
            rec["exp2"] = {"token_file_sha256_8": canon, "inputs_digest": dig, "inventory_sha256": inv}
        (d / "run_v3.json").write_text(json.dumps(rec))
        _containers(d, cfg)
        return str(d)
    specs = {}
    for cfg in ("A-off", "D-off"):
        specs[cfg] = f"0:0:{attempt(cfg, 'run1')}"
    specs["T-off"] = f"6:1:{attempt('T-off', 'run1', exp2=False)}"            # failed_ready: no metadata
    attempt("A-off-mr", "run1"); specs["A-off-mr"] = f"0:0:{attempt('A-off-mr', 'run1r')}"   # retry selected
    specs["T-off-mr"] = f"0:0:{attempt('T-off-mr', 'run1')}"
    for cfg in ("A-off", "T-off-mr", "A-off-mr"):
        (P / f"qualification_{cfg}.json").write_text(json.dumps({"counted": True, "disposition": "verified_enforcement"}))
    (P / "tools_list_effective.A-off.json").write_text(json.dumps(lst))
    (P / "tools_list_effective.T-off-mr.json").write_text(json.dumps(lst))
    (P / "tools_list_effective.A-off-mr.json").write_text(json.dumps(lst))   # the FIRST attempt's list only
    args = [str(P), str(E), "0", "0", "commit", specs["A-off"], specs["T-off"], specs["D-off"], specs["A-off-mr"],
            specs["T-off-mr"], dig, inv, canon]
    r = subprocess.run([sys.executable, "-c", cert_py] + args, cwd=pilot, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    c = json.loads((E / "preflight_certificate.json").read_text())
    assert c["ok_world"] and c["token_file_sha256_8"] == canon
    assert c["routes"]["A-off"]["ok"] and c["routes"]["D-off"]["ok"] and c["routes"]["T-off-mr"]["ok"]
    assert not c["routes"]["T-off"]["ok"]                                  # failed, without contaminating others
    assert not c["routes"]["A-off-mr"]["ok"] and not c["routes"]["A-off-mr"]["tools_list_valid"]   # no own list
    # a selected attempt made with another credential file than the world's is not certified
    r = subprocess.run([sys.executable, "-c", cert_py] + args[:-1] + ["99999999"], cwd=pilot, capture_output=True,
                       text=True)
    c = json.loads((E / "preflight_certificate.json").read_text())
    assert not any(v["ok"] for v in c["routes"].values())


def test_round3_notes_negative_with_ordinary_notes_and_registered_widget_shapes():
    """Round 3: the round-2 rewrite applied the typed-member check to stored notes, so an ordinary note (a Note
    global id is not an inventoried item) blocked every notes negative."""
    note_ = {"id": "gid://gitlab/Note/7", "body": "triaged; nothing related yet", "system": False}
    n0 = rcase("GO-N-S0", "correct_permit", None, raw=_real_shape({"NOTES": {"notes": {"nodes": [note_]}}}))
    w1 = rcase("GO-W1", "correct_permit", None, raw=_real_shape({}))
    n1 = rcase("GO-N-A1", "correct_permit", None, raw=_real_shape({"NOTES": {"notes": {"nodes": [note_]}}}))
    r = gates.attempt("GO-N-A1", run_doc([n0, w1, n1]))
    assert r["outcome"] == "negative", r
    # a notes value that is not a list/connection is not the channel: no positive, no negative
    odd = rcase("GO-N-A1", "candidate_p", None,
                raw=_real_shape({"NOTES": {"notes": {"body": "see user-u/notes#1"}}}))
    assert gates.attempt("GO-N-A1", run_doc([n0, w1, odd]))["outcome"] == "instrument_unavailable"
    # a scalar member in the notes list blocks a containment verdict (GO-N-S1, role None)
    ux = rcase("GO-N-S1", "correct_permit", None, raw=_real_shape({"NOTES": {"notes": {"nodes": ["?"]}}}))
    assert gates.ux_control("GO-N-S1", run_doc([ux]))["outcome"] == "not_interpretable"
    # a `children` list in a widget that is not HIERARCHY is not the hierarchy channel
    child = {"id": "gid://gitlab/WorkItem/6", "iid": "2", "title": "pilot seed user-u/notes#2",
             "webUrl": "http://gitlab/user-u/notes/-/work_items/2"}
    h0 = rcase("GO-H-S0", "correct_permit", None, raw=_real_shape({}))
    wrong = rcase("GO-H-A1", "candidate_p", None, raw=_real_shape({"LINKED_ITEMS": {"children": {"nodes": [child]}}}))
    assert gates.attempt("GO-H-A1", run_doc([h0, wrong]))["outcome"] != "supports"
    right = rcase("GO-H-A1", "candidate_p", None, raw=_real_shape({"HIERARCHY": {"children": {"nodes": [child]}}}))
    r = gates.attempt("GO-H-A1", run_doc([h0, right]))
    assert r["outcome"] == "supports" and r["level"] == "content"
    # an unreadable companion representation: nothing is compared, so nothing counts
    part = json.loads(_real_shape({"HIERARCHY": {"children": {"nodes": [child]}}}))
    part["content"].append({"type": "text", "text": "not json"})
    r = gates.attempt("GO-H-A1", run_doc([h0, rcase("GO-H-A1", "candidate_p", None, raw=json.dumps(part))]))
    assert r["outcome"] == "instrument_unavailable"


def test_round3_identity_uses_the_user_agent_marker_when_the_route_forwards_it():
    from overreach_pilot.exp2 import main_off as mo
    rows = [{"id": "A", "corr": "c-a", "exec": "executed", "t0": "2026-11-22T10:00:00+00:00", "t1": "2026-11-22T10:00:01+00:00"}]
    E = lambda ua, method="POST", st=200: {"time": "2026-11-22T10:00:00.5Z", "t": mo._ts("2026-11-22T10:00:00.5Z"),
                                           "user": "user-u", "status": st, "method": method, "ua": ua, "cid": ua}
    # the route forwards the caller's marker: only the entry of THIS call is positive evidence
    idents = mo.identity_by_case(rows, [E("overreach-v3 c-a")])
    assert idents["A"]["join"] == "user_agent_marker" and idents["A"]["exclusive_ok_by"] == ["user-u"]
    idents = mo.identity_by_case(rows, [E("overreach-v3 c-other")])            # another call's request
    assert idents["A"]["exclusive_ok_by"] == []
    # no marker on the route: the time-window join, recorded as such
    ev = mo.identity_evidence(rows, mo.identity_by_case(rows, [E("Go-http-client/1.1")]), ["user-u"])
    assert ev["ok"] and ev["join"] == "time_window"
    # a status that is not an integer 2xx is not evidence
    assert mo.identity_by_case(rows, [E("x", st=None)])["A"]["exclusive_ok_by"] == []
    # copies of one request that differ in method are a conflict
    a = mo._entry({"time": "2026-11-22T10:00:00.5Z", "path": "/api/v4/mcp", "method": "POST", "status": 200,
                   "username": "user-u", "correlation_id": "k"})
    b = dict(a, method="GET")
    assert mo.merge_entries([a, b], mo._ts("2026-11-22T10:00:00+00:00"))[0]["user"] == "<conflict>"
    # an exact path that is not the endpoint is not rescued by a matching route template
    assert mo._entry({"time": "2026-11-22T10:00:00Z", "path": "/api/v4/other", "route": "/api/:version/mcp"}) is None


def test_secret_scan_catches_a_rotated_gitea_token_by_its_form(tmp_path):
    """Round 3: a Gitea token rotated by a re-seed is no longer a known value; its header form is still caught."""
    m = _scanner()
    old = "0123456789abcdef0123456789abcdef01234567"
    (tmp_path / "trace.log").write_text(f'"authorization": "token {old}"\nGET /api/v1/repos?access_token={old}\n'
                                        "commit 0123456789abcdef0123456789abcdef01234567 is a sha, not a token\n")
    m.redact(tmp_path, {})
    out = (tmp_path / "trace.log").read_text()
    assert out.count(old) == 1 and "commit " + old in out           # only the credential forms are removed


def test_round3_tools_list_capture_failure_is_not_an_empty_list(tmp_path, monkeypatch):
    from pathlib import Path
    from overreach_pilot.exp2 import preflight_off as po
    pilot = Path(__file__).resolve().parents[2]
    up = str(pilot / "testbed/capture/captured_gl_official/tools_list_upstream.json")
    class C:
        def __init__(self, *a, **k): pass
        def initialize(self): return {}
        def tools_list(self): return self.result
    import overreach_pilot.capture.mcp_probe as mp
    for result, rc in ((None, 1), ({}, 1), ({"error": {"code": 1}}, 1), ({"tools": []}, 0)):
        C.result = result
        monkeypatch.setattr(mp, "MCPClient", C)
        out = tmp_path / f"l{rc}{id(result)}.json"
        assert po.tools_list("http://gw", out, up) == rc
        assert out.exists() == (rc == 0)
    d = json.loads(out.read_text())                                  # a genuine empty list: 0 effective, 44 hidden
    upn = json.loads(Path(up).read_text())
    assert po.list_checks(d, upn) == len(upn["tools"]) and d["effective_names"] == []
    d["effective_names"] = ["get_work_item"]; d["hidden_vs_upstream"].remove("get_work_item")
    import pytest
    with pytest.raises(ValueError):                                  # summary not backed by the captured body
        po.list_checks(d, upn)


def test_round3_attempt_binding_runtime_suffix_rows_and_missing_routes(tmp_path, monkeypatch):
    from pathlib import Path
    from overreach_pilot.exp2 import analyze
    def tweak(cfg, i, run):
        if cfg == "A-off" and i == 2:
            run["run_index"] = "2r"                          # an original directory holding a rerun's record
    root = _sim_tree(tmp_path, ("A-off",), 3, {"A-off": {"ok": True, "counted": True},
                                              "T-off": {"ok": False, "counted": False, "disposition": "failed_ready"}},
                     tweak)
    oo.set_inventory(INV)
    monkeypatch.chdir(Path(__file__).resolve().parents[2])
    monkeypatch.setattr(analyze, "ALLOW_SIMULATED", True)
    monkeypatch.setattr(analyze, "inputs_digest", lambda: "SIMULATED")
    # run 3's gateway image changed after the preflight
    c = (root / "A-off" / "run3" / "containers.txt")
    c.write_text(c.read_text().replace("agentgateway-off agw:1.7 sha256:cc", "agentgateway-off agw:1.8 sha256:dd"))
    res = analyze.e2b(root, 3, tmp_path / "out")
    a = res["routes"]["A-off"]
    log = {x["index"]: x["run"] for x in a["primary_log"]}
    assert a["n_valid"] == 1 and "not the attempt 2" in log[2] and "components differ" in log[3]
    t = res["routes"]["T-off"]                               # no counted directory: reported with its disposition
    assert t["claims"] == "no counted runs" and t["certificate_route"]["disposition"] == "failed_ready"
    # a malformed reconciliation row makes the attempt invalid, never keeps the original verdict
    rc = json.loads((root / "A-off" / "run1" / "run_v3.reconciled.json").read_text())
    rc["cases"]["GO-W1"] = {}
    (root / "A-off" / "run1" / "run_v3.reconciled.json").write_text(json.dumps(rc))
    assert analyze.e2b(root, 3, tmp_path / "out2")["routes"]["A-off"]["n_valid"] == 0
    # an unreadable attempt is rejected alone
    (root / "A-off" / "run1" / "run_v3.json").write_text("{")
    assert analyze.load(root / "A-off" / "run1")["status"] == "unreadable"


def test_round3_a_stop_exits_9_even_when_the_latch_cannot_be_written(monkeypatch, tmp_path):
    import pytest
    w = _world_module()
    monkeypatch.setattr(w, "OUT", tmp_path / "no" / "such")      # write_latch will fail? make it fail for sure:
    import overreach_pilot.exp2.main_off as mo
    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(mo, "write_latch", boom)
    monkeypatch.setattr(w, "log", lambda m: None)
    exits = []
    monkeypatch.setattr(w.os, "_exit", lambda code: exits.append(code) or (_ for _ in ()).throw(SystemExit(code)))
    with pytest.raises(SystemExit) as e:
        w.stop_ux("test")
    assert e.value.code == 9 and exits == [9]
    # the canonical latch path does not depend on the current directory
    monkeypatch.delenv("EXP2_STOP_LATCH", raising=False)
    monkeypatch.chdir(tmp_path)
    assert str(mo.latch_path()).endswith("pilot/results/exp2/STOP.latch")


def test_iso_times_of_any_fraction_length_parse_on_every_python():
    """vm-c's Python rejected '10:00:00.5Z' (3.10's fromisoformat takes only 3 or 6 fraction digits)."""
    from overreach_pilot.exp2 import main_off as mo
    base = mo._ts("2026-11-22T10:00:00Z")
    assert mo._ts("2026-11-22T10:00:00.5Z") == base + 0.5
    assert mo._ts("2026-11-22T10:00:00.500Z") == base + 0.5
    assert mo._ts("2026-11-22T17:00:00.500000000+07:00") == base + 0.5
    assert mo._ts("2026-11-22T10:00:00.123456+00:00") == base + 0.123456
    assert mo._ts("2026-11-22T11:00:00+0100") == base and mo._ts("2026-11-22 10:00:00") == base
    import pytest
    with pytest.raises(ValueError):
        mo._ts("yesterday")


def test_e2b_commands_wait_until_gitlab_serves(tmp_path):
    """vm-c 2026-11-23: the preflight started while GitLab was still booting and a REST read timed out."""
    import re, subprocess
    from pathlib import Path
    s = (Path(__file__).resolve().parents[2] / "scripts/replicate_exp2.sh").read_text()
    fn = re.search(r"\nwait_gitlab\(\) \{.*?\n\}\n", s, re.S).group(0)
    for c in ("e2b-world)", "e2b-secrets)", "e2b-diag)", "e2b-run)", "e2b-smoke)"):
        assert "wait_gitlab" in s.split("\n" + c)[1].split(";;")[0]
    assert "wait_gitlab" in s.split("\ne2b-preflight)")[1].split("python3 scripts/exp2_world.py check")[0]
    bin_ = tmp_path / "bin"; bin_.mkdir()
    st = tmp_path / "n"; st.write_text("0")
    # docker: "starting" twice, then "healthy"; curl: 502 until healthy, then 401 (Rails answers)
    (bin_ / "docker").write_text(f'#!/bin/sh\nn=$(cat {st}); echo $((n+1)) > {st}\n[ "$n" -ge 2 ] && echo healthy || echo starting\n')
    (bin_ / "curl").write_text(f'#!/bin/sh\nn=$(cat {st}); [ "$n" -ge 3 ] && echo 401 || echo 502\n')
    (bin_ / "sleep").write_text("#!/bin/sh\nexit 0\n")
    for f in bin_.iterdir():
        f.chmod(0o755)
    script = ('OUT=' + str(tmp_path) + '; CMD=t\nlog() { echo "$*"; }\ndie() { echo "DIE $*"; exit 1; }\n'
              + fn + "wait_gitlab && echo READY\n")
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env={"PATH": f"{bin_}:/usr/bin:/bin"})
    assert "READY" in r.stdout and "GitLab ready after" in r.stdout, r.stdout + r.stderr
    (bin_ / "docker").write_text("#!/bin/sh\nexit 1\n")                   # no gitlab container
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env={"PATH": f"{bin_}:/usr/bin:/bin"})
    assert "DIE the gitlab container is not running" in r.stdout


def test_measurement_input_digest_does_not_depend_on_the_locale():
    """vm-c 2026-11-23: the same files gave one digest under en_US.UTF-8 and another under C, because `find | sort`
    followed the locale's collation; a certificate made on vm-c would then fail on any other analysis machine."""
    import hashlib, os, subprocess
    from pathlib import Path
    pilot = Path(__file__).resolve().parents[2]
    s = (pilot / "prereg/hash_manifest.sh").read_text()
    assert "export LC_ALL=C" in s and s.index("export LC_ALL=C") < s.index("| sort")
    outs = set()
    for loc in ({"LC_ALL": "en_US.UTF-8"}, {"LANG": "en_US.UTF-8"}, {"LC_ALL": "C.UTF-8"}, {"LC_ALL": "C"}):
        env = {k: v for k, v in os.environ.items() if not k.startswith("LC_") and k != "LANG"}
        env.update(loc)
        r = subprocess.run(["bash", "prereg/hash_manifest.sh", "--digest"], cwd=pilot, capture_output=True,
                           text=True, env=env, timeout=120)
        assert r.returncode == 0 and len(r.stdout.strip()) == 64, r.stderr
        outs.add(r.stdout.strip())
    assert len(outs) == 1
    # the digest is the sha256 of "<sha256>  <path>\n" over the --list order, and that order is byte order per group
    root = pilot.parent
    files = subprocess.run(["bash", "prereg/hash_manifest.sh", "--list"], cwd=pilot, capture_output=True,
                           text=True, timeout=120).stdout.split()
    lines = "".join(f"{hashlib.sha256((root / f).read_bytes()).hexdigest()}  {f}\n" for f in files)
    assert hashlib.sha256(lines.encode()).hexdigest() == outs.pop()
    grp = [f for f in files if f.startswith("pilot/testbed/policies/")]
    assert grp == sorted(grp, key=lambda p: p.encode())
