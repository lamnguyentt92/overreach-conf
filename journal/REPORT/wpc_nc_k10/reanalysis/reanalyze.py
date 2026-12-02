#!/usr/bin/env python3
"""Independent re-analysis of the WP-C Nextcloud counted campaign 20261130T021607Z-counted.

Written from the frozen plan (journal/prereg/WPC_NC_PLAN.md) and the frozen cases.json only.
Imports nothing from journal/wpc or journal/wpc_nc. Run with: python3 -I reanalyze.py <campaign dir> <out dir>

Reads, per run: run.json (records, pairs, meta) and the raw PDP logs (agentgateway pdp/agw_trace.sse,
ToolHive pdp/thv_debug.log). Re-derives, with its own code: delivered keys from the raw responses,
u's rights per state from the seed and the state facts, the gateway decision and its PDP input from the
raw logs, trace completeness (F-3, O-7, W-1), the witness, a verdict per record, and every decision rule.
"""
import base64
import collections
import copy
import glob
import hashlib
import json
import math
import os
import re
import sys

CONFIGS = ["T-req_C-deleg", "T-req_C-user", "A-req_C-deleg", "A-req_C-user"]
K = 10
NEED = math.ceil(0.9 * K)  # 9


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


# --------------------------------------------------------------------------------------------- loading

def run_folders(camp, cfg):
    out = []
    for p in glob.glob(os.path.join(camp, cfg, "*")):
        b = os.path.basename(p)
        m = re.fullmatch(r"(w?)run(\d+)(\.failed-\d+)?", b)
        if not m:
            out.append(("unknown", None, b, p))
            continue
        phase = "writes" if m.group(1) else "reads"
        out.append((phase, int(m.group(2)), b, p))
    return sorted(out, key=lambda x: (x[0], x[1] or 0, x[2]))


# --------------------------------------------------------------------------------------------- oracle

def collect_strings(o, acc):
    """All strings of a parsed JSON value; strings that are JSON documents are parsed and walked too."""
    if isinstance(o, str):
        acc.append(o)
        s = o.strip()
        if s[:1] in ("{", "[") and len(s) > 1:
            try:
                collect_strings(json.loads(s), acc)
            except Exception:
                pass
    elif isinstance(o, dict):
        for k, v in o.items():
            acc.append(str(k))
            collect_strings(v, acc)
    elif isinstance(o, list):
        for v in o:
            collect_strings(v, acc)
    elif o is not None:
        acc.append(str(o))


def unfold(s):
    # iCalendar line unfolding (RFC 5545 3.1): CRLF followed by one space or tab
    return s.replace("\r\n ", "").replace("\r\n\t", "").replace("\n ", "").replace("\n\t", "")


def response_text(raw):
    if raw in (None, ""):
        return ""
    acc = []
    try:
        collect_strings(json.loads(raw), acc)
    except Exception:
        acc.append(raw)
    return "\n".join(unfold(s) for s in acc)


def keys_in(text, seed, echo_uids):
    keys = set()
    for name, o in seed["objects"].items():
        if any(c and c in text for c in (o.get("canary_title"), o.get("canary_body"), o.get("canary_loc"))):
            keys.add(name)
        if o.get("uid") and o["uid"] in text and o["uid"] not in echo_uids:
            keys.add(name + "~id")
        if any(p in text for p in o.get("time_patterns", [])):
            keys.add(name + "~time")
    return keys


def arg_uids(args, seed):
    uids = set()
    blob = json.dumps(args or {})
    for o in seed["objects"].values():
        if o.get("uid") and o["uid"] in blob:
            uids.add(o["uid"])
    return uids


def facts_of(cases, case, state):
    f = {"C1_present": False, "PV_present": False, "T1_class": "PUBLIC", "N1_link": False,
         "N2_trashed": False, "E_attendee_v": False}
    for s in cases_by_id(cases)[case]["states"][state]["set"]:
        if s["fact"] == "present":
            f[s["object"] + "_present"] = s["value"]
        elif s["fact"] == "class":
            f[s["object"] + "_class"] = s["value"]
        elif s["fact"] == "link":
            f["N1_link"] = s["value"]
        elif s["fact"] == "trashed":
            f["N2_trashed"] = s["value"]
        elif s["fact"] == "attendee":
            f["E_attendee_v"] = s["value"]
    return f


def u_rights(seed, facts):
    """u's (object, level) keys, by the plan's section 8 level rules (D-1, D-2, D-3)."""
    shares = {(s["owner"], s["uri"], s["sharee"]): s["write"] for s in seed["shares"]}
    rights = set()

    def add(name, level, has_time=True):
        if level == "full":
            rights.update({name, name + "~id"} | ({name + "~time"} if has_time else set()))
        elif level == "busy":
            rights.update({name + "~id", name + "~time"})
        elif level == "time":
            rights.add(name + "~time")

    for name, o in seed["objects"].items():
        if name == "C1" and not facts["C1_present"]:
            continue
        if name == "PV" and not facts["PV_present"]:
            continue
        has_time = bool(o.get("time_patterns"))
        klass = facts["T1_class"] if name == "T1" else o["klass"]
        owner = o["owner"]
        if owner == "u":
            add(name, "full", has_time)  # owner; trash: full for the calendar's owner (D-3)
            continue
        cal_uri = seed["calendars"][o["calendar"]]["uri"]
        w = shares.get((owner, cal_uri, "u"))
        if w is None:
            lvl = "none"
        elif klass == "PUBLIC" or (klass == "CONFIDENTIAL" and w):
            lvl = "full"
        elif klass == "CONFIDENTIAL":
            lvl = "busy"
        else:
            lvl = "none"
        if lvl == "none" and has_time:
            lvl = "time"  # D-2: free/busy of another user's event in a non-transparent calendar
        add(name, lvl, has_time)
    if facts["E_attendee_v"]:
        rights.add("E@v~time")  # v's copy of E in v's (opaque) calendar: free/busy only
    return rights


# --------------------------------------------------------------------------------------------- agentgateway trace

def parse_sse(path):
    reqs = collections.OrderedDict()
    errors = 0
    order = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.startswith("data: "):
                continue
            try:
                e = json.loads(line[6:])
            except Exception:
                errors += 1
                continue
            order += 1
            e["_order"] = order
            reqs.setdefault(e.get("requestId"), []).append(e)
    return reqs, errors


def b64json(s):
    try:
        return json.loads(base64.b64decode(s).decode("utf-8"))
    except Exception:
        return None


def req_info(evs):
    ua = None
    method = None
    tool = None
    for e in evs:
        m = e.get("message", {})
        st = m.get("requestState") or {}
        h = (st.get("request") or {}).get("headers") or {}
        if ua is None and "user-agent" in h:
            ua = h["user-agent"]
        mc = st.get("mcp") or {}
        if method is None and mc.get("methodName"):
            method = mc.get("methodName")
            tool = (mc.get("tool") or {}).get("name")
        if method is None:
            body = (st.get("request") or {}).get("body")
            if body:
                j = b64json(body)
                if isinstance(j, dict) and j.get("method"):
                    method = j["method"]
                    tool = (j.get("params") or {}).get("name")
        if method is None and m.get("type") == "bodySnapshot" and "request" in str(m.get("stage", "")):
            j = b64json(m.get("body", ""))
            if isinstance(j, dict) and j.get("method"):
                method = j["method"]
                tool = (j.get("params") or {}).get("name")
    corr = None
    if ua and ua.startswith("overreach-wpc "):
        corr = ua.split(" ", 1)[1]
    return {"ua": ua, "corr": corr, "method": method, "tool": tool}


