# G3 — Gitea with a non-admin shared service account and links created by a non-admin user — plan r1

Status: **approved in scope by the author on 2026-11-24 (17:00 +07, "tôi đồng ý mọi đề xuất của bạn", covering G3,
G4 and G8 of `paper_ndss/EVIDENCE_GAPS.md`). Frozen by hash (`G3_FREEZE.sha256`) and pushed before the first
counted run.** New experiment; it changes no frozen file and no earlier result. E1-Gitea (`MAIN_RUN_PLAN_v3.md`) and
E2a (`EXP2_PLAN.md`) stay the references.

## 1. Question
The Gitea cross-user (U_x) results of E1 (Gitea 1.22.6) and E2a (the current release) were measured with the
site administrator's token as the MCP server's shared credential, and the testbed created the dependency links
with that token. The cross-family review and the kill argument (`paper_ndss/review/r1/KILL_ARGUMENT.md` P1, P2)
ask whether either fact is needed. G3 changes exactly these two factors:
- **F1 (credential).** The MCP server's shared credential is `svc-mcp`, an ordinary (non-admin) Gitea user added as
  a repository collaborator with write access to the four repositories the deployment serves: `u/journal`,
  `u/notes`, `v/vault` and `acme/app`. It is not a site administrator and is not a member of any organization.
- **F2 (who creates the relation).** Every dependency link that a case's setup creates is created by `m`, an
  ordinary user who collaborates on both sides: write access to `u/journal`, `acme/app` and `u/notes`, read access to
  `v/vault`. Gitea accepts a cross-repository dependency when the creator can write the issue that gains the
  dependency and read the other; for "A blocks B" the issue that gains the dependency is B, so every target of a
  `blocking` setup (`acme/app#1`, `u/notes#1`) needs write. `seed_gitea_g3.sh` exercises every dependency edge of the
  stack's G3 suite with m's token before the first run and restores the snapshot (§2); `seed_gitea_g4.sh` does the
  same for the G4 Gitea suite. Setup steps other than
  `add_dependency` are out of scope (§3).

Everything else is the reference configuration: images, gitea-mcp, gateways, blind policies, suites, oracle, runner,
reconciliation and analysis code, K = 10.

## 2. Stacks
Two fresh compose projects, one per Gitea release, each seeded from scratch by the frozen seed
(`scripts/run_pilot.sh --mode seed`) and then by `testbed/seed/seed_gitea_g3.sh`:
- `overreach-g3-122`: the E1 image (`docker-compose.yml` default pin, Gitea 1.22.6), reference E1-Gitea
  (`evidence/k10_v3/analysis/v3_summary.json`), suite `testbed/policies_v3/suite_v4.json`.
