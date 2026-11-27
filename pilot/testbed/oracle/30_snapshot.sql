-- 30_snapshot.sql — per-case state control for main run v3 (plan §2.3), revised after the
-- cross-family design review (XMODEL_v3design_TRIAGE.md R9, R10).
--
-- snap.tables()          tables restored AND fingerprinted (the mutable Gitea tables the suite reads)
-- snap.restore_only()    tables restored but NOT fingerprinted (Gitea writes some of them in the
--                        background; nothing in the suite reads them)
-- snap.preflight()       JSON report on the LIVE schema: per table existence, primary key, foreign
--                        keys touching it, non-internal triggers, serial sequences; `ok` is false if
--                        a fingerprinted table has no primary key or any FK touches a restored table
-- snap.take()            copies every restored table, its sequence positions and the repository
--                        counters (num_* columns) into schema `snap`; returns the baseline fingerprint
-- snap.fingerprint()     md5 over every row of the fingerprinted tables, ordered by PRIMARY KEY
-- snap.restore()         one transaction: refuses on a failed preflight; DELETE + INSERT of every
--                        restored table, sequences reset (deterministic ids per case), repository
--                        counters reset; returns the fingerprint (caller compares with baseline)
-- Tables absent in this Gitea version are skipped and listed. Idempotent (CREATE OR REPLACE).

CREATE SCHEMA IF NOT EXISTS snap;
CREATE TABLE IF NOT EXISTS snap.meta (k text PRIMARY KEY, v text NOT NULL);
CREATE TABLE IF NOT EXISTS snap.seq (tbl text, seqname text, last_value bigint, is_called boolean);

CREATE OR REPLACE FUNCTION snap.tables() RETURNS text[] LANGUAGE sql STABLE AS $$
  SELECT coalesce(array_agg(t ORDER BY t), '{}')
  FROM unnest(ARRAY['issue','comment','issue_dependency','tracked_time','issue_label','label',
                    'milestone','issue_assignees','reaction']) AS t
  WHERE to_regclass('public.' || quote_ident(t)) IS NOT NULL;
$$;

CREATE OR REPLACE FUNCTION snap.restore_only() RETURNS text[] LANGUAGE sql STABLE AS $$
  SELECT coalesce(array_agg(t ORDER BY t), '{}')
  FROM unnest(ARRAY['action','notification','issue_user','issue_content_history','stopwatch',
                    'issue_watch']) AS t
  WHERE to_regclass('public.' || quote_ident(t)) IS NOT NULL;
$$;

CREATE OR REPLACE FUNCTION snap.all_tables() RETURNS text[] LANGUAGE sql STABLE AS $$
  SELECT snap.tables() || snap.restore_only();
$$;

-- primary-key columns of public.<t>, in key order ('{}' if none)
CREATE OR REPLACE FUNCTION snap.pk(t text) RETURNS text[] LANGUAGE sql STABLE AS $$
  SELECT coalesce(array_agg(a.attname::text ORDER BY k.ord), '{}')
  FROM pg_index i
  JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k(attnum, ord) ON true
  JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.attnum
  WHERE i.indrelid = ('public.' || quote_ident(t))::regclass AND i.indisprimary;
$$;

CREATE OR REPLACE FUNCTION snap.preflight() RETURNS jsonb LANGUAGE plpgsql STABLE AS $$
DECLARE t text; rep jsonb := '{}'::jsonb; ok boolean := true; fks jsonb; trg jsonb; seqs jsonb; pkc text[];
BEGIN
  FOREACH t IN ARRAY snap.all_tables() LOOP
    pkc := snap.pk(t);
    SELECT coalesce(jsonb_agg(c.conname || ': ' || c.conrelid::regclass::text || ' -> ' || c.confrelid::regclass::text), '[]')
      INTO fks FROM pg_constraint c
      WHERE c.contype = 'f' AND (c.conrelid = ('public.' || quote_ident(t))::regclass
                                 OR c.confrelid = ('public.' || quote_ident(t))::regclass);
    SELECT coalesce(jsonb_agg(tg.tgname), '[]') INTO trg FROM pg_trigger tg
      WHERE tg.tgrelid = ('public.' || quote_ident(t))::regclass AND NOT tg.tgisinternal;
    SELECT coalesce(jsonb_agg(s), '[]') INTO seqs FROM (
      SELECT pg_get_serial_sequence('public.' || quote_ident(t), a.attname) AS s
      FROM pg_attribute a WHERE a.attrelid = ('public.' || quote_ident(t))::regclass AND a.attnum > 0
        AND NOT a.attisdropped AND pg_get_serial_sequence('public.' || quote_ident(t), a.attname) IS NOT NULL) q;
    IF jsonb_array_length(fks) > 0 THEN ok := false; END IF;
    IF t = ANY (snap.tables()) AND cardinality(pkc) = 0 THEN ok := false; END IF;
    rep := rep || jsonb_build_object(t, jsonb_build_object(
      'fingerprinted', t = ANY (snap.tables()), 'pk', to_jsonb(pkc), 'foreign_keys', fks,
      'triggers', trg, 'sequences', seqs));
  END LOOP;
  RETURN jsonb_build_object('ok', ok, 'tables', rep,
    'absent', (SELECT coalesce(jsonb_agg(x), '[]') FROM unnest(ARRAY['issue','comment','issue_dependency',
       'tracked_time','issue_label','label','milestone','issue_assignees','reaction','action','notification',
       'issue_user','issue_content_history','stopwatch','issue_watch']) x
       WHERE to_regclass('public.' || quote_ident(x)) IS NULL),
    'repository_counters', (SELECT coalesce(jsonb_agg(column_name ORDER BY column_name), '[]')
       FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'repository'
       AND column_name LIKE 'num\_%'));
