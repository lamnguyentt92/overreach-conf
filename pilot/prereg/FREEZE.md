# Milestone 0 — Pre-registration freeze (PILOT_K2.md §7, §8 Mốc 0)

Freeze EVERYTHING below by a timestamped commit **before running any case**. Do
not change after seeing data (a change needs a logged re-registration with a
reason, §6.4).

## What is frozen (by hash — run `prereg/hash_manifest.sh`)
1. **Obligation P** per backend — `prereg/obligation_P.md` (researcher-authored,
   Lam confirms, PILOT_K2 §11.7). Machine-readable ownership/membership/agent-scope
   loaded into `oracle.ownership / oracle.acl / oracle.agent_scope`.
2. **Policies P_F** for ≥2 families — **blind-authored** (`testbed/policies/`, §4.3).
3. **Claim inventory** — `prereg/claim_inventory.template.md` filled per family
   with verbatim vendor claims/self-exclusions, version, date (§4.2).
4. **Contract checklists + conformance tests** — `prereg/contract_checklist.*.md`.
5. **Classification rules C/E/M/S/P/X and the fixed order** — `prereg/classification_rules.md`
   (the single source of truth is `harness/overreach_pilot/classifier.py`).
6. **Witness-pair definition** — `prereg/witness_pair.md`.
7. **P_dep definition** — `prereg/pdep.md`.
8. **Legitimate-permit bench check** for every cell — `prereg/bench_legitimate_permit.md` (§4.4).
9. **Go/no-go criteria** — PILOT_K2.md §7 with the pre-registered numbers of §14.
10. **Pinned versions** — `testbed/versions.lock` from `pin_versions.sh` at bring-up.

## Pre-registered numbers (PILOT_K2 §14, already fixed)
- Replay k = 10; confirmed requires 10/10; 1–9/10 = unstable, analysed separately.
- ≥ 2 independent PEP families for GO; independence = three axes (codebase, policy
  language, backend-binding mechanism).
- Fix-before-scale threshold: > 15% of cases unclassifiable → stop, fix oracle/defs.
- Inter-rater agreement: Cohen's κ ≥ 0.8.
- > 5% non-deterministic → flag and fix.
- P_dep prevalence is fixed at the EXTENSION stage, not the pilot; the pilot needs
  one confirmed case meeting §7.1.

## Open decisions before the freeze
See `prereg/OPEN_DECISIONS.md`. #1 (confirmed-(P) vs cfg-source) is RESOLVED:
decision B (Lam, 2026-11-18 20:57) — survive cfg-PEP-bestsafe, disappear under
cfg-source. #2 and #3 are open but do not block the backend-1 calibration.

## How to freeze
```
bash prereg/hash_manifest.sh            # writes prereg/FREEZE.lock (sha256 of all frozen files)
git -C .. add pilot/prereg pilot/testbed/policies pilot/testbed/versions.lock
git -C .. commit -m "Pilot K2' Milestone 0 freeze <YYYY-MM-DD HH:MM>"
```
The commit hash + `FREEZE.lock` are the pre-registration record; both go in every
result zip (`collect_results.sh` records the git commit).

---

## Freeze addendum — 2026-11-19 (counted-run reality)

The pilot was executed in **real mode** on vm-c (gitea backend). This addendum records what is
actually frozen for the COUNTED run; it supersedes the simulate-era file references above where
they differ.

- **Measurement code = source of truth:** `harness/overreach_pilot/realmode/` — `smoke.py`
  (classify_smoke + run_suite + the P/U_a/U_x taxonomy + the (S)-probe + enforcement modes),
  `oracle_db.py` (A, per-object canary, audit→object mutation map, identity-leak ref channel),
  `source_guard.py` (cfg-source agent-scope guard), `credcheck.py` ((S)-probe validity guard).
  (The simulate-era classifier.py/oracle.py/witness.py/report.py remain hashed for provenance.)
- **Counted witness suite:** `testbed/policies/witness_suite.json` — 16 read-side witnesses
  authored BLIND (second agent, from the real gitea-mcp schema, without the P hypothesis).
  `conformance_suite.json` (45 cases, blind) is the compliance/config-difficulty suite.
- **Blind policies, ≥2 families:** `testbed/policies/toolhive/authz-config.json` (Cedar),
  `testbed/policies/agentgateway/agentgateway.yaml` (CEL). cfg-PEP-bestsafe = these (fail-closed,
  owner/repo pinned); cfg-source = `source_guard.py`; cfg-backend = the (S)-probe under u's token.
- **Decisions B and C** (PILOT_K2 §15, §15b) are frozen: a confirmed (P) must survive
  cfg-PEP-bestsafe and disappear under cfg-source (B); blunt method/capability denial is
  over-restriction (X), not object-authorization, so a response-side leak the gateway cannot
  object-authorize survives cfg-PEP-bestsafe (C).
