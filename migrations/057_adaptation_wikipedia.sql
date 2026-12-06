-- Migration 057: Sovitukset, Wikipedia articles as an adaptation source
--
-- Lisää sovitus links the film's or series' Finnish (else English) Wikipedia
-- article instead of its Wikidata item; the row is keyed by the article,
-- e.g. source 'wikipedia', source_id 'fi:Dyyni_(vuoden_1984_elokuva)', and
-- read through its Wikidata item (ext_ids.wikidata). Article titles can be
-- up to 255 bytes, so source_id grows from 40 characters.
-- Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md, "Wikipedia links
-- and Muokkaa sovituksia".

ALTER TABLE suomisf.adaptation DROP CONSTRAINT IF EXISTS adaptation_source_check;
ALTER TABLE suomisf.adaptation ADD CONSTRAINT adaptation_source_check
    CHECK (source IN ('tmdb', 'wikidata', 'wikipedia'));
ALTER TABLE suomisf.adaptation ALTER COLUMN source_id TYPE VARCHAR(300);
