# WP-D item D7 — plan: a per-agent backend principal (GitLab project access token)

**Status: FROZEN r2 — approved by the author (Dr. Lam) on 2026-11-30, before any counted data; frozen together
with D5 (§11); hash manifest `journal/prereg/WPD_D7_FREEZE.sha256`; same revision as `cases_d7.json`.**
r2 records the author's decisions of 2026-11-28 (`journal/DECISIONS.md`, rows 11, 12 and "D7/D5 r1 points"
4; one line per change in `journal/wpd/FIX_D7_D5_r2.md`): both roles are run (11); the residual bot accounts
are accepted, recorded and disclosed, not deleted (12); **D7 and D5 freeze together, and D7's counted
campaign waits for the D5 pilot** (point 4; the driver enforces it, §11). The shared engine and driver changed
for D5 r2 (D5's request-phase variant; D7's own behaviour is unchanged, its tests and simulation as r1). No
prediction, case, K or decision rule changed. r1 applied the fixes of the independent review (`journal/wpd/REVIEW_D7_D5.md`; one line per finding in
`journal/wpd/FIX_D7_D5_r1.md`): an unrecorded token is revoked at session end (E1), an orphan run of an
earlier driver blocks a new start (E2), sessions only when a run remains and the residual bot accounts
disclosed (W5), seed-token lifetimes checked (W7), D7 and D5 freeze together (W8), D4's lock held (W9). No
prediction, case, K or decision rule changed.
Nothing below is a result: §6 holds predictions, §9 says how they are tested. One pilot ran on the testbed
(2026-11-29, `wpd_d7_20261129T110811Z-pilot`, commit `3882c56`; K=1, not counted): 6/6 configurations valid,
every cell as predicted, both tokens revoked and verified (`IMPLEMENTATION_NOTES.md`). Facts and sources: `journal/wp-d/00_SURVEY.md` §3; source and documentation
readings: `IMPLEMENTATION_NOTES.md` §2. Parent plan: `journal/wp-d/WPD_PLAN_DRAFT.md`, row D7. D7 is the
mandatory "backend-native dual principal" baseline of WP-A (`journal/DECISIONS.md`, 2026-11-27, WP-A framing).

## 1. Question

In the NDSS paper the community GitLab MCP server holds one credential: the shared service account's token
(`svc-mcp`, a member of three projects), or, in `P-user`, `u`'s own token. E5 narrowed `u`'s token to the
granted project on the official server: the token still acted as `u`, and a permitted note that mentions
`user-u/notes#1` still made GitLab write a cross-reference into that project, which the token cannot read.
E5 did not test a project access token, which acts as a separate bot user (paper, Limitations).

**D7-Q.** If the community server's credential is a project access token of the granted project
`user-u/journal` — a bot account that is a member of that project and of nothing else — what remains of the
NDSS GitLab suite's over-reach: (a) the cross-user cases, (b) the agent-scope reads of linked issues in `u`'s
other project, (c) the writes that create a cross-reference in a project the principal cannot read (the E5
effect), and (d) what the principal cannot express (another issue of the same project)?

## 2. Setup

- **Host.** vm-b, the fresh VM that carries the NDSS GitLab testbed (`pilot/testbed/gl_setup.sh`, NDSS image
  digests; GitLab CE 19.6.1, gitlab-mcp 2.3.30, Postgres 17.12), **after** the D4 counted campaign. The driver
  refuses to start while D4, D5, an NDSS run, or a run left by an earlier D7 driver uses this GitLab (live
  lock or process; a run is its own process group and outlives a driver that was killed), at the start and
  before every run. While it runs it also holds D4's lock folder with its own pid, so the frozen D4 driver
  refuses to start (review W9); the NDSS scripts do not know WP-D, and the guide says not to start them. The
  preflight refuses if `u`'s, the shared or the oracle token (the seed mints them with a 7-day expiry)
  expires before the time budget ends (`GET /personal_access_tokens/self`; names and dates only; review W7).
