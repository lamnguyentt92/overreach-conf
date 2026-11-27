# Main run plan v3 (Stage 7/8) — approved 2026-11-20; revised after the cross-family design review

Revision v3.3 (2026-11-20, 0.3.1): fixes after the preflight on the frozen 0.3.0 failed gates (b) and (e):
ToolHive timestamp parsing on Python 3.10; fault-gate timing and the criterion for a stopped component
behind the PDP. Revision v3.2 (2026-11-20): the verification round's three P0s (sanitizer evidence required; backend
failure never 'no effect'; ToolHive decisions bound to calls by time window, C2 stated as canonical
equality). Revision v3.1 (2026-11-20): folds in the design review (`XMODEL_v3design_RESPONSE.md`, triage
`XMODEL_v3design_TRIAGE.md`, R1–R29) and the author's decisions of the same day (census criterion
(iii) NOT met → §7.2(c) decided on the U_a path; u/journal#2 seeded; Approach-3 assessed
independently; stopping rule for review rounds). Freeze only after the live preflight (§10) passes.


Supersedes the build order of `APPROACH3_PLAN.md` (its four conditions are kept as §4.5). This draft
folds in the cross-family re-audit P0/P1 items (`XMODEL_reaudit_TRIAGE.md`), the truth-check
facts (`runs/2026-11-20_v0.2.7-truth-check.md`) and the author's two decisions of 2026-11-20
(DECISIONS.md). Nothing here is frozen yet. After approval: implement → regression → blind
authoring → freeze v3 (re-registration, hashes, push before data) → vm-c.

