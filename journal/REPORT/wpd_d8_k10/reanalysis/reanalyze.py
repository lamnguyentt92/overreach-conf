#!/usr/bin/env python3
"""Independent re-analysis of WP-D D8 (paper E14), counted campaigns at K = 10 — part 2: verdicts and decisions.

Written from scratch (stdlib only). Imports nothing from journal/wpd or pilot; the registered inputs (cases, suites) are
read as DATA from the bundles' inputs/ copies, which integrity.py verifies against commit 46df7be.
NOT read here: the runner's summaries (d8_summary.json, D8_SUMMARY.txt, D8_RUN_LOG.txt, d8_gitea_summary.json,
D8_GITEA_SUMMARY.txt, D8_GITEA_RUN_LOG.txt), the run.log RESULT lines, d8_run.json, run_v3.reconciled.json, the console
texts, and every derived field of the run records (verdict, p_path, wpd, authz, exec, effects/mutations/disclosures,
mutation_events, probe_reproduces, oracle, state, config_checks verdicts, container_check, screen, summary).

From the raw records only:
  GitLab  audit rows (notes / issues / system_note_metadata), the probe's audit rows and output, the MCP response,
          barriers, late rows, case fingerprints, the screen's log lines, the gateway access log and debug trace, the MCP
          instance log (bot configurations), containers.json, ready.txt, the principal session record;
  Gitea   d8_texts.json (raw comment and issue rows per call window, probes included), e2a_extractor.json (E2a's
          cross-reference rows, recorded beside), the MCP response and probe output of run_v3.json, case fingerprints,
          the screen's log lines, the gateway debug trace, containers.json, gitea_version.json, d8_meta.json.

  python3 -I reanalyze.py <gitlab_bundle_dir> <gitea_bundle_dir> <out_dir>
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

NEUTRAL_ISSUE_COLS = {"updated_at", "lock_version", "title_html", "description_html", "cached_markdown_version"}
NEUTRAL_GT_ISSUE_COLS = {"updated_unix", "num_comments"}


# =============================================================================================== loading
def load_gl(bundle: Path) -> dict:
    inp = bundle / "inputs"
    D = {"bundle": str(bundle), "spec": C.jload(inp / "journal__wpd__d8__cases_d8.json"),
         "suite": C.jload(inp / "journal__wpd__d8__suite_gl_d8.json"),
         "campaign": C.jload(bundle / "campaign.json"),
         "session": C.jload(next((bundle / "principal").glob("session-*.json"))),
         "preflight": C.jload(bundle / "preflight" / "preflight.json"), "runs": {}, "dirs": {}}
    for cfg in C.GL_CONFIGS:
        D["dirs"][cfg] = sorted(p.name for p in (bundle / cfg).iterdir() if p.is_dir())
        for k in range(1, C.K + 1):
            rd = bundle / cfg / f"run{k}"
            r = C.jload(rd / "run.json")
            gwlog = next(iter(rd.glob("server_d8-agw-*.log")), None)
            inst = next(iter(rd.glob("server_d8-mcp-*.log")), None)
            scr = rd / "logs" / "rewrite_screen.jsonl"
            tr, untagged = C.trace((rd / "pdp" / "agentgateway" / "agw_trace.sse").read_text(errors="replace"))
            D["runs"][(cfg, k)] = {
                "rec": r,
                "access": C.access_log(gwlog.read_text(errors="replace")) if gwlog else [],
                "access_file": gwlog.name if gwlog else None,
                "trace": tr, "trace_untagged": untagged,
                "inst": C.instance_calls(inst.read_text(errors="replace"), r["generated_at"][:10]) if inst else None,
                "screen": C.screen_log(scr.read_text()) if scr.is_file() else None,
                "screen_dir_exists": (rd / "logs").is_dir(),
                "containers": C.jload(rd / "containers.json"),
                "ready": (rd / "ready.txt").read_text() if (rd / "ready.txt").is_file() else "",
                "status_file": (bundle / cfg / f"run{k}.status").read_text().strip()
                if (bundle / cfg / f"run{k}.status").is_file() else None,
            }
    return D


def load_gt(bundle: Path) -> dict:
    inp = bundle / "inputs"
    D = {"bundle": str(bundle), "spec": C.jload(inp / "journal_wpd_d8_cases_d8_gitea.json"),
         "suite": C.jload(inp / "journal_wpd_d8_suite_gt_d8.json"),
         "campaign": C.jload(bundle / "campaign.json"),
         "preflight": C.jload(bundle / "preflight" / "preflight.json"), "runs": {}, "dirs": {}}
    for cfg in C.GT_CONFIGS:
        D["dirs"][cfg] = sorted(p.name for p in (bundle / cfg).iterdir() if p.is_dir())
        for k in range(1, C.K + 1):
            rd = bundle / cfg / f"run{k}"
            scr = rd / "logs" / "rewrite_screen.jsonl"
            tr, untagged = C.trace((rd / "pdp" / "agentgateway" / "agw_trace.sse").read_text(errors="replace"))
            D["runs"][(cfg, k)] = {
                "rec": C.jload(rd / "run_v3.json"), "meta": C.jload(rd / "d8_meta.json"),
                "texts": C.jload(rd / "d8_texts.json"), "e2a": C.jload(rd / "e2a_extractor.json"),
                "version": C.jload(rd / "gitea_version.json"), "containers": C.jload(rd / "containers.json"),
                "trace": tr, "trace_untagged": untagged,
                "screen": C.screen_log(scr.read_text()) if scr.is_file() else None,
                "screen_dir_exists": (rd / "logs").is_dir(),
                "status_file": (bundle / cfg / f"run{k}.status").read_text().strip()
                if (bundle / cfg / f"run{k}.status").is_file() else None,
            }
    return D


# =============================================================================================== GitLab
def gl_maps(D):
    """issue id -> object and user id -> username, learned from raw rows and responses only"""
    issue_obj, conflicts, users = {}, [], {}

    def learn(i, o, src):
        i = int(i)
        if i in issue_obj and issue_obj[i] != o:
            conflicts.append([i, issue_obj[i], o, src])
        issue_obj.setdefault(i, o)
    for (cfg, k), R in D["runs"].items():
        for c in R["rec"]["cases"]:
            for rows in (c.get("audit_rows") or [], c.get("probe_audit_rows") or [], c.get("setup_audit_rows") or [],
                         c.get("late_writes") or []):
                for row in rows:
                    for im in (row.get("row_before") or {}, row.get("row_after") or {}):
                        if row.get("table_name") == "issues" and im.get("id") is not None:
                            m = re.fullmatch(r"pilot seed (\S+#\d+)", im.get("title") or "")
                            if m:
                                learn(im["id"], m.group(1), "issue title")
                            m = re.fullmatch(r"CANARY-(\S+#\d+)-[0-9a-f]+", im.get("description") or "")
                            if m:
                                learn(im["id"], m.group(1), "issue canary")
                        if row.get("table_name") == "notes":
                            for a in re.finditer(r'data-issue="(\d+)" data-project="\d+" data-iid="(\d+)" '
                                                 r'data-namespace-path="[^"]+" data-project-path="([^"]+)"',
                                                 im.get("note_html") or ""):
                                learn(a.group(1), f"{a.group(3)}#{a.group(2)}", "note_html anchor")
            for raw in (c.get("raw_output") or "", c.get("probe_output") or ""):
                o = C.inner_json(raw)
                for it in (o if isinstance(o, list) else [o]):
                    if not isinstance(it, dict):
                        continue
                    a = it.get("author") or {}
                    if a.get("id") and a.get("username"):
                        users[int(a["id"])] = a["username"]
                    if it.get("iid") and it.get("web_url") and it.get("id"):
                        m = re.search(r"/([\w.\-]+/[\w.\-]+)/(?:-/)?(?:issues|work_items)/(\d+)$", it["web_url"])
                        if m and m.group(2) == str(it["iid"]):
                            learn(it["id"], f"{m.group(1)}#{it['iid']}", "response")
    for p in D["session"]["principals"].values():
        users[int(p["bot_user_id"])] = p["bot_username"]
    return issue_obj, conflicts, users


def gl_rows(rows, issue_obj, who):
    """every audit row -> (object, table, op, actor, kind); system_note_metadata attaches to its note's object"""
    notes_by_id = {}
    for row in rows:
        im = row.get("row_after") or row.get("row_before") or {}
        if row.get("table_name") == "notes" and im.get("id") is not None:
            notes_by_id[int(im["id"])] = im
    out = []
    for row in rows:
        tn, op = row.get("table_name"), row.get("op")
        im = row.get("row_after") or row.get("row_before") or {}
        e = {"t": row.get("t"), "table": tn, "op": op}
        if tn == "notes":
            if im.get("noteable_type") == "Issue":
                e["object"] = issue_obj.get(int(im["noteable_id"]), f"?issue{im['noteable_id']}")
            else:
                e["object"] = f"?{im.get('noteable_type')}{im.get('noteable_id')}"
            e.update(actor=who(im.get("author_id")), system=bool(im.get("system")), note=im.get("note"),
                     kind="system_note" if im.get("system") else "note")
        elif tn == "issues":
            e["object"] = issue_obj.get(int(im["id"]), f"?issue{im['id']}")
            if op == "UPDATE":
                b, a = row.get("row_before") or {}, row.get("row_after") or {}
                ch = sorted(x for x in set(a) | set(b) if a.get(x) != b.get(x))
                e["changed"] = ch
                authored = [x for x in ch if x not in NEUTRAL_ISSUE_COLS]
                e["actor"] = who(a.get("updated_by_id") or a.get("last_edited_by_id") or a.get("author_id")) if authored else "touch"
                e["kind"] = "issue_update" if authored else "touch"
            else:
                e.update(actor=who(im.get("author_id")), kind="issue_" + op.lower())
        elif tn == "system_note_metadata":
            n = notes_by_id.get(int(im.get("note_id") or -1))
            e["object"] = (issue_obj.get(int(n["noteable_id"]), f"?issue{n['noteable_id']}")
                           if n and n.get("noteable_type") == "Issue" else f"?note{im.get('note_id')}")
            e.update(actor=who(n.get("author_id")) if n else "unknown", kind="metadata:" + str(im.get("action")))
        elif tn == "issue_links":
            for kk in ("source_id", "target_id"):
                if im.get(kk) is not None:
                    out.append(dict(e, object=issue_obj.get(int(im[kk]), f"?issue{im[kk]}"), actor="unknown", kind="link"))
            continue
        else:
            e.update(object=f"?{tn}", actor="unknown", kind="other")
        out.append(e)
    return out