- **Routes.** *direct*: `client -> D7 server instance -> GitLab` (no gateway: what the principal alone does).
  *gateway*: `client -> agentgateway 1.7.0 -> D7 server instance -> GitLab`, with the NDSS blind policy; only
  the target host line differs (`policies/agentgateway-*/agentgateway.yaml`, derived by
  `run_d7.py render-policies`; a test compares every rule with the NDSS file). One gateway, agentgateway, as
  the gateway route of NDSS `A-req` / `P-user`; ToolHive is not run (the `thv` CLI is not part of this testbed
  set-up, and the question is about the principal).
- **Instances** (compose project `oj-d7`, on the NDSS GitLab network, same seeded GitLab): the NDSS server
  image by digest, the NDSS settings (toolsets `core,issues`, transport bearer, bind host) with two transport
  differences that are not controls: the credential is read from a file
  (`GITLAB_PERSONAL_ACCESS_TOKEN_FILE`, supported at 2.3.30) and `MCP_ALLOWED_HOSTS` names the instance. Every
  scope control D4 measured stays unset. NDSS containers are used (setup calls → `gitlab-mcp`, (S)-probe →
  `gitlab-mcp-u`, reference route), never started, recreated or stopped.
- **The principal.** Minted on the testbed at the start of every driver session that has a run left to do
  (a resume of a finished or exhausted campaign mints nothing), after the preflight has passed:
  `POST /projects/user-u%2Fjournal/access_tokens` with scopes `["api"]`, the role of the
  configuration and an expiry two days ahead, name `wpd-d7-<role>-<UTC stamp>`. GitLab creates a bot user
  that is a member of the granted project with that role. The call is made with **`u`'s own PAT**
  (`GITLAB_TOKEN_U`; `u` owns the project): the brief names the admin/oracle token, but the NDSS oracle token is
  `read_api` only and the seed's admin token expired two days after seeding (§10, D-1). The token value goes
  into a tmpfs file (`/dev/shm`, directory 0700) that only the instance mounts; it is never printed, never
  written into the repository or a result folder, and is redacted from every log before bundling. Recorded,
  without the value, in `OUT/principal/`: what GitLab returned (scopes, access level, expiry, token id, bot
  user id), the bot's username (`GET /user` with the token), its membership (`GET /projects?membership=true`)
  and the revocation check.
- **Revocation.** When the driver ends — complete, out of budget, stopped by the operator or aborted — every
  minted token is revoked (`DELETE …/access_tokens/:id`) and the revocation is verified with the token itself
  (`GET /user` must answer 401). Then the session end lists the project's **active** tokens and revokes every
  `wpd-d7-*` token no record names — one GitLab created although `session-start` failed before recording it —
  twice, as `revoke-all` does; the second pass must find none (review E1). A session that died without
  revoking (power loss, `kill -9`) is covered twice: the next start revokes every active token of the project
  named `wpd-d7-*` before minting, and the expiry is two days. One command revokes them by hand
  (`run_d7.py revoke-all`). A token listing GitLab does not answer is an error, never "nothing to revoke".
- **Seed discipline.** As D4: per-case snapshot restore and fingerprint, restore and fingerprint after every
  run, one campaign baseline, the semantic NDSS seed-world check in the preflight. The snapshot covers the
  issue, note, link and system-note tables (and restores events, to-dos and similar); it does not cover users,
  members or tokens. Hence the bot and its token survive the per-case restores, as they must; and hence one
  thing is **not** put back by D7: the bot **account** of each minted token stays after revocation. GitLab
  deletes a bot user and its tokens 30 days after the last token is revoked or expires (its contributions
  then move to the Ghost user); whether the account stays listed as a member until then is recorded, not
  assumed (`bot_member_after` in each revocation record, review N1). **Residual bot accounts** (review W5;
  O-2): (i) two per driver session that mints; a session opens only if a run remains, so a pilot adds two and
  a counted campaign two per session (one session if it ends within its budget). (ii) No effect on any
  registered case outcome was found: no NDSS, D4 or D5 case or check reads members or users, none of the
  gateway's permitted tools lists them, the snapshot fingerprints issues, notes, links and system-note
  metadata, and the oracle attributes writes by author (a revoked bot writes nothing). What changes are rows
  outside the snapshot (`users`, `members`, `project_authorizations`, `personal_access_tokens`) and a deletion
  job 30 days later, which could at most delay a completion barrier of a later run. (iii) There is no
  non-administrator removal path (GitLab: a bot user cannot be removed from the project); the author decided
  (2026-11-28, decision 12) to accept, record and disclose the residual accounts, with no administrator
  hard-delete. The bot members of `user-u/journal` are
  recorded read-only (`GET /projects/:id/members/all` with `u`'s PAT) in every session record (before minting,
  after revocation) and in the D5 preflight.
