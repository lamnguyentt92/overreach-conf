# Backend permission facts (filled during coding; one entry per backend, reused across its servers)

Each entry: backend; which related-object types are independently access-controlled (Axis-1 condition 3);
primary source (vendor docs URL) + ≤15-word quote; date read. Written once per backend so every server
of that backend is coded against the same fact. Entries added during coding are logged with the date;
an entry is never changed after a server has been coded against it (a correction is a new dated entry,
and affected rows are re-coded and listed).

## Lific (self-hosted issue tracker) — 2026-11-21
Projects are access-controlled by membership with roles, checked on every call including reads; issue
relations can point to issues in other projects. Source: github.com/VoidNullable/lific README (commit
9b4dfa60). Quote: "New installs check project membership on every call, reads included."

## ServiceNow — 2026-11-21
Record ACL rules secure individual records by table and field (and conditions), so a related record (e.g.
a CMDB CI) can be restricted independently of the record that references it. Source: ServiceNow docs,
"ACL rule types" (washingtondc platform security). Quote: "Record ACL Rules: Secure records by specifying
table and field names."

## Beever Atlas (knowledge base from team chat) — 2026-11-21
Channels are access-controlled per principal: wiki and graph endpoints call assert_channel_access(principal,
channel_id); graph tools return channel_access_denied when an edge leaves the channel. Source:
github.com/Beever-AI/beever-atlas, src/beever_atlas/api/wiki.py:121, agents/tools/graph_tools.py:179 (commit
7d791af2). Quote: "the call was blocked because it reached outside this channel".

## Trello — 2026-11-21
Access is governed per board (or workspace); cards, lists and actions carry the board's access, with no
per-card permission object in the REST API. The official OpenAPI schema (components.schemas.Action) lists
Action.data as the action's own text, card, board and list only. The action-types guide includes
moveCardToBoard, moveCardFromBoard and copyCard among types returned in nested action lists, but does not
document what their data discloses about the other board or source card (undocumented → codebook UNCLEAR).
Sources: developer.atlassian.com/cloud/trello/rest/api-group-actions/ ("Get an Action");
developer.atlassian.com/cloud/trello/swagger.v3.json; developer.atlassian.com/cloud/trello/guides/rest-api/action-types.
Quote (api-group-actions): "An action can live on a board or a workspace".

## Generic SQL/NoSQL database servers — 2026-11-21
Database permissions apply per object (table/collection/key) and optionally per row, but a server whose
tools run caller-written queries or read caller-named tables does not resolve a primary object into other
objects: such servers are NONE by the codebook's search/listing boundary rules. Schema metadata (foreign-key
definitions) is not a related object. Source: CENSUS2_METHOD.md boundary rules (no vendor fact needed).

## Microsoft Teams — 2026-11-21
Files sent in a chat are stored in the sender's OneDrive for Business and shared with the chat members at
upload time; channel files are stored in the team's SharePoint library. The file's permissions live on the
OneDrive/SharePoint item, separate from the message, so a message can reference a file the reader cannot
open (and vice versa). Source: support.microsoft.com/office/file-storage-in-teams-df5cc0a5-d1bb-414c-8870-46c6eb76686a.
Quote: "Files you send in chat are stored in your OneDrive for Business".

## PostgreSQL — 2026-11-21
Privileges are granted per table (GRANT), and tables can carry row security policies, so a row reached by
following a foreign key can be restricted independently of the row that references it. Source:
postgresql.org/docs/current/ddl-rowsecurity.html (§5.10 in v19). Quote: "row security policies that restrict,
on a per-user basis, which rows can be returned". Refines the generic database entry: a tool keyed on a
record id that follows foreign keys to other tables' rows meets condition 3; caller-written queries remain NONE.

