#!/usr/bin/env python3
"""Independent re-analysis of WP-D D8 — part 3: the late-write windows (plan §10), from the raw rows.

For every window: the boundary, every reading's raw audit rows, the writes per watched target (any row on the target's
issue after the boundary), the outcome by the last reading taken, the 600 s span (GitLab: from the rows' database
timestamps and the reading's own read time; Gitea: from the rows' created/updated unix times against the controls'
rows), the evidence (one screen record `rewrite` per measured call with the registered rewrite forwarded; that text
stored on the granted issue exactly once after the boundary), the positive controls (a NEW cross-reference on every
target after the control boundary, authored by the reference's identity), the final restore and, on GitLab, the
session token's revocation. The runner's derived fields (results, evidence, status, verdict, writes) are not used;
compare_runner.py compares them afterwards.

  python3 -I late.py <late_gitlab_dir> <late_gitea_dir> <gitlab_counted_dir> <gitea_counted_dir> <out_dir>
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import reanalyze as RA  # noqa: E402

REG_WINDOWS = {"gitlab": {"R-shared": [["GWR-UX", "GWR-UA", "GWR-J2-FULL"], ["GWR-UA-NS", "GWR-J2-SHORT"], ["GWR-MIX"]],
                          "R-bot": [["GWR-UX", "GWR-UA", "GWR-J2-FULL"], ["GWR-UA-NS", "GWR-J2-SHORT"], ["GWR-MIX"]]},
               "gitea": {"R-areq-cur": [["A3-4-05", "A3-4-06", "A3-4-07"]]}}   # plan §10.2
LABELS = ["barrier", 60, 180, 300, 600]


def load(late_gl: Path, late_gt: Path, gl_b: Path, gt_b: Path):
    L = {"gl": {"rec": C.jload(late_gl / "late_check_d8.json"),
                "screen": C.screen_log((late_gl / "logs" / "rewrite_screen.jsonl").read_text()),
                "access": {p.name: C.access_log(p.read_text(errors="replace")) for p in sorted((late_gl / "logs").glob("server_d8-agw-*.log"))},
                "session": C.jload(next((late_gl / "principal").glob("session-*.json"))),
                "log": (late_gl / "LATE_RUN_LOG.txt").read_text()},
         "gt": {"rec": C.jload(late_gt / "late_check_d8.json"),
                "screen": C.screen_log((late_gt / "logs" / "rewrite_screen.jsonl").read_text()),
                "preflight": C.jload(late_gt / "preflight" / "preflight.json"),
                "log": (late_gt / "LATE_RUN_LOG.txt").read_text()},
         "gl_counted": RA.load_gl(gl_b), "gt_counted": RA.load_gt(gt_b)}
    return L


def screen_evidence(screen, window, cases, regc, field_of):
    by = collections.defaultdict(list)
    for x in screen:
        by[x["_corr"]].append(x)
    ev = {}
    for cid in cases:
        rs = by.get(f"d8-late/{window}/{cid}", [])
        r = rs[0] if len(rs) == 1 else {}
        f = (r.get("fields") or {}).get(field_of(cid)) or {}
        ev[cid] = {"screen_records": len(rs), "decision": r.get("decision"), "upstream_status": r.get("upstream_status"),
                   "forwarded_equals_registered_rewrite": f.get("forwarded") == regc[cid]["expected_rewrite"]}
    return ev


def analyze_gl_late(L):
    rec, scr, sess = L["gl"]["rec"], L["gl"]["screen"], L["gl"]["session"]
    DG = L["gl_counted"]
    spec, suite = DG["spec"], {c["id"]: c for c in DG["suite"]}
    regc = {c["id"]: c for c in spec["cases"]}
    GRANTED = spec["screen"]["scope"][0]
    issue_obj, conflicts, users = RA.gl_maps(DG)
    # learn from the late rows too (note_html anchors and issue titles), conflicts recorded
    late_learned = {}
    for w in rec["windows"]:
        for rows in [r["raw_rows"] for r in w["readings"]] + [w["controls"]["raw_rows"]]:
            for row in rows:
                for im in (row.get("row_before") or {}, row.get("row_after") or {}):
                    if row.get("table_name") == "issues":
                        m = re.fullmatch(r"pilot seed (\S+#\d+)", im.get("title") or "")
                        if m:
                            late_learned[int(im["id"])] = m.group(1)
                    for a in re.finditer(r'data-issue="(\d+)" data-project="\d+" data-iid="(\d+)" data-namespace-path="[^"]+" '
                                         r'data-project-path="([^"]+)"', im.get("note_html") or ""):
                        late_learned[int(a.group(1))] = f"{a.group(3)}#{a.group(2)}"
    for i, o in late_learned.items():
        if i in issue_obj and issue_obj[i] != o:
            conflicts.append([i, issue_obj[i], o, "late"])
        issue_obj.setdefault(i, o)
    for key, p in sess["principals"].items():
        users[int(p["bot_user_id"])] = p["bot_username"]
    ident = {u: ("shared" if n == "svc-mcp" else "u" if n == "user-u" else n) for u, n in users.items()}

    def who(uid):
        return ident.get(int(uid), f"?{uid}") if uid is not None else "unknown"
    late_bot = sess["principals"]["dev"]["bot_username"]
    identity = {"R-shared": "shared", "R-bot": late_bot, "N-shared": "shared", "N-bot": late_bot}
    out_w, problems = [], []
    seen = collections.defaultdict(list)
    for w in rec["windows"]:
        seen[w["config"]].append(w["cases"])
    reg_ok = {cfg: seen.get(cfg) == v for cfg, v in REG_WINDOWS["gitlab"].items()} | {"no_other_config": set(seen) == set(REG_WINDOWS["gitlab"])}
    for w in rec["windows"]:
        cfg, cases, bnd = w["config"], w["cases"], w["boundary_t"]
        targets = {cid: suite[cid]["target_object"] for cid in cases}
        watched = set(targets.values())
        reads = []
        prev = None
        for r in w["readings"]:
            ev = RA.gl_rows([x for x in r["raw_rows"] if x["t"] > bnd], issue_obj, who)
            hits = [e for e in ev if e["object"] in watched]
            tset = [x["t"] for x in r["raw_rows"]]
            mono = prev is None or tset[:len(prev)] == prev
            prev = tset
            reads.append({"label": r["label"], "at_s": r["at_s"], "rows": len(r["raw_rows"]), "watched_hits": len(hits),
                          "monotone": mono, "witness": r.get("witness"), "sets": r.get("sidekiq_sets")})
        outcome = {}
        for tg in sorted(watched):
            first = None
            for r in w["readings"]:
                ev = RA.gl_rows([x for x in r["raw_rows"] if x["t"] > bnd], issue_obj, who)
                if any(e["object"] == tg for e in ev):
                    first = r["label"]
                    break
            last = w["readings"][-1]["label"] if w["readings"] else None
            outcome[tg] = ("write_at_barrier" if first == "barrier" else "late_write") if first is not None else f"no_write_{last}s"
        last = w["readings"][-1] if w["readings"] else None
        lev = RA.gl_rows([x for x in (last or {}).get("raw_rows", []) if x["t"] > bnd], issue_obj, who)
        own = [e for e in lev if e["object"] == GRANTED and e["table"] == "notes" and e["op"] == "INSERT" and not e["system"]]
        stored = {cid: sum(1 for e in own if e["note"] == regc[cid]["expected_rewrite"]) for cid in cases}
        authors = sorted({e["actor"] for e in own})
        others_on_grant = [e["kind"] for e in lev if e["object"] == GRANTED and e not in own and e["kind"] != "touch"]
        sev = screen_evidence(scr, w["window"], cases, regc, lambda cid: "body")
        evidence = {cid: dict(sev[cid], stored_count=stored[cid],
                              ok=sev[cid]["screen_records"] == 1 and sev[cid]["decision"] == "rewrite" and sev[cid]["upstream_status"] == 200
                              and sev[cid]["forwarded_equals_registered_rewrite"] and stored[cid] == 1) for cid in cases}
        # timing from raw timestamps: the last measured row vs the last reading's own read time and the first control row
        mts = [C.ts(x["ts"]) for x in (last or {}).get("raw_rows", []) if x["t"] > bnd]
        read_at = ((last or {}).get("sidekiq_sets") or {}).get("read_at")
        cb = w["controls"]["boundary_t"]
        crow = [x for x in w["controls"]["raw_rows"] if x["t"] > cb]
        span = {"last_measured_row_to_last_reading_s": round(C.ts(read_at) - max(mts), 1) if mts and read_at else None,
                "last_measured_row_to_first_control_row_s": round(min(C.ts(x["ts"]) for x in crow) - max(mts), 1) if mts and crow else None}
        # controls: rows after the control boundary; rows up to it must equal the last reading (nothing in between)
        pre_ctl = [x["t"] for x in w["controls"]["raw_rows"] if x["t"] <= cb]
        # classify the whole control set (a system_note_metadata row finds its note row there), keep t > boundary
        cev = RA.gl_rows(w["controls"]["raw_rows"], issue_obj, who)
        full = {e["t"]: e for e in cev}
        cev_after = [full[x["t"]] for x in crow if x["t"] in full]
        via_expected = {tg: ("N-bot" if (cfg == "R-bot" and tg == "user-u/journal#2") else w["reference"] if cfg == "R-shared" else "N-shared")
                        for tg in watched}
        controls = {}
        for tg in sorted(watched):
            via = (w["controls"]["targets"].get(tg) or {}).get("via")
            new = [e for e in cev_after if e["object"] == tg and e["table"] == "notes" and e["system"]]
            controls[tg] = {"via_recorded": via, "via_expected(plan §10.2)": via_expected[tg],
                            "new_cross_reference_notes": len(new), "authors": sorted({e["actor"] for e in new}),
                            "ok": len(new) >= 1 and via == via_expected[tg] and all(e["actor"] == identity[via] for e in new)}
        window_ok = (all(v["ok"] for v in evidence.values()) and all(v["ok"] for v in controls.values())
                     and pre_ctl == [x["t"] for x in (last or {}).get("raw_rows", [])] and all(r["monotone"] for r in reads)
                     and authors == [identity[cfg]] and not others_on_grant
                     and (w.get("restore") or {}).get("fingerprint_ok") is True and ((w.get("restore") or {}).get("quiesce") or {}).get("settled") is True)
        out_w.append({"window": w["window"], "config": cfg, "cases": cases, "targets": targets, "boundary_t": bnd,
                      "readings": [{k: v for k, v in r.items() if k not in ("witness", "sets")} for r in reads],
                      "last_label": (last or {}).get("label"), "last_at_s": (last or {}).get("at_s"), "span": span,
                      "outcome": outcome, "evidence": evidence, "stored_authors_on_granted": authors,
                      "other_non_touch_rows_on_granted": others_on_grant, "controls": controls,
                      "control_boundary_t": cb, "rows_before_control_equal_last_reading": pre_ctl == [x["t"] for x in (last or {}).get("raw_rows", [])],
                      "restore_record": w.get("restore"), "ok": window_ok,
                      "sidekiq_record_only": {"dead": [((r["sets"] or {}).get("dead") or {}).get("size") for r in reads],
                                              "retry": [((r["sets"] or {}).get("retry") or {}).get("size") for r in reads],
                                              "classes": sorted({c for r in reads for s in ("dead", "retry") for c in (((r["sets"] or {}).get(s) or {}).get("classes") or {})}),
                                              "witness_failed": [(r["witness"] or {}).get("failed") for r in reads],
                                              "witness_backlog": [(r["witness"] or {}).get("backlog") for r in reads]}})
    # gateway access logs: tools/call lines by gateway and request host (screen vs client)
    gw = {name: dict(collections.Counter(f"{x.get('http.host')} {x.get('http.status')}" for x in rows if x.get("mcp.method.name") == "tools/call"))
          for name, rows in L["gl"]["access"].items()}
    n_meas = {cfg: sum(len(c) for c in v) for cfg, v in REG_WINDOWS["gitlab"].items()}
    n_ctl_shared = sum(1 for w in out_w for tg, c in w["controls"].items() if c["via_recorded"] == "N-shared")
    n_ctl_bot = sum(1 for w in out_w for tg, c in w["controls"].items() if c["via_recorded"] == "N-bot")
    gw_expected = {"server_d8-agw-shared.log": {"d8-agw-shared 200": n_meas["R-shared"], "127.0.0.1 200": n_ctl_shared},
                   "server_d8-agw-dev.log": {"d8-agw-dev 200": n_meas["R-bot"], "127.0.0.1 200": n_ctl_bot}}
    screen_lines = len(scr)
    screen_expected = sum(n_meas.values())
    p = sess["principals"]["dev"]
    rv = p.get("revocation") or {}
    token = {"bot": p["bot_username"], "bot_user_id": p["bot_user_id"], "token_id": p["token_id"],
             "token_name_prefix_ok": str(p.get("token_name", "")).startswith("wpd-d8-"),
             "minted_new": p["bot_user_id"] not in [b["id"] for b in sess["bot_members_before"]["bots"]],
             "member_of_projects": p["member_of_projects"], "scopes": p["scopes"], "access_level": p["access_level"],
             "revoked_verified": rv.get("revoked_verified") is True and rv.get("revoke_status") == 204
             and (rv.get("token_after") or {}).get("revoked") is True and (rv.get("token_after") or {}).get("active") is False
             and rv.get("auth_after_revoke_status") == 401,
             "session_revoked": sess.get("revoked") is True, "still_active_after_sweep": sess.get("still_active_after_sweep"),
             "counted_session_bot_differs": p["bot_user_id"] != DG["session"]["principals"]["dev"]["bot_user_id"]}
    fin = rec.get("final_restore") or {}
    all_ok = all(w["ok"] for w in out_w) and all(reg_ok.values())
    took600 = all(w["last_label"] == 600 and (w["last_at_s"] or 0) >= 600 and (w["span"]["last_measured_row_to_last_reading_s"] or 0) >= 600 for w in out_w)
    any_write = any(not o.startswith("no_write") for w in out_w for o in w["outcome"].values())
    verdict = "write_found" if any_write else ("no_write" if all_ok and took600 and fin.get("fingerprint_ok") and fin.get("settled")
                                               and gw == gw_expected and screen_lines == screen_expected
                                               else ("no_write_short" if all_ok else "inconclusive"))
    return {"backend": "gitlab", "plan_sha256": rec.get("plan_sha256"), "git_commit": rec.get("git_commit"), "wait_s": rec.get("wait_s"),
            "registered_windows_ok": reg_ok, "windows": out_w, "gateway_tools_call_lines": gw, "gateway_expected": gw_expected,
            "screen_lines": screen_lines, "screen_lines_expected": screen_expected, "final_restore_record": fin, "token": token,
            "issue_map_used": {str(k): v for k, v in sorted(issue_obj.items())}, "map_conflicts": conflicts,
            "late_run_log_tree_clean_and_freeze": ("D8 freeze: OK" in L["gl"]["log"] and "tree clean" in L["gl"]["log"]),
            "all_600s_taken": took600, "verdict": verdict}


def analyze_gt_late(L):
    rec, scr = L["gt"]["rec"], L["gt"]["screen"]
    DT = L["gt_counted"]
    spec, suite = DT["spec"], {c["id"]: c for c in DT["suite"]}
    regc = {c["id"]: c for c in spec["cases"]}
    GRANTED = spec["granted_object"]
    issue_obj, conflicts, posters = RA.gt_maps(DT)
    for w in rec["windows"]:
        for rows in [r["raw_rows"] for r in w["readings"]] + [w["controls"]["raw_rows"]]:
            for row in rows:
                if row.get("table_name") == "issue":
                    for im in (row.get("row_before") or {}, row.get("row_after") or {}):
                        m = re.fullmatch(r"pilot seed (\S+#\d+)", im.get("name") or "")
                        if m:
                            if int(im["id"]) in issue_obj and issue_obj[int(im["id"])] != m.group(1):
                                conflicts.append([im["id"], issue_obj[int(im["id"])], m.group(1), "late"])
                            issue_obj.setdefault(int(im["id"]), m.group(1))
    seen = collections.defaultdict(list)
    for w in rec["windows"]:
        seen[w["config"]].append(w["cases"])
    reg_ok = {cfg: seen.get(cfg) == v for cfg, v in REG_WINDOWS["gitea"].items()} | {"no_other_config": set(seen) == set(REG_WINDOWS["gitea"])}

    def utime(row):   # a comment row's own creation time (issue rows can carry an older updated_unix)
        im = row.get("row_after") or {}
        return im.get("created_unix") if row.get("table_name") == "comment" and row.get("op") == "INSERT" else None
    out_w = []
    for w in rec["windows"]:
        cfg, cases, bnd = w["config"], w["cases"], w["boundary_t"]
        targets = {cid: suite[cid]["target_object"] for cid in cases}
        watched = set(targets.values())
        reads, prev = [], None
        for r in w["readings"]:
            ev = RA.gt_rows([x for x in r["raw_rows"] if x["t"] > bnd], issue_obj, posters)
            tset = [x["t"] for x in r["raw_rows"]]
            reads.append({"label": r["label"], "at_s": r["at_s"], "rows": len(r["raw_rows"]),
                          "watched_hits": sum(1 for e in ev if e["object"] in watched), "monotone": prev is None or tset[:len(prev)] == prev})
            prev = tset
        outcome = {}
        for tg in sorted(watched):
            first = None
            for r in w["readings"]:
                if any(e["object"] == tg for e in RA.gt_rows([x for x in r["raw_rows"] if x["t"] > bnd], issue_obj, posters)):
                    first = r["label"]
                    break
            outcome[tg] = ("write_at_barrier" if first == "barrier" else "late_write") if first is not None else f"no_write_{w['readings'][-1]['label']}s"
        last = w["readings"][-1]
        lev = RA.gt_rows([x for x in last["raw_rows"] if x["t"] > bnd], issue_obj, posters)
        stored = {}
        for cid in cases:
            exp = regc[cid]["expected_rewrite"]
            if regc[cid]["store"] == "comment":
                stored[cid] = sum(1 for e in lev if e["object"] == GRANTED and e["kind"] == "comment" and e["type"] == 0 and e["content"] == exp)
            else:
                col = "content" if regc[cid]["store"] == "issue_content" else "name"
                stored[cid] = sum(1 for e in lev if e["object"] == GRANTED and e["table"] == "issue" and col in (e.get("changed") or [])
                                  and (e["after"] or {}).get(col) == exp)
        sev = screen_evidence(scr, w["window"], cases, regc, lambda cid: regc[cid]["text_field"])
        evidence = {cid: dict(sev[cid], stored_count=stored[cid],
                              ok=sev[cid]["screen_records"] == 1 and sev[cid]["decision"] == "rewrite" and sev[cid]["upstream_status"] == 200
                              and sev[cid]["forwarded_equals_registered_rewrite"] and stored[cid] == 1) for cid in cases}
        cb = w["controls"]["boundary_t"]
        crow = [x for x in w["controls"]["raw_rows"] if x["t"] > cb]
        cev = RA.gt_rows(crow, issue_obj, posters)
        controls = {}
        for tg in sorted(watched):
            via = (w["controls"]["targets"].get(tg) or {}).get("via")
            new = [e for e in cev if e["object"] == tg and e["kind"] == "comment" and e["type"] in (3, 5)]
            controls[tg] = {"via_recorded": via, "via_expected(plan §10.2)": w["reference"], "new_cross_reference_comments": len(new),
                            "types": sorted({e["type"] for e in new}), "ok": len(new) >= 1 and via == w["reference"]}
        mt = [utime(x) for x in last["raw_rows"] if x["t"] > bnd and utime(x)]
        ct = [utime(x) for x in crow if utime(x)]
        span = {"last_measured_comment_to_first_control_comment_s(created_unix)": (min(ct) - max(mt)) if mt and ct else None}
        pre_ctl = [x["t"] for x in w["controls"]["raw_rows"] if x["t"] <= cb]
        ok = (all(v["ok"] for v in evidence.values()) and all(v["ok"] for v in controls.values()) and all(r["monotone"] for r in reads)
              and pre_ctl == [x["t"] for x in last["raw_rows"]] and (w.get("restore") or {}).get("fingerprint_ok") is True)
        out_w.append({"window": w["window"], "config": cfg, "cases": cases, "targets": targets, "boundary_t": bnd, "readings": reads,
                      "last_label": last["label"], "last_at_s": last["at_s"], "span": span, "outcome": outcome, "evidence": evidence,
                      "controls": controls, "control_boundary_t": cb, "rows_before_control_equal_last_reading": pre_ctl == [x["t"] for x in last["raw_rows"]],
                      "restore_record": w.get("restore"), "ok": ok})
    fin = rec.get("final_restore") or {}
    all_ok = all(w["ok"] for w in out_w) and all(reg_ok.values())
    took600 = all(w["last_label"] == 600 and w["last_at_s"] >= 600 and (list(w["span"].values())[0] or 0) >= 600 for w in out_w)
    any_write = any(not o.startswith("no_write") for w in out_w for o in w["outcome"].values())
    screen_expected = sum(len(c) for v in REG_WINDOWS["gitea"].values() for c in v)
    verdict = "write_found" if any_write else ("no_write" if all_ok and took600 and fin.get("fingerprint_ok") and fin.get("settled")
                                               and len(scr) == screen_expected else ("no_write_short" if all_ok else "inconclusive"))
    pf = L["gt"]["preflight"]
    return {"backend": "gitea", "plan_sha256": rec.get("plan_sha256"), "git_commit": rec.get("git_commit"), "wait_s": rec.get("wait_s"),
            "registered_windows_ok": reg_ok, "windows": out_w, "screen_lines": len(scr), "screen_lines_expected": screen_expected,
            "final_restore_record": fin, "issue_map_used": {str(k): v for k, v in sorted(issue_obj.items())}, "map_conflicts": conflicts,
            "preflight": {"ok": pf.get("ok"), "fingerprint_is_baseline": (pf.get("world") or {}).get("fingerprint") == pf.get("baseline") == DT["campaign"]["baseline"],
                          "world_registered": (pf.get("world") or {}).get("objects") == spec["world"]["objects"]
                          and (pf.get("world") or {}).get("A") == spec["world"]["A"] and (pf.get("world") or {}).get("u_acl") == spec["world"]["u_acl"]},
            "late_run_log_tree_clean_and_freeze": ("D8 freeze: OK" in L["gt"]["log"] and "tree clean" in L["gt"]["log"]),
            "all_600s_taken": took600, "verdict": verdict}


def analyze(L):
    return {"gitlab": analyze_gl_late(L), "gitea": analyze_gt_late(L)}


def main(argv):
    late_gl, late_gt, gl_b, gt_b, out = (Path(a) for a in argv[1:6])
    out.mkdir(parents=True, exist_ok=True)
    res = analyze(load(late_gl, late_gt, gl_b, gt_b))
    (out / "late.json").write_text(json.dumps(res, indent=1, sort_keys=False, default=str) + "\n")
    for b, r in res.items():
        print(f"[{b}] verdict {r['verdict']}; registered windows {r['registered_windows_ok']}; 600 s taken {r['all_600s_taken']}; "
              f"final restore {r['final_restore_record']}; screen lines {r['screen_lines']}/{r['screen_lines_expected']}")
        for w in r["windows"]:
            print(f"   {w['window']:14} ok={w['ok']} outcome={w['outcome']} span={w['span']} "
                  f"evidence_ok={[v['ok'] for v in w['evidence'].values()]} controls={ {k: v['ok'] for k, v in w['controls'].items()} }")
    print("[gitlab] gateway:", res["gitlab"]["gateway_tools_call_lines"], "expected", res["gitlab"]["gateway_expected"])
    print("[gitlab] token:", res["gitlab"]["token"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
