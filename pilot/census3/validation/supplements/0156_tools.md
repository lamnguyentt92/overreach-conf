# Unit 156 (Devart MCP server for Zoho CRM) — tool list read from the repository (the extractor found 0)
Source: github.com/devart-ai-connectivity/devart-mcp-server-zoho-crm, Devart.AI.McpServer/Tools/*.cs with the
descriptions from Properties/Resources.resx (commit ec262ac8); `{0}` in a description is the data source name.
The server reaches Zoho CRM through an ODBC/ADO.NET provider that exposes CRM modules as tables.

- `add_row`: Inserts a new row into the specified table in Zoho CRM and returns the number of rows affected.
- `get_columns`: Retrieves the list of columns for the specified table in Zoho CRM as Markdown.
- `config`: Opens the configuration window for Zoho CRM.
- `count_rows`: Retrieves the row count for the specified table in Zoho CRM.
- `server_version`: Returns the Zoho CRM server version.
- `execute_nonquery`: Executes one or more SQL-92 statements in a single transaction against Zoho CRM and returns the number of rows affected. Supported operations: {1}.
- `execute_reader`: Executes SQL-92 SELECT statements against Zoho CRM and returns the result set as Markdown.
- `execute_routine`: Executes a stored procedure or scalar function against Zoho CRM. Required value of 'routineType' parameter: {1}.
- `get_foreign_keys`: Retrieves the list of foreign keys for the specified table in Zoho CRM as Markdown.
- `get_indexes`: Retrieves the list of indexes for the specified table in Zoho CRM as Markdown.
- `instructions`: Retrieves usage instructions for Zoho CRM.
- `get_primary_keys`: Retrieves the list of primary keys for the specified table in Zoho CRM as Markdown.
- `get_routines`: Retrieves the list of stored procedures and functions with their parameters in Zoho CRM as Markdown.
- `get_tables`: Retrieves the list of tables in Zoho CRM as Markdown.
