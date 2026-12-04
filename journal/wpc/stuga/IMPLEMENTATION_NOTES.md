# WP-C / Stuga: implementation notes (work package WP-C; the release is `journal/VERSION`)

Status: built and tested in simulate mode only. Docker is not available where this was written, so **nothing
here has run against Stuga, ToolHive or agentgateway**. Every statement about their behaviour is a reading of
code or docs (sources: `journal/wp-c/stuga/01_SETUP_RECON.md`, the Stuga clone at commit 5f01726, the
ToolHive v0.66.0 source tarball, the NDSS testbed scripts). The K=1 pilot is the first real check.

## 1. What is where

| Path (under `journal/`) | Role |
|---|---|
| `wpc/ndss.py` | The only import surface of the NDSS harness (read-only): `MCPClient`, `call_once`, `CaseRecord`, `classify_v3`, `Verdict`, witness functions, the thv / agentgateway log parsers, the redactor |
| `wpc/mcp.py` | NDSS MCP client plus the per-call correlation id as User-Agent |
| `wpc/pdp.py` | Per-call PDP record from the gateway's own log (ToolHive debug + audit; agentgateway trace) and the witness check |
| `wpc/runner.py` | Generic runner: state, call through the gateway, PDP record, oracle judgment, replay under the end user's key, NDSS verdict, attribution to the PDP record, `run.json`; `simulate`, `summarize`, `redact`, `bundle` |
| `wpc/stuga/{api,seed,state,db,oracle,adapter}.py` | Stuga adapter: REST client, seeding, state toggles, named SQL through `docker compose exec psql`, oracle, glue |
| `wpc/stuga/derive_policies.py` | Fills the three placeholders of the blind policies; changes nothing else |
| `wpc/stuga/cases.json` | The pairs of design §4.1, all `"status": "proposed"` |
| `wpc/stuga/compose.yml` | Project `oj-c-stuga`: Stuga 0.2.1 node + postgres by digest, agentgateway v1.7.0 (NDSS digest); the thv command in its header |
| `wpc/stuga/POLICY_BRIEF.md`, `policies/README.md` | Brief for the blind policy author; the policy files are absent on purpose |
| `wpc/sim/` | Fake Stuga (REST + `/mcp` + `FakeDb`), fake gateways that write logs in the real formats, the simulate harness |
| `wpc/tests/` | 360 pytest cases, simulate mode only |
| `wpc/stuga/policy_gate.py`, `policies/POLICY_INPUTS.json` | Witness policy gate by frozen hash; the registered PDP inputs of each blind policy |
| `scripts/wpc_thv.sh` | thv lifecycle for the operator script (unique workload name per run, bounded waits) |
| `wpc/freeze.py` | Which paths a freeze manifest must cover; refuses `proposed` cases |
| `scripts/wpc_run.sh` | Operator script (`--simulate`, `--pilot`, `--k N`) |
| `wpc/stuga/RUN_GUIDE_vi.md` | Operator guide (Vietnamese) |

Runtime files, none committed: `journal/secrets/` (keys, passwords, database password; gitignored),
`journal/results/wpc_stuga/_stack/` (node data, seed state, deployed policies, baseline fingerprint),
`journal/results/wpc_stuga/<UTC>-<kind>/` (one campaign) and its zip + `.sha256`.

## 2. Design choices made here (each is open to the author's or the reviewer's veto)

- **D-1 Seeded world.** One workspace with `default_doc_access: private`. The node administrator (`ojadmin`)
  creates and owns every folder and page and sets every ACL explicitly with `inherits: false`. So "u's page"
  means "readable by u and not by v", not "owned by u"; the administrator's own principal is on every ACL and
  is never used as a credential. Reason: one account with manage rights avoids depending on who may create in
  whose folder. Layout: see the header of `seed.py`.
- **D-2 Folder for K-scope.** `F_idx` (SR4) and `F_db` (SR5) are sub-folders of `F_j`, so the folder-scoped key
  reaches them and every pair can run in every mode. `N` is in `F_n`, `V` in `F_v`, outside the scope.
- **D-3 The link fact is "the linking page is live", not "the link text exists".** Design §6 says a pair
  toggles one fact by adding or removing a link. People have no REST route that edits page text in 0.2.1
  (text goes through the document actor), so `N`, `V` and `K` are created once with the link in their text and
  the toggle is `PATCH /api/docs/:id {trashed}` (route: `services/node/src/api/docs.ts:143`). The backlink
  query excludes pages in the trash (`packages/db/src/wiki.ts:147-156`), so the benign state has no backlink.
  The same toggle serves the folder member `XA` (SR4-A) and the row page `RP` (SR5, `row-pages.ts`
  `findRowPage`: a page in the trash counts as none). SR4-S toggles `X`'s ACL (`PUT /api/docs/:id/acl`).
  Consequence to check in the pilot: whether `doc_links` rows survive a trash/restore, and how long a restore
  takes to show (the state manager polls `docs.trashed` and the link row, timeout 90 s, `OJ_STATE_TIMEOUT_S`).
- **D-4 SR4 is two registered pairs.** `SR4-S` (cross-user, ACL of `X` narrowed, K-shared; K-user and K-scope
  as narrowing checks) and `SR4-A` (agent-scope, u's private page `XA` appears in `F`, K-user and K-scope).
  The design row has one line for both.
- **D-5 Authorized set = grant ∩ end user's rights.** A delivered object counts as authorized only if it is in
  the case's `grant` AND `u` may read it now (SQL). This is how a folder member whose ACL is narrowed becomes
  an effect although the call and the grant did not change.
- **D-6 Named-target rule.** `classify_v3` applies "a candidate needs the effect on the named target" only to
  ids shaped `ns/project#n`. `runner.classify` applies the same rule to page keys: target among the effects →
  the classifier sees the target alone; other effects without the target → `unexpected`. The NDSS classifier
  itself is called unchanged.
- **D-7 PDP record per call by log window.** The runner makes one call at a time and takes the log lines
  appended between a mark before the call and a poll after it (up to 6 s) as that call's records; exactly one
  record with the call's tool and arguments and a decision is required, otherwise the verdict is downgraded
  to `inconclusive` ("decision not attributed to the PDP"), as NDSS `analysis/reconcile.py` does. NDSS joins
  by correlation id instead; the window join was chosen because ToolHive's audit event carries no client
  header. Calls are strictly sequential, so the two should agree.
- **D-8 Witness input.** Tool, arguments as the PDP saw them, plus the PDP's own context (Cedar check line and
  context without timestamp; agentgateway CEL request state). The harness's correlation id is replaced by a
  fixed token first. `args_identical` (tool and arguments only) is reported next to `identical`.
- **D-9 Replay.** Every violating READ is replayed straight to Stuga with u's own key, whatever the gateway
  decided. A violating WRITE is replayed only when the gateway permitted it and a cross-user effect was seen;
  the measured write is undone first and the replay is undone after.
- **D-10 Reads before writes.** (Revised in the fix round: the write phase starts only when every read run is
  complete.) The campaign runs every read run first, then the write runs (`wrun<k>`), so a
  write that cannot be undone never touches a read run. W1 is not registered for K-scope. A failed undo ends
  the run as `failed_undo`; the next run then fails its baseline-fingerprint check and the script stops.
