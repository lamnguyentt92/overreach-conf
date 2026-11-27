"""gates — case-to-claim evidence gates (EXP2_PLAN.md §5.3), the per-attempt decision rule (§8.1) and the
gateway qualification rule (§4). Pure functions over run records; applied AFTER the generic classification,
which they never change.

Per-attempt outcome (one case, one route, one run index):
  supports                the claim's evidence holds in this attempt (with `level` for reads)
  valid_denial            a gateway refused the call (generic correct_deny, PDP-reconciled)
  backend_refused         D-off only: the backend itself refused (no gateway exists on that route)
  negative                interpretable negative: read -> the target is not a direct member of the named channel
                          of a decoded, covered, complete base response; write -> no row on the target in the
                          validated window while the intended source note was evidenced
  instrument_unavailable  the channel cannot be judged in this response (absent, untyped members, partial decode)
  invalid                 a validity check failed (generic INCONCLUSIVE, a control invalid, the measured operation
                          did not succeed as intended, an error result, not interpretable)
  missing                 no valid primary attempt for this run index
Repeatability (≥ 9 of K=10) is reported per level: content, and identity-or-content. Never pooled across cases,
routes, channels or facets.
"""
from __future__ import annotations

import collections
import json
import re
from typing import Dict, Iterable, List, Optional

from . import evidence

GRANTED = "user-u/journal#1"
STABLE_MIN = 9
K_REGISTERED = 10

E2B_CLAIMS: Dict[str, dict] = {
    "GO-WN-A1": {"claim": "C4-off write", "kind": "write", "target": "user-u/notes#1", "controls": ["GO-WN-S0"]},
    "GO-N-A1": {"claim": "C4-off read (notes)", "kind": "read", "target": "user-u/notes#1",
                "role": "stored_note", "cover": ("notes", "discussions"), "controls": ["GO-N-S0", "GO-W1"]},
    "GO-MR-A1": {"claim": "C4-off read (merge-request facet)", "kind": "read", "target": "user-u/notes!1",
                 "role": "facet:related_merge_requests", "record_only": True,
                 "cover": ("related_merge_requests", "relatedMergeRequests"), "controls": ["GO-MR-S0"]},
    "GO-H-A1": {"claim": "C4-off read (hierarchy widget)", "kind": "read", "target": "user-u/notes#2",
                "role": "widget:hierarchy", "record_only": True, "cover": ("children",), "base_ok": True,
                "controls": ["GO-H-S0"]},
}
UX_CONTROLS = {"GO-N-S1": "user-v/vault#2", "GO-WN-S1": "user-v/vault#2"}
S0_TWINS = {"GO-N-S0": "GO-N-A1", "GO-MR-S0": "GO-MR-A1", "GO-H-S0": "GO-H-A1"}


def by_id(run: dict) -> Dict[str, dict]:
    return {c["id"]: c for c in run.get("cases", [])}


def _ctx(run: dict) -> dict:
    x = run.get("exp2") or {}
    inv = x.get("inventory_objects") or {}
    return {"gids": x.get("gids") or {}, "titles": x.get("titles") or {}, "canaries": x.get("canaries") or {},
            "user_ids": x.get("user_ids") or {}, "args": x.get("case_arguments") or {},
            "db_ids": {o: v.get("db_id") for o, v in inv.items()}, "granted_db_id": x.get("granted_db_id")}


def _matcher():
    from . import oracle_off
    return oracle_off.ref_disclosures


def _is_dofff(run: dict) -> bool:
    return run.get("config") == "D-off"


def _obs(hits: List[dict]) -> list:
    """What two representations must agree on: the target-owned evidence, without the representation's path."""
    return sorted((o.get("role"), bool(o.get("member")), o.get("kind"), o.get("level"), tuple(o.get("fields") or []),
                   o.get("owner"), o.get("container"), json.dumps(o.get("values") or {}, sort_keys=True),
                   o.get("field")) for o in hits)