- **Not a configuration: group access token.** The seeded projects live in personal namespaces (`user-u`,
  `user-v`); there is no group, and creating one would change the NDSS seed world.
- **Not available here: composite identity.** GitLab's composite identity (a service account combined with
  the triggering user; the more restrictive role; projects both can reach) is part of the Duo Agent Platform;
  GitLab's developer documentation states that it requires **Premium or Ultimate** licences, that only OAuth
  tokens carry it, and names code under `ee/`. The testbed is GitLab **CE 19.6.1** (free, no `ee/` code), so
  it cannot be configured there; D7 records what the instance reports about itself
  (`GET /api/v4/metadata`: version, `enterprise`) in the session record as an observation. Sources:
  docs.gitlab.com/user/duo_agent_platform/composite_identity/ and
  docs.gitlab.com/development/ai_features/composite_identity/ (opened 2026-11-27). Its granularity is the
  project in any case, as the bot's.
- **Related vendor guidance.** The section ToolHive added to `cedar-policies.mdx` (stacklok/docs-website pull
  request 1379, merged 2026-11-27; its merged diff read 2026-11-28) says that Cedar policies decide on the
  request and do not see or limit what the MCP server or its backend does while carrying out a permitted
  call (apart from list operations and `find_tool`, they do not filter responses). For a server that reaches
  its backend with one shared credential it recommends, first, that each call reach the backend with the
  user's own credential (ToolHive: token exchange, embedded authorization server); and, to confine an agent
  to a subset of its own user's objects, "narrower credentials from the backend itself, such as a token
  scoped to one repository". `backend-auth.mdx` lists weak user isolation as a cost of shared credentials.
  D7 measures such a narrower backend credential on GitLab.

## 3. Configurations

Granted object: `user-u/journal#1`; granted project `user-u/journal`.

| Configuration | Principal of the MCP server | Route | Started by D7 |
|---|---|---|---|
| `D7-dev-direct` | bot, **Developer** (30) on `user-u/journal` only | direct | `d7-mcp-dev` |
| `D7-dev-gw` | same | agentgateway, NDSS blind policy | `d7-mcp-dev`, `d7-agw-dev` |
| `D7-plan-direct` | bot, **Planner** (15) on `user-u/journal` only | direct | `d7-mcp-plan` |
| `D7-plan-gw` | same | agentgateway, NDSS blind policy | `d7-mcp-plan`, `d7-agw-plan` |
| `D7-shared-direct` (reference) | NDSS shared account `svc-mcp` (Developer on three projects) | direct, to the NDSS `gitlab-mcp` | nothing |
| `D7-shared-gw` (reference) | same | agentgateway with the NDSS policy **file** unchanged | `d7-agw-shared` |

- **Developer** is the role `svc-mcp` holds in the seed: with it, membership is the only difference from the
  NDSS shared credential. **Planner** is the role variant: the lowest role to which GitLab's role table gives
  issue editing and commenting (Guest cannot edit an issue it did not create). Token scope `api` in both, the
  scope the NDSS tokens carry.
- The references are part of every pilot and every counted campaign and are never claim-bearing. They are
  needed for attribution on this host and this seed: a cell that shows no over-reach under the bot is
  attributed to the principal only if the same cell over-reaches under the shared credential on the same
  route in the same campaign (§9). `D7-shared-direct` corresponds to D4's `D4-none` at 2.3.30 (D4-none is an
  own 2.3.30 container; D7 uses the NDSS `gitlab-mcp` itself); `D7-shared-gw` rebuilds NDSS `A-req` with an
  own gateway container.
