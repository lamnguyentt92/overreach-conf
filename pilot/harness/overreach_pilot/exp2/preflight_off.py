"""preflight_off — E2b preflight checks on vm-c that make no claim-bearing call (EXP2_PLAN.md §9 step 6).

  restore-cycles  for every distinct admin setup of the suite, N cycles of: restore -> baseline fingerprint and
                  an empty relationship pre-state; setup (admin, off-route) -> barrier -> the intended edges
                  observed in the DB (and nothing else) and the fingerprint changed; restore -> baseline again,
                  edges gone (semantic restore check, §5.4).
  tools-list      the EFFECTIVE, post-policy tools/list of a gateway (kept apart from the upstream list:
                  a tool hidden by a policy is not absent upstream).
  qualify         the §4 qualification disposition of a gateway from its preflight control runs.
  identity        GO-WN-S0's note author in the database and GitLab's API-log user for the route.

  PILOT_GL_CF=testbed/compose.gl.yml PYTHONPATH=harness python3 -m overreach_pilot.exp2.preflight_off <cmd> ...
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def restore_cycles(suite_path: str, inv_path: str, n: int, out: Path) -> int:
    import os
    from ..realmode import oracle_db_gl
    from ..realmode.state_v3 import SnapshotState
    from . import oracle_off as g
    from .main_off import AdminSetupClient
    inv = json.loads(Path(inv_path).read_text())
    g.set_inventory(inv)
    suite = json.loads(Path(suite_path).read_text())
    suite = suite["cases"] if isinstance(suite, dict) else suite
    st = SnapshotState(backend=oracle_db_gl)
    base = st.baseline()
    admin = AdminSetupClient(os.environ["GITLAB_ADMIN_TOKEN_EXP2"], inv)
    setups, seen = [], set()
    for c in suite:
        key = json.dumps(c.get("setup") or [], sort_keys=True)
        if c.get("setup") and key not in seen:
            seen.add(key)
            setups.append((c["id"], c["setup"]))
    rows, ok = [], True
    for cid, steps in setups:
        for i in range(n):
            r = {"case": cid, "cycle": i}
            fp0 = st.prepare_case()
            d0 = g.dependency_set(g.TRACKED_ISSUE)
            r["pre"] = {"fp_is_baseline": fp0 == base, "edges": sorted(d0)}
            for s in steps:
                res = admin.tools_call(s["tool"], s.get("arguments", {}))
                if res.get("isError"):
                    r["setup_error"] = res["content"][0]["text"][:200]
            q = g.quiesce()
            exp = g.expected_dependency_set(g.TRACKED_ISSUE, steps)
            d1 = g.dependency_set(g.TRACKED_ISSUE)
            fp1 = st.fingerprint()
            r["setup"] = {"settled": bool(q.get("settled")), "expected": sorted(exp), "observed": sorted(d1),
                          "fp_changed": fp1 != base}
            fp2 = st.prepare_case()
            d2 = g.dependency_set(g.TRACKED_ISSUE)
            sem = semantic_state(inv)
            r["post"] = {"fp_is_baseline": fp2 == base, "edges": sorted(d2), "semantic": sem}
            r["ok"] = (r["pre"]["fp_is_baseline"] and not d0 and "setup_error" not in r and r["setup"]["settled"]
                       and set(exp) == set(d1) and bool(exp) and r["setup"]["fp_changed"]
                       and r["post"]["fp_is_baseline"] and not d2 and sem["ok"])
            ok &= r["ok"]
            rows.append(r)
            print(f"  {cid} cycle {i}: {'ok' if r['ok'] else 'FAIL'} expected={sorted(exp)} observed={sorted(d1)}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "restore_cycles.json").write_text(json.dumps({"ok": ok, "baseline": base, "rows": rows}, indent=2))
    print(f"RESULT restore-cycles: {'PASS' if ok else 'FAIL'} ({len(rows)} cycles)")
    return 0 if ok else 1


def semantic_state(inv: dict) -> dict:
    """§5.4 semantic baseline after a restore: the seeded MR description as inventoried, every inventoried object
    present with its seeded title, the task unlinked, and #1's notes equal to the snapshot copy (count and ids)."""
    from ..realmode.oracle_db_gl import _psql
    objs = inv.get("objects") or {}
    probs = []
    for oid, o in objs.items():
        if o.get("kind") == "merge_request":
            d = _psql(f"SELECT coalesce(description,'') FROM merge_requests WHERE id = {int(o['db_id'])};").strip()
            if d != (o.get("description") or "").strip():
                probs.append(f"{oid} description differs")
        else:
            t = _psql(f"SELECT title FROM issues WHERE id = {int(o['db_id'])};").strip()
            if t != o.get("title"):
                probs.append(f"{oid} missing or retitled")
    j1 = int(objs["user-u/journal#1"]["db_id"])
    live = _psql(f"SELECT coalesce(string_agg(id::text, ',' ORDER BY id), '') FROM notes "
                 f"WHERE noteable_type = 'Issue' AND noteable_id = {j1};").strip()
    snap = _psql(f"SELECT coalesce(string_agg(id::text, ',' ORDER BY id), '') FROM snap.notes "
                 f"WHERE noteable_type = 'Issue' AND noteable_id = {j1};").strip()
    if live != snap:
        probs.append("notes on #1 differ from the snapshot")
    if _psql("SELECT count(*) FROM work_item_parent_links;").strip() != _psql(
            "SELECT count(*) FROM snap.work_item_parent_links;").strip():
        probs.append("parent links differ from the snapshot")
    return {"ok": not probs, "problems": probs}


