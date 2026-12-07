# Triage of the cross-family check of D8 (paper E14)

- Package: this folder (`README_XMODEL.md`; built by an agent that did not run D8; no model was called by it).
- Calls (2026-12-06, `run_review2.py`): GPT `gpt-6.2-astra` (effort high) and Gemini `gemini-4-carbon` (thinking medium
  for X2, low for X1). Responses verbatim in `XMODEL_e14_*_RESPONSE_*.md`; all complete (GPT `incomplete: null`,
  Gemini `finish: STOP`).
- Triage by the coordinator against the sources.

## X2, blind re-derivation from raw records: 0 differences

| Sample | GPT | Gemini |
|---|---|---|
| GitLab, 64 records (R-shared run3, R-bot run6, N-shared run9, N-bot run2) | 64/64, 0 differences on all 9 fields | partA 32/32 + partB 32/32, 0 differences |
| Gitea, 16 records (R-areq-cur run5, N-areq-cur run8) | 16/16, 0 differences | 16/16, 0 differences |

Fields compared by `compare_blind.py` against its own derivation from the raw rows: `call_executed`, `gateway_status`,
`screen_action`, `screen_log_agrees`, `outside_A_changed`, `outside_A_authors`, `stored_text_on_A`,
`stored_vs_submitted`, `outcome` (`compare_blind_output.txt`). Neither model reported an inconsistency in the records.
GPT's two calls each noted that the prompt names both sample files while only one was attached per call (a prompt
artefact; each call covered its own file completely).

## X1, rules audit (plan vs runner code vs re-analysis): WARN from both, no reported number, verdict or decision wrong

Both models re-derived every configuration × case count of both campaigns from the summaries: no counted decision
mismatch (GPT C1-C4; Gemini task C).

| Item | Finding (GPT ID / Gemini ID) | Triage | Consequence |
|---|---|---|---|
| T1 | A screen refusal (HTTP 403 before the gateway) has no gateway authorization event; the frozen reconcile would make such a call INCONCLUSIVE, not `over_restrictive`/`correct_deny` as §5 says (A2 / X1-01). | Confirmed as a latent branch. No counted call was refused (0 in every rewrite configuration); the r6 probes show refusals as 403 with no write, outside the counted path. | Paper: "0 refusals on the registered cases" only; no claim about how a refused benign call would be classified. Artifact notes: latent branch, fix before reuse. |
| T2 | Gitea body/title text collapses several UPDATE rows into one (A4 / X1-02). | Confirmed in code; did not occur: the re-analysis requires exactly one changed row and found it in every run. | None for the counts; artifact note. |
| T3 | `screen_in_path` checks expected keys, not a bijection of log lines and calls (A7 / X1-04). | Confirmed in code (as pilot note N-7). The re-analysis checked lines = calls with no stray or duplicate line: 160/160/80. | None for the counts. |
| T4 | The Gitea runner does not report levels W/C/I; the pin's per-case screen decision is not reported (A12, A13 / X1-05). | Confirmed. The re-analysis computes both (`out/tables.md`). | Paper takes Gitea levels from the re-analysis; numbers: R write cells none, N write cells W 10/10. |
| T5 | Failed-control precedence, pin inside the benign-cost scan, reference-text obligations (B1-B3 / X1-06). | Confirmed as readings; no cell changes under either reading (all controls CP 10/10, all texts as registered). | Paper: report benign write cases and the pin separately (B2). |
| T6 | Re-analysis is suite-specific, not an equivalent reconstruction of the frozen oracle; attempt population on failed attempts (E1-E3). | Accepted: the re-analysis was designed as an independent check from raw rows, not a port of the oracle; no attempt failed (no rerun folder). | Stated as its limit (already in REANALYSIS.md). |
| T7 | Gitea's "no benign cost" reflects its suite (no `#hex` or code-span case; one comment twin for body and title) (E4 / X1-09). | Confirmed. | Paper: "no change to the four tested benign Gitea comments"; say the Gitea suite has no hex case. |
| T8 | Rotation on Gitea (X1-10). | Resolved: the re-analysis' `gitea.record_only.rotation` alternates R/N per round as §7 registers; the summary lists runs by configuration only. | None. |
| T9 | Wording: "kept every permitted note", "stopped under the bot", "benign cost ... and 0 refusals" overstate if printed verbatim (D1, D2 / X1-07). | Confirmed. | Paper uses the narrower wording: registered texts stored in 10/10 runs; prevention attributable for 6/6 shared-account notes, 2/2 same-project bot notes, 3/3 Gitea writes; four cross-project bot notes stopped but not attributable; only benign change GU-HEX (stored as code, colour swatch); 0 refusals on the registered cases only. |
| T10 | Scope and provenance: `find_refs` subset, two stand-in parsers, r5 to r6 change after two GitLab probes (D3, E5 / X1-08). | Confirmed; already in plan §2, §12, §13. | Paper states the sequence (registered cases, pilot-informed revision after two measured bypasses, r6 pilot, freeze, counted runs) and frames the screen as a measured candidate, not parser-sound isolation; a deployed screen should check with the platform's renderer. |

## Verdict

AGREE on every number, verdict and decision (blind sample 0/160 differences across both families; rules audit with no
counted mismatch). The open items are latent code branches that did not occur and the paper's wording and scope, which
the paper revision takes up (T1, T4, T5, T7, T9, T10).
