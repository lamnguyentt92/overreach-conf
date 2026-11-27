# Unit 270 (DBConvert Streams MCP) — tool list from the vendor tools page (the binary is proprietary; the README names no tools)
Source: streams.dbconvert.com/docs/mcp/tools, read through a web fetch on 2026-11-22. Descriptions as quoted on the
page; the page says it lists 27 tools, all read-only.

## Database inspection
- `list_connections`: Lists your connections (name, type, ID) — never DSNs or passwords.
- `get_connection`: Detail for one connection: host, port, username, default database, SSL/SSH topology (never the password, SSH private key or cloud keys).
- `list_databases`: Databases on a connection (system databases hidden unless asked).
- `list_schemas`: Schemas inside a database (system schemas hidden unless asked).
- `list_tables`: Tables in a database, optionally filtered by schema.
- `describe_table`: Columns, indexes, primary/foreign keys, and `CREATE TABLE` DDL for a table.
- `preview_table`: A bounded sample of rows (default 100, max 1000), with optional ordering and offset.
- `list_views`: Views in a database (separate from tables), optionally filtered by schema.
- `describe_view`: A view's columns, defining SQL, materialized flag, and dependencies.
- `preview_view`: A bounded sample of view rows (default 100, max 1000).

## Files & S3
- `list_files`: Lists local files/directories (CSV, JSON, JSONL, Parquet) from a path or a files-type connection.
- `get_file_schema`: Detected schema, row-count estimate, and optional column statistics for a data file.
- `preview_file`: A bounded sample of rows from a data file (default 100, max 1000).
- `list_s3_buckets`: Lists the S3 buckets reachable with a stored S3 connection's credentials.
- `list_s3_objects`: Lists objects and sub-folder prefixes under an S3 bucket/prefix, with pagination.

## Query
- `run_select`: Runs one bounded `SELECT` / `WITH ... SELECT` against a connection (rejects anything that is not a single read-only query).
- `explain_select`: Runs `EXPLAIN` for a query (Postgres / MySQL / DuckDB), returning the plan plus parsed top-of-plan metrics.

## Federated query (cross-source)
- `run_federated_select`: One `SELECT` spanning multiple sources — databases, local files, and S3 — joined in a single query.
- `explain_federated_select`: `EXPLAIN` for a federated query.

## Streams
- `list_streams`, `get_stream`, `get_stream_status`, `get_stream_stats`, `get_stream_recent_errors`, `get_stream_recent_logs`: stream configurations, status, statistics and logs.

## Comparison
- `compare_schemas`: Compares two table schemas across connections.
- `compare_data_sample`: Compares bounded sample rows across two tables, matched by key columns or row order.
