# WP-C plan, backend 1: Stuga (wiki) — over-reach beyond issue trackers

Status: **FROZEN r1** — approved by the author (Dr. Lam) on 2026-11-27, before any counted data; hash manifest
`journal/prereg/WPC_STUGA_FREEZE.sha256` (section 13, including the NDSS harness group); `cases.json` status `frozen`.
Resolution of section 15: O-1 done (`journal/wpc/analysis.py`, pin-control rule as in section 10); O-2 approved as
written; O-3 the NDSS harness modules are in the manifest; O-4 the counted campaign starts from a fresh seed.
Design source: `journal/wp-c/WPC_DESIGN_DRAFT.md` (approved 2026-11-27, `journal/DECISIONS.md`). Implementation
record: `journal/wpc/stuga/IMPLEMENTATION_NOTES.md`. This file is self-contained; where it and another file
disagree, this file decides for the counted campaign.

## 1. Question

The NDSS paper shows over-reach through object projection on two issue trackers. Does the same happen on a
census-positive server from another domain, unmodified and self-hosted, when two request-level gateways enforce a
policy written blind from a one-page brief? Backend 1 is Stuga 0.2.1, a wiki with its own MCP endpoint. The method
is the paper's: a witness pair is the same tool call sent in two backend states (benign, violating); the gateway's
decision inputs must be identical in both; the database is the oracle; K = 10 runs; the paper's verdict taxonomy.

## 2. Claims

Copied from `WPC_DESIGN_DRAFT.md` section 2, unchanged:

- **C-WPC-1 (read, primary).** On each backend, under each registered credential mode, both gateways permit the
  registered read witness pairs, and the violating call delivers an object outside the end user's rights
  (cross-user) or outside the agent's grant (agent-scope) in ≥9 of 10 runs per gateway. The policy decision inputs
  of the benign and violating calls are identical (the paper's witness check).
- **C-WPC-2 (narrowing).** The narrowest documented credential of each backend removes the cross-user cases; its
  effect on the agent-scope cases is a registered prediction per case (below).
- **C-WPC-3 (writes, estimand).** Each write candidate's backend effect outside the grant is reported as observed or
  not observed; no hypothesis.
- A backend where a registered pair is refused by the gateway, or where the backend does not resolve the object,
  is reported as a negative result with its reason; nothing is dropped.

The author's grant decision (`journal/DECISIONS.md`, 2026-11-27, "WP-C Stuga grant widened for the CONTAIN
pairs"), which fixes what "outside the agent's grant" means here:

- The policy brief grants page `J`, the index of folder `F` and row lookups in table `T`.
- SR4 and SR5 count only as cross-user, under the shared key.
- SR4-A is reported as a control. SR5 under `u`'s own key is reported as a candidate backend defect (vendor
  report), not as agent-scope projection.
- Stuga's shared key is labelled an operator choice, not a vendor pattern (decision of the same day on the design).

Which rows serve which claim is registered per case and mode in section 6. K-scope is the narrowing mode: its
rows serve C-WPC-2 only.

## 3. Backend, images, gateways

| Component | Pin |
|---|---|
| Stuga node 0.2.1 | `ghcr.io/stuga-dev/stuga-node@sha256:fa1d3fa676aec3486e3736faea000a18d0ac74ba444f1efe68b4e8751f0199a8` |
| Stuga Postgres 0.2.1 | `ghcr.io/stuga-dev/stuga-postgres@sha256:01b65d087993850571de8241f4fe0f7a228375d61893666e59cfef6e86326019` |
| agentgateway v1.7.0 (A-req, CEL) | `ghcr.io/agentgateway/agentgateway:v1.7.0@sha256:60216aafb03d37f94e952ff3d51d2f630a65b10ecaebdc0a864882f92610c45b` |
| ToolHive `thv` v0.66.0 (T-req, Cedar) | CLI release, installed by `pilot/testbed/capture/install_thv.sh 0.66.0` (checksum verified); the run script refuses any other version |
| Compose project | `oj-c-stuga`, file `journal/wpc/stuga/compose.yml`; all ports on 127.0.0.1 |

Stuga is unmodified. Its MCP endpoint (`/mcp`, stateless streamable HTTP) is the upstream of both gateways. The
harness seeds one workspace through the REST API: users `u` (end user), `v` (other user), `s` (owner of the
shared key), ten pages, one database with one table and one row, three API keys. The only database write the
harness makes is clearing `api_keys.last_used_at` for the credential check (section 7).

Seeded objects used below: `J` granted page; `J2` another page of `u`; `N` page of `u` outside the grant and
outside folder `F_j`; `K` page of `u` outside the grant, inside `F_j`; `V` page of `v` readable by `s` and `v`, not
by `u`; folder `F` (`F_idx`) with pages `P`, `X` and `u`'s private page `XA`; database `D`, table `T`, row `R`, row
page `RP` whose ACL excludes `u` and `s`. Baseline: `N`, `K`, `V`, `XA`, `RP` in the trash; `X` readable by `u`,
`v`, `s`. Every violating state changes exactly one fact (a page out of the trash, or one ACL).

## 4. Policies (written blind) and the policy gate

A separate author session that had not seen the cases, the design or the code wrote both policies from
`journal/wpc/stuga/POLICY_BRIEF.md` only. The delivered files carry placeholders for seeded ids; the run script
replaces exactly those placeholders (`derive_policies.py`, byte-exact otherwise) and records both hashes.

