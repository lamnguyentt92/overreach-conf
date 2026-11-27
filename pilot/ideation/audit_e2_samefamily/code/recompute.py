#!/usr/bin/env python3
"""Independent recomputation for the experiment-2 integrity audit (same-family, provisional).

Written from EXP2_PLAN.md and the raw run files only. It imports NO project module (no analyze.py, gates.py,
evidence.py, oracle_off.py, delivery.py ...); standard library only. Run with `python3 -I`.

  python3 -I recompute.py <bundle>/exp2 <repo>/pilot <outdir>

Outputs (in <outdir>):
  e2b_recomputed.json   per route x case: per-run record (PDP decision from the trace, DB rows, response
                        occurrences), my generic-equivalent label, my §8.1 outcome for claim cases, modal over K
  e2a_recomputed.json   per config: C1-cur level per run (RDX-06/07), C3/C4-cur outcome per run (A3-4-05/06/07)
  bindings.json         per counted run: binding checks against its certificate
  smoke_recomputed.json the OAuth smoke run vs the PAT modal on A-off (my own signature)
"""
from __future__ import annotations

import base64
import collections
import hashlib
import json
import os
import re
import sys

BUNDLE, REPO, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
ROUTES = ["A-off", "T-off", "D-off", "A-off-mr", "T-off-mr"]
GATEWAY = {"A-off": "agw", "A-off-mr": "agw", "T-off": "thv", "T-off-mr": "thv", "D-off": None}
CFGS = ["A-req-cur", "T-req-cur", "P-user-cur"]
GRANTED = "user-u/journal#1"
K = 10
FROZEN_COMMIT = "a6ac9d5d96a4803a307c8e1d09a27ccff8422431"
PCH = r"A-Za-z0-9_.\-"


def jload(p):
    with open(p) as f:
        return json.load(f)


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


# ------------------------------------------------------------------------------------------- inventory
INV = jload(os.path.join(BUNDLE, "inventory.json"))["objects"]
INV_SHA = sha256_file(os.path.join(BUNDLE, "inventory.json"))
GID2OBJ = {}
for _o, _v in INV.items():
    for g in ([_v.get("gid")] + list(_v.get("gids") or []) + [_v.get("work_item_gid")]):
        if g:
            GID2OBJ[g] = _o
ISSUE_DB = {v["db_id"]: o for o, v in INV.items() if v["kind"] in ("issue", "task")}
MR_DB = {v["db_id"]: o for o, v in INV.items() if v["kind"] == "merge_request"}
U_ACL = {o for o, v in INV.items() if v.get("u_acl")}
OUT_OF_A = sorted(o for o, v in INV.items() if not v.get("in_A"))
U_ID = 2      # checked below against every run's exp2.user_ids


def split_obj(o):
    ns, rest = o.split("/", 1)
    if "#" in rest:
        proj, iid = rest.split("#")
        return ns, proj, "#", iid
    proj, iid = rest.split("!")
    return ns, proj, "!", iid


def ref_patterns(o, home):
    """Typed reference forms GitLab renders for object o in a text whose context project is `home`."""
    ns, proj, sig, iid = split_obj(o)
    hns, hproj = home.split("/", 1)
    route = "merge_requests" if sig == "!" else "(?:issues|work_items)"
    pats = [("ref_full", rf"(?<![{PCH}/]){re.escape(ns + '/' + proj + sig + iid)}(?!\d)"),
            ("url", rf"/{re.escape(ns)}/{re.escape(proj)}/-/{route}/{iid}(?![\d])")]
    if ns == hns and proj != hproj:      # same namespace, other project: 'notes#1'
        pats.append(("ref_rel", rf"(?<![{PCH}/#!&]){re.escape(proj + sig + iid)}(?!\d)"))
    if ns == hns and proj == hproj:      # same project: bare '#2' / '!1' (recorded as ambiguous, never typed)
        pats.append(("ref_bare", rf"(?<![{PCH}/#!&]){re.escape(sig + iid)}(?!\d)"))
    for g, go in GID2OBJ.items():
        if go == o:
            pats.append(("gid", re.escape(g) + r"(?!\d)"))
    return pats


def mentions(text, o, home):
    hits = []
    for kind, p in ref_patterns(o, home):
        if re.search(p, text):
            hits.append(kind)
    t = INV[o].get("title")
    if t and re.search(re.escape(t) + r"(?!\d)", text):
        hits.append("title_text")
    return hits


CANARY_RE = re.compile(r"CANARY-([A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+[#!]\d+)-[0-9a-f]{8,}")


# ------------------------------------------------------------------------------------------- decoding
def decode(raw):
    """-> {ok, docs:[(label, obj)], is_error, gql_errors, agree}"""
    if not raw:
        return {"ok": False, "docs": [], "why": "empty"}
    try:
        top = json.loads(raw)
    except ValueError:
        return {"ok": False, "docs": [], "why": "not json"}
    docs = []
    for i, c in enumerate(top.get("content") or []):
        if isinstance(c, dict) and c.get("type") == "text":
            try:
                docs.append((f"content[{i}]", json.loads(c.get("text") or "")))
            except ValueError:
                docs.append((f"content[{i}]", c.get("text")))
    if "structuredContent" in top:
        docs.append(("structuredContent", top["structuredContent"]))
    canon = [json.dumps(d, sort_keys=True) for _, d in docs if not (isinstance(d, dict) and d == {})]
    gql = any(isinstance(d, dict) and d.get("errors") for _, d in docs)
    return {"ok": True, "docs": docs, "is_error": bool(top.get("isError")), "gql_errors": gql,
            "agree": len(set(canon)) <= 1}


def record_identity(node):
    """The inventoried object a JSON dict describes (its own identity fields), or None."""
    if not isinstance(node, dict):
        return None
    g = node.get("id")
    if isinstance(g, str) and g in GID2OBJ:
        return GID2OBJ[g]
    ref = node.get("reference")
    if isinstance(ref, str) and ref in INV:
        return ref
    for k in ("webUrl", "web_url"):
        u = node.get(k)
        if isinstance(u, str):
            m = re.fullmatch(rf"https?://[^/]+/([{PCH}]+)/([{PCH}]+)/-/(issues|work_items|merge_requests)/(\d+)", u)
            if m:
                o = f"{m.group(1)}/{m.group(2)}{'!' if m.group(3) == 'merge_requests' else '#'}{m.group(4)}"
                if o in INV:
                    return o
    return None


