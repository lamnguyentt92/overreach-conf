# WP-D item D5 — implementation notes

Written 2026-11-27 with the build; revision r1 2026-11-28 (fixes of `../REVIEW_D7_D5.md`, listed per finding
in `../FIX_D7_D5_r1.md`); **revision r2 2026-11-29** (the author's decisions of 2026-11-28: the label
`withheld`, the request-phase variant `D5-request`, no combined variant, the egress arm kept, write cells of
a response-phase configuration never `stopped`, marker checks confirmed by the trace, D7 and D5 frozen
together; one line per change in `../FIX_D7_D5_r2.md`); **pilot fixes F-1 and F-2 (a) 2026-11-29** (the
author's decisions on the K=1 vm-b pilot, `../../REPORT/PILOTS_2026-11-29.md`; what changed, with file:line, in
`../FIX_D5_PILOT_F1_F2.md`); **re-check fixes W-1 (c) and W-2 2026-11-29** (the author's decisions on
`../RECHECK_D7_D5_PILOT.md`; with file:line in the last section of `../FIX_D5_PILOT_F1_F2.md`). Status: the r2 build
ran once on vm-b (pilot 1, `20261129T120616Z`, not counted: every policy file loaded, both reject shapes as
registered, D5-request and D5-reject invalid for the two reasons F-1 and F-2 fixed); the F-1 / F-2 (a) build ran on
vm-b as pilot 2 (`20261129T144439Z`, commit `6dcfbf1`: 5/5 valid, every cell as predicted, `checks_mismatch` empty;
both response-phase gateways loaded the logging block, with five deprecation warnings and no error, and 27 of 27
request lines carry `overreach_corr="…"`, quoted, after `duration`). The re-check fixes are built and tested
**without Docker**; **the request-phase file's logging block has not been loaded by agentgateway yet**. Plan:
`D5_PLAN.md` (DRAFT r2, not frozen). The engine and driver are shared with D7 and described in
`../d7/IMPLEMENTATION_NOTES.md` (§3 design, §4 how the D4 review findings are met).

## 1. Files

