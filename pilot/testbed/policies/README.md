# Policies (blind-authored) — placeholder until v0.2.0

The policies that are **counted** for C1 are **blind-authored** (PILOT_K2.md §4.3,
X-01): a second author (the blind-policy agent of §13, or a student/colleague)
writes them from the vendor documentation and the tool schema ONLY — without the
pilot hypothesis, `IDEA_K2.md`, or the result-class list — OR they are taken from
a vendor-published template. The pilot author does not write the counted policies.

This directory holds, per family, up to three policy variants (§4.3):
1. the blind-authored policy;
2. the vendor template, if one exists;
3. the tightest policy that still passes the benign-task suite.

Each policy ships with its documented-contract checklist (§4.1) and conformance
test (§4.1), recorded with author, source, version and date.

Subdirectories:
- `toolhive/`      — Cedar policies (+ static `entities_json` from the snapshot)
- `agentgateway/`  — CEL policies and/or AuthZEN binding to OpenFGA
- `opa/`           — Rego (optional third family, ContextForge/OPA)

v0.1.0 ships this framework and the empty directories. The policies themselves are
authored in v0.2.0 against the component versions that `pin_versions.sh` records at
bring-up, so the contract checklists quote the exact shipped docs (X-16: ToolHive's
`arg_<name>_present` is a deny-signal only; AuthZEN: a list/map returned by an
expression is ONE field value).
