-- Migration 062: Sovitukset, radio plays
--
-- kind 'rad': a radio play, one play (The War of the Worlds 1938, an
-- episode of The Mercury Theatre on the Air) or a radio drama series (The
-- Hitchhiker's Guide to the Galaxy 1978). A work with the new list tag
-- "kuunnelma" shows its radio adaptations, as elokuva and tv-sarja do; the
-- code finds the tag by name (ids differ between databases).
-- Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.

ALTER TABLE suomisf.adaptation DROP CONSTRAINT IF EXISTS adaptation_kind_check;
ALTER TABLE suomisf.adaptation ADD CONSTRAINT adaptation_kind_check
    CHECK (kind IN ('film', 'tv', 'ep', 'rad'));

INSERT INTO suomisf.tag (name, type_id)
SELECT 'kuunnelma', 7
WHERE NOT EXISTS (SELECT 1 FROM suomisf.tag WHERE name = 'kuunnelma');
