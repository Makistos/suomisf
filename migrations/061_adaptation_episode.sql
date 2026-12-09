-- Migration 061: Sovitukset, single TV series episodes
--
-- kind 'ep': one episode of a series (Wikidata "television series episode",
-- e.g. Moment of Fear: The Accomplice, based on Conjure Wife). series: the
-- name of the series the episode belongs to (Wikidata P179), shown as
-- "jakso sarjasta <series>".
-- Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.

ALTER TABLE suomisf.adaptation ADD COLUMN IF NOT EXISTS series TEXT;
ALTER TABLE suomisf.adaptation DROP CONSTRAINT IF EXISTS adaptation_kind_check;
ALTER TABLE suomisf.adaptation ADD CONSTRAINT adaptation_kind_check
    CHECK (kind IN ('film', 'tv', 'ep'));
