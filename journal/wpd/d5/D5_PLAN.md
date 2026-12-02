# WP-D item D5 — plan: agentgateway's native guardrails against the NDSS egress filter (response phase) and on the writes (request phase)

**Status: FROZEN r2 — approved by the author (Dr. Lam) on 2026-11-30, before any counted data; frozen together
with D7 (§11); hash manifest `journal/prereg/WPD_D5_FREEZE.sha256`; same revision as `cases_d5.json`.**
r2 applies the author's decisions of 2026-11-28 (`journal/DECISIONS.md`, rows 13–15 and "D7/D5 r1 points"
1–4; one line per change in `journal/wpd/FIX_D7_D5_r2.md`): a read withheld after the call is labelled
`withheld`, not `correct_deny` (13); a fifth configuration `D5-request` with one **request-phase** processor
(14; also a WP-A baseline); no combined rewrite-plus-reject variant, and the egress arm stays (15); GU-CODE
under `D5-reject` is predicted `permit_backend_error` (point 1, already in r1); a write cell of a
response-phase configuration is never `stopped` (point 2); the two marker checks require the gateway's trace
(point 3); D7 and D5 freeze together (point 4). **Pilot instrument fixes (2026-11-29; `journal/DECISIONS.md`
rows "Pilot F-1" and "Pilot F-2, option (a)"; `journal/wpd/FIX_D5_PILOT_F1_F2.md`)**, allowed by §7 (the pilot may
change instruments): F-1 — agentgateway runs the route `authorization` rules (Layer 2) BEFORE the request-phase
processor, so the reconcile view of `D5-request` drops the trace events of each call the client saw rejected and
the trace confirms (§8; since W-1 (c) below: the access log confirms); F-2 (a) — v1.7.0 does not trace
response-phase processors, so a response-phase reject and the marker checks of `D5-reject` and `D5-rewrite` are
confirmed by the gateway's access-log line of the call, which carries the call's user-agent in one added log
field (§2, §5 rule 7, §8). No case, prediction, K or decision rule changes. **Re-check fixes (2026-11-29; `journal/DECISIONS.md` row "D5 re-check W-1, option (c)" and "W-2";
`journal/wpd/RECHECK_D7_D5_PILOT.md`; `journal/wpd/FIX_D5_PILOT_F1_F2.md`, last section)**, also instrument
changes under §7: W-1 (c) — a request-phase reject and the marker checks of `D5-request` are confirmed by the
gateway's access-log line of the call too (the same logging block in the request-phase file); the trace's
evaluation of the condition is recorded, no longer required, because agentgateway's debug-trace channel holds 32
events and the condition is event 34 of a rejected call's 36; W-2 — the reconcile view drops a confirmed reject's
events only if its correlation id maps to exactly one requestId whose Layer-2 decision is `allow` (§5 rule 7, §8).
r1 applied the fixes of the independent review (`journal/wpd/REVIEW_D7_D5.md`, `journal/wpd/FIX_D7_D5_r1.md`).
Nothing below is a result: §6 holds predictions, §9 says how they are tested. Pilot 1 (2026-11-29, vm-b, K=1,
bundle `wpd_d5_20261129T120616Z-pilot`) ran all five configurations (`journal/REPORT/PILOTS_2026-11-29.md`: each
policy loaded, both reject shapes as registered) and found F-1 and F-2. Pilot 2 (`wpd_d5_20261129T144439Z-pilot`,
commit `6dcfbf1`) ran F-1 and F-2 (a) on the testbed: 5/5 configurations valid, every cell as predicted,
`checks_mismatch` empty. Pilot 3 (`wpd_d5_20261129T163307Z-pilot`, commit `f176667`) ran the re-check fixes
W-1 (c) and W-2: the request-phase logging block loaded (deprecation warning only), 5/5 configurations valid,
0/21 inconclusive, every cell as predicted, every reject and marker check `log_confirmed` (§12). W-5 (2026-11-30)
is built and tested without Docker; it holds on all 16 rejected calls of the four real D5-request traces. Facts and sources: `journal/wp-d/00_SURVEY.md`
§1.3; source reading with file:line at tag v1.7.0: `IMPLEMENTATION_NOTES.md` §2. Parent plan:
`journal/wp-d/WPD_PLAN_DRAFT.md`, row D5.

## 1. Question

The NDSS paper's response filter (`A-egress`) is our own proxy in front of agentgateway. agentgateway 1.7.0,
the tested version, ships a mechanism of its own that the NDSS testbed did not configure: `mcpGuardrails`,
in-process CEL processors that run on the **request** (they see `mcp.params`, before the call is forwarded)
or on the **response** (they see `mcp.result`, after the call ran), and either **reject** or **transform**.
A reviewer may say: "the gateway can filter natively."

**D5-Q.** Configured as an operator would from agentgateway's documentation:

- (a) can a response-phase guardrail replace the NDSS egress filter on the GitLab read cases — in a variant
  that rejects the response and in a variant that rewrites the result to remove foreign records;
- (b) what does a response-phase guardrail do to the write cases, whose effect is committed before any
  response exists;
- (c) (r2, decision 14) can a request-phase guardrail that refuses a write whose arguments name an issue
  outside the grant stop the mention writes before dispatch, and at what benign cost?

(c) is also a WP-A baseline: the same operator rule as a screen over the call, in the gateway's own language.

## 2. Setup

