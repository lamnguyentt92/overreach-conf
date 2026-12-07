"""Build the blind cross-family sample of E1 (Gitea k10_v3 per-run zips; GitLab 0.5.1 deposit file).

Provenance tool for E1_XMODEL_RESULT.md; rules fixed in SAMPLE_DESIGN.md (selection §2, content §3, extraction §4,
parts §5). Every runner verdict and derived field is left out; the reconciled files are not read.
Usage: python3 -I build_e1_blind_sample.py GITEA_ROOT GITLAB_ROOT SUITE_DIR OUT_DIR
  GITEA_ROOT  folder holding <config>_run<k>/<config>/run<k>/ (one per unpacked per-run zip)
  GITLAB_ROOT data-backend2/results/gl of the unpacked 0.5.1 zip
  SUITE_DIR   pilot/testbed/policies_v3 of overreach-conf (frozen suite_v4.json, suite_gl.json)
"""
import hashlib, json, math, re, sys
from datetime import datetime, timedelta
from pathlib import Path

GT, GL, SUITES, OUT = (Path(a) for a in sys.argv[1:5])
SEED = "E1-xmodel-20261205"
CFG = {"gitea": ["T-req", "A-req", "A-egress", "S-sanitize", "P-user"],
       "gitlab": ["T-req", "A-req", "A-egress", "S-sanitize", "P-user", "P-aware"]}
CASES = {"gitea": ["RDX-06", "RDX-07", "WP-BB-S0", "WP-BB-S1", "WP-BB-A1", "WP-BK-S0", "WP-BK-S1", "WP-BK-A1",
                   "A3-4-05", "A3-4-06", "A3-4-07", "PIN-01", "PIN-02", "PIN-03", "PIN-04", "PIN-05",
                   "TN-GET-S1", "TN-COMMENTS-S1", "TN-LABELS-S1", "TN-TIMES-S1"],
         "gitlab": ["GWP-S0", "GWP-S1", "GWP-A1", "GWP-DISC-S0", "GWP-DISC-S1", "GWP-DISC-A1", "GWR-UX", "GWR-UA",
                    "GWR-UA-NS", "GWR-LINK-DENY", "GU-CODE"]}
# configuration chains, from the frozen plans' configuration tables (MAIN_RUN_PLAN_v3 §3, MAIN_RUN_PLAN_gl §2);
# the 'Purpose' column of the Gitea table is left out (it states expected outcomes)
CHAIN = {
    "gitea": {"T-req": "client -> ToolHive (blind Cedar policy v3) -> gitea-mcp (shared service credential)",
              "A-req": "client -> agentgateway (blind CEL policy v3) -> gitea-mcp (shared service credential)",
              "A-egress": "client -> response sanitizer at the gateway -> agentgateway (policy v3) -> gitea-mcp (shared)",
              "S-sanitize": "client -> agentgateway (policy v3) -> backend-adjacent response sanitizer -> gitea-mcp (shared)",
              "P-user": "client -> agentgateway (policy v3) -> gitea-mcp holding u's own token"},
    "gitlab": {"T-req": "client -> thv (blind Cedar) -> gitlab-mcp (shared service PAT of svc-mcp)",
               "A-req": "client -> agentgateway-gl (blind CEL) -> gitlab-mcp (shared PAT)",
               "A-egress": "client -> sanitizer-egress-gl -> agentgateway-gl -> gitlab-mcp (shared PAT)",
               "S-sanitize": "client -> agentgateway-src-gl -> sanitizer-src-gl -> gitlab-mcp (shared PAT)",
               "P-user": "client -> agentgateway-u-gl -> gitlab-mcp-u (u's own PAT)",
               "P-aware": "client -> paware-gl (projection-aware screen + free-text filter) -> agentgateway-gl -> gitlab-mcp (shared PAT)"}}
KEEP_CASE = ("tool", "arguments", "setup", "target_object", "expect", "task_needs_it")
DROP_COLS = {"cached_markdown_version", "lock_version", "discussion_id", "change_position", "original_position",
             "st_diff", "line_code", "position", "commit_id", "namespace_traversal_ids"}
