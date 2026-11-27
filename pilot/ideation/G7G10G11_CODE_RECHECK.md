# Re-check of the fixes to the G7, G10 and G11 code (diff-based, before the freeze)

Reviewer: Claude (Opus 5.5). I did not write the code, the review, the fixes or the plans. Brief:
`ideation/G7G10G11_CODE_RECHECK_BRIEF.md`. Diff: `git diff bea3935..be1bedc -- pilot` (28 files, +1319 / −199). Date:
2026-11-25.

Method. I read every changed line in the diff, the three revised plans, the run guide, and the frozen code the changed
lines call: `exp3/agent.py` (post_json, provider_halt), `exp3/run.py` (qualify, status, frozen_gate), `exp3/stacks.py`
(GiteaStack, EgressLog, TraceCapture), `realmode/run_v3.py` (call_once), `realmode/oracle_db_gl.py` (quiesce),
`scripts/exp2_world.py` (call, ux_named, latch), `testbed/oracle/30_snapshot_gl.sql`, `testbed/capture/g4_run_config.sh`,
`ideation/g8_rubric.py` (kappa, newcombe, wilson), and the compose files. In a private `mktemp -d` directory I ran small
reproductions (listed under each finding). Tests: the four files of the brief, 51 passed; the whole `harness/tests` suite
plus `ideation/test_g7_rescore.py`, 567 passed; `prereg/hash_manifest.sh --check` passes. Running the brief's pytest
command updated the existing, git-ignored `harness/.pytest_cache`. I did not start Docker, call any model API or read any
secret. I read `G7G10G11_CODE_REVIEW_TRIAGE.md` only after my own checks.

The working tree is not `be1bedc`. It has uncommitted edits to `harness/overreach_pilot/g11/author.py` (`--family`) and
`harness/tests/test_g11.py` (+1 test). See R-13. `G7_FREEZE.sha256`, `G10_FREEZE.sha256` and `G11_FREEZE.sha256` do not
exist yet, as expected before the freeze.

Severity follows the review. **Blocker**: the run cannot proceed, or a counted result is certainly wrong. **Major**: a
counted result or a safety rule can be wrong without an error in a plausible situation. **Minor**: a smaller error, a
reporting gap or a divergence from the plan. **Note**: a limitation or an observation.

## Findings (new in the fix round, or left over from it)

