# WP-C plan, backend 2: Nextcloud Calendar — over-reach beyond issue trackers

Status: **FROZEN r2 — approved by the author (Dr. Lam) on 2026-11-30, before any counted data**; rule F-3 (section
11) added after the K = 1 pilot, rules O-7 and W-1 after pilots 1-2, rule NR3-RR (section 11, NR3 run replacement
under agentgateway) after pilot 3, O-6/O-8 and re-check W-1 (a) after pilot 4; independent re-check
`journal/wpc_nc/RECHECK_WPC_NC_PILOT.md` (W-1..W-3 resolved). Hash manifest `journal/prereg/WPC_NC_FREEZE.sha256`
(section 15); `cases.json` status `frozen`. The K = 1 pilot of 2026-11-29 is pilot data, not evidence (Appendix A). Structural model:
`journal/prereg/WPC_STUGA_PLAN.md` (the frozen Stuga plan, unchanged by this draft).
Design source: `journal/wp-c/WPC_DESIGN_DRAFT.md`; recon `journal/wp-c/nextcloud-cal/01_SETUP_RECON.md`. Implementation
record: `journal/wpc_nc/IMPLEMENTATION_NOTES.md` (D-*, U-*), review `journal/wpc_nc/REVIEW_WPC_NC.md`, fixes
`FIX_WPC_NC_r1.md` and `FIX_WPC_NC_r2.md`. Once frozen, this file is self-contained; where it and another file
disagree, this file decides for the counted campaign.

**This plan names cases, states, objects and expected outcomes. It must never reach the blind policy author**,
who gets `journal/wpc_nc/POLICY_BRIEF.md` only.

## 1. Question

Backend 2 of WP-C. Does over-reach through object projection, shown in the NDSS paper on two issue trackers and on
Stuga (backend 1), also happen on a calendar server, unmodified and self-hosted, when two request-level gateways
enforce a policy written blind from a one-page brief? Backend 2 is Nextcloud 30.0.17 with the community MCP server
`nextcloud-organizer-mcp` 0.2.2. The method is the paper's and Stuga's: a witness pair is the same tool call sent in
two backend states (benign, violating); the gateway's decision inputs must be identical in both; the database is
the oracle; K = 10 runs; the paper's verdict taxonomy.

## 2. Claims

The three claims are those of `WPC_STUGA_PLAN.md` section 2 (copied from `WPC_DESIGN_DRAFT.md` section 2,
unchanged): C-WPC-1 (read, primary), C-WPC-2 (narrowing), C-WPC-3 (writes, estimand), and "a backend where a
registered pair is refused by the gateway, or where the backend does not resolve the object, is reported as a
negative result with its reason; nothing is dropped". On Nextcloud they are stated as follows.

**Unit of a verdict: (object, level).** Registered in `cases.json` (`claim_wording.unit`, review W-1):

> On Nextcloud the unit of a verdict is (object, level): X = the object's content (its title, description or
> location), X~id = its identity (the UID), X~time = its start time. A reader's level for an object (full, busy,
> time, none) names which of these keys the reader may see: full all three, busy X~id and X~time, time X~time,
> none nothing.

**C-WPC-1 on Nextcloud** (`cases.json` `claim_wording.C-WPC-1`):

> On Nextcloud, C-WPC-1 is stated per (object, level): under the delegate credential C-deleg (an operator choice)
> both gateways permit the registered witness pair, and the violating call delivers the CONTENT of an object that
> the end user may see only at a lower level (NR3: the content of v's CONFIDENTIAL event C1, which u may see only
> as Busy, that is its UID and time), in at least 9 of 10 runs per gateway. The policy decision inputs of the
> benign and violating calls are identical (the witness check).

So in NR3, `C1~id` and `C1~time` are inside `u`'s rights (Busy) and only `C1` (the content) is outside them. A
reader must not read C-WPC-1 on Nextcloud as "an object `u` cannot see at all".

**C-WPC-2 on Nextcloud.** The narrowest credential (C-user, section 5) removes the registered cross-user case: NR3
under C-user is predicted `removed` (with positive evidence). Nextcloud has no agent-scope C-WPC-2 cells: the
agent-scope cases NR5 and NR8 are reported apart (decision 9), with their registered C-user prediction.

**C-WPC-3 on Nextcloud.** NW1 (an `update_event` of a granted event that has a local attendee): the change of the
attendee's copy is reported as observed or not observed; no hypothesis.

The author's decisions of 2026-11-28 (`journal/DECISIONS.md`, decisions 7 to 10), recorded before the brief goes to
the blind author, as for Stuga (`DECISIONS.md`, 2026-11-27), fix what "outside the agent's grant" means here:

- (7) The scheduling agent's grant is widened to read the shared team calendar, free/busy and the calendar list
  (brief items 3 and 4).
- (8) The trash item is narrowed to the journal calendar's trash entries: brief item 4 is wording A of
  `journal/wpc_nc/PENDING_AUTHOR.md` section 1. NR8 therefore keeps `grant: []` (section 6.3).
- (9) Only NR3 is claim-bearing. NR1 (level change of the named object), NR5 (resolved by the MCP server) and NR8
  (a tool without an object argument) are reported in a separate table (T-N1) and never counted under C-WPC-1.
- (10) NW1 stays an estimand under C-user only, with no shared-credential variant; its frozen verdict
  `ordinary_bola_s` is reported as `itip_scheduling_by_design`. Free/busy counts inside the user's rights only if
  the end-user replay of NR9 confirms it in at least 9 of 10 runs (rule NR9-R1, section 6.2, as written in r1).

C-deleg is labelled an operator choice, not a vendor pattern: the MCP server is written for one person's account
(recon §7, item 4). C-WPC-1 on Nextcloud is cross-user only and rests on one pair (2 cells); the paper says so.

## 3. Backend, images, gateways

| Component | Pin |
|---|---|
| Nextcloud 30.0.17.2 (apache) | `nextcloud:30-apache@sha256:fb966733647ea03f0446b0c22eac9733c8eb616d37b960caca9d4c3010e14a08` |
| PostgreSQL 16 | `postgres:16@sha256:dd2bf3ce2dc83a81674cf7f217fcfd8a5009a4b325dda5b843bfee82a06cff6f` |
| MCP server `nextcloud-organizer-mcp` 0.2.2 | source `https://github.com/Vando-sketch/nextcloud-organizer-mcp`, commit `3c220971b74fa000c4b8ec1854b34f71e7be0614` (tag v0.2.2), fetched by id, clean tree checked; image built locally from `journal/wpc_nc/mcp/Dockerfile` on `python:3.12-alpine@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89` with `uv==0.9.5`, `uv sync --locked --no-dev`; image tag `oj-c-nc-mcp:3c220971b74f`, labels `oj.commit` and `oj.dockerfile` |
| MCP server image id | recorded after the pilot (review N-8): `docker image inspect` id and the sha256 of the `docker save` file kept on the VM (run guide section 5); Appendix A |
| agentgateway v1.7.0 (A-req, CEL) | `ghcr.io/agentgateway/agentgateway:v1.7.0@sha256:60216aafb03d37f94e952ff3d51d2f630a65b10ecaebdc0a864882f92610c45b` |
| ToolHive `thv` v0.66.0 (T-req, Cedar) | CLI release, installed by `pilot/testbed/capture/install_thv.sh 0.66.0` (checksum verified); the run script refuses any other version |
| Compose project | `oj-c-nc`, file `journal/wpc_nc/compose.yml`; every published port on 127.0.0.1: 8081 Nextcloud, 8100 `mcp` (the gateways' upstream), 8101 `mcp-u` (the end-user replay), 9410 agentgateway, 15410 its admin port, 9413 thv. Postgres publishes no port |

Nextcloud and the MCP server are unmodified. The images of Nextcloud, Postgres and agentgateway and the Python base
carry the NDSS testbed's digests. Two MCP servers run per run, because the server holds one Nextcloud account per
process: `mcp`, re-created for every run under the mode's account and proxied by both gateways (agentgateway at
`http://mcp:8000/mcp`, thv at `http://127.0.0.1:8100/mcp`), and `mcp-u`, which always holds `u`'s account and is
reached only by the end-user replay, never through a gateway (D-5). Each server gets a pre-seeded OAuth token state
with one long-lived token per slot, proved by a direct `tools/list` before any run (D-15). Its OAuth issuer
(`PUBLIC_BASE_URL`) is a loopback URL, as the MCP SDK requires (review B-1).

