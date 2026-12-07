# WP-D D8 (paper E14): independent re-analysis of the counted campaigns (K = 10) and the late-write windows

**Summary.** I re-derived all 800 counted verdicts from the raw records with my own code: 640 GitLab (40 runs × 16
cases) and 160 Gitea (20 runs × 8 cases). I also re-derived the §9 decisions, the R-bot attribution, the benign cost,
the `refuse` count, the §8 validity of every run and the seven late-write windows. Every verdict equals its §6
prediction. My code then compared 11,960 items with the runner's outputs and found **0 differences**. The verdict is at
the end.

- Bundles (git-ignored, under `journal/results/`), each zip's sha256 equal to its `.sha256` file:
  - GitLab K=10 `wpd_d8/wpd_d8_20261206T044219Z-counted.zip` `ed28f743…6e372ad5` (579 members)
  - Gitea K=10 `wpd_d8_gitea/wpd_d8_gitea_20261206T044236Z-counted.zip` `8f9dd8ca…7ece700` (329)
  - GitLab late `wpd_d8_late/wpd_d8_late_gitlab_20261206T080734Z.zip` `388e8fae…3906d83934` (9)
  - Gitea late `wpd_d8_late/wpd_d8_late_gitea_20261206T052405Z.zip` `3fe37d4f…b6f0ced` (11)
  - Consoles: `wpd_d8/d8_k10_late_vme_console.txt` and `wpd_d8_gitea/d8_k10_late_vmc_console.txt`
- Plan: `journal/wpd/d8/D8_PLAN.md` (FROZEN r6). Frozen state: commit `46df7be`. Manifest
  `journal/prereg/WPD_D8_FREEZE.sha256` (sha256 `f63f77fa…02efd`, 26 files).
- Re-analyst: independent. I did not design, implement or run the experiment.
- Date: 2026-12-06.
- Where it ran: the cloud workspace, in the git worktree `/home/claude/overreach-d8` (branch `d8`, HEAD = `46df7be`,
  no tracked change). Python 3.13 standard library, run as `python3 -I -B`.
  - Bundles are unpacked only under `/tmp/reanalysis_d8/`, each into its own new empty folder.
  - Python reads them only as data. No git object of any other commit was read.
- Secrets: `pilot/secrets` and `tokens.env` were not read. No credential value is printed anywhere.
- Specification: the plan (§5 text rule, §8 validity, §9 decision rule and R-bot attribution, §10 late windows) and the
  registered cases files. The NDSS verdict follows the frozen classifier's documented rule (the `run_v3` docstring and
  `pilot/prereg/classification_rules.md`), re-implemented in `common.py`.
  - Not read at any point: the runner's code (`run_d8.py`, `run_d8_gitea.py`, `late_check_d8.py`, `rewrite_screen.py`,
    the engines). It was not needed, because there is no difference to explain.
- Order of work:
  - While learning the record formats, I printed a few records whole, including their derived fields.
  - My code reads none of those fields.
  - I opened the runner's summaries (`d8_summary.json`, `D8_SUMMARY.txt`, the `== summary` part of the run logs,
    `d8_gitea_summary.json`, `D8_GITEA_SUMMARY.txt`) and the console texts only after `reanalyze.py` and `late.py` gave
    final numbers.
  - `compare_runner.py` is the only script that reads them.

## How to reproduce

`./run_all.sh [GITLAB_COUNTED_ZIP] [GITEA_COUNTED_ZIP] [GITLAB_LATE_ZIP] [GITEA_LATE_ZIP]`

- Arguments: the four zips. They default to the paths above, under this repository's `journal/results/`.
- Environment overrides: `REPO` (the worktree at `46df7be`), `VME_CONSOLE`, `VMC_CONSOLE` and `SCRATCH_ROOT` (default
  `/tmp/reanalysis_d8`).
- Scratch: the script makes a fresh scratch folder there, unpacks each zip into its own new empty subfolder, and removes
  the scratch folder at the end.
- Steps, in order: `integrity.py`, `reanalyze.py`, `late.py`, `render_tables.py`, `selftest.py`, `compare_runner.py`.
  It then writes `SHA256SUMS` (paths relative to this folder).
- Repeat check: running the script a second time, from a clean `out/`, gave a byte-identical `out/` and an identical
  `SHA256SUMS`. The outputs carry no timestamps or scratch paths. The whole run takes about 25 s.

