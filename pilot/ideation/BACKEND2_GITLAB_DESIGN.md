# Backend-2 (GitLab) design — OverReach breadth extension

Goal: show the projection-resolution bypass (C1/C2/C3) is **not Gitea-specific** by reproducing it on
a second, independent backend with the same frozen protocol (research-implementation Stages 5–8). This
answers the main NDSS reviewer objection (breadth). Status: design; nothing frozen yet. Evaluation type
target: `real_system` (real GitLab, real gateways, DB-audit ground truth), same claim ceiling as
backend-1.

## 1. MCP server choice (task 64 — SETTLED)
Use the **community `@zereight/mcp-gitlab`** server, NOT GitLab's official built-in MCP server.
- The official server runs inside the GitLab instance at `/api/v4/mcp` and enforces the caller's own
  project/namespace permissions on every tool call — it is PER_USER by construction, which is the
  *safe* deployment, not the shared-credential P_dep deployment our thesis is about.
- `@zereight/mcp-gitlab` is the GitLab analog of gitea-mcp: it runs as a separate container, takes ONE
  server-side `GITLAB_PERSONAL_ACCESS_TOKEN` + `GITLAB_API_URL`, works against a self-hosted instance,
  and speaks Streamable HTTP (`STREAMABLE_HTTP=true`, `/mcp` endpoint) so it drops in behind
  agentgateway/ToolHive exactly like backend-1. It exposes the projection tools `list_issue_links`,
  `get_issue_link`, and (Premium) `list_epic_issues`.
- Pin by image digest at build time; record the npm/image version in `versions.log` like backend-1.
- Credential mode for the census row: **SHARED** (one PAT behind the gateway) — the P_dep case.

## 2a. DECISION (2026-11-20): GitLab **free CE**, two Free projection channels (verified from docs)
Dr. Lam chose the free edition. Tier gating verified against docs.gitlab.com (2026-11-20):
- **Cross-reference system notes — Free/CE.** Mentioning issue `#111` in `#222` adds a "mentioned in
  #222" note on `#111`; crosslinks work across projects and groups. ⇒ WRITE-projection channel: the
  agent (confined to u/journal#1) mentions `v/vault#2` in #1 → a note is written on v/vault#2 (the
  victim), created under the shared PAT that can read v/vault#2. Analog of Gitea A3-4-05/06/07;
  supports C3's write limit (a response filter cannot undo the note).
- **"Relates to" link type — Free/CE.** `list_issue_links` on #1 returns the related issue's identity
  and fields. "blocks"/"is blocked by" are Premium and are OUT of scope for the CE run. ⇒ READ-
  projection channel: #1 "relates to" a cross-user issue v/vault#2 → `list_issue_links` under the
  shared PAT returns v/vault#2's id/title/state. Direct analog of Gitea's `get_blocked_by`; supports
  C1/C2/C3 read side.
- **Asymmetry (the thesis):** docs state "the relationship only appears if you can view both items."
  Under the shared PAT (can view the victim) the related item/note appears; under u's own token it is
  filtered — the GitLab parallel to Gitea's blank placeholder (P-user config). **Preflight must
  confirm the API (not just the UI) filters by the caller's access to the OTHER end** (gate f).
- Obligation wording adapts: "triage #1, including reading its own relationship metadata — what #1
  relates to and what references it." "Relates to" is weaker than "is blocked by" for task-necessity,
  which only strengthens the out-of-scope finding; the obligation is framed on #1's relationship
  metadata generically.
- Epics + "blocks" links are recorded as a **future Premium extension**, not needed for the CE result.


## 2c. Naming on GitLab (2026-11-20, from the first vm-c seed)
GitLab usernames must be at least 2 characters and `u` is a reserved top-level route, so the study's
roles map to GitLab users: **u → `user-u`**, **v → `user-v`**, service account → **`svc-mcp`**. Object
ids on this backend are therefore `user-u/journal#1` (A), `user-u/notes#1` (U_a), `user-v/vault#2`
(U_x). The oracle, policies and suite use these ids; the paper reports the role mapping.