## Jira (Cloud / Data Center) — 2026-11-21
Each project has its own permission scheme, and issue security levels restrict who can see individual issues
within a project; issue links can join issues in different projects. A linked issue can therefore be hidden
from a user who can see the linking issue. Source: confluence.atlassian.com/adminjiraserver112/configuring-issue-level-security-1688896796.html.
Quote: "let you control which user or group of users can view an issue".
Supplement 2026-11-22: Get issue (REST v3) returns every field when no field list is given, so a raw
get-issue result carries issuelinks (each linked issue with its key, summary and status), subtasks and parent.
Source: developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/ (Get issue, `fields` parameter).
Quote: "Note: All fields are returned by default." Used for order 294.
Supplement 2026-11-22 (comments): a comment can carry its own visibility (a project role or group), so an
issue's comment list can hold comments hidden from some readers of the issue. Source:
support.atlassian.com/jira/kb/restrict-the-comment-visibility-in-a-team-managed-project/. Quote: "which can be
used to limit which Jira users can see the comment". Used for order 273 (get_comments, PROJ-CONTAIN).

## Trello, supplement (correction entry) — 2026-11-21
Missed in the first Trello entry: boards inside one workspace carry their own visibility and membership, so
a workspace's boards (and a member's boards and cards across workspaces) can be restricted independently of
the workspace or member named in the call. Source: support.atlassian.com/trello/docs/changing-the-visibility-of-a-board.
Quote: "Private boards are only visible to board members". Rows re-coded against this entry: order 17
(UNCLEAR → PROJ-CONTAIN, list_boards_in_workspace). The action-record question of the first entry is unchanged.

## GitLab — 2026-11-21
Projects are the main access unit, but a confidential issue is restricted within its project to members with
at least the Planner role (plus its author and assignees), so a project's issue list holds children with
access narrower than the project's. Source: docs.gitlab.com/user/project/issues/confidential_issues/.
Quote: "only users with at least the Planner role for the project have access". Rows re-coded against this
entry: order 16 (NONE → PROJ-CONTAIN, gitlab_list_issues).
Supplement 2026-11-22: linked issues can sit in other projects, each with its own project access and
confidentiality. Source: docs.gitlab.com/user/project/issues/related_issues/. Quote: "You can link issues in
different projects." Used for order 262 (list_issue_links, PROJ-REL).

## Google Calendar — 2026-11-21
Each event can carry its own visibility: a private event's details are shown only to users with writer access
to the calendar, so a calendar's event list holds children restricted beyond the calendar's read access.
Source: developers.google.com/calendar/concepts/sharing (Event visibility). Quote: "only visible to users with
at least writer access to the calendar". Rows re-coded against this entry: order 9 (NONE → PROJ-CONTAIN,
calendar_list_events / calendar_get_event).

## SharePoint (Microsoft Graph) — 2026-11-21
Lists, libraries, folders, items and documents can break inheritance and carry unique permissions, so a list's
items or a library's files can be restricted independently of the list or site. Source:
learn.microsoft.com/en-us/SharePoint/sites/overview-of-site-permissions-in-sharepoint-server. Quote: "unique
permissions on the list or library, folder, or item or document level".

## Coding note on per-object vs table-policy restrictions — 2026-11-21
Condition 3 asks for a per-object or per-container ACL. Counted: a setting attached to the child itself
(SharePoint unique permissions, Trello board membership, Jira issue security level, GitLab confidential flag,
Google Calendar private event). Not counted: rows of one database table, whose visibility is decided by that
table's GRANTs and row-security policies (a table-level policy, not a per-row ACL); reading one named table
stays NONE, as in the tranche-1 Postgres/DBHub row. Following a foreign key into another table does count
(separate per-table GRANT), as in order 23.
(2026-11-21, order 9: proj_tools narrowed to calendar_list_events; calendar_get_event names one event.)

## Sprintra (hosted project brain) — 2026-11-21
The README documents organization-level access only (tools list "all projects in your organization"; OAuth 2.1
sign-in); no per-project or per-item permissions are documented, so condition 3 is not established. Source:
@sprintra/mcp 1.0.3 README and tool descriptions. Quote: "List all projects in your organization".

## POSIX file hosts (FTP/SFTP/SSH) — 2026-11-22
Each file carries its own owner and mode bits (and optional ACLs), so a directory listing returns children
whose access can differ from the directory's. Source: gnu.org/software/coreutils/manual/html_node/File-permissions.html.
Quote: "Each file has a set of file mode bits that control the kinds of access".

## Google Drive — 2026-11-22
Every file and folder has its own permissions resource; a folder can hold files that different users can
access, and folders with limited access restrict a subfolder below its parent's sharing. Sources:
developers.google.com/workspace/drive/api/guides/limited-expansive-access; .../guides/manage-sharing.
Quote: "The folder might contain multiple users with access to different files."

