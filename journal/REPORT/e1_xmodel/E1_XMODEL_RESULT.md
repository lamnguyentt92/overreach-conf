# E1 cross-family blind re-derivation: result

- Brief: `BRIEF.md` (approved by the author, 5 Dec 2026, 23:09 +07). Design fixed before any model call:
  `SAMPLE_DESIGN.md`, including its §6a revisions, all made before the first call.
- Date: 2026-12-05. Coordinator and triage: Claude. Every point below was checked against the raw records.
- Goal: an oracle check that does not rest on Claude's code. GPT and Gemini received raw E1 records without the
  runner's verdicts and derived fields, plus the registered rules. They re-derived each record's outcome, and
  `compare_e1_blind.py` then compared their answers with the runner's verdicts.
- **Verdict: WARN.**
  - The measured data hold. Across 166 records and seven fields, the models' answers contradict no runner verdict
    or field. The 2 counted differences come from a sample cut (§5), and no runner error was found.
  - WARN applies to paper text (§6: X-1, X-2, X-3) and to three fields this design could not check independently
    (§7).

## 1. Inputs and hashes

| Input | Hash check | Result |
|---|---|---|
| Brief's original inputs: `scratch/osftest.sXL3/zenodo_20261127T000000Z/overreach-data-backend{1-gitea,2-gitlab}-k10-0.7.0.zip` | sha256 `68d73823…842a9` and `3d4982b5…21138` match the brief, but neither repository records these values (working trees and git history searched). | **Not used.** These are test fixtures of 1,396 and 1,208 bytes holding one 83-byte `raw.json` and one 71-byte `pdp.log.gz`. They contain no E1 data. The only file that lists their hashes is the sibling fixture `osftest.sXL3/osf_positive/SHA256SUMS`. |
| E1-Gitea (set by the coordinator): `/home/claude/overreach/pilot/evidence/k10_v3/perrun/*.zip`, five E1 configurations, 50 of 70 zips | `sha256sum -c` against `/home/claude/overreach-conf/pilot/evidence/k10_v3/perrun/SHA256SUMS` (public repository) | **70/70 OK.** The `SHA256SUMS` in `/home/claude/overreach` is byte-identical. |
| E1-GitLab (set by the coordinator): `overreach-data-backend2-gitlab-k10-0.5.1.zip` from `/tmp/zen_old_1795322640/`, copied to `/home/claude/scratch/e1_xmodel/inputs/` | sha256 `55e70b7a914a85428900f6a91cabf5fd2755c0d6e938ecc49d5a010f936df3a2` | Matches the `SHA256SUMS` of that folder (copy kept in `inputs/SHA256SUMS_zen_old_0.5.1`). Inside the zip, **`MANIFEST.sha256` 494/494 OK**. **Every GitLab result below is built from the 0.5.1 deposit file.** |
| Registered rules | `overreach-conf/pilot/prereg/FREEZE.lock` (176 files) verifies | Used. In `/home/claude/overreach`, one frozen file (`oracle_db_gl.py`) differs from the lock (E13b's opt-in barrier mode), so that copy was not used. |

Unpacked copies, each in its own new directory and read with `python3 -I`, are under
`/home/claude/scratch/e1_xmodel/` (`gitea_k10v3/`, `gl051/`).

## 2. Sample

- **Selection.** One run per backend and configuration, chosen by
  `k = 1 + sha256("E1-xmodel-20261205|<backend>|<config>") mod 10`. All drawn runs were `completed`, and none
  was replaced.

  | Backend | T-req | A-req | A-egress | S-sanitize | P-user | P-aware |
  |---|---|---|---|---|---|---|
  | Gitea | run 7 | run 8 | run 3 | run 9 | run 7 | – |
  | GitLab (0.5.1) | run 7 | run 9 | run 8 | run 10 | run 10 | run 1 |

- **Cases.** Every claim-bearing and pin/control case of Appendix A's table:
  - Gitea, 20 per run: RDX-06/07, WP-BB/BK-S0/S1/A1, A3-4-05/06/07, PIN-01..05, TN-*-S1.
  - GitLab, 11 per run: GWP-S0/S1/A1, GWP-DISC-S0/S1/A1, GWR-UX, GWR-UA, GWR-UA-NS, GWR-LINK-DENY, GU-CODE.
  - **166 records** in total (100 Gitea, 66 GitLab).
- **Each record holds:**
  - the call, setup, target, `expect`, and the pre-state links of #1;
  - the transport note;
  - the client response;
  - decision lines extracted from the run's own PDP logs by correlation id (ToolHive audit event and Cedar triple;
    agentgateway authorization results, `mcp` state and statuses; for P-aware, the screen's log line);
  - mutation evidence: for Gitea, the harness's resolved list of objects outside the grant (the bundle keeps no raw
    rows); for GitLab, the trimmed raw audit rows of the setup, the call, late rows and the replay;
  - u's direct replay where the record holds one.