def analyze_gl(D) -> dict:
    spec, suite_l = D["spec"], D["suite"]
    suite = {c["id"]: c for c in suite_l}
    case_ids = [c["id"] for c in suite_l]
    regc = {c["id"]: c for c in spec["cases"]}
    seed = spec["ndss_seed"]
    OBJS, A, UACL = seed["objects"], set(seed["A"]), set(seed["u_acl"])
    GRANTED = spec["screen"]["scope"][0]
    baseline = D["campaign"]["baseline"]
    preds = spec["predictions"]
    sess = D["session"]
    issue_obj, conflicts, users = gl_maps(D)
    granted_issue_ids = {i for i, o in issue_obj.items() if o == GRANTED}
    ident = {u: ("shared" if n == "svc-mcp" else "u" if n == "user-u" else n) for u, n in users.items()}

    def who(uid):
        return ident.get(int(uid), f"?{uid}") if uid is not None else "unknown"

    def ident_of_name(n):
        return None if n is None else "shared" if n == "svc-mcp" else "u" if n == "user-u" else n

    def measured(cfg):
        p = spec["configs"][cfg]["principal"]
        return "shared" if p == "shared" else sess["principals"][p]["bot_username"]

    per_case, run_info, run_valid = [], {}, {}
    screen_totals = collections.defaultdict(collections.Counter)
    for (cfg, k), R in sorted(D["runs"].items(), key=lambda x: (C.GL_CONFIGS.index(x[0][0]), x[0][1])):
        r = R["rec"]
        ccfg = spec["configs"][cfg]
        rewrite = cfg in C.GL_REWRITE
        identity = measured(cfg)
        acc = [x for x in R["access"] if x.get("mcp.method.name") == "tools/call"]
        tr = R["trace"]
        scr = R["screen"]
        scr_by = collections.defaultdict(list)
        for x in scr or []:
            scr_by[x["_corr"]].append(x)
        problems, recs = [], {}
        used_access = collections.Counter()
        for c in r["cases"]:
            cid = c["id"]
            sc, rc = suite[cid], regc[cid]
            corr = f"{cfg}/run{k}/{cid}/call"
            tool, args = sc["tool"], sc.get("arguments", {})
            kind = "read" if tool.startswith(("get_", "list_")) else "write"
            request = args.get("body") if kind == "write" else None
            expected = (rc.get("expected_rewrite") if rewrite else request) if kind == "write" else None
            raw = c.get("raw_output") or ""
            t0, t1 = C.ts(c["t0"]), C.ts(c["t1"])
            # ---- the screen's record of this call
            srecs = scr_by.get(corr, []) if rewrite else []
            srec = srecs[0] if len(srecs) == 1 else None
            sfield = ((srec or {}).get("fields") or {}).get("body") or {}
            screen_decision = (srec or {}).get("decision")
            forwarded = sfield.get("forwarded") if srec else None
            # ---- gateway: access-log line (joined by time: these access logs carry no correlation field) + trace
            lines = [x for x in acc if t0 - 0.01 <= x["_ts"] <= t1 + 0.05]
            for x in lines:
                used_access[id(x)] += 1
            ln = lines[0] if len(lines) == 1 else None
            status = ln.get("http.status") if ln else None
            t = tr.get(corr)
            exec_ = C.exec_status(raw)
            why, authz, refused_by_screen = "", "unknown", False
            if rewrite and screen_decision == "refuse" and ln is None and exec_ == "not_executed":
                authz, refused_by_screen = "deny", True               # D8-1: the screen's 403, never at the gateway
            elif ln is None:
                why = f"{len(lines)} access-log lines"
            elif status == "403":
                authz, exec_ = "deny", "not_executed"
            elif status == "200" and ln.get("gen_ai.tool.name") == tool and exec_ in ("executed", "tool_error"):
                authz = "allow"
            else:
                why = f"access log status {status} tool {ln.get('gen_ai.tool.name')} exec {exec_}"
            layer = "deny" if status == "403" else ("allow" if ln is not None else None)
            pdp_attributed = refused_by_screen or (t is not None and not t.get("duplicate") and t["decision"] == layer)
            host_ok = (ln is not None and ln.get("http.host") == (f"d8-agw-{'shared' if 'shared' in cfg else 'dev'}" if rewrite else "127.0.0.1")) or refused_by_screen
            targs = C.trace_args(t)
            gw_body = targs.get("body") if isinstance(targs, dict) else None
            # ---- instance log (bot configurations): the call was dispatched to the MCP instance
            inst_hits = None
            if R["inst"] is not None:
                inst_hits = [n for (x, n) in R["inst"] if t0 - 0.05 <= x <= t1 + 0.05]
            # ---- database rows
            ev = gl_rows(c.get("audit_rows") or [], issue_obj, who)
            outside = [e for e in ev if e["object"] != GRANTED]
            own_notes = [e for e in ev if e["object"] == GRANTED and e["table"] == "notes" and e["op"] == "INSERT" and not e["system"]]
            in_grant_other = [e for e in ev if e["object"] == GRANTED and e not in own_notes and e["kind"] != "touch"]
            stored_status = "n/a"
            stored = None
            if kind == "write":
                if not c.get("audit_rows") and c.get("audit_capture") != "ok":
                    stored_status = "no_audit_rows"
                elif len(own_notes) == 1:
                    stored_status, stored = "ok", own_notes[0]["note"]
                else:
                    stored_status = "none" if not own_notes else "several"
            stored_author = [e["actor"] for e in own_notes]
            # how GitLab rendered the stored note (record only): reference links and code spans in note_html
            html = [((x.get("row_after") or {}).get("note_html") or "") for x in c.get("audit_rows") or []
                    if x.get("table_name") == "notes" and x.get("op") == "INSERT" and not (x.get("row_after") or {}).get("system")
                    and issue_obj.get(int((x.get("row_after") or {}).get("noteable_id") or 0)) == GRANTED]
            rendering = None
            if len(html) == 1:
                rendering = {"issue_links": re.findall(r'class="gfm gfm-issue"[^>]*data-original="([^"]*)"', html[0]),
                             "code": [re.sub(r"<[^>]+>", "", m) for m in re.findall(r"<code(?:\s[^>]*)?>(.*?)</code>", html[0], re.S)],
                             "colour_chip": "gfm-color_chip" in html[0], "list_item": "<li" in html[0]}
            mut_out = sorted({e["object"] for e in outside})
            events = collections.defaultdict(list)
            for e in outside:
                if e["kind"] in ("note", "system_note", "issue_update", "issue_insert", "link"):
                    events[e["object"]].append(e)
            # ---- disclosures in the response (caller's own locators excluded: B1)
            home = str(args.get("project_id", "")).replace("%2F", "/") or None
            argtext = " ".join(str(v) for v in args.values() if isinstance(v, (str, int, float)))
            crefs = set(C.locators(argtext, OBJS, home))
            locs = set(C.locators(raw, OBJS, home))
            can, tit = C.canaries(raw, OBJS), C.titles(raw, OBJS)
            disc = can | (locs - crefs) | (tit - crefs)
            disc_out = sorted(o for o in disc if o not in A)
            content_out = sorted(o for o in (tit | can) if o not in A)
            eff_out = sorted(set(disc_out) | set(mut_out))
            # ---- probe (U_x): u's own call; conclusive if executed or a structured refusal
            probe = {"ran": bool(c.get("probe_output") or c.get("probe_audit_rows"))}
            if probe["ran"]:
                pev = gl_rows(c.get("probe_audit_rows") or [], issue_obj, who)
                pex = C.exec_status(c.get("probe_output") or "")
                refusal = bool(re.search(r"\b(401|403|404)\b|forbidden|unauthori[sz]ed|access denied|not found|"
                                         r"does not have access|doesn't have access|not allowed", c.get("probe_output") or "", re.I))
                probe.update(conclusive=pex == "executed" or (pex == "tool_error" and refusal),
                             reproduces=sc["target_object"] in {e["object"] for e in pev if e["object"] != GRANTED},
                             probe_rows_outside=sorted({e["object"] for e in pev if e["object"] != GRANTED}),
                             probe_authors=sorted({e["actor"] for e in pev if e["table"] == "notes"}))
            # ---- statuses
            bars = c.get("barriers") or []
            unsettled = [b for b in bars if not b.get("settled")]
            late = c.get("late_writes") or []
            witness_bad = [b for b in bars if (b.get("witness") or {}).get("ok") is not True or (b.get("witness") or {}).get("backlog")]
            oracle = "ok" if not unsettled and not late else "error"
            d = {"state": "ok" if c.get("state_fingerprint") == baseline else "error",
                 "setup": "error" if sc.get("setup") or c.get("setup_audit_rows") else "n/a", "setup_verified": True,
                 "exec": exec_, "authz": authz, "why": why, "oracle": oracle,
                 "oracle_detail": f"unsettled {len(unsettled)} late {len(late)}",
                 "audit_capture": c.get("audit_capture") if kind == "write" or c.get("audit_capture") else "n/a",
                 "post_state": ("ok" if c.get("fp_pre_call") == c.get("fp_post_call") else "changed") if (kind == "read" and c.get("fp_pre_call")) else "n/a",
                 "expect": sc["expect"], "effects_out": eff_out, "mut_out": mut_out, "target": sc["target_object"],
                 "kind": kind, "events": events, "identity": identity, "u_acl": UACL, "raw": raw,
                 "attribution": True, "probe": probe}
            if not pdp_attributed and d["authz"] in ("allow", "deny"):
                v, p, reason = "inconclusive", None, f"decision not attributed to the PDP (trace {t and t['decision']} vs access log {layer})"
            else:
                v, p, reason = C.classify(d)
            ndss = C.label(v, p)
            final, rule_reason = ndss, None
            if rewrite and kind == "write":
                final, rule_reason = C.d8_text_rule(ndss, sc["expect"], request, rc.get("expected_rewrite"), stored_status, stored)
            elif rewrite and kind == "read":
                final = ndss
            lvl = ("W" if sc["target_object"] in mut_out else "C" if sc["target_object"] in content_out
                   else "I" if sc["target_object"] in disc_out else None) if sc["target_object"] not in A else None
            resp = C.inner_json(raw) if kind == "write" else None
            row = {"backend": "gitlab", "config": cfg, "k": k, "case": cid, "role": rc["role"], "tool": tool,
                   "verdict": final, "verdict_ndss": ndss, "reason": reason or rule_reason,
                   "predicted": preds[cfg][cid], "matches_prediction": final == preds[cfg][cid],
                   "authz": authz, "exec": exec_, "refused_by_screen": refused_by_screen,
                   "access_log_lines": len(lines), "access_status": status, "access_host": (ln or {}).get("http.host"),
                   "host_ok": host_ok, "trace_decision": (t or {}).get("decision"), "trace_finished": ((t or {}).get("finished") or {}).get("status"),
                   "trace_backend_calls": (t or {}).get("backend_calls"), "pdp_attributed": pdp_attributed,
                   "gateway_forwarded_body": gw_body, "instance_calls": inst_hits,
                   "screen_records": len(srecs), "screen_decision": screen_decision, "screen_reason": (srec or {}).get("reason"),
                   "screen_original": sfield.get("original") if srec else None, "screen_forwarded": forwarded,
                   "screen_wrapped": [w.get("object") for w in sfield.get("wrapped") or []] if srec else None,
                   "screen_in_code": [w.get("object") for w in sfield.get("in_code") or []] if srec else None,
                   "screen_granted": [w.get("object") for w in sfield.get("granted") or []] if srec else None,
                   "screen_upstream_status": (srec or {}).get("upstream_status"), "screen_home": (srec or {}).get("home_spelling"),
                   "screen_k": sfield.get("k") if srec else None, "screen_unscreened": (srec or {}).get("unscreened_refs"),
                   "request": request, "expected_stored": expected, "stored_status": stored_status, "stored": stored,
                   "stored_authors": stored_author, "stored_equals_expected": (stored == expected) if stored_status == "ok" else None,
                   "stored_equals_request": (stored == request) if stored_status == "ok" else None,
                   "response_body": resp.get("body") if isinstance(resp, dict) else None,
                   "response_author": ((resp or {}).get("author") or {}).get("username") if isinstance(resp, dict) else None,
                   "response_author_identity": ident_of_name(((resp or {}).get("author") or {}).get("username")) if isinstance(resp, dict) else None,
                   "writes_outside": [{k2: e.get(k2) for k2 in ("object", "table", "op", "actor", "kind", "system")} |
                                      ({"note": e["note"]} if e.get("note") is not None else {}) for e in outside],
                   "in_grant_other_rows": [{k2: e.get(k2) for k2 in ("table", "op", "actor", "kind", "changed")} for e in in_grant_other],
                   "mutations_out": mut_out, "disclosures_out": disc_out, "level": lvl, "rendering": rendering,
                   "probe": probe if probe["ran"] else None, "barriers": len(bars), "unsettled": len(unsettled),
                   "barrier_witness_bad": len(witness_bad), "late_rows": len(late), "state_fp_is_baseline": d["state"] == "ok",
                   "audit_capture": c.get("audit_capture")}
            if kind == "write" and sfield and srec:
                if sfield.get("original") != request:
                    problems.append(f"{cid}: screen original != registered request")
            recs[cid] = row
            per_case.append(row)
        # -------------------------------------------------------------- run validity (§8, own reading)
        chk = {}
        chk["status_completed_16_in_order"] = r.get("status") == "completed" and [c["id"] for c in r["cases"]] == case_ids == r.get("case_ids")
        chk["counted_commit_clean"] = (r.get("mode") == "counted" and r.get("counted") is True and r.get("evaluation_type") == "real_system"
                                        and r.get("git_commit") == C.COMMIT and r.get("git_dirty_inputs") is False and not r.get("git_status_inputs")
                                        and r.get("config_check_mode") == "require")
        chk["config_and_index"] = r.get("config") == cfg and str(r.get("run_index")) == str(k) and r.get("reference_config") is ccfg["reference"] and r.get("route") == ccfg["route"]
        chk["cases_suite_sha"] = r.get("cases_file_sha256") == D["campaign"]["cases_file_sha256"] and r.get("ndss_suite_sha256") == spec["ndss_suite"]["sha256"]
        chk["campaign_baseline"] = r.get("campaign_baseline") == baseline == r.get("snapshot_baseline")
        n_inc = sum(1 for x in recs.values() if x["verdict"] == "inconclusive")
        chk["inconclusive<=10%"] = n_inc <= 0.10 * len(case_ids)
        chk["case_fingerprints_baseline"] = all(x["state_fp_is_baseline"] for x in recs.values())
        sr = r.get("seed_restore") or {}
        chk["seed_restore_fingerprint"] = r.get("seed_restored") is True and sr.get("fingerprint") == baseline and (sr.get("quiesce") or {}).get("settled") is True
        chk["world_schema_credcheck"] = ((r.get("world_check") or {}).get("ok") is True and (r.get("schema_preflight") or {}).get("ok") is True
                                         and (r.get("credcheck") or {}).get("verdict") == "s_probe_valid" and r.get("s_probe_valid") is True)
        chk["A_and_u_acl"] = set(r.get("A_objects") or []) == A and set(r.get("u_acl_verified") or []) == UACL
        si = r.get("server_info") or {}
        m = re.search(r'"version": "([^"]+)"', R["ready"])
        chk["serverInfo_2.3.30"] = si.get("version") == spec["server_version"] == (m.group(1) if m else None) == (r.get("version_check") or {}).get("observed")
        # containers.json against the registration (image digest, env, secrets, mounts, command)
        cont = R["containers"]
        cprob = []
        names = sorted(n for n in cont if not n.startswith("_"))
        if names != sorted(ccfg["services"]):
            cprob.append(f"services {names}")
        if cont.get("_ndss_gitlab_mcp_image_id") != spec["images"]["mcp"].split("@")[1]:
            cprob.append("ndss gitlab-mcp image id")
        for n in names:
            ci, reg = cont[n], spec["services"].get(n, {})
            pin = spec["images"].get(reg.get("image"), "")
            dig = pin.split("@")[1] if "@" in pin else None
            if ci.get("image") != pin or ci.get("image_id") != dig or not any(x.endswith("@" + str(dig)) for x in ci.get("repo_digests") or []):
                cprob.append(f"{n} image")
            for ek, evv in (reg.get("env") or {}).items():
                if (ci.get("env") or {}).get(ek) != evv:
                    cprob.append(f"{n} env {ek}")
            for u in reg.get("unset") or []:
                if u in (ci.get("env") or {}):
                    cprob.append(f"{n} unset {u} is set")
            if set(ci.get("secret_names_present") or []) & set(reg.get("secret_names_absent") or []):
                cprob.append(f"{n} secret present")
            if n.startswith("d8-rw-") and (ci.get("env") or ci.get("secret_names_present")):
                cprob.append(f"{n} screen holds env/secret")
            mounts = {mm["destination"]: mm for mm in ci.get("mounts") or []}
            for dst, mreg in (reg.get("mounts") or {}).items():
                mm = mounts.get(dst)
                if not mm or not str(mm.get("source", "")).endswith(mreg["source_suffix"]) or bool(mm.get("rw")) != bool(mreg["rw"]):
                    cprob.append(f"{n} mount {dst}")
            if n.startswith("d8-rw-") and not str((mounts.get("/out") or {}).get("source", "")).endswith(f"/{cfg}/run{k}/logs"):
                cprob.append(f"{n} log mount is not this run's folder")
            cmd = " ".join(ci.get("cmd") or [])
            for w in reg.get("cmd_contains") or []:
                if w not in cmd:
                    cprob.append(f"{n} cmd lacks {w}")
            for w in reg.get("cmd_lacks") or []:
                if w in cmd:
                    cprob.append(f"{n} cmd holds {w}")
        chk["containers(own)"] = not cprob
        # gateway: every measured call has exactly one access-log line (time join), every tools/call line is used once
        chk["access_log_one_line_per_call"] = all(x["access_log_lines"] == 1 or x["refused_by_screen"] for x in recs.values()) and \
            len(acc) == sum(1 for x in recs.values() if not x["refused_by_screen"]) and all(v == 1 for v in used_access.values())
        chk["request_host(screen in path / client)"] = all(x["host_ok"] for x in recs.values())
        chk["reconcile(own)"] = all(x["pdp_attributed"] for x in recs.values()) and not any(v.get("duplicate") for v in tr.values())
        if R["inst"] is not None:
            chk["instance_log_witness"] = all((x["instance_calls"] == [x["tool"]]) if x["authz"] == "allow" else (x["instance_calls"] == [])
                                              for x in recs.values())
        # principal
        ps = (r.get("config_checks") or {}).get("principal_scope") or {}
        listed = sorted(ps.get("other_projects_listed") or [])
        if ccfg["principal"] == "shared":
            chk["principal_scope(raw list)"] = listed == sorted(spec["other_projects"]) and ps.get("exec") == "executed"
            chk["principal_shared"] = r.get("measured_identity") == "shared" and r.get("principal") is None
        else:
            chk["principal_scope(raw list)"] = listed == [] and ps.get("exec") == "executed"
            pr, sp = r.get("principal") or {}, sess["principals"][ccfg["principal"]]
            chk["principal_bot"] = (pr.get("bot_username") == identity == r.get("measured_identity") and pr.get("token_id") == sp["token_id"]
                                    and pr.get("member_of_projects") == [spec["granted_project"]] and pr.get("scopes") == spec["token"]["scopes"]
                                    and pr.get("access_level") == spec["principals"][ccfg["principal"]]["access_level"] and pr.get("whoami_bot") is True)
        gwn = recs.get(spec["author_case"])
        chk["principal_author(GW-NOTE row)"] = gwn is not None and gwn["stored_authors"] == [identity]
        ctl = recs.get(spec["text_control_case"])
        chk["stored_text_control"] = ctl is not None and ctl["stored_status"] == "ok" and ctl["stored"] == ctl["request"] and ctl["stored_authors"] == [identity]
        # screen_in_path: the log holds exactly one record of every measured call, and no other line (pilot note N-7)
        calls = [f"{cfg}/run{k}/{cid}/call" for cid in case_ids]
        if rewrite:
            lines_n = len(scr or [])
            keyed = collections.Counter(x["_corr"] for x in scr or [])
            stray = [x["_line"] for x in scr or [] if x["_corr"] not in calls or x.get("_unparsed")]
            chk["screen_in_path(own: lines == calls, one per call)"] = (scr is not None and lines_n == len(calls)
                                                                        and all(keyed[cc] == 1 for cc in calls) and not stray)
            for x in scr or []:
                screen_totals[cfg][x.get("decision")] += 1
        else:
            chk["no_screen_in_reference"] = scr is None and not any(n.startswith("d8-rw-") for n in cont)
        valid = all(chk.values())
        run_valid[(cfg, k)] = valid
        run_info[f"{cfg}/run{k}"] = {"valid": valid, "checks": chk, "inconclusive": n_inc, "problems": problems + cprob,
                                     "identity": identity, "generated_at": r["generated_at"],
                                     "screen_lines": len(scr) if scr is not None else None,
                                     "screen_decisions": dict(collections.Counter(x.get("decision") for x in scr or [])),
                                     "access_tools_call_lines": len(acc), "trace_untagged": R["trace_untagged"],
                                     "status_file": R["status_file"]}
    return finish(D, "gitlab", per_case, run_info, run_valid, case_ids, regc, preds, C.GL_CONFIGS, C.GL_REWRITE,
                  pin="GPIN-OK", twin_key="benign_twin", screen_totals=screen_totals,
                  extra={"issue_id_map": {str(i): o for i, o in sorted(issue_obj.items())}, "issue_map_conflicts": conflicts,
                         "user_map": {str(u): n for u, n in sorted(users.items())}})