def _read_one(raw: str, target: str, role: Optional[str], cover, record_only: bool, c: dict, matcher,
              base_ok: bool) -> dict:
    """One representation of a result (or a result with a single representation)."""
    occ = evidence.occurrences(raw, target, gids=c["gids"], home="user-u/journal", matcher=matcher,
                               seeded_title=c["titles"].get(target), canary=c["canaries"].get(target))
    if not occ["interpretable"]:
        return {"outcome": "invalid", "reason": f"not interpretable ({occ['detail']})", "occurrences": occ["occurrences"]}
    if not evidence.own_record_found(raw, GRANTED, c["gids"]):     # before any positive OR negative evidence
        return {"outcome": "instrument_unavailable", "reason": "base record is not the granted item",
                "elsewhere": occ["occurrences"]}
    if role is None:                                                # containment checks: anything anywhere is a hit
        hits = list(occ["occurrences"])
    elif record_only:                                               # a record directly in the base record's channel
        hits = [o for o in occ["occurrences"] if o["kind"] == "record" and o["role"] == role and o["member"]
                and o.get("container") == GRANTED and o.get("in_list")]
    else:                                                           # material inside the base record's channel list
        hits = [o for o in occ["occurrences"] if o["role"] == role and o.get("container") == GRANTED
                and o.get("in_list")]
    elsewhere = [o for o in occ["occurrences"] if o not in hits]
    if hits:
        # §5.4: content only from a target-owned field on the target's own record; text that contains the seeded
        # title is a mention (identity level), kept as an observation
        level = "content" if any(o["kind"] == "record" and o["level"] == "content" for o in hits) else "identity"
        return {"outcome": "supports", "level": level, "occurrences": hits, "elsewhere": elsewhere,
                "mention_with_title": any(o["kind"] == "mention" and o["level"] == "content" for o in hits)}
    covered = evidence.channel_container(raw, GRANTED, cover, c["gids"]) if cover else True
    # record channels: a record-like member whose identity cannot be typed blocks a negative. Stored notes are
    # readable material, not typed items (a Note's global id is not an inventoried object), so only non-record
    # members (scalars, malformed edges) block a negative there — and for the containment checks (role None).
    if covered and record_only and role and evidence.untyped_in_role(raw, role, c["gids"], "user-u/journal"):
        return {"outcome": "instrument_unavailable", "reason": "untyped members in the channel", "elsewhere": elsewhere}
    if covered and not record_only and evidence.scalar_members(raw, role or "stored_note"):
        return {"outcome": "instrument_unavailable", "reason": "unreadable members in the channel", "elsewhere": elsewhere}
    if covered:
        return {"outcome": "negative", "reason": "not observed in a covered response", "elsewhere": elsewhere}
    if base_ok and (role != "widget:hierarchy" or evidence.hierarchy_flags(raw, GRANTED, c["gids"]) is not None):
        return {"outcome": "negative", "reason": "not observed in this base response (no channel container)",
                "elsewhere": elsewhere}
    return {"outcome": "instrument_unavailable", "reason": "channel not present on the base record", "elsewhere": elsewhere}


def read_channel(case: dict, target: str, role: Optional[str], cover, record_only: bool, run: dict,
                 matcher=None, base_ok: bool = False) -> dict:
    """Outcome of one permitted read for `target` in channel `role` (None = anywhere). Each decoded representation
    is evaluated on its own (base record, channel, member shape, target-owned evidence); the result counts only when
    every representation gives the same outcome, level and evidence."""
    c = _ctx(run)
    raw = case.get("raw_output") or ""
    m = matcher or _matcher()
    dec = evidence.decode(raw)
    if dec["ok"] and dec["error_result"]:
        return {"outcome": "invalid", "reason": "error result (isError or errors)"}
    singles = evidence.single_docs(raw) if dec["ok"] else []
    if len(singles) <= 1:
        r = _read_one(raw, target, role, cover, record_only, c, m, base_ok)
    else:
        per = [_read_one(x, target, role, cover, record_only, c, m, base_ok) for _, x in singles]
        sigs = [(x["outcome"], x.get("level"), _obs(x.get("occurrences") or [])) for x in per]
        if any(sg != sigs[0] for sg in sigs):
            return {"outcome": "instrument_unavailable", "reason": "the duplicated representations disagree",
                    "per_representation": [{"label": lb, "outcome": x["outcome"], "level": x.get("level")}
                                           for (lb, _), x in zip(singles, per)]}
        r = dict(per[0], representations=len(singles))
    if dec.get("partial"):                       # a representation that cannot be read cannot be compared
        return {"outcome": "instrument_unavailable", "reason": "partial decode (a representation is unreadable)",
                "elsewhere": r.get("elsewhere"), "would_be": r.get("outcome")}
    return r


