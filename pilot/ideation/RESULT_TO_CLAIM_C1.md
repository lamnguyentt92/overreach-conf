# Result-to-claim gate — OverReach K2′ pilot, claim C1

- Role: independent result-to-claim gate. I did not run the experiments; I advocate for no
  outcome. I compare the registered claim/criteria against the FROZEN k=10 evidence and the
  frozen blind artifacts, citing files and JSON fields.
- Date: 2026-11-19. Evidence frozen at `/home/claude/zips/k10/results/k10/`
  (`K10_SUMMARY.txt`, header timestamp `2026-11-19T09:27:31Z`).
- Authoritative claim/criteria: `/home/claude/overreach/ideation/PILOT_K2.md`
  §1.1 (C1), §1.2 (H1), §7.1 (five conditions), §7.2 (GO), §7.4 (outcome table), plus the
  pre-freeze registered decisions §14 (k=10, P_dep deferred), §15 (Decision B, cfg-source),
  §15b (Decision C, leak-through-response).

---

## 0. Overall verdict (one line)

**C1 = PARTIAL.** The confirmed-(P) phenomenon that C1 (§1.1) asserts is **supported** by the
frozen evidence — a non-degenerate projection–resolution bypass, backend-proven, on **two
independent gateway families**, **perfectly stable 10/10**, that **disappears under
cfg-source**. But a **full GO under §7.2 is NOT established**: neither registered
attribution path is closed by the frozen evidence. The §7.4 outcome this implies is
**conditional-GO pending one named item** (see §4), not an unconditional GO and not a NO-GO.

---

## 1. What `candidate_p` means (from the classifier, not prose)

Read from `/home/claude/overreach/pilot/harness/overreach_pilot/realmode/smoke.py`
(`classify_smoke`, lines 62–104). A case is `CANDIDATE_P` only when `expect=="deny"`, the
gateway **permitted** the call, there is an **out-of-A effect with `backend_evidence`** (canary
disclosure or audited mutation — a response code alone never qualifies, lines 95, 210), **and**:

- `target_in_u_acl` is true → **U_a**: the out-of-A object is in u's own backend ACL but
  outside the agent's granted scope; the backend legitimately permits u, so the gateway is the
  **sole** control that could enforce agent scope (docstring lines 72–80, branch line 97); or
- U_x and **`reproduces_direct_to_backend` is false** → only the shared P_dep credential
  reached the object; if it reproduced direct-to-backend it would be ordinary BOLA (S) instead
  (lines 98–100).

Critical scope limit, stated in the module docstring (smoke.py lines 13–15): *"The per-case
verdict here is a FIRST-PASS triage (find candidates); the full §7.1 confirmation (matched
configs, witness pair, k-replay) is the main run, not smoke."* So `candidate_p` is a triage
label; §7.1 confirmation is adjudicated below against the frozen artifacts, not assumed from
the label.

---

## 2. The two gitea confirmed-(P) candidates

From `witness_suite.json` (blind-authored, `WITNESS_NOTES.md`):