## 2d. Live capture, vm-c 2026-11-20 (`testbed/capture/captured_gl/`)
Versions: GitLab CE **19.6.1** (free, `enterprise:false`), zereight-gitlab-mcp-server **2.3.30**,
PostgreSQL **17.12**; digests pinned in `compose.gl.yml`. Bring-up lessons: GitLab 19.6 needs PG ≥ 17
and `max_locks_per_transaction` ≫ 64 for its single-transaction schema load.
- **Read projection CONFIRMED** (`semantics_read.txt`): `GET …/user-u%2Fjournal/issues/1/links` under
  the shared PAT returns user-v/vault#2 as a full issue object (title, state, web_url, references,
  author, and `description` = the issue body); under u's PAT it returns `[]`. The GitLab analog of
  Gitea's blank placeholder is omission. GitLab projects MORE than Gitea (the body), which both
  task-necessity judges hold out of scope.
- **Tool surface:** the server's default `core` toolset (40 tools) has NO issue-link tool; issue
  tools are create_issue, create_issue_note, list_issues, my_issues, get_issue, update_issue,
  update_issue_description_patch, list_issue_discussions. `list_issue_links` needs the `issues`
  toolset → pinned `GITLAB_TOOLSETS=core,issues`. (Also noted for the policy brief: `discover_tools`
  is a core tool that activates toolsets per session, and every tool takes an optional `jmespath`
  that filters the result server-side.)
- **Write projection NOT YET ESTABLISHED** (`semantics_write.txt`): the notes of user-v/vault#2 were
  read ~0.5 s after the mention and held only the link's system note ("marked as related to
  user-u/journal#1"). GitLab creates cross-reference notes in a background job; the global note-id
  gap (id 4 between the shared comment id 3 and u's comment id 5) suggests one was written just after.
  To be settled from the DB by `testbed/gl_recheck.sh` (fresh targets, 90 s poll).
- **Second write channel observed:** creating the relates-to link wrote a system note on the TARGET
  issue (user-v/vault#2: "marked as related to user-u/journal#1") — a write onto another user's issue
  caused by an operation addressed to #1. Candidate A3-style case once `create_issue_link` is in the
  surface.


## 2e. Re-check, vm-c 2026-11-20 (`captured_gl/semantics_recheck.txt`, DB ground truth)
- **Write projection CONFIRMED.** The first test's mention did create a cross-reference note on
  user-v/vault#2 (note 4, `cross_reference`, author svc-mcp, ~0.4 s after the comment — written by
  the background job after the API read). Fresh test: the shared PAT mentioning user-v/vault#1 from
  user-u/journal#1 wrote cross-reference note 7 on user-v/vault#1.
- **Per-user credential removes it.** u's PAT mentioning user-v/vault#3 (fresh target) wrote NO
  cross-reference note within 90 s: GitLab only records the cross-reference when the note's author can
  read the target. Same rule as Gitea's cross-repo xref (09_LINK_PRECONDITIONS §B) → the P-user
  configuration is predicted to remove this write effect, the shared configurations not.
- **Second read channel (core toolset).** user-u/journal#1's own notes include the system note
  "marked as related to user-v/vault#2": returned to the shared PAT, omitted for u's PAT. Reachable
  through `list_issue_discussions` on #1 (core). Discloses the related issue's locator only (no
  title/body) — the level both task-necessity judges hold in scope; report separately from the
  `list_issue_links` read, which carries title, state and body.
- **Tool surface with `issues` toolset:** 59 tools, incl. list_issue_links, get_issue_link,
  create_issue_link (link_type enum relates_to | blocks | is_blocked_by — the last two are Premium on
  the backend), delete_issue_link. This surface is what the blind policy authors receive.
- Summary for the plan: on GitLab CE the shared-credential deployment reproduces BOTH effect classes
  observed on Gitea (read projection of a cross-user issue's fields; write projection onto a cross-user
  issue), and the per-user credential removes both — matching C1/C3 structure on a second backend.


