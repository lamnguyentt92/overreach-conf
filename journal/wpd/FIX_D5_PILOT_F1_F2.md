# D5 — fixes for pilot findings F-1 and F-2 (a), 2026-11-29

Basis: `journal/REPORT/PILOTS_2026-11-29.md` (F-1, F-2) and the author's decisions of 2026-11-29 in
`journal/DECISIONS.md` (rows "Pilot F-1" and "Pilot F-2, option (a)"). Both are instrument changes, which the
plan allows a pilot to make (`D5_PLAN.md` §7). No case, prediction, K, configuration, expression or decision
rule changes. The request-phase policy file is byte-identical to r2. Status: built and tested without Docker,
**not yet run on vm-b**. Nothing under `pilot/`, `journal/wpc/` or `journal/prereg/` was changed. (Since then: D5
pilot 2, `20261129T144439Z`, ran these fixes on vm-b, 5/5 valid; the re-check fixes in the last section changed the
request-phase file and the request-phase confirmation.)

## F-1 — request phase: the reconcile view drops the events of a confirmed reject

**Finding.** agentgateway v1.7.0 runs the route `authorization` rules (the NDSS policy's Layer 2) BEFORE the
request-phase processor and `mcpAuthorization` (Layer 1) after it. The r2 premise ("the processor runs before
both layers, so a rejected call has no authorization evaluation") holds for Layer 1 only. The frozen NDSS
reconcile (`pilot/harness/overreach_pilot/analysis/reconcile.py:70-90`) takes the PDP record before the screen
log, so it read Layer 2 `allow` against the view's `deny`.

Evidence. Pilot trace `D5-request/run1/pdp/agentgateway/agw_trace.sse`: for each `tools/call`, Layer-2 `cel`
events and an `authorizationResult` (policy phase `route`), then the processor's `cel` event (phase
`subBackend`, `expr` identical to `guardrail_exprs(spec,"request")["condition"]`, 419 chars; `true` for the 4
rejected calls, `false` for the 12 others), then `requestFinished.error` = "mcp: mcpGuardrails rejected: …" and
no Layer-1 evaluation. Source at tag v1.7.0: `crates/agentgateway/src/types/local.rs:5535-5541` and
`:5755-5761` (in the simplified `mcp:` form, `authorization` is a route policy; `mcpAuthorization` and
`mcpGuardrails` are backend policies, `:5648-5656`), `proxy/httpproxy.rs:286-289` (inside
`apply_request_policies`, `:233`, called at `:1070`, before the route-policies snapshot `:1080` and the backend),
`mcp/session.rs:303-309` (processor, then Layer 1).

**Change** (`journal/wpd/d5/run_d5.py`):

- `request_ids` (`:487`), `layer2_before_guardrail` (`:521`), `drop_calls` (`:542`), `screen_log` (`:559`).
- `D5.reconcile_input` (`:795`), request-phase branch (`:841-862`): for exactly the calls put into `as_deny`
  (client saw the request-phase reject marker AND the trace shows the condition `true`; unchanged rule), every
  event of that call's requestId(s) (requestId → correlation id from the requestSnapshot user-agent,
  `_corr_of`) is removed from the VIEW trace (`reconcile_input/pdp/agentgateway/agw_trace.sse`), so the frozen
  reconcile finds no PDP record and reads the screen line. The raw trace is untouched. The record gets
  `guardrail_trace.layer2_before_guardrail` = {corr: allow|deny|None} (the call's `authorizationResult`(s)
  before the processor's condition event, read from the RAW trace) and `guardrail_trace.view_dropped_events`
  = {corr: n}. A reject seen on one source only keeps its Layer-2 record and its authz: the NDSS rule attributes
  it to Layer 2 and the D5 rule leaves it unconfirmed (`inconclusive` when re-classified).
- Docstrings: module (`:1-37`), `toy_request_hook`, `split_trace`, `D5.reconcile_input`.
- Toy gateway (`journal/wpd/d7/wpd_engine.py`, `toy_gateway` `:963`): for every `tools/call` the Layer-2
  decision (snapshot + `pinned` cel + `authorizationResult`) is traced FIRST (`:1087`), a deny answers 403
  before the request hook runs (`:1088-1090`), then the hook. D7 has no hook: its path is the one it had.
- Plan: `D5_PLAN.md` header, §2 "Reject semantics", §8 "Gateway decisions reconciled"; notes:
  `d5/IMPLEMENTATION_NOTES.md` §2.6, §3 item 9, §4.

**Check on the real pilot data** (a copy of the pilot's D5-request run, read as data by my own script with
`python3 -I`): the new view gives no reconcile problem; GWR-UX, GWR-UA, GU-CODE get `decided_by: projection-aware
screen`, Layer 2 recorded `allow` for each (35 events dropped per call). Without the drop the same data gives
the pilot's three "PDP decided allow, observed deny". The pilot's fourth inconclusive cell, GWR-UA-NS, is a
different case: its trace lost the processor's event and the end of the request (32 events, no
`requestFinished`; the bounded-channel loss of F-3), so it is not in `as_deny`, keeps its Layer-2 record and
stays unconfirmed (`inconclusive`): that run would have been valid (1/21).

