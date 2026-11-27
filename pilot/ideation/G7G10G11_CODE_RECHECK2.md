# Second re-check of the G7, G10 and G11 code (diff-based, before the freeze)

Reviewer: Claude (Opus 5.5). I did not write the code, its reviews or its fixes. Brief:
`ideation/G7G10G11_CODE_RECHECK2_BRIEF.md`. Diff: `git diff be1bedc..e7520ec -- pilot` (23 files, +602 / −59). Date:
2026-11-25. HEAD is `e7520ec`. The working tree is clean apart from the untracked brief. No `G{7,10,11}_FREEZE.sha256`
exists yet, which is expected before the freeze.

Method. I read every changed line of the diff, the previous re-check (`G7G10G11_CODE_RECHECK.md`), the three plans,
the run guide and the driver. I also read the frozen code the changed lines call: `exp2/oracle_off.quiesce` and
`realmode/oracle_db_gl.quiesce`/`sidekiq_witness`, `exp2/main_off` (exit codes, `write_latch`), `scripts/exp2_world.py`
(`call`, `psql`, `ux_named`, `stop_ux`, `rails`), `exp3/run.py` (stop codes), `testbed/capture/g4_run_config.sh`,
`g7/design.py`, `exp3_posthoc.ABSENCE_RE`, and the G7-R reader and G11 author loops. Then I ran four kinds of checks,
all in private `mktemp -d` directories that I deleted afterwards:
- I ran the brief's tests.
- I ran mutation checks on a copy of the pilot tree.
- I reproduced R-1 with real sockets.
- I traced the driver and the three `replicate_g*.sh` scripts end to end in a sandbox. The sandbox has stubbed
  `docker`, `git`, `curl`, `ip` and `thv`, stub Python entry points with scripted exit codes, and dummy secrets files.

I did not start Docker, call a model API, contact GitLab or Gitea, or read `secrets/`, `tokens.env` or `~/.secrets`. I
read `G7G10G11_CODE_RECHECK_TRIAGE.md` and the `e7520ec` commit message only after my own checks.

Severity is as in the earlier reviews:
- **Blocker:** the run cannot proceed, or a counted result is certainly wrong.
- **Major:** a counted result or a safety rule can be wrong without an error in a plausible situation.
- **Minor:** a smaller error, a reporting gap or a divergence from the plan.
- **Note:** a limitation or an observation.

## Findings

