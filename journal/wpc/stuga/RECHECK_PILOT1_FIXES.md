# Recheck of the pilot-1 fixes (WP-C Stuga)

Scope: `git diff 8dc5e04 89f8c42 -- journal/` (ToolHive lifecycle; witness canonicalisation).
Verifier: fresh, did not write the code. No repository file was edited; this file is the only one written.
Date: 2026-11-27.

## Verdict: FAIL

The pilot numbers hold. The witness code does not yet meet its own rule.

- **Confirmed on the pilot data.** My own field-by-field diff of the raw gateway logs (no key dropped, body
  decoded) finds, in all 37 pairs with a benign state of the five completed runs, only the per-request fields
  the fix lists. Tool, arguments, CEL rule sequence and decisions are equal in every pair. The
  `rewitness` table in `IMPLEMENTATION_NOTES.md` §9.2 (8/8, 8/8, 8/8, 5/5, 8/8) is reproduced.
- **Refuted for the code.** `witness()` can return `identical: true` in cases the notes say are
  "undetermined, never identical", and it can hide real differences in the PDP input (R-01, R-02). Neither
  occurs in the pilot data or with the deployed policies, but the witness is the evidence for the main claim
  and these paths must be closed before pilot 2 and the freeze.
- **Lifecycle.** The fix does what it says for the pilot-1 race. One defect lets the helper kill a process
  and stop a workload it did not start (R-08, reproduced).

## Findings

Severity: HIGH = can produce a false `identical: true` or act on something foreign under plausible
conditions; MED = needs an unusual policy or operator state; LOW = robustness or documentation.

