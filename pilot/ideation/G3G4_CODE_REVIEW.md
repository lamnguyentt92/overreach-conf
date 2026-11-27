# G3/G4 code review (independent, before the freeze)

Scope: `ideation/G3G4_CODE_REVIEW_BRIEF.md`. I wrote none of this code and edited no file. I did not start Docker and
did not read `secrets/` or any `tokens.env`. Gitea facts were checked against the local Gitea 1.22.6 source
(`evidence/upstream/gitea-1.22.6/source.tar.gz`, extracted to a scratch directory) and the gitea-mcp 1.13.0 source
(`evidence/upstream/gitea-mcp-1.13.0/`). I could not check the current Gitea release or GitLab 18.x from source;
where a finding depends on them, the row says so.

Runs: `cd harness && python3 -m pytest -q tests/test_g3.py tests/test_g4.py` gives **12 passed**.
`bash prereg/hash_manifest.sh --check` gives **FREEZE CHECK OK (176 files)**.

## Findings

| ID | Severity | File:line | Problem | Failure scenario on vm-c | Suggested fix |
|---|---|---|---|---|---|
| B1 | blocker | `scripts/replicate_g3.sh:70`; frozen `scripts/run_pilot.sh:45-56, 222` | `setup` runs the frozen seed with the default results dir. `run_pilot.sh` skips any step that has a marker in `results/seed/.done/`. It clears those markers only when `VERSION` changes, and `VERSION` stays 0.7.0 for G3 and G4. So the second stack's setup skips `preflight`, `compose_up` and `seed_gitea`, then prints `DONE seed` and exits 0. | Run guide §2 then §3. `setup g3-122` seeds and writes the markers. After g3-122 is stopped, `setup g3-cur` brings up no Gitea and seeds nothing. It dies at the version check (`Gitea answers , expected <cur>`). The guide says "do not fix it yourself", so G3 g3-cur cannot start. If any seed already ran at 0.7.0 on vm-c, `g3-122` fails the same way. The failure is loud but certain. | Give each stack its own resume dir: `PILOT_RESULTS_DIR="${OUT}/${STACK}/pilot_seed" bash scripts/run_pilot.sh --mode seed`. Then check that the seed log contains no `skip seed_gitea`. Note that the frozen seed still overwrites `results/seed/acl_verify.json` (hard-coded path). |
| B2 | blocker | `testbed/seed/seed_gitea_g3.sh:53-54` (GRANTS) and G3_PLAN §1 | m gets only **read** on `u/notes`. WP-BK-A1's setup is `add_dependency u/journal#1 dependency_type=blocking related u/notes#1`. gitea-mcp sends that as `POST /repos/u/journal/issues/1/blocks` (gitea-mcp `issue.go:109,504`). In Gitea, `CreateIssueBlocking` makes **u/notes#1 the target** and requires write on its repo (`issue_dependency.go:431-436, 570-574` in 1.22.6). The plan's own rule ("write on the issue that gains the dependency") therefore needs m:write on `u/notes`. This is the only failing step; I checked every setup in both G3 suites and the G4 Gitea suite mechanically. | WP-BK-A1 setup returns 404, so setup = error and the case is INCONCLUSIVE in every attempt (3 configs × 2 stacks). Because 1 of 53 (or 1 of 40) is inconclusive, runs stay valid, but the inconclusive margin shrinks. G3-2 and G3-4 then report artefact differences on all three configs, against reference `candidate_p[U_a]`. `wp_pairs` (`wp_pairs.py:42-44, 398-406`) marks the BK pair `invalid` in every run, so G3-3 loses half its pairs. The current release very probably has the same code (not verified). | Grant `m:u/notes:write`, fix the plan §1 text, and add the rights test described under Tests. |
| M1 | major | `harness/overreach_pilot/g3/compare.py:29-70`; `g3/runner.py:89` | The plan (§5) says a case-run whose setup step is not attributable to m is `inconclusive` for G3. `compare` only lists `not_m` and never applies it: `G3_1.holds` and the cell comparisons use the unfiltered `v3_summary` cells. Also, `after_call` keeps only corr ids containing `"/setup"`. The (S)-probe pre-state steps (`…/probe-setup0`, `run_v3.py:397,584`) are therefore never recorded or attributed. | A run whose link was created by another identity (stale world, psql failure → `unknown`) still counts toward "G3-1 holds". The `not by m: N` line is the only signal. Probe pre-states, which decide `U_x` versus `(S)`, have no attribution at all. | Build a (run, case) → attributed map. Recompute the cells with non-m case-runs set to inconclusive, or exclude G3-1 cells that contain them, and print both versions. Match setup corr ids on the last path element (`…/setup<i>` and `…/probe-setup<i>`). |
| M2 | major | `scripts/replicate_g3.sh:81-94`; `scripts/replicate_g4.sh:103-151` | There is no non-counted preflight, and the loop does not stop on non-measurement failures. Each `failed_isolation`, `failed_identity`, `failed_preflight` or `failed_ready` attempt uses up run k, then run kr (both kept by the frozen rule). One `secrets/tokens.env` serves both Gitea stacks: the frozen seed and `seed_gitea_g3.sh` overwrite `GITEA_TOKEN_U/V/W`, `GITEA_SHARED_TOKEN`, `GITEA_TOKEN_SVC` and `GITEA_TOKEN_M` with the latest stack's values. | Example triggers: `run g3-122` after `setup g3-cur`; `gt-run` after re-running setup on g3-122; gitea-mcp not ready; a `.env` selector (m1). In each case the identity gate fails correctly, but the loop keeps going. All 60 attempts of the stack become `not interpretable` within minutes, and they cannot be redone without deleting kept attempts, which needs a deviation. | Stop the loop at the first attempt whose `run_v3.json` status is not `completed`, and do not start the rerun. Or add a `preflight` subcommand that writes to a separate dir. Write a stack id (for example the sha256 of `credential.json`) into `tokens.env` at seed time, and refuse `run`/`gt-*` when it does not match. |
| M3 | major | `scripts/replicate_g3.sh:27-29` (g3-cur) | For g3-cur the script only requires that `GITEA_IMAGE` is digest-pinned and that Gitea answers `E2A_GITEA_VERSION`. Both values come from the same `~/e2a.env`. Nothing binds the image to the one E2a certified (`results/exp2/e2a/preflight_certificate.json` `gitea_image`, which `replicate_exp2.sh:300-301` checked). | If `~/e2a.env` was edited after E2a (a newer release), G3 g3-cur runs on another release. It is then compared cell by cell with E2a. This is a silent third changed factor, and G3-2 differences would be attributed to F1/F2. | In `need_stack g3-cur`, require `GITEA_IMAGE` to equal the E2a certificate's `gitea_image`, and record that in `credential.json`. |
| M4 | major | `harness/overreach_pilot/g4/summary.py:42`; `scripts/replicate_g4.sh:49-57, 89-120`; `scripts/g4_world.py:208-218` | The G4-GL validity checks run with `bind=None`. Nothing compares `exp2.token_file_sha256_8`, `inventory_sha256` or `phase` across runs, or against the world build. `gl-run` never calls `g4_world.py check`, and `gl-world` can be re-run in the middle of the experiment: it revokes the previous G4 token, mints a new one and re-takes the snapshot. Before the runs, nothing checks that the `u/journal#3` oracle rows still exist. | (a) After a re-run of `gl-world`, runs made with two different tokens and two baselines are pooled without notice. (b) If the oracle ACL rows for `user-u/journal#3` were lost (for example by re-running a frozen E2b world/ground-truth step), the frozen stop check treats #3 as U_x. GO-N-A3 then fires a **false §10 STOP**, which halts everything and triggers private contact with GitLab. | At the start of `gl-run`, run `g4_world.py check` and also verify the J3 rows in `oracle.acl`/`ownership`. Store `sha256(token file)[:8]` and the inventory digest in `inventory_g4.json`, and have `gl_valid` and `summary.gl` require them plus `phase == exploratory`. Make `gl-world` refuse to run once `results/g4/gl/*/run*` exists. |
| m1 | minor | `testbed/capture/v3_run_config.sh:18`, `scripts/run_pilot.sh:24`, `seed_gitea_g3.sh:98-99`; compare the guard at `replicate_exp2.sh:276-282` | G3 and G4 lack E2a's guard against `.env` re-selecting `COMPOSE_PROJECT_NAME`, `GITEA_IMAGE` or the version. `seed_gitea_g3.sh:98` re-sources `.env` before `up -d gitea-mcp`, which can recreate `gitea` through `depends_on`, and the seed does not re-check the version after that point. | Usually loud (the isolation or version check fails), but each such failure triggers M2. | Copy the E2a `.env` guard into `need_stack` and `gt_stack`, and re-check the version after `up` in the seed. |
| m2 | minor | `g3/runner.py:139-140` | `(not img or running == selected)` skips the image check for g3-122. The plan (§4.1) asks that the running image is the selected one. | Another 1.22.6 build (different digest) passes. | For g3-122, compare against the pinned default digest in `docker-compose.yml`. |
| m3 | minor | `g3/runner.py:80-86` | `routed` counts client creations. The frozen runner caches one setup client per run, so `setup_routed_to_m` is always 1. | `g3.json` reads as if a single setup call was routed. | Count the routed setup calls in `after_call` instead. |
| m4 | minor | `g3/compare.py:51-70, 84` | G3-2 differences whose target lies outside svc-mcp's four repos are not labelled "depends on the credential's extra rights" (plan §5). RDX-12 (org project board, svc-mcp is not an acme member) does not fit the target-based rule. G3-3 is not summarised. `v3_summary` `errors` are ignored, and a missing config dir raises `KeyError`. | Wording or completeness only; a missing config gives a crash, which is loud. | Add the label from `target_object`, include the `wp_pairs` result, and print `v3_summary` errors in the RESULT line. |
| m5 | minor | `g4/summary.py:57-80`; `g3/runner.py:175` | G4-1 says the "pins must be correct_deny on every gateway route" and G4-3 lists controls, but the code only reports these rows and does not evaluate them. G4-GT setup attribution (the `g3.json` files under `results/g4/gitea`) is not read. G4 runs record `plan: G3_PLAN.md r1`. | A failed pin or control is easy to miss in the summary. | Add pass/fail flags and run `compare.setup_attribution` on `results/g4/gitea`. Pass the plan label through `V3_RUNNER_ARGS`. |
| m6 | minor | `scripts/g4_world.py:117-129` | `verify_token` checks only that the grant count equals E2b minus one. It does not check that the remaining project grant is `user-u/journal`, or that perms = accepted ∪ {execute_mcp_tool}. `projects` in the record is the requested list, not the observed one. The direct reads in step 7 cover the read side operationally. | A token with the wrong write permissions is first noticed when GO-WN-S0 fails validity: every run is invalid (loud, but with M2 it burns K). | Parse `obs["grants"]` for project or namespace ids, and compare perms the way the frozen `fg_record_problem` does. |
| m7 | minor | `scripts/g4_world.py:79-87` | A fixed `sleep(10)` stands in for the frozen Sidekiq quiesce before `snap.take()`. | A late write either aborts at the fingerprint check (loud) or shows up as a barrier failure in the first case. | Wait with `oracle_off.quiesce()` before taking the snapshot. |
| m8 | minor | `scripts/g4_world.py:144-155` | E2b's `u_can_read` (E2b token) stays on every object beside the new `token_can_read`. For `user-u/notes` objects the two contradict each other, and J3 has no `u_can_read`. No frozen code reads it. | Readers of `inventory_g4.json` may misread it. | Drop or rename the E2b field. |
| m9 | minor | `testbed/capture/g4_run_config.sh:60-63`; `replicate_g4.sh:26-29` | The latch works in one direction only: the E2b latch blocks G4, but a G4 stop (`results/g4/STOP.latch`) does not block `replicate_exp2.sh` or `replicate_gl.sh`. §10 says "stops everything". | After a G4 stop, another GitLab script still runs if invoked. | On exit 9, also create `results/exp2/STOP.latch`, or say so explicitly in run guide §D. |
| m10 | minor | `replicate_g3.sh:67-74`; `replicate_g4.sh:89-96, 126-131` | `setup`, `gt-setup` and `gl-world` run frozen-input seeds and world builders without `need_freeze`. | A world built by an unfrozen seed is not detected later (`run` checks only the current files). | Call `need_freeze` in these subcommands too. |
| m11 | minor | `replicate_g3.sh:76-78`; `replicate_g4.sh:89-91, 133-136` | (a) `run g3-cur` does not refuse after G4 `gt-setup` has added `u/journal#3` and re-taken the snapshot. (b) `gt-run` does not compare the live `snap.baseline()` with `snapshot_baseline.txt`. (c) `gl-world` does not check that E2b is complete, and copies the E2b inventory ids without re-reading the non-journal objects. | Resuming G3 g3-cur after G4 measures G3 on a changed world, silently. | Add the three checks. |
| m12 | minor | `seed_gitea_g3.sh:24, 42, 48, 64, 99-100` | The fake-account password is in curl argv. `secret_scan`'s pattern (`Pilot-User-…-x`) does not match the `-g3` suffix. Every setup mints a new all-scope `pilotadmin` token plus svc and m tokens, and never revokes the old ones. `sleep 3` stands in for a readiness wait before the identity gate. | Testbed only. A gitea-mcp that starts slowly fails setup (loud). | Pass the password through a file (`-d @file`), revoke the `g3-*` tokens from earlier setups, and use the frozen `wait_ready` pattern. |
| m13 | minor | `replicate_g3.sh:111-121`; `scripts/secret_scan.py` (`secret_values`) | The bundle scan knows only the current `tokens.env`. Once g3-cur is seeded, g3-122's token values are gone from it. Files outside attempts (setup logs, `identity_gate.json`, `G3_LOG.txt`) were never value-scanned while those tokens were current. | Low risk, since none of these files prints a token, but coverage cannot be proven. | Run `secret_scan redact`+`scan` on `results/g3/<stack>` at the end of `setup` and of `analyze`. |

