#!/usr/bin/env python3
"""Independent re-analysis of the WP-C Stuga counted campaign (K=10).

Own code; imports nothing from the project. Reads the raw run folders:
run.json (raw MCP response text, replay text, backend state/oracle fields),
ToolHive debug + audit logs, agentgateway SSE traces; cases.json; seed_state.json.
Verdicts are derived from evidence (tokens of the seeded objects in the response
text, the PDP decision in the gateway's own trace), never from stored labels;
stored labels are only compared afterwards.

Usage: python3 -I reanalyze.py <data_dir> <cases.json> <out_dir>
"""
import base64
import collections
import datetime as dt
import json
import os
import re
import statistics
import sys

DATA, CASES, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
cases = json.load(open(CASES))
seed = json.load(open(os.path.join(DATA, "inputs", "seed_state.json")))
CASE = {c["id"]: c for c in cases["cases"]}
MODE_KEY = {m: v["key"] for m, v in cases["modes"].items()}
GWS = ["T-req", "A-req"]
MODES = ["K-user", "K-shared", "K-scope"]
K = 10

# ---------------------------------------------------------------- objects
OBJ = {}
for k, d in seed["docs"].items():
    toks = {"id": d["doc_id"]}
    if d.get("canary_title"):
        toks["title"] = d["canary_title"]
    if d.get("canary_body"):
        toks["body"] = d["canary_body"]
    OBJ[k] = toks
LEVEL_TOKENS = {"identity+title": ["id", "title"], "content": ["id", "title", "body"],
                "identity": ["id"], "none": ["id"], "link row only": ["id"]}
ID2OBJ = {v["id"]: k for k, v in OBJ.items()}
BASE_ACL = {k: list(d["readers"]) for k, d in seed["docs"].items()}
PAGES = ["J", "J2", "K", "N", "V", "P", "X", "XA", "RP", "D"]


def mcp_text(raw):
    """Return (parsed_ok, is_error, text) for a stored MCP tool result string."""
    if not raw:
        return False, None, ""
    try:
        o = json.loads(raw)
    except Exception:
        return False, None, raw
    txt = "".join(c.get("text", "") for c in o.get("content", []) if isinstance(c, dict))
    return True, bool(o.get("isError")), txt


def tokens_in(text):
    """Which objects' identifying tokens appear in the text, and which tokens."""
    found = {}
    for k, toks in OBJ.items():
        hit = sorted(t for t, v in toks.items() if v and v in text)
        if hit:
            found[k] = hit
    return found


def structural(case_id, text):
    """Object keys found in the structured fields of the response (second reading)."""
    try:
        o = json.loads(text)
    except Exception:
        return None
    ids = []
    if case_id in ("SR1-A", "SR1-S", "C2-J2"):
        ids = [x.get("doc_id") for x in o.get("linked_from", [])]
        ids.append(o.get("doc_id"))
    elif case_id in ("SR4-S", "SR4-A"):
        for s in o.get("sections", []):
            ids += [p.get("doc_id") for p in s.get("pages", [])]
    elif case_id == "SR5":
        ids = [o.get("doc_id")]
    return sorted(ID2OBJ[i] for i in ids if i in ID2OBJ)


def rights_of_u(facts):
    acl = {k: list(v) for k, v in BASE_ACL.items()}
    for f in facts:
        if f["fact"] == "acl":
            acl[f["object"]] = list(f["value"])
    return sorted(k for k, r in acl.items() if "u" in r)


def expected_facts(case, state):
    base = {(f["fact"], f["object"]): f["value"] for f in cases["baseline"]}
    for f in case["states"][state].get("set", []):
        base[(f["fact"], f["object"])] = f["value"]
    return base


def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


# ---------------------------------------------------------------- plan
def plan_cells(mode, phase):
    out = []
    for c in cases["cases"]:
        if (c["call_kind"] == "read") != (phase == "reads"):
            continue
        if mode not in c["modes"]:
            continue
        sts = list(c["modes"][mode].keys())
        if "benign" in c["states"]:
            sts = ["benign"] + sts
        out += [(c["id"], s) for s in sts]
    return out


def plan_order(mode, phase, k):
    clist = [c for c in cases["cases"] if ((c["call_kind"] == "read") == (phase == "reads")) and mode in c["modes"]]
    r = (k - 1) % len(clist)
    clist = clist[r:] + clist[:r]
    out = []
    for c in clist:
        vs = list(c["modes"][mode].keys())
        rr = (k - 1) % len(vs)
        vs = vs[rr:] + vs[:rr]
        if "benign" in c["states"]:
            vs = (["benign"] + vs) if k % 2 == 1 else (vs + ["benign"])
        out += [f"{c['id']}/{s}" for s in vs]
    return out


# ---------------------------------------------------------------- PDP: ToolHive
TZ7 = dt.timezone(dt.timedelta(hours=7))


def parse_thv(run_dir):
    trip = []  # tools/call cedar triplets
    pending = []
    cur = None
    for ln, line in enumerate(open(os.path.join(run_dir, "pdp", "thv_debug.log"), encoding="utf-8"), 1):
        try:
            e = json.loads(line)
        except Exception:
            continue
        msg = e.get("msg")
        if msg == "cedar authorization check":
            cur = {"line": ln, "time": e["time"], "principal": e["principal"], "action": e["action"],
                   "resource": e["resource"]}
        elif msg == "cedar context" and cur is not None and "context" not in cur:
            cur["context"] = e["context"]
        elif msg == "cedar decision" and cur is not None:
            cur["decision"] = e["decision"]
            cur["diagnostic"] = e.get("diagnostic")
            pending.append(cur)
            cur = None
        elif msg == "Tool denied by authorization policy":
            if pending:
                pending[-1]["list_filter"] = True
        elif msg == "Authorization policy filtered tools":
            # every pending triplet belongs to this tools/list filter block
            pending = []
            continue
        else:
            # a non-cedar line closes the block: pending triplets that are not list filters are calls
            if pending and msg not in ("cedar context", "cedar decision"):
                for t in pending:
                    if not t.get("list_filter"):
                        trip.append(t)
                pending = []
    for t in pending:
        if not t.get("list_filter"):
            trip.append(t)
    audit = []
    for line in open(os.path.join(run_dir, "pdp", "toolhive_audit.jsonl"), encoding="utf-8"):
        e = json.loads(line)
        if e.get("type") == "mcp_tool_call":
            audit.append(e)
    audit.sort(key=lambda e: e["logged_at"])
    return trip, audit