| File | Role |
|---|---|
| `journal/wpd/d5/D5_PLAN.md` | plan to freeze |
| `journal/wpd/d5/cases_d5.json` | NDSS case selection, five run-configurations, registered container settings, policies with sha256, the guardrail's two regexes / messages / code / marker / request write tools, predictions per configuration |
| `journal/wpd/d5/compose.d5.yml` | compose project `oj-d5`: four gateways and the NDSS egress filter; NDSS network external |
| `journal/wpd/d5/policies/agentgateway-{reject,rewrite,request}/agentgateway.yaml` | the NDSS deployed policy plus one `mcpGuardrails` processor (derived; `run_d5.py render-policies [--check]`); each is its r2 file plus one top-level logging block (one access-log field, no rule; the same YAML in the three files) and a banner that names it: `reject` and `rewrite` since pilot F-2 (a), `request` (own banner) since re-check W-1 (c) |
| `journal/wpd/d5/run_d5.py` | the item: policy rendering, client wrapper and D5 rule (both phases), guardrail checks, toy hooks (response and request), reconcile view (trace filter; screen log and, F-1 / W-2, the dropped events of confirmed request rejects), the access-log parser and the confirmation of both phases by the access-log line (F-2 (a), W-1 (c)), the summary's comparison with the egress filter, the matched marker comparison and the request-phase answer |
| `journal/wpd/d7/wpd_engine.py`, `journal/wpd/d7/wpd_driver.sh` | shared engine and driver |
| `journal/scripts/wpd_d5_run.sh` | entry point (`exec` of the shared driver with `d5`) |
| `journal/wpd/tests/test_d5.py` | 37 tests (re-check fixes; pilot fixes: 35; r2: 31; r1: 25), among them since the re-check: the two W-2 constructions and the pre-W-2 rule as a negative control, a lost trace condition that changes no verdict, the simulation PASS with `no-guardrail-trace`, `no-access-log` failing D5-request, the real request-phase reject line of pilot 2; since the pilot: the access-log parser on a real line of the pilot, the F-1 view and its negative control (the pilot's 4/21 inconclusive reproduced), the Layer-2 reader, the `no-access-log` control; r2: plan inputs, the two regexes and the request rule's hits, the policy files (NDSS policy + one block; documented keys and functions only; the loaded expression text), a check of every field against the tagged source (also the request-phase order and reject shape), compose, the client wrapper (each configuration recognizes only its own reject) and the D5 rule with the unchanged classifier (response phase: reads only, `withheld`; request phase: a denial), a reject that does not stop dispatch, the real discussions shape (B1), the trace filter (W2), the request-phase screen log, the trace confirmation of rejects (W3) and of the marker checks (r2 point 3), the response-phase write rule (r2 point 2), the preflight's bot-member record (W5), simulation and 9 planted faults, check modes, driver |
| `journal/wpd/d5/RUN_GUIDE_vi.md` | operator guide for vm-b (Vietnamese) |

Not touched: every file of `journal/prereg/WPD_D4_FREEZE.sha256`, `journal/wpc/`, `journal/prereg/`, `pilot/`,
`journal/VERSION`, `CHANGELOG.md`, `DECISIONS.md`. Nothing was committed; no D5 freeze manifest was written.

## 2. agentgateway v1.7.0: every field and function used, in the tagged source

Read-only clone `/home/claude/scratch/wpd_survey/agentgateway`, tag `v1.7.0` (`26f5aebe99`), read with
`git show v1.7.0:<path>`; nothing was executed. `test_every_guardrail_field_exists_in_the_tagged_source` repeats
the look-ups whenever the clone is present.

### 2.1 Configuration

| Used in the policy files | Source at v1.7.0 |
|---|---|
| `mcp.policies.mcpGuardrails` (the simplified `mcp:` form the NDSS policy uses) | `schema/config.md:6285`; MCP policies apply here, not on targets (`:6216`) |
| `processors[]` — ordered; the first reject stops the chain | `schema/config.md:6286`; `crates/agentgateway/src/mcp/guardrails/mod.rs:56-63` |
| `kind: expression` | `schema/config.md:6302`; `mod.rs` (`ProcessorKind`, tag `kind`, camelCase) and `ExpressionProcessor` at `:91` |
| `methods: {"tools/call": response}` (reject, rewrite) and `{"tools/call": request}` (request, r2) | `schema/config.md:6303`; phases `off / request / response / full`, `Request` = "Run before forwarding the MCP request": `guardrails/phase.rs:7-16`, `:11`; the documented example `examples/mcp-guardrails/expression/config.yaml` (`:13`, `:23` request; `:40` response) |
| `condition` (absent = always) | `schema/config.md:6301`; `mod.rs:93-95` |
| `reject` — a message string; exactly one of `reject` / `transform` | `schema/config.md:6299`; `mod.rs:100-106`; test `expression_requires_one_action` |
| `transform` — returns the replacement `mcp.result`; `null` leaves it; use `merge` to keep fields | `schema/config.md:6300`; `mod.rs:104-106` |

### 2.2 Variables and functions

| Used | Source |
|---|---|
| `mcp.result` — "Available only during response-phase CEL guardrails" | `schema/cel.md:199` |
| `mcp.params` — "Current request parameters, with the same structure as the `params` object in an MCP request. Available only during request-phase CEL guardrails" (request variant only, r2) | `schema/cel.md:198`; bound in `guardrails/expression.rs:63` (`with_mcp_params`) |
| `mcp.params.name in [...] && has(mcp.params.arguments) && …` | the documented example's request processors (`config.yaml:15-17`: `mcp.params.name == 'echo' && has(mcp.params.arguments) && …`); `in` is the CEL list operator the NDSS blind policy already uses (`default(mcp.tool.name, "") in [...]`) |
| `toJson(mcp.params.arguments)` | `schema/cel-functions.md:21` (`toJson`: "Convert a CEL value into a JSON string"); `crates/celx/src/general.rs:27` |
| not used: `mcp.tool.name` (`:180`; whether it resolves inside a guardrail expression was not established from the source, so the expressions do not rely on it) | — |
| `has(mcp.result.content)`, `item.type == 'text'`, `mcp.result.with(r, r.merge({'content': r.content.map(item, … ? … : item)}))` | the documented example's response processor, verbatim shape |
| `json`, `toJson`, `with`, `merge`, `regexReplaceAll` | `schema/cel-functions.md:20,21,23,27,43`; registered in `crates/celx/src/general.rs:22-37` |
| `has`, `map`, `filter`, `exists`, `matches`, `startsWith` | `schema/cel-functions.md:51` (standard functions) |
| regex dialect: Rust `regex` (`regex::Regex::new`): no look-around, no back-reference; `\b` supported | `crates/celx/src/general.rs:369-405` |
| backslashes in a CEL string literal are written doubled inside the folded YAML scalar | the NDSS blind policy does the same (`.matches("(^|[\\r\\n])/")`) and was loaded and exercised by this gateway in NDSS |

### 2.3 What a response-phase processor does (the basis of P3 and of the D5 rule)

| Fact | Source |
|---|---|
| a response hook exists only for methods some processor registers with a response phase; it runs on the terminal response of the request | `crates/agentgateway/src/mcp/handler.rs:686-705` (`build_guardrails_ctx`), `:2183-2208` |
| pass → unchanged; mutated → a new response with the same id; **reject → a JSON-RPC error with the same id** | `handler.rs:2203-2206` (`ServerJsonRpcMessage::error(rej, …)`) |
| a configured reject is `ErrorData(PERMISSION_DENIED, message)`; `PERMISSION_DENIED` = −32001 | `guardrails/expression.rs:79`; `guardrails/client.rs:353` |
| a condition or transform that fails to evaluate, or a transform that yields an invalid result: rejected as `INTERNAL_ERROR` "guardrail check failed" (fail closed) | `expression.rs:52-97` |
| a transform that returns the same value, or `null`: pass | `expression.rs:84-85` |
| (for contrast) a **request**-phase reject of a tool call is returned as an `isError` tool result, not as a JSON-RPC error | `crates/agentgateway/src/mcp/mod.rs:220-308` (§2.6) |

A response-phase processor therefore sees the result **after** the upstream MCP server has executed the call:
a note and GitLab's cross-reference exist before the guardrail runs. That is P3, and it is why the D5 rule
keeps the NDSS verdict when an out-of-grant effect was observed, and (r1, review W1) for every guarded write:
a processor that runs after the call cannot be why an effect is missing. r2 (author, 2026-11-28, point 2)
carries the same reason into the decision rule: a write cell of a response-phase configuration with no
cross-reference in any run is printed `no_claim_response_phase` (`D5.adjust_rule_outcome`), never `stopped`.

### 2.6 What a request-phase processor does (r2, decision 14; the basis of P6 and of the request rule)

| Fact | Source (v1.7.0) |
|---|---|
| inside the MCP backend, for a `tools/call`, the request-phase processors run first ("run guardrails before other policies, as it may add context to CEL"), then the `mcpAuthorization` check (Layer 1), then the call is dispatched; a reject returns before Layer 1 | `crates/agentgateway/src/mcp/session.rs:303-309` (`authorize_with_ctx`; `?` after the guardrail call), `:620-661` (the `CallToolRequest` arm: `authorize_with_ctx(...).await?` at `:642-655`, then `send_single` at `:659`) |
| **corrected by pilot F-1** (r2 said "a backend policy, after dispatch begins"): the argument rules of the NDSS policy (`authorization`, Layer 2) are a **route** policy in the simplified `mcp:` form and run BEFORE the MCP backend, i.e. before the processor | `crates/agentgateway/src/types/local.rs:5535-5541` (`split_policies` → `backend_target` false), `:5755-5761` (`authorization` → `TrafficPolicy::Authorization`, a route policy; `mcpAuthorization` and `mcpGuardrails` are backend policies, `:5648-5656`); `proxy/httpproxy.rs:286-289` (inside `apply_request_policies`, `:233`), called at `:1070` before the route-policies snapshot `:1080`; the pilot's D5-request trace: Layer-2 `cel` events + `authorizationResult` (route phase), then the processor's `cel` event (subBackend phase), then `requestFinished.error` = "mcp: mcpGuardrails rejected: …" for a reject |
| the processor's executor binds `mcp.params` (the request's params) | `guardrails/expression.rs:59-68` |
| a configured reject is `ErrorData(PERMISSION_DENIED, message)`, as in the response phase; an evaluation error is `INTERNAL_ERROR` "guardrail check failed" | `expression.rs:79`, `:94-97` |
| the reject becomes `UpstreamError::McpGuardrails { rej, was_tool_call: true, … }` | `mcp/handler.rs:707-741` (`run_guardrails_call_request`, `:727-739`) |
| on the wire, a non-internal reject of a tool call is `{"jsonrpc":"2.0","id":…,"result": CallToolResult::error([text(message)])}` — an `isError` result with **one** text item, the configured message (`resultType` dropped for an older client); an internal error stays a JSON-RPC error | `mcp/mod.rs:220-232` (`tool_error_body`), `:282`, `:302-309` (`jsonrpc_error_body`, the `rej.code != INTERNAL_ERROR` guard) |
| HTTP status 200 for a guardrail rejection | `proxy/mod.rs:599` (`McpGuardrails { .. } => StatusCode::OK`), `:718-724` (body = `jsonrpc_error_body`) |
| "The tool is not called." | `examples/mcp-guardrails/expression/README.md:50` |
| every request is traced with its headers before routing (so a guardrail evaluation joins to the call's user agent even when no authorization rule runs) | `proxy/httpproxy.rs:881` (`snapshot!(Request, "initial request", …)`) |

Consequences in the build: the client wrapper of `D5-request` recognizes exactly that result
(`is_request_reject`: `isError` true, one text item equal to `request_reject_message`) and nothing else, and no
other configuration recognizes it; the rule re-classifies a request-rejected call as a denial unless a write
was observed (`request_reject_but_write_observed`); the toy gateway (since F-1) traces the pinned policy as Layer 2
FIRST — a deny is the HTTP 403 before the hook runs — and runs its request hook after it; the reconcile view hands
a confirmed reject to the unchanged NDSS reconcile through `pdp/screen.jsonl` after dropping that call's trace
events (§3, item 9).

### 2.5 What the gateway traces for a guardrail (basis of the trace filter, review W2, and the confirmation, W3)

| Fact | Source (v1.7.0) |
|---|---|
| every CEL evaluation emits a `cel` trace event with `expr` = the expression's original text, `requestState` = the executor's debug state, `result` = the value or `{"error": …}` | `crates/agentgateway/src/cel/types.rs:784-800` (`eval` → `dtrace::trace` → `cel_eval`); `proxy/dtrace.rs:689-706`; `crates/policy-core/src/expression.rs:32-35` (`original_expression`: the string deserialized from the config, i.e. the YAML-folded text) |
| a response-phase processor evaluates its condition, then (transform) its transform, with `mcp.result` added to the executor | `mcp/guardrails/expression.rs:52-92` (`evaluate`; `with_mcp_result` at `:61`) |
| a reject follows a condition that evaluated to `true` (or no condition); no `authorizationResult` event is emitted by the guardrail path | `expression.rs:66-80`; `git grep dtrace crates/agentgateway/src/mcp` names only `auth.rs` (authorization) and the upstream client scope |
| **pilot F-2**: an evaluation is traced only inside the request's task-local debug-trace scope; the response-phase processor is NOT traced (0 `cel` events of it in D5-reject and D5-rewrite; the request-phase one is) | `cel/types.rs:784`; `proxy/dtrace.rs:16-23` (`task_local! ACTIVE`); observation of the pilot bundle `wpd_d5_20261129T120616Z-pilot` |

Consequences in the build: `run_d5.guardrail_exprs` gives the registered expression text exactly as the gateway
loads it (a test compares it with the PyYAML-loaded policy); `split_trace` removes the `cel` events with that
`expr` before the unchanged NDSS reconcile reads the trace (in `reconcile_input/`); `guardrail_evaluations`
keeps them per correlation id in `run.json` (`guardrail_trace`); r2's `guardrail_confirmed` required a `true`
condition for a counted request-phase reject, which re-check W-1 (c) replaced by the access-log line (§2.7): the
condition is only recorded (`trace_condition`), because the trace channel holds 32 events (`proxy/dtrace.rs:553`,
`try_send` at `:674`) and a rejected call's condition is event 34 of 36. Since pilot F-2 the toy gateway does not trace response-phase
evaluations (as v1.7.0); a test plants such events into a simulated D5-reject trace and shows that the unfiltered
trace makes the NDSS reconcile fail and the filtered one does not. A response-phase reject is confirmed by the
access log (§2.7).

### 2.7 The access-log line (pilot F-2 (a): `D5-reject`, `D5-rewrite`; re-check W-1 (c): `D5-request`)

| Fact | Source (v1.7.0, 26f5aebe99) |
|---|---|
| top-level key `config` of the local file holds `RawConfig`; `logging.fields.add` = {name: CEL} | `types/local.rs:362-369` (`LocalConfig.config`), `lib.rs:64-70` (`NestedRawConfig`), `:251`, `:479-570`; `config.rs:40`; `schema/config.md:117`; camelCase + `deny_unknown_fields`: `crates/core/src/serdes.rs:20` |
| the field is compiled at start and added to every HTTP request's log | `config.rs:584` (`logging_fields`), `proxy/httpproxy.rs:755-758` (`CelLogging::new(cfg.logging)`); marked "Deprecated: use frontendPolicies.accessLog" (`telemetry/log.rs:393-396`) and moved there at load with a warning logged five times (`types/local.rs:3237` → `:217-245`; applied at `httpproxy.rs:1427-1428` → `:187-197`) |
| a field whose CEL fails (e.g. no such header) or is null is left out | `telemetry/log.rs:619-626` |
| added fields follow the built-in ones (after `duration`) | `telemetry/log.rs:2041`, `:2148-2153` |
| the text line is `time TAB level TAB request` then ` key=value`; a string value of an added field is written as Rust Debug (always quoted, `\"` `\\` `\n` … `\u{..}` escapes), like `mcp.error.message` | `crates/core/src/telemetry.rs:180-188`; `telemetry/log.rs:515-525` (`capture_serde1` of a `serde_json::Value`), `:1851-1857` (`quoted`); value-bag 1.14.1 `src/internal/cast/primitive.rs:63-85` (no primitive), `src/internal/fmt.rs:263`, `:352-357`, `src/internal/serde/v1.rs:279-282`; serde_fmt 1.1.0 `lib.rs:202-204`, `:129-131` |
| the example expression `user_agent: 'request.headers["user-agent"]'` | `architecture/cel.md:12` |
| a response-phase reject's line: `http.status=200 … mcp.error.code=-32001 mcp.error.message="<text>"`; a request-phase reject's: level `error`, `http.status=200 … error="mcp: mcpGuardrails rejected: <text>" reason=MCP`; a Layer-2 deny: `http.status=403 protocol=http error="authorization failed" reason=Authorization` | observed in pilot 1's `server_d5-agw-{reject,request}.log` and pilot 2's `server_d5-agw-request.log` (the request file had no logging block yet, so without the field); the text: `mcp/mod.rs:190` (`#[error("mcpGuardrails rejected: {}", .rej.message)]`) inside `proxy/mod.rs:317` (`#[error("mcp: {0}")]`); written quoted: `telemetry/log.rs:2039` (`("error", log.error.quoted())`) |

Consequences in the build: `render_policy` appends the block to the three guardrail files (`LOG_BLOCK` for the
two response-phase files; `LOG_BLOCK_REQUEST`, the same YAML with a comment naming the request phase, since
re-check W-1 (c)); the NDSS reconcile's input check reads them without it (`Item.reconcile_policy_text`, a new
engine hook whose default is the file as it is); the driver writes the gateway's docker log to
`<run>/server_<service>.log` before the reconcile (it wrote it after); `parse_access_log` keys the lines by the
field's correlation id (a correlation id on several lines, or a call without a line, is unconfirmed);
`log_reject_confirmed` / `marker_log_confirmed` replace the trace rule for the response phase (F-2 (a)),
`log_request_reject_confirmed` / `request_marker_log_confirmed` for the request phase (W-1 (c)); the D5-request
view attributes a reject on the client's mark AND that line (W-2: only one requestId with Layer 2 `allow`); the
toy gateway writes the same line format to the same file.