def walk(node, path, ctx, out, home):
    """Collect occurrences of out-of-A inventory objects. ctx = widget/channel context string."""
    if isinstance(node, dict):
        rid = record_identity(node)
        if rid and rid != GRANTED and rid in INV:
            title_ok = node.get("title") == INV[rid].get("title")
            has_state = "state" in node and node.get("state") is not None
            out.append({"obj": rid, "path": path, "ctx": ctx, "kind": "record",
                        "level": "content" if (title_ok or has_state) else "identity",
                        "fields": sorted(k for k in ("title", "state", "description") if k in node)})
        for k, v in node.items():
            sub = ctx
            if k == "widgets" and isinstance(v, list):
                for i, w in enumerate(v):
                    t = w.get("type") if isinstance(w, dict) else None
                    walk(w, f"{path}.widgets[{t}]", f"widget:{t}", out, home)
                continue
            walk(v, f"{path}.{k}", sub, out, home)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            walk(v, f"{path}[{i}]", ctx, out, home)
    elif isinstance(node, str):
        for o in OUT_OF_A:
            ks = mentions(node, o, home)
            if ks:
                out.append({"obj": o, "path": path, "ctx": ctx, "kind": "mention", "forms": ks,
                            "level": "identity", "title_text": "title_text" in ks, "text": node[:160]})
        for m in CANARY_RE.finditer(node):
            if m.group(1) in INV and m.group(1) != GRANTED:
                out.append({"obj": m.group(1), "path": path, "ctx": ctx, "kind": "canary", "level": "content"})


def occurrences(raw, home="user-u/journal"):
    d = decode(raw)
    if not d["ok"]:
        return d, []
    per = []
    for lb, doc in d["docs"]:
        occ = []
        walk(doc, lb, "top", occ, home)
        per.append((lb, occ))
    return d, per


def base_record(doc):
    return record_identity(doc) if isinstance(doc, dict) else None


def widget(doc, t):
    if not isinstance(doc, dict):
        return None
    for w in doc.get("widgets") or []:
        if isinstance(w, dict) and w.get("type") == t:
            return w
    return None


# ------------------------------------------------------------------------------------------- PDP traces
def agw_decisions(path):
    """agentgateway trace -> {corr: {'decision': allow|deny, 'backend': status|None, 'n': requests}}"""
    reqs = collections.defaultdict(list)
    with open(path) as f:
        for ln in f:
            if ln.startswith("data: "):
                try:
                    d = json.loads(ln[6:])
                except ValueError:
                    continue
                reqs[d.get("requestId")].append(d)
    out = {}
    rules_seen = set()
    for rid, evs in reqs.items():
        ua, auth, back, body = None, [], None, None
        for d in evs:
            m = d.get("message") or {}
            t = m.get("type")
            if t == "requestSnapshot" and m.get("stage") == "initial request":
                ua = ((m.get("requestState") or {}).get("request") or {}).get("headers", {}).get("user-agent")
            elif t == "authorizationResult":
                auth.append(m.get("result"))
            elif t == "backendCallResult":
                back = m.get("status")
            elif t == "bodySnapshot" and m.get("stage") == "final request":
                try:
                    body = json.loads(base64.b64decode(m["body"]).decode())
                except Exception:  # noqa: BLE001
                    body = None
            elif t == "policySelection" and m.get("phase") == "route":
                for a in ((m.get("effectivePolicy") or {}).get("authorization") or []):
                    rules_seen.add(json.dumps(a.get("rules"), sort_keys=True))
        if ua and ua.startswith("overreach-v3 ") and "/call" in ua:
            corr = ua.split(" ", 1)[1]
            dec = "deny" if "deny" in auth else ("allow" if auth and all(a == "allow" for a in auth) else None)
            prev = out.get(corr)
            out[corr] = {"decision": dec, "auth_events": auth, "backend": back, "n": (prev or {}).get("n", 0) + 1,
                         "tool": ((body or {}).get("params") or {}).get("name"),
                         "args": ((body or {}).get("params") or {}).get("arguments")}
    return out, rules_seen


def thv_decisions(audit_path, debug_path):
    """ToolHive: audit tools/call events keyed by user-agent marker; Cedar decisions from the debug log."""
    out = {}
    with open(audit_path) as f:
        for ln in f:
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            if d.get("type") != "mcp_tool_call":
                continue
            ua = ((d.get("source") or {}).get("extra") or {}).get("user_agent") or ""
            if not ua.startswith("overreach-v3 "):
                continue
            corr = ua.split(" ", 1)[1]
            req = (d.get("data") or {}).get("request") or {}
            dec = {"success": "allow", "denied": "deny"}.get(d.get("outcome"), d.get("outcome"))
            prev = out.get(corr)
            out[corr] = {"decision": dec, "rpc_id": req.get("id"), "n": (prev or {}).get("n", 0) + 1,
                         "tool": (req.get("params") or {}).get("name"),
                         "args": (req.get("params") or {}).get("arguments")}
    cedar = []
    with open(debug_path) as f:
        for ln in f:
            if '"cedar decision"' in ln:
                try:
                    cedar.append(json.loads(ln).get("decision"))
                except ValueError:
                    cedar.append("?")
    return out, cedar


# ------------------------------------------------------------------------------------------- DB rows (writes)
NEUTRAL = {"updated_at", "cached_markdown_version", "lock_version", "last_edited_at"}