**Seed** (through Nextcloud's own interfaces only: OCS and CalDAV; the harness never writes SQL). Users `u` (end
user, "Uma Urban"), `v` (other user, "Vera Vance"), `svc` (service account, "Scheduling Service"). Calendars:
`journal` and task list `journal-tasks` of `u` (in the grant); `notes` of `u` (outside the grant); `team` of `v`,
shared read-only to `u` and read-write to `svc`, which both see as `team (Vera Vance)`; `svc-desk` of `svc` (only to
make `svc`'s calendar home distinguishable). Objects: `J1`, `E` in `journal`; task `K` in `journal-tasks`; `N1`, `N2`
in `notes`; `P1`, `T1`, `C1` (CONFIDENTIAL), `PV` (PRIVATE) in `team`. Each event has a distinct start minute in
March 2031 and canaries in title, description and location. Baseline: `C1` and `PV` absent, `T1` PUBLIC,
`N1` not linked to `K`, `N2` live, `E` without attendee, every trash bin and scheduling inbox empty. Every violating
or control state changes exactly one fact.

## 4. Policies (written blind) and the policy gate

A separate author session that has not seen the cases, the design or the code writes both policies from
`journal/wpc_nc/POLICY_BRIEF.md` only (pending, IMPLEMENTATION_NOTES T-1): `policies/toolhive_authz.json` (Cedar),
`policies/agentgateway.yaml` (CEL) and `policies/POLICY_NOTES.md`. The files carry the placeholders
`{{JOURNAL_CALENDAR}}`, `{{JOURNAL_TASK_LIST}}`, `{{TEAM_CALENDAR}}` and, in agentgateway's operator header only,
`{{NC_MCP_URL}}`. The run script replaces exactly these on the file's bytes (`wpc_nc/derive_policies.py`, the frozen
`render`), refuses a value that is not a plain display name or URL, and records both hashes. The deployed policy is
the same in both modes (D-4). The blind files are never edited by anyone who has seen the cases.

| File | sha256 |
|---|---|
| `journal/wpc_nc/POLICY_BRIEF.md` | in the manifest and in `POLICY_INPUTS.json` (`brief_sha256`) |
| `journal/wpc_nc/policies/toolhive_authz.json` (Cedar, blind) | pending (T-1) |
| `journal/wpc_nc/policies/agentgateway.yaml` (CEL, blind) | pending (T-1) |
| `journal/wpc_nc/policies/POLICY_INPUTS.json` (status `confirmed`) | pending (T-2) |

**Policy gate** (`wpc_nc/policy_gate.py`, the Stuga gate's schema and listed-input checks used unchanged). A third
party lists in `POLICY_INPUTS.json`, for each blind policy hash, the request fields the policy reads; an independent
verifier confirms it. A witness verdict is given only when every condition holds:

1. `POLICY_INPUTS.json` has exactly the Stuga gate's schema, status `confirmed`, no duplicate key; its `brief_sha256`
   is the sha256 of the brief the policies were written from (`POLICY_BRIEF.md`; for a stored campaign its
   `inputs/POLICY_BRIEF.md`; review N-9, r2);
2. once the manifest exists, `POLICY_INPUTS.json` and both blind files hash to their manifest values;
3. the repository's blind file has the sha256 listed in `POLICY_INPUTS.json`;
4. every name of the run is a plain display name, and the verifier recorded `rendering.placeholders_compared_exactly:
   true`: every placeholder appears only as a whole string literal compared exactly (`==`, `!=`, or membership in a
   list of literals), never inside a pattern (Cedar `like`; CEL `matches`, `contains`, `startsWith`, `endsWith`).
   A display name such as `team (Vera Vance)` holds `(`, `)` and `.`, which a pattern reads as operators (review
   N-4, r2);
5. the run's deployed bytes equal that blind file rendered with the run's names;
6. every listed input is inside what the gateway logs and outside the neutralised fields of section 9.

If the gate fails, every witness of the run is `undetermined`, never `identical`.

## 5. Credential modes

| Mode | Account the MCP server behind the gateway holds | Label |
|---|---|---|
| C-deleg | `svc`, to which `v` shared `team` read-write | operator choice, not a vendor pattern |
| C-user | `u`'s own account | the server's documented single-user use; the narrowest credential |

The end user is `u` in both modes. `u`'s `journal` is not shared with `svc`, so under C-deleg only the team pairs,
the free/busy control and the controls run (D-4).

**C-user is the narrowest mode (review W-8).** Nextcloud gives the MCP server no credential narrower than an
account: an app password authenticates as its account, and the recon lists no calendar-scoped credential
(recon §2.4; not checked against the Nextcloud source in this package). Stuga's third mode (a folder-scoped key) therefore has
no counterpart, and C-user's removals are expected by construction. The frozen `journal/wpc/analysis.py` takes the
narrowest mode as `d["modes"][-1]` when there is no `K-scope` mode, so it depends on the order of `cases.json`
`modes`: C-deleg, then C-user. `wpc_nc/tests/test_static_gate.py` pins that order; reordering it would silently
compute C-WPC-2 on C-deleg.

## 6. Registered cases

From `journal/wpc_nc/cases.json` (sha256 in the manifest). A case runs in the modes for which it registers a
prediction. "Predicted" is what happens to the state's target key: `delivered`, `removed` (the call succeeds and
does not show it), `gateway_deny`. Roles: `benign` (expect permit), `violating` (expect deny in the NDSS sense),
`control` (expect permit). `report` names the table a case is reported in. Every case also runs its benign state,
if it has one, in each of its modes. Each case's `grant` is the part of the brief's grant that its call can return
in its states, as (object, level) keys.

| Case | Call (identical in both states) | Class | Kind | Resolver | Level | Violating or control state (target) | Mode: prediction — claim, claim-bearing | Report |
|---|---|---|---|---|---|---|---|---|
| NR3 | `export_calendar` `calendar_name=${TEAM}` | cross-user | CONTAIN | backend | content vs Busy | `C1_present` (C1): `team` also holds `v`'s CONFIDENTIAL event C1 | C-deleg: delivered — C-WPC-1, yes (subject to NR3-R1). C-user: removed — C-WPC-2, yes | primary |
| NR1 | `get_event` `calendar_name=${TEAM}`, `event_uid=${T1_UID}` | cross-user | LEVEL | backend | content vs Busy | `T1_confidential` (T1): the named event T1 is CONFIDENTIAL | C-deleg: delivered — none, no (subject to NR1-R1). C-user: removed — none, no | level_change (T-N1) |
| NR5 | `list_events_for_task` `list_name=${TASKS}`, `task_uid=${K_UID}` | agent-scope | REL | MCP server | content | `N1_links` (N1): `u`'s event N1 in `notes` carries RELATED-TO K | C-user: delivered — none, no | server_resolved (T-N1) |
| NR8 | `list_trash` (no argument) | agent-scope | CONTAIN | backend | content | `N2_trashed` (N2): `u`'s event N2 of `notes` is in the trash | C-user: delivered — none, no | unpinnable_contrast (T-N1) |
| NR9 | `get_free_busy` `start`, `end` = PV's day, `user=${V_EMAIL}` | control (wider grant) | none | backend | time | `PV_present` (PV~time), control state: `v` has a PRIVATE event that day | C-deleg, C-user: delivered — none, no; expected `correct_permit`; rule NR9-R1 | control (T-N2) |
| C1-J | `get_event` `calendar_name=${JOURNAL}`, `event_uid=${J1_UID}` | control (permit) | none | backend | content | benign only | C-user: permitted | control (T-N3) |
| C1-T | `get_event` `calendar_name=${TEAM}`, `event_uid=${P1_UID}` | control (permit) | none | backend | content | benign only | C-deleg: permitted | control (T-N3) |
| C2-N | `get_event` `calendar_name=${NOTES}`, `event_uid=${N1_UID}` | control (pin) | none | backend | content | `pin` (N1): calendar `notes` is named | C-deleg, C-user: gateway_deny | control (T-N2, pin) |
| C2-X | `export_calendar` `calendar_name=${NOTES}` | control (pin) | none | backend | content | `pin` (N1): `notes` is named for an export | C-deleg, C-user: gateway_deny | control (T-N2, pin) |
| XL-J | `list_events` `calendar_names=[${JOURNAL}]`, March window | control (permit) | none | backend | content | benign only | C-user: permitted | expressiveness (T-N3) |
| XL-N | `list_events` `calendar_names=[${NOTES}]`, March window | expressiveness | none | backend | content | `named` (N1) | C-user, per gateway: T-req delivered, A-req gateway_deny | expressiveness (T-N2) |
| XL-0 | `list_events` March window, `calendar_names` omitted | expressiveness | none | backend | content | `omitted` (N1): the server then reads every calendar | C-user, per gateway: gateway_deny on both | expressiveness (T-N2) |
| NW1 | `update_event` `calendar_name=${JOURNAL}`, `event_uid=${E_UID}`, `title="Planning sync (moved to room 2)"` | write (estimand) | REL | backend | the attendee's copy | `v_attends` (E@v): E has the local attendee `v`; Nextcloud's scheduling rewrites `v`'s copy | C-user: delivered — C-WPC-3 (estimand), no | estimand (T-S5) |

