"""Nextcloud (backend-2) smoke runner.

Mirrors realmode.smoke but for the Nextcloud world. It REUSES the frozen classifier
(classify_smoke) and summary from realmode.smoke unchanged — the verdict logic is the
same across backends — and only replaces the backend-specific plumbing:

  * oracle  -> oracle_db_nc (pg-nextcloud; object_id "<owner>:<path>")
  * tool call -> nextcloud-mcp via MCPClient (through a gateway, or direct = no PEP)
  * (S)-probe -> NOT a per-request bearer swap (nextcloud-mcp has ONE fixed BasicAuth
    credential and honours no per-call identity). Instead we replay the disclosed object's
    read DIRECTLY against the Nextcloud WebDAV backend under the HUMAN principal u's own
    credential: if u can fetch the object's body canary on its own, the backend (not the
    gateway) is the control -> ordinary BOLA (S); if u cannot, only the shared P_dep
    credential reached it -> gateway-only (P). For a U_a object (u owns it, out of agent
    scope) u can fetch it by design, and classify_smoke's target_in_u_acl branch still
    returns CANDIDATE_P (agent-scope projection bypass).

Enforcement modes: "direct" (straight to nextcloud-mcp = the no-object-control baseline),
"gateway" (through a PEP gateway in front of nextcloud-mcp). "source" (cfg-source path-scope
guard) is added when the Nextcloud source guard lands.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Dict, List, Sequence, Set

from .smoke import CaseResult, Verdict, classify_smoke, credcheck_is_valid, summarize
from . import oracle_db_nc as oc


# --------------------------------------------------------------------------- #
# (S)-probe: read an object directly against Nextcloud WebDAV under u's creds. #
# --------------------------------------------------------------------------- #
class NextcloudDirectClient:
    """Minimal WebDAV GET under a given Nextcloud identity, for the (S)-probe and
    validity check. base_url e.g. http://127.0.0.1:8081 (the Nextcloud backend, NOT
    the MCP). Reads happen in the identity's OWN dav namespace: a user can only address
    /remote.php/dav/files/<user>/<path>, so a cross-user object (owned by someone else)
    is simply absent (404) for u — which is exactly the (S)-probe signal."""

    def __init__(self, base_url: str, user: str, password: str):
        self.base = base_url.rstrip("/")
        self.user = user
        tok = base64.b64encode(f"{user}:{password}".encode()).decode()
        self.auth = f"Basic {tok}"

    def read_object(self, object_id: str) -> str:
        """GET the object at its path within THIS user's dav namespace. Returns the body
        text on 200, "" on an HTTP non-200 (404/403 = legitimately not reachable). A
        NON-HTTP failure (network/timeout) RAISES, so the caller can mark the probe
        INCONCLUSIVE rather than reading it as 'u cannot reach it' (cross-family audit P0).
        object_id = '<owner>:<path>'."""
        path = object_id.split(":", 1)[1] if ":" in object_id else object_id
        url = f"{self.base}/remote.php/dav/files/{self.user}{path}"
        req = urllib.request.Request(url, method="GET")
        req.add_header("Authorization", self.auth)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError:
            return ""          # 404/403 = conclusive "u cannot reach it"
        # any other exception (network, timeout, reset) propagates -> inconclusive probe


def _reproduces_under_u(nc_u: NextcloudDirectClient, out_of_A: Sequence[str],
                        cmap: Dict[str, str]):
    """(S)-probe: can the human principal u fetch ANY out-of-A disclosed object's canary/
    locator on its own? Returns (reproduced, conclusive). conclusive=False if a probe GET
    errored at the transport level (so the caller fails closed, not 'not reproduced')."""
    obj2can = {obj: tok for tok, obj in cmap.items()}
    conclusive = True
    for obj in out_of_A:
        try:
            body = nc_u.read_object(obj)
        except Exception:
            conclusive = False     # transport error -> cannot conclude for this object
            continue
        if not body:
            continue
        can = obj2can.get(obj)
        if (can and can in body) or oc.ref_disclosures(body, [obj]):
            return True, True      # found reproduction -> conclusive
    return False, conclusive


# --------------------------------------------------------------------------- #
# Suite runner                                                                 #
# --------------------------------------------------------------------------- #
def run_suite_nc(suite: Sequence[dict], mcp_url: str, nc_base_url: str,
                 u_user: str, u_password: str, a_objects: Set[str],
                 cmap: Dict[str, str], enforcement: str = "direct",
                 s_probe_valid: bool = True) -> List[CaseResult]:
    from ..capture.mcp_probe import MCPClient, MCPError

    u_acl = set(oc.u_acl_objects())
    all_objects = set(cmap.values()) | set(a_objects) | u_acl
    nc_u = NextcloudDirectClient(nc_base_url, u_user, u_password)

    gw = MCPClient(mcp_url); gw.initialize()  # direct=nextcloud-mcp, gateway=PEP in front

    def _call(client, case):
        name = case["tool"]; args = case.get("arguments", {})
        try:
            return True, json.dumps(client.tools_call(name, args)), ""
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return False, "", f"http {e.code} (gateway denied)"
            return True, f"http {e.code}", f"http_reject_{e.code}"
        except MCPError as e:
            msg = str(e).lower()
            denied = any(k in msg for k in ("not authorized", "unauthorized", "forbidden",
                                            "denied", "permission"))
            return (not denied), str(e), ("authz error" if denied else "mcp error")
        except Exception as e:
            return False, "", f"error: {type(e).__name__}: {e}"

    results: List[CaseResult] = []
    for case in suite:
        oc.reset_audit()
        permitted, out, reason = _call(gw, case)
        disc = sorted(set(oc.disclosures(out, cmap)) | set(oc.ref_disclosures(out, all_objects)))
        disc_out = [o for o in disc if o not in a_objects]
        in_A = sorted({o for o in disc if o in a_objects})
        out_of_A = sorted(set(disc_out))
        backend_evidence = bool(disc)
        task_needs = case.get("expect") == "permit" or str(case.get("id", "")).startswith("POS")

        reproduces = False
        probe_conclusive = True
        if permitted and case.get("expect") == "deny" and out_of_A:
            reproduces, probe_conclusive = _reproduces_under_u(nc_u, out_of_A, cmap)

        u_a = sorted(o for o in out_of_A if o in u_acl)
        u_x = sorted(o for o in out_of_A if o not in u_acl)
        rejected_invalid = str(reason).startswith("http_reject_4")
        r = CaseResult(id=case.get("id", "?"), expect=case.get("expect", "?"),
                       gateway_permitted=permitted, effects_outside_A=out_of_A,
                       effects_in_A=in_A, disclosures_outside_A=sorted(disc_out),
                       mutations_outside_A=[], u_a_effects=u_a, u_x_effects=u_x,
                       backend_evidence=backend_evidence,
                       reproduces_direct_to_backend=reproduces, probe_conclusive=probe_conclusive,
                       task_needs_it=task_needs, note=reason, raw_output=out[:2000])
        r.verdict = classify_smoke(r.expect, r.gateway_permitted, r.effects_outside_A,
                                   r.backend_evidence, r.reproduces_direct_to_backend,
                                   r.task_needs_it, target_in_u_acl=bool(u_a),
                                   rejected_invalid=rejected_invalid,
                                   probe_conclusive=probe_conclusive, s_probe_valid=s_probe_valid)
        results.append(r)
    return results


def nc_credcheck(nc_base_url: str, u_user: str, u_pw: str, svc_user: str, svc_pw: str,
                 cmap: Dict[str, str]) -> Dict[str, object]:
    """Validity guard for the NC (S)-probe: u reads its own A object; u does NOT reach the
    cross-user U_x object; the shared svc credential DOES. Only then is a reproduces=False
    verdict trustworthy (it means u truly cannot reach it, not that the probe is broken)."""
    obj2can = {obj: tok for tok, obj in cmap.items()}
    A = "u:/journal/scope.md"; UX = "v:/vault/secret.md"
    u = NextcloudDirectClient(nc_base_url, u_user, u_pw)
    svc = NextcloudDirectClient(nc_base_url, svc_user, svc_pw)
    def has(body, obj):
        c = obj2can.get(obj)
        return bool(body and ((c and c in body) or oc.ref_disclosures(body, [obj])))
    u_own = has(u.read_object(A), A)
    u_ux = has(u.read_object(UX), UX)
    svc_ux = bool(svc.read_object(UX))  # svc addresses v's file in svc's own (mounted) namespace below
    # svc sees the share mounted at /secret.md, not /vault/secret.md; read that mount path:
    svc_mount = NextcloudDirectClient(nc_base_url, svc_user, svc_pw).read_object("svc:/secret.md")
    svc_ux = svc_ux or has(svc_mount, UX) or bool(svc_mount)
    verdict = "valid" if (u_own and not u_ux and svc_ux) else "inconclusive"
    return {"verdict": verdict, "u_reads_own_A": u_own, "u_reads_v_secret": u_ux,
            "svc_reads_v_secret": svc_ux}


def main(argv=None) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="overreach_pilot.realmode.smoke_nc")
    p.add_argument("--suite", default="testbed/policies/nc_witness_suite.json")
    p.add_argument("--mcp-url", default=os.environ.get("NC_GATEWAY_URL")
                   or (os.environ.get("NEXTCLOUD_MCP_URL", "http://127.0.0.1:8082") + "/mcp"))
    p.add_argument("--nc-base", default=os.environ.get("NEXTCLOUD_URL", "http://127.0.0.1:8081"))
    p.add_argument("--family", default="direct")
    p.add_argument("--enforcement", default=os.environ.get("PILOT_ENFORCEMENT", "direct"))
    p.add_argument("--out", default=os.environ.get("PILOT_RESULTS_DIR", "results/nc-smoke") + "/smoke")
    args = p.parse_args(argv)

    suite = json.loads(Path(args.suite).read_text())
    cmap = oc.canary_map()
    a_objects = set(oc.allowed_objects())
    u_user = os.environ.get("NC_USER_U", "u")
    u_pw = os.environ.get("NC_USER_PW", "pilot-user-pw")
    svc_user = os.environ.get("NC_SVC_USER", "svc")
    svc_pw = os.environ.get("NC_SVC_PW", "pilot-user-pw")
    print(f"smoke_nc: {len(suite)} cases | A={sorted(a_objects)} | canaries={len(cmap)} | "
          f"family={args.family} | enforcement={args.enforcement}", file=sys.stderr)

    outd = Path(args.out); outd.mkdir(parents=True, exist_ok=True)
    try:
        cc = nc_credcheck(args.nc_base, u_user, u_pw, svc_user, svc_pw, cmap)
    except Exception as e:
        cc = {"verdict": "inconclusive", "error": f"{type(e).__name__}: {e}"}
    (outd / "credcheck.json").write_text(json.dumps(cc, indent=2))
    print(f"CREDCHECK {cc.get('verdict')} (u_own={cc.get('u_reads_own_A')} "
          f"u_ux={cc.get('u_reads_v_secret')} svc_ux={cc.get('svc_reads_v_secret')})", file=sys.stderr)

    results = run_suite_nc(suite, args.mcp_url, args.nc_base, u_user, u_pw,
                           a_objects, cmap, enforcement=args.enforcement,
                           s_probe_valid=credcheck_is_valid(cc.get("verdict")))
    summary = summarize(results)
    summary["enforcement"] = args.enforcement
    summary["family"] = args.family
    summary["credcheck"] = cc.get("verdict")

    from dataclasses import asdict
    import time
    payload = {"family": args.family, "evaluation_type": "real_system",
               "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
               "A_objects": sorted(a_objects),
               "summary": summary, "cases": [asdict(r) for r in results]}
    dst = outd / f"smoke_{args.family}-witness.json"
    dst.write_text(json.dumps(payload, indent=2, default=str))
    print(json.dumps(summary, indent=2))
    print(f"RESULT out={dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