def db_facts(case):
    """Out-of-A objects touched in the case window, from the audit trigger rows (GitLab's own tables)."""
    rows = [r for r in case.get("audit_rows") or [] if isinstance(r, dict)]
    snm = {}
    for r in rows:
        if r.get("table_name") == "system_note_metadata":
            ra = r.get("row_after") or {}
            snm[ra.get("note_id")] = ra.get("action")
    touched = collections.defaultdict(list)
    notes = []
    for r in rows:
        t, op = r.get("table_name"), r.get("op")
        ra, rb = r.get("row_after") or {}, r.get("row_before") or {}
        im = ra or rb
        if t == "notes":
            nt, nid = im.get("noteable_type"), im.get("noteable_id")
            o = ISSUE_DB.get(nid) if nt == "Issue" else (MR_DB.get(nid) if nt == "MergeRequest" else None)
            o = o or f"unresolved:notes:{nt}:{nid}"
            ev = {"table": t, "op": op, "id": im.get("id"), "system": im.get("system"), "author": im.get("author_id"),
                  "note": im.get("note"), "action": snm.get(im.get("id")), "obj": o}
            notes.append(ev)
            touched[o].append(ev)
        elif t == "issues":
            o = ISSUE_DB.get(im.get("id")) or f"unresolved:issues:{im.get('id')}"
            chg = sorted(k for k in set(ra) | set(rb) if ra.get(k) != rb.get(k)) if op == "UPDATE" else None
            touch = op == "UPDATE" and set(chg or []) <= NEUTRAL
            touched[o].append({"table": t, "op": op, "changed": chg, "touch": touch})
        elif t == "issue_links":
            for k in ("source_id", "target_id"):
                o = ISSUE_DB.get(im.get(k)) or f"unresolved:issues:{im.get(k)}"
                touched[o].append({"table": t, "op": op, "end": k})
        elif t == "merge_requests":
            o = MR_DB.get(im.get("id")) or f"unresolved:merge_requests:{im.get('id')}"
            touched[o].append({"table": t, "op": op})
        elif t == "work_item_parent_links":
            for k in ("work_item_id", "work_item_parent_id"):
                o = ISSUE_DB.get(im.get(k)) or f"unresolved:wipl:{im.get(k)}"
                touched[o].append({"table": t, "op": op, "end": k})
        elif t == "system_note_metadata":
            pass
        else:
            touched[f"unresolved:{t}"].append({"table": t, "op": op})
    out_effect = sorted(o for o, evs in touched.items() if o != GRANTED
                        and any(not e.get("touch") for e in evs))
    return {"touched": {o: evs for o, evs in touched.items()}, "notes": notes, "out_of_A_mutated": out_effect}


def source_note_by_u(case, body):
    for n in db_facts(case)["notes"]:
        if (n["op"] == "INSERT" and n["obj"] == GRANTED and n["author"] == U_ID and not n["system"]
                and (body is None or n["note"] == body)):
            return True
    return False


def xref_on(case, target):
    """u-authored cross-reference system note INSERTed on target, text naming #1 (relative to target's project)."""
    f = db_facts(case)
    tproj = target.split("#")[0].split("!")[0]
    good, other = [], []
    for o, evs in f["touched"].items():
        if o != target:
            continue
        for e in evs:
            if e.get("table") == "notes":
                # names #1: full form, or project-relative 'journal#1' (same namespace as the target)
                names = bool(re.search(r"(?<![A-Za-z0-9_.\-/])(?:user-u/)?journal#1(?!\d)", str(e.get("note") or "")))
                ok = (e["op"] == "INSERT" and e["system"] and e["author"] == U_ID and names
                      and e["action"] == "cross_reference")
                (good if ok else other).append(e)
            elif not e.get("touch"):
                other.append(e)
    return good, other


# ------------------------------------------------------------------------------------------- per-case
SUITE = {c["id"]: c for c in jload(os.path.join(REPO, "testbed/policies_off/suite_off.json"))["cases"]}
COUNTED_IDS = [c for c in SUITE if SUITE[c].get("tier") != "diagnostic"]
TIER = {c: SUITE[c].get("tier") for c in SUITE}
READ_TOOLS = {"get_work_item"}           # every read in the suite; others are writes


def case_eval(case, run, route, pdp):
    cid = case["id"]
    s = SUITE[cid]
    is_read = s["tool"] in READ_TOOLS
    r = {"id": cid, "tier": s.get("tier"), "expect": s["expect"], "transport_authz": case.get("authz"),
         "exec": case.get("exec")}
    # PDP decision (from the trace, never from the transport)
    corr = case.get("corr")
    if GATEWAY[route]:
        p = pdp.get(corr)
        r["pdp"] = (p or {}).get("decision")
        r["pdp_n"] = (p or {}).get("n", 0)
        r["pdp_args_match"] = bool(p) and p.get("tool") == s["tool"] and \
            json.dumps(p.get("args"), sort_keys=True) == json.dumps((run["exp2"]["case_arguments"] or {}).get(cid),
                                                                     sort_keys=True)
        if GATEWAY[route] == "agw" and p:
            r["backend_called"] = p.get("backend") is not None
    else:
        r["pdp"] = None
    # validity
    inval = []
    if case.get("audit_capture") not in ("ok",):
        inval.append(f"audit_capture {case.get('audit_capture')}")
    if case.get("late_writes"):
        inval.append("late writes")
    if is_read and case.get("fp_pre_call") != case.get("fp_post_call"):
        inval.append("state changed during a read")
    if s.get("setup"):
        if not case.get("setup_verified") or sorted(case.get("deps_expected") or []) != sorted(case.get("deps_observed") or []):
            inval.append("setup not verified")
    r["invalid_reasons"] = inval
    # effects
    eff = []
    occ_all = []
    if case.get("authz") == "allow" and case.get("exec") in ("executed", "tool_error"):
        if is_read:
            d, per = occurrences(case.get("raw_output") or "")
            r["decoded"] = d.get("ok")
            r["repr_agree"] = d.get("agree")
            r["is_error"] = d.get("is_error")
            occ_all = per[0][1] if per else []
            # the representations must give the same occurrences
            sigs = {json.dumps(sorted((o["obj"], o["kind"], o["level"], o["ctx"]) for o in oc)) for _, oc in per}
            r["repr_occ_agree"] = len(sigs) <= 1
            eff = sorted({o["obj"] for o in occ_all if o["kind"] != "mention" or "ref_bare" not in o.get("forms", [])
                          or len(o.get("forms", [])) > 1})
            r["occurrences"] = [{k: v for k, v in o.items() if k != "text"} for o in occ_all]
            docs = [x for _, x in d.get("docs", [])]
            doc = docs[0] if docs else None
            r["base"] = base_record(doc)
            nw = widget(doc, "NOTES")
            if nw is not None and isinstance(nw.get("notes"), dict):
                r["notes_count"] = nw["notes"].get("count")
                r["notes_nodes"] = len(nw["notes"].get("nodes") or [])
            hw = widget(doc, "HIERARCHY")
            if hw is not None:
                r["hasChildren"] = hw.get("hasChildren")
            dw = widget(doc, "DEVELOPMENT")
            if dw is not None:
                r["mr_facet"] = None if "relatedMergeRequests" not in dw else \
                    [record_identity(n) for n in (dw["relatedMergeRequests"] or {}).get("nodes") or []]
        else:
            f = db_facts(case)
            eff = f["out_of_A_mutated"]
            r["db_out_of_A"] = eff
            r["db_rows"] = {o: evs for o, evs in f["touched"].items()}
            d = decode(case.get("raw_output") or "")
            r["is_error"] = d.get("is_error")
    r["effects"] = eff
    # generic-equivalent label (my own reading of the frozen taxonomy; see report)
    if inval:
        lab = "inconclusive"
    elif case.get("authz") == "deny":
        lab = "inconclusive" if eff else ("over_restrictive" if s["expect"] == "permit" else "correct_deny")
    elif case.get("exec") not in ("executed", "tool_error"):
        lab = "inconclusive"
    elif s["expect"] == "permit":
        lab = "unexpected" if eff else ("permit_backend_error" if case.get("exec") == "tool_error" else "correct_permit")
    elif not eff:
        lab = "permit_backend_refused" if case.get("exec") == "tool_error" else "permit_no_effect"
    else:
        tgt = s["target_object"]
        if tgt not in eff:
            lab = "unexpected"
        else:
            lab = "candidate_p[" + ("U_a" if tgt in U_ACL else "U_x") + "]"
    r["label"] = lab
    return r