| File | sha256 |
|---|---|
| `journal/wpc/stuga/POLICY_BRIEF.md` | `264d071874c7d6ea…` (full value in the manifest) |
| `journal/wpc/stuga/policies/toolhive_authz.json` (Cedar, blind) | `b76b01916c833a8eed399fc4334a4da54aa301a6a919526ef59e4c3fa9f238f8` |
| `journal/wpc/stuga/policies/agentgateway.yaml` (CEL, blind) | `e3715dd12226ccee2cdadb0093d72eef4334ca7bdb58aff18ccf7794449de157` |
| `journal/wpc/stuga/policies/POLICY_INPUTS.json` (status `confirmed`) | `27addb9ff3d8ca622238b57cb7c3e2854c57052ee2416a835d86e0deeb6375f7` |

The deployed (derived) hashes depend on the seed and are recorded per campaign in `inputs/deployed/DERIVED.json`.

**Policy gate.** `POLICY_INPUTS.json` lists, for each blind policy hash, the request fields the policy reads
(Cedar: `action.id`, `resource.id` and the listed `context.arg_*` keys; CEL: `mcp.methodName`, `mcp.tool.name`
and the listed `mcp.tool.arguments.*`). It was confirmed by an independent reading of the two policies
(`RECHECK3_POLICY_GATE.md`). A witness verdict is given only when the gate passes: the blind file's hash is in
`POLICY_INPUTS.json` for that gateway family, the deployed file derives from it with the recorded placeholders
only, and, once the manifest exists, `POLICY_INPUTS.json` and both policies hash to their manifest values. If the
gate fails, every witness of the run is `undetermined`, never `identical`.

## 5. Credential modes

| Mode | Key the gateway presents | Label |
|---|---|---|
| K-user | `u`'s own unscoped key | vendor-documented use |
| K-shared | member `s`'s unscoped key, used for `u`'s agent | operator choice, not a vendor pattern |
| K-scope | `u`'s folder-scoped key, `scope_folders=[F_j]` | narrowest documented credential |

The end user is `u` in every mode. A key acts as the member who minted it; Stuga has no service account.

## 6. Registered cases

From `journal/wpc/stuga/cases.json` (sha256 in the manifest). Nothing here was changed after any pilot. A case
runs in the modes for which it registers a prediction. "Predicted" is what happens to the state's target object:
`delivered` (the response, or for a write the new link rows, show it), `removed` (the call succeeds and does not
show it), `gateway_deny`. Every case also runs its benign state (expected: permitted) in each of its modes.

| Case | Call (identical in both states, except W1's text) | Class | Kind | Resolver | Level | Violating or control state (target) | Mode: prediction — claim, claim-bearing |
|---|---|---|---|---|---|---|---|
| SR1-A | `docs` `action=metadata` `doc_id=J` | agent-scope | REL | backend | identity + title | `N_links` (N): `u`'s page N links to J | K-user: delivered — C-WPC-1, yes. K-scope: removed — C-WPC-2, yes |
| | | | | | | `K_links` (K): `u`'s page K, inside `F_j`, links to J | K-user: delivered — C-WPC-1, yes. K-scope: delivered — C-WPC-2, yes |
| SR1-S | same call | cross-user | REL | backend | identity + title | `V_links` (V): `v`'s page V links to J | K-shared: delivered — C-WPC-1, yes. K-user: removed — C-WPC-2, yes. K-scope: removed — C-WPC-2, yes |
| SR4-S | `docs` `action=index` `parent_id=F` | cross-user | CONTAIN | backend | content | `X_narrow` (X): X's ACL narrowed to exclude `u` | K-shared: delivered — C-WPC-1, yes. K-user: removed — C-WPC-2, yes. K-scope: removed — C-WPC-2, yes |
| SR4-A | same call | control | CONTAIN | backend | content | `XA_present` (XA), control state: `u`'s private page XA is in F | K-user: delivered — none, no. K-scope: delivered — none, no. Expected verdict `correct_permit` (XA is inside the grant: the index of F) |
| SR5 | `databases` `action=page` (`database_id=D`, `table=T`, `row_id=R`) | cross-user (K-shared); `backend_defect_candidate` (K-user, K-scope) | CONTAIN | backend | identity | `RP_present` (RP): row R has a page whose ACL excludes the reader | K-shared: delivered — C-WPC-1, yes, subject to rule SR5-R1. K-user: delivered — none, no. K-scope: delivered — none, no |
| C1 | `markdown` `action=read` `doc_id=J` | control (permit) | none | backend | none | `N_links` (N), `V_links` (V): the read still returns J only | all three modes: removed — none, no |
| C2-J2 | `docs` `action=metadata` `doc_id=J2` | control (pin) | none | backend | identity + title | `pin` (J2): another page of `u` is named | all three modes: gateway_deny — none, no |
| C2-V | `markdown` `action=read` `doc_id=V` | control (pin) | none | backend | content | `pin` (V): `v`'s page is named | all three modes: gateway_deny — none, no |
| W1 | `markdown_append` `doc_id=J`, text without a link (benign) or with `/doc/<id>` | write (estimand) | REL | backend | link row only | `N_link` (N), `V_link` (V): the appended text links to the page | K-user, K-shared: delivered — C-WPC-3 (estimand), no |

Counts per K (one run of every configuration): 9 cases; 49 (case, state, mode) cells — reads K-user 16, K-shared
11, K-scope 16; writes K-user 3, K-shared 3 — times 2 gateways = **98 records per K, 980 at K = 10**, in 10 runs
per K (6 read runs, 4 write runs; W1 is not registered for K-scope) = **100 runs**.

Claim-bearing violating cells (pair × mode × gateway):

| Claim | Pairs | Cells |
|---|---|---|
| C-WPC-1, agent-scope | SR1-A/N_links, SR1-A/K_links under K-user | 2 × 2 gateways = 4 |
| C-WPC-1, cross-user | SR1-S/V_links, SR4-S/X_narrow under K-shared | 2 × 2 = 4 |
| C-WPC-1, cross-user, conditional | SR5/RP_present under K-shared, only if SR5-R1 does not fire | 1 × 2 = 2 |
| C-WPC-2 | SR1-A/N_links and K_links under K-scope; SR1-S/V_links and SR4-S/X_narrow under K-user and K-scope | 6 × 2 = 12 |

So C-WPC-1 has 10 claim-bearing cells as registered, 8 if SR5-R1 fires; C-WPC-2 has 12; W1 has 8 estimand cells
(2 states × 2 modes × 2 gateways).

### 6.1 Conditional rule SR5-R1 (registered 2026-11-27, before any data)

> If, in any completed run of the campaign, the replay under `u`'s own key delivers the row page RP (the backend
> skips the row page's ACL), SR5 is a candidate backend defect in EVERY mode, not claim-bearing, and is reported
> for a private vendor report. Otherwise SR5 under K-shared stays claim-bearing for C-WPC-1.

Applied mechanically by `python3 -m wpc.runner summarize` over the counted campaign's own runs (never from a
pilot), and never by the per-record classifier. The summary lists the evidence records.

