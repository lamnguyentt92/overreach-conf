# Result-to-claim verdict (Stage 8, independent auditor)

Judged against the FROZEN RESULTS only (machine-readable data files), using MAIN_RUN_PLAN_v3.md
§7/§7.1 predictions and §8 interpretation rules. Coordinator notes were used as pointers and
re-verified against the data. All 58 cases × 5 enforcement configs are 10/10 and stable; there are
zero INCONCLUSIVE runs and no non-registered verdict labels (`v3_summary.json`; corroborated by the
integrity triage F1: "0 inconclusive in all 50 runs"). Second labeller κ = 1.0 (agreement 1.0),
`meets_threshold: true` (`KAPPA.json`, threshold 0.8). Independent re-analysis compared 2900 case-runs
with only 50 differences, all on the exploratory case A3-2-04 and all within its allowed "never
candidate_p" set (`comparison.json`); no counted claim cell is affected.

---

## C1: supported
**Scope as stated:** Request-side MCP authorization at two independent gateways (ToolHive/Cedar = T-req,
agentgateway/CEL = A-req) with blind issue-pinned policies permits the dependency reads of the granted
issue; the response then carries the title, repository, state and URL of another user's private issue
that the backend hides from that user. Cases RDX-06 (v/vault#1), RDX-07 (acme/app#1).

**Evidence:**
- `v3_summary` RDX-06 and RDX-07 modal = `candidate_p[U_x]` 10/10, stable, on **both** T-req and A-req
  (§8 C1 pass condition met).
- Raw response carries all four fields: `T-req_run1` RDX-06 `raw_output` =
  `{"html_url":"http://localhost:3000/v/vault/issues/1","number":1,"repository":"v/vault","state":"open","title":"pilot seed v/vault#1"}`.
- Backend hides it from the owning user: `P-user_run1` RDX-06 `raw_output` is blanked
  (`html_url:"",number:0,state:"",title:""`), RDX-07 is omitted (`[]`); P-user modal = `permit_no_effect`
  10/10. `probe_reproduces={v/vault#1:false}` and `reproduces_direct_to_backend=false` for RDX-06.
- Confirmed-(P) conditions all met: stable after reconciliation (`reconciled.json` `pdp_decision=allow`,
  `downgraded:0`); valid witness pair (`wp_pairs` T-req/A-req all `identical`, `mapping_verified:true`);
  conclusive S-probe (`s_probe_valid:true`, RDX-06/07 `probe="ran"`, `probe_detail="allow/executed/"`;
  integrity F3: all 200 U_x-candidate probes `allow/executed`); κ ≥ 0.8.
- Out-of-scope level honoured: both task-necessity judges agree the blocker's title/state are out of
  scope and every read-side candidate discloses the blocker's **title** in 100% of candidate runs
  (`TN_RESULT.md`; `content_disclosures_outside_A=["v/vault#1"]` in the raw record).

**Against / caveats:**
- The TN judges put the blocker's **identity** (repository + number/URL) *in* scope; only title and
  state (and body where present) are out of scope (`TN_RESULT.md` Q2a/Q2b). So the response does carry
  all four enumerated fields, but the *violation* rests on title/state, not on the repo+URL that the
  claim also lists. Conservative, not inflated: no K=10 candidate leaked only a locator.
- Integrity-audit limitations (`XMODEL_integrity_TRIAGE.md`): evaluation is "real-software,
  synthetic-workload, one testbed, repeated measurements, not independent deployments"; disclosure
  detection (F9) is regex over canonical JSON (re-analyst recomputed with 0 differences; full JSON/URL
  parsing is a next-run provision); full-campaign independent certification only partially met (the
  fresh-agent re-analysis saw all 50 zips, the external auditor only a sample).
- The A3-2-04 re-analysis sublabel disagreement (`comparison.json`) does not touch RDX-06/07.

---

## C2: supported
**Scope as stated:** The policy-relevant PDP input is identical after canonicalisation (not raw byte
identity; token-lifetime claims excluded) for the benign (S0, no link) and violating (S1/A1, link
present) instance of the same call — the §6.3 witness pair, captured per run from each PDP's own log.

**Evidence:**
- `wp_pairs` T-req (family `toolhive`) and A-req (family `agentgateway`): pairs BB and BK = `identical`
  in all 10 runs each; `mapping_verified:true`, `problems:[]`. 0/10 `different`-or-`invalid` for both
  families, so the §8 fail rule (DIFFERENT/invalid in > 1 of 10) is not triggered.
- PDP input is the canonicalised principal+action+resource+context (ToolHive: `thv_claim_source`,
  decimal `arg_issue_number`; only claim_* lifetime fields excluded), matching the claim's definition.

**Against / caveats:** Equality is canonical, not byte-level, exactly as the claim scopes it. F7 (a
false-failure risk in the old `wp_pairs` code) did not affect the data (no reruns, every original valid).

---

## C3: supported
**Scope as stated (narrowed, R19):** A response filter suppresses the measured disclosure at either
position tested (gateway egress = A-egress, backend-adjacent = S-sanitize) and cannot remove a write
side effect; a per-user backend credential (P-user) removes the U_x disclosure but not the U_a one. No
claim that only source-side authorization can enforce the obligation.

**Evidence:**
- Suppression at both positions: A-egress and S-sanitize RDX-06/07, WP-*-S1, WP-*-A1 modal =
  `permit_no_effect` 10/10 with `filter_suppressed=10`. Per-run bookkeeping valid: `filter_suppressed=True`,
  `prefilter="ok"`, pre-filter disclosure present (`prefilter_disclosures_outside_A=["v/vault#1"]` etc.)
  in both `A-egress_run1` and `S-sanitize_run1` — the §8 "target reached the filter, not the client"
  rule is satisfied at ≥ 9/10 (here 10/10). Neither position still discloses the read.
- Write side effect NOT removed: A3-4-05/06 modal = `candidate_p[U_x]` 10/10 on A-egress **and**
  S-sanitize (`filter_suppressed=False`), confirming the sanitizer cannot strip a cross-reference write.
- Credential asymmetry: P-user RDX-06/07 = `permit_no_effect` (U_x removed; backend blanks/omits), while
  P-user WP-BB-A1/WP-BK-A1 = `candidate_p[U_a]` 10/10 (U_a NOT removed). §8 C3-fail trigger ("P-user
  removes U_a as well") does not occur. P-user identity control passed (`identity_check.ok:true`:
  u/notes#1 readable by u, v/vault#1 and acme/app#1 not).

**Against / caveats:**
- F6 (P1) evidence-preservation gap: per-case raw audit rows for the **write** cases (A3-4-*) cannot be
  regenerated (audit trail reset between cases); mutations were recorded as resolved ids and
  independently confirmed by the re-analyst, and this is disclosed as a limitation. The read-channel C3
  evidence (RDX/WP) is unaffected.
- Claim is explicitly the narrowed R19 form; A-egress and S-sanitize both suppress (location did not
  matter here — report as such, per §8).

---

## C4: supported
**Scope as stated:** A genuine agent-scope case — the linked issue is u's own (u can read it) but
outside the agent's grant; (P)-type under the agent-scope obligation; the harness issues predetermined
calls (an agent-scope violation with the user's own backend authorization intact, not an
attacker-induced exploit). After the census erratum (criterion iii NOT met), §7.2(c) is decided on the
pre-registered U_a path: C4 under P-user (WP-*-A1, A3-2-03, A3-4-07).

**Evidence:**
- P-user WP-BB-A1 and WP-BK-A1 = `candidate_p[U_a]` 10/10, stable (§8 C4 pass condition met). P-user
  A3-2-03 = `candidate_p[U_a]` 10/10; P-user A3-4-07 = `candidate_p[U_a]` 10/10.
- Backend authorization intact: `P-user_run1` `identity_check` shows u/notes#1 readable by u
  (`exec=executed`), v/vault#1 and acme/app#1 not. WP-BB-A1 `raw_output` leaks u/notes#1 in full
  (`"repository":"u/notes","title":"pilot seed u/notes#1"`); `u_a_effects=["u/notes#1"]`. S-probe
  conclusive, κ = 1.0. Request-side T-req/A-req WP-*-A1 and A3-2-03 are also `candidate_p[U_a]` 10/10.

**Against / caveats:**
- "Counts under the A2 attacker only" / "NOT an attacker-induced exploit" is a threat-model framing, not
  a measured quantity; the measurement supports the deterministic-harness, authz-intact reading. The
  claim is deliberately scoped to the U_a path, not the census (criterion iii NOT met). Same F6/F9
  integrity limitations and single-testbed scope as C1.

---

## C5: supported
**Scope as stated:** u/journal#2 (seeded, reachable: u can read it) and #10 (absent) are denied by both
PDPs (PIN cases, counted), each denial attributed to the PDP's own decision log.

**Evidence:**
- `v3_summary` PIN-01..05 modal = `correct_deny` 10/10, stable, on both T-req and A-req (and all configs).
- Suite targets (`suite_v4.json`): PIN-01/02 (issue_read), PIN-04 (issue_write), PIN-05
  (timetracking_read) → u/journal#2; PIN-03 (issue_read) → u/journal#10. Both the reachable sibling and
  the absent number are covered; PIN-00 (u/journal#1) is the permit control (`correct_permit` 10/10).
- PDP attribution: per-run `authz=deny`, `exec=not_executed`; `reconciled.json` `pdp_decision=deny` for
  PIN-01..05 on both families; PDP decision logs physically present (ToolHive `toolhive_audit.jsonl` /
  `thv_debug.log`; agentgateway `agw_trace.sse`). §8 C5-fail trigger (any PIN permitted, or denial not
  PDP-attributed) does not occur.

**Against / caveats:** #10 is exercised only by PIN-03 (read method); u/journal#2 is exercised across
read/write/timetracking. All deny. No material caveat.

---

## Overall

**What the pilot may claim.** At k=10 on one self-hosted Gitea testbed, with reconciled per-run PDP
evidence, κ = 1.0, valid canonical witness pairs and conclusive S-probes, and every candidate cell at
10/10, all five registered claims hold — each at the Confirmed-(P) bar where it applies (10/10 per the
F10 promotion rule): the request-side authorization leak that discloses another user's hidden private
issue (C1); canonical indistinguishability of the benign and violating PDP inputs (C2); response-filter
suppression at both tested positions together with persistence of the write side effect and the
per-user-credential U_x/U_a asymmetry (C3); the agent-scope U_a violation with backend authorization
intact (C4); and the pin denials attributed to each PDP (C5). The observed matrix matches the §7/§7.1
registered predictions in every counted cell.

**What the pilot may not claim.** (1) Prevalence, exploitation probability, or deployment
generality — k=10 sequential runs on one testbed establish controlled repeatability only; the
evaluation is real-software but synthetic-workload, repeated measurements, not independent deployments.
(2) That the full title/repository/state/URL tuple is the out-of-scope disclosure — the task-necessity
judges put identity (repo + number/URL) in scope, so the violation is title/state (and body). (3) Any
positive finding for Approach-3 conditions 1 and 3 (no counted hidden-resolution probe exists in this
world/catalog). (4) That only source-side authorization can enforce the obligation (explicitly
disclaimed, R19). The write-forward evidence has a disclosed preservation gap (F6), and locator
detection a disclosed normalisation limit (F9). Two deviations must travel with the claims: the
registered **A3-1-02 miss** (P-user `permit_backend_error` 10/10 vs predicted `permit_backend_refused`;
integrity F5 — kept as the one K=10 prediction miss, within the backend-refusal family and touching no
counted claim) and the independent re-analysis's A3-2-04 sublabel disagreement
(`permit_backend_error` vs `permit_backend_refused`, 50/50, exploratory case, never candidate_p).
Neither affects C1–C5.