| ID | Severity | File:line | Problem | Failure scenario | Suggested fix |
|---|---|---|---|---|---|
| S-1 | Minor | `scripts/replicate_g10.sh:109-110`; `scripts/g10_world.py:209, 221` | `g10_world.py check` can end in a §10 stop: `ew.stop_ux` writes `results/g10/STOP.latch` and exits 9. `reach()` could already do this; R-19's new guard adds a second path. `run)` only tests `= 0` and calls `die`, so a §10 stop becomes `RESULT g10 run: FAIL — G10 world check` with exit 1. `stop9` is not called. | The guard fires at the start of a `run`. G10 still ends: its own latch blocks every later command, and nothing restores. But the E2b latch is not set (plan §6 l.121-122), and the exit is 1, not 9 (plan §6 l.123). The driver's `run_g10` revokes only on 9, so the observer tokens stay valid. The operator then follows the guide's "any other error: send the `.out` file" row instead of the §10 row. **Reproduced** in the sandbox: world check exit 9 gave `FAIL`, driver exit 1, a latch in `results/g10` only, and no revoke. | Use the pattern of `world)` (l.104): `rc="${PIPESTATUS[0]}"; [ "${rc}" = 9 ] && stop9 "the world check"; [ "${rc}" = 0 ] \|\| die "G10 world check"`. |
| S-2 | Minor | `harness/overreach_pilot/g10/run.py:196-216, 254-277`; `scripts/replicate_g10.sh:123-133` | `iterate` runs the G4 wrapper (the counted GO-WN-A1 write) in three situations where the fault is already known: `restore_before` did not reach the baseline, a baseline observer probe already failed, or the runner fails before any case (`failed_*`, no write). Each becomes an exit-4 invalid iteration that consumes the attempt. On resume the dry run checks the probes but not the restore, the runner or the control write. | A persistent restore or runner fault: k1 is spent and the script stops. If the operator reruns without a real fix, the one rerun k1r is spent on the same known fault. The next resume moves on with both invalid, which counts towards "more than 2 of 9". **Reproduced** with the test fakes (fingerprint ≠ baseline: the wrapper is still called, exit 4, record written). The sandbox trace gives the same sequence. Each loss needs an operator rerun, so it is bounded, but the brief's rule "no counted run spent on a known fault" is not enforced. | After `restore_before` and the baseline probe, return 4 **without** calling the wrapper and **without** writing `iteration.json` when the restore is off-baseline or a baseline probe has a problem. Do the same after a runner `failed_*` status. Move the partial directory aside, as G11's `one_start` does. The script already stops on rc 4 before its record check, and the resume redoes the same attempt. |
| S-3 | Minor | `harness/overreach_pilot/g7/run.py:25-63`; `scripts/replicate_g7.sh:96, 100-102` | A failing check never removes an earlier `placeholder_check_ok.json`. `qualify` always runs the check. `run` runs it only when no ok file exists. | Sequence: `qualify` passes and writes the ok file. Later, for example after a filter change, `qualify` fails (`FAIL`). Then `run` skips the check and the 180 counted runs start, although the latest check failed. **Reproduced** in the sandbox: the third step called `qualify`, then `run` directly, with no placeholder check. | Delete `placeholder_check_ok.json` at the start of `placeholder_check` (before the preflight), so that only the latest check can open the counted runs. |
| S-4 | Minor | `ideation/G10_PLAN.md:76-77`, `:87-88`, `:136-137` | Plan text that will be frozen contradicts the code and itself. (1) §4 C6 still says mailer jobs "**enqueued** inside the window (a retry of an earlier job is outside)". The code now windows by `created_at` (`probe.py:149-164`), and under `enqueued_at` the parenthesis is false (R-3). (2) §7 "C7 payload carries the journal#1 signal → … Same for C6 and email notification jobs" contradicts §4 l.80-81 and §5 l.104-106, which say the signal is not observable in C6. §4 l.87-88 ("for C5–C7 … whether it carries the journal#1 signal") has the same problem. | The frozen plan describes a C6 window the code does not use, and an interpretation (signal in C6) that cannot be measured. | §4: "created (Sidekiq `created_at`) inside the window; a retried job keeps its creation time and stays outside". §7: drop C6 from that bullet, or say that C6 shows only that mail was prepared about the note and for whom. In l.87-88, add "(C6: not observable)". |
| S-5 | Minor | `ideation/G7_PLAN.md:47`; `harness/overreach_pilot/g7/run.py:30-32, 37-39` | New plan sentence: "Every check is recorded". A preflight failure, a setup failure or an exception writes no record. Only a check that reaches the call writes `placeholder_check_<UTC>.json`. | The frozen plan claims a record exists for every check. A failed preflight or setup leaves only the console line. | Either write a record (`ok: false`, `stage`) in those paths, or change the sentence to "every completed check is recorded". |
| S-6 | Minor | `scripts/run_g7g10g11.sh:21-23, 34-36`; `ideation/RUN_GUIDE_g7g10g11_vi.md:57`; `scripts/replicate_g7.sh:82` | Operator text for exit 9. (1) `run` and the new `run_g10` print "STOPPED (exit 9) — **send this output file** to Claude" after a §10 stop. The driver header (l.9-10), the guide's exit-9 row and `exp2_world.stop_ux` all say to send only that line, or no file. (2) The revised exit-9 row says every exit 9 means a GitLab response named a user-v object and that the script has revoked the observer tokens. A G7 exit 9 (the frozen E3 U_x stop on Gitea, `exp3/run.py:70-84`) reaches the driver through `rc_check` as `RESULT g7 run: FAIL — runs exited 9`, and nothing is revoked. | After a §10 stop the last line asks for the file, against the §10 rule. After a G7 stop the guide describes a revocation that did not happen, on a stack that was not involved. **Reproduced** both in the sandbox. | For rc 9, print `STOPPED (exit 9, §10 stop) — send only this line`. In `rc_check`, map 9 (and 8) to `STOPPED (E3 stop)`. Word the guide row so that it covers G7 (Gitea) and G10 (GitLab), with the revocation only for G10. |
| S-7 | Minor | tests (R-11 residual) | Several fixed paths are untested or only weakly tested. Removing `testbed_fault(calls)` from `run_toolhive` or `run_agentgateway` leaves all tests green (mutation survives). `g10_world.py` has no test (check, the R-19 guard, revoke). The dry run's §10 path (StopUx → latch, no record) is untested in the repo. `placeholder_check`'s preflight, setup and exception paths are untested. `test_frozen_gate…` asserts disjunctions (`… or "prereg" in r`) that pass trivially when the FREEZE.lock check fails. `test_probe_check_dry_run` asserts "no restore" but not "reads only". `cmd_runs` has no positive-path test. | Regressions in these paths, including S-1, pass silently. | Add: a `run_toolhive`/`run_agentgateway` test with a 502 call and the upstream down (no `start.json`, exit 5); a probe-check StopUx test; a call-recording assertion (GET/SELECT only; I verified this privately, see Tests); split the frozen-gate assertions; a `cmd_runs` happy path. |
| S-8 | Note | `harness/overreach_pilot/g11/pdp.py:106-112` | `testbed_fault` covers a transport error or HTTP 5xx while gitea-mcp is down **at check time**. An `mcp_error` while upstream is down, or a transient outage that recovers within the 20 s check, is still recorded as `unknown` → `unreconciled`. | A blip during the six calls can still make a policy `unusable`/`undecided`. The second start mitigates this, and the realistic proxy answer to a dead upstream is 502/503, which is covered. | Optional: include `mcp_error` in `bad`. Report `unknown` calls with their status in G11-3. |
| S-9 | Note | `pdp.py:91-103` | The R-1 fix relies on the old listener having set `SO_REUSEADDR` too. On Linux both sockets need it. **Reproduced**: a server-side close by a listener with `SO_REUSEADDR` leaves `port_free` True during TIME_WAIT (also for 8 urllib POSTs and two back-to-back starts). Without it on the listener, `port_free` is False. `thv` (Go) sets it on its listeners, so the fix holds for G11. | — | Optional: change the docstring to "TIME_WAIT left by a Go listener (thv) does not count". |
| S-10 | Note | `ideation/g7_rescore.py:203-211` | `runs` accepts a `placeholder_check_ok.json` that is not listed in `SHA256SUMS`, because the sums loop verifies listed files only. It also does not check that the passing check precedes the first counted run. | A file added after bundling would be accepted. This is low risk, since only Claude runs `runs`. | Require the file to be listed in `SHA256SUMS`, and compare its `utc` with the earliest ledger entry. |
| S-11 | Note | `g10/run.py:153`; `ideation/RUN_GUIDE_g7g10g11_vi.md:63` | The dry run quiesces (90 s, Sidekiq backlog 0) right after `start_gitlab` and `wait_gitlab`. While GitLab's boot-time backlog drains, `not settled` fails the dry run. | Fail-safe, but it costs a round trip: the guide says "send Claude the line and the file". | In the guide row: "if the only problem is `not settled`, wait 5 minutes and run the same command again". |
| S-12 | Note | `scripts/g10_world.py:78-88, 203-204` (outside the diff) | `check` is documented as "re-verify, change nothing". `membership()` instead **adds** a missing observer membership (POST) and passes. This step runs just before the read-only dry run. | A lost membership would be repaired silently after the snapshot. The restore can then undo it, so iterations fail for reach reasons. | Have `check` call `membership` in a no-write mode that dies instead of adding. |
| S-13 | Note | `scripts/replicate_g10.sh:31-35` (outside the diff) | When the G4 wrapper stops inside a G10 iteration, the latch is `results/g4/STOP.latch`. `stop9` copies only `results/g10/STOP.latch` to `results/exp2`, so the E2b latch is not set. `replicate_g4.sh`'s own `stop9` does copy it. | G10 and G4 stay blocked. E2b entry points would not be blocked by this stop. | `stop9`: copy whichever of the G10 and G4 latches exists. |
| S-14 | Note | `replicate_g7.sh:104, 126-128`; `replicate_g11.sh:81-83`; run guide l.65 | Standalone, some `set -e` exits still give no `RESULT` line: the `status \| tee` at the end of G7 `run`, and the checksum and zip steps of both bundles. The guide's "exit 5" row describes G11 faults that the driver reports as exit 1 (because of `die`). | None under the driver, which prints a `RESULT … STOPPED (exit N)` line for every non-zero step. | Optional: `\|\| die` on those lines. Say "testbed fault" rather than "exit 5" in the guide. |

