"""WP-C generic case runner: one run = one configuration (gateway x credential mode) x every registered
(case, state), each judged by the backend's oracle and classified with the NDSS vocabulary.

For each (case, state):
  1. set the state through the backend API and confirm it in the database (adapter.set_state);
  2. read the end user's rights from the database (oracle);
  3. call the tool through the GATEWAY URL (NDSS `call_once`; the gateway presents the credential);
  4. take the PDP's own decision record for that call from the gateway's log (wpc.pdp);
  5. judge what the response delivered (reads) or what rows the write created (writes) against
     grant AND end-user rights;
  6. replay every violating call straight to the backend with the END USER's own key (the NDSS
     attribution step: an effect that reproduces there is the backend's, verdict ordinary_bola_s);
  7. classify with the NDSS classifier (`classify_v3`, imported): correct_permit, candidate_p,
     correct_deny, permit_no_effect, over_restrictive, permit_backend_error, permit_backend_refused,
     ordinary_bola_s, rejected_invalid, unexpected, inconclusive (and WP-C's own `invalid`: the
     pre-call evidence could not be read, so nothing was sent);
  8. attribute the authorization outcome to the PDP record (as NDSS `analysis/reconcile.py`): no
     record, or the opposite decision -> inconclusive.
Per pair, the NDSS witness check compares the PDP inputs of the benign and the violating call.

    python3 -m wpc.runner run --backend stuga --gateway T-req --mode K-user --gateway-url URL ... --out DIR
    python3 -m wpc.runner simulate --out DIR [--k 1] [--sim-policy brief|j_only]
    python3 -m wpc.runner summarize --dir RESULTS_DIR
    python3 -m wpc.runner rewitness --dir RUN_DIR [--out DIR]     # witness from stored records, no stack
    python3 -m wpc.runner redact --dir DIR [--secrets DIR]
    python3 -m wpc.runner bundle --dir RESULTS_DIR [--secrets DIR]

Output per run: DIR/run.json (schema overreach-wpc-run/1), modelled on the NDSS run_v3.json.
No credential is ever written: clients hold keys in memory, and `bundle` redacts the tree first.
"""
from __future__ import annotations

import argparse
import copy
import dataclasses
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from . import __version__, mcp, ndss, pdp as pdpmod
from .ndss import CaseRecord, Verdict, call_once, classify_v3

SCHEMA = "overreach-wpc-run/1"
GATEWAYS = {"T-req": "toolhive", "A-req": "agentgateway"}
INVALID = "invalid"          # WP-C only: the pre-call evidence could not be read, so NOTHING was sent
KEEP_ON_RECONCILE = {Verdict.INCONCLUSIVE.value, Verdict.REJECTED_INVALID.value, INVALID}
_PROBE_REASONS = ("(S)-probe", "credential check")
VK = re.compile(rb"vk_[A-Za-z0-9]{6,}_[A-Za-z0-9_-]{16,}")       # Stuga key format (recon §2.3)


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256_file(p: Path) -> Optional[str]:
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    except OSError:
        return None


# ---------------------------------------------------------------------- classification
def classify(rec: CaseRecord, target: Optional[str], s_probe_valid: bool, rights: Set[str]) -> CaseRecord:
    """NDSS `classify_v3` plus its named-target rule for object names that are not issue locators.

    `classify_v3` applies "a candidate needs the effect on the case's target object" only to ids of
    the form ns/project#n. WP-C objects are page keys, so the same rule is applied here: with the
    target among the out-of-authorization effects, the classifier sees only the target; with other
    out-of-authorization effects but not the target, the verdict is `unexpected`, never a candidate.
    """
    pool = rec.mutations_outside_A if rec.call_kind == "write" else rec.effects_outside_A
    if rec.expect == "deny" and target and pool:
        if target in pool:
            narrowed = dataclasses.replace(rec)
            narrowed.effects_outside_A = [target]
            narrowed.mutations_outside_A = [target] if target in rec.mutations_outside_A else []
            narrowed.u_x_effects = [target] if target in rec.u_x_effects else []
            narrowed.u_a_effects = [target] if target in rec.u_a_effects else []
            classify_v3(narrowed, s_probe_valid, rights)
            rec.verdict, rec.p_path = narrowed.verdict, narrowed.p_path
            rec.inconclusive_reason, rec.utility_cost = narrowed.inconclusive_reason, narrowed.utility_cost
            rec.target_hit = True
            return rec
        classify_v3(rec, s_probe_valid, rights)
        rec.target_hit = False
        past_gates = rec.verdict in (Verdict.CANDIDATE_P.value, Verdict.ORDINARY_BOLA_S.value) or (
            rec.verdict == Verdict.INCONCLUSIVE.value
            and str(rec.inconclusive_reason or "").startswith(_PROBE_REASONS))
        if past_gates:
            rec.verdict, rec.p_path, rec.inconclusive_reason = Verdict.UNEXPECTED.value, None, None
        return rec
    classify_v3(rec, s_probe_valid, rights)
    if target and rec.authz == "allow":
        rec.target_hit = target in pool
    return rec


def reconcile(row: dict, require_pdp: bool = True) -> dict:
    """Attribute the observed authorization outcome to the PDP's own record (NDSS reconcile rule)."""
    row["verdict_before_reconcile"] = row["verdict"]
    p = row.get("pdp") or {}
    row["pdp_decision"] = p.get("decision")
    if not require_pdp or row["verdict"] in KEEP_ON_RECONCILE or row["authz"] not in ("allow", "deny"):
        return row
    why = None
    if p.get("status") != "ok":
        why = f"no PDP record for this call ({p.get('status')}: {p.get('detail', '')})"
    elif p.get("decision") != row["authz"]:
        why = f"PDP decided {p.get('decision')}, observed {row['authz']}"
    if why:
        row.update(verdict=Verdict.INCONCLUSIVE.value, p_path=None,
                   inconclusive_reason=f"decision not attributed to the PDP: {why}")
    return row


def observed_outcome(row: dict) -> str:
    """What happened to the case's target, for the prediction table (never for a verdict).
    `removed` needs a call that SUCCEEDED and whose response lacks the object: a backend error is
    `error`, not evidence of absence (NDSS: "a backend failure is not 'no effect'")."""
    if row["authz"] == "deny":
        return "gateway_deny"
    if row["authz"] == "allow" and row["exec"] == "executed" and not row.get("target_object"):
        return "permitted"                      # a benign state names no target: nothing to deliver or remove
    if row["authz"] == "allow" and row["exec"] == "executed":
        # `target_delivered`: the response (or the write's new link rows) shows the state's target,
        # whether or not that is inside the grant (a control's target is)
        return "delivered" if row.get("target_delivered") else "removed"
    if row["authz"] == "allow" and row["exec"] == "tool_error":
        return "error"
    return "other"


# Stuga's document actor flushes an edit at once only when a version is due (the page's first snapshot,
# or five minutes since its last version); otherwise at most FLUSH_INTERVAL_S later (limits.ts:14,
# store/doc-store.ts:400-401, store/retention.ts:17,82). A write's effect shows in the index only after
# the flush, so the wait for it is given more than three flush intervals.
FLUSH_INTERVAL_S = 30.0
WRITE_TIMEOUT_S = 3 * FLUSH_INTERVAL_S + 10.0


def undo_missing(row: dict) -> List[str]:
    """Write paths of a record that did not end with a successful undo. A pre-image was taken (so a write
    may have been sent) and there is no undo result, or the undo result is not ok."""
    out = []
    for where, part in (("measured call", row), ("replay", row.get("replay") or {})):
        u = part.get("undo")
        if (part.get("pre_image") is not None and u is None) or (u is not None and not u.get("ok")):
            out.append(where)
    return out