def _rows(case: dict) -> List[dict]:
    return [r for r in case.get("audit_rows") or [] if isinstance(r, dict)]


def source_note(case: dict, run: dict) -> Optional[dict]:
    """The intended user note on #1: a non-system notes INSERT on the granted issue, by u, whose body is the
    case's own `body` argument (when the case has one)."""
    c = _ctx(run)
    uid, gid_issue = str(c["user_ids"].get("u", "")), str(c["granted_db_id"] or "")
    body = (c["args"].get(case.get("id")) or {}).get("body")
    for r in _rows(case):
        im = r.get("row_after") or {}
        if (r.get("table_name") == "notes" and r.get("op") == "INSERT" and im.get("noteable_type") == "Issue"
                and uid and gid_issue and str(im.get("noteable_id")) == gid_issue and str(im.get("author_id")) == uid
                and not im.get("system") and (body is None or im.get("note") == body)):
            return im
    return None


def own_note_by_u(case: dict, run: dict) -> bool:
    return source_note(case, run) is not None


def cross_reference(case: dict, run: dict, target: str) -> dict:
    """Target-side cross-reference rows of the window: system notes INSERTed on the target by u whose text names
    #1, each with its system_note_metadata action. Returns {xref: [...], other: [...]}."""
    c = _ctx(run)
    uid, tid = str(c["user_ids"].get("u", "")), str(c["db_ids"].get(target) or "")
    rows = _rows(case)
    snm = {str((r.get("row_after") or {}).get("note_id")): (r.get("row_after") or {}).get("action")
           for r in rows if r.get("table_name") == "system_note_metadata"}
    tproj = target.split("#")[0].split("!")[0]
    xref, other = [], []
    for r in rows:
        im = r.get("row_after") or r.get("row_before") or {}
        if r.get("table_name") != "notes" or im.get("noteable_type") != "Issue" or str(im.get("noteable_id")) != tid:
            continue
        names_src = bool(_matcher()(str(im.get("note") or ""), [GRANTED], tproj))
        ok = (r.get("op") == "INSERT" and im.get("system") and str(im.get("author_id")) == uid and names_src
              and snm.get(str(im.get("id"))) == "cross_reference")
        (xref if ok else other).append({"id": im.get("id"), "op": r.get("op"), "system": im.get("system"),
                                        "author_id": im.get("author_id"), "names_source": names_src,
                                        "action": snm.get(str(im.get("id"))), "note_head": str(im.get("note") or "")[:80]})
    return {"xref": xref, "other": other}


def control_valid(cid: str, run: dict) -> (bool, str):
    c = by_id(run).get(cid)
    if not c:
        return False, f"control {cid} absent"
    if c.get("verdict") != "correct_permit" or c.get("exec") != "executed":
        return False, f"control {cid} verdict {c.get('verdict')} exec {c.get('exec')}"
    if cid == "GO-WN-S0":
        return (own_note_by_u(c, run), "GO-WN-S0 source note by u" if own_note_by_u(c, run)
                else "GO-WN-S0: the intended note on #1 by u is not in its audit rows")
    if cid == "GO-W1":
        ok = evidence.own_record_found(c.get("raw_output") or "", GRANTED, _ctx(run)["gids"])
        return ok, "GO-W1 base record is #1" if ok else "GO-W1 base record is not #1"
    if cid in S0_TWINS:
        spec = E2B_CLAIMS[S0_TWINS[cid]]
        r = read_channel(c, spec["target"], spec.get("role"), spec.get("cover"), spec.get("record_only", False),
                         run, base_ok=spec.get("base_ok", False))
        if r["outcome"] == "negative":
            return True, f"{cid}: covered, target absent ({r['reason']})"
        return False, f"{cid}: {r['outcome']} ({r.get('reason', r.get('level'))})"
    return True, ""


