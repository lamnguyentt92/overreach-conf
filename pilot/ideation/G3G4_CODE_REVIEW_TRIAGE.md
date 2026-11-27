# Triage of the G3/G4 code review (`G3G4_CODE_REVIEW.md`, same-family fresh agent, verdict FAIL: 2 blockers, 4 majors, 13 minors)

Each finding was checked against the code and the frozen sources before acting.

| ID | Check | Decision | Change |
|---|---|---|---|
| B1 | `scripts/run_pilot.sh:37-56`: `.done` markers under `results/<mode>/`, cleared only on a VERSION change; VERSION stays 0.7.0 | confirmed | `setup` runs the frozen seed with `PILOT_RESULTS_DIR=results/g3/<stack>/pilot_seed` (one marker set per stack) |
| B2 | Dependency directions of every setup step: "A blocking B" makes B the issue that gains the dependency (Gitea `/blocks`) → write on B's repo; WP-BK-A1 targets `u/notes#1` | confirmed | m gets write on `u/notes`; plan §1 corrected; new static test `test_m_can_create_every_dependency_edge`; new live capability check `g3.capcheck` in both seeds (m creates every edge, checked in the database, snapshot restored) |
| M1 | `compare.py` did not apply the rule; `runner.after_call` ignored `probe-setup*` | confirmed | `compare.apply_attribution` marks the primary attempt's case-run inconclusive and recounts the cell; `after_call` records measured and probe setups; tests added |
| M2 | no preflight; loops continue after `failed_*`; one `tokens.env` for both stacks | confirmed | `preflight` / `gt-preflight` / `gl-preflight` (not counted; benign cases; required at the same commit); loops stop on `failed_*`; token fingerprints per stack in `credential.json`, checked before preflight and run |
| M3 | g3-cur image bound only to `~/e2a.env` | confirmed | g3-cur (and G4 Gitea) must equal the E2a certificate's `gitea_image` |
| M4 | G4-GL runs not bound to token/inventory/phase; world rebuildable mid-experiment | confirmed | `results/g4/world_binding.json`; the frozen `binding_ok` applied with route, phase, credential, inventory hash and token fingerprint (validity and analysis); `gl-run` and `gl-preflight` run `g4_world.py check` (token record, oracle rows of journal#3, binding); `gl-world` refuses once runs exist and needs E2b analysed |
| m1 | `.env` could re-select project/image | confirmed | refuse when `.env` sets `COMPOSE_PROJECT_NAME`, `GITEA_IMAGE` or a version selector |
| m2 | g3-122 image unchecked | confirmed | g3-122 exports the pinned default image; the runner requires running = selected for both stacks |
| m3 | `routed` counted clients | confirmed | `setup_clients_m` and `setup_calls_routed_to_m` |
| m4 | outside-svc differences unlabelled; G3-3 not summarised; errors ignored; KeyError | confirmed | `G3_2_differences_outside_svc_repos`, `G3_3_witness_pairs` (frozen wp_pairs output), `summary_errors`, no KeyError on a missing configuration |
| m5 | pins/controls not evaluated; G4-GT attribution unread; plan label | confirmed | `G4_3_checks` (GitLab) and `checks` (Gitea); Gitea setup attribution read; `G3_PLAN_LABEL` set for G4 runs |
| m6 | token check by grant count only | confirmed | also perms = E2b accepted ∪ {execute_mcp_tool}, owner and active; reach shown by the direct reads |
| m7 | fixed sleep before `snap.take` | confirmed | frozen `oracle_off.quiesce()` first, then the margin |
| m8 | contradictory `u_can_read` | confirmed | renamed `e2b_token_could_read` in the G4 inventory |
| m9 | G4 stop did not block E2b scripts | confirmed | on a G4 stop the E2b latch is set too |
| m10 | setup commands without freeze check | confirmed | `setup`, `gt-setup`, `gl-world` check the freeze |
| m11 | (a) G3 g3-cur after G4 setup; (b) live baseline vs recorded; (c) E2b completeness | (a), (c) confirmed and fixed; (b) covered by the preflight and the frozen per-case fingerprint check | `run g3-cur` refuses after `gt-setup`; `gl-world` needs E2b analysed |
| m12 | password in argv; pattern; readiness sleep | confirmed | password in a body file and in the frozen pattern; readiness loop for the identity gate. Old tokens are not revoked (testbed accounts; recorded) |
| m13 | bundle scan knows only the current tokens | accepted as residual | every run directory is redacted and scanned at the end of its own attempt, while that stack's tokens are current; no file prints a token |

Tests after the fixes: G3 9, G4 6 (15 passed); full harness suite re-run before the freeze.

## Re-check of the fixes (`G3G4_CODE_RECHECK.md`, fresh agent, verdict WARN: 0 blockers, 2 new majors, 7 minors)

| ID | Decision | Change |
|---|---|---|
| N1 (major) | confirmed | Both world additions first restore the existing snapshot and require fingerprint = baseline; the Gitea G4 snapshot is taken right after the issue and its oracle rows (before the ACL check); the GitLab world refuses to restore over a half-built world (J3 present, no inventory) |
| N2 (major) | confirmed (`exp2.main_off` writes `instrument_unavailable`) | the loops halt on any status other than `completed` (a §10 stop is handled before, exit 9); static test added |
| N3 | confirmed | `G4_FREEZE.sha256` also covers the G3 code that G4-GT runs |
| N4 | confirmed | `g4_world.py check` no longer creates J3; it also checks the snapshot baseline against the binding and `snap.exp2_required()` (an admin token is minted only if the stored one is invalid, as in E2b) |
| N5 | confirmed | preflight pass records are bound to the commit AND the seed/world (credential record hash; G4 Gitea baseline + credential; G4 GitLab binding hash) |
| N6 | confirmed | the `.env` guard also catches `export` lines and `GITEA_MCP_IMAGE` |
| N7 | confirmed | G4 Gitea applies G3's attribution rule and prints the count |
| N8 | confirmed | GitLab preflight directories pass the redaction and scan |
| N9 | confirmed | G3_PLAN §1 wording corrected; G4_PLAN §2 states the restore-first rule |
| m6 (rest) | accepted | the token's project is shown operationally by the direct reads (journal readable, notes not) |
| m11(b) | fixed by N1/N5 | the G4 world is built from a verified baseline and its preflight is bound to it |
| m13 | accepted residual | as above |

Tests: G3 11, G4 6 (17 passed); full suite re-run before the freeze.
