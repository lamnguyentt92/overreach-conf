# Unit 1 (Lific) — `get_issue`, read from the source (the extractor missed this tool)
Source: github.com/VoidNullable/lific, src/mcp/tools.rs (commit 9b4dfa60).

- Description in the tool definition: "Get an issue with its details and last 3 comments, or up to 50 with identifiers."
- Output of a single-issue read (src/mcp/tools.rs, around lines 2675-2790): the issue fields, then the lines
  `Blocks:`, `Blocked by:`, `Relates to:`, `Duplicates:`, `Duplicated by:`, each listing the related issue
  identifiers with their status. Before printing, the server keeps only relations into projects the caller can
  see (`retain_visible_relations`).