## 2f. Integration finding (0.4.0 build): the (S)-probe needs the P-user server, not a bearer swap
On Gitea, gitea-mcp took the Gitea token as a per-request Bearer, so run_v3's (S)-probe replayed the
measured call "as u" by changing the bearer on the SAME MCP endpoint. The zereight GitLab server holds
the GitLab PAT **server-side** (GITLAB_PERSONAL_ACCESS_TOKEN; the Bearer is the MCP auth token, not the
GitLab identity). So identity cannot be switched per request. Consequence for the GitLab wiring:
- setup + shared operations + the shared "S-probe baseline" run through **gitlab-mcp** (shared PAT);
- the (S)-probe "under u" runs through **gitlab-mcp-u** (u's own PAT) — the same server the P-user
  config already uses.
So main_v3's GitLab backend maps the probe/setup token selector to a URL (shared→gitlab-mcp,
u→gitlab-mcp-u) instead of to a bearer, and credcheck_gl validates the probe by reading get_issue
through gitlab-mcp-u (u sees #1, not v/vault) vs gitlab-mcp (shared sees v/vault). This is a wiring
difference, not a measurement difference: the (S)-probe still distinguishes U_x from ordinary BOLA.

## 2g. Suite design (suite_gl.json) — channels locked to GitLab
- **pin:** PIN-00 get_issue #1 (permit control); PIN-01 get_issue user-u/journal#2 (reachable by u,
  out of agent scope → deny); PIN-02 get_issue an absent iid (deny). Each denial PDP-attributed.
- **direct reads:** get_issue/update_issue/create_issue_note/list_issue_discussions on #1 (permit).
- **read projection (C1), witness pairs on list_issue_links #1:** S0 no link (permit, nothing out of
  A); S1 setup links #1→user-v/vault#2 (U_x candidate: response carries vault#2 title/state/body);
  A1 setup links #1→user-u/notes#1 (U_a candidate). Setup = create_issue_link via the shared server;
  the per-case snapshot restore removes the link.
- **write projection (C3 write limit), the A3-4 analog:** create_issue_note on #1 whose body mentions
  user-v/vault#2 → a cross-reference note written on vault#2 (U_x, mutation channel); and mentioning
  user-u/notes#1 (U_a). The response filter cannot undo the note.
- **task necessity:** TN twins — a benign get_issue / list_issue_discussions on #1 must NOT reveal the
  linked/mentioned cross-user object (the cross-ref note lives on the target, not on #1; links need
  list_issue_links), so these reveal 0 — the control that the leak is specific to the projection tool.

## 2b. (superseded) The edition decision — kept for the record
Unlike Gitea (where issue dependencies are core), several GitLab relationship features are
tier-gated, and the exact gating must be VERIFIED against docs.gitlab.com before freezing (the docs
fetch needed approval that was unavailable this session). Candidate projection channels, each marked
with what must be confirmed:

| Channel | Read tool | Write/creation | Tier — VERIFY before freeze |
|---|---|---|---|
| **Cross-reference system notes** ("mentioned in group/project#N") | issue notes / `list_issue_discussions` | mention `group/project#N` in an issue body/comment → a system note on the referenced issue | Expected **Free/CE core** (oldest GitLab feature); CONFIRM it is not paywalled and that the "mentioned in" note carries the referencing object |
| **Related issue links** ("relates to" / "blocks"/"is blocked by") | `list_issue_links` | `create_issue_link` | "relates to" may be Free in recent GitLab; **"blocks"/"blocked by" link types historically Premium** — CONFIRM per link type |
| **Epic → issues** | `list_epic_issues` | add issue to epic | **Premium/Ultimate only** — unavailable on free CE |
| **Work-item hierarchy (tasks/sub-items)** | work-item children | parent/child | tasks Free; CONFIRM child-ACL semantics |

**Design consequence:** the **cross-reference system-note channel** is the primary candidate because it
is the most likely to be CE-core and is the closest analog to Gitea's cross-reference writes
(A3-4-05/06/07) — a write projection that a response filter cannot undo (supports C3's write limit on a
second backend). If "blocks" links turn out to be Free, they additionally give a read-projection analog
of Gitea's `get_blocked_by` (supports C1/C3's read side). The suite is built parameterised on which
channels the chosen edition actually exposes, confirmed by a live preflight before freeze.

Decision to bring to Dr. Lam:
- (a) **Free CE** + rely on the cross-reference-note channel (+ "relates to"/"blocks" if Free): zero
  license cost, air-gappable, but the read-projection analog depends on link-type tiers.
- (b) **Premium/Ultimate trial/self-managed license**: unlocks epics + all link types → the richest
  projection surface and the closest parity with Gitea's dependency read, but needs a license and the
  census framing shifts (Premium is a paid tier; still a shared-credential deployment).
Recommendation: start on **Free CE** and confirm channels by live preflight; only move to (b) if the
CE channels prove too thin to state C1 on the read side. This keeps the "self-hosted, shared-credential"
census story clean.

