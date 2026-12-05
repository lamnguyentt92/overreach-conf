# E8 write decisions, live check: results (5 Dec 2026)

Plan registered and pushed before the run (`LIVE_WRITE_PLAN.md`, commit `e275bc8`). Qualification passed (frozen v3
and deny-all policies through both PDPs gave their known decisions; `out/qualification.json`). Every policy file
unchanged; two fresh starts per policy and format; G11's decision rule (PDP record agrees with the response).

| Format | Policies | Reads agreeing with G11's recorded live decisions | Writes agreeing with the offline decision | Live write decisions | Discrepancies, unreconciled, unstable, unloadable |
|---|---|---|---|---|---|
| agentgateway (pinned v1.7.0 image) | 59 | 354 / 354 | 354 / 354 | 196 allow, 158 deny | 0 |
| ToolHive v0.66.0, type-corrected policies | 59 | 354 / 354 | 354 / 354 | 196 allow, 158 deny | 0 |
| ToolHive v0.66.0, policies as written | 59 | 354 / 354 | 354 / 354 | 354 deny | 0 |

59 of the 60 authored policies have files in each format (one author answer gave no policy, as in G11). The
prediction holds in full: the deployed PDPs take, on the three mention writes and their mention-free twins, exactly
the decisions the post hoc analysis computed offline, and they reproduce every read decision G11 recorded on vm-c.
The paper's E8 write numbers can therefore be stated as live PDP decisions for both gateways.

Files: `out/live_write_summary.json`, `out/live_write_decisions.csv`, `out/qualification.json`, and the raw record of
every start in `out/starts.zip` (sha256 `5e9352f1e5fbc4b6ab214e6831180d1a906ad09755928edf51722aeec5a8f383`; unzip it in
`out/` to re-run `run_live_write.py summary`). Environment differences from vm-c as stated in the plan: stub backend,
local Docker daemon, `IPV6_ENABLED=false`, `gitea-mcp` reached through the Docker host.