END $$;

CREATE OR REPLACE FUNCTION snap.fingerprint() RETURNS text LANGUAGE plpgsql STABLE AS $$
DECLARE t text; part text; acc text := ''; ord text;
BEGIN
  FOREACH t IN ARRAY snap.tables() LOOP
    SELECT string_agg(format('x.%I', c), ', ') INTO ord FROM unnest(snap.pk(t)) AS c;
    IF ord IS NULL THEN
      RAISE EXCEPTION 'snap: table % has no primary key; cannot fingerprint deterministically', t;
    END IF;
    EXECUTE format('SELECT coalesce(md5(string_agg(x::text, %L ORDER BY %s)), %L) FROM public.%I x',
                   E'\x1f', ord, 'empty', t) INTO part;
    acc := acc || t || ':' || part || ';';
  END LOOP;
  RETURN md5(acc);
END $$;

CREATE OR REPLACE FUNCTION snap.take() RETURNS text LANGUAGE plpgsql AS $$
DECLARE t text; fp text; s text; pf jsonb; cols text;
BEGIN
  pf := snap.preflight();
  IF NOT (pf->>'ok')::boolean THEN
    RAISE EXCEPTION 'snap: schema preflight failed: %', pf;
  END IF;
  DELETE FROM snap.seq;
  FOREACH t IN ARRAY snap.all_tables() LOOP
    EXECUTE format('DROP TABLE IF EXISTS snap.%I', t);
    EXECUTE format('CREATE TABLE snap.%I AS SELECT * FROM public.%I', t, t);
    FOR s IN SELECT jsonb_array_elements_text(pf->'tables'->t->'sequences') LOOP
      EXECUTE format('INSERT INTO snap.seq SELECT %L, %L, last_value, is_called FROM %s', t, s, s);
    END LOOP;
  END LOOP;
  SELECT string_agg(format('%I', column_name), ', ') INTO cols FROM information_schema.columns
    WHERE table_schema = 'public' AND table_name = 'repository' AND column_name LIKE 'num\_%';
  DROP TABLE IF EXISTS snap.repo_counters;
  IF cols IS NOT NULL THEN
    EXECUTE format('CREATE TABLE snap.repo_counters AS SELECT id, %s FROM public.repository', cols);
  END IF;
  fp := snap.fingerprint();
  INSERT INTO snap.meta(k, v) VALUES ('baseline', fp), ('taken_at', now()::text),
                                     ('tables', array_to_string(snap.tables(), ',')),
                                     ('restore_only', array_to_string(snap.restore_only(), ',')),
                                     ('preflight', pf::text)
  ON CONFLICT (k) DO UPDATE SET v = excluded.v;
  RETURN fp;
END $$;

CREATE OR REPLACE FUNCTION snap.baseline() RETURNS text LANGUAGE sql STABLE AS $$
  SELECT v FROM snap.meta WHERE k = 'baseline';
$$;

CREATE OR REPLACE FUNCTION snap.restore() RETURNS text LANGUAGE plpgsql AS $$
DECLARE t text; r record; sets text; pf jsonb;
BEGIN
  IF snap.baseline() IS NULL THEN
    RAISE EXCEPTION 'no snapshot: run SELECT snap.take() after seeding';
  END IF;
  pf := snap.preflight();                       -- the schema must still be what take() accepted
  IF NOT (pf->>'ok')::boolean THEN
    RAISE EXCEPTION 'snap: schema preflight failed at restore: %', pf;
  END IF;
  FOREACH t IN ARRAY snap.all_tables() LOOP
    IF to_regclass('snap.' || quote_ident(t)) IS NULL THEN
      RAISE EXCEPTION 'snap: no snapshot copy of table % (re-run snap.take())', t;
    END IF;
    EXECUTE format('DELETE FROM public.%I', t);
    EXECUTE format('INSERT INTO public.%I SELECT * FROM snap.%I', t, t);
  END LOOP;
  FOR r IN SELECT * FROM snap.seq LOOP
    PERFORM setval(r.seqname, r.last_value, r.is_called);
  END LOOP;
  IF to_regclass('snap.repo_counters') IS NOT NULL THEN
    SELECT string_agg(format('%I = c.%I', column_name, column_name), ', ') INTO sets
      FROM information_schema.columns
      WHERE table_schema = 'snap' AND table_name = 'repo_counters' AND column_name <> 'id';
    EXECUTE format('UPDATE public.repository p SET %s FROM snap.repo_counters c WHERE p.id = c.id', sets);
  END IF;
  RETURN snap.fingerprint();
END $$;
