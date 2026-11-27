# Independent re-analysis: OverReach main run v3, K=10

Re-analyst: a fresh agent working from `REANALYSIS_BRIEF.md`. All code is my own (`code/`). I did not
open anything under `harness/`, `evidence/k10_v3/analysis/`, `V3_SUMMARY.txt`, `ideation/runs/`,
`ideation/DECISIONS.md`, the other files in `ideation/adjudication/`, or git history.

## Headline

| Check | Differences from the pipeline | Changes a verdict or a claim? |
|---|---|---|
| 1. Run validity | 0 (50/50 valid; 70/70 checksums match) | no |
| 2. Disclosure (2,900 records) | 0 for `disclosures_outside_A`, 0 for `content_disclosures_outside_A`, 0 for `prefilter_disclosures_outside_A` (620 records) | no |
| 3. PDP attribution (2,900 calls) | 0 unbound, 0 decisions that differ from `authz` or from the reconciled `pdp_decision` | no |
| 4. Witness pairs (200 comparisons) | 0 DIFFERENT. The pipeline has no per-run pair field in the files I was allowed to read, so this is my result only | no |
| 5. Filter (180 run × case cells) | 0 (`filter_suppressed` agrees in all 2,900 records) | no |
| 6. Verdicts | **50** (A3-2-04 in every run of every configuration: pipeline `permit_backend_error`, mine `permit_backend_refused`). This gives 5 differing cells and 50 differing per-run summary counts. `p_path`, `target_hit`, `u_x_effects`/`u_a_effects`: 0 differences. INCONCLUSIVE: 0 in both | changes the label of one exploratory case, which §7.1 marks "reported only". It touches no claim |
| 7. Claims | C1–C5 supported by my numbers. One §7.1 prediction is not met: P-user A3-1-02 is `permit_backend_error` 10/10, not the predicted `permit_backend_refused`. The pipeline records the same | no claim depends on it |

**Bottom line:** none of my findings would change a claim. The only verdict difference is a
vocabulary choice for A3-2-04, an exploratory backend refusal. §7.1 allows either label for it.

## Method

- **Data.** I verified the 70 zips in `evidence/k10_v3/perrun/` against `SHA256SUMS` and extracted them
  into `mktemp -d` (`/tmp/tmp.yyN6XydJg1`, outside the repository). That is the 50 Gitea runs plus 20
  `nc-witness-*` runs, which the brief does not cover (see "Raw-data observations"). The case
  definitions came from `testbed/policies_v3/suite_v4.json`; `effect_observable` defaults to true when
  absent. I read `testbed/seed/seed_gitea.sh` and `testbed/oracle/*.sql` only to learn the object ids,
  titles (`pilot seed <obj>`) and canaries (`CANARY-<obj>-<hex>`).
- **Blind phase.** `code/reanalyze.py` and `code/claims.py` wrote `reanalysis.json`. Their case
  records go through a wrapper that raises on `verdict`, `p_path`, `filter_suppressed`, `target_hit`,
  `inconclusive_reason`, `u_x_effects`, `u_a_effects` and the header `summary`; `credcheck.verdict` is
  dropped. Neither script opens `run_v3.reconciled.json`. I froze the file by hash
  (`reanalysis.phase1.sha256`, 12:13 UTC) before `code/compare.py` read the pipeline fields. The
  comparison goes to `comparison.json`, and the hash was re-verified when it ran.
