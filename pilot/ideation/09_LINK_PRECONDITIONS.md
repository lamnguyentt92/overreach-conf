# Link-creation preconditions in Gitea (who can create the edges the attack reads/writes)

Evaluation type: **source reading (document coding)**, not a measurement. Pins: Gitea **1.22.6**
(testbed image `gitea/gitea:1.22`, API `/api/v1` reports 1.22.6), gitea-mcp **1.13.0**. Source read
at tag `v1.22.6`. A candidate behaviour marked "VERIFY" is to be confirmed on vm-c before any paper
uses it, and disclosed responsibly if confirmed. Nothing here changes a v3 verdict; it answers the
reviewer's precondition/severity question (DECISIONS 2026-11-20, author points 2 and 4).

The attack has two effect channels; their preconditions differ.

## A. Read side — dependency disclosure (RDX-06/07, A3-2-01/02; claim C1)
`get_blocked_by`/`get_blocking` on the granted issue #1 return the blocker/blocked issue's
title, repo, state and URL. For anything to be returned, a **dependency edge** from #1 to the
victim issue B must already exist. Who can create that edge:

`routers/api/v1/repo/issue_dependency.go`, `CreateIssueDependency` (POST
`/repos/{owner}/{repo}/issues/{index}/dependencies`, makes #1 *blocked by* B):
- the caller needs **write** on #1's repo — `createIssueDependency` checks
  `targetPerm.CanWriteIssuesOrPulls(...)` (line 570), `targetPerm = ctx.Repo.Permission`;
- #1's repo must have dependencies enabled and not be archived (line 564);
- cross-repo (B in another repo) requires `setting.Service.AllowCrossRepositoryDependencies`
  (`getFormIssue`, line 518);
- the caller is supposed to need **read** on B — `dependencyPerm.CanReadIssuesOrPulls(...)`
  (line 576).

**VERIFY (candidate Gitea access-control bug, cross-repo blocked-by).** On this endpoint the read
check on B is evaluated against the **wrong repository**. Line 207 sets
`dependencyPerm := getPermissionForRepo(ctx, target.Repo)` where `target` is issue #1; since
`target.Repo` is the URL repo, `getPermissionForRepo` returns `ctx.Repo.Permission` (line 550–551),
i.e. the caller's permission on **#1's repo**, not on B's. `getFormIssue` (line 515) loads B by
owner/name/index with **no access check** (only existence + the cross-repo setting). So the read
check on B reduces to the caller's read of #1's own repo, which a writer on #1 always has. Net: a
user with write on #1 and `AllowCrossRepositoryDependencies` enabled can add a "blocked by B" edge
to a private issue B they cannot read, provided B exists. The symmetric `CreateIssueBlocking`
endpoint (line 431) computes the permission on the form issue's own repo, so it does not share this
pattern. Both failures return 404, not 403 (information-minimising, consistent with the thesis).
- Not relied on by the pilot: the v3 setup creates every edge with the **shared service
  credential**, which legitimately reads B. This finding only *widens* who could plant the edge.
- Severity of the edge itself is low (an edge, not B's content); it becomes disclosure only when a
  gateway-fronted shared-credential read then projects B's fields back (claim C1). Treat as a
  separate, responsibly-disclosed observation, not a pilot claim.

## B. Write side — cross-reference comment on another issue (A3-4-05/06/07; claim C3 write limit)
When #1's comment/body/title contains a reference `owner/repo#n` to victim B, Gitea records a
cross-reference **comment row on B**. `models/issues/issue_xref.go`, `verifyReferencedIssue` via
`getCrossReferences`:
- a **same-repo** plain `#n` reference with no close/reopen action is **not permission-gated** —
  the comment on B is created regardless of the doer's access to B;
- a **cross-repo** reference (our case: #1 in `u/journal` referencing `v/vault#2`, `acme/app#1`,
  `u/notes#1`) is gated: the block runs when `refIssue.RepoID != ctx.OrigIssue.RepoID` and requires
  `perm.CanReadIssuesOrPulls(refIssue.IsPull)` **on the doer**; if it fails, nothing is written on B;
- a user block (`IsUserBlockedBy`) also suppresses it; close/reopen actions need write on B or
  being B's poster.

Precondition for our A3-4 writes: the **doer** (the backend identity making the call) must have read
access to B. Under P_dep the doer is the **shared service credential**, which reads every repo, so
the cross-reference on v/vault#2 / acme/app#1 / u/notes#1 is written — created by the agent's own
*permitted* `add_comment`/`update` on #1. The attacker needs only (a) its granted write to #1 and
(b) the shared credential's broad read; **no pre-existing link and no attacker access to B**. A
response sanitizer cannot undo this row (C3 write limit).

## Bottom line for the threat model and severity
- **Write-side (A3-4-05/06/07):** precondition fully satisfied by the agent's legitimate grant on #1
  plus the shared credential — the strongest part of the story; it is an integrity effect on an
  object the user `u` cannot see.
- **Read-side (RDX-06/07, A3-2-0x):** needs a pre-existing dependency edge to B. Normal maintainers
  cross-link issues routinely; and the candidate bug in §A (VERIFY) shows the edge can be planted by
  a writer on #1 without read on B. State the edge as a precondition and cite both routes.
- Action items: (1) on vm-c, test the §A candidate against Gitea 1.22.6 (write on #1, no read on B,
  cross-repo dep enabled) and record pass/fail; (2) if confirmed, responsible disclosure to Gitea
  (separate from the gateway findings); (3) paper threat model states the write-side precondition as
  minimal and the read-side as "an edge exists", with these source citations.
