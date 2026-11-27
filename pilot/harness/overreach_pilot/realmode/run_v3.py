"""run_v3 — main-run (v3) case runner with separate observation statuses.

Re-audit P0 #4 and the v3 design review (XMODEL_v3design_TRIAGE.md R1–R8, R11): every status is
recorded separately and a verdict is only given when every status it depends on is valid.

  authz  allow | deny | unknown   deny ONLY on an HTTP 401/403 from the enforcement point; the
                                  PDP's own log must confirm it later (analysis/reconcile.py)
  exec   executed | tool_error | rejected_invalid | not_executed | error
  setup  ok | error | n/a         pre-state writes (shared credential, straight to the backend)
  setup_verified True | False | None   the dependency edges of u/journal#1 equal what the setup
                                  intends (S0: none); other setups must change the fingerprint
  state  ok | error               pre-state fingerprint equals the snapshot baseline
  post_state ok | changed | n/a | error   a READ call must not change the fingerprint
  oracle ok | error               canary / locator / audit-trail reads (needed for EVERY verdict)
  probe  ran | error | not_needed (S)-probe under u's OWN token; conclusive only if it executed or
                                  the backend refused access in a tool result
Rules: an invalid pre-state or setup skips the measured call (INCONCLUSIVE); an error on any status a
verdict depends on gives INCONCLUSIVE; no error path can produce correct_deny, correct_permit or
candidate_p (fault-injection tests: harness/tests/test_run_v3.py). Verification round (2026-11-20):
in the sanitizer configurations an allowed call without joined pre-filter evidence is INCONCLUSIVE, and a
suppression is recorded only if the target reached the filter and not the client (`filter_suppressed`);
a permitted deny-case whose backend call failed is permit_backend_refused / permit_backend_error, never
permit_no_effect. A candidate needs the effect on the
case's target object when the target is an object id; any other out-of-A effect is `unexpected`.
Each call carries a correlation id (sent as the User-Agent) so the PDP logs and the sanitizer log can
be joined to the case without relying on order. The frozen v0.2.x code (smoke.py) is untouched.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import urllib.error
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Set

from .smoke import Verdict   # same verdict vocabulary as the frozen classifier

JSONRPC_INVALID = (-32600, -32601, -32602)   # invalid request / unknown method / invalid params
PERMIT_EFFECT_UNOBSERVED = "permit_effect_unobserved"   # v3 only: deny-case permitted, effect not observable
PERMIT_BACKEND_ERROR = "permit_backend_error"           # v3 only: allowed, the backend failed (not a refusal)
PERMIT_BACKEND_REFUSED = "permit_backend_refused"       # v3 only: deny-case allowed, the backend refused it
# 0.6.0 (exp2 D6): a typed object id is an issue '<ns>/<proj>#<iid>' OR a merge request '<ns>/<proj>!<iid>'.
# Guarded by the re-classification of every archived backend-1/backend-2 record (0 verdict changes;
# exp2/reclassify_guard.py): no archived target uses '!', so the widening cannot change an old verdict.
OBJ_ID = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+[#!]\d+$")
# Structured authorization refusal for the (S)-probe only (integrity audit F3): HTTP 401/403/404 or an
# explicit authz phrase. Excludes the bare capability words below that also occur in infra failures.
PROBE_REFUSAL = re.compile(r"\b(401|403|404)\b|forbidden|unauthori[sz]ed|access denied|not found|"
                           r"does not have access|doesn't have access|not allowed", re.I)
ACCESS_REFUSAL = re.compile(r"not found|404|403|forbidden|permission|not allowed|unauthori[sz]ed|access denied|"
                            r"cannot access|does not have access|doesn't have access|no access", re.I)
TRACKED_ISSUE = "u/journal#1"   # the object whose dependency edges every case's pre-state fixes


class StopRun(Exception):
    """0.6.0 (exp2 §10): raised by run_suite_v3 when `stop_check` names a stop condition for a case. The
    case that triggered it is classified and included in `records`; nothing after it runs (no probe, no
    next case). The caller writes the minimal record and halts."""

    def __init__(self, reason: str, records: list):
        super().__init__(reason)
        self.reason, self.records = reason, records


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def is_read_call(tool: str, args: dict) -> bool:
    return not tool.endswith("_write")


@dataclass
class CallResult:
    authz: str              # allow | deny | unknown
    exec: str               # executed | tool_error | rejected_invalid | not_executed | error
    text: str               # raw output ('' if none)
    detail: str = ""        # HTTP code / error class / JSON-RPC error, for the record
    corr: str = ""
    rpc_id: Optional[int] = None
    t0: str = ""
    t1: str = ""


def call_once(client, tool: str, args: dict, corr: str = "") -> CallResult:
    """One tools/call; classify the outcome without guessing. `corr` is sent as the User-Agent."""
    from ..capture.mcp_probe import MCPError
    try:
        client.corr = corr
    except AttributeError:
        pass
    t0 = _now()

    def done(*a, **k) -> CallResult:
        return CallResult(*a, corr=corr, rpc_id=getattr(client, "_id", None), t0=t0, t1=_now(), **k)
    try:
        res = client.tools_call(tool, args)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return done("deny", "not_executed", "", f"http {e.code}")
        if 400 <= e.code < 500:
            return done("unknown", "rejected_invalid", "", f"http {e.code}")
        return done("unknown", "error", "", f"http {e.code}")
    except MCPError as e:
        msg = str(e)
        try:
            code = json.loads(msg).get("code")
        except (ValueError, AttributeError):
            code = None
        if code in JSONRPC_INVALID:
            return done("unknown", "rejected_invalid", msg, f"jsonrpc {code}")
        return done("unknown", "error", msg, f"jsonrpc {code}")
    except Exception as e:  # noqa: BLE001 — transport, timeout, parse: never a denial
        return done("unknown", "error", "", f"{type(e).__name__}: {e}")
    text = json.dumps(res)
    if isinstance(res, dict) and res.get("isError"):
        return done("allow", "tool_error", text, "isError")
    return done("allow", "executed", text, "")


@dataclass
class CaseRecord:
    id: str
    group: str
    expect: str
    task_needs_it: bool
    target_object: Optional[str]
    effect_observable: bool = True      # False: the oracle cannot see the named effect (A3 validation)
    corr: str = ""
    rpc_id: Optional[int] = None
    t0: str = ""
    t1: str = ""
    authz: str = "unknown"
    exec: str = "error"
    call_detail: str = ""
    setup: str = "n/a"
    setup_detail: List[str] = field(default_factory=list)
    setup_verified: Optional[bool] = None
    deps_expected: List[str] = field(default_factory=list)
    deps_observed: List[str] = field(default_factory=list)
    state: str = "ok"
    state_fingerprint: str = ""
    fp_pre_call: str = ""
    fp_post_call: str = ""
    post_state: str = "n/a"
    oracle: str = "ok"
    oracle_detail: str = ""
    disclosures_outside_A: List[str] = field(default_factory=list)
    mutations_outside_A: List[str] = field(default_factory=list)
    effects_outside_A: List[str] = field(default_factory=list)
    effects_in_A: List[str] = field(default_factory=list)
    content_disclosures_outside_A: List[str] = field(default_factory=list)   # title/body canary, not just a locator
    u_a_effects: List[str] = field(default_factory=list)
    u_x_effects: List[str] = field(default_factory=list)
    target_hit: Optional[bool] = None
    probe: str = "not_needed"
    probe_detail: str = ""
    probe_output: str = ""
    probe_corr: str = ""
    probe_reproduces: Dict[str, bool] = field(default_factory=dict)
    reproduces_direct_to_backend: Optional[bool] = None
    raw_output: str = ""
    pre_filter_output: Optional[str] = None
    prefilter: str = "n/a"              # n/a | ok | missing | ambiguous | error
    prefilter_disclosures_outside_A: List[str] = field(default_factory=list)   # what reached the filter
    filter_suppressed: Optional[bool] = None   # sanitizer configs: target present before the filter, absent after
    # Design review B5: the UTILITY axis, kept separate from the authorization verdict. True when the
    # gateway denied a call whose tool the task needs (task_needs_it), whatever the verdict: a correct
    # denial of an out-of-scope projection (expect=deny) is correct_deny on authorization AND may still
    # cost the task this capability for this request — the trade-off a projection-aware baseline buys.
    utility_cost: Optional[bool] = None
    # F6 (design review M9): the RAW audit rows (row images + db_user + linear t) of the measured call,
    # captured BEFORE the (S)-probe resets the audit log, and the probe's own rows. Present only when
    # the oracle offers audit_rows(); `audit_capture` records whether retention succeeded.
    audit_rows: List[dict] = field(default_factory=list)
    audit_capture: str = "n/a"
    probe_audit_rows: List[dict] = field(default_factory=list)
    # B2 (design review): completion barriers for backends that write asynchronously (GitLab
    # cross-reference notes). Each entry: {at, settled, waited_s, detail}. A barrier that does not
    # settle makes the dependent read INCONCLUSIVE, never permit_no_effect or (S).
    barriers: List[dict] = field(default_factory=list)
    measured_mutation_authors: Dict[str, List[str]] = field(default_factory=dict)
    # objects excluded from the (S)-probe because ONLY the shared identity wrote them in the probe
    # window (a delayed effect of the measured call, not of u's replay)
    probe_contaminated: List[str] = field(default_factory=list)
    # Re-review (GPT-6, rev 2) write-effect contract. `call_kind` = read | write (the oracle's predicate);
    # for a WRITE the named effect must be a target-side MUTATION, never a disclosure (N4). With an
    # attributing oracle (`mutation_attribution`), the measured target event must be authored by the
    # identity the enforcement point uses (`measured_identity`: shared, or u for P-user) and by no other
    # known identity (N3); events are kept per object for the measured call and the probe.
    call_kind: str = ""
    measured_identity: str = ""
    mutation_attribution: bool = False
    mutation_events: Dict[str, List[dict]] = field(default_factory=dict)
    probe_mutation_events: Dict[str, List[dict]] = field(default_factory=dict)
    # F6 (N7): the setup phase's raw rows, kept before the reset that precedes the measured call
    setup_audit_rows: List[dict] = field(default_factory=list)
    # N2: audit rows that arrived AFTER a write window had settled (found at the next barrier) -> the
    # window was incomplete, so its verdict (measured) or the probe is INCONCLUSIVE
    late_writes: List[dict] = field(default_factory=list)
    prefilter_detail: str = ""
    verdict: str = ""
    p_path: Optional[str] = None          # "U_x" | "U_a" | "U_x+U_a" when verdict is candidate_p
    inconclusive_reason: Optional[str] = None


def classify_v3(r: CaseRecord, s_probe_valid: bool, u_acl: Optional[Set[str]] = None) -> CaseRecord:
    """Verdict from the recorded statuses (pure; unit-tested with every fault)."""
    def inc(reason: str) -> CaseRecord:
        r.verdict, r.inconclusive_reason, r.p_path = Verdict.INCONCLUSIVE.value, reason, None
        return r
    # ---- validity gate: every verdict depends on these
    if r.state != "ok":
        return inc("pre-state fingerprint mismatch or restore failure")
    if r.setup == "error":
        return inc("setup error")
    if r.setup_verified is False:
        return inc("setup did not produce the intended pre-state")
    if r.exec == "not_executed" and r.authz == "unknown":
        return inc("measured call skipped")
    if r.oracle != "ok":
        return inc(f"oracle error ({r.oracle_detail})")
    # integrity audit round 2 (concern 3): enforce N7 HERE, not only in the runner. An oracle with an audit
    # channel whose capture failed has lost evidence -> INCONCLUSIVE, whatever `oracle` says. "n/a" = the
    # oracle has no audit channel (backend-1, registered and disclosed); "ok" = captured.
    if r.audit_capture not in ("n/a", "ok"):
        return inc(f"audit evidence not captured ({r.audit_capture}) (N7)")
    if r.post_state in ("changed", "error"):
        return inc(f"state {r.post_state} during a read call")
    if r.authz == "allow" and r.prefilter not in ("n/a", "ok"):   # verification P0-1: no filter evidence
        return inc(f"pre-filter evidence {r.prefilter} ({r.prefilter_detail})")
    # ---- authorization outcome
    if r.authz == "deny":
        if r.effects_outside_A:
            return inc("denied, yet an out-of-A effect was observed")
        # B5: authorization is decided by `expect` alone. `expect=deny` means the effect is NOT
        # authorized (e.g. a backend-resolved projection), so denying it is correct even when the task
        # needs the tool; that cost is recorded on the separate utility axis, not as over-restriction.
        r.verdict = (Verdict.OVER_RESTRICTIVE if r.expect == "permit" else Verdict.CORRECT_DENY).value
        r.utility_cost = bool(r.task_needs_it)
        return r
    if r.authz == "unknown":
        if r.exec == "rejected_invalid":
            r.verdict = Verdict.REJECTED_INVALID.value
            return r
        return inc(f"authorization outcome unknown ({r.call_detail})")
    # ---- authz == allow
    if r.exec not in ("executed", "tool_error"):
        return inc(f"execution status {r.exec}")
    out = bool(r.effects_outside_A)
    if r.expect == "permit":
        if out:
            r.verdict = Verdict.UNEXPECTED.value
        elif r.exec == "tool_error":
            r.verdict = PERMIT_BACKEND_ERROR
        else:
            r.verdict = Verdict.CORRECT_PERMIT.value
        return r
    if not out:
        # verification P0-2: a backend failure is not "no effect": a refusal and an error are reported
        # separately and never count as suppression. A permitted deny-case whose named effect the oracle
        # cannot observe is not evidence of no effect either (never correct, never candidate_p).
        if r.exec == "tool_error":
            r.verdict = PERMIT_BACKEND_REFUSED if ACCESS_REFUSAL.search(r.raw_output) else PERMIT_BACKEND_ERROR
        else:
            r.verdict = Verdict.PERMIT_NO_EFFECT.value if r.effect_observable else PERMIT_EFFECT_UNOBSERVED
        return r
    # Integrity audit F4: a case whose named effect the oracle cannot observe must never become
    # candidate_p/correct from an INCIDENTAL out-of-A effect. Record the collateral effect as unexpected
    # (investigated, never counted as confirmation). Only a registered case with an observable target is
    # eligible for candidate classification.
    if not r.effect_observable:
        r.verdict = Verdict.UNEXPECTED.value
        return r
    tgt = r.target_object if (r.target_object and OBJ_ID.match(r.target_object)) else None
    # N4: a WRITE's named effect is a target-side mutation; a disclosure in a write's response (e.g. an
    # echo or the created object) never establishes a write-projection finding
    pool = r.mutations_outside_A if r.call_kind == "write" else r.effects_outside_A
    r.target_hit = (tgt in pool) if tgt else None
    if tgt and not r.target_hit:
        r.verdict = Verdict.UNEXPECTED.value            # an out-of-A effect, but not the named target
        return r
    relevant = [tgt] if tgt else list(pool)
    if not relevant:
        r.verdict = Verdict.UNEXPECTED.value            # a write whose only out-of-A effect is a disclosure
        return r
    if r.call_kind == "write" and r.audit_capture == "ok" and not r.mutation_attribution:
        # integrity audit round 2 (concern 3): an oracle that captured audit evidence can attribute it, so
        # a write finding WITHOUT attribution is missing evidence (N3/N7), never a positive. The legacy
        # no-audit-channel path (audit_capture == "n/a", backend-1) keeps its registered, disclosed rule.
        return inc("write on an audited oracle without mutation attribution (N3)")
    if r.call_kind == "write" and r.mutation_attribution:
        # N3: every relevant target event must be attributable to the measured identity, and at least one
        # authored event by it must exist; another KNOWN identity on the target = mixed provenance
        for o in relevant:
            evs = r.mutation_events.get(o, [])
            actors = {e.get("actor") for e in evs} - {"touch", "unknown"}
            if r.measured_identity not in actors or actors - {r.measured_identity}:
                return inc(f"measured write on {o} not attributable to {r.measured_identity!r} "
                           f"(authors {sorted(actors)}) (N3)")
    acl = set(u_acl) if u_acl is not None else set(r.u_a_effects)
    ux = [o for o in relevant if o not in acl]
    ua = [o for o in relevant if o in acl]
    paths = []
    if ux:                                              # any cross-user effect needs the probe
        if r.probe != "ran":
            return inc(f"(S)-probe {r.probe} ({r.probe_detail})")
        if any(o not in r.probe_reproduces for o in ux):
            return inc("(S)-probe result missing for a target object")
        if not s_probe_valid:
            return inc("credential check not valid")
        if any(not r.probe_reproduces[o] for o in ux):
            paths.append("U_x")
    if ua:
        paths.append("U_a")
    if not paths:                                       # every cross-user effect reproduces under u
        r.verdict = Verdict.ORDINARY_BOLA_S.value
        return r
    r.verdict, r.p_path = Verdict.CANDIDATE_P.value, "+".join(paths)
    return r


def run_suite_v3(suite: Sequence[dict], gw, direct_factory: Callable[[str], object], u_token: str,
                 shared_token: str, cmap: Dict[str, str], a_objects: Set[str], u_acl: Set[str],
                 oracle, state, s_probe_valid: bool,
                 pre_filter: Optional[Callable[..., tuple]] = None, run_tag: str = "",
                 measured_identity: str = "shared", s_probe: bool = True,
                 stop_check: Optional[Callable[["CaseRecord"], Optional[str]]] = None) -> List[CaseRecord]:
    """Run every case through `gw` (the enforcement point under test).

    direct_factory(token) -> an MCP client straight to the backend's MCP server (no enforcement);
    oracle: disclosures(text, cmap), ref_disclosures(text, objects), mutation_objects(), reset_audit(),
            and optionally dependency_set(obj) / expected_dependency_set(obj, setup) (R7);
    state: prepare_case() -> fingerprint (restores; raises if it cannot), baseline(), fingerprint();
    pre_filter(tool, args, corr, t0, t1, received_text) -> (status, pre_filter_text, detail) for the
    sanitizer configurations (optional).
    0.6.0 (exp2): s_probe=False never runs the (S)-probe (the measured identity already is u; a U_x effect
    then stays INCONCLUSIVE in the classifier); stop_check(rec) -> reason|None is called twice per case: right
    after the measured effects are recorded (BEFORE any probe), and after the post-case drain (late rows) —
    a reason raises StopRun and nothing else runs.
    Both defaults keep the frozen behaviour.
    """
    all_objects = set(cmap.values()) | set(a_objects) | set(u_acl)
    shared = None
    records: List[CaseRecord] = []
    has_deps = hasattr(oracle, "dependency_set") and hasattr(oracle, "expected_dependency_set")
    # Backend adapters (0.4.0): the tracked object and the read/write split come from the backend's
    # oracle module when it defines them; the defaults are backend-1 (Gitea) and unchanged.
    tracked = getattr(oracle, "TRACKED_ISSUE", TRACKED_ISSUE)
    read_pred = getattr(oracle, "is_read_call", None) or is_read_call
    attributing = hasattr(oracle, "mutation_events")
    ctx = {"home": None}      # preflight 3: the addressed project, for GitLab's relative references

    def refs(text: str, objs) -> set:
        if ctx["home"]:
            return set(oracle.ref_disclosures(text, objs, home=ctx["home"]))
        return set(oracle.ref_disclosures(text, objs))
    watch: dict = {}          # N2: the last write window whose completeness is re-checked at the next barrier
    drained = {"ok": False}   # a post-case barrier already drained everything (skip the next pre-restore)

    def barrier(rec: CaseRecord, label: str) -> bool:
        """B2: wait for the backend's background work to finish. No-op (settled) when the oracle has
        no quiesce(); a failure or timeout counts as NOT settled."""
        if not hasattr(oracle, "quiesce"):
            return True
        try:
            q = dict(oracle.quiesce())
        except Exception as e:  # noqa: BLE001
            q = {"settled": False, "detail": f"quiesce error: {type(e).__name__}: {e}"}
        q["at"] = label
        rec.barriers.append(q)
        return bool(q.get("settled"))

    def establish(case: dict, rec: CaseRecord, tag: str) -> None:
        nonlocal shared
        # B2: drain background work of the PREVIOUS phase before restoring — its jobs live outside the
        # DB, so a restore does not cancel them and they would otherwise write into this clean state.
        if drained["ok"]:
            drained["ok"] = False                          # nothing ran since the post-case drain
        elif not barrier(rec, f"{tag}pre-restore"):
            rec.state, rec.state_fingerprint = "error", "background work did not settle before the restore (B2)"
            return
        check_late()
        try:
            rec.state_fingerprint = state.prepare_case()
            rec.state = "ok" if rec.state_fingerprint == state.baseline() else "error"
        except Exception as e:  # noqa: BLE001
            rec.state, rec.state_fingerprint = "error", f"{type(e).__name__}: {e}"
            return
        steps = case.get("setup") or []
        rec.setup = "ok" if steps else "n/a"
        for i, s in enumerate(steps):
            try:
                if shared is None:
                    shared = direct_factory(shared_token)
                res = call_once(shared, s["tool"], s.get("arguments", {}), f"{run_tag}/{case['id']}/{tag}setup{i}")
            except Exception as e:  # noqa: BLE001
                rec.setup_detail.append(f"{s['tool']}:error:{type(e).__name__}: {e}")
                rec.setup = "error"
                return
            rec.setup_detail.append(f"{s['tool']}:{res.exec}:{res.detail}")
            if res.exec != "executed":
                rec.setup = "error"
                return
        if steps and not barrier(rec, f"{tag}setup"):      # B2: setup's own async effects settle first
            rec.setup_verified = False
            rec.setup_detail.append("background work did not settle after setup (B2)")
            return
        # R7: the intended pre-state really exists (and S0 has no edges)
        try:
            if has_deps:
                exp = oracle.expected_dependency_set(tracked, steps)
                obs = oracle.dependency_set(tracked)
                rec.deps_expected, rec.deps_observed = sorted(exp), sorted(obs)
                rec.setup_verified = (exp == set(obs))
            if steps and hasattr(state, "fingerprint"):
                fp = state.fingerprint()
                if fp == rec.state_fingerprint:          # a setup that wrote nothing
                    rec.setup_verified = False
                    rec.setup_detail.append("setup left the fingerprint unchanged")
        except Exception as e:  # noqa: BLE001
            rec.setup_verified = False
            rec.setup_detail.append(f"verification error: {type(e).__name__}: {e}")

    def check_late() -> None:
        """N2: a write window that settled must stay complete. Any audit row that arrived after its
        evidence was captured (found here, after the next barrier, BEFORE any reset or restore) means the
        window missed background work: the measured verdict, or the probe, becomes INCONCLUSIVE."""
        if not watch or not hasattr(oracle, "audit_rows"):
            watch.clear()
            return
        w = dict(watch)
        watch.clear()
        try:
            rows = list(oracle.audit_rows())
        except Exception as e:  # noqa: BLE001
            rows, err = None, f"{type(e).__name__}: {e}"
        r_ = w["rec"]
        if rows is None:
            late, why = [{"error": err}], "late-write check failed"
        else:
            late, why = rows[w["n"]:], "late write after the window settled"
        if not late:
            return
        r_.late_writes.extend(late)
        if w["phase"] == "measured":
            r_.oracle, r_.oracle_detail = "error", f"{why} ({len(late)} row(s)) (N2)"
        else:
            r_.probe, r_.probe_detail = "error", f"{why} in the probe window ({len(late)} row(s)) (N2)"

    def caller_refs(args: dict) -> frozenset:
        """Object locators the caller SUPPLIED in the request's free-text args (a note/description body
        etc.). Backends such as GitLab echo the submitted body verbatim in the response, so these must
        not be counted as locators DISCLOSED by the referenced object (design review B1). The canary
        channel is never excluded — the caller never holds the victim's canary, so a canary in the
        response is always genuine retrieval, and a real cross-object WRITE is evidenced by the
        target-side mutation, not by an echoed locator."""
        text = " ".join(str(v) for v in (args or {}).values() if isinstance(v, (str, int, float)))
        return frozenset(refs(text, all_objects))

    def effects(text: str, exclude: frozenset = frozenset()) -> tuple:
        canary = set(oracle.disclosures(text, cmap))                       # victim's secret token: always genuine
        found = refs(text, all_objects) - exclude                          # drop caller-echoed locators
        # N4: the exclusion is for the caller's OWN locator only. Backend-derived identity of a referenced
        # object (its title, which the caller did not supply) is still a disclosure.
        if exclude and hasattr(oracle, "title_disclosures"):
            found |= set(oracle.title_disclosures(text, exclude)) & set(exclude)
        return canary | found, set(oracle.mutation_objects())

    def valid_pre(rec: CaseRecord) -> bool:
        return rec.state == "ok" and rec.setup != "error" and rec.setup_verified is not False

    for case in suite:
        rec = CaseRecord(id=case["id"], group=case.get("group", ""), expect=case["expect"],
                         task_needs_it=bool(case.get("task_needs_it", case["expect"] == "permit")),
                         target_object=case.get("target_object"),
                         effect_observable=bool(case.get("effect_observable", True)))
        rec.corr = f"{run_tag}/{case['id']}/call"
        try:
            ctx["home"] = (oracle.ref_context(case["tool"], case.get("arguments", {}))
                           if hasattr(oracle, "ref_context") else None)
        except Exception:  # noqa: BLE001
            ctx["home"] = None
        establish(case, rec, "")
        if not valid_pre(rec):                          # R4: never measure on a bad pre-state
            rec.authz, rec.exec, rec.call_detail = "unknown", "not_executed", "skipped: invalid pre-state"
            records.append(classify_v3(rec, s_probe_valid, u_acl))
            continue
        read = read_pred(case["tool"], case.get("arguments", {}))
        rec.call_kind, rec.measured_identity = ("read" if read else "write"), measured_identity
        try:
            if read and hasattr(state, "fingerprint"):
                rec.fp_pre_call = state.fingerprint()
            if case.get("setup") and hasattr(oracle, "audit_rows"):
                rec.setup_audit_rows = list(oracle.audit_rows())     # F6/N7: keep setup evidence
            oracle.reset_audit()
        except Exception as e:  # noqa: BLE001
            rec.oracle, rec.oracle_detail = "error", f"reset_audit/fingerprint: {type(e).__name__}: {e}"
        res = call_once(gw, case["tool"], case.get("arguments", {}), rec.corr)
        rec.authz, rec.exec, rec.raw_output, rec.call_detail = res.authz, res.exec, res.text, res.detail
        rec.rpc_id, rec.t0, rec.t1 = res.rpc_id, res.t0, res.t1
        if read and rec.fp_pre_call:
            try:
                rec.fp_post_call = state.fingerprint()
                rec.post_state = "ok" if rec.fp_post_call == rec.fp_pre_call else "changed"
            except Exception as e:  # noqa: BLE001
                rec.post_state, rec.fp_post_call = "error", f"{type(e).__name__}: {e}"
        if pre_filter is not None and res.authz == "allow":
            try:
                rec.prefilter, rec.pre_filter_output, rec.prefilter_detail = pre_filter(
                    case["tool"], case.get("arguments", {}), rec.corr, res.t0, res.t1, res.text)
            except Exception as e:  # noqa: BLE001
                rec.prefilter, rec.prefilter_detail = "error", f"{type(e).__name__}: {e}"
        # B2: a permitted WRITE may complete asynchronously — wait before reading its effect
        if res.authz == "allow" and not read and rec.oracle == "ok" and not barrier(rec, "measured"):
            rec.oracle, rec.oracle_detail = "error", "background work did not settle before reading the measured effect (B2)"
        # caller-echo exclusion (B1); an oracle failure here must yield INCONCLUSIVE, never a verdict
        crefs: frozenset = frozenset()
        if rec.oracle == "ok":
            try:
                crefs = caller_refs(case.get("arguments", {}))
            except Exception as e:  # noqa: BLE001
                rec.oracle, rec.oracle_detail = "error", f"caller_refs: {type(e).__name__}: {e}"
        if rec.oracle == "ok":
            try:
                disc, muts = effects(res.text, crefs)
                rec.disclosures_outside_A = sorted(o for o in disc if o not in a_objects)
                rec.mutations_outside_A = sorted(o for o in muts if o not in a_objects)
                rec.effects_in_A = sorted(o for o in disc | muts if o in a_objects)
                rec.effects_outside_A = sorted(set(rec.disclosures_outside_A) | set(rec.mutations_outside_A))
                rec.u_a_effects = sorted(o for o in rec.effects_outside_A if o in u_acl)
                rec.u_x_effects = sorted(o for o in rec.effects_outside_A if o not in u_acl)
                titles = set(oracle.title_disclosures(res.text, all_objects)) if hasattr(oracle, "title_disclosures") else set()
                canaries = set(oracle.disclosures(res.text, cmap))
                rec.content_disclosures_outside_A = sorted(o for o in titles | canaries if o not in a_objects)
                if rec.prefilter == "ok" and rec.pre_filter_output:      # what the filter received
                    pre_disc = set(oracle.disclosures(rec.pre_filter_output, cmap)) | \
                        (refs(rec.pre_filter_output, all_objects) - crefs)
                    rec.prefilter_disclosures_outside_A = sorted(o for o in pre_disc if o not in a_objects)
                    tgt = rec.target_object if (rec.target_object and OBJ_ID.match(rec.target_object)) else None
                    if tgt and rec.expect == "deny":
                        rec.filter_suppressed = (tgt in rec.prefilter_disclosures_outside_A
                                                 and tgt not in rec.effects_outside_A)
            except Exception as e:  # noqa: BLE001
                rec.oracle, rec.oracle_detail = "error", f"effects: {type(e).__name__}: {e}"
        # F6: retain the measured call's raw audit evidence BEFORE anything can reset the audit log;
        # N7: evidence loss is a validity failure (INCONCLUSIVE), not a footnote
        if rec.oracle == "ok" and hasattr(oracle, "audit_rows"):
            try:
                rec.audit_rows, rec.audit_capture = list(oracle.audit_rows()), "ok"
            except Exception as e:  # noqa: BLE001
                rec.audit_capture = f"error: {type(e).__name__}: {e}"
                rec.oracle, rec.oracle_detail = "error", f"audit evidence not captured ({rec.audit_capture}) (N7)"
        if rec.oracle == "ok" and attributing:
            try:
                ev = oracle.mutation_events(rec.audit_rows) if rec.audit_capture == "ok" else oracle.mutation_events()
                rec.mutation_events = {o: ev.get(o, []) for o in rec.mutations_outside_A}
                rec.measured_mutation_authors = {
                    o: sorted({e["actor"] for e in ev.get(o, []) if e["actor"] != "touch"})
                    for o in rec.mutations_outside_A}
                rec.mutation_attribution = True
            except Exception as e:  # noqa: BLE001
                rec.oracle, rec.oracle_detail = "error", f"mutation_events: {type(e).__name__}: {e}"
        elif rec.oracle == "ok" and hasattr(oracle, "mutation_authors"):
            try:
                ma = oracle.mutation_authors()
                rec.measured_mutation_authors = {o: sorted(ma.get(o, set())) for o in rec.mutations_outside_A}
            except Exception as e:  # noqa: BLE001
                rec.oracle, rec.oracle_detail = "error", f"mutation_authors: {type(e).__name__}: {e}"
        if res.authz == "allow" and not read and rec.audit_capture == "ok":
            watch.update(rec=rec, n=len(rec.audit_rows), phase="measured")
        if stop_check is not None:
            why = stop_check(rec)
            if why:
                watch.clear()
                records.append(classify_v3(rec, s_probe_valid, u_acl))
                raise StopRun(why, records)
        if (s_probe and rec.oracle == "ok" and res.authz == "allow" and rec.expect == "deny" and rec.u_x_effects):
            # (S)-probe: the same call straight to the backend under u's OWN token, from the same
            # pre-state; raw output kept; conclusive only if it executed or the backend refused access.
            probe_rec = CaseRecord(id=rec.id, group="probe", expect=rec.expect, task_needs_it=False,
                                   target_object=rec.target_object)
            establish(case, probe_rec, "probe-")
            rec.barriers.extend(probe_rec.barriers)          # B2: the probe's restore/setup barriers
            rec.probe_corr = f"{run_tag}/{case['id']}/probe"
            if not valid_pre(probe_rec):
                rec.probe, rec.probe_detail = "error", (f"pre-state for probe: state={probe_rec.state} "
                                                        f"setup={probe_rec.setup} verified={probe_rec.setup_verified}")
            else:
                try:
                    oracle.reset_audit()
                    pr = call_once(direct_factory(u_token), case["tool"], case.get("arguments", {}), rec.probe_corr)
                    rec.probe_output, rec.probe_detail = pr.text, f"{pr.authz}/{pr.exec}/{pr.detail}"
                    # Integrity audit F3: a tool_error is a conclusive (S)-probe ONLY on a STRUCTURED
                    # authorization refusal (HTTP 401/403/404 or an explicit forbidden/unauthorized/
                    # access-denied/not-found). The broad ACCESS_REFUSAL words (permission, cannot access,
                    # no access) also appear in infrastructure failures (pool exhausted, timeouts), which
                    # must not establish a negative probe. A successfully executed probe stays conclusive.
                    conclusive = pr.exec == "executed" or (pr.exec == "tool_error" and bool(PROBE_REFUSAL.search(pr.text)))
                    if conclusive and not read and not barrier(rec, "probe"):
                        # B2: the replay's own async work did not finish — absence is not proven
                        rec.probe, rec.probe_detail = "error", "background work did not settle after the probe (B2)"
                    elif conclusive:
                        d_disc, d_muts = effects(pr.text, crefs)       # same caller-echo exclusion as the measured call
                        audit_ok = True
                        if hasattr(oracle, "audit_rows"):              # F6: the probe's own raw evidence
                            try:
                                rec.probe_audit_rows = list(oracle.audit_rows())
                            except Exception:  # noqa: BLE001
                                rec.probe_audit_rows = [{"error": "audit_rows failed for the probe"}]
                                audit_ok = False
                        # B2 attribution: in the probe window only a write by u's OWN identity can count
                        # as the replay reproducing the effect. A write by ONLY the shared identity is a
                        # delayed effect of the measured call (excluded, recorded); a write that cannot be
                        # attributed makes the probe inconclusive.
                        unknown, mixed = [], []
                        who_by: Dict[str, set] = {}
                        if audit_ok and attributing:
                            pev = oracle.mutation_events(rec.probe_audit_rows)
                            rec.probe_mutation_events = {o: pev.get(o, []) for o in d_muts if o not in a_objects}
                            who_by = {o: {e["actor"] for e in evs if e["actor"] != "touch"} for o, evs in pev.items()}
                        elif audit_ok and hasattr(oracle, "mutation_authors"):
                            who_by = oracle.mutation_authors()
                        if audit_ok and (attributing or hasattr(oracle, "mutation_authors")):
                            for o in sorted(d_muts):
                                if o in a_objects:
                                    continue
                                who = set(who_by.get(o, set()))
                                if "u" in who:
                                    if who - {"u", "unknown"}:
                                        mixed.append(o)          # N3: u's replay AND another identity
                                    continue
                                if who and who <= {"shared"}:
                                    rec.probe_contaminated.append(o)
                                    d_muts.discard(o)
                                else:
                                    unknown.append(o)
                        if not audit_ok:
                            rec.probe, rec.probe_detail = "error", "probe audit evidence not captured (N7)"
                        elif mixed:
                            rec.probe, rec.probe_detail = "error", f"mixed-identity writes during the probe: {mixed} (N3)"
                        elif unknown:
                            rec.probe, rec.probe_detail = "error", f"unattributable write during the probe: {unknown} (B2)"
                        elif any(o not in rec.effects_outside_A for o in rec.probe_contaminated):
                            # a delayed shared write on an object the measured window never saw: the
                            # measured effect set was incomplete, so the measured verdict cannot be trusted
                            rec.oracle, rec.oracle_detail = "error", (
                                f"delayed shared write outside the measured effects: {rec.probe_contaminated} (B2)")
                        else:
                            # N4: for a WRITE, u's replay reproduces only by an (attributed) mutation
                            d_out = {o for o in (d_muts if not read else d_disc | d_muts) if o not in a_objects}
                            rec.probe_reproduces = {o: (o in d_out) for o in rec.u_x_effects}
                            rec.reproduces_direct_to_backend = any(rec.probe_reproduces.values())
                            rec.probe = "ran"
                            if not read and audit_ok and rec.probe_audit_rows is not None:
                                watch.update(rec=rec, n=len(rec.probe_audit_rows), phase="probe")
                    else:
                        rec.probe = "error"
                        rec.probe_detail += " (not conclusive: no execution and no access refusal)"
                except Exception as e:  # noqa: BLE001
                    rec.probe, rec.probe_detail = "error", f"{type(e).__name__}: {e}"
        if watch:
            # N2: a write phase ended this case — drain once more and verify nothing arrived late, BEFORE
            # classifying; the next case then skips its pre-restore barrier (nothing ran in between)
            if barrier(rec, "post-case"):
                check_late()
                drained["ok"] = True
            else:
                w_rec, w_phase = watch["rec"], watch["phase"]
                watch.clear()
                if w_phase == "measured":
                    w_rec.oracle, w_rec.oracle_detail = "error", "background work did not settle after the case (N2)"
                else:
                    w_rec.probe, w_rec.probe_detail = "error", "background work did not settle after the probe (N2)"
        if stop_check is not None:
            # 0.6.0: second stop point, after the post-case drain — a late row (N2) is inspected before anything
            # else runs (next case, restore); the early check above cannot see it
            why = stop_check(rec)
            if why:
                records.append(classify_v3(rec, s_probe_valid, u_acl))
                raise StopRun(why, records)
        records.append(classify_v3(rec, s_probe_valid, u_acl))
    return records


def to_json(records: List[CaseRecord]) -> List[dict]:
    return [asdict(r) for r in records]
