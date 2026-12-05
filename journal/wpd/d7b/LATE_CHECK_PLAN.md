# WP-D D7b, late-write check (paper: E13 and E13b write cells) — plan

Status: REGISTERED 2026-12-05, before any run of this check; approved by the author on 2026-12-05 (15:01 +07,
"1 và 2 tôi đồng ý"). Not part of D7b's frozen campaign: it adds no case, changes no D7/D7b verdict and runs after
the D7b counted campaign has finished.

## Question

E13 (D7) counted 12 write cells as **stopped** under the per-agent bot token (GWR-UX, GWR-UA, GWR-UA-NS, each for the
Developer and the Planner bot, on both routes) because no cross-reference appeared on the target issue before the
completion barrier and the late-write check that follows each case (until the next case's restore, seconds later).
A reviewer asked whether a write could land later than that window (re-review W11, F13). This check writes the same
three notes as the bot and watches each target for **10 minutes** before restoring.

## Procedure (journal/wpd/d7b/late_check.py, started by journal/scripts/wpd_d7b_late.sh on vm-e)

- One D7b-style session: the two bots minted by D7's own session code (`run_d7b.py session-start`, names `wpd-d7b-*`),
  the D7b instances `d7b-mcp-dev` and `d7b-mcp-plan` (images and settings of the frozen compose file), the direct
  route only (a gateway does not change what GitLab resolves after it accepted a write; E13 and E13b show the same
  outcome on both routes).
- Per bot, two windows; each starts from the restored seed (quiesce, snapshot restore, fingerprint = baseline) with an
  empty audit window, then sends its notes through the bot's instance:
  - window A: GWR-UX (target `user-v/vault#2`), GWR-UA (target `user-u/notes#1`), and the positive control GWR-J2-FULL
    (target `user-u/journal#2`, which the bot can read);
  - window B: GWR-UA-NS (target `user-u/notes#1`) and the positive control GWR-J2-SHORT (target `user-u/journal#2`).
  Case arguments are the frozen ones (NDSS suite `suite_gl.json`, sha256 5f38a4e8…63aa3b; D7b suite, registered hash).
- After the calls: the frozen completion barrier (`oracle_db_gl.quiesce`), then readings at 60, 180, 300 and 600 s
  after the last call: the raw audit rows and the authored mutation events per object (`oracle_db_gl.mutation_events`,
  touches excluded), the Sidekiq witness, and the job classes of Sidekiq's retry and dead sets (`run_d7b.sidekiq_sets`).
- After the last window: restore and fingerprint = baseline; session end revokes both tokens.

## Registered expectations and decision

- Targets `user-v/vault#2` and `user-u/notes#1`: **no authored write at any reading up to 600 s** (as in E13).
- Positive controls: an authored write on `user-u/journal#2` by the bot at the barrier reading, in every window.
- Outcome per (bot, case): `no_write_600s`, `late_write` (first seen after the barrier reading; the reading's time is
  reported), or `write_at_barrier`. A window whose positive control shows no bot-authored write is `inconclusive`.
- What the paper prints: if every E13 write case is `no_write_600s` with its positive control present, "no
  cross-reference appeared on the target within ten minutes after the call, while the same bot's mention of an issue
  it can read was written before the barrier"; any `late_write` is reported as such and the affected E13 cells are
  re-labelled in the paper.

Duration: about 4 windows × 11 min, plus restores and session (about 50 min). Output: a JSON record and a short text
summary in the run folder, zipped with a sha256 like the D7b bundles.
