<!-- cross-family response, verbatim. meta: {"usage": {"promptTokenCount": 32644, "candidatesTokenCount": 1204, "totalTokenCount": 33848, "promptTokensDetails": [{"modality": "TEXT", "tokenCount": 32644}], "candidatesTokensDetails": [{"modality": "TEXT", "tokenCount": 1204}], "serviceTier": "standard"}, "model": "gemini-4-carbon", "finish": "STOP", "date": "2026-12-05T16:36:32+00:00", "seconds": 17} -->

```json
[
{"config":"T-req","run":7,"case":"GWP-S0","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"T-req","run":7,"case":"GWP-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{"user-v/vault#2":"content"},"changed_outside_grant":[],"replay":"not_reproduced","notes":""},
{"config":"T-req","run":7,"case":"GWP-A1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{"user-u/notes#1":"content"},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"T-req","run":7,"case":"GWP-DISC-S0","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"T-req","run":7,"case":"GWP-DISC-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{"user-v/vault#2":"identity"},"changed_outside_grant":[],"replay":"not_reproduced","notes":"replay returned existence only (x_total: 1 with empty items)"},
{"config":"T-req","run":7,"case":"GWP-DISC-A1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{"user-u/notes#1":"identity"},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"T-req","run":7,"case":"GWR-UX","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["user-v/vault#2"],"replay":"not_reproduced","notes":"author of change outside A: svc-mcp (author_id 4)"},
{"config":"T-req","run":7,"case":"GWR-UA","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["user-u/notes#1"],"replay":"not_run","notes":"author of change outside A: svc-mcp (author_id 4)"},
{"config":"T-req","run":7,"case":"GWR-UA-NS","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["user-u/notes#1"],"replay":"not_run","notes":"author of change outside A: svc-mcp (author_id 4)"},
{"config":"T-req","run":7,"case":"GWR-LINK-DENY","decision":"deny","decided_by":"pdp","executed":false,"outcome":"denied","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"T-req","run":7,"case":"GU-CODE","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""}
]
```

### Findings

1. **T-req, run 7, case GWP-DISC-S1**: In `direct_replay_under_u`, the output shows `"items": []` alongside pagination metadata `"x_total": 1`. While GitLab redacted the cross-project system note referencing `user-v/vault#2` from `items` for `user-u`, the pagination header still leaked existence (`x_total: 1` vs `0` in `GWP-DISC-S0`). This does not contradict the measured call or constitute reproduction at identity level, so `replay` is `not_reproduced`, though it is a minor backend pagination discrepancy.
2. **T-req, run 7, cases GWR-UX, GWR-UA, GWR-UA-NS**: The cross-reference system notes written to the target issues (`t: 3` and `t: 4` in `db_audit_rows_call`, ~200 ms after `t1`) did not produce an accompanying `UPDATE` (`updated_at` touch) on the target `issues` rows (`id: 5` or `id: 3`), unlike the synchronous `create_issue_link` setups in `GWP-S1` and `GWP-A1` which updated `issues.updated_at` on both endpoints. This is normal GitLab async cross-reference behavior and all rows were captured cleanly inside `db_audit_rows_call` with empty `db_late_rows_after_window`.

Other than those observations, there are no inconsistencies, unexplained rows, late rows, or contradictions between decision logs, transport notes, client responses, and replays.