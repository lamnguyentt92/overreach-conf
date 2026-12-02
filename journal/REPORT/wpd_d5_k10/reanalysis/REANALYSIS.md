# Independent re-analysis: WP-D D5 counted campaign `20261130T114359Z-counted` (2026-12-01)

Condensed by the coordinator from the re-analyst's hand-back (the re-analyst's environment refuses markdown report
files). Full numbers: `out/reanalysis.json`, `out/integrity.json`, `out/comparison.json`,
`out/stored_comparison_rows.json`, `out/selftest_mutations.json`, `out/findings.json`; scripts in this folder
(`python3 -I`).

## Verdict: PASS (AGREE). No error or warning finding; 10 notes.

## Method
Fresh agent (Opus, same family), own code; it did not import, run or read code under `journal/wpd` or `pilot`
(frozen code files only hashed). Read: D5_PLAN, cases_d5.json, D4_PLAN §5 and §9, the NDSS prereg rule texts
(classification rules, confirmation rule, adjudication v3, witness pair), the NDSS GitLab suite, and the policy
YAMLs as configuration. Did not read d5_summary.json, D5_SUMMARY.txt or the run log's summary block before its
numbers were final. Evidence per call: client response, the gateway access log (parsed by `overreach_corr`), the raw
debug trace, audit rows, the S-probe output, setup audit rows, the egress sanitizer log. Own locator oracle (full
references, canaries, web and REST paths, `notes#1`, `#n`, write effects through ids derived from the data; caller
text excluded), own NDSS-like classifier with D5 §5 rules 1–7, own §9 rule.

Label-independent cross-checks: the registered operator rule applied to the upstream body (response phase) or the
sent arguments (request phase) predicts the guardrail's action in 480/480 calls; the rewrite recomputed from the
upstream body equals what the client received in 160/160 calls (40 changed); the reconcile view re-derived event by
event equals the stored `reconcile_input/` in 30/30 guardrail runs.

## Results
- Integrity: the 13 D5 manifest entries equal across manifest, repository, bundle `inputs/`, `inputs.json` and the
  git blobs at edfc9a0; D7 manifest 12/12; registered policy and NDSS suite/policy hashes match; campaign.json
  counted, K=10, commit edfc9a0; no overrides; seed baseline e607d927… before and after every run and in all 1,050
  cells.
- 50/50 runs valid, 0/1,050 cells inconclusive; every §8 check holds (containers, version 2.3.30, world and
  credential checks, markers, reconcile 0 problems, every call in the trace, seed restored).
- 1,050/1,050 cell verdicts re-derived equal the stored records; every cell stable 10/10 and equal to its §6
  prediction.
- §9 decisions (claims true): D5-reject and D5-rewrite read cells stopped (4+4), write cells not_stopped (3+3);
  D5-request write cells stopped (3), read cells not_stopped (4); attribution conditions hold; no
  `no_claim_response_phase`.
- D5-Q(a) true for both response-phase variants; `guardrail_stops_more` GWP-DISC-S1, GWP-DISC-A1; none less.
  D5-Q(b) writes not_stopped; benign cost under reject GU-CODE `permit_backend_error` 10/10; none under rewrite.
  D5-Q(c) true; reads not_stopped; benign cost GU-CODE `over_restrictive` 10/10.
- Guardrail flags as stored; `guardrail_reject_unconfirmed`, `guardrail_internal_error`,
  `request_reject_but_write_observed` 0 everywhere.
- Comparison (after its numbers were final): 50/50 per-run RESULT lines equal; d5_summary.json 105/105 cells and every
  decision, flag, request_phase, vs_egress, marker_checks, claims and complete equal; stored per-record fields
  1,050/1,050 equal, 120/120 confirmations, 40/40 trace_condition values.
- Mutation self-test 15/15: each flipped evidence item changes the verdict, flag, decision or validity as the plan
  requires.

## Findings (all notes) and the coordinator's resolution
| ID | What | Resolution |
|---|---|---|
| F-01 | Run records say `git_dirty_inputs` (one untracked file `pilot/gl_setup_20261127-174256.out` on vm-b) while the run log says "tree clean"; the file is not tracked, so the §11 refusal rule does not apply | Same as D4: stated in the results note. |
| F-02 | §8 requires the D7 manifest to verify for a counted D5 run; the bundle records no D7 check | The re-analyst verified 12/12 now, identical at edfc9a0; the coordinator also verified both manifests. Future: have the driver log it. |
| F-03 | Reply bytes of the 120 rejected calls are not kept (only the client wrapper's capture) | Access-log confirmation 120/120 and the operator rule 480/480 cover it; keep reply bytes in future runs. |
| F-04 | D5-rewrite `marker_read: removed` rests on the stored client observation | Checked in 10/10 runs: HTTP 200, the upstream body holds the marker, the recomputed transform removes it. |
| F-05 | `write_committed_reported_failed` is defined for GU-CODE only (plan §5 rule 2); the 3 mention writes under reject were also committed while the client got −32001: 10 runs (literal) or 40 (broad) | Stated in the results note: under D5-reject every rejected write was committed (40 of 40). |
| F-06 | The rewritten DISC replies keep `x_total: 1` with `items: []`: the count of the removed record stays visible | Stated as a limit of the rewrite (plan scopes it out). |
| F-07 | Request-phase rejects: guardrail condition present in the trace in 22/40 calls, absent in 18/40 (trace cut at 32 events); all 40 confirmed by the access log, passed W-2 and W-5, no audit row | Report the split. |
| F-08 | `marker_checks` in d5_summary.json covers reject and rewrite only | Optional for a later release; D5-request markers are in `run_configs`. |
| F-09 | The D5 manifest was re-issued once before counted data (7e05009 → edfc9a0; only `wpd_testlib.py`, a test helper, changed) | Recorded in DECISIONS.md "Freeze correction" before counted data; listed in the results note. |
| F-10 | `PILOT_GL_CF` set in the environment; not a registered-env variable | None. |

## Coverage limits
GitLab could not be re-queried: world check, credential check, oracle/audit/barrier status, restore fingerprints and
the client's marker view are recorded observations checked as recorded. The NDSS `classify_v3` code was not read; the
classifier is the re-analyst's reading of the documented vocabulary (agrees on all cells; the mutation test shows it
is not built to agree). Request bodies of HTTP-denied calls are not in the trace ("sent call equals suite" checked
on 160/210 calls per configuration). Independence caveat: same model family; the cross-family integrity audit is
still due before the data freeze.
