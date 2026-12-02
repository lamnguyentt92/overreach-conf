# WP-D items D7 and D5 — r1 → r2: the author's decisions of 2026-11-28 and pilot readiness (DRAFT r2)

> **Superseded in part (2026-11-29)**: by `FIX_D5_PILOT_F1_F2.md` (item 1's "argument rules are backend policies
> applied at dispatch" is wrong, pilot F-1: they are a route policy and run before the processor; the `reject` and
> `rewrite` files changed after r2, pilot F-2 (a), and the `request` file after the re-check, W-1 (c)). This file
> stays as the record of r2.

Fix agent, 2026-11-29 (Claude Opus 5.5). Inputs: the brief "finish WP-D D7/D5 r2", `FIX_D7_D5_r1.md`,
`journal/DECISIONS.md` rows of 2026-11-28 ("WP-D D7/D5 options" 11–15, "D7/D5 r1 points" 1–4), the partial and
untested edits of a stopped earlier agent (working tree; also branch `wip/stopped-prep-2026-11-29`, commit
`0b92fe3`). Base: HEAD `1080fe9`. Nothing was committed. Not touched: `journal/wpd/d4/`, `journal/prereg/`,
`journal/wpc/`, `journal/wpc_nc/`, `journal/scripts/wpcnc_run.sh`, `pilot/`, `journal/VERSION`, `CHANGELOG.md`,
`DECISIONS.md`. No Docker; no network; no secret file was read. Sources: agentgateway at tag v1.7.0, read with
`git show v1.7.0:<path>` in `/home/claude/scratch/wpd_survey/agentgateway`; the NDSS harness read-only
(`pilot/harness/overreach_pilot/analysis/{reconcile,wp_pairs}.py`, `realmode/run_v3.py`). Line numbers below are
of the r2 files.

## Summary

| Item | Status | Where (r2) |
|---|---|---|
| 1. GU-CODE under `D5-reject` predicted `permit_backend_error` | done (already in r1; confirmed) | `d5/cases_d5.json:506`; plan §6 `d5/D5_PLAN.md:204`, §5 rule 2; `tests/test_d5.py:49` |
| 2. a `D5-rewrite` write cell with no cross-reference is `no_claim_response_phase`, never `stopped` | done (both response-phase configurations) | `d7/wpd_engine.py:141-150`, `:1197-1205`; `d5/run_d5.py:506-518`; plan §9 `:313`; `tests/test_d5.py:657` |
| 3. trace confirmation **required** for the two marker checks | done | `d5/run_d5.py:432-448`, `:570-615`; plan §8 `:262`; `tests/test_d5.py:616`, `:777` |
| 4. D7 and D5 freeze together; D7's counted campaign waits for the D5 pilot | done (documented and enforced) | `d7/wpd_driver.sh:282-284`; `d7/D7_PLAN.md:3-6`, `:218`, §10 D-4, `:320-329`, §12; `d5/D5_PLAN.md` §2, §10 D-4, §11; both guides §0, §2, §3; `tests/test_d7.py:722` |
| 5a. decision 13: a read withheld after the call is `withheld` | done | `d5/run_d5.py:64`, `:358-364`, `:506-509`; `d5/cases_d5.json:499-` (four reads); plan §5 rule 3, §6, §9 |
| 5b. decision 14: request-phase variant `D5-request` | done | config `d5/cases_d5.json:140`, `:221`, `:280`, `:534`; policy `d5/policies/agentgateway-request/agentgateway.yaml`; `d5/run_d5.py:100-110`, `:190-213`, `:251-310`, `:343-350`, `:520-568`, `:751-771`; `d5/compose.d5.yml:57`; simulator `d7/wpd_engine.py:930-1047`; plan §1–§12; tests below |
| 5c. decision 15: no combined variant; the egress arm stays | done (documents; nothing built) | plan §2, §3, §12 |
| DRAFT r2 in plans / notes / cases | done | `D5_PLAN.md:3`, `D7_PLAN.md:3`, `d5/IMPLEMENTATION_NOTES.md:4`, `d7/IMPLEMENTATION_NOTES.md:4`, `cases_d5.json:4`, `cases_d7.json:4` |
| guides: "after a VM reboot" step, health check, K=1 pilot blocks, what to send back | done | `d7/RUN_GUIDE_vi.md:31-` (§0b), §1; `d5/RUN_GUIDE_vi.md:29-` (§0b), §1 |

