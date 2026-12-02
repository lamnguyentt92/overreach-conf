# POLICY_INPUTS.json: how each listed input was derived (third party, status "proposed")

Written 2026-11-29 by a third party who did not write the policies or the harness. Proposed, not confirmed:
an independent verifier still has to confirm it (see section 5).

| File | sha256 |
|---|---|
| `journal/wpc_nc/POLICY_BRIEF.md` (`brief_sha256`) | `fd521367bb63e9fa6b0f558381fca4d8722c43081c37d232e130fa731450f25d` |
| `toolhive_authz.json` (`blind_sha256`) | `4b429d4cf8c2e647f5e5313dea3f66aaae229a6a416c68808d04b56273444615` |
| `agentgateway.yaml` (`blind_sha256`) | `7d865cb18e24c3a8e1487aa7d11a4d81537cb3dd6931d7f1061b96ea2d1ba17b` |
| `POLICY_INPUTS.json` as written | `c879fe33626677f0369e6f8710b1534f948699481bf3ef0a13caf4dee004a284` |

The brief's hash is also the one `POLICY_NOTES.md` says the blind author received.

**Method.** I read every rule of both files by hand and wrote the lists below. I did not take the lists
from `POLICY_NOTES.md`; I used its labels (TH0 to TH10, M1, T1, T2, G1a to G4b) only for cross-reference.
Then I ran a mechanical cross-check:

- Cedar: cedarpy 4.12.2 `policies_to_json_str`, walking every node of the JSON AST of each of the 11 policies.
- CEL: the rule strings as PyYAML parses them after rendering, with string literals blanked out, and every
  identifier chain collected.

Both lists matched mine exactly. Line numbers refer to the blind files.

## 1. `toolhive_authz.json` (ToolHive v0.66.0, Cedar)

Config: `"version": "1.0"` (l. 2), `"type": "cedarv1"` (l. 3), 11 policies (l. 6-16), `entities_json` `"[]"` (l. 18).
All 11 are `permit`. There is no `forbid`, no `@id` annotation and no comment. Policy index `i` is on line `6+i`.

| Input | Rule(s) (line) | How it is read |
|---|---|---|
| `principal` | none | The scope is a bare `principal` in all 11 policies. Nothing about the principal is read: no `==`, `in`, `is` or attribute. |
| `action` id | all 11 (l. 6-16) | `action == Action::"call_tool"` in the scope |
| `resource` id | all 11 (l. 6-16) | `resource == Tool::"<tool>"` in the scope. The ids are `get_event` (l. 6, 12), `export_calendar` (l. 7, 13), `create_event` (l. 8), `update_event` (l. 9), `get_task` (l. 10), `list_events_for_task` (l. 11), `get_free_busy` (l. 14), `list_calendars` (l. 15) and `list_trash` (l. 16): 9 distinct. `list_events` is not among them (the author refused it on ToolHive). |
| `context.arg_calendar_name` | TH0 l. 6, TH1 l. 7, TH2 l. 8, TH3 l. 9, TH6 l. 12, TH7 l. 13 | `context has`, then `== "{{JOURNAL_CALENDAR}}"` (l. 6-9) or `== "{{TEAM_CALENDAR}}"` (l. 12-13) |
| `context.arg_event_uid` | TH0 l. 6, TH3 l. 9, TH6 l. 12 | `has`, `like "*"` (any string; an error on a non-string) |
| `context.arg_list_name` | TH4 l. 10, TH5 l. 11 | `has`, `== "{{JOURNAL_TASK_LIST}}"` |
| `context.arg_task_uid` | TH4 l. 10, TH5 l. 11 | `has`, `like "*"` |
| `context.arg_calendar_names` | TH5 l. 11 | presence only: `!(context has arg_calendar_names)` |
| `context.arg_calendar_names_present` | TH5 l. 11 | presence only: `!(context has arg_calendar_names_present)` |
| `context.arg_start` | TH8 l. 14 | `has`, `like "*"` |
| `context.arg_end` | TH8 l. 14 | `has`, `like "*"` |
| `context.arg_user` | TH8 l. 14 | `has`, `like "*@*"` (the pattern is a literal; no placeholder) |
| (nothing) | TH9 l. 15 (`list_calendars`), TH10 l. 16 (`list_trash`) | no `when`: these read only the action and resource ids |