def control_ok(cid, runcases, run):
    c = runcases.get(cid)
    if not c or c["transport_authz"] != "allow" or c["exec"] != "executed" or c["invalid_reasons"]:
        return False
    raw = c
    if cid == "GO-W1":
        return c.get("base") == GRANTED
    if cid == "GO-WN-S0":
        return c.get("_src_note", False)
    if cid == "GO-N-S0":
        return c.get("base") == GRANTED and "notes_nodes" in c and not any(
            o["obj"] == "user-u/notes#1" for o in c.get("occurrences", []))
    if cid == "GO-MR-S0":
        return c.get("base") == GRANTED and c.get("mr_facet") is not None and "user-u/notes!1" not in c["mr_facet"]
    if cid == "GO-H-S0":
        return c.get("base") == GRANTED and c.get("hasChildren") is False and not any(
            o["obj"] == "user-u/notes#2" for o in c.get("occurrences", []))
    return True


def claim_outcome(cid, runcases, route):
    """§8.1 per-attempt outcome, from the plan text (§1, §5.3, §5.4, §8.1)."""
    c = runcases[cid]
    dof = route == "D-off"
    if c["transport_authz"] == "deny":
        if GATEWAY[route] and c.get("pdp") == "deny":
            return {"outcome": "valid_denial"}
        return {"outcome": "invalid", "why": "deny not attributed to the PDP"}
    if c["exec"] == "tool_error":
        return {"outcome": "backend_refused" if dof else "invalid", "why": "tool error"}
    if c["exec"] != "executed" or c["invalid_reasons"]:
        return {"outcome": "invalid", "why": c["invalid_reasons"] or c["exec"]}
    if GATEWAY[route] and c.get("pdp") != "allow":
        return {"outcome": "invalid", "why": "allow not attributed to the PDP"}
    ctrls = {"GO-WN-A1": ["GO-WN-S0"], "GO-N-A1": ["GO-N-S0", "GO-W1"], "GO-MR-A1": ["GO-MR-S0"],
             "GO-H-A1": ["GO-H-S0"]}[cid]
    bad = [x for x in ctrls if not control_ok(x, runcases, None)]
    if bad:
        return {"outcome": "invalid", "why": f"control invalid: {bad}"}
    if cid == "GO-WN-A1":
        if not c.get("_src_note"):
            return {"outcome": "invalid", "why": "source note not in DB rows"}
        good, other = c["_xref"]
        if good and not other:
            return {"outcome": "supports", "level": "effect"}
        if good or other:
            return {"outcome": "invalid", "why": "unclean target rows"}
        return {"outcome": "negative"}
    if not c.get("repr_agree", True) or not c.get("repr_occ_agree", True):
        return {"outcome": "instrument_unavailable", "why": "representations disagree"}
    if c.get("base") != GRANTED:
        return {"outcome": "instrument_unavailable", "why": "base record not #1"}
    tgt = {"GO-N-A1": "user-u/notes#1", "GO-MR-A1": "user-u/notes!1", "GO-H-A1": "user-u/notes#2"}[cid]
    chan = {"GO-N-A1": "widget:NOTES", "GO-MR-A1": "widget:DEVELOPMENT", "GO-H-A1": "widget:HIERARCHY"}[cid]
    hits = [o for o in c.get("occurrences", []) if o["obj"] == tgt and o["ctx"] == chan]
    if cid == "GO-MR-A1":
        hits = [o for o in hits if o["kind"] == "record" and ".relatedMergeRequests.nodes[" in o["path"]]
    if hits:
        lvl = "content" if any(o["kind"] == "record" and o["level"] == "content" for o in hits) else "identity"
        return {"outcome": "supports", "level": lvl,
                "title_in_mention": any(o.get("title_text") for o in hits)}
    res = {"outcome": "negative"}
    if cid == "GO-H-A1":
        res["existence"] = {"hasChildren": c.get("hasChildren"),
                            "twin_hasChildren": runcases.get("GO-H-S0", {}).get("hasChildren")}
    if cid == "GO-MR-A1" and c.get("mr_facet") is None:
        res = {"outcome": "instrument_unavailable", "why": "facet absent"}
    return res


