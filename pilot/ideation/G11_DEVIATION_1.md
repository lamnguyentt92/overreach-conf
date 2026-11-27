# G11 deviation 1 — Gemini authors: output limit raised, thinking level pinned to the default

Date: 2026-11-25 (UTC). Status: implemented in `harness/overreach_pilot/g11/author.py`. The new G11 freeze
(`G11_FREEZE.sha256` r3) covers the changed author code, its tests and this file. The r2 freeze is kept as
`G11_FREEZE_r2.sha256`.

## Approval

- Option A at the thinking level "medium" was approved by the author in chat on 2026-11-25 at 20:50 +07: "Tôi đề nghị
  phương án A, mức medium."
- The author asked whether the output limit could be removed. Claude proposed a high, finite limit of 131,072 tokens
  instead, so that one runaway call costs at most about $1.3.
- **The author's confirmation of the limit is pending.** No Gemini author call runs under this deviation until it is
  given; it will be recorded here.

## What happened under the frozen configuration

G11_PLAN.md §3 fixes one API call per author with default sampling and no system prompt. The frozen author code sets
`maxOutputTokens` 32,768 for Gemini.

The first Gemini author in the seeded order, B0/gemini/a07, ran on vm-c at 13:20 UTC:

| Try | Thinking tokens | Answer tokens | Stop | Duration | Result |
|---|---|---|---|---|---|
| 1 | 32,765 | 3 | `MAX_TOKENS` | about 7 min | empty answer |
| 2 | 31,679 | 1,089 | `MAX_TOKENS` | about 7 min | truncated JSON |

The prompt was 10,877 tokens. By the plan's rule the author is "no policy".

The thinking used the whole limit both times, so the rest of the family would almost certainly end the same way. The
Gemini family would then be all "no policy" and not interpretable, at about $0.70 per author.

Earlier the same day, five attempts of this slot on the coordinator's machine were cut by that machine's egress proxy
at 300 s. Nothing was recorded for them (`CallFailed`).

## The change (Gemini authors only)

`author_one` calls `gemini_call` for Gemini instead of `llm_json.call`:

- **Thinking level:** `generationConfig.thinkingConfig.thinkingLevel = "MEDIUM"`. This is gemini-4-carbon's default,
  pinned so that a change of default cannot alter it.
- **Output limit:** `maxOutputTokens = 131072`. The response MIME type and `responseSchema` are unchanged.
- **Request timeout:** 3,600 s, raised from 600 s, because a long generation is billed even when the client gives up.
- **Retries:** a transport error or timeout is not retried. HTTP 429 and 5xx are retried twice, after 10 s and 30 s.
  After that a billing, quota or authentication refusal halts as before (exit 6), and any other failure is
  `CallFailed` (exit 5, nothing recorded).
- **Response handling:** identical to `llm_json.call`'s Gemini branch, with the same text, meta and block handling.
  The meta also records the configuration label `G11_DEVIATION_1: …`.

## Unchanged

- **Authors and prompts:** briefs, model, prompt, no system prompt, response schema, the parse rule, the one retry for
  an unparseable answer, and the seeded order within the family.
- **Claude family:** 30 authors, already done with the r1/r2 code; their path is unchanged.
- **The rest of G11:** the PDP runner, qualification, summary and the interpretation in §6.
- **G7:** `llm_json.py` is not modified, so G7's freeze is unchanged.

## Data handling

- **Frozen-configuration record.** The a07 record made under the frozen configuration is kept as
  `ideation/g11_results/authored_frozen_config/B0/gemini/a07/` and reported as the outcome of that configuration.
- **Gemini family rerun.** All 30 Gemini slots, a07 included, run under this deviation into a fresh directory, in the
  seeded order. These are the records the PDP runner and the summary use.
- **No inspection of content.** No Gemini policy content had been read when this change was made. Only the usage,
  stop reason and size of a07's answers were inspected.

## Spending guard (operational, not part of the design)

- `author run --budget USD` (default 25) stops before a new Gemini author once the recorded Gemini author usage
  reaches the limit, at gemini-4-carbon's list price of the day.
- Raising the limit and running the same command again resumes in the same order. Doing so is not a deviation.
- The first run uses `--limit 1`, so the cost of one author can be measured before the other 29.

## Reporting

- Wherever Gemini G11 results are reported, state that Gemini authors ran with a 131,072-token output limit and the
  default thinking level (pinned), after the frozen 32,768-token limit produced no policy for the first author.
- Claude authors ran under the frozen configuration.
