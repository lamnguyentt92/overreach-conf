# G4 deviation 1: independent check

Reviewer: independent agent. I did not write the change and edited no file except this report.
Change under review: `git diff 3220d00 01e106b`. Commits ac5f495 and 5e62300 are excluded. 01e106b also adds one
`ideation/DECISIONS.md` row, which I read only for timing and governance.
Scratch files: `/tmp/tmp.CCWB0qMqIv` (outside the repository).

## Findings

| ID | Severity | Location | What the change/doc says | What the source says | Failure scenario | Suggested fix |
|---|---|---|---|---|---|---|
| W1 | Warning (the plan had this before the change; the change does not cause it) | `G4_PLAN.md` §5 G4-1/G4-2 (l. 73-77) and §6 (l. 83-90); `g4/summary.py` l. 89-92 (`g41`, `g42`) | The deviation fixes the "benign = `correct_permit`" assumption in §4 and in G4-3 only. §6 still reads a G4-1 miss as "the tested backend did not project same-repository objects", and "containment" as the token's project scope removing the cross-project cases. | Frozen blind policies, using `exp2.policy_sim.decision_table` on `suite_g4_gl.json` (I ran it): `GO-N-A3` is **deny on T-off** (`include` refused, the same rule as `GO-N-S0`). The registered decisions (`predictions_e2b_gateway.json`) are: `GO-N-A1` deny on T-off; `GO-MR-A1` deny on A-off and T-off. E2b observed `correct_deny` 10/10 in these cells (`e2b.json` `routes.T-off.verdicts.GO-N-A1`, `routes.{A-off,T-off}.verdicts.GO-MR-A1`). | On T-off, `GO-N-A3` and `GO-N-A1` will be `correct_deny` because the gateway refuses the call before it reaches GitLab. Read through §6, these cells could be reported as "G4-1 not observed" or "token containment". In fact the channel was not tested on that route. This is the same error class as the deviation, in the outcome interpretation, and it would mislead the paper. It makes no script fail. | Before `gl-analyze` (better, before `gl-run`), record in DECISIONS.md or a deviation-1 addendum the `policy_sim` decision of every G4 case, including the four G4-only cases. Add the rule: a gateway-refused cell is "not testable on this route", never "not observed" or "contained". On T-off the notes channel answers neither G4-1 nor G4-2 (only `GO-WN-A3/A3S`, `GO-WN-A1` and `GO-H-A1` do), and on both gateways the MR channel answers neither G4-1 nor G4-2. The run needs no code change. |
| N1 | Note | `G4_DEVIATION_1.md` l. 3; `CHANGELOG.md` l. 1; DECISIONS.md new row | "Date: 2026-11-25 (UTC)" | Commit 01e106b, author and committer time: `2026-11-24T22:35:47+00:00`. That is 2026-11-25 05:35 at +07. | An auditor comparing the frozen doc with git finds a one-day mismatch. The order of events is unaffected: the failed preflight ran 15:30–15:33Z, the fix came at 22:35Z, and no counted G4 GitLab run exists. | Do not edit the frozen file. Note the exact time ("2026-11-24 22:35Z = 2026-11-25 +07") in DECISIONS.md or the results document. |
| N2 | Note | `summary.py` l. 43-51 (`gl_preflight_case_ok`) | A registered deny must be `over_restrictive` with `authz` deny and reconciled `pdp_decision` deny. | The code does exactly this. It does not check `exec == "not_executed"`, `call_detail == "http 403"`, or the reason for the refusal. | Synthetic, self-contradictory records pass: mutation m12 (`exec: error`, `http 502`, with authz deny and PDP deny) and m13 (altered `target_object`/`measured_identity`). The real risk is low. The strict reconcile keeps `over_restrictive` only if the PDP's own decision for this call's correlation id is deny (`analysis/reconcile.py` l. 75-91). `GO-W1` on the same route, with the same tool and URL but no `include`, must be permitted. That isolates `include` as the cause. | Optional hardening at the next re-freeze: also require `exec == "not_executed"`. |
| N3 | Note | `replicate_g4.sh` l. 138-139 | "identity evidence required as before" | Unchanged from r1. The check trusts the runner's `exp2.identity_evidence.ok`. The denied call is not executed, so T-off identity rests on 2 executed calls (`identity_evidence.executed = 2`). | Mutation m8 (`wrong_user` filled, `ok` left true) passes. This was true before the change. | None needed for this deviation. |
| N4 | Note | `summary.py` l. 28, 38-39; heredoc l. 129-130 | The expectation is read from `exp2/predictions_e2b_gateway.json`. | The path is relative to the working directory. `replicate_g4.sh` does `cd "${ROOT}"` (l. 20) and `py()` sets `PYTHONPATH` (l. 25), so in normal use it resolves to `pilot/exp2/...`. | If the script is run from another directory, or a case has no registration (`GO-N-A3`), Python raises `FileNotFoundError`/`KeyError` and exits 1. That fails closed, but the traceback goes to stderr and no "NOT ok" line reaches `G4_LOG.txt`. The function also accepts any route key in the file (`A-off-mr` → ok). `g4_run_config.sh` refuses such routes, so this cannot happen in practice. | Optional: catch the error, print "NOT ok (no registration)", and accept only `A-off`/`T-off`/`D-off`. |
| N5 | Note | `tests/test_g4.py` l. 134-163 | +2 tests | The tests call the Python functions only. The shell heredoc, which depends on the working directory, `PYTHONPATH` and the import, is not exercised. | A later edit to the heredoc could break the preflight without any test failing. | Add a test that extracts the `preflight_check` heredoc and runs it on a small fixture (gl and gt). |
| N6 | Note | `summary.py` l. 54-61, 107; `replicate_g4.sh` l. 262-264 | `benign_as_e2b` compares each benign case's modal verdict with E2b's. | It compares the modal only, not `modal_n`/stability. The reference `ideation/exp2_results/e2b.json` is in neither `G4_FREEZE.sha256` nor `prereg/FREEZE.lock`, and `gl-analyze` runs no freeze check. This was already true for G4-3 `diffs` and G4-2 `e2b_modal`. | A 6/10 cell with the same modal shows as "as E2b". An edit to `e2b.json` would change G4-3 without any check noticing. | Report `modal_n` beside the check. Pin the `e2b.json` hash (git blob or sha256) in the G4 results document or a later manifest. |
| N7 | Note | `summary.py` l. 83, 101-102; `G4_PLAN.md` l. 104-105 | `benign_correct_permit` is kept unchanged. | By design, it will be False for `GO-N-S0`/T-off and `GO-MR-S0`/A-off and T-off (E2b `over_restrictive` 10/10). The output still says `"plan": "G4_PLAN.md r1"`, and the frozen plan's Deviations section still reads "(none yet)". | Someone reading `g4_gl.json` or the plan alone sees "failed" benign checks with no pointer to the deviation. | In the G4 results document, cite `G4_DEVIATION_1.md` next to `G4_3_checks`. At the next code change, label the output "r1 + deviation 1". |
| N8 | Note | DECISIONS.md row 2026-11-25, column "Who" | "Claude (fix); author to run" | The plan was approved by the author (`G4_PLAN.md` l. 3-5). No author approval of this deviation is recorded. The Experiment 1 precedent recorded "author approved". | A reviewer could question who authorised the change to a frozen criterion. | Before `gl-run`, record one line in which the author approves deviation 1. |
| N9 | Note | operator master script (attachment l. 2-40) | Resume: "run this same command again to continue" | The script never fetches. vm-c ran at 3220d00 (`G4_LOG.txt` l. 18). This clone has no remote-tracking ref, so I cannot confirm that 01e106b has been pushed. | If vm-c stays at 3220d00, `gl-preflight` runs the r1 check again and fails the same way. That is safe, but it wastes a GitLab preflight. | Push 01e106b. On vm-c run `git pull --ff-only` and confirm `git rev-parse HEAD` = `01e106b…` and `bash scripts/replicate_g4.sh check` = PASS (8 tests) before `~/run_g3g4.sh`. |
| N10 | Note | `G4_DEVIATION_1.md` l. 14 | "E2b registered this decision before its data" | True in the sense "frozen before counted data". The file was last changed at fd859b6 (2026-11-22 07:58Z), is bound by `prereg/FREEZE.lock` l. 94 (freeze v6 a6ac9d5, 2026-11-23 05:36Z), and E2b K=10 started at 09:44Z (`INTEGRITY_AUDIT_E2_claude.md` l. 93, 145, 157). It is **not** bound by `PRE_EXPOSURE.sha256` (`XMODEL_integrity_final_RESPONSE.md` l. 61). It is a mechanical `policy_sim` output: `e2b.json` `registered_predictions_match_policy_sim = true`, and my re-run reproduces all 17 primary rows. | None. The claim holds. | If the paper uses the word "registered", say "derived from the frozen policies and frozen before data". |