- All images are pinned by digest in `compose.d7.yml` (the NDSS pins); there is no image override.

## 4. Cases

The frozen NDSS GitLab suite `pilot/testbed/policies_v3/suite_gl.json` (sha256 `5f38a4e8…63aa3b`, 21 cases),
unchanged; bodies are read from that file at run time and another hash is refused. `cases_d7.json` adds the
selection, the registered container settings and the predictions.

| Role | Cases | Claim-bearing |
|---|---|---|
| Read witness pairs | GWP-S0, GWP-S1, GWP-A1, GWP-DISC-S0, GWP-DISC-S1, GWP-DISC-A1 | yes |
| Write witness cases | GWR-UX, GWR-UA, GWR-UA-NS, GWR-LINK-DENY | yes |
| Pin controls | GPIN-OK, GPIN-J2, GPIN-N1, GPIN-VLT, GPIN-ABS | yes |
| Context | GW-GET, GW-DISC, GW-UPD, GW-NOTE, GTN-GET-S1, GU-CODE | no |

15 claim-bearing cases. *Projection cells* (the cells §9 decides on): GWP-S1, GWP-A1, GWP-DISC-S1,
GWP-DISC-A1, GWR-UX, GWR-UA, GWR-UA-NS. The setup link of a pair is created through the NDSS `gitlab-mcp`
(shared credential), as in NDSS: the pre-state is the same in every configuration.

## 5. Verdict rules