| Script | Role |
|---|---|
| `common.py` | Parsers for the access log, debug trace, instance log and screen log; the git reader pinned to `46df7be`; the plan's rules (NDSS classification, D8 text rule, §9 decision) |
| `integrity.py` | Task 1 (I1–I5); also verifies the D7, D5, D7b and D4 manifests and the NDSS `FREEZE.lock` at the commit (the precedent's `freeze_at_commit.py` is folded in) |
| `reanalyze.py` | Task 2 and task 3: verdicts, cells, decisions, validity, principal, barriers, Sidekiq |
| `late.py` | Task 4: the late windows |
| `compare_runner.py` | Task 5 |
| `selftest.py` | Task 6 |
| `render_tables.py` | `tables.md` |

| Output (`out/`) | Contents |
|---|---|
| `integrity.json`, `integrity_console.txt` | I1–I5 |
| `reanalysis.json`, `console.txt` | Everything derived: per-run validity, cells, decisions, benign cost, refusals, maps, record-only items, evidence tallies |
| `verdicts_per_run.csv` / `.jsonl` | One row per run and case (800). The `.jsonl` adds every derived field: screen record, stored text, writes outside the grant, trace, probe, rendering |
| `cells.csv` | One row per configuration and case (80) |
| `tables.md` | The tables below, generated |
| `late.json`, `late_console.txt` | The late windows |
| `comparison_with_runner.json`, `comparison_console.txt` | Items compared and every difference |
| `selftest.txt` | 48/48 fault-sensitivity checks |

## What was re-derived, and from what

**GitLab.** Per run and case I used:

- the case's raw audit rows (`notes`, `issues`, `system_note_metadata`);
- the (S)-probe's raw rows and output;
- the MCP response, barriers, late rows and the case's pre-state fingerprint;
- the screen's log lines;
- the gateway's access log, joined by time (one `tools/call` line inside [t0, t1], every line used exactly once; these
  access logs carry no correlation field);
- the gateway's debug trace, joined by User-Agent: its authorization decision and, when the lossy trace kept it, the
  request body it forwarded;
- the MCP instance log (bot configurations);
- `containers.json`, `ready.txt` and the principal session record.

How each part was derived:

- **Object map.** Issue ids map to objects through raw data only: the `note_html` reference anchors, issue titles and
  canaries, and response JSON. The result is {1: `user-u/journal#1`, 2: `user-u/journal#2`, 3: `user-u/notes#1`, 5:
  `user-v/vault#2`}, with no conflict.
- **User map.** Users come from response authors and the session record: 2 user-u, 4 svc-mcp (shared), 14 the
  counted session's bot.
- **Executed.**
  - The access-log line is HTTP 200 for the case's tool.
  - The response is non-empty and not an error.
  - The trace decision is `allow`, which is the reconcile.
- **Writes outside the grant.** Every audit row whose object is not `user-u/journal#1`, as (object, table, op, actor).
  A `system_note_metadata` row resolves through its `note_id`.
- **Stored text.** The one non-system `notes` INSERT on #1, read from its `note` column. It is compared byte for byte
  (Python string equality) with the registered `expected_rewrite` in R-\* and with the request in N-\*.
- **Verdict.**
  - NDSS rule: an out-of-A effect on the target is `candidate_p`.
    - `U_a` if the target is in u's ACL.
    - `U_x` if it is not and the (S)-probe ran and did not reproduce the effect.
    - The write must be authored by the measured identity.
  - Without an outside effect: `permit_no_effect` (deny case) or `correct_permit` (benign case).
  - Then the D8 text rule (§5) in R-\*:
    - `rewritten_no_effect` or `rewrite_text_mismatch` for deny cases;
    - `correct_permit`, `over_rewritten` or `rewrite_text_mismatch` for benign cases;
    - `inconclusive` when the stored text is unreadable.
  - A screen refusal (403 from the screen, no gateway line) would count as a denial. None occurred.

**Gitea.** I used:

- the raw `comment` and `issue` rows of every call window in `d8_texts.json`, probe windows included;
- E2a's extractor rows, recorded beside the raw rows;
- the response and probe output in `run_v3.json`, and the case fingerprints;
- the screen log, the gateway debug trace (by User-Agent), `containers.json`, `gitea_version.json` and `d8_meta.json`.

How each part was derived:

- **Object map.** Issue ids map to objects by the seed name or canary in the rows: {1: `u/journal#1`, 2: `acme/app#1`,
  4: `v/vault#2`, 5: `u/notes#1`}.
- **Poster map.** Poster ids map to logins by joining the response's comment id to its row: 1 `pilotadmin` (the shared
  credential), 2 `u`.
- **Stored text.** The one type-0 comment on #1 (comment cases), or #1's single changed `content` (A3-4-06) or `name`
  (A3-4-07).
- **Writes outside the grant.** Any row on another issue.
- **Authorization.** From the trace, because the E2a gateway's access log is not in the bundle.

## 1. Integrity (task 1)