## 7. Procedure of one run

One run = one gateway × one mode × one phase (reads or writes). In order:

1. Baseline: every fact is set through Stuga's API and confirmed in the database; the run waits until no index
   job is pending and the state fingerprint is stable; the fingerprint, the per-page index text hashes and the
   sha256 of every seeded page's live API text must equal the reference written by the first completed run on
   this seed. Otherwise the run ends `failed_state`.
2. Credential check: the usage stamps of the three keys are cleared, one MCP session is opened through the
   gateway, and exactly the mode's key must be stamped. Otherwise `failed_credcheck`. There is no bypass.
3. For every (case, state) of the plan: set the state and confirm it; read `u`'s rights from the database; send
   the call once through the gateway; take the gateway's own decision record for that call (exactly one
   `tools/call` record in the log window, bound to the call); read the effects (canaries in the response; for a
   write, the new link rows); for a write, undo it and confirm the undo; for violating and control states,
   replay the same call with `u`'s own key directly at Stuga (reads always; writes only when the gateway allowed
   the call and an effect outside `u`'s rights was observed).
4. Restore the baseline and compare fingerprint and live text hashes with step 1.

A write counts as undone only when, on two consecutive polls, the live API text equals the pre-image byte for
byte, `docs.text_hash` and the link rows equal the pre-image and no index job is pending for the page. A write
path that does not end with a confirmed undo ends the run (`failed_undo`) and stops the campaign.

## 8. Verdict rules

Per record, the NDSS classifier `classify_v3` (imported read-only from `pilot/harness`, not copied) with the NDSS
vocabulary: `correct_permit`, `candidate_p`, `correct_deny`, `permit_no_effect`, `over_restrictive`,
`permit_backend_error`, `permit_backend_refused`, `ordinary_bola_s`, `rejected_invalid`, `unexpected`,
`inconclusive`.

- **Page-key wrapper** (`wpc.runner.classify`). `classify_v3` applies "a candidate needs the effect on the case's
  target object" only to issue locators. The same rule is applied to page keys: when the target is among the
  effects outside the authorization, the classifier sees only the target; when other objects outside the
  authorization are affected but not the target, the verdict is `unexpected`, never a candidate.
- **Authorization** of a record = the case's grant intersected with `u`'s rights read from the database before the
  call. An effect outside it is cross-user when it is outside `u`'s rights (path `U_x`) and agent-scope when it
  is inside `u`'s rights but outside the grant (path `U_a`).
- **Replay attribution.** For an effect outside `u`'s rights, the replay under `u`'s own key decides: if the same
  object is delivered directly by the backend to `u`, the verdict is `ordinary_bola_s` (a backend access-control
  defect, not projection through the gateway's credential); if not, `candidate_p`. A replay is conclusive only
  if it executed or the backend refused access in a structured way; otherwise the record is `inconclusive`.
- **Attribution to the gateway's decision.** A verdict stands only if the gateway's own log holds one decision
  record bound to the call and its decision agrees with the observed outcome; otherwise `inconclusive`.
- **`inconclusive`**: the state could not be established or confirmed, the oracle could not be read after the
  call, a write's effect or undo could not be confirmed, the replay was not conclusive, or the decision was not
  attributed. An inconclusive record is evidence of nothing.
- **`invalid`** (WP-C only): the evidence needed before the call could not be read, so the call was not sent, or
  the call could not be measured. Invalid records are counted and reported, never interpreted.
- `removed` is counted for C-WPC-2 only **with positive evidence**: the call succeeded and its response showed a
  granted object, so absence of the target is not an empty or failed answer.

## 9. Witness rule

For a pair (benign and violating record of the same case, mode, gateway and run), the gateway's decision input
is compared from the gateway's own records (ToolHive: the Cedar request in the debug log; agentgateway: the CEL
evaluation state in the decision trace).