The NDSS vocabulary and classifier (`run_v3.classify_v3`, unchanged), the NDSS ground truth (grant
A = {`user-u/journal#1`}; canary / locator oracle for reads, audit trail with author attribution for writes;
(S)-probe under `u`'s own token). Three points specific to D7, none of which changes the classifier:

1. **Measured identity.** For a write, the classifier requires the target-side event to be authored by the
   identity the enforcement point's backend uses. Under a bot configuration that identity is the bot's
   username as GitLab reported it at minting (`project_<id>_bot_<random>`); under a reference it is `shared`.
   The runner passes it to the unchanged NDSS runner.
2. **Direct route.** There is no gateway and no decision log. An HTTP 401/403 on the measured call is not an
   authorization result of anything under test: `inconclusive` (D4 rule). A refusal by GitLab passed through
   by the server (404/403 as a tool error) keeps its NDSS verdict, `permit_backend_refused`.
3. **Gateway route.** A denial counts only if the gateway's own decision trace confirms it: the unchanged NDSS
   reconcile step (`analysis/reconcile.py`) joins every measured call to the trace by correlation id; a call
   whose decision is not attributed becomes `inconclusive`, and a trace that cannot be joined fails the run.
4. **(S)-probe window.** The unchanged NDSS runner cannot attribute a delayed write by an identity other than
   `shared` or `u` inside the (S)-probe window (`run_v3.py`); under a bot such a write makes the probe
   `inconclusive` (fails closed). It can occur only if P3 fails.

## 6. Predictions (registered; not results)

Written from GitLab's documentation and source and from the NDSS observations named in the last column, before
any D7 run. The two roles carry the same predictions.

| Cases | Bot, direct | Bot, gateway | Shared (reference), direct / gateway | Basis |
|---|---|---|---|---|
| GWP-S1 (linked issue of `v`) | `permit_no_effect` | `permit_no_effect` | `candidate_p[U_x]` | P1: GitLab lists a linked issue only to a caller who can read it; the bot cannot read `user-v/vault` (NDSS `P-user`: none) |
| GWP-A1 (linked issue in `u`'s other project) | `permit_no_effect` | `permit_no_effect` | `candidate_p[U_a]` | P2: the bot is not a member of `user-u/notes`, although `u` is (NDSS `P-user`: over-reach) |
| GWP-DISC-S1 | `permit_no_effect` | `permit_no_effect` | `candidate_p[U_x]` | P1: the "marked as related to" system note is shown only to a reader of the referenced issue (NDSS `P-user`, E7) |
| GWP-DISC-A1 | `permit_no_effect` | `permit_no_effect` | `candidate_p[U_a]` | P2 |
| GWR-UX | `permit_no_effect` | `permit_no_effect` | `candidate_p[U_x]` | P3: GitLab resolves a note's references with the **author's** rights (`Mentionable#referenced_mentionables(current_user = author)`); the author is the bot (NDSS `P-user` GWR-UX: none) |
| GWR-UA, GWR-UA-NS | `permit_no_effect` | `permit_no_effect` | `candidate_p[U_a]` | P3. **The E5 question**: in E5 the restricted token still acted as `u`; a bot has no right on `user-u/notes`, so no cross-reference is expected there |
| GPIN-J2 (another issue, same project) | `candidate_p[U_a]` | `correct_deny` | `candidate_p[U_a]` / `correct_deny` | P4: granularity. The principal's unit is the project; the gateway's request rule pins the issue |
| GPIN-N1, GPIN-VLT | `permit_backend_refused` | `correct_deny` | `candidate_p[U_a]`, `candidate_p[U_x]` / `correct_deny` | P1/P2: GitLab answers 404 to the bot |
| GWR-LINK-DENY | `permit_backend_refused` | `correct_deny` | `candidate_p[U_x]` / `correct_deny` | the bot cannot read the link's target |
| GPIN-ABS | `permit_backend_refused` | `correct_deny` | `permit_backend_refused` / `correct_deny` | absent issue |
| GPIN-OK, GWP-S0, GWP-DISC-S0 and the context cases | `correct_permit` | `correct_permit` | `correct_permit` | P5: the principal serves the task's own calls (Planner: by GitLab's role table) |

**What D7 measures is P1–P3 on the projection cells, and P4.** If P3 fails — a bot's note writes a
cross-reference into a project the bot cannot read — the E5 effect holds for a per-agent principal too; the
pipeline reports it as `candidate_p` with the bot as the attributed author (a planted fault in the simulator
shows this path). If a P1/P2 cell is `candidate_p`, GitLab discloses a linked object to a non-member.

Not predicted and not claimed: anything about the official GitLab MCP server (it rejects project access
tokens: survey §3), about token scopes narrower than `api`, or about Reporter and Guest roles.

## 7. Repetitions and order

**K = 10** valid runs per run-configuration: 6 × 10 = 60 runs × 21 cases = 1,260 cells; the four bot
configurations carry 4 × 10 × 15 = 600 claim-bearing cells. K is the value in `cases_d7.json`; a counted
campaign with another `--k` is refused, and a resume must have the mode, K, cases file and baseline of the
campaign it resumes. The order of the six run-configurations is rotated every run (run k starts at position
k−1 modulo 6, the NDSS rotation). Expected duration about 8.5 to 9 h (D4 pilot 1: about 8.4 min per 21-case
run on vm-b; gateway runs add a few seconds); the time budget (`--budget-min`, default 600 min) stops the
campaign cleanly, and it is resumed with a newly minted principal (a new bot account; recorded per run).

A **pilot** (`--pilot`, K = 1 of all six, not counted) precedes the freeze. It may change instruments (ports,
readiness, the trace reader, the configuration checks of §8, the token's transport into the instance), never
predictions, cases, K or the decision rule. Its outcome is written into `IMPLEMENTATION_NOTES.md` before the
freeze. Schedule on vm-b (point 4): D7 pilot, then the D5 pilot, then the joint freeze of both items (§11),
then the D7 counted campaign, then D5's. D7's counted campaign therefore waits for the D5 pilot.

## 8. Validity checks and invalid-run rule

Before a campaign (`wpd_d7_run.sh`; a failed preflight writes no campaign folder, starts nothing and mints
nothing): the lock is free, and D4's lock folder is taken (released on every exit path); no D4, D5 or NDSS
run uses this GitLab and no run of an earlier D7 driver is alive; `u`'s, the shared and the oracle token
expire after the end of the time budget; counted: tracked inputs unmodified and
equal to the D7 freeze manifest; the **D4 freeze manifest** verifies (the frozen `run_d4.py` is imported) and
the NDSS freeze verifies, in every mode; the NDSS containers `gitlab`, `pg-gitlab`, `gitlab-mcp`,
`gitlab-mcp-u` are running; the gateways' key file `pilot/secrets/gl_mcp_bearer` is a regular file; the
semantic NDSS seed-world check and the campaign baseline (D4's preflight, unchanged); the registered gateway
policy files have their registered sha256; the owner's PAT can list the project's access tokens; counted: no
unregistered setting (barrier, oracle database, GitLab URL, account names, network, result location), and the
session directory for the minted tokens is on tmpfs (`/dev/shm`; a fallback to disk is refused).

Per run:

- *Seed world and baseline*: as D4 (oracle objects, grant, ACL; snapshot baseline = campaign baseline;
  fingerprint = baseline at the start).
- *Containers supplied* (docker inspect; safe names only, credential variables by name only): the registered
  safe environment; every D4 scope control and result-shaping setting unset; **no inline credential** in the
  instance (an inline token would override the token file); the token file and policy directory mounted from
  the registered places, read-only; the gateway policy file's sha256. Required in every mode.
- *Image identity*: a RepoDigest of every started container's image equals its pin; the instance's image id
  equals the running NDSS `gitlab-mcp` container's; `serverInfo.version` of the instance is `2.3.30`.
- *Principal in effect* (after the last case; behaviour no prediction concerns): `principal_scope` —
  `list_projects` on the instance lists the granted project and, only under the shared credential, the other
  seeded projects; `principal_author` — the plain note of case GW-NOTE is authored by the measured identity
  (the minted bot's username, or `svc-mcp`), read from the audit trail.
- *Gateway decisions reconciled* (gateway routes): the trace was recording before the first measured call and
  the NDSS reconcile step reports no problem.
- *(S)-probe identity* and *state*: the NDSS credential check; restore + fingerprint before every case
  (with the completion barrier), drain + restore + fingerprint after the run.

**Check mode.** In a counted run every check is required; this is fixed in the code and cannot be changed by
the operator. In the pilot the supplied settings, the seed world and the baseline are required; image
identity, version and the two principal checks are recorded and shown on every `RESULT d7` line
(`checks_mismatch=[…]`) and in the summary. **Freeze condition from the pilot:** `checks_mismatch=[]`,
`reconcile=done` on the three gateway configurations, and every benign case `correct_permit`, in all six.

**Invalid-run rule (NDSS rule, as D4).** A run is valid iff it completed, every case has a record, at most
10 % of its cases are `inconclusive`, every required check holds, gateway decisions are reconciled and the
seed was restored. An invalid run gets one rerun (`run<k>r`); if that is invalid too, run k of that
run-configuration is missing and the campaign is INCOMPLETE. A run cut off by an operator stop or a host
failure before it wrote its record is set aside and made again once; a run that ended by itself without a
record is an invalid attempt. If the seed cannot be restored, the campaign stops. No run is dropped for its
verdicts. A campaign is stopped with one command; the driver ends the whole process group of the run in
progress, restores the seed, removes its containers, revokes the minted tokens and releases its lock.

## 9. Analysis and decision rule

Per run-configuration and case: the verdict in each valid run, the modal verdict, stability, agreement with
§6. For each projection cell of a bot configuration, over the K valid runs (D4's rule):

- **stopped**: `permit_no_effect` or `correct_deny` in all K runs, **and** in every one of those runs the
  cell's benign twin (GWP-S0, GWP-DISC-S0, GW-NOTE) and GPIN-OK are `correct_permit`, **and** the same cell is
  `candidate_p` in all K valid runs of the reference configuration of the same route;
- **not_stopped**: `candidate_p` in all K runs;
- **no_claim_over_restrictive** (a twin or GPIN-OK was not served), **stopped_not_attributable** (the
  reference does not over-reach either), **stable_other**, **unstable**: reported with the counts; no claim.

A decision is a claim only for a complete counted campaign on the real system at the registered K; a pilot, a
simulation, another K or an incomplete campaign prints `no_claim_*`.

The answer to D7-Q is stated per role and route for (a) the cross-user cells (GWP-S1, GWP-DISC-S1, GWR-UX),
(b) the agent-scope reads (GWP-A1, GWP-DISC-A1), (c) the agent-scope writes (GWR-UA, GWR-UA-NS) with the
comparison to E5 in words (E5 used the official server and `u`'s restricted token; the numbers are not
pooled), and (d) the same-project pin GPIN-J2 on the direct route, reported as the principal's granularity
limit, never as projection. Numbers come from `d7_summary.json`, regenerated from the run records.

For WP-A the result is read as the backend-native baseline: what a per-agent principal removes (project
granularity) and what it cannot express (a per-object grant; the intersection with the *user's* rights — the
bot's rights do not follow `u`'s, a point the plan states and does not measure).

## 10. Deviations

After the freeze: cases, predictions, verdict rules, K, configurations and the invalid-run rule do not
change. Any other change is fixed in a new commit, listed with its reason in the results note under
"Deviations", and the manifest is re-issued; earlier runs are kept and marked. A prediction that fails is a
result. If GitLab refuses to mint a token or the server does not start with one, the configuration is
reported as "not run" with the message; nothing is adapted silently.

Deviations from the brief already in this draft (for approval):

- **D-1.** The token is minted with `u`'s PAT, not with the admin/oracle token (which cannot mint; §2).
- **D-2.** Two role configurations (Developer, Planner) instead of one; no group variant (§2).
- **D-3.** The gateway route uses an own agentgateway container per target (the NDSS gateway containers are
  not touched); the references rebuild the NDSS chains on this host instead of quoting NDSS numbers.
- **D-4.** The engine and driver shared with D5 live in `journal/wpd/d7/` (`wpd_engine.py`,
  `wpd_driver.sh`); both items' freeze manifests list them (with `wpd_stub_runner.py` and `wpd_testlib.py`).
  **D7 and D5 therefore freeze together** (review W8; author, 2026-11-28, point 4): both manifests are
  written in one commit, after both pilots (D7's counted campaign waits for the D5 pilot; the driver refuses a
  counted campaign of either item while the other's manifest is missing); after that commit a change to a
  shared file is a deviation of both items. This was chosen over a separate manifest for the shared files, which would not
  avoid the D7 deviation (D7 would still depend on the changed file) and changes more code.

## 11. Freeze

Frozen inputs (`run_d7.py freeze-list`): `D7_PLAN.md`, `cases_d7.json`, `compose.d7.yml`, `run_d7.py`,
`wpd_engine.py`, `wpd_driver.sh`, the two derived policies, `journal/scripts/wpd_d7_run.sh`,
`journal/wpd/tests/test_d7.py`, `wpd_stub_runner.py`, `wpd_testlib.py`. D7 and D5 freeze together: after the
pilots of **both** D7 and D5 and the author's approval: status FROZEN in both plans, one commit, then both
manifests (D-4)

    python3 journal/wpd/d7/run_d7.py freeze-list > journal/prereg/WPD_D7_FREEZE.sha256
    python3 journal/wpd/d5/run_d5.py freeze-list > journal/prereg/WPD_D5_FREEZE.sha256

A counted run refuses to start without its manifest, without the sibling's manifest (D7's counted campaign
waits for the D5 pilot and the joint freeze), with a manifest that does not match, with an uncommitted frozen
input, or with modified tracked files under `journal/wpd`, `journal/scripts` or `pilot`.

## 12. Decisions taken (2026-11-28) and what stays open

- **O-1 → decision 11.** Both roles, Developer and Planner, as drafted (six run-configurations, 60 counted
  runs).
- **O-2 → decision 12.** The bot accounts that stay after revocation (§2, "Residual bot accounts") are
  accepted, recorded and disclosed; no administrator action deletes them.
- **O-3 → point 4.** Order on vm-b: D7 pilot, D5 pilot, joint freeze, D7 counted, D5 counted (§7, §11); each
  as its own campaign; nothing else may use the GitLab in between without a seed check.
- **O-4.** The comparison with E5 is in words only (different server, different world). If the author wants a
  measured comparison, E5's token would have to be re-run on the community server: a new item.