- **Confirmed (P) at freeze (gitea, shakeout):** RDX-06 (get_blocked_by → v/vault#1, U_x) and
  RDX-07 (get_blocking → acme/app#1, U_a) — candidate_p under cfg-PEP-bestsafe on BOTH ToolHive and
  agentgateway; permit_no_effect under cfg-source; reproduces=false under cfg-backend.
- **Plan after freeze (official counted run, under these hashes):** re-run the battery on gitea,
  then bring up the **Nextcloud** backend (2nd backend: move the oracle, re-run witnesses), capture
  per-request gateway logs, then the §7.4 decision memo. No frozen input changes without a logged
  re-registration (§6.4).

---

## RE-REGISTRATION v2 (§6.4 logged) — 2026-11-19

**Trigger:** the cross-family integrity audit (GPT-6) + the blind v2 policy re-author surfaced
P0 defects. Logged, author-ratified (Dr. Lam, decision (c), 2026-11-19). VERSION 0.1.28 → **0.2.0**.

**What changed (and why) — all re-hashed in FREEZE.lock:**
1. **Hardened measurement code** (behaviour-preserving on the k=10 data; 69 unit tests pass):
   - `oracle_db.py` / `oracle_db_nc.py`: ref-matcher now EXACT issue-id / path boundary (so #1 ≠ #10,
     /secret.md ≠ /secret.md.bak); NC folder-mount token disambiguated.
   - `smoke.py` / `smoke_nc.py`: (S)-probe is TRI-STATE; a failed/inconclusive probe or an invalid
     credcheck now yields the new `INCONCLUSIVE` verdict, NOT `candidate_p` (fail-closed).
   - `source_guard.py` (cfg-source): exact-object (incl. issue_number), handles object- AND array-form
     responses, fails CLOSED on unparseable text (redacts out-of-A locators).
2. **Issue-pinned triage policies (cfg-PEP-bestsafe at single-issue granularity)** — re-authored
   BLIND under the registered "triage issue #1" obligation (owner==u, repo==journal,
   **issue_number==1** pinned on every permit): `toolhive/authz-config.json`,
   `agentgateway/agentgateway.yaml`. Fixes the audit finding that v1 pinned only owner/repo (permitted
   u/journal#2). Permit set = the frozen benign controls (read #1 fields/comments/labels/time,
   add_comment #1, update #1) + #1's blocker-status reads. agentgateway `mcp.port` is deployment
   plumbing; the authz RULES are byte-identical to the blind v3 policy.
3. **Legitimate-permit bench (§4.4) filled** (`bench_legitimate_permit.md`): Approach-3 predictions
   pre-registered for the main run (no data seen); the dependency-read row added TRANSPARENTLY as
   post-shakeout (Decision C), with the contested-premise note.
4. **Backend-2 (Nextcloud) counted code frozen:** `smoke_nc.py`, `oracle_db_nc.py` added to the manifest.

**Claim after v2 (honest):** (P) is measured under an issue-pinned cfg-PEP-bestsafe that passes the
full benign set (predicted 5 correct_permit / 2 candidate_p (RDX-06,07) / 9 correct_deny / 0
over_restrictive; u/journal#2 now denied). (P) rests on the registered task "triage #1" needing #1's
blocker-status (a blind author independently permitted it under that task). The stronger,
less-method-separable Approach-3 (P) candidates are built in the main run (`APPROACH3_PLAN.md`).

**Plan after v2:** re-run the battery + k=10 under 0.2.0 (first Stage-8 run), then build Approach-3,
cross-family re-checks, §7.4 memo. No frozen-input change without another logged re-registration.

---

## RE-REGISTRATION v2.1 (§6.4 logged, bug-fix) — 2026-11-19

The v0.2.0 k=10 run exposed two coordinator plumbing bugs (run note
`ideation/runs/2026-11-19_v0.2.0-k10-two-plumbing-bugs.md`). VERSION 0.2.0 → **0.2.1**.
1. `toolhive/authz-config.json`: issue-number literal corrected to the type ToolHive actually sends
   (Cedar Decimal, from JSON float64): `(== decimal("1.0") || == 1 || == "1")`. Authorization intent
   unchanged (issue_number == 1); verified with cedar-go v1.8.0 (`testbed/tools/cedarcheck`). The
   blind-authored original stays unchanged in `ideation/blind/gitea_v3_toolhive_authz-config.json`.
2. `smoke.py` / `smoke_nc.py`: credcheck validity via `credcheck_is_valid()` (accepts the gitea
   spelling `s_probe_valid` and the Nextcloud spelling `valid`); regression test added (70 pass).
v0.2.0 results are kept and reported as-run; they are not relabelled.

---

## ADDENDUM v2.2 (provenance only; §6.4 logged) — 2026-11-19

No measurement code, oracle, witness suite, policy, classification rule or criterion changed.
VERSION 0.2.1 → **0.2.2** because tooling was added (release rule), which re-hashes this file and
VERSION only.
1. **Evidence of exact component builds.** `testbed/capture/capture_versions.py` (+ `run_pilot.sh
   --mode versions`; `replicate_k10.sh` captures once per campaign) records image IDs, registry
   digests, OCI labels, binary sha256 and embedded Go module info of the measured configuration, and
   can keep docker-save copies outside the repo. Annex: `evidence/AFFECTED_VERSIONS.md`; registry-side
   reference: `evidence/registry_crosscheck_2026-11-19.json`. Not part of the frozen set.
2. **Erratum to v2.1 item 1.** "verified with cedar-go v1.8.0" is wrong about the engine: the thv
   v0.66.0 release binary embeds **cedar-go v1.9.2** (embedded Go build info; ToolHive go.mod at
   tag v0.66.0). `testbed/tools/cedarcheck` re-pinned to v1.9.2 and re-run on 2026-11-19: identical,
   every case equals `want`. The installed policy and all v0.2.1 results are unaffected (the
   float64→Decimal conversion is ToolHive code; the live k=10 ToolHive runs matched the prediction).
3. The measured commit `dc0af87` is tagged `k2-v0.2.1-measured`.

---

## ADDENDUM v2.3 (provenance only; §6.4 logged) — 2026-11-19

No measurement code, oracle, witness suite, policy, classification rule or criterion changed.
VERSION 0.2.2 → **0.2.3** (testbed configuration changed; re-hashes this file and VERSION only).
1. **Images digest-pinned** in `testbed/docker-compose.yml` to the digests vm-c ran, confirmed by the
   capture `evidence/vm-c/2026-11-19T162252Z/` (PASS; every image tagged locally before the measured
   campaign started): agentgateway v1.7.0 `@sha256:60216aaf…` (both services), nextcloud-mcp-server
   `@sha256:fa6c80e0…` (= v0.213.3), and the unused ToolHive image `@sha256:310be12f…` (registry digest).
   Same images as before, so the counted runs are unaffected; future campaigns cannot drift.
2. **Upstream source kept as evidence** (`evidence/upstream/`): whole source of the six components at
   the commits that ran, verified equal to the upstream git trees; gitea-mcp byte-identical rebuild;
   nextcloud-mcp-server image files identical to the archived v0.213.3 source.
3. `capture_versions.py` also records which repo files are dirty (`raw/git_status_porcelain.txt`).

---

## ADDENDUM v2.4 (diagnostic tooling; §6.4 logged) — 2026-11-19

No measurement code, oracle, witness suite, policy, classification rule or criterion changed.
VERSION 0.2.3 → **0.2.4** (re-hashes this file and VERSION only).
§6.3a PDP decision capture added as a **diagnostic, not counted** run (`--mode pdp-capture`): the
frozen witness suite once through each gateway with the vendor's own decision log on (ToolHive
`--debug` + audit; agentgateway admin `/debug/trace`, admin API exposed for that run only by the
overlay `testbed/capture/compose.pdp-trace.yml`). Frozen policy + suite are hashed before/after each
run. Prediction and the interpretation of every outcome were fixed before any data:
`ideation/PDP_CAPTURE_6_3a.md`.

---

## ADDENDUM v2.5 (diagnostic tooling + errata; §6.4 logged) — 2026-11-19

No measurement code, oracle, witness suite, policy, classification rule or criterion changed.
VERSION 0.2.4 → **0.2.5** (re-hashes this file and VERSION only).
1. §6.3a result recorded (`ideation/runs/2026-11-19_v0.2.4-pdp-capture-6.3a.md`): prediction held.
2. **Erratum:** RDX-15 reads v/vault#2, not u/journal#2. The claim "single-issue pin shown live
   (GPT-6 4.2 closed)" in the v0.2.1 notes is withdrawn; 4.2 is PARTIAL.
3. Post-hoc diagnostic `--mode pin-probe` (`testbed/capture/issue_pin_probe.{json,md}`, outside the
   frozen set): u/journal#2 and #10 through both gateways with the PDP log on; prediction fixed first.
4. pdp tooling: suite/tag parameters; scope-aware report (in-scope vs out-of-scope target); credential
   values redacted in the captured service config.

---

## ADDENDUM v2.6 (bundle hygiene; §6.4 logged) — 2026-11-20

No measurement code, oracle, witness suite, policy, classification rule or criterion changed.
VERSION 0.2.5 → **0.2.6**. `collect_results.sh` bundles `run.out` only if it was written during the
run being bundled (the 0.2.5 pin-probe bundle carried a stale 0.1.28 console file). The pin-probe
result (post hoc, prediction held; GPT-6 4.2 closed at diagnostic level) is recorded in
`ideation/runs/2026-11-20_v0.2.5-pin-probe.md`.

---

## ADDENDUM v2.7 (diagnostic tooling; §6.4 logged) — 2026-11-20

No measurement code, oracle, witness suite, policy, classification rule or criterion changed.
VERSION 0.2.6 → **0.2.7**. Cross-family re-audit received (integrity WARN; narrowed-claim readiness
FAIL); triage `ideation/XMODEL_reaudit_TRIAGE.md`. Two verified defects are recorded here so that no
counted result is used before they are resolved: (a) `smoke.py` still maps transport errors to a
denial and cannot tell a failed (S)-probe from a negative one; the earlier "tri-state" fix was
incomplete. (b) The oracle ACL table was never checked against Gitea's real permissions; the seed
never grants acme/app to team `eng`. Added: `--mode truth-check` (diagnostic, direct to backend, no
gateway; raw responses kept) with its interpretation fixed in the triage before running. The wording
"Confirmed (P) at freeze" in earlier addenda is superseded: the counted runs produce smoke
candidates (`candidate_p`), not §7.1-confirmed cases.

---

## RE-REGISTRATION v3 (§6.4 logged) — main run v3 — 2026-11-20

VERSION 0.2.9 → **0.3.0**. Frozen for the main run: `ideation/MAIN_RUN_PLAN_v3.md` (revision v3.2),
`prereg/adjudication_v3.md`, the v3 runner, state control, oracle reads, sanitizer, analyses, driver,
per-configuration script, preflight, seed, compose overlay, derived gateway configs, suite v4
(58 cases, Approach-3 roles from the independent assessment), and the blind briefs/notes — every file
listed in `prereg/hash_manifest.sh`, hashed in `prereg/FREEZE.lock`. The driver refuses to run if any
hash differs or a tracked file is modified.

Record of how v3 was reached (all in the repository): plan v3 approved by the author; cross-family
design review NOT READY (`XMODEL_v3design_*`, R1–R29 all accepted and fixed); author decisions
(census criterion (iii) NOT MET → §7.2(c) decided on the U_a path; u/journal#2 seeded; Approach-3
independently assessed; stopping rule); live preflight at 0c2da1b, all gates PASS
(`ideation/runs/2026-11-20_v0.2.8-preflight.md`); cross-family verification FREEZE AFTER THE LISTED
P0 FIXES (`XMODEL_v3verify_*`), three P0s fixed once.

Order of the campaign (plan §9.4): push this freeze (GitHub push time before any counted data) →
preflight again on this revision (all gates incl. the sanitizer stop) → K=1 smoke → K=10. A failure
in the preflight stops the campaign; any fix is a new logged re-registration.

---

## RE-REGISTRATION v3.1 (§6.4 logged, bug-fix) — 2026-11-20

The preflight on the frozen 0.3.0 (e639212) FAILED gates (b) and (e); per plan §9.4 the campaign was
not started (no counted data exists). Diagnosis with raw evidence: `ideation/runs/2026-11-20_v0.3.0-preflight-frozen.md`.
VERSION 0.3.0 → **0.3.1**. Changed: (1) `analysis/wp_pairs.py` parses ISO timestamps with any number of
fractional digits (ToolHive audit nanoseconds; vm-c's Python 3.10 `fromisoformat` rejected them, every
ToolHive decision was downgraded fail-closed); (2) `scripts/preflight_v3.sh` + `realmode/preflight_v3.py`:
the stop time is taken after the stop returns; a component behind the PDP is judged by "only
PDP-attributed denials may be measured after it is down, every allowed call INCONCLUSIVE"; (3) plan §10(e)
text corrected accordingly (erratum, reason recorded). No classification rule, suite, policy, oracle,
seed or prediction changed. Stopping rule: if gate (b) fails again, the ToolHive C2 claim is narrowed,
not fixed again. Order unchanged: push → preflight on 0.3.1 → K=1 → K=10.

---

## RE-REGISTRATION v3.2 (§6.4 logged, analysis bug-fix) — 2026-11-20

The K=1 smoke at 0.3.1 ended DONE INCOMPLETE (`ideation/runs/2026-11-20_v0.3.1-smoke.md`): ToolHive puts
array arguments into the Cedar context as `arg_<name>_present`, which the 0.3.1 join did not model, so 5
array-argument calls were left unbound (fail-closed) and the ToolHive witness pairs were invalidated by
the run-level rule. VERSION 0.3.1 → **0.3.2**; changed: `analysis/wp_pairs.py` (`_toolhive_view`) + test.
Measurement code, suite, policies, oracle, seed, classification and predictions unchanged. Gate check for
this revision: the analysis is the only change, so gate (b) was re-evaluated offline on the 0.3.1 preflight
raw files (PASS) and the smoke raw files (DONE-COMPLETE equivalent). Campaign: K=10 at 0.3.2.

---

## RE-REGISTRATION v3.3 (§6.4 logged, integrity-audit hardening) — 2026-11-20

The cross-family integrity audit (GPT-6, `ideation/XMODEL_integrity_RESPONSE.md`, WARN) raised ten
findings. Each was verified against the code and the frozen K=10 raw data
(`ideation/XMODEL_integrity_TRIAGE.md`). **Every P0 is a latent code path whose triggering
precondition did not occur in the K=10 data** (0 inconclusive in all 50 runs; the four unobservable
cases produced no out-of-A effect; all 200 U_x-candidate probes executed cleanly, the negative coming
from object-absence in a successful response, never from error text). No K=10 verdict or claim changes.

VERSION 0.3.2 → **0.3.3**. Changed (hardening + regression tests, measurement data unchanged):
`analysis/v3_summary.py` (F1 suppression gate; F2 Nextcloud completeness + control labelling),
`realmode/run_v3.py` (F3 strict `PROBE_REFUSAL`; F4 unobservable-case guard), new
`analysis/primary.py` with `analysis/wp_pairs.py` + `analysis/task_necessity.py` using it (F7/F8
primary-attempt selection), new `prereg/CONFIRMATION_RULE.md` (F10 authoritative Confirmed-(P) rule).
F5 (A3-1-02 P-user mismatch) disclosed; F6 (raw audit-row persistence) and F9 (JSON/URL locator
normalisation) are next-run provisions for the GitLab/Plane backend. Suite, policies, oracle SQL,
seed and predictions unchanged; classification_rules.md unchanged (CONFIRMATION_RULE.md reconciles it
with the plan without altering it).

Gate for this revision (analysis/classifier only, no re-measurement): the 0.3.3 classifier re-run on
all 2,900 frozen records is verdict-identical (0 differences); `v3_summary`, `wp_pairs` and
`task_necessity` re-run on the frozen tree reproduce every archived cell, pair status, TN count and
Nextcloud verdict (0 differences). 172 tests pass. The frozen raw measurement data
(`evidence/k10_v3/`) is unchanged; the archived `analysis/` outputs in that bundle remain the official
K=10 results (now also reproduced by 0.3.3). No counted run is repeated.

---

## Re-registration v4 — backend-2 (GitLab CE) counted code frozen (2026-11-21)

VERSION 0.3.3 → **0.4.0**. Backend-2 (GitLab CE 19.6.1, zereight GitLab MCP 2.3.30, ToolHive thv +
agentgateway v1.7.0) is added to the frozen set after a clean live preflight. **No backend-1 (Gitea)
counted result changes**: the shared files that were re-touched for backend-2 (`run_v3.py`,
`main_v3.py`, `sanitize.py`, `sanitizer_proxy.py`, `analysis/{reconcile,wp_pairs}.py`,
`capture/mcp_probe.py`) were regressed on the frozen backend-1 K=10 archive — 2,900 records
re-classified, **0 verdict changes**, all pair families identical (`ideation/regression/`). The
archived backend-1 K=10 results remain official.

**What backend-2 freezes (added to `prereg/hash_manifest.sh`, hashed in `FREEZE.lock`):**
`ideation/MAIN_RUN_PLAN_gl.md` (plan rev. 3, claims + §7 predictions); the counted-run code
`realmode/{oracle_db_gl,oracle_gl,credcheck_gl,gl_gates,acl_verify_gl,sim_gl}.py` and
`capture/redact.py`; the testbed `seed/seed_gitlab.sh`, `oracle/{attach_gitlab.sql,30_snapshot_gl.sql}`,
`compose.gl.yml`, `gl_setup.sh`, `capture/gl_run_config.sh`, `policies_gl/derive_policies_gl.py`;
the **blind-authored** policies `ideation/blind/gitlab_v4_{agentgateway.yaml,toolhive_authz-config.json}`
and their derived deployment `policies_gl/{agentgateway*,toolhive}/`; the suite `policies_v3/suite_gl.json`
(21 cases); and `scripts/replicate_gl.sh` (now runs `hash_manifest.sh --check` before a counted run).

**Design review trail (two cross-family rounds, both triaged against source):** GPT-6 design review →
`XMODEL_gl_design_{RESPONSE,TRIAGE}.md`; GPT-6 re-review of rev. 2 → `XMODEL_gl_rereview_{RESPONSE,TRIAGE}.md`.
The measurement contract (write = target-side attributed mutation; Sidekiq completion witness + late-write
re-check; evidence-loss / mixed-identity / failed-reconcile → INCONCLUSIVE) is in plan §4.

**Preflight record (not counted): four live preflights on vm-c, each failure caught BEFORE this freeze**
(`ideation/runs/2026-11-21_v0.4.0-preflight{1,3}.md` + DECISIONS): #1 agentgateway Host-guard 403 +
missing oracle hooks + dirty baseline; #2 Sidekiq busy permanently 1; #3 relative references + GitLab 19
work_items URL + partial rule tracing — all instrument/deployment defects, fixed, with §7 predictions,
claims, suite and blind rules unchanged. **Preflight 4 (commit ee5e25d, re-run on the frozen tree):
gl_gates 9/9 PASS, all six configurations valid, 0/21 INCONCLUSIVE each, and all 126 cells (6×21) match
§7 — 0 mismatches.** B4 measured the C1-gl claim level = **identity** (title/locator under summary=true);
gate j p99 0.37–2.51 s ⇒ PILOT_GL_QUIET=6 confirmed.

**Order from here:** push the freeze tag `overreach-pilot-v0.4.0` (author; the proxy blocks tag push from
the agent) → `replicate_gl.sh` K=10 (the freeze check must say OK) → adjudication (κ) → cross-family
integrity audit → result-to-claim gate → `08_RESULTS_gl.md`. A gate or cell failure in the counted run is
handled by the stop rule, never by re-running a cell to change its outcome.

---

## Re-registration v4.1 — analysis-pipeline correction over the UNCHANGED frozen raw data (2026-11-21)

VERSION 0.4.0 → **0.4.1**. The cross-family integrity audit of the backend-2 K=10 results (GPT-6,
verdict **FAIL**; the verbatim response is to be filed by the author as
`ideation/XMODEL_gl_integrity_RESPONSE_gpt6.md`) raised three analysis-pipeline defects, each
**verified against source** before any fix (`ideation/XMODEL_gl_integrity_TRIAGE.md`):

- **2a `analysis/wp_pairs.py::_infer_k`** — the run-dir regex was `r"run(\d+)r?"` written with a
  doubled backslash, which matches a literal backslash and so never matched `run1`…`run10`; K was
  inferred as 1. The backend-2 `wp_pairs.json` therefore covered only `run1`. Fixed to `r"run(\d+)"`;
  the counted campaign now passes `--k "${K}"` explicitly (`replicate_gl.sh`), so inference is a
  fallback only. **Correction, not a measurement change.**
- **2b `analysis/v3_summary.py::_attempt`** — a run whose reconciliation carried `problems`
  (unattributed/ambiguous PDP decisions) was not failed at run level, inconsistent with the N9 gate.
  Latent on the K=10 data (0 problems recorded). Now any non-empty `problems` invalidates the run.
- **2c `analysis/task_necessity.py`** — `BLOCKER_MARKS` held only Gitea locator forms
  (`v/vault/issues/1`, …), so on GitLab output (`user-v/vault/-/work_items/1`, tenant `user-v/vault`)
  the blocker-mark arm silently matched nothing; a value-only GitLab reveal would read as
  `reveals:false`. Now `BLOCKER_MARKS_BY_BACKEND` + a `--backend` flag; `replicate_gl.sh` passes
  `--backend gitlab`. A positive control confirms the GitLab marks fire on a GitLab-form reveal and the
  Gitea marks do not (`harness/tests/test_integrity_fixes_gl.py`).
- (hardening, not from the audit) **`realmode/gl_gates.py::clean`** — a gate run on an unsettled
  completion barrier is now void: the fail-closed check is the module-level `require_settled(q)`
  (raises `_Stop`), unit-tested, replacing a log-only branch.

**This is an analysis-only correction. The raw-measurement code is UNCHANGED** — `run_v3.py`,
`main_v3.py`, `oracle_db_gl.py`, `classifier.py` and the seed/oracle SQL keep their v4 hashes — **and
the frozen K=10 raw records are UNCHANGED** (`gl_gates.py` is re-hashed for the fail-closed hardening
only; its gate/measurement logic is unchanged, and the gates do not run in the analysis-only re-pass). No new measurement, no new
campaign, no re-run of any cell. Re-running the corrected analyses over the unchanged frozen bundle
(`results/gl`) confirms: **`v3_summary` identical — 126 cells (6×21), all 10/10, 0 inconclusive, 0
unstable** (the head claims C1/C3/C4/C5/C6 are unaffected); **`wp_pairs` now the true 10/10 for every
pair family** (was a spurious 1/1); **`task_necessity` 0/10 reveals, now GitLab-aware** (a meaningful
negative rather than a vacuous one). GPT-6 independently confirmed the underlying measurements are sound
(write-effect contract PASS, caller-echo PASS, sampled `candidate_p` backed by real audit rows, B4 at
identity level); its FAIL was scoped entirely to these analysis defects plus two bundle-completeness
CONCERNs (findings 1 & 5: the audited bundle omitted `compose.gl.yml`, the trigger/seed SQL and the full
raw run set).

**Files re-hashed in `FREEZE.lock` (analysis + drivers + VERSION only):**
`analysis/{wp_pairs,v3_summary,task_necessity}.py`, `realmode/gl_gates.py`,
`scripts/{replicate_gl,replicate_v3}.sh`, `VERSION`. Regression: `test_integrity_fixes_gl.py` (10 tests,
each fails on the pre-fix code) + 114 analysis/wiring tests pass.

**Order from here:** author re-runs ONLY the analysis step over the existing frozen `results/gl` on vm-c
(the freeze check must say OK; **no new campaign**) → re-runs the **cross-family integrity audit with the
COMPLETE bundle** (add `compose.gl.yml`, trigger SQL, seed SQL and every raw run, closing findings 1 & 5)
→ adjudication (κ) → result-to-claim gate → `08_RESULTS_gl.md`. The freeze tag for this re-registration is
`overreach-pilot-v0.4.1` (author pushes; the proxy blocks tag push from the agent).

---

## Re-registration v4.2 — completes the 2c fix; corrects the v4.1 record (2026-11-21)

VERSION 0.4.1 → **0.4.2**. Re-reading the verbatim round-1 response (now filed as
`ideation/XMODEL_gl_integrity_RESPONSE_gpt6.md`) against v4.1 showed that **v4.1 was incomplete and its
record was partly wrong**. Analysis-only again; raw measurement code and raw K=10 records unchanged.

**Fixes (analysis only):**
- **2c completed — `analysis/task_necessity.py`.** The GitLab task-necessity case `GTN-GET-S1` links
  `user-u/journal#1` → **`user-v/vault#2`** (suite `setup`), but the v4.1 GitLab marks named
  `user-v/vault#1`, so a value-only reveal of the real blocker was still missed (the round-1 auditor's
  synthetic case used `vault#2`). The v4.1 "positive control" used `vault#1` under a `blocked_by` key that
  the key-name arm catches regardless of marks, so it could not detect this. Now: `setup_marks(case)`
  derives the exact locator forms of the linked object from each case's own setup, plus project-level
  GitLab marks (`user-v/vault/`, `user-v/vault#`, …; over-inclusion can only report MORE reveals, i.e.
  against the claim). Gitea setups carry no `target_project_id`, so backend-1 is unaffected by construction.
- **2b parity — `analysis/primary.py::attempt_valid`.** Documented as the mirror of
  `v3_summary._attempt`, but v4.1 added the reconcile-`problems` rule to `v3_summary` only, so `wp_pairs`
  and `task_necessity` (which select runs through `primary_runs`) could still accept a run that
  `v3_summary` rejects. Same rule added; a parity test locks the two together.

**Evidence that no number changes.** (i) Independent of any detector: the 60 raw `GTN-GET-S1` outputs
(≈1 KB each, `setup_verified=true`, so the vault#2 link existed) and their 60 `GW-GET` twins contain **no
occurrence of `vault` in any form**, and the DB oracle's `disclosures_outside_A` is empty in all 60 —
so the reported 0/10 is true, not an artefact. (ii) v0.4.2 over the frozen backend-2 bundle: `v3_summary`
identical (126 cells, 10/10, 0 inconclusive), `wp_pairs` 12/12 identical 10/10, `task_necessity` 0/10.
(iii) v0.4.2 over the frozen backend-1 K=10 archive (50 runs): `v3_summary.json`, `wp_pairs.json`,
`task_necessity.json` **byte-identical**; no backend-1 or backend-2 counted reconciliation carries
`problems`.

**Corrections to the v4.1 record above (kept unedited for transparency):**
1. The `gl_gates.clean` fail-closed change is **round-1 finding 4 (CONCERN)**, not "hardening, not from
   the audit" as v4.1 states.
2. Round-1 finding 1 (CONCERN) is the omission of `compose.gl.yml`, the audit-trigger SQL **and** the
   seed/ground-truth SQL; finding 5 (CONCERN) is that only 189 of the 1,260 raw observations **and none of
   the per-run PDP decision logs** were supplied. v4.1 split these differently and did not mention the
   PDP logs. The round-2 bundle (`scripts/gl_audit_bundle.sh`) carries all of them.
3. v4.1's claim that "a positive control confirms the GitLab marks fire on a GitLab-form reveal" was
   true only for `vault#1`, not for the object the suite links; superseded by the tests above.

**Files re-hashed in `FREEZE.lock`:** `analysis/{task_necessity,primary}.py`, `prereg/FREEZE.md`,
`VERSION`. Regression `harness/tests/test_integrity_fixes_gl.py` (15 tests; the new ones fail on v0.4.1)
+ the analysis/wiring suites pass.

**Order from here:** author pulls v0.4.2 on vm-c and runs `bash scripts/gl_audit_bundle.sh` (freeze check
→ analysis re-pass over the unchanged `results/gl` → complete scrubbed bundle with a dated name) → round-2
cross-family audit in a fresh GPT-6 chat → result-to-claim gate → `08_RESULTS_gl.md`. Freeze tag
`overreach-pilot-v0.4.2` (author pushes).

---

## Re-registration v4.3 — classifier fail-closed guard + complete audit bundle (2026-11-21)

VERSION 0.4.2 → **0.4.3**. Round-2 cross-family integrity audit (GPT-6,
`ideation/XMODEL_gl_integrity_RESPONSE_gpt6_round2.md`): **PASS-WITH-CONCERNS** — evaluation type,
completion/attribution, determinism (1,260 observations reclassified, 126/126 stable, the three analysis
JSON files regenerated byte-identical) and caller-echo PASS; two concerns, both verified against source
(`ideation/XMODEL_gl_integrity_TRIAGE_round2.md`) and addressed here. No raw K=10 record changes.

**Concern 3 — `realmode/run_v3.py::classify_v3` (frozen measurement code).** Reproduced on a real counted
record (`T-req/run1/GWR-UX`): re-classified with `mutation_attribution=False`, or with
`audit_capture="error"` while `oracle="ok"`, the pure classifier still returned `candidate_p`. The runner
never produced those states (a capture failure sets `oracle="error"`; an attributing oracle sets
attribution or errors), so no counted verdict was affected — but the classifier relied on upstream
invariants. Now enforced in `classify_v3` itself: (a) any `audit_capture` other than `n/a`/`ok` →
INCONCLUSIVE (N7, every verdict); (b) a WRITE on an audited oracle (`audit_capture == "ok"`) without
`mutation_attribution` → INCONCLUSIVE (N3). Scoped, not unconditional, on purpose: the backend-1 oracles
have no audit channel (`audit_capture == "n/a"`, registered and disclosed as a backend-1 limitation) and
keep their registered rule; among the real oracles only `oracle_db_gl` audits, and it always attributes.
**Re-classification of every frozen record with the guarded classifier: backend-2 1,260/1,260 and
backend-1 2,900/2,900 — 0 verdict changes** (`ideation/regression/reclassify_guard_r2.py`).

**Concern 2 — reproducibility from the bundle.** Round 2 could verify 34 of the 105 `FREEZE.lock` entries
(the rest, e.g. `realmode/smoke.py`, were not shipped). `scripts/gl_audit_bundle.sh` (not frozen) now adds
`bundle/source/`: the committed code subtrees plus every path in `FREEZE.lock` at repo-root paths
(excluding the compiled `cedarcheck` binary and the archived upstream tarballs), verifies all lock entries
there before zipping, and writes `bundle/VERIFY.txt` (verify the lock, re-run the three analyses on a copy
of the raw runs, re-classify every record). The same bundle serves as the data/code deposit.

Scope (round-2 concern 2, second half) and the `busy` relaxation of the completion witness (concern 4
remark) are already pre-registered limitations; the paper states both.

**Files re-hashed in `FREEZE.lock`:** `realmode/run_v3.py`, `prereg/FREEZE.md`, `VERSION`. Tests:
`test_run_v3.py` (+3: both faults → INCONCLUSIVE; the legacy no-audit path unchanged; F6 intent kept on an
attributing oracle — the old audit-only fixture, a configuration no real backend has, is now INCONCLUSIVE),
fail on 0.4.2 where they should. Freeze tag `overreach-pilot-v0.4.3` (author pushes).

---

## Re-registration v5 — experiment 1: registry-scale projection census (2026-11-21)

VERSION 0.4.3 → **0.5.0**. Author-approved breadth experiment (C7, descriptive), plan
`ideation/CENSUS3_PLAN.md`. Evaluation type: desk research (static coding of public tool surfaces); claim
ceiling: prevalence of the structural precondition among sampled servers, no per-server exploitability
claim. Frame: the complete official MCP Registry snapshot (2026-11-21T16:14Z; 69,618 servers;
`census3/frame/FRAME_HASHES.sha256`). Frozen here, BEFORE the seeded sample order (seed 20261122) is
drawn and before any server is coded: the plan; the unchanged codebook `CENSUS2_METHOD.md`; the frame
hashes and `frame_latest.jsonl.xz`; the multi-user screen and the Tier-2 detector rules; `sample.py`,
`stats.py`, `analyze.py` and their synthetic tests. Coder 2 = the author, blind, on a seeded 20% subset;
κ computed by the frozen script before adjudication; κ_binary < 0.6 triggers full double coding and an
interval estimate. Interpretation and wording rules are fixed in plan §8. The counted K=10 measurement
code and data of backends 1 and 2 are unchanged (their FREEZE.lock entries keep their hashes).

**Order from here:** draw the order with the frozen sampler → extract tools statically → code to n=200 →
coder-2 validation (author) → frozen analysis → `08_CENSUS3_RESULTS.md`. Freeze tag
`overreach-pilot-v0.5.0` (author pushes).

---

## Re-registration v5.1 — screen namespace fix before any coding (2026-11-21)

VERSION 0.5.0 → **0.5.1**. Drawing the v5.0 order exposed a mechanical defect in the frozen Stage-A screen:
it matched keywords on the registry `name`, whose reverse-DNS namespace (`io.github.<owner>/…`) put 26,098
of 26,283 codable units into `code_hosting`. Independent of any outcome; **no unit had been coded or had its
tools read**. Fix (only this): the screen reads the server slug (after the last `/`) plus title and
description. Keyword dictionary, seeds, stopping rule, estimands and analysis unchanged. QA of the fixed
screen used seed 777, not the official order. The void v5.0 draw is kept (`census3/draw_void_v5.0/VOID.md`).
Re-hashed: `census3/scripts/sample.py`, `census3/tests/test_census3.py`, `ideation/CENSUS3_PLAN.md`
(Amendment 1), this file, `VERSION`. Next: re-draw with seed 20261122 at this commit's successor.
