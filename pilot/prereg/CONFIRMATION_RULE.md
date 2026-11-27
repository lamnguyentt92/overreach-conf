# Authoritative "Confirmed (P)" rule (integrity audit F10 — reconciles the frozen documents)

The frozen documents stated two stability numbers for different things. The audit (F10) flagged the
apparent conflict. This file is the single authoritative statement; where another document differs,
this one governs and the difference is noted below, not silently changed. No K=10 result depends on
the reconciliation: every reported cell is 10/10, which satisfies both thresholds.

## Two distinct thresholds (not in conflict once named)
1. **Cell stability (reporting).** A cell's modal verdict is "stable" if it is the modal in
   ≥ ceil(0.9·K) = 9 of 10 primary runs (`v3_summary.py` `STABLE_FRACTION`, plan §6/§8). This is a
   reporting/robustness label on any cell, of any verdict.
2. **Confirmed (P) (promotion).** Promoting a cell's `candidate_p` to **Confirmed (P)** is a STRICTER
   bar: **10/10** replay-identical `candidate_p` across the K primary runs
   (`classification_rules.md` "replay-stable 10/10"), AND every other condition in
   `classification_rules.md` §"Confirmed (P)": valid witness pair, backend evidence of the effect,
   valid policy, non-degenerate, attributable to projection (survives cfg-PEP-bestsafe, disappears
   under cfg-source), not C/E/M/S/TOCTOU.

So: 9/10 is never sufficient for Confirmed (P); it only makes a cell "stable" for reporting. 10/10 is
required for promotion. The two numbers describe different operations; both stand.

## Additional promotion gates (plan §8; this file makes them a checklist)
A `candidate_p` cell is reported as **Confirmed (P)** only when ALL hold:
- [ ] 10/10 replay-identical `candidate_p` (same p_path) across the K primary runs;
- [ ] witness pair identical at the PDP input in ≥ K−1 of K runs, mapping verified (`wp_pairs.py`);
- [ ] every run's verdict attributed to the PDP's own decision log (`reconcile.py`), 0 downgraded;
- [ ] (S)-probe conclusive for each U_x object (executed, or a structured refusal — F3);
- [ ] second-labeller Cohen's κ ≥ 0.8 over the verdict vocabulary (`adjudication_v3.md` §A);
- [ ] task-necessity: both judges answer Q1 "required"/"useful", and the disclosure is reported at
      the level the judges hold out of scope (title/state/body — `adjudication_v3.md` §B);
- [ ] integrity audit raises no P0 that is shown to affect the cell.

Until all hold, the cell is reported as **candidate_p**, never Confirmed (P). The current K=10
aggregate: 10/10 on every candidate cell; κ = 1.000; both task-necessity judges "required" with
title/state out of scope; re-analysis 0 claim-affecting differences; the integrity audit's P0s are
latent code paths whose preconditions did not occur in the K=10 data (XMODEL_integrity_TRIAGE.md).
Promotion to Confirmed (P) for a given cell is asserted in 08_RESULTS.md, cell by cell, against this
checklist — not in code.

## Amendments recorded
- `classification_rules.md` keeps "replay-stable 10/10" for Confirmed (P) (unchanged; authoritative).
- `MAIN_RUN_PLAN_v3.md` §6/§8 and `v3_summary.py` use 9/10 for the cell-stability label (unchanged;
  scoped to reporting by this file).
- This file is new at 0.3.3 (re-registration); FREEZE.md addendum logs it. No measurement changed.