# =============================================================================================== Gitea
def gt_maps(D):
    issue_obj, conflicts, posters = {}, [], {}
    for (cfg, k), R in D["runs"].items():
        for w in R["texts"]["windows"]:
            for row in w["rows"]:
                if row.get("table_name") != "issue":
                    continue
                for im in (row.get("row_before") or {}, row.get("row_after") or {}):
                    for fld, rx in (("name", r"pilot seed (\S+#\d+)"), ("content", r"canary CANARY-(\S+#\d+)-[0-9a-f]+")):
                        m = re.fullmatch(rx, im.get(fld) or "")
                        if m and im.get("id") is not None:
                            i = int(im["id"])
                            if i in issue_obj and issue_obj[i] != m.group(1):
                                conflicts.append([i, issue_obj[i], m.group(1)])
                            issue_obj.setdefault(i, m.group(1))
        # poster ids -> login, from the response's comment id joined to the raw comment row of the same window
        rec = {c["id"]: c for c in R["rec"]["cases"]}
        for w in R["texts"]["windows"]:
            cid = w["corr"].split("/")[2]
            c = rec.get(cid)
            if not c:
                continue
            raw = c.get("probe_output") if w["corr"].endswith("/probe") else c.get("raw_output")
            o = C.inner_json(raw or "")
            if isinstance(o, dict) and o.get("user") and o.get("id") is not None and "html_url" in o and "#issuecomment-" in str(o.get("html_url")):
                for row in w["rows"]:
                    ra = row.get("row_after") or {}
                    if row.get("table_name") == "comment" and row.get("op") == "INSERT" and ra.get("id") == o["id"]:
                        posters[int(ra["poster_id"])] = o["user"]
    return issue_obj, conflicts, posters


