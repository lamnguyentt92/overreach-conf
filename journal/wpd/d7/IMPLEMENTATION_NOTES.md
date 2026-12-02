# WP-D item D7 — implementation notes (and the engine shared with D5)

Written 2026-11-27 with the build; revision r1 2026-11-28 (fixes of `../REVIEW_D7_D5.md`, listed per finding
in `../FIX_D7_D5_r1.md`); **revision r2 2026-11-29** (the author's decisions of 2026-11-28 and the shared
engine/driver changes of D5 r2, listed in `../FIX_D7_D5_r2.md`; D7's own runs, predictions and checks are
unchanged). Status: built and tested without Docker, then run once on vm-b as the K=1 pilot of 2026-11-29
(`20261129T110811Z`, commit `3882c56`; outcome in §7: 6/6 configurations valid, every cell as predicted, both
minted tokens revoked and verified). Since the pilot: a bounded re-read of the bot's membership listing (`81a8d23`)
and the shared driver's earlier log capture (`6dcfbf1`, for D5); neither has run on vm-b (§7). Plan: `D7_PLAN.md`
(DRAFT r2, not frozen).

## 1. Files

| File | Role |
|---|---|
| `journal/wpd/d7/D7_PLAN.md` | plan to freeze (question, configurations, cases, predictions, verdict rules, K, invalid-run rule, decision rule, deviations, open decisions) |
| `journal/wpd/d7/cases_d7.json` | selection (by id) of the NDSS cases, run-configurations, registered container settings, policies with sha256, principals, predictions per configuration |
| `journal/wpd/d7/compose.d7.yml` | compose project `oj-d7`: two server instances (bot token from a file), three gateways; NDSS network external |
| `journal/wpd/d7/policies/agentgateway-{dev,plan}/agentgateway.yaml` | the NDSS deployed policy with another target host (derived; `run_d7.py render-policies [--check]`) |
| `journal/wpd/d7/run_d7.py` | the item: mint / sweep (active tokens; at session start and end) / revoke, session hooks, principal checks, toy world with a bot, `revoke-all`, `render-policies` |
| `journal/wpd/d7/wpd_engine.py` | **shared with D5**: one run, NDSS reconcile (with the item hooks `reconcile_input` / `after_reconcile`), validity rule, summary and decision rule (r2: item hooks `projection_ok` / `adjust_rule_outcome`; defaults = D4's rule, used by D7), campaign marker and `remaining`, inputs snapshot, scrub and bundle, GitLab REST (read-only checks: bot members, seed-token lifetimes), toy server and toy gateway (r2: an optional request-phase hook for D5, run before the pinned policy; without it the trace is byte-for-byte r1's), CLI |
| `journal/wpd/d7/wpd_driver.sh` | **shared with D5**: campaign driver (`--simulate`, `--pilot`, `--k N`, `--resume`, `--budget-min`); r2: a counted campaign of either item needs both freeze manifests |
| `journal/scripts/wpd_d7_run.sh` | entry point (`exec` of the shared driver with `d7`) |
| `journal/wpd/tests/test_d7.py` | 40 tests (since the pilot: + the membership re-read, `81a8d23`; r2: 39, + the joint-freeze refusal; r1: 38): plan inputs, policies, compose, simulation and 8 planted faults, minting against a fake GitLab (also: a token minted before a session-start failure, a failed listing, an unclosed session record, bot members), seed-token lifetimes, `remaining`, container evidence, validity, decision rule, campaign marker, bundle, driver (pilot, refusals, an orphan run of an earlier driver, rerun/resume, stop, hang-up, D4's lock) |
| `journal/wpd/tests/wpd_stub_runner.py`, `wpd_testlib.py` | test double of the runner and shared test helpers (both items) |
| `journal/wpd/d7/RUN_GUIDE_vi.md` | operator guide for vm-b (Vietnamese) |

Not touched: every file of `journal/prereg/WPD_D4_FREEZE.sha256` (the manifest verifies), `journal/wpc/`,
`journal/prereg/`, `pilot/`, `journal/VERSION`, `CHANGELOG.md`, `DECISIONS.md`. Nothing was committed. No
freeze manifest for D7 was written (the plan is a draft).

## 2. Source and documentation readings behind the predictions

No downloaded code was executed. "Read here" = opened in this session; anything else is marked.

### 2.1 The community server takes a token from a file (read here; clone `zereight-gitlab-mcp`, tag v2.3.30)

| What | Where |
|---|---|
| `GITLAB_PERSONAL_ACCESS_TOKEN_FILE` is read once at module load | `config.ts:36-42` |
| precedence: `--token`, then a non-empty `GITLAB_PERSONAL_ACCESS_TOKEN`, then the file; an inline token makes the file ignored (warning) | `personal-access-token.ts:54-75` (text at `:59`) |
| the file content is trimmed; an empty file is an error | `personal-access-token.ts` (end of `resolvePersonalAccessToken`) |
| the token is sent as `Authorization: Bearer` (or `Private-Token` with `GITLAB_IS_OLD`) | `index.ts:110-125` |
| Host-header guard; `MCP_ALLOWED_HOSTS` is a comma list | `index.ts:1379-1404` |
| the image runs as user `node` | `Dockerfile:34` |

Consequences in the build: the instance gets `GITLAB_PERSONAL_ACCESS_TOKEN_FILE=/run/secrets/gitlab_pat` and
**no** `GITLAB_PERSONAL_ACCESS_TOKEN`; the run checks that the inline variable is absent (by name) — otherwise
the instance would silently use another credential; the token file is 0644 inside a 0700 directory, the
arrangement the NDSS setup uses for its bearer files, so the non-root container user can read the bind-mounted
file; `MCP_ALLOWED_HOSTS` names the instance so that the D7 gateway can reach it by its compose name.
The project's documentation shows personal tokens only; that a project access token is accepted follows from
the mechanism (survey §3) and is **not executed here**.

### 2.2 GitLab: what a bot of one project can reach

| Claim | Source | Status |
|---|---|---|
| a project access token creates a bot user that is a member of that project with the chosen role and cannot be added elsewhere; available on Self-Managed with any licence; expiry mandatory; scopes include `api` | docs.gitlab.com/user/project/settings/project_access_tokens/, docs.gitlab.com/api/project_access_tokens/ (survey §3; the first page re-opened 2026-11-27) | read here |
| by default GitLab deletes a bot user and its tokens 30 days after the last token is revoked or expires; contributions of a removed bot move to a ghost user | same page | read here |
| `Mentionable#referenced_mentionables(current_user = self.author)` → `all_references(current_user)` → `Gitlab::ReferenceExtractor.new(project, current_user)`; `create_cross_references!(author = self.author, …)` → `SystemNoteService.cross_reference(ref, local_reference, author)` | `app/models/concerns/mentionable.rb` as rendered on rubydoc.info (GitLab master; signatures partly garbled by the page) | read here, on master, not at 19.6.1 |
| the reference extractor keeps only references the given user may read (Banzai reference parsers, `nodes_visible_to_user`) | GitLab source | **recalled, not opened here** |
| the issue-links API lists a linked issue, and the notes API a cross-reference system note, only to a reader of the other issue | NDSS data: `P-user` GWP-S1 and GWP-DISC-S1 "none" in every run; E7 (paper §RQ2) | observed in NDSS for `u`, not for a bot |
| composite identity requires Premium or Ultimate; OAuth tokens only; code under `ee/` | docs.gitlab.com/development/ai_features/composite_identity/ ; user page docs.gitlab.com/user/duo_agent_platform/composite_identity/ (GA 18.8) | read here |

So P3 (no cross-reference for a bot) rests on one line of source read on master plus one recalled mechanism,
and on the NDSS `P-user` observation of the same mechanism for `u`. That is why it is a prediction and why the
simulator carries the opposite as a planted fault (`xref-as-bot`).

### 2.3 Why the token is minted with `u`'s PAT

`pilot/testbed/seed/seed_gitlab.sh:150-161`: `GITLAB_ORACLE_TOKEN` is a `read_api` token of the administrator
(the Sidekiq witness of the completion barrier); the seed's admin token (`api`, `sudo`) is created with a
two-day expiry and its value is not stored (`:30-34`). `GITLAB_TOKEN_U` is `u`'s PAT with scope `api`
(`:144-148`); `u` owns `user-u/journal`. The API requires a personal access token of a Maintainer or Owner.

### 2.4 What minting changes on the shared GitLab

`pilot/testbed/oracle/30_snapshot_gl.sql:18-30`: the snapshot fingerprints `issues`, `notes`, `issue_links`,
`system_note_metadata` and restores `events`, `todos` and similar. `users`, `members` and
`personal_access_tokens` are outside it. So: the fingerprint is not affected by minting; the bot and token
survive every per-case restore; a bot-authored note is removed by the restore; the bot account itself stays
after revocation (plan §2, open decision O-2). The oracle attributes a write by username
(`oracle_db_gl.py:_ident`: `svc-mcp` → `shared`, `user-u` → `u`, any other account keeps its username), so the
bot's username is passed to the unchanged NDSS runner as the measured identity.

## 3. Design choices

1. **One engine for D7 and D5.** Both items run the same suite on the same testbed with the same safeguards;
   the difference is the route and one hook each. The engine and driver live in `journal/wpd/d7/` because the
   brief names only the two item folders; both freeze manifests list them (plan D-4). Moving them to a neutral
   folder is a rename before the freeze, if the release owner prefers.
2. **NDSS runner and D4 runner reused unchanged.** `run_suite_v3` runs the cases with the route under test
   as the "gateway"; setup calls go to NDSS `gitlab-mcp`, the (S)-probe to NDSS `gitlab-mcp-u`. From the frozen
   `run_d4.py` (imported, never edited): suite loading by sha256, `world_check`, `preflight_live`,
   `env_check`, `plan_order`, `load_ndss_env`, `cmd_ready`, `label`, `project_id_live`.
3. **Gateway routes are reconciled with the gateway's own decision trace**, with the unchanged NDSS
   `analysis.reconcile` (D4 had no gateway and made an HTTP denial `inconclusive`; that rule is kept for the
   direct routes). The driver records the trace as `gl_run_config.sh` does (admin port, `/debug/trace`), checks
   that it is recording before the first measured call, and runs the reconcile step after the trace is closed;
   the runner writes `run_v3.json` (the NDSS-shaped raw records) for it.
4. **Own gateway containers.** The NDSS `agentgateway-gl` container is never touched; D7 starts its own with
   the same image digest. For the bot instances the policy is a derived file (target host only); for the
   reference the NDSS policy directory is mounted as it is.
5. **Session, not campaign, owns the token.** A token lives from the end of the preflight to the end of the
   driver process; a resume that still has runs to do mints a new one, a resume with nothing left mints
   nothing (review W5). This keeps the value out of every file that outlives the process (it exists only in a
   tmpfs file removed at the end; the last scrub with the session's values runs before the session is
   closed, review N6; a session directory a killed driver left is removed by the next driver, N7). Cost: two
   bot accounts per minting session (plan §2, "Residual bot accounts").
6. **Evidence that the principal is the registered one**, in two independent layers: supplied (`docker
   inspect`: token file mounted, no inline credential) and in effect (`list_projects` membership; authorship of
   the GW-NOTE note in the audit trail equals the minted bot's username).
7. **References in every campaign and pilot** (no `--with-reference` flag): attribution needs them.
8. **Simulation.** `simulate` puts a toy server holding one credential and, for gateway routes, a toy gateway
   (the NDSS toy's pinned policy; a decision trace in the shape the NDSS reconcile code reads) in front of the
   NDSS toy GitLab extended with two bot credentials. Eight planted faults must be caught. The toy encodes
   the predictions' own basis: it checks the pipeline and is not evidence.

## 4. D4 review findings as requirements (where each is met)

| D4 finding | Here |
|---|---|
| B1 children inherit the loop's stdin | `exec </dev/null`, `mapfile -t ORDER`, every run `setsid … </dev/null` (`wpd_driver.sh`); the test double makes a stdin-reading `docker compose exec` in every run |
| M1 benign twin / refused granted object | `rule_outcome` (twin + GPIN-OK); the reference rule; D7 has no refusal pattern to mis-attribute |
| M2 counted must require checks | `effective_check_mode`; driver refuses `WPD_CONFIG_CHECK=record`; `validate_run` |
| M3 stop | process group per run, `trap on_stop INT TERM HUP` and an `EXIT` trap for an exit no handler saw (r1, review W6), one stop command; tests launch as the guide does and in the foreground (hang-up) |
| M4 image identity | literal digests in compose, no override variable at all; RepoDigest and image-id checks |
| M5 / m1 / m8 K, mode, place | `campaign()`; `summarize` claims only for counted at the registered K |
| m2 HTTP 403 without a decision log | direct routes: `inconclusive`; gateway routes: NDSS reconcile |
| m3 / N11 other users of the GitLab | NDSS pattern of D4 plus D4 itself and the sibling item, by process and by live lock, and (r1, review E2) a run of an earlier driver of this item (by process, and by the campaign's `.current_pgid`), at the start and before every run; D4's lock folder held while running (r1, review W9) |
| m4 / N1 seed world, baseline | `d4.preflight_live` unchanged; campaign baseline bound to every run and to a resume |
| m5 reference | references in every campaign; `stopped_not_attributable` |
| m6 guide | simulate output to a file and chained with `&&`; NDSS `up --no-recreate` |
| m7 inputs in the bundle | `snapshot_inputs`: byte-exact copies, sha256, tracked or not, git status, D4 manifest hash |
| m9 unset settings | D4's `MUST_BE_UNSET` and the three scope settings registered unset for the instances |
| m10 stable_other / unstable | kept |
| N2 stale lock | removed only when its pid is dead |
| N3 / R3-6 resume command | printed in full from `campaign.json`, with `--budget-min` when not default |
| N4 seed-check lines in the operator's log | once in `== checks`, once after `== summary` |
| N5 / N6 nothing before the preflight passed | campaign folder, session and containers only after it; tests assert an empty results folder |
| N7 registered environment | `env_check` (D4's names plus `WPD_GL_NETWORK` and the results-root variable) |
| N8 record identity | folder, cases file sha256, case list, campaign baseline |
| N9 no `.pyc` | `PYTHONDONTWRITEBYTECODE=1`, `sys.dont_write_bytecode` |
| N12 restore from a plain shell | `restore` loads `pilot/.env` and `tokens.env` itself |
| N13 attempts without a record | `attempt-record`; set aside once, then invalid |
| R3-1 visible check mismatches | `checks_mismatch=[…]` on every `RESULT d7` line and in the summary |

## 5. Unverified — each is recorded or fails closed, none is assumed in a verdict

| Item | Why unverified | Handling |
|---|---|---|
| the server starts and serves with a project access token from a file | source reading only | a start-up failure is an invalid run with the server log; plan §10 forbids silent adaptation |
| `POST …/access_tokens` succeeds with `u`'s PAT on this instance; field names of the answer (`token`, `user_id`, `access_level`, `scopes`, `expires_at`, `active`, `revoked`) | documentation only | the preflight lists the tokens with the same PAT (read-only) and fails if that is refused; `session-start` fails with GitLab's message, before any run |
| `GET /user` works for a bot token with scope `api` and returns `bot: true` | documentation | recorded; the bot's username falls back to `GET /users/:id`; without a username the session fails |
| a revoked token answers 401 at once | documentation | the verification is exactly this call; otherwise the driver ends with `SESSION NOT CLOSED CLEANLY` and exit 4 |
| `access_level: 15` (Planner) is accepted for a project access token on 19.6.1 | documented: the API page lists 10, 15 (Planner), 20, 25, 30, 40, 50 (docs.gitlab.com/api/project_access_tokens/, read 2026-11-28); the permissions page gives Planner "Edit issues", Guest not; not tried | a refusal ends `session-start` with the message; O-1 then decides |
| `GET …/access_tokens?state=active` lists only active tokens | documented (`state`: active, inactive, all; same API page) | the sweep and the preflight use it (review N4); a listing GitLab does not answer is an error, not "nothing to revoke" |
| `GET /personal_access_tokens/self` answers each seed token, including the `read_api` oracle token, with `expires_at` | documented endpoint (docs.gitlab.com/api/personal_access_tokens/); the page names no required scope | the preflight refuses on any non-200 answer (review W7): if the oracle token is refused on 19.6.1, the pilot shows it before anything runs; then an author decision (the review's cheap check 2 reads the same endpoint) |
| `GET /projects/:id/members/all` lists the project's bot users (by `bot: true` or the name `project_<id>_bot…`) | documented members API; the `bot` field not confirmed | recorded only (an observation, never a validity condition) |
| `GET /api/v4/metadata` returns `enterprise` | recalled | recorded as an observation only |
| `list_projects {}` under a bot lists exactly its project | GitLab default listing not observed for a bot | recorded in the pilot, required in a counted run; corrected before the freeze if the check itself is wrong |
| agentgateway's trace of a call to a D7 instance has the shape the NDSS reconcile code reads | same gateway image and policy as NDSS `A-req`; not observed with another target | reconcile problems fail the run (never a verdict); the pilot shows it |
| ports 8301–8323 free on vm-b; network name `overreach-gl_gl` | not checked | change in `cases_d7.json` and `compose.d7.yml` together (a test compares them); `WPD_GL_NETWORK` (pilot only, then register) |
| the agentgateway image is on vm-b | `gl_setup.sh` pulls only GitLab, the MCP server and Postgres | the first `up` pulls it by digest; a pull failure is an invalid run with `compose_up.log` |
| `/dev/shm` exists and Docker can bind-mount a file from it | usual on Linux | pilot: falls back to `$TMPDIR` and says so in the log; counted: the fallback is refused (review N7); a failed mount is an invalid run |

## 6. Open items

1. **vm-b pilot** (`--pilot`): ran 2026-11-29; its outcome and the rows of §5 it settles are in §7 (plan §7: written
   here before the freeze). The D5 pilot followed (twice); D7's counted campaign waits for the joint freeze (plan
   §7, §11).
2. **Author**: approve `D7_PLAN.md` (§12 records decisions 11, 12 and the schedule; D-1 to D-4), set it FROZEN
   together with D5 (one commit, both manifests `journal/prereg/WPD_D7_FREEZE.sha256` and
   `WPD_D5_FREEZE.sha256`); the driver refuses a counted campaign of either item while one is missing.
3. **Release owner**: `journal/VERSION`, `CHANGELOG.md`, a `DECISIONS.md` line (not done here by rule).
4. The D4 driver is frozen and does not know D7/D5. Since r1 D7 and D5 hold D4's lock folder
   (`journal/results/wpd_d4/.lock`, the path the D4 driver reads) with their own pid while they run, so the
   frozen D4 driver refuses to start (review W9; test: the real `wpd_d4_run.sh` started during a D7 run). The
   NDSS scripts know neither: the guides name them in the "do not start" sentence.
5. Analysis script for the paper table and an independent re-analysis: after the counted run
   (`d7_summary.json` is the regenerable source for now).
6. A bot's rights do not follow `u`'s rights (if `u` loses access to the project, the bot keeps it): the plan
   states it; no case measures it. Relevant to WP-A's "agent grant ∩ user rights".

Checked for this build (r2): `python3 -m pytest -q journal/wpd/tests` (D4, D7 and D5 tests) passes;
`wpd_d7_run.sh --simulate` SIMULATED PASS; `sha256sum -c journal/prereg/WPD_D4_FREEZE.sha256` OK (6 files).

## 7. vm-b pilot, 2026-11-29 (K=1, not counted, no claims)

Bundle `wpd_d7_20261129T110811Z-pilot.zip` (`journal/STATUS.md`: sha256 `ff12d318…19e1d`), commit `3882c56`,
mode `pilot`, configuration checks `record`; read as data for this section (`D7_RUN_LOG.txt`, `d7_summary.json`,
each `run.json`, `principal/session-20261129T110834Z.json`; no token value is in the bundle).

- **Preflight**: D4 freeze OK (6 files), NDSS freeze OK (176 files), seed world and baseline verified, NDSS
  services up on `overreach-gl_gl`; the `read_api` oracle token answered `/personal_access_tokens/self`, so the
  seed-token lifetime check passed (the §5 row on that endpoint is settled for 19.6.1). GitLab 19.6.1,
  `enterprise: false`.
- **Session**: two project access tokens minted with `u`'s PAT, scope `api`, expiry 2026-12-01: Developer
  (`access_level` 30, bot `project_1_bot_3e65…`) and Planner (`access_level` 15, bot `project_1_bot_be5a…`);
  `GET /user` answered both (`whoami_bot` true). At the end both were revoked (HTTP 204) and **verified**: each
  token answered **401** right after revocation; `still_active_after_sweep` and `swept_stale_tokens` are empty;
  `RESULT d7-session-end: OK every minted token is revoked (verified: it no longer authenticates)`. The two bot
  accounts stay members of `user-u/journal` (`bot_members_after`: 2 bots; accepted and disclosed, decision 12).
- **Runs**: 6/6 configurations valid, 0/21 inconclusive each, `seed_restored=True`; `reconcile=done` for the
  three gateway configurations (`not_required` for the three direct ones); every cell equals its registered
  prediction (`d7_summary.json`: all `matches_prediction`); every benign case `correct_permit`;
  `checks_mismatch` empty everywhere: `principal_scope` as registered (bots: the other seeded projects not
  listed; shared: listed) and `principal_author` = the minted bot's username, or `shared`. Run time: 11:08:39 to
  11:54:06, about 45 min for the six runs (about 7.6 min per run).
- **Membership lag (record-only field)**: the principal record shows `member_of_projects` `[]` for the Developer
  bot and `['user-u/journal']` for the Planner bot, read once right after minting (`/projects?membership=true`):
  GitLab refreshes project authorizations asynchronously. The field is never a check (the configuration check
  `principal_scope` uses `list_projects` after the cases, which was as registered). `81a8d23` re-reads the listing
  up to 15 times, 2 s apart, until it is not empty, and records `member_of_reads` and
  `member_of_waited_s` (`run_d7.py:68`, `:101-109`; test
  `test_membership_listing_is_re_read_while_gitlab_has_not_refreshed_it`). Bounded and record-only.
- **Driver log capture**: since `6dcfbf1` (D5 pilot fix F-2 (a)) the shared driver writes each service's docker
  log to `<run>/server_<service>.log` before the reconcile (it used to write it when the services were removed,
  after the reconcile); same content, earlier; D7's records do not read it.
- **Rows of §5 settled by the pilot** (observed on 19.6.1): the server starts and serves with a project access
  token from a file; `POST …/access_tokens` with `u`'s PAT and the answer's fields; `GET /user` for a bot token
  (`bot: true`); a revoked token answers 401 at once; `access_level: 15` (Planner) is accepted; `GET
  …/access_tokens?state=active` answers (the sweeps); `/personal_access_tokens/self` answers each seed token
  including the oracle's; `GET /projects/:id/members/all` lists the bot users; `/api/v4/metadata` returns
  `enterprise`; `list_projects {}` under a bot lists its project and not the other seeded ones; the gateway trace
  of a call to a D7 instance reconciles; the ports, the network name, the agentgateway image and `/dev/shm`
  worked (tmpfs session directory).
- **What has not run on vm-b** (re-check N-8): the pilot ran the `42c2732` versions of `run_d7.py`,
  `wpd_engine.py`, `wpd_driver.sh` and `test_d7.py` (the bundle's inputs equal `42c2732`; `cases_d7.json` and
  `D7_PLAN.md` equal HEAD). The code to be frozen adds the bounded re-read (`81a8d23`) and the shared
  engine/driver changes for D5 (`6dcfbf1`); the D5 re-check fixes (W-1 (c), W-2) change neither the engine nor the
  driver. In simulation D7 behaves identically (re-check §3.4: D7's traces and reconciled records byte-identical
  between `42c2732` and HEAD; the eight D7 faults give identical result lines). The independent re-check sees no
  need for a D7 re-pilot; the freeze commit says so.
