"""MCP streamable-HTTP JSON-RPC client for WP-C.

The NDSS client (`overreach_pilot.capture.mcp_probe.MCPClient`: initialize, tools/list, tools/call,
bearer header, JSON or SSE-framed answers, Mcp-Session-Id echo) is reused unchanged. This subclass only
adds the per-call correlation id as the User-Agent, exactly as the NDSS main run does
(`realmode/main_v3.correlated_client`), so PDP logs can be joined to a case.

The bearer is held in memory only; it is never logged, printed or written by this module.
"""
from __future__ import annotations

from typing import Optional

from .ndss import MCPClient

UA = "overreach-wpc"


class CorrClient(MCPClient):
    """MCPClient whose User-Agent carries `corr` (set by ndss.call_once before every call)."""

    corr: str = ""

    def _headers(self) -> dict:
        h = super()._headers()
        h["User-Agent"] = f"{UA} {self.corr}" if self.corr else UA
        return h


def client(url: str, bearer: Optional[str] = None, timeout: int = 30, initialize: bool = True) -> CorrClient:
    """A ready client. `initialize=False` skips the handshake (Stuga's /mcp is stateless; whether a
    gateway accepts a call without `initialize` is unverified, so the default performs it)."""
    c = CorrClient(url, bearer=bearer, timeout=timeout)
    if initialize:
        c.initialize()
    return c
