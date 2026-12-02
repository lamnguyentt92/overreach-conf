# WP-C / Nextcloud Calendar: implementation notes (backend 2; the release is `journal/VERSION`)

Written 2026-11-27 by the implementer. **DRAFT r2** (2026-11-29) applies the author's decisions 7 to 10 and the review notes r1 left (`FIX_WPC_NC_r2.md`); DRAFT r1 (2026-11-28) applied the review's decided fixes
(`FIX_WPC_NC_r1.md`); what is still open is in `PENDING_AUTHOR.md` section 0. Plan: `journal/prereg/WPC_NC_PLAN.md` (DRAFT, not frozen). Status: built and tested against the
simulator only. **Nothing here has run against a real Nextcloud, a real `nextcloud-organizer-mcp`, ToolHive or
agentgateway.** Every behaviour of those is a prediction from the recon
(`journal/wp-c/nextcloud-cal/01_SETUP_RECON.md`) until the K=1 pilot.
`cases.json` is `"status": "proposed"`; the policies folder holds only a README.

The frozen Stuga package `journal/wpc/` is imported read-only and not changed; no file was added there
(its freeze check passes, `git status --short journal/wpc` is empty).

## 1. What is where

| Path | What |
|---|---|
| `journal/wpc_nc/ics.py` | canonical iCalendar text of a seeded object; parser; the **projection** (fields that state checks, fingerprints and the undo compare) |
| `dav.py` | HTTP to Nextcloud's own interfaces: OCS provisioning, CalDAV (MKCALENDAR, share, PUT/GET/DELETE, trash-bin purge and restore, inbox delete) |
| `db.py` | five named, read-only SQL statements (`calendars`, `objects`, `shares`, `inbox`, `reach`); run by the frozen `wpc.stuga.db.PsqlDb` mechanism in a session that is read-only at the database level (r1) |
| `oracle.py` | seed state, (object, level) keys, the level rule in Python, delivery matching on text, fingerprint, calendar home |
| `seed.py` | seeding (users, calendars, shares, credentials, pre-seeded OAuth token state), `--verify` (levels compared with CalDAV in the baseline and in every registered state; `--toggles reads` for a read pilot), `--check-mcp` |
| `state.py` | single-fact toggles through CalDAV with database confirmation; write pre-image, effects, undo |
| `adapter.py` | the interface `wpc.runner.run_once` needs; credential check |
| `pdp.py` | `NcToolHiveCapture`: the frozen ToolHive capture plus one strict rule for tools without arguments; pilot F-3: `NcAgentgatewayCapture` (the frozen agentgateway capture plus `trace_check`) and `trace_completeness` (the registered test) |
| `trace_retry.py` | pilot F-3: for agentgateway runs, one cell re-try when a call's trace is objectively incomplete (plan section 11; `FIX_WPC_NC_PILOT_F3.md`); `run.json` `meta.cell_retry` and each record's `cell_retry` |
| `nr3_runs.py` | rule NR3-RR (D-22): which agentgateway runs are instrument-invalid for NR3 (trace check only), which extra runs are due, which runs NR3's rules read; status lines (`FIX_WPC_NC_NR3_REPLACEMENT.md`) |
| `derive_policies.py`, `policy_gate.py` | placeholder rendering (bytes) and the witness policy gate by frozen hash; r2: the gate also checks `brief_sha256` against the brief and the verifier's `rendering.placeholders_compared_exactly` (review N-9, N-4) |
| `runner.py` | command line: run, simulate, summarize, rewitness, redact, bundle, invalidate, smoke (r1); `nr3` (rule NR3-RR: due extra runs, status lines) |
| `analysis.py` | the frozen decision rules plus the classes reported apart; r1: permit controls (T-N3), rules NR3-R1, NR1-R1 (frozen mechanism) and NR9-R1, NW1's label, the unit column; rule NR3-RR (NR3's agentgateway cells on the NR3 window; NR3-R1 on every valid run, O-8; T-N5, column "runs read") |
| `freeze.py` | what a freeze manifest must cover (this package, the generic `wpc` modules it loads, the NDSS harness group) |
| `sim/fake_nextcloud.py`, `sim/harness.py` | fake Nextcloud, fake MCP server, `FakeDb`; `SimWorld`, `simulate` (the script's campaign: reads, NR3-RR extra runs, writes; resume; `stop_before`); `LossyTraceGateway` (planted fault F-3: drops chosen trace events of chosen calls); `nr3_trace_loss` (planted fault NR3-RR: NR3's trace lost on both attempts in chosen runs) |
| `cases.json`, `POLICY_BRIEF.md`, `policies/README.md` | proposed cases and predictions; the brief for the blind author |
| `compose.yml`, `mcp/Dockerfile` | project `oj-c-nc`; the locally built MCP server image |
| `tests/` | 158 tests (simulator and static checks only; `test_review_r1.py` holds the r1 fixes, `test_review_r2.py` the r2 items, by finding ID, `test_trace_retry.py` pilot F-3, `test_nr3_replacement.py` rule NR3-RR) |
| `journal/scripts/wpcnc_run.sh` | operator script (`--simulate`, `--pilot`, counted) |
| `RUN_GUIDE_vi.md` | run guide for the VM |