Tests: `journal/wpd/tests` **108 passed** (D4 38, D7 39, D5 31; r1: 101). Simulations: D7 and D5 SIMULATED
PASS. D4 freeze 6/6 OK; NDSS freeze 176 files OK.

## The stopped agent's partial edits: kept, corrected, added

Inspected with `git diff -- journal/wpd` (5 files, +644/−125, plus the untracked request policy). **Kept**
after checking each against the v1.7.0 source and the NDSS code: the label `withheld` and its place in the
rule; the engine hooks `projection_ok` / `adjust_rule_outcome`; `marker_trace_confirmed` and the required
marker confirmation in `after_reconcile`; the request variant's expression, banner and rendered policy file;
`request_hit`, `toy_request_hook`; the per-configuration client wrapper and `is_request_reject`; the
request-phase branch of `apply_guardrail_rule`; the marker checks `rejected` / `absent` with the existence read
through the NDSS server itself; the compose service; the cases (configuration, service, policy, predictions,
bases); most new tests.

**Corrected (found wrong or incomplete):**

1. **Order of the request-phase processor in the simulator, and its consequence for the reconcile.** The
   partial toy gateway ran the request hook *after* the pinned policy and traced an authorization decision for
   every rejected call. agentgateway v1.7.0 does the opposite: `mcp/session.rs:303-309` ("run guardrails before
   other policies"; the guardrail call's `?` returns before `policies.validate` at `:309`), and the NDSS
   argument rules are backend policies applied at dispatch (`proxy/httpproxy.rs:405`, `:451-452`; after
   `session.rs:659` `send_single`). On the real gateway a request-rejected call therefore has **no**
   authorization evaluation in the trace; the unchanged NDSS reconcile then finds "no PDP record for this call"
   and makes it `inconclusive` — GWR-UX, GWR-UA, GWR-UA-NS and GU-CODE, 4/21, so **every `D5-request` run would
   have been invalid**. The partial simulation passed only because of the wrong order. Fixed:
   - toy order: `wpd_engine.py:930-947` (docstring), `:961-972` (`trace` split into snapshot / decision),
     `:1017-1037` (snapshot, hook, then the pinned decision only if the hook passed). Without a hook the trace
     is as in r1, so D7 is unchanged (its tests and simulation pass unchanged).
   - reconcile view: `run_d5.py:520-568`. The NDSS reconcile already has an input for a decision point in front
     of the PDP — `pdp/screen.jsonl` (NDSS design review M6; `analysis/reconcile.py` `screen_decisions`;
     `wp_pairs.screen_decisions`). For a request-phase configuration the view writes one `deny` line per
     correlation id whose registered condition the trace shows `true`, and sets authz `deny` in its copy of
     `run_v3.json` only where the client also saw the registered reject; the raw file is not changed, the changed
     ids are recorded (`guardrail_trace.screen.view_authz_deny`). One source alone leaves the call unattributed.
   - test `test_d5.py:498` `test_request_phase_reject_is_attributed_through_the_screen_log`: no view →
     `failed_reconcile`; filtered trace without the screen → 4/21 inconclusive ("no PDP record"), invalid; full
     view → valid; a reject the client did not see → "PDP decided deny, observed allow"; a reject the trace does
     not confirm → "no PDP record", flagged `guardrail_reject_unconfirmed`. `test_an_unconfirmed_guardrail_reject_is_no_denial`
     (`:582`) now expects, under `D5-request`, the NDSS reconcile's own downgrade.
   - source assertions: `test_d5.py:180` checks guardrail < `validate` < `send_single` in `session.rs`, the
     backend authorization in `httpproxy.rs` and the "initial request" snapshot (`httpproxy.rs:881`) through which
     a rejected call still joins to its user agent.
2. **The comparison with the egress filter included `D5-request`** (`set(s["vs_egress"])` would have had three
   members; the r1 test asserts two). D5-Q(a) is a response-phase question: `run_d5.py:728-732` restricts it;
   `:751-771` adds `request_phase` (D5-Q(c): write and read cells, `stops_the_mention_writes`, benign cost) and
   `:778-783` renders it.
3. **Negative-control expectations** (`test_d5.py:767-779`): with item 3 the required marker checks fail
   before the 10 % rule (`no-guardrail-trace` → "invalid (configuration check [...])"; `request-after-dispatch` →
   `marker_read` mismatch). The case-level effects stay tested in pilot mode (`:404`, `:582`).
4. Driver pilot test for five configurations (`test_d5.py:842`), plan and document tests (`:809`), D7 revision
   tests (`test_d7.py:51`, `:915`); a 130-character comment line in `compose.d5.yml:1-5`; "four configurations"
   in `cases_d5.json:326`, "both variants" in `:53`.

**Added (not in the partial):** the joint-freeze enforcement (item 4) and its test; `request_phase` in the
summary; all document changes (plans, notes, guides, both cases' status lines); this file.

## Per item

**1. GU-CODE under `D5-reject`.** Already applied in r1 (W1): `cases_d5.json:506` `permit_backend_error`; plan §6
row (`D5_PLAN.md:204`) and §5 rule 2. r2 only confirms: `test_d5.py:49` asserts it, the simulation observes it
with `withheld_after_execution` and `write_committed_reported_failed` (`test_d5.py:709`).

**2. `no_claim_response_phase`.** Engine: `Item.adjust_rule_outcome` (`wpd_engine.py:146-150`, default
unchanged) is applied in `summarize` after the D4 rule (`:1197-1205`; the D4 outcome stays as
`rule_outcome_d4`). D5 (`run_d5.py:511-518`): a write projection cell of a **response-phase** configuration whose
D4 outcome is `stopped` or `no_claim_over_restrictive` (no cross-reference in any valid run) becomes
`no_claim_response_phase`. The decision names `D5-rewrite`; the rule is applied to `D5-reject` too, for the same
reason (a response processor runs after the call). Other outcomes are unchanged (`not_stopped` stays; a
`D5-reject` write with `permit_backend_error` in every run stays `stable_other`, no claim). Plan §9
(`D5_PLAN.md:313`); test `test_d5.py:657` (counted tree with the write cells set to `permit_no_effect`: both
response configurations print the new label, `D5-request` stays `stopped`; the hook on each outcome).

**3. Marker checks need the trace.** `run_d5.py:432-448` `marker_trace_confirmed`: `withheld` / `rejected` need
the condition `true` for that check's own call; `removed` the condition `true` and the transform without
error; `delivered` / `absent` a condition evaluated without error. `:570-615` `after_reconcile`: an unconfirmed
observation becomes `inconclusive` (the original kept as `observed_before_trace_confirmation`) and is added to
`mismatch`, so a counted run is invalid and a pilot shows `checks_mismatch`. Plan §8 (`D5_PLAN.md:262`). Tests
`test_d5.py:616` (all three guardrail configurations, both check modes; the rule per observation) and the
negative control `:777`.

**4. Joint freeze.** `wpd_driver.sh:282-284`: in counted mode, after the item's own manifest, the driver refuses
while `journal/prereg/WPD_<SIBLING>_FREEZE.sha256` is missing ("D7 and D5 freeze together, after both pilots;
D7's counted campaign waits for it"), before anything is written or started. D7 plan: status (`:3-6`), §7 the
schedule (`:218`: D7 pilot, D5 pilot, joint freeze, D7 counted, D5 counted), §10 D-4, §11 (`:320-329`), §12 O-3.
D5 plan §2, §8, §10 D-4, §11. Guides §0, §2, §3. Test `test_d7.py:722` (a private prereg folder in the fake
repository; the real `journal/prereg/` is not written): D7 with only its manifest → "no D5 freeze manifest",
D5 with only its manifest → "no D7 freeze manifest", nothing written or started.

**5a. Decision 13 (`withheld`).** Checked against r1: r1 re-classified a withheld read with the unchanged
`classify_v3` and kept `correct_deny` (marked `d5_reclassified`; r1 O-1 asked for a separate label that must
also count as stopped). r2 (`run_d5.py:358-364`) replaces exactly `correct_deny` by `withheld`
(`over_restrictive` for a read the grant covers stays); `projection_ok` (`:506-509`) makes it count as
`stopped`; the request phase never uses it (a request reject is a denial before the call). Predictions: the
four read cells under `D5-reject` (`cases_d5.json:499-`, plan §6). Tests `test_d5.py:319` (label, stopped with
the D5 set, `stable_other` with the D4 default) and the simulation.

**5b. Decision 14 (`D5-request`).** Every field checked with `git show v1.7.0:…`:

| Field / fact | v1.7.0 source |
|---|---|
| `mcp.policies.mcpGuardrails.processors[]`, `kind: expression`, `condition`, `reject` (exactly one of reject/transform) | `schema/config.md:6285-6302` (`:6299` reject, `:6301` condition, `:6302` kind) |
| `methods: {"tools/call": request}`; `Request` = "Run before forwarding the MCP request" | `schema/config.md:6303`; `crates/agentgateway/src/mcp/guardrails/phase.rs:7-16`, `:11`; `examples/mcp-guardrails/expression/config.yaml:13`, `:23` |
| `mcp.params` — "Available only during request-phase CEL guardrails" | `schema/cel.md:198`; `guardrails/expression.rs:59-68` (`with_mcp_params`) |
| `mcp.params.name … && has(mcp.params.arguments) && …` | the documented request processors, `config.yaml:15-17`, `:25-26` |
| `toJson`, `regexReplaceAll`, `matches`, `in` | `schema/cel-functions.md:21`, `:43`, `:51`; `crates/celx/src/general.rs:27`, `:37`; `in`: the NDSS blind policy's own operator |
| configured reject `ErrorData(PERMISSION_DENIED, message)`; evaluation error `INTERNAL_ERROR` "guardrail check failed" | `expression.rs:79`, `:94-97` |
| order: guardrail, then `mcpAuthorization`, then dispatch | `mcp/session.rs:303-309`, `:620-661` |
| wire shape: an `isError` tool result with one text item, HTTP 200; internal errors stay JSON-RPC errors | `mcp/handler.rs:727-739`; `mcp/mod.rs:220-232`, `:282`, `:302-309`; `proxy/mod.rs:599`, `:718-724` |
| "The tool is not called." | `examples/mcp-guardrails/expression/README.md:50` |

- **Configuration**: `cases_d5.json:140` (`D5-request`, port 8405, admin 8414, `expect_checks` `rejected` /
  `absent`, reference `D5-none`), `:221` (service record), `:280` (policy and sha256), `:54-60`
  (`request_reject_message`, `request_write_tools` = the four write tools of the NDSS allow-list; a test
  derives the list from the NDSS policy, `test_d5.py:81`), `:534` (predictions); `compose.d5.yml:57`.
- **Policy file**: `policies/agentgateway-request/agentgateway.yaml`, sha256
  `dec70ee291ba57a0f2041d4e7e1cce3ff6dedd48d56792b16cac8c6157b39293`, rendered by `run_d5.py render-policies`
  (`--check`: all three OK). It is the NDSS deployed policy plus exactly one processor, proven by
  `test_d5.py:122`: without the `mcpGuardrails` block the YAML equals the NDSS `mcp.policies` and `targets`; the
  processor's keys are exactly `{kind, methods, condition, reject}`; its words are only `mcp, params, name, in,
  has, arguments, toJson, regexReplaceAll, matches`; its literals are the two registered regexes and the four
  tool names; `NON_MCP_ROOTS` finds nothing. The `reject` and `rewrite` files are byte-identical to r1
  (`1f9183bb…`, `c55b5562…`; asserted).
- **Predictions** (plan §6, `cases_d5.json:534`): the three mention writes `correct_deny` (P6), GU-CODE
  `over_restrictive` (P7, the benign cost), the read cells `candidate_p` as `D5-none`, everything else as
  `D5-none`.
- **Rule**: `run_d5.py:343-350` (a request reject without an observed write is re-classified as a denial; a
  write observed after all keeps the NDSS verdict, `request_reject_but_write_observed`); client wrapper
  `:251-310` (only the configuration's own reject is recognized).
- **Simulator**: `run_d5.py:190-213` (`request_hit`, `toy_request_hook`), the toy gateway's request hook in the
  real order (`wpd_engine.py:930-1047`), fault `request-after-dispatch` (`run_d5.py:492`,
  `wpd_engine.py:1025`).
- **Tests**: `test_d5.py:49` (configurations, predictions), `:81` (hits), `:122` (policy file), `:180` (source),
  `:225` (compose, no port twice), `:271` (wrapper), `:374` (rule), `:404` (a reject that does not stop
  dispatch), `:498` (screen log), `:582`, `:616`, `:657`, `:709` (simulation, `request_phase`), `:767-779`
  (planted faults), `:842` (driver, five configurations).

**5c. Decision 15.** Plan §3 (no variant combines two processors), §12 O-3 and O-4 closed; `D5-egress` stays.

**Decisions 11 and 12** (not in the brief's list; documents only): D7 plan §12 O-1 → 11 (both roles), O-2 → 12
(residual bot accounts accepted, recorded, disclosed; `D7_PLAN.md:91`).

## Pilot readiness

- Status DRAFT r2: `D5_PLAN.md:3`, `D7_PLAN.md:3`, `d5/IMPLEMENTATION_NOTES.md:4` (§2.6 request phase, §3 items
  8–9, §4 two new unverified rows, §5), `d7/IMPLEMENTATION_NOTES.md:4`, `cases_d5.json:4`, `cases_d7.json:4`.
- Guides, §0b "Sau khi VM khởi động lại": the D4 guide's bring-up command (`COMPOSE_PROFILES=gl docker compose -f
  testbed/compose.gl.yml up -d --no-recreate` in `pilot/` with `.env` and `secrets/tokens.env` loaded in a
  subshell; `--no-recreate` never recreates an NDSS container), the sign-in wait (as `gl_setup.sh` and the D4
  guide), then a read-only health check: the four containers' state, the GitLab sign-in page, an MCP
  `initialize` of the NDSS `gitlab-mcp` (`run_<item>.py ready`, version 2.3.30), `restore --check-only`
  (`RESULT <item>-seed-check`), left lock folders with their pid's command line; D7 also `revoke-all`. What to do
  if a line differs (restore, Docker daemon, lost bridge routes: send output, never `down -v` or
  `gl_setup.sh`). §1: the paste-once pilot blocks (`nohup` + `tail -F`, no tmux) and what to send back.
- Ports for D5 on vm-b: 8401–8405 and 8411–8414 (r1: up to 8413).

## Tests and simulations

- `cd /home/claude/overreach && PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider
  --basetemp=<scratch> journal/wpd/tests` → **108 passed in 365 s** (D4 38, D7 39, D5 31).
- `bash journal/scripts/wpd_d7_run.sh --simulate` → `RESULT d7-sim: PASS faults=none run-configs=6 k=2 cases=21
  mismatches=0` / `RESULT wpd_d7: SIMULATED PASS`.
- `bash journal/scripts/wpd_d5_run.sh --simulate` → `RESULT d5-sim: PASS faults=none run-configs=5 k=2 cases=21
  mismatches=0` / `RESULT wpd_d5: SIMULATED PASS`.
- `sha256sum -c journal/prereg/WPD_D4_FREEZE.sha256` 6/6 OK; `pilot/prereg/hash_manifest.sh --check` 176 OK;
  `run_d5.py render-policies --check` 3/3 OK.
- Clean-up, listed then deleted by explicit path (`journal/results/` was empty before and is empty again):
  `journal/results/wpd_d7/{20261129T100615Z-sim/, 20261129T101530Z-sim/}` with their `.zip` and `.zip.sha256`,
  `journal/results/wpd_d5/{20261129T100625Z-sim/, 20261129T101540Z-sim/}` with their `.zip` and `.zip.sha256`,
  the then-empty `wpd_d7/`, `wpd_d5/`; the pytest base folders and simulation outputs of this work in
  `/home/claude/scratch/wpd_r2_tmp/`. No `/dev/shm` session directory was left. Not mine, left in place:
  `journal/wpd/tests/__pycache__/test_d4.cpython-313-pytest-9.1.1.pyc` (2026-11-27), `/tmp/pytest-of-root/`
  and `/tmp/wpcnc_r2_*` (the WP-C Nextcloud agent's).

## For the author

1. **Point 2 scope**: applied to both response-phase configurations (`D5-reject` and `D5-rewrite`); the decision
   names `D5-rewrite`.
2. **Reconcile view for `D5-request`** (an instrument choice made here): the view writes `pdp/screen.jsonl` and
   sets authz `deny` in its copy of `run_v3.json` for confirmed request rejects, so the unchanged NDSS reconcile
   attributes them as it attributes the NDSS projection-aware screen (its fixed label `decided_by:
   "projection-aware screen"` appears in `run_v3.reconciled.json`). Without it every `D5-request` run is invalid
   on the real gateway (source reading). The pilot must show that a rejected call has no `authorizationResult`;
   if it has one, the call is `inconclusive` (fail-safe) and the view is corrected before the freeze.
3. **Request rule's tool list**: the four write tools of the NDSS allow-list; reads are not screened (no read's
   arguments name a foreign issue), `create_issue_link` is not screened (the NDSS rules deny it).
4. **Counted size**: D5 is now 5 × 10 = 50 runs, about 7 h (default budget 600 min).
5. **Commit r2 before the pilots** (N9): otherwise every record is `git_dirty_inputs: true`.
6. Unverified until the pilot (D5 notes §4): the three files load; both reject shapes on the wire; the trace
   shapes the view relies on; `toJson(mcp.params.arguments)` on the gateway's params type.
7. Release owner: `journal/VERSION`, `CHANGELOG.md` (not touched by rule); `DECISIONS.md` already holds
   decisions 11–15 and points 1–4.
