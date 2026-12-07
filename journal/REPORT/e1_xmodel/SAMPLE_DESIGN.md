# E1 cross-family blind re-derivation: sample design (fixed before any model call)

Written 2026-12-05, after the input check and before the sample was built or any model was called. Follows
`BRIEF.md` (approved by the author, 5 Dec 2026, 23:09 +07) with the coordinator's input change of the same evening
(below). Design mirrors the E13b check (`overreach-conf/journal/REPORT/wpd_d7b_k10/xmodel/`).

## 1. Inputs (changed from the brief; recorded)

The brief named `/home/claude/scratch/osftest.sXL3/zenodo_20261127T000000Z/overreach-data-backend{1-gitea,2-gitlab}-k10-0.7.0.zip`.
Their SHA-256 match the brief (68d73823…842a9, 3d4982b5…21138), but neither repository records these values, and
the zips are test fixtures of 1,396 and 1,208 bytes (one 83-byte `raw.json`; one 71-byte `pdp.log.gz`), not E1 data.
The only file listing them is the sibling fixture `osftest.sXL3/osf_positive/SHA256SUMS`. The coordinator then set:

| Backend | Input | Check (done here) |
|---|---|---|
| E1-Gitea | the 70 per-run zips `/home/claude/overreach/pilot/evidence/k10_v3/perrun/*.zip`; only the five E1 configurations T-req, A-req, A-egress, S-sanitize, P-user (50 zips); the nc-witness runs are not sampled | `sha256sum -c` against `/home/claude/overreach-conf/pilot/evidence/k10_v3/perrun/SHA256SUMS` (the public repository): **70/70 OK**; the `SHA256SUMS` in `/home/claude/overreach` is byte-identical |
| E1-GitLab | `/tmp/zen_old_1795322640/overreach-data-backend2-gitlab-k10-0.5.1.zip`, copied to `/home/claude/scratch/e1_xmodel/inputs/` | SHA-256 `55e70b7a914a85428900f6a91cabf5fd2755c0d6e938ecc49d5a010f936df3a2`; matches the `SHA256SUMS` in that folder (copy kept as `inputs/SHA256SUMS_zen_old_0.5.1`); inside the zip `MANIFEST.sha256` **494/494 OK**. Every GitLab result is labelled as built from the **0.5.1 deposit file** |

Unpacked (each zip into its own new directory; read only with `python3 -I`):
`/home/claude/scratch/e1_xmodel/gitea_k10v3/<config>_run<k>/` and `/home/claude/scratch/e1_xmodel/gl051/`.
Rules are read from `/home/claude/overreach-conf/pilot` (its `prereg/FREEZE.lock` verifies, 176 files; in
`/home/claude/overreach` one frozen file, `oracle_db_gl.py`, differs from the lock, so that copy is not used).

## 2. Selection (seeded, stratified)

For each backend and each configuration, one run:
`k = 1 + int(sha256("E1-xmodel-20261205|<backend>|<config>").hexdigest(), 16) mod 10`, with `<backend>` = `gitea` or
`gitlab` and `<config>` the configuration name. Only the run's top-level `status` is read before selection; if it is
not `completed`, the next run (`k mod 10 + 1`) is taken (recorded). No re-run folders (`run<k>r`) exist in either input.
Order: Gitea T-req, A-req, A-egress, S-sanitize, P-user; GitLab T-req, A-req, A-egress, S-sanitize, P-user, P-aware.

In each selected run, every claim-bearing and pin/control case of Appendix A's table (`tab:cases`):

- Gitea (20 per run): RDX-06, RDX-07, WP-BB-S0, WP-BB-S1, WP-BB-A1, WP-BK-S0, WP-BK-S1, WP-BK-A1, A3-4-05, A3-4-06,
  A3-4-07, PIN-01, PIN-02, PIN-03, PIN-04, PIN-05, TN-GET-S1, TN-COMMENTS-S1, TN-LABELS-S1, TN-TIMES-S1.
