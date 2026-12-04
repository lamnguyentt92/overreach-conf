# Recheck 3: policy inputs and the witness policy gate (WP-C / Stuga)

Fresh verifier, 2026-11-27. Reviewed commit `d5ab7a5` against `ec81242` (journal/ working tree clean and
equal to `d5ab7a5`). No repository file was edited; this file is the only one written in the repository.
Scratch output: `/home/claude/scratch/recheck_wpc4/`.

| Part | Verdict |
|---|---|
| A. independent reading of the two policies | done (list below) |
| B. `POLICY_INPUTS.json` vs my list, hashes | **CONFIRMED** (no missing, extra or wrong input; both hashes equal) |
| C. the gate (`policy_gate.py`, witness path) | **WARN** (no wrong verdict through `run` / `rewitness`; four hardening findings, two of medium severity) |

---

## Part A. PDP inputs each policy can read (written before opening POLICY_INPUTS.json and policy_gate.py)

### A.1 `toolhive_authz.json` (ToolHive v0.66.0, Cedar)

How ToolHive builds the request (`toolhive-0.66.0/toolhive/pkg/authz/authorizers/cedar/core.go`):

- `authorizeToolCall` (l. 1071-1121): principal `Client::<clientID>`, action `Action::call_tool`,
  resource `Tool::<toolName>`; context = `mergeContexts(claimsMap, attrsMap)`.
- `preprocessArguments` (l. 1033-1049): each tool argument `k` becomes `arg_<k>` when its value is a string,
  bool, int, int64 or float64; any other value (array, object, null) gives only `arg_<k>_present = true`.
- `preprocessClaims` (l. 898-905): each JWT claim becomes `claim_<name>`; plus `thv_claim_source`.
  The prefixes differ, so a claim key and an argument key cannot collide.
- Entities: principal gets the claims as attributes and group parents; resource gets `name`, `operation`,
  `feature`, tool annotations and an optional `Backend` parent; `entities_json` is merged in (l. 569-583).

What the seven policies read:

| Input | Use | Policies |
|---|---|---|
| `principal` | unconstrained in the scope; no id, no attribute, no `in` / `is` | all |
| `action` | `== Action::"call_tool"` (entity uid: type `Action`, id `call_tool`) | all |
| `resource` | `== Tool::"<id>"` with ids `markdown`, `docs` (twice), `comments`, `markdown_append`, `comments_add`, `databases` | one each |
| `context.arg_workspace_id` | `has`, `==` | 1-7 |
| `context.arg_doc_id` | `has`, `==` in 1-5; `!(has)` in 6 | 1-6 |
| `context.arg_doc_id_present` | `!(has)` | 6 |
| `context.arg_action` | `has`, `==` | 1, 2, 6, 7 |
| `context.arg_parent_id` | `!(has)` in 2; `has`, `==` in 6 | 2, 6 |
| `context.arg_parent_id_present` | `!(has)` | 2 |
| `context.arg_before`, `arg_before_present`, `arg_limit`, `arg_limit_present` | `!(has)` | 2 |
| `context.arg_text` | `has`, `like "*"` | 4 |
| `context.arg_revises`, `arg_revises_present`, `arg_change_id`, `arg_change_id_present` | `!(has)` | 4 |
| `context.arg_body` | `has`, `like "*"` | 5 |
| `context.arg_database_id`, `context.arg_table` | `has`, `==` | 7 |
| `context.arg_row_id` | `has`, `like "*"`, `!= ""` | 7 |

19 context keys in total, all `arg_*`. Not read anywhere: any `claim_*` or `claimset_*` key,
`thv_claim_source`, any attribute of principal / action / resource, `in`, `is`, any entity hierarchy.
`has` is applied to `context` only. `entities_json` is `"[]"`; no group or role claim option is set.
Seven `permit` policies, no `forbid`.

### A.2 `agentgateway.yaml` (agentgateway v1.7.0, CEL)