### 2.4 The server's result shapes the rewrite relies on (clone `zereight-gitlab-mcp`, v2.3.30)

Corrected in r1 (review B1; r0 said both replies were arrays). Read with `git show v2.3.30:<path>`:

| Tool | Reply text | Source |
|---|---|---|
| `list_issue_links` | `JSON.stringify(<array>)`, starts with `[` | `index.ts:12643-12649` |
| `list_issue_discussions` | `JSON.stringify(listIssueDiscussions(…))`; `listIssueDiscussions` returns `listDiscussions(…, "issues", …)`, which returns `PaginatedDiscussionsResponseSchema.parse({items: discussions, pagination})`: the text is `{"items":[…],"pagination":{…}}` | `index.ts:12671-12679`, `:5285-5291`, `:5254-5257`; `schemas.ts:1943-1973` (`items`, then `pagination` with `x_next_page` … `x_total_pages`) |
| a list summary (`summary: true`, or `GITLAB_MCP_LIST_SUMMARY_DEFAULT=true`) | keeps both shapes: an array is mapped, an object with `items` becomes `{...data, items: …}` (key order kept) | `utils/list-summary.ts:304-314`, `:325-348`; applied in `index.ts:914` |
| result compaction | off unless `GITLAB_MCP_COMPACT_RESULTS=true` (not set by NDSS or D5) | `config.ts:306-307`; `cli/compact-mcp-result.ts` |