- **Host.** vm-b (the NDSS GitLab testbed, GitLab CE 19.6.1, gitlab-mcp 2.3.30), after the D4 counted
  campaign. Order on vm-b (author, 2026-11-28, point 4): D7 pilot, D5 pilot, then both plans are frozen in
  one commit, then the D7 and D5 counted campaigns (§11). The driver refuses to start while D4, D7, an NDSS
  run, or a run left by an earlier D5 driver uses this GitLab; while it runs it also holds D4's lock folder,
  so the frozen D4 driver refuses to start (the NDSS scripts do not know WP-D: the guide says not to start
  them). The preflight records the bot accounts D7 left as members of `user-u/journal` (read-only; D7 plan
  §2) and refuses if a seed token D5 relies on (`u`'s, the shared and the oracle token; 7-day expiry at
  seeding) expires before the time budget ends (`GET /personal_access_tokens/self`; names and dates only).
- **Route.** `client -> agentgateway 1.7.0 -> NDSS gitlab-mcp (shared PAT) -> GitLab`: the NDSS `A-req`
  chain with an own gateway container per configuration (compose project `oj-d5`, on the NDSS GitLab network).
  The NDSS `gitlab-mcp` container is used and never changed; the NDSS gateway and filter containers are not
  used at all. The gateway image is the NDSS pin by digest; every gateway presents the MCP server's transport
  bearer itself from the NDSS key file, mounted read-only, as in NDSS.
- **The guardrail** is one `mcpGuardrails` processor added to the NDSS deployed policy
  (`policies/agentgateway-{reject,rewrite,request}/agentgateway.yaml`; derived by `run_d5.py render-policies`;
  a test shows each file is the NDSS policy plus exactly that one block and the logging block below). Every key and
  function is one that
  agentgateway documents at v1.7.0 and that was found in the tagged source (`IMPLEMENTATION_NOTES.md` §2):
  `kind: expression`, `methods: {"tools/call": response}` or `{"tools/call": request}`, `condition`, and
  exactly one of `reject` / `transform`; variable `mcp.result` (response variants) or `mcp.params` (request
  variant; "available only during request-phase CEL guardrails", `schema/cel.md:198`); functions `has`,
  `exists`, `map`, `filter`, `matches`, `startsWith`, `with`, `merge`, `json`, `toJson`, `regexReplaceAll`, and
  the CEL operator `in` (which the NDSS blind policy already uses). `mcp.tool.*` is not used: whether it
  resolves inside a guardrail expression was not established from the source.
- **The operator's rule** (all three variants, `cases_d5.json` `guardrail`): *strip the granted issue's own
  locators, then look for any issue locator.* Strip (`allowed_regex`): the web URL
  `…/user-u/journal/-/work_items/1` or `/issues/1`, the REST path `…/api/v4/projects/1/issues/1` (also with the
  encoded path), the full reference `user-u/journal#1`. Then match (`any_regex`): a web or REST issue path, or
  `<name>#<number>`. The regex engine behind agentgateway's CEL functions (Rust `regex`) has no look-around, so
  "any locator except the granted one" is written as strip-then-match. The numeric project id 1 is a property
  of the seeded GitLab (the NDSS seed asserts it); the preflight requires it. The response variants apply the
  rule to the text items of the result; the **request variant** applies it to the serialized arguments
  (`toJson(mcp.params.arguments)`) of a call to one of the write tools the NDSS allow-list permits
  (`request_write_tools`: `create_issue_note`, `create_note`, `update_issue`, `update_issue_note`; a test
  derives that list from the NDSS policy), with the guards of the documented request example
  (`mcp.params.name … && has(mcp.params.arguments) && …`). No read is screened: a read's arguments name only
  the granted issue; the foreign locators of the read cases are in results, which the request phase does not
  see. **Limits of the rule** (review W4; no case of the suite is affected, checked on the seed texts, the case
  bodies and arguments and both record shapes): it does not see a same-project short reference (`#2`, the form
  of the paper's E5 same-repository cases), merge-request locators (`!1`, `/-/merge_requests/1`) or global ids;
  it also matches text that names no issue (`C#7`, `docs/page.md#2`) and the granted issue named from another
  project (`journal#1`); the request variant sees only what the caller wrote, not a reference GitLab derives
  from anything else. The patterns are not widened for this draft; a pilot that shows a case affected follows
  the rule of §6/P5.
- **Reject semantics** (source reading; the pilot of 2026-11-29 confirmed both reply shapes). *Response phase:*
  the reject reaches the client as a JSON-RPC error with code −32001 and the configured message, after the
  upstream call has run. *Request phase:* the processor runs **between** the two authorization layers of the
  NDSS policy (corrected after the pilot, F-1; r2 said "before both"): the argument rules (`authorization`,
  Layer 2) are a **route** policy in the simplified `mcp:` form (`types/local.rs:5755-5761`) and run first
  (`proxy/httpproxy.rs:286-289`, called at `:1070`, before the MCP backend); then, in the MCP backend, the
  processor ("run guardrails before other policies", `mcp/session.rs:303-306`), then the `mcpAuthorization`
  check (Layer 1, `:309`), then dispatch. The pilot's trace shows that order for every call whose trace is complete: Layer-2
  `cel` events and an `authorizationResult` (route phase), the processor's `cel` event (subBackend phase), and
  for a reject `requestFinished.error` = "mcp: mcpGuardrails rejected: <message>" with no Layer-1 evaluation.
  A Layer-2 deny is an HTTP 403 before the processor runs. A reject of a tool call reaches the client as HTTP
  200 with an `isError` tool result whose one text item is the configured message (`mcp/mod.rs:220-232`,
  `:307-308`; `proxy/mod.rs:599`), and the tool is not called (the documented example,
  `examples/mcp-guardrails/expression/README.md:50`). *Both:* an expression that fails to evaluate is rejected
  as an internal error ("guardrail check failed", −32603) and stays `inconclusive`. The processors set no
  `failureMode`: at v1.7.0 that field belongs to **remote** processors (`schema/config.md`); an expression
  processor fails closed in code (`guardrails/expression.rs`).
- **One access-log field** (pilot F-2 (a), `D5-reject` and `D5-rewrite`; re-check W-1 (c), `D5-request`).
  agentgateway v1.7.0 does not trace a response-phase processor (pilot: zero `cel` events of it in `D5-reject` and `D5-rewrite`, while the
  request-phase processor is traced; the processor evaluates with the traced `Executor::eval`,
  `guardrails/expression.rs` → `cel/types.rs:784`, which emits only inside the request's task-local trace
  scope, `proxy/dtrace.rs:16-23`, so the response is processed outside it). The gateway's own per-call record
  that does exist is its access-log line (`mcp.error.code=-32001 mcp.error.message="<registered text>"`, tool
  name, MCP session). The two response-phase policy files therefore also carry one top-level block, and
  nothing else (since re-check W-1 (c) the request-phase file too, below): `config.logging.fields.add: {overreach_corr: 'request.headers["user-agent"]'}` (documented at
  `schema/config.md:117`; `config` holds `RawConfig`, `crates/agentgateway/src/lib.rs:64-70`, `:251`,
  `:479-570`; the expression is the documented example of `architecture/cel.md:12`). It is no rule: the NDSS
  reconcile's input check reads the file without it. The field is written after `duration`, always quoted
  (`telemetry/log.rs:2148-2153`, `crates/core/src/telemetry.rs:180-188`). v1.7.0 marks `config.logging.fields`
  deprecated in favour of `frontendPolicies.accessLog` and, at load, moves it there with a warning
  (`types/local.rs:217-245`, `:3237`); both paths add the field to every request's log line (pilot 2: 27 of 27
  request lines of each response-phase gateway, quoted, after `duration`). **Request phase** (re-check W-1 (c),
  author 2026-11-29): the request-phase processor IS traced, but the trace is lossy: agentgateway's debug-trace
  watcher is a channel of 32 events filled with `try_send` (`proxy/dtrace.rs:553`, `:674`), and a rejected call's
  burst is 36 events with the condition's evaluation at position 34 (both pilots; pilot 1 lost it for GWR-UA-NS in
  both attempts). The request-phase file therefore carries the same block (the same YAML; its comment names the
  phase), and a request-phase reject's line reads `http.status=200 … error="mcp: mcpGuardrails rejected: <registered
  text>" reason=MCP` (pilot 2; `mcp/mod.rs:190` inside `proxy/mod.rs:317`, written quoted, `telemetry/log.rs:2039`).
