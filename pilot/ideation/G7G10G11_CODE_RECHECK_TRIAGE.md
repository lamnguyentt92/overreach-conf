# Triage of the re-check of the G7/G10/G11 fixes (before the freeze)

Input: `G7G10G11_CODE_RECHECK.md` (READY-WITH-FIXES: 1 Blocker, 1 Major, 12 Minor, 7 Note; same-family reviewer,
provisional). Each finding was checked against the code before a decision. All are confirmed. The plans are not frozen
yet, so the plan changes below are revisions, not deviations. No change alters a measure, a rule, a margin or the
interpretation fixed in any plan; the G10 early stop and the G7 ok-file only make existing rules enforceable.

| ID | Decision | Fix |
|---|---|---|
| R-1 (Blocker) | confirmed; fixed | `pdp.port_free` sets `SO_REUSEADDR` before `bind`, as `thv` (Go) does: TIME_WAIT sockets no longer count, a listener still does. Test with real sockets (server closes first, as the ToolHive proxy does for `urllib` clients): free during TIME_WAIT, busy while listening. The old check fails the same test (checked). |
| R-2 (Major) | confirmed; fixed | `g7.run placeholder-check` records every check and writes `placeholder_check_ok.json` only on a pass. `replicate_g7.sh run` skips the check only when that file exists; `g7_rescore.py runs` refuses a bundle without it. Tests: a failed check writes no ok file; a pass writes it; `runs` refuses a bundle with a failed check only. Plan §2.2 says so. |
| R-3 | confirmed; fixed | `probe.mailer_jobs` windows by `created_at` (falling back to `enqueued_at`). The fixture now models a Sidekiq retry (old `created_at`, new `enqueued_at` inside the window, `retry_count` 1); it stays outside. |
| R-4 | confirmed; fixed | `g10.run probe-check`: a read-only dry run of every probe (C1–C4 per observer, C5–C7, quiesce) before the first iteration; `replicate_g10.sh run` refuses to start unless it passes. `iterate` exits 4 when an iteration is invalid for any reason other than a missing ground-truth note; the operator script then stops with a FAIL line instead of spending the remaining iterations, and on the next `run` that iteration's one rerun follows. An iteration that writes no record also stops the run. Tests: probe-check pass/fail/latch; exit 4 on an unsettled quiesce; exit 3 on missing ground truth. A stubbed run of the operator loop showed: stop at the infra-invalid iteration; the resume runs its rerun, then the rest; a second resume runs nothing. Plan §6 says so. |
| R-5 | confirmed; fixed | `llm_json.call`: a Gemini 200 answer with `promptFeedback.blockReason` and no candidate is an answer with empty text (meta stop `blocked: <reason>`): unparseable, one retry, then a missing label or "no policy" as the plans say. Only a 200 without candidate and without a block reason raises `CallFailed`. Test. |
| R-6 | confirmed; fixed | `replicate_g7.sh`: `rc_check` writes `RESULT g7 <step>: FAIL/HALTED …`; the LLM-key scan fails through `die`. `replicate_g10.sh`: `analyze` checks the summary's status and writes a RESULT line; `revoke` fails (after stopping the sink) when the revocation fails; `bridge_ip` reports a failed `docker network inspect`. |
| R-7 | confirmed; fixed | The driver revokes the observer tokens after a G10 exit 9 (allowed by plan §6; it reads nothing), then stops. Run-guide row updated. |
| R-8 | confirmed; fixed | `pdp.testbed_fault`: after the six calls, a transport error or HTTP 5xx while gitea-mcp does not answer raises `InfraError` (exit 5, nothing recorded for the start). Test. |
| R-9 | confirmed; fixed | `g7_rescore.py runs` requires `SHA256SUMS` unless `--allow-no-sums` is given. Test. |
| R-10 | confirmed; fixed | `ph3_rule_per_cell`: the PH3 rule's count per G7-A and E3 cell (model × arm), beside `false_absence_per_reader`. Test. |
| R-11 | confirmed; fixed | Tests added: `port_free` with real sockets; `testbed_fault`; `one_start` move-aside; placeholder-check ok file; `design._stack` reads both filter logs and runs on Gitea only; `design.frozen_gate` refusals (missing or changed freeze file, missing digest); `cell_agrees` with κ = None (now a module function, same logic); the 10% rule blocking a G7-1 flag; G10 probe-check and the exit codes 3/4. Full suite: 587 passed. |
| R-12 | confirmed; fixed | G10 plan §5 (G10-3) now says C6 reports the mail jobs about the system note and their observer recipients, with the signal not observable. `pdp.py` docstring ports corrected. |
| R-13 | confirmed; kept and recorded | `author run --family` is committed. G11 plan §3: "slots run in that order within each family, and the two families may run in parallel"; author calls are independent, so the order affects no answer. |
| R-14 | confirmed; fixed | The shared section is headed `## Pinning`. Test updated. |
| R-15 | accepted; recorded | G11 plan §5: wherever G11-1 is reported, the shared pinning heuristic is stated with it. |
| R-16 | accepted | Check one control iteration's C6 record when the G10 bundle returns, before reading C6. |
| R-17 | accepted | If the deny-all qualification fails on agentgateway, look at its empty `rules` list first. |
| R-18 | accepted; recorded | G7 plan §3.2 lists the uncovered free phrasings of the other owner as a limitation. |
| R-19 | confirmed; fixed | `g10_world.py check` passes the issue JSON it reads through the §10 guard. |
| R-20 | confirmed; fixed | The driver and the run guide are in the freeze lists of all three plans. |
| R-21 | accepted | Qualification once, as the plan says. |