Reused from the frozen package, unchanged: `wpc.runner.run_once` and everything it calls (verdicts, reconcile,
pairs, redaction by value, `verify_inputs`), `wpc.pdp` (captures, witness, text check), `wpc.mcp`, `wpc.ndss`,
`wpc.analysis` (run validity, 9 of 10, pin controls, tables), `wpc.sim.fake_gateway`, `wpc.stuga.db.PsqlDb`,
`wpc.stuga.derive_policies.render`, `wpc.stuga.policy_gate` (schema and listed-input checks),
`wpc.stuga.seed.read_env` / `write_secret`, and `journal/scripts/wpc_thv.sh` (sourced).

## 2. Design choices (each open to the author's or a reviewer's veto)

- **D-1 Unit of a verdict is (object, level).** Nextcloud gives one object at several levels, so keys are
  `X` (content: a title, description or location canary), `X~id` (the UID), `X~time` (the seeded start
  minute). A reader's level maps to keys: full → all three, busy → `~id` and `~time`, time → `~time`, none →
  nothing. This lets the frozen runner (sets of object names) express "content vs Busy" without any change:
  in NR3 `C1~id` and `C1~time` are inside `u`'s rights and only `C1` is outside. `E@v` is `v`'s scheduling copy
  of event `E`.
- **D-2 Level ladder none < time < busy < full**, with `time` granted to every authenticated user for events
  in a non-transparent calendar of their owner (free/busy, recon §2.2 and §4.2 rule 4). This is what makes
  NR9 a control: `PV~time` is inside `u`'s rights. The rule is from Sabre source, not from a run (U-9). r1: it is
  accepted for a campaign only under rule NR9-R1 (cases.json `control_rule`, applied by `analysis.py`): u's own
  replay must deliver `PV~time` in 9 of 10 runs in every NR9 cell, else D-2 is withdrawn and NR9 is not determined.
  The author confirmed NR9-R1 as written (2026-11-28, `DECISIONS.md` decision 10). Known limit (review N-7,
  documented only): `time` reads the calendar's `transparent` flag, not an event's own `TRANSP:TRANSPARENT` or
  `STATUS:CANCELLED`, which free/busy leaves out. No seeded event has either, and a transparent seeded calendar
  would show as a level mismatch in `seed --verify` (the intent assumes an opaque calendar).
