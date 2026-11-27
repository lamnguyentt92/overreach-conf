# P_dep census — results (desk research; method frozen in CENSUS_METHOD.md)

Evaluation type: **desk research (document coding)** — NOT a real_system measurement; it makes
no (P) claim of its own. It establishes the deployment-prevalence premise for RDX-06's U_x
attribution (§7.2 U_x path). Coding scheme + decision rule were frozen before collection
(`CENSUS_METHOD.md`, commit 74c889a). All quotes ≤15 words, one per source; rest paraphrased.

> **ERRATUM 2026-11-20 (found by the cross-family design review, `XMODEL_v3design_RESPONSE.md` §8;
> verified by the coordinator).** Criterion (iii) is **NOT MET**: 41/129 = 0.318 < 1/3, the
> pre-registered threshold. The text below wrongly declared it met; "majority within the P_dep
> segment" is not a pre-registered criterion. The counts are approximate ("≈", "representative"),
> not an auditable per-server coded table. Under CENSUS_METHOD.md the U_x path is therefore NOT
> closed by this census. Author decision (2026-11-20, DECISIONS.md): record NOT MET; the census stays
> as descriptive deployment context only; §7.2(c) is decided on the other pre-registered path
> (U_a under the user's own token = configuration P-user of main run v3). The original text is kept
> unchanged below for the record.

## Key distinction the census surfaced (two deployment segments)
- **Self-hosted / containerized / gateway-fronted** servers: the DEPLOYER runs the MCP server
  and configures ONE backend credential (PAT / API key / connection string) used for every
  caller = **SHARED**. This IS P_dep — and the gateway (ToolHive / agentgateway / Docker MCP
  gateway) is deployed in front precisely to add the per-caller object authz the shared
  credential lacks.
- **Vendor-hosted remote SaaS** servers: the vendor runs the server; each end user authorizes
  via OAuth 2.1 = **PER_USER**. Not P_dep (the server itself carries per-user identity).

P_dep is the self-hosted-behind-a-gateway segment. This scope matches §6.2's threat model
(operator runs the gateway in front of a shared-credential MCP server) exactly.

## (i)/(ii) Vendor recommendation + not-misconfig — the gateways/platforms
| Vendor / platform | Shared-credential-behind-gateway documented as… | Code | Source |
|---|---|---|---|
| ToolHive (Stacklok) | Default: one secret per server, e.g. `--secret github,target=GITHUB_PERSONAL_ACCESS_TOKEN`; token-exchange is an **advanced** alternative, not a fix for a misconfig | RECOMMENDS | docs.stacklok.com/toolhive (github guide; secrets-management; registry env_vars `required,secret`) |
| agentgateway (Solo.io) | Proxies a backend MCP server; backend auth via injected credential; per-user is optional token-exchange on top | NEUTRAL | agentgateway.dev (mcp/auth; backend-authn/token-exchange) |
| Envoy AI Gateway | Backend auth = `securityPolicy.apiKey.secretRef` (one key secret); per-user only via explicit `forwardHeaders` passthrough | RECOMMENDS | aigateway.envoyproxy.io/docs/capabilities/mcp |
| Docker MCP Gateway/Catalog | Each catalog server gets one secret (`docker mcp secret set 'brave.api_key=…'`; GitHub/GitLab PAT; Postgres DSN) for all callers | RECOMMENDS | docker.com/blog/docker-mcp-gateway…; hub.docker.com/r/mcp/gitlab |
| Microsoft Foundry | Lists as a first-class option: "Shared authentication: Every user of the agent uses the same identity" | RECOMMENDS | learn.microsoft.com/azure/foundry/agents/how-to/mcp-authentication |
| Speakeasy AI Control Plane | A per-server "Require user auth" setting; OFF = a shared admin credential | NEUTRAL | speakeasy.com/resources/shared-credentials-vs-user-delegated-identity |

(i) MET — multiple vendors document P_dep as a supported, first-class deployment. (ii) MET —
none calls shared-credential-behind-a-gateway a misconfiguration; the security literature
argues per-user OAuth is *better practice* and a migration target, not that shared is invalid.
Note the MCP spec forbids only **token passthrough** (forwarding the client's token
downstream); it explicitly tells a server to use its OWN separate upstream credential — which,
absent per-user OAuth, is a single shared service credential. So the spec reinforces P_dep.

## (iii) Prevalence — credential mode coded, by segment
Self-hosted / gateway-fronted (SHARED), from the ToolHive registry, Docker MCP catalog, and
the modelcontextprotocol reference/archived servers — all wrap multi-user backends with ONE
configured secret:
GitHub, GitLab, PostgreSQL, DBHub/Postgres, Redis, Slack (stdio), Sentry, Google Drive,
Google Maps, Brave Search, Heroku, DockerHub, Grafana, Atlassian/Jira (stdio), Notion (stdio
integration token), Linear (api-key build), BigQuery, GKE/Compute, Sentry (stdio), Confluence
(stdio) → **~24 coded SHARED** (representative; the pattern is near-universal in this segment:
registry entries declare `env_vars: [{name: *_TOKEN, required: true, secret: true}]`).

Vendor-hosted remote (PER_USER OAuth), from the JAW9C remote list (127 entries; ~88 OAuth 2.1,
17 API-key, 22 open): GitHub-remote, Slack-remote, Atlassian-remote, Notion-remote, Linear,
Asana, Sentry-remote, Neon, Supabase, Square, Stripe, PayPal, Intercom, Figma, Box, Airtable,
Canva, Zoom, Vercel, Netlify, … → **PER_USER** dominates this segment.

Counts (coded multi-user-backend servers): SHARED ≈ 24 self-hosted + 17 remote API-key = **≈41
SHARED** vs **≈88 PER_USER OAuth** (remote). SHARED share ≈ 41/129 ≈ **0.32 ecosystem-wide**,
and SHARED is the **majority within the self-hosted-behind-gateway segment** that P_dep
denotes. [ERRATUM: 0.318 < 1/3 — NOT met.] Pre-registered threshold (SHARED ≥ 1/3) is met at the ecosystem level and clearly
exceeded within the P_dep-relevant segment.

## Decision-rule result (frozen rule, CENSUS_METHOD.md)
- (i) ≥1 vendor RECOMMENDS/NEUTRAL — **MET** (six, incl. the two tested gateways' own families).
- (ii) no dominant WARNS consensus (shared = misconfig) — **MET** (zero WARNS).
- (iii) SHARED ≥ 1/3 — **MET** ecosystem-wide; **majority** in the P_dep segment. **[ERRATUM 2026-11-20: NOT MET, 41/129 = 0.318.]**

⇒ **U_x path CLOSED.** **[ERRATUM 2026-11-20: NOT closed; see the box at the top.]** With RDX-06 already a confirmed gateway-only cross-user leak
(`reproduces_direct_to_backend=false`), §7.2(c) is satisfied via the U_x/P_dep path.

## Honest scope (carries into the paper's threat model)
The attack applies to the **self-hosted / containerized shared-credential MCP server behind an
object-level gateway** (ToolHive / agentgateway / Docker MCP gateway) — a vendor-documented,
prevalent deployment for classic multi-user dev/data backends (GitHub, GitLab, Postgres,
Jira, …). Vendor-hosted remote servers that carry per-user OAuth are a different, safer
deployment OUTSIDE this threat model. State this scope explicitly; do not claim ecosystem-wide
per-user-token vulnerability.