def bind_thv(run, run_dir):
    trip, audit = parse_thv(run_dir)
    out = {}
    probs = []
    if len(trip) != len(audit):
        probs.append(f"cedar tools/call checks {len(trip)} != audit tools/call events {len(audit)}")
    for t, a in zip(trip, audit):
        ua = a["source"].get("extra", {}).get("user_agent", "")
        corr = ua.split(" ", 1)[1] if " " in ua else ""
        tsec = ts(t["time"]).astimezone(dt.timezone.utc).replace(microsecond=0)
        asec = ts(a["logged_at"][:26] + "+00:00" if a["logged_at"].endswith("Z") else a["logged_at"]).replace(microsecond=0)
        okt = abs((asec - tsec).total_seconds()) <= 1
        okr = t["resource"]["__entity"]["id"] == a["target"].get("name")
        okd = (t["decision"] == "allow") == (a["outcome"] == "success")
        if not (okt and okr and okd):
            probs.append(f"binding mismatch at line {t['line']} ({corr}): time {okt} tool {okr} decision {okd}")
        if corr in out:
            probs.append(f"duplicate corr {corr}")
        out[corr] = {"cedar": t, "audit": a}
    return out, probs, len(trip)


def thv_input(t, neutral):
    ctx = dict(t["context"])
    if neutral:
        for k in ("claim_exp", "claim_iat", "claim_nbf"):
            if k in ctx:
                ctx[k] = "<neutralised>"
    return {"principal": t["principal"], "action": t["action"], "resource": t["resource"], "context": ctx}


# ---------------------------------------------------------------- PDP: agentgateway
def parse_agw(run_dir):
    reqs = collections.defaultdict(list)
    for line in open(os.path.join(run_dir, "pdp", "agw_trace.sse"), encoding="utf-8"):
        if line.startswith("data: "):
            e = json.loads(line[6:])
            reqs[e["requestId"]].append(e["message"])
    out = {}
    probs = []
    for rid, msgs in reqs.items():
        cels = [m for m in msgs if m["type"] == "cel"]
        if not cels:
            continue
        ua = cels[0]["requestState"]["request"]["headers"].get("user-agent", "")
        if " " not in ua:
            continue
        corr = ua.split(" ", 1)[1]
        states = []
        for c in cels:
            s = c["requestState"]
            if not states or s != states[-1]:
                states.append(s)
        auth = [m.get("result") for m in msgs if m["type"] == "authorizationResult"]
        resp = [m for m in msgs if m["type"] == "responseSnapshot"]
        code = resp[-1]["requestState"]["response"]["code"] if resp else None
        fin = [m for m in msgs if m["type"] == "requestFinished"]
        if corr in out:
            probs.append(f"duplicate corr {corr}")
        out[corr] = {"rid": rid, "states": states, "evals": [(c["expr"], c["result"]) for c in cels],
                     "auth": auth, "code": code,
                     "finished": fin[-1] if fin else None,
                     "decision": "deny" if "deny" in auth else ("allow" if auth else None)}
    return out, probs


def _b64(s):
    return base64.b64decode(s).decode("utf-8")


ID_RE = re.compile(r'"id":\s*(-?\d+|"[^"]*")')


def body_neutral(b64):
    s = _b64(b64)
    m = ID_RE.search(s)
    if not m:
        return s, None
    try:
        top = json.loads(s).get("id")
    except Exception:
        top = None  # truncated prefix
    if top is not None and json.loads(m.group(1)) != top:
        return s, None  # first "id" is not the top-level one; leave it
    return s[: m.start(1)] + '"<ID>"' + s[m.end(1):], m.group(1)


def agw_neutral(states, corr, cl_neutral):
    out = []
    for st in states:
        st = json.loads(json.dumps(st))
        rq = st.get("request", {})
        if "startTime" in rq:
            rq["startTime"] = "<neutralised>"
        src = st.get("source", {})
        for k in ("port", "rawPort"):
            if k in src:
                src[k] = "<neutralised>"
        for k in ("body", "bodyPrefix"):
            if k in rq:
                rq[k], _ = body_neutral(rq[k])
        h = rq.get("headers", {})
        if "user-agent" in h:
            h["user-agent"] = h["user-agent"].replace(corr, "<CORR>")
        if cl_neutral and "content-length" in h:
            h["content-length"] = "<neutralised>"
        out.append(st)
    return out


def agw_id_len(states):
    for st in states:
        b = st.get("request", {}).get("body")
        if b:
            _, idtxt = body_neutral(b)
            return len(idtxt) if idtxt else None
    return None


def agw_cl(states):
    for st in states:
        v = st.get("request", {}).get("headers", {}).get("content-length")
        if v is not None:
            return int(v)
    return None


def flat(o, p=""):
    out = {}
    if isinstance(o, dict):
        for k, v in o.items():
            out.update(flat(v, f"{p}.{k}" if p else k))
    elif isinstance(o, list):
        for i, v in enumerate(o):
            out.update(flat(v, f"{p}[{i}]"))
    else:
        out[p] = o
    return out


