# G3/G4 code re-check (independent, before the freeze)

Scope: `ideation/G3G4_CODE_RECHECK_BRIEF.md`. I wrote none of this code and edited no file except this one. I did not
start Docker and did not read `secrets/` or any `tokens.env`. Order kept: I read the earlier review and the current
code first, and only then the triage (`G3G4_CODE_REVIEW_TRIAGE.md`).

Runs (this tree, commit `6e4c9e7`):
- `cd harness && python3 -m pytest -q tests/test_g3.py tests/test_g4.py`: **15 passed** (G3 9, G4 6).
- `bash prereg/hash_manifest.sh --check`: **FREEZE CHECK OK (176 files match prereg/FREEZE.lock)**.
- `bash -n` on the five new shell scripts and `py_compile` on the new Python files: clean.
- Extra check: the G4 binding (`g4.summary.gl_bind` + `attempt`), fed to the frozen `exp2.analyze.binding_ok` with
  a record shaped like the one `main_off` writes (`exp2.phase`, `credential`, `inventory_sha256`,
  `token_file_sha256_8`), is accepted. A wrong attempt label or phase is rejected.

## New findings

| ID | Severity | File:line | Problem | Failure scenario on vm-c | Fix |
|---|---|---|---|---|---|
| N1 | major | `testbed/seed/seed_gitea_g4.sh:22-57`; `scripts/g4_world.py:197-201` (`snapshot()` 79-92) | Both world additions create the new issue and call `snap.take()` on the database **as it is**. They never restore the previous baseline first. The frozen runner restores at the start of each case, not at the end, so the last case of the last attempt stays in the database. `snap.take()` copies the live tables (`30_snapshot.sql`). Unlike the frozen `exp2_world.py world`, `g4_world` runs no clean-baseline guard. | **G4-GT (certain, silent).** The last case of every G3 g3-cur attempt is A3-4-09, a permitted `add_comment` on `u/journal#1`. So the G4-GT baseline always contains that extra comment and the changed `num_comments` of #1. If the last attempt was interrupted, other residue gets in too, for example #1 left closed by A3-2-06. No G4-GT case reads #1's comments, so verdicts are probably unaffected. But the G4 world is then not "the G3 world + #3", as G4_PLAN §2 says. **G4-GL (conditional).** This applies if GitLab is not at the E2b baseline when `gl-world` runs. E3's final restore is skipped on rc 8/9, and anything run on GitLab after E3 also counts. One example of what would be baked in: the last E2b case, GO-WD-A1, sets #1's description to "Triage: see user-u/notes#1 …". GO-W1, GO-H-S0 and GO-TN would then disclose `user-u/notes#1` in every run. `gl-preflight` fails, and the guide forbids a fix. A residue that names a user-v object would fire a §10 stop. | Restore and verify before the addition. Gitea: `SELECT snap.restore()` must equal `snap.baseline()`. GitLab: call the frozen `python3 scripts/exp2_world.py check`, which restores and checks the fingerprint, the titles, that #1 has no relations, and the E2b token. Then take the new snapshot **right after** the issue and its oracle rows are created. In the Gitea seed, move `snap.take` before `acl_verify`. Then a re-run after a later failure does not restore the new issue away: `issue_index` and `internal_ids` are not restored, so a re-created issue would get index 4 and the seed would die. |
| N2 | major | `scripts/replicate_g4.sh:55-59` (used at 239, 245); frozen `exp2/main_off.py:417` | `halt_if_environment` stops only on `failed_*` or a missing record. `main_off` also ends attempts with status **`instrument_unavailable`**, when `snap.exp2_required()` is not ok, and exit 2. The loop treats that attempt as a measurement. It reruns the attempt at once and then goes on to the next route and index. | If the GitLab instrument breaks (triggers, schema, Sidekiq), every A-off/T-off/D-off attempt fails in about a minute. All 30 indices and their reruns are used up unattended, and G4-GL becomes uninterpretable. This is M2's scenario again. `g4_world.py check` does not test `snap.exp2_required()`, so nothing catches the break earlier. | Halt on any status other than `completed` (exit 9 already covers `stopped_u_x`): `case "${s}" in completed) ;; *) die …`. Use the same rule in `replicate_g3.sh:79-82`. Also make `g4_world.py check` require `snap.exp2_required()` to be ok. |
| N3 | minor | `scripts/replicate_g4.sh:37-43`; `ideation/G4_PLAN.md:97-100` | G4 runs use the G3 code (`g3/runner.py`, `g3/capcheck.py`, `g3/compare.setup_attribution`). G4's `need_freeze` checks only `G4_FREEZE.sha256` and the pilot `FREEZE.lock`, and G4_PLAN §8 does not list the g3 files. | Someone commits a change to `g3/runner.py` after G3 and re-runs `gt-preflight` at the new commit. `gt-run` then passes every G4 check on code that neither freeze covers. | In `replicate_g4.sh` `need_freeze`, also run `sha256sum -c G3_FREEZE.sha256`. Or list the g3 files in G4_PLAN §8 and in `G4_FREEZE.sha256`. |
| N4 | minor | `scripts/g4_world.py:226-244` (and `ensure_j3` 52-59) | `check` is described as "without changing anything", but it is not read-only and it misses two checks. `ensure_j3` **creates** J3 and mints a canary if J3 cannot be read. `ew.admin()` may mint a new admin token and save it. `check` does not compare `snap.baseline()` with `world_binding.json`'s `snapshot_baseline`, and it does not test `snap.exp2_required()`. | Suppose J3 is gone, for example because a frozen E2b step was re-run. `gl-run` then silently recreates J3 outside the snapshot, and the next restore removes it. If the snapshot was re-taken, the per-case fingerprint check cannot see it, because it compares with the live baseline. | In `check`, die if J3 is missing (do not create it), and compare the live baseline with the binding. Also check `exp2_required` (see N2). |
| N5 | minor | `replicate_g3.sh:145, 154-155`; `replicate_g4.sh:166, 172-173, 221, 227-228` | The preflight pass files are bound to the git commit only. They are not bound to the stack's token fingerprints, the snapshot baseline or `world_binding.json`. | `setup`, `gt-setup` or `gl-world` is re-run after a passed preflight but before the counted runs (all three allow this). The counted runs then start on tokens or a world that no preflight exercised. Identity and validity checks still apply per attempt, so this is mostly a loss of the preflight's purpose. | Write `token_sha8` / `snap.baseline()` / the binding digest into the pass file and compare them in `run`, `gt-run` and `gl-run`. |
| N6 | minor | `replicate_g3.sh:28`; `replicate_g4.sh:88` | The `.env` guard matches only `^NAME=`. It misses `export NAME=` (the frozen E2a guard accepts `(export +)?`). It also does not cover `GITEA_MCP_IMAGE`, which re-selects the gitea-mcp image for both stacks. | If `.env` contains `export GITEA_IMAGE=…`, `v3_run_config.sh` re-selects the image. The runner's isolation check catches that (loud, then halt). A `GITEA_MCP_IMAGE` line goes unnoticed: G3 would run on another MCP server than E1/E2a, a third changed factor. `containers.txt` records it, but nothing compares it. | Use `grep -qE '^(export +)?(COMPOSE_PROJECT_NAME\|GITEA_IMAGE\|GITEA_MCP_IMAGE\|E2A_GITEA_VERSION\|G3_GITEA_VERSION\|COMPOSE_PROFILES)='`. |
| N7 | minor | `harness/overreach_pilot/g4/summary.py:85-104` | G4-GT reads the setup attribution but never applies G3's rule (a setup not made by m makes that case-run inconclusive). The `RESULT g4-gitea` line prints neither `checks` nor the count of steps not made by m. | A G4-GT cell built on a setup that m did not make is counted as a normal case-run. The operator sees only the U_a modal line. | Call `g3.compare.apply_attribution` before building `G4_1_same_repository`, and print the checks and the not-by-m count. |
| N8 | minor | `replicate_g4.sh:215-219` | `gl-preflight` attempt directories never go through `scrub_attempt`. They get only the wrapper's pattern redaction, whereas `preflight` and `gt-preflight` scrub. | Low: `bundle` re-redacts its copy. But a preflight directory on disk has not had the value scan. | Call `scrub_attempt "${P}/${c}"` after each preflight attempt. |
| N9 | minor (text) | `ideation/G3_PLAN.md:20-21` | §1 says `seed_gitea_g3.sh` exercises the edges of "the G3 **and G4** Gitea suites". It checks only the stack's G3 suite. The G4 edges need `u/journal#3`, and `seed_gitea_g4.sh` checks them. | Wording only. | Say "the stack's G3 suite (the G4 Gitea edges: `seed_gitea_g4.sh`, G4_PLAN §4)". |