No Error-level finding.

## 1. Factual claims in G4_DEVIATION_1.md

| Claim | Source | Status |
|---|---|---|
| Preflight `20261124T153007Z` failed on T-off only | `G4_LOG.txt` l. 94-100 | ✔ |
| `GO-N-S0` = `get_work_item` on `user-u/journal#1` with `include: ["notes"]` | `suite_g4_gl.json` case GO-N-S0 | ✔ |
| ToolHive denied (HTTP 403) | T-off `run_v3.json` `cases[GO-N-S0]`: `authz: deny`, `call_detail: "http 403"`, `exec: not_executed`; `toolhive_audit.jsonl` l. 7 `outcome: denied` | ✔ |
| PDP log: Cedar context `arg_include_present: true`, decision deny | T-off `pdp/toolhive/thv_debug.log` l. 135-136 | ✔ |
| Reconciled `pdp_decision: deny` | T-off `run_v3.reconciled.json` `cases.GO-N-S0` (verdict `over_restrictive`, problems []) | ✔ |
| A-off and D-off passed all three benign cases | `G4_LOG.txt` l. 94, 99; the records | ✔ |
| World check, identity evidence, state fingerprints in order | `G4_LOG.txt` l. 91; `exp2.identity_evidence.ok = true` on all three routes; every case's `state_fingerprint` = baseline `537106b8…` = `world_binding.json`; inventory and token hashes match the binding | ✔ |
| E2b predicts deny for GO-N-S0 on T-off | `exp2/predictions_e2b_gateway.json` l. 60 ff. (`T-off: deny`, `A-off: permit`) | ✔ |
| The frozen blind ToolHive policy refuses `get_work_item` with `include` | `testbed/policies_off/toolhive-off/authz-config.json` (`!(resource has arg_include_present && …)`); `policy_sim.thv_decide` | ✔ |
| E2b observed `over_restrictive` 10/10 | `e2b.json` `routes.T-off.verdicts.GO-N-S0.counts = {over_restrictive: 10}`; `gateway_decisions.GO-N-S0.pdp_attributed = {deny: 10}` | ✔ |
| §4 required `correct_permit` on every route | `G4_PLAN.md` l. 66-67 | ✔ |
| `benign_correct_permit` is contradicted for GO-N-S0/T-off and GO-MR-S0/A-off and T-off | `e2b.json` modal `over_restrictive` 10/10 in those three cells; all other benign cells `correct_permit` 10/10 | ✔ (complete: no other benign cell differs) |
| Decided before any counted G4 GitLab run | No `results/g4/gl/` in the testbed copy; no `gl-run` line in `G4_LOG.txt`; commit at 22:35Z | ✔ (date: see N1) |
| Checked on the failed records: all pass; T-off records with A-off's expectation fail; Gitea passes | Reproduced, see §4 below | ✔ |
| G3 and G4 Gitea finished at 3220d00 | `G4_LOG.txt` l. 18; `gitea_preflight_ok.json` commit 3220d00; G3 and G4 Gitea analysis files present | ✔ |
| The new manifest lists this file and the changed code; r1 kept | `G4_FREEZE.sha256` (17 entries); `G4_FREEZE_r1.sha256` has the same blob as the 3220d00 `G4_FREEZE.sha256` (sha256 `099dbaa0…`) | ✔ |

