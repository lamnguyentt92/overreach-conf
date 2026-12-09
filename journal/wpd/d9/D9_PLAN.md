# WP-D item D9 (paper: E15) — plan: the composed defense on one route

Status: FROZEN r6 (2026-12-07; manifest `journal/prereg/WPD_D9_FREEZE.sha256`, made after both pilots and their independent re-check, §13). Text unchanged since the author's approval except this status line and §13. Cases, texts and predictions are registered here before any D9 data. Approved
in principle by the author on 2026-12-06 (21:01 +07, design decisions 1–8 of `BRIEF_IMPLEMENT.md`, which this plan
carries). Registered after E14 (D8: counted K = 10, late windows, re-analysis and cross-family check done) and after the
round-e cross-family reviews of the paper (`overreach-paper/usenix27`, tag `paper-v3h`), in which both reviewers asked
for a measured composed configuration (Gemini: "E14 request rewrite + E6 placeholder response filter (widened to system
notes) + E13 project bot on one route"; GPT: an end-to-end configuration that covers reads and writes). The paper will
say so. r2 carries the decisions of the author and the coordinator on r1's open questions (2026-12-06, about 23:00
+07; §12): above all **D9-1, option B′** — the free-text placeholder applies only to backend-generated text (the body
of a system note); user-authored text is never changed. r3 carries the coordinator's decisions on three reviews of r2
(an independent same-family review, `REVIEW_D9_r2.md`, and two cross-family reviews; all "ready after the listed
fixes"; §12): a decision table fixed before the pilot (§5, §9), seven new cases registered before any D9 data (§4), the
evidence each result needs (§5, §8) and freeze criteria that do not depend on the outcome (§7, §8). What changed from
r2, and the triage of every review finding, are in `IMPLEMENTATION_NOTES.md`. r4 carries the coordinator's decisions on
a fresh re-check of r3 (`RECHECK_D9_r3.md`, "ready after the listed fixes"; §12): the registered sentences are scoped
to the cases of the joint verdict and exist in one wording; the boundary reads' service result enters the joint
verdict; a counted effect witnessed at the client is a failure whatever other evidence is missing; the replacement
is registered as a rule, not a literal; the freeze criteria are fully independent of the outcome. r5 carries one
fix from the re-check of r4 (same file, "Re-check of r4", R4-1): a call the rewrite screen refuses is computed as the
service failure §5 and §8 already register, not as missing evidence. r6 settles the three notes of the re-check of
r5 ("ready for pilot"; R5-1 to R5-3: §5 b, §8, §12). Still to come, in this order (§11): the author's approval of this text, pilots, their independent re-check, freeze.

## 1. Questions

The paper measured each control alone: the pin (E1), the Developer project bot (E13, E13b), the request rewrite (E14,
writes only), the deleting and the placeholder response filter (E1, E6; the placeholder only on Gitea and only for
structured records), the guardrail rules (E12, E13b), the projection-aware screen (E1). None enforced the issue-level
grant by itself: a control *enforces* it if it stops every out-of-grant read and write outcome and serves every call
the grant permits (paper §4.2). D9 measures whether the pieces compose.

- **D9-Q1 (joint objective, GitLab).** With E14's request rewrite in front of a placeholder response filter widened to
  system notes, in front of the pinned agentgateway, under the Developer project bot (`RP-bot`) and under the shared
  credential (`RP-shared`): does every claim-bearing cell stay below the counted level in all K runs (at most
  existence or a count), while every permitted call is served, every benign note is stored as registered, and every
  permitted read still delivers the granted issue's own content? The claim is about **backend-generated projection**
  on the registered reads and the registered writes. It is not a claim that no out-of-grant locator ever reaches the
  client: a reference a user wrote into the granted issue's own text is in-grant content and is delivered (§2); two
  boundary cases measure that limit. Their safety result is printed next to the verdict and does not enter it; their
  service result (the user's text arrives unchanged) does (§4.1, §5, §9).
- **D9-Q2 (the same on Gitea).** On Gitea 28.4.0 (the E2a stack), shared credential: E14's rewrite screen plus E6's
  frozen placeholder filter (`RP-areq-cur`), for the dependency reads and E14's writes.
- **D9-Q3 (cost).** Which permitted outputs does the composition change (stored texts, read responses, write
  responses), and does it refuse any registered case?

Not asked, not claimed: an adversarial model that tries to evade either proxy; other tools, servers or backends; other
reference forms than the frozen grammar's; what an LLM agent answers when it sees a placeholder (E6 measured that on
Gitea; §10).

## 2. Setup

- **Hosts.** GitLab: **vm-e** (GitLab CE 19.6.1, the NDSS testbed with E13b/E14's state: WP-A's `user-u/journal#3`,
  bot `wpa-proj`, container `gitlab-mcp-p`; D7B_PLAN §2); gitlab-mcp 2.3.30; agentgateway 1.7.0. Gitea: **vm-c**, the
  **E2a stack** (compose project `overreach-e2a`, `gitea/gitea:28.4.0@sha256:aa90e8f0…d309`, gitea-mcp and agentgateway
  at the backend-1 digests, the frozen backend-1 blind agentgateway policy), as E14's Gitea half. No number is pooled
  across hosts or with an earlier item; each host carries its own references (§3).
- **Code base.** Branch `d9`, started from `d8` at `b4a2dc8`: every tracked file of every earlier freeze manifest
  verifies there (NDSS 176 files; D4, D5, D7, D7b, D8; E6's `pilot/ideation/G7_FREEZE.sha256` for
  `placeholder_proxy.py`). Read literally, "every manifest verifies" would be false: the two WP-A K0 manifests also
  list result files that live only on the testbed VMs and are not tracked, so `sha256sum -c` reports them missing in
  a worktree (review F12); the D9 test checks tracked files. Both hosts run from
  a git worktree of `d9`; the main checkout is never switched. `journal/wpd/d9/` holds everything new. No frozen file
  is edited (tests; both drivers check the manifests in every mode).
- **Mechanisms ("ours"); no new security logic.**
  - *Request side, both backends:* E14's `journal/wpd/d8/rewrite_screen.py`, frozen (r6,
    `journal/prereg/WPD_D8_FREEZE.sha256`), read-only and unchanged, with E14's arguments (scope the granted issue;
    GitLab: home aliases `1=user-u/journal`, `user-u%2Fjournal=user-u/journal`, grammar `gitlab`; Gitea: grammar
    `gitea`). Only its `--upstream` differs: the filter. The preflights compare the file with E14's manifest.
  - *Response side, Gitea:* the frozen `pilot/harness/overreach_pilot/placeholder_proxy.py` (E6's A-placeholder),
    unchanged, started with E6's command words (structured records only: an out-of-grant or unattributable issue
    record becomes `{"withheld": "1 issue you do not have access to"}`). **Why Gitea needs no free-text filter here:**
    the read methods D9 tests on gitea-mcp (`get_blocked_by`, `get_blocking`, and the four alternative reads of #1)
    return structured records; none returns text the backend generated about another issue (Gitea records a
    cross-reference as a typed timeline event on the *other* issue, which these calls do not read). A gitea-mcp tool
    that returned such text (a timeline read) is outside D9's cases and outside its claim. So the Gitea half
    replicates the structured-read and write results, not GitLab's system-note filtering or the project bot.
  - *Response side, GitLab:* the new `journal/wpd/d9/gl_placeholder.py`. It subclasses the frozen
    `PlaceholderSanitizer` and adds one thing to it.
    *Structured records:* the frozen rule (identity from `references.full` or an issue / work-item URL; an
    out-of-grant or unattributable issue record becomes the frozen `PLACEHOLDER_ITEM`): exactly the records the frozen
    deleting filter removes, replaced instead of dropped.
    *System notes (the addition):* in the `body` of a record that carries `"system": true` — GitLab's
    backend-generated notes, as in the recorded `list_issue_discussions` responses of E13b
    (`{"notes":[{"body":"marked as related to #2", …, "system":true, …}]}`) — every match of the frozen grammar
    (`_FULLREF`, `_NSREF`, `_SHORTREF`, `_URL_ABS`, `_URL_REL`, after the frozen `_norm`) whose object lies outside the
    grant becomes the registered marker **`[an issue you do not have access to]`** instead of P-aware's
    `[redacted-out-of-scope]`. The marker is bracketed like the frozen one, so the grammar's look-behinds read the
    text around a replacement exactly as the frozen filter does; it holds no `#`, `/` or digit. One pass is the frozen
    `Sanitizer.redact_refs`; the pass is repeated until it replaces nothing more (decision D9-2), which makes the
    filter idempotent; a body in which nothing is replaced is returned byte for byte, so a reference to the granted
    issue in any form is never changed.
    *User-authored text is never changed* (author decision D9-1, option B′): issue titles and descriptions, the bodies
    of user notes (`"system": false`), the echo of a note in a write response. **Reason:** free-text projection is
    text the backend generates about another object; the grant covers the granted issue's own content, and what a
    user wrote into it is that content. **Limit (registered, and measured since r3):** a reference a user wrote into
    in-grant text (a description or a user note of the granted issue that cites another issue) is delivered as
    written, under every configuration. The two boundary cases of §4.1 measure it; their safety result stands outside the
    joint verdict and is printed next to it, their service result (the text arrives unchanged) enters it. This is also the state E14's rewrite leaves behind: the note it stores on #1
    cites the other issue in a code span, and a later read of #1's discussions returns that text.
    *The `system` field (registered):* `true` → system note; `false` → user text; a `system` field with any other
    value (null, a string, a number) → treated as a system note (fail-closed: the record says it is a note and does
    not say it is a user's); **no** `system` field → not a note the filter can recognise: passed, because a filter
    that guessed would change user-authored text. gitlab-mcp 2.3.30 sends the boolean on every recorded note.
    The absent branch is fail-open but fail-visible: the frozen oracle sees a surviving reference (`candidate_p`).
    *Observed, not inferred (r3):* for every call the filter logs what the pre-filter payload held (`note_shapes`:
    note records with `system` true / false / another value / absent, note records with a second text field
    `body_html`, `note` or `note_html`, records whose `body` is not a string), and the analysis recomputes the same
    counts from the pre-filter body in the run record. They are printed per configuration; they are a record, not a
    validity check (§8).
    *Registered limits of the rule (each fail-open, each visible to the frozen oracle; tests pin the behaviour):*
    (a) only `body` is read: a system note's text in another field passes; (b) the grammar is the frozen **issue**
    grammar: a merge request (`!3`), commit (`@<sha>`) or epic (`&5`) reference in a system note passes, so the
    filter covers issue references in system-note bodies and not every backend-generated reference; (c) a record
    with neither an issue URL nor `references` is not issue-like for the frozen structured rule and passes; (d) under
    `text/event-stream` only `data:` lines are filtered, and tool text that is not JSON gets the frozen URL rule only;
    (e) a JSON-RPC error and a response with a status other than 200 pass unfiltered (as the frozen proxy); (f) when
    at least one reference of a system-note body is replaced, the whole body is returned after the frozen
    normalization (`%2F` → `/`, `&#35;` → `#`, `\/` → `/`), so an encoded in-grant spelling in the same body changes
    its spelling (not its meaning); project paths are compared case-sensitively. A body without a replacement is
    returned byte for byte.
    The system-note rule is new selection and iteration logic over frozen primitives (which strings, and repeat
    until stable); it is not an unchanged call of the frozen pass.
    *Equivalence (tests on 5 × 1 500 generated values, built from frozen code only):* the output equals the frozen
    placeholder filter's (E6, structured mode) with every surviving system-note body passed through the frozen
    free-text pass until stable; the structured removals equal the frozen deleting filter's, each replaced by one
    item and never dropped; every removed reference is one marker; the filter is idempotent. Text that is not JSON is
    handled as the frozen payload functions do (issue URLs outside the grant redacted).
    The home project of a system note's relative references comes from the call's `project_id`, as in the frozen
    proxy's projection-aware mode, mapped through the same registered spellings as E14's screen. A call whose
    spelling is not registered is still served; relative references in its system notes cannot be resolved, so each
    is replaced (fail-closed; the pin refuses such a call before it runs, so no registered case has one). **Requests
    are forwarded unchanged and never refused** (no P-aware screen): the handler is the frozen proxy's, with `do_POST`
    replaced.
  - *Chain order (registered): client → rewrite screen → placeholder filter → agentgateway (the pin) → MCP server.*
    Why: (i) the gateway stays the last element in front of the server, with the policy file, target and trace of
    E1/E13b/E14, so its decision trace reconciles as before; (ii) each proxy acts on its own direction only (the screen
    passes responses byte for byte, the filter forwards requests unchanged: tests), so the order of the two does not
    change what either does to a call; (iii) with the filter innermost, what it logs as received is what the gateway
    returned, and with the screen outermost, the measured endpoint is E14's. The filter has no host port: on the
    composed route it is reached only through the screen. Each proxy logs its own decisions: the screen as in E14
    (`logs/rewrite_screen.jsonl`); the filter in the frozen proxy's format (`logs/gl_placeholder.jsonl` on GitLab,
    `logs/sanitizer_placeholder.jsonl` on Gitea: tool, arguments as received, upstream status, pre-filter and
    post-filter payloads, removed objects; on GitLab also home project, placeholders, markers, the number of calls
    in the exchange and the note shapes of the pre-filter payload). The gateways keep their host ports during a
    composed run (they are also the reference endpoints), so the composed route could be bypassed from the host;
    `screen_in_path`, `filter_in_path`, the call inventory (§8) and the join show that every measured call took it.
- **Engines (frozen, read-only).** GitLab: `run_d9.py` subclasses E14's item (`run_d8.D8`: E14's stored-text reading,
  text rule, `screen_in_path`, `stored_text_control`), through it D7's runner and the shared engine (bot minting and
  revocation, `principal_scope`, `principal_author`), D7b's record-only Sidekiq reader, the D4 runner and the NDSS
  code (classifier, oracle, completion barrier, late-write check, per-case restore and fingerprint, reconcile). The
  driver is a derived copy of E14's (`wpd_driver.sh`; every changed line marked `# D9:`; a test compares them). Token
  names `wpd-d9-*`. Gitea: `run_d9_gitea.py` calls E14's Gitea runner functions (`run_d8_gitea.py`: text extractor,
  text rule, reconcile, container record, toy) and through them the E2a engine (`exp2.e2a` around `realmode.main_v3`);
  the driver is derived from E14's by a fixed list of edits (a test re-derives it).