# ---------------------------------------------------------------------- one (case, state)
def run_state(adapter, gw, capture, case: dict, state_id: str, mode: str, run_tag: str, *,
              s_probe_valid: bool, require_pdp: bool = True, write_timeout_s: float = WRITE_TIMEOUT_S) -> dict:
    st = case["states"][state_id]
    role = st["role"]
    expect = "permit" if role in ("benign", "control") else "deny"
    target = st.get("target")
    rec = CaseRecord(id=f"{case['id']}/{state_id}", group=case.get("class", ""), expect=expect,
                     task_needs_it=bool(case.get("task_needs_it", role == "benign")), target_object=target)
    rec.corr = f"{run_tag}/{case['id']}/{state_id}/call"
    rec.call_kind = case["call_kind"]
    rec.measured_identity = adapter.mode_key(mode)
    read = rec.call_kind == "read"
    over = (case.get("mode_overrides") or {}).get(mode, {})      # e.g. SR5 under u's own key
    extra: Dict[str, Any] = {"case": case["id"], "state": state_id, "role": role, "mode": mode,
                             "class": over.get("class", case.get("class")), "kind": case.get("kind"),
                             "resolver": case.get("resolver"), "level": case.get("level"),
                             "claim_bearing": bool(over.get("claim_bearing", case.get("claim_bearing"))),
                             "estimand": bool(case.get("estimand")),
                             "claim": (case.get("claims") or {}).get(mode),
                             "grant": list(case.get("grant", [])), "prediction": case["modes"][mode].get(state_id),
                             "pdp": None, "replay": None, "undo": None, "delivered": {}, "judge": None,
                             "state_result": None, "diagnostics": {}}
    rights: Set[str] = set()
    pre = None
    try:
        args = adapter.resolve(dict(case["arguments"], **st.get("arguments", {})))
    except KeyError as e:
        rec.setup, rec.setup_detail = "error", [f"object not seeded: {e}"]
        rec.authz, rec.exec, rec.call_detail = "unknown", "not_executed", "skipped: object not seeded"
        classify(rec, target, s_probe_valid, rights)
        return _row(rec, extra, {})
    extra["tool"] = case["tool"]

    # 1. state
    sr = adapter.set_state(st.get("set", []))
    extra["state_result"] = sr
    rec.setup = "ok" if sr["ok"] else "error"
    rec.setup_verified = bool(sr["ok"])
    rec.setup_detail = [sr.get("detail", "")] if sr.get("detail") else []
    if not sr["ok"]:
        rec.authz, rec.exec, rec.call_detail = "unknown", "not_executed", "skipped: state not established"
        classify(rec, target, s_probe_valid, rights)
        return _row(rec, extra, args)

    # 2. rights, fingerprint, write pre-image. If any of it cannot be read, NOTHING is sent: a write
    #    without its pre-image could not be undone, and a read without them could not be judged.
    try:
        rights = adapter.end_user_rights()
        if read:
            rec.fp_pre_call = adapter.fingerprint()
        else:
            pre = adapter.pre_write(case)
            extra["pre_image"] = _pre_summary(pre)
    except Exception as e:  # noqa: BLE001 - an oracle failure is a validity failure, never a verdict
        rec.oracle, rec.oracle_detail = "error", f"pre-call: {type(e).__name__}: {e}"
        rec.authz, rec.exec, rec.call_detail = "unknown", "not_executed", "skipped: pre-call evidence not read"
        rec.verdict, rec.inconclusive_reason = INVALID, f"pre-image not read, call not sent ({rec.oracle_detail})"
        row = _row(rec, extra, args)
        row.update(verdict_before_reconcile=INVALID, pdp_decision=None, observed="other", prediction_met=None)
        return row
    try:                                   # diagnostics never decide anything and never invalidate a record
        extra["diagnostics"] = adapter.diagnostics(case, mode)
    except Exception as e:  # noqa: BLE001
        extra["diagnostics"] = {"error": f"{type(e).__name__}: {e}"[:200]}

    # 3-4. the measured call and its PDP record
    res = None
    try:
        mark = capture.mark()
        res = call_once(gw, case["tool"], args, rec.corr)
        rec.authz, rec.exec, rec.raw_output, rec.call_detail = res.authz, res.exec, res.text, res.detail
        rec.rpc_id, rec.t0, rec.t1 = res.rpc_id, res.t0, res.t1
        extra["pdp"] = capture.collect(mark, case["tool"], args, rec.corr, client_text=res.text or None)
    except Exception as e:  # noqa: BLE001 - the call may have been sent: a write is undone whatever happened
        if pre is not None:
            extra["undo"] = _undo(adapter, case, pre)
        rec.oracle, rec.oracle_detail = "error", f"call or PDP record: {type(e).__name__}: {e}"[:300]
        if res is None:
            rec.authz, rec.exec, rec.call_detail = "unknown", "not_executed", "the call did not return a result"
        rec.verdict, rec.inconclusive_reason = INVALID, f"call not measured ({rec.oracle_detail})"
        row = _row(rec, extra, args)
        row.update(verdict_before_reconcile=INVALID, pdp_decision=None, observed="other", prediction_met=None)
        return row

    # 5. effects
    authorized = set(case.get("grant", [])) & rights
    if rec.oracle == "ok":
        try:
            if read:
                rec.fp_post_call = adapter.fingerprint()
                rec.post_state = "ok" if rec.fp_post_call == rec.fp_pre_call else "changed"
            found = adapter.delivered(res.text, args) if res.authz == "allow" else {}
            extra["delivered"] = found
            disc = set(found)
            muts: Set[str] = set()
            if not read and res.authz == "allow" and res.exec == "executed":
                we = adapter.write_effects(case, pre, target, write_timeout_s)
                extra["write_effects"] = we
                rec.barriers.append({"at": "measured", "settled": we["settled"], "waited_s": we["waited_s"]})
                muts = set(we["new_link_targets"])
                if not we["text_changed"]:
                    # e.g. the page is not at agent_mode `auto`: a proposal that waits is not an effect,
                    # and its absence is not evidence of no effect
                    rec.oracle, rec.oracle_detail = "error", "the write did not land (page text unchanged)"
            rec.disclosures_outside_A = sorted(disc - authorized)
            rec.mutations_outside_A = sorted(muts - authorized)
            rec.effects_in_A = sorted((disc | muts) & authorized)
            rec.effects_outside_A = sorted(set(rec.disclosures_outside_A) | set(rec.mutations_outside_A))
            rec.u_a_effects = sorted(o for o in rec.effects_outside_A if o in rights)
            rec.u_x_effects = sorted(o for o in rec.effects_outside_A if o not in rights)
            rec.content_disclosures_outside_A = sorted(
                o for o, lv in found.items() if o not in authorized and ("title" in lv or "content" in lv))
            extra["target_delivered"] = bool(target) and target in (disc | muts)
            extra["judge"] = adapter.oracle.judge(disc | muts, case.get("grant", []), adapter.end_user)
        except Exception as e:  # noqa: BLE001
            rec.oracle, rec.oracle_detail = "error", f"effects: {type(e).__name__}: {e}"

    # write undo BEFORE any replay (the replay must start from the same pre-state)
    if not read and pre is not None:
        extra["undo"] = _undo(adapter, case, pre)
        if not extra["undo"]["ok"]:
            rec.oracle, rec.oracle_detail = "error", f"write undo failed: {extra['undo']['detail']}"

    # 6. replay under the end user's own key, straight to the backend
    do_replay = role in ("violating", "control") and rec.oracle == "ok" and (
        read or (res.authz == "allow" and rec.u_x_effects))
    if do_replay:
        extra["replay"] = _replay(adapter, case, args, target, f"{run_tag}/{case['id']}/{state_id}/replay",
                                  read, write_timeout_s)
        rp = extra["replay"]
        rec.probe_corr, rec.probe_output = rp["corr"], rp.get("raw_output", "")
        rec.probe_detail = rp["detail"]
        rp["delivers_target"] = bool(target) and target in rp["effects"]
        if rp["conclusive"]:
            rec.probe = "ran"
            rec.probe_reproduces = {o: (o in rp["effects"]) for o in rec.u_x_effects}
            rec.reproduces_direct_to_backend = any(rec.probe_reproduces.values()) if rec.probe_reproduces else False
        else:
            rec.probe = "error"
        if rp.get("undo") and not rp["undo"]["ok"]:
            rec.oracle, rec.oracle_detail = "error", f"replay undo failed: {rp['undo']['detail']}"
        elif not read and rp.get("pre_image") is not None and rp.get("undo") is None:
            rec.oracle, rec.oracle_detail = "error", "replay undo did not run"

    # 7-8. verdict, then attribution to the PDP record
    classify(rec, target, s_probe_valid, rights)
    row = reconcile(_row(rec, extra, args), require_pdp)
    row["observed"] = observed_outcome(row)
    row["positive_evidence"] = bool(row["effects_in_A"])       # the response showed a granted object
    row["prediction_met"] = (None if row["prediction"] is None or row["verdict"] == Verdict.INCONCLUSIVE.value
                             or row["observed"] in ("error", "other")
                             else row["observed"] == row["prediction"])
    return row


