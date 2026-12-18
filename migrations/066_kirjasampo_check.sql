-- Migration 066: Kirjasampo check
--
-- An admin starts a check of the works tagged puuttuu_kirjasammosta; the
-- backend runs it slowly (one call to kirjasampo.fi a minute) and lists
-- the works Kirjasampo now has. A run has one item per author of the
-- tagged works and one per tagged work with no author; progress is saved
-- per item so a restarted backend carries on.
-- Design: suomisf-ui docs/ui-redesign/implementation/
-- 2026-12-19-kirjasampo-check.md. Idempotent.

CREATE TABLE IF NOT EXISTS suomisf.kirjasampo_check (
    id SERIAL PRIMARY KEY,
    started_at TIMESTAMP NOT NULL DEFAULT now(),
    started_by INTEGER REFERENCES suomisf."user"(id) ON DELETE SET NULL,
    finished_at TIMESTAMP,
    status VARCHAR(10) NOT NULL DEFAULT 'running'
        CHECK (status IN ('running', 'done', 'stopped')),
    total INTEGER NOT NULL DEFAULT 0,
    done INTEGER NOT NULL DEFAULT 0,
    current VARCHAR(300),
    error TEXT
);

CREATE TABLE IF NOT EXISTS suomisf.kirjasampo_check_item (
    id SERIAL PRIMARY KEY,
    check_id INTEGER NOT NULL
        REFERENCES suomisf.kirjasampo_check(id) ON DELETE CASCADE,
    person_id INTEGER REFERENCES suomisf.person(id) ON DELETE CASCADE,
    work_id INTEGER REFERENCES suomisf.work(id) ON DELETE CASCADE,
    status VARCHAR(10) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'done', 'failed')),
    note VARCHAR(300),
    CHECK ((person_id IS NULL) <> (work_id IS NULL))
);
CREATE INDEX IF NOT EXISTS kirjasampo_check_item_check
    ON suomisf.kirjasampo_check_item (check_id, status);

CREATE TABLE IF NOT EXISTS suomisf.kirjasampo_check_finding (
    id SERIAL PRIMARY KEY,
    check_id INTEGER NOT NULL
        REFERENCES suomisf.kirjasampo_check(id) ON DELETE CASCADE,
    work_id INTEGER NOT NULL
        REFERENCES suomisf.work(id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    kirjasampo_title VARCHAR(500),
    title_only BOOLEAN NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS kirjasampo_check_finding_check
    ON suomisf.kirjasampo_check_finding (check_id);

-- At most one running check, even if two admins press start at once.
CREATE UNIQUE INDEX IF NOT EXISTS kirjasampo_check_one_running
    ON suomisf.kirjasampo_check ((true)) WHERE status = 'running';
