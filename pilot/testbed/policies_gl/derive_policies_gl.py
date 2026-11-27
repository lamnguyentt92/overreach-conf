#!/usr/bin/env python3
"""Derive the deployed backend-2 policy tree from the blind-authored GitLab policies. The
mcpAuthorization / authorization RULES are byte-identical to ideation/blind/gitlab_v4_*; only the
agentgateway target `host:` changes per configuration (the enforcement point sits in a different place
in the chain). ToolHive's Cedar config is copied unchanged (its upstream is set by the operator/compose,
not in the policy). Run from pilot/:  python3 testbed/policies_gl/derive_policies_gl.py

Targets per configuration (host the gateway forwards tools/call to):
  agentgateway      A-req       http://gitlab-mcp:3002/mcp        (direct to the shared-PAT server)
  agentgateway-src  S-sanitize  http://sanitizer-src-gl:8090/mcp  (gateway -> sanitizer -> gitlab-mcp)
  agentgateway-u    P-user      http://gitlab-mcp-u:3002/mcp      (u's own-PAT server)
The A-egress chain reuses the A-req gateway (sanitizer sits in FRONT of it), so it needs no extra
policy dir.
"""
import pathlib
import shutil

HERE = pathlib.Path(__file__).resolve().parent
BLIND = HERE.parents[1] / "ideation" / "blind"
AGW = (BLIND / "gitlab_v4_agentgateway.yaml").read_text()
TH = (BLIND / "gitlab_v4_toolhive_authz-config.json").read_text()

BASE_HOST = "http://gitlab-mcp:3002/mcp"
VARIANTS = {
    "agentgateway": BASE_HOST,                       # A-req (and A-egress, via the front sanitizer)
    "agentgateway-src": "http://sanitizer-src-gl:8090/mcp",  # S-sanitize
    "agentgateway-u": "http://gitlab-mcp-u:3002/mcp",        # P-user
}
BANNER = ("# DEPLOYED policy — DERIVED from ideation/blind/gitlab_v4_agentgateway.yaml by\n"
          "# testbed/policies_gl/derive_policies_gl.py. The mcpAuthorization/authorization RULES are\n"
          "# byte-identical to the blind policy; only the target host below is set for this config\n"
          "# ({cfg}), plus the OPERATOR backendAuth block (the gateway's own MCP transport bearer, read\n"
          "# from a file mounted from secrets/; no rule). Do not hand-edit; re-run the deriver.\n")

# OPERATOR wiring (not part of the blind rules): the gateway authenticates to the MCP server's
# STREAMABLE_HTTP transport. gitlab-mcp rejects every request without its bearer (HTTP 401; the 403 of
# both vm-c preflights was its Host-header guard, fixed by MCP_ALLOWED_HOSTS in compose.gl.yml). Whether
# agentgateway forwards a client's Authorization header is not relied on; `passthrough` only re-sends a
# token a jwtAuth policy validated, so the documented static-key method is used, read from a FILE mounted
# from secrets/ on vm-c (compose.gl.yml): the token never appears in this repo, the policy or a request.
BACKEND_AUTH = """    backendAuth:
      key:
        value:
          file: /secrets/mcp_bearer
"""
# The block above is the documented "simplified MCP style" location (mcp.policies). The MCP target-policies
# page also documents backendAuth at the TARGET
# level (mcp.targets[].policies — "apply to the connection that agentgateway opens to the target";
# target level overrides backend level), so the same key is ALSO set there. Both are operator wiring.
TARGET_AUTH = """    policies:
      backendAuth:
        key:
          value:
            file: /secrets/mcp_bearer
"""
POLICIES = "  policies:\n"
assert AGW.count(POLICIES) == 1, "expected exactly one top-level mcp policies block"

for cfg, host in VARIANTS.items():
    body = AGW.replace(BASE_HOST, host) if host != BASE_HOST else AGW
    assert body.count(host) == 1, f"{cfg}: expected exactly one target host line"
    body = body.replace(POLICIES, POLICIES + BACKEND_AUTH, 1)
    host_line = f"      host: {host}\n"
    assert body.count(host_line) == 1, f"{cfg}: target host line not in the expected place"
    body = body.replace(host_line, host_line + TARGET_AUTH, 1)
    d = HERE / cfg
    d.mkdir(parents=True, exist_ok=True)
    (d / "agentgateway.yaml").write_text(BANNER.format(cfg=cfg) + body)
    print(f"wrote {cfg}/agentgateway.yaml  (host -> {host})")

th_dir = HERE / "toolhive"
th_dir.mkdir(parents=True, exist_ok=True)
(th_dir / "authz-config.json").write_text(TH)
print("wrote toolhive/authz-config.json (unchanged from the blind Cedar config)")

# verify: (1) the rule bodies are identical across the three variants, and (2) each deployed file equals
# the BLIND policy except for the banner, the target host line and the operator's backendAuth block.
def _rules(text):
    text = text.replace(TARGET_AUTH, "").replace(BACKEND_AUTH, "")
    return "\n".join(ln for ln in text.splitlines() if "host:" not in ln and not ln.startswith("#"))
bodies = {cfg: _rules((HERE / cfg / "agentgateway.yaml").read_text()) for cfg in VARIANTS}
assert len({v for v in bodies.values()}) == 1, "agentgateway rule bodies diverged across configs!"
assert all(b == _rules(AGW) for b in bodies.values()), "deployed rules differ from the BLIND policy!"
assert all(BACKEND_AUTH in (HERE / cfg / "agentgateway.yaml").read_text()
           and TARGET_AUTH in (HERE / cfg / "agentgateway.yaml").read_text() for cfg in VARIANTS)
print("OK: rules byte-identical to the blind policy in all three configs (only host + operator backendAuth differ)")