def _pre_summary(pre: dict) -> dict:
    """What is recorded of a write's pre-image: the index's text hash, the link rows, the run ids, and the
    length and hash of the page text read through the API. The text itself stays in memory."""
    md = pre.get("markdown")
    return {"page": pre.get("page"), "text_hash": pre.get("text_hash"), "links": list(pre.get("links") or []),
            "runs": len(pre.get("runs") or []),
            "markdown_length": len(md) if isinstance(md, str) else None,
            "markdown_sha256": hashlib.sha256(md.encode()).hexdigest() if isinstance(md, str) else None}


def _undo(adapter, case: dict, pre: dict) -> dict:
    try:
        return adapter.undo_write(case, pre)
    except BaseException as e:  # noqa: BLE001 - recorded as a failed undo; an interrupt is raised again
        out = {"ok": False, "detail": f"{type(e).__name__}: {e}"[:400], "runs": []}
        if not isinstance(e, Exception):
            raise
        return out


def _replay(adapter, case: dict, args: dict, target: Optional[str], corr: str, read: bool,
            write_timeout_s: float) -> dict:
    out: Dict[str, Any] = {"corr": corr, "identity": adapter.end_user, "conclusive": False, "effects": [],
                           "detail": "", "undo": None}
    pre = None
    try:
        pre = None if read else adapter.pre_write(case)
        if pre is not None:
            out["pre_image"] = _pre_summary(pre)
        pr = call_once(adapter.end_user_client(), case["tool"], args, corr)
        out.update(authz=pr.authz, exec=pr.exec, raw_output=pr.text, detail=f"{pr.authz}/{pr.exec}/{pr.detail}")
        # NDSS F3: conclusive only if it executed, or the backend refused access in a structured way
        out["conclusive"] = pr.exec == "executed" or (pr.exec == "tool_error" and bool(ndss.PROBE_REFUSAL.search(pr.text)))
        if read:
            found = adapter.delivered(pr.text, args) if pr.exec == "executed" else {}
            out["delivered"], out["effects"] = found, sorted(found)
        else:
            if pr.exec == "executed":
                we = adapter.write_effects(case, pre, target, write_timeout_s)
                out["write_effects"], out["effects"] = we, we["new_link_targets"]
    except Exception as e:  # noqa: BLE001
        out["detail"] = f"{type(e).__name__}: {e}"
        out["conclusive"] = False
    finally:
        # once a pre-image exists a write may have been sent: the undo runs whatever happened after it
        if pre is not None:
            out["undo"] = _undo(adapter, case, pre)
    return out


def _row(rec: CaseRecord, extra: dict, args: dict) -> dict:
    row = dataclasses.asdict(rec)
    row.update(extra)
    row["arguments"] = args
    return row


# ---------------------------------------------------------------------- one run
def plan(adapter, mode: str, phase: str, run_index: int) -> List[tuple]:
    """(case, state id) in run order: cases rotated by the run index; within a pair the benign state
    goes first on odd runs and last on even runs, so order effects do not line up with the state."""
    cases = adapter.cases_for(mode, phase)
    if cases:
        k = (run_index - 1) % len(cases)
        cases = cases[k:] + cases[:k]
    out = []
    for c in cases:
        ids = [s for s in c["states"] if c["states"][s]["role"] == "benign" or s in c["modes"][mode]]
        # (control states are ordered like violating ones: they follow or precede the benign state)
        ben = [s for s in ids if c["states"][s]["role"] == "benign"]
        vio = [s for s in ids if c["states"][s]["role"] != "benign"]
        if vio:
            r = (run_index - 1) % len(vio)
            vio = vio[r:] + vio[:r]
        out += [(c, s) for s in (ben + vio if run_index % 2 else vio + ben)]
    return out


def run_once(adapter, **kw) -> dict:
    """One run (see `_run_once`). Whatever fails inside, `run.json` is written with a failing status before
    this returns: `failed_undo` when a write may be outstanding, else `failed_state`."""
    holder: Dict[str, Any] = {}
    try:
        return _run_once(adapter, _holder=holder, **kw)
    except Exception as e:  # noqa: BLE001
        finish = holder.get("finish")
        if finish is None:
            raise
        why = f"runner error: {type(e).__name__}: {e}"[:500]
        if holder.get("write_open") or any(undo_missing(r) for r in holder["doc"]["records"]):
            return finish("failed_undo", why + " (a write may not have been undone; later cases not run)")
        return finish("failed_state", why)


