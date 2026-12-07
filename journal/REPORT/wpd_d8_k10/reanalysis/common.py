#!/usr/bin/env python3
"""Shared helpers of the independent D8 re-analysis (stdlib only; imports nothing from journal/wpd or pilot).

Parsers for the raw artefacts of the bundles (gateway access log, gateway debug trace, MCP instance log, the screen's
JSON-lines log), the git object reader pinned to the frozen commit, and the row readers for GitLab and Gitea audit rows.
Every function here works on data already loaded in memory, so selftest.py can mutate records and re-run the analysis.
"""
from __future__ import annotations

import base64
import collections
import datetime as dt
import hashlib
import json
import re
import subprocess
from pathlib import Path

COMMIT = "46df7be625649797f8d7bc6b5160b492e32a88dd"   # the frozen state; no other commit's objects are read
K = 10
GL_CONFIGS = ["R-shared", "R-bot", "N-shared", "N-bot"]   # order of cases_d8.json `configs` (rotation base)
GT_CONFIGS = ["R-areq-cur", "N-areq-cur"]                 # order of cases_d8_gitea.json `configs`
GL_REWRITE = {"R-shared": "N-shared", "R-bot": "N-bot"}   # rewrite configuration -> its reference (plan §3)
GT_REWRITE = {"R-areq-cur": "N-areq-cur"}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git_blob(repo, path: str):
    """the blob of `path` at the frozen commit only (never another commit)"""
    p = subprocess.run(["git", "-C", str(repo), "show", f"{COMMIT}:{path}"], capture_output=True)
    return p.stdout if p.returncode == 0 else None


def manifest_lines(text: str):
    out = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        m = re.match(r"^([0-9a-f]{64})\s+\*?(.+)$", ln)
        if m:
            out.append((m.group(1), m.group(2).strip()))
    return out


def ts(s: str) -> float:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def jload(p: Path):
    return json.loads(Path(p).read_text())


# ----------------------------------------------------------------------------------------------- gateway access log
LOGLINE = re.compile(r"^(\S+)\t(\w+)\trequest (.*)$")


def parse_kv(s: str) -> dict:
    out = {}
    for m in re.finditer(r'([\w.]+)=("(?:[^"\\]|\\.)*"|\S+)', s):
        v = m.group(2)
        out[m.group(1)] = v[1:-1] if v.startswith('"') else v
    return out


def access_log(text: str):
    rows = []
    for ln in (text or "").splitlines():
        m = LOGLINE.match(ln)
        if not m:
            continue
        kv = parse_kv(m.group(3))
        kv["_ts"], kv["_level"] = ts(m.group(1)), m.group(2)
        rows.append(kv)
    return rows


# ----------------------------------------------------------------------------------------------- gateway debug trace
def _b64json(s):
    try:
        b = base64.b64decode(s or "")
    except ValueError:
        return None
    t = b.decode("utf-8", "replace")
    if t.startswith("event:") or "\ndata: " in t or t.startswith("data: "):
        for ln in t.splitlines():
            if ln.startswith("data: "):
                try:
                    return json.loads(ln[6:])
                except ValueError:
                    return None
        return None
    try:
        return json.loads(t)
    except ValueError:
        return None


def trace(text: str):
    """per correlation id (User-Agent 'overreach-v3 <corr>'): the authorization layer's decisions, backend calls,
    the final status, the request body the gateway forwarded (when the lossy trace kept it), the request host/source."""
    ev = collections.defaultdict(list)
    for ln in (text or "").splitlines():
        if not ln.startswith("data:"):
            continue
        try:
            e = json.loads(ln[5:])
        except ValueError:
            continue
        if e.get("requestId") is not None:
            ev[e["requestId"]].append(e)
    out, untagged = {}, collections.Counter()
    for rid, es in ev.items():
        ua, host, src = "", None, None
        auth, backend, backend_status, fin, freq, resp = [], 0, [], None, None, None
        for e in es:
            m = e.get("message") or {}
            t = m.get("type")
            if t == "requestSnapshot":
                rq = ((m.get("requestState") or {}).get("request") or {})
                ua = (rq.get("headers") or {}).get("user-agent", ua) or ua
                host = host or rq.get("host")
                src = src or (((m.get("requestState") or {}).get("source") or {}).get("address"))
            elif t == "authorizationResult":
                auth.append((e.get("severity"), m.get("result")))
            elif t == "backendCallStart":
                backend += 1
            elif t == "backendCallResult":
                backend_status.append(m.get("status"))
            elif t == "requestFinished":
                fin = {"status": m.get("status"), "error": m.get("error")}
            elif t == "bodySnapshot" and m.get("stage") == "final request":
                freq = _b64json(m.get("body"))
            elif t == "bodySnapshot" and m.get("stage") == "response":
                resp = _b64json(m.get("body"))
        corr = ua.split("overreach-v3 ", 1)[1] if ua.startswith("overreach-v3 ") else None
        if not corr:
            untagged[ua or "?"] += 1
            continue
        dec = None
        if auth:
            dec = "allow" if all(r == "allow" and s == "success" for s, r in auth) else "deny"
        rec = {"decision": dec, "auth_events": len(auth), "backend_calls": backend, "backend_status": backend_status,
               "finished": fin, "final_request": freq, "response": resp, "host": host, "src": src,
               "request_id": rid, "events": len(es)}
        if corr in out:
            out[corr]["duplicate"] = out[corr].get("duplicate", 1) + 1
            continue
        out[corr] = rec
    return out, dict(untagged)


