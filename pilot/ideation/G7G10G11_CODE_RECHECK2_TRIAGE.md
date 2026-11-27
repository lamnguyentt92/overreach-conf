# Triage of the second re-check of the G7/G10/G11 code (before the freeze)

Input: `G7G10G11_CODE_RECHECK2.md` (READY-WITH-FIXES: 0 Blocker, 0 Major, 7 Minor, 7 Note; same-family reviewer,
provisional). Each finding was checked against the code before a decision; all are confirmed. This is the second and
last review loop before the freeze (the review process allows two). The fixes below were verified by tests, by the
full suite, and by stubbed runs of the real operator scripts; no third agent loop was run.

| ID | Decision | Fix |
|---|---|---|
| S-1 | confirmed; fixed | `replicate_g10.sh run`: exit 9 of `g10_world.py check` goes to `stop9` (E2b latch, RESULT "STOPPED", exit 9), so the driver revokes. Stubbed driver run: world check exit 9 → `STOPPED … in the world check`, revoke done, driver exit 9, E2b latch set. |
| S-2 | confirmed; fixed | `g10.run iterate`: a fault known before the counted write (restore not at the baseline, a baseline probe problem, the runner stopping with `failed_*` before any case) raises `PreWriteAbort`: no `iteration.json`, the directory is moved to `<out>.aborted_<UTC>/aborted.json`, exit 4. The operator script stops; on resume the same iteration runs (not its rerun). The summary lists `aborted_before_write`. Plan §6 states the rule. Tests (restore off-baseline: the wrapper is never called; runner `failed_identity`), stubbed loop run. |
| S-3 | confirmed; fixed | Every placeholder check first moves an earlier `placeholder_check_ok.json` aside (`superseded_placeholder_check_ok_<UTC>.json`), so only the latest check can open the counted runs. Test. |
| S-4 | confirmed; fixed | G10 plan §4: C6 counts jobs **created** in the window (a retried job keeps its creation time); C5–C7 sentence says the signal is not observable in C6; §7: C6 shows only that mail was prepared, and for whom. |
| S-5 | confirmed; fixed (code) | Every check writes a record with its `stage` (preflight, setup, call, done) and any error; the plan sentence is now true. Test of the three failure stages. |
| S-6 | confirmed; fixed | Driver: exit 8 or 9 prints "a stop rule fired — run nothing else; send Claude only this line". `replicate_g7.sh rc_check`: exit 8/9 → `STOPPED by the frozen E3 stop rule … send Claude only this line`. Run guide: separate rows for the G10 (GitLab, tokens revoked) and G7 (Gitea, nothing to revoke) stops. |
| S-7 | confirmed; fixed | Tests: `testbed_fault` wired into `run_toolhive` and `run_agentgateway` (each raises `InfraError` on a 502 with the upstream down); probe-check §10 path (latch, no record, no restore); placeholder-check preflight/setup/call failures; strict frozen-gate assertions (the FREEZE.lock check is asserted to pass first, then each G7 refusal and the pass with the digest); `runs` refusing an ok file not listed in the sums. The world-check exit 9 is covered by the stubbed driver run (S-1). |
| S-8 | accepted; fixed | `mcp_error` counts as a testbed fault when gitea-mcp does not answer. Test. |
| S-9 | accepted; docstring | `port_free` docstring says the TIME_WAIT tolerance holds for listeners that set `SO_REUSEADDR` (thv does). |
| S-10 | accepted; partly fixed | `runs` requires the ok file to be listed in `SHA256SUMS`. Its time is not compared with the ledger: a later passing re-check (S-3) is legitimate. |
| S-11 | accepted; guide | Run-guide row: if the dry run's only problem is `not settled`, wait 5 minutes and run the same command again. |
| S-12 | accepted; fixed | `g10_world.py check` no longer adds a missing membership; it stops with a line for Claude. |
| S-13 | accepted; fixed | `stop9` copies whichever of the G10 and G4 latches exists to the E2b latch. |
| S-14 | accepted; fixed | `|| die` on the G7 status after the runs (and a `RESULT g7 run: done` line), and on the checksum and zip steps of the G7 and G11 bundles; the G11 bundle sets the `active` directory aside with `mv` instead of deleting it. Run-guide row names "testbed fault" instead of "exit 5". |
