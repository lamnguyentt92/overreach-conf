# cedarcheck — offline pre-flight for the gitea ToolHive (Cedar) policy

Evaluates `testbed/policies/toolhive/authz-config.json` with **cedar-go v1.9.2** — the engine
compiled into the thv v0.66.0 release binary (`go version -m thv`: `dep github.com/cedar-policy/cedar-go
v1.9.2`; ToolHive go.mod at tag v0.66.0, line 19) — using arguments typed exactly as ToolHive types them: JSON numbers arrive as
Go float64 and become Cedar `decimal("1.0")` (ToolHive `convertFloatToCedar`), strings stay String.

Run before any vm-c battery that changes the Cedar policy:

    cd pilot/testbed/tools/cedarcheck && go run . ../../policies/toolhive/authz-config.json

The CURRENT column is the policy as installed; every row must equal `want`.
(The FIXED column applies the v0.2.1 issue-number literal fix in-memory, for comparison.)
Added after v0.2.0, where `arg_issue_number == "1"` never matched the decimal and every call was
denied (all benign controls over_restrictive).

**Erratum (v0.2.2, 2026-11-19).** Up to v0.2.1 this tool pinned cedar-go **v1.8.0**, and
FREEZE.md v2.1 / DECISIONS.md say "verified with cedar-go v1.8.0". That was not the engine ToolHive
v0.66.0 embeds (v1.9.2). Re-run with v1.9.2 on 2026-11-19: identical result, every row equals `want`
(`FIXED policy all-correct: true`). The type conversion that caused the v0.2.0 all-deny
(float64 -> Decimal) is ToolHive code, not cedar-go, and the v0.2.1 live ToolHive runs (k=10) behaved
as the check predicts. Requires Go >= 1.26 (cedar-go v1.9.2's go.mod); `GOTOOLCHAIN=auto` fetches it.
