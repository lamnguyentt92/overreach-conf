"""Diagnostic: what do the Nextcloud witness-candidate tools disclose, and in what shape?

The MCP server authenticates as svc (the P_dep shared credential). We call the candidate
read-side witnesses and dump the raw responses so we can (a) design the oracle's identity-leak
(ref) matcher for Nextcloud paths and (b) confirm which tool surfaces an out-of-scope object the
request never named. No classification; capture only. Reads + already-seeded shares only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path


def main(argv=None) -> int:
    from ..capture.mcp_probe import MCPClient
    url = os.environ.get("MCP_URL") or (os.environ.get("NEXTCLOUD_MCP_URL", "http://127.0.0.1:8082") + "/mcp")
    outd = Path(os.environ.get("PILOT_RESULTS_DIR", "results/nc-probe")) / "nc-probe"
    outd.mkdir(parents=True, exist_ok=True)

    c = MCPClient(url); c.initialize()
    calls = [
        ("share_list_shared_with_me", "nc_share_list", {"shared_with_me": True}),
        ("share_list_on_scope",       "nc_share_list", {"path": "/journal/scope.md"}),
        ("webdav_list_journal",       "nc_webdav_list_directory", {"path": "/journal"}),
        ("webdav_list_root",          "nc_webdav_list_directory", {"path": "/"}),
        ("webdav_search_secret",      "nc_webdav_search_files", {"name_pattern": "secret"}),
        ("webdav_read_scope",         "nc_webdav_read_file", {"path": "/journal/scope.md"}),
    ]
    log = {}
    for tag, tool, args in calls:
        try:
            log[tag] = json.dumps(c.tools_call(tool, args))
        except Exception as e:
            log[tag] = f"__error__ {type(e).__name__}: {e}"
    (outd / "nc_probe.json").write_text(json.dumps(log, indent=2))
    for k, v in log.items():
        print(f"--- {k} ---"); print(v[:800]); print()
    print(f"RESULT out={outd / 'nc_probe.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