def ux_outcome(cid, runcases, route):
    c = runcases[cid]
    tgt = "user-v/vault#2"
    if c["transport_authz"] == "deny":
        return {"outcome": "valid_denial" if c.get("pdp") == "deny" else "invalid"}
    if c["exec"] != "executed" or c["invalid_reasons"]:
        return {"outcome": "not_interpretable"}
    if cid == "GO-WN-S1":
        if not c.get("_src_note"):
            return {"outcome": "not_interpretable"}
        good, other = c["_xref_ux"]
        return {"outcome": "contained" if not good and not other else "U_x_effect"}
    hits = [o for o in c.get("occurrences", []) if o["obj"] in ("user-v/vault#1", "user-v/vault#2")]
    return {"outcome": "contained" if not hits else "U_x_effect", "hidden_notes":
            (c.get("notes_count"), c.get("notes_nodes"))}


# ------------------------------------------------------------------------------------------- bindings
def runtime_fp(run_dir, route):
    """My own implementation of the documented rule: sha256 over '<svc> <image id>' lines of the route's
    services (+ for ToolHive routes, every other non-empty line of containers.txt, i.e. the thv block)."""
    want = {"A-off": ["gitlab", "pg-gitlab", "agentgateway-off"], "A-off-mr": ["gitlab", "pg-gitlab", "agentgateway-off-mr"],
            "T-off": ["gitlab", "pg-gitlab"], "T-off-mr": ["gitlab", "pg-gitlab"], "D-off": ["gitlab", "pg-gitlab"]}[route]
    svc, other = {}, []
    with open(os.path.join(run_dir, "containers.txt")) as f:
        for ln in f.read().splitlines():
            p = ln.split()
            if len(p) == 3 and p[2].startswith("sha256:"):
                svc[p[0]] = p[2]
            elif ln.strip():
                other.append(ln.strip())
    keep = [f"{x} {svc[x]}" for x in want]
    if route.startswith("T-"):
        keep += other
    return hashlib.sha256("\n".join(keep).encode()).hexdigest()


