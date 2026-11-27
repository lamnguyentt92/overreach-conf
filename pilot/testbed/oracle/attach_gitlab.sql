-- Attach the oracle's row-audit triggers to backend-2 (GitLab) tables, AFTER GitLab has migrated its
-- schema (release 0.4.0; mirrors attach_gitea.sql). Graph-independent instrumentation: records writes
-- (k = persistent_mutation); disclosure uses canaries instead.
--
-- Run: docker compose -f testbed/compose.gl.yml exec -T pg-gitlab \
--        psql -U pilot -d gitlabhq_production -f - < attach_gitlab.sql   (the seed does this). Safe to re-run.

-- 1. Verify the expected GitLab tables exist before attaching (fail loudly if a GitLab version
--    renamed them, so we never silently miss effects).
DO $$
DECLARE
    want text[] := ARRAY['issues','notes','system_note_metadata','issue_links',
                         'projects','namespaces','project_authorizations','members','users'];
    t text; missing text[] := '{}';
BEGIN
    FOREACH t IN ARRAY want LOOP
        IF to_regclass('public.' || t) IS NULL THEN missing := missing || t; END IF;
    END LOOP;
    IF array_length(missing, 1) IS NOT NULL THEN
        RAISE EXCEPTION 'GitLab tables missing (schema changed?): %', missing;
    END IF;
END $$;

-- 2. Attach the audit trigger to the tables that carry the pilot's objects and their write effects.
--    issues  = the objects; notes = comments AND the cross-reference "mentioned in" system notes;
--    issue_links = the relationship rows; system_note_metadata = the note's action tag.
SELECT oracle.attach_audit('public.issues');
SELECT oracle.attach_audit('public.notes');
SELECT oracle.attach_audit('public.issue_links');
SELECT oracle.attach_audit('public.system_note_metadata');

-- 3. Report what is attached, for the record.
SELECT tgrelid::regclass AS table, tgname AS trigger
FROM pg_trigger WHERE tgname LIKE 'oracle_audit_%' ORDER BY 1;
