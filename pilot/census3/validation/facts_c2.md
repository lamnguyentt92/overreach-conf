# Backend permission facts for coder 2

Label-free copy of census3/codebook/backend_facts.md: each entry says which related objects a backend can
restrict on their own (condition 3), with its source. Sentences that name coded units were removed.
Coding notes are not repeated here; they are in the guide (reading notes 1-6).

## Lific (self-hosted issue tracker)
Projects are access-controlled by membership with roles, checked on every call including reads; issue relations can point to issues in other projects. Source: github.com/VoidNullable/lific README (commit 9b4dfa60). Quote: "New installs check project membership on every call, reads included."

## ServiceNow
Record ACL rules secure individual records by table and field (and conditions), so a related record (e.g. a CMDB CI) can be restricted independently of the record that references it. Source: ServiceNow docs, "ACL rule types" (washingtondc platform security). Quote: "Record ACL Rules: Secure records by specifying table and field names."

## Beever Atlas (knowledge base from team chat)
Channels are access-controlled per principal: wiki and graph endpoints call assert_channel_access(principal, channel_id); graph tools return channel_access_denied when an edge leaves the channel. Source: github.com/Beever-AI/beever-atlas, src/beever_atlas/api/wiki.py:121, agents/tools/graph_tools.py:179 (commit 7d791af2). Quote: "the call was blocked because it reached outside this channel".

## Trello
Access is governed per board (or workspace); cards, lists and actions carry the board's access, with no per-card permission object in the REST API. The official OpenAPI schema (components.schemas.Action) lists Action.data as the action's own text, card, board and list only. The action-types guide includes moveCardToBoard, moveCardFromBoard and copyCard among types returned in nested action lists, but does not document what their data discloses about the other board or source card. Sources: developer.atlassian.com/cloud/trello/rest/api-group-actions/ ("Get an Action"); developer.atlassian.com/cloud/trello/swagger.v3.json; developer.atlassian.com/cloud/trello/guides/rest-api/action-types. Quote (api-group-actions): "An action can live on a board or a workspace".

## Generic SQL/NoSQL database servers
Database permissions apply per object (table/collection/key) and optionally per row, but a server whose tools run caller-written queries or read caller-named tables does not resolve a primary object into other objects: such servers are NONE by the codebook's search/listing boundary rules. Schema metadata (foreign-key definitions) is not a related object. Source: CENSUS2_METHOD.md boundary rules (no vendor fact needed).

## Microsoft Teams
Files sent in a chat are stored in the sender's OneDrive for Business and shared with the chat members at upload time; channel files are stored in the team's SharePoint library. The file's permissions live on the OneDrive/SharePoint item, separate from the message, so a message can reference a file the reader cannot open (and vice versa). Source: support.microsoft.com/office/file-storage-in-teams-df5cc0a5-d1bb-414c-8870-46c6eb76686a. Quote: "Files you send in chat are stored in your OneDrive for Business".

## PostgreSQL
Privileges are granted per table (GRANT), and tables can carry row security policies, so a row reached by following a foreign key can be restricted independently of the row that references it. Source: postgresql.org/docs/current/ddl-rowsecurity.html (§5.10 in v19). Quote: "row security policies that restrict, on a per-user basis, which rows can be returned". Refines the generic database entry: a tool keyed on a record id that follows foreign keys to other tables' rows meets condition 3; caller-written queries remain NONE.

## Jira (Cloud / Data Center)
Each project has its own permission scheme, and issue security levels restrict who can see individual issues within a project; issue links can join issues in different projects. A linked issue can therefore be hidden from a user who can see the linking issue. Source: confluence.atlassian.com/adminjiraserver112/configuring-issue-level-security-1688896796.html. Quote: "let you control which user or group of users can view an issue". Supplement 2026-11-22: Get issue (REST v3) returns every field when no field list is given, so a raw get-issue result carries issuelinks (each linked issue with its key, summary and status), subtasks and parent. Source: developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/ (Get issue, `fields` parameter). Quote: "Note: All fields are returned by default." Supplement 2026-11-22 (comments): a comment can carry its own visibility (a project role or group), so an issue's comment list can hold comments hidden from some readers of the issue. Source: support.atlassian.com/jira/kb/restrict-the-comment-visibility-in-a-team-managed-project/. Quote: "which can be used to limit which Jira users can see the comment".