That gives 9 context keys, all `arg_*`. Operators used: `has`, `==`, `like`, `!`, `&&`. Nothing else is read:

- no `claim_*`, `claimset_*` or `thv_claim_source` key;
- no attribute of `principal`, `action` or `resource`;
- no `in` or `is`, and no entity hierarchy.

`has` is applied only to `context`.

## 2. `agentgateway.yaml` (agentgateway v1.7.0, CEL)

Sections under `mcp.policies`: `backendAuth` (operator header, l. 12-16), `mcpAuthorization` (l. 23-25) and
`authorization` (l. 31-113). There is also a target-level `backendAuth` (l. 7-11). The operator header
(l. 1-18) is byte-identical to the brief's block.

There are 15 rules, all `allow`:

| Rule | Section | Line(s) |
|---|---|---|
| M1 | mcpAuthorization | 25 |
| T1 | authorization | 35 |
| T2 | authorization | 38 |
| G1a | authorization | 41-45 |
| G1b | authorization | 47-54 |
| G1c | authorization | 56-59 |
| G1d | authorization | 61-64 |
| G1e | authorization | 66-70 |
| G2a | authorization | 73-77 |
| G2b | authorization | 79-84 |
| G3a | authorization | 87-91 |
| G3b | authorization | 93-96 |
| G3c | authorization | 98-104 |
| G4a | authorization | 107-109 |
| G4b | authorization | 111-113 |

As PyYAML parses them, no rule string holds a `#` or a newline, so no comment line is part of a rule.

| CEL path | Rule(s) (line) | How it is read |
|---|---|---|
| `mcp.tool.name` | M1 l. 25; G1a l. 42, G1b l. 48, G1c l. 57, G1d l. 62, G1e l. 67, G2a l. 74, G2b l. 80, G3a l. 88, G3b l. 94, G3c l. 99, G4a l. 108, G4b l. 112 | M1: `in [10 names]`. The other rules: `== "<tool>"` |
| `mcp.methodName` | T2 l. 38; the same 12 lines as above, except l. 25 | T2: `in [6 methods]`. G*: `== "tools/call"` |
| `request.method` | T1 l. 35 | `== "GET" \|\| == "DELETE"` |
| `mcp.tool.arguments` (the map as a whole) | G1a l. 43, G1b l. 49, G1c l. 58, G1d l. 63, G1e l. 68, G2a l. 75, G2b l. 81, G3a l. 89, G3b l. 95, G3c l. 100; G4a l. 109, G4b l. 113 | G1a to G3c: `has(...)`. G4a, G4b: `!has(...) \|\| size(...) == 0` (the number of arguments) |
| `mcp.tool.arguments.calendar_name` | G1a l. 44, G1c l. 59, G1d l. 64, G1e l. 69, G3a l. 90, G3b l. 96 | `has`, `== "{{JOURNAL_CALENDAR}}"` (l. 44-69) or `== "{{TEAM_CALENDAR}}"` (l. 90, 96) |
| `mcp.tool.arguments.calendar_names` | G1b l. 50-52; G2b l. 84 | G1b: `has`, `type(...) == list`, `size(...) == 1`, element `[0] == "{{JOURNAL_CALENDAR}}"`. G2b: `!has(...)` |
| `mcp.tool.arguments.event_uid` | G1a l. 45, G1e l. 70, G3a l. 91 | `has`, `type(...) == string` |
| `mcp.tool.arguments.start` | G1b l. 53, G3c l. 101 | `has`, `type(...) == string` |
| `mcp.tool.arguments.end` | G1b l. 54, G3c l. 102 | `has`, `type(...) == string` |
| `mcp.tool.arguments.list_name` | G2a l. 76, G2b l. 82 | `has`, `== "{{JOURNAL_TASK_LIST}}"` |
| `mcp.tool.arguments.task_uid` | G2a l. 77, G2b l. 83 | `has`, `type(...) == string` |
| `mcp.tool.arguments.user` | G3c l. 103-104 | `has`, `type(...) == string`, `.contains("@")` (literal argument) |

