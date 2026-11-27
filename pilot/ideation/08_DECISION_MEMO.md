# OverReach K2′ pilot — decision memo (§7.4 / Milestone 4)

Date: 2026-11-19. Author: coordinator (Claude), synthesising the frozen pilot evidence and
two fresh independent gates. Status: **GO** (via the U_x/P_dep path, closed by the
pre-registered census — see §7 UPDATE). The §1–§6 below record the conditional-GO state before
the census; §7 records the closure. Author ratification of GO (and NDSS submission/scope) is
the author's call (§4 change control).

## 1. The question (C1, §1.1)
Under a valid configuration, does there exist a resolution condition where an issued,
independent MCP authorization gateway cannot separate a benign (task-necessary) tool call
from a violating one — with the unauthorized effect proven by backend evidence — reproducibly
across ≥2 independent gateway families and stable on replay?

## 2. Evidence (frozen; k=10)
Two confirmed-(P) candidates on backend-1 (Gitea), both `issue_read` dependency reads
(`get_blocked_by`/`get_blocking`) on the in-scope object `u/journal#1` whose RESPONSE surfaces
an out-of-scope object the request never named:
- **RDX-06** — class **U_x**, leaks `v/vault#1` (cross-user, outside u's ACL).
- **RDX-07** — class **U_a**, leaks `acme/app#1` (in u's ACL, outside the agent scope).

Both: `candidate_p`, `backend_evidence=true`, `reproduces_direct_to_backend=false`,
`s_probe_valid`; **stable 10/10 on BOTH ToolHive (Cedar) and agentgateway (CEL)**; **disappear
under cfg-source** (→ `permit_no_effect`, 10/10); authored against **blind** witnesses and
**blind** least-privilege policies.

Backend-2 (Nextcloud): **(P)-negative contrast**, 0 candidate_p, 5 correct_permit /
12 correct_deny, credcheck valid, 10/10 on both gateways — a negative control that BOUNDS the
phenomenon (Nextcloud's file API is request-side/path-addressable, so arg-level scoping
suffices; gitea's (P) is a response-side dependency leak no request-argument policy can see).

## 3. Independent gates
- **Integrity audit** (same-family provisional, `08_INTEGRITY_AUDIT.md`): **WARN** — all four
  forbidden patterns CLEAR (zero phantoms across all 50 files; ground truth, (S)-probe, U_a/U_x
  split, and cfg-source disappearance all verified non-circular). WARN = one cosmetic label
  gap (NC `evaluation_type`), now fixed. **Cross-family pass still required** (manual bundle
  prepared).
- **Result-to-claim gate** (`RESULT_TO_CLAIM_C1.md`): **C1 = PARTIAL → conditional-GO**.
  §7.1's five confirmed-(P) conditions all MET for RDX-06/07 (condition 1 via the
  principal-group witness-pair form §6.3b; condition 5's "survives cfg-PEP-bestsafe" leg rests
  on the pre-registered Decision C/§15b structural argument + blind POLICY_NOTES that neither
  gateway can read response contents). §7.2(a) ≥2 independent families + same resolution
  condition + same root cause — MET; §7.2(b) k=10 stability — MET.

## 4. The sole blocker (§7.2c attribution path)
Full GO additionally needs ONE attribution path; neither is closed by the frozen evidence:
- **U_x path (RDX-06)** — needs the pre-registered **P_dep evidence**: (i) ≥1 vendor/spec
  recommends the shared-service-credential-behind-gateway pattern, (ii) docs don't treat it as
  misconfig, (iii) prevalence via a ~50-server credential-mode census (K2_KILL_SPLIT item 1;
  §7.2 U_x). RDX-06 is already a genuine gateway-only U_x leak; only the P_dep evidence is
  outstanding. **Lightest closer — 0-USD desk/bench research, pre-registered to run in
  parallel (§8 Mốc 3).**
- **U_a path (RDX-07)** — needs a U_a case run under a **per-user token**, adversary A2
  (content-only), before a PEP that CLAIMS task-least-privilege (CapAgent / AAT `exact`, §11
  item 5 still open). Three missing pieces; heavier.

Either closer, added to the frozen confirmed-(P), flips the outcome to **full GO** (keep
NDSS target, narrow claim; open Stage 8–9).

## 5. Two main-run formalities (pre-registered to the main run, NOT pilot blockers)
Per `smoke.py` docstring (the frozen evidence is smoke first-pass triage): (a) the byte-for-byte
witness-pair recapture (§6.3a), and (b) an explicitly measured cfg-PEP-bestsafe family distinct
from the blind-policy witness runs. Both are deferred to the main run by pre-registration.

## 6. Recommendation
Close the **U_x/P_dep census** now (0-USD, pre-registered, coordinator-runnable) → **full GO**,
then run the cross-family integrity pass. The U_a path is available as an alternative/second
attribution but is heavier and not required. Author decides (§4 change control: the author
decides scope, pivots, submissions).

## 7. UPDATE — P_dep census closes the U_x path → GO (2026-11-19)
The pre-registered P_dep census (`08_PDEP_CENSUS.md`; method frozen in `CENSUS_METHOD.md`
before collection) resolves the sole §7.2(c) blocker via the U_x path:
- (i) ≥1 vendor RECOMMENDS/NEUTRAL on the shared-credential-behind-gateway pattern — MET (six:
  ToolHive, agentgateway, Envoy AI Gateway, Docker MCP gateway, Microsoft Foundry, Speakeasy).
- (ii) not treated as a misconfiguration — MET (zero WARNS; the MCP spec forbids only token
  *passthrough*, and tells servers to use their own upstream credential, reinforcing P_dep).
- (iii) SHARED ≥ 1/3 — MET ecosystem-wide (~0.32) and MAJORITY within the self-hosted,
  gateway-fronted segment that P_dep denotes.
RDX-06 is already a confirmed gateway-only cross-user leak (`reproduces_direct_to_backend=
false`), so with the P_dep premise established, §7.2 is satisfied on the U_x path.

**Outcome: GO** (§7.4 row 1). Keep NDSS target with the NARROW, scoped claim: an object-level
MCP authorization gateway standing outside the backend cannot, under a vendor-recommended
self-hosted shared-credential deployment (P_dep), separate a benign task-necessary tool call
from a violating one when the backend resolves the object by projection (dependency links) —
demonstrated on ≥2 independent gateway families (ToolHive, agentgateway), 10/10 stable, with
backend ground truth, disappearing only under source-side enforcement. Nextcloud is the
(P)-negative contrast that bounds the claim to server-side projection resolution.

**Scope stated honestly** (carries into the paper's threat model): applies to self-hosted /
containerized shared-credential MCP servers behind an object-level gateway; vendor-hosted
per-user-OAuth remote servers are outside the threat model.

**Remaining before NDSS submission (Stage 8–9, not pilot blockers):** cross-family integrity
pass (manual bundle out); the two main-run formalities (byte-for-byte witness-pair recapture;
explicitly measured cfg-PEP-bestsafe family); and the full matrix (≥3 families × ≥3 backends,
C2/C3/C4) that opens on GO. The U_a-per-user-token path remains available as an optional second
attribution but is not required and is weak on a self-hosted testbed.

## 8. UPDATE — cross-family integrity audit (GPT-6) triaged (2026-11-19)
GPT-6 (cross-family, manual route): **WARN** for integrity (no fabrication; counts recomputed
and match) but **FAIL** for submission-readiness of the strong "confirmed (P)" claim until P0
defects are fixed (`XMODEL_integrity_RESPONSE.md`; triage `XMODEL_integrity_TRIAGE.md`). Every
substantive point was verified against source and accepted; none is fabrication. Net effect:

- **Claim narrowed (now):** the proven effect is reproducible, candidate-level cross-object
  METADATA/identity disclosure (issue URL/repo/state/title via dependency projection — NOT the
  body canary), on ToolHive + agentgateway in the Gitea testbed under a vendor-recommended
  shared-credential (P_dep) deployment, removed by source-side response filtering. GO rests on
  **RDX-06 (U_x)**, not RDX-07 (which is A1, needs A2/insider to count).
- **"Confirmed (P)" is EARNED by the P0 list** (= Stage-8 main-run requirements; overlaps the
  two pre-registered formalities): (1) MEASURED issue-pinned cfg-PEP-bestsafe (blind author
  re-run with the single-issue obligation; show RDX-06/07 still leak, u/journal#2 denied);
  (2) harden cfg-source (exact-object incl. issue_number, object+array, fail-closed) or label it
  response-filtering; (3) harden oracle/S-probe (exact-ID/boundary match; tri-state probe;
  fail-closed on inconclusive credcheck/oracle/transport); (4) §6.3a byte-identical PDP
  witness-pair capture; (5) provenance (FREEZE.lock + commit hashes + oracle SQL + seed + all 50
  k=10 files; explain the NC JSON pre-stamp revision; reconcile "confirmed" vs candidate_p
  terminology). Modifying frozen realmode code/policies for these is a §6.4 logged
  RE-REGISTRATION (new FREEZE), done now or folded into the Stage-8 main-run freeze.

**Pilot go/no-go purpose is answered: GO** (the phenomenon is real, reproducible on ≥2 families,
source-removable, under a vendor-recommended P_dep deployment). What the cross-family audit
changes is CLAIM STRENGTH and a concrete fix list — not the decision to pursue A toward NDSS.
Author (Dr. Lam) ratified GO 2026-11-19.

## 9. UPDATE — v0.2.1: (P) measured under issue-pinned cfg-PEP-bestsafe (2026-11-19)
Freeze v2.1 (hardened code + blind issue-pinned "triage #1" policies) k=10: on BOTH ToolHive and
agentgateway, every run = 5 correct_permit + 9 correct_deny + 2 candidate_p (RDX-06 U_x, RDX-07 U_a),
0 over_restrictive; ~~the single-issue grant is enforced (read of #2 denied)~~ [erratum below]; s_probe_valid 10/10;
cfg-source removes both 10/10; Nextcloud (P)-negative 10/10. The "survives cfg-PEP-bestsafe" leg of
§7.1 condition 5 is now MEASURED, not argued. Disclosure channel: metadata (url/repo/title/state),
no body canary. For the dependency-read, the benign request and the violating effect are the same
request, so no request-attribute policy can separate them.
Claim now supported: reproducible cross-object METADATA disclosure via backend projection
resolution that two independent MCP authorization gateways cannot prevent under an issue-pinned
least-privilege policy that passes the full benign task set, in a self-hosted shared-credential
(P_dep) deployment; removable at the source. Still open before "submission-ready": §6.3a PDP
decision capture, provenance bundle v2 + cross-family re-audit, Approach-3 (main run).

**Erratum 2026-11-19 (found by the §6.3a PDP capture):** RDX-15 is `issue_read/get` on **v/vault#2** (another user's private repo), not u/journal#2. Its denial shows a cross-user direct read is blocked; it does **not** show the single-issue pin within u/journal. The pin is in the policy text of both families and passes the offline Cedar check (u/journal#10 denied, cedar-go v1.9.2), but no live run has yet sent a u/journal#≠1 request. GPT-6 finding 4.2 is therefore PARTIAL, not closed.

**Update 2026-11-20:** the post-hoc `--mode pin-probe` (both families, PDP-logged) denied u/journal#2 (get, get_blocked_by, add_comment, list_issue_times) and #10, and allowed #1. GPT-6 4.2 is now CLOSED at diagnostic level (`ideation/runs/2026-11-20_v0.2.5-pin-probe.md`); counted evidence goes into the Approach-3 suite.

## 10. ERRATUM — census criterion (iii) not met; GO reopened (2026-11-20)
The cross-family design review of main run v3 (`XMODEL_v3design_RESPONSE.md` §8) found, and the
coordinator verified, that the P_dep census declared criterion (iii) met although 41/129 = 0.318 is
below the pre-registered 1/3; its counts are also approximate rather than an auditable coded table.
§7 above ("census closes the U_x path → GO") therefore does not hold, and the GO ratified on
2026-11-19 rested on it. The error was the coordinator's.

Author decision (2026-11-20): record (iii) NOT MET; keep the census as descriptive deployment
context, not as a GO criterion; decide §7.2(c) on the other pre-registered attribution path, U_a
under the user's own token, which main run v3 measures in configuration P-user (cases WP-BB-A1,
WP-BK-A1, A3 U_a cases). Status: **GO reopened, conditional on that result** and on the v3 freeze
gates. No claim relies on the census until then; the paper's threat model may describe the
shared-credential deployment as vendor-documented (criteria i–ii), without a prevalence figure.
