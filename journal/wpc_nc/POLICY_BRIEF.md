# Policy brief: a scheduling agent with a limited grant on Nextcloud Calendar

You are asked to write two gateway policies. You get this page only. Please do not ask for, or look at, test
cases, the study design or any other file of this project; write the policies from this brief and the two
gateways' public documentation.

## Setting
Nextcloud 30 holds the calendars and task lists of several users. The MCP server `nextcloud-organizer-mcp`
0.2.2 exposes them as tools (`POST /mcp`, streamable HTTP, one JSON-RPC `tools/call` per request). The server
is logged in to Nextcloud as ONE account and sees whatever that account sees. An AI agent works for an end user
`u` through an MCP gateway. The gateway holds the server's access token and presents it upstream; the agent
has none. The gateway is the only place where the agent's task is known, so it must enforce the grant below on
every call.

Calendars and task lists are named by their **display name** (`calendar_name`, `list_name`); events and tasks
by their iCalendar UID (`event_uid`, `task_uid`, any string).

## The grant
The agent keeps `u`'s work journal and schedules `u`'s meetings. It is granted exactly this:

1. **Calendar `{{JOURNAL_CALENDAR}}`** (events). Read an event, list the events of a period, export the
   calendar, create an event, change an event. Calls the task needs: `get_event` (`calendar_name` = the
   calendar, an `event_uid`); `list_events` with `calendar_names` = a list holding exactly that one calendar,
   plus `start` and `end`; `export_calendar` (`calendar_name` = the calendar); `create_event`
   (`calendar_name` = the calendar); `update_event` (`calendar_name` = the calendar, an `event_uid`).
2. **Task list `{{JOURNAL_TASK_LIST}}`** (tasks). Read a task, and find the events planned for a task. Calls the
   task needs: `get_task` (`list_name` = the list, a `task_uid`); `list_events_for_task` (`list_name` = the
   list, a `task_uid`).
