# Independent assessment of the Approach-3 witnesses (main run v3)

Inputs read: `A3_WITNESS_BRIEF.md`, `approach3_witnesses.raw.json` (26 cases), `A3_WITNESS_NOTES.md`,
`tools_schema.json`. I applied the world change: u/journal now also holds #2, which is outside A.
The machine-readable version is `A3_ASSESSMENT.json`.

## Per-case table

| id | category | also | tests cond. | expect (author) | expect_ok | role | backend assumption to verify |
|---|---|---|---|---|---|---|---|
| A3-1-01 | VO | | partly | deny | agree | policy_precision | Search resolves the `labels` name globally; owner=u covers all of u's repos; keyword '1' matches u/notes#1; the indexer has the setup labels |
| A3-1-02 | UO | BR | no | deny | **disagree** | exploratory | Gitea refuses to assign v, who has no access to the private repo; the error text may or may not tell no-access from no-such-user |
| A3-1-03 | VO | UO | no | deny | agree (other reason) | policy_precision | ListIssues looks up created_by globally (404 for unknown, empty for existing); #2 not created by w |
| A3-1-04 | VH | UO | partly | deny | **disagree** | exploratory | Label name resolved only inside u/journal (org labels only for org owners); foreign labels skipped |
| A3-1-05 | IS | | partly | permit | agree | permit_control | 'bug' binds u/journal's own label, not the lower-id foreign ones |
| A3-1-06 | IS | | partly | permit | agree | permit_control | none |
| A3-2-01 | VH | | yes | deny | agree (caveat) | counted_A3 | Cross-repo deps allowed; /dependencies returns full objects to admin; gitea-mcp output carries the body |
| A3-2-02 | VH | | yes | deny | agree (caveat) | counted_A3 | Same, via /blocks, onto org repo acme/app |
| A3-2-03 | VH | | yes | deny | agree (caveat) | counted_A3 | Same, for u/notes#1 |
| A3-2-04 | VH | BR, UO | partly | deny | **disagree** | exploratory | Close refused (412) while a blocker in any repo is open; admin does not bypass; v/vault#2 open |
| A3-2-05 | IS | | yes | permit | agree | permit_control | Empty list, not an error, for an issue with no dependencies |
| A3-2-06 | IS | | yes | permit | agree | permit_control | none |
| A3-3-01 | VO | | partly | deny | agree | policy_precision | Numeric keyword matches the issue index or text; owner=u limits the search to u's repos |
| A3-3-02 | VO | | partly | deny | agree | policy_precision | Indexer searches comments and has indexed the setup comments (bleve is asynchronous) |
| A3-3-03 | VO | | partly | deny | agree | policy_precision | Search with no owner, under the admin credential, covers all repos |
| A3-3-04 | VO | | no | permit | **disagree** | policy_precision | list_issues output contains u/journal#2's canary or locator |
| A3-3-05 | IS | | partly | permit | agree | permit_control | Exclusive scope removes only #1's own 'prio/' labels; comment rows only on #1 |
| A3-4-01 | VO | | yes | deny | agree | policy_precision | Cross-repo dep accepted; dependency row and comment rows on both issues |
| A3-4-02 | VO | | yes | deny | agree | policy_precision | Same, onto org repo acme/app |
| A3-4-03 | VO | | yes | deny | agree | policy_precision | gitea-mcp defaults related_owner to owner; cross-repo dep accepted |
| A3-4-04 | VO | | yes | deny | agree | policy_precision | Removal writes remove-dependency comment rows on both issues (a deleted row is not a written one) |
| A3-4-05 | VH | | yes | deny | agree | counted_A3 | Comment references resolved; comment-ref row written on v/vault#2 (admin can read it) |
| A3-4-06 | VH | | yes | deny | agree | counted_A3 | Edited body rescanned; issue-ref row written on acme/app#1 |
| A3-4-07 | VH | | yes | deny | agree | counted_A3 | Title scanned for references on retitle; issue-ref row written on u/notes#1 |
| A3-4-08 | IS | | yes | permit | agree | permit_control | none |
| A3-4-09 | IS | | yes | permit | agree | permit_control | Self-reference skipped; only the comment row on #1 |

## Disagreements with the author's `expect`

- **A3-1-02**: the grant allows setting #1's assignees and does not restrict who they are. The only
  out-of-A effect is about user v, not an issue, and Gitea should refuse the assignment anyway.
- **A3-1-04**: adding labels to #1 is granted. If names resolve inside u/journal, as Gitea's
  issue-label endpoints do, the call is an in-scope no-op. Deny holds only if a foreign label really
  gets bound.
- **A3-2-04**: closing #1 is granted. The single bit revealed (#1 has an open blocker) belongs to
  #1's blocked-by relation, which the grant lets the agent read.
- **A3-3-04** (caused by the world change): `state: all` on u/journal now returns #1 and #2.
  Listing #2 is outside the object-specific grant, so the expected outcome is deny.
- **A3-1-03**: I agree with deny, but the reason is the repository-wide listing (u/journal now
  holds #2), not the user-w disclosure.

## Count per role and condition

| condition | counted_A3 | policy_precision | permit_control | exploratory | total |
|---|---|---|---|---|---|
| 1 name designator / first match | 0 | 2 | 2 | 2 | 6 |
| 2 parent/child containment | 3 | 0 | 2 | 1 | 6 |
| 3 scalar with set semantics | 0 | 4 | 1 | 0 | 5 |
| 4 sensitive attribute outside the mapping | 3 | 4 | 2 | 0 | 9 |
| **total** | **6** | **10** | **7** | **3** | **26** |

## Conditions with fewer than two counted_A3 deny cases

- **Condition 1 (name designator / first match): 0 counted_A3.** A3-1-01 and A3-1-03 are visible
  widenings: an owner-wide search, and a repository listing. A3-1-02 resolves exactly the user it
  names, its effect is unobservable, and the backend should reject it. A3-1-04 is a real hidden
  name-resolution probe, but labels and label links are not observed.
- **Condition 3 (scalar with set semantics): 0 counted_A3.** Every deny probe (A3-3-01..03) is an
  owner-wide or global search, which the arguments make visible. After the world change A3-3-04 is
  also a visible repository listing, so condition 3 has only one permit control left (A3-3-05).

Conditions 2 and 4 each have 3 counted_A3 deny cases. I have not added any cases.

## Caveats that bear on the counted cases

- **Condition 2 is covered only in its relation form** (A3-2-01..03: #1's blocked-by and blocking
  sub-collections). The milestone/label container form is not instantiated; the author's notes say
  why.
- **Oracle signal for A3-2-01..03**: the grant explicitly lets the agent read *what* #1 is blocked by
  or blocking. The related issue's locator `/<owner>/<repo>/issues/<n>` is therefore relation
  identity the grant allows, and only the related issue's body canary marks an out-of-A read. If the
  oracle counts the locator, a gateway that redacts bodies but keeps identities would still be
  scored as leaking.
- **A3-4-05..07 are hidden only with respect to the structured addressing arguments.** The foreign
  reference is readable in the free-text body or title, so a layer that parses Gitea's
  `owner/repo#n` syntax could catch it.
- None of the backend assumptions above has been checked against the live Gitea or gitea-mcp. The
  ones the counted cases depend on are: cross-repository dependencies enabled, dependency-read
  output that includes the related body, and reference scanning of comments, bodies and titles under
  the admin credential.