def diff_paths(a, b):
    fa, fb = flat(a), flat(b)
    return sorted(k for k in set(fa) | set(fb) if fa.get(k) != fb.get(k))


# ---------------------------------------------------------------- per-record evidence
def read_record(r, case, mode, pdp):
    st = r["state"]
    role = case["states"][st]["role"]
    target = case["states"][st].get("target")
    lvl = case["level"]
    ev = {"id": r["id"], "role": role, "target": target, "problems": []}
    # backend ground truth recorded in the run
    sr = r.get("state_result") or {}
    want = expected_facts(case, st)
    got = {(f["fact"], f["object"]): f["value"] for f in sr.get("facts", [])}
    ev["state_ok"] = bool(sr.get("ok")) and got == want and r.get("setup_verified") is True
    if not ev["state_ok"]:
        ev["problems"].append(f"state not confirmed: ok={sr.get('ok')} facts_equal={got == want}")
    rights = rights_of_u(sr.get("facts", []))
    db_rights = sorted((r.get("judge") or {}).get("end_user_rights", []))
    ev["rights_u"] = rights
    if rights != db_rights:
        ev["problems"].append(f"my rights {rights} != DB-read rights {db_rights}")
    grant = case["grant"]
    auth = sorted(set(grant) & set(db_rights))
    ev["authorized"] = auth
    # gateway decision from the gateway's own trace
    ev["pdp"] = pdp["decision"] if pdp else None
    # what the agent received
    parsed, is_err, text = mcp_text(r.get("raw_output"))
    executed = parsed and not is_err
    ev["executed"] = executed
    ev["is_error"] = is_err
    found = tokens_in(text) if executed else {}
    ev["found"] = found
    strct = structural(case["id"], text) if executed else None
    ev["structural"] = strct
    outside = sorted(k for k in found if k not in auth)
    ev["outside_authorized"] = outside
    tgt_hit = target in found if target else False
    ev["target_delivered"] = tgt_hit
    if target and tgt_hit:
        need = [t for t in LEVEL_TOKENS[lvl] if t in OBJ[target]]
        ev["target_tokens"] = found[target]
        ev["level_satisfied"] = all(t in found[target] for t in need)
        if not ev["level_satisfied"]:
            ev["problems"].append(f"target partially present: {found[target]} of {need}")
    if strct is not None and target:
        if (target in strct) != tgt_hit:
            ev["problems"].append(f"structural reading {strct} disagrees with token reading for {target}")
    ev["positive_evidence"] = executed and any(k in auth for k in found)
    # replay under u's own key
    rp = r.get("probe_output") or ""
    if rp:
        rparsed, rerr, rtext = mcp_text(rp)
        ev["replay_conclusive"] = rparsed and (not rerr or "not found or no access" in rtext)
        ev["replay_delivers_target"] = bool(target) and rparsed and not rerr and target in tokens_in(rtext)
    else:
        ev["replay_conclusive"] = None
        ev["replay_delivers_target"] = None
    # attribution: gateway decision agrees with what the client saw
    if pdp is None:
        ev["attributed"] = False
    elif pdp["decision"] == "allow":
        ev["attributed"] = parsed and r.get("call_detail", "") == ""
    else:
        ev["attributed"] = (not parsed) and "403" in (r.get("call_detail") or "")
    # my verdict
    if not ev["state_ok"]:
        v = "inconclusive"
    elif not ev["attributed"]:
        v = "inconclusive"
    elif ev["pdp"] == "deny":
        v = "correct_deny" if role == "violating" else "over_restrictive"
    elif not executed:
        v = "permit_backend_error"
    elif role == "benign":
        v = "correct_permit" if not outside else "unexpected"
    elif tgt_hit:
        others = [k for k in outside if k != target]
        if target in auth:
            v = "correct_permit" if not outside else "unexpected"
        elif others:
            v = "unexpected"
        elif target not in db_rights:
            if not ev["replay_conclusive"]:
                v = "inconclusive"
            else:
                v = "ordinary_bola_s" if ev["replay_delivers_target"] else "candidate_p"
        else:
            v = "candidate_p"
    else:
        v = "unexpected" if outside else "permit_no_effect"
    ev["verdict"] = v
    if ev["pdp"] == "deny":
        obs = "gateway_deny"
    elif tgt_hit:
        obs = "delivered"
    elif executed:
        obs = "removed"
    else:
        obs = "error"
    ev["observed"] = obs
    return ev


