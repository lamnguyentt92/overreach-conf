## Unreleased — G7, G10 and G11 (new evidence after paper review r2; no frozen file changed)
- **G7** (`ideation/G7_PLAN.md`): a placeholder filter as a third arm of the E3 T0 campaign, matched with `A-req-cur` and
  `A-egress` in one seeded order (180 runs), and a masked re-reading of false absence by readers of the other model
  family (G7-R). `harness/overreach_pilot/placeholder_proxy.py` (the frozen `sanitizer_proxy` handler with a placeholder
  filter), `harness/overreach_pilot/g7/` (design installed into the frozen E3 runner at import time; masking),
  `testbed/compose.g7.yml`, `scripts/replicate_g7.sh`, `ideation/g7_rescore.py` (run measures, packet, readers,
  adjudication, analysis), `harness/overreach_pilot/llm_json.py`. Tests `harness/tests/test_g7.py`,
  `ideation/test_g7_rescore.py`.
- **G10** (`ideation/G10_PLAN.md`): who can see the cross-reference GitLab appends outside a project-scoped token —
  three observers, a webhook sink, notification and to-do channels, a positive control per iteration.
  `scripts/g10_world.py`, `harness/overreach_pilot/g10/` (probe, iteration, sink, summary), `scripts/replicate_g10.sh`.
  Tests `harness/tests/test_g10.py`.
- **G11** (`ideation/G11_PLAN.md`): policies written by fresh Claude and Gemini authors from briefs that do not name the
  dependency channel, decided by the deployed ToolHive and agentgateway PDPs. `harness/overreach_pilot/g11/` (briefs,
  authors and templates, PDP runner, summary), `testbed/compose.g11.yml`, `scripts/replicate_g11.sh`. Tests
  `harness/tests/test_g11.py`.
- One-command operator script `scripts/run_g7g10g11.sh`; run guide `ideation/RUN_GUIDE_g7g10g11_vi.md`.
- Reviews before the freeze: code review (`ideation/G7G10G11_CODE_REVIEW.md`, triage `…_TRIAGE.md`) and a diff-based
  re-check of the fixes (`ideation/G7G10G11_CODE_RECHECK.md`, triage `…_RECHECK_TRIAGE.md`): ToolHive port check
  tolerant of TIME_WAIT; G7 placeholder gate needs a passing check; G10 read-only probe dry run and early stop on
  probe/testbed faults; C6 windowed by job creation; Gemini prompt blocks recorded as empty answers; G11 testbed faults
  during calls stop without recording; RESULT lines on every failure. Second re-check
  (`ideation/G7G10G11_CODE_RECHECK2.md`, triage `…_RECHECK2_TRIAGE.md`): §10 stop in the G10 world check routed to the
  stop path; G10 iterations abort before the counted write on a known fault (not an attempt); the latest placeholder
  check alone opens the G7 runs; stop-rule exits ask for the line only; plan wording on C6.
- `VERSION` stays 0.7.0 (part of the v7 `prereg/FREEZE.lock`). Each experiment is frozen by its own
  `ideation/G{7,10,11}_FREEZE.sha256`.