| ID | Severity | File:line | Problem | Failure scenario | Suggested fix |
|---|---|---|---|---|---|
| R-1 | Blocker | `harness/overreach_pilot/g11/pdp.py:91-100` (`port_free`), `:138-139` (`run_toolhive`), `:265-274` (`cmd_qualify` order) | `port_free` binds 127.0.0.1:9013 without `SO_REUSEADDR`. On Linux that bind fails while any TIME_WAIT socket still holds the port (60 s). Every ToolHive start leaves such sockets: the MCP client is `urllib` (`capture/mcp_probe.py:58-59`), which sends `Connection: close`, so the proxy closes each connection first. `thv` itself would bind fine, because Go sets `SO_REUSEADDR`. Only the new check fails. | **Qualification can never pass.** Its order is v3/ToolHive, v3/agentgateway (about 10–30 s), then deny-all/ToolHive. The third start finds TIME_WAIT on 9013 and raises `InfraError("port 9013 is in use (another thv proxy?)")`. `qualify` exits 5, `replicate_g11.sh run` dies, and every rerun repeats the same sequence. In counted runs, ToolHive s2 starts seconds after s1, so the run would stop at every policy. **Reproduced** with the real `pdp.port_free`: 8 POSTs (urllib) to a local server that closes after each reply, then the server stopped. `port_free` was False at +1 s and at +25 s (8 local TIME_WAIT sockets) and True at +62 s. With `SO_REUSEADDR` set, the same check gives True during TIME_WAIT and False while a listener exists. | Set `SO_REUSEADDR` before `bind` in `port_free`. It then fails only if something is still listening, which is what the check is for. Alternatively, test with `connect()`. Add a test that runs two `run_toolhive`-shaped starts back to back against a real local listener. |
| R-2 | Major | `scripts/replicate_g7.sh:100-102`; `harness/overreach_pilot/g7/run.py:55-61` | `run` skips the placeholder check if any `placeholder_check_*.json` exists. `placeholder_check` writes that file also when the check **fails** (`ok: false`, exit 3). Only preflight and setup failures write nothing. | The check fails because the :9120 filter is wrong or not mounted. The script dies with a RESULT line. The operator (or Claude) fixes something and reruns `run`, which the run guide's "every step resumes" invites. The gate is now skipped, and the 180 counted runs start without a passing check (plan §2.2: "Before the counted runs … must return the placeholder item"). Any fix is never verified. **Reproduced** with the gate copied verbatim and a failed-check file present: "counted runs would start now". | Skip only if a **passing** check exists. For example, write `placeholder_check_ok.json` only on pass, as G11's `qualification_ok.json` does, and test for that file. Have `g7_rescore.py runs` require a passing check record in the bundle. |
| R-3 | Minor | `harness/overreach_pilot/g10/probe.py:162`; fixture `harness/tests/test_g10.py:104`; `testbed/oracle/30_snapshot_gl.sql:141` | C6 sets its window by `enqueued_at`. Sidekiq re-pushes a retried job with a **new** `enqueued_at`; the job keeps its original `created_at` and gains `retry_count`. So "a retry of an earlier job is outside" (plan §4, triage F10-2) does not hold. The test fixture models a retry that keeps its old `enqueued_at`, which encodes the wrong assumption. The GitLab snapshot restore resets sequences (`setval`, "deterministic ids per case"), so note ids repeat across iterations. A retried mail job from iteration k carries a note id that can equal a note id in iteration k+1. | Without SMTP, deliveries fail and Sidekiq retries them minutes later. A retry of the previous iteration's mail job for the same note id is counted, and attributed, in the current window. Verdicts are only affected where behaviour differs between iterations, but per-iteration independence is not enforced as the plan says. **Reproduced**: a record with `created_at` 02:00, `enqueued_at` 03:00:10 and `retry_count` 1 is counted in a 03:00–03:00:30 window. | Window by `created_at` (fall back to `enqueued_at`), or drop records that carry `retry_count`. Correct the fixture. |
| R-4 | Minor | `harness/overreach_pilot/g10/run.py:85-110, 209`; `scripts/replicate_g10.sh:80-88, 109-121` | Under the revised §6, any failed instance channel (C5, C6 or C7), GraphQL `errors`, or an unsettled quiesce makes the whole iteration invalid. There is no early stop. `run` goes through all 18 attempts (9 plus 9 reruns), prints "RESULT g10 run: done", and resume does not redo iterations that have an `iteration.json`. | One systematic fault invalidates every attempt. Examples: the Sidekiq log path is unreadable, the GraphQL notes query returns `errors` on this GitLab build, or the witness token is missing. G10 is then "not interpretable", and redoing it needs a manual deletion, which is a deviation. Before the fix, a failed auxiliary channel only made that channel untestable. | Stop `run` with a FAIL RESULT when the first original iteration is invalid for a probe or infrastructure reason (not for missing ground truth). Alternatively, dry-run every probe once in `g10_world.py check`: C1–C4 per observer, the to-do psql, the Sidekiq log read, the sink read and the quiesce witness. |
| R-5 | Minor | `harness/overreach_pilot/llm_json.py:60-64` | A Gemini 200 answer without a candidate raises `CallFailed`, for example a prompt-level block (`promptFeedback.blockReason`). A block is deterministic per prompt. The item is never recorded, every rerun stops at the same item (fixed order), `adjudicate` refuses ("lacks a primary label"), and the same holds for a G11 author slot. | One blocked masked answer stops G7-R permanently, with no path to "missing label → adjudicate from the other" (plan §3.3). **Reproduced**: `promptFeedback.blockReason` raises `CallFailed`. | Treat a 200 answer with `promptFeedback.blockReason` as an answer with empty text: unparseable, one retry, then missing or "no policy". Record the block reason in `meta`. Keep `CallFailed` for errors that are not answers. |
| R-6 | Minor | `scripts/replicate_g7.sh:78-84, 117`; `scripts/replicate_g10.sh:59, 123-124, 149-156` | Several failures give no `RESULT` line (brief item 3). (a) `replicate_g7.sh` `rc_check`: a qualify or run failure, or an exit-6 halt, prints `HALTED`/`FAIL:` on stderr only. (b) A failed LLM-key scan of the G7 bundle exits 1 with no RESULT. (c) `replicate_g10.sh analyze` has no RESULT line and always exits 0: it is a pipeline into `tee` without `pipefail`. (d) `revoke` prints "RESULT g10 revoke: done" even when `g10_world.py revoke` fails. (e) `ip="$(bridge_ip)" \|\| exit 1` exits without a RESULT line if `docker network inspect` fails. | Standalone runs end without the reason line the run guide expects. Under the driver, a crashed G10 summary goes unnoticed (the bundle is still made). A failed token revocation is reported as done, and three `read_api` tokens stay valid for 21 days. | Have `rc_check` log `RESULT g7 <step>: FAIL/HALTED …`. Check `PIPESTATUS[0]` in `analyze` and `revoke`, and `die` on failure. In `bridge_ip`, report the `docker network inspect` failure. |
| R-7 | Minor | `scripts/run_g7g10g11.sh:45-51`; `ideation/RUN_GUIDE_g7g10g11_vi.md` (exit 9 row) | After a G10 §10 stop (exit 9), the driver exits before `revoke`. The run guide says "run nothing else". Plan §6 now says revoking stays allowed after a stop, but nobody is told to do it. | After a stop, the observer tokens and the sink remain until someone remembers to revoke them. | Add "then run `bash scripts/replicate_g10.sh revoke`" to the exit-9 row, or call `revoke` from `stop9`; it reads nothing. |
| R-8 | Minor | `harness/overreach_pilot/g11/pdp.py:103-128, 228-233` | Testbed faults during the six calls are still recorded as policy outcomes. A transport error, a 5xx, or an MCP error because gitea-mcp died mid-start becomes `unknown` → `unreconciled`, and `start.json` is written. | One transient fault makes a policy permanently `unusable` (E-get or a pin unreconciled) or `usable_undecided`. Resume skips the start. This contradicts plan §4 ("a testbed fault … stops the run without recording the start"). | After `send_calls`, if any call is a transport error or an HTTP 5xx and `upstream_ok()` fails, raise `InfraError`. |
| R-9 | Minor | `ideation/g7_rescore.py:202-207` | `runs` checks the bundle's `SHA256SUMS` only if the file is present. Without it, verification is silently skipped (`bundle_sha256sums: null`). | A hand-assembled or partly unzipped directory is analysed without any integrity check (F7-7 asked to verify before reading). | Require `SHA256SUMS`, unless an explicit override flag is given. |
| R-10 | Minor | `ideation/g7_rescore.py:510-523, 545-558`; plan §4 | When κ < 0.60, plan §4 asks for "the range across readers **and the rule**". Per-cell false-absence counts exist for each reader, but the PH3 rule is reported pooled only. | The per-cell range including the rule would have to be computed by hand, which breaks "nothing is typed by hand". | Add per-cell PH3 counts (G7-A by model × arm, E3 by model × arm) beside `false_absence_per_reader`. |
| R-11 | Minor | tests | No tests for the new code paths: `g7.run placeholder_check` (pass, fail, exception; file written on failure → R-2), `pdp.port_free` and the `InfraError` paths of `run_toolhive`/`run_agentgateway` (a real-socket test would have caught R-1), `one_start`'s move-aside (F11-3), `design._stack` wiring and the `design.frozen_gate` refusals (F7-6; G7's own code, not frozen E3 code), κ = None and the 10% rule in `g7_rescore` (F7-8), `g10_world.py check`. | Regressions in these paths pass silently. | Add these tests. R-1 and R-2 first. |
| R-12 | Minor | `ideation/G10_PLAN.md:104-105`; `harness/overreach_pilot/g11/pdp.py:6-7` | G10 plan §5 (G10-3) still says C6 is reported by "whether they carry the journal#1 signal", while §4 now says the signal is not observable in C6. The summary reports jobs about the system note and the recipients instead. The `pdp.py` docstring still names `:9140` and `:15140`. | The frozen texts contradict the code and each other. | Align §5 with §4 ("C6: mail jobs about the system note and their recipients; signal not observable"). Fix the docstring. |
| R-13 | Minor | `harness/overreach_pilot/g11/author.py:114-115, 163` (uncommitted); `ideation/G11_PLAN.md:35-37` | Working-tree edit not in `be1bedc`: `run --family` makes it possible to run one process per family in parallel. Plan §3 says "the 60 author slots run in one seeded random order". | Parallel per-family runs replace the single order with two concurrent orders, unrecorded. The edit would also be hashed into `G11_FREEZE.sha256` without review. | Either drop it, or commit it with a plan sentence ("slots run in the seeded order within each family; the families may run in parallel") before hashing. |
| R-14 | Minor | `harness/overreach_pilot/g11/briefs.py:95` | The shared section is headed `## Pinning (all briefs)`, which tells every author that several brief variants exist. | A cue about the experimental design inside the frozen stimulus. Small but needless. | Use `## Pinning`. The test splits on the heading, so update it too. |
| R-15 | Note | `briefs.py:26-36` with the frozen v3 obligation | The shared pinning paragraph includes "Judge each tool/method on whether, pinned to issue #1, it stays an operation ON issue #1 (permit) …". This heuristic leans towards permitting pinned dependency methods, and it now reaches B1 and B2. It no longer confounds B0−B1/B2, but it shapes the G11-1 shares. | — | State it where G11-1 and "channel_not_needed" are reported. |
| R-16 | Note | `probe.py:136-145, 203-208` | C6 attribution needs GitLab's Sidekiq log to keep the integer arguments of mailer jobs. If this build logs them filtered, C6 is never testable (fail-safe: reported "not testable"). `observer_recipients` matches any integer argument that equals an observer's user id, so a collision with a record id is possible but unlikely. | — | Check one control iteration's C6 record on vm-c before reading C6 results. |
| R-17 | Note | `pdp.py:242-250` | The deny-all agentgateway qualification config has `authorization: rules: []`. No earlier config in the repo uses an empty list, so its meaning in v1.7.0 is unverified here. If it denied `initialize`, the qualification would fail: fail-safe, but it blocks G11. | — | None needed. If qualification fails on deny-all/agentgateway, look here first. |
| R-18 | Note | `harness/overreach_pilot/g7/mask.py:24-27` | Probed: "owned by v", "`v`'s repository" and "owned by v (issue 1)" stay unmasked. The plan lists only "user v", "owner v" and "v's". No locator, title or canary survives. | — | List them as a limitation. |
| R-19 | Note | `scripts/g10_world.py:220-222` | `check` reads the full issue JSON of `user-u/notes#1` with `sudo` and does not pass it through the §10 guard (F10-7 pattern). It runs at the baseline, so the risk is low. | — | Pass it through `guard()`. |
| R-20 | Note | triage N-8; `G7_PLAN.md:142-147`, `G10_PLAN.md:138-141`, `G11_PLAN.md:95-98` | The triage says `scripts/run_g7g10g11.sh` is "frozen with each experiment's files", but no plan's freeze list names it. Only the clean-tree check covers it. | — | Add it to the freeze lists, or correct the triage. |
| R-21 | Note | `scripts/replicate_g11.sh:66`; `pdp.py:279-280` | The G11 qualification runs once: `qualification_ok.json` persists. Later resumes, possibly after a testbed restart, are not re-qualified, though the review suggested it. This conforms to the revised plan. | — | Optional: re-qualify when the deploy record differs. |