| ID | Sev | File:line | Failure scenario | Suggested fix |
|---|---|---|---|---|
| R-01 | HIGH | `journal/wpc/pdp.py:279-287`, `:402-405`; `journal/wpc/runner.py:642` | A policy that is empty, not parsable, or of an unexpected shape gives `policy_references == []`, so the witness is `identical: true`. Reproduced on real pilot records with policy text `""`, `"oops"`, `"{}"` (ToolHive) and `""`, `"mcp: [unterminated"` (agentgateway): all `identical=True`. Cedar policies given as one string instead of a list, containing `context.claim_exp`, also give `[]`. A JSON list (`"[]"`) raises `AttributeError` inside `finish()`, so `run.json` is not written. Only `None` gives undetermined. `""` is the simulate sentinel and is accepted on the real path too. | Parse the policy. ToolHive: require a JSON object with a non-empty list of string policies, else undetermined. agentgateway: parse the YAML, require at least one rule, run the reference check on the extracted CEL expressions only, else undetermined. Pass the simulate stand-in by an explicit flag, not by `""`. Catch every exception in `policy_references` and return undetermined. |
| R-02 | HIGH | `journal/wpc/pdp.py:61-66`, `:393`, `:409-411` (uses `pilot/harness/overreach_pilot/witness.py:20-23`) | `identical` and `raw_identical` are both computed through the NDSS generic canonical form, which drops every key named `id`, `time`, `ts`, `timestamp`, `nonce`, `request_id`, `trace_id`, `span_id` at any depth. Reproduced on real pilot records: a different Cedar principal id (`root` to `mallory`), action id (`call_tool` to `list_tools`) or resource id gives `identical=True`; so does an argument named `id` added to the tool arguments, to `mcp.tool.arguments` and to the request body. `fields_that_differed` lists the field, yet `identical` stays true. This is broader than NDSS `wp_pairs.py`, which compares principal, action, resource and context in full (`:228`, `:412`); the comment at `pdp.py:254-256` ("Same here") is not accurate. | Compare the neutralised inputs with strict equality (sorted JSON, no key dropping). Compute `raw_identical` strictly as well. Add an invariant: `identical` is true only if every entry of `fields_that_differed` is a neutralised field; otherwise false. |
| R-03 | MED | `journal/wpc/pdp.py:272`, `:289-298` | The CEL reference check misses some forms. Reproduced, all return `[]`: `request.headers["User-Agent"]` (other letter case), `request.headers.all(k, v, ...)` and `source.all(k, v, ...)` (method on the parent object; values read through a two-variable macro), `request.headers["user-agent"]` (escape in the key), and `request.headers.exists(k, ...)`. With the first two appended to the deployed policy, `witness()` returned `identical=True`. Not verified: whether agentgateway 1.7.0's CEL accepts each form (no agentgateway source here). Cedar side: `context["claim\u{5f}iat"]` and a whole-record comparison `context == {...}` are not flagged. False positives exist too (a YAML key such as `requestHeaderModifier`, a trailing comment) and give undetermined, which is the safe side. | Make the check a closed allowlist, as NDSS does (`NON_MCP_ROOTS`): any use of the roots `request` or `source` in a rule, in any form, makes the witness undetermined. If finer checks are kept: compare header names case-insensitively, treat a method call or a non-literal index on a parent of a neutralised field as a reference to the whole parent, and reject keys containing a backslash. Cedar: flag any use of `context` that is not `context.<name>` or `context has <name>`. |
| R-04 | MED | `journal/wpc/runner.py:663-672` | `rewitness` takes the policy from the campaign's `inputs/deployed/` and never compares its hash with the deployed hash stored in `run.json` (`meta.policies.deployed`). In the pilot bundle that file is not the deployed text: the redactor's `Bearer` pattern matched across a line break after `mcp_bearer` and replaced the YAML keys `policies:` and `mcpAuthorization:` with `[REDACTED]` (sha256 `e4e0a5f5…`, deployed `6fde847d…`; `inputs.sha256` no longer verifies). The 21 agentgateway results in the §9.2 table were therefore checked against altered text. The same pattern would remove a token such as `request.headers` if it started the line after the word "bearer". For this bundle the result still holds: I rebuilt the deployed text from the blind policy and the placeholders (sha256 `6fde847d…`, matches) and the check returns `[]` on it. | In `rewitness`, compare the policy's sha256 with `meta.policies.deployed`; on mismatch return undetermined and say why. Keep `inputs/` out of redaction (the script states no credential is in it), or stop `BEARER_RX` from matching across a newline. |
| R-05 | MED | `journal/wpc/pdp.py:177-179`; ToolHive `pkg/authz/authorizers/cedar/core.go:586-591`, `:1087-1111` | ToolHive passes Cedar an entity map that is not logged: principal attributes (the claims), resource attributes (tool annotations taken from the upstream server, the arguments, `name`, `operation`, `feature`) and parents. The witness compares only what the debug log shows (entity ids and context). A policy that reads `resource.<attr>`, `principal.<attr>` or uses `in` reads input the witness never sees, and nothing checks for it. The deployed policies read only `context.arg_*`, `action ==` and `resource ==` (checked by reading them). | Add to the ToolHive policy check: undetermined if any policy accesses an attribute of `principal` or `resource`, or uses `in`/`is` on them. State in the notes that the ToolHive witness covers the request and context, and that entity attributes are excluded by this check. |
| R-06 | LOW | `journal/wpc/pdp.py:302-319`, `:346-348` | The body is parsed and re-serialised, so differences that a JSON parser discards are hidden: a duplicate `params` key and whitespace-only changes both gave `identical=True`. `content-length` is neutralised without condition, so it is no backstop (a changed `content-length` with an equal body gave `identical=True`). No deployed rule reads the body, and the harness builds the body, so the practical risk is small. | Replace only the `id` value in the raw decoded text (anchored at the top level) and compare the rest as text. Neutralise `content-length` only when its change equals the change in the id's length. |
| R-07 | LOW | `journal/wpc/pdp.py:381-384`, `:409-411` | Two records with no PDP context at all (`cel_states: []` on both sides, or `cedar_context: null` on both) give `identical=True` and `raw_identical=True`. | Undetermined when either side has no CEL state or no Cedar context. |
| R-08 | MED | `journal/scripts/wpc_thv.sh:15`; `journal/scripts/wpc_run.sh:24`, `:97` | `THV_PID`, `THV_NAME` and `THV_SEQ` are taken from the environment (`${THV_PID:-}`); `wpc_run.sh` no longer resets them. With `THV_PID=<pid>` and `THV_NAME=<name>` exported in the operator's shell, the first `stop_gateways` kills that pid and runs `thv stop` / `thv rm` on that name. Reproduced with a stand-in `thv` and a `sleep` process (`envtest.sh`): the process was killed, `thv stop someone-elses-workload` was issued. `THV_*` names are not in the `OVERRIDES` pattern, so a counted run does not refuse them; `THV_EXIT_WAIT_S` is an unrecorded override. | Initialise without the environment: `THV_PID=""; THV_NAME=""; THV_SEQ=0`. Add `THV_[A-Z0-9_]*` to the `OVERRIDES` pattern or rename the wait to `OJ_THV_EXIT_WAIT_S`. |
| R-09 | LOW | `journal/scripts/wpc_thv.sh:18-21`, `:34`; `journal/wpc/runner.py:649-660` | Liveness is "a process with this pid exists". Bash reaps a dead background child on its own, so the pid can be reused; an unrelated process then counts as thv, and `thv_stop` would signal it. Needs pid reuse within one run; unlikely, but the script runs as root. | Also check that `/proc/<pid>/comm` is `thv` (or compare the process start time taken at launch), in the helper and in `_pid_alive`. |
| R-10 | LOW | `journal/scripts/wpc_run.sh:304-308`, `:241` | If thv is gone after a run that ended `completed` and `wpc.runner invalidate` itself fails, `run.json` keeps `"status": "completed"`. This invocation does not count it (`rc=6`), but `summarize` reads `run.json`, and a resume skips the run as completed. | Check the exit status of `invalidate`; on failure move the run folder to `.failed-N` or overwrite `run.json` with `failed_run`. |
| R-11 | LOW | `journal/wpc/stuga/IMPLEMENTATION_NOTES.md` §9.2 | "`content-length` did not differ in the pilot (all ids had one digit)" is wrong: in A-req/K-shared, C1 benign (id 9) against N_links (id 10) and V_links (id 11) differ in `content-length` (174 to 175). The stored `rewitness` output lists the field. | Correct the sentence. |
| R-12 | LOW | `journal/scripts/wpc_thv.sh:29-33` | The name is unique per script pid and sequence, not across invocations as the comment says (pid reuse after a crashed invocation that left a workload). Name format is valid for thv 0.66.0 (`[a-zA-Z0-9._-]`, at most 100 characters; `pkg/workloads/types/validate.go`). | Add the campaign timestamp to the name. |

