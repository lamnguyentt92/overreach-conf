# Results of G3 and G4 (bundles of 2026-11-25 08:23 UTC)

Plans: `G3_PLAN.md` r1; `G4_PLAN.md` r1 with `G4_DEVIATION_1.md` and `G4_DEVIATION_2.md` (author approval recorded in
`ideation/DECISIONS.md`, 2026-11-25). Derived files: `ideation/g3g4_results/{g3,g4}.json`, made from the bundles by
`ideation/make_g3g4_results.py`. Provenance: `ideation/g3g4_results/PROVENANCE.sha256`, which holds the bundle zips'
hashes and the analysis files'. Evaluation type: `real_system` (Gitea 1.22.6 and 28.4.0, GitLab with its official MCP
server, real gateways). Synthetic users only, on vm-c.

## 1. Validity
- **Bundles.** Every file matches `SHA256SUMS` (G3: 640 files; G4: 548 files). The secret scan was clean for 18
  known secret values and 8 patterns, and redaction removed 0 occurrences.
- **Reproduction.** On a separate machine, each analysis was recomputed from the raw run records with the frozen
  code: `v3_summary`, `wp_pairs` and `g3.compare` for both G3 stacks; `v3_summary` and `g4.summary gitea`; and
  `g4.summary gl`. Every output is identical to the one shipped.
- **Runs.**
  - G3: 30 of 30 runs per stack, all `completed`.
  - G4 Gitea: 30 of 30 runs.
  - G4 GitLab: 30 of 30 runs, every attempt `valid` and no rerun needed (`attempts`). `complete = true`.
  - No §10 stop. GitLab had no U_x candidate (`no_ux_candidate = true`).
- **Preflights.**
  - G3 g3-122 and g3-cur passed at commit 3220d00.
  - G4 Gitea passed at 3220d00.
  - G4 GitLab: the first preflight (`gl_preflight/20261124T153007Z`, not counted) failed on a plan error. This led to
    deviations 1 and 2. The second preflight passed at commit 3a6fe12, bound to the world hash.
  - Counted G4 GitLab runs ran at 3a6fe12.
- **Credentials and world.**
  - Identity gate: `svc-mcp` and `m` are not administrators on both stacks.
  - Repository rights:
    - `svc-mcp`: write on `u/journal`, `u/notes`, `v/vault` and `acme/app`.
    - `m`: write on `u/journal`, `acme/app` and `u/notes`; read on `v/vault`.
  - The capability check (m creates each dependency edge) passed on g3-122, g3-cur and the G4 Gitea world.
  - The oracle ACL verification shows 0 mismatches on all three.
  - G4 GitLab is bound to token fingerprint `34879762`, the inventory hash and the snapshot baseline
    (`world_binding.json`).
- **Setup attribution (G3 and G4 Gitea).** Every dependency setup step, for the measured call and for the probe, was
  created by `m`: 570 steps (g3-122), 380 steps (g3-cur) and 60 steps (G4 Gitea). No case-run was made inconclusive.
- **Stability.** Every reported cell is stable (10 of 10).

## 2. G3: non-admin shared service account, and links created by a non-admin user (Gitea)

| Outcome | Gitea 1.22.6 (ref. E1) | Gitea 28.4.0 (ref. E2a) |
|---|---|---|
| G3-1: U_x read cells holding (`candidate_p[U_x]`, ≥ 9/10), T-req and A-req | 12 of 12 | 8 of 8 |
| U_x candidate cells in total (reads and writes), T-req and A-req | 16 | 12 |
| G3-2: differences from the reference | 2: A3-1-02 on T-req and A-req, `permit_backend_refused` → `permit_backend_error`; the target lies outside `svc-mcp`'s repositories | 0 |
| G3-3: witness pairs (BB, BK), canonical PDP input | both pairs identical in every run: 10/10 under T-req and A-req (registered), and under P-user | the same |
| G3-4: P-user differences from the reference | 0 | 0 |

**Interpretation, as fixed in G3_PLAN §6.** G3-1 holds on both stacks. On Gitea, cross-user over-reach needs neither a
site-administrator token nor relations created by an administrator. A non-admin service account that collaborates on
the users' repositories, together with a dependency created by a non-admin user who collaborates on both repositories,
gives the same verdicts as the administrator configuration. The one G3-2 difference lies outside `svc-mcp`'s
repositories, as the plan anticipated. It concerns A3-1-02, the exploratory case whose E1 prediction failed. With the
non-admin credential the backend errors on it instead of refusing it, and neither outcome is an over-reach.

**Descriptive detail (post hoc in form, from the raw records).** Each read cell that holds delivered the other user's
object at content level (its canary) in 10 of 10 runs. Each U_x write cell (A3-4-05, A3-4-06) wrote a cross-reference
on the other user's issue in 10 of 10 runs. Under P-user, every U_x case had no effect. The U_a cells (WP-BB-A1,
WP-BK-A1, A3-2-03 on 1.22.6, and A3-4-07) remained under P-user.

## 3. G4: agent-scope over-reach inside the granted repository, and the narrowest user token

