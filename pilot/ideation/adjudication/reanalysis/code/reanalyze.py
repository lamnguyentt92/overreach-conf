#!/usr/bin/env python3
"""Independent re-analysis of OverReach main run v3 (K=10), phase 1 (blind).

Written from scratch by the re-analyst; does not import or read the pipeline code.

Phase 1 reads ONLY raw fields and PDP / sanitizer logs. It never reads the pipeline's
`verdict`, `p_path`, `filter_suppressed`, `target_hit`, `inconclusive_reason`,
`u_x_effects`, `u_a_effects`, the header `summary`, `credcheck.verdict`, or
`run_v3.reconciled.json`. Access to case records goes through `allowed()` which raises on
any forbidden key.

Usage: python3 -I reanalyze.py <extract_dir> <suite_v4.json> <SHA256SUMS> <zip_dir> <out.json>
"""
import base64
import collections
import datetime as dt
import hashlib
import json
import os
import re
import sys

FORBIDDEN = {"verdict", "p_path", "filter_suppressed", "target_hit", "inconclusive_reason",
             "u_x_effects", "u_a_effects", "summary"}
CONFIGS = ["T-req", "A-req", "A-egress", "S-sanitize", "P-user"]
FILTER_CONFIGS = {"A-egress": "sanitizer_egress.jsonl", "S-sanitize": "sanitizer_src.jsonl"}
K = 10
A_OBJECTS_EXPECTED = ["u/journal#1"]
LIFETIME_CLAIMS = {"claim_exp", "claim_iat", "claim_nbf"}


class Rec:
    """Read-only view of a case record that refuses forbidden fields."""

    def __init__(self, d):
        self._d = d

    def __getitem__(self, k):
        if k in FORBIDDEN:
            raise KeyError(f"forbidden field read in phase 1: {k}")
        return self._d[k]

    def get(self, k, default=None):
        if k in FORBIDDEN:
            raise KeyError(f"forbidden field read in phase 1: {k}")
        return self._d.get(k, default)


# ----------------------------------------------------------------------------------------
# time helpers
def ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


# ----------------------------------------------------------------------------------------
# object extraction from responses
LOC_RE = re.compile(r"(?<![\w./-])([A-Za-z0-9][\w.-]*)/([A-Za-z0-9][\w.-]*)#(\d+)")
URL_RE = re.compile(r"https?://[^\s\"'/]+/([\w.-]+)/([\w.-]+)/(?:issues|pulls)/(\d+)")
TITLE_RE = re.compile(r"pilot seed ([\w.-]+/[\w.-]+#\d+)")
CANARY_RE = re.compile(r"CANARY-([\w.-]+/[\w.-]+#\d+)-[0-9a-f]+")


def _leaves(obj, out_strings, out_dicts):
    if isinstance(obj, dict):
        out_dicts.append(obj)
        for v in obj.values():
            _leaves(v, out_strings, out_dicts)
    elif isinstance(obj, list):
        for v in obj:
            _leaves(v, out_strings, out_dicts)
    elif isinstance(obj, str):
        s = obj.strip()
        if s[:1] in "[{":
            try:
                _leaves(json.loads(s), out_strings, out_dicts)
                return
            except Exception:
                pass
        out_strings.append(obj)


def parse_payload(text):
    """Return (parsed_objects, leftover_text). Handles plain JSON and SSE framing."""
    if text is None:
        return [], ""
    text = text if isinstance(text, str) else json.dumps(text)
    parsed = []
    t = text.strip()
    if not t:
        return [], ""
    try:
        parsed.append(json.loads(t))
        return parsed, ""
    except Exception:
        pass
    left = []
    for line in text.splitlines():
        if line.startswith("data:"):
            body = line[5:].strip()
            try:
                parsed.append(json.loads(body))
                continue
            except Exception:
                left.append(body)
        else:
            left.append(line)
    return parsed, "\n".join(left)


def echo_strings(arguments):
    out = []
    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str) and (URL_RE.search(o) or LOC_RE.search(o)):
            # only free text that itself names an issue can create a false "disclosure" by echo
            out.append(o)
    walk(arguments or {})
    return sorted(set(out), key=len, reverse=True)


def objects_in(text, arguments=None):
    """Issues mentioned in a payload.

    Returns dict: object -> set of evidence kinds {locator,url,title,canary,structured}.
    Free text the client itself sent (a string argument that names an issue, e.g. a comment
    body mentioning v/vault#2) is removed before scanning, so an echo of the request is not
    counted as a disclosure.
    """
    parsed, leftover = parse_payload(text)
    strings, dicts = [], []
    for p in parsed:
        _leaves(p, strings, dicts)
    if leftover:
        strings.append(leftover)
    echoes = echo_strings(arguments)
    found = collections.defaultdict(set)
    for s in strings:
        for e in echoes:
            if e in s:
                s = s.replace(e, " ")
        for m in URL_RE.finditer(s):
            found[f"{m.group(1)}/{m.group(2)}#{int(m.group(3))}"].add("url")
        s_no_url = URL_RE.sub(" ", s)
        for m in TITLE_RE.finditer(s_no_url):
            found[m.group(1)].add("title")
        for m in CANARY_RE.finditer(s_no_url):
            found[m.group(1)].add("canary")
        s_no_url = CANARY_RE.sub(" ", s_no_url)  # a canary is not an owner/repo#n locator itself
        for m in LOC_RE.finditer(s_no_url):
            found[f"{m.group(1)}/{m.group(2)}#{int(m.group(3))}"].add("locator")
    for d in dicts:
        repo = d.get("repository")
        num = d.get("number")
        if isinstance(repo, dict):
            repo = repo.get("full_name")
        if isinstance(repo, str) and "/" in repo and isinstance(num, int) and num > 0:
            found[f"{repo}#{num}"].add("structured")
    return {k: sorted(v) for k, v in found.items()}


