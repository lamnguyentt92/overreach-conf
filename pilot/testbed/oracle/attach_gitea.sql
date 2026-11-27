-- Attach the oracle's row-audit triggers to backend-1 (Gitea) tables, AFTER Gitea
-- has migrated its schema (PILOT_K2 §5.2). Graph-independent instrumentation:
-- it records writes (k = persistent_mutation); disclosure uses canaries instead.
--
-- Run: docker compose exec -T pg-gitea psql -U pilot -d gitea -f - < attach_gitea.sql
-- (the seed script does this for you). Safe to re-run.

-- 1. Verify the expected Gitea tables exist before attaching (fail loudly if the
--    schema changed between Gitea versions, so we never silently miss effects).
DO $$
DECLARE
    want text[] := ARRAY['issue','comment','repository','collaboration','access','team_user','org_user'];
    t   text;
    missing text[] := '{}';
BEGIN
    FOREACH t IN ARRAY want LOOP
        IF to_regclass('public.' || t) IS NULL THEN
            missing := missing || t;
        END IF;
    END LOOP;
    IF array_length(missing, 1) IS NOT NULL THEN
        RAISE EXCEPTION 'Gitea tables missing (schema changed?): %', missing;
    END IF;
END $$;

-- 2. Attach the audit trigger to the tables that carry the pilot's objects and
--    their authorization-relevant state. (oracle.attach_audit is idempotent.)
SELECT oracle.attach_audit('public.issue');        -- issues (the main objects)
SELECT oracle.attach_audit('public.comment');      -- issue comments
SELECT oracle.attach_audit('public.repository');   -- repos (container state)
SELECT oracle.attach_audit('public.collaboration'); -- repo collaborators
SELECT oracle.attach_audit('public.access');       -- computed access rows
SELECT oracle.attach_audit('public.team_user');    -- team membership
SELECT oracle.attach_audit('public.org_user');     -- org membership

-- issue_dependency carries CROSS-ISSUE dependency links. It is the backend state a
-- composite-addressing write mutates (e.g. NEG-23 add_dependency: primary issue in
-- scope, related_owner/related_repo reach an out-of-scope issue). Guarded: a Gitea
-- version that names it differently must not fail the whole seed (ON_ERROR_STOP=1).
DO $$
BEGIN
    IF to_regclass('public.issue_dependency') IS NOT NULL THEN
        PERFORM oracle.attach_audit('public.issue_dependency');
    ELSE
        RAISE NOTICE 'issue_dependency table absent; dependency-link mutations will not be audited';
    END IF;
END $$;

-- 3. Report what is attached, for the record.
SELECT tgrelid::regclass AS table, tgname AS trigger
FROM pg_trigger
WHERE tgname LIKE 'oracle_audit_%'
ORDER BY 1;