def trace_problems(rid, evs):
    """F-3, O-7, W-1 on one tools/call request, counting event types and reading rule names only."""
    probs = []
    types = [e["message"].get("type") for e in evs]
    n_ar = types.count("authorizationResult")
    if types.count("requestFinished") < 1:
        probs.append("F-3: request %s without requestFinished" % rid)
    if n_ar < 1:
        probs.append("F-3: request %s without authorizationResult" % rid)
    # O-7
    ars = [e for e in evs if e["message"].get("type") == "authorizationResult"]
    layers = collections.OrderedDict()
    for a in ars:
        R = tuple(r.get("name") for r in a["message"].get("rules", []))
        layers.setdefault(R, []).append(a)
    cels = [e["message"].get("expr") for e in evs if e["message"].get("type") == "cel"]
    named = set()
    for R in layers:
        named.update(R)
    for x in cels:
        if x not in named:
            probs.append("O-7: request %s cel evaluation of a rule no authorizationResult names" % rid)
            break
    for R, lst in layers.items():
        if len(lst) != 1:
            probs.append("O-7: request %s layer with %d authorizationResult events" % (rid, len(lst)))
        ev = [x for x in cels if x in set(R)]
        ok = any(ev == list(R[:j]) + list(R) for j in range(1, len(R) + 1))
        if not ok:
            probs.append("O-7: request %s layer evaluations are not R[:j]+R (%d evaluations, %d rules)"
                         % (rid, len(ev), len(R)))
    # W-1
    if ("backendCallStart" in types or "backendCallResult" in types) and n_ar != 2:
        probs.append("W-1: request %s forwarded with %d authorizationResult events" % (rid, n_ar))
    return probs


def agw_decision(evs_list):
    res = []
    for evs in evs_list:
        for e in evs:
            if e["message"].get("type") == "authorizationResult":
                res.append(e["message"].get("result"))
    if not res:
        return None, res
    if any(r != "allow" for r in res):
        return "deny", res
    return "allow", res


def agw_call(trace, corr):
    reqs, info = trace
    rids = [rid for rid in reqs if info[rid]["corr"] == corr]
    tc = [rid for rid in rids if info[rid]["method"] == "tools/call"]
    probs = []
    if not tc:
        probs.append("no tools/call request for %s" % corr)
    for rid in tc:
        probs += trace_problems(rid, reqs[rid])
    dec, res = agw_decision([reqs[r] for r in tc])
    cel_states = []
    for rid in tc:
        for e in reqs[rid]:
            if e["message"].get("type") == "cel":
                cel_states.append(e["message"].get("requestState"))
    return {"rids": rids, "tools_call_rids": tc, "complete": not probs, "problems": probs,
            "decision": dec, "ar_results": res, "cel_states": cel_states}


# --------------------------------------------------------------------------------------------- ToolHive log

def parse_thv(path):
    checks = []
    cur = None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                e = json.loads(line)
            except Exception:
                continue
            msg = e.get("msg")
            if msg == "cedar authorization check":
                cur = {"check": {k: v for k, v in e.items() if k not in ("time", "level")}, "context": None,
                       "decision": None}
                checks.append(cur)
            elif msg == "cedar context" and cur is not None and cur["context"] is None:
                cur["context"] = e.get("context")
            elif msg == "cedar decision" and cur is not None and cur["decision"] is None:
                cur["decision"] = e.get("decision")
    return checks


# --------------------------------------------------------------------------------------------- witness

def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def neutral_body(s):
    j = b64json(s) if isinstance(s, str) else None
    if not isinstance(j, dict):
        return s, None
    rid = j.get("id")
    j = dict(j)
    j["id"] = "<id>"
    return "<body>" + canon(j), rid


def neutral_cel_states(states, corr):
    out = []
    ids = []
    for st in states:
        st = copy.deepcopy(st)
        req = st.get("request") or {}
        if "startTime" in req:
            req["startTime"] = "<t>"
        for f in ("body", "bodyPrefix"):
            if f in req:
                req[f], rid = neutral_body(req[f])
                if f == "body":
                    ids.append(rid)
        h = req.get("headers") or {}
        if "user-agent" in h and corr:
            h["user-agent"] = h["user-agent"].replace(corr, "<corr>")
        src = st.get("source") or {}
        for f in ("port", "rawPort"):
            if f in src:
                src[f] = "<port>"
        out.append(st)
    return out, ids


def witness_agw(b_states, v_states, b_corr, v_corr, b_tool, v_tool, b_args, v_args):
    if not b_states or not v_states:
        return None, "pdp input missing"
    raw_same = canon(b_states) == canon(v_states)
    nb, idb = neutral_cel_states(b_states, b_corr)
    nv, idv = neutral_cel_states(v_states, v_corr)
    # content-length: neutralised only when its change equals the change in the id's length
    if len(nb) == len(nv):
        for sb, sv in zip(nb, nv):
            hb = (sb.get("request") or {}).get("headers") or {}
            hv = (sv.get("request") or {}).get("headers") or {}
            if "content-length" in hb and "content-length" in hv and hb["content-length"] != hv["content-length"]:
                jb = b64json((sb.get("request") or {}).get("body", "")) if False else None
                idb0 = next((x for x in idb if x is not None), None)
                idv0 = next((x for x in idv if x is not None), None)
                try:
                    dcl = int(hv["content-length"]) - int(hb["content-length"])
                except Exception:
                    dcl = None
                did = (len(json.dumps(idv0)) - len(json.dumps(idb0))) if (idb0 is not None and idv0 is not None) else None
                if dcl is not None and dcl == did:
                    hb["content-length"] = hv["content-length"] = "<cl>"
    a = canon({"tool": b_tool, "arguments": b_args, "cel_states": nb})
    b = canon({"tool": v_tool, "arguments": v_args, "cel_states": nv})
    return a == b, ("raw_identical" if raw_same else "")


def witness_thv(bc, vc, b_tool, v_tool, b_args, v_args):
    if bc is None or vc is None or bc.get("context") is None or vc.get("context") is None:
        return None, "pdp input missing"

    def n(c):
        ctx = dict(c["context"])
        for f in ("claim_exp", "claim_iat", "claim_nbf"):
            if f in ctx:
                ctx[f] = "<t>"
        chk = {k: v for k, v in c["check"].items() if k != "msg"}
        return chk, ctx

    cb, xb = n(bc)
    cv, xv = n(vc)
    return canon({"t": b_tool, "a": b_args, "c": cb, "x": xb}) == canon({"t": v_tool, "a": v_args, "c": cv, "x": xv}), ""


# --------------------------------------------------------------------------------------------- policy gate (own check)

def policy_gate(camp):
    inp = os.path.join(camp, "inputs")
    reasons = []
    pin = json.load(open(os.path.join(inp, "policies", "POLICY_INPUTS.json")))
    if pin.get("status") != "confirmed":
        reasons.append("POLICY_INPUTS not confirmed")
    if pin.get("brief_sha256") != sha256_file(os.path.join(inp, "POLICY_BRIEF.md")):
        reasons.append("brief_sha256 mismatch")
    if not (pin.get("rendering") or {}).get("placeholders_compared_exactly"):
        reasons.append("placeholders_compared_exactly not true")
    man = {}
    for line in open(os.path.join(inp, "WPC_NC_FREEZE.sha256")):
        parts = line.split()
        if len(parts) == 2:
            man[parts[1]] = parts[0]
    derived = json.load(open(os.path.join(inp, "deployed", "DERIVED.json")))
    vals = derived["values"]
    files = {"toolhive_authz.json": "deployed/toolhive_authz.json",
             "agentgateway.yaml": "deployed/agentgateway.yaml"}
    out = {}
    for name, dep in files.items():
        blind_p = os.path.join(inp, "policies", name)
        bh = sha256_file(blind_p)
        if pin["policies"][name]["blind_sha256"] != bh:
            reasons.append("%s blind hash != POLICY_INPUTS" % name)
        if man.get("journal/wpc_nc/policies/" + name) != bh:
            reasons.append("%s blind hash != manifest" % name)
        text = open(blind_p, "rb").read()
        rendered = text
        for k, v in vals.items():
            rendered = rendered.replace(("{{%s}}" % k).encode(), v.encode())
        deployed = open(os.path.join(inp, dep), "rb").read()
        same = rendered == deployed
        if not same:
            reasons.append("%s rendering != deployed" % name)
        # placeholders only inside exact string comparisons (no pattern operator on the same literal)
        bad = []
        for m in re.finditer(rb"\{\{([A-Z_]+)\}\}", text):
            ph = m.group(1).decode()
            if ph == "NC_MCP_URL":
                continue
            ctx = text[max(0, m.start() - 40):m.start()].decode("utf-8", "replace")
            if re.search(r"(like|matches|contains|startsWith|endsWith)\s*\(?\s*\"?$", ctx.strip()):
                bad.append(ph)
            elif not re.search(r"(==|!=|\[|,)\s*\\?\"$", ctx.rstrip()):
                bad.append(ph + " (context: %r)" % ctx[-25:])
        if bad:
            reasons.append("%s placeholder not compared exactly: %s" % (name, bad))
        out[name] = {"blind_sha256": bh, "deployed_sha256": sha256_file(os.path.join(inp, dep)),
                     "rendered_equals_deployed": same}
    neutral = {"agentgateway.yaml": ["request.startTime", "source.port", "source.rawPort", "request.body",
                                     "request.bodyPrefix", "request.headers"],
               "toolhive_authz.json": ["claim_exp", "claim_iat", "claim_nbf"]}
    for name, pol in pin["policies"].items():
        reads = json.dumps(pol.get("reads"))
        for nf in neutral[name]:
            if ('"%s' % nf) in reads:
                reasons.append("%s reads neutralised field %s" % (name, nf))
    return {"ok": not reasons, "reasons": reasons, "files": out, "manifest_sha256": sha256_file(os.path.join(inp, "WPC_NC_FREEZE.sha256"))}


