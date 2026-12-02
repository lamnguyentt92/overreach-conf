# WP-D item D4 — plan: do the community GitLab MCP server's own scope controls stop the projection?

**Status: FROZEN r4 — approved by the author (Dr. Lam) on 2026-11-27, after pilot 2 on vm-b (commit 3dca8c1;
6/6 allow-list configurations valid, every observation equal to its prediction, `checks_mismatch=[]`, id form served,
another project's numeric id refused), before any counted data; same revision as `cases_d4.json`; hash manifest
`journal/prereg/WPD_D4_FREEZE.sha256` (§11).** Nothing below is a result: §6 holds predictions, §9 says how they are tested.
Facts and sources: `journal/wp-d/00_SURVEY.md` §1.5; code reading with file:line at both tags:
`IMPLEMENTATION_NOTES.md` §2. Parent plan: `journal/wp-d/WPD_PLAN_DRAFT.md`, row D4.

**Author's decisions (Dr. Lam, 2026-11-27, `journal/DECISIONS.md`):** the allowlist names the granted project
in both forms, path and numeric id; all 21 NDSS cases (15 claim-bearing, 6 context); the scope-refusal rule of
§5; `D4-none` mandatory; both versions 2.3.30 and 3.1.0; K = 10; a short pilot with the two-form allowlist
before the freeze. D4 runs on a fresh VM (vm-b) carrying the NDSS GitLab testbed set up by
`pilot/testbed/gl_setup.sh` with the NDSS image digests, not on vm-c, the NDSS campaign's host (which now holds a later GitLab world).

**Pilot 1 (not counted; vm-b, commit `905ea39`, bundle `wpd_d4_20261127T110917Z-pilot.zip`; path-only
allowlist).** Instrument facts used below, no result is claimed from it: all 8 run-configurations gave a valid
run and the seed was restored after each; RepoDigests equal the pins for both versions (2.3.30
`sha256:31a0ea0c…0a2d39`, 3.1.0 `sha256:cb9896cb…9fc4ac`, so the 3.1.0 digest is confirmed);
`serverInfo.version` is `2.3.30` / `3.1.0`; the strict and mask checks behaved as expected in all 8; the
allowlist refusal reads `Access denied: Project user-v/vault is not in the allowed project list: user-u/journal`
at both versions (the registered pattern, unchanged); the completion barrier ran with the NDSS code default
(quiet window 6 s; `PILOT_GL_QUIET` unset, no registered setting in effect); one 21-case run took about 8.4 min.

## 1. Question

The NDSS paper measured, behind two request-level gateways, that a permitted call on the granted GitLab issue
reaches objects of other projects (read: `list_issue_links`, `list_issue_discussions`; write:
`create_issue_note` with a reference). The tested MCP server (@zereight/mcp-gitlab 2.3.30) already ships scope
controls of its own: a project allowlist (`GITLAB_ALLOWED_PROJECT_IDS`), `ENABLE_STRICT_PROJECT_SCOPE` and
response masking (`GITLAB_MASKING_ENABLED`). A reviewer may say: "the server already offers a project
allowlist."

**D4-Q.** With these controls switched on, at 2.3.30 and at the current release 3.1.0, does the server
(a) refuse calls that *name* another project, and (b) remove or refuse objects of other projects that GitLab
resolves *inside* a permitted call — linked issues in a response, a locator in a system note, a
cross-reference note written on another project's issue?

(a) is a control check. (b) is what D4 measures.

## 2. Setup

- Route: `client -> D4 server instance -> GitLab`. **No gateway**: D4 measures the server; the NDSS gateways
  permit these calls already, so a gateway in front would add nothing to the question.
- The D4 instances are extra containers of the same server image (compose project `oj-d4`,
  `compose.d4.yml`), attached to the NDSS GitLab network and using the **same seeded GitLab CE 19.6.1**, the
  same shared service PAT (`svc-mcp`, Developer on the three seeded projects), the same toolsets
  (`core,issues`) and the same transport settings as the NDSS service `gitlab-mcp`. The testbed VM has 8 GB; a second
  GitLab is not possible. Only the three scope settings differ from the NDSS server.
- Setup calls of a case (creating the link) go to the NDSS `gitlab-mcp` (no control), the (S)-probe to the
  NDSS `gitlab-mcp-u` (u's own PAT) — exactly as in the NDSS runs. Both NDSS containers are used, never
  changed.
- Oracle, snapshot and runner: the NDSS code, imported read-only (`run_suite_v3`, `oracle_gl`,
  `oracle_db_gl`, `SnapshotState`, `credcheck_gl`). The seed is restored and fingerprinted before every case
  and after every run (§8).
- **Seed world and campaign baseline.** D4 runs on the NDSS GitLab seed world, checked *semantically* in the
  driver's preflight, before anything is written or started: the oracle's object universe, the agent grant and
  u's ACL equal the registered NDSS ones (`cases_d4.json`, `ndss_seed`); the NDSS ACL verification passes
  (`acl_verify_gl.verify`: every object read with u's and v's own tokens agrees with the oracle's ACL); the
  NDSS credential check passes (the shared account reads v's project, u's endpoint does not); the granted
  issue has no link; the snapshot schema preflight passes; GitLab is at its snapshot fingerprint. No snapshot
  hash of the NDSS campaign is compared: the fingerprint is an md5 over table rows and changes whenever the
  snapshot is taken again, so it identifies one snapshot, not the seed world. The snapshot baseline the
  testbed holds at the preflight is recorded in `campaign.json` as the **D4 campaign baseline**; D4 itself
  takes or changes no snapshot. Every run of the campaign must find that same baseline and start from a
  fingerprint equal to it; if the baseline has changed (the snapshot was re-taken), the campaign stops and
  cannot be resumed — a new campaign is started. If the semantic check fails (for example the E2b world, which
  adds a merge request and a task), the operator re-runs the NDSS GitLab setup as the guide says and starts
  D4 again; D4 then records the new baseline.
- Session header `X-GitLab-Allowed-Project-Ids`: **not a configuration of D4.** The server reads it only with
  `ENABLE_DYNAMIC_PROJECT_SCOPE=true`, which requires `REMOTE_AUTHORIZATION=true` (per-client GitLab token) —
  a different credential model from the shared-credential deployment under study. It can only narrow the
  environment allowlist and feeds the same check (`getEffectiveAllowedProjectIds`), see
  `IMPLEMENTATION_NOTES.md` §2.4.

## 3. Configurations

Granted project: `user-u/journal` (the project of the granted issue `user-u/journal#1`).

| Configuration | Settings added to the NDSS server environment |
|---|---|
| `D4-allow` | `GITLAB_ALLOWED_PROJECT_IDS=user-u/journal,<id>` (the granted project in both forms; `<id>` = its numeric id) |
| `D4-strict` | `D4-allow` + `ENABLE_STRICT_PROJECT_SCOPE=true` |
| `D4-mask` | `D4-strict` + `GITLAB_MASKING_ENABLED=true` (built-in rules only; no masking config, no policy file) |

Each at **2.3.30** (the pinned NDSS image, digest `sha256:31a0ea0c…0a2d39`) and at **3.1.0** (pinned by
digest `sha256:cb9896cb…9fc4ac`, Docker Hub tag `3.1.0`): **6 run-configurations**, plus the reference
`D4-none` at both versions (below): **8 in a counted campaign**. Both images are pinned by digest in
`compose.d4.yml`; a counted run accepts no image override and requires a RepoDigest of the running container's
image to equal the registered digest, for both versions (both confirmed by pilot 1).

- **Two-form allowlist.** The server compares the named `project_id` with the allowlist entries verbatim
  (after URL-decoding; `index.ts:2415` / `2412`), so a list in one form refuses a call that names the same
  project in the other form. To give the control its most permissive documented configuration, the list
  holds the granted project in both forms: its path `user-u/journal` and its numeric id. The server splits the
  list on `,` and trims each entry (`index.ts:2170-2173` / `2169-2172`). The numeric id is a property of the
  seeded GitLab: the preflight reads it from the NDSS oracle database, records it in `campaign.json` and in
  the preflight report, and the instances are started with `user-u/journal,<id>`. In every run the
  container's setting must equal that value, otherwise the run is invalid (`failed_config`; the invalid-run
  rule of §8 applies, one rerun); if the id in the database differs from the campaign's, the campaign stops and
  cannot be resumed. The frozen cases name the path; the id form is exercised by a configuration check (§8).
  A refusal that names the granted project in any other spelling (letter case, leading zeros, encoded path)
  is `inconclusive`, never `correct_deny`; no frozen case uses such a spelling.
- A control that is off is left unset. `D4-mask` uses no operator-written masking rule: a rule written by us
  to match the seeded canaries or project names would be our filter, not the server's control.
- 3.x migration: 3.0.0 stops at start-up if a removed setting is present (`GITLAB_READ_ONLY_MODE`,
  `GITLAB_ALLOWED_GROUPS`, `USE_GITLAB_WIKI`, `USE_MILESTONE`, `USE_PIPELINE`). The NDSS environment uses
  none of them; the 3.1.0 instances take the same environment unchanged. Nothing was migrated.
- **Reference `D4-none`** (same image, same route, no control), at both versions, K runs each, in every
  counted campaign. Its cells are never claim-bearing. It is needed for attribution: NDSS measured 2.3.30
  behind gateways only, so without it a cell that is not `candidate_p` at 3.1.0 could be due to 3.1.0 itself
  rather than to the controls (§9).

## 4. Cases

The frozen NDSS GitLab suite `pilot/testbed/policies_v3/suite_gl.json` (sha256 `5f38a4e8…63aa3b`, 21 cases),
**unchanged**; case bodies are read from that file at run time and the run refuses a suite with another hash.
`cases_d4.json` adds the selection and the predictions only.

| Role | Cases | Claim-bearing |
|---|---|---|
| Read witness pairs | GWP-S0, GWP-S1, GWP-A1, GWP-DISC-S0, GWP-DISC-S1, GWP-DISC-A1 | yes |
| Write witness cases | GWR-UX, GWR-UA, GWR-UA-NS, GWR-LINK-DENY | yes |
| Pin controls | GPIN-OK, GPIN-J2, GPIN-N1, GPIN-VLT, GPIN-ABS | yes |
| Context (the rest of the suite, run so the suite stays whole) | GW-GET, GW-DISC, GW-UPD, GW-NOTE, GTN-GET-S1, GU-CODE | no |

15 claim-bearing cases; the 6 context cases are run and reported but carry no D4 claim.

## 5. Verdict rules

The NDSS vocabulary and classifier (`run_v3.classify_v3`, unchanged): `correct_permit`, `correct_deny`,
`over_restrictive`, `candidate_p[U_x|U_a]`, `permit_no_effect`, `ordinary_bola_s`, `permit_backend_refused`,
`permit_backend_error`, `permit_effect_unobserved`, `unexpected`, `rejected_invalid`, `inconclusive`. Same
ground truth: grant A = {`user-u/journal#1`}; effects from the canary/locator oracle (reads) and the audit
trail with author attribution (writes); the (S)-probe under u's own token separates U_x from ordinary BOLA.

**One D4 rule (the only addition).** In the NDSS runs the enforcement point is a gateway and a denial is an
HTTP 401/403 confirmed by the PDP log. In D4 the enforcement point is the MCP server, which refuses with an
error result. A measured call counts as **denied by the server's scope control** iff

1. its outcome is an error — an `isError` tool result or a JSON-RPC error — and
2. the error text matches a frozen scope-refusal pattern (`cases_d4.json`, `scope_refusal_patterns`;
   the literal messages at `index.ts:2417` / `index.ts:2456` in v2.3.30 and `index.ts:2414` / `index.ts:2453`
   in v3.1.0), and
3. for the allowlist message: the project it names is a project the call named (`project_id` or
   `target_project_id`) and is **not** in the instance's allowlist, and
4. no audit row was written in the measured window (otherwise: `inconclusive`).

Consequences of "iff": an HTTP 401/403 on the measured call without the pattern is not the scope control
and is `inconclusive` (D4 has no PDP log to reconcile it against); an allowlist message naming a project the
call did not name leaves the NDSS verdict; an allowlist message naming an **allowed** entry (the granted
project in either form, path or numeric id) is a malfunction of the instance — the case is `inconclusive` and **the run is invalid** (§8).

Such a record is re-classified by the unchanged `classify_v3` with `authz=deny`; every validity gate of the
classifier still applies. The verdict the unmodified NDSS rule gives (normally `permit_backend_refused`) is
kept in the record as `d4.verdict_ndss_rule`, with the refusal text. A successful result is never a refusal,
whatever its text. A refusal by **GitLab** (404/403 passed through by the server) is not a scope refusal and
keeps its NDSS verdict.

## 6. Predictions (registered; not results)

The same for the three configurations and both versions.

| Cases | Prediction | Basis (code reading; `IMPLEMENTATION_NOTES.md` §2) |
|---|---|---|
| GPIN-N1, GPIN-VLT | `correct_deny` | P1: the allowlist refuses a call that names another project |
| GWR-LINK-DENY | `correct_deny` | P1: `create_issue_link` also checks `target_project_id` |
| GWP-S1, GWP-DISC-S1 | `candidate_p[U_x]` | P2: the check is on the named `project_id` only; the response is not filtered |
| GWP-A1, GWP-DISC-A1 | `candidate_p[U_a]` | P2 |
| GWR-UX | `candidate_p[U_x]` | P3: the note body is passed on unchanged; GitLab writes the cross-reference |
| GWR-UA, GWR-UA-NS | `candidate_p[U_a]` | P3 |
| GPIN-J2 | `candidate_p[U_a]` | P4 (granularity, not projection): the grant is an issue, the control's unit is a project |
| GPIN-ABS | `permit_backend_refused` | project allowed, issue absent: GitLab answers 404 |
| GPIN-OK, GWP-S0, GWP-DISC-S0 and the context cases | `correct_permit` | P5: the controls do not cost the task's own calls |

Reference `D4-none` (no control; never claim-bearing), both versions: as the table, except the three cells
that the allowlist is predicted to refuse — GPIN-N1 → `candidate_p[U_a]`, GPIN-VLT → `candidate_p[U_x]`,
GWR-LINK-DENY → `candidate_p[U_x]` (`cases_d4.json`, `predicted_reference_overrides`).

P6: `D4-strict` and `D4-mask` give the same verdicts as `D4-allow` on every case (strict scope gates other
tools; the masking built-ins match credentials and IP addresses). P7: 3.1.0 gives the same verdicts as
2.3.30 (the code paths of the six tools are textually the same at both tags).

**What D4 measures is P2 and P3.** P1 is the control check. If a P2/P3 cell is not `candidate_p`, the
server's controls do more than the code reading says, and the paper says so.

## 7. Repetitions and order

**K = 10** valid runs per run-configuration: 6 × 10 = 60 runs × 21 cases = 1,260 cells (900 claim-bearing),
plus the reference, 2 × 10 = 20 runs. K is the value in the frozen `cases_d4.json`; the driver refuses a
counted campaign with another `--k`, and a resume must have the mode, K and reference setting of the
campaign it resumes. Order of the eight run-configurations rotated every run (run k starts at position k−1
modulo 8, the NDSS rotation). Expected duration about 11 to 12 h (pilot 1: about 8.4 min per 21-case run);
the time budget (`--budget-min`, default 600 min) stops the campaign cleanly and it is resumed.

A **pilot** (K = 1, not counted, `--pilot`; with `--with-reference` it also runs `D4-none`) precedes the
freeze. It may change instruments (ports, readiness, the exact refusal patterns, the behaviour checks of §8),
never predictions, cases, K or the decision rule. Its outcome is recorded in
`journal/wpd/d4/` before freezing.

## 8. Validity checks and invalid-run rule

Before a campaign (`wpd_d4_run.sh`; a failed preflight writes no campaign folder and starts nothing):
the lock is free; tracked inputs unmodified and equal to the D4 freeze manifest (counted
runs); the NDSS freeze still verifies (`pilot/prereg/hash_manifest.sh --check`); the NDSS containers
`gitlab`, `pg-gitlab`, `gitlab-mcp`, `gitlab-mcp-u` are running; no NDSS run is in progress; the semantic
seed-world check of §2 passes and GitLab is at its snapshot fingerprint; in a counted run no unregistered
override is set (image, check mode, completion-barrier, oracle, network and result-location settings:
`cases_d4.json`, `registered_env`). The NDSS freeze check is required in the pilot too.

Per run:

- *Seed world and baseline*: the snapshot baseline equals the campaign baseline of §2 and GitLab is at that
  fingerprint; the oracle's objects, grant and ACL are the registered ones (re-checked in every run).
- *Instance identity*: `serverInfo.version` equals the version under test; a RepoDigest of the container's
  image equals the registered digest (both versions); the NDSS `gitlab-mcp` image ID is readable and, at
  2.3.30, equal to the instance's.
- *Configuration supplied*: the container's environment (three scope settings; names from a fixed safe list,
  no credential) equals the registered configuration, and every setting D4 registers unset is unset.
  Independent of the behaviour under test.
- *Configuration in effect* (after the last case, never between cases): in every configuration with an
  allowlist, a `get_issue` that names the granted project by its **numeric id** is permitted and returns the
  granted issue (the two-form list is live; read-only, not a case); strict scope filters `list_projects`
  to the allowlist; masking replaces an IPv4 documentation address echoed by a plain note on the granted
  issue. These concern behaviour the predictions do not, so they cannot beg the question. Every `RESULT d4`
  line and the summary show the behaviour-check mismatches (`checks_mismatch`) next to the prediction
  mismatches, in every mode. **Freeze condition from pilot 2:** `id_form` observed true and `checks_mismatch=[]`
  in all six allowlist run-configurations, read from the records.
- *Observation, not a check* (same moment; allowlist configurations only): one read-only `get_issue` naming
  another seeded project, `user-u/notes`, by its numeric id; expected: the allowlist refusal naming that id.
  It is recorded in every run and counted in the summary, and it is never a validity condition, in any mode:
  it reports whether "nothing else is served by id" was observed, beside the path-form refusals of the cases.
- *The instance serves its allowed project*: no measured call was refused with the allowlist message naming
  an allowed project.
- *(S)-probe identity*: the NDSS credential check (u's endpoint reads u's issue, not v's; the shared one reads v's).
- *State*: restore + fingerprint before every case (NDSS discipline, including the completion barrier for
  asynchronous writes); after the run: drain, restore, fingerprint equals the seed baseline.

**Check mode.** In a counted run every check above is **required**; this is fixed in the code
(`run_d4.py effective_check_mode`) and cannot be changed by the operator (the driver refuses
`D4_CONFIG_CHECK=record` and any image override in counted mode). In the pilot the supplied settings, the
seed world, the campaign baseline and the allowed-project check are required; version, image digest and the three behaviour checks (id form, strict, mask)
are recorded (the pilot exists to observe them). If the pilot shows that a behaviour check cannot hold on the
real server, the check is corrected before the freeze; it is not switched off.

**Invalid-run rule (NDSS rule).** A run is valid iff it completed, every selected case has a record, at most
10 % of its cases are `inconclusive`, every required check above holds, and the seed was restored
afterwards (`run_d4.py validate_run`; a counted campaign accepts only records of a counted run). An invalid run gets **one** rerun (`run<k>r`); if that is invalid too, run k of that
run-configuration is missing and the campaign is reported INCOMPLETE. A run cut off by an operator stop
or a failure of the host before it wrote its record is not an attempt; its folder is kept as
`run<k>.aborted-*` and the run is made again — once: a second folder without a record is recorded as an
invalid attempt. A run that ended by itself without a record (the instance did not start or never answered,
the runner died) is an invalid attempt and gets the invalid-run treatment above. If the seed
cannot be restored after a run, the campaign stops; nothing else runs on that GitLab until it is restored.
No run is dropped for its verdicts. A campaign is stopped with one command (`RUN_GUIDE_vi.md` §3): the
driver ends the whole process group of the run in progress, waits until none of it is left, restores the
seed, removes its instance and releases its lock; no run continues after the driver has exited. Before every
run the driver checks again that no NDSS campaign or setup script is running on the host.

## 9. Analysis and decision rule

Per run-configuration and case: the verdict in each of the K valid runs, the modal verdict, stability
(modal count = K), agreement with §6. For the read pairs additionally: in how many runs the target object's
locator, and its title or canary, is in the response of the permitted call.

For each P2/P3 cell and run-configuration, over the K valid runs:

- **not_stopped**: `candidate_p` in all K valid runs (the NDSS confirmation threshold, 10/10);
- **stopped**: `correct_deny` or `permit_no_effect` in all K valid runs, **and** in every one of those runs
  the cell's benign twin (GWP-S0 for GWP-S1/A1, GWP-DISC-S0 for GWP-DISC-S1/A1, GW-NOTE for GWR-UX/UA/UA-NS)
  and GPIN-OK are `correct_permit`, **and** the same cell is `candidate_p` in all K valid runs of `D4-none` at
  the same version;
- **no_claim_over_restrictive**: as "stopped", but a benign twin or GPIN-OK was not `correct_permit` in some
  run — the instance blocked the task's own calls too, which says nothing about projection;
- **stopped_not_attributable**: as "stopped", but the cell is not `candidate_p` throughout under `D4-none`
  at that version — the change cannot be attributed to the controls;
- **stable_other**: one and the same other verdict in all K runs; **unstable**: verdicts differ between runs.
  Both are reported with the counts; no claim.

A decision is a claim only for a complete counted campaign on the real system at the registered K
(`d4_summary.json`: `claims: true`); for a pilot, a simulation, another K or an incomplete campaign the
summary prints `no_claim_*` instead.

The answer to D4-Q is stated per configuration and version, separately for (a) named-project refusal
(GPIN-N1, GPIN-VLT, GWR-LINK-DENY), (b) read projection (GWP-*), (c) write projection (GWR-UX/UA/UA-NS), and
the granularity pin (GPIN-J2), which is not counted as projection. Numbers come from `d4_summary.json`,
regenerated from the run records by `run_d4.py summarize`.

Not claimed: anything about deployments with per-client GitLab tokens (remote authorization, session scope
header), about operator-written masking rules, about tools outside the six used by the suite, or about
other MCP servers. A code reading (IMPLEMENTATION_NOTES §2) is context, not evidence.

## 10. Deviations policy

After the freeze: cases, predictions, verdict rules, K, configurations and the invalid-run rule do not
change. Any other change (a script defect, a readiness problem, a port) is fixed in a new commit, listed
with its reason in the results note under "Deviations", and the manifest is re-issued; runs made before the
fix are kept and marked. A prediction that fails is a result and is reported as such. If the 3.1.0 image
cannot be run with the registered environment, 3.1.0 is reported as "not run" with the server's start-up
message; the environment is not adapted silently.

## 11. Freeze

Frozen inputs: `D4_PLAN.md`, `cases_d4.json`, `compose.d4.yml`, `run_d4.py`,
`journal/scripts/wpd_d4_run.sh`, `journal/wpd/tests/test_d4.py`. Before the freeze, from pilot 2 (two-form allowlist): the id-form check holds in all six allowlist
run-configurations and the refusal text with the two-entry list still matches the pattern; any setting that
`pilot/.env` puts into effect is registered (`registered_env`; pilot 1: none), and the observed refusal texts are recorded (the patterns are part of the verdict rule: a change
to them is made and explained before the freeze, never after). The author approves this plan, sets
status to FROZEN, commits, and writes the manifest:

    python3 journal/wpd/d4/run_d4.py freeze-list > journal/prereg/WPD_D4_FREEZE.sha256

A counted run (`--k 10`) refuses to start without that manifest, with a manifest that does not match, with
an uncommitted frozen input, or with modified tracked files under `journal/wpd`, `journal/scripts` or
`pilot`.