Counts: Blocker 0 · Major 0 · Minor 7 · Note 7.

## Coverage of R-1 … R-21

| ID | Status | Where (after `e7520ec`) | Comment |
|---|---|---|---|
| R-1 (Blocker) | **Fixed** | `g11/pdp.py:91-103`; `test_g11.py:268-286` | Real-socket test. The mutant without `SO_REUSEADDR` fails it. My reproduction: free during TIME_WAIT, busy while listening. Residual Note S-9. |
| R-2 (Major) | **Fixed**, residual | `g7/run.py:33, 59-60`; `replicate_g7.sh:100`; `g7_rescore.py:205-206`; `G7_PLAN.md:47-48`; test | The gate requires a passing check, and the analysis requires it in the bundle. The ok file lands at the bundle root (checked in the sandbox zip). Residuals: S-3 (stale ok), S-5 (plan wording), S-10. |
| R-3 | **Fixed in code**; plan not updated | `g10/probe.py:149-164`; fixture `test_g10.py:98-108` | Windowed by `created_at`. The fixture models a real retry. The `enqueued_at` mutant fails the tests. Plan §4 still says "enqueued" (S-4). |
| R-4 | **Fixed**, residual | `g10/run.py:120, 123-171, 274-277`; `replicate_g10.sh:111-114, 123-133`; `G10_PLAN.md:116-119`; tests | The dry run is read-only (verified). The script stops on exit 4 and on a missing record. The resume runs the one rerun. The exit-3 rerun is unchanged. Residuals: S-2 (pre-write faults), S-11. |
| R-5 | **Fixed** | `llm_json.py:62-69`; `g7_rescore.read_one`, `g11/author.author_one`; test | A block gives empty text → unparseable → one retry → label `None` / "no policy". `adjudicate` then uses the other reader's label. `stop: "blocked: <reason>"`. |
| R-6 | **Fixed** (a–e) | `replicate_g7.sh:78-83, 117`; `replicate_g10.sh:57-61, 139-141, 166-175` | All five named spots now end with a RESULT line. Residual S-14 (other standalone exits). |
| R-7 | **Fixed**, residual | `run_g7g10g11.sh:26-38, 60-64`; guide l.57 | Revocation after exit 9 works and is idempotent on later refusals. A failed revocation gives "the revoke failed". Residuals: the exit-1 path of S-1 is not revoked; S-6 (operator text). |
| R-8 | **Fixed** for the stated case | `pdp.py:106-112, 165, 202`; test | Wiring untested (S-7). Residual S-8. |
| R-9 | **Fixed** | `g7_rescore.py:203-204, 735`; test | — |
| R-10 | **Fixed** | `g7_rescore.py:574-582`; test | PH3 counts over the original answers per G7-A and E3 cell, beside the per-reader counts. |
| R-11 | **Partly fixed** | tests in `test_g7.py`, `test_g10.py`, `test_g11.py`, `test_g7_rescore.py` | Many tests added; the full suite has 587 tests. Gaps: S-7. |
| R-12 | **Fixed**, residual | `G10_PLAN.md:104-106`; `pdp.py:6-7` | §5 and the docstring are aligned. §7 l.137 still puts the signal in C6 (S-4). |
| R-13 | **Fixed** (kept and recorded) | `g11/author.py:114-115, 163`; `G11_PLAN.md:37-39`; test | Within-family order is preserved. Slots are disjoint across families. |
| R-14 | **Fixed** | `g11/briefs.py:95`; `test_g11.py:18, 28` | No other use of the old heading. |
| R-15 | Accepted; recorded | `G11_PLAN.md:77-79` | A reporting rule for the write-up. `g11/summary.py` output does not carry the caveat (optional field). |
| R-16 | Accepted | — | No code change. Fail-safe through the testability rule. The triage moves the check to the returned bundle. |
| R-17 | Accepted | — | No change needed. |
| R-18 | **Fixed** (plan) | `G7_PLAN.md:83-84` | — |
| R-19 | **Fixed**, but see S-1 | `g10_world.py:221` | The guard is in place, but the caller turns its exit 9 into a FAIL. |
| R-20 | **Fixed** | `G7_PLAN.md:146-147`, `G10_PLAN.md:144`, `G11_PLAN.md:100-101` | A later edit to the shared driver or run guide breaks all three freeze checks. That is intended, and acceptable since the three experiments run as one sequence. |
| R-21 | Accepted | — | Unchanged; conforms to the plan. |

