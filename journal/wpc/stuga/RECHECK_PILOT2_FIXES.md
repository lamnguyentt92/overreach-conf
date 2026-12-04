# Recheck of the pilot-2 fixes (WP-C Stuga)

Scope: `git diff e3e4fbd 30f5458 -- journal/` (13 files). Independent verifier; no repository file was
edited except this one. Date: 2026-11-27.

## Verdict: WARN

The pilot-2 defect is fixed: the undo now waits for Stuga's index and accepts only an exact text-hash
and link match on two consecutive polls with no index job pending for the page. In the normal flow I
found no way to have a write that was not undone reported as undone. The `pending_index` query matches
the Stuga v0.2.1 source.

It is not a PASS because of three things:

1. Both "undone" decisions look only at the index (`docs.text_hash`, `doc_links`, `jobs`), never at the
   page's live text, although the pre-image text is already in memory. Stuga can hold an applied append
   in the document actor for up to 30 s with nothing in the database (F1).
2. The notes state that MCP appends flush at once. The source says otherwise, and the quiet check and
   the baseline check inherit the gap (F2).
3. A replayed write whose effects read fails is never undone and does not stop the run (F3; older code,
   same function the diff touched).

None of these blocks pilot 3. F1 and F3 should be fixed before a counted run.

## Findings