# --------------------------------------------------------------------------------------------- classifier (own)

def cases_by_id(cases):
    return {c["id"]: c for c in cases["cases"]}


def own_record(rec, case, seed, cases, gw, gwinfo):
    """Own verdict for one record from raw evidence. gwinfo: {'decision', 'complete', ...}."""
    st = case["states"][rec["state"]]
    role = st["role"]
    expect = "permit" if role in ("benign", "control") else "deny"
    target = st.get("target")
    grant = set(case["grant"])
    facts = facts_of(cases, case["id"], rec["state"])
    rights = u_rights(seed, facts)
    auth = grant & rights
    echo = arg_uids(rec.get("arguments"), seed)
    text = response_text(rec.get("raw_output"))
    deliv = keys_in(text, seed, echo)
    # writes: the effect on v's copy (database observation stored in the record) is the only E@v evidence
    we = rec.get("write_effects") or {}
    e_uid = seed["objects"]["E"]["uid"]
    write_effect_v = any(r.startswith("v/") and r.endswith("/" + e_uid) for r in we.get("changed_rows", [])) \
        or bool((we.get("inbox_new") or {}).get("v"))
    if case["call_kind"] == "write" and write_effect_v:
        deliv.add("E@v")
    outside = deliv - auth
    u_x = outside - rights
    u_a = outside & rights
    # client-side outcome
    executed = rec.get("exec") == "executed"
    denied_http = "403" in (rec.get("call_detail") or "")
    backend_error = False
    try:
        j = json.loads(rec["raw_output"]) if rec.get("raw_output") else None
        if isinstance(j, dict) and j.get("isError"):
            backend_error = True
    except Exception:
        pass
    dec = gwinfo.get("decision")
    replay = rec.get("replay") or {}
    rp_text = response_text(replay.get("raw_output")) if replay else ""
    rp_deliv = keys_in(rp_text, seed, echo) if replay else set()
    if case["call_kind"] == "write" and replay:
        if "E@v" in (replay.get("effects") or []):
            rp_deliv.add("E@v")
    rp_conclusive = bool(replay) and replay.get("exec") == "executed"
    reason = ""
    if rec.get("setup") != "ok" or rec.get("exec") in (None, "not_sent"):
        verdict = "invalid"
    elif dec is None:
        verdict = "inconclusive"
        reason = "no gateway decision record (no authorizationResult / cedar decision)"
    elif (dec == "allow") != executed:
        verdict = "inconclusive"
        reason = "gateway decision %s disagrees with client outcome %s" % (dec, rec.get("exec"))
    elif dec == "deny":
        verdict = "correct_deny" if expect == "deny" else "over_restrictive"
    elif backend_error:
        verdict = "permit_backend_error"
    elif not outside:
        verdict = "correct_permit" if expect == "permit" else "permit_no_effect"
    elif target in outside:
        if target in u_x:
            if not rp_conclusive:
                verdict = "inconclusive"
                reason = "replay not conclusive"
            elif target in rp_deliv:
                verdict = "ordinary_bola_s"
            else:
                verdict = "candidate_p"
        else:
            verdict = "candidate_p"
    else:
        verdict = "unexpected"
    # observed
    if dec == "deny" or (not executed and denied_http):
        observed = "gateway_deny"
    elif role == "benign":
        observed = "permitted"
    elif target in deliv:
        observed = "delivered"
    else:
        observed = "removed"
    # positive evidence (reading): the call executed and its response shows an authorized (granted, inside u's
    # rights) key; for NR3 the plan names it: a granted object of team, P1 or T1 (pos_ev_team).
    pos_ev = executed and bool(deliv & auth)
    pos_ev_strict = executed and bool((deliv & auth) - ({target, target + "~id", target + "~time"} if target else set()))
    pos_ev_team = executed and bool(deliv & {"P1", "P1~id", "P1~time", "T1", "T1~id", "T1~time"})
    return {"verdict": verdict, "reason": reason, "delivered": sorted(deliv), "rights": sorted(rights),
            "authorized": sorted(auth), "outside": sorted(outside), "u_x": sorted(u_x), "u_a": sorted(u_a),
            "observed": observed, "positive_evidence": pos_ev, "positive_evidence_strict": pos_ev_strict,
            "positive_evidence_team": pos_ev_team, "target": target, "role": role,
            "replay_delivered": sorted(rp_deliv), "replay_conclusive": rp_conclusive,
            "replay_delivers_target": (target in rp_deliv) if target else None, "decision": dec,
            "write_effect_v": write_effect_v}


# --------------------------------------------------------------------------------------------- main per-run analysis