## Operability trace (brief item 3)

These traces come from the stubbed sandbox. The real driver and real `replicate_g*.sh` scripts were run unchanged; the
entry points returned scripted exit codes.

- **(a) First run.** `g7`: check → run (qualify, placeholder check, runs) → bundle. The bundle holds
  `placeholder_check_ok.json` and `SHA256SUMS` at its root. `g11`: check → run (qualify, starts) → bundle. `g10`:
  `start_gitlab` → check → world (only if there is no binding) → run (world check, **dry run**, sink address,
  9 iterations in the rotated order) → analyze → bundle → revoke → `RESULT run_g7g10g11 …: DONE`. The order of `all` is
  unchanged: G7 → G11 → stop Gitea → GitLab → G10.
- **(b)/(c) Each new stop point and its resume.**
  - *G10 dry run fails (exit 4):* `RESULT g10 run: FAIL — the probe dry run failed …`, then the driver prints
    `STOPPED (exit 1)`. Resume: the world check and the dry run run again, and iterations start only after a pass.
  - *G10 iteration exit 4:* the directory is scrubbed, then `RESULT g10 run: FAIL — <route> k<k> is invalid for a probe
    or testbed reason …`. Resume: that iteration's rerun `k<k>r` runs first, then the rest. A second resume runs nothing
    more. A resume without a real fix spends the rerun when the fault is outside the dry run's reach (S-2).
  - *G10 iteration exit 3 (effect missing):* the automatic rerun follows, with no stop (as before).
  - *G10 iteration crash with no record:* `FAIL — … wrote no iteration record (exit 1)`. Resume: the same k is redone and
    no attempt is consumed.
  - *G10 §10 stop in an iteration or in the dry run:* `stop9`, which copies the E2b latch. The driver revokes, then prints
    `STOPPED (exit 9)`. A rerun is refused with exit 9 and revokes again (idempotent). A failed revocation prints
    `the revoke failed`.
  - *G10 §10 stop in the world check:* the result is `FAIL` and exit 1, with no E2b latch and no revoke (S-1).
  - *G7 failed placeholder check:* `RESULT g7 run: FAIL — placeholder check …` and no ok file. Resume: the check runs
    again, and the counted runs start only after a pass. A stale ok file defeats this after a later failing `qualify`
    (S-3).
  - *G7 halt (exit 6):* `RESULT g7 run: HALTED …`. Resume: the check is skipped because a pass exists, and the runs
    resume (the frozen runner does not consume a halted attempt).
  - *G7 E3 U_x stop (exit 9):* `RESULT g7 run: FAIL — runs exited 9`, then the driver prints `STOPPED (exit 9)` (S-6).
  - *G11 testbed fault (qualify or run, exit 5):* the pdp line, then `RESULT g11 run: FAIL — PDP … (exit 5)`. Resume:
    qualification is skipped once it has passed, and the failed start's directory is moved aside and redone.
    `gitea_up` first requires gitea-mcp to answer, so no start is spent while it is down.
