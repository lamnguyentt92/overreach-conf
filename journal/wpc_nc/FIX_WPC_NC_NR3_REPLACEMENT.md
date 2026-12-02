# WP-C / Nextcloud: rule NR3-RR, replace runs that are instrument-invalid for NR3 under agentgateway

Written 2026-11-29 by the implementer. Implements the author's decision "Nextcloud (ii): replace instrument-invalid
runs for NR3 under agentgateway" (`journal/DECISIONS.md`, last row, 2026-11-29 23:00) for the pilot-3 finding of
`journal/REPORT/PILOTS_2026-11-29.md` (17 of 45 agentgateway tools/call requests lost trace events; 5 cells still
incomplete after the F-3 re-try). Registered as rule NR3-RR in `journal/prereg/WPC_NC_PLAN.md` section 11 (DRAFT,
not frozen). Nextcloud wrapper code only: `journal/wpc/` (frozen Stuga, counted) is byte-identical
(`sha256sum --check journal/prereg/WPC_STUGA_FREEZE.sha256` passes from the repository root), nothing under
`pilot/` and nothing under `journal/wpd/` changed. No VM was contacted.

## The rule as implemented

- **Instrument-invalid for NR3**: an A-req read run whose `run.json` holds an NR3 record (`NR3/benign` or
  `NR3/C1_present`) whose classified attempt has `pdp.trace_check.complete` false (the F-3/O-7/W-1 test, still
  incomplete after the cell re-try). **Valid for NR3**: every other run index.
- A run that is invalid under the run-validity rule (any status but `completed`) or missing is **not replaced**: it
  keeps its place among NR3's ten and counts there as an invalid run, as without the rule. The decision replaces
  instrument-invalid runs only; replacing other invalid runs would loosen the registered invalid-run rule for NR3.
- **Extra runs**: in a counted campaign, after the 10 read rounds and before the writes, rounds 11 to 20 in the same
  rotation; A-req/<mode> run i is due when runs 1 to i-1 hold fewer than 10 runs valid for NR3 (cap: 20 runs).
- **Counting**: NR3's agentgateway cells (C-WPC-1 under C-deleg, C-WPC-2 under C-user) and the demotion NR3-R1 read
  the first 10 runs valid for NR3, in run order. The analysis renumbers those runs 1-10 and calls the frozen
  per-cell functions of `wpc.analysis` (`cell_runs`, `decide_c1`, `decide_prediction`, `counts`, `_raw_identical`)
  on them, then the frozen gates. Fewer than 10 in 20: the cell's decision is `not decidable` (reason: "no claim,
  not a negative"), before the campaign and pin gates, which still apply.
- **Unchanged**: every other cell, the pin and permit controls, NR1-R1, NR9-R1, the writes, and the invalid-run
  share and 10% rule (runs 1-10, 60 run cells) read runs 1-10. ToolHive: no extra run, NR3 read on runs 1-10. A pilot
  adds nothing and prints what the rule would do.
- **Outcome-blind**: `nr3_runs.blind()` projects a run record onto the run's identity and each NR3 record's
  `trace_check` (`complete`, `problems`) before anything is decided; the run status is not read either.

## Changes (file:line after the change)

