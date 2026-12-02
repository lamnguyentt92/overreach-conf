# Policies for the Nextcloud testbed (written blind)

This folder is empty on purpose. A separate author who has not seen `../cases.json`, the design draft, the
recon's case section or `../IMPLEMENTATION_NOTES.md` writes three files here from `../POLICY_BRIEF.md` alone:

- `toolhive_authz.json`: ToolHive authorization config (Cedar).
- `agentgateway.yaml`: agentgateway config with the CEL rules.
- `POLICY_NOTES.md`: what was allowed or refused and why, and what could not be expressed.

After delivery, a third party lists exactly which decision inputs each file reads in `POLICY_INPUTS.json`
(same schema as `journal/wpc/stuga/policies/POLICY_INPUTS.json`) and an independent verifier confirms it; the
witness check gives no verdict before that (`../policy_gate.py`). Two Nextcloud additions (r2), both checked
by the gate and by `python3 -m wpc_nc.freeze check`:

- `brief_sha256` is `sha256sum journal/wpc_nc/POLICY_BRIEF.md` of the brief the blind author received
  (review N-9).
- `rendering` carries `"placeholders_compared_exactly": true`, set by the verifier only after reading both
  files and confirming that every placeholder (`{{JOURNAL_CALENDAR}}`, `{{JOURNAL_TASK_LIST}}`,
  `{{TEAM_CALENDAR}}`) appears only as a whole string literal compared exactly: `==`, `!=`, or membership in
  a list of literals (CEL `x in ["…"]`, Cedar `["…"].contains(x)`). Never inside a pattern or a partial
  match: Cedar `like`; CEL `matches`, `contains`, `startsWith`, `endsWith`. A display name such as
  `team (Some Name)` holds `(`, `)` and `.`, which a pattern reads as operators (review N-4). If any
  placeholder is used otherwise, the verifier leaves the flag out (or `false`) and says where in
  `rendering`; the witness then stays undetermined, as it should. Suggested shape:

  ```json
  "rendering": {"by": "journal/wpc_nc/derive_policies.py (byte substitution, nothing else)",
                "placeholders": ["JOURNAL_CALENDAR", "JOURNAL_TASK_LIST", "TEAM_CALENDAR",
                                 "NC_MCP_URL (agentgateway operator header only)"],
                "placeholders_compared_exactly": true}
  ```

`journal/scripts/wpcnc_run.sh` refuses to start a real run while either policy file is missing, and the
run guide's pilot block also waits for a `confirmed` `POLICY_INPUTS.json`. The files are deployed through
`../derive_policies.py`, which only fills in the placeholders named in the brief.
