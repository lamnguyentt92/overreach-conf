# WP-D item D4 — implementation notes

Written 2026-11-27 with the build (journal release 0.2.0, WP-D D4). Status of everything here: built and
tested without Docker; **nothing has run on vm-c yet**. Plan: `D4_PLAN.md` (draft, not frozen).

## 1. Files

| File | Role |
|---|---|
| `journal/wpd/d4/D4_PLAN.md` | plan to freeze: question, configurations, cases, predictions, verdict rules, K, invalid-run rule, deviations |
| `journal/wpd/d4/cases_d4.json` | selection (by id) of the NDSS cases, configurations, ports, scope-refusal patterns, predictions |
| `journal/wpd/d4/compose.d4.yml` | compose project `oj-d4`: 8 server instances (2.3.30 and 3.1.0 × allow / strict / mask / none) on the NDSS GitLab network |
| `journal/wpd/d4/run_d4.py` | runner (stdlib): `run`, `simulate`, `summarize`, `validate`, `order`, `campaign`, `inputs`, `bundle`, `restore`, `ready`, `container-info`, `freeze-list` |
| `journal/scripts/wpd_d4_run.sh` | driver: `--simulate`, `--pilot`, `--k N`, `--resume DIR`, `--with-reference`, `--budget-min N` |
| `journal/wpd/tests/test_d4.py`, `d4_stub_runner.py` | 37 tests, no Docker; the stub is a test double for the driver tests |
| `journal/wpd/d4/RUN_GUIDE_vi.md` | operator guide for vm-c (Vietnamese) |

Nothing under `pilot/` was edited. `journal/VERSION`, `CHANGELOG.md`, `DECISIONS.md` were not touched (the
release owner bumps the version and adds the changelog entry). Nothing was committed.

## 2. What each scope control checks, in the server source

Read-only clone `/home/claude/scratch/wpd_survey/zereight-gitlab-mcp`, tags `v2.3.30` (`51bb445`) and
`v3.1.0` (`1a5fb6d`). No downloaded code was executed. Line numbers are of the file at that tag.

### 2.1 `GITLAB_ALLOWED_PROJECT_IDS` — the named project only

| What | v2.3.30 | v3.1.0 |
|---|---|---|
| env parsed: comma list, trimmed | `index.ts:2170-2173` | `index.ts:2169-2172` |
| effective list (session list if present, else env) | `server/gitlab-request-context.ts:190-199` | same file, `:190` |
| **the check**: `getEffectiveProjectId(projectId)` | `index.ts:2406-2447` | `index.ts:2403-2444` |
| comparison `allowedProjectIds.includes(projectId)` (verbatim string) | `index.ts:2415` | `index.ts:2412` |
| refusal text "Access denied: Project … is not in the allowed project list: …" | `index.ts:2417` | `index.ts:2414` |
| error class `ProjectAccessDeniedError` | `index.ts:2288` | `index.ts:2280` |
| turned into an `isError: true` tool result (not HTTP 403, not a JSON-RPC error) | `index.ts:1250-1272` | `index.ts:1248-1270` |

Where the six tools of the suite call the check — always on the **`project_id` argument**, while building
the request URL, before the request to GitLab:

| Tool (function) | v2.3.30 | v3.1.0 | Response handling |
|---|---|---|---|
| `get_issue` (`getIssue`) | `index.ts:2846` | `index.ts:2822` | GitLab JSON parsed and returned |
| `update_issue` (`updateIssue`) | `index.ts:2874` | `index.ts:2850` | body passed on as given |
| `list_issue_links` (`listIssueLinks`) | `index.ts:4933` | `index.ts:4925` | `z.array(GitLabIssueWithLinkDetailsSchema).parse(data)`: every linked issue is returned; the zod schema drops keys it does not declare (title, description, web_url, references are declared and kept; `schemas.ts`, same at both tags) — **no filter on the linked issues' `project_id`** |
| `create_issue_link` (`createIssueLink`) | source `index.ts:5088`, **target** `index.ts:5091` | `index.ts:5080`, `index.ts:5083` | the only tool of the six with a second checked argument (`target_project_id`; the GHSA-ffr3-5f57-gf93 fix) |
| `list_issue_discussions` (`listIssueDiscussions` → `listDiscussions`) | `index.ts:5285`, check at `index.ts:5213` | `index.ts:5277`, `index.ts:5205` | notes returned as GitLab sent them; note bodies not inspected |
| `create_issue_note` (`createIssueNote`) | `index.ts:5443` | `index.ts:5435` | `body` sent to GitLab unchanged; not parsed for references |

Dispatch (`case "<tool>"`): v2.3.30 `index.ts:11803, 12486, 12507, 12643, 12671, 12689`; v3.1.0
`index.ts:11826, 12482, 12503, 12639, 12667, 12685`. None adds a check or a filter.

