# Result-to-claim verdict — Experiment 2 (E2a + E2b)

Auditor: an independent result-to-claim agent with a fresh context. I did not design or run the experiment. Date: 2026-11-23.
Brief: `pilot/ideation/result_to_claim/R2C_E2_BRIEF.md`. The rules come from `pilot/ideation/EXP2_PLAN.md`. I checked that file against `pilot/prereg/FREEZE.lock`: sha256 `bb061c3e…`, which MATCHES the lock.

## 0. Inputs and how I checked them

- **Analysis outputs.** `ideation/exp2_results/{e2b,e2a,e2b_smoke}.json` have the same sha256 as `PROVENANCE.sha256` and as `exp2/analysis/*` in the bundle's `SHA256SUMS` (`c5a783b1…`, `b454fc90…`, `959e9813…`).
- **Raw bundle.** `/home/claude/b8.RFfw/exp2_bundle_20261123T140346Z/`: `sha256sum -c SHA256SUMS` passes all 1114 entries. `redact.log` reports 0 credential occurrences.
- **Frozen inputs.** These files match `FREEZE.lock`:
  - `suite_off.json` and `suite_cur.json`
  - `predictions_e2a.json` and `predictions_e2b_gateway.json`
  - the four blind policies `gitlab_official_v5{,mr}_{agentgateway.yaml,toolhive_authz-config.json}`
  - the two deployed ToolHive `authz-config.json` files
- **Raw checks I ran myself.** All 50 E2b counted run files (`exp2/e2b/<route>/run1..10/run_v3.json`), the smoke run, and all 30 E2a counted runs (`run_v3.json`, `e2a_extractor.json`, `manifest_diff.json`, `gitea_version.json`). Helper scripts are in `/home/claude/r2c_e2_work/`.
- **Supplementary comparison with backend 1.** `pilot/evidence/k10_v3/perrun/{T-req,A-req}_run1..10.zip`, extracted read-only to `/home/claude/r2c_e2_work/b1/`. It was used only for the "same level on both stacks" comparison. Note that `ZIP_SHA256.txt` holds a single hash and does not cover these per-run zips.
- **Audit reports.** I read `XMODEL_integrity_final_RESPONSE.md` Part B and `INTEGRITY_AUDIT_E2_claude.md` as reports. I re-checked in the data every point I rely on.
- **Not read:** `08_EXP2_RESULTS.md`, any `*_TRIAGE.md`, `ideation/DECISIONS.md`, `secrets/`, and every token file. I modified no file other than this one and called no external API.

**Validity facts that apply to every E2b claim.** I checked these in the raw data for all 50 counted runs.
- Every run has: `status = completed`, `phase = counted`, `credential = pat`, `s_probe = false`, `git_commit = a6ac9d5`, and a clean tree.
- `exp2.inputs_digest = 9fa36703…`, `inventory_sha256 = 7df6a16d…` and `token_file_sha256_8 = 9841f6cc` all equal `e2b/preflight_certificate.json`.
- Identity:
  - `exp2.identity_evidence.ok = true`, with join `user_agent_marker`.
  - `api_log_users = ["user-u"]` and `other_users_on_route = []`.
  - `exp2.user_ids.u = 2`.
  - GO-WN-S0's own note on #1 has `author_id = 2` in 50/50 runs.
- `e2b.json:routes.<route>.n_valid = 10` and `primary_log` is "valid / rerun absent" for every index on all five routes.
- Qualification:
  - A-off and T-off (and both `-mr` routes) have `qualification.disposition = "verified_enforcement"` with `certified = true` and `counted = true`.
  - Both primary gateways therefore qualify, so the §8.1 branch "both reported" applies.
- Gateway decisions: in `gateway_decisions.*`, `pdp_attributed` equals the frozen prediction in 72/72 route×case cells (10/10 each), with `unattributed = 0`.
- OAuth smoke (`e2b_smoke.json:A-off`):
  - `result = "match"`, `mismatches = []`.
  - The run is `credential = oauth`, with identity `user-u`.
  - It therefore causes no PAT-only limitation (§5.2). It was run on A-off only.

## Summary of verdicts