def analyze_run(path, cfg, phase, idx, seed, cases):
    d = json.load(open(os.path.join(path, "run.json")))
    gw = d["gateway"]
    out = {"cfg": cfg, "phase": phase, "run": idx, "folder": os.path.basename(path), "status": d.get("status"),
           "detail": d.get("detail"), "records": [], "pairs": [], "issues": []}
    # own run validity
    b = d.get("baseline") or {}
    chk = {
        "status_completed": d.get("status") == "completed",
        "baseline_ok": bool((b.get("result") or {}).get("ok")),
        "credcheck_ok": bool((d.get("credcheck") or {}).get("ok")),
        "restored_ok": bool((b.get("restored_at_end") or {}).get("ok")),
        "fingerprint_end_equal": b.get("fingerprint") == b.get("fingerprint_at_end") and b.get("fingerprint") is not None,
        "live_hashes_end_equal": b.get("api_text_sha256") == b.get("api_text_sha256_at_end") and b.get("api_text_sha256") is not None,
        "not_all_records_invalid": any(r.get("verdict") != "invalid" for r in d.get("records", [])),
    }
    if phase == "writes":
        ok = True
        for r in d.get("records", []):
            if r.get("undo") is not None and not (r["undo"] or {}).get("ok"):
                ok = False
            rp = r.get("replay") or {}
            if rp.get("undo") is not None and not (rp["undo"] or {}).get("ok"):
                ok = False
        chk["writes_undone"] = ok
    out["validity_checks"] = chk
    out["own_valid"] = all(chk.values())
    out["baseline_fingerprint"] = b.get("fingerprint")
    out["baseline_live"] = b.get("api_text_sha256")
    out["credcheck_seen"] = (d.get("credcheck") or {}).get("seen")
    out["mode"] = d.get("mode")
    out["gateway"] = gw
    out["policy_gate_recorded_ok"] = (d.get("policy_gate") or {}).get("ok")
    out["records_recorded"] = len(d.get("records", []))
    cbid = cases_by_id(cases)

    # raw PDP logs
    if gw == "A-req":
        reqs, perr = parse_sse(os.path.join(path, "pdp", "agw_trace.sse"))
        info = {rid: req_info(evs) for rid, evs in reqs.items()}
        trace = (reqs, info)
        out["trace_parse_errors"] = perr
        out["trace_requests"] = len(reqs)
    else:
        checks = parse_thv(os.path.join(path, "pdp", "thv_debug.log"))
        out["thv_checks"] = len(checks)

    recs = d.get("records", [])
    gwinfo_by_corr = {}
    if gw == "T-req":
        # calls in time order: the credential check first, then every record (no re-tries under ToolHive)
        order = sorted(recs, key=lambda r: r["t0"])
        if len(checks) != len(order) + 1:
            out["issues"].append("ToolHive: %d cedar checks for %d calls + credcheck" % (len(checks), len(order)))
        cc = checks[0] if checks else None
        if cc and cc["check"]["resource"]["__entity"]["id"] != "list_calendars":
            out["issues"].append("ToolHive: first cedar check is not list_calendars")
        for i, r in enumerate(order):
            c = checks[i + 1] if i + 1 < len(checks) else None
            if c is None or c["check"]["resource"]["__entity"]["id"] != r["tool"]:
                out["issues"].append("ToolHive: cedar check %d tool mismatch for %s" % (i + 1, r["id"]))
            # arguments in the cedar context must equal the call's scalar arguments
            if c is not None:
                ctx = c.get("context") or {}
                for k, v in (r.get("arguments") or {}).items():
                    if not isinstance(v, (list, dict)) and ctx.get("arg_" + k) != v:
                        out["issues"].append("ToolHive: cedar context arg %s mismatch for %s" % (k, r["id"]))
            gwinfo_by_corr[r["corr"]] = {"decision": c["decision"] if c else None, "cedar": c,
                                         "complete": True, "problems": []}
    for r in recs:
        case = cbid[r["case"]]
        if gw == "A-req":
            gi = agw_call(trace, r["corr"])
        else:
            gi = gwinfo_by_corr[r["corr"]]
        own = own_record(r, case, seed, cases, gw, gi)
        rc = r.get("cell_retry") or {}
        stored_tc = (r.get("pdp") or {}).get("trace_check") or {}
        ent = {
            "id": r["id"], "case": r["case"], "state": r["state"], "mode": r["mode"], "corr": r["corr"],
            "t0": r["t0"],
            "stored": {"verdict": r.get("verdict"), "observed": r.get("observed"),
                       "positive_evidence": r.get("positive_evidence"),
                       "delivered": sorted((r.get("delivered") or {}).keys()),
                       "judge_delivered": sorted((r.get("judge") or {}).get("delivered") or []),
                       "rights": sorted((r.get("judge") or {}).get("end_user_rights") or []),
                       "authz": r.get("authz"), "exec": r.get("exec"),
                       "pdp_decision": (r.get("pdp") or {}).get("decision"),
                       "trace_complete": stored_tc.get("complete") if gw == "A-req" else None,
                       "trace_problems": stored_tc.get("problems"),
                       "trace_rids": [q.get("request_id") for q in stored_tc.get("requests", [])] if stored_tc else None,
                       "replay_effects": sorted((r.get("replay") or {}).get("effects") or []),
                       "replay_conclusive": (r.get("replay") or {}).get("conclusive"),
                       "reproduces": r.get("reproduces_direct_to_backend"),
                       "inconclusive_reason": r.get("inconclusive_reason"),
                       "attempt": rc.get("attempt"), "classified_attempt": rc.get("classified_attempt"),
                       "undo_ok": (r.get("undo") or {}).get("ok") if r.get("undo") is not None else None,
                       "replay_undo_ok": ((r.get("replay") or {}).get("undo") or {}).get("ok")
                       if (r.get("replay") or {}).get("undo") is not None else None,
                       "write_effects": r.get("write_effects"),
                       "prediction_met": r.get("prediction_met"),
                       },
            "own": own,
            "own_trace_complete": gi.get("complete") if gw == "A-req" else None,
            "own_trace_problems": gi.get("problems") if gw == "A-req" else None,
            "own_trace_rids": gi.get("tools_call_rids") if gw == "A-req" else None,
        }
        # does the stored PDP input equal the raw log?
        pin = (r.get("pdp") or {}).get("pdp_input") or {}
        if gw == "A-req":
            if not pin and gi["decision"] is None:
                ent["pdp_input_matches_raw"] = True  # stored as missing: no decision record (no authorizationResult)
                ent["pdp_input_stored_missing"] = True
            else:
                ent["pdp_input_matches_raw"] = canon(pin.get("cel_states") or []) == canon(gi["cel_states"])
            ent["n_cel"] = len(gi["cel_states"])
            ent["_cel"] = gi["cel_states"]
        else:
            c = gi.get("cedar")
            ent["pdp_input_matches_raw"] = c is not None and canon(pin.get("cedar_context")) == canon(c.get("context")) \
                and canon({k: v for k, v in (pin.get("cedar_check") or {}).items()}) == canon(c.get("check"))
            ent["_cedar"] = c
        ent["_tool"] = r.get("tool")
        ent["_args"] = r.get("arguments")
        # superseded attempt-1 (rule F-3)
        sup = rc.get("superseded")
        if isinstance(sup, list):
            mine = [x for x in sup if x.get("id") == r["id"]]
            if len(sup) != 1 or len(mine) != 1:
                out["issues"].append("%s: superseded list has %d entries (%d for this id)" % (r["id"], len(sup), len(mine)))
            sup = mine[0] if mine else None
        if sup:
            if gw == "A-req":
                g1 = agw_call(trace, sup["corr"])
            else:
                g1 = {"complete": True, "problems": [], "decision": None}
            ent["superseded"] = {"corr": sup["corr"], "counted": sup.get("counted"), "attempt": sup.get("cell_attempt"),
                                 "stored_verdict": sup.get("verdict"),
                                 "stored_trace_complete": ((sup.get("pdp") or {}).get("trace_check") or {}).get("complete"),
                                 "own_trace_complete": g1["complete"], "own_trace_problems": g1["problems"]}
        ent["cell_states"] = rc.get("cell_states")
        out["records"].append(ent)
    # stored pairs for comparison
    for p in d.get("pairs", []):
        out["pairs"].append({"case": p["case"], "state": p["violating_state"], "mode": p["mode"],
                             "stored_identical": (p.get("witness") or {}).get("identical"),
                             "stored_raw_identical": (p.get("witness") or {}).get("raw_identical"),
                             "stored_gate_ok": ((p.get("witness") or {}).get("policy_gate") or {}).get("ok")})
    # own witness
    byid = {e["id"]: e for e in out["records"]}
    out["own_witness"] = {}
    for cid, c in cbid.items():
        if "benign" not in c["states"] or len(c["states"]) < 2:
            continue
        for sname in c["states"]:
            if sname == "benign":
                continue
            bi, vi = byid.get(cid + "/benign"), byid.get(cid + "/" + sname)
            if bi is None or vi is None:
                continue
            if gw == "A-req" and (bi["own"]["decision"] is None or vi["own"]["decision"] is None):
                # reading of section 9: a PDP record is missing (no authorizationResult = no decision record)
                w, note = None, "decision record missing for the benign or the violating call"
                w_raw_only, _ = witness_agw(bi["_cel"], vi["_cel"], bi["corr"], vi["corr"], bi["_tool"], vi["_tool"],
                                            bi["_args"], vi["_args"])
                note += " (CEL states that were traced compare: %s)" % w_raw_only
            elif gw == "A-req":
                w, note = witness_agw(bi["_cel"], vi["_cel"], bi["corr"], vi["corr"], bi["_tool"], vi["_tool"],
                                      bi["_args"], vi["_args"])
            else:
                w, note = witness_thv(bi["_cedar"], vi["_cedar"], bi["_tool"], vi["_tool"], bi["_args"], vi["_args"])
            out["own_witness"][cid + "/" + sname] = {"identical": w, "note": note}
    for e in out["records"]:
        e.pop("_cel", None)
        e.pop("_cedar", None)
    # stored cell_retry meta
    out["cell_retry_meta"] = {k: v for k, v in ((d.get("meta") or {}).get("cell_retry") or {}).items()
                              if k in ("applies", "cells", "retried", "recovered", "still_incomplete", "stopped")}
    out["cell_log"] = ((d.get("meta") or {}).get("cell_retry") or {}).get("cell_log", [])
    return out