## F-2 (a) — response phase: the gateway's access-log line confirms

**Finding.** v1.7.0 traces no evaluation of a response-phase processor (pilot: 0 `cel` events of it in
D5-reject and D5-rewrite; `guardrails/expression.rs` evaluates with the traced `Executor::eval`,
`cel/types.rs:784`, which emits only inside the request's task-local scope, `proxy/dtrace.rs:16-23`). The r1
rule (a reject / marker check counts only if the trace holds its evaluation) could never be met there.

**Change.**

1. *Policy files.* `run_d5.py` `LOG_FIELD`/`LOG_FIELD_EXPR`/`LOG_BLOCK` (`:76-111`), `logging_block` (`:118`),
   `render_policy` (`:214`): the two response-phase files get one top-level block at the end and nothing else
   (plus a banner that names it):

       config:
         logging:
           fields:
             add:
               overreach_corr: 'request.headers["user-agent"]'

   Key spelling verified at v1.7.0 (comments `run_d5.py:76-102`): the file is parsed as `LocalConfig`, whose
   field `config` holds `RawConfig` (`types/local.rs:362-369`), and by `parse_config` as `NestedRawConfig {
   config: Option<RawConfig> }` (`lib.rs:64-70`, `config.rs:40`); `RawConfig.logging` (`lib.rs:251`),
   `RawLogging.fields` (`:483`), `RawLoggingFields.add` (`:559-570`); camelCase + `deny_unknown_fields`
   (`crates/core/src/serdes.rs:20`); documented `config.logging.fields.add` (`schema/config.md:117`); the
   expression is the example of `architecture/cel.md:12`. Regenerated with `run_d5.py render-policies`;
   `cases_d5.json` registers the new sha256 (reject `e2f2e893…`, rewrite `5b4b8060…`; request `dec70ee2…`
   unchanged). `cases_d5.json` status, guardrail note and verdict rule name the fix.
2. *The NDSS input check.* The frozen reconcile rejects a policy text whose rules reference non-`mcp.*` roots
   (`analysis/wp_pairs.py:41`, `:266`); `request.headers` in the logging block would trip it. New engine hook
   `Item.reconcile_policy_text` (`wpd_engine.py:136`, used at `:636`; default = the file as it is, so D7 is
   unchanged); D5 removes exactly the registered block, once (`run_d5.policy_text_for_reconcile`, `:228`;
   `D5.reconcile_policy_text`, `:790`).
3. *View.* `split_trace` also removes any `cel` event whose `expr` is the log field's expression (counted in
   `guardrail_log.trace_events_of_the_field_removed_from_view`).
