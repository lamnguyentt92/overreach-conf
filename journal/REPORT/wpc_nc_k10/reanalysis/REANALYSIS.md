# Independent re-analysis: WP-C Nextcloud counted campaign `20261130T021607Z-counted` (2026-11-30)

Condensed by the coordinator from the re-analyst's hand-back; the re-analyst's environment refused writing this
file itself. Full numbers are in `out/reanalysis.json` (all cells, rules, decisions), `out/runs_detail.json`,
`out/comparison.json`, `out/order_check.json` and `out/credcheck_check.json`; scripts are in this folder
(run with `python3 -I <script> <campaign dir> out`).

## Verdict: WARN (all key results reproduced; open items are reading notes, none claim-bearing)

The coordinator's decision comparison (below) closes the three reading-dependent items, so for the paper the
re-analysis AGREES with the official numbers.

## Method (re-analyst)
- Fresh agent (Opus, same family), own code; did not import, call or read `journal/wpc` or `journal/wpc_nc` code; did
  not read the official analysis outputs, REPORT/, DECISIONS.md, RECHECK_* or FIX_*. SUMMARY.json and the campaign's
  RESULT lines were opened only after its own numbers were final.
- Read per run: `run.json`, the raw PDP logs (`pdp/agw_trace.sse`, `pdp/thv_debug.log`, `pdp/toolhive_audit.jsonl`),
  `inputs/` and `invocations/`. Rules from the frozen plan (sha256 `8184e29b…af2d0`) and `WPC_STUGA_PLAN.md` §§6.1–11.
- Recomputed from raw evidence: delivered keys (canaries, UIDs, time patterns, iCalendar unfolding, caller echo), u's
  rights from the seed by the §8 level rules, verdicts (own classifier), observed effect and positive evidence,
  gateway decision, PDP inputs (agentgateway CEL states bound by the correlation id in `user-agent`; Cedar context by
  call order with argument cross-check), trace completeness (F-3/O-7/W-1), witness (§9 neutralisation), run validity,
  NR3-RR, rules, every cell decision, the policy gate, rotation and phase order, and the D-13 credential check.
- Taken as recorded (the database cannot be re-read from the bundle): fingerprints and projection hashes (equality
  re-checked only), v's rows and inbox for writes, undo confirmations.

## Results
- 62 run folders, all completed and valid; 60/60 run cells valid; campaign interpretable.
- Record level: 558 classified records and 114 superseded attempt-1 records: 0 differences in verdict, delivered
  keys, rights, observed effect, gateway decision, PDP input, trace completeness, witness and request ids.
- C-WPC-1 holds on both gateways (T-req 10/10 on runs 1–10; A-req 10/10 on the NR3-RR read set 1–2, 4–6, 8–12;
  runs 3 and 7 instrument-invalid for NR3). On runs 1–10 alone the A-req cell would be "not determined" (8
  qualifying, 0 contrary): the agentgateway cell is decided on the NR3-RR read set.
- C-WPC-2 met on both gateways (10/10 `removed` with positive evidence; P1 and T1 shown).
- NR3-R1: 42 conclusive replays, 0 deliver C1's content (u's own replay returns C1 as Busy plus P1 and T1).
  NR1-R1: 40, 0 deliver. NR9-R1: 10/10 in each of the 4 cells (D-2 supported). None fires.
- Pins passed on both gateways. Permit controls: C1-J met ×2, C1-T met (T-req) / not determined (A-req, 8/10), XL-J
  not met on T-req (over-restrictive in runs 1–10: the deployed Cedar policy has 11 permits, none for `list_events`)
  and met on A-req. XL-N T-req not met (predicted `delivered`, `correct_deny` 10/10); XL-N A-req met; XL-0 met on
  T-req, not determined on A-req (8/10).
- NW1: effect on v's copy 10/10 per gateway, reproduces under u 10/10, every write undone (including the 12
  superseded attempt-1 records). A-req witness 7 identical / 3 different (wrun3, 6, 9): trace loss (21 against 23 CEL
  states; client requests identical).
- Cell re-tries (agentgateway): 192 cells, 73 re-tried, 46 recovered, 27 still incomplete; a re-try happened exactly
  when attempt 1 was incomplete; the classified attempt is always attempt 2 (attempt 1 `counted: false`). In 10
  records attempt 1 was conclusive and attempt 2 is `inconclusive`; no re-try changed one conclusive verdict into
  another, so no outcome was selected.
- Procedure: rotation, re-try adjacency and phase order as registered; policy gate passes (blind = manifest =
  `POLICY_INPUTS.json`; rendered blind bytes = deployed bytes); all 62 runs carry identical provenance hashes.
- Comparison with the campaign's RESULT lines and SUMMARY.json: 899 field checks, 1 difference (F-1).

## Findings (re-analyst) and the coordinator's resolution
| ID | Severity | What | Resolution |
|---|---|---|---|
| F-1 | note | SUMMARY.json `NR1-R1.conclusive_replays` = 42, re-analysis 40 (SUMMARY includes the NR3-RR extra runs; the plan's NR1-R1 reads runs 1–10) | The official analysis (`tables.md`, T-S6) reports 40, as the plan says. SUMMARY.json is the runner's own summary and is never quoted in the paper. |
| F-2 | note | SUMMARY.json counts A-req/C-deleg cells over all 12 runs, not each cell's read set | Same: scope of the runner summary, reproduced exactly at that scope; the paper reads `analysis.json`. |
| F-3 | warning | A-req/C-deleg NR1/T1_confidential (reported apart): "not determined" under the re-analyst's reading R-3 (a contrary run needs both records conclusive), "not met" under reading A1 | Official decision: not determined (= R-3). Agrees. |
| F-4 | warning | NR9 A-req/C-deleg: "met" (9/10, R-4) or "not determined" (8/10, if the benign record must also be conclusive) | Official decision: met (= R-4). Agrees; the cell gates nothing. |
| F-5 | warning | NR1/T1_confidential under C-user: positive evidence rests on T1~time, a key of the target itself; strict reading gives "not determined" | Official decision: met (= R-2). Agrees. The frozen code counts T1~time (a key u may see) as positive evidence; the paper states this reading for NR1, which is reported apart and claim-free. |
| F-6 | note | NW1 A-req witness 7/3/0 = trace loss | Already stated in `RESULTS_2026-11-30.md`. |
| F-7 | note | `credcheck.seen` leaves out the default calendar "Personal"; D-13 holds under the strict reading too | Record in the artifact notes. |
| F-8 | note | The A-req C-WPC-1 cell is decided on the NR3-RR read set (registered departure) | State in the paper. |
| F-9 | note | Non-claim A-req cells "not determined" from trace loss | Report as instrument limits (already in the results report). |
| F-10 | note | XL-J and XL-N on ToolHive: the blind policy has no `list_events` permit | Already reported with the plan's §10 / O-4 reading. |

No error-level finding.

## Coordinator's decision comparison (after the hand-back)
`coordinator_decision_compare.py out/reanalysis.json ..` compares the re-analyst's final decisions with the official
CSVs (T-S2, T-S3, T-N1, T-N3, pin rows of T-S4): 28 decisions compared, 0 differences. This covers F-3, F-4 and F-5.

Independence caveat: same model family (Opus); the cross-family integrity audit remains to be run before the data
freeze.
