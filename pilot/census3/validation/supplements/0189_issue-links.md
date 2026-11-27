# Unit 189 (Zephyr Scale MCP) — how Jira issue links appear
Source: npm zephyr-scale-mcp 1.0.0, dist/index.js (around lines 652-666 and 1534-1568).

- Test-case and test-run tools accept and return `issueLinks` as Jira issue keys; the schema describes the field as
  "Jira issue keys to link, e.g. [\"PROJ-123\"]".
- Linking tools report counts (`linked`, `totalLinked`). No tool reads the linked Jira issues themselves; the only
  other Jira call is `find_jira_user` (user search).
