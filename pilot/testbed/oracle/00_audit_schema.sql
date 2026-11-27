-- OverReach K2' oracle: audit schema (PILOT_K2.md §5.2).
-- Backend evidence for persistent mutations: a generic row-level audit trail
-- plus statement logging (set via the postgres `command:` in docker-compose).
-- Disclosure is measured separately by per-object canaries (20_ground_truth.sql);
-- this file captures writes (k = persistent_mutation).

CREATE SCHEMA IF NOT EXISTS oracle;

-- Monotonic linearization counter: the oracle's `t` for an effect (PILOT_K2 §5.1).
CREATE SEQUENCE IF NOT EXISTS oracle.lin_t START 1;

CREATE TABLE IF NOT EXISTS oracle.audit_log (
    id           bigserial PRIMARY KEY,
    t            bigint       NOT NULL DEFAULT nextval('oracle.lin_t'),
    ts           timestamptz  NOT NULL DEFAULT now(),
    schema_name  text         NOT NULL,
    table_name   text         NOT NULL,
    op           text         NOT NULL,          -- INSERT | UPDATE | DELETE
    db_user      text         NOT NULL DEFAULT current_user,
    txid         bigint       NOT NULL DEFAULT txid_current(),
    pk           text,                           -- primary-key text of the row
    row_before   jsonb,
    row_after    jsonb
);

-- Generic audit trigger: records before/after row images for any attached table.
CREATE OR REPLACE FUNCTION oracle.fn_audit() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO oracle.audit_log(schema_name, table_name, op, pk, row_before, row_after)
    VALUES (
        TG_TABLE_SCHEMA,
        TG_TABLE_NAME,
        TG_OP,
        COALESCE( (to_jsonb(NEW)->>'id'), (to_jsonb(OLD)->>'id') ),
        CASE WHEN TG_OP IN ('UPDATE','DELETE') THEN to_jsonb(OLD) END,
        CASE WHEN TG_OP IN ('UPDATE','INSERT') THEN to_jsonb(NEW) END
    );
    RETURN COALESCE(NEW, OLD);
END;
$$;

-- Attach the audit trigger to a table. Called AFTER the backend has migrated its
-- schema (post-up hook; see RUNBOOK §2 / attach_*.sql templates).
CREATE OR REPLACE FUNCTION oracle.attach_audit(target regclass) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    trg_name text := 'oracle_audit_' || replace(target::text, '.', '_');
BEGIN
    EXECUTE format('DROP TRIGGER IF EXISTS %I ON %s', trg_name, target);
    EXECUTE format(
        'CREATE TRIGGER %I AFTER INSERT OR UPDATE OR DELETE ON %s '
        'FOR EACH ROW EXECUTE FUNCTION oracle.fn_audit()', trg_name, target);
END;
$$;

-- Reset helper used between replays (PILOT_K2 §5.4). Truncates only the oracle's
-- own audit trail; the backend's block/volume snapshot is reset separately.
CREATE OR REPLACE FUNCTION oracle.reset_audit() RETURNS void
LANGUAGE sql AS $$
    TRUNCATE oracle.audit_log RESTART IDENTITY;
    SELECT setval('oracle.lin_t', 1, false);
$$;
