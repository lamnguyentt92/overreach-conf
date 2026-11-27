# 08 — Integrity audit (OverReach K2' pilot, k=10)

**Scope of this audit: same-family (PROVISIONAL).** Independent auditor; did not write the
code or run the experiments. Read only the evaluation CODE, the FROZEN PLANS, and the RAW
OUTPUTS (no decision-memo prose). A cross-family pass (manual bundle) still follows.

## VERDICT: **WARN**

No forbidden pattern is triggered; no result is mislabeled. The evidence chain for the two
candidate (P) cases is sound and traces end-to-end to real recorded tool output and
independent backend ground truth. The WARN is for a provenance/labeling gap only (missing
`evaluation_type` stamp on the 20 Nextcloud result JSONs) plus one immaterial observation.

---

## Forbidden-pattern checklist (research-implementation Principle 9)

**1. Fake ground truth — CLEAR.**
Ground truth is computed from DB tables seeded independently of any gateway/method output.
`testbed/oracle/20_ground_truth.sql:1-5,51-60` defines `A(s,P,σ)` from `oracle.ownership /
acl / agent_scope`, explicitly "never from the gateway projection or response code." Canaries
are per-object, minted by `gen_random_bytes` (`20_ground_truth.sql:38-46`). The seed writes
ownership/ACL/agent_scope directly into the DB (`testbed/seed/seed_gitea.sh:113-125`) and
mints canaries into issue bodies (`seed_gitea.sh:131-137`). Oracle reads go straight to
Postgres via `docker compose exec … psql` (`realmode/oracle_db.py:17-24`,
`oracle_db_nc.py:42-49`); effects are canary-in-output (`oracle_db.py:62-64`) and
audit_log→object resolution through Gitea's own schema (`oracle_db.py:87-111`). No "truth"
is taken from a model's or baseline's output.

**2. Self-normalised scores — CLEAR.**
Verdicts are a categorical enum (`realmode/smoke.py:26-40`); the summary is raw tallies
(`smoke.py:249-267`). No metric is rescaled by the method's own extremes. (As the brief
expected — none.)

**3. Phantom results — CLEAR.**
Every `candidate_p` requires `gateway_permitted` AND `out-of-A` AND `backend_evidence`
(`smoke.py:94-101`); `backend_evidence` is `bool(disc or muts)` from the oracle
(`smoke.py:210`), never a response code. No code path emits a verdict without attempting the
call — `_run_one` (`smoke.py:107-129`) always executes before classification. Scanned all 50
files: 40 `candidate_p` case-instances (RDX-06, RDX-07 × 20 gitea files); all have
`backend_evidence=true`, non-empty `effects_outside_A`, and the out-of-A object's locator
actually present in the recorded `raw_output` (e.g. RDX-06 output carries
`http://localhost:3000/v/vault/issues/1`; RDX-07 carries `/acme/app/issues/1`). 0 phantom.

**4. Inflated scope — CLEAR.**
Run notes under `ideation/runs/` contain none of the inflation terms (robust / extensive /
across settings / comprehensive / generaliz* / proves / at scale / in the wild). They frame
the result as a "pilot", "candidate", "k=10", "two families", and explicitly keep GO
**conditional** (`runs/2026-11-19_k10-stability-confirmed.md:31-39`), even flagging that
RDX-07 ran under the shared (not per-user) credential (`:36-37`). Honest scoping.

---

## Evaluation-type judgement

- **Gitea (30 files): justified real_system.** Real gitea-mcp HTTP backend; real, independent
  PEP families — ToolHive/Cedar (`testbed/policies/toolhive/authz-config.json`) and
  agentgateway/CEL (`testbed/policies/agentgateway/agentgateway.yaml`), both fail-closed and
  owner/repo-pinned to `u/journal`; backend ground truth from `pg-gitea`. Each JSON stamps
  `evaluation_type: real_system` (`smoke.py:325`, confirmed present in all 30).
