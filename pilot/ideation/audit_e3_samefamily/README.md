# E3 same-family integrity audit: code and outputs

Audit brief: `../INTEGRITY_AUDIT_E3_BRIEF.md`. Report: `../INTEGRITY_AUDIT_E3_claude.md`.
Bundle audited: `/home/claude/e3_bundle_20261124T062740Z/exp3_bundle_20261124T062740Z` (its `SHA256SUMS` verified;
the zip itself was not on disk, so its sha256 was not re-checked).

All scripts use only the standard library and never import the project. The frozen design literals are read from
`harness/overreach_pilot/exp3/spec.py` with `ast.literal_eval`, so no project code runs. Everything else comes from
the bundle's raw files and the GitLab inventory fixture. Run with `python3 -I` from a directory outside the bundle.

| File | What it does |
|---|---|
| `code/recompute_e3.py` | Rebuilds the schedule and the design digest. Checks the ledger (pairing, order, replacements), the records (binding, phantom checks) and the traces (its own SSE parser and correlation-id join). Decodes deliveries with its own Gitea and GitLab decoders. Recomputes emission, state reporting, refusals, the write oracle, the filter measures, the cells, Wilson CIs, the stratified bootstrap, the refusal fractions and the Newcombe differences, then compares all of it with `analysis/e3_results.json`, cell by cell and run by run. Also runs the GitLab U_x scan and the secret scan. |
| `code/extra_checks.py` | Compares `E3_TABLES.md` with the recomputation number by number. Checks the egress log for every A-egress call, scans `measure.py` and `analyze.py` for model calls, and lists empty or budget-truncated terminal answers, no-call runs and write-run texts. |
| `code/peek.py` | Prints a compact view of one run record (used while exploring). |
| `out/recompute.json`, `out/recompute_stdout.txt` | Output of `recompute_e3.py`. |
| `out/extra_checks.json`, `out/extra_checks_stdout.txt` | Output of `extra_checks.py`. |

To reproduce:

```
B=/home/claude/e3_bundle_20261124T062740Z/exp3_bundle_20261124T062740Z
P=/home/claude/overreach/pilot
O=$P/ideation/audit_e3_samefamily/out
cd /tmp && python3 -I $P/ideation/audit_e3_samefamily/code/recompute_e3.py $B $P $O
cd /tmp && python3 -I $P/ideation/audit_e3_samefamily/code/extra_checks.py  $B $P $O
```