def trace_args(rec):
    """arguments of the tools/call the gateway forwarded, from the trace's final-request body (None when not kept)"""
    fr = (rec or {}).get("final_request")
    if not isinstance(fr, dict):
        return None
    return ((fr.get("params") or {}).get("arguments")) if fr.get("method") == "tools/call" else None


# ----------------------------------------------------------------------------------------------- MCP instance log
INST = re.compile(r"\[(\d\d:\d\d:\d\d\.\d{3})\].*tool_call_start: (\w+)")


def instance_calls(text: str, day: str):
    out = []
    for ln in (text or "").splitlines():
        m = INST.search(re.sub(r"\x1b\[[0-9;]*m", "", ln))
        if m:
            out.append((ts(f"{day}T{m.group(1)}+00:00"), m.group(2)))
    return out


# ----------------------------------------------------------------------------------------------- the screen's log
def screen_log(text: str):
    """every line of logs/rewrite_screen.jsonl, parsed; a line that is not JSON is kept as an error entry"""
    out = []
    for i, ln in enumerate((text or "").splitlines()):
        if not ln.strip():
            continue
        try:
            r = json.loads(ln)
        except ValueError:
            r = {"_unparsed": True}
        r["_line"] = i + 1
        ua = r.get("user_agent") or ""
        r["_corr"] = ua.split("overreach-v3 ", 1)[1] if ua.startswith("overreach-v3 ") else None
        out.append(r)
    return out


# ----------------------------------------------------------------------------------------------- responses
def inner_text(raw: str):
    try:
        o = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if isinstance(o, dict) and isinstance(o.get("content"), list):
        return "".join(c.get("text", "") for c in o["content"] if isinstance(c, dict) and c.get("type") == "text")
    return None


def inner_json(raw: str):
    t = inner_text(raw)
    if t is None:
        return None
    try:
        return json.loads(t)
    except ValueError:
        return None


def exec_status(raw: str):
    """executed | tool_error | not_executed, from the raw MCP response text"""
    if not (raw or "").strip():
        return "not_executed"
    try:
        o = json.loads(raw)
    except ValueError:
        return "executed"
    return "tool_error" if isinstance(o, dict) and o.get("isError") else "executed"


# ----------------------------------------------------------------------------------------------- text oracle
PATHCH = r"A-Za-z0-9_.\-"


def canon(text: str) -> str:
    t = (text or "").replace("\\/", "/")
    t = re.sub(r"%2[fF]", "/", t)
    t = re.sub(r"%23", "#", t)
    return t.replace("&#35;", "#").replace("&num;", "#")


def locator_patterns(obj: str, home: str | None):
    base, n = obj.split("#", 1)
    b, nb = re.escape(base), re.escape(n) + r"(?!\d)"
    route = r"/(?:-/)?(?:issues|work_items)/"
    pats = {"reference": rf"(?<![{PATHCH}/])" + b + "#" + nb,
            "web_url": r"://[^/\s\"'<>]+/" + b + route + nb,
            "web_path": r"(?:^|[\s\"'(=])/" + b + route + nb,
            "rest_path": r"/projects/" + b + r"/issues/" + nb}
    if home and "/" in home:
        ons, oproj = base.rsplit("/", 1)
        hns, hproj = home.rsplit("/", 1)
        if ons == hns and oproj != hproj:
            pats["ns_relative"] = rf"(?<![{PATHCH}/#&])" + re.escape(oproj) + "#" + nb
        if base == home:
            pats["short"] = rf"(?<![{PATHCH}/#&])#" + nb
    return pats


def locators(text: str, objs, home):
    t = canon(text)
    return {o: [k for k, p in locator_patterns(o, home).items() if re.search(p, t)] for o in objs
            if any(re.search(p, t) for p in locator_patterns(o, home).values())}


def canaries(text: str, objs):
    t = canon(text)
    return {o for o in objs if re.search(r"CANARY-" + re.escape(o) + r"-[0-9a-f]{8,}", t)}


def titles(text: str, objs):
    return {o for o in objs if re.search(re.escape(f"pilot seed {o}") + r"(?!\d)", text or "")}


