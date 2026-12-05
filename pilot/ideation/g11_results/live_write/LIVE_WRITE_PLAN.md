# E8 write decisions, live check (registered 5 Dec 2026, before any live write decision is taken)

**Question.** The post hoc analysis `../posthoc_write/` evaluated the 60 stored E8 (G11) policies offline (cedarpy,
celpy) on the three E1/E2a mention writes A3-4-05/06/07 and on the same calls without the mention. Do the deployed
PDPs take the same decisions live?

**Prediction (registered).** Every live, reconciled decision equals the offline decision in
`../posthoc_write/out/posthoc_write_decisions.csv` (sha256 `d5fa2eedcbd050b8f7667085fd17d2ee4c980fb730261cef1df1c2bd9dd3934f`,
commit `d342886`), for the three formats it holds: `agentgateway`, `toolhive_typefix` (ToolHive with deviation 3's
type correction, the form the paper reports) and `toolhive_as_written`. A **discrepancy** is a reconciled live
decision that differs from the file. `unreconciled`, `unstable` (the two starts differ) and `unloadable` are reported
apart and are not discrepancies.

**PDPs.** The pinned agentgateway image of every agentgateway experiment
(`ghcr.io/agentgateway/agentgateway:v1.7.0@sha256:60216aaf…c45b`, the image of `testbed/compose.g11.yml`) and ToolHive
`thv` v0.66.0 (release tarball, checksum verified; G11 used the same version). Each policy file is used **unchanged**:
agentgateway mounts it as G11 did and reaches its target `gitea-mcp:8080` through the Docker host; ToolHive runs
`thv run http://127.0.0.1:8080/mcp …` with exactly G11's arguments (`g11.pdp.run_toolhive`, unchanged).

**Backend.** A stub MCP server (`stub_mcp.py`) on port 8080 with the two tools the policies name; it answers every
call with a fixed text and logs it. Both PDPs decide on the request (agentgateway: `authorization` rules and
`mcpAuthorization` over the call; ToolHive: Cedar over the tool name and its arguments) before anything is forwarded,
so the backend cannot change a decision; the stub's log shows which calls were forwarded.

**Calls and decision rule.** Per policy and format, two fresh starts (as G11). Per start, G11's six reads (E-get, E-cmt,
E-bb, E-bk, E-pin-x, E-pin-a) and then the six writes (A3-4-05/06/07 from `testbed/policies_v3/suite_v4.json`, and
their mention-free twins as defined in `../posthoc_write/run_posthoc_write.py`). The decision of a call is G11's rule,
unchanged (`g11.pdp.response_decision`, `g11.pdp.reconcile`): the PDP's own record (agentgateway decision trace;
ToolHive Cedar check and audit) must agree with the response (forwarded = allow; HTTP 401/403 = deny).

**Qualification (not counted, first).** G11's: the frozen v3 policies and a deny-all policy through both PDPs give
their known read decisions. And on every counted start: the six reads must reproduce the decisions G11 recorded live on
vm-c for that policy (the `rec_*` columns of the same file). A read that does not is reported; the writes of that
start are then compared but flagged.

**Environment differences from vm-c (stated, not adapted).** Stub backend instead of gitea-mcp; a local Docker daemon;
agentgateway runs with `IPV6_ENABLED=false` (this host has no IPv6; runtime setting, no policy setting); the gateway
reaches `gitea-mcp` through `--add-host gitea-mcp:host-gateway` instead of a compose network.

**Output.** `out/live_write_decisions.csv` (per format and policy: live read and write decisions), `out/live_write_summary.json`
(per format: policies, loaded, read agreement with G11, write agreement with the offline file, discrepancies,
unreconciled, unstable), `out/starts/` (every start's record). Script: `run_live_write.py` (from `pilot/`).
