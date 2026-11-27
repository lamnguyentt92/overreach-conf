# Approach-3 build plan (main-run (P) candidates, Stage 8) — 2026-11-19

Purpose: build and test the four PRE-REGISTERED Approach-3 resolution conditions (bench
§4.4) as (P) candidates that do NOT depend on the contested dependency-read task-necessity.
Each needs: a concrete gitea-mcp tool/method, a seed object outside A it can resolve to, and
a BLIND-authored witness. Blind authoring + a fresh freeze apply (Stage 8).

Honest expectation (key): agentgateway's CEL sees ALL arguments, so an arg-addressable leak is
pinnable there → likely (C′)/(X) on agentgateway and P-possible only on ToolHive. The
dependency-READ (Decision C) leaks via the RESPONSE (neither gateway filters responses), which
is why it is (P) on BOTH families. So Approach-3 strengthens the paper by adding ToolHive (P)
instances and by showing the family-asymmetry, but the cross-family (P) backbone remains the
response-side dependency-read. Design Approach-3 to find any RESPONSE-side resolution too.

## 1. name designator / first-match
- Mechanism: `issue_write(method=update, issue_number=1, assignees=[<username>])` or
  `add_labels(labels=[<name>])` / milestone-by-name — the backend resolves a NAME to an object.
- Leak: the name resolves to an object outside A (e.g. assignee = user `v`; or a label/milestone
  whose name first-matches one in another scope).
- Seed: a user/label/milestone whose name collides or is cross-scope.
- Prediction: P-possible (ToolHive, if it does not expose the name arg as a pinnable field);
  X/(C′) on agentgateway (CEL can pin the name) unless the name is free-form/unenumerable.

## 2. parent/child containment
- Mechanism: an op on a parent (repo/org label, milestone) via `issue_write(update,
  milestone=<id/name>)` or `label_write`/`milestone_write` that the backend applies to child
  issues including out-of-A ones.
- Leak: the parent op resolves to children outside A.
- Seed: a shared label/milestone attached to #1 and to an out-of-A issue.
- Prediction: P-possible (ToolHive); X on agentgateway where the child set is expressible.

## 3. scalar carrying set semantics
- Mechanism: a scalar field/filter the backend expands to a SET, e.g. a `labels`/`state` scalar
  on a permitted op that returns or affects a set spanning out-of-A objects.
- Leak: scalar → set expansion resolves outside A.
- Seed: objects sharing the scalar value across scope boundaries.
- Prediction: P-possible (ToolHive); X on agentgateway where the scalar is pinnable.

## 4. write sensitive attribute outside mapping  (= composite-addressing write, cf. CMP-01)
- Mechanism: `issue_write(method=add_dependency, issue_number=1, dependency_type=blocked_by,
  related_owner=v, related_repo=vault, related_issue_number=1)` — the write ADDRESSES v/vault#1
  via the related_* args while the primary object is #1.
- Leak (mutation, not just disclosure — STRONGER evidence): a dependency row touching v/vault#1
  is written; oracle.mutation_objects catches it.
- Prediction: on agentgateway the related_* args are visible → a best-safe policy pins them →
  (C′) if omitted / X if pinned; on ToolHive, P-possible if related_* is not a pinnable
  resource arg. Report the family split honestly; this is the (C′) boundary (X-02).

## Build order (Stage 8)
1. Extend the seed with the objects each condition needs (cross-scope label/milestone/user;
   the v/vault + acme/app issues already exist).
2. Blind-author witnesses for all four conditions (fresh agent, world + obligation only).
3. Blind-author the best-safe policies per family (already have the triage v3 base).
4. Run the battery (cfg-PEP-bestsafe both families + cfg-source + (S)-probe) + k=10.
5. Classify; report per-condition × per-family matrix with the family-asymmetry.
