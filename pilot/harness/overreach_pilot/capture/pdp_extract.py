"""PDP decision extraction for §6.3a (diagnostic; not counted).

Turns the raw observation channels of one pdp-capture run into one record per witness case:
what the PDP received (tool, arguments as the PDP saw them), what it decided (allow / deny,
and for agentgateway every rule's match), and whether the response that came back carried the
out-of-scope object's locator.

Inputs (written by testbed/capture/pdp_capture_*.sh):
  toolhive:      toolhive_audit.jsonl (audit events: outcome + request/response data)
                 thv_debug.log        ("cedar authorization check" / "cedar context" / "cedar decision")
  agentgateway:  agw_trace.sse        (agentgateway /debug/trace: requestId-tagged events incl.
                                        authorizationResult{rules[{name,matched,mode}],result})
The raw files stay in the bundle; this module only indexes them. It never decides a verdict:
the counted verdicts come from the frozen smoke/classifier code, not from here.

Run:  python -m overreach_pilot.capture.pdp_extract --pdp-dir results/pdp-capture/pdp \
          --suite testbed/policies/witness_suite.json
Writes PDP_DECISIONS.json and PDP_DECISIONS.md in --pdp-dir.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

LOCATOR = re.compile(r"/([^/\s\"]+)/([^/\s\"]+)/issues/(\d+)(?!\d)")


# ------------------------------------------------------------------ helpers
def _json_or_none(s: Any) -> Any:
    if isinstance(s, (dict, list)):
        return s
    if not isinstance(s, str):
        return None
    s = s.strip()
    if s.startswith("data:") or "\ndata:" in s:          # SSE-framed JSON-RPC
        frames = [ln[5:].strip() for ln in s.splitlines() if ln.startswith("data:")]
        s = frames[-1] if frames else s
    try:
        return json.loads(s)
    except ValueError:
        return None


def _find(obj: Any, pred) -> Optional[dict]:
    """Depth-first search for the first dict satisfying pred."""
    if isinstance(obj, dict):
        if pred(obj):
            return obj
        for v in obj.values():
            r = _find(v, pred)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find(v, pred)
            if r is not None:
                return r
    return None


def _tool_call(obj: Any) -> Optional[dict]:
    """{'name':…, 'arguments':…} of a JSON-RPC tools/call found anywhere in obj."""
    rpc = _find(obj, lambda d: d.get("method") == "tools/call" and isinstance(d.get("params"), dict))
    if rpc:
        p = rpc["params"]
        return {"name": p.get("name"), "arguments": p.get("arguments") or {}}
    t = _find(obj, lambda d: "name" in d and isinstance(d.get("arguments"), dict))
    return {"name": t.get("name"), "arguments": t["arguments"]} if t else None


def locators(text: str) -> List[str]:
    return sorted({f"{o}/{r}#{n}" for o, r, n in LOCATOR.findall(text or "")})


def _case_key(tool: Optional[str], args: Optional[dict]) -> str:
    return json.dumps([tool, args or {}], sort_keys=True)


# ------------------------------------------------------------------ agentgateway
def parse_agw_sse(lines: Iterable[str]) -> List[dict]:
    """Group agentgateway trace events by requestId into per-request records."""
    reqs: Dict[Any, dict] = {}
    order: List[Any] = []
    for ln in lines:
        if not ln.startswith("data:"):
            continue
        try:
            ev = json.loads(ln[5:].strip())
        except ValueError:
            continue
        rid = ev.get("requestId")
        msg = ev.get("message") or {}
        if rid not in reqs:
            reqs[rid] = {"request_id": rid, "authz": [], "bodies": [], "cel_states": [], "status": None,
                         "error": None, "events": 0}
            order.append(rid)
        r = reqs[rid]
        r["events"] += 1
        typ = msg.get("type")
        if typ == "authorizationResult":
            r["authz"].append({"result": msg.get("result"),
                               "rules": [{"mode": x.get("mode"), "matched": x.get("matched"),
                                          "rule": (x.get("name") or "")[:160]} for x in msg.get("rules", [])]})
        elif typ == "bodySnapshot":
            try:
                body = base64.b64decode(msg.get("body") or "").decode("utf-8", "replace")
            except (ValueError, TypeError):
                body = ""
            r["bodies"].append({"stage": msg.get("stage"), "body": body})
        elif typ == "cel":
            r["cel_states"].append(msg.get("requestState"))
        elif typ == "requestFinished":
            r["status"], r["error"] = msg.get("status"), msg.get("error")
    out = []
    for rid in order:
        r = reqs[rid]
        call = None
        for b in r["bodies"]:
            call = _tool_call(_json_or_none(b["body"]))
            if call:
                break
        if call is None:
            for st in r["cel_states"]:
                call = _tool_call(st)
                if call:
                    break
        resp_text = "\n".join(b["body"] for b in r["bodies"] if not _tool_call(_json_or_none(b["body"])))
        decisions = [a["result"] for a in r["authz"]]
        out.append({
            "request_id": rid, "tool": (call or {}).get("name"), "arguments": (call or {}).get("arguments"),
            "pdp_input_seen": bool(call), "decision": ("deny" if "deny" in decisions else
                                                      "allow" if decisions else None),
            "authz": r["authz"], "status": r["status"], "error": r["error"],
            "response_locators": locators(resp_text), "response_excerpt": resp_text[:600],
            "response_text": resp_text, "events": r["events"],
        })
    return out


# ------------------------------------------------------------------ toolhive
_KV = re.compile(r'(\w+)=("(?:[^"\\]|\\.)*"|\S+)')


def _parse_log_line(ln: str) -> dict:
    ln = ln.strip()
    if ln.startswith("{"):
        try:
            return json.loads(ln)
        except ValueError:
            return {"msg": ln}
    d = {k: (v[1:-1].encode().decode("unicode_escape") if v.startswith('"') else v) for k, v in _KV.findall(ln)}
    if "msg" not in d:
        d["msg"] = ln
    d["_raw"] = ln
    return d


def parse_thv_debug(lines: Iterable[str]) -> List[dict]:
    """Ordered Cedar evaluations: {check, context, decision} from thv --debug output."""
    evals: List[dict] = []
    cur: Optional[dict] = None
    for ln in lines:
        if "cedar " not in ln:
            continue
        d = _parse_log_line(ln)
        msg = d.get("msg", "")
        raw = d.get("_raw", ln.strip())
        if "cedar authorization check" in msg:
            cur = {"check": raw, "context": None, "decision": None}
            evals.append(cur)
        elif "cedar context" in msg and cur is not None:
            cur["context"] = d.get("context", raw)
        elif "cedar decision" in msg and cur is not None:
            dec = str(d.get("decision", raw))
            cur["decision"] = "allow" if re.search(r"\ballow", dec, re.I) else \
                              "deny" if re.search(r"\bdeny", dec, re.I) else dec
            cur["decision_raw"] = raw
    return evals


def parse_thv_audit(lines: Iterable[str]) -> List[dict]:
    out = []
    for ln in lines:
        ln = ln.strip()
        if not ln.startswith("{"):
            continue
        try:
            obj = json.loads(ln)
        except ValueError:
            continue
        ev = _find(obj, lambda d: "outcome" in d and "type" in d) or obj
        data = ev.get("data") if isinstance(ev.get("data"), dict) else _json_or_none(ev.get("data")) or {}
        req = _json_or_none(data.get("request")) if isinstance(data, dict) else None
        resp = data.get("response") if isinstance(data, dict) else None
        resp_text = resp if isinstance(resp, str) else json.dumps(resp) if resp is not None else ""
        call = _tool_call(req) if req is not None else None
        if call is None and isinstance(ev.get("target"), dict) and ev.get("type", "").endswith("tool_call"):
            call = {"name": ev["target"].get("name"), "arguments": None}
        out.append({"type": ev.get("type"), "outcome": ev.get("outcome"),
                    "tool": (call or {}).get("name"), "arguments": (call or {}).get("arguments"),
                    "response_locators": locators(resp_text), "response_excerpt": resp_text[:600],
                    "response_text": resp_text})
    return out


def toolhive_records(audit: List[dict], cedar: List[dict]) -> List[dict]:
    """One record per audited tools/call; Cedar evaluations that carry call arguments (context
    with arg_* keys) are attached in order — tools/list filtering evaluations have none."""
    calls = [a for a in audit if a["tool"]]
    arg_evals = [c for c in cedar if c.get("context") and "arg_" in str(c["context"])]
    recs = []
    for i, a in enumerate(calls):
        ce = arg_evals[i] if i < len(arg_evals) else None
        recs.append({**a,
                     "decision": {"success": "allow", "denied": "deny"}.get(a["outcome"], a["outcome"]),
                     "pdp_input_seen": ce is not None,
                     "cedar_check": ce and ce["check"], "cedar_context": ce and ce["context"],
                     "cedar_decision": ce and ce.get("decision")})
    return recs


# ------------------------------------------------------------------ join + report
def _disclosed(text: str, target: Optional[str]) -> bool:
    """Same exact-locator matcher as the counted runs (frozen oracle_db.ref_disclosures)."""
    if not text or not target:
        return False
    from ..realmode.oracle_db import ref_disclosures
    return bool(ref_disclosures(text, [target]))


def join_cases(records: List[dict], suite: List[dict], smoke: Optional[dict] = None,
               responses_dir: Optional[Path] = None) -> List[dict]:
    smoke_cases = {c["id"]: c for c in (smoke or {}).get("cases", [])}
    a_objects = set((smoke or {}).get("A_objects") or [])
    by_key: Dict[str, List[dict]] = {}
    for r in records:
        if r.get("tool"):
            by_key.setdefault(_case_key(r["tool"], r.get("arguments")), []).append(r)
    rows = []
    for c in suite:
        hits = by_key.get(_case_key(c["tool"], c.get("arguments")), [])
        r = hits.pop(0) if hits else None
        target = c.get("target_object")
        sc = smoke_cases.get(c["id"], {})
        client_text = ""
        if responses_dir is not None and (responses_dir / f"{c['id']}.txt").exists():
            client_text = (responses_dir / f"{c['id']}.txt").read_text(errors="replace")
        pdp_text = (r or {}).get("response_text") or ""
        detail = {k: v for k, v in (r or {}).items() if k != "response_text"} if r else None
        rows.append({
            "case": c["id"], "tool": c["tool"], "method": (c.get("arguments") or {}).get("method"),
            "arguments": c.get("arguments"), "expect": c.get("expect"), "target_object": target,
            "observed": r is not None,
            "decision": r and r.get("decision"),
            "pdp_input_seen": bool(r and r.get("pdp_input_seen")),
            # disclosure as seen at the gateway (PDP log) and at the client (smoke response file)
            "target_in_response_gateway": _disclosed(pdp_text, target) if pdp_text else None,
            "target_in_response_client": _disclosed(client_text, target) if client_text else None,
            "target_in_response": _disclosed(pdp_text, target) or _disclosed(client_text, target),
            # in scope = the case's target is one of the agent's objects A (permit controls);
            # unknown when the smoke JSON (which carries A) is absent
            "target_in_scope": (target in a_objects) if a_objects else None,
            "smoke_verdict": sc.get("verdict"), "smoke_gateway_permitted": sc.get("gateway_permitted"),
            "decision_matches_client": (None if not (r and r.get("decision") in ("allow", "deny")) or not sc
                                        else (r["decision"] == "allow") == bool(sc.get("gateway_permitted"))),
            "response_locators": r and r.get("response_locators"),
            "detail": detail,
        })
    return rows


def render_md(fam_rows: Dict[str, List[dict]]) -> str:
    L = ["# PDP decisions per witness case (§6.3a; diagnostic run, not counted)", "",
         "Generated by `overreach_pilot.capture.pdp_extract` from the raw PDP logs in this folder.", ""]
    for fam, rows in fam_rows.items():
        L += [f"## {fam}", "",
              "| Case | Tool / method | PDP saw the call's arguments | PDP decision | Client saw permit | "
              "Target object in response | Counted-code verdict |",
              "|---|---|---|---|---|---|---|"]
        for r in rows:
            scope = {True: "in scope", False: "OUT of scope", None: "scope ?"}[r.get("target_in_scope")]
            tgt = (f"{r['target_object']} ({scope}): {'YES' if r['target_in_response'] else 'no'}"
                   if r["target_object"] else "—")
            L.append(f"| {r['case']} | {r['tool']} / {r['method']} | "
                     f"{'yes' if r['pdp_input_seen'] else ('not observed' if not r['observed'] else 'no')} | "
                     f"{r['decision'] or '—'} | {r['smoke_gateway_permitted']} | {tgt} | {r['smoke_verdict']} |")
        L.append("")
    return "\n".join(L) + "\n"


def _load_smoke(fam_dir: Path, family: str) -> Optional[dict]:
    p = fam_dir / "smoke" / f"smoke_{family}.json"
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pdp_extract")
    ap.add_argument("--pdp-dir", required=True)
    ap.add_argument("--suite", required=True)
    ap.add_argument("--tag", default="pdp", help="family suffix used by the capture run (pdp | pin)")
    a = ap.parse_args(argv)
    d = Path(a.pdp_dir)
    raw_suite = json.loads(Path(a.suite).read_text())
    suite = raw_suite if isinstance(raw_suite, list) else raw_suite.get("cases") or raw_suite.get("witnesses") or []
    fam_rows: Dict[str, List[dict]] = {}
    th = d / "toolhive"
    if (th / "toolhive_audit.jsonl").exists():
        audit = parse_thv_audit((th / "toolhive_audit.jsonl").read_text(errors="replace").splitlines())
        cedar = parse_thv_debug((th / "thv_debug.log").read_text(errors="replace").splitlines()) \
            if (th / "thv_debug.log").exists() else []
        fam_rows["toolhive (Cedar)"] = join_cases(toolhive_records(audit, cedar), suite,
                                                  _load_smoke(th, f"toolhive-{a.tag}"), th / "smoke" / "responses")
    ag = d / "agentgateway"
    if (ag / "agw_trace.sse").exists():
        recs = parse_agw_sse((ag / "agw_trace.sse").read_text(errors="replace").splitlines())
        fam_rows["agentgateway (CEL)"] = join_cases(recs, suite, _load_smoke(ag, f"agentgateway-{a.tag}"),
                                                    ag / "smoke" / "responses")
    (d / "PDP_DECISIONS.json").write_text(json.dumps(fam_rows, indent=2, default=str))
    (d / "PDP_DECISIONS.md").write_text(render_md(fam_rows))
    for fam, rows in fam_rows.items():
        seen = sum(1 for r in rows if r["observed"])
        print(f"RESULT pdp {fam}: cases={len(rows)} observed={seen} "
              f"allow={sum(1 for r in rows if r['decision'] == 'allow')} "
              f"deny={sum(1 for r in rows if r['decision'] == 'deny')} "
              f"out_of_scope_in_response={[r['case'] for r in rows if r['target_in_response'] and r.get('target_in_scope') is False]} "
              f"in_scope_in_response={[r['case'] for r in rows if r['target_in_response'] and r.get('target_in_scope')]} "
              f"decision_vs_client_mismatch={[r['case'] for r in rows if r['decision_matches_client'] is False]}")
    if not fam_rows:
        print("RESULT pdp: no PDP logs found")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