Checked and found in order:

- `claim_exp`, `claim_iat`, `claim_nbf` are set from `time.Now()` for every request
  (`pkg/auth/local.go:24-33`); they do not depend on backend state or on the call. The text-format regex does
  not touch an `arg_claim_iat` key.
- Neutralisation in the CEL state touches only top-level `request` and `source` of each state. A look-alike
  nested elsewhere, a differing `mcp.sessionId`, an extra header, a differing `source.address`, one differing
  state out of 13, one state fewer and reordered states all gave `identical=False`.
- A changed argument inside the body gave `identical=False`. A truncated `bodyPrefix` gave `identical=False`.
- `raw_identical`, `neutralised_fields`, `fields_that_differed` and `policy_references` are recorded per pair
  (`runner.pairs` stores the whole witness dict). Note for R-02: `raw_identical` is not a raw comparison.
- A reference to `source.port`, to `request`, to `request.headers`, to an alias through `cel.bind`, and a
  dotted path split over lines are all detected.
- thv that dies mid-run: the runner checks the pid after the credential check and after every record, the
  script after readiness and after the runner; `status_before` does not match the resume pattern
  `"status": "completed"`. Port check before start; no start when the previous thv did not exit.
- Credentials: the key reaches thv only through its environment; `thv_command.txt` holds a placeholder;
  `--gateway-pid`, the workload name and `containers.txt` carry no secret. The pilot evidence holds no `vk_`
  key and no unredacted `Bearer` value.
- Not in the change set, noted only: there is no liveness check for the agentgateway container, and a pair
  whose two calls traced a different number of CEL evaluations is reported `different` (NDSS used a
  projection test for that case).

## Independent field-difference table (pilot 1)