So: the allowlist decides on the project a call **names**. An object of another project that GitLab resolves
inside a permitted call — a linked issue in `list_issue_links`, a locator in a system note, the target of a
reference in a note body — is not looked at. This is a reading of the source; whether it holds at run time is
what D4 measures (P2/P3).

Two properties that matter for the configuration:
- The comparison is verbatim after `decodeURIComponent`: an allowlist holding the numeric id does not admit a
  call that names the path, and the reverse. The frozen cases name the path, so the allowlist is
  `user-u/journal`.
- With exactly one allowed project, a call without `project_id` falls back to it (`index.ts:2410-2412` /
  `2407-2409`). No selected case omits `project_id`.

### 2.2 `ENABLE_STRICT_PROJECT_SCOPE` — refuses tools that cannot be scoped; filters project listings

| What | v2.3.30 | v3.1.0 |
|---|---|---|
| setting | `config.ts:195-196` | `config.ts:179-180` |
| `rejectIfStrictProjectScope(tool)` → `rejectIfProjectScopedDeployment` (plain `Error`: "… is not allowed while a project allowlist is in effect …") | `index.ts:2019-2023`, `2448-2459`, text `2456` | `index.ts:2027-2031`, `2445-2456`, text `2453` |
| `filterProjectsByAllowlist` (project listings; by id or path) | `index.ts:2030-2046`; used by `listProjects` at `7510` | `index.ts:2038-2054`; `7542` |
| `list_issues` / `list_merge_requests` without a project never fall back to the instance-wide endpoint | `index.ts:2665`, `2785` | `index.ts:2675`, `2761` |

Tools gated by `rejectIfStrictProjectScope`: code search, group members / merge requests / iterations,
events, orbit tools, and at 2.3.30 the todo tools; 3.x adds `list_namespaces`, `get_namespace`,
`verify_namespace`, `list_ci_catalog_resources` (and moves the todo tools out of `index.ts`). **None of the
six suite tools is gated**, and no strict-scope code path touches a tool result of theirs. 3.0.0's CI-lint
redaction with a `scope_note` (`index.ts:8284-8357` at v3.1.0) is the one place where the server redacts
content resolved from a project outside the allowlist; it is specific to `validate_ci_lint` /
`validate_project_ci_lint`.

### 2.3 `GITLAB_MASKING_ENABLED` — secret-pattern redaction, not scope

| What | v2.3.30 | v3.1.0 |
|---|---|---|
| setting | `config.ts:56-57` | `config.ts:55-56` |
| resolver built at start-up | `index.ts:775-780` | `index.ts:764-769` |
| applied to every tool result | `index.ts:924` | `index.ts:921` |
| built-in rules: `gitlab-token`, `ipv4`, `ipv6`, `jwt`, `pem-private-key`, `aws-access-key` | `masking/engine.ts:71` (rule ids at 73, 82, 89, 97, 109, 124) | `masking/engine.ts:76` (78, 87, 94, 102, 114, 129) |
| without `GITLAB_MASKING_POLICY_FILE` and without `./.gitlab-mcp-mask.json`: built-ins only | `masking/engine.ts:1046-1071` | `masking/engine.ts:1059-1084` |

Masking replaces text that matches credential or address patterns (plus operator rules from a config file), and has position-dependent rules for AWS secret fields and CI-variable records (`masking/engine.ts:321-536` at v3.1.0), which match nothing in an issue or a note.
It has no notion of project. The seeded canaries (`CANARY-<object>-<16 hex>`), titles (`pilot seed <object>`)
and locators match no built-in rule. The image copies only `build/`, `package.json` and the lock file into
`/app` (`Dockerfile`), so no `.gitlab-mcp-mask.json` is present: `D4-mask` runs the built-ins.

### 2.4 `X-GitLab-Allowed-Project-Ids` (session header) — same check, different deployment

Parsed by `parseProjectScopeHeader` (`server/request-helpers.ts:51-69`, both tags): comma list, compared
verbatim, may only narrow the environment allowlist. Read only when `ENABLE_DYNAMIC_PROJECT_SCOPE` is true
(`index.ts:15345` / `15236`), which start-up validation ties to `REMOTE_AUTHORIZATION=true` (v3.1.0
`index.ts:1632-1634`). The resulting list is returned by the same `getEffectiveAllowedProjectIds`, so it
feeds the check of §2.1. D4 does not run it: remote authorization means a GitLab token per client, not the
shared credential under study (`D4_PLAN.md` §2).

### 2.5 3.x migration