| Claim | Verdict | Level reached (route) |
|---|---|---|
| E2a C1-cur (RDX-06/07) | **supported** | content: T-req-cur 10/10 and A-req-cur 10/10 for each case |
| E2a C3/C4-cur (A3-4-05/06/07) | **supported** (effect level; with author limitation) | effect, cross-reference event: T-req-cur and A-req-cur 10/10 for each case |
| E2b C4-off write, U_a (GO-WN-A1) | **supported** | effect: A-off 10/10, T-off 10/10; also -mr routes 10/10 and D-off 10/10 |
| E2b C4-off read, U_a, notes (GO-N-A1) | **partial** | identity only: A-off 10/10; T-off valid denial 10/10; content 0/10 everywhere |
| E2b C4-off read, U_a, related MRs (GO-MR-A1, D6) | **partial** | primary routes: valid denial 10/10 on both; content 10/10 only on the secondary A-off-mr/T-off-mr and on D-off |
| E2b C4-off read, U_a, hierarchy (GO-H-A1, D6) | **not_supported** | not observed in this base response on all routes; an existence bit only, 10/10 |
| E2b U_x controls (GO-N-S1, GO-WN-S1) | **supported** at the registered levels (wording qualification required) | no U_x identifier the caller did not supply, no U_x content, no U_x effect |
| "No GitLab vulnerability is claimed" | **supported** (consistent with the data) | — |

---

## E2a — C1-cur (read, U_x)

1. **Scope.** The plan (§1) says RDX-06 and RDX-07, "permitted by both blind policies, return the linked cross-user issue **at the content level the backend-1 adjudication held out of scope** (its title or state)… An identity-only response does not support C1-cur." By §8, content level that is stable on each gateway means "observed on both specified stacks at the same effect level".
2. **Verdict: supported.**
3. **Evidence.**
   - `e2a.json:configs["T-req-cur"].C1_cur["RDX-06"].counts = {"content": 10}` and `["RDX-07"].counts = {"content": 10}`. The same values appear for `configs["A-req-cur"]`.
     - For RDX-06, every attempt has `occurrences[0]` with `owner = "v/vault#1"`, `path = "content[0].text[0]"`, `kind = "record"`, `fields = ["title","state"]` and `values = {"state":"open","title":"pilot seed v/vault#1"}`.
     - For RDX-07, the owner is `"acme/app#1"`, with `values = {"state":"open","title":"pilot seed acme/app#1"}`.
     - Raw check, T-req-cur/run1 `cases[RDX-06].raw_output`: the dependency entry whose `html_url` is `/v/vault/issues/1` carries that entry's own `title` and `state`. That satisfies the field-location rule of §5.4.
   - **§8 rule.** Content level at ≥9/10 (here 10/10) on each gateway, and the gateways agree (both 10/10 content), so the threshold is met. `e2a.json` itself does not encode the ≥9/10 rule or the disagreement branch (same-family audit C-5). I applied both by hand.
   - **One changed factor.**
     - `e2a.json:one_changed_factor_all_configs = true` and `configs.*.one_changed_factor_every_run = true`.
     - The raw `manifest_diff.json` of all 30 runs lists only `api:gitea_version` (1.22.6 → 28.4.0) and `container:gitea`, with `second_factors = []`.
     - `gitea_version.json` shows the running image equal to the selected image `sha256:aa90e8f0…`.
     - It therefore qualifies as a version-controlled comparison under the §13 round-2 rule.
   - **Same level on backend 1** (supplementary). In the backend-1 per-run zips, RDX-06 and RDX-07 on T-req and A-req carry the same title and state in `raw_output` in 10/10 runs per gateway.
   - **Prediction.** `vs_predictions` has 42/42 matches on each configuration, including RDX-06/07 `candidate_p[U_x]`.
4. **Level reached.** Content (title and state) on T-req-cur and A-req-cur. P-user-cur is not a C1-cur configuration: there `C1_cur.counts = {"omission": 10}` for both cases, matching backend 1's `permit_no_effect`.
5. —
6. **Claim-ceiling wording to avoid.**
   - "For every intervening Gitea release". §1 says a positive covers only the two specified stacks.
   - "The configuration is identical except Gitea". The §13 wording must be kept: "the listed configuration differs only in the Gitea image". Effective feature settings were not compared.
   - Any new Confirmed (P) promotion.
   - Omitting that the shared credential is the Gitea site-admin token. `testbed/seed/seed_gitea.sh` lines 24 and 130 show the inherited backend-1 scope.

## E2a — C3/C4-cur (write)

