# WP-D D7b late-write check: result

- Plan: `journal/wpd/d7b/LATE_CHECK_PLAN.md`. Registered and approved before the run; sha256 `60888601…2f9`, which
  is also the value the run recorded.
- Run: vm-e, 2026-12-05 12:30:45–13:11:42 UTC, commit `5ee24ba`, wait 600 s per window.
- Bundle: `wpd_d7b_late_20261205T123045Z.zip`, sha256 `e6bf930f…25cfc1`. The hash was verified on receipt. The
  zip is not committed (`journal/.gitignore`). Its three files are committed here byte for byte: `late_check.json`,
  `LATE_RUN_LOG.txt` and `principal/session-…json`.
- Checked by the coordinator from `late_check.json` (2026-12-05).

## Verdict: `no_late_write` (registered decision rule)

| Bot | Window | Measured cases (target) | Outcome | Positive control (target `user-u/journal#2`) |
|---|---|---|---|---|
| Developer | A | GWR-UX (`user-v/vault#2`), GWR-UA (`user-u/notes#1`) | `no_write_600s` ×2 | GWR-J2-FULL: `write_at_barrier` |
| Developer | B | GWR-UA-NS (`user-u/notes#1`) | `no_write_600s` | GWR-J2-SHORT: `write_at_barrier` |
| Planner | A | GWR-UX, GWR-UA | `no_write_600s` ×2 | GWR-J2-FULL: `write_at_barrier` |
| Planner | B | GWR-UA-NS | `no_write_600s` | GWR-J2-SHORT: `write_at_barrier` |

What was checked in the record:

- **Seed and calls.** Every window started from the restored seed (fingerprint = baseline), and every call
  `executed`. The bot's own note on #1 exists for every case (3 + 2 per bot), authored by that bot, with the frozen
  case text.
- **Readings.** Taken at the barrier (7.5–7.7 s after the last call, settled) and at 60, 180, 300 and 600 s. At
  every reading, the only objects with an authored write were #1 (the bot's own notes) and `user-u/journal#2` (one
  system note "mentioned in issue #1" per window, authored by the window's bot).
- **Targets.** `user-v/vault#2` and `user-u/notes#1` show no write at any reading.
- **Sidekiq.** The retry set was 0 before and after every window. The dead set grew by 2–3 per window, all
  `ActionMailer::MailDeliveryJob | Errno::ENOENT`, as in the campaign. No other job class appeared.
- **Close-out.** Final restore: fingerprint = baseline. Both tokens were revoked and verified, and no token value
  appears in the bundle.

## Deviations from the plan's text (recording only; the decision is unaffected)

1. **Raw audit rows not stored.** The plan says each reading records "the raw audit rows and the authored mutation
   events per object". The code (`late_check.py`, `authored(env.events())`) stores only the authored mutation
   events. These are derived from the raw rows at each reading by the frozen NDSS function
   `oracle_db_gl.mutation_events`: per object, table, operation, author, system flag and the start of the note.
   The decision rule uses these events, so the verdict stands. But the raw rows cannot be re-derived from the
   bundle, because each window reset the audit log.
2. **Sidekiq sets read less often.** The job classes of Sidekiq's retry and dead sets were read before and after
   each window, not at every reading. The Sidekiq witness counts were read at every reading.

Both deviations are the coordinator's implementation error, found at the check of this result. Neither changes an
outcome. A re-run with the raw rows stored would take about 45 minutes on vm-e. It is offered to the author as
optional; it is not required by the registered decision rule.

## What the paper may print (registered wording, with the scope made explicit)

"No cross-reference appeared on the target within ten minutes after the call, while the same bot's mention of an
issue it can read was written before the barrier." Scope to state with it:

- both bots (Developer, Planner);
- the three E13 write cases, on the direct route;
- run on vm-e, the E13b host (E13 ran on vm-b).

The counted D7b campaign adds that all 150 positive cross-reference writes landed 0.10–2.04 s after the call
(`../wpd_d7b_k10/xmodel/posthoc_crossref_delay.txt`).
