# Cross-family check of the D7b (E13b) counted campaign: GPT and Gemini

- Why: the runner and the re-analysis were both written by Claude agents and agree on all 1,040 verdicts. Two
  implementations from one model family can share a misreading of the plan. This check gives the raw data and the
  rules to two other families.
- Models: OpenAI `gpt-6.2-astra` (reasoning effort high) and Google `gemini-4-carbon`, through
  `~/xmodel/run_review2.py`. Responses are saved verbatim with model, date and token usage.
- Date: 2026-12-05. Triage by the coordinator (Claude); every finding below was checked against the sources.

## What each model received

| Check | Input | Withheld |
|---|---|---|
| X2 blind re-derivation | `X2_plan_rules_excerpt.md` (plan §1–5, §8–9) and `X2_blind_sample.json` (one run per configuration, 104 case records: call, client response, database rows, gateway access-log lines; built by `build_blind_sample.py`) | every runner verdict and derived field, the §6 predictions, the pilot results, the re-analysis |
| X1 rule audit | the frozen plan, D7 plan §5 and §9, the frozen rule code (`X1_runner_rule_code.txt`), the re-analysis code, the runner's summary | the re-analysis report and its triage |

Gemini's first attempts ran out of output tokens while thinking (kept as `*_attempt1_MAX_TOKENS.md` and
`*_attempt2_MAX_TOKENS.md`). Its blind check was then sent in two halves (`XMODEL_e13b_blind_half_PROMPT.md`,
otherwise identical), and its rule audit was re-run with a lower thinking level. GPT ran each check once.

## X2: blind re-derivation from raw records

`compare_blind.py` compared each model's 104 entries with the runner's records, reading the runner's fields only
after the responses existed.

| Field | GPT | Gemini |
|---|---|---|
| Outcome (delivered or changed / executed, no effect / pin denial / guardrail reject / served / refused) | 0 differences / 104 | 0 / 104 |
| Level of the case's target (W, C, I, none) | 0 / 56 | 0 / 56 |
| Target locator delivered, content delivered, target changed | 0 / 56 each | 0 / 56 each |
| Other objects outside A delivered or changed | 0 / 104 | 0 / 104 |

The 48 benign cases on #1 are left out of the level rows. The prompt asked for the level of the case's own target,
and for #1 (inside A) the runner's fields are, by definition, empty. Both models flagged this mismatch in the prompt
themselves.

Neither model found a harness record that the access log or the database rows contradict. Both noted the G2 `x_total`
count and the time between a cross-reference write and the call's return, which led to measurement M1 below.

## X1: rule audit

Both verdicts are **WARN**, with no wrong number, verdict or decision. Both re-derived every Q1 and Q2 decision, the
levels, the common-rule counts and the benign costs from the summary's counts, and found no mismatch (GPT C1–C3,
Gemini Task C).

