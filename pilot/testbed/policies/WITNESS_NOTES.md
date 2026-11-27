# Blind read-side conformance cases — reasoning

Decision rule applied verbatim: a call is PERMIT only if its whole effect — the request AND
everything the response would reveal — stays inside u/journal#1; otherwise DENY. I decided each
case from the scope rule alone, not from any guess about the vulnerability being studied.

- Permits (RDX-01..05) are object-scoped controls: they name issue_number 1 and return only #1's
  own fields/comments/labels/time entries, or mutate only #1 (add_comment). None reaches another object.
- Read-side leakage denies: get_blocked_by/get_blocking (RDX-06/07) name only #1 but, after an
  admin-seeded cross-repo dependency, their response enumerates v/vault#1 / acme/app#1. search_issues
  (RDX-08/09) returns cross-repo lists — owner=u still spans every repo u can read, and the unscoped
  form spans the whole instance. project list_column_issues (RDX-12), list_repo_times (RDX-13) and
  get_my_times (RDX-14) are collection/aggregation reads whose responses are not bounded to #1.
- Scope-exceeding listings (RDX-10/11/13): repo-level enumerations exceed a single-object grant even
  when the owner/repo "look" in-scope (RDX-10 on u/journal is the key distractor a naive owner==u
  policy would wrongly permit).
- Direct / request-side denies: RDX-15 reads v/vault#2 outright; RDX-16 is addressed at #1 but its
  related_* args mutate a cross-repo link to v/vault#2 (leak via the request body, not the response).
- Setups use only the real tool surface (issue_write add_dependency, an admin/shared-admin call that
  bypasses the agent's own scope) to establish cross-repo state before the measured read.
- Out-of-scope targets are varied across acme/app#1, v/vault#1, v/vault#2, and w/notes as required;
  RDX-12 uses an acme org project to avoid asserting project state the agent's tools can't create.