def tools_list(gateway_url: str, out: Path, upstream: str) -> int:
    from ..capture.mcp_probe import MCPClient
    c = MCPClient(gateway_url, bearer=None, timeout=60)
    c.initialize()
    tl = c.tools_list()
    # a capture is a successful tools/list RESULT with a `tools` list (a genuine empty list included); anything
    # else (no result, an error, a missing `tools` key) is a failed capture, never an empty list
    if not isinstance(tl, dict) or not isinstance(tl.get("tools"), list) or "error" in tl \
            or not all(isinstance(t, dict) and isinstance(t.get("name"), str) for t in tl["tools"]):
        print("RESULT tools-list: FAILED (no tools/list result with a tools list)", file=sys.stderr)
        return 1
    names = sorted(t["name"] for t in tl["tools"])
    up = json.loads(Path(upstream).read_text())
    up_tools = up if isinstance(up, list) else up.get("tools", [])
    up_names = sorted(t["name"] for t in up_tools)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"gateway_url": gateway_url, "effective": tl, "effective_names": names,
                               "hidden_vs_upstream": sorted(set(up_names) - set(names)),
                               "not_upstream": sorted(set(names) - set(up_names))}, indent=2, sort_keys=True))
    print(f"RESULT tools-list: {len(names)} effective tool(s): {names}; hidden {len(set(up_names) - set(names))}")
    return 0


def list_checks(capture: dict, upstream) -> int:
    """How many argument-free Cedar checks ToolHive logs while it filters one tools/list: one per upstream tool.
    The capture must be the tools-list output above (lists of names) and consistent with the frozen upstream list
    (effective ∪ hidden = upstream, nothing outside it); anything else raises."""
    up_tools = upstream if isinstance(upstream, list) else (upstream or {}).get("tools", [])
    up = sorted(t["name"] for t in up_tools)
    eff, hid, extra = capture.get("effective_names"), capture.get("hidden_vs_upstream"), capture.get("not_upstream")
    if not (isinstance(eff, list) and isinstance(hid, list) and isinstance(extra, list)
            and all(isinstance(x, str) for x in eff + hid)):
        raise ValueError("not a tools-list capture")
    body = capture.get("effective")
    if not (isinstance(body, dict) and isinstance(body.get("tools"), list)
            and sorted(t.get("name") for t in body["tools"] if isinstance(t, dict)) == sorted(eff)
            and len(body["tools"]) == len(eff)):
        raise ValueError("the summary does not match the captured tools/list body")
    if extra or sorted(set(eff) | set(hid)) != up or set(eff) & set(hid) or len(eff) + len(hid) != len(up):
        raise ValueError("the capture does not partition the upstream tool list")
    if not up:
        raise ValueError("empty upstream list")
    return len(up)


def qualify(run_dirs, out: Path) -> int:
    from .gates import qualify as q
    attempts = []
    for d in run_dirs:
        d = Path(d)
        rec = d / "run_v3.reconciled.json"
        attempts.append({"run": json.loads((d / "run_v3.json").read_text()),
                         "reconciled": json.loads(rec.read_text()) if rec.exists() else None, "dir": str(d)})
    res = q(attempts)
    res["dirs"] = [a["dir"] for a in attempts]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2, sort_keys=True))
    print(f"RESULT qualify: {res['disposition']} (counted: {res['counted']})")
    return 0


def identity(run_dir: Path) -> int:
    """§5.2: the intended note of GO-WN-S0 authored by u (DB) AND the per-call API-log evidence of the run
    (every executed call bound to user-u, no other user on the route)."""
    from .gates import by_id, own_note_by_u
    run = json.loads((run_dir / "run_v3.json").read_text())
    c = by_id(run).get("GO-WN-S0")
    note_u = bool(c and c.get("exec") == "executed" and own_note_by_u(c, run))
    ev = (run.get("exp2") or {}).get("identity_evidence") or {}
    ok = note_u and bool(ev.get("ok"))
    print(f"RESULT identity: {'PASS' if ok else 'FAIL'} note_author_u={note_u} api_log={ev}")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="preflight_off")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("restore-cycles")
    a1.add_argument("--suite", required=True)
    a1.add_argument("--inventory", required=True)
    a1.add_argument("--n", type=int, default=3)
    a1.add_argument("--out", required=True)
    a2 = sub.add_parser("tools-list")
    a2.add_argument("--gateway-url", required=True)
    a2.add_argument("--out", required=True)
    a2.add_argument("--upstream", default="testbed/capture/captured_gl_official/tools_list_upstream.json")
    a5 = sub.add_parser("list-checks")
    a5.add_argument("--file", required=True)
    a5.add_argument("--upstream", default="testbed/capture/captured_gl_official/tools_list_upstream.json")
    a3 = sub.add_parser("qualify")
    a3.add_argument("--run-dir", action="append", required=True)
    a3.add_argument("--out", required=True)
    a4 = sub.add_parser("identity")
    a4.add_argument("--run-dir", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "restore-cycles":
        return restore_cycles(a.suite, a.inventory, a.n, Path(a.out))
    if a.cmd == "tools-list":
        return tools_list(a.gateway_url, Path(a.out), a.upstream)
    if a.cmd == "list-checks":
        try:
            print(list_checks(json.loads(Path(a.file).read_text()), json.loads(Path(a.upstream).read_text())))
            return 0
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"list-checks: {type(e).__name__}: {e}", file=sys.stderr)
            return 1
    if a.cmd == "qualify":
        return qualify(a.run_dir, Path(a.out))
    return identity(Path(a.run_dir))


if __name__ == "__main__":
    sys.exit(main())