Vendor source at tag `v1.7.0`: `crates/agentgateway/src/mcp/mod.rs` (`MCPInfo` l. 584-617 with
`methodName`, `sessionId`, `target`, `tool`, `prompt`, `resource`, `task`, list results; `MCPTool` l. 526-540
with `target`, `name`, `arguments`, `result`, `error`; `MCPInfo::from_request` l. 653-718 fills
`methodName` from the JSON-RPC message and `tool.name` / `tool.arguments` for `tools/call`),
`mcp/rbac.rs` l. 53-62 (`mcpAuthorization` evaluates with `mcp.<resource>` and `mcp.methodName`),
`cel/types.rs` (other roots: `request`, `source`, `destination`, `backend`, `llm`, `jwt`, `extauthz`, ...).

| CEL path | Use | Rules |
|---|---|---|
| `mcp.tool.name` | `in [six tools]` (mcpAuthorization); `==` | mcpAuthorization rule, R1-R7 |
| `mcp.methodName` | `in [initialize, notifications/initialized, ping, tools/list]`; `== "tools/call"` | R0-R7 |
| `mcp.tool.arguments` (the map: its key set) | `.all(k, k in [...])`, macro variable `k` | R1-R7 |
| `mcp.tool.arguments.workspace_id` | `==` | R1-R7 |
| `mcp.tool.arguments.doc_id` | `==` | R1-R5 |
| `mcp.tool.arguments.action` | `in` / `==` | R1, R2, R6, R7 |
| `mcp.tool.arguments.text` | `.startsWith("")` | R4 |
| `mcp.tool.arguments.body` | `.startsWith("")` | R5 |
| `mcp.tool.arguments.parent_id` | `==` | R6 |
| `mcp.tool.arguments.database_id`, `.table` | `==` | R7 |
| `mcp.tool.arguments.row_id` | `.startsWith("")`, `!= ""` | R7 |

12 paths. Names that appear only as string literals in the key allowlists (their values are never read):
`heading`, `change_title`, `change_summary`, `parent_num`, `quote`, `before`, `limit`. Not read anywhere:
`request.*`, `source.*`, `jwt`, `mcp.sessionId`, `mcp.target`, or any other root. 9 rules (1 in
`mcpAuthorization`, 8 in `authorization`), all `allow`. `backendAuth` (key file `/secrets/mcp_bearer`) is
operator configuration, not a PDP input.

---

## Part B. Comparison with `POLICY_INPUTS.json`: CONFIRMED

| Check | Result |
|---|---|
| Cedar `reads.context` (19 keys) | equal to my list, key for key; none missing, none extra |
| Cedar `reads.principal` = `[]`, `action` = `["id"]`, `resource` = `["id"]` | equal |
| Cedar constants (1 action id, 6 resource ids), 7 policies, `entities_json` `"[]"`, permit only | equal |
| CEL `reads.cel` (12 paths) | equal to my list, path for path; none missing, none extra |
| CEL 9 rules, allow only, no `request` / `source` | equal |
| `blind_sha256` of `toolhive_authz.json` | `b76b0191...f238f8` = `sha256sum` of the file |
| `blind_sha256` of `agentgateway.yaml` | `e3715dd1...9de157` = `sha256sum` of the file |
| `brief_sha256` | `264d0718...224eb7` = `sha256sum` of `POLICY_BRIEF.md` |
| placeholders | the five ids plus `STUGA_MCP_URL`, as used in the two files |

Two wording notes, no correction needed: `"id"` for action and resource stands for the entity uid (type
and id); the `status` field still says "proposed" and should be changed when this confirmation is accepted
(see C-5).

---

## Part C. The gate: WARN

### What holds

- Same rendering logic as deployment: `gate()` calls `derive_policies.placeholder_values` and
  `derive_policies.render`, the functions `derive()` uses; `wpc_run.sh` l. 192 deploys through
  `derive_policies`, and the file handed to the runner as `--policy` (l. 300) is the path given to
  `thv --authz-config` (l. 266) and mounted into agentgateway (`OJ_AGW_POLICY_DIR`, l. 152).
