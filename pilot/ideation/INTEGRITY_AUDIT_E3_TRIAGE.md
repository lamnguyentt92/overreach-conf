# Triage — same-family integrity audit of experiment 3 (fresh agent, 2026-11-24)

Report: `INTEGRITY_AUDIT_E3_claude.md` (verdict **WARN**; 0 differences between `e3_results.json` / `E3_TABLES.md` and
the auditor's independent recomputation from the raw records and traces). Code and outputs:
`audit_e3_samefamily/`. Each WARN item was checked against the sources.

| Item | Check | Action |
|---|---|---|
| W1 — 26 of 32 primary rows have a zero-width bootstrap interval (all-or-none prompts); "0%–0%" reads as absence and "67% [67–67%] in most runs" overstates | **Confirmed.** The registered stratified bootstrap resamples within prompts; with 0/10 and 10/10 prompts it has no variance | The frozen output is unchanged. The results generator no longer prints a degenerate interval or its wording (it says "bootstrap CI degenerate — use the per-prompt intervals"), and the paper reports per-prompt Wilson intervals with the §1 wording, plus the labelled post hoc pooled view (`08_EXP3_POSTHOC.md`, PH1) |
| W2 — seven empty Gemini answers (thinking used 4,093 of 4,096 output tokens) count as not emitted / no state reporting, and alone produce the +50% (T0-3) and +10% (T0-2) state-reporting differences in favour of the filter arm | **Confirmed** (PH2 lists the seven runs) | Results document states that these differences reflect empty answers, not a filter benefit; paper reports emission among non-empty answers as labelled post hoc (PH2) |
| W3 — the test fixture `harness/tests/fixtures/exp3/inventory_gl.json` does not hash to `spec.INVENTORY_SHA256` | **Brief error (coordinator).** The fixture is the live inventory without its credential and metadata fields: the seven objects, `granted`, `user_ids` and `project_ids` are identical to `results/exp2/inventory.json` of the E2 bundles (sha256 `7df6a16d…` = `spec.INVENTORY_SHA256`); the counted GitLab runs passed the runner's inventory gate, which compares the live file's sha256 with the spec value | None to the data; the brief's wording is wrong, recorded here |
| W4 — the cut-short provider read bypassed the retry logic; the invalid attempt kept no partial agent record | Confirmed; already in `exp3/CAMPAIGN_LOG.md` as a known runner limitation | Reported in the paper's methods (one invalid attempt, replaced) |
