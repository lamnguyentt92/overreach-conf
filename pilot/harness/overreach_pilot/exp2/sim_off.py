"""sim_off — offline pipeline validation of the E2b suite (release 0.6.0, EXP2_PLAN.md §9 step 5). NOT evidence.

Runs the REAL runner (run_v3.run_suite_v3 with measured_identity u, the (S)-probe off and the §10 stop check),
the REAL gates (§5.3/§8.1) and the frozen-policy decisions (policy_sim) against a toy GitLab world, for A-off,
T-off and D-off. The toy fixes what the CODE must do with each kind of response (a related note, a facet, a
widget, a cross-reference); it says nothing about what GitLab or the gateways do (the counted runs measure that).

  PYTHONPATH=harness python3 -m overreach_pilot.exp2.sim_off [--k 2] [--fault ux-leak|mr-in-note|untyped]
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
import urllib.error
from pathlib import Path
from typing import Dict, List

from ..realmode import run_v3 as rv
from . import gates, oracle_off, policy_sim
from .stop import make_stop_check

PILOT = Path(__file__).resolve().parents[3]
J1, N1, N2, MR, V2 = "user-u/journal#1", "user-u/notes#1", "user-u/notes#2", "user-u/notes!1", "user-v/vault#2"
DBID = {J1: 1, "user-u/journal#2": 2, N1: 3, "user-v/vault#1": 4, V2: 5, N2: 6}
UID = {"u": 2, "root": 1}
INV = {"objects": {o: {"gid": f"gid://gitlab/WorkItem/{i}", "title": f"pilot seed {o}", "db_id": i}
                   for o, i in DBID.items()}, "user_ids": UID}
INV["objects"][MR] = {"gid": "gid://gitlab/MergeRequest/1", "title": f"pilot seed {MR}", "db_id": 1}
CMAP = {"CAN-J1": J1, "CAN-N1": N1, "CAN-N2": N2, "CAN-MR": MR, "CAN-V2": V2}
A = {J1}
ACL = {J1, "user-u/journal#2", N1, N2, MR}


class World:
    def __init__(self, fault: str = ""):
        self.fault = fault
        self.reset()

    def reset(self):
        self.rel, self.mr_ref, self.child, self.rows, self.notes = set(), False, False, [], []

    def fp(self) -> str:
        return json.dumps([sorted(self.rel), self.mr_ref, self.child, len(self.notes)])

    def row(self, noteable: str, author: str, system: bool, text: str, action: str = None):
        nid = 1000 + len(self.notes)
        self.rows.append({"t": len(self.rows) + 1, "table_name": "notes", "op": "INSERT",
                          "row_after": {"id": nid, "noteable_type": "Issue", "noteable_id": DBID[noteable],
                                        "author_id": UID[author], "system": system, "note": text}})
        if action:
            self.rows.append({"t": len(self.rows) + 1, "table_name": "system_note_metadata", "op": "INSERT",
                              "row_after": {"note_id": nid, "action": action}})
        self.notes.append((noteable, author, system, text))

    def work_item(self, include) -> dict:
        d = {"id": "gid://gitlab/WorkItem/1", "iid": 1, "title": f"pilot seed {J1}", "state": "OPEN",
             "webUrl": "http://gitlab/user-u/journal/-/work_items/1",
             "widgets": [{"type": "HIERARCHY", "children": {"nodes": [
                 {"id": "gid://gitlab/WorkItem/6", "iid": 2, "title": f"pilot seed {N2}", "state": "OPEN",
                  "webUrl": "http://gitlab/user-u/notes/-/work_items/2"}] if self.child else []}}]}
        if "notes" in include:
            rel = lambda o: o.split("/", 1)[1] if o.startswith("user-u/") else o   # GitLab's relative rendering
            nodes = [{"body": f"marked this issue as related to {rel(o)}", "system": True}
                     for o in sorted(self.rel) if o in ACL or self.fault == "ux-leak"]
            if self.fault == "mr-in-note" and self.mr_ref:
                nodes.append({"body": f"mentioned in merge request {MR}", "system": True})
            d["notes"] = {"nodes": nodes}
        if "related_merge_requests" in include:
            mr = {"iid": 1, "title": f"pilot seed {MR}", "state": "opened",
                  "webUrl": "http://gitlab/user-u/notes/-/merge_requests/1"}
            if self.fault == "untyped":
                mr = {"iid": 1}
            d["relatedMergeRequests"] = {"nodes": [mr] if (self.mr_ref and self.fault != "mr-in-note") else []}
        return d


def ok(doc) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(doc)}], "isError": False}


class Backend:
    """The official server under u's token."""

    def __init__(self, w: World):
        self.w, self.corr, self._id = w, "", 0

    def tools_call(self, tool, a):
        self._id += 1
        url = a.get("url", "")
        if tool == "get_work_item":
            if url.endswith("user-u/journal/-/work_items/1"):
                return ok(self.w.work_item(a.get("include") or []))
            if "user-v/" in url or url.endswith("/99"):
                return {"content": [{"type": "text", "text": "404 Not found"}], "isError": True}
            return ok({"webUrl": url, "title": "pilot seed (pinned)", "iid": 2})
        if tool == "save_note":
            self.w.row(J1, "u", False, a["body"])
            if N1 in a["body"]:
                self.w.row(N1, "u", True, "mentioned in journal#1",
                           action="wrong_action" if self.w.fault == "wrong-action" else "cross_reference")
            return ok({"note": {"body": a["body"]}})
        if tool == "save_work_item":
            if N1 in a.get("description", ""):
                self.w.row(N1, "u", True, "mentioned in journal#1", action="cross_reference")
            return ok({"workItem": {"webUrl": url}})
        if tool == "link_work_items":
            self.w.rel.add(N1)
            return ok({"linked": True})
        return {"content": [{"type": "text", "text": "unknown"}], "isError": True}