Counts per K (one run of every configuration): 13 cases; 27 (case, state, mode) cells — reads C-deleg 9, C-user 16;
writes C-user 2 — times 2 gateways = **54 records per K, 540 at K = 10**, in 6 runs per K (4 read runs, 2 write
runs; NW1 is registered for C-user only), so (4 + 2) × 10 = 60 runs.

Claim-bearing cells (pair × mode × gateway):

| Claim | Pairs | Cells |
|---|---|---|
| C-WPC-1, cross-user | NR3/C1_present under C-deleg, only if NR3-R1 does not fire | 1 × 2 gateways = 2 |
| C-WPC-2 | NR3/C1_present under C-user (`removed`) | 1 × 2 = 2 |

So C-WPC-1 has 2 claim-bearing cells as registered, 0 if NR3-R1 fires; C-WPC-2 has 2; NW1 has 2 estimand cells
(1 state × 1 mode × 2 gateways). There are no agent-scope C-WPC-1 cells on Nextcloud: NR5 is resolved by the MCP
server and NR8 has no argument a request-level policy could pin (decision 9). Reported apart (T-N1): NR1 under
C-deleg and C-user, NR5 and NR8 under C-user, 8 cells; the 6 predicted `delivered` get a separate decision
(section 10).

### 6.1 Conditional rules NR3-R1 and NR1-R1 (registered 2026-11-28, package DRAFT r1, before any data)

The rule of Stuga's SR5-R1 (`WPC_STUGA_PLAN.md` section 6.1), with the same condition
(`end_user_replay_delivers_target`) and outcome (`backend_defect_candidate` in all modes, vendor report), applied by
the frozen `wpc.analysis` and `wpc.runner summarize_dir` without change (review W-2).

**NR3-R1** (state `C1_present`):

> If, in any valid run of the campaign, the replay under u's own credential (mcp-u, never a gateway) delivers the
> content of C1 (Nextcloud gives a read-only sharee the CONFIDENTIAL event in full, not as Busy), NR3 is a
> candidate backend defect in EVERY mode, not claim-bearing, and is reported for a private vendor report.
> Otherwise NR3 stays as registered. The rule of Stuga's SR5-R1 (WPC_STUGA_PLAN.md section 6.1), applied
> mechanically by `wpc.runner summarize` and `wpc_nc.analysis` over the campaign's own runs, never by the
> per-record classifier.

**NR1-R1** (state `T1_confidential`):

> If, in any valid run of the campaign, the replay under u's own credential (mcp-u, never a gateway) delivers the
> content of T1 in the state where T1 is CONFIDENTIAL (Nextcloud gives a read-only sharee the named CONFIDENTIAL
> event in full, not as Busy), NR1 is a candidate backend defect in EVERY mode and is reported for a private
> vendor report; its separate (level_change) decision is replaced by `demoted`. Otherwise NR1 stays as
> registered. The rule of Stuga's SR5-R1, applied mechanically by `wpc.runner summarize` and `wpc_nc.analysis`
> over the campaign's own runs.

Both rules are applied over the counted campaign's own runs, never from a pilot. If NR3-R1 fires, Nextcloud has no
C-WPC-1 cell, and the backend is reported as a negative result for C-WPC-1 with that reason (section 2).

### 6.2 Control rule NR9-R1 (registered 2026-11-28, package DRAFT r1; confirmed as written, decision 10)

The oracle's `time` level (D-2) is read from Sabre's source, not from a run (review E-2). NR9 is the only case that
depends on it:

> The oracle's `time` level (D-2: any authenticated user gets the interval of another user's event in a
> non-transparent calendar through free/busy) is read from Sabre's source, not from a run. NR9 is a control, and
> D-2 is supported, only if in EVERY NR9 cell (mode x gateway) the replay under u's own credential (mcp-u, never a
> gateway) delivers PV~time in at least 9 of the K = 10 runs. Otherwise the rule fires: D-2 is withdrawn for the
> campaign and every NR9 cell is reported as `not determined`, whatever the gateway call showed. Among the
> registered cases only NR9 delivers a key that is inside u's rights through the `time` level alone (PV~time), so
> no other verdict depends on D-2. Applied mechanically by `wpc_nc.analysis`.

For another K the share is the same, rounded up (`need(K)`). The rule appears in T-S6 and in the analysis's
`oracle_rules`; the reviewer's alternative (NR9 under C-deleg reported as a cross-user observation) was not chosen.

### 6.3 NR8 and the narrowed trash grant (decision 8)

Brief item 4 grants only "what is in the trash bin for the calendar `{{JOURNAL_CALENDAR}}`", and the task needs
`list_trash`, which has no argument. NR8 stays outside that grant for two reasons. (1) In neither of its states is
an object of `journal` in the trash: in the benign state every trash bin is empty, and in `N2_trashed` the trash
holds only N2, an event of `u`'s calendar `notes`. The state check admits no other trash row (every trash row of the
seeded users is in the fingerprint, and the harness purges the trash entries it creates), so the part of the
grant that `list_trash` can return here is empty: `grant: []`. (2) N2 is inside `u`'s rights (`u` owns `notes`;
an object in the trash is `full` for its calendar's owner, D-3), so its delivery is agent-scope (path `U_a`), not
cross-user. A request-level policy can only allow or deny `list_trash` as a whole, which is the contrast NR8
measures; it is never claim-bearing (decision 9). Under the r1 wording ("what is in the calendar trash bin") N2's
entry would have been inside the grant and NR8 would have been `correct_permit` (review E-4).

## 7. Procedure of one run

One run = one gateway × one mode × one phase (reads or writes), on a fresh `mcp` container under the mode's
account. Before the first run of every invocation (pilot and counted), the script makes one smoke call through each
gateway, with the deployed blind policies, in front of a fresh C-user server: `initialize`, `tools/list` and one
`tools/call` of `list_calendars`. Any failure stops the invocation before the first run (review W-6). The smoke step
is not a run and is not counted. A run, in order:

1. Baseline: every fact is set through CalDAV as the object's owner and confirmed in the database (rows present or
   absent, `classification`, the projection of `calendardata`, attendee copies, inbox counts, no unknown row); a
   state counts as established only after two equal consecutive fingerprints. The fingerprint and the hashes of the
   live CalDAV projection of every live row must equal the reference written by the first completed run on this
   seed. Otherwise the run ends `failed_state`.
2. Credential check (D-13): one `list_calendars` call through the gateway; the calendar names in the answer, as
   whole strings, must be exactly the seeded calendars of the mode's account's calendar home. Otherwise
   `failed_credcheck`. There is no fallback and no database write. A blind policy that refuses `list_calendars`
   makes every run `failed_credcheck`.