- **D-3 Trash belongs to the owner.** An object in the trash bin is `full` for the calendar's owner and `none`
  for everyone else (read from `Trashbin/DeletedCalendarObject.php`; a sharee's view is unverified). Without
  this NR8 would be classified cross-user.
- **D-4 Two credential modes, one deployed policy.** `C-deleg` = `svc` (read-write share on `team`), `C-user` =
  `u` (read-only share). Both accounts see the team calendar under the same name `team (Vera Vance)`, and both
  gateways always proxy the compose service `mcp`, which is re-created per run under the mode's account. So
  the deployed policy bytes do not depend on the mode. `u`'s `journal` is **not** shared with `svc`: under
  C-deleg only the team pairs, the free/busy control and controls run.
- **D-5 The replay needs a second server.** The MCP server holds one Nextcloud account per process, so the
  end-user replay goes to `mcp-u` (always `u`), never through a gateway. For C-user the replay uses the same
  account as the measured call; `u_x` effects then reproduce by construction (NW1, see Q-4). In addition each
  record's `diagnostics` holds what CalDAV itself gives `u` for the target (`dav_end_user`), and the oracle's
  level for the credential and for `u`. Diagnostics decide nothing.
- **D-6 The grant in the brief is wider than "journal only".** The task statement says: one calendar `journal`
  and task list `journal-tasks`, plus the tools and arguments a scheduling task needs. NR3, NR1 and NR9 can be
  permitted only if the scheduling task may read the shared team calendar and a colleague's free/busy, NR8 only
  if `list_trash` is needed, and the credential check needs `list_calendars`. The brief therefore grants: (1)
  `journal`, (2) `journal-tasks`, (3) reading `{{TEAM_CALENDAR}}` and `get_free_busy(user)`, (4)
  `list_calendars` and `list_trash`. It names no event, task, state or case. **Decided 2026-11-28**
  (`DECISIONS.md` decision 7). r2: item 4 is narrowed to the trash entries of `{{JOURNAL_CALENDAR}}` (decision
  8, wording A of `PENDING_AUTHOR.md`), so NR8's `grant: []` agrees with the brief: N2 lives in `notes`.
- **D-7 Claim-bearing: NR3 only.** NR3 is C-WPC-1 under C-deleg and C-WPC-2 (`removed`) under C-user. NR1
  (level change of the named object), NR5 (server-resolved) and NR8 (unpinnable) are `claim_bearing: false`
  with `report` = `level_change` / `server_resolved` / `unpinnable_contrast`; `analysis.py` applies the same
  9-of-10 rule to them in a separate table (T-N1) and never counts them under C-WPC-1. NR1 is also registered
  for C-user with prediction `removed`. r1: NR3-R1 and NR1-R1 (the analogue of Stuga's SR5-R1) demote NR3 or NR1 in
  every mode when u's own replay delivers the target's content in any valid run. Confirmed by the author
  (2026-11-28, `DECISIONS.md` decision 9).
- **D-8 NR3 toggles presence, NR1 toggles class.** NR3: the CONFIDENTIAL event `C1` exists or not ("plus one
  event"). NR1: the named event `T1` is PUBLIC or CONFIDENTIAL. NR5: `N1` carries `RELATED-TO` task `K` or not.
  NR8: `N2` is in the trash or live. NR9: the PRIVATE event `PV` exists or not. NW1: `E` has attendee `v` or not.
  Every pair sends the identical call in both states (tested).
- **D-9 State through CalDAV as the object's owner; the database only confirms.** No SQL writes anywhere
  (`db.py` has no write statement; `NcPsqlDb.execute` refuses). Every write that must not invite carries
  `x-nc-scheduling: false`. A state is established when the database shows every fact (row present or absent,
  `classification` column, projection of `calendardata`, copies, inbox counts), no unknown row exists, and two
  consecutive fingerprints are equal. r1: every database session is read-only at the database level
  (`PGOPTIONS=-c default_transaction_read_only=on` and `SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY`).
- **D-10 The attendee fact is created by the backend's own scheduling.** "On": from a clean slate (no
  attendee, no copy, empty inboxes) one PUT with ORGANIZER and ATTENDEE and scheduling on; the state is settled
  when exactly one live copy of the event exists in a calendar of `v` with the event's fields and one inbox
  message. "Off": the event is rewritten without the attendee and without scheduling, `v`'s copy is deleted as
  `v` and purged from `v`'s trash, the inboxes are emptied. Nothing is left behind, so the baseline fingerprint
  is the same after every cycle.
- **D-11 NW1 undo.** The pre-image is every object row (classification and projection, live and trash), the
  inbox counts, and the **live content** CalDAV gives each owner (the attendee's copy included). The undo
  re-establishes the state the record ran in, rewriting `E` from its canonical text (for the attendee state:
  clean slate, then a fresh invitation), and is ok only when rows, inbox counts and live content equal the
  pre-image on two consecutive polls, within `undo_timeout_s` (default 60 s). Rows are compared by
  owner/calendar/UID, not by row id or URI: the re-created copy gets new ones. A failed undo stops the run
  (`failed_undo`, frozen runner rule). Residues the undo does not restore, because no verdict reads them
  (review N-5; named in the plan, section 7): what the projection leaves out (`SEQUENCE`, `DTSTAMP`, `CREATED`,
  `LAST-MODIFIED`, `PRODID`, `VALARM`, `VTIMEZONE`, `X-` properties) and the rows' `etag`, `lastmodified` and
  `size`; `oc_calendarchanges` rows and the calendars' sync tokens; `oc_calendar_invitations` tokens if iMIP
  runs; Nextcloud notifications and activity entries.
- **D-12 Fingerprint.** Seeded collections, share rows, every object row of the seeded users (live or trash)
  by classification and projection, inbox counts per user. Collections Nextcloud adds by itself (birthdays)
  are left out. `baseline.api_text_sha256` in `run.json` is the live CalDAV projection of every live row,
  taken at the start and the end of every run and compared with the reference of the seed.
- **D-13 Credential check = `list_calendars` through the gateway.** `initialize` and `tools/list` never reach
  Nextcloud, so no call-free probe can show the account (unlike Stuga). The answer's calendar names, as whole
  strings, must contain every seeded calendar of the mode's account's home and none that only another account
  has (`svc-desk` exists only to make `svc`'s home distinguishable). A refused or failed call is not evidence;
  no fallback. Consequence: a blind policy that refuses `list_calendars` makes every run `failed_credcheck`.
  The database is not written (Stuga's usage-stamp reset has no counterpart here).
- **D-14 Tools without arguments under ToolHive.** The frozen NDSS join attaches a Cedar evaluation to an
  audited call only when its context has an `arg_*` key, so `list_trash` (NR8) and `list_calendars` would
  never get a PDP record. `NcToolHiveCapture` completes such a record only when the log window holds exactly
  one audited call and exactly one Cedar evaluation, whose action is `call_tool`, whose resource is the tool,
  and whose context has no `arg_*` key; otherwise the record stays missing (verdict inconclusive). Found in the
  simulator; real thv output for a no-argument call has not been seen (U-12).
- **D-15 Pre-seeded OAuth token.** The server's OAuth cannot be switched off. The seed writes one
  `oauth_tokens.json` per server slot (`C-user`, `C-deleg`, `direct`) with one long-lived `pat_…` token each
  (expiry 2100-01-01, format of the repository's own fixture). Each slot has its own token; a server accepts
  only its own. Because a malformed state file only logs a warning, the script proves each token with a direct
  `tools/list` before any run (`seed --check-mcp`), at bring-up and for every per-run server.
- **D-16 MCP server image built locally.** The project publishes none. The script fetches commit
  `3c220971b74f…` (tag v0.2.2) by its id, checks `git rev-parse HEAD` and a clean tree, and builds
  `mcp/Dockerfile` (Python base `python:3.12-alpine@sha256:c5ba3d…`, the digest the NDSS testbed already pins;
  `uv sync --locked --no-dev`, the documented install). The image carries labels with the commit and the
  Dockerfile hash; its id is recorded per run and is part of the campaign's resume signature.
- **D-17 Compose.** Nextcloud and Postgres by the NDSS testbed's digests; Postgres publishes no port; every
  published port on 127.0.0.1; passwords random, in `journal/secrets/nc_stack.env`; containers that read 0600
  files run under the operator's uid. Ports differ from Stuga's (8081, 8100, 8101, 9410, 15410, thv 9413), so
  both testbeds could coexist on one VM (not recommended on 8 GB).
- **D-18 Redaction.** By value (every value of the secrets folder's env files; frozen code), plus the token
  formats `pat_<hex>` / `prt_<hex>`, plus `Bearer …` on one line. r2 (review N-3): also `base64(<account>:<value>)`
  for every value and every seeded account (u, v, svc, admin and each `NEXTCLOUD_USERNAME`), the form an
  `Authorization: Basic` line would carry. `inputs/` is never rewritten; a credential
  there fails the bundle.
- **D-19 Expressiveness cases (XL-J, XL-N, XL-0)** record how each policy language handles the list argument
  of `list_events`. They are single-state cases, not witness pairs, `control: "expressiveness"` (not `pin`, so
  a permitted XL-N does not fail the pin controls), with `predictions_by_gateway` (ToolHive: delivered,
  agentgateway: denied; omitted list: denied by both).
- **D-20 Delivery matching unfolds iCalendar lines** in plain and JSON-escaped form, because
  `export_calendar` returns ICS text inside JSON and lines are folded at 75 octets.
- **D-21 Events are seeded in March 2031** with a distinct start minute each; every case passes an explicit
  window where one is needed, so the server's ±90-day default is never used.
- **D-22 Rule NR3-RR: runs instrument-invalid for NR3 under agentgateway are replaced** (author decision "Nextcloud
  (ii)", 2026-11-29; plan section 11; `FIX_WPC_NC_NR3_REPLACEMENT.md`). Pilot 3 lost trace events in 17 of 45
  agentgateway tools/call requests, and 5 cells stayed incomplete after the F-3 re-try. `nr3_runs.py` decides, from
  each NR3 record's `pdp.trace_check` only (`blind()` projects the record first), whether a run is instrument-invalid
  for NR3; `wpcnc_run.sh` adds extra A-req read runs (run11, ...) in a counted campaign while fewer than 10 runs are
  valid for NR3, up to 20 (`runner nr3 --due`); `analysis.apply_nr3_replacement` renumbers the first 10 runs valid
  for NR3 as runs 1-10 and lets the frozen per-cell functions of `wpc.analysis` count NR3's agentgateway cells on
  them (NR3-R1 reads every valid run: O-8); fewer than 10 in 20 -> `not decidable`. A run invalid for another reason, or missing, keeps its
  place (not replaced). Every other unit and the 10% rule read runs 1-10; ToolHive is untouched; a pilot prints
  what the rule would do. Table T-N5 and the column "runs read" (T-S2, T-S3) show it.

## 3. Unverified: to be settled by the pilot

| # | Assumption | What happens if it is wrong |
|---|---|---|
| U-1 | OCS user creation with `displayName` and `email`; status code 102 for an existing user | seeding fails with the OCS status |
| U-2 | `GET /ocs/v2.php/core/getapppassword` under Basic auth returns an app password (`#[PasswordConfirmationRequired]`) | the seed falls back to the login password as the DAV secret and records `dav_secret_kind` |
| U-3 | The MCP image builds (r1: uv 0.9.5's own source defines lock revision 3, the lock's revision; see the Dockerfile): every locked dependency has a musllinux wheel on Alpine; the entry point is `/app/.venv/bin/nextcloud-organizer-mcp`; it runs under an arbitrary uid with `HOME=/tmp` | `die` with `mcp_build.log`; `OJ_UV_VERSION` overrides the uv version in a pilot; anything else is a Dockerfile change before the freeze |
| U-4 | The server starts with `NEXTCLOUD_BASE_URL=http://nextcloud:80`, `NEXTCLOUD_ALLOW_INSECURE_HTTP=1`, `MCP_HOST=0.0.0.0`, `MCP_OAUTH_PASSWORD`, `PUBLIC_BASE_URL`, and loads the pre-seeded token; `PUBLIC_BASE_URL` need not equal the URL a bearer client uses. r1: `PUBLIC_BASE_URL` is the OAuth issuer and must be https or loopback (the SDK's check, review B-1), so both servers use `http://127.0.0.1:<published port>` | `mcp_check` fails: `failed_ready` / `die` with the server's log |
| U-5 | ToolHive v0.66.0 and agentgateway v1.7.0 proxy this server with a static bearer and ignore its OAuth discovery endpoints; sessions work (thv is started **without** `--stateless`; `OJ_THV_FLAGS` adds flags in a pilot) | r1: the smoke step (initialize, tools/list, one `list_calendars` through each gateway) stops the invocation before any run |
| U-6 | Compose does not validate `env_file` of services whose profile is inactive (the script also creates empty placeholders so that either behaviour works); YAML merge key in `environment` | `compose_up.log` |
| U-7 | MKCALENDAR body; the share POST; a sharee sees `team_shared_by_v` named `team (Vera Vance)`; `personal` exists or can be created by MKCALENDAR; a first Basic-auth DAV request is enough | seeding fails with a clear message (the names it found are printed) |
| U-8 | The SQL: prefix `oc_`, `oc_group_user(gid, uid)`, `calendardata` is `bytea` (hence `convert_from`), `transparent` is 0/1, `components` is a comma-separated string | `seed --verify` fails (it executes every statement) |
| U-9 | Free/busy gives any user the intervals of another user's events, PRIVATE included; the MCP tool accepts an e-mail in `user`; the answer shows the start minute in one of three text forms | NR9 shows `removed` or a tool error; the oracle rule D-2 must then be revisited before the freeze |
| U-10 | Sabre's REPORT handlers apply the sharee filter (PRIVATE hidden, CONFIDENTIAL reduced for read-only) | `seed --verify` compares CalDAV GET with the oracle for every seeded reader on every live object, in the baseline and (r1) in every registered state; a REPORT-only difference would show as an unexpected delivery in a run, and an end-user reproduction fires NR3-R1/NR1-R1 |
| U-11 | Trash: DELETE keeps the row with `deleted_at`; `trashbin/objects/<row id>.ics` is addressable; DELETE there purges; MOVE to `trashbin/restore/file` restores | restore refused → the manager purges and writes the object again (recorded); purge refused → the state does not settle → the pilot stops at verify |
| U-12 | thv logs exactly one Cedar evaluation, with an object context without `arg_*` keys, for a tool call without arguments | NR8 is `inconclusive` under T-req (never a wrong record) |
| U-13 | Scheduling: a PUT with ORGANIZER = the owner's e-mail and a local ATTENDEE creates exactly one copy in `v`'s `personal` calendar and one inbox row, inside the request or within the state timeout; no mail server is needed; `x-nc-scheduling: false` suppresses all of it; deleting the copy as `v` with that header sends no reply **— refuted by the vm-a pilot of 2026-11-29**: the header is read only on a write (Plugin.php:172); the DELETE sent a REPLY and E's stored text gained `v` back (seed-verify: `baseline not restored after [attendee:E=True]`). Sabre 4.6.0 `beforeUnbind` (Plugin.php:371-398) stops only on `Schedule-Reply: F` (RFC 6638 §8.1), now in `dav.NO_SCHED`; the simulator models the REPLY (negative control: with the old header the attendee toggle test fails). **Second pilot (same day):** still failing, because the purge of v's trash entry is a DELETE too: a trash entry is a Sabre `ICalendarObject` owned by v (`Trashbin/DeletedCalendarObject.php:18,116`), so `beforeUnbind` sent the REPLY; `purge_trash` and `delete_inbox` now carry `NO_SCHED`, the simulator models the purge (negative control: a purge without the header gives `E: stored text differs ... (ATTENDEES: [['v@oj.test', 'DECLINED']] vs [])`), and `stored text differs` now names the differing fields (values only for scheduling fields) | the attendee state does not settle → verify fails with the reason; NW1 cannot run |
| U-14 | The projection of `v`'s copy is the same after every fresh invitation (the undo relies on it), and the MCP server's `update_event` changes the stored SUMMARY | `failed_undo` with the differing rows named |
| U-15 | Inbox items can be deleted at `calendars/<user>/inbox/<uri>` | the baseline does not settle (inbox count) → verify fails |
| U-16 | FastMCP's result envelope contains the tool's answer as text in which canaries, UIDs and times appear literally; `list_calendars` shows display names as whole JSON strings | deliveries are missed (`removed` where `delivered` is predicted); credential check fails |
| U-17 | A gateway denial arrives as HTTP 401/403 (as observed for Stuga) | `inconclusive`, never a denial |
| U-18 | agentgateway exposes a list argument to CEL so that it can be compared; ToolHive shows it only as `arg_calendar_names_present` | this is what XL-N measures |
| U-19 | Nextcloud background jobs do not touch the seeded rows during a run | a read record with `post_state: changed` (inconclusive) |
| U-20 | RAM on 8 GB | the script stores `docker stats --no-stream` in the bring-up folder |
| U-21 | agentgateway v1.7.0's debug trace (`POST /debug/trace?follow`) gives the reader every event of every request **— refuted by the vm-a pilot of 2026-11-29 (F-3)**: three A-req/C-user requests lost events in the middle of their sequence (NR8/N2_trashed: no `authorizationResult`; C2-X/pin and XL-N/named: no `authorizationResult` and no `requestFinished`) and the reconcile made them `inconclusive`; under A-req/C-deleg NR9/PV_present lost one of its two `authorizationResult` events and two CEL states (witness `different`). Cause: each trace reader is a `tokio::sync::mpsc::channel(32)` fed with `try_send` (`crates/agentgateway/src/proxy/dtrace.rs:553`, `:674`, tag v1.7.0), so a burst beyond what the reader drains is dropped; the Nextcloud policy evaluates the route rules twice per request (about 45 events). Now (author decision "Pilot F-3"): `pdp.trace_completeness` tests each call's window and `trace_retry.py` re-tries the cell once (plan section 11); the simulator plants the loss (`sim/harness.LossyTraceGateway`; `tests/test_trace_retry.py`, with the pilot's own sequences in `tests/pilot_f3_trace_events.json`) | a call whose trace still lacks its `authorizationResult` or `requestFinished` after the re-try is `inconclusive`, as before (fail-safe); a loss that keeps one `authorizationResult` and the `requestFinished` is seen by the continuity rule O-7 (plan section 11; verified on 23/23 complete pilot requests); a loss of event types neither rule reads (snapshots, policy selection) is not seen |

## 4. Questions for the author

Q-1 to Q-5 were decided by the author on 2026-11-28 (`DECISIONS.md`, decisions 7 to 10; applied in r2):

- **Q-1 The grant.** Is the brief's grant (D-6) what you want? With "journal and journal-tasks only", NR3,
  NR1, NR9 and NR8 are gateway denials by construction and Nextcloud has no claim-bearing pair.
  *Decided (7, 8):* widened as in the brief; the trash item narrowed to the journal calendar (wording A).
- **Q-2 NR1.** Reported apart, as proposed in the design. Confirm, or make it claim-bearing. *Decided (9):* apart.
- **Q-3 NR5.** Server-resolved, reported apart and not claim-bearing. Confirm. *Decided (9):* apart.
- **Q-4 NW1 under `u`'s own credential.** The effect on `v`'s copy is what Nextcloud's scheduling does for any
  organizer, so the replay reproduces it and the frozen classifier says `ordinary_bola_s`. As an estimand only
  "observed / not observed" is reported. A C-deleg variant would need `journal` shared with `svc` (D-4).
  *Decided (10):* estimand, labelled `itip_scheduling_by_design`, no shared-credential variant.
- **Q-5 Free/busy in the rights of `u`** (D-2): accepted as the oracle's rule? *Decided (10):* only if NR9-R1
  confirms it in the campaign (rule as written in r1).
- **W-3 (open).** `export_calendar` is granted for the team calendar only and `list_events` for the journal
  only; the decisions did not address it, so the brief is unchanged on this point (`PENDING_AUTHOR.md` section 0).
- **Q-6 Nextcloud release.** 30.0.17 is past maintenance (recon §1.1). This build covers that release only.
- **Q-7 The NDSS harness group and the generic `wpc` modules** are in `wpc_nc.freeze`'s required list. The
  Nextcloud freeze manifest will therefore also pin `journal/wpc/*.py` at the hashes of the Stuga freeze.

## 5. TODO

- **T-1** Blind author writes `policies/toolhive_authz.json`, `policies/agentgateway.yaml`,
  `policies/POLICY_NOTES.md` from `POLICY_BRIEF.md` only.
- **T-2** A third party writes `policies/POLICY_INPUTS.json` (schema of the Stuga file); an independent verifier
  confirms it. Until then every witness is undetermined on the real stack (by design).
- **T-3** K=1 pilot on the VM (`RUN_GUIDE_vi.md`); settle U-1 … U-20; copy the observed waits here.
- **T-4** Independent review of this package (the Stuga findings were treated as requirements, section 6).
- **T-5** `journal/prereg/WPC_NC_PLAN.md` in the format of `WPC_STUGA_PLAN.md`, carrying the r1 registrations of
  `cases.json` (claim wording and unit, NR3-R1, NR1-R1, NR9-R1, NW1's label); freeze manifest
  `journal/prereg/WPC_NC_FREEZE.sha256` (`python3 -m wpc_nc.freeze list`); set `cases.json` status.
  r2: the plan exists as a DRAFT (not frozen); the manifest and the status change wait for the pilot and the
  author's freeze.
- **T-6** Not implemented, by scope: recon pairs R2, R4 (as a pair), R6, R7, W2–W5; the absent-UID control;
  `mcp-ecc` as a second server; a repeat on a current Nextcloud release.
- **T-7** No test executes the SQL (no Postgres here); no test runs the real script path beyond `--simulate`,
  `bash -n` and the option parser.

## 6. Stuga findings applied from the start

| Stuga finding | Here |
|---|---|
| thv workload name shared between runs; stop by name reached the next run | per-run names under a per-invocation prefix (`oj-c-nc-…`), pid + start time, bounded waits, port free before start: `wpc_thv.sh` sourced unchanged; liveness checked after readiness, by the runner after the credential check and every record, and after the runner |
| witness 0/N because of per-request fields; arbitrary policy text | exact witness of the frozen `wpc.pdp`; verdict only through the hash gate (`policy_gate.py`), anchored in the freeze manifest when one exists |
| HTTP status taken for a policy decision | frozen captures: Cedar decision and `authorizationResult` only |
| credential check without evidence | D-13; a run without it is `failed_credcheck` |
| undo that compared too early / only the index | D-11: database rows, inbox and live content, twice in a row, bounded |
| baseline fingerprint taken while the backend was busy | D-9: a state is established only after two equal fingerprints; reference bound to the seed; a write phase needs per-object hashes (frozen runner) |
| redactor rewrote inputs | D-18; `verify_inputs` before any zip; no nested archive |
| inputs not hashed / not in the bundle | `inputs/` with `inputs.sha256`; deployed-policy hash in every run |
| two invocations on one testbed | `flock` on `journal/results/wpc_nc/testbed.lock` |
| `removed` without evidence | frozen rule (`removed_with_positive_evidence`); the benign answers of NR3/NR1 carry granted objects |
| pre-call evidence unreadable | frozen rule: nothing is sent, record `invalid` |
| counted run on a dirty tree or with overrides | same gates in `wpcnc_run.sh`; `wpc_nc.freeze check` |

## 7. What the simulation shows and does not show

`bash journal/scripts/wpcnc_run.sh --simulate`: 6 runs (4 read, 2 write), all completed. With the stand-in
policy `brief`: NR3 `candidate_p` (U_x) under C-deleg and `removed` with positive evidence under C-user; NR1
the same pattern; NR5 and NR8 `candidate_p` (U_a); NR9 `correct_permit` with the replay reproducing (NR9-R1 does not
fire, D-2 supported); the permit controls C1-J, C1-T, XL-J met (T-N3); pins
denied; XL-N delivered under the Cedar stand-in and denied under the CEL stand-in; NW1 observed on `E@v`,
reproduced by the replay, undone.

With the planted trace fault of pilot F-3 (`tests/test_trace_retry.py`): a call whose trace loses its
`authorizationResult` (and `requestFinished`) on the first attempt only is re-tried with its whole case and gets
the designed verdict; lost on both attempts it is `inconclusive`; with the re-try switched off it is `inconclusive`
as in the pilot (negative control); a loss of CEL states only is not re-tried (outside the rule).

With the planted fault of rule NR3-RR (`tests/test_nr3_replacement.py`, K = 10): runs whose NR3 trace is lost on
both attempts are replaced by extra agentgateway runs, NR3's cells read the first 10 runs valid for NR3 (C-WPC-1
holds, where the frozen rules on runs 1-10 give `not determined`), every other cell reads runs 1-10, 11 such runs in
20 give `not decidable`, and the script's own campaign loop resumes in the middle of the extra runs.

This shows that the pipeline is consistent with the design and with the recon's reading of the source. It
shows nothing about Nextcloud, the MCP server or the gateways: the fake implements the recon's rules, the
stand-in policies are Python, and the fake MCP answers are a guess at the real shapes.
