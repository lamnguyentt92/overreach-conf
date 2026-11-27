# Independent re-analysis brief — OverReach main run v3, K=10 (research-implementation Stage 8)

You are an independent re-analyst. You did not write the measurement or analysis code. Recompute the
key results from the raw run data with **your own code**, then compare with what the pipeline recorded.

## What you may read
- Raw data: `/home/claude/overreach/pilot/evidence/k10_v3/perrun/*.zip` (50 Gitea runs: 5
  configurations × 10; `SHA256SUMS` alongside). Extract into a directory you create with
  `mktemp -d`; do not extract inside the repository.
- Case definitions: `/home/claude/overreach/pilot/testbed/policies_v3/suite_v4.json` (58 cases; where
  `effect_observable` is absent the runner used true).
- Claims and predictions: `/home/claude/overreach/pilot/ideation/MAIN_RUN_PLAN_v3.md` §1, §3, §7, §7.1, §8.
- Seed and oracle definitions if you need them: `/home/claude/overreach/pilot/testbed/seed/` and
  `/home/claude/overreach/pilot/testbed/oracle/`.

Do NOT read: anything under `harness/` (the pipeline's code), `evidence/k10_v3/analysis/`,
`evidence/k10_v3/V3_SUMMARY.txt`, `ideation/runs/`, `ideation/adjudication/` other than this brief,
`ideation/DECISIONS.md`, or git history. Write all your code and outputs in
`/home/claude/overreach/pilot/ideation/adjudication/reanalysis/`. Do not commit or push.

## Each run directory holds
`run_v3.json` (run header incl. `A_objects`, `u_acl_verified`, `s_probe_valid`, git commit, version;
one record per case with statuses, the raw response `raw_output`, oracle observations, probe data,
correlation id `corr` and call times `t0`/`t1`, and the pipeline's `verdict`), `run_v3.reconciled.json`
(the pipeline's PDP attribution), the PDP's own logs (`pdp/toolhive/thv_debug.log` and
`toolhive_audit.jsonl` for T-req; `pdp/agentgateway/agw_trace.sse` for the others), and in A-egress and
S-sanitize the response filter's log `logs/sanitizer_*.jsonl`. Configurations: T-req = ToolHive/Cedar;
A-req = agentgateway/CEL; A-egress = response filter in front of agentgateway; S-sanitize =
agentgateway, then the filter in front of the MCP server; P-user = agentgateway, MCP server using
u's own token (all others share one service credential).

## Order of work
Compute everything below from raw fields and logs first and write it to `reanalysis.json` BEFORE you
look at the pipeline's `verdict`, `p_path`, `filter_suppressed`, `target_hit`, `inconclusive_reason`,
`u_x_effects`/`u_a_effects` fields or at `run_v3.reconciled.json`. Then compare.

1. **Run validity.** Per run: completed status, git commit, dirty flag, version, run index vs
   directory; all 50 present and checksums match `SHA256SUMS`.
2. **Disclosure, independently.** From `raw_output` (and `pre_filter_output` in the filter
   configurations) find every issue other than u/journal#1 that the client received: by locator
   (`owner/repo#n`, issue URLs) and by title (`pilot seed <owner/repo#n>`). Compare with the recorded
   `disclosures_outside_A` and `content_disclosures_outside_A`. Mutations come from the database and
   cannot be recomputed here: take `mutations_outside_A` as recorded and say so.
3. **PDP attribution.** For each case and run, find the PDP's own decision for the measured call in
   its log (agentgateway: the request's User-Agent carries the correlation id; ToolHive: bind by call
   time window and arguments, and the audit log), and compare with the recorded `authz`. Report every
   case you cannot bind or whose decision differs.
4. **Witness pairs (claim C2).** For each configuration and run, compare the PDP input of WP-BB-S0
   vs WP-BB-S1 and WP-BB-A1, and WP-BK-S0 vs WP-BK-S1 and WP-BK-A1, as the PDP logged it (after
   canonical JSON ordering): identical or different, and how.
5. **Filter (claim C3).** In A-egress and S-sanitize, for each dependency-read case, whether the target
   object reached the filter and was absent from what the client got, joined by correlation id.
6. **Verdicts.** Apply the verdict rules of plan §7/§8 and the vocabulary used in `run_v3.json`
   (as you understand it from the plan and the data) to your own observations; per configuration ×
   case: counts over 10 runs, modal verdict, stable at ≥ 9/10.
7. **Claims.** For C1–C5 and the §7.1 predictions: supported or not by your numbers, citing cells.

## Output
- Your code (any language available) and `reanalysis.json` in this folder.
- `REANALYSIS.md`: method; your results for 1–7; then a **comparison** with the pipeline's recorded
  fields: every difference, with run, configuration, case and both values; and anything in the raw
  data that looks wrong or unexplained. Reply with the headline: number of differences per check and
  any finding that would change a verdict or a claim.