`removed-config.ts` at v3.1.0 (entries at lines 31, 37, 44, 51, 58) stops start-up for
`GITLAB_READ_ONLY_MODE`, `GITLAB_ALLOWED_GROUPS`, `USE_GITLAB_WIKI`, `USE_MILESTONE`, `USE_PIPELINE` (and
their CLI flags). The NDSS service uses `GITLAB_API_URL`, `GITLAB_PERSONAL_ACCESS_TOKEN`, `GITLAB_TOOLSETS`,
`STREAMABLE_HTTP`, `STREAMABLE_HTTP_AUTH_TOKEN`, `HOST`, `MCP_ALLOWED_HOSTS`; all still read at v3.1.0. The
3.1.0 start-up rule for Streamable HTTP with a server-side credential is met by
`STREAMABLE_HTTP_AUTH_TOKEN` (`index.ts:1556-1570`). **Nothing had to be migrated.**

## 3. Design choices

1. **NDSS runner reused unchanged, one rule wrapped around it.** `run_suite_v3` runs the cases with the D4
   instance as the "gateway"; setup calls go to NDSS `gitlab-mcp` (:8180), the (S)-probe to NDSS
   `gitlab-mcp-u` (:8183), as in `main_v3`. The NDSS runner calls a denial only an HTTP 401/403; the server
   refuses with an `isError` result, which the NDSS rule labels `permit_backend_refused`. `apply_scope_rule`
   re-classifies a record whose error text matches a frozen pattern with the unchanged `classify_v3`
   (`authz=deny`) and keeps the NDSS-rule verdict next to it (`d4.verdict_ndss_rule`). A refused call with an
   audit row in its window becomes `inconclusive`. No pilot function is modified or monkey-patched.
2. **Case bodies are never copied.** `cases_d4.json` lists ids; bodies come from the frozen suite, whose
   sha256 is checked at every start.
3. **Whole suite (21 cases), 15 claim-bearing.** The task names the GWP read/write witness cases and the pin
   controls; the six remaining cases are run as context so the suite and its order stay as frozen. To drop
   them, delete their entries in `cases_d4.json` before the freeze (the runner follows the file).
4. **One instance per run.** The driver starts the instance of the current run and removes it afterwards
   (8 GB host next to GitLab); `docker compose down` is never used.
5. **Configuration evidence in two layers.** Supplied: `docker inspect` reduced to a fixed list of
   non-credential names (`container.json`), compared with the registered settings; image RepoDigest against
   the registered digest. In effect: `list_projects` filtered (strict), an IPv4 documentation address masked
   in a note echo (mask) — behaviour the predictions do not concern. Counted runs require all of them (fixed
   in code); the pilot requires the supplied settings and records the rest.
6. **Seed discipline.** Per case: the NDSS restore + fingerprint + completion barrier. Per run: drain,
   restore, fingerprint = baseline inside `run_d4.py`; the driver checks again and stops the campaign if the
   seed is not back.
7. **Reference `D4-none`** (not in the design brief): same route without controls; part of every counted
   campaign since the review (attribution at 3.1.0), never claim-bearing.
8. **Simulation.** `simulate` puts a toy scope-controlled server (encoding §2) in front of the NDSS toy
   GitLab (`sim_gl.World`) and runs the real runner, oracle functions, scope rule, validity rule and summary.
   Eight planted faults must be caught (a server that filters links, no allowlist, masking off, strict off,
   wrong version, an instance that refuses everything, an HTTP 403, a wrong image). The toy encodes the predictions' own basis: it checks the pipeline, it is not evidence.
9. **Naming.** The brief asks for `journal/wpd/`, `journal/scripts/`, compose project `oj-d4`, results under
   `journal/results/wpd_d4/`; `WPD_PLAN_DRAFT.md` says `oj-d-*` and `journal/results/wp-d/`. The brief was
   followed.

## 4. Unverified — each is configurable or recorded, none is assumed in a verdict

| Item | Why unverified | Handling |
|---|---|---|
| 3.1.0 image digest `sha256:cb9896cb…9fc4ac` | from the Docker Hub API (2026-11-27), not pulled; the same API returns the NDSS digest for tag 2.3.30, which supports the method | pilot records RepoDigests and compares (recorded); confirm or correct the digest in `cases_d4.json` + `compose.d4.yml` before the freeze; a counted run requires the match and accepts no override |
| `serverInfo.version` equals the package version | read in source (`server/version.ts`), not observed | pilot records it; counted mode requires it |
| 3.1.0 starts with the NDSS environment | source reading only | a start-up failure is an invalid run with `server.log`; plan §10 forbids silent adaptation |
| NDSS network name `overreach-gl_gl` | compose default naming (the reviewer confirmed it is what `compose.gl.yml` produces); not seen on vm-c | `D4_GL_NETWORK` overrides; the driver checks it exists |
| Ports 8291–8298 free on vm-c | not checked | change in `cases_d4.json` **and** `compose.d4.yml` together (a test compares them) |
| `list_projects {}` lists all three seeded projects for `svc-mcp` without strict scope | GitLab default listing for a member not observed here | recorded in the pilot, required in a counted run; if the pilot shows the check itself is wrong, it is corrected before the freeze |
| A plain note echoes its body, and the `ipv4` rule masks `192.0.2.77` in a JSON result | source reading | same |
| Exact refusal text at run time (a recovery hint may be appended) | source reading | patterns are searched, not anchored; a refusal that matches no pattern stays `permit_backend_refused` under the NDSS rule and shows as a prediction mismatch in the pilot |
| GitLab's answer for the absent issue (GPIN-ABS) through the server | not observed on this route | prediction `permit_backend_refused`; a different verdict is reported |
| Run time (about 5 min per run) | taken from the NDSS campaign log | `--budget-min`, `--resume` |
| `pytest` and PyYAML on vm-c | not checked | the compose test skips without PyYAML; the guide marks the test step optional |

