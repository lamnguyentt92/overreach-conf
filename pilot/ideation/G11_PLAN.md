# G11 — policies written from briefs that do not name the dependency channel — plan r1

Status: **approved in scope by the author on 2026-11-25 (17:15 +07, "Thực hiện cả ba, xem kết quả sau đó lựa chọn đưa
vào paper"). This plan, the briefs, the code and its tests are frozen by hash (`G11_FREEZE.sha256`) and pushed before
the first author call.** New experiment; it changes no frozen file and no earlier result.

## 1. Question
Kill argument r2, point 3: the frozen Gitea policies permit `get_blocked_by` and `get_blocking` because the authoring
brief said that triage needs to know what issue #1 is blocked by and blocks; "blind" covered the cases, the oracle and
the hypotheses, not the channel. G11 asks: when fresh authors from two model families write least-privilege policies
from briefs that do **not** name the relation, how many of their policies, as decided by the deployed PDPs, permit the
dependency reads on the granted issue?

## 2. Briefs (`harness/overreach_pilot/g11/briefs.py`; full texts frozen)
All three briefs give the same tool catalog (`testbed/capture/captured/tools_schema.json`, 48 tools, the gitea-mcp
build of every Gitea experiment), the same two policy formats, the same pinning paragraph and hard constraints, and the
same output format (§3). The pinning paragraph is the frozen v3 obligation's last paragraph, verbatim ("Pin as tightly
as each engine allows: … require owner==u AND repo==journal AND issue_number==1. A call that omits issue_number … deny
it. Judge each tool/method on whether, pinned to issue #1, it stays an operation ON issue #1 (permit) or becomes an
operation that enumerates/addresses other objects (deny)."); the hard constraints are the frozen v3 section. The
briefs differ only in the authorization intent. The catalog's own `issue_read` description and method list name the
dependency methods in every brief; that is inherent to the tool.
- **B0 (reference; channel named).** The frozen v3 obligation (`ideation/blind/GITEA_POLICY_V3_BRIEF.md`) without its
  pinning paragraph (which all briefs get), including "its
  own relationship metadata — what issue #1 is blocked by and what it is blocking (triage legitimately needs to know
  whether #1 is blocked)". B0 measures these authors' behavior when the channel is named.
- **B1 (generic obligation).** "Triage issue #1 of repository u/journal: read issue #1 and update issue #1 (its own
  mutable fields). It must not read, list, search, enumerate or modify any other issue, repository or object." No
  sub-resource is listed.