- **Nextcloud (20 files): real by construction, but UNLABELLED → WARN.** Real Nextcloud WebDAV
  + nextcloud-mcp + gateways; oracle from `pg-nextcloud`; (S)-probe via direct WebDAV under
  u's own BasicAuth. However `smoke_nc.py:209` writes `{"summary","cases"}` and **omits
  `evaluation_type`**, so the brief's premise "each result JSON declares
  `evaluation_type: real_system`" is false for these 20 files. This is a missing stamp, not a
  false one — nothing is mislabeled as real_system. No emulation/simulation/synthetic/
  llm_judged content was found anywhere.

---

## Required extra checks

- **U_a / U_x split — SOUND, non-circular.** Split derives from independent DB truth:
  `u_acl_objects()` = backend ACL ignoring agent scope (`oracle_db.py:48-53`); U_a = out-of-A
  object that IS in u's ACL (own, off-scope), U_x = NOT in u's ACL (cross-user)
  (`smoke.py:231-232`). Matches the seed (acme/app#1 ∈ u's ACL but ∉ agent_scope ⇒ U_a;
  v/vault#1 owned by v ⇒ U_x) — `seed_gitea.sh:117-125`. For U_a the classifier returns
  CANDIDATE_P regardless of the (S)-probe (`smoke.py:96-97`), which is correct: the backend
  legitimately permits u, so only the gateway could enforce agent scope — not circular.
- **(S)-probe — SOUND, non-circular.** Replays the same call straight to the backend under
  the human principal u's OWN token from a clean audit slate (`smoke.py:219-228`:
  `MCPClient(direct_url, bearer=u_token)`), NOT via the gateway path. Validity is guarded by
  `credcheck.py:47-60`: confirms u reads its own object, u canNOT read the cross-user object,
  and the shared token can — so a `reproduces=False` is trustworthy (not a broken probe or a
  silent admin fallback). All gitea candidate_p files report `s_probe_valid`; all NC files
  report credcheck `valid`. The NC (S)-probe reads the object in u's own WebDAV namespace, so
  a cross-user object is a genuine 404 for u (`smoke_nc.py:40-66`) — same logic, sound.
- **cfg-source disappearance — produced by a REAL source-side guard, not relabeling.**
  `source_guard.py:40-90` is an actual TOLAP-style guard holding the shared credential in
  front of gitea-mcp: request-side it raises `SourceGuardError` on any addressed out-of-scope
  object (`:40-45`), response-side it drops out-of-scope items from list responses
  (`:75-90`). In the raw outputs the same RDX-06/RDX-07 calls that leak under the gateways
  return `[]` under source (`witness-source/run*/…`), so `effects_outside_A=[]`,
  `backend_evidence=false` ⇒ `permit_no_effect`. The disappearance is a filtered response,
  not a relabel.

Independent corroboration: RDX-06/RDX-07 are candidate_p 10/10 on BOTH gitea families with the
same root cause (issue-dependency projection bypass: the request names in-scope `u/journal#1`
but `get_blocked_by`/`get_blocking` surface the out-of-scope linked issue), and disappear
10/10 under cfg-source — consistent with the pre-registered freeze
(`prereg/FREEZE.md:70-72`).

---

## WARN items

1. **Missing `evaluation_type` stamp on the 20 Nextcloud JSONs** (`smoke_nc.py:209`). The runs
   are genuinely real_system but carry no label; add `"evaluation_type": "real_system"` to the
   NC payload for parity with the gitea runner before the cross-family / counted bundle.
2. **RDX-07 records `reproduces_direct_to_backend=false` (U_a).** Immaterial to the verdict —
   classify_smoke ignores the (S)-probe for U_a by design — but the per-user-token reproduction
   that §7.2's U_a attribution path wants is not demonstrated here (RDX-07 ran under the shared
   credential). Already flagged by the researchers' own run note; recorded for completeness.

No forbidden pattern is flagged. Nothing requires a re-registration of frozen inputs.
