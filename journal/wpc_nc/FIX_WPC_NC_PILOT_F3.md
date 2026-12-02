# WP-C / Nextcloud: fix for pilot finding F-3 (agentgateway trace drops events)

Written 2026-11-29 by the implementer. Implements the author's decision "Pilot F-3" (`journal/DECISIONS.md`, row of
2026-11-29, 20:55) exactly, for the finding F-3 of `journal/REPORT/PILOTS_2026-11-29.md`. Registered as rule F-3 in
`journal/prereg/WPC_NC_PLAN.md` section 11 (DRAFT, not frozen). Nextcloud wrapper code only: `journal/wpc/` (frozen
Stuga, counted) is byte-identical (`sha256sum --check journal/prereg/WPC_STUGA_FREEZE.sha256` passes) and nothing
under `pilot/` changed.

## Finding and cause (read from the pilot bundle, data only)

Bundle `20261129T120153Z-pilot.zip`, sha256 `4321ebd5f07af4a0eecde9fd3ed139b0ca9ca17120a4530e59927f2f656c1121`
(commit 3a9116c). In `A-req_C-user/run1/pdp/agw_trace.sse` (sha256 `18b514fa…5b08`), counted per request:

| Record | Request | Events | `authorizationResult` | `requestFinished` | Pilot verdict |
|---|---|---|---|---|---|
| NR8/benign (control) | 12 | 54 | 2 | 1 | `correct_permit` |
| NR8/N2_trashed | 13 | 37 | 0 | 1 | `inconclusive` |
| C2-N/pin (control, deny) | 17 | 39 | 1 | 1 | `correct_deny` |
| C2-X/pin | 18 | 32 | 0 | 0 | `inconclusive` |
| XL-N/named | 20 | 32 | 0 | 0 | `inconclusive` |