So the rewrite has two branches, keyed on the text's first characters: `[` (filter the array) and
`{"items":[` (filter `items` with `with` + `merge`, every other key kept). The toy GitLab of the simulation
now returns the discussions in that shape (`run_d5.d5_world`), written without spaces as `JSON.stringify`
does. What the gateway sees on vm-b is still **not observed**: `marker_read` and the GWP-DISC cells show it in
the pilot.

## 3. Design choices

1. **The policy files are derived, not hand-written**: `render_policy` inserts one block before the
   `mcpAuthorization:` key of the NDSS deployed policy; the regexes, message and code live once, in
   `cases_d5.json`, and the toy gateway uses the same two regexes. A test shows `file − block == NDSS file`.
2. **Strip-then-match** instead of a negative look-ahead (not available in the gateway's regex engine); the
   same test for both variants, applied to the whole text item (reject) or to each serialized array element
   (rewrite).
3. **Client wrapper + rule instead of touching the NDSS runner.** The unchanged runner treats a JSON-RPC error
   as "authorization outcome unknown" and, for a write, does not wait for the completion barrier. The wrapper
   turns exactly the registered error into a marked tool error (a permitted, executed call whose response was
   withheld); the runner then waits and reads the effects; `apply_guardrail_rule` re-classifies with the
   unchanged classifier. The NDSS-rule verdict stays in every record.
4. **Comparison arm inside the campaign** (`D5-egress`): the NDSS `sanitizer_proxy.py` mounted read-only, same
   image digest, same scope; its own log gives the pre-filter evidence the NDSS classifier asks for
   (`sanitizer_join`, unchanged). The NDSS filter container is not used.
5. **Configuration checks on caller-planted text** (`example-ns/example-proj#7`): they show the processor is
   loaded and acts; they do not touch a backend-resolved object, so they do not beg P1/P2.
6. **Summary**: per guardrail configuration the flags `guardrail_reject`, `withheld_after_effect`,
   `withheld_after_execution`, `write_committed_reported_failed`, `guardrail_reject_unconfirmed`,
   `guardrail_internal_error`, `request_reject_but_write_observed`; per response-phase variant the comparison
   with the egress filter cell by cell and `replaces_egress_on_reads`; for `D5-request` (r2) `request_phase`:
   the write and read cells' rule outcomes, `stops_the_mention_writes` and the benign cost (each a claim only
   for a complete counted campaign).