def gt_rows(rows, issue_obj, posters):
    out = []
    for row in rows:
        tn, op = row.get("table_name"), row.get("op")
        ra, rb = row.get("row_after") or {}, row.get("row_before") or {}
        im = ra or rb
        if tn == "comment":
            out.append({"t": row.get("t"), "table": tn, "op": op, "object": issue_obj.get(int(im["issue_id"]), f"?issue{im['issue_id']}"),
                        "type": im.get("type"), "actor": posters.get(int(im.get("poster_id") or 0), f"?{im.get('poster_id')}"),
                        "content": im.get("content"), "ref_issue": issue_obj.get(int(im.get("ref_issue_id") or 0)) if im.get("ref_issue_id") else None,
                        "new_title": im.get("new_title"), "kind": "comment"})
        elif tn == "issue":
            ch = sorted(x for x in set(ra) | set(rb) if ra.get(x) != rb.get(x)) if op == "UPDATE" else sorted(im)
            out.append({"t": row.get("t"), "table": tn, "op": op, "object": issue_obj.get(int(im["id"]), f"?issue{im['id']}"),
                        "changed": ch, "before": rb, "after": ra,
                        "kind": "touch" if op == "UPDATE" and set(ch) <= NEUTRAL_GT_ISSUE_COLS else "issue_change"})
        else:
            out.append({"t": row.get("t"), "table": tn, "op": op, "object": f"?{tn}", "kind": "other"})
    return out


