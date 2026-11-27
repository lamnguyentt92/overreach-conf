# Triage of the G7/G10/G11 code review (before the freeze)

Input: `G7G10G11_CODE_REVIEW.md` (READY-WITH-FIXES: 0 Blocker, 6 Major, 23 Minor, 11 Note; same-family reviewer,
provisional). Each finding was checked against the code before a decision. All Majors are confirmed and fixed; the plans
are revised where the code now does something the r1 text did not say (they are not frozen yet, so these are plan
revisions, not deviations). F11-1 implements what plan §2 already required ("the same hard constraints"); it needs no
new decision by the author.

| ID | Decision | Fix |
|---|---|---|
| FX-1 | confirmed; fixed | `llm_json.call` raises `CallFailed` for every provider failure that is not a billing, quota or authentication refusal (and for a response without content or candidate). `read`, `adjudicate` and `author run` stop with exit 5 and record nothing for the item; resume repeats it. `analyze` reports `readers_complete` per primary reader and the flag `primary_readers_complete`; `primary_kappa_ok` needs both families. Tests: a failing reader records nothing; a failing author never makes "no policy". |
| F10-1 | confirmed; fixed | `g10/run.py`: no restore after any §10 stop (G10's own, the G4 runner's exit 9, or any latch present). Test with a fake runner that exits 9 and writes the G4 latch: one restore (before), none after. |
| F10-2 | confirmed; fixed | C6 redesigned: mailer jobs enqueued inside the window (retries of earlier jobs are outside), any status (start, done, fail), attributed to the event's system note id or the control note id through their integer arguments; methods and whether an observer's id is among the arguments. The journal#1 signal is not claimed for C6 (the log carries ids only); the summary reports "mail jobs about the system note" and "obs-notes among the recipients". The control requires a job about the control note. Positive and negative fixtures. |
| F10-3 | confirmed; fixed | `probe_problems`: every observer probe must answer as its access allows (200; obs-none 403/404; GraphQL without errors), every instance probe must complete, and both quiesces must settle; otherwise the iteration is invalid (one rerun). Test: an unsettled quiesce makes the iteration invalid. |
| F11-1 | confirmed; fixed (plan §2 as written) | The frozen v3 obligation's pinning paragraph is split off and given to all three briefs with the hard constraints; B0's intent is the rest of the frozen obligation. Test: the briefs are identical from the pinning section on; the pinning text does not name the channel. |
| F11-2 | confirmed; fixed | `pdp qualify` (not counted): the frozen v3 policies and a deny-all policy through both PDPs must give their known decisions, reconciled; `run` refuses without a passed qualification. Testbed faults (compose failure, port in use, gitea-mcp not answering) raise `InfraError`: the run stops (exit 5) without recording the start. G11's agentgateway moved to `:9150`/`:15150` (15140 is E2b's). `replicate_g11.sh` fails if gitea-mcp is not ready. |
| F7-1 | confirmed; fixed | `packet` refuses when a hashed packet or labels exist (identical → nothing to do; different → refused). Test. |
| F7-2 | confirmed; fixed | Unresolved items reported per cell; G7-1 and G7-3 flags use a bound that counts them against the hypothesis; flags are not set on cells that are not interpretable. Test. |
| F7-3 | confirmed; fixed | G7-2: `n` is the decodable calls; `unknown` reported apart; the flag is false if any exist. |
| F7-4 | confirmed; fixed | G7-5 per model × arm κ and agreement (pooled too); false-absence counts per reader set per cell (the range when κ < 0.60); adjudication self-pick count (N-2); per-reader unparseable counts (N-4); the frozen filter measures summarised; the confound of family and masking stated (N-5). The per-reader seeded order is now what the plan says. |
| F7-5 | confirmed; fixed | `replicate_g7.sh` exports `E3_INPUTS_DIGEST` = the G7 input digest, so every record and the qualification carry it. |
| F7-6 | confirmed; fixed | `g7.run placeholder-check` before the counted runs: one `get_blocked_by` through `:9120` with the seeded dependencies must show the placeholder, nothing of `v/vault#1`, and the logged removal. The frozen-gate refusals are covered by `freeze_check` tests on the reader side; the runner gate is the frozen E3 pattern. |
| F7-7 | confirmed; fixed | `runs` verifies the bundle's `SHA256SUMS`, and that every valid record carries the pinned frozen code and design digests and release. |
| F7-8 | confirmed; fixed | The vacuous assertion is replaced; tests added for provider failure, packet regeneration, unresolved bound and the freeze check. |
| F10-4 | confirmed; fixed | Interpretability over the 9 planned (route, k); missing ones listed. Test with 4 of 9. |
| F10-5 | confirmed; fixed | obs-none checked in the baseline, event and control probes (C1, C2, C3, C4); baseline no-signal over C1–C4. Plan revised: ground truth from the database; the baseline probe covers C1–C4 (C5–C7 are windowed). |
| F10-6 | confirmed; fixed | C1 records note ids; the summary reports "new note visible to obs-notes" (baseline vs event), with or without the signal. |
| F10-7 | confirmed; fixed | To-do note texts, mailer job records and ground-truth note texts pass the §10 detector; C5 restricted to to-dos on `user-u/notes#1`. |
| F10-8 | confirmed; fixed | `revoke` is allowed after a stop; the sink is killed only if `/proc/<pid>/cmdline` names `g10.sink`. |
| F10-9 | confirmed; fixed | The previous value of the setting is recorded in the binding; `check` verifies the setting, both watch levels and both subscriptions. |
| F10-10 | confirmed; fixed | `bridge_ip` reports on stderr and returns non-zero; `sink_up` validates the address. |
| F10-11 | confirmed; fixed in part | `iterate` tested with a fake backend and runner (valid path, stop path, failed probe). `g10_world.py` remains untested offline (it needs GitLab); its failure modes stop the build with a message. |
| F11-3 | confirmed; fixed | An unfinished start directory is moved aside (`.aborted_<UTC>`), never reused. |
| F11-4 | confirmed; fixed | `G11_POLICIES.sha256` must list exactly the authored files; each start records its configuration's sha256; the summary refuses a start made with another configuration. Tests. |
| F11-5 | confirmed; fixed | Every class counted apart; per-method Wilson intervals; unreconciled and unstable call counts; flags not set while any start is missing or a cell is not interpretable. |
| F11-6 | confirmed; fixed in part | ToolHive binding tested on a recorded Gitea T-req run (integer `issue_number`, every `issue_read` bound). No recorded agentgateway trace for `issue_read` with these exact calls is used; the qualification on vm-c covers the live pipeline of both PDPs. |
| FX-2 | confirmed; fixed | The `check` steps of G7 and G11 report a failing test run with a RESULT line; `docker inspect` failures die with a message. |
| FX-3 | confirmed; fixed | The G7 bundle refuses a partial campaign unless `G7_ALLOW_PARTIAL=1`. |
| FX-4 | confirmed; fixed | `read`, `adjudicate` and `author run` check their freeze file first (tests). |
| N-1 | accepted; fixed | "user v", "owner v", "v's" and a `v/` prefix before a masked token are masked. |
| N-2, N-4, N-5 | accepted | Reported (see F7-4). |
| N-3, N-6, N-7 | accepted | Recorded in the plans (adjudication retry; B2's restriction sentence and the catalog naming the methods; the G10 stop also sets the E2b latch). The parser's rejection of extra keys in `require` objects stays (the format asks for exactly `{"require": ...}`). |
| N-8 | accepted | `scripts/run_g7g10g11.sh` is committed and frozen with each experiment's files; the run guide states the order. |
| N-9 | accepted | Everything is committed before hashing. |
| N-10 | accepted | The `thv` binary's sha256 is recorded in the deployment file (no earlier reference hash is in the repository to compare with). |
| N-11 | accepted | Documented in the run guide (send the log; recovery is manual). |

Tests after the fixes: see the commit message.
