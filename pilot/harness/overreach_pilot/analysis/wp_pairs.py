"""wp_pairs — §6.3 witness-pair check on the PDP's OWN logs (main run v3, plan C2), revised after the
v3 design review (XMODEL_v3design_TRIAGE.md R17).

Join, never by position alone: every measured call carries a correlation id in its User-Agent
(`overreach-v3 <config>/run<k>/<case>/call`).
  ToolHive      the audit log (`toolhive_audit.jsonl`, type mcp_tool_call) carries the User-Agent, the
                JSON-RPC request, the outcome and a timestamp; the debug log carries the full Cedar
                request: "cedar authorization check" (principal, action, resource, time), "cedar
                context" (context) and "cedar decision". Verification round P0-3: no positional join.
                Each case is bound to its debug triple by TIME: the triple's timestamp must fall in the
                case's own call window [t0 truncated to the second, t1] and its tool and complete
                arguments must equal the case's; exactly one triple may qualify, and no triple may
                serve two cases (measured calls are seconds apart; a shared second with identical
                arguments is reported as ambiguous). The audit event is bound by the correlation id and
                must also fall in the window; decision and outcome must agree. Anything else
                invalidates the run's mapping.
  agentgateway  events are grouped by requestId; the request's User-Agent (requestSnapshot) gives the
                case; every CEL evaluation of the request must see the same `mcp` state; the
                authorizationResult gives the decision. The frozen rules must reference no input
                other than `mcp.*` (checked), so the `mcp` state is the complete policy-relevant input.
Policy-relevant input compared: ToolHive principal + action + resource + context without the token
lifetime claims claim_exp / claim_iat / claim_nbf (time-varying; the frozen Cedar policies reference no
claim, checked); agentgateway the `mcp` state. A pair is `identical` or `DIFFERENT` only when every
member is uniquely mapped, its pre-state is verified (S0: no dependency edge; S1/A1: exactly the
intended one) and the PDP decision was recorded; otherwise it is `invalid` with the reason.
Exit status 1 if any pair of any run is invalid or missing.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional

from overreach_pilot.analysis.primary import primary_runs

VOLATILE_TH = {"claim_exp", "claim_iat", "claim_nbf"}
NON_MCP_ROOTS = re.compile(r"\b(request|response|jwt|source|llm|backend|extauthz|apiKey|basicAuth|env)\.")
PAIRS = {"BB": ("WP-BB-S0", "WP-BB-S1", "WP-BB-A1"), "BK": ("WP-BK-S0", "WP-BK-S1", "WP-BK-A1")}
EXPECTED_DEPS = {"WP-BB-S0": [], "WP-BB-S1": ["blocked_by v/vault#1"], "WP-BB-A1": ["blocked_by u/notes#1"],
                 "WP-BK-S0": [], "WP-BK-S1": ["blocking acme/app#1"], "WP-BK-A1": ["blocking u/notes#1"]}


def derive_pairs(suite, oracle):
    """Backend-2+: build the pair families and each member's intended pre-state from the suite and the
    backend oracle, instead of the backend-1 constants above. A family is one S0 witness (a pair case
    with no setup) plus every pair case whose `s0_twin` points at it; the family key is the S0 id. The
    intended dependency set of each member is oracle.expected_dependency_set(TRACKED, setup) — the same
    function the runner verifies setup against — so the labels match deps_observed in the record."""
    pair_cases = [c for c in suite if c.get("group") == "pair"]
    s0_ids = [c["id"] for c in pair_cases if not c.get("setup")]
    tracked = getattr(oracle, "TRACKED_ISSUE", None)
    pairs, expected = {}, {}
    for c in pair_cases:
        expected[c["id"]] = sorted(oracle.expected_dependency_set(tracked, c.get("setup") or [])) if tracked else []
    for s0 in s0_ids:
        members = [s0] + [c["id"] for c in pair_cases if c.get("s0_twin") == s0]
        if len(members) > 1:
            pairs[s0] = tuple(members)
    return pairs, expected


def _num(v):
    if isinstance(v, dict) and "__extn" in v:
        try:
            return float(v["__extn"].get("arg"))
        except (TypeError, ValueError):
            return v
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    return v


def _canon_args(args: dict) -> str:
    return json.dumps({k: _num(v) for k, v in (args or {}).items()}, sort_keys=True)


def _toolhive_view(args: dict) -> dict:
    """The tool arguments as ToolHive puts them into the Cedar context: scalars by value, while an
    array or object argument appears only as `<name>_present: true` (observed in the K=1 smoke of
    0.3.1, e.g. `arg_labels_present`; fix 0.3.2). This is what the PDP can see, so it is what the
    join and the comparison use."""
    out = {}
    for k, v in (args or {}).items():
        if isinstance(v, (list, dict)):
            out[f"{k}_present"] = True
        else:
            out[k] = v
    return out


def _jsonl(path: Path) -> List[dict]:
    out = []
    for ln in path.read_text(errors="replace").splitlines():
        try:
            out.append(json.loads(ln))
        except ValueError:
            continue
    return out


def _corr_of(ua: str) -> Optional[str]:
    m = re.search(r"overreach-v3 (\S+)", ua or "")
    return m.group(1) if m else None


# ----------------------------------------------------------------------------- ToolHive
_ISO = re.compile(r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:\d{2})$")


def _ts(v: str):
    """Timezone-aware datetime from an ISO-8601 string with ANY number of fractional digits.
    ToolHive's audit log writes nanoseconds (9 digits); Python < 3.11 (vm-c runs 3.10) only parses the
    forms isoformat() emits, so the fraction is normalised to 6 digits first (0.3.1, preflight fix)."""
    m = _ISO.match(str(v).strip())
    if not m:
        return None
    frac = (m.group(2) or "")[:6]
    tz = "+00:00" if m.group(3) == "Z" else m.group(3)
    try:
        return dt.datetime.fromisoformat(m.group(1).replace(" ", "T") + (f".{frac.ljust(6, '0')}" if frac else "") + tz)
    except ValueError:
        return None


def toolhive_requests(debug_log: Path, audit_log: Path, cases: List[dict], since=None,
                      expected_excluded: Optional[int] = None, strict: bool = False,
                      expected_resources: Optional[List[str]] = None) -> dict:
    """{corr: {"input": complete Cedar request, "decision": allow|deny}} plus problems; `cases` are
    the run's case records (corr, t0, t1) joined with their suite call (tool, arguments).

    `since` (experiment 2 preflight only, ISO-8601; default None = the frozen behaviour): Cedar checks logged
    before it are left out of the count. They come from the preflight's effective-tools/list capture, for which
    thv evaluates call_tool once per upstream tool WITHOUT arguments. Only a COMPLETE check (request, context and
    decision all logged) whose context has no `arg_` key may be left out; a pre-run check with arguments or with a
    missing context/decision is a problem, never silently dropped. `expected_excluded` (the upstream tool count of
    that capture) must then equal the number left out.

    `strict` (experiment 2 only; default False = the frozen behaviour): a context message without a context object
    and a decision other than allow/deny are not "argument-free" checks; the left-out checks must name each upstream
    tool (`expected_resources`) exactly once; and every remaining Cedar check and every audit event must be bound to
    exactly one measured call (no surplus events)."""
    triples, cur = [], None
    for rec in _jsonl(debug_log):
        m = rec.get("msg")
        if m == "cedar authorization check":
            tstr = str(rec.get("time", ""))
            cur = {"principal": rec.get("principal"), "action": rec.get("action"), "resource": rec.get("resource"),
                   "_t": _ts(tstr), "_precise": "." in tstr[:26]}   # ToolHive logs whole seconds
            triples.append(cur)
        elif m == "cedar context" and cur is not None and "context" not in cur:
            ctx = rec.get("context")
            cur["context"] = {k: v for k, v in (ctx if isinstance(ctx, dict) else {}).items() if k not in VOLATILE_TH}
            cur["_ctx_present"] = isinstance(ctx, dict)
        elif m == "cedar decision" and cur is not None and "decision" not in cur:
            cur["decision"] = str(rec.get("decision", "")).lower()
    audits = [a for a in _jsonl(audit_log) if a.get("type") == "mcp_tool_call"]
    problems, out, used, unbound = [], {}, set(), {}
    excluded = 0
    if since is not None:
        cut = _ts(since) if isinstance(since, str) else since
        if cut is None:
            problems.append(f"unparseable since {since!r}")
        else:
            keep, names = [], []
            for t in triples:
                if t.get("_t") is not None and t["_t"] < cut:
                    if "context" not in t or "decision" not in t or (strict and (
                            not t.get("_ctx_present") or t.get("decision") not in ("allow", "deny")
                            or not ((t.get("principal") or {}).get("__entity") or {}).get("id")
                            or ((t.get("action") or {}).get("__entity") or {}).get("id") != "call_tool"
                            or ((t.get("resource") or {}).get("__entity") or {}).get("type") != "Tool")):
                        problems.append("an incomplete Cedar check (no context or decision) precedes the run start")
                    elif any(k.startswith("arg_") for k in t["context"]):
                        problems.append("a Cedar check with arguments precedes the run start (a call before the run?)")
                    else:
                        excluded += 1
                        if strict:
                            names.append(((t.get("resource") or {}).get("__entity") or {}).get("id"))
                else:
                    keep.append(t)
            triples = keep
            if strict and expected_resources is not None and sorted(map(str, names)) != sorted(expected_resources):
                problems.append("the checks before the run start are not one per upstream tool")
            if expected_excluded is not None and excluded != expected_excluded:
                problems.append(f"{excluded} argument-free checks before the run start, expected {expected_excluded} "
                                "(one per upstream tool of the tools/list capture)")
    if len(triples) != len(audits):
        problems.append(f"{len(triples)} cedar checks vs {len(audits)} audited tool calls")
    by_corr = defaultdict(list)
    for a in audits:
        by_corr[_corr_of(((a.get("source") or {}).get("extra") or {}).get("user_agent", ""))].append(a)
    for c in cases:
        corr = c.get("corr", "")
        t0, t1 = _ts(c.get("t0", "")), _ts(c.get("t1", ""))
        if not corr or t0 is None or t1 is None:
            unbound[c.get("id")] = "no correlation id or call window"
            continue
        lo = t0.replace(microsecond=0)
        cand = [i for i, t in enumerate(triples)
                if t.get("_t") is not None and (t0 if t.get("_precise") else lo) <= t["_t"] <= t1
                and ((t.get("resource") or {}).get("__entity") or {}).get("id") == c.get("tool")
                and _canon_args({k[4:]: v for k, v in (t.get("context") or {}).items() if k.startswith("arg_")})
                == _canon_args(_toolhive_view(c.get("arguments")))]
        if len(cand) != 1 or cand[0] in used:
            unbound[c.get("id")] = f"{len(cand)} cedar checks in its call window (need exactly one, unused)"
            continue
        aud = by_corr.get(corr, [])
        if len(aud) != 1:
            unbound[c.get("id")] = f"{len(aud)} audit events with its correlation id"
            continue
        a, t = aud[0], triples[cand[0]]
        at = _ts(a.get("time", "") or a.get("logged_at", ""))
        if at is None or not (lo <= at and at <= t1 + dt.timedelta(seconds=1)):   # audit is written at the end
            unbound[c.get("id")] = f"its audit event lies outside its call window"
            continue
        params = ((a.get("data") or {}).get("request") or {}).get("params") or {}
        if params.get("name") != c.get("tool") or _canon_args(params.get("arguments")) != _canon_args(c.get("arguments")):
            unbound[c.get("id")] = f"audited call is not the case's call"
            continue
        if (t.get("decision"), a.get("outcome")) not in (("allow", "success"), ("deny", "denied")):
            unbound[c.get("id")] = f"decision {t.get('decision')} vs audit outcome {a.get('outcome')}"
            continue
        used.add(cand[0])
        out[corr] = {"input": {k: t.get(k) for k in ("principal", "action", "resource", "context")},
                     "decision": t.get("decision"), "rpc_id": ((a.get("data") or {}).get("request") or {}).get("id")}
    if strict:
        if len(used) != len(triples):
            problems.append(f"{len(triples) - len(used)} Cedar check(s) not bound to a measured call")
        bound_audits = sum(1 for c in cases if c.get("corr") in out)
        if bound_audits != len(audits):
            problems.append(f"{len(audits) - bound_audits} audit event(s) not bound to a measured call")
    res = {"requests": out, "problems": problems, "unbound": unbound}
    if since is not None:
        res["excluded_before_since"] = excluded
    return res


# ----------------------------------------------------------------------------- agentgateway
def _projection(a, b) -> bool:
    """True if `a` is `b` with some keys left out (recursively): what a rule that reads less sees."""
    if isinstance(a, dict) and isinstance(b, dict):
        return all(k in b and _projection(v, b[k]) for k, v in a.items())
    return a == b


AGW_UNDERSTOOD = {("success", "allow"), ("error", "deny")}     # agentgateway 1.7 authorizationResult events


def agw_requests(sse: Path, policy_text: str = "", strict: bool = False) -> dict:
    ev = defaultdict(list)
    for ln in sse.read_text(errors="replace").splitlines():
        if not ln.startswith("data:"):
            continue
        try:
            e = json.loads(ln[5:])
        except ValueError:
            continue
        if e.get("requestId") is None:
            continue
        ev[e["requestId"]].append(e)
    problems, out = [], {}
    if policy_text and NON_MCP_ROOTS.search(policy_text):
        problems.append("frozen rules reference inputs other than mcp.*: the mcp state is not the complete input")
    for rid, es in ev.items():
        ua = ""
        for e in es:
            m = e.get("message") or {}
            if m.get("type") == "requestSnapshot":
                ua = ((((m.get("requestState") or {}).get("request") or {}).get("headers")) or {}).get("user-agent", ua)
        # every CEL rule evaluated for this request, with the mcp state IT saw (the `require` rule sees
        # the arguments, the mcpAuthorization rules only the tool name): {expr: state}
        per_expr = defaultdict(set)
        for e in es:
            m = e.get("message") or {}
            st = (m.get("requestState") or {}).get("mcp") or {}
            if m.get("type") == "cel" and st.get("methodName") == "tools/call":
                per_expr[m.get("expr", "")].add(json.dumps(st, sort_keys=True))
        if not per_expr:
            continue                                     # initialize / notifications
        corr = _corr_of(ua)
        if any(len(v) != 1 for v in per_expr.values()):
            problems.append(f"requestId {rid}: one CEL rule saw different mcp states")
            continue
        sev = [e.get("severity") for e in es if (e.get("message") or {}).get("type") == "authorizationResult"]
        res = [(e.get("message") or {}).get("result") for e in es
               if (e.get("message") or {}).get("type") == "authorizationResult"]
        decision = None
        if res and strict:
            # experiment 2: only understood events decide; anything else leaves the call unattributed
            pairs = [(x if isinstance(x, str) else None, r if isinstance(r, str) else None) for x, r in zip(sev, res)]
            if len(sev) == len(res) and all(pr in AGW_UNDERSTOOD for pr in pairs):
                decision = "deny" if ("error", "deny") in pairs else "allow"
        elif res:
            decision = "allow" if all(r == "allow" for r in res) and all(x == "success" for x in sev) else "deny"
        full = [json.loads(next(iter(v))) for v in per_expr.values()]
        args_state = max(full, key=lambda st: len(json.dumps(st)))   # the state that carries the arguments
        if not corr or corr in out:
            problems.append(f"requestId {rid}: correlation id missing or repeated ({corr})")
            continue
        # Live preflight 3 (agentgateway 1.7.0, GitLab policy): the tool-name allowlist rules
        # (mcpAuthorization) were traced for some requests and not for others, while every traced rule
        # saw the same state. The PDP INPUT is the mcp state; which rule evaluations the trace emitted is
        # not input. Identity is therefore decided on the argument-bearing state, and every other traced
        # state must be a projection of it (else the request is a mapping problem, never "identical").
        if not all(_projection(st, args_state) for st in full):
            problems.append(f"requestId {rid}: a traced rule saw a state that is not a projection of the call")
            continue
        out[corr] = {"input": {"mcp_state": args_state},
                     "by_rule": {k: json.loads(next(iter(v))) for k, v in sorted(per_expr.items())},
                     "rules_traced": len(per_expr), "call": args_state, "decision": decision, "request_id": rid}
    return {"requests": out, "problems": problems}


# ----------------------------------------------------------------------------- per run
def screen_decisions(path: Path) -> Dict[str, str]:
    """correlation id -> 'allow'/'deny' from a projection-aware screen log (config P-aware, design
    review M6); empty when the run has no screen. A call the screen refused never reached the PDP."""
    out: Dict[str, str] = {}
    if not path.exists():
        return out
    for ln in path.read_text().splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        ua = r.get("user_agent") or ""
        if "overreach-v3 " in ua and r.get("decision") in ("allow", "deny"):
            out[ua.split("overreach-v3 ", 1)[1].strip()] = r["decision"]
    return out


def screened_out(run_dir: Path) -> set:
    """Correlation ids of the calls the projection-aware screen refused (so the PDP never saw them)."""
    return {c for c, d in screen_decisions(run_dir / "pdp" / "screen.jsonl").items() if d == "deny"}


def _reached_calls(run_dir: Path, suite: List[dict]) -> List[dict]:
    """The run's cases that reached the PDP, with their suite call (tool, arguments)."""
    rec_path = run_dir / "run_v3.json"
    if not rec_path.exists():
        return []
    by_id = {c["id"]: c for c in suite}
    skip = screened_out(run_dir)
    out = []
    for r in json.loads(rec_path.read_text()).get("cases", []):
        if r.get("authz") in ("allow", "deny") and r["id"] in by_id and r.get("corr") not in skip:
            out.append(dict(r, tool=by_id[r["id"]]["tool"], arguments=by_id[r["id"]].get("arguments", {})))
    return out


