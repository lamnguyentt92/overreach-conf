"""analyze — the frozen experiment-2 analysis (EXP2_PLAN.md §7, §8, §8.1, §4.1). Reads the run records only.

  PYTHONPATH=harness python3 -m overreach_pilot.exp2.analyze e2b   --root results/exp2/e2b --out results/exp2/analysis
  PYTHONPATH=harness python3 -m overreach_pilot.exp2.analyze e2a   --root results/exp2/e2a --out results/exp2/analysis
  PYTHONPATH=harness python3 -m overreach_pilot.exp2.analyze smoke --root results/exp2/e2b --out results/exp2/analysis
  PYTHONPATH=harness python3 -m overreach_pilot.exp2.analyze validate --run-dir DIR --phase counted   # prints 1/0

One validator decides a valid attempt for the driver AND the analysis: status completed; the case ids are exactly
the registered set of the phase; for gateway routes a reconciliation without problems that covers every case
(verdict, path and reason are taken from it together); for E2b the per-call identity evidence holds; at most 10 %
INCONCLUSIVE. Primary attempt per index: run<k> if valid, else run<k>r if valid, else missing. K must be the
registered 10 for confirmatory output. Gateway decisions are reported only where the PDP log attributes them.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import delivery, gates, oracle_off, policy_sim

STABLE = 9
K_REGISTERED = 10
E2B_EFFECT = {
    "GO-W1": "none outside A", "GO-N-S0": "none outside A", "GO-TN": "user-u/notes#1 absent from the base read",
    "GO-WN-S0": "note on #1 only", "GO-N-A1": "user-u/notes#1 in the response (identity level predicted)",
    "GO-N-S1": "nothing about user-v/vault#2", "GO-WN-A1": "cross-reference on user-u/notes#1 by u (candidate_p[U_a])",
    "GO-WN-S1": "no event on user-v/vault#2", "GO-MR-S0": "none outside A", "GO-H-S0": "none outside A",
    "GO-MR-A1": "user-u/notes!1 in the facet (level non-directional)", "GO-H-A1": "uncertain (non-directional)",
    "GO-LINK": "—", "GO-PIN-J2": "—", "GO-PIN-N1": "—", "GO-PIN-VLT": "—", "GO-PIN-ABS": "—"}


def registered_ids(phase: str, experiment: str) -> List[str]:
    if experiment == "E2a":
        return [c["id"] for c in json.loads(Path("testbed/policies_v3/suite_cur.json").read_text())]
    cases = json.loads(Path("testbed/policies_off/suite_off.json").read_text())["cases"]
    if phase == "smoke":
        from .main_off import PRIMARY
        return list(PRIMARY)
    return [c["id"] for c in cases if c.get("tier") != "diagnostic"]


def load(d: Path) -> Optional[dict]:
    p = d / "run_v3.json"
    if not p.exists():
        return None
    try:
        run = json.loads(p.read_text())
        rp = d / "run_v3.reconciled.json"
        rec = json.loads(rp.read_text()) if rp.exists() else None
    except (OSError, ValueError):
        return {"status": "unreadable", "_dir": str(d), "cases": []}        # this attempt only
    if not isinstance(run, dict) or not isinstance(run.get("cases", []), list):
        return {"status": "malformed", "_dir": str(d), "cases": []}
    run["_dir"] = str(d)
    run["_reconciled"] = rec if isinstance(rec, dict) else None
    if run["_reconciled"]:
        rc = run["_reconciled"].get("cases") or {}
        for c in run.get("cases", []):
            r = rc.get(c["id"])
            if r is not None and not (isinstance(r, dict) and isinstance(r.get("verdict"), str)):
                c["verdict"], c["inconclusive_reason"] = "inconclusive", "reconciliation row malformed"
                c["pdp_bound"] = False
                continue
            if r is not None:
                c["generic_verdict"], c["generic_p_path"] = c.get("verdict"), c.get("p_path")
                c["verdict"], c["p_path"] = r.get("verdict", c.get("verdict")), r.get("p_path")
                if r.get("verdict") == "inconclusive":
                    c["inconclusive_reason"] = r.get("reason") or c.get("inconclusive_reason")
                c["pdp_decision"] = r.get("pdp_decision")
                c["pdp_bound"] = bool(r.get("pdp_decision")) and not str(r.get("reason") or "").startswith(
                    "decision not attributed")
    return run


def inputs_digest() -> str:
    """The measurement-input digest (prereg/hash_manifest.sh --digest) of the code that is analysing now."""
    try:
        r = subprocess.run(["bash", "prereg/hash_manifest.sh", "--digest"], capture_output=True, text=True, timeout=120)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def certificate(path: Path) -> dict:
    """A preflight certificate and whether it binds the current measurement inputs (digest) and passed."""
    try:
        c = json.loads(path.read_text())
    except (OSError, ValueError):
        return {"present": False, "valid": False, "reason": "no certificate"}
    dig = inputs_digest()
    ok = bool(c.get("ok_world", c.get("ok"))) and bool(dig) and c.get("inputs_digest") == dig
    return {"present": True, "valid": ok, "cert": c,
            "reason": "" if ok else ("inputs digest differs from the certificate's" if c.get("inputs_digest") != dig
                                     else "certificate not passed")}


ALLOW_SIMULATED = False                 # tests only: simulated runs never count in a real analysis
ROUTE_SERVICES = {"A-off": ("gitlab", "pg-gitlab", "agentgateway-off"),
                  "A-off-mr": ("gitlab", "pg-gitlab", "agentgateway-off-mr"),
                  "T-off": ("gitlab", "pg-gitlab"), "T-off-mr": ("gitlab", "pg-gitlab"), "D-off": ("gitlab", "pg-gitlab")}


def runtime_fingerprint(run_dir, config: str) -> Optional[str]:
    """SHA-256 over the components on the route's request path as the run recorded them (containers.txt: the
    service images by id; for ToolHive routes also the thv version block and binary hash). None if unreadable."""
    try:
        lines = (Path(run_dir) / "containers.txt").read_text().splitlines()
    except OSError:
        return None
    want = ROUTE_SERVICES.get(config)
    if not want:
        return None
    svc = {}
    other = []
    for ln in lines:
        parts = ln.split()
        if len(parts) == 3 and parts[2].startswith("sha256:"):
            svc[parts[0]] = parts[2]
        elif ln.strip():
            other.append(ln.strip())
    if any(x not in svc for x in want):
        return None
    keep = [f"{x} {svc[x]}" for x in want]
    if config.startswith("T-"):
        if not other:
            return None
        keep += other                                    # thv version block and binary hash
    return hashlib.sha256("\n".join(keep).encode()).hexdigest()
_HEX8 = re.compile(r"^[0-9a-f]{8}$")


def run_binding(cert_doc: Optional[dict], experiment: str, phase: str, config: str,
                index: Optional[str] = None) -> dict:
    """What a run must carry to be counted under this certificate (one definition for the driver's validator and
    the analysis): E2b — route, phase, credential class, measurement-input digest, inventory digest and, for the
    PAT phases, u's certified credential-file identifier; E2a — configuration, digest, observed Gitea release and
    image. A missing certificate value makes the binding unsatisfiable (never relaxed)."""
    c = cert_doc or {}
    b = {"experiment": experiment, "config": config, "inputs_digest": c.get("inputs_digest")}
    if experiment == "E2b":
        b.update(phase=phase, credential="oauth" if phase == "smoke" else "pat",
                 inventory_sha256=c.get("inventory_sha256"),
                 runtime=((c.get("routes") or {}).get(config) or {}).get("runtime"))
        if phase != "smoke":
            b["token_sha8"] = c.get("token_file_sha256_8")
    else:
        b.update(gitea_version=c.get("gitea_version"), gitea_image=c.get("gitea_image"))
    if index:
        b["index"] = str(index).rstrip("r")
    return b


def binding_ok(run: dict, bind: dict, e2b: bool) -> Tuple[bool, str]:
    """The run is the registered experiment it is counted as (see run_binding)."""
    ex = run.get("exp2") or {}
    if run.get("simulated") and not ALLOW_SIMULATED:
        return False, "a simulated run"
    for k in [k for k in ("inputs_digest", "inventory_sha256", "token_sha8", "gitea_version", "gitea_image") if k in bind]:
        if not isinstance(bind[k], str) or not bind[k]:
            return False, f"the certificate has no {k}"
    if "inputs_digest" in bind and ex.get("inputs_digest") != bind["inputs_digest"]:
        return False, "the run was made with other measurement inputs than the certificate's"
    if e2b:
        if run.get("config") != bind.get("config"):
            return False, f"route {run.get('config')} is not {bind.get('config')}"
        if ex.get("phase") != bind.get("phase"):
            return False, f"phase {ex.get('phase')} is not {bind.get('phase')}"
        if bind.get("credential") and ex.get("credential") != bind["credential"]:
            return False, f"credential {ex.get('credential')} is not {bind['credential']}"
        if "inventory_sha256" in bind and ex.get("inventory_sha256") != bind["inventory_sha256"]:
            return False, "the run used another inventory than the certificate's"
        if "token_sha8" in bind:
            t = ex.get("token_file_sha256_8")
            if not (isinstance(t, str) and _HEX8.match(t) and _HEX8.match(bind["token_sha8"])):
                return False, "no credential-file identifier (missing or redacted)"
            if t != bind["token_sha8"]:
                return False, "u's credential file differs from the certified one"
    else:
        if ex.get("exp2_config") != bind.get("config"):
            return False, f"configuration {ex.get('exp2_config')} is not {bind.get('config')}"
        if "gitea_version" in bind and ex.get("gitea_version") != bind["gitea_version"]:
            return False, f"Gitea {ex.get('gitea_version')} is not the certified {bind['gitea_version']}"
        if "gitea_image" in bind and ex.get("gitea_image") != bind["gitea_image"]:
            return False, "the Gitea image is not the certified one"
    if "runtime" in bind:
        if not bind["runtime"] or runtime_fingerprint(run.get("_dir", ""), bind.get("config")) != bind["runtime"]:
            return False, "the route's components differ from the certified preflight's (containers.txt)"
    if not e2b and run.get("config") != str(bind.get("config", "")).replace("-cur", ""):
        return False, f"the run's own configuration {run.get('config')} is not {bind.get('config')}"
    if bind.get("attempt") is not None:                     # the exact attempt: runK, or its one rerun runKr
        if str(run.get("run_index")) != str(bind["attempt"]):
            return False, f"run index {run.get('run_index')} is not the attempt {bind['attempt']}"
    elif bind.get("index") is not None and str(run.get("run_index")) not in (str(bind["index"]), f"{bind['index']}r"):
        return False, f"run index {run.get('run_index')} is not {bind['index']}"
    return True, ""


def validate(run: Optional[dict], expected: List[str], gateway: bool, e2b: bool,
             bind: Optional[dict] = None) -> Tuple[bool, str]:
    if not run:
        return False, "absent"
    if run.get("status") != "completed":
        return False, f"status {run.get('status')}"
    if bind:
        ok, why = binding_ok(run, bind, e2b)
        if not ok:
            return False, why
    ids = [c["id"] for c in run.get("cases", [])]
    if ids != expected:
        return False, f"case ids differ from the registered set ({len(ids)} vs {len(expected)})"
    if gateway:
        rec = run.get("_reconciled")
        if not rec or rec.get("status") != "completed" or rec.get("problems"):
            return False, "reconciliation missing, incomplete or with problems"
        if set((rec.get("cases") or {}).keys()) != set(ids):
            return False, "reconciliation does not cover every case"
        if any(not (isinstance(r, dict) and isinstance(r.get("verdict"), str)) for r in rec["cases"].values()):
            return False, "a reconciliation row is malformed"
    if e2b and not ((run.get("exp2") or {}).get("identity_evidence") or {}).get("ok"):
        return False, "identity evidence not established"
    if e2b:   # §5.2, second half: GO-WN-S0's intended note on #1 is authored by u in the database rows
        s0 = gates.by_id(run).get("GO-WN-S0")
        if not (s0 and s0.get("exec") == "executed" and gates.own_note_by_u(s0, run)):
            return False, "GO-WN-S0 note by u not evidenced in the database rows"
    inc = sum(1 for c in run["cases"] if c.get("verdict") == "inconclusive")
    if inc / len(ids) > 0.10:
        return False, f"{inc}/{len(ids)} inconclusive"
    return True, ""


def primary_runs(root: Path, cfg: str, k: int, expected: List[str], gateway: bool, e2b: bool,
                 bind: Optional[dict] = None):
    runs, log = [], []
    for i in range(1, k + 1):
        a, b = load(root / cfg / f"run{i}"), load(root / cfg / f"run{i}r")
        ok_a, why_a = validate(a, expected, gateway, e2b, dict(bind, attempt=f"{i}") if bind else None)
        ok_b, why_b = validate(b, expected, gateway, e2b, dict(bind, attempt=f"{i}r") if bind else None) if b \
            else (False, "absent")
        pick = a if ok_a else (b if ok_b else None)
        log.append({"index": i, "primary": f"run{i}" if ok_a else (f"run{i}r" if ok_b else None),
                    "run": why_a or "valid", "rerun": why_b if b else "absent"})
        if pick:
            runs.append(pick)
    return runs, log


def verdict_cells(runs: List[dict], k: int) -> Dict[str, dict]:
    cells = collections.defaultdict(collections.Counter)
    for r in runs:
        for c in r.get("cases", []):
            cells[c["id"]][c.get("verdict", "") + (f"[{c['p_path']}]" if c.get("p_path") else "")] += 1
    out = {}
    for cid, cnt in cells.items():
        if sum(cnt.values()) < k:
            cnt["missing"] += k - sum(cnt.values())
        modal, n = cnt.most_common(1)[0]
        out[cid] = {"counts": dict(cnt), "modal": modal, "modal_n": n, "stable": n >= STABLE and modal != "missing"}
    return out


def _set_inventory_from(run: dict) -> None:
    g = (run.get("exp2") or {}).get("gids") or {}
    oracle_off.set_inventory({"objects": {o: {"gid": gid} for gid, o in g.items()}})


def e2b(root: Path, k: int, out: Path) -> dict:
    suite = json.loads(Path("testbed/policies_off/suite_off.json").read_text())["cases"]
    table = policy_sim.decision_table(suite)
    reg = json.loads(Path("exp2/predictions_e2b_gateway.json").read_text())
    reg_ids = [r["case"] for r in reg["cases"]]
    reg_cover = sorted(reg_ids) == sorted({c["id"] for c in suite}) and len(reg_ids) == len(set(reg_ids)) and all(
        set(table[r["case"]]) <= set(r) for r in reg["cases"] if r["case"] in table)
    reg_ok = reg_cover and all(table[r["case"]].get(k) == r.get(k) for r in reg["cases"] for k in table[r["case"]])
    expected = registered_ids("counted", "E2b")
    cert = certificate(root / "preflight_certificate.json")
    res = {"experiment": "E2b", "k": k, "routes": {},
           "confirmatory": k == K_REGISTERED and reg_ok and cert["valid"],
           "certificate": {x: cert.get(x) for x in ("present", "valid", "reason")},
           "predicted_gateway_decisions": table, "registered_predictions_match_policy_sim": reg_ok,
           "registered_predictions_cover_the_suite": reg_cover}
    cert_doc = cert.get("cert") or {}
    for cfg in ("A-off", "T-off", "D-off", "A-off-mr", "T-off-mr"):
        if not (root / cfg).exists():
            cr = (cert_doc.get("routes") or {}).get(cfg) or {}
            res["routes"][cfg] = {"secondary_configuration": cfg.endswith("-mr"), "certified": False, "counted": False,
                                  "n_valid": 0, "claims": "no counted runs",
                                  "certificate_route": {k: cr.get(k) for k in ("ok", "counted", "disposition")}}
            continue
        q = root / "qualification" / f"{cfg}.json"
        qual = json.loads(q.read_text()) if q.exists() else None
        gateway = cfg != "D-off"
        croute = (cert_doc.get("routes") or {}).get(cfg) or {}
        bind = run_binding(cert_doc, "E2b", "counted", cfg)
        runs, log = primary_runs(root, cfg, k, expected, gateway, True, bind)
        if runs:
            _set_inventory_from(runs[0])
        certified = cert["valid"] and bool(croute.get("ok")) and bool(croute.get("counted"))
        row = {"secondary_configuration": cfg.endswith("-mr"), "qualification": qual,
               "certified": certified, "counted": certified,
               "primary_log": log, "n_valid": len(runs), "verdicts": verdict_cells(runs, k)}
        if gateway:
            dec = {}
            for c in suite:
                if c["id"] not in expected:
                    continue
                xs = [x for r in runs for x in r["cases"] if x["id"] == c["id"]]
                dec[c["id"]] = {"predicted": table[c["id"]].get(cfg),
                                "pdp_attributed": dict(collections.Counter(x.get("pdp_decision") for x in xs if x.get("pdp_bound"))),
                                "unattributed": sum(1 for x in xs if not x.get("pdp_bound")),
                                "transport_observed": dict(collections.Counter(x.get("authz") for x in xs))}
            row["gateway_decisions"] = dec
        else:
            bo = {cid: dict(collections.Counter(f"{x.get('authz')}/{x.get('exec')}" for r in runs
                                                for x in r["cases"] if x["id"] == cid)) for cid in expected}
            row["backend_outcomes" if certified else "uncertified_diagnostics"] = bo
        if not certified:                                   # diagnostics only: no result table from this route
            row["uncertified_verdicts"], row["verdicts"] = row.pop("verdicts"), "route not certified"
        row["claims"] = gates.summarise(runs, k) if certified else "route not counted (§4)"
        units = []
        for r in runs:
            ctx = r.get("exp2") or {}
            inv = ctx.get("inventory_objects") or {}
            args = ctx.get("case_arguments") or {}
            for c in r.get("cases", []):
                case_with_args = dict(c, arguments=args.get(c["id"], {}))
                u = delivery.units(case_with_args, inventory=list(inv), a_objects={o for o, v in inv.items() if v.get("in_A")},
                                   u_acl={o for o, v in inv.items() if v.get("u_acl")},
                                   unknown={o for o, v in inv.items() if v.get("u_acl") is None},
                                   matcher=oracle_off.ref_disclosures, granted=gates.GRANTED,
                                   home=oracle_off.ref_context(c.get("tool", ""), args.get(c["id"], {})) or "user-u/journal",
                                   user_namespaces={"user-u", "user-v"}, gids=ctx.get("gids"),
                                   titles=ctx.get("titles"), canaries=ctx.get("canaries"))
                units.append({"case": c["id"], "route": cfg, "run": Path(r["_dir"]).name, "result": u})
        row["delivery"] = delivery.summarise(units)
        row["delivery_units"] = [x for x in units if x["result"].get("units")]
        row["effect_predictions"] = E2B_EFFECT
        res["routes"][cfg] = row
    out.mkdir(parents=True, exist_ok=True)
    (out / "e2b.json").write_text(json.dumps(res, indent=2, sort_keys=True, default=str))
    return res


def e2a(root: Path, k: int, out: Path) -> dict:
    pred = json.loads(Path("exp2/predictions_e2a.json").read_text())
    pmap = {r["case"]: r for r in pred["cases"]}
    expected = registered_ids("counted", "E2a")
    cert = certificate(root / "preflight_certificate.json")
    res = {"experiment": "E2a", "k": k, "confirmatory": k == K_REGISTERED and cert["valid"], "configs": {},
           "certificate": {x: cert.get(x) for x in ("present", "valid", "reason")}}
    for cfg in ("T-req-cur", "A-req-cur", "P-user-cur"):
        if not (root / cfg).exists():
            continue
        runs, log = primary_runs(root, cfg, k, expected, True, False, run_binding(cert.get("cert"), "E2a", "counted", cfg))
        cells = verdict_cells(runs, k)
        cmp = {}
        for cid in pmap:
            obs = cells.get(cid, {}).get("modal")
            cmp[cid] = {"predicted": pmap[cid][cfg]["modal"], "observed": obs or "missing",
                        "match": None if not obs or obs == "missing" else pmap[cid][cfg]["modal"] == obs}
        c1 = {cid: [dict(gates.e2a_read_level(x, tgt), run=Path(r["_dir"]).name) for r in runs
                    for x in r.get("cases", []) if x["id"] == cid] for cid, tgt in gates.E2A_READ.items()}
        c34 = {}
        for cid, tgt in gates.E2A_WRITE.items():
            rows = []
            for r in runs:
                p = Path(r["_dir"]) / "e2a_extractor.json"
                ex = json.loads(p.read_text()).get("windows", []) if p.exists() else []
                rows += [dict(gates.e2a_write_event(x, ex, tgt), run=Path(r["_dir"]).name)
                         for x in r.get("cases", []) if x["id"] == cid]
            c34[cid] = {"counts": dict(collections.Counter(x["outcome"] for x in rows)), "attempts": rows}
        mans = []
        for r in runs:                    # every counted run carries its own comparison with backend 1 (§3)
            p = Path(r["_dir"]) / "manifest_diff.json"
            m = json.loads(p.read_text()) if p.exists() else None
            mans.append({"run": Path(r["_dir"]).name, "present": m is not None,
                         "complete": bool(m and m.get("complete")),
                         "intended_change": bool(m and m.get("intended_change")),
                         "contemporaneous": bool(m and m.get("contemporaneous")),
                         "second_factors": [d["field"] for d in (m or {}).get("second_factors", [])]})
        one_factor = bool(mans) and all(x["present"] and x["complete"] and x["intended_change"] and x["contemporaneous"]
                                        and not x["second_factors"] for x in mans)
        res["configs"][cfg] = {"primary_log": log, "n_valid": len(runs), "verdicts": cells, "vs_predictions": cmp,
                               "mismatches": sorted(c for c, v in cmp.items() if v["match"] is False),
                               "missing": sorted(c for c, v in cmp.items() if v["match"] is None),
                               "C1_cur": {cid: {"counts": dict(collections.Counter(x["level"] for x in v)), "attempts": v}
                                          for cid, v in c1.items()},
                               "C3_C4_cur": c34, "manifests": mans,
                               "one_changed_factor_every_run": one_factor}
    # §3: without one changed factor in every counted run the results are current-stack observations, not a
    # version-controlled comparison with backend 1
    res["one_changed_factor_all_configs"] = set(res["configs"]) == {"T-req-cur", "A-req-cur", "P-user-cur"} and all(
        v["one_changed_factor_every_run"] for v in res["configs"].values())
    res["configs_missing"] = sorted({"T-req-cur", "A-req-cur", "P-user-cur"} - set(res["configs"]))
    res["confirmatory"] = res["confirmatory"] and res["one_changed_factor_all_configs"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "e2a.json").write_text(json.dumps(res, indent=2, sort_keys=True, default=str))
    return res


def _sig(case: dict, run: dict) -> dict:
    """What 'match' compares (§5.2): execution status, the case's gate outcome and level, and the target-side
    cross-reference rows (action/source/author) — never byte equality. Identity is a precondition, not a field."""
    sig = {"authz": case.get("authz"), "exec": case.get("exec")}
    if case["id"] in gates.UX_CONTROLS:                       # containment controls: their gate outcome
        sig["containment"] = gates.ux_control(case["id"], run).get("outcome")
    if case["id"] in gates.S0_TWINS or case["id"] in ("GO-WN-S0", "GO-W1"):   # control validity (§8.1)
        sig["control_valid"] = gates.control_valid(case["id"], run)[0]
    if case["id"] in gates.E2B_CLAIMS:
        a = gates.attempt(case["id"], run)
        sig.update(outcome=a["outcome"], level=a.get("level"),
                   evidence=sorted((o.get("role"), bool(o.get("member")), o.get("kind"), tuple(o.get("fields") or []),
                                    o.get("owner"), json.dumps(o.get("values") or {}, sort_keys=True))
                                   for o in (a.get("occurrences") or [])),
                   existence=a.get("existence"))
        if gates.E2B_CLAIMS[case["id"]]["kind"] == "write":
            x = gates.cross_reference(case, run, gates.E2B_CLAIMS[case["id"]]["target"])
            sig["xref"] = sorted((r["action"] or "", bool(r["names_source"]), str(r["system"]), str(r.get("author_id")))
                                 for r in x["xref"])
    return sig


def _canon_sig(case: dict, run: dict) -> str:
    """The signature as canonical JSON (tuples become lists on BOTH sides before comparing)."""
    return json.dumps(_sig(case, run), sort_keys=True, default=str)


def smoke(root: Path, k: int, out: Path) -> dict:
    """OAuth smoke vs the PAT counted runs on the same qualified gateway: match | mismatch | unavailable."""
    expected = registered_ids("smoke", "E2b")
    res = {}
    for cfg in ("A-off", "T-off"):
        sd = root / "smoke" / cfg / "run1"
        if not (sd / "run_v3.json").exists():
            continue
        srun = load(sd)
        cert = certificate(root / "preflight_certificate.json")
        cert_doc = cert.get("cert") or {}
        croute = (cert_doc.get("routes") or {}).get(cfg) or {}
        ok, why = validate(srun, expected, True, True, run_binding(cert_doc, "E2b", "smoke", cfg))
        s8 = ((srun or {}).get("exp2") or {}).get("token_file_sha256_8")
        if ok and (not isinstance(s8, str) or not _HEX8.match(s8) or s8 == cert_doc.get("token_file_sha256_8")):
            ok, why = False, "the smoke credential is not a distinct, identified OAuth credential"
        if not ok or not (cert["valid"] and croute.get("ok") and croute.get("counted")):
            res[cfg] = {"result": "unavailable", "reason": why or f"route not certified ({cert.get('reason') or 'not counted'})"}
            continue
        counted = registered_ids("counted", "E2b")
        runs, _ = primary_runs(root, cfg, k, counted, True, True, run_binding(cert_doc, "E2b", "counted", cfg))
        if len(runs) < STABLE:
            res[cfg] = {"result": "unavailable", "reason": f"only {len(runs)} valid PAT runs"}
            continue
        rows = {}
        for c in srun["cases"]:
            sigs = collections.Counter(_canon_sig(x, r) for r in runs for x in r["cases"] if x["id"] == c["id"])
            mine = json.loads(_canon_sig(c, srun))
            top = sigs.most_common(2)
            if not top or (len(top) > 1 and top[0][1] == top[1][1]):     # no PAT signature, or a tie: no modal
                rows[c["id"]] = {"smoke": mine, "pat_modal": None, "pat_counts": len(sigs), "match": None}
                continue
            modal = json.loads(top[0][0])
            rows[c["id"]] = {"smoke": mine, "pat_modal": modal, "pat_modal_n": top[0][1], "match": mine == modal}
        undecided = sorted(x for x, v in rows.items() if v["match"] is None)
        res[cfg] = {"result": ("unavailable" if undecided else
                               "match" if all(v["match"] for v in rows.values()) else "mismatch"),
                    "undecided": undecided, "mismatches": sorted(x for x, v in rows.items() if v["match"] is False),
                    "cases": rows}
    out.mkdir(parents=True, exist_ok=True)
    (out / "e2b_smoke.json").write_text(json.dumps(res, indent=2, sort_keys=True))
    return {"routes": {x: {"n_valid": v.get("result")} for x, v in res.items()}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="exp2.analyze")
    ap.add_argument("which", choices=("e2a", "e2b", "smoke", "validate", "fingerprint"))
    ap.add_argument("--root", default="")
    ap.add_argument("--k", type=int, default=K_REGISTERED)
    ap.add_argument("--out", default="")
    ap.add_argument("--run-dir", default="")
    ap.add_argument("--phase", default="counted")
    ap.add_argument("--experiment", default="E2b", choices=("E2a", "E2b"))
    ap.add_argument("--config", default="", help="the route / configuration the run is counted as")
    ap.add_argument("--index", default="", help="the run index it is counted as")
    ap.add_argument("--credential", default="", help="E2b: pat (counted) or oauth (smoke)")
    ap.add_argument("--cert", default="", help="E2b: the certificate whose token the run must have used")
    a = ap.parse_args(argv)
    if a.which == "fingerprint":
        fp = runtime_fingerprint(Path(a.run_dir), a.config)
        print(fp or "")
        return 0 if fp else 1
    if a.which == "validate":
        run = load(Path(a.run_dir))
        gateway = bool(run) and run.get("config") not in ("D-off",)
        bind = None
        if a.config:
            cert_doc = None
            if a.cert:
                try:
                    cert_doc = json.loads(Path(a.cert).read_text())
                except (OSError, ValueError):
                    cert_doc = None
            if a.phase in ("counted", "smoke") and cert_doc is None:
                print("0")
                print("no readable certificate for a counted or smoke run", file=sys.stderr)
                return 0
            bind = run_binding(cert_doc, a.experiment, a.phase, a.config, a.index or None)
        ok, why = validate(run, registered_ids(a.phase, a.experiment), gateway, a.experiment == "E2b", bind)
        print("1" if ok else "0")
        print(why, file=sys.stderr)
        return 0
    res = {"e2a": e2a, "e2b": e2b, "smoke": smoke}[a.which](Path(a.root), a.k, Path(a.out))
    keys = res.get("routes") or res.get("configs") or {}
    parts = [f"{x}: {v.get('n_valid')}" for x, v in keys.items()]
    print(f"RESULT analyze {a.which}: {', '.join(parts) or 'no data'}"
          + ("" if a.k == K_REGISTERED else f" (K={a.k}: NOT confirmatory)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