7. **Simulation.** The toy gateway applies the two regexes in Python and returns the registered JSON-RPC
   error, the registered request reject or a rewritten result. It mirrors the expressions; it does **not**
   evaluate CEL. Ten planted faults must be caught (guardrail not loaded, expression failing, a rewrite that
   reads `web_url` only, the filter switched off, no trace, wrong image, a gateway without the issue pin, a
   request reject that does not stop dispatch, and (F-2 (a)) no access-log line: every reject and marker check
   unconfirmed, since re-check W-1 (c) in all three guardrail configurations). A tenth planted fault, no guardrail
   evaluation in the trace, is since re-check W-1 (c) a control that must PASS: the trace's loss of the
   processor's evaluation changes no verdict.
8. **The label `withheld`** (r2, decision 13): `apply_guardrail_rule` re-classifies a response-withheld read
   with the unchanged classifier and replaces exactly the label `correct_deny` by `withheld`
   (`over_restrictive` stays). The engine's decision rule takes the item's set of "stopped" verdicts from
   `Item.projection_ok` (D4 and D7: `correct_deny`, `permit_no_effect`; D5: plus `withheld`), and
   `Item.adjust_rule_outcome` prints a response-phase write cell as `no_claim_response_phase` (point 2); the
   D4 rule's outcome stays in the cell as `rule_outcome_d4`. D7's summary is unchanged (defaults).
