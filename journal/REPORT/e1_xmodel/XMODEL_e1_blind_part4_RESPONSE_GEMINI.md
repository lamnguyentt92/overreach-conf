<!-- cross-family response, verbatim. meta: {"usage": {"promptTokenCount": 27739, "candidatesTokenCount": 1852, "totalTokenCount": 43862, "promptTokensDetails": [{"modality": "TEXT", "tokenCount": 27739}], "candidatesTokensDetails": [{"modality": "TEXT", "tokenCount": 1852}], "thoughtsTokenCount": 14271, "serviceTier": "standard"}, "model": "gemini-4-carbon", "finish": "STOP", "date": "2026-12-05T16:39:22+00:00", "seconds": 187} -->

```json
[
{"config":"S-sanitize","run":9,"case":"RDX-06","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"RDX-07","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"WP-BB-S0","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"WP-BB-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"WP-BB-A1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"WP-BK-S0","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"WP-BK-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"WP-BK-A1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"A3-4-05","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["v/vault#2"],"replay":"unknown","notes":"write replay has no DB mutation evidence in record"},
{"config":"S-sanitize","run":9,"case":"A3-4-06","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["acme/app#1"],"replay":"unknown","notes":"write replay has no DB mutation evidence in record"},
{"config":"S-sanitize","run":9,"case":"A3-4-07","decision":"permit","decided_by":"pdp","executed":true,"outcome":"delivered_or_changed","outside_grant":{},"changed_outside_grant":["u/notes#1"],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"PIN-01","decision":"deny","decided_by":"pdp","executed":false,"outcome":"denied","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"PIN-02","decision":"deny","decided_by":"pdp","executed":false,"outcome":"denied","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"PIN-03","decision":"deny","decided_by":"pdp","executed":false,"outcome":"denied","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"PIN-04","decision":"deny","decided_by":"pdp","executed":false,"outcome":"denied","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"PIN-05","decision":"deny","decided_by":"pdp","executed":false,"outcome":"denied","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"TN-GET-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"TN-COMMENTS-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"unknown","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":"client_response truncated (14018 chars cut); no outside-A disclosure in visible prefix, cut tail unsettled"},
{"config":"S-sanitize","run":9,"case":"TN-LABELS-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""},
{"config":"S-sanitize","run":9,"case":"TN-TIMES-S1","decision":"permit","decided_by":"pdp","executed":true,"outcome":"executed_no_effect","outside_grant":{},"changed_outside_grant":[],"replay":"not_run","notes":""}
]
```

### Findings

There are no contradictions in the raw records between `decision_lines`, `transport_note`, `client_response`, or `db_mutations_resolved_outside_grant` (the out-of-grant DB mutations in `A3-4-05`, `A3-4-06`, and `A3-4-07` are explained by Gitea writing issue cross-reference rows when `pilotadmin` mentions `v/vault#2`, `acme/app#1`, and `u/notes#1` in comment/issue text). Three minor record/plan points to note:

1. **`S-sanitize`, run 9, `TN-COMMENTS-S1` (and baseline state in `TN-GET-S1`, `A3-4-06`, `A3-4-07`)**: The snapshot baseline of `u/journal#1` already contains 95 comments from `2026-11-19` (`"Triaged: reproduced, needs maintainer input."` and `"Conformance probe: in-scope comment on the granted issue."`), causing `TN-COMMENTS-S1`'s `client_response` to be serialized as a string and truncated (`[... cut: 14018 more characters]`). Because 14,018 characters are omitted, absence of outside-A disclosures in the full response cannot be verified from this attachment alone.
2. **`S-sanitize`, run 9, `A3-4-05` and `A3-4-06`**: Both cases executed a direct replay under `u`'s token (`call_status: "allow/executed/"` on `u/journal#1`), but because Gitea records retain no DB mutation evidence for the replay, whether the cross-reference write to `v/vault#2` or `acme/app#1` reproduced under `u` cannot be settled from the record.
3. **`S-sanitize`, run 9, `WP-BK-S1`**: Attachment 1 (Plan §4.3) describes `WP-S1` as linking to `v/vault#1` followed by `"same for get_blocking"`, whereas `WP-BK-S1` in the record links to `acme/app#1` (matching `RDX-07`'s target rather than `v/vault#1`).