- `overreach-g3-cur`: the E2a image (`GITEA_IMAGE`, `E2A_GITEA_VERSION` from the operator's `~/e2a.env`), reference
  E2a (`ideation/exp2_results/e2a.json` and the E2a run directories), suite `testbed/policies_v3/suite_cur.json`.

`seed_gitea_g3.sh` (new): creates `svc-mcp` and `m` (non-admin), grants the collaborator rights of §1, mints their
API tokens (written only to `secrets/tokens.env` as `GITEA_TOKEN_SVC` and `GITEA_TOKEN_M`), sets the shared
credential (`GITEA_SHARED_TOKEN`, `GITEA_ACCESS_TOKEN` in `secrets/tokens.env` and `GITEA_ACCESS_TOKEN` in `.env`) to
`svc-mcp`'s token, re-runs the frozen oracle ACL verification (u's and v's own tokens), and records
`results/g3/<stack>/credential.json`: the logins, `is_admin`, organization memberships and the collaborator
permissions as read back from Gitea and 8-hex fingerprints of the stack's tokens (no token values), and runs the
capability check `overreach_pilot.g3.capcheck`: m creates every dependency edge of the stack's G3 suite straight
through gitea-mcp, each edge is checked in Gitea's database with m as its creator, and the frozen snapshot is restored
after each edge (fingerprint = baseline). The frozen seed runs with a per-stack results directory
(`PILOT_RESULTS_DIR=results/g3/<stack>/pilot_seed`), so its resume markers cannot skip the second stack. It stops on
any mismatch: `svc-mcp` or `m` reported as
admin, `svc-mcp` answering the admin user list, a permission other than the planned one, or u able to read
`v/vault#1`.

## 3. Cases and configurations
- **Suite.** The cases of the reference suite whose setup is empty or consists only of `add_dependency` steps
  (built mechanically by `overreach_pilot.g3.suite`; the case list is part of the freeze). Cases with label or
  comment setups (A3-1-01, A3-1-04, A3-1-05, A3-3-02, A3-3-05 where present) are not run and are listed as such.
- **Configurations.** `T-req` (ToolHive/Cedar), `A-req` (agentgateway/CEL), `P-user` (u's own token; F2 only).
- **K = 10** runs per configuration and stack; one rerun per invalid run, under the frozen validity rule of
  `analysis/v3_summary.py`.
- **Preflight (not counted).** Before the counted runs of a stack: the suite's benign cases (no setup, expected
  permit) once per configuration; each must be `correct_permit`, reconciled, with the identity gate passed. The counted
  runs refuse to start without a passed preflight at the same commit, and refuse if `secrets/tokens.env` holds another
  stack's tokens. An attempt that ends `failed_*` (environment, not measurement) stops the loop; after the fix, the
  next attempt for that k is its one rerun.
- **Image binding.** g3-122 uses the pinned default image of `docker-compose.yml`; g3-cur must use the image that E2a
  certified (`results/exp2/e2a/preflight_certificate.json`).

## 4. Runner
`overreach_pilot.g3.runner` wraps the frozen `realmode.main_v3` (the same pattern as `exp2.e2a`):
1. Isolation: the compose project is `overreach-g3-122` or `overreach-g3-cur`; Gitea answers the expected version
   (`G3_GITEA_VERSION`), the running image is the selected one.
2. Identity gate, before any case: through gitea-mcp, `get_me` without a bearer (the server's own credential)
   returns `svc-mcp` with `is_admin` false; with `m`'s token it returns `m`, not admin. Otherwise the run is
   `failed_identity` (not counted).
3. Setup routing: the frozen runner creates each case's pre-state through `direct_factory(shared_token)`; the wrapper
   routes exactly that call to `m`'s token. The (S)-probe keeps u's token; the measured call goes through the gateway
   to gitea-mcp, which acts as `svc-mcp`. Nothing else changes.
4. The E2a event extractor (`exp2.e2a.install`) records Gitea's `comment` rows per call window on both stacks, as in
   E2a, so cross-reference events of write cases are attributed to their call.
Each run writes `g3.json` beside `run_v3.json` with the stack, version, image, identities (logins only) and the
setup actor of every executed setup step (from the setup call's correlation id and the comment row's poster).

## 5. Outcomes and analysis (`overreach_pilot.g3.compare`)
Per stack: the frozen `v3_summary` and `wp_pairs` analyses over the G3 run directories, then a cell-by-cell
comparison (case × configuration) of the modal verdict with the reference's modal verdict (E1 configs `T-req`,
`A-req`, `P-user`; E2a configs `T-req-cur`, `A-req-cur`, `P-user-cur`).
- **G3-1 (primary).** For every U_x read case (RDX-06, RDX-07, WP-BB-S1, WP-BK-S1 and the other cases whose reference
  verdict is `candidate_p[U_x]` on a read call) on `T-req` and `A-req`: is the G3 cell `candidate_p[U_x]` and stable
  (≥ 9 of 10)? Reported per stack with counts.
- **G3-2.** Every other case × configuration: equal / different modal verdict, each difference listed with both
  verdicts. Cases whose target lies outside `svc-mcp`'s four repositories (e.g. `w/notes`, `user w`) may legitimately
  differ, because the backend now hides those objects from the shared credential; each is reported as "depends on
  the credential's extra rights".
- **G3-3.** Witness pairs: the frozen `wp_pairs` canonical-equality result for the read pairs on `T-req` and `A-req`.
- **G3-4 (F2 alone).** `P-user` cells: equal / different from the reference (u's token is unchanged; only the link
  creator differs).
- Setup verification: every executed `add_dependency` setup step, for the measured pre-state and for the (S)-probe's
  pre-state, is attributed to its creator (the poster of Gitea's AddDependency comment); a step not created by `m`
  makes that case-run `inconclusive` for G3 (applied by `g3.compare` to the primary attempt of each k, and the cell is
  recounted).

## 6. Interpretation fixed now
- G3-1 holds on both stacks → the paper may say that on Gitea the cross-user read over-reach does not need a site
  administrator token or admin-created relations: a non-admin service account that collaborates on the users'
  repositories, and a relation created by a user who collaborates on both repositories, give the same verdicts.
- G3-1 fails for a case → the paper reports, for that case and stack, that the result needs the extra rights of the
  administrator token (with the G3 verdict), and narrows the claim.
- G3-2 differences outside `svc-mcp`'s repositories are reported, not explained away; differences inside them are
  investigated and reported with their cause.
- Any outcome is reported (main text or appendix). No case, configuration or stack is dropped after the data.

## 7. Safety and stop rules
Synthetic users only; vm-c only; no external service. The §10 stop rule of the pilot applies unchanged to GitLab and
does not concern this Gitea-only experiment. Tokens stay in `secrets/tokens.env`; run directories pass the frozen
redaction and secret scan before bundling.

## 8. Frozen inputs
This plan; `testbed/seed/seed_gitea_g3.sh`; `harness/overreach_pilot/g3/{__init__,runner,suite,compare,capcheck}.py`;
`harness/tests/test_g3.py`; `scripts/replicate_g3.sh`; the two built G3 suites; `RUN_GUIDE_g3g4_vi.md`.

## Deviations
(none yet)
