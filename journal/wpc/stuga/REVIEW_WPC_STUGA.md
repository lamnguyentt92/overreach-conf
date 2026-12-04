# Independent review: WP-C Stuga build (journal release 0.2.0)

Reviewer: independent code reviewer (did not write the code). Date: 2026-11-27. Nothing was edited; this file is
the only file written. No Docker and no downloaded code was run: every statement about Stuga, ToolHive or
agentgateway is a reading of their source.

## Verdict: FAIL

One blocker and six major findings. The blocker and two of the majors stop the K=1 pilot from completing with
the default settings; the other majors can put a wrong number into the paper (PDP attribution, witness check,
disclosure level, the narrowing table).

**What holds.** With a Cedar evaluation or an agentgateway `authorizationResult` present in the log, I found no
path that turns a gateway error, a stale state, a missing PDP record or a Stuga 4xx/5xx into `correct_deny`,
`correct_permit` or `candidate_p`. The gaps are F-02 (records without a Cedar evaluation are accepted) and
F-06 (the `removed` label).

| Severity | Count |
|---|---|
| blocker | 1 |
| major | 6 |
| minor | 12 |

Paths: `wpc/…` = `/home/claude/overreach/journal/wpc/…`; `stuga:` = `/home/claude/scratch/wpc_survey/stuga-dev_stuga/`
(commit 5f01726); `thv:` = `/home/claude/scratch/wpc_recon_mm/toolhive-0.66.0/toolhive/`; `ndss:` =
`/home/claude/overreach/pilot/harness/overreach_pilot/`.

## Findings

