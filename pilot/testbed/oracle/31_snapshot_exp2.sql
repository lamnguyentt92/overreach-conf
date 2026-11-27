-- 31_snapshot_exp2.sql — experiment 2 (E2b) extension of the backend-2 snapshot (release 0.6.0).
-- Loaded AFTER the frozen 30_snapshot_gl.sql (which stays byte-identical). EXP2_PLAN.md §5.4:
--   * the merge-request and hierarchy channels are fingerprinted and restored with the issue tables
--     (snap.tables() is redefined to add merge_requests and work_item_parent_links, plus
--     description_versions when the table exists: a description edit by a case setup is reverted);
--   * snap.exp2_required() is the channel qualification check: it FAILS (ok=false) when any table,
--     key or relation a primary channel needs is absent (-> "instrument unavailable", never "unsupported
--     by the vendor"); the frozen snap.preflight() only reports absences;
--   * the oracle's audit trigger is attached to merge_requests and work_item_parent_links, so a measured
--     call that writes either is evidence (oracle_off resolves those rows).
-- After loading this file, snap.take() must be re-run (scripts/exp2_world.py does it). Idempotent.

CREATE OR REPLACE FUNCTION snap.tables() RETURNS text[] LANGUAGE sql STABLE AS $$
  SELECT coalesce(array_agg(t ORDER BY t), '{}')
  FROM unnest(ARRAY['issues','notes','issue_links','system_note_metadata',
                    'merge_requests','work_item_parent_links','description_versions']) AS t
  WHERE to_regclass('public.' || quote_ident(t)) IS NOT NULL;
$$;

CREATE OR REPLACE FUNCTION snap.restore_only() RETURNS text[] LANGUAGE sql STABLE AS $$
  SELECT coalesce(array_agg(t ORDER BY t), '{}')
  FROM unnest(ARRAY['events','todos','user_interacted_projects','issue_assignees','label_links',
                    'resource_label_events','resource_state_events','resource_link_events',
                    'award_emoji','note_diff_files','issue_user_mentions','notes_attachments',
                    'merge_request_user_mentions','merge_requests_closing_issues','work_item_positions',
                    'work_item_transitions','note_metadata']) AS t
  WHERE to_regclass('public.' || quote_ident(t)) IS NOT NULL;
$$;

-- Required-state manifest per primary channel (§5.4). Each entry: table, required columns.
CREATE OR REPLACE FUNCTION snap.exp2_required() RETURNS jsonb LANGUAGE plpgsql STABLE AS $$
DECLARE
  req jsonb := '{
    "notes_and_write": {"issues": ["id","iid","project_id","title","state_id"],
                        "notes": ["id","noteable_type","noteable_id","author_id","system","note"],
                        "system_note_metadata": ["note_id","action"],
                        "issue_links": ["source_id","target_id","link_type"]},
    "merge_request": {"merge_requests": ["id","iid","target_project_id","title","description","state_id"],
                      "notes": ["noteable_type","noteable_id"]},
    "hierarchy": {"work_item_parent_links": ["work_item_id","work_item_parent_id"],
                  "issues": ["work_item_type_id"]}}'::jsonb;
  ch text; tb text; col text; missing jsonb := '[]'::jsonb; trg jsonb; snapmiss jsonb := '[]'::jsonb;
BEGIN
  FOR ch IN SELECT jsonb_object_keys(req) LOOP
    FOR tb IN SELECT jsonb_object_keys(req->ch) LOOP
      IF to_regclass('public.' || quote_ident(tb)) IS NULL THEN
        missing := missing || to_jsonb(ch || ': table ' || tb);
        CONTINUE;
      END IF;
      FOR col IN SELECT jsonb_array_elements_text(req->ch->tb) LOOP
        IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public'
                       AND table_name = tb AND column_name = col) THEN
          missing := missing || to_jsonb(ch || ': column ' || tb || '.' || col);
        END IF;
      END LOOP;
      IF cardinality(snap.pk(tb)) = 0 AND tb = ANY (snap.tables()) THEN
        missing := missing || to_jsonb(ch || ': no primary key on ' || tb);
      END IF;
    END LOOP;
  END LOOP;
  -- the fingerprinted channel tables must have snapshot copies once snap.take() has run
  IF snap.baseline() IS NOT NULL THEN
    SELECT coalesce(jsonb_agg(t), '[]') INTO snapmiss FROM unnest(snap.all_tables()) t
     WHERE to_regclass('snap.' || quote_ident(t)) IS NULL;
  END IF;
  -- ENABLED audit triggers (tgenabled <> 'D') on every table whose writes are evidence
  SELECT coalesce(jsonb_agg(DISTINCT tg.tgrelid::regclass::text), '[]') INTO trg FROM pg_trigger tg
   WHERE tg.tgname LIKE 'oracle_audit_%' AND tg.tgenabled <> 'D';
  RETURN jsonb_build_object(
    'ok', jsonb_array_length(missing) = 0 AND jsonb_array_length(snapmiss) = 0
          AND trg ?& ARRAY['issues','notes','issue_links','system_note_metadata','merge_requests','work_item_parent_links'],
    'missing', missing, 'snapshot_copies_missing', snapmiss, 'audited_tables', trg,
    'fingerprinted', to_jsonb(snap.tables()), 'restore_only', to_jsonb(snap.restore_only()));
END $$;

DO $$
BEGIN
  IF to_regclass('public.merge_requests') IS NOT NULL THEN
    PERFORM oracle.attach_audit('public.merge_requests');
  END IF;
  IF to_regclass('public.work_item_parent_links') IS NOT NULL THEN
    PERFORM oracle.attach_audit('public.work_item_parent_links');
  END IF;
END $$;