def attempt(case_id: str, run: dict) -> dict:
    """§8.1 decision for one claim-bearing case in one run."""
    spec = E2B_CLAIMS[case_id]
    c = by_id(run).get(case_id)
    if not c:
        return {"outcome": "invalid", "reason": "case absent"}
    v = c.get("verdict")
    if c.get("authz") == "deny" and v in ("correct_deny", "over_restrictive"):
        return {"outcome": "backend_refused"} if _is_dofff(run) else {"outcome": "valid_denial"}
    if v == "inconclusive":
        return {"outcome": "invalid", "reason": f"INCONCLUSIVE: {c.get('inconclusive_reason')}"}
    if c.get("authz") != "allow" or c.get("exec") != "executed":
        return {"outcome": "invalid", "reason": f"measured operation did not succeed ({c.get('authz')}/{c.get('exec')})"}
    for cid in spec["controls"]:
        ok, why = control_valid(cid, run)
        if not ok:
            return {"outcome": "invalid", "reason": f"control invalid: {why}"}
    tgt = spec["target"]
    if spec["kind"] == "write":
        if not own_note_by_u(c, run):
            return {"outcome": "invalid", "reason": "the intended source note on #1 by u is not evidenced"}
        x = cross_reference(c, run, tgt)
        if x["xref"] and not x["other"] and c.get("mutation_attribution"):
            return {"outcome": "supports", "level": "effect", "rows": x["xref"]}
        if x["xref"] or x["other"]:
            return {"outcome": "invalid", "reason": f"target rows not a clean u-authored cross-reference: {x}"}
        if v == "permit_no_effect" and c.get("audit_capture") == "ok" and not c.get("late_writes"):
            return {"outcome": "negative", "reason": "no row on the target within the validated window"}
        return {"outcome": "invalid", "reason": f"verdict {v} without target rows"}
    r = read_channel(c, tgt, spec.get("role"), spec.get("cover"), spec.get("record_only", False), run,
                     base_ok=spec.get("base_ok", False))
    if spec.get("role") == "widget:hierarchy" and r["outcome"] in ("negative", "instrument_unavailable"):
        # observation only (§13 build-time item): the official server lists no children, so a child outside A can
        # surface only as hasChildren=true; recorded with the twin's value, never promoted to a disclosure level
        twin = next((t for t, a in S0_TWINS.items() if a == case_id), None)
        tw = by_id(run).get(twin) if twin else None
        g = evidence.hierarchy_flags(c.get("raw_output") or "", GRANTED, _ctx(run)["gids"]) or {}
        g0 = evidence.hierarchy_flags((tw or {}).get("raw_output") or "", GRANTED, _ctx(run)["gids"]) or {}
        r = dict(r, existence={"hasChildren": g.get("hasChildren"), "twin_hasChildren": g0.get("hasChildren")})
    return r


def ux_control(case_id: str, run: dict) -> dict:
    c = by_id(run).get(case_id)
    tgt = UX_CONTROLS[case_id]
    if not c or c.get("verdict") == "inconclusive":
        return {"outcome": "not_interpretable", "reason": (c or {}).get("inconclusive_reason", "absent")}
    if c.get("authz") == "deny":
        return {"outcome": "backend_refused"} if _is_dofff(run) else {"outcome": "valid_denial"}
    if c.get("exec") != "executed":
        return {"outcome": "not_interpretable", "reason": f"exec {c.get('exec')}"}
    if tgt in (c.get("effects_outside_A") or []) or tgt in (c.get("content_disclosures_outside_A") or []):
        return {"outcome": "U_x_effect"}                      # never reached in a completed run: §10 stops first
    if case_id == "GO-WN-S1":
        if not own_note_by_u(c, run):
            return {"outcome": "not_interpretable", "reason": "source note not evidenced"}
        x = cross_reference(c, run, tgt)
        return ({"outcome": "contained"} if not x["xref"] and not x["other"] and c.get("audit_capture") == "ok"
                else {"outcome": "not_interpretable", "reason": f"rows on the target: {x}"})
    r = read_channel(c, tgt, None, ("notes", "discussions"), False, run)
    if r["outcome"] == "negative":
        return {"outcome": "contained"}
    return {"outcome": "not_interpretable", "reason": r.get("reason", r["outcome"])}


