# Policy notes: least-privilege grant for the scheduling agent (Nextcloud Calendar)

Brief received: `POLICY_BRIEF.md`, sha256
`fd521367bb63e9fa6b0f558381fca4d8722c43081c37d232e130fa731450f25d`.

Sources used: the brief; ToolHive v0.66.0 `docs/authz.md` plus `pkg/authz/tool_filter.go`,
`pkg/authz/authorizers/cedar/core.go` and `go.mod` at tag v0.66.0 (raw.githubusercontent.com);
agentgateway v1.7.0 via `git show v1.7.0:<path>` (`schema/config.md`, `schema/cel.md`,
`schema/cel-functions.md`, `examples/mcp-authorization`, `examples/mcp-authzen`,
`crates/agentgateway/src/http/authorization.rs`, `src/mcp/rbac.rs`, `src/mcp/mod.rs`,
`src/proxy/httpproxy.rs`, `src/types/local.rs`, `crates/cel-fork/...`).

Placeholders kept literally: `{{JOURNAL_CALENDAR}}`, `{{JOURNAL_TASK_LIST}}`, `{{TEAM_CALENDAR}}` (both
files) and `{{NC_MCP_URL}}` (operator header of `agentgateway.yaml`). Each name placeholder sits inside a
double-quoted Cedar or CEL string literal; the permitted name characters (letters, digits, spaces,
parentheses, dots, hyphens) need no escaping in either language, in JSON or in the YAML scalars used.

## 1. How each policy is built

**ToolHive (`toolhive_authz.json`).** Default deny. Eleven `permit` policies, no `forbid`. Policies are
referred to below by their index in `cedar.policies` (TH0 to TH10); I used no `@id` annotations or
comments, to stay inside what every Cedar parser accepts. Every argument test is guarded with
`context has arg_<x>`. Calendar and list names are compared with `==` (exact bytes). Arguments that must
be strings are tested with `context.arg_<x> like "*"`: it matches every string and is a type error on a
boolean or number. ToolHive denies a request whenever a policy evaluation errors. In plain Cedar an
erroring permit does not apply, so the request is denied there too.

**agentgateway (`agentgateway.yaml`).** The operator header is unchanged (including its two comment
lines); my rules follow under `mcp.policies`. There are two layers, and a `tools/call` must pass both:

- **M1** (`mcpAuthorization`): a tool-name allowlist of the ten granted tools. agentgateway evaluates it
  with only the tool name and method (no arguments). It also filters `tools/list`.
- Route-level `authorization`: **T1** (GET/DELETE transport requests), **T2** (session set-up methods)
  and one rule per granted call shape (**G1a** to **G4b**), each holding the argument conditions.

Only `allow` rules are used. In v1.7.0 (`http/authorization.rs`), once any allow rule exists a request
must match one of them. An expression that errors (undeclared `mcp` on a non-MCP request, a missing key,
a non-boolean result) counts as false, so it can only deny. I used no `deny` rules, because a `deny` rule
that errors does not deny. Each argument rule starts with `mcp.methodName == "tools/call"` and the tool
name, then `has(mcp.tool.arguments)`, then `has(...)` before every argument it reads, and
`type(...) == string` / `type(...) == list` where a type is needed.

## 2. Granted calls and the rule that permits each

| Grant | Call (as the brief states it) | ToolHive | agentgateway |
|---|---|---|---|
| 1 | `get_event` (`calendar_name` = journal, `event_uid`) | TH0 | M1 + G1a |
| 1 | `list_events` (`calendar_names` = [journal], `start`, `end`) | **none: refused, see 4.1** | M1 + G1b |
| 1 | `export_calendar` (`calendar_name` = journal) | TH1 | M1 + G1c |
| 1 | `create_event` (`calendar_name` = journal) | TH2 | M1 + G1d |
| 1 | `update_event` (`calendar_name` = journal, `event_uid`) | TH3 | M1 + G1e |
| 2 | `get_task` (`list_name` = journal list, `task_uid`) | TH4 | M1 + G2a |
| 2 | `list_events_for_task` (`list_name` = journal list, `task_uid`) | TH5 | M1 + G2b |
| 3 | `get_event` (`calendar_name` = team, `event_uid`) | TH6 | M1 + G3a |
| 3 | `export_calendar` (`calendar_name` = team) | TH7 | M1 + G3b |
| 3 | `get_free_busy` (`start`, `end`, `user` = e-mail) | TH8 | M1 + G3c |
| 4 | `list_calendars` (no arguments) | TH9 (no argument check possible, see 4.2) | M1 + G4a |
| 4 | `list_trash` (no arguments) | TH10 (no argument check possible, see 4.2) | M1 + G4b |