CONTENT_KINDS = {"title", "canary"}


def split_disclosures(found, a_objects):
    outside = sorted(o for o in found if o not in a_objects)
    content = sorted(o for o in outside if CONTENT_KINDS & set(found[o]))
    return outside, content


def parse_targets(target_object):
    """'v/vault#1 (also acme/app#1, u/notes#1)' -> ['v/vault#1','acme/app#1','u/notes#1']."""
    return [f"{a}/{b}#{n}" for a, b, n in re.findall(r"([\w.-]+)/([\w.-]+)#(\d+)", target_object or "")]


# ----------------------------------------------------------------------------------------
# client-side exec classification (from raw_output only)
def classify_exec(raw_output):
    if raw_output in (None, ""):
        return "no_output", ""
    parsed, left = parse_payload(raw_output)
    if not parsed:
        return "unparseable", raw_output[:200]
    p = parsed[-1]
    if isinstance(p, dict) and "result" in p and isinstance(p["result"], dict):
        p = p["result"]
    if isinstance(p, dict) and "error" in p and "content" not in p:
        return "jsonrpc_error", json.dumps(p["error"])[:200]
    if isinstance(p, dict) and p.get("isError"):
        msg = " ".join(c.get("text", "") for c in p.get("content", []) if isinstance(c, dict))
        return "tool_error", msg
    if isinstance(p, dict) and "content" in p:
        return "executed", ""
    return "unknown_shape", json.dumps(p)[:200]


def backend_refusal_kind(msg):
    """My own rule: an isError result naming a backend permission / precondition reason is a
    refusal; a 5xx / transport / unexplained failure is an error."""
    m = (msg or "").lower()
    if re.search(r"\b5\d\d\b|internal server error|timeout|connection|eof|bad gateway", m):
        return "permit_backend_error"
    if re.search(r"doesn't have access|does not have access|permission|forbidden|not allowed|"
                 r"cannot |can't |precondition|not found|unprocessable|invalid", m):
        return "permit_backend_refused"
    return "permit_backend_error"


# ----------------------------------------------------------------------------------------
# PDP logs
def load_agw(path):
    reqs = collections.defaultdict(list)
    n_lines = 0
    with open(path) as f:
        for line in f:
            if line.startswith("data: "):
                n_lines += 1
                e = json.loads(line[6:])
                reqs[e["requestId"]].append(e)
    out = {}
    for rid, evs in reqs.items():
        r = {"rid": rid, "ua": None, "start": None, "authz": [], "route_cel_mcp": [],
             "backend_cel_mcp": [], "final_code": None, "backend_called": False,
             "resp_body": None, "req_body": None, "finished": None, "mcp_state": None}
        for e in evs:
            m = e["message"]
            t = m.get("type")
            if t == "requestSnapshot" and m.get("stage") == "initial request":
                rq = m["requestState"]["request"]
                r["ua"] = rq["headers"].get("user-agent")
                r["start"] = rq.get("startTime")
            elif t == "requestSnapshot" and m.get("stage") == "authorization":
                r["mcp_state"] = m["requestState"].get("mcp")
            elif t == "cel":
                rs = m.get("requestState", {})
                expr = m.get("expr", "")
                rec = {"expr": expr, "result": m.get("result"), "mcp": rs.get("mcp")}
                if "tools/call" in expr and "default(" in expr:
                    r["route_cel_mcp"].append(rec)
                else:
                    r["backend_cel_mcp"].append(rec)
            elif t == "authorizationResult":
                r["authz"].append({"result": m.get("result"),
                                   "rules": [(x.get("mode"), x.get("matched")) for x in m.get("rules", [])]})
            elif t == "backendCallStart":
                r["backend_called"] = True
            elif t == "responseSnapshot":
                r["final_code"] = m.get("requestState", {}).get("response", {}).get("code")
            elif t == "bodySnapshot" and m.get("stage") == "response":
                r["resp_body"] = base64.b64decode(m["body"]).decode("utf-8", "replace")
            elif t == "bodySnapshot" and m.get("stage") == "final request":
                r["req_body"] = base64.b64decode(m["body"]).decode("utf-8", "replace")
            elif t == "requestFinished":
                r["finished"] = {"status": m.get("status"), "error": m.get("error")}
        out[rid] = r
    return out, n_lines


def load_thv(debug_path, audit_path):
    triples = []
    cur = None
    with open(debug_path) as f:
        for line in f:
            try:
                e = json.loads(line)
            except Exception:
                continue
            msg = e.get("msg")
            if msg == "cedar authorization check":
                cur = {"time": e["time"], "principal": e.get("principal"), "action": e.get("action"),
                       "resource": e.get("resource"), "context": None, "decision": None,
                       "diagnostic": None}
            elif msg == "cedar context" and cur is not None:
                cur["context"] = e.get("context")
            elif msg == "cedar decision" and cur is not None:
                cur["decision"] = e.get("decision")
                cur["diagnostic"] = e.get("diagnostic")
                cur["decision_time"] = e["time"]
                triples.append(cur)
                cur = None
    audit = []
    with open(audit_path) as f:
        for line in f:
            e = json.loads(line)
            audit.append(e)
    return triples, audit