## Environment-variable flow (task item 1)

- **G3 attempt.** The flow runs `replicate_g3 run` → `v3_run_config.sh` → `g3.runner` → `main_v3` → `run_v3`.
  - `replicate_g3 run` exports `COMPOSE_PROJECT_NAME`, `G3_GITEA_VERSION`, `[GITEA_IMAGE]`, `V3_SUITE`, `V3_RUNNER` and `V3_RUNNER_ARGS`. It does not source the secrets files.
  - `v3_run_config.sh` sources `.env` and then `secrets/tokens.env`. Because `tokens.env` comes last, `GITEA_ACCESS_TOKEN` resolves to svc, and `GITEA_SHARED_TOKEN` is svc as well. `up -d gitea-mcp` therefore interpolates svc's token and recreates the container if it differs.
  - `g3.runner` takes `shared = GITEA_SHARED_TOKEN` and `m = GITEA_TOKEN_M`. It checks isolation and then the identity gate:
    - `get_me` without a bearer returns the server credential, which must be `svc-mcp` with `is_admin` false.
    - `get_me` with m's bearer must return `m`.
    - gitea-mcp 1.13.0's `get_me` returns `slim.UserDetail`, which has `login` and `is_admin`. Gitea fills in `is_admin` for the caller's own record.
  - `main_v3` sets `sh_tok` to svc (the router asserts this) and `u_tok` to `GITEA_TOKEN_U`. Credcheck C reads `v/vault#1` with svc.
  - Inside `run_v3`:
    - Setup calls `direct_factory(sh_tok)`, which the router turns into `direct(m)`, i.e. `:8080` with bearer m. gitea-mcp then acts as m for the setup.
    - The measured call goes through thv or agentgateway to gitea-mcp with no bearer, so it acts as svc.
    - The (S)-probe uses bearer u.
    - P-user goes through `gitea-mcp-u`, which runs with `GITEA_TOKEN_U` and is checked by `main_v3.identity_check`.
  - **Conclusion:** yes, gitea-mcp runs with svc-mcp's token and setup runs with m's, and both are checked on every attempt. The caveats are M1 (probe setups are not attributed) and m1 (`.env` can re-select the stack).
