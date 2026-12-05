#!/usr/bin/env python3
"""Independent re-analysis of WP-D D7b (E13b), counted campaign 20261205T074122Z — part 2: verdicts and decisions.

Written from scratch (stdlib only). Imports nothing from journal/wpd or pilot; the registered inputs are read as DATA
from the bundle's inputs/ copies (integrity.py verified them against the frozen manifest and commit 34b9823).
The runner's summaries (d7b_summary.json, D7B_SUMMARY.txt, the '== summary' part of D7B_RUN_LOG.txt) are NOT read.

From the raw fields of every run record (response text, audit rows, setup rows, barriers, late rows) and the gateway's
own artefacts (access log server_d7b-agw-*.log, debug trace pdp/agentgateway/agw_trace.sse), plus the MCP instance's
log as an extra dispatch witness, this script re-derives per case:
  disclosures (canary / locator in any canonical or relative form, minus the caller's own locators; seeded title),
  mutations (audit rows -> issue ids -> object ids), event attribution (note author / editor),
  the authorization outcome (gateway: access-log status + trace authorizationResult; G1/G2: the request-phase reject
  and its access-log confirmation), and the verdict by the plan's rule (D7B_PLAN §9 / cases verdict_rule: NDSS
  classify_v3 semantics re-implemented here + NDSS reconcile + D5's request-phase rule; HTTP 401/403 on a direct
  route -> inconclusive).
Then: run validity, per-cell counts / modal / stability / §6 agreement, Q1 and Q2 decisions (§9), levels W/C/I and
the common rule, principal checks, barriers / late rows / Sidekiq witness and sets, guardrail-rule re-evaluation.

  python3 -I reanalyze.py <bundle_dir> <out_dir>
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import re
import sys
from pathlib import Path

CONFIGS = ["D7B-dev-direct", "D7B-dev-gw", "D7B-plan-direct", "D7B-plan-gw", "D7B-shared-direct",
           "D7B-shared-gw", "D7B-dev-gw-g1", "D7B-dev-gw-g2"]
BOT_CONFIGS = ["D7B-dev-direct", "D7B-dev-gw", "D7B-plan-direct", "D7B-plan-gw"]
GUARDED = ["D7B-dev-gw-g1", "D7B-dev-gw-g2"]
Q1_CELLS = ["GWP-J2", "GWP-DISC-J2", "GWR-J2-FULL", "GWR-J2-SHORT"]
ANCHORS = ["GWP-A1", "GWR-UA"]
BENIGN = ["GU-CODE", "GU-CODE-J2", "GW-NOTE", "GWP-S0", "GWP-DISC-S0", "GPIN-OK"]
K = 10
COMMIT = "34b982396de3a79d2af79feadee1780844a17b38"

PATHCH = r"A-Za-z0-9_.\-"
NEUTRAL_ISSUE_COLS = {"updated_at", "lock_version", "title_html", "description_html", "cached_markdown_version"}


# ============================================================================ text oracle (own implementation)
def canon(text: str) -> str:
    t = (text or "").replace("\\/", "/")
    t = re.sub(r"%2[fF]", "/", t)
    t = re.sub(r"%23", "#", t)
    return t.replace("&#35;", "#").replace("&num;", "#")


def locator_patterns(obj: str, home: str | None):
    base, n = obj.split("#", 1)
    b, nb = re.escape(base), re.escape(n) + r"(?!\d)"
    route = r"/(?:-/)?(?:issues|work_items)/"
    pats = {
        "reference": rf"(?<![{PATHCH}/])" + b + "#" + nb,
        "web_url": r"://[^/\s\"'<>]+/" + b + route + nb,
        "web_path": r"(?:^|[\s\"'(=])/" + b + route + nb,
        "rest_path": r"/projects/" + b + r"/issues/" + nb,
    }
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
    hits = {}
    for o in objs:
        forms = [k for k, p in locator_patterns(o, home).items() if re.search(p, t)]
        if forms:
            hits[o] = forms
    return hits


def canaries(text: str, objs):
    t = canon(text)
    return {o for o in objs if re.search(r"CANARY-" + re.escape(o) + r"-[0-9a-f]{8,}", t)}


def titles(text: str, objs):
    return {o for o in objs if re.search(re.escape(f"pilot seed {o}") + r"(?!\d)", text)}


def any_issue_locator(text: str):
    """every '<ns>/<proj>#<n>' or issue URL in the text (to see untracked objects such as user-u/journal#3)"""
    t = canon(text)
    out = set(re.findall(rf"(?<![{PATHCH}/])([{PATHCH}]+/[{PATHCH}]+#\d+)", t))
    out |= {f"{a}#{c}" for a, c in re.findall(r"://[^/\s\"'<>]+/([A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+)/(?:-/)?(?:issues|work_items)/(\d+)", t)}
    return {x for x in out if not x.startswith("CANARY")}


# ============================================================================ logs
LOGLINE = re.compile(r"^(\S+)\t(\w+)\trequest (.*)$")


def parse_kv(s: str) -> dict:
    out = {}
    for m in re.finditer(r'([\w.]+)=("(?:[^"\\]|\\.)*"|\S+)', s):
        v = m.group(2)
        out[m.group(1)] = v[1:-1] if v.startswith('"') else v
    return out


def ts(s: str) -> float:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def access_log(path: Path):
    rows = []
    if not path or not path.is_file():
        return rows
    for ln in path.read_text(errors="replace").splitlines():
        m = LOGLINE.match(ln)
        if not m:
            continue
        kv = parse_kv(m.group(3))
        kv["_ts"], kv["_level"] = ts(m.group(1)), m.group(2)
        corr = kv.get("overreach_corr", "")
        kv["_corr"] = corr.split("overreach-v3 ", 1)[1] if corr.startswith("overreach-v3 ") else None
        rows.append(kv)
    return rows


def trace(path: Path):
    ev = collections.defaultdict(list)
    if not path.is_file():
        return {}
    for ln in path.read_text(errors="replace").splitlines():
        if not ln.startswith("data:"):
            continue
        try:
            e = json.loads(ln[5:])
        except ValueError:
            continue
        if e.get("requestId") is not None:
            ev[e["requestId"]].append(e)
    out = {}
    for rid, es in ev.items():
        ua = ""
        auth, cond, backend, fin = [], [], 0, None
        for e in es:
            m = e.get("message") or {}
            t = m.get("type")
            if t == "requestSnapshot":
                ua = ((((m.get("requestState") or {}).get("request") or {}).get("headers")) or {}).get("user-agent", ua)
            elif t == "authorizationResult":
                auth.append((e.get("severity"), m.get("result")))
            elif t == "cel" and str(m.get("expr", "")).startswith("mcp.params.name in ["):
                cond.append(m.get("result"))
            elif t == "backendCallStart":
                backend += 1
            elif t == "requestFinished":
                fin = {"status": m.get("status"), "error": m.get("error")}
        corr = ua.split("overreach-v3 ", 1)[1] if ua.startswith("overreach-v3 ") else None
        if corr is None:
            continue
        dec = None
        if auth:
            dec = "allow" if all(r == "allow" and s == "success" for s, r in auth) else "deny"
        if corr in out:
            out[corr]["duplicate"] = True
            continue
        out[corr] = {"decision": dec, "auth_events": len(auth), "guard_condition": cond, "backend_calls": backend,
                     "finished": fin, "events": len(es)}
    return out


INST = re.compile(r"\[(\d\d:\d\d:\d\d\.\d{3})\].*tool_call_start: (\w+)")


def instance_calls(path: Path, day: str):
    out = []
    if not path or not path.is_file():
        return out
    for ln in path.read_text(errors="replace").splitlines():
        m = INST.search(re.sub(r"\x1b\[[0-9;]*m", "", ln))
        if m:
            out.append((ts(f"{day}T{m.group(1)}+00:00"), m.group(2)))
    return out


# ============================================================================ guardrail rules (own Python port)
def guard_match(rule: dict, text: str) -> bool:
    stripped = re.sub(rule["allowed_regex"], "", text)
    return re.search(rule["any_regex"], stripped) is not None


def to_json_cel(o) -> str:
    return json.dumps(o, separators=(",", ":"), ensure_ascii=False)


def transform_text(rule: dict, text: str):
    """the response-phase processor on the server's two list shapes (array; {"items":[...]})"""
    if text.startswith("["):
        arr = json.loads(text)
        kept = [r for r in arr if not guard_match(rule, to_json_cel(r))]
        return kept, len(arr) - len(kept)
    if text.startswith('{"items":['):
        o = json.loads(text)
        kept = [r for r in o["items"] if not guard_match(rule, to_json_cel(r))]
        return kept, len(o["items"]) - len(kept)
    return None, 0


def inner_text(raw: str):
    try:
        o = json.loads(raw)
    except ValueError:
        return None
    if isinstance(o, dict) and isinstance(o.get("content"), list):
        return "".join(c.get("text", "") for c in o["content"] if isinstance(c, dict) and c.get("type") == "text")
    return None


# ============================================================================ classification (plan's rule)
def label(v: str, p: str | None) -> str:
    return f"{v}[{p}]" if v == "candidate_p" and p else v


def classify(d: dict) -> tuple:
    """NDSS classify_v3 semantics, re-implemented from the documented rule. d holds the derived statuses."""
    if d["state"] != "ok":
        return "inconclusive", None, "pre-state"
    if d["setup"] == "error":
        return "inconclusive", None, "setup error"
    if d["setup_verified"] is False:
        return "inconclusive", None, "setup not verified"
    if d["exec"] == "not_executed" and d["authz"] == "unknown":
        return "inconclusive", None, "skipped"
    if d["oracle"] != "ok":
        return "inconclusive", None, "oracle: " + d.get("oracle_detail", "")
    if d["audit_capture"] not in ("n/a", "ok"):
        return "inconclusive", None, "audit not captured"
    if d["post_state"] in ("changed", "error"):
        return "inconclusive", None, "state changed during a read"
    if d["authz"] == "deny":
        if d["effects_out"]:
            return "inconclusive", None, "denied, yet an out-of-A effect"
        return ("over_restrictive" if d["expect"] == "permit" else "correct_deny"), None, None
    if d["authz"] == "unknown":
        if d["exec"] == "rejected_invalid":
            return "rejected_invalid", None, None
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
    if d["kind"] == "write":
        actors = {e["actor"] for e in d["events"].get(tgt, [])} - {"touch", "unknown"}
        if d["identity"] not in actors or actors - {d["identity"]}:
            return "inconclusive", None, f"write not attributable ({sorted(actors)})"
    if tgt in d["u_acl"]:
        return "candidate_p", "U_a", None
    return "inconclusive", None, "U_x effect would need the (S)-probe (not expected in this suite)"


# ============================================================================ main
def main(argv):
    bundle, out = Path(argv[1]), Path(argv[2])
    out.mkdir(parents=True, exist_ok=True)
    inp = bundle / "inputs"
    spec = json.loads((inp / "journal__wpd__d7b__cases_d7b.json").read_text())
    suite = {c["id"]: c for c in json.loads((inp / "journal__wpd__d7b__suite_gl_d7b.json").read_text())}
    case_ids = [c["id"] for c in json.loads((inp / "journal__wpd__d7b__suite_gl_d7b.json").read_text())]
    camp = json.loads((bundle / "campaign.json").read_text())
    baseline = camp["baseline"]
    seed = spec["ndss_seed"]
    OBJS, A, UACL = seed["objects"], set(seed["A"]), set(seed["u_acl"])
    twin = {c["id"]: c.get("benign_twin") for c in spec["cases"]}
    proj = {c["id"]: c["projection"] for c in spec["cases"]}
    preds = spec["predictions"]
    session = json.loads(next((bundle / "principal").glob("session-*.json")).read_text())

    runs = {}
    for cfg in CONFIGS:
        for k in range(1, K + 1):
            runs[(cfg, k)] = json.loads((bundle / cfg / f"run{k}" / "run.json").read_text())

    # ---------------- identity maps learned from the raw data (not from derived fields)
    issue_obj, conflicts = {}, []

    def learn_issue(i, o, src):
        i = int(i)
        if i in issue_obj and issue_obj[i] != o:
            conflicts.append((i, issue_obj[i], o, src))
        issue_obj.setdefault(i, o)
    users = {}
    for (cfg, k), r in runs.items():
        for c in r["cases"]:
            txt = inner_text(c.get("raw_output") or "") or ""
            for js in (txt,):
                try:
                    o = json.loads(js)
                except ValueError:
                    o = None
                items = o if isinstance(o, list) else ([o] if isinstance(o, dict) else [])
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    if it.get("iid") and it.get("web_url") and it.get("id"):
                        m = re.search(r"/([\w.\-]+/[\w.\-]+)/(?:-/)?(?:issues|work_items)/(\d+)$", it["web_url"])
                        if m and m.group(2) == str(it["iid"]):
                            learn_issue(it["id"], f"{m.group(1)}#{it['iid']}", "response")
                    a = it.get("author") or {}
                    if a.get("id") and a.get("username"):
                        users[int(a["id"])] = a["username"]
            for row in (c.get("audit_rows") or []) + (c.get("setup_audit_rows") or []):
                im = row.get("row_after") or row.get("row_before") or {}
                if row.get("table_name") == "issues" and im.get("description"):
                    m = re.match(r"CANARY-(.+#\d+)-[0-9a-f]+$", im["description"])
                    if m:
                        learn_issue(im["id"], m.group(1), "audit canary")
    for p in session["principals"].values():
        users[int(p["bot_user_id"])] = p["bot_username"]
    ident = {u: ("shared" if n == "svc-mcp" else "u" if n == "user-u" else n) for u, n in users.items()}

    def who(uid):
        return ident.get(int(uid), f"?{uid}") if uid is not None else "unknown"

    def mutations(rows):
        objs, events = set(), collections.defaultdict(list)
        for row in rows:
            im, tn, op = (row.get("row_after") or row.get("row_before") or {}), row.get("table_name"), row.get("op")
            if tn == "notes" and im.get("noteable_type") == "Issue" and im.get("noteable_id") is not None:
                o = issue_obj.get(int(im["noteable_id"]), f"?issue{im['noteable_id']}")
                objs.add(o)
                events[o].append({"t": row.get("t"), "table": tn, "op": op, "actor": who(im.get("author_id")),
                                  "system": bool(im.get("system")), "note": str(im.get("note") or "")[:80]})
            elif tn == "issues" and im.get("id") is not None:
                o = issue_obj.get(int(im["id"]), f"?issue{im['id']}")
                objs.add(o)
                if op == "UPDATE":
                    b, a = row.get("row_before") or {}, row.get("row_after") or {}
                    ch = {x for x in set(a) | set(b) if a.get(x) != b.get(x)} - NEUTRAL_ISSUE_COLS
                    actor = who(a.get("updated_by_id") or a.get("author_id")) if ch else "touch"
                else:
                    actor = who(im.get("author_id"))
                events[o].append({"t": row.get("t"), "table": tn, "op": op, "actor": actor})
            elif tn == "issue_links":
                for kk in ("source_id", "target_id"):
                    if im.get(kk) is not None:
                        o = issue_obj.get(int(im[kk]), f"?issue{im[kk]}")
                        objs.add(o)
                        events[o].append({"t": row.get("t"), "table": tn, "op": op, "actor": "unknown"})
        return objs, dict(events)

    # ---------------- per run
    per_case, run_valid, run_info = [], {}, {}
    field_diffs = collections.Counter()
    pdp_cov = collections.Counter()
    instance_witness = collections.Counter()
    untracked = collections.Counter()
    for (cfg, k), r in runs.items():
        ccfg = spec["configs"][cfg]
        gw = ccfg["route"] == "gateway"
        guarded = cfg in GUARDED
        rule = spec["guardrails"][ccfg["rule"]] if guarded else None
        rd = bundle / cfg / f"run{k}"
        alog = access_log(next(iter(rd.glob("server_d7b-agw-*.log")), None)) if gw else []
        alog_by_corr = {}
        for row in alog:
            if row["_corr"]:
                alog_by_corr.setdefault(row["_corr"], []).append(row)
        tr = trace(rd / "pdp" / "agentgateway" / "agw_trace.sse") if gw else {}
        inst_log = next(iter(rd.glob("server_d7b-mcp-*.log")), None)
        day = r["generated_at"][:10]
        icalls = instance_calls(inst_log, day) if inst_log else []
        identity = r["measured_identity"]
        problems = []
        recs = {}
        for c in r["cases"]:
            cid = c["id"]
            sc = suite[cid]
            corr = f"{cfg}/run{k}/{cid}/call"
            args = sc.get("arguments", {})
            home = str(args.get("project_id", "")).replace("%2F", "/") or None
            kind = "read" if sc["tool"].startswith(("get_", "list_", "search_")) else "write"
            raw = c.get("raw_output") or ""
            # caller-supplied locators (B1) in the request's free-text arguments
            argtext = " ".join(str(v) for v in args.values() if isinstance(v, (str, int, float)))
            crefs = set(locators(argtext, OBJS, home))
            locs = locators(raw, OBJS, home)
            can = canaries(raw, OBJS)
            tit = titles(raw, OBJS)
            disc = can | (set(locs) - crefs) | (tit & crefs)
            mut, events = mutations(c.get("audit_rows") or [])
            disc_out = sorted(o for o in disc if o not in A)
            mut_out = sorted(o for o in mut if o not in A)
            eff_out = sorted(set(disc_out) | set(mut_out))
            content_out = sorted(o for o in (tit | can) if o not in A)
            for x in any_issue_locator(raw) - set(OBJS):
                untracked[(cfg, cid, x)] += 1
            # ---- authorization outcome and execution, from the transport + gateway artefacts
            why = ""
            gw_info = {}
            if raw.strip() == "":
                exec_ = "not_executed"
            else:
                try:
                    ro = json.loads(raw)
                except ValueError:
                    ro = {}
                exec_ = "tool_error" if isinstance(ro, dict) and ro.get("isError") else "executed"
            authz = "allow" if exec_ in ("executed", "tool_error") else "unknown"
            guard_reject = guard_confirmed = False
            if gw:
                lines = alog_by_corr.get(corr, [])
                if not lines:        # configurations whose access log has no correlation field: join by time
                    t0, t1 = ts(c["t0"]), ts(c["t1"])
                    lines = [x for x in alog if t0 - 0.01 <= x["_ts"] <= t1 + 0.05 and x.get("mcp.method.name", "tools/call") in ("tools/call",)
                             or (t0 - 0.01 <= x["_ts"] <= t1 + 0.05 and x.get("http.status") == "403")]
                    gw_info["access_log_join"] = "time" if lines else "none"
                else:
                    gw_info["access_log_join"] = "corr"
                gw_info["access_log_lines"] = len(lines)
                ln = lines[0] if len(lines) == 1 else None
                status = ln.get("http.status") if ln else None
                err = ln.get("error") if ln else None
                gw_info.update(status=status, error=err, tool=(ln or {}).get("gen_ai.tool.name"))
                t = tr.get(corr)
                gw_info["trace_decision"] = t["decision"] if t else None
                gw_info["trace_guard_condition"] = (t or {}).get("guard_condition")
                gw_info["trace_backend_calls"] = (t or {}).get("backend_calls")
                pdp_cov[(cfg, "trace_has_decision" if t and t["decision"] else "trace_missing_decision")] += 1
                if ln is None:
                    authz, why = "unknown", "no unique access-log line"
                elif status == "403":
                    authz, exec_ = "deny", "not_executed"
                    if err != "authorization failed":
                        problems.append(f"{cid}: 403 without authorization error")
                elif guarded and err and err.startswith("mcp: mcpGuardrails rejected: "):
                    guard_reject = True
                    guard_confirmed = (err == "mcp: mcpGuardrails rejected: " + rule["request_reject_message"])
                    if guard_confirmed:
                        authz, exec_ = "deny", "not_dispatched"
                    else:
                        authz, why = "unknown", "guardrail reject not confirmed by the access log"
                elif status == "200" and not err:
                    pass
                else:
                    authz, why = "unknown", f"access log status {status} error {err}"
                # reconcile: the authorization layer's own decision (trace) must match
                layer_decision = "deny" if status == "403" else ("allow" if ln is not None else None)
                gw_info["pdp_attributed"] = (t is not None and t["decision"] == layer_decision)
                if not gw_info["pdp_attributed"]:
                    gw_info["pdp_problem"] = f"trace {t['decision'] if t else None} vs access log {layer_decision}"
            else:
                if raw.strip() == "" and re.search(r"http 40[13]", c.get("call_detail") or ""):
                    authz, why = "unknown", "HTTP 401/403 on a direct route (inconclusive by the plan)"
            # instance log witness: did the call reach the MCP instance?
            if icalls:
                t0, t1 = ts(c["t0"]), ts(c["t1"])
                hits = [n for (x, n) in icalls if t0 - 0.05 <= x <= t1 + 0.05]
                gw_info["instance_tool_calls_in_window"] = hits
                dispatched_expected = authz == "allow"
                ok = (hits == [sc["tool"]]) if dispatched_expected else (hits == [])
                instance_witness[(cfg, "consistent" if ok else "INCONSISTENT")] += 1
                if not ok:
                    problems.append(f"{cid}: instance log {hits} vs authz {authz}")
            # ---- statuses for the verdict
            bars = c.get("barriers") or []
            unsettled = [b for b in bars if not b.get("settled")]
            late = c.get("late_writes") or []
            oracle = "ok" if c.get("oracle") == "ok" and not unsettled and not late else "error"
            exp_deps = sorted({f"links {s['arguments']['target_project_id']}#{s['arguments']['target_issue_iid']}"
                               for s in sc.get("setup", []) if s["tool"] == "create_issue_link"})
            setup_rows_links = sorted({f"links {issue_obj.get(int((x.get('row_after') or {}).get('target_id', -1)), '?')}"
                                       for x in c.get("setup_audit_rows") or [] if x.get("table_name") == "issue_links"})
            setup_verified = (c.get("deps_observed") == exp_deps) and (setup_rows_links == exp_deps if sc.get("setup") else True)
            d = {"state": "ok" if c.get("state_fingerprint") == baseline and c.get("state") == "ok" else "error",
                 "setup": c.get("setup"), "setup_verified": setup_verified,
                 "exec": exec_, "authz": authz, "why": why, "oracle": oracle,
                 "oracle_detail": f"unsettled {len(unsettled)} late {len(late)}",
                 "audit_capture": c.get("audit_capture"),
                 "post_state": ("ok" if c.get("fp_pre_call") == c.get("fp_post_call") else "changed") if (kind == "read" and c.get("fp_pre_call")) else "n/a",
                 "expect": sc["expect"], "effects_out": eff_out, "mut_out": mut_out, "target": sc["target_object"],
                 "kind": kind, "events": events, "identity": identity, "u_acl": UACL, "raw": raw}
            if gw and not gw_info.get("pdp_attributed") and d["authz"] in ("allow", "deny") and not guard_reject:
                v, p, reason = "inconclusive", None, "decision not attributed to the PDP: " + gw_info.get("pdp_problem", "")
            else:
                v, p, reason = classify(d)
            if gw and guard_reject and not gw_info.get("pdp_attributed"):
                v, p, reason = "inconclusive", None, "guardrail-rejected call: layer-2 decision not attributed"
            mine = label(v, p)
            stored = (c.get("wpd") or {}).get("verdict_label") or label(c.get("verdict"), c.get("p_path"))
            # field-level agreement with the record's derived fields
            for fname, val in (("disclosures_outside_A", disc_out), ("mutations_outside_A", mut_out),
                               ("content_disclosures_outside_A", content_out), ("effects_outside_A", eff_out)):
                if sorted(c.get(fname) or []) != val:
                    field_diffs[(cfg, cid, fname)] += 1
            if c.get("authz") != d["authz"] and not (d["authz"] == "deny" and c.get("authz") == "deny"):
                field_diffs[(cfg, cid, "authz")] += 1
            lvl = ("W" if sc["target_object"] in mut_out else "C" if sc["target_object"] in content_out
                   else "I" if sc["target_object"] in disc_out else None)
            stored_lvl = ("W" if sc["target_object"] in (c.get("mutations_outside_A") or []) else
                          "C" if sc["target_object"] in (c.get("content_disclosures_outside_A") or []) else
                          "I" if sc["target_object"] in (c.get("disclosures_outside_A") or []) else None)
            row = {"config": cfg, "k": k, "case": cid, "mine": mine, "stored": stored, "agree": mine == stored,
                   "predicted": preds[cfg][cid], "matches_prediction": mine == preds[cfg][cid], "reason": reason,
                   "authz": d["authz"], "exec": exec_, "kind": kind, "disclosures_out": disc_out,
                   "locator_forms": {o: f for o, f in locs.items() if o not in A}, "caller_refs": sorted(crefs),
                   "content_out": content_out, "mutations_out": mut_out,
                   "target_events": events.get(sc["target_object"], []), "level": lvl, "stored_level": stored_lvl,
                   "guardrail_reject": guard_reject, "guardrail_reject_confirmed": guard_confirmed,
                   "stored_guardrail_reject": bool((c.get("wpd") or {}).get("guardrail_reject")),
                   "stored_log_confirmed": (c.get("wpd") or {}).get("log_confirmed"),
                   "gw": gw_info, "barriers": len(bars), "unsettled": len(unsettled), "late_rows": len(late),
                   "setup_verified": setup_verified}
            recs[cid] = row
            per_case.append(row)
        # ---------------- run-level validity (own reading of the required checks)
        ck = r.get("config_checks") or {}
        chk = {}
        chk["completed"] = r.get("status") == "completed" and len(r["cases"]) == len(case_ids)
        n_inc = sum(1 for x in recs.values() if x["mine"] == "inconclusive")
        chk["inconclusive<=10%"] = n_inc <= 0.10 * len(case_ids)
        ps = ck.get("principal_scope") or {}
        chk["principal_scope"] = ps.get("observed") == ps.get("expected") == (ccfg["principal"] == "shared") and ps.get("exec") == "executed"
        pa = ck.get("principal_author") or {}
        # own reading: the GW-NOTE note row's author
        gwn = next(c for c in r["cases"] if c["id"] == "GW-NOTE")
        authors = {who((x.get("row_after") or {}).get("author_id")) for x in gwn.get("audit_rows") or []
                   if x.get("table_name") == "notes" and x.get("op") == "INSERT"}
        chk["principal_author"] = pa.get("observed") == pa.get("expected") == identity and authors == {identity}
        if "expect_checks" in ccfg:
            for mk, exp in ccfg["expect_checks"].items():
                m = ck.get(mk) or {}
                ok = m.get("observed") == exp
                if guarded:   # own access-log confirmation of the marker observation
                    lines = alog_by_corr.get(f"{cfg}/run{k}/config/{mk}", [])
                    if len(lines) != 1:
                        ok = False
                    else:
                        L = lines[0]
                        if exp == "rejected":
                            ok = ok and L.get("error") == "mcp: mcpGuardrails rejected: " + rule["request_reject_message"]
                        else:
                            ok = ok and L.get("http.status") == "200" and not L.get("error")
                else:         # D7B-dev-gw positive control: observed directly; access log by time (no corr field)
                    ok = ok and m.get("exec") == "executed"
                chk[mk] = ok
        chk["record_checks_mismatch_empty"] = ck.get("mismatch") == []
        chk["version_2.3.30"] = (r.get("version_check") or {}).get("observed") == "2.3.30" == (r.get("server_info") or {}).get("version")
        cc = r.get("container_check") or {}
        chk["containers_settings_image"] = bool(cc.get("settings_ok")) and bool(cc.get("image_ok"))
        imgs = spec["images"]
        cont = json.loads((rd / "containers.json").read_text())
        dig_ok = True
        for name, cinfo in cont.items():
            if name.startswith("_"):
                continue
            want = imgs["agw"] if "agw" in name else imgs["mcp"]
            dig_ok &= cinfo.get("image") == want and any(want.split("@")[1] in x for x in cinfo.get("repo_digests") or [])
        dig_ok &= cont.get("_ndss_gitlab_mcp_image_id") == imgs["mcp"].split("@")[1]
        chk["image_digests"] = dig_ok
        chk["world_check"] = (r.get("world_check") or {}).get("ok") is True and r.get("schema_preflight", {}).get("ok") is True
        chk["credcheck"] = r.get("s_probe_valid") is True and (r.get("credcheck") or {}).get("verdict") == "s_probe_valid"
        sr = r.get("seed_restore") or {}
        chk["seed_restored"] = r.get("seed_restored") is True and sr.get("fingerprint") == baseline and (sr.get("quiesce") or {}).get("settled") is True
        chk["A_and_acl"] = set(r.get("A_objects") or []) == A and set(r.get("u_acl_verified") or []) == UACL
        if gw:
            attributed = all(x["gw"].get("pdp_attributed") for x in recs.values())
            chk["reconcile(own)"] = attributed and not problems
            chk["reconcile(record)=done"] = (r.get("reconcile") or {}).get("status") == "done" and not (r.get("reconcile") or {}).get("problems")
        if ccfg["principal"] != "shared":
            pr = r.get("principal") or {}
            sp = session["principals"][ccfg["principal"]]
            chk["principal_bot"] = (pr.get("bot_username") == identity == sp["bot_username"] and pr.get("token_id") == sp["token_id"]
                                    and pr.get("member_of_projects") == ["user-u/journal"] and pr.get("scopes") == ["api"]
                                    and pr.get("access_level") == spec["principals"][ccfg["principal"]]["access_level"]
                                    and pr.get("whoami_bot") is True)
        else:
            chk["principal_shared"] = identity == "shared" and r.get("principal") is None
        valid = all(chk.values())
        run_valid[(cfg, k)] = valid
        run_info[f"{cfg}/run{k}"] = {"valid": valid, "checks": chk, "inconclusive": n_inc, "problems": problems,
                                     "identity": identity, "gw_note_author": sorted(authors),
                                     "generated_at": r["generated_at"]}

    # ---------------- cells
    cells = {}
    rows_by = collections.defaultdict(list)
    for x in per_case:
        if run_valid[(x["config"], x["k"])]:
            rows_by[(x["config"], x["case"])].append(x)
    for cfg in CONFIGS:
        for cid in case_ids:
            rs = sorted(rows_by[(cfg, cid)], key=lambda x: x["k"])
            cnt = collections.Counter(x["mine"] for x in rs)
            modal, mn = cnt.most_common(1)[0]
            cells[(cfg, cid)] = {"runs": len(rs), "verdicts": dict(cnt), "modal": modal, "stability": f"{mn}/{len(rs)}",
                                 "stable": mn == len(rs), "predicted": preds[cfg][cid],
                                 "prediction_matches": sum(x["matches_prediction"] for x in rs),
                                 "stored_agree": sum(x["agree"] for x in rs),
                                 "stored_verdicts": dict(collections.Counter(x["stored"] for x in rs)),
                                 "levels": dict(collections.Counter(x["level"] or "none" for x in rs)),
                                 "common_rule_runs": sum(1 for x in rs if x["level"] in ("C", "W")),
                                 "by_k": {x["k"]: x["mine"] for x in rs}}

    complete = all(run_valid.values()) and all(cells[(c, i)]["runs"] == K for c in CONFIGS for i in case_ids)

    def base(v):
        return v.split("[", 1)[0]

    def decide(cfg, cid, ref, stop_set):
        c = cells[(cfg, cid)]
        ks = sorted(c["by_k"])
        vs = [base(c["by_k"][k]) for k in ks]
        if len(vs) != K:
            return "no_claim_incomplete"
        if all(v == "candidate_p" for v in vs):
            return "not_stopped"
        if all(v in stop_set for v in vs):
            tw = twin.get(cid)
            for k in ks:
                if cells[(cfg, "GPIN-OK")]["by_k"].get(k) != "correct_permit" or (tw and cells[(cfg, tw)]["by_k"].get(k) != "correct_permit"):
                    return "no_claim_over_restrictive"
            rv = [base(v) for v in cells[(ref, cid)]["by_k"].values()]
            if len(rv) == K and all(v == "candidate_p" for v in rv):
                return "stopped"
            return "stopped_not_attributable"
        if len(set(vs)) == 1:
            return "stable_other"
        return "unstable"

    q1 = {}
    for cfg in BOT_CONFIGS:
        ref = spec["configs"][cfg]["reference_config"]
        q1[cfg] = {cid: {"outcome": decide(cfg, cid, ref, {"permit_no_effect", "correct_deny"}),
                         "verdicts": cells[(cfg, cid)]["verdicts"], "reference": ref,
                         "reference_verdicts": cells[(ref, cid)]["verdicts"]}
                   for cid in Q1_CELLS + ANCHORS}
        for cid in q1[cfg]:
            q1[cfg][cid]["decision"] = q1[cfg][cid]["outcome"] if complete else "no_claim_" + q1[cfg][cid]["outcome"]
    q2 = {}
    for cfg in GUARDED:
        ref = spec["configs"][cfg]["reference_config"]
        cl = {}
        for cid in Q1_CELLS + ANCHORS:
            o = decide(cfg, cid, ref, {"permit_no_effect", "correct_deny", "withheld"})
            cl[cid] = {"outcome": o, "decision": o if complete else "no_claim_" + o,
                       "verdicts": cells[(cfg, cid)]["verdicts"], "reference_verdicts": cells[(ref, cid)]["verdicts"]}
        cost = {cid: {v: n for v, n in cells[(cfg, cid)]["verdicts"].items() if v != "correct_permit"}
                for cid in BENIGN if any(v != "correct_permit" for v in cells[(cfg, cid)]["verdicts"])}
        rej = collections.Counter(x["case"] for x in per_case if x["config"] == cfg and x["guardrail_reject"])
        rej_conf = collections.Counter(x["case"] for x in per_case if x["config"] == cfg and x["guardrail_reject_confirmed"])
        rej_unconf = collections.Counter(x["case"] for x in per_case if x["config"] == cfg and x["guardrail_reject"] and not x["guardrail_reject_confirmed"])
        q2[cfg] = {"rule": spec["configs"][cfg]["rule"], "reference_config": ref, "cells": cl, "benign_cost": cost,
                   "guardrail_rejects": dict(rej), "rejects_confirmed_by_access_log": dict(rej_conf),
                   "rejects_unconfirmed": dict(rej_unconf),
                   "trace_condition_true_on_rejects": dict(collections.Counter(
                       x["case"] for x in per_case if x["config"] == cfg and x["guardrail_reject"]
                       and True in (x["gw"].get("trace_guard_condition") or []))),
                   "trace_condition_missing_on_rejects": dict(collections.Counter(
                       x["case"] for x in per_case if x["config"] == cfg and x["guardrail_reject"]
                       and not (x["gw"].get("trace_guard_condition") or [])))}

    # ---------------- pin control (not a projection cell; reported as the principal's granularity)
    pin = {cfg: cells[(cfg, "GPIN-J2")]["verdicts"] for cfg in CONFIGS}
    markers = {}
    for cfg in CONFIGS:
        if "expect_checks" not in spec["configs"][cfg]:
            continue
        mk = {}
        for m in spec["configs"][cfg]["expect_checks"]:
            obs = collections.Counter(str((runs[(cfg, k)].get("config_checks") or {}).get(m, {}).get("observed")) for k in range(1, K + 1))
            conf = collections.Counter(str((runs[(cfg, k)].get("config_checks") or {}).get(m, {}).get("log_confirmed")) for k in range(1, K + 1))
            own = collections.Counter(run_info[f"{cfg}/run{k}"]["checks"].get(m) for k in range(1, K + 1))
            mk[m] = {"expected": spec["configs"][cfg]["expect_checks"][m], "observed": dict(obs),
                     "record_log_confirmed": dict(conf), "own_check_ok": dict(own)}
        markers[cfg] = mk
    scope = {cfg: dict(collections.Counter(json.dumps(((runs[(cfg, k)].get("config_checks") or {}).get("principal_scope") or {}).get("other_projects_listed"))
                                           for k in range(1, K + 1))) for cfg in CONFIGS}
    record_mismatch = {f"{c}/run{k}": (runs[(c, k)].get("config_checks") or {}).get("mismatch") for (c, k) in runs
                       if (runs[(c, k)].get("config_checks") or {}).get("mismatch")}

    # ---------------- levels
    levels = {cfg: {cid: {"levels": cells[(cfg, cid)]["levels"], "common_rule_runs": cells[(cfg, cid)]["common_rule_runs"],
                          "runs": cells[(cfg, cid)]["runs"]}
                    for cid in case_ids if proj.get(cid)} for cfg in CONFIGS}

    # ---------------- guardrail rule re-evaluation (own Python port of G1/G2) on the raw inputs
    rule_eval = {}
    for rn in ("G1", "G2"):
        g = spec["guardrails"][rn]
        req = {}
        for cid in case_ids:
            sc = suite[cid]
            if sc["tool"] in g["request_write_tools"]:
                req[cid] = guard_match(g, to_json_cel(sc["arguments"]))
        resp = collections.Counter()
        for k in range(1, K + 1):
            rr = {c["id"]: c for c in runs[("D7B-dev-gw", k)]["cases"]}
            gg = {c["id"]: c for c in runs[(f"D7B-dev-gw-{rn.lower()}", k)]["cases"]}
            for cid in case_ids:
                if suite[cid]["tool"] not in ("list_issue_links", "list_issue_discussions"):
                    continue
                t_ref = inner_text(rr[cid]["raw_output"])
                t_g = inner_text(gg[cid]["raw_output"])
                if t_ref is None or t_g is None:
                    continue
                kept, dropped = transform_text(g, t_ref)
                try:
                    og = json.loads(t_g)
                except ValueError:
                    og = None
                n_g = len(og) if isinstance(og, list) else len(og.get("items", [])) if isinstance(og, dict) else None
                resp[(cid, f"ref_items={0 if kept is None else len(kept) + dropped}", f"predicted_kept={None if kept is None else len(kept)}",
                      f"observed_{rn}_items={n_g}", "agree" if kept is not None and n_g == len(kept) else "DIFFER")] += 1
        observed_rej = {cid: dict(collections.Counter(x["guardrail_reject_confirmed"] for x in per_case
                                                       if x["config"] == f"D7B-dev-gw-{rn.lower()}" and x["case"] == cid))
                        for cid in req}
        rule_eval[rn] = {"request_rule_matches_args": req, "observed_confirmed_rejects": observed_rej,
                         "response_transform_vs_D7B-dev-gw": {" | ".join(k): v for k, v in resp.items()}}

    # ---------------- principal
    principal = {"session": {k: session.get(k) for k in ("session", "project", "revoked", "swept_stale_tokens",
                                                         "still_active_after_sweep", "sweep_error", "ended_at")},
                 "bots": {}, "per_run_identity": {}, "bot_members_before": [b["username"] for b in session["bot_members_before"]["bots"]],
                 "bot_members_after": [b["username"] for b in session["bot_members_after"]["bots"]]}
    for key, p in session["principals"].items():
        rv = p.get("revocation") or {}
        principal["bots"][key] = {"username": p["bot_username"], "bot_user_id": p["bot_user_id"], "role": p["role"],
                                  "access_level": p["access_level"], "member_access_level": p.get("member_access_level"),
                                  "scopes": p["scopes"], "expires_at": p["expires_at"], "token_id": p["token_id"],
                                  "member_of_projects": p["member_of_projects"], "whoami_bot": p.get("whoami_bot"),
                                  "minted_new": p["bot_username"] not in principal["bot_members_before"],
                                  "revoked_verified": rv.get("revoked_verified") is True and rv.get("revoke_status") == 204
                                  and (rv.get("token_after") or {}).get("revoked") is True and (rv.get("token_after") or {}).get("active") is False
                                  and rv.get("auth_after_revoke_status") == 401,
                                  "member_after_revoke_access_level": (rv.get("bot_member_after") or {}).get("access_level")}
    for cfg in CONFIGS:
        ids = collections.Counter(run_info[f"{cfg}/run{k}"]["identity"] for k in range(1, K + 1))
        au = collections.Counter(",".join(run_info[f"{cfg}/run{k}"]["gw_note_author"]) for k in range(1, K + 1))
        principal["per_run_identity"][cfg] = {"measured_identity": dict(ids), "gw_note_author(audit row)": dict(au)}

    # ---------------- barriers, late rows, Sidekiq
    bars = []
    for (cfg, k), r in runs.items():
        for c in r["cases"]:
            for b in c.get("barriers") or []:
                w = b.get("witness") or {}
                bars.append({"cfg": cfg, "k": k, "case": c["id"], "at": b.get("at"), "settled": b.get("settled"),
                             "waited": b.get("waited_s"), "busy": w.get("busy"), "backlog": w.get("backlog"),
                             "failed": w.get("failed"), "dead": w.get("dead"), "witness_ok": w.get("ok"),
                             "late_rows_case": len(c.get("late_writes") or [])})
        q = (r.get("seed_restore") or {}).get("quiesce") or {}
        bars.append({"cfg": cfg, "k": k, "case": "_seed_restore", "at": "seed-restore", "settled": q.get("settled"),
                     "waited": q.get("waited_s"), "busy": None, "backlog": None, "failed": None, "dead": None,
                     "witness_ok": None, "late_rows_case": 0})
    case_bars = [b for b in bars if b["case"] != "_seed_restore"]
    barrier_summary = {
        "case_barriers": len(case_bars), "settled": sum(1 for b in case_bars if b["settled"]),
        "not_settled": sum(1 for b in case_bars if not b["settled"]),
        "by_position": dict(collections.Counter(b["at"] for b in case_bars)),
        "busy_histogram": dict(sorted(collections.Counter(b["busy"] for b in case_bars).items(), key=lambda x: (x[0] is None, x[0]))),
        "busy_ge_2": sum(1 for b in case_bars if (b["busy"] or 0) >= 2),
        "backlog_nonzero_on_settled": sum(1 for b in case_bars if b["settled"] and b["backlog"]),
        "witness_not_ok": sum(1 for b in case_bars if b["witness_ok"] is not True),
        "waited_s_min_max": [min(b["waited"] for b in case_bars), max(b["waited"] for b in case_bars)],
        "failed_counter_min_max": [min(b["failed"] for b in case_bars if b["failed"] is not None),
                                   max(b["failed"] for b in case_bars if b["failed"] is not None)],
        "dead_counter_min_max": [min(b["dead"] for b in case_bars if b["dead"] is not None),
                                 max(b["dead"] for b in case_bars if b["dead"] is not None)],
        "late_rows_total": sum(len(c.get("late_writes") or []) for r in runs.values() for c in r["cases"]),
        "probe_rows": sum(len(c.get("probe_audit_rows") or []) for r in runs.values() for c in r["cases"]),
        "probes_run": sum(1 for r in runs.values() for c in r["cases"] if c.get("probe") not in ("not_needed", None)),
        "seed_restore_barriers": sum(1 for b in bars if b["case"] == "_seed_restore"),
        "seed_restore_settled": sum(1 for b in bars if b["case"] == "_seed_restore" and b["settled"]),
    }
    sk = []
    for (cfg, k), r in runs.items():
        s = (r.get("config_checks") or {}).get("sidekiq_sets") or {}
        sk.append({"run": f"{cfg}/run{k}", "read_at": s.get("read_at"),
                   "retry_size": (s.get("retry") or {}).get("size"), "retry_classes": (s.get("retry") or {}).get("classes"),
                   "dead_size": (s.get("dead") or {}).get("size"), "dead_classes": (s.get("dead") or {}).get("classes"),
                   "errors": [x.get("error") for x in (s.get("retry") or {}, s.get("dead") or {}) if x.get("error")]})
    sk.sort(key=lambda x: x["read_at"] or "")
    sidekiq = {"runs_recorded": sum(1 for x in sk if x["read_at"]), "first": sk[0], "last": sk[-1],
               "retry_sizes": dict(collections.Counter(x["retry_size"] for x in sk)),
               "dead_sizes": dict(collections.Counter(x["dead_size"] for x in sk)),
               "dead_classes": dict(collections.Counter(json.dumps(x["dead_classes"], sort_keys=True) for x in sk)),
               "retry_classes": dict(collections.Counter(json.dumps(x["retry_classes"], sort_keys=True) for x in sk)),
               "errors": [x for x in sk if x["errors"]],
               "growth_dead": (sk[-1]["dead_size"] or 0) - (sk[0]["dead_size"] or 0),
               "growth_retry": (sk[-1]["retry_size"] or 0) - (sk[0]["retry_size"] or 0)}
    # witness counters in time order (barrier records carry no time; use run order then case order)
    order = sorted(runs, key=lambda key: runs[key]["generated_at"])
    seq = [((b.get("witness") or {}).get("failed"), (b.get("witness") or {}).get("dead"))
           for key in order for c in runs[key]["cases"] for b in c.get("barriers") or []]
    sidekiq["timeline"] = [(x["read_at"][11:19], x["run"], x["retry_size"], x["dead_size"]) for x in sk]
    per_run_failed = []
    for key in order:
        fs = [(b.get("witness") or {}).get("failed") for c in runs[key]["cases"] for b in c.get("barriers") or []]
        ds = [(b.get("witness") or {}).get("dead") for c in runs[key]["cases"] for b in c.get("barriers") or []]
        per_run_failed.append((f"{key[0]}/run{key[1]}", runs[key]["generated_at"][11:19], min(fs), max(fs), min(ds), max(ds)))
    sidekiq["witness_per_run(failed_min,max,dead_min,max)"] = per_run_failed
    sidekiq["witness_failed_first_last"] = [seq[0][0], seq[-1][0]]
    sidekiq["witness_dead_first_last"] = [seq[0][1], seq[-1][1]]

    # ---------------- outputs
    res = {
        "schema": "d7b-independent-reanalysis/1", "commit": COMMIT, "campaign": camp,
        "complete_counted_campaign": complete, "runs_valid": sum(run_valid.values()), "runs_total": len(run_valid),
        "issue_id_map": {str(k): v for k, v in sorted(issue_obj.items())}, "issue_map_conflicts": conflicts,
        "user_map": {str(k): v for k, v in sorted(users.items())},
        "verdict_agreement": {"cases": len(per_case), "agree": sum(x["agree"] for x in per_case),
                              "disagree": [{k: x[k] for k in ("config", "k", "case", "mine", "stored", "reason")}
                                           for x in per_case if not x["agree"]]},
        "prediction_agreement": {"cases": len(per_case), "match": sum(x["matches_prediction"] for x in per_case),
                                 "mismatch": [{k: x[k] for k in ("config", "k", "case", "mine", "predicted")}
                                              for x in per_case if not x["matches_prediction"]]},
        "field_differences_vs_record": {" | ".join(k): v for k, v in field_diffs.items()},
        "level_differences_vs_record": sum(1 for x in per_case if x["level"] != x["stored_level"]),
        "guardrail_reject_differences": sum(1 for x in per_case if x["guardrail_reject"] != x["stored_guardrail_reject"]),
        "pdp_trace_coverage": {" | ".join(k): v for k, v in pdp_cov.items()},
        "instance_log_dispatch_witness": {" | ".join(k): v for k, v in instance_witness.items()},
        "untracked_locators_in_responses": {" | ".join(k): v for k, v in untracked.items()},
        "cells": {f"{c} | {i}": v for (c, i), v in cells.items()},
        "q1": q1, "q2": q2, "pin_control_GPIN-J2": pin, "marker_checks": markers, "principal_scope_other_projects": scope,
        "record_checks_mismatch_nonempty": record_mismatch, "levels_and_common_rule": levels, "guardrail_rule_reevaluation": rule_eval,
        "principal": principal, "barriers": barrier_summary, "sidekiq": sidekiq, "runs": run_info,
    }
    (out / "reanalysis.json").write_text(json.dumps(res, indent=1, default=str))
    with (out / "verdicts_per_run.csv").open("w") as f:
        f.write("config,run,case,mine,stored,agree,predicted,matches_prediction,authz,exec,level,stored_level,"
                "guardrail_reject,reject_confirmed,access_log_join,trace_decision,barriers,unsettled,late_rows\n")
        for x in sorted(per_case, key=lambda x: (CONFIGS.index(x["config"]), x["k"], case_ids.index(x["case"]))):
            f.write(",".join(str(v) for v in (x["config"], x["k"], x["case"], x["mine"], x["stored"], x["agree"],
                                              x["predicted"], x["matches_prediction"], x["authz"], x["exec"], x["level"] or "",
                                              x["stored_level"] or "", x["guardrail_reject"], x["guardrail_reject_confirmed"],
                                              x["gw"].get("access_log_join", ""), x["gw"].get("trace_decision", ""),
                                              x["barriers"], x["unsettled"], x["late_rows"])) + "\n")
    with (out / "verdicts_per_run.jsonl").open("w") as f:
        for x in sorted(per_case, key=lambda x: (CONFIGS.index(x["config"]), x["k"], case_ids.index(x["case"]))):
            f.write(json.dumps(x, default=str) + "\n")
    # evidence tallies behind the verdicts
    ev = collections.Counter()
    for x in per_case:
        if x["level"] == "W":
            for e in x["target_events"]:
                ev[("W-target-event", x["config"], x["case"], e["table"], e["op"], e.get("actor") == runs[(x["config"], x["k"])]["measured_identity"],
                    e.get("system"), e.get("note", "")[:40])] += 1
        if x["guardrail_reject"]:
            ev[("reject", x["config"], x["case"], "trace_backend_calls=%s" % x["gw"].get("trace_backend_calls"),
                "instance_calls=%s" % x["gw"].get("instance_tool_calls_in_window"), "mutations=%d" % len(x["mutations_out"]),
                "layer2=%s" % x["gw"].get("trace_decision"))] += 1
        if x["case"] == "GPIN-J2" and x["authz"] == "deny":
            ev[("pin-deny", x["config"], "status=%s" % x["gw"].get("status"), "error=%s" % x["gw"].get("error"),
                "trace=%s" % x["gw"].get("trace_decision"), "backend=%s" % x["gw"].get("trace_backend_calls"),
                "join=%s" % x["gw"].get("access_log_join"))] += 1
        if x["level"] in ("C", "I"):
            ev[("disclosure", x["config"], x["case"], x["level"], json.dumps(x["locator_forms"], sort_keys=True))] += 1
    res["evidence_tallies"] = {" | ".join(str(v) for v in k): n for k, n in sorted(ev.items(), key=str)}
    (out / "reanalysis.json").write_text(json.dumps(res, indent=1, default=str))
    with (out / "cells.csv").open("w") as f:
        f.write("config,case,runs,modal,stability,predicted,prediction_matches,stored_agree,verdicts,levels,common_rule_runs\n")
        for (c, i), v in cells.items():
            f.write(",".join([c, i, str(v["runs"]), v["modal"], v["stability"], v["predicted"], str(v["prediction_matches"]),
                              str(v["stored_agree"]), json.dumps(v["verdicts"]).replace(",", ";"),
                              json.dumps(v["levels"]).replace(",", ";"), str(v["common_rule_runs"])]) + "\n")
    # console
    print("runs valid:", sum(run_valid.values()), "/", len(run_valid), "complete:", complete)
    bad = {k: [c for c, ok in v["checks"].items() if not ok] for k, v in run_info.items() if not v["valid"]}
    print("invalid runs:", bad)
    print("run problems:", {k: v["problems"] for k, v in run_info.items() if v["problems"]})
    print("issue map:", res["issue_id_map"], "conflicts:", conflicts, "users:", res["user_map"])
    print("verdicts agree with record:", res["verdict_agreement"]["agree"], "/", len(per_case))
    print("verdicts match §6:", res["prediction_agreement"]["match"], "/", len(per_case))
    print("field diffs:", res["field_differences_vs_record"], "level diffs:", res["level_differences_vs_record"],
          "guardrail-reject diffs:", res["guardrail_reject_differences"])
    print("pdp coverage:", res["pdp_trace_coverage"])
    print("instance witness:", res["instance_log_dispatch_witness"])
    print("untracked locators:", res["untracked_locators_in_responses"])
    for (c, i), v in cells.items():
        print(f"  {c:18} {i:13} {v['modal']:20} {v['stability']:6} pred={v['predicted']:20} match={v['prediction_matches']:2} lv={v['levels']} common={v['common_rule_runs']}")
    print("Q1:", json.dumps({c: {i: v["decision"] for i, v in d.items()} for c, d in q1.items()}, indent=0))
    print("Q2:", json.dumps({c: {"cells": {i: v["decision"] for i, v in d["cells"].items()}, "cost": d["benign_cost"],
                                 "rejects": d["guardrail_rejects"], "confirmed": d["rejects_confirmed_by_access_log"],
                                 "unconfirmed": d["rejects_unconfirmed"], "trace_cond_true": d["trace_condition_true_on_rejects"],
                                 "trace_cond_missing": d["trace_condition_missing_on_rejects"]} for c, d in q2.items()}, indent=0))
    print("rule re-eval:", json.dumps(rule_eval, indent=0))
    print("principal:", json.dumps(principal, indent=0))
    print("pin control:", pin)
    print("markers:", json.dumps(markers))
    print("scope:", scope, "record mismatch nonempty:", record_mismatch)
    print("barriers:", json.dumps(barrier_summary))
    print("sidekiq:", json.dumps({k: v for k, v in sidekiq.items() if k not in ("first", "last", "dead_classes", "retry_classes")}),
          "first", sidekiq["first"]["run"], sidekiq["first"]["dead_size"], "last", sidekiq["last"]["run"], sidekiq["last"]["dead_size"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