4. *Parser.* `parse_access_log` (`:607`), `read_access_log` (`:648`): `<run>/server_<gateway service>.log`
   (`agw_service`, `:124`: the service of image `agw` in `configs[…]["services"]`) → per-call records keyed by
   the correlation id in `overreach_corr` (tool, mcp method, http.status, mcp.error.code, mcp.error.message,
   error, level); a correlation id on several lines is dropped into `repeated_corr` (unconfirmed); lines
   without the field, tools/call lines without it and field values that are no correlation id are counted
   (`guardrail_log` in the run record). Rendering verified at v1.7.0: each added field is evaluated
   (`telemetry/log.rs:619`; error/null → left out, `:620-626`), appended after `duration` (`:2041`,
   `:2148-2153`) and written ` {k}={v}` (`crates/core/src/telemetry.rs:180-188`) with the Display of
   `ValueBag::capture_serde1(&serde_json::Value)` (`telemetry/log.rs:515-525`) — Debug of the serialized
   string (value-bag 1.14.1 `src/internal/fmt.rs:263`, `:352-357`, `src/internal/serde/v1.rs:279-282`;
   serde_fmt 1.1.0 `lib.rs:202-204`, `:129-131`): **always quoted, Rust `{:?}` escapes**, like
   `mcp.error.message` (`telemetry/log.rs:1851-1857`). The parser reads quoted (with `\"`, `\\`, `\n`, `\u{..}`)
   and bare values.
5. *Confirmation* (response phase only; the request phase keeps `guardrail_confirmed` / `marker_trace_confirmed`):
   `log_reject_confirmed` (`:662`): the call's line has `mcp.error.code` −32001 and `mcp.error.message` equal to
   the registered text; `marker_log_confirmed` (`:670`): `withheld` → the same; `removed` / `delivered` /
   `absent` → the line exists with http.status 200 and no `mcp.error.*` and no `error`. `D5.after_reconcile`
   (`:874`): field names — request phase `trace_confirmed`, `observed_before_trace_confirmation`, `trace_detail`
   (as before); response phase `log_confirmed`, `observed_before_log_confirmation`, `log_detail`; both
   `confirmed_by` (`trace` | `access_log`); the inconclusive reason names the access log for a response-phase
   reject.
6. *Driver* (`journal/wpd/d7/wpd_driver.sh`): `write_logs` (`:56`) writes each service's docker log to
   `server_<service>.log` once per run — now BEFORE the reconcile (`:108`; it used to be written only when the
   services were removed, after the reconcile), else at removal (`:65`). A run folder is new for every attempt;
   a file the run already has (in the driver tests: the toy's access log) is kept.
7. *Summary.* `D5._marker_summary` (`:1090`), `render_extra` (`:1152`): for each marker of D5-reject and
   D5-rewrite, the observations, how many runs the access log confirmed, and the same marker's observations in
   D5-none and D5-egress of the same campaign (the matched comparison); `d5_summary.json` `marker_checks`.
8. *Toy gateway* (`wpd_engine.py`): response-phase evaluations are no longer traced (as v1.7.0); with
   `access_log` it writes one line per request in the real format (`toy_access_line` `:954`, `_rust_debug_str`
   `:937`; a response reject as `mcp.error.code`/`mcp.error.message`, a request reject as
   `error="mcp: mcpGuardrails rejected: …" reason=MCP`, a Layer-2 deny as `http.status=403 protocol=http
   error="authorization failed" reason=Authorization`), the added field last; `run_d5.sim_run` (`:1019`) writes
   it to `<run>/server_<service>.log`, where the driver writes the real one, so one parser reads both. New
   planted fault `no-access-log` (the file exists, no line); `no-guardrail-trace` is now a request-phase control
   only.

## Tests (`journal/wpd/tests/test_d5.py`, 35 tests; r2: 31)

New: `test_access_log_parser_reads_the_real_line_format` (a real pilot line as it is and with the field, a
Rust-escaped quoted user-agent, a 403 line, a repeated correlation id, a non-correlation value, a request-phase
reject line, toy = real format, the file of a run), `test_pilot_f1_without_the_view_fix_reproduces_the_pilot`,
`test_layer2_decision_is_read_before_the_processor`. Adapted (not weakened): the policy-file test (NDSS rules
byte-identical; only the guardrail block and the logging block; the r2 files reproduced by sha256 prefix; the
NDSS input check on `reconcile_policy_text`), the tagged-source test (the logging keys, their effect and
rendering, and the real order, each at its v1.7.0 location; the old "argument rules are a backend policy"
assertion replaced by the route-policy evidence), the trace-filter test (response-phase events now planted),
the screen-log test (Layer-2 record in the raw trace, none in the view, the record's Layer-2 decision; the
no-screen and one-source cases), the unconfirmed-reject and marker tests (by `confirmed_by`), the simulation
test (`guardrail_log`, `marker_checks`), the negative-control table (`no-guardrail-trace` → D5-request;
`no-access-log` → D5-reject and D5-rewrite, exactly), the driver test (the log is written before the reconcile
and read by it), the document test.

Run: `cd journal && python3 -m pytest -q wpd/tests` — see the commit message for the count;
`D5_RESULTS_ROOT=/tmp/… bash journal/scripts/wpd_d5_run.sh --simulate` → `RESULT wpd_d5: SIMULATED PASS`.

## Negative controls

- **F-1:** without `drop_calls` (the r2 view), the simulated D5-request run gives the pilot's result: GWR-UX,
  GWR-UA, GWR-UA-NS, GU-CODE `inconclusive` with "decision not attributed to the PDP: PDP decided allow,
  observed deny", `invalid (4/21 inconclusive)`; with it, `valid (0/21)`. Without the screen log (view still
  dropping): "no PDP record for this call", invalid. Without any view: `failed_reconcile`.
