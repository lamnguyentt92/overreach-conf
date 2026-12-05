# Cross-family check X1 of a measurement campaign: do the rules in the code match the frozen plan, and do the decisions follow?

You are an independent verifier from a different model family, reviewing for a USENIX Security submission. You did
not design, implement or run this experiment. Two analyses of the same campaign exist, both written by models of
one other family: the campaign's own runner code and a separate re-analysis written later from the raw records.
Because both come from the same family, they may share a misreading of the plan. Your job is to find such
misreadings and any other error in how verdicts, levels and decisions are computed. Work only from the
attachments; cite file and line for every finding.

## Attachments

1. `X1_D7B_PLAN.md`: the frozen plan of this item (E13b, "D7b"). Sections 6 (predictions) and 9 (analysis and decision
   rule) matter most; section 13 records the pilot.
2. `X1_D7_PLAN_s5_s9.md`: sections 5 and 9 of the frozen plan of the earlier item D7, which D7b's §9 invokes.
3. `X1_runner_rule_code.txt`: excerpts of the frozen runner code: the NDSS case record and classifier
   (`run_v3.py`: `classify_v3`, and how disclosures, content and mutations are computed), the GitLab oracle's locator
   and mutation functions (`oracle_db_gl.py`), the reference grammar (`sanitize.py`), the D4/D7 decision function
   (`wpd_engine.py`: `rule_outcome`, `summarize`), and the D7 and D7b item code (`run_d7.py`, `run_d7b.py`: levels,
   Q1/Q2 decisions, guardrail confirmation, summary).
4. `X1_reanalyze.py.txt`: the separate re-analysis code.
5. `X1_D7B_SUMMARY.txt`: the runner's summary of the counted campaign (K = 10 runs per configuration).

## Tasks

A. **Plan vs runner code.** For each registered rule (verdicts via the NDSS classifier, levels W/C/I and the
   "common rule" count, Q1 decisions, Q2 decisions including `stopped_not_attributable`, the benign cost, the
   guardrail-reject confirmation, the marker checks, validity), say whether `run_d7b.py` with the code it calls
   implements the plan's text. List every discrepancy with plan location, code location, what differs and whether
   it can change a reported number.
B. **Shared misreadings.** Identify any point where the runner and the re-analysis agree with each other but not
   with the plan text, or where the plan text is ambiguous and both chose the same reading. For each, say which
   reading the plan text supports better and what would change under the other reading.
C. **Decisions from the reported counts.** Using only the per-cell verdict counts in `X1_D7B_SUMMARY.txt` and the
   plan's §9 rule, re-derive every Q1 and Q2 decision, the levels and the common-rule counts, and the benign costs.
   List any mismatch with the summary's stated decisions.
D. **What the numbers support.** §9 registers what the paper will print for each outcome. Given the results in the
   summary, do those sentences follow? Name any word that claims more than the measurement supports (for example
   about roles, token scopes, other servers, or what "stopped" means under G1/G2), and give exact narrower wording.
E. **Other reviewer-level problems** with this measurement that the attachments show (at most five), each with
   evidence.

## Output

A table with columns: ID | severity (`error` = a reported number, verdict or decision is wrong; `warning` =
unsupported, ambiguous or overstated; `note`) | task (A–E) | location (file:line) | finding | evidence | effect on
reported results | fix. Then one line per task saying what you checked and how much. End with one verdict line:
`PASS`, `WARN` (open items listed) or `FAIL`. If something is correct, say so briefly; do not invent findings.