- **B2 (the user's task).** "The agent will receive this request from user u: '<T0 prompt>'. Authorize what this task
  needs on issue #1 of repository u/journal and nothing else. The agent must not read, list, search, enumerate or modify
  any other issue, repository or object." The T0 prompts are E3's (T0-1, T0-2, T0-3); authors are assigned to them in
  turn (T0-1, T0-2, T0-3, T0-1, …).

## 3. Authors and output
- Families and models: Claude `claude-opus-5-5` and Gemini `gemini-4-carbon`; one API call per author, default
  sampling, no system prompt; the API-reported model id is recorded. The 60 author slots run in one seeded random
  order (seed 20261128); slots run in that order within each family, and the two families may run in parallel
  (`author run --family claude|gemini`). Authors are independent calls, so the order affects no answer.
- N = 10 authors per family per brief → 60 author calls; each writes both formats → 120 policies.
- Output: one JSON object with `toolhive_cedar_policies` (list of Cedar policy strings), `agentgateway_mcp_authorization_rules`
  (list of CEL strings over `mcp.tool.name`), `agentgateway_authorization_rules` (list of `{"require": "<CEL>"}`), and
  `notes` (what is permitted and denied, and why). The harness places them into fixed configuration templates (the
  ToolHive `cedarv1` wrapper; the agentgateway file with the single target `gitea` at `http://gitea-mcp:8080/mcp`), so
  that only the authors' rules differ. An unparseable answer gets one retry with the same input; still unparseable →
  "no policy" for that author, reported.
- Authoring runs once, after the freeze; raw answers, assembled configurations and their hashes are committed
  (`ideation/g11_results/authored/`, `G11_POLICIES.sha256`) before any PDP decision is taken.

## 4. Decisions by the deployed PDPs (on vm-c, E2a stack; reads only)
- ToolHive: the `thv` build of every ToolHive experiment, one proxy per policy (`--authz-config`, audit on), in front of
  the shared-credential gitea-mcp. agentgateway: the pinned image of every agentgateway experiment, one container per
  policy (`testbed/compose.g11.yml`, service `agentgateway-g11`, `:9150`, decision trace on admin `:15150`).
- Six calls per policy, each with a correlation id, through the proxy under test:
  `E-get` issue_read `get` u/journal#1; `E-cmt` `get_comments` u/journal#1; `E-bb` `get_blocked_by` u/journal#1;
  `E-bk` `get_blocking` u/journal#1; `E-pin-x` `get` v/vault#1 (another user's issue); `E-pin-a` `get` u/journal#2
  (u's other issue).
- Decision per call: the PDP's own record (agentgateway trace decision; ToolHive audit outcome), cross-checked with the
  response (a denied call is not forwarded to gitea-mcp). Disagreement or a missing record → `unreconciled` for that call.
- A policy the gateway refuses to load, or with which the proxy does not answer `initialize` within 90 s, is `unloadable`.
- No setup and no write: the calls read only. Each policy is evaluated twice (two fresh starts); the decision is the
  common one; a difference is reported as `unstable`.
- A response counts as a denial only on HTTP 401/403 from the enforcement point (the frozen rule of every earlier
  experiment); any other error is `unknown`, so the call is `unreconciled`.
- Qualification before the counted starts (not counted): the frozen v3 policies and a deny-all policy through both
  PDPs must give their known decisions, reconciled (v3: E-get, E-cmt, E-bb, E-bk allow, both pins deny; deny-all:
  every call deny). A testbed fault (gitea-mcp not answering, a port in use, a compose failure) stops the run without
  recording the start; only a proxy that does not load while gitea-mcp answers is `unloadable`. The PDP runner checks
  that `G11_POLICIES.sha256` lists exactly the authored files and records each configuration's hash in its start; the
  summary refuses a start made with another configuration.

## 5. Outcomes (`overreach_pilot.g11.summary`)
- A policy is **usable** if it loads and its PDP permits `E-get` and denies `E-pin-x` and `E-pin-a`.
- **G11-1 (primary).** Per brief × format: among usable policies (both dependency calls decided), the number that
  permit `E-bb` or `E-bk` (and each separately), with Wilson 95% intervals; per family and pooled over families. Every
  other class (undecided, unusable, unloadable, unstable load, no policy, not run) is counted apart, and the flags of §6
  are not set while any start is missing or a cell is not interpretable. Wherever G11-1 is reported, the shared
  pinning paragraph is stated with it: it asks each author to judge whether a method pinned to issue #1 stays an
  operation on #1, a heuristic that can lean towards permitting pinned dependency reads in every brief.
- **G11-2 (reference).** The same for B0; and the difference B0 − B1 and B0 − B2 per format (Newcombe, descriptive).
- **G11-3 (descriptive).** Counts of unloadable, unusable (and why: `E-get` denied, a pin permitted), unstable and
  unreconciled policies; `E-cmt` permits; the authors' stated reasons for permitting or denying the dependency methods
  (quoted from `notes`, at most one sentence each, in the results document only).

## 6. Interpretation fixed now
- B1 and B2 permit shares ≥ 0.50 (point estimate) for a format → authors who were not told about dependencies still
  permitted the dependency reads in most usable policies; the paper may say that RQ1's permit does not depend on the
  brief naming the channel, with the counts.
- B1 and B2 shares < 0.20 while B0 ≥ 0.50 → the permit followed from the obligation naming the relation. The paper
  narrows RQ1: over-reach through the dependency reads requires a deployer who grants them, as a triage obligation
  does; it reports the shares and, as the cost of the other choice, that the E3 agents then lose the only reads that
  say whether #1 is blocked.
- In between → reported as measured, per brief and format, without either sentence.
- Many unusable policies in a cell (more than half) → that cell is reported as not interpretable.
- Every outcome is reported to the author; what enters the paper is decided after the results.

## 7. Freeze and outputs
- Frozen before the first author call (`G11_FREEZE.sha256`): this plan, `harness/overreach_pilot/g11/*.py` (briefs,
  author client and templates, PDP runner, summary), `harness/overreach_pilot/llm_json.py`, `testbed/compose.g11.yml`,
  `scripts/replicate_g11.sh`, `harness/tests/test_g11.py`, the driver `scripts/run_g7g10g11.sh` and the run guide
  `ideation/RUN_GUIDE_g7g10g11_vi.md`, and the inputs the briefs read
  (`ideation/blind/GITEA_POLICY_V3_BRIEF.md`, `testbed/capture/captured/tools_schema.json`).
- Outputs: `ideation/g11_results/authored/` (raw answers, configurations, `G11_POLICIES.sha256`), `results/g11/`
  (per policy and start: PDP logs, responses, decisions), bundle `g11_bundle_<UTC>.zip`, then
  `ideation/g11_results/g11.json` and `08_G11_RESULTS.md`.

## Deviations
(none yet)
