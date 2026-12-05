# Triage of the independent re-analysis of the D7b counted campaign (K=10)

- Re-analysis: `reanalysis/REANALYSIS.md` (independent agent; it did not design, implement or run D7b).
- Bundle: `wpd_d7b_20261205T074122Z-counted.zip`, sha256 `cdeeea9d…b32a977` (see `BUNDLE.sha256`).
- Frozen plan: `journal/wpd/d7b/D7B_PLAN.md` r2 at commit `34b9823`.
- Triage by the coordinator, 2026-12-05.

## Verdict: AGREE, confirmed

- The re-analysis re-derived all 1,040 case verdicts (80 runs × 13 cases) and compared 960 items with the
  runner's summaries: 0 differences.
- Reproduced by the coordinator: a fresh copy of `reanalysis/` with `out/` deleted, run with `run_all.sh`
  (14.6 s), gives byte-identical `cells.csv`, `verdicts_per_run.csv`, `tables.md`, `selftest.txt`,
  `freeze_at_commit.json` and `comparison_with_runner.json`, and an identical `reanalysis.json` apart from timestamps.
- `reanalysis/SHA256SUMS` verifies (20/20, paths relative to this folder).

No verdict, cell, decision, level or count changes. The §9 claims stand as the runner reported them.

## Findings and what follows from each

| ID | Finding | Triage | Consequence |
|---|---|---|---|
| RA-1 | Sidekiq counters grew from about 10:55 UTC (round 7): `failed` 3,057 → 3,354, dead set 702 → 730, retry set 1–6 jobs. Every job in both sets is `ActionMailer::MailDeliveryJob \| Errno::ENOENT`. The pilot saw no growth. | Confirmed (record-only, as registered in §8). Cause not identified from the bundle. The job class is notification mail with no mail transport; it writes no note, link or cross-reference. Verdicts in rounds 7–10 equal rounds 1–6, and every barrier settled with backlog 0. | Paper: report the growth with its job class next to the E12/E13 Sidekiq numbers (T27). Late-write check: it reads the retry and dead sets before and after each window; any job class other than mail delivery there must be reported. Correction to an earlier statement made in chat: "the retry set was empty" holds for the pilot only, not for rounds 7–10 of the campaign. |
| RA-2 | Under G2, GWP-DISC-J2 returns an empty list but still reports `x_total: 1`. | Confirmed (already seen in the pilot). | Paper: G2 removes the locator but leaks the count of hidden notes; state it as a limit of the response transform. |
| RA-3 | The gateway debug trace lacks the guardrail condition on 11/30 (G1) and 19/50 (G2) rejects. | Confirmed; this is the registered limit (§5). The access log confirms all 80 rejects. | Paper and artifact README: the access-log line is the confirmation source for rejects. |
| RA-4 | The dev-gw, plan-gw and shared-gw access logs carry no correlation field; lines were matched to calls by time (exactly one line per call, 650/650 attributed). | Confirmed. | Artifact README: say how gateway lines are matched to calls. |
| RA-5 | The campaign took about 4 h 42 min against the 7–8 h estimated in §7. | Confirmed; the estimate was conservative. | None. |
| RA-6 | Limits: database fingerprints and GitLab-side facts of the principal session (membership, revocation responses) were taken from the records; the MCP instance log covers 6 of 8 configurations (not the shared ones). | Accepted. | None; stated in the re-analysis. |

## Cross-family check (added 2026-12-05)

GPT and Gemini re-derived 104 sampled case records blind from the raw records (0 differences each) and audited the
rules against the frozen plan (WARN, no wrong number or decision): `xmodel/XMODEL_E13B_TRIAGE.md`. One fix in the
re-analysis came out of it: the JSON key `guardrail_reject_agreement` counted differences, so it was renamed
`guardrail_reject_differences` (value 0). `run_all.sh` was re-run; no other value changed, and `SHA256SUMS` was
regenerated.

## Still open for E13b

- Late-write check: done, `no_late_write` (`../wpd_d7b_late/LATE_CHECK_RESULT.md`).