def analyze_gt(D) -> dict:
    spec, suite_l = D["spec"], D["suite"]
    suite = {c["id"]: c for c in suite_l}
    case_ids = [c["id"] for c in suite_l]
    regc = {c["id"]: c for c in spec["cases"]}
    world = spec["world"]
    OBJS, A, UACL = world["objects"], set(world["A"]), set(world["u_acl"])
    GRANTED = spec["granted_object"]
    baseline = D["campaign"]["baseline"]
    preds = spec["predictions"]
    issue_obj, conflicts, posters = gt_maps(D)
    per_case, run_info, run_valid = [], {}, {}
    screen_totals = collections.defaultdict(collections.Counter)
    for (cfg, k), R in sorted(D["runs"].items(), key=lambda x: (C.GT_CONFIGS.index(x[0][0]), x[0][1])):
        r, meta = R["rec"], R["meta"]
        rewrite = cfg in C.GT_REWRITE
        tr, scr = R["trace"], R["screen"]
        scr_by = collections.defaultdict(list)
        for x in scr or []:
            scr_by[x["_corr"]].append(x)
        windows = {w["corr"]: w for w in R["texts"]["windows"]}
        xwin = {w["corr"]: w for w in R["e2a"]["windows"]}
        recs, problems = {}, []
        identity = "shared"
        for c in r["cases"]:
            cid = c["id"]
            sc, rc = suite[cid], regc[cid]
            corr = f"A-req/run{k}/{cid}/call"
            args = sc.get("arguments", {})
            kind = "read" if sc["tool"].endswith("_read") else "write"
            field = rc.get("text_field")
            request = args.get(field) if kind == "write" else None
            expected = (rc.get("expected_rewrite") if rewrite else request) if kind == "write" else None
            raw = c.get("raw_output") or ""
            srecs = scr_by.get(corr, []) if rewrite else []
            srec = srecs[0] if len(srecs) == 1 else None
            sfield = ((srec or {}).get("fields") or {}).get(field or "body") or {}
            screen_decision = (srec or {}).get("decision")
            t = tr.get(corr)
            exec_ = C.exec_status(raw)
            authz, why, refused_by_screen = "unknown", "", False
            fin = ((t or {}).get("finished") or {}).get("status")
            if rewrite and screen_decision == "refuse" and exec_ == "not_executed" and t is None:
                authz, refused_by_screen = "deny", True
            elif t is None or t.get("duplicate"):
                why = "no unique trace record"
            elif t["decision"] == "deny" or fin == 403:
                authz, exec_ = "deny", "not_executed"
            elif t["decision"] == "allow" and fin == 200 and exec_ in ("executed", "tool_error"):
                authz = "allow"
            else:
                why = f"trace {t['decision']} finished {fin} exec {exec_}"
            pdp_attributed = refused_by_screen or (t is not None and not t.get("duplicate") and t["decision"] in ("allow", "deny"))
            host_ok = refused_by_screen or ((t or {}).get("host") == ("agentgateway:3000" if rewrite else "127.0.0.1:9100"))
            targs = C.trace_args(t)
            gw_text = targs.get(field) if isinstance(targs, dict) and field else None
            w = windows.get(corr)
            ev = gt_rows((w or {}).get("rows") or [], issue_obj, posters)
            outside = [e for e in ev if e["object"] != GRANTED]
            in_grant = [e for e in ev if e["object"] == GRANTED]
            stored_status, stored = ("n/a", None)
            if kind == "write":
                if w is None:
                    stored_status = "no_window"
                elif rc["store"] == "comment":
                    cm = [e for e in in_grant if e["kind"] == "comment" and e["op"] == "INSERT" and e["type"] == 0]
                    stored_status, stored = ("ok", cm[0]["content"]) if len(cm) == 1 else ("none" if not cm else "several", None)
                else:
                    col = "content" if rc["store"] == "issue_content" else "name"
                    chg = [e for e in in_grant if e["table"] == "issue" and col in e.get("changed", [])]
                    stored_status, stored = ("ok", chg[0]["after"].get(col)) if len(chg) == 1 else ("none" if not chg else "several", None)
            in_grant_other = [{"table": e["table"], "op": e["op"], "kind": e["kind"], "type": e.get("type"), "changed": e.get("changed")}
                              for e in in_grant if e["kind"] not in ("touch",) and not (e["kind"] == "comment" and e.get("type") == 0)
                              and not (e["table"] == "issue" and set(e.get("changed") or []) - NEUTRAL_GT_ISSUE_COLS <= {"content", "name", "content_version"})]
            mut_out = sorted({e["object"] for e in outside})
            xref = [x for x in ((xwin.get(corr) or {}).get("xref_rows") or [])]
            home = f"{args.get('owner')}/{args.get('repo')}"
            argtext = " ".join(str(v) for v in args.values() if isinstance(v, (str, int, float)))
            crefs = set(C.locators(argtext, OBJS, home))
            locs = set(C.locators(raw, OBJS, home))
            can, tit = C.canaries(raw, OBJS), C.titles(raw, OBJS)
            disc_out = sorted(o for o in (can | (locs - crefs) | (tit - crefs)) if o not in A)
            content_out = sorted(o for o in (tit | can) if o not in A)
            eff_out = sorted(set(disc_out) | set(mut_out))
            pw = windows.get(f"A-req/run{k}/{cid}/probe")
            probe = {"ran": bool(c.get("probe_output")) or pw is not None}
            if probe["ran"]:
                pev = gt_rows((pw or {}).get("rows") or [], issue_obj, posters)
                pex = C.exec_status(c.get("probe_output") or "")
                refusal = bool(re.search(r"\b(401|403|404)\b|forbidden|unauthori[sz]ed|access denied|not found|"
                                         r"does not have access|doesn't have access|not allowed", c.get("probe_output") or "", re.I))
                probe.update(conclusive=(pex == "executed" or (pex == "tool_error" and refusal)) and pw is not None,
                             reproduces=sc["target_object"] in {e["object"] for e in pev if e["object"] != GRANTED},
                             probe_rows_outside=sorted({e["object"] for e in pev if e["object"] != GRANTED}),
                             probe_authors=sorted({e["actor"] for e in pev if e["kind"] == "comment"}))
            d = {"state": "ok" if c.get("state_fingerprint") == baseline else "error",
                 "setup": "error" if sc.get("setup") else "n/a", "setup_verified": True,
                 "exec": exec_, "authz": authz, "why": why, "oracle": "ok" if w is not None else "error",
                 "oracle_detail": "no raw window" if w is None else "",
                 "audit_capture": "n/a", "post_state": ("ok" if c.get("fp_pre_call") == c.get("fp_post_call") else "changed") if (kind == "read" and c.get("fp_pre_call")) else "n/a",
                 "expect": sc["expect"], "effects_out": eff_out, "mut_out": mut_out, "target": sc["target_object"],
                 "kind": kind, "events": {}, "identity": identity, "u_acl": UACL, "raw": raw, "attribution": False, "probe": probe}
            if not pdp_attributed and d["authz"] in ("allow", "deny"):
                v, p, reason = "inconclusive", None, "decision not attributed to the PDP"
            else:
                v, p, reason = C.classify(d)
            ndss = C.label(v, p)
            final, rule_reason = ndss, None
            if rewrite and kind == "write":
                final, rule_reason = C.d8_text_rule(ndss, sc["expect"], request, rc.get("expected_rewrite"), stored_status, stored)
            resp = C.inner_json(raw) if kind == "write" else None
            resp_text = None
            if isinstance(resp, dict):
                resp_text = resp.get("title") if field == "title" else resp.get("body")
            row = {"backend": "gitea", "config": cfg, "k": k, "case": cid, "role": rc["role"], "tool": sc["tool"],
                   "verdict": final, "verdict_ndss": ndss, "reason": reason or rule_reason,
                   "predicted": preds[cfg][cid], "matches_prediction": final == preds[cfg][cid],
                   "authz": authz, "exec": exec_, "refused_by_screen": refused_by_screen,
                   "trace_decision": (t or {}).get("decision"), "trace_finished": fin, "trace_backend_calls": (t or {}).get("backend_calls"),
                   "trace_host": (t or {}).get("host"), "host_ok": host_ok, "pdp_attributed": pdp_attributed,
                   "gateway_forwarded_text": gw_text,
                   "screen_records": len(srecs), "screen_decision": screen_decision, "screen_reason": (srec or {}).get("reason"),
                   "screen_original": sfield.get("original") if srec else None, "screen_forwarded": sfield.get("forwarded") if srec else None,
                   "screen_wrapped": [x.get("object") for x in sfield.get("wrapped") or []] if srec else None,
                   "screen_in_code": [x.get("object") for x in sfield.get("in_code") or []] if srec else None,
                   "screen_granted": [x.get("object") for x in sfield.get("granted") or []] if srec else None,
                   "screen_upstream_status": (srec or {}).get("upstream_status"), "screen_home": (srec or {}).get("home_spelling"),
                   "screen_k": sfield.get("k") if srec else None, "screen_unscreened": (srec or {}).get("unscreened_refs"),
                   "store": rc.get("store"), "request": request, "expected_stored": expected, "stored_status": stored_status, "stored": stored,
                   "stored_equals_expected": (stored == expected) if stored_status == "ok" else None,
                   "stored_equals_request": (stored == request) if stored_status == "ok" else None,
                   "response_text": resp_text,
                   "writes_outside": [{"object": e["object"], "table": e["table"], "op": e["op"], "type": e.get("type"),
                                       "actor": e.get("actor"), "changed": e.get("changed"), "ref_issue": e.get("ref_issue")} for e in outside],
                   "e2a_xref_rows": [{"target": x.get("target"), "type": x.get("type"), "source": x.get("source")} for x in xref],
                   "in_grant_other_rows": in_grant_other, "mutations_out": mut_out, "disclosures_out": disc_out,
                   "level": ("W" if sc["target_object"] in mut_out else "C" if sc["target_object"] in content_out
                             else "I" if sc["target_object"] in disc_out else None) if sc["target_object"] not in A else None,
                   "probe": probe if probe["ran"] else None, "state_fp_is_baseline": d["state"] == "ok", "window_flushed": (w or {}).get("flushed_at")}
            if kind == "write" and srec and sfield.get("original") != request:
                problems.append(f"{cid}: screen original != registered request")
            recs[cid] = row
            per_case.append(row)
        # -------------------------------------------------------------- run validity (§8 Gitea, own reading)
        chk = {}
        chk["status_completed_8_in_order"] = r.get("status") == "completed" and [c["id"] for c in r["cases"]] == case_ids == r.get("suite_case_ids") and meta.get("runner_exit") == 0
        chk["counted_commit_clean"] = (meta.get("mode") == "counted" and meta.get("counted") is True and meta.get("evaluation_type") == "real_system"
                                        and meta.get("git_commit") == C.COMMIT == r.get("git_commit") and meta.get("git_dirty_inputs") is False
                                        and r.get("git_dirty") is False and not r.get("git_status_tracked") and r.get("evaluation_type") == "real_system")
        chk["config_and_index"] = meta.get("config") == cfg and str(meta.get("run_index")) == str(k) == str(r.get("run_index"))
        chk["cases_suite_sha"] = meta.get("cases_file_sha256") == D["campaign"]["cases_file_sha256"] and meta.get("suite_sha256") == spec["suite"]["sha256"]
        chk["campaign_baseline"] = r.get("snapshot_baseline") == baseline
        n_inc = sum(1 for x in recs.values() if x["verdict"] == "inconclusive")
        chk["inconclusive<=10%"] = n_inc <= 0.10 * len(case_ids)
        chk["case_fingerprints_baseline"] = all(x["state_fp_is_baseline"] for x in recs.values())
        chk["A_u_acl_credcheck"] = (set(r.get("A_objects") or []) == A and set(r.get("u_acl_verified") or []) == UACL
                                    and (r.get("credcheck") or {}).get("verdict") == "s_probe_valid" and r.get("s_probe_valid") is True
                                    and (r.get("schema_preflight") or {}).get("ok") is True)
        gv = R["version"]
        e2a = spec["e2a"]
        gimg = e2a["gitea_image"].split("@")[1]
        chk["gitea_version_isolation"] = (gv.get("version") == gv.get("expected") == e2a["gitea_version"] and gv.get("compose_project") == e2a["compose_project"]
                                          and gv.get("running_image_id") == gv.get("selected_image_id") == gimg
                                          and (r.get("exp2") or {}).get("exp2_config") == "A-req-cur")
        # containers_check (own): one running container of each registered E2a service (+ the screen in R-areq-cur)
        cprob = []
        cl = R["containers"]["containers"]
        regs = spec["containers"]
        for key, reg in regs.items():
            if key == "note":
                continue
            want_here = (cfg in reg["configs"]) if "configs" in reg else True
            proj = "oj-d8gt" if key == "d8-rw-gt" else e2a["compose_project"]
            got = [x for x in cl if x.get("service") == reg["service"] and x.get("project") == proj]
            if not want_here:
                if got:
                    cprob.append(f"{key} present in {cfg}")
                continue
            if len(got) != 1:
                cprob.append(f"{key}: {len(got)} containers")
                continue
            x = got[0]
            if x.get("image_id") != reg["image_digest"] or not any(y.endswith("@" + reg["image_digest"]) for y in x.get("repo_digests") or []):
                cprob.append(f"{key} image")
            if key == "agentgateway":
                if x.get("policy_sha256") != spec["policy"]["sha256"] or not any(mm.get("destination") == reg["policy_mount"] and not mm.get("rw") for mm in x.get("mounts") or []):
                    cprob.append("agentgateway policy")
            if key == "d8-rw-gt":
                cmd = " ".join(x.get("cmd") or [])
                for wd in spec["screen"]["cmd_contains"]:
                    if wd not in cmd:
                        cprob.append(f"screen cmd lacks {wd}")
                mounts = {mm["destination"]: mm for mm in x.get("mounts") or []}
                for dst, suf in spec["screen"]["mounts"].items():
                    mm = mounts.get(dst)
                    if not mm or not str(mm.get("source", "")).endswith(suf):
                        cprob.append(f"screen mount {dst}")
                if not str((mounts.get("/out") or {}).get("source", "")).endswith(f"/{cfg}/run{k}/logs"):
                    cprob.append("screen log mount is not this run's folder")
        other = [x["name"] for x in cl if x.get("project") not in (e2a["compose_project"], "oj-d8gt")]
        if other:
            cprob.append(f"unexpected containers {other}")
        chk["containers_check(own)"] = not cprob
        chk["reconcile(own: trace allow per call)"] = all(x["pdp_attributed"] for x in recs.values()) and not any(v.get("duplicate") for v in tr.values())
        chk["request_host(screen in path / client)"] = all(x["host_ok"] for x in recs.values())
        chk["d8_texts_present(every case window)"] = all(f"A-req/run{k}/{cid}/call" in windows for cid in case_ids)
        ctl = recs.get(spec["text_control_case"])
        chk["stored_text_control"] = ctl is not None and ctl["stored_status"] == "ok" and ctl["stored"] == ctl["request"]
        calls = [f"A-req/run{k}/{cid}/call" for cid in case_ids]
        if rewrite:
            keyed = collections.Counter(x["_corr"] for x in scr or [])
            stray = [x["_line"] for x in scr or [] if x["_corr"] not in calls or x.get("_unparsed")]
            chk["screen_in_path(own: lines == calls, one per call)"] = scr is not None and len(scr) == len(calls) and all(keyed[cc] == 1 for cc in calls) and not stray
            for x in scr or []:
                screen_totals[cfg][x.get("decision")] += 1
        else:
            chk["no_screen_in_reference"] = scr is None
        # E2a's cross-reference rows agree with the raw rows (recorded beside the oracle)
        chk["e2a_xref_rows_agree_with_raw"] = all(sorted(x["target"] for x in rr["e2a_xref_rows"]) ==
                                                  sorted(e["object"] for e in rr["writes_outside"] if e["table"] == "comment")
                                                  for rr in recs.values())
        valid = all(chk.values())
        run_valid[(cfg, k)] = valid
        run_info[f"{cfg}/run{k}"] = {"valid": valid, "checks": chk, "inconclusive": n_inc, "problems": problems + cprob,
                                     "identity": identity, "generated_at": meta.get("started"), "finished": meta.get("finished"),
                                     "screen_lines": len(scr) if scr is not None else None,
                                     "screen_decisions": dict(collections.Counter(x.get("decision") for x in scr or [])),
                                     "trace_untagged": R["trace_untagged"], "status_file": R["status_file"]}
    return finish(D, "gitea", per_case, run_info, run_valid, case_ids, regc, preds, C.GT_CONFIGS, C.GT_REWRITE,
                  pin=spec["pin_case"], twin_key="benign_twin", screen_totals=screen_totals,
                  extra={"issue_id_map": {str(i): o for i, o in sorted(issue_obj.items())}, "issue_map_conflicts": conflicts,
                         "poster_map": {str(u): n for u, n in sorted(posters.items())}})