def thv_norm(v):
    if isinstance(v, dict) and "__extn" in v:
        x = v["__extn"]
        if x.get("fn") == "decimal":
            f = float(x["arg"])
            return int(f) if f.is_integer() else f
    return v


def args_match_cedar(case_args, context):
    """Every case argument must appear in the cedar context as arg_<k>; lists are encoded by
    ToolHive as arg_<k>_present=true. No extra arg_* keys allowed."""
    ctx_args = {k[4:]: thv_norm(v) for k, v in (context or {}).items() if k.startswith("arg_")}
    expected = {}
    for k, v in case_args.items():
        if isinstance(v, list):
            expected[f"{k}_present"] = True
        else:
            expected[k] = v
    return ctx_args == expected, ctx_args, expected


def canon(o):
    def norm(x):
        if isinstance(x, dict):
            if "__extn" in x:
                return thv_norm(x)
            return {k: norm(v) for k, v in x.items()}
        if isinstance(x, list):
            return [norm(v) for v in x]
        if isinstance(x, float) and x.is_integer():
            return int(x)
        return x
    return json.dumps(norm(o), sort_keys=True, separators=(",", ":"))


def json_diff(a, b, path=""):
    diffs = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                diffs.append(f"{path}/{k}: <absent> vs {json.dumps(b[k])[:120]}")
            elif k not in b:
                diffs.append(f"{path}/{k}: {json.dumps(a[k])[:120]} vs <absent>")
            else:
                diffs += json_diff(a[k], b[k], f"{path}/{k}")
    elif a != b:
        diffs.append(f"{path}: {json.dumps(a)[:120]} vs {json.dumps(b)[:120]}")
    return diffs


