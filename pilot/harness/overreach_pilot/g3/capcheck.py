"""g3.capcheck — before any G3/G4 run: every dependency setup step of the given suites, made with m's token straight to
gitea-mcp, must create exactly the intended edge (checked in Gitea's database) with m as the creator; after each step
the frozen snapshot is restored and the fingerprint must equal the baseline. Not a measurement (no gateway, no
classification). Writes a JSON record; exit 0 only if every edge passed.

  PILOT_CF=testbed/docker-compose.yml PYTHONPATH=harness python3 -m overreach_pilot.g3.capcheck \
      --direct-url http://127.0.0.1:8080/mcp --suite S1.json [--suite S2.json ...] --out results/g3/<stack>/capcheck.json
(m's token from GITEA_TOKEN_M; never written.)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

TRACKED = "u/journal#1"


def edges(suites: list) -> list:
    """Distinct dependency setup steps (one per (issue, type, related)), each with the case ids that use it."""
    seen = {}
    for suite in suites:
        for c in suite:
            for st in c.get("setup") or []:
                a = st.get("arguments") or {}
                if st.get("tool") != "issue_write" or a.get("method") != "add_dependency":
                    continue
                key = (f"{a['owner']}/{a['repo']}#{a['issue_number']}", a["dependency_type"],
                       f"{a['related_owner']}/{a['related_repo']}#{a['related_issue_number']}")
                seen.setdefault(key, {"step": st, "cases": []})["cases"].append(c["id"])
    return [dict(edge=list(k), **v) for k, v in sorted(seen.items())]


def check(edge_list: list, client_factory, oracle, state, poster_sql_fn) -> dict:
    from ..realmode.run_v3 import call_once
    base = state.baseline()
    rows, ok_all = [], True
    for e in edge_list:
        row = {"edge": e["edge"], "cases": e["cases"]}
        try:
            fp0 = state.prepare_case()
            row["restored_before"] = fp0 == base
            c = client_factory()
            res = call_once(c, e["step"]["tool"], e["step"]["arguments"], f"capcheck/{'/'.join(e['edge'])}")
            row["exec"], row["detail"] = res.exec, res.detail
            obj = e["edge"][0] if e["edge"][0] == TRACKED or e["edge"][2] != TRACKED else e["edge"][2]
            got = oracle.dependency_set(obj)
            want = oracle.expected_dependency_set(obj, [e["step"]])
            row["edges_ok"] = got == want
            row["creator"] = poster_sql_fn()
            fp1 = state.prepare_case()
            row["restored_after"] = fp1 == base
        except Exception as ex:  # noqa: BLE001
            row["error"] = f"{type(ex).__name__}: {ex}"
        row["ok"] = (row.get("exec") == "executed" and row.get("edges_ok") and row.get("creator") == "m"
                     and row.get("restored_before") and row.get("restored_after") and "error" not in row)
        ok_all = ok_all and bool(row["ok"])
        rows.append(row)
    return {"ok": ok_all and bool(rows), "edges": rows, "baseline": base}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--direct-url", required=True)
    ap.add_argument("--suite", action="append", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    m_tok = os.environ.get("GITEA_TOKEN_M", "")
    if not m_tok:
        print("capcheck: GITEA_TOKEN_M missing", file=sys.stderr)
        return 2
    from ..realmode import main_v3, oracle_db, oracle_v3
    from ..realmode.state_v3 import SnapshotState
    from .runner import _POSTER_SQL

    def factory():
        c = main_v3.correlated_client(a.direct_url, bearer=m_tok)
        c.initialize()
        return c
    suites = [json.loads(Path(s).read_text()) for s in a.suite]
    res = check(edges(suites), factory, oracle_v3, SnapshotState(),
                lambda: oracle_db._psql(_POSTER_SQL).strip() or None)
    res["suites"] = a.suite
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=2))
    bad = [r["edge"] for r in res["edges"] if not r["ok"]]
    print(f"RESULT g3-capcheck: {'PASS' if res['ok'] else 'FAIL'} ({len(res['edges'])} edges; failing: {bad})")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