## 5. TODO

1. **vm-c pilot** (`--pilot --with-reference`), then write its outcome here: versions, RepoDigests, both
   behaviour checks at both versions, refusal texts, run time, and every `# setting in effect` line of the log
   (a setting that `pilot/.env` puts into effect must be registered in `cases_d4.json` `registered_env` before
   the freeze, or a counted run refuses to start).
2. **Author**: approve `D4_PLAN.md` (in particular: whole suite vs the 15 claim-bearing cases; the D4
   scope-refusal rule; the allowlist in path form; the decision rule with its benign-twin and reference
   conditions), set it FROZEN, commit, write `journal/prereg/WPD_D4_FREEZE.sha256` (`run_d4.py freeze-list`).
3. **Release owner**: `journal/VERSION`, `CHANGELOG.md`, a `DECISIONS.md` line for D4 (not done here by rule).
4. A refusal is shown by the server's own error text plus an empty audit window; for reads there is no
   independent witness that no request reached GitLab (the NDSS runs had the PDP log). If a reviewer asks:
   GitLab's `api_json.log` for the run window could serve; not built.
5. Analysis script for the paper table and an independent re-analysis: after the counted run
   (`d4_summary.json` is the regenerable source for now).
6. Not covered by D4 and left to other items: a per-client-token deployment with the session header;
   operator-written masking rules; the 3.x `scope_note` redaction pattern as a design reference for WP-A.
7. A local side effect of this build: one earlier `pytest` call from `pilot/harness` refreshed two
   git-ignored cache files (`pilot/harness/.pytest_cache/v/cache/{nodeids,lastfailed}`); no tracked file
   changed and the NDSS freeze check passes (176 files).

## 6. Response to review (`REVIEW_D4.md`, verdict FAIL: 1 blocker, 5 major, 11 minor)

Each finding was checked against the code before it was changed; all seventeen were confirmed. Line numbers
are of the files after the fixes (`run_d4.py` = `journal/wpd/d4/run_d4.py`, `driver` =
`journal/scripts/wpd_d4_run.sh`, `tests` = `journal/wpd/tests/test_d4.py`). Still nothing has run on vm-c.

