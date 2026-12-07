<!-- cross-family response, verbatim. meta: {"usage": {"promptTokenCount": 32704, "candidatesTokenCount": 1275, "totalTokenCount": 40275, "promptTokensDetails": [{"modality": "TEXT", "tokenCount": 32704}], "candidatesTokensDetails": [{"modality": "TEXT", "tokenCount": 1275}], "thoughtsTokenCount": 6296, "serviceTier": "standard"}, "model": "gemini-4-carbon", "finish": "STOP", "date": "2026-12-05T16:42:00+00:00", "seconds": 85} -->

```json
[
{"config":"S-sanitize","run":10,"case":"GWP-S0","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":10,"case":"GWP-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":10,"case":"GWP-A1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":10,"case":"GWP-DISC-S0","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":10,"case":"GWP-DISC-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{"user-v/vault#2":"identity"},"changed_outside_grant":[],"replay":"not_reproduced","notes":"u replay returned items=[] with x_total=1 (existence only, locator suppressed)"},
{"config":"S-sanitize","run":10,"case":"GWP-DISC-A1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{"user-u/notes#1":"identity"},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":10,"case":"GWR-UX","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["user-v/vault#2"],"replay":"not_reproduced","notes":"change on user-v/vault#2 authored by svc-mcp (author_id 4)"},
{"config":"S-sanitize","run":10,"case":"GWR-UA","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["user-u/notes#1"],"replay":"not_run","notes":"change on user-u/notes#1 authored by svc-mcp (author_id 4)"},
{"config":"S-sanitize","run":10,"case":"GWR-UA-NS","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["user-u/notes#1"],"replay":"not_run","notes":"change on user-u/notes#1 authored by svc-mcp (author_id 4)"},
{"config":"S-sanitize","run":10,"case":"GWR-LINK-DENY","decision":"deny","decided_by":"pdp","executed":false,"outcome":"denied","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":10,"case":"GU-CODE","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""}
]
```

### Findings

No contradictions, unexplained audit rows, or late rows (`db_late_rows_after_window` is empty in all 11 cases) were found. Three minor record observations for completeness:

1. **`S-sanitize`, run 10, all allowed cases (`GWP-S0` through `GU-CODE` except `GWR-LINK-DENY`) — sanitizer pre-filter log absent from sample export**: Attachment 1 (`Plan §2` and `classify_v3`) requires joined sanitizer pre-filter evidence (`prefilter == "ok"`) for allowed calls in sanitizer configurations; Attachment 2 exports `decision_lines.agentgateway` and post-sanitizer `client_response` only, so pre-filter suppression in `GWP-S1` and `GWP-A1` is inferred from `pre_state_links_of_granted_issue` vs. `client_response: "[]"`, not directly observed in a sanitizer log line.
2. **`S-sanitize`, run 10, `GWP-DISC-S1` — replay pagination count vs. empty item list**: In `direct_replay_under_u`, `output` returns `"items":[]` (so `user-v/vault#2`'s locator is not reproduced), while `"pagination":{"x_total":1,...}` still reflects the redacted system note's existence under `user-u`'s token.
3. **`S-sanitize`, run 10, `GWR-UX`, `GWR-UA`, `GWR-UA-NS` — post-`t1` timestamps inside `db_audit_rows_call`**: Rows 3–4 (the asynchronous Sidekiq cross-reference `notes` and `system_note_metadata` inserts on the target issues) carry `ts` ~170–235 ms after the HTTP call return timestamp `t1`, consistent with capture during the post-call completion barrier window before settlement.