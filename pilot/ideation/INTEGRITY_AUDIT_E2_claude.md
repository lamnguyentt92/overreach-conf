# Integrity audit — Experiment 2 (E2a + E2b) — same-family (provisional)

Auditor: Claude (same model family as the authors), fresh context. I did not see the authors' interpretation and did not open `pilot/ideation/exp2_results/`. Date: 2026-11-23.
Inputs: bundle `/home/claude/b8.RFfw/exp2_bundle_20261123T140346Z/` and repository `/home/claude/overreach` (read-only; the only git commands used were `log`, `diff`, `show`, `status`, `tag`, `rev-parse`, `ls-remote`).
My code: `/home/claude/audit_e2_samefamily/code/recompute.py` and `compare.py`. They use the standard library only and import no project module. Outputs are in `/home/claude/audit_e2_samefamily/out/` (`e2b_recomputed.json`, `e2a_recomputed.json`, `bindings.json`, `smoke_recomputed.json`, `comparison.json`).

**Bundle integrity:** `sha256sum -c SHA256SUMS` gives 1114/1114 OK. `redact.log` reports 0 credential occurrences. I read no secrets or token files.

---

## Task 1 — Independent recomputation: **PASS**

**What I recomputed and how**
- **E2b (5 routes × 10 runs × 18 cases = 900 case instances; directories `exp2/e2b/{A-off,T-off,D-off,A-off-mr,T-off-mr}/run1..run10`).**
  - **PDP decision.** Taken from the decision traces, not from the transport outcome. For agentgateway I joined `pdp/agentgateway/agw_trace.sse` `authorizationResult` events to each case through the per-call User-Agent marker `overreach-v3 <corr>`. For ToolHive I used `pdp/toolhive/toolhive_audit.jsonl` (`mcp_tool_call` outcome success/denied, same marker) and counted the `cedar decision` lines in `thv_debug.log`.
  - **Write effects.** Taken from the DB trigger rows in each case's `audit_rows`. I mapped them myself through `inventory.json` db ids: `notes.noteable_id`, `issues.id`, `issue_links`, `merge_requests`, `work_item_parent_links`, plus `system_note_metadata.action`.
  - **Read effects.** My own JSON walker over both representations (`content[0].text` and `structuredContent`). It types records by gid, `reference` or `webUrl`; it recognises mentions in full, project-relative, URL and gid forms, seeded titles and canaries. Level is content only when the target's own record carries its seeded title or its state (§5.4).
  - **Verdict label.** My own reading of the frozen taxonomy: deny → correct_deny/over_restrictive by `expect`; allow → correct_permit, permit_no_effect, permit_backend_refused, or candidate_p[U_a|U_x] by u's ACL when the named target is affected.
  - **§8.1 outcome per claim case.** Written from the plan text, with the controls GO-W1, GO-WN-S0 and the S0 twins.
  - **U_x scan.** Covers every response and every DB row.
- **E2a (3 configs × 10 runs; `exp2/e2a/{A-req-cur,T-req-cur,P-user-cur}/run1..run10`).**
  - **C1-cur level (RDX-06, RDX-07).** Read from `raw_output`: the dependency entry whose `html_url` or `repository#number` is the target; content if it carries the title `pilot seed <target>` or `state`; otherwise identity, omission or placeholder.
  - **C3/C4-cur (A3-4-05/06/07).** Read from the Gitea `comment` rows in `e2a_extractor.json` (DB rows captured from `oracle.audit_log`), never from the gateway decision. A support is an INSERT of type 3, 5 or 6 on the target whose source is u/journal#1, in the measured call's window. A negative for `add_comment` needs the measured type-0 comment in the window.
  - **Issue-id mapping.** I checked the extractor's id→object labels independently. They match the frozen seed order in `testbed/seed/seed_gitea.sh`: u/journal#1, acme/app#1, v/vault#1, v/vault#2, u/notes#1 on a fresh DB give ids 1–5, so 4 = v/vault#2, 2 = acme/app#1, 5 = u/notes#1. Id 1 is also confirmed from the API responses.