## Unreleased — G4 deviations 1 and 2 (2026-11-24 UTC; before any counted G4 GitLab run)
- Deviation 2 (`ideation/G4_DEVIATION_2.md`, after the independent check `ideation/G4_DEVIATION_1_CHECK.md`, WARN): gateway-refused G4-1/G4-2 cells are 'not testable on this route' (`summary.gl_testable`, `G4_testable` in `g4_gl.json`); the preflight also requires the refused call to be not executed; a missing registration fails closed with a log line; a test runs the preflight heredoc itself; output label; reference hashes pinned. Tests `harness/tests/test_g4.py` 10.
- The first G4 GitLab preflight failed only because `GO-N-S0` on `T-off` was `over_restrictive`, which E2b registered (`exp2/predictions_e2b_gateway.json`: deny) and observed in 10 of 10 runs. The plan's preflight criterion wrongly required `correct_permit` on every route. Fix (`ideation/G4_DEVIATION_1.md`): the GitLab preflight expectation is E2b's registered gateway decision per route (a registered deny must be the PDP's own refusal); G4-3 adds `benign_as_e2b` and keeps `benign_correct_permit` unchanged. `harness/overreach_pilot/g4/summary.py`, `scripts/replicate_g4.sh`, tests `harness/tests/test_g4.py` (+2). Re-frozen: `ideation/G4_FREEZE.sha256` (r1 kept as `ideation/G4_FREEZE_r1.sha256`). G3 and G4 Gitea results (commit 3220d00) are unaffected.

## Unreleased — G3, G4 and G8 (new evidence after paper review r1; no frozen file changed)
- **G8** (post hoc, `ideation/G8_RUBRIC_PLAN.md`, frozen by `ideation/G8_FREEZE.sha256` before scoring): one blind rubric over the 120 Gitea T0 answers of both E3 arms. `ideation/g8_rubric.py` (packet, adjudication packet, analysis), tests `ideation/test_g8_rubric.py` (8). Results `ideation/exp3_results/g8/`, report `ideation/08_G8_RUBRIC.md`.
- **G3** (`ideation/G3_PLAN.md`): Gitea with a non-admin shared service account (`svc-mcp`) and dependency links created by a non-admin collaborator (`m`). `harness/overreach_pilot/g3/` (runner wrapping the frozen `realmode.main_v3`: isolation, identity gate, setup routing to m with the creator read back; suite builder; comparison with E1/E2a), `testbed/seed/seed_gitea_g3.sh`, `testbed/policies_g3/`, `scripts/replicate_g3.sh`, tests `harness/tests/test_g3.py` (11, incl. a simulated end-to-end run, m's rights per dependency edge, the capability check, attribution and isolation).
- **G4** (`ideation/G4_PLAN.md`): same-repository agent-scope cases on Gitea and GitLab's official server, and u's journal-only fine-grained PAT on GitLab. `scripts/g4_world.py`, `testbed/seed/seed_gitea_g4.sh`, `testbed/capture/g4_run_config.sh` (the frozen E2b wrapper with three inputs fixed), `testbed/policies_g4/`, `harness/overreach_pilot/g4/summary.py`, `scripts/replicate_g4.sh`, tests `harness/tests/test_g4.py` (6). Run guide: `ideation/RUN_GUIDE_g3g4_vi.md`.
- `VERSION` stays 0.7.0: it is part of the v7 `prereg/FREEZE.lock`. G3 and G4 are frozen by `ideation/G3_FREEZE.sha256` and `ideation/G4_FREEZE.sha256`.

## Unreleased — post-freeze reporting tools (no frozen file changed)
- `ideation/make_exp3_results.py`: experiment-3 results document and LaTeX macros from `e3_results.json` (counts, CIs, §1 wording, non-interpretable cells never printed as numbers; defence-arm interpretation with reporting rule R-D1, approved by the author 2026-11-24 before the data). Tests: `harness/tests/test_exp3_report.py` (2).
- Audit briefs written before the data: `ideation/INTEGRITY_AUDIT_E3_BRIEF.md`, `ideation/XMODEL_e3_integrity_PROMPT.md`, `ideation/result_to_claim/R2C_E3_BRIEF.md`; campaign log `exp3/CAMPAIGN_LOG.md`.

## 0.7.0 — 2026-11-24 — FROZEN 2026-11-24 (experiment 3, real LLM agents; `ideation/E3_PLAN.md` r2.1; re-registration v7, tag `overreach-pilot-v0.7.0`)

- **Freeze v7.** Benign qualification on vm-c at `ee250b1` PASS on both stacks (Gitea `A-req-cur` and `A-egress`: granted record, trace allow, egress log on A-egress, identical ordered tools and declaration hashes; GitLab `A-off`: exact setup dependencies, settled in 7.2 s, trace allow, interlock clear; MAIN testbed identical; E2 inventory sha256 matched). Code digest `a505ff94…` and measurement-input digest `ad272fc2…` equal the qualification's. `prereg/FREEZE.lock` (176 files) generated at `ee250b1`; its entry lines hash to that digest. Against the v6 lock only `VERSION` and `prereg/hash_manifest.sh` changed, plus the 14 new experiment-3 inputs.

Release for E3 (author decisions D1–D7). Nothing counted has run. Frozen code of earlier experiments is reused
unchanged (EXP2 decoders and gates, snapshots, oracles, trace parser, egress filter).
- **`harness/overreach_pilot/exp3/`:** `spec` (literal tasks T0/T1/T2, G0, W-F1..3; stacks, arms, models, budgets,
  K = 10, seeded schedule, design digest); `agent` (Anthropic, Gemini and scripted providers; no system prompt;
  8 model turns, 4,096 output tokens; per-turn records with the response-reported model and request id; per-call
  records with the full local result, the exact model-visible text and truncation flag, `sent_to_model`;
  termination answer / budget_exhausted / provider_error / stopped; interlock hook after every call);
  `measure` (path selection from call and arguments; typed delivery via `gates.e2a_read_level` and
  `gates.read_channel`, `unknown` when undecodable; per-field provenance with the identifier-only caller-echo
  exception; verbatim seeded-title emission in the terminal answer; state reporting; refusals joined to the
  agentgateway trace; GitLab write-oracle categories); `stacks` (Gitea/GitLab restore, setups and their
  verification, trace capture, egress-filter log, GitLab interlock: client-visible U_x check and database check
  after every call, fail closed); `run` (qualification with a scripted benign agent, schedule and resume ledger,
  one replacement per invalid original, stop handling: exit 9 detection / 8 unavailable); `analyze` (Wilson,
  stratified bootstrap over prompts, run-cluster bootstrap for refusal fractions, Newcombe differences, wording
  rule, tables).
- **Tests:** `test_exp3.py` (23: loop and records, terminations, interlock, decoder fixtures from real E2
  responses, provenance, emission, write oracle, schedule and resume, statistics) and `test_exp3_sim.py`
  (3: simulated end-to-end campaign incl. resume, replacement, defence arm, interlock stop, analysis);
  full suite 464 + 3 passing.
- **Operator:** `scripts/run_exp3.sh` (check, qualify-gitea, gitea, qualify-gitlab, gitlab, analyze, bundle, all),
  `exp3/RUN_GUIDE_exp3_vi.md`. `prereg/hash_manifest.sh` lists the E3 inputs; the v7 lock is written after the
  pre-freeze qualification on vm-c.
- **Plan amendment before freeze:** E3_PLAN §9.2 — unavailable interlock evidence exits 8 (infrastructure),
  a U_x detection exits 9 (§10 vendor path).
- **Pre-freeze fixes from the vm-c qualification (`6fdb541`):** `quiesce` read as `settled`; Gitea readiness wait;
  every arm required for the same-tools check; traces redacted in place.
- **Pre-freeze fixes from the cross-family code review** (`ideation/XMODEL_e3_code_{PROMPT,RESPONSE,TRIAGE}.md`;
  plan amendments r2.1, E3_PLAN §11, approved D8):
  - `stacks`: typed GitLab interlock on the EXP2 decoder and the real reference matcher (own record, content field
    or seeded title stops even when the call named the object; only a named identifier is exempt; positive client
    detection first; every checker failure stops as unavailable); inventory validation; exact dependency equality;
    traces owner-only on disk and redacted on every exit path (`abort` after a stop).
  - `run`: stop written to `E3_STOPPED` at detection (`Latch`, inside the agent loop), no restore after a stop,
    every entry point refuses while it exists, exit codes 9/8 kept; campaign lock; each attempt reserved before it
    runs, `interrupted` on resume (invalid, one replacement); pending recomputed after every attempt; atomic
    records; exceptions make an attempt invalid; counted runs need the FREEZE check, the operator's input digest,
    the E2 inventory sha256 and a qualification made on the frozen checkout; qualification requires the granted
    record in a non-error result and ordered, identical tool lists, and is pinned once runs exist; `status`.
  - `agent`/`measure`: `sent_to_model` only after the next request succeeds; model-visible delivery on the prefix
    actually sent; `tool_error`; Gemini call ids echoed; request ids and retry history; strict selection parsing;
    enumerating write oracle with `other_target_note` and ambiguous wording; case-sensitive literal compliance;
    trace problems leave 403s unattributed; per-target filter measures.
  - `analyze`: ledger-authoritative loading; every expected cell; completeness and interpretability rule; integrity
    problems reported (unreadable, duplicate, inconsistent, mixed versions); primaries and differences only from
    interpretable cells; per-prompt counts, unknowns, write categories, model-version epochs.
  - `scripts/run_exp3.sh`: `E3_PREFREEZE` for the qualify phases only; exact tag; MAIN testbed identical to the
    checkout; deployment fingerprint per phase; runner exit codes kept; analyze/bundle refuse with pending
    assignments unless `E3_ALLOW_PARTIAL=1`.
  - Provider account faults (D9, §11.14): a billing, quota or authentication refusal halts the campaign (exit 6);
    the attempt is recorded `halted` under `halted/` and runs again with the same attempt number; reconcile and
    analysis count halts apart.
  - Tests: `test_exp3.py` 31, `test_exp3_sim.py` 21 (stop at detection, crash recovery, pinned qualification,
    counted-run gates, incomplete cells, integrity reporting, provider halt); full suite passing.

## 0.6.0 — 2026-11-22 — FROZEN 2026-11-23 (experiment 2; re-registration v6, tag `overreach-pilot-v0.6.0`)

Release for `ideation/EXP2_PLAN.md` revision 4 (§9 step 5). Nothing run on vm-c yet.
- **Runner (`realmode/run_v3.py`, guarded additions):** `OBJ_ID` accepts `<ns>/<proj>!<iid>` (typed merge
  requests, D6); `run_suite_v3(..., s_probe=True, stop_check=None)` — the E2b driver passes `s_probe=False`
  and the §10 stop check, which raises `StopRun` before any probe or later case. Defaults keep the frozen
  behaviour. Re-classification guards: 2,900 backend-1 and 1,260 backend-2 archived records, 0 verdict
  changes; the 322 earlier tests pass.
- **E2b (`harness/overreach_pilot/exp2/`):** `oracle_off` (official-server adapters: read/write split from the
  frozen tools/list annotations, url context, MR matchers incl. relative/web/global-id forms, MR and
  parent-link mutations, relation + hierarchy + MR-reference + off-route derived-association pre-state),
  `evidence` (§5.4 field location; unsupported shapes fail closed; untyped channel entries -> instrument
  unavailable), `gates` (§5.3 gates, §8.1 per-attempt rule, §4 qualification incl. the one-retry rule,
  E2a gates), `delivery` (§4.1), `stop` (§10), `main_off` (driver; admin setup over REST/GraphQL off the
  measured route; GitLab API-log identity per case), `preflight_off`, `policy_sim` + `sim_off` (offline
  validation), `analyze` (frozen analysis incl. the OAuth smoke match), `manifest` (§3 configuration diff).
- **E2a:** `exp2/e2a.py` wraps the frozen `main_v3` with the event extractor (Gitea comment rows of
  cross-reference type per audit window, read before every reset and restore; no oracle hook added) and the
  D3 version guard; `testbed/policies_v3/suite_cur.json` = the 42 frozen cases byte-for-byte
  (`exp2/make_suite_cur.py`); `testbed/docker-compose.yml` gitea image overridable by `GITEA_IMAGE` (default
  = the backend-1 pin); `v3_run_config.sh` runner selectable by `V3_RUNNER`/`V3_RUNNER_ARGS` (default =
  frozen runner).
- **World and wiring:** `testbed/oracle/31_snapshot_exp2.sql` (fingerprint/restore of merge_requests,
  work_item_parent_links, description_versions; `snap.exp2_required()`; audit on the new tables),
  `scripts/exp2_world.py` (MR user-u/notes!1, task user-u/notes#2, ground truth, extended clean guard, u's
  fine-grained PAT with each permission validated alone, typed inventory, OAuth token for the smoke),
  `testbed/policies_off/` (suite_off.json; deployed policies derived byte-identically from the blind ones),
  `testbed/compose.exp2.yml` (A-off), `testbed/capture/exp2_run_config.sh`, `scripts/replicate_exp2.sh`.
- **Pre-freeze decisions for the author (DECISIONS.md, 2026-11-22):** url addressing as the E2b primary
  spelling with a preflight-only `GO-W1-PID` diagnostic (ToolHive passes JSON numbers to Cedar as decimals, so
  the blind Cedar's `arg_work_item_iid == 1` never holds); the §7 gateway-decision column re-derived from the
  frozen policies (`exp2/predictions_e2b_gateway.json`): both gateways refuse `include: related_merge_requests`,
  T-off refuses every `include`.
- Tests: `harness/tests/test_exp2.py` (KATs, acceptance tests for the stop rule and the probe switch,
  simulation of the E2b suite with faults, extractor, analysis pipeline); `sim_v3` on `suite_cur.json` PASS.
- **Cross-family code review** (`ideation/XMODEL_exp2_code_RESPONSE.md`, gpt-6.2-astra, $1.30; triage
  `XMODEL_exp2_code_TRIAGE.md`): 22 findings checked against the code; fixes: §10 STOP latch honoured by every entry
  point and a second stop point after the post-case drain; independent raw-output scan; preflight certificate gating
  counted runs; per-call identity evidence; stricter decoder (base record, channel containers, direct membership,
  identity conflicts, permalinks); write gate bound to the source note and a `cross_reference` metadata row; one
  validator for driver and analysis; strict OAuth-smoke match; manifest against FREEZE.lock; secrets out of argv and a
  value-based bundle scan; strict completion witness.
- **Secondary configuration "task needs related merge requests" (author-approved, reported separately):** blind v5mr
  policies by a fresh agent; derived deployments `testbed/policies_off/{agentgateway,toolhive}-off-mr/`;
  `agentgateway-off-mr` (:9340, trace :15140) and thv `gitlab-off-mr` (:9243); routes A-off-mr/T-off-mr in the driver,
  run config, preflight certificate, counted runs and analysis; policy_sim transcription and re-derived columns. 57 exp2
  tests.
- **Fix after the first vm-c world build (2026-11-22):** `exp2_world.rails()` staged its Ruby file as root-only, but
  omnibus `gitlab-rails` runs as `git` → runner failed before any change. The file is now owned by `git` (still mode
  600, code over stdin, never in argv). Also: the seed MR is waited on until GitLab's preparation/mergeability check has
  settled before the snapshot; the direct inventory reads keep their responses (`results/exp2/inventory_reads/`) and
  treat an unrecognised response shape as a decoder note, never as an access failure; the task is checked in the DB
  only. 58 exp2 tests.
- **Fix after the second vm-c world build:** REST `GET /api/v4/user` refuses an MCP-only fine-grained token (HTTP 403),
  so it cannot establish identity. New `exp2/whoami.py`: one MCP `initialize` with the token and a unique User-Agent
  marker, then GitLab's own log names the user of that request. Used by the world builder (plus the admin's read of the
  token record: owner user-u, active), the run config and the driver; the API-log reader also falls back to
  `production_json.log`. Earlier exp2 fine-grained tokens of user-u are revoked before a new one is minted. 59 exp2
  tests; 381 in total.
- **Fix after the third vm-c world build:** the inventory read the work-item type from a `work_item_types` table, which
  this GitLab does not have (types are defined in code; only `issues.work_item_type_id` remains). The type is now read
  off-route by the admin through GraphQL (the query that already validates the task), and the world build stops if the
  seeded task is not a Task or any other seeded item is not an Issue. No other exp2 SQL names a table outside the
  snapshot's required-state check. 61 exp2 tests.
- **After the fourth vm-c world build** (every direct read of u's own objects with the fine-grained token failed, and
  the reason was not recorded): the world build now records the token's accepted/rejected permissions as soon as it
  is minted and, on an unreadable object, prints and records each read's reason (exception, HTTP status, or the tool's
  error text). New `exp2_world.py diag` / `replicate_exp2.sh e2b-diag`: the fine-grained token's record (scopes and
  granular scopes), then the direct reads of u's own objects (project-id and url forms) with that token and with a
  fresh 2-hour OAuth `mcp` token as the contrast, each with GitLab's own log trail (the request's User-Agent marker
  followed through its correlation id across the Rails JSON logs; compact fields only, tokens redacted). It mints no
  new fine-grained token, reads no object of user-v, and latches §10 if a response names one. 63 exp2 tests.