| ID | Status | What was done |
|---|---|---|
| B1 | **fixed** | Confirmed: the loop read its work list from the same stdin its children inherited. Now the order is read into an array before the loop (`driver:257`, `mapfile -t ORDER`), the live driver's own stdin is `/dev/null` (`driver:105`), and every run is a separate process started with `</dev/null` (`driver:238`; `driver:35` inside it). Test: the stand-in `docker` reads stdin on `compose exec` and the runner double makes such a call in every run; all six run-configurations run (`tests:535`). |
| M1 | **fixed** | (a) `rule_outcome` (`run_d4.py:839`): `stopped` only if, in every valid run, the cell's benign twin (`benign_twin` in `cases_d4.json`) and GPIN-OK are `correct_permit`; otherwise `no_claim_over_restrictive`. (b) `apply_scope_rule` (`run_d4.py:188`): the allowlist message must name a project the call named; a refusal of an allowed project is `inconclusive` with `granted_project_refused`, and the run is `failed_config` (`run_d4.py:505`) and invalid in `validate_run`. Plan §5, §8, §9. Tests: simulated instance that refuses everything (`refuse-all`, `tests:211`), `tests:130`, `tests:335`. |
| M2 | **fixed** | Counted mode forces `require` in the runner (`effective_check_mode`, `run_d4.py:372`, applied at `:389`); the driver refuses `D4_CONFIG_CHECK=record` in counted mode (`driver:181`). `validate_run` (`run_d4.py:518`) fails a run whose container, version or behaviour check failed when its mode is `require`, and a counted record must have mode `require`. Plan §8 "Check mode". Tests `tests:230`, `tests:296`, `tests:614`. Not done as suggested: the mode is not a field of `cases_d4.json`; it is fixed in the frozen `run_d4.py`, which leaves no value to set wrongly. |
| M3 | **fixed** | Confirmed both parts (INT ignored under `( nohup … & )`; TERM killed the subshell and orphaned the run). Each run is now its own process group (`setsid`, `driver:238`); the driver traps INT and TERM (`driver:158`), kills the group, waits until no process of it is left (`stop_current`, `driver:139`), restores the seed, removes its instance, releases the lock, bundles (`on_stop`, `driver:149`). One documented stop command using the pid in the lock folder (`RUN_GUIDE_vi.md:121`). Test launches the driver exactly as the guide does, stops it with the guide's command and with `pkill -TERM -f`, and asserts the run's process is gone when the driver has exited (`tests:632`). |
| M4 | **fixed** | Compose pins both images by digest and no longer reads `GITLAB_MCP_IMAGE` (`compose.d4.yml:43`, `:50`). `check_container` (`run_d4.py:245`) requires a RepoDigest equal to the registered digest for both versions, fails when either image id is unreadable, and fails on an override. The driver refuses `D4_MCP_IMAGE_*` in counted mode, logs every override in any mode (`driver:168-178`), and aborts if the NDSS image id cannot be read (`driver:230`). Tests `tests:270`, `tests:614`, fault `wrong-image`. Open: the 3.1.0 digest is still the Docker Hub API value; the pilot records the RepoDigests and it is confirmed before the freeze (TODO 1). |
| M5 | **fixed** | K comes from `cases_d4.json`: `campaign` (`run_d4.py:997`) refuses a counted `--k` other than the registered K and a resume whose mode, K or reference setting differs (`OUT/campaign.json`); the driver calls it before anything else (`driver:114`). `summarize` gives a decision only for a complete counted real_system campaign at the registered K (`run_d4.py:871`). Tests `tests:390`, `tests:335`, `tests:614`, `tests:583`. |
| m1 | **fixed** | `validate_run(..., mode)` rejects a record of another mode; a counted campaign accepts only `counted` + `real_system` + `require` records (`run_d4.py:529-535`); cross-mode resume refused by the campaign marker. |
| m2 | **fixed** | `apply_scope_rule`: `authz == "deny"` (HTTP 401/403) without a pattern → `inconclusive` (`run_d4.py:206`). Test with a simulated 403 (`http-403`). |
| m3 | **fixed** | The busy check matches every NDSS campaign and setup script and any `overreach_pilot.` module (`driver:197`) and runs at start and before every run and rerun (`driver:226`, `:270`, `:279`). |
| m4 | **fixed; baseline part superseded by §7 N1** | (first-round state) `world_check` (`run_d4.py:334`): the oracle's objects, grant and u's ACL must equal the registered NDSS ones; the baseline must equal the registered one and the one in the NDSS campaign's run records when present (`ndss_record_baselines`, `run_d4.py:354`); otherwise `failed_preflight`. The NDSS baseline value is not in the repository (raw run records are on vm-c only): `ndss_seed.snapshot_baseline` is `null` and a counted run refuses to start until it is set from the pilot. Plan §2. |
| m5 | **fixed** | `D4-none` is part of every counted campaign (`run_configs`, `run_d4.py:117`; `driver:84`), its cells are never claim-bearing, and `stopped` needs the same cell `candidate_p` under `D4-none` at that version, else `stopped_not_attributable` (`run_d4.py:931`). Plan §3, §7, §9. |
| m6 | **fixed** | Guide: the simulate step writes to a file and the chain stops on FAIL (`RUN_GUIDE_vi.md:23`); the NDSS `up` uses `--no-recreate` (`:25`, `:94`). The driver's own `up` names one service with `--no-deps` (`driver:42`). |
| m7 | **fixed** | `snapshot_inputs` (`run_d4.py:1037`) copies the six frozen inputs into `OUT/inputs/` with sha256, tracked/untracked, commit, `git status --porcelain --untracked-files=all`, NDSS container image ids, barrier and override environment; run records carry `git_status_inputs` and `barrier_env`. The scrub leaves `inputs/` byte-exact (`scrub`, `run_d4.py:1073`). |
| m8 | **fixed** | A campaign folder must be directly under the results root and a resume folder must hold `campaign.json` (`run_d4.py:1006`, `:1018`); `bundle` refuses a folder that is not a result folder. Test resumes into a foreign folder and checks nothing was written there (`tests:583`). |
| m9 | **fixed** | `MUST_BE_UNSET` (`run_d4.py:59`) adds the masking workspace dir, compact-result and list-summary settings, permission mode, denied-tools regex and `GITLAB_TOOLS`; all are in the recorded safe list. |
| m10 | **fixed** | `stable_other` vs `unstable` (`run_d4.py:862`). |
| m11 | **fixed** | (a), (b) wording corrected in §2.1 and §2.3. (c) docstring corrected. (d) `expect.allowlist` removed. (e) a JSON-RPC-error refusal on a write is `inconclusive` (no completion barrier ran). (f) the early-return paths scrub the run folder (`driver:43`, `:45`). (g) the final seed check decides the exit (`driver:291-294`). |

