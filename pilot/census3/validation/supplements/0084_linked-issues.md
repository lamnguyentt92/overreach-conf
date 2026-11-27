# Unit 84 (codereviewbuddy) — what "linked issues" are in the PR description review
Source: PyPI codereviewbuddy 0.37.0, src/codereviewbuddy/tools/descriptions.py (around line 102) and models.py:91.

- The review of a PR description returns `linked_issues` as a list of strings built from the PR body:
  `linked_issues=[f"#{ref}" for ref in issue_refs]`. The model describes the field as "Issue references found
  (e.g. #123)".
- The tool does not fetch those issues; it reports the references it parsed from the body.
