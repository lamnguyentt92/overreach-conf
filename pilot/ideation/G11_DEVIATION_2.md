# G11 deviation 2 — Gemini authors: long decode across the 32,768-token response limit

Date: 2026-11-25 (UTC). Status: implemented in `harness/overreach_pilot/g11/author.py`. The new G11 freeze
(`G11_FREEZE.sha256` r4) covers the changed author code, its tests and this file. The r3 freeze is kept as
`G11_FREEZE_r3.sha256`. G7 and G10 freezes are unchanged.

## Approval

- After the second deviation-1 author (DECISIONS, 2026-11-25), Claude described the 32,768-token response ceiling and
  proposed, as option A, Gemini's long decode: continue the same request with the continuation token the API returns,
  and rerun all 30 Gemini authors under it.
- The author approved option A in chat on 2026-11-25 at about 22:53 +07: "OK cách A". He noted that about €48.77 of
  Gemini credit is left (G7 is also using it) and that he can add €20 if needed, and asked for careful consideration of
  the cost.
- No Gemini call runs under this deviation while G7 runs. The first run is one author (`--limit 1`) on vm-c after G7
  has finished.

## What happened under deviation 1

Deviation 1 (`G11_DEVIATION_1.md`) raised `maxOutputTokens` to 131,072 and pinned the thinking level to MEDIUM.
Two authors ran on vm-c (DECISIONS, 2026-11-25):

| Author | Try 1 | Try 2 | Result | Cost |
|---|---|---|---|---|
| B0/gemini/a07 | `CONTINUATION` at 32,768 output tokens | `STOP` at 29,700 tokens, parsed | policy | $0.67 |
| B2/gemini/a01 | `CONTINUATION` at 32,768 | `CONTINUATION` at 32,768 | no policy | $0.70 |

The API accepted `maxOutputTokens` 131,072 but returned at most 32,768 output tokens (thinking plus answer) in one
non-streamed response, and marked the rest as a continuation. Across the six Gemini author tries so far (frozen
configuration a07 ×2, deviation 1 a07 ×2 and a01 ×2), five ended at this ceiling with no complete answer. Deviation 1
therefore did not remove the limit it was meant to remove; the one policy came from run-to-run variation in thinking
length.

## Long decode (provider documentation)

Google documents long decode for the Gemini 4 models. The facts this change relies on:

- A non-streamed REST request returns at most 32,768 output tokens. When the model needs more and budget is left, the
  response ends with `finishReason` `CONTINUATION` and `candidates[].continuationToken`.
- To continue, resend the original request (`contents`, `generationConfig` with `maxOutputTokens`) unchanged, with the
  top-level field `continuationToken` set to the latest token. Partial model text is not appended to `contents`.
- `maxOutputTokens` is the budget for the whole answer across all hops.
- Every hop is billed. Each response reports the usage of its own hop only, so the usage of all hops is added up.
- The documentation's examples use gemini-4-argon. gemini-4-carbon returned `CONTINUATION` in our runs, which suggests
  it supports long decode; the one-author test will confirm whether it accepts the token.
- One version of the page (Polish) also says that a non-streamed request with `maxOutputTokens` above 32,768 and no
  continuation token returns HTTP 400. Our deviation-1 requests with 131,072 were accepted. If hop 1 ever returns 400,
  the author fails with nothing billed (exit 5), and the configuration has to be revisited before any further run.

Sources: Gemini API, "Long decode" (ai.google.dev/gemini-api/docs/generate-content/long-decode) and the Vertex AI
`generateContent` reference (field `continuationToken`), read 2026-11-25.

## The change (Gemini authors only)

`gemini_call` sends hops until the answer is complete:

- **Hop loop.** Hop 1 is the deviation-1 request. While a hop ends with `CONTINUATION` and carries a token, the next hop
  resends the same `contents` and `generationConfig` with `continuationToken` set to that token. The loop ends at the
  first other finish reason (`STOP`, `MAX_TOKENS`, a safety stop or a block), at `CONTINUATION` without a token
  (recorded as `CONTINUATION without continuationToken`), or after 6 hops (recorded as `CONTINUATION after 6 hops`).
  With the 131,072-token budget, at most about 4 full hops are possible, so the hop cap is only a safeguard.
- **Answer.** The non-thought text of all hops is concatenated in order and then parsed exactly as before.
- **Unchanged from deviation 1:** thinking level MEDIUM (pinned), `maxOutputTokens` 131,072, response MIME type and
  schema, HTTP 429/5xx retried twice per hop (10 s, 30 s), no retry on a transport error or timeout, halt on a billing,
  quota or authentication refusal.
- **Per-hop timeout:** 1,200 s, the read timeout the provider recommends for non-streamed calls. It replaces
  deviation 1's 3,600 s per request.
- **Records.** The meta of each try has the number of hops, the finish reason, token presence, request id, attempts and
  usage of every hop (`hop_detail`), the summed `usage`, and the label `G11_DEVIATION_2: …`.
- **Failed authors.** If a hop fails after earlier hops (or an earlier try) of the same author were billed, those
  records are written to `failed_<UTC>.json` in the author's directory. Nothing else is written for the author, and
  running the same command again repeats it in the same order.

## Cost and the spending guard (operational)

- At the introductory list price ($2 per 1M input tokens, $10 per 1M output tokens until 2026-11-30):
  - A two-hop answer (about 35,000–45,000 output tokens) costs about $0.40–0.50.
  - A try that uses the whole budget (131,072 tokens, 4 hops) costs about $1.40. An author has at most 2 tries.
- Repeated input is counted at the full input price, an upper bound when the provider bills it as cached.
- The guard (`--budget`, default 25 USD) now also counts the hops kept in `failed_*.json`. It is checked before each
  author, so one author can take the total past the limit by at most one author's cost.
- Expected total for 30 authors: about $15–25. Raising `--budget` and running the same command again resumes; this is
  not a deviation.
- The price doubles on 2026-12-01, so the Gemini authors should finish by 2026-11-30.

## Unchanged

- **Authors and prompts:** briefs, model, prompt, no system prompt, response schema, the parse rule, the one retry for
  an unparseable answer, and the seeded order within the family.
- **Claude family:** 30 authors, done under the frozen configuration.
- **The rest of G11:** the PDP runner, qualification, summary and the interpretation in §6.
- **G7 and G10:** `llm_json.py`, the operator script and the run guide are not modified, so their freezes are unchanged.

## Data handling

- **Earlier records are kept and reported:**
  - frozen configuration: `ideation/g11_results/authored_frozen_config/B0/gemini/a07/`;
  - deviation 1: `ideation/g11_results/authored_deviation1/` (a07 policy, a01 no policy).
- **Gemini family rerun.** All 30 Gemini slots, a07 and a01 included, run under this deviation into a fresh directory
  (`~/g11_gemini_d2` on vm-c) in the seeded order. These records are the ones the PDP runner and the summary use, so
  the whole Gemini family has one configuration.
- **No inspection of content.** No Gemini policy content has been read. Only status, finish reasons, token counts and
  cost of the earlier answers were inspected.

## Reporting

- Wherever Gemini G11 results are reported, state the following:
  - Gemini authors ran with long decode (continuation across 32,768-token responses), a 131,072-token total output
    budget and the default thinking level (pinned).
  - This followed two earlier configurations: the frozen 32,768-token limit, and deviation 1's single response with a
    higher limit, which the API capped at 32,768 tokens. Their outcomes are reported too.
- Claude authors ran under the frozen configuration.