Reviewer's remark on the plan (refusal patterns are part of the verdict rule): the plan now says that the
pilot's observed refusal texts and any pattern change are written down before the freeze (§7, §11).

Behaviour that changed for the operator: a counted campaign has 8 run-configurations (80 runs, about 7 h);
`--k` must be 10; the pilot in the guide runs `--with-reference`; a GitLab that is not in the NDSS seed world
is refused; stopping is `kill -TERM "$(cat journal/results/wpd_d4/.lock/pid)"`.

## 7. Response to recheck (`RECHECK_D4.md`, verdict WARN: 1 major, 12 minor)

All thirteen new findings were checked against the code and confirmed; all are fixed. `run_d4.py`, `driver`,
`tests`, `guide` as in §6; names are given instead of line numbers where a block moved. §6 describes the state
after the first round: where it mentions `ndss_seed.snapshot_baseline` or the NDSS run records (rows M2-context,
m4, TODO), this section supersedes it.

| ID | Status | What was done |
|---|---|---|
| N1 | **fixed** | Confirmed: the fingerprint is an md5 over table rows, so a registered or recorded NDSS hash can never be matched after any `snap.take()`. Removed: `ndss_seed.snapshot_baseline`, the comparison with `pilot/results/gl/*/run_v3.json`, and the counted "null baseline" refusal. New: (a) a semantic seed-world check in the driver's preflight (`run_d4.py preflight_live`): registered objects / grant / u's ACL (`world_check`), the NDSS `acl_verify_gl.verify` with u's and v's own tokens, the NDSS credential check (memberships as seen through both NDSS endpoints), no link on the tracked issue, snapshot schema preflight, fingerprint = baseline; all NDSS functions imported read-only. (b) the snapshot baseline observed there is written to `campaign.json` as the campaign baseline; every run gets it (`--campaign-baseline`) and ends `failed_baseline` (exit 8) if the testbed's baseline differs, on which the driver stops the campaign; a resume with another baseline is refused; `validate_run` rejects a record of another baseline. **Deviation from the wording of the instruction, to be confirmed:** the baseline is *read* (`snap.baseline()`), not *taken* — D4 never calls `snap.take()`, because that would replace the NDSS testbed's own snapshot. Plan §2, §8; guide §3 (remedy: NDSS `gl_setup.sh`, then a new D4 campaign). Tests: `test_seed_world_check_is_semantic`, `test_campaign_baseline_binds_every_run`, `test_campaign_marker_enforces_k_mode_and_location`, `test_driver_preflight_failure_and_attempts_without_record`. |
| N2 | **fixed** | The driver removes a lock whose `pid` names a process that no longer exists and says so; a lock held by a live process, or without a pid file, is refused. Guide row corrected (`rm -f …/.lock/pid && rmdir …/.lock` only for a lock without pid). Test `test_driver_lock_and_interrupt`. |
| N3 | **fixed** | `campaign.json` stores the campaign's flags (`resume_flags`); the RESULT line prints the full command from it (`run_d4.py resume_command`, `campaign --print-resume`). Test runs the printed command for a pilot with reference. |
| N4 | **fixed** | The seed-check line is written with the log function: once in `== checks` and once after `== summary`, both in the `.out` file; guide sample and text corrected. Tested for position. |
| N5 | **fixed** | Seed-world check and baseline are in the driver's preflight (`driver` section "live", steps 1–4 and `== checks`); each run still re-checks world and baseline. |
| N6 | **fixed** | Order is now: lock → resolve and verify the campaign folder without writing (`campaign --dry-run`) → all checks, their files in a temporary folder → only then `campaign.json`, the log, `preflight/`. A failed preflight prints one `RESULT wpd_d4: ABORTED … (preflight: no campaign folder written, nothing started)` line, bundles nothing and starts nothing. Tests assert the results folder is empty after each kind of preflight failure and unchanged for a locked-out driver. |
| N7 | **fixed** | `env_check` (`run_d4.py`): in a counted run each of `PILOT_GL_QUIET/TIMEOUT/POLL/WITNESS/WITNESS_BUSY/PG`, `GITLAB_URL`, `GL_SVC`, `GL_U`, `D4_GL_NETWORK`, `D4_RESULTS_ROOT` must be unset or equal to the value registered in `cases_d4.json` (`registered_env`, empty now), whether it comes from the shell or from `pilot/.env`; the pilot allows and logs them (`# setting in effect …`). Image and check-mode overrides stay refused in counted mode. Open by nature: if `pilot/.env` on vm-c sets one of them (the NDSS campaign may have used a barrier window from gate j), it is registered before the freeze (TODO 1). |
| N8 | **fixed** | `validate_run`: the record's version, config and run index must equal its folder, its cases hash the current `cases_d4.json`, its case records its case list, and its campaign baseline the campaign's; a resume across a changed `cases_d4.json` is refused. Test `test_validate_run_and_rerun_selection`. |
| N9 | **fixed** | `export PYTHONDONTWRITEBYTECODE=1` at the top of the driver (covers the scrub and every other Python it starts). |
| N10 | **fixed** | (a) plan and cases file both "DRAFT r2". (b) the `D4-none` predictions are in plan §6. (c) the NDSS freeze check stops a pilot too (driver and plan §8). |
| N11 | **fixed** | Added `gl_capture.sh`, `exp2_capture.py`, `seed_gitlab_min.sh`, `g4_world.py`, `g10_world.py`; the pattern is anchored to a `bash` / `sh` / `python` command line, so a viewer or an editor showing such a file does not match. |
| N12 | **fixed** | `restore` loads `pilot/.env` and `pilot/secrets/tokens.env` itself when the variables are not set (`load_ndss_env`; values never printed, existing variables never overwritten), so the command the driver prints works from a plain shell. Test `test_registered_env_and_ndss_env_loading`. |
| N13 | **fixed** | A run that ends by itself without a record gets an invalid attempt record (`attempt-record`, status `failed_start`) and so the one rerun, no more. A folder cut off without a record (operator stop, host failure) is set aside and retried once; the second such folder is recorded invalid (`failed_no_record`). Plan §8 reworded. Tested both paths. |