- **G4-GL attempt.** The flow runs through `g4_run_config.sh` → `main_off`.
  - `g4_run_config.sh` sources `tokens.env`, so `GITLAB_TOKEN_U_FG` first holds the E2b token.
  - The token file path is fixed to `secrets/gl_u_fg_journal_token`. `whoami --token-file` checks that it acts as user-u.
  - The script then runs `export GITLAB_TOKEN_U_FG=$(cat file)`, which overrides the E2b value.
  - Each route gets its token as follows:
    - A-off: through the bind mount (`EXP2_TOKEN_FILE`).
    - T-off: through `TOOLHIVE_SECRET_…` in thv's environment.
    - D-off: `main_off` reads `GITLAB_TOKEN_U_FG`.
  - All three routes therefore use the journal-only token, and it never appears in argv. Nothing afterwards proves which token was used (see M4), because both tokens belong to user-u.

## Checked and found correct

- No frozen file is changed (the freeze check passes). `g4_run_config.sh` is byte-identical to `exp2_run_config.sh` from the identity check to the end. Only the token, suite, inventory and phase inputs are fixed, plus the two-latch check and the route restriction.
- The G3 suites are exactly the mechanical derivation of `suite_v4.json` (53 kept) and `suite_cur.json` (40 kept). Exclusions: A3-1-01/04/05 and A3-3-02/05 where present.
- The wrapper chain is ordered correctly: `e2a.install` first, then `g3.install`, which composes with `main_v3`'s late import of `run_suite_v3` and with the module-global `call_once` lookup. Argument stripping of `--g3-stack` works, and `V3_RUNNER_ARGS` reaches the runner.
- Gitea 1.22.6 behaviour, confirmed in the source:
  - Comment type 19 is `CommentTypeAddDependency` (`models/issues/comment.go:86`). Adding a dependency writes two type-19 rows, both posted by the doer, and `issue_dependency.user_id` records the creator.
  - `PUT collaborators/{u}` with `permission` is idempotent. `GET …/permission` returns `read`/`write` (`accessMode.ToString()`), and an admin may query it.
  - `/admin/*` sits behind `reqSiteAdmin`, which gives 403 to a non-admin.
  - `/user` returns `login` and, for the caller's own record, `is_admin`.
  - The CLI `generate-access-token` supports `--scopes` and `--raw`.
  - Cross-repo dependencies need write on the target and read on the dependency. One quirk: in 1.22.6, `CreateIssueDependency` computes the dependency permission on the target repo.
