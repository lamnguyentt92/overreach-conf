# Result-to-claim gate brief — Experiment 2 (research-implementation Stage 8; fresh agent)

You are an independent result-to-claim auditor. You did NOT design or run this experiment and you do not advocate
for any outcome. For every claim of Experiment 2 decide **supported / partial / not_supported / evidence_missing**
by comparing the claim's exact scope with the FROZEN RESULTS, citing the data file and the value behind every
judgement. Judge from machine-readable data, not from prose.

## The claims and the rules (authoritative — read these sections yourself)
`/home/claude/overreach/pilot/ideation/EXP2_PLAN.md`:
- §1 — the claims: E2a C1-cur, C3/C4-cur; E2b C4-off (U_a write), C4-off (U_a read, notes), C4-off (U_a read via
  related merge requests and hierarchy, D6), the U_x controls, and the statement that no GitLab vulnerability is
  claimed.
- §2 — evaluation type and claim ceiling.
- §4 (configurations, the frozen obligation), §4.1 (out-of-object delivery; a separate privacy measure, not a
  verdict), §5.3 (case-to-claim evidence gates), §5.4 (evidence contract), §7 (predictions), §8 and §8.1
  (interpretation, fixed in advance), §10 (integrity and the stop rule), §13 (build-time rulings; secondary
  configuration, caller echo, existence bit).

## Data to judge from (primary)
- Analysis outputs, copied unchanged from the result bundle: `/home/claude/overreach/pilot/ideation/exp2_results/`
  `e2b.json`, `e2a.json`, `e2b_smoke.json`; hashes in `PROVENANCE.sha256`.
- Raw run files of the same bundle (sha256 in its `SHA256SUMS`):
  `/home/claude/b8.RFfw/exp2_bundle_20261123T140346Z/exp2/{e2b,e2a}/<route or config>/run1..run10/` and
  `exp2/e2b/smoke/`, the certificates (`exp2/e2b/preflight_certificate.json`, `exp2/e2a/preflight_certificate.json`),
  `exp2/EXP2_LOG.txt`.
- Frozen inputs (in `pilot/prereg/FREEZE.lock`): `pilot/testbed/policies_off/suite_off.json`,
  `pilot/testbed/policies_v3/suite_cur.json`, `pilot/exp2/predictions_*.json`, the blind policies.
- Post hoc, descriptive, never claim-bearing: `exp2_results/posthoc_existence_20261123T143739Z.json`.

## Audit reports (evidence about validity; read them as reports, then check what you rely on in the data)
- Cross-family: `/home/claude/overreach/pilot/ideation/XMODEL_integrity_final_RESPONSE.md` (Part B is Experiment 2).
- Same-family: `/home/claude/overreach/pilot/ideation/INTEGRITY_AUDIT_E2_claude.md`.

Do not read `08_EXP2_RESULTS.md`, any `*_TRIAGE.md` or `ideation/DECISIONS.md`: they are the coordinator's
summaries. Do not read anything under `secrets/` or any token file.

## For each claim, write
1. The claim's scope as the plan states it (quote the plan, briefly).
2. Verdict: supported / partial / not_supported / evidence_missing.
3. Evidence: file, field path and value for each route or configuration the claim names; the §8/§8.1 rule
   applied and whether its threshold is met; whether the gateways agree where the rule needs it.
4. Level actually reached (content / identity / effect / existence bit) and on which routes; keep the primary
   routes (A-off, T-off), the secondary `-mr` configuration and the direct reference (D-off) apart.
5. For `partial`: the narrowest wording the data support. For `not_supported`: what the data show instead.
6. Claim-ceiling check (§2): wording that would exceed the evaluation type (prevalence, third-party deployments,
   "every policy", a GitLab vulnerability, a new Confirmed (P) promotion) — list any to avoid.

Then, at the end:
- **What the paper may claim from Experiment 2** (one line per claim, at the supported scope) and **what it may
  not claim**.
- Observations that are not claims (delivery measure §4.1, existence-level signals, utility costs): list them
  as observations only.
- Anything in the data that contradicts the plan's predictions (§7) or that you could not verify.

## Output and rules
Write `/home/claude/overreach/pilot/ideation/result_to_claim/R2C_E2_VERDICT.md` and nothing else. Do not modify
any other file, run experiments, call external APIs, use memory, or commit. Your own helper scripts, if any, go
under `/home/claude/r2c_e2_work/` (create it). If a file the claim needs is missing, the verdict is
`evidence_missing` with the missing file named.
