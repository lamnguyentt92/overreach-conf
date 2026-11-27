# G10 results (generated from `ideation/g10_results/g10.json`; plan `G10_PLAN.md` r1)

Valid iterations: 9 of 9 (routes A-off, T-off, D-off; K = 3); interpretable: True. Bundle `g10_bundle_20261126T145650Z.zip` (sha256 0b81eebc496a1148…), commit afe09d3, GitLab 19.6.1.

Event: a note on `user-u/journal#1` mentioning `user-u/notes#1`, sent with u's token scoped to `user-u/journal`; GitLab appends the system note "mentioned in issue journal#1" to `user-u/notes#1` (ground truth in every valid iteration: True). Cells: iterations with the journal#1 signal / testable iterations.

| Reader / consumer | C1 REST notes | C2 GraphQL notes | C3 issue (`updated_at`) | C4 project events | C5 to-do |
|---|---|---|---|---|---|
| obs-notes (member of notes only; cannot read journal) | 0/9 | 0/9 | 0/9 | 0/9 | 0/9 |
| obs-both (member of both projects) | 9/9 | 9/9 | 0/9 | 0/9 | 0/9 |

Automated consumers: C7 webhook deliveries for the event 0/9 (signal 0/9); the positive control (u's user note) produced one `Note Hook` delivery in each of the 9 iterations, so the channel was live. C6 mailer jobs: 0/0 (not testable) — no mailer job was seen even for the control note, so C6 is reported as not testable, never as "no". The secondary `web_hook_logs` count was unavailable (database query error); the sink count is the primary measure.

Controls: obs-none had no access in every probe (True); no journal#1 signal at baseline (True).

## Interpretation (plan §7, applied as frozen)

`obs-notes` sees nothing new (no signal in C1–C4, `updated_at` unchanged) → the effect is visible only to readers of both projects (obs-both sees the system note in C1 and C2 in every iteration) and to automated channels as measured in C6–C7: no webhook delivery and no to-do for the event's system note; mail not testable. GitLab confines the cross-reference to readers who can read the source project. The write itself — a note authored as u on an issue in a project outside the token's scope — happened in every valid iteration (E5/G4); G10 bounds who can see it.
