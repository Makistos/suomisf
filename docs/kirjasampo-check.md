# Kirjasampo check

Checks whether kirjasampo.fi has added the works tagged
*puuttuu_kirjasammosta*. An admin starts it from the admin page tool
*Kirjasampo: puuttuvat*; it runs in the backend, **one call to
kirjasampo.fi a minute**, and lists the works Kirjasampo now has. The check
doesn't change works: the admin presses *Lisää linkki ja poista asiasana* on
a finding (`POST .../findings/<id>/apply`), which adds the work's Kirjasampo
link (unless it has one) and removes the tag, logged as that admin. Design:
suomisf-ui
`docs/ui-redesign/implementation/2026-12-19-kirjasampo-check.md`.

| File | What |
|---|---|
| `app/impl_kirjasampo_check.py` | parsers, matching, the runner, its lock and watcher |
| `app/api_kirjasampo.py` | `GET/POST /api/kirjasampo/check`, `POST /api/kirjasampo/check/stop`, `POST /api/kirjasampo/check/findings/<id>/apply` |
| `migrations/066_kirjasampo_check.sql` | the check, its items and findings |
| `wsgi.py` | starts each gunicorn worker's watcher |

## What a check does

Items, built when it starts: one per author (role Kirjoittaja) of the
tagged works, one per tagged work with no author.

- **Author with a Kirjasampo link** (a person link to kirjasampo.fi): their
  Kirjasampo page is read (1 call) and each of their tagged works whose
  title is under *Teokset* is a finding.
- **Author without one:** the name is searched ("First Last", 1 call). A
  person hit with exactly our name (or our alt name turned around) gets
  saved as the person's link, source *Kirjasampo*, logged as the admin who
  started the check; then the page is read (1 more call). No hit: nothing
  is saved and the next check searches again.
- **Work with no author:** the title is searched (1 call); a work hit with
  the same title is a finding marked *title only*.

Titles match ignoring case, quote marks and spacing; a subtitle after ":"
may be missing on either side. A work whose tag was removed after the start
is skipped. A failed call (network, timeout, non-200) fails that item; the
run goes on.

## How it runs

- `POST` starts a daemon thread (`spawn_runner`) in the worker that took
  the request.
- The runner takes PostgreSQL advisory lock **7301004** on its own
  connection (`pg_try_advisory_lock`), so one check runs at a time across
  the workers; the lock is freed when the connection or the process ends.
- Progress is committed after each item (`done`, `current`, item status).
- Each worker has a watcher thread (`start_watcher`, from `wsgi.py`): once
  a minute it looks for a check with status *running* and runs it if it gets
  the lock. So when gunicorn restarts (a deploy, `kill -HUP`), the check
  carries on from its first pending item a minute or two later.
- *Keskeytä* sets the check *stopped*; the runner sees it before its next
  call.
- Only `wsgi.py` starts the watcher: scripts and tests import the app
  without threads. Production runs gunicorn without `--preload`, so each
  worker imports `wsgi.py` after the fork. If `--preload` is ever added,
  move `start_watcher()` into gunicorn's `post_fork` hook (threads started
  before the fork don't survive it).

A run of ~150 items with ~40 people found takes about 3 hours.

## Deploying

Run migration 066 before starting the new backend (see
`docs/adaptations-job.md`, "Deploying a change with a migration"). No
settings, no timer.
