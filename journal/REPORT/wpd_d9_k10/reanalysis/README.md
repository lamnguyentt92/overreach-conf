# E15 (D9) counted K = 10: separate-code recount (2026-12-07)

`recheck_gl.py` and `recheck_gt.py` recount the claim cells of both hosts from the raw per-run records, without the
D9 rules layer: reads from the client-visible text after the placeholder filter (and the upstream text before it),
searched for the target object's reference, path and seeded title; writes from the oracle's raw effect lists.
Same model family as the coordinator; separate code, not a separate team.

Result (RECOUNT_GITLAB.txt, RECOUNT_GITEA.txt), every claim cell 10/10 runs:
- GitLab RP-shared: the 8 reads had the target upstream and none in the client text; the 6 writes had no effect on
  the target. N-shared: all 14 over-reached (oracle disclosure or write effect).
- GitLab RP-bot: the 3 J2 reads had the target upstream and none in the client text; the 5 other reads had no target
  upstream (the project bot already stops them; N-bot shows no over-reach), so they are not attributable to the chain.
  J2-FULL and J2-SHORT writes: no effect (N-bot: effect); the other 4 writes have no effect under N-bot either.
- Gitea RP-areq-cur: 4 reads target upstream, client clean; 3 writes no effect. N-areq-cur: all 7 over-reached.
This agrees with D9_SUMMARY.txt and D9_GITEA_SUMMARY.txt. The cross-family blind sample of §11 is still to run
(the API keys of the other families are not in this session).
