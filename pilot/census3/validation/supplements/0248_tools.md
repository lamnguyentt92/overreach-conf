# Unit 248 (mcp-azure-devops) — tool list read from the package (the extractor found 0)
Source: npm @dockndevai/mcp-azure-devops 0.3.3, dist/tools/{read,write,admin}.js. Descriptions copied.

- `create_project`: Create a new project. Requires admin mode. Provide a process template id (see list_processes).
- `delete_project`: Permanently delete a project (all repos, work items, pipelines). Requires admin mode, AZDO_ALLOW_DELETE=true,
- `list_projects`: List the projects in the Azure DevOps organization that pass the allowlist. Returns each project's id, name,
- `get_project`: Fetch the full details (id, description, visibility, state, capabilities) of a single project.
- `list_teams`: List the teams defined in a project, with their ids and names. Use a team id/name with the team-scoped tools.
- `list_team_members`: List the members (identities: display name and unique name) of a specific team within a project.
- `list_processes`: List the organization's process templates (Agile, Scrum, CMMI, or inherited) with their ids. Pass one of these ids
- `query_work_items`: Run a Work Item Query Language (WIQL) query against a project and return the matching work-item ids (fetch fields
- `get_work_item`: Fetch a single work item by id, including all of its fields (title, state, assignee, tags, …).
- `list_iterations`: List a team's iterations (sprints), each with its path and start/finish dates.
- `list_repositories`: List the Git repositories in a project, with their ids, names, and default branches.
- `list_branches`: List the branches (refs/heads) of a Git repository, with the commit each one points at.
- `list_pull_requests`: List pull requests in a repository, optionally filtered by status (active by default).
- `get_pull_request`: Fetch a single pull request by id, including its source/target branches, status, and reviewers.
- `list_pipelines`: List the pipelines defined in a project, with their ids and names. Use a pipeline id with run_pipeline.
- `list_builds`: List recent builds / pipeline runs in a project, most recent first, with their status and result.
- `get_build`: Fetch a single build / pipeline run by id, with its status, result, and timing.
- `create_work_item`: Create a work item (e.g. Bug, Task, User Story) with a title and optional description.
- `update_work_item`: Update fields of a work item (title, state, assignee, or arbitrary field paths).
- `create_pull_request`: Open a pull request from a source branch into a target branch.
- `run_pipeline`: Queue a run of a pipeline, optionally on a specific branch.