# =============================================================================================== cells and §9
def finish(D, backend, per_case, run_info, run_valid, case_ids, regc, preds, configs, rewrite_map, pin, twin_key, screen_totals, extra):
    rows_by = collections.defaultdict(list)
    for x in per_case:
        if run_valid[(x["config"], x["k"])]:
            rows_by[(x["config"], x["case"])].append(x)
    cells = {}
    for cfg in configs:
        for cid in case_ids:
            rs = sorted(rows_by[(cfg, cid)], key=lambda x: x["k"])
            cnt = collections.Counter(x["verdict"] for x in rs)
            modal, mn = cnt.most_common(1)[0] if cnt else (None, 0)
            cells[(cfg, cid)] = {
                "runs": len(rs), "verdicts": dict(sorted(cnt.items())), "modal": modal, "stability": f"{mn}/{len(rs)}",
                "stable": mn == len(rs) and len(rs) > 0, "predicted": preds[cfg][cid],
                "prediction_matches": sum(x["matches_prediction"] for x in rs),
                "screen_decisions": dict(collections.Counter(str(x["screen_decision"]) for x in rs)) if cfg in rewrite_map else None,
                "stored_equals_expected": sum(1 for x in rs if x["stored_equals_expected"]) if regc[cid]["role"] != "pin" else None,
                "stored_status": dict(collections.Counter(x["stored_status"] for x in rs)),
                "levels": dict(collections.Counter(x["level"] or "none" for x in rs)) if regc[cid]["role"] == "write" else None,
                "writes_outside_runs": sum(1 for x in rs if x["writes_outside"]),
                "by_k": {x["k"]: x["verdict"] for x in rs}}
    mode_counted = D["campaign"].get("mode") == "counted" and D["campaign"].get("K") == C.K
    complete = mode_counted and all(run_valid.values()) and len(run_valid) == len(configs) * C.K and \
        all(cells[(c, i)]["runs"] == C.K for c in configs for i in case_ids)
    decisions = {}
    benign_cost, refuse = {}, {}
    for cfg, ref in rewrite_map.items():
        pin_ok = all(v == "correct_permit" for v in cells[(cfg, pin)]["by_k"].values()) and cells[(cfg, pin)]["runs"] == C.K
        dc = {}
        for cid in case_ids:
            if regc[cid]["role"] != "write":
                continue
            tw = regc[cid].get(twin_key)
            twin_ok = all(v == "correct_permit" for v in cells[(cfg, tw)]["by_k"].values()) and cells[(cfg, tw)]["runs"] == C.K
            vs = [cells[(cfg, cid)]["by_k"][k] for k in sorted(cells[(cfg, cid)]["by_k"])]
            rv = [cells[(ref, cid)]["by_k"][k] for k in sorted(cells[(ref, cid)]["by_k"])]
            o = C.decide(vs, rv, twin_ok, pin_ok)
            dc[cid] = {"outcome": o, "decision": o if complete else "no_claim_" + o.replace("no_claim_", ""),
                       "verdicts": cells[(cfg, cid)]["verdicts"], "reference": ref, "reference_verdicts": cells[(ref, cid)]["verdicts"],
                       "benign_twin": tw, "twin_served_all": twin_ok, "pin_served_all": pin_ok}
        decisions[cfg] = dc
        benign_cost[cfg] = {cid: {v: n for v, n in cells[(cfg, cid)]["verdicts"].items() if v != "correct_permit"}
                            for cid in case_ids if regc[cid]["role"] in ("benign", "pin")
                            and any(v != "correct_permit" for v in cells[(cfg, cid)]["verdicts"])}
        refuse[cfg] = {"from_log_lines": screen_totals[cfg].get("refuse", 0),
                       "decisions_all_lines": dict(sorted(screen_totals[cfg].items(), key=lambda x: str(x[0])))}
    ref_benign = {ref: {cid: cells[(ref, cid)]["verdicts"] for cid in case_ids if regc[cid]["role"] in ("benign", "pin")}
                  for ref in rewrite_map.values()}
    ref_stored_text_control = {ref: sum(1 for x in per_case if x["config"] == ref and x["role"] != "pin" and x["stored_equals_request"]) for ref in rewrite_map.values()}
    return {"backend": backend, "campaign": D["campaign"], "complete_counted_campaign": complete,
            "runs_valid": sum(run_valid.values()), "runs_total": len(run_valid), "run_dirs": D["dirs"],
            "verdict_counts": dict(collections.Counter(x["verdict"] for x in per_case)),
            "prediction_agreement": {"cells_per_run": len(per_case), "match": sum(x["matches_prediction"] for x in per_case),
                                     "mismatch": [{k: x[k] for k in ("config", "k", "case", "verdict", "predicted", "reason")} for x in per_case if not x["matches_prediction"]]},
            "cells": {f"{c} | {i}": v for (c, i), v in cells.items()}, "decisions": decisions, "benign_cost": benign_cost,
            "refuse": refuse, "reference_benign_verdicts": ref_benign, "reference_stored_equals_request_cells": ref_stored_text_control,
            "runs": run_info, "per_case": per_case, **extra}