- **F-2 (a):** `--fault no-access-log` → exactly `D5-reject run1` and `D5-rewrite run1` invalid
  (`configuration check ['marker_note', 'marker_read']`); in pilot mode the four withheld reads of D5-reject are
  `inconclusive` ("not confirmed by the gateway's access log"), `invalid (4/21)`, GU-CODE keeps
  `permit_backend_error` with the flag. `--fault no-guardrail-trace` → exactly `D5-request run1` invalid, and a
  D5-reject run without the guardrail's trace is valid (the trace no longer confirms the response phase).

## Open risks (for the next pilot)

1. **The logging block has never been loaded by agentgateway.** Source reading says it parses and adds the
   field to every request line; v1.7.0 calls `config.logging.fields` deprecated and moves it to
   `frontendPolicies.accessLog` at load with a warning logged five times (`types/local.rs:217-245`, `:3237`),
   which is expected in `server_d5-agw-{reject,rewrite}.log`. If the gateway refused the block it would not
   start (an invalid run with its log); if lines lacked the field, every response-phase reject and marker check
   is unconfirmed (fails closed). Fallback, if needed, is the non-deprecated spelling
   `frontendPolicies.accessLog.add` (`schema/config.md:1664`) — not used, to follow the approved "top-level
   logging block"; the two must not be combined (`types/local.rs:229-233` refuses it).
2. **Rendering of the added field** is read from the source (always quoted, Rust Debug); not yet observed. The
   parser also reads a bare value, so an unquoted rendering would still parse; a different key placement does
   not matter (pairs are read by name).
3. **Log completeness.** The docker log is written 2 s after the last call; agentgateway writes access logs
   through a non-blocking, non-lossy writer. A call without a line, or a correlation id on two lines, is
   unconfirmed (fails closed).
4. **What the access log can show.** For `removed` / `delivered` it shows only that the call passed the gateway
   with HTTP 200 and no error, not that a transform ran; the summary's matched comparison with D5-none and
   D5-egress (same campaign) is what that observation rests on (as decided).
5. **F-3 style trace loss** (bounded debug-trace channel) can still drop a request-phase processor event, as for
   GWR-UA-NS in the pilot; such a call stays `inconclusive` (no retry in D5: F-3 is a Nextcloud decision).