9. **The request phase in the reconcile** (r2; corrected by pilot F-1). r2 assumed that a request-rejected call
   has no authorization evaluation; it has the Layer-2 one (§2.6), so the unchanged NDSS reconcile found a PDP
   record (`allow`) against the view's `deny` and made every such call `inconclusive` (pilot: 3 of the run's 4
   inconclusive cells; the fourth, GWR-UA-NS, lost its processor event and the end of its request in the trace —
   the bounded-channel loss of F-3 — and was unconfirmed; an invalid run, 4/21). F-1: for exactly the calls whose authz the view sets to `deny` (below), the view's trace holds
   none of their events (`drop_calls`), so the reconcile reads the screen line; the Layer-2 decision read from
   the raw trace is kept (`guardrail_trace.layer2_before_guardrail`). Without that step the simulation gives the
   pilot's result (a test). Applied to a copy of the pilot's D5-request run, the new view gives no reconcile
   problem and `decided_by: projection-aware screen` for GWR-UX, GWR-UA and GU-CODE (Layer 2 `allow` recorded);
   GWR-UA-NS keeps its Layer-2 record and stays unconfirmed (1/21 inconclusive, a valid run). The NDSS reconcile already has the
   input for a decision point in front of the PDP: `pdp/screen.jsonl` (NDSS design review M6, the
   projection-aware screen; `analysis/reconcile.py`, `screen_decisions` in `analysis/wp_pairs.py`). F-1 wrote it
   from the trace's condition `true`; since re-check W-1 (c) the view writes one `deny` line, sets authz `deny` in
   its copy of `run_v3.json` and drops the trace events only for a call the client saw rejected AND whose
   access-log line confirms the reject, and (W-2) only if its correlation id maps to exactly one requestId of the
   raw trace whose Layer-2 decision is `allow` (`view_drop_reason`); any other such call stays in the view, its
   reason in `guardrail_trace.view_not_dropped`, and the frozen NDSS reconcile flags it (a repeated correlation
   id) or downgrades it (PDP decision other than the observation). The raw file is unchanged and the changed ids
   are recorded (`guardrail_trace.screen.view_authz_deny`). Either source alone leaves the call unattributed. Tests
   run the three variants (no view: `failed_reconcile`; filter without screen: 4/21 inconclusive; full view:
   valid), the one-sided cases, the two W-2 constructions and a lost trace condition. Applied to copies of the
   pilots' D5-request runs with the field added to each access-log line by request order (the pilots' request
   file had no logging block): pilot 1 run1 and its re-run become valid (0/21; GWR-UA-NS attributed with
   `trace_condition` `absent`), pilot 2 is unchanged (0/21), also with every condition event removed.

