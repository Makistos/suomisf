-- Migration 054: Palaute, messages to the admins
--
-- Anyone can send a message (a data error, a bug, other); signed-in senders
-- and admins continue the conversation in feedback_entry; pictures are files
-- in static/images/feedback/ (random names) listed in feedback_image.
-- Design: suomisf-ui docs/ui-redesign/pages/feedback.md.

CREATE TABLE IF NOT EXISTS suomisf.feedback (
    id SERIAL PRIMARY KEY,
    kind VARCHAR(10) NOT NULL CHECK (kind IN ('data', 'bug', 'other')),
    status VARCHAR(10) NOT NULL DEFAULT 'unread'
        CHECK (status IN ('unread', 'read', 'replied', 'done')),
    user_id INTEGER REFERENCES suomisf."user"(id) ON DELETE SET NULL,
    email VARCHAR(254),
    ip_hash VARCHAR(64),
    page_kind VARCHAR(20),
    page_id INTEGER,
    page_title VARCHAR(300),
    page_url VARCHAR(500),
    upload_token VARCHAR(64),
    upload_token_expires TIMESTAMP,
    admin_notes TEXT,
    admin_notes_by INTEGER REFERENCES suomisf."user"(id) ON DELETE SET NULL,
    admin_notes_at TIMESTAMP,
    status_by INTEGER REFERENCES suomisf."user"(id) ON DELETE SET NULL,
    status_at TIMESTAMP,
    user_seen_at TIMESTAMP,
    personal_data_removed_at TIMESTAMP,
    personal_data_removed_by INTEGER REFERENCES suomisf."user"(id) ON DELETE SET NULL,
    created TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS suomisf.feedback_entry (
    id SERIAL PRIMARY KEY,
    feedback_id INTEGER NOT NULL REFERENCES suomisf.feedback(id) ON DELETE CASCADE,
    author_user_id INTEGER REFERENCES suomisf."user"(id) ON DELETE SET NULL,
    from_admin BOOLEAN NOT NULL DEFAULT false,
    text TEXT NOT NULL,
    created TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS suomisf.feedback_image (
    id SERIAL PRIMARY KEY,
    entry_id INTEGER NOT NULL REFERENCES suomisf.feedback_entry(id) ON DELETE CASCADE,
    image_src VARCHAR(200) NOT NULL,
    created TIMESTAMP NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_feedback_status_created ON suomisf.feedback (status, created);
CREATE INDEX IF NOT EXISTS ix_feedback_user ON suomisf.feedback (user_id);
CREATE INDEX IF NOT EXISTS ix_feedback_ip_created ON suomisf.feedback (ip_hash, created);
CREATE INDEX IF NOT EXISTS ix_feedback_entry_feedback ON suomisf.feedback_entry (feedback_id);
CREATE INDEX IF NOT EXISTS ix_feedback_image_entry ON suomisf.feedback_image (entry_id);