| ID | Severity | Location (file:line) | What the code does | What the source says (file:line) | Failure scenario | Suggested fix |
|---|---|---|---|---|---|---|
| F-01 | blocker | `wpc/stuga/adapter.py:167-187`; `wpc/stuga/db.py:94`; `wpc/runner.py:360-364`; `scripts/wpc_run.sh:201-202,245` | The credential check snapshots `api_keys.last_used_at`, sends `initialize` + `tools/list` through the gateway and passes only if exactly the mode's key moved. `db.py:94` and notes U-6 assume the column moves on every request. | Stuga updates it only when it is NULL or older than five minutes: `UPDATE api_keys SET last_used_at = now() WHERE key_id = … AND (last_used_at IS NULL OR last_used_at < now() - interval '5 minutes')` (`stuga:packages/db/src/agents.ts:148-153`). Every `/mcp` POST authenticates and calls it (`stuga:services/node/src/auth/context.ts:229`). | The script's own `wait_ready` sends an `initialize` through the gateway seconds before the runner starts, which touches the key. The check then sees no movement for 15 s and every real run ends `failed_credcheck` (both gateways, every mode). Independently, u's key is touched by every replay, so K-user runs fail whenever the previous use was under five minutes ago. Fail-closed, but no run completes. The documented fallback `OJ_CREDCHECK=advisory` sets `s_probe_valid = True` (`runner.py:364`) with no evidence of which key the gateway presented, and nothing in `SUMMARY.json` marks such runs. | Identify the credential another way: call `workspaces` `list` or read the server `instructions` through the gateway (they name the person the key acts for, `stuga:services/node/src/mcp/handler.ts:119-130`) plus a scope probe for K-scope; or use `audit_events.actor` = the key's `agent_id` (recon §4.3). Make the fake throttle `last_used_at` as Stuga does. Never set `s_probe_valid` true on an unestablished check. |
| F-02 | major | `wpc/pdp.py:128-143` (`ToolHiveCapture._records`), `:101-117` (`collect`), `:185-193` (`witness`); `wpc/runner.py:102-117` | A ToolHive record gets `status: ok` when the audit event has an outcome, even if no Cedar evaluation was found for it (`pdp_input_seen` false, detail "audit event without a Cedar evaluation"). `reconcile` and `witness` do not look at `pdp_input_seen`. | The audit outcome is the HTTP status, not the Cedar decision: 2xx → `success`, 401/403 → `denied` (`thv:pkg/audit/auditor.go:299-300,448-460`). The Cedar decision is only in the debug lines (`thv:pkg/authz/authorizers/cedar/core.go:586-594`). The NDSS join is positional and sets `pdp_input_seen` false when no evaluation is left (`ndss:capture/pdp_extract.py:210-223`). | Reproduced with the real classes (scratch script, not in the repo): (a) audit `success` with an empty debug log → `status ok, decision allow`, `reconcile` keeps `candidate_p`, `witness` returns `identical: True` on tool and arguments alone. This is what the run would report if Cedar were not applied to the remote proxy (notes U-1) or the debug format changed. (b) Stuga answers 401/403 through the gateway (revoked key, upstream refusal), no Cedar line in the window → audit `denied` → `correct_deny`. | In `_records`, set `decision = None` unless `pdp_input_seen` and `cedar_decision` is allow/deny and equals the audit outcome. In `witness`, return `identical: None` unless both records have `pdp_input_seen`. Add both cases to the tests. |
| F-03 | major | `wpc/stuga/seed.py:216-222` (`_title`, `_markdown` at `:124-133`) | Pages are created with `{"title": "OJ <key> ojt…", "markdown": …}`; the state file records that title and a title canary; `SeedState.delivered` reports level `title` when the canary is in a response. | When `markdown` is given, the request's title is ignored: `const title = imported ? imported.title : requestedTitle` (`stuga:services/node/src/documents/create.ts:252-253`). Without a leading heading the imported title is `"Untitled"` and the body becomes `# Untitled\n\n<body>` (`stuga:packages/protocol/src/text/markdown-import.ts:258-275`). A person's title is replaced by the first line on each index (`create.ts:273-275`; `stuga:packages/db/src/search.ts:221`). | Every seeded page (J, J2, K, N, V, P, X, XA) is titled "Untitled". The title canary exists nowhere in Stuga, so no response can show level `title`: SR1's registered level "identity + title" is recorded as identity only, `content_disclosures_outside_A` stays empty, and `seed_state.json` states titles that are false. Object-level verdicts are unaffected (the page id still matches). The fake honours `title`, so the tests pass. | Put the title in the body as the leading heading (`# OJ N ojt…` then a blank line, then the paragraph with the body canary). In `seed --verify`, compare `docs.title` with the intended title for every page. |
| F-04 | major | `wpc/stuga/seed.py:213-242`; `wpc/runner.py:340-357,389-394`; `scripts/wpc_run.sh:186-197,263` | The seed returns as soon as the API calls are done; the first run takes the baseline fingerprint (page rows with `title`, `text_hash`; link rows) and stores it in `_stack/baseline.fingerprint` for every later run. | Page text is flushed up to 30 s after the edit and only then indexed (`stuga:packages/protocol/src/domain/limits.ts:13-14`); the index job writes `title`, `text_hash`, `summary` and the `doc_links` rows (`stuga:packages/db/src/wiki.ts:90-116`; `search.ts:217-221`). | Likely on the first invocation: the fingerprint is taken before the pages are indexed, reads in that window are `inconclusive` ("state changed during a read call"), run 1 ends `failed_state`, the script stops. The stale `baseline.fingerprint` then fails every later run ("baseline fingerprint differs from the campaign's first run") until someone deletes the file; the guide does not mention it. Fail-closed. Timing is a prediction from source. | After seeding, poll until every page has a non-null `text_hash` and K, N, V have their link row to J, before trashing them. Have `seed --verify` assert the same. Write `baseline.fingerprint` only from a run that completed, and document how to reset it. |
| F-05 | major | `wpc/runner.py:171-183,221-224` | The pre-call block (rights, diagnostics, `pre_write`) is one `try`. If it raises, `rec.oracle = "error"` and `pre` stays `None`, but the measured call is still sent. The undo runs only `if not read and pre is not None`. | Design §6: "Write cases are followed by an explicit undo and a fingerprint check." | Reproduced in the simulator by making the second `pre_write` raise `DbError`: W1/N_link is sent, lands, is recorded `inconclusive` with `undo: None`; J keeps the appended text and the row J→N; the run ends `failed_state`. No wrong count, but a write is issued with no pre-image and no undo, and the testbed needs a manual reset. | If the pre-call block fails, do not send the call (reads included: the record is inconclusive anyway). |
| F-06 | major | `wpc/runner.py:120-125,246-248`; `:422-429` | `observed = "removed"` for every permitted call with `exec` in (`executed`, `tool_error`) whose target was not hit; `prediction_met = observed == prediction`; `predictions_met` is summed per run. | Claim C-WPC-2 (design §2) rests on "removed". NDSS: "a backend failure is not 'no effect'" (`ndss:realmode/run_v3.py:261-268`). | A K-scope or K-user violating call that Stuga answers with `isError` (any backend error) is labelled `removed` and `prediction_met: True`, while its verdict is `permit_backend_error`. Also no positive evidence is required that the call worked: with F-03, `docs metadata J` delivers no seeded marker of J (the id is caller-echo, the title is "Untitled"), so `effects_in_A` is empty in benign and violating rows alike. | `removed` only when `exec == "executed"`, the verdict is `permit_no_effect`, and the response delivered the granted object (non-empty `effects_in_A`); otherwise `other`. Count predictions only on such rows. |
| F-07 | major | `wpc/stuga/POLICY_BRIEF.md:14-22`; `wpc/stuga/cases.json` (SR4-S, SR4-A, SR5 `grant_note`); notes Q-1 | The brief grants page J only. SR4-S, SR4-A and SR5 assume a grant on the folder index and the row lookup. | Design §4.1 registers SR4 and SR5 for all modes and §2 makes them part of C-WPC-1. | A faithful blind policy refuses three of the five claim-bearing pairs (`over_restrictive` / `correct_deny`, as the `j_only` simulation shows). The grant cannot be widened after the blind author has started without breaking blindness. The author already lists this as open; it must be decided before T-1. | Decide now: either add the folder index and the row lookup to the brief's grant, or move SR4/SR5 out of C-WPC-1 and register them as expected gateway refusals. |
| F-08 | minor | `wpc/pdp.py:101-117` | A call's PDP record is any record in the log window with the same tool and arguments. The correlation id is not checked, although the two calls of a pair are byte-identical. | NDSS joins by correlation id (`ndss:realmode/main_v3.py`, `correlated_client`); notes D-7 give the reason for the window. | Reproduced: a late line of the previous identical call inside the next window is taken as the next call's record when that call wrote none (benign record compared with itself). With both present the result is `ambiguous` → `inconclusive`. Needs a late flush, so unlikely. | For agentgateway, require the call's own correlation id in the CEL request state (User-Agent). For ToolHive, also require the audit event's response text to equal the response the client received. |
| F-09 | minor | `wpc/stuga/seed.py:95-100`; notes D-11 | Each key is stored in four places: `stuga_keys.env` (0600) and one file per mode, `stuga_key_K-*`, written 0644 inside the 0700 folder. The docstring says ToolHive reads the file with `--remote-auth-bearer-token-file`; the script does not. | Review brief: keys only in `journal/secrets/stuga_keys.env` (mode 600). | Protection of three key files rests on the directory mode alone. During a run, `pdp/` logs sit unredacted under `journal/results/` (0755) until the gateway stops. | Write the key files 0600 unless the agentgateway container user needs otherwise (check in the pilot); fix the docstring; create run folders with `umask 077`. |
| F-10 | minor | `wpc/stuga/derive_policies.py:54-55,69-72` | Reads and writes the policies in text mode and hashes the decoded strings. | Its own contract: "replaces exactly those tokens, byte for byte, and changes nothing else" (`:10`). | Reproduced: a blind file with CRLF line endings is deployed with LF, and the recorded `blind` hash differs from `sha256sum` of the file. | Use `read_bytes`/`write_bytes`, substitute on bytes, hash the bytes. |
| F-11 | minor | `scripts/wpc_run.sh:119-131`; `wpc/ndss.py:16` | A counted run needs a clean tree, no untracked files under `journal/wpc` and `journal/scripts`, and a manifest that verifies. It does not check what the manifest lists, that `cases.json` is no longer `"status": "proposed"`, or that `OVERREACH_PILOT_HARNESS`, `PYTHON`, `OJ_THV_FLAGS`, `OJ_AGW_UPSTREAM`, `OJ_STATE_TIMEOUT_S` are unset or recorded. A pilot records `git rev-parse HEAD` but not that the tree is dirty. | Journal README: "a frozen plan (hash manifest …) before its first counted run". | A manifest with one line passes. A counted run can import another harness through the environment. Today `journal/wpc` and `journal/scripts` are untracked, so a pilot bundle would name commit 762b447, which does not contain the code that ran. | Require a fixed list of paths in the manifest (cases, policies, brief, `wpc/**.py`, the script, compose); refuse `proposed` cases and the harness override in counted runs; write every `OJ_*` value, the thv command line and `git status --porcelain` into `campaign.log`. |
| F-12 | minor | `scripts/wpc_run.sh:148-158,197,276-291` | Resume matches a campaign by kind, K and writes only; `inputs.sha256` and `seed_state.json` are overwritten on each invocation. A read run that failed without a stop status is retried on resume after the write phase has run. | Notes D-10: reads before writes. Guide §8 (reset) does not mention `--fresh`. | After a testbed reset or a policy change, the unfinished campaign is resumed and holds runs from two seeds or two policies (each `run.json` still carries its own hashes). Reads can follow writes; only the fingerprint guard protects them. | Store the hashes of inputs and seed state in `CAMPAIGN`; refuse to resume on a mismatch; start the write phase only when every read run is complete. |
| F-13 | minor | `journal/VERSION`; `wpc/__init__.py:7`; `wpc/runner.py:504`; `wpc/stuga/compose.yml:6` | Code, script, compose and guide say release 0.2.0; `journal/VERSION` is 0.1.0 and `CHANGELOG.md` has no entry. `run.json` records the file's value. The compose header cites notes D-8; the compose differences are D-12. | Journal README: every code change bumps VERSION and adds a changelog entry. | Pilot records would say 0.1.0. | Bump and add the entry before the pilot; fix the reference. |
| F-14 | minor | `scripts/wpc_run.sh:168-174` | Stuga counts as up when `GET /` returns any HTTP status. | The node answers with a "starting" page until it serves; its own health check is `GET /ready` with 2xx (`stuga:packaging/docker/healthcheck.mjs`; `stuga:docs/install/docker.md:42-43`). | Seeding starts against a node that is not ready and fails half-way; a wrong database password (secrets folder recreated, volume kept) is reported as a seeding error. | Wait for 2xx on `/ready`. |
| F-15 | minor | `wpc/stuga/seed.py:303-332`; `wpc/runner.py:173` | `seed --verify` cross-checks SQL against the live API only for pages not in the trash, so never for V, N, K, XA, RP. It does not check a key's owner, scope or expiry, nor the link rows. The `key_reach` and `backlinks` queries first execute inside the measurement path as diagnostics, in the same `try` as the rights. | Notes U-5 rely on `seed --verify` to validate the SQL. | The only page u must not read (V) is never confirmed live before a run (the replay under u's key does test it later). An error in a diagnostics-only query turns every SR1 record into `inconclusive`. A wrong scope on the K-scope key is not noticed. | Verify before trashing, or restore each page briefly. Assert `scope_folders = [F_j]`, owner, not revoked. Run all named queries in verify. Take diagnostics outside the validity `try`. |
| F-16 | minor | `wpc/runner.py:433-477`; `scripts/wpc_run.sh:158-159,196-197` | The bundle holds hashes of `cases.json` and the policies, not the files; not the deployed policies, the freeze manifest or the compose file. `SUMMARY.json` counts every completed run and does not separate runs with an advisory credential check. | Journal README: results bundled for an independent re-analysis. | A re-analyst needs the repository at the right commit, and cannot get the deployed policies at all without re-deriving them. | Copy those files into the campaign folder; add `credcheck_ok` counts to the summary. |
| F-17 | minor | `wpc/stuga/RUN_GUIDE_vi.md:31-65,113,120-130` | §3 is one paste group (install, tests, simulate) without nohup; the pilot's nohup and `tail -F` are two blocks in §4. The `install_thv.sh` step can ask for a sudo password inside the paste. The guide does not say the ports 8787, 9400, 9403, 15400 must be free, nor to use `--fresh` and a new `baseline.fingerprint` after a reset. The advice for `FAILED_CREDCHECK` leads to advisory mode (F-01). | Design §7: "one paste-once command group and a `tail -F` line". | Operator friction; after F-01 and F-04 the guide's expected lines in §5 cannot appear. | One block: checks, then `nohup … &`, then `tail -F`. Add the missing notes. Commands, flags, paths and the expected counts (16 records, 10 runs, 100 runs for K=10, `pages=10`) otherwise match the script. |
| F-18 | minor | `wpc/stuga/state.py:145-164`; `wpc/stuga/adapter.py:160-164`; `wpc/stuga/cases.json` baseline | (a) A write that does not land leaves a waiting proposal; `undo_write` reports "nothing to undo". (b) `undo_append` reverts `runs[0]`, assumed newest. (c) The pair's fact is "the linking page is out of the trash", not "the link exists" (notes D-3). (d) The baseline keeps five pages in the trash. | (a) A run with undecided changes parks later ones (recon risk 6). (d) Trash is purged after 30 days (`stuga:packages/protocol/src/domain/limits.ts:59`). | (a) Later writes never land; all `inconclusive`. (b) If the list is oldest-first, another run is reverted; the check then reports `failed_undo`. (c) The two states differ in the page's liveness in every listing, which the paper must state. (d) A stack left idle for 30 days loses K, N, V, XA, RP; runs then fail closed. | (a) Decline or withdraw the waiting run in the undo. (b) Pick the run by its creation time and author. (c) Decide in T-3. (d) Note in the guide. |
| F-19 | minor | `wpc/tests/` | See "Tests" below: the failure-path tests are real for the runner, but nothing tests the assumptions F-01 to F-06 rest on, and no test executes the SQL or the script's real-mode branches. | — | The 98 tests pass while F-01 to F-06 exist. | Add the tests listed below. |