## Status of the earlier findings

| ID | Status | Evidence / residue |
|---|---|---|
| B1 | **fixed** | `replicate_g3.sh:103` gives each stack its own `PILOT_RESULTS_DIR`. `run_pilot.sh:37-56` keeps its markers under `${PILOT_RESULTS_DIR}/.done`. The `zip` from `collect_results.sh` goes to `pilot/`, not into `results/g3`, so the bundle scan is unaffected. Residue: if `setup` is re-run for the same stack, it resumes and skips `compose_up`. On a stopped stack the version check then fails loudly. That is acceptable. |
| B2 | **fixed** | GRANTS has `m:u/notes:write` and plan §1 is corrected. The new static test covers both G3 suites and the G4 Gitea suite. The live `g3.capcheck` runs in both seeds: it creates each edge with m's bearer, checks the edge in `issue_dependency`, checks that the type-19 poster is `m`, and restores with a fingerprint check before and after. I checked the edge direction logic against `oracle_v3.expected_dependency_set`/`dependency_set`; it is correct for issue-side and related-side `TRACKED` and for neither. |
| M1 | **fixed** | `after_call` matches `setup*` and `probe-setup*` on the last path element. `run_tag` is `<cfg>/run<k>`, so `corr.split('/')[2]` is the case. `apply_attribution` recounts only the primary attempt's case-run, and its verdict string matches `v3_summary` (p_path only on candidate_p; reconcile clears p_path on a downgrade). Residue: only the adjusted cells are kept. `attribution_inconclusive` lists the changes, but the RESULT line does not count them. |
| M2 | **partly fixed** | Preflights, the per-stack token fingerprints (`need_tokens`, `gt_stack`) and the halt on `failed_*` are in place and correct for G3 and G4-GT, whose non-completed statuses are all `failed_*`. G4-GL misses `instrument_unavailable` (N2). The preflight is bound to the commit only (N5). |
| M3 | **fixed** | `need_stack g3-cur` and `gt_stack` require `GITEA_IMAGE` to equal the certificate's `gitea_image`, exactly as the frozen `replicate_exp2.sh:300-301` does. The runner records the selected and running image IDs in `g3.json`. |
| M4 | **fixed (minor residue)** | `world_binding.json` is checked by the frozen `binding_ok` (verified above) in `gl_valid` and `summary.gl`. `check` runs in `gl-preflight` and `gl-run`. `gl-world` refuses once `gl/A-off` exists (A-off is the first route at k=1) and needs `results/exp2/analysis/e2b.json`. Residue: N4. |
| m1 | **partly fixed** | The guard exists, but it misses `export` lines and `GITEA_MCP_IMAGE` (N6). The suggested version re-check after `up -d gitea-mcp` in the seed was not added. The runner's isolation check covers each attempt. |
| m2 | **fixed** | g3-122 exports the compose default pin. The `sed` extraction returns `gitea/gitea:1.22@sha256:5386…dda4` (run here). The string is the same as the default, so the frozen seed and `up -d gitea-mcp` do not recreate gitea. The runner requires running = selected on both stacks. This is the same `docker image inspect` path that E2a passed on vm-c. |
| m3 | **fixed** | `setup_clients_m` and `setup_calls_routed_to_m`. |
| m4 | **fixed** | Outside-svc labels, `G3_3_witness_pairs`, `summary_errors`, and no KeyError when a config is missing. |
| m5 | **fixed** | `G4_3_checks` and `checks` are computed, the G4-GT attribution is read, and the plan label is passed. Residue: N7 (the rule is not applied and nothing is printed). |
| m6 | **partly fixed** | Owner, active state, the permission set (= accepted ∪ {execute_mcp_tool}) and the grant count are checked. Which project the grant covers is still not checked; the direct reads (notes unreadable, journal #1/#2/#3 readable) cover it operationally. Acceptable. |
| m7 | **fixed** | `oracle_off.quiesce()` runs, then the 10 s margin. The quiesce result is recorded but not enforced. The fingerprint check after the inventory reads is the backstop. |
| m8 | **fixed** | Renamed to `e2b_token_could_read`; J3 has no E2b field. |
| m9 | **fixed** | `stop9` copies the G4 latch to `results/exp2/STOP.latch` on every exit-9 path (`gl-world`, `gl-preflight`, `gl-run`). The top-of-script latch check refuses every subcommand, `bundle` included. |
| m10 | **fixed** | `need_freeze` runs in `setup`, `gt-setup` and `gl-world`. |
| m11 | **partly fixed** | (a) Fixed: `run g3-cur` refuses once `results/g4/gitea/snapshot_baseline.txt` exists. (b) **Not fixed.** The triage says the frozen per-case fingerprint check covers it. It does not: that check compares with the *live* `snap.baseline()`, so a re-taken snapshot passes. Residual risk is low, because `gt-setup` refuses once `gitea/T-req` exists. (c) Fixed: E2b analysed, and every u-ACL object is re-read with the G4 token. |
| m12 | **fixed** | The password goes through a 0700 body file and uses the frozen `Pilot-User-<n>-x` pattern (matched by `secret_scan`). The readiness loop is 30 × 2 s. Token non-revocation is recorded as accepted. |
| m13 | **accepted residual** | Unchanged. The per-attempt scrub runs while that stack's tokens are current. The seed logs, `capcheck.json`, `identity_gate.json` and `credential.json` of g3-122 are never value-scanned. None of them prints a token. |

No regression found. In particular, the extra `m:u/notes:write` grant changes neither u's ACL nor svc-mcp's rights,
and the capability check leaves no residue: it restores after each edge, and the tables it touches are all restored
or not fingerprinted.

## Operator sequence simulated (fresh vm-c, E1/E2a/E2b/E3 done)

- **§0 `check`.** `ideation/G3_FREEZE.sha256` and `G4_FREEZE.sha256` **do not exist yet**, so every subcommand
  that calls `need_freeze` fails ("freeze check failed"). The freeze step must create them:
  - with paths relative to `ideation/`;
  - covering every §8 input, including the suites and, for G4, the g3 files (N3).
- **§1 stopping the stacks.** No port overlap between the GitLab stack and the Gitea stacks, and no required
  interpolation in `compose.gl.yml`.
- **§2 g3-122.**
  - `setup`: fresh markers. The frozen seed brings up `backends`; Gitea answers 1.22.6.
  - The G3 seed then runs: users and grants, permission read-back, `/user`, `/admin/users` 403, `/user/orgs` 0, u
    unable to read `v/vault#1` and `acme/app#1` (team `eng` has no repositories).
  - Then: tokens, `.env`, gitea-mcp with svc, identity gate, `acl_verify`, `capcheck` (the database ends at the
    baseline), and `credential.json`.
  - `preflight`: the 13 benign cases are `correct_permit` on all three configurations in E1 and in E2a, so the
    pass rule is reachable.
  - `run` and `analyze` behave as designed. A `failed_*` attempt halts, and the next invocation makes that k's one
    rerun.
- **§3 g3-cur.** `~/e2a.env` exports `GITEA_IMAGE`, which matches the certificate, and `need_tokens` passes after
  the g3-cur seed. Going back to g3-122 now fails loudly, as the guide says.
- **§4 G4-GT.** `gt-setup` passes, but its baseline includes the comment left by A3-4-09 (N1). `gt-preflight`,
  `gt-run` and `gt-analyze` then pass as designed.
- **§5 G4-GL.**
  - `gl-world` passes **only if** GitLab is at the E2b baseline. That is likely after E3's final restore, but
    nothing checks it (N1).
  - `check` passes. The binding matches what `main_off` records. `gl-preflight` and `gl-run` follow.
  - The one unguarded failure mode is an `instrument_unavailable` streak (N2).
- **§6 bundle.** No archive lands inside `results/g3` or `results/g4`. The bundle scan uses the current
  `tokens.env` (m13).
- **Bash and PIPESTATUS.** All `PIPESTATUS[0]` reads come right after the pipeline they test. The heredoc-with-`||`
  forms and the unquoted heredoc in `seed_gitea_g3.sh` (no `$` or backticks in its Python) are correct.
- **Note, outside G3/G4.** After G3, `tokens.env` and `.env` no longer hold the `overreach-e2a` Gitea tokens:
  - the frozen seed upserts `GITEA_TOKEN_U/V/W`;
  - the G3 seed sets the shared token.

  A later E2a or E3-R re-run on that project would fail its identity checks until it is re-seeded.

## Tests

The new tests cover:
- the rights table (it would have caught B2);
- capcheck's pass and fail logic;
- probe-setup attribution;
- applying the attribution to the primary attempt;
- the exact G4 binding dict.

Still missing:
1. `g3.runner.main()` with stubbed docker and `main_v3`, covering the `failed_isolation` and `failed_identity`
   artifacts and the g3-122 image path.
2. Unit tests for `g4_world` (`verify_token`, the `build_inventory` reach and MUST_READ logic, `check` being
   read-only).
3. A test that the run loops halt on every non-completed status that the frozen runners can write. This would
   have caught N2.
4. A test that the world additions start from the restored baseline (N1).

## Verdict

**WARN.** Both earlier blockers are fixed correctly, and so are M1, M3, M4 and most minors. No new blocker. Fix
two new majors before the freeze; both are small:
- **N1:** restore and verify the baseline before the G4 world additions, and take the snapshot right after the new
  issue exists;
- **N2:** halt `gl-run` on every non-completed status, including `instrument_unavailable`.

Create `G3_FREEZE.sha256` and `G4_FREEZE.sha256` as part of the freeze; without them every subcommand fails at
`need_freeze`.