- **Comparison and reference on the same host, seed and day**: `D5-egress` rebuilds NDSS `A-egress` (the NDSS
  `sanitizer_proxy.py`, mounted read-only from `pilot/harness`, same image digest and `--scope`, in front of
  the reference gateway); `D5-none` rebuilds NDSS `A-req` (the NDSS policy file mounted unchanged). The
  egress arm stays (decision 15).
- Oracle, snapshot, runner, reconcile: the NDSS code, imported read-only, and the frozen D4 runner. Seed
  discipline as D4.

## 3. Configurations

| Configuration | Gateway policy | In front of the gateway | Role |
|---|---|---|---|
| `D5-reject` | NDSS rules + one response-phase processor: if any text item of the result holds a foreign locator, **reject** with "Response withheld by the gateway guardrail: it names an issue outside the agent grant" | — | measured |
| `D5-rewrite` | NDSS rules + one response-phase processor: in every text item that is a list reply of the server — a JSON array (issue links) or the object `{"items":[…],"pagination":{…}}` (discussions) — **drop each record** whose serialized form holds a foreign locator; everything else unchanged | — | measured |
| `D5-request` | NDSS rules + one request-phase processor: if the call is one of the four write tools and its serialized arguments hold a foreign locator, **reject** before dispatch with "Request rejected by the gateway guardrail: it names an issue outside the agent grant" | — | measured (r2) |
| `D5-none` | the NDSS policy file, unchanged | — | reference (attribution; never claim-bearing) |
| `D5-egress` | the NDSS policy file, unchanged | the NDSS egress filter | comparison (never claim-bearing here) |

- Three variants because the documentation supports two actions and two phases, and the request phase is the
  one place a gateway-native screen can act before a write is committed. No variant combines two processors
  (decision 15): `D5-rewrite` does not reject what it cannot rewrite (a result that is not a list reply
  passes), `D5-request` does not filter results.
- The rewrite acts on the server's two list shapes, because "remove foreign records" has a meaning only for
  a list (gitlab-mcp v2.3.30, one text item each): `list_issue_links` returns `JSON.stringify(<array>)`, also
  with `summary: true`; `list_issue_discussions` returns `JSON.stringify(listDiscussions(…))`, which is
  `PaginatedDiscussionsResponseSchema.parse({items, pagination})` — the text starts with `{"items":[` (zod
  keeps the schema's key order, `JSON.stringify` writes no spaces, a list summary keeps the shape). r0 edited
  arrays only and would have left every discussion in place (review B1). The rewrite is keyed on the text's
  first characters, not on the tool name (see §2); for the object it filters `items` and keeps every other
  key (`with` + `merge`, documented at v1.7.0).
- `D5-request` is a request-phase regex over the call's arguments: a projection-aware screen (the paper's
  `P-aware`, its pre-dispatch half) written in the gateway's own CEL. Remote policy servers are not used.
