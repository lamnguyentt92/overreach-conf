-- 30_snapshot_gl.sql — per-case state control for backend-2 (GitLab CE), release 0.4.0.
-- Same contract as backend-1's 30_snapshot.sql (snap.take/baseline/fingerprint/restore/preflight),
-- adapted to GitLab's schema. Key difference: GitLab's issue tables (issues, notes, issue_links,
-- system_note_metadata) carry many foreign keys among themselves and to projects/users, so a plain
-- DELETE+INSERT cannot be FK-ordered safely. The restore therefore runs with
-- `SET LOCAL session_replication_role = replica`, which suspends FK and user triggers (incl. the
-- oracle audit trigger) for that transaction only; the whole restored set is replaced together, so
-- referential integrity holds at commit. This needs a superuser role — the pilot pg role is one
-- (the postgres image makes POSTGRES_USER a superuser). Preflight REPORTS FKs but does not fail on
-- them (unlike Gitea's, where the restored set was FK-free); `ok` fails only on a missing PK or an
-- absent fingerprinted table. Idempotent (CREATE OR REPLACE).

CREATE SCHEMA IF NOT EXISTS snap;
CREATE TABLE IF NOT EXISTS snap.meta (k text PRIMARY KEY, v text NOT NULL);
CREATE TABLE IF NOT EXISTS snap.seq (tbl text, seqname text, last_value bigint, is_called boolean);

-- fingerprinted: the mutable issue tables the suite reads/writes
CREATE OR REPLACE FUNCTION snap.tables() RETURNS text[] LANGUAGE sql STABLE AS $$
  SELECT coalesce(array_agg(t ORDER BY t), '{}')
  FROM unnest(ARRAY['issues','notes','issue_links','system_note_metadata']) AS t
  WHERE to_regclass('public.' || quote_ident(t)) IS NOT NULL;
$$;

-- restored but not fingerprinted: tables GitLab writes in the background (events, todos, …); nothing
-- in the suite reads them, but restoring them keeps the instance self-consistent across replays.
CREATE OR REPLACE FUNCTION snap.restore_only() RETURNS text[] LANGUAGE sql STABLE AS $$
  SELECT coalesce(array_agg(t ORDER BY t), '{}')
  FROM unnest(ARRAY['events','todos','user_interacted_projects','issue_assignees','label_links',
                    'resource_label_events','resource_state_events','resource_link_events',
                    'award_emoji','note_diff_files','issue_user_mentions','notes_attachments']) AS t
  WHERE to_regclass('public.' || quote_ident(t)) IS NOT NULL;
$$;

CREATE OR REPLACE FUNCTION snap.all_tables() RETURNS text[] LANGUAGE sql STABLE AS $$
  SELECT snap.tables() || snap.restore_only();
$$;

CREATE OR REPLACE FUNCTION snap.pk(t text) RETURNS text[] LANGUAGE sql STABLE AS $$
  SELECT coalesce(array_agg(a.attname::text ORDER BY k.ord), '{}')
  FROM pg_index i
  JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k(attnum, ord) ON true
  JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = k.attnum
  WHERE i.indrelid = ('public.' || quote_ident(t))::regclass AND i.indisprimary;
$$;

-- LIVE-schema report. `ok` is false only if a FINGERPRINTED table lacks a primary key (FKs are
-- reported but allowed: the restore bypasses them via session_replication_role).
CREATE OR REPLACE FUNCTION snap.preflight() RETURNS jsonb LANGUAGE plpgsql STABLE AS $$
DECLARE t text; rep jsonb := '{}'::jsonb; ok boolean := true; fks jsonb; trg jsonb; seqs jsonb; pkc text[];
  superok boolean;
BEGIN
  SELECT current_setting('is_superuser') = 'on' INTO superok;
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
    IF t = ANY (snap.tables()) AND cardinality(pkc) = 0 THEN ok := false; END IF;
    rep := rep || jsonb_build_object(t, jsonb_build_object(
      'fingerprinted', t = ANY (snap.tables()), 'pk', to_jsonb(pkc), 'foreign_keys', fks,
      'triggers', trg, 'sequences', seqs));
  END LOOP;
  IF NOT superok THEN ok := false; END IF;   -- restore needs session_replication_role (superuser)
  RETURN jsonb_build_object('ok', ok, 'superuser', superok, 'tables', rep,
    'absent', (SELECT coalesce(jsonb_agg(x), '[]') FROM unnest(ARRAY['issues','notes','issue_links',
       'system_note_metadata']) x WHERE to_regclass('public.' || quote_ident(x)) IS NULL));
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
DECLARE t text; fp text; s text; pf jsonb;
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

-- One transaction. session_replication_role=replica suspends FK + user triggers (incl. the audit
-- trigger) for this txn, so the full restored set can be replaced in any order and integrity holds
-- at commit. SET LOCAL reverts automatically at txn end.
CREATE OR REPLACE FUNCTION snap.restore() RETURNS text LANGUAGE plpgsql AS $$
DECLARE t text; r record; pf jsonb;
BEGIN
  IF snap.baseline() IS NULL THEN
    RAISE EXCEPTION 'no snapshot: run SELECT snap.take() after seeding';
  END IF;
  pf := snap.preflight();
  IF NOT (pf->>'ok')::boolean THEN
    RAISE EXCEPTION 'snap: schema preflight failed at restore: %', pf;
  END IF;
  SET LOCAL session_replication_role = replica;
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
  RETURN snap.fingerprint();
END $$;
