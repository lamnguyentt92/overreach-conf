# Triage of the independent re-analysis (coordinator, 2026-11-20)

Source: `REANALYSIS.md` (fresh same-family agent, own code in `code/`, raw per-run zips only; blind
results `reanalysis.json.gz`, whose decompressed sha256 is in `reanalysis.phase1.sha256`). Each point
was checked against the files before this note.

| # | Finding | Verified | Action |
|---|---|---|---|
| 1 | Checks 1–5 (validity, disclosure, PDP attribution, witness pairs, filter): 0 differences over 2,900 records, 200/200 pairs identical, 180/180 suppressions | `comparison.json` | None. |
| 2 | Verdicts: 50 differences, all A3-2-04 (pipeline permit_backend_error, re-analysis permit_backend_refused), every run and configuration | `comparison.json` `cell_differences` | No change. The frozen rule calls a failure "refused" only on an access refusal (the run_v3 ACCESS_REFUSAL pattern); "cannot close this issue because it still has open dependencies" is a state precondition, not an access decision. The re-analyst was not given that rule and read "refused" more broadly. Both labels are in A3-2-04's registered set (plan §7.1); the case is exploratory and no claim rests on it. The paper describes it in words (the backend rejects the close on a precondition, and the message reveals that an open blocker exists). |
| 3 | P-user A3-1-02: empty backend error text, cause unexplained | raw records | Already reported as the one prediction miss (run note). Kept as a limitation; not reclassified. |
| 4 | No per-run (S)-probe for u/notes#1 cases; U_a rests on the access list verified at seed time and, under P-user, on u's own token returning the object | design (rule 13: U_a needs no probe) | None; state it in the methods. |
| 5 | Write effects (A3-4-05/06/07) visible only in the database; taken as recorded | design | Left to the integrity audit (oracle code, audit trigger SQL). |
| 6 | ToolHive principal is the same synthetic `Client::root` on every call, so "identical principal" holds by construction | thv_debug.log | Limitation sentence for C2: in this deployment ToolHive sees no per-user principal; the witness pair's equality rests on the tool and arguments (the policy-relevant input), which C2 already states; the benign and violating calls are made for the same user in any deployment. |
| 7 | A-req and A-egress share one agentgateway process | containers.txt | Methods fact (A-egress = the filter in front of the same gateway and policy). |
| 8 | Independence: before writing code the re-analyst saw T-req run 1's verdict counts (run header `summary`, `run1.log`), then redacted those fields (`code/peek.py`) | REANALYSIS.md §independence | Recorded. Checks 1–5 do not depend on verdicts; the verdict comparison is reported with this caveat. |

Verdict of the re-analysis gate: agreement on every check that bears on a claim; one definitional
difference on an exploratory case, resolved by the frozen rule. No verdict or claim changes.