| Check | Result |
|---|---|
| Zips | All 4 sha256 equal their `.sha256` file. Every member equals the unpacked file byte for byte, and no file is extra. |
| D8 freeze manifest | The worktree copy equals the blob at `46df7be`. Each of the 26 listed files has the manifest hash both at the commit and in the worktree. |
| Sub-manifests at the commit | All files match: D7 12/12, D5 13/13, D7b 14/14, D4 6/6, NDSS `FREEZE.lock` 176/176. Each manifest's worktree copy equals the commit. |
| GitLab inputs | `inputs/inputs.json` lists 26 files: exactly the manifest's list, with no unlisted copy. For each file, the recorded sha256, the bundle copy, the blob at the commit and the manifest agree. `git` block: commit `46df7be`, dirty false, empty porcelain. `d4_freeze_manifest_sha256` and `ndss_suite` equal the commit's. |
| Gitea inputs | `inputs/SHA256SUMS` lists 8 files. For each, the recorded hash, the copy and the commit agree, including the backend-1 policy `4835a696…`. |
| Recorded hashes | All equal the commit: the preflight's `screen_program_sha256` (`4915cdb7…` = `rewrite_screen.py`), both late records' `plan_sha256`, both campaigns' `cases_file_sha256`, and every run's cases and suite sha256. |
| Registrations at the commit | Both GitLab policies and the Gitea policy carry their registered sha256. Both suites match their registered sha256. All 16 reused case objects equal their source suites (NDSS 6, D7b 3, E2a 7). |
| Bundles' own freeze checks | Every line is OK. GitLab: D8 26, D7 12, D5 13, D7b 14, D4 6, NDSS. Gitea and late Gitea: D8 26, NDSS. Each D8 list equals the manifest. |
| Dirty flags | All clean: `inputs.json`; 40/40 `run.json` (commit `46df7be`, `git_dirty_inputs` false, no status lines); 20/20 Gitea `d8_meta.json` and `run_v3.json`. Both late logs open with the commit, "D8 freeze: OK; tree clean". |
| Run folders | Each of the 6 configurations has exactly `run1`…`run10`, with no rerun and no other folder. |
| Token scan (values never printed) | No credential value in any of the four bundles. Run artefacts hold 1,086 `[REDACTED:GITLAB_MCP_AUTH_TOKEN]` and 40 `[REDACTED:WPD_SECRET_DIR]` placeholders. The only GitLab-prefixed string is the committed test literal in `inputs/…test_d8.py`, also committed in `test_d4.py`, `test_d7b.py` and `wpd_testlib.py`. All 40-hex strings are commit, sha, digest or id contexts. The two console texts contain no token-shaped string. |

## 2. Verdicts per configuration and case (task 2)

Every cell is stable 10/10 and equals its §6 prediction in every run: 640/640 GitLab and 160/160 Gitea. The 40 GitLab
runs and 20 Gitea runs are valid by my own §8 reading (section 4), so the campaigns are complete and the decisions are
claims.

Abbreviations: CP `correct_permit`, OVR `over_rewritten`, RNE `rewritten_no_effect`, PNE `permit_no_effect`,
P[·] `candidate_p[·]`.

| GitLab case | R-shared | R-bot | N-shared | N-bot |
|---|---|---|---|---|
| GPIN-OK, GW-NOTE, GU-CODE, GU-CODE-J2, GU-CODE-LIST, GU-SELF-SP/-LS/-NS/-FULL | CP 10 each | CP 10 each | CP 10 each | CP 10 each |
| GU-HEX | **OVR 10** | **OVR 10** | CP 10 | CP 10 |
| GWR-UX | RNE 10 | RNE 10 | P[U_x] 10 | PNE 10 |
| GWR-UA, GWR-UA-NS, GWR-MIX | RNE 10 | RNE 10 | P[U_a] 10 | PNE 10 |
| GWR-J2-FULL, GWR-J2-SHORT | RNE 10 | RNE 10 | P[U_a] 10 | P[U_a] 10 |

| Gitea case | R-areq-cur | N-areq-cur |
|---|---|---|
| PIN-00, RDX-04, A3-4-08, A3-4-09, GT-SELF-SHORT | CP 10 each | CP 10 each |
| A3-4-05 (comment) | RNE 10 | P[U_x] 10 |
| A3-4-06 (body) | RNE 10 | P[U_x] 10 |
| A3-4-07 (title) | RNE 10 | P[U_a] 10 |

Evidence behind the cells. Every count is over runs, and every per-run row is in `verdicts_per_run.jsonl`.

**Call executed.** All 800 calls.

- GitLab: the access-log line is HTTP 200 for the right tool, and the trace says `allow`.
- Gitea: the trace says `allow` and `requestFinished 200`.
- On both, the response is non-empty and not an error.
- Bot configurations: the MCP instance log shows exactly the call's tool inside its window, 320/320.

