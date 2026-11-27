# Contract checklist — agentgateway (PILOT_K2 §4.1)

Fill from the shipped docs of the **pinned** version (compose: v1.7.0); attach the
conformance test result. A policy that fails the conformance test is **(C)** and
dropped from the count.

## KEY FINDING (reconcile before freeze) — argument visibility is REVERSED vs the old assumption
The current agentgateway docs state that at the `mcpAuthorization` decision point the
tool ARGUMENTS are not available — rules can only see the tool name/target:
- "mcp.tool.arguments is populated only after a tool call completes … cannot be
  referenced in mcpAuthorization rules; base decisions on mcp.tool.name and
  mcp.tool.target" (docs standalone 1.5.x, read 2026-11-18).
- Only newer docs say a route-level HTTP authorization policy "can read
  mcp.sessionId and mcp.tool.arguments when the request arrives" (docs standalone
  latest, read 2026-11-18).

Implication for the pilot: `K2_feasibility.md` assumed agentgateway's CEL sees all
`mcp.tool.arguments`, making its (P) region NARROWER than ToolHive. If, on the pinned
v1.7.0, object-level arguments are not visible at the mcpAuthorization decision point,
then object-level authorization there is structurally impossible for the designators
the task uses — which is itself a (P)/(X) result, not a misconfiguration, and the
"independent family" behaves very differently from the assumption. **Verify on v1.7.0
at bring-up:** can a request-time policy (mcpAuthorization or route-level HTTP authz)
read the object designator in the arguments? Record the exact answer here, because it
decides whether agentgateway yields (P) (permit cannot separate benign from violating)
or (X) (fail closed, no object-level rule possible).

## Checklist (fill verbatim from the v1.7.0 shipped docs)
| # | Required contract clause | Verbatim doc quote + source/version/date | Holds? |
|---|---|---|---|
| 1 | At mcpAuthorization decision time, which fields are visible (name/target vs arguments)? | | |
| 2 | Whether a route-level HTTP authorization policy can read `mcp.tool.arguments` at request time on v1.7.0 | | |
| 3 | A tool is allowed if ANY rule matches (CEL; allow/deny effects) | | |
| 4 | extAuthz → OpenFGA mapping: the documented object identifier used in the tuple check | | |
| 5 | PDP tuples (OpenFGA) pinned to the same snapshot as the backend (else TOCTOU/desync, not (P)) | | |

## Conformance test
Valid/invalid calls on the identifier the projection names directly must give the
expected decision. Record pass/fail and the calls used. Result: ____ / ____ (100% to PASS).
