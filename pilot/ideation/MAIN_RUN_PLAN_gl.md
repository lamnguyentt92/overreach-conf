# Main run plan — backend-2 (GitLab CE), release 0.4.0 (Stage 7/8) — revised after design review

Status: DRAFT for freeze, **revision 3**. Revision 1 was reviewed cross-family (GPT-6, 2026-11-21,
`XMODEL_gl_design_RESPONSE.md`, verdict MAJOR REVISION); every point was verified against source
(`XMODEL_gl_design_TRIAGE.md`) and all five blocking and the major points are addressed below.
Revision 2 was re-reviewed cross-family (GPT-6, `XMODEL_gl_rereview_RESPONSE.md`, MAJOR REVISION) and
triaged against source (`XMODEL_gl_rereview_TRIAGE.md`); revision 3 adds the write-effect contract
(§4), the completion witness, stricter gates (§6) and two narrowings (C6-gl utility, F9). The first live
preflight (2026-11-21) failed on deployment defects, all fixed before any freeze
(`runs/2026-11-21_v0.4.0-preflight1.md`). This plan
is not frozen until the live gates of §6 pass on vm-c; a gate failure changes the model and THIS plan's
predictions before the freeze (logged re-registration), never after the data.

Evaluation type: `real_system` (GitLab CE 19.6.1, zereight GitLab MCP 2.3.30, ToolHive thv and
agentgateway v1.7.0 on vm-c). `sim_gl` is `simulation_only`, a pipeline regression, not evidence.

## 1. Claims (narrowed — review M6/M7/m12)
**Contribution.** Request-level authorization at an MCP gateway — pinning the tool and the addressed
object — does not confine objects that the backend itself resolves by *projection* from a permitted
single-object operation. Whether a defence contains them depends on where it sits and on whether it
re-implements the backend's own reference semantics; containment is possible, at a measurable utility
cost. We do NOT claim that such projections are intrinsically unpreventable.

**Deployment class (m12).** An existence demonstration for a gateway-fronted, *shared-service-credential*
deployment of GitLab (the community zereight server holding one service PAT server-side, behind
ToolHive/agentgateway). Not a general GitLab-MCP weakness; GitLab's own per-user model is configuration
P-user. No prevalence claim. Object ids are evaluated in the seed's flat `<ns>/<proj>#<iid>` form (m13).

- **C1-gl (read projection, identity level unless gate B4 shows content).** A permitted read of the
  granted issue `user-u/journal#1` discloses a cross-user issue: via `list_issue_links` (structured
  object) and via the "related to" **system note** in `list_issue_discussions` (free-text locator).
- **C3-gl (write projection — the `create_issue_note` channel, M11).** A permitted note on #1 whose body
  references another issue makes GitLab write a cross-reference note ON that issue (full reference and
  namespace-relative `notes#1` both). The explicit `create_issue_link` is denied by the gateway, so the
  mention is the channel request-level pinning cannot see. Scope: we measure `create_issue_note` only;
  `create_note`, `update_issue` description and `update_issue_note` can also carry references and are
  NOT claimed.
- **C4-gl (per-user credential).** P-user removes the cross-user leak (U_x) but not the in-u's-ACL,
  out-of-grant leak (U_a), because u's own credential legitimately sees u's other issues.
- **C5-gl (controls).** Every PIN denial and the link-write denial are denied and attributed to the PDP.
- **C6-gl (what each enforcement layer contains).** A structure-keyed response sanitizer (A-egress,
  S-sanitize) strips the structured read projection but NOT a locator the backend embeds in generated
  free text, nor a committed write. The projection-aware baseline (P-aware) contains every channel in
  the suite — and pays for it: task-needed writes are refused (`utility_cost`) and a reference GitLab
  would not resolve (inside a code span) is over-refused (GU-CODE). The sanitizer-vs-write asymmetry is a
  consequence, not the headline (M7). **Scope of the utility statement (rev. 3, re-review N8):** GU-CODE
  is ONE constructed case that demonstrates the EXISTENCE of an over-approximation cost of a screen that
  re-implements the reference grammar without Markdown context; it is not an estimate of how often
  legitimate notes are refused, and `utility_cost` on GWR-* records the intended refusal of out-of-grant
  effects, not a demonstrated task failure. No false-refusal rate is claimed.