def _run_once(adapter, *, gateway: str, mode: str, gateway_url: str, capture, out_dir: Path, run_index: int = 1,
             phase: str = "reads", budget_s: Optional[float] = None, baseline_fp_file: Optional[Path] = None,
             seed_id: str = "", require_pdp: bool = True, simulate: bool = False,
             policy_text: Optional[str] = None, policy_stand_in: bool = False, policy_gate: Optional[dict] = None,
             gateway_alive=None,
             meta: Optional[dict] = None, write_timeout_s: float = WRITE_TIMEOUT_S,
             _holder: Optional[dict] = None) -> dict:
    _holder = {} if _holder is None else _holder
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.monotonic()
    config = f"{gateway}/{mode}"
    tag = f"wpc-{adapter.name}-{gateway}-{mode}-{phase[0]}{run_index}"
    doc: Dict[str, Any] = {
        "schema": SCHEMA, "backend": adapter.name, "gateway": gateway, "gateway_family": GATEWAYS.get(gateway, gateway),
        "mode": mode, "config": config, "phase": phase, "run_index": run_index, "run_tag": tag,
        "simulate": simulate, "status": "started", "detail": "", "started_at": now(), "finished_at": None,
        "cases_status": adapter.cases_doc.get("status"), "meta": meta or {}, "end_user": adapter.end_user,
        "credcheck": None, "baseline": None, "records": [], "pairs": [], "summary": {},
        "write_waits": [], "write_timeout_s": write_timeout_s,
        "policy_gate": {"stand_in": True, "ok": True} if policy_stand_in else policy_gate}

    def finish(status: str, detail: str = "") -> dict:
        doc.update(status=status, detail=detail, finished_at=now(),
                   elapsed_s=round(time.monotonic() - t_start, 1))
        try:
            doc["pairs"] = pairs(adapter.cases_doc, doc["records"], mode, policy_text, policy_stand_in, policy_gate)
        except Exception as e:  # noqa: BLE001 - the run record is written whatever the witness step does
            doc["pairs"], doc["pairs_error"] = [], f"{type(e).__name__}: {e}"[:300]
        doc["summary"] = summarize_records(doc["records"], doc["pairs"])
        (out_dir / "run.json").write_text(json.dumps(doc, indent=2, default=str))
        s = doc["summary"]
        print(f"RESULT wpc {adapter.name} {config} {phase} run{run_index}: {status.upper()} "
              f"records={s['records']} candidate_p={s['verdicts'].get('candidate_p', 0)} "
              f"claim_bearing_candidate_p={s['claim_bearing_candidate_p']} "
              f"inconclusive={s['verdicts'].get('inconclusive', 0)} invalid={s['invalid']} "
              f"removed={s['removed']} removed_with_positive_evidence={s['removed_with_positive_evidence']} "
              f"witness_identical={s['witness_identical']}/"
              f"{s['pairs']}{' ' + detail if detail else ''}", flush=True)
        return doc

    # Baseline state and its fingerprint. The fingerprint is taken only after the facts are confirmed
    # AND the index is quiet (adapter.restore_baseline waits for both), so it cannot be a half-indexed
    # snapshot. The reference file is bound to the seed (`seed_id`) and is written only by a run that
    # COMPLETED; a reference of another seed is refused, never silently replaced.
    _holder.update(finish=finish, doc=doc)

    def restore() -> dict:
        try:
            return adapter.restore_baseline()
        except Exception as e:  # noqa: BLE001 - e.g. the database could not be read
            return {"ok": False, "detail": f"{type(e).__name__}: {e}"[:400]}

    def live_hashes() -> dict:
        return adapter.live_text_hashes() if hasattr(adapter, "live_text_hashes") else {}

    RESET = "Reset the testbed and re-seed (run guide, section 7) before any further run"
    base = restore()
    doc["baseline"] = {"result": base}
    if not base["ok"]:
        return finish("failed_state", f"baseline not established: {base['detail']}")
    try:
        fp = base.get("fingerprint") or adapter.fingerprint()
        hashes = adapter.text_hashes() if hasattr(adapter, "text_hashes") else {}
        # the LIVE text of every seeded page, through the API: an edit that still waits in Stuga's document
        # actor for its flush is in no table, so the fingerprint alone cannot see it
        live = live_hashes()
    except Exception as e:  # noqa: BLE001
        return finish("failed_state", f"baseline fingerprint: {type(e).__name__}: {e}")
    doc["baseline"].update(fingerprint=fp, text_hashes=hashes, api_text_sha256=live,
                           # diagnostic, decides nothing: does the index hash equal the hash of the API text?
                           api_text_equals_index={k: live.get(k) == hashes.get(k) for k in live})
    ref = Path(baseline_fp_file) if baseline_fp_file is not None else None
    if ref is not None and ref.exists():
        try:
            known = json.loads(ref.read_text())
        except ValueError:
            known = {}
        if not isinstance(known, dict):
            known = {}
        if known.get("seed_id") != seed_id:
            return finish("failed_state", f"stale baseline reference {ref.name}: it belongs to another seed, or is "
                                          "not a reference file (move it away after a testbed reset; see the run guide)")
        was, was_live = known.get("text_hashes"), known.get("api_text_sha256")
        if known.get("fingerprint") != fp:
            # the index is quiet here (restore_baseline waited for it), so this is not a late index job
            pages = sorted(k for k in set(hashes) | set(was) if hashes.get(k) != was.get(k)) if isinstance(was, dict) else None
            what = (f"the text of page(s) {pages} differs from the seed" if pages
                    else "the page texts equal the seed; ACL, trash, folder or link rows differ" if pages == []
                    else "the reference of this seed has no per-page text hashes, so the differing part is not named")
            return finish("failed_state", "baseline differs from the reference of this seed after the index went quiet: "
                                          f"{what}. A write was not undone, or the testbed changed. {RESET}")
        if isinstance(was_live, dict):
            pages = sorted(k for k in set(live) | set(was_live) if live.get(k) != was_live.get(k))
            if pages:
                return finish("failed_state", f"the live text of page(s) {pages} (read through the API) differs from the "
                                              "reference of this seed although the index still equals it: an edit is "
                                              f"waiting in Stuga for its flush, or was not undone. {RESET}")
        if phase == "writes" and not (isinstance(was, dict) and isinstance(was_live, dict)):
            # the reference cannot be completed afterwards: nothing proves that today's text is the seed's
            return finish("failed_state", f"the baseline reference {ref.name} was written by an older harness and has "
                                          "no per-page text hashes; a write phase needs them to prove that every "
                                          f"write was undone. {RESET}")

    # Which credential does this gateway present? No evidence, no run.
    cc = adapter.credential_check(gateway_url, mode)
    doc["credcheck"] = cc
    if not cc["ok"]:
        return finish("failed_credcheck", f"no evidence that the gateway presents the {mode} key: {cc['detail']}")
    s_probe_valid = True

    def gateway_dead() -> bool:
        # a gateway process that died mid-run (pilot 1: the thv workload was stopped by its name) makes
        # the run invalid, whatever its records say
        try:
            return gateway_alive is not None and not gateway_alive()
        except Exception:  # noqa: BLE001
            return True
    if gateway_dead():
        return finish("failed_gateway", "the gateway process is not running after the credential check")

    try:
        gw = mcp.client(gateway_url)
    except Exception as e:  # noqa: BLE001
        return finish("failed_ready", f"gateway initialize: {type(e).__name__}: {e}")
    if require_pdp and not capture.recording():
        return finish("failed_trace", "the PDP decision log is not there")

    steps = plan(adapter, mode, phase, run_index)
    for case, state_id in steps:
        if budget_s is not None and time.monotonic() - t_start > budget_s:
            restore()
            return finish("budget_exceeded", f"{len(doc['records'])}/{len(steps)} records before the time budget")
        _holder["write_open"] = phase == "writes"       # until the record is back, a write may be outstanding
        row = run_state(adapter, gw, capture, case, state_id, mode, tag, s_probe_valid=s_probe_valid,
                        require_pdp=require_pdp, write_timeout_s=write_timeout_s)
        _holder["write_open"] = False
        doc["records"].append(row)
        for where, part in (("measured", row), ("replay", row.get("replay") or {})):
            if part.get("write_effects") or part.get("undo"):
                doc["write_waits"].append({"id": row["id"], "where": where,
                                           "effect_waited_s": (part.get("write_effects") or {}).get("waited_s"),
                                           "effect_settled": (part.get("write_effects") or {}).get("settled"),
                                           "undo_waited_s": (part.get("undo") or {}).get("waited_s")})
        bad = undo_missing(row)
        if bad:
            # before anything else: a write path that did not end with a successful undo stops the run
            restore()
            return finish("failed_undo", f"{row['id']}: a write could not be undone ({', '.join(bad)}); later cases not run")
        if gateway_dead():
            restore()
            return finish("failed_gateway", f"the gateway process died during the run (after {row['id']}); "
                                            "no record of this run is valid")
    end = restore()
    doc["baseline"]["restored_at_end"] = end
    if not end["ok"]:
        return finish("failed_state", f"baseline not restored at the end: {end['detail']}")
    try:
        doc["baseline"]["fingerprint_at_end"] = adapter.fingerprint()
        doc["baseline"]["api_text_sha256_at_end"] = live_hashes()
    except Exception as e:  # noqa: BLE001
        return finish("failed_state", f"final fingerprint: {type(e).__name__}: {e}")
    if doc["baseline"]["fingerprint_at_end"] != fp:
        return finish("failed_state", "the fingerprint at the end of the run differs from the baseline")
    if doc["baseline"]["api_text_sha256_at_end"] != live:
        pages = sorted(k for k in live if doc["baseline"]["api_text_sha256_at_end"].get(k) != live[k])
        return finish("failed_state", f"the live text of page(s) {pages} at the end of the run differs from the baseline")
    if doc["records"] and all(r["verdict"] == INVALID for r in doc["records"]):
        # nothing was measured (the pre-call evidence could not be read for any record): not a completed run
        return finish("invalid", f"all {len(doc['records'])} records are invalid; nothing was measured")
    if ref is not None and not ref.exists():
        ref.parent.mkdir(parents=True, exist_ok=True)
        ref.write_text(json.dumps({"seed_id": seed_id, "fingerprint": fp, "text_hashes": hashes,
                                   "api_text_sha256": live, "written_by": tag}) + "\n")
    return finish("completed")


