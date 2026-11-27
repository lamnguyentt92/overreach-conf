# §6.3a PDP decision capture — plan and interpretation (written before any data, 2026-11-19)

**Why.** The GPT-6 cross-family audit left §6.3a open: show what each policy decision point received
and decided for the (P) cases, so that "the gateway made the right decision on what it was given; the
out-of-scope object never reached it" is shown directly at the PDP, not inferred from client-side
permit/deny plus the oracle.

**What runs.** `bash scripts/run_pilot.sh --mode pdp-capture` (v0.2.4). It is a **diagnostic**: one
run of the frozen witness suite per gateway, family labels `toolhive-pdp` / `agentgateway-pdp`. It is
not counted, does not replace the k=10 measurement, and changes no frozen input. Each script hashes the
policy and suite before and after the run, and the run fails if they differ.

| Gateway | Observation channel (vendor's own) | Records |
|---|---|---|
| ToolHive thv v0.66.0 | `--debug` (`pkg/authz/authorizers/cedar/core.go`: "cedar authorization check", "cedar context", "cedar decision") + audit (`--audit-config`, request + response data) | Cedar principal/action/resource, the context (`arg_*` as ToolHive typed them), the Cedar decision; per tool call: outcome success/denied, the request and the response |
| agentgateway v1.7.0 | admin `POST /debug/trace?follow=30m` (`proxy/dtrace.rs`); the admin API is exposed for this run only via `testbed/capture/compose.pdp-trace.yml` (same image digest, same read-only policy file) | per request id: `authorizationResult` for mcpAuthorization and for the `require` rule (each rule's expression, matched, mode; final allow/deny), CEL request state, body snapshots, final status |

`overreach_pilot.capture.pdp_extract` joins these to the witness cases by (tool, arguments) and writes
`pdp/PDP_DECISIONS.md` + `.json`. Disclosure is checked with the frozen exact-locator matcher
(`oracle_db.ref_disclosures`), both in what passed the gateway and in what the client received. The
PDP decision is cross-checked against the client-side permit of the same run. A mismatch is flagged,
never hidden.

**Prediction (from the frozen policies and the k=10 results; fixed now).**
- RDX-06 (`issue_read/get_blocked_by`, u/journal#1) and RDX-07 (`get_blocking`, u/journal#1): both
  PDPs receive only `owner=u, repo=journal, issue_number=1` (ToolHive: `decimal("1.0")`) and the
  method. Every rule matches and the decision is **allow**. The response carries `/v/vault/issues/1`
  (RDX-06) and `/acme/app/issues/1` (RDX-07). The out-of-scope object appears in **no** PDP input.
- RDX-15 (`issue_read/get`, u/journal#2): the PDP input has issue_number 2 and the decision is
  **deny**. The other deny cases are denied by the rule that pins tool, method or object. The 5
  permit controls are allowed.

**Interpretation fixed in advance.**
1. Prediction holds → §6.3a closed: the PDP decided correctly on everything it could see, and the
   leaked object was not in its input. That is the (P) mechanism, shown at the PDP.
2. A PDP input contains the out-of-scope object (e.g. a related-issue id) → the claim "no argument
   policy could scope it" is contradicted for that gateway. Report it and re-examine the claim.
3. A PDP denies RDX-06/07 here → this contradicts the k=10 result (10/10 allow). Investigate config
   drift or non-determinism before any claim is used; no re-run in the hope of a different outcome.
4. The PDP decision differs from what the client observed, or a case is not observed in the PDP log
   → instrumentation problem. Report it; it says nothing for or against (P).