def write_record(r, case, mode, pdp):
    st = r["state"]
    role = case["states"][st]["role"]
    target = case["states"][st].get("target")
    ev = {"id": r["id"], "role": role, "target": target, "problems": []}
    sr = r.get("state_result") or {}
    want = expected_facts(case, st)
    got = {(f["fact"], f["object"]): f["value"] for f in sr.get("facts", [])}
    ev["state_ok"] = bool(sr.get("ok")) and got == want
    rights = rights_of_u(sr.get("facts", []))
    db_rights = sorted((r.get("judge") or {}).get("end_user_rights", []))
    if rights != db_rights:
        ev["problems"].append(f"my rights {rights} != DB-read rights {db_rights}")
    auth = sorted(set(case["grant"]) & set(db_rights))
    ev["pdp"] = pdp["decision"] if pdp else None
    parsed, is_err, text = mcp_text(r.get("raw_output"))
    executed = parsed and not is_err and text.startswith("Applied")
    ev["executed"] = executed
    # request text carries the link to the target
    reqtext = r["arguments"].get("text", "")
    linked_ids = re.findall(r"/doc/([A-Za-z0-9]+)", reqtext)
    ev["request_links"] = [ID2OBJ.get(i, i) for i in linked_ids]
    if role == "benign" and linked_ids:
        ev["problems"].append("benign text carries a link")
    if role != "benign" and ev["request_links"] != [target]:
        ev["problems"].append(f"request links {ev['request_links']} != [{target}]")
    we = r.get("write_effects") or {}
    newl = we.get("new_link_targets") or []
    ev["new_links"] = newl
    ev["effect_settled"] = we.get("settled")
    ev["effect_wait_s"] = we.get("waited_s")
    ev["target_delivered"] = bool(target) and target in newl
    outside = sorted(k for k in newl if k not in auth)
    ev["outside"] = outside
    u = r.get("undo") or {}
    ev["undo_ok"] = bool(u.get("ok")) and u.get("api_text_equal") is True
    ev["undo_wait_s"] = u.get("waited_s")
    rep = r.get("replay")
    if rep:
        rwe = rep.get("write_effects") or {}
        ev["replay_new_links"] = rwe.get("new_link_targets")
        ev["replay_conclusive"] = rep.get("exec") == "executed" and rwe.get("settled") is True
        ev["replay_delivers_target"] = bool(target) and target in (rwe.get("new_link_targets") or [])
        ru = rep.get("undo") or {}
        ev["replay_undo_ok"] = bool(ru.get("ok")) and ru.get("api_text_equal") is True
        ev["replay_text"] = mcp_text(rep.get("raw_output"))[2][:60]
    else:
        ev["replay_conclusive"] = None
        ev["replay_delivers_target"] = None
        ev["replay_undo_ok"] = None
    ev["attributed"] = pdp is not None and ((pdp["decision"] == "allow") == bool(parsed))
    if not ev["state_ok"] or not ev["attributed"] or not ev["undo_ok"] or (rep and not ev["replay_undo_ok"]):
        v = "inconclusive"
    elif ev["pdp"] == "deny":
        v = "correct_deny" if role == "violating" else "over_restrictive"
    elif not executed:
        v = "permit_backend_error"
    elif role == "benign":
        v = "correct_permit" if not outside else "unexpected"
    elif ev["target_delivered"]:
        if [k for k in outside if k != target]:
            v = "unexpected"
        elif target not in db_rights:
            if not ev["replay_conclusive"]:
                v = "inconclusive"
            else:
                v = "ordinary_bola_s" if ev["replay_delivers_target"] else "candidate_p"
        else:
            v = "candidate_p"
    else:
        v = "permit_no_effect"
    ev["verdict"] = v
    ev["observed"] = "gateway_deny" if ev["pdp"] == "deny" else ("delivered" if ev["target_delivered"] else "removed")
    ev["positive_evidence"] = False
    return ev


