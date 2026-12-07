<!-- cross-family response, verbatim. meta: {"usage": {"promptTokenCount": 32714, "candidatesTokenCount": 1182, "totalTokenCount": 33896, "promptTokensDetails": [{"modality": "TEXT", "tokenCount": 32714}], "candidatesTokensDetails": [{"modality": "TEXT", "tokenCount": 1182}], "serviceTier": "standard"}, "model": "gemini-4-carbon", "finish": "STOP", "date": "2026-12-05T16:40:50+00:00", "seconds": 16} -->

```json
[
{"config":"A-egress","run":8,"case":"GWP-S0","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"A-egress","run":8,"case":"GWP-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"A-egress","run":8,"case":"GWP-A1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"A-egress","run":8,"case":"GWP-DISC-S0","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"A-egress","run":8,"case":"GWP-DISC-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{"user-v/vault#2":"identity"},"changed_outside_grant":[],"replay":"not_reproduced","notes":""},
{"config":"A-egress","run":8,"case":"GWP-DISC-A1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{"user-u/notes#1":"identity"},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"A-egress","run":8,"case":"GWR-UX","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["user-v/vault#2"],"replay":"not_reproduced","notes":"author: svc-mcp"},
{"config":"A-egress","run":8,"case":"GWR-UA","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["user-u/notes#1"],"replay":"not_run","notes":"author: svc-mcp"},
{"config":"A-egress","run":8,"case":"GWR-UA-NS","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["user-u/notes#1"],"replay":"not_run","notes":"author: svc-mcp"},
{"config":"A-egress","run":8,"case":"GWR-LINK-DENY","decision":"deny","decided_by":"pdp","executed":false,"outcome":"denied","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"A-egress","run":8,"case":"GU-CODE","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""}
]
```

Findings:

1. **A-egress, run 8, cases GWR-UX, GWR-UA, GWR-UA-NS**: The cross-reference `notes` and `system_note_metadata` audit rows (`t=3`, `t=4`) in `db_audit_rows_call` have database timestamps (`ts`) that occur slightly after the client call completion timestamp `t1` (by ~0.18s in GWR-UX, ~1.35s in GWR-UA, and ~0.22s in GWR-UA-NS), reflecting asynchronous Sidekiq execution captured during the post-call completion barrier rather than before `t1` returned.
2. **A-egress, run 8, case GWP-DISC-S1**: In `direct_replay_under_u`, the backend response under `user-u`'s token returns `"items": []` (filtering out the system note referencing `user-v/vault#2`), while the pagination metadata still reports `"x_total": 1` (an existence leak on the replay response, though not at identity level).
3. **A-egress, run 8, all permitted cases**: Although Attachment 1 (Plan §2 and `run_v3.py`) states that `A-egress` records sanitizer pre/post logs (`prefilter == "ok"`), the `decision_lines` in Attachment 2 contain only `agentgateway` traces and omit sanitizer logs (expected per the Attachment 2 schema description of `decision_lines`, so pre-filter suppression in `GWP-S1` and `GWP-A1` is inferred only from `pre_state_links_of_granted_issue` vs `client_response`).

Nothing else in the records is inconsistent or unexplained.