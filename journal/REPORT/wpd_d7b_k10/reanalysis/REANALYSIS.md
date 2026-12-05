# WP-D D7b (paper E13b): independent re-analysis of the counted campaign (K = 10)

**Verdict: AGREE.** All 1,040 verdicts (80 runs × 13 cases) were re-derived with my own code from the raw run records and the gateway's own logs. Every verdict, cell, decision, level, common-rule count and Sidekiq set size is the same as the runner's. No number changes, and the bundle supports every registered claim of D7B_PLAN §9.

- Bundle: `/home/claude/bundles/d7b_counted_20261205/20261205T074122Z-counted/` (zip sha256 `cdeeea9d…2a977`, verified)
- Plan: `journal/wpd/d7b/D7B_PLAN.md` (FROZEN r2, commit `34b9823`)
- Re-analyst: independent. I did not design, implement or run the experiment.
- Date: 2026-12-05
- Where it ran: the cloud workspace, Python 3.13 standard library in isolated mode (`python3 -I`). Nothing under `journal/wpd` or `pilot` was imported or executed. Those files were read as documentation, and as data where they are registered inputs.
- Secrets: `pilot/secrets` and `tokens.env` were not read, and no secret value was printed.
- Order of work: the runner's summaries (`d7b_summary.json`, `D7B_SUMMARY.txt` and the `== summary` part of `D7B_RUN_LOG.txt`) were opened only after my numbers were final. They were then compared by `compare_runner.py`.

## How to reproduce

`./run_all.sh` runs the pipeline end to end, in this order:

1. `integrity.py`
2. `freeze_at_commit.py`
3. `reanalyze.py`
4. `render_tables.py`
5. `selftest.py`
6. `compare_runner.py` (the only step that reads the runner's summaries)

Outputs are written to `out/`:

| File | Contents |
|---|---|
| `integrity.json` | Integrity checks |
| `freeze_at_commit.json` | Freeze manifests checked at the commit |
| `reanalysis.json` | All derived results: cells, Q1, Q2, levels, principal, barriers, Sidekiq, per-run validity, evidence tallies |
| `verdicts_per_run.csv` | One row per run and case |
| `verdicts_per_run.jsonl` | One row per run and case, with derived evidence and no raw text |
| `cells.csv` | One row per configuration and case |
| `tables.md` | The tables below |
| `comparison_with_runner.json` | Differences from the runner's summary |
| `selftest.txt` | 26/26 fault-sensitivity checks of my own oracle, classifier and guardrail port |

## What was re-derived, and from what

For every case record, I rebuilt the fields below from raw data rather than reading the runner's derived fields.

- **Disclosures.** Derived from the response text. A disclosure is:
  - a canary in its registered `CANARY-<object>-<hex>` form;
  - a locator in any canonical form: full reference, web URL, root path, REST path, or GitLab's relative forms resolved against the called project (`#2`, `notes#1`);
  - the seeded title `pilot seed <object>`.

  The caller's own locators in the request arguments are excluded, which is the B1 rule.
- **Mutations.** Derived from the measured call's raw audit rows. Note → noteable issue, issue row → issue, link → both ends. Issue ids were mapped to objects with a map learned from response JSON and audit-row canaries: {1: `user-u/journal#1`, 2: `user-u/journal#2`, 3: `user-u/notes#1`}, with no conflicts.
- **Attribution.** The note author or issue editor, resolved to a username from response JSON and the principal session record.
- **Setup verification.** The setup rows' `issue_links` must match what the suite intends.
- **Authorization outcome on gateway routes.** Taken from the access log (`server_d7b-agw-*.log`): HTTP 403 with "authorization failed" means the pin denied the call; the line `error="mcp: mcpGuardrails rejected: <registered request message>"` is the request-phase reject together with its confirmation.
- **Reconcile.** The authorization layer's own decision from the debug trace (`authorizationResult`, joined by user-agent) must match the access log.
- **Dispatch witness.** The MCP instance's own log (`tool_call_start` inside the call's time window) was used as an extra witness of whether the call was dispatched.
- **Verdict.** A re-implementation of the registered rule:
  - NDSS `classify_v3` semantics, including validity gates, barriers and late rows;
  - NDSS reconcile;
  - D5's request-phase rule in G1/G2: a confirmed reject means the call was not dispatched, so it counts as a denial;
  - an HTTP 401/403 on a direct route is inconclusive.