## 2. Does the code do what the deviation says, and nothing else?

- **Preflight, gl.** Per route the expected verdict is the registered E2b decision, and D-off is always `correct_permit` (`summary.py` l. 31-40). A registered deny requires `over_restrictive`, `authz` deny and reconciled `pdp_decision` deny (l. 43-51). The checks of run status, reconcile status and problems (non-D-off) and identity evidence are unchanged (`replicate_g4.sh` l. 135-141). ✔
- **Preflight, gt.** `all(v == "correct_permit")` is the same as r1. ✔ (The extracted r1 and new heredocs differ only at l. 128-135.)
- **G4-3.** `benign_as_e2b` is added. `benign_correct_permit`, `pins_correct_deny_on_gateways` and `no_ux_candidate` are byte-identical. ✔
- **Unchanged.** `gl_valid`, `gt_valid`, `gl_bind`, `analyze.validate/primary_runs/verdict_cells` (cell rule), §10 `stop9` and the latches, `gitea()`, the suites, `g4_run_config.sh`, `g4_world.py`, the exp2 runner and analysis, and reconcile. `git diff 3220d00 01e106b -- harness/overreach_pilot/exp2 harness/overreach_pilot/analysis testbed scripts/g4_world.py` is empty. ✔
- **Import side effects.** None: `overreach_pilot/__init__.py` and `g4/__init__.py` contain only docstrings and a version string, and `GL_PREDICTIONS` is read only when the check runs. ✔

