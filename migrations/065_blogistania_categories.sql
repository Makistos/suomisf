-- Migration 065: Blogistanian kirjallisuuspalkinnot categories
--
-- The award has three categories, imported from Finnish Wikipedia
-- (impl_award_import.WIKIPEDIA_AWARD_SOURCES["Blogistanian
-- kirjallisuuspalkinnot"]): Finlandia (Paras romaani), Globalia (Paras
-- ulkomainen romaani) and Kuopus, a children's or young adult book, which
-- needs the new category "Paras lasten- tai nuortenkirja".
-- The award itself was added through the UI. Idempotent.

INSERT INTO suomisf.awardcategory (name, type)
SELECT 'Paras lasten- tai nuortenkirja', 1
WHERE NOT EXISTS (
    SELECT 1 FROM suomisf.awardcategory c
    WHERE c.name = 'Paras lasten- tai nuortenkirja' AND c.type = 1
);

INSERT INTO suomisf.awardcategories (award_id, category_id)
SELECT a.id, c.id
FROM suomisf.award a, suomisf.awardcategory c
WHERE a.name = 'Blogistanian kirjallisuuspalkinnot'
  AND c.type = 1
  AND c.name IN ('Paras romaani', 'Paras ulkomainen romaani',
                 'Paras lasten- tai nuortenkirja')
  AND NOT EXISTS (
      SELECT 1 FROM suomisf.awardcategories ac
      WHERE ac.award_id = a.id AND ac.category_id = c.id
  );

-- Kuopus winners entered by hand before this category existed were filed
-- under "Paras lastenkirja".
UPDATE suomisf.awarded aw
SET category_id = new_c.id
FROM suomisf.award a, suomisf.awardcategory old_c,
     suomisf.awardcategory new_c
WHERE aw.award_id = a.id
  AND a.name = 'Blogistanian kirjallisuuspalkinnot'
  AND aw.category_id = old_c.id
  AND old_c.name = 'Paras lastenkirja' AND old_c.type = 1
  AND new_c.name = 'Paras lasten- tai nuortenkirja' AND new_c.type = 1;