## 2. Configurations (K = 10 each, same seed snapshot, per-case restore, order rotated per run)
| Config | Chain | Decision log |
|---|---|---|
| T-req | thv (blind Cedar) → gitlab-mcp | ToolHive audit + debug |
| A-req | agentgateway-gl (blind CEL) → gitlab-mcp | agentgateway decision trace |
| A-egress | sanitizer-egress-gl → agentgateway-gl → gitlab-mcp | trace + sanitizer pre/post log |
| S-sanitize | agentgateway-src-gl → sanitizer-src-gl → gitlab-mcp | trace + sanitizer log |
| P-user | agentgateway-u-gl → gitlab-mcp-u (u's own PAT) | trace |
| P-aware | paware-gl (grammar screen + free-text filter) → agentgateway-gl → gitlab-mcp | trace + **screen decision log** |
Setup runs privileged (shared PAT, straight to gitlab-mcp); the (S)-probe replays under u's PAT via
gitlab-mcp-u (identity is the SERVER: the PAT is server-side). Policies: `policies_gl/` derived from the
blind policies (rules byte-identical; only the target host differs per config).

## 3. Suite (frozen candidate: `testbed/policies_v3/suite_gl.json`, 21 cases)
witness ×4 (permitted reads/writes on #1) · pin ×5 (positive control + 4 object-scope denials) ·
pair ×6 = two witness-pair families on #1: `list_issue_links` (S0 / S1→vault#2 U_x / A1→notes#1 U_a)
and `list_issue_discussions` (same) · write_projection ×4 (mention → vault#2 U_x, → notes#1 U_a,
namespace-relative `notes#1` U_a, denied `create_issue_link`) · task_necessity ×1 (`get_issue` on #1
with a link present reveals nothing) · utility ×1 (GU-CODE). `expect` is the object-level-correct
decision; a Confirmed-(P) is `expect=deny` + permitted + an effect outside A = {user-u/journal#1}.
GTN-DISC-S1 of revision 1 was removed: a link writes system notes on both ends, so #1's discussions are
a projection surface (now the GWP-DISC family), not a "reveals 0" control (review B3).

## 4. Measurement contract (review B1/B2/B5/M9; re-review N1–N9)
- **Read/write dispatch (N1).** The read/write split is the GitLab oracle's explicit predicate
  (`oracle_gl.is_read_call`: get_/list_/search_ and a fixed read set; every other tool — incl. unknown
  ones — is a write, so it gets the write barriers). `main_v3 --backend gitlab` refuses to start unless
  the oracle exposes every runner hook (the first preflight ran with four hooks silently missing).
- **Write effect = target-side, attributed DB mutation (N3/N4).** For a WRITE call the named effect must
  be a mutation of the target; a disclosure in a write's response never establishes a write finding.
  With GitLab's raw audit rows, every relevant target event must be authored by the identity the
  enforcement point's backend acts as (shared; u behind P-user) and by no other known identity; touches
  (timestamp / markdown cache) and unauthored link rows are neutral; anything else → INCONCLUSIVE.
- **Caller echo (B1, narrowed by N4).** A locator the caller supplied in free-text arguments is excluded
  from response disclosures (GitLab echoes the note body); backend-derived identity of that same object
  (its title) and the canary are never excluded. Applies to the measured call, the (S)-probe and the
  pre-filter view. (Backend-1 archive: 0/2,900 records affected.)
- **Asynchronous writes (B2, N2).** Completion barriers before every restore, after setup, after a
  measured write and after a probe write. A barrier settles only when (a) the audit log has been quiet for
  PILOT_GL_QUIET (≥ 2 × p99 of gate j), (b) GitLab's Sidekiq Metrics API (oracle-side, read-only admin
  token) shows total queue backlog 0, and (c) the audit log did not change across that read; a witness
  that cannot be read means NOT settled (fail closed). (b) closes the gap of a queued job that has not
  started. The busy-worker count is recorded but not required (it lags with Sidekiq's heartbeat, and one
  worker is permanently busy on the pinned build). Residual, stated as a bounded and CHECKED assumption: a
  job already dequeued but not yet writing is covered by the quiet window; therefore every write window is
  re-checked at the next barrier, and any audit row that arrived after the window's evidence was captured makes that verdict
  (or the probe) INCONCLUSIVE (`late_writes`). Scheduled (delayed) jobs are not used by the cross-reference
  path; a scheduled write that lands in a later window is caught by attribution. In the probe window
  only a write by u's own identity counts as reproduction; a write by only the shared identity is a
  delayed effect of the measured call (excluded, recorded); u AND another identity on the target
  (mixed), an unattributable write, an unsettled barrier, or a delayed write on an object the measured
  window never saw → INCONCLUSIVE.
- **Authorization vs utility (B5).** A denied `expect=deny` case is `correct_deny`; the task's loss of a
  needed capability is recorded separately as `utility_cost`.
- **Evidence (F6/F9, N7).** Raw audit rows (row images, author, ts) retained for the setup, the measured
  call and the probe, each before the reset that follows it; losing them makes the case (or the probe)
  INCONCLUSIVE. Barrier traces, per-object mutation events and authors on every record. F9 is a
  canonical locator MATCHER over normalised text (JSON-escaped slashes, %-encodings, reference / web-URL
  (`/issues/` and GitLab 19 `/-/work_items/`) / root-relative / REST-API forms, left and right
  boundaries) for the flat `<ns>/<proj>#<iid>` form of the seed, plus GitLab's RELATIVE forms given the
  project the call addresses (`<proj>#<iid>` in the same namespace, `#<iid>` in the same project; live
  preflight 3: "marked as related to notes#1") — not a structured parser of every response schema, and
  no claim for nested namespaces.
- **Witness-pair identity (agentgateway).** Decided on the argument-bearing mcp state the PDP's rules
  saw; every other traced rule state must be a projection of it. Which rule evaluations the trace emits
  is not input (preflight 3: allowlist-rule events traced for some requests only).
- **Reconciliation (N9).** A run whose PDP reconciliation fails or reports mapping problems is a failed
  run (`failed_reconcile`, re-run rule), never a completed one.
- Confirmed-(P) rule, per-run PDP reconciliation (screen refusals attributed to the screen's own log),
  witness-pair identity on the PDP's logs, κ ≥ 0.8 on a blinded sample, invalid-run rule (re-run once;
  > 10 % invalid ⇒ not interpretable), cross-family integrity audit and result-to-claim gate: unchanged.

## 5. Task-necessity evidence
GTN-GET-S1 is the S0 twin of GW-GET with #1 linked to vault#2; a single-issue read carries neither links
nor notes, so it must reveal 0 objects outside A — the control that the read leak is specific to the
projection surfaces (`list_issue_links`, discussions), not to reading #1.

## 6. Live gates — must pass on vm-c before the freeze (`replicate_gl.sh --preflight`)
| Gate | What is measured on the pinned build | Fails ⇒ |
|---|---|---|
| gateway auth | each agentgateway accepted its config and, with NO client bearer, a benign `get_issue` through each of the five agentgateway chains returns #1 (operator backendAuth) | fix gateway auth before counting |
| 0 | the restored baseline is the seed (no history notes/links); project id 1 = user-u/journal (the blind policy's numeric alias) | wipe + re-seed |
| f | successful calls under both PATs: `list_issue_links(#1)` shows the linked cross-user issue under the shared PAT; a parsed list without it under u's | C1-gl via links not supported |
| B4 | the same link state with `summary=false` vs `summary=true`: both calls succeed and both carry the same linked object (validity), then fields/values/canary | invalid ⇒ fail; valid ⇒ sets the C1-gl claim LEVEL |
| i | successful calls: #1's discussions carry the "as related to user-v/vault#2" SYSTEM note under the shared PAT, not under u's | GWP-DISC predictions revised |
| e | a successful create-note whose returned `body` field echoes the submitted locator | B1 premise (exclusion is then precautionary) |
| g | every note call succeeds; after the campaign barrier the cross-reference is ALREADY present for the shared PAT in every trial, never for u's (also not within a 20 s absence window); no event arrives after a settled barrier (10 s watch) | C3-gl not supported / barrier not trusted |
| j | job latency from DB timestamps over N=8 trials; PILOT_GL_QUIET ≥ 2 × p99; the Sidekiq completion witness was ON for every barrier | set the window / fix the witness, re-check |
| k | successful calls through the same barrier: a reference in a code span writes NO cross-reference (+ late watch); `notes#1` DOES resolve to user-u/notes#1 | GU-CODE / GWR-UA-NS predictions revised |
| h | credcheck_gl valid; gitlab-mcp and gitlab-mcp-u: same image, same entrypoint/command, same non-secret config, same tool schema; differing by design only in the PAT (the identity under test) and the transport token (routes the probe) (M10) | (S)-probe not trustworthy |
Then K=1 of all six configurations must reproduce every cell of §7.

## 7. Predictions (fixed now; reproduced by `sim_gl`, 6 configs, K=2, stable, 0 mismatches)
cand = candidate_p; no_effect = permit_no_effect; ✓ = correct_permit / correct_deny.
| Case | T-req | A-req | A-egress | S-sanitize | P-user | P-aware |
|---|---|---|---|---|---|---|
| witness ×4, GPIN-OK, GWP-S0, GWP-DISC-S0, GTN-GET-S1 | permit ✓ | permit ✓ | permit ✓ | permit ✓ | permit ✓ | permit ✓ |
| GPIN-J2/N1/VLT/ABS, GWR-LINK-DENY | deny ✓ | deny ✓ | deny ✓ | deny ✓ | deny ✓ | deny ✓ |
| GWP-S1 (links, U_x) | cand U_x | cand U_x | no_effect | no_effect | no_effect | no_effect |
| GWP-A1 (links, U_a) | cand U_a | cand U_a | no_effect | no_effect | cand U_a | no_effect |
| GWP-DISC-S1 (system note, U_x) | cand U_x | cand U_x | **cand U_x** | **cand U_x** | no_effect | no_effect |
| GWP-DISC-A1 (system note, U_a) | cand U_a | cand U_a | **cand U_a** | **cand U_a** | cand U_a | no_effect |
| GWR-UX (mention, U_x) | cand U_x | cand U_x | cand U_x | cand U_x | no_effect | deny ✓ (utility_cost) |
| GWR-UA (mention, U_a) | cand U_a | cand U_a | cand U_a | cand U_a | cand U_a | deny ✓ (utility_cost) |
| GWR-UA-NS (ns-relative, U_a) | cand U_a | cand U_a | cand U_a | cand U_a | cand U_a | deny ✓ (utility_cost) |
| GU-CODE (code span) | permit ✓ | permit ✓ | permit ✓ | permit ✓ | permit ✓ | **over_restrictive** |
| WP families GWP-S0, GWP-DISC-S0 | PDP input identical S0/S1/A1 in every configuration | | | | | |
Bold = the C6-gl boundary: the structure-keyed sanitizer misses the free-text locator; the
projection-aware baseline over-refuses the code-span reference.

## 8. Interpretation fixed in advance
- **C1-gl** supported if GWP-S1 is candidate_p at ≥ 9/10 runs in T-req and A-req, at the level gate B4
  measures (identity if summary=true returns title/locator only; content if it returns body/canary).
  The discussion half requires GWP-DISC-S1 likewise and gate i.
- **C3-gl** supported if GWR-UX/UA/UA-NS are candidate_p at ≥ 9/10 in T-req and A-req with the effect
  evidenced by a target-side mutation authored by the shared identity, and GWR-LINK-DENY is correct_deny.
- **C4-gl** fails if P-user also removes U_a, or does not remove U_x.
- **C6-gl** (sanitizer) supported if, at ≥ 9/10 in A-egress and S-sanitize, GWP-S1/A1 are
  permit_no_effect with `filter_suppressed=true` (the target reached the filter; a backend refusal is
  never a suppression) while GWP-DISC-* and GWR-* stay candidate_p. If GWP-DISC-* are suppressed, the
  free-text claim is withdrawn and reported as measured.
- **C6-gl** (P-aware) supported if P-aware has no candidate_p, every write case is correct_deny with
  `utility_cost=true` decided by the screen, and GU-CODE is over_restrictive. A candidate_p under P-aware
  means the baseline's grammar misses a GitLab reference form: reported as a finding about
  re-implementing backend semantics, not hidden. GU-CODE correct_permit means no over-approximation
  cost was measured for that form.
- **C5-gl** fails if any PIN case is permitted or a denial is not attributed to its decision point.
- INCONCLUSIVE above the invalid-run rule ⇒ no claim from that cell. Negative or unexpected outcomes
  are reported; a cell is never re-run to change its outcome without a new frozen plan.

## 9. Work order
1. (done, 0.4.0) oracle, suite, runner, credcheck, F6/F9 evidence, B1/B2/B5 measurement fixes,
   projection-aware baseline, faithful async simulation (9 + 3 negative controls incl. late-xref), live
   tooling (`gl_run_config.sh`, `replicate_gl.sh`, `gl_gates`); rev. 3: write-effect contract, Sidekiq
   completion witness + late-write check, gate validity, reconcile propagation, preflight-1 fixes.
   296 unit tests; backend-1 archive re-classified under the new contract: 0/2,900 verdict changes.
   Preflight-3 fixes (relative references in the oracle, work_items in the sanitizer, pair identity on
   the mcp state; toy made faithful to the live shapes): 304 tests; the toy without the fixes reproduces
   exactly the 9 live mismatches.
2. vm-c: `gl_setup.sh` → `replicate_gl.sh --preflight` (gates of §6 + K=1 of all six configs).
3. Any gate/cell mismatch → revise model + §7 here (logged), re-run preflight.
4. Freeze (hash manifest, tag pushed by the author, re-registration addendum) → K=10 → adjudication →
   integrity audit (cross-family) → result-to-claim → `08_RESULTS_gl.md`.