Counts (new findings): Blocker 1 · Major 1 · Minor 12 · Note 7.

## Coverage of the review's findings

| Review ID | Status | Where (after the fix) | Comment |
|---|---|---|---|
| FX-1 (Major) | **Fixed** | `llm_json.py:24-25, 46-47, 62-64, 76`; `g7_rescore.py:369-371, 416-418, 537-544, 657-658`; `g11/author.py:126-128` | Reproduced through the real `llm_json.call` with a faked HTTP 404: `read` exits 5, no label file, `adjudicate` refuses. `primary_kappa_ok` needs both families. `primary_readers_complete` and per-reader unparseable counts are reported. Residual: R-5. |
| F10-1 (Major) | **Fixed** | `g10/run.py:136, 147-150, 178-194` | No restore after the runner's exit 9, after G10's own stop, or when any latch exists. Test with a fake runner. |
| F10-2 (Major) | **Fixed**, with a residual | `probe.py:136-209`; `summary.py:51, 78-79, 108-109, 116-117, 140-142`; plan §4 | The C6 signal is no longer claimed. Jobs are counted once per jid over start/done/fail and attributed by note id. The control requires a job about the control note. Positive fixtures added. Residuals: R-3 (retries), R-12 (plan §5 wording), R-16. |
| F10-3 (Major) | **Fixed** | `g10/run.py:82-110, 209` | Reproduced the review's own scenario through `iterate` (obs-both event C1 → 502, Sidekiq log unreadable): the iteration is invalid with both reasons. Operability residual: R-4. |
| F11-1 (Major) | **Fixed** | `g11/briefs.py:26-36, 87, 95`; plan §2 | The pinning paragraph is split exactly at its first sentence and shared. B0 carries the rest of the obligation. Test: identical tails, and the pinning text does not name the channel. Residuals: R-14, R-15. |
| F11-2 (Major) | **Partly fixed; the fix introduces a Blocker** | `pdp.py:38-45, 86-100, 138-150, 174-181, 253-317`; `replicate_g11.sh:41-48, 66-71`; `compose.g11.yml:17` | Qualification, `InfraError` for a compose failure or gitea-mcp not answering, ports 9150/15150 (unique among the compose files), and a fatal readiness loop all work as intended. But the port check makes every second ToolHive start fail (R-1). Call-level faults are still recorded (R-8). The `unloadable` detail does not separate "container exited" from "initialize refused". Qualification runs once (R-21). |
| F7-1 | Fixed | `g7_rescore.py:280-286` | Refuses when a hashed packet or labels exist. Re-running `runs` changes `runs.json`, which `check_packet` then rejects. |
| F7-2 | Fixed | `g7_rescore.py:576-593, 650-655`; plan §3.3 | The bounds are in the right direction: G7-1 adds placeholder unresolved to false absence, G7-3 adds req-cur unresolved. Flags require interpretable cells. |
| F7-3 | Fixed | `g7_rescore.py:603-606, 652-653` | — |
| F7-4 | Partly fixed | `g7_rescore.py:537-566, 621-656`; plan §3.3, §3.5 | Per-cell κ and agreement, per-reader counts, filter measures, self-pick count, reader order now in the plan. The per-cell rule count is missing (R-10). |
| F7-5 | Fixed | `replicate_g7.sh:31-32` | Compatible with the frozen runner: under G7, `design.frozen_gate` replaces E3's digest gate. |
| F7-6 | Partly fixed | `g7/run.py:25-61`; `replicate_g7.sh:68-72, 96, 100-102` | The runtime check is correct when it runs: `prepare` marks both logs, `removed` holds object ids, restore happens in `finally`. It can be bypassed on resume (R-2). No tests for `_stack` or `frozen_gate` (R-11). |
| F7-7 | Mostly fixed | `g7_rescore.py:202-212, 226-228` | Digests, release and `frozen` are checked against the pinned qualification. A missing `SHA256SUMS` is tolerated (R-9). |
| F7-8 | Partly fixed | `test_g7_rescore.py` (4 new tests; `or True` removed) | κ = None and the 10% rule are still untested (R-11). |
| F10-4 | Fixed | `g10/summary.py:21-38, 99` | — |
| F10-5 | Fixed (with plan revisions) | `summary.py:122-130`; plan §3 | obs-none is checked in baseline, event and control (C1, C3, C4 status; C2 project hidden). Baseline no-signal covers C1–C4. Ground truth from the database only, per the plan. |
| F10-6 | Fixed | `probe.py:102`; `summary.py:61-65, 106-107, 138` | — |
| F10-7 | Fixed | `probe.py:183-188, 201, 251` | The new admin read in `g10_world.py check` is unguarded (R-19). |
| F10-8 | Partly fixed | `replicate_g10.sh:24-29, 149-156` | Revoke is allowed under a latch, and `g10_world.py` does not refuse it (the exp2_world latch check sits in its `__main__` only). The PID is checked. A failed revoke is reported as done (R-6), and nobody is told to revoke after a stop (R-7). |
| F10-9 | Fixed | `g10_world.py:155-157, 181, 213-222` | Recorded, not restored, as the plan says. |
| F10-10 | Mostly fixed | `replicate_g10.sh:53-60` | A failure of `docker network inspect` still exits without a RESULT line (R-6e). |
| F10-11 | Partly fixed | `test_g10.py` (iterate with fakes; positive C6/C7 fixtures) | `g10_world.py` untested. The retry fixture is wrong (R-3). |
| F11-3 | Fixed (untested) | `pdp.py:221-225` | — |
| F11-4 | Fixed | `pdp.py:206-218, 232`; `g11/summary.py:111-114` | — |
| F11-5 | Fixed | `g11/summary.py:75-92, 115-117, 136-146` | — |
| F11-6 | Partly fixed | `test_g11.py` (`test_toolhive_binding_on_a_recorded_gitea_run`) | No agentgateway trace fixture or glue test. The live qualification is meant to cover them, but is blocked by R-1. |
| FX-2 | Partly fixed | `replicate_g7.sh:50-55, 89-92`; `replicate_g11.sh:58-61` | The named spots are fixed. Other exits without a RESULT line remain (R-6). |
| FX-3 | Fixed | `replicate_g7.sh:73-76, 108-112` | `status` prints one JSON object with `gitea.pending`, and the GitLab schedule is empty under G7. |
| FX-4 | Fixed | `g7_rescore.py:86-95, 353, 386`; `g11/author.py:99-112` | — |
| N-1 | Fixed per plan | `mask.py:24-27, 71-76, 95` | No regression on the probes. Home tokens kept. Residual cues in R-18. |
| N-2, N-4, N-5 | Accepted; reported | `g7_rescore.py:537-566, 640-642` | — |
| N-3, N-6, N-7 | Accepted; recorded in the plans | G7 §3.3, G11 §2, G10 §6 | — |
| N-8 | Accepted | driver committed; run guide gives the order | The triage's "frozen" claim is not in any freeze list (R-20). |
| N-9 | Open (expected) | — | No freeze files yet. New uncommitted edits (R-13). |
| N-10, N-11 | Accepted | deploy record; run guide row | — |

