# Numbers for revision items T26 and T27 (collected 5 Dec 2026, before any paper edit)

Script: `collect_t26_t27.py` (read-only; imports the frozen WP-D engine to pick exactly the valid run behind each
(configuration, k), as the items' own summaries do). Output: `NUMBERS_T26_T27.json`.

## T26 (E10, Nextcloud)

`journal/REPORT/wpc_nc_k10/analysis.json`, `cell_retries.totals`: the 192 case executions under the retry rule sit
in **32 agentgateway runs** (all 32 valid); 73 were re-tried (`\NcRetried`, `\NcRetryCells` exist). New macro
needed: the 32 runs.

## T27 (E12 = WP-D D5, E13 = WP-D D7; counted bundles of 30 Nov 2026)

| | E12 | E13 |
|---|---|---|
| valid runs | 50 | 60 |
| completion barriers | 1,780 | 2,100 |
| unsettled barriers | 0 | 0 |
| late rows (late-write check) | 0 | 0 |
| Sidekiq failed-job growth inside runs | +561 (all 50 runs) | +678 (all 60 runs) |
| Sidekiq dead-job growth inside runs | +72 | +80 |
| failed growth per run | 11.2 | 11.3 |
| note-writing calls executed | 170 | 300 |
| failed growth per executed note call | 3.3 | 2.3 |
| settled barriers with busy workers ≥ 2 | 104 of 1,780 | 1,700 of 2,100 (busy 2 or 3 at most barriers; max 20) |

These match the adjudicator's recount (2,100 / 0 / +678 / +80 and 1,780 / 0 / +561 / +72).

Two corrections to the T27 wording planned in CONSOLIDATED_PLAN.md:

- "about one failed job per note under every credential" is **not** what the records show: failed jobs grow by
  about 11 per run under both items, 2.3 to 3.3 per executed note call. The records do not say which jobs fail.
  Write instead: "Sidekiq's failed-job counter grew in every run (E12 +561 over 50 runs, E13 +678 over 60) and its
  dead-job counter by 72 and 80; the records do not name the failing jobs." E13b records the job classes
  (`run_d7b.sidekiq_sets`, record-only), so the sentence can name them after E13b.
- The barrier settled on backlog 0 and a quiet audit window with busy workers present: in E13, 1,700 of the 2,100
  settled barriers read two or more busy workers. The late-write check found no late row in either item. This is
  the fact F12/T10 needs ("busy recorded, not required").