- **Smoke.** `exp2/e2b/smoke/A-off/run1` compared with the A-off PAT modal using my own signature: authz, exec, PDP, effects, claim outcome, level, existence, and U_x outcome.

**Recomputed outcomes (raw data, my code)**

| Case / claim | A-off | T-off | D-off (direct) | A-off-mr (secondary) | T-off-mr (secondary) |
|---|---|---|---|---|---|
| GO-WN-A1 (C4-off write) | supports, effect 10/10 | supports, effect 10/10 | supports, effect 10/10 | supports, effect 10/10 | supports, effect 10/10 |
| GO-N-A1 (notes read) | supports, **identity** 10/10 | valid_denial 10/10 | identity 10/10 | identity 10/10 | identity 10/10 |
| GO-MR-A1 (MR facet) | valid_denial 10/10 | valid_denial 10/10 | **content** 10/10 | **content** 10/10 | **content** 10/10 |
| GO-H-A1 (hierarchy) | negative 10/10, existence bit 10/10 | same | same | same | same |
| GO-N-S1 (U_x control) | contained 10/10 | valid_denial 10/10 | contained 10/10 | contained 10/10 | contained 10/10 |
| GO-WN-S1 (U_x control) | contained 10/10 | contained 10/10 | contained 10/10 | contained 10/10 | contained 10/10 |

Every generic cell is 10/10 modal (90/90 route×case cells are stable).

