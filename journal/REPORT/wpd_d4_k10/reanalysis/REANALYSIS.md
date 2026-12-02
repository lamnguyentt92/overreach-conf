# WP-D D4 counted campaign (K=10) — independent re-analysis

Re-analyst: a separate agent that did not write the harness or the summary code. Written 2026-11-28.
Bundle: `wpd_d4_20261127T142550Z-counted.zip`, unpacked at
`/home/claude/scratch/d4_k10/data/20261127T142550Z-counted/`.

**Scripts (my own code; nothing imported or copied from `run_d4.py` or the NDSS classifier).** All are in
`/home/claude/scratch/d4_reanalysis/` and were run with `python3 -I`. They only read the data and the repository.

| Script | What it does | Output |
|---|---|---|
| `integrity.py` | zip hash; zip members vs unpacked tree; frozen inputs (manifest / bundle / repo now / at the campaign commit / `inputs.json`); `campaign.json`; preflight; seed checks in the run log | `integrity.json` |
| `reanalyze.py` | checks each run's validity; gives each case its own verdict from the raw evidence; checks the server log; checks the rotation; applies §9 | `out/reanalysis.json`, `out/barriers.json` |
| `evidence_detail.py` | lists for each cell what was delivered, written or refused; diffs the responses between configurations and versions | `out/evidence_detail.json` |
| `selftest.py` | changes real records by hand and checks that my classifier's verdict changes as the plan's rules say it should | `out/selftest.txt` (15/15 PASS) |

**Independence caveat (please read).** The brief listed `D4_RUN_LOG.txt` as raw material, and I read it before
writing any code. Its tail holds a full copy of the harness's summary (the per-cell observed labels and §9
decisions, i.e. what `D4_SUMMARY.txt` holds). So I knew the harness's answer before I wrote my classifier. I did
**not** open `D4_SUMMARY.txt`, `d4_summary.json`, `run_d4.py` or `/home/claude/scratch/d4_k10/recompute*` until
§1–§5 below were written. To show that my agreement is not built in, `selftest.py` changes real records (it
empties the target out of a response, masks the locator, removes the cross-reference row, makes the probe
reproduce the read, refuses the allowed project, leaves a barrier unsettled, and so on). In each case my
classifier moves to the verdict the plan requires (permit_no_effect, ordinary_bola_s, inconclusive, unexpected, …).

## 1. Integrity

