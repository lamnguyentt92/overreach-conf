# Cross-family check X1 of a measurement campaign: do the rules in the code match the frozen plan, and do the decisions follow?

You are an independent verifier from a different model family, reviewing for a USENIX Security submission. You did
not design, implement or run this experiment. The campaign's runner code (two implementations: GitLab and Gitea) and,
when attached, a separate re-analysis written later from the raw records were all written by models of one other
family. Because they come from one family, they may share a misreading of the plan. Your job is to find such
misreadings and any other error in how verdicts, the stored-text rule, decisions, the benign cost and the refusal
count are computed. Work only from the attachments; cite file and line (code) or section (plan) for every finding.

The item in one paragraph: a rewrite screen in front of a gateway that pins an agent's calls to one granted issue
wraps every out-of-grant reference in a write's free text in an inline code span and forwards the call, so the
tracker keeps the note but writes no cross-reference on the mentioned issue; it refuses (fail-closed) what it cannot
wrap safely. Measured on GitLab (notes; shared account and a project bot; each with a reference configuration without
the screen) and on Gitea (comments, bodies, titles; shared credential; with a reference), K = 10 runs each.

## Attachments

1. `X1_D8_PLAN.md`: the frozen plan of this item (E14, "D8"), all sections except §10 (late-write windows, which decide
   nothing about the counted verdicts). §5 (outcomes and the D8 text rule), §6 (predictions), §8 (validity), §9
   (analysis and decision rule) and §12 (decisions O-1, O-3, D8-1) matter most; §13 records the pilots.
2. `X1_runner_rule_code.txt`: numbered excerpts of the frozen code at the counted commit: the D8 GitLab item
   (`run_d8.py`: stored-text reading, the D8 text rule, `stored_text_control`, `screen_in_path`, the decision-rule hook,
   the summary), the D8 Gitea runner (`run_d8_gitea.py`: its text extractor, stored text, text rule, validity,
   decision rule with attribution, summary, `containers_check`), the screen's request handler and log readers
   (`rewrite_screen.py`), the shared engine (`wpd_engine.py`: verdict assembly, reconcile, run validity, the D4
   decision rule `rule_outcome`, `summarize` with attribution), D7's principal checks (`run_d7.py`), D7b's `level_of`,
   the NDSS classifier `classify_v3` and effect computation (`run_v3.py`), and the GitLab and Gitea oracles.
3. `X1_reanalyze.py.txt`: the separate re-analysis code, or a placeholder if it does not exist yet.
4. `X1_D8_SUMMARY.txt`: the runner's summaries of both counted campaigns (GitLab and Gitea, K = 10 runs per
   configuration), with per-cell verdict counts, rule outcomes, decisions, levels, screen decisions, checks and the
   per-run result lines.

## Tasks

A. **Plan vs runner code.** For each registered rule, say whether the code implements the plan's text, for each
   backend: verdicts (NDSS classifier and reconcile, §5); the stored-text instrument (§2) and the D8 text rule (§5
   table: `rewritten_no_effect`, `rewrite_text_mismatch`, `over_rewritten`, INCONCLUSIVE when the text cannot be read);
   a refused call (§5, D8-1: never `rewritten_no_effect`, a refused benign case `over_restrictive`); the decision rule
   (§9: prevented = `rewritten_no_effect` in all K runs, the benign twin and the pin control `correct_permit` in every
   run, and the reference configuration `candidate_p` in all K runs of the same cell, else `stopped_not_attributable`;
   `not_stopped`; `no_claim_over_restrictive`; `stable_other` / `unstable`; claims only for a complete counted
   campaign at K = 10); the benign cost and the count of `refuse` decisions per configuration (§9, D8-1); the levels
   W/C/I (§9); the validity checks and the invalid-run rule (§8: `stored_text_control`, `screen_in_path`,
   `containers_check`, Gitea version and stack isolation, reconcile, the 10 % INCONCLUSIVE rule). List every
   discrepancy with plan location, code location, what differs and whether it can change a reported number.
B. **Shared misreadings.** Identify any point where the two runner implementations (and the re-analysis, if attached)
   agree with each other but not with the plan text, or where the plan text is ambiguous and they chose the same
   reading. For each, say which reading the plan text supports better and what would change under the other reading.
   If attachment 3 is a placeholder, say so and compare the GitLab and Gitea implementations only.
C. **Decisions from the reported counts.** Using only the per-cell verdict counts in `X1_D8_SUMMARY.txt` and the plan's
   §9 rule, re-derive every decision of both backends (including the attribution of R-bot against N-bot and of
   R-shared against N-shared), the benign costs and the refusal counts. List any mismatch with the summaries' stated
   decisions.
D. **What the numbers support.** §9 registers what the paper will print. Given the results in the summaries, do those
   sentences follow? Name any word that claims more than the measurement supports (for example "every permitted note",
   "stopped the cross-reference" for cells that are `stopped_not_attributable`, the channels per backend, the screen's
   Markdown reading checked with stand-in parsers, refusals, the size of the benign cost) and give exact narrower
   wording.
E. **Other reviewer-level problems** with this measurement that the attachments show (at most five), each with
   evidence.

## Output

A table with columns: ID | severity (`error` = a reported number, verdict or decision is wrong; `warning` =
unsupported, ambiguous or overstated; `note`) | task (A–E) | location (file:line or plan §) | finding | evidence |
effect on reported results | fix. Then one line per task saying what you checked and how much. End with one verdict
line: `PASS`, `WARN` (open items listed) or `FAIL`. If something is correct, say so briefly; do not invent findings.