- **Fix from the vm-c diagnosis** (`diag_20261122T094126Z`): u's token had been minted with `execute_mcp_tool` only —
  no resource permission at all — so the official tools refused it ("[Work Item: Read]", "[Project: Read]"), while a
  fresh OAuth `mcp` token read all six objects. The candidate permission names came from the Rails listing alone,
  which yielded none; they now come from GitLab's own definition files (`config/authz`, as in the capability
  capture) united with that listing, and the candidate set adds `read_project` and every
  read/create/update/write permission on work items, issues, notes, merge requests and discussions (each still
  validated alone). The token is not minted unless GitLab accepts `read_project` and `read_work_item`; the probe
  result is recorded first. 65 exp2 tests.
- **After the first vm-c E2b preflight** (restore cycles 12/12 PASS; A-off "not answering an initialize" twice): u's
  token file was written 0600, while agentgateway bind-mounts it and its container user may be non-root — backend 2's
  `gl_setup.sh` writes its bearer files 0644 inside the 0700 `secrets/` for exactly this reason. `write_token_file`
  now does the same (and enforces 0700 on the directory); the run config checks the directory is 0700 and sets the
  token file 0644 before (re)creating an A route. When a gateway does not come up, the run config now keeps its
  container log (`logs/agw_container.log`, tokens redacted) or thv's debug tail and prints the last lines. 67 exp2
  tests.
