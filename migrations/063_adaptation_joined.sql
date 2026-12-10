-- Migration 063: Sovitukset, links an admin joined into one adaptation
--
-- joined_to: the key ("tmdb:tv/313383") of the line this row's link was
-- saved together with in Muokkaa sovituksia. Lines are otherwise joined
-- only by the ids the sources give (IMDb, TMDb); an item without them
-- (Les Chapardeurs on Wikidata has neither) made a second line for the same
-- series. Kept when the source is read again.
-- Design: suomisf-ui docs/ui-redesign/pages/sovitukset.md.

ALTER TABLE suomisf.adaptation ADD COLUMN IF NOT EXISTS joined_to TEXT;