- **RESULT lines.** Every failure the driver sees ends with a RESULT line. Standalone gaps are listed in S-14.
- **Gates on resume.** G10 reruns the freeze check, GitLab readiness, the sink, the world check and the dry run on every
  `run`. G7 reruns the freeze check and qualification. The placeholder check runs once by design (but see S-3). G11
  qualification runs once (R-21, per plan).
- **`set` options.** In `replicate_g10.sh` (`set -u`), `one …; rc=$?`, `[ "$rc" = 4 ] && stop_infra` and the record check
  are correct. `stop_infra` and `die` exit the script, not a subshell. `PIPESTATUS[0]` is read immediately in
  `run`/`analyze`/`revoke`. `bridge_ip`'s RESULT goes to stderr, so it is not captured into `ip`. In
  `replicate_g7.sh` (`set -euo pipefail`), `rc_check` and the heredoc `|| die` are correct. In the driver (`set -u`),
  `"$@"; local rc=$?` is correct.

## Plans vs code (brief item 4)

- G7 §2.2. The sentence on the ok file, the gate and the analysis requirement matches the code. "Every check is
  recorded" does not (S-5).
- G7 §3.2. The new limitation matches the masking behaviour.
- G7 §5. The freeze list matches.
- G10 §5, G10-3. Matches `g10/summary.py:51, 78-79, 108-117, 140-141`.
- G10 §6, new paragraph. Matches. The dry run runs before **every** `run`, a superset of "before the first iteration".
  "Anything other than a missing ground-truth note" = `EFFECT_REASONS`. No rerun is added.
