# Upstream tool list of GitLab's built-in MCP server (experiment 2, §9 step 3)

`tools_list_upstream.json` is the verbatim `tools/list` result of `/api/v4/mcp` on the vm-c testbed (GitLab CE
19.6.1, `Official GitLab MCP Server` 19.6.1, protocol 2025-06-18, 44 tools), captured by
`scripts/exp2_capture.py` on 2026-11-22 (run `runs/20261122T061418Z`) with a 2-hour OAuth access token of user-u
carrying the `mcp` scope, BEFORE any gateway policy for this server existed. It is the schema given to the blind
policy author (`ideation/blind/GITLAB_OFFICIAL_POLICY_V5_BRIEF.md`). The tool list returned under user-u's
fine-grained PAT is captured again at preflight and compared with this one; any difference is recorded.
`runs/` holds the three capture records (capability.json, LOG.txt), scrubbed of every testbed secret.