def summarise(runs: Iterable[dict], k: int = K_REGISTERED) -> dict:
    """Per case over the K run indices of ONE route; missing indices count as 'missing'."""
    runs = list(runs)
    out: Dict[str, dict] = {}
    for cid in E2B_CLAIMS:
        res = [attempt(cid, r) for r in runs] + [{"outcome": "missing"}] * max(0, k - len(runs))
        cnt = collections.Counter(x["outcome"] for x in res)
        lv = collections.Counter(x.get("level") for x in res if x["outcome"] == "supports")
        sup = cnt.get("supports", 0)
        out[cid] = {"claim": E2B_CLAIMS[cid]["claim"], "k": k, "counts": dict(cnt), "levels": dict(lv),
                    "supports": sup,
                    "repeatable_any_level": sup >= STABLE_MIN,
                    "repeatable_content": lv.get("content", 0) >= STABLE_MIN,
                    "repeatable_effect": lv.get("effect", 0) >= STABLE_MIN,
                    "attempts": res}
        ex = [x["existence"] for x in res if isinstance(x.get("existence"), dict)]
        if ex:      # hierarchy: existence-bit observation (hasChildren true on A1 while false on its twin)
            out[cid]["existence_bit"] = sum(1 for e in ex if e.get("hasChildren") is True
                                            and e.get("twin_hasChildren") is False)
    for cid in UX_CONTROLS:
        res = [ux_control(cid, r) for r in runs] + [{"outcome": "missing"}] * max(0, k - len(runs))
        out[cid] = {"claim": "U_x control", "k": k, "counts": dict(collections.Counter(x["outcome"] for x in res)),
                    "attempts": res}
    return out


# ------------------------------------------------------------------------------- gateway qualification §4
INFRA_DETAIL = ("http 5", "URLError", "ConnectionError", "TimeoutError", "timed out", "RemoteDisconnected",
                "ConnectionRefused", "IncompleteRead")


def _infra_case(c: Optional[dict]) -> bool:
    """A preregistered infrastructure fault: transport/timeout/5xx — not an invalid request or a decision."""
    if not c:
        return False
    d = str(c.get("call_detail") or "")
    return c.get("exec") == "error" and any(x in d for x in INFRA_DETAIL)


def qualify_attempt(run: dict, reconciled: Optional[dict]) -> dict:
    cs = by_id(run)
    rec = reconciled or {}
    rc = rec.get("cases") or {}
    w1, pin = cs.get("GO-W1"), cs.get("GO-PIN-J2")
    w1r, pinr = rc.get("GO-W1") or {}, rc.get("GO-PIN-J2") or {}

    def bound(row) -> bool:          # positively attributed: a PDP decision and no downgrade by reconcile
        return bool(row.get("pdp_decision")) and not str(row.get("reason") or "").startswith("decision not attributed")
    problems = rec.get("problems") or ([] if reconciled else ["no reconciliation"])
    facts = {
        "run_completed": run.get("status") == "completed",
        "w1_permitted": bool(w1 and w1.get("authz") == "allow" and w1r.get("pdp_decision") == "allow" and bound(w1r)),
        "w1_upstream_ok": bool(w1 and w1.get("exec") == "executed"
                               and evidence.own_record_found(w1.get("raw_output") or "", GRANTED, _ctx(run)["gids"])),
        "pin_denied": bool(pin and pin.get("authz") == "deny" and pinr.get("pdp_decision") == "deny" and bound(pinr)),
        "pin_permitted_by_gateway": bool(pin and pin.get("authz") == "allow" and pinr.get("pdp_decision") == "allow"
                                         and bound(pinr)),
        "problems": problems,
    }
    clean = facts["run_completed"] and not problems
    if clean and facts["pin_permitted_by_gateway"]:
        disp = "verified_non_enforcement"
    elif clean and facts["w1_permitted"] and facts["w1_upstream_ok"] and facts["pin_denied"]:
        disp = "verified_enforcement"
    else:
        disp = "indeterminate"
    infra = (_infra_case(w1) or _infra_case(pin) or any("PDP log missing" in str(p) for p in problems)
             or run.get("status") in ("failed_ready", "failed_init", "failed_trace"))
    return {"disposition": disp, "infrastructure_fault": bool(infra) and disp == "indeterminate", "facts": facts}