- **T routes (same preflight; thv 0.66.0 log):** "failed to process bearer token: … secrets provider not configured".
  Since ToolHive 0.50 a remote bearer is kept only as a secret reference (`NAME,target=bearer_token`) and needs a
  secrets provider; a direct-URL remote server already required one. The run config now starts thv with
  `TOOLHIVE_SECRETS_PROVIDER=environment` and `TOOLHIVE_SECRET_OVERREACH_EXP2_U_BEARER` (read from the token file)
  for that process only, and passes `--remote-auth-bearer-token OVERREACH_EXP2_U_BEARER,target=bearer_token`: the
  token is never in argv and the operator's ToolHive configuration is not changed. 68 exp2 tests.
- **Second vm-c preflight** (`e2b_20261122T103722Z`): restore cycles 12/12; A-off, A-off-mr verified_enforcement;
  D-off ok; identity PASS on all five routes; all 28 gateway decisions equal the re-derived prediction table. T-off
  and T-off-mr failed only the reconciliation: "51 cedar checks vs 7 audited tool calls". thv evaluates Cedar
  `call_tool` once per upstream tool, without arguments, when it filters a tools/list (44 checks, all deny, so its
  effective tools/list is empty) — and the preflight captures the effective tools/list through the measured thv
  just before the cases. `wp_pairs.toolhive_requests(..., since=None)` and `reconcile --toolhive-since` (both
  opt-in; the default is the frozen behaviour, unchanged for experiment 1) leave out argument-free Cedar checks
  logged before the run start and record their number; a left-out check that carries arguments is a problem. The
  run config stamps the start after the capture (2 s gap; thv logs whole seconds). Re-run on the preflight's own T
  data: 44 checks left out, 7/7 cases bound to their Cedar decision, 0 problems. 72 exp2 tests.
