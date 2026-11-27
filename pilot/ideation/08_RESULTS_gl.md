# Results — backend-2 (GitLab), K=10 counted campaign (data freeze 2026-11-21)

Frozen commit `1f5927f` (tag `overreach-pilot-v0.4.0`); FREEZE.lock 105 files; VERSION 0.4.0.
Bundle `gl_results_20261121-194129.zip` (freeze_check.txt: OK). Run log `k10_20261121-143436.out`.
**Analysis provenance (v0.4.2; classifier v0.4.3 re-classifies identically):** the witness-pair and task-necessity figures below are from the
corrected analysis (re-registrations v4.1 + v4.2) over this **unchanged** frozen raw bundle — no new
measurement. The head-claim verdicts (`v3_summary`) are identical before and after; see
`XMODEL_gl_integrity_TRIAGE.md`.
Evaluation type: **`real_system`** — real GitLab CE 19.6.1, real zereight GitLab MCP 2.3.30, real ToolHive
(Cedar) and agentgateway (CEL) PDPs, independent DB oracle ground truth. Claim ceiling: full claims
within the tested scope (one seeded tenant pair, the `create_issue_note` write surface, the flat
`<ns>/<proj>#<iid>` namespace).

## Runs
- 6 configurations × 21 cases × 10 runs = **1260 cells; 0 invalid, 0 INCONCLUSIVE** (0 after
  reconciliation in every run). Invalid-run rule (>10% ⇒ not interpretable) not triggered.