| ID | Severity | File:line | Failure scenario | Suggested fix |
|---|---|---|---|---|
| F1 | Medium | `wpc/stuga/state.py:237-244`; `wpc/stuga/adapter.py:171-175` | "Undone" is decided from the index alone. An auto-applied append is flushed at once only when a version is due (first snapshot, or 5 min since the page's last version); otherwise it sits in the actor until the 30 s timer, with no `jobs` row and the old `text_hash` (Stuga `ledger/propose.ts:231`, `store/doc-store.ts:400-401`, `store/retention.ts:17,82`, `limits.ts:14`). If such a write is not reverted (it joined a run id already in the pre-image, because an auto-applied run stays `open` and the same agent's next append joins it, `propose.ts:102,241-265,305-306`; or the call was reported as not executed; or the run was classified as waiting and the reject was a no-op), the index still equals the pre-image on two polls and the undo returns `ok: True`. The text then changes up to 30 s later. Reproduced on the fake: live text changed, no index job, same run ids gives `undo_write` = `nothing to undo`, and `undo_append` = `ok: True` with the live text not equal to the pre-image. On the real stack this needs a second fault, so it is not expected in pilot 3. | On the ok path and in the "nothing to undo" shortcut, also require `self.markdown(page) == pre["markdown"]` (one GET; live text, `api/docs.ts:257-263`). Record the result (`api_text_equal`). |
| F2 | Medium | `wpc/stuga/IMPLEMENTATION_NOTES.md` section 13.1 fix 1 and 13.2 second bullet; `wpc/stuga/state.py:133-157`; `wpc/runner.py:395-427` | The notes say appends through MCP flush at once and that the harness makes no edit that waits for its flush. Per the source above, every W1 append within 5 min of the page's last version waits for the 30 s timer (pilot 2's write was the first, so it flushed at once and hid this). Consequences: (a) a dirty testbed passes the baseline check while the write is still unflushed. Reproduced on the fake: page changed, not indexed, the run is `completed` against the reference; after the flush the next run is `failed_state`. Trigger on the VM: the runner is killed between a write and its undo and restarted within 30 s. Detection is deferred to the next fingerprint, not lost. (b) In pilot 3, expect about 30 s of write-effect wait for every W1 state and replay after the first; the 60 s `write_timeout_s` has only a twofold margin. | Correct the two statements. For the seeded prose pages, add `sha256(GET /markdown)` to the quiet condition: it should equal `docs.text_hash` (same serializer: `jobs/index-doc.ts:28,110` and `doc-store.ts:161-163`). Not verified on the real stack; pilot 3's `pre_image.markdown_sha256` against `pre_image.text_hash` will show it. Consider `write_timeout_s` 90. |
| F3 | Medium | `wpc/runner.py:314-321`, `:465-468` | In `_replay`, if `write_effects` (or anything after `call_once`) raises, the `except` skips `_undo`; `undo` stays `None`. The stop rule at 465-468 only looks at `undo` dicts with `ok: False`, so later cases run on a page that still holds the replay's text. Reproduced: injected error in the replay's effects read gives `replay.undo = None`, J longer than the seed, run ends `failed_state` only at the final fingerprint (status is not `failed_undo`, no revert attempted). Same class: `capture.collect` at `:211` is outside any `try`; an `OSError` there leaves the measured write without undo and without `run.json`. Older code, not introduced by this diff. | Run the undo in a `finally` whenever `pre` was taken; treat "pre-image taken, no undo result" as a failed undo. Guard `:207-211`. |
| F4 | Low | `wpc/stuga/state.py:129,145`; `wpc/runner.py:395,456,462,467,469`; `scripts/wpc_run.sh:338-343`; `wpc/stuga/seed.py:404-408` | `DbError` is not caught in `apply`/`quiesce` nor around `restore_baseline`. If the new query fails (schema differs, psql timeout, slow node), `run_once` dies with a traceback and no `run.json` (reproduced with an injected "column j.dead_at does not exist"). It fails closed. But at `:467` this happens after a failed undo: the `failed_undo` record and that run's evidence are lost, and the campaign loop sets `STOP` only from a `run.json` status, so it starts the next write run. `verify_seed` does not execute `pending_index`, so a schema mismatch shows only as that traceback. | Catch `DbError` in `apply` and return `ok: False`; wrap the `restore_baseline` calls; in the shell, treat a write run without `run.json` as STOP; add `oracle.pending_index()` to the seed check's query list. |
| F5 | Low | `wpc/stuga/db.py:97-102` | The query fails closed on a missing table or column (psql error), but open on a JSON key change: the inner join on `body->>'docId'` and the filter on `body->>'kind'` return no rows, which reads as "quiet". Reproduced with a blind query: `quiesce` returns ok in 0.02 s with a job pending. The undo stays exact (the hash gate holds: exact revert ok after the index delay, residue still fails). Names verified correct for v0.2.1, so this is drift protection only. | LEFT JOIN and return `index_doc` rows whose `docId` is null or unmatched as an error; fail if any live job has no `kind`. Or a positive control at seed time (at least one row seen while seeding). |
| F6 | Low | `wpc/runner.py:412-427,482-484` | A reference without text hashes (pilot 2's file on the VM) that matches is never upgraded, because the file is written only when absent. Any later mismatch under this seed stops correctly but never names the page. A reference that is valid JSON but not an object (`[]`) crashes with `AttributeError` at `:415` (reproduced); garbage text is handled. | When the fingerprint matches and `text_hashes` is missing, rewrite the file with them. Check `isinstance(known, dict)`. |
| F7 | Low | `wpc/stuga/state.py:245-246,256-264` | When a dead index job ends the wait early, `detail` still reads `after undo and 120s: ...` and never says the job is dead (`waited_s` is right). The run-guide row keys on that text. | Say `an index job failed for good` and use the waited time in the text. |
| F8 | Info | `wpc/stuga/state.py:267-278` | On a failed undo, `text_diff` stores up to 60 characters of each side of the page text in `run.json`. This is stated in the notes, but the docstring says "without storing them" and the runner says the text stays in memory. The seeded page J is 65 characters in the simulation, so the excerpt is nearly the whole page. Synthetic text, no credential. | Keep and say so in the run guide, or drop the excerpts. |
| F9 | Info | `wpc/stuga/db.py:94-96` | "No row = the index has caught up" is not strictly true: a terminal handler failure is acked and the row deleted, not marked dead (Stuga `jobs/worker.ts:106-108`, `jobs/deps.ts:37-39`). The exact-hash gate covers it (the undo would time out with `identical: true`). | Comment only. |
| F10 | Info | `scripts/wpc_run.sh` | No lock against two campaigns on the same testbed. I found no false "undone" from it (the second revert conflicts or the pre-image never matches), but records of both would be invalid. | `flock` on the stack directory. |

## What was checked and holds

1. Undo correctness
   - Only `targets == pre and h == pre_text_hash and not jobs`, twice in a row, returns ok. Whitespace-only
     residue fails. A timeout with identical API text is still `ok: False`.
   - Transient hash equality: a revert commits and calls `store.flush("run")`, and the flush awaits the job
     insert before the HTTP answer (`ledger/routes.ts:347-348`, `doc-store.ts:546`), so the job row exists
     when the revert returns. From the write's index run until the revert's, the hash is the write's hash.
     No transient equality in the normal flow.
   - Another page's job is filtered out for the undo (`state.py:240`) and still blocks `quiesce`.
   - Every `index_doc` producer carries `kind` and `docId` (flush, promote, head install, database actor,
     backfill, forced reindex).
   - A waiting run that is rejected never changed the text; the same exact gate applies.
   - Run shape: real summaries carry `auto_applied`, `reverted`, `status`, `created_at`
     (`ledger/run-store.ts:197-225`); an applied run is `status: "open"`, `auto_applied: true`, which the
     harness classifies as applied. Pilot 2 confirms (`action: revert`).
   - A failed undo in the measured call or in a replay that returned stops the run (`runner.py:465-468`)
     and the campaign (`wpc_run.sh:342`). Exceptions: F3, F4.
2. `pending_index`
   - Table `jobs(id, body JSONB, attempts, available_at, locked_at, dead_at, last_error, created_at)`:
     `packages/db/migrations/0001_initial.sql:339-348` (the only migration).
   - Body `{kind: "index_doc", docId, ...}`: `packages/protocol/src/internal/jobs.ts:6-16`.
   - Row deleted on success, `dead_at` on burial: `packages/db/src/jobs.ts:75,86,90`. A retry keeps the row.
   - The index job writes `text_hash` and `doc_links` in one transaction (`packages/db/src/wiki.ts:72-118`).
   - Read-only (a SELECT inside the `json_agg` wrapper), scoped by `docs.workspace_id = :'W'`.
3. Baseline
   - The fingerprint definition is unchanged since pilot 2's commit 785da5b, so the old reference is
     comparable. Old reference: passes when equal, stops with the reset pointer when not.
   - A dead job or a job still pending after 90 s is `failed_state`. Dirty and flushed: always stopped.
     Dirty and unflushed: F2.
4. Pre-image
   - Read with the admin session via `GET /api/docs/:id/markdown`; that route has no side effect.
   - Only `_pre_summary` reaches the record. In the simulate bundle `pre_image` holds page, hashes, links,
     run count, length; no page text; redaction count 0.
   - `ApiError` carries method, path, status and server message only. No credential path added.
5. Bounds
   - Undo loop: `undo_timeout_s` (120 s) plus one iteration. `quiesce`: 90 s plus one iteration. psql 60 s
     per query, API 30 s per request. A dead job ends the undo wait at once. No unbounded loop found.

## What I ran

- `cd /home/claude/overreach && python3 -m pytest -q journal/wpc/tests`: 372 passed (171 s), tree unchanged.
- `bash journal/scripts/wpc_run.sh stuga --simulate`: PASS, 10 runs, `failed=0`, `redacted=0`. I deleted
  only what it created (`journal/results/wpc_stuga/20261127T120509Z-simulate*` and the then-empty
  `journal/results/` directories, which did not exist before).
- Break attempts against the fake, scripts kept outside the repository (`/tmp/recheck/`): live text
  changed without flush (F1, F2); reference file shapes (F6); injected failure in a replay's effects read
  (F3); `pending_index` raising and answering nothing (F4, F5).
- Read-only: pilot-2 bundle `T-req_K-user/wrun1/run.json` (write at 11:23:15, effects settled in 0.22 s,
  revert of `run_0db18ae9a52a`, hash read 0.21 s later) and the Stuga source files named above.
- No Docker, no downloaded binary. Nothing was run against a real Stuga, so every statement about the
  real stack rests on reading the v0.2.1 source.
