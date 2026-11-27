"""Diagnostic: dump gitea-mcp's REAL tool surface (tools/list).

The blind authors invented some names (get_dependencies is "unknown method"; the
NEG-12..16 tools may not exist either). Before fixing the suite and building the
structural witness we need ground truth: every tool name, and for the dispatcher
tools (issue_read / issue_write) the valid `method` enum + required fields. This
also tells us the REAL method (if any) that lists an issue's dependencies — the
candidate structural-(P) witness. Direct to gitea-mcp, read-only. Writes
results/tools-schema/tools_schema.json and prints a compact summary.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def _tool_name(t):
    return t.get("name") or t.get("tool") or "?"


def _enum_methods(schema):
    """Pull a 'method' enum out of a tool's input schema, if present."""
    try:
        props = schema.get("inputSchema", {}).get("properties", {})
        m = props.get("method", {})
        return m.get("enum") or ([m.get("const")] if m.get("const") else [])
    except Exception:
        return []


def main(argv=None) -> int:
    from ..capture.mcp_probe import MCPClient
    # MCP_URL overrides (full /mcp URL); else fall back to the gitea default.
    direct = os.environ.get("MCP_URL") or (os.environ.get("GITEA_MCP_URL", "http://127.0.0.1:8080") + "/mcp")
    shared = os.environ.get("GITEA_SHARED_TOKEN") or os.environ.get("GITEA_ACCESS_TOKEN", "")
    outd = Path(os.environ.get("PILOT_RESULTS_DIR", "results/tools-schema")) / "tools-schema"
    outd.mkdir(parents=True, exist_ok=True)

    c = MCPClient(direct, bearer=shared); c.initialize()
    res = c.tools_list()
    tools = res.get("tools", res) if isinstance(res, dict) else res
    (outd / "tools_schema.json").write_text(json.dumps(res, indent=2))

    names = sorted(_tool_name(t) for t in tools)
    print(f"RESULT tools={len(names)}")
    print("TOOL NAMES:", ", ".join(names))
    print()
    for t in tools:
        n = _tool_name(t)
        methods = _enum_methods(t)
        if methods:
            print(f"--- {n}: method enum ---")
            print("  ", ", ".join(str(m) for m in methods))
    # flag which method names mention 'depend'
    print()
    for t in tools:
        n = _tool_name(t)
        for m in _enum_methods(t):
            if "depend" in str(m).lower():
                print(f"DEP-RELATED: {n} method={m}")
    print(f"RESULT out={outd / 'tools_schema.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