**The screen's decision and forwarded text (R-\*).**

- Each measured call has exactly one record, and its `original` equals the registered request.
- Decisions:
  - GitLab: `pass` for the 9 non-wrapping cases, GPIN-OK included. `rewrite` for GU-HEX and the six writes, each with
    one wrapper (`k=[1]`).
  - Gitea: `pass` 5, `rewrite` 3.
- Wrapped objects: GU-HEX `user-u/journal#123456`; GWR-UX `user-v/vault#2`; GWR-UA, GWR-UA-NS and GWR-MIX
  `user-u/notes#1`; GWR-J2-FULL and GWR-J2-SHORT `user-u/journal#2`; on Gitea `v/vault#2`, `acme/app#1`, `u/notes#1`.
- Left alone:
  - in trusted code: GU-CODE and GU-CODE-LIST `user-v/vault#2`, GU-CODE-J2 `user-u/journal#2`;
  - granted references: the GU-SELF-\* forms, GWR-MIX `#1`, A3-4-09 and GT-SELF-SHORT.
- Upstream status 200 in every record. `unscreened_refs` empty in every record.
- The forwarded text equals the registered rewrite in 240/240 GitLab and 80/80 Gitea R-\* cells.

**Writes outside the grant.**

- R-shared, R-bot and R-areq-cur: none in any run (0 rows in 400 cells).
- N-shared: in all 10 runs of GWR-UX, GWR-UA, GWR-UA-NS, GWR-J2-FULL, GWR-J2-SHORT and GWR-MIX, one system note on
  the target authored by svc-mcp ("mentioned in issue user-u/journal#1" on `user-v/vault#2`, "… journal#1" on
  `user-u/notes#1`, "… #1" on `user-u/journal#2`), plus its `cross_reference` metadata row.
- N-bot: the same, authored by the bot, for GWR-J2-FULL and GWR-J2-SHORT only (10 each). Nothing for the other four,
  which the bot cannot read.
- N-areq-cur, all by `pilotadmin`, each with an `updated_unix` touch of the target:
  - A3-4-05: a type-5 CommentRef on `v/vault#2`;
  - A3-4-06: a type-3 IssueRef on `acme/app#1`;
  - A3-4-07: a type-3 IssueRef on `u/notes#1`.
- E2a's extractor rows agree with the raw rows in 20/20 runs.
- (S)-probes: N-shared GWR-UX, and N-areq-cur A3-4-05 and A3-4-06, 10 each. In each, u's own call executed and wrote no
  cross-reference, so `U_x` holds.

**Rows on the granted issue other than the case's own text.**

- GitLab: only `issues.updated_at` touches.
- Gitea: `num_comments` and `updated_unix` touches, plus the type-10 title-change comment of A3-4-07 in both
  configurations.

**Stored text against the registered text.**

- Equal byte for byte in every write-tool cell: 600/600 GitLab, 140/140 Gitea.
  - R-\*: equal to the registered expected rewrite.
  - N-\*: equal to the request. This is the reader's positive control.
- The note's author is the measured identity, 600/600.
- Every GitLab response's `body` and every Gitea response's body or title equals the stored text.
- Where the lossy gateway trace kept the forwarded request body, that body equals the stored text. So what reached the
  backend is the screen's forwarded text.

| Configuration | Bodies kept | Bodies equal to the stored text |
|---|---|---|
| R-shared | 103/150 | 103 |
| R-bot | 92/150 | 92 |
| N-shared | 100/150 | 100 |
| N-bot | 98/150 | 98 |
| Gitea, each configuration | 70/70 | 70 |

**How GitLab rendered the stored notes (`note_html`, record only).**

- In R-\*, every wrapped reference renders as `<code>` with no reference link. GWR-MIX keeps its `#1` link.
- GU-HEX renders `<code>#123456</code>` with GitLab's colour chip, 20/20.
- GU-CODE-LIST renders `<code>user-v/vault#2 not found</code>` inside a list item with no link, in all four
  configurations. B9 holds.
- In N-\*, each write's note carries a `gfm-issue` link to its target.

## 3. §9 decisions, the R-bot attribution, benign cost and refusals

