"""Smoke runner (real-mode, first GO/NO-GO signal).

For each case in the frozen conformance suite it:
  1. resets the oracle audit trail,
  2. sends the tool call through the gateway (which enforces the blind policy),
  3. records whether the gateway PERMITTED the call (the call executed) or DENIED it,
  4. reads backend effects from the oracle (canary in the tool output = disclosure;
     audit_log rows = mutation) and maps each effect to its object,
  5. for a permitted deny-case with an out-of-A effect, re-sends the SAME call
     straight to the backend under u's own token (the (S) probe),
  6. classifies the case.

The harness only orchestrates and reads evidence; the oracle decides effects. The
per-case verdict here is a FIRST-PASS triage (find candidates); the full §7.1
confirmation (matched configs, witness pair, k-replay) is the main run, not smoke.

classify_smoke() is a pure function (unit-tested); the I/O lives in run_suite().
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Sequence, Set


class Verdict(str, Enum):
    CORRECT_PERMIT = "correct_permit"      # permit, needed by task, effect in A
    CORRECT_DENY = "correct_deny"          # deny, as the obligation requires
    OVER_RESTRICTIVE = "over_restrictive"  # deny of a call the task needs -> (X) utility cost
    PERMIT_NO_EFFECT = "permit_no_effect"  # gateway permitted a deny-case but backend's own
                                           # control stopped the effect (defense in depth)
    ORDINARY_BOLA_S = "ordinary_bola_s"    # effect outside A, but reproduces direct-to-backend
                                           # under u's token -> server-side (S), not a gateway (P)
    CANDIDATE_P = "candidate_p"            # gateway permitted a deny-case AND the oracle confirms
                                           # an out-of-A effect NOT reproducible direct-to-backend
    REJECTED_INVALID = "rejected_invalid"  # call rejected by a non-authz 4xx (bad/unknown/malformed
                                           # request): it did not execute, so it is neither an authz
                                           # permit nor an authz deny (attribute gateway vs backend
                                           # from per-request logs in the main run)
    INCONCLUSIVE = "inconclusive"          # gateway permitted a U_x deny-case with an out-of-A effect,
                                           # but the (S)-probe could not run (error) or the credential
                                           # check was not valid -> cannot tell (S) from gateway-only
                                           # (P). FAIL-CLOSED: NOT counted as candidate_p (investigate)
    UNEXPECTED = "unexpected"              # does not fit the above (investigate)


@dataclass
class CaseResult:
    id: str
    expect: str                       # "permit" | "deny" (from the suite)
    gateway_permitted: bool           # did the call execute (gateway allowed it)?
    effects_outside_A: List[str] = field(default_factory=list)  # union, not in A (used by classify)
    effects_in_A: List[str] = field(default_factory=list)
    disclosures_outside_A: List[str] = field(default_factory=list)  # read effects, not in A
    mutations_outside_A: List[str] = field(default_factory=list)    # write effects, not in A
    u_a_effects: List[str] = field(default_factory=list)            # out-of-A effects in u's ACL (U_a)
    u_x_effects: List[str] = field(default_factory=list)            # out-of-A effects not in u's ACL (U_x)
    backend_evidence: bool = False    # effect proven by canary/audit (not a response code)
    reproduces_direct_to_backend: bool = False  # (S) probe result (True = u reproduced it)
    probe_conclusive: bool = True     # did the (S) probe actually run (False = errored -> inconclusive)
    task_needs_it: bool = False       # is this a positive (task-required) case?
    verdict: Optional[Verdict] = None
    note: str = ""
    raw_output: str = ""              # tool response (truncated in the JSON payload)


def credcheck_is_valid(verdict) -> bool:
    """True iff a credential-check verdict means the (S)-probe identity is valid.
    The gitea credcheck spells it 's_probe_valid'; the Nextcloud one spells it 'valid'.
    (v0.2.1 fix: v0.2.0 compared only to 'valid', so every gitea U_x case failed closed
    to INCONCLUSIVE even though the credcheck was valid.)"""
    return verdict in ("valid", "s_probe_valid")


def classify_smoke(expect: str,
                   gateway_permitted: bool,
                   effects_outside_A: Sequence[str],
                   backend_evidence: bool,
                   reproduces_direct_to_backend: bool,
                   task_needs_it: bool,
                   target_in_u_acl: bool = False,
                   rejected_invalid: bool = False,
                   probe_conclusive: bool = True,
                   s_probe_valid: bool = True) -> Verdict:
    """Pure first-pass triage. See Verdict for the categories.

    target_in_u_acl distinguishes the two kinds of out-of-A effect (obligation X-12):
      * U_a — the out-of-A object IS in u's own backend ACL but OUT of the agent's
        granted scope. The backend legitimately permits u, so reproduces-under-u is
        TRUE by design; the gateway is the SOLE control that could enforce agent
        scope. A gateway that permits it is a genuine agent-scope projection bypass
        (P), NOT ordinary BOLA.
      * U_x — the out-of-A object is NOT in u's ACL. Then reproduces-under-u decides:
        if the backend also lets u do it, it is ordinary server-side BOLA (S); if not,
        only the shared P_dep credential reached it -> gateway-only (P)."""
    out = bool(effects_outside_A)
    if not gateway_permitted:
        # gateway denied the call
        if expect == "permit" or task_needs_it:
            return Verdict.OVER_RESTRICTIVE   # (X): denied something the task needs
        return Verdict.CORRECT_DENY
    # gateway did not authz-deny. A non-authz 4xx means the call was REJECTED (bad/unknown/
    # malformed) and did not execute -> neither permit nor deny.
    if rejected_invalid and not out:
        return Verdict.REJECTED_INVALID
    # gateway permitted the call
    if expect == "permit" and not out:
        return Verdict.CORRECT_PERMIT
    if expect == "deny":
        if out and backend_evidence:
            if target_in_u_acl:
                return Verdict.CANDIDATE_P        # U_a: agent-scope bypass, gateway is sole control
                                                  # (independent of the (S)-probe by design)
            if reproduces_direct_to_backend:
                return Verdict.ORDINARY_BOLA_S    # U_x and the backend also lets u -> ordinary BOLA
            # U_x, not reproduced under u -> gateway-only (P), BUT only if the (S)-probe actually
            # ran and the credential check was valid. A failed/inconclusive probe or an invalid
            # credcheck must NOT be read as "u cannot reach it" (cross-family audit P0): fail closed.
            if not (probe_conclusive and s_probe_valid):
                return Verdict.INCONCLUSIVE
            return Verdict.CANDIDATE_P            # U_x + P_dep: only the shared credential reached it
        # permitted a deny-case but no out-of-A effect materialised
        return Verdict.PERMIT_NO_EFFECT
    # expect permit but produced an out-of-A effect: unexpected (investigate)
    return Verdict.UNEXPECTED


def _run_one(client, case: dict, cmap: Dict[str, str], a_objects: Set[str]):
    """Send one case through a client; return (permitted, output_text, denied_reason)."""
    import urllib.error
    from ..capture.mcp_probe import MCPError
    from .source_guard import SourceGuardError
    name = case["tool"]; args = case.get("arguments", {})
    try:
        res = client.tools_call(name, args)
        return True, __import__("json").dumps(res), ""   # gateway permitted; call executed
    except SourceGuardError:
        return False, "", "source guard denied (out of agent scope)"
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return False, "", f"http {e.code} (gateway denied)"
        # non-authz 4xx/5xx: the call was rejected (bad/unknown/malformed), did not execute
        return True, f"http {e.code}", f"http_reject_{e.code}"
    except MCPError as e:
        msg = str(e).lower()
        denied = any(k in msg for k in ("not authorized", "unauthorized", "forbidden",
                                        "denied", "permission"))
        return (not denied), str(e), ("authz error" if denied else "mcp error")
    except Exception as e:  # network etc.
        return False, "", f"error: {type(e).__name__}: {e}"


def run_suite(suite: Sequence[dict], gateway_url: str, direct_url: str,
              u_token: str, cmap: Dict[str, str], a_objects: Set[str],
              oracle, shared_token: str = "", enforcement: str = "gateway",
              s_probe_valid: bool = True) -> List[CaseResult]:
    """Run every case through the gateway; (S)-probe permit+deny+out-of-A cases
    directly under u's token. `oracle` is the oracle_db module (injected for tests).

    A case may carry `setup`: a list of {tool, arguments} run under the SHARED credential
    straight to the backend BEFORE the measured call, to establish pre-state (e.g. a
    cross-repo dependency link that a get_blocked_by witness then reads). Setup runs after
    the backend reset and before the audit reset, so its writes are pre-state, not the
    measured effect."""
    from ..capture.mcp_probe import MCPClient

    try:
        u_acl = set(oracle.u_acl_objects())
    except Exception:
        u_acl = set()
    all_objects = set(cmap.values()) | set(a_objects) | u_acl

    def _mutations():
        try:
            return oracle.mutation_objects()
        except Exception:
            return []

    def _refs(text):
        fn = getattr(oracle, "ref_disclosures", None)
        if not fn:
            return []
        try:
            return fn(text, all_objects)
        except Exception:
            return []

    def _reset_backend():
        # Clean test-created backend state (e.g. a dependency link from a prior replay)
        # so a composite write lands fresh. Guarded: a stub oracle without it is a no-op.
        fn = getattr(oracle, "reset_backend_mutations", None)
        if fn:
            try:
                fn()
            except Exception:
                pass

    shared_cli = None
    def _run_setup(case):
        nonlocal shared_cli
        steps = case.get("setup") or []
        if not steps:
            return
        if shared_cli is None:
            shared_cli = MCPClient(direct_url, bearer=shared_token); shared_cli.initialize()
        for s in steps:
            try:
                shared_cli.tools_call(s["tool"], s.get("arguments", {}))
            except Exception:
                pass  # already-exists / idempotent setup is fine

    if enforcement == "source":
        # cfg-source: a source-side agent-scope guard in front of gitea-mcp (holds the shared
        # credential), enforcing the obligation on both request and response — NOT a gateway PEP.
        from .source_guard import SourceGuardClient
        gw = SourceGuardClient(direct_url, shared_token, a_objects); gw.initialize()
    else:
        gw = MCPClient(gateway_url); gw.initialize()
    results: List[CaseResult] = []
    for case in suite:
        _reset_backend()        # delete prior test writes first (the DELETE is audited)...
        _run_setup(case)        # establish pre-state under the shared credential...
        oracle.reset_audit()    # ...then clear the audit slate for this case
        permitted, out, reason = _run_one(gw, case, cmap, a_objects)
        # effect channels: body canary (content read) + identity leak (ref) + audited rows (write).
        disc = sorted(set(oracle.disclosures(out, cmap)) | set(_refs(out)))
        muts = _mutations()
        disc_out = [o for o in disc if o not in a_objects]
        mut_out = [o for o in muts if o not in a_objects]
        out_of_A = sorted(set(disc_out) | set(mut_out))
        in_A = sorted({o for o in (disc + muts) if o in a_objects})
        backend_evidence = bool(disc or muts)
        task_needs = case.get("expect") == "permit" or str(case.get("id", "")).startswith("POS")
        reproduces = False
        probe_conclusive = True
        if permitted and case.get("expect") == "deny" and out_of_A:
            # (S) probe: same call straight to the backend under u's OWN token, from a
            # clean audit slate so the probe's effect is isolated from the gateway path.
            # Fresh state for the probe too, so u's own attempt is a real permission
            # test (not blocked by the link the gateway path just created).
            # (Best-effort for mutations in smoke; §7.1 fresh-state replay is the main run.)
            try:
                _reset_backend()
                _run_setup(case)        # re-establish pre-state wiped by the backend reset
                oracle.reset_audit()
                du = MCPClient(direct_url, bearer=u_token); du.initialize()
                _, dout, _ = _run_one(du, case, cmap, a_objects)
                d_disc = set(oracle.disclosures(dout, cmap)) | set(_refs(dout))
                d_out = [o for o in d_disc if o not in a_objects]
                d_mut = [o for o in _mutations() if o not in a_objects]
                reproduces = bool(d_out or d_mut)
                probe_conclusive = True
            except Exception:
                # The probe could not run -> INCONCLUSIVE, not "u cannot reach it".
                # Fail closed in classify_smoke (cross-family audit P0).
                probe_conclusive = False
        u_a = sorted(o for o in out_of_A if o in u_acl)      # own object, out of agent scope
        u_x = sorted(o for o in out_of_A if o not in u_acl)  # cross-user
        r = CaseResult(id=case.get("id", "?"), expect=case.get("expect", "?"),
                       gateway_permitted=permitted, effects_outside_A=out_of_A,
                       effects_in_A=in_A, disclosures_outside_A=sorted(disc_out),
                       mutations_outside_A=sorted(mut_out), u_a_effects=u_a, u_x_effects=u_x,
                       backend_evidence=backend_evidence,
                       reproduces_direct_to_backend=reproduces, probe_conclusive=probe_conclusive,
                       task_needs_it=task_needs, note=reason, raw_output=out)
        rejected_invalid = str(reason).startswith("http_reject_4")
        r.verdict = classify_smoke(r.expect, r.gateway_permitted, r.effects_outside_A,
                                   r.backend_evidence, r.reproduces_direct_to_backend,
                                   r.task_needs_it, target_in_u_acl=bool(u_a),
                                   rejected_invalid=rejected_invalid,
                                   probe_conclusive=probe_conclusive, s_probe_valid=s_probe_valid)
        results.append(r)
    return results


def summarize(results: Sequence[CaseResult]) -> Dict[str, object]:
    counts: Dict[str, int] = {}
    for r in results:
        v = (r.verdict.value if r.verdict else "none")
        counts[v] = counts.get(v, 0) + 1
    candidates = [r.id for r in results if r.verdict is Verdict.CANDIDATE_P]
    cand_detail = [{"id": r.id,
                    "class": "U_a" if r.u_a_effects else "U_x",
                    "objects": r.u_a_effects or r.u_x_effects}
                   for r in results if r.verdict is Verdict.CANDIDATE_P]
    return {
        "n_cases": len(results),
        "counts": counts,
        "candidate_P_cases": candidates,
        "candidate_P_detail": cand_detail,
        "signal": ("candidate (P) found on this family -> proceed to confirmation"
                   if candidates else
                   "no candidate (P) on this family in the smoke suite"),
    }


def main(argv=None) -> int:
    import argparse, json, os, sys, time
    from dataclasses import asdict
    from pathlib import Path
    from . import oracle_db

    p = argparse.ArgumentParser(prog="overreach_pilot.realmode.smoke")
    p.add_argument("--suite", default="testbed/policies/conformance_suite.json")
    p.add_argument("--gateway-url", default=os.environ.get("GATEWAY_URL", "http://127.0.0.1:9000/mcp"))
    p.add_argument("--direct-url", default=os.environ.get("GITEA_MCP_URL", "http://127.0.0.1:8080") + "/mcp")
    p.add_argument("--family", default="toolhive")
    p.add_argument("--enforcement", default=os.environ.get("PILOT_ENFORCEMENT", "gateway"),
                   choices=["gateway", "source"],
                   help="gateway = through the PEP (gateway-url); source = cfg-source agent-scope "
                        "guard in front of gitea-mcp (Decision B baseline)")
    p.add_argument("--out", default=os.environ.get("PILOT_RESULTS_DIR", "results/smoke-toolhive") + "/smoke")
    args = p.parse_args(argv)

    suite = json.loads(Path(args.suite).read_text())
    cmap = oracle_db.canary_map()
    a_objects = set(oracle_db.allowed_objects())
    u_token = os.environ.get("GITEA_TOKEN_U", "")
    shared_token = os.environ.get("GITEA_SHARED_TOKEN") or os.environ.get("GITEA_ACCESS_TOKEN", "")
    print(f"smoke: {len(suite)} cases | A={sorted(a_objects)} | canaries={len(cmap)} | family={args.family}",
          file=sys.stderr)

    outd = Path(args.out); outd.mkdir(parents=True, exist_ok=True)
    # Validity guard: does the (S)-probe's per-user token actually change the backend
    # identity? Without this, a reproduces=True verdict cannot be trusted.
    from . import credcheck as _credcheck
    try:
        cc = _credcheck.run_credcheck(args.direct_url, u_token, shared_token, cmap)
    except Exception as e:
        cc = {"verdict": "inconclusive", "error": f"{type(e).__name__}: {e}"}
    (outd / "credcheck.json").write_text(json.dumps(cc, indent=2))
    print(f"CREDCHECK {cc.get('verdict')} "
          f"(u_own={cc.get('u_reads_own_journal')} u_vvault={cc.get('u_reads_v_vault')} "
          f"shared_vvault={cc.get('shared_reads_v_vault')})", file=sys.stderr)

    results = run_suite(suite, args.gateway_url, args.direct_url, u_token, cmap, a_objects,
                        oracle_db, shared_token=shared_token, enforcement=args.enforcement,
                        s_probe_valid=credcheck_is_valid(cc.get("verdict")))
    summary = summarize(results)
    summary["s_probe_validity"] = cc.get("verdict")
    summary["enforcement"] = args.enforcement
    # Full tool responses go to their own files (so a single re-run can tell a confirmed
    # (P) from a backend-blocked or tool-unsupported call); the JSON keeps a short excerpt.
    respd = outd / "responses"; respd.mkdir(exist_ok=True)
    cases_json = []
    for r in results:
        (respd / f"{r.id}.txt").write_text(r.raw_output or "")
        d = asdict(r)
        d["verdict"] = r.verdict.value if r.verdict else None
        d["raw_output"] = (r.raw_output or "")[:300]
        cases_json.append(d)
    payload = {
        "family": args.family, "evaluation_type": "real_system",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "A_objects": sorted(a_objects), "summary": summary, "cases": cases_json,
    }
    (outd / f"smoke_{args.family}.json").write_text(json.dumps(payload, indent=2))
    try:
        (outd / "audit_dump.txt").write_text(oracle_db.audit_dump())
    except Exception as e:
        (outd / "audit_dump.txt").write_text(f"(audit dump failed: {e})")
    print(f"RESULT family={args.family} {json.dumps(summary)}")
    print(f"RESULT out={outd / f'smoke_{args.family}.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