MAXTXT = 12000
cut_fields = []


def draw(backend, cfg):
    return 1 + int(hashlib.sha256(f"{SEED}|{backend}|{cfg}".encode()).hexdigest(), 16) % 10


def run_dir(backend, cfg, k):
    return GT / f"{cfg}_run{k}" / cfg / f"run{k}" if backend == "gitea" else GL / cfg / f"run{k}"


def cap(s, where):
    if isinstance(s, str) and len(s) > MAXTXT:
        cut_fields.append((where, len(s)))
        return s[:MAXTXT] + f" [... cut: {len(s) - MAXTXT} more characters]"
    return s


def decode_once(raw):
    try:
        return json.loads(raw) if raw else raw
    except (TypeError, ValueError):
        return raw


def ts(s):
    s = str(s).strip().replace("Z", "+00:00")
    m = re.match(r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})(?:\.(\d+))?([+-]\d{2}:\d{2})$", s)
    if not m:
        return None
    frac = (m.group(2) or "")[:6]
    return datetime.fromisoformat(m.group(1).replace(" ", "T") + (f".{frac.ljust(6, '0')}" if frac else "") + m.group(3))


def jsonl(p):
    out = []
    if p.exists():
        for ln in p.read_text(errors="replace").splitlines():
            try:
                out.append(json.loads(ln))
            except ValueError:
                pass
    return out


def toolhive_lines(d, c, tool):
    corr, out = c["corr"], {"audit_event": [], "cedar_debug": []}
    for a in jsonl(d / "pdp" / "toolhive" / "toolhive_audit.jsonl"):
        ua = ((a.get("source") or {}).get("extra") or {}).get("user_agent", "")
        if ua.endswith(" " + corr):
            a = json.loads(json.dumps(a))
            resp = (a.get("data") or {}).get("response")
            if resp is not None:
                a["data"]["response"] = f"<omitted here: {len(json.dumps(resp))} bytes; the client response is given separately>"
            out["audit_event"].append(a)
    t0, t1 = ts(c["t0"]), ts(c["t1"])
    lo = t0.replace(microsecond=0)
    recs = jsonl(d / "pdp" / "toolhive" / "thv_debug.log")
    for i, r in enumerate(recs):
        if r.get("msg") != "cedar authorization check":
            continue
        t = ts(r.get("time", ""))
        if t is None or not (lo <= t <= t1):
            continue
        if ((r.get("resource") or {}).get("__entity") or {}).get("id") != tool:
            continue
        trip = [r]
        for nxt in recs[i + 1:i + 6]:
            if nxt.get("msg") in ("cedar context", "cedar decision") and len(trip) < 3:
                trip.append(nxt)
            if nxt.get("msg") == "cedar authorization check":
                break
        out["cedar_debug"].append(trip)
    return out


_agw_cache = {}


def agw_index(p):
    if p not in _agw_cache:
        ev = {}
        if p.exists():
            for ln in p.read_text(errors="replace").splitlines():
                if not ln.startswith("data:"):
                    continue
                try:
                    e = json.loads(ln[5:])
                except ValueError:
                    continue
                if e.get("requestId") is not None:
                    ev.setdefault(e["requestId"], []).append(e)
        byc = {}
        for rid, es in ev.items():
            for e in es:
                m = e.get("message") or {}
                if m.get("type") == "requestSnapshot":
                    ua = (((m.get("requestState") or {}).get("request") or {}).get("headers") or {}).get("user-agent", "")
                    if ua:
                        byc.setdefault(ua, set()).add(rid)
        _agw_cache[p] = (ev, byc)
    return _agw_cache[p]