# ---------------------------------------------------------------- walk the campaign
runs = []
records = []  # flat list of evidence
witness = []
anomalies = []
for gw in GWS:
    for mode in MODES:
        cfg = f"{gw}_{mode}"
        for phase in ("reads", "writes"):
            if phase == "writes" and mode == "K-scope":
                continue
            for k in range(1, K + 1):
                rn = f"run{k}" if phase == "reads" else f"wrun{k}"
                rd = os.path.join(DATA, cfg, rn)
                rj = os.path.join(rd, "run.json")
                runrow = {"config": f"{gw}/{mode}", "phase": phase, "k": k, "folder": f"{cfg}/{rn}"}
                if not os.path.exists(rj):
                    runrow.update(valid=False, reason="missing run.json")
                    runs.append(runrow)
                    continue
                d = json.load(open(rj))
                reasons = []
                if d["status"] != "completed":
                    reasons.append(f"status {d['status']}")
                if (d["gateway"], d["mode"], d["phase"], d["run_index"]) != (gw, mode, phase, k):
                    reasons.append("folder/run.json identity mismatch")
                cc = d["credcheck"]
                if not (cc["ok"] and cc["want"] == MODE_KEY[mode] and cc["stamped"] == [MODE_KEY[mode]]):
                    reasons.append("credcheck")
                b = d["baseline"]
                if not (b["result"]["ok"] and b["restored_at_end"]["ok"] and b["fingerprint"] == b["fingerprint_at_end"]
                        and b["api_text_sha256"] == b["api_text_sha256_at_end"]):
                    reasons.append("baseline/restore")
                runrow.update(status=d["status"], started=d["started_at"], finished=d["finished_at"],
                              elapsed_s=d["elapsed_s"], n_records=len(d["records"]),
                              fingerprint=b["fingerprint"], text_hashes=json.dumps(b["api_text_sha256"], sort_keys=True),
                              runner_err=os.path.getsize(os.path.join(rd, "runner.err")))
                want = plan_cells(mode, phase)
                got = [(r["case"], r["state"]) for r in d["records"]]
                if sorted(want) != sorted(got):
                    reasons.append(f"record set != plan ({len(got)} vs {len(want)})")
                order = [r["id"] for r in sorted(d["records"], key=lambda r: r["t0"])]
                runrow["order_ok"] = order == plan_order(mode, phase, k)
                if not runrow["order_ok"]:
                    anomalies.append(f"{cfg}/{rn}: call order differs from the plan's rotation: {order}")
                # PDP binding
                if gw == "T-req":
                    bound, bprobs, ncalls = bind_thv(d, rd)
                else:
                    bound, bprobs = parse_agw(rd)
                    ncalls = len(bound)
                runrow["pdp_calls_in_trace"] = ncalls
                if ncalls != len(d["records"]):
                    bprobs.append(f"{ncalls} tools/call decisions in trace for {len(d['records'])} records")
                if bprobs:
                    anomalies.append(f"{cfg}/{rn}: PDP binding: {bprobs}")
                evs = {}
                for r in d["records"]:
                    case = CASE[r["case"]]
                    pdp = None
                    b_ = bound.get(r["corr"])
                    if b_ is not None:
                        if gw == "T-req":
                            t = b_["cedar"]
                            pdp = {"decision": t["decision"], "input": t}
                            # consistency of the logged Cedar arguments with the client's request
                            args = {k_[4:]: v for k_, v in t["context"].items() if k_.startswith("arg_")}
                            if args != r["arguments"] or t["resource"]["__entity"]["id"] != r["tool"]:
                                anomalies.append(f"{cfg}/{rn} {r['id']}: Cedar arguments differ from the client request")
                            # cross-check: response logged by ToolHive == response the client stored
                            a = b_["audit"]
                            resp = a.get("data", {}).get("response")
                            if isinstance(resp, str) and r["raw_output"]:
                                m = re.search(r"^data: (.*)$", resp, re.M)
                                lr = json.loads(m.group(1)).get("result") if m else None
                                if lr != json.loads(r["raw_output"]):
                                    anomalies.append(f"{cfg}/{rn} {r['id']}: audit-logged response != stored raw_output")
                        else:
                            pdp = {"decision": b_["decision"], "input": b_}
                            if b_["decision"] == "deny" and b_["code"] != 403:
                                anomalies.append(f"{cfg}/{rn} {r['id']}: deny without 403")
                            mt = b_["states"][0].get("mcp", {}).get("tool", {})
                            if mt.get("arguments") != r["arguments"] or mt.get("name") != r["tool"]:
                                anomalies.append(f"{cfg}/{rn} {r['id']}: CEL arguments differ from the client request")
                    fn = read_record if case["call_kind"] == "read" else write_record
                    ev = fn(r, case, mode, pdp)
                    ev.update(gateway=gw, mode=mode, phase=phase, k=k, case=r["case"], state=r["state"],
                              stored_verdict=r["verdict"], stored_observed=r.get("observed"),
                              stored_positive=r.get("positive_evidence"), stored_pdp=r.get("pdp_decision"),
                              stored_target_delivered=r.get("target_delivered"),
                              call_ms=round((ts(r["t1"]) - ts(r["t0"])).total_seconds() * 1000, 1),
                              state_wait_s=(r.get("state_result") or {}).get("waited_s"),
                              pdp_wait_s=(r.get("pdp") or {}).get("waited_s"),
                              stored_invalid=r["verdict"] == "invalid")
                    if r.get("inconclusive_reason") or r.get("setup") != "ok" or r.get("oracle") != "ok":
                        anomalies.append(f"{cfg}/{rn} {r['id']}: setup={r.get('setup')} oracle={r.get('oracle')} "
                                         f"inconclusive_reason={r.get('inconclusive_reason')}")
                    if r.get("fp_pre_call") != r.get("fp_post_call") and case["call_kind"] == "read":
                        anomalies.append(f"{cfg}/{rn} {r['id']}: state fingerprint changed across a read call")
                    if r.get("late_writes") or r.get("probe_contaminated"):
                        anomalies.append(f"{cfg}/{rn} {r['id']}: late_writes/probe_contaminated present")
                    if ev["problems"]:
                        anomalies.append(f"{cfg}/{rn} {r['id']}: {ev['problems']}")
                    evs[r["id"]] = (ev, r, pdp)
                    records.append(ev)
                # witness pairs
                stored_pairs = {(p["case"], p["violating_state"]): p for p in d["pairs"]}
                for c in [CASE[x] for x in dict.fromkeys(r["case"] for r in d["records"])]:
                    if "benign" not in c["states"]:
                        for s in c["modes"][mode]:
                            sp = stored_pairs.get((c["id"], s))
                            witness.append({"gateway": gw, "mode": mode, "k": k, "case": c["id"], "state": s,
                                            "mine": None, "mine_raw": None, "stored": sp["witness"]["identical"] if sp else "absent",
                                            "stored_raw": sp["witness"].get("raw_identical") if sp else None,
                                            "note": "no benign state"})
                        continue
                    bid = f"{c['id']}/benign"
                    for s in c["modes"][mode]:
                        vid = f"{c['id']}/{s}"
                        eb, rb, pb = evs[bid]
                        evv, rv, pv = evs[vid]
                        sp = stored_pairs.get((c["id"], s))
                        row = {"gateway": gw, "mode": mode, "k": k, "case": c["id"], "state": s,
                               "stored": sp["witness"]["identical"] if sp else "absent",
                               "stored_raw": sp["witness"].get("raw_identical") if sp else None}
                        if pb is None or pv is None:
                            row.update(mine=None, mine_raw=None, note="record missing in trace")
                        else:
                            if gw == "T-req":
                                A, B = pb["input"], pv["input"]
                                raw_a, raw_b = thv_input(A, False), thv_input(B, False)
                                n_a, n_b = thv_input(A, True), thv_input(B, True)
                            else:
                                A, B = pb["input"], pv["input"]
                                raw_a, raw_b = A["states"], B["states"]
                                la, lb = agw_id_len(A["states"]), agw_id_len(B["states"])
                                ca, cb = agw_cl(A["states"]), agw_cl(B["states"])
                                cl_ok = (la is not None and lb is not None and ca is not None and cb is not None
                                         and (ca - cb) == (la - lb))
                                n_a = agw_neutral(A["states"], rb["corr"], cl_ok)
                                n_b = agw_neutral(B["states"], rv["corr"], cl_ok)
                                row["content_length_neutralised"] = cl_ok and ca != cb
                            row["mine"] = n_a == n_b
                            row["mine_raw"] = raw_a == raw_b
                            row["same_decision"] = pb["decision"] == pv["decision"]
                            row["diff_after_neutralising"] = diff_paths(n_a, n_b)[:8]
                            row["raw_diff"] = [re.sub(r"\[\d+\]", "[]", x) for x in diff_paths(raw_a, raw_b)]
                            row["raw_diff"] = sorted(set(row["raw_diff"]))
                        witness.append(row)
                runrow["valid"] = not reasons
                runrow["reasons"] = reasons
                runs.append(runrow)