## Discord — 2026-11-22
Guild-level role permissions can be overridden per channel for roles or members, so a guild's channels can be
hidden from members who belong to the guild. Source: docs.discord.com/developers/topics/permissions.
Quote: "permission overwrites that can be assigned to individual roles or members on a per-channel basis".

## Mattermost — 2026-11-22
Teams hold public and private channels; private channels are visible only to their members, so a team's
channel list holds children with their own membership. Source: docs.mattermost.com/collaborate/channel-types.html.
Quote: "Private channels are for sensitive topics and are only visible to selected team members."
(Contrast tranche-1 Slack row: a public-channel listing has no children narrower than the workspace.)

## OneDrive (Microsoft Graph) — 2026-11-22
OneDrive for work or school is a SharePoint document library, so the SharePoint entry applies: folders and
files can carry unique permissions. Source: the SharePoint entry above (same permission model).

## Pipedrive — 2026-11-22
Deals, people, organizations, leads and products each carry a "Visible to" setting (owner only, owner's
visibility group, sub-groups, or all users), so a deal's associated person can be hidden from a user who sees
the deal. Source: support.pipedrive.com/article/visibility-groups. Quote: "The item can be viewed and edited
only by the owner, followers, admins".

## Coding note on credentials passed as tool arguments — 2026-11-22
When the backend credential is a tool argument (e.g. Pipeworx packs' `_apiKey`, a connection string passed to
connect_tool), each call carries the caller's own credential: CRED = PER_USER (token passthrough,
CENSUS_METHOD.md). Rows re-coded for consistency: order 16 (SHARED → PER_USER).

## Pipedrive, supplement (emails) — 2026-11-22
Synced email conversations have their own visibility set by the syncing user (private, shared, team only); a
shared email is visible only to users who can see all linked items. Source:
support.pipedrive.com/en/article/how-can-i-view-or-adjust-email-visibility. Quote: "Private – visible only to
you". No earlier row changes (order 87 has no email tool).

## GitHub — 2026-11-22
Access is set per repository (public, private, internal, collaborators and roles); issues and PRs share their
repository's access (no per-issue restriction), but references between repositories create backlinks, so an
issue's timeline can carry cross-referenced PRs from other repositories. Sources:
docs.github.com/en/repositories/creating-and-managing-repositories/about-repositories;
docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/autolinked-references-and-urls.
Quote: "You can restrict who has access to a repository by choosing a repository's visibility".

## Exchange / Outlook mailboxes — 2026-11-22
Mailbox folders carry folder-level permissions for other users, so a mailbox's folder tree can hold folders a
delegate can or cannot open. Source: learn.microsoft.com/powershell/module/exchange/Add-MailboxFolderPermission.
Quote: "add folder-level permissions for users in mailboxes".

## Azure DevOps — 2026-11-22
Within a project, permissions are set per object: each Git repository has its own security, and area-path
nodes carry "View work items in this node", so a project's repositories and work items can be restricted below
the project. Source: learn.microsoft.com/en-us/azure/devops/security/restrict-access. Quote: "granularity of
permissions at an object level, such as repositories and area paths".

## ClickUp — 2026-11-22
Spaces, Folders, Lists and tasks can each be made private and shared with specific people or Teams, so a
Space's Folders or a Folder's Lists can be restricted below their parent. Source:
help.clickup.com/hc/articles/7255448709655-Make-Spaces-Folders-Lists-and-tasks-private. Quote: "Make Spaces,
Folders, Lists, and tasks private so only certain people can access them."

## Bitbucket Cloud — 2026-11-22
Each repository in a workspace is public or private with its own user and group access, so a workspace's
repository list can hold repositories a workspace member cannot open. Source:
confluence.atlassian.com/bitbucket/repository-privacy-permissions-and-more-221449716.html. Quote: "If your
repository is private, you can grant access to individuals and groups of users."

## Sentry — 2026-11-22
Projects belong to teams; org members access the projects their teams own (unless open membership is on), and a
distributed trace can span projects, so issues in one trace can sit in projects with different team access.
Source: docs.sentry.io/product/teams/roles/. Quote: "access projects their teams own".