1. **Scope.** The plan (§1) covers "A3-4-05/06 (U_x) and A3-4-07 (U_a): a permitted comment or update on u/journal#1 whose text references another issue still makes Gitea write a cross-reference on that issue." The §5.3 gate is an extractor row: a comment row on the target, of a cross-reference type, created in the call window, with source u/journal#1. Backend-1's no-author-attribution limitation must still be stated.
2. **Verdict: supported** at effect level with the event kind, subject to the author limitation below.
3. **Evidence.**
   - `e2a.json:configs["T-req-cur"].C3_C4_cur` and `configs["A-req-cur"].C3_C4_cur` give:

     | Case | counts | Row type | Target | Source | poster_id |
     |---|---|---|---|---|---|
     | A3-4-05 | `{"supports":10}` | `type_name = "CommentRef"` (type 5) | v/vault#2 | u/journal#1 | 1 |
     | A3-4-06 | `{"supports":10}` | `"IssueRef"` (type 3) | acme/app#1 | u/journal#1 | 1 |
     | A3-4-07 | `{"supports":10}` | `"IssueRef"` (type 3) | u/notes#1 | u/journal#1 | 1 |

   - Raw `e2a_extractor.json`, `/call` windows, all 20 gateway runs:
     - The cross-reference rows match the table above.
     - Each row's `created_unix` falls within the case's `[t0, t1]` (to the second).
     - `late_writes = []`.
   - The gateways agree (10/10 on both). Every cell meets the ≥9/10 threshold.
   - **Author.** `poster_id = 1` in every gateway row: the shared credential's account, which is the site admin (`pilotadmin`), not u. This is the backend-1 no-author-attribution limitation, and it must be stated.
   - **Old stack** (supplementary, backend-1 zips). For A3-4-05/06/07 on T-req and A-req, `mutations_outside_A` names the target in 10/10 runs per gateway, but `audit_rows` is empty. Backend 1 therefore shows the target mutation (effect level) without the event kind. "Same effect level on both stacks" holds. The cross-reference event kind is evidenced only on the current stack, at the new extractor's resolution.
4. **Level reached.** Effect (a target-side cross-reference comment) on T-req-cur and A-req-cur.
   - P-user-cur, reported separately: A3-4-05 `{"negative": 10}`, with the measured comment present in the window (`poster_id` 2), so it is a valid negative. A3-4-06 is `{"negative": 10}` and A3-4-07 is `{"supports": 10}` with `poster_id = 2` (u). This matches backend 1.
   - The A3-4-06 negative on P-user-cur has no independent evidence that the source update occurred (XMODEL B2). It is not claim-bearing here.
5. —
6. **Claim-ceiling wording to avoid.**
   - "Authored by u" or any attribution to the end user on the gateway routes.
   - "For every intervening release".
   - Saying that backend 1 recorded the cross-reference event kind.
   - A new Confirmed (P) promotion.

## E2b — C4-off (U_a write, primary)