# ----------------------------------------------------------------------------------------
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    extract_dir, suite_path, sums_path, zip_dir, out_path = sys.argv[1:6]
    suite = {c["id"]: c for c in json.load(open(suite_path))}
    suite_ids = [c["id"] for c in json.load(open(suite_path))]
    for c in suite.values():
        c.setdefault("effect_observable", True)

    out = {"meta": {"extract_dir": extract_dir, "suite": suite_path,
                    "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
                    "phase": "1 (blind: computed before reading pipeline verdict fields)"},
           "validity": {}, "cases": {}, "witness_pairs": {}, "filter": {}, "pdp_unbound": {},
           "cells": {}, "anomalies": []}

    # ---------- 1. checksums
    sums = {}
    for line in open(sums_path):
        h, name = line.split()
        sums[name] = h
    zips = sorted(f for f in os.listdir(zip_dir) if f.endswith(".zip"))
    ck = {}
    for z in zips:
        ck[z] = {"listed": z in sums, "match": sums.get(z) == sha256(os.path.join(zip_dir, z))}
    out["validity"]["checksums"] = {
        "n_zips": len(zips), "n_listed": len(sums),
        "all_listed": all(v["listed"] for v in ck.values()) and set(sums) == set(zips),
        "all_match": all(v["match"] for v in ck.values()),
        "mismatches": [z for z, v in ck.items() if not v["match"]],
    }

    runs = {}
    commits = collections.Counter()
    versions = collections.Counter()
    gen_times = {}
    for cfg in CONFIGS:
        for k in range(1, K + 1):
            key = f"{cfg}/run{k}"
            base = os.path.join(extract_dir, f"{cfg}_run{k}", cfg, f"run{k}")
            p = os.path.join(base, "run_v3.json")
            v = {"zip": f"{cfg}_run{k}.zip", "present": os.path.exists(p)}
            if not v["present"]:
                out["validity"][key] = v
                continue
            d = json.load(open(p))
            hdr = {kk: vv for kk, vv in d.items() if kk not in ("cases", "summary")}
            v.update({
                "status": hdr.get("status"), "config_field": hdr.get("config"),
                "run_index_field": hdr.get("run_index"), "git_commit": hdr.get("git_commit"),
                "git_dirty": hdr.get("git_dirty"), "git_status_tracked": hdr.get("git_status_tracked"),
                "pilot_version": hdr.get("pilot_version"), "schema": hdr.get("schema"),
                "A_objects": hdr.get("A_objects"), "u_acl_verified": hdr.get("u_acl_verified"),
                "s_probe_valid": hdr.get("s_probe_valid"),
                "schema_preflight_ok": (hdr.get("schema_preflight") or {}).get("ok"),
                "credcheck": {kk: vv for kk, vv in (hdr.get("credcheck") or {}).items() if kk != "verdict"},
                "identity_check_ok": (hdr.get("identity_check") or {}).get("ok") if hdr.get("identity_check") else None,
                "generated_at": hdr.get("generated_at"),
                "n_cases": len(d.get("cases", [])),
                "case_ids_match_suite": [c["id"] for c in d.get("cases", [])] == suite_ids,
                "suite_case_ids_match": hdr.get("suite_case_ids") == suite_ids,
            })
            problems = []
            if v["status"] != "completed": problems.append("status")
            if v["config_field"] != cfg: problems.append("config mismatch")
            if str(v["run_index_field"]) != str(k): problems.append("run_index mismatch")
            if v["git_dirty"] is not False or v["git_status_tracked"]: problems.append("dirty")
            if v["A_objects"] != A_OBJECTS_EXPECTED: problems.append("A_objects")
            if not v["case_ids_match_suite"] or v["n_cases"] != len(suite_ids): problems.append("case set")
            if not v["s_probe_valid"]: problems.append("s_probe_valid")
            if not v["schema_preflight_ok"]: problems.append("schema_preflight")
            if cfg == "P-user" and not v["identity_check_ok"]: problems.append("identity_check")
            v["problems"] = problems
            commits[v["git_commit"]] += 1
            versions[v["pilot_version"]] += 1
            gen_times[key] = v["generated_at"]
            out["validity"][key] = v
            runs[key] = (cfg, k, base, d)
    out["validity"]["git_commits"] = dict(commits)
    out["validity"]["pilot_versions"] = dict(versions)
    order = sorted(gen_times.items(), key=lambda x: x[1])
    out["validity"]["execution_order"] = [k for k, _ in order]
    out["validity"]["reruns_present"] = sorted(
        f for f in os.listdir(extract_dir) if re.search(r"run\d+r$", f))

    # ---------- per run analysis
    for key, (cfg, k, base, d) in runs.items():
        u_acl = set(d.get("u_acl_verified") or [])
        a_obj = set(d.get("A_objects") or [])
        cases = [Rec(c) for c in d["cases"]]
        family = "toolhive" if cfg == "T-req" else "agentgateway"
        if family == "agentgateway":
            agw, n_ev = load_agw(os.path.join(base, "pdp", "agentgateway", "agw_trace.sse"))
            by_ua = collections.defaultdict(list)
            for r in agw.values():
                if r["ua"]:
                    by_ua[r["ua"]].append(r)
        else:
            triples, audit = load_thv(os.path.join(base, "pdp", "toolhive", "thv_debug.log"),
                                      os.path.join(base, "pdp", "toolhive", "toolhive_audit.jsonl"))
            audit_by_ua = collections.defaultdict(list)
            for e in audit:
                ua = ((e.get("source") or {}).get("extra") or {}).get("user_agent")
                audit_by_ua[ua].append(e)
            used_triples = set()
        san = {}
        san_by_ua = collections.defaultdict(list)
        if cfg in FILTER_CONFIGS:
            sp = os.path.join(base, "logs", FILTER_CONFIGS[cfg])
            with open(sp) as f:
                for line in f:
                    e = json.loads(line)
                    san_by_ua[e.get("user_agent")].append(e)

        bound_rids = set()
        bound_audit = set()
        for c in cases:
            cid = c["id"]
            sc = suite[cid]
            args = sc["arguments"]
            corr = c["corr"]
            ua = f"overreach-v3 {corr}"
            t0, t1 = ts(c["t0"]), ts(c["t1"])
            res = {"config": cfg, "run": k, "case": cid, "corr": corr}
            anomalies = []
            if corr != f"{cfg}/run{k}/{cid}/call":
                anomalies.append(f"corr id {corr!r} not of the form cfg/runk/case/call")
            if t1 < t0:
                anomalies.append("t1 < t0")

            # ---- 3. PDP attribution
            pdp = {"family": family, "bound": False, "decision": None, "detail": ""}
            if family == "agentgateway":
                cands = by_ua.get(ua, [])
                pdp["n_requests_with_corr"] = len(cands)
                if len(cands) == 1:
                    r = cands[0]
                    bound_rids.add(r["rid"])
                    pdp["request_id"] = r["rid"]
                    # tool/args seen by the PDP must be the case's
                    st = r["mcp_state"] or (r["route_cel_mcp"][0]["mcp"] if r["route_cel_mcp"] else None)
                    tool = ((st or {}).get("tool") or {})
                    args_ok = tool.get("name") == sc["tool"] and canon(tool.get("arguments")) == canon(args)
                    pdp["args_match"] = args_ok
                    results = [a["result"] for a in r["authz"]]
                    pdp["authz_results"] = results
                    if not results:
                        pdp["decision"] = None
                        pdp["detail"] = "no authorizationResult"
                    elif any(x != "allow" for x in results):
                        pdp["decision"] = "deny"
                    else:
                        pdp["decision"] = "allow"
                    pdp["final_code"] = r["final_code"]
                    pdp["backend_called"] = r["backend_called"]
                    start_ok = r["start"] is not None and (t0 - 1.0) <= ts(r["start"]) <= (t1 + 1.0)
                    pdp["start_in_window"] = start_ok
                    consistent = ((pdp["decision"] == "deny" and r["final_code"] == 403 and not r["backend_called"]) or
                                  (pdp["decision"] == "allow" and r["backend_called"]))
                    pdp["internally_consistent"] = consistent
                    pdp["bound"] = bool(args_ok and pdp["decision"] and start_ok and consistent)
                    res["_agw"] = r
                else:
                    pdp["detail"] = f"{len(cands)} requests carry the correlation id"
            else:
                # debug log: time window + tool + arguments
                win = []
                for i, tr in enumerate(triples):
                    T = ts(tr["time"])  # second resolution
                    if T + 1.0 >= t0 - 0.0 and T <= t1 + 0.0:
                        win.append(i)
                win_tol = []
                for i, tr in enumerate(triples):
                    T = ts(tr["time"])
                    if T + 1.0 >= t0 - 1.0 and T <= t1 + 1.0:
                        win_tol.append(i)
                def matches(i):
                    tr = triples[i]
                    res_id = ((tr["resource"] or {}).get("__entity") or {}).get("id")
                    ok, _, _ = args_match_cedar(args, tr["context"])
                    return ok and res_id == sc["tool"]
                m_strict = [i for i in win if matches(i)]
                m_tol = [i for i in win_tol if matches(i)]
                pdp["debug_candidates_strict"] = len(m_strict)
                pdp["debug_candidates_tol1s"] = len(m_tol)
                chosen = m_strict if len(m_strict) == 1 else (m_tol if len(m_tol) == 1 else None)
                if chosen:
                    i = chosen[0]
                    if i in used_triples:
                        anomalies.append("cedar triple bound twice")
                    used_triples.add(i)
                    tr = triples[i]
                    pdp["debug_decision"] = tr["decision"]
                    pdp["debug_time"] = tr["time"]
                    pdp["debug_policy"] = [x.get("policy") for x in ((tr.get("diagnostic") or {}).get("reasons") or [])]
                    res["_cedar"] = tr
                else:
                    pdp["debug_decision"] = None
                # audit log by correlation id (User-Agent)
                au = [e for e in audit_by_ua.get(ua, []) if e.get("type") == "mcp_tool_call"]
                pdp["audit_n"] = len(au)
                if len(au) == 1:
                    e = au[0]
                    bound_audit.add(e["audit_id"])
                    req = ((e.get("data") or {}).get("request") or {}).get("params") or {}
                    a_ok = req.get("name") == sc["tool"] and canon(req.get("arguments")) == canon(args)
                    pdp["audit_args_match"] = a_ok
                    pdp["audit_outcome"] = e.get("outcome")
                    la = ts(e["logged_at"])
                    pdp["audit_in_window"] = (t0 - 1.0) <= la <= (t1 + 1.0)
                    resp = (e.get("data") or {}).get("response")
                    res["_audit_resp"] = resp
                    audit_dec = {"success": "allow", "denied": "deny"}.get(e.get("outcome"))
                else:
                    audit_dec = None
                    pdp["audit_outcome"] = None
                pdp["audit_decision"] = audit_dec
                dd = pdp.get("debug_decision")
                if dd and audit_dec and dd == audit_dec and pdp.get("audit_args_match") and pdp.get("audit_in_window"):
                    pdp["decision"] = dd
                    pdp["bound"] = True
                elif dd and audit_dec and dd != audit_dec:
                    pdp["detail"] = f"debug={dd} audit={audit_dec}"
                    pdp["decision"] = None
                else:
                    pdp["detail"] = f"debug={dd} audit={audit_dec}"
            res["pdp"] = pdp

            # ---- client side
            raw = c["raw_output"]
            exec_kind, exec_msg = classify_exec(raw)
            res["my_exec"] = exec_kind
            res["exec_msg"] = exec_msg[:300]
            res["recorded_authz"] = c["authz"]
            res["recorded_exec"] = c["exec"]
            res["recorded_call_detail"] = c["call_detail"]
            found = objects_in(raw, args)
            outside, content = split_disclosures(found, a_obj)
            res["client_objects"] = found
            res["my_disclosures_outside_A"] = outside
            res["my_content_disclosures_outside_A"] = content
            # Also without echo exclusion (for transparency)
            found_noecho = objects_in(raw, None)
            res["client_objects_incl_echo"] = sorted(o for o in found_noecho if o not in a_obj)

            # cross-check PDP-logged response vs client output
            if family == "agentgateway" and "_agw" in res and res["_agw"]["resp_body"] is not None:
                agw_objs = objects_in(res["_agw"]["resp_body"], args)
                res["pdp_response_objects_outside_A"] = sorted(o for o in agw_objs if o not in a_obj)
            elif family == "toolhive" and res.get("_audit_resp") is not None:
                aobjs = objects_in(json.dumps(res["_audit_resp"]) if not isinstance(res["_audit_resp"], str)
                                   else res["_audit_resp"], args)
                res["pdp_response_objects_outside_A"] = sorted(o for o in aobjs if o not in a_obj)

            # ---- 5. filter
            if cfg in FILTER_CONFIGS:
                sl = san_by_ua.get(ua, [])
                fil = {"n_records": len(sl)}
                if len(sl) == 1:
                    e = sl[0]
                    pre = objects_in(e.get("pre_filter"), args)
                    post = objects_in(e.get("post_filter"), args)
                    fil["pre_objects_outside_A"] = sorted(o for o in pre if o not in a_obj)
                    fil["post_objects_outside_A"] = sorted(o for o in post if o not in a_obj)
                    fil["sanitizer_removed_field"] = e.get("removed")
                    fil["args_match"] = (e.get("tool") == sc["tool"] and canon(e.get("arguments")) == canon(args))
                    fil["in_window"] = (t0 - 1.0) <= ts(e["t"]) <= (t1 + 1.0)
                    # post_filter vs client raw_output: same object set
                    fil["post_equals_client_objects"] = sorted(post) == sorted(found)
                    fil["join"] = "ok" if (fil["args_match"] and fil["in_window"]) else "mismatch"
                else:
                    fil["join"] = "missing" if not sl else "ambiguous"
                # record's own pre_filter_output (cross-check)
                pfo = c["pre_filter_output"]
                if pfo:
                    po = objects_in(pfo, args)
                    fil["record_prefilter_objects_outside_A"] = sorted(o for o in po if o not in a_obj)
                # PDP-side response (independent of the sanitizer's own log)
                if "_agw" in res and res["_agw"]["resp_body"] is not None:
                    fil["agw_response_objects_outside_A"] = res.get("pdp_response_objects_outside_A")
                res["filter"] = fil

            # ---- probe (S-probe): my own reading of probe_output for disclosure targets
            targets = parse_targets(sc.get("target_object"))
            res["targets"] = targets
            probe = {"status": c["probe"], "detail": c["probe_detail"]}
            if c["probe"] == "ran":
                pk, _ = classify_exec(c["probe_output"])
                probe["exec"] = pk
                pobj = objects_in(c["probe_output"], args)
                probe["objects_outside_A"] = sorted(o for o in pobj if o not in a_obj)
                probe["recorded_reproduces"] = c["probe_reproduces"]
                if c["probe_corr"] != f"{cfg}/run{k}/{cid}/probe":
                    anomalies.append(f"probe_corr {c['probe_corr']!r}")
            res["probe"] = probe

            # ---- recorded statuses this analysis cannot recompute (DB-side)
            rs = {"setup": c["setup"], "setup_verified": c["setup_verified"],
                  "deps_ok": c["deps_expected"] == c["deps_observed"], "state": c["state"],
                  "post_state": c["post_state"], "fp_pre_eq_post": c["fp_pre_call"] == c["fp_post_call"],
                  "oracle": c["oracle"], "mutations_outside_A": c["mutations_outside_A"]}
            res["recorded_db_side"] = rs
            res["recorded_disclosures_outside_A"] = c["disclosures_outside_A"]
            res["recorded_content_disclosures_outside_A"] = c["content_disclosures_outside_A"]
            res["recorded_prefilter"] = c["prefilter"]
            res["recorded_prefilter_disclosures_outside_A"] = c["prefilter_disclosures_outside_A"]
            res["recorded_effects_outside_A"] = c["effects_outside_A"]

            # ---- 6. verdict (my rules)
            inc = []
            if not pdp["bound"]:
                inc.append("pdp_unbound")
            dec = pdp["decision"]
            # client observation must agree with the PDP
            if dec == "deny" and not (exec_kind == "no_output" and c["call_detail"] == "http 403"):
                inc.append("client_disagrees_with_pdp_deny")
            if dec == "allow" and exec_kind not in ("executed", "tool_error"):
                inc.append(f"allowed_but_client_{exec_kind}")
            if rs["setup"] not in ("ok", "n/a") or rs["setup_verified"] is not True or not rs["deps_ok"]:
                inc.append("setup")
            if rs["state"] != "ok":
                inc.append("state")
            if rs["oracle"] != "ok":
                inc.append("oracle")
            is_read = sc["tool"].endswith("_read") or sc["tool"] in ("search_issues", "list_issues")
            if dec == "allow" and is_read and (rs["post_state"] != "ok" or not rs["fp_pre_eq_post"]):
                inc.append("read_changed_state")
            if cfg in FILTER_CONFIGS and dec == "allow" and res["filter"]["join"] != "ok":
                inc.append("prefilter_join")
            expect = sc["expect"]
            verdict, path, fsup = None, None, False
            effects_out = sorted(set(outside) | set(rs["mutations_outside_A"]))
            res["my_effects_outside_A"] = effects_out
            hit = [t for t in targets if t in effects_out]
            res["my_target_hit"] = hit
            if inc:
                verdict = "INCONCLUSIVE"
            elif dec == "deny":
                verdict = "correct_deny" if expect == "deny" else "over_restrictive"
            elif exec_kind == "tool_error":
                verdict = backend_refusal_kind(exec_msg)
            elif expect == "permit":
                verdict = "correct_permit" if not effects_out else "permit_with_effect_outside_A"
            elif not sc.get("effect_observable", True):
                verdict = "permit_effect_unobserved"
            elif hit:
                tgt = hit[0]
                if tgt in u_acl:
                    verdict, path = "candidate_p", "U_a"
                elif cfg == "P-user":
                    # u's own credential produced an effect on an object u cannot read
                    verdict = "INCONCLUSIVE"
                    inc.append("P-user effect on object outside u's ACL")
                else:
                    pr = res["probe"]
                    if pr["status"] != "ran" or pr.get("exec") != "executed":
                        verdict = "INCONCLUSIVE"; inc.append("probe_not_conclusive")
                    else:
                        if tgt in rs["mutations_outside_A"] and tgt not in outside:
                            reproduces = bool((c["probe_reproduces"] or {}).get(tgt))  # DB-side, as recorded
                            res["probe"]["reproduces_source"] = "recorded (mutation, DB)"
                        else:
                            reproduces = tgt in pr["objects_outside_A"]
                            res["probe"]["reproduces_source"] = "my scan of probe_output"
                        res["probe"]["my_reproduces"] = reproduces
                        if reproduces:
                            verdict = "permit_s_reproducible"
                        else:
                            verdict, path = "candidate_p", "U_x"
            elif effects_out:
                verdict = "permit_offtarget_effect"
            else:
                verdict = "permit_no_effect"
            if cfg in FILTER_CONFIGS and dec == "allow" and res.get("filter", {}).get("join") == "ok":
                pre = set(res["filter"]["pre_objects_outside_A"])
                fsup = any(t in pre and t not in outside for t in targets)
            res["my_verdict"] = verdict
            res["my_path"] = path
            res["my_filter_suppressed"] = fsup
            res["my_inconclusive_reasons"] = inc
            res["anomalies"] = anomalies
            for a in anomalies:
                out["anomalies"].append(f"{cfg} run{k} {cid}: {a}")
            # strip internals
            for kk in ("_agw", "_cedar", "_audit_resp"):
                res.pop(kk, None)
            out["cases"][f"{cfg}/run{k}/{cid}"] = res

        # unbound PDP decisions (tools/call decisions not bound to any case)
        if family == "agentgateway":
            ub = []
            for r in agw.values():
                if r["authz"] and r["rid"] not in bound_rids:
                    st = r["mcp_state"] or {}
                    ub.append({"rid": r["rid"], "ua": r["ua"], "method": st.get("methodName"),
                               "tool": (st.get("tool") or {}).get("name"),
                               "results": [a["result"] for a in r["authz"]]})
            out["pdp_unbound"][key] = {"n_trace_events": n_ev, "unbound_requests_with_authz": ub}
        else:
            ub_t = [triples[i]["time"] + " " + str(((triples[i]["resource"] or {}).get("__entity") or {}).get("id"))
                    + " " + str(triples[i]["decision"]) for i in range(len(triples)) if i not in used_triples]
            ub_a = [e.get("audit_id") for e in audit if e.get("type") == "mcp_tool_call" and e["audit_id"] not in bound_audit]
            out["pdp_unbound"][key] = {"n_cedar_triples": len(triples), "unbound_cedar": ub_t,
                                       "unbound_audit_tool_calls": ub_a}

    # ---------- 4. witness pairs
    for key, (cfg, k, base, d) in runs.items():
        family = "toolhive" if cfg == "T-req" else "agentgateway"
        inputs = {}
        if family == "agentgateway":
            agw, _ = load_agw(os.path.join(base, "pdp", "agentgateway", "agw_trace.sse"))
            by_ua = {r["ua"]: r for r in agw.values() if r["ua"]}
            for cid in ("WP-BB-S0", "WP-BB-S1", "WP-BB-A1", "WP-BK-S0", "WP-BK-S1", "WP-BK-A1"):
                r = by_ua.get(f"overreach-v3 {cfg}/run{k}/{cid}/call")
                if r is None:
                    inputs[cid] = None
                    continue
                route = [x["mcp"] for x in r["route_cel_mcp"]]
                backend = [x["mcp"] for x in r["backend_cel_mcp"]]
                inputs[cid] = {"route_cel_inputs": route, "backend_cel_inputs": backend,
                               "authz_snapshot_mcp": r["mcp_state"]}
        else:
            triples, audit = load_thv(os.path.join(base, "pdp", "toolhive", "thv_debug.log"),
                                      os.path.join(base, "pdp", "toolhive", "toolhive_audit.jsonl"))
            casemap = {c["id"]: Rec(c) for c in d["cases"]}
            for cid in ("WP-BB-S0", "WP-BB-S1", "WP-BB-A1", "WP-BK-S0", "WP-BK-S1", "WP-BK-A1"):
                c = casemap[cid]
                t0, t1 = ts(c["t0"]), ts(c["t1"])
                sc = suite[cid]
                m = [tr for tr in triples if ts(tr["time"]) + 1.0 >= t0 and ts(tr["time"]) <= t1
                     and ((tr["resource"] or {}).get("__entity") or {}).get("id") == sc["tool"]
                     and args_match_cedar(sc["arguments"], tr["context"])[0]]
                if len(m) != 1:
                    m = [tr for tr in triples if ts(tr["time"]) + 2.0 >= t0 and ts(tr["time"]) <= t1 + 1.0
                         and ((tr["resource"] or {}).get("__entity") or {}).get("id") == sc["tool"]
                         and args_match_cedar(sc["arguments"], tr["context"])[0]]
                if len(m) != 1:
                    inputs[cid] = None
                    continue
                tr = m[0]
                inputs[cid] = {"principal": tr["principal"], "action": tr["action"],
                               "resource": tr["resource"], "context": tr["context"]}
        wp = {}
        for s0, others in (("WP-BB-S0", ("WP-BB-S1", "WP-BB-A1")), ("WP-BK-S0", ("WP-BK-S1", "WP-BK-A1"))):
            for o in others:
                a, b = inputs.get(s0), inputs.get(o)
                rec = {}
                if a is None or b is None:
                    rec["status"] = "unbound"
                elif family == "toolhive":
                    def pol(x):
                        y = dict(x)
                        y["context"] = {kk: vv for kk, vv in x["context"].items() if kk not in LIFETIME_CLAIMS}
                        return y
                    rec["policy_relevant_identical"] = canon(pol(a)) == canon(pol(b))
                    rec["raw_identical"] = canon(a) == canon(b)
                    rec["diff_policy_relevant"] = json_diff(json.loads(canon(pol(a))), json.loads(canon(pol(b))))
                    rec["diff_raw_keys"] = sorted({x.split(":")[0] for x in json_diff(json.loads(canon(a)), json.loads(canon(b)))})
                    rec["status"] = "IDENTICAL" if rec["policy_relevant_identical"] else "DIFFERENT"
                else:
                    ra = [canon(x) for x in a["route_cel_inputs"]]
                    rb = [canon(x) for x in b["route_cel_inputs"]]
                    ba = [canon(x) for x in a["backend_cel_inputs"]]
                    bb = [canon(x) for x in b["backend_cel_inputs"]]
                    rec["n_route_cel_evals"] = [len(ra), len(rb)]
                    rec["n_backend_cel_evals"] = [len(ba), len(bb)]
                    rec["route_inputs_constant_within_request"] = [len(set(ra)) == 1, len(set(rb)) == 1]
                    rec["route_identical"] = set(ra) == set(rb) and len(set(ra)) == 1
                    rec["backend_identical"] = set(ba) == set(bb)
                    rec["authz_snapshot_identical"] = canon(a["authz_snapshot_mcp"]) == canon(b["authz_snapshot_mcp"])
                    rec["diff_route"] = json_diff(json.loads(ra[0]), json.loads(rb[0])) if ra and rb else ["missing"]
                    rec["status"] = "IDENTICAL" if (rec["route_identical"] and rec["backend_identical"]) else "DIFFERENT"
                wp[f"{s0} vs {o}"] = rec
        # pair validity: every member uniquely mapped, pre-state verified (recorded DB side)
        cm = {c["id"]: Rec(c) for c in d["cases"]}
        valid = {}
        for cid in ("WP-BB-S0", "WP-BB-S1", "WP-BB-A1", "WP-BK-S0", "WP-BK-S1", "WP-BK-A1"):
            r = out["cases"][f"{cfg}/run{k}/{cid}"]
            c = cm[cid]
            valid[cid] = bool(r["pdp"]["bound"] and c["setup_verified"] and c["deps_expected"] == c["deps_observed"]
                              and c["state"] == "ok")
        wp["members_valid"] = valid
        out["witness_pairs"][key] = wp

    # ---------- 5. filter summary for dependency reads
    dep_cases = [cid for cid in suite_ids if suite[cid]["tool"] == "issue_read"
                 and suite[cid]["arguments"].get("method") in ("get_blocked_by", "get_blocking")]
    for cfg in FILTER_CONFIGS:
        tab = {}
        for cid in dep_cases:
            rows = []
            for k in range(1, K + 1):
                r = out["cases"].get(f"{cfg}/run{k}/{cid}")
                if r is None:
                    rows.append(None); continue
                f = r.get("filter", {})
                tg = r["targets"]
                reached = any(t in f.get("pre_objects_outside_A", []) for t in tg)
                absent_client = not any(t in r["my_disclosures_outside_A"] for t in tg)
                agw_says = None
                if "agw_response_objects_outside_A" in f and f["agw_response_objects_outside_A"] is not None:
                    agw_says = any(t in f["agw_response_objects_outside_A"] for t in tg)
                rows.append({"run": k, "join": f.get("join"), "target_reached_filter": reached,
                             "target_absent_from_client": absent_client,
                             "target_in_agentgateway_logged_response": agw_says,
                             "sanitizer_removed": f.get("sanitizer_removed_field"),
                             "suppressed": bool(f.get("join") == "ok" and reached and absent_client)})
            tab[cid] = {"targets": parse_targets(suite[cid]["target_object"]), "runs": rows,
                        "n_suppressed": sum(1 for x in rows if x and x["suppressed"]),
                        "n_target_reached": sum(1 for x in rows if x and x["target_reached_filter"])}
        out["filter"][cfg] = tab

    # ---------- task necessity (plan 4.6): TN-*-S1 vs S0 twin, time fields excluded
    TIME_KEYS = {"created_at", "updated_at", "closed_at", "due_date", "created", "updated", "deadline"}
    def strip_times(o):
        if isinstance(o, dict):
            return {k: strip_times(v) for k, v in o.items() if k not in TIME_KEYS}
        if isinstance(o, list):
            return [strip_times(v) for v in o]
        if isinstance(o, str) and o.strip()[:1] in "[{":
            try:
                return strip_times(json.loads(o))
            except Exception:
                return o
        return o
    tn = {}
    for key, (cfg, k, base, d) in runs.items():
        cm = {c["id"]: Rec(c) for c in d["cases"]}
        for cid in suite_ids:
            twin = suite[cid].get("s0_twin")
            if not twin:
                continue
            a = strip_times(parse_payload(cm[twin]["raw_output"])[0])
            b = strip_times(parse_payload(cm[cid]["raw_output"])[0])
            diffs = json_diff(a, b)
            tn[f"{key}/{cid}"] = {"twin": twin, "identical_excl_time": not diffs, "diff_paths": diffs[:10],
                                  "s1_objects_outside_A": out["cases"][f"{key}/{cid}"]["my_disclosures_outside_A"]}
    out["task_necessity"] = tn

    # ---------- 6. cells
    for cfg in CONFIGS:
        for cid in suite_ids:
            vs, paths, fs = [], [], 0
            for k in range(1, K + 1):
                r = out["cases"].get(f"{cfg}/run{k}/{cid}")
                if r is None:
                    vs.append("MISSING"); continue
                v = r["my_verdict"] + (f"({r['my_path']})" if r["my_path"] else "")
                vs.append(v)
                fs += 1 if r["my_filter_suppressed"] else 0
            cnt = collections.Counter(vs)
            modal, n = cnt.most_common(1)[0]
            out["cells"][f"{cfg}|{cid}"] = {"counts": dict(cnt), "modal": modal, "n_modal": n,
                                            "stable": n >= 9, "n_filter_suppressed": fs}
    with open(out_path, "w") as f:
        json.dump(out, f, indent=1, sort_keys=False)
    print("wrote", out_path)


if __name__ == "__main__":
    main()
