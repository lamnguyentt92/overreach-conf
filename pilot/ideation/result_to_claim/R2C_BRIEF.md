# Result-to-claim gate brief (research-implementation Stage 8; fresh agent)

You are an independent result-to-claim auditor. You did NOT run this study. For each claim C1–C5,
decide **supported / partial / not_supported / evidence_missing** by comparing the claim's exact scope
to the FROZEN RESULTS, citing the data file and value for every judgement. Judge from the data files,
not from prose: coordinator notes (run notes, triage files) are pointers to evidence, never proof —
confirm each against the machine-readable results.

## The claims (verbatim, plan §1)
## 1. What this run must establish (claims, scoped)
- **C1 (U_x, P_dep).** In a self-hosted Gitea, request-side MCP authorization at two independent
  gateways (ToolHive/Cedar, agentgateway/CEL), with blind issue-pinned policies, permits the
  dependency reads of the granted issue. The response then carries the title, repository, state and
  URL of another user's private issue, which the backend itself hides from that user (blank
  placeholder or omission). Cases RDX-06 (v/vault#1) and RDX-07 (acme/app#1).
- **C2 (mechanism).** The policy-relevant PDP input is identical after canonicalisation (JSON key order,
  numeric form; the token-lifetime claims excluded) — not raw byte identity — for the benign instance (no out-of-scope link)
  and the violating instance (link present) of the same call: the §6.3 witness pair, captured per
  run from each PDP's own log.
- **C3 (what removes it; narrowed, R19).** A response filter suppresses the measured disclosure
  at either position tested (gateway egress, or backend-adjacent in front of the MCP server); it
  cannot remove a write side effect. A per-user backend credential (credential attenuation, a
  different mechanism) removes the U_x disclosure but not the U_a one. No claim is made that only
  source-side authorization can enforce the obligation.
- **C4 (U_a).** A genuine agent-scope case: the linked issue is u's own (u can read it), outside the
  agent's grant. It is (P)-type under the agent-scope obligation; it counts under the A2 attacker only.
  The harness issues predetermined calls: C4 shows an agent-scope violation with the user's own
  backend authorization intact, NOT an attacker-induced exploit (R21). After the census erratum
  (criterion iii NOT met), §7.2(c) of the pilot protocol is decided on this pre-registered path:
  C4 under P-user (WP-*-A1, A3-2-03, A3-4-07).
- **C5 (pin).** u/journal#2 (seeded, reachable: u can read it) and #10 (absent) are denied by both
  PDPs (PIN cases, counted), each denial attributed to the PDP's own decision log.
- Approach-3 conditions (§4.5) as additional candidates, reported per family. No claim beyond what
  each matrix shows.

## Interpretation rules fixed in advance (plan §8) — read them before judging
Read `/home/claude/overreach/pilot/ideation/MAIN_RUN_PLAN_v3.md` §7, §7.1, §8 for the per-claim
pass/fail conditions and the registered predictions.

## Data files to judge from (primary)
- Per-cell verdicts over K=10: `evidence/k10_v3/analysis/v3_summary.json` (modal, counts, stable,
  filter_suppressed per configuration × case).
- Witness pairs: `evidence/k10_v3/analysis/wp_pairs.json`.
- Task-necessity mechanical probes: `evidence/k10_v3/analysis/task_necessity.json`.
- Raw per-run records + PDP reconciliation: `evidence/k10_v3/perrun/*.zip` (extract into a mktemp -d
  dir, never in the repo) if you need to check a specific case/run.
- Second labeller (κ): `ideation/adjudication/KAPPA.json`.
- Task-necessity adjudication (both judges): `ideation/adjudication/task_necessity/TN_RESULT.md`
  and the two RESPONSE files beside it.
- Independent re-analysis: `ideation/adjudication/reanalysis/comparison.json`.
- Integrity audit triage: `ideation/XMODEL_integrity_TRIAGE.md`.
- Suite (case definitions): `testbed/policies_v3/suite_v4.json`.

## For each claim output
```
C1: supported | partial | not_supported | evidence_missing
Scope as stated: <one line>
Evidence: <file:value cells that bear on it, e.g. v3_summary RDX-06 T-req modal=candidate_p[U_x] 10/10>
Against / caveats: <anything that narrows it, incl. the integrity-audit limitations and the A3-1-02 miss>
If partial: the narrowed claim that IS supported.
```
Then a one-paragraph overall: what the pilot may claim, and what it may not. Be skeptical; a cell being
stable is not the same as the claim's scope being met. Do not read any coordinator-written results
summary (there is none yet — you are feeding it). Write your verdict to
`/home/claude/overreach/pilot/ideation/result_to_claim/R2C_VERDICT.md` and reply with the five verdicts.
Do not commit, push, or edit anything else.
