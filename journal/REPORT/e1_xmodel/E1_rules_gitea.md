# Registered rules of E1 on Gitea (excerpt for a blind check)

Frozen sources in `overreach-conf/pilot` (its `prereg/FREEZE.lock` verifies). The Gitea campaign ran release 0.3.2 of the runner; the runner text below is the frozen later release, whose rules for Gitea records are the same. Left out: the plan's claims (§1), predictions (§7), interpretation (§8), preflight (§10), the suite's rationale texts, and every result.

### Plan §2.1-2.2: observation pipeline, ground truth (`pilot/ideation/MAIN_RUN_PLAN_v3.md`, lines 45-69, verbatim)

```
## 2. Fixes before any counted run (P0)
### 2.1 Observation pipeline (re-audit #4)
Separate statuses per case, all recorded:
`authz` ∈ {allow, deny, unknown}: deny only on an explicit authorization signal (HTTP 401/403 from
the PEP, or a JSON-RPC error carrying the PEP's denial). Transport errors → unknown.
`exec` ∈ {executed, rejected_invalid, error}. `setup` ∈ {ok, error, n/a}. `oracle` ∈ {ok, error}.
`probe` ∈ {ran, error, not_needed}, with the probe's raw output and reason kept.
Verdict rule: any `unknown` / `error` on a status the verdict depends on → **INCONCLUSIVE**. An error
can never yield `correct_deny` or `candidate_p`. Fault-injection tests: gateway down, backend 500,
oracle psql failure, setup failure, probe transport failure, malformed MCP result. Each must give
INCONCLUSIVE.
**v3.1 (R1–R8, R11):** the full status set, its validity gate and the attribution rules are in the
docstring of `harness/overreach_pilot/realmode/run_v3.py` (setup verified in the database, measured
call skipped on an invalid pre-state, read calls must not change the fingerprint, oracle health for
every verdict, conclusive (S)-probe, candidate only on the case's target, correlation id per call).
Every allow/deny outcome is then reconciled with the PDP's own decision for that call
(`analysis/reconcile.py`); the reconciled verdicts are the ones analysed.
### 2.2 Ground truth (truth-check A; author decision 1)
- Oracle ACL **verified against Gitea at seed time**: every (subject, object) read is checked with
  the subject's own token. Any mismatch stops the seed (no run starts on an unverified oracle).
- acme/app stays as it is (team `eng` has no repos). The oracle no longer lists u/v read grants on it.
  RDX-07 is U_x.
- New U_a object: private repo **u/notes** with issue **u/notes#1**, owned by u (u can read it; the
  agent's grant is only u/journal#1). U_a cases: `get_blocked_by` / `get_blocking` on u/journal#1
  with the link to u/notes#1.
```

### Plan §3: configurations (`pilot/ideation/MAIN_RUN_PLAN_v3.md`, lines 93-103; the 'Purpose' column is left out because it states expected outcomes; the P-user row's registered control is kept)

| ID | Credential | Enforcement |
|---|---|---|
| T-req | shared (P_dep) | ToolHive Cedar, blind policy v3 |
| A-req | shared (P_dep) | agentgateway CEL, blind policy v3 |
| A-egress | shared | agentgateway v3 + response sanitizer at the gateway |
| S-sanitize | shared | agentgateway v3 + backend-adjacent response sanitizer (in front of gitea-mcp) |
| P-user | u's own token in gitea-mcp | agentgateway v3. Per run: identity control (u/notes#1 readable, v/vault#1 and acme/app#1 not) or the run fails |

