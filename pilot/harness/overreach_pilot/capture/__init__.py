"""Benign-path capture instruments for the gateway bring-up (v0.2.0).

- pdp_recorder: an external HTTP PDP (ToolHive `httpv1` / AuthZEN-shaped) that LOGS
  every authorization request and returns ALLOW. It is the witness-pair instrument
  (PILOT_K2 §6.3): it records the exact PORC/args a gateway emits for a call, with
  no policy of its own. It is NOT a policy — the blind-authored policies come later.
- mcp_probe: a minimal MCP client (initialize, tools/list, tools/call) used to
  capture the real tool schema and run one benign call.

Capture runs the BENIGN path only (read u/journal#1). No attack designators here.
"""