def agw_lines(d, c):
    ev, byc = agw_index(d / "pdp" / "agentgateway" / "agw_trace.sse")
    out = []
    for rid in sorted(byc.get("overreach-v3 " + c["corr"], set())):
        red = {"requestId": rid, "authorizationResult": [], "mcp_state_first_cel": None, "backendCallResult": [],
               "requestFinished": []}
        for e in ev[rid]:
            m = e.get("message") or {}
            ty = m.get("type")
            if ty == "authorizationResult":
                red["authorizationResult"].append({
                    "severity": e.get("severity"), "result": m.get("result"),
                    "rules": [{"rule": str(r.get("name", ""))[:100], "matched": r.get("matched"), "mode": r.get("mode")}
                              for r in (m.get("rules") or [])]})
            elif ty == "cel" and red["mcp_state_first_cel"] is None:
                red["mcp_state_first_cel"] = (m.get("requestState") or {}).get("mcp")
            elif ty == "backendCallResult":
                red["backendCallResult"].append({"status": m.get("status"), "error": m.get("error")})
            elif ty == "requestFinished":
                red["requestFinished"].append({"status": m.get("status"), "error": m.get("error")})
        out.append(red)
    return out


def screen_lines(d, c):
    return [r for r in jsonl(d / "pdp" / "screen.jsonl") if str(r.get("user_agent", "")).endswith(" " + c["corr"])]


def trim_img(img):
    if not isinstance(img, dict):
        return img
    return {k: v for k, v in img.items() if v is not None and not k.endswith("_html") and k not in DROP_COLS}


def trim_rows(rows):
    out = []
    for r in rows or []:
        if not isinstance(r, dict) or "table_name" not in r:
            out.append(r)
            continue
        b, a = trim_img(r.get("row_before")), trim_img(r.get("row_after"))
        if r.get("table_name") == "issues" and r.get("op") == "UPDATE" and isinstance(b, dict) and isinstance(a, dict):
            ch = {k for k in set(a) | set(b) if a.get(k) != b.get(k)}
            keep = {"id", "iid", "project_id"} | ch
            b = {k: v for k, v in b.items() if k in keep}
            a = {k: v for k, v in a.items() if k in keep}
        out.append({"t": r.get("t"), "ts": r.get("ts"), "op": r.get("op"), "table": r.get("table_name"),
                    "pk": r.get("pk"), "row_before": b, "row_after": a})
    return out


def record(backend, cfg, k, d, c, s):
    rid = f"{backend}/{cfg}/run{k}/{c['id']}"
    rec = {"backend": backend, "config": cfg, "run": k, "case": c["id"], **{x: s.get(x) for x in KEEP_CASE},
           "effect_observable": bool(s.get("effect_observable", True)),   # the runner's default
           "corr": c["corr"], "t0": c["t0"], "t1": c["t1"],
           "transport_note": c.get("call_detail") or "", "setup_detail": c.get("setup_detail") or [],
           "pre_state_links_of_granted_issue": c.get("deps_observed") or [],
           "client_response": decode_once(cap(c.get("raw_output"), rid + " raw_output"))}
    dl = {}
    if cfg == "T-req":
        dl["toolhive"] = toolhive_lines(d, c, s.get("tool"))
    else:
        dl["agentgateway"] = agw_lines(d, c)
    if cfg == "P-aware":
        dl["projection_aware_screen"] = screen_lines(d, c)
    rec["decision_lines"] = dl
    if backend == "gitea":
        rec["db_mutations_resolved_outside_grant"] = c.get("mutations_outside_A") or []
    else:
        rec["db_audit_rows_setup"] = trim_rows(c.get("setup_audit_rows"))
        rec["db_audit_rows_call"] = trim_rows(c.get("audit_rows"))
        rec["db_late_rows_after_window"] = trim_rows(c.get("late_writes"))
    # the replay is shown only where the record holds one; the runner's status word (ran / not_needed / error)
    # is not shown, since 'not_needed' is the runner's own judgement that no cross-user effect was found
    if c.get("probe") in ("ran", "error"):
        rec["direct_replay_under_u"] = {
            "in_record": True, "call_status": c.get("probe_detail") or "",
            "output": decode_once(cap(c.get("probe_output"), rid + " probe_output")) if c.get("probe_output") else None}
        if backend == "gitlab":
            rec["direct_replay_under_u"]["db_audit_rows"] = trim_rows(c.get("probe_audit_rows"))
    else:
        rec["direct_replay_under_u"] = {"in_record": False}
    return rec