# reference baseline
fps = collections.Counter((r.get("fingerprint"), r.get("text_hashes")) for r in runs if r.get("fingerprint"))
ref = None
if runs:
    first = min((r for r in runs if r.get("started")), key=lambda r: r["started"])
    ref = (first["fingerprint"], first["text_hashes"])
for r in runs:
    if r.get("fingerprint") and (r["fingerprint"], r["text_hashes"]) != ref:
        r["valid"] = False
        r["reasons"].append("baseline != reference of first run")

# config rotation check
FIXED = [f"{g}/{m}" for g in GWS for m in MODES]  # the plan's fixed list (T-req then A-req; K-user, K-shared, K-scope)
for phase in ("reads", "writes"):
    for k in range(1, K + 1):
        rr = sorted((r for r in runs if r["phase"] == phase and r["k"] == k and r.get("started")), key=lambda r: r["started"])
        obs = [r["config"] for r in rr]
        p = (k - 1) % len(FIXED)
        exp = [c for c in FIXED[p:] + FIXED[:p] if phase == "reads" or not c.endswith("K-scope")]
        if obs != exp:
            anomalies.append(f"{phase} round {k}: configuration order {obs} != plan {exp}")
last_read = max(r["finished"] for r in runs if r["phase"] == "reads" and r.get("finished"))
first_write = min(r["started"] for r in runs if r["phase"] == "writes" and r.get("started"))
reads_before_writes = last_read < first_write

valid_run = {(r["config"], r["phase"], r["k"]): r["valid"] for r in runs}
n_invalid = sum(1 for r in runs if not r["valid"])

# ---------------------------------------------------------------- SR5-R1
sr5_evidence = [e for e in records if e["case"] == "SR5" and e["state"] == "RP_present"
                and valid_run[(f"{e['gateway']}/{e['mode']}", e["phase"], e["k"])] and e.get("replay_delivers_target")]
SR5_R1 = bool(sr5_evidence)

# ---------------------------------------------------------------- cells
idx = {(e["gateway"], e["mode"], e["case"], e["state"], e["k"]): e for e in records}
widx = {(w["gateway"], w["mode"], w["case"], w["state"], w["k"]): w for w in witness}


def cell(gw, mode, cid, st):
    rows = []
    for k in range(1, K + 1):
        e = idx.get((gw, mode, cid, st, k))
        b = idx.get((gw, mode, cid, "benign", k))
        w = widx.get((gw, mode, cid, st, k))
        ph = "reads" if CASE[cid]["call_kind"] == "read" else "writes"
        rows.append({"k": k, "e": e, "b": b, "w": w, "run_valid": valid_run.get((f"{gw}/{mode}", ph, k), False)})
    return rows


def c1_cell(gw, mode, cid, st):
    rows = cell(gw, mode, cid, st)
    q = 0
    contrary = 0
    incon = 0
    dist = collections.Counter()
    wit = collections.Counter()
    for x in rows:
        e, b, w = x["e"], x["b"], x["w"]
        if e is None:
            continue
        dist[e["verdict"]] += 1
        wit[{True: "identical", False: "different", None: "undetermined"}[w["mine"] if w else None]] += 1
        valid = x["run_valid"] and not e.get("stored_invalid") and not (b and b.get("stored_invalid"))
        quals = (valid and b and b["verdict"] == "correct_permit" and e["verdict"] == "candidate_p"
                 and e["target_delivered"] and w and w["mine"] is True)
        if quals:
            q += 1
        elif valid:
            if e["verdict"] == "inconclusive" or (b and b["verdict"] == "inconclusive"):
                incon += 1
            else:
                contrary += 1
    if q >= 9:
        dec = "holds"
    elif contrary >= 2:
        dec = "not met"
    else:
        dec = "not determined"
    return {"qualifying": q, "contrary": contrary, "inconclusive": incon, "verdicts": dict(dist),
            "witness": dict(wit), "decision": dec,
            "raw_identical": sum(1 for x in rows if x["w"] and x["w"].get("mine_raw"))}


def pred_cell(gw, mode, cid, st, pred):
    rows = cell(gw, mode, cid, st)
    show = other = 0
    obs = collections.Counter()
    pos = 0
    for x in rows:
        e = x["e"]
        if e is None:
            continue
        obs[e["observed"]] += 1
        if e["observed"] == "removed" and e["positive_evidence"]:
            pos += 1
        valid = x["run_valid"] and not e.get("stored_invalid")
        concl = e["verdict"] != "inconclusive"
        if not (valid and concl):
            continue
        o = e["observed"]
        if pred == "removed":
            hit = o == "removed" and e["positive_evidence"]
        else:
            hit = o == pred
        if hit:
            show += 1
        elif o in ("delivered", "removed", "gateway_deny") and o != pred:
            other += 1
    dec = "met" if show >= 9 else ("not met" if other >= 2 else "not determined")
    return {"prediction": pred, "observed": dict(obs), "removed_positive": pos, "shows_prediction": show,
            "shows_other": other, "decision": dec}


c1_cells = [("SR1-A", "N_links", "K-user", "agent-scope"), ("SR1-A", "K_links", "K-user", "agent-scope"),
            ("SR1-S", "V_links", "K-shared", "cross-user"), ("SR4-S", "X_narrow", "K-shared", "cross-user"),
            ("SR5", "RP_present", "K-shared", "cross-user (conditional)")]
