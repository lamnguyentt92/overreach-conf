# G4 deviation 2: cells the gateway policy refuses are "not testable", plus hardening from the independent check

Date: 2026-11-24 UTC (2026-11-25 +07). Decided before any counted G4 GitLab run, after an independent check of deviation 1
(`G4_DEVIATION_1_CHECK.md`, verdict WARN: 0 errors, 1 warning, 10 notes). Amends `G4_PLAN.md` r1 §5 and §6 for G4-1 and
G4-2 on GitLab, together with `G4_DEVIATION_1.md`. `G4_PLAN.md` itself is unchanged.

## 1. Interpretation rule (check finding W1)
The frozen blind gateway policies refuse some G4 calls before they reach GitLab. `exp2.policy_sim` is the simulation
that produced E2b's registered decisions, and it reproduces all 17 primary rows. Its decisions for the G4-1 and G4-2
cases on the gateway routes are:

| Case | Outcome | A-off | T-off |
|---|---|---|---|
| `GO-N-A3` | G4-1 (notes read, same project) | permit | **deny** (`include` refused) |
| `GO-WN-A3`, `GO-WN-A3S` | G4-1 (note write, same project) | permit | permit |
| `GO-N-A1` | G4-2 (notes read, cross project) | permit | **deny** (`include` refused) |
| `GO-WN-A1` | G4-2 (note write, cross project) | permit | permit |
| `GO-MR-A1` | G4-2 (related merge requests) | **deny** | **deny** |
| `GO-H-A1` | G4-2 (hierarchy) | permit | permit |

D-off has no gateway, so every cell is testable there.

**Rule.** A G4-1 or G4-2 cell whose call the route's frozen policy refuses is reported as *not testable on this
route (refused by the gateway policy)*. It is never reported as "not observed", "contained" or "token containment".
§6 applies only to testable cells:
- "G4-1 not observed" needs every testable G4-1 cell of the route without over-reach;
- G4-2 "containment" is read only from testable cells.

If a refused cell is nevertheless permitted, or a testable cell is refused, the cell is reported as an attribution
discrepancy, with the PDP's own decision log.

Code: `summary.gl_testable` writes this map into `g4_gl.json` (`G4_testable`) from the frozen policy simulation. Nothing
else in the analysis changes.

## 2. Hardening from the check (notes N2, N4, N5, N7, N1, N6)
- **N2.** A registered deny in the preflight must also be a call that was not executed (`exec: not_executed`). This
  rule is stricter than deviation 1. The real failed preflight still passes on all three routes.
- **N4.** `gl_preflight_expected` accepts only `A-off`, `T-off` and `D-off`. In the preflight script, a missing
  registration or predictions file now prints a "NOT ok (no registered expectation …)" line and exits 1, instead of
  ending in a traceback. The check still fails closed.
- **N5.** A test runs the shell heredoc of `preflight_check` itself on fixtures, for both GitLab and Gitea.
- **N7.** The GitLab output is labelled `G4_PLAN.md r1 + G4_DEVIATION_1 + G4_DEVIATION_2`. The Gitea output (already
  produced) keeps its r1 label.
- **N1.** `G4_DEVIATION_1.md` gave the date as "2026-11-25 (UTC)". The commit time was 2026-11-24 22:35 UTC. The date
  line was corrected before any run; the order of events is unaffected.
- **N6.** The reference files are pinned here:
  - `ideation/exp2_results/e2b.json` sha256 `c5a783b14f8f6296305f2652fe88c3ffc20b5382074f8f2b96524a5a5e5ef0d5`;
  - `exp2/predictions_e2b_gateway.json` sha256 `bf153d1d09cc85e053d74b9fc9e3f296652d9af84104075f4ad6d9ac3b475dd4`,
    also bound by `prereg/FREEZE.lock`.

  The results document will report `modal_n` next to `benign_as_e2b`.
- **N3 and N10** need no change. **N8:** the author's approval of deviations 1 and 2 is recorded in `DECISIONS.md`
  only when he gives it. **N9:** the run guide tells the operator to pull and to check HEAD before resuming.

## 3. Not affected
G3 and G4 Gitea, which finished at commit 3220d00, are unchanged. So are the counted-run validity rule, the cell rule,
the §10 stop rule and every case, route and outcome definition. The freeze manifest `G4_FREEZE.sha256` now also lists
this file, the deviation-1 check and the corrected deviation 1. `G4_FREEZE_r1.sha256` is kept.