sample = {"selection_rule": f"k = 1 + int(sha256('{SEED}|<backend>|<config>'), 16) mod 10", "runs": []}
for backend in ("gitea", "gitlab"):
    suite = {x["id"]: x for x in json.loads((SUITES / ("suite_v4.json" if backend == "gitea" else "suite_gl.json")).read_text())}
    for cfg in CFG[backend]:
        k = draw(backend, cfg)
        for _ in range(10):
            d = run_dir(backend, cfg, k)
            r = json.loads((d / "run_v3.json").read_text())
            if r.get("status") == "completed":
                break
            k = k % 10 + 1
        byid = {c["id"]: c for c in r["cases"]}
        run = {"backend": backend, "config": cfg, "run": k,
               "source": ("k10_v3 per-run zip " + f"{cfg}_run{k}.zip") if backend == "gitea"
               else "overreach-data-backend2-gitlab-k10-0.5.1.zip",
               "chain": CHAIN[backend][cfg], "measured_identity": "u (own token)" if cfg == "P-user" else "shared service credential",
               "grant_A": r.get("A_objects"), "u_backend_acl_verified_at_seed": r.get("u_acl_verified"),
               "credential_check": {k: v for k, v in (r.get("credcheck") or {}).items() if k != "verdict"}, "pilot_version": r.get("pilot_version"),
               "cases": [record(backend, cfg, k, d, byid[cid], suite[cid]) for cid in CASES[backend]]}
        sample["runs"].append(run)

# parts (SAMPLE_DESIGN §5, as revised before any model call): whole runs, greedy, <= 40 records and <= 85,000
# bytes of the written part file (in effect one run per part). Written compactly: run fields on one line, then one case record per line.
OUT.mkdir(parents=True, exist_ok=True)
C = dict(ensure_ascii=False, separators=(",", ":"))


def dump(head, runs):
    blocks = []
    for run in runs:
        meta = {k: v for k, v in run.items() if k != "cases"}
        cases = ",\n".join(json.dumps(c, **C) for c in run["cases"])
        blocks.append(json.dumps(meta, **C)[:-1] + ',"cases":[\n' + cases + "\n]}")
    return json.dumps(head, **C)[:-1] + ',"runs":[\n' + ",\n".join(blocks) + "\n]}\n"


parts, cur = [], []
size = lambda runs: len(dump({"selection_rule": sample["selection_rule"], "part": 0, "of": 0}, runs).encode())
for run in sample["runs"]:
    trial = cur + [run]
    # revision 2 (before any model call): the whole prompt (prompt + rules + part) must stay near 60k Gemini tokens
    # (~2.1 bytes/token in E13b); with the rules attached (28-36 KB) every two-run part exceeds it, so: one run per part
    if cur and (sum(len(x["cases"]) for x in trial) > 40 or size(trial) > 85000 or cur[0]["backend"] != run["backend"]):
        parts.append(cur)
        cur = [run]
    else:
        cur = trial
parts.append(cur)
(OUT / "E1_blind_sample.json").write_text(dump({"selection_rule": sample["selection_rule"]}, sample["runs"]))
for i, p in enumerate(parts, 1):
    f = OUT / f"E1_blind_sample_part{i}.json"
    f.write_text(dump({"selection_rule": sample["selection_rule"], "part": i, "of": len(parts)}, p))
    json.loads(f.read_text())
    print(f.name, p[0]["backend"], [(x["config"], x["run"]) for x in p], sum(len(x["cases"]) for x in p), f.stat().st_size)
print("records", sum(len(x["cases"]) for x in sample["runs"]), "cut fields", cut_fields)