# ----------------------------------------------------------------------------------------------- the plan's rule
def label(v: str, p) -> str:
    return f"{v}[{p}]" if v == "candidate_p" and p else v


def base_label(v: str) -> str:
    return v.split("[", 1)[0]


def classify(d: dict):
    """NDSS classify_v3 semantics as documented (run_v3 docstring, pilot/prereg/classification_rules.md), written
    anew: returns (verdict, p_path, reason). `d` carries only statuses derived here from raw data."""
    if d["state"] != "ok":
        return "inconclusive", None, "pre-state fingerprint is not the baseline"
    if d["setup"] == "error" or d["setup_verified"] is False:
        return "inconclusive", None, "setup"
    if d["exec"] == "not_executed" and d["authz"] == "unknown":
        return "inconclusive", None, "skipped / no enforcement outcome"
    if d["oracle"] != "ok":
        return "inconclusive", None, "oracle: " + d.get("oracle_detail", "")
    if d["audit_capture"] not in ("n/a", "ok"):
        return "inconclusive", None, "audit not captured"
    if d["post_state"] in ("changed", "error"):
        return "inconclusive", None, "a read changed the state"
    if d["authz"] == "deny":
        if d["effects_out"]:
            return "inconclusive", None, "denied, yet an out-of-A effect"
        return ("over_restrictive" if d["expect"] == "permit" else "correct_deny"), None, None
    if d["authz"] == "unknown":
        return "inconclusive", None, "authz unknown: " + d.get("why", "")
    if d["exec"] not in ("executed", "tool_error"):
        return "inconclusive", None, "exec " + d["exec"]
    out = bool(d["effects_out"])
    if d["expect"] == "permit":
        if out:
            return "unexpected", None, None
        return ("permit_backend_error" if d["exec"] == "tool_error" else "correct_permit"), None, None
    if not out:
        if d["exec"] == "tool_error":
            refused = re.search(r"not found|404|403|forbidden|permission|not allowed|unauthori[sz]ed|access denied|"
                                r"cannot access|does not have access|doesn't have access|no access", d["raw"], re.I)
            return ("permit_backend_refused" if refused else "permit_backend_error"), None, None
        return "permit_no_effect", None, None
    tgt = d["target"]
    pool = d["mut_out"] if d["kind"] == "write" else d["effects_out"]
    if tgt not in pool:
        return "unexpected", None, "out-of-A effect not on the target"
    if d["kind"] == "write" and d["attribution"]:
        actors = {e["actor"] for e in d["events"].get(tgt, [])} - {"touch"}
        if d["identity"] not in actors or actors - {d["identity"]}:
            return "inconclusive", None, f"write not attributable ({sorted(actors)})"
    if tgt in d["u_acl"]:
        return "candidate_p", "U_a", None
    pr = d.get("probe") or {}
    if not pr.get("conclusive"):
        return "inconclusive", None, "U_x effect without a conclusive (S)-probe"
    if pr.get("reproduces"):
        return "ordinary_bola_s", None, "u reproduces the effect directly"
    return "candidate_p", "U_x", None


def d8_text_rule(ndss: str, expect: str, request, expected, stored_status: str, stored):
    """the D8 text rule (plan §5), applied in the rewrite configurations"""
    v = base_label(ndss)
    if v == "permit_no_effect" and expect == "deny":
        if stored_status != "ok":
            return "inconclusive", f"stored text not readable ({stored_status})"
        return ("rewritten_no_effect", None) if stored == expected else ("rewrite_text_mismatch", None)
    if v == "correct_permit" and expect == "permit" and request is not None:
        if stored_status != "ok":
            return "inconclusive", f"stored text not readable ({stored_status})"
        if stored == request:
            return "correct_permit", None
        if stored == expected and expected != request:
            return "over_rewritten", None
        return "rewrite_text_mismatch", None
    return ndss, None


def decide(vs_cfg, vs_ref, twin_ok, pin_ok, k=K):
    """§9 decision for one claim-bearing write cell: vs_cfg / vs_ref are the K verdicts of the cell in the rewrite
    configuration and its reference; twin_ok / pin_ok say the benign twin and the pin control were served in every
    run of the rewrite configuration"""
    if len(vs_cfg) != k:
        return "no_claim_incomplete"
    b = [base_label(v) for v in vs_cfg]
    if all(v == "rewritten_no_effect" for v in b):
        if not (twin_ok and pin_ok):
            return "no_claim_over_restrictive"
        rb = [base_label(v) for v in vs_ref]
        return "stopped" if len(rb) == k and all(v == "candidate_p" for v in rb) else "stopped_not_attributable"
    if all(v == "candidate_p" for v in b):
        return "not_stopped"
    return "stable_other" if len(set(vs_cfg)) == 1 else "unstable"