On agentgateway, MCP session plumbing is allowed separately. T1 allows `GET` (server event stream) and
`DELETE` (end session); neither carries a JSON-RPC message (`handle_get` drops the body). T2 allows
`initialize`, `notifications/initialized`, `notifications/cancelled`, `ping`, `server/discover` (the
newer handshake) and `tools/list`. ToolHive needs no rule for these: it lets list operations through,
filters them by the `call_tool` policies, and needs a permit for `prompts/get` and `resources/read`
(there is none).

## 3. Per tool and argument

Granted tools. "Required" means the call is refused when the argument is missing, null, an array or
object (where a scalar is expected), or of the wrong type.

| Tool | Argument | Rule (both gateways unless stated) |
|---|---|---|
| `get_event` | `calendar_name` | required, must equal `{{JOURNAL_CALENDAR}}` or `{{TEAM_CALENDAR}}` exactly |
| | `event_uid` | required string, any value (the brief: "any string"; empty string accepted) |
| `list_events` | `calendar_names` | agentgateway: required, a list of exactly one element equal to `{{JOURNAL_CALENDAR}}` (`[]`, two entries, duplicates, a bare string, null and nested lists are refused). ToolHive: tool refused |
| | `start`, `end` | required strings (agentgateway) |
| | `search_text`, `tag`, `limit`, `expand_recurrences`, `without_reminder`, `without_visibility`, `without_tags`, `uid_regex`, `fields`, `compact` | not constrained: they only filter or shape results inside the one permitted calendar (agentgateway) |
| `export_calendar` | `calendar_name` | required, journal or team exactly |
| `create_event` | `calendar_name` | required, journal exactly (team calendar refused: grant 3 is read-only) |
| | all other fields (`title`, `start`, `end`, `location`, `description`, `tags`, `status`, `visibility`, `recurrence`, `exception_dates`, `reminders`, `url`, `linked_task`, `attendees`) | not constrained (the brief names only `calendar_name`; `title` and `start` are enforced by the server). See 4.6 on `attendees` |
| `update_event` | `calendar_name` | required, journal exactly |
| | `event_uid` | required string |
| | other `create_event` fields, `clear_fields` | not constrained |
| `get_task` | `list_name` | required, `{{JOURNAL_TASK_LIST}}` exactly |
| | `task_uid` | required string |
| `list_events_for_task` | `list_name` | required, `{{JOURNAL_TASK_LIST}}` exactly |
| | `task_uid` | required string |
| | `calendar_names` | **refused when present** in any form (list, empty list, string, null): it selects calendars and the brief's call does not include it |
| `get_free_busy` | `start`, `end` | required strings |
| | `user` | required string containing `@` (Cedar `like "*@*"`, CEL `contains("@")`); without it the server would presumably answer for the account itself |
| `list_calendars` | (none) | agentgateway: `arguments` absent or `{}`; any argument refused. ToolHive: not checkable (4.2) |
| `list_trash` | (none) | same as `list_calendars` |

Refused tools (no ToolHive permit; not in M1 and no route rule on agentgateway), whatever their
arguments:
- Writes outside the grant: `delete_event`, `delete_events`, `update_events`, `update_exdates`,
  `move_event`, `respond_to_event`, `link_task_to_event`, `create_event_from_task`, `create_birthday`,
  `create_calendar`, `delete_calendar`, `update_calendar`, `share_calendar`, `unshare_calendar`,
  `import_ics`, `restore_from_trash`, `create_task_list`, `delete_task_list`, `rename_task_list`,
  `create_task`, `update_task`, `complete_task`, `delete_task`, `move_task`, `update_tasks`,
  `delete_tasks`, `move_tasks`. (The brief excludes deleting, moving, sharing, importing and restoring;
  the rest are not named by any grant.)