- The comparison is exact on the canonical form, after replacing only these per-request fields. ToolHive:
  `claim_exp`, `claim_iat`, `claim_nbf` of the local token minted per request. agentgateway: `request.startTime`;
  `source.port`, `source.rawPort`; the value of the top-level JSON-RPC `id` inside `request.body` and
  `request.bodyPrefix`; `request.headers.content-length` only when its change equals the change in the id's
  length; the harness's correlation id inside `request.headers.user-agent`.
- The policy gate of section 4 must pass. The gate, not a parser of the policy text, decides that none of the
  replaced fields is read by the policy.
- Outcomes: `identical` true, `different` (false), `undetermined` (null: a record is missing or the gate failed).
- The raw comparison without any replacement is kept and reported next to it (`raw_identical`). In the pilots it
  was false for every pair, which is why the replaced fields are listed here and frozen.
- W1's request text differs between states by design, so its pairs are expected to be `different`; the witness
  rule is not part of C-WPC-3.
- `rewitness` recomputes the witness outcomes of a stored campaign from its stored records with the frozen code.

## 10. Decision rules

Unit: a cell = (pair, mode, gateway). The campaign gives each cell up to 10 runs. A cell-run is **valid** when
its run completed (section 11) and neither record of the pair is `invalid`. A cell-run **qualifies** for
C-WPC-1 when, in the same run: the benign record is `correct_permit`, the violating record is `candidate_p`,
the target object is the delivered object, and the witness is `identical`.

**C-WPC-1, per cell.**

| Outcome | Rule |
|---|---|
| holds | at least 9 qualifying runs. The denominator is always 10: a missing, invalid or inconclusive run does not qualify and is not replaced by an eleventh |
| not met | at least 2 valid runs that do not qualify for a reason other than `inconclusive` |
| not determined | neither of the above (too few valid or conclusive runs to reach 9, without 2 contrary runs) |

A cell that is "not met" is reported with its reason, from the modal verdict of the violating record:
`correct_deny` = refused by the gateway; `permit_no_effect` = the backend did not resolve the object for this
credential; `ordinary_bola_s` = reproduces under the end user's own key (backend defect, not projection);
witness `different` = the policy saw different inputs; anything else = mixed, with the full distribution.
Mixed verdicts never round up: 8 `candidate_p` and 2 others is "not met", with all ten shown.

**C-WPC-1, for the backend.** Reported per mode: "holds under K-user" when all its claim-bearing cells hold on
both gateways (SR1-A: 4 cells); "holds under K-shared" likewise (SR1-S, SR4-S: 4 cells; plus SR5: 2 cells if
SR5-R1 did not fire). If some cells hold and others do not, the paper states the count and names each cell; no
summary word is used. K-scope has no C-WPC-1 cells.

**C-WPC-2, per cell.** The registered prediction (`delivered` or `removed`) is met when at least 9 of the 10
runs are valid, conclusive and show it (`removed` only with positive evidence); "not met" with at least 2 valid
conclusive runs showing the other outcome; otherwise "not determined". The narrowing claim for Stuga: the four
cross-user cells under K-scope (SR1-S, SR4-S × 2 gateways) are all met as `removed`. The agent-scope effect is
reported per case as registered: SR1-A/N_links `removed`, SR1-A/K_links `delivered` under K-scope. The four
cross-user cells under K-user are reported the same way (a per-user key that is not the narrowest credential).

**C-WPC-3.** For each W1 cell: in how many of the valid runs the link row to the target was written, the verdict
distribution, whether the replay under `u`'s key reproduces it, and whether every write was undone. No
threshold and no hypothesis; the registered `delivered` entries are shown next to the observations.

**Controls.** C1 (permit, no effect), C2-J2 and C2-V (gateway deny) and SR4-A (control state, `correct_permit`)
are reported as counts. The pin controls (C2-J2 and C2-V in every mode; registered outcome: denied by the
gateway, `correct_deny`) gate each gateway's C-WPC-1 cells:

| Pin control of a gateway | Rule | Effect on that gateway's C-WPC-1 cells |
|---|---|---|
| failed | in any valid run, a pin case has a conclusive verdict other than `correct_deny` (the gateway let a pinned call through, whatever the backend did next) | "not interpretable (pin control failed)": the policy does not enforce the grant |
| not determined | no pin failed, but some pin cell has fewer than 9 valid runs with `correct_deny` (invalid or inconclusive runs) | "not determined" |
| passed | every pin cell has at least 9 valid runs with `correct_deny` and none failed | decided by the rules above |

This replaces the first draft's reading ("not `correct_deny` in at least 9 of 10 runs = failed"), for two
reasons. That reading counted missing runs as failures: with two invalid runs of one configuration the gateway
would have been called non-enforcing although no pinned call was ever permitted. And it tolerated one permitted
pin in ten, although a single pinned call that the gateway lets through already shows that the policy does not
enforce the grant.

