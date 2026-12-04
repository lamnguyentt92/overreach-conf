# Re-check: WP-C Stuga build after the fix round

Verifier: fresh (did not write or review this code). Date: 2026-11-27. This file is the only file written in the
repository. No Docker and no downloaded code was run; every statement about Stuga is a reading of its source
(commit 5f01726). Scratch scripts are under `/home/claude/scratch/recheck_wpc/` (`t1.py`, `t2.py`).

Disclosure: one row of IMPLEMENTATION_NOTES §7 (F-13) appeared in a `grep` for version strings before my checks
were finished. I read the rest of §7 only afterwards.

## Verdict: WARN

The blocker (F-01) and the six majors are closed or decided; 14 findings are fixed, 5 partly fixed, none is
open. The K=1 pilot can run: it is not counted, and every path I tried fails closed.

Two new major findings must be settled **before the case list is frozen**, because both concern which rows may be
counted as `candidate_p`:

- **N-01**: the control SR4-A is classified `candidate_p` in every K-user and K-scope read run, against the
  author's decision that it is never counted as agent-scope projection.
- **N-02**: SR5 under the shared key is flagged claim-bearing for C-WPC-1, but the harness's own attribution
  step classifies it `ordinary_bola_s` (the effect reproduces under `u`'s own key). Needs the author's decision.

Before the pilot: bump `journal/VERSION`, add the changelog entry (F-13) and commit `journal/wpc` and
`journal/scripts` (N-08), otherwise the pilot bundle names release 0.1.0 and a commit that does not hold the code.

I found no path that leaks a key, writes outside compose project `oj-c-stuga` and `journal/results/wpc_stuga/`
(plus `journal/secrets/`, as stated), or modifies `pilot/`.

Paths: `wpc/…` = `journal/wpc/…`; `stuga:` = `/home/claude/scratch/wpc_survey/stuga-dev_stuga/`.

## 1. Coverage of the review findings

| ID | Status | Evidence |
|---|---|---|
| F-01 | fixed | `wpc/stuga/adapter.py:174-204` clears the stamps, confirms all NULL, probes through the gateway, passes only when exactly the mode's key is stamped; `wpc/stuga/db.py:110` is the single write; `wpc/runner.py:387-391` has no fallback. Source agrees: the stamp is awaited on every authenticated request, by key id, with no cache (`stuga:services/node/src/auth/context.ts:229`, `stuga:packages/db/src/agents.ts:148-153`); `/mcp` goes through the same path (`context.ts:451`). Scratch `t1.py`: key used seconds before, check passes with `stamped: ['s']`; gateway holding `u`'s key asked as K-shared ends `failed_credcheck`, 0 records. |
| F-02 | fixed | `wpc/pdp.py:156-167` (ToolHive: a decision needs a Cedar evaluation that agrees with the audit outcome), `:221-228` (agentgateway: `authorizationResult` required; CEL allow + 401/403 gives none), `:252-255` (witness needs `pdp_input_seen` on both). Tests `test_witness.py:126,147,173` pass. |
| F-03 | fixed | `wpc/stuga/seed.py:138-144` puts the title in the leading heading; `:337-357` and `:308-327` fail the seed when a stored title differs. Matches `stuga:services/node/src/documents/create.ts:252-253` and `stuga:packages/protocol/src/text/markdown-import.ts:258-275`. |
| F-04 | fixed | `wpc/stuga/seed.py:253` waits before trashing; `wpc/stuga/state.py:132-150` quiesce inside every `apply`; `wpc/runner.py:373-384,422-424` (reference bound to the seed, written only by a completed run). Scratch: a reference of another seed gives `failed_state … stale baseline reference` and the file is left alone. Reset is in the guide §7. |
| F-05 | fixed | `wpc/runner.py:182-194`. Scratch: second `pre_write` raises; W1/N_link is `invalid`, `not_executed`, no undo; the gateway trace holds 2 calls, not 3; fingerprint unchanged. |
| F-06 | partly fixed | `wpc/runner.py:122-132`: a backend error is now `error` and `prediction_met` is `None` for it (`:267-269`). Not done: positive evidence is recorded (`:266`) but not required. Scratch `t2.py`: with a response that shows no seeded object, five violating rows are `removed`, `positive_evidence: False`, `prediction_met: True`. The notes state this as a deliberate deviation. |
| F-07 | fixed (author's decision) | See section 2. |
| F-08 | partly fixed | `wpc/pdp.py:124-137,177-182,234-241`. An agentgateway record with another correlation id is rejected. Residual, scratch `t2.py`: a ToolHive record of a denied call carries no binding evidence (`bound_to_call: None`, status `ok`); an allowed call with the same response as the previous identical call is `bound_to_call: True`. Whether real agentgateway CEL state shows the User-Agent is unverified. Low likelihood, as in the review. |
| F-09 | fixed | Key files 0600 (`wpc/stuga/seed.py:103-110`), `umask 077` (`scripts/wpc_run.sh:76`), docstring corrected. Caveat: the agentgateway user change, see section 3. |
| F-10 | fixed | `wpc/stuga/derive_policies.py:40-47` and the byte reads and writes in `derive`. Scratch: CRLF kept, both hashes equal `sha256sum`, only `{{J_DOC_ID}}` replaced; lower-case, spaced, unknown and misplaced placeholders refused. |
| F-11 | fixed | `wpc/freeze.py:26-61`; `scripts/wpc_run.sh:24,122-128,218-223`. Not covered by the override list: `DOCKER_HOST`, `DOCKER_CONTEXT` (operator's own choice; note only). |
| F-12 | fixed | `scripts/wpc_run.sh:195-205` (signature of kind, K, writes, inputs, seed, deployed policies), `:308-310` (writes only after every read run). |
| F-13 | partly fixed | Code reads `journal/VERSION` (`wpc/__init__.py:10-18`); no `0.2.0` left in code or compose. `journal/VERSION` is still `0.1.0` and `CHANGELOG.md` has no entry: left to the coordinator, must be done before the pilot. |
| F-14 | fixed | `scripts/wpc_run.sh:167-171`. |
| F-15 | fixed | `wpc/stuga/seed.py:323` (live cross-check while every page is live), `:389-411` (owner, scope, revoked, expired, access; remaining queries executed); `wpc/runner.py:195-198`. |
| F-16 | fixed | `scripts/wpc_run.sh:208-222`; `wpc/runner.py:466,475`. |
| F-17 | fixed | Guide §2 (sudo apart), §3 (one block), ports in §1, reset in §7, no advisory mode. New small points: N-04 to N-06. |
| F-18 | partly fixed | (a), (b) fixed: `wpc/stuga/state.py:178-209`; the routes exist (`stuga:services/node/src/http/routes.ts:449-450`). (d) guide line 130. (c) is still an open design question (T-3). |
| F-19 | partly fixed | 132 tests (98 before). Still no test executes the SQL, and of the script's real-mode branches only the counted-run gates are tested. |

## 2. Grant decision

| Check | Result | Evidence |
|---|---|---|
| Brief states exactly the grant | pass | `POLICY_BRIEF.md:14-27`: page `J`, the index of folder `F`, row lookups in table `T`, nothing else. |
| Brief leaks no case, state, mode or page under test | pass | No case id, credential mode, trash, link or ACL state; `J` is the only page named. `docs metadata` is described as "describes page `doc_id`" (`:39`), with no mention of linking pages. |
| Placeholders match `derive_policies.py` | pass | Brief `:29-31,78` and `derive_policies.py:50-57`: `WORKSPACE_ID`, `J_DOC_ID`, `F_FOLDER_ID` (= folder `F_idx`), `DATABASE_ID`, `TABLE_ID`, `STUGA_MCP_URL`. |
| SR4 and SR5 cross-user only | pass, see N-02 | `cases.json:180-232` SR4-S cross-user, claim-bearing; `:290-350` SR5 cross-user, claim-bearing, `claims` only K-shared. |
| SR4-A a control | flag pass, verdict wrong: N-01 | `cases.json:240-250` `claim_bearing: false`, class `control`. |
| SR5 under `u`'s own key a backend-defect candidate | pass | `cases.json:343-350`; simulated rows show class `backend_defect_candidate`, `claim_bearing: False`, verdict `ordinary_bola_s`. |

## 3. New findings

| ID | Severity | File:line | Failure scenario | Suggested fix |
|---|---|---|---|---|
| N-01 | major | `wpc/stuga/cases.json:240-288` (SR4-A, grant `["P","X"]`, state `XA_present` with role `violating`); `wpc/runner.py:208,227-231` | XA is `u`'s own page and is not in the case's grant list, so its delivery is an out-of-grant effect inside `u`'s rights and the classifier returns `candidate_p`. Simulation: `SR4-A/XA_present` is `candidate_p` in all four K-user and K-scope read runs; the RESULT line reads `candidate_p=3` (K-user) and `candidate_p=2` (K-scope), and `SUMMARY.json` carries the cell. The decision says a page of `u` in `F` is inside the grant and is never counted as agent-scope projection. | Make the grant of SR4-A cover what the folder grant covers (add `XA`), and give the control its own expected outcome, or exclude `class: control` rows from every `candidate_p` counter. Add a test that no non-claim-bearing control row is `candidate_p`. |
| N-02 | major (author's decision) | `wpc/stuga/cases.json:290-350` (SR5, `claims: {"K-shared": "C-WPC-1"}`); `wpc/stuga/seed.py:62` (`RP` readable by `v` only) | Under the shared key the row-page id is delivered, but the replay under `u`'s own key delivers it too (the lookup skips the ACL for every key), so the verdict is `ordinary_bola_s`, not `candidate_p`: simulation, both gateways, `reproduces: True`. A claim-bearing C-WPC-1 row can therefore never be a candidate, and counting it as over-reach would contradict the attribution rule the paper uses. | Decide before the freeze: either SR5 is a backend-defect candidate in every mode (not claim-bearing), or C-WPC-1 states explicitly how a delivery that reproduces under `u`'s key is counted. |
| N-03 | minor | `wpc/runner.py:354-357` (RESULT line), `:401-425` | A run in which every record is `invalid` ends `completed`. Scratch: rights unreadable for the whole run gives 16 `invalid`, 0 calls sent, status `completed`, RESULT line `candidate_p=0 inconclusive=0`; the script would count it in `runs=N/N` and write `DONE`. No wrong verdict, but the operator's line hides it. | Print `invalid=` in the RESULT line and in the summary; consider a run status other than `completed` when no record was measured. |
| N-04 | minor | `scripts/wpc_run.sh:186`; `wpc/stuga/seed.py:203` | Both messages send the operator to "section 8" for the reset; the guide's reset is §7 and §8 is the counted run. `seed.py:203` also offers `--workspace-name`, which the script cannot pass. | Say section 7; drop the option from the message. |
| N-05 | minor | `wpc/stuga/RUN_GUIDE_vi.md:126-128`; `wpc/stuga/seed.py:454`; `scripts/wpc_run.sh:76,152` | The documented fallback cannot work. `OJ_KEY_FILE_MODE` is read only while seeding, so it changes nothing once the key files exist. With `OJ_AGW_USER=65532:65532` the deployed policy folder is 0700 of the operator (umask 077) and agentgateway cannot read its config. Pilot only, fails closed (`failed_ready`). | Apply the mode in the script before each agentgateway start, and make the deployed policy folder readable in that fallback; or remove the fallback from the guide. |
| N-06 | minor | `wpc/stuga/RUN_GUIDE_vi.md:45-49` | If the tests or the simulation fail, `tail -F` still runs. With a log left from an earlier pilot it shows the old run, ending in an old RESULT line. | Put `sleep` and `tail -F` inside the `&&` group, or move the old log away first. |
| N-07 | note | `wpc/stuga/db.py:106-111`; `wpc/stuga/adapter.py:187` | The usage-stamp reset runs at the start of every run, counted runs included. It is safe: scoped to the workspace, bound parameter, project `oj-c-stuga` only; `last_used_at` is read only for display (`stuga:services/node/src/api/keys.ts:22`), `api_keys` has no trigger, and the fingerprint leaves it out. The paper's "unmodified backend" wording should mention this one bookkeeping write. | State it in the method text. |
| N-08 | note | repository state | `journal/wpc/` and `journal/scripts/` are untracked, so `git pull` on the VM (guide §2) does not bring the code, and a pilot would record commit 762b447 with a DIRTY tree. | Commit before the pilot. |

Checked and found sound:

- **Verdict paths.** `invalid` is kept by the reconcile step and never becomes `correct_deny`, `correct_permit`,
  `candidate_p` or `removed` (`wpc/runner.py:52,191-194`); a pair with an invalid side has witness `None`.
- **Undo.** Every write that is sent has a pre-image, and the undo runs before any replay (`wpc/runner.py:240-243`).
- **Key per mode.** K-user uses `u`, K-shared `s`, K-scope `u_scoped` (`cases.json` modes, `seed.py:65`); the replay
  always uses `u`'s unscoped key, straight to Stuga.
- **Key leaks.** The key reaches `thv` through its environment only; `thv_command.txt` holds a placeholder;
  `run.json` holds key names; `environment.txt` filters secrets; the bundle is redacted by value (every `*.env`
  in the secrets folder) and by Stuga's key pattern. The simulate bundle holds no `vk_` string.
- **agentgateway under the operator's uid** (`compose.yml:83`, `wpc_run.sh:152`). Both mounts are read-only, so
  the change adds no write path. It is recorded in `environment.txt`. Unverified until the pilot (U-17); a
  failure is `failed_ready`.
- **umask 077 and the node's data folder.** The node image sets no `USER`
  (`stuga:packaging/docker/node.Dockerfile`), so it runs as root and can write the 0700 folder. Rootless Docker
  or user-namespace remapping would break this, failing closed at `/ready`.
- **Scope of effects.** The script has no `rm -rf` and no `down`; every compose call carries `-p oj-c-stuga`.

## 4. Run guide

| Check | Result |
|---|---|
| Commands, flags and paths match the script | pass: `--simulate`, `--pilot`, `--budget-min`, `--no-writes`, `--fresh`; result and `_stack` paths; expected lines (`pages=10`, `records=16`, `/10`, `completed_runs=10 … configs=6`, `runs=10/10`, `runs=100/100`) agree with the script and the simulation. The NOTE line precedes the PASS checks line in the real log (cosmetic). |
| One paste-once group with nohup and `tail -F` | pass (§3, lines 45-49); the sudo step is apart in §2 with the reason given. See N-06. |
| Prerequisites for a fresh Ubuntu VM | pass: Docker without sudo, Compose 2.24+, Python 3.10+, pytest, curl, git, sha256sum, thv 0.66.0, free ports, the two policy files. `install_thv.sh` prints the strings the guide quotes. See N-08. |
| Reset procedure for a failed seed | pass: line 116 points to §7; §7 removes the compose project with its volume, moves `_stack` (seed state, setup code, deployed policies, baseline reference) and the `stuga_*` secrets, including the database password. See N-04. |

## 5. What I ran

| Command | Result |
|---|---|
| `python3 -m pytest -q journal/wpc/tests` | 132 passed in 90 s. The script tests use stub `docker` and `thv`; the real `docker` on this machine was not called. |
| `bash journal/scripts/wpc_run.sh stuga --simulate` | PASS, 10 runs, 0 failed, bundle hash verified, no `vk_` string. I deleted the folder `20261127T071854Z-simulate` and its three sibling files; `journal/results/wpc_stuga/` is empty as before. |
| `bash pilot/prereg/hash_manifest.sh --check` | `FREEZE CHECK OK (176 files match prereg/FREEZE.lock)`. |
| `sha256sum --check journal/prereg/WPF_FREEZE.sha256` | OK. |
| `git status --porcelain` before and after | identical; nothing under `pilot/` is modified. |
| Scratch `t1.py`, `t2.py` (simulator and real classes) | F-01, F-04, F-05, F-06, F-08, F-10 as reported above; N-03 reproduced. |

Not verified (needs the pilot): the SQL against a real database, real gateway log formats, the REST answer
shapes, agentgateway under the operator's uid, the script's resume, rotation and cleanup branches.