Verification of this round: `python3 -m pytest -q journal/wpd/tests` 37 passed; `wpd_d4_run.sh --simulate`
SIMULATED PASS; NDSS freeze check OK (176 files). Not run: Docker, the server, vm-c. Two things only the pilot
can show remain as before: real `docker compose` under SIGTERM and the real refusal texts; and `preflight_live`
(the NDSS ACL verification and credential check against the live GitLab) has no test here — its first run is
the pilot's preflight, which writes and starts nothing if it fails.

## 8. Barrier settings (checked 2026-11-27)
The NDSS GitLab campaign ran with the default barrier quiet window, `PILOT_GL_QUIET=6`: gate j measured p99
0.37–2.51 s and confirmed 6 s (`pilot/prereg/FREEZE.md:325`). vm-c's `pilot/.env` sets no `PILOT_GL_*` value.
D4 therefore runs with the same default and registers no barrier override.

## 9. Pilot 1 and the two-form allowlist (2026-11-27)

**Pilot 1** (vm-b, fresh VM with the NDSS GitLab testbed from `gl_setup.sh`; commit `905ea39`; bundle read at
`/home/claude/scratch/pilot_d4_1/x/20261127T110917Z-pilot/`; path-only allowlist; not counted). What I read in
the bundle: 8/8 run-configurations valid, `mismatch=[]` in each, seed restored; RepoDigests equal both pins
(3.1.0 `sha256:cb9896cb…9fc4ac` confirmed); `serverInfo.version` `2.3.30` / `3.1.0`; strict and mask checks as
expected; refusal text `Access denied: Project user-v/vault is not in the allowed project list: user-u/journal`;
barrier quiet window 6.0 s with no `PILOT_GL_*` set and nothing in `registered_env`; 8 runs in 67 min (about
8.4 min per run, so a counted campaign of 80 runs is about 11 to 12 h, not 7). This closes these rows of §4:
3.1.0 digest, `serverInfo.version`, 3.1.0 starts with the NDSS environment, network name, ports, both behaviour
checks, refusal text, GPIN-ABS verdict, run time. The semantic preflight (§7 N1) also ran for the first time
and passed.

**Author's decisions** (`journal/DECISIONS.md`, last row) implemented:

| Item | Where |
|---|---|
| Allowlist in both forms `user-u/journal,<id>` | `cases_d4.json` (`{granted_project_id}` placeholder in the three allowlist configurations); `run_d4.py` `config_env`, `allowlist`; `compose.d4.yml` anchor `x-d4-allowlist` with `${D4_GRANTED_PROJECT_ID:?…}` |
| Server-side parsing checked | `index.ts:2170-2173` (v2.3.30) and `:2169-2172` (v3.1.0): `split(",")`, `trim()`, empty entries dropped; comparison `allowedProjectIds.includes(projectId)` at `:2415` / `:2412`; the refusal message joins the entries with `", "` (`:2417` / `:2414`) |
| Numeric id read at preflight | `granted_project_id_live` (the NDSS oracle's read-only psql, the same lookup `oracle_gl.ref_context` uses); in `preflight.json` and `campaign.json` (`granted_project_id`, `allowed_project_ids`); driver exports `D4_GRANTED_PROJECT_ID` and logs the list |
| Id bound to the campaign | each run compares the id in the database with the campaign's (`failed_baseline`, exit 8: the campaign stops); a resume with another id is refused; `validate_run` rejects a record with another id. This holds in every mode, so also for counted runs |
| Env check against the registered value | `check_container(..., project_id)`: the container's `GITLAB_ALLOWED_PROJECT_IDS` must equal `user-u/journal,<campaign id>` exactly |
| Scope-refusal pattern | unchanged regex: it captures the refused project and stops before the list, so the two-entry list matches. The rule's "allowed" set is now both entries: a refusal naming the path **or** the numeric id of the granted project is `inconclusive` and makes the run invalid; the refused project must still be one the call named |
| Check that the id form is live | `behaviour_checks` `id_form`: `get_issue` with `project_id=<id>`, `issue_iid=1` must execute and return the granted issue's seeded title; in D4-allow / D4-strict / D4-mask only; recorded in a pilot, required in a counted run (`validate_run` demands the entry) |

Simulation: the toy server resolves the numeric id as GitLab does; new planted fault `id-form-off` (instance
started with the path only) is caught by the `id_form` check. Tests: 38 passed; `--simulate` SIMULATED PASS.

Not verified until pilot 2: the real server's behaviour with a two-entry list (refusal text with `, <id>`
appended; `get_issue` by numeric id; `list_projects` under strict scope with both entries). One thing to know:
with two entries, a call that omits `project_id` gets "Multiple projects allowed … Please specify a project
ID" (`index.ts:2422-2427` at v2.3.30) instead of falling back to the single entry; no case and no check omits
`project_id`.

Left for the release owner / freeze: plan status r3 → FROZEN after pilot 2, then
`run_d4.py freeze-list > journal/prereg/WPD_D4_FREEZE.sha256`.

## 10. Response to the r3 recheck (`RECHECK_D4_R3.md`, WARN) — plan and cases file now r4

Each item was confirmed in the code first. R3-8 (the report file untracked) was already closed by commit `95bb66b`.

| ID | Status | What was done |
|---|---|---|
| R3-1 | **fixed** | Every `RESULT d4 …` line prints `checks_mismatch=[…]` (the behaviour-check mismatches) next to `mismatch=[…]` (`run_d4.py` `execute_run.finish`); `D4_SUMMARY.txt` and `d4_summary.json` carry, per run-configuration, the runs with a mismatch per check and the observed values (`behaviour_check_mismatch_runs`, `behaviour_checks_observed`). Guide §0b and §1 state the expected `checks_mismatch=[]` and that a pilot run with a mismatch is still `valid`. Plan §8 states the freeze condition from pilot 2 (id form true, no check mismatch, in all six). The mode of the pilot was not changed: pilot 2 was already running with `ed92e27`, whose lines do not show `checks_mismatch`; for that bundle the values are read from `config_checks` in each `run.json`. |
| R3-2 | **done as an observation** | `behaviour_checks`: in allow / strict / mask runs one `get_issue` with the numeric id of `user-u/notes` (`cases_d4.json` `observation_project`; id read from the oracle database per run). Recorded as `config_checks.observation_other_id` (`observed_refused`, refusal text's project, `served_other_issue`); never in `mismatch`, never looked at by `validate_run`, in any mode; counted in the summary. Tested with a planted instance that serves any numeric id: run valid, observation false, shown in the summary. |
| R3-3 | **fixed** | `cmd_run` catches a failed id lookup and the run ends `failed_preflight` with the reason in `run.json` (`preflight_error`). |
| R3-4 | **fixed** | `project_id_live`: `AND n.parent_id IS NULL`. Not observed on a live database yet (the `namespaces.parent_id` column is GitLab's; the first live use is the next preflight, which fails closed and writes nothing if the query is wrong). |
| R3-5 | **fixed** | Plan §3: a container setting that differs is an invalid run (`failed_config`, one rerun); only a changed id in the database stops the campaign. Plan §8: three behaviour checks. Guide: the required checks include the id form; "vm-c" replaced by the testbed VM / vm-b in the guide, the plan and the driver header (the plan keeps one mention: D4 does not run on vm-c). |
| R3-6 | **fixed** | `campaign.json` stores `budget_min`; the printed resume command carries `--budget-min N` when it is not the default 600. |
| R3-7 | **fixed** | A refusal naming the granted project in another spelling (letter case, leading zeros, encoded or slash-wrapped path; `_loose_project`) is `inconclusive` (`granted_project_other_spelling`); unlike a refusal of a literal allowlist entry it does not make the run invalid, because the server's verbatim comparison is behaving as written. |

Checked after this round: `python3 -m pytest -q journal/wpd/tests` 38 passed; `wpd_d4_run.sh --simulate` SIMULATED
PASS; NDSS freeze check OK. Consequence for the operator: `cases_d4.json` and the frozen inputs changed after
`ed92e27`, so pilot 2's campaign folder cannot be resumed with the new code (a finished pilot needs no resume),
and the freeze manifest must be written from the commit that contains this round.