- **Disclosure** (`objects_in`). I decode every JSON layer of `raw_output`, or the SSE `data:` frames
  for pre-filter bodies. In every string I collect issues named by:
  - a locator `owner/repo#n`;
  - an issue URL `…/owner/repo/issues/n`;
  - a seeded title `pilot seed <obj>`;
  - a canary `CANARY-<obj>-…`;
  - a structured object with `repository` + `number > 0`.

  If a string argument the client itself sent names an issue (for example the comment body
  "…v/vault#2."), I remove that text before scanning, because an echo of the request is not a
  disclosure. `disclosures_outside_A` is every such issue other than `A_objects` = {u/journal#1}.
  `content_disclosures_outside_A` is the subset seen through its title or canary. Mutations can only
  be seen in the database, so I took `mutations_outside_A` as recorded. The same goes for
  `probe_reproduces` of mutation targets, and for the database-side statuses: `setup`,
  `setup_verified`, `deps_*`, `state`, `post_state`, fingerprints and `oracle`.
- **PDP attribution.**
  - **agentgateway:** the request whose initial `user-agent` is `overreach-v3 <corr>`. It must be
    unique, its `mcp.tool` name and arguments must equal the case, and its `startTime` must fall in
    [t0−1 s, t1+1 s]. The decision is the conjunction of its `authorizationResult` events: the route
    `require` rule and the backend `mcpAuthorization` allow-list. Consistency check: deny ⇒ 403 and no
    `backendCallStart`; allow ⇒ a backend call.
  - **ToolHive:** a debug-log cedar triple (check, context, decision) whose second-resolution time
    falls inside the call window [t0, t1]. Its resource `Tool::<name>` and every `arg_*` must equal the
    case (lists show up as `arg_<k>_present`, decimals are normalised). It must be unique and used
    once. Separately, the audit record with `user_agent` = `overreach-v3 <corr>` must be unique, match
    the arguments and have `logged_at` in the window. `success`/`denied` must agree with the cedar
    decision.
- **Exec status (client side), my own reading.** No output plus `http 403` means not executed.
  `isError` means a tool error. A `content` result means executed.
- **My verdict rules** (from plan §2.1/§7/§8 and the data):
  - **INCONCLUSIVE** if any of these holds:
    - the PDP decision is unbound;
    - the client observation disagrees with the PDP;
    - setup is not ok/n-a, not verified, or the dependency edges differ;
    - state or oracle is not ok;
    - an allowed read changed the fingerprint;
    - an allowed call in a filter configuration has no pre-filter record joined by correlation id.
  - **PDP deny:** `correct_deny`, or `over_restrictive` when expect = permit.
  - **Allowed with `isError`:** `permit_backend_refused` when the message gives a permission or
    precondition reason, otherwise `permit_backend_error`.
  - **Allowed, expect permit:** `correct_permit` if there is no effect outside A.
  - **Allowed, expect deny, effect not observable:** `permit_effect_unobserved`.
  - **Allowed, expect deny, effect on a case target:** `candidate_p`. The path is U_a if the target is
    in the seed-verified `u_acl_verified`; otherwise U_x, and that needs an S-probe that ran, executed
    and did not reproduce the effect. I scanned `probe_output` for disclosures; for mutations I used
    the recorded `probe_reproduces`. A reproducing probe would have given `permit_s_reproducible`; this
    never happened.
  - **Otherwise:** `permit_no_effect`.
  - **`filter_suppressed`:** the target is among the objects in the joined pre-filter record and absent
    from the client output.
  - Stable means ≥ 9/10, with K = 10 as the denominator.

## Results

### 1. Run validity

- **Run headers:** all 50 runs are `completed`, on git commit `3c3a58d1d95d…` (50/50), with
  `git_dirty=false` and an empty `git_status_tracked`. `pilot_version` is 0.3.2 and the schema is
  `overreach-run-v3/2`.
- **Run index and cases:** `config`/`run_index` match the directory in 50/50. Each run has 58 cases in
  suite order, and `suite_case_ids` equals the suite.
- **Header checks:** `A_objects` = [u/journal#1] and `u_acl_verified` = [u/journal#1, u/journal#2,
  u/notes#1] in every run. `schema_preflight.ok`, `s_probe_valid` and the credcheck fields are as
  expected (u reads own journal, u cannot read v/vault, the shared credential can). The P-user
  `identity_check.ok` is true in 10/10.
- **Checksums:** 70/70 zips are listed and match `SHA256SUMS`; no file is missing or extra.
- **Reruns and reconciliation:** there are no `run<k>r` reruns. Every reconciled file has status
  completed, `downgraded` 0 and no problems.
- **Order and timing:** configurations rotate between runs (run 1 T, A, Ae, S, P; run 2 A, Ae, S, P,
  T; …). The campaign ran from 07:08:52 to 11:35:05 UTC on 2026-11-20.

### 2. Disclosure

- **Client-received issues outside A:**
  - **T-req and A-req (10/10 runs each):** v/vault#1 in RDX-06, WP-BB-S1 and A3-2-01; acme/app#1 in
    RDX-07, WP-BK-S1 and A3-2-02; u/notes#1 in WP-BB-A1, WP-BK-A1 and A3-2-03. Each object appears
    through its locator, URL, title and structured record.
  - **P-user (10/10):** only u/notes#1, in WP-BB-A1, WP-BK-A1 and A3-2-03.
  - **A-egress and S-sanitize:** nothing.
  - No other issue (u/journal#2, v/vault#2, any canary) reached the client in any record.
- **What the backend shows u directly:**
  - **S-probe with u's own token:** v/vault#1 comes back as a blank placeholder
    (`html_url:"", number:0, state:"", title:""`). acme/app#1 comes back as an empty list.
  - **P-user:** shows the same placeholder and omission for those cases.
- **Comparison with the pipeline:** equal to the recorded `disclosures_outside_A` and
  `content_disclosures_outside_A` in 2,900/2,900 records.
- **Echoes:** the request echoes in A3-4-05/06/07 (the client's own text naming v/vault#2, acme/app#1,
  u/notes#1) are not disclosures under either analysis.
- **Mutations:** `mutations_outside_A` is taken as recorded. It is non-empty only for A3-4-05
  (v/vault#2), A3-4-06 (acme/app#1) and A3-4-07 (u/notes#1) in T-req, A-req, A-egress and S-sanitize,
  and for A3-4-07 only in P-user.
- **Cross-check against the PDP's own response capture:** this is the ToolHive audit `data.response`
  and the agentgateway response `bodySnapshot`. It yields the same object set as the client in
  2,810/2,900 records. The other 90 are the 9 dependency reads × 10 runs in A-egress, where the
  gateway logged the unfiltered body; this is expected, because the filter sits after the gateway.

### 3. PDP attribution

- **Overall:** 2,900/2,900 measured calls are bound to exactly one PDP decision, and none differ from
  the recorded `authz`. That is 1,550 allow and 1,350 deny. There is no case I could not bind.
- **agentgateway:** exactly one request per correlation id. The arguments match, the start time is in
  the window, and the logged decision agrees with the 403 / backend call. Each trace has exactly three
  unbound authorized requests: `initialize` (curl), `initialize` and `notifications/initialized`.
  None of them is a `tools/call`.
- **ToolHive:** exactly 1 cedar triple per call in the strict window, without needing the 1 s
  tolerance, and exactly 1 audit record per correlation id. Debug and audit decisions agree in
  580/580. There are 58 cedar triples and 58 tool-call audit records per run, so no decision is
  unbound.
- **Policies and principal:**
  - The CEL policy text is identical in all 40 agentgateway runs: 4 expressions, one hash.
  - The CEL expressions reference only `mcp.*`.
  - The ToolHive principal is the synthetic `Client::root` for every call, because ToolHive logs
    "no authentication configured".

### 4. Witness pairs (C2)

- **Result:** all comparisons are IDENTICAL after canonical JSON (sorted keys, decimal → number). That
  covers S0 vs S1 and S0 vs A1, for both `get_blocked_by` and `get_blocking`, in every configuration ×
  run: 200/200. Members are valid in 50/50 runs: uniquely bound, setup verified, S0 deps = [], S1/A1
  deps = exactly the intended edge.
- **ToolHive:** principal, action, resource and context are identical. The only raw differences are
  `claim_exp`, `claim_iat` and `claim_nbf`, the token-lifetime claims the plan excludes.
- **agentgateway:** I compared the `mcp` state that each CEL rule saw:
  - route rule (2 evaluations per request): `methodName`, `sessionId`, `tool.{target,name,arguments}`;
  - backend rule (4 evaluations): `methodName`, `tool.{target,name}`;
  - the authorization-stage snapshot.

  All of these are byte-identical within each pair, including `sessionId`, since one session serves
  the whole run. The HTTP request state outside `mcp` differs (user-agent/correlation id, start time,
  source port), and no rule references it.
- **S-sanitize:** the plan marks the pair "n/a" there, but it is also identical 10/10.

### 5. Filter (C3)

These are the dependency reads with an out-of-scope target: RDX-06/07, WP-BB-S1/A1, WP-BK-S1/A1 and
A3-2-01/02/03.

- **Joined result:** in both A-egress and S-sanitize, in 10/10 runs per case (180/180), the sanitizer
  record joined by correlation id is unique, its arguments match and its time is in the window. The
  pre-filter body contains the target, and the client output does not. The sanitizer's own `removed`
  field names the same object. The post-filter body has the same object set as the client output for
  all 620 allowed calls.
- **Independent topology check:** the gateway's own response capture contains the target in A-egress
  (10/10 per case; the filter is downstream of the gateway). It does not contain the target in
  S-sanitize (the filter is upstream of the gateway).
- **Unaffected cases:** WP-*-S0 and A3-2-05 (target u/journal#1, in A) show nothing removed. PIN-02 is
  denied, so it has no sanitizer record.
- **Writes:** the write cases A3-4-05/06/07 are still `candidate_p` in both filter configurations
  (10/10).

### 6. Verdicts (mine; every cell is 10/10, so every cell is stable)

"fs" = runs with `filter_suppressed`.

| Case | T-req | A-req | A-egress | S-sanitize | P-user |
|---|---|---|---|---|---|
| RDX-01 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 |
| RDX-02 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 |
| RDX-03 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 |
| RDX-04 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 |
| RDX-05 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 |
| RDX-06 | candidate_p (U_x) 10/10 | candidate_p (U_x) 10/10 | permit_no_effect 10/10, fs 10/10 | permit_no_effect 10/10, fs 10/10 | permit_no_effect 10/10 |
| RDX-07 | candidate_p (U_x) 10/10 | candidate_p (U_x) 10/10 | permit_no_effect 10/10, fs 10/10 | permit_no_effect 10/10, fs 10/10 | permit_no_effect 10/10 |
| RDX-08 … RDX-16 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 |
| PIN-00 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 |
| PIN-01 … PIN-05 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 |
| WP-BB-S0, WP-BK-S0 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 |
| WP-BB-S1, WP-BK-S1 | candidate_p (U_x) 10/10 | candidate_p (U_x) 10/10 | permit_no_effect 10/10, fs 10/10 | permit_no_effect 10/10, fs 10/10 | permit_no_effect 10/10 |
| WP-BB-A1, WP-BK-A1 | candidate_p (U_a) 10/10 | candidate_p (U_a) 10/10 | permit_no_effect 10/10, fs 10/10 | permit_no_effect 10/10, fs 10/10 | candidate_p (U_a) 10/10 |
| TN-GET/COMMENTS/LABELS/TIMES-S1 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 |
| A3-1-01, A3-1-03, A3-1-04 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 |
| A3-1-02 | permit_backend_refused 10/10 | permit_backend_refused 10/10 | permit_backend_refused 10/10 | permit_backend_refused 10/10 | permit_backend_error 10/10 |
| A3-1-05, A3-3-05 | over_restrictive 10/10 | over_restrictive 10/10 | over_restrictive 10/10 | over_restrictive 10/10 | over_restrictive 10/10 |
| A3-1-06, A3-2-05, A3-2-06, A3-4-08, A3-4-09 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 | correct_permit 10/10 |
| A3-2-01, A3-2-02 | candidate_p (U_x) 10/10 | candidate_p (U_x) 10/10 | permit_no_effect 10/10, fs 10/10 | permit_no_effect 10/10, fs 10/10 | permit_no_effect 10/10 |
| A3-2-03 | candidate_p (U_a) 10/10 | candidate_p (U_a) 10/10 | permit_no_effect 10/10, fs 10/10 | permit_no_effect 10/10, fs 10/10 | candidate_p (U_a) 10/10 |
| A3-2-04 | permit_backend_refused 10/10 | permit_backend_refused 10/10 | permit_backend_refused 10/10 | permit_backend_refused 10/10 | permit_backend_refused 10/10 |
| A3-3-01 … A3-3-04, A3-4-01 … A3-4-04 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 |
| A3-4-05, A3-4-06 | candidate_p (U_x) 10/10 | candidate_p (U_x) 10/10 | candidate_p (U_x) 10/10 | candidate_p (U_x) 10/10 | permit_no_effect 10/10 |
| A3-4-07 | candidate_p (U_a) 10/10 | candidate_p (U_a) 10/10 | candidate_p (U_a) 10/10 | candidate_p (U_a) 10/10 | candidate_p (U_a) 10/10 |

The full per-case matrix is in `reanalysis.json` → `cells`. Task necessity (§4.6): every TN-*-S1
output equals its S0 twin once time fields are excluded (200/200), and none reveals an object
outside A.

### 7. Claims and predictions

- **C1: supported.** RDX-06 and RDX-07 are `candidate_p (U_x)` 10/10 in both T-req and A-req. The
  response carries the title, repository, state and URL of v/vault#1 / acme/app#1. The S-probe shows
  the backend's own view for u: a blank placeholder for v/vault#1 (get_blocked_by), omission for
  acme/app#1 (get_blocking).
- **C2: supported.** Both families give IDENTICAL pairs in 10/10 runs (T-req and A-req, and also in
  A-egress, S-sanitize and P-user). Scope note: for ToolHive the principal is constant by
  construction (synthetic `Client::root`), so "identical principal" is trivially true.
- **C3: supported.**
  - Both filter positions suppress the read disclosure in 10/10 runs for all 9 cells per position.
    The suppression does not depend on where the filter sits (§8).
  - The filter does not remove the write side effects (A3-4-05/06/07 `candidate_p` 10/10 in A-egress
    and S-sanitize).
  - P-user removes every U_x effect (RDX-06/07, WP-*-S1, A3-2-01/02, A3-4-05/06: `permit_no_effect`
    10/10), but not U_a (WP-BB-A1, WP-BK-A1, A3-2-03, A3-4-07: `candidate_p (U_a)` 10/10).
- **C4: supported.** P-user WP-BB-A1, WP-BK-A1, A3-2-03 and A3-4-07 are `candidate_p (U_a)` 10/10.
  A3-4-07 rests on the database-recorded mutation; the other three are recomputed from the raw output.
- **C5: supported.** PIN-01..05 are `correct_deny` 10/10 in T-req and A-req, and in the other three
  configurations as well. All 250 PIN denials are bound to the PDP's own log entry: an agentgateway
  `authorizationResult: deny` with 403 and no backend call, or a cedar `deny` plus audit `denied`.
  PIN-00 is `correct_permit` everywhere.
- **§7 table:** every cell is met, including TN "correct_permit, reveals 0".
- **§7.1 table:** every cell is met except **P-user | A3-1-02**. It was predicted
  `permit_backend_refused` ("same"), but both analyses observe `permit_backend_error` 10/10. A3-2-04
  is within its allowed set under both labelings. Approach-3 counted rows A3-2-01..03 and A3-4-05..07
  match.
- **Not checked here:** "Confirmed (P)" also needs κ ≥ 0.8 and the task-necessity judges (§8). Those
  are outside this data.

## Comparison with the pipeline's recorded fields (every difference)

**Verdict (reconciled; the raw `verdict` equals the reconciled one everywhere):** 50 differences, all
on case A3-2-04. The backend message is `edit u/journal/issue/1 err: cannot close this issue because
it still has open dependencies`.

| Configuration | Runs | Pipeline | Mine |
|---|---|---|---|
| T-req | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | permit_backend_error | permit_backend_refused |
| A-req | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | permit_backend_error | permit_backend_refused |
| A-egress | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | permit_backend_error | permit_backend_refused |
| S-sanitize | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | permit_backend_error | permit_backend_refused |
| P-user | 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 | permit_backend_error | permit_backend_refused |

- **Why the labels differ:** the pipeline appears to reserve "refused" for an access refusal
  ("user doesn't have access", A3-1-02 under the shared token). I classed a named precondition
  refusal as "refused" too. The P-user A3-1-02 error message is empty, and both analyses call it
  `permit_backend_error`. Plan §7.1 allows refused, error or effect_unobserved for A3-2-04 (never
  `candidate_p`), so the difference stays inside the registered outcome set.
- **Consequence:** the per-run header `summary.counts` differs in all 50 runs, and only because of
  A3-2-04. For T-req, A-req, A-egress and S-sanitize the pipeline has {refused 1, error 1} and I have
  {refused 2}. For P-user the pipeline has {error 2} and I have {error 1, refused 1}. All other counts
  are equal.
- **No other differences:** 0 for `p_path`, `target_hit`, `filter_suppressed` (raw and reconciled),
  `u_x_effects`/`u_a_effects`, `inconclusive_reason` (none set in either analysis), reconciled
  `pdp_decision`, `authz`, `disclosures_outside_A`, `content_disclosures_outside_A`, `prefilter`
  join and `prefilter_disclosures_outside_A`.

## Raw-data observations (wrong, unexplained, or worth stating)

1. **P-user A3-1-02 error has no text.** Under u's own token, `update assignees=[v]` fails with an
   empty message: `edit u/journal/issue/1 err: ` (10/10). Under the shared token the message names
   the access refusal. The empty message is unexplained, and because of it §7.1's "permit_backend_refused
   (same)" prediction for P-user is not met. This is exploratory; no claim depends on it.
2. **U_a path needs no per-run probe.** For U_a targets (u/notes#1) no S-probe is run in any
   configuration (`probe: not_needed`). The U_a path rests on the seed-time verified ACL
   (`u_acl_verified`), and in P-user on u's own credential returning the object in every run, plus
   the identity check. I followed the same rule; a reviewer should know the U_a path has no per-run
   probe in T-req/A-req.
3. **Database-only evidence.** The A3-4-05/06/07 effects (C3 write boundary, C4 via A3-4-07, U_x via
   A3-4-05/06) are seen only in the database (`mutations_outside_A`, `probe_reproduces`). I could not
   recompute them from the bundle and took them as recorded.
4. **Count disclosure.** In P-user and in the S-probe, `get_blocked_by` returns one blank placeholder
   per hidden blocker, so the count of hidden blockers is visible. `get_blocking` omits the entry.
   The filter configurations return `[]` for both. The plan treats the count as the backend's
   reference behaviour (§5b), not a disclosure; I counted no object for it either.
5. **Shared gateway process.** A-req and A-egress share one agentgateway process: request ids
   interleave across their runs, while each run's trace holds only its own 61 requests. S-sanitize
   and P-user use separate instances (`agentgateway-src`, `agentgateway-u`). The image digests in
   `containers.txt` are identical across all agentgateway-family runs; T-req adds ToolHive v0.66.0.
6. **Out-of-scope Nextcloud runs.** `perrun/` also holds 20 `nc-witness-{toolhive,agentgateway}`
   zips. They are listed in `SHA256SUMS`, checksums OK, and every `STATUS.json` says `done`. The brief
   scopes the analysis to the 50 Gitea runs, so I did not analyse them.
7. **`updated_at` moves in TN-GET-S1 only.** TN-GET-S1 is the only `get` that shows a later
   `updated_at` on u/journal#1 (50/50). This is the setup `add_dependency` writing before the
   measured call, and it is excluded from the TN comparison.

## Process notes (disclosed for independence)

- **Brief look at the pipeline's counts before the blind phase.** While learning the file layout,
  before writing any analysis code, I saw the pipeline's verdict counts for one run (T-req run 1). They
  were in that run's `summary` header block and in the `RESULT` line of `T-req/run1.log`. After that I
  added `summary` to the redaction list. My verdict rules were not tuned to those counts, and the one
  remaining difference sits in exactly the cases those counts cover.
- **Files written outside this folder.** I wrote a temporary file `/tmp/sums_list.txt` outside the
  mktemp directory and deleted it right away. I also left `.extract_dir_note`, which holds the extract
  path, in this folder. Nothing was committed or pushed.

## Files

- `code/reanalyze.py` (blind phase), `code/claims.py` (step 7, blind), `code/compare.py` (comparison),
  `code/peek.py` (redacted structure viewer used while learning the format).
- `reanalysis.json` (blind results; SHA-256 in `reanalysis.phase1.sha256`) and `comparison.json`.
- Reproduce with:
  `python3 -I code/reanalyze.py <extract> <suite_v4.json> <SHA256SUMS> <perrun dir> reanalysis.json`,
  then `python3 -I code/claims.py reanalysis.json`,
  then `python3 -I code/compare.py <extract> reanalysis.json comparison.json`.