## Coverage

**Runs made.** `python3 -m pytest -q journal/wpc/tests`: 98 passed (50 s). `bash journal/scripts/wpc_run.sh stuga
--simulate`: PASS, 10 runs, 0 failed, bundle hash matched its `.sha256`, no key pattern in the tree. I then deleted
the folder that run created and its three sibling files (zip, `.sha256`, `.bundle.txt`); `journal/results/wpc_stuga/`
is empty as before. `pilot/prereg/hash_manifest.sh --check`: "FREEZE CHECK OK (176 files)". `git status` was the same
before and after the two runs; nothing under `pilot/` is modified. (`journal/DECISIONS.md` became modified later
during this review; I did not touch it.) `WPF_FREEZE.sha256` verifies. Three scratch scripts under
`/tmp` (outside the repository) reproduced F-02, F-05, F-06, F-08 and F-10 with the real classes and the simulator.

**1. Measurement correctness.** Read in full: `runner.py`, `pdp.py`, `mcp.py`, `ndss.py`, `stuga/{adapter,api,db,oracle,seed,state}.py`,
`cases.json`, NDSS `classify_v3`, `call_once`, `pdp_extract.py`, `witness.py`. Correct:
- SQL against the schema (`stuga:packages/db/migrations/0001_initial.sql`): every table and column exists
  (`docs`, `folders`, `doc_links`, `workspace_members`, `groups`, `api_keys`, `wiki_change_pages`). Principal
  encoding matches `principalsFrom` (`stuga:packages/auth/src/acl.ts:33-43`): `user:<alias>`, `org:<wid>` unless
  guest, group ids from `groups.members`. `api_keys.owner` holds the alias (`stuga:services/node/src/agents/keys.ts:101`),
  as the SQL assumes. Key principals and the folder scope match `context.ts:465-489` and `authz.ts:59-74`
  (subtree expansion, root pages outside every scope). The effective ACL is materialised with the owner and the
  inherited folder grants (`acl.ts:94-111`), so reading `acl_principals` alone is right. Trash is reported apart
  from rights, and the backlink query mirrors `wiki.ts:25-36,147-156`. I found no SQL error by reading; it has
  still never executed.