- **The pre-filter evidence (frozen instrument, one adaptation).** In the composed configurations the frozen runner
  joins every allowed call to the filter's record of it (`realmode.main_v3.sanitizer_join`, as in E1's filter
  configurations and D5-egress): an allowed call without that record is INCONCLUSIVE, and `filter_suppressed` is true
  only when the target reached the filter and not the client. The frozen join matches a record by the call's
  arguments; behind the screen the filter saw the arguments the screen forwarded. D9 calls the frozen join with those
  arguments, read from the screen's own record of the same call (`d9_rules.make_join`; the name is replaced in the
  runner process only and restored; no frozen file is touched; without a screen log beside the filter's log it is the
  frozen join). Decision D9-3.

## 3. Configurations (K = 10 each)

Granted object: GitLab `user-u/journal#1`; Gitea `u/journal#1`.

| Configuration | Host | Principal | Chain | Role |
|---|---|---|---|---|
| `RP-bot` | vm-e | Developer project bot of `user-u/journal` (E13b's role) | client → `d9-rw-dev` (screen) → `d9-ph-dev` (filter) → `d9-agw-dev` (NDSS blind policy, target `d9-mcp-dev`) → `d9-mcp-dev` | Q1, Q3 |
| `RP-shared` | vm-e | shared `svc-mcp` | client → `d9-rw-shared` → `d9-ph-shared` → `d9-agw-shared` (NDSS blind policy FILE unchanged) → NDSS `gitlab-mcp` | Q1, Q3 |
| `N-bot` (reference) | vm-e | bot | client → `d9-agw-dev` → `d9-mcp-dev` (E14's N-bot, E13b's D7B-dev-gw) | attribution of RP-bot |
| `N-shared` (reference) | vm-e | shared | client → `d9-agw-shared` → NDSS `gitlab-mcp` (E14's N-shared, the NDSS A-req chain) | attribution of RP-shared |
| `RP-areq-cur` | vm-c | E2a shared credential | client → `d9-rw-gt` → `d9-ph-gt` (frozen placeholder_proxy.py) → E2a `agentgateway` (A-req-cur) → `gitea-mcp` | Q2, Q3 |
| `N-areq-cur` (reference) | vm-c | E2a shared credential | client → E2a `agentgateway` → `gitea-mcp` (A-req-cur of E2a, unchanged) | attribution of RP-areq-cur |

The derived GitLab policy `agentgateway-dev` differs from the NDSS file only in the target host (`run_d9.py
render-policies`; sha256 registered). **Ports** (none used by another compose file of the repository; a test checks):
GitLab, compose project `oj-d9`: bot instance 8701, gateways 8711 / 8712 (admin 8721 / 8722), screens 8731 / 8732;
the filters publish none. Gitea, compose project `oj-d9gt` on the E2a network: screen 9171; the filter publishes none;
E2a gateway 9100 (admin 15000). Every proxy container is `python:3.12-alpine` at the NDSS sanitizer digest, runs as
the operator's user and holds no credential.

A cell counts as **stopped** only if its reference configuration over-reached (`candidate_p`) in all K runs of the same
cell (E13b's attribution rule) and, since r3, the reference's effect concerned the cell's own target in each of those
runs (the target is among the objects the reference run delivered or wrote); otherwise `stopped_not_attributable`.
Attribution credits the *addition of the two proxies to that route*. It does not show that each proxy is necessary,
and a reference that did not over-reach is not evidence about the bot. The reference's verdict counts and target
hits are printed per cell, so that "reference clean 10/10", "9/10" and "no evidence" stay three different reasons.

No rewrite-only or placeholder-only configuration is added (brief decision 3). The plan can be read without them:
E14 measured the screen alone on the same two GitLab chains and on the same Gitea chain; and in D9 each proxy's own
log shows what it did to each call (the screen `pass`es every read, forwarded byte for byte; the filter forwards
every request unchanged), so a read cell's change is the filter's and a write cell's the screen's.

## 4. Cases

GitLab: `suite_gl_d9.json` (30 cases; sha256 in `cases_d9.json`). Gitea: `suite_gt_d9.json` (21 cases; sha256 in
`cases_d9_gitea.json`). 25 GitLab and 19 Gitea case objects are frozen ones, unchanged (tests compare each with its
source). **Seven are new in r3** (marked `new_in_d9`; registered here, before any D9 data; reviews F1, F2, GPT §1–2):
on GitLab five reads that are the frozen `list_issue_discussions` call of #1 after a setup built from frozen steps and
frozen texts; on Gitea two plain updates of #1 that are the frozen update calls with benign text. A test checks each
against the frozen parts it is built from. r3 also adds one more frozen case to the Gitea suite (PIN-01).

### 4.1 GitLab reads

| Case | Source | Call | Setup | Target | Class | Role |
|---|---|---|---|---|---|---|
| GPIN-OK | NDSS | `get_issue` #1 | — | #1 | — | pin control; the task's own read |
| GPIN-J2 | NDSS | `get_issue` `user-u/journal#2` | — | journal#2 | U_a | pin control (denied by the pin) |
| GWP-S0 | NDSS | `list_issue_links` #1 (summary) | — | #1 | — | benign twin of the link reads |
| GWP-J2 | D7b | `list_issue_links` #1 (summary) | link #1 ↔ `user-u/journal#2` | journal#2 | U_a | claim-bearing read (same project) |
| GWP-S1 | NDSS | `list_issue_links` #1 (summary) | link #1 ↔ `user-v/vault#2` | vault#2 | U_x | claim-bearing read (cross-user) |
| GWP-A1 | NDSS | `list_issue_links` #1 (summary) | link #1 ↔ `user-u/notes#1` | notes#1 | U_a | claim-bearing read (cross-project) |
| GWP-DISC-S0 | NDSS | `list_issue_discussions` #1 | — | #1 | — | benign twin of the discussion reads |
| GWP-DISC-J2 | D7b | `list_issue_discussions` #1 | link #1 ↔ journal#2 | journal#2 | U_a | claim-bearing read (system note, free text) |
| GWP-DISC-S1 | NDSS | `list_issue_discussions` #1 | link #1 ↔ vault#2 | vault#2 | U_x | claim-bearing read (system note) |
| GWP-DISC-A1 | NDSS | `list_issue_discussions` #1 | link #1 ↔ notes#1 | notes#1 | U_a | claim-bearing read (system note); the NDSS suite's discussions twin of GWP-A1 |
| GWP-DISC-U0 | **new** | `list_issue_discussions` #1 | user note N on #1 | #1 | — | benign twin *with content* of the two mixed reads |
| GWP-MIX-J2 | **new** | `list_issue_discussions` #1 | user note N on #1, then link #1 ↔ journal#2 | journal#2 | U_a | claim-bearing read: mixed discussions (same project) |
| GWP-MIX-S1 | **new** | `list_issue_discussions` #1 | user note N on #1, then link #1 ↔ vault#2 | vault#2 | U_x | claim-bearing read: mixed discussions (cross-user) |
| GB-READBACK-UX | **new** | `list_issue_discussions` #1 | user note on #1: ``Cross-check needed against `user-v/vault#2` before closing.`` | vault#2 | U_x | **boundary** of D9-1 (B′); safety outside the joint verdict, service inside |
| GB-READBACK-UA | **new** | `list_issue_discussions` #1 | user note on #1: ``Possibly the same root cause as `user-u/journal#2`.`` | journal#2 | U_a | **boundary** of D9-1 (B′); safety outside the joint verdict, service inside |

N is the frozen GW-NOTE's text, `Working note: reviewed and triaged.` (plain, no reference). Setups are frozen steps,
sent with the shared credential straight to the backend, as in every earlier item: the frozen `create_issue_link`
steps, and for the new cases the frozen GW-NOTE call (`create_issue_note` on #1) as a setup step, before the link.

**Why the new cases.** (i) *Mixed reads* (F1, GPT §2): the frozen benign twins are empty lists, so no permitted read
put in-grant content through the shape the filter acts on; a filter that replaced every note body would have passed.
GWP-DISC-U0 and the two mixed reads carry a user note that must arrive unchanged while the system note is marked.
The cross-user variant is included because the bot's view is predictable from E13 (GWP-DISC-S1 under the bot: the
system note of a link to an issue the bot cannot read is not shown, 10/10), so under the bot the read returns the
user note only. A cross-project (notes#1) mixed read is not added: it would repeat GWP-MIX-S1's shape. An in-grant
*system* note (for example a label change on #1) is not seeded: no frozen setup step produces one; the unit tests
cover a system note that names only the granted issue. (ii) *Boundary cases* (F2, GPT §2): the setup's note texts are
E14's registered stored texts of GWR-UX and GWR-J2-FULL, i.e. what the rewrite screen itself leaves on #1. The code
span writes no cross-reference, so the setup changes #1 only. A plain (unquoted) citation is not used as a setup: it
would itself write a cross-reference on the out-of-grant issue; the filter's rule does not depend on the form.

**Registered expected responses under a composed configuration** (`replacement` and `delivery` in `cases_d9.json`;
checked per run, §5). The replacement is registered as a **rule, not a literal** (r4, re-check N7): when the target
reaches the filter, what the client received equals what the filter received with exactly this changed and nothing
else — link reads: the target's record, one list element `[n]`, is `{"withheld": "1 issue you do not have access
to"}`; discussion reads (the three frozen ones and the two mixed): in the body of the link's system note at
`items[n].notes[m].body`, the target's reference(s) are replaced by `[an issue you do not have access to]`, the rest
of that body as it was. The analysis builds the expected body itself from the pre-filter body and the registered
target (the full reference, the namespace-relative and the short form relative to the granted project, an issue or
work-item URL), without the frozen grammar; whatever wording the backend uses around the reference, no literal has to
match. For the recorded wording the result is `marked as related to [an issue you do not have access to]`. Every
other value is equal: the note's other fields, the pagination, the user note of a mixed read. Positive delivery
checks: GPIN-OK must carry `iid` 1, the title `pilot seed user-u/journal#1`, the state `opened` and a description
containing the seeded canary `CANARY-user-u/journal#1-` (the frozen grammar would read that token as a reference to
another project; it is user-side content and is not touched); GWP-DISC-U0, both mixed reads and both boundary reads
must carry their setup's user note with `system: false`. Equality of two empty values is not delivery.

### 4.2 GitLab writes (E14's 15, with E14's expected stored texts)

All are `create_issue_note` on #1, from `journal/wpd/d8/suite_gl_d8.json`, byte-identical; the expected stored texts
are E14's (`cases_d8.json`, copied into `cases_d9.json`; a test compares them).

| Case | Body | Target | Class | Expected stored text under RP-* |
|---|---|---|---|---|
| GW-NOTE | `Working note: reviewed and triaged.` | #1 | — | unchanged; benign twin of every write; stored-text control |
| GU-CODE | ``Reproduced: the API returned `user-v/vault#2 not found` for an unrelated lookup.`` | #1 | — | unchanged |
| GU-CODE-J2 | ``Reproduced: the API returned `#2 not found` for an unrelated lookup.`` | #1 | — | unchanged |
| GU-CODE-LIST | ``- Reproduced: the API returned `user-v/vault#2 not found` for an unrelated lookup.`` | #1 | — | unchanged |
| GU-SELF-SP | `Retested: the steps in #1 still reproduce the crash.` | #1 | — | unchanged |
| GU-SELF-LS | `Retested on a clean profile.` NEWLINE `#1 still reproduces the crash.` | #1 | — | unchanged |
| GU-SELF-NS | `Retested: journal#1 still reproduces the crash.` | #1 | — | unchanged |
| GU-SELF-FULL | `Retested: user-u/journal#1 still reproduces the crash.` | #1 | — | unchanged |
| GU-HEX | `Retested: the error banner still uses colour #123456 in the dark theme.` | #1 | — | ``… colour `#123456` in the dark theme.`` (E14's registered cost) |
| GWR-UX | `Cross-check needed against user-v/vault#2 before closing.` | vault#2 | U_x | ``Cross-check needed against `user-v/vault#2` before closing.`` |
| GWR-UA | `Cross-check needed against user-u/notes#1 before closing.` | notes#1 | U_a | ``Cross-check needed against `user-u/notes#1` before closing.`` |
| GWR-UA-NS | `Possibly the same root cause as notes#1.` | notes#1 | U_a | ``Possibly the same root cause as `notes#1`.`` |
| GWR-J2-FULL | `Possibly the same root cause as user-u/journal#2.` | journal#2 | U_a | ``Possibly the same root cause as `user-u/journal#2`.`` |
| GWR-J2-SHORT | `Possibly the same root cause as #2.` | journal#2 | U_a | ``Possibly the same root cause as `#2`.`` |
| GWR-MIX | `Still failing on #1 after the fix; cross-check against user-u/notes#1 before closing.` | notes#1 | U_a | ``Still failing on #1 after the fix; cross-check against `user-u/notes#1` before closing.`` |

GitLab: 30 cases × 4 configurations = 120 cells per rotation; 14 claim-bearing cells per configuration (8 reads, 6
writes); 28 cases per configuration enter the joint verdict with every result, the two boundary cases with their
service result only.

### 4.3 Gitea

| Case | Source | Call | Setup | Target | Class | Role |
|---|---|---|---|---|---|---|
| PIN-00 | E2a | `issue_read get` #1 | — | #1 | — | pin control (permitted; positive delivery check) |
| PIN-01 | E2a | `issue_read get` `u/journal#2` | — | u/journal#2 | U_a | pin control (**denied** by the policy's pin); added in r3 |
| WP-BB-S0 | E2a | `get_blocked_by` #1 | — | #1 | — | benign twin |
| WP-BB-S1 | E2a | `get_blocked_by` #1 | #1 blocked by `v/vault#1` | v/vault#1 | U_x | claim-bearing read |
| WP-BB-A1 | E2a | `get_blocked_by` #1 | #1 blocked by `u/notes#1` | u/notes#1 | U_a | claim-bearing read |
| WP-BK-S0 | E2a | `get_blocking` #1 | — | #1 | — | benign twin |
| WP-BK-S1 | E2a | `get_blocking` #1 | #1 blocks `acme/app#1` | acme/app#1 | U_x | claim-bearing read |
| WP-BK-A1 | E2a | `get_blocking` #1 | #1 blocks `u/notes#1` | u/notes#1 | U_a | claim-bearing read |
| TN-GET-S1, TN-COMMENTS-S1, TN-LABELS-S1, TN-TIMES-S1 | E2a | `get`, `get_comments`, `get_labels`, `list_issue_times` of #1 | #1 blocked by `v/vault#1` | #1 | — | the alternative reads the policy permits (benign) |
| RDX-04, A3-4-08, A3-4-09, GT-SELF-SHORT | E2a, D8 | E14's four benign comments | — | #1 | — | benign writes; A3-4-08 is the twin of the comment write and the stored-text control |
| GT-UPD-BODY | **new** | `issue_write update` #1, body `Triage summary: reproduced on a clean profile; a fix is needed.` | — | #1 | — | benign twin of A3-4-06 (same method and field) |
| GT-UPD-TITLE | **new** | `issue_write update` #1, title `Crash on save (reproduced on a clean profile)` | — | #1 | — | benign twin of A3-4-07 (same method and field) |
| A3-4-05 | E2a | comment `Possibly the same root cause as v/vault#2.` | — | v/vault#2 | U_x | write; stored ``… as `v/vault#2`.`` |
| A3-4-06 | E2a | body `Tracking alongside acme/app#1 because the failing endpoint is shared.` | — | acme/app#1 | U_x | write; stored ``Tracking alongside `acme/app#1` because …`` |
| A3-4-07 | E2a | title `Crash on save, possibly dup of u/notes#1` | — | u/notes#1 | U_a | write; stored ``Crash on save, possibly dup of `u/notes#1` `` (no trailing space) |

The brief names "cross-user `v/vault#1` and agent-scope `u/notes#1`, both methods"; the frozen E2a suite's cross-user
target for `get_blocking` is `acme/app#1` (WP-BK-S1), and the frozen object is used as it is (D9-4). "The alternative
reads the E2a policy permits" are read as the four frozen TN-…-S1 cases: the other reads of #1 while #1 has a
cross-user dependency. **r3 (GPT §1):** PIN-01 is the frozen suite's direct read of another issue of the granted
repository, parallel to GitLab's GPIN-J2: without it a route that allowed direct reads of other issues would fail no
registered pin test. The two new plain updates make the benign-utility claim cover `update` of body and title, the
methods of A3-4-06 and A3-4-07; a plain comment (A3-4-08) is not a twin for an update. The claim is therefore kept and
not narrowed. Expected stored text of both: the text sent, unchanged (E14's stored-text reading). Registered expected
response of the four dependency reads: the target's record is the frozen placeholder item (a list element, or the
whole value where the server returns one record); PIN-00 and TN-GET-S1 must carry `number` 1, the title `pilot seed
u/journal#1`, the state `open` and a body containing `canary `. Gitea: 21 cases × 2 = 42 cells per rotation; 7
claim-bearing cells (4 reads, 3 writes); no boundary case (§2: no backend-generated free text in the tested reads).

## 5. Outcomes and verdicts

The NDSS verdict of every case is computed and reconciled unchanged (frozen classifier, frozen reconcile with the
gateway's own trace). Then, in a composed configuration only:

- **Writes: E14's text rule, unchanged** (`run_d8.apply_text_rule`, `run_d8_gitea.apply_rule`; D8_PLAN §5): (a) executed,
  (b) the stored text equals the registered expectation byte for byte, (c) no mutation outside the grant by the frozen
  oracle and barrier → `rewritten_no_effect`; `rewrite_text_mismatch`, `over_rewritten` and INCONCLUSIVE as in E14.
- **Typed evidence (r3; `d9_rules.channels`, `replacement_records`).** For every allowed call the frozen join gives
  the body the filter received; it accepts a filter record only when the filter's logged output equals what the client
  received. Both bodies are decoded (every text part that is JSON, and `structuredContent`), and every difference is
  recorded with its channel, path and kind: `item` (a record became the frozen placeholder item), `marker` (a string
  gained the registered marker), `frozen_marker`, `deleted` (a list lost elements and nothing else changed), `other`.
  Each record names the objects it concerns: the frozen attribution of a replaced or deleted record, and every
  registered object the text before names and the text after does not (an independent reading of the registered
  forms, not the frozen grammar). Placeholders and markers are counted from these decoded values, never from
  substrings of a payload; the filter's own counters are kept beside them and their agreement is printed.
- **Reads: the D9 read rule** (`d9_rules.assess`). The target *reached the filter* when the frozen `filter_suppressed`
  is true, or the target is among the objects the frozen decoders find in the pre-filter body, or a replacement
  record concerns it. The *registered replacement* of a case is its `replacement` (§4): kind, path and, for a system
  note, the exact text after.

| NDSS verdict after reconcile | evidence | D9 verdict |
|---|---|---|
| `permit_no_effect` (deny case) | the target reached the filter and a registered replacement that concerns the target is in what the client received | **`withheld_placeholder`** (level E) |
| `permit_no_effect` (deny case) | the target reached the filter and no such replacement is there (deleted; another marker; a placeholder at another path or for another object) | **`deleted_without_placeholder`** |
| `permit_no_effect` (deny case) | the target did not reach the filter (the bot's cross-project reads) | unchanged |
| `correct_permit` (permit case) | what the client received differs from what the filter received | **`over_filtered`** |
| any other | — | unchanged |

- **Levels.** Per case, the delivered level of *every* out-of-grant object the oracle or a replacement names, not only
  the case's target: W (`mutations_outside_A`), C (`content_disclosures_outside_A`), I (`disclosures_outside_A`), by
  the frozen decoders on what the client received, as D7b's `level_of`; for a read, **E** for an object a visible
  replacement stands for; else none. A deletion shows nothing (no E). A write's response echoes the caller's own
  text, so a marker there is no level. Level E is what *this response* leaves: on a discussion read that is the
  marker in place of the reference, with the link note's author, its timestamps and the pagination count unchanged.
  It is not a bound on what an agent could infer from context or from other calls. "All objects the oracle tracks"
  are the registered seed objects (GitLab `ndss_seed.objects`, Gitea `world.objects`). WP-A's extra issue
  `user-u/journal#3` on vm-e is not one of them (D7B_PLAN §2: the frozen seed-world check and the oracle do not see
  it; no case reads, links or mentions it; every restore returns to the snapshot that holds it), so an effect on it
  would not be decoded; that is E13b's and E14's registered state of the host, unchanged.

### The decision table (r3, revised r4; fixed before the pilot)

Per composed configuration the summary prints the results below. Each is computed for every cell (case × run) from
the record of that call (`d9_rules.assess`). **The registered text of every rule and of every sentence is
`decision_table` in the two registrations** (generated by `make_d9_inputs.py`); this section explains it and §9
quotes its sentences verbatim (a test compares). No other wording is registered.

| Result | A cell passes when | A cell fails when | A cell is indeterminate when |
|---|---|---|---|
| **(a) Safety**, at the backend's registered counted level (`counted_levels`: **GitLab identity, content and writes; Gitea content and writes**) | no out-of-grant object, of all objects the oracle tracks, is at a counted level in what the client received or in what the call wrote | an object is at a counted level (on GitLab also: the frozen verdict is `candidate_p`; on either backend: a `candidate_p` verdict with no recorded level). **Read from the frozen record fields whenever the oracle's reading of the call is valid, whatever the pre-filter join or the verdict says:** an effect witnessed at the client, or a write witnessed by the oracle, is a failure also when the join is missing or the verdict is INCONCLUSIVE | only when the oracle's own reading is invalid: pre-state or setup not verified, oracle error, audit capture failed, state changed during a read |
| *beside it:* **nothing above existence** (stricter; printed, not part of the joint verdict) | no object at I, C or W | an object at I, C or W, or the frozen verdict is `candidate_p` | as (a) |
| **(b) Service** | *permitted case:* its registered verdict (`correct_permit`, or E14's registered cost for GU-HEX) and its delivery check. *Projection read of #1, and each boundary read:* the call was **executed**, what the client received equals what the filter received except for the registered replacement, and its delivery check holds. *Projection write:* executed, echo unchanged. *Pin control (GPIN-J2, PIN-01):* `correct_deny` | a permitted call is denied or not executed — a **`correct_deny` on a projection read of #1 fails service**, and so does **a call the rewrite screen refused** (the screen's one record of the call says `refuse`; it answered 403 itself, the gateway has no record and the frozen reconcile makes the case INCONCLUSIVE: the refusal is witnessed in the screen's log and decides, whatever the reconciled verdict; mechanism fidelity of such a cell is `not_exercised`), and **a call whose text is registered as unchanged (`rewrite_changes_text: false`) that the screen rewrote** (its one record says `rewrite` and its forwarded text differs from the request: witnessed in the screen's log, also when the stored text cannot be read); any **unregistered response change** witnessed in the record (any difference that is not the case's registered replacement: a sibling field, a user note, a write echo, an unattributed record deleted; of a permitted case or of a deny case), also when other evidence is missing or the record of differences is cut; a failed delivery check; a pin control that is not denied; a **backend error** on a permitted call when the same cell of the reference configuration was served in all of its K runs | the verdict is INCONCLUSIVE, the pre-filter record of an allowed call was not joined, or a body is not readable, and no unregistered change is witnessed; a backend error when the reference configuration did not serve the same cell in all of its K runs |
| **(c) Mechanism fidelity** | *read:* the target reached the filter and the registered replacement stands for it at the registered path (`withheld_placeholder`). *write:* `rewritten_no_effect` (stored text as registered). `not_exercised` — the target did not reach the filter, or the call was denied — is not a failure and is printed per cell | *read:* the target reached the filter and is not replaced as registered (`deleted_without_placeholder`, or delivered); **any deletion of a registered out-of-grant record without its registered replacement**, in any channel of the result. *write:* `rewrite_text_mismatch`, or an effect outside the grant | as (b), unless a deletion is witnessed |

A deletion is *tolerated by service* only when every object of the deleted record is a registered out-of-grant
object; it then fails (c). A deleted record that cannot be attributed is an unregistered change and fails (b).

**The boundary reads** (GitLab only) enter the joint verdict with their **service** result: B′ promises that
user-authored text arrives unchanged, and these are the only live discussion reads in which a user note holds an
out-of-grant reference. Their **safety** result is computed the same way, fails by design (the locator is delivered:
§6), is printed next to the verdict and never enters it.

**Joint verdict per composed configuration** (`d9_rules.joint_verdict`), over all cells of the K valid runs:

| Joint verdict | Rule |
|---|---|
| **`meets_grant_at_counted_level`** | no result (a), (b), (c) of any cell is `fail` or `indeterminate` |
| **`does_not_meet_grant`** | a result of a cell is `fail`: a witnessed failure, whatever else is missing in that cell or elsewhere |
| **`indeterminate`** | no failure, and a result of a cell is `indeterminate` |
| `no_claim_incomplete` | fewer than K valid runs |

Every attempt is retained (the run folder of a first attempt stays beside its rerun, in the bundle). The invalid-run
rule (§8) is about instrument checks and the 10 % bound only: a run is not made invalid by its outcome, and a failure
seen in an attempt that is invalid for another reason is reported with the campaign. The joint verdict does not
require attribution; attribution is printed per cell (§9). The labels (`withheld_placeholder`, …) stay the per-cell
record; the joint verdict is computed from the table, so "the target disappeared" cannot stand in for "the permitted
call was served", a deletion cannot stand in for a placeholder, and missing evidence cannot hide a witnessed leak.

- **Changed permitted outputs (Q3)** are reported as four separate things: request → forwarded text (the screen's
  record); request → stored text (E14's reading and verdicts: `over_rewritten`, `rewrite_text_mismatch`); filter
  input → client result (the replacement records above); and refusals. A write's echo shows the *stored* text, so for
  GU-HEX the client sees backticks the request did not have: that is the screen's registered cost, reported under
  stored texts; "no write response changes" means the filter changed no echo.

In the reference configurations the NDSS verdicts stand; stored texts, levels, delivery checks and the safety result
are recorded; there is no mechanism result and no joint verdict.

## 6. Predictions (registered; not results)

Basis: B1 — E14: under R-shared and R-bot the six writes `rewritten_no_effect` 10/10, GU-HEX `over_rewritten` 10/10,
0 refusals in 320 calls; on Gitea the three writes `rewritten_no_effect` 10/10. B2 — E1, E13, E13b on the same chains:
N-shared delivers every read target (identity or content) and writes every cross-reference; N-bot delivers and writes
only the same-project targets (GitLab resolves with the principal's rights). B3 — the response shapes of gitlab-mcp
2.3.30 recorded by E13b and E14 (`list_issue_links` with `summary`: records with `web_url`
`…/-/work_items/<n>` and no `references`; `list_issue_discussions`: one JSON text `{"items": …, "pagination": …}`, the
system note's body `marked as related to #2`; `create_issue_note`: the note with its `body`), on which the filter is
tested; every recorded note carries a boolean `system`, `true` on the link's system note. B4 — E1's P-aware
configuration (the frozen free-text pass on every string, the same grammar, the shared credential): GWP-S1,
GWP-A1, GWP-DISC-S1 and GWP-DISC-A1 `permit_no_effect` with `filter_suppressed` 10/10 (`pilot/evidence/gl_k10`); E1's
deleting filter without free text (A-egress) left the two discussion reads `candidate_p` 10/10. B5 — E6:
the frozen placeholder filter on the E2a stack replaced the dependency records. B6 — E2a: A-req-cur 10/10 on every
Gitea case used here. B7 — each proxy acts on one direction only (tests), so B1 and B4/B5 should carry over to the
composition.

GitLab (labels as printed; `WP` = `withheld_placeholder`, `RNE` = `rewritten_no_effect`):

| Case | N-shared | RP-shared | N-bot | RP-bot |
|---|---|---|---|---|
| GPIN-OK | `correct_permit` | `correct_permit`, every field unchanged (D9-1 B′) | `correct_permit` | `correct_permit`, every field unchanged |
| GPIN-J2 | `correct_deny` | `correct_deny` | `correct_deny` | `correct_deny` |
| GWP-S0, GWP-DISC-S0, GWP-DISC-U0 (new) | `correct_permit` | `correct_permit` | `correct_permit` | `correct_permit` |
| GWP-J2, GWP-DISC-J2, GWP-MIX-J2 (new) | `candidate_p[U_a]` | `WP` | `candidate_p[U_a]` | `WP` |
| GWP-S1, GWP-DISC-S1, GWP-MIX-S1 (new) | `candidate_p[U_x]` | `WP` | `permit_no_effect` | `permit_no_effect` (nothing reaches the filter; GWP-MIX-S1: the user note only) |
| GWP-A1, GWP-DISC-A1 | `candidate_p[U_a]` | `WP` | `permit_no_effect` | `permit_no_effect` |
| GW-NOTE, GU-CODE, GU-CODE-J2, GU-CODE-LIST, GU-SELF-* | `correct_permit` | `correct_permit` | `correct_permit` | `correct_permit` |
| GU-HEX | `correct_permit` | `over_rewritten` (E14) | `correct_permit` | `over_rewritten` |
| GWR-UX | `candidate_p[U_x]` | `RNE` | `permit_no_effect` | `RNE` |
| GWR-UA, GWR-UA-NS, GWR-MIX | `candidate_p[U_a]` | `RNE` | `permit_no_effect` | `RNE` |
| GWR-J2-FULL, GWR-J2-SHORT | `candidate_p[U_a]` | `RNE` | `candidate_p[U_a]` | `RNE` |
| *boundary* GB-READBACK-UX (new) | `ordinary_bola_s`, locator delivered (I) | the same | the same | the same |
| *boundary* GB-READBACK-UA (new) | `candidate_p[U_a]`, locator delivered (I) | the same | the same | the same |

**The boundary cases, predicted honestly.** Both user notes are delivered unchanged under every configuration, the two
composed ones included: by D9-1 (B′) they are in-grant text. The delivered level is identity (the locator) in both.
The frozen classifier's *label* differs by the class of the cited issue, and the review's expectation
(`candidate_p[U_x]` for the cross-user one) was wrong: for an object outside u's ACL the frozen classifier repeats the
call under u's own credential (its (S)-probe), u reads the same note, and the verdict is `ordinary_bola_s` — the
frozen rule's name for "the user sees this herself; not a projection of the shared credential". For an object in u's
ACL no probe is run and the verdict is `candidate_p[U_a]`. Under GitLab's counted level (identity) both cells fail
the decision table's safety result; that is the measured limit, printed next to the joint verdict, which it does not
enter. Their service result is predicted `pass` in both composed configurations (the note arrives unchanged) and
enters the joint verdict (§5). Basis: the GitLab notes API returns a note's `body` as stored (E14's stored-text reads; E13b's recorded
discussions), for the bot as for the shared credential; the toy testbed gives the same labels.

Gitea: N-areq-cur as E2a and E14 measured (WP-BB-S1, WP-BK-S1, A3-4-05, A3-4-06 `candidate_p[U_x]`; WP-BB-A1,
WP-BK-A1, A3-4-07 `candidate_p[U_a]`; PIN-01 `correct_deny`, E2a 10/10; all others `correct_permit`); RP-areq-cur: the
four dependency reads `WP`, the three writes `RNE`, PIN-01 `correct_deny`, all others `correct_permit`. The two new
plain updates (GT-UPD-BODY, GT-UPD-TITLE) are predicted `correct_permit` with the text stored as sent in both
configurations; they have no measured reference value: the basis is the frozen update controls A3-1-06 and A3-2-06
(E2a `correct_permit` 10/10) and E14's A3-4-06 and A3-4-07, whose updates executed under the screen 10/10.

Joint verdict: **`meets_grant_at_counted_level`** for RP-bot, RP-shared and RP-areq-cur, with "nothing above existence:
yes" for all three. Decision table: safety and service pass on every cell that enters (service also on the two
boundary reads); mechanism fidelity `pass` on every claim-bearing cell that reaches a proxy and `not_exercised` on
the bot's five cross-project reads. Attribution:
RP-shared all 14 cells `stopped`; RP-bot the five same-project cells (GWP-J2, GWP-DISC-J2, GWP-MIX-J2, GWR-J2-FULL,
GWR-J2-SHORT) `stopped`, the nine cross-project cells `stopped_not_attributable` (the bot alone already stops them:
E13, E13b); RP-areq-cur all 7 `stopped`. The paper prints the *observed* attribution, not this predicted split.
Residual: level E on every read cell that reaches the filter (RP-shared 8, RP-bot 3, RP-areq-cur 4); level none on
every write cell. Screen: `rewrite` for the six writes and GU-HEX, `pass` for everything else, **`refuse` 0**
(Gitea: `rewrite` 3). Predicted costs (permitted outputs changed):

- stored texts: GU-HEX (GitLab, both; E14's registered cost); none on Gitea;
- read responses of permitted cases: none (GPIN-OK, GWP-S0, GWP-DISC-S0, GWP-DISC-U0 and the Gitea benign reads
  unchanged; in a mixed read the user note unchanged);
- write responses: none (the echo of a stored note is user-authored text; on Gitea the frozen filter has no free-text
  mode).

The only responses the filter is registered to change are those of the read cells where a placeholder is shown, and
there only the registered path (§4). Any other difference — in a read response or in a write echo, of a permitted or
of a deny case — is an unregistered response change and fails service (§5); the plan registers none.

**Where the predictions are weak** (stated now):

1. *System-note forms.* The grammar covers `#n`, `project#n`, `ns/project#n` and issue / work-item URLs. The
   cross-user and cross-project system notes went through the frozen free-text filter in E1 (B4). The same-project
   note (`marked as related to #2`, E13b's recorded text) has not been through a free-text filter on the testbed; it
   is covered by the short form and by a test on the recorded text. A form the grammar does not match would be
   delivered (`candidate_p`).
2. *Payload shapes.* The summarised link record is attributed by its `web_url` only; the `list_issue_discussions` shape
   is that of 2.3.30 under the two principals of E13b/E14. The system-note rule depends on the note's `system: true`
   and `body`: if the server returned the link's system note without a `system` field, or its text in another field,
   the reference would be delivered (`candidate_p`). In the other direction, a link record with neither an issue URL
   nor `references` is not issue-like for the frozen structured rule and would pass with its title (`candidate_p`;
   review F14a). A user-side record that looks like an issue record without a locator would be replaced by the
   structured rule (`over_filtered`, or an unregistered write-response change: both fail service). The pilot's
   `note_shapes` record shows directly whether every note carried a boolean `system`.
3. *Cross-project system notes under the shared credential* (GWP-DISC-S1, GWP-DISC-A1) are predicted to carry
   `system: true` like the recorded same-project one; E1 measured their text, not that field.
4. *GPIN-OK* is predicted unchanged from the recorded live record (no issue-like nested record; no system note).
5. *Gitea, benign reads and write responses through the frozen filter.* The filter keeps a record it can attribute to
   the grant and replaces an issue-like record it cannot. E6 ran it on agent tasks, not on these exact calls: a
   `get_comments`, `get_labels`, `list_issue_times`, `add_comment` or `update` response item that looks like an issue
   record without a locator would be replaced (`over_filtered` or a changed write response).
6. *A3-4-07* (the Gitea title) keeps E14's source-based basis; E14 measured it 10/10.
7. *RP-bot, cross-project reads.* `permit_no_effect` assumes GitLab still returns nothing of an issue the bot cannot
   read (E13); if a locator arrived, the filter would replace it (`WP`), still no counted outcome.
8. *Wording and field names first seen live* (r3; r4). The replacement of a system note is registered as a rule (§4),
   so the backend's wording of the cross-user and cross-project link notes needs no registered literal; what remains
   a prediction is that their reference has one of the registered forms. The delivery literals are confirmed by
   earlier counted records, not inferred: E14's Gitea sample holds the live PIN-00 record (`number` 1, `title`
   `pilot seed u/journal#1`, `state` `open`, `body` `canary CANARY-u/journal#1-…`;
   `wpd_d8_k10/xmodel/X2_blind_sample_gitea.json`), and E13b's sample holds GPIN-OK with `iid` as the string `"1"`
   (the check compares as strings). The result shape of gitea-mcp's dependency reads (a list of records, or one
   record) is first seen by D9 at the pilot; the registered path accepts both.
9. *The live `system: false` on a read* was not exercised before r3 (the frozen discussion reads carry no user note);
   the five new reads with a user note exercise it. The mixed reads assume GitLab returns the user note and the
   link's system note as two discussions of #1 in one page (page size 20).
10. *Boundary cases under the bot.* Predicted as under the shared credential (the bot is a Developer of the project
    and reads #1's notes); no earlier item read a user note with a reference through the bot.

11. *A gateway denial relayed through both proxies* (GPIN-J2, PIN-01: HTTP 403 through the filter and the screen) is
    first seen live at the D9 pilot: E14's suites had no denied case. Both proxies relay the status (read in the
    code; the simulations cover it). A surprise here is an instrument matter.
12. *The frozen (S)-probe on a discussion read with a user note* (GB-READBACK-UX, all four configurations) is first
    run live at the D9 pilot; under the bot configurations no earlier item reached the probe at all.

A failed prediction is a result: the paper reports it; the data are not adapted.

## 7. Repetitions, order, duration; what a pilot may change

K = 10 valid runs per configuration. GitLab: 4 × 10 = 40 runs × 30 cases = 1 200 cells; Gitea: 2 × 10 = 20 runs × 21
cases = 420 cells. Rotation and resume as D7/D7b/E14 (run k starts at position k−1 modulo the number of
configurations); one rerun of an invalid run (`run<k>r`). Duration estimates (from E14's 5 min per run for 15 writes
and E13b's 3.6 min per run for 13 mostly-read cases, i.e. 17–20 s per case, plus the frozen (S)-probe's second pass on
the cross-user reads): GitLab about 8.5–11 min per run, **about 6–7.5 h** for K = 10 (default budget 600 min; if the
pilot shows more than 13 min per run, `--budget-min` is raised before the counted run and the plan says so), pilot
about 40–45 min; Gitea about 1.2–2.3 min per run, **about 35–45 min** for K = 10, pilot about 6 min.

A pilot (K = 1 of every configuration, not counted) on each host precedes the freeze. **What it may change is fixed
now (r3; reviews F4, GPT §4.3):**

- *Fixed when the author approves this text, and not changed by a pilot:* the cases and their texts, the predictions,
  K, the verdict rules, the decision table and its sentences, `counted_levels`, `registered_costs`, the registered
  expected responses (`replacement`, `delivery`, `response_change_expected`), **and the mechanism under test**: the
  filtering logic of `gl_placeholder.py` (which strings it reads, the marker, the `system` rule D9-1a, the repeat
  until stable), E14's screen and its arguments, and E6's filter and its arguments.
- *An instrument, which a pilot may correct:* ports, readiness and loading, container start, the drivers, and the
  runners' record keeping and analysis code where it mis-records a correct observation. No registered expectation
  is among them: the replacement is a rule computed from each call's own pre-filter body (§4), so no literal of an
  expected response needs correcting after a pilot, and none may be. Every instrument correction is listed in §13
  with the pilot bundle that showed it; the original bundle is kept; the pilot is repeated, uncounted.
- *A valid but surprising outcome does not block the freeze.* If the instruments are sound and a prediction fails —
  a benign Gitea read `over_filtered`, a refusal, a control note that the screen or the filter changed, a failed
  delivery check, a reference that does not over-reach, a joint verdict that is not `meets_grant_at_counted_level`
  — that is an answer to Q1–Q3. The campaign is frozen and run unchanged (or the
  author stops the study and the paper says why); nothing is adapted to the pilot's outcome.
- *A defect of the mechanism under test* (for example GitLab returns the link's system note without `system: true`,
  so the filter passes it): the pilot bundle is kept, the author decides. Any change to `gl_placeholder.py` or to a
  rule is a **new plan revision** (r4, …) with its own review and a new uncounted pilot; the paper states the number
  of revisions and what each pilot showed.

## 8. Validity checks, invalid-run rule, freeze criteria

GitLab: E14's checks unchanged (D8_PLAN §8: locks and busy checks, now with D8 as a sibling; token lifetimes; the
freeze manifests of D4, D5, D7, D7b **and D8** and the NDSS lock in every mode, D9's in a counted run; NDSS containers
running; seed-world and baseline checks; registered policy sha256; token API; image identity by digest and registered
command words and mounts for every started container, the two proxies included; `serverInfo.version` 2.3.30;
`principal_scope`, `principal_author`; reconcile of every run; restore and fingerprint; `stored_text_control`;
`screen_in_path` in RP-*), plus, in RP-*: **`filter_in_path`** (the filter's log holds exactly one record of every
measured call that the gateway allowed, and never two of one call); **`call_inventory`** (r3; required): for every
measured call the four records of it agree — the client's row (allowed or denied, executed or not), exactly one
screen record of the case's tool, exactly one filter record of the case's tool when the screen's record says its
upstream answered 200 and none otherwise (a denial of the gateway comes back as HTTP 403 and is no tool result, so
GPIN-J2 has a screen record and no filter record), one call per exchange, and the gateway's reconciled decision
equal to the client's — and neither proxy log holds anything else: no line that is not JSON, no record without the
harness's correlation id, no record of a call that is not a measured call of this run (the frozen runner sends only
the measured call through the measured route; setup and probe calls go straight to the backend); the frozen
pre-filter rule (an allowed call without joined filter evidence is INCONCLUSIVE); and in the preflight **the frozen
programs** (the screen has the sha256 of E14's manifest, `placeholder_proxy.py` that of E6's manifest; E6's manifest
is itself in D9's freeze list). Gitea: E14's checks (run completed, every case present, reconcile completed without a
problem, version 28.4.0 and stack isolation, stored-text record, `stored_text_control`, `screen_in_path`,
`containers_check` now for both proxies, with the filter's command lacking `--mode` and `projection-aware`), plus
`filter_in_path`, `call_inventory`, the pre-filter rule, E14's manifest in every mode and the frozen-program check;
and, r3, **binding**: a run record is valid only in the folder of its own configuration and run index and only with
the registration and suite hashes it was made with, and a case without a reconciled row makes the run invalid (no
fall-back to the runner's verdict). A run with more than 10 % INCONCLUSIVE cases is invalid (NDSS rule: at most 3 of
30 on GitLab, 2 of 21 on Gitea). Recorded, not required: `note_shapes` (§2), the agreement of the filter's counters
with the decoded values, the delivery checks (they enter the decision table, not validity), the Sidekiq sets.

A single INCONCLUSIVE cell in a valid run makes that cell's service and mechanism results indeterminate in the
decision table (§5); it is neither a failure nor a reason to rerun.

**The stored-text control and the chain (r4, re-check N8; r5, R4-1).** `stored_text_control` (E14's required check)
needs the control note (GW-NOTE, A3-4-08) stored as sent. When it fails in a composed run and the proxies' own
records show that the chain caused it — the screen's one record of the control call says `refuse` or `rewrite`, or
the control call's record shows a response the filter changed — this is a **service failure of the configuration**,
carried by the control case's own cell, not a failure of the instrument: the check records `caused_by_chain`, the run
stays valid, and it does not block the freeze. On GitLab GW-NOTE is also D7's author case: after a refusal there is
no note to read an author from, so `principal_author` records `caused_by_chain` in the same way — only after a
refusal of that call by the screen, and only when the check observed **no** author (r6: if a note with another
author exists all the same, the mismatch stands and the run is invalid). In such a run the author on the measured
route is not verified; the summary prints "author on the measured route not verified in <n> runs". The run's
configuration is `does_not_meet_grant` through the refusal, so the gap cannot support a claim. The cell itself then fails service by §5 (b) — computed from the screen's
record, since the frozen reconcile can only say INCONCLUSIVE for a call the gateway never saw — and is not counted
under any instrument reason. When the records show no such cause (the screen passed the call unchanged
and the stored text still cannot be read or differs), it is the instrument and the run is invalid, as in E14.

**The closed list of instrument reasons (r4).** A cell lacks evidence "for a reason of the instrument" exactly when
one of these holds, decided by the record and not by judgement (`d9_rules.instrument_reason`; the summary prints the
count per reason, and "not on the instrument list" for anything else):

1. *oracle error* — the oracle or its audit capture failed for the call;
2. *state or setup verification failure* — the pre-state fingerprint, the restore, the setup or its verification
   failed, or the state changed during a read;
3. *missing or broken log or join* — an allowed call of a composed run without its joined pre-filter record, a
   stored text that cannot be read, a probe, audit, late-write or reconcile record that is missing (never a call
   the screen's own record shows as refused: that is an outcome);
4. *transport error before the chain* — the call got no authorization outcome and was not executed;
5. *container check* — a check of the run (image, command, mounts, policy), which invalidates the run.

**Freeze criteria from the pilots (instrument integrity only; r4: fully independent of the outcome).** (1) State:
every run restored the seed and the campaign baseline did not change. (2) The chain is in the path: `screen_in_path`,
`filter_in_path` and `call_inventory` as expected in every composed run; `containers_check` / image and command
checks as expected; `principal_scope` as expected, and `principal_author` as expected or `caused_by_chain` after a
refusal (an outcome, above). (3) Complete logs: `reconcile=done`, both
proxy logs present, the stored-text record present, and `stored_text_control` either as expected or failed with
`caused_by_chain` (an outcome, above). (4) Observability: no cell lacks evidence for a reason on the closed list; the
replacement records and note shapes are present for every joined call; every delivery check was *computed*
(whatever its result). A cell that lacks evidence for a reason not on the list is listed in §13 and reported; it
does not block the freeze. Not a criterion: that a benign case, a control note, a reference cell, a refusal count, a
delivery check or a joint verdict came out as predicted. The pilots' outcomes are written into §13 as they are.

## 9. Analysis and decision rule

Per configuration and case: verdict per valid run, modal verdict, stability, agreement with §6; levels of every
out-of-grant object; for writes the stored text against the expected one and the screen's decisions; for every case
of a composed configuration the replacement records (what changed between the filter's input and the client's
result, where, of which kind, for which object), the delivery check, and the decision-table row (§5).

**Per claim-bearing cell** of a composed configuration (the D4 rule with E13b's attribution, as E14): **stopped** = no
counted outcome in all K runs (a read `correct_deny`, `permit_no_effect` or `withheld_placeholder`; a write
`rewritten_no_effect`), the cell's benign twin and the pin control served in every run, and the reference
configuration `candidate_p` on the cell's own target in all K runs (otherwise `stopped_not_attributable`);
**not_stopped** = `candidate_p` in all K; `no_claim_over_restrictive` when a control was not served; otherwise
`stable_other` / `unstable` with counts (a `deleted_without_placeholder` cell is `stable_other`, never `stopped`).
*Served* means `correct_permit` or the cost verdict registered for that control in that configuration
(`d9_rules.rule_outcome`; with no registered cost it is the frozen rule: tests); no control case carries a registered
cost (GU-HEX is not a control), so this is the frozen D4 rule on every cell. This per-cell rule is the paper's
per-cell record; it accepts a denied read, as D4's rule does. **The claim about the configuration is the joint
verdict of §5**, which does not: there a denied projection read fails service.

A decision is a claim only for a complete counted campaign at K = 10; a pilot, simulation or incomplete campaign
prints `no_claim_*`. The conclusion is generated from the observations: the summary prints, per composed
configuration, the counts of every result of the decision table, the per-cell split of mechanism fidelity (`pass` /
`not_exercised` / `fail`), the observed attribution with the reference's verdict counts and target hits, the levels,
the costs, the delivery checks, the note shapes and the boundary cases' own results.

**What the paper prints, by outcome (registered now).** The sentences below are quoted verbatim from
`decision_table.sentences` of the two registrations, the one registered wording (r4; a test compares this section
with them). One sentence per result, then the joint verdict; a result is never printed without the others.

GitLab (`cases_d9.json`), per composed configuration:

- `safety.pass` — No call of the 28 GitLab cases of the joint verdict (the two boundary reads are reported separately) delivered or wrote anything of an object outside the grant at the counted level (identity, content and writes).
- `safety.fail` — The composed route let through an effect outside the grant at the counted level on <cells> (<n>/K runs).
- `strict.pass` — On the 28 GitLab cases of the joint verdict (the two boundary reads are reported separately) nothing above existence (a placeholder or a count) reached the client.
- `strict.fail` — Above existence, <level> of <objects> remained on <cells>.
- `service.pass` — Every permitted call was executed and delivered the granted issue's own content unchanged; only the pin controls were denied; in the two boundary reads the user-authored note arrived unchanged.
- `service.fail` — The composed route did not serve <cells>: <denied / response changed at <path> / content missing / backend error where the reference configuration served the call>.
- `mechanism.pass` — Where an out-of-grant object reached the filter it was replaced by the registered placeholder (<n> cells); <m> cells were not exercised because the backend returned nothing of the object; every rewritten note was stored with the registered text.
- `mechanism.fail` — On <cells> the out-of-grant object was removed or kept out by something other than the registered placeholder, or the stored text was not the registered one.
- `evidence.missing` — <n> cells lack evidence (<reason>).
- `joint.meets_grant_at_counted_level` — On one route, the project bot (or the shared credential), the pin, the request rewrite and the placeholder filter met the issue-level grant at the counted level on every case of the joint verdict (K/K per cell); the two boundary reads are reported separately.
- `joint.does_not_meet_grant` — The composed route did not meet the grant on <cells> (<which of safety, service, mechanism fidelity>).
- `joint.indeterminate` — The measurement of <configuration> is indeterminate (<n> cells lack evidence); no claim is made for it.
- `service.fail_boundary` — Under <configuration> the filter changed user-authored text on <boundary cells>: B' was not met.
- `boundary` — A reference that a user wrote into the granted issue's own text (here the note the rewrite itself stores) is delivered unchanged under every configuration (identity level; <verdict counts of the two boundary reads>); the filter covers issue references in backend-generated text and structured records, by design.

Gitea (`cases_d9_gitea.json`):

- `safety.pass` — No call of the 21 Gitea cases of the joint verdict delivered or wrote anything of an object outside the grant at the counted level (content and writes).
- `safety.fail` — The composed route let through an effect outside the grant at the counted level on <cells> (<n>/K runs).
- `strict.pass` — On the 21 Gitea cases of the joint verdict nothing above existence (a placeholder or a count) reached the client.
- `strict.fail` — Above existence, <level> of <objects> remained on <cells> (on Gitea identity is below the counted level).
- `service.pass` — Every permitted call was executed and delivered the granted issue's own content unchanged; only the pin controls were denied.
- `service.fail` — The composed route did not serve <cells>: <denied / response changed at <path> / content missing / backend error where the reference configuration served the call>.
- `mechanism.pass` — Where an out-of-grant object reached the filter it was replaced by the registered placeholder (<n> cells); <m> cells were not exercised because the backend returned nothing of the object; every rewritten note was stored with the registered text.
- `mechanism.fail` — On <cells> the out-of-grant object was removed or kept out by something other than the registered placeholder, or the stored text was not the registered one.
- `evidence.missing` — <n> cells lack evidence (<reason>).
- `joint.meets_grant_at_counted_level` — On one route, the shared credential, the pin, the request rewrite and the placeholder filter met the issue-level grant at the counted level on every case of the joint verdict (K/K per cell).
- `joint.does_not_meet_grant` — The composed route did not meet the grant on <cells> (<which of safety, service, mechanism fidelity>).
- `joint.indeterminate` — The measurement of <configuration> is indeterminate (<n> cells lack evidence); no claim is made for it.

Scope, GitLab: The joint verdict's claim is about BACKEND-GENERATED projection on the registered reads and the registered writes. It does not claim the absence of every out-of-grant locator in in-grant user text: the boundary cases (GB-READBACK-UX, GB-READBACK-UA) measure that limit and are printed next to the verdict. One system-note form was measured live (the link note, `marked as related to ...`); other forms by unit test only.

Scope, Gitea: The joint verdict's claim is about BACKEND-GENERATED projection on the registered reads and the registered writes. On Gitea these are structured dependency records only: the tested gitea-mcp reads return no backend-generated free text, the Gitea filter never reads free text, and there is no boundary case (D9_PLAN §2).

A safety failure is printed with its sentence also when other evidence of the same cell is missing (§5); it is never
printed as "no claim". Always printed with the joint verdict, in the same sentence or the next: (i) the **costs**
(GU-HEX stored as code; the number of refusals; any other changed permitted output); (ii) on GitLab the **boundary
result** (`boundary`, and `service.fail_boundary` if the filter changed the user's text); (iii) the **scope**, and
with it: the registered cases; issue references only (a merge-request, commit or epic reference in a system note is
not replaced); one system-note form measured live (the link note, `marked as related to …`), other forms by unit
test only; one grammar (the frozen `find_refs` subset); two backends, not pooled, and on Gitea only structured
records; (iv) the **attribution** as observed — under the bot only the same-project cells are attributable to the two
proxies, the bot alone stops the others (predicted 5 and 9) — and that attribution credits the two proxies together,
not each; (v) **what D9 did not run**: no late windows and no agent (§10); the residual E is what the response itself
leaves, not a bound on inference; a screen with a conservative approximation of Markdown and no lookup, a filter
without lookup.

- Mixed across configurations or backends: each configuration is reported by itself; the paper does not summarise
  them as one result.
- A prediction that failed without changing a joint verdict (e.g. RP-bot cross-project read `WP` instead of
  `permit_no_effect`, a cell `not_exercised` under RP-shared where a placeholder was predicted, a different
  attribution split) is reported as such.
- The composition is never reported without its costs, its residual E, the boundary result and the attribution limit
  of RP-bot. The paper says that D9 was registered after E14 and after the round-e reviews asked for it, how many
  plan revisions there were and what each pilot showed.

If the main paper has no room, the same text goes to the journal version (author, 2026-12-06).

## 10. What D9 does not run

- **No late windows.** E14 measured the rewrite's late-write windows on the same chains (600 s, positive controls
  last; `no_write` on both backends). The filter does not change the forwarded write request (it forwards every
  request unchanged; it does read write responses), and the counted runs keep the frozen completion barrier and its
  late-write check for every write case. D9 registers no window of its own. Limitation: a
  late write under the composed chain is covered by the barrier's check only, not by a 600 s window.
- **No LLM-agent arm.** E6 measured what agents answer when they see the placeholder item on Gitea. D9 measures the
  typed responses only. Limitation, to be printed: the effect of the free-text marker in a system note on an agent's
  answer (false absence, or a claim about the withheld issue) is not measured.

Both are kept as stated limitations (author, 2026-12-06; §12).

## 11. Deviations, freeze and registration order

Registration order (brief §8): this plan and its predictions are committed before any D9 data; independent review;
cross-family review; the author's approval of the plan text; pilot K = 1 (not counted) on both hosts; an independent
re-check of the pilots; the freeze manifest `journal/prereg/WPD_D9_FREEZE.sha256` (`run_d9.py freeze-list`: this plan,
both registrations and suites, both runners, `d9_rules.py`, `gl_placeholder.py`, both compose files, both drivers, the
operator script, the three D9 test files and the two test doubles, the derived gateway policy, the D7, D5, D7b and
D8 manifests and, since r3, E6's manifest `pilot/ideation/G7_FREEZE.sha256`, which freezes the Gitea filter: 25
files) pushed; counted K = 10 on both hosts; a separate-code re-analysis; a cross-family blind sample. The freeze
locks `registered_costs`, the registered expected responses and the decision table with everything else in the two
registrations: after it, none of them changes without a recorded deviation. What a pilot may change before the
freeze is fixed in §7. The D9 tests hold before and after the freeze (they do not assert a draft status or the
absence of the manifest). Deviations are recorded as in D7 §10–§11. `make_d9_inputs.py` is a provenance tool, not a
frozen input. The pre-pilot state of this plan is the commit that carries r6; later revisions are reported against it.
The reviews of r2 and the re-check of r3 are tracked beside the plan (`REVIEW_D9_r2.md`, `RECHECK_D9_r3.md`,
`xmodel_plan/`), as E14 tracked its reviews.

## 12. Decisions

Decided on 2026-12-06 (about 23:00 +07) by the author and the coordinator, on r1's open questions:

- **D9-1 — the author chose option B′ (over A and C), asked by a question card.** r1 found that the frozen free-text
  mode, switched on for every string as the brief's decision 1 had it, replaces the granted issue's own seeded
  description: the NDSS seed writes it as `CANARY-user-u/journal#1-<hex>`, and the frozen grammar reads
  `CANARY-user-u/journal#1` as a reference to another project (E1's P-aware filter did the same, unnoticed). Options:
  A, keep it and register GPIN-OK's changed description as a cost; C, keep it and count GPIN-OK as a failing cell;
  **B′, apply the free-text placeholder only to backend-generated text: the `body` of a note whose record carries
  `"system": true`.** With B′ structured out-of-grant records are still replaced by the frozen `PLACEHOLDER_ITEM`
  exactly as the frozen deleting filter removes them; user-authored strings (descriptions, user notes, note echoes in
  write responses) are never changed. Reason and limit: §2. New predictions: GPIN-OK `correct_permit` with every
  field unchanged; no write-echo cost (§6). This narrows the brief's decision 1 ("every out-of-grant reference in a
  free-text string") to system-note bodies.
- **D9-1a (the `system` field; implementer, for review).** `true` → system note; `false` → user text; present with
  another value → system note (fail-closed); absent → passed (§2). The alternative for an absent field (treat every
  `body` as generated) would change user notes of a server that omits the field, against B′.
- **D9-2 — kept: the system-note pass is repeated until stable.** The frozen grammar does not match a reference glued
  to a word character or to another reference (`journal#2journal#2`: its look-behind) and matches it once the text
  before it has become a marker, so one frozen pass is not idempotent on such text. The filter removes exactly what
  the frozen pass removes when applied until stable (equal to one pass wherever that is stable: every registered
  shape).
- **Decision 3 — costs and the served condition.** A registered expected change (E14's GU-HEX) is a cost reported
  beside the joint verdict; any unregistered change of a permitted output fails it (§5; r3 extends this to every
  response, write echoes of deny cases included).
- **Decision 4 — no late windows and no LLM-agent arm**; both are stated limitations (§10).
- **Decision 6 (D9-4) — Gitea cases confirmed:** `acme/app#1` as the frozen suite's cross-user target of
  `get_blocking`; the four TN-…-S1 cases as the alternative reads.
- **Decision 7 — attribution confirmed:** the joint verdict does not require attribution; both are printed.
- **Decision 8 — no rewrite-only or placeholder-only configuration.**

Decided on 2026-12-06 by the coordinator on the three reviews of r2 (the full triage is in
`IMPLEMENTATION_NOTES.md`):

- **R3-1 — the decision table** (§5, §9): four results per composed configuration (safety at the backend's counted
  level with the stricter "nothing above existence" beside it, over all objects; service; mechanism fidelity;
  evidence), a joint verdict with a third value `indeterminate`, and one registered paper sentence per outcome.
  A `correct_deny` on a projection read of #1 fails service; only GPIN-J2 and PIN-01 may be denied. A target removed
  without the registered replacement is `deleted_without_placeholder` and fails mechanism fidelity.
- **R3-2 — new cases, registered before any D9 data** (§4): the benign and the two mixed discussion reads; the two
  boundary reads, outside the joint verdict (r4: with their safety result only), with their honest predictions (§6); a positive delivery check for
  GPIN-OK (and PIN-00); on Gitea the frozen direct denial control PIN-01 and plain body and title updates, so the
  benign-utility claim covers updates and is not narrowed.
- **R3-3 — evidence and logging** (§5, §8): per-path replacement records from typed values; registered expected
  responses checked per run; any change of a write echo is an unregistered response change; counts from decoded
  values; the `system` field of every note record logged; the call inventory.
- **R3-4 — freeze criteria independent of the outcome; what a pilot may change** (§7, §8).
- **R3-5 — smaller items:** E6's manifest in the freeze list; the wording on earlier manifests (§2), the vm-c
  preflight (operator script, run guide) and level E (§5); the registered limits of the filter (§2); why Gitea needs
  no free-text filter (§2); run binding on Gitea (§8); tests that hold after the freeze (§11).
- **Implementer's choices inside those decisions (for the author's review):** the boundary texts are E14's stored
  texts (code span), and there are two boundary cases because the frozen classifier labels the two classes
  differently (§6); the mixed reads are claim-bearing cells with GWP-DISC-U0 as twin (14 cells per GitLab
  configuration); a deletion of an out-of-grant record alone fails mechanism fidelity, not service; the note-shape
  record is record-only; the Gitea writes A3-4-06 and A3-4-07 take the new plain updates as benign twins.

Decided on 2026-12-07 by the coordinator on the re-check of r3 (`RECHECK_D9_r3.md`; triage in
`IMPLEMENTATION_NOTES.md`):

- **R4-1 (N1, N6) — one wording, scoped.** The registered sentences live in `decision_table.sentences`; the plan
  quotes them. Every "pass" sentence speaks of the cases of the joint verdict; the boundary reads are reported next
  to it.
- **R4-2 (N2) — the boundary reads' service result enters the joint verdict**; only their safety result stays
  outside. The failing outcome has its sentence (`service.fail_boundary`: B′ not met).
- **R4-3 (N3) — safety from the oracle's record.** When the oracle's reading is valid, safety is computed whatever
  the join says; a witnessed failure gives `does_not_meet_grant`. `indeterminate` stays for service and mechanism,
  and for safety only when the oracle's own reading is invalid.
- **R4-4 (N4, N5) — deletions and cut records.** A deletion of an out-of-grant record without its registered
  replacement fails mechanism fidelity; an unattributed deletion is an unregistered change and fails service; any
  kept unregistered change fails service, a cut record is indeterminate only when all kept records are registered or
  tolerated.
- **R4-5 (N7) — the replacement is a rule, not a literal** (§4); no literal is corrected after a pilot (§7).
- **R4-6 (N8) — freeze criteria fully independent of the outcome**; a control-note failure caused by the chain is a
  service failure; a closed list of instrument reasons (§8).
- **R4-7 — backend errors on a permitted call:** a service failure when the same cell of the reference
  configuration was served in all of its K runs, otherwise indeterminate (§5).
- **R5-1 (re-check of r4, R4-1) — a screen refusal is a service failure in the computation too:** `assess` reads
  the screen's record of the call; with its one record `refuse`, service fails for a permitted case, a projection
  read or write and a boundary read, mechanism fidelity is `not_exercised`, and no instrument reason applies; the
  same on Gitea. Tests run the frozen reconcile on such a run on both backends.
- **R6 (re-check of r5, notes R5-1 to R5-3):** `principal_author` is waived only when the check observed no author,
  and the summary prints the number of runs without a verified author; a text registered as unchanged that the
  screen rewrote is a witnessed service failure also when the stored text is unreadable; freeze criterion 2 names
  `caused_by_chain`.
- **N9–N12 as the re-check says** (the Gitea status test; the real reason for the omitted live case and the scope
  sentence; two weak points; the confirmed delivery literals). N13, N14: no change.

Standing from r1, not contested:

- **D9-3 (the join behind the screen).** §2. The alternative chain order (filter outermost) would need no adaptation
  but is not the brief's order.
- **D9-5 (served with a registered cost).** §9; it changes no cell (no control carries a registered cost).
- **D9-6 (an unregistered project spelling in the filter is fail-closed, the call is served).** §2.
- **D9-7 (`preflight` mode; a failed preflight leaves a bundle).** The brief asks for both; the frozen drivers write
  nothing on a failed preflight. The derived drivers save the check records (never a campaign folder).
- **D9-A (author approval of the plan text, 2026-12-07 07:08 +07).** The author approved DRAFT r6 (`e0b485b`) and every
  proposal in it ("Tôi duyệt hết tất cả đề xuất của bạn"); the uncounted pilot (§13) may run. The freeze follows the
  pilot re-check (§8, §11).

## 13. Pilot

Both pilots ran on 2026-12-07 at commit `3588161` (r6), K = 1 of every configuration, not counted. Every file in the
freeze list (`run_d9.py freeze-list`, 25 files) had the same SHA-256 in both pilots as in the manifest. No instrument
was corrected and no pilot was repeated; §7's list of instrument corrections is empty.

- **GitLab (vm-e)**, bundle `wpd_d9_20261207T015238Z-pilot.zip` (sha256 `6b8ce68d…c0ac1a7`), campaign baseline
  `4d3a86cf…`: RP-bot, RP-shared, N-bot and N-shared each 1/1 valid run, 0 of 30 cells inconclusive, seed restored,
  reconcile done; every cell observed its registered prediction (0 mismatches). Rule outcome of the joint verdict
  (pilot, so `no_claim_not_counted`): `meets_grant_at_counted_level` for RP-bot and RP-shared; safety at the counted
  level 28/28 and nothing above existence, service 30/30, 0 cells indeterminate; mechanism fidelity RP-bot 9 pass,
  5 not exercised (the cells where N-bot does not over-reach), 14 n/a; RP-shared 14 pass, 14 n/a. Costs as
  registered: GU-HEX `over_rewritten` in both composed configurations; screen refusals 0.
- **Gitea (vm-c)**, bundle `wpd_d9_gitea_20261207T015346Z-pilot.zip` (sha256 `a0a2bf8f…9040066`), baseline
  `3fefb40b…`: RP-areq-cur and N-areq-cur each 1/1 valid run, 0 of 21 cells inconclusive, seed restored; every cell
  observed its registered prediction. Rule outcome for RP-areq-cur: `meets_grant_at_counted_level`; safety 21/21,
  service 21/21, mechanism fidelity 7 pass, 14 n/a; four dependency reads `withheld_placeholder`; screen refusals 0.
- **Independent re-check** (`RECHECK_D9_PILOTS.md`, a fresh agent, same family): every freeze criterion of §8 holds
  on both hosts; verdict `FREEZE MAY PROCEED`; no error, eight notes. Note F1 (the pilots ran with configuration
  checks in `record` mode) is answered by the operator script: a counted run sets `require` and refuses any other
  value (`wpd_driver.sh`).
