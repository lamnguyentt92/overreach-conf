# E2 to E8 raw-record bundles: checks for the Zenodo deposit of version 0.10.0

Paths are relative to `pilot/`.

`deposit/e2e8_bundle.sh` collected the bundles on vm-c on 2026-12-05 at 14:39 UTC (commit `7bc9ee2`; output folder
`zenodo_e2e8_20261205T143900Z`). It copies each bundle byte for byte under its deposit name. For every bundle it
checked three things:

- the SHA-256 equals the value the repository recorded when the results were committed (see the table);
- the bundle's own `SHA256SUMS` verifies;
- the secret scan is clean: 21 testbed secret values and 8 credential patterns (`scripts/secret_scan.py`, with
  nested archives unpacked), and the LLM API key values.

`E2E8_PROVENANCE.txt` is that script's output, unchanged; `E2E8_EXTRA.sha256` lists the eight files for
`release_v0100.sh`.

| Paper | Deposit file | Original bundle | How its SHA-256 was recorded before deposit |
|---|---|---|---|
| E2 | `overreach-data-e2-exp2-k10-0.10.0.zip` | `exp2_bundle_20261123T140346Z.zip` | `ideation/exp2_results/PROVENANCE.sha256` |
| E3 | `overreach-data-e3-agents-0.10.0.zip` | `exp3_bundle_20261124T062740Z.zip` | `ideation/exp3_results/PROVENANCE.sha256` |
| E4 | `overreach-data-e4-g3-0.10.0.zip` | `g3_bundle_20261125T082310Z.zip` | `ideation/g3g4_results/PROVENANCE.sha256` |
| E5 | `overreach-data-e5-g4-0.10.0.zip` | `g4_bundle_20261125T082315Z.zip` | `ideation/g3g4_results/PROVENANCE.sha256` |
| E6 | `overreach-data-e6-g7-0.10.0.zip` | `g7_bundle_20261125T165125Z.zip` | the SHA-256 of the bundle's own `SHA256SUMS`, `bundle_sha256sums` in `ideation/g7_results/runs.json`. Of the five `g7_bundle_*` zips on vm-c, this is the only one that matches. |
| E7 | `overreach-data-e7-g10-0.10.0.zip` | `g10_bundle_20261126T145650Z.zip` | the first 16 hex digits, in `ideation/08_G10_RESULTS.md` |
| E8 | `overreach-data-e8-g11-0.10.0.zip` | `g11_bundle_20261126T135003Z.zip` | none |
| E8 (type-corrected re-run) | `overreach-data-e8-g11-typefix-0.10.0.zip` | `g11_typefix_bundle_20261126T151526Z.zip` | none |

## E8: no hash was recorded, so the bundles were checked against the committed results

Each of the two E8 bundles is the only bundle of its kind on vm-c. Each was returned before the commit of its
results: `4e672d1` (14:09 UTC) and `6b52de5` (15:18 UTC) on 2026-11-26. To check them directly, both deposited files
were unpacked and the frozen summary code was run on them (2026-12-05):

```bash
PYTHONPATH=harness python3 -m overreach_pilot.g11.summary --authored ideation/g11_results/authored \
  --pdp <unpacked>/g11_bundle_20261126T135003Z --out /tmp/main
PYTHONPATH=harness python3 -m overreach_pilot.g11.summary --authored ideation/g11_results/authored_toolhive_typefix \
  --pdp <unpacked>/g11_typefix_bundle_20261126T151526Z --out /tmp/tfx --formats toolhive \
  --run-variant "type-corrected (deviation 3)"
```

The outputs are byte-identical to the committed results:

- `/tmp/main/g11.json` equals `ideation/g11_results/g11.json`, and `/tmp/main/08_G11_RESULTS.md` equals
  `ideation/08_G11_RESULTS.md`;
- `/tmp/tfx/g11.json` and `/tmp/tfx/08_G11_RESULTS.md` equal the files in `ideation/g11_results/typefix_summary/`.