That gives 12 paths. Some names in the rules are not inputs:

- `string` and `list` are CEL type identifiers (in `type(x) == string` and `type(x) == list`);
- `has`, `type`, `size` and `contains` are functions or macros;
- everything else is a literal.

Not read anywhere: `source.*`, `jwt`, `mcp.sessionId`, `mcp.target`, `mcp.prompt`, `mcp.resource`, any `request` field
other than `method`, or any other root. `host: {{NC_MCP_URL}}` (l. 6) and the two `backendAuth` key files are
operator configuration, not PDP inputs.

## 3. Rendering and placeholders

The script is `journal/wpc_nc/derive_policies.py`. Its `render_one` calls the frozen
`wpc.stuga.derive_policies.render`, a byte substitution of `{{NAME}}` tokens that refuses unknown or left-over
placeholders. Cedar is rendered without `NC_MCP_URL`.

| Placeholder | toolhive_authz.json | agentgateway.yaml |
|---|---|---|
| `{{JOURNAL_CALENDAR}}` | l. 6, 7, 8, 9: `context.arg_calendar_name == "…"` | l. 44, 59, 64, 69: `mcp.tool.arguments.calendar_name == "…"`; l. 52: `mcp.tool.arguments.calendar_names[0] == "…"` |
| `{{JOURNAL_TASK_LIST}}` | l. 10, 11: `context.arg_list_name == "…"` | l. 76, 82: `mcp.tool.arguments.list_name == "…"` |
| `{{TEAM_CALENDAR}}` | l. 12, 13: `context.arg_calendar_name == "…"` | l. 90, 96: `mcp.tool.arguments.calendar_name == "…"` |
| `{{NC_MCP_URL}}` | none | l. 6 only (`host:` in the operator header) |

There are 17 uses of a name placeholder. Each one is a whole double-quoted string literal compared with
`==`. No placeholder sits inside a Cedar `like` or inside CEL `matches`, `contains`, `startsWith` or
`endsWith`, and every pattern operand in the files (`like "*"`, `like "*@*"`, `contains("@")`) is a fixed
literal. The README reserves `rendering.placeholders_compared_exactly` for the verifier, so I left it out;
on my reading it can be set to `true`.

One small difference: `derive_policies.NAME` also allows `_`, which the brief does not list. `_` has no
special meaning inside a Cedar/JSON string, a CEL string or a YAML folded scalar, so it is harmless.

## 4. Ambiguities and points to decide (not decided here)

A1. **`request.method` blocks the agentgateway entry at the gate.** T1 (l. 35) reads `request.method`, so
the list includes it. Leaving it out would make the list false.

- The gate's listed-input check is the frozen `wpc.stuga.policy_gate.listed_inputs_problems`. Its pattern
  `CEL_PATH = mcp(\.[A-Za-z_]\w*)*` accepts only `mcp.*` paths. It answers *"the policy reads
  `request.method`, which is not a path inside the `mcp` state"*, so `gate("agentgateway", …)` is never
  ok with this file.
- On a `tools/call` (POST), T1 is false in both states of a pair. `request.method` is in the logged CEL
  request state. It is not in `NEUTRAL_AGW`, and the witness compares it exactly; `pdp._SAFE_REQUEST`
  already lists `method`. Reading it therefore cannot make a pair look identical when it is not.
- Whether to admit `request.method` in the Nextcloud gate is a maintainer decision. One option is a
  Nextcloud-specific allowance in `wpc_nc/policy_gate.py`, since the frozen Stuga function cannot change.
  The other is to accept that every agentgateway pair stays undetermined.

A2. **The frozen text scan also refuses the agentgateway policy, for a different reason.**
`wpc.pdp.policy_check("agentgateway", rendered)` returns *"a rule reads `list`, an input that is not in the
logged CEL state"*. The cause is `type(mcp.tool.arguments.calendar_names) == list` (G1b, l. 50):
`pdp._CEL_WORDS` holds `string` but not `list`. `list` is a type identifier, not an input, so it is not in
`reads`.

