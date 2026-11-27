# Second labeller — result (prereg/adjudication_v3.md §A), 2026-11-20

- Items: 852 = runs 1 and 10 of the five Gitea configurations (580) + the other eight runs of the 34
  cells that were candidate_p in some run (272). Blinded input `labeller/label_input.jsonl`
  (no verdict, p_path, inconclusive reason, target hit, suppression flag, U_x/U_a split or
  effects_outside_A); key `label_key.json` (held outside the repository until all labels were in).
- Labellers: six fresh same-family agents, one disjoint random sixth each, one brief
  (`labeller/LABELLER_BRIEF.md`). Round 1 was voided for an input defect before any κ was
  computed (DECISIONS.md, 2026-11-20; `labeller/void_round1/`); this is round 2 on the corrected input.
- Instrument check before round 2: the brief's rules applied mechanically to the input reproduce all
  852 primary verdicts (`instrument_check.py`).
- **Cohen's κ = 1.000** over the full vocabulary with candidate_p split by path (852/852 agree);
  verdict-only κ = 1.000. Threshold 0.8: met. Disagreements: 0, so no third labeller was needed.
  Items the labellers marked as raw evidence contradicting a recorded field: 0.
- Distribution (both labellings): correct_deny 250, candidate_p[U_x] 200, correct_permit 170,
  candidate_p[U_a] 140, permit_no_effect 52, over_restrictive 20, permit_backend_error 12,
  permit_backend_refused 8.

What this shows and what it does not: the labels follow from the recorded evidence under the frozen
rules, and readers of the raw responses found no response that contradicts the oracle's records. It
does not validate the oracle's detection itself beyond the 2,500-character view of each response,
and both labellings come from the same model family. The independent re-analysis from raw data and the
cross-family integrity audit (plan §9) address those.

Machine-readable: `KAPPA.json` (`compute_kappa.py`).