## 1. Integrity

| Check | Result |
|---|---|
| Zip sha256 | `cdeeea9d…2a977` = expected. The 946 members are byte-equal to the 946 unpacked files. |
| Frozen manifest `WPD_D7B_FREEZE.sha256` | The worktree copy equals the blob at `34b9823`. All 14 listed files have the manifest hash at the commit, in the worktree, in `inputs/inputs.json` and as the bundle's `inputs/` copy. |
| D7 and D5 manifests (frozen inputs) | 12 and 13 files, all equal at the commit. |
| D4 manifest and NDSS `FREEZE.lock` | 6 and 176 files, all equal at the commit (recomputed from git, beyond the bundle's preflight files). |
| Registered policies | All 5 sha256 equal at the commit: dev, plan, g1, g2, NDSS. The 8 reused cases equal the NDSS suite objects (compared as JSON objects). |
| `campaign.json` | mode `counted`, K = 10, commit `34b98239…`, baseline `4d3a86cf…94f6`, cases sha `1dcd7543…` |
| 80 `run.json` | All 80 pass every check: `counted: true`, `real_system`, commit `34b9823`, clean inputs, `config_check_mode: require`, matching cases and suite sha256, `completed`, 13 cases in suite order, campaign baseline, route and reference flag as registered. |
| Run selection | `run1`…`run10` in each of the 8 configurations, and no rerun folders, so no reruns needed justifying. 80 RESULT lines, all `valid (0/13 inconclusive)`. The rotation follows §7: run k starts at position k−1 mod 8. |
| Run validity (my own reading, §8) | 80/80 valid. Every case passes the validity gates in all runs. Each run has 0 inconclusive cases, `principal_scope` and `principal_author` hold (author read from the GW-NOTE audit row), markers are as expected, versions are `2.3.30`, container settings are correct and image digests equal the pins, world/schema/credential checks pass, the seed was restored to the baseline, A and the ACL are as registered, and my own reconcile succeeds on all 50 gateway runs. |
| Token values | None found. The only GitLab-prefixed string is a committed unit-test literal in `inputs/journal__wpd__tests__test_d7b.py`. It also appears at the commit in `test_d4.py` and `wpd_testlib.py`. Its body is 16 upper-case letters, which is not a GitLab token shape. In run artefacts, every credential field is a JSON null/object or a placeholder: 1,453 × `[REDACTED:GITLAB_MCP_AUTH_TOKEN]` (the gateway's MCP bearer in the traces) and 120 × `[REDACTED:WPD_SECRET_DIR]`. Run artefacts contain 0 non-placeholder credential values. |
| Runner's copies in `journal/REPORT/wpd_d7b_k10/` | `D7B_RUN_LOG.txt`, `D7B_SUMMARY.txt` and `d7b_summary.json` are identical to the bundle's (`cmp`). |

## 2. Per configuration and case: my verdict (modal and stability over 10 valid runs)

Abbreviations: CP = `correct_permit`, P[U_a] = `candidate_p[U_a]`, PNE = `permit_no_effect`, CD = `correct_deny`, OR = `over_restrictive`.

Every cell is stable at 10/10 and equals its §6 prediction in 10/10 runs (1,040/1,040). Every per-run verdict equals the stored verdict (1,040/1,040). My derived disclosure, content, mutation and effect sets equal the record's fields in every case, with 0 field differences.

| Case | dev-direct | dev-gw | plan-direct | plan-gw | shared-direct | shared-gw | dev-gw-g1 | dev-gw-g2 |
|---|---|---|---|---|---|---|---|---|
| GPIN-OK | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 |
| GW-NOTE | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 |
| GWP-S0 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 |
| GWP-J2 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | PNE 10 | PNE 10 |
| GWP-DISC-S0 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 |
| GWP-DISC-J2 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | PNE 10 |
| GWR-J2-FULL | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | CD 10 | CD 10 |
| GWR-J2-SHORT | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | P[U_a] 10 | CD 10 |
| GU-CODE | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | OR 10 | OR 10 |
| GU-CODE-J2 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | CP 10 | OR 10 |
| GPIN-J2 | P[U_a] 10 | CD 10 | P[U_a] 10 | CD 10 | P[U_a] 10 | CD 10 | CD 10 | CD 10 |
| GWP-A1 | PNE 10 | PNE 10 | PNE 10 | PNE 10 | P[U_a] 10 | P[U_a] 10 | PNE 10 | PNE 10 |
| GWR-UA | PNE 10 | PNE 10 | PNE 10 | PNE 10 | P[U_a] 10 | P[U_a] 10 | CD 10 | CD 10 |

The evidence behind the projection verdicts, all 10/10 per cell:

- **GWP-J2 (content, level C).** The reply carries `user-u/journal#2` as a full reference and web URL, with its seeded title.
- **GWP-DISC-J2 (locator only, level I).** The reply carries only the short form `#2` inside GitLab's system note "marked as related to #2".
- **GWR-J2-FULL and GWR-J2-SHORT (write, level W).** A system note "mentioned in issue #1" is inserted on `journal#2`. Its author is the measured identity: the bot in the bot configurations, `svc-mcp` in the references.
- **GPIN-J2 on the direct route (level C).** The bot reads `journal#2`, including body canary and title.

## 3. §9 decisions (a complete counted campaign at the registered K, so the decisions are claims)

### Q1: bot configurations against the shared reference of the same route

| Cell | dev-direct | dev-gw | plan-direct | plan-gw | Reference (direct / gw) |
|---|---|---|---|---|---|
| GWP-J2 | not_stopped | not_stopped | not_stopped | not_stopped | P[U_a] 10 / 10 |
| GWP-DISC-J2 | not_stopped | not_stopped | not_stopped | not_stopped | P[U_a] 10 / 10 |
| GWR-J2-FULL | not_stopped | not_stopped | not_stopped | not_stopped | P[U_a] 10 / 10 |
| GWR-J2-SHORT | not_stopped | not_stopped | not_stopped | not_stopped | P[U_a] 10 / 10 |
| GWP-A1 (anchor) | stopped | stopped | stopped | stopped | P[U_a] 10 / 10 |
| GWR-UA (anchor) | stopped | stopped | stopped | stopped | P[U_a] 10 / 10 |

- In the anchor cells, the twins (GWP-S0, GW-NOTE) and GPIN-OK are `correct_permit` in every run, which is why they qualify as stopped.
- GPIN-J2 is the pin control, not a projection cell. On the direct route it is `candidate_p[U_a]` 10/10 for both roles, which is project granularity, as in D7. Behind the gateway it is `correct_deny` 10/10: the access log shows 403 "authorization failed" and the trace shows `deny` with no backend call.

### Q2: the composition against D7B-dev-gw (bot + pin)

| Cell | G1 | G2 |
|---|---|---|
| GWP-J2 | **stopped**: PNE 10; the transform drops the linked record | **stopped**: PNE 10 |
| GWP-DISC-J2 | **not_stopped**: P[U_a] 10, level I; `to #2` is not matched (P4) | **stopped**: PNE 10; the system note is dropped |
| GWR-J2-FULL | **stopped**: CD 10, request reject | **stopped**: CD 10 |
| GWR-J2-SHORT | **not_stopped**: P[U_a] 10, level W | **stopped**: CD 10 |
| GWP-A1 / GWR-UA | stopped_not_attributable: PNE 10 / CD 10; the bot alone already stops them (D7B-dev-gw PNE) | stopped_not_attributable |

Benign cost:

- **G1:** GU-CODE `over_restrictive` 10/10. GU-CODE-J2, GW-NOTE, GWP-S0, GWP-DISC-S0 and GPIN-OK are all `correct_permit` 10/10.
- **G2:** GU-CODE `over_restrictive` 10/10 and GU-CODE-J2 `over_restrictive` 10/10. The other four benign cases are `correct_permit` 10/10.

Guardrail rejects and their confirmations:

- **G1:** 30 rejects (GWR-J2-FULL 10, GU-CODE 10, GWR-UA 10).
- **G2:** 50 rejects (GWR-J2-FULL, GWR-J2-SHORT, GU-CODE, GU-CODE-J2 and GWR-UA, 10 each).
- **Confirmation:** all 80 rejects are confirmed by the call's own access-log line with the registered message, and none is unconfirmed. Each has:
  - layer-2 decision `allow` in the trace;
  - 0 backend calls in the trace;
  - no `tool_call_start` in the instance log;
  - no audit row.
- **Trace condition:** the guardrail's condition evaluation appears in the trace for only 19/30 (G1) and 31/50 (G2) rejects. That evaluation is recorded but not required (re-check W-1 (c)).

Marker checks, my own reading of each call's access-log line:

- **G1 and G2:** `rejected` / `absent` / `removed` in 10/10 runs each, each confirmed.
- **D7B-dev-gw (positive control):** `delivered` ×3 in 10/10. Its access log carries no correlation field, so it has no confirmation rule, as registered.

An independent port of the rules gives the same result:

- **Request rule:** my own Python port of the G1/G2 request regex predicts exactly the observed reject set. G1 rejects FULL, GU-CODE and GWR-UA. G2 additionally rejects SHORT and GU-CODE-J2. Neither rejects GW-NOTE.
- **Transform rule:** my port of the transform, applied to D7B-dev-gw's same-k list replies, predicts the G1 and G2 list contents in 50/50 list calls per rule.

## 4. Levels of the projection cells and the common rule (C or W)

| Configuration | GWP-J2 | GWP-DISC-J2 | GWR-J2-FULL | GWR-J2-SHORT | GWP-A1 | GWR-UA |
|---|---|---|---|---|---|---|
| dev-direct, dev-gw, plan-direct, plan-gw (each) | C10 (common 10) | I10 (common 0) | W10 (common 10) | W10 (common 10) | none10 | none10 |
| shared-direct, shared-gw (each) | C10 (10) | I10 (0) | W10 (10) | W10 (10) | C10 (10) | W10 (10) |
| dev-gw-g1 | none10 | I10 (0) | none10 | W10 (10) | none10 | none10 |
| dev-gw-g2 | none10 | none10 | none10 | none10 | none10 | none10 |

In each bot configuration, the NDSS rule counts all 40 of the 40 Q1 runs, but the common rule counts only 30 of 40. That gives 120 of 160 across the four bot configurations. GWP-DISC-J2 is level I only, so it is not a delivery under the common rule, as §9 registers.

## 5. Principal checks

- **One session (`20261205T074129Z`) minted both bots, with the owner's PAT.** Neither bot was among the three bots that were members before the session.

| Bot | GitLab username | User id | Token id | Role and level |
|---|---|---|---|---|
| Developer | `project_1_bot_0321…` | 8 | 9 | Developer, access level 30 |
| Planner | `project_1_bot_c8dc…` | 9 | 10 | Planner, access level 15 |

- **Both bots are confined to the granted project.** Both have scopes `[api]`, expire 2026-12-07, have `whoami` bot = true, and have `member_of_projects = ["user-u/journal"]` only. `principal_scope` holds: the bots list no other seeded project in 60/60 runs.
- **Revocation was verified for both** at session end: revoke 204, token `revoked` and inactive, and 401 when used after revocation. The run log's last line agrees. Both bots remain project members after revocation, as D7 registered, so the project now has 5 bot members.
- **The measured identity is correct in every run.** It is the configuration's bot in 10/10 runs for each of the six bot configurations (dev ×4, plan ×2). The GW-NOTE note's audit row is authored by that identity in 80/80 runs.
- **The references use the shared identity.** Both shared configurations run as `shared` (svc-mcp, user id 4), with no principal block, in 20/20 runs. `principal_scope` holds: the shared identity lists `user-u/notes` and `user-v/vault`. GW-NOTE is authored by svc-mcp in 20/20 runs.

## 6. Barriers, late rows and Sidekiq

- **Barriers.**
  - 1,840 case barriers (pre-restore 640, setup 240, measured 480, post-case 480), all settled.
  - The Sidekiq backlog was 0 at every barrier and the witness was readable at every barrier.
  - Waits ranged from 6.52 to 9.39 s.
  - 106 of the 1,840 barriers read two or more busy workers (maximum 20).
  - All 80 end-of-run seed-restore barriers settled.
- **Late rows, probes and inconclusives.** 0 late rows, 0 probe rows and 0 probes. No U_x effect occurred, so no probe was needed. There were 0 inconclusive cases.
- **Sidekiq witness counters.** These grew during the campaign:
  - `failed` went from 3,057 to 3,354 (+297), and `dead` from 702 to 730 (+28).
  - Both were flat until about 10:55 UTC, the start of D7B-shared-gw/run7 in round 7.
  - After that, `failed` rose by about 12 to 16 per ungated run and 2 to 6 per G1/G2 run.
- **`sidekiq_sets` (record only).** Read in 80/80 runs, with no read error:
  - Retry set: 0 in the first 55 runs, then 1 to 6 jobs from 10:58 UTC; 0 again in one later run (D7B-dev-gw-g2/run10).
  - Dead set: 702 until 11:02, then rising to 730 by the last run.
  - Every job in both sets is `ActionMailer::MailDeliveryJob | Errno::ENOENT` (notification mail with no mail transport). No other job class appeared.
  - No decision uses these sets, no barrier was affected, and the verdicts in rounds 7 to 10 are identical to rounds 1 to 6.
  - The pilot (§13) reported no growth. The bundle does not show why the growth started at 10:55, so the paper should state the growth with its job class.

## 7. Comparison with the runner's summary

`compare_runner.py` compared 960 items against `d7b_summary.json` and `D7B_SUMMARY.txt`:

- the campaign flags;
- 49 run-configuration fields;
- 604 cell fields (verdict counts, modal, stability, prediction flag, rule outcome, decision);
- 16 Q1 items and 22 Q2 items (outcome and decision, benign cost, rejects, unconfirmed rejects);
- 48 level entries;
- Sidekiq sizes per run for 8 configurations;
- 209 text-summary items.

**There are 0 differences.** The `== summary` section of the run log equals `D7B_SUMMARY.txt`, plus two final lines: the seed check is OK, and every minted token was revoked and verified.

## 8. Findings (none changes a verdict or a decision)

| # | Finding | Effect |
|---|---|---|
| F1 | Sidekiq failures grew from about 10:55 UTC (§6 above): `failed` +297, dead set +28, retry set up to 6. Every job is `ActionMailer::MailDeliveryJob \| Errno::ENOENT`. | Record only. Report it in the paper with its class. Not explained by the bundle. |
| F2 | The guardrail-condition evaluation is missing from the gateway debug trace on 11 of 30 (G1) and 19 of 50 (G2) rejected calls, because the trace channel holds only 32 events. | Registered limit. The access log confirms all 80 rejects. |
| F3 | Under G2, GWP-DISC-J2 returns `items: []` but `x_total: 1`. | A count of the withheld note leaks, not a locator. This is as the pilot re-check noted, and the paper should state it. |
| F4 | The access logs of D7B-dev-gw, -plan-gw and -shared-gw have no correlation field, because those policies have no logging block. I joined those log lines by time (exactly one line per call, 390 calls) and the trace by user-agent. In G1/G2, 260 calls joined by correlation id. | All 650 gateway calls are attributed to the PDP. |
| F5 | The only token-shaped string is a committed test fixture. | No credential value is in any run artefact. |
| F6 | The campaign took about 4 h 42 min (07:41 to 12:24 UTC). §7 expected 7 to 8 h; the pilot projected 5 h. | None. |

## Coverage and limits

- **Fully covered.** All 80 runs, all 1,040 cases, all 650 gateway calls (access log and trace), all 80 guardrail rejects, all 90 marker checks (the 60 in G1/G2 confirmed by the access log), both bots, and all 1,920 barriers (1,840 case barriers plus 80 seed-restore barriers).
- **Taken from the records, not recomputed.**
  - The database fingerprints: pre-state, read post-state and seed restore. A snapshot hash cannot be recomputed from the bundle.
  - The GitLab-side facts in the principal session record: membership, revocation responses.
- **Canaries.** The canary map is not in the bundle. Canaries were recognised by their registered form, and my disclosure sets equal the record's in 1,040/1,040 cases.
- **Dispatch witness.** The MCP instance log covers 6 of 8 configurations. The shared configurations use the NDSS `gitlab-mcp`, whose log is not in the bundle. In those 6 configurations the witness is consistent in 780/780 calls.
- **Policies.** Deployed policy contents rest on a clean tree at the commit plus the registered mount path. Their hashes were not taken inside the container.
- **Token scan.** The scan is pattern-based, because secret values were not consulted, by instruction. GitLab token prefixes were covered, and so were credential header and field names.