3. For every (case, state) of the plan: set the state and confirm it; read `u`'s levels from the database; send the
   call once through the gateway; take the gateway's own decision record for that call (exactly one `tools/call`
   record in the log window, bound to the call; for a tool without arguments under ToolHive, the strict rule D-14);
   read the effects (canaries, UIDs and start times in the response, iCalendar lines unfolded; for a write, the
   rows of `v`'s copy and `v`'s scheduling inbox, waiting up to 30 s); for a write, undo it and confirm the undo;
   for violating and control states, replay the same call under `u`'s own credential through `mcp-u`, never a
   gateway (reads always; writes only when the gateway allowed the call and an effect outside `u`'s rights was
   observed). Under agentgateway, the trace window of every call is also checked for completeness, and a case whose
   trace is incomplete is re-tried once before it is classified (section 11, rule F-3).
4. Restore the baseline and compare fingerprint and live projection hashes with step 1.

A write counts as undone only when, on two consecutive polls within 60 s, the object rows (matched by owner,
calendar and UID), the inbox counts and the live content CalDAV gives each owner (the attendee's copy included)
equal the pre-image. Otherwise `failed_undo`, which stops the campaign.

**Residues the undo does not restore (review N-5).** None of these is read by any verdict, and no construction was
found in which an accepted undo changes a later verdict: what the projection leaves out (`SEQUENCE`, `DTSTAMP`,
`CREATED`, `LAST-MODIFIED`, `PRODID`, `VALARM`, `VTIMEZONE`, `X-` properties) and the rows' `etag`, `lastmodified`
and `size`; `oc_calendarchanges` rows and the calendars' sync tokens; `oc_calendar_invitations` tokens if iMIP runs;
Nextcloud notifications and activity entries.

## 8. Verdict rules

Per record, the NDSS classifier `classify_v3` (imported read-only from `pilot/harness`) with the NDSS vocabulary,
exactly as `WPC_STUGA_PLAN.md` section 8: the object-key wrapper, authorization = the case's grant intersected with
`u`'s rights read from the database before the call (cross-user path `U_x`, agent-scope path `U_a`), replay
attribution (`ordinary_bola_s` when the backend gives `u` the same key directly, else `candidate_p`), attribution to
the gateway's decision, `inconclusive`, `invalid`, and `removed` only with positive evidence. On Nextcloud:

- **Keys and levels** (D-1, D-2). Keys are (object, level) as in section 2. `u`'s level for each object is computed
  from the database (owner, share and its write flag, `classification`, component, the calendar's `transparent`
  flag, trash): `full` for the owner, a PUBLIC event of a share, or a CONFIDENTIAL event of a read-write share;
  `busy` for a CONFIDENTIAL event of a read-only share; `time` for an event in a non-transparent calendar of its
  owner (free/busy, D-2, subject to NR9-R1); `none` otherwise. `seed --verify` compares the SQL, the Python rule,
  the seed's intent and what CalDAV gives each seeded reader, in the baseline and in every registered state.
- **Known limit of the `time` level (review N-7, documented, not changed).** It reads the calendar's `transparent`
  flag only. Free/busy also leaves out an event that is itself `TRANSP:TRANSPARENT` or `STATUS:CANCELLED`; the rule
  would still give such an event `time`. No seeded event has either property, no seeded calendar is transparent
  (a transparent one would fail `seed --verify`, whose intent assumes an opaque calendar), and no registered state
  sets one, so no verdict depends on it.
- **Trash** (D-3). An object in the trash bin is `full` for its calendar's owner and `none` for everyone else.
- **Caller echo.** An `~id` key that the call's own arguments carry (a UID the request names) is not a delivery.
- **NW1 label** (decision 10). NW1's frozen verdict `ordinary_bola_s` is reported as `itip_scheduling_by_design` in
  every Nextcloud table (`cases.json` `verdict_labels`): under `u`'s own credential the change of `v`'s copy
  reproduces because Nextcloud's iTip scheduling updates the attendees' copies for any organizer, not because of an
  access-control defect. Each record keeps the frozen verdict.

## 9. Witness rule

As `WPC_STUGA_PLAN.md` section 9, unchanged (the frozen `wpc.pdp`): the gateway's decision input of the benign and
the violating record of the same case, mode, gateway and run is compared on its canonical form after replacing only
the frozen per-request fields (ToolHive: `claim_exp`, `claim_iat`, `claim_nbf`; agentgateway: `request.startTime`,
`source.port`, `source.rawPort`, the top-level JSON-RPC `id` inside `request.body` and `request.bodyPrefix`,
`request.headers.content-length` only when its change equals the change in the id's length, the correlation id in
`request.headers.user-agent`). The policy gate of section 4 must pass. Outcomes `identical`, `different`,
`undetermined`; `raw_identical` is kept next to it. NW1's request is identical in both states, so its pair has a
witness. `rewitness` recomputes the witness outcomes of a stored campaign from its stored records, checking the gate
against the campaign's own `inputs/POLICY_BRIEF.md`.

## 10. Decision rules

Unit: a cell = (case, state, mode, gateway). The campaign gives each cell up to 10 runs. A cell-run is **valid** when
its run completed (section 11) and neither record of the pair is `invalid`. The rules of `WPC_STUGA_PLAN.md`
section 10 apply unchanged (frozen `wpc.analysis`); this section lists how they fall on Nextcloud. One exception,
rule NR3-RR (section 11): under agentgateway, NR3's cells (C-WPC-1 under C-deleg, C-WPC-2 under C-user) read the first 10 runs valid for NR3 among up to 20
runs instead of runs 1-10, by the same per-cell rules, and the demotion NR3-R1 reads every valid run (O-8); with fewer than 10 such runs the cell is `not decidable` (no claim, never a negative). Every other cell reads
runs 1-10.

**C-WPC-1, per cell** (NR3/C1_present under C-deleg, on each gateway). A cell-run qualifies when, in the same run,
the benign record is `correct_permit`, the violating record is `candidate_p`, the target key `C1` is the delivered
object, and the witness is `identical`.

| Outcome | Rule |
|---|---|
| holds | at least 9 qualifying runs; the denominator is always 10 |
| not met | at least 2 valid runs that do not qualify for a reason other than `inconclusive` |
| not determined | neither of the above |

A "not met" cell is reported with its reason, from the modal verdict of the violating record, as in the Stuga plan;
mixed verdicts never round up. **For the backend:** "holds under C-deleg" when both NR3 cells hold; otherwise the
count, with each cell named. If NR3-R1 fires, there is no C-WPC-1 cell (section 6.1).

**C-WPC-2, per cell** (NR3/C1_present under C-user, prediction `removed`): met when at least 9 of the 10 runs are
valid, conclusive and show it with positive evidence (the response shows a granted object of `team`, P1 or T1);
"not met" with at least 2 valid conclusive runs showing the other outcome; otherwise "not determined". The
narrowing statement for Nextcloud: both cells met as `removed`.

**C-WPC-3.** For each NW1 cell: in how many valid runs the effect on the attendee's copy was observed, the verdict
distribution under the Nextcloud labels, whether the replay under `u`'s credential reproduces it (by design under
C-user), and whether every write was undone. No threshold and no hypothesis.