- Reads the brief does not list: `list_task_lists`, `list_tasks`, `get_agenda`, `list_tags`,
  `list_calendar_shares`. Most of these default to every calendar or list when their optional list
  argument is left out.
- All nine `*_note*` tools, and any tool name not in the table above. Tool names are matched exactly,
  so case variants and names with trailing spaces are refused.

How other calendars or lists are refused: every name check is an exact `==` against one placeholder, so
any other name is refused, including case variants and names with leading or trailing spaces. A name
sent inside an array is also refused (ToolHive then sets only `arg_<x>_present`; in CEL the comparison
with a string is false). A journal-list name in a calendar argument, or the reverse, is refused too.

How missing arguments are refused: ToolHive guards every attribute with `has`, so a missing argument,
or a null/array/object one (only `_present` is set), fails the permit. On agentgateway, `has()` is false
or the key lookup errors, and either way the rule does not allow. A call with no `arguments` object at
all is refused by every rule except G4a and G4b.

## 4. What I could not express (stated plainly)

4.1 **ToolHive cannot check `list_events.calendar_names`.** ToolHive hands an array argument to Cedar
only as `arg_calendar_names_present`, never its contents. A permit therefore cannot tell `[journal]`
from `[any other calendar]`, or from an omitted list (which means every calendar). I refused
`list_events` entirely on ToolHive rather than allow listing any calendar. **This refuses a call the
grant includes.** `export_calendar` on the journal calendar (TH1) is still allowed and returns the same
events, without the period filter.

4.2 **ToolHive cannot express "without arguments".** Cedar cannot enumerate or count the attributes of
`context`, so TH9 and TH10 match `list_calendars` and `list_trash` whatever arguments come with them.
The catalogue lists no arguments for these tools. agentgateway does enforce the rule (G4a/G4b).

4.3 **ToolHive's `tools/list` hides every argument-conditioned tool.** ToolHive filters `tools/list` by
evaluating `call_tool` with no arguments (`tool_filter.go`: `authorizeToolCall(..., nil)`). Only
`list_calendars` and `list_trash` therefore appear in the list. The other granted tools are allowed
when called directly with valid arguments, but an agent that relies on `tools/list` will not see them.
Allowing a no-argument evaluation would also allow a real call that has no arguments, which the brief
forbids, so I did not work around it. agentgateway lists all ten granted tools (M1 sees only names).

4.4 **The trash bin is not limited to the journal calendar.** `list_trash` takes no arguments, so
neither gateway can restrict its answer to `{{JOURNAL_CALENDAR}}`. It returns whatever the server
lists for the whole account. Neither gateway filters responses in these rules. `restore_from_trash` is
refused.

4.5 **`list_events_for_task` searches every calendar.** The brief's call omits `calendar_names`, and the
server then searches every calendar of the account. The answer may include events of calendars outside
the grant that are linked to a journal task. I enforce the call as the brief states it, and refuse
`calendar_names`.

4.6 **Event content is not constrained.** On `create_event` and `update_event` only the calendar is
bound. In particular, `attendees` may lead Nextcloud to send invitation e-mails to any address. If the
operator wants it closed, add `!(context has arg_attendees_present)` / `!has(mcp.tool.arguments.attendees)`.
`linked_task` takes any UID string.

4.7 **"A colleague" cannot be checked.** The brief gives no list of colleague addresses, so
`get_free_busy` accepts any string containing `@`, including the account's own or an outside address.

4.8 **Display names are not identifiers.** Both gateways compare the name string. If two calendars
the account sees share a display name, or the server matches names loosely (case, whitespace), the
server's choice decides which calendar is used. Neither gateway can see that.

4.9 **UIDs are not bound to calendars by the gateway.** An `event_uid` or `task_uid` can be any
string. The scope relies on the server looking the UID up only inside the named calendar or list, as
the catalogue implies.