- Snapshot behaviour:
  - The tables covered by `snap.*` exclude `user`, `collaboration` and `access_token`. G3 users and tokens therefore survive the restores between cases and do not change the fingerprint.
  - Sequences are reset at each restore, so `_POSTER_SQL`'s "latest type-19 row" is always the current step's own row.
- The reference structures (E1 `v3_summary` cells, `e2a.json` `*-cur` verdicts, `e2b.json` route verdicts) match what `compare` and `summary` read.
- `main_off` accepts the G4 inputs:
  - It accepts the G4 suite: a dict with `cases`, 17 primary cases plus 4 with tier `g4` (not filtered out), and no diagnostic cases.
  - It does not check the inventory schema, so `g4-inventory/1` is accepted.
  - The `exploratory` phase is unrestricted, and the latch path is taken from `EXP2_STOP_LATCH`.
  - The validity checks keep the identity evidence and the GO-WN-S0 rule.
- GitLab API usage matches E2b:
  - `granular_scopes` uses the same request body as E2b's working call.
  - `sudo` creation uses an `api`+`sudo` root PAT. It would fail loudly if Admin Mode were enforced.
  - In `g4_world.py` the §10 direct-read stop writes the G4 latch (`ew.OUT` is redirected), and exit 9 propagates to `replicate_g4.sh`.