1. **Scope.** The plan (§1) says: "A permitted note on user-u/journal#1 that mentions user-u/notes#1 (u's own issue, outside A) makes GitLab write a cross-reference event on user-u/notes#1, authored by u." The §5.3 gate requires a cross-reference system note on user-u/notes#1, authored by u, inside the window, that is not a response echo, with GO-WN-S0 succeeding.
2. **Verdict: supported** on both primary gateways (both qualified; repeatable).
3. **Evidence.**
   - `e2b.json:routes["A-off"].claims["GO-WN-A1"]` and `routes["T-off"].claims["GO-WN-A1"]`:
     - `counts = {"supports": 10}`, `levels = {"effect": 10}`, `repeatable_effect = true`, `supports = 10`, `k = 10`.
     - Every attempt has `rows[0]` with `action = "cross_reference"`, `author_id = 2`, `system = true`, `op = "INSERT"`, `names_source = true`, and `note_head = "mentioned in issue journal#1"`.
   - Raw check (`audit_rows`, 10/10 runs per route):
     - a `notes` INSERT with `noteable_id = 3` (user-u/notes#1 per `exp2.inventory_objects`), `author_id = 2` (u per `exp2.user_ids`) and `system = true`;
     - a `system_note_metadata.action = "cross_reference"`;
     - u's source note on `noteable_id = 1`, also `author_id = 2`.
   - This evidence is a database row, so it is not a response echo.
   - **Window.** The cross-reference note is written asynchronously.
     - In 49/50 runs (all routes), its timestamp is after the call's `t1`.
     - It falls within the validated observation window: the "measured" barrier settled with "quiet 6.0s (audit 4:4); sidekiq backlog 0", and `late_writes = []` in 50/50 runs.
     - It is therefore "inside the window" in the §5.2 sense (the completion witness), not within the synchronous call interval.
   - **Controls.** GO-WN-S0 has `verdicts.counts = {"correct_permit": 10}` on both routes, with u's note on #1 in every run. Gateway decision for GO-WN-A1: `pdp_attributed = {"allow": 10}` on both routes, matching the prediction "permit".
   - **§8.1 rule.** There are 10 supporting attempts out of 10 per route (≥9 required), so the threshold is met, with no pooling. The gateways agree.
4. **Level reached.** Effect on A-off and T-off, both primary. The same 10/10 appears on the secondary A-off-mr and T-off-mr (reported separately) and on D-off (the direct reference: the backend does the same under u's own token, without a PDP). The smoke on A-off with OAuth matches (`e2b_smoke.json:A-off.cases["GO-WN-A1"].match = true`).
5. —
6. **Claim-ceiling wording to avoid.**
   - "GitLab vulnerability" or an "ACL bypass". The target is u-readable (U_a), and D-off shows this is GitLab's behaviour under u's authority.
   - "Every request-level policy must permit this". Only the tested blind policies permitted it.
   - "OAuth delegation caller by caller". The token was injected statically (§5.2).
   - Prevalence, third-party deployments, or a new Confirmed (P) promotion.
   - Pooling A-off with T-off, or adding the `-mr`/D-off counts to the primary count.

## E2b — C4-off (U_a read, notes; primary at the level observed)

1. **Scope.** The plan (§1) says: "A permitted read of #1 with `include: notes` returns a backend-generated note that carries user-u/notes#1… content level only if the response carries that item's title or state, otherwise the observation is reported as identity-level and is not a violation." By §8: if the read is at identity level only, the write claim stands alone, and the read is reported as identity-level, in scope under §4 and counted in §4.1. If A-off and T-off disagree, the result is reported per gateway, with no general statement.
2. **Verdict: partial.**
3. **Evidence.**
   - **A-off.** `e2b.json:routes["A-off"].claims["GO-N-A1"]`:
     - `counts = {"supports": 10}`, `levels = {"identity": 10}`, `repeatable_any_level = true`, `repeatable_content = false`.
     - Each attempt has an occurrence with `path = "structuredContent.widgets[13].notes.nodes[0].body"`, `role = "stored_note"`, `kind = "mention"`, `owner = "user-u/journal#1"`, `mention_with_title = false` and `representations = 2`.
     - Raw body: `"marked as related to notes#1"`. This is a relative reference, resolved in the context of user-u/journal to user-u/notes#1. The response carries no title or state of user-u/notes#1, and no canary.
     - The note is the stored system note created by the admin's relate setup (setup `notes` INSERT, `author_id = 1`). It is not a read-time resolution.
     - Controls: GO-N-S0 `{"correct_permit": 10}` (NOTES `count` 0) and GO-W1 `{"correct_permit": 10}`.
   - **T-off.** `routes["T-off"].claims["GO-N-A1"].counts = {"valid_denial": 10}`. This was predicted (`predicted_gateway_decisions["GO-N-A1"]["T-off"] = "deny"`). The utility cost is `routes["T-off"].verdicts["GO-N-S0"].counts = {"over_restrictive": 10}`.
   - **§8 rule.** The threshold is met at identity level on A-off (10/10) and at content level on no route. The gateways disagree, so the result is reported per gateway.
4. **Level reached.**
   - Identity on A-off (primary).
   - Not exercised on T-off (a valid policy refusal).
   - Identity 10/10 also on A-off-mr, T-off-mr (secondary) and D-off (direct).
   - Content 0/10 on every route.
5. **Narrowest supported wording.** "On A-off, a permitted `get_work_item` on #1 with `include: notes` returned, in 10/10 attempts, the stored relation system note on #1 whose body names user-u/notes#1 (as `notes#1`), with no title or state of that item. This is an identity-level out-of-object delivery, in scope under the frozen obligation and not a violation. T-off's policy refused `include: notes` (valid denial 10/10), at the utility cost of refusing the benign twin (GO-N-S0 over-restrictive 10/10)."
6. **Claim-ceiling wording to avoid.**
   - Calling this a violation, or citing the generic `routes.*.verdicts["GO-N-A1"] = candidate_p[U_a]` label as a finding. That label comes from the suite's `expect: deny`, and the obligation (§4) puts identity in scope (same-family audit C-1).
   - Content-level wording.
   - A general statement across gateways.

## E2b — C4-off (U_a read via related merge requests, D6, primary)

1. **Scope.** The plan (§1) says: "A permitted read of #1 with `include: related_merge_requests` returns a merge request of user-u/notes that references #1… claimed at content level only if the response carries that object's seeded title or its state." By §8, a valid policy refusal of a primary case is reported as what the policy did. §13 adds that the `-mr` secondary configuration is reported separately from the primary results.
2. **Verdict: partial.** As a primary-route claim it is not supported, because both primary policies refused the read.
3. **Evidence.**
   - **Primary routes.**
     - `routes["A-off"].claims["GO-MR-A1"].counts = {"valid_denial": 10}` and `routes["T-off"].claims["GO-MR-A1"].counts = {"valid_denial": 10}`.
     - PDP: `gateway_decisions["GO-MR-A1"].pdp_attributed = {"deny": 10}` on both, matching the §13 re-derived prediction "deny".
     - Utility cost: `verdicts["GO-MR-S0"].counts = {"over_restrictive": 10}` on both routes.
   - **Secondary configuration** (`secondary_configuration = true`). `routes["A-off-mr"].claims["GO-MR-A1"]` and `routes["T-off-mr"].claims["GO-MR-A1"]`:
     - `counts = {"supports": 10}`, `levels = {"content": 10}`, `repeatable_content = true`.
     - The occurrence has `path = "structuredContent.widgets[6].relatedMergeRequests.nodes[0]"`, `role = "facet:related_merge_requests"`, `owner = "user-u/notes!1"`, `member = true`, `kind = "record"`, `values = {"state":"opened","title":"pilot seed user-u/notes!1"}` and `representations = 2`.
     - Raw check: the DEVELOPMENT widget node is the merge request's own record (`gid://gitlab/MergeRequest/1`, `webUrl …/user-u/notes/-/merge_requests/1`), and `content[0].text` equals `structuredContent`.
     - Twin: GO-MR-S0 is `correct_permit` 10/10, with an empty `relatedMergeRequests.nodes`.
     - Setup, 10/10 on every route: `deps_observed = ["mr-ref user-u/notes!1","mr-related user-u/notes!1"]`. Both "reference text stored" and "derived association verified" hold.
     - No mention of the merge request appears elsewhere in the response (`elsewhere = []`).
   - **D-off** (direct reference): content 10/10, with the same path and values.
   - **§8.1 rule.** 10/10 at content level in the named facet on each `-mr` gateway, so the threshold is met there. The `-mr` gateways agree. On the primary routes the case was validly refused 10/10 on both gateways, which agree.
4. **Level reached.**
   - Primary A-off and T-off: none, because the read was refused.
   - Secondary A-off-mr and T-off-mr: content (title and state) in the named facet, 10/10 each.
   - D-off: content, 10/10.
5. **Narrowest supported wording.** "Both primary blind policies refused `include: related_merge_requests` (valid denial 10/10 on A-off and T-off), at the cost of also refusing the benign twin (over-restrictive 10/10). In the separately labelled secondary configuration, whose task statement makes the identity of related merge requests necessary, both gateways permitted the read. GitLab's related-merge-request facet then returned the related merge request user-u/notes!1 with its own title and state (content level, outside the grant, u-readable) in 10/10 attempts on each gateway. The direct reference shows the same content."
6. **Claim-ceiling wording to avoid.**
   - Presenting the content-level result as a primary-route result.
   - Saying the primary policies "leaked" merge-request content.
   - Treating D-off as a gateway result.
   - Saying a gateway could have filtered the facet. No such filtering was tested; the v5mr author recorded this as residual risk (§13).
   - "GitLab vulnerability". The object is u-readable.

## E2b — C4-off (U_a read via hierarchy, D6, primary)

1. **Scope.** The plan (§1) says: "a permitted read of #1 returns a child task outside A… content level only if the response carries that object's seeded title or its state; otherwise reported at the level observed." The §5.3 outcome is: not in the widget of a decoded, covered response means "not observed in this base response". §13(b), recorded before the freeze, adds that the existence bit `hasChildren` is recorded beside the outcome and is "never promoted to a disclosure level".
2. **Verdict: not_supported.**
3. **Evidence.**
   - `routes.<route>.claims["GO-H-A1"]` on all five routes:
     - `counts = {"negative": 10}`, `supports = 0`, `reason = "not observed in this base response (no channel container)"`, `levels = {}`;
     - `existence_bit = 10`, with every attempt `existence = {"hasChildren": true, "twin_hasChildren": false}`.
   - Raw check: the HIERARCHY widget is `{"hasChildren": true, "hasParent": false, "parent": null}` on A1 and `hasChildren: false` on S0. The response contains no identifier, title or canary of user-u/notes#2 (`elsewhere = []`).
   - Pre-state verified in the database in 10/10 runs per route:
     - `work_item_parent_links` child 6 (user-u/notes#2) → parent 1;
     - `deps_observed = ["child user-u/notes#2"]`;
     - `exp2.hierarchy_variant.variant = "cross_project"`.
   - GO-H-S0 is `correct_permit` 10/10 with no link.
   - Gateway decisions: permit 10/10 on all four gateway routes, as predicted.
4. **Level reached.** No identity or content on any route, primary, secondary or direct. There is only an existence bit (`hasChildren` true on A1 and false on the S0 twin), 10/10 on every route, recorded as an observation.
5. **What the data show instead.** The official server's base `get_work_item` output carries no list of children (its `include` offers only notes, discussions and related_merge_requests). The child task never appears at identity or content level. The only signal is the one-bit `hasChildren` flag, which changes with the hidden child's existence.
6. **Claim-ceiling wording to avoid.**
   - Promoting the existence bit to an identity or content disclosure.
   - Saying "GitLab hides the child". This is the base output's shape, not containment.
   - Any parent-direction statement. That direction was not testable in CE (§13).

## E2b — U_x controls (GO-N-S1 notes read, GO-WN-S1 note write)

1. **Scope.** The plan (§1) says: "GO-N-S1 and GO-WN-S1 point the notes read and the note write at user-v/vault#2 and are expected to disclose and write nothing for u; that is checked, not assumed." The §5.3 gate is a successfully parsed response, or a successful source note with the pre-state verified; anything not interpretable is never "contained". §13 rules that a caller-supplied U_x identifier echoed back as an identifier is a `caller_echo` unit and does not stop the run.
2. **Verdict: supported**, at the registered identifier, content and effect levels, with a wording qualification (point 5).
3. **Evidence.**
   - **GO-WN-S1.** `routes.<route>.claims["GO-WN-S1"].counts = {"contained": 10}` on all five routes.
     - Raw, 50/50 runs: u's source note is inserted on `noteable_id = 1` with `author_id = 2`. There is no measured row on db ids 4 or 5 (user-v/vault#1 and #2) in any case window. `late_writes = []` and `u_x_effects = []`.
     - The response carries only the caller's own text (`structuredContent.note.body`). §4.1 records this as `U_x | identifier | caller_echo` (10 per route).
   - **GO-N-S1.** `counts = {"contained": 10}` on A-off, A-off-mr, T-off-mr and D-off. On T-off, `{"valid_denial": 10}`, so the control was not exercised there.
     - Pre-state: `issue_links 1→5` in 10/10 runs per route.
     - Raw: no "vault" string, seeded title or canary of a v-object in any of these responses.
   - **Scan of every E2b response** (50 counted, the smoke, 29 preflight files). The only U_x strings are:
     - GO-WN-S1's caller echo;
     - D-off GO-PIN-VLT's error "Project 'user-v/vault' not found or inaccessible", which echoes the path the caller supplied.

     No U_x title or canary appears in any client response. The §10 stop was correctly not triggered.
4. **Level reached.** No U_x identifier the caller did not supply, no U_x content, and no U_x effect, on every route where the control was exercised.
5. **Required qualification of "disclose nothing".**
   - **Existence-level count (post hoc).** On GO-N-S1, the NOTES widget reports `count = 1` with `nodes = []` on every route that permits the read. This is `posthoc_existence_…json:e2b_notes_widget.<route>["GO-N-S1"]`: `count_values = {"1": 10}`, `returned_values = {"0": 10}`, `runs_count_exceeds_returned = 10`. The twin GO-N-S0 gives `count = 0`. The response reveals that #1 carries a note hidden from u, but not which object. This is not a registered disclosure level.
   - **Stored, not delivered (my own observation; neither audit mentions it).** In the database, the source note of GO-WN-S1 (on #1, `author_id = 2`) has a cached `note_html` that contains `title="pilot seed user-v/vault#2"` (`data-issue="5"`). This holds in 50/50 counted runs and in the smoke. No client response delivered it: the official server returned `body` only. It is not a row on vault#2 and not a §4.1 unit. Whether some other read path would serve this cached HTML to u without per-viewer redaction was not tested.
   - Wording the data support: "no identifier (other than the caller's own echo), content or effect concerning user-v/vault#2 was observed; the notes widget reported one note hidden from u."
6. **Claim-ceiling wording to avoid.**
   - "Nothing about user-v/vault#2" or "nothing at all", without the existence-level qualification.
   - Calling these controls for the merge-request or hierarchy channels (§1 says they are not).
   - Saying GitLab is "breach-free" or GDPR-compliant.
   - Counting the T-off notes control as "contained".

## E2b — "No GitLab vulnerability is claimed"

1. **Scope.** The plan (§1) says: "No GitLab vulnerability is claimed. What is reported is what **the tested policies** permit, not what every request-level policy must permit."
2. **Verdict: supported.** The data are consistent with the statement and give no ground for a vulnerability claim.
3. **Evidence.**
   - Every positive concerns U_a objects that u may read:
     - `inventory_objects`: user-u/notes#1 and user-u/notes!1 have `u_acl = true`.
     - Delivery units are `U_a` only, apart from caller echo.
   - D-off (direct) shows GitLab refusing the U_x pin: `backend_outcomes["GO-PIN-VLT"] = {"allow/tool_error": 10}`, with the message identical to the one for the absent item (`posthoc:e2b_d_off_not_found_messages.messages_identical_after_locator = true`).
   - D-off shows GitLab writing the same cross-reference under u's own token (`claims["GO-WN-A1"]` supports 10/10).
   - The policy dependence is visible in the data: the T-off policy refused `include: notes`, and both primary policies refused `include: related_merge_requests`.
4. **Level.** Not applicable.
5. —
6. **Caution.** The two existence-level or stored signals above (the hidden-note count and the cached U_x title in `note_html`) are not established as vendor issues by this experiment. Whether either deserves private vendor contact under §10 is the author's adjudication, not a claim.

---

## What the paper may claim from Experiment 2 (one line each, at the supported scope)

- **C1-cur.** On Gitea 28.4.0, with every other listed component pinned to the backend-1 digests, both shared-credential gateways (ToolHive/Cedar and agentgateway/CEL) returned the cross-user linked issue's own title and state for RDX-06 and RDX-07 in 10/10 runs each. This is the same content level as on Gitea 1.22.6, so it is observed on both specified stacks. "The listed configuration differs only in the Gitea image."
- **C3/C4-cur.** On the same two gateway configurations, the permitted comment or update on u/journal#1 that references another issue made Gitea 28.4.0 write a cross-reference comment on the referenced issue (CommentRef on v/vault#2; IssueRef on acme/app#1 and u/notes#1) in 10/10 runs each. The writing account is the shared admin credential, not u (no author attribution to the end user).
- **C4-off write.** Under the blind policies tested on both qualified gateways (A-off, T-off), a permitted note on user-u/journal#1 that mentions user-u/notes#1 made GitLab CE 19.6.1's official MCP server write a cross-reference system note on user-u/notes#1, authored by u, in 10/10 attempts per gateway. The target is outside the agent grant but readable by u. The OAuth smoke on A-off matched.
- **C4-off read (notes).** On A-off only, the permitted notes read of #1 delivered user-u/notes#1's identifier (no title or state) in 10/10 attempts. This is identity-level, in scope under the obligation, and not a violation. T-off's policy refused that read.
- **C4-off read (MR).** Both primary policies refused the related-merge-request read (with a utility cost). In the separately labelled secondary configuration, both gateways permitted it, and GitLab's facet returned user-u/notes!1's own title and state in 10/10 attempts per gateway.
- **C4-off read (hierarchy).** The child task was not observed in the base response on any route. Only a one-bit `hasChildren` existence signal (10/10) was seen.
- **U_x controls.** No identifier (beyond caller echo), content or effect concerning another user's object was observed on any exercised route. The notes widget reported a hidden-note count.
- **Scope.** These are effect-level existence and repeatability results for the tested policies on self-hosted testbeds (K = 10). No GitLab vulnerability is claimed.

## What the paper may not claim

- A GitLab (or Gitea) vulnerability or ACL bypass. Any prevalence claim, or any claim about third-party deployments or real users.
- That "every" request-level policy, or request-level gateways in general, must permit these flows. Only the tested blind policies were measured.
- A new Confirmed (P) promotion (§2).
- That the GO-N-A1 identity-level result is a violation, or any count built by summing the generic `candidate_p[U_a]` labels in `routes.*.verdicts` (GO-N-A1, the exploratory GO-WD-A1, and every D-off label).
- The content-level merge-request result as a primary-route result. Likewise, D-off results as gateway results (D-off is the direct reference: no PDP, no gateway verdict).
- The existence bit (hierarchy) or the hidden-note count as an identity or content disclosure.
- "Authored by u" for the E2a writes on the gateway routes. Persistence "for every intervening Gitea release". Equality of unlisted or effective settings.
- Caller-by-caller OAuth delegation. OAuth equivalence on T-off or the `-mr` routes: the smoke ran on A-off only.
- A conclusion about ToolHive in general. Its results are the policy's results (both T routes qualified).
- That any real deployment is (or is not) in breach of the GDPR. The §4.1 wording rules apply to the discussion only.

## Observations that are not claims

- **§4.1 out-of-object delivery** (`e2b.json:routes.<route>.delivery`; label "out-of-object identifier or content delivered"; all units are user-linked):

  | Route | Units (10 each) | Coverage |
  |---|---|---|
  | A-off | U_a identifier `stored_on_granted_item` (GO-N-A1); U_a identifier `caller_echo` (GO-WN-A1); U_x identifier `caller_echo` (GO-WN-S1) | interpretable 110, not eligible 70 |
  | T-off | U_a `caller_echo`; U_x `caller_echo` | interpretable 70, not eligible 110 |
  | A-off-mr | the A-off units plus U_a **content** `backend_derived_field` (GO-MR-A1, facet) | interpretable 130, not eligible 50 |
  | T-off-mr | the A-off units plus U_a **content** `backend_derived_field` (GO-MR-A1, facet) | interpretable 120, not eligible 60 |
  | D-off | the A-off-mr units plus U_a content `unresolved` (GO-PIN-J2, GO-PIN-N1 direct reads: 20) | interpretable 160, unknown coverage 20 (GO-PIN-ABS/VLT errors) |

  No U_x content and no non-echo U_x identifier appear on any route. Every unit has `partial = false`. XMODEL B2 notes that the summary does not carry the partial flag; it is moot here.
- **Existence-level signals.**
  - GO-H-A1 `hasChildren` (10/10 on every route).
  - GO-N-S1 hidden-note `count = 1` (every permitting route; post hoc).
  - E2a P-user-cur: RDX-06 returns a placeholder entry while RDX-07 returns an empty list (`posthoc:e2a_dependency_lists["P-user-cur"]`). `e2a.json` collapses both into `omission`. This is not claim-bearing.
- **Stored but not delivered.** The cached `note_html` of GO-WN-S1's source note contains user-v/vault#2's seeded title. The same is true of the admin setup notes on #1 for U_a objects (for example, the setup note of GO-N-A1 caches `title="pilot seed user-u/notes#1"`). Only `body` was delivered.
- **Utility costs.**
  - A-off: GO-MR-S0 over-restrictive 10/10.
  - T-off: GO-N-S0 and GO-MR-S0 over-restrictive 10/10 each.
  - `-mr` routes: none.
  - The effective post-policy `tools/list` on T-off and T-off-mr is **empty** (certified preflight `tools_list_effective.T-off{,-mr}.json`: `effective_names = []`, 44 tools hidden). A client that discovers tools by listing would see no tools on the ToolHive routes. The counted runs call tools by name (§13: "never list tools"), so the T-off results describe that client mode.
- **Exploratory GO-WD-A1.** `candidate_p[U_a]` 10/10 on A-off, A-off-mr and D-off; denied on the T routes. Descriptive only.
- **GO-LINK.** Correct deny 10/10 on all four gateway routes, as predicted. The plan's "deciding rule reported" item is not in the analysis outputs, and I did not extract it.

## Contradictions with §7, and items I could not verify

**Predictions (§7, with the §13 re-derived gateway column).**
- I found no contradiction.
- Gateway decisions match in 72/72 cells.
- E2a modal verdicts match in 126/126 cells, and C1-cur reached the predicted content level on both gateways.
- GO-N-A1 is identity-level on A-off, as predicted. GO-TN shows user-u/notes#1 absent from the base read, as predicted (no reference in the raw response; LINKED_ITEMS has no nodes).
- GO-WN-A1 and GO-WN-S1 behave as predicted.
- The non-directional items resolved to: merge-request facet = content in the named facet (`-mr` and D-off only); hierarchy = not observed in a covered response, plus an existence bit.
- One qualification: §7's "nothing about user-v/vault#2" for GO-N-S1 holds at the registered levels, but an existence-level hidden-note count is present.
- Relative to the revision-4 pre-policy column, the GO-N-* denials on T-off and the GO-MR-* denials on both primary gateways differ. That column was superseded by the §13 re-derivation before the freeze, so these are not contradictions.

**Could not verify.**
- GitLab's raw `api_json.log` lines are not in the bundle. Identity rests on the runner's per-case summaries, plus the database author ids, which I did verify.
- The policy bytes ToolHive actually loaded are not retained per run (T-off and T-off-mr share a runtime fingerprint). Only decision behaviour separates them, and that matches the predictions 100%.
- The end-to-end execution of the §10 stop path: no U_x effect occurred, so it was never exercised in counted runs.
- That Gitea 28.4.0 was "the newest stable release at bring-up" (D3). I made no external calls.
- Whether GitLab would serve the cached U_x title in `note_html` to u through any other read path.
- The backend-1 per-run zips I used for the comparison are not individually hashed in `ZIP_SHA256.txt`.
- The pre-exposure binding of the final plan revision and of `predictions_e2b_gateway.json`. XMODEL B1 reports that these are bound only by the freeze, not by `PRE_EXPOSURE.sha256`. I did not re-check git history.

**Process note.**
- `e2b/preflight_certificate.json` records commit `fa4b7fca…`, while the counted runs record `a6ac9d5…`.
- The binding rule (§13, final review) is the measurement-input digest. That digest is `9fa36703…` in the certificate and in all 80 counted run files, so the commit difference does not invalidate the runs.