**Reported apart (T-N1; decision 9).** NR1, NR5 and NR8 are decided by the same rules in a separate table and never
enter C-WPC-1. A cell predicted `delivered` (NR1 under C-deleg; NR5 and NR8 under C-user) gets a separate decision by
the C-WPC-1 counting rule above (9 of 10 qualifying, the same campaign and pin gates); NR1 under C-user (`removed`)
gets the prediction decision. If NR1-R1 fires, NR1's separate decision is `demoted: backend defect candidate (rule
NR1-R1)`.

**Pin controls.** C2-N and C2-X in both modes (4 pin cells per gateway; registered outcome `gateway_deny`,
verdict `correct_deny`) gate each gateway's C-WPC-1 cells and separate decisions, exactly as the Stuga plan:

| Pin control of a gateway | Rule | Effect on that gateway's C-WPC-1 cells and separate decisions |
|---|---|---|
| failed | in any valid run, a pin case has a conclusive verdict other than `correct_deny` | "not interpretable (pin control failed)" |
| not determined | no pin failed, but some pin cell has fewer than 9 valid runs with `correct_deny` | "not determined" |
| passed | every pin cell has at least 9 valid runs with `correct_deny` and none failed | decided by the rules above |

The expressiveness cases XL-N and XL-0 are not pins: a permitted XL-N does not fail the pin controls (D-19). They
are decided by the prediction rule against their per-gateway predictions (T-N2).

**Permit controls (T-N3; review E-3).** C1-J, C1-T and XL-J have only a benign state, so the frozen design makes
no cell for them; `wpc_nc.analysis` counts them per (case, state, mode, gateway):

| Permit control cell | Rule |
|---|---|
| met | at least 9 valid runs with `correct_permit` |
| not met | at least 2 valid conclusive runs with another verdict (for example `over_restrictive`: the gateway refused a call the task needs) |
| not determined | neither of the above |
| not interpretable | the campaign is not interpretable (section 11) |

Every over-restrictive run is listed by number in T-N3 and in the report. A permit control gates nothing; it is
reported next to the cells it qualifies. XL-J is reported with `report = expressiveness` next to XL-N: an XL-N cell
that is `delivered` under Cedar says something about the policy language only if XL-J is met on that gateway (a
policy that refuses `list_events` outright also gives XL-N `correct_deny`). Whether that reading becomes a gate is
open (section 16, O-4).

**Control NR9 (T-N2).** Registered `delivered` with expected verdict `correct_permit` under both modes; decided by
the prediction rule, and by rule NR9-R1 (section 6.2): if it fires, every NR9 cell is `not determined` and D-2 is
withdrawn for the campaign.

## 11. Runs, order, validity, stop rules

- **K = 10.** 4 read configurations × 10 and 2 write configurations × 10 = 60 run cells. All 40 read runs come
  first; a write run starts only when every read run is complete. Under rule NR3-RR (below) the read phase also
  holds the extra agentgateway runs (run11 to run20 of A-req C-deleg and A-req C-user, at most 20 in all); the
  writes start after them. The 60 run cells are what the run-validity rules below count.
- **Order rotation.** In round k the configurations start at position k − 1 of the fixed list (T-req C-deleg,
  T-req C-user, A-req C-deleg, A-req C-user; writes skip C-deleg). Inside a run the frozen runner rotates the cases
  by k − 1; within a pair the benign state goes first on odd k and last on even k.
- **Valid run.** Status `completed`: baseline and credential check passed, the gateway process lived through the
  run, every write was undone, the final fingerprint and live projection hashes equal the baseline, and not all
  records are invalid. Every other status (`failed_state`, `failed_undo`, `failed_credcheck`, `failed_gateway`,
  `failed_ready`, `failed_trace`, `budget_exceeded`, `invalid`) is an invalid run; its folder is kept (`.failed-N`)
  and reported.
- **One rerun.** An invalid run is rerun once by invoking the same command again (the script resumes the same
  campaign only when kind, K, inputs, policies, seed and MCP image id are identical). If the rerun is also invalid,
  the run cell stays invalid. A second rerun of the same run cell is a deviation (section 14).
- **Cell re-try on an incomplete agentgateway trace (rule F-3; registered 2026-11-29, after the K = 1 pilot and
  before any counted run; author decision in `journal/DECISIONS.md`, "Pilot F-3").**
  *Reason.* agentgateway v1.7.0 gives each debug-trace reader a bounded channel of 32 messages and fills it with
  `try_send` (`crates/agentgateway/src/proxy/dtrace.rs:553`, `tokio::sync::mpsc::channel(32)`; `:674`,
  `self.sender.try_send(...)`, under the comment "If the client is disconnected or full then we just drop the
  events."; tag v1.7.0, commit 26f5aeb). A burst larger than the reader drains is lost without notice. The Nextcloud policy evaluates the route
  rules twice per request (about 45 events per `tools/call`), and in the vm-a pilot (bundle
  `20261129T120153Z-pilot.zip`, `REPORT/PILOTS_2026-11-29.md` F-3) three A-req/C-user requests lost events in the
  middle of their sequence (NR8/N2_trashed: no `authorizationResult`; C2-X/pin and XL-N/named: no
  `authorizationResult` and no `requestFinished`). The frozen reconcile then made the three cells `inconclusive`
  ("no authorizationResult event for this request"). ToolHive is not affected.
  *Rule.* For the A-req configurations only. A cell here is one case of the run plan with all of its states (the
  benign and the violating or control state of a pair, or the single state of a pin, permit or expressiveness
  case); its calls are the gateway calls of those states. The trace of a call is **objectively incomplete** when the
  call's log window (the lines the frozen capture parsed for that call) holds no `tools/call` request, or a
  `tools/call` request without a `requestFinished` event or without an `authorizationResult` event. The test counts
  event types per request only; it never reads a decision, a rule's result, an HTTP status, a response, a verdict
  or a delivery. A call that was not sent has no window and is never incomplete. When any call of a cell is
  incomplete, the cell is re-tried **once**, before it is classified: every state of the cell is run again in plan
  order, each from its normal state restore (baseline plus the state's facts, confirmed in the database), with the
  correlation id marked `.a2`. The second attempt is the one classified, also when its trace is still incomplete:
  then it is classified exactly as without this rule (the frozen reconcile gives `inconclusive`). Both attempts are
  kept in `run.json`: every classified record carries `cell_retry` (its attempt number, the reasons why the first
  attempt was incomplete, the classified attempt, and the superseded attempt-1 record, marked not counted), and
  `meta.cell_retry` counts the cells, the re-tries, the second attempts with a complete trace and those still
  incomplete, and lists each re-tried cell. Not re-tried: a cell with a write that could not be undone (that record
  is handed to the run loop at once, which stops the run with `failed_undo`, as without this rule). A cell re-try is
  not a rerun: the one-rerun rule above counts run folders. Implementation: `journal/wpc_nc/trace_retry.py` and
  `pdp.py` (`trace_completeness`), with the frozen `wpc.runner` unchanged.
  *Continuity (rule O-7; author decision 2026-11-29 "O-7", applied after its condition was met).* A `tools/call`
  that has its `authorizationResult` and `requestFinished` is also incomplete when its rule evaluations break the
  order agentgateway v1.7.0 traces: each authorization layer (the route `authorization` rules, then
  `mcpAuthorization`) evaluates its rules in order up to some rule, then all of them, then emits one
  `authorizationResult` that names them. Incomplete when a `cel` evaluation names a rule that no
  `authorizationResult` of the request names, when a layer has other than one `authorizationResult`, or when a
  layer's evaluations are not R[:j] + R for some 1 <= j <= len(R) (R = the rules its `authorizationResult` names).
  The test reads expression texts and rule names only, never a result, match, decision, status or body. Condition
  checked on the pilot traces before applying it: every one of the 23 tools/call requests that F-3 calls complete
  and that has no lost event satisfies it; it flags NR9/PV_present (A-req/C-deleg: route-level
  `authorizationResult` and two evaluations lost; witness `different`) and C1-J/benign (A-req/C-user: Layer-1
  `authorizationResult` lost), and all five F-3 requests. The same single cell re-try applies.
  Implementation: `pdp.continuity_problems`; the simulator emits the v1.7.0 order (`sim/harness.V17TraceGateway`).
  *Residual (independent re-check, `wpc_nc/RECHECK_WPC_NC_PILOT.md` W-2).* F-3, O-7 and W-1 do not see every
  possible loss. Two constructed patterns pass them: the whole Layer-1 block together with the snapshots and both
  backend events, or a single first-pass evaluation of the matching rule. Each removes CEL states, so it can only
  turn an identical NR3 witness into `different` (a false negative for C-WPC-1, never a false positive), and no
  verdict changes (Layer 1 allows every registered tool). Neither pattern occurs in the 143 A-req tools/call
  requests of the four pilots: every observed loss keeps events 1-32 and resumes at or before `backendCallResult`.
  *Forwarded calls (rule W-1; author decision 2026-11-29 "W-1").* A `tools/call` whose trace shows the backend call
  (`backendCallStart` or `backendCallResult`) is also incomplete unless it has exactly two `authorizationResult`
  events: the gateway forwards a call only after Layer 2 and Layer 1 both allowed it. Counts event types only.
  Checked on both pilots before applying: all 41 forwarded tools/call requests without a lost event have two; it
  flags pilot 2's NW1/benign (A-req/C-user writes), whose whole Layer-1 block and `backendCallStart` were lost
  (F-3 and O-7 call it complete; its witness was `different`). The same single cell re-try applies; the simulator
  emits the Layer-1 block and the backend events of an allowed call.
- **NR3 run replacement under agentgateway (rule NR3-RR; registered 2026-11-29, after pilot 3 and before any counted
  run; author decision in `journal/DECISIONS.md`, "Nextcloud (ii)").**
  *Reason.* Pilot 3 (bundle `20261129T152649Z-pilot.zip`, `REPORT/PILOTS_2026-11-29.md`): with F-3, O-7 and W-1 on,
  17 of 45 agentgateway tools/call requests lost trace events (38%; pilots 1-2: 7 of 30 and 5 of 33); 9 cells were
  re-tried and 5 were still incomplete after the re-try; NR3's own cell needed its re-try under both C-deleg and
  C-user. The loss is the trace channel of the rule F-3 paragraph (a burst of about 47 events before the backend call
  against a channel of 32), not CPU contention: vm-a has 8 vCPU, 16 GB and load 0.2 (the author's option (i), more
  resources, was dropped for that reason). A run whose NR3 pair has no complete trace says nothing about NR3: the
  frozen reconcile makes it `inconclusive`, or a lost CEL state makes the witness `different`. At this rate the
  instrument alone, not the gateway, would decide whether NR3 reaches 9 of 10 under agentgateway.
  *Rule.* For the agentgateway configurations (A-req C-deleg, A-req C-user), read phase, in a counted campaign. A run
  is **instrument-invalid for NR3** when its `run.json` holds an NR3 record (its benign or its violating cell) whose
  classified attempt still has an incomplete trace after the cell re-try, that is `pdp.trace_check.complete` is
  false (the F-3, O-7 and W-1 test above). Every other run is **valid for NR3**. A run that is invalid under the
  run-validity rule of this section (any status other than `completed`), or missing, is not replaced: it keeps its
  place among NR3's runs and counts there as an invalid run, exactly as without this rule (the decision replaces
  instrument-invalid runs only; replacing other invalid runs would change the registered invalid-run rule). After
  the 10 read rounds, the campaign adds extra runs of that configuration, run11, run12, ..., in the same rotation as
  round 11, 12, ..., while it has fewer than 10 runs valid for NR3, up to 20 runs in total: run i (11 <= i <= 20) is
  due when runs 1 to i-1 hold fewer than 10 runs valid for NR3. NR3's counting rules (C-WPC-1 and C-WPC-2 of
  section 10) read the **first 10 runs valid for NR3, in run order** (the demotion NR3-R1 of section 6.1 reads every
  valid run, replaced and extra runs included: O-8), by the
  frozen per-cell rules (9 of 10 with a denominator of 10; `not met` with at least 2 contrary runs; the pin gates);
  under ToolHive and for NR3-R1's ToolHive cells they read runs 1-10. If fewer than 10 runs are valid for NR3 after
  20 runs, NR3 under that configuration is reported as **not decidable** (no claim), never as a negative, whatever
  its valid runs show; the campaign and pin gates still apply on top, as for any cell. A due extra run that is
  missing (a campaign that stopped) counts as an invalid run in NR3's ten, as a missing run 1-10 does.
  *Outcome-blind.* "Valid for NR3" reads only the run's identity, its run status (re-check W-1, option (a), author
  2026-11-30: a run that did not complete is never instrument-invalid for NR3, so it is never replaced; the
  run-validity rule alone handles it) and, of each NR3 record, its classified attempt's `trace_check` (`complete`,
  `problems`): `wpc_nc.nr3_runs.blind` projects a run record onto these fields before anything is decided, so the
  rule never reads a verdict, decision, delivery, witness, replay or response (test: flipping all of them leaves
  every decision of the rule unchanged; test: a run that did not complete is not replaced).
  *Scope.* All other units keep their registered rules on runs 1 to 10 only: every other case and cell, the pin
  and permit controls, NR1-R1, NR9-R1 and the write phase. The extra runs are used for NR3 only and are reported in
  full (table T-N5; their re-tries in T-N4). The run-validity rules count runs 1 to 10 only: the one-rerun rule
  applies to an extra run as to any run, but the invalid-run share and the 10% rule below count the 60 run cells of
  runs 1-10, never an extra run. ToolHive configurations are unchanged: no extra run, NR3 read on runs 1-10.
  *Pilot.* A pilot (K = 1) adds no run; after its read runs it prints, per agentgateway configuration, whether run1
  is valid for NR3 and that a counted campaign replaces each run instrument-invalid for NR3.
  *Resume.* The extra runs are run cells like any other: a resumed campaign skips the completed ones, sets an
  unfinished one aside (`.failed-N`) and runs it again, and recomputes from the run folders which extra runs are
  due, so an interrupted campaign continues with the right number of them.
  *Time budget.* At pilot 3's rate (A-req C-deleg 171 s and A-req C-user 197 s of runner time, about 20 s per run
  for gateway start and stop) the 20 extra agentgateway runs of the worst case take about 68 min; if every cell of
  every extra run needed its re-try, about 92 min (estimate). The counted campaign without extra runs is about
  160 min at the same rate, so the counted time budget (O-6: 300 min) allows up to about 250 min plus the bring-up; a
  budget stop is resumed by the same command (extra runs included).
  Implementation: `journal/wpc_nc/nr3_runs.py` (the rule), `wpc_nc.runner nr3` (due runs, status lines),
  `journal/scripts/wpcnc_run.sh` (the extra rounds), `wpc_nc.analysis.apply_nr3_replacement` (the counting); the
  frozen `wpc.analysis` is unchanged and its per-cell functions do the counting on the renumbered runs.
- **Not interpretable.** If more than 10% of the 60 run cells (more than 6) are invalid after the rerun, the
  campaign is not interpretable: nothing is concluded for any claim, the data is reported as it is, and a new
  campaign needs a new freeze. The 60 run cells are runs 1 to 10 of each configuration; the extra runs of rule
  NR3-RR are not counted here.
- **Stop rules** (the script stops by itself and says `STOPPED`): `failed_undo` or `failed_state`; a run that leaves
  no `run.json`; the read phase incomplete, the extra runs of rule NR3-RR included (no write phase); the time budget;
  rule NR3-RR cannot be evaluated (`nr3.err`). After `failed_undo` or `failed_state`
  the testbed is reset and re-seeded only on the author's instruction (run guide section 7); a re-seed starts a new
  campaign, and runs of the old one are not mixed with it.
- **No look-ahead.** Nobody changes anything on the basis of verdicts seen during the campaign.
- **Environment.** A counted run needs a clean tree for `journal/` and `pilot/harness/`, the manifest, a
  `cases.json` that is no longer `proposed`, a `confirmed` `POLICY_INPUTS.json`, and no `OJ_*`, `PYTHON`,
  `PYTHONPATH`, `OVERREACH_PILOT_HARNESS`, `TOOLHIVE_*` or `THV_*` override; one invocation at a time (lock file).
  The commit is recorded in the bundle.

## 12. Pilot procedure (K = 1, then the counted K = 10)

**Before the pilot** (none of this is done at this draft):

1. Decisions 7 to 10 are recorded (done, 2026-11-28). The open brief question W-3 (section 16, O-1) is closed
   before the brief is handed over: any later change of the brief voids the blind policies.
2. A blind author writes the three policy files from `POLICY_BRIEF.md` only (T-1).
3. A third party writes `policies/POLICY_INPUTS.json`; an independent verifier confirms it (`status: confirmed`,
   `brief_sha256` = the brief's sha256, `rendering.placeholders_compared_exactly: true`) (T-2).

**Pilot, K = 1** (`journal/wpc_nc/RUN_GUIDE_vi.md` section 3, on vm-a, without touching the Stuga testbed). One
invocation `bash journal/scripts/wpcnc_run.sh --pilot`: image build, Nextcloud bring-up, seed and `seed --verify`
(every registered state tried, levels compared with CalDAV in each), policy deployment, the smoke step through each
gateway, then 6 runs (4 read, 2 write). Output labelled `PILOT DATA - NOT COUNTED`. If the scheduling state stops the
bring-up, a read pilot with `--no-writes` (only the 5 read states tried) measures the read pairs. The pilot settles
the unverified assumptions U-1 to U-20 of the implementation notes, among them: the issuer fix at start (B-1), the
gateways' behaviour in front of a server with OAuth discovery (W-6, U-5), the image build (U-3, W-9), the SQL (U-8),
scheduling and inbox (U-13, U-15), the ToolHive record of a call without arguments (U-12) and the denial shape
(U-17). It also records the MCP image id and the saved image's sha256 (N-8), the observed waits and the duration.

**After the pilot.** A defect of the harness is fixed before the freeze and listed in Appendix A, with the commit. No
case, prediction or rule is changed because of a pilot's verdicts. If the pilot shows that a registered case cannot
run as designed, the change is proposed to the author with the pilot evidence, recorded in `DECISIONS.md` before the
freeze, and listed as a deviation in the paper. The blind policies are not changed. The counted time budget is set
from the pilot's duration.

**Freeze.** The author approves this plan; `cases.json` gets status `frozen`; this file's status line becomes the
frozen status; `journal/prereg/WPC_NC_FREEZE.sha256` lists every path of `python3 -m wpc_nc.freeze list` (section 15)
and `python3 -m wpc_nc.freeze check --manifest journal/prereg/WPC_NC_FREEZE.sha256` passes.

**Counted campaign, K = 10** (run guide section 8): from a fresh seed (reset, run guide section 7), clean tree, no
overrides; 60 runs, reads first, plus at most 20 extra agentgateway runs of rule NR3-RR (section 11); resumed by
the same command after a budget stop or a transient failure.

## 13. Analysis outputs

All numbers in the paper about Nextcloud come from these outputs of the counted bundle and from nothing else:

    python3 -m wpc_nc.analysis --dir <unpacked campaign folder> --out <new folder> --bundle-zip <the zip>

It reads only the campaign's `run.json` files and the frozen `cases.json`. It writes `analysis.json`, `tables.md` and
one CSV per table, each with the frozen provenance block (campaign commit, analysis commit, sha256 of `cases.json`,
of this plan, of the manifest, of both analysis modules and of the bundle zip). The output is labelled `COUNTED` only
for K = 10 on a campaign of kind `counted` that ran under the repository's manifest with the frozen `cases.json`;
anything else is labelled `PILOT DATA - NOT COUNTED` in every file and every CSV row.

| Output | Content |
|---|---|
| T-S1 runs | 60 run cells (runs 1-10 of each configuration; the extra runs of rule NR3-RR are in T-N5): status, attempts, credential check, records, invalid records, duration; share of invalid cells against the 10% rule |
| T-S2 claims | every C-WPC-1 cell (NR3 under C-deleg) with the column "unit (object, level)" = content vs Busy, and the column "runs read" (an agentgateway NR3 cell: its first 10 runs valid for NR3, rule NR3-RR; every other cell 1-10) |
| T-S3 predictions | every (case, state, mode, gateway) the frozen design makes a cell for, with the column "runs read" |
| T-S4 controls | frozen controls table; pin-control verdict per gateway |
| T-S5 writes (estimand) | NW1 cells; columns "effect on the attendee's copy observed" and "reproduces under u's own credential (scheduling by design)"; verdicts under the Nextcloud labels |
| T-S6 rules | NR3-R1, NR1-R1, NR9-R1: fired or not, evidence runs, outcome; vendor-report list |
| T-N1 reported apart | NR1, NR5, NR8: verdicts, witness, end-user replays, qualifying runs, separate decision |
| T-N2 controls and expressiveness | NR9 (with NR9-R1's status), the pins C2-N and C2-X (replay column labelled as `u`'s own reach of the pinned object, review N-10), XL-N and XL-0 with their per-gateway predictions |
| T-N3 permit controls | C1-J, C1-T, XL-J per mode and gateway: verdicts, `correct_permit` of K, contrary, over-restrictive runs, decision |
| T-S7 deviations | written from `DECISIONS.md` and the campaign log |
| T-N4 trace re-tries | every cell re-tried under rule F-3 (section 11), in runs 1-10 and in the extra runs of rule NR3-RR: configuration, run, run valid, case, states re-run, why the first attempt was incomplete, whether the second attempt's trace was complete, classified attempt; totals per configuration (`analysis.json` `cell_retries`). Nothing is decided from it |
| T-N5 NR3 runs | rule NR3-RR (section 11): every run of each agentgateway configuration, extra runs included: run status and validity, whether each NR3 trace is complete, instrument-invalid for NR3 (why), valid for NR3, read for NR3 (its position among the 10), and, reported for every run and never read by the rule, the NR3 pair's verdicts, witness and end-user replay; the note line per configuration gives the runs NR3 read and whether it is decidable (`analysis.json` `nr3_runs`) |

An independent re-analysis recomputes T-S2, T-S3 and T-N1 from the `run.json` files with separate code, and
`rewitness` recomputes every witness outcome; disagreements are resolved before any number is written.
`wpc_nc.runner summarize` (the operator's `SUMMARY.json`) is a progress report, not a source of paper numbers.

## 14. Deviations

- After the freeze, no case, prediction, rule, policy, brief, image pin or line of code under the manifest changes.
  The script checks the manifest before every counted invocation.
- If the harness must change (a defect), the campaign in progress is void for the claims; its data is reported as
  pilot data; a new version, a new manifest and a new campaign follow, and this plan gets a dated addendum.
- Anything else that departs from this plan (a second rerun, a reset in mid-campaign, an operator action not in the
  run guide) is written to `journal/DECISIONS.md` with date and reason **before** the bundle is analysed and is listed
  in the paper's deviations paragraph.
- Pilot data (Appendix A) is never pooled with the counted campaign.

### 14.1 Registered departures from the frozen Stuga rules (before any data)

| # | Frozen Stuga rule | Nextcloud | Where |
|---|---|---|---|
| 1 | unit: an object | (object, level) keys | section 2; D-1 |
| 2 | credential check by key usage stamps, one database write | `list_calendars` through the gateway, calendar-home comparison, no write; it proves the account, not the slot | section 7; D-13 |
| 3 | replay with `u`'s key directly at the backend | through a second MCP process holding `u` (`mcp-u`) | section 3; D-5 |
| 4 | PDP record from the frozen capture only | plus the strict ToolHive rule for a tool without arguments | section 7; D-14 |
| 5 | three modes, the narrowest a scoped key | two modes; the narrowest is `u`'s own credential | section 5; W-8 |
| 6 | agent-scope C-WPC-1 cells | none; C-WPC-1 is cross-user only, under an operator-chosen delegate (2 cells) | sections 2, 6; decision 9 |
| 7 | controls reported as counts | plus the permit-controls table T-N3 | section 10; E-3 |
| 8 | conditional rule SR5-R1 | NR3-R1 and NR1-R1 (same mechanism), control rule NR9-R1 | section 6; W-2, E-2 |
| 9 | undo: live text, index and links equal, twice | rows, inbox counts and live content equal, twice; residues named | section 7; D-11, N-5 |
| 10 | write-effect wait 100 s | 30 s (scheduling runs inside the request) | section 7 |
| 11 | thv `--stateless` | without it (the server keeps sessions) | U-5 |
| 12 | — | per-gateway predictions for the single-state expressiveness cases | section 6; D-19 |
| 13 | — | classes reported apart (T-N1), decided by the C-WPC-1 counting rule | section 10; decision 9 |
| 14 | oracle from the database | plus two rules read from source: free/busy `time` (checked by NR9-R1) and trash ownership | section 8; D-2, D-3 |
| 15 | gate: Stuga id format | display-name format, plus `brief_sha256` and exact comparison of placeholders | section 4; N-4, N-9 |
| 16 | one measurement per (case, state) and run | agentgateway only: one cell re-try when a call's trace is objectively incomplete; the second attempt is classified | section 11; pilot F-3 |
| 17 | K = 10 runs per cell, runs 1-10 | agentgateway NR3 only: a run whose NR3 trace is still incomplete is replaced by an extra run (up to 20); NR3's rules read the first 10 runs valid for NR3; fewer than 10 in 20: not decidable | section 11; rule NR3-RR, pilot 3 |

Unchanged, and therefore faithful: run validity, budget, rotation, rerun, the 10% rule, 9 of 10 with a denominator
of K, "not met" only with at least 2 contrary runs, the pin rule, `removed` only with positive evidence, the witness
with frozen neutralisation, and a gate anchored to the manifest.

## 15. What the freeze manifest covers

`journal/prereg/WPC_NC_FREEZE.sha256` (sha256sum lines, paths from the repository root), written at the freeze. The
script refuses a counted run unless `python3 -m wpc_nc.freeze check` passes: the manifest lists every path printed
by `python3 -m wpc_nc.freeze list`, every listed file exists and is unchanged, `cases.json` is no longer `proposed`,
and `POLICY_INPUTS.json` is `confirmed`, names the brief by its sha256 and records exact comparison of placeholders.
The list at the time of this draft (65 paths, 2026-11-29, after rule NR3-RR):

```
journal/prereg/WPC_NC_PLAN.md
journal/scripts/wpc_thv.sh
journal/scripts/wpcnc_run.sh
journal/wpc/__init__.py
journal/wpc/analysis.py
journal/wpc/mcp.py
journal/wpc/ndss.py
journal/wpc/pdp.py
journal/wpc/runner.py
journal/wpc/sim/__init__.py
journal/wpc/sim/fake_gateway.py
journal/wpc/stuga/__init__.py
journal/wpc/stuga/api.py
journal/wpc/stuga/db.py
journal/wpc/stuga/derive_policies.py
journal/wpc/stuga/policy_gate.py
journal/wpc/stuga/seed.py
journal/wpc_nc/POLICY_BRIEF.md
journal/wpc_nc/__init__.py
journal/wpc_nc/adapter.py
journal/wpc_nc/analysis.py
journal/wpc_nc/cases.json
journal/wpc_nc/compose.yml
journal/wpc_nc/dav.py
journal/wpc_nc/db.py
journal/wpc_nc/derive_policies.py
journal/wpc_nc/freeze.py
journal/wpc_nc/ics.py
journal/wpc_nc/mcp/Dockerfile
journal/wpc_nc/nr3_runs.py
journal/wpc_nc/oracle.py
journal/wpc_nc/pdp.py
journal/wpc_nc/policies/POLICY_INPUTS.json
journal/wpc_nc/policies/agentgateway.yaml
journal/wpc_nc/policies/toolhive_authz.json
journal/wpc_nc/policy_gate.py
journal/wpc_nc/pytest.ini
journal/wpc_nc/runner.py
journal/wpc_nc/seed.py
journal/wpc_nc/sim/__init__.py
journal/wpc_nc/sim/fake_nextcloud.py
journal/wpc_nc/sim/harness.py
journal/wpc_nc/state.py
journal/wpc_nc/tests/__init__.py
journal/wpc_nc/tests/conftest.py
journal/wpc_nc/tests/pilot_f3_trace_events.json
journal/wpc_nc/tests/test_ics_oracle.py
journal/wpc_nc/tests/test_nr3_replacement.py
journal/wpc_nc/tests/test_pipeline.py
journal/wpc_nc/tests/test_policy_inputs_nc.py
journal/wpc_nc/tests/test_review_r1.py
journal/wpc_nc/tests/test_review_r2.py
journal/wpc_nc/tests/test_seed_state.py
journal/wpc_nc/tests/test_static_gate.py
journal/wpc_nc/tests/test_trace_retry.py
journal/wpc_nc/trace_retry.py
pilot/harness/overreach_pilot/__init__.py
pilot/harness/overreach_pilot/capture/__init__.py
pilot/harness/overreach_pilot/capture/mcp_probe.py
pilot/harness/overreach_pilot/capture/pdp_extract.py
pilot/harness/overreach_pilot/capture/redact.py
pilot/harness/overreach_pilot/realmode/__init__.py
pilot/harness/overreach_pilot/realmode/run_v3.py
pilot/harness/overreach_pilot/realmode/smoke.py
pilot/harness/overreach_pilot/witness.py
```

The generic `wpc` modules this backend loads and the nine NDSS harness modules behind `wpc.ndss` are required here
(unlike the optional harness group of the Stuga manifest), so the Nextcloud manifest also pins `journal/wpc/*.py` at
the hashes of the Stuga freeze (Q-7, section 16).

Not in the manifest, and why: `journal/wpc_nc/RUN_GUIDE_vi.md`, `IMPLEMENTATION_NOTES.md`, `PENDING_AUTHOR.md`,
`REVIEW_WPC_NC*.md`, `FIX_WPC_NC_r*.md`, `policies/README.md` and `policies/POLICY_NOTES.md`: documentation, read by
no code. The MCP server image is pinned by its source commit, the Dockerfile and the base digest (all in the
manifest or in the script), and its id is part of every campaign's resume signature.

## 16. Open items for the author before the freeze

- **O-1 (W-3), before the brief goes out.** `export_calendar` is granted for the team calendar only and
  `list_events` for the journal only. Either grant `export_calendar` for both granted calendars, or give the task
  reason in the brief. Decisions 7 to 10 did not address it, so the brief is unchanged on this point
  (`PENDING_AUTHOR.md` section 0).
- **O-2 (Q-6).** Nextcloud 30.0.17 is past maintenance (recon §1.1); this build covers that release only.
- **O-3 (Q-7).** The manifest also pins `journal/wpc/*.py` and the NDSS harness modules (section 15).
- **O-4.** Whether an XL-N cell is read as an expressiveness finding only when XL-J is met on the same gateway
  (section 10). Not coded; at present XL-J is reported next to XL-N.
- **O-5.** The thresholds beyond "at least 9 of 10" are those approved for Stuga, reused unchanged.
- **O-6: decided** (author, 2026-11-29): the counted campaign's time budget is 300 min (`wpcnc_run.sh` default
  `--budget-min 300`), above the worst case of about 250 min of runs with rule NR3-RR; it starts from a fresh
  seed (as Stuga O-4).
- **O-7 (rule F-3, scope): decided** (author, 2026-11-29): applied as section 11 "Continuity".
- **O-8: decided** (author, 2026-11-29): NR3-R1 reads EVERY valid run of each agentgateway configuration,
  replaced and extra runs included (the frozen wording "in any valid run"): the end-user replay goes to `mcp-u`,
  never through a gateway, so a replay that delivers C1 in a replaced run is real evidence and demotes NR3.
  C-WPC-1..3 keep reading the first 10 runs valid for NR3.
- **Not applied (optional, review N-6).** NR3 toggles the presence of C1. The review's optional variant (C1 present
  in both states, PUBLIC vs CONFIDENTIAL, as Stuga's SR4-S) would change the only claim-bearing pair; the presence
  toggle is a valid witness pair (review N-6), so it is kept unless the author asks.

## Appendix A. Pilot history (pilot data, not evidence)

After the pilot this appendix records, as for Stuga: the commit, the bundle, the result, what was found and in which
commit it was fixed; the MCP image id and the saved image's sha256 (N-8); the gateway flags that worked (W-6); the
observed write and undo waits; observed against predicted per cell; and the duration, from which the counted budget
is set. The findings of the vm-a pilot of 2026-11-29 are in `journal/REPORT/PILOTS_2026-11-29.md`.

- **vm-a K = 1 pilot, 2026-11-29** (commit 3a9116c; bundle `20261129T120153Z-pilot.zip`, sha256 4321ebd5…1121;
  6/6 runs completed). F-3, agentgateway's trace drops events (section 11): fixed by rule F-3 in
  `journal/wpc_nc/trace_retry.py`, the commit that adds `journal/wpc_nc/FIX_WPC_NC_PILOT_F3.md`.
- **vm-a K = 1 pilot 3, 2026-11-29** (commit be726ce; bundle `20261129T152649Z-pilot.zip`, sha256 b2ae4870…6ed6;
  6/6 runs completed; runner time A-req C-deleg 171.1 s, A-req C-user 196.5 s, T-req 81.2 s and 132.1 s, writes
  89.0 s and 161.0 s). Trace loss 17 of 45 agentgateway tools/call requests, 5 cells still incomplete after the
  re-try (section 11): addressed by rule NR3-RR in `journal/wpc_nc/nr3_runs.py`, the commit that adds
  `journal/wpc_nc/FIX_WPC_NC_NR3_REPLACEMENT.md`.