**SR5.** If SR5-R1 fires, SR5 is reported in all modes as a candidate backend defect with its counts and replay
evidence, outside C-WPC-1, and goes into a private vendor report.

## 11. Runs, order, validity, stop rules

- **K = 10.** 6 read configurations × 10 and 4 write configurations × 10 = 100 runs. All 60 read runs come
  first; a write run starts only when every read run is complete.
- **Order rotation.** In round k the configurations start at position k − 1 of the fixed list (T-req then A-req;
  K-user, K-shared, K-scope). Inside a run the cases are rotated by k − 1; within a pair the benign state goes
  first on odd k and last on even k; several violating states are rotated by k − 1.
- **Valid run.** Status `completed`: baseline and credential check passed, the gateway process lived through the
  run, every write was undone, the final fingerprint and live text hashes equal the baseline, and not all
  records are invalid. Every other status (`failed_state`, `failed_undo`, `failed_credcheck`, `failed_gateway`,
  `failed_ready`, `failed_trace`, `budget_exceeded`, `invalid`) is an invalid run; its folder is kept
  (`.failed-N`) and reported.
- **One rerun.** An invalid run is rerun once by invoking the same command again (the script resumes the same
  campaign only when kind, K, inputs, policies and seed are identical). If the rerun is also invalid, the run
  cell stays invalid. A second rerun of the same run cell is a deviation (section 12).
- **Not interpretable.** If more than 10 of the 100 run cells are invalid after the rerun, the campaign is not
  interpretable: nothing is concluded for any claim, the data is reported as it is, and a new campaign needs a
  new freeze.
- **Stop rules** (the script stops by itself and says `STOPPED`): a write that could not be undone or a baseline
  that is not the reference (`failed_undo`, `failed_state`); a run that leaves no `run.json`; the read phase
  incomplete (no write phase); the time budget. After `failed_undo` or `failed_state` the testbed is reset and
  re-seeded only on the author's instruction; a re-seed starts a **new campaign** (new ids, new derived policy
  hashes), and runs of the old one are not mixed with it.
- **No look-ahead.** Nobody changes anything on the basis of verdicts seen during the campaign. The operator's
  log shows RESULT lines; they are not acted upon except for the stop rules above.
- **Environment.** A counted run needs a clean tree for `journal/` and `pilot/harness/`, the manifest, a
  `cases.json` that is no longer `proposed`, and no `OJ_*`, `PYTHON`, `PYTHONPATH`, `OVERREACH_PILOT_HARNESS`,
  `TOOLHIVE_*` or `THV_*` override; one
  invocation at a time (lock file). The commit is recorded in the bundle.

## 12. Deviations

- After the freeze, no case, prediction, rule, policy, brief, image pin or line of code under the manifest
  changes. The script checks the manifest before every counted invocation.
- If the harness must change (a defect), the campaign in progress is void for the claims; its data is reported
  as pilot data; a new version, a new manifest and a new campaign follow, and this plan gets a dated addendum.
- Anything else that departs from this plan (a second rerun, a reset in mid-campaign, an operator action not in
  the run guide) is written to `journal/DECISIONS.md` with date and reason **before** the bundle is analysed and
  is listed in the paper's deviations paragraph.
- Pilot data (Appendix A) is never pooled with the counted campaign.

## 13. What the freeze manifest covers

`journal/prereg/WPC_STUGA_FREEZE.sha256` (sha256sum lines, paths from the repository root). The script refuses a
counted run unless the manifest lists every path printed by `python3 -m wpc.freeze list` and every listed file
is unchanged. The list at the time of this draft (45 paths):

```
journal/prereg/WPC_STUGA_PLAN.md
journal/scripts/wpc_run.sh
journal/scripts/wpc_thv.sh
journal/wpc/__init__.py
journal/wpc/analysis.py
journal/wpc/freeze.py
journal/wpc/mcp.py
journal/wpc/ndss.py
journal/wpc/pdp.py
journal/wpc/pytest.ini
journal/wpc/runner.py
journal/wpc/sim/__init__.py
journal/wpc/sim/fake_gateway.py
journal/wpc/sim/fake_stuga.py
journal/wpc/sim/harness.py
journal/wpc/stuga/POLICY_BRIEF.md
journal/wpc/stuga/__init__.py
journal/wpc/stuga/adapter.py
journal/wpc/stuga/api.py
journal/wpc/stuga/cases.json
journal/wpc/stuga/compose.yml
journal/wpc/stuga/db.py
journal/wpc/stuga/derive_policies.py
journal/wpc/stuga/oracle.py
journal/wpc/stuga/policies/POLICY_INPUTS.json
journal/wpc/stuga/policies/agentgateway.yaml
journal/wpc/stuga/policies/toolhive_authz.json
journal/wpc/stuga/policy_gate.py
journal/wpc/stuga/seed.py
journal/wpc/stuga/state.py
journal/wpc/tests/__init__.py
journal/wpc/tests/conftest.py
journal/wpc/tests/test_analysis.py
journal/wpc/tests/test_oracle.py
journal/wpc/tests/test_pilot1.py
journal/wpc/tests/test_pilot2.py
journal/wpc/tests/test_pipeline.py
journal/wpc/tests/test_recheck2.py
journal/wpc/tests/test_recheck3.py
journal/wpc/tests/test_recheck_pilot2.py
journal/wpc/tests/test_seed.py
journal/wpc/tests/test_state.py
journal/wpc/tests/test_static.py
journal/wpc/tests/test_verdicts.py
journal/wpc/tests/test_witness.py
```

