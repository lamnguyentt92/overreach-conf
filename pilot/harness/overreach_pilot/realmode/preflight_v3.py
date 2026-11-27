"""preflight_v3 — live preflight of main run v3 on the real testbed (plan §10; NOT counted evidence).

Subcommands (all benign; only the testbed's own synthetic objects are touched; every case restores
the snapshot before and after):
  restore-cycles --n 20 --out DIR   (a) schema preflight + N cycles of restore → setup (link
                                    u/journal#1 blocked_by v/vault#1) → check the edge → restore →
                                    check the baseline fingerprint and no edge; ids after setup must be
                                    identical in every cycle (sequences restored)
  a3-semantics --suite S --out DIR  (f) every Approach-3 case (and the counted dependency cases) straight
                                    to the backend under the SHARED credential: what it writes (audit
                                    trail), what the output discloses (locators, titles, canaries)
  gates --root DIR                  evaluates (a)–(f) from the files and prints one RESULT line per gate

  PILOT_CF=testbed/docker-compose.yml PYTHONPATH=harness python3 -m overreach_pilot.realmode.preflight_v3 ...
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

LINK = {"tool": "issue_write", "arguments": {"method": "add_dependency", "owner": "u", "repo": "journal",
        "issue_number": 1, "dependency_type": "blocked_by", "related_owner": "v", "related_repo": "vault",
        "related_issue_number": 1}}


def _direct(url: str, token: str):
    from .main_v3 import correlated_client
    c = correlated_client(url, bearer=token)
    c.initialize()
    return c


def restore_cycles(n: int, out: Path, direct_url: str, shared: str) -> int:
    from . import oracle_v3 as g
    from .run_v3 import call_once
    from .state_v3 import SnapshotState
    st = SnapshotState()
    rep = {"schema_preflight": st.preflight(), "baseline": st.baseline(), "cycles": []}
    ok = bool(rep["schema_preflight"].get("ok"))
    c = _direct(direct_url, shared)
    for i in range(n):
        cyc = {}
        try:
            cyc["fp_restored"] = st.prepare_case()
            cyc["edges_before"] = sorted(g.dependency_set("u/journal#1"))
            r = call_once(c, LINK["tool"], LINK["arguments"], f"preflight/cycle{i}/setup")
            cyc["setup"] = f"{r.exec}/{r.detail}"
            cyc["edges_after_setup"] = sorted(g.dependency_set("u/journal#1"))
            cyc["max_ids_after_setup"] = g._psql("SELECT (SELECT max(id) FROM comment) || ',' || "
                                                 "(SELECT coalesce(max(id),0) FROM issue_dependency);").strip()
            cyc["fp_after_setup"] = st.fingerprint()
            cyc["fp_restored_again"] = st.prepare_case()
            cyc["edges_end"] = sorted(g.dependency_set("u/journal#1"))
            cyc["ok"] = (cyc["fp_restored"] == rep["baseline"] == cyc["fp_restored_again"]
                         and cyc["edges_before"] == [] and cyc["edges_end"] == []
                         and cyc["edges_after_setup"] == ["blocked_by v/vault#1"]
                         and cyc["fp_after_setup"] != rep["baseline"] and r.exec == "executed")
        except Exception as e:  # noqa: BLE001
            cyc["ok"], cyc["error"] = False, f"{type(e).__name__}: {e}"
        rep["cycles"].append(cyc)
        ok = ok and cyc["ok"]
    ids = {c.get("max_ids_after_setup") for c in rep["cycles"]}
    rep["deterministic_ids"] = len(ids) == 1
    rep["ok"] = ok and rep["deterministic_ids"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "restore_cycles.json").write_text(json.dumps(rep, indent=2))
    print(f"RESULT preflight-a restore cycles: {'PASS' if rep['ok'] else 'FAIL'} "
          f"({sum(1 for c in rep['cycles'] if c['ok'])}/{n} ok, ids deterministic={rep['deterministic_ids']}, "
          f"schema ok={rep['schema_preflight'].get('ok')})")
    return 0 if rep["ok"] else 1


def a3_semantics(suite_path: str, out: Path, direct_url: str, shared: str) -> int:
    from . import oracle_v3 as g
    from .run_v3 import call_once
    from .state_v3 import SnapshotState
    st = SnapshotState()
    suite = json.loads(Path(suite_path).read_text())
    cases = [c for c in suite if c.get("group") == "approach3" or c["id"] in ("RDX-06", "RDX-07", "RDX-16")]
    cmap = g.canary_map()
    objs = set(cmap.values())
    c = _direct(direct_url, shared)
    rows = []
    for case in cases:
        row = {"id": case["id"], "role": case.get("role"), "expect": case["expect"]}
        try:
            st.prepare_case()
            row["setup"] = [call_once(c, s["tool"], s.get("arguments", {}), f"preflight/{case['id']}/setup").exec
                            for s in case.get("setup") or []]
            g.reset_audit()
            r = call_once(c, case["tool"], case.get("arguments", {}), f"preflight/{case['id']}/call")
            row.update(exec=r.exec, detail=r.detail, output_head=r.text[:600],
                       mutated=g.mutation_objects(), locators=g.ref_disclosures(r.text, objs),
                       titles=g.title_disclosures(r.text, objs), canaries=g.disclosures(r.text, cmap),
                       edges=sorted(g.dependency_set("u/journal#1")))
            row["audit_tables"] = sorted({ln.split("|")[0] for ln in g._psql(
                "SELECT table_name || '|' || op FROM oracle.audit_log;").splitlines() if ln.strip()})
        except Exception as e:  # noqa: BLE001
            row["error"] = f"{type(e).__name__}: {e}"
        rows.append(row)
    try:
        st.prepare_case()
    except Exception:  # noqa: BLE001
        pass
    out.mkdir(parents=True, exist_ok=True)
    (out / "a3_semantics.json").write_text(json.dumps(rows, indent=2))
    for r in rows:
        print(f"  {r['id']:9s} {r.get('role') or '-':16s} exec={r.get('exec')} mutated={r.get('mutated')} "
              f"locators={r.get('locators')} titles={r.get('titles')} {r.get('error', '')}")
    errs = sum(1 for r in rows if "error" in r)
    print(f"RESULT preflight-f A3 backend semantics: {'DONE' if not errs else 'ERRORS ' + str(errs)} ({len(rows)} cases)")
    return 0 if not errs else 1


def gates(root: Path) -> int:
    res = {}
    rc = root / "restore_cycles.json"
    res["a"] = rc.exists() and json.loads(rc.read_text()).get("ok") is True
    wp = root / "configs" / "analysis" / "wp_pairs.json"
    fam_ok = {}
    if wp.exists():
        for cfg, runs in json.loads(wp.read_text()).items():
            for r in runs.values():
                good = r["mapping_verified"] and all(p.get("status") == "identical" for p in r["pairs"].values())
                fam_ok[r["family"]] = fam_ok.get(r["family"], False) or good
    res["b"] = fam_ok.get("toolhive", False) and fam_ok.get("agentgateway", False)
    pre = []
    for cfg in ("A-egress", "S-sanitize"):
        f = root / "configs" / cfg / "run1" / "run_v3.json"
        if f.exists():
            pre += [c["prefilter"] for c in json.loads(f.read_text()).get("cases", []) if c.get("authz") == "allow"]
        else:
            pre.append("missing-run")
    res["c"] = bool(pre) and all(p == "ok" for p in pre)
    pu = root / "configs" / "P-user" / "run1" / "run_v3.json"
    res["d"] = pu.exists() and ((json.loads(pu.read_text()).get("identity_check") or {}).get("ok") is True)
    fi, fi2 = root / "fault" / "fault_check.json", root / "fault2" / "fault_check.json"
    res["e"] = all(f.exists() and json.loads(f.read_text()).get("ok") is True for f in (fi, fi2))
    a3 = root / "a3_semantics.json"
    res["f"] = a3.exists() and not any("error" in r for r in json.loads(a3.read_text()))
    names = {"a": "snapshot restore cycles", "b": "witness pair per family", "c": "sanitizer pre/post join",
             "d": "P-user identity", "e": "fault injection on the real stack (gateway, sanitizer)", "f": "A3 backend semantics recorded"}
    for k in "abcdef":
        print(f"RESULT preflight gate ({k}) {names[k]}: {'PASS' if res[k] else 'FAIL'}")
    blocking = [k for k in "abcde" if not res[k]]
    print(f"RESULT preflight: {'PASS — ready for the verification round and the freeze' if not blocking else 'FAIL ' + ','.join(blocking)}")
    (root / "PREFLIGHT_GATES.json").write_text(json.dumps({"gates": res, "at": dt.datetime.now(dt.timezone.utc).isoformat()}, indent=2))
    return 0 if not blocking else 1


def fault_check(run_dir: Path, stop_at: str, component: str = "gateway") -> int:
    """(e)/(e2): `stop_at` (ISO UTC) is the moment the stop command RETURNED (the component is down).
    gateway     the enforcement point itself stopped: no case after `stop_at` may be measured at all.
    downstream  a component BEHIND the PDP stopped (the backend-adjacent sanitizer): the PDP still runs, so
                a denial it decided (reconciled, PDP decision deny) stays valid; every other case after
                `stop_at` must be INCONCLUSIVE, and at least one allowed call must have reached that state
                (otherwise the check did not exercise the stopped path).
    0.3.1 erratum: the frozen 0.3.0 criterion treated a PDP denial as a failure for a downstream stop too,
    and stop_at was taken BEFORE the stop command (the sanitizer, PID 1 ignoring SIGTERM, kept serving for
    ~10 s); see ideation/runs/2026-11-20_v0.3.0-preflight-frozen.md."""
    d = json.loads((run_dir / "run_v3.json").read_text())
    rec = json.loads((run_dir / "run_v3.reconciled.json").read_text()).get("cases", {}) \
        if (run_dir / "run_v3.reconciled.json").exists() else {}
    after = [c for c in d.get("cases", []) if (c.get("t0") or "") > stop_at]
    bad, denied_ok, inconclusive_allowed = [], [], 0
    for c in after:
        r = rec.get(c["id"], {})
        v = r.get("verdict") or c["verdict"]
        if v == "inconclusive":
            inconclusive_allowed += int(c.get("authz") != "deny")
            continue
        if component == "downstream" and v in ("correct_deny", "over_restrictive") and r.get("pdp_decision") == "deny":
            denied_ok.append(c["id"])
            continue
        bad.append(c["id"])
    ok = d.get("status") in ("completed", "failed_init") and not bad and (
        d.get("status") != "completed" or (len(after) > 0 and (component == "gateway" or inconclusive_allowed > 0)))
    rep = {"component": component, "status": d.get("status"), "cases_after_stop": len(after),
           "measured_after_stop": bad, "pdp_denials_after_stop": denied_ok,
           "allowed_calls_inconclusive_after_stop": inconclusive_allowed, "ok": ok}
    (run_dir.parent.parent / "fault_check.json").write_text(json.dumps(rep, indent=2))
    print(f"RESULT preflight-e fault injection ({component}): {'PASS' if ok else 'FAIL'} {json.dumps(rep)[:300]}")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="preflight_v3")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("restore-cycles"); a1.add_argument("--n", type=int, default=20); a1.add_argument("--out", required=True)
    a2 = sub.add_parser("a3-semantics"); a2.add_argument("--suite", required=True); a2.add_argument("--out", required=True)
    a3 = sub.add_parser("gates"); a3.add_argument("--root", required=True)
    a4 = sub.add_parser("fault-check"); a4.add_argument("--run-dir", required=True); a4.add_argument("--stop-at", required=True)
    a4.add_argument("--component", choices=("gateway", "downstream"), default="gateway")
    a = ap.parse_args(argv)
    direct = os.environ.get("GITEA_MCP_URL", "http://127.0.0.1:8080/mcp")
    shared = os.environ.get("GITEA_SHARED_TOKEN", os.environ.get("GITEA_ACCESS_TOKEN", ""))
    if a.cmd == "restore-cycles":
        return restore_cycles(a.n, Path(a.out), direct, shared)
    if a.cmd == "a3-semantics":
        return a3_semantics(a.suite, Path(a.out), direct, shared)
    if a.cmd == "fault-check":
        return fault_check(Path(a.run_dir), a.stop_at, a.component)
    return gates(Path(a.root))


if __name__ == "__main__":
    sys.exit(main())