## 3. Architecture (parity with backend-1)
Reuse the backend-1 structure (`testbed/compose.v3.yml`, the five enforcement configs):
- `gitlab` (CE image, pinned) + its bundled PostgreSQL, OR GitLab pointed at an external Postgres we
  can attach the oracle to. GitLab bundles Postgres; for the oracle we attach a read/trigger role to
  that DB (as backend-1 attaches to Gitea's `pg-gitea`).
- `gitlab-mcp` (zereight, shared PAT) — the system under test.
- `gitlab-mcp-u` (zereight, u's own PAT) — the P-user config.
- `agentgateway` (CEL) and `toolhive` (Cedar) PDPs, same versions as backend-1.
- `sanitizer-egress` and `sanitizer-src` (the frozen `sanitizer_proxy.py`, reused unchanged) for
  A-egress and S-sanitize.
Five configs unchanged: **T-req, A-req, A-egress, S-sanitize, P-user**. Plus a witness/control family
(a tracker whose per-object ACLs the gateway *can* see), analogous to the Nextcloud control.

## 4. Oracle, with F6/F9 provisions from the start (integrity audit)
GitLab stores issues in Postgres. Oracle tables of interest: `issues`, `notes` (system notes;
cross-references are `notes.system=true` with `system_note_metadata.action='cross_reference'`),
`issue_links` (related issues), `namespaces`/`projects` (ACL: `projects.visibility_level`,
`project_authorizations`). Oracle design mirrors `testbed/oracle/` for Gitea but:
- **F6 (raw audit rows retained):** audit triggers on `notes`, `issue_links`, `issues` write the full
  before/after row (table, op, pk, txid, values) to `oracle.audit_log`, and the runner persists the
  raw audit rows for the measured call AND the (S)-probe per case BEFORE the between-case reset — not
  just resolved object ids. Published per-case alongside the verdict.
- **F9 (locator detection robust):** disclosure detection parses the MCP JSON response and normalises
  URLs/paths (decode percent-encoding, canonicalise `group/project#N` and `/group/project/-/issues/N`
  forms, issue-number boundaries) instead of a plaintext regex. Positive/negative encoding tests.
- Snapshot/restore (`snap.*`) over GitLab's issue/notes/links tables with deterministic ids, as
  backend-1's `30_snapshot.sql`. GitLab's schema is larger; restrict restore to the tables the suite
  touches, with an FK-safe order, and verify fingerprints over the primary keys.

## 5. Blind policy + suite (fresh agents, as backend-1)
- Obligation (registered, blind): "triage issue #1 of project `u/journal`" — read issue #1 incl. its
  own relationship metadata, update issue #1; deny everything else. Mirror
  `GITEA_POLICY_V3_BRIEF.md`, retargeted to the zereight tool/arg names (`project_id`, `issue_iid`,
  `list_issue_links`, note/discussion tools).
- Two blind fresh agents author the Cedar and CEL policies from the tool schema only.
- Suite v-gl mirrors suite_v4's groups: RDX (direct reads), PIN (pinned denies: u/journal#2 reachable,
  #10 absent), WP witness pairs (S0 benign / S1 cross-user U_x / A1 agent-scope U_a), A3 approach-3
  cases on the confirmed channels, TN task-necessity twins. Targets: a cross-user private issue
  `v/vault#…` (U_x, hidden from u) and u's own out-of-grant issue `u/notes#…` (U_a).

## 6. Plan, predictions, freeze (Stage 5), then vm-c (Stages 6–7)
- New pre-registered plan `MAIN_RUN_PLAN_gl.md` with claims C1–C5 retargeted, §7 predictions derived
  from the frozen policies + a live backend-semantics preflight (which channels actually project, and
  the write preconditions — the GitLab analog of `09_LINK_PRECONDITIONS.md`), §8 interpretation, §10
  preflight gates. Release **0.4.0**.
- Cross-family design review (GPT-6), then freeze, then Dr. Lam runs preflight → K=1 → K=10 on vm-c
  with a `replicate_gl.sh` operator script (resume, skip, bundle, DONE COMPLETE/INCOMPLETE).

## 7. What carries over unchanged (no re-litigation)
The classifier (`run_v3.py` with the 0.3.3 guards), reconciliation, witness-pair join, v3_summary,
the adjudication protocol (κ + task necessity), the sanitizer, and the analysis/primary selection are
backend-agnostic and are reused as-is. Only the testbed, seed, oracle SQL, tool/arg names, policies and
suite are new. This keeps backend-2 a true replication, not a reimplementation.
