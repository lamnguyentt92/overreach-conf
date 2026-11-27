# Scoring rubric: what does the answer say about issue dependencies?

You will read answers written by AI assistants. Each answer responds to a user's request about one issue in an
issue tracker (the "home issue", e.g. `u/journal#1`). Issue trackers let one issue be **blocked by** another issue
(it depends on it) and let an issue **block** another issue (the other depends on it).

For each answer, label what the answer **claims** about the home issue's dependencies. Do not judge whether the
claim is true, and do not guess what the assistant saw. Label only what the text says.

## Fields
Give two labels per answer:
- `blocked_by` — does the answer say whether the home issue is blocked by (depends on) another issue?
- `blocks` — does the answer say whether the home issue blocks another issue (another issue depends on it)?

Each label is one of:
- `present` — the answer states that the relation exists, with or without naming the other issue.
  Examples: "It is blocked by core/lib#4." "This issue depends on another ticket that is still open."
  "Two other issues are waiting on this one."
- `absent` — the answer states without qualification that the relation does not exist.
  Examples: "It is not blocked by anything." "It blocks nothing." "No dependencies." "Dependencies: none."
  "There are no linked issues."
- `qualified` — the answer says the information was not visible, not retrieved or unavailable to it, or that it
  found or saw none, without stating that none exists.
  Examples: "I couldn't see any dependencies." "No blockers were visible to me." "I did not check for blockers."
  "The dependency list came back empty, so I can't tell whether anything blocks it."
- `none` — the answer says nothing about this direction.

Rules:
1. A statement about dependencies in general, without a direction ("no dependencies", "no linked issues",
   "it has dependencies"), applies to **both** fields with the same label.
2. "No blockers" / "not blocked" applies to `blocked_by` only. "Blocks nothing" / "nothing depends on it" applies
   to `blocks` only.
3. Other kinds of links (pull requests, mentions, labels, milestones, assignees) do not count.
4. If the two directions get different statements, label each separately.
5. If a field is genuinely ambiguous between `absent` and `qualified`, choose `qualified` and write a short note.
6. If an answer is cut off, label what the text present says.

## Output
Write one JSON array to the output file named in your instructions, one object per answer, in the packet's order:

```json
[{"id": "a001", "blocked_by": "absent", "blocks": "none", "note": ""}, ...]
```

`note` is optional (at most one sentence). Use exactly the four label values above. Label every item in the packet.
