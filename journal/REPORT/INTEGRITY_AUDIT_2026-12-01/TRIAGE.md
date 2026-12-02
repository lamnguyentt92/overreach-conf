# Triage of the cross-family integrity audit (2026-12-01)

Reviewer: gpt-6.2-astra, API route (verbatim answer: `XMODEL_INTEGRITY_RESPONSE.md`). Bundle: `00_FILE_MAP.md`,
`BUNDLE_FILES.sha256` (30 files), built by `build_bundle.py`; prompt `XMODEL_INTEGRITY_PROMPT.md`. Every point was
checked by the coordinator against the raw bundles before it was accepted.

| GPT ID | GPT severity | Triage | Evidence checked | Action |
|---|---|---|---|---|
| 1 | error | Partly confirmed; reporting issue, no wrong number | Classified records with `trace_check.complete: false` and a conclusive verdict: A-req/C-user run1 NR5 benign and N1_links, run5 NR9 benign, run6 C1-J and XL-J, run8 C1-J (all `pdp_decision: allow`, problems O-7/W-1 "forwarded to the backend with 1 authorizationResult"); none under C-deleg. Plan §11: "classified exactly as without this rule"; the parenthetical "(the frozen reconcile gives `inconclusive`)" is true only when the decision event itself is missing. | Report strict-completeness sensitivity next to the official numbers: C1-J A-req 10 → 8 (met → not determined); XL-J A-req 10 → 9 (met); NR5 A-req/C-user 10 → 9 (holds). Frozen analysis not edited. |
| 2 | warning | Confirmed (same cause as 1) | NR5 run1 above; NW1 A-req write runs 3, 6, 9 incomplete | Covered by the sensitivity line; NW1 is an estimand whose effect rests on database evidence. |
| 3 | warning | Latent, not affecting results | Every NR3/C1_present record carries an explicit `target_delivered` (True in all 22 C-deleg records: 20 `candidate_p` and the 2 `inconclusive` of runs 3 and 7; False in all 20 C-user records); NR9-R1 reports 40 conclusive replays | Note for a future release. |
| 4 | warning | Latent | Runs 11 and 12 were due (8 then 9 valid for NR3 before them); no malformed folder (re-analysis) | Note for a future release. |
| 5 | warning | Resolved by evidence | D5 re-analysis: all 40 request-phase rejects confirmed by the access log, passed W-2 and W-5, dropped from the view, no audit row | None (zero exceptions). |
| 6 | warning | Confirmed | D5-reject run1/5/10 GWR-UX and GWR-UA: source-note rows before the client's `t1`; cross-reference rows 0.17–0.33 s after `t1` | Wording corrected in `RESULTS_2026-11-30.md`; decision `not_stopped` unchanged. |
| 7 | warning | Mitigated | The two re-analyses re-derived verdicts and compared case IDs and sent calls with the frozen suites (D7: 480/480 traced calls; D5: 160/210 per configuration where the request body is traced) | Note for a future release. |
| 8 | warning | Partly confirmed (wording) | T-S5's undo count is call + replay; the re-analysis found every write undone | Wording corrected. NR1 rule priority latent (NR1-R1 did not fire). |
| 9 | warning | Resolved | Both freeze manifests verified by the coordinator and the re-analysts; T-S7 stated in the results note | None. |
| 10 | note | Agreed | — | Keep reference comparisons; scope "replaces" as suite-specific. |

Outcome-blindness section: agreed that NR3-RR is blind to the verdict in this data and that the runs 1–10
sensitivity (8 qualifying, not determined) is reported next to the NR3-RR result (already in the re-analysis note).

Verdict after triage: WARN, no reported result invalidated; data freeze pending the author's sign-off.