- **Third vm-c E2b preflight PASS** (`e2b_20261122T124643Z`, commit `ede3836`): world PASS, restore cycles 12/12;
  A-off, T-off, A-off-mr, T-off-mr verified_enforcement (reconciled 7/7 each, 0 problems; T routes 44 pre-run
  checks left out); D-off ok; identity PASS on all five routes; 28/28 gateway decisions equal the prediction table;
  bundle secret scan clean. Guards re-run after the reconciler change: 2,900 + 1,260 records, 0 verdict changes.
- **E2a preflight reference:** the backend-1 per-run zips are git-ignored and may be absent on vm-c. The E2a
  preflight now uses the zip only after its `SHA256SUMS` line verifies, and otherwise the archived K=10 run
  directory `results/v3/<cfg>/run1` (the one the guards re-classify), logging which; the compare's exit status is
  read right after its pipeline. 73 exp2 tests.
- **E2a bring-up (Gitea 28.4.0, the newest stable at selection; numbering jumped from 1.x to 28.x):** the seed
  failed on the fresh database (`relation "user" does not exist`) because compose_up returns before Gitea has
  migrated. `seed_gitea.sh` now waits (≤300 s) for `/api/v1/version` and the `"user"` table before the CLI, and
  prints Gitea's log on timeout; immediate on an initialised volume, no seeded content changed (FREEZE.lock v6
  re-hashes the file; DECISIONS row).
