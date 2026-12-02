# WP-D items D7 and D5 — fixes r0 → r1 (DRAFT r1)

Fix agent, 2026-11-28 (Claude Opus 5.5). Inputs: `REVIEW_D7_D5.md` (findings), `REVIEW_D7_D5_TRIAGE.md`
(decisions), the fix brief. Base: HEAD `224e8a5` (D7/D5 DRAFT r0 committed with review and triage). Nothing was
committed. Not touched: `journal/wpd/d4/`, `journal/prereg/`, `journal/wpc/`, `journal/wpc_nc/`, `pilot/`,
`journal/VERSION`, `CHANGELOG.md`, `DECISIONS.md`. No Docker; network only to read public pages (GitLab API
docs, the merged diff of stacklok/docs-website#1379). No secret file was read. The fixes are not graded here; a
fresh reviewer re-checks the diff.

Line numbers below are of the r1 files. Sources were read with `git show v2.3.30:<path>` (gitlab-mcp, clone
`/home/claude/scratch/wpd_survey/zereight-gitlab-mcp`) and `git show v1.7.0:<path>` (agentgateway).

## Summary

| ID | Status | Where (r1) |
|---|---|---|
| B1 | fixed | `d5/run_d5.py:62-121` (both list shapes), `:143-187` (toy), `:325-352` (toy world); rewrite policy re-rendered, sha256 in `cases_d5.json`; plan §3, §8, O-3; notes §2.4 |
| E1 | fixed | `d7/run_d7.py:50-66` (sweep: active only, a failed listing raises), `:276-326` (session end sweeps twice), `:384-389` (revoke-all) |
| E2 | fixed | `d7/wpd_driver.sh:181-205` (own-orphan check in `wpd_busy`), `:221` (start), `:307` and `:440` (preflight, before each run) |
| W1 | fixed | `d5/run_d5.py:236-261`; prediction GU-CODE under `D5-reject` changed (plan §6, `cases_d5.json`) |
| W2 | fixed | `d7/wpd_engine.py:130-140`, `:617-636` (hooks); `d5/run_d5.py:264-315`, `:374-393` (filter, record) |
| W3 | fixed (cases); recorded only (marker checks) | `d5/run_d5.py:318-321`, `:395-425` |
| W4 | documented (no pattern change) | plan §2 "Limits of the rule", §9; `cases_d5.json` `guardrail.note` |
| W5 | fixed | `d7/wpd_driver.sh:405-417` (session only if a run remains), `d7/wpd_engine.py:219-235`, `:1218-1245`; `run_d7.py:254`, `:318`; `run_d5.py:461`; D7 plan §2, O-2 |
| W6 | fixed (small; triage had said "none") | `d7/wpd_driver.sh:219`, `:383-400`, `:499` |
| W7 | fixed | `d7/wpd_engine.py:238-288`, `:847-848`, `:1457`; `wpd_driver.sh:311` |
| W8 | documented: D7 and D5 freeze together | both plans D-4 and §11 |
| W9 | fixed | `d7/wpd_driver.sh:155-170`, `:190-198`, `:221-233`; guides §0 |
| N1–N12 | N1–N8, N11, N12 applied; N9 for the author; N10 none (review) | see below |
| item 12 (ToolHive #1379) | corrected (heading name differs, see below) | D7 plan §2 "Related vendor guidance" |

Tests: `journal/wpd/tests` **101 passed** (r0: 88). Simulations: D7 and D5 SIMULATED PASS. D4 freeze 6/6 OK,
NDSS freeze 176 files OK.

## Per finding

**B1 (D5 rewrite and the discussions shape) — fixed.** Source first: `index.ts:12671-12679` stringifies
`listIssueDiscussions(...)` (`:5285`), which returns `listDiscussions(...)` = `PaginatedDiscussionsResponseSchema.parse({items: discussions, pagination})` (`:5254-5257`; `schemas.ts:1943-1950`, `:1967-1970`).
A list summary keeps the shape (`utils/list-summary.ts:304-314`: `{...data, items: …}`), compaction is off
unless `GITLAB_MCP_COMPACT_RESULTS=true` (`config.ts:306-307`). `list_issue_links` stays an array
(`index.ts:12643-12649`). Confirmed; applied:
- `run_d5.py:68` `PAGINATED_PREFIX = '{"items":['`; `:71-94` `_guardrail_parts`: the transform gains a second
  branch `: item.type == 'text' && item.text.startsWith('{"items":[') ? item.merge({'text': toJson(json(item.text).with(o, o.merge({'items': o.items.filter(rec, !toJson(rec).<foreign>)})))}) : item`
  (CEL ternary is right-associative; `with`, `merge`, `json`, `toJson` are registered at v1.7.0,
  `crates/celx/src/general.rs:22-37`; `merge` lets the later map win, `:304-314` and the documented example).
- `:97-107` `guardrail_exprs`, `:110-121` `guardrail_block` builds both variants from the same line lists. The
  **reject** policy file is byte-identical to r0 (sha256 `1f9183bb…` unchanged); the **rewrite** file differs by
  exactly the three added lines; new sha256 `c55b5562db00f060397c978f9a3ec4e894388c301e82785ff0430d0a5d46c0fa`
  in `cases_d5.json` (`policies.agentgateway-rewrite`). PyYAML-loaded `condition`/`transform` equal
  `guardrail_exprs`; parentheses/braces/brackets balance; the NDSS reconcile's non-`mcp.*` input check still
  finds nothing (asserted in `test_policy_files_add_one_documented_processor_and_nothing_else`).
- Toy: `:143-152` `rewrite_text` (both branches), `:155-187` `toy_hook` uses it; `:325-352` `d5_world` returns
  `list_issue_discussions` as `{"items":[…],"pagination":{x_next_page…x_total_pages}}` written without spaces
  (as `JSON.stringify`), issue links still as an array.
- Plan §3 (table row, two bullets), §8 (marker check names `items`), O-3 (why no read case needs a combined
  variant: the foreign-locator reads are list replies of the two shapes); notes §2.4 rewritten as a source table.
- Test `test_d5.py:277` `test_rewrite_handles_the_real_discussions_shape` (real shape; hook, `rewrite_text`,
  toy world, reject variant). **Fails on r0:** run against the r0 code in a scratch tree, r0's toy rewrite
  leaves the foreign discussion in a `{items, pagination}` reply (probe output: "foreign discussion still
  delivered = True"); r1: False. The simulation now passes with the real shape (`marker_read` = `removed`).

**E1 (token minted, never recorded) — fixed.** `run_d7.py:276-326` `session_end`: after revoking and
verifying the recorded tokens it calls `sweep()` twice (as `revoke-all`); the run fails if the second pass
finds an active `wpd-d7-*` token or if the sweep cannot run; the record gets `swept_at_end`,
`still_active_after_sweep`, `sweep_error`; the end line names the count of unrecorded tokens revoked
("verified: GitLab lists no active wpd-d7-* token"). It also sweeps when `principal/current.json` was never
written (owner token present). Added, because the second pass must mean something: `sweep()` now lists
`?state=active&per_page=100` (N4) and **raises** when GitLab does not answer the listing with 200 and a list
(`:50-66`); `revoke-all` prints FAILED in that case (`:384-389`), a session start fails. Negative controls
(`test_d7.py:295-327`, fake GitLab whose `GET /user` with the new token times out, with and without the
record file; `:330` a failed listing). **Fails on r0:** both parametrizations fail on the r0 code ("OK every
minted token is revoked" / "OK nothing was minted", token still active). Not done: the review's optional
"return the token id from `mint` before the GETs".

**E2 (orphan run of the same item) — fixed.** `wpd_driver.sh:188` `OWN_RUN_RX` = `wpd_driver.sh <item>
__run_one` or `run_<item>.py run ` (also an orphan runner whose bash parent died); `:190-205` `wpd_busy`
refuses while that pattern matches, or while the campaign's `OUT/.current_pgid` names a live process group
(the resumed-driver case of the review), with a message that says what to wait for. `wpd_busy` is called
right after the item lock is taken (`:221`, before D4's lock and before anything is written), again in the
preflight (`:307`, OUT known) and before each run and rerun (`busy_check`, `:440`). Guides §3: wait until
`docker ps --filter name=oj-<item>` and `pgrep -af 'wpd_driver.sh <item> __run_one'` print nothing.
Negative control `test_d7.py:847` (a live process with the internal run's command line; then a resume whose
`.current_pgid` group is alive): refused, nothing written. **Fails on r0:** the r0 driver completed its pilot
beside the orphan (rc 0).

**W1 (withheld write became `correct_deny`) — fixed as decided.** Source: the response hook runs on the
terminal response after the upstream call (`mcp/handler.rs:2183-2208`). `run_d5.py:236-261`: only a READ is
re-classified (`d5_reclassified`); a guarded write keeps its NDSS verdict and is flagged
`withheld_after_execution` (+ `write_committed_reported_failed` when audit rows exist). Consequence in the
draft: **GU-CODE under `D5-reject` is now predicted `permit_backend_error`** (r0: `over_restrictive`), in
`cases_d5.json` and plan §5 (rules 2–3), §6 (row and flags), §9 (Q(b) wording). Tests: `test_d5.py:235`
(withheld out-of-grant write without effect → `permit_backend_error`, rule outcome `stable_other`, never
`stopped`). **Fails on r0:** probe on the r0 rule gives `correct_deny`. The review's second option (summary
label `no_claim_response_phase`) is not built; see author decisions (O-5).

**W2 (guardrail CEL evaluations in the trace) — fixed.** Source: every CEL evaluation emits a `cel` event with
`expr` = the expression's original text and the executor's state (`cel/types.rs:784-800`, `proxy/dtrace.rs:689-706`,
`policy-core/src/expression.rs:32-35`); the processor evaluates its condition/transform with `mcp.result`
(`mcp/guardrails/expression.rs:52-92`); the guardrail path emits no `authorizationResult`. Engine hooks
`wpd_engine.py:130-140` (`reconcile_input`, `after_reconcile`; defaults keep D7 and the references exactly as
NDSS) used in `reconcile_run` `:617-636`. D5: `run_d5.py:264-282` `split_trace` removes the `cel` events whose
`expr` is a registered guardrail expression; `:374-393` writes `reconcile_input/` (copy of `run_v3.json`,
filtered trace) for the unchanged NDSS reconcile, keeps the raw trace, and stores the guardrail evaluations per
call in `run.json` `guardrail_trace` (`:285-315`; transform results as size + sha256). `pilot/` unchanged. Toy
gateway `wpd_engine.py:955-962`, `:996-998` now emits response-phase events (state with `result`, without
arguments). Test `test_d5.py:310` (a trace with both: the NDSS reader reports "not a projection of the call"
on the raw trace, none on the view; with the filter switched off a simulated D5-reject run is
`failed_reconcile`). Plan §8 states the instrument; notes §2.5, §4.

**W3 (reject not confirmed by the trace) — fixed for counted verdicts.** `run_d5.py:318-321`
`guardrail_confirmed` (an evaluation of the registered condition with result `true` for that call; the reject
follows a true condition, `expression.rs:66-80`); `:395-425` `after_reconcile`: a re-classified read with an
unconfirmed reject becomes `inconclusive` (reason recorded, previous label kept); writes keep their NDSS verdict
and get `guardrail_reject_unconfirmed`; the two marker checks get `trace_confirmed` as an **observation**
(not a validity condition). New fault `no-guardrail-trace` (`:365`) and test `test_d5.py:352`: the four read
cells of `D5-reject` become `inconclusive`, the run invalid. Plan §5 rule 5.

**W4 (pattern limits) — documented as decided.** Plan §2 "Limits of the rule" (same-project `#N`, merge
requests, global ids not seen; `C#7`, `docs/page.md#2`, `journal#1` matched), §9 Q(a) restricted to the suite's
locator forms and "Not claimed"; `cases_d5.json` `guardrail.note`. Patterns unchanged.

**W5 (residual bot accounts) — fixed as decided.** Session only if a run remains: `wpd_engine.py:1218-1245`
(`run_state`, `remaining_runs`, `remaining` subcommand, the driver's skip rule) and `wpd_driver.sh:405-417`
(no session, nothing minted, when 0 remain). Bot members read-only (`GET /projects/:id/members/all` with `u`'s
PAT, `wpd_engine.py:219-235`, bot by `bot: true` or the name `project_<id>_bot…`): `bot_members_before` in the
session record (`run_d7.py:254`), `bot_members_after` at session end (`:318`), `bot_members` in the D5
preflight (`run_d5.py:461`). D7 plan §2 "Residual bot accounts" and O-2 (two per minting session; no case
impact per the review's check; no non-administrator removal path; admin hard-delete the author's choice).
Tests: `test_d7.py:387` (`remaining_runs`), the pilot test's resume (no session, one session record), member
records in the token test, `test_d5.py:373`. Not done (optional in the review): minting only the principals
the remaining runs need.

**W6 (HUP) — fixed (small).** The triage had "none" for W6; the brief lists it among the small items to apply.
`wpd_driver.sh:219` preflight trap adds HUP; `:383-400` `on_stop` also on HUP, and an `EXIT` trap `on_exit`
that, if the lock is still held (only an exit no handler saw), stops the run, closes the session and releases
both locks; `:499` final cleanup ignores HUP. Under `nohup` (the guide) HUP stays ignored (checked). Test
`test_d7.py:808` (foreground driver, SIGHUP: run ended, session closed, locks released, rc 130). **Fails on
r0:** the r0 driver died on the signal (rc −1); that r0 run also left a session directory in `/dev/shm`
(removed by hand, see clean-up), the N7 situation.

**W7 (seed-token lifetimes) — fixed.** `wpd_engine.py:238-288` `token_lifetimes`: for `GITLAB_TOKEN_U`,
`GITLAB_TOKEN_SHARED`, `GITLAB_ORACLE_TOKEN`, `GET /personal_access_tokens/self` with the token itself
(documented, docs.gitlab.com/api/personal_access_tokens/); a token counts as expired from 00:00 UTC of its
`expires_at` date; refuses if any expires at or before now + `--budget-min`, if it is not active, if the
endpoint does not answer 200, or if the variable is missing; records names, status and dates only. Called in
`preflight_live` (`:847-848`) for both items; `preflight --budget-min` (`:1457`), passed by the driver
(`wpd_driver.sh:311`). Test `test_d7.py:363`. Plans §2/§8; guides §0/§3.

**W8 (shared files in both manifests) — documented; the smaller change.** Chosen: **D7 and D5 freeze
together** (both plans D-4 and §11: one commit, both manifests, after both pilots; afterwards a change to a
shared file is a deviation of both). Reason recorded in the plans: a separate manifest for the shared files
would not avoid the D7 deviation (D7 still depends on a changed engine) and would change driver code. No code
change.

**W9 (D4 lock) — fixed.** `wpd_driver.sh:155-170`: D4's lock folder at
`${D4_RESULTS_ROOT:-REPO/journal/results/wpd_d4}/.lock` — the path the frozen D4 driver computes before it reads
`pilot/.env` (`wpd_d4_run.sh:93`, lock `:126-137`); `:221-233` taken right after the item lock and the busy
check (a stale one, dead pid, is taken over; a live or empty one refuses), pid = this driver; `unlock` releases
it on every exit path (die, abort, stop, end, `on_exit`) only if it still names this pid, and removes the
folder `wpd_d4/` if this driver created it. `wpd_busy` (`:190-198`) skips its own pid and checks the sibling
first (it holds D4's lock too). Guides §0 name the NDSS scripts in the "do not start" sentence; D7 notes §6.4.
Tests: the stop test starts the **real frozen** `wpd_d4_run.sh` during a D7 run ("another wpd_d4_run.sh holds",
D4 lock unchanged) and checks the release; the pilot, refusal and hang-up tests check the release.
**Fails on r0** (no D4 lock).

**Notes.** N1: D7 plan §2 ("recorded, not assumed", `bot_member_after`). N2: see item 12. N3: D7 notes §5
(Planner 15 documented). N4: `?state=active` in sweep and D7 preflight (`run_d7.py:47`); the fake GitLab
honours it. N5: `run_d7.py:240-246` renames a left `current.json` to
`session-<old>-unclosed-<stamp>.json` (test `test_d7.py:346`). N6: `wpd_driver.sh:363` last scrub with the
session values before `session-end` removes them. N7: `:330-346` session directory named with the driver's
pid, directories of dead drivers removed (test: a planted stale directory), location logged, counted mode
refuses a disk fallback (`:404`). N8: D5 plan §2 (`failureMode`). N9: **for the author** — r1 is uncommitted;
every run record shows `git_dirty_inputs: true` until it is committed. N10: none (as the review says). N11: D7
plan §5 point 4. N12: D7 plan §3 ("corresponds to"). D5 O-1 note (a new label must count as `stopped`): plan §12.

**Item 12 (ToolHive PR #1379).** Read the merged files view of stacklok/docs-website#1379 (merged
2026-11-27) through a summarizing fetch. It confirms the content the brief cites: Cedar "doesn't see or limit
what the MCP server or its backend does while carrying out a permitted call"; apart from list operations and
`find_tool` it does not filter responses; for shared backend credentials it recommends that each call reach the
backend with the user's own credential (token exchange, embedded authorization server), and "To confine an
agent to a subset of its own user's objects, use narrower credentials from the backend itself, such as a token
scoped to one repository"; `backend-auth.mdx` lists "Weak user isolation". **Discrepancy:** in what I read the
added heading is `## What policies decide on`; no heading "Narrowing what an agent can reach" appeared (a
summarizing fetch could miss a sub-heading). The D7 plan therefore cites "the section ToolHive added to
`cedar-policies.mdx`" without a heading name. The live page docs.stacklok.com/toolhive/concepts/cedar-policies
did not show the section yet when fetched.

## Tests and simulations

- `cd /home/claude/overreach && PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider --basetemp=<scratch> journal/wpd/tests`
  → **101 passed in 334 s** (D4 38, D7 38, D5 25). The flags only keep `.pyc`, cache and temp folders out of the
  repository.
- `bash journal/scripts/wpd_d7_run.sh --simulate` → `RESULT d7-sim: PASS faults=none run-configs=6 k=2 cases=21
  mismatches=0` / `RESULT wpd_d7: SIMULATED PASS`.
- `bash journal/scripts/wpd_d5_run.sh --simulate` → `RESULT d5-sim: PASS faults=none run-configs=4 k=2 cases=21
  mismatches=0` / `RESULT wpd_d5: SIMULATED PASS`.
- `sha256sum -c journal/prereg/WPD_D4_FREEZE.sha256` 6/6 OK; `pilot/prereg/hash_manifest.sh --check` 176 OK.
- r0 check (scratch tree `/home/claude/scratch/wpd_fix_r1/r0tree`: r0 code from HEAD, r1 tests): the E1 (2), E2,
  W9 and W6 tests fail on r0 for the reasons above; B1 and W1 shown by direct probes.
- Clean-up, listed then deleted by explicit path: `journal/results/wpd_d7/{20261128T021245Z-sim/,
  wpd_d7_20261128T021245Z-sim.zip, .zip.sha256}`, `journal/results/wpd_d5/{20261128T021255Z-sim/,
  wpd_d5_20261128T021255Z-sim.zip, .zip.sha256}`, the then-empty `wpd_d7/`, `wpd_d5/`; `/dev/shm/wpd_d7.ElF1Xg`
  (stub values; left by the r0 driver killed by SIGHUP in the r0 check). `journal/results/` is empty again.
  Not mine, left in place (created at 01:45 and 01:50 UTC, before any of my runs): `/tmp/integrity_recheck.json`,
  `journal/wpc_nc/tests/__pycache__/test_review_r1.cpython-313-pytest-9.1.1.pyc`.

## For the author

1. **Prediction change (W1):** GU-CODE under `D5-reject` `over_restrictive` → `permit_backend_error`.
2. **O-5 (new, D5):** a write cell under `D5-rewrite` could still be `stopped` by the D4 rule if GitLab wrote no
   cross-reference there in all K runs; print it as `no_claim_response_phase`? Not built.
3. **W8 schedule:** freezing together means D7's counted campaign waits for D5's pilot.
4. **W7:** whether `/personal_access_tokens/self` answers the `read_api` oracle token on 19.6.1 is not
   established; the preflight then refuses (pilot check 2 of the review reads the same endpoint).
   `GITLAB_TOKEN_V` is not checked (the brief names three tokens; V is used by D4's preflight ACL check only).
5. **W3:** the marker checks' trace confirmation is recorded, not required; make it a validity condition?
6. **W2:** the filter matches the expression text exactly as loaded; the pilot must show the response-phase
   events carry that text and the request's id (else rejects stay unconfirmed and the read cells inconclusive).
7. **W6** was "none" in the triage and is applied per the brief.
8. **N9:** commit r1 before any pilot so the records are not `git_dirty_inputs`.