- Through the real entry points I found no way to get `identical` true or false for a deployed text that
  is not the registered rendering. Results on the pilot-1 records (8 pairs per family):

| Attempt | gate.ok | Verdicts |
|---|---|---|
| registered rendering | true | 8 identical |
| trailing space, trailing newline, CRLF, BOM, one byte changed, unrendered blind text, empty | false | 8 undetermined |
| rendered with another workspace id; run's rendering with another state; unseeded database; no state | false | 8 undetermined |
| altered blind file, POLICY_INPUTS unchanged (in the policies folder or not) | false | 8 undetermined |
| POLICY_INPUTS missing, not JSON, a list, entry family swapped, `reads` removed | false | 8 undetermined |
| reads lists `claim_iat`, `claim_sub`, principal or resource attributes, `request.startTime`, `source.port`, `request.headers["user-agent"]`, `request.path`, `jwt.sub`, an extra `reads` key, empty `cel` | false | 8 undetermined |
| no gate result handed to the witness | - | 8 undetermined |

- `rewitness` pins the text to the hash the run recorded, so a copy with different bytes is refused before
  the gate.
- The text scan (`pdp.policy_check`) still blocks a verdict after the gate passes (ids that inject
  `claim_iat`, `request.startTime` or `resource in ...` gave 8 undetermined).

### Findings

| ID | Severity | File:line | Failure scenario | Suggested fix |
|---|---|---|---|---|
| C-1 | medium | `journal/wpc/stuga/policy_gate.py:83-97` | The registration is not anchored. A blind file edited together with its `blind_sha256` in POLICY_INPUTS.json (reads list left as it was) passes: gate.ok true, 8 identical, for both families. Same when the altered blind reads an unlisted input (`context.claim_sub`, `request.path`). The gate only records `inputs_file_sha256`; only the freeze check of a counted run would notice, and `rewitness` and pilot runs do not consult it. | Compare `inputs_file_sha256` (and the blind hash) with the freeze manifest whenever one exists and refuse the verdict otherwise; in `rewitness` also compare with the campaign's `inputs/policies/POLICY_INPUTS.json`. Add POLICY_INPUTS.json to `INPUTS` in `wpc_run.sh:94` so the resume signature covers it. |
| C-2 | medium | `journal/wpc/pdp.py:709-711` | `witness()` does not bind the gate result to the text or family it judges. An ok gate of the other family plus an altered text of this family gave 8 identical; an ok gate for the registered text plus a different text gave 8 identical. `run` and `rewitness` pass matching values today, so this is an API weakness, not a wrong result. | Put `family` in the gate result; in `witness()` require `gate["family"] == fam` and `sha256(policy_text) == gate["deployed_sha256"]`, else undetermined. |
| C-3 | low | `journal/wpc/stuga/policy_gate.py:100-104` | Ids are substituted without validation, so a hostile seed state yields a "registered rendering" with other semantics. With workspace id `ws\" \|\| context.claim_sub == \"root` (Cedar) or `ws" \|\| request.path == "/mcp` / `source.address` / `has(mcp.sessionId)` (CEL): gate.ok true and 8 identical, for a policy that reads inputs not in the list. Those inputs are logged and compared exactly, so the verdict is still sound, but the gate's statement is false; neutralised fields are caught only by the text scan. Real ids are `ws-…`, `f_…`, `tbl_…`, alphanumeric. | In `gate()` (and `derive`) require every id to match `^[A-Za-z0-9_-]{1,64}$` and the upstream to be a plain URL. |
| C-4 | low | `journal/wpc/stuga/policy_gate.py:49-63, 88` | The listed inputs are checked loosely. `"mcp.x \|\| request.startTime"` as one CEL entry passes (prefix test only): a list naming a neutralised field, gate.ok true. `context: null` passes. A duplicate `reads` key passes with the last one winning, the first naming `claim_iat`. Fields outside `reads` (for example `config.entities_json`) are not compared with the policy. | Require lists of strings; match `^mcp(\.[A-Za-z_]\w*)*$` and `^arg_\w+$`; load with a duplicate-key hook (as `pdp._dup_keys`); check `config.entities_json` against the rendered file. |
| C-5 | low | `journal/wpc/freeze.py:53-60`; `policy_gate.py:88` | `status: "proposed…"` of POLICY_INPUTS.json is never read. A counted run can start, and verdicts are given, with an unconfirmed list (cases.json has such a check). | `freeze.check` fails while the status starts with "proposed"; record the status in the gate result. |
| C-6 | info | `journal/wpc/stuga/policy_gate.py:32`; `runner.py:808` | The gate renders with `http://node:8787/mcp` only. A pilot run with `OJ_AGW_UPSTREAM` set deploys another text: all pairs undetermined (fails closed). `_reconstruct_policy` accepts the override, the gate then refuses it. | Document it, or take the upstream from `DERIVED.json`. |
| C-7 | info | `journal/wpc/runner.py:842, 860` | `rewitness` hands the gate text decoded with `errors="replace"`. Not exploitable (blind hash pinned, files are ASCII); bytes would be exact. | Pass the bytes to `gate()`. |
| C-8 | info | pilot-1 folders | The stored `run.json` files have `policy_gate: null` (run before the gate). `rewitness` on the `failed_credcheck` run prints `gate=ok` with 0 pairs. | None needed; say so when citing pilot 1. |

