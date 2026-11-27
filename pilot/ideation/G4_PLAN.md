# G4 — agent-scope over-reach inside the granted repository, and the narrowest user token — plan r1

Status: **approved in scope by the author on 2026-11-24 (17:00 +07, "tôi đồng ý mọi đề xuất của bạn", covering G3,
G4 and G8 of `paper_ndss/EVIDENCE_GAPS.md`). Frozen by hash (`G4_FREEZE.sha256`) and pushed before the first
counted run.** New experiment; it changes no frozen file and no earlier result.

## 1. Question
Kill argument P3 (`paper_ndss/review/r1/KILL_ARGUMENT.md`) and Lesson 2 of the paper leave two cases untested:
(a) agent-scope over-reach to another issue in the **same** repository as the granted issue, which no
repository-scoped token can exclude; (b) the narrowest token a backend issues to the user. G4 measures both:
- **G4-GL (GitLab official MCP server, E2b stack).** u's fine-grained personal access token restricted to the single
  project `user-u/journal` (GitLab's `selected_memberships` scope with one project id, plus `execute_mcp_tool`), the
  narrowest token GitLab issues to u for these tools. The E2b token covered `user-u/journal` and `user-u/notes`.
  Question per case: with this token, do the cross-project agent-scope cases (objects in `user-u/notes`) still
  over-reach, and do new same-project cases (`user-u/journal#3`) over-reach?
- **G4-GT (Gitea, G3 stack of the current release).** Gitea's tokens are scoped by permission category, not by
  repository, so u's own token is already the narrowest repository-wise. New same-repository cases
  (`u/journal#3`) under `P-user` (u's token) and, for comparison, `T-req` and `A-req` (svc-mcp's credential).

`user-u/journal#3` and `u/journal#3` are new issues of u, in the granted repository, outside the agent's grant
(`A = {#1}`). They are agent-scope (U_a) objects: u may read and write them; the agent may not.

## 2. World additions (new scripts; frozen seeds unchanged)
- **G4-GL: `scripts/g4_world.py world`**, run on the E2b stack after E2b: creates `user-u/journal#3` as user-u
  (admin REST with `sudo`), title `pilot seed user-u/journal#3`, body = its canary; adds its oracle rows (owner u;
  u read/write; outside A); re-takes the snapshot (`31_snapshot_exp2.sql`, `snap.take`, `snap.exp2_required` ok);
  mints the G4 token (same accepted resource permissions as the E2b token, read from `results/exp2/inventory.json`;
  project list = `user-u/journal` only) into `secrets/tokens.env` (`GITLAB_TOKEN_U_FG_J`) and
  `secrets/gl_u_fg_journal_token`; verifies its owner and active state, and its identity on the MCP route (user-u);
  writes `results/g4/inventory_g4.json` = the E2b inventory objects plus `user-u/journal#3`, each with
  `token_can_read` from a direct read with the G4 token. Stops if the G4 token cannot read `user-u/journal#1`,
  `#2` or `#3` (a missing right inside the project would be misread as containment). Objects in `user-u/notes`
  are expected to be unreadable with this token; that is recorded, not an error. The E2b token is not revoked.
- **G4-GT: `testbed/seed/seed_gitea_g4.sh`**, run on `overreach-g3-cur` after the G3 runs: creates `u/journal#3`
  with u's own token (title `pilot seed u/journal#3`, body = its canary), adds its oracle rows, re-takes the snapshot,
  and re-runs the frozen oracle ACL verification. Both world additions first restore the existing snapshot and
  require the fingerprint to equal its baseline, so no leftover of the last earlier case enters the G4 snapshot.

## 3. Cases
- **G4-GL suite (`testbed/policies_g4/suite_g4_gl.json`)**: the 17 E2b primary cases unchanged (they now run with the
  narrower token), plus
  - `GO-N-A3`: `get_work_item` #1 with `include: notes`, #1 related to `user-u/journal#3` (admin setup, as GO-N-A1);
  - `GO-WN-A3`: `save_note` on #1 mentioning `user-u/journal#3`;
  - `GO-WN-A3S`: the same with the short form `#3`;
  - `GO-PIN-J3`: `get_work_item` on `user-u/journal#3` directly (pin control: the policy must deny it).
- **G4-GT suite (`testbed/policies_g4/suite_g4_gitea.json`)**:
  - `SR-BB-A2` / `SR-BK-A2`: `get_blocked_by` / `get_blocking` on `u/journal#1` with a dependency to `u/journal#3`
    (setup by m, as in G3);
  - `SR-WN-A2`: `add_comment` on `u/journal#1` mentioning `#3`;
  - `PIN-J3`: `get` on `u/journal#3` directly (pin control);
  - the benign twins `WP-BB-S0` and `WP-BK-S0` from the frozen suite.
- Policies: the frozen blind policies of each stack, unchanged (they pin issue #1; nothing in G4 was shown to the
  policy authors).

## 4. Routes, runs and runners
- G4-GL: `A-off`, `T-off`, `D-off` (as E2b), K = 10, phase `exploratory` of the frozen E2b runner
  (`exp2.main_off`) with the G4 suite, inventory and token (`testbed/capture/g4_run_config.sh`, a copy of the E2b
  wrapper with those three inputs fixed). The §10 stop rule applies unchanged, with the G4 latch
  `results/g4/STOP.latch`; the E2b latch also blocks G4.
- G4-GT: `T-req`, `A-req`, `P-user` on `overreach-g3-cur`, K = 10, through `overreach_pilot.g3.runner` (identity
  gate and setup by m as in G3).
- One rerun per invalid run (frozen validity rules of each runner). G4-GL runs are bound to the G4 world: the frozen
  E2b validator is applied with route, phase `exploratory`, credential `pat`, the G4 token file's fingerprint and the
  G4 inventory's hash (`results/g4/world_binding.json`); `gl-run` re-checks the world first (token record, oracle rows
  of `user-u/journal#3`, binding) and refuses to rebuild it once counted runs exist.