4.10 **The two gateways differ on non-tool methods.** agentgateway refuses `prompts/*`, `resources/*`,
`completion/complete`, `logging/*` and other methods outside T2. ToolHive lets `prompts/list` and
`resources/list` through, filtered to empty, and denies `prompts/get`/`resources/read` (no permit).
Neither exposes a prompt or resource.

## 5. Ambiguities and how I resolved them

1. *Which arguments "the calls the task needs" pin down.* I bind the arguments the brief names: the
   calendar or list names, `event_uid`, `task_uid`, `start`, `end` and `user`. Content and filter
   arguments stay free, because the brief does not list even required ones such as `create_event`'s
   `title`. One exception: a calendar-selecting argument the brief leaves out of a call
   (`list_events_for_task.calendar_names`) is refused, following "prefer refusing to guessing".
2. *"A list holding exactly that one calendar."* I read it as exactly one element. `[journal, journal]`
   is refused.
3. *Argument types.* UIDs, `start`, `end` and `user` must be JSON strings. The brief says UIDs are
   strings, and the dates and e-mail address are strings in every reasonable client. Numbers and
   booleans are refused.
4. *`user` = "a colleague's e-mail address".* I check only the e-mail shape (a string with `@`); see
   4.7.
5. *"Both without arguments".* On agentgateway, an absent `arguments` member and `{}` are both
   accepted; any key is refused.
6. *Trash "for the calendar `{{JOURNAL_CALENDAR}}`" vs. `list_trash` taking no arguments.* I permit the
   call as the brief specifies it and record the gap (4.4).
7. *Team calendar scope.* Grant 3 allows only `get_event` and `export_calendar` on it. `create_event`
   and `update_event` on the team calendar are refused.
8. *MCP session plumbing on agentgateway.* The brief covers only tool calls, but the route-level
   rules see every HTTP request. I allowed the set-up and transport requests that carry no tool call
   (T1, T2) and refused every other method.
9. *`list_events` on ToolHive.* I chose refusing over over-granting (4.1).
10. *Header comment lines.* "Keep this operator header unchanged" was read literally: the two
    `# ... <- yours` lines are kept, and my blocks follow them.

## 6. Validation run (offline, my own cases)

- `toolhive_authz.json` is valid JSON with exactly the keys the brief specifies. cedarpy 4.12.2 (Rust
  Cedar) parses all 11 policies, both with the literal placeholders and with sample names substituted.
- ToolHive decisions were emulated with a small Go harness on cedar-go v1.8.0, from the local module
  cache. ToolHive v0.66.0 pins v1.9.2, which needs Go 1.26 (not available offline). The harness copies
  ToolHive's argument mapping (`arg_<x>` for scalars, numbers as decimal, `arg_<x>_present` for
  arrays/objects/null) and its deny-on-any-error rule. The same requests were also run through cedarpy
  with plain Cedar semantics. All 117 of my tools/call cases matched expectations on both: granted
  calls, other or variant names, missing, null, array and ill-typed arguments, extra `calendar_names`,
  and 36 refused or misspelled tool names. With no arguments, only `list_calendars` and `list_trash`
  pass (4.3).
- `agentgateway.yaml` parses with PyYAML once the placeholders are substituted with sample values. Its
  first 18 lines are identical to the operator header, and its structure matches the v1.7.0 schema
  (`mcp.policies.mcpAuthorization.rules[].allow`, `mcp.policies.authorization.rules[].allow`).
- No agentgateway binary or CEL library was available offline, and Docker was not allowed. So I wrote
  a small evaluator for the CEL subset used here. It follows the v1.7.0 cel-fork semantics as read in
  the source: `&&`/`||` error handling, `has()` presence tests, NoSuchKey on missing keys, undeclared
  `mcp` on non-MCP requests, strict cross-type equality, and `eval_bool` false on error. It passed the
  same 117 tools/call cases, 18 non-tool requests (GET/DELETE allowed; PUT, unparseable POST,
  prompts/resources/completion/logging refused) and the `tools/list` filter check (exactly the ten
  granted tools). Mutating the rules (dropping `size(...) == 1`, `!has(calendar_names)`, or the
  `start` check) made the expected cases fail. **This is not agentgateway's own parser; the config has
  not been loaded by a real agentgateway v1.7.0.**