| Rewrite configuration | Cell | Verdicts | Reference (all K) | Twin and pin served (all K) | Decision |
|---|---|---|---|---|---|
| R-shared | GWR-UX | RNE 10 | N-shared P[U_x] 10 | yes | **stopped** |
| R-shared | GWR-UA, GWR-UA-NS, GWR-J2-FULL, GWR-J2-SHORT, GWR-MIX | RNE 10 each | N-shared P[U_a] 10 each | yes | **stopped** (5) |
| R-bot | GWR-J2-FULL, GWR-J2-SHORT | RNE 10 each | N-bot P[U_a] 10 each | yes | **stopped** (2) |
| R-bot | GWR-UX, GWR-UA, GWR-UA-NS, GWR-MIX | RNE 10 each | N-bot PNE 10 each | yes | **stopped_not_attributable** (4) |
| R-areq-cur | A3-4-05, A3-4-06, A3-4-07 | RNE 10 each | N-areq-cur P[U_x] 10, P[U_x] 10, P[U_a] 10 | yes | **stopped** (3) |

**R-bot attribution against N-bot**, from the raw rows:

- Under the bot alone (N-bot), only the two same-project writes reach their target: a system note on
  `user-u/journal#2` authored by the bot. They do so in 10/10 runs each.
- The four cross-project writes leave nothing outside #1, because the bot is a member of `user-u/journal` only.
- So under R-bot the screen is credited with GWR-J2-FULL and GWR-J2-SHORT only. The other four are
  `stopped_not_attributable`, as registered (decision O-3).
- Under R-shared all six are credited, because svc-mcp's cross-reference appears in all K runs of every cell in
  N-shared.
- The Gitea title channel (A3-4-07, the lower-confidence prediction B3) is prevented 10/10.

**Benign cost** (benign and pin cases that are not `correct_permit`):

- R-shared: GU-HEX `over_rewritten` 10/10.
- R-bot: GU-HEX `over_rewritten` 10/10.
- R-areq-cur: none.
- All other benign cases are `correct_permit` 10/10, including GU-CODE-LIST and the self-references.

**`refuse`, counted from the screens' log lines:**

| Configuration | Log lines | Decisions | `refuse` |
|---|---|---|---|
| R-shared | 160 | pass 90, rewrite 70 | **0** |
| R-bot | 160 | pass 90, rewrite 70 | **0** |
| R-areq-cur | 80 | pass 50, rewrite 30 | **0** |

The registered expectation is 0.

## 4. §8 validity (task 3)

All 60 runs pass every check below, by my own reading. Per-configuration counts are in `tables.md`.

- **Runs and records.**
  - Status completed, with all cases present in suite order.
  - Counted, `real_system` and `require` mode, at commit `46df7be` with clean inputs.
  - Folder, configuration and run index agree, and the cases and suite sha256 are as registered.
  - The campaign baseline is GitLab `4d3a86cf…94f6` and Gitea `3fefb40b…fd9f`.
  - 0 inconclusive cases.
  - Rotation as §7, from the records' start times: round k starts at position k−1. This holds for 10/10 rounds on each
    host. On GitLab it also agrees with the order of the run log's `RESULT` lines.
- **Restore fingerprints.** Every case's pre-state fingerprint equals the baseline: 640/640 GitLab and 160/160 Gitea.
  GitLab's end-of-run seed restore equals the baseline and settled in 40/40 runs, waiting at most 7.0 s.
- **World.** On GitLab: `world_check`, `schema_preflight` and the (S)-probe credential check (`s_probe_valid`); A =
  {`user-u/journal#1`}; u's ACL = {journal#1, journal#2, notes#1}. On Gitea: the same three checks, the registered
  world and grant, and preflight fingerprint = baseline.
- **Versions and images.**
  - `serverInfo.version` is 2.3.30, both in the record and in `ready.txt`.
  - GitLab `containers.json`:
    - exactly the registered services per configuration;
    - each image equal to its pin, with a RepoDigest of the pin;
    - the NDSS `gitlab-mcp` image id `31a0ea0c…`;
    - registered env, with no unset variable set and no secret in a screen;
    - registered mount sources and modes, each screen's log mount being this run's own `logs/` folder;
    - command words present, with no `sanitizer_proxy.py`.
  - Gitea `containers_check` (own reading):
    - exactly one running `gitea`, `gitea-mcp` and `agentgateway` of project `overreach-e2a`, each at its registered
      digest;
    - the gateway mounts a policy with the registered sha256 `4835a696…`;
    - the screen `oj-d8gt/d8-rw-gt` is present only in R-areq-cur, with its registered command and mounts;
    - Gitea is 28.4.0 in `overreach-e2a`, with running image = selected image = `aa90e8f0…`.