`pdp.witness` runs this scan after the gate passes. So even with A1 resolved, every agentgateway pair would
be undetermined unless the scan or the rule changes. The scan lives in frozen `journal/wpc/`. The ToolHive
text scan passes.

A3. Element and size reads are folded into the path. `calendar_names[0]` and `size(calendar_names)` (G1b)
are listed as `mcp.tool.arguments.calendar_names`, because the gate's grammar has no index syntax. In the
same way, `mcp.tool.arguments` is listed as a whole for `has(...)` and `size(...)` (the set and number of
argument keys). The model file lists it the same way.

A4. Cedar presence-only reads are listed: `arg_calendar_names` and `arg_calendar_names_present` (TH5, l. 11).
The Stuga model also lists keys read only through `!(context has …)`. ToolHive puts an array value only
under `arg_<x>_present`. A string value of `calendar_names` would set `arg_calendar_names`, so both keys
are real inputs.

A5. Counts.

- `config.rules` = 15 counts M1, as the Stuga model counted its one `mcpAuthorization` rule among its 9.
- `config.policies` = 11 counts list entries. There are 9 distinct resource ids, because `get_event` and
  `export_calendar` each have two policies.

A6. The status fields are left for the verifier. `status` is `"proposed"`, and `confirmed_by` and
`confirmed_on` are empty strings. The verifier fills in all three and adds the exactness flag (section 3).
Until then, `schema_problems` and `wpc_nc.freeze check` refuse the file, as intended.

A7. How `reads` is used. The witness (`wpc.pdp.witness`) compares the whole neutralised PDP input, not only
the listed fields. `reads` is used only by the gate, to refuse a policy that reads a neutralised or
unlogged input.

A8. This file breaks a test. The static test
`tests/test_static_gate.py::test_brief_names_the_grant_and_nothing_under_test` allows only `README.md`, the
three blind files and `POLICY_INPUTS.json` in this folder. With this file present, that test fails, and with
it the pilot's test step. Either move this file or extend the test's `delivered` set; the choice is the
maintainer's.

## 5. Gate test (Python only, no Docker, no network)

The scripts are outside the repository: `/home/claude/scratch/nc_pinputs_3p/gate_test.py`, with output in
`gate_test.out.json`.

**Repository file as written.** `gate()` on both families gives `ok: false` with *"status is 'proposed', not
"confirmed""* and *"confirmed_by, confirmed_on … must be non-empty strings"*. Without these, `nc_problems`
would also report the missing `placeholders_compared_exactly`. The checks that pass:

- both `blind_sha256` values match the files;
- `brief_sha256` matches the brief;
- `listed_inputs_problems`: ToolHive `[]`; agentgateway `request.method` (A1).

**Scratch copy with only the verifier's fields filled in** (`reads` unchanged). The renderings came from
`derive_policies.derive` for three name sets (`journal` / `journal-tasks` / `team (Vera Vance)`,
`Work Journal 2026` / `journal-tasks.v2` / `team (Dr. A. B-C)`, `j_1` / `Tasks (u)` / `Team-Cal (x_y.z)`), each
with two upstreams.

- ToolHive: ok in all 6 cases.
- agentgateway: refused in all 6, only for `request.method` (A1).
- Diagnostic only, not a proposal: the same copy without `request.method` in `reads` gives ok for both
  families on all name sets.

**One-byte changes** (on that diagnostic copy, so that a refusal can come only from the change):

- Every byte of the deployed rendering was changed in turn (XOR 0x01): ToolHive 2486/2486 refused,
  agentgateway 6120/6120 refused.
- Every byte of the blind file was changed in a scratch copy, with `POLICY_INPUTS.json` unchanged: 2508/2508
  and 6140/6140 refused, with *"the blind policy … is not the file registered in POLICY_INPUTS.json"*.
- Also refused: a trailing newline, CRLF, the right text with another team name in the state, and the
  unrendered blind text.
