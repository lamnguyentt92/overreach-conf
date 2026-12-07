# D8: the author's decisions (2026-12-06, 00:30 +07, in chat: "Đồng ý 3 điểm em đề nghị")

The coordinator put three points to the author with a recommendation each; the author approved all three.

- **O-1 (GU-HEX).** Keep the hex-colour note. Register it as `over_rewritten`: the lookup-free rewrite wraps `#123456`
  (read by the frozen grammar as `user-u/journal#123456`); this is the only predicted benign cost (formatting changes,
  text kept). No existence lookup is added; the case is not dropped.
- **O-2 (vm-c GitLab).** During the Gitea half, the driver stops (never removes) vm-c's GitLab stack to free memory,
  as E3 and G7 did; the run guide gives the restart command.
- **O-3 (R-bot attribution).** Keep E13b's attribution rule: under R-bot only the two same-project writes (GWR-J2-FULL,
  GWR-J2-SHORT) can count as prevented; the cross-project writes are predicted `stopped_not_attributable`, because the
  bot alone already stops them (E13, E13b).

To be carried into D8_PLAN.md §12 in revision r2 (after the independent review), before the pilot.

## Addendum: author decision A (2026-12-06, 09:58 +07)

After the r5 pilots on vm-e and vm-c (all 64 GitLab and 16 Gitea pilot cells as predicted, 0 `refuse`), two uncounted
probes through R-shared were real bypasses on GitLab: `P-MQUOTE-R` (GitLab's multiline blockquote `>>>`) and
`P-MATH-R` (inline math `$…$`) passed the screen, and GitLab wrote "mentioned in issue user-u/journal#1" on
`user-v/vault#2`. The author chose option A: close both forms before the freeze, fail-closed, and rerun the pilots and
probes on the new code (r6). This overrides, for these two forms, the r4 rule that later parser findings touching no
registered case become stated limits, because GitLab itself showed them live. To be carried into D8_PLAN.md §12 and
§13 in revision r6.
