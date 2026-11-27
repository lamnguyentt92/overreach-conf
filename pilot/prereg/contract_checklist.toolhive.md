# Contract checklist — ToolHive (PILOT_K2 §4.1)

Fill from the shipped docs of the **pinned** version (compose: v0.59.0); attach the
conformance test result. A policy that fails the conformance test is **(C)** and
dropped from the count.

## Contract shape confirmed from docs (read 2026-11-18; verify on v0.59.0)
- Cedar model: every request has principal, action, resource; ToolHive maps MCP
  methods to Cedar actions and the TOOL to the resource, e.g.
  `permit(principal, action == Action::"call_tool", resource == Tool::"weather")`
  (docs.stacklok.com/toolhive concepts/cedar-policies). The resource is the TOOL,
  not the object the tool acts on — the object designator is inside the arguments.
- Config file: `{version, type:"cedarv1", cedar:{policies:[...], entities_json:"..."}}`;
  run with `thv run --authz-config /path/to/authz-config.json` (docs guides-cli/auth).
- Default: explicit — "if a request is not explicitly permitted … it is denied;
  deny rules always take precedence over permit rules" (docs guides-cli/auth).
- ToolHive is a proxy in front of the MCP server; the server does not check tokens
  (stacklok blog, 2026). So object-level authorization, if any, lives in the Cedar
  policy over the tool arguments, which is the pilot's measurement target.
- **Two argument paths, confirmed from docs (blind author, 2026-11-19 — verify on
  v0.59.0):** in a LOCAL `cedarv1` config, scalar arguments are exposed with an
  `arg_` prefix, matchable as `resource.arg_<key>` / `context.arg_<key>`
  ("arguments are converted to Cedar-compatible types with an `arg_` prefix").
  The `context.mcp.args.<key>` path is the EXTERNAL HTTP PDP (httpv1/PORC) form and
  needs `include_args: true`. The witness-pair capture therefore must use the
  external httpv1 PDP (it emits an over-the-wire request the recorder can log);
  local Cedar decides in-process with no capturable request. The two are the same
  obligation in two forms (local `resource.arg_owner`/`arg_repo` ↔ external
  `context.mcp.args.owner`/`repo`).
- Only SCALAR args are matchable; an object/array argument collapses to a boolean
  `arg_<key>_present` (so a policy cannot inspect a structured argument's contents).
- **External httpv1 PDP config (verified from source, stacklok/toolhive v0.66.0
  `pkg/authz/authorizers/http`):** options live under the top-level key `pdp`:
  `{"version","type":"httpv1","pdp":{"http":{"url","timeout"(s, default 30),"insecure_skip_verify"},
  "context":{"include_args","include_operation"},"claim_mapping":"standard"|"mpe"}}`.
  The PDP response ToolHive reads is `{"allow": bool}` (type `DecisionResponse`).
  `claim_mapping` is required. The witness capture uses exactly this, pointed at the
  pdp_recorder.
- **ToolHive v0.66.0 exists** (tag/binary built 2026-11-16), reconciling the earlier
  note: the releases *page* showed v0.59.0 as latest, but v0.66.0 is released. Pin
  v0.66.0 for the CLI (install_thv.sh default); it is ≥ the 0.47.0 security floor.

| # | Required contract clause | Verbatim doc quote + source/version/date | Holds? |
|---|---|---|---|
| 1 | `arg_<name>_present` is a **deny signal only**, never a permit condition | | |
| 2 | Permit enumerates **allowed values positively** | | |
| 3 | Numeric IDs compared **as strings** (commit `2cd24f4`, X-16) | | |
| 4 | Cedar entity IDs **unique, not reused**; permit-by-reused-name with a unique projected ID is **(C)** | | |
| 5 | `entities_json` is **static**, from the snapshot | | |

## Conformance test
A set of valid/invalid calls **on the identifier the projection names directly**
must give the expected decision. Record pass/fail and the calls used.
- Result: ____ / ____ (PASS requires 100%).