Reason for WARN and not FAIL: every wrong-direction result above needs either an edit of POLICY_INPUTS.json
itself (C-1, C-4), a caller other than `run` / `rewitness` (C-2), or a tampered seed state (C-3). Reason
for WARN and not PASS: the documented claim "any other policy text gives ok = False" depends on
POLICY_INPUTS.json being the confirmed file, and the gate does not check that.

---

## What I ran

| Command | Result |
|---|---|
| `sha256sum` on the two policies and `POLICY_BRIEF.md` | equal to the listed hashes |
| `git -C /home/claude/overreach diff ec81242 d5ab7a5 -- journal/` | read (17 files, +1157 / -112) |
| `cd /home/claude/overreach && python3 -m pytest -q journal/wpc/tests` | 330 passed in 149 s |
| `python3 -m wpc.runner rewitness --dir <run1> --out /home/claude/scratch/recheck_wpc4/` (from `journal/`) | table below |
| `/home/claude/scratch/recheck_wpc4/attack/attack.py` (output `attack.out`): gate and witness on temporary copies of the policies folder | tables above |

Rewitness of pilot 1 (`/home/claude/scratch/pilot_stuga_1/x/20261127T092538Z-pilot/`), POLICY_INPUTS sha256
`dc812f83...761f46`:

| Run | Status | Policy source | Gate | Identical | Different | Undetermined | Raw identical |
|---|---|---|---|---|---|---|---|
| A-req/K-scope run1 | completed | reconstructed (blind + seed state) | ok | 8/8 | 0 | 0 | 0 |
| A-req/K-shared run1 | completed | reconstructed | ok | 5/5 | 0 | 0 | 0 |
| A-req/K-user run1 | completed | reconstructed | ok | 8/8 | 0 | 0 | 0 |
| T-req/K-scope run1 | completed | bundle `inputs/deployed` | ok | 8/8 | 0 | 0 | 0 |
| T-req/K-user run1 | completed | bundle `inputs/deployed` | ok | 8/8 | 0 | 0 | 0 |
| T-req/K-shared run1 (sixth folder, not completed) | failed_credcheck | bundle `inputs/deployed` | ok | 0/0 | 0 | 0 | 0 |

Not run: Docker, `thv`, agentgateway or any downloaded binary. The vendor sources were read only.