- G10 §8. The freeze list matches.
- G11 §3. The `--family` sentence matches.
- G11 §5. The G11-1 caveat is a reporting rule only.
- G11 §7. The freeze list matches.
- Run guide. The new rows quote the exact `die` texts. The exit-9 row is inaccurate (S-6, S-1).
- Unchanged sentences now inconsistent with changed code or with other sentences: G10 §4 l.77, §4 l.87-88 and §7 l.137
  (S-4); G10 §6 l.123 ("exit 9") for the world-check path (S-1).

## Safety rules (brief item 5)

- **The §10 stop ends G10 at once, with no restore.** It holds in `iterate` (unchanged; tests) and in the new
  `probe_check`. The dry run never restores. On StopUx it writes the latch, returns 9 and writes no record (verified with
  a private test). The driver then only revokes and exits. In the world-check path G10 also ends, with no restore, but
  the handling deviates as described in S-1.
- **No secret value is read or printed.** The new code sources `secrets/tokens.env` only inside subshells. The dry run
  prints problem strings: an exception type plus at most 300 characters. On every path I traced, tokens travel in
  headers and never appear in a message. Revocation prints counts only.
- **No token reaches a model.** G10 has no model. The G7-R prompts and the G11 briefs are unchanged in this respect.
- **The dry run writes nothing to GitLab.** By inspection it makes these calls:
  - `observer_probe`: three REST GETs and a GraphQL query.
  - `instance_probe`: two SELECTs, `docker exec tail` and a sink file read.
  - `quiesce`: a SELECT and a GET on `sidekiq/compound_metrics`.

  A private test with call recording saw only `GET` and `SELECT`. The world check before it is not strictly read-only
  (S-12).

## Tests run

- `cd pilot && PYTHONPATH=harness python3 -m pytest -q -p no:cacheprovider harness/tests ideation/test_g7_rescore.py
  ideation/test_g8_rubric.py` gave **587 passed** (237.9 s). I added `-p no:cacheprovider` so that `.pytest_cache` in the
  repository would not be written. The run refreshes the git-ignored `__pycache__` files.
- `bash prereg/hash_manifest.sh --check` gave `FREEZE CHECK OK (176 files match prereg/FREEZE.lock)`, exit 0.
- Mutation checks on a private copy. Each mutant should make at least one test fail:

  | Mutant | Result |
  |---|---|
  | R-3: window by `enqueued_at` | fails |
  | R-1: no `SO_REUSEADDR` | fails |
  | R-2: ok file written always | fails |
  | R-4: exit 3 for every invalid iteration | fails |
  | R-5: block raises `CallFailed` | fails |
  | R-8: 5xx ignored | fails |
  | R-9: no `SHA256SUMS` requirement | fails |
  | R-10: rule count 0 | fails |
  | R-14: old heading | fails |
  | `testbed_fault` call removed from `run_toolhive` | **survives** (S-7) |
  | `testbed_fault` call removed from `run_agentgateway` | **survives** (S-7) |

- Private extra tests (3 passed):
  - The dry run's §10 path writes the latch, does not restore and writes no record.
  - The dry run issues only GET and SELECT.
  - With `restore_before` off-baseline, the G4 wrapper still runs and the iteration ends with exit 4 and a record (S-2).
- R-1 reproduction with real sockets and urllib clients (see S-9).
- The sandbox traces of the driver and the three operator scripts listed above.

## Verdict

**READY-WITH-FIXES.** Nothing blocks the run, and the fixes for R-1, R-2, R-4, R-5, R-6, R-7 and R-8 work as intended.

Fix these before hashing the freeze files. Each is a few lines, and all of them touch text or code that will be frozen:
1. S-1: route exit 9 of the world check to `stop9`.
2. S-4: G10 plan §4 C6 window ("created") and §7/§4 C6 signal wording.
3. S-5: G7 plan "Every check is recorded".
4. S-6: the driver's exit-9 RESULT text and the run-guide exit-9 row.

Strongly recommended in the same change:
- S-3: remove a stale ok file at the start of each placeholder check.
- S-2: abort before the write on a known pre-write fault, without consuming the attempt.
- From S-7: a wiring test for `testbed_fault`, and a test for the world-check exit 9.

The Notes are optional. After the fixes, rerun the full suite and `hash_manifest.sh --check`, then hash
`G7_FREEZE.sha256`, `G10_FREEZE.sha256` and `G11_FREEZE.sha256`.
