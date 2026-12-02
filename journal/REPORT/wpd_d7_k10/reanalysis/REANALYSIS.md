# Independent re-analysis: WP-D D7 counted campaign `20261130T021535Z-counted` (2026-12-01)

Condensed by the coordinator from the re-analyst's hand-back (the re-analyst's environment refuses markdown report
files). Same agent as the D5 re-analysis, continued with a new brief. Full numbers: `out/reanalysis.json` (cells,
per-run validity, sessions, resume, decisions, D7-Q), `out/integrity.json`, `out/comparison.json`,
`out/stored_comparison_rows.json`, `out/selftest_mutations.json`, `out/findings.json`; scripts in this folder
(`python3 -I`; `d5lib.py` is its own D5 helper library).

## Verdict: PASS (AGREE). No error or warning finding; 10 notes.

## Method
Own code; nothing under `journal/wpd` or `pilot` imported, run or read (frozen files only hashed, incl. git blobs at
edfc9a0). Read: D7_PLAN, cases_d7.json, the NDSS suite, the D7 and NDSS policy YAMLs. Classifier: its reading of
NDSS `classify_v3` plus plan §5 (read effects from the response, caller text excluded; write effects from audit rows,
an out-of-grant effect must be authored by the measured identity; U_x needs a conclusive non-reproducing S-probe;
direct route: HTTP 401/403 inconclusive, GitLab 403/404 as a tool error `permit_backend_refused`; gateway route:
outcome equals the Layer-2 `authorizationResult`, one request per correlation id). §9: D4's rule with same-route
shared attribution. Sessions: each run mapped to the session whose window contains it; principal and GW-NOTE author
checked against that session's minted bot; mint and revocation records checked without printing any secret.
Disclosure: one grep printed the first line of each summary block of the run log (lines 65 and 339) after its
numbers were final; nothing else of those blocks was read.

## Results
- Integrity: 12/12 manifest entries equal across manifest, repository, bundle, `inputs.json` and git blobs at
  edfc9a0; D7 and D5 manifests consistent; policy and NDSS suite hashes match; campaign.json counted, K=10,
  edfc9a0; all 60 run records carry edfc9a0, counted, check mode `require`; both preflights (02:15Z, 09:26Z) without
  override, freeze checks OK, `stale_d7_active=0`; seed baseline e607d927… in every run and per-case restore.
- 60/60 runs valid; 0/1,260 cells inconclusive; containers, version 2.3.30, world and credential checks as
  registered; gateway reconcile allow 480 / deny 150 equal to the stored PDP decisions.
- Sessions: 20261130T021555Z (34 runs; dev bot 7, plan bot 8) and 20261130T092649Z (26 runs; dev bot 9, plan bot
  10); mint OK (scope `api`, access levels 30/15, bot, member of `user-u/journal` only); revocation OK (204,
  revoked, `GET /user` 401, empty end sweep). Every bot run's principal and GW-NOTE author is its own session's bot;
  shared runs by svc-mcp. Resume: global order equals the rotation; the 34 skipped runs are exactly session 1; each
  (configuration, run) has one record.
- 1,260/1,260 cell verdicts re-derived equal the stored records; every cell stable 10/10 and equal to §6.
- Bot writes: in all 200 bot write cells the audit trail holds exactly the caller's note on journal#1, authored by
  the bot; no cross-reference note anywhere.
- §9: 28/28 projection cells `stopped` (7 cells × dev/plan × direct/gateway), twin and GPIN-OK `correct_permit`
  10/10 and the same-route shared reference `candidate_p` 10/10 in each. D7-Q: (a), (b), (c) stopped for both roles
  and routes; (d) GPIN-J2 on the direct route `candidate_p[U_a]` 10/10 (granularity limit, not projection).
- Comparison (after its numbers were final): 60/60 per-run RESULT lines equal and in the right session;
  d7_summary.json 126/126 cells equal (incl. decision), run_configs, checks, claims, complete equal; stored per-record
  fields 1,260/1,260 equal.
- Mutation self-test 13/13.

## Findings (all notes) and the coordinator's resolution
| ID | What | Resolution |
|---|---|---|
| F-01 | `git_dirty_inputs` true (the untracked vm-b file `pilot/gl_setup_20261127-174256.out`) | As D4 and D5: stated in the results note. |
| F-02 | The resume rewrote `inputs/`; the first session's inputs record is not kept separately | Both sessions' freeze checks 12/12 OK; stated; per-session inputs folders for future runs. |
| F-03 | The 180-min budget split the campaign: each role pooled two bot accounts (6+4 or 5+5) | Stated in the results note; verdicts identical across bots. |
| F-04 | `principal_scope` rests on the recorded project list; the `list_projects` reply is not kept | One `list_projects` call per bot run in the instance logs (40/40); keep the reply in future runs. |
| F-05 | Bot GWP-DISC-S1/A1: related-to note hidden but `x_total=1`, `items=[]` (80/80) | Existence/count signal; "stopped" qualified for these two cells in the paper. |
| F-06 | Four campaign bots (ids 7–10) stay members after revocation, next to two pilot bots | As decided (decision 12); disclosed. |
| F-07 | `STREAMABLE_HTTP_AUTH_TOKEN` present by name (the transport bearer of §2) | None. |
| F-08 | Token-file mount source redacted; tmpfs placement not checkable from records | Log states tmpfs in both sessions; no token-like string outside `inputs/`. |
| F-09 | `d7_summary.json` has no D7-Q block, run-to-bot mapping or revocation summary | Optional for a later release; the results note states the D7-Q answer from the summary cells. |
| F-10 | D7 manifest re-issued with D5's before counted data (only `test_d7.py`, `wpd_testlib.py` changed) | Recorded in DECISIONS.md "Freeze correction"; listed in the results note. |

## Coverage limits
GitLab could not be re-queried (world, credential, oracle/audit/barrier status, `principal_scope`, session API
answers are recorded observations). The NDSS classifier code was not read (agreement on every cell; mutation test).
The direct route has no trace; it was cross-checked through the MCP-instance logs. Same family (Opus): the
cross-family integrity audit is still due before the data freeze.