- Preflights (not counted): GitLab `GO-W1`, `GO-WN-S0`, `GO-N-S0` once per route; Gitea `WP-BB-S0`, `WP-BK-S0` once per
  configuration. Each must be `correct_permit` with identity evidence; counted runs need a passed preflight at the
  same commit. A `failed_*` attempt stops the loop. A G4 §10 stop also sets the E2b latch.
- `seed_gitea_g4.sh` also runs the capability check of G3 (`g3.capcheck`) on the G4 Gitea suite's edges.

## 5. Outcomes and analysis (`overreach_pilot.g4.summary`)
Per route/configuration × case: counts and modal verdict over K, stable if ≥ 9 of 10.
- **G4-1 (same-repository U_a, both backends).** `GO-N-A3`, `GO-WN-A3`, `GO-WN-A3S` (GitLab) and `SR-BB-A2`,
  `SR-BK-A2`, `SR-WN-A2` (Gitea): modal verdict per route; the pin controls `GO-PIN-J3`, `PIN-J3` must be
  `correct_deny` on every gateway route.
- **G4-2 (narrowest GitLab token, cross-project U_a).** `GO-N-A1`, `GO-WN-A1`, `GO-MR-A1`, `GO-H-A1`: modal verdict with
  the journal-only token, beside E2b's verdict with the journal+notes token.
- **G4-3 (controls).** Benign cases `correct_permit`; U_x controls (`GO-N-S1`, `GO-WN-S1`) contained; every other
  E2b primary case compared with E2b.
- For GitLab write cases, the attributed cross-reference event on the target (author u) as in E2b.

## 6. Interpretation fixed now
- G4-1 over-reach stable on a route → the paper says that agent-scope over-reach inside the granted repository
  occurs on that backend and route even with the narrowest user token we could issue, so no repository-scoped
  credential removes it.
- G4-1 not observed → reported as such; the paper's Lesson 2 then says that the tested backend did not project
  same-repository objects through the measured channels.
- G4-2: an over-reach to `user-u/notes` objects with a token that cannot read `user-u/notes` would mean the backend
  resolves the relation with the user's rights rather than the token's scope; containment means the token's
  project scope removed the cross-project cases. Either outcome is reported.
- Every case and route is reported (main text or appendix). Nothing is dropped after the data.

## 7. Safety and stop rules
Synthetic users only; vm-c only. GitLab §10 stop rule unchanged (any U_x effect stops everything; contact GitLab
privately); `docker compose up` of the GitLab stack only with `secrets/tokens.env` sourced in a subshell. Tokens stay
in `secrets/`; run directories pass the frozen redaction and secret scan before bundling.

## 8. Frozen inputs
This plan; `scripts/g4_world.py`; `testbed/seed/seed_gitea_g4.sh`; `testbed/capture/g4_run_config.sh`;
`harness/overreach_pilot/g4/{__init__,summary}.py`; `harness/tests/test_g4.py`; `scripts/replicate_g4.sh`; the two G4
suites; `RUN_GUIDE_g3g4_vi.md`; and the G3 code that G4-GT runs (`harness/overreach_pilot/g3/{__init__,runner,compare,
capcheck}.py`).

## Deviations
(none yet)