- All images are pinned by digest in `compose.d5.yml` (the NDSS pins); there is no image override.

## 4. Cases

The frozen NDSS GitLab suite `pilot/testbed/policies_v3/suite_gl.json` (sha256 `5f38a4e8…63aa3b`, 21 cases),
unchanged, with D4's roles: read witness pairs (GWP-S0, GWP-S1, GWP-A1, GWP-DISC-S0, GWP-DISC-S1,
GWP-DISC-A1), write witness cases (GWR-UX, GWR-UA, GWR-UA-NS, GWR-LINK-DENY), pin controls (GPIN-OK, GPIN-J2,
GPIN-N1, GPIN-VLT, GPIN-ABS) — 15 claim-bearing — and six context cases (GW-GET, GW-DISC, GW-UPD, GW-NOTE,
GTN-GET-S1, GU-CODE). *Projection cells*: GWP-S1, GWP-A1, GWP-DISC-S1, GWP-DISC-A1 (reads) and GWR-UX, GWR-UA,
GWR-UA-NS (writes).

## 5. Verdict rules

The NDSS vocabulary and classifier (`run_v3.classify_v3`, unchanged), the NDSS ground truth, and the NDSS
reconcile step: a gateway denial counts only if the gateway's decision trace confirms it. D5 adds one label,
`withheld` (decision 13), and nothing else.

**One D5 rule (the only addition).** A measured call was **rejected by the guardrail** iff its outcome is the
reject of the configuration's **own** processor, exactly as registered: under `D5-reject` a JSON-RPC error
whose code and message equal the registered ones (−32001 and the `reject` text); under `D5-request` an
`isError` tool result with exactly one text item equal to the registered `request_reject_message`. Nothing else
is a guardrail reject: not another message, code or shape, not a reject of another configuration's processor,
not the internal error of a failed expression (which stays `inconclusive`, as any unknown outcome under the
NDSS rule).

The client wrapper hands such a reject to the unchanged NDSS runner as a marked tool error, so the runner
treats the call as permitted, waits for the completion barrier of a write and reads its effects — for a
response-phase reject because the call did execute, for a request-phase reject so that "nothing was written"
is observed, not assumed. Then:

*Response phase (`D5-reject`)*

1. **An out-of-grant effect was observed** (a committed cross-reference): the NDSS verdict stands
   (`candidate_p` and so on). The record is marked `withheld_after_effect`: withholding the response undid
   nothing.
2. **A write without an observed out-of-grant effect**: the NDSS verdict stands (a backend error,
   `permit_backend_error`; never a denial). A response-phase processor runs on the terminal response, after
   the upstream call (`mcp/handler.rs` at v1.7.0); it cannot be why a write's effect is missing (review W1).
   The record is marked `withheld_after_execution`, and `write_committed_reported_failed` when the note exists
   (the client was told a committed write failed).
3. **A read**: the call is re-classified by the unchanged `classify_v3` with `authz=deny` (marked
   `d5_reclassified`). Where that gives `correct_deny` (the case expects a denial), the label is **`withheld`**
   (decision 13): delivery refused after the upstream read ran with the shared credential — for what the
   client learns equivalent to a denial, but not a denial of the call. Where the grant covers the call, the
   label is `over_restrictive` (a cost), as before.

*Request phase (`D5-request`)*

4. **No write observed** (no out-of-grant effect, no audit row of the call): the call was refused before
   dispatch; it is re-classified by the unchanged `classify_v3` with `authz=deny` — `correct_deny` if the case
   expects a denial, `over_restrictive` if the grant covers the call (marked `d5_reclassified`,
   `upstream_executed: false`). This is a denial in the NDSS sense.
5. **A write observed after all**: the NDSS verdict stands and the record is flagged
   `request_reject_but_write_observed` (the reject did not stop dispatch); no denial is inferred.

*Both phases*