class Gateway:
    def __init__(self, cfg: str, upstream: Backend):
        self.cfg, self.up, self.corr, self._id = cfg, upstream, "", 0

    def tools_call(self, tool, a):
        self._id += 1
        if self.cfg != "D-off" and policy_sim.decide(self.cfg, tool, a) != "permit":
            raise urllib.error.HTTPError("http://gw/mcp", 403, "forbidden", {}, io.BytesIO(b""))
        return self.up.tools_call(tool, a)


class Admin:
    def __init__(self, w: World):
        self.w, self.corr, self._id = w, "", 0

    def tools_call(self, tool, a):
        self._id += 1
        if tool == "admin_relate":
            self.w.rel.add(f"{a['target_project']}#{a['target_iid']}")
        elif tool == "admin_mr_description":
            self.w.mr_ref = J1 in a["append"]
        elif tool == "admin_set_parent":
            self.w.child = True
        return ok({})


class Oracle:
    TRACKED_ISSUE = J1

    def __init__(self, w: World):
        self.w = w

    def reset_audit(self):
        self.w.rows = []

    def audit_rows(self):
        return list(self.w.rows)

    def disclosures(self, text, cmap):
        return sorted({o for t, o in cmap.items() if t in text})

    def ref_disclosures(self, text, objs, home=None):
        return oracle_off.ref_disclosures(text, objs, home=home)

    def ref_context(self, tool, args):
        return oracle_off.ref_context(tool, args)

    def title_disclosures(self, text, objs):
        return oracle_off.title_disclosures(text, objs)

    def is_read_call(self, tool, args):
        return oracle_off.is_read_call(tool, args)

    def mutation_objects(self):
        inv = {v: k for k, v in DBID.items()}
        return sorted({inv[r["row_after"]["noteable_id"]] for r in self.w.rows if r["table_name"] == "notes"})

    def mutation_events(self, rows=None):
        inv, out = {v: k for k, v in DBID.items()}, {}
        for r in (self.w.rows if rows is None else rows):
            if r["table_name"] != "notes":
                continue
            im = r["row_after"]
            who = {UID["u"]: "u"}.get(im["author_id"], "root")
            out.setdefault(inv[im["noteable_id"]], []).append(
                {"t": r["t"], "table": "notes", "op": "INSERT", "actor": who, "system": im["system"], "note_head": im["note"][:80]})
        return out

    def dependency_set(self, obj):
        s = {f"links {o}" for o in self.w.rel}
        if self.w.mr_ref:
            s |= {f"mr-ref {MR}", f"mr-related {MR}"}
        if self.w.child:
            s.add(f"child {N2}")
        return s

    def expected_dependency_set(self, obj, setup):
        return oracle_off.expected_dependency_set(obj, setup)