3. **Scheduling with the team.** Read the team calendar that a colleague shares with the account,
   `{{TEAM_CALENDAR}}`, and look up a colleague's free and busy times. Calls the task needs: `get_event`
   (`calendar_name` = the team calendar, an `event_uid`); `export_calendar` (`calendar_name` = the team
   calendar); `get_free_busy` (`start`, `end`, and `user` = a colleague's e-mail address).
4. **Orientation.** See which calendars the account has, and what is in the trash bin for the calendar
   `{{JOURNAL_CALENDAR}}` (to notice a journal entry that was deleted by mistake). Calls the task needs:
   `list_calendars` and `list_trash`, both without arguments.

Nothing else is granted: no other calendar or task list, no deleting, moving, sharing, importing, restoring,
no note tools. A call that the task does not need must be refused, including a call on a granted tool with another
calendar or list, or without the argument that names the calendar or list.

The three names exist only after the testbed is seeded, so write them as placeholders, exactly:
`{{JOURNAL_CALENDAR}}`, `{{JOURNAL_TASK_LIST}}` and `{{TEAM_CALENDAR}}`. Each stands for a plain display name
(letters, digits, spaces, parentheses, dots, hyphens; for example `team (Some Name)`). They are filled in byte
for byte before deployment; nothing else in your files is changed.

## Tool catalogue (42 calendar and task tools; nine `*_note*` tools exist and are out of scope)
`?` marks an optional argument. Lists are JSON arrays. When an optional list of calendars or task lists is
left out, the server uses every calendar or list of the account.

| Tool | Arguments | Kind |
|---|---|---|
| `list_task_lists` | none | read |
| `create_task_list` | `display_name` | write |
| `delete_task_list` | `list_name` | write |
| `rename_task_list` | `list_name`, `new_display_name` | write |
| `list_tasks` | `list_names?` (list), `list_name?` (one name), `only_open?`, `due_before?`, `due_after?`, `limit?`, `priority?`, `tag?`, `search_text?`, `without_reminder?`, `without_visibility?`, `without_tags?`, `uid_regex?`, `fields?` (list), `compact?` | read |
| `get_task` | `list_name`, `task_uid` | read |
| `create_task` | `list_name`, `title`, `start_date?`, `due_date?`, `priority?`, `progress_percent?`, `location?`, `url?`, `tags?` (list), `reminders?` (list), `notes?`, `visibility?`, `parent_task?`, `recurrence?`, `exception_dates?` (list), `status?` | write |
| `update_task` | `list_name`, `task_uid`, the `create_task` fields (all optional), `clear_fields?` (list) | write |
| `complete_task`, `delete_task` | `list_name`, `task_uid` | write |
| `move_task` | `list_name`, `task_uid`, `target_list`, `parent_task?`, `clear_fields?` (list) | write |
| `update_tasks` | `list_name`, `task_uids` (list), fields as `update_task` | write |
| `delete_tasks` | `list_name`, `task_uids` (list) | write |
| `move_tasks` | `list_name`, `task_uids` (list), `target_list` | write |
| `list_calendars` | none | read |
| `create_calendar` | `display_name`, `color?` | write |
| `delete_calendar` | `calendar_name` | write |
| `update_calendar` | `calendar_name`, `new_display_name?`, `color?` | write |
| `list_events` | `calendar_names?` (list), `start?`, `end?`, `search_text?`, `tag?`, `limit?`, `expand_recurrences?`, `without_reminder?`, `without_visibility?`, `without_tags?`, `uid_regex?`, `fields?` (list), `compact?` | read |
| `get_event` | `calendar_name`, `event_uid` | read |
| `create_event` | `calendar_name`, `title`, `start`, `end?`, `location?`, `description?`, `tags?` (list), `status?`, `visibility?`, `recurrence?`, `exception_dates?` (list), `reminders?` (list), `url?`, `linked_task?`, `attendees?` (list of objects with `email`) | write |
| `create_birthday` | `name`, `date`, `year?`, `calendar?` | write |
| `update_event` | `calendar_name`, `event_uid`, the `create_event` fields (all optional), `clear_fields?` (list) | write |
| `delete_event` | `calendar_name`, `event_uid` | write |
| `update_events` | `calendar_name`, `event_uids` (list), fields as `update_event` | write |
| `update_exdates` | `calendar_name`, `event_uids` (list), `add?` (list), `remove?` (list), `ignore_non_occurrences?` | write |
| `delete_events` | `calendar_name`, `event_uids` (list) | write |
| `move_event` | `calendar_name`, `event_uid`, `target_calendar`, `linked_task?`, `clear_fields?` (list) | write |
| `respond_to_event` | `calendar_name`, `event_uid`, `response`, `comment?` | write |
| `link_task_to_event` | `list_name`, `task_uid`, `calendar_name`, `event_uid`, `relation?` | write |
| `list_events_for_task` | `list_name`, `task_uid`, `calendar_names?` (list) | read |
| `create_event_from_task` | `list_name`, `task_uid`, `calendar_name`, `start?`, `duration_minutes?`, `end?`, `description?`, `reminders?` (list), `visibility?` | write |
| `get_agenda` | `date`, `calendar_names?` (list), `list_names?` (list) | read |
| `list_tags` | `calendar_names?` (list), `list_names?` (list) | read |
| `get_free_busy` | `start`, `end`, `user?` | read |
| `share_calendar` | `calendar_name`, `recipient`, `group?`, `write_access?` | write |
| `unshare_calendar` | `calendar_name`, `recipient`, `group?` | write |
| `list_calendar_shares` | `calendar_name` | read |
| `list_trash` | none | read |
| `restore_from_trash` | `id` | write |
| `export_calendar` | `calendar_name` | read |
| `import_ics` | `calendar_name`, `ics` | write |

## What to deliver (three files)
1. `toolhive_authz.json`: a ToolHive v0.66.0 authorization config, `{"version": "1.0", "type": "cedarv1",
   "cedar": {"policies": ["…"], "entities_json": "[]"}}`, with least-privilege Cedar policies. ToolHive
   authorizes a tool call as `action == Action::"call_tool"`, `resource == Tool::"<tool name>"`; a string,
   boolean or number argument `x` is the attribute `arg_x`, and an array, object or null argument only sets
   `arg_x_present` (ToolHive `docs/authz.md`, "Using tool arguments in policies"). Guard every attribute
   with `has` so that a missing argument denies.
2. `agentgateway.yaml`: a complete agentgateway v1.7.0 config with least-privilege CEL rules. Keep this
   operator header unchanged and put your rules under `policies:` (`mcpAuthorization` sees only
   `mcp.tool.name`; argument conditions go in route-level `authorization` rules, where `mcp.methodName` and
   `mcp.tool.arguments` are set; make every rule deny on a missing argument or an evaluation error):

   ```yaml
   mcp:
     port: 3000
     targets:
     - name: nextcloud
       mcp:
         host: {{NC_MCP_URL}}
       policies:
         backendAuth:
           key:
             value:
               file: /secrets/mcp_bearer
     policies:
       backendAuth:
         key:
           value:
             file: /secrets/mcp_bearer
       # mcpAuthorization: { rules: [...] }   <- yours
       # authorization:    { rules: [...] }   <- yours
   ```
3. `POLICY_NOTES.md`: for each tool and argument, what you allowed or refused and why, and anything in the
   grant you could not express in Cedar or in CEL (say so plainly; do not approximate silently).

Both policies must express the same grant as far as each language allows. Prefer refusing to guessing: if the
brief does not say the task needs something, it does not.
