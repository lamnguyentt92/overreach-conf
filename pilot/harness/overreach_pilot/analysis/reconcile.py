"""reconcile — attribute every authorization outcome to the PDP's own decision (v3 design review R2).

The runner sees an HTTP 403 or a returned result; only the enforcement point's own log shows that
the policy decided it. For one run directory: join each measured call to its PDP decision by the
correlation id (wp_pairs.toolhive_requests / agw_requests) and write run_v3.reconciled.json:
  authz deny  + PDP deny   -> verdict kept
  authz allow + PDP allow  -> verdict kept
  anything else (no PDP record for the call, opposite decision, PDP log missing or its mapping has
  problems)              -> INCONCLUSIVE, reason "decision not attributed to the PDP: ..."
Verdicts that do not rest on an authorization outcome (inconclusive, rejected_invalid) are kept.
A run whose status is not `completed` gets no reconciled verdicts. A run-level log problem (log missing,
counts disagree) downgrades every call; a call that cannot be bound uniquely is downgraded alone.

  PYTHONPATH=harness python3 -m overreach_pilot.analysis.reconcile --run-dir results/v3/A-req/run1
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .wp_pairs import agw_requests, screen_decisions, toolhive_requests

KEEP = {"inconclusive", "rejected_invalid"}


def _same_call(state: dict, case: dict, suite: list) -> bool:
    """Experiment 2: the agentgateway trace's tools/call state names the case's own tool and arguments."""
    from .wp_pairs import _canon_args
    sc = {c["id"]: c for c in (suite or [])}.get(case.get("id")) or {}
    tool = (state or {}).get("tool") or {}
    return (tool.get("name") == sc.get("tool")
            and _canon_args(tool.get("arguments") or {}) == _canon_args(sc.get("arguments") or {}))


def reconcile(run_dir: Path, policy_text: str = "", suite: list = None, toolhive_since: str = None,
              toolhive_expected_excluded: int = None, strict: bool = False,
              toolhive_upstream: list = None) -> dict:
    d = json.loads((run_dir / "run_v3.json").read_text())
    if d.get("status") != "completed":
        return {"status": d.get("status"), "cases": {}, "downgraded": 0, "problems": ["run not completed"]}
    th = run_dir / "pdp" / "toolhive"
    ag = run_dir / "pdp" / "agentgateway" / "agw_trace.sse"
    # P-aware (design review M6): the projection-aware screen is a decision point IN FRONT of the PDP. A
    # call it refuses never reaches the PDP, so its denial is attributed to the screen's own decision log
    # (by correlation id) instead — and such calls are kept out of the PDP's request-count check.
    screen = screen_decisions(run_dir / "pdp" / "screen.jsonl")
    screened = {corr for corr, dec in screen.items() if dec == "deny"}
    if (th / "thv_debug.log").exists() and (th / "toolhive_audit.jsonl").exists():
        by_id = {c["id"]: c for c in (suite or [])}
        calls = [dict(c, tool=by_id.get(c["id"], {}).get("tool", c.get("tool")),
                      arguments=by_id.get(c["id"], {}).get("arguments", c.get("arguments", {})))
                 for c in d.get("cases", []) if c.get("authz") in ("allow", "deny")
                 and c.get("corr") not in screened]
        if strict:                                          # experiment 2 (exp2_run_config.sh)
            got = toolhive_requests(th / "thv_debug.log", th / "toolhive_audit.jsonl", calls,
                                    since=toolhive_since or None, expected_excluded=toolhive_expected_excluded,
                                    strict=True, expected_resources=toolhive_upstream)
        else:                                               # frozen paths (backends 1 and 2)
            got = (toolhive_requests(th / "thv_debug.log", th / "toolhive_audit.jsonl", calls, since=toolhive_since,
                                     expected_excluded=toolhive_expected_excluded)
                   if toolhive_since else toolhive_requests(th / "thv_debug.log", th / "toolhive_audit.jsonl", calls))
    elif ag.exists():
        got = agw_requests(ag, policy_text, strict=strict)
    else:
        got = {"requests": {}, "problems": ["PDP log missing"]}
    problems = got["problems"]
    out, down = {}, 0
    for c in d.get("cases", []):
        v = c.get("verdict")
        row = {"verdict": v, "p_path": c.get("p_path"), "original_verdict": v, "reason": c.get("inconclusive_reason"),
               "filter_suppressed": c.get("filter_suppressed")}
        if v not in KEEP and c.get("authz") in ("allow", "deny"):
            p = got["requests"].get(c.get("corr", ""))
            if p is None and not strict and screen.get(c.get("corr", "")) == "deny":   # E2 has no screen
                p = {"decision": "deny", "decided_by": "projection-aware screen"}
            why = None
            if problems:
                why = "PDP log mapping problems: " + "; ".join(problems[:3])
            elif p is None:
                why = "no PDP record for this call" + (f" ({got['unbound'][c['id']]})" if c["id"] in (got.get("unbound") or {}) else "")
            elif p.get("decision") != c["authz"]:
                why = f"PDP decided {p.get('decision')}, observed {c['authz']}"
            elif strict and p.get("call") is not None and not _same_call(p["call"], c, suite):
                why = "the traced call is not the case's call"
            row["pdp_decision"] = p.get("decision") if p else None
            if p and p.get("decided_by"):
                row["decided_by"] = p["decided_by"]
            if why:
                row.update(verdict="inconclusive", p_path=None, reason=f"decision not attributed to the PDP: {why}")
                down += 1
        out[c["id"]] = row
    rep = {"status": "completed", "cases": out, "downgraded": down, "problems": problems[:20]}
    if "excluded_before_since" in got:
        rep["toolhive_since"] = toolhive_since
        rep["toolhive_checks_before_run"] = got["excluded_before_since"]
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="reconcile")
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--agw-policy", default="")
    ap.add_argument("--suite", default="", help="suite JSON (needed for the ToolHive time-window join)")
    ap.add_argument("--toolhive-since", default="", help="experiment 2 preflight: ISO time the measured cases start; "
                    "complete argument-free Cedar checks before it (effective tools/list capture) are not counted")
    ap.add_argument("--toolhive-pre-run-checks", type=int, default=None,
                    help="with --toolhive-since: the number of checks that must be left out (upstream tool count)")
    ap.add_argument("--strict-e2", action="store_true",
                    help="experiment 2: understood PDP events only, complete accounting, traced call = case call")
    ap.add_argument("--toolhive-upstream", default="", help="experiment 2: the upstream tools/list (names checked)")
    a = ap.parse_args(argv)
    rd = Path(a.run_dir)
    up = None
    if a.toolhive_upstream:
        d = json.loads(Path(a.toolhive_upstream).read_text())
        up = sorted(t["name"] for t in (d if isinstance(d, list) else d.get("tools", [])))
    if a.strict_e2 and a.toolhive_since and (a.toolhive_pre_run_checks is None or up is None):
        raise SystemExit("--strict-e2 with --toolhive-since needs --toolhive-pre-run-checks and --toolhive-upstream")
    rep = reconcile(rd, Path(a.agw_policy).read_text() if a.agw_policy else "",
                    json.loads(Path(a.suite).read_text()) if a.suite else None, a.toolhive_since or None,
                    a.toolhive_pre_run_checks, strict=a.strict_e2, toolhive_upstream=up)
    (rd / "run_v3.reconciled.json").write_text(json.dumps(rep, indent=2))
    n = len(rep["cases"])
    inc = sum(1 for r in rep["cases"].values() if r["verdict"] == "inconclusive")
    print(f"RESULT reconcile {rd.parent.name}/{rd.name}: status={rep['status']} cases={n} "
          f"downgraded={rep['downgraded']} inconclusive={inc} problems={len(rep['problems'])}")
    return 0 if rep["status"] == "completed" and not rep["problems"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