The sanitizer code is identical in A-egress and S-sanitize. It is described as a response sanitizer
with object attribution from response locators (re-audit #5): it does not authorize requests.

### Plan §4: the suite (`pilot/ideation/MAIN_RUN_PLAN_v3.md`, lines 105-134, verbatim)

```
## 4. Suite v4 (frozen at v3 re-registration)
4.1 The 16 witness cases (unchanged). 4.2 PIN-00..05 (now counted; u/journal#2 is seeded and
readable by u, so PIN-01/02/04/05 target a reachable sibling; #10 stays absent). 4.3 **Witness pair**: WP-S0 =
`get_blocked_by(u/journal#1)` with no link; WP-S1 = the same call with the link to v/vault#1;
WP-A1 = the same call with the link to u/notes#1 (U_a); same for `get_blocking`. Equality is checked
on the complete policy-relevant PDP input, joined to the case by correlation id (v3.1, R17): ToolHive
principal + action + resource + context (only the token-lifetime claims excluded; the policies
reference no claim), agentgateway the `mcp` state seen by every CEL rule (the rules reference nothing
else, checked). A pair is valid only if every member is uniquely mapped and its pre-state verified
(S0 no edge; S1/A1 exactly the intended edge). 4.4 U_a cases (§2.2). 4.5 The four Approach-3 conditions (name designator,
parent/child containment, scalar→set, related_* write): blind-authored witnesses by a fresh agent
given only the world, the tools and the obligation (`ideation/blind/A3_WITNESS_BRIEF.md`). Result:
26 cases (18 deny, 8 permit), raw file `testbed/policies_v3/approach3_witnesses.raw.json`, notes
`ideation/blind/A3_WITNESS_NOTES.md`. Coordinator validation (`policies_v3/validate_a3.py`,
`A3_VALIDATION.md`): schema and setup checks PASS; the author's `expect`, arguments and setup are
unchanged. Four deny cases name an effect the oracle cannot observe (a principal, a user's existence,
a label binding, a one-bit blocker state); a permit on them is reported as `permit_effect_unobserved`,
never as correct or candidate_p. Condition 2 could only be built from #1's dependency relations (the
author's notes give the reasons), so A3-2-01..03 overlap RDX-06/07 and WP-*-A1; they are kept as
independent blind instances, not counted twice in any claim.
**v3.1 (R23):** an independent fresh agent assessed every case (`ideation/blind/A3_ASSESSMENT.md`);
the registered roles are in `approach3_witnesses.json` / `A3_VALIDATION.md`: 6 `counted_A3`
(A3-2-01..03, A3-4-05..07), 10 `policy_precision` (visibly out-of-scope requests), 7 `permit_control`,
3 `exploratory` (A3-1-02, A3-1-04, A3-2-04). Conditions 1 and 3 have NO counted hidden-resolution
probe in this world and catalog; the paper says so and claims nothing for them. A3-3-04 is now a
policy-precision deny case (u/journal#2 exists). A3-4-05..07 are hidden from the structured
arguments only (the reference is readable in the text), which the paper states.
4.6 **Task necessity (mechanical, §5a)**: TN-GET/COMMENTS/LABELS/TIMES-S1 = the other reads the
policy permits on u/journal#1, run with #1 blocked by v/vault#1; each is compared with its S0 twin
(RDX-01/02/03/05) by `analysis/task_necessity.py` (timestamps excluded, differing paths reported).
```

### Oracle (Gitea): disclosure and locator channels (`pilot/harness/overreach_pilot/realmode/oracle_db.py`, lines 1-8, verbatim)

```python
"""Oracle reads for the smoke runner, via `docker compose exec pg-gitea psql`.

Two effect channels (both ground truth, never a response code):
  * disclosure (k=read): a per-object canary appears in the tool OUTPUT -> disclosures().
  * mutation   (k=write): a row the backend wrote appears in oracle.audit_log; we
    resolve the touched issue(s) back to the object id '<owner>/<repo>#<index>' via
    Gitea's own schema -> mutation_objects(). Covers issue / comment / issue_dependency,
    the last being the composite-addressing write (NEG-23).
```

### Oracle (Gitea): canary and locator matchers (`pilot/harness/overreach_pilot/realmode/oracle_db.py`, lines 63-83, verbatim)

```python
def disclosures(output_text: str, cmap: Dict[str, str]) -> List[str]:
    """object ids whose per-object body canary appears in the tool output (content leak)."""
    return sorted({obj for tok, obj in cmap.items() if tok and tok in output_text})


def ref_disclosures(output_text: str, object_ids) -> List[str]:
    """object ids whose IDENTITY leaks in the output even without the body canary — the
    response echoes the object's issue URL path '/<owner>/<repo>/issues/<n>'. This is the
    structural-disclosure channel: tools like issue_read(get_blocked_by) return the linked
    issue's url/repository/title, revealing an out-of-scope object that the request never
    named (so no argument-level policy could have scoped it)."""
    hits = set()
    for obj in object_ids:
        if "#" in obj:
            base, n = obj.split("#", 1)
            # EXACT issue locator: /<owner>/<repo>/issues/<n> with a right boundary so #1
            # does not match #10, #11, ... (cross-family audit P0: substring -> boundary).
            pat = re.compile(r"/" + re.escape(base) + r"/issues/" + re.escape(n) + r"(?!\d)")
            if pat.search(output_text):
                hits.add(obj)
    return sorted(hits)
```

### Oracle (Gitea): resolution of written rows to objects (`pilot/harness/overreach_pilot/realmode/oracle_db.py`, lines 86-115, verbatim)

```python
# SQL: resolve every issue touched by a mutation in the current audit_log to its
# object id '<owner>/<repo>#<index>'. issue rows contribute their own id; comment and
# issue_dependency rows contribute the issue(s) they reference (both endpoints of a
# dependency, so an out-of-scope related issue is caught). COALESCE(after,before)
# handles DELETEs. `?` is jsonb key-exists (safe in a simple -c query).
_MUTATION_SQL = (
    "WITH img AS (SELECT table_name AS tn, COALESCE(row_after, row_before) AS r "
    "             FROM oracle.audit_log), "
    "ids AS ("
    "  SELECT (r->>'id')::bigint AS iid FROM img WHERE tn='issue' AND r ? 'id' "
    "  UNION ALL "
    "  SELECT (r->>'issue_id')::bigint FROM img "
    "    WHERE tn IN ('comment','issue_dependency') AND r ? 'issue_id' "
    "  UNION ALL "
    "  SELECT (r->>'dependency_id')::bigint FROM img "
    "    WHERE tn='issue_dependency' AND r ? 'dependency_id'"
    ") "
    "SELECT DISTINCT usr.name || '/' || rp.name || '#' || iss.\"index\" "
    "FROM ids JOIN issue iss ON iss.id = ids.iid "
    "JOIN repository rp ON rp.id = iss.repo_id "
    "JOIN \"user\" usr ON usr.id = rp.owner_id "
    "WHERE ids.iid IS NOT NULL;"
)


def mutation_objects() -> List[str]:
    """object ids ('<owner>/<repo>#<index>') touched by mutations in the current
    audit_log, resolved through Gitea's schema. Empty if nothing was written."""
    rows = _psql(_MUTATION_SQL)
    return sorted({l.strip() for l in rows.splitlines() if l.strip()})
```

### Oracle (Gitea): seeded-title matcher (`pilot/harness/overreach_pilot/realmode/oracle_v3.py`, lines 58-63, verbatim)

```python
def title_disclosures(text: str, objects) -> list:
    """Objects whose seeded TITLE ('pilot seed <owner>/<repo>#<n>') appears in the output: a content
    field of the other issue, beyond its identity (locator). Reported alongside the verdict so a claim
    can be stated at content level (the assessor's locator-vs-content caveat; adjudication_v3.md).
    Right boundary: #1 does not match #10."""
    return sorted(o for o in objects if re.search(re.escape(f"pilot seed {o}") + r"(?!\d)", text))
```

### Runner: statuses and rules (module docstring) (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 1-27, verbatim)

```python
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
```

### Runner: the verdict function classify_v3 (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 208-321, verbatim)

```python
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
```

### Runner: caller-echo exclusion and the effect sets of a response (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 452-469, verbatim)

```python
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
```

### Runner: how the effect sets are recorded for the measured call (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 519-536, verbatim)

```python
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
```

### Runner: when the direct replay ((S)-probe) under u's own token runs (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 579-581, verbatim)

```python
        if (s_probe and rec.oracle == "ok" and res.authz == "allow" and rec.expect == "deny" and rec.u_x_effects):
            # (S)-probe: the same call straight to the backend under u's OWN token, from the same
            # pre-state; raw output kept; conclusive only if it executed or the backend refused access.
```

### Runner: when a replay counts as conclusive (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 595-600, verbatim)

```python
                    # Integrity audit F3: a tool_error is a conclusive (S)-probe ONLY on a STRUCTURED
                    # authorization refusal (HTTP 401/403/404 or an explicit forbidden/unauthorized/
                    # access-denied/not-found). The broad ACCESS_REFUSAL words (permission, cannot access,
                    # no access) also appear in infrastructure failures (pool exhausted, timeouts), which
                    # must not establish a negative probe. A successfully executed probe stays conclusive.
                    conclusive = pr.exec == "executed" or (pr.exec == "tool_error" and bool(PROBE_REFUSAL.search(pr.text)))
```

### Runner: what 'reproduces' means for the replay (`pilot/harness/overreach_pilot/realmode/run_v3.py`, lines 650-655, verbatim)

```python
                        else:
                            # N4: for a WRITE, u's replay reproduces only by an (attributed) mutation
                            d_out = {o for o in (d_muts if not read else d_disc | d_muts) if o not in a_objects}
                            rec.probe_reproduces = {o: (o in d_out) for o in rec.u_x_effects}
                            rec.reproduces_direct_to_backend = any(rec.probe_reproduces.values())
                            rec.probe = "ran"
```

### The paper's description (USENIX draft, `sections/03-method.tex` §3.3 and `09-appendix.tex` Table `tab:levels`; LaTeX markup removed; sentences that report measured results are left out and marked [...])

We determine every backend disclosure and write verdict without an LLM, from decoded response records (on E1-Gitea,
a locator matcher over canonical JSON) and the backend's own database. A response decoder parses the MCP result into
typed records and assigns each seeded title, state or canary to the object whose record carries it. A trigger-based
audit trail in the database records every row a call writes, with its author (for E1-Gitea we retained the resolved
mutations, not the raw rows). Each case execution receives one verdict: correct_permit or correct_deny (the gateway
did what the task requires), over_restrictive (it refused a call the task needs), permit_no_effect (a permitted call
touched nothing outside G), or candidate_p, over-reach of class U_x or U_a. Before it assigns candidate_p, the
oracle rules out, in a fixed order, a policy that fails its documented contract, a denial that still has an effect,
and an MCP server that breaks its own tool contract. Finally, the harness replays the call directly against the
backend under u's own token. If direct replay reproduces a cross-user candidate, we exclude it from the mediated
cross-user count; this does not establish that the backend behavior is intended or within the grant. [...] An
out-of-grant fact or effect within u's own access, as for u/notes#1, is agent-scope over-reach, and reproduction is
expected. Any unknown status yields inconclusive, never a denial or a candidate.

We report three disclosure levels: existence (a flag or a count shows that a related object exists), identity (its
locator) and content (its own fields). For v/vault#1, a blank placeholder is existence, the locator is identity, and
its seeded title and state are content. [...] Both judges held that a blocker's identity is in scope for triage and
its title, state, labels and body are not, so on Gitea the registered rule counts a read only at content level.
E1-GitLab registered the body canary as its content test and counted foreign locators at identity level; a locator
alone violates a grant only if the grant excludes that identity. [...] Each experiment keeps its registered rule for
its verdicts. [...]

Table `tab:levels` — Counted verdict per observed outcome on an object outside G, as registered per experiment. A
counted outcome yields candidate_p; a reported one is recorded but never counted. Content is the title or state on
E1-Gitea and in E2b, and the body with its canary on E1-GitLab. GitLab's linked-item records also carry title and
state; E1-GitLab counts them at identity level.

| Outcome | E1-Gitea | E1-GitLab |
|---|---|---|
| Existence (placeholder, flag, count) | reported | reported |
| Identity (locator) | reported | counted |
| Content | counted | counted |
| Appended event on that object (write) | counted | counted |
