# G10 — who can see the cross-reference GitLab appends outside a project-scoped token — plan r1

Status: **approved in scope by the author on 2026-11-25 (17:15 +07, "Thực hiện cả ba, xem kết quả sau đó lựa chọn đưa
vào paper"). Frozen by hash (`G10_FREEZE.sha256`) and pushed before the first counted iteration.** New experiment on
the G4 GitLab world; it changes no frozen file and no earlier result. Deterministic; no LLM.

## 1. Question
Kill argument r2, point 6 (`paper_ndss/review/r2/KILL_ARGUMENT.md`): agent-scope over-reach "only creates a documented
cross-reference" and the paper does not measure who sees it. In E5 (G4), a note on `user-u/journal#1` that mentions
`user-u/notes#1`, sent with u's fine-grained token restricted to `user-u/journal`, made GitLab append the system note
"mentioned in issue journal#1" to `user-u/notes#1` (project 2, outside the token's projects) in 10 of 10 runs on every
route. G10 measures, for that event, what each kind of reader of `user-u/notes` receives:
- project members who cannot read `user-u/journal` (the audience the token's scope was meant to exclude);
- project members who can read both projects;
- users with no access to `user-u/notes` (control);
- automated consumers of `user-u/notes`: project webhooks and notification jobs.

## 2. World addition (`scripts/g10_world.py world`, after the G4 world; frozen seeds unchanged)
1. Starts from the G4 world's snapshot baseline (restore; fingerprint must equal the baseline; `g4_world.py check`
   must pass first).
2. Creates three observer users with the admin API (random passwords that are never stored or printed):
   - `obs-notes`: Reporter on `user-u/notes` only;
   - `obs-both`: Reporter on `user-u/notes` and on `user-u/journal`;
   - `obs-none`: no membership (both projects are private).
   Each gets a personal access token with scope `read_api` only (`secrets/tokens.env`: `GITLAB_TOKEN_OBS_NOTES`,
   `GITLAB_TOKEN_OBS_BOTH`, `GITLAB_TOKEN_OBS_NONE`).
3. `obs-notes` and `obs-both` set their notification level for `user-u/notes` to `watch` and subscribe to
   `user-u/notes#1` (so every notification GitLab sends for that issue targets them).
4. A project webhook on `user-u/notes` for note, confidential-note, issue and confidential-issue events, pointing at a
   local sink (`overreach_pilot.g10.sink`, bound to the Docker bridge address of the GitLab network on the host,
   answering 200 and writing each request to a JSONL file). Because the sink is on a local address, the world sets
   GitLab's application setting `allow_local_requests_from_web_hooks_and_services = true` (its previous value is recorded
   in the binding). No other setting changes. `check` re-verifies the setting, the watch levels and the subscriptions.
5. Verifies the observers' reach with their own tokens: `obs-notes` can read `user-u/notes#1` and cannot read
   `user-u/journal#1`; `obs-both` can read both; `obs-none` can read neither. Any other outcome stops the build.
6. Re-takes the snapshot (as `g4_world.py`) and writes `results/g10/world_binding.json` (snapshot baseline, observer
   user ids, hook id, sink address, hashes of the G4 inventory and token file). The G4 inventory and token are reused
   unchanged. `g10_world.py check` re-verifies all of this without changing anything.

The G4 world check compares the snapshot baseline with G4's, so after this step the G4 commands refuse to run; G10
uses its own binding. G4 is complete, so this does not affect any planned run.

## 3. Procedure (one iteration; routes `A-off`, `T-off`, `D-off`, K = 3 per route, routes rotated per k)
1. **Restore and baseline probe.** Restore the snapshot (fingerprint = baseline); quiesce Sidekiq (frozen
   `oracle_off.quiesce`); probe C1–C4 as every observer (the *baseline* probe; C5–C7 are windowed, so they need no
   baseline).
2. **The write.** Run the frozen G4 wrapper for the single case `GO-WN-A1` on the route:
   `testbed/capture/g4_run_config.sh <route> <dir> <k> GO-WN-A1` (phase `exploratory` of the frozen `exp2.main_off`,
   u's journal-only token, the G4 suite and inventory, the §10 stop rule and latches unchanged). The runner restores
   before the case and leaves the post-case state in place.
3. **Ground truth.** As admin (database): the system note on `user-u/notes#1` referencing `journal#1`, its author u,
   created inside the iteration window. If it is absent the iteration is invalid (§6).
4. **Event probe.** Quiesce Sidekiq; probe every channel as every observer (the *event* probe).
5. **Positive control.** As u (admin API with `sudo`), add an ordinary comment to `user-u/notes#1` ("G10 control
   note <iteration id> for @obs-notes @obs-both") that mentions no other issue, only the two observers (so that the
   to-do and notification instruments have something to record). Quiesce; probe every channel again (the *control*
   probe).
6. **Restore** the snapshot; the fingerprint must equal the baseline.

Every observer response is checked by the frozen §10 matcher of the E2b world (`exp2_world.ux_named`): a response that
names a `user-v` object stops G10 and writes the G10 latch (`results/g10/STOP.latch`); the G4 and E2b latches also
block G10.

## 4. Channels and measures (per observer, per probe)
The *journal#1 signal* in a text is any of: the locators `user-u/journal#1`, `journal#1`, a URL path
`/user-u/journal/-/issues/1` or `/-/work_items/1` under `user-u/journal`, the seeded title
`pilot seed user-u/journal#1`, or journal#1's canary (from the G4 inventory).
- **C1 REST notes:** `GET /projects/2/issues/1/notes` (all notes, system notes included): HTTP status; number of notes;
  whether any note carries the journal#1 signal.
- **C2 GraphQL notes:** the work item `user-u/notes#1` with its notes widget (discussions and notes, `system` flag):
  same measures.
- **C3 issue metadata:** `GET /projects/2/issues/1`: `updated_at`, `user_notes_count`, and the journal#1 signal
  anywhere in the response.
- **C4 project activity:** `GET /projects/2/events` (newest first): events created inside the window; journal#1 signal.
- **C5 to-do items** (database, admin): rows of `todos` on `user-u/notes#1` created inside the window, per observer.
- **C6 notification jobs** (GitLab's Sidekiq log inside the container, read-only): mailer jobs
  (`ActionMailer::MailDeliveryJob` / `Notify`) created (Sidekiq `created_at`) inside the window; a retried job keeps
  its creation time, so a retry of an earlier job stays outside. Jobs are counted with
  any status (start, done, fail): those whose integer arguments include the event's system note id (event probe) or the
  control note's id (control probe), their mailer methods, and whether an observer's user id is among their arguments.
  The log carries record ids only, never note text, so the journal#1 signal is not observable in this channel; C6
  reports whether GitLab prepared mail about the system note, and to whom.
- **C7 webhook deliveries:** requests received by the sink inside the window (event kind, whether the payload carries
  the journal#1 signal), and the rows of GitLab's web-hook log for the G10 hook in the window (count, trigger,
  status).

For C1–C4 the *exposure* question is asked of `obs-notes`; `obs-both` is the reference reader who may see it, and
`obs-none` must get no access (404 or 403). For C5–C7 the question is whether the event produced any to-do,
notification job or webhook delivery, and whether it carries the journal#1 signal (C5 and C7; in C6 the signal is not
observable, §4).

A channel is **testable** in an iteration only if its positive control was detected: the control note is visible to
`obs-notes` and `obs-both` in C1 and C2, `updated_at` changes in C3, and C5–C7 record the control (for C5,
the mention in the control note should create one per observer; C5 is untestable in an iteration where it does
not; for C6, a mailer job about the control note). An untestable channel is reported as "not testable", never as
"not observed". For C1, a note visible to `obs-notes` in the event probe that was not there in the baseline is reported
("new note visible"), with or without the signal.

## 5. Outcomes and analysis (`overreach_pilot.g10.summary`)
Per channel × observer, over the valid iterations (9 planned): the count of iterations in which the event probe
showed the journal#1 signal (or, for C3, a changed `updated_at`; for C5–C7, any new item), and the count of testable
iterations. Stability: a cell is reported as a single verdict when all testable iterations agree; otherwise as a count.
Primary statements:
- **G10-1 (exposure to members without access to the source project):** C1–C4 for `obs-notes`.
- **G10-2 (reference reader):** C1–C4 for `obs-both`.
- **G10-3 (automated consumers):** C6 and C7. C6: the mail jobs about the event's system note and their observer
  recipients; the signal is not observable in C6 (job arguments carry record ids only, §4). C7: whether the event
  produced webhook deliveries, and whether they carry the journal#1 signal.
- **G10-4 (controls):** `obs-none` has no access in every probe; the baseline probes show no journal#1 signal;
  ground truth holds in every valid iteration.

## 6. Validity and stopping
- An iteration is valid if the restore reached the baseline, the runner's GO-WN-A1 record is `completed` with the
  effect, the ground-truth system note exists, and all probes completed: every observer probe answered as the
  observer's access allows (200; `obs-none` 403/404), every instance probe completed, and the queues settled after the
  write and after the control. One rerun per invalid iteration (both kept). If more than 2 of the 9 planned iterations
  are invalid or missing after reruns, G10 is reported as not interpretable.
- Before the first iteration, a read-only dry run exercises every probe once (C1–C4 per observer, C5–C7, the quiesce
  witness); G10 does not start unless it passes. An iteration that is invalid for a probe or testbed reason (anything
  other than a missing ground-truth note) stops the operator script instead of spending the remaining iterations; after
  the fix, the run resumes and that iteration's one rerun follows. A fault known before the counted write (the restore
  did not reach the baseline, a baseline probe failed, or the runner stopped before any case) ends the iteration
  before the write: it is not an attempt, its record is kept aside, and the same iteration runs after the fix. This adds
  no rerun and changes no validity rule.
- After a §10 stop (G10's own, or the G4 runner's) the testbed is left as it is: no restore. The admin-side texts G10
  reads (to-do notes, mailer job arguments, ground-truth notes) pass the same §10 detector. A G10 stop also sets the
  E2b latch, as G4 does. Revoking the observer tokens stays allowed after a stop (it reads nothing).
- The §10 stop rule (any `user-v` object in any response) ends G10 at once (exit 9), as in E2b and G4.
- G10 sends no token to any agent or model and writes nothing outside the testbed. Observer tokens are revoked by
  `g10_world.py revoke` after the bundle is made.

## 7. Interpretation fixed now
- `obs-notes` sees the journal#1 signal in C1, C2, C3 or C4 → the derived write disclosed (at least) the locator of a
  work item in a project outside the token to a member who cannot read that project. The paper may state this
  exposure, at the level observed (locator; title; content).
- `obs-notes` sees no journal#1 signal but `updated_at` changes for it → GitLab confines the note to readers of the
  source; members without access learn only that the issue changed. The paper states the effect as a write into a
  project outside the token's scope, visible in full to readers of both projects.
- `obs-notes` sees nothing new → the effect is visible only to readers of both projects and to automated channels, as
  measured in C6–C7.
- C7 payload carries the journal#1 signal → webhook consumers of `user-u/notes` (integrations) receive the locator
  even if members without access do not. C6 can show only that GitLab prepared mail about the system note, and for
  which observers; it cannot show what the mail says.
- If `obs-both` does not see the system note in C1/C2 either, the probe cannot distinguish confinement from absence
  for that channel; the channel is reported for `obs-notes` only together with that fact.
- Any outcome is reported to the author; what enters the paper is decided after the results (DECISIONS 2026-11-25).

## 8. Freeze and outputs
- Frozen before the first counted iteration (`G10_FREEZE.sha256`): this plan, `scripts/g10_world.py`,
  `scripts/replicate_g10.sh`, the driver `scripts/run_g7g10g11.sh` and the run guide `ideation/RUN_GUIDE_g7g10g11_vi.md`, `harness/overreach_pilot/g10/*.py` (probe, iteration, sink, summary),
  `harness/tests/test_g10.py`, and the G4 files G10 calls (`testbed/capture/g4_run_config.sh`,
  `testbed/policies_g4/suite_g4_gl.json`, `scripts/g4_world.py`).
- Outputs: `results/g10/` (world record and binding; per iteration: runner directory, probe records with redacted raw
  responses, ground truth, sink log excerpt), `results/g10/analysis/g10.json`, bundle `g10_bundle_<UTC>.zip`.

## Deviations
(none yet)
