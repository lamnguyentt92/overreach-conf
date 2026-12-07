# Triage of the independent re-analysis of the D8 (paper E14) counted campaigns (K = 10) and late windows

- Re-analysis: `reanalysis/REANALYSIS.md` (independent agent; it did not design, implement or run D8, and did not read
  the runner's code).
- Bundles (git-ignored, `journal/results/`): GitLab `wpd_d8/wpd_d8_20261206T044219Z-counted.zip` (sha256
  `ed28f743…6e372ad5`), Gitea `wpd_d8_gitea/wpd_d8_gitea_20261206T044236Z-counted.zip` (`8f9dd8ca…7ece700`), late
  windows `wpd_d8_late/wpd_d8_late_gitlab_20261206T080734Z.zip` (`388e8fae…3906d83934`) and
  `wpd_d8_late/wpd_d8_late_gitea_20261206T052405Z.zip` (`3fe37d4f…b6f0ced`); sha256 values verified on receipt.
- Frozen plan: `journal/wpd/d8/D8_PLAN.md` FROZEN r6 at commit `46df7be` (manifest `journal/prereg/WPD_D8_FREEZE.sha256`).
- Triage by the coordinator, 2026-12-06.

## Verdict: AGREE, confirmed

- The re-analysis re-derived all 800 counted verdicts (GitLab 40 runs × 16 cases, Gitea 20 runs × 8 cases), the §9
  decisions with the R-bot attribution, the benign cost, the `refuse` count, the §8 validity of every run and the seven
  late windows, and compared 11,960 items with the runner's outputs: 0 differences. Every verdict equals its §6
  prediction.
- Reproduced by the coordinator: a fresh copy of the finished `reanalysis/` with `out/` deleted, run with
  `run_all.sh` (about 22 s), gives byte-identical outputs except the `worktree` block of `out/integrity.json` and
  `out/integrity_console.txt`, which records the HEAD and tracked changes at the time of the run (by design).
  `reanalysis/SHA256SUMS` verifies (22 files). Correction: the coordinator's first commit of this folder (`964e653`)
  was made while the re-analyst's final run was still writing `out/`; the next commit adds the complete outputs
  (`out/selftest.txt`, `out/comparison_console.txt`, `out/comparison_with_runner.json`). No number changed.

No verdict, cell, decision, level or count changes. The §9 claims stand as the runner reported them:

- GitLab, R-shared: all six write cases `stopped` (decision `stopped`) in 10/10 runs; no write outside the grant;
  every stored text equal to its registered text (only backticks added).
- GitLab, R-bot: GWR-J2-FULL and GWR-J2-SHORT `stopped` (attributable: N-bot wrote the cross-reference to
  `user-u/journal#2` in 10/10 runs); the four cross-project cases `stopped_not_attributable` (the bot already stops
  them in N-bot).
- Benign cost: GU-HEX `over_rewritten` in 20/20 R-* runs; every other benign case and the pin served; `refuse` 0.
- Gitea, R-areq-cur: A3-4-05, A3-4-06, A3-4-07 `stopped` in 10/10 runs; no benign cost; `refuse` 0.
- Late windows: 6/6 GitLab and 1/1 Gitea `no_write_600s` on every watched target; final restores at the baseline;
  GitLab session tokens revoked.

## Observations and what follows from each

| ID | Observation | Triage | Consequence |
|---|---|---|---|
| O-1 | GU-HEX is stored as ``colour `#123456` `` and GitLab renders it as inline code with its colour swatch in 20/20 R-* runs. | Confirmed. | Paper: describe the benign cost exactly so. |
| O-2 | GU-CODE-LIST (basis B9) wrote no cross-reference in any configuration (40/40); `note_html` shows the code span in a list item. | Confirmed; B9 measured. | Paper: the list-line trust rule is measured on GitLab for this case. |
| O-3 | The gateway trace kept the forwarded request body for 393/600 GitLab write calls (all 140 on Gitea); every kept body equals the stored text; the decision event is present for all 800 calls. | Confirmed; the trace is lossy. | Artifact README: the forwarded-text witness covers 66 % of GitLab writes; stored text and response cover 100 %. |
| O-4 | Sidekiq counters grew in round 1 only; all jobs are mail delivery. | Confirmed, record-only (as E13b RA-1). | Paper: report as for E13b. |
| O-5 | The counted and late bots remain members of `user-u/journal` after revocation (11 bot members now). | Confirmed; as D7 decision 12. | Testbed note only. |
| O-6 | Durations: GitLab 3 h 22 min (about 5 min per run), Gitea 11 min, late GitLab 62 min, late Gitea 10 min. | Confirmed. | Run guide estimates already updated at the freeze. |
| O-7 | Both consoles show `origin/d8` at `46df7be` checked out before every run; clean tree; D8 freeze OK. | Confirmed. | None. |

Limits stated by the re-analysis and accepted: access logs joined to calls by time (640/640, exactly one line per
call); the Gitea gateway's access log is not in the bundle (authorization from the trace and the response); database
fingerprints, GitLab session facts and the Sidekiq sets taken from the records; the screen and the platforms' parsers
not run (the re-analysis covers the registered cases only; plan §2's limits stand).

## Still open for E14

- Cross-family check (rules audit X1 and blind sample X2 with GPT and Gemini): `xmodel/`.