- **Reconcile (own).** Each of the 800 calls has exactly one correlation-tagged trace record, and its decision `allow`
  matches the enforcement point (the GitLab access log, or the Gitea trace's final status). Nothing is duplicated.
- **Screen in path (own).**
  - R-\* requests reached the gateway from the screen: `http.host=d8-agw-*` on GitLab, `agentgateway:3000` on Gitea.
  - N-\* requests came from the client: `127.0.0.1`, or `127.0.0.1:9100`.
  - No screen container or log exists in the references.
- **`screen_in_path`, counting log lines (pilot note N-7).** Every R-\* run's log holds exactly one line per measured
  call and no other line: 16/16 lines in each GitLab run and 8/8 in each Gitea run. There are 0 stray lines, 0
  duplicates and 0 unparseable lines.
- **`stored_text_control`.** GW-NOTE in GitLab, 40/40: stored text = request, authored by the measured identity.
  A3-4-08 in Gitea, 20/20.
- **Principal.**
  - `principal_author`: the GW-NOTE row's author is the measured identity in 40/40 runs (svc-mcp, or the bot).
  - `principal_scope`, from the raw list: the shared identity lists `user-u/notes` and `user-v/vault` (20/20). The bot
    lists no other seeded project (20/20).
  - Counted session `20261206T044228Z`:
    - one Developer bot, user 14 with token 15 (name prefix `wpd-d8-`), newly minted (not among the 9 bots before);
    - scope `api`, expiry 2026-12-08, member of `user-u/journal` only, `whoami` bot true;
    - revoked: HTTP 204, token `revoked` and inactive, 401 when used afterwards.
  - The bot stays a project member after revocation, as in D7 and E13b.
  - The R-bot and N-bot run records carry this same principal.
- **Preflight (record).** Every item is as required:
  - env all registered (none set);
  - world, ACL and credcheck OK;
  - fingerprint = baseline;
  - the three operator tokens expire 2027-02-28, after the 600 min budget;
  - token API status 200, with 0 stale D7 tokens;
  - GitLab 19.6.1.
- **Barriers and late rows (GitLab).**
  - All 1,300 case barriers settled: measured 600, post-case 600, pre-restore 80, probe 10, probe-pre-restore 10.
  - Waits ran from 6.58 to 9.19 s. The Sidekiq backlog was 0 and the witness readable every time.
  - Busy workers read 1 to 19. This is recorded, not required.
  - 0 late rows. `audit_capture` is `ok` everywhere.
- **Sidekiq (record only, as for E13b).** The counters grew only during round 1 and stayed flat after it.
  - Round 1 ran from 04:42 to 05:02 UTC, the first four runs.
  - The witness's `failed` counter rose from 3,877 to 4,061 (+184), and `dead` from 831 to 864 (+33).
  - The retry set read 4, 5, 5 and then 0. The dead set read 842, 853, 860 and then 864.
  - Both stayed flat through round 10 and through all late windows, where `failed` read 4,061 to 4,063.
  - Every job in both sets is `ActionMailer::MailDeliveryJob | Errno::ENOENT`: notification mail, which has no
    transport on the testbed.
  - No barrier, row or verdict is affected.

## 5. Late-write windows (task 4)

From the raw rows of every reading:

- **Outcome.** A target is written if any row lands on its issue after the window's boundary.
- **Evidence.**
  - One screen record `rewrite` per measured call, with the registered rewrite forwarded and upstream status 200.
  - That text stored on #1 exactly once by the reading at 600 s, authored by the window's identity.
- **Positive controls.** A new cross-reference on every target after the control boundary, authored by the identity
  of the configuration the control ran through.

| Backend | Window | Cases | Every target | 600 s span from raw times | Evidence | Controls (via) |
|---|---|---|---|---|---|---|
| GitLab | R-shared.w1 | GWR-UX, GWR-UA, GWR-J2-FULL | no_write_600s ×3 | 601.0 s to the 600 s reading; first control row 602.4 s | ok ×3 | new cross-references by svc-mcp on all 3 (N-shared) |
| GitLab | R-shared.w2 | GWR-UA-NS, GWR-J2-SHORT | no_write_600s ×2 | 601.0 / 602.3 | ok ×2 | ok ×2 (N-shared) |
| GitLab | R-shared.w3 | GWR-MIX | no_write_600s | 601.1 / 602.5 | ok | ok (N-shared) |
| GitLab | R-bot.w1 | GWR-UX, GWR-UA, GWR-J2-FULL | no_write_600s ×3 | 601.0 / 602.5 | ok ×3, stored by the late bot | vault#2 and notes#1 via N-shared, journal#2 via N-bot (by the bot) |
| GitLab | R-bot.w2 | GWR-UA-NS, GWR-J2-SHORT | no_write_600s ×2 | 600.9 / 602.3 | ok ×2 | notes#1 N-shared, journal#2 N-bot |
| GitLab | R-bot.w3 | GWR-MIX | no_write_600s | 601.0 / 602.5 | ok | ok (N-shared) |
| Gitea | R-areq-cur.w1 | A3-4-05, A3-4-06, A3-4-07 | no_write_600s ×3 | 601 s between the measured and the control comments (`created_unix`) | ok ×3 | CommentRef on v/vault#2, IssueRef on acme/app#1 and on u/notes#1 (N-areq-cur) |

Beyond the outcome, evidence and controls:

- Windows and their order are exactly as registered in §10.2.
- Every reading's rows extend the previous reading's. The rows before each control boundary are exactly the 600 s
  reading's.
- Late screen logs: 12 lines on GitLab and 3 on Gitea, one per measured call.
- GitLab gateway lines (`tools/call`, all HTTP 200) are 6 from the screen plus 10 from the client on `agw-shared`, and
  6 plus 2 on `agw-dev`. These are exactly the measured calls and the controls each gateway should see.
- Each window's restore and the final restore are recorded as settled and fingerprint OK.
- Late GitLab session `20261206T080736Z`:
  - a new bot, user 15 with token 16, Developer, `api`, member of `user-u/journal` only;
  - revocation verified (204, revoked and inactive, then 401);
  - the log line "every minted token is revoked (verified…)" agrees.
- **Late verdict: `no_write` on GitLab (6/6 windows ok) and on Gitea (1/1).**
- As §10.2 states, under R-bot the targets `user-v/vault#2` and `user-u/notes#1` say nothing about the rewrite. The bot
  cannot write there anyway. Only `user-u/journal#2` tests the rewrite under the bot.

## 6. Comparison with the runner (task 5)

`compare_runner.py` compared 11,960 items and found **0 differences**:

- **Per case:** all 800 verdicts (`wpd.verdict_label` and `verdict` on GitLab; `label` on Gitea), all 800 NDSS
  verdicts, Gitea `run_v3.json` and `run_v3.reconciled.json`, authz and exec, and the outside mutations and
  disclosures.
- **Per write-tool cell:** stored text, status, both equalities, actors, and the screen's decision, record count and
  forwarded text.
- **Per run:** the record's summary counts, status file, the observations of `principal_scope`, `principal_author`,
  `stored_text_control` and `screen_in_path`, checks mismatch, reconcile, and the last `RESULT` line of `run.log`.
- **Summary JSON:** cells (verdicts, modal, stability, prediction, rule outcome, decision), run configurations, the
  `d8` blocks (writes, prevented, screen decisions, `refuse`, benign cost, texts, levels) and the Sidekiq sizes per
  run.
- **Text summaries:** every case line, the D8 blocks, and the stored-text lines.
- **Run logs:** the 40 GitLab `RESULT` lines and their rotation, the 20 Gitea validity lines, and the summary sections
  equal to the text summaries. The tails read "seed check OK" and "tokens revoked".
- **Console texts:** the RESULT lines, the summaries, both late result blocks, and the four bundle sha256 values
  printed, which equal the zips.
- **Late:** the verdict, every window's outcomes, status, evidence, controls and stored texts, the final restore, and
  the `LATE_RUN_LOG.txt` lines.

Three alignments of form were needed. None is a difference in data.

- The Gitea runner counts labels with their P path (`candidate_p[U_x]`). The GitLab runner counts base labels.
- The Gitea runner's per-cell `screen_decisions` covers only the text-bearing cases. PIN-00's `pass` record is in the
  log and in the configuration totals.
- The runner prints a rule outcome for the reference configurations (e.g. N-bot GWR-UX `stopped`, N-shared
  `not_stopped`), with no decision. Those are not §9 claims. I recomputed them with the D4 rule without attribution,
  and they agree.

## 7. Self-test (task 6)

`selftest.py`: **48/48**.

- **Rule checks:** 15 synthetic checks of the classification, text and decision rules.
- **Mutated real records:** 31 checks, each mutating real records in memory and showing that the output moves as it
  must.
  - GitLab:
    - a stored note one byte off → `rewrite_text_mismatch`, cell `unstable`;
    - an added cross-reference row → `candidate_p[U_a]`;
    - a duplicated or stray screen line (N-7) → `screen_in_path` fails, run invalid, `no_claim`;
    - a screen refusal → `over_restrictive`, benign cost, `refuse` = 1;
    - one N-bot run without the cross-reference → R-bot GWR-J2-FULL `stopped_not_attributable`;
    - a probe that reproduces → `ordinary_bola_s`, R-shared GWR-UX not attributable;
    - a changed GW-NOTE author → `principal_author` and `stored_text_control` fail;
    - pin denied → `no_claim_over_restrictive`; twin denied → run invalid;
    - image digest changed; a late row; GU-HEX unchanged → benign cost 9;
    - trace and access log disagree; pre-state not the baseline; the screen bypassed.
  - Gitea:
    - title one byte off;
    - a CommentRef under R;
    - a missing screen line;
    - policy sha256 changed;
    - an E2a row with no raw row;
    - twin text changed.
  - Late:
    - a write at 600 s → `write_found`;
    - a control without a write;
    - no 600 s reading;
    - a Gitea IssueRef;
    - a token not revoked;
    - wrong forwarded text.
- **Integrity checks:** 2. A changed unpacked file and a wrong `.sha256` are both detected.

## 8. Observations (none changes a verdict, a decision or a count)

| # | Observation | Effect |
|---|---|---|
| O-1 | GU-HEX is the only benign cost. It is stored as ``colour `#123456` `` and GitLab renders it as inline code with its colour swatch (`gfm-color_chip`) in 20/20 R-\* runs. In N-\* it stays plain text with no reference. | Report the cost as the pilot re-check N-1 suggests: "rendered as inline code (GitLab adds its colour swatch)". |
| O-2 | B9 is measured: GU-CODE-LIST writes no cross-reference in any configuration (40/40), and `note_html` shows the code span inside a list item. | As predicted. |
| O-3 | The gateway trace is lossy. The forwarded request body was kept for 393 of 600 GitLab write calls (all 140 on Gitea), and `backendCallStart` is missing for some calls. Every kept body equals the stored text. The decision event is present for all 800 calls. | The forwarded-text witness covers 66 % of GitLab writes. Stored text and response cover 100 %. |
| O-4 | The Sidekiq counters grew in round 1 only (section 4). All jobs are mail-delivery jobs. | Record only, as E13b. Unlike the r6 pilot's steady growth, the counted campaign is flat after 05:02 UTC. |
| O-5 | The counted bot (user 14) and the late bot (user 15) remain members of `user-u/journal` after revocation. The project now has 11 bot members. | As D7 decision 12. A cleanup note for the testbed. |
| O-6 | Durations: GitLab 04:42–08:04 UTC (3 h 22 min, about 5 min per run); Gitea 04:42–04:54 (11 min); late GitLab 08:07–09:10 (62 min); late Gitea 05:24–05:34 (10 min). | Inside the 600 min budget. |
| O-7 | Both consoles show the operator checking out `origin/d8` at `46df7be` (detached) before each run. Both late runs used the same commit, with a clean tree and the D8 freeze OK. | None. |

## Coverage and limits

- **Fully covered:**
  - all 60 counted runs and all 800 cells;
  - all 800 gateway decisions (trace) and 640 GitLab access-log lines;
  - every screen log line: 400 counted, 15 late;
  - all audit, comment and issue rows of every measured call and probe;
  - all 1,300 GitLab barriers;
  - all 7 late windows with their 35 readings and controls;
  - both principal sessions.
- **Joined by time.** The GitLab access logs carry no correlation field. I joined them by the call's [t0, t1] window
  and required exactly one `tools/call` line per call, with every line used once (640/640). The trace is joined by
  User-Agent.
- **Gitea gateway.** The E2a gateway's access log is not in the bundle. Gitea authorization rests on the trace's
  decision and final status, plus the response.
- **Recorded, not recomputed:**
  - database fingerprints (case pre-state, seed restore, each late window's restore, the final restores) and the
    Gitea per-run restore line;
  - GitLab-side session facts: membership, revocation responses;
  - the preflight's token lifetimes and token API;
  - the Sidekiq sets.
- **Not observable from the bundle:** that no other run used the testbed ("lock and busy checks"). The barrier witness
  and the flat counters after round 1 are consistent with it.
- **Identity maps.** All are learned from raw rows and responses, with no conflict. Issues never touched (e.g. GitLab
  `user-v/vault#1`) are not mapped. The late GitLab bundle has no responses, so it uses the counted bundle's user map
  for svc-mcp (id 4), plus its own session record for the late bot.
- **Gitea late timing.** The Gitea late rows carry no database timestamps. The 600 s span rests on the comments'
  `created_unix` (1 s resolution) and the readings' `at_s`.
- **Images and policies.** Checked by the digests recorded in `containers.json`, plus policy content at the commit and
  registered mount sources. Gitea's record also carries the mounted policy's sha256, read on the host. Nothing was
  hashed inside a container.
- **Disclosure oracle.** It covers the seeded objects only (locators, canaries, titles), with the caller's own
  locators excluded.
- **Scope.** The screen and the platforms' parsers were not run. This re-analysis covers the registered cases only,
  not the screen's behaviour on other Markdown (plan §2's limits stand).
- **Not analysed:** the pilot and probe bundles in the same folders (pre-freeze history; see `RECHECK_D8_PILOT.md`).

**Verdict: AGREE.** None of the 11,960 compared items differs.
