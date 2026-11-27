# P_dep census — pre-registered method (frozen before results)

Registered 2026-11-19, BEFORE collecting/coding any server. Closes §7.2(c) U_x path:
establish that P_dep ("an object-level authorization gateway in front of an MCP server that
uses ONE shared service credential to the backend") is (i) vendor-recommended, (ii) not
treated as a misconfiguration by its docs, and (iii) prevalent. Deviations logged.

## Definitions (coding scheme, fixed in advance)
For each MCP server that wraps a MULTI-USER backend (a backend with per-user accounts/ACLs:
GitHub, GitLab, Slack, Jira/Confluence, Google Drive/Workspace, Notion, Postgres/DB,
Nextcloud, Linear, Asana, SharePoint, etc.), code its PRIMARY documented credential mode:
- **SHARED** = one service credential (API key / PAT / service account / basic-auth / one
  OAuth app token) configured once (env/config) and used for ALL callers. (= P_dep when a
  gateway does the per-caller authz.)
- **PER_USER** = the end user's own identity reaches the backend (per-user OAuth with the
  caller's token, token passthrough, or one server instance per user with their token).
- **BOTH** = documents both; code the DEFAULT/primary as documented.
- **N/A** = single-user/local backend (not multi-user) → excluded from the denominator.

Evidence for (i)/(ii) (recommendation + not-misconfig), coded per vendor:
- **RECOMMENDS** = the gateway/spec documents the shared-credential-behind-gateway pattern as
  a supported/intended deployment (quote + URL).
- **NEUTRAL** = documents it without warning (not called a misconfig).
- **WARNS** = explicitly calls shared-credential-behind-gateway a misconfiguration/anti-pattern.

## Sampling frame (iii)
Target n≈50 multi-user-backend MCP servers. Frame, in order, until n reached:
1. Official `modelcontextprotocol/servers` repo (reference + archived) — all multi-user ones.
2. Major first-party servers (GitHub, GitLab, Atlassian, Slack, Notion, Cloudflare, etc.).
3. A registry pass (one of: mcp.so / Glama / PulseMCP / Smithery) for additional multi-user
   backends, taking servers in listed order (no cherry-picking) until n≈50.
Record each server's name, backend, source URL, and coded credential mode with a one-line
evidence note. Exclude N/A (single-user/local) from the denominator but list them.

## Vendor-recommendation set (i)/(ii) — the gateways/specs in the claim inventory
ToolHive, agentgateway, Traefik (MCP / resource.id mapping), Cerbos, AuthZEN/COAZ, plus any
MCP-gateway vendor doc that addresses backend credentials (Docker MCP gateway, IBM
ContextForge, Obot, Tyk). Quote (≤15 words) + URL; code RECOMMENDS/NEUTRAL/WARNS.

## Decision rule (fixed in advance; maps to §7.2 U_x / §7.4)
- **U_x path CLOSED → full GO** iff: (i) ≥1 vendor/spec RECOMMENDS or is NEUTRAL on P_dep AND
  (ii) no dominant WARNS consensus, AND (iii) SHARED is a substantial share of the sample
  (pre-registered threshold: SHARED ≥ 1/3 of multi-user servers coded). 
- **Weak P_dep → downscale** iff (i) every relevant vendor WARNS (shared-credential =
  misconfig) OR (iii) SHARED < 1/3. Then §7.4 "NO-GO (downscale)": C1′ measurement/hardening,
  venue ACSAC/RAID (A), not NDSS — reported honestly.
- Mixed/borderline → report the numbers and bring the GO/downscale call to the author.

Output: `pilot/ideation/08_PDEP_CENSUS.md` (vendor table + server table + the decision-rule
result). Evaluation type: this is desk research (document coding), labelled as such — it is
NOT a real_system measurement and makes no (P) claim of its own; it only establishes the
deployment-prevalence premise for RDX-06's U_x attribution.