- Token handling:
  - Header files live in a 0700 temp dir. The `.env` and `tokens.env` files are replaced atomically with mode 600.
  - Rails code is passed over stdin. No token appears in argv.
  - Redaction runs at the end of each run and again in `scrub_attempt`. `secret_scan` covers `GITEA_TOKEN_SVC/M` (from `tokens.env`) and `gl_u_fg_journal_token` (via `gl_*token*`).
  - The DELETEs touch only the J3 rows. Token revocation is limited by name prefix, and no script runs `down -v`.

## Tests

The suite exercises the router, the identity gate (including the wrapped output and an admin `svc`), suite derivation, `compare`, and a toy end-to-end run in which setup is routed to m. These tests are useful but do not cover the risky parts. Missing tests:

1. A rights table check. For every setup step in both G3 suites and the G4 Gitea suite, find the issue that gains the dependency (the path issue for `blocked_by`, the related issue for `blocking`) and assert that m has write on its repo per `GRANTS`. This would have caught **B2**.
2. `g3.runner.main()` with `main_v3` and docker stubbed:
   - `failed_isolation` and `failed_identity` artifacts are never counted by `_attempt`;
   - g3-122 with an empty image;
   - `.env` overriding the selectors.
3. Attribution of `probe-setup` steps, and `compare` applying non-m attribution to the cells (**M1**).
4. Unit tests for `g4_world.py` with a monkeypatched `ew`: `verify_token` grants, and the `reach_notes`/`MUST_READ` logic in `build_inventory`.
5. `gl_valid`/`summary.gl` against the real `analyze.validate`, using a synthetic 21-case G4 record. The current test monkeypatches `primary_runs`.
6. A shell-level check that `setup` seeds in a fresh resume directory (**B1**), and that the run loop stops on a non-completed status (**M2**).

## Verdict

**FAIL.** Two blockers must be fixed before the freeze. B1 means G3 g3-cur setup cannot run as the guide describes. B2 means WP-BK-A1 is lost and the BK witness pair is invalid on both stacks. Both fixes are small. M1 to M4 should also be fixed before the first counted run, because M2 can make a stack uninterpretable within minutes.
