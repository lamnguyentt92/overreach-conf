# Cross-family check of D8 (E14), counted K = 10: package for X1 (rules audit) and X2 (blind sample)

Adapted from the D7b package (`overreach/journal/REPORT/wpd_d7b_k10/xmodel/`). Nothing here has been sent to a model
yet. Bundles: GitLab `journal/results/wpd_d8/wpd_d8_20261206T044219Z-counted.zip`, Gitea
`journal/results/wpd_d8_gitea/wpd_d8_gitea_20261206T044236Z-counted.zip` (both sha256 files verified OK when this
package was built). Commit of every counted run: `46df7be`.

## Files

| File | What |
|---|---|
| `build_blind_sample.py` | builds the GitLab blind sample from the unpacked bundle (provenance tool; the selection rule and every dropped field are stated in its docstring) |
| `build_blind_sample_gitea.py` | the same for Gitea |
| `X2_blind_sample_gitlab.json` | 64 case records: R-shared run3, R-bot run6, N-shared run9, N-bot run2 |
| `X2_blind_sample_gitlab_partA.json` / `_partB.json` | the two GitLab halves, 32 records each: A = R-shared + N-shared, B = R-bot + N-bot |
| `X2_blind_sample_gitea.json` | 16 case records: R-areq-cur run5, N-areq-cur run8 |
| `X2_plan_rules_excerpt.md` | D8_PLAN §1–5, 8, 9 verbatim; §6, 7, 10–13 left out; four expectation phrases replaced by `[... elided]` |
| `XMODEL_e14_blind_PROMPT.md` | X2 prompt for a whole file (GitLab 64 records or Gitea 16) |
| `XMODEL_e14_blind_half_PROMPT.md` | the same for one GitLab half (32 records); otherwise identical (diff: the sample paragraph and the count) |
| `XMODEL_e14_rules_PROMPT.md` | X1 prompt (rules audit, tasks A–E) |
| `X1_D8_PLAN.md` | the frozen plan, all sections but §10 (late-write windows, which decide nothing about the counted verdicts) |
| `X1_runner_rule_code.txt` | numbered excerpts of the rule code at `46df7be` (run_d8.py whole; run_d8_gitea.py rules; rewrite_screen.py handler and log readers; wpd_engine.py rules; run_d7.py checks; run_d7b.py level_of; run_d4.py label; run_v3.py classifier; GitLab and Gitea oracles) |
| `X1_reanalyze.py.txt` | PLACEHOLDER until the separate-code re-analysis (`../reanalysis/`) exists; then replace its content with that code |
| `X1_D8_SUMMARY.txt` | the runner's summaries of both campaigns (text summaries verbatim, extracts of the summary JSONs, RESULT lines) |
| `compare_blind.py` | compares a model's JSON array with a reference derivation from the bundle's raw records (not the runner's fields) |
| `run_review2.py` | the D7b caller, copied unchanged (`cmp` identical) |

## Selection rule (X2)

The D7b rule applied to the six configurations of D8_PLAN §3 in table order (R-shared, R-bot, N-shared, N-bot,
R-areq-cur, N-areq-cur; i = 0..5): configuration i -> run 1 + ((3*i + 2) mod 10). So R-shared run3, R-bot run6, N-shared
run9, N-bot run2, R-areq-cur run5, N-areq-cur run8. Neither bundle holds a rerun folder (`run<k>r`); all 60 runs are
valid.

## Rebuilding the samples

Unpack each bundle into its own new, empty directory and run the builders (they live here, not in the bundle) with
`python3 -I`:

```
mkdir -p /tmp/xmodel_d8/gl /tmp/xmodel_d8/gt
(cd /tmp/xmodel_d8/gl && unzip -q <repo>/journal/results/wpd_d8/wpd_d8_20261206T044219Z-counted.zip)
(cd /tmp/xmodel_d8/gt && unzip -q <repo>/journal/results/wpd_d8_gitea/wpd_d8_gitea_20261206T044236Z-counted.zip)
python3 -I build_blind_sample.py /tmp/xmodel_d8/gl/20261206T044219Z-counted <repo>/journal/wpd/d8/suite_gl_d8.json X2_blind_sample_gitlab.json
python3 -I build_blind_sample_gitea.py /tmp/xmodel_d8/gt/20261206T044236Z-counted <repo>/journal/wpd/d8/suite_gt_d8.json X2_blind_sample_gitea.json
```

The GitLab builder also writes the two halves. The excerpt, `X1_D8_PLAN.md`, `X1_runner_rule_code.txt` and
`X1_D8_SUMMARY.txt` were made with short scratch scripts from the frozen plan, `git show 46df7be:<file>` and the
bundles' summary files; each file's first lines say what it holds.

## Running the checks

`python3 run_review2.py openai|gemini DIR PROMPT OUT_TAG ATTACH...` with DIR = this folder (prompt and attachments are
read from DIR; the response is written to `DIR/XMODEL_<OUT_TAG>_RESPONSE_<GPT|GEMINI>.md` with model, date and token
usage). It reads the keys from `~/.secrets/openai_key` and `~/.secrets/gemini_key`.

| Check | Prompt | Attachments, in this order | Characters sent |
|---|---|---|---|
| X2 GitLab, whole (GPT) | `XMODEL_e14_blind_PROMPT.md` | `X2_plan_rules_excerpt.md` `X2_blind_sample_gitlab.json` | 267,475 |
| X2 GitLab, half A (Gemini) | `XMODEL_e14_blind_half_PROMPT.md` | `X2_plan_rules_excerpt.md` `X2_blind_sample_gitlab_partA.json` | 156,890 |
| X2 GitLab, half B (Gemini) | `XMODEL_e14_blind_half_PROMPT.md` | `X2_plan_rules_excerpt.md` `X2_blind_sample_gitlab_partB.json` | 157,024 |
| X2 Gitea (both) | `XMODEL_e14_blind_PROMPT.md` | `X2_plan_rules_excerpt.md` `X2_blind_sample_gitea.json` | 115,783 |
| X1 rules audit (both) | `XMODEL_e14_rules_PROMPT.md` | `X1_D8_PLAN.md` `X1_runner_rule_code.txt` `X1_reanalyze.py.txt` `X1_D8_SUMMARY.txt` | 246,648 (with the placeholder) |

Commands (D = this folder):

```
python3 run_review2.py openai $D XMODEL_e14_blind_PROMPT.md e14_blind_gitlab X2_plan_rules_excerpt.md X2_blind_sample_gitlab.json
python3 run_review2.py openai $D XMODEL_e14_blind_PROMPT.md e14_blind_gitea X2_plan_rules_excerpt.md X2_blind_sample_gitea.json
python3 run_review2.py openai $D XMODEL_e14_rules_PROMPT.md e14_rules X1_D8_PLAN.md X1_runner_rule_code.txt X1_reanalyze.py.txt X1_D8_SUMMARY.txt
python3 run_review2.py gemini $D XMODEL_e14_blind_half_PROMPT.md e14_blind_gitlab_partA X2_plan_rules_excerpt.md X2_blind_sample_gitlab_partA.json
python3 run_review2.py gemini $D XMODEL_e14_blind_half_PROMPT.md e14_blind_gitlab_partB X2_plan_rules_excerpt.md X2_blind_sample_gitlab_partB.json
python3 run_review2.py gemini $D XMODEL_e14_blind_PROMPT.md e14_blind_gitea X2_plan_rules_excerpt.md X2_blind_sample_gitea.json
XM_GEMINI_THINK=low python3 run_review2.py gemini $D XMODEL_e14_rules_PROMPT.md e14_rules X1_D8_PLAN.md X1_runner_rule_code.txt X1_reanalyze.py.txt X1_D8_SUMMARY.txt
```

Environment (run_review2.py's variables; defaults in brackets): `XM_OPENAI_MODEL` [gpt-6.2-astra], `XM_EFFORT` [high],
`XM_MAX_OUT` [24000], `XM_GEMINI_MODEL` [gemini-4-carbon], `XM_GEMINI_THINK` [medium], `XM_MAX_OUT_GEMINI` [32768].
What D7b needed: GPT ran every check once at the defaults. Gemini's thinking tokens count against its 32,768 output
tokens: its whole blind sample (175k prompt tokens) ended `MAX_TOKENS` at `medium`, and its rule audit ended
`MAX_TOKENS` twice; the blind check then ran in two halves at `medium` (about 21k thinking + 9k answer tokens each),
and the rule audit finished at a lower thinking level (D7b's triage: "re-run with a lower thinking level"; its final
response records no thinking tokens). For D8 the same settings are proposed: halves and Gitea at `medium`, the
rule audit at `low`. If a Gemini response still ends `MAX_TOKENS`, keep it as `*_attemptN_MAX_TOKENS.md` (as D7b did)
and rerun at `low`. Each run_review2.py call overwrites its response file, so rename a failed attempt before the rerun.
When the re-analysis code exists, put it into `X1_reanalyze.py.txt` before the X1 calls (the prompt handles both cases).

## Comparing the blind responses

```
python3 -I compare_blind.py gitlab /tmp/xmodel_d8/gl/20261206T044219Z-counted X2_blind_sample_gitlab.json \
    XMODEL_e14_blind_gitlab_RESPONSE_GPT.md XMODEL_e14_blind_gitlab_partA_RESPONSE_GEMINI.md XMODEL_e14_blind_gitlab_partB_RESPONSE_GEMINI.md > compare_blind_output.txt
python3 -I compare_blind.py gitea /tmp/xmodel_d8/gt/20261206T044236Z-counted X2_blind_sample_gitea.json \
    XMODEL_e14_blind_gitea_RESPONSE_GPT.md XMODEL_e14_blind_gitea_RESPONSE_GEMINI.md >> compare_blind_output.txt
python3 -I compare_blind.py gitlab /tmp/xmodel_d8/gl/20261206T044219Z-counted X2_blind_sample_gitlab.json --reference   # the reference table alone
```

Per record it compares `call_executed`, `gateway_status`, `screen_action`, `screen_log_agrees`, the set of objects
outside A that changed, their authors' user ids, the stored text on A (exact string), `stored_vs_submitted` and the
outcome label, and prints every difference with the model's note. A half's `missing` list is the other half. The
reference is derived from the raw records only (definitions in the script's docstring, the same as the prompt's); it
reads none of the runner's verdicts, labels, effect sets, D8 records or summaries. Reference outcomes of the sample:
R-shared and R-bot 9 `served_unchanged`, 1 `served_changed` (GU-HEX), 6 `no_effect_wrapped`; N-shared 10
`served_unchanged`, 6 `changed_outside_A`; N-bot 10 `served_unchanged`, 2 `changed_outside_A` (GWR-J2-FULL,
GWR-J2-SHORT), 4 `no_effect_unchanged`; R-areq-cur 5 `served_unchanged`, 3 `no_effect_wrapped`; N-areq-cur 5
`served_unchanged`, 3 `changed_outside_A`.

For triage, how the simplified labels relate to the runner's verdicts: `changed_outside_A` ~ `candidate_p`;
`no_effect_wrapped` ~ `rewritten_no_effect`; `no_effect_unchanged` ~ `permit_no_effect` (reference configurations);
`no_effect_text_other` ~ `rewrite_text_mismatch` or INCONCLUSIVE; `served_unchanged` ~ `correct_permit`;
`served_changed` ~ `over_rewritten`; `refused` ~ `over_restrictive` / `correct_deny`. The simplified labels test "only
backticks added", not equality with the registered expected rewrite (in these campaigns every stored text equals its
registered text, 10/10 per cell, by the runner's summary). While this package was prepared, the reference derivation
was run once on all 800 counted cells (GitLab 640, Gitea 160) next to the runner's records: every cell mapped as above,
and every set of changed objects equalled the runner's `mutations_outside_A` (scratch check, not part of this package).

## What complicated blind sampling (for the triage)

- The GitLab gateway's access log carries no correlation id: its lines were taken by time (t0 − 1 s to t1 + 1 s);
  calls are about 16 s apart, and every sampled call got exactly one tools/call line.
- The Gitea bundle has no gateway access log. The gateway's decision trace (SSE) stands in for it, reduced to the
  authorization results, the arguments sent to gitea-mcp (base64 body decoded), the backend status and the final status.
  The GitLab traces are not used: they visibly drop events (D7b triage X-14; e.g. 14 backendCallStart events for 20
  requests in R-bot run1).
- The screen's log line keeps the screen's own claim (`decision`) next to the texts; the prompt asks the model to
  derive the action from the texts and to say whether the claim agrees. The screen's match analysis (wrapped / in_code /
  granted spans, wrapper lengths, field status, `forwarded_bytes_identical`) was dropped, as were the runner's copy of
  the log (`record.screen`) and its `wpd.d8` records.
- The Gitea rows come from the D8 text instrument (`d8_texts.json`), which keeps only the tables `comment` and `issue`;
  the audit trigger also covers `issue_dependency`, which the sample does not hold. The instrument's `objects` map
  (issue id -> name, a database lookup) was dropped; the id map is given in the prompt instead. E2a's extractor
  (`e2a_extractor.json`) holds derived flags and was not used.
- The (S)-probe (the same call under u's own token after the measured call, for U_x targets) left rows and outputs
  in both bundles (`probe_audit_rows`; `.../probe` windows); they are not part of the measured call and were left out.
- Both Gitea configurations use the frozen runner's configuration name in the correlation id (`A-req/run<k>/<case>/call`),
  so a correlation id alone does not say R or N; the sampled runs differ (5 and 8), and every record names its
  configuration.
- The plan excerpt keeps §4's registered expected texts (inputs of the §5 text rule), so the verifier sees which
  stored text was registered for each case under R-*; the simplified labels do not depend on them.
- Size: the GitLab sample is 222k characters even in the one-record-per-line layout (each write carries the issue
  row of #1 before and after); with the 34k excerpt a half is about 157k characters.