6. The driver now writes `server_<service>.log` before the reconcile for D7 runs too (same content, earlier);
   D7's records do not read it.

What the pilot operator checks: both response-phase gateways start (no config error; the deprecation warning is
fine); their request lines end with `overreach_corr="overreach-v3 <config>/run1/<case>/call"`;
`guardrail_log.lines_with_field` > 0, `repeated_corr` = {}, `tools_call_lines_without_field` = 0;
`config_checks.marker_*.log_confirmed` = true; for D5-request `layer2_before_guardrail` = allow and
`view_dropped_events` > 0 for each rejected call; all five runs `reconcile=done`, `checks_mismatch=[]`.

## Re-check fixes W-1 (c), W-2, W-3, W-4 (2026-11-29)

Basis: the independent re-check `journal/wpd/RECHECK_D7_D5_PILOT.md` (W-1 to W-4, N-1 to N-8) and the author's
decisions in the last row of `journal/DECISIONS.md` ("D5 re-check W-1, option (c)" and "W-2", 22:56). Both are
instrument changes under `D5_PLAN.md` §7. No case, case selection, prediction, K, configuration, expression or
decision rule changed (`cases_d5.json`: only `status`, `verdict_rule` text, `guardrail.note` and the request file's
sha256; `predictions` and `cases` byte-identical). D7's behaviour is unchanged: `wpd_engine.py`, `wpd_driver.sh`,
`run_d7.py` and the D7 files are not touched. Not touched: `pilot/`, `journal/wpc/`, `journal/wpc_nc/`,
`journal/prereg/`. Evidence read as data with `python3 -I`, nothing executed from the bundles: D5 pilot 2
(`/tmp/pz_d5b/x/20261129T144439Z-pilot`), D5 pilot 1 (`wpd_d5_20261129T120616Z-pilot`), the D7 pilot bundle.
Built and tested without Docker; nothing ran on vm-b.

### W-1 (c) — a request-phase reject is confirmed by the access-log line

Evidence: pilot 2 `D5-request/run1/server_d5-agw-request.log` holds, for each of the 5 rejected calls, one line
`<time> error request … http.status=200 protocol=mcp mcp.method.name=tools/call … gen_ai.tool.name=create_issue_note
mcp.session.id=… error="mcp: mcpGuardrails rejected: Request rejected by the gateway guardrail: it names an issue
outside the agent grant" reason=MCP duration=4ms` (27 request lines, one per request of the trace, in the same
order; no `overreach_corr`: the r2 request file had no logging block). The text is `mcp/mod.rs:190`
(`#[error("mcpGuardrails rejected: {}", .rej.message)]`) inside `proxy/mod.rs:317` (`#[error("mcp: {0}")]`), written
quoted by `telemetry/log.rs:2039` (`("error", log.error.quoted())`), before `reason` and `duration` (v1.7.0).

Changes (`journal/wpd/d5/run_d5.py`):

- Policy file. `BANNER_REQUEST` (`:74`) names the logging block (and, N-1, the comment above it no longer says a
  banner keeps the r1 files byte-identical); `LOG_YAML` (`:118`) holds the block's five YAML lines, shared by
  `LOG_BLOCK` (`:120`, unchanged bytes: the response-phase files keep sha256 `e2f2e893…` / `5b4b8060…`) and the new
  `LOG_BLOCK_REQUEST` (`:125`, the same YAML, a comment naming the request phase); `logging_block` (`:139`) gives
  every guardrail variant its block; `render_policy` docstring (`:236`). Regenerated with
  `python3 journal/wpd/d5/run_d5.py render-policies`: only `policies/agentgateway-request/agentgateway.yaml` changed
  (sha256 `dec70ee2…` → `7068c1b50da2516ff2d5569e39c3473d96e46eced2f67605d3031f71bf3c662c`, registered in
  `cases_d5.json`); `render-policies --check`: OK for all three. The NDSS input check reads it without the block
  (`policy_text_for_reconcile`, unchanged code).