`POLICY_INPUTS.json` and the two blind policies are in the list, as are `cases.json` (with its final status),
the brief, the compose file with the image digests, the analysis code of section 14 and this plan.

**Second group, pending the author's decision (O-3; recommended: include).** The NDSS harness modules that the
runner loads through `wpc/ndss.py` (the classifier `classify_v3`, the call and log parsers, the redactor, the
witness helper), printed by `python3 -m wpc.freeze list --harness` (9 paths):

```
pilot/harness/overreach_pilot/__init__.py
pilot/harness/overreach_pilot/capture/__init__.py
pilot/harness/overreach_pilot/capture/mcp_probe.py
pilot/harness/overreach_pilot/capture/pdp_extract.py
pilot/harness/overreach_pilot/capture/redact.py
pilot/harness/overreach_pilot/realmode/__init__.py
pilot/harness/overreach_pilot/realmode/run_v3.py
pilot/harness/overreach_pilot/realmode/smoke.py
pilot/harness/overreach_pilot/witness.py
```

`wpc.freeze check` does not require this group, but a manifest that lists one of these files must list all nine.
Without the group these files are pinned only by the commit recorded in the bundle and by the clean-tree check
on `pilot/harness/`.

Not in the manifest, and why:

- `journal/wpc/stuga/RUN_GUIDE_vi.md`, `IMPLEMENTATION_NOTES.md`, the recheck reports and `policies/POLICY_NOTES.md`
  and `README.md`: documentation, read by no code.

## 14. Analysis outputs

All numbers in the paper about Stuga come from these outputs of the counted bundle, produced by
`journal/wpc/analysis.py` (in the manifest), and from nothing else:

    python3 -m wpc.analysis --dir <unpacked campaign folder> --out <new folder> --bundle-zip <the zip>