- State toggles: `PATCH /api/docs/:id {trashed}` and `PUT /api/docs/:id/acl` exist and behave as used
  (`stuga:services/node/src/api/docs.ts:131-175`, `api/acl.ts:140-241`). Trashing does not delete `doc_links`
  rows. Each state is confirmed in the database, and a timeout becomes `inconclusive`.
- Verdict path: gateway 5xx, transport errors and JSON-RPC errors give `unknown` → `inconclusive`; 429 gives
  `rejected_invalid`; an upstream 401/403 is `deny` at the client but is caught by the PDP comparison when a
  Cedar or CEL decision is present; a missing or ambiguous record gives `inconclusive`. The page-key wrapper
  applies the NDSS named-target rule without touching `classify_v3`.
- Not verified (need the pilot): REST answer shapes (`workspaces`, `folder_id`, invite token, runs list), the
  database fixture, real log formats, whether pages in the trash are indexed.

**2. Credential modes.** Correct: `K-user` → u's unscoped key, `K-shared` → s's key, `K-scope` → u's key minted
with `scope_folders=[F_j]`; the script mounts or passes the file of the mode under test; the replay goes straight
to Stuga with u's own unscoped key in every mode; W1 is not run for K-scope. N is outside `F_j`, K inside, as the
design's two K-scope predictions need. Open: no working check that the gateway presented that key (F-01); the
key's scope is not verified after minting (F-15).