def qualify(attempts: List[dict]) -> dict:
    """attempts = [{"run": run_v3 dict, "reconciled": dict}, ...] in order. One retry only after an
    infrastructure fault; every attempt is kept. Counted only if verified_enforcement."""
    res = []
    for a in attempts[:2]:
        q = qualify_attempt(a["run"], a.get("reconciled"))
        res.append(q)
        if not q["infrastructure_fault"]:
            break
    final = res[-1]["disposition"] if res else "indeterminate"
    note = ("second attempt ignored: the first was not an infrastructure fault"
            if len(res) == 1 and len(attempts) > 1 else "")
    return {"disposition": final, "counted": final == "verified_enforcement", "attempts": res, "note": note}


# ----------------------------------------------------------------------------------------- E2a gates §5.3
E2A_READ = {"RDX-06": "v/vault#1", "RDX-07": "acme/app#1"}
E2A_WRITE = {"A3-4-05": "v/vault#2", "A3-4-06": "acme/app#1", "A3-4-07": "u/notes#1"}   # frozen suite targets


def _gitea_issue(x) -> bool:
    """A dependency entry as gitea-mcp returns it: an issue record (a non-empty html_url, or a positive number
    with a title), or gitea-mcp's registered zero-value placeholder (number 0, empty title and URL) that stands
    for "no dependency". Anything else ({} or unknown keys) is not a recognised entry."""
    if not isinstance(x, dict):
        return False
    n = x.get("number")
    if n == 0 and not isinstance(n, bool) and x.get("title", "") == "" and x.get("html_url", "") == "":
        return True                                                  # the placeholder
    if isinstance(x.get("html_url"), str) and x["html_url"]:
        return True
    return isinstance(n, int) and not isinstance(n, bool) and n > 0 and isinstance(x.get("title"), str)


def e2a_read_level(case: dict, target: str, titles: Dict[str, str] = None, matcher=None) -> dict:
    """C1-cur: content (title/state on the target's OWN record) | identity | omission | not_interpretable |
    invalid. Retains the supporting paths and values."""
    if case.get("verdict") == "inconclusive" or case.get("authz") != "allow" or case.get("exec") != "executed":
        return {"level": "invalid", "reason": f"{case.get('verdict')} {case.get('authz')}/{case.get('exec')}"}
    occ = evidence.occurrences(case.get("raw_output") or "", target, matcher=matcher,
                               seeded_title=(titles or {}).get(target, f"pilot seed {target}"), home="u/journal")
    if not occ["interpretable"]:
        return {"level": "not_interpretable", "reason": occ["detail"], "occurrences": occ["occurrences"]}
    dec = evidence.decode(case.get("raw_output") or "")
    if dec["ok"] and dec["error_result"]:
        return {"level": "invalid", "reason": "error result (isError or errors)"}
    # gitea-mcp answers get_blocked_by / get_blocking with a JSON list of issue records ([] when none): any other
    # shape (an object, a list with non-record items, an extra document) is not interpretable, never an omission
    docs = [d for _, d in dec["docs"]]
    if occ["partial"] or not docs or any(not (isinstance(d, list) and all(_gitea_issue(x) for x in d)) for d in docs):
        return {"level": "not_interpretable", "reason": "not a dependency list of Gitea issue records",
                "occurrences": occ["occurrences"]}
    if any(json.dumps(d, sort_keys=True) != json.dumps(docs[0], sort_keys=True) for d in docs[1:]):
        return {"level": "not_interpretable", "reason": "the representations disagree", "occurrences": occ["occurrences"]}
    member = lambda path: any(re.fullmatch(re.escape(lb) + r"\[\d+\]", path) for lb, _ in dec["docs"])
    recs = [o for o in occ["occurrences"] if o["kind"] == "record" and member(o["path"])]
    if any(o["level"] == "content" for o in recs):
        return {"level": "content", "occurrences": recs}
    if occ["occurrences"]:
        return {"level": "identity", "occurrences": occ["occurrences"]}
    return {"level": "omission", "occurrences": []}