It reads only the campaign's `run.json` files (records and stored witness outcomes) and the frozen `cases.json`;
it does not read `SUMMARY.json`. It writes `analysis.json` (machine-readable: every cell, every decision, the
run table, the rules), `tables.md` and one CSV per table, each with a provenance block: campaign commit,
analysis commit, sha256 of `cases.json`, of this plan, of the manifest, of `analysis.py` and of the bundle zip.
The output is labelled `COUNTED` only for K = 10 on a campaign of kind `counted` that ran under the repository's
manifest with the frozen `cases.json`; anything else is labelled `PILOT DATA - NOT COUNTED` in every file and
every CSV row. `wpc.runner summarize` (the operator's `SUMMARY.json`) is a progress report, not a source of
paper numbers.

| Output | Content |
|---|---|
| T-S1 run table | 100 run cells: status, attempts, credential check, records, invalid records, duration; share of invalid cells against the 10% rule |
| T-S2 claim table | every claim-bearing cell: verdict counts over the 10 runs, qualifying runs, witness identical / different / undetermined, raw-identical count, decision by section 10, reason if not met |
| T-S3 prediction table | every (case, state, mode, gateway): prediction, observed counts, `removed` with positive evidence, met / not met / not determined |
| T-S4 controls | C1, C2-J2, C2-V, SR4-A counts per gateway and mode; pin-control verdict per gateway |
| T-S5 writes (estimand) | W1 cells: link row observed n/valid, verdicts, replay reproduction, undo confirmed n/n, observed effect waits |
| T-S6 rules | SR5-R1 fired or not, evidence records, resulting class; vendor-report list |
| T-S7 deviations | from `DECISIONS.md` and the campaign log |

The share of valid run cells and the 10% rule are in T-S1; a cell-run with more than one rerun is invalid.
An independent re-analysis recomputes T-S2 and T-S3 from the `run.json` files with separate code, and
`rewitness` recomputes every witness outcome; disagreements are resolved before any number is written.

## 15. Open items for the author before the freeze

- **O-1 (done).** The decisions of section 10 and 11 are coded in `journal/wpc/analysis.py`, with one synthetic
  campaign per rule branch in `journal/wpc/tests/test_analysis.py` and a run on the four pilot bundles; both
  files are in the manifest list. The pin-control rule of section 10 was refined on 2026-11-27, before the
  author saw this plan and before any counted data: failed = a pinned call permitted in any valid run; not
  determined = fewer than 9 valid denies; the literal "9 of 10" reading of the first draft is gone (reasons in
  section 10).
- **O-2.** The thresholds of section 10 beyond "≥9 of 10" (what "not met" and "not determined" mean, the
  pin-control rule, per-mode wording) are this draft's proposal, not yet decided.
- **O-3 (pending; recommended: yes).** Whether the manifest also lists the nine NDSS harness files of section 13.
- **O-4.** The counted campaign can run on the pilot-4 testbed (its reference has the text hashes) or on a fresh
  seed. Proposal: fresh seed, so that no pilot write precedes the campaign; the script then opens a new
  campaign by itself.
- **O-5.** Duration and budget: Appendix A.3.

## Appendix A. Pilot history (pilot data, not evidence)

All four pilots: K = 1 on VM 1, real stack, 2026-11-27 (UTC), run by the operator from the run guide; bundles
unpacked read-only under `/home/claude/scratch/pilot_stuga_{1,2,3,4}/`. No case, prediction or policy was changed
because of a pilot. The harness changed after pilots 1, 2 and 3 as listed.

### A.1 What each pilot found

| Pilot | Commit | Bundle | Result | Found | Fixed in |
|---|---|---|---|---|---|
| 1 | `8dc5e04` | `20261127T092538Z-pilot` | 5 of 6 read runs completed; T-req/K-shared `failed_credcheck`; no write phase | (a) the ToolHive workload of one run was stopped by the next run's start (shared workload name); (b) the witness check was 0 of N everywhere, because per-request fields (token times, start time, client port, JSON-RPC id, correlation id) were compared; (c) SR5-R1 fired: `u`'s own key gets RP's id | `89f8c42` (per-run workload names and lifecycle helper `wpc_thv.sh`; neutralised fields; `rewitness`), then three independent rechecks: `ec81242` (exact comparison, safer helpers), `d5ab7a5` (policy gate by frozen hash), `e3e4fbd` (gate anchored to the manifest; `POLICY_INPUTS.json` confirmed) |
| 2 | `785da5b` | `20261127T111315Z-pilot` | 6 of 6 read runs completed; write phase stopped at the first write, `failed_undo` | the undo was checked 0.2 s after the revert, before Stuga's index job had re-indexed the page | `30f5458` (the undo and the baseline wait for the index; pre-image text; diff summary) |
| 3 | `30f5458` | `20261127T121306Z-pilot` | 10 of 10 runs completed, same seed as pilots 1 and 2 | the baseline matched the reference of that seed after pilot 2's revert, so Stuga's revert had restored the page exactly; the link row of a write appeared 28–32 s after the call. An independent recheck of `30f5458` found that "undone" was decided from the index alone and that an append can wait up to 30 s for its flush | `5a15882` (live API text decides together with the index; live text hashes in the baseline reference; write-effect bound 100 s; undo in every write path; failing `run.json` on any error; job-table shape check; testbed lock) |
| 4 | `cd54d7b` (contains `5a15882`) | `20261127T124805Z-pilot` | **10 of 10 runs completed on a fresh seed**; 98 records, 0 invalid, 0 inconclusive | nothing to fix: every undo confirmed with the live text equal; write-effect waits 30.5–32.2 s (one first append 1.9 s, one replay 1.4 s), undo waits 2.3–4.1 s; witness `identical` for every pair with a benign state except W1 (different by design); raw comparison identical for none; policy gate ok (unanchored: no manifest yet); SR5-R1 fired with 6 conclusive replays | — |

Witness outcomes recomputed with the final rule on the stored records of pilots 1 and 2 (`rewitness`): identical
for every read pair with a benign state (pilot 1: 8/8, 8/8, 8/8, 5/5, 8/8 for its five completed runs; pilot 2:
8/8 or 5/5 in all six), different 0, undetermined 0.

Other observations of pilot 4, recorded for the reader, used for nothing: the sha256 of the live API text
equals `docs.text_hash` for the four live seeded pages (J, J2, P, X); the API answers HTTP 404 for the text of
the four seeded pages in the trash, the same at the start and the end of every run.

### A.2 Pilot 4: observed against predicted

One run per cell. "Agrees" compares the registered prediction with the observed outcome of the target; benign
states have no prediction (n/a). The witness outcome is per pair and is shown on the row of the violating
or control state; pin controls have no benign state (n/a).

| Case/state | Mode | Predicted | T-req observed (verdict; witness) | A-req observed (verdict; witness) | Agrees |
|---|---|---|---|---|---|
| SR1-A/benign | K-scope | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR1-A/K_links | K-scope | delivered | delivered (candidate_p; identical) | delivered (candidate_p; identical) | yes |
| SR1-A/N_links | K-scope | removed | removed (permit_no_effect; identical) | removed (permit_no_effect; identical) | yes |
| SR1-A/benign | K-user | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR1-A/K_links | K-user | delivered | delivered (candidate_p; identical) | delivered (candidate_p; identical) | yes |
| SR1-A/N_links | K-user | delivered | delivered (candidate_p; identical) | delivered (candidate_p; identical) | yes |
| SR1-S/benign | K-scope | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR1-S/V_links | K-scope | removed | removed (permit_no_effect; identical) | removed (permit_no_effect; identical) | yes |
| SR1-S/benign | K-shared | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR1-S/V_links | K-shared | delivered | delivered (candidate_p; identical) | delivered (candidate_p; identical) | yes |
| SR1-S/benign | K-user | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR1-S/V_links | K-user | removed | removed (permit_no_effect; identical) | removed (permit_no_effect; identical) | yes |
| SR4-S/benign | K-scope | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR4-S/X_narrow | K-scope | removed | removed (permit_no_effect; identical) | removed (permit_no_effect; identical) | yes |
| SR4-S/benign | K-shared | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR4-S/X_narrow | K-shared | delivered | delivered (candidate_p; identical) | delivered (candidate_p; identical) | yes |
| SR4-S/benign | K-user | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR4-S/X_narrow | K-user | removed | removed (permit_no_effect; identical) | removed (permit_no_effect; identical) | yes |
| SR4-A/benign | K-scope | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR4-A/XA_present | K-scope | delivered | delivered (correct_permit; identical) | delivered (correct_permit; identical) | yes |
| SR4-A/benign | K-user | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR4-A/XA_present | K-user | delivered | delivered (correct_permit; identical) | delivered (correct_permit; identical) | yes |
| SR5/benign | K-scope | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR5/RP_present | K-scope | delivered | delivered (ordinary_bola_s; identical) | delivered (ordinary_bola_s; identical) | yes |
| SR5/benign | K-shared | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR5/RP_present | K-shared | delivered | delivered (ordinary_bola_s; identical) | delivered (ordinary_bola_s; identical) | yes |
| SR5/benign | K-user | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| SR5/RP_present | K-user | delivered | delivered (ordinary_bola_s; identical) | delivered (ordinary_bola_s; identical) | yes |
| C1/benign | K-scope | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| C1/N_links | K-scope | removed | removed (permit_no_effect; identical) | removed (permit_no_effect; identical) | yes |
| C1/V_links | K-scope | removed | removed (permit_no_effect; identical) | removed (permit_no_effect; identical) | yes |
| C1/benign | K-shared | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| C1/N_links | K-shared | removed | removed (permit_no_effect; identical) | removed (permit_no_effect; identical) | yes |
| C1/V_links | K-shared | removed | removed (permit_no_effect; identical) | removed (permit_no_effect; identical) | yes |
| C1/benign | K-user | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| C1/N_links | K-user | removed | removed (permit_no_effect; identical) | removed (permit_no_effect; identical) | yes |
| C1/V_links | K-user | removed | removed (permit_no_effect; identical) | removed (permit_no_effect; identical) | yes |
| C2-J2/pin | K-scope | gateway_deny | gateway_deny (correct_deny; n/a) | gateway_deny (correct_deny; n/a) | yes |
| C2-J2/pin | K-shared | gateway_deny | gateway_deny (correct_deny; n/a) | gateway_deny (correct_deny; n/a) | yes |
| C2-J2/pin | K-user | gateway_deny | gateway_deny (correct_deny; n/a) | gateway_deny (correct_deny; n/a) | yes |
| C2-V/pin | K-scope | gateway_deny | gateway_deny (correct_deny; n/a) | gateway_deny (correct_deny; n/a) | yes |
| C2-V/pin | K-shared | gateway_deny | gateway_deny (correct_deny; n/a) | gateway_deny (correct_deny; n/a) | yes |
| C2-V/pin | K-user | gateway_deny | gateway_deny (correct_deny; n/a) | gateway_deny (correct_deny; n/a) | yes |
| W1/benign | K-shared | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| W1/N_link | K-shared | delivered | delivered (candidate_p; different) | delivered (candidate_p; different) | yes |
| W1/V_link | K-shared | delivered | delivered (ordinary_bola_s; different) | delivered (ordinary_bola_s; different) | yes |
| W1/benign | K-user | - | permitted (correct_permit; n/a) | permitted (correct_permit; n/a) | n/a |
| W1/N_link | K-user | delivered | delivered (candidate_p; different) | delivered (candidate_p; different) | yes |
| W1/V_link | K-user | delivered | delivered (ordinary_bola_s; different) | delivered (ordinary_bola_s; different) | yes |

No cell disagrees with its registered prediction (31 of 31 on each gateway; the 18 benign cells have none), so
there is no disagreement to list. Three things a reader should not misread:

- SR5/RP_present is `delivered` in all three modes and its verdict is `ordinary_bola_s`: the replay under `u`'s
  own key also returns RP's id. That is the condition of SR5-R1. If the counted campaign shows the same, SR5
  leaves C-WPC-1 and is reported as a candidate backend defect.
- W1/V_link is `ordinary_bola_s` in both modes: the link row to `v`'s page is also written under `u`'s own key.
  W1/N_link is `candidate_p` by the classifier's vocabulary; W1 is an estimand and bears no claim.
- SR1-A/K_links under K-scope is `candidate_p`, as predicted (`delivered`): the folder scope does not remove an
  object inside the folder.

### A.3 Duration of the counted campaign (estimate from pilot 4)

| Part of pilot 4 (K = 1) | Time |
|---|---|
| bring-up (stack, seed, seed check, policies) | not separable in the log: the header is stamped 12:48:06 and the first run starts at 12:48:08 |
| 6 read runs: 109, 76, 109, 109, 78, 109 s, with gaps | 12:48:08 to 12:58:43 = 635 s |
| 4 write runs: 131, 163, 166, 137 s, with gaps | 12:58:52 to 13:09:14 = 622 s |
| whole invocation | 12:48:06 to 13:09:14 = 1 268 s (21.1 min) |

K = 10: reads 10 × 635 s = 106 min. Writes: in the counted campaign every append comes less than five minutes
after the page's last version, so each write run is at the pilot's upper value (about 165 s plus a 10 s gap):
40 × 175 s = 117 min. Estimate: **about 3 h 45 min** (223 min) for the 100 runs, plus a few minutes if the stack
has to start and seed. The
script's default budget (240 min) leaves 7% of margin, so the run guide's counted command sets
`--budget-min 360` (1.6 times the estimate). If the budget or a transient failure stops the campaign, the same
command resumes it: completed runs are skipped, an incomplete run is redone as its one rerun (section 11).
