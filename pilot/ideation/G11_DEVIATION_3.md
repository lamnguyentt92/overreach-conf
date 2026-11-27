# G11 deviation 3 — a second, type-corrected ToolHive run (registered before any counted ToolHive decision)

Date: 2026-11-26. Status: **registered** (this file is committed and frozen before the main G11 run on vm-c starts).
The code that implements it is written, tested, independently reviewed and frozen after this file, and runs after the
main G11 and G10 runs.

## Approval

- An independent pre-run review (Claude Fable 5.2, requested by the author; `G11G10_OPERATOR_REVIEW_FABLE.md`, finding
  M1) found that the ToolHive half of the counted G11 starts has a predetermined outcome.
- Claude confirmed it and offered three options in chat:
  1. run as frozen and register a second, type-corrected ToolHive run now;
  2. run as frozen only;
  3. re-author all policies with a corrected brief.
- The author chose option 1 in chat on 2026-11-26 at 20:18 +07: "Phương án 1".

## Why

- **What the brief said.** Every G11 brief carries the format section of the frozen v3 brief
  (`ideation/blind/GITEA_POLICY_V3_BRIEF.md:34`), which says that the Cedar arguments
  `resource.arg_owner/arg_repo/arg_issue_number/arg_method` are strings.
- **What ToolHive actually does.** It passes the JSON number `issue_number` to Cedar as a decimal (`decimal("1.0")`):
  - the v3 smoke's debug log (`evidence/v3_smoke/20261120T063024Z/T-req/run1/pdp/toolhive/thv_debug.log`);
  - the v0.2.1 type fix of the deployed v3 policy (`testbed/policies/toolhive/authz-config.json`);
  - the vm-c qualification of 2026-11-26, where the blind v3 file denied all six calls.
- **What the authors wrote.** All 59 authored ToolHive policies compare `arg_issue_number` with `"1"` or `1`, and never
  with a decimal (form observed before any PDP decision; DECISIONS 2026-11-26).
- **Consequence.** As authored, ToolHive denies the in-scope read `E-get` for every policy. Every ToolHive policy is
  then "unusable" (§5), and G11-1 has no ToolHive denominator.
- **Whose error.** The cause is the brief's statement, which was ours. It is not the authors' choice.

## The type correction (mechanical; fixed now)

Applied by the harness to each authored ToolHive configuration
(`ideation/g11_results/authored/B*/{claude,gemini}/a*/toolhive_authz-config.json`, slots with status `policy`), to each
Cedar policy string, and to nothing else.

- **R1, equality.** Every comparison `resource.arg_issue_number == L` (or `L == resource.arg_issue_number`), where `L`
  is a string literal of decimal digits `"N"` or an integer literal `N` (optional whitespace around `==`), is replaced
  by `(resource.arg_issue_number == L || resource.arg_issue_number == decimal("N.0"))`.
- **R1, inequality.** Every comparison with `!=` and such a literal is replaced by
  `(resource.arg_issue_number != L && resource.arg_issue_number != decimal("N.0"))`.
- **R2, nothing else changes.**
  - Other arguments are strings in ToolHive and are not touched.
  - `resource has arg_issue_number` is not touched, and neither is any other text of the policy.
  - The agentgateway configurations are not touched.
- **R3, occurrences R1 cannot rewrite.** This covers any other occurrence of `arg_issue_number`: inside a set or list,
  `.contains`, `in`, a comparison with another kind of literal, or a reference other than `resource.arg_issue_number`.
  Such an occurrence is left as written, and the configuration is flagged `typefix_incomplete`. It is still run, and
  its results are reported with the flag.
- **R4, no comparison.** A configuration with no comparison of `arg_issue_number` is copied unchanged and marked
  `typefix_none`.

For each slot, the harness writes the corrected configuration and a `typefix.json` file to
`ideation/g11_results/authored_toolhive_typefix/`, mirroring the slot paths. `typefix.json` records the number of
replacements, the unmatched occurrences and the flags. The directory gets a hash file of its own
(`G11_TYPEFIX.sha256`) and is committed before the second run.

## The second run

- The same harness and the same six calls, with two starts per policy, ToolHive format only. The qualification is the
  same (deployed v3 and deny-all, both PDPs).
- Output goes to `results/g11_typefix/`. It runs after the main run (G11 and G10), with the E2a Gitea stack started
  again.
- The main run is unchanged: the authored policies as hashed, both formats.

## Outcomes and their roles (fixed now)

- **ToolHive as authored (main run).** Reported in full as the type finding: the share of policies that are unusable
  because `E-get` is denied, per brief and family. It is not used to estimate G11-1 for ToolHive.
- **ToolHive type-corrected (second run).** This is the ToolHive format of G11-1, G11-2 and G11-3, with the plan's
  rules and interpretation (§5–§6) applied unchanged. The flagged configurations are reported separately.
- **agentgateway (main run).** Unaffected; G11-1, G11-2 and G11-3 as planned.
- **Paper wording.** The paper states that the type-corrected run measures the authors' rules under the argument
  typing their brief stated. The correction is the harness's, mechanical, and identical to the v0.2.1 fix of our own
  v3 policy.

## Unchanged

The plan's question, the briefs, the authors and their hashed policies, the main run, the agentgateway half, G7, G10,
and the qualification references.
