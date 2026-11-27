# Unit 254 (metabase-ai-assistant) — what two read tools return
Source: npm metabase-ai-assistant 3.2.0, src/mcp/server.js and src/metabase/metadata-client.js.

- `mb_dashboard_get` (server.js, handleDashboardGet): prints the dashboard's id, name, description, collection,
  the number of cards and parameters, creator and dates. It does not list the cards.
- `mb_meta_table_dependencies` and `mb_meta_impact_analysis` (metadata-client.js, getTableDependencies): take a
  database id and a table name, query the Metabase application database directly (MB_METADATA_ENABLED=true) and
  print the questions built on that table (name, id, type, collection, creator, executions) and the dashboards
  that contain those questions (name, collection, card count, views).