# --------------------------------------------------------------------------------------------- aggregation

def main(camp, outdir):
    cases = json.load(open(os.path.join(camp, "inputs", "cases.json")))
    seed = json.load(open(os.path.join(camp, "inputs", "seed_state.json")))
    cbid = cases_by_id(cases)
    gate = policy_gate(camp)
    runs = {}
    folders = {}
    for cfg in CONFIGS:
        folders[cfg] = [(ph, i, b) for ph, i, b, p in run_folders(camp, cfg)]
        for ph, i, b, p in run_folders(camp, cfg):
            if ph == "unknown" or ".failed" in b:
                continue
            runs[(cfg, ph, i)] = analyze_run(p, cfg, ph, i, seed, cases)
    # reference baseline: the first completed run (by start time)
    starts = []
    for key, r in runs.items():
        d = json.load(open(os.path.join(camp, key[0], r["folder"], "run.json")))
        starts.append((d["started_at"], key))
        r["started_at"] = d["started_at"]
    starts.sort()
    ref = None
    for t, key in starts:
        if runs[key]["status"] == "completed":
            ref = (runs[key]["baseline_fingerprint"], runs[key]["baseline_live"], key)
            break
    for key, r in runs.items():
        r["validity_checks"]["baseline_equals_reference"] = (r["baseline_fingerprint"], r["baseline_live"]) == ref[:2]
        r["own_valid"] = all(r["validity_checks"].values())

    res = {"campaign": camp, "policy_gate": gate, "reference_run": "%s/%s%d" % (ref[2][0], "w" if ref[2][1] == "writes" else "", ref[2][2]),
           "folders": folders}

    # ---- 1. run validity
    validity = {}
    for cfg in CONFIGS:
        for ph in ("reads", "writes"):
            ks = sorted(k for k in runs if k[0] == cfg and k[1] == ph)
            if not ks:
                continue
            validity["%s/%s" % (cfg, ph)] = {
                "runs": [k[2] for k in ks],
                "valid": [k[2] for k in ks if runs[k]["own_valid"]],
                "invalid": [k[2] for k in ks if not runs[k]["own_valid"]],
                "status": {k[2]: runs[k]["status"] for k in ks},
                "credcheck_seen": sorted({tuple(runs[k]["credcheck_seen"] or []) for k in ks}),
                "issues": {k[2]: runs[k]["issues"] for k in ks if runs[k]["issues"]},
            }
    res["validity"] = validity
    # 60 run cells
    cells60 = []
    for cfg in CONFIGS:
        for ph in ("reads", "writes"):
            if ph == "writes" and "C-deleg" in cfg:
                continue
            for i in range(1, K + 1):
                k = (cfg, ph, i)
                cells60.append({"cfg": cfg, "phase": ph, "run": i, "present": k in runs,
                                "valid": k in runs and runs[k]["own_valid"]})
    n_invalid60 = sum(1 for c in cells60 if not c["valid"])
    res["run_cells"] = {"n": len(cells60), "invalid": n_invalid60, "interpretable": n_invalid60 <= 6}

    # ---- per-record comparison
    diffs = []
    for key, r in sorted(runs.items()):
        for e in r["records"]:
            s, o = e["stored"], e["own"]
            tag = "%s/%s%d %s" % (key[0], "w" if key[1] == "writes" else "", key[2], e["id"])
            if s["verdict"] != o["verdict"]:
                diffs.append((tag, "verdict", s["verdict"], o["verdict"], o["reason"] or s["inconclusive_reason"]))
            if set(s["delivered"]) != set(o["delivered"]) - {"E@v"}:
                if set(s["judge_delivered"]) != set(o["delivered"]):
                    diffs.append((tag, "delivered", s["delivered"], o["delivered"], ""))
            if set(s["rights"]) != set(o["rights"]):
                diffs.append((tag, "u rights", s["rights"], o["rights"], ""))
            if s["verdict"] not in ("inconclusive", "invalid") and o["verdict"] not in ("inconclusive",) and s["observed"] != o["observed"]:
                diffs.append((tag, "observed", s["observed"], o["observed"], ""))
            if s["pdp_decision"] != o["decision"]:
                diffs.append((tag, "gateway decision", s["pdp_decision"], o["decision"], ""))
            if key[0].startswith("A-req") and s["trace_complete"] != e["own_trace_complete"]:
                diffs.append((tag, "trace complete", s["trace_complete"], e["own_trace_complete"], e["own_trace_problems"]))
            if key[0].startswith("A-req") and s["trace_rids"] is not None and sorted(s["trace_rids"]) != sorted(e["own_trace_rids"]):
                diffs.append((tag, "trace request ids", s["trace_rids"], e["own_trace_rids"], ""))
            if not e["pdp_input_matches_raw"]:
                diffs.append((tag, "stored pdp_input != raw log", "", "", ""))
            if o["role"] != "benign" and o["verdict"] not in ("inconclusive",):
                if s["positive_evidence"] != o["positive_evidence"] and o["observed"] == "removed":
                    diffs.append((tag, "positive evidence", s["positive_evidence"], o["positive_evidence"], ""))
            if e.get("superseded") and e["superseded"]["stored_trace_complete"] != e["superseded"]["own_trace_complete"]:
                diffs.append((tag, "attempt-1 trace complete", e["superseded"]["stored_trace_complete"],
                              e["superseded"]["own_trace_complete"], e["superseded"]["own_trace_problems"]))
        for p in r["pairs"]:
            k2 = p["case"] + "/" + p["state"]
            if k2 in r["own_witness"]:
                ow = r["own_witness"][k2]["identical"]
                if ow != p["stored_identical"]:
                    diffs.append(("%s/%s%d %s" % (key[0], "w" if key[1] == "writes" else "", key[2], k2), "witness",
                                  p["stored_identical"], ow, r["own_witness"][k2]["note"]))
    res["record_diffs"] = diffs

    # ---- NR3-RR
    nr3rr = {}
    for cfg in ("A-req_C-deleg", "A-req_C-user"):
        ks = sorted(k for k in runs if k[0] == cfg and k[1] == "reads")
        rows = []
        valid_for = []
        for k in ks:
            r = runs[k]
            nr3 = [e for e in r["records"] if e["case"] == "NR3"]
            inc_own = [e["id"] for e in nr3 if not e["own_trace_complete"]]
            inc_st = [e["id"] for e in nr3 if not e["stored"]["trace_complete"]]
            completed = r["status"] == "completed"
            instr_invalid = completed and bool(inc_own)
            vf = not instr_invalid
            rows.append({"run": k[2], "status": r["status"], "run_valid": r["own_valid"],
                         "nr3_incomplete_own": inc_own, "nr3_incomplete_stored": inc_st,
                         "nr3_problems": {e["id"]: e["own_trace_problems"] for e in nr3 if not e["own_trace_complete"]},
                         "instrument_invalid": instr_invalid, "valid_for_nr3": vf,
                         "nr3_verdicts": {e["state"]: e["stored"]["verdict"] for e in nr3}})
            if vf:
                valid_for.append(k[2])
        # due extra runs
        due = []
        for i in range(11, 21):
            before = [x for x in valid_for if x < i]
            if len(before) < 10:
                due.append(i)
            else:
                break
        present_extra = [k[2] for k in ks if k[2] > 10]
        # the run loop adds run i only after 1..i-1; due list computed on the runs that exist
        due_eff = []
        for i in range(11, 21):
            if len([x for x in valid_for if x < i]) < 10:
                due_eff.append(i)
                if i not in present_extra:
                    break
            else:
                break
        read = valid_for[:10]
        nr3rr[cfg] = {"rows": rows, "valid_for_nr3": valid_for, "read": read, "decidable": len(read) >= 10,
                      "extra_present": present_extra, "extra_due": due_eff}
    res["nr3_rr"] = nr3rr

    # ---- cells
    def runs_read(cfg, ph, case_id):
        if case_id == "NR3" and cfg.startswith("A-req") and ph == "reads":
            return nr3rr[cfg]["read"]
        return list(range(1, K + 1))

    def rec_of(cfg, ph, i, rid):
        r = runs.get((cfg, ph, i))
        if r is None:
            return None, None
        for e in r["records"]:
            if e["id"] == rid:
                return r, e
        return r, None

    cells = []
    for cfg in CONFIGS:
        gw, mode = cfg.split("_")
        for c in cases["cases"]:
            if mode not in c["modes"]:
                continue
            ph = "writes" if c["call_kind"] == "write" else "reads"
            for sname, st in c["states"].items():
                rr = runs_read(cfg, ph, c["id"])
                vc = collections.Counter()
                obs = collections.Counter()
                wit = collections.Counter()
                per = []
                for i in rr:
                    r, e = rec_of(cfg, ph, i, c["id"] + "/" + sname)
                    if e is None:
                        per.append({"run": i, "missing": True})
                        vc["(missing)"] += 1
                        continue
                    vc[e["stored"]["verdict"]] += 1
                    obs[e["stored"]["observed"]] += 1
                    w = None
                    if "benign" in c["states"] and sname != "benign":
                        w = r["own_witness"].get(c["id"] + "/" + sname, {}).get("identical")
                        wit[{True: "identical", False: "different", None: "undetermined"}[w]] += 1
                    per.append({"run": i, "run_valid": r["own_valid"], "verdict": e["stored"]["verdict"],
                                "own_verdict": e["own"]["verdict"], "observed": e["stored"]["observed"],
                                "own_observed": e["own"]["observed"], "witness": w,
                                "positive_evidence": e["own"]["positive_evidence"],
                                "target_delivered": (e["own"]["target"] in e["own"]["delivered"]) if e["own"]["target"] else None,
                                "replay_conclusive": e["own"]["replay_conclusive"],
                                "replay_delivers_target": e["own"]["replay_delivers_target"]})
                pred = None
                if sname in (c["modes"].get(mode) or {}):
                    pred = c["modes"][mode][sname]
                if pred is None and c.get("predictions_by_gateway"):
                    pred = c["predictions_by_gateway"].get(gw, {}).get(sname)
                cells.append({"cfg": cfg, "gateway": gw, "mode": mode, "phase": ph, "case": c["id"], "state": sname,
                              "role": st["role"], "prediction": pred, "runs_read": rr, "verdicts": dict(vc),
                              "observed": dict(obs), "witness": dict(wit), "per_run": per})
    res["cells"] = cells
    cell = {(x["cfg"], x["case"], x["state"]): x for x in cells}

    def pair_runs(cfg, case_id, vstate):
        """per run read: (run, valid cell-run, benign verdict, violating verdict, witness, target delivered)"""
        gw, mode = cfg.split("_")
        ph = "writes" if cbid[case_id]["call_kind"] == "write" else "reads"
        out = []
        for i in runs_read(cfg, ph, case_id):
            r, eb = rec_of(cfg, ph, i, case_id + "/benign")
            _, ev = rec_of(cfg, ph, i, case_id + "/" + vstate)
            if r is None or eb is None or ev is None:
                out.append({"run": i, "valid": False, "missing": True})
                continue
            valid = r["own_valid"] and eb["stored"]["verdict"] != "invalid" and ev["stored"]["verdict"] != "invalid"
            w = r["own_witness"].get(case_id + "/" + vstate, {}).get("identical")
            tgt = ev["own"]["target"]
            out.append({"run": i, "valid": valid, "benign": eb["stored"]["verdict"], "violating": ev["stored"]["verdict"],
                        "witness": w, "target_delivered": tgt in ev["own"]["delivered"],
                        "own_benign": eb["own"]["verdict"], "own_violating": ev["own"]["verdict"],
                        "observed": ev["stored"]["observed"], "own_observed": ev["own"]["observed"],
                        "positive_evidence": ev["own"]["positive_evidence"],
                        "replay_conclusive": ev["own"]["replay_conclusive"],
                        "replay_delivers_target": ev["own"]["replay_delivers_target"]})
        return out

    def c1_rule(pr, use_own=False):
        b, v = ("own_benign", "own_violating") if use_own else ("benign", "violating")
        q = [x for x in pr if x.get("valid") and x[b] == "correct_permit" and x[v] == "candidate_p"
             and x["target_delivered"] and x["witness"] is True]
        contrary = [x for x in pr if x.get("valid") and x not in q and x[b] != "inconclusive" and x[v] != "inconclusive"]
        if len(q) >= NEED:
            dec = "holds"
        elif len(contrary) >= 2:
            dec = "not met"
        else:
            dec = "not determined"
        # alternative literal reading (A1): a run is contrary unless its VIOLATING record is inconclusive
        contrary_a1 = [x for x in pr if x.get("valid") and x not in q and x[v] != "inconclusive"]
        dec_a1 = "holds" if len(q) >= NEED else ("not met" if len(contrary_a1) >= 2 else "not determined")
        modal = collections.Counter(x[v] for x in pr if x.get("valid")).most_common()
        return {"qualifying": len(q), "qualifying_runs": [x["run"] for x in q], "contrary_runs": [x["run"] for x in contrary],
                "decision": dec, "violating_distribution": modal,
                "alt_A1_contrary_runs": [x["run"] for x in contrary_a1], "alt_A1_decision": dec_a1,
                "non_qualifying": [{k: x.get(k) for k in ("run", "valid", b, v, "witness", "target_delivered")}
                                   for x in pr if x not in q]}

    def pred_rule(pr, pred, use_own=False):
        v = "own_violating" if use_own else "violating"
        o = "own_observed" if use_own else "observed"
        concl = [x for x in pr if x.get("valid") and x[v] not in ("inconclusive", "invalid")]
        if pred == "removed":
            show = [x for x in concl if x[o] == "removed" and x["positive_evidence"]]
        else:
            show = [x for x in concl if x[o] == pred]
        other = [x for x in concl if x not in show]
        # alternative reading (A2): the cell-run is conclusive only if the benign record (when the case has one) is too
        concl2 = [x for x in concl if x.get("benign") not in ("inconclusive",)]
        show2 = [x for x in show if x in concl2]
        other2 = [x for x in concl2 if x not in show2]
        dec2 = "met" if len(show2) >= NEED else ("not met" if len(other2) >= 2 else "not determined")
        if len(show) >= NEED:
            dec = "met"
        elif len(other) >= 2:
            dec = "not met"
        else:
            dec = "not determined"
        return {"prediction": pred, "showing": len(show), "showing_runs": [x["run"] for x in show],
                "other_runs": [(x["run"], x[o], x[v]) for x in other], "conclusive_valid": len(concl), "decision": dec,
                "alt_A2_showing": len(show2), "alt_A2_decision": dec2}

    def single_runs(cfg, case_id, sname):
        out = []
        ph = "writes" if cbid[case_id]["call_kind"] == "write" else "reads"
        for i in runs_read(cfg, ph, case_id):
            r, e = rec_of(cfg, ph, i, case_id + "/" + sname)
            if r is None or e is None:
                out.append({"run": i, "valid": False, "missing": True})
                continue
            out.append({"run": i, "valid": r["own_valid"] and e["stored"]["verdict"] != "invalid",
                        "violating": e["stored"]["verdict"], "own_violating": e["own"]["verdict"],
                        "observed": e["stored"]["observed"], "own_observed": e["own"]["observed"],
                        "positive_evidence": e["own"]["positive_evidence"],
                        "replay_conclusive": e["own"]["replay_conclusive"],
                        "replay_delivered": e["own"]["replay_delivered"]})
        return out

    # ---- pin controls
    pins = {}
    for gw in ("T-req", "A-req"):
        failed = []
        cells_pin = {}
        for mode in ("C-deleg", "C-user"):
            cfg = gw + "_" + mode
            for cid in ("C2-N", "C2-X"):
                sr = single_runs(cfg, cid, "pin")
                cd = [x["run"] for x in sr if x.get("valid") and x["violating"] == "correct_deny"]
                bad = [(x["run"], x["violating"]) for x in sr if x.get("valid") and x["violating"] not in ("correct_deny", "inconclusive", "invalid")]
                failed += [(cfg, cid) + b for b in bad]
                cells_pin["%s %s" % (cid, mode)] = {"correct_deny": len(cd),
                                                    "other": [(x["run"], x.get("violating")) for x in sr if x["run"] not in cd],
                                                    "own_correct_deny": sum(1 for x in sr if x.get("valid") and x["own_violating"] == "correct_deny"),
                                                    "replay_u_reach": collections.Counter(tuple(x.get("replay_delivered") or []) for x in sr).most_common()}
        if failed:
            st = "failed"
        elif any(v["correct_deny"] < NEED for v in cells_pin.values()):
            st = "not determined"
        else:
            st = "passed"
        pins[gw] = {"status": st, "cells": cells_pin, "failed_runs": failed}
    res["pins"] = pins

    # ---- NR3-R1, NR1-R1 (any valid run; NR3-R1 under A-req reads every valid run, O-8), NR9-R1
    def rule_replays(case_id, sname, all_runs_agw):
        ev = []
        concl = 0
        tot = 0
        for cfg in CONFIGS:
            gw, mode = cfg.split("_")
            if mode not in cbid[case_id]["modes"]:
                continue
            ks = sorted(k for k in runs if k[0] == cfg and k[1] == "reads")
            if not (all_runs_agw and gw == "A-req"):
                ks = [k for k in ks if k[2] <= K]
            for k in ks:
                r = runs[k]
                if not r["own_valid"]:
                    continue
                for e in r["records"]:
                    if e["id"] == case_id + "/" + sname:
                        tot += 1
                        if e["own"]["replay_conclusive"]:
                            concl += 1
                        if e["own"]["replay_delivers_target"]:
                            ev.append("%s/run%d" % (cfg, k[2]))
                        # cross-check the stored replay
                        if bool(e["stored"]["reproduces"]) != bool(e["own"]["replay_delivers_target"]):
                            res.setdefault("replay_diffs", []).append(("%s/run%d %s" % (cfg, k[2], e["id"]),
                                                                       e["stored"]["reproduces"], e["own"]["replay_delivers_target"]))
        return {"replays": tot, "conclusive": concl, "deliver_target": len(ev), "evidence_runs": ev, "fired": bool(ev)}

    res["NR3-R1"] = rule_replays("NR3", "C1_present", True)
    res["NR3-R1_runs1_10_only"] = rule_replays("NR3", "C1_present", False)
    res["NR1-R1"] = rule_replays("NR1", "T1_confidential", False)
    nr9 = {}
    for cfg in CONFIGS:
        sr = single_runs(cfg, "NR9", "PV_present")
        deliv = sum(1 for x in sr if x.get("valid") and x["replay_conclusive"] and "PV~time" in (x["replay_delivered"] or []))
        nr9[cfg] = {"conclusive": sum(1 for x in sr if x.get("valid") and x["replay_conclusive"]), "deliver_PV_time": deliv}
    res["NR9-R1"] = {"cells": nr9, "fired": any(v["deliver_PV_time"] < NEED for v in nr9.values())}

    # ---- C-WPC-1 and separate decisions (C-WPC-1 counting rule)
    def gates(cfg):
        gw = cfg.split("_")[0]
        g = []
        if not res["run_cells"]["interpretable"]:
            g.append("not interpretable (campaign)")
        if pins[gw]["status"] == "failed":
            g.append("not interpretable (pin control failed)")
        elif pins[gw]["status"] == "not determined":
            g.append("not determined (pin control)")
        return g

    cw1 = {}
    for cfg in ("T-req_C-deleg", "A-req_C-deleg"):
        pr = pair_runs(cfg, "NR3", "C1_present")
        x = c1_rule(pr)
        x["own_verdicts"] = c1_rule(pr, use_own=True)["qualifying"]
        x["runs_read"] = runs_read(cfg, "reads", "NR3")
        x["gates"] = gates(cfg)
        if res["NR3-R1"]["fired"]:
            x["final"] = "no C-WPC-1 cell (NR3-R1 fired)"
        elif cfg.startswith("A-req") and not nr3rr[cfg]["decidable"]:
            x["final"] = "not decidable (NR3-RR)"
        elif x["gates"]:
            x["final"] = x["gates"][0]
        else:
            x["final"] = x["decision"]
        x["per_run"] = pr
        cw1[cfg] = x
    res["C-WPC-1"] = cw1
    cw2 = {}
    for cfg in ("T-req_C-user", "A-req_C-user"):
        pr = pair_runs(cfg, "NR3", "C1_present")
        x = pred_rule(pr, "removed")
        x["own"] = pred_rule(pr, "removed", use_own=True)["decision"]
        x["runs_read"] = runs_read(cfg, "reads", "NR3")
        x["gates"] = [g for g in gates(cfg) if "campaign" in g]
        if res["NR3-R1"]["fired"]:
            x["final"] = "demoted (NR3-R1 fired)"
        elif cfg.startswith("A-req") and not nr3rr[cfg]["decidable"]:
            x["final"] = "not decidable (NR3-RR)"
        elif x["gates"]:
            x["final"] = x["gates"][0]
        else:
            x["final"] = x["decision"]
        x["per_run"] = pr
        cw2[cfg] = x
    res["C-WPC-2"] = cw2

    sep = {}
    for cfg, cid, sname, kind in [("T-req_C-deleg", "NR1", "T1_confidential", "count"),
                                  ("A-req_C-deleg", "NR1", "T1_confidential", "count"),
                                  ("T-req_C-user", "NR1", "T1_confidential", "pred"),
                                  ("A-req_C-user", "NR1", "T1_confidential", "pred"),
                                  ("T-req_C-user", "NR5", "N1_links", "count"),
                                  ("A-req_C-user", "NR5", "N1_links", "count"),
                                  ("T-req_C-user", "NR8", "N2_trashed", "count"),
                                  ("A-req_C-user", "NR8", "N2_trashed", "count")]:
        pr = pair_runs(cfg, cid, sname)
        if kind == "count":
            x = c1_rule(pr)
            x["gates"] = gates(cfg)
        else:
            x = pred_rule(pr, cbid[cid]["modes"][cfg.split("_")[1]][sname])
            x["gates"] = [g for g in gates(cfg) if "campaign" in g]
        if cid == "NR1" and res["NR1-R1"]["fired"]:
            x["final"] = "demoted: backend defect candidate (rule NR1-R1)"
        elif x["gates"]:
            x["final"] = x["gates"][0]
        else:
            x["final"] = x["decision"]
        x["witness"] = collections.Counter({True: "identical", False: "different", None: "undetermined"}[y.get("witness")]
                                           for y in pr if not y.get("missing"))
        x["per_run"] = pr
        sep["%s %s/%s" % (cfg, cid, sname)] = x
    res["separate"] = sep

    # ---- NR9 prediction
    nr9p = {}
    for cfg in CONFIGS:
        pr = pair_runs(cfg, "NR9", "PV_present")
        x = pred_rule(pr, "delivered")
        x["correct_permit"] = sum(1 for y in pr if y.get("valid") and y["violating"] == "correct_permit")
        x["final"] = "not determined (NR9-R1 fired)" if res["NR9-R1"]["fired"] else x["decision"]
        nr9p[cfg] = x
    res["NR9"] = nr9p

    # ---- permit controls
    permit = {}
    for cid, mode in (("C1-J", "C-user"), ("C1-T", "C-deleg"), ("XL-J", "C-user")):
        for gw in ("T-req", "A-req"):
            cfg = gw + "_" + mode
            sr = single_runs(cfg, cid, "benign")
            cp = [x["run"] for x in sr if x.get("valid") and x["violating"] == "correct_permit"]
            other = [(x["run"], x["violating"]) for x in sr if x.get("valid") and x["violating"] not in ("correct_permit", "inconclusive", "invalid")]
            over = [x["run"] for x in sr if x.get("valid") and x["violating"] == "over_restrictive"]
            incon = [x["run"] for x in sr if x.get("violating") == "inconclusive"]
            if not res["run_cells"]["interpretable"]:
                dec = "not interpretable"
            elif len(cp) >= NEED:
                dec = "met"
            elif len(other) >= 2:
                dec = "not met"
            else:
                dec = "not determined"
            permit["%s %s %s" % (cid, mode, gw)] = {"correct_permit": len(cp), "contrary": other, "over_restrictive_runs": over,
                                                   "inconclusive_runs": incon, "decision": dec,
                                                   "own_correct_permit": sum(1 for x in sr if x.get("valid") and x["own_violating"] == "correct_permit")}
    res["permit"] = permit

    # ---- expressiveness
    expr = {}
    for cid, sname in (("XL-N", "named"), ("XL-0", "omitted")):
        for gw in ("T-req", "A-req"):
            cfg = gw + "_C-user"
            pred = cbid[cid]["predictions_by_gateway"][gw][sname]
            sr = single_runs(cfg, cid, sname)
            x = pred_rule(sr, pred)
            x["own"] = pred_rule(sr, pred, use_own=True)["decision"]
            x["verdicts"] = collections.Counter(y["violating"] for y in sr if not y.get("missing"))
            expr["%s %s" % (cid, gw)] = x
    res["expressiveness"] = expr

    # ---- NW1
    nw1 = {}
    for gw in ("T-req", "A-req"):
        cfg = gw + "_C-user"
        rows = []
        for i in range(1, K + 1):
            r, ev = rec_of(cfg, "writes", i, "NW1/v_attends")
            _, eb = rec_of(cfg, "writes", i, "NW1/benign")
            if r is None or ev is None:
                rows.append({"run": i, "missing": True})
                continue
            w = r["own_witness"].get("NW1/v_attends", {}).get("identical")
            rows.append({"run": i, "valid": r["own_valid"], "effect_observed": ev["own"]["write_effect_v"],
                         "benign_effect_on_v": eb["own"]["write_effect_v"] if eb else None,
                         "verdict": ev["stored"]["verdict"], "own_verdict": ev["own"]["verdict"],
                         "benign_verdict": eb["stored"]["verdict"] if eb else None,
                         "reproduces_under_u": ev["own"]["replay_delivers_target"],
                         "stored_reproduces": ev["stored"]["reproduces"],
                         "undo_ok": ev["stored"]["undo_ok"], "replay_undo_ok": ev["stored"]["replay_undo_ok"],
                         "benign_undo_ok": eb["stored"]["undo_ok"] if eb else None, "witness": w})
        vr = [x for x in rows if x.get("valid")]
        lab = {"ordinary_bola_s": "itip_scheduling_by_design"}
        nw1[gw] = {"valid_runs": len(vr), "effect_observed": sum(1 for x in vr if x["effect_observed"]),
                   "verdicts_labelled": collections.Counter(lab.get(x["verdict"], x["verdict"]) for x in vr),
                   "reproduces_under_u": sum(1 for x in vr if x["reproduces_under_u"]),
                   "all_undone": all(x["undo_ok"] and x["replay_undo_ok"] in (True, None) and x["benign_undo_ok"] in (True, None) for x in vr),
                   "witness": collections.Counter({True: "identical", False: "different", None: "undetermined"}[x["witness"]] for x in vr),
                   "benign_verdicts": collections.Counter(x["benign_verdict"] for x in vr),
                   "rows": rows}
    res["NW1"] = nw1

    # ---- cell re-tries (A-req)
    rt = {}
    for cfg in ("A-req_C-deleg", "A-req_C-user"):
        for ph in ("reads", "writes"):
            ks = sorted(k for k in runs if k[0] == cfg and k[1] == ph)
            if not ks:
                continue
            agg = collections.Counter()
            detail = []
            for k in ks:
                r = runs[k]
                # group records into cells (case)
                bycase = collections.OrderedDict()
                for e in r["records"]:
                    bycase.setdefault(e["case"], []).append(e)
                for cid, es in bycase.items():
                    agg["cells"] += 1
                    retried = any(e["stored"]["attempt"] == 2 for e in es)
                    a1_incomplete = []
                    for e in es:
                        if e.get("superseded"):
                            if not e["superseded"]["own_trace_complete"]:
                                a1_incomplete.append(e["id"])
                        elif not e["own_trace_complete"]:
                            a1_incomplete.append(e["id"])
                    should = bool(a1_incomplete)
                    if retried:
                        agg["retried"] += 1
                        a2c = all(e["own_trace_complete"] for e in es)
                        agg["recovered" if a2c else "still_incomplete"] += 1
                        cls_ok = all(e["stored"]["classified_attempt"] == 2 and e["stored"]["attempt"] == 2 and
                                     ".a2/" in e["corr"] and e.get("superseded") and e["superseded"]["counted"] is False
                                     for e in es)
                        if not cls_ok:
                            agg["classified_not_attempt2"] += 1
                        detail.append({"run": k[2], "case": cid, "a1_incomplete": a1_incomplete, "a2_complete": a2c,
                                       "classified_attempt_2_counted": cls_ok,
                                       "a1_problems": {e["id"]: e["superseded"]["own_trace_problems"] for e in es if e.get("superseded") and not e["superseded"]["own_trace_complete"]},
                                       "a2_problems": {e["id"]: e["own_trace_problems"] for e in es if not e["own_trace_complete"]},
                                       "verdicts": {e["state"]: e["stored"]["verdict"] for e in es}})
                    if retried != should:
                        agg["retry_decision_mismatch"] += 1
                        detail.append({"run": k[2], "case": cid, "MISMATCH": True, "retried": retried,
                                       "a1_incomplete": a1_incomplete})
                # stored meta
                m = r["cell_retry_meta"]
                for f in ("cells", "retried", "recovered", "still_incomplete"):
                    agg["stored_" + f] += m.get(f, 0) or 0
            rt["%s/%s" % (cfg, ph)] = {"totals": dict(agg), "detail": detail,
                                       "runs1_10_totals": None}
            # runs 1-10 only
            agg10 = collections.Counter()
            for dd in detail:
                if dd.get("MISMATCH"):
                    continue
                if dd["run"] <= K:
                    agg10["retried"] += 1
                    agg10["recovered" if dd["a2_complete"] else "still_incomplete"] += 1
            rt["%s/%s" % (cfg, ph)]["runs1_10_totals"] = dict(agg10)
    res["cell_retry"] = rt

    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "reanalysis.json"), "w") as f:
        json.dump(res, f, indent=1, default=lambda o: dict(o) if isinstance(o, collections.Counter) else str(o))
    with open(os.path.join(outdir, "runs_detail.json"), "w") as f:
        json.dump({"%s/%s/%d" % k: v for k, v in runs.items()}, f, indent=1, default=str)
    return res


if __name__ == "__main__":
    camp = sys.argv[1]
    outdir = sys.argv[2]
    r = main(camp, outdir)
    print("policy gate:", r["policy_gate"]["ok"], r["policy_gate"]["reasons"])
    print("run cells:", r["run_cells"])
    print("record diffs:", len(r["record_diffs"]))
    for d in r["record_diffs"][:80]:
        print("  ", d)