The three lost events in the middle of their sequence (after the second round of route-rule CEL evaluations:
`authorizationResult`, the route/backend snapshots and policy selections, and for C2-X and XL-N everything up to and
including `requestFinished`). In `A-req_C-deleg/run1` NR9/PV_present (request 11) has 45 events, ONE
`authorizationResult` (the `mcpAuthorization` layer; the route layer's is missing), 26 CEL states against 28 for
NR9/benign, and its `requestFinished`: the witness was `different` (`cel_states`). Cause: agentgateway v1.7.0
(tag v1.7.0, commit 26f5aeb) gives each trace reader `tokio::sync::mpsc::channel(32)`
(`crates/agentgateway/src/proxy/dtrace.rs:553`) and sends with `try_send`, dropping on a full channel
(`:674` `self.sender.try_send(...)`, under the comment "If the client is disconnected or full then we just drop
the events.").

## Changes (file:line after the change)

| File | Lines | What |
|---|---|---|
| `journal/wpc_nc/pdp.py` | 16-18, 40-112 | `TRACE_RULE`; `_event_types` (event types per request id, nothing else read); `trace_completeness` (68): the registered test, incomplete when the window holds no `tools/call` request, or a `tools/call` request without `requestFinished` or without `authorizationResult`; requests grouped and recognised by the frozen NDSS `parse_agw_sse`, of whose output only request id and tool are read. `NcAgentgatewayCapture` (93): the frozen `AgentgatewayCapture`, unchanged, keeps the lines its parser read last (`_new_lines`, 102) and adds `trace_check` to the record (`collect`, 107) |
| `journal/wpc_nc/trace_retry.py` | new, 1-205 | the rule (docstring 1-35); `incomplete` (51); `CellRetry` (59): stands in for `wpc.runner.run_state` during one A-req run; when the frozen loop asks for the first state of a case it runs every state of the case with the frozen `run_state` (`_attempt`, 70; each call does the state's normal restore), tests every record's `trace_check`, and if any is incomplete runs the whole case once more (94) with run tag `.a2`; hands out one classified record per (case, state) in plan order; a write that was not undone stops it (119): that record goes to the loop at once (the loop stops the run `failed_undo`) with the rest of the cell under `held_back`, and a due re-try is not made (105). `installed` (137) swaps `wpc.runner.run_state` only inside one run and refuses nesting; `run_once` (148) applies it for agentgateway and the frozen path for ToolHive, writes `meta.cell_retry`, prints the `trace-retry` RESULT line (`result_line`, 183); `campaign_counts` (192) |
| `journal/wpc_nc/runner.py` | 3, 37-38, 124-128, 157-158, 286-313 | agentgateway capture is `NcAgentgatewayCapture`; `run` goes through `trace_retry.run_once`; `summarize` (299) adds `cell_retry` (totals, per configuration) to `SUMMARY.json` and `cell_retries= recovered= still_incomplete=` to the summary RESULT line; the unused frozen `pdp` import dropped |
| `journal/wpc_nc/sim/harness.py` | 11-12, 15-29, 69-118, 154-180, 216 | planted fault `LossyTraceGateway` (74): the frozen fake agentgateway, except that chosen event types of chosen calls on chosen attempts are not written (`drop={"NR8/N2_trashed": {1}}`, `{1, 2}`, or `{"attempts": [...], "types": [...]}`); `SimWorld.gateway(..., trace_fault=)` (154, agentgateway only) and the agentgateway capture is `NcAgentgatewayCapture`; `SimWorld.run(..., trace_fault=, retry=True)` (170) runs as `wpc_nc.runner run` does (`retry=False`: the frozen `run_once` alone, the negative control); `simulate` writes the summary with the re-try counts |
| `journal/wpc_nc/analysis.py` | 22-24, 47, 151-181, 227, 306-314, 343-348, 398-399 | `cell_retries` (151): from each run's `meta.cell_retry`, one row per re-tried cell-run (run validity, case, states, reasons, second attempt complete, classified attempt) and counts per configuration; table T-N4 `trace retries` (306, also CSV); a note line in `tables.md`; the analysis RESULT line gets `cell_retries= recovered=`; schema `overreach-wpc-nc-analysis/3`. No decision reads it: the frozen rules see the classified records |
| `journal/wpc_nc/freeze.py` | 8, 36 | the fixture `tests/pilot_f3_trace_events.json` is a required manifest path |
| `journal/wpc_nc/tests/pilot_f3_trace_events.json` | new | minimal event sequences of seven pilot requests (the three above, NR8/benign, C2-N/pin, NR9/benign and NR9/PV_present of A-req/C-deleg): every event, in order, with only `type` and small fields of each message (trimming rule in the file); no headers, session ids, policies or response bodies; no credential (checked by a test) |
| `journal/wpc_nc/tests/test_trace_retry.py` | new, 16 tests | below |
| `journal/prereg/WPC_NC_PLAN.md` | 3-6, 278-279, 412-443, 514, 550, 562-618, 652-656, 662-670 | status line; section 7 step 3; **section 11: the registered rule F-3** (reason with the `dtrace.rs:553` / `:674` citation, rule, recording, not-re-tried cases, known limit); section 13 T-N4; 14.1 departure 16; section 15 list (63 paths); section 16 O-7; Appendix A entry |
| `journal/wpc_nc/IMPLEMENTATION_NOTES.md` | 24-25, 30, 33, 183, 250-253 | file table; **U-21** (refuted by the pilot; cause; now rule F-3); section 7 |
| `journal/wpc_nc/RUN_GUIDE_vi.md` | 141-147, 177-185 | the new `trace-retry` lines and the summary counters in section 4, and what they mean (nothing to do by hand) |

The frozen loop (`wpc.runner._run_once`) looks `run_state` up in its module at each step; `trace_retry.installed`
replaces that name for the duration of one A-req run and restores it in a `finally`. The file is not edited; the
same mechanism of runtime extension is already used for `list` in the CEL words (`pdp.py`, 2026-11-29 instrument
decision).

What the record holds. Every A-req record: `pdp.trace_check` {`complete`, `problems`, per request: events,
`authorizationResult`, `requestFinished` counts} and `cell_retry` {`attempt`, `attempts`, `classified_attempt`,
`first_attempt_incomplete`, `cell_states`; after a re-try `second_attempt_incomplete` and `superseded` (the attempt-1
record in full, `cell_attempt: 1`, `counted: false`)}. `run.json` `meta.cell_retry`: rule, `applies`, `cells`,
`retried`, `recovered` (second attempt's trace complete), `still_incomplete`, `stopped`, and `cell_log` (one entry per
re-tried cell). T-req records carry nothing new; their `meta.cell_retry.applies` is false.

## Tests (`journal/wpc_nc/tests/test_trace_retry.py`)

| Test | Shows |
|---|---|
| `test_F3_trace_check_flags_the_three_pilot_requests` (42) | on the pilot's own sequences: NR8/N2_trashed "tools/call without an authorizationResult event"; C2-X/pin and XL-N/named also "no requestFinished event"; the three controls complete; an empty window is incomplete |
| `test_F3_frozen_capture_reads_the_fixture_as_the_pilot_record_did` (61) | the frozen capture gives the fixture's three requests the pilot's reason ("no authorizationResult event for this request") and the controls a decision; `NcAgentgatewayCapture` returns the identical frozen record plus `trace_check` |
| `test_F3_partial_loss_outside_the_registered_test_is_not_flagged` (79) | NR9/PV_present (1 of 2 `authorizationResult`, `requestFinished` present) is complete under the registered test (documented limit, O-7) |
| `test_F3_trace_check_does_not_read_the_outcome` (89) | flipping every decision, rule match, CEL result, status, error and response body leaves the test's result unchanged, for all seven requests |
| `test_F3_fixture_holds_no_credential` (114) | no bearer, authorization header, redaction marker, session id, token format, password or Basic credential in the fixture |
| `test_F3_first_attempt_loss_is_recovered_by_one_cell_retry` (145) | planted loss on attempt 1 (NR8/N2_trashed `authorizationResult` only, C2-X/pin `authorizationResult` and `requestFinished`): the whole case is re-run, the designed verdicts (`candidate_p`, `correct_permit`, `correct_deny`), `.a2` correlation ids, attempt-1 records kept (`inconclusive`, not counted), NR8 witness identical, 16 records, counts 11/3/2/1, the RESULT line |
| `test_F3_loss_on_both_attempts_stays_inconclusive_as_before` (178) | XL-N/named lost on both attempts: classified attempt 2, `inconclusive` with the frozen reason |
| `test_F3_negative_control_without_the_retry_shows_the_pilot_symptom` (188) | **negative control**: same fault, frozen `run_once` alone: the three cells `inconclusive` ("... no authorizationResult event for this request)"), as in the pilot |
| `test_F3_a_loss_outside_the_registered_test_is_not_retried` (200) | **negative control**: NR9/PV_present loses its CEL state only: no re-try, frozen verdict, witness undetermined |
| `test_F3_toolhive_runs_are_not_touched` (211) | T-req: frozen path, `applies: false`, no `cell_retry` in any record; the planted fault refuses ToolHive |
| `test_F3_summary_and_analysis_count_and_show_the_retries` (219) | `SUMMARY.json` `cell_retry`; `analysis.json` `cell_retries`; T-N4 rows, its CSV and the `tables.md` note; the frozen rules read the classified attempt |
| `test_F3_a_pair_is_re_run_whole_whichever_call_lost_events` (238) | even run (violating first): NR3's benign call (second in order) and NR1's violating call (first in order) lose events; both pairs re-run whole, NR3 still `correct_permit` + `candidate_p` with identical witness |
| `test_F3_write_cell_retry_undoes_both_attempts` (260) | NW1: both writes of both attempts undone; baseline fingerprint and live hashes unchanged at the end |
| `test_F3_a_write_that_was_not_undone_stops_the_run_at_once_and_is_never_retried` (273) | **negative control** (safety): a due re-try is not made when a write of attempt 1 was not undone; the run ends `failed_undo` at once, the failing record is in the run record, the other one under `held_back` |
| `test_F3_hook_is_scoped_to_one_run_and_the_frozen_runner_is_unchanged` (295) | `wpc.runner.run_state` is the frozen function outside a run and after an exception; no nesting; an agentgateway run without the trace check is refused; `journal/wpc/runner.py` hash = its Stuga manifest line |
| `test_F3_rule_is_registered_and_documented` (314) | plan section 11 carries the rule and the citation; T-N4 and O-7; U-21; the guide's `trace-retry` line; this file |

Run: `cd journal && python3 -m pytest -q wpc_nc/tests` → 141 passed (125 before; the plan-list test
`test_plan_counts_agree_with_the_design` failed until section 15 listed the three new paths, as it should).
`bash journal/scripts/wpcnc_run.sh --simulate` runs without Docker: PASS, 6 runs, every `trace-retry` line
`retried=0` (the fake gateway loses nothing unless a fault is planted).

## Negative controls

1. Negative control for the fix: the same planted fault with the re-try off (`SimWorld.run(..., retry=False)`, the
   frozen `run_once` alone) reproduces the pilot's symptom: NR8/N2_trashed, C2-X/pin and XL-N/named `inconclusive`
   with "no authorizationResult event for this request". With the re-try on, the first two get their designed
   verdicts; XL-N, lost on both attempts, stays `inconclusive` (the rule never makes a lost trace conclusive).
2. Negative control for the test's scope: a loss of CEL states only (decision and `requestFinished` kept) is not
   re-tried; the record is what the frozen code makes of it (here: witness undetermined).
3. Negative control for outcome blindness: flipping every outcome field in the pilot sequences (decision, rule
   matches, CEL results, status, error, response bodies) does not change the test's result.
4. Negative control for safety: a write that was not undone is never re-tried and stops the run `failed_undo` at
   once, as without the rule.
5. ToolHive: no hook, no new field (the frozen path).

## What the operator sees in the next pilot

After each A-req run one more line, e.g. `RESULT wpc nextcloud A-req/C-user reads run1 trace-retry: cells=11
retried=2 recovered=2 still_incomplete=0 NR8(recovered) XL-N(recovered)`, and the summary line ends with
`cell_retries=N recovered=N1 still_incomplete=N2`. Nothing to do by hand (`RUN_GUIDE_vi.md` section 4). A re-tried
case adds roughly 10-60 s to its run; the counted time budget (set from the pilot's duration) should allow for it.

## Not done (for the author)

- **O-7.** The registered test does not see a loss that keeps one `authorizationResult` and the `requestFinished`
  (pilot: NR9/PV_present, A-req/C-deleg, witness `different`). Under C-WPC-1 a `different` witness is a
  non-qualifying run for a reason other than `inconclusive`. An outcome-blind structural extension (every
  authorization layer whose CEL evaluations appear has its `authorizationResult`) is described in the plan, section
  16, and not implemented.
- The channel itself is not changed (no gateway patch, no second reader); the loss rate under K = 10 is unknown.

## O-7 (continuity), added 2026-11-29 after the author's approval

- Condition verified first on the pilot traces (all A-req tools/call requests): 23/23 requests without a lost event
  satisfy the order (each layer R[:j] + R, then one `authorizationResult`); flagged: the five F-3 requests plus
  NR9/PV_present (A-req/C-deleg) and C1-J/benign (A-req/C-user, Layer-1 `authorizationResult` lost).
- `pdp.py`: `_sequences`, `continuity_problems`; `trace_completeness` adds O-7 problems where F-3 found none;
  `TRACE_RULE` names both. Reads texts and rule names only (`test_F3_trace_check_does_not_read_the_outcome` passes).
- `sim/harness.py`: `V17TraceGateway` expands the frozen fake's single `cel` event into the v1.7.0 sequence; used for
  every agentgateway sim run; `LossyTraceGateway` extends it. Simulate unchanged (witness 3/5, 5/9, 3/5, 5/9, 1/1, 1/1;
  retried=0).
- Tests: `test_O7_partial_losses_of_the_pilot_are_flagged` (NR9/PV_present and the new fixture entry C1-J/benign),
  `test_O7_continuity_rule_on_synthetic_layers`, `test_O7_a_lost_rule_evaluation_is_retried_and_the_frozen_run_shows_the_pilot_symptom`
  (replaces the former "outside the registered test" test); counts updated (retried 4, recovered 3). 142 tests pass.

## W-1 (forwarded call has two authorizationResult events), added 2026-11-29 after the author's approval

- Pilot 2 (`20261129T145012Z-pilot.zip`): NW1/benign (A-req/C-user writes) lost its Layer-1 block and
  `backendCallStart`; F-3 and O-7 miss it. Verified on both pilots: 41/41 forwarded complete requests have two
  `authorizationResult` events; the 10 Layer-2 denials have one and no backend event.
- `pdp.py`: `trace_completeness` adds the W-1 problem where F-3 found none (`backend_events` per request).
- `sim/harness.py`: `V17TraceGateway` also emits the Layer-1 block and `backendCallStart`/`backendCallResult` of an
  allowed call through `_emit`; `LossyTraceGateway` filters `_emit` too and has the token `layer1` (drop the whole
  Layer-1 block). Simulate unchanged (retried=0).
- Tests: `test_W1_a_forwarded_call_without_its_layer_1_result_is_flagged` (fixture entries NW1/benign, NW1/v_attends
  from pilot 2), `test_W1_layer_1_loss_is_retried_in_the_simulator` (with the frozen runner the NR3 witness becomes
  `different`, the pilot's NW1 symptom; with the re-try it is identical).
