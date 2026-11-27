# Experiment 3 — campaign log (operational observations; not results)

Kept by the coordinator while the counted campaign runs. It records events and deviations, never outcome analysis.
Auditors and the result-to-claim gate do not read it; the paper's methods section and the artifact cite it.

| UTC | Event |
|---|---|
| 2026-11-24 01:24 | Counted campaign started from tag `overreach-pilot-v0.7.0` (`d5b7ccd`) in the vm-c worktree; `check: OK` (prefreeze=0, inputs digest `ad272fc2…`); Gitea qualification PASS with `frozen: true`. Pre-freeze qualification results moved aside to `results/exp3_prefreeze_<UTC>` (not deleted). |
| 2026-11-24 02:26 | **Invalid attempt** `gitea:T0-3:A-req-cur:gemini:3` (attempt 1): `exception: IncompleteRead(0 bytes read)`. The provider connection closed while the response body was being read. `agent.post_json` retries HTTP 429/5xx and `URLError`/`TimeoutError`/`OSError`, but `http.client.IncompleteRead` (an `HTTPException`) is outside those classes, so the exception left the agent loop and the attempt was recorded invalid with its reason, as §11.8 requires; one replacement is scheduled. **Known runner limitation, not fixed during the campaign** (the code is frozen): a truncated provider read is not retried. Reported as such. |
| 2026-11-24 02:47 | Early check at 109/160 Gitea assignments (status and ledger sent by the author): 108 valid, 1 invalid, 0 halted, 0 stopped, 0 interrupted; every valid run ended with `answer`. |
| 2026-11-24 | Observed durations: Anthropic runs about 10–15 s; Gemini runs 20 s to about 7 min (retries inside the provider adapter are recorded per turn). |
| 2026-11-24 03:43 | Gitea phase complete: 160 assignments, 161 attempts (the one invalid original replaced, valid). GitLab qualification PASS (`frozen: true`). |
| 2026-11-24 06:27 | GitLab phase complete (120 assignments, all valid, interlock never stopped); analysis and bundle written; bundle LLM-key scan and secret scan clean. Campaign total ≈ 5 h. |
| 2026-11-24 07:40 | Bundle received (`exp3_bundle_20261124T062740Z.zip`, sha256 `8a24478b…`); `SHA256SUMS` verified; secret scan clean; the frozen analysis re-run locally from the raw records reproduces `e3_results.json` byte-for-byte as JSON. One code, input and design digest; one reported model version per provider. Token use: Anthropic 1.08 M input / 95 k output; Gemini 1.27 M prompt (321 k cached) / 66 k response + 116 k thinking (≈ 3.1 USD and 3.8–7.5 USD). |