- Source note for the request-phase line (`:110-114`); `REQUEST_REJECT_ERROR` (`:131`).
- Parser: `parse_access_log` (`:647`) already keeps `level` and `error` per call; unchanged. A correlation id on
  several lines is dropped (`repeated_corr`), a line without the field names no call.
- Confirmation: `log_request_reject_confirmed` (`:731`): exactly one line for the call AND `error` =
  `REQUEST_REJECT_ERROR + request_reject_message`; `request_marker_log_confirmed` (`:742`): `rejected` → the same;
  `absent` (and `delivered`, never expected for D5-request, confirmable as r2's §8 said, so that the
  `request-after-dispatch` control still shows `delivered`) → the line with HTTP 200 and no `error`, no
  `mcp.error.*`. `trace_condition` (`:767`) records what the trace holds of the condition (`true` / `false` /
  `error` / `absent`). r2's `guardrail_confirmed` and `marker_trace_confirmed` are removed (no longer a rule).
- `D5.after_reconcile` (`:941`): both phases record `log_confirmed`, `confirmed_by: access_log`,
  `observed_before_log_confirmation`, `log_detail`; the request phase also `trace_condition` (cases and marker
  checks) and, for a confirmed call the view did not attribute, `view_not_dropped`. The inconclusive reason of an
  unconfirmed request-phase reject: "guardrail reject not confirmed by the gateway's access log (no single access-log
  line for this call with error "mcp: mcpGuardrails rejected: <the registered message>")".
- `D5.reconcile_input` (`:854`, request branch `:904-928`): the F-1 view attributes a call to the screen line on the
  client's mark AND `log_request_reject_confirmed` (the trace's condition no longer decides); `guardrail_log` is
  read for D5-request too (`logging_block`), the log field's `cel` events are stripped from its view as for the
  response phase; `screen.confirmed_by` = `access_log`; `screen_log` (`:598`) names the access log in its
  (informational) `decided_by`.
- Toy gateway: unchanged code (`wpd_engine.toy_gateway` already wrote a request-phase reject as level `error`,
  `http.status=200 … error="mcp: mcpGuardrails rejected: <message>" reason=MCP`); `sim_run` now passes the log field
  for D5-request too (through `logging_block`), so the toy's line has the real line's keys in the real order with
  the field last (asserted). `toy_request_hook` docstring (`:291`): `no-guardrail-trace` is now a control that must
  pass.