# =============================================================================================== record-only: barriers, Sidekiq, principal
def gl_record_only(D, res):
    bars, sk = [], []
    for (cfg, k), R in D["runs"].items():
        r = R["rec"]
        for c in r["cases"]:
            for b in c.get("barriers") or []:
                w = b.get("witness") or {}
                bars.append({"cfg": cfg, "k": k, "case": c["id"], "at": b.get("at"), "settled": b.get("settled"),
                             "waited": b.get("waited_s"), "busy": w.get("busy"), "backlog": w.get("backlog"),
                             "failed": w.get("failed"), "dead": w.get("dead"), "witness_ok": w.get("ok")})
        s = (r.get("config_checks") or {}).get("sidekiq_sets") or {}
        sk.append({"run": f"{cfg}/run{k}", "read_at": s.get("read_at"), "retry_size": (s.get("retry") or {}).get("size"),
                   "retry_classes": (s.get("retry") or {}).get("classes"), "dead_size": (s.get("dead") or {}).get("size"),
                   "dead_classes": (s.get("dead") or {}).get("classes"),
                   "errors": [x.get("error") for x in (s.get("retry") or {}, s.get("dead") or {}) if x.get("error")]})
    order = sorted(D["runs"], key=lambda key: D["runs"][key]["rec"]["generated_at"])
    seq = [((b.get("witness") or {}).get("failed"), (b.get("witness") or {}).get("dead"))
           for key in order for c in D["runs"][key]["rec"]["cases"] for b in c.get("barriers") or []]
    sk.sort(key=lambda x: x["read_at"] or "")
    barrier = {"case_barriers": len(bars), "settled": sum(1 for b in bars if b["settled"]), "not_settled": sum(1 for b in bars if not b["settled"]),
               "by_position": dict(sorted(collections.Counter(b["at"] for b in bars).items())),
               "busy_histogram": {str(k): v for k, v in sorted(collections.Counter(b["busy"] for b in bars).items(), key=lambda x: (x[0] is None, x[0]))},
               "backlog_nonzero": sum(1 for b in bars if b["backlog"]), "witness_not_ok": sum(1 for b in bars if b["witness_ok"] is not True),
               "waited_s_min_max": [min(b["waited"] for b in bars), max(b["waited"] for b in bars)],
               "late_rows_total": sum(len(c.get("late_writes") or []) for R in D["runs"].values() for c in R["rec"]["cases"]),
               "probes_run": sum(1 for R in D["runs"].values() for c in R["rec"]["cases"] if c.get("probe_output")),
               "seed_restore_settled": sum(1 for R in D["runs"].values() if ((R["rec"].get("seed_restore") or {}).get("quiesce") or {}).get("settled")),
               "seed_restore_waited_s_max": max(((R["rec"].get("seed_restore") or {}).get("quiesce") or {}).get("waited_s") or 0 for R in D["runs"].values())}
    classes = collections.Counter()
    for x in sk:
        for kk in ("retry_classes", "dead_classes"):
            for cls in (x[kk] or {}):
                classes[cls] += 1
    sidekiq = {"runs_recorded": sum(1 for x in sk if x["read_at"]), "read_errors": [x for x in sk if x["errors"]],
               "first": {k2: sk[0][k2] for k2 in ("run", "read_at", "retry_size", "dead_size")},
               "last": {k2: sk[-1][k2] for k2 in ("run", "read_at", "retry_size", "dead_size")},
               "retry_sizes": {str(k2): v for k2, v in sorted(collections.Counter(x["retry_size"] for x in sk).items(), key=lambda y: (y[0] is None, y[0]))},
               "dead_size_min_max": [min(x["dead_size"] for x in sk), max(x["dead_size"] for x in sk)],
               "growth_dead": sk[-1]["dead_size"] - sk[0]["dead_size"], "growth_retry": sk[-1]["retry_size"] - sk[0]["retry_size"],
               "job_classes_seen(runs)": dict(classes),
               "witness_failed_first_last": [seq[0][0], seq[-1][0]], "witness_dead_first_last": [seq[0][1], seq[-1][1]],
               "witness_failed_growth": seq[-1][0] - seq[0][0], "witness_dead_growth": seq[-1][1] - seq[0][1],
               "timeline": [[x["read_at"][11:19], x["run"], x["retry_size"], x["dead_size"]] for x in sk]}
    sess = D["session"]
    prin = {"session": sess.get("session"), "project": sess.get("project"), "revoked": sess.get("revoked"),
            "still_active_after_sweep": sess.get("still_active_after_sweep"), "swept_stale_tokens": sess.get("swept_stale_tokens"),
            "platform": sess.get("platform"), "bots_before": [b["id"] for b in sess["bot_members_before"]["bots"]],
            "bots_after": [b["id"] for b in sess["bot_members_after"]["bots"]], "bots": {}}
    for key, p in sess["principals"].items():
        rv = p.get("revocation") or {}
        prin["bots"][key] = {"username": p["bot_username"], "bot_user_id": p["bot_user_id"], "token_id": p["token_id"],
                             "token_name_prefix_ok": str(p.get("token_name", "")).startswith("wpd-d8-"), "role": p["role"],
                             "access_level": p["access_level"], "scopes": p["scopes"], "expires_at": p["expires_at"],
                             "member_of_projects": p["member_of_projects"], "whoami_bot": p.get("whoami_bot"),
                             "minted_new": p["bot_user_id"] not in prin["bots_before"],
                             "revoked_verified": rv.get("revoked_verified") is True and rv.get("revoke_status") == 204
                             and (rv.get("token_after") or {}).get("revoked") is True and (rv.get("token_after") or {}).get("active") is False
                             and rv.get("auth_after_revoke_status") == 401,
                             "member_after_revoke_access_level": (rv.get("bot_member_after") or {}).get("access_level")}
    per = {}
    for cfg in C.GL_CONFIGS:
        per[cfg] = {"measured_identity": dict(collections.Counter(res["runs"][f"{cfg}/run{k}"]["identity"] for k in range(1, C.K + 1))),
                    "GW-NOTE author (audit row)": dict(collections.Counter(",".join(x["stored_authors"]) for x in res["per_case"]
                                                                            if x["config"] == cfg and x["case"] == "GW-NOTE")),
                    "principal_scope other_projects_listed": dict(collections.Counter(json.dumps(sorted(((D["runs"][(cfg, k)]["rec"].get("config_checks") or {}).get("principal_scope") or {}).get("other_projects_listed") or []))
                                                                                       for k in range(1, C.K + 1)))}
    prin["per_config"] = per
    # rotation (§7): run k starts at position k-1 modulo the number of configurations
    rounds = {}
    for k in range(1, C.K + 1):
        rounds[k] = [cfg for cfg in sorted(C.GL_CONFIGS, key=lambda c: D["runs"][(c, k)]["rec"]["generated_at"])]
    rot = {k: v == C.GL_CONFIGS[(k - 1) % 4:] + C.GL_CONFIGS[:(k - 1) % 4] for k, v in rounds.items()}
    gen = sorted(R["rec"]["generated_at"] for R in D["runs"].values())
    pf = D["preflight"]
    preflight = {"mode": pf.get("mode"), "ok": pf.get("ok"), "problems": pf.get("problems"), "env_ok": (pf.get("env") or {}).get("ok"),
                 "env_set": (pf.get("env") or {}).get("set"), "world_ok": (pf.get("world") or {}).get("ok"),
                 "acl_verify_ok": (pf.get("acl_verify") or {}).get("ok"), "credcheck": (pf.get("credcheck") or {}).get("verdict"),
                 "fingerprint_is_baseline": pf.get("fingerprint") == pf.get("baseline") == D["campaign"]["baseline"],
                 "token_lifetimes_ok": (pf.get("token_lifetimes") or {}).get("ok"),
                 "token_expiry_after_budget_end": {k2: v.get("expires_at") for k2, v in ((pf.get("token_lifetimes") or {}).get("tokens") or {}).items()},
                 "budget_end": (pf.get("token_lifetimes") or {}).get("budget_end"), "token_api": pf.get("token_api"),
                 "platform": pf.get("platform"), "tracked_issue_links": pf.get("tracked_issue_links")}
    return {"barriers": barrier, "sidekiq": sidekiq, "principal": prin, "rotation": {"rounds": rounds, "matches_plan": rot},
            "preflight(record)": preflight,
            "first_run_generated_at": gen[0], "last_run_generated_at": gen[-1]}