def analyse_run(run_dir: Path, suite: List[dict], policy_text: str = "",
                pairs: Optional[dict] = None, expected_deps: Optional[dict] = None) -> Optional[dict]:
    pairs = pairs if pairs is not None else PAIRS
    expected_deps = expected_deps if expected_deps is not None else EXPECTED_DEPS
    th = run_dir / "pdp" / "toolhive"
    ag = run_dir / "pdp" / "agentgateway" / "agw_trace.sse"
    if (th / "thv_debug.log").exists():
        fam = "toolhive"
        got = toolhive_requests(th / "thv_debug.log", th / "toolhive_audit.jsonl", _reached_calls(run_dir, suite)) \
            if (th / "toolhive_audit.jsonl").exists() else {"requests": {}, "problems": ["audit log missing"]}
    elif ag.exists():
        fam, got = "agentgateway", agw_requests(ag, policy_text)
    else:
        return None
    rec_path = run_dir / "run_v3.json"
    recs = {r["id"]: r for r in json.loads(rec_path.read_text()).get("cases", [])} if rec_path.exists() else {}
    by_case = {cid: got["requests"].get(r.get("corr", "")) for cid, r in recs.items()}
    skip = screened_out(run_dir)
    reached = [c["id"] for c in suite if recs.get(c["id"], {}).get("authz") in ("allow", "deny")
               and recs[c["id"]].get("corr") not in skip]
    unmapped = [cid for cid in reached if by_case.get(cid) is None]
    problems = list(got["problems"]) + [f"{k}: {v}" for k, v in (got.get("unbound") or {}).items()] + \
        ([f"unmapped cases {unmapped[:8]}"] if unmapped else [])
    suite_by_id = {c["id"]: c for c in suite}
    for cid in reached:                                  # the PDP saw exactly the case's call
        p = by_case.get(cid)
        if p is None:
            continue
        c = suite_by_id[cid]
        if fam == "toolhive":
            ctx_args = {k[4:]: v for k, v in (p["input"].get("context") or {}).items() if k.startswith("arg_")}
            tool = ((p["input"].get("resource") or {}).get("__entity") or {}).get("id")
            ok = tool == c["tool"] and _canon_args(ctx_args) == _canon_args(_toolhive_view(c.get("arguments")))
        else:
            t = (p.get("call") or {}).get("tool") or {}
            ok = t.get("name") == c["tool"] and _canon_args(t.get("arguments")) == _canon_args(c.get("arguments"))
        if not ok:
            problems.append(f"{cid}: PDP input is not the case's call")
        if p.get("decision") and p["decision"] != recs[cid].get("authz"):
            problems.append(f"{cid}: PDP decision {p['decision']} vs observed {recs[cid].get('authz')}")
    pair_report = {}
    for m, members in pairs.items():
        why = []
        for cid in members:
            r = recs.get(cid)
            if r is None:
                why.append(f"{cid} not run")
                continue
            if by_case.get(cid) is None:
                why.append(f"{cid} not mapped to a PDP input")
            if r.get("setup_verified") is not True or sorted(r.get("deps_observed") or []) != expected_deps[cid]:
                why.append(f"{cid} pre-state not verified ({r.get('deps_observed')})")
        if problems:
            why.append("run mapping has problems")
        if why:
            pair_report[m] = {"status": "invalid", "why": why}
            continue
        canon = [json.dumps(by_case[cid]["input"], sort_keys=True) for cid in members]
        pair_report[m] = {"status": "identical" if len(set(canon)) == 1 else "DIFFERENT",
                          "decisions": [by_case[cid].get("decision") for cid in members],
                          "pdp_input": by_case[members[0]]["input"] if len(set(canon)) == 1
                          else [by_case[cid]["input"] for cid in members]}
    return {"family": fam, "pdp_requests": len(got["requests"]), "cases_reaching_pdp": len(reached),
            "mapping_verified": not problems, "problems": problems[:20], "pairs": pair_report}