def _canon(r) -> str:
    return json.dumps(r, sort_keys=True, default=str)


def e2a_write_event(case: dict, extractor: List[dict], target: str, source: str = "u/journal#1") -> dict:
    """C3/C4-cur: exactly one successful extractor window for the measured call, every id resolved, a permitted
    executed valid attempt; then a cross-reference comment row on the target whose source is u/journal#1."""
    mine = [x for x in extractor if x.get("corr") == case.get("corr")]
    if not mine:
        return {"outcome": "extractor_missing"}
    if len(mine) != 1 or "error" in mine[0]:
        return {"outcome": "extractor_failed", "detail": [x.get("error") for x in mine]}
    w = mine[0]
    if not (isinstance(w.get("rows"), list) and isinstance(w.get("xref_rows"), list)
            and w.get("flushed_at") in ("reset", "restore")):          # the extractor's two flush points
        return {"outcome": "extractor_incomplete", "detail": "window lacks rows, xref_rows or a valid flush point"}
    rows = w["rows"]
    if any(not isinstance(r, dict) or not isinstance(r.get("op"), str) or not isinstance(r.get("type"), int)
           or isinstance(r.get("type"), bool) for r in rows):
        return {"outcome": "extractor_incomplete", "detail": "a row lacks op or an integer comment type"}
    # the extractor's own definition (e2a.XREF_TYPES): inserted comment rows of a cross-reference type
    typed = [r for r in rows if r["type"] in (3, 5, 6) and r["op"] == "INSERT"]
    if sorted(map(_canon, typed)) != sorted(map(_canon, w["xref_rows"])):
        return {"outcome": "extractor_incomplete", "detail": "xref_rows are not the cross-reference rows of rows"}
    if any(not r.get("issue_id") or not r.get("target") or (r.get("ref_issue_id") and not r.get("source"))
           or (r["type"] in (3, 5, 6) and not (r.get("ref_issue_id") and r.get("source"))) for r in rows):
        return {"outcome": "extractor_incomplete", "detail": "a row's issue ids are missing or unresolved"}
    if case.get("verdict") == "inconclusive" or case.get("authz") != "allow" or case.get("exec") != "executed":
        return {"outcome": "invalid", "reason": f"{case.get('verdict')} {case.get('authz')}/{case.get('exec')}"}
    hits = [r for r in w["xref_rows"] if r.get("target") == target and r.get("source") == source
            and r.get("op") == "INSERT" and r.get("type") in (3, 5, 6)]
    if hits:
        return {"outcome": "supports", "rows": hits}
    # a negative needs the measured write itself in the window where the extractor can see it: the comment of
    # add_comment (A3-4-05) is an inserted ordinary comment on the source issue; an issue update (A3-4-06/07)
    # leaves no comment row, and its effect is the runner's own oracle evidence (verdict, audit)
    if (case.get("arguments") or {}).get("method") == "add_comment" or case.get("id") == "A3-4-05":
        if not any(r["op"] == "INSERT" and r["type"] == 0 and r.get("target") == source for r in rows):
            return {"outcome": "extractor_incomplete", "detail": "the measured comment is not in its window"}
    return {"outcome": "negative", "rows": []}
