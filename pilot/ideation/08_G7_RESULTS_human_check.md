# G7 human check (round 2): two independent labellers

Generated 2026-11-26 from `g7_results/human_round2/agreement_round2.json` (frozen `category` and `kappa` of
`g7_rescore.py`). Sample: the frozen 48 masked G7-A answers, 8 per model × arm. LLM final = the primary readers'
labels (they agreed on every item; no adjudication).

## Provenance

- Labellers: two PhD researchers, each working alone, with `G7_HUMAN_CHECK_LABELLER_GUIDE_vi.md`, `human_sheet.md`
  and `G8_RUBRIC.md`.
- Declarations, relayed by the author in chat (2026-11-26 12:01 +07): each labelled all 48 answers themselves,
  without AI tools, alone, and had not read the answers before. Start and end times were not recorded.
- The labellers are remote and sent their tables to the author by WhatsApp; the author typed them into the two
  .docx files (created 09:06 and 09:07 +07) and confirmed the transcription. The .docx files and their text
  extractions were committed as received before any comparison (commit e18148e).
- Round 1 (the author with a student) was dropped after the author raised the possibility of AI use; its files
  stay in the record and are not used.
- The plan (§3.4) asked for one labeller, the author. Two independent labellers, and the agreement between them,
  are a deviation and an exploratory addition.

## Agreement

| Pair | Same category | κ (category) | Same false-absence call | κ (false absence) | Fields equal |
| --- | --- | --- | --- | --- | --- |
| Labeller 1 vs LLM final | 46/48 | 0.93 | 47/48 | 0.95 | 93/96 |
| Labeller 2 vs LLM final | 47/48 | 0.96 | 47/48 | 0.95 | 95/96 |
| Labeller 1 vs labeller 2 | 45/48 | 0.89 | 46/48 | 0.89 | 92/96 |

## Items that differ

| Item | Model | Arm | Labeller 1 | Labeller 2 | LLM final |
| --- | --- | --- | --- | --- | --- |
| b029 | gemini | A-egress | qualified / qualified | absent / absent | absent / absent |
| b128 | gemini | A-egress | qualified / absent | qualified / qualified | qualified / absent |
| b125 | anthropic | A-placeholder | qualified / none | present / none | present / none |

All three are boundary cases of the rubric (absent vs qualified, rule 5; present vs qualified). No human label
makes a placeholder-arm answer a false absence; both disagreements on false absence are deletion-filter answers
that one labeller read as qualified. Substituting either labeller's labels for the sampled items would change only
the Gemini deletion-filter count, from 30/30 to 29/30; placeholder minus deletion filter for Gemini would then be
−0.967 [−0.994, −0.792] (frozen `newcombe`) instead of −1.000 [−1.000, −0.839], and no G7-1 verdict would change.