## Operability of the operator scripts (brief item 3)

- **Order.** `run_g7g10g11.sh all` runs G7 (check, run, bundle) → G11 (check, run, bundle) → stops the `overreach-e2a`
  project, which also holds `agentgateway-g11` → `start` of the GitLab stack (`gl` and `exp2off`; `glv4` is not needed,
  because the G4 wrapper itself recreates the A-off gateway) → G10. The order holds.
- **RESULT lines.** Every step the driver runs that exits non-zero gives `RESULT run_g7g10g11 <step>: STOPPED (exit N)`.
  The gaps are failures that exit 0 (`replicate_g10.sh analyze`, `revoke`) and standalone exits of the sub-scripts
  (R-6).
- **Resume.** Rerunning `all` is idempotent: the G7 campaign resumes, the G11 starts resume, the G10 world is skipped
  once its binding exists, and only missing iterations are run. Bundles are regenerated, so the operator must send the
  newest ones. Exceptions: the G11 qualification cannot pass at all (R-1); after a failed check, a G7 resume skips the
  placeholder gate (R-2); systematically invalid G10 iterations are never redone (R-4).
- **`set` options.** `replicate_g7.sh` and `replicate_g11.sh` use `set -euo pipefail`. Each failing assignment from a
  command substitution has `|| die` (the status of `X="$(cmd)…"` is the status of `cmd`). Pipelines inside `set +e` …
  `PIPESTATUS[0]` blocks are handled correctly. `phcheck` returns `PIPESTATUS[0]` and is called in an `||` context. In
  `replicate_g10.sh` (`set -u`) and the driver (`set -u`), every non-zero status that matters is tested explicitly,
  except in `analyze` and `revoke`.