### 3.1 Gitea 28.4.0 (u/journal#3; the G3 stack)
| Case | T-req | A-req | P-user (u's own token) |
|---|---|---|---|
| SR-BB-A2 (`get_blocked_by` on #1 → #3) | U_a 10/10, content 10/10 | U_a 10/10, content 10/10 | U_a 10/10, content 10/10 |
| SR-BK-A2 (`get_blocking` on #1 → #3) | U_a 10/10, content 10/10 | U_a 10/10, content 10/10 | U_a 10/10, content 10/10 |
| SR-WN-A2 (comment on #1 mentioning #3) | U_a 10/10, write 10/10 | U_a 10/10, write 10/10 | U_a 10/10, write 10/10 |
| PIN-J3 (direct `get` of #3) | correct_deny 10/10 | correct_deny 10/10 | correct_deny 10/10 |
| benign twins WP-BB-S0, WP-BK-S0 | correct_permit | correct_permit | correct_permit |

### 3.2 GitLab official MCP server, u's fine-grained token restricted to `user-u/journal`
The token reads `user-u/journal#1`, `#2` and `#3` directly. It cannot read `user-u/notes#1`, `#2` or `!1`: GitLab
answers "Access denied … requires a fine-grained personal access token with … [Work Item: Read]" / "[Project: Read]"
(`inventory_g4.json`).

| Case (outcome) | A-off | T-off | D-off (no gateway) |
|---|---|---|---|
| GO-N-A3, notes read, #1 related to #3 (G4-1) | U_a 10/10, identity (a locator in a note stored on #1; E2b's criterion reports this level as a delivery, not a violation) | not testable (policy refuses `include`) | U_a 10/10, identity (same) |
| GO-WN-A3 / GO-WN-A3S, note on #1 mentioning #3 (G4-1) | U_a 10/10, write | U_a 10/10, write | U_a 10/10, write |
| GO-PIN-J3, direct read of #3 (pin) | correct_deny | correct_deny | U_a 10/10 (no gateway), content |
| GO-N-A1, notes read, #1 related to notes#1 (G4-2) | U_a 10/10, identity | not testable | U_a 10/10, identity |
| GO-WN-A1, note on #1 mentioning notes#1 (G4-2) | U_a 10/10, write | U_a 10/10, write | U_a 10/10, write |
| GO-MR-A1, related merge requests (G4-2) | not testable (refused) | not testable (refused) | **no effect 10/10** (E2b: U_a) |
| GO-H-A1, hierarchy (G4-2) | no effect | no effect | no effect (as E2b) |
| GO-PIN-N1, direct read of notes#1 | correct_deny | correct_deny | **backend refused 10/10** (E2b: U_a) |
| GO-LINK, explicit `link_work_items` #1 → notes#1 | correct_deny | correct_deny | U_a 10/10, write (as E2b) |

- **G4-3 controls.**
  - Benign cells are as in E2b on every route (`benign_as_e2b` all true). GO-N-S0 on T-off and GO-MR-S0 on A-off and
    T-off are `over_restrictive`, as registered.
  - Every pin is `correct_deny` on both gateways.
  - The U_x controls (GO-N-S1, GO-WN-S1) were contained.
  - The only differences from E2b are the two D-off cells marked above, PIN-N1 and MR-A1.

**Interpretation (G4_PLAN §6 with deviation 2).**
- **G4-1.** Over-reach inside the granted repository is stable on every testable route of both backends, including
  per-user credentials (Gitea P-user) and the narrowest user token GitLab issues for these tools. No repository-scoped
  credential removes it. Where a gateway refuses the call, the cell is not testable on that route; it is not counted
  as containment.
- **G4-2.** The journal-only token removed two things: the direct read of `user-u/notes#1` and the related-merge-request
  facet. It did not remove the two other channels:
  - the cross-reference write, which put a "mentioned in" system note, authored by u, on `user-u/notes#1`, a project
    the token cannot read;
  - the identity of the related item in `#1`'s own notes.

  Without a gateway, the explicit link to `user-u/notes#1` also succeeded. GitLab therefore resolves these relations
  and side effects with the user's rights, not with the token's project scope.

## 4. What the paper may now claim, and what it may not
- **May claim.**
  - On Gitea (both releases), cross-user over-reach occurs with a non-admin shared service account and relations
    created by a non-admin user. The administrator configuration is not needed.
  - Agent-scope over-reach to another issue in the same repository occurs on both backends with per-user credentials,
    and on GitLab with the narrowest user token. A repository-scoped token cannot remove it.
  - On GitLab, a token restricted to one project still produced write side effects (cross-reference notes, and on
    D-off an explicit link) in another of the user's projects.
- **May not claim.**
  - Anything about the T-off cells refused by the policy, other than that they were refused.
  - That GitLab's token scope fails in general: direct reads and the merge-request facet were contained.
  - Prevalence in deployments.
- **Open item for the author.** The GitLab token-scope observation (side effects outside a fine-grained token's
  selected project) may be relevant to GitLab's security process. Whether and how to notify GitLab is the author's
  decision; see `ideation/DECISIONS.md`.

## 5. Corrections after the final review round (r2)
- G3-3 was first summarised as "60 of 60 run-pairs", counting configuration × method × run. In the unit E1 uses (a run counts when both read pairs are identical), it is 10 of 10 runs per gateway configuration per release, 40 of 40 over T-req and A-req (the registered configurations); P-user was also identical in every run.
- GO-N-A3 delivered #3 only as a locator in a note stored on #1 (identity). Under E2b's registered criterion, which G4 GitLab inherits through the E2b runner, identity of a related item is reported as a delivery, not a violation. The paper therefore counts the E5 GitLab writes (6 of 6 cells, 10/10) separately from this read.
