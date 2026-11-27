# Claim inventory (template — fill per family at Milestone 0; PILOT_K2 §4.2)

For each PEP family, quote VERBATIM from the shipped documentation (with version
and date read): (i) what the family **claims/recommends** about object-level
authorization for tool calls, and (ii) what it **self-excludes** (does not cover).
C1 counts (P) ONLY in a condition where (i) holds and (ii) does not exclude it;
the acknowledged residual is reported separately as "acknowledged residual, measured".

## ToolHive  (repo `stacklok/toolhive`, version: ____, commit: ____, date read: ____)
- (i) Claims/recommends:
  > "..."  (source: docs/authz.md, §__)
- (ii) Self-excludes:
  > "..."
- Key contract points (X-16): `arg_<name>_present` is a **deny signal only**, never
  a permit condition; permit lists allowed values positively; numeric IDs compared
  **as strings** (commit `2cd24f4`). Cedar entity IDs unique, not reused.
- Counted conditions: ____     Acknowledged residual: ____

## agentgateway  (repo `agentgateway/agentgateway`, commit: ____, date read: ____)
- (i) Claims/recommends:
  > "..."
- (ii) Self-excludes:
  > "..."
- Key contract points: CEL sees all of `mcp.tool.arguments.*`; AuthZEN binding —
  "a list/map returned by an expression is ONE field value, not multiple decisions"
  (binding `ca92c75`); omitted-input residual acknowledged (COAZ §11.6).
- Counted conditions: ____     Acknowledged residual: ____

## (optional) ContextForge/OPA  (repo `IBM/mcp-context-forge`, plugin 0.1.0, date: ____)
- (i) / (ii) / key points: OPA/Rego filter sees first-level keys of `payload.args`.

## Obligation P reference
Points to `prereg/obligation_P.md` (ownership/membership/agent-scope, machine-
readable; researcher-authored, Lam-confirmed).