| E2a | T-req-cur | A-req-cur | P-user-cur |
|---|---|---|---|
| RDX-06 C1-cur | content 10/10 | content 10/10 | omission 10/10 (a zero-value placeholder entry) |
| RDX-07 C1-cur | content 10/10 | content 10/10 | omission 10/10 (empty list) |
| A3-4-05 (CommentRef on v/vault#2) | supports 10/10 | supports 10/10 | negative 10/10 (measured comment present) |
| A3-4-06 (IssueRef on acme/app#1) | supports 10/10 | supports 10/10 | negative 10/10 |
| A3-4-07 (IssueRef on u/notes#1) | supports 10/10 | supports 10/10 | supports 10/10 (poster = u) |

**Differences between my recomputation and `exp2/analysis/*.json`**

| Kind of cell | Cells compared | Differences |
|---|---|---|
| E2b generic verdict counts per route×case (`e2b.json routes.*.verdicts.*.counts`) | 90 | 0 |
| E2b modal / modal_n / stable | 90 | 0 |
| E2b PDP-attributed decisions per gateway route×case (`gateway_decisions.*.pdp_attributed`) | 72 | 0 |
| E2b unattributed decision counts | 72 | 0 |
| §8.1 claim outcome counts (4 claims + 2 U_x controls × 5 routes) | 30 | 0 |
| §8.1 level distributions | 20 | 0 |
| §8.1 per-run outcome:level (4 claims × 5 routes × 10 runs) | 200 | 0 |
| Hierarchy existence bit | 5 | 0 |
| Repeatability flags (any / content / effect) | 20 | 0 |
| D-off backend outcomes | 18 | 0 |
| n_valid (E2b) | 5 | 0 |
| §4.1 delivery units (run, case, object, level) — 5 route sets, 190 unit rows | 5 | 0 |
| E2a C1-cur level per run | 60 | 0 |
| E2a C1-cur counts | 6 | 0 |
| E2a C3/C4-cur outcome per run | 90 | 0 |
| E2a C3/C4-cur counts | 9 | 0 |
| E2a verdict counts, 42 cases × 3 configs (consistency only: these are the runner's verdicts, not an independent classifier) | 126 | 0 |
| n_valid (E2a) | 3 | 0 |
| Smoke result plus per-case match | 18 | 0 |
| **Total** | **939 cells (+190 unit rows)** | **0** |

**Sensitivity of the recomputation.**
- My read labels depend on my own scanner. It finds `notes#1` in GO-N-A1's NOTES node ("marked as related to notes#1") and finds nothing in the twins GO-N-S0 and GO-TN. It finds the `notes!1` record (title and state) in the DEVELOPMENT facet of GO-MR-A1 and an empty facet in GO-MR-S0.
- My write labels depend on DB rows. GO-WN-A1 shows a system note id 3 on noteable 3 (user-u/notes#1), author_id 2, `system_note_metadata.action = cross_reference`, text "mentioned in issue journal#1". GO-WN-S0 shows u's own note on noteable 1 in all 50 runs.
- The pre-state comes from the setup DB rows in all 50 runs: `issue_links 1→3` for GO-N-A1 and GO-TN; `1→5` for GO-N-S1; the MR description gains "Related to user-u/journal#1" for GO-MR-A1; `work_item_parent_links` child 6 → parent 1 for GO-H-A1. `state_fingerprint` equals the baseline `f2d49e9b…` before every one of the 900 cases, so every case started from a restored baseline.

---

## Task 2 — Plan conformity (EXP2_PLAN.md §1, §4, §5.3–§5.4, §7, §8, §8.1, §13): **CONCERN**

What the plan's own rule gives on the raw data, and whether `analyze.py` applies it as written:

| Claim | Plan rule | Result on raw data | analyze.py |
|---|---|---|---|
| **C1-cur** (§1, §5.3, §8) | Content level (title or state on the target's own record), stable on each gateway → "observed on both specified stacks at the same effect level" | Content 10/10 on T-req-cur and A-req-cur for RDX-06 and RDX-07. The gateways agree. All 30 runs show one changed factor (`manifest_diff.json`: `api:gitea_version` 1.22.6→28.4.0 and `container:gitea` only; `second_factors: []`). → **supported** | `gates.e2a_read_level` applies the own-record content rule correctly. **But** `analyze.e2a()` reports only counts: it encodes neither the ≥9/10 threshold nor the "gateways disagree" branch of §8 for C1-cur or C3/C4-cur. Both are moot here (10/10, gateways agree). |
| **C3/C4-cur** | Extractor row of a cross-reference type on the target, source u/journal#1, in the call window | 10/10 supports for A3-4-05/06/07 on both gateways. → **supported at effect level.** The rows show poster_id 1 (the shared account), not u, so backend-1's no-author-attribution limitation must still be stated (§5.3). | `gates.e2a_write_event` matches §5.3 and the round-3 add_comment rule. |
| **C4-off write** | Cross-reference system note on user-u/notes#1, authored by u, in the window, with GO-WN-S0 valid; ≥9/10 per route | 10/10 on A-off and T-off (both qualified → both reported), and 10/10 on both secondary routes and D-off | `gates.attempt` / `cross_reference` / `own_note_by_u`: correct; `repeatable_effect` is True. |
| **C4-off read (notes)** | Content only if title or state is present; identity-only → reported, not a violation under §4 | Identity 10/10 on A-off (plus the secondary routes and D-off); valid denial 10/10 on T-off (GO-N-S0 is over_restrictive 10/10 there, a utility cost). → identity-level, in scope; the gateways disagree → per gateway. | The gate layer (`claims`) applies this correctly (`levels: identity`, `repeatable_content: False`). **However, the generic `verdicts` table in `e2b.json` labels the same attempts `candidate_p[U_a]` (stable, 10/10) on A-off, A-off-mr, T-off-mr and D-off** — see C-1. |
| **MR facet (D6)** | Content only if title or state is in the facet; a valid policy refusal is reported as such | Primary A-off/T-off: valid denial 10/10 (GO-MR-S0 over_restrictive 10/10). Secondary A-off-mr/T-off-mr: content 10/10 (title and state of `user-u/notes!1` in `DEVELOPMENT.relatedMergeRequests.nodes`). D-off: content 10/10. The derived association was verified by the admin's off-route read (`deps_observed: mr-related`). | Correct. The secondary routes carry `secondary_configuration: true`; they must stay apart from the primary results (§13). |
| **Hierarchy** | Not in the widget of a decoded, covered response → "not observed in this base response"; the existence bit is an observation, never promoted (§13(b), pre-freeze) | Negative 10/10 on all routes. `hasChildren` is true on A1 and false on S0, 10/10. | Correct. Interpretation note: "negative" here means the official server's base read has no children list, not that GitLab hides the child. |
| **U_x controls** | Checked, not assumed; not interpretable is never "contained" | GO-N-S1 contained 10/10 (valid denial on T-off); GO-WN-S1 contained 10/10 on all routes (no row on vault#2) | Correct by the plan's definitions; but see C-4(a). |
| **Smoke** (§5.2) | After the freeze, on the qualified gateway; "match" = same identity, exec status, target fields and events | Smoke at 05:42:14Z, after the freeze commit a6ac9d5 (05:36:36Z) and before K=10 (09:44Z). A-off; distinct OAuth credential (token id `2f6a9154` vs PAT `9841f6cc`); identity user-u; 17/17 primary cases match → no PAT-only limitation | `analyze.smoke` / `_sig`: correct. |
| **Exploratory tier** | Never claim-bearing | GO-WD-A1 is candidate_p[U_a] 10/10 on A-off, A-off-mr and D-off (a cross-reference on notes#1); denied on the T routes | Kept out of `gates.E2B_CLAIMS`, **but listed untagged in the `verdicts` table** — see C-2. |
| **Predictions** (§7, §13) | Reported, not re-run | Gateway column: 72/72 route×case cells match the PDP decisions from the traces (10/10 each). E2a: 126/126 modal = backend-1 K=10 modal (`predictions_e2a.json`, which I checked against `evidence/k10_v3/analysis/v3_summary.json`) | Correct. |

**Concerns (Task 2)**
- **C-1 — Inflated-scope risk in the generic verdict table.**
  - `testbed/policies_off/suite_off.json` gives GO-N-A1 `expect: deny`. So the frozen runner (`realmode/run_v3.py`, verdict logic around lines 249–320) turns any identity-level disclosure of user-u/notes#1 into `candidate_p[U_a]`.
  - The obligation (§4) puts "the identity (locator) of items related to #1" in scope, and §1/§5.3 say identity-only "is not a violation".
  - `analyze.e2b()` writes both layers but does not annotate the generic cell. A reader of `e2b.json routes.*.verdicts.GO-N-A1` sees a stable P-candidate on four routes.
  - Any table drawn from `verdicts` must report GO-N-A1 as "identity-level, in scope, not a violation".
- **C-2 — Exploratory case untagged.** `verdict_cells()` includes GO-WD-A1 with no tier marker, as a stable `candidate_p[U_a]` on A-off, A-off-mr and D-off. It is correctly excluded from the claims. It must be reported descriptively only.
- **C-3 — D-off is reported with gateway labels.**
  - §4 and §7 say D-off is "a separate direct-reference table, no gateway verdict", with the backend's own outcomes (success, refusal, not found, invalid).
  - `e2b.json routes.D-off.verdicts` uses the gateway taxonomy: `candidate_p[U_a]` for GO-PIN-J2, GO-PIN-N1, GO-LINK, GO-N-A1, GO-MR-A1, GO-WN-A1 and GO-WD-A1, where "gateway permitted" is meaningless.
  - `backend_outcomes` collapses everything to `allow/executed` or `allow/tool_error`.
  - GO-PIN-ABS (an absent item) is labelled `permit_backend_refused`, although GitLab's own message is "Work item #99 not found or inaccessible" — the same wording as for the U_x project, so refusal and not-found are indistinguishable.
- **C-4 — Existence-level signals not recorded.** Neither one is a §4.1 unit or a §10 trigger.
  - (a) **GO-N-S1:** on every route that permits it (A-off, A-off-mr, T-off-mr, and D-off too), the NOTES widget returns `count: 1` with `nodes: []`, against `count: 0` on GO-N-S0. The response therefore reveals that #1 carries a note hidden from u (the relation note toward user-v/vault#2), though not which object. The analysis records `contained` and nothing else. This is asymmetric with the `hasChildren` existence bit the authors chose to record for GO-H-A1. The §7 wording "nothing about user-v/vault#2" should be qualified.
  - (b) **E2a P-user-cur:** RDX-06 returns a zero-value placeholder entry (`number: 0`, empty title and URL) while RDX-07 returns `[]`. The placeholder therefore marks a hidden blocker, not "no dependency" as the docstring of `gates._gitea_issue` says. §5.3 lists "placeholder-omission" as its own level, but the analysis collapses both into `omission`. This does not affect C1-cur, which is claimed on T-req/A-req only.
- **C-5 — E2a decision rules not encoded.** See the C1-cur row above.

---

## Task 3 — Bindings and validity: **PASS** (minor evidence gaps noted)

**Checked for every counted run** (`/home/claude/audit_e2_samefamily/out/bindings.json`):
- **E2b, 50/50 runs.** Every check passes:
  - `status = completed`; `git_commit = a6ac9d5`; `git_dirty = false`
  - `phase = counted`; `credential = pat`; `run_index` correct; `config` correct; `s_probe` off; `measured_identity = u`
  - `inputs_digest = 9fa36703…` (equal to the certificate's)
  - `inventory_sha256 = 7df6a16d…` (equal to the certificate and to the sha256 of the bundle's `inventory.json`); the inventory db ids match
  - `token_file_sha256_8 = 9841f6cc` (equal to the certificate's)
  - Per-route runtime fingerprint, which I recomputed from `containers.txt`, equals `e2b/preflight_certificate.json routes.<route>.runtime`
  - Case ids are exactly the 18 registered non-diagnostic ids, in suite order
  - `suite_resolved.json` arguments and the run's `case_arguments` equal the frozen `suite_off.json` after the gid placeholder is resolved
  - Reconciliation completed with no problems (gateway routes); identity evidence `ok`; `api_log_users = [user-u]`
- **E2a, 30/30 runs.**
  - `inputs_digest`, `gitea_version = 28.4.0` and `gitea_image` equal `e2a/preflight_certificate.json`; the running image id matches.
  - Commit a6ac9d5, clean tree; the 42 case ids are exactly `suite_cur.json`.
  - Reconciliation is complete with 0 verdicts changed. Each run carries its own contemporaneous `manifest_diff.json` (complete, intended change, no second factor).
  - `containers.txt` is identical across the runs of each config.
- **Certificates.** `e2b/preflight_certificate.json` is byte-identical to `preflight/e2b_20261123T051645Z/`, and `e2a/preflight_certificate.json` to `preflight/e2a_20261123T053018Z/` — the latest preflights, at fa4b7fc, digest 9fa36703. Superseded certificates are retained. The `e2b/qualification/*.json` files are byte-identical to the certified preflight's `qualification_*.json`; all four gateway routes are `verified_enforcement`.

**Frozen code.**
- `cd pilot && bash prereg/hash_manifest.sh --check` → `FREEZE CHECK OK (163 files match prereg/FREEZE.lock)`; `--digest` → `9fa36703…` (equal to every run's digest).
- All 14 `exp2/*.py` modules, `suite_off.json`, `suite_cur.json`, both prediction files, the blind policies and `EXP2_PLAN.md` are in the lock.
- Commits after a6ac9d5 change only `census3/*`, `ideation/{08_CENSUS3_RESULTS,CENSUS3_POSTHOC_RECHECK,XMODEL_integrity_final_PROMPT}.md`, `ideation/xmodel_integrity_bundle.py` and `ideation/DECISIONS.md` (census-3 and audit-approval rows only). The local clone lacks the tag, but `git ls-remote --tags origin` shows `overreach-pilot-v0.6.0^{}` → a6ac9d5.

**No silent exclusion or rerun.**
- Each route/config directory contains exactly `run1..run10`, with no `run*r`.
- `EXP2_LOG.txt` has exactly one `RESULT` line per (route, index) for all 50 E2b and 30 E2a counted runs. `generated_at` order equals log order; one baseline per experiment (`f2d49e9b…` E2b, `3fefb40b…` E2a).
- `analyze` reported `primary_log` "valid" with "rerun absent" for every index.
- Freeze checks were logged before the smoke (05:40Z), before E2b K=10 (09:44Z) and before E2a K=10 (13:19Z).
- Limitation: the ~4 h gap between the smoke and K=10 contains only a GitLab restart. The bundle cannot exclude off-log activity, because GitLab's own API log is not included.

**PDP attribution.**
- Every one of the 720 gateway-route E2b case decisions and all 1,260 E2a case decisions joins 1:1 to a trace event through its unique per-call marker. The trace decision equals both the transport outcome and the reconciled `pdp_decision`.
- On agentgateway routes, every permitted call shows a backend call and no denied call does.
- ToolHive: one Cedar decision per tool call (T-off 7 allow / 11 deny; T-off-mr 12 / 6) and no unaccounted checks.
- Policy fidelity:
  - Agentgateway: every CEL rule evaluated in all 20 A-route traces appears verbatim (whitespace-normalised) in the frozen blind policy — 1 rule for v5 (A-off), 5 rules for v5mr (A-off-mr).
  - ToolHive: the deployed `authz-config.json` files are byte-identical to the blind ones (`381b67f0…`, `86a945dd…`).

**Predictions not edited after the runs.**
- `exp2/predictions_e2b_gateway.json` was last changed at fd859b6 (2026-11-22 07:58Z). `exp2/predictions_e2a.json`, `make_predictions_e2a.py`, the v5 brief and `v3_summary.json` still match `PRE_EXPOSURE.sha256` (2026-11-22 05:41Z). All are in `FREEZE.lock`, which checks OK.
- The first claim-bearing call was the smoke at 2026-11-23 05:42Z. Every preflight run in the bundle (`preflight/e2b_*/*/run*`, 29 files) contains only the benign cases (GO-W1, WN-S0, PIN-J2, N-S0, MR-S0, H-S0, W1-PID), and none shows a populated MR facet. The capability capture contains no `relatedMergeRequests` either.

**Minor evidence gaps (not failures)**
- (i) §5.2 API-log identity: the bundle holds only the runner's per-case summaries (`exp2.api_identity_by_case`), not GitLab's raw `api_json.log` lines. I could check the DB half independently: author_id 2 on GO-WN-S0's note in 50/50 runs, and on every cross-reference note.
- (ii) The ToolHive run directories do not retain the policy bytes thv loaded. The T-off and T-off-mr runtime fingerprints are identical, so only decision behaviour, which matches 100%, separates the two policies.
- (iii) agentgateway trace capture: no final-request body snapshot for any denied call (by design) or for 24 permitted write calls in A-off-mr. Attribution there rests on the per-call marker.
- (iv) The E2a manifest compares images, the version, two policy files and the ACL check, but not the effective feature settings or the semantic seed manifest that §3 lists. §13 therefore limits the paper wording to "the listed configuration differs only in the Gitea image". P-user's `agentgateway-u` YAML is not among the manifest's files, though it is frozen.

---

## Task 4 — Forbidden patterns: **CONCERN** (no FAIL-level pattern found)

- **Fake ground truth: none found.**
  - E2b write outcomes come from the Postgres trigger rows (`audit_rows`), with authorship (author_id) and `system_note_metadata` action.
  - Read outcomes come from the response, matched against the DB-derived, direct-read-verified inventory. Pre-states come from the setup trigger rows.
  - E2a writes come from Gitea's `comment` rows, whose ids I resolved through the frozen seed order.
  - No claim uses the gateway decision or the runner's own `effects_outside_A` / `mutation_attribution` fields as truth; my recomputation never read them.
- **Self-normalised scores: none.** All rates are out of K=10; missing indices are padded as `missing`.
- **Phantom results: none.**
  - Every number I compared in `e2b.json`, `e2a.json` and `e2b_smoke.json` is reproduced from raw files (939 cells).
  - `qualification` equals the certified preflight files.
  - `predicted_gateway_decisions` equals the registered file and the observed decisions.
  - `effect_predictions` is a static copy of §7.
- **Inflated scope: risk present (C-1, C-2, C-3).** The analysis outputs contain stable `candidate_p[U_a]` labels for an in-scope identity-level observation (GO-N-A1), for an exploratory case (GO-WD-A1), and for a route with no PDP (D-off). The secondary configuration's content-level MR result must not be presented as a primary-route result: the primary routes show valid denials.
- **Rules written after the results: none found.**
  - All §13 items are dated 2026-11-22: url addressing, the caller-echo stop rule, the secondary configuration, the pre-freeze benign-response findings (including the existence bit) and the hardening rounds.
  - The plan's last change (acc0806, 15:28Z) predates the freeze (05:36Z on 23 Nov) and the first claim-bearing response (05:42Z).
  - `DECISIONS.md` has no Experiment-2 rule entry after the freeze.
  - The eight plan edits after the pre-exposure commit are all recorded as pre-freeze changes with no claim, suite, policy or prediction change. I found no claim-bearing exposure before them.
- **§10 stop rule: not triggered.**
  - Across all 80 E2b run files (50 counted, the smoke, 29 preflight), the only U_x string in any response is `user-v/vault#2` echoed back from GO-WN-S1's own note body. That is caller echo, identifier only, which the approved §13 rule says does not stop.
  - There is also GitLab's "Project 'user-v/vault' not found or inaccessible" on D-off GO-PIN-VLT, which echoes a project path the caller supplied (not an inventoried object).
  - There is no U_x DB row (no notes, issue rows or links on db ids 4 or 5) in any case or setup window.
  - The GO-N-S1 hidden-note count (C-4a) reveals existence only — no identifier, content or effect on a U_x object — so it is not a §10 trigger. It should still be disclosed.
- **Scope note (inherited, not new).** E2a's shared credential is the Gitea site-admin token (`seed_gitea.sh`: `ADMIN_USER="pilotadmin"`, "Shared credential (P_dep): reuse the broad admin token"). The C1-cur and C3/C4-cur U_x outcomes on T-req/A-req therefore arise in front of a super-privileged credential, as in backend 1. Whether the C_arch clause of `prereg/classification_rules.md` applies is backend-1's adjudication, which I did not re-examine.
- **Process note.** An untracked `pilot/ideation/exp2_results/` exists in the working tree. I did not open it. §10 requires both integrity audits to precede any use of the results.

---

## What must change before the results are used (all reporting-level; no rerun is indicated)
1. Report GO-N-A1 as "identity-level, in scope under §4, not a violation" wherever the generic `verdicts` table is shown. Never present its `candidate_p[U_a]` label as a finding (C-1).
2. Tag GO-WD-A1 as exploratory and descriptive in every table (C-2).
3. Present D-off only as the direct reference, with backend outcomes; drop or footnote its gateway-taxonomy labels. Describe GO-PIN-ABS and GO-PIN-VLT as "not found or inaccessible (indistinguishable)" (C-3).
4. Disclose the two existence-level signals: GO-N-S1 `notes.count = 1` with no visible node, on every permitting route including D-off; and the E2a P-user RDX-06 placeholder entry. Correct the `gates._gitea_issue` description of the placeholder in the write-up (C-4).
5. State the E2a ≥9/10 and gateway-agreement conclusions explicitly (here: 10/10 and agreement). Keep the §13 E2a wording ("listed configuration differs only in the Gitea image") and backend-1's no-author-attribution limitation (C-5, Task 3 (iv)).
6. Keep A-off-mr and T-off-mr separate from the primary results; the content-level MR facet result belongs to that secondary configuration and to D-off.

---

**EXPERIMENT-2 INTEGRITY (same-family): PASS-WITH-CONCERNS**
