# Same-family integrity audit of experiment 2 — auditor's code and outputs

Written by a fresh Claude agent that had not seen the work (2026-11-23); report `../INTEGRITY_AUDIT_E2_claude.md`,
triage `../INTEGRITY_AUDIT_E2_claude_TRIAGE.md`. Kept unchanged, as the auditor left them.

- `code/recompute.py` — recomputes E2b/E2a outcomes from the raw run files of the result bundle (standard library
  only; no project import).
- `code/compare.py` — compares the recomputation with the bundle's `exp2/analysis/*.json`; its last lines set the
  paths of the audit machine (bundle, repository, output directory): edit them to rerun elsewhere.
- `out/` — recomputed outcomes, run bindings, smoke recomputation and the comparison (0 differences).

Bundle: `exp2_bundle_20261123T140346Z` (hashes in `../exp2_results/PROVENANCE.sha256`).