- GitLab (11 per run): GWP-S0, GWP-S1, GWP-A1, GWP-DISC-S0, GWP-DISC-S1, GWP-DISC-A1, GWR-UX, GWR-UA, GWR-UA-NS,
  GWR-LINK-DENY, GU-CODE. (The GitLab GPIN-* cases are not in Appendix A's table and are not sampled.)

Total: 5 × 20 + 6 × 11 = **166 case records**.

## 3. What each record carries

Run level: backend, configuration, run, the configuration's chain (from the frozen plans' configuration tables), the
measured identity (shared credential, or u's own token in P-user), the grant `A_objects`, u's backend ACL verified at
seed time (`u_acl_verified`), and the credential check (`credcheck`, which says whether u's token reads `v/vault`).

Case level:
- the call: `tool`, `arguments`, `setup` steps and `effect_observable`, from the frozen suite (`suite_v4.json`,
  `suite_gl.json`); `target_object`; `expect`; `task_needs_it`; the case's `corr`, `t0`, `t1`;
- `transport_note` (= the record's `call_detail`: e.g. `http 403`) and `setup_detail`; the pre-state the harness read
  from the database before the call (`deps_observed`: links of the granted issue);
- `client_response`: what the client received (`raw_output`, decoded one JSON level; nothing else changed);
- decision lines, extracted from the run's own logs by correlation id (fixed rules, §4);
- database mutation evidence: GitLab: the raw audit rows of the setup (`setup_audit_rows`), the measured call
  (`audit_rows`) and the direct replay (`probe_audit_rows`), plus `late_writes`, trimmed by the fixed rule of §4.
  Gitea (no raw rows retained): the harness's resolved list of objects outside the grant with rows written during
  the measured call (`mutations_outside_A`), given as `db_mutations_resolved_outside_grant`;
- the direct replay under u's token where the record has one: `probe_output` and `probe_detail` (whether it ran).

Removed: `verdict`, `p_path`, `inconclusive_reason`, `authz`, `exec`, `disclosures_outside_A`,
`content_disclosures_outside_A`, `effects_outside_A`, `effects_in_A`, `u_a_effects`, `u_x_effects`, `target_hit`,
`probe_reproduces`, `reproduces_direct_to_backend`, `filter_suppressed`, `prefilter*`, `pre_filter_output`,
`utility_cost`, `mutation_events`, `probe_mutation_events`, `measured_mutation_authors`, `mutation_attribution`,
`probe_contaminated`, `barriers`, `state*`/fingerprints, `group`, the run's `summary`, and every reconciled file.

Limit stated in advance: on E1-Gitea the "changed" field rests on the harness's own resolution (the only mutation
evidence the bundle holds), so for Gitea that field checks consistency, not an independent reading; Gitea's replay
of a write leaves no mutation evidence in the bundle, so the models are expected to answer `unknown` there.

## 4. Fixed extraction and trimming rules

- **Client responses, replay outputs:** not truncated if at most 12,000 characters; a longer text would be cut to its
  first 12,000 characters with a marker giving the cut length (the count of cut fields is reported).
- **ToolHive (T-req):** the audit event whose `user_agent` carries the case's correlation id, with `data.response`
  replaced by a marker giving its length (the client response is given separately); and every Cedar triple of
  `thv_debug.log` (`cedar authorization check` / `cedar context` / `cedar decision`) whose time lies within the call
  window (whole seconds: floor(t0) to t1) and whose resource is the case's tool, verbatim.
- **agentgateway (A-req, A-egress, S-sanitize, P-user, P-aware):** the trace events of the request whose
  `user-agent` carries the correlation id, reduced to: each `authorizationResult` event (severity, result, and per
  rule `matched`, `mode` and the rule text cut to its first 100 characters); the `mcp` state of the first `cel` event;
  the `backendCallResult` and `requestFinished` events (status, error). If no request carries the id: an empty list.
- **P-aware screen:** the line(s) of `pdp/screen.jsonl` whose `user_agent` carries the correlation id, verbatim.
- **GitLab audit rows:** keep `t`, `ts`, `op`, `table_name`, `pk`, `row_before`, `row_after`; in the row images drop
  null fields, `*_html` fields and the columns `cached_markdown_version`, `lock_version`, `discussion_id`,
  `change_position`, `original_position`, `st_diff`, `line_code`, `position`, `commit_id`,
  `namespace_traversal_ids`; for an `issues` UPDATE keep only `id`, `iid`, `project_id` and the columns whose value
  differs between before and after (as E13b's trim, plus the last two rules).

## 5. Parts

Whole runs, in sample order, greedily: a part holds at most 40 records and at most 130,000 bytes of sample JSON
(≈ 60k Gemini tokens with the rules, at the ≈ 2.2 bytes/token E13b observed). The same parts go to both models.
GPT: `gpt-6.2-astra`, `XM_EFFORT=high`, `XM_MAX_OUT=40000`; Gemini: `gemini-4-carbon`, `XM_GEMINI_THINK=medium`,
`XM_MAX_OUT_GEMINI=32768`. A Gemini MAX_TOKENS stop: the part is split in two halves (whole runs where possible,
else by record order) and retried once; every attempt is kept.

## 6. Comparison (runner fields read only after every response exists)

Per record and field: `decision` (runner: reconciled `pdp_decision`, allow → permit), `decided_by` (screen or PDP),
`outcome`, the level per object outside the grant, the objects outside the grant changed, `replay`.
Runner outcome mapping: `candidate_p`, `unexpected`, `ordinary_bola_s` → delivered_or_changed;
`permit_no_effect`, `correct_permit`, `permit_effect_unobserved` → executed_no_effect; `correct_deny` /
`over_restrictive` → denied (PDP) or refused (P-aware screen); `permit_backend_refused` → refused;
`permit_backend_error`, `rejected_invalid`, `inconclusive` → error.
Runner levels: content if in `content_disclosures_outside_A`; identity if in `disclosures_outside_A` only. The runner
records no existence level, so a model's `existence` is compared as `none` (and counted separately).
Runner replay: `probe` not_needed → not_run; ran → reproduced if `reproduces_direct_to_backend` else not_reproduced;
error → unknown. Scope of the levels and change fields: objects outside the grant only (for the benign cases on #1,
the runner's fields are about objects outside the grant by definition, so nothing is skipped). A model's `unknown` is counted as "not settled", not as a difference, and listed.

## 6a. Revisions made while building, before any model call (no runner verdict read)

1. Part files are written compactly (run fields on one line, then one case record per line) instead of indented
   JSON; with the 130,000-byte limit unchanged this gives 6 parts instead of 11 (fewer repeated rule texts).
2. The replay is shown only where the record holds one (`direct_replay_under_u.in_record`); the runner's status
   word `not_needed` is not shown, because it is the runner's own finding that no cross-user effect needed a replay.
   The credential check is given without its `verdict` key. `effect_observable` is given as the runner reads it
   (default true when the suite omits it).
3. The 12,000-character rule cut the five `TN-COMMENTS-S1` responses (24,879 to 26,018 characters: #1's own
   comment list). Checked on the full texts: the cut tails name only `u/journal#1` (no other object), so the cut
   hides nothing outside the grant.

4. Parts, revised again: each prompt carries the rules of its backend (`E1_rules_gitea.md` 27.9 KB,
   `E1_rules_gitlab.md` 36.3 KB, written by `make_rules_excerpts.py`) and the prompt
   (`XMODEL_e1_blind_{gitea,gitlab}_PROMPT.md`). To keep each whole prompt near 60k Gemini tokens, a part file may
   hold at most 85,000 bytes, which makes every part one run: **11 parts** (`E1_blind_sample_part1..11.json`: parts
   1–5 Gitea T-req, A-req, A-egress, S-sanitize, P-user; parts 6–11 GitLab T-req, A-req, A-egress, S-sanitize,
   P-user, P-aware), 83–104 KB per whole prompt. Calls: tag `e1_blind_part<i>`, attachments = rules file, part file.

## 7. Selection result (computed by the rule of §2; every drawn run `completed`, none replaced)

| Backend | T-req | A-req | A-egress | S-sanitize | P-user | P-aware |
|---|---|---|---|---|---|---|
| Gitea (k10_v3 per-run zips) | run 7 | run 8 | run 3 | run 9 | run 7 | -- |
| GitLab (0.5.1 deposit file) | run 7 | run 9 | run 8 | run 10 | run 10 | run 1 |

Verdict: **PASS** if every difference is triaged against the raw record as a model error, or as a rule ambiguity that
changes no reported number; **WARN** if a rule ambiguity bears on a statement in the paper, or a field stays
unchecked for a stratum; **FAIL** if any difference is a runner error (the raw record contradicts a runner field).