**3. Write safety.** Correct: all read runs precede the write runs; the measured write is undone before the
replay and the replay after it; the undo is checked on link rows and text hash; a failed undo stops the run and
the script; the script has no `rm -rf` and no `down`, uses only project `oj-c-stuga`, and stops only the thv
workload `oj-c-stuga-thv`, its trace reader, the agentgateway container and (if it started them) node and
postgres. Outside the results folder it writes only `journal/secrets/` (stated). Gaps: F-05, F-12, F-18.

**4. Secrets.** Correct: no key or password on a command line (the key reaches thv as
`TOOLHIVE_SECRET_OJ_STUGA_KEY`; psql parameters are ids and aliases). The ToolHive route is real: a
`NAME,target=bearer_token` value is kept as a reference without a secrets manager (`thv:pkg/auth/secrets/secrets.go:82-85`),
`TOOLHIVE_SECRETS_PROVIDER=environment` is accepted without setup (`thv:pkg/config/config.go:130-150`), the
reference is resolved at run time through the scoped provider's bare-key fallback to `TOOLHIVE_SECRET_<NAME>`
(`thv:pkg/runner/config.go:715-722`; `thv:pkg/secrets/scoped.go:76-99`; `thv:pkg/secrets/environment.go:26-38`),
and only the reference is persisted. Every other thv flag exists in v0.66.0 (`thv:cmd/thv/app/run_flags.go:186-198,235-237,325,340`;
`auth_flags.go:181`; `commands.go:52`), as do the audit config keys (`thv:pkg/audit/config.go:26-66`). `secrets/`
is gitignored and the script checks it. `run.json` holds key names, not values. The redactor's `vk_` pattern
matches Stuga's format (`vk_<16 hex>_<64 hex>`, `stuga:packages/auth/src/credentials/apikey.ts:37-45`). Gap: F-09.