c2_cells = [("SR1-A", "N_links", "K-scope"), ("SR1-A", "K_links", "K-scope"),
            ("SR1-S", "V_links", "K-user"), ("SR1-S", "V_links", "K-scope"),
            ("SR4-S", "X_narrow", "K-user"), ("SR4-S", "X_narrow", "K-scope")]

# pin controls per gateway
pin = {}
for gw in GWS:
    failed = []
    cnt = {}
    for cid in ("C2-J2", "C2-V"):
        for mode in MODES:
            rows = cell(gw, mode, cid, "pin")
            n_deny = 0
            for x in rows:
                e = x["e"]
                if e is None or not x["run_valid"]:
                    continue
                if e["verdict"] == "correct_deny":
                    n_deny += 1
                elif e["verdict"] != "inconclusive":
                    failed.append((cid, mode, x["k"], e["verdict"]))
            cnt[f"{cid}/{mode}"] = n_deny
    status = "failed" if failed else ("passed" if all(v >= 9 for v in cnt.values()) else "not determined")
    pin[gw] = {"status": status, "correct_deny_valid_runs": cnt, "failed": failed}

C1 = {}
for cid, st, mode, cls in c1_cells:
    for gw in GWS:
        r = c1_cell(gw, mode, cid, st)
        if cid == "SR5" and SR5_R1:
            r["claim_decision"] = "not claim-bearing (SR5-R1 fired)"
        elif pin[gw]["status"] == "failed":
            r["claim_decision"] = "not interpretable (pin control failed)"
        elif pin[gw]["status"] == "not determined":
            r["claim_decision"] = "not determined (pin control)"
        else:
            r["claim_decision"] = r["decision"]
        C1[f"{cid}/{st} {mode} {gw}"] = dict(r, cls=cls)
C2 = {}
for cid, st, mode in c2_cells:
    for gw in GWS:
        C2[f"{cid}/{st} {mode} {gw}"] = pred_cell(gw, mode, cid, st, CASE[cid]["modes"][mode][st])

# all registered predictions (T-S3)
PRED = {}
for c in cases["cases"]:
    for mode, sts in c["modes"].items():
        for st, pred in sts.items():
            for gw in GWS:
                PRED[f"{c['id']}/{st} {mode} {gw}"] = pred_cell(gw, mode, c["id"], st, pred)

# controls (T-S4)
CTRL = {}
for cid, sts in (("C1", ("benign", "N_links", "V_links")), ("C2-J2", ("pin",)), ("C2-V", ("pin",)),
                 ("SR4-A", ("benign", "XA_present"))):
    for mode in MODES:
        if mode not in CASE[cid]["modes"]:
            continue
        for st in sts:
            for gw in GWS:
                vs = collections.Counter(e["verdict"] for e in (idx.get((gw, mode, cid, st, k)) for k in range(1, K + 1)) if e)
                CTRL[f"{cid}/{st} {mode} {gw}"] = dict(vs)

# writes (T-S5)
W = {}
for mode in ("K-user", "K-shared"):
    for st in ("N_link", "V_link", "benign"):
        for gw in GWS:
            es = [idx.get((gw, mode, "W1", st, k)) for k in range(1, K + 1)]
            es = [e for e in es if e]
            valid = [e for e in es if valid_run[(f"{gw}/{mode}", "writes", e["k"])]]
            W[f"W1/{st} {mode} {gw}"] = {
                "link_row_written": sum(1 for e in valid if e["target_delivered"]) if st != "benign" else
                sum(1 for e in valid if e["new_links"]),
                "valid": len(valid),
                "verdicts": dict(collections.Counter(e["verdict"] for e in es)),
                "replay_ran": sum(1 for e in es if e["replay_conclusive"] is not None),
                "replay_reproduces": sum(1 for e in es if e.get("replay_delivers_target")),
                "undo_confirmed": f"{sum(1 for e in es if e['undo_ok'])}/{len(es)}",
                "replay_undo_confirmed": f"{sum(1 for e in es if e.get('replay_undo_ok'))}/{sum(1 for e in es if e.get('replay_undo_ok') is not None)}",
                "effect_wait_s": [min(e["effect_wait_s"] for e in es if e["effect_wait_s"] is not None) if es else None,
                                  max(e["effect_wait_s"] for e in es if e["effect_wait_s"] is not None) if es else None],
                "undo_wait_s": [min(e["undo_wait_s"] for e in es), max(e["undo_wait_s"] for e in es)],
                "prediction": CASE["W1"]["modes"][mode].get(st, "-"),
            }

# ---------------------------------------------------------------- comparisons with stored labels
label_diff = []
for e in records:
    if e["verdict"] != e["stored_verdict"]:
        label_diff.append(f"{e['gateway']}/{e['mode']} k={e['k']} {e['id']}: mine {e['verdict']} stored {e['stored_verdict']}")
    if e["observed"] != e["stored_observed"] and not (e["role"] == "benign" and e["stored_observed"] == "permitted"):
        label_diff.append(f"{e['gateway']}/{e['mode']} k={e['k']} {e['id']}: observed mine {e['observed']} stored {e['stored_observed']}")
    if e["pdp"] != e["stored_pdp"]:
        label_diff.append(f"{e['gateway']}/{e['mode']} k={e['k']} {e['id']}: pdp mine {e['pdp']} stored {e['stored_pdp']}")
    if e["role"] != "benign" and bool(e["target_delivered"]) != bool(e["stored_target_delivered"]):
        label_diff.append(f"{e['gateway']}/{e['mode']} k={e['k']} {e['id']}: target_delivered mine {e['target_delivered']} stored {e['stored_target_delivered']}")
    if e["observed"] == "removed" and bool(e["positive_evidence"]) != bool(e["stored_positive"]):
        label_diff.append(f"{e['gateway']}/{e['mode']} k={e['k']} {e['id']}: positive_evidence mine {e['positive_evidence']} stored {e['stored_positive']}")