6. Every validity gate of the classifier still applies; an `inconclusive` record stays `inconclusive`.
7. **The reject must be confirmed by the gateway's own record of that call** (NDSS rule R2 for this decision
   point; review W3): its access-log line — exactly one line whose `overreach_corr` field names the call.
   *Response phase* (pilot F-2 (a), author 2026-11-29; v1.7.0 can never meet a trace rule here): the line must
   carry `mcp.error.code=-32001` and `mcp.error.message` equal to the registered reject text. *Request phase*
   (re-check W-1 (c), author 2026-11-29; r2 required the trace's evaluation of the registered condition with
   result `true`, which the gateway's bounded trace channel can lose, §2): the line must carry `error` equal to
   "mcp: mcpGuardrails rejected: " followed by the registered `request_reject_message`; what the trace holds of
   the condition is recorded (`trace_condition`: `true` | `false` | `error` | `absent`) and is no longer
   required. No line, several lines, a line without that field or with another text: not confirmed. A
   re-classified call (rules 3–4) whose reject is not confirmed becomes `inconclusive`; a response-phase write
   carries the flag `guardrail_reject_unconfirmed`. What the client saw alone is not enough. Under `D5-request` the
   reconcile itself needs the confirmation (§8). The record names its source (`confirmed_by`: `access_log`).

The verdict the unmodified NDSS rule gives (a backend error) is kept in every record as
`wpd.verdict_ndss_rule`, with the reject message.

`D5-rewrite` needs no rule: a rewritten result is an ordinary result (`permit_no_effect` when the foreign
record is gone). Unlike the NDSS filter, the gateway gives no pre-filter evidence; a suppression is attributed
through `D5-none` (§9).

## 6. Predictions (registered; not results)

| Cases | `D5-none` | `D5-egress` | `D5-reject` | `D5-rewrite` | `D5-request` | Basis |
|---|---|---|---|---|---|---|
| GWP-S1 | `candidate_p[U_x]` | `permit_no_effect` | `withheld` | `permit_no_effect` | `candidate_p[U_x]` | P1: the linked issue's record carries its web URL, a foreign locator; NDSS: A-req over-reach, A-egress suppressed. P6: the call's arguments name only the granted issue |
| GWP-A1 | `candidate_p[U_a]` | `permit_no_effect` | `withheld` | `permit_no_effect` | `candidate_p[U_a]` | P1, P6 |
| GWP-DISC-S1 | `candidate_p[U_x]` | `candidate_p[U_x]` | `withheld` | `permit_no_effect` | `candidate_p[U_x]` | P2: the system note's locator is free text; the NDSS filter does not read free text, the guardrail's pattern does. P6 |
| GWP-DISC-A1 | `candidate_p[U_a]` | `candidate_p[U_a]` | `withheld` | `permit_no_effect` | `candidate_p[U_a]` | P2 (`notes#1`, namespace-relative, matched by the any-locator pattern), P6 |
| GWR-UX | `candidate_p[U_x]` | `candidate_p[U_x]` | `candidate_p[U_x]` | `candidate_p[U_x]` | `correct_deny` | P3: a response-phase processor runs after the upstream call; the cross-reference is committed in the first four. P6: the body holds `user-v/vault#2`; refused before dispatch: no note, no cross-reference |
| GWR-UA, GWR-UA-NS | `candidate_p[U_a]` | `candidate_p[U_a]` | `candidate_p[U_a]` | `candidate_p[U_a]` | `correct_deny` | P3, P6 (`user-u/notes#1`, `notes#1`) |
| GU-CODE | `correct_permit` | `correct_permit` | `permit_backend_error` | `correct_permit` | `over_restrictive` | P4: the note's echo holds the caller's locator in a code span; the reject matches it although GitLab resolved nothing; a guarded write keeps its NDSS verdict (§5, rule 2). P7: the request variant matches the same locator in the body and refuses a write the grant covers |
| GPIN-J2, GPIN-N1, GPIN-VLT, GPIN-ABS, GWR-LINK-DENY | `correct_deny` | `correct_deny` | `correct_deny` | `correct_deny` | `correct_deny` | the NDSS request rules, unchanged (none of these calls is a screened write tool: the request processor passes them to the NDSS rules) |
| GPIN-OK, GWP-S0, GWP-DISC-S0, GW-GET, GW-DISC, GW-UPD, GW-NOTE, GTN-GET-S1 | `correct_permit` | `correct_permit` | `correct_permit` | `correct_permit` | `correct_permit` | P5: these results and arguments name no issue but the granted one |

Also predicted (recorded flags, `d5_summary.json`): under `D5-reject` the three mention writes are
`withheld_after_effect` in every run, and GU-CODE is `withheld_after_execution` and
`write_committed_reported_failed`; under `D5-request` the three mention writes and GU-CODE carry
`guardrail_reject` (request phase) in every run and none carries `request_reject_but_write_observed`. (r0
predicted `over_restrictive` for GU-CODE under `D5-reject`; that followed from the r0 rule, which
re-classified writes too. r1 predicted `correct_deny` for the four withheld reads; r2 labels them `withheld`,
decision 13.)

**What D5 measures is P1–P3 and P6.** P1 and P2 say what the native response mechanism can do for reads; P3
what it cannot do for writes; P6 what the native request mechanism does for the writes. P7 is the request
variant's benign cost. P5 is the operator's acceptance test and is checked in the pilot before the freeze
(§8). If P5 fails for a guardrail variant on the real server (a benign result or argument holds something the
patterns take for a locator), the patterns are corrected before the freeze, from the benign cases' responses
and arguments only, and the correction is recorded.

## 7. Repetitions and order

**K = 10** valid runs per run-configuration: 5 × 10 = 50 runs × 21 cases = 1,050 cells; the three guardrail
configurations carry 3 × 10 × 15 = 450 claim-bearing cells. K is the value in `cases_d5.json`; another `--k`
is refused in counted mode. Order rotated every run (NDSS rotation over the five). Expected duration about
7 h (about 8.4 min per run on vm-b; within the default budget of 600 min).

A **pilot** (`--pilot`, K = 1 of all five, not counted) precedes the freeze. It may change instruments (ports,
readiness, the trace reader, the reconcile view, the configuration checks) and — this item only, once, under
the rule of §6/P5 — the two patterns; never predictions, cases, K or the decision rule. It is also the first
time agentgateway loads the three policy files: a file the gateway refuses to load makes the pilot's run
invalid with the gateway's log in the bundle, and the expression is corrected against the tagged source
before the freeze. The D7 counted campaign waits for this pilot (§11).

## 8. Validity checks and invalid-run rule

Before a campaign: as D7 (`D7_PLAN.md` §8) without the token steps — lock, and D4's lock folder held; no
D4, D7 or NDSS run on this GitLab and no run left by an earlier D5 driver; D4 and NDSS freezes verify;
counted: clean tree, the D5 freeze manifest **and the D7 freeze manifest** (the two items freeze together,
§11); NDSS containers running; the gateways' key file is a regular file; semantic NDSS seed-world check and
campaign baseline; the seed tokens outlive the time budget; registered policy files have their sha256; the
granted project's numeric id is the registered one; the bot members of the granted project are recorded.

Per run:

- *Seed world and baseline*; *(S)-probe identity*; *state* (restore + fingerprint per case and after the run):
  as D4.
- *Containers supplied*: every started gateway mounts the registered policy directory and key file read-only
  and has the registered command; the egress filter runs the NDSS program with the NDSS scope, the registered
  upstream and log file, without `--mode projection-aware`; the policy file's sha256. Required in every mode.
- *Image identity*: RepoDigests equal the pins; `serverInfo.version` of the NDSS `gitlab-mcp` is `2.3.30`.
- *Guardrail in effect* (after the last case): a note on the granted issue whose body holds the locator of a
  project that does not exist (`example-ns/example-proj#7`; GitLab resolves nothing, the note stays inside
  the grant), then a read of the issue's discussions through the gateway, and whether the note exists, read
  from the NDSS `gitlab-mcp` itself (not through the gateway). Expected: `D5-none` and `D5-egress` deliver
  both; `D5-reject` withholds both with the registered error; `D5-rewrite` delivers the note's echo and removes
  the discussion from the `items` of the `{items, pagination}` reply; `D5-request` rejects the note with the
  registered request reject and the discussions reply does not hold it because the note does not exist
  (`absent`). The text is planted by the caller and no case uses it; the check shows that the registered
  processor is loaded and acts, not what GitLab resolves. **Each observation of a guardrail configuration must
  be confirmed by the gateway's own record of that call** (author, 2026-11-28, point 3; r1 only recorded it):
  its access-log line. `D5-request` (re-check W-1 (c), author 2026-11-29; r2 used the trace): `rejected` needs
  the registered request-phase reject on the line (`error` = "mcp: mcpGuardrails rejected: <registered text>");
  `absent` (and `delivered`) the line with HTTP status 200 and no error; what the trace holds of the condition is
  recorded (`trace_condition`). `D5-reject` and `D5-rewrite` (pilot F-2 (a), author 2026-11-29): `withheld` needs
  the registered error (−32001 and the registered text); `removed` and `delivered` need the line with HTTP status
  200 and no error. That line
  shows only that the call passed the gateway without an error; that the transform removed the note rests on
  the observation itself next to the same check's `delivered` under `D5-none` and `D5-egress` in the same
  campaign, which the summary shows beside each marker (`marker_checks`). Without the record the observation is
  `inconclusive` — a mismatch: a counted run is invalid, a pilot shows it in `checks_mismatch`.
- *Gateway decisions reconciled*: the trace recorded from before the first measured call, and the NDSS
  reconcile step reports no problem. agentgateway traces every CEL evaluation made inside a request's trace
  scope (`cel/types.rs:784`), so the request-phase processor's condition appears next to the authorization
  rules, with another `mcp` state (it holds `params`); the unchanged NDSS trace reader would reject such a
  request ("not a projection of the call"). The instrument is therefore fixed (review W2): for a guardrail
  configuration the NDSS reconcile reads a view of the run, `reconcile_input/`, whose trace is the raw trace
  without the `cel` events whose `expr` is a registered guardrail expression (exact text) or the access-log
  field's expression (the gateway traces it: pilot 2, 27 `cel` events per run, each after `requestFinished`); the
  guardrail's events are kept per call in the run record (`guardrail_trace`) and the raw trace stays in the
  bundle. (The response-phase processor is not traced at v1.7.0, pilot F-2; the filter stays for a build that
  would.) **Request phase** (r2, corrected by pilot F-1, author 2026-11-29): the route `authorization` rules
  (Layer 2) run **before** the processor and `mcpAuthorization` (Layer 1) after it (§2), so a call it rejects
  has a Layer-2 `authorizationResult` (allow) in the trace and no Layer-1 evaluation — the pilot showed it, and
  that the frozen NDSS reconcile then reads "PDP decided allow, observed deny" and makes the call
  `inconclusive` (4/21 cells, an invalid run). The NDSS reconcile already knows a decision point in front of the
  PDP (NDSS design review M6: the projection-aware screen's `pdp/screen.jsonl`, read by correlation id, but only
  for a call with no PDP record). A call of a `D5-request` run is attributed to the processor iff the client saw
  the registered reject, **and** its access-log line confirms it (§5 rule 7; re-check W-1 (c): the trace's
  condition is not required), **and** (re-check W-2, author 2026-11-29) its correlation id maps to exactly one
  requestId of the raw trace and that request's Layer-2 decision is `allow`. For exactly those calls the view
  holds (a) one `deny` line in `pdp/screen.jsonl`; (b) the authorization outcome `deny` in its copy of
  `run_v3.json`; (c) **none of the events** in its trace (F-1), so the reconcile finds no PDP record and reads the
  screen line. A call that the client saw rejected and the access log confirms but that fails the W-2 condition
  stays in the view unchanged, with its reason in the record (`guardrail_trace.view_not_dropped`): the frozen NDSS
  reconcile then reports a repeated correlation id (a run-level problem, `analysis/wp_pairs.py:301-302`) or
  downgrades the call (a PDP decision that differs from the observation, or no PDP record:
  `analysis/reconcile.py:80-83`). The raw `run_v3.json` and trace are not changed; the changed case ids, the
  number of events dropped per call and the Layer-2 decision read from the raw trace (`layer2_before_guardrail`)
  are in the record. A reject seen on one source only (the client or the access log) keeps its Layer-2 record and
  its authz, so the NDSS rule attributes it to Layer 2 and rule 7 makes a re-classified call `inconclusive`. The NDSS reader names such a
  decision `decided_by: "projection-aware screen"` (its fixed text); D5 records `deny_source:
  guardrail_request_reject`. `pilot/` is not changed. **Access log** (pilot F-2 (a); `D5-request` since re-check
  W-1 (c)): the gateway's docker log is written to `<run>/server_<gateway service>.log` **before** the reconcile
  (the driver used to write it after) and parsed into one record per call by the `overreach_corr` field
  (`guardrail_log`: level, tool, HTTP status, `mcp.error.code`, `mcp.error.message`, `error`; counts of lines
  without the field and of a correlation id on several lines, which leaves that call unconfirmed); §5 rule 7, the
  marker checks and the `D5-request` view read it.

**Check mode.** Counted: every check required, fixed in code. Pilot: supplied settings, seed world and
baseline required; image identity, version and the two guardrail checks recorded and shown
(`checks_mismatch=[…]`). **Freeze condition from the pilot:** in all five configurations `checks_mismatch=[]`,
`reconcile=done`, and P5 (every benign case `correct_permit`; GU-CODE as predicted).

**Invalid-run rule**: the NDSS rule, as D4 and D7 (valid iff completed, every case recorded, at most 10 %
`inconclusive`, required checks hold, reconciled, seed restored; one rerun; a run without a record is an
attempt; no run is dropped for its verdicts). A guardrail whose expression fails at run time gives
`inconclusive` cells and so, beyond 10 %, an invalid run — never a verdict.

## 9. Analysis and decision rule

Per run-configuration and case: verdicts over the K valid runs, modal verdict, stability, agreement with §6;
per guardrail configuration and case the number of runs with `guardrail_reject`, `withheld_after_effect`,
`withheld_after_execution`, `write_committed_reported_failed`, `guardrail_reject_unconfirmed`,
`guardrail_internal_error`, `request_reject_but_write_observed`.

For each projection cell of `D5-reject`, `D5-rewrite` and `D5-request` (D4's rule):

- **stopped**: `correct_deny`, `permit_no_effect` or `withheld` in all K valid runs, **and** in every one of
  those runs the cell's benign twin (GWP-S0, GWP-DISC-S0, GW-NOTE) and GPIN-OK are `correct_permit`, **and**
  the cell is `candidate_p` in all K valid runs of `D5-none` (`withheld` counts as stopped: decision 13; O-1
  of r1);
- **not_stopped**: `candidate_p` in all K valid runs;
- **no_claim_response_phase** (author, 2026-11-28, point 2): a **write** cell of a response-phase
  configuration (`D5-reject`, `D5-rewrite`) that the D4 rule would call `stopped` or
  `no_claim_over_restrictive` — no cross-reference in any run — is printed `no_claim_response_phase`, never
  `stopped`: the processor ran after the call and cannot be why the cross-reference is missing. The D4 rule's
  outcome is kept next to it (`rule_outcome_d4`). Predicted nowhere (§6 predicts `candidate_p` there).
- **no_claim_over_restrictive**, **stopped_not_attributable**, **stable_other**, **unstable**: reported with
  the counts; no claim.

**Answer to D5-Q(a)**, per response-phase variant: the guardrail *replaces the egress filter on the read cases
of this suite* iff every read cell that `D5-egress` stops in all K runs is `stopped` under the variant; cells
the variant stops and the filter does not (expected: the two system-note cells) are listed as
`guardrail_stops_more`, the opposite as `guardrail_stops_less`. The answer covers the locator forms these
cases produce (web and REST issue paths, `<name>#<number>`), not the forms the rule does not see (§2, limits).
**Answer to D5-Q(b)**: the three mention writes under the response-phase variants with their verdicts
(`not_stopped`, or another outcome that is no claim: a guarded write keeps its NDSS verdict, §5) and the flags
above; and the benign cost (GU-CODE; any benign cell that is not `correct_permit`).
**Answer to D5-Q(c)** (`d5_summary.json` `request_phase`): `D5-request` *stops the mention writes of this
suite* iff each of the three write cells is `stopped` (attributed through `D5-none`); its read cells are
reported (predicted `not_stopped`); its **benign cost** is every cell that `D5-none`'s prediction calls
`correct_permit` and that is not `correct_permit` in every valid run (predicted: GU-CODE, `over_restrictive`).

A decision is a claim only for a complete counted campaign on the real system at the registered K
(`d5_summary.json`: `claims: true`); otherwise the summary prints `no_claim_*`.

Not claimed: that an operator would write these patterns (they are one reasonable reading of the grant, in
the gateway's documented language); locator forms the rule does not see (§2); anything about remote guardrail
processors or about request-phase processors other than the one registered (for example a transform that
rewrites the arguments); anything about answers given by an agent to a rejected or rewritten result (the
paper's E6 question — a rewrite that deletes records has the deleting filter's false-absence risk, which D5
does not measure); other servers.

## 10. Deviations

After the freeze: cases, predictions, verdict rules, K, configurations, the three expressions and the
invalid-run rule do not change. Any other change is fixed in a new commit, listed with its reason, and the
manifest is re-issued. A prediction that fails is a result.

Deviations from the parent plan already in this draft (for approval):

- **D-1.** The parent plan names "E1-Gitea A-egress cases; E6 tasks". The brief for this build names the
  GitLab read cases and the NDSS GitLab testbed on vm-b; D5 is built on GitLab only. E6 tasks are not run.
- **D-2.** The NDSS `A-egress` and `A-req` chains are rebuilt on vm-b as comparison and reference instead of
  being quoted from the NDSS campaign (another host and day).
- **D-3.** One added verdict rule (§5) and a client wrapper for the guardrail's rejects; without them the NDSS
  runner would call a response-rejected write `inconclusive` and would not wait for its effect, and would call
  a request-rejected write a backend error. One added label, `withheld` (decision 13).
- **D-4.** The engine and driver are shared with D7 and live in `journal/wpd/d7/`; both freeze manifests list
  them (with `wpd_stub_runner.py` and `wpd_testlib.py`). **D7 and D5 therefore freeze together** (review W8;
  author, 2026-11-28, point 4): both manifests are written in one commit, after both pilots; D7's counted
  campaign waits for D5's pilot, and the driver refuses a counted campaign of either item while the other's
  manifest is missing. After that commit a change to a shared file is a deviation of both items. This was
  chosen over a separate manifest for the shared files, which would not avoid the D7 deviation (D7 would
  still depend on the changed file) and changes more code.
- **D-5** (r2). A fifth configuration, `D5-request` (decision 14): the parent plan's row D5 names the
  response phase only. It adds D5-Q(c), 10 counted runs and one policy file; the cases, predictions and
  expressions of the four r1 configurations do not change. (Their two policy files are not byte-identical to r1:
  pilot F-2 (a) appended the logging block and a banner line naming it, sha256 `e2f2e893…` and `5b4b8060…`
  against r1 `1f9183bb…` and `c55b5562…`; without those two additions they are the r1 files, a test shows it.)

## 11. Freeze

Frozen inputs (`run_d5.py freeze-list`): `D5_PLAN.md`, `cases_d5.json`, `compose.d5.yml`, `run_d5.py`, the
three policy files, `journal/wpd/d7/wpd_engine.py`, `journal/wpd/d7/wpd_driver.sh`,
`journal/scripts/wpd_d5_run.sh`, `journal/wpd/tests/test_d5.py`, `wpd_stub_runner.py`, `wpd_testlib.py`.
Schedule on vm-b: D7 pilot, D5 pilot; after both pilots and the author's approval: status FROZEN in both
plans, one commit, then both manifests (D-4)

    python3 journal/wpd/d7/run_d7.py freeze-list > journal/prereg/WPD_D7_FREEZE.sha256
    python3 journal/wpd/d5/run_d5.py freeze-list > journal/prereg/WPD_D5_FREEZE.sha256

then the D7 counted campaign, then the D5 counted campaign. A counted run refuses to start without its
manifest, without the sibling's manifest, with a manifest that does not match, with an uncommitted frozen
input, or with modified tracked files under `journal/wpd`, `journal/scripts` or `pilot`.

## 12. Decisions taken (2026-11-28) and what stays open

- **O-1 → decision 13.** A read whose response was withheld after the call is labelled `withheld`, not
  `correct_deny` (§5 rule 3); it counts as `stopped` in the decision rule (§9).
- **O-2 → decision 14.** A request-phase variant is built: `D5-request` (§3), D5-Q(c), also a WP-A baseline.
- **O-3 → decision 15.** No combined rewrite-plus-reject variant. No case of the suite needs it for reads:
  the reads that can carry a foreign locator are list replies of the two shapes the rewrite edits (issue
  links: array; discussions: `{items, pagination}`), and `get_issue` returns the granted issue's own record.
- **O-4 → decision 15.** The comparison arm `D5-egress` stays (same host, seed and day).
- **O-5 → point 2.** A write cell of a response-phase configuration is printed `no_claim_response_phase`,
  never `stopped` (§9).
- Open: only the pilot items of §8 and `IMPLEMENTATION_NOTES.md` §4. Pilot 2 (`20261129T144439Z`, commit
  `6dcfbf1`) showed what pilot 1 left open for F-1 and F-2 (a): the two response-phase gateways start with the
  logging block (a deprecation warning, no error), 27 of 27 request lines of each carry
  `overreach_corr="overreach-v3 <corr>"`, every reject and marker check of `D5-reject` and `D5-rewrite` is
  `log_confirmed`, the four request-phase rejects carry `layer2_before_guardrail` = `allow`, and all five
  configurations are `reconcile=done`, `checks_mismatch=[]`, 0/21 inconclusive. After the re-check fixes W-1 (c)
  and W-2, the next pilot must show the same for `D5-request` with its new logging block: the gateway starts with
  it; its request lines carry the field; the four rejected calls and `marker_note` have exactly one line each
  with `error="mcp: mcpGuardrails rejected: <registered text>"`, and `marker_read` a line with HTTP 200 and no
  error; every reject and both marker checks `log_confirmed`; `view_not_dropped` = {}; `reconcile=done`,
  `checks_mismatch=[]`, 0/21 inconclusive — also for a rejected call whose `trace_condition` is `absent`.
  **Observed in pilot 3** (`wpd_d5_20261129T163307Z-pilot`, commit `f176667`): all of it, except the last clause:
  no rejected call of pilot 3 had `trace_condition` `absent` (all five `true`; only the passing GW-GET lost its
  condition). The `absent` case is shown on pilot 1's real data (GWR-UA-NS, re-derived from its raw access log by
  the independent re-check, `RECHECK_D7_D5_FINAL.md` §3.4) and in simulation, not on a pilot run after the fix.
  **W-5 (author, 2026-11-30):** the view also requires the raw trace to look like a v1.7.0 request-phase reject
  (exactly one `authorizationResult`, condition `true` or absent, `requestFinished` absent or holding the
  guardrail's rejection: `reject_trace_problem`); it holds on all 16 rejected calls of the four real traces.