## Myco Brain (shared agent memory on Postgres) — 2026-11-22
Documents marked private are readable only by the agent that created them, on top of workspace row-level
security; workspace memory is shared. Source: @mycobrain/mcp-server 1.3.0 README ("Private memories, shared
knowledge"). Quote: "documents marked `private` are readable **only by the agent that created them**".

## Freshdesk — 2026-11-22
Agents have a ticket scope: global, group (tickets of their groups and their own) or restricted (assigned
only), so a company's or requester's tickets can include tickets an agent may not view. Source:
support.freshdesk.com/support/solutions/articles/196886. Quote: "Groups - can view tickets assigned to their
group and tickets assigned to them".

## Coding note on hosted relays — 2026-11-22
CRED codes the credential that reaches the wrapped backend. A hosted relay where the user signs in to the relay
but the backend (a database, a CRM) is reached with one stored credential is SHARED (orders 61, 80, 95, 134);
where each user connects their own backend account and calls run as that account it is PER_USER (orders 89,
128). Row re-coded: order 134 (PER_USER → SHARED).

## Notion — 2026-11-22
Access is granted per page and inherited from parent pages and teamspaces; a child page's access can be changed,
so a page's children or a database's rows can be restricted below the parent. Source:
notion.com/help/notion-academy/lesson/scale-your-team-permissions. Quote: "Permissions are granted and revoked on
the page level but inherited from parent pages".

## Confluence — 2026-11-22
Space permissions are granted per space, and page restrictions further restrict individual pages (and their
children). Source: confluence.atlassian.com/confcloud/page-restrictions-724764891.html. Quote: "page restrictions
are designed to further restrict space permissions".

## Stuga (self-hosted team wiki) — 2026-11-22
Documents and folders carry their own read access: listings return only members the caller can read, and
access keys can be scoped to folders. Source: github.com/stuga-dev/stuga docs/collections.md and docs/api.md
(commit 5f01726). Quote: "Members a caller sees | Only those it can read."

## Microsoft Teams, supplement (channels) — 2026-11-22
Private channels are open only to their owners and members, not to everyone in the team, so a team's channel
list holds channels with narrower access. Source: learn.microsoft.com/microsoftteams/private-channels. Quote:
"Only the users on the team who are owners or members of the private channel can access the channel."
No earlier row changes (order 21 is coded on files).

## Redmine — 2026-11-22
Projects have their own members and roles, and issues can be private: a private issue is visible according to
the user's issue-visibility level (author, assignee, or roles allowed to view private issues); issue relations
can link issues across projects. Source: redmine.org/issues/7414 (Feature: Private issues, closed). Quote: "Users
are allowed to view private issues in respect to their issue visibility level".

## MediaWiki — 2026-11-22
Core MediaWiki has wiki-wide read rights and no per-page read restrictions; extensions that add them are
unsupported, so links between pages do not cross a core access boundary (condition 3 not met). Source:
mediawiki.org/wiki/Category:Page_specific_read_access_extensions. Quote: "MediaWiki was not designed to support
per-page or partial-page access restrictions."

## ContextForge (hosted agent memory) — 2026-11-22
Projects are shared per collaborator (project_share invites by email), so related items can sit in projects
shared with different people. Source: contextforge-mcp 0.13.3 tool descriptions. Quote: "Share a project with a
collaborator by email."

## OpenProject — 2026-11-22
Access is role-based per project (and per shared work package), and an instance setting allows cross-project
work package relations, so a work package's relations can point into projects with other members. Source:
openproject.org/docs/system-admin-guide/manage-work-packages/work-package-settings. Quote: "work packages created
in one project can have relations to work packages in another project".

## Linear — 2026-11-22
Access to issues is managed per team; a private team's issues are invisible to non-members, and a project can be
shared across several teams while each issue belongs to one team, so a project's issue list can include issues
of private teams. Sources: linear.app/docs/private-issue-sharing; linear.app/docs/teams. Quote: "a user who is
not a member of that team has no visibility".

## Quberi (multi-tenant team knowledge base) — 2026-11-22
Permissions are set per document, not per space, and retrieval is filtered by what the asking user may see, so a
space's document list holds documents with different access. Source: github.com/quberi/quberi README (commit
1fdb55bc). Quote: "Permissions are per-document, not per-space."