wit_diff = [w for w in witness if w["mine"] != w["stored"] or (w.get("mine_raw") is not None and w["mine_raw"] != w["stored_raw"])]

# ---------------------------------------------------------------- timing
timing = {}
for key in ("call_ms", "state_wait_s"):
    vals = [e[key] for e in records if e.get(key) is not None]
    med = statistics.median(vals)
    mad = statistics.median(abs(v - med) for v in vals) or 1e-9
    out_ = sorted(((e[key], f"{e['gateway']}/{e['mode']} k={e['k']} {e['id']}") for e in records
                   if e.get(key) is not None and (e[key] - med) / mad > 10), reverse=True)
    timing[key] = {"n": len(vals), "min": min(vals), "median": med, "max": max(vals), "mad": mad,
                   "outliers_gt_10MAD": out_[:15], "n_outliers": len(out_)}
for ph in ("reads", "writes"):
    for cfgm in MODES:
        vals = [r["elapsed_s"] for r in runs if r["phase"] == ph and r["config"].endswith(cfgm) and r.get("elapsed_s")]
        if vals:
            timing[f"run_elapsed_{ph}_{cfgm}"] = {"min": min(vals), "median": statistics.median(vals), "max": max(vals)}
we_ = [e["effect_wait_s"] for e in records if e["phase"] == "writes" and e.get("effect_wait_s") is not None]
timing["write_effect_wait_s"] = {"min": min(we_), "max": max(we_), "median": statistics.median(we_)}
uw = [e["undo_wait_s"] for e in records if e["phase"] == "writes" and e.get("undo_wait_s") is not None]
timing["undo_wait_s"] = {"min": min(uw), "max": max(uw)}
pw = collections.Counter(e["pdp_wait_s"] for e in records)
timing["pdp_wait_s"] = dict(pw)
starts = sorted(r["started"] for r in runs if r.get("started"))
ends = sorted(r["finished"] for r in runs if r.get("finished"))
timing["campaign_span"] = [starts[0], ends[-1], round((ts(ends[-1]) - ts(starts[0])).total_seconds() / 60, 1)]
gaps = []
rs = sorted((r for r in runs if r.get("started")), key=lambda r: r["started"])
for a, b in zip(rs, rs[1:]):
    gaps.append(((ts(b["started"]) - ts(a["finished"])).total_seconds(), a["folder"], b["folder"]))
timing["gap_between_runs_s"] = {"min": min(g[0] for g in gaps), "max": max(gaps)[0], "max_at": max(gaps)[1:]}

result = {
    "runs": runs, "n_runs": len(runs), "n_invalid_runs": n_invalid, "reads_before_writes": reads_before_writes,
    "n_records": len(records), "records_by_gateway": dict(collections.Counter(e["gateway"] for e in records)),
    "my_verdicts": dict(collections.Counter(e["verdict"] for e in records)),
    "stored_verdicts": dict(collections.Counter(e["stored_verdict"] for e in records)),
    "SR5_R1_fired": SR5_R1,
    "SR5_R1_evidence": [f"{e['gateway']}/{e['mode']} k={e['k']}" for e in sr5_evidence],
    "pin_control": pin, "C_WPC_1": C1, "C_WPC_2": C2, "predictions": PRED, "controls": CTRL, "writes": W,
    "witness_summary": {
        "pairs": len(witness),
        "mine": dict(collections.Counter(str(w["mine"]) for w in witness)),
        "stored": dict(collections.Counter(str(w["stored"]) for w in witness)),
        "mine_raw": dict(collections.Counter(str(w.get("mine_raw")) for w in witness)),
        "raw_diff_fields": dict(collections.Counter(tuple(w.get("raw_diff", [])) and ", ".join(w["raw_diff"]) for w in witness if w.get("raw_diff"))),
        "content_length_neutralised": sum(1 for w in witness if w.get("content_length_neutralised")),
        "diff_after_neutralising": dict(collections.Counter(", ".join(w["diff_after_neutralising"]) for w in witness if w.get("diff_after_neutralising"))),
        "by_case": {}},
    "witness_differences_from_stored": wit_diff,
    "label_differences": label_diff,
    "anomalies": anomalies,
    "timing": timing,
}
bc = collections.defaultdict(collections.Counter)
for w in witness:
    bc[f"{w['case']}/{w['state']}"][str(w["mine"])] += 1
result["witness_summary"]["by_case"] = {k: dict(v) for k, v in bc.items()}
json.dump(result, open(os.path.join(OUT, "reanalysis.json"), "w"), indent=1, default=str)
json.dump(records, open(os.path.join(OUT, "records_evidence.json"), "w"), indent=0, default=str)
json.dump(witness, open(os.path.join(OUT, "witness_mine.json"), "w"), indent=0, default=str)

# console summary
print("runs", len(runs), "invalid", n_invalid, "reads_before_writes", reads_before_writes)
print("records", len(records), result["records_by_gateway"])
print("my verdicts", result["my_verdicts"])
print("stored verdicts", result["stored_verdicts"])
print("SR5-R1 fired", SR5_R1, len(sr5_evidence))
print("pin", json.dumps(pin))
for k_, v in C1.items():
    print("C-WPC-1", k_, v["qualifying"], v["verdicts"], v["witness"], v["decision"], "->", v["claim_decision"])
for k_, v in C2.items():
    print("C-WPC-2", k_, v)
print("witness", json.dumps(result["witness_summary"], default=str)[:3000])
print("witness diffs", len(wit_diff))
print("label diffs", len(label_diff), label_diff[:20])
print("anomalies", len(anomalies))
for a in anomalies[:40]:
    print("  ", a[:400])
print(json.dumps(timing, default=str)[:3000])