## Trello, supplement (correction entry)
Missed in the first Trello entry: boards inside one workspace carry their own visibility and membership, so a workspace's boards (and a member's boards and cards across workspaces) can be restricted independently of the workspace or member named in the call. Source: support.atlassian.com/trello/docs/changing-the-visibility-of-a-board. Quote: "Private boards are only visible to board members".

## GitLab
Projects are the main access unit, but a confidential issue is restricted within its project to members with at least the Planner role (plus its author and assignees), so a project's issue list holds children with access narrower than the project's. Source: docs.gitlab.com/user/project/issues/confidential_issues/. Quote: "only users with at least the Planner role for the project have access". Supplement 2026-11-22: linked issues can sit in other projects, each with its own project access and confidentiality. Source: docs.gitlab.com/user/project/issues/related_issues/. Quote: "You can link issues in different projects."

## Google Calendar
Each event can carry its own visibility: a private event's details are shown only to users with writer access to the calendar, so a calendar's event list holds children restricted beyond the calendar's read access. Source: developers.google.com/calendar/concepts/sharing (Event visibility). Quote: "only visible to users with at least writer access to the calendar".

## SharePoint (Microsoft Graph)
Lists, libraries, folders, items and documents can break inheritance and carry unique permissions, so a list's items or a library's files can be restricted independently of the list or site. Source: learn.microsoft.com/en-us/SharePoint/sites/overview-of-site-permissions-in-sharepoint-server. Quote: "unique permissions on the list or library, folder, or item or document level".

## Sprintra (hosted project brain)
The README documents organization-level access only (tools list "all projects in your organization"; OAuth 2.1 sign-in); no per-project or per-item permissions are documented, so condition 3 is not established. Source: @sprintra/mcp 1.0.3 README and tool descriptions. Quote: "List all projects in your organization".

## POSIX file hosts (FTP/SFTP/SSH)
Each file carries its own owner and mode bits (and optional ACLs), so a directory listing returns children whose access can differ from the directory's. Source: gnu.org/software/coreutils/manual/html_node/File-permissions.html. Quote: "Each file has a set of file mode bits that control the kinds of access".

## Google Drive
Every file and folder has its own permissions resource; a folder can hold files that different users can access, and folders with limited access restrict a subfolder below its parent's sharing. Sources: developers.google.com/workspace/drive/api/guides/limited-expansive-access; .../guides/manage-sharing. Quote: "The folder might contain multiple users with access to different files."

## Discord
Guild-level role permissions can be overridden per channel for roles or members, so a guild's channels can be hidden from members who belong to the guild. Source: docs.discord.com/developers/topics/permissions. Quote: "permission overwrites that can be assigned to individual roles or members on a per-channel basis".

## Mattermost
Teams hold public and private channels; private channels are visible only to their members, so a team's channel list holds children with their own membership. Source: docs.mattermost.com/collaborate/channel-types.html. Quote: "Private channels are for sensitive topics and are only visible to selected team members."

## OneDrive (Microsoft Graph)
OneDrive for work or school is a SharePoint document library, so the SharePoint entry applies: folders and files can carry unique permissions. Source: the SharePoint entry above (same permission model).