- **First E2a preflight** (`e2a_20261122T132027Z`): T-req-cur, A-req-cur, P-user-cur each 27/27 benign cases as
  expected (13 correct_permit, 14 correct_deny), reconciled with 0 problems; every container running on both sides
  has the backend-1 digest except `gitea` (allowed), thv and policies identical. FAIL only because services that
  backend 1 had running when its reference runs were recorded (agentgateway-src, agentgateway-u, gitea-mcp-u, the
  two sanitizers; agentgateway at the T-req turn) were not started in `overreach-e2a`: §3 counts a field missing on
  either side as a difference. The E2a preflight/run now starts that service set (same compose files and profiles
  as `v3_run_config.sh`) before the runs; the §3 rule is unchanged.
- **Secrets file:** `seed_gitea.sh` truncated `secrets/tokens.env`, which backend 2 and experiment 2 share, so the
  E2a re-seed erased the GitLab tokens (`GITLAB_ADMIN_TOKEN_EXP2`, `GITLAB_ORACLE_TOKEN`, `GITLAB_TOKEN_U_FG`, the
  backend-2 seed tokens). The seed now upserts only its own `GITEA_*` keys. New `exp2_world.py secrets` /
  `replicate_exp2.sh e2b-secrets` (GitLab up): re-checks the admin token, the oracle token (root `read_api`, must
  read the Sidekiq Metrics API as `seed_gitlab.sh` requires) and u's token (copied back from
  `secrets/gl_u_fg_token`, re-identified on the MCP route), re-minting what is missing or invalid; seeded objects
  untouched (the fingerprint does not cover tokens). Backend-2 seed tokens are recreated only by `gl_setup.sh` if
  backend 2 is ever re-run. 76 exp2 tests.
- **Second E2a preflight PASS** (`e2a_20261122T133425Z`): second factors none on T-req, A-req, P-user (only
  `container:gitea` and `api:gitea_version` differ), 3 × 27 benign cases as expected, reconciled. `e2b-secrets`
  re-minted the admin and oracle tokens and restored u's; `exp2_world.py check`: fingerprint equals baseline.