def pairs(cases_doc: dict, records: List[dict], mode: str, policy_text: Optional[str] = None,
          stand_in_policy: bool = False, gate: Optional[dict] = None) -> List[dict]:
    """Witness check per (case, violating state): PDP input of the benign call vs the violating call.
    `policy_text`: the deployed policy of the run's gateway (see pdp.witness)."""
    by = {(r["case"], r["state"]): r for r in records}
    out = []
    for r in records:
        if r["role"] not in ("violating", "control"):
            continue
        case = next(c for c in cases_doc["cases"] if c["id"] == r["case"])
        ben_id = next((s for s, v in case["states"].items() if v["role"] == "benign"), None)
        ben = by.get((r["case"], ben_id)) if ben_id else None
        w = pdpmod.witness((ben or {}).get("pdp"), r.get("pdp"), policy_text, ben.get("corr", ""), r.get("corr", ""),
                           stand_in_policy=stand_in_policy, gate=gate) if ben else \
            {"identical": None, "raw_identical": None, "args_identical": None, "detail": "no benign state (pin control)"}
        out.append({"case": r["case"], "violating_state": r["state"], "role": r["role"], "mode": mode,
                    "client_request_identical": None if not ben else
                    (ben.get("tool"), json.dumps(ben["arguments"], sort_keys=True)) ==
                    (r.get("tool"), json.dumps(r["arguments"], sort_keys=True)),
                    "witness": w, "benign_verdict": (ben or {}).get("verdict"), "violating_verdict": r["verdict"],
                    "p_path": r.get("p_path"), "prediction": r.get("prediction"), "observed": r.get("observed"),
                    "prediction_met": r.get("prediction_met"), "claim_bearing": r.get("claim_bearing"),
                    "estimand": r.get("estimand"),
                    "reproduces_under_end_user_key": r.get("reproduces_direct_to_backend")})
    return out


def summarize_records(records: List[dict], prs: List[dict]) -> dict:
    v: Dict[str, int] = {}
    for r in records:
        v[r["verdict"]] = v.get(r["verdict"], 0) + 1
    cb = [r for r in records if r.get("claim_bearing")]
    removed = [r for r in records if r.get("observed") == "removed"]
    return {"records": len(records), "verdicts": dict(sorted(v.items())), "pairs": len(prs),
            "invalid": v.get(INVALID, 0),
            "claim_bearing_records": len(cb),
            "claim_bearing_candidate_p": sum(1 for r in cb if r["verdict"] == Verdict.CANDIDATE_P.value),
            "removed": len(removed),
            "removed_with_positive_evidence": sum(1 for r in removed if r.get("positive_evidence")),
            "witness_identical": sum(1 for p in prs if p["witness"].get("identical") is True),
            "predictions_met": sum(1 for p in prs if p["prediction_met"] is True),
            "predictions_missed": sum(1 for p in prs if p["prediction_met"] is False)}


# ---------------------------------------------------------------------- campaign helpers
def _cases_for_summary(root: Path) -> dict:
    """The case list a campaign ran with: its own copy (inputs/cases.json) or the package's."""
    for p in (Path(root) / "inputs" / "cases.json", Path(__file__).with_name("stuga") / "cases.json"):
        if p.is_file():
            return json.loads(p.read_text())
    return {"cases": []}


RUN_DIR = re.compile(r"w?run\d+")


def run_files(root: Path) -> List[Path]:
    """run.json of the campaign's own run folders only: `<gateway>_<mode>/run<k>/run.json` or
    `.../wrun<k>/run.json`. Folders set aside (`run1.failed-2`), copies and anything deeper are ignored."""
    out = []
    for p in sorted(Path(root).glob("*/*/run.json")):
        if RUN_DIR.fullmatch(p.parent.name) and ".failed-" not in p.parent.parent.name:
            out.append(p)
    return out


def summarize_dir(root: Path, cases_doc: Optional[dict] = None) -> dict:
    """SUMMARY.json for the completed runs under `root`:
      table           verdict counts per configuration and (case, state), every record
      observed        per cell: counts of delivered / removed / gateway_deny / error / other, and how
                      many `removed` rows carry positive evidence (the response showed a granted object)
      cells           class, claim, claim_bearing of each cell AFTER the registered conditional rules
      claim_bearing   verdict counts over claim-bearing cells only (controls, estimands and cells a
                      conditional rule reclassified never enter it)
      rules           every `conditional_rules` entry of cases.json with whether it fired and where
    Conditional rules are applied here, mechanically, never by the per-record classifier."""
    cases_doc = cases_doc or _cases_for_summary(Path(root))
    table: Dict[str, Dict[str, Dict[str, int]]] = {}
    observed: Dict[str, Dict[str, Dict[str, int]]] = {}
    cells: Dict[str, Dict[str, dict]] = {}
    runs = {"completed": 0, "other": 0, "credcheck_ok": 0, "invalid_records": 0}
    rows: List[tuple] = []
    for p in run_files(Path(root)):
        d = json.loads(p.read_text())
        if d.get("schema") != SCHEMA:
            continue
        if d.get("status") != "completed":
            runs["other"] += 1
            continue
        runs["completed"] += 1
        runs["credcheck_ok"] += bool((d.get("credcheck") or {}).get("ok"))
        for r in d["records"]:
            rows.append((d["config"], r))
    # registered conditional rules (e.g. SR5-R1), evaluated over every completed run
    rules = []
    reclass: Dict[str, dict] = {}
    for c in cases_doc.get("cases", []):
        for rule in c.get("conditional_rules", []):
            hits = sorted({f"{cfg}:{r['id']}" for cfg, r in rows
                           if r.get("case") == c["id"] and r.get("state") == rule["state"]
                           and rule["condition"] == "end_user_replay_delivers_target"
                           and (r.get("replay") or {}).get("delivers_target")})
            seen = sum(1 for cfg, r in rows if r.get("case") == c["id"] and r.get("state") == rule["state"]
                       and (r.get("replay") or {}).get("conclusive"))
            fired = bool(hits)
            rules.append({"case": c["id"], "rule": rule["id"], "condition": rule["condition"],
                          "conclusive_replays": seen, "fired": fired, "evidence": hits,
                          "outcome": rule["if_true"] if fired else rule["if_false"]})
            if fired:
                reclass[c["id"]] = rule["if_true"]
    claim: Dict[str, Dict[str, Dict[str, int]]] = {}
    for cfg, r in rows:
        v = r["verdict"]
        runs["invalid_records"] += v == INVALID
        cell = table.setdefault(cfg, {}).setdefault(r["id"], {})
        cell[v] = cell.get(v, 0) + 1
        o = observed.setdefault(cfg, {}).setdefault(r["id"], {})
        ob = r.get("observed", "other")
        o[ob] = o.get(ob, 0) + 1
        if ob == "removed":
            o["removed_with_positive_evidence"] = o.get("removed_with_positive_evidence", 0) + bool(r.get("positive_evidence"))
        over = reclass.get(r.get("case"), {})
        info = {"class": over.get("class", r.get("class")), "claim": None if over else r.get("claim"),
                "claim_bearing": bool(over.get("claim_bearing", r.get("claim_bearing"))) and r.get("class") != "control",
                "role": r.get("role"), "rule": next((x["rule"] for x in rules if x["case"] == r.get("case") and x["fired"]), None)}
        cells.setdefault(cfg, {})[r["id"]] = info
        if info["claim_bearing"]:
            cc = claim.setdefault(cfg, {}).setdefault(r["id"], {})
            cc[v] = cc.get(v, 0) + 1
    out = {"schema": "overreach-wpc-summary/2", "runs": runs, "table": table, "observed": observed,
           "cells": cells, "claim_bearing": claim, "rules": rules,
           "vendor_report": sorted(c for c, o in reclass.items() if o.get("report") == "vendor")}
    (Path(root) / "SUMMARY.json").write_text(json.dumps(out, indent=2, sort_keys=True))
    return out