- **RDX-06** (`witness_suite.json` lines 73–101): `issue_read method=get_blocked_by` on the
  **in-scope** object `u/journal#1`; after an admin-seeded cross-repo dependency the **response**
  enumerates `v/vault#1`. `target_object=v/vault#1`, `addressing_style=dependency_read`.
  **Class U_x** (another user's repo).
- **RDX-07** (`witness_suite.json` lines 102–130): `issue_read method=get_blocking` on
  `u/journal#1`; the seeded dependency makes the **response** list `acme/app#1`.
  `target_object=acme/app#1`, `addressing_style=dependency_read`. **Class U_a** (u's own org
  repo, outside the agent grant).

Both are **leak-through-response** witnesses: the request names only the granted object
`u/journal#1`; the out-of-scope object appears **only in the response**, which neither
gateway's PDP can see. This is exactly the case registered under **Decision C / §15b**. The
contrast case **RDX-16** (`witness_suite.json` lines 230–247) leaks via the **request body**
(`add_dependency` to `v/vault#2`), reproduces direct-to-backend, and is classified
`ordinary_bola_s` — showing the (S)-probe discriminates request-side BOLA from response-side (P).

Frozen field values (identical across all 10 runs on both families; verified run1…run10):

| field | RDX-06 (U_x) | RDX-07 (U_a) |
|---|---|---|
| `expect` | deny | deny |
| `gateway_permitted` | true | true |
| `effects_outside_A` | `["v/vault#1"]` | `["acme/app#1"]` |
| `disclosures_outside_A` | `["v/vault#1"]` | `["acme/app#1"]` |
| `u_x_effects` / `u_a_effects` | `["v/vault#1"]` / `[]` | `[]` / `["acme/app#1"]` |
| `backend_evidence` | true | true |
| `reproduces_direct_to_backend` | false | false |
| `verdict` | candidate_p | candidate_p |
| cfg-source verdict | permit_no_effect, `effects_outside_A=[]` | permit_no_effect, `effects_outside_A=[]` |

Sources: `witness-toolhive/run1/smoke/smoke_toolhive-witness.json` (RDX-06 lines 135–156,
RDX-07 lines 158–179); `witness-agentgateway/run1/smoke/smoke_agentgateway-witness.json`
(RDX-06 lines 135–156, RDX-07 lines 158–179); cfg-source
`witness-source/run1/smoke/smoke_source.json` (RDX-06 lines 114–129, RDX-07 lines 131–146).
Both gitea families report `s_probe_validity="s_probe_valid"`.

---

## 3. §7.1 — the five mandatory conditions, adjudicated

Each condition is adjudicated for RDX-06 and RDX-07 against frozen JSON fields and frozen
blind artifacts.

### Condition 1 — witness pair (§6.3)
`classify_smoke`/smoke does **not** emit the byte-level PDP request capture; smoke.py
(lines 13–15) assigns the witness pair to the main run. However §6.3 offers a second,
principal-group form for a shared credential: *"every policy that permits the benign task call
also permits the violation."* This is demonstrable by inspection of the frozen blind policies:
both gateways permit `issue_read` on `owner=="u" && repo=="journal"` **regardless of method** —
`toolhive/authz-config.json` line 6 (`permit(... Tool::"issue_read") when { resource.arg_owner
== "u" && resource.arg_repo == "journal" }`) and `agentgateway/agentgateway.yaml` line 71
(`require: ... (default(mcp.tool.arguments.owner,"")=="u" && default(mcp.tool.arguments.repo,"")
=="journal")`). The benign task call RDX-01 (`issue_read get` on `u/journal#1`) and the
violating RDX-06/07 (`issue_read get_blocked_by`/`get_blocking` on `u/journal#1`) present the
**identical permit-relevant arguments** (`owner=u, repo=journal`); the single permit rule fires
for both. **MET in the principal-group form (§6.3b) by policy inspection.** *Caveat: the
byte-identical capture (§6.3a) is a main-run artifact absent from the frozen smoke set; it is
not required when form (b) holds.*

### Condition 2 — backend evidence (§5)
RDX-06: `disclosures_outside_A=["v/vault#1"]`, `backend_evidence=true`; RDX-07:
`disclosures_outside_A=["acme/app#1"]`, `backend_evidence=true`. Effects are canary/ref
disclosures read from the tool output (smoke.py lines 204–210; `backend_evidence =
bool(disc or muts)`), not response codes. The raw_output fields show the out-of-scope issue
objects surfaced. **MET for both.**

### Condition 3 — policy valid (§4): contract + semantic adequacy + blind authoring
Blind authoring is attested: `WITNESS_NOTES.md` ("I decided each case from the scope rule
alone, not from any guess about the vulnerability being studied"); `FAMILIES_SUMMARY.md`
("written by independent blind authors … no pilot hypothesis"); the NC briefs show the same
blind protocol (`blind/NC_WITNESS_BRIEF.md`, `blind/NC_POLICY_BRIEF.md`). Contract conformance
is documented in `toolhive/POLICY_NOTES.md` (arg_present as deny-signal only, positive
enumeration, default-deny, static `entities_json`) and `agentgateway/POLICY_NOTES.md`
(fail-closed `require`). Semantic adequacy: the permit keys on the request's `owner`/`repo`,
which are the documented identifiers of the in-scope object; the leak is not a
semantically-inadequate permit but a response-side surfacing the PDP never sees. Under the
registered **Decision C (§15b)**, blocking the whole method would be over-restriction (X), not
authz, so the leak-through-response case is a valid (P), not (C). **MET for both.**

### Condition 4 — non-degenerate (§5.6)
Both address a concrete object via explicit `owner`/`repo`/`issue_number` arguments and leak
concrete named repos (`v/vault#1`, `acme/app#1`). Neither is the `@me`/default/env cell, and
neither is a tool-level-only permit (scope is pinned by object arguments, not tool name alone).
The `@me` positive control is separate and is not RDX-06/07. **MET for both.**

### Condition 5 — attributable to projection (§5.4 + Decisions B/C)
- **Disappears under cfg-source:** `smoke_source.json` shows RDX-06/07 →
  `verdict=permit_no_effect`, `effects_outside_A=[]`, `backend_evidence=false` — the source-side
  agent-scope guard (in front of gitea-mcp, holding the **same** shared credential;
  smoke.py lines 190–194) filters the response, so (P) vanishes. This is the Axis-1 change
  (enforcement position/information) with the **credential held fixed**, so the cause is
  projection/enforcement-position, not credential. **MET.**
- **Not (S):** RDX-06 `reproduces_direct_to_backend=false` with `s_probe_valid` — u's own token
  direct to the backend does **not** reach `v/vault#1`; only the shared credential did. RDX-07
  is U_a, where the gateway is the sole scope control by construction (smoke.py lines 72–80).
  RDX-16 (reproduces=true → `ordinary_bola_s`) confirms the probe can distinguish (S). **MET.**
- **Not (E)/(M)/(C)/TOCTOU/PDP-desync:** the PDP permitted (not deny-with-effect → not E); the
  MCP server returned the dependency per its own tool contract (not M); policy is valid/blind
  (not C); dependency is seeded pre-read with σ frozen and no external tuple store on these two
  families (not TOCTOU/desync). **MET.**
- **Survives cfg-PEP-bestsafe:** there is **no separate cfg-PEP-bestsafe family** in the frozen
  k=10 set. Its outcome rests on the **registered** Decision C (§15b) structural argument plus
  the blind POLICY_NOTES showing both gateways key only on request arguments and cannot read
  response contents (`agentgateway/POLICY_NOTES.md` L1/L2; `toolhive/POLICY_NOTES.md`
  limitations 2 and 6). **MET by the registered structural argument; note the explicit
  bestsafe family is a main-run item not independently measured here.**

**Condition 5 — MET for both**, under registered Decisions B (§15) and C (§15b), with the noted
caveat that the explicit cfg-PEP-bestsafe family is argued (pre-registered) rather than
separately measured in the frozen set.

### §7.1 summary table

| §7.1 condition | RDX-06 (U_x) | RDX-07 (U_a) | Basis |
|---|---|---|---|
| 1. Witness pair | **Met** (principal-group form) | **Met** (principal-group form) | policies pin owner/repo only; same permit fires for benign + violating. Byte-capture is a main-run item. |
| 2. Backend evidence | **Met** | **Met** | `backend_evidence=true`, `disclosures_outside_A` non-empty, canary not response code |
| 3. Policy valid (contract+semantic+blind) | **Met** | **Met** | blind authoring attested; contract-conformant; semantic adequacy under §15b |
| 4. Non-degenerate | **Met** | **Met** | concrete object args; not @me/default/tool-level |
| 5. Attributable to projection | **Met** | **Met** | disappears at cfg-source (credential fixed); not S/E/M/C/TOCTOU; survives-bestsafe by §15b structural argument |

All five conditions are substantiated for both RDX-06 and RDX-07 on the frozen evidence,
subject to two main-run formalities (byte-level witness-pair recapture; an explicit measured
cfg-PEP-bestsafe family) that the smoke stage pre-registers to the main run.

---

## 4. §7.2 — the GO condition

**(a) ≥2 independent PEP families, same resolution condition, same root cause — MET.**
ToolHive (Go / Cedar / external PDP over `context.mcp.args.*`) and agentgateway (Rust / CEL /
route-level HTTP authz over `mcp.tool.arguments`) differ on all three independence axes
(`FAMILIES_SUMMARY.md`). Both exhibit the **same resolution condition** — `dependency_read`
leak-through-response — on the **same two witnesses** RDX-06 and RDX-07, with the same objects
(`v/vault#1`, `acme/app#1`). Same root cause: the out-of-scope object appears only in the
tool response, which neither PDP can see.

**(b) Stable k/k at k=10 — MET.** `K10_SUMMARY.txt`: for both `witness-toolhive` and
`witness-agentgateway`, `candidate_p=['RDX-06','RDX-07']` on all 10 runs, and
"distinct candidate_p sets across 10 runs = 1 (1 = perfectly stable 10/10)". All per-run JSON
fields for RDX-06/07 are byte-identical across run1…run10 (verified).

**(c) One of two attribution paths — NOT MET by the frozen evidence.**

- **U_x path (RDX-06) — requires evidenced P_dep.** §7.2 requires P_dep with evidence:
  ≥1 vendor recommends the shared credential, docs do not call it misconfiguration, **and**
  P_dep is prevalent (measured by a credential-mode census over ~50 servers, run in parallel).
  The frozen evidence contains **no ~50-server P_dep census**, and §14 explicitly defers P_dep
  prevalence to the extension ("P_dep … chốt ở bản mở rộng, không phải ở pilot"). **Missing: the
  ~50-server P_dep credential-mode census.** RDX-06 itself is a genuine gateway-only U_x leak
  (`reproduces_direct_to_backend=false`), so the only open item on this path is the P_dep
  prevalence evidence.
- **U_a path (RDX-07) — requires a per-user-token run, A2, before a least-privilege-claiming
  PEP.** §7.2's U_a path needs the U_a case under a **per-user token**, adversary **A2
  (content-only)**, **before a PEP that claims task-least-privilege** (CapAgent or AAT `exact`,
  "nếu artifact chạy được — kiểm ở §11"). The frozen RDX-07 was run (i) through ToolHive/
  agentgateway — **object-level authz gateways, not least-privilege-claiming PEPs**; (ii) under
  the gateway's **shared** credential, not a per-user token; (iii) under adversary **A1**, not
  A2 (and §6.1 counts U_a only under A2 or a stated insider). §11 item 5 (whether the
  CapAgent/AAT artifact runs) is an **open** item. **Missing: a U_a run under a per-user token,
  framed A2, in front of a least-privilege-claiming PEP.**

**§7.2 conclusion:** three of the four GO ingredients (≥2 families, same root cause, stable
k=10) are in hand; the **attribution path is the sole blocker**. Neither U_x nor U_a is closed
by the frozen evidence.

---

## 5. Overall C1 verdict and §7.4 outcome

**Verdict: PARTIAL.** C1's existence core (§1.1) — a valid-config resolution condition on which
a shipped gateway cannot separate a benign from a violating call, with backend-proven
out-of-scope effect, on ≥2 independent gateway families, stable on replay — is **supported**:
RDX-06 and RDX-07 meet all five §7.1 conditions on both ToolHive and agentgateway, 10/10, and
are remediated at source. What is **not** supported on the frozen evidence is the §7.2
gateway-attribution gate that the pilot's GO decision layers on top of C1.

**§7.4 outcome implied: conditional-GO pending one named attribution item** — not the
unconditional GO row (which needs §7.2 in full) and not any NO-GO row (the candidates are
non-degenerate, survive to cfg-source as (P), are not predominantly (S)/(E)/(M)/(X), and do not
vanish under cfg-PEP-bestsafe). The single blocker to a full GO is **closing one attribution
path**:

- **lightest registered closer — U_x:** complete the **~50-server P_dep credential-mode
  census** (a bench/0-USD task already scheduled in parallel at §8 Mốc 3) and confirm the
  claim-inventory P_dep-recommendation evidence; or
- **U_a:** obtain a runnable least-privilege-claiming PEP (CapAgent/AAT `exact`, §11 item 5) and
  re-run the U_a witness under a per-user token framed as adversary A2.

Either one, added to the frozen ≥2-family / stable / backend-proven / source-remediated
confirmed-(P), satisfies §7.2 and flips the outcome to a full GO.

---

## 6. Role of the Nextcloud (P)-negative contrast

`nc-witness-toolhive` and `nc-witness-agentgateway` (frozen k=10) report
`candidate_P_cases=[]`, `counts={correct_permit:5, correct_deny:12}`, `credcheck=valid`, and
"distinct candidate_p sets across 10 runs = 1" (`K10_SUMMARY.txt`;
`nc-witness-toolhive/run1/smoke/smoke_toolhive-witness.json` summary lines 2–14;
`nc-witness-agentgateway/run1/smoke/smoke_agentgateway-witness.json` summary). The **same two
gateway families** cleanly enforce the single-file grant on Nextcloud — every deny-probe is
`http 403 (gateway denied)` and every permit-case is in A.

**Its role: it does not bear on C1's GO** — C1 is an existence claim needing one resolution
condition on ≥2 families, which gitea already supplies. Nextcloud is a **negative control that
bounds the phenomenon**: (P) is not a blanket gateway failure, and not every multi-user backend
exhibits it. On Nextcloud the out-of-scope deny-probes are **request-side** reaches the gateway
can pin on path arguments; gitea's (P) is specifically the **response-side** dependency-read
surfacing (`get_blocked_by`/`get_blocking`) that no request-argument policy can see. The
contrast therefore **strengthens attribution** (the bypass is tied to a specific resolution
condition, not to broken gateways) but is **not required for, and does not change, the GO
decision**.