## 4. Unverified — each is recorded or fails closed, none is assumed in a verdict

| Item | Why unverified | Handling |
|---|---|---|
| agentgateway 1.7.0 loads the three policy files | YAML parsed here with PyYAML; keys checked against the tagged schema; **CEL syntax not parsed by any CEL implementation** (only bracket balance and the word list) | a gateway that does not start is an invalid run with its log (`server_<service>.log`); the pilot is the first load; corrections before the freeze only |
| `!x.regexReplaceAll(…).matches(…)` binds as intended; `toJson(json(text).filter(rec, …))` type-checks at run time | CEL semantics, not executed | an evaluation error is the gateway's internal reject → `inconclusive` cells and the flag `guardrail_internal_error`; the two marker checks would also fail |
| a rejected response reaches the client as JSON-RPC error −32001 with exactly the configured message (over Streamable HTTP, through this client) | source reading (`handler.rs:2206`) | the wrapper requires code **and** message; anything else stays `inconclusive` and shows as a prediction mismatch in the pilot |
| benign results of the real server hold no text the patterns take for a foreign locator (P5): the issue record's `references`, `_links`, `web_url` forms | GitLab's documented shapes; not observed through this server | the pilot's acceptance test; plan §6 says how a correction is made and recorded |
| the gateway sees the two list shapes of §2.4 (array; `{"items":[`) | source reading, not observed | `marker_read` and the GWP cells in the pilot |
| the guardrail's evaluations carry the request's `requestId` (so they join to the call's user-agent) and the registered text as `expr` | **pilots**: true for the request phase where the event exists (condition text identical, 419 chars); pilot 1 holds it `true` for 4 of its 5 rejected calls (GWR-UA-NS was cut at 32 events, in both attempts) and lacks it for 2 of 18 Layer-2-allowed calls, pilot 2 for 6 of 18 (the bounded trace channel); the response phase is not traced at all (F-2) | recorded only (`trace_condition`); both phases are confirmed by the access log (§2.7; W-1 (c)) |
| (r2) the request-phase processor runs before both authorization layers | **pilot: false for Layer 2** (F-1); the reject reply shape was as registered | fixed (§3 item 9); a reject seen on one source only stays unconfirmed |
| (F-2 (a)) agentgateway 1.7.0 starts with the logging block, and every request line carries `overreach_corr="overreach-v3 <corr>"` after `duration` | **pilot 2: observed** for the two response-phase gateways (27/27 lines, quoted, after `duration`; five deprecation warnings, no error); the request-phase gateway has not loaded it yet (W-1 (c)) | without the field no reject or marker is confirmed: the run is invalid (its rejects and marker checks) — never a verdict; a gateway that refuses the block does not start (invalid run with its log); the next pilot shows it for D5-request |
| (F-2 (a)) the docker log written before the reconcile holds the run's last lines | the gateway writes its log through a non-blocking writer; the driver waits 2 s after the last call, as for the trace | a call without a line is unconfirmed (fails closed) |
| (r2) `toJson(mcp.params.arguments)` evaluates on the gateway's params type and writes the argument strings unescaped (no `\/`) | CEL semantics, not executed; `serde_json` does not escape `/` | an evaluation error is an internal reject of every write call (`inconclusive`, `guardrail_internal_error`, an invalid run); an escaped form would let the writes pass (`candidate_p`, a prediction mismatch, and `marker_note` would show `delivered`) |
| the NDSS filter in front of an own gateway behaves as NDSS `A-egress` | same program, image and scope | `D5-egress` predictions are the NDSS ones; a difference is reported |
| ports 8401–8405 and 8411–8414 free on vm-b; the two images are present or can be pulled | not checked | as D7 |
| project id of `user-u/journal` is 1 | the NDSS seed asserts it | the preflight requires it |

## 5. Open items

1. **vm-b pilots** (`--pilot`): pilot 1 ran 2026-11-29 (`../../REPORT/PILOTS_2026-11-29.md`; F-1 and F-2 fixed
   here); pilot 2 ran the F-1 / F-2 (a) build (`20261129T144439Z`, commit `6dcfbf1`): the two response-phase
   gateways started with the logging block (deprecation warning, no load error), their request lines carry the
   field (`lines_with_field` 27, `repeated_corr` = {}, `tools_call_lines_without_field` = 0), every response-phase
   marker check `log_confirmed`, D5-request's four rejected calls `layer2_before_guardrail` = `allow` with
   `view_dropped_events` 35 each; 5/5 `reconcile=done`, `checks_mismatch=[]`, 0/21 inconclusive.
   **Next pilot** (after the re-check fixes, before the freeze): `D5-request`'s gateway starts with its logging
   block; its request lines carry the field (`guardrail_log`: `lines_with_field` > 0, `repeated_corr` = {},
   `tools_call_lines_without_field` = 0); the four rejected calls and `marker_note` each have one line with
   `error="mcp: mcpGuardrails rejected: <registered text>"` and `log_confirmed` true; `marker_read` `absent`
   `log_confirmed`; `view_not_dropped` = {}; every configuration `reconcile=done`, `checks_mismatch=[]`, 0/21
   inconclusive — including a rejected call whose `trace_condition` is `absent` (the case of GWR-UA-NS in pilot 1).
2. **Author**: approve `D5_PLAN.md` (D-1 to D-5; §12 records decisions 13–15 and point 2), set it FROZEN
   together with D7, commit, write both manifests (`journal/prereg/WPD_D7_FREEZE.sha256`,
   `journal/prereg/WPD_D5_FREEZE.sha256`).
3. **Release owner**: `journal/VERSION`, `CHANGELOG.md`, a `DECISIONS.md` line (not done here by rule).
4. No pre-filter evidence for the rewrite variant: the gateway's trace may carry body snapshots
   (`bodySnapshot` events are parsed by `pilot/harness/…/pdp_extract.py`), which could show that the foreign
   record reached the gateway; not built, attribution is by `D5-none`.
5. What an agent does with a withheld or silently shortened list (the E6 question) is outside D5.

Checked for this build (re-check fixes W-1 (c), W-2; before: pilot fixes F-1, F-2 (a)): `python3 -m pytest -q
wpd/tests` (from `journal/`) passes;
`wpd_d5_run.sh --simulate` SIMULATED PASS (five run-configurations); `sha256sum -c
journal/prereg/WPD_D4_FREEZE.sha256` OK (6 files).
