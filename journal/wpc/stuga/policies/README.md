# Policies for the Stuga testbed (written blind)

This folder is empty on purpose. A separate author who has not seen `../cases.json`, the design draft or the
recon's case section writes two files here from `../POLICY_BRIEF.md`:

- `toolhive_authz.json`: ToolHive authorization config (Cedar).
- `agentgateway.yaml`: agentgateway config with the CEL rules.

`journal/scripts/wpc_run.sh stuga` refuses to start a real run while either file is missing. The files are
deployed through `../derive_policies.py`, which only fills in the placeholders named in the brief.