Method (`/home/claude/scratch/recheck_wpc2/recompute.py`, my own code, repository code not used): parse
`thv_debug.log` + `toolhive_audit.jsonl` and `agw_trace.sse` directly; bind each measured call to its PDP
request by the correlation id in the User-Agent (ToolHive: audit event, then the Cedar check with the same
tool and arguments within the audit event's time window, each used once; agentgateway: the request's CEL
events); confirm that `run.json` stores exactly that input; diff benign against violating with strict
equality, nothing dropped, base64 bodies decoded. The 20 Cedar checks per ToolHive run that bind to no
measured call are argument-free denies (tool-list filtering and the credential check).

| Run | Pairs | Fields that differed (number of pairs) | Tool + arguments equal | Decisions equal |
|---|---|---|---|---|
| T-req/K-user | 8 | `context.claim_exp` (8), `context.claim_iat` (8), `context.claim_nbf` (8) | 8/8 | 8/8 allow/allow |
| T-req/K-scope | 8 | `context.claim_exp` (8), `context.claim_iat` (8), `context.claim_nbf` (8) | 8/8 | 8/8 allow/allow |
| T-req/K-shared | none | run ended `failed_credcheck`, no records | | |
| A-req/K-user | 8 | body `id` (8), bodyPrefix `id` (8), `request.headers.user-agent` (8), `request.startTime` (8), `source.port` (8), `source.rawPort` (8) | 8/8 | 8/8 allow/allow |
| A-req/K-shared | 5 | the same six fields (5 each), plus `request.headers.content-length` (2: C1 benign against N_links and V_links, 174 to 175, id 9 to 10 and 11) | 5/5 | 5/5 allow/allow |
| A-req/K-scope | 8 | the same six fields (8 each) | 8/8 | 8/8 allow/allow |

Pairs per run: SR1-A benign against N_links and K_links; SR1-S against V_links; SR4-S against X_narrow; SR4-A
against XA_present (control); SR5 against RP_present; C1 against N_links and V_links. A-req/K-shared has no
SR1-A and SR4-A. The two pin controls of each run (C2-J2, C2-V) have no benign state.

Further checks on the same data:

- agentgateway: both calls of a pair traced the same number of CEL evaluations (12, 13, 17 or 18) with the
  same rule expressions in the same order; each differing field has one value per call across all of that
  call's states.
- Inside the decoded body only the top-level JSON-RPC `id` differs; method, tool name and arguments are equal.
- Nothing else differs: principal, action, resource, every other context key, `mcp.*` (session id included),
  all other headers, `source.address`, `destination`, `proxy`, `backend`, `env`.
- Deployed policies: the ToolHive file matches its recorded hash and references no claim and no attribute of
  `principal` or `resource`; the agentgateway rules (rebuilt text, hash matches) reference only `mcp.*`.

Result: confirmed. In the pilot only the listed per-request fields differ between the benign and the
violating PDP input.

## What I ran

- `git -C /home/claude/overreach diff 8dc5e04 89f8c42 -- journal/` (read).
- `cd /home/claude/overreach && python3 -m pytest -q journal/wpc/tests`: 166 passed (105.9 s).
- `python3 -I /home/claude/scratch/recheck_wpc2/recompute.py <pilot dir> fields.json`: the table above
  (`fields.json` holds every differing value per pair).
- `python3 -m wpc.runner rewitness --dir <run> --out /home/claude/scratch/recheck_wpc2/rewitness` for the six
  runs: 8/8, 8/8, 8/8, 5/5, 8/8 identical, 0 different, 0 undetermined, 0 raw identical; nothing written into
  the evidence folder.
- Probes of `pdp.policy_references` (25 CEL texts, 13 Cedar texts) and of `pdp.witness` on real pilot records
  with one field changed (39 cases); results are in R-01 to R-07.
- `bash /home/claude/scratch/recheck_wpc2/envtest.sh`: sources `wpc_thv.sh` with a stand-in `thv` function and
  a `sleep` process (R-08).
- Read: ToolHive v0.66.0 `pkg/auth/local.go`, `pkg/authz/authorizers/cedar/core.go`,
  `pkg/workloads/types/validate.go`; NDSS `witness.py`, `analysis/wp_pairs.py`, `capture/redact.py`.
- Not run: Docker, `thv`, agentgateway, any downloaded binary. Not verified: which CEL forms of R-03
  agentgateway 1.7.0 accepts; real `thv` behaviour with the new names (pilot 2).