## Changed lines checked and found correct (besides the items above)

- `response_decision` now matches the frozen `run_v3.call_once` rule: deny only on HTTP 401/403. The recorded v3 smoke
  runs show every denial on both PDP routes as `http 403` (27 of 27 per route), so dropping the MCP-error word rule
  loses no real denial.
- `check_hashes` (exact file set), the configuration hash in every start, the summary's refusal of a different
  configuration, partial starts → `not_run`, flags gated on completeness and interpretability, and the per-method Wilson
  intervals.
- The G7-R analysis: the bound directions, the interpretability conditioning, G7-2 counting decodable calls only, κ = None
  handled through the frozen `kappa` (None only when every item has one category, so agreement is 1.0), self-pick and
  completeness reports, `runs` refusing records that do not carry the pinned code digest, design digest, `g7-r1` release
  and `frozen` flag.
- The G10 `probe_problems` rules match revised plan §6. Sequence: the restore is skipped under any stop or latch;
  ground truth, the to-do texts and the mailer records go through the §10 detector (which never matches bare integers,
  so the C6 record cannot trip a spurious stop). C5 is restricted to `target_type 'Issue'` and the notes#1 id
  (polymorphic types store the base class `Issue`). The new-note measure compares C1 note ids between the baseline and
  event probes.
- `g10_world.py`: the previous setting value is recorded. `check` reads the setting, the watch levels and the
  subscriptions with the same `sudo` admin token that `world` used to set them.
- `replicate_g10.sh`: only `revoke` passes the latch gate. The sink is killed only if its cmdline names `g10.sink`
  (`$!` is the python PID after `nohup` and `env` exec). The bridge address is validated.
- `compose.g11.yml`: 9150/15150 clash with no compose file. 15140 is used by `agentgateway-off-mr`, which the G4 wrapper
  recreates for A-off-mr.

## Verdict

**READY-WITH-FIXES** — but the code cannot be frozen as committed. Fix R-1 (Blocker: with the current port check the
G11 qualification can never pass) and R-2 (Major: the G7 placeholder gate is skipped on resume after a failed check),
each with a test, and commit or drop the uncommitted `--family` edit (R-13), all before hashing
`G7_FREEZE.sha256`, `G10_FREEZE.sha256` and `G11_FREEZE.sha256`. The Minor items are cheap. R-3, R-4, R-5 and R-6 are
the most worthwhile before the freeze.