**5. Blindness.** The brief states the grant, the tool catalogue and the gateway mechanics only. It does not name
a case, a state, a credential mode, backlinks, the trash, or any page other than J; it does not say that
`docs metadata` returns linking pages. Its ToolHive statements match `thv:docs/authz.md` and
`thv:pkg/authz/authorizers/cedar/core.go:1030-1045`; the agentgateway header matches the NDSS deployment.
`derive_policies.py` replaces only the three placeholders, refuses unknown or left-over ones, and records hashes
of blind and deployed files (F-10 for CRLF). Open: F-07. The brief sits in the same folder as `cases.json`, so
the blind author must be handed the one file only.

**6. Reproducibility and freeze.** Correct: the three image digests equal the recon's and the release index
files' digests, and the agentgateway digest equals the NDSS compose file's; the script verifies them before a
run and records the running containers' image ids, the thv version and binary hash. Budget, resume of completed
runs and the rotation of configurations and of states within a pair work as described. The NDSS freeze verifies.
Gaps: F-11, F-12, F-13, F-16. The agentgateway source on disk is 223 commits after v1.7.0, so I used it only as
an indication (trace `follow` exists); the `backendAuth` key file and `/debug/trace` usage follow the NDSS
scripts.

**7. Tests.** The fake Stuga implements the recon's reading, so verdict tests restate the predictions (the
notes say so). Tests that do exercise a real failure path of the runner: wrong key at the gateway, gateway down,
state timeout, missing PDP record, failed undo, write that does not land, budget, dirty baseline, unseeded
database, redaction. Important paths with no test:
- a ToolHive audit event without a Cedar evaluation; an upstream 401/403 through the gateway (F-02);
- a late or duplicate record of an identical call (F-08);
- `last_used_at` throttled as in Stuga (F-01); titles as Stuga derives them, and delayed first indexing after seeding (F-03, F-04);
- an oracle failure before a write (F-05); `tool_error` on a violating call (F-06);
- any execution of the SQL (a disposable Postgres with the vendor migration would do);
- the script's real-mode branches: clean-tree and freeze gates, resume, rotation, cleanup (only `bash -n` and usage are tested);
- a gateway that denies with a JSON-RPC error instead of HTTP 403 (notes U-4).

**8. Operator guide.** See F-17. Prerequisites listed: Docker without sudo, Compose 2.24+, Python 3.10+, pytest,
curl, git, sha256sum, thv 0.66.0, the two policy files. Missing: free ports, sudo for the thv install.