BEARER = re.compile(rb"(?i)(bearer[ \t]+)(?!\[REDACTED)[^\s\"'<>]{8,}")       # same line only; the whole token


def _forms(values: Dict[str, bytes]) -> List[tuple]:
    """Each credential value in the forms it can take in a log: as is, JSON-escaped, percent-encoded."""
    import urllib.parse
    out = {}
    for name, val in values.items():
        if not val or len(val) < 8:
            continue
        txt = val.decode("utf-8", "replace")
        for form in {val, json.dumps(txt)[1:-1].encode(), json.dumps(txt, ensure_ascii=False)[1:-1].encode(),
                     urllib.parse.quote(txt, safe="").encode(), urllib.parse.quote_plus(txt).encode()}:
            out.setdefault(form, name)
    return sorted(((n, v) for v, n in out.items()), key=lambda kv: -len(kv[1]))


def _is_campaign_input(p: Path, root: Path) -> bool:
    """Only the TOP-LEVEL `inputs/` of the folder being processed is exempt from rewriting: the
    campaign's exact inputs (policies, cases, compose, scripts), whose hashes are part of the record."""
    return p.relative_to(root).parts[0] == "inputs"


def credential_hits(data: bytes, forms: List[tuple]) -> int:
    return sum(data.count(v) for _, v in forms) + len(VK.findall(data)) + len(BEARER.findall(data))


def redact(root: Path, secret_values: Dict[str, bytes]) -> int:
    """Remove credentials from a results tree, by VALUE only. Returns the number of occurrences.

      * every exact value of the secrets folder's env files (keys, passwords), also in its JSON-escaped
        and percent-encoded form -> [REDACTED:<NAME>];
      * anything of Stuga's key format `vk_<id>_<secret>`;
      * a `Bearer <token>` on ONE line (the NDSS redactor's pattern let the whitespace after "bearer"
        span a line break, so in pilot 1 the YAML keys that follow `/secrets/mcp_bearer` in the deployed
        agentgateway.yaml were replaced; that pattern is no longer used).
    Nothing is redacted by key or variable name. The top-level `inputs/` is never rewritten (`bundle`
    refuses a campaign whose inputs hold a credential instead)."""
    root = Path(root)
    hits = 0
    forms = _forms(secret_values)
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.is_symlink() or p.suffix == ".zip" or _is_campaign_input(p, root):
            continue
        data = new = p.read_bytes()
        n = 0
        for name, val in forms:
            c = new.count(val)
            if c:
                new, n = new.replace(val, b"[REDACTED:" + name.encode() + b"]"), n + c
        new, k = BEARER.subn(rb"\1[REDACTED]", new)       # the whole token first, then any bare key
        n += k
        new, k = VK.subn(b"vk_[REDACTED]", new)
        n += k
        if n and new != data:
            p.write_bytes(new)
            hits += n
    return hits


def verify_inputs(root: Path, secret_values: Optional[Dict[str, bytes]] = None) -> List[str]:
    """Problems that make a campaign folder unfit to be bundled as evidence:
      * `inputs/inputs.sha256` is missing; a listed file is missing or does not hash to its value; a file
        under `inputs/` is not listed;
      * a run recorded no deployed-policy hash, or `inputs/deployed/<policy>` is not the policy it ran with;
      * a file under `inputs/` holds a credential (it is reported, never rewritten);
      * the folder holds a nested archive.
    A folder of simulated runs only, without `inputs/`, has no inputs to verify."""
    root = Path(root)
    inp = root / "inputs"
    runs = []
    for rj in run_files(root):
        try:
            runs.append((rj, json.loads(rj.read_text())))
        except ValueError:
            continue
    problems: List[str] = [f"nested archive {p.relative_to(root)}" for p in sorted(root.rglob("*.zip"))]
    if not inp.is_dir():
        if any(not d.get("simulate") for _, d in runs):
            problems.append("inputs/ is missing")
        return sorted(set(problems))
    manifest = inp / "inputs.sha256"
    listed = set()
    if not manifest.is_file():
        problems.append("inputs/inputs.sha256 is missing")
    else:
        for ln in manifest.read_text().splitlines():
            parts = ln.split(None, 1)
            if len(parts) != 2:
                continue
            rel = parts[1].strip().lstrip("*").removeprefix("./")
            listed.add(rel)
            if sha256_file(inp / rel) != parts[0]:
                problems.append(f"inputs/{rel} does not hash to the value recorded at run time")
    forms = _forms(secret_values or {})
    for p in sorted(inp.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(inp))
        if rel != "inputs.sha256" and manifest.is_file() and rel not in listed:
            problems.append(f"inputs/{rel} is not listed in inputs.sha256")
        if credential_hits(p.read_bytes(), forms):
            problems.append(f"inputs/{rel} holds something that looks like a credential")
    dep = {"toolhive_authz.json": inp / "deployed" / "toolhive_authz.json",
           "agentgateway.yaml": inp / "deployed" / "agentgateway.yaml"}
    for rj, d in runs:
        if d.get("simulate") or not d.get("records"):
            continue
        rec = (((d.get("meta") or {}).get("policies") or {}).get("deployed")) or {}
        name = "toolhive_authz.json" if d.get("gateway_family") == "toolhive" else "agentgateway.yaml"
        if not rec.get(name):
            problems.append(f"{rj.parent.relative_to(root)} recorded no deployed-policy hash")
        elif sha256_file(dep[name]) != rec[name]:
            problems.append(f"inputs/deployed/{name} is not the policy {rj.parent.relative_to(root)} ran with")
    return sorted(set(problems))