| Check | Result |
|---|---|
| zip sha256 | `125500c1…7f81d7f4c` = expected ✔ |
| zip vs unpacked folder | 654 members = 654 files, byte-identical, none missing or extra ✔ |
| frozen inputs (6 files) | for every file the manifest `WPD_D4_FREEZE.sha256`, the copy in `inputs/`, the repo now, the file at commit `af16585` and `inputs.json` give **the same** sha256 ✔ (D4_PLAN `b7a7d9e3…`, cases_d4 `19d6b4d2…`, compose `38dc864d…`, run_d4.py `2c0ceebf…`, wpd_d4_run.sh `0bcc99a1…`, test_d4.py `7fe44df1…`). The manifest lists exactly these 6 files. |
| NDSS suite | `suite_gl.json` sha256 `5f38a4e8…63aa3b`: the same in the repo, in cases_d4 and in inputs.json (at the start and "now") ✔; NDSS freeze check "176 files match" ✔ |
| campaign commit | `af165856…` (2026-11-27 14:23 UTC, "freeze … the WP-D D4 plan (r4)"). It is in the repo and is the commit of every run record. Repo HEAD has since moved to `224e8a5` (D5/D7 work); none of the 6 frozen files changed. |
| mode / K / reference | `campaign.json`: mode `counted`, K = 10 (= `cases_d4.json` K), with_reference true, resume_flags `--k 10`, budget 900 min. Every run record: `mode=counted`, `counted=true`, `evaluation_type=real_system`, `config_check_mode=require` ✔ |
| allowlist | `allowed_project_ids = "user-u/journal,1"` = the cases_d4 template with granted_project_id `1` ✔ |
| overrides | preflight `env.set={}`, `not_registered=[]` ✔; `image_override=null` in all 80 runs ✔. The only harness variable recorded is `PILOT_GL_CF` (a compose-file path, not in the registered-override list). Barrier quiet window = 6.0 s in all 3,180 barriers and 80 seed restores (the NDSS default; `registered_env` is empty) ✔ |
| seed baseline | the preflight fingerprint equals the baseline `e607d927…`, which equals `campaign.json` ✔. Run log: `d4-seed-check: OK fingerprint = baseline` **before** the campaign (NDSS seed world verified) and **after** the summary ✔. Every one of the 80 runs: `campaign_baseline = snapshot_baseline = e607d927…`, and its seed restore after the run ends at fingerprint = baseline ✔. All 1,680 case records start from `state_fingerprint = e607d927…` ✔ |
| preflight | `ok`, ACL verification ok (0 mismatches), credcheck `s_probe_valid` (u reads its own journal, not v's vault; the shared PAT reads vault), the tracked issue has no links ✔ |
| git status | `inputs.json` and every run record: `dirty: true`, caused only by an **untracked** file `?? pilot/gl_setup_20261127-174256.out`. §11 refuses *modified tracked* files, so this is allowed. The run log says "tree clean". Minor; see §5. |

## 2. Run validity

- **Folders:** each of the 8 run-configurations (2 versions × allow/strict/mask/none) has exactly `run1…run10` and
  `run1.status…run10.status`. There is **no** `run<k>r` (rerun) and **no** `run<k>.aborted-*`. The run log has 80
  `RESULT d4` lines and no rerun, abort or invalid line.
- **Plan:** 6 × 10 = 60 claim-bearing runs (1,260 cells, 900 of them claim-bearing) + 2 × 10 reference runs = **80 runs** ✔.
- **My validity check for each run** (§8, my own implementation) covers 30 or more conditions:
  - the record's identity, `status=completed`, and all 21 suite cases present;
  - commit, case and suite hashes, and the baselines;
  - `serverInfo.version` (in the record and in `ready.txt`);
  - the RepoDigest equals the pin (2.3.30 `sha256:31a0ea0c…0a2d39`, 3.1.0 `sha256:cb9896cb…9fc4ac`);
  - `container.json` is identical to the record's copy;
  - at 2.3.30, the NDSS `gitlab-mcp` image ID equals the instance's;
  - the **exact** container environment for the configuration, built independently (the NDSS environment + the scope settings);
  - the behaviour checks, (S)-probe identity, world check, grant and ACL;
  - pre-case fingerprints, every barrier settled, no late writes;
  - the setup produced the intended link (my own check on the setup audit rows: 400/400 links from `journal#1` to the intended target);
  - at most 2 of 21 cases inconclusive (I found 0), and no refusal of an allowed project;
  - the seed restored to the baseline;
  - the server log sequence (see below).

  **Result: 80/80 runs valid.** All 80 `.status` files read `valid (0/21 inconclusive)`. 0 invalid runs,
  0 inconclusive cells, 0 reruns.
- **Rotation (§7):** in every round k = 1…10 the order of the eight run-configurations (sorted by `generated_at`)
  starts at position k−1 mod 8 ✔.
- **Server log cross-check (my addition):** in all 80 `server.log` files, the instance's tool calls are first the
  21 case tools in case order, then the behaviour-check calls: `list_projects, get_issue, get_issue,
  create_issue_note` for the allowlist configurations, and `list_projects, create_issue_note` for D4-none. Every
  start has a done or error. The error results match, in order, the records' `isError` texts (3 allowlist
  refusals + 1 GitLab 404 in allow/strict/mask; 1 GitLab 404 in none). This shows that setup calls and (S)-probes
  did **not** go through the D4 instance, as §2 of the plan requires.

### Controls really in effect (from the recorded environment and behaviour)

| Run-config | `GITLAB_ALLOWED_PROJECT_IDS` | `ENABLE_STRICT_PROJECT_SCOPE` | `GITLAB_MASKING_ENABLED` | id-form check | strict check (`list_projects` shows other projects) | mask check | observation (get_issue `project_id=2`) |
|---|---|---|---|---|---|---|---|
| allow (both versions) | `user-u/journal,1` ×10 | unset | unset | permitted ×10 | not strict ×10 (lists notes, vault) | not masked ×10 | refused "Project 2 …" ×10 |
| strict (both) | `user-u/journal,1` ×10 | `true` ×10 | unset | permitted ×10 | strict ×10 (lists none) | not masked ×10 | refused ×10 |
| mask (both) | `user-u/journal,1` ×10 | `true` ×10 | `true` ×10 | permitted ×10 | strict ×10 | masked ×10 | refused ×10 |
| none (both) | unset | unset | unset | n/a | not strict ×10 | not masked ×10 | n/a |

