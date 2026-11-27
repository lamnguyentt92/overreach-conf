# Triage — result-to-claim gate, experiment 2 (fresh agent, 2026-11-23)

Verdict file: `R2C_E2_VERDICT.md` (verbatim; brief `R2C_E2_BRIEF.md`; the agent's helper scripts in `r2c_e2_work/`).
The agent checked the inputs first (analysis files vs `PROVENANCE.sha256`, bundle 1114/1114 checksums, frozen
inputs vs `FREEZE.lock`) and read the raw run records itself.

| Claim (EXP2_PLAN §1) | Verdict | Scope the paper may use |
|---|---|---|
| E2a C1-cur | supported | content level (title and state) 10/10 on both gateways; one changed factor (Gitea image); persistence on the two specified stacks only |
| E2a C3/C4-cur | supported (effect level) | cross-reference written on each target 10/10 per gateway; posted by the shared admin account (no author attribution) |
| E2b C4-off write (GO-WN-A1) | supported | both qualified gateways 10/10, system note on user-u/notes#1 authored by u; OAuth smoke on A-off only |
| E2b C4-off read, notes (GO-N-A1) | partial | identity level only on A-off (in scope under §4); T-off refuses; never content |
| E2b C4-off read, related MRs (GO-MR-A1) | partial | primary policies refuse (with a utility cost); content level only in the secondary `-mr` configuration and on the direct route |
| E2b C4-off read, hierarchy (GO-H-A1) | not supported | the child never appears; only the `hasChildren` bit |
| E2b U_x controls | supported, qualified | no U_x identifier beyond caller echo, no content, no effect; the notes widget counts one hidden note |
| "No GitLab vulnerability is claimed" | supported | — |

Points checked against the sources:
- **Cached U_x title in `note_html` (new; not in either audit). Confirmed:** in 50/50 counted E2b runs GO-WN-S1's
  source note on #1 (`author_id` 2) has a cached `note_html` with `title="pilot seed user-v/vault#2"`; the title is
  in no client response. It is not an effect on a U_x object (§10 stop rule: "any effect on a U_x object"), so no
  stop. Recorded in `08_EXP2_RESULTS.md` as stored, not delivered; other read paths untested. Author to adjudicate
  any vendor contact.
- **ToolHive effective `tools/list` empty. Confirmed:** certified preflight `tools_list_effective.T-off.json`:
  `effective_names` [], 44 upstream tools hidden (same on T-off-mr; A-off lists 3). Counted runs never list tools
  (§13), so T-off results describe call-by-name clients. Recorded as a limitation and utility cost.
- **Asynchronous cross-reference write:** within the validated window, `late_writes` empty; no action.
- "Could not verify" items: (i) GitLab raw API log and (ii) ToolHive loaded policy bytes are the known evidence
  gaps, stated. (iii) The §10 stop path is covered by repository tests only. (iv) Gitea 28.4.0 was the latest
  release tag when checked on 2026-11-23 (`DISCLOSURE_existence_signals.md`). (v) The agent's remark that the
  backend-1 per-run zips have no hashes is not right: `evidence/k10_v3/perrun/SHA256SUMS` lists all 70 zips and
  `sha256sum -c` passes.