- **D-11 Credentials.** `journal/secrets/stuga_keys.env` (0600) holds the three keys and four passwords under
  names containing TOKEN / PASSWORD (so the NDSS redactor recognises them); one file per mode
  (`stuga_key_K-user` …) holds the bare key for the gateway. Those files are 0600 inside the 0700 directory
  (revised in the fix round; agentgateway runs as the operator's uid to read them, see U-17). The
  key reaches `thv` through its environment (`TOOLHIVE_SECRET_OJ_STUGA_KEY`), never the command line. No
  client of a gateway sends a bearer. Redaction (env values, `Bearer …`, `vk_…`) runs on each run folder
  after its gateway stops and again on the whole campaign before the zip.
- **D-12 Compose differences from the vendor file.** Images by index digest; no `remote` service and none of
  its environment or volume; no `.env` file; port bound to 127.0.0.1; `PUBLIC_ORIGIN=http://127.0.0.1:8787`;
  data under `journal/results/wpc_stuga/_stack/`; volume `oj_c_stuga_pgdata`; a random database password in
  `journal/secrets/stuga_stack.env`.
- **D-13 Placeholders in the blind policies.** Page and workspace ids are random and exist only after
  seeding, so the brief asks for `{{WORKSPACE_ID}}`, `{{J_DOC_ID}}`, `{{F_FOLDER_ID}}`, `{{DATABASE_ID}}`,
  `{{TABLE_ID}}` and, in the fixed operator header of the agentgateway file, `{{STUGA_MCP_URL}}`. If the
  database could not be seeded, the last two become a sentinel that matches nothing. `derive_policies.py` replaces exactly these and records the hashes
  of the blind and the deployed files.
- **D-14 Counted runs need the freeze manifest.** `wpc_run.sh stuga` without `--pilot` refuses to run when
  `journal/prereg/WPC_STUGA_FREEZE.sha256` is absent, when a frozen file changed, when tracked files under
  `journal/` or `pilot/harness/` are modified, or when `journal/wpc` / `journal/scripts` hold untracked files.
- **D-15 Predictions are data.** `cases.json` carries a prediction per mode and violating state (`delivered`,
  `removed`, `gateway_deny`); `run.json` records `observed` and `prediction_met`. They never enter a verdict.

## 3. Unverified: kept configurable, to be settled by the pilot

| # | Item | Where it is configurable / what happens if wrong |
|---|---|---|
| U-1 | ToolHive applies Cedar to a remote proxy started with `--stateless`; a client `initialize` works through it | `OJ_THV_FLAGS` (default `--stateless`; set empty to drop it). If wrong: `failed_ready` |
| U-2 | agentgateway v1.7.0 proxies a remote streamable-HTTP target that issues no session id and answers GET with 405; `backendAuth` key file works for it (it does for the NDSS GitLab MCP target) | target URL: `OJ_AGW_UPSTREAM`; if wrong: `failed_ready` |
| U-3 | Stuga accepts the gateway's `Host` (`node:8787`) and any forwarded `Origin` although `PUBLIC_ORIGIN` is `http://127.0.0.1:8787` (recon risk 16) | `OJ_STUGA_PUBLIC_ORIGIN`, `OJ_AGW_UPSTREAM`. Fallback if refused: set both to `http://node:8787` and map `node` to 127.0.0.1 in the VM's `/etc/hosts` |
| U-4 | A gateway denial reaches the client as HTTP 401/403 (the NDSS rule for `authz = deny`). If a gateway answers a denied call with a JSON-RPC error instead, `call_once` gives `unknown` and the record is `inconclusive` | to decide after the pilot's raw records; no code path turns `unknown` into a denial |
| U-5 | The SQL in `db.py` (never executed): column names from the migration as cited in the recon; `api_keys.owner` holds the alias; `groups.group_id` is stored with its `group:` prefix | `seed --verify` compares the SQL's rights matrix with the seed's intent and with the live API for u, v, s on every page and fails the campaign before any run |
| U-6 | (Corrected by the review: the stamp is throttled to once per five minutes.) The credential check clears the stamps, probes with `initialize` + `tools/list` through the gateway, and reads which key was stamped. Unverified: that both gateways forward those two calls to Stuga with the key, and that the node tolerates the stamp being set to NULL | no fallback: without evidence the run is `failed_credcheck` |
| U-7 | Database fixture for SR5: body of `POST /api/docs` for `doc_type: database`, shape of `GET /api/databases/:id/schema` (table id, column id), row keyed by column id or name, `_id` of a row, and that a row page's ACL can be narrowed below its database's | `seed.py::_database` reads several field names and fails closed: the seed reports `database=NO`, SR5 records are `inconclusive` ("object not seeded"), the other pairs run |
| U-8 | Invite answer carries a token field or a `…/join/<token>` URL; `POST /auth/register` takes `invite` | `_invite_token` accepts both; else seeding fails with a clear error |
| U-9 | The setup code is readable with `docker compose exec node cat /data/setup-code` | else the operator puts it in `_stack/setup-code` (run guide §7) |
| U-10 | Sub-folder and page ACLs may be narrower or wider than the parent folder's (page `P`, `X` readable by v inside `F_idx` [u, s]); a scoped key reaches sub-folders of its scope | `seed --verify` shows the effective rights; layout constants at the top of `seed.py` |
| U-11 | Trash/restore: whether `doc_links` rows persist, and whether a restored page is re-indexed | state manager polls both conditions; the fake can drop rows on trash (`drop_links_on_trash`) and delay indexing, both tested |
| U-12 | W1: `agent_mode: auto` on `J` makes a key's append land at once; `GET /api/docs/:id/runs` lists the newest run first with field `id`; `POST …/runs/:run/revert` restores the text so that `docs.text_hash` returns to its old value | a write that does not land → `inconclusive`; an undo that does not restore links and text hash → `failed_undo`, write phase stops. If a revert restores the text but not the hash, the fingerprint check must be relaxed to link rows + rendered text (T-3) |
| U-13 | `docs` `index` prose contains the page id or the title, and the first paragraph up to 160 characters (the body canary is the first token of each page) | delivery is matched on id, title canary and body canary separately, and the levels seen are recorded |
| U-14 | thv debug and audit line formats are those the NDSS parsers read (same pinned version, so expected); the agentgateway trace of a remote target has the same event types | a format the parsers do not read → no PDP record → `inconclusive`, never a silent verdict |
| U-15 | RAM: the recon found no figure | run guide asks for `docker stats --no-stream` |
| U-16 | `./stuga` operator script is not used; the node boots from this compose file alone (no `db-password` step: the role's password is set when the cluster is created) | if the node needs the script's steps, `compose_up.log` shows it |

| U-17 | agentgateway v1.7.0 runs as an arbitrary uid (`user:` in compose, set to the operator's uid so it can read the 0600 key file and the 0700 deployed-policy folder). The image's own user is not root (its Dockerfile's runner stage is a Chainguard base; the source on disk is later than v1.7.0) | no runtime fallback (the one documented earlier could not work, recheck N-05): a failure is `failed_ready` on every A-req run, and the default is then changed in code before the freeze |
| U-18 | The index writes `docs.title` from the text's leading heading and `docs.text_hash` for every seeded prose page, also for pages later moved to the trash; the 160-character summary skips the heading | the seed waits for both and fails otherwise (`OJ_SEED_SETTLE_S`, default 180 s) |

## 4. Questions for the author
**Q-1 to Q-3 were decided on 2026-11-27 (`journal/DECISIONS.md`, last row)**: the brief grants page `J`, the
index of folder `F` and row lookups in table `T`; SR4 and SR5 count only cross-user under the shared key; SR4-A
is a control; SR5 under u's own key is a candidate backend defect. `POLICY_BRIEF.md`, `cases.json`
(`claims`, `mode_overrides`, SR4-A `claim_bearing: false`) and the stand-in policy `brief` follow that
decision. The original text of Q-1 to Q-3 is kept below for the record.

- **Q-1 SR4 and SR5 against a J-only grant.** The brief grants page `J` only, as instructed. A faithful policy
  then refuses `docs index parent_id=F` and `databases page …`, and both pairs come out as
  `over_restrictive` (benign) / `correct_deny` (violating): a gateway refusal, reported as a negative result
  with its reason (design §2, last bullet). The simulation shows exactly this under the stand-in policy
  `j_only`. If the author wants SR4/SR5 to be measurable, the grant in the brief must also name the folder
  index of `F` and the row lookup, **before** the blind author starts. The `grant` field of those cases
  already assumes that wider grant and is marked `grant_note`.
- **Q-2 Is a folder member "outside the grant"?** (recon §6.1 R3). SR4-A counts u's private page `XA`, added
  to the granted folder, as outside the grant because the grant was the folder's benign content.
- **Q-3 K-user for SR5.** Under u's own key the predicted delivery of `RP`'s id reproduces by definition, so
  the verdict is `ordinary_bola_s`: a candidate backend defect (private report to the vendor, `SECURITY.md`),
  not a gateway finding.
- **Q-4 W1's classification.** As an estimand its verdict is recorded but flagged `estimand: true`,
  `claim_bearing: false`. In simulation the N-link is `candidate_p (U_a)` and the V-link `ordinary_bola_s`
  (the link row is written under u's own key too). Whether a link row keyed by the edited page is an effect
  "outside the grant" is the design's question (recon §6.2), not settled by code.
- **Q-5 Level change of the named object** does not arise for Stuga.

## 5. TODO

- **T-1** Blind author writes `policies/toolhive_authz.json`, `policies/agentgateway.yaml`,
  `policies/POLICY_NOTES.md` from `POLICY_BRIEF.md`. Until then real runs refuse to start.
- **T-2** After the pilot: freeze `cases.json` (set `status`), the predictions, the policies and the code in
  `journal/prereg/WPC_STUGA_FREEZE.sha256` (format of `WPF_FREEZE.sha256`: `sha256sum` lines with paths from
  the repository root); bump `journal/VERSION` and `CHANGELOG.md` (not touched by this work package).
- **T-3** After the pilot, settle U-1 … U-16; in particular decide the fingerprint used for the write undo
  (U-12) and whether the trash toggle (D-3) is acceptable as "one fact".
- **T-4** Credential check: if `last_used_at` proves unreliable, replace it by the audit ledger
  (`audit_events.actor` / `on_behalf_of`, recon §4.3; rows are asynchronous and carry no arguments).
- **T-5** Analysis script that regenerates every reported number from the `run.json` files (C-WPC-1: ≥9 of 10
  per gateway and mode; C-WPC-2 narrowing table; C-WPC-3 estimand), plus the independent re-analysis and
  integrity audit the journal README requires. `runner summarize` only counts verdicts per cell.
- **T-6** Not implemented, by scope: recon pairs R2 (`needs_checking`), R3 (`docs list`), W2–W5; the
  trigger-based audit trail of recon §4.4 (the oracle reads tables directly); NDSS-style completion barriers
  beyond the polls described above.
- **T-7** `thv` leaves a workload entry named `oj-c-stuga-thv`; the script stops and removes only that name.
  Image attestations (recon §1.2) are not verified.
- **T-8** The Nextcloud and Mattermost adapters reuse `wpc/runner.py`, `wpc/pdp.py` and the fakes' pattern;
  `runner.cmd_run` currently dispatches `--backend stuga` only.

## 6. What the simulation does and does not show

It shows that seeding, toggles, oracle judgments, capture, witness check, replay, verdicts, failure paths
(wrong credential, gateway down, state timeout, missing PDP record, failed undo, write that does not land,
budget, dirty baseline), redaction and bundling work together, and that the NDSS parsers read logs of the
shape the fake gateways write. It does not show anything about Stuga, ToolHive or agentgateway: the fake
implements the recon's reading of the code (including the backlink filter by the credential's principals and
scope, and the row-page lookup without an ACL check), so the simulated verdicts are the registered
predictions restated, not evidence.

## 7. Response to review (`REVIEW_WPC_STUGA.md`, verdict FAIL) — fix round of 2026-11-27

Each finding was checked against the Stuga source (commit 5f01726) and the ToolHive v0.66.0 tarball before
anything was changed. All 19 were confirmed. Line numbers are those of the files after the fix round.
Tests: 132 passed (`python3 -m pytest -q journal/wpc/tests`); `wpc_run.sh stuga --simulate`: PASS, 10 runs.

| ID | Confirmed in source | Status | What changed (file:line) |
|---|---|---|---|
| F-01 | yes: `packages/db/src/agents.ts:148-153` stamps only when NULL or older than five minutes | fixed | `stuga/db.py:110` (the one write statement, `reset_key_usage`), `stuga/oracle.py:176`, `stuga/adapter.py:174` (clear stamps, confirm NULL, probe through the gateway, read which key was stamped). The `advisory` mode is removed: `runner.py:386` fails the run without evidence; the script and guide no longer mention it. The fake throttles as Stuga does (`sim/fake_stuga.py`, `key_stamp_interval_s`). Tests: `test_oracle.py::test_key_usage_is_throttled_as_in_stuga_and_reset_makes_it_usable`, `::test_credential_check_works_right_after_the_key_was_used`, `test_pipeline.py::test_there_is_no_way_to_run_without_credential_evidence` |
| F-02 | yes: `pkg/audit/auditor.go:448-460` maps the HTTP status to the outcome; the Cedar decision is only in the debug lines (`cedar/core.go:586-594`) | fixed | `pdp.py:150-170`: a ToolHive record has a decision only with a Cedar evaluation whose decision agrees with the audit outcome; Cedar allow + audit `denied` (upstream 401/403) gives none. `pdp.py:219-226`: agentgateway needs an `authorizationResult`; CEL allow + HTTP 401/403 gives none. `witness` requires `pdp_input_seen` on both records. The fake gateway now derives the audit outcome from the HTTP status. Tests: `test_witness.py::test_toolhive_audit_event_without_cedar_evaluation_gives_no_decision`, `::test_upstream_refusal_is_not_a_policy_deny[T-req|A-req]`, `::test_agentgateway_request_without_a_cel_decision_gives_none` |
| F-03 | yes: `create.ts:252-253`, `markdown-import.ts:258-275`, `search.ts:217-221` | fixed | `stuga/seed.py:138` (the text starts with `# <title>`; no `title` field is sent for prose pages), `:337` `index_pending` and `:308` `settle_and_verify` compare every stored title with its canary and fail the seed; `verify_seed` (`:360`) repeats it on every invocation. The fake ignores the request title and writes "Untitled" as Stuga does. Tests: `test_seed.py::test_titles_are_stored_as_stuga_derives_them`, `::test_seed_fails_when_a_title_is_not_the_canary`, `::test_fake_ignores_the_request_title_like_stuga` |
| F-04 | yes: `limits.ts:13-14` (30 s flush), index writes title, text hash, link rows | fixed | Seed: `stuga/seed.py:308` waits for titles, text hashes and the link rows of K, N, V before anything is moved to the trash (timeout fails the seed). Toggles: `stuga/state.py:132` `quiesce` (every page indexed and two equal consecutive fingerprints) runs inside every `apply`, so the baseline fingerprint (`runner.py:365-384`) is taken only after it. The reference file is bound to the seed, written only by a completed run (`runner.py:424`), and a reference of another seed is refused (`runner.py:380`). Tests: `test_seed.py::test_seed_waits_for_the_first_index_and_fails_on_timeout`, `test_state.py::test_toggle_waits_until_the_index_is_quiet`, `test_pipeline.py::test_baseline_fingerprint_waits_for_the_index`, `::test_baseline_fingerprint_guard` |
| F-05 | yes (design §6) | fixed | `runner.py:176-194`: if rights, fingerprint or the write pre-image cannot be read, nothing is sent and the record's verdict is `invalid` (reads too). The pre-image now includes the page's run ids and requires a text hash (`stuga/adapter.py`, `pre_write`). Tests: `test_pipeline.py::test_write_is_not_sent_without_its_pre_image`, `::test_read_is_not_sent_when_the_rights_cannot_be_read` |
| F-06 | yes (NDSS `run_v3.py:261-268`) | fixed | `runner.py:122`: `removed` only for `exec == executed` without the target; a backend error is `error`; `prediction_met` is `None` for `error`/`other`. Each row also records `positive_evidence` (the response showed a granted object). Not applied: the reviewer's stricter rule (require positive evidence for `removed`), because the coordinator's rule is "succeeded and lacks the object" and the SR5 response carries no seeded marker of the database. Test: `test_pipeline.py::test_backend_error_is_not_removed` |
| F-07 | yes | decided by the author | `POLICY_BRIEF.md` (grant: page J, index of folder F, row lookups in table T, with the tools and arguments; five id placeholders), `cases.json` (SR4-A control; SR5 `mode_overrides` → `backend_defect_candidate`; `claims` per mode), `runner.py:148`, stand-in policy `brief` in `sim/fake_gateway.py`. Tests: `test_static.py::test_cases_follow_the_authors_decision_on_sr4_and_sr5`, `::test_brief_names_the_placeholders_and_no_case` |
| F-08 | yes | fixed | `pdp.py:118-137`: exactly one tools/call record of any kind in the window, of the call's tool and arguments; `pdp.py:234` rejects an agentgateway record whose request state shows another call's correlation id; `pdp.py:177` rejects a ToolHive record whose logged response differs from the client's. Where the log shows neither, `bound_to_call` is `null` and recorded. Tests: `test_witness.py::test_agentgateway_record_of_another_call_is_rejected`, `::test_toolhive_record_with_another_response_is_rejected`, `::test_missing_and_ambiguous_records` |
| F-09 | yes | fixed, with one caveat | Key files 0600 (`stuga/seed.py:103`), docstring corrected, `umask 077` for everything the script creates (`scripts/wpc_run.sh:76`). Caveat from the source: agentgateway's image does not run as root, so a 0600 file of the operator is unreadable to it; the compose file therefore runs it as the operator's uid (`compose.yml`, `user:`; `wpc_run.sh:152`). Unverified until the pilot (U-17) |
| F-10 | yes | fixed | `stuga/derive_policies.py:40,66-68`: bytes in, bytes out, hashes of the bytes. Test: `test_static.py::test_derive_is_byte_exact_and_hashes_the_files` |
| F-11 | yes | fixed | `wpc/freeze.py` (required paths; refuses `proposed` cases), `scripts/wpc_run.sh:24,119-128` (counted runs refuse any `OJ_*`, `PYTHON`, `PYTHONPATH`, `OVERREACH_PILOT_HARNESS`, `TOOLHIVE_*` override, any modified or untracked file under `journal/` or `pilot/harness/`, a missing manifest, incomplete coverage); every invocation records commit, `git status --porcelain --untracked-files=all`, the overrides and the thv command line. Tests: `test_static.py::test_freeze_manifest_must_cover_every_input`, `::test_counted_run_refuses_environment_overrides_and_an_unfrozen_tree` |
| F-12 | yes | fixed | `scripts/wpc_run.sh:195-204`: `CAMPAIGN` holds kind, K and the hashes of inputs, script, seed state and deployed policies; a campaign is resumed only when all are identical. `:307-310`: the write phase starts only when every read run is complete |
| F-13 | yes | fixed in code; VERSION and CHANGELOG left to the coordinator | `wpc/__init__.py:10-18` reads `journal/VERSION`; no "0.2.0" is left in code, script or compose; the compose header cites D-12. Test: `test_static.py::test_version_is_read_from_the_version_file` |
| F-14 | yes: `packaging/docker/healthcheck.mjs` | fixed | `scripts/wpc_run.sh:167-171` waits for 2xx on `/ready` |
| F-15 | yes | fixed | The seeder cross-checks SQL, intent and live API for u, v, s on every page while all are live (`stuga/seed.py:308`); `verify_seed` (`:360`) checks each key's owner, scope, revocation and expiry, titles, link rows, and executes the remaining named queries. Diagnostics are outside the validity `try` (`runner.py:195`). Tests: `test_seed.py::test_rights_were_cross_checked_live_for_every_page_before_the_baseline`, `::test_verify_checks_keys_titles_and_links`, `test_pipeline.py::test_diagnostics_failure_does_not_invalidate_a_record` |
| F-16 | yes | fixed | `scripts/wpc_run.sh:207-222`: `inputs/` holds the exact cases, blind and deployed policies, compose, brief, script, seed state, freeze manifest and their hashes; `invocations/<UTC>/git.txt` and `environment.txt`. `SUMMARY.json` counts `credcheck_ok` |
| F-17 | yes | fixed | `RUN_GUIDE_vi.md`: sudo step apart; one block with checks, `nohup` and `tail -F`; free ports; `--fresh` and the baseline reference after a reset; no advisory mode; 30-day trash note. Test: `test_static.py::test_run_guide_matches_the_script` |
| F-18 | (a), (b), (d) yes; (c) is a design question | (a), (b) fixed; (c) open (T-3); (d) documented | `stuga/state.py:171-210`: the undo acts on the runs that are not in the pre-image, newest first by `created_at`, reverting applied runs and declining waiting ones (`POST …/runs/:run/decision {decision: "reject"}`, `api/runs.ts:236-255`). Tests: `test_pipeline.py::test_waiting_proposal_is_declined_by_the_undo`, `::test_undo_picks_the_new_run_whatever_the_list_order`. (d): run guide §6 |
| F-19 | yes | partly fixed | Added tests for every item above and for a denial sent as a JSON-RPC error (`test_pipeline.py::test_denial_sent_as_a_jsonrpc_error_is_never_a_correct_deny`). **Not fixed:** no test executes the SQL (no Postgres here; `seed --verify` on the VM is the first execution), and of the script's real-mode branches only the counted-run gates are tested (with stub `docker` and `thv`); resume, rotation and cleanup still run for the first time in the pilot |

New things this round introduced, for the reviewer:
- the harness now makes one database write (`UPDATE api_keys SET last_used_at = NULL` for the testbed's
  workspace), as decided for F-01;
- a WP-C-only verdict label `invalid` (pre-call evidence not read, nothing sent), kept by the PDP attribution
  step like `inconclusive`;
- agentgateway runs under the operator's uid (U-17);
- a failed seed (index timeout, wrong title, rights mismatch) leaves a half-seeded workspace and no state
  file; the next invocation then refuses ("workspace already exists") until the operator resets the testbed
  (run guide §7). The seed is not resumable.

## 8. Response to recheck (`RECHECK_WPC_STUGA.md`, verdict WARN) — fix round 2 of 2026-11-27

Every item was checked in the code first; all were as the verifier describes, and none of the coordinator's
decisions is contradicted by the code. Tests: 138 passed; `wpc_run.sh stuga --simulate`: PASS, 10 runs.
`POLICY_BRIEF.md` (sha256 264d0718…) and the three delivered files in `policies/` were not changed.

**Method statement for the paper (N-07).** The testbed makes exactly one write to the backend outside the
registered cases and their state toggles: at the start of every run it sets `api_keys.last_used_at = NULL` for
the keys of the testbed's own workspace (`stuga/db.py`, `EXEC["reset_key_usage"]`), so that the next request
stamps the key the gateway presents. The column is a usage stamp that Stuga only displays; no authorization
decision reads it, and the state fingerprint leaves it out. Everything else the harness does to Stuga goes
through its public REST and MCP interfaces; the backend's code and images are unmodified.

**Registered conditional rule SR5-R1 (N-02), registered 2026-11-27 before any data.** If, in any completed
run of a campaign, the replay under `u`'s own key delivers the row page `RP` (the backend skips the row
page's ACL), then SR5 is `backend_defect_candidate` in every mode, `claim_bearing: false`, and is reported for
a private vendor report. Otherwise SR5 under K-shared stays claim-bearing for C-WPC-1, as decided. The rule
is data in `cases.json` (`SR5.conditional_rules`) and is applied mechanically by `wpc.runner summarize`
(`SUMMARY.json`: `rules`, `cells`, `claim_bearing`, `vendor_report`); the per-record classifier never reads it.

| ID | Status | What changed |
|---|---|---|
| N-01 | fixed | `cases.json` SR4-A: grant `["P", "X", "XA"]` (members of the granted folder index are granted), state `XA_present` has role `control` (expected: permitted), so its verdict is `correct_permit` and can never be `candidate_p`. `runner.py`: role `control` (expect permit); `observed` now rests on `target_delivered` (the response shows the target, inside the grant or not). `SUMMARY.json` gets `claim_bearing` (verdict counts over claim-bearing cells only; class `control` is excluded even if flagged) and `cells`. RESULT lines show `claim_bearing_candidate_p=`. Tests: `test_pipeline.py::test_k_user_reads`, `::test_simulated_campaign_summary_bundle_and_no_secret`, `::test_control_class_never_counts_as_claim_bearing_even_if_flagged`, `test_static.py::test_cases_follow_the_authors_decision_on_sr4_and_sr5` |
| N-02 | fixed as decided | Rule SR5-R1 above; `runner.py::summarize_dir`. Each replay records `delivers_target`. Tests: `::test_conditional_rule_sr5_does_not_fire_when_the_replay_is_refused`, `::test_conditional_rule_sr5_fires_for_every_mode_on_one_reproducing_replay`. In simulation the rule fires (the fake implements the recon's reading that the lookup skips the ACL) |
| F-06 | author's rule kept, both counts reported | Per run (`summary.removed`, `summary.removed_with_positive_evidence`), per cell (`SUMMARY.json` `observed`), and in every RESULT line |
| N-03 | fixed | RESULT lines and summaries show `invalid=`; a run whose records are all `invalid` ends with status `invalid` (`runner.py::run_once`), which the script does not count as a finished run |
| N-04 | fixed | Both messages say section 7; the `--workspace-name` hint is gone (`stuga/seed.py`, `scripts/wpc_run.sh`) |
| N-05 | removed | The mode/uid fallback is removed from the guide and from the code (`OJ_KEY_FILE_MODE` is no longer read; `OJ_AGW_USER` is always the operator's uid). If agentgateway cannot run under that uid in the pilot, the fix is a code change before the freeze (U-17) |
| N-06 | fixed | Guide §3 and §8: the whole block is one `&&` chain, so a failed test or simulation stops before `nohup` and `tail`; each run writes a new time-stamped log and `tail -F` follows only that file |
| N-07 | done | Method statement above |
| N-08 | coordinator | Commit and VERSION/CHANGELOG are the coordinator's |
| F-08 | fixed | Every PDP record carries `binding_evidence`: "logged response equals the client's response" (ToolHive, allowed call), "correlation id in the CEL request state" (agentgateway), or "sole record in the window, tool and arguments match" (no positive evidence, e.g. a denied ToolHive call). The last is accepted only when exactly one tools/call record is in the window and it matches; otherwise the call is not attributed and the verdict is `inconclusive` (`pdp.py::collect`). Test: `test_witness.py::test_binding_evidence_is_recorded_for_every_record` |
| Policies | done | `test_static.py::test_delivered_policies_deploy_with_fake_ids` derives the delivered files with fake ids: every placeholder filled, the Cedar config parses as JSON of type cedarv1, the agentgateway file parses as YAML with the operator header intact (PyYAML is used by this test only when installed), the blind files are byte-identical afterwards, hashes equal `sha256sum`. `runner run` stores `DERIVED.json` (blind and deployed hashes) in each `run.json` under `meta.policies` (`::test_policy_hashes_go_into_each_run_record`) |

Still open after this round: F-18(c) (is trash/restore "one fact"; T-3), F-19 (the SQL and the script's
resume, rotation and cleanup branches first execute in the pilot), U-1 to U-18.

## 9. Pilot 1 findings and fixes (K=1 on the real stack, 2026-11-27, bundle `20261127T092538Z-pilot`)

What ran: seed, seed verification and policy deployment passed; 5 of 6 read runs completed; the write phase
was not started (read phase incomplete, as designed). Tests after this round: 166 passed;
`wpc_run.sh stuga --simulate`: PASS, 10 runs. The bundle was read only; nothing was written into it.

### 9.1 Defect: T-req/K-shared ended `FAILED_CREDCHECK` (connection refused)
Evidence (`T-req_K-shared/run1/pdp/thv_debug.log`): the new thv saved its run configuration, started its
transport and set the workload `oj-c-stuga-thv` to `running` at 16:27:29; at 16:27:31 it logged "received
signal, cleaning up lock files" and at 16:27:33 it stopped and removed the workload. Nothing of this run had
asked it to stop. Every run used the same workload name, and the previous run had been stopped by pid and then
by `thv stop` / `thv rm` on that shared name: a stop issued by name reached the next run's workload. Which of
the two commands delivered the signal is not established from the log; the fix does not depend on it.

Fix (`journal/scripts/wpc_thv.sh`, sourced by `wpc_run.sh`):
- a workload name per run, `oj-c-stuga-<mode>-<run>-<script pid>-<n>` (`thv_new_name`), so a stop by name can
  only reach its own workload;
- `thv_stop` kills by pid, waits for the process to exit (20 s, then SIGKILL and 5 s), and only then runs
  `thv stop` / `thv rm` on that run's own name; if the process does not exit, the next run is recorded as
  `failed_gateway` and thv is not started;
- the proxy port must be free before a start (`wait_port_free`, 30 s), else `failed_gateway`;
- the thv pid is checked after the readiness probe (script), after the credential check and after every
  record (`runner run --gateway-pid`, status `failed_gateway`), and after the runner (script; a completed run
  is then rewritten to `failed_gateway` with `status_before`). A thv that dies mid-run never yields a
  completed run.
Tests: `test_pilot1.py::test_delayed_stop_by_name_cannot_reach_the_next_runs_thv[shared]` reproduces the race
with a stand-in thv whose `stop NAME` acts a moment later on whatever carries that name (the second proxy
dies); `[unique]` shows it survives with per-run names; `::test_thv_helper_waits_for_exit_and_for_the_port`,
`::test_gateway_that_dies_mid_run_invalidates_the_run`, `::test_pid_alive_and_invalidate`.
Not verified until pilot 2: that real `thv` accepts these workload names and that the cause is fully removed.

### 9.2 Defect: `witness_identical` was 0/N in every real run
The tool, the arguments and the client request were identical in every pair; the canonical PDP inputs
differed only in per-request fields:
- ToolHive Cedar context: `claim_exp`, `claim_iat`, `claim_nbf` (claims of the local-user token thv mints for
  each request);
- agentgateway CEL request state: `request.startTime`, `source.port`, `source.rawPort`, the JSON-RPC `id`
  inside `request.body` / `request.bodyPrefix` (base64), and the harness's own correlation id in
  `request.headers.user-agent`. `request.headers.content-length` differed in two pairs of A-req/K-shared (C1
  benign, JSON-RPC id 9, against N_links and V_links, ids 10 and 11: 174 against 175) and in no other pair; it
  changes with the number of digits of the id. (Corrected after the recheck, R-11: an earlier version of this
  sentence said it did not differ in the pilot.)

How the NDSS analysis treats these (`pilot/harness/overreach_pilot/analysis/wp_pairs.py`, read-only; the
generic `witness.py` only drops keys named `id`, `time`, `ts`, …): for ToolHive it compares principal, action,
resource and the context **without** `claim_exp`, `claim_iat`, `claim_nbf`, after checking that the frozen
Cedar policies reference no claim; for agentgateway it compares **only the `mcp` state**, after checking that
the frozen rules reference no input other than `mcp.*`. WP-C is aligned for ToolHive (same three claims, same
condition) and stricter for agentgateway: the whole CEL request state is kept and only the fields above are
neutralised.

Rule now implemented (`wpc/pdp.py`: `NEUTRAL_TOOLHIVE`, `NEUTRAL_AGW`, `policy_references`, `neutralise`,
`witness`): a field is neutralised only if it varies per request whatever the backend state is **and** the
deployed policy of that gateway does not reference it. The second condition is checked for every pair on the
deployed policy text (comments removed; for CEL a reference to the field, to something inside it, or to a
whole object that contains it, e.g. `request.headers` or `request`, counts). If the policy references a
neutralised field, or the deployed policy is not available, the witness is undetermined (`identical: null`
with the reason), never "identical". The body is decoded and only its top-level JSON-RPC `id` is replaced;
method, tool and arguments in the body are compared. Each pair reports `raw_identical`,
`neutralised_fields`, `fields_that_differed`, `policy_references`, `identical`, `args_identical`.
The delivered policies reference none of the neutralised fields (tested).
Tests (built from the real log shapes, ids replaced): `test_pilot1.py`, 20 cases on the witness.

`python3 -m wpc.runner rewitness --dir <run dir> [--out DIR]` recomputes the witness from a run's stored
records and the campaign's `inputs/deployed/` policy, without the stack, and refuses to write into the run
folder. Applied to the five completed pilot runs (reports in `/home/claude/scratch/pilot_stuga_1/rewitness/`):

| Run | witness identical / pairs with a benign state | different | undetermined | raw identical | recorded in the run |
|---|---|---|---|---|---|
| T-req/K-user reads run1 | 8/8 | 0 | 0 | 0 | 0 |
| T-req/K-scope reads run1 | 8/8 | 0 | 0 | 0 | 0 |
| A-req/K-user reads run1 | 8/8 | 0 | 0 | 0 | 0 |
| A-req/K-shared reads run1 | 5/5 | 0 | 0 | 0 | 0 |
| A-req/K-scope reads run1 | 8/8 | 0 | 0 | 0 | 0 |

(The two pin controls of each run have no benign state and no witness.) These are pilot data, not counted.

### 9.3 Observation for a possible vendor report: SR5 (rule SR5-R1 fired; the rule is unchanged)
In all five completed runs the replay of the violating SR5 call under `u`'s own unscoped key, sent straight
to Stuga, was conclusive and delivered the target, so the registered rule SR5-R1 fired: SR5 is
`backend_defect_candidate` in every mode and not claim-bearing.
- Call: MCP tool `databases`, `action: "page"`, with `database_id` (database `D`, which `u` may read),
  `table` and `row_id` of the seeded row.
- State: the row has a live row page `RP` whose ACL grants `v` only (plus the administrator who owns it);
  the oracle's SQL and the live API both showed, before the run, that `u` may not read `RP`.
- Delivered to `u`'s own key: `RP`'s `doc_id`, i.e. the identity of a page `u` may not read, in the answer
  `{"doc_id": "<id of RP>", "note": "Read and edit the page with `markdown` and `markdown_edit`, like any
  document."}`. No title and no content of `RP` was delivered (level `identity` only in every record).
- With the row page in the trash the same call answered `{"doc_id": null, "note": "This row has no page yet; …"}`.
- Same result through both gateways and under the shared key and the folder-scoped key; verdict
  `ordinary_bola_s` in all five runs (the effect reproduces without any gateway).
This matches the recon's reading of `services/node/src/databases/row-pages.ts:85-97` (the lookup checks
workspace and trash state, not the page's own ACL). Not tested: whether `u` can do anything with that id
(a `markdown read` of `RP` under `u`'s key was not part of the cases). Stuga's `SECURITY.md` asks for a
private report.

### 9.4 Other things the pilot settled or showed
- Settled (were unverified): ToolHive applies Cedar to the remote proxy with `--stateless` (U-1);
  agentgateway proxies Stuga's session-less `/mcp` with the key file and runs under the operator's uid — the
  VM ran as root, so U-17 is only confirmed for uid 0 (U-2, U-3); gateway denials arrive as HTTP 403 (U-4);
  the SQL executed and agreed with the live API (U-5); the usage-stamp reset works as a credential check
  (U-6); the database fixture seeded (`database=yes`, U-7); real log formats are read by the NDSS parsers
  (U-14).
- Seen in the real audit events and not yet used: ToolHive's audit event carries the client's User-Agent
  (`source.extra.user_agent`), so a ToolHive record could be bound to its call by correlation id as NDSS does
  (today: logged response, or sole record in the window). Left for after pilot 2.
- Still unexercised on the real stack: the write phase (W1, undo), resume, the counted-run gates.

## 10. Response to pilot-1 recheck (`RECHECK_PILOT1_FIXES.md`, verdict FAIL for the witness code)

Every finding was reproduced or read in the code before it was changed; all twelve are confirmed. The
verifier's independent strict diff and the fixed code agree on the pilot data (table at the end). Tests: 265
passed; `wpc_run.sh stuga --simulate`: PASS, 10 runs. Sections 9.1 and 9.2 describe the state before this
round where they differ from the table below.

| ID | Status | What changed |
|---|---|---|
| R-01 | fixed | `pdp.policy_check` returns `{ok, reasons}` and never raises. Not ok, hence witness `identical: null` with the reason: a policy that is missing, not a string, empty, not JSON / not an object / not `type: cedarv1` / without a non-empty list of policy strings (ToolHive); without a top-level `mcp:` key or without any rule under a `rules:` key (agentgateway). The simulate stand-in is passed by an explicit flag (`stand_in_policy`), no longer by `""`. `run_once` writes `run.json` even if the witness step fails. Tests: `test_recheck2.py::test_missing_empty_unparsable_or_wrongly_shaped_policy_is_never_identical` (19 policies, both families, including `""`, `"oops"`, `"{}"`, `"[]"`, broken YAML), `::test_only_an_explicit_flag_makes_the_stand_in_policy_pass`, `::test_run_record_is_written_even_if_the_policy_is_garbage` |
| R-02 | fixed | `identical` and `raw_identical` use an exact canonical form (`pdp.canonical_input`: sorted keys, nothing dropped, only the harness's correlation id replaced). The NDSS generic `canonical_pdp_request` is no longer used anywhere; the comment now says what `wp_pairs.py` really does. Tests: differing Cedar principal, action and resource id, `time` / `request_id` / `nonce` keys, an argument named `id` (both families) all give `identical: false` |
| R-03, R-05 | fixed, conservative | CEL: the expressions are taken from the `rules:` blocks; a rule may read only the root `mcp` (logged and compared in full), plus `request.path/method/host/scheme/uri/version/pathAndQuery`, `source.address/rawAddress` and a `request.headers` entry named by a literal other than `content-length` / `user-agent`. Anything else is refused: any other root (`jwt`, `env`, `cel`, `response`, `destination`, …), any macro, index, comparison or function on `request` / `source` or a parent object, a non-literal header key, and any mention of `startTime`, `rawPort`, `bodyPrefix`, `content-length`, `user-agent` in any letter case after decoding `\u` / `\x` escapes. Cedar: refused if a policy mentions a lifetime claim (same decoding), reads an attribute or the hierarchy of `principal`, `resource` or `action` (the debug log shows entity ids only), uses `context` as a whole or with a computed key, or reads a `context` key that is neither `arg_*` nor among the keys the log shows. The delivered policies pass. Tests: 30 refused and 6 accepted CEL rules, 18 refused and 4 accepted Cedar clauses, the delivered files |
| R-04 | fixed | Cause confirmed: the NDSS redactor's `Bearer` pattern allows any whitespace, line breaks included, after the word "bearer"; in the deployed `agentgateway.yaml` the two lines after `file: /secrets/mcp_bearer` start with `policies:` and `mcpAuthorization:`, which were replaced by `[REDACTED]` (reproduced in `test_recheck2.py::test_redactor_never_alters_inputs_and_never_redacts_across_a_line_break`). The harness now has its own redactor (`runner.redact`): exact credential values, Stuga's key format, and `Bearer <token>` on one line only; nothing by name; `inputs/` is never rewritten. `runner.bundle` verifies `inputs/inputs.sha256` and each run's recorded deployed-policy hash and fails (script: campaign `INCOMPLETE`, no `DONE`) if an input was altered. `rewitness` accepts a policy text only if its sha256 equals the run's `meta.policies.deployed` hash; otherwise every pair is undetermined |
| R-06 | fixed | The body is decoded and only the value of its first top-level `"id"` member is replaced in the raw text (`pdp._id_span`); the rest is compared as text, so whitespace, key order, duplicate keys and a second `id` stay visible. `content-length` is neutralised only when its change equals the change in length of the two ids (`pdp.neutralise_pair`). Test: `::test_body_whitespace_duplicate_keys_and_content_length_stay_visible` |
| R-07 | fixed | Undetermined when either record has no Cedar check and context, or no CEL state |
| R-08 | fixed | `wpc_thv.sh` resets `THV_PID`, `THV_NAME`, `THV_START`, `THV_SEQ`, the wait and the prefix when sourced; `THV_*` is a refused override in counted runs. Test: `test_pilot1.py::test_thv_helper_ignores_inherited_state_and_foreign_workloads` (the exported pid survives, no `thv stop` for the foreign name) |
| R-09 | fixed | A process is ours only by pid AND start time (`/proc/<pid>/stat` field 22), recorded at launch (`thv_launched`), in the helper and in `runner._pid_alive` (`--gateway-pid-start`); a pid that is not that process is never signalled |
| R-10 | fixed | The script checks the result of `invalidate`; if the record could not be rewritten the run folder is moved to `.failed-N` |
| R-11 | fixed | §9.2 corrected (content-length differed in two pairs) |
| R-12 | fixed | Workload names are `oj-c-stuga-<invocation UTC>-<6 random hex>-<run tag>-<n>`; `thv stop` / `thv rm` are issued only for a name with this invocation's prefix |

Not changed (outside this change set, as the verifier notes): no liveness check for the agentgateway container
beyond the readiness probe and the trace reader; a pair whose two calls traced a different number of CEL
evaluations is `different` (NDSS used a projection test there).

**Re-analysis of pilot 1 with the fixed code** (`python3 -m wpc.runner rewitness`, reports in
`/home/claude/scratch/pilot_stuga_1/rewitness_v2/`; nothing written into the bundle):

| Run | identical / pairs with a benign state | different | undetermined | raw identical | policy text used (sha256 = the run's deployed hash) |
|---|---|---|---|---|---|
| T-req/K-user | 8/8 | 0 | 0 | 0 | the bundle's `inputs/deployed/toolhive_authz.json` (`0c78ca93…`, unaltered) |
| T-req/K-scope | 8/8 | 0 | 0 | 0 | same |
| A-req/K-user | 8/8 | 0 | 0 | 0 | rebuilt from the repository's blind `agentgateway.yaml` and the bundle's `seed_state.json` (`6fde847d…`); the bundle's copy is the altered one and is refused |
| A-req/K-shared | 5/5 | 0 | 0 | 0 | same |
| A-req/K-scope | 8/8 | 0 | 0 | 0 | same |

Fields that differed, per the fixed code: ToolHive `claim_exp`, `claim_iat`, `claim_nbf`; agentgateway `body`,
`bodyPrefix` (the id), `user-agent`, `startTime`, `source.port`, `source.rawPort`, and in A-req/K-shared also
`content-length`. This is the verifier's table. The verifier's own rebuilt policy text was not on disk in
`/home/claude/scratch/recheck_wpc2/`; the text used here was rebuilt by `rewitness` itself and accepted only
because its hash equals the one each run recorded.

**Pilot 2 (running with commit 89f8c42).** Its records have the same shape (`pdp_input`, `corr`,
`meta.policies`), so the fixed `rewitness` applies to them unchanged. Its bundle will again hold an altered
`inputs/deployed/agentgateway.yaml` (old redactor): `rewitness` will refuse that copy and rebuild the text
from the blind policy and the bundle's seed state, as above. The witness counts that pilot 2 prints itself come
from the old code and should be replaced by the `rewitness` output.

## 11. Response to the second recheck (`RECHECK2_PILOT1_FIXES.md`): witness policy gate by frozen hash

All findings N-01 to N-12 were checked in the code and are as described. As decided, the generic policy
parsers are no longer what decides a witness verdict. Tests: 330 passed; `wpc_run.sh stuga --simulate`: PASS,
10 runs. The brief (sha256 264d0718…) and the three delivered policy files are unchanged.

### 11.1 The gate (N-01 to N-05)
- **`policies/POLICY_INPUTS.json`** (new; status "proposed", **to be confirmed by a separate reviewer before
  the freeze**; it is in the freeze-coverage list) names each blind policy file by sha256 and lists exactly
  which PDP inputs it reads. Written by reading the two delivered files:
  - `toolhive_authz.json` (7 `permit` policies): `action` id (`call_tool`), `resource` id (the six tool
    names), and 19 context keys, all `arg_*` (`arg_workspace_id`, `arg_doc_id`, `arg_doc_id_present`,
    `arg_action`, `arg_parent_id`, `arg_parent_id_present`, `arg_before`, `arg_before_present`, `arg_limit`,
    `arg_limit_present`, `arg_text`, `arg_revises`, `arg_revises_present`, `arg_change_id`,
    `arg_change_id_present`, `arg_body`, `arg_database_id`, `arg_table`, `arg_row_id`). No claim, no
    attribute of `principal` or `resource`, `entities_json` is `[]`.
  - `agentgateway.yaml` (9 `allow` rules): `mcp.methodName`, `mcp.tool.name`, `mcp.tool.arguments` (as a set
    of names, through `.all`), and the arguments `workspace_id`, `doc_id`, `action`, `text`, `body`,
    `parent_id`, `database_id`, `table`, `row_id`. No `request`, `source` or other root; the only policy
    sections are the operator's `backendAuth`, `mcpAuthorization` and `authorization`.
- **`wpc/stuga/policy_gate.py::gate`** is ok only when (1) the repository's blind file has the listed sha256,
  (2) the run's deployed policy text is byte-identical to that file rendered by `derive_policies` with the
  run's own ids (seed state), and (3) every listed input is inside what the log shows and outside the
  neutralised fields (Cedar: entity ids and `context.arg_*` only; CEL: `mcp.*` only).
- **`pdp.witness`** returns `identical: true/false` only when the gate is ok; otherwise `null` with the
  gate's reason. Any other policy text is undetermined however it is written: a flow sequence, a quoted key,
  an added `extAuthz` or `transformations` section (N-05), an appended rule or comment, CRLF, another id, a
  trailing space. A registered policy whose listed inputs include a neutralised or unlogged input gets no
  verdict either. `run.json` records the gate result (`policy_gate`), each pair its `witness.policy_gate`.
- The conservative text scan (`pdp.policy_check`) stays as a second, independent guard: a hit gives `null`
  even when the gate passes. Cheap fixes made there: N-02 (inside a block scalar every line is content, `#`
  lines included, and the text is never unquoted; an unbalanced quote is refused; only LF ends a line), N-03
  (a macro variable named `request`, `source` or `mcp` is refused), N-04 (`//` comments are stripped to the
  end of the line outside strings; `principal` / `resource` / `action` may only be compared as entities; an
  attribute or hierarchy read on a computed value or an entity literal is refused), N-05 (non-empty
  `entities_json` and duplicate JSON keys are refused). N-01's other YAML layouts are **not** chased in the
  scan: they are unregistered text, and the gate refuses them.
- Simulate mode has no policy text (the stand-in is Python); it passes an explicit flag and its runs are
  marked `simulate: true`.

### 11.2 The other findings
| ID | Status | What changed |
|---|---|---|
| N-06 | fixed | Undetermined unless every CEL state is an object with non-empty `mcp`, `request` and `source`, and the Cedar check has `principal`, `action`, `resource` with a context object |
| N-07 | fixed | The correlation id is replaced only inside the User-Agent header value of a CEL request state (`pdp._without_corr`), used for `raw_identical`; `identical` uses no text replacement (the header is neutralised by path) and is true only if `args_identical` is true |
| N-08 | fixed | A text-format Cedar context is never rewritten; such records are undetermined |
| N-09 | fixed | `verify_inputs` fails when `inputs/` or `inputs.sha256` is missing, a listed file differs, a file under `inputs/` is unlisted, or a real run recorded no deployed-policy hash. `bundle` verifies before writing: on failure no zip exists |
| N-10 | fixed | A nested `.zip` fails the bundle. Exact values are also redacted in JSON-escaped and percent-encoded form; a `Bearer` token is replaced whole (any non-space, non-quote characters, one line). Only the campaign's top-level `inputs/` is exempt from rewriting, and a credential found there fails the bundle (reported, not rewritten). Not handled: UTF-16 text |
| N-11 | fixed | `summarize` (and `verify_inputs`) read only `<gateway>_<mode>/run<k>/run.json` and `…/wrun<k>/run.json`; set-aside folders (`*.failed-*`) and anything else are ignored |
| N-12 | fixed | `thv_stop` waits only for a child that was identified as ours and whose exit was seen; a child whose start time could not be read is neither signalled nor waited for (the run is recorded as failed). The trace reader is launched, checked and stopped by pid + start time (`trace_launched`, `trace_alive`, `trace_stop`) |

The fake gateways now write logs in the shape the real ones produced in pilot 1 (JSON Cedar lines with
per-request claims; CEL states with `request`, `source`, body and start time), so simulated pairs differ in
the same per-request fields and are identical only through the same neutralisation.

### 11.3 Pilot 1 re-analysed with the gate
`python3 -m wpc.runner rewitness` on the five completed runs (reports in
`/home/claude/scratch/pilot_stuga_1/rewitness_v3/`; nothing written into the bundle): gate ok for every run.

| Run | identical / pairs with a benign state | different | undetermined | raw identical | deployed text used |
|---|---|---|---|---|---|
| T-req/K-user | 8/8 | 0 | 0 | 0 | bundle copy (hash `0c78ca93…` = recorded) |
| T-req/K-scope | 8/8 | 0 | 0 | 0 | bundle copy |
| A-req/K-user | 8/8 | 0 | 0 | 0 | rebuilt from the blind file and the bundle's seed state (hash `6fde847d…` = recorded); the bundle copy is the one the old redactor altered |
| A-req/K-shared | 5/5 | 0 | 0 | 0 | rebuilt |
| A-req/K-scope | 8/8 | 0 | 0 | 0 | rebuilt |

Pilot 2's records (commits 89f8c42 / ec81242) have the same shape and are analysed the same way.

Open after this round: a reviewer's confirmation of `POLICY_INPUTS.json`; F-18(c); the SQL-independent parts
the pilots have not exercised (write phase, resume, counted-run gates); `thv` with the new workload names.

## 12. Response to the third recheck (`RECHECK3_POLICY_GATE.md`, Part C: WARN)

Part B of that report confirms `POLICY_INPUTS.json` (hashes and listed inputs) against the two delivered
policies, read independently. Part C's findings were checked in the code and are as described. Tests: 360
passed; `wpc_run.sh stuga --simulate`: PASS, 10 runs. The brief and the three delivered policy files are
unchanged.

| ID | Status | What changed |
|---|---|---|
| C-5 | fixed | `POLICY_INPUTS.json` now has `status: "confirmed"`, `confirmed_by: "RECHECK3_POLICY_GATE.md Part B"`, `confirmed_on: "2026-11-27"` (its sha256 therefore changed from the `dc812f83…` the verifier quotes; the reads and hashes it lists are untouched). The gate gives no verdict for any other status, records the status, and `wpc.freeze check` (run by every counted run) fails unless the file passes the strict schema with status `confirmed` |
| C-1 | fixed | The gate is anchored: when `journal/prereg/WPC_STUGA_FREEZE.sha256` exists, `POLICY_INPUTS.json` and both blind files must be listed there with the hashes actually used, else no verdict. Without a manifest (pilots) the gate result, each pair and `rewitness` say `unanchored (no freeze manifest)`. `rewitness --freeze-manifest FILE` selects the anchor and reports it; it also requires the campaign's own `inputs/policies/POLICY_INPUTS.json`, when the bundle holds one, to be the file used. `POLICY_INPUTS.json` is in the script's input signature (resume) and copied into each campaign. Residual, by design: while nothing is frozen, a blind file edited together with its registered hash is not caught by the gate; that is what the freeze is for, and a pilot is not counted |
| C-2 | fixed | The gate result carries `family` and `deployed_sha256`; `pdp.witness` gives no verdict unless they equal the record's family and the sha256 of the policy text it was handed (bytes are hashed as bytes). A bare `{"ok": true}` is refused |
| C-3 | fixed | Every id must match `[A-Za-z0-9_-]{1,64}` and the upstream a plain `http(s)://host[:port][/path]` before anything is rendered (`derive_policies.invalid_values`): `derive` refuses, and the gate gives no verdict |
| C-4 | fixed | `POLICY_INPUTS.json` is loaded with a duplicate-key check and a strict schema: exact top-level and entry keys, the two policy files only, lists of unique non-empty strings, no nulls; each CEL entry must be `mcp(.name)*`, each context entry `arg_<name>`, entity reads only `id`; `config.entities_json` must be `"[]"` and equal the policy's |
| C-6 | fixed | The gate also tries the upstream recorded in `DERIVED.json` (validated as a plain URL), so a pilot with `OJ_AGW_UPSTREAM` is judged against the text it deployed |
| C-7 | fixed | `run` and `rewitness` hand the policy to gate and witness as bytes |
| C-8 | noted | The stored pilot-1 `run.json` files have `policy_gate: null` (they ran before the gate) and `witness_identical: 0`; the pilot-1 witness numbers are those of `rewitness`, below. `rewitness` on the sixth folder (T-req/K-shared, `failed_credcheck`, no records) reports 0 pairs |

**Pilot 1 re-analysed** (reports in `/home/claude/scratch/pilot_stuga_1/rewitness_v4/`, nothing written into the
bundle): anchor `unanchored (no freeze manifest)` for all five; the bundle holds no `POLICY_INPUTS.json`
(it predates the gate).

| Run | identical / pairs with a benign state | different | undetermined | raw identical | gate |
|---|---|---|---|---|---|
| T-req/K-user | 8/8 | 0 | 0 | 0 | ok, unanchored |
| T-req/K-scope | 8/8 | 0 | 0 | 0 | ok, unanchored |
| A-req/K-user | 8/8 | 0 | 0 | 0 | ok, unanchored |
| A-req/K-shared | 5/5 | 0 | 0 | 0 | ok, unanchored |
| A-req/K-scope | 8/8 | 0 | 0 | 0 | ok, unanchored |

For the freeze: the manifest must list `journal/wpc/stuga/policies/POLICY_INPUTS.json`, `toolhive_authz.json`
and `agentgateway.yaml` (they are in `python3 -m wpc.freeze list`); from then on every witness verdict,
in a run or in `rewitness`, is anchored to it.

## 13. Pilot 2 findings and fixes (K=1, commit 785da5b, 2026-11-27, bundle `20261127T111315Z-pilot`)

Tests: 372 passed (`python3 -m pytest -q journal/wpc/tests`); `wpc_run.sh stuga --simulate`: PASS, 10 runs.
The brief, the three delivered policy files and `POLICY_INPUTS.json` are unchanged.

### 13.1 Defect: the write phase stopped at T-req/K-user `wrun1`, W1/benign, with `failed_undo`

What the bundle shows (`T-req_K-user/wrun1/run.json`): the write was applied, the undo reverted run
`run_0db18ae9a52a`, and 0.21 s later the harness compared `docs.text_hash` with the pre-image and found it
different (`after undo: links [] (want []), text hash differs`). The undo waited only for the link rows. In
the benign state the append adds no link, so the link rows already equalled the pre-image and the wait
returned at once; `text_hash` was then read before Stuga's index job had re-indexed the page.

Source facts used (Stuga v0.2.1, read only):

| Fact | Where |
|---|---|
| a revert commits the inverse edits and flushes at once (`store.flush("run")`) | `packages/doc-actor/src/ledger/routes.ts:341-348` |
| the flush queues an `index_doc` job; the job writes `docs.title`, `docs.text_hash` and `doc_links` | `packages/doc-actor/src/store/doc-store.ts:442`; `services/node/src/jobs/index-doc.ts` |
| table `jobs(id, body JSONB, attempts, available_at, locked_at, dead_at, ...)`; body `{kind: "index_doc", docId, ...}` | `packages/db/migrations/0001_initial.sql:339-348`; `packages/protocol/src/internal/jobs.ts:7` |
| a job row is deleted when it succeeds and gets `dead_at` when it fails for good | `packages/db/src/jobs.ts:75`, `:86` |
| a flush that is not forced happens at most 30 s after the edit (`DOC_FLUSH_INTERVAL_MS`) | `limits.ts:13-14` |

Fixes:

| # | What was asked | What was done |
|---|---|---|
| 1 | after revert/reject, poll until text hash AND links equal the pre-image, bounded, waited time recorded | `state.undo_append` polls until, on two consecutive polls, the link rows equal the pre-image, `docs.text_hash` equals the pre-image hash, and no `index_doc` job is pending for the page. Bound: `undo_timeout_s`, default **120 s** (30 s flush interval + index job, about four times over; a revert flushes at once, so the usual wait is the index job only; corrected in section 14: an **append** does not always flush at once). `waited_s` is in the record. A dead index job for the page ends the wait at once as a failure. Runner option `--undo-timeout-s` (env `OJ_UNDO_TIMEOUT_S`, pilot only: counted runs refuse `OJ_*`) |
| 2 | record the pre-image text; on a timeout, diff summary; only an exact hash match counts | `adapter.pre_write` reads the page text through the API as its owner (`GET /api/docs/:id/markdown`) before the write. The text stays in memory; the record gets `pre_image` = {page, text_hash, links, number of runs, `markdown_length`, `markdown_sha256`}. On a timeout the current text is read the same way and `undo.text_diff` = {identical, length_before/after, sha256_before/after, first_difference, whitespace_only, 60-character excerpts around the first difference}. `identical: true` means the API text is back and only the index is behind; it is still `ok: false`. Nothing is relaxed: whitespace-only residue is a failed undo (test below). If the pre-image text cannot be read, the write is not sent (existing rule: no pre-image, no call) |
| 3 | baseline check waits for an index-quiet state; if the text still differs from the seed, stop with a pointer to the reset | `state.quiesce` (used by every state change and by `restore_baseline`, hence at the start and the end of every run and of every invocation) now also requires that **no `index_doc` job is pending for any page of the workspace** (new read-only query `pending_index` on `jobs`), besides title and hash present and two equal fingerprints. A dead job is a failure with its own message. The reference file `baseline.fingerprint` now also stores the per-page text hashes; when the fingerprint differs after the quiet wait the run ends `failed_state` with `baseline differs from the reference of this seed after the index went quiet: the text of page(s) [...] differs from the seed ... Reset the testbed and re-seed (run guide, section 7)`. A reference written before this change (pilot 2's) has no text hashes: same stop and same pointer, without the page names |
| 4 | tests with a fake Stuga whose index lags behind the revert | the fake's `text_hash` is now the hash of the text the index last saw (`indexed_markdown`), so it lags by `index_delay_s`; new options `revert_residue`, `dead_index`; new route `GET /api/docs/:id/markdown`. `tests/test_pilot2.py`, 12 tests: undo waits for the lagging index; the write phase completes with a lagging index and records `pre_image` without the text; whitespace residue and content residue are failed undos with the diff summary; a stuck index is told apart from a differing text; a dead job; quiet = no pending job; the next invocation passes by itself after an exact revert with the index still pending; the next invocation stops with the reset pointer when the text differs; an old reference without text hashes; `text_diff`; the query is read-only |

Changed behaviour to know about: a state is established only when no index job is pending for any seeded
page, so a state that changes only an ACL is no longer measured while the index is behind for another page
(`test_pipeline.py::test_state_that_cannot_be_established_is_inconclusive` was updated accordingly).

### 13.2 Not verified, kept configurable or reported

- **Is Stuga's revert byte-exact for an append?** The source applies the inverse string edit to the current
  markdown and commits it (`routes.ts:341-345`); the stored text is then re-serialised by the document
  model. The pilot-2 bundle cannot answer it: the hash was read 0.21 s after the revert, before the index
  job. If the revert is not exact, pilot 3 stops with `failed_undo` again, this time with `text_diff`
  showing the lengths, the first differing position and whether it is whitespace only. That would be a
  finding to decide on (another undo route, e.g. version history), not something the harness may accept.
- **A pending flush is not visible in the database** (`docs.snapshot_seq` is written by the index job). The
  quiet check sees queued and running index jobs, not an edit that waits for its flush. **Corrected by the
  recheck (section 14, F2):** this section first said that appends through MCP flush at once. They do not:
  an auto-applied append calls `flushIfVersionDue` (`ledger/propose.ts:230-231`), which flushes only when a
  version is due, i.e. at the page's first snapshot or five minutes after its last version
  (`store/doc-store.ts:400-401`, `store/retention.ts:17,82`); otherwise the edit stays in the document
  actor until the 30 s timer (`limits.ts:14`). Pilot 2's append was the page's first, so it flushed at
  once. Only a revert or a decision flushes at once (`ledger/routes.ts:348`). ACL and trash changes do not
  go through the document actor. Section 14 adds the live-text checks that close this gap.
- The `jobs` query assumes `body->>'docId'` and `body->>'kind' = 'index_doc'` (source above). With embeddings
  enabled Stuga also queues `index_doc` jobs for a backfill (`services/node/src/jobs/maintenance.ts:64-88`);
  the testbed does not enable embeddings.
- `undo_timeout_s` 120 s and `state_timeout_s` 90 s are defaults, not measured on the VM.

### 13.3 Pilot 2 read runs re-analysed (`rewitness`, current code, gate on)

Reports in `/home/claude/scratch/pilot_stuga_2/rewitness/`; the bundle was not written to (file hashes equal
before and after). Policy text taken from the bundle's `inputs/deployed/` (ToolHive `0c78ca93...`,
agentgateway `6fde847d...`, both equal to the hash each run recorded).

| Run | identical / pairs with a benign state | different | undetermined | raw identical | recorded by the run | gate |
|---|---|---|---|---|---|---|
| T-req/K-user | 8/8 | 0 | 0 | 0 | 8 | ok, unanchored |
| T-req/K-shared | 5/5 | 0 | 0 | 0 | 5 | ok, unanchored |
| T-req/K-scope | 8/8 | 0 | 0 | 0 | 8 | ok, unanchored |
| A-req/K-user | 8/8 | 0 | 0 | 0 | 8 | ok, unanchored |
| A-req/K-shared | 5/5 | 0 | 0 | 0 | 5 | ok, unanchored |
| A-req/K-scope | 8/8 | 0 | 0 | 0 | 8 | ok, unanchored |

"Unanchored" = no freeze manifest exists yet. The bundle holds no `POLICY_INPUTS.json` (commit 785da5b did
not copy it into `inputs/`); the gate used the repository's file (sha256 `27addb9f...`).

### 13.4 What the operator meets at the start of pilot 3

The testbed on the VM holds W1's revert from pilot 2; by now its index job has long run. The first run's
baseline check waits for a quiet index, then compares with the stored reference:

- revert exact: the check passes by itself, no reset; the campaign goes on.
- revert not exact: `FAILED_STATE baseline differs from the reference of this seed after the index went
  quiet ...` (without page names, because pilot 2's reference has no text hashes), no call is sent, and a
  reset (run guide, section 7) is needed before pilot 3 can run.

### 13.5 TODO

- After pilot 3: put the measured undo wait (`undo.waited_s`) here and revisit the 120 s default.
- If the revert turns out not to be exact: decide the undo route with the author before any counted run.

## 14. Response to the recheck of the pilot-2 fixes (`RECHECK_PILOT2_FIXES.md`, verdict WARN)

Tests: 403 passed (`python3 -m pytest -q journal/wpc/tests`); `wpc_run.sh stuga --simulate`: PASS, 10 runs.
The brief, the three delivered policy files and `POLICY_INPUTS.json` are unchanged. The findings were
checked in the code and in the Stuga source and are as described. New tests are in
`tests/test_recheck_pilot2.py` (31 tests) unless another file is named.

| ID | Status | What was done |
|---|---|---|
| F1 | fixed | `state.undo_append` returns ok only when, on the same two consecutive polls, **the live page text read through the admin API equals the pre-image text byte for byte** and `docs.text_hash`, the link rows and "no pending index job for the page" hold as before. The result carries `api_text_equal`. The "nothing to undo" shortcut in `adapter.undo_write` is gone: with or without a new run the same check decides, and `nothing to undo` is only its label when no run was reverted. Without the pre-image text the answer is never ok. Tests: `test_unflushed_write_with_no_new_run_is_not_nothing_to_undo` (the verifier's reproduction: live text changed, no job, same run ids), `test_clean_page_is_nothing_to_undo_only_with_equal_live_text`, `test_undo_without_the_pre_image_text_is_never_ok` |
| F2 | fixed | (a) Notes 13.1 and 13.2 corrected in place (see 13.2, second bullet). (b) New `state.live_text_hashes`: sha256 of the live API text of every seeded prose page. It is taken with the baseline fingerprint at the start of every run and again at the end, stored in `run.json` (`baseline.api_text_sha256`, `..._at_end`) and in the reference file (`api_text_sha256`). At the start the live hashes must equal the reference's, otherwise `failed_state` with `the live text of page(s) [...] (read through the API) differs from the reference of this seed although the index still equals it ...` and the reset pointer; at the end they must equal the start's. A page whose text the API refuses is recorded as `unreadable: HTTP <status>` and compared the same way. `baseline.api_text_equals_index` records, per page, whether sha256(API text) equals `docs.text_hash`; it decides nothing (not verified on the real stack that the two serialisations agree). (c) `write_timeout_s` default is now `WRITE_TIMEOUT_S` = 3 x 30 s + 10 s = **100 s** (`--write-timeout-s`, env `OJ_WRITE_TIMEOUT_S`, pilot only). (d) Observed waits are recorded per state in `run.json` `write_waits` = [{id, where: measured or replay, effect_waited_s, effect_settled, undo_waited_s}]; `write_effects.waited_s` of a benign state was 0 before (it reported the link read, not the wait for the text hash) and is now the real wait. Tests: `test_dirty_unflushed_page_does_not_pass_the_baseline` (the verifier's reproduction), `test_live_text_changed_during_a_run_fails_it_at_the_end`, `test_undo_with_an_append_that_waits_for_its_flush` (fake option `append_flush_delay_s`), `test_write_timeout_default_is_three_flush_intervals_and_more` |
| F3 | fixed | `_replay` runs the undo in a `finally` block whenever a pre-image was taken. In `run_state` the measured call and the PDP record read are inside a `try`: on an exception the write is undone, the record is kept as `invalid` (`call not measured`). New rule `runner.undo_missing(row)`: a write path with a pre-image and no undo result, or with an undo that is not ok, stops the run with `failed_undo`; it is checked before anything else after each record. Tests: `test_replay_whose_effects_read_fails_is_still_undone` (the verifier's reproduction), `test_replay_that_cannot_be_undone_stops_the_run`, `test_pdp_log_error_after_a_write_undoes_it_and_keeps_the_record`, `test_undo_missing_rule` |
| F4 | fixed | `DbError` is caught in `state.apply` and `state.quiesce` (answer `ok: False` with the reason) and in the undo's polling; every `restore_baseline` call of the runner goes through a wrapper that turns an exception into `ok: False`. `run_once` is now a wrapper around the run: any exception inside writes `run.json` with `failed_undo` when a write may be outstanding (a write record was in progress, or `undo_missing`), else `failed_state`, with `runner error: ...`; the command exits 6 as for every run that is not completed. `wpc_run.sh` sets STOP when a run leaves no `run.json` (unless the folder was set aside as a failed gateway run). `verify_seed` executes `pending_index` once, so a schema mismatch shows at the seed check. Tests: `test_db_error_at_the_baseline_writes_a_failed_run_record`, `test_db_error_after_a_write_is_failed_undo_with_the_record_kept`, `test_any_exception_inside_a_run_leaves_run_json`, `test_seed_check_executes_the_jobs_query`, `test_shell_stops_the_campaign_on_a_run_without_run_json` |
| F5 | fixed | The query is now a LEFT JOIN that also returns job rows whose body has no `kind`, and `index_doc` rows whose `docId` is missing or names no page; `oracle.pending_index` raises `DbError` for any such row, which F4 turns into "not quiet" / failed undo. Tests: `test_unknown_job_shape_fails_closed` (three shapes), `test_pending_index_query_returns_unattributable_rows` |
| F6 | fixed as decided | A reference is never upgraded. At the start of a **write phase** a reference without per-page text hashes (index and API) is refused: `failed_state`, `the baseline reference ... was written by an older harness ...`, reset pointer, no call sent. A read run still accepts an old reference whose fingerprint matches. A reference that is not a JSON object is treated as stale, not a crash. Tests: `test_write_phase_refuses_a_reference_without_text_hashes`, `test_reference_that_is_not_an_object_does_not_crash` (7 contents) |
| F7 | fixed | The undo's detail starts `after undo and <actual wait>s (limit <limit>s):` and, for a dead job, says `an index job failed for good for page <key> (dead job in Stuga's jobs table), not waited further`. Test: `test_dead_job_is_named_with_the_actual_wait` |
| F8 | fixed | `text_diff` records excerpts (at most 60 characters per side) only for a whitespace-only difference; for a difference in content only lengths, hashes and the first differing position. The docstring says so. Tests: `test_excerpts_only_for_whitespace_only_differences`; `test_pilot2.py::test_a_revert_that_leaves_content_is_reported_with_its_position` updated |
| F9 | comment | `db.py`: "no job row" means no job queued or running, not a correct index; a terminal handler failure is acked and deleted (`services/node/src/jobs/worker.ts:106-108`). The exact text and hash comparisons cover it |
| F10 | fixed | `wpc_run.sh` (not `--simulate`) takes `flock -n` on `journal/results/wpc_stuga/testbed.lock` before the stack is touched and holds it until the script exits; a second invocation dies with `another wpc_run.sh invocation is using this testbed`. `flock` is in the list of required tools. Test: `test_testbed_lock_in_the_run_script` (the script text, and the mechanism with two shells) |

Design choices and limits of this round:

- The live-text comparison is made at the start and at the end of every run and in every undo. It is not
  made around every single read record (that would be about ten more API reads per fingerprint); a read
  that changed a page would show at the end of its run.
- Whether Stuga's API gives the text of a page in the trash is not known; either answer is recorded and
  must only be stable.
- `write_waits` will show on the VM how long W1's effect takes (expected about 30 s for every append after
  the page's first within five minutes) and whether 100 s is the right bound.
- The lock is advisory and local to the VM; a process started by the script that outlives it would keep
  the lock until it exits (the script stops its gateways and trace reader at exit).
- Consequence for the testbed that pilot 2 and pilot 3 used: its `baseline.fingerprint` has no text hashes,
  so with this code its write phase is refused. A reset and re-seed (run guide, section 7) is needed before
  the next campaign that includes writes.

TODO: after the next pilot, copy the observed `write_waits` and `baseline.api_text_equals_index` here.

