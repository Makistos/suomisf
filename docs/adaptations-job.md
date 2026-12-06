# Sovitukset: the daily refresh job

Adaptation details (films and TV series of works tagged *elokuva* or
*tv-sarja*) are read from TMDb or Wikidata right after an admin's save
(`app/impl_adaptations.py`). This job, run daily on the workstation, does
the rest:

- re-reads **series still running** whose reading is over 30 days old, until
  they get an end year;
- re-reads items whose **last read failed** (TMDb down or slow during a save);
- reads links that were **never read**, of tagged works and tagged book
  series (`unread_links` walks every owner class: works, book series and
  short stories).

A Wikidata item that is not a film or series (the book's own item) is never
read again. Design: suomisf-ui `docs/ui-redesign/pages/sovitukset.md`.

| File | What |
|---|---|
| `scripts/adaptations_refresh.py` | the job (`--prod` for production); advisory lock 7301003 |
| `scripts/adaptations_job.sh` | opens the tunnel (the similarity jobs' settings), runs the job, closes it |
| `scripts/systemd/suomisf-adaptations.service` | runs the script |
| `scripts/systemd/suomisf-adaptations.timer` | daily, catching up after the machine was off |
| `scripts/systemd/suomisf-adaptations-failed.service` | a desktop notification when a run fails |

**What a run prints:** one line per item (`read tmdb:tv/94997: House of the
Dragon 2022–` or `failed tmdb:movie/841: …`) and a summary
(`suomisf (production): 2 read, 0 failed.`). A run with nothing to do takes
a few seconds. A failed read is not a failed run: it is retried the next day.

## Deploying a change with a migration

Run the migration **before** starting the new backend. The backend runs
`create_all()` when it starts: a table it cannot see yet is created in the
first schema of the search path (`public` on the server), and that empty copy
then hides the real `suomisf` table. That happened with 055 (2026-12-05):
the rows were moved into `suomisf.adaptation` and `public.adaptation` was
dropped. The `Adaptation` model now names its schema, so this table can't be
created in `public` again; other models still follow the search path.

## Rollout: book series adaptations (Part 2)

No migration. Deploy the backend, then the frontend right after it: the
old frontend misreads the book series items in `GET /api/adaptations` and
the inherited lines in the work editor. Before the next job run, give the
job's role the grants for book series and stories (Setup, step 3).

## Rollout: short story links and adaptations (Part 3)

Migration 060 (`storylink`) first, then the backend, then the frontend
(see "Deploying a change with a migration": the migration must come before
the backend starts). Before the next job run, give the job's role
`SELECT` on `suomisf.storylink` (Setup, step 3): the job reads tagged
stories' links, and without the grant every run fails.

## Setup

1. **The TMDb token** in the workstation's `.env` (and the server's, for the
   reads on save): `TMDB_API_KEY=` with TMDb's **API read access token** (the
   long `eyJ…` one, not the short API key). It is sent as a bearer header, so
   it never appears in an address, a stored error or a log.
2. **The tunnel** is the similarity jobs' (`docs/similarity-timer.md`, steps 1–2):
   `~/.config/suomisf/similarity.env` and `DATABASE_URL_TAG_SIMILARITY_PROD`
   in `.env`.
3. **Grants on production** for the role in `DATABASE_URL_TAG_SIMILARITY_PROD` (`tag_similarity`, `docs/tag-similarity-running.md`)
   (after migration 055), as the database owner:

   ```sql
   GRANT SELECT ON suomisf.work, suomisf.worktag, suomisf.worklink, suomisf.tag TO tag_similarity;
   GRANT SELECT, INSERT, UPDATE ON suomisf.adaptation TO tag_similarity;
   GRANT USAGE ON SEQUENCE suomisf.adaptation_id_seq TO tag_similarity;
   ```

   Since book series adaptations (Part 2) the job also reads the series'
   and stories' tags and links (`storylink` after migration 060, Part 3):

   ```sql
   GRANT SELECT ON suomisf.bookseries, suomisf.bookseriestag,
       suomisf.bookserieslink, suomisf.shortstory, suomisf.storytag,
       suomisf.storylink
       TO tag_similarity;
   ```

4. **A first run by hand:** `scripts/adaptations_job.sh` (or `--dev` for the
   dev database).
5. **The timer:**

   ```sh
   cp scripts/systemd/suomisf-adaptations*.{service,timer} ~/.config/systemd/user/
   systemctl --user daemon-reload
   systemctl --user enable --now suomisf-adaptations.timer
   systemctl --user list-timers suomisf-adaptations.timer
   ```

   The log: `journalctl --user -u suomisf-adaptations`.

## Wikipedia links (one-off, 2026-12-06)

Lisää sovitus now links a film's Finnish (else English) Wikipedia article
instead of its Wikidata item (migrations 057 and 058). Adaptations added
before that keep their Wikidata links until
`scripts/convert_wikidata_adaptation_links.py` swaps them: each Wikidata link
of a film or series becomes the item's article (deleted when the work already
has it), the article gets a copy of the item's row, any details typed by hand
move with it, and each work's history gets a `Linkit` row. Book items and
items with no fi/en article stay as they are (listed as `kept`).

1. Run migrations 057 and 058, then deploy the backend (in this order: see
   "Deploying a change with a migration").
2. **Dry run** (writes nothing; one line per link):
   `pdm run python scripts/convert_wikidata_adaptation_links.py`
3. **Apply**, naming the admin whose name the histories show:
   `pdm run python scripts/convert_wikidata_adaptation_links.py --apply --user-id <id>`
4. Run it again: it should report nothing to change.
5. Deploy the frontend (Muokkaa sovituksia needs the new backend routes).

Without `--prod` it uses `DATABASE_URL`, so on the production server it
works on production with the app's own user. `--prod` uses the similarity
jobs' `tag_similarity` user, which may only read `worklink` and cannot write
`log`: `--apply` needs a user that can update and delete `worklink` rows,
insert into `log` and insert/update `adaptation`.