## Laviya (hosted PM) — 2026-11-22
Projects are the access unit ("projects the api key owner can access"), and wikis expose only visible sub-wikis,
so a wiki's mentioned tasks can sit in other projects. Source: laviya tool descriptions (repo
kartegagithub/laviya-agent-skills 3ff908e4). Quote: "List the Laviya projects the api key owner can access".

## Asana — 2026-11-22
Projects carry a privacy setting (private to members, team only, shared with organization) and tasks can be
private to collaborators, so a workspace's projects or an assignee's tasks include items with narrower access.
Source: help.asana.com/s/article/project-permissions; .../task-permissions. Quote: "Private to members restricts
access to the project to the people or teams who are explicitly added".

## Nextcloud Calendar (CalDAV) — 2026-11-22
Events carry an iCalendar classification that Nextcloud applies to shared calendars ("If shared, show full
event / show as busy / hide event"), so a shared calendar's event list holds events hidden from sharees.
Source: help.nextcloud.com/t/rendez-vous-not-visible-in-shared-calendar/71432 (Nextcloud Calendar maintainer
answer). Quote: "If shared, show full event/show as busy/hide event".

## Microsoft Planner — 2026-11-22
A plan's container (usually a Microsoft 365 group) sets its authorization rules, so a user's tasks across plans
sit in plans with different group memberships. Source: learn.microsoft.com/graph/api/resources/plannerplancontainer.
Quote: "The container is a resource that specifies authorization rules and the lifetime of the plan."

## Metabase — 2026-11-22
Questions, dashboards and models are saved in collections, and each group gets View, Curate or No access per
collection (sub-collections can differ from their parent), so the questions and dashboards built on one table can
sit in collections with different access. Source: metabase.com/docs/latest/permissions/collections. Quote: "Each
group can have either View, Curate, or No access to a collection".

## Slack — 2026-11-22
Private channels, group DMs and DMs have their own membership; listing the conversations of a caller-named user
returns non-public ones only where the caller is also a member, so such a listing holds conversations with
access narrower than the workspace. Source: docs.slack.dev/reference/methods/users.conversations. Quote:
"Non-public channels are restricted to those where the calling user shares membership." (The tranche-1 Slack
row, a public-channel listing with no primary object, stays NONE.)

## Amazon S3 (and S3-compatible stores) — 2026-11-22
Objects carry their own ACLs and bucket policies can grant access per key prefix, so a bucket or prefix listing
returns objects whose access can differ from the bucket's. ACLs are disabled by default for new buckets
(Object Ownership), but prefix-scoped policies remain. Source: docs.aws.amazon.com/AmazonS3/latest/userguide/managing-acls.html.
Quote: "Bucket and object permissions are independent of each other."

## YouTrack — 2026-11-22
Read access is set per project, and each issue, comment and attachment can be further restricted to chosen users
or groups, so an issue's links, comments and attachments can point to items with narrower visibility. Source:
jetbrains.com/help/youtrack/server/2025.1/set-visibility-of-issue-or-comment.html. Quote: "Issues, comments, and
attachments have separate settings for visibility."

## Coding note: inline related items are EXPAND — 2026-11-22
A single-object read that returns related items inline is PROJ-EXPAND (codebook: "a single-object read that
inlines a related object's fields (an issue read that embeds the assignee's or linked item's record)"); tranche-1
rows 4–5 applied it the same way. PROJ-REL needs a tool whose output is the related set keyed on the named object.
Audit of all earlier REL rows on this date: re-coded 1, 27, 199, 294 (REL→EXPAND) and 140, 162, 273, 298
(REL→CONTAIN, a CONTAIN tool exists); kept REL for rows whose tool is a dedicated relation read (3, 6, 21, 23, 93,
98, 119, 127, 154, 163, 169, 179, 185, 215, 237, 254, 262, 266, 296, 325).

## Intercom — 2026-11-22
A teammate's conversation access can be limited to conversations assigned to them or their teams, and the limit
also applies on contact profiles, so a contact's conversation history can include conversations some teammates
may not open. Source: intercom.com/help/en/articles/4707721-limit-teammates-access-to-conversations. Quote:
"Conversations assigned to their teams only."
