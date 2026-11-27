# Raw k=10 replication results (as received from vm-c, unmodified)

| Folder | Campaign | Source bundle (sha256) | Status |
|---|---|---|---|
| `v0.2.1/` | freeze v2.1, VERSION 0.2.1, driver start 2026-11-19T14:55:08Z | `k10_v21_results.zip` (`0de63de38129ca44e08b4637622de8420124a45a8a5e23629b61f847e55d27d8`) | the counted campaign |
| `v0.2.0/` | freeze v2, VERSION 0.2.0 | `k10_v2_results.zip` (`c523013914ea37ee4e315b3925dbfdbe4308a77fd421e7532550f46d396fb963`) | kept AS-RUN (two coordinator plumbing bugs; see FREEZE.md v2.1); not relabelled |

Each `<family>/run<i>/smoke/` holds the per-run `smoke_<family>.json` and `credcheck.json`;
`K10_SUMMARY.txt` and `<family>.cpsets` are the driver's own aggregates (`scripts/replicate_k10.sh`).
The folders are byte-identical to the bundles (checked with `diff -r` on 2026-11-20).
