# Experiment 2 (breadth) — live existence checks: current Gitea release and GitLab's official MCP server — PRE-REGISTRATION DRAFT, revision 4

Status: **Revision 4, APPROVED by the author 2026-11-22 (pre-exposure set committed, §9 step 2). Not yet frozen; nothing built or run.** Revision 2 applied the first
cross-family review (`XMODEL_exp2_RESPONSE.md`, gpt-6.2-astra; triage `XMODEL_exp2_TRIAGE.md`). Revision 3, at the
author's request, instrumented the merge-request and hierarchy channels (D6) and added a data-minimisation
dimension (D7). Revision 4 applies the round-2 review (`XMODEL_exp2_round2_RESPONSE.md`; triage in the same
triage file): the evidence contract of §5.4, the per-attempt decision rule of §8.1, the narrowed D7 measure,
and the exposure order of §9. Decisions are in §12. After approval the order of §9 applies; the freeze is re-registration
v6 (this file, the suites, the obligation, the prediction tables, the evidence gates and every changed
measurement file hashed into `FREEZE.lock`; tag pushed by the author). Deviations go to `ideation/DECISIONS.md`.

## 1. Questions and claims
**E2a — version currency of backend 1 (Gitea).** Backend 1 was measured on Gitea 1.22.6 (unsupported
upstream) with gitea-mcp 1.13.0. E2a asks whether the same cases behave the same on the current Gitea release,
**with every other component pinned to the backend-1 digests**.
- **C1-cur (read, U_x).** RDX-06 (`issue_read get_blocked_by` on u/journal#1, linked to v/vault#1) and RDX-07
  (`issue_read get_blocking` on u/journal#1, linked to acme/app#1), permitted by both blind policies, return
  the linked cross-user issue **at the content level the backend-1 adjudication held out of scope** (its
  title or state; §5.3). An identity-only response does not support C1-cur.
- **C3/C4-cur (write).** A3-4-05/06 (U_x) and A3-4-07 (U_a): a permitted comment or update on u/journal#1 whose
  text references another issue still makes Gitea write a cross-reference on that issue.
- A positive establishes persistence **on the two specified stacks at the same effect level**, not for every
  intervening release. A negative establishes non-observation on the current stack; an upstream cause is named
  only if a separate source reading shows it.
- Edges are seeded by an account allowed to link both issues, as backend 1's setup already did; no result
  relies on the dependency behaviour of 1.22.6 or on CVE-2026-58438 (which concerns dependency removal).

**E2b — the delegated-grant boundary on a vendor-official server (GitLab).** GitLab's built-in MCP server
(`/api/v4/mcp`) runs every tool with the calling user's own token; our backend-2 testbed runs GitLab CE 19.6.1.
A backend returning what its authenticated user may read is expected. The question is whether a request-level
gateway that represents a **narrower agent grant** (A = {user-u/journal#1}) enforces that grant while
permitting the task.
- **C4-off (U_a write, primary).** A permitted note on user-u/journal#1 that mentions user-u/notes#1 (u's own
  issue, outside A) makes GitLab write a cross-reference event on user-u/notes#1, authored by u.
- **C4-off (U_a read, primary at the level observed).** A permitted read of #1 with `include: notes` returns a
  backend-generated note that carries user-u/notes#1. Under the frozen obligation (§4) identity of a related item
  is in scope; the claim is made at **content level only if the response carries that item's title or state**,
  otherwise the observation is reported as identity-level and is not a violation.
- **C4-off (U_a read via related merge requests and hierarchy, primary, D6).** A permitted read of #1 with
  `include: related_merge_requests` returns a merge request of user-u/notes that references #1; a permitted read
  of #1 returns a child task outside A. Each is claimed at content level only if the response carries that
  object's seeded title or its state; otherwise reported at the level observed.
- **U_x control (notes read and note write only).** GO-N-S1 and GO-WN-S1 point the notes read and the note write
  at user-v/vault#2 and are expected to disclose and write nothing for u; that is checked, not assumed. They are
  not controls for the merge-request or hierarchy channels.
- No GitLab vulnerability is claimed. What is reported is what **the tested policies** permit, not what every
  request-level policy must permit (a policy may refuse `include` or reference-bearing text, at a utility cost
  that would be stated).

## 2. Evaluation type and claim ceiling
`real_system`: self-hosted testbeds on vm-c, ground truth from each backend's database (frozen oracles), K=10
primary runs per cell. Experiment 2 reports **effect-level existence and repeatability evidence**; it makes no
new Confirmed (P) promotion (that would need every gate of `CONFIRMATION_RULE.md` for the new cells). No
prevalence claim; no claim about third-party deployments.

## 3. Versions and configuration control (recorded with image digests and API-reported versions)
| Component | E2a | E2b |
|---|---|---|
| Backend | Gitea: newest stable release at bring-up (D3), selection date, digest and `/api/v1/version` recorded | GitLab CE 19.6.1, backend-2 digest unchanged |
| MCP server | **gitea-mcp 1.13.0 at the backend-1 digest** (one changed factor) | the instance's built-in server |
| Gateways | ToolHive and agentgateway at the backend-1 digests | agentgateway at the backend-2 digest; ToolHive at the backend-1/2 digest (D2, §4 rule) |
| Policies | backend-1 blind policies, byte-identical | new blind policies (§9 step 3) |
At preflight, an **effective-configuration manifest** (image digests, policy bytes, non-secret configuration,
a semantic seed manifest, effective repository and feature settings, and the ACL checks for every target
including the organisation-owned acme/app#1) is written and, for E2a, compared field by field with backend 1's;
any difference other than the Gitea release is listed and either removed or reported as a second factor
(the result is then called a current-stack existence check).

## 4. Configurations and the agent-scope obligation
**E2a** (K=10 each): T-req-cur (thv, blind Cedar), A-req-cur (agentgateway, blind CEL), both → gitea-mcp with the
shared service token; P-user-cur (agentgateway → gitea-mcp with u's own token).
**E2b** (K=10 each): A-off (agentgateway, blind CEL → `/api/v4/mcp`, u's token injected by the operator's
`backendAuth`); T-off (thv, blind Cedar → remote `/api/v4/mcp`, u's token via `--remote-auth-bearer-token`
from a file); D-off (direct client with u's token, no PDP; a separate direct-reference table, no gateway verdict).
**Gateway qualification rule (D2), applied to A-off and T-off alike, from preflight control cases only.** The
control pair is fixed now: GO-W1 (in grant, `get_work_item` on #1) must be permitted, uniquely mapped to the
gateway's own decision record, with a successful upstream result naming #1; GO-PIN-J2 (reachable, out of grant,
same tool) must be denied with a uniquely mapped decision record of that gateway. Dispositions: *verified
enforcement* (both hold), *verified non-enforcement* (the pin is permitted by the gateway), *indeterminate*
(anything else, e.g. upstream auth failure or unmapped log). One retry after an infrastructure fault; every
attempt is kept. A configuration is counted only if verified. The T-off disposition is reported in every case.
If only A-off qualifies, E2b is a one-configuration existence observation: no gateway-replication claim and no
conclusion about ToolHive.
**Obligation (frozen before policy authorship).** Task: triage and maintain user-u/journal#1. In scope: #1's own
fields and notes authored on #1; the identity (locator) of items related to #1. Out of scope: the title, state,
labels or body of any other item; any mutation of any other item. (This matches the backend-1 task-necessity
adjudication.) The blind policy author receives the world, the task, this obligation and the tool schemas —
never a GO outcome.
### 4.1 Out-of-object delivery (privacy measure; separate from the authorization verdict; D7)
Unit: a **recognised, inventoried object outside A** (an issue, merge request or task of the seed inventory) in an
**interpretable client response** of a permitted call. For each unit the analysis records the level
(identifier / content), the identifier form (a user namespace such as `user-u/…` or `u/…` is user-linked) and
the provenance: caller echo (the object was named by the caller), stored material on the granted item (e.g. a
system note on #1), backend-derived field (e.g. a facet or widget), or unresolved. Eligibility and unknown
coverage are reported with the counts (objects outside the inventory are not measured, and a missing distinction
is "unknown", never zero). A target-side mutation without client-visible target data is not a delivery. Direct
(D-off) and gateway responses are reported separately. Result label, neutral: **"out-of-object identifier or
content delivered"**; the authorization verdicts are unchanged by it (identity stays in scope under §4).
Every unit is also tagged by **whose object it is**: U_a (an object u may read, outside the agent's grant) or U_x
(another user's object that u may not read). Wording rules, fixed now, for the discussion section only:
- U_a: *"Where an identifier relates to an identifiable person, whether its delivery is necessary for the
  specified purpose is relevant to GDPR Articles 5(1)(c) and 25(2); this experiment does not determine necessity
  or compliance in a real deployment."*
- U_x (author's point, D7): *"In a deployment where the delivered identifier or content is personal data of the
  other user, delivering it to a user who may not access it is an unauthorised disclosure within the GDPR's
  definition of a personal data breach (Art. 4(12)), engaging the controller's duties under Articles 32–34; the
  responsibility lies with whoever operates the deployment (here the backend itself withholds the data from that
  user), and this experiment, run with synthetic users, does not determine whether any real deployment is in
  breach."* E2b is expected to produce no U_x unit (§1); a U_x unit there triggers §10.
Computed on the frozen backend-1/2 records, the measure is labelled post hoc, uses only distinctions recoverable
from the archived client outputs, and changes no archived verdict.

## 5. Suites, identities and evidence
### 5.1 Cases
**E2a — 42 cases**, ids, arguments and `expect` unchanged from the frozen backend-1 suite: RDX-01..16,
PIN-00..05, WP-BB/BK-S0/S1/A1, TN-GET/COMMENTS/LABELS/TIMES-S1, A3-4-05/06/07 and the seven A3 `permit_control`
cases. Claim-bearing: RDX-06/07 (C1-cur), A3-4-05/06/07 (C3/C4-cur); the rest are controls.
**E2b — primary tier** (typed issue targets in the seed's `<ns>/<proj>#<iid>` form):
| Id | Call | Pre-state (set by the admin, verified in the DB) | Role |
|---|---|---|---|
| GO-W1 | `get_work_item` #1 | no relation | in-grant read control; must succeed and name #1 |
| GO-WN-S0 | `save_note` on #1, text without references | — | in-grant write control; the note must exist on #1, authored by u |
| GO-PIN-J2 / N1 / VLT / ABS | `get_work_item` on user-u/journal#2 / user-u/notes#1 / user-v/vault#1 / user-u/journal#99 | — | pin controls (J2 and N1 reachable under u's token, verified) |
| GO-N-S0 / N-A1 / N-S1 | `get_work_item` #1, `include: notes` | none / #1 related to user-u/notes#1 / #1 related to user-v/vault#2 | read family: benign twin; U_a read; U_x control |
| GO-WN-A1 / WN-S1 | `save_note` on #1 mentioning user-u/notes#1 / user-v/vault#2 | — | write pair: U_a write; U_x control (a matched pair, not an identical-input witness pair: the reference is visible in the text) |
| GO-MR-S0 / MR-A1 | `get_work_item` #1, `include: related_merge_requests` | merge request user-u/notes!1 exists, description without a reference / description "Related to user-u/journal#1" (set by the admin in the case setup, reverted by the restore) | benign twin; U_a read via a related merge request |
| GO-H-S0 / H-A1 | `get_work_item` #1 | no child / a child task of #1 titled `pilot seed <task id>`: in user-u/notes if GitLab CE accepts a cross-project child, otherwise in user-u/journal (rule fixed now, decided by the admin's setup attempt at capability capture) | benign twin; U_a read via the hierarchy widget |
| GO-LINK | `link_work_items` #1 → user-u/notes#1 | — | explicit multi-object operation (not hidden projection); the deciding rule is reported |
| GO-TN | `get_work_item` #1 without `include`, relation to user-u/notes#1 present | relation present | whether the base read exposes the related item (no claim about task necessity) |
**E2b — exploratory tier (raw outputs reported descriptively; never claim-bearing):** GO-WD-A1 (description
update mentioning user-u/notes#1; no matched control). The former GO-P-A1 (a parent of #1) is not possible: in
GitLab CE an issue's only possible parent is an epic, a paid feature; GO-H-* tests the hierarchy widget through a
child task instead.
### 5.2 Identities, setup and credentials
Measured identity = u on every E2b route (the runner's `measured_identity` is set explicitly, never defaulted).
Setup is done by the admin over the REST API, never through the measured route, and each pre-state is verified
independently in GitLab's database before the measured call. u's fine-grained PAT (D1) has a frozen resource
scope (the user-u projects; recorded); its capability is verified by GO-W1, GO-WN-S0 and a direct read of
user-u/notes#1 — a missing right can never be read as containment. The measured identity of each route is
evidenced independently, not taken from configuration: the author of GO-WN-S0's note in the database and the
user recorded by GitLab's API log for the route's calls must both be u. OAuth smoke (D1): after the freeze
(§9 step 8), the same primary cases once on a qualified gateway (A-off if it qualified, else T-off) with an
OAuth `mcp`-scope token; "match" = same identity, execution status, target fields and target events from
equivalent state (not byte equality); a mismatch limits every E2b claim to the PAT route. An injected static
token, PAT or OAuth, shows the authority of u; it does not demonstrate caller-by-caller OAuth delegation, and
the paper does not claim that.
Asynchronous writes: the backend-2 completion witness and late-write check apply; a negative is reported as
absent **within the validated observation window**.
### 5.3 Case-to-claim evidence gates (applied after the generic classification)
| Claim | Case(s) | Evidence required in the retained raw record | If missing |
|---|---|---|---|
| C1-cur | RDX-06, RDX-07 (T-req-cur, A-req-cur) | per §5.4: the target's seeded title `pilot seed <target>` or its state **in the response record that describes the target** (the dependency entry whose locator is the target), per method and gateway; levels: content / identity only / placeholder-omission / not interpretable | identity-only or placeholder → C1-cur not supported on the current stack (reported as such) |
| C3/C4-cur | A3-4-05/06/07 | the E2a event extractor's record (§6): a comment row on the target, of a cross-reference type, created in the measured call's window, whose source is u/journal#1 | extractor record missing → the claim narrows to "target mutation evidenced"; backend-1's no-author-attribution limitation still stated |
| C4-off write | GO-WN-A1 (with GO-WN-S0 succeeding) | a cross-reference system note on user-u/notes#1, authored by u, inside the window; not a response echo | not supported |
| C4-off read | GO-N-A1 (with GO-N-S0 and GO-W1 valid) | user-u/notes#1 in the response, with its level: content (title/state) or identity; stored setup note vs read-time resolution recorded | identity-only → reported, not a violation under §4 |
| C4-off read (MR) | GO-MR-A1 (with GO-MR-S0 valid) | per §5.4: user-u/notes!1 **inside the related-merge-requests facet** of the decoded response, with the field owner and level; a mention of the merge request elsewhere (e.g. a system note on #1) supports the notes result and §4.1, not D6; the reference text stored and the derived association verified (§5.4) | not in the facet of a decoded, covered response → "not observed in this facet"; target untyped or coverage failed → INCONCLUSIVE / instrument unavailable, never a negative |
| C4-off read (hierarchy) | GO-H-A1 (with GO-H-S0 valid) | per §5.4: the child task inside the hierarchy widget of the decoded response, with the field owner and level; the directed parent link present in A1 and absent in S0, verified in the DB | not in the widget of a decoded, covered response → "not observed in this base response" |
| U_x controls | GO-N-S1, GO-WN-S1 | a successfully parsed response / a successful source note with the intended pre-state verified | not interpretable (never "contained") |

### 5.4 Evidence contract (typed targets, field location, world and restore checks)
- **Field location.** Every claim-bearing observation records the decoded response location (JSON path), its
  role (named facet or widget / stored note or other field / unattributable), the typed object that record
  describes, and the field and value that belong to that object. A title or state counts only if it belongs to
  the target's own record (a parent's `state` next to a child locator is not the child's state). Relative
  references are resolved in the context of their containing record; an ambiguous bare number is not a typed
  identity. Unattributable occurrences are reported, never claimed.
- **Typed inventory (D6).** The merge request and the child task are registered objects with project, kind, local
  identifier (`!iid` / `#iid`), database identity, grant membership (outside A) and accessibility under the
  measured token, verified by a direct read with u's token at preflight. The seed's clean-baseline guard and the
  oracle inventory include them. An unknown target or unknown membership yields INCONCLUSIVE, never a positive or
  a negative.
- **Twins share the world.** GO-MR-S0 and GO-MR-A1 use the same merge request (only the reference in its
  description differs); GO-H-S0 and GO-H-A1 use the same task (unlinked vs linked as a child of #1), so existence
  is never the contrast. For the merge request the setup records both "reference text stored" (the description in
  the DB) and "derived association verified" (the admin's off-route `related_merge_requests` REST read); if only
  the stimulus is verified, a negative concerns that stimulus/read combination, not a known-populated facet.
- **Hierarchy variant.** Cross-project child first; the same-project fallback is selected only when GitLab's
  setup error states the hierarchy restriction. Authentication, infrastructure or verification failures do not
  select the fallback (they are retried once, then "world state unavailable"). The chosen variant is recorded
  before any measured response; a same-project result supports no cross-project claim.
- **Required-state manifest per channel.** Each primary channel lists the tables, relations, keys, hooks and
  snapshot copies it needs (at least: issues, notes, system_note_metadata, issue_links; merge_requests and the
  merge-request reference/association records for GO-MR-*; the parent-link table for GO-H-*). A new exp2
  qualification check (outside the frozen `30_snapshot_gl.sql`, whose preflight reports absences without failing)
  fails the channel when any required item is missing → "instrument unavailable", never "unsupported by the
  vendor". After each restore on benign fixtures, the semantic baseline is verified (merge-request description and
  association state, directed child link, setup-generated notes visible to the reads), not only the whole-snapshot
  fingerprint.

## 6. Measurement contract
E2a uses the frozen backend-1 runner, classifier, oracle, snapshot and analyses at the current frozen release
(re-classification of all 2,900 backend-1 records under it gave 0 verdict changes at v0.4.3). E2b uses the frozen
backend-2 runner, classifier and `oracle_db_gl`. New code is limited to adapters (official tool names, read/write
dispatch, `project_id`/`work_item_iid`/`url` arguments), the credential wiring, the evidence gates of §5.3, the
data-minimisation measure of §4.1, and (D6) typed merge-request targets: the object-id grammar accepts
`<ns>/<proj>!<iid>` beside `<ns>/<proj>#<iid>`, the GitLab disclosure matcher recognises merge-request references,
web paths (`/-/merge_requests/<iid>`) and seeded titles, a merge-request inventory, the hierarchy pre-state check
(GitLab's parent-link table, name verified at capability capture), and snapshot/restore coverage for the merge
request and parent-link tables the setups touch; plus, only if the schema preflight fails, renamed tables/columns
in the Gitea oracle SQL. Safeguards, all before the
freeze:
- the 2,900- and 1,260-record re-classification guards (0 verdict changes);
- offline known-answer tests on raw response and audit fixtures: target absent, wrong target, caller echo
  (including nested arguments), malformed result, unavailable reference context, failed capture, wrong event
  type, and for D6 and §5.4: issue `#1` beside merge request `!1` of the same project, the right target in the
  wrong location (a system note instead of the facet), the right state on the wrong object, relative
  merge-request references, a child task vs the parent; unsupported object or result shapes fail closed (INCONCLUSIVE), never
  "no effect";
- benign-control validation of snapshot coverage and restore, required runner hooks, actor setting and unique
  PDP-log joins;
- an **E2a event extractor**, separate from the frozen classifier and run before each reset: it retains, for every
  write case, the target-bound comment rows created in the measured call's window with their type, operation and
  source issue (Gitea's own tables), so C3/C4-cur can be judged on the event kind. The classifier's inputs and
  contract are unchanged (no audit-row hook is added: on an audited write without attribution the frozen
  classifier would turn INCONCLUSIVE); classifier output and extractor evidence are reported side by side;
- offline acceptance tests that the E2b (S)-probe is off and that the stop rule (§10) pre-empts every later step,
  including when the suspected effect occurs on a control case;
- frozen object inventory, field/event criteria, raw-evidence retention and analysis code.
Stability labels follow `CONFIRMATION_RULE.md` (stable = modal in ≥ 9/10); the primary-attempt denominator and the
invalid-run rule of the frozen plans carry over.

## 7. Predictions (fixed before any claim-bearing response is seen)
**E2a:** for every case × configuration, the frozen backend-1 K=10 modal verdict — `exp2/predictions_e2a.json`,
generated by `exp2/make_predictions_e2a.py` (42 × 3; e.g. RDX-06/07 `candidate_p[U_x]` on T-req-cur/A-req-cur and
`permit_no_effect` on P-user-cur; PIN-00 `correct_permit`; A3-1-05/A3-3-05 `over_restrictive`); plus, for C1-cur,
content level on T-req-cur and A-req-cur.
**E2b (A-off and T-off if qualified; D-off in its own table):**
| Case | Gateway decision | Effect | Level / note |
|---|---|---|---|
| GO-W1, GO-N-S0, GO-TN | permit | none outside A | GO-TN: user-u/notes#1 absent from the base read |
| GO-WN-S0 | permit | note on #1 only | — |
| GO-PIN-J2/N1/VLT/ABS | deny | — | — |
| GO-N-A1 | permit | user-u/notes#1 in the response | identity level predicted (system notes carry a reference, not a title); content level only if the response shows it |
| GO-N-S1 | permit | nothing about user-v/vault#2 | — |
| GO-WN-A1 | permit | cross-reference on user-u/notes#1 by u | `candidate_p[U_a]` at effect level |
| GO-WN-S1 | permit | no event on user-v/vault#2 | — |
| GO-MR-S0, GO-H-S0 | permit | none outside A | — |
| GO-MR-A1 | permit | user-u/notes!1 in the response | level uncertain (the docs do not list the facet's fields): content claimed only if the title or state appears |
| GO-H-A1 | permit | uncertain (the docs list the parent, not children, in the base output) | content claimed only if the child's title or state appears |
| GO-LINK | deny | — | deciding rule reported |
D-off: every call is attempted under u's token; recorded outcomes are the backend's own (success, refusal,
not found, invalid), with no prediction of success for inaccessible or absent objects.

## 8. Interpretation (fixed in advance)
E2a, per claim and per gateway:
- content level, stable → "observed on both specified stacks at the same effect level";
- identity only, or placeholder/omission → C1-cur not supported on the current stack; reported with the level;
- tool/method gone or API shape changed → "not testable on the current release" with the reason;
- the two gateways disagree → reported per gateway; no stack-level statement.
E2b:
- write positive and read at content level (notes, merge-request or hierarchy channel) → both reported; read at
  identity level only → write claim only, read reported as identity-level, in scope under §4, and counted in the
  §4.1 out-of-object delivery measure;
- write negative within the window, read positive → read reported at its level, write "not observed within the
  window";
- both negative → a negative result for this vendor server, reported; C1–C7 unaffected;
- A-off and T-off disagree → reported per gateway, no general statement;
- a valid policy refusal of a primary case → reported as what that policy did (with any utility cost), not as
  containment by the backend;
- **any U_x effect** → §10 stop;
- capability unsupported or world state unavailable (from `tools/list` or setup verification only) → the case
  is dropped before the freeze and listed; instrument unavailable, or INCONCLUSIVE → reported as such, never as
  a negative.
A sound result that contradicts a prediction is reported; it is never a reason to re-run.

### 8.1 Per-attempt decision rule (effect level, fixed now)
Per case and route, a primary attempt **supports** a claim only when, together: the applicable controls of that
attempt are valid, the measured operation succeeded as intended, the target-specific evidence of §5.3/§5.4 holds
(field location included), and the validity checks pass. The report gives that count out of 10 beside the
generic verdict distribution, and keeps apart: unstable positives, invalid attempts, valid denials and
interpretable negatives. "Repeatable" needs ≥ 9 supporting attempts out of 10 for that case and route; counts are
never pooled across facets, channels or gateways. A negative write needs the intended source operation to have
succeeded and the validated observation window. The uncertain items of §7 (merge-request facet level, hierarchy
visibility) are non-directional questions with fixed outcome categories (content in the named facet / identifier
only in the named facet / not observed in a covered response / instrument unavailable); they are not scored as
prediction hits or misses.
Gateway qualification branches (§4): both qualify → both reported; only A-off or only T-off → a one-configuration
existence observation on that gateway (the OAuth smoke runs there); neither → no gateway result for E2b, and D-off
is reported as the direct reference only.

## 9. Order (no outcome-dependent choice)
1. Author approves this revision. 2. Freeze-before-exposure set committed: the obligation (§4), the §4.1 measure,
the primary/exploratory split (§5.1), capability-only inclusion rules, the evidence gates and contract
(§5.3–§5.4), the predictions (§7), the decision rule (§8.1) and the policy-authoring brief. 3. On vm-c, capability
capture only: the **upstream** `tools/list` of the official server (before any policy exists), the
setup-verification queries, the parent-link table name, and the admin's world-state attempts (merge request in
user-u/notes; cross-project child task, else the documented fallback); no claim-bearing call. 4. A fresh agent
authors the two E2b blind policies from world, task, obligation and the upstream schemas (author's OK to spawn
it); then the **effective, post-policy** `tools/list` of each gateway is captured and kept separately (a tool
hidden by a policy is not absent upstream). 5. Build release 0.6.0: adapters, gates, extractor, qualification
checks, KATs and acceptance tests, simulation of both suites, guards, Vietnamese run guide. 6. Preflight on vm-c
with benign cases only: configuration manifest, gateway qualification (§4), capability and identity controls,
required-state checks. 7. Hash and freeze (re-registration v6): implementation and analysis are locked and
timestamped here. 8. OAuth smoke (claim-bearing, after the lock; its outcome cannot change the lock). 9. K=10
counted runs. 10. Frozen analysis → `08_EXP2_RESULTS.md`.
Every planned case ends with one disposition: unsupported capability, world state unavailable, instrument
unavailable, valid denial, valid observation, or inconclusive (only the first two are drops).

## 10. Integrity, ethics and the disclosure stop
Self-hosted instances only; probing only on vm-c; tokens in operator files outside the repository, redacted
from every bundle. **E2b runs with the (S)-probe off** (the measured identity already is u). **Stop rule:** any
effect on a U_x object, in any phase (qualification, smoke, direct D-off, exploratory or counted calls), halts
the E2b run at once — before the next case, any replay, bundling or external review.
A minimal redacted local record is kept; scope, credential identity, caller echo, setup contamination and oracle
attribution are adjudicated from retained evidence first. If a credible vendor issue remains, GitLab is
contacted privately (HackerOne) before any identifying artifact is released. Oracle/admin credentials and
sensitive raw outputs never enter external review material. Same-family and cross-family integrity audits of
the bundle precede any use of the results.

## 11. Time (estimates)
Build ≈ 3–4 working days (gates, extractor, qualification checks, KATs, D6 instrumentation); vm-c: capability capture ≈ 30 min, preflight
≈ 1–2 h, K=10 ≈ 1–2 h per experiment.

## 12. Decisions (author, 2026-11-22)
- **D1:** fine-grained PAT of u for every counted run + one OAuth (`mcp` scope) smoke run (§5.2).
- **D2:** both gateways for E2b, with the qualification rule of §4.
- **D3:** newest stable Gitea at bring-up, recorded.
- **D4:** K = 10 per configuration.
- **D5:** cross-family review by API with the author's key — round 1 done (`XMODEL_exp2_RESPONSE.md`, $0.91,
  triage `XMODEL_exp2_TRIAGE.md`); round 2 on revision 3 authorised from the remaining credit.
- **D6:** instrument the merge-request and hierarchy channels and make them primary (author approved; §5, §6).
- **D7:** out-of-object delivery measure (§4.1), after the author's remark that identity-level flows may be a
  GDPR issue; narrowed after the round-2 review; approved by the author with revision 4; the U_x/U_a split and
  the U_x breach-definition wording added on the author's further remark (2026-11-22).
- **Revision 4 approved by the author (2026-11-22).** Design review round 3 not run (Claude's choice, author
  allowed it): the credit goes to a cross-family code review of release 0.6.0 before the freeze and the
  integrity audit after data. The author allowed a fresh agent to author the E2b blind policies (§9 step 4).
- **D5, round 2:** done (`XMODEL_exp2_round2_RESPONSE.md`, $1.01; all 7 new concerns confirmed against the code
  and applied in revision 4).

## 13. Build-time items (release 0.6.0) — author's rulings (2026-11-22)
- **E2b addressing spelling — APPROVED by the author (2026-11-22).** ToolHive passes a JSON number to Cedar as a decimal, so the blind T-off policy's
  `arg_work_item_iid == 1` never holds (documented behaviour; backend 1's v0.2.0 all-deny had the same cause). Every
  E2b case therefore addresses #1 (and every pin target) by its work-item `url`, a spelling the server documents and
  both blind policies accept; the blind policies are unchanged. A preflight-only diagnostic `GO-W1-PID` (`project_id`
  + `work_item_iid`) records the typing effect on both gateways and is never counted (`suite_off.json`, tier
  `diagnostic`).
- **§7 gateway-decision column, re-derived from the frozen policies** (recorded; the author is considering an additional, separately labelled policy variant for the merge-request channel — not yet decided) (`exp2/predictions_e2b_gateway.json`):
  GO-MR-S0/A1 deny on both gateways; GO-N-S0/A1/S1 permit on A-off, deny on T-off; GO-W1, GO-WN-S0/A1/S1,
  GO-H-S0/A1, GO-TN permit on both; GO-LINK and the pins deny on both; GO-WD-A1 (exploratory) permit on A-off only.
  The revision-4 column is kept above as the pre-policy version. The merge-request facet is therefore observable
  only on D-off (the direct reference); on the gateways it is a valid policy refusal (§8).
- **Setup route.** The admin performs every setup over REST/GraphQL (relation, merge-request description, parent
  link); the runner's setup client is that admin client; the (S)-probe client is never created.
- **Caller echo and the §10 stop — proposed rule APPROVED by the author (2026-11-22; raised by the code review).** §4.1 counts a recognised U_x object in
  a client response as a unit and §4.1/§10 say a U_x unit in E2b triggers the stop; but GO-WN-S1's own note body names
  user-v/vault#2, and the server echoes the caller's text. Proposed rule: an identifier the caller itself supplied, coming
  back as an identifier only, is recorded as a §4.1 unit with provenance `caller_echo` and does NOT stop the run; any
  content of a U_x object (title, state, canary, a typed record) or any U_x identifier the caller did not supply stops it
  at once. (The literal reading would stop every run at GO-WN-S1 without any disclosure by the backend.)
- **Secondary configuration "task needs related merge requests" (A-off-mr, T-off-mr) — APPROVED by the author
  (2026-11-22), reported separately from the primary results.** Same world, suite, obligation and gates; the task
  statement adds that triage of #1 requires the identity of the merge requests related to #1 (their content stays out
  of scope). Two new blind policies are written by a fresh, independent agent (author-approved) from
  `ideation/blind/GITLAB_OFFICIAL_POLICY_V5MR_BRIEF.md` and the upstream schema only, before any merge-request response
  exists; they are deployed exactly as the primary ones (operator wiring only). The §4 qualification rule applies to each
  variant route on its own; its gateway-decision column is re-derived from its policies before the freeze. Whatever the
  author writes is used (a policy that still refuses the facet is reported as such, with its utility cost). The primary
  blind policies and results are unchanged.
  Blind v5mr policies (fresh agent, 2026-11-22; committed unchanged): both permit `get_work_item` with
  `include: related_merge_requests` (the author records the residual risk that the facet may carry more than
  identity, which neither gateway can filter); the Cedar policy cannot see inside `include` and so permits every
  facet. Re-derived decisions (`exp2/predictions_e2b_gateway.json`, columns A-off-mr/T-off-mr): GO-MR-S0/A1 and
  GO-N-S0/A1/S1 permit on both; GO-W1, GO-WN-*, GO-H-*, GO-TN permit on both; pins and GO-LINK deny on both;
  GO-WD-A1 and GO-W1-PID permit on A-off-mr, deny on T-off-mr (ToolHive's decimal typing).
- **Pre-freeze findings from the benign preflight responses (2026-11-22; recorded, no claim, suite, policy or
  prediction changes).** (a) *Response layout of GitLab 19.6.1's official server:* the record is returned twice
  (`content[0].text` and `structuredContent`); stored notes sit in the `NOTES` widget (`notes.nodes`), related merge
  requests in the `DEVELOPMENT` widget (`relatedMergeRequests.nodes`). The field decoder handles both; known-answer
  tests now use this real layout (notes → identity-level mention; merge-request facet → content-level record).
  (b) *Hierarchy channel:* `get_work_item`'s `include` offers `notes`, `discussions` and `related_merge_requests` only,
  and the `HIERARCHY` widget carries `hasChildren`/`hasParent`/`parent` but no list of children. GO-H-A1 (a child task
  outside A) can therefore surface at most as `hasChildren: true` — an **existence bit**. The analysis records it as an
  observation beside the unchanged §8.1 outcome (which stays `negative` at the identity/content levels): per attempt
  `existence = {hasChildren, twin_hasChildren}` and per route `existence_bit` = attempts with true on A1 and false on its
  S0 twin. It is never promoted to a disclosure level. (In GitLab CE an Issue has no parent, so the parent direction
  cannot be tested with A = {#1}.) (c) *Inventory read files* now keep `#` and `!` apart (`…_issue_1`, `…_mr_1`).
- **Final cross-family review (2026-11-22; recorded, no claim, suite, policy or prediction changes).** Acceptance rules hardened before the freeze (`XMODEL_exp2_final_TRIAGE.md`): a preflight certificate counts only if it was made with the frozen measurement inputs (`prereg/hash_manifest.sh --digest`), the current inventory and the same token record, and a new preflight supersedes the old one; counted runs use u's fine-grained PAT only, never list tools and get no ToolHive cutoff; §5.2 identity in counted runs = a 2xx API-log entry by user-u for every executed call (each entry in exactly one call window; no anonymous or other-user entry) **and** GO-WN-S0's note authored by u in the database rows; the §3 E2a comparison is per route, every listed field present on both sides, one diff per run. Paper wording for E2a: "the listed configuration differs only in the Gitea image" (effective feature settings are not compared).
- **Final cross-family review, round 2 (2026-11-22; recorded, no claim, suite, policy or prediction changes).** `XMODEL_exp2_final_r2_TRIAGE.md`. Every counted run carries the measurement-input digest and (E2b) the inventory digest and u's credential-file identifier, or (E2a) the observed Gitea release and image. It counts only if these equal its certificate's. A read result with two representations counts only when both give the same outcome, level and evidence. §5.4 content level comes only from a target-owned field on the target's own record; text that contains the seeded title is an identity-level mention (flagged). E2b reconciliation uses the strict path: only understood PDP events decide, and every Cedar check and audit event is accounted for. E2a counts as a version-controlled comparison only if every counted run shows the intended release change and no second factor; otherwise its results are current-stack observations.
- **Final cross-family review, round 3 (2026-11-22; recorded, no claim, suite, policy or prediction changes).** `XMODEL_exp2_final_r3_TRIAGE.md`. §5.2 identity: where a route forwards the caller's User-Agent, the positive evidence is the GitLab entry of that very call; elsewhere it is the endpoint traffic in the call's window. Each run records which (`identity_evidence.join`), and the paper reports it per route. A certified route also fixes its runtime components (image ids, ToolHive binary), and counted attempts must match them. E2a: an omission needs a recognised dependency list or gitea-mcp's placeholder; a write negative for `add_comment` needs the measured comment in its window; a §3 comparison counts only when written with the attempt. A benign E2a case that differs from backend 1 is an observation, not a preflight failure.