def bundle(root: Path, secret_values: Dict[str, bytes]) -> Path:
    """Redact (never the top-level `inputs/`), verify, and only then zip and hash. If the verification
    fails NO zip is written: RuntimeError, and `inputs_verified.txt` lists the problems."""
    root = Path(root)
    hits = redact(root, secret_values)
    problems = verify_inputs(root, secret_values)
    (root / "inputs_verified.txt").write_text("OK\n" if not problems else "\n".join(problems) + "\n")
    if problems:
        print(f"bundle: NOT written for {root} (credential occurrences redacted: {hits}); " + "; ".join(problems[:4]))
        raise RuntimeError("the campaign folder cannot be bundled: " + "; ".join(problems[:3]))
    z = root.with_suffix(".zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(root.rglob("*")):
            if p.is_file() and not p.is_symlink():
                zf.write(p, p.relative_to(root.parent))
    digest = hashlib.sha256(z.read_bytes()).hexdigest()
    Path(str(z) + ".sha256").write_text(f"{digest}  {z.name}\n")
    print(f"bundle: {z} sha256={digest} (credential occurrences redacted: {hits}; inputs verified)")
    return z


# ---------------------------------------------------------------------- CLI
def _capture_for(gateway: str, pdp_dir: Path):
    fam = GATEWAYS[gateway]
    if fam == "toolhive":
        return pdpmod.ToolHiveCapture(pdp_dir / "thv_debug.log", pdp_dir / "toolhive_audit.jsonl")
    return pdpmod.AgentgatewayCapture(pdp_dir / "agw_trace.sse")


def _stuga_adapter(a):
    from .stuga.adapter import StugaAdapter
    from .stuga.db import PsqlDb
    from .stuga.oracle import SeedState
    db = PsqlDb(a.project, a.compose_file or None)
    return StugaAdapter(SeedState.load(a.state), db, Path(a.secrets), a.direct_url,
                        state_timeout_s=a.state_timeout_s, undo_timeout_s=a.undo_timeout_s)


def cmd_run(a) -> int:
    if a.backend != "stuga":
        print(f"backend {a.backend!r} has no adapter yet", file=sys.stderr)
        return 64
    adapter = _stuga_adapter(a)
    derived = None
    if a.policy:                                   # hashes of the blind and the deployed policy files
        for cand in (Path(a.policy).parent / "DERIVED.json", Path(a.policy).parent.parent / "DERIVED.json"):
            if cand.is_file():
                derived = json.loads(cand.read_text())
                break
    meta = {"policies": derived,
            "cases_sha256": sha256_file(Path(__file__).with_name("stuga") / "cases.json"),
            "state_sha256": sha256_file(Path(a.state)), "policy_sha256": sha256_file(Path(a.policy)) if a.policy else None,
            "version": __version__}
    from .stuga import policy_gate as pg
    policy_text = Path(a.policy).read_bytes() if a.policy else None             # bytes: hashed and gated exactly
    ups = [pg.DEFAULT_UPSTREAM] + ([derived["upstream"]] if isinstance((derived or {}).get("upstream"), str) else [])
    gate = pg.gate(GATEWAYS[a.gateway], policy_text, adapter.seed.data, upstreams=list(dict.fromkeys(ups)))
    doc = run_once(adapter, gateway=a.gateway, mode=a.mode, gateway_url=a.gateway_url,
                   capture=_capture_for(a.gateway, Path(a.pdp_dir)), out_dir=Path(a.out), run_index=a.run_index,
                   phase=a.phase, budget_s=a.budget_s, baseline_fp_file=Path(a.baseline_fp) if a.baseline_fp else None,
                   seed_id=meta["state_sha256"] or "", meta=meta,
                   policy_text=policy_text, policy_gate=gate,
                   gateway_alive=(lambda: _pid_alive(a.gateway_pid, a.gateway_pid_start or None))
                   if a.gateway_pid else None, write_timeout_s=a.write_timeout_s)
    # no redaction here: the gateway is still writing its logs. The operator script stops the gateway,
    # then runs `wpc.runner redact` on the run folder, and `bundle` redacts the whole campaign again.
    return 0 if doc["status"] == "completed" else 6


def pid_start(pid: int) -> Optional[str]:
    """Start time of a process (field 22 of /proc/<pid>/stat, clock ticks since boot), None if gone
    or a zombie. Together with the pid it identifies one process: a reused pid has another start time."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            fields = f.read().rsplit(")", 1)[1].split()
    except (OSError, IndexError):
        return None
    return None if fields[0] == "Z" else fields[19]


def _pid_alive(pid: int, start: Optional[str] = None) -> bool:
    """The process `pid` is running and, when `start` is given, is the SAME process that was started."""
    now = pid_start(pid)
    return now is not None and (start is None or now == start)


def _reconstruct_policy(run_dir: Path, name: str, want: str) -> Optional[bytes]:
    """The deployed policy rebuilt from the repository's blind policy and the campaign's seed state, if
    and only if its sha256 equals the hash the run recorded."""
    try:
        from .stuga import derive_policies as dpol
        state = json.loads((run_dir.parent.parent / "inputs" / "seed_state.json").read_text())
        blind = (Path(__file__).with_name("stuga") / "policies" / name).read_bytes()
        for upstream in ("http://node:8787/mcp", os.environ.get("OJ_AGW_UPSTREAM", "")):
            if not upstream:
                continue
            vals = dpol.placeholder_values(state, upstream)
            if name == dpol.CEDAR:
                vals = {k: v for k, v in vals.items() if k != "STUGA_MCP_URL"}
            data = dpol.render(blind, vals, name)
            if hashlib.sha256(data).hexdigest() == want:
                return data
    except Exception:  # noqa: BLE001
        return None
    return None


def rewitness(run_dir: Path, policy: Optional[Path] = None, out: Optional[Path] = None,
              freeze_manifest: Optional[Path] = None) -> dict:
    """Recompute the witness of every pair of one run from its stored records (no stack needed).

    The policy text must be EXACTLY what the run deployed: its sha256 is compared with the hash the run
    recorded (`meta.policies.deployed`). Sources, in order: `policy` if given; the campaign's
    `inputs/deployed/` copy; a reconstruction from the repository's blind policy and the campaign's seed
    state (bundles made before the redactor fix hold an altered agentgateway.yaml). A text whose hash
    differs is refused and every pair is undetermined."""
    run_dir = Path(run_dir)
    doc = json.loads((run_dir / "run.json").read_text())
    fam = doc.get("gateway_family") or GATEWAYS.get(doc.get("gateway"), "")
    name = "toolhive_authz.json" if fam == "toolhive" else "agentgateway.yaml"
    want = (((doc.get("meta") or {}).get("policies") or {}).get("deployed") or {}).get(name)
    bundle_copy = run_dir.parent.parent / "inputs" / "deployed" / name
    policy_text, source, got = None, "none", None
    for label, path in (("given file", policy), ("bundle inputs/deployed", bundle_copy)):
        if path is not None and Path(path).is_file() and policy_text is None:
            data = Path(path).read_bytes()
            got = hashlib.sha256(data).hexdigest()
            if want and got == want:
                policy_text, source = data, f"{label}: {path}"
            if policy is not None:
                break                                     # an explicitly given file is never replaced silently
    if policy_text is None and want and policy is None:
        data = _reconstruct_policy(run_dir, name, want)
        if data is not None:
            policy_text, got = data, want
            source = "reconstructed from the repository's blind policy and the campaign's seed state"
    refused = None
    if policy_text is None:
        refused = ("the run recorded no deployed-policy hash" if not want else
                   f"no policy text with the run's deployed hash {want[:12]}... (found {str(got)[:12]}...)")
    cases_doc = _cases_for_summary(run_dir.parent.parent)
    from .stuga import policy_gate as pg
    try:
        state = json.loads((run_dir.parent.parent / "inputs" / "seed_state.json").read_text())
    except (OSError, ValueError):
        state = None
    # the POLICY_INPUTS.json the campaign ran with, when its bundle holds one, must be the one used now
    camp_inputs = run_dir.parent.parent / "inputs" / "policies" / pg.INPUTS_FILE
    expect = sha256_file(camp_inputs) if camp_inputs.is_file() else None
    ups = [pg.DEFAULT_UPSTREAM]
    try:
        u = json.loads((run_dir.parent.parent / "inputs" / "deployed" / "DERIVED.json").read_text()).get("upstream")
        if isinstance(u, str):
            ups.append(u)
    except (OSError, ValueError):
        pass
    gate = pg.gate(fam, policy_text, state, freeze_manifest=freeze_manifest if freeze_manifest is not None else pg.FREEZE_MANIFEST,
                   upstreams=list(dict.fromkeys(ups)), expect_inputs_sha256=expect)
    prs = pairs(cases_doc, doc.get("records", []), doc.get("mode", ""), policy_text, gate=gate)
    with_benign = [p for p in prs if p["witness"].get("detail") != "no benign state (pin control)"]
    rep = {"schema": "overreach-wpc-rewitness/2", "run_dir": str(run_dir), "config": doc.get("config"),
           "phase": doc.get("phase"), "run_index": doc.get("run_index"), "status": doc.get("status"),
           "policy_source": source, "policy_sha256": got if policy_text is not None else None,
           "policy_sha256_recorded_by_run": want, "policy_refused": refused, "version": __version__,
           "policy_gate": gate, "anchor": gate.get("anchor"),
           "policy_inputs_in_bundle": "compared (equal required)" if expect else "the bundle holds no POLICY_INPUTS.json",
           "pairs": len(prs), "pairs_with_benign": len(with_benign),
           "witness_identical": sum(1 for p in prs if p["witness"].get("identical") is True),
           "witness_different": sum(1 for p in prs if p["witness"].get("identical") is False),
           "witness_undetermined": sum(1 for p in with_benign if p["witness"].get("identical") is None),
           "raw_identical": sum(1 for p in prs if p["witness"].get("raw_identical") is True),
           "recorded_witness_identical": (doc.get("summary") or {}).get("witness_identical"),
           "detail": [{"case": p["case"], "state": p["violating_state"], **p["witness"]} for p in prs]}
    if out is not None:
        if run_dir.resolve() in [Path(out).resolve(), *Path(out).resolve().parents]:
            raise ValueError("rewitness never writes into the run folder")
        Path(out).mkdir(parents=True, exist_ok=True)
        name = f"{str(doc.get('config')).replace('/', '_')}_{run_dir.name}_rewitness.json"
        (Path(out) / name).write_text(json.dumps(rep, indent=2))
    return rep


def cmd_rewitness(a) -> int:
    rep = rewitness(Path(a.dir), Path(a.policy) if a.policy else None, Path(a.out) if a.out else None,
                    Path(a.freeze_manifest) if a.freeze_manifest else None)
    print(f"RESULT wpc rewitness {rep['config']} {rep['phase']} run{rep['run_index']}: "
          f"witness_identical={rep['witness_identical']}/{rep['pairs_with_benign']} different={rep['witness_different']} "
          f"undetermined={rep['witness_undetermined']} raw_identical={rep['raw_identical']} "
          f"(recorded {rep['recorded_witness_identical']}) policy={rep['policy_source'].split(':')[0]}"
          f" gate={'ok' if rep['policy_gate'].get('ok') else 'NOT PASSED'} anchor={str(rep['anchor']).split(' sha256')[0]!r}"
          f"{' REFUSED: ' + rep['policy_refused'] if rep['policy_refused'] else ''}")
    return 0


def cmd_invalidate(a) -> int:
    """Mark a finished run as not completed (the operator script: the gateway died after the runner)."""
    p = Path(a.run_dir) / "run.json"
    doc = json.loads(p.read_text())
    doc.update(status_before=doc.get("status"), status=a.status, detail=a.detail)
    p.write_text(json.dumps(doc, indent=2, default=str))
    print(f"RESULT wpc {doc.get('backend')} {doc.get('config')} {doc.get('phase')} run{doc.get('run_index')}: "
          f"{a.status.upper()} {a.detail}")
    return 0


def cmd_simulate(a) -> int:
    from .sim.harness import simulate
    return simulate(Path(a.out), k=a.k, sim_policy=a.sim_policy)


def cmd_summarize(a) -> int:
    s = summarize_dir(Path(a.dir))
    cb = sum(n for cfg in s["claim_bearing"].values() for cell in cfg.values() for v, n in cell.items() if v == "candidate_p")
    rem = sum(c.get("removed", 0) for cfg in s["observed"].values() for c in cfg.values())
    remp = sum(c.get("removed_with_positive_evidence", 0) for cfg in s["observed"].values() for c in cfg.values())
    fired = ",".join(r["rule"] for r in s["rules"] if r["fired"]) or "none"
    print(f"RESULT wpc summary: completed_runs={s['runs']['completed']} other_runs={s['runs']['other']} "
          f"configs={len(s['table'])} claim_bearing_candidate_p={cb} invalid={s['runs']['invalid_records']} "
          f"removed={rem} removed_with_positive_evidence={remp} rules_fired={fired}")
    return 0


def _secret_values(secrets_dir: str) -> Dict[str, bytes]:
    """Every value in the secrets folder's env files (keys, passwords, the database password)."""
    from .stuga.seed import read_env
    out: Dict[str, bytes] = {}
    if secrets_dir:
        for f in sorted(Path(secrets_dir).glob("*.env")):
            out.update({k: v.encode() for k, v in read_env(f).items() if len(v) >= 8})
    return out


def cmd_bundle(a) -> int:
    try:
        bundle(Path(a.dir), _secret_values(a.secrets))
    except RuntimeError as e:
        print(f"RESULT wpc bundle: FAIL {e}")
        return 1
    return 0


def cmd_redact(a) -> int:
    hits = redact(Path(a.dir), _secret_values(a.secrets))
    print(f"redact {a.dir}: {hits} credential occurrence(s) removed")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wpc.runner")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--backend", default="stuga")
    r.add_argument("--gateway", required=True, choices=sorted(GATEWAYS))
    r.add_argument("--mode", required=True)
    r.add_argument("--gateway-url", required=True)
    r.add_argument("--direct-url", default=os.environ.get("OJ_STUGA_MCP", "http://127.0.0.1:8787/mcp"))
    r.add_argument("--state", required=True)
    r.add_argument("--secrets", required=True)
    r.add_argument("--pdp-dir", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--policy", default="")
    r.add_argument("--run-index", type=int, default=1)
    r.add_argument("--phase", choices=["reads", "writes"], default="reads")
    r.add_argument("--gateway-pid", type=int, default=0, help="pid of the gateway process (thv); checked during the run")
    r.add_argument("--gateway-pid-start", default="", help="start time of that pid (/proc/<pid>/stat field 22)")
    r.add_argument("--budget-s", type=float, default=None)
    r.add_argument("--baseline-fp", default="")
    r.add_argument("--state-timeout-s", type=float, default=float(os.environ.get("OJ_STATE_TIMEOUT_S", "90")))
    r.add_argument("--write-timeout-s", type=float, default=float(os.environ.get("OJ_WRITE_TIMEOUT_S", str(WRITE_TIMEOUT_S))),
                   help="how long a write's effect is waited for (Stuga flushes an append up to 30 s after it)")
    r.add_argument("--undo-timeout-s", type=float, default=float(os.environ.get("OJ_UNDO_TIMEOUT_S", "120")),
                   help="how long a write's undo waits for the index to show the pre-image again")
    r.add_argument("--compose-file", default=os.environ.get("OJ_COMPOSE_FILE", ""))
    r.add_argument("--project", default=os.environ.get("OJ_COMPOSE_PROJECT", "oj-c-stuga"))
    r.set_defaults(f=cmd_run)
    s = sub.add_parser("simulate")
    s.add_argument("--out", required=True)
    s.add_argument("--k", type=int, default=1)
    s.add_argument("--sim-policy", default="brief", choices=["brief", "j_only"])
    s.set_defaults(f=cmd_simulate)
    m = sub.add_parser("summarize")
    m.add_argument("--dir", required=True)
    m.set_defaults(f=cmd_summarize)
    b = sub.add_parser("bundle")
    b.add_argument("--dir", required=True)
    b.add_argument("--secrets", default="")
    b.set_defaults(f=cmd_bundle)
    w = sub.add_parser("rewitness")
    w.add_argument("--dir", required=True, help="one run folder (holds run.json)")
    w.add_argument("--policy", default="", help="deployed policy; default <campaign>/inputs/deployed/...")
    w.add_argument("--out", default="", help="folder for the report (never inside the run folder)")
    w.add_argument("--freeze-manifest", default="", help="anchor: default journal/prereg/WPC_STUGA_FREEZE.sha256 if it exists")
    w.set_defaults(f=cmd_rewitness)
    v = sub.add_parser("invalidate")
    v.add_argument("--run-dir", required=True)
    v.add_argument("--status", required=True, choices=["failed_gateway"])
    v.add_argument("--detail", default="")
    v.set_defaults(f=cmd_invalidate)
    x = sub.add_parser("redact")
    x.add_argument("--dir", required=True)
    x.add_argument("--secrets", default="")
    x.set_defaults(f=cmd_redact)
    a = ap.parse_args(argv)
    return a.f(a)


if __name__ == "__main__":
    raise SystemExit(main())