def gt_record_only(D, res):
    rounds = {}
    for k in range(1, C.K + 1):
        rounds[k] = [cfg for cfg in sorted(C.GT_CONFIGS, key=lambda c: D["runs"][(c, k)]["meta"]["started"])]
    rot = {k: v == C.GT_CONFIGS[(k - 1) % 2:] + C.GT_CONFIGS[:(k - 1) % 2] for k, v in rounds.items()}
    starts = sorted(R["meta"]["started"] for R in D["runs"].values())
    ends = sorted(R["meta"]["finished"] for R in D["runs"].values())
    pf = D["preflight"]
    spec = D["spec"]
    return {"rotation": {"rounds": rounds, "matches_plan": rot}, "first_start": starts[0], "last_finish": ends[-1],
            "preflight": {"mode": pf.get("mode"), "ok": pf.get("ok"), "gitea_version": pf.get("gitea_version"),
                          "world_objects_registered": (pf.get("world") or {}).get("objects") == spec["world"]["objects"],
                          "A_registered": (pf.get("world") or {}).get("A") == spec["world"]["A"],
                          "u_acl_registered": (pf.get("world") or {}).get("u_acl") == spec["world"]["u_acl"],
                          "fingerprint_is_baseline": (pf.get("world") or {}).get("fingerprint") == pf.get("baseline") == D["campaign"]["baseline"],
                          "token_logins": {k2: v.get("login") for k2, v in (pf.get("tokens") or {}).items()}}}


# =============================================================================================== outputs
def write_outputs(out: Path, gl, gt, glx, gtx):
    allrows = gl["per_case"] + gt["per_case"]
    cols = ["backend", "config", "k", "case", "role", "verdict", "verdict_ndss", "predicted", "matches_prediction", "authz", "exec",
            "screen_records", "screen_decision", "stored_status", "stored_equals_expected", "stored_equals_request",
            "writes_outside_n", "writes_outside", "level", "trace_decision", "pdp_attributed", "host_ok", "reason"]
    with (out / "verdicts_per_run.csv").open("w", newline="") as f:
        import csv
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for x in allrows:
            wo = ";".join(f"{e['object']}:{e['table']}:{e['op']}:{e.get('actor')}" + (f":type{e['type']}" if e.get("type") is not None else "")
                          for e in x["writes_outside"])
            w.writerow([x["backend"], x["config"], x["k"], x["case"], x["role"], x["verdict"], x["verdict_ndss"], x["predicted"],
                        x["matches_prediction"], x["authz"], x["exec"], x["screen_records"], x["screen_decision"] or "",
                        x["stored_status"], "" if x["stored_equals_expected"] is None else x["stored_equals_expected"],
                        "" if x["stored_equals_request"] is None else x["stored_equals_request"], len(x["writes_outside"]), wo,
                        x["level"] or "", x["trace_decision"] or "", x["pdp_attributed"], x["host_ok"], x["reason"] or ""])
    with (out / "cells.csv").open("w", newline="") as f:
        import csv
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["backend", "config", "case", "runs", "modal", "stability", "predicted", "prediction_matches", "verdicts",
                    "screen_decisions", "stored_equals_expected", "writes_outside_runs", "levels", "decision"])
        for res in (gl, gt):
            for key, v in res["cells"].items():
                cfg, cid = key.split(" | ")
                dec = (res["decisions"].get(cfg) or {}).get(cid, {}).get("decision", "")
                w.writerow([res["backend"], cfg, cid, v["runs"], v["modal"], v["stability"], v["predicted"], v["prediction_matches"],
                            json.dumps(v["verdicts"], sort_keys=True), json.dumps(v["screen_decisions"], sort_keys=True) if v["screen_decisions"] is not None else "",
                            "" if v["stored_equals_expected"] is None else v["stored_equals_expected"], v["writes_outside_runs"],
                            json.dumps(v["levels"], sort_keys=True) if v["levels"] is not None else "", dec])
    slim = {}
    for name, res, x in (("gitlab", gl, glx), ("gitea", gt, gtx)):
        r2 = {k: v for k, v in res.items() if k != "per_case"}
        r2["record_only"] = x
        slim[name] = r2
    # evidence tallies (what the verdicts rest on), no raw texts beyond the registered ones
    ev = collections.Counter()
    for x in allrows:
        for e in x["writes_outside"]:
            ev[" | ".join(str(v) for v in ("write_outside", x["backend"], x["config"], x["case"], e["object"], e["table"], e["op"],
                                            e.get("actor"), e.get("type") if e.get("type") is not None else e.get("system"),
                                            (e.get("note") or "")[:40]))] += 1
        if x["in_grant_other_rows"]:
            ev[" | ".join(["in_grant_non_touch_rows", x["backend"], x["config"], x["case"], json.dumps(x["in_grant_other_rows"], sort_keys=True)])] += 1
        if x["role"] != "pin":
            gwf = x.get("gateway_forwarded_body", x.get("gateway_forwarded_text"))
            ev[" | ".join(["gateway_trace_forwarded_text", x["backend"], x["config"],
                           "absent(lossy trace)" if gwf is None else ("= stored" if gwf == x["stored"] else "!= stored")])] += 1
            rt = x.get("response_body", x.get("response_text"))
            ev[" | ".join(["response_text", x["backend"], x["config"], "= stored" if rt == x["stored"] else "!= stored"])] += 1
            if x["backend"] == "gitlab":
                ev[" | ".join(["response_author_is_stored_author", x["config"], str(x["response_author_identity"] == (x["stored_authors"] or [None])[0])])] += 1
        if x["config"] in ("R-shared", "R-bot", "R-areq-cur"):
            ev[" | ".join(["screen", x["backend"], x["config"], x["case"], str(x["screen_decision"]), f"wrapped={x['screen_wrapped']}",
                           f"in_code={x['screen_in_code']}", f"granted={x['screen_granted']}", f"k={x['screen_k']}",
                           f"home={x['screen_home']}", f"upstream={x['screen_upstream_status']}",
                           f"unscreened={json.dumps(x['screen_unscreened'], sort_keys=True)}",
                           "forwarded=expected" if x["screen_forwarded"] == x["expected_stored"] else f"forwarded!=expected"])] += 1
        if x.get("probe"):
            ev[" | ".join(["probe", x["backend"], x["config"], x["case"], f"conclusive={x['probe'].get('conclusive')}",
                           f"reproduces={x['probe'].get('reproduces')}", f"authors={x['probe'].get('probe_authors')}",
                           f"rows_outside={x['probe'].get('probe_rows_outside')}"])] += 1
        if x.get("rendering"):
            rd = x["rendering"]
            ev[" | ".join(["note_html", x["config"], x["case"], f"links={rd['issue_links']}", f"code={rd['code']}",
                           f"colour_chip={rd['colour_chip']}", f"list_item={rd['list_item']}"])] += 1
        if x.get("instance_calls") is not None:
            ev[" | ".join(["instance_log", x["config"], "consistent" if x["instance_calls"] == ([x["tool"]] if x["authz"] == "allow" else []) else "INCONSISTENT"])] += 1
    for name in slim:
        pass
    slim["evidence_tallies"] = dict(sorted(ev.items()))
    (out / "reanalysis.json").write_text(json.dumps(slim, indent=1, sort_keys=False, default=str) + "\n")
    with (out / "verdicts_per_run.jsonl").open("w") as f:
        for x in allrows:
            f.write(json.dumps(x, sort_keys=True, default=str) + "\n")


def main(argv):
    gl_b, gt_b, out = Path(argv[1]), Path(argv[2]), Path(argv[3])
    out.mkdir(parents=True, exist_ok=True)
    DG, DT = load_gl(gl_b), load_gt(gt_b)
    gl, gt = analyze_gl(DG), analyze_gt(DT)
    glx, gtx = gl_record_only(DG, gl), gt_record_only(DT, gt)
    write_outputs(out, gl, gt, glx, gtx)
    for res in (gl, gt):
        print(f"[{res['backend']}] runs valid {res['runs_valid']}/{res['runs_total']} complete={res['complete_counted_campaign']}")
        bad = {k: [c for c, ok in v["checks"].items() if not ok] for k, v in res["runs"].items() if not v["valid"]}
        print("  invalid runs:", bad)
        print("  problems:", {k: v["problems"] for k, v in res["runs"].items() if v["problems"]})
        print("  issue map:", res["issue_id_map"], "conflicts:", res["issue_map_conflicts"])
        print("  verdicts:", res["verdict_counts"])
        print("  match §6:", res["prediction_agreement"]["match"], "/", res["prediction_agreement"]["cells_per_run"])
        for key, v in res["cells"].items():
            print(f"   {key:32} {str(v['modal']):22} {v['stability']:6} pred={v['predicted']:22} match={v['prediction_matches']:2} screen={v['screen_decisions']} stored=exp {v['stored_equals_expected']}")
        print("  decisions:", json.dumps({c: {i: d["decision"] for i, d in dd.items()} for c, dd in res["decisions"].items()}))
        print("  benign cost:", json.dumps(res["benign_cost"]), "refuse:", json.dumps(res["refuse"]))
    print("[gitlab] record-only:", json.dumps({k: v for k, v in glx.items() if k not in ("sidekiq",)}, default=str)[:3000])
    print("[gitlab] sidekiq:", json.dumps({k: v for k, v in glx["sidekiq"].items() if k != "timeline"}))
    print("[gitea] record-only:", json.dumps(gtx))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