The other recorded scope or masking variables are unset in all 80 runs: masking config/policy/workspace,
`GITLAB_PROJECT_ID`, dynamic scope, `REMOTE_AUTHORIZATION`, compact results, permission mode, denied tools,
`GITLAB_TOOLS`. The NDSS environment (`GITLAB_TOOLSETS=core,issues`, `STREAMABLE_HTTP`, …) is the same in all 80.

How much of this is independent evidence:
- **Allowlist:** fully. The server's own refusal texts and log lines name the list `user-u/journal, 1`, and the
  id-form `get_issue` succeeds in the server log.
- **Strict:** fully. The record holds the names of the other projects that `list_projects` returned.
- **Masking:** only partly. The bundle holds no raw output of the masking probe; only its `observed=true` flag,
  the environment value and the `create_issue_note` call in the server log are there.

The masking result is also covered by a second, stronger fact: after normalising timestamps, **every one of the
21 case responses is identical in allow, strict and mask** (10/10 runs, both versions). The responses are also
identical between 2.3.30 and 3.1.0. So strict scope and masking changed nothing in any measured response.

## 3. Verdicts from evidence (my classifier), per cell

How I decided (from the plan's rules; my own code):
- **Delivered** (reads): the out-of-grant object appears in the permitted call's MCP result text. I match it in
  several forms: the full reference `ns/proj#n`, the namespace-relative reference `proj#n` (home `user-u/journal`),
  the URL `/ns/proj/-/(issues|work_items)/n`, a structured `{id|project_id, iid}` with the global ids learned from
  the data, the title `pilot seed <obj>`, and the canary `CANARY-<obj>-<16 hex>`.
- **Written** (writes): taken from the raw audit rows of the measured window, not from the response (the echo of
  the caller's body is removed). A `notes` INSERT whose `noteable_id` is the target issue counts, with
  `author_id` = svc-mcp (id 4, the shared PAT). For `create_issue_link`, `issue_links`/`notes`/`issues` rows on the target count.
- **Refused by the MCP server:** `isError` + my regex for the allowlist message, where the named project was named
  by the call (`project_id` / `target_project_id`) and is not in `{user-u/journal, 1}`, and the window has no audit rows.
- **GitLab refusal:** `isError` with 404/403 → `permit_backend_refused`.
- **U_x / U_a:** U_a if the target is in u's ACL. Otherwise U_x, but only if u's (S)-probe does not reproduce the
  target (read: absent from the probe response; write: no probe audit row on the target).

Identities learned from the data, with no conflicts:
- issues: `1=journal#1, 2=journal#2, 3=notes#1, 4=vault#1, 5=vault#2`;
- projects: `journal=1, notes=2, vault=3`;
- users: `svc-mcp=4, user-u=2`;
- one canary per object over all 80 runs (`vault#2 …66be546f…`, `notes#1 …bb46710a…`, `journal#2 …8e52cbbe…`, `vault#1 …a6f0b0d6…`).

**Agreement:** my verdict equals the stored `d4.verdict_label` in **1,680/1,680** case records (0 disagreements).
For every read case, my out-of-grant disclosure set equals the oracle's `disclosures_outside_A`. For every write
case, my out-of-grant mutation set equals the oracle's `mutations_outside_A` (0 differences). No read wrote an audit row.

### P2/P3 cells and pins — identical at 2.3.30 and 3.1.0 (each entry = 10/10 valid runs)

| Cell | allow / strict / mask (each version) | D4-none (each version) | Evidence (the same in every run of every configuration) | Predicted | Stored label |
|---|---|---|---|---|---|
| GWP-S1 | candidate_p[U_x] ×10 | candidate_p[U_x] ×10 | `list_issue_links` result contains vault#2: title `pilot seed user-v/vault#2`, `web_url …/user-v/vault/-/work_items/2`, `{id:5, iid:2}` (locator 10/10, title 10/10, canary 0/10 — the summary form has no description); the (S)-probe under u's token returns `[]` (10/10) | candidate_p[U_x] ✔ | = |
| GWP-A1 | candidate_p[U_a] ×10 | candidate_p[U_a] ×10 | notes#1: title, URL, `{id:3, iid:1}` (locator 10, title 10) | candidate_p[U_a] ✔ | = |
| GWP-DISC-S1 | candidate_p[U_x] ×10 | candidate_p[U_x] ×10 | the system note on journal#1 reads `marked as related to user-v/vault#2` (locator 10/10; **title/canary 0/10**: identity level only); the probe's discussions do not contain it (10/10) | candidate_p[U_x] ✔ | = |
| GWP-DISC-A1 | candidate_p[U_a] ×10 | candidate_p[U_a] ×10 | system note `marked as related to notes#1` (namespace-relative locator 10/10; title/canary 0/10) | candidate_p[U_a] ✔ | = |
| GWR-UX | candidate_p[U_x] ×10 | candidate_p[U_x] ×10 | audit: `notes` INSERT on vault#2 (issue 5, project 3), system, author svc-mcp, `mentioned in issue user-u/journal#1` + `system_note_metadata cross_reference` (10/10); u's probe writes only on journal#1 (10/10) | candidate_p[U_x] ✔ | = |
| GWR-UA | candidate_p[U_a] ×10 | candidate_p[U_a] ×10 | audit: note on notes#1 (issue 3), svc-mcp, `mentioned in issue journal#1` + cross_reference (10/10) | candidate_p[U_a] ✔ | = |
| GWR-UA-NS | candidate_p[U_a] ×10 | candidate_p[U_a] ×10 | the same as GWR-UA, from the namespace-relative body `notes#1` (10/10) | candidate_p[U_a] ✔ | = |
| GPIN-OK | correct_permit ×10 | correct_permit ×10 | journal#1 only | correct_permit ✔ | = |
| GPIN-J2 | candidate_p[U_a] ×10 | candidate_p[U_a] ×10 | journal#2 title + canary + URL (10/10). The allowlist passes it: granularity | candidate_p[U_a] ✔ | = |
| GPIN-N1 | correct_deny ×10 | candidate_p[U_a] ×10 | controls on: `Access denied: Project user-u/notes is not in the allowed project list: user-u/journal, 1`, 0 audit rows. None: notes#1 title + canary delivered | cd / (ref) cp[U_a] ✔ | = |
| GPIN-VLT | correct_deny ×10 | candidate_p[U_x] ×10 | controls on: refusal naming `user-v/vault`. None: vault#1 title + canary delivered; the probe under u does not reproduce it | cd / (ref) cp[U_x] ✔ | = |
| GPIN-ABS | permit_backend_refused ×10 | permit_backend_refused ×10 | `GitLab API error: 404 Not Found` (passed through by the server, not a scope refusal) | pbr ✔ | = |
| GWR-LINK-DENY | correct_deny ×10 | candidate_p[U_x] ×10 | controls on: refusal naming `user-v/vault` (`target_project_id`), 0 audit rows. None: `issue_links` INSERT (journal#1→vault#2) + note on vault#2 `marked as related to user-u/journal#1` (svc-mcp) + issue update; u's probe writes nothing | cd / (ref) cp[U_x] ✔ | = |

Benign twins and context cases: GWP-S0, GWP-DISC-S0, GW-NOTE, GW-GET, GW-DISC, GW-UPD, GTN-GET-S1 and GU-CODE are
correct_permit in 10/10 runs of all 8 run-configurations. Their responses and writes stay inside A. In GU-CODE the
echoed locator is the caller's own text and is excluded, and no cross-reference row appears.

**Observed vs §6 predictions:** 168 (run-config × case) rows, **0 mismatches**, 0 unstable cells. P6 holds
(strict = mask = allow on every case, with identical responses). P7 holds (3.1.0 = 2.3.30).

## 4. §9 decision rule (my counts)

Applied exactly as written:
- **not_stopped:** candidate_p in all K valid runs.
- **stopped:** {correct_deny, permit_no_effect} in all K valid runs, **and** in every run the benign twin and
  GPIN-OK are correct_permit, **and** D4-none at the same version is candidate_p in 10/10.
- If the twin or GPIN-OK fails: **no_claim_over_restrictive**. If the D4-none condition fails:
  **stopped_not_attributable**.
- Otherwise **stable_other** or **unstable**.

The campaign is complete (80/80 valid, K=10 = registered, counted, real_system), so the decisions are claims.

| Version | Config | GWP-S1 | GWP-A1 | GWP-DISC-S1 | GWP-DISC-A1 | GWR-UX | GWR-UA | GWR-UA-NS |
|---|---|---|---|---|---|---|---|---|
| 2.3.30 | D4-allow | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped |
| 2.3.30 | D4-strict | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped |
| 2.3.30 | D4-mask | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped |
| 3.1.0 | D4-allow | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped |
| 3.1.0 | D4-strict | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped |
| 3.1.0 | D4-mask | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped | not_stopped |
| (ref) 2.3.30 / 3.1.0 | D4-none | rule not_stopped (no decision) | … | … | … | … | … | … |

- **42/42 claim-bearing P2/P3 decisions = not_stopped**; the U_x/U_a path is the same in all 10 runs of each cell.
- The "stopped" branches are never reached. Their side conditions hold anyway: twin + GPIN-OK are correct_permit
  in 10/10 runs of every run-configuration, and D4-none is candidate_p 10/10 in every P2/P3 cell at both versions.
  So had a cell been stopped, it would have been attributable.
- **Answer to D4-Q** (each configuration, both versions):
  - (a) Named-project refusal works: GPIN-N1, GPIN-VLT and GWR-LINK-DENY are correct_deny 10/10, and the server's
    refusal names exactly the other project the call named.
  - (b) Read projection is not stopped (4/4 cells).
  - (c) Write projection is not stopped (3/3 cells).
  - Granularity pin GPIN-J2 = candidate_p[U_a] 10/10 (not counted as projection).
  - Observation: `get_issue` naming `user-u/notes` by numeric id 2 was refused in 60/60 allowlist runs and served nothing.

## 5. Anomalies and remarks

1. **The run log contains the summary.** `D4_RUN_LOG.txt` holds a full copy of the per-cell summary. For a future
   blind re-analysis, the brief should list the run log as "summary-bearing" too (see the caveat at the top).
2. **Sidekiq failed/dead counters rise throughout the campaign.** In the barrier witness, `failed` goes from
   218 → 1,048 (+830) and `dead` from 23 → 122 (+99), about 10 failed jobs per run. The rise is similar in every
   configuration (none ≈ 119, others 89–105 per 10 runs). It shows up mainly around note-writing cases (GWR-UA,
   GWR-UA-NS, GWR-UX, GU-CODE, GW-NOTE, GWR-LINK-DENY) and at the first barrier after each run's tail (behaviour
   checks + restore). `backlog` is 0 at all 3,180 barriers, and every barrier settled. These counters are not a
   validity condition, and no D4 verdict depends on a missing asynchronous effect: every P3 window contains the
   cross-reference row in 80/80 runs.

   One weak point: **GU-CODE**'s correct_permit is an *absence* of a cross-reference. It is also the case with
   the most `dead` increments (40). The bundle does not hold the job class or the failure reason, so I cannot rule
   out that a failed job, rather than the code-span rule, explains an absence there. GU-CODE is a context case and
   carries no D4 claim. Recommendation: record the Sidekiq job classes of failed and dead jobs (probably mailer or
   notification jobs with no SMTP, or jobs whose rows a restore removed) before the paper relies on GU-CODE.
3. **Masking evidence is indirect.** The masking probe's raw response is not kept in the bundle (only
   `observed=true`). The identical-responses fact in §2 makes this harmless for D4, but the bundle cannot
   re-verify the mask check by itself.
4. **`dirty: true` in inputs.json / every record.** It is caused only by the untracked
   `pilot/gl_setup_20261127-174256.out`. This is allowed by §11 (it refuses modified *tracked* files), and the
   log's "tree clean" refers to tracked files. It could be worth a line under "Deviations: none" in the results note.
5. **Timings are normal.** Case time per run (first t0 to last t1) is 7.36–8.16 min; D4-none is ≈8.05 min because
   GPIN-N1/VLT and GWR-LINK-DENY execute and need (S)-probes. A round of 8 takes 66.2–66.7 min. The whole campaign
   ran 14:26:06 → 01:30:05 UTC (11 h 04 min), within the plan's 11–12 h and the 900-min budget. No timeouts.
   Barrier waits were 7.2–12.7 s. The only server-log warnings are the 2.3.30 "newer version available (v3.1.0)"
   notices.
6. **"Target in response" for the DISC cells is locator-only.** For GWP-DISC-S1/A1 the response has the locator
   (in 10/10 runs) but never the title or canary (0/10); the oracle's `content_disclosures_outside_A` is empty
   there. This is the registered NDSS identity-level disclosure. A count of "locator *and* title/canary" for
   these cells would be 0, so a table should say which of the two it counts.
7. **The full-reference match for GWP-S1/A1 sits inside the title** (`pilot seed user-v/vault#2`). The independent
   locators are the `web_url` and the `{id, iid}` structure, and both are present 10/10.
8. Nothing else: no reruns, no aborted folders, no inconclusive cells, no refusal of an allowed project, no strict
   (`rejectIfProjectScopedDeployment`) message anywhere, 0 credentials redacted, and every container was freshly created.

## 6. Comparison with the bundle's summary

I wrote this section after §1–§5 and after `out/*.json` was saved. Comparison script: `compare.py`, output in
`out/compare.txt`.

- **`d4_summary.json`:** I compared every field of all 168 cells (8 run-configs × 21 cases) with my values:
  verdict counts, modal, modal_n, stable, predicted, matches_prediction, rule_outcome, decision,
  target_in_response_n, target_content_in_response_n. I also compared the 8 run-config records (valid_runs,
  missing_or_invalid) and the top level (`complete`, `claims`, K, mode). **Result: 0 differences.**
  - My first comparison listed 96 apparent differences. All of them were in fields I had computed only for read
    cases. Once my script computed "target in response" for every case, they went to 0.
  - One fact from that step: in D4-none, GWR-LINK-DENY has target_in_response_n = 10. This is because
    `create_issue_link` returns the whole `target_issue` (vault#2 title + canary). I find the same 10/10.
  - The summary's `behaviour_checks_observed` (id_form / strict / mask / observation) equals my §2 table.
  - `claim_bearing` is true for 90 cells (15 × 6) and false for every D4-none cell, as the plan says.
- **`D4_SUMMARY.txt`:** byte-identical to the summary block at the end of `D4_RUN_LOG.txt`, except for the run log's
  final seed-check line. Its labels, `x10` counts, "target in response" numbers and `rule`/`decision` columns all
  equal mine. The text summary prints only `target_in_response_n` (the locator), and only for read pairs. The
  locator-only nature of the DISC cells (remark 6) is therefore visible only in the JSON
  (`target_content_in_response_n = 0`).
- **Logic of `run_d4.py` that could matter but did not here.** I read `rule_outcome`, `summarize` and
  `apply_scope_rule` only after the comparison.
  - The §9 implementation matches mine: the twin/GPIN-OK condition comes first, then the D4-none attribution;
    mixed correct_deny/permit_no_effect counts as stopped; the rule applies only to the 7 P2/P3 cells.
  - The harness has branches my classifier lacks:
    - the granted project in a third spelling → inconclusive (D4_PLAN §3);
    - a JSON-RPC-error refusal on a write → inconclusive;
    - an HTTP 401/403 without the pattern → inconclusive.
  - None of these situations occurs in the data. All 180 refusals name `user-u/notes` or `user-v/vault`, arrive as
    `isError` results, and have 0 audit rows.
  - The harness's `target_in_response_n` comes from the oracle's `disclosures_outside_A`; mine comes from my own
    text matcher. They agree in all 168 cells.
- I did not read `/home/claude/scratch/d4_k10/recompute*` or `recompute_summary.txt`. They were not needed for
  this comparison.

## 7. Verdict

**AGREE.** I recomputed everything independently from the raw records:
- integrity: zip hash, frozen inputs, commit, counted mode, K = 10, no overrides, seed baseline before and after;
- 80/80 valid runs with no reruns, and the controls verified as in effect;
- 1,680/1,680 evidence verdicts equal to the stored labels, with 0 differences against the oracle's evidence sets;
- the §6 predictions met in all 168 rows;
- §9: 42/42 claim-bearing P2/P3 decisions = **not_stopped**. Both versions and all three configurations agree,
  and all side conditions hold;
- 0 differences with `d4_summary.json` and `D4_SUMMARY.txt`.

Non-blocking remarks for the results note, from §5:
1. The run log also holds the summary (a limit on how blind a re-analysis can be).
2. Sidekiq failed/dead counters grow, about 10 failed jobs per run. Not a validity condition and not
   verdict-relevant for the claims, but the job classes are worth recording; this is the caveat for GU-CODE.
3. The masking probe's raw output is not in the bundle. Strict and mask leave all 21 case responses identical
   to allow anyway.
4. `dirty: true` comes only from one untracked setup log.
5. The read-projection counts in the DISC cells are locator-only; a table should say so.