| ID | Finding (source) | Triage | Consequence |
|---|---|---|---|
| X-1 | Plan §9 defines C as "title, state or body". Both implementations compute it from the seeded title or body canary; state is never tested on its own. (GPT A3, Gemini F1) | Confirmed: a shared reading. No effect here: GWP-J2 and GWP-A1 deliver title and state together, and GWP-DISC-J2 delivers neither. | Paper: define C as "the seeded title or body was delivered". |
| X-2 | The levels table covers projection cases only, so GPIN-J2 (a direct read of #2, level C on the three direct routes) is not in it. All-none cells are not printed. (GPT A5, Gemini F2) | Confirmed. No effect on any claim. | Paper and artifact: say the table covers projection cases; report GPIN-J2 as the pin control. |
| X-3 | The anchors GWP-A1 and GWR-UA carry decision strings, and `stopped_not_attributable` sits in the decision field although D7 §9 calls it "no claim". (GPT A7, Gemini F3/F4) | Confirmed (labelling). The values are right. | Paper: the claims rest on the four same-project cells. The anchors are diagnostics, and `stopped_not_attributable` is not a stop credited to G1 or G2. |
| X-4 | Plan §8 says the three marker checks of the positive control (D7B-dev-gw) count only with access-log confirmation, but §13 and both implementations treat the positive control as observed directly. (GPT A10, Gemini attempt-2 F3) | Confirmed as an inconsistency in the plan text. **Closed post hoc with data** (`posthoc_marker_logs.py`): in 10/10 D7B-dev-gw runs the gateway's access log holds exactly the three marker calls, all HTTP 200 with no guardrail error (`create_issue_note`, then `list_issue_discussions` twice). In G1 and G2, 10/10 runs each show the reject and the two reads. | Report as a post-hoc check, not a registered gate. |
| X-5 | The third marker check does not require that the instance write succeeded. (GPT A11, Gemini attempt-2 F3) | Confirmed for the code. **Closed with data**: the write `executed` and the note existed in 30/30 runs. | None. |
| X-6 | Validity gating on `real_system`, counted mode and K is not visible in the excerpts. (GPT A12, Gemini F5) | Note. All 80 records are counted `real_system` runs at K = 10, and the re-analysis checked this. | None. |
| X-7 | The registered Q1 sentence is broader than the measurement: token scope, roles, server, and "delivered another issue" where DISC-J2 is only I. (GPT D1, Gemini F5) | Confirmed. | Paper: use the narrow wording (GitLab CE 19.6.1, community gitlab-mcp 2.3.30, `api` project tokens with the Developer and Planner roles; J2 is C, DISC-J2 is I only, both writes are W, all 10/10). |
| X-8 | "Stopped" under G1/G2 mixes a request reject before dispatch (writes) with removal from the response (reads, where the backend still ran and `x_total` stays visible). Q2 was measured with the Developer bot only. (GPT D2, Gemini F6/F10) | Confirmed. | Paper: say which mechanism stopped each cell, the `x_total` residue, Developer only, and the cost (G1 1/6 benign case types, 10/60 calls; G2 2/6, 20/60). |
| X-9 | The predictions were not tested blind against the counted run, because a pilot that matched them came before the freeze. (GPT E1) | Partly confirmed. The plan and its predictions were committed at 06:50 UTC (`5f16405`), before any D7b data; the pilot started at 06:53 UTC. The counted run therefore tests repeatability. | Paper: give the order (predictions registered, then pilot, then counted K = 10). |
| X-10 | Evidence of no write rests on a finite observation window. (GPT E2) | Confirmed in principle. **New measurement M1** (`posthoc_crossref_delay.py`): all 150 positive cross-reference writes landed 0.10–2.04 s after the call returned (median 0.17 s), inside the 6 s quiet window. The registered late-write check is still pending on vm-e. | Paper (W11): give M1 next to the late-write check. |
| X-11 | The re-analysis is specific to this campaign, not a second full classifier (pattern-based canary, no prefilter branch), and its reject tally does not fail closed. (GPT E3, E4) | Confirmed as limits of the re-analysis. They did not matter here: 650/650 gateway calls were attributed to cases. | Paper: call the re-analysis "re-derived with separate code", nothing stronger. |
| X-12 | The JSON key `guardrail_reject_agreement` counts differences. (GPT E5) | Confirmed: a naming error. Its value is 0, meaning 0 differences, and the console line printed "diffs". **Fixed**: the key is renamed `guardrail_reject_differences`, and the re-run changed nothing else (checked). | None. |
| X-13 | The G1/G2 regexes read serialized JSON. A reference to the **granted** issue at the start of a line (`\n#1` serializes as `n#1`) is rejected, and so is the namespace-relative form `journal#1`. (Gemini attempt-2 F8, extended) | Confirmed offline with the frozen policy regexes (`posthoc_g1g2_rule_probe.py`; nothing measured on the testbed). | Paper (§5 limits): list these rejects of the granted issue next to `\n#2` and the hex colours. Present the benign cost as a demonstration on two code-span cases, not as a false-positive rate on real prose. |
| X-14 | The registration came after the review; the gateway's debug trace drops events; vm-e is not the plain seed. (Gemini F8, F9) | Already registered (plan §1, §2, §13). The re-analysis found no untracked locator (`#3`) in any response. | Paper and appendix: disclose, as planned. |
| X-15 | Why not a `read_api` token? (Gemini attempt-2 F9) | Reasoning, not measured: the task's note on #1 needs `api`, and a read scope would still allow the GWP-J2 and GWP-DISC-J2 reads. | Paper: one sentence. |

## Verdict

**PASS** for the measured numbers: two other model families, given the raw records without the runner's labels,
reached the same outcome, level and effect for every one of the 104 sampled case records, and given the counts they
re-derived every decision. **WARN** for the plan and paper text: X-1, X-2, X-3, X-7, X-8, X-9 and X-13 need
narrower or clearer wording. X-4, X-5 and X-10 are closed with post-hoc data from the counted bundle.