## 3. Attempts to break the new preflight (mutations of copies of the real records)

| Mutation (T-off unless stated) | Result |
|---|---|
| m1 rc `pdp_decision` null · m2 run `authz` allow · m3 rc file missing · m4 identity ok false · m5 rc problems · m6 rc downgraded to inconclusive · m7 rc row missing · m11 rc verdict `correct_deny` · m14 rc status not completed · m15 rc `{}` · m16 case missing from run · m17 GO-W1 denied too | all NOT ok ✔ |
| m9 D-off with GO-N-S0 `over_restrictive` · m10 D-off status `failed_init` | NOT ok ✔ |
| m8 `wrong_user` set but `ok` true | ok (trusts the runner's flag; same as r1; N3) |
| m12 `exec: error`, `http 502`, authz and PDP deny | ok (N2) |
| m13 altered `target_object`/`measured_identity` | ok (N2) |
| m18 run `git_dirty: true`, other commit | ok (same as r1; `need_freeze` and `gl_preflight_ok.json` bind the commit) |
| Run from another directory | FileNotFoundError, exit 1 (fail closed; N4) |
| Unregistered case `GO-N-A3` | KeyError, exit 1 (fail closed; N4) |

No input made the check FAIL while everything matched the registration. For all 17 primary cases the registered decisions equal the frozen policies' `policy_sim` output, and A-off/T-off/D-off match E2b's observed benign verdicts.

## 4. Re-runs

- Extracted `preflight_check` heredoc (from `pilot/`, `PYTHONPATH=harness`):
  A-off ok (exit 0), T-off ok `{GO-N-S0: over_restrictive}` (0), D-off ok (0).
  Cross-checks: T-off records under A-off fail (1); A-off records under T-off fail (1); T-off records under D-off fail (1).
  Gitea `T-req`, `A-req`, `P-user` all ok (0).
  The r1 heredoc from 3220d00 on the same records gives A-off ok, T-off NOT ok, D-off ok, which reproduces the original failure.
- `PYTHONPATH=harness python3 -m pytest -q harness/tests/test_g4.py` → **8 passed**. The same run from `harness/`, as `replicate_g4.sh check` does it: 8 passed. Full `tests/`: **514 passed**, which matches the DECISIONS row.
- `cd ideation && sha256sum -c G4_FREEZE.sha256` → 17/17 OK.
- `bash prereg/hash_manifest.sh --check` → `FREEZE CHECK OK (176 files match prereg/FREEZE.lock)`. That lock covers `exp2/predictions_e2b_gateway.json` (l. 94), the new input the code depends on.
- The working tree stayed clean after all runs.

## 5. Resume path of the master script at 01e106b

1. `g3_stack g3-122` and `g3_stack g3-cur` are skipped: `results/g3/{g3-122,g3-cur}/analysis/g3_compare.json` exist (in the testbed copy).
2. G4 Gitea is skipped: `results/g4/gitea/analysis/g4_gitea.json` exists. Its preflight, runs and analysis stay at 3220d00. Nothing re-checks their commit binding.
3. GitLab: `g4_gl.json` is absent, so all projects are stopped and the GitLab stack is started (`start`, not `up`). `results/g4/inventory_g4.json` exists, so **`gl-world` is skipped and the world is reused**. `gl-world` would also refuse to rebuild once `results/g4/gl/A-off` exists.
4. `gl-preflight`: `need_freeze` (clean tree inside `pilot/`, `G4_FREEZE.sha256` and `FREEZE.lock` both pass at 01e106b). Then `wait_gitlab` and `g4_world.py check`, which only reads `world_binding.json`. The three routes run into a new TS folder. On PASS it writes `gl_preflight_ok.json` = {commit: HEAD (01e106b), world: sha256(`world_binding.json`)}.
5. `gl-run`: `need_freeze` again, `inventory_g4.json` present, and the commit and world in `gl_preflight_ok.json` equal HEAD and the hash, as long as nothing is pulled in between. `gl_valid` binds route, phase, credential, inventory and token, but not `inputs_digest` or the commit. The commit change therefore cannot invalidate counted runs.
6. `gl-analyze` and both `bundle` commands run no freeze or commit check. `replicate_g3.sh bundle` has no `need_freeze`. The G3 freeze manifest lists no file changed by 01e106b.

No step dies because the commit changed, **provided vm-c is at 01e106b with a clean tree** (N9). The failed preflight folder `gl_preflight/20261124T153007Z` stays in the bundle as not counted.

## 6. Legitimacy under the plan's own rules

- **Before any counted G4 GitLab data:** yes (§1).
- **Nothing dropped:** yes. All 21 cases and 3 routes run and are reported, and `benign_correct_permit` is kept.
- **Disclosed:** yes, in `G4_DEVIATION_1.md` (frozen), DECISIONS.md and CHANGELOG. The frozen plan's own "Deviations" section cannot be updated (N7).
- **Is the new criterion fitted to the data?** No. It comes from a source that was frozen earlier (the FREEZE.lock'd E2b registration, equal to the policy simulation). It would still fail if A-off denied `GO-N-S0`, if the T-off denial were not the PDP's, or if the v5mr policy were deployed on T-off (registered permit). For the deny case it is stricter than r1, because it also requires the PDP's own decision.
- **Other contradictions with E2b data:**
  - `pins_correct_deny_on_gateways`: GO-PIN-J2/N1/VLT/ABS are registered deny and observed `correct_deny` 10/10 on A-off and T-off. `GO-PIN-J3` is deny on both by `policy_sim`. Consistent.
  - `no_ux_candidate`: E2b had no U_x verdict. `GO-N-S1` is `correct_deny` on T-off and `permit_no_effect` elsewhere. Consistent.
  - The one remaining contradiction affects interpretation, not execution: W1 (gateway-refused G4-1/G4-2 cells on T-off, and for MR on both gateways).

## Coverage

I read the full diff, `G4_PLAN.md`, `G4_DEVIATION_1.md`, both freeze manifests, `summary.py`, `replicate_g4.sh`, the `test_g4.py` additions and the relevant parts of `replicate_g3.sh`, `g4_world.py`, `g4_run_config.sh`, `exp2/analyze.py`, `exp2/gates.py`, `exp2/policy_sim.py`, `analysis/reconcile.py`, `EXP2_PLAN.md` §13, `INTEGRITY_AUDIT_E2_claude.md`, `RUN_GUIDE_g3g4_vi.md` §5-6, the ToolHive and agentgateway blind policies, `predictions_e2b_gateway.json`, `e2b.json`, all three GitLab preflight folders (run, reconciled and PDP logs), the Gitea preflight folders, `G4_LOG.txt` and the master script (l. 2-40).

Not verified: whether 01e106b is pushed and on vm-c; the G3 numbers in the DECISIONS row (outside scope); the live state of the containers on vm-c.

**Verdict: WARN**. Nothing blocks the resume (pull 01e106b first). Record W1 before the G4 GitLab results are interpreted.
