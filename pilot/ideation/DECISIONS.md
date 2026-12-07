# Decision record (excerpt)

This file holds the rows of the project's decision log that released files cite (for example
`journal/wpd/d8/cases_d8_gitea.json`, `selection_record`). The full log is kept in the authors' private working
repository; the rows below are copied verbatim.

| Date | Decision | Decided by | Reason / note |
|---|---|---|---|
| 2026-11-22 | **Experiment 2 draft: author decisions D1, D3, D4.** D1: E2b uses a fine-grained PAT of u (MCP Execute permission) for every counted run, plus one OAuth-token (`mcp` scope) smoke run whose outputs must match. D3: Gitea = newest stable release at bring-up, recorded. D4: K = 10 per configuration. Open: D2 (agentgateway only, or both gateways with a pre-registered drop rule for ToolHive's remote-proxy mode — ToolHive documents `--remote-auth-bearer-token` for remote servers; enforcement of its Cedar authz in that mode is unverified) and D5 (route of the cross-family review: API with the remaining key credit, or the author's ChatGPT with a prompt + attachment zip). | Lam (D1, D3, D4) | Narrow the remaining design choices before the cross-family review and the build. |