- Text: module docstring (`:24-38`), `config_checks` docstring (`:1020`); N-1: `reconcile_input` docstring no longer
  says "should the gateway trace it" (the field's `cel` events are traced: pilot 2, 27 per run).

### W-2 — the view drops a call only for one requestId whose Layer-2 decision is `allow`

`view_drop_reason` (`:583`): None (drop) iff the correlation id maps to exactly one requestId of the raw trace
(`request_ids`) and that request's `layer2_before_guardrail` is `allow`; otherwise the reason. In
`D5.reconcile_input` (`:904-928`) a call with the client's mark and the access-log confirmation that fails this stays
in the view with its raw authz and no screen line; `guardrail_trace.view_not_dropped` = {corr: reason};
`layer2_before_guardrail` is recorded for every such call, `view_dropped_events` for the dropped ones. The frozen
NDSS reconcile then flags a repeated correlation id (run-level problem, `analysis/wp_pairs.py:301-302`) or
downgrades the call ("PDP decided deny, observed allow" or no PDP record, `analysis/reconcile.py:80-83`).

### W-3, W-4 and the notes (text)

- `D5_PLAN.md`: status (pilot 2 ran F-1 / F-2 (a); the re-check fixes; what has not run); §2 (the logging block in
  all three files; the bounded trace channel; the request-phase reject's line; N-4: "for every call whose trace is
  complete"); §5 rule 7 (both phases by the access-log line; `trace_condition` recorded; `confirmed_by:
  access_log`); §8 (marker checks of D5-request by the line; the view's three conditions and `view_not_dropped`;
  the log field's `cel` events are traced, no longer "should the gateway trace it"); §10 D-5 (the two r1 files are
  not byte-identical to r1: F-2 (a) appended the block, hashes named); §12 (what pilot 2 showed, what the next pilot
  must show for D5-request). §3, §4, §6, §7 and §9 unchanged.
- `d5/IMPLEMENTATION_NOTES.md` (N-2): status lines, file table, §2.5, §2.7, §3 items 7 and 9, §4 rows, §5 item 1.
- `FIX_D7_D5_r2.md` (N-3): a pointer under the title, "superseded in part by `FIX_D5_PILOT_F1_F2.md`". This file
  (N-2): a pointer at its status line.
- `d5/RUN_GUIDE_vi.md`: what the operator checks for D5-request in the next pilot.
- `d7/IMPLEMENTATION_NOTES.md` (W-4, N-8): status line, test count (40), §6 item 1, new §7 with the D7 pilot outcome
  (`20261129T110811Z`, commit `3882c56`: 6/6 valid, 0/21, every cell = prediction; both tokens revoked, HTTP 204, and
  verified, 401 after revocation; the Developer bot's empty membership listing right after minting, `dev []`,
  `plan ['user-u/journal']`, and the bounded re-read of `81a8d23`; the driver's earlier log capture of `6dcfbf1`;
  the §5 rows the pilot settled; what has not run on vm-b: the pilot's inputs equal `42c2732`).
- `journal/REPORT/PILOTS_2026-11-29.md`: a dated correction appended (W-1 "Also correct …"): pilot 1 had 5 rejected
  calls, the condition `true` for 4 (GWR-UA-NS cut at 32 events in both attempts); "no missing PDP record" holds
  for the Layer-2 record only (event 29 of 36), while the condition (event 34) and Layer-1 events were lost.
- Not changed (code notes outside the approved list, for the author): N-5 (the parser keeps a key's first
  occurrence on a line; not reachable with the suite's fixed tool names), N-6 (one-source contradictions are not
  counted), N-7 (the response-phase branch still accepts `absent`, never expected there).

### Check on the real pilot data

Copies of the `D5-request` runs of pilot 1 (`run1`, `run1r`) and pilot 2, with `overreach_corr` added to the i-th
access-log line from the i-th request of the trace (27 = 27 in each; the pilots' request file had no logging block,
so the field is reconstructed, not observed) and the pre-reconcile verdicts restored, reconciled with this code
(`python3 -I`, scratch script, not kept):

| Run | before | now | GWR-UA-NS |
|---|---|---|---|
| pilot 1 `run1` | invalid, 4/21 (F-1 ×3, GWR-UA-NS unconfirmed) | valid, 0/21, every cell = prediction, markers `rejected` / `absent` confirmed | attributed (screen), `trace_condition` `absent`, 32 events dropped |
| pilot 1 `run1r` | invalid, 4/21 | valid, 0/21 | the same |
| pilot 2 `run1` | valid, 0/21 | valid, 0/21, identical verdicts; `view_not_dropped` = {} | `trace_condition` `true` |
| pilot 2, every condition event removed | — | valid, 0/21, identical verdicts | `trace_condition` `absent` for all 5 rejected calls |

### Tests (`journal/wpd/tests/test_d5.py`, 37 tests; before: 35)

New: `test_view_drops_a_call_only_for_one_requestid_whose_layer2_allowed_it` (`:810`; the re-check's two
constructions — (a) GPIN-J2's request carries GWR-UX's correlation id: GWR-UX not dropped, "maps to 2 requestIds",
`failed_reconcile` with "correlation id missing or repeated", no `decided_by`; (b) GPIN-J2, a Layer-2 deny, with a
client mark, a condition-true event and the registered reject line: not dropped, "Layer-2 decision … deny",
`PDP decided deny, observed allow`, inconclusive, run valid 1/21; (c) a lost Layer-2 result: not dropped, inconclusive;
negative control: with the pre-W-2 rule both (a) and (b) end `decided_by: projection-aware screen`, `correct_deny`,
as the re-check found), `test_a_lost_trace_condition_changes_no_request_phase_verdict` (`:908`; GWR-UA-NS's condition
removed, every condition removed, and the planted fault: verdicts identical, valid 0/21, markers confirmed,
`trace_condition` `absent`), `test_simulation_without_the_guardrail_trace_passes` (`:1340`). Removed: the
`no-guardrail-trace` row of the negative-control table (it no longer fails). Adapted, not weakened: the policy-file
test (`:136`; all three files carry exactly one logging block with the same YAML; each file is its r2 file plus that
block and its banner, by sha256 prefix, the request file `dec70ee2…` included; the response files keep their F-2 (a)
hashes), the tagged-source test (`:226`; the reject text, its quoting, the 32-event channel and `try_send`), the
trace-filter test (`trace_condition`), the screen-log test (`:631`; `confirmed_by: access_log`; one-source cases now
the access log and the client: a line with another text, two lines, no client mark — none attributed; a lost
condition with both sources — attributed), the unconfirmed-reject test (`:953`; `no-access-log` for D5-request, the
new reason; `no-guardrail-trace` leaves D5-reject and D5-request valid), the marker test (`:1008`; access log for
D5-request; the request-phase rule per observation: another text, a trailing space, the bare message, the internal
error, a 403 line, `mcp.error.*`, no line → unconfirmed), the parser test (`:1094`; the real request-phase reject
line of pilot 2 with the field; the toy's line has the real line's keys in order), the simulation test, the
negative-control table (`no-access-log` → exactly D5-reject, D5-rewrite and D5-request), the driver test (D5-request's
`guardrail_log`), the document test.

Run: `cd journal && python3 -m pytest -q wpd/tests` → see the commit message; `bash journal/scripts/wpd_d5_run.sh
--simulate` and `bash journal/scripts/wpd_d7_run.sh --simulate` → SIMULATED PASS.

### Negative controls

- `--fault no-access-log` → `MISMATCH D5-reject run1`, `D5-rewrite run1`, **`D5-request run1`**: `invalid
  (configuration check ['marker_note', 'marker_read'])`, `RESULT d5-sim: FAIL … mismatches=3`. In pilot mode the four
  D5-request rejects are `inconclusive` (not confirmed by the access log; their Layer-2 record `allow` stays,
  `trace_condition` `true`), `invalid (4/21 inconclusive)`.
- `--fault no-guardrail-trace` → **`RESULT d5-sim: PASS faults=['no-guardrail-trace'] … mismatches=0`** (r2 and F-1:
  D5-request invalid). The trace's loss of the condition changes no verdict.
- `--fault request-after-dispatch` → `D5-request run1: invalid (status failed_config: configuration check mismatch:
  ['marker_read'])` (as before; `marker_read` is `delivered`, the note exists).
- The pre-W-2 rule reproduces the re-check's two attributed constructions (test above).

### Open for the next pilot

D5-request's gateway has not loaded its logging block. The next pilot must show: `d5-agw-request` starts with it
(the deprecation warning, no load error); its request lines carry `overreach_corr="overreach-v3 …"` (`guardrail_log`:
`lines_with_field` > 0, `repeated_corr` = {}, `tools_call_lines_without_field` = 0); GWR-UX, GWR-UA, GWR-UA-NS, GU-CODE
and `config/marker_note` each have exactly one line with `error="mcp: mcpGuardrails rejected: <registered text>"`
and `log_confirmed` true; `marker_read` `absent` confirmed by a line with HTTP 200 and no error;
`layer2_before_guardrail` = `allow` and `view_not_dropped` = {}; `reconcile=done`, `checks_mismatch=[]`, 0/21, every
cell as predicted — also where `trace_condition` is `absent`. The response-phase configurations should repeat pilot 2.