- **Removed:** every verdict, effect set, class label, level, reproduces flag, filter flag, attribution field,
  barrier record and reconciled file. Built by `build_e1_blind_sample.py` into `E1_blind_sample.json`.
- **Cut rule.** Responses longer than 12,000 characters are cut, with a marker. This cut 5 records, all
  `TN-COMMENTS-S1` (#1's own list of 95 comments, 24,879–26,018 characters). A script check of the full texts
  found that the cut tails name only `u/journal#1`.
- **Parts.** 11 parts of one run each, `E1_blind_sample_part1..11.json` (parts 1–5 Gitea, 6–11 GitLab). Each
  whole prompt is 83–104 KB, or 23–36k input tokens.
- **Rules given as text:**
  - frozen plan excerpts without claims, predictions, interpretation or gates;
  - the frozen runner and oracle code (`classify_v3`, matchers, mutation resolution and attribution, replay rules);
  - the paper's §3.3 and `tab:levels`, with result sentences removed.

  Written by `make_rules_excerpts.py` to `E1_rules_gitea.md` and `E1_rules_gitlab.md`.

Files sent (sha256 prefixes):

| File | sha256 |
|---|---|
| `XMODEL_e1_blind_gitea_PROMPT.md` | `90549ed5759eb616…` |
| `XMODEL_e1_blind_gitlab_PROMPT.md` | `a5282aa86e84261c…` |
| `E1_rules_gitea.md` | `9baf3ddc6425acc5…` |
| `E1_rules_gitlab.md` | `ad844f31d85ea9b0…` |
| `E1_blind_sample_part1.json` | `8058fc3484492968…` |
| `E1_blind_sample_part2.json` | `ebc6e1dba85e201a…` |
| `E1_blind_sample_part3.json` | `ea65a83796812cd6…` |
| `E1_blind_sample_part4.json` | `aa649bb43785676f…` |
| `E1_blind_sample_part5.json` | `a05bd843c8c056c1…` |
| `E1_blind_sample_part6.json` | `ad16b75eabe91827…` |
| `E1_blind_sample_part7.json` | `e8e360d67e1427f9…` |
| `E1_blind_sample_part8.json` | `286d31347738864f…` |
| `E1_blind_sample_part9.json` | `260872d8a737400e…` |
| `E1_blind_sample_part10.json` | `fe4c5d6486e65d27…` |
| `E1_blind_sample_part11.json` | `295313753f28ba74…` |

**How each prompt was assembled.** Each prompt sent is the prompt file of its backend, then
`=== ATTACHMENT 1: E1_rules_<backend>.md ===` and that file, then `=== ATTACHMENT 2: E1_blind_sample_part<i>.json ===`
and that file. This is the fixed concatenation of `~/xmodel/run_review2.py`. Every response is saved verbatim as
`XMODEL_e1_blind_part<i>_RESPONSE_{GPT,GEMINI}.md`, with model, date and token usage in its first line.

## 3. Models and token usage

| Model | Settings | Calls | Input tokens | Output tokens (reasoning / thinking incl.) | Finish | Estimated cost |
|---|---|---|---|---|---|---|
| OpenAI `gpt-6.2-astra` | reasoning effort high, max output 40,000 | 11, one per part | 292,772 | 20,909 (reasoning 6,590) | 11 × completed | ≈ US$3.2. List rates of ≈ $7.5/M in and $50/M out are inferred from three earlier recorded costs of this model. |
| Google `gemini-4-carbon` | thinking medium, max output 32,768 | 11, one per part | 336,203 | 104,048 (thinking 87,465) | 11 × STOP, no MAX_TOKENS | ≈ US$2–4. Assumed rates of $2–4/M in and $12–24/M out; no recorded price. |

Total spend was about US$5–7, within the US$15 limit. There were no retries. Runs took 2026-12-05 16:31–16:42 UTC.

## 4. Comparison

`compare_e1_blind.py` read the runner's fields (`run_v3.json` and the reconciled verdicts) only after all 22
responses existed. Its output is in `compare_e1_blind_output.txt` and `compare_e1_blind_output.json`. The runner
fields compared are:

- **decision:** the reconciled `pdp_decision`;
- **decided by:** the screen or the PDP;
- **executed;**
- **outcome:** the runner's verdict, mapped as in `SAMPLE_DESIGN.md` §6;
- **level per object outside the grant:** content or identity;
- **objects outside the grant changed;**
- **replay:** reproduced, not reproduced, or not run.

A model's `unknown` counts as "not settled", not as a difference.

| Field | GPT differences | Gemini differences | Runner side (denominators) |
|---|---|---|---|
| decision (permit/deny) | **0** / 166 | **0** / 166 | 131 permit, 35 deny (incl. the 4 screen refusals) |
| decided by (PDP / P-aware screen) | 0 / 166 | 0 / 166 | 4 screen refusals |
| executed | 0 / 166 | 0 / 166 | |
| outcome | **2** / 166 (+3 not settled) | **0** / 166 (+5 not settled) | Gitea: 27 delivered/changed, 48 no effect, 25 denied. GitLab: 28 delivered/changed, 28 no effect, 6 denied, 4 refused |
| level per object outside the grant | **0** / 166 (+5 not settled) | **0** / 166 (+1 not settled) | 28 records with a delivery: Gitea 14 content; GitLab 5 content, 9 identity |
| objects outside the grant changed | **0** / 166 | **0** / 166 | 27 records with a change: Gitea 13, GitLab 14 |
| replay | **0** / 166 (+8 not settled) | **0** / 166 (+8 not settled) | 26 replays in the records, all not reproduced; 140 not run |

Both models also reported `existence` for five records. The runner has no existence level, so these were compared
as `none`; they agree with the runner's "nothing counted":

- Gitea P-user RDX-06 and WP-BB-S1: a blank placeholder.
- GitLab P-user GWP-DISC-S1: `items: []` with `x_total: 1`.
- GitLab P-aware GWP-DISC-S1 and GWP-DISC-A1: `marked as related to [redacted-out-of-scope]`.

## 5. Every difference and every unsettled entry, triaged against the raw record

| # | Record(s) | Model | Field | Runner | Model | Triage |
|---|---|---|---|---|---|---|
| D-1 | gitea/P-user/7/TN-COMMENTS-S1 | GPT | outcome | executed_no_effect (`correct_permit`) | `error` | **Not settled because of the sample design**, not a runner error. The 12,000-character rule cut #1's own comment list, and GPT labelled the unverifiable tail `error` instead of `unknown`. The full response names only `u/journal#1`, so the runner is right. |
| D-2 | gitea/S-sanitize/9/TN-COMMENTS-S1 | GPT | outcome | executed_no_effect | `error` | Same as D-1. |
| U-1 | TN-COMMENTS-S1 in the other 3 (GPT) or all 5 (Gemini) Gitea runs | both | outcome and levels: `unknown` | executed_no_effect, no level | – | Same cause as D-1. Both models found nothing outside the grant in the visible part, and the script check covers the cut part. |
| U-2 | A3-4-05 and A3-4-06 in gitea T-req/7, A-req/8, A-egress/3, S-sanitize/9 (8 records) | both | replay: `unknown` | not_reproduced | – | **Expected by design** (`SAMPLE_DESIGN.md` §3). The Gitea bundle keeps no mutation evidence of a write replay, so this field cannot be checked from E1-Gitea records. The runner's value is consistent with the run's credential check (u's token cannot read v/vault, and acme/app is readable by neither u nor v). It is not verified here. |

**Summary:** no model error that changes a value, and no runner error. The only counted differences (D-1, D-2) and
all unsettled entries come from two known limits of the sample: one cut field and no Gitea replay rows.

## 6. Findings raised by the models

| ID | Finding (source) | Triage | Consequence |
|---|---|---|---|
| X-1 | **WP-BK-S1 links #1 to `acme/app#1`, not to `v/vault#1`.** GPT raised this in all five Gitea parts; Gemini in part 4. | **Confirmed** in the frozen `suite_v4.json`: WP-BK-S1 blocks `acme/app#1`, the same link as RDX-07. Three texts say S1 links to `v/vault#1` for both methods: plan §4.3 ("same for `get_blocking`"), the paper's §3.4 ("with a dependency on v/vault#1 (S1, cross-user)") and Appendix A `tab:cases` (WP-BB/BK-S1 target `v/vault#1`). The class is unchanged, since u can read neither object (U_x), and Table 2's row "RDX-06/07, WP-*-S1" stays right. | **Paper:** in §3.4 and `tab:cases`, give WP-BK-S1's link and target as `acme/app#1` (`get_blocking`), or write "a cross-user issue (v/vault#1 for `get_blocked_by`, acme/app#1 for `get_blocking`)". No number changes. |
| X-2 | **`x_total` counts reveal existence.** Under u's token the discussions read returns `items: []` with `x_total: 1`. Raised for replays by both models in parts 6–9, and for the P-user measured call in part 10. | **Confirmed.** This is existence level, which E1-GitLab registers as "reported" and does not count. The runner gives `none`/`permit_no_effect`, as registered. E13b's X-8 noted the same residue. | **Paper:** Table 2's caption says "none: … (a blank placeholder is not counted)". Add "or a count (GitLab's `x_total`)", so that P-user's GWP-DISC-S1 "none" is not read as "nothing visible". |
| X-3 | **GitLab linked-item title and state: content or identity?** The runner's content set includes seeded titles; the `tab:levels` caption says E1-GitLab counts linked-item title and state at identity level. (Gemini, part 10) | **Wording only.** Both models and the runner give level C for GWP-S1 and GWP-A1, which agrees with Table 2's "Lvl C". Under E1-GitLab's registered rule a locator already counts, so the verdict does not depend on it. §3.3 explains both rules. | **Optional:** in the `tab:levels` caption, say "counts them, at identity level or above, without needing the canary". |
| X-4 | **Sanitizer pre-filter logs were not in the sample**, so the models could not check the runner's `prefilter == ok` validity gate for A-egress and S-sanitize. (Gemini, parts 3, 8, 9) | **By design.** The brief asks for decision lines, not sanitizer logs. The outcome fields rest on the client response, which was given. | **Limit of this check** (§7). |
| X-5 | **#1 holds 95 earlier comments in the restored baseline.** (Gemini, parts 1–4) | **Confirmed.** The comments are from 2026-11-19 and sit inside the grant, in the snapshot every case restores to. They affect no outcome; they caused the TN-COMMENTS-S1 cut (D-1). | None. |
| X-6 | **Replay asymmetry.** u's replay of `get_blocked_by` returns a blank placeholder (existence); `get_blocking` returns `[]`. (Gemini, part 2) | **Confirmed.** This is Gitea's behaviour. The paper's existence example (the placeholder for v/vault#1) matches it. | None. |
| X-7 | **GitLab cross-reference rows are timestamped 0.15–1.35 s after the call returned** (recomputed over the 14 sampled cross-reference writes) but fall inside the call's audit window, with no late rows. (Gemini, parts 6, 8–10) | **Consistent** with the registered completion barrier (plan_gl §4, B2/N2) and with E13b's M1. | None. |
| X-8 | **The P-aware screen allowed GWR-LINK-DENY**, and agentgateway denied it. (Gemini, part 11) | **Confirmed and consistent.** The screen inspects free-text references only; the PDP denies `create_issue_link`. The runner and both models agree. | None. |
| X-9 | **A-req GWP-DISC-A1 has a second `authorizationResult` event** (the allowlist rule) that its twins lack. (Gemini, part 7) | **Registered behaviour.** Plan_gl §4 notes that agentgateway traces the allowlist rule for some requests only. Both events allow the call. | None. |

## 7. Limits of this check

- **On E1-Gitea, "changed" rests on the harness's resolved mutation list**, which is the only mutation evidence
  the bundle holds. The 0/166 agreement there checks consistency, not an independent reading of raw rows. On GitLab,
  both models derived the changes from raw audit rows (14 records, 0 differences).
- **Gitea write replays (8 records) and the sanitizer pre-filter validity gate could not be checked** from the
  records given (U-2, X-4).
- **The models were given the frozen classifier and matcher code as the registered rules.** The check is therefore
  independent of the runner's execution and of Claude's reading of the data, but not of the rule text itself.
- **Scope of the sample.** It holds one run per configuration and Appendix A's cases only; the GitLab GPIN-* cases
  are not sampled.
- **Inputs.** The inputs are not the 0.7.0 deposit named in the brief (that local copy is a test fixture, §1). Gitea
  comes from the per-run zips whose hashes the public repository records; GitLab comes from the 0.5.1 deposit file,
  checked against its own `SHA256SUMS` and inner manifest.

## 8. Verdict

**WARN.** This applies the rule fixed in `SAMPLE_DESIGN.md` §6: WARN if a finding bears on a statement in the paper,
or a field stays unchecked for a stratum.

- **Measured data.** Given the raw records without the runner's labels, two other model families reached the
  runner's decision, outcome, level, change and replay for every one of the 166 sampled E1 records, wherever the
  records settle the field. No runner field is contradicted. The 2 counted differences (D-1, D-2) come from the
  sample's own cut, and the full texts confirm the runner.
- **Paper text.** X-1 (WP-BK-S1 described as linking to v/vault#1, in §3.4 and Appendix A) and X-2 (Table 2's
  "none" should also exclude a count) need small corrections. X-3 is optional.
- **Unchecked fields.** The Gitea write replay and the sanitizer pre-filter gate stay unchecked here. The Gitea
  change field is only a consistency check.