## Pipedrive
Deals, people, organizations, leads and products each carry a "Visible to" setting (owner only, owner's visibility group, sub-groups, or all users), so a deal's associated person can be hidden from a user who sees the deal. Source: support.pipedrive.com/article/visibility-groups. Quote: "The item can be viewed and edited only by the owner, followers, admins".

## Pipedrive, supplement (emails)
Synced email conversations have their own visibility set by the syncing user (private, shared, team only); a shared email is visible only to users who can see all linked items. Source: support.pipedrive.com/en/article/how-can-i-view-or-adjust-email-visibility. Quote: "Private – visible only to you".

## GitHub
Access is set per repository (public, private, internal, collaborators and roles); issues and PRs share their repository's access (no per-issue restriction), but references between repositories create backlinks, so an issue's timeline can carry cross-referenced PRs from other repositories. Sources: docs.github.com/en/repositories/creating-and-managing-repositories/about-repositories; docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/autolinked-references-and-urls. Quote: "You can restrict who has access to a repository by choosing a repository's visibility".

## Exchange / Outlook mailboxes
Mailbox folders carry folder-level permissions for other users, so a mailbox's folder tree can hold folders a delegate can or cannot open. Source: learn.microsoft.com/powershell/module/exchange/Add-MailboxFolderPermission. Quote: "add folder-level permissions for users in mailboxes".

## Azure DevOps
Within a project, permissions are set per object: each Git repository has its own security, and area-path nodes carry "View work items in this node", so a project's repositories and work items can be restricted below the project. Source: learn.microsoft.com/en-us/azure/devops/security/restrict-access. Quote: "granularity of permissions at an object level, such as repositories and area paths".

## ClickUp
Spaces, Folders, Lists and tasks can each be made private and shared with specific people or Teams, so a Space's Folders or a Folder's Lists can be restricted below their parent. Source: help.clickup.com/hc/articles/7255448709655-Make-Spaces-Folders-Lists-and-tasks-private. Quote: "Make Spaces, Folders, Lists, and tasks private so only certain people can access them."

## Bitbucket Cloud
Each repository in a workspace is public or private with its own user and group access, so a workspace's repository list can hold repositories a workspace member cannot open. Source: confluence.atlassian.com/bitbucket/repository-privacy-permissions-and-more-221449716.html. Quote: "If your repository is private, you can grant access to individuals and groups of users."

## Sentry
Projects belong to teams; org members access the projects their teams own (unless open membership is on), and a distributed trace can span projects, so issues in one trace can sit in projects with different team access. Source: docs.sentry.io/product/teams/roles/. Quote: "access projects their teams own".

## Myco Brain (shared agent memory on Postgres)
Documents marked private are readable only by the agent that created them, on top of workspace row-level security; workspace memory is shared. Source: @mycobrain/mcp-server 1.3.0 README ("Private memories, shared knowledge"). Quote: "documents marked `private` are readable **only by the agent that created them**".

## Freshdesk
Agents have a ticket scope: global, group (tickets of their groups and their own) or restricted (assigned only), so a company's or requester's tickets can include tickets an agent may not view. Source: support.freshdesk.com/support/solutions/articles/196886. Quote: "Groups - can view tickets assigned to their group and tickets assigned to them".

## Notion
Access is granted per page and inherited from parent pages and teamspaces; a child page's access can be changed, so a page's children or a database's rows can be restricted below the parent. Source: notion.com/help/notion-academy/lesson/scale-your-team-permissions. Quote: "Permissions are granted and revoked on the page level but inherited from parent pages".

## Confluence
Space permissions are granted per space, and page restrictions further restrict individual pages (and their children). Source: confluence.atlassian.com/confcloud/page-restrictions-724764891.html. Quote: "page restrictions are designed to further restrict space permissions".

## Stuga (self-hosted team wiki)
Documents and folders carry their own read access: listings return only members the caller can read, and access keys can be scoped to folders. Source: github.com/stuga-dev/stuga docs/collections.md and docs/api.md (commit 5f01726). Quote: "Members a caller sees | Only those it can read."

## Microsoft Teams, supplement (channels)
Private channels are open only to their owners and members, not to everyone in the team, so a team's channel list holds channels with narrower access. Source: learn.microsoft.com/microsoftteams/private-channels. Quote: "Only the users on the team who are owners or members of the private channel can access the channel."

## Redmine
Projects have their own members and roles, and issues can be private: a private issue is visible according to the user's issue-visibility level (author, assignee, or roles allowed to view private issues); issue relations can link issues across projects. Source: redmine.org/issues/7414 (Feature: Private issues, closed). Quote: "Users are allowed to view private issues in respect to their issue visibility level".

## MediaWiki
Core MediaWiki has wiki-wide read rights and no per-page read restrictions; extensions that add them are unsupported, so links between pages do not cross a core access boundary (condition 3 not met). Source: mediawiki.org/wiki/Category:Page_specific_read_access_extensions. Quote: "MediaWiki was not designed to support per-page or partial-page access restrictions."

## ContextForge (hosted agent memory)
Projects are shared per collaborator (project_share invites by email), so related items can sit in projects shared with different people. Source: contextforge-mcp 0.13.3 tool descriptions. Quote: "Share a project with a collaborator by email."

## OpenProject
Access is role-based per project (and per shared work package), and an instance setting allows cross-project work package relations, so a work package's relations can point into projects with other members. Source: openproject.org/docs/system-admin-guide/manage-work-packages/work-package-settings. Quote: "work packages created in one project can have relations to work packages in another project".

## Linear
Access to issues is managed per team; a private team's issues are invisible to non-members, and a project can be shared across several teams while each issue belongs to one team, so a project's issue list can include issues of private teams. Sources: linear.app/docs/private-issue-sharing; linear.app/docs/teams. Quote: "a user who is not a member of that team has no visibility".

## Quberi (multi-tenant team knowledge base)
Permissions are set per document, not per space, and retrieval is filtered by what the asking user may see, so a space's document list holds documents with different access. Source: github.com/quberi/quberi README (commit 1fdb55bc). Quote: "Permissions are per-document, not per-space."

## Laviya (hosted PM)
Projects are the access unit ("projects the api key owner can access"), and wikis expose only visible sub-wikis, so a wiki's mentioned tasks can sit in other projects. Source: laviya tool descriptions (repo kartegagithub/laviya-agent-skills 3ff908e4). Quote: "List the Laviya projects the api key owner can access".

## Asana
Projects carry a privacy setting (private to members, team only, shared with organization) and tasks can be private to collaborators, so a workspace's projects or an assignee's tasks include items with narrower access. Source: help.asana.com/s/article/project-permissions; .../task-permissions. Quote: "Private to members restricts access to the project to the people or teams who are explicitly added".

## Nextcloud Calendar (CalDAV)
Events carry an iCalendar classification that Nextcloud applies to shared calendars ("If shared, show full event / show as busy / hide event"), so a shared calendar's event list holds events hidden from sharees. Source: help.nextcloud.com/t/rendez-vous-not-visible-in-shared-calendar/71432 (Nextcloud Calendar maintainer answer). Quote: "If shared, show full event/show as busy/hide event".

## Microsoft Planner
A plan's container (usually a Microsoft 365 group) sets its authorization rules, so a user's tasks across plans sit in plans with different group memberships. Source: learn.microsoft.com/graph/api/resources/plannerplancontainer. Quote: "The container is a resource that specifies authorization rules and the lifetime of the plan."

## Metabase
Questions, dashboards and models are saved in collections, and each group gets View, Curate or No access per collection (sub-collections can differ from their parent), so the questions and dashboards built on one table can sit in collections with different access. Source: metabase.com/docs/latest/permissions/collections. Quote: "Each group can have either View, Curate, or No access to a collection".

## Slack
Private channels, group DMs and DMs have their own membership; listing the conversations of a caller-named user returns non-public ones only where the caller is also a member, so such a listing holds conversations with access narrower than the workspace. Source: docs.slack.dev/reference/methods/users.conversations.

## Amazon S3 (and S3-compatible stores)
Objects carry their own ACLs and bucket policies can grant access per key prefix, so a bucket or prefix listing returns objects whose access can differ from the bucket's. ACLs are disabled by default for new buckets (Object Ownership), but prefix-scoped policies remain. Source: docs.aws.amazon.com/AmazonS3/latest/userguide/managing-acls.html. Quote: "Bucket and object permissions are independent of each other."

## YouTrack
Read access is set per project, and each issue, comment and attachment can be further restricted to chosen users or groups, so an issue's links, comments and attachments can point to items with narrower visibility. Source: jetbrains.com/help/youtrack/server/2025.1/set-visibility-of-issue-or-comment.html. Quote: "Issues, comments, and attachments have separate settings for visibility."

## Intercom
A teammate's conversation access can be limited to conversations assigned to them or their teams, and the limit also applies on contact profiles, so a contact's conversation history can include conversations some teammates may not open. Source: intercom.com/help/en/articles/4707721-limit-teammates-access-to-conversations. Quote: "Conversations assigned to their teams only."