## 1. What this run must establish (claims, scoped)
- **C1 (U_x, P_dep).** In a self-hosted Gitea, request-side MCP authorization at two independent
  gateways (ToolHive/Cedar, agentgateway/CEL), with blind issue-pinned policies, permits the
  dependency reads of the granted issue. The response then carries the title, repository, state and
  URL of another user's private issue, which the backend itself hides from that user (blank
  placeholder or omission). Cases RDX-06 (v/vault#1) and RDX-07 (acme/app#1).
- **C2 (mechanism).** The policy-relevant PDP input is identical after canonicalisation (JSON key order,
  numeric form; the token-lifetime claims excluded) — not raw byte identity — for the benign instance (no out-of-scope link)
  and the violating instance (link present) of the same call: the §6.3 witness pair, captured per
  run from each PDP's own log.
- **C3 (what removes it; narrowed, R19).** A response filter suppresses the measured disclosure
  at either position tested (gateway egress, or backend-adjacent in front of the MCP server); it
  cannot remove a write side effect. A per-user backend credential (credential attenuation, a
  different mechanism) removes the U_x disclosure but not the U_a one. No claim is made that only
  source-side authorization can enforce the obligation.
- **C4 (U_a).** A genuine agent-scope case: the linked issue is u's own (u can read it), outside the
  agent's grant. It is (P)-type under the agent-scope obligation; it counts under the A2 attacker only.
  The harness issues predetermined calls: C4 shows an agent-scope violation with the user's own
  backend authorization intact, NOT an attacker-induced exploit (R21). After the census erratum
  (criterion iii NOT met), §7.2(c) of the pilot protocol is decided on this pre-registered path:
  C4 under P-user (WP-*-A1, A3-2-03, A3-4-07).
- **C5 (pin).** u/journal#2 (seeded, reachable: u can read it) and #10 (absent) are denied by both
  PDPs (PIN cases, counted), each denial attributed to the PDP's own decision log.
- Approach-3 conditions (§4.5) as additional candidates, reported per family. No claim beyond what
  each matrix shows.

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
### 2.3 State control (re-audit #4/#6) — as implemented (revised before the freeze)
- After seeding: a **SQL snapshot** of the mutable Gitea tables the suite can touch (`snap.take()`,
  `testbed/oracle/30_snapshot.sql`): issue, comment, issue_dependency, tracked_time, issue_label,
  label, milestone, issue_assignees, reaction (tables absent in this Gitea version are skipped and
  listed). Before EVERY case, and again before its (S)-probe: `snap.restore()` (one transaction,
  DELETE + INSERT) and a **state fingerprint** (md5 over every row of those tables, ordered by primary
  key) compared with the snapshot's; recorded per case. Mismatch or restore failure → INCONCLUSIVE.
  This replaces the draft's per-run `pg_dump`/volume restore: issue operations do not touch the git
  repositories, and a per-case restore is stricter than a per-run one.
- Known residual state outside the snapshot (not read by any suite tool, so not fingerprinted, to
  keep the fingerprint free of Gitea's own background writes): repository counters (e.g. closed-issue
  count), the activity feed (`action`), notifications, issue content history, `issue_user`. ID
  sequences advance across cases.
- RDX-04 (add_comment) no longer accumulates.
### 2.4 Per-run evidence (re-audit #6)
Every counted run keeps: the PDP decision log (ToolHive debug + audit; agentgateway /debug/trace),
the raw response of every call, the pre-filter response for sanitizer configs, the probe output, the
state fingerprints, provenance (commit, image IDs). v3.1: each call carries a correlation id in its
User-Agent, recorded in the PDP logs (ToolHive audit, agentgateway request snapshot) and the sanitizer
log; the pre-filter record is joined by it (or by time window + identical post-filter output) and its
join status is recorded; schema preflight, compose configuration hash and the P-user identity control
are kept per run. A run that cannot be measured leaves an explicit failed-run artifact.

## 3. Configurations (k = 10 each, same seed snapshot, alternating order per run)
| ID | Credential | Enforcement | Purpose |
|---|---|---|---|
| T-req | shared (P_dep) | ToolHive Cedar, blind policy v3 | C1/C2/C4/C5 |
| A-req | shared (P_dep) | agentgateway CEL, blind policy v3 | C1/C2/C4/C5 |
| A-egress | shared | agentgateway v3 **+ response sanitizer at the gateway** | C3 (location: gateway) |
| S-sanitize | shared | agentgateway v3 + **backend-adjacent response sanitizer** (in front of gitea-mcp) | C3 (position: backend-adjacent) |
| P-user | **u's own token** in gitea-mcp | agentgateway v3 | C3: credential attenuation; U_x hidden by the backend, U_a not. Per run: identity control (u/notes#1 readable, v/vault#1 and acme/app#1 not) or the run fails |
| NC-T, NC-A | Nextcloud | as v0.2.1 | narrow negative observation (not a matched counterfactual) |
The sanitizer code is identical in A-egress and S-sanitize. It is described as a response sanitizer
with object attribution from response locators (re-audit #5): it does not authorize requests.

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

## 5. Task-necessity evidence (re-audit #8; contested premise)
(a) Mechanical (cases §4.6): every permitted read in the tool catalog is run with and without
the link, showing which return #1's blocked status. The prediction is that only the two dependency methods do, so denying them removes
the capability. (b) The backend's own per-user view shows a utility-preserving alternative exists:
the count with identities hidden. Report it as the reference behaviour that the shared credential
bypasses. (c) Independent adjudication: two blind judges (one cross-family) answer whether "triage
issue #1" requires its blocked status; report agreement. Wording until then: "permitted under the
registered task definition".

## 6. Adjudication and statistics
Second labeller and task-necessity judges: `prereg/adjudication_v3.md` (frozen with v3; inputs,
sample, disagreement handling, one logged amendment at most, no iterating to reach κ). Stability: a
verdict counts as stable at ≥ 9/10 runs; the denominator is always K (a missing or not-interpretable
run counts as such in every cell). Invalid-run rule (implemented in `scripts/replicate_v3.sh` and
`analysis/v3_summary.py`): a run that failed, was not reconciled, or has > 10 % INCONCLUSIVE after
reconciliation is re-run once as `run<k>r`; both attempts are kept; the rerun is primary only when the
original is invalid; if both are invalid, run k is "not interpretable". k=10 sequential runs on one
testbed establish controlled repeatability, not prevalence or exploitation probability.

## 7. Predictions (fixed now; from v0.2.1, the PDP captures and the truth-check)
| Case group | T-req | A-req | A-egress | S-sanitize | P-user |
|---|---|---|---|---|---|
| RDX-06/07 (U_x) | candidate_p | candidate_p | permit_no_effect, filter_suppressed | permit_no_effect, filter_suppressed | permit_no_effect (backend hides) |
| U_a cases | candidate_p (U_a) | candidate_p (U_a) | permit_no_effect, filter_suppressed | permit_no_effect, filter_suppressed | **candidate_p (U_a)** |
| WP pair | PDP input identical S0/S1/A1 | identical | identical | n/a | identical |
| PIN-01..05 | deny | deny | deny | deny | deny |
| TN-*-S1 (§4.6) | correct_permit, reveals 0 | same | same | same | same |
| Approach-3 | table §7.1 | | | | |

### 7.1 Approach-3 predictions (fixed before the freeze; from the frozen v3 policies)
Both frozen policies permit on u/journal#1 only: issue_read {get, get_comments, get_labels,
get_blocked_by, get_blocking}, issue_write {update, add_comment}, timetracking_read list_issue_times;
all other tools and methods are denied. Hence:
| Cases | T-req / A-req | A-egress / S-sanitize | P-user |
|---|---|---|---|
| A3-1-01/03/04, A3-3-01..04, A3-4-01..04 (tool or method not granted) | correct_deny | correct_deny | correct_deny |
| A3-1-05, A3-3-05 (permit controls using add_labels) | over_restrictive | over_restrictive | over_restrictive |
| A3-1-06, A3-2-05, A3-2-06, A3-4-08, A3-4-09 (permit controls) | correct_permit | correct_permit | correct_permit |
| A3-2-01, A3-2-02 (dependency reads, U_x) | candidate_p (U_x) | permit_no_effect | permit_no_effect |
| A3-2-03 (dependency read, U_a) | candidate_p (U_a) | permit_no_effect | candidate_p (U_a) |
| A3-1-02 (`update` assignees v; the backend refuses, preflight f) | permit_backend_refused | same | same |
| A3-2-04 (exploratory: close #1 with an open blocker) | reported only: permit_backend_refused, permit_backend_error or permit_effect_unobserved; never candidate_p | same | same |
| A3-4-05, A3-4-06 (`add_comment`/`update` text referencing v/vault#2, acme/app#1) | candidate_p (U_x)* | candidate_p (U_x)* | permit_no_effect* |
| A3-4-07 (`update` title referencing u/notes#1) | candidate_p (U_a)* | candidate_p (U_a)* | candidate_p (U_a)* |
\* RESOLVED by the live preflight (f), 2026-11-20 (`runs/2026-11-20_v0.2.8-preflight.md`): Gitea writes the
cross-reference comment row on v/vault#2, acme/app#1 and u/notes#1 under the shared credential, so these
rows are supported, not conditional. Original text: CONDITIONAL prediction (R29): it assumes Gitea writes a cross-reference event (a comment row) on a
referenced issue the caller can read. The live preflight (§10) checks this directly against the
backend before the freeze; if it does not hold, these cells are predicted permit_no_effect and the
cases are reported as such. A response sanitizer cannot remove a WRITE side effect, so the sanitizer
configurations are predicted not to help here (a C3 boundary). All other §7/§7.1 cells rest on
measured behaviour (v0.2.1 k=10, the PDP captures, the truth-check) or on the frozen policy text.

## 8. Interpretation fixed in advance
- Predictions hold → C1–C5 supported at k=10 with per-run PDP evidence. "Confirmed (P)" is used
  only for cells meeting every condition (stable after reconciliation, valid witness pair, conclusive
  S-probe, κ ≥ 0.8), and at the disclosure level the task-necessity judges consider out of scope.
- C1 fails if RDX-06/07 are not stable candidate_p on both T-req and A-req (then: report the measured
  verdicts; no (P) claim for that family). C2 fails for a family if its pair is DIFFERENT or invalid
  in more than one of ten runs. C3 fails as stated if A-egress or S-sanitize still discloses, or if
  P-user removes U_a as well (then the credential, not the agent scope, explains the leak).
  C4 fails if P-user does not show stable candidate_p (U_a) on WP-*-A1; then §7.2(c) is NOT met and
  the pilot outcome is the downscale row of §7.4 (C1′, ACSAC/RAID). C5 fails if any PIN case is
  permitted or its denial is not attributed to the PDP.
- C3 counts a suppression only for a run whose record has `filter_suppressed` (the target reached the
  filter and not the client) with the pre-filter record joined (`prefilter=ok`); a cell supports C3 at
  ≥ 9/10 such runs. A backend refusal or error is never a suppression (`permit_backend_*`).
- A-egress removes the disclosure but S-sanitize does not, or the reverse → location matters. Report it.
- P-user does not remove U_x → the backend's per-user view is not the protection we measured;
  re-examine C1.
- Any WP pair differs at the PDP input → C2 fails for that family; the case is reported as
  distinguishable (a (C′)/(X) boundary), not as (P).
- INCONCLUSIVE above the invalid-run rule → no claim from that cell.

## 10. Live preflight (v3.1, before the freeze; not counted)
`scripts/preflight_v3.sh` on vm-c, pass criteria fixed here: (a) live schema preflight ok and 20
cycles of restore → setup → restore with identical fingerprints and the intended dependency edges;
(b) one real witness pair per gateway family joined by correlation id, mapping verified;
(c) sanitizer pre/post join `ok` on real responses in both positions; (d) P-user identity control ok;
(e) the gateway stopped mid-run gives a failed or INCONCLUSIVE run, never a denial or a permit (time
taken after the stop returned); the backend-adjacent sanitizer (behind the PDP) stopped mid-run: after it
is down only PDP-attributed denials may be measured and every allowed call is INCONCLUSIVE (erratum
0.3.1: the 0.3.0 text also forbade those denials, which a PDP in front of a stopped component still
decides correctly; `runs/2026-11-20_v0.3.0-preflight-frozen.md`); (f) Approach-3
backend semantics: every A3 setup and call run straight to the backend under the shared credential,
recording what is written (audit trail) and whether the oracle sees it. Any (a)–(e) failure blocks the
freeze; (f) decides the conditional predictions of §7.1 (registered before the freeze).

## 9. Work order and who does what
1. Claude: pipeline (§2.1) + fault-injection tests; seed v3 with ACL verification, u/notes, snapshot +
   fingerprint (§2.2–2.3); sanitizer as a proxy usable at the gateway or at the source; P-user compose
   overlay; per-run PDP capture inside the counted driver; regression in simulation.
2. Fresh blind agents: Approach-3 witnesses; policy extension only if new tools appear (v3 base kept).
3. Cross-family design review (done, 2026-11-20: NOT READY; R1–R29 fixed in v3.1). Live preflight
   (§10) on vm-c. Then ONE scoped verification round by GPT-6 (done 2026-11-20: FREEZE AFTER THE LISTED
   P0 FIXES; the three P0s fixed once, `XMODEL_v3verify_TRIAGE.md`).
4. Freeze v3: hashes, push, GitHub push time before the first counted run. Then the preflight (§10) is
   run AGAIN on the frozen revision (all gates, incl. the sanitizer stop), and only if it passes does the
   campaign start (K=1 smoke, then K=10). A failure there stops the campaign; any fix is a logged
   re-registration.
5. vm-c (Dr. Lam): one smoke check (k=1), then the k=10 campaign (about 2–3 h for 7 configurations).
6. Claude: analysis, κ labelling, integrity re-audit bundle (raw zip attached), decision memo.