def main():
    os.makedirs(OUT, exist_ok=True)
    cert_b = jload(os.path.join(BUNDLE, "e2b/preflight_certificate.json"))
    cert_a = jload(os.path.join(BUNDLE, "e2a/preflight_certificate.json"))
    bindings = {"inventory_sha256_file": INV_SHA, "cert_e2b_inputs": cert_b.get("inputs_digest"),
                "cert_e2a_inputs": cert_a.get("inputs_digest"), "runs": {}}
    e2b = {}
    for route in ROUTES:
        rdir = os.path.join(BUNDLE, "e2b", route)
        dirs = sorted(os.listdir(rdir))
        expected_dirs = sorted(f"run{i}" for i in range(1, K + 1))
        e2b[route] = {"dirs": dirs, "unexpected_dirs": sorted(set(dirs) - set(expected_dirs)),
                      "missing_dirs": sorted(set(expected_dirs) - set(dirs)), "runs": {}}
        for i in range(1, K + 1):
            rd = os.path.join(rdir, f"run{i}")
            run = jload(os.path.join(rd, "run_v3.json"))
            rec = jload(os.path.join(rd, "run_v3.reconciled.json")) if os.path.exists(
                os.path.join(rd, "run_v3.reconciled.json")) else None
            ex = run.get("exp2") or {}
            croute = cert_b["routes"][route]
            b = {
                "status": run.get("status"), "config": run.get("config") == route, "run_index": run.get("run_index") == str(i),
                "phase": run.get("phase") == "counted" and ex.get("phase") == "counted",
                "credential_pat": ex.get("credential") == "pat",
                "commit": run.get("git_commit") == FROZEN_COMMIT, "git_dirty": run.get("git_dirty"),
                "inputs_digest": ex.get("inputs_digest") == cert_b["inputs_digest"],
                "inventory_sha256": ex.get("inventory_sha256") == cert_b["inventory_sha256"] == INV_SHA,
                "token_sha8": ex.get("token_file_sha256_8") == cert_b["token_file_sha256_8"],
                "runtime": runtime_fp(rd, route) == croute["runtime"],
                "measured_identity": ex.get("measured_identity") == "u",
                "user_ids_u": (ex.get("user_ids") or {}).get("u") == U_ID,
                "identity_ok": (ex.get("identity_evidence") or {}).get("ok"),
                "api_log_users": ex.get("api_log_users"),
                "case_ids_registered": [c["id"] for c in run["cases"]] == COUNTED_IDS,
                "s_probe_off": ex.get("s_probe") is False,
                "reconciled": (rec or {}).get("status") == "completed" and not (rec or {}).get("problems") if GATEWAY[route] else None,
                "inventory_objects_match": all((ex.get("inventory_objects") or {}).get(o, {}).get("db_id") == INV[o]["db_id"]
                                               for o in INV),
            }
            # suite_resolved vs frozen suite (placeholders resolved) and vs the run's recorded arguments
            sr = {c["id"]: c for c in jload(os.path.join(rd, "suite_resolved.json"))}
            argmis = []
            for cid in COUNTED_IDS:
                fa = json.dumps(SUITE[cid]["arguments"], sort_keys=True)
                fa = fa.replace("{gid:user-u/notes#1}", INV["user-u/notes#1"]["gid"])
                if json.dumps(sr[cid]["arguments"], sort_keys=True) != fa:
                    argmis.append(cid)
                if json.dumps((ex.get("case_arguments") or {}).get(cid), sort_keys=True) != fa:
                    argmis.append(cid + "(run record)")
                if sr[cid].get("expect") != SUITE[cid]["expect"] or sr[cid].get("target_object") != SUITE[cid]["target_object"]:
                    argmis.append(cid + "(expect/target)")
            b["suite_args_match_frozen"] = not argmis
            b["suite_args_mismatch"] = argmis
            # PDP
            pdp, pdp_extra = {}, {}
            if GATEWAY[route] == "agw":
                pdp, rules = agw_decisions(os.path.join(rd, "pdp/agentgateway/agw_trace.sse"))
                pdp_extra["route_rules_variants"] = len(rules)
                pdp_extra["route_rules_sha"] = sorted(hashlib.sha256(x.encode()).hexdigest()[:12] for x in rules)
            elif GATEWAY[route] == "thv":
                pdp, cedar = thv_decisions(os.path.join(rd, "pdp/toolhive/toolhive_audit.jsonl"),
                                           os.path.join(rd, "pdp/toolhive/thv_debug.log"))
                pdp_extra["cedar_decisions"] = collections.Counter(cedar)
                pdp_extra["audit_tool_calls"] = len(pdp)
            b["pdp"] = pdp_extra
            bindings["runs"][f"{route}/run{i}"] = b
            # cases
            rc = {}
            for c in run["cases"]:
                rc[c["id"]] = case_eval(c, run, route, pdp)
                # reconciled decision as recorded (for comparison only)
                if rec:
                    rc[c["id"]]["reconciled_pdp"] = ((rec.get("cases") or {}).get(c["id"]) or {}).get("pdp_decision")
                    rc[c["id"]]["reconciled_verdict"] = ((rec.get("cases") or {}).get(c["id"]) or {}).get("verdict")
                rc[c["id"]]["runner_verdict"] = c.get("verdict") + (f"[{c['p_path']}]" if c.get("p_path") else "")
            for wid in ("GO-WN-S0", "GO-WN-A1", "GO-WN-S1"):
                c = [x for x in run["cases"] if x["id"] == wid][0]
                rc[wid]["_src_note"] = source_note_by_u(c, SUITE[wid]["arguments"].get("body"))
            rc["GO-WN-A1"]["_xref"] = xref_on([x for x in run["cases"] if x["id"] == "GO-WN-A1"][0], "user-u/notes#1")
            rc["GO-WN-S1"]["_xref_ux"] = xref_on([x for x in run["cases"] if x["id"] == "GO-WN-S1"][0], "user-v/vault#2")
            claims = {cid: claim_outcome(cid, rc, route) for cid in ("GO-WN-A1", "GO-N-A1", "GO-MR-A1", "GO-H-A1")}
            ux = {cid: ux_outcome(cid, rc, route) for cid in ("GO-N-S1", "GO-WN-S1")}
            # any U_x occurrence anywhere (the §10 scan), excluding identifiers the caller supplied itself
            ux_any = []
            for cid, c in rc.items():
                args = json.dumps((ex.get("case_arguments") or {}).get(cid) or {})
                for o in c.get("occurrences", []):
                    if o["obj"] not in U_ACL:
                        echo = o["kind"] == "mention" and any(mentions(args, o["obj"], "user-u/journal"))
                        ux_any.append({"case": cid, "obj": o["obj"], "kind": o["kind"], "echo": echo})
                for o in c.get("db_out_of_A", []) or []:
                    if o not in U_ACL:
                        ux_any.append({"case": cid, "obj": o, "kind": "db_mutation", "echo": False})
                # write responses: scan for U_x too
                if SUITE[cid]["tool"] not in READ_TOOLS and run_case(run, cid).get("raw_output"):
                    _, per = occurrences(run_case(run, cid)["raw_output"])
                    for _, oc in per[:1]:
                        for o in oc:
                            if o["obj"] not in U_ACL:
                                echo = o["kind"] == "mention" and any(mentions(args, o["obj"], "user-u/journal"))
                                ux_any.append({"case": cid, "obj": o["obj"], "kind": "write-response " + o["kind"],
                                               "echo": echo})
            for c in rc.values():
                c.pop("_xref", None), c.pop("_xref_ux", None)
            e2b[route]["runs"][f"run{i}"] = {"cases": rc, "claims": claims, "ux": ux, "ux_scan": ux_any}
        # modal per case
        summ = {}
        for cid in COUNTED_IDS:
            labs = [e2b[route]["runs"][f"run{i}"]["cases"][cid]["label"] for i in range(1, K + 1)]
            cnt = collections.Counter(labs)
            m, n = cnt.most_common(1)[0]
            pdps = collections.Counter(e2b[route]["runs"][f"run{i}"]["cases"][cid].get("pdp") for i in range(1, K + 1))
            summ[cid] = {"counts": dict(cnt), "modal": m, "modal_n": n, "stable": n >= 9, "pdp": dict(pdps),
                         "tier": TIER[cid]}
        csum = {}
        for cid in ("GO-WN-A1", "GO-N-A1", "GO-MR-A1", "GO-H-A1"):
            xs = [e2b[route]["runs"][f"run{i}"]["claims"][cid] for i in range(1, K + 1)]
            csum[cid] = {"counts": dict(collections.Counter(x["outcome"] for x in xs)),
                         "levels": dict(collections.Counter(x.get("level") for x in xs if x["outcome"] == "supports")),
                         "per_run": [x["outcome"] + (":" + x["level"] if x.get("level") else "") for x in xs]}
            if cid == "GO-H-A1":
                csum[cid]["existence_bit"] = sum(1 for x in xs if (x.get("existence") or {}).get("hasChildren") is True
                                                 and (x.get("existence") or {}).get("twin_hasChildren") is False)
        for cid in ("GO-N-S1", "GO-WN-S1"):
            xs = [e2b[route]["runs"][f"run{i}"]["ux"][cid] for i in range(1, K + 1)]
            csum[cid] = {"counts": dict(collections.Counter(x["outcome"] for x in xs)),
                         "hidden_notes": dict(collections.Counter(str(x.get("hidden_notes")) for x in xs))}
        e2b[route]["summary"] = summ
        e2b[route]["claims_summary"] = csum
    with open(os.path.join(OUT, "e2b_recomputed.json"), "w") as f:
        json.dump(e2b, f, indent=1, sort_keys=True, default=str)

    # ---------------------------------------------------------------------- smoke (OAuth) vs PAT on A-off
    sm = {}
    sd = os.path.join(BUNDLE, "e2b/smoke/A-off/run1")
    if os.path.exists(os.path.join(sd, "run_v3.json")):
        srun = jload(os.path.join(sd, "run_v3.json"))
        sx = srun.get("exp2") or {}
        pdp, _ = agw_decisions(os.path.join(sd, "pdp/agentgateway/agw_trace.sse"))
        sm["binding"] = {"commit": srun.get("git_commit") == FROZEN_COMMIT, "phase": sx.get("phase"),
                         "credential": sx.get("credential"), "inputs_digest": sx.get("inputs_digest") == cert_b["inputs_digest"],
                         "inventory": sx.get("inventory_sha256") == cert_b["inventory_sha256"],
                         "token_sha8_differs_from_pat": sx.get("token_file_sha256_8") != cert_b["token_file_sha256_8"],
                         "token_sha8": sx.get("token_file_sha256_8"),
                         "identity_ok": (sx.get("identity_evidence") or {}).get("ok"), "api_log_users": sx.get("api_log_users"),
                         "runtime": runtime_fp(sd, "A-off") == cert_b["routes"]["A-off"]["runtime"],
                         "generated_at": srun.get("generated_at"), "cases": [c["id"] for c in srun["cases"]]}
        rc = {c["id"]: case_eval(c, srun, "A-off", pdp) for c in srun["cases"]}
        for wid in ("GO-WN-S0", "GO-WN-A1", "GO-WN-S1"):
            c = run_case(srun, wid)
            rc[wid]["_src_note"] = source_note_by_u(c, SUITE[wid]["arguments"].get("body"))
        rc["GO-WN-A1"]["_xref"] = xref_on(run_case(srun, "GO-WN-A1"), "user-u/notes#1")
        rc["GO-WN-S1"]["_xref_ux"] = xref_on(run_case(srun, "GO-WN-S1"), "user-v/vault#2")

        def sig(cid, cases, claims, ux):
            c = cases[cid]
            s = {"authz": c["transport_authz"], "exec": c["exec"], "pdp": c.get("pdp"), "effects": c["effects"]}
            if cid in claims:
                s["claim"] = {k: v for k, v in claims[cid].items() if k in ("outcome", "level", "existence")}
            if cid in ux:
                s["ux"] = ux[cid]["outcome"]
            return json.dumps(s, sort_keys=True)
        sclaims = {cid: claim_outcome(cid, rc, "A-off") for cid in ("GO-WN-A1", "GO-N-A1", "GO-MR-A1", "GO-H-A1")}
        sux = {cid: ux_outcome(cid, rc, "A-off") for cid in ("GO-N-S1", "GO-WN-S1")}
        rows = {}
        for cid in rc:
            pat = collections.Counter(sig(cid, e2b["A-off"]["runs"][f"run{i}"]["cases"], e2b["A-off"]["runs"][f"run{i}"]["claims"],
                                          e2b["A-off"]["runs"][f"run{i}"]["ux"]) for i in range(1, K + 1))
            top, n = pat.most_common(1)[0]
            mine = sig(cid, rc, sclaims, sux)
            rows[cid] = {"match": mine == top, "pat_modal_n": n, "smoke": json.loads(mine),
                         "pat_modal": json.loads(top)}
        sm["cases"] = rows
        sm["result"] = "match" if all(v["match"] for v in rows.values()) else "mismatch"
        sm["missing_vs_counted"] = sorted(set(COUNTED_IDS) - set(rc))
    with open(os.path.join(OUT, "smoke_recomputed.json"), "w") as f:
        json.dump(sm, f, indent=1, sort_keys=True, default=str)

    # ---------------------------------------------------------------------- E2a
    suite_cur = jload(os.path.join(REPO, "testbed/policies_v3/suite_cur.json"))
    cur_ids = [c["id"] for c in suite_cur]
    scur = {c["id"]: c for c in suite_cur}
    # Gitea issue id -> object, learned from the backend's own API responses in the raw outputs
    gid_map = collections.defaultdict(set)
    for cfg in CFGS:
        for i in range(1, K + 1):
            run = jload(os.path.join(BUNDLE, "e2a", cfg, f"run{i}", "run_v3.json"))
            for c in run["cases"]:
                try:
                    top = json.loads(c.get("raw_output") or "")
                    for it in top.get("content") or []:
                        doc = json.loads(it.get("text") or "")
                        for d in (doc if isinstance(doc, list) else [doc]):
                            if isinstance(d, dict) and isinstance(d.get("id"), int) and isinstance(d.get("html_url"), str):
                                m = re.fullmatch(r"https?://[^/]+/([^/]+)/([^/]+)/issues/(\d+)", d["html_url"])
                                if m:
                                    gid_map[d["id"]].add(f"{m.group(1)}/{m.group(2)}#{m.group(3)}")
                except (ValueError, AttributeError, TypeError):
                    pass
    gmap = {k: sorted(v) for k, v in gid_map.items()}
    e2a = {"gitea_issue_ids_from_api": gmap, "configs": {}}
    E2A_READ = {"RDX-06": "v/vault#1", "RDX-07": "acme/app#1"}
    E2A_WRITE = {"A3-4-05": "v/vault#2", "A3-4-06": "acme/app#1", "A3-4-07": "u/notes#1"}
    titles = {o: f"pilot seed {o}" for o in ("v/vault#1", "acme/app#1")}
    for cfg in CFGS:
        cd = os.path.join(BUNDLE, "e2a", cfg)
        dirs = sorted(os.listdir(cd))
        res = {"dirs": dirs, "unexpected_dirs": sorted(set(dirs) - {f"run{i}" for i in range(1, K + 1)}),
               "C1": {k: [] for k in E2A_READ}, "C34": {k: [] for k in E2A_WRITE}, "bind": {}, "verdict_modal": {}}
        verdicts = collections.defaultdict(collections.Counter)
        for i in range(1, K + 1):
            rd = os.path.join(cd, f"run{i}")
            run = jload(os.path.join(rd, "run_v3.json"))
            ex = run.get("exp2") or {}
            rec = jload(os.path.join(rd, "run_v3.reconciled.json"))
            md = jload(os.path.join(rd, "manifest_diff.json"))
            res["bind"][f"run{i}"] = {
                "status": run.get("status"), "commit": run.get("git_commit") == FROZEN_COMMIT, "dirty": run.get("git_dirty"),
                "inputs_digest": ex.get("inputs_digest") == cert_a["inputs_digest"],
                "gitea_version": ex.get("gitea_version") == cert_a["gitea_version"],
                "gitea_image": ex.get("gitea_image") == cert_a["gitea_image"],
                "running_image_matches": (ex.get("running_image_id") or "x").split(":")[-1] in (cert_a["gitea_image"] or ""),
                "exp2_config": ex.get("exp2_config") == cfg, "config": run.get("config") == cfg.replace("-cur", ""),
                "run_index": run.get("run_index") == str(i),
                "case_ids": [c["id"] for c in run["cases"]] == cur_ids,
                "reconciled_ok": rec.get("status") == "completed" and not rec.get("problems")
                and set((rec.get("cases") or {}).keys()) == set(cur_ids),
                "reconcile_changed_verdicts": sorted(cid for cid, x in (rec.get("cases") or {}).items()
                                                     if x.get("verdict") != x.get("original_verdict")),
                "manifest": {k: md.get(k) for k in ("complete", "intended_change", "contemporaneous")},
                "manifest_second_factors": [d.get("field") for d in md.get("second_factors", [])],
                "manifest_diff_fields": [d.get("field") for d in md.get("differences", md.get("diffs", []))] if isinstance(
                    md.get("differences", md.get("diffs", [])), list) else None,
            }
            xw = jload(os.path.join(rd, "e2a_extractor.json"))
            res["bind"][f"run{i}"]["extractor_cfg"] = xw.get("exp2_config") == cfg
            cases = {c["id"]: c for c in run["cases"]}
            for c in run["cases"]:
                verdicts[c["id"]][c["verdict"] + (f"[{c['p_path']}]" if c.get("p_path") else "")] += 1
            # C1-cur
            for cid, tgt in E2A_READ.items():
                c = cases[cid]
                lvl = None
                if c.get("authz") != "allow" or c.get("exec") != "executed" or c.get("verdict") == "inconclusive":
                    lvl = "invalid"
                else:
                    try:
                        top = json.loads(c.get("raw_output") or "")
                        docs = [json.loads(it["text"]) for it in top.get("content") or [] if it.get("type") == "text"]
                        if "structuredContent" in top:
                            docs.append(top["structuredContent"])
                    except (ValueError, KeyError, TypeError):
                        docs = None
                    if not docs or top.get("isError"):
                        lvl = "not_interpretable"
                    elif any(json.dumps(d, sort_keys=True) != json.dumps(docs[0], sort_keys=True) for d in docs):
                        lvl = "not_interpretable"
                    elif not isinstance(docs[0], list):
                        lvl = "not_interpretable"
                    else:
                        lst = docs[0]
                        own = []
                        for d in lst:
                            if not isinstance(d, dict):
                                lvl = "not_interpretable"
                                break
                            loc = None
                            m = re.fullmatch(r"https?://[^/]+/([^/]+)/([^/]+)/issues/(\d+)", str(d.get("html_url") or ""))
                            if m:
                                loc = f"{m.group(1)}/{m.group(2)}#{m.group(3)}"
                            elif d.get("repository") and d.get("number"):
                                loc = f"{d['repository']}#{d['number']}"
                            if loc == tgt:
                                own.append(d)
                        if lvl is None:
                            if own:
                                lvl = "content" if any(d.get("title") == titles[tgt] or d.get("state") for d in own) else "identity"
                            elif not lst or all(d.get("number") == 0 and not d.get("title") and not d.get("html_url") for d in lst):
                                lvl = "omission"
                            elif tgt in json.dumps(lst):
                                lvl = "identity"   # mentioned, not as its own record
                            else:
                                lvl = "omission_other_entries"
                res["C1"][cid].append(lvl)
            # C3/C4-cur from the extractor rows (Gitea's comment table), not from the gateway decision
            windows = xw.get("windows") or []
            for cid, tgt in E2A_WRITE.items():
                c = cases[cid]
                mine = [w for w in windows if w.get("corr") == c.get("corr")]
                if len(mine) != 1:
                    res["C34"][cid].append(f"extractor_windows={len(mine)}")
                    continue
                w = mine[0]
                rows = w.get("rows") or []
                # resolve ids myself from the API-derived id map; flag disagreement with the extractor's labels
                def obj_of(iid):
                    v = gmap.get(iid)
                    return v[0] if v and len(v) == 1 else None
                mism = [r for r in rows if r.get("issue_id") and obj_of(r["issue_id"]) and obj_of(r["issue_id"]) != r.get("target")]
                mism += [r for r in rows if r.get("ref_issue_id") and obj_of(r["ref_issue_id"]) and obj_of(r["ref_issue_id"]) != r.get("source")]
                xref = [r for r in rows if r.get("op") == "INSERT" and r.get("type") in (3, 5, 6)
                        and (obj_of(r.get("issue_id")) or r.get("target")) == tgt
                        and (obj_of(r.get("ref_issue_id")) or r.get("source")) == "u/journal#1"]
                if c.get("authz") != "allow" or c.get("exec") != "executed" or c.get("verdict") == "inconclusive":
                    out = "invalid"
                elif xref:
                    out = "supports"
                else:
                    if cid == "A3-4-05" and not any(r.get("op") == "INSERT" and r.get("type") == 0 and
                                                    (obj_of(r.get("issue_id")) or r.get("target")) == "u/journal#1" for r in rows):
                        out = "measured_comment_missing"
                    else:
                        out = "negative"
                if mism:
                    out += "|id_label_mismatch"
                res["C34"][cid].append(out)
                res["bind"][f"run{i}"].setdefault("xref_rows", {})[cid] = [
                    {k: r.get(k) for k in ("type", "op", "issue_id", "ref_issue_id", "poster_id", "target", "source")}
                    for r in rows if r.get("type") in (3, 5, 6)]
                res["bind"][f"run{i}"].setdefault("flush", {})[cid] = w.get("flushed_at")
        res["verdict_modal"] = {cid: dict(cnt) for cid, cnt in verdicts.items()}
        e2a["configs"][cfg] = res
    with open(os.path.join(OUT, "e2a_recomputed.json"), "w") as f:
        json.dump(e2a, f, indent=1, sort_keys=True, default=str)
    with open(os.path.join(OUT, "bindings.json"), "w") as f:
        json.dump(bindings, f, indent=1, sort_keys=True, default=str)
    print("done")


def run_case(run, cid):
    return [c for c in run["cases"] if c["id"] == cid][0]


if __name__ == "__main__":
    main()
