# Census-3 — post hoc re-check of coder 1's single-coded units (protocol, written before the final analysis)

Status: **POST HOC** (not in the frozen plan). Approved by the author (option B, 2026-11-23 15:39 +07).
Written and committed before `run_results.sh final` was run. Disclosure: coder 1's own pre-adjudication E1
(72/200) was visible in `out/agreement_pre_20261123T082816Z.json` when this protocol was written; the candidate
selection below is mechanical to limit outcome-driven choices.

## Why
Adjudicating the 40 validation units (`validation/adjudication.jsonl`) found two error patterns in coder 1's labels,
both biased toward a lower PROJ share or a narrower credential mode:
- **P1 — incomplete tool list.** Coder 1 coded from an automatically extracted tool list that was incomplete (order
  189: 16 of 54 tools extracted, the projection tools only in the README table) or came from a side component
  (order 288: tools of a bridge under `agents-bridges/`, not the server's own surface).
- **P2 — CRED under-coded as a single mode.** Six units documented both a configured-once credential and a per-user
  sign-in (CLI or browser login, hosted OAuth, per-request keys) and were coded SHARED or PER_USER.

## Scope
The 160 units coded MULTI, codable and decided by coder 1 alone (the 200 decided units minus the 40 validation
units). Eligibility (MULTI/NOT) is not re-checked: the adjudication kept coder 1's eligibility labels.
The REL-vs-CONTAIN pattern (orders 32, 113, 252) changes neither E1 nor E2 and is not re-checked.

## Candidate selection (mechanical, from the label-free packets `coding/llm/packets/NNNN.md`)
- **P1** applies to rows with axis 1 = NONE and `tools_from = extracted`. A row is a candidate when its packet's
  README or supplement names a tool identifier (a backticked name in a table's first column or at the start of a
  list item) that is not among the extracted tool names, or states a tool count larger than the number extracted,
  or when every extracted tool comes from a path under a bridge, example, test or docs directory.
- **P2** applies to rows with CRED = SHARED or PER_USER. A SHARED row is a candidate when its packet mentions an
  interactive or per-user mode (OAuth, sign in / login, device code, an `auth` command, a per-request token or
  Authorization header, a token as a tool argument, each user connecting their own account). A PER_USER row is a
  candidate when its packet mentions a configured-once credential (an environment or config token, API key,
  secret, password, refresh token or service account).
The selection script and its output (the candidate list) are committed before any candidate is read.

## Re-check rules
- Coder 1 re-reads each candidate's packet, and the source or vendor documentation the packet links to when the
  packet leaves the question open; the frozen codebook, reading notes 1–6 and the adjudication precedents apply
  (tools listed only in a README table count; CLI or browser login and hosted OAuth are PER_USER; a configured-once
  token is SHARED; BOTH only when both modes are documented for this server).
- Per candidate, one record: original label, re-checked label (or "unchanged"), one-line reason with the evidence
  location. No other field changes.
- LLM per-unit labels are not consulted during the re-check.

## Reporting
- The frozen E1/E2 (adjudicated gold: coder 1's 200 rows with the 40-unit adjudication) are reported first.
- Post hoc sensitivity: E1/E2 recomputed by the frozen `analyze.py` on the adjudicated gold plus the re-check
  changes, labelled post hoc, with the number of rows changed per pattern.
- Afterwards, descriptive only: agreement of the re-checked labels with each LLM coder.
- Limits stated with the result: same coder (same model family) re-checking its own labels; only the two
  patterns; candidate selection by keyword can miss cases.

## Results (generated from `census3/out/*_20261123T084443Z*`; post hoc, labelled)

- Candidates read: P1 32, P2 80 (`out/posthoc_candidates_20261123T084134Z.jsonl`, committed before reading). Every decision with its reason: `out/posthoc_recheck_20261123T084443Z.jsonl`.
- Changed: P1 1 (orders 291: NONE → PROJ); P2 12 (orders 21, 65, 72, 86, 89, 127, 131, 137, 175, 199, 215, 292: → BOTH).
- E1: frozen (adjudicated) 74/199 = 37.2% (95% CI 30.8%–44.1%); post hoc 75/199 = 37.7% (95% CI 31.2%–44.6%).
- E2: frozen 60/199 = 30.2% (95% CI 24.2%–36.9%); post hoc 62/199 = 31.2% (95% CI 25.1%–37.9%).
- Agreement with the LLM coders (binary κ; coder 1 NONE / LLM PROJ count; coder 1 PROJ / LLM NONE count), descriptive:
  - c1_frozen_gold vs anthropic: κ 0.854, paired 179, 13 / 0
  - c1_posthoc vs anthropic: κ 0.865, paired 179, 12 / 0
  - c1_frozen_gold vs gemini: κ 0.907, paired 175, 8 / 0
  - c1_posthoc vs gemini: κ 0.918, paired 175, 7 / 0
  - c1_frozen_gold vs openai: κ 0.866, paired 185, 10 / 2
  - c1_posthoc vs openai: κ 0.878, paired 185, 9 / 2
- Reading: the keyword screen found one P1 correction among the other 160 units. This does not show that missed projections are rare (the screen can miss cases); it shows only that the two validation patterns, as screened, do not explain the gap to the LLM coders' E1. Decomposing each gap (LLM E1 minus coder 1's post hoc E1) into the part due to the LLM leaving more units undecided or not multi-user (coder 1's E1 on the paired units minus its E1 on all units) and the part due to labels on the paired units: anthropic: 10.4 points, of which 3.7 from the population and 6.7 from labels; gemini: 6.9 points, of which 2.9 from the population and 4.0 from labels; openai: 5.6 points, of which 1.8 from the population and 3.8 from labels. The larger part is units coder 1 codes NONE and the LLMs PROJ.
- Scenario, arithmetic only (no unit re-coded; not a statistical upper bound): 6 units are NONE for coder 1 and PROJ for all three LLM coders (orders 47, 86, 103, 137, 165, 208); counting them as PROJ gives E1 = 81/199 = 40.7% (95% CI 34.1%–47.6%). The plan §8 wording ('a substantial fraction') is the same for the frozen, the post hoc and this bound.
- Evidence strength of the twelve CRED changes (cross-family audit, 2026-11-23): orders 21, 65, 86, 89, 131, 137, 175, 215 and 292 name two concrete backend credential paths; for 72, 127 and 199 the second path (an app key for pull-request context, a trusted per-request identity behind a gateway, a registered remote OAuth endpoint) does not by itself establish a second *backend* credential mode. Neither E1 nor E2 depends on them: 72 is NONE, and 127 and 199 were SHARED before the change, which already counts in E2.
- Limits: coder 1 re-checked its own labels (same family); only the two patterns; keyword-based selection can miss cases. The re-check is one-directional by design (it looks only for errors that lower the PROJ share or narrow CRED); the opposite error is not re-checked, and the comparisons available show it is rare (coder 1 PROJ / other NONE: 0 against coder 2, 0 and 0 against two LLM coders, 2 against the third).