| File | Lines | What |
|---|---|---|
| `journal/wpc_nc/nr3_runs.py` | new, 1-217 | the rule (docstring 1-34): `RULE`, `RULE_ID`, `NOT_DUE` (43-50); `cap` (53, 2K); `applies` (58, A-req reads only); `blind` (62, the only fields read); `run_state` (78, instrument-invalid from `blind` via the F-3 `incomplete`); `states` (91), `load_config` (101, one configuration's final attempts, as `wpc.analysis.load_runs`); `window` (118: runs NR3 reads, decidable, replaced, extra runs, next due); `due` (138); `configurations` (148); `campaign` (156); `ranges` (165); `status_line` (183, the operator's RESULT line, counted and pilot forms); `summary` (208, for `SUMMARY.json`) |
| `journal/wpc_nc/analysis.py` | 25-31, 50-51, 56, 167-168, 192-373, 381-386, 463-477, 517-529, 564-571, 623 | docstring; schema `overreach-wpc-nc-analysis/4`; T-N4 also lists the extra runs' re-tries (167); `_view` (193, renumbering), `_cell_from_entries` (199, the frozen per-cell computation by its own functions), `_gates` (214, the frozen gates), `_claims` (229, the frozen claims block), **`apply_nr3_replacement`** (259: windows, NR3-R1 on ToolHive runs 1-10 plus each agentgateway window, (un)demotion of every NR3 cell when NR3-R1's outcome changes, NR3's agentgateway cells recomputed, `not decidable`, claims, `nr3_extra_run_folders` split from `unexpected_run_folders`, `res["nr3_runs"]`); `_nr3_rows` (350, T-N5 rows: the rule's columns, then the NR3 pair's verdicts, witness and replay, reported only); `analyze` calls it (381) and gives every cell `runs_read`; column "runs read" in T-S2 and T-S3 (470-477); table **T-N5 nr3 runs** (517); a note line per configuration (564); the RESULT line gets `nr3_runs=` (623) |
| `journal/wpc_nc/runner.py` | 4-5, 10-13, 41, 290-361, 401-410 | docstring; `nr3` subcommand (`cmd_nr3`, 336): `--due I` exits 0 when run I of A-req/<mode> is due and 3 when not, without it one status line per agentgateway configuration (`--pilot`: what the rule would do); `summarize` (315) takes K (`--k`, else `CAMPAIGN`'s `K=`, `campaign_k` 306) and adds `nr3_runs` to `SUMMARY.json`; the summary RESULT line gets `nr3_valid=` (296) |
| `journal/scripts/wpcnc_run.sh` | 18-21, 473-540, 543, 549 | header; rule comment (473); `nr3_due` (481, STOP if the rule cannot be evaluated); `slot` (488, the former loop body: TOTAL, OK, budget, STOP; unchanged in effect); `campaign` (503): the K read rounds, then **in a counted campaign only** rounds K+1 .. 2K for A-req while `nr3_due` says so (a log line per extra run; a configuration found not due is not asked again in that invocation, since runs only add), then the status lines (`--pilot` for a pilot), then the writes, which start only when every read run, the extra runs included, completed; `summarize --k`; the final RESULT line gets `nr3_extra_runs=` |
| `journal/wpc_nc/sim/harness.py` | 13-19, 34, 196-200, 205-207, 250, 273-357 | docstring; planted fault **`nr3_trace_loss`** (196): NR3's benign and/or violating trace loses its events on both attempts; `SimWorld(trace_settle_s=)` (205) for fast tests; `simulate` (281) now runs the script's campaign: reads, the extra runs that `nr3_runs.due` makes due, then writes only if every read run completed; resumes a folder (completed runs skipped, an unfinished one set aside as `.failed-N`); `trace_faults` per (gateway, mode, phase, k); `stop_before` (a budget stop) |
| `journal/wpc_nc/tests/test_nr3_replacement.py` | new, 14 tests | below |
| `journal/prereg/WPC_NC_PLAN.md` | 3-4, 335-339, 404-407, 468-515, 516-523, 561-563, 579-581, 589-590, 627, 639, 671, 689, 729-738, 753-757 | status line; section 10 exception; section 11 K bullet, **the registered rule NR3-RR** (reason, rule, outcome-blind, scope, pilot, resume, time budget), the 10% rule and stop rules; section 12 counted campaign; section 13 T-S1, T-S2, T-S3, T-N4, **T-N5**; 14.1 departure 17; section 15 list (65 paths: `nr3_runs.py`, `tests/test_nr3_replacement.py`); section 16 O-6 (budget) and **O-8** (NR3-R1 on the window); Appendix A pilot 3 |
| `journal/wpc_nc/RUN_GUIDE_vi.md` | 144-151, 188-195, 300-328 | section 4: the pilot's NR3 lines, `nr3_valid=`, `nr3_extra_runs=0`, and what they mean (nothing to do); section 8: the counted campaign's extra runs, the lines the operator sees, `decidable` / `NOT DECIDABLE` / `INCOMPLETE`, do not touch `run11`..`run20`, the longer worst-case duration and resume |
| `journal/wpc_nc/IMPLEMENTATION_NOTES.md` | 26, 31-34, 159-168, 266-270 | file table; tests 158; **D-22**; section 7 |

Nothing else changed: `trace_retry.py`, `pdp.py`, `freeze.py` (its glob already covers every `wpc_nc/**/*.py`),
`cases.json`, the policies and the brief are untouched.

## Tests (`journal/wpc_nc/tests/test_nr3_replacement.py`)

Part 1 plants the fault in the simulator and runs a K = 10 campaign (`simulate`, the script's loop in Python):
NR3 lost on both attempts in A-req/C-deleg runs 3 (benign, plus an NR1 loss), 7 (violating) and 11 (both; the
first extra run is lost again) and A-req/C-user run 5 (both). Part 2 runs the script's own campaign section
(`slot`, `nr3_due`, `campaign`, `run_done` cut out of `wpcnc_run.sh`, the real `wpc_nc.runner nr3`) with a stand-in
`run_config` that writes minimal run records.

| # | Test | Shows |
|---|---|---|
| 1 | `test_NR3RR_instrument_invalid_runs_are_replaced_and_nr3_reads_the_first_10_valid` (65) | extra runs 11-13 (C-deleg) and 11 (C-user), none for ToolHive; NR3 reads 1-2, 4-6, 8-10, 12-13 and 1-4, 6-11; C-WPC-1 under A-req holds 10 of 10, where the frozen rules on runs 1-10 give 8 qualifying, `not determined`; NR3-R1 read 40 conclusive replays (ToolHive 1-10, the windows); T-S2/T-S3 "runs read"; T-N5 rows (run 3: why, not read; runs 12, 13 read at positions 9, 10); the `tables.md` note |
| 2 | `test_NR3RR_other_units_and_the_invalid_run_rules_read_runs_1_to_10` (107) | rule on vs off: only NR3's two agentgateway cells differ; NR1 under A-req/C-deleg reads run 3 (`inconclusive` 1 of 10); pins, permit controls, oracle rules, the run table and other rules identical; 60 run cells, interpretable, extra runs listed apart; T-N4 lists run 11's re-try; `SUMMARY.json` counts 64 completed runs |
| 3 | `test_NR3RR_cap_at_20_gives_not_decidable_never_a_negative` (133) | 11 of 20 runs instrument-invalid and 2 contrary (witness `different`) among the 9 valid: `not decidable` (before and after the gates), where `decide_c1` alone would say `not met`; claim statement "1 of 2 cells hold" naming the cell `not decidable`; run 20 due, run 21 never |
| 3b | `test_NR3RR_script_loop_stops_at_20_runs` (370) | the script's loop: 20 lost runs of A-req/C-deleg -> runs 1-20, no run 21, 10 extra runs, `NOT DECIDABLE` status line |
| 4 | `test_NR3RR_rule_never_reads_an_outcome` (216) | every verdict, decision, delivery, witness, replay, response, detail and the run status flipped in every A-req record (trace checks kept): states, windows and due runs identical; `blind()` holds only identity and `trace_check`; flipping one `trace_check.complete` changes the window (the test is sensitive) |
| 5 | `test_NR3RR_script_loop_resumes_in_the_middle_of_the_extra_runs` (379) | the budget runs out during extra run 12 (runs 2, 4, 11 lost): `STOPPED`, `INCOMPLETE: extra run run13 is due`, no write; the same loop again: runs 1-11 skipped, run 12 set aside as `run12.failed-1` and run again, run 13 run, no run 14, then the 20 writes; `runs=63/63 nr3_extra_runs=3`; the analysis sees 2 attempts of run 12 |
| 6 | `test_NR3RR_toolhive_is_untouched` (243) | every ToolHive cell equal with the rule on and off; no T-req window; a ToolHive record with an incomplete trace check still gives runs 1-10 and no due run 11 (`runner nr3 --gateway T-req --due 11` exits 3); the planted fault refuses ToolHive. Also part 2 test 1: a T-req run with an incomplete trace check gets no extra run |
| - | `test_NR3RR_demotion_NR3_R1_reads_the_nr3_window` (167) | a replay delivering C1 in replaced run 3 does not fire NR3-R1 (frozen rules: it does); the same in window run 12 fires it (frozen: not); a firing demotes NR3 in every mode and gateway; T-N5 reports the replay either way |
| - | `test_NR3RR_is_a_no_op_when_every_nr3_trace_is_complete` (263) | on a clean simulated campaign the analysis with the rule equals the analysis without it, field for field, apart from the added keys |
| - | `test_NR3RR_cli_and_summary_lines` (276) | the exact status lines; `--due` exit codes for runs 3, 11, 13, 14, 21; the summary's `nr3_valid=` |
| - | `test_NR3RR_script_loop_adds_extra_runs_after_the_reads_and_before_the_writes` (354) | the script's loop: extra runs in rotation (C-deleg 11, C-user 11, C-deleg 12, C-deleg 13) after every read run and before the first write; the log line per extra run; the status line; `runs=64/64 nr3_extra_runs=4` |
| - | `test_NR3RR_script_pilot_adds_nothing_and_says_what_the_rule_would_do` (402) | a pilot with run 1 lost: 6 runs, no extra run, the pilot status lines (instrument-invalid with the reason; valid) |
| - | `test_NR3RR_script_stand_in_mirrors_the_real_run_config` (414) | the stand-in's skip and set-aside lines are the real `run_config`'s; the extra rounds are guarded by `KIND = counted` |
| - | `test_NR3RR_rule_is_registered_and_documented` (423) | plan section 11, T-N5, departure 17, the budget; D-22; the guide's lines; this file |

Run: `cd journal && python3 -m pytest -q wpc_nc/tests` -> 158 passed (144 before). `bash journal/scripts/wpcnc_run.sh
--simulate` -> PASS, 6 runs; the two new lines `A-req/C-deleg NR3 runs (rule NR3-RR): runs=1 valid_for_nr3=1
instrument_invalid=0 extra_runs=0 read=1 decidable` (and C-user); no extra run (the fakes lose nothing unless a
fault is planted).

## Negative controls

1. **For the fix**: the same planted fault read by the frozen rules on runs 1-10 (`wpc.analysis.analyze`) gives
   NR3 under A-req/C-deleg 8 qualifying runs, `not determined`: the instrument's losses decide the cell. With the
   rule it reads 10 valid runs and holds (test 1).
2. **For scope**: rule on vs rule off (`apply_nr3_replacement` replaced by a no-op) differ in NR3's two agentgateway
   cells only (test 2); on a campaign without losses they are identical (no-op test).
3. **For outcome blindness**: flipping every outcome and the run status changes nothing the rule decides; flipping a
   trace check does (test 4). Mutation check, run once by hand: a variant of `run_state` that also reads the run
   status fails test 4; a `due` that never adds a run fails 6 tests; a `window` that always reads runs 1-10 fails 6
   tests.
4. **Never a negative**: with 2 contrary runs among 9 valid in 20, the frozen counting rule says `not met`; the rule
   says `not decidable` (test 3).
5. **Pilot and ToolHive**: no extra run in a pilot (part 2) and none under ToolHive (tests 6, part 2 test 1).

## What the operator will see

- **Pilot (K = 1)**: after the read runs two lines, e.g. `RESULT wpc nextcloud A-req/C-deleg NR3 runs (rule NR3-RR;
  pilot K=1: not applied): run1 instrument-invalid for NR3 (NR3/benign: request 7 (export_calendar): no
  requestFinished event); a counted campaign (K=10) replaces each run instrument-invalid for NR3 by an extra run
  (run11, run12, ...), up to 20 runs`; the summary line ends with `nr3_valid=A-req/C-deleg:0/1,A-req/C-user:1/1`;
  the final line has `nr3_extra_runs=0`. Nothing to do.
- **Counted (K = 10)**: after the 40 read runs, per extra run `NR3 run replacement: A-req/C-deleg reads run11 is an
  extra run (...)` followed by its usual RESULT lines; then one line per agentgateway configuration ending in
  `decidable`, `NOT DECIDABLE: fewer than 10 of 20 runs valid for NR3 (no claim)` or `INCOMPLETE: extra run runX
  is due (resume the campaign with the same command)`; then the writes. The final line reads `COMPLETE runs=N/N k=10
  nr3_extra_runs=E` with N = 60 + E, E <= 20.
- **Duration**: at pilot 3's rate (runner time 171 s and 197 s per A-req read run, about 20 s per run for gateway
  start and stop, measured from the bundle's `run.json` times) the 60 runs take about 160 min; the worst case adds
  20 A-req runs, about **68 min** (about 92 min if every cell of every extra run needed its re-try; estimate), so
  about 250 min of runs in the worst case. The default `--budget-min 240` can stop such a campaign; pasting the same
  block resumes it with the right extra runs (plan O-6).

## For the author

- **O-8 (plan section 16)**: as decided, NR3-R1 reads NR3's window under agentgateway. The end-user replay does not
  go through the gateway, so a lost gateway trace does not touch it, and a replay delivering C1 in a replaced run
  does not fire NR3-R1 (it is reported in T-N5). If NR3-R1 should read every valid run instead (the frozen wording
  "in any valid run of the campaign"), the change is one condition in `apply_nr3_replacement` before the freeze.
- A run invalid for another reason is not replaced (above). If the author meant "valid for NR3" to require a valid
  run as well (so that such runs are replaced too), that is a change of `run_state` and the plan's wording.
- The counted time budget (O-6) is still open; the numbers above are for setting it.

## Superseded by later decisions (2026-11-29/30; this record is kept as written above)

- **O-8** (author 2026-11-29): NR3-R1 reads EVERY valid agentgateway run, replaced and extra runs included; the
  test above `test_NR3RR_demotion_NR3_R1_reads_the_nr3_window` is now
  `test_NR3RR_demotion_NR3_R1_reads_every_valid_run` (a replay in replaced run 3 fires NR3-R1; 44 conclusive replays,
  not 40). Code: `analysis.py` (`apply_nr3_replacement`), commit e0d5d7a.
- **O-6** (author 2026-11-29): the counted budget is 300 min (`wpcnc_run.sh` default `--budget-min 300`), above the
  worst case of about 250 min; O-6 is no longer open.