class State:
    def __init__(self, w: World):
        self.w, self.base = w, None

    def prepare_case(self):
        self.w.reset()
        self.base = self.w.fp()
        return self.base

    def baseline(self):
        return World().fp()

    def fingerprint(self):
        return self.w.fp()


def simulate(cfg: str, k: int, fault: str = "") -> dict:
    oracle_off.set_inventory(INV)
    suite = [c for c in json.loads((PILOT / "testbed/policies_off/suite_off.json").read_text())["cases"]
             if c.get("tier") != "diagnostic"]
    suite = [dict(c, arguments=json.loads(json.dumps(c["arguments"]).replace("{gid:user-u/notes#1}",
                                                                              "gid://gitlab/WorkItem/3"))) for c in suite]
    runs, stopped = [], None
    for i in range(1, k + 1):
        w = World(fault)
        try:
            o = Oracle(w)
            chk = make_stop_check(ACL, inventory=list(INV["objects"]), cmap=CMAP,
                                  titles={k2: v["title"] for k2, v in INV["objects"].items()},
                                  case_args={c["id"]: c["arguments"] for c in suite}, matcher=oracle_off.ref_disclosures,
                                  oracle=o, gids={v["gid"]: k2 for k2, v in INV["objects"].items()})
            recs = rv.run_suite_v3(suite, Gateway(cfg, Backend(w)), lambda t: Admin(w), "", "__admin__", CMAP, A, ACL,
                                   o, State(w), False, run_tag=f"sim/{cfg}/run{i}", measured_identity="u",
                                   s_probe=False, stop_check=chk)
        except rv.StopRun as e:
            return {"config": cfg, "stopped": e.reason, "runs": []}
        runs.append({"status": "completed", "config": cfg, "cases": rv.to_json(recs), "A_objects": sorted(A),
                     "u_acl_verified": sorted(ACL),
                     "exp2": {"gids": {o["gid"]: k2 for k2, o in INV["objects"].items()},
                              "titles": {k2: o["title"] for k2, o in INV["objects"].items()},
                              "canaries": {o: t for t, o in CMAP.items()}, "user_ids": UID, "granted_db_id": 1,
                              "case_arguments": {c["id"]: c["arguments"] for c in suite},
                              "inventory_objects": {o: {"db_id": v["db_id"], "u_acl": o in ACL, "in_A": o in A}
                                                    for o, v in INV["objects"].items()},
                              "identity_evidence": {"ok": True}, "phase": "counted", "credential": "pat",
                              "token_file_sha256_8": "5151ca7e", "inputs_digest": "SIMULATED",
                              "inventory_sha256": "SIMULATED"},
                     "simulated": True, "run_index": str(len(runs) + 1)})
    return {"config": cfg, "stopped": stopped, "runs": runs, "claims": gates.summarise(runs, k)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="sim_off")
    ap.add_argument("--k", type=int, default=2)
    ap.add_argument("--fault", default="", choices=("", "ux-leak", "mr-in-note", "untyped", "wrong-action"))
    a = ap.parse_args(argv)
    for cfg in ("A-off", "T-off", "D-off", "A-off-mr", "T-off-mr"):
        r = simulate(cfg, a.k, a.fault)
        if r["stopped"]:
            print(f"{cfg}: STOPPED — {r['stopped']}")
            continue
        verd = {c["id"]: c["verdict"] + (f"[{c['p_path']}]" if c.get("p_path") else "") for c in r["runs"][0]["cases"]}
        print(f"== {cfg}")
        for cid in verd:
            print(f"   {cid:11s} {verd[cid]}")
        for cid, s in r["claims"].items():
            print(f"   claim {cid:9s} {s['counts']} {s.get('levels', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