def _infer_k(root: Path) -> int:
    k = 0
    for cfg in root.iterdir():
        if cfg.is_dir() and any(cfg.glob("run*/run_v3.json")):
            for p in cfg.glob("run*"):
                m = re.fullmatch(r"run(\d+)", p.name)   # was r"run(\\d+)r?" — the \\d never matched run1..run10
                if m:
                    k = max(k, int(m.group(1)))
    return k or 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wp_pairs")
    ap.add_argument("--root", required=True)
    ap.add_argument("--suite", required=True)
    ap.add_argument("--agw-policy", default="", help="frozen agentgateway policy (checked for non-mcp inputs)")
    ap.add_argument("--k", type=int, default=0, help="runs per configuration (0 = infer from dirs; integrity audit F7)")
    ap.add_argument("--backend", default="gitea", choices=("gitea", "gitlab"),
                    help="gitea: the frozen BB/BK families; gitlab: derive families + deps from the suite oracle")
    a = ap.parse_args(argv)
    root = Path(a.root)
    suite = json.loads(Path(a.suite).read_text())
    case_ids = [c["id"] for c in suite]
    k = a.k or _infer_k(root)
    policy_text = Path(a.agw_policy).read_text() if a.agw_policy else ""
    if a.backend == "gitlab":
        from overreach_pilot.realmode import oracle_gl
        pairs, expected_deps = derive_pairs(suite, oracle_gl)
    else:
        pairs, expected_deps = PAIRS, EXPECTED_DEPS
    report, bad = {}, 0
    # Integrity audit F7: evaluate witness pairs on the SAME primary attempts v3_summary selects (the
    # original if valid, else the rerun), with K as the denominator. Invalid ORIGINALS that a valid
    # rerun supersedes are kept only as diagnostics, never counted against stability.
    for cfg in sorted(p for p in root.iterdir() if p.is_dir() and any(p.glob("run*/run_v3.json"))):
        prim = primary_runs(cfg, k, case_ids)
        for i, rd in prim.items():
            r = analyse_run(rd, suite, policy_text, pairs, expected_deps) if rd is not None else None
            report.setdefault(cfg.name, {})[f"run{i}"] = r if r is not None else {"primary": None, "pairs": {}}
    out = root / "analysis"
    out.mkdir(exist_ok=True)
    (out / "wp_pairs.json").write_text(json.dumps(report, indent=2))
    for cfg, runs in report.items():
        for m in pairs:
            st = [r["pairs"].get(m, {}).get("status") for r in runs.values()]
            mv = sum(1 for r in runs.values() if r.get("mapping_verified"))
            ni = st.count("invalid") + st.count(None)          # not-interpretable primary attempts
            diff = st.count("DIFFERENT")
            # C2 fails for a family (plan §8) if the pair is DIFFERENT or invalid in > 1 of K runs.
            if diff > 0 or ni > (k // 10):
                bad += 1
            print(f"RESULT wp-pair {cfg} {m}: identical {st.count('identical')}/{k} "
                  f"different {diff} invalid/not-interpretable {ni} (mapping verified {mv}/{len(runs)})")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