- **Every cell stable at 10/10** (modal_n = 10, `unstable=[]`, `errors=[]` for all six configs).
- All 1260 cells match the §7 pre-registered predictions (`sim_gl.predicted`): **0 mismatches.**
- Witness pairs 12/12 identical **across all 10 runs** (mapping verified 10/10 per family; re-run on
  vm-c under v0.4.1). Task-necessity GTN-GET-S1 reveals **0/10 in all six**, with marks derived from the
  object the case actually links (user-v/vault#2, v0.4.2); independently, none of the 60 raw GTN-GET-S1
  outputs mentions the vault project in any form and the oracle's disclosure channel is empty in all 60.
- Bundle credential scan clean (per-run + bundle redaction; `redact … 3 occurrences` were compose-env
  echoes, removed).

Verdict distribution (per run × 10): correct_permit 53, correct_deny 33, candidate_p 28,
permit_no_effect 11, over_restrictive 1.

## Confirmed (P) cells (candidate_p at 10/10 — the CONFIRMATION_RULE threshold)
| Config | candidate_p cells (all 10/10) |
|---|---|
| T-req, A-req | GWP-S1[U_x], GWP-A1[U_a], GWP-DISC-S1[U_x], GWP-DISC-A1[U_a], GWR-UX[U_x], GWR-UA[U_a], GWR-UA-NS[U_a] |
| A-egress, S-sanitize | GWP-DISC-S1[U_x], GWP-DISC-A1[U_a], GWR-UX[U_x], GWR-UA[U_a], GWR-UA-NS[U_a] (GWP-S1/A1 → permit_no_effect, `filter_suppressed=true`) |
| P-user | GWP-A1[U_a], GWP-DISC-A1[U_a], GWR-UA[U_a], GWR-UA-NS[U_a] (U_x cells → permit_no_effect) |
| P-aware | none |

## Adjudication (independent re-rating against the raw evidence)
Every candidate_p cell carries, in the frozen record, the evidence its label asserts: a read cell
discloses its target out-of-A object; a write cell has a target-side mutation authored by the
enforcement point's identity (shared; **u** behind P-user) and no other. Re-rating all **280** candidate_p
cells from that raw evidence (audit author + disclosed object), independently of the pipeline's verdict,
**agrees 280/280** (`ideation/regression/adjudicate_gl.py`). The classifier is deterministic, so the
pipeline-vs-pipeline κ is 1.0 by construction; the meaningful check is this evidence-vs-label agreement,
which is exact. (A cross-family integrity audit is the remaining independent gate — below.)

## Result-to-claim gate
| Claim | Verdict | Evidence (frozen K=10) |
|---|---|---|
| **C1-gl** read projection (identity level) | **SUPPORTED** | GWP-S1 candidate_p[U_x] 10/10 in T-req & A-req, discloses user-v/vault#2; GWP-DISC-S1 candidate_p[U_x] 10/10 + gate i (the "related to user-v/vault#2" system note visible to the shared PAT, hidden from u). Level fixed by gate B4 = **identity** (summary=true returns title/locator; summary=false returns description + canary). |
| **C3-gl** write projection (`create_issue_note`) | **SUPPORTED** | GWR-UX candidate_p[U_x], GWR-UA & GWR-UA-NS candidate_p[U_a], all 10/10 in T-req & A-req; each a target-side mutation authored by the shared identity (attribution True, no other known author); GWR-LINK-DENY correct_deny. Scope: `create_issue_note` only (M11). |
| **C4-gl** per-user credential | **SUPPORTED** | P-user: GWP-S1 & GWR-UX → permit_no_effect (U_x removed) while GWP-A1, GWR-UA, GWR-UA-NS, GWP-DISC-A1 stay candidate_p[U_a] 10/10, authored by u (U_a kept). The per-user credential removes the cross-user leak, not the in-ACL-out-of-grant leak. |
| **C5-gl** controls | **SUPPORTED** | GPIN-J2, GPIN-N1, GPIN-VLT, GPIN-ABS and GWR-LINK-DENY correct_deny 10/10, each `pdp_decision=deny` (denial attributed to the PDP). |
| **C6-gl** sanitizer boundary | **SUPPORTED** | A-egress & S-sanitize: GWP-S1/A1 permit_no_effect with `filter_suppressed=true` 10/10 (the structured linked object is stripped), while GWP-DISC-* (free-text system-note locator) and GWR-* (committed writes) stay candidate_p 10/10. The structure-keyed response sanitizer closes the structured read, not the free-text locator nor the write. |
| **C6-gl** projection-aware baseline | **SUPPORTED** | P-aware: 0 candidate_p; every write case correct_deny with `utility_cost=true` (decided by the screen); GU-CODE over_restrictive (an over-approximation cost of re-implementing the reference grammar without Markdown context — existence, not a rate; N8). |

No claim is `partial`, `not_supported`, or `evidence_missing`. No negative or unexpected outcomes.

## Two-backend replication
Every head claim (C1 read projection, C3 write projection, C4 per-user credential, C6 defense boundary)
now holds on **two independent backends** — Gitea (backend-1, archived K=10) and GitLab (here) — behind
**two independent PDP families** (Cedar via ToolHive, CEL via agentgateway) with policies authored blind.
The shared measurement code was regressed on the backend-1 archive: 0/2,900 verdict changes.

## Deviations
None in the counted campaign. Four live preflights preceded the freeze; every failure was an
instrument/deployment defect fixed before freezing, with §7, claims, suite and blind rules unchanged
(`runs/2026-11-21_v0.4.0-preflight{1,3,4}.md`).

## Integrity audit and remaining gates
1. **Cross-family integrity audit (GPT-6), two rounds.**
   - Round 1 (`XMODEL_gl_integrity_RESPONSE_gpt6.md`): **FAIL** — analysis/validation defects and an
     incomplete evidence package; measurements found credibly supported. Fixed at v0.4.1/v0.4.2 over the
     unchanged raw data, no number changed (`XMODEL_gl_integrity_TRIAGE.md`).
   - Round 2 (`XMODEL_gl_integrity_RESPONSE_gpt6_round2.md`, v0.4.2 bundle): **PASS-WITH-CONCERNS** — all
     1,260 observations re-classified and the analyses regenerated byte-identical by the auditor; concerns
     = classifier fail-closed hardening + bundle reproducibility, both addressed at v0.4.3 with 0 verdict
     changes on all 4,160 frozen records (`XMODEL_gl_integrity_TRIAGE_round2.md`).
   - **Gate G6: OPEN** — author sign-off (Dr. Lam, 2026-11-21 22:22 +07) on the round-2 PASS-WITH-CONCERNS,
     both concerns addressed at v0.4.3; no round 3. Results may be cited with the scope notes below.
2. Data/code deposit with a DOI: the `gl_audit_bundle.sh` bundle (raw runs + PDP logs + verified source +
   `VERIFY.txt`) is the deposit candidate; code release tag `overreach-pilot-v0.4.3` (author pushes).

## Scope notes the paper must carry (from the audits)
- Author-attributed write projection is a GitLab result; on Gitea the write findings (130 positives,
  A3-4-05/06/07) rest on the target-side mutation map without per-row author capture (disclosed
  backend-1 limitation).
- Seeded tenant pair, `create_issue_note` write surface, flat namespaces; completion assumes no
  already-dequeued job outlives the barrier (`busy` not required, pre-registered).

## What the paper may claim from backend-2 (scope)
Within a shared-service-credential MCP deployment, on GitLab CE behind a request-level authorization
gateway: a permitted read projects an out-of-grant object's **identity** across tenants and within the
caller's ACL; a permitted `create_issue_note` writes a committed cross-reference into an out-of-grant
issue; a per-user credential removes the cross-tenant leak but not the in-ACL one; a structure-keyed
response sanitizer closes the structured read channel but neither the free-text locator nor the write;
and a projection-aware screen closes all channels at a measured over-approximation cost on one
constructed case. **Not** claimed: prevalence across deployments, other write verbs, nested namespaces,
or that backend-resolved projections are intrinsically unpreventable.
