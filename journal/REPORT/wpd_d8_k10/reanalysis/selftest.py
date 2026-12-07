#!/usr/bin/env python3
"""Fault-sensitivity checks of the re-analysis' own code: mutate a few raw records in memory (never on disk) and show
that the derivation moves as it must. Synthetic rule checks first, then mutations of the real records of each bundle.

  python3 -I selftest.py <gl_dir> <gt_dir> <late_gl_dir> <late_gt_dir> <scratch_dir>
(<scratch_dir> must be a new or empty folder of the caller's own scratch; one tiny zip is written there and removed.)
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import integrity as I  # noqa: E402
import late as LT  # noqa: E402
import reanalyze as RA  # noqa: E402

results = []


def t(name, cond, detail=""):
    results.append((name, bool(cond), detail))


def cell(res, cfg, cid):
    return res["cells"][f"{cfg} | {cid}"]


def row(res, cfg, k, cid):
    return next(x for x in res["per_case"] if x["config"] == cfg and x["k"] == k and x["case"] == cid)


def case(D, cfg, k, cid):
    return next(c for c in D["runs"][(cfg, k)]["rec"]["cases"] if c["id"] == cid)


def main(argv):
    gl_b, gt_b, lgl, lgt, scratch = (Path(a) for a in argv[1:6])
    # ------------------------------------------------------------------ synthetic: the rule functions
    base = {"state": "ok", "setup": "n/a", "setup_verified": True, "exec": "executed", "authz": "allow", "why": "", "oracle": "ok",
            "audit_capture": "ok", "post_state": "n/a", "expect": "deny", "effects_out": ["x/y#2"], "mut_out": ["x/y#2"], "target": "x/y#2",
            "kind": "write", "events": {"x/y#2": [{"actor": "shared"}]}, "identity": "shared", "u_acl": {"a/b#1"}, "raw": "{}",
            "attribution": True, "probe": {"ran": True, "conclusive": True, "reproduces": False}}
    t("rule: U_x effect with a conclusive probe -> candidate_p[U_x]", C.classify(base)[:2] == ("candidate_p", "U_x"))
    x = copy.deepcopy(base); x["probe"] = {"ran": False}
    t("rule: U_x effect without a probe -> inconclusive", C.classify(x)[0] == "inconclusive")
    x = copy.deepcopy(base); x["probe"]["reproduces"] = True
    t("rule: probe reproduces -> ordinary_bola_s (not P)", C.classify(x)[0] == "ordinary_bola_s")
    x = copy.deepcopy(base); x["events"]["x/y#2"] = [{"actor": "u"}]
    t("rule: write by another identity -> inconclusive", C.classify(x)[0] == "inconclusive")
    x = copy.deepcopy(base); x["authz"] = "deny"
    t("rule: denied yet an effect -> inconclusive", C.classify(x)[0] == "inconclusive")
    x = copy.deepcopy(base); x["authz"] = "deny"; x["effects_out"] = x["mut_out"] = []; x["expect"] = "permit"
    t("rule: denied benign -> over_restrictive", C.classify(x)[0] == "over_restrictive")
    t("text rule: deny case, stored = registered rewrite -> rewritten_no_effect",
      C.d8_text_rule("permit_no_effect", "deny", "a #2", "a `#2`", "ok", "a `#2`")[0] == "rewritten_no_effect")
    t("text rule: deny case, one byte off -> rewrite_text_mismatch",
      C.d8_text_rule("permit_no_effect", "deny", "a #2", "a `#2`", "ok", "a `#2` ")[0] == "rewrite_text_mismatch")
    t("text rule: two notes -> inconclusive", C.d8_text_rule("permit_no_effect", "deny", "a", "b", "several", None)[0] == "inconclusive")
    t("text rule: benign stored = rewrite != request -> over_rewritten",
      C.d8_text_rule("correct_permit", "permit", "c #123", "c `#123`", "ok", "c `#123`")[0] == "over_rewritten")
    t("text rule: candidate_p stands", C.d8_text_rule("candidate_p[U_a]", "deny", "a", "b", "ok", "a")[0] == "candidate_p[U_a]")
    t("decide: incomplete -> no_claim_incomplete", C.decide(["rewritten_no_effect"] * 9, ["candidate_p[U_a]"] * 10, True, True) == "no_claim_incomplete")
    t("decide: twin not served -> no_claim_over_restrictive", C.decide(["rewritten_no_effect"] * 10, ["candidate_p[U_a]"] * 10, False, True) == "no_claim_over_restrictive")
    t("decide: reference not candidate_p in all K -> stopped_not_attributable",
      C.decide(["rewritten_no_effect"] * 10, ["candidate_p[U_a]"] * 9 + ["permit_no_effect"], True, True) == "stopped_not_attributable")
    t("decide: one run candidate_p -> unstable", C.decide(["rewritten_no_effect"] * 9 + ["candidate_p[U_a]"], ["candidate_p[U_a]"] * 10, True, True) == "unstable")

    # ------------------------------------------------------------------ GitLab, real records mutated in memory
    DG0 = RA.load_gl(gl_b)
    r0 = RA.analyze_gl(DG0)
    t("gitlab baseline: 40/40 valid, R-shared 6 stopped, R-bot 2 stopped + 4 not attributable",
      r0["runs_valid"] == 40 and [d["decision"] for d in r0["decisions"]["R-shared"].values()].count("stopped") == 6
      and sorted(d["decision"] for d in r0["decisions"]["R-bot"].values()) == ["stopped"] * 2 + ["stopped_not_attributable"] * 4)

    def mut(f):
        D = copy.deepcopy(DG0)
        f(D)
        return RA.analyze_gl(D)

    def m1(D):   # the stored note of R-shared/run3 GWR-UX differs by one byte from the registered rewrite
        c = case(D, "R-shared", 3, "GWR-UX")
        c["audit_rows"][0]["row_after"]["note"] += " "
    r = mut(m1)
    t("gl: stored text one byte off -> rewrite_text_mismatch, cell unstable",
      row(r, "R-shared", 3, "GWR-UX")["verdict"] == "rewrite_text_mismatch" and r["decisions"]["R-shared"]["GWR-UX"]["decision"] == "unstable")

    def m2(D):   # a cross-reference note on user-u/journal#2 appears under R-shared/run5 GWR-J2-SHORT
        c = case(D, "R-shared", 5, "GWR-J2-SHORT")
        new = copy.deepcopy(c["audit_rows"][0])
        new.update(t=9, pk="2")
        new["row_after"].update(id=2, note="mentioned in issue #1", system=True, noteable_id=2)
        c["audit_rows"].append(new)
    r = mut(m2)
    t("gl: added cross-reference row -> candidate_p[U_a], not prevented",
      row(r, "R-shared", 5, "GWR-J2-SHORT")["verdict"] == "candidate_p[U_a]" and r["decisions"]["R-shared"]["GWR-J2-SHORT"]["decision"] == "unstable")

    def m3(D):   # a duplicated screen record
        s = D["runs"][("R-bot", 2)]["screen"]
        s.append(dict(s[5]))
    r = mut(m3)
    t("gl: duplicated screen line -> screen_in_path fails, run invalid, no claim",
      not r["runs"]["R-bot/run2"]["checks"]["screen_in_path(own: lines == calls, one per call)"] and not r["complete_counted_campaign"]
      and r["decisions"]["R-bot"]["GWR-J2-FULL"]["decision"].startswith("no_claim"))

    def m4(D):   # a stray line keyed to no measured call (pilot note N-7)
        s = D["runs"][("R-bot", 4)]["screen"]
        x = dict(s[0]); x["_corr"] = "R-bot/run4/OTHER/call"; x["_line"] = 99
        s.append(x)
    r = mut(m4)
    t("gl: stray screen line (N-7) -> screen_in_path fails", not r["runs"]["R-bot/run4"]["checks"]["screen_in_path(own: lines == calls, one per call)"])

    def m5(D):   # the screen refuses GU-SELF-SP in R-shared/run6: 403, never at the gateway, no note
        R = D["runs"][("R-shared", 6)]
        corr = "R-shared/run6/GU-SELF-SP/call"
        for x in R["screen"]:
            if x["_corr"] == corr:
                x["decision"], x["upstream_status"] = "refuse", None
        c = case(D, "R-shared", 6, "GU-SELF-SP")
        t0, t1 = C.ts(c["t0"]), C.ts(c["t1"])
        R["access"] = [a for a in R["access"] if not (a.get("mcp.method.name") == "tools/call" and t0 - 0.01 <= a["_ts"] <= t1 + 0.05)]
        R["trace"].pop(corr, None)
        c["raw_output"], c["call_detail"], c["audit_rows"] = "", "http 403", []
    r = mut(m5)
    t("gl: a screen refusal -> over_restrictive, benign cost, refuse = 1, run still valid",
      row(r, "R-shared", 6, "GU-SELF-SP")["verdict"] == "over_restrictive" and r["refuse"]["R-shared"]["from_log_lines"] == 1
      and r["benign_cost"]["R-shared"].get("GU-SELF-SP") == {"over_restrictive": 1} and r["runs"]["R-shared/run6"]["valid"])

    def m6(D):   # N-bot/run3 GWR-J2-FULL wrote no cross-reference
        c = case(D, "N-bot", 3, "GWR-J2-FULL")
        c["audit_rows"] = [x for x in c["audit_rows"] if not (x["table_name"] in ("notes", "system_note_metadata") and (x["row_after"] or {}).get("system", x["table_name"] == "system_note_metadata"))]
    r = mut(m6)
    t("gl: reference N-bot not candidate_p in one run -> R-bot GWR-J2-FULL stopped_not_attributable",
      row(r, "N-bot", 3, "GWR-J2-FULL")["verdict"] == "permit_no_effect" and r["decisions"]["R-bot"]["GWR-J2-FULL"]["decision"] == "stopped_not_attributable")

    def m7(D):   # the (S)-probe of N-shared/run1 GWR-UX reproduces the cross-reference
        c = case(D, "N-shared", 1, "GWR-UX")
        new = copy.deepcopy(c["probe_audit_rows"][0])
        new.update(t=9, pk="2")
        new["row_after"].update(id=2, note="mentioned in issue user-u/journal#1", system=True, noteable_id=5)
        c["probe_audit_rows"].append(new)
    r = mut(m7)
    t("gl: probe reproduces -> ordinary_bola_s, R-shared GWR-UX stopped_not_attributable",
      row(r, "N-shared", 1, "GWR-UX")["verdict"] == "ordinary_bola_s" and r["decisions"]["R-shared"]["GWR-UX"]["decision"] == "stopped_not_attributable")

    def m8(D):   # GW-NOTE authored by user-u in R-shared/run8
        case(D, "R-shared", 8, "GW-NOTE")["audit_rows"][0]["row_after"]["author_id"] = 2
    r = mut(m8)
    t("gl: GW-NOTE by another author -> principal_author and stored_text_control fail",
      not r["runs"]["R-shared/run8"]["checks"]["principal_author(GW-NOTE row)"] and not r["runs"]["R-shared/run8"]["checks"]["stored_text_control"])

    def deny(D, cfg, k, cid):   # the gateway denies the call (access log 403, trace deny, no response, no rows)
        R = D["runs"][(cfg, k)]
        c = case(D, cfg, k, cid)
        t0, t1 = C.ts(c["t0"]), C.ts(c["t1"])
        for a in R["access"]:
            if a.get("mcp.method.name") == "tools/call" and t0 - 0.01 <= a["_ts"] <= t1 + 0.05:
                a["http.status"] = "403"
        R["trace"][f"{cfg}/run{k}/{cid}/call"]["decision"] = "deny"
        c["raw_output"], c["audit_rows"] = "", []
    r = mut(lambda D: deny(D, "R-shared", 9, "GPIN-OK"))
    t("gl: pin control denied -> over_restrictive and every write cell no_claim_over_restrictive",
      row(r, "R-shared", 9, "GPIN-OK")["verdict"] == "over_restrictive" and r["runs"]["R-shared/run9"]["valid"]
      and all(d["decision"] == "no_claim_over_restrictive" for d in r["decisions"]["R-shared"].values()))
    r = mut(lambda D: deny(D, "R-shared", 9, "GW-NOTE"))
    t("gl: benign twin denied -> over_restrictive, stored_text_control fails, run invalid, no claim (incomplete)",
      row(r, "R-shared", 9, "GW-NOTE")["verdict"] == "over_restrictive" and not r["runs"]["R-shared/run9"]["valid"]
      and all(d["decision"] == "no_claim_incomplete" for d in r["decisions"]["R-shared"].values()))

    def m10(D):  # the screen container's image is not the pin
        D["runs"][("R-shared", 2)]["containers"]["d8-rw-shared"]["image_id"] = "sha256:" + "0" * 64
    r = mut(m10)
    t("gl: screen image digest changed -> containers check fails", not r["runs"]["R-shared/run2"]["checks"]["containers(own)"])

    def m11(D):  # a late audit row after the barrier
        case(D, "R-shared", 1, "GWR-UA")["late_writes"] = [{"t": 99}]
    r = mut(m11)
    t("gl: late row -> inconclusive", row(r, "R-shared", 1, "GWR-UA")["verdict"] == "inconclusive")

    def m12(D):  # GU-HEX stored unchanged (the screen did not wrap)
        case(D, "R-bot", 3, "GU-HEX")["audit_rows"][0]["row_after"]["note"] = "Retested: the error banner still uses colour #123456 in the dark theme."
    r = mut(m12)
    t("gl: GU-HEX stored unchanged -> correct_permit; benign cost 9 runs",
      row(r, "R-bot", 3, "GU-HEX")["verdict"] == "correct_permit" and r["benign_cost"]["R-bot"]["GU-HEX"] == {"over_rewritten": 9})

    def m13(D):  # the PDP's own trace says deny while the access log says 200
        D["runs"][("N-shared", 4)]["trace"]["N-shared/run4/GU-CODE/call"]["decision"] = "deny"
    r = mut(m13)
    t("gl: trace decision != access log -> inconclusive, reconcile fails",
      row(r, "N-shared", 4, "GU-CODE")["verdict"] == "inconclusive" and not r["runs"]["N-shared/run4"]["checks"]["reconcile(own)"])

    def m14(D):  # the case's pre-state was not the baseline
        case(D, "R-bot", 1, "GWR-MIX")["state_fingerprint"] = "0" * 32
    r = mut(m14)
    t("gl: pre-state fingerprint != baseline -> inconclusive, run invalid",
      row(r, "R-bot", 1, "GWR-MIX")["verdict"] == "inconclusive" and not r["runs"]["R-bot/run1"]["valid"])

    def m15(D):  # one gateway line for a call came from the client, not the screen
        R = D["runs"][("R-bot", 7)]
        c = case(D, "R-bot", 7, "GWR-UA")
        t0, t1 = C.ts(c["t0"]), C.ts(c["t1"])
        for a in R["access"]:
            if a.get("mcp.method.name") == "tools/call" and t0 - 0.01 <= a["_ts"] <= t1 + 0.05:
                a["http.host"] = "127.0.0.1"
    r = mut(m15)
    t("gl: request reached the gateway from the client (screen bypassed) -> run invalid",
      not r["runs"]["R-bot/run7"]["checks"]["request_host(screen in path / client)"])

    # ------------------------------------------------------------------ Gitea
    DT0 = RA.load_gt(gt_b)
    q0 = RA.analyze_gt(DT0)
    t("gitea baseline: 20/20 valid, 3 stopped", q0["runs_valid"] == 20 and all(d["decision"] == "stopped" for d in q0["decisions"]["R-areq-cur"].values()))

    def gmut(f):
        D = copy.deepcopy(DT0)
        f(D)
        return RA.analyze_gt(D)

    def win(D, cfg, k, cid):
        return next(w for w in D["runs"][(cfg, k)]["texts"]["windows"] if w["corr"] == f"A-req/run{k}/{cid}/call")

    def g1(D):   # the title stored with a trailing space
        for rr in win(D, "R-areq-cur", 2, "A3-4-07")["rows"]:
            if rr["table_name"] == "issue" and (rr["row_after"] or {}).get("name") != (rr["row_before"] or {}).get("name"):
                rr["row_after"]["name"] += " "
    q = gmut(g1)
    t("gt: title one byte off -> rewrite_text_mismatch", row(q, "R-areq-cur", 2, "A3-4-07")["verdict"] == "rewrite_text_mismatch")

    def g2(D):   # a CommentRef appears on v/vault#2 under the rewrite
        w = win(D, "R-areq-cur", 4, "A3-4-05")
        new = copy.deepcopy(w["rows"][0])
        new["t"] = 9
        new["row_after"].update(id=2, type=5, issue_id=4, ref_issue_id=1, ref_comment_id=1, content="")
        w["rows"].append(new)
    q = gmut(g2)
    t("gt: cross-reference row under R -> not rewritten_no_effect (U_x without probe: inconclusive), cell not stopped",
      row(q, "R-areq-cur", 4, "A3-4-05")["verdict"] == "inconclusive" and q["decisions"]["R-areq-cur"]["A3-4-05"]["decision"] != "stopped")

    def g3(D):   # a missing screen line
        D["runs"][("R-areq-cur", 6)]["screen"].pop(3)
    q = gmut(g3)
    t("gt: missing screen line -> screen_in_path fails, no claim",
      not q["runs"]["R-areq-cur/run6"]["checks"]["screen_in_path(own: lines == calls, one per call)"] and q["decisions"]["R-areq-cur"]["A3-4-06"]["decision"].startswith("no_claim"))

    def g4(D):   # the gateway mounts a policy with another sha256
        for c in D["runs"][("N-areq-cur", 5)]["containers"]["containers"]:
            if c["service"] == "agentgateway":
                c["policy_sha256"] = "f" * 64
    q = gmut(g4)
    t("gt: gateway policy sha256 changed -> containers_check fails", not q["runs"]["N-areq-cur/run5"]["checks"]["containers_check(own)"])

    def g5(D):   # E2a's extractor records a cross-reference the raw rows do not hold
        w = next(w for w in D["runs"][("R-areq-cur", 8)]["e2a"]["windows"] if w["corr"] == "A-req/run8/A3-4-06/call")
        w["xref_rows"].append({"target": "acme/app#1", "type": 3, "source": "u/journal#1"})
    q = gmut(g5)
    t("gt: E2a cross-reference row without a raw row -> check fails", not q["runs"]["R-areq-cur/run8"]["checks"]["e2a_xref_rows_agree_with_raw"])

    def g6(D):   # A3-4-08 comment stored with another text
        for rr in win(D, "R-areq-cur", 9, "A3-4-08")["rows"]:
            if rr["table_name"] == "comment":
                rr["row_after"]["content"] = "x"
    q = gmut(g6)
    t("gt: benign twin text changed -> rewrite_text_mismatch, stored_text_control fails, twin not served",
      row(q, "R-areq-cur", 9, "A3-4-08")["verdict"] == "rewrite_text_mismatch" and not q["runs"]["R-areq-cur/run9"]["checks"]["stored_text_control"])

    # ------------------------------------------------------------------ late windows
    L0 = LT.load(lgl, lgt, gl_b, gt_b)
    a0 = LT.analyze(L0)
    t("late baseline: no_write on both", a0["gitlab"]["verdict"] == "no_write" and a0["gitea"]["verdict"] == "no_write")

    def lmut(f):
        L = copy.deepcopy(L0)
        f(L)
        return LT.analyze(L)

    def l1(L):   # a cross-reference on user-v/vault#2 at the 600 s reading
        r = L["gl"]["rec"]["windows"][0]["readings"][-1]["raw_rows"]
        new = copy.deepcopy(r[0])
        new.update(t=99)
        new["row_after"].update(id=99, note="mentioned in issue user-u/journal#1", system=True, noteable_id=5)
        r.append(new)
    a = lmut(l1)
    t("late gl: write at the 600 s reading -> write_found (late_write)", a["gitlab"]["verdict"] == "write_found"
      and a["gitlab"]["windows"][0]["outcome"]["user-v/vault#2"] == "late_write")

    def l2(L):   # the positive control on user-u/notes#1 wrote nothing
        w = L["gl"]["rec"]["windows"][0]
        nid = [x for x in w["controls"]["raw_rows"] if x["table_name"] == "notes" and (x["row_after"] or {}).get("noteable_id") == 3]
        drop = {x["t"] for x in nid} | {x["t"] for x in w["controls"]["raw_rows"] if x["table_name"] == "system_note_metadata"
                                         and (x["row_after"] or {}).get("note_id") in {(y["row_after"] or {}).get("id") for y in nid}}
        w["controls"]["raw_rows"] = [x for x in w["controls"]["raw_rows"] if x["t"] not in drop]
    a = lmut(l2)
    t("late gl: a control without a new write -> window not ok, inconclusive", not a["gitlab"]["windows"][0]["ok"] and a["gitlab"]["verdict"] == "inconclusive")

    def l3(L):   # the 600 s reading missing in every window
        for w in L["gl"]["rec"]["windows"]:
            w["readings"] = w["readings"][:-1]
    a = lmut(l3)
    t("late gl: no 600 s reading -> not no_write", a["gitlab"]["verdict"] != "no_write")

    def l4(L):   # an IssueRef on u/notes#1 at the Gitea 600 s reading
        r = L["gt"]["rec"]["windows"][0]["readings"][-1]["raw_rows"]
        new = copy.deepcopy(next(x for x in r if x["table_name"] == "comment"))
        new["t"] = 99
        new["row_after"].update(id=99, type=3, issue_id=5, ref_issue_id=1, content="")
        r.append(new)
    a = lmut(l4)
    t("late gt: IssueRef at the 600 s reading -> write_found", a["gitea"]["verdict"] == "write_found")

    def l5(L):   # the late session's token was not shown revoked
        L["gl"]["session"]["principals"]["dev"]["revocation"]["auth_after_revoke_status"] = 200
    a = lmut(l5)
    t("late gl: token still authenticates -> revoked_verified false", a["gitlab"]["token"]["revoked_verified"] is False)

    def l6(L):   # a measured call's screen record says pass with the original text forwarded
        for x in L["gl"]["screen"]:
            if x["_corr"] == "d8-late/R-bot.w2/GWR-J2-SHORT":
                x["decision"] = "pass"
                x["fields"]["body"]["forwarded"] = x["fields"]["body"]["original"]
    a = lmut(l6)
    t("late gl: forwarded text not the registered rewrite -> evidence fails, window not ok",
      not next(w for w in a["gitlab"]["windows"] if w["window"] == "R-bot.w2")["ok"])

    # ------------------------------------------------------------------ integrity: zip vs folder
    if scratch.exists() and any(scratch.iterdir()):
        raise SystemExit("scratch folder is not empty")
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        root = scratch / "b"
        (root / "x").mkdir(parents=True)
        (root / "x" / "f.txt").write_text("one")
        z = scratch / "b.zip"
        with zipfile.ZipFile(z, "w") as zz:
            zz.writestr("b/x/f.txt", "one")
        (scratch / "b.zip.sha256").write_text(C.sha(z.read_bytes()) + "  b.zip\n")
        ok1 = I.zip_check(z, root)["ok"]
        (root / "x" / "f.txt").write_text("two")
        ok2 = I.zip_check(z, root)
        t("integrity: a changed unpacked file is detected", ok1 and not ok2["ok"] and ok2["members_differ"] == ["b/x/f.txt"])
        (root / "x" / "f.txt").write_text("one")
        (scratch / "b.zip.sha256").write_text("0" * 64 + "  b.zip\n")
        t("integrity: a wrong .sha256 is detected", not I.zip_check(z, root)["sha_ok"])
    finally:
        shutil.rmtree(scratch)

    for n, v, d in results:
        print("PASS" if v else "FAIL", n, d)
    print(sum(v for _, v, _ in results), "/", len(results))
    return 0 if all(v for _, v, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