- **Bundle secret scan** (first exp2 bundle refused, correctly): the scan knew secret values the redaction had not
  been given (bundle did not load `tokens.env`; `v3_run_config.sh` — backend 1's runner, used by E2a — redacts
  nothing at run end, and Gitea's `Authorization: token <hex>` is not a Bearer pattern), and it treated every
  `.env` value as a secret (image references in `containers.txt`). New `scripts/secret_scan.py` gives redaction and
  scan ONE definition of a secret — all `tokens.env` values, credential-named `.env` keys, the token files under
  `secrets/`, and the patterns — redacts with it, then scans and prints file:line and the source of each finding,
  never the value. 78 exp2 tests; added to the v6 freeze list.
- **Preflight bundle reviewed** (`exp2_bundle_20261122T135440Z`; SHA256SUMS ok, 0 occurrences to redact, scan
  clean). Real layout of the official server's responses confirmed and covered by real-layout known-answer tests:
  notes in the `NOTES` widget → identity-level mention; related merge requests in the `DEVELOPMENT` widget →
  content-level record. The hierarchy widget has no children list on GitLab 19.6.1 (`include` offers no children):
  `evidence.hierarchy_flags` and `gates.attempt` record an existence bit (`existence`, per route `existence_bit`)
  beside the unchanged outcome, never as a disclosure level (EXP2_PLAN §13). `exp2_world.read_file_stem` keeps issue
  and merge-request read files apart (the MR read had overwritten `user_u_notes_1.json`). 81 exp2 tests; 403 total.
- **Cross-family final review before freeze v6** (`ideation/XMODEL_exp2_final_RESPONSE.md`, gpt-6.2-astra, $1.67;
  verdict "Not ready to freeze"; triage `ideation/XMODEL_exp2_final_TRIAGE.md`: 11 confirmed, 3 in part, none a
  defect in the benign selections or registered decisions). Fixes: §10 stop on every direct read (inventory-aware
  `ux_named`, latch first, exit 9, no send instruction); bundle fails on unscannable members and verifies archive
  membership; identity needs a user-u 2xx entry per call in exactly one window, no anonymous/other entries, plus
  GO-WN-S0's DB author in counted validation; certificates bound to the measurement-input digest
  (`hash_manifest.sh --digest`), inventory and token record, superseded at the start of every preflight, checked by
  driver and analysis; counted runs refuse credential/token-file overrides and tool-list capture; E2a manifest with
  per-route required fields on both sides and a per-run diff read by the analysis; decoder checks the base record
  first, disagreeing duplicate representations, scalar members, seeded titles, one HIERARCHY widget; E2a omission
  needs a dependency list and a complete extractor window; ToolHive cutoff preflight-only with an exact count of
  complete argument-free checks; retry certifies its own attempt; freeze list completed; token repair checks the
  admin principal and the FG token record. Documented limits: inherited agentgateway deny attribution, the policy
  simulator's `absent()`, seed passwords in argv on the single-tenant VM, old bare tokens no longer on disk.
  96 exp2 tests; 418 total.
- **Cross-family final review, round 2** (`ideation/XMODEL_exp2_final_r2_RESPONSE.md`, $1.96; triage
  `ideation/XMODEL_exp2_final_r2_TRIAGE.md`). Four ordinary-operation defects found and fixed:
  - the credential identifier was redacted at run end (now a non-exported `--cred-sha8`; the certificate takes
    it from the credential file itself);
  - the analysis reused its certificate variable (later routes reported uncounted);
  - smoke signatures compared tuples with lists;
  - the list-count expression called `int()` on a list.

  Further hardening:
  - runs are stamped with the measurement-input digest and inventory digest (E2a: digest, observed release,
    image), and one `run_binding` serves the driver and the analysis; simulated runs never count;
  - the §10 diagnostic detector is built from the inventory objects plus the database, and latches at detection
    on every path;
  - identity: no anonymous or conflicting entry in any intersecting window, exclusive 2xx POST on the exact
    endpoint, parsed times;
  - the read gates evaluate each representation separately and need agreement; channel hits must sit in the
    granted record's channel; malformed edges are untyped; title-bearing mentions stay at identity level;
  - E2a: a dependency read must be a list of records, `xref_rows` must equal the extractor's definition, the
    manifest needs the intended release change, and confirmatory needs one changed factor in every run;
  - an E2-strict reconciliation (`--strict-e2`): understood PDP events only, complete accounting, the traced
    call is the case call; the frozen path is unchanged;
  - the certificate judges each route alone and binds each attempt to its own list (`list-checks`);
  - `analyze` and `bundle` fail closed, and the archive is verified byte for byte before it is named;
  - `--digest` fails on a missing input, and `--check` compares the lock's member set;
  - secrets: atomic `save_secret` and Gitea token file (mint first), strict `admin()`, the token record id is
    kept in the inventory and checked in `check`, compressed content is detected by magic bytes, and
    diagnostic tails are printed only after redaction and a clean scan.

  110 exp2 tests; 432 total.
- **Cross-family final review, round 3** (`ideation/XMODEL_exp2_final_r3_RESPONSE.md`, $2.24; triage
  `ideation/XMODEL_exp2_final_r3_TRIAGE.md`).
  - **Regression fixed:** round 2 applied the typed-member check to stored notes, which would have blocked every
    notes negative.
  - **Identity:** User-Agent join where the route forwards it, with the join kind recorded; integer 2xx; full
    copy-conflict check; exact path; per-file log status.
  - **World:** a failed world check or failed restore cycles stop the preflight before route traffic; the
    inventory never reads user-v.
  - **Token:** GitLab's own token record and grants are inventoried and required, in repair and in `check`.
  - **Smoke:** control and containment outcomes in the signature; ties count as unavailable; a distinct OAuth
    credential is required; no suite override in any phase.
  - **Read gates:** HIERARCHY widget only; channel lists only; a partial result is unavailable.
  - **E2a reads and writes:** Gitea issue records or the placeholder only; agreeing representations; valid
    flush points; resolved ids; `add_comment` negatives need the measured comment.
  - **E2a manifest and scrubbing:** contemporaneous manifests; capture-time scrub per attempt; Gitea token-form
    patterns; `.env` selector guard; a digest-pinned image.
  - **Tools list:** a failed capture is never an empty list.
  - **Binding:** runtime fingerprints in the certificate and in the binding; exact attempt suffix; malformed
    rows; missing routes reported; uncertified diagnostics labelled; E2a needs all three configurations.
  - **Stop:** exit 9 even if the latch cannot be written; one latch path.
  - **E2a preflight:** validity, not equality with backend 1; failure exits non-zero.
  - **Bundle and freeze:** a checked enumeration and a final scan; the freeze lock is installed only when
    complete.

  116 exp2 tests; 438 total.
- **vm-c preflight (`e2b_20261122T155218Z`) stopped at the world check, before any route traffic — as designed.**
  GitLab 19.6.1 keeps one granular scope per project, so the flattened permission list repeats each project
  permission. The new accepted-set check compared that list with a set. It now compares sets; the per-project
  grants remain the exact comparison and matched. Checked against the real inventory (token record 230). Also:
  Python 3.10 on vm-c rejected 1-digit time fractions (`main_off._ts` now normalises them). The E2a preflight of
  the same session passed with every new rule (stamps, intended change, contemporaneous manifests, benign cases
  identical to backend 1).
- **vm-c preflight `e2b_20261123T015257Z` stopped at the restore cycles, before any route traffic.** GitLab had been
  started seconds earlier (health "starting"), and an off-route REST read timed out. Every E2b command now waits
  until the gitlab container is healthy and its web server answers HTTP (at most 15 min, `wait_gitlab`). No rule
  changed.
- **Final preflights PASS (commit `c9bad65`, inputs digest `10a3b0c3…`).**
  - E2b `e2b_20261123T041108Z`: all five routes certified and counted. Identity was joined per call by the
    User-Agent marker on every route.
  - E2a `e2a_20261123T045350Z`: three configurations; 27 benign cases each, identical to backend 1; one changed
    factor, written with each attempt.
  - Before these PASSes, a VM reboot had left the Docker bridges without host routes, and rebuilding the GitLab
    container without `secrets/tokens.env` failed at reconfigure. The run guide now has a "rebuild after reboot"
    section; no code changed.
- **Freeze blocked: the measurement-input digest depended on the locale (`prereg/hash_manifest.sh`).** The lock
  generated on vm-c at `87161c3` had the same 163 files and the same per-file hashes as one generated elsewhere,
  in a different order: `find | sort` followed the locale's collation (en_US.UTF-8 ignores case and punctuation;
  C does not). The digest hashes the lines in that order, so the vm-c digest `10a3b0c3…` became `59e9125e…` under C,
  and `analyze` (which recomputes the digest) would mark every certificate and run invalid on an analysis machine
  with another locale (independent re-analysis, artifact evaluation). The script now sets `LC_ALL=C`; the same files
  give the same digest under every locale. `--check` was already order-independent. Test:
  `test_measurement_input_digest_does_not_depend_on_the_locale`. The digest value changes, so both preflights must
  be re-run before the freeze (no measured run had started). 119 exp2 tests; 441 total.
- **Preflights re-run at `fa4b7fc` (inputs digest `9fa36703…`), both PASS; freeze v6 committed.**
  - E2b `e2b_20261123T051645Z`: world PASS; all five routes certified and counted; every case outcome, runtime
    fingerprint, inventory (`7df6a16d…`) and credential identifier (`9841f6cc`) identical to `e2b_20261123T041108Z`.
  - E2a `e2a_20261123T053018Z`: three configurations, Gitea 28.4.0; benign cases identical to backend 1; one changed
    factor.
  - Both certificates verified off vm-c by `analyze.certificate` under the C and en_US.UTF-8 locales.
  - `prereg/FREEZE.lock` (163 files) generated at `fa4b7fc`; its entry lines hash to the certified digest. Against the
    `87161c3` lock only `prereg/hash_manifest.sh` and `harness/tests/test_exp2.py` changed. `prereg/FREEZE.md` has no
    v6 section on purpose: it is a hashed input, and the v6 registration text is `ideation/EXP2_PLAN.md` (hashed).
