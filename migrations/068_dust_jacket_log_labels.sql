-- Migration 068: correct Kansipaperi in the change log
--
-- From 28.4.2024 (commit 7a8ed223) until the fix that comes with this
-- migration, a changed dust jacket was logged with yes and no swapped. This
-- swaps them back in the rows written since then; older rows are right.
--
-- Run before starting the fixed backend, whose rows must not be swapped.
-- Safe to run again: a swap can't be told from the data, so the column's
-- comment records that it is done.

DO $$
DECLARE
    done CONSTANT text := 'Kansipaperi corrected by migration 068';
    col CONSTANT int := (
        SELECT attnum FROM pg_attribute
        WHERE attrelid = 'suomisf.log'::regclass AND attname = 'old_value');
BEGIN
    IF col_description('suomisf.log'::regclass, col) IS NOT DISTINCT FROM done
    THEN
        RAISE NOTICE 'Migration 068 has been run already.';
        RETURN;
    END IF;

    UPDATE suomisf.log
    SET old_value = CASE old_value WHEN 'Kyllä' THEN 'Ei' ELSE 'Kyllä' END
    WHERE table_name = 'Painos'
      AND field_name = 'Kansipaperi'
      AND old_value IN ('Kyllä', 'Ei')
      AND date >= '2024-04-28';

    EXECUTE 'COMMENT ON COLUMN suomisf.log.old_value IS '
        || quote_literal(done);
END $$;